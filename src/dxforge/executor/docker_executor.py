import shutil
import tarfile
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, cast, final

import docker
from docker.errors import DockerException
from docker.models.containers import Container

from dxforge.db.models import Version
from dxforge.executor.host_process import TIMEOUT_EXIT_CODE, Outcome

RUNTIME_IMAGES = {
    "python-3.11": "python:3.11-slim",
    "node-20": "node:20-slim",
}

LABEL = "dxforge.execution"


@dataclass(frozen=True)
class ContainerSpec:

    ports: tuple[int, ...] = ()
    volumes: tuple[str, ...] = ()
    scope: str = ""
    label: str = ""


@final
class DockerRun:
    def __init__(self, container: Container, code_dir: Path | None, ports: Mapping[int, int]) -> None:
        self._container = container
        self._code_dir = code_dir
        self._threads: list[threading.Thread] = []
        self.host_ports = dict(ports)

    def follow_logs(self, stdout: IO[bytes], stderr: IO[bytes]) -> None:
        for stream, out in ((True, stdout), (False, stderr)):
            thread = threading.Thread(target=self._copy, args=(stream, out), daemon=True)
            thread.start()
            self._threads.append(thread)

    def _copy(self, is_stdout: bool, out: IO[bytes]) -> None:
        for chunk in self._container.logs(stream=True, follow=True, stdout=is_stdout, stderr=not is_stdout):
            _ = out.write(chunk)
            out.flush()

    def poll(self) -> int | None:
        self._container.reload()
        if self._container.status in ("exited", "dead"):
            return int(self._container.attrs["State"]["ExitCode"])
        return None

    def stop(self, grace_seconds: float) -> int:
        self._container.stop(timeout=max(1, int(grace_seconds)))
        return self.poll() or 0

    def close(self) -> None:
        for thread in self._threads:
            thread.join(timeout=5)
        try:
            self._container.remove(force=True)
        except DockerException:
            pass
        if self._code_dir is not None:
            shutil.rmtree(self._code_dir, ignore_errors=True)


@final
class DockerExecutor:
    def start(
        self,
        artifact: Path,
        version: Version,
        command: list[str],
        env: Mapping[str, str],
        spec: ContainerSpec,
    ) -> DockerRun:
        client = docker.from_env()
        code_dir: Path | None = None
        mounts: dict[str, dict[str, str]] = {}
        for volume in spec.volumes:
            name, _, path = volume.partition(":")
            mounts[f"dxforge-{spec.scope}-{name}"] = {"bind": path, "mode": "rw"}
        if version.build_tool == "docker":
            with artifact.open("rb") as stream:
                images = client.images.load(stream)
            image = images[0]
            run_command = command
            working_dir = None
            user = None if image.attrs["Config"].get("User") else "1000:1000"
            image_id = image.id
        else:
            code_dir = Path(tempfile.mkdtemp(prefix="dxforge-code-"))
            with tarfile.open(artifact, "r:gz") as tar:
                tar.extractall(code_dir, filter="data")
            for path in code_dir.rglob("*"):
                path.chmod(0o755 if path.is_dir() else 0o644)
            try:
                image_id = RUNTIME_IMAGES[version.runtime]
            except KeyError as exc:
                shutil.rmtree(code_dir, ignore_errors=True)
                raise ValueError(f"no image for runtime {version.runtime!r}") from exc
            run_command = command
            mounts[str(code_dir)] = {"bind": "/code", "mode": "ro,z"}
            working_dir = "/code"
            user = "1000:1000"
        assert image_id is not None, "image has no id"

        try:
            container = client.containers.run(
                image_id,
                command=run_command,
                working_dir=working_dir,
                environment=dict(env),
                volumes=mounts or None,
                labels={LABEL: spec.label},
                detach=True,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                network_mode="bridge" if spec.ports else "none",
                ports=cast("dict[str, tuple[str, int]]", {f"{port}/tcp": ("127.0.0.1", None) for port in spec.ports}) or None,
                user=user,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=64m"},
            )
        except DockerException:
            if code_dir is not None:
                shutil.rmtree(code_dir, ignore_errors=True)
            raise
        container.reload()
        published = container.attrs["NetworkSettings"]["Ports"] or {}
        ports = {
            port: int(binding[0]["HostPort"])
            for port in spec.ports
            if (binding := published.get(f"{port}/tcp"))
        }
        return DockerRun(container, code_dir, ports)


def supervise(
    run: DockerRun,
    *,
    hard_timeout_seconds: float | None,
    grace_seconds: float,
    should_stop: Callable[[], bool],
    tick_seconds: float = 0.5,
) -> Outcome:
    started = time.monotonic()
    while True:
        code = run.poll()
        if code is not None:
            return Outcome("success" if code == 0 else "failed", code)
        if should_stop():
            return Outcome("stopped", run.stop(grace_seconds))
        if hard_timeout_seconds is not None and time.monotonic() - started >= hard_timeout_seconds:
            _ = run.stop(grace_seconds)
            return Outcome("timeout", TIMEOUT_EXIT_CODE)
        time.sleep(tick_seconds)
