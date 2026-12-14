"""Login cookie helpers and the dependency that protects endpoints."""

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.security import create_access_token, decode_access_token

COOKIE_NAME = "access_token"


def set_login_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_access_token(user.id, user.token_version),
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,  # not readable from JavaScript
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_login_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """FastAPI dependency: the logged-in user, or 401 if there is no valid login cookie."""
    not_authenticated = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
    )
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise not_authenticated
    claims = decode_access_token(token)
    if claims is None:
        raise not_authenticated
    user = db.get(User, claims.user_id)
    # A raised token_version (password change, "log out everywhere") revokes older tokens
    if user is None or claims.version != user.token_version or not user.is_active:
        raise not_authenticated
    return user


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency: the logged-in user, or 403 if they are not an admin."""
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admins only")
    return user
