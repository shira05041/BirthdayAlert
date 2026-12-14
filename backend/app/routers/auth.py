"""Register, log in and log out (on this device or on all of them)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import clear_login_cookie, get_current_user, set_login_cookie
from app.config import get_settings
from app.database import get_db
from app.models import User
from app.schemas import UserLogin, UserOut, UserRegister
from app.security import hash_password, needs_rehash, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

# Checked against when the email is unknown, so a wrong email takes as long as a wrong password
_DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: UserRegister, response: Response, db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        name=data.name,
        send_hour=settings.default_send_hour,
        timezone=settings.default_timezone,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        ) from None
    db.refresh(user)
    set_login_cookie(response, user)
    return user


@router.post("/login", response_model=UserOut)
def login(data: UserLogin, response: Response, db: Session = Depends(get_db)) -> User:
    user = db.scalars(select(User).where(User.email == data.email)).one_or_none()
    if user is None:
        verify_password(_DUMMY_HASH, data.password)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong email or password"
        )
    if not verify_password(user.password_hash, data.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong email or password"
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
        db.commit()

    set_login_cookie(response, user)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    clear_login_cookie(response)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """Log out on every device: tokens issued before this call stop working."""
    user.token_version += 1
    db.commit()
    clear_login_cookie(response)
