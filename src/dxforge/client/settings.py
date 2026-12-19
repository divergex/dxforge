import pprint
import subprocess
import sys
from pathlib import Path
from typing import cast

from dxforge.client import manifest
from dxforge.client import settings_runtime as runtime

DEFAULT_OUT = Path("settings.py")
CHECK_TIMEOUT_SECONDS = 30


def _annotation(spec: runtime.Spec) -> str:
    if spec["secret"]:
        return "Secret"
    choices = spec["choices"]
    item = f"Literal[{', '.join(repr(choice) for choice in choices)}]" if choices else "str"
    kind = spec["type"]
    if kind == "list[str]":
        return f"list[{item}]"
    return item if kind == "str" else kind


def render(schema: runtime.Schema, verify_on_load: bool = False) -> str:
    """The runtime source followed by this project's schema, dataclass and `load()`."""
    if not schema:
        raise manifest.ManifestError("no settings declared; add a [settings.<name>] table to forge.toml")
    fields = "\n".join(f"    {name}: {_annotation(spec)}" for name, spec in schema.items())
    verification = "    verify(SCHEMA, Path(__file__).resolve().parent)\n" if verify_on_load else ""
    return (
        Path(runtime.__file__).read_text()
        + "\n\nSCHEMA: Schema = "
        + pprint.pformat(schema, sort_dicts=False)
        + "\n\n\n@dataclass(frozen=True)\nclass Settings:\n"
        + fields
        + "\n\n\ndef load(argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None) -> Settings:\n"
        + verification
        + "    return load_settings(SCHEMA, Settings, argv, environ)\n"
        + '\n\nif __name__ == "__main__":\n'
        + "    raise SystemExit(main(SCHEMA, Path(__file__).resolve().parent))\n"
    )


def codegen(
    loaded: manifest.Loaded, out: Path = DEFAULT_OUT, verify_on_load: bool | None = None
) -> tuple[Path, int]:
    """Writes the settings module inside the project and records it in `forge.toml`.

    With `verify_on_load` the module's `load()` verifies itself against the manifest; the default keeps
    what the manifest already says.
    """
    schema = cast(runtime.Schema, loaded.manifest.settings)
    verify = loaded.manifest.project.verify_settings if verify_on_load is None else verify_on_load
    text = render(schema, verify)
    target = (loaded.root / out).resolve()
    try:
        relative = target.relative_to(loaded.root.resolve())
    except ValueError:
        raise manifest.ManifestError(f"{out} is outside the project") from None
    target.parent.mkdir(parents=True, exist_ok=True)
    _ = target.write_text(text)
    manifest.set_settings_file(loaded.document, relative.as_posix(), verify)
    loaded.save()
    return target, len(schema)


def verify_file(loaded: manifest.Loaded) -> None:
    """Runs the recorded settings module's `--check`, as `forge push` does before uploading."""
    file = loaded.manifest.project.settings_file
    if file is None:
        return
    path = loaded.root / file
    if not path.is_file():
        raise manifest.ManifestError(f"{file} does not exist; run 'forge settings codegen'")
    try:
        result = subprocess.run(
            [sys.executable, str(path), "--check", str(loaded.path.resolve())],
            cwd=loaded.root,
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise manifest.ManifestError(f"could not run {file} --check: {error}") from error
    if result.returncode != 0:
        details = (result.stderr or result.stdout).strip()
        raise manifest.ManifestError(f"{file} does not match {manifest.MANIFEST}:\n{details}")
