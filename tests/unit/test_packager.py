import os
import stat
import zipfile
from pathlib import Path

from dxforge.build.packager import extract_zip


def _add(archive: zipfile.ZipFile, name: str, data: bytes, mode: int) -> None:
    info = zipfile.ZipInfo(name)
    info.external_attr = mode << 16
    archive.writestr(info, data)


def test_extract_keeps_execute_bits_and_drops_unsafe_ones(tmp_path: Path) -> None:
    archive_path = tmp_path / "upload.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        _add(archive, "bin/service", b"#!/bin/sh\n", 0o100755)
        _add(archive, "data.txt", b"data", 0o100644)
        _add(archive, "setuid", b"x", 0o104777)

    dest = tmp_path / "out"
    extract_zip(archive_path, dest)

    service = (dest / "bin" / "service").stat().st_mode
    assert service & stat.S_IXUSR
    assert not (dest / "data.txt").stat().st_mode & stat.S_IXUSR
    setuid = (dest / "setuid").stat().st_mode
    assert not setuid & (stat.S_ISUID | stat.S_IWGRP | stat.S_IWOTH)
    assert os.access(dest / "bin" / "service", os.X_OK)
