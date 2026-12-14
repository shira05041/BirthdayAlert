"""Register, verify the email, log in, log out, and reset a forgotten password."""

from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.account_emails import already_registered_email, reset_password_email, verification_email
from app.auth import clear_login_cookie, get_current_user, set_login_cookie
from app.config import get_settings
from app.database import get_db
from app.mailer import Mailer
from app.models import TokenPurpose, User
from app.notifications import get_mailer, send_later
from app.rate_limit import TOO_MANY, client_ip, failed_logins_per_email, failed_logins_per_ip, limit_emails
from app.schemas import EmailIn, Message, PasswordReset, TokenIn, UserLogin, UserOut, UserRegister
from app.security import hash_password, needs_rehash, verify_password
from app.tokens import consume_token, issue_token

router = APIRouter(prefix="/auth", tags=["auth"])

# Checked against when the email is unknown, so a wrong email takes as long as a wrong password
_DUMMY_HASH = hash_password("not-a-real-password")

CHECK_YOUR_EMAIL = Message(detail="Check your email")


def _find_user(db: Session, email: str) -> User | None:
    return db.scalars(select(User).where(User.email == email)).one_or_none()


@router.post(
    "/register",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_emails)],
)
def register(
    data: UserRegister,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    mailer: Mailer | None = Depends(get_mailer),
) -> Message:
    """Create an account and email a verification link.

    The answer is the same whether or not the email is registered, so this cannot be used
    to find out who has an account. The owner of an existing account gets a notice instead.
    """
    settings = get_settings()
    password_hash = hash_password(data.password)  # also for an existing email: same timing
    existing = _find_user(db, data.email)
    if existing is None:
        user = User(
            email=data.email,
            password_hash=password_hash,
            name=data.name,
            send_hour=settings.default_send_hour,
            timezone=settings.default_timezone,
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:  # registered at the same moment by another request
            db.rollback()
            existing = _find_user(db, data.email)
        else:
            token = issue_token(db, user, TokenPurpose.VERIFY_EMAIL)
            send_later(background, mailer, verification_email(user.email, user.name, token))
    if existing is not None:
        send_later(background, mailer, already_registered_email(existing.email, existing.name))
    return CHECK_YOUR_EMAIL


@router.post("/verify-email", response_model=UserOut)
def verify_email(data: TokenIn, response: Response, db: Session = Depends(get_db)) -> User:
    """Confirm the email from the link, and log in."""
    user = consume_token(db, data.token, TokenPurpose.VERIFY_EMAIL)
    if user is None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired link")
    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account blocked")
    user.last_login_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    set_login_cookie(response, user)
    return user


@router.post(
    "/resend-verification", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limit_emails)]
)
def resend_verification(
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    mailer: Mailer | None = Depends(get_mailer),
) -> None:
    """Send a new verification link to the logged-in user (earlier links stop working)."""
    if user.email_verified:
        return
    token = issue_token(db, user, TokenPurpose.VERIFY_EMAIL)
    send_later(background, mailer, verification_email(user.email, user.name, token))


@router.post("/login", response_model=UserOut)
def login(data: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    ip = client_ip(request)
    if failed_logins_per_email.blocked(data.email) or failed_logins_per_ip.blocked(ip):
        raise TOO_MANY

    user = _find_user(db, data.email)
    if user is None:
        verify_password(_DUMMY_HASH, data.password)
    if user is None or not verify_password(user.password_hash, data.password):
        failed_logins_per_email.record(data.email)
        failed_logins_per_ip.record(ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong email or password"
        )
    # Only after the right password, so this does not reveal who is blocked
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account blocked")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
    user.last_login_at = datetime.now(UTC)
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


@router.post(
    "/forgot-password",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_emails)],
)
def forgot_password(
    data: EmailIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    mailer: Mailer | None = Depends(get_mailer),
) -> Message:
    """Email a password reset link. Same answer whether or not the email is registered."""
    user = _find_user(db, data.email)
    if user is not None and user.is_active:
        token = issue_token(db, user, TokenPurpose.RESET_PASSWORD)
        send_later(background, mailer, reset_password_email(user.email, user.name, token))
    return CHECK_YOUR_EMAIL


@router.post("/reset-password", response_model=UserOut)
def reset_password(data: PasswordReset, response: Response, db: Session = Depends(get_db)) -> User:
    """Set a new password from the emailed link. Logs out every other device, and logs in here."""
    user = consume_token(db, data.token, TokenPurpose.RESET_PASSWORD)
    if user is None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired link")
    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account blocked")
    now = datetime.now(UTC)
    user.password_hash = hash_password(data.password)
    user.token_version += 1
    # The link arrived by email, so the address is confirmed too
    if user.email_verified_at is None:
        user.email_verified_at = now
    user.last_login_at = now
    db.commit()
    db.refresh(user)
    failed_logins_per_email.reset_key(user.email)
    set_login_cookie(response, user)
    return user
