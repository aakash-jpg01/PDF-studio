import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
IS_VERCEL = bool(os.getenv("VERCEL"))
# Vercel Serverless Functions enforce a 4.5 MB request body limit; keep 4 MB on Vercel, 25 MB locally.
MAX_UPLOAD_MB = 4 if IS_VERCEL else 25
MAX_CONTENT_LENGTH = int(4.4 * 1024 * 1024) if IS_VERCEL else MAX_UPLOAD_MB * 1024 * 1024
MAX_MERGE_FILES = 15

# In-memory session TTL (seconds) — nothing is written permanently to disk
SESSION_TTL_SECONDS = 45 * 60
MAX_SESSIONS = 100

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

# Text chunking parameters for large PDFs
CHUNK_CHAR_SIZE = 28000
CHUNK_OVERLAP_CHARS = 800
MAX_CONTEXT_CHARS = 90000

# Minimum characters per page before flagging a PDF as scanned/image-only
SCANNED_CHARS_PER_PAGE_THRESHOLD = 40

ALLOWED_EXTENSIONS = {"pdf"}

SUMMARY_LENGTHS = {
    "short": "Short",
    "medium": "Medium",
    "detailed": "Detailed",
}

SUMMARY_STYLES = {
    "bullets": "Bullet Points",
    "paragraph": "Paragraph",
    "takeaways": "Key Takeaways",
}

SUPPORTED_LANGUAGES = [
    {"code": "en", "name": "English"},
    {"code": "hi", "name": "Hindi (हिन्दी)"},
    {"code": "gu", "name": "Gujarati (ગુજરાતી)"},
    {"code": "mr", "name": "Marathi (मराठी)"},
    {"code": "bn", "name": "Bengali (বাংলা)"},
    {"code": "ta", "name": "Tamil (தமிழ்)"},
    {"code": "te", "name": "Telugu (తెలుగు)"},
    {"code": "es", "name": "Spanish (Español)"},
    {"code": "fr", "name": "French (Français)"},
    {"code": "de", "name": "German (Deutsch)"},
    {"code": "ja", "name": "Japanese (日本語)"},
    {"code": "ar", "name": "Arabic (العربية)"},
]

QUIZ_COUNTS = [5, 10, 15, 20]
QUIZ_DIFFICULTIES = ["easy", "medium", "hard"]
QUIZ_TYPES = ["mcq", "true_false", "short_answer", "fill_blank", "mixed"]

# Home page tool catalog (no login, instant access)
TOOL_CARDS = [
    {
        "id": "summarizer",
        "category": "ai",
        "title": "AI Summarizer",
        "description": "Summarize PDFs in Short, Medium, or Detailed formats with bullet points, paragraphs, or key takeaways.",
        "icon": "sparkles",
        "color": "indigo",
        "badge": "Popular",
    },
    {
        "id": "chat",
        "category": "ai",
        "title": "Chat with PDF",
        "description": "Ask any question about your PDF and get instant answers grounded in exact page references.",
        "icon": "message-circle",
        "color": "violet",
        "badge": "AI",
    },
    {
        "id": "quiz",
        "category": "ai",
        "title": "Quiz & Flashcards",
        "description": "Generate MCQs, True/False, Short Answer, or Fill-in-the-blank quizzes with explanations and flip cards.",
        "icon": "graduation-cap",
        "color": "purple",
        "badge": "Study",
    },
    {
        "id": "merge",
        "category": "tools",
        "title": "Merge PDFs",
        "description": "Combine multiple PDF files into one clean, ordered document in seconds.",
        "icon": "layers",
        "color": "blue",
    },
    {
        "id": "split",
        "category": "tools",
        "title": "Split PDF",
        "description": "Extract specific page ranges or split every page into separate PDFs inside a ZIP.",
        "icon": "scissors",
        "color": "cyan",
    },
    {
        "id": "compress",
        "category": "tools",
        "title": "Compress PDF",
        "description": "Reduce PDF file size while keeping text crisp and pages readable.",
        "icon": "minimize-2",
        "color": "teal",
    },
    {
        "id": "rotate",
        "category": "tools",
        "title": "Rotate Pages",
        "description": "Rotate all pages or selected pages by 90°, 180°, or 270° and download instantly.",
        "icon": "rotate-cw",
        "color": "sky",
    },
    {
        "id": "convert",
        "category": "tools",
        "title": "PDF to Word / Text",
        "description": "Convert PDF content into an editable Word (.docx) or plain text (.txt) file.",
        "icon": "file-text",
        "color": "indigo",
    },
    {
        "id": "ocr",
        "category": "tools",
        "title": "Scanned PDF OCR",
        "description": "Extract searchable, selectable text from scanned or image-based PDFs using AI vision.",
        "icon": "scan-text",
        "color": "fuchsia",
        "badge": "OCR",
    },
]
