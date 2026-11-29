"""In-app notifications. Duplicates are impossible thanks to the unique dedupe_key."""

from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.exceptions import not_found
from app.models import Notification, User
from app.models.enums import UserRole


def notify(db: Session, user_id: int, type_: str, title: str, message: str, dedupe_key: str,
           link: str | None = None) -> bool:
    """Add a notification inside the caller's transaction. Returns False if it already existed.

    The caller commits. ON CONFLICT DO NOTHING means a repeated call is silently ignored.
    """
    statement = (
        insert(Notification)
        .values(user_id=user_id, type=type_, title=title, message=message, link=link, dedupe_key=dedupe_key)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.id)
    )
    return db.scalar(statement) is not None  # no row returned = it already existed


def recruiter_id(db: Session) -> int | None:
    """There is one recruiter account initially; notifications for the recruiter go to it."""
    return db.scalar(
        select(User.id).where(User.role == UserRole.RECRUITER, User.is_active.is_(True)).order_by(User.id).limit(1)
    )


def notify_recruiter(db: Session, type_: str, title: str, message: str, dedupe_key: str,
                     link: str | None = None) -> bool:
    rid = recruiter_id(db)
    if rid is None:
        return False
    return notify(db, rid, type_, title, message, dedupe_key, link)


def list_notifications(db: Session, user: User, unread_only: bool, page: int, page_size: int):
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return items, total


def unread_count(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count()).where(Notification.user_id == user.id, Notification.is_read.is_(False))
    )


def mark_read(db: Session, user: User, notification_id: int) -> Notification:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise not_found("Notification")
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
    return notification


def mark_all_read(db: Session, user: User) -> int:
    result = db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    db.commit()
    return result.rowcount
