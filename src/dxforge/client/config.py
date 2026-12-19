import os
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

import tomlkit

CONFIG_DIR_ENV = "FORGE_CONFIG_DIR"
KEY_ENV = "FORGE_REMOTE_KEY"
CREDENTIALS = "credentials.toml"


class ConfigError(ValueError):
    pass


def config_dir() -> Path:
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base).expanduser() if base else Path.home() / ".config") / "dxforge"


def normalize_url(url: str) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ConfigError(f"{url!r} is not an http(s) URL")
    return url.strip().rstrip("/")


def _credentials_path() -> Path:
    return config_dir() / CREDENTIALS


def _read_keys() -> dict[str, str]:
    path = _credentials_path()
    if not path.is_file():
        return {}
    keys = cast(dict[str, object], tomlkit.parse(path.read_text()).unwrap()).get("keys", {})
    return {str(url): str(key) for url, key in cast(dict[str, object], keys).items()}


def get_key(url: str) -> str | None:
    """`FORGE_REMOTE_KEY` wins over the stored key."""
    return os.environ.get(KEY_ENV) or _read_keys().get(normalize_url(url))


def set_key(url: str, key: str) -> Path:
    keys = _read_keys()
    keys[normalize_url(url)] = key
    document = tomlkit.document()
    _ = document.add(tomlkit.comment("API keys by remote URL. Keep this file private."))
    table = tomlkit.table()
    for stored_url, stored_key in sorted(keys.items()):
        table[stored_url] = stored_key
    _ = document.add("keys", table)

    path = _credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Created 0600, so the key is never readable by others, even briefly.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        _ = handle.write(tomlkit.dumps(document))
    path.chmod(0o600)
    return path
