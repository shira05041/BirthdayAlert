"""Production entry point: the API under /api and the built frontend at /.

One server, one address: the browser talks to the API on the same origin,
so the login cookie works without CORS. This matches the dev server, which also
forwards /api to the API.

Run with:
    uvicorn app.site:app
The frontend must be built first (npm run build); FRONTEND_DIR points to its output.
"""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app.config import get_settings
from app.main import app as api


# Sent with every response. The app loads nothing from other sites.
SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
}


class SpaStaticFiles(StaticFiles):
    """Static files, with index.html for unknown paths.

    The frontend handles its own routes (/contacts, /settings...), so a reload on such
    a page must return index.html. Missing files under assets/ stay a real 404.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            # The path uses the system's separator (a backslash on Windows)
            if error.status_code != 404 or Path(path).parts[:1] == ("assets",):
                raise
            response = await super().get_response("index.html", scope)
        if response.media_type == "text/html":
            # Always check for a new version of the page; the assets it loads have hashed names
            response.headers["Cache-Control"] = "no-cache"
        return response


def create_site(frontend_dir: Path) -> FastAPI:
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @site.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    site.mount("/api", api)
    site.mount("/", SpaStaticFiles(directory=frontend_dir, html=True), name="frontend")
    return site


app = create_site(Path(get_settings().frontend_dir))
