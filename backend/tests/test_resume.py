import pytest

from app.config import settings
from app.exceptions import AppError
from app.utils.document_extractor import extract_text
from app.utils.file_validator import DOCX_TYPE, PDF_TYPE, validate_resume_file
from conftest import RESUME_LINES, make_docx, make_pdf


def test_pdf_and_docx_text_extraction():
    pdf_text = extract_text(make_pdf(), validate_resume_file("cv.pdf", make_pdf()))
    docx_text = extract_text(make_docx(), validate_resume_file("cv.docx", make_docx()))
    for text in (pdf_text, docx_text):
        assert "Python backend development" in text
        assert "REST API" in text


def test_rejects_renamed_and_unsupported_files():
    with pytest.raises(AppError) as error:
        validate_resume_file("cv.pdf", b"MZ\x90\x00 this is really an exe")
    assert error.value.code == "UNSUPPORTED_FILE_TYPE"
    with pytest.raises(AppError) as error:
        validate_resume_file("cv.docx", b"not a zip file")
    assert error.value.code == "UNSUPPORTED_FILE_TYPE"
    with pytest.raises(AppError) as error:
        validate_resume_file("cv.txt", b"plain text")
    assert error.value.code == "UNSUPPORTED_FILE_TYPE"


def test_rejects_empty_and_too_large(monkeypatch):
    with pytest.raises(AppError) as error:
        validate_resume_file("cv.pdf", b"")
    assert error.value.code == "RESUME_UNREADABLE"
    monkeypatch.setattr(settings, "MAX_RESUME_MB", 1)
    with pytest.raises(AppError) as error:
        validate_resume_file("cv.pdf", b"%PDF-" + b"0" * (1024 * 1024 + 1))
    assert error.value.code == "FILE_TOO_LARGE"


def test_unreadable_resume_does_not_crash():
    # Valid DOCX but almost no text (like a scanned image)
    content = make_docx(["Hi"])
    with pytest.raises(AppError) as error:
        extract_text(content, DOCX_TYPE)
    assert error.value.code == "RESUME_UNREADABLE"
    # Corrupted PDF body
    with pytest.raises(AppError) as error:
        extract_text(b"%PDF-1.4 garbage garbage", PDF_TYPE)
    assert error.value.code == "RESUME_UNREADABLE"


def test_sample_lines_are_long_enough():
    assert sum(len(line) for line in RESUME_LINES) > 100
