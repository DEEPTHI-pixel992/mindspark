"""Export helpers: turn chats and quizzes into PDF / Word / Excel files.

Every function returns raw bytes so Flask can stream them as a download.
"""
import io
from datetime import datetime
from xml.sax.saxutils import escape

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

LETTERS = "ABCDEFGH"


def _stamp() -> str:
    return f"Exported from MindSpark on {datetime.now():%d %b %Y, %H:%M}"


def _speaker(role: str) -> str:
    return "You" if role == "user" else "MindSpark"


# ------------------------------------------------------------------ PDF
def _pdf_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Heading1"], fontSize=18, spaceAfter=4),
        "meta": ParagraphStyle("m", parent=base["Normal"], fontSize=9, textColor="#666666"),
        "who": ParagraphStyle(
            "w", parent=base["Normal"], fontSize=10, fontName="Helvetica-Bold",
            textColor="#7c3aed", spaceBefore=12,
        ),
        "body": ParagraphStyle("b", parent=base["Normal"], fontSize=11, leading=15),
        "q": ParagraphStyle(
            "q", parent=base["Normal"], fontSize=11, leading=15,
            fontName="Helvetica-Bold", spaceBefore=14,
        ),
        "opt": ParagraphStyle("o", parent=base["Normal"], fontSize=10.5, leading=14, leftIndent=14),
        "exp": ParagraphStyle(
            "e", parent=base["Normal"], fontSize=9.5, leading=13,
            leftIndent=14, textColor="#555555",
        ),
    }


def _plain(text: str) -> str:
    """Escape for reportlab and keep line breaks."""
    return escape(text or "").replace("\n", "<br/>")


def chat_to_pdf(chat) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=chat.title)
    s = _pdf_styles()

    story = [
        Paragraph(f"MindSpark — {escape(chat.title or 'Chat')}", s["title"]),
        Paragraph(_stamp(), s["meta"]),
        Spacer(1, 6),
    ]
    for msg in chat.messages:
        story.append(Paragraph(_speaker(msg.role), s["who"]))
        if msg.link_url:
            story.append(Paragraph(f"Link: {escape(msg.link_url)}", s["meta"]))
        story.append(Paragraph(_plain(msg.content) or "(no text)", s["body"]))
        if msg.image_path:
            story.append(Paragraph("[photo attached in MindSpark]", s["meta"]))

    doc.build(story)
    return buf.getvalue()


def quiz_to_pdf(quiz) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=quiz.topic)
    s = _pdf_styles()

    story = [
        Paragraph(f"MindSpark Quiz — {escape(quiz.topic)}", s["title"]),
        Paragraph(
            f"{quiz.difficulty.capitalize()} · Marks: {quiz.score}/{quiz.total} · "
            f"Percentage: {quiz.percent}% · Grade: {quiz.grade}",
            s["meta"],
        ),
        Paragraph(_stamp(), s["meta"]),
        Spacer(1, 6),
    ]
    for i, item in enumerate(quiz.questions, 1):
        story.append(Paragraph(f"Q{i}. {escape(item.prompt)}", s["q"]))
        for idx, text in enumerate(item.options or []):
            tags = []
            if idx == item.correct_index:
                tags.append("correct")
            if idx == item.chosen_index and idx != item.correct_index:
                tags.append("your answer")
            suffix = f"   [{', '.join(tags)}]" if tags else ""
            label = LETTERS[idx] if idx < len(LETTERS) else str(idx)
            story.append(Paragraph(f"{label}. {escape(str(text))}{suffix}", s["opt"]))
        if item.explanation:
            story.append(Paragraph(f"Why: {escape(item.explanation)}", s["exp"]))

    doc.build(story)
    return buf.getvalue()


# ------------------------------------------------------------------ Word
def chat_to_docx(chat) -> bytes:
    doc = Document()
    doc.add_heading(f"MindSpark — {chat.title or 'Chat'}", level=1)
    doc.add_paragraph(_stamp())

    for msg in chat.messages:
        doc.add_heading(_speaker(msg.role), level=2)
        if msg.link_url:
            doc.add_paragraph(f"Link: {msg.link_url}")
        doc.add_paragraph(msg.content or "(no text)")
        if msg.image_path:
            doc.add_paragraph("[photo attached in MindSpark]")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def quiz_to_docx(quiz) -> bytes:
    doc = Document()
    doc.add_heading(f"MindSpark Quiz — {quiz.topic}", level=1)
    doc.add_paragraph(
        f"{quiz.difficulty.capitalize()} · Marks: {quiz.score}/{quiz.total} · "
        f"Percentage: {quiz.percent}% · Grade: {quiz.grade}"
    )
    doc.add_paragraph(_stamp())

    for i, item in enumerate(quiz.questions, 1):
        doc.add_heading(f"Q{i}. {item.prompt}", level=2)
        for idx, text in enumerate(item.options or []):
            tags = []
            if idx == item.correct_index:
                tags.append("correct")
            if idx == item.chosen_index and idx != item.correct_index:
                tags.append("your answer")
            suffix = f"   [{', '.join(tags)}]" if tags else ""
            label = LETTERS[idx] if idx < len(LETTERS) else str(idx)
            doc.add_paragraph(f"{label}. {text}{suffix}")
        if item.explanation:
            doc.add_paragraph(f"Why: {item.explanation}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ Excel
def _bold_header(ws, count: int) -> None:
    for cell in ws[1][:count]:
        cell.font = Font(bold=True)


def chat_to_xlsx(chat) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Chat"
    ws.append(["#", "Speaker", "Message"])
    _bold_header(ws, 3)

    for i, msg in enumerate(chat.messages, 1):
        ws.append([i, _speaker(msg.role), msg.content or ""])

    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 110
    for row in ws.iter_rows(min_row=2, min_col=3, max_col=3):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def quiz_to_xlsx(quiz) -> bytes:
    wb = Workbook()

    summary = wb.active
    summary.title = "Summary"
    summary.append(["Topic", quiz.topic])
    summary.append(["Difficulty", quiz.difficulty.capitalize()])
    summary.append(["Marks", f"{quiz.score} / {quiz.total}"])
    summary.append(["Percentage", f"{quiz.percent}%"])
    summary.append(["Grade", quiz.grade])
    summary.append(["Exported", datetime.now().strftime("%d %b %Y, %H:%M")])
    summary.column_dimensions["A"].width = 14
    summary.column_dimensions["B"].width = 40
    for cell in summary["A"]:
        cell.font = Font(bold=True)

    ws = wb.create_sheet("Questions")
    ws.append(["#", "Question", "A", "B", "C", "D", "Correct", "Your answer", "Result", "Why"])
    _bold_header(ws, 10)

    for i, item in enumerate(quiz.questions, 1):
        options = list(item.options or []) + ["", "", "", ""]
        correct = options[item.correct_index] if item.correct_index < len(options) else ""
        chosen = (
            options[item.chosen_index]
            if item.chosen_index is not None and item.chosen_index < len(options)
            else ""
        )
        result = "—" if item.chosen_index is None else ("Correct" if item.is_correct else "Wrong")
        ws.append([
            i, item.prompt, options[0], options[1], options[2], options[3],
            correct, chosen, result, item.explanation or "",
        ])

    widths = {"A": 5, "B": 55, "C": 28, "D": 28, "E": 28, "F": 28, "G": 28, "H": 28, "I": 11, "J": 45}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=10):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
