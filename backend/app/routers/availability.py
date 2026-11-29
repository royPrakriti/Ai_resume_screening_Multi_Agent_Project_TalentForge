from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_recruiter
from app.models import User
from app.schemas.availability import AvailabilityCreate, AvailabilityOut
from app.services import availability_service

router = APIRouter(prefix="/availability", tags=["Availability"])


@router.get("", response_model=list[AvailabilityOut])
def list_slots(start: datetime | None = Query(None, alias="from"), end: datetime | None = Query(None, alias="to"),
               include_inactive: bool = False, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return availability_service.list_slots(db, start, end, include_inactive)


@router.post("", response_model=AvailabilityOut, status_code=status.HTTP_201_CREATED)
def create_slot(data: AvailabilityCreate, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return availability_service.create_slot(db, data)


@router.delete("/{slot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_slot(slot_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    availability_service.delete_slot(db, slot_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
