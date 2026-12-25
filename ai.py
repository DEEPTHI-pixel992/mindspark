"""AI layer for MindSpark, powered by Google Gemini (free tier).

Provides:
  * tutor_reply()     - answer a study doubt (text, uploaded image, and/or a link)
  * generate_quiz()   - create multiple-choice questions on any topic
  * fetch_link_text() - download and clean the readable text of a URL
"""
import json
import re

import requests
from bs4 import BeautifulSoup

from google import genai
from google.genai import types

from config import Config

SYSTEM_TUTOR = (
    "You are MindSpark, a friendly and patient expert tutor for students of all ages. "
    "Explain concepts clearly and step by step, in simple language. "
    "When a problem is given, show the reasoning, not just the final answer. "
    "Use short paragraphs, bullet points and examples where helpful. "
    "If an image or page text is provided, use it to understand the exact question. "
    "Keep answers accurate and encourage the student."
)

SYSTEM_QUIZ = (
    "You are MindSpark, an exam-question writer. Create high-quality multiple-choice "
    "questions that test real understanding. Each question must have exactly 4 options "
    "with one correct answer, and a short explanation of why the answer is correct."
)

class AIError(RuntimeError):
    """Raised when the AI cannot be reached or the key is missing."""

def _client() -> "genai.Client":
    if not Config.GEMINI_API_KEY:
        raise AIError(
            "The AI is not configured yet. Add your GEMINI_API_KEY to the .env file."
        )
    return genai.Client(api_key=Config.GEMINI_API_KEY)

def _role_map(role: str) -> str:
    return "model" if role == "assistant" else "user"

def tutor_reply(history, user_text, image_bytes=None, image_mime=None, page_text=None):
    """Return the tutor's reply as plain text.

    history      : list of prior messages [{"role": "user"/"assistant", "content": str}]
    user_text    : the new question text
    image_bytes  : optional raw bytes of an uploaded image
    image_mime   : mime type of that image
    page_text    : optional readable text extracted from a pasted link
    """
    client = _client()

    contents = []
    for msg in history or []:
        text = (msg.get("content") or "").strip()
        if not text:
            continue
        contents.append(
            types.Content(
                role=_role_map(msg.get("role", "user")),
                parts=[types.Part(text=text)],
            )
        )

    # Build the new user turn (may combine text + page text + image)
    parts = []
    combined_text = user_text or ""
    if page_text:
        combined_text += (
            "\n\n[Content from the link the student shared]\n" + page_text[:8000]
        )
    if combined_text.strip():
        parts.append(types.Part(text=combined_text.strip()))
    if image_bytes:
        parts.append(
            types.Part.from_bytes(data=image_bytes, mime_type=image_mime or "image/png")
        )
    if not parts:
        parts.append(types.Part(text="Please help me with my studies."))

    contents.append(types.Content(role="user", parts=parts))

    try:
        response = client.models.generate_content(
            model=Config.GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_TUTOR,
                temperature=0.7,
            ),
        )
    except Exception as exc:  # noqa: BLE001 - surface a friendly error
        raise AIError(f"The AI service could not be reached: {exc}") from exc

    return (response.text or "").strip()

def _extract_json(raw: str):
    """Pull a JSON object/array out of a model response."""
    if not raw:
        return None
    raw = raw.strip()
    # strip markdown code fences if present
    raw = re.sub(r"^```(?:json)?", "", raw).strip()
    raw = re.sub(r"```$", "", raw).strip()
    try:
        return json.loads(raw)
    except ValueError:
        pass
    # fall back to the first {...} or [...] block
    match = re.search(r"(\{.*\}|\[.*\])", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except ValueError:
            return None
    return None

def generate_quiz(topic: str, num_questions: int = 5, difficulty: str = "medium"):
    """Return a list of question dicts:
    {question, options: [4 strings], answer_index, explanation}
    """
    client = _client()
    num_questions = max(1, min(int(num_questions), 15))

    prompt = (
        f"Create {num_questions} multiple-choice questions about: {topic}.\n"
        f"Difficulty level: {difficulty}.\n"
        "Return ONLY valid JSON in this exact shape:\n"
        "{\n"
        '  "questions": [\n'
        "    {\n"
        '      "question": "....",\n'
        '      "options": ["A", "B", "C", "D"],\n'
        '      "answer_index": 0,\n'
        '      "explanation": "...."\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Each question must have exactly 4 options and answer_index from 0 to 3."
    )

    try:
        response = client.models.generate_content(
            model=Config.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_QUIZ,
                temperature=0.6,
                response_mime_type="application/json",
            ),
        )
    except Exception as exc:  # noqa: BLE001
        raise AIError(f"The AI service could not be reached: {exc}") from exc

    data = _extract_json(response.text or "")
    questions = []
    if isinstance(data, dict):
        questions = data.get("questions", [])
    elif isinstance(data, list):
        questions = data

    cleaned = []
    for q in questions:
        options = q.get("options") or []
        if not isinstance(options, list) or len(options) < 2:
            continue
        try:
            answer_index = int(q.get("answer_index", 0))
        except (TypeError, ValueError):
            answer_index = 0
        answer_index = max(0, min(answer_index, len(options) - 1))
        cleaned.append(
            {
                "question": str(q.get("question", "")).strip(),
                "options": [str(o) for o in options],
                "answer_index": answer_index,
                "explanation": str(q.get("explanation", "")).strip(),
            }
        )

    if not cleaned:
        raise AIError("The AI could not generate a quiz for that topic. Try again.")
    return cleaned

def fetch_link_text(url: str, max_chars: int = 8000) -> str:
    """Download a web page and return its readable text (best effort)."""
    try:
        resp = requests.get(
            url,
            timeout=12,
            headers={"User-Agent": "Mozilla/5.0 (MindSpark bot)"},
        )
        resp.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        raise AIError(f"Could not open that link: {exc}") from exc

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    text = " ".join(soup.get_text(separator=" ").split())
    return text[:max_chars]
