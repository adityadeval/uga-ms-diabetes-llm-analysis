import io

import openpyxl
import pytest

from app import create_app, safe_file_name
from conftest import PAGES_2014, PAGES_2020, REPORT_2014, REPORT_2020, make_pdf


def upload(client, *reports):
    files = [(io.BytesIO(make_pdf(pages)), name) for name, pages in reports]
    return client.post("/api/reports", data={"files": files}, content_type="multipart/form-data")


@pytest.fixture
def loaded(client):
    response = upload(client, (REPORT_2014, PAGES_2014), (REPORT_2020, PAGES_2020))
    assert response.status_code == 200
    return client


def test_health(client):
    body = client.get("/api/health").get_json()
    assert body == {"status": "ok", "model": "gpt-3.5-turbo", "api_key_set": True}


def test_upload_lists_the_reports_without_their_text(client):
    response = upload(client, (REPORT_2014, PAGES_2014), (REPORT_2020, PAGES_2020))

    assert response.status_code == 200
    reports = response.get_json()["reports"]
    assert [r["file"] for r in reports] == [REPORT_2014, REPORT_2020]
    assert set(reports[0]) == {"file", "pages", "chunks"}
    assert client.get("/api/reports").get_json()["reports"] == reports


def test_upload_refuses_other_file_types_and_empty_requests(client):
    response = client.post(
        "/api/reports",
        data={"files": [(io.BytesIO(b"hello"), "notes.txt")]},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "not a PDF" in response.get_json()["error"]

    assert client.post("/api/reports", data={}, content_type="multipart/form-data").status_code == 400
    assert client.get("/api/reports").get_json()["reports"] == []


def test_upload_refuses_a_pdf_without_text(client):
    response = upload(client, ("scan.pdf", [""]))

    assert response.status_code == 400
    assert "No text could be read" in response.get_json()["error"]

    response = client.post(
        "/api/reports",
        data={"files": [(io.BytesIO(b"not a pdf at all"), "fake.pdf")]},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "not a readable PDF" in response.get_json()["error"]


def test_ask(loaded):
    response = loaded.post("/api/ask", json={"question": "Which share of people aged 45-64 years had diabetes?"})

    body = response.get_json()
    assert response.status_code == 200
    assert body["answer"].startswith("From 2014 to 2020")
    assert {"file": REPORT_2014, "page": 2} in body["sources"]


def test_ask_needs_a_question_and_a_report(client, loaded):
    assert loaded.post("/api/ask", json={"question": "  "}).status_code == 400

    loaded.delete("/api/reports")
    response = loaded.post("/api/ask", json={"question": "Anything?"})
    assert response.status_code == 400
    assert response.get_json()["error"] == "Upload at least one report first."


def test_analyze_reports_returns_the_table_and_an_excel_file(loaded):
    response = loaded.post(
        "/api/analyze-reports",
        json={"attributes": ["Coexisting Conditions and Complications", "Risk Factors", "Prevention"]},
    )

    body = response.get_json()
    assert response.status_code == 200
    assert body["columns"][0:2] == ["Title", "Year of Publication"]
    assert body["columns"][-1] == "Source File"
    assert len(body["rows"]) == 2

    download = loaded.get(body["download"])
    assert download.status_code == 200
    sheet = openpyxl.load_workbook(io.BytesIO(download.data)).active
    assert [cell.value for cell in sheet[1]] == body["columns"]
    assert [cell.value for cell in sheet[2]] == body["rows"][0]
    assert sheet["A1"].font.bold


def test_analyze_reports_needs_attributes(loaded):
    assert loaded.post("/api/analyze-reports", json={"attributes": [" "]}).status_code == 400
    assert loaded.post("/api/analyze-reports", json={"attributes": ["a"] * 11}).status_code == 400


def test_recommendations_from_text_and_from_a_file(loaded):
    text = "Patient 1 :\nI'm Alex. My glucose level is 199. My age is 22.\nPatient 2\nI'm Sarah. Glucose is at 198. I am 28."

    from_text = loaded.post("/api/recommendations", json={"text": text}).get_json()
    assert [row[0] for row in from_text["rows"]] == ["Alex", "Sarah"]
    assert from_text["columns"][0] == "Patient Name"
    assert loaded.get(from_text["download"]).status_code == 200

    from_file = loaded.post(
        "/api/recommendations",
        data={"file": (io.BytesIO(text.encode()), "patients.txt")},
        content_type="multipart/form-data",
    ).get_json()
    assert from_file["rows"] == from_text["rows"]


def test_recommendations_refuse_empty_input_and_other_file_types(loaded):
    assert loaded.post("/api/recommendations", json={"text": ""}).status_code == 400
    response = loaded.post(
        "/api/recommendations",
        data={"file": (io.BytesIO(b"x"), "patients.pdf")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400


def test_download_cannot_leave_the_results_folder(loaded):
    assert loaded.get("/api/downloads/../reports.json").status_code == 404
    assert loaded.get("/api/downloads/missing.xlsx").status_code == 404


def test_without_an_api_key_the_page_loads_and_the_model_calls_answer_503(settings, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = create_app(settings).test_client()

    assert client.get("/api/health").get_json()["api_key_set"] is False
    assert client.get("/api/reports").get_json() == {"reports": []}

    response = upload(client, (REPORT_2014, PAGES_2014))
    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.get_json()["error"]


@pytest.mark.parametrize(
    "name, expected",
    [
        ("National Diabetes Statistics Report 2020.pdf", "National Diabetes Statistics Report 2020.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\me\\report (1).pdf", "report (1).pdf"),
        ("we?ird:na*me.pdf", "we_ird_na_me.pdf"),
        ("...", "report.pdf"),
    ],
)
def test_safe_file_name(name, expected):
    assert safe_file_name(name) == expected
