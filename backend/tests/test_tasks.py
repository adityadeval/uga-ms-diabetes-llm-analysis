from pathlib import Path

import pytest

from analysis import tasks
from analysis.library import ReportLibrary
from analysis.parsing import parse_json_reply, read_narrative_file, split_narratives
from conftest import REPORT_2014, REPORT_2020, KeywordEmbeddings, ScriptedChatModel

NARRATIVES = """Patient 1 :
Hey there! I'm Alex, and I recently got my diabetes parameters checked.
First up, my glucose level is 199. My BMI is 42.9. Last but not least, my age is 22.

Patient 2
Hey, I'm Sarah. Glucose is at 198, a bit high. I am 28.

Patient 3
Hello, I'm Chris. My glucose reading was 197 and my insulin level is 543. I am 53.
"""


# ------------------------------------------------------------------ free question


def test_question_gets_the_relevant_extracts_and_names_its_sources(library, llm):
    result = tasks.answer_question(library, llm, "Which share of people aged 45-64 years had diabetes?")

    prompt = llm.prompts[-1]
    assert "16.2%" in prompt and "17.5%" in prompt
    assert "Question: Which share of people aged 45-64 years had diabetes?" in prompt
    assert result["answer"].startswith("From 2014 to 2020")
    assert {"file": REPORT_2014, "page": 2} in result["sources"]
    assert {"file": REPORT_2020, "page": 2} in result["sources"]


def test_question_without_reports_is_refused(settings, llm):
    with pytest.raises(tasks.NoReports):
        tasks.answer_question(ReportLibrary(settings, KeywordEmbeddings()), llm, "Anything?")
    assert llm.prompts == []


# ------------------------------------------------------------------ use case 1


def test_report_analysis_has_one_row_per_report_and_one_column_per_attribute(library, llm):
    table = tasks.analyse_reports(library, llm, ["Coexisting Conditions and Complications", "Risk Factors"])

    assert table["columns"] == [
        "Title",
        "Year of Publication",
        "Coexisting Conditions and Complications",
        "Risk Factors",
        "Source File",
    ]
    assert table["rows"] == [
        [
            "National Diabetes Statistics Report",
            "2014",
            f"Summary of Coexisting Conditions and Complications in {REPORT_2014}.",
            f"Summary of Risk Factors in {REPORT_2014}.",
            REPORT_2014,
        ],
        [
            "National Diabetes Statistics Report",
            "2020",
            f"Summary of Coexisting Conditions and Complications in {REPORT_2020}.",
            f"Summary of Risk Factors in {REPORT_2020}.",
            REPORT_2020,
        ],
    ]


def test_report_analysis_never_mixes_two_reports_in_one_prompt(library, llm):
    tasks.analyse_reports(library, llm, ["Risk Factors"])

    attribute_prompts = [p for p in llm.prompts if "Topic:" in p]
    assert len(attribute_prompts) == 2
    assert f"[{REPORT_2020}" not in attribute_prompts[0] and f"[{REPORT_2014}" in attribute_prompts[0]
    assert f"[{REPORT_2014}" not in attribute_prompts[1] and f"[{REPORT_2020}" in attribute_prompts[1]


def test_report_analysis_writes_unknown_when_the_model_reply_is_not_json(library):
    llm = ScriptedChatModel(responder=lambda prompt: "I could not find that.", prompts=[])

    table = tasks.analyse_reports(library, llm, ["Prevention"])

    assert table["rows"][0][:2] == ["Unknown", "Unknown"]
    assert table["rows"][0][2] == "I could not find that."


# ------------------------------------------------------------------ use case 2


def test_recommendations_have_one_row_per_patient(library, llm):
    table = tasks.recommend_for_patients(library, llm, NARRATIVES)

    assert table["columns"] == tasks.PATIENT_COLUMNS
    assert [row[:3] for row in table["rows"]] == [
        ["Alex", "22", "199"],
        ["Sarah", "28", "198"],
        ["Chris", "53", "197"],
    ]
    # A list in the reply becomes one cell of text.
    assert table["rows"][0][3] == "High glucose level, High BMI"
    assert table["rows"][0][4] == "High"


def test_recommendation_prompt_holds_the_report_extracts_and_one_patient_only(library, llm):
    tasks.recommend_for_patients(library, llm, NARRATIVES)

    assert len(llm.prompts) == 3
    first = llm.prompts[0]
    assert "Smoking, overweight and obesity" in first
    assert "I'm Alex" in first and "I'm Sarah" not in first


def test_recommendations_fill_unknown_for_missing_or_unreadable_replies(library):
    llm = ScriptedChatModel(responder=lambda prompt: '{"patient_name": "Alex", "age": null}', prompts=[])
    table = tasks.recommend_for_patients(library, llm, "I'm Alex.")
    assert table["rows"] == [["Alex", "Unknown", "Unknown", "Unknown", "Unknown", "Unknown"]]

    llm = ScriptedChatModel(responder=lambda prompt: "Sorry, I cannot help with that.", prompts=[])
    table = tasks.recommend_for_patients(library, llm, "I'm Alex.")
    assert table["rows"] == [["Unknown"] * 6]


def test_recommendations_refuse_an_empty_text(library, llm):
    with pytest.raises(ValueError):
        tasks.recommend_for_patients(library, llm, "Patient 1 :\n\n")


# ------------------------------------------------------------------ parsing


def test_split_narratives_by_patient_headings():
    parts = split_narratives(NARRATIVES)

    assert len(parts) == 3
    assert parts[0].startswith("Hey there! I'm Alex")
    assert parts[2].endswith("I am 53.")


def test_sample_narratives_file_holds_25_patients():
    sample = Path(__file__).resolve().parents[2] / "docs" / "samples" / "patient-narratives.txt"

    parts = split_narratives(sample.read_text(encoding="utf-8"))

    assert len(parts) == 25
    assert parts[0].startswith("Hey there! I'm Alex")
    assert "Patient" not in "".join(parts)


def test_text_without_headings_is_one_narrative():
    assert split_narratives("I'm Dana.\n\nMy glucose is 150.") == ["I'm Dana.\n\nMy glucose is 150."]


@pytest.mark.parametrize(
    "reply, expected",
    [
        ('{"title": "A", "year": "2020"}', {"title": "A", "year": "2020"}),
        ('```json\n{"title": "A"}\n```', {"title": "A"}),
        ('Here it is: {"title": "A"} Hope that helps.', {"title": "A"}),
        ("no json here", None),
        ('{"title": "A"', None),
        ("[1, 2]", None),
    ],
)
def test_parse_json_reply(reply, expected):
    assert parse_json_reply(reply) == expected


def test_read_narrative_file_reads_txt_and_docx(tmp_path):
    from docx import Document

    document = Document()
    document.add_paragraph("Patient 1 :")
    document.add_paragraph("I'm Alex.")
    path = tmp_path / "narratives.docx"
    document.save(path)

    assert read_narrative_file("narratives.docx", path.read_bytes()) == "Patient 1 :\nI'm Alex."
    assert read_narrative_file("narratives.txt", "I'm Sarah.".encode("utf-8-sig")) == "I'm Sarah."
