from importlib.resources import files
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


def web_root() -> Path | None:
    try:
        root = Path(str(files("dxforge_web")))
    except ModuleNotFoundError:
        return None
    return root if (root / "index.html").is_file() else None


class SpaFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            name = path.rsplit("/", 1)[-1]
            is_file = "." in name and name != "."
            if error.status_code != 404 or is_file or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)
