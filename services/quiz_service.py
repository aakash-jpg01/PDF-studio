from typing import Dict, List, Optional

from config import MAX_CONTEXT_CHARS, QUIZ_COUNTS, QUIZ_DIFFICULTIES, QUIZ_TYPES
from services.ai_service import AIServiceError, _call_gemini, _parse_json_safely
from services.pdf_service import format_pages_text


def generate_quiz(
    pages: List[Dict],
    num_questions: int = 10,
    difficulty: str = "medium",
    question_type: str = "mixed",
    start_page: int = 1,
    end_page: Optional[int] = None,
) -> List[Dict]:
    """
    Generates quiz questions strictly grounded in the uploaded PDF content (or page range).
    Every question includes correct answer, simple explanation, exact page number, and topic tag.
    """
    total_pages = len(pages)
    if total_pages == 0:
        raise AIServiceError("No PDF pages available to generate a quiz.")

    num_questions = int(num_questions) if int(num_questions) in QUIZ_COUNTS else 10
    difficulty = difficulty if difficulty in QUIZ_DIFFICULTIES else "medium"
    question_type = question_type if question_type in QUIZ_TYPES else "mixed"

    start_page = max(1, min(int(start_page or 1), total_pages))
    end_page = max(start_page, min(int(end_page or total_pages), total_pages))

    content = format_pages_text(pages, start_page, end_page)
    if not content.strip():
        raise AIServiceError(
            f"No readable text was found on pages {start_page}–{end_page}. Try another page range or run OCR."
        )

    if len(content) > MAX_CONTEXT_CHARS:
        content = content[:MAX_CONTEXT_CHARS]

    type_instruction = {
        "mcq": "Generate ONLY Multiple Choice Questions (type='mcq') with exactly 4 distinct options.",
        "true_false": "Generate ONLY True/False questions (type='true_false') with options ['True', 'False'].",
        "short_answer": "Generate ONLY Short Answer questions (type='short_answer') with options []. Provide a crisp 1–2 sentence model answer.",
        "fill_blank": "Generate ONLY Fill in the Blanks questions (type='fill_blank') with '_____' inside the question text and options []. Answer should be the exact missing word or short phrase.",
        "mixed": "Mix all 4 question types: 'mcq', 'true_false', 'short_answer', and 'fill_blank' roughly evenly.",
    }[question_type]

    difficulty_instruction = {
        "easy": "Focus on clear, direct facts, definitions, and explicit statements from the PDF.",
        "medium": "Focus on understanding concepts, relationships, processes, and details across the PDF.",
        "hard": "Focus on deeper comprehension, cause-and-effect, subtle distinctions, and careful reading of the PDF.",
    }[difficulty]

    prompt = f"""You are a strict exam-question writer.
Generate exactly {num_questions} quiz questions based ONLY on the PDF text provided below (Pages {start_page}–{end_page}).

CRITICAL RULES:
1. Every single question, option, answer, and explanation MUST come strictly from the provided PDF text. Do NOT use any outside knowledge.
2. {type_instruction}
3. Difficulty ({difficulty.upper()}): {difficulty_instruction}
4. Each question MUST include:
   - "page": exact integer page number from [Page N] where the answer is found.
   - "topic": short 2–4 word topic label (used to show weak topics at the end).
   - "explanation": clear, simple 1–2 sentence explanation referencing the PDF content.
5. For 'mcq', the "answer" MUST exactly match one of the 4 strings in "options".
6. For 'true_false', "options" MUST be ["True", "False"] and "answer" MUST be "True" or "False".
7. For 'short_answer' and 'fill_blank', "options" MUST be [].

Return ONLY a valid JSON array with no markdown fences, matching this exact schema:
[
  {{
    "id": 1,
    "type": "mcq",
    "question": "Question text here?",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "answer": "Option A",
    "explanation": "Simple explanation citing the PDF.",
    "page": 1,
    "topic": "Topic Name"
  }}
]

PDF Content (Pages {start_page}–{end_page}):
{content}"""

    raw = _call_gemini(prompt, temperature=0.25)
    parsed = _parse_json_safely(raw, expect_list=True)
    if not isinstance(parsed, list) or not parsed:
        raise AIServiceError("Could not generate a valid quiz from this PDF. Please try again.")

    normalized: List[Dict] = []
    for idx, item in enumerate(parsed[:num_questions], start=1):
        if not isinstance(item, dict):
            continue
        q_type = str(item.get("type", "mcq")).strip().lower()
        if q_type not in {"mcq", "true_false", "short_answer", "fill_blank"}:
            q_type = "mcq"

        question_text = str(item.get("question", "")).strip()
        answer = str(item.get("answer", "")).strip()
        if not question_text or not answer:
            continue

        raw_options = item.get("options")
        options = [str(o).strip() for o in raw_options] if isinstance(raw_options, list) else []

        if q_type == "true_false":
            options = ["True", "False"]
            if answer.lower().startswith("t"):
                answer = "True"
            elif answer.lower().startswith("f"):
                answer = "False"
        elif q_type == "mcq":
            options = [o for o in options if o][:4]
            if len(options) < 2:
                q_type = "short_answer"
                options = []
            elif answer not in options:
                # Match case-insensitively if possible
                matched = next((o for o in options if o.lower() == answer.lower()), None)
                if matched:
                    answer = matched
                else:
                    options[0] = answer
        else:
            options = []

        try:
            page_num = int(item.get("page", start_page))
        except (ValueError, TypeError):
            page_num = start_page
        page_num = max(start_page, min(page_num, end_page))

        normalized.append({
            "id": idx,
            "type": q_type,
            "question": question_text,
            "options": options,
            "answer": answer,
            "explanation": str(item.get("explanation", "Refer to the indicated page in your PDF.")).strip(),
            "page": page_num,
            "topic": str(item.get("topic", "General")).strip()[:40] or "General",
        })

    if not normalized:
        raise AIServiceError("Generated quiz returned no usable questions. Please try again.")
    return normalized
