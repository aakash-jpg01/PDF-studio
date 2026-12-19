import io
import os
import zipfile
from typing import Dict, List, Tuple

from docx import Document
from docx.shared import Pt, RGBColor
from pypdf import PdfReader, PdfWriter

from services.pdf_service import PDFValidationError, extract_pages, parse_page_range


def merge_pdfs(file_paths: List[str]) -> bytes:
    """Merges multiple PDFs in the given order and returns resulting PDF bytes."""
    if len(file_paths) < 2:
        raise PDFValidationError("Please upload at least 2 PDF files to merge.")

    writer = PdfWriter()
    try:
        for path in file_paths:
            reader = PdfReader(path)
            if reader.is_encrypted and not reader.decrypt(""):
                raise PDFValidationError("One of the PDFs is password-protected. Please unlock it first.")
            for page in reader.pages:
                writer.add_page(page)

        buf = io.BytesIO()
        writer.write(buf)
        buf.seek(0)
        return buf.read()
    except PDFValidationError:
        raise
    except Exception as exc:
        raise PDFValidationError(f"Could not merge PDFs: {exc}") from exc


def split_pdf(pdf_path: str, mode: str = "range", range_str: str = "") -> Tuple[bytes, str, str]:
    """
    Splits a PDF either by extracting a page range into a single PDF,
    or splitting every page into individual PDFs bundled inside a ZIP.
    Returns (file_bytes, mimetype, filename).
    """
    reader = PdfReader(pdf_path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise PDFValidationError("This PDF is password-protected. Please unlock it first.")

    total = len(reader.pages)
    if mode == "all":
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for idx, page in enumerate(reader.pages, start=1):
                w = PdfWriter()
                w.add_page(page)
                page_buf = io.BytesIO()
                w.write(page_buf)
                zf.writestr(f"page_{idx:03d}.pdf", page_buf.getvalue())
        zip_buf.seek(0)
        return zip_buf.read(), "application/zip", "split_pages.zip"

    selected_pages = parse_page_range(range_str, total)
    writer = PdfWriter()
    for pnum in selected_pages:
        writer.add_page(reader.pages[pnum - 1])
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return buf.read(), "application/pdf", "split_extract.pdf"


def compress_pdf(pdf_path: str, level: str = "balanced") -> Dict:
    """
    Compresses a PDF using PyMuPDF (if available) for strong image/stream optimization,
    or pypdf content-stream compression as a clean fallback.
    """
    original_size = os.path.getsize(pdf_path)

    # Try PyMuPDF first for superior compression
    try:
        import pymupdf

        doc = pymupdf.open(pdf_path)
        if doc.is_encrypted:
            doc.close()
            raise PDFValidationError("This PDF is password-protected. Please unlock it first.")

        # Re-encode oversized embedded images for strong/balanced compression
        if level in {"balanced", "strong"}:
            max_dim = 1200 if level == "strong" else 1800
            quality = 55 if level == "strong" else 75
            seen_xrefs = set()
            for page in doc:
                for img in page.get_images(full=True):
                    xref = img[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    try:
                        from PIL import Image

                        extracted = doc.extract_image(xref)
                        img_bytes = extracted.get("image")
                        if not img_bytes or len(img_bytes) < 25000:
                            continue
                        pil_img = Image.open(io.BytesIO(img_bytes))
                        if pil_img.mode not in ("RGB", "L"):
                            pil_img = pil_img.convert("RGB")
                        if max(pil_img.size) > max_dim:
                            pil_img.thumbnail((max_dim, max_dim))
                        out = io.BytesIO()
                        pil_img.save(out, format="JPEG", quality=quality, optimize=True)
                        new_bytes = out.getvalue()
                        if len(new_bytes) < len(img_bytes):
                            page.replace_image(xref, stream=new_bytes)
                    except Exception:
                        continue

        buf = io.BytesIO()
        doc.save(
            buf,
            garbage=4,
            deflate=True,
            clean=True,
        )
        doc.close()
        compressed_bytes = buf.getvalue()
    except PDFValidationError:
        raise
    except ImportError:
        # Clean pypdf fallback if PyMuPDF is unavailable
        reader = PdfReader(pdf_path)
        writer = PdfWriter()
        for page in reader.pages:
            try:
                page.compress_content_streams()
            except Exception:
                pass
            writer.add_page(page)
        writer.add_metadata(reader.metadata or {})
        buf = io.BytesIO()
        writer.write(buf)
        compressed_bytes = buf.getvalue()

    new_size = len(compressed_bytes)
    saved_bytes = max(original_size - new_size, 0)
    saved_pct = round((saved_bytes / original_size) * 100, 1) if original_size > 0 else 0.0

    # If re-encoding slightly grew a tiny already-optimized PDF, return original bytes
    if new_size > original_size:
        with open(pdf_path, "rb") as f:
            compressed_bytes = f.read()
        new_size = original_size
        saved_bytes = 0
        saved_pct = 0.0

    return {
        "bytes": compressed_bytes,
        "original_size": original_size,
        "compressed_size": new_size,
        "saved_bytes": saved_bytes,
        "saved_percent": saved_pct,
    }


def rotate_pdf(pdf_path: str, angle: int = 90, range_str: str = "") -> bytes:
    """Rotates all pages or a specified page range clockwise by 90, 180, or 270 degrees."""
    if angle not in (90, 180, 270):
        raise PDFValidationError("Rotation angle must be 90, 180, or 270 degrees.")

    reader = PdfReader(pdf_path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise PDFValidationError("This PDF is password-protected. Please unlock it first.")

    target_pages = set(parse_page_range(range_str, len(reader.pages)))
    writer = PdfWriter()
    for idx, page in enumerate(reader.pages, start=1):
        if idx in target_pages:
            page.rotate(angle)
        writer.add_page(page)

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return buf.read()


def pdf_to_text_bytes(pdf_path: str) -> Tuple[bytes, Dict]:
    info = extract_pages(pdf_path)
    text = info["full_text"]
    if not text.strip():
        raise PDFValidationError(
            "No selectable text found in this PDF. It looks scanned — try the Scanned PDF OCR tool!"
        )
    return text.encode("utf-8"), info


def pdf_to_docx_bytes(pdf_path: str, display_name: str = "document") -> Tuple[bytes, Dict]:
    info = extract_pages(pdf_path)
    if not info["full_text"].strip():
        raise PDFValidationError(
            "No selectable text found in this PDF. It looks scanned — try the Scanned PDF OCR tool!"
        )

    doc = Document()
    title = os.path.splitext(display_name)[0]
    h = doc.add_heading(title, level=1)
    for r in h.runs:
        r.font.color.rgb = RGBColor(0x31, 0x2E, 0x81)

    for page in info["pages"]:
        if len(info["pages"]) > 1:
            ph = doc.add_heading(f"Page {page['page']}", level=2)
            for r in ph.runs:
                r.font.size = Pt(12)
                r.font.color.rgb = RGBColor(0x4F, 0x46, 0xE5)
        text = page.get("text", "").strip()
        if not text:
            p = doc.add_paragraph("(No selectable text on this page)")
            for r in p.runs:
                r.italic = True
                r.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)
            continue
        for para in text.split("\n\n"):
            cleaned = para.replace("\n", " ").strip()
            if cleaned:
                p = doc.add_paragraph(cleaned)
                p.paragraph_format.space_after = Pt(6)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read(), info
