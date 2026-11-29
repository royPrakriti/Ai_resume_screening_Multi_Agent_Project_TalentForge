from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import AppError
from app.models import CandidateProfile, User
from app.models.enums import UserRole
from app.schemas.auth import LoginRequest, RegisterRequest
from app.utils.security import create_access_token, hash_password, verify_password


def register_candidate(db: Session, data: RegisterRequest) -> User:
    """Public sign-up always creates a candidate. The recruiter is created by scripts/seed_recruiter.py."""
    email = data.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise AppError(409, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists.")

    user = User(email=email, password_hash=hash_password(data.password), role=UserRole.CANDIDATE,
                full_name=data.full_name)
    db.add(user)
    db.flush()  # gives user.id
    db.add(CandidateProfile(user_id=user.id))  # empty profile, filled in later
    try:
        db.commit()
    except IntegrityError:  # two sign-ups with the same email at the same moment
        db.rollback()
        raise AppError(409, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists.")
    db.refresh(user)
    return user


def login(db: Session, data: LoginRequest) -> dict:
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None or not verify_password(data.password, user.password_hash):
        raise AppError(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
    if not user.is_active:
        raise AppError(403, "FORBIDDEN", "This account is inactive.")
    return {
        "access_token": create_access_token(user.id, user.role),
        "token_type": "bearer",
        "expires_in": settings.JWT_EXPIRE_MINUTES * 60,
        "user": user,
    }
