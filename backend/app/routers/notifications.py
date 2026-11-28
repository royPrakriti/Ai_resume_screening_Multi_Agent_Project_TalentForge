from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.models import User
from app.schemas.common import Page
from app.schemas.notification import NotificationOut, UnreadCount, UpdatedCount
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=Page[NotificationOut])
def list_notifications(unread_only: bool = False, page: int = Query(1, ge=1),
                       page_size: int = Query(20, ge=1, le=100),
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items, total = notification_service.list_notifications(db, user, unread_only, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return UnreadCount(unread=notification_service.unread_count(db, user))


@router.post("/read-all", response_model=UpdatedCount)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return UpdatedCount(updated=notification_service.mark_all_read(db, user))


@router.post("/{notification_id}/read", response_model=NotificationOut)
def read_one(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return notification_service.mark_read(db, user, notification_id)
