import json
import re
from typing import Dict, List, Optional

from google import genai
from google.genai import types

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    MAX_CONTEXT_CHARS,
    SUPPORTED_LANGUAGES,
)
from services.pdf_service import chunk_text


class AIServiceError(RuntimeError):
    """Raised when the AI service fails or is misconfigured."""


_client: Optional[genai.Client] = None


def get_client() -> genai.Client:
    global _client
    if not GEMINI_API_KEY:
        raise AIServiceError(
            "GEMINI_API_KEY is missing. Please add it to your .env file and restart the app."
        )
    if _client is None:
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


def _clean_text_output(raw: str) -> str:
    text = (raw or "").strip()
    text = re.sub(r"```[a-zA-Z]*\n?", "", text).replace("```", "")
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"(?m)^#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*\*\s+", "• ", text)
    text = re.sub(r"(?m)^\s*-\s+", "• ", text)
    return text.strip()


def _call_gemini(prompt: str, temperature: float = 0.25) -> str:
    client = get_client()
    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=temperature),
        )
        return (response.text or "").strip()
    except Exception as exc:
        msg = str(exc)
        if "API_KEY" in msg.upper() or "401" in msg or "403" in msg:
            raise AIServiceError("Invalid or unauthorized Gemini API key. Check your .env file.") from exc
        if "429" in msg or "QUOTA" in msg.upper() or "RATE" in msg.upper():
            raise AIServiceError("AI rate limit reached. Please wait a few seconds and try again.") from exc
        raise AIServiceError(f"AI processing failed: {msg}") from exc


def ocr_pdf_with_gemini(pdf_path: str, page_count: int) -> str:
    """
    Extracts text from a scanned/image-based PDF using Gemini's native multimodal PDF support.
    No external Tesseract/Poppler binaries required.
    """
    client = get_client()
    try:
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()

        prompt = (
            f"Perform accurate OCR on all pages of this PDF ({page_count} page(s)).\n"
            "Rules:\n"
            "- Output ONLY the extracted text.\n"
            "- Prefix every page with its exact marker on its own line: [Page 1], [Page 2], etc.\n"
            "- Preserve headings, lists, tables (as readable text), and paragraph breaks.\n"
            "- Do NOT summarize or invent any text that is not visible in the document.\n"
            "- If a page is blank, write [Page N] followed by '(blank page)'."
        )

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                prompt,
            ],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        return (response.text or "").strip()
    except AIServiceError:
        raise
    except Exception as exc:
        raise AIServiceError(f"OCR failed: {exc}") from exc


def _build_length_rule(length: str) -> str:
    return {
        "short": "Keep it concise and quick to read (about 120–180 words or 5–7 tight points).",
        "medium": "Provide a balanced, thorough summary (about 280–450 words or 8–12 well-developed points).",
        "detailed": "Provide a comprehensive, in-depth summary covering all major ideas, facts, definitions, and examples (about 600–950 words).",
    }.get(length, "Provide a balanced, thorough summary.")


def _build_style_rule(style: str) -> str:
    return {
        "bullets": (
            "Format as clear bullet points using the • symbol. "
            "Group closely related points under short plain-text section titles if helpful."
        ),
        "paragraph": (
            "Format as smooth, well-structured paragraphs with logical flow. "
            "Do NOT use bullet points."
        ),
        "takeaways": (
            "Format as numbered Key Takeaways (1., 2., 3., ...). "
            "Each takeaway should start with a crisp core insight followed by a short 1–2 sentence explanation."
        ),
    }.get(style, "Format as clear bullet points using the • symbol.")


def _language_name(code: str) -> str:
    for lang in SUPPORTED_LANGUAGES:
        if lang["code"] == code or lang["name"].lower() == code.lower():
            return lang["name"].split(" (")[0]
    return code or "English"


