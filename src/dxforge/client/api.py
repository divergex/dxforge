from typing import cast

import httpx

Json = dict[str, object]

# A build runs inside its request.
TIMEOUT = httpx.Timeout(900.0, connect=10.0)


class ApiError(Exception):
    status: int

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _describe(response: httpx.Response) -> str:
    try:
        detail = cast(Json, response.json()).get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        problems: list[str] = []
        for item in cast(list[Json], detail):
            where = ".".join(str(part) for part in cast(list[object], item.get("loc", [])) if part != "body")
            problems.append(f"{where}: {item.get('msg', '')}")
        return "; ".join(problems)
    return response.text.strip() or f"HTTP {response.status_code}"


class Client:
    """`http` must have the API root (".../api/v1") as its base URL."""

    _http: httpx.Client
    _headers: dict[str, str]

    def __init__(self, http: httpx.Client, key: str) -> None:
        self._http = http
        self._headers = {"Authorization": f"Bearer {key}"}

    @classmethod
    def connect(cls, url: str, key: str) -> "Client":
        return cls(httpx.Client(base_url=f"{url.rstrip('/')}/api/v1", timeout=TIMEOUT), key)

    def _call(
        self,
        method: str,
        path: str,
        json: Json | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> object:
        try:
            response = self._http.request(method, path, headers=self._headers, json=json, files=files)
        except httpx.TransportError as error:
            raise ApiError(0, f"cannot reach the server: {error}") from error
        if response.status_code >= 400:
            raise ApiError(response.status_code, _describe(response))
        return cast(object, response.json()) if response.content else None

    def projects(self) -> list[Json]:
        return cast(list[Json], self._call("GET", "/projects"))

    def create_project(self, name: str, build_tool: str) -> Json:
        return cast(Json, self._call("POST", "/projects", json={"name": name, "build_tool": build_tool}))

    def versions(self, project_id: str) -> list[Json]:
        return cast(list[Json], self._call("GET", f"/projects/{project_id}/versions"))

    def upload(self, data: bytes, filename: str = "project.zip") -> str:
        answer = cast(Json, self._call("POST", "/upload", files={"file": (filename, data, "application/zip")}))
        return str(answer["file_id"])

    def build(self, project_id: str, body: Json) -> Json:
        return cast(Json, self._call("POST", f"/projects/{project_id}/build", json=body))

    def functions(self) -> list[Json]:
        return cast(list[Json], self._call("GET", "/functions"))

    def create_function(self, body: Json) -> Json:
        return cast(Json, self._call("POST", "/functions", json=body))

    def update_function(self, function_id: str, body: Json) -> Json:
        return cast(Json, self._call("PUT", f"/functions/{function_id}", json=body))
