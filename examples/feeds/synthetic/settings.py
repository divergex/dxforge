import argparse
import keyword
import os
import re
import sys
import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict, TypeVar, cast, get_args

MANIFEST = "forge.toml"

Kind = Literal["str", "int", "float", "bool", "list[str]"]
TYPES: tuple[str, ...] = get_args(Kind)
CHECKED = ("type", "default", "choices", "secret")

T = TypeVar("T")

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_KEYS = frozenset({"type", "default", "choices", "secret", "description"})
_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})
_RESERVED = frozenset(
    {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "PWD", "LANG", "TERM", "TZ", "TMPDIR", "HOSTNAME", "DISPLAY", "EDITOR", "PAGER"}
)
_RESERVED_PREFIXES = ("PYTHON", "LD_", "LC_", "FORGE_", "VIRTUAL_ENV", "CONDA")


class Spec(TypedDict):
    type: str
    default: object
    choices: list[str] | None
    secret: bool
    description: str


Schema = dict[str, Spec]


class SettingsError(ValueError):
    pass


@dataclass(frozen=True, repr=False)
class Secret:
    value: str

    def reveal(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return "Secret('***')"

    def __str__(self) -> str:
        return "***"


def variable(name: str) -> str:
    return name.upper()


def _reserved(name: str) -> bool:
    variable_name = variable(name)
    return variable_name in _RESERVED or variable_name.startswith(_RESERVED_PREFIXES)


def _typed(kind: str, value: object) -> object:
    if kind == "str" and isinstance(value, str):
        return value
    if kind == "int" and isinstance(value, int) and not isinstance(value, bool):
        return value
    if kind == "float" and isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if kind == "bool" and isinstance(value, bool):
        return value
    if kind == "list[str]" and isinstance(value, list):
        items = cast("list[object]", value)
        if all(isinstance(item, str) for item in items):
            return list(items)
    raise ValueError(f"default must be a {kind}")


def coerce(spec: Spec, value: object) -> object:
    """`value` as the declared type (a JSON value, as the API stores it), or a ValueError."""
    if value is None:
        raise ValueError("a value is required")
    try:
        typed = _typed(spec["type"], value)
    except ValueError:
        raise ValueError(f"expected {spec['type']}, got {value!r}") from None
    _choose(typed, spec["choices"])
    return typed


def _choose(value: object, choices: list[str] | None) -> None:
    if choices is None:
        return
    items = cast("list[object]", value) if isinstance(value, list) else [value]
    for item in items:
        if item not in choices:
            raise ValueError(f"{item!r} is not one of {', '.join(choices)}")


def _declaration(spec: Mapping[str, object]) -> Spec:
    unknown = sorted(set(spec) - _KEYS)
    if unknown:
        raise ValueError(f"unknown keys {', '.join(unknown)}")
    kind = spec.get("type")
    if not isinstance(kind, str) or kind not in TYPES:
        raise ValueError(f"type must be one of {', '.join(TYPES)}")
    secret = spec.get("secret", False)
    if not isinstance(secret, bool):
        raise ValueError("secret must be true or false")
    description = spec.get("description", "")
    if not isinstance(description, str):
        raise ValueError("description must be a string")
    choices: list[str] | None = None
    if spec.get("choices") is not None:
        raw = spec["choices"]
        if kind not in ("str", "list[str]"):
            raise ValueError("choices apply to str and list[str] settings")
        if secret:
            raise ValueError("a secret cannot have choices")
        items = cast("list[object]", raw) if isinstance(raw, list) else []
        choices = [item for item in items if isinstance(item, str)]
        if not choices or len(choices) != len(items):
            raise ValueError("choices must be a non-empty list of strings")
    default: object = None
    if "default" in spec:
        if secret:
            raise ValueError("a secret cannot have a default")
        default = _typed(kind, spec["default"])
        _choose(default, choices)
    return {"type": kind, "default": default, "choices": choices, "secret": secret, "description": description}


def normalize(raw: Mapping[str, object]) -> Schema:
    """The `[settings]` table as a validated schema; a setting without a default is required."""
    schema: Schema = {}
    problems: list[str] = []
    for name, spec in raw.items():
        if not _NAME.match(name) or keyword.iskeyword(name):
            problems.append(
                f"{name}: a name is lower-case letters, digits and underscores, "
                + "starts with a letter and is not a Python keyword"
            )
        elif _reserved(name):
            problems.append(f"{name}: {variable(name)} is an environment variable the system already uses")
        elif not isinstance(spec, Mapping):
            problems.append(f"{name}: must be a table")
        else:
            try:
                schema[name] = _declaration(cast("Mapping[str, object]", spec))
            except ValueError as error:
                problems.append(f"{name}: {error}")
    for name, declared in schema.items():
        if declared["secret"] and f"{name}_file" in schema:
            problems.append(f"{name}_file: collides with {variable(name)}_FILE, which can hold the secret {name!r}")
    if problems:
        raise SettingsError("; ".join(problems))
    return schema


def _convert(spec: Spec, raw: str) -> object:
    kind = spec["type"]
    try:
        if kind == "int":
            value: object = int(raw)
        elif kind == "float":
            value = float(raw)
        elif kind == "bool":
            lowered = raw.strip().lower()
            if lowered not in _TRUE | _FALSE:
                raise ValueError(raw)
            value = lowered in _TRUE
        elif kind == "list[str]":
            value = [part.strip() for part in raw.split(",") if part.strip()]
        else:
            value = raw
    except ValueError:
        raise ValueError(f"expected {kind}, got {raw!r}") from None
    _choose(value, spec["choices"])
    return value


def _parser(schema: Schema) -> argparse.ArgumentParser:
    secrets = [variable(name) for name, spec in schema.items() if spec["secret"]]
    parser = argparse.ArgumentParser(
        epilog=f"secrets are read from {', '.join(secrets)} (or the same name with _FILE)" if secrets else None
    )
    for name, spec in schema.items():
        if spec["secret"]:
            continue
        fallback = "required" if spec["default"] is None else f"default {spec['default']}"
        text = f"{spec['description']} " if spec["description"] else ""
        flag = f"--{name.replace('_', '-')}"
        help_text = f"{text}(env {variable(name)}; {fallback})".replace("%", "%%")
        if spec["type"] == "bool":
            _ = parser.add_argument(
                flag, dest=name, metavar="BOOL", nargs="?", const="true", default=argparse.SUPPRESS, help=help_text
            )
        else:
            _ = parser.add_argument(
                flag, dest=name, metavar=spec["type"].upper(), default=argparse.SUPPRESS, help=help_text
            )
    return parser


def load_settings(
    schema: Schema,
    build: Callable[..., T],
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
) -> T:
    """Flags win over environment variables, which win over defaults."""
    environ = os.environ if environ is None else environ
    flags = cast("dict[str, str]", vars(_parser(schema).parse_args(sys.argv[1:] if argv is None else argv)))
    values: dict[str, object] = {}
    problems: list[str] = []
    for name, spec in schema.items():
        var = variable(name)
        source = ""
        raw: str | None = None
        if name in flags:
            source, raw = f"--{name.replace('_', '-')}", flags[name]
        elif var in environ:
            source, raw = var, environ[var]
        elif spec["secret"] and f"{var}_FILE" in environ:
            source = f"{var}_FILE"
            try:
                raw = Path(environ[source]).read_text().rstrip("\n")
            except OSError as error:
                problems.append(f"{source}: {error}")
                continue
        value: object
        if raw is None:
            if spec["default"] is None:
                problems.append(f"{var} is required")
                continue
            default = spec["default"]
            value = list(cast("list[object]", default)) if isinstance(default, list) else default
        else:
            try:
                value = _convert(spec, raw)
            except ValueError as error:
                problems.append(f"{source}: {error}")
                continue
        values[name] = Secret(cast("str", value)) if spec["secret"] else value
    if problems:
        raise SettingsError("invalid settings: " + "; ".join(problems))
    return build(**values)


class CheckUnavailable(SettingsError):
    pass


def check(schema: Schema, manifest: Path) -> list[str]:
    """What differs between this file's schema and the manifest's `[settings]`."""
    try:
        import tomllib
    except ModuleNotFoundError:
        raise CheckUnavailable("checking against the manifest needs Python 3.11 or newer (tomllib)") from None
    table = cast("dict[str, object]", tomllib.loads(manifest.read_text())).get("settings", {})
    if not isinstance(table, dict):
        raise SettingsError("settings must be a table")
    declared = normalize(cast("dict[str, object]", table))
    differences = [
        f"{name}: declared in {MANIFEST} but missing from this file" for name in sorted(declared.keys() - schema.keys())
    ]
    differences += [
        f"{name}: in this file but no longer declared in {MANIFEST}" for name in sorted(schema.keys() - declared.keys())
    ]
    for name in sorted(schema.keys() & declared.keys()):
        for key in CHECKED:
            ours, theirs = cast("Mapping[str, object]", schema[name])[key], cast("Mapping[str, object]", declared[name])[key]
            if ours != theirs:
                differences.append(f"{name}.{key}: {MANIFEST} has {theirs!r}, this file has {ours!r}")
    return differences


def locate(here: Path, given: str = "") -> Path | None:
    """`given` relative to `here`, else the manifest next to `here` or in its parent."""
    if given:
        return here / given
    return next((found for found in (here / MANIFEST, here.parent / MANIFEST) if found.is_file()), None)


def verify(schema: Schema, here: Path) -> None:
    """Raises when the manifest next to (or above) `here` declares other settings than `schema`.

    Skipped when there is no manifest or no `tomllib`, as when the code runs outside its project.
    """
    manifest = locate(here)
    if manifest is None:
        return
    try:
        differences = check(schema, manifest)
    except CheckUnavailable as error:
        warnings.warn(f"{error}; the settings were not verified", stacklevel=3)
        return
    if differences:
        raise SettingsError(
            f"this settings file does not match {manifest}: " + "; ".join(differences)
            + "; run 'forge settings codegen'"
        )


def main(schema: Schema, here: Path, argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Verify this settings file against {MANIFEST}.")
    _ = parser.add_argument(
        "--check",
        nargs="?",
        const="",
        required=True,
        metavar="MANIFEST",
        help=f"path to {MANIFEST}, relative to this file (default: next to it, else in its parent)",
    )
    given = cast(str, parser.parse_args(argv).check)
    path = locate(here, given)
    if path is None:
        print(f"no {MANIFEST} next to this file or in its parent; pass its path", file=sys.stderr)
        return 2
    try:
        differences = check(schema, path)
    except (OSError, ValueError) as error:
        print(f"{path}: {error}", file=sys.stderr)
        return 2
    if differences:
        for difference in differences:
            print(difference, file=sys.stderr)
        print("run 'forge settings codegen' to bring this file up to date", file=sys.stderr)
        return 1
    print(f"matches {path}")
    return 0


SCHEMA: Schema = {'name': {'type': 'str',
          'default': 'synthetic',
          'choices': None,
          'secret': False,
          'description': 'Name the feed registers under on the mesh'},
 'addr': {'type': 'str',
          'default': '127.0.0.1:8765',
          'choices': None,
          'secret': False,
          'description': 'Address the feed listens on'},
 'mesh_url': {'type': 'str',
              'default': 'http://127.0.0.1:8080',
              'choices': None,
              'secret': False,
              'description': 'Mesh to register with'},
 'tags': {'type': 'list[str]',
          'default': ['feed', 'market-data', 'daily', 'synthetic'],
          'choices': None,
          'secret': False,
          'description': 'Mesh tags used to discover the feed'},
 'days': {'type': 'int',
          'default': 756,
          'choices': None,
          'secret': False,
          'description': 'Trading days of history generated per symbol'},
 'spread': {'type': 'float',
            'default': 0.0005,
            'choices': None,
            'secret': False,
            'description': 'Distance of each book level from the last close, '
                           'as a fraction'},
 'quote_levels': {'type': 'int',
                  'default': 5,
                  'choices': None,
                  'secret': False,
                  'description': 'Deepest book level quote can return'},
 'symbol': {'type': 'str',
            'default': 'AAPL',
            'choices': None,
            'secret': False,
            'description': 'Instrument the feed streams live; other symbols '
                           'only have a fixed history'},
 'tick_seconds': {'type': 'float',
                  'default': 1.0,
                  'choices': None,
                  'secret': False,
                  'description': 'Seconds between new bars; each one is the '
                                 'next trading day'},
 'volatility': {'type': 'float',
                'default': 0.01,
                'choices': None,
                'secret': False,
                'description': "Standard deviation of a bar's log return"},
 'drift_volatility': {'type': 'float',
                      'default': 0.002,
                      'choices': None,
                      'secret': False,
                      'description': "Standard deviation of the drift's change "
                                     'per bar; the drift wanders around zero'}}


@dataclass(frozen=True)
class Settings:
    name: str
    addr: str
    mesh_url: str
    tags: list[str]
    days: int
    spread: float
    quote_levels: int
    symbol: str
    tick_seconds: float
    volatility: float
    drift_volatility: float


def load(argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    verify(SCHEMA, Path(__file__).resolve().parent)
    return load_settings(SCHEMA, Settings, argv, environ)


if __name__ == "__main__":
    raise SystemExit(main(SCHEMA, Path(__file__).resolve().parent))
