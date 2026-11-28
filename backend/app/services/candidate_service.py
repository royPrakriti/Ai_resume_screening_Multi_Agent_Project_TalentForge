from sqlalchemy.orm import Session

from app.models import CandidateProfile, User
from app.schemas.candidate import CandidateProfileOut, CandidateProfileUpdate


def profile_out(user: User, profile: CandidateProfile | None) -> CandidateProfileOut:
    return CandidateProfileOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=profile.phone if profile else None,
        location=profile.location if profile else None,
        headline=profile.headline if profile else None,
        years_experience=profile.years_experience if profile else None,
        summary=profile.summary if profile else None,
        linkedin_url=profile.linkedin_url if profile else None,
        updated_at=profile.updated_at if profile else None,
    )


def _get_or_create_profile(db: Session, user: User) -> CandidateProfile:
    profile = db.get(CandidateProfile, user.id)
    if profile is None:
        profile = CandidateProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def get_my_profile(db: Session, user: User) -> CandidateProfileOut:
    return profile_out(user, db.get(CandidateProfile, user.id))


def update_my_profile(db: Session, user: User, data: CandidateProfileUpdate) -> CandidateProfileOut:
    profile = _get_or_create_profile(db, user)
    changes = data.model_dump(exclude_unset=True)
    if "full_name" in changes and changes["full_name"]:
        user.full_name = changes.pop("full_name").strip()
    else:
        changes.pop("full_name", None)
    for field, value in changes.items():
        setattr(profile, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(profile)
    db.refresh(user)
    return profile_out(user, profile)
