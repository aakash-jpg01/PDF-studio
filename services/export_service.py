import io
import os
import re
from typing import Dict, List, Optional
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

_FONT_REGISTERED: Dict[str, str] = {}


def _detect_script_font(sample_text: str) -> str:
    """
    Chooses a Unicode TTF font when Devanagari/Gujarati or non-Latin scripts are present
    (graceful fallback to Helvetica on systems without those fonts).
    """
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", sample_text))
    has_gujarati = bool(re.search(r"[\u0A80-\u0AFF]", sample_text))
    has_non_ascii = bool(re.search(r"[^\x00-\x7F]", sample_text))

    candidates: List[tuple] = []
    if has_devanagari:
        candidates.extend([
            ("MangalFont", r"C:\Windows\Fonts\mangal.ttf"),
            ("NirmalaFont", r"C:\Windows\Fonts\Nirmala.ttc"),
            ("NotoDeva", "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        ])
    elif has_gujarati:
        candidates.extend([
            ("ShrutiFont", r"C:\Windows\Fonts\shruti.ttf"),
            ("NirmalaFont", r"C:\Windows\Fonts\Nirmala.ttc"),
            ("NotoGuj", "/usr/share/fonts/truetype/noto/NotoSansGujarati-Regular.ttf"),
        ])
    elif has_non_ascii:
        candidates.extend([
            ("ArialUni", r"C:\Windows\Fonts\arial.ttf"),
            ("SegoeUni", r"C:\Windows\Fonts\segoeui.ttf"),
            ("DejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ])

    for name, path in candidates:
        if name in _FONT_REGISTERED:
            return _FONT_REGISTERED[name]
        if os.path.exists(path):
            try:
                if path.lower().endswith(".ttc"):
                    pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0))
                else:
                    pdfmetrics.registerFont(TTFont(name, path))
                _FONT_REGISTERED[name] = name
                return name
            except Exception:
                continue

    return "Helvetica"


def build_summary_txt(title: str, summary: str, metadata: Optional[Dict] = None) -> bytes:
    lines = [title.strip() or "PDF Summary", "=" * 50]
    if metadata:
        for k, v in metadata.items():
            if v:
                lines.append(f"{k}: {v}")
        lines.append("-" * 50)
    lines.append("")
    lines.append(summary.strip())
    return "\n".join(lines).encode("utf-8")


def build_summary_docx(
    title: str,
    summary: str,
    metadata: Optional[Dict] = None,
    keywords: Optional[List[Dict]] = None,
) -> bytes:
    doc = Document()

    heading = doc.add_heading(title.strip() or "PDF Summary", level=1)
    heading.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0x4F, 0x46, 0xE5)

    if metadata:
        meta_parts = [f"{k}: {v}" for k, v in metadata.items() if v]
        if meta_parts:
            meta_p = doc.add_paragraph(" | ".join(meta_parts))
            for run in meta_p.runs:
                run.font.size = Pt(9.5)
                run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    doc.add_paragraph()

    for line in summary.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("•"):
            p = doc.add_paragraph(stripped[1:].strip(), style="List Bullet")
        else:
            p = doc.add_paragraph(stripped)
        p.paragraph_format.space_after = Pt(6)
        for run in p.runs:
            run.font.size = Pt(11)

    if keywords:
        doc.add_heading("Important Keywords", level=2)
        for kw in keywords:
            if isinstance(kw, dict):
                p = doc.add_paragraph(style="List Bullet")
                r1 = p.add_run(f"{kw.get('term', '')}: ")
                r1.bold = True
                p.add_run(str(kw.get("meaning", "")))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


def build_summary_pdf(
    title: str,
    summary: str,
    metadata: Optional[Dict] = None,
    keywords: Optional[List[Dict]] = None,
) -> bytes:
    combined_sample = f"{title}\n{summary}"
    font_name = _detect_script_font(combined_sample)
    bold_font = "Helvetica-Bold" if font_name == "Helvetica" else font_name

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=19,
        leading=24,
        textColor=colors.HexColor("#4F46E5"),
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "DocMeta",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=10,
    )
    body_style = ParagraphStyle(
        "DocBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10.5,
        leading=16,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=6,
    )
    bullet_style = ParagraphStyle(
        "DocBullet",
        parent=body_style,
        leftIndent=14,
        firstLineIndent=-8,
    )
    sub_style = ParagraphStyle(
        "DocSub",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#312E81"),
        spaceBefore=12,
        spaceAfter=6,
    )

    story = [Paragraph(escape(title.strip() or "PDF Summary"), title_style)]
    if metadata:
        meta_line = "  |  ".join(f"{k}: {v}" for k, v in metadata.items() if v)
        if meta_line:
            story.append(Paragraph(escape(meta_line), meta_style))

    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0"), spaceAfter=12))

    for line in summary.splitlines():
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 4))
            continue
        if stripped.startswith("•"):
            story.append(Paragraph(f"• {escape(stripped[1:].strip())}", bullet_style))
        else:
            story.append(Paragraph(escape(stripped), body_style))

    if keywords:
        story.append(Paragraph("Important Keywords", sub_style))
        for kw in keywords:
            if isinstance(kw, dict):
                term = escape(str(kw.get("term", "")))
                meaning = escape(str(kw.get("meaning", "")))
                story.append(Paragraph(f"• <b>{term}:</b> {meaning}", bullet_style))

    doc.build(story)
    buf.seek(0)
    return buf.read()


