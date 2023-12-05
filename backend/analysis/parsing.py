"""Small text helpers: reading the model's JSON replies and reading patient narratives."""
import io
import json
import re
from typing import Dict, List, Optional

UNKNOWN = "Unknown"
PATIENT_HEADINGS_HINT = 'Separate several patients with heading lines such as "Patient 1" and "Patient 2".'


def parse_json_reply(reply: str) -> Optional[Dict]:
    """Reads the JSON object out of a model reply.

    The model is asked for JSON only, but it sometimes wraps it in a code fence or adds a
    sentence around it. Returns None when no JSON object can be read.
    """
    start = reply.find("{")
    end = reply.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        value = json.loads(reply[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def as_cell(value) -> str:
    """Turns a JSON value into the text of one table cell."""
    if value is None:
        return UNKNOWN
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value) or UNKNOWN
    text = str(value).strip()
    return text or UNKNOWN


_PATIENT_HEADING = re.compile(r"^\s*Patient\s*\d+\s*:?\s*$", re.IGNORECASE | re.MULTILINE)


def split_narratives(text: str) -> List[str]:
    """Splits a text into one narrative per patient.

    Patients are separated by heading lines such as "Patient 1 :" or "Patient 2".
    A text without such headings is treated as the narrative of one patient.
    """
    parts = [part.strip() for part in _PATIENT_HEADING.split(text)]
    return [part for part in parts if part]


def read_narrative_file(file_name: str, data: bytes) -> str:
    """Returns the text of an uploaded narrative file (.txt or .docx)."""
    if file_name.lower().endswith(".docx"):
        from docx import Document

        document = Document(io.BytesIO(data))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)
    return data.decode("utf-8-sig", errors="replace")
