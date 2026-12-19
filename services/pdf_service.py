import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from typing import Dict, Generator, List, Optional, Tuple

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from config import (
    ALLOWED_EXTENSIONS,
    CHUNK_CHAR_SIZE,
    CHUNK_OVERLAP_CHARS,
    SCANNED_CHARS_PER_PAGE_THRESHOLD,
)

PDF_MAGIC_HEADER = b"%PDF-"


class PDFValidationError(ValueError):
    """Raised when an uploaded file fails PDF validation."""


def is_allowed_extension(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def sanitize_filename(filename: str, default: str = "document.pdf") -> str:
    cleaned = secure_filename(filename or default)
    return cleaned or default


def validate_pdf_header(filepath: str) -> None:
    try:
        with open(filepath, "rb") as f:
            header = f.read(1024)
    except OSError as exc:
        raise PDFValidationError(f"Could not read uploaded file: {exc}") from exc

    if not header:
        raise PDFValidationError("The uploaded file is empty.")
    if PDF_MAGIC_HEADER not in header:
        raise PDFValidationError(
            "Invalid file format. Please upload a real PDF file (.pdf)."
        )


@contextmanager
def temporary_upload(file_storage: FileStorage) -> Generator[Tuple[str, str], None, None]:
    """
    Saves an uploaded FileStorage to a unique temporary file, validates it is a PDF,
    yields (temp_path, original_display_name), and guarantees deletion afterwards.
    """
    if not file_storage or not file_storage.filename:
        raise PDFValidationError("Please choose a PDF file to upload.")

    original_name = os.path.basename(file_storage.filename)
    if not is_allowed_extension(original_name):
        raise PDFValidationError(
            f"Unsupported file type '{os.path.splitext(original_name)[1] or 'unknown'}'. "
            "Only PDF (.pdf) files are accepted."
        )

    safe_name = sanitize_filename(original_name)
    temp_dir = tempfile.mkdtemp(prefix="pdfstudio_")
    temp_path = os.path.join(temp_dir, f"{uuid.uuid4().hex}_{safe_name}")

    try:
        file_storage.save(temp_path)
        validate_pdf_header(temp_path)
        yield temp_path, original_name
    finally:
        # Privacy guarantee: always delete uploaded file immediately after processing
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            if os.path.isdir(temp_dir):
                os.rmdir(temp_dir)
        except OSError:
            pass


@contextmanager
def temporary_multi_uploads(files: List[FileStorage]) -> Generator[List[Tuple[str, str]], None, None]:
    """Saves multiple uploaded PDFs in a temp folder and guarantees cleanup."""
    valid_files = [f for f in files if f and f.filename]
    if not valid_files:
        raise PDFValidationError("Please upload at least one PDF file.")

    temp_dir = tempfile.mkdtemp(prefix="pdfstudio_multi_")
    saved: List[Tuple[str, str]] = []
    try:
        for file_storage in valid_files:
            original_name = os.path.basename(file_storage.filename)
            if not is_allowed_extension(original_name):
                raise PDFValidationError(
                    f"'{original_name}' is not a PDF file. Please upload only .pdf files."
                )
            safe_name = sanitize_filename(original_name)
            path = os.path.join(temp_dir, f"{uuid.uuid4().hex}_{safe_name}")
            file_storage.save(path)
            validate_pdf_header(path)
            saved.append((path, original_name))
        yield saved
    finally:
        for path, _ in saved:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
        try:
            if os.path.isdir(temp_dir):
                for leftover in os.listdir(temp_dir):
                    os.remove(os.path.join(temp_dir, leftover))
                os.rmdir(temp_dir)
        except OSError:
            pass


def extract_pages(pdf_path: str) -> Dict:
    """
    Extracts text per page and detects whether the PDF appears scanned/image-only.
    Raises PDFValidationError on encrypted or corrupted PDFs with a clear message.
    """
    try:
        reader = PdfReader(pdf_path)
    except (PdfReadError, Exception) as exc:
        raise PDFValidationError(
            "This PDF appears corrupted or unreadable. Please try another file."
        ) from exc

    if reader.is_encrypted:
        try:
            decrypted = reader.decrypt("")
            if not decrypted:
                raise PDFValidationError(
                    "This PDF is password-protected. Please unlock it first and upload again."
                )
        except PDFValidationError:
            raise
        except Exception as exc:
            raise PDFValidationError(
                "This PDF is password-protected and cannot be read."
            ) from exc

    page_count = len(reader.pages)
    if page_count == 0:
        raise PDFValidationError("This PDF contains 0 pages.")

    pages: List[Dict] = []
    total_chars = 0
    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception:
            raw_text = ""
        cleaned = re.sub(r"[ \t]+", " ", raw_text).strip()
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        total_chars += len(cleaned)
        pages.append({"page": idx, "text": cleaned, "char_count": len(cleaned)})

    avg_chars = total_chars / max(page_count, 1)
    is_scanned = total_chars < 50 or avg_chars < SCANNED_CHARS_PER_PAGE_THRESHOLD

    full_text = "\n\n".join(
        f"[Page {p['page']}]\n{p['text']}" for p in pages if p["text"]
    )

    return {
        "page_count": page_count,
        "pages": pages,
        "total_chars": total_chars,
        "is_scanned": is_scanned,
        "full_text": full_text,
        "file_size_bytes": os.path.getsize(pdf_path),
    }


def format_pages_text(pages: List[Dict], start_page: int = 1, end_page: Optional[int] = None) -> str:
    """Builds page-labeled text for a given inclusive 1-based page range."""
    end = end_page or len(pages)
    selected = [p for p in pages if start_page <= p["page"] <= end and p.get("text")]
    return "\n\n".join(f"[Page {p['page']}]\n{p['text']}" for p in selected)


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_CHAR_SIZE,
    overlap: int = CHUNK_OVERLAP_CHARS,
) -> List[str]:
    """Splits large documents into overlapping chunks along paragraph boundaries."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            split_at = text.rfind("\n\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = text.rfind(". ", start + chunk_size // 2, end)
            if split_at != -1:
                end = split_at + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks


def parse_page_range(range_str: str, total_pages: int) -> List[int]:
    """
    Parses a 1-based page range string such as '1-3, 5, 7-9' into sorted unique page numbers.
    """
    if not range_str or not range_str.strip():
        return list(range(1, total_pages + 1))

    pages = set()
    tokens = [t.strip() for t in range_str.split(",") if t.strip()]
    for token in tokens:
        if "-" in token:
            parts = token.split("-", 1)
            if len(parts) != 2 or not parts[0].strip().isdigit() or not parts[1].strip().isdigit():
                raise PDFValidationError(f"Invalid page range '{token}'. Use format like 1-3, 5.")
            start, end = int(parts[0]), int(parts[1])
            if start < 1 or end < start or end > total_pages:
                raise PDFValidationError(
                    f"Page range '{token}' is out of bounds (PDF has {total_pages} pages)."
                )
            pages.update(range(start, end + 1))
        else:
            if not token.isdigit():
                raise PDFValidationError(f"Invalid page number '{token}'.")
            num = int(token)
            if num < 1 or num > total_pages:
                raise PDFValidationError(
                    f"Page {num} is out of bounds (PDF has {total_pages} pages)."
                )
            pages.add(num)

    if not pages:
        raise PDFValidationError("Please specify at least one valid page number.")
    return sorted(pages)


def build_ocr_pages_from_text(ocr_text: str, page_count: int) -> List[Dict]:
    """Converts Gemini OCR output with [Page N] markers into structured page dicts."""
    pattern = re.compile(r"\[Page\s+(\d+)\]\s*", re.IGNORECASE)
    parts = pattern.split(ocr_text or "")
    pages_map: Dict[int, str] = {}

    if len(parts) >= 3:
        for i in range(1, len(parts), 2):
            try:
                pnum = int(parts[i])
                content = parts[i + 1].strip()
                pages_map[pnum] = content
            except (ValueError, IndexError):
                continue
        pages = []
        for idx in range(1, max(page_count, max(pages_map.keys(), default=1)) + 1):
            t = pages_map.get(idx, "")
            pages.append({"page": idx, "text": t, "char_count": len(t)})
        return pages

    # Fallback: place all OCR text on page 1..N evenly or on page 1
    cleaned = (ocr_text or "").strip()
    if page_count == 1 or not cleaned:
        return [{"page": 1, "text": cleaned, "char_count": len(cleaned)}]

    pages = [{"page": 1, "text": cleaned, "char_count": len(cleaned)}]
    for idx in range(2, page_count + 1):
        pages.append({"page": idx, "text": "", "char_count": 0})
    return pages
