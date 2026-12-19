import io
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from dxforge.client.archive import build_archive


def _names(data: bytes) -> set[str]:
    return set(zipfile.ZipFile(io.BytesIO(data)).namelist())


def test_default_ignores_apply_outside_a_repository(tmp_path: Path) -> None:
    for name in ("main.py", "forge.toml", "pkg/mod.py", "pkg/__pycache__/mod.pyc", "node_modules/x/y.js", "old.zip"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_text("x")

    assert _names(build_archive(tmp_path).data) == {"main.py", "forge.toml", "pkg/mod.py"}


def test_forgeignore_never_drops_the_manifest(tmp_path: Path) -> None:
    for name in ("main.py", "notes.txt", "data/big.csv", "forge.toml"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_text("x")
    _ = (tmp_path / ".forgeignore").write_text("# comment\n*.toml\ndata/\nnotes.txt\n")

    assert _names(build_archive(tmp_path).data) == {"main.py", "forge.toml", ".forgeignore"}


def test_execute_bits_survive_and_symlinks_are_reported(tmp_path: Path) -> None:
    script = tmp_path / "run.sh"
    _ = script.write_text("#!/bin/sh\n")
    script.chmod(0o755)
    (tmp_path / "link").symlink_to(script)

    packed = build_archive(tmp_path)

    assert packed.skipped == ["link"]
    info = zipfile.ZipFile(io.BytesIO(packed.data)).getinfo("run.sh")
    assert (info.external_attr >> 16) & 0o111


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_git_ignore_rules_apply_inside_a_repository(tmp_path: Path) -> None:
    _ = subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    _ = (tmp_path / ".gitignore").write_text("secrets.env\nbuild/\n")
    for name in ("main.py", "secrets.env", "build/out.bin", "untracked.py"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_text("x")

    assert _names(build_archive(tmp_path).data) == {".gitignore", "main.py", "untracked.py"}
