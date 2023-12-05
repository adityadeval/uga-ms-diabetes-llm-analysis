"""The three analyses of the tool. Each one retrieves report text, fills a prompt and calls the model.

  answer_question          a free question over all uploaded reports
  analyse_reports          use case 1: one table row per report, one column per attribute
  recommend_for_patients   use case 2: one table row per patient narrative
"""
from typing import Dict, List

from langchain.chains import LLMChain

from .library import ReportLibrary, format_context
from .parsing import PATIENT_HEADINGS_HINT, UNKNOWN, as_cell, parse_json_reply, split_narratives
from .prompts import (
    ATTRIBUTE_PROMPT,
    PATIENT_FIELDS,
    PATIENT_PROMPT,
    QUESTION_PROMPT,
    REPORT_DETAILS_PROMPT,
)

REPORT_COLUMNS_BEFORE = ["Title", "Year of Publication"]
REPORT_COLUMN_SOURCE = "Source File"
PATIENT_COLUMNS = [
    "Patient Name",
    "Age",
    "Sugar Level",
    "Risk Factors",
    "Likelihood of Diabetes",
    "Preventive Measure",
]

# What is looked up in the reports to give the patient analysis its CDC background.
PATIENT_CONTEXT_QUERY = "risk factors for diabetes and its complications, and preventing type 2 diabetes"


class NoReports(ValueError):
    """Raised when an analysis is asked for before any report was uploaded."""


def _require_reports(library: ReportLibrary) -> List[str]:
    names = library.report_names()
    if not names:
        raise NoReports("Upload at least one report first.")
    return names


def answer_question(library: ReportLibrary, llm, question: str) -> Dict:
    """Answers a question from the most relevant chunks of all reports and names the pages used."""
    _require_reports(library)

    chunks = library.search(question)
    answer = LLMChain(llm=llm, prompt=QUESTION_PROMPT).predict(
        context=format_context(chunks), question=question
    )

    sources = []
    for chunk in chunks:
        source = {"file": chunk.metadata["source"], "page": chunk.metadata["page"]}
        if source not in sources:
            sources.append(source)

    return {"answer": answer.strip(), "sources": sources}


def analyse_reports(library: ReportLibrary, llm, attributes: List[str]) -> Dict:
    """Use case 1. For every report: its title and year, then one answer per attribute.

    Each answer is produced from chunks of that report only, so a row never mixes reports.
    """
    names = _require_reports(library)
    details_chain = LLMChain(llm=llm, prompt=REPORT_DETAILS_PROMPT)
    attribute_chain = LLMChain(llm=llm, prompt=ATTRIBUTE_PROMPT)

    rows = []
    for name in names:
        details = parse_json_reply(
            details_chain.predict(file_name=name, opening_text=library.opening_text(name))
        ) or {}
        row = [as_cell(details.get("title")), as_cell(details.get("year"))]

        for attribute in attributes:
            chunks = library.search(attribute, report=name)
            reply = attribute_chain.predict(
                file_name=name, context=format_context(chunks), attribute=attribute
            )
            row.append(reply.strip())

        row.append(name)
        rows.append(row)

    return {
        "columns": REPORT_COLUMNS_BEFORE + list(attributes) + [REPORT_COLUMN_SOURCE],
        "rows": rows,
    }


def recommend_for_patients(library: ReportLibrary, llm, narratives_text: str) -> Dict:
    """Use case 2. Reads each patient's narrative against what the reports say about risk and prevention."""
    _require_reports(library)

    narratives = split_narratives(narratives_text)
    if not narratives:
        raise ValueError("The text holds no patient narrative. " + PATIENT_HEADINGS_HINT)

    # The CDC background is the same for every patient, so it is retrieved once.
    context = format_context(library.search(PATIENT_CONTEXT_QUERY))
    chain = LLMChain(llm=llm, prompt=PATIENT_PROMPT)

    rows = []
    for narrative in narratives:
        fields = parse_json_reply(chain.predict(context=context, narrative=narrative)) or {}
        rows.append([as_cell(fields.get(key, UNKNOWN)) for key in PATIENT_FIELDS])

    return {"columns": PATIENT_COLUMNS, "rows": rows}