def summarize_document(
    text: str,
    length: str = "medium",
    style: str = "bullets",
    language: str = "en",
) -> Dict:
    """
    Summarizes a PDF document with automatic map-reduce chunking for large PDFs.
    Returns summary text, chunk count, and metadata.
    """
    chunks = chunk_text(text)
    if not chunks:
        raise AIServiceError("No readable text was found in this PDF to summarize.")

    lang_name = _language_name(language)
    length_rule = _build_length_rule(length)
    style_rule = _build_style_rule(style)

    if len(chunks) == 1:
        prompt = f"""You are a precise, expert document summarizer.
Summarize ONLY the information contained in the document below. Never invent outside facts.

Length instruction: {length_rule}
Style instruction: {style_rule}
Language: Write the final summary in {lang_name}.

Formatting rules:
- Return clean plain text only (no Markdown like **, ##, or ```).
- Preserve key numbers, names, dates, and definitions accurately.
- Where clear, mention page numbers like (p. 3) when referencing major facts.

Document:
{chunks[0]}"""
        summary = _clean_text_output(_call_gemini(prompt, temperature=0.2))
        return {"summary": summary, "chunks_processed": 1}

    # Map phase: distill each chunk faithfully
    partials: List[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        map_prompt = f"""Summarize Part {idx} of {len(chunks)} from a larger document.
Capture all key facts, headings, numbers, definitions, arguments, and page references (e.g. [Page N]).
Only use information present in this text. Return concise plain-text bullet points using •.

Part {idx}:
{chunk}"""
        partials.append(_call_gemini(map_prompt, temperature=0.15))

    combined_notes = "\n\n".join(
        f"--- Section {i} ---\n{note}" for i, note in enumerate(partials, start=1)
    )

    reduce_prompt = f"""You are a precise, expert document summarizer.
Below are structured notes extracted sequentially from a multi-part PDF.
Combine them into ONE cohesive, accurate final summary without losing important facts or repeating ideas.

Length instruction: {length_rule}
Style instruction: {style_rule}
Language: Write the final summary in {lang_name}.

Formatting rules:
- Return clean plain text only (no Markdown like **, ##, or ```).
- Keep numbers, definitions, and page references accurate.

Extracted notes:
{combined_notes}"""
    summary = _clean_text_output(_call_gemini(reduce_prompt, temperature=0.2))
    return {"summary": summary, "chunks_processed": len(chunks)}


def generate_page_or_chapter_summary(
    pages: List[Dict],
    mode: str = "page",
    language: str = "en",
) -> List[Dict]:
    """
    Produces a structured page-wise or chapter/section-wise summary list.
    Returns list of {label, pages, title, summary}.
    """
    non_empty = [p for p in pages if p.get("text", "").strip()]
    if not non_empty:
        raise AIServiceError("No readable text found for page-wise summary.")

    lang_name = _language_name(language)
    # Build compact bounded context (cap large docs gracefully by batching)
    doc_payload = "\n\n".join(
        f"[Page {p['page']}]\n{p['text'][:3500]}" for p in non_empty[:30]
    )
    if len(doc_payload) > MAX_CONTEXT_CHARS:
        doc_payload = doc_payload[:MAX_CONTEXT_CHARS]

    if mode == "chapter":
        task = (
            "Group this document into logical chapters, topics, or sections based on its actual headings and content flow. "
            "For each section, include its title, exact page span (e.g. 'Pages 1–3'), and a crisp 2–4 sentence summary."
        )
    else:
        task = (
            "Summarize EACH page that has content individually. "
            "For each page, set label to 'Page N', pages to 'Page N', title to a short 3–6 word topic title, "
            "and summary to a concise 2–3 sentence summary of ONLY that page."
        )

    prompt = f"""You are a precise document analyst.
{task}
Write all titles and summaries in {lang_name}.
Only use facts present in the document.

Return ONLY valid JSON array with no markdown fences, using this exact schema:
[
  {{
    "label": "Page 1 or Section 1",
    "pages": "Page 1 or Pages 1–3",
    "title": "Short descriptive title",
    "summary": "Concise accurate summary."
  }}
]

Document:
{doc_payload}"""
    raw = _call_gemini(prompt, temperature=0.2)
    items = _parse_json_safely(raw, expect_list=True)
    if not isinstance(items, list) or not items:
        raise AIServiceError("Could not structure the page-wise summary. Please try again.")
    cleaned = []
    for item in items:
        if isinstance(item, dict):
            cleaned.append({
                "label": str(item.get("label", "")).strip() or "Section",
                "pages": str(item.get("pages", "")).strip(),
                "title": _clean_text_output(str(item.get("title", ""))),
                "summary": _clean_text_output(str(item.get("summary", ""))),
            })
    return cleaned


def extract_keywords_and_headings(text: str, language: str = "en") -> Dict:
    """Extracts important keywords (with short definitions) and document headings."""
    clipped = (text or "")[:MAX_CONTEXT_CHARS]
    if not clipped.strip():
        raise AIServiceError("No text available to extract keywords and headings.")

    lang_name = _language_name(language)
    prompt = f"""Analyze the following document text and extract:
1. 12–18 important keywords / key terms (with a brief 1-line meaning from the document context).
2. The main headings, topics, or sections in document order (with their page number if shown).
Write all descriptions in {lang_name}. Use ONLY information from the document.

Return ONLY valid JSON object (no markdown fences):
{{
  "keywords": [{{"term": "Keyword", "meaning": "Short explanation from PDF"}}],
  "headings": [{{"title": "Heading title", "page": "p. 1"}}]
}}

Document:
{clipped}"""
    raw = _call_gemini(prompt, temperature=0.15)
    parsed = _parse_json_safely(raw, expect_list=False)
    if not isinstance(parsed, dict):
        raise AIServiceError("Failed to extract keywords and headings. Please try again.")
    return {
        "keywords": parsed.get("keywords", [])[:25],
        "headings": parsed.get("headings", [])[:30],
    }


def translate_text(text: str, target_language: str) -> str:
    """Translates a summary or text accurately into the requested language."""
    if not (text or "").strip():
        raise AIServiceError("There is no summary text to translate yet.")

    lang_name = _language_name(target_language)
    prompt = f"""Translate the following summary accurately and naturally into {lang_name}.
Rules:
- Preserve bullet symbols (•), line breaks, numbers, and page references like (p. 2).
- Keep technical terms clear (optionally keep well-known acronyms in English).
- Return ONLY the translated plain text (no intro, no markdown symbols like ** or ##).

Text to translate:
{text}"""
    return _clean_text_output(_call_gemini(prompt, temperature=0.2))


def chat_with_pdf(
    question: str,
    full_text: str,
    history: Optional[List[Dict]] = None,
) -> Dict:
    """Answers a user question strictly from the PDF content with page citations."""
    question = (question or "").strip()
    if not question:
        raise AIServiceError("Please type a question about your PDF.")

    context = (full_text or "").strip()
    if not context:
        raise AIServiceError("No PDF text available for chat.")

    # Select most relevant context window for very large PDFs
    if len(context) > MAX_CONTEXT_CHARS:
        context = _select_relevant_context(context, question, MAX_CONTEXT_CHARS)

    recent_history = (history or [])[-6:]
    history_text = ""
    if recent_history:
        history_text = "\n".join(
            f"{'User' if m.get('role') == 'user' else 'Assistant'}: {m.get('content', '')}"
            for m in recent_history
        )
        history_text = f"\nRecent conversation:\n{history_text}\n"

    prompt = f"""You are a helpful PDF Q&A assistant.
Answer the user's question using ONLY the PDF content provided below.
Rules:
- If the answer is NOT found in the PDF, politely say: "I couldn't find information about that in the uploaded PDF."
- Cite the exact page number(s) where you found the answer (e.g., Page 3).
- Be concise, clear, and well-structured. Return clean plain text (no ** or ## markdown).
{history_text}
PDF Content:
{context}

User Question: {question}"""

    answer = _clean_text_output(_call_gemini(prompt, temperature=0.2))
    # Extract referenced page numbers for UI badges
    cited = sorted({int(n) for n in re.findall(r"(?:Page|p\.)\s*(\d+)", answer, re.IGNORECASE)})
    return {"answer": answer, "pages": cited}


def _select_relevant_context(full_text: str, query: str, max_chars: int) -> str:
    """Simple keyword-overlap page ranking to stay within context limits on very large PDFs."""
    sections = re.split(r"(?=\[Page\s+\d+\])", full_text)
    if len(sections) <= 1:
        return full_text[:max_chars]

    query_words = {
        w for w in re.findall(r"[a-zA-Z0-9]{3,}", query.lower())
        if w not in {"the", "and", "for", "with", "that", "this", "what", "when", "where", "how", "why", "who", "from", "about"}
    }

    scored = []
    for idx, sec in enumerate(sections):
        lower = sec.lower()
        score = sum(lower.count(w) for w in query_words)
        scored.append((score, idx, sec))

    scored.sort(key=lambda item: (item[0], -item[1]), reverse=True)
    picked = []
    used = 0
    for _, idx, sec in scored:
        if used + len(sec) > max_chars and picked:
            continue
        picked.append((idx, sec))
        used += len(sec)
        if used >= max_chars:
            break

    picked.sort(key=lambda item: item[0])
    return "\n\n".join(sec for _, sec in picked)[:max_chars]


def _parse_json_safely(raw: str, expect_list: bool = False):
    cleaned = (raw or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    pattern = r"\[.*\]" if expect_list else r"\{.*\}"
    match = re.search(pattern, cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return None
