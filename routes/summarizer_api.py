import io
import os

from flask import Blueprint, jsonify, request, send_file

from services.ai_service import (
    AIServiceError,
    chat_with_pdf,
    extract_keywords_and_headings,
    generate_page_or_chapter_summary,
    ocr_pdf_with_gemini,
    summarize_document,
    translate_text,
)
from services.export_service import build_summary_docx, build_summary_pdf, build_summary_txt
from services.pdf_service import (
    PDFValidationError,
    build_ocr_pages_from_text,
    extract_pages,
    temporary_upload,
)
from services.session_store import session_store

summarizer_bp = Blueprint("summarizer_api", __name__, url_prefix="/api")


def resolve_doc_from_payload(payload: dict):
    """
    Looks up active document in memory first. If missing (e.g. Vercel switched
    to a fresh serverless container), rebuilds ephemeral doc from client-sent
    doc_context so the user's session continues seamlessly with zero DB storage.
    """
    doc_id = payload.get("doc_id", "")
    doc = session_store.get(doc_id)
    if doc:
        return doc, None

    ctx = payload.get("doc_context")
    if isinstance(ctx, dict) and isinstance(ctx.get("pages"), list) and ctx["pages"]:
        pages = ctx["pages"]
        full_text = "\n\n".join(
            f"[Page {p.get('page', i + 1)}]\n{p.get('text', '')}"
            for i, p in enumerate(pages)
            if str(p.get("text", "")).strip()
        )
        rebuilt = {
            "filename": str(ctx.get("filename") or "document.pdf"),
            "page_count": len(pages),
            "pages": pages,
            "full_text": full_text,
            "total_chars": len(full_text),
            "is_scanned": False,
            "used_ocr": bool(ctx.get("used_ocr", False)),
            "file_size_bytes": int(ctx.get("file_size_bytes") or 0),
            "summary": str(ctx.get("summary") or ""),
            "keywords": [],
            "headings": [],
            "chat_history": ctx.get("chat_history") if isinstance(ctx.get("chat_history"), list) else [],
            "quiz": [],
        }
        return rebuilt, None

    return None, (jsonify({"error": "Your document session expired. Please upload the PDF again."}), 404)


def _get_doc_or_404(payload_or_id):
    if isinstance(payload_or_id, dict):
        return resolve_doc_from_payload(payload_or_id)
    return resolve_doc_from_payload({"doc_id": payload_or_id})


@summarizer_bp.route("/upload", methods=["POST"])
def upload_and_extract():
    pdf_file = request.files.get("pdf")
    auto_ocr = request.form.get("auto_ocr", "true").lower() == "true"

    try:
        with temporary_upload(pdf_file) as (temp_path, original_name):
            info = extract_pages(temp_path)
            used_ocr = False

            if info["is_scanned"] and auto_ocr:
                ocr_raw = ocr_pdf_with_gemini(temp_path, info["page_count"])
                ocr_pages = build_ocr_pages_from_text(ocr_raw, info["page_count"])
                ocr_full = "\n\n".join(
                    f"[Page {p['page']}]\n{p['text']}" for p in ocr_pages if p["text"].strip()
                )
                if ocr_full.strip():
                    info["pages"] = ocr_pages
                    info["full_text"] = ocr_full
                    info["total_chars"] = len(ocr_full)
                    used_ocr = True

        doc_id = session_store.create({
            "filename": original_name,
            "page_count": info["page_count"],
            "pages": info["pages"],
            "full_text": info["full_text"],
            "total_chars": info["total_chars"],
            "is_scanned": info["is_scanned"],
            "used_ocr": used_ocr,
            "file_size_bytes": info["file_size_bytes"],
            "summary": "",
            "keywords": [],
            "headings": [],
            "chat_history": [],
            "quiz": [],
        })

        return jsonify({
            "doc_id": doc_id,
            "filename": original_name,
            "page_count": info["page_count"],
            "total_chars": info["total_chars"],
            "word_count": len(info["full_text"].split()),
            "is_scanned": info["is_scanned"],
            "used_ocr": used_ocr,
            "file_size_bytes": info["file_size_bytes"],
            "pages": info["pages"] if info["total_chars"] <= 180000 else [],
            "message": "PDF processed and original file deleted from server.",
        })
    except PDFValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Unexpected error while processing PDF: {exc}"}), 500


@summarizer_bp.route("/session/clear", methods=["POST"])
def clear_session():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    session_store.delete(doc_id)
    return jsonify({"cleared": True})


