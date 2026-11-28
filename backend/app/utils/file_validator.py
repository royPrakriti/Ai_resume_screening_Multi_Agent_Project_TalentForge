"""Resume file validation: extension, size and real file content (CONTRACTS.md section 7.5)."""

import io
import zipfile

from app.config import settings
from app.exceptions import AppError

PDF_TYPE = "application/pdf"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def validate_resume_file(filename: str, content: bytes) -> str:
    """Check the file and return its content type. Raises AppError if it is not acceptable."""
    if len(content) > settings.max_resume_bytes:
        raise AppError(413, "FILE_TOO_LARGE", f"Resume must be {settings.MAX_RESUME_MB} MB or smaller.")
    if len(content) == 0:
        raise AppError(422, "RESUME_UNREADABLE", "The uploaded file is empty.")

    name = (filename or "").lower()
    if name.endswith(".pdf"):
        # Every real PDF starts with "%PDF-" (a renamed .exe or image would not)
        if not content.startswith(b"%PDF-"):
            raise AppError(415, "UNSUPPORTED_FILE_TYPE", "This file is not a valid PDF.")
        return PDF_TYPE

    if name.endswith(".docx"):
        # A DOCX file is a ZIP archive that contains word/document.xml
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise AppError(415, "UNSUPPORTED_FILE_TYPE", "This file is not a valid DOCX document.")
        except zipfile.BadZipFile:
            raise AppError(415, "UNSUPPORTED_FILE_TYPE", "This file is not a valid DOCX document.")
        return DOCX_TYPE

    raise AppError(415, "UNSUPPORTED_FILE_TYPE", "Only PDF and DOCX resumes are accepted.")
