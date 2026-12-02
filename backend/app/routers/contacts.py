"""Contacts of the logged-in user: list, add, view, edit and delete."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import get_current_user
from app.database import get_db
from app.models import Contact, Event, User
from app.ownership import get_owned_contact
from app.schemas import ContactCreate, ContactOut, ContactUpdate

router = APIRouter(prefix="/contacts", tags=["contacts"])


@router.get("", response_model=list[ContactOut])
def list_contacts(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[Contact]:
    return list(
        db.scalars(
            select(Contact)
            .where(Contact.user_id == user.id)
            .options(selectinload(Contact.events).selectinload(Event.reminder_rules))
            .order_by(Contact.name, Contact.id)
        )
    )


@router.post("", response_model=ContactOut, status_code=status.HTTP_201_CREATED)
def create_contact(
    data: ContactCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Contact:
    contact = Contact(user_id=user.id, **data.model_dump())
    db.add(contact)
    db.commit()
    return get_owned_contact(db, user, contact.id)


@router.get("/{contact_id}", response_model=ContactOut)
def read_contact(
    contact_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Contact:
    return get_owned_contact(db, user, contact_id)


@router.patch("/{contact_id}", response_model=ContactOut)
def update_contact(
    contact_id: int,
    data: ContactUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Contact:
    contact = get_owned_contact(db, user, contact_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "name" and value is None:
            continue  # an explicit null does not clear a required field
        setattr(contact, field, value)
    db.commit()
    return contact


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(
    contact_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete the contact, together with all its events and reminder rules."""
    db.delete(get_owned_contact(db, user, contact_id))
    db.commit()
