import io
import os

from flask import Blueprint, jsonify, request, send_file

from config import MAX_MERGE_FILES
from services.ai_service import AIServiceError, ocr_pdf_with_gemini
from services.pdf_service import (
    PDFValidationError,
    extract_pages,
    temporary_multi_uploads,
    temporary_upload,
)
from services.tools_service import (
    compress_pdf,
    merge_pdfs,
    pdf_to_docx_bytes,
    pdf_to_text_bytes,
    rotate_pdf,
    split_pdf,
)

tools_bp = Blueprint("tools_api", __name__, url_prefix="/api/tools")


def _stem(filename: str, fallback: str = "document") -> str:
    base = os.path.splitext(os.path.basename(filename or fallback))[0]
    cleaned = "".join(c if c.isalnum() or c in "-_ " else "_" for c in base).strip().replace(" ", "_")
    return cleaned[:60] or fallback


@tools_bp.route("/merge", methods=["POST"])
def tool_merge():
    files = request.files.getlist("pdfs")
    if len(files) > MAX_MERGE_FILES:
        return jsonify({"error": f"Please upload up to {MAX_MERGE_FILES} PDFs at a time."}), 400
    try:
        with temporary_multi_uploads(files) as saved:
            paths = [p for p, _ in saved]
            merged = merge_pdfs(paths)
        return send_file(
            io.BytesIO(merged),
            as_attachment=True,
            download_name="merged.pdf",
            mimetype="application/pdf",
        )
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Merge failed: {exc}"}), 500


@tools_bp.route("/split", methods=["POST"])
def tool_split():
    pdf_file = request.files.get("pdf")
    mode = request.form.get("mode", "range").lower()
    range_str = request.form.get("range", "").strip()
    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            raw, mimetype, out_name = split_pdf(temp_path, mode=mode, range_str=range_str)
            prefix = _stem(original_name)
        download_name = f"{prefix}_{out_name}"
        return send_file(
            io.BytesIO(raw),
            as_attachment=True,
            download_name=download_name,
            mimetype=mimetype,
        )
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Split failed: {exc}"}), 500


@tools_bp.route("/compress", methods=["POST"])
def tool_compress():
    pdf_file = request.files.get("pdf")
    level = request.form.get("level", "balanced").lower()
    if level not in ("light", "balanced", "strong"):
        level = "balanced"
    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            result = compress_pdf(temp_path, level=level)
            prefix = _stem(original_name)
        resp = send_file(
            io.BytesIO(result["bytes"]),
            as_attachment=True,
            download_name=f"{prefix}_compressed.pdf",
            mimetype="application/pdf",
        )
        resp.headers["X-Original-Size"] = str(result["original_size"])
        resp.headers["X-Compressed-Size"] = str(result["compressed_size"])
        resp.headers["X-Saved-Percent"] = str(result["saved_percent"])
        resp.headers["Access-Control-Expose-Headers"] = "X-Original-Size, X-Compressed-Size, X-Saved-Percent"
        return resp
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Compression failed: {exc}"}), 500


@tools_bp.route("/rotate", methods=["POST"])
def tool_rotate():
    pdf_file = request.files.get("pdf")
    range_str = request.form.get("range", "").strip()
    try:
        angle = int(request.form.get("angle", "90"))
    except ValueError:
        return jsonify({"error": "Invalid rotation angle."}), 400

    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            rotated = rotate_pdf(temp_path, angle=angle, range_str=range_str)
            prefix = _stem(original_name)
        return send_file(
            io.BytesIO(rotated),
            as_attachment=True,
            download_name=f"{prefix}_rotated_{angle}.pdf",
            mimetype="application/pdf",
        )
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Rotation failed: {exc}"}), 500


@tools_bp.route("/to-text", methods=["POST"])
def tool_to_text():
    pdf_file = request.files.get("pdf")
    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            raw, _ = pdf_to_text_bytes(temp_path)
            prefix = _stem(original_name)
        return send_file(
            io.BytesIO(raw),
            as_attachment=True,
            download_name=f"{prefix}.txt",
            mimetype="text/plain; charset=utf-8",
        )
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Conversion failed: {exc}"}), 500


@tools_bp.route("/to-word", methods=["POST"])
def tool_to_word():
    pdf_file = request.files.get("pdf")
    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            raw, _ = pdf_to_docx_bytes(temp_path, display_name=original_name)
            prefix = _stem(original_name)
        return send_file(
            io.BytesIO(raw),
            as_attachment=True,
            download_name=f"{prefix}.docx",
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Conversion failed: {exc}"}), 500


@tools_bp.route("/ocr", methods=["POST"])
def tool_ocr():
    pdf_file = request.files.get("pdf")
    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            info = extract_pages(temp_path)
            extracted = ocr_pdf_with_gemini(temp_path, info["page_count"])
        return jsonify({
            "filename": original_name,
            "page_count": info["page_count"],
            "text": extracted,
            "word_count": len(extracted.split()),
        })
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"OCR failed: {exc}"}), 500
