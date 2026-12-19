import logging
import threading
from collections.abc import Sequence
from types import TracebackType
from typing import final

import httpx

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 10.0


@final
class MeshRegistration:

    def __init__(self, mesh_url: str, name: str, url: str, tags: Sequence[str]) -> None:
        self._mesh = mesh_url.rstrip("/")
        self._body = {"name": name, "url": url, "tags": list(tags)}
        self._uuid: str | None = None
        self._interval = HEARTBEAT_SECONDS
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._keep, daemon=True)

    def __enter__(self) -> "MeshRegistration":
        self._thread.start()
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self._stop.set()
        self._thread.join(timeout=10)
        if self._uuid is not None:
            try:
                _ = httpx.delete(f"{self._mesh}/services/{self._uuid}", timeout=5)
            except httpx.HTTPError:
                logger.warning("could not remove %s from the mesh", self._body["name"])

    def _keep(self) -> None:
        while True:
            try:
                self._beat()
            except httpx.HTTPError as error:
                logger.warning("mesh registration of %s failed: %s", self._body["name"], error)
            if self._stop.wait(self._interval):
                return

    def _beat(self) -> None:
        if self._uuid is not None:
            answer = httpx.post(f"{self._mesh}/services/{self._uuid}/heartbeat", json={}, timeout=5)
            if answer.status_code != 404:
                _ = answer.raise_for_status()
                return
            self._uuid = None
        answer = httpx.post(f"{self._mesh}/services", json=self._body, timeout=5)
        _ = answer.raise_for_status()
        registered = answer.json()
        self._uuid = registered["uuid"]
        ttl = registered.get("ttl_seconds")
        if ttl:
            self._interval = max(1.0, float(ttl) / 3)
