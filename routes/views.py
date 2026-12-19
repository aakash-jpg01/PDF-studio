from flask import Blueprint, render_template

from config import (
    MAX_UPLOAD_MB,
    QUIZ_COUNTS,
    QUIZ_DIFFICULTIES,
    QUIZ_TYPES,
    SUMMARY_LENGTHS,
    SUMMARY_STYLES,
    SUPPORTED_LANGUAGES,
    TOOL_CARDS,
)

views_bp = Blueprint("views", __name__)


@views_bp.route("/")
def home():
    return render_template(
        "index.html",
        tools=TOOL_CARDS,
        summary_lengths=SUMMARY_LENGTHS,
        summary_styles=SUMMARY_STYLES,
        languages=SUPPORTED_LANGUAGES,
        quiz_counts=QUIZ_COUNTS,
        quiz_difficulties=QUIZ_DIFFICULTIES,
        quiz_types=QUIZ_TYPES,
        max_upload_mb=MAX_UPLOAD_MB,
    )