def build_quiz_docx(
    title: str,
    questions: List[Dict],
    include_answers: bool = True,
    metadata: Optional[Dict] = None,
) -> bytes:
    doc = Document()
    heading_label = f"{title} — {'With Answers' if include_answers else 'Question Paper'}"
    heading = doc.add_heading(heading_label, level=1)
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0x6D, 0x28, 0xD9)

    if metadata:
        meta_line = " | ".join(f"{k}: {v}" for k, v in metadata.items() if v)
        if meta_line:
            p = doc.add_paragraph(meta_line)
            for r in p.runs:
                r.font.size = Pt(9.5)
                r.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    type_labels = {
        "mcq": "MCQ",
        "true_false": "True/False",
        "short_answer": "Short Answer",
        "fill_blank": "Fill in the Blank",
    }

    for idx, q in enumerate(questions, start=1):
        qp = doc.add_paragraph()
        qp.paragraph_format.space_before = Pt(10)
        qp.paragraph_format.space_after = Pt(4)
        tag = f"Q{idx}. [{type_labels.get(q.get('type', ''), 'Question')}] "
        rt = qp.add_run(tag)
        rt.bold = True
        rt.font.color.rgb = RGBColor(0x4F, 0x46, 0xE5)
        rq = qp.add_run(str(q.get("question", "")))
        rq.bold = True

        options = q.get("options") or []
        letters = "ABCD"
        for opt_idx, opt in enumerate(options):
            op = doc.add_paragraph(f"    {letters[opt_idx] if opt_idx < 4 else '-'}. {opt}")
            op.paragraph_format.space_after = Pt(2)

        if not options and not include_answers:
            doc.add_paragraph("    Answer: ________________________________________________")

        if include_answers:
            ap = doc.add_paragraph()
            ra = ap.add_run("Answer: ")
            ra.bold = True
            ra.font.color.rgb = RGBColor(0x05, 0x96, 0x69)
            ap.add_run(f"{q.get('answer', '')}  (Page {q.get('page', '?')})")

            ep = doc.add_paragraph()
            re_lbl = ep.add_run("Explanation: ")
            re_lbl.italic = True
            re_lbl.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
            er = ep.add_run(str(q.get("explanation", "")))
            er.font.size = Pt(10)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


def build_quiz_pdf(
    title: str,
    questions: List[Dict],
    include_answers: bool = True,
    metadata: Optional[Dict] = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
    )

    styles = getSampleStyleSheet()
    sample = " ".join(str(q.get("question", "")) + " " + str(q.get("answer", "")) for q in questions[:5])
    font_name = _detect_script_font(sample)
    bold_font = "Helvetica-Bold" if font_name == "Helvetica" else font_name

    title_style = ParagraphStyle(
        "QuizTitle",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=17,
        leading=22,
        textColor=colors.HexColor("#6D28D9"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "QuizMeta",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=10,
    )
    q_style = ParagraphStyle(
        "QuizQ",
        parent=styles["Normal"],
        fontName=bold_font,
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    opt_style = ParagraphStyle(
        "QuizOpt",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=14,
        leftIndent=16,
        textColor=colors.HexColor("#334155"),
        spaceAfter=2,
    )
    ans_style = ParagraphStyle(
        "QuizAns",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.5,
        leading=13.5,
        leftIndent=16,
        textColor=colors.HexColor("#047857"),
        spaceBefore=2,
        spaceAfter=4,
    )

    suffix = "Answer Key" if include_answers else "Question Paper"
    story = [Paragraph(escape(f"{title} — {suffix}"), title_style)]
    if metadata:
        meta_line = "  |  ".join(f"{k}: {v}" for k, v in metadata.items() if v)
        if meta_line:
            story.append(Paragraph(escape(meta_line), meta_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0"), spaceAfter=8))

    type_labels = {
        "mcq": "MCQ",
        "true_false": "True/False",
        "short_answer": "Short Answer",
        "fill_blank": "Fill in the Blank",
    }
    letters = "ABCD"

    for idx, q in enumerate(questions, start=1):
        label = type_labels.get(q.get("type", ""), "Question")
        q_text = escape(str(q.get("question", "")))
        story.append(Paragraph(f"Q{idx}. [{label}] {q_text}", q_style))

        options = q.get("options") or []
        for opt_idx, opt in enumerate(options):
            prefix = letters[opt_idx] if opt_idx < 4 else "-"
            story.append(Paragraph(f"{prefix}. {escape(str(opt))}", opt_style))

        if not options and not include_answers:
            story.append(Paragraph("Answer: _____________________________________________", opt_style))

        if include_answers:
            ans = escape(str(q.get("answer", "")))
            page = escape(str(q.get("page", "?")))
            expl = escape(str(q.get("explanation", "")))
            story.append(
                Paragraph(
                    f"<b>Answer:</b> {ans} (Page {page})<br/><i>Explanation:</i> {expl}",
                    ans_style,
                )
            )

    doc.build(story)
    buf.seek(0)
    return buf.read()
