"""FastAPI application entry point."""

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db

app = FastAPI(title="BirthdayAlert API", version="0.1.0")


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Check that the server is running and the database is reachable."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
