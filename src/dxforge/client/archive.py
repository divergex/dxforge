import fnmatch
import io
import os
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from dxforge.client.manifest import MANIFEST

IGNORE_FILE = ".forgeignore"

# Left out when the directory is not a git repository (git's own ignore rules apply otherwise).
DEFAULT_IGNORES = (
    ".git",
    ".forge",
    "__pycache__",
    "*.pyc",
    ".venv",
    "venv",
    "node_modules",
    ".DS_Store",
    "*.zip",
)


@dataclass
class Archive:
    data: bytes
    files: list[str]
    skipped: list[str] = field(default_factory=list)


def _git_files(root: Path) -> list[str] | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return sorted({name for name in result.stdout.decode().split("\0") if name})


def _walk_files(root: Path) -> list[str]:
    found: list[str] = []
    for directory, subdirectories, names in os.walk(root):
        relative = Path(directory).relative_to(root)
        subdirectories[:] = sorted(
            sub for sub in subdirectories if not _ignored((relative / sub).as_posix(), DEFAULT_IGNORES)
        )
        for name in sorted(names):
            path = (relative / name).as_posix()
            if not _ignored(path, DEFAULT_IGNORES):
                found.append(path)
    return found


def _ignored(path: str, patterns: tuple[str, ...] | list[str]) -> bool:
    """A pattern matches the whole path, any trailing part of it, or any directory on the way."""
    parts = path.split("/")
    for pattern in patterns:
        pattern = pattern.rstrip("/")
        if fnmatch.fnmatch(path, pattern) or any(fnmatch.fnmatch(part, pattern) for part in parts):
            return True
    return False


def _forge_ignores(root: Path) -> list[str]:
    path = root / IGNORE_FILE
    if not path.is_file():
        return []
    lines = (line.strip() for line in path.read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def build_archive(root: Path) -> Archive:
    names = _git_files(root)
    if names is None:
        names = _walk_files(root)
    ignores = _forge_ignores(root)

    buffer = io.BytesIO()
    included: list[str] = []
    skipped: list[str] = []
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            path = root / name
            if name != MANIFEST and _ignored(name, ignores):
                continue
            if path.is_symlink():
                skipped.append(name)  # the server rejects symlinks
                continue
            if not path.is_file():
                continue  # tracked by git but deleted
            info = zipfile.ZipInfo.from_file(path, name)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
            included.append(name)
    return Archive(data=buffer.getvalue(), files=included, skipped=skipped)
