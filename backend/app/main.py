"""FastAPI application entry point."""

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers import auth, contacts, events, users

app = FastAPI(title="BirthdayAlert API", version="0.1.0")
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(contacts.router)
app.include_router(events.router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Check that the server is running and the database is reachable."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
