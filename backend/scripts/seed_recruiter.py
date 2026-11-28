"""Create (or reset the password of) the single recruiter account.

Run from the backend folder with the virtual environment active:
    python -m scripts.seed_recruiter

You will be asked for the details; the password is typed hidden and never stored in code.
"""

import getpass
import sys

from sqlalchemy import select

import app.models  # noqa: F401
from app.database import Base, SessionLocal, engine
from app.models import User
from app.models.enums import UserRole
from app.utils.security import hash_password


def main() -> None:
    Base.metadata.create_all(engine)
    email = input("Recruiter email: ").strip().lower()
    full_name = input("Recruiter full name: ").strip() or "Recruiter"
    password = getpass.getpass("Password (min 8 characters, hidden): ")
    if "@" not in email or len(password) < 8:
        sys.exit("A valid email and a password of at least 8 characters are required.")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user and user.role != UserRole.RECRUITER:
            sys.exit("That email belongs to a candidate account. Use a different email.")
        if user:
            user.password_hash = hash_password(password)
            user.full_name = full_name
            print(f"Updated recruiter {email}")
        else:
            db.add(User(email=email, full_name=full_name, role=UserRole.RECRUITER,
                        password_hash=hash_password(password), is_active=True))
            print(f"Created recruiter {email}")
        db.commit()


if __name__ == "__main__":
    main()
