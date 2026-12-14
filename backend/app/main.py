"""FastAPI application entry point."""

from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.routers import admin, auth, contacts, events, users

_settings = get_settings()
# The interactive API docs are for development only
_docs = {} if not _settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}

app = FastAPI(title="BirthdayAlert API", version="0.1.0", **_docs)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(contacts.router)
app.include_router(events.router)
app.include_router(admin.router)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@app.middleware("http")
async def reject_cross_site_writes(request: Request, call_next):
    """Refuse a change sent by a page on another site (CSRF).

    The SameSite cookie already stops most of these. This checks the Origin header too:
    a browser always sends it with a POST, PATCH or DELETE, and it must be this site.
    Requests without Origin (scripts, tests) are let through - they carry no cookie by accident.
    """
    origin = request.headers.get("origin")
    if request.method not in _SAFE_METHODS and origin is not None:
        allowed = {request.headers.get("host"), request.headers.get("x-forwarded-host")}
        if urlsplit(origin).netloc not in allowed - {None}:
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
    return await call_next(request)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Check that the server is running and the database is reachable."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
