import io
import os

from flask import Blueprint, jsonify, request, send_file

from services.ai_service import AIServiceError
from services.export_service import build_quiz_docx, build_quiz_pdf
from services.quiz_service import generate_quiz
from services.session_store import session_store

quiz_bp = Blueprint("quiz_api", __name__, url_prefix="/api/quiz")


@quiz_bp.route("/generate", methods=["POST"])
def create_quiz():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    doc = session_store.get(doc_id)
    if not doc:
        return jsonify({"error": "Your document session expired. Please upload the PDF again."}), 404

    try:
        num_questions = int(payload.get("num_questions", 10))
    except (ValueError, TypeError):
        num_questions = 10

    difficulty = str(payload.get("difficulty", "medium")).lower()
    question_type = str(payload.get("question_type", "mixed")).lower()

    try:
        start_page = int(payload.get("start_page") or 1)
    except (ValueError, TypeError):
        start_page = 1
    try:
        end_page = int(payload.get("end_page") or doc["page_count"])
    except (ValueError, TypeError):
        end_page = doc["page_count"]

    try:
        questions = generate_quiz(
            pages=doc["pages"],
            num_questions=num_questions,
            difficulty=difficulty,
            question_type=question_type,
            start_page=start_page,
            end_page=end_page,
        )
        meta = {
            "Source": doc["filename"],
            "Pages": f"{max(1, start_page)}-{min(doc['page_count'], end_page)}",
            "Difficulty": difficulty.title(),
            "Questions": str(len(questions)),
        }
        session_store.update(doc_id, {"quiz": questions, "quiz_meta": meta})
        return jsonify({
            "questions": questions,
            "metadata": meta,
        })
    except AIServiceError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:
        return jsonify({"error": f"Failed to generate quiz: {exc}"}), 500


@quiz_bp.route("/export", methods=["POST"])
def export_quiz():
    payload = request.get_json(silent=True) or {}
    doc_id = payload.get("doc_id", "")
    fmt = str(payload.get("format", "pdf")).lower()
    include_answers = bool(payload.get("include_answers", True))
    questions = payload.get("questions")

    doc = session_store.get(doc_id) if doc_id else None
    if not questions and doc:
        questions = doc.get("quiz", [])

    if not questions:
        return jsonify({"error": "Generate a quiz first before downloading."}), 400

    base_title = f"Quiz - {os.path.splitext(doc['filename'])[0]}" if doc else "PDF Quiz"
    metadata = doc.get("quiz_meta") if doc else {"Questions": str(len(questions))}
    suffix = "with_answers" if include_answers else "questions_only"
    safe_base = "".join(c if c.isalnum() or c in "-_" else "_" for c in base_title)[:50] or "pdf_quiz"

    try:
        if fmt == "docx":
            raw = build_quiz_docx(base_title, questions, include_answers=include_answers, metadata=metadata)
            return send_file(
                io.BytesIO(raw),
                as_attachment=True,
                download_name=f"{safe_base}_{suffix}.docx",
                mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        raw = build_quiz_pdf(base_title, questions, include_answers=include_answers, metadata=metadata)
        return send_file(
            io.BytesIO(raw),
            as_attachment=True,
            download_name=f"{safe_base}_{suffix}.pdf",
            mimetype="application/pdf",
        )
    except Exception as exc:
        return jsonify({"error": f"Quiz export failed: {exc}"}), 500
