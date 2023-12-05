"""Stand-ins that let the whole pipeline run offline: no OpenAI key, no network.

  KeywordEmbeddings   turns a text into a bag-of-words vector, so texts that share words are close
  ScriptedChatModel   a chat model whose replies come from a Python function; it records every prompt
  make_pdf            writes a small text PDF without any PDF library
"""
import json
import re
import sys
import zlib
from pathlib import Path
from typing import Any, List

import pytest
from langchain.chat_models.base import SimpleChatModel
from langchain.embeddings.base import Embeddings

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis.config import Settings  # noqa: E402
from analysis.library import ReportLibrary  # noqa: E402
from app import create_app  # noqa: E402

REPORT_2014 = "National Diabetes Statistics Report 2014.pdf"
REPORT_2020 = "National Diabetes Statistics Report 2020.pdf"

PAGES_2014 = [
    "National Diabetes Statistics Report, 2014\n"
    "Estimates of Diabetes and Its Burden in the United States\n"
    "Centers for Disease Control and Prevention",
    "Diabetes by age group\n"
    "Among people aged 45-64 years, 16.2% had diabetes in 2012.\n"
    "In 2012, 29.1 million people or 9.3% of the U.S. population had diabetes.",
    "Coexisting conditions and complications\n"
    "Hypoglycemia, high blood pressure, high blood LDL cholesterol,\n"
    "heart disease and stroke, blindness and eye problems, kidney disease.",
]

PAGES_2020 = [
    "National Diabetes Statistics Report 2020\n"
    "Estimates of Diabetes and Its Burden in the United States\n"
    "Centers for Disease Control and Prevention",
    "Diabetes by age group\n"
    "Among people aged 45-64 years, 17.5% had diabetes in 2018.\n"
    "In 2018, 34.2 million people or 10.5% of the U.S. population had diabetes.",
    "Risk factors for diabetes-related complications\n"
    "Smoking, overweight and obesity, physical inactivity, high blood pressure.\n"
    "Preventing type 2 diabetes: a lifestyle change program with weight loss\n"
    "and regular physical activity.",
]


def make_pdf(pages: List[str]) -> bytes:
    """Returns the bytes of a PDF with one page per text. Lines are separated by newlines."""
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        operators = ["BT", "/F1 11 Tf", "14 TL", "50 760 Td"]
        for line in text.split("\n"):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            operators.append(f"({escaped}) Tj T*")
        operators.append("ET")
        stream = "\n".join(operators).encode("latin-1")
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>"
            ).encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


class KeywordEmbeddings(Embeddings):
    """Counts the words of a text into a fixed number of buckets and scales the vector to length 1."""

    SIZE = 512

    def _embed(self, text: str) -> List[float]:
        vector = [0.0] * self.SIZE
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[zlib.crc32(word.encode()) % self.SIZE] += 1.0
        length = sum(v * v for v in vector) ** 0.5 or 1.0
        return [v / length for v in vector]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


class ScriptedChatModel(SimpleChatModel):
    """A chat model for tests. `responder(prompt_text)` returns the reply."""

    responder: Any
    prompts: List[str] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _call(self, messages, stop=None, run_manager=None, **kwargs) -> str:
        text = "\n".join(message.content for message in messages)
        self.prompts.append(text)
        return self.responder(text)


def default_responder(prompt: str) -> str:
    """Replies the way the real model is asked to, using only what the prompt contains."""
    if "Give the title of the document" in prompt:
        year = re.search(r"Report,? (\d{4})", prompt)
        return json.dumps(
            {"title": "National Diabetes Statistics Report", "year": year.group(1) if year else "Unknown"}
        )
    if "Topic:" in prompt:
        file_name = re.search(r'Extracts from the report "([^"]+)"', prompt).group(1)
        topic = re.search(r"Topic: (.+)", prompt).group(1)
        return f"Summary of {topic} in {file_name}."
    if "JSON:" in prompt:
        narrative = prompt.rsplit("Text:", 1)[1]
        name = re.search(r"I'm (\w+)", narrative)
        glucose = re.search(r"[Gg]lucose \D*(\d+)", narrative)
        age = re.search(r"age \D*(\d+)|I am (\d+)", narrative)
        return "```json\n" + json.dumps(
            {
                "patient_name": name.group(1) if name else "Unknown",
                "age": next((g for g in age.groups() if g), "Unknown") if age else "Unknown",
                "sugar_level": glucose.group(1) if glucose else "Unknown",
                "risk_factors": ["High glucose level", "High BMI"],
                "likelihood_of_diabetes": "High",
                "preventive_measure": "Balanced diet and regular physical activity",
            }
        ) + "\n```"
    return "From 2014 to 2020 the 45-64 age group rose from 16.2% to 17.5%."


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path / "data", chunk_size=220, chunk_overlap=20, retrieved_chunks=3)


@pytest.fixture
def llm() -> ScriptedChatModel:
    return ScriptedChatModel(responder=default_responder, prompts=[])


@pytest.fixture
def library(settings) -> ReportLibrary:
    library = ReportLibrary(settings, KeywordEmbeddings())
    library.add_report(REPORT_2014, make_pdf(PAGES_2014))
    library.add_report(REPORT_2020, make_pdf(PAGES_2020))
    return library


@pytest.fixture
def client(settings, llm):
    app = create_app(settings, llm=llm, embeddings=KeywordEmbeddings())
    app.config["TESTING"] = True
    return app.test_client()
