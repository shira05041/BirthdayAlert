"""The logged-in user's details and settings, password change and account deletion."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.auth import clear_login_cookie, get_current_user, set_login_cookie
from app.database import get_db
from app.models import User
from app.schemas import PasswordChange, PasswordConfirm, UserOut, UserSettingsUpdate
from app.security import hash_password, verify_password

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def read_me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(
    data: UserSettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None:
            continue  # an explicit null does not clear a required setting
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


def _check_password(user: User, password: str) -> None:
    if not verify_password(user.password_hash, password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Wrong password")


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    data: PasswordChange,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Change the password. Other devices are logged out; this one stays logged in."""
    _check_password(user, data.current_password)
    user.password_hash = hash_password(data.new_password)
    user.token_version += 1
    db.commit()
    set_login_cookie(response, user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    data: PasswordConfirm,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete the account with all its contacts, events and reminders."""
    _check_password(user, data.password)
    db.delete(user)
    db.commit()
    clear_login_cookie(response)
