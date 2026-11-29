"""Private resume file storage on disk.

Files are saved under backend/storage/resumes with random names. They are never served as
static files: the only way to download one is the authenticated resume endpoint.
"""

import uuid
from pathlib import Path

from app.config import settings

EXTENSIONS = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


def _storage_dir() -> Path:
    directory = Path(settings.RESUME_STORAGE_DIR)
    directory.mkdir(parents=True, exist_ok=True)  # created automatically when missing
    return directory


def save_resume(content: bytes, content_type: str) -> str:
    """Save the file and return its stored (random) file name."""
    stored_filename = f"{uuid.uuid4().hex}{EXTENSIONS[content_type]}"
    (_storage_dir() / stored_filename).write_bytes(content)
    return stored_filename


def resume_path(stored_filename: str) -> Path:
    return _storage_dir() / stored_filename


def delete_resume(stored_filename: str) -> None:
    """Used only to clean up a file whose database record could not be saved."""
    resume_path(stored_filename).unlink(missing_ok=True)
