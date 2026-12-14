"""One-time tokens for links sent by email: verify the address, reset the password."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import TokenPurpose, User, UserToken

LIFETIMES = {
    TokenPurpose.VERIFY_EMAIL: timedelta(hours=48),
    TokenPurpose.RESET_PASSWORD: timedelta(hours=1),
}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(moment: datetime) -> datetime:
    """SQLite returns naive datetimes; the database stores UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def issue_token(db: Session, user: User, purpose: TokenPurpose, now: datetime | None = None) -> str:
    """Create a token and return it. Earlier unused tokens of the same purpose stop working."""
    now = now or datetime.now(UTC)
    db.execute(
        update(UserToken)
        .where(UserToken.user_id == user.id, UserToken.purpose == purpose, UserToken.used_at.is_(None))
        .values(used_at=now)
    )
    token = secrets.token_urlsafe(32)
    db.add(
        UserToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=_hash(token),
            expires_at=now + LIFETIMES[purpose],
        )
    )
    db.commit()
    return token


def consume_token(db: Session, token: str, purpose: TokenPurpose, now: datetime | None = None) -> User | None:
    """The token's user, if the token is valid. The token is marked as used (not committed)."""
    now = now or datetime.now(UTC)
    row = db.scalars(
        select(UserToken).where(UserToken.token_hash == _hash(token), UserToken.purpose == purpose)
    ).one_or_none()
    if row is None or row.used_at is not None or _aware(row.expires_at) <= now:
        return None
    row.used_at = now
    return row.user
