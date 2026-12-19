import functools
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, NoReturn, ParamSpec, TypeVar

import typer

from dxforge.client import config, manifest, settings, sync
from dxforge.client.api import ApiError, Client
from dxforge.client.archive import build_archive

P = ParamSpec("P")
R = TypeVar("R")

command_app = typer.Typer(help="Manage the commands a project can run.")
remote_app = typer.Typer(help="Manage the dxforge instances this project is pushed to.")
settings_app = typer.Typer(help="Generate the code that reads the project's settings.")

RemoteOption = Annotated[
    str, typer.Option("--remote", "-r", help="Remote to use.")
]


def guarded(function: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(function)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return function(*args, **kwargs)
        except (manifest.ManifestError, config.ConfigError, ApiError) as error:
            _fail(str(error))

    return run


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(1)


def _load() -> manifest.Loaded:
    return manifest.load(manifest.find())


def _remote_url(loaded: manifest.Loaded, name: str) -> str:
    remote = loaded.manifest.remote.get(name)
    if remote is None:
        raise manifest.ManifestError(f"no remote {name!r}; run 'forge remote add {name} <url>'")
    return config.normalize_url(remote.url)


def client_for(url: str, key: str) -> Client:
    return Client.connect(url, key)


def connect(url: str) -> Client:
    key = config.get_key(url)
    if not key:
        raise config.ConfigError(f"no API key for {url}; run 'forge login'")
    return client_for(url, key)


def _fields(
    kind: str | None,
    health: str | None,
    alive_timeout: int | None,
    hard_timeout: int | None,
) -> dict[str, object]:
    return {
        "kind": kind,
        "health": health,
        "alive_timeout_seconds": alive_timeout,
        "hard_timeout_seconds": hard_timeout,
    }


KindOption = Annotated[str | None, typer.Option(help="'service' runs until stopped, 'job' finishes by itself.")]
HealthOption = Annotated[str | None, typer.Option(help="Loopback URL dxforge polls while the command runs.")]
AliveOption = Annotated[int | None, typer.Option(help="Seconds without a healthy answer before it is killed.")]
HardOption = Annotated[int | None, typer.Option(help="Seconds after which it is killed regardless.")]


@guarded
def init(
    path: Annotated[Path, typer.Argument(help="Directory of the project.")] = Path("."),
    name: Annotated[str | None, typer.Option(help="Project name (default: the directory name).")] = None,
    build_tool: Annotated[str, typer.Option(help="none, make or docker.")] = "none",
    command: Annotated[str | None, typer.Option(help='First command, e.g. "python main.py".')] = None,
    kind: KindOption = None,
    health: HealthOption = None,
    force: Annotated[bool, typer.Option("--force", help="Overwrite an existing forge.toml.")] = False,
) -> None:
    """Create a forge.toml in a directory."""
    root = path.expanduser().resolve()
    target = root / manifest.MANIFEST
    if target.exists() and not force:
        raise manifest.ManifestError(f"{target} already exists (pass --force to overwrite)")
    root.mkdir(parents=True, exist_ok=True)

    document = manifest.new_document(name or root.name, build_tool)
    if command:
        manifest.add_command(document, "run", shlex.split(command), _fields(kind, health, None, None))
    _ = manifest.save(target, document)

    typer.echo(f"created {target}")
    if not command:
        typer.echo("next: forge command add run -- python main.py")
    typer.echo("then: forge remote add origin <url> && forge login && forge push")


@command_app.command("add")
@guarded
def command_add(
    name: Annotated[str, typer.Argument(help="Name of the command, e.g. run.")],
    argv: Annotated[list[str], typer.Argument(help="Program and arguments; write -- before them.")],
    kind: KindOption = None,
    health: HealthOption = None,
    alive_timeout: AliveOption = None,
    hard_timeout: HardOption = None,
) -> None:
    """Add a command."""
    loaded = _load()
    manifest.add_command(loaded.document, name, argv, _fields(kind, health, alive_timeout, hard_timeout))
    loaded.save()
    typer.echo(f"added {name}")


@command_app.command("set")
@guarded
def command_set(
    name: Annotated[str, typer.Argument(help="Command to change.")],
    argv: Annotated[list[str] | None, typer.Argument(help="New program and arguments; write -- before them.")] = None,
    kind: KindOption = None,
    health: HealthOption = None,
    alive_timeout: AliveOption = None,
    hard_timeout: HardOption = None,
    unset: Annotated[
        list[str] | None,
        typer.Option("--unset", help="Remove a setting: kind, health, alive_timeout_seconds, hard_timeout_seconds."),
    ] = None,
) -> None:
    """Change a command's program or settings."""
    loaded = _load()
    manifest.update_command(
        loaded.document, name, argv, _fields(kind, health, alive_timeout, hard_timeout), unset or []
    )
    loaded.save()
    typer.echo(f"updated {name}")


@command_app.command("rm")
@guarded
def command_rm(name: Annotated[str, typer.Argument(help="Command to remove.")]) -> None:
    """Remove a command."""
    loaded = _load()
    manifest.remove_command(loaded.document, name)
    loaded.save()
    typer.echo(f"removed {name}")


@command_app.command("list")
@guarded
def command_list() -> None:
    """List the commands."""
    commands = _load().manifest.commands
    if not commands:
        typer.echo("no commands; add one with: forge command add run -- python main.py")
        return
    width = max(len(name) for name in commands)
    for name, spec in commands.items():
        health = f"  health {spec.health}" if spec.health else ""
        typer.echo(f"{name:<{width}}  {spec.kind:<7}  {shlex.join(spec.argv)}{health}")


@remote_app.callback(invoke_without_command=True)
@guarded
def remote_list(context: typer.Context) -> None:
    if context.invoked_subcommand is not None:
        return
    for name, remote in _load().manifest.remote.items():
        typer.echo(f"{name}\t{remote.url}")


@remote_app.command("add")
@guarded
def remote_add(
    name: Annotated[str, typer.Argument(help="Name of the remote, e.g. origin.")],
    url: Annotated[str, typer.Argument(help="Address of the dxforge API, e.g. http://localhost:8000.")],
) -> None:
    """Add or change a remote."""
    loaded = _load()
    manifest.set_remote(loaded.document, name, config.normalize_url(url))
    loaded.save()
    typer.echo(f"remote {name} -> {config.normalize_url(url)}")


@remote_app.command("rm")
@guarded
def remote_rm(name: Annotated[str, typer.Argument(help="Remote to remove.")]) -> None:
    """Remove a remote."""
    loaded = _load()
    manifest.remove_remote(loaded.document, name)
    loaded.save()
    typer.echo(f"removed {name}")


@guarded
def login(
    remote: RemoteOption = "origin",
    key: Annotated[str | None, typer.Option("--key", help="API key (asked for when left out).")] = None,
) -> None:
    """Store the API key for a remote."""
    url = _remote_url(_load(), remote)
    secret = key or typer.prompt("API key", hide_input=True)
    _ = client_for(url, secret).projects()
    path = config.set_key(url, secret)
    typer.echo(f"logged in to {url} (key saved in {path})")


def _deploy(
    client: Client,
    loaded: manifest.Loaded,
    names: list[str] | None,
    version_number: int | None,
) -> None:
    commands = names or list(loaded.manifest.commands)
    if not commands:
        raise manifest.ManifestError("no commands to deploy; add one with: forge command add")
    unknown = [name for name in commands if name not in loaded.manifest.commands]
    if unknown:
        raise manifest.ManifestError(f"no command {', '.join(unknown)}")
    project = sync.find_project(client, loaded.manifest)
    if project is None:
        raise ApiError(404, f"project {loaded.manifest.project.name!r} is not on the server; run 'forge push'")
    version = sync.find_version(client, str(project["id"]), version_number)
    for name, action in sync.deploy(client, loaded.manifest, commands, str(project["id"]), str(version["id"])):
        typer.echo(f"{action} {name} (version {version['version_number']})")


@guarded
def push(
    remote: RemoteOption = "origin",
    deploy_after: Annotated[
        bool, typer.Option("--deploy", help="Create or update the functions from the new version.")
    ] = False,
) -> None:
    """Package this project, upload it and build a new version."""
    loaded = _load()
    settings.verify_file(loaded)
    client = connect(_remote_url(loaded, remote))

    packed = build_archive(loaded.root)
    for name in packed.skipped:
        typer.echo(f"skipped symlink {name}", err=True)
    typer.echo(f"packaged {len(packed.files)} files ({len(packed.data) // 1024 + 1} KiB)")

    version = sync.push(client, loaded.manifest, packed.data)
    typer.echo(
        f"built version {version['version_number']} of {loaded.manifest.project.name} "
        f"({version['build_tool']}, {version['runtime']})"
    )
    if deploy_after:
        _deploy(client, loaded, None, int(str(version["version_number"])))


@guarded
def deploy(
    commands: Annotated[list[str] | None, typer.Argument(help="Commands to deploy (default: all).")] = None,
    remote: RemoteOption = "origin",
    version: Annotated[int | None, typer.Option(help="Version number (default: the latest).")] = None,
) -> None:
    """Create or update the functions for this project's commands."""
    loaded = _load()
    _deploy(connect(_remote_url(loaded, remote)), loaded, commands, version)


@guarded
def log(remote: RemoteOption = "origin") -> None:
    """List the versions of this project on a remote."""
    loaded = _load()
    client = connect(_remote_url(loaded, remote))
    project = sync.find_project(client, loaded.manifest)
    if project is None:
        typer.echo("nothing pushed yet")
        return
    for version in client.versions(str(project["id"])):
        typer.echo(
            f"v{version['version_number']:<4} {version['status']:<8} {version['build_tool']:<7} "
            f"{version['runtime']:<12} {str(version['created_at'])[:19]}"
        )


@settings_app.command("codegen")
@guarded
def settings_codegen(
    out: Annotated[
        Path, typer.Option(help="Where to write the module, relative to forge.toml.")
    ] = settings.DEFAULT_OUT,
    check: Annotated[
        bool | None,
        typer.Option(
            "--check/--no-check",
            help="Make load() verify the module against forge.toml (default: what forge.toml already says).",
        ),
    ] = None,
) -> None:
    """Write the module that reads this project's [settings] from FORGE_SETTING_* variables."""
    target, count = settings.codegen(_load(), out, check)
    typer.echo(f"wrote {target} ({count} settings)")
    typer.echo(f"verify it later with: python {target.name} --check")


def register(app: typer.Typer) -> None:
    _ = app.command("init")(init)
    _ = app.add_typer(command_app, name="command")
    _ = app.add_typer(remote_app, name="remote")
    _ = app.command("login")(login)
    _ = app.command("push")(push)
    _ = app.command("deploy")(deploy)
    _ = app.command("log")(log)
    _ = app.add_typer(settings_app, name="settings")
