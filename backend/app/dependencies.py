"""Shared FastAPI dependencies: database session and role checks."""

from collections.abc import Iterator

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.exceptions import AppError
from app.models import User
from app.models.enums import UserRole
from app.utils.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    """One database session per request, always closed afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise AppError(401, "UNAUTHORIZED", "Please log in.")
    claims = decode_access_token(credentials.credentials)
    if not claims:
        raise AppError(401, "UNAUTHORIZED", "Your session is invalid or has expired. Please log in again.")
    user = db.get(User, int(claims["sub"]))
    if user is None:
        raise AppError(401, "UNAUTHORIZED", "Your session is invalid. Please log in again.")
    if not user.is_active:
        raise AppError(403, "FORBIDDEN", "This account is inactive.")
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """For public endpoints that show more to logged-in users (e.g. job lists)."""
    if credentials is None:
        return None
    claims = decode_access_token(credentials.credentials)
    if not claims:
        return None
    user = db.get(User, int(claims["sub"]))
    return user if user and user.is_active else None


def require_recruiter(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.RECRUITER:
        raise AppError(403, "FORBIDDEN", "Only the recruiter can do this.")
    return user


def require_candidate(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.CANDIDATE:
        raise AppError(403, "FORBIDDEN", "Only candidates can do this.")
    return user
