# from fastapi import APIRouter, Depends, status
# from sqlalchemy.orm import Session

# from app.dependencies import get_current_user, get_db
# from app.models import User
# from app.schemas.auth import LoginRequest, RegisterRequest, TokenOut, UserOut
# from app.services import auth_service

# router = APIRouter(prefix="/auth", tags=["Auth"])


# @router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
# def register(data: RegisterRequest, db: Session = Depends(get_db)):
#     """Public candidate sign-up."""
#     return auth_service.register_candidate(db, data)


# @router.post("/login", response_model=TokenOut)
# def login(data: LoginRequest, db: Session = Depends(get_db)):
#     return auth_service.login(db, data)


# @router.get("/me", response_model=UserOut)
# def me(user: User = Depends(get_current_user)):
#     return user

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db, get_optional_user
from app.exceptions import AppError
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenOut, UserOut
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, current_user: User | None = Depends(get_optional_user),
             db: Session = Depends(get_db)):
    """Candidate self sign-up. Only allowed when nobody is logged in."""
    if current_user is not None:
        raise AppError(403, "FORBIDDEN",
                       "You are already logged in. Candidates create their own accounts; log out first.")
    return auth_service.register_candidate(db, data)


@router.post("/login", response_model=TokenOut)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    return auth_service.login(db, data)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user