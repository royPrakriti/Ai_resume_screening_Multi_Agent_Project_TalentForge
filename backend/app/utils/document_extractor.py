"""Extract plain text from PDF and DOCX resumes."""

import io
import logging
import re

import docx
from pypdf import PdfReader

from app.exceptions import AppError
from app.utils.file_validator import DOCX_TYPE, PDF_TYPE

logger = logging.getLogger(__name__)

MIN_TEXT_CHARACTERS = 100  # non-whitespace characters needed for a usable resume


def extract_text(content: bytes, content_type: str) -> str:
    """Return cleaned resume text. Raises RESUME_UNREADABLE instead of crashing on bad files."""
    try:
        if content_type == PDF_TYPE:
            text = _extract_pdf(content)
        elif content_type == DOCX_TYPE:
            text = _extract_docx(content)
        else:
            raise AppError(415, "UNSUPPORTED_FILE_TYPE", "Only PDF and DOCX resumes are accepted.")
    except AppError:
        raise
    except Exception:
        logger.warning("Resume text extraction failed", exc_info=True)
        raise AppError(422, "RESUME_UNREADABLE", "The resume could not be read. Please upload a different file.")

    text = _clean(text)
    if len(re.sub(r"\s", "", text)) < MIN_TEXT_CHARACTERS:
        raise AppError(
            422,
            "RESUME_UNREADABLE",
            "Not enough text could be read from this resume. If it is a scanned image, "
            "please upload a text-based PDF or a DOCX file.",
        )
    return text


def _extract_pdf(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx(content: bytes) -> str:
    document = docx.Document(io.BytesIO(content))
    lines = [paragraph.text for paragraph in document.paragraphs]
    # Many resumes put content inside tables
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(lines)


def _clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()
