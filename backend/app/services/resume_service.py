"""Resume validation, text extraction and secure storage."""

import hashlib
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import AppError, not_found
from app.models import Application, Resume, User
from app.models.enums import UserRole
from app.utils import storage
from app.utils.document_extractor import extract_text
from app.utils.file_validator import validate_resume_file


@dataclass
class PreparedResume:
    original_filename: str
    stored_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    extracted_text: str


async def read_upload(upload: UploadFile) -> bytes:
    """Read at most MAX+1 bytes, so a huge file is rejected without loading it all into memory."""
    content = await upload.read(settings.max_resume_bytes + 1)
    if len(content) > settings.max_resume_bytes:
        raise AppError(413, "FILE_TOO_LARGE", f"Resume must be {settings.MAX_RESUME_MB} MB or smaller.")
    return content


def prepare_resume(filename: str, content: bytes) -> PreparedResume:
    """Validate, extract text and store the file. Raises a clear AppError for any bad file."""
    content_type = validate_resume_file(filename, content)
    text = extract_text(content, content_type)  # unreadable files raise RESUME_UNREADABLE, never crash
    stored = storage.save_resume(content, content_type)
    safe_name = (filename or "resume").replace("\\", "/").split("/")[-1][:255]
    return PreparedResume(safe_name, stored, content_type, len(content), hashlib.sha256(content).hexdigest(), text)


def get_resume_file(db: Session, user: User, application_id: int) -> tuple[str, str, str]:
    """(path, download name, content type) — only for the recruiter or the owning candidate."""
    application = db.get(Application, application_id)
    if application is None or (user.role != UserRole.RECRUITER and application.candidate_id != user.id):
        raise not_found("Resume")
    resume = db.query(Resume).filter(Resume.application_id == application_id).one_or_none()
    if resume is None:
        raise not_found("Resume")
    path = storage.resume_path(resume.stored_filename)
    if not path.exists():
        raise not_found("Resume file")
    return str(path), resume.original_filename, resume.content_type
