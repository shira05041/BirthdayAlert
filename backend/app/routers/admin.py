"""User management, for admins only (see User.is_admin).

The admin sees account details and counts, never a user's contacts or events.
Every action that changes an account is written to the audit log.
"""

from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.account_emails import reset_password_email, verification_email
from app.auth import get_current_admin
from app.database import get_db
from app.mailer import Mailer
from app.models import AdminAuditLog, Contact, Event, ReminderSent, TokenPurpose, User
from app.notifications import get_mailer, send_later
from app.schemas import AdminDeleteUser, AdminStats, AdminUserOut, AdminUserPage, AuditPage
from app.tokens import issue_token

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_admin)])

UserStatus = Literal["all", "verified", "unverified", "blocked"]


def _count(db: Session, query: Select) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery()))


def _with_counts(db: Session, users: list[User]) -> list[AdminUserOut]:
    ids = [user.id for user in users]
    contacts = dict(
        db.execute(
            select(Contact.user_id, func.count()).where(Contact.user_id.in_(ids)).group_by(Contact.user_id)
        ).all()
    )
    events = dict(
        db.execute(
            select(Contact.user_id, func.count(Event.id))
            .join(Event, Event.contact_id == Contact.id)
            .where(Contact.user_id.in_(ids))
            .group_by(Contact.user_id)
        ).all()
    )
    return [
        AdminUserOut.model_validate(user).model_copy(
            update={"contact_count": contacts.get(user.id, 0), "event_count": events.get(user.id, 0)}
        )
        for user in users
    ]


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _get_changeable_user(db: Session, user_id: int, admin: User) -> User:
    """A user the admin may block or delete: not themselves and not another admin."""
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot change your own account here")
    if user.is_admin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot change an admin")
    return user


def _audit(db: Session, admin: User, action: str, target: User) -> None:
    db.add(AdminAuditLog(admin_email=admin.email, action=action, target_user_id=target.id, target_email=target.email))


# ---------------------------------------------------------------- reading


@router.get("/users", response_model=AdminUserPage)
def list_users(
    q: str = Query("", max_length=100, description="Part of the email or name"),
    status_filter: UserStatus = Query("all", alias="status"),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AdminUserPage:
    query = select(User)
    if q.strip():
        term = q.strip()
        query = query.where(or_(User.email.icontains(term, autoescape=True), User.name.icontains(term, autoescape=True)))
    if status_filter == "verified":
        query = query.where(User.email_verified_at.is_not(None), User.is_active)
    elif status_filter == "unverified":
        query = query.where(User.email_verified_at.is_(None), User.is_active)
    elif status_filter == "blocked":
        query = query.where(User.is_active.is_(False))

    total = _count(db, query)
    users = list(db.scalars(query.order_by(User.created_at.desc(), User.id.desc()).offset(offset).limit(limit)))
    return AdminUserPage(items=_with_counts(db, users), total=total)


@router.get("/users/{user_id}", response_model=AdminUserOut)
def get_user(user_id: int, db: Session = Depends(get_db)) -> AdminUserOut:
    return _with_counts(db, [_get_user(db, user_id)])[0]


@router.get("/stats", response_model=AdminStats)
def stats(db: Session = Depends(get_db)) -> AdminStats:
    def count(*where) -> int:
        return db.scalar(select(func.count()).select_from(User).where(*where))

    since = datetime.now(UTC) - timedelta(days=30)
    return AdminStats(
        users=count(),
        verified=count(User.email_verified_at.is_not(None), User.is_active),
        unverified=count(User.email_verified_at.is_(None), User.is_active),
        blocked=count(User.is_active.is_(False)),
        contacts=db.scalar(select(func.count()).select_from(Contact)),
        events=db.scalar(select(func.count()).select_from(Event)),
        reminders_sent_30_days=db.scalar(
            select(func.count()).select_from(ReminderSent).where(ReminderSent.sent_at >= since)
        ),
    )


@router.get("/audit", response_model=AuditPage)
def audit_log(
    offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)
) -> AuditPage:
    query = select(AdminAuditLog)
    items = list(
        db.scalars(query.order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc()).offset(offset).limit(limit))
    )
    return AuditPage(items=items, total=_count(db, query))


# ---------------------------------------------------------------- actions


@router.post("/users/{user_id}/block", response_model=AdminUserOut)
def block_user(user_id: int, admin: User = Depends(get_current_admin), db: Session = Depends(get_db)) -> AdminUserOut:
    """Block the account: no login, no reminders, and every device is logged out. Data is kept."""
    user = _get_changeable_user(db, user_id, admin)
    if user.is_active:
        user.is_active = False
        user.token_version += 1
        _audit(db, admin, "block", user)
        db.commit()
    return get_user(user_id, db)


@router.post("/users/{user_id}/unblock", response_model=AdminUserOut)
def unblock_user(user_id: int, admin: User = Depends(get_current_admin), db: Session = Depends(get_db)) -> AdminUserOut:
    user = _get_changeable_user(db, user_id, admin)
    if not user.is_active:
        user.is_active = True
        _audit(db, admin, "unblock", user)
        db.commit()
    return get_user(user_id, db)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    data: AdminDeleteUser,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    """Delete the account with all its data. The admin must type the user's email to confirm."""
    user = _get_changeable_user(db, user_id, admin)
    if data.confirm_email != user.email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The email does not match")
    _audit(db, admin, "delete", user)
    db.delete(user)
    db.commit()


@router.post("/users/{user_id}/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
def resend_verification(
    user_id: int,
    background: BackgroundTasks,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
    mailer: Mailer | None = Depends(get_mailer),
) -> None:
    user = _get_user(db, user_id)
    if user.email_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Already verified")
    _audit(db, admin, "resend_verification", user)
    token = issue_token(db, user, TokenPurpose.VERIFY_EMAIL)  # commits the audit entry too
    send_later(background, mailer, verification_email(user.email, user.name, token))


@router.post("/users/{user_id}/send-reset", status_code=status.HTTP_204_NO_CONTENT)
def send_password_reset(
    user_id: int,
    background: BackgroundTasks,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
    mailer: Mailer | None = Depends(get_mailer),
) -> None:
    """Email the user a password reset link. The admin never sees or sets the password."""
    user = _get_user(db, user_id)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User is blocked")
    _audit(db, admin, "send_reset", user)
    token = issue_token(db, user, TokenPurpose.RESET_PASSWORD)
    send_later(background, mailer, reset_password_email(user.email, user.name, token))
