import json
import urllib.error
import urllib.request
from datetime import datetime, timezone

TIMEOUT_SECONDS = 10


class RecordsError(RuntimeError):
    pass


class Records:

    def __init__(self, url: str, key: str, role: str, source: str) -> None:
        self.endpoint = f"{url.rstrip('/')}/api/v1/records/events"
        self.key = key
        self.role = role
        self.source = source

    def event(
        self,
        kind: str,
        *,
        strategy: str | None = None,
        ref: str | None = None,
        data: dict[str, object] | None = None,
    ) -> dict[str, object]:
        return {
            "role": self.role,
            "source": self.source,
            "kind": kind,
            "strategy": strategy,
            "ref": ref,
            "ts": datetime.now(timezone.utc).isoformat(),
            "data": data or {},
        }

    def send(self, events: list[dict[str, object]]) -> None:
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(events).encode(),
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS):
                return
        except urllib.error.HTTPError as error:
            body = error.read().decode(errors="replace")[:200]
            raise RecordsError(f"the records API refused the events: {error.code} {body}") from error
        except OSError as error:
            raise RecordsError(f"cannot reach the records API at {self.endpoint}: {error}") from error