@summarizer_bp.route("/summarize", methods=["POST"])
def summarize():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    length = payload.get("length", "medium")
    style = payload.get("style", "bullets")
    language = payload.get("language", "en")

    doc, err = _get_doc_or_404(payload)
    if err:
        return err

    try:
        result = summarize_document(
            text=doc["full_text"],
            length=length,
            style=style,
            language=language,
        )
        session_store.update(doc_id, {
            "summary": result["summary"],
            "summary_meta": {
                "Length": length.capitalize(),
                "Style": style.replace("_", " ").title(),
                "Language": language.upper(),
                "Pages": str(doc["page_count"]),
            },
        })
        return jsonify({
            "summary": result["summary"],
            "chunks_processed": result["chunks_processed"],
            "length": length,
            "style": style,
            "language": language,
        })
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Failed to generate summary: {exc}"}), 500


@summarizer_bp.route("/page-summary", methods=["POST"])
def page_summary():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    mode = payload.get("mode", "page")
    language = payload.get("language", "en")

    doc, err = _get_doc_or_404(payload)
    if err:
        return err

    if mode not in ("page", "chapter"):
        mode = "page"

    try:
        sections = generate_page_or_chapter_summary(doc["pages"], mode=mode, language=language)
        return jsonify({"mode": mode, "sections": sections})
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Failed to generate {mode}-wise summary: {exc}"}), 500


@summarizer_bp.route("/keywords", methods=["POST"])
def keywords():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    language = payload.get("language", "en")

    doc, err = _get_doc_or_404(payload)
    if err:
        return err

    try:
        data = extract_keywords_and_headings(doc["full_text"], language=language)
        session_store.update(doc_id, {
            "keywords": data.get("keywords", []),
            "headings": data.get("headings", []),
        })
        return jsonify(data)
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Failed to extract keywords: {exc}"}), 500


@summarizer_bp.route("/translate", methods=["POST"])
def translate():
    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "").strip()
    target_language = payload.get("language", "hi")
    doc_id = payload.get("doc_id", "")

    if not text and doc_id:
        doc = session_store.get(doc_id)
        if doc:
            text = doc.get("summary", "")

    if not text:
        return jsonify({"error": "Generate a summary first before translating."}), 400

    try:
        translated = translate_text(text, target_language)
        if doc_id:
            session_store.update(doc_id, {"last_translation": translated})
        return jsonify({"translated_text": translated, "language": target_language})
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Translation failed: {exc}"}), 500


@summarizer_bp.route("/chat", methods=["POST"])
def chat():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    question = (payload.get("question") or "").strip()

    doc, err = _get_doc_or_404(payload)
    if err:
        return err

    if not question:
        return jsonify({"error": "Please enter a question."}), 400

    history = doc.get("chat_history", [])
    try:
        result = chat_with_pdf(question, doc["full_text"], history=history)
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": result["answer"]})
        session_store.update(doc_id, {"chat_history": history[-20:]})
        return jsonify(result)
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Chat request failed: {exc}"}), 500


@summarizer_bp.route("/export/summary", methods=["POST"])
def export_summary():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    fmt = payload.get("format", "pdf").lower()
    text = (payload.get("text") or "").strip()
    title = (payload.get("title") or "").strip()

    doc = session_store.get(doc_id) if doc_id else None
    if not text and doc:
        text = doc.get("summary", "")
    if not title and doc:
        title = f"Summary - {os.path.splitext(doc['filename'])[0]}"
    title = title or "PDF Summary"

    if not text:
        return jsonify({"error": "There is no summary content to export."}), 400

    metadata = doc.get("summary_meta") if doc else None
    keywords = doc.get("keywords") if doc else None
    safe_base = "".join(c if c.isalnum() or c in "-_ " else "_" for c in title).strip().replace(" ", "_")[:60] or "summary"

    try:
        if fmt == "txt":
            raw = build_summary_txt(title, text, metadata)
            return send_file(
                io.BytesIO(raw),
                as_attachment=True,
                download_name=f"{safe_base}.txt",
                mimetype="text/plain; charset=utf-8",
            )
        if fmt == "docx":
            raw = build_summary_docx(title, text, metadata, keywords=keywords)
            return send_file(
                io.BytesIO(raw),
                as_attachment=True,
                download_name=f"{safe_base}.docx",
                mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        raw = build_summary_pdf(title, text, metadata, keywords=keywords)
        return send_file(
            io.BytesIO(raw),
            as_attachment=True,
            download_name=f"{safe_base}.pdf",
            mimetype="application/pdf",
        )
    except Exception as exc:
        return jsonify({"error": f"Export failed: {exc}"}), 500
