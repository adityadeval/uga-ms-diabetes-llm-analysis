"""Flask backend of the Diabetes Analysis Tool.

Endpoints (all under /api):
  GET    /health                  is the backend up, is the API key set
  GET    /reports                 the uploaded reports
  POST   /reports                 upload one or more PDF reports (form field "files")
  DELETE /reports                 remove every report and result
  POST   /ask                     {"question": "..."}                 -> answer and sources
  POST   /analyze-reports         {"attributes": ["...", "..."]}      -> table and Excel file
  POST   /recommendations         {"text": "..."} or form field "file" (.txt, .docx)
                                                                       -> table and Excel file
  GET    /downloads/<file name>   a generated Excel file

Run:  flask --app app run
"""
import os
import re
from datetime import datetime

import openai
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from analysis import tasks
from analysis.config import Settings
from analysis.library import ReportLibrary, UnreadableReport
from analysis.llm import MissingApiKey, build_chat_model, build_embeddings
from analysis.parsing import read_narrative_file
from analysis.tables import write_table

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_ATTRIBUTES = 10
NARRATIVE_EXTENSIONS = (".txt", ".docx")


def create_app(settings: Settings = None, llm=None, embeddings=None) -> Flask:
    """Builds the application.

    `llm` and `embeddings` are created from the OpenAI API key on first use. The tests pass
    their own stand-ins instead, so they run without a key and without a network.
    """
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES

    settings = settings or Settings.from_env()
    settings.ensure_directories()
    state = {"llm": llm}
    library = ReportLibrary(
        settings,
        embeddings=embeddings,
        embeddings_factory=lambda: build_embeddings(settings),
    )

    def get_llm():
        if state["llm"] is None:
            state["llm"] = build_chat_model(settings)
        return state["llm"]

    def error(message: str, status: int):
        return jsonify({"error": message}), status

    def save_result(prefix: str, table: dict) -> dict:
        file_name = f"{prefix}-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.xlsx"
        write_table(table["columns"], table["rows"], settings.results_dir / file_name)
        return {**table, "file": file_name, "download": f"/api/downloads/{file_name}"}

    # ------------------------------------------------------------------ errors

    @app.errorhandler(MissingApiKey)
    def missing_api_key(exception):
        return error(str(exception), 503)

    @app.errorhandler(tasks.NoReports)
    def no_reports(exception):
        return error(str(exception), 400)

    @app.errorhandler(openai.OpenAIError)
    def openai_failed(exception):
        return error(f"The language model could not be reached: {exception}", 502)

    @app.errorhandler(HTTPException)
    def http_error(exception):
        return error(exception.description, exception.code)

    # ------------------------------------------------------------------ routes

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "model": settings.model_name,
                "api_key_set": bool(os.environ.get("OPENAI_API_KEY")) or state["llm"] is not None,
            }
        )

    @app.get("/api/reports")
    def list_reports():
        return jsonify({"reports": _public(library.reports())})

    @app.post("/api/reports")
    def upload_reports():
        files = [f for f in request.files.getlist("files") if f and f.filename]
        if not files:
            return error("No file was sent.", 400)

        for file in files:
            if not file.filename.lower().endswith(".pdf"):
                return error(f"{file.filename} is not a PDF file. Reports are uploaded as PDF.", 400)

        for file in files:
            try:
                library.add_report(safe_file_name(file.filename), file.read())
            except UnreadableReport as exception:
                return error(str(exception), 400)

        return jsonify({"reports": _public(library.reports())})

    @app.delete("/api/reports")
    def clear_reports():
        library.clear()
        return jsonify({"reports": []})

    @app.post("/api/ask")
    def ask():
        question = ((request.get_json(silent=True) or {}).get("question") or "").strip()
        if not question:
            return error("Enter a question.", 400)
        return jsonify(tasks.answer_question(library, get_llm(), question))

    @app.post("/api/analyze-reports")
    def analyze_reports():
        body = request.get_json(silent=True) or {}
        attributes = [str(a).strip() for a in body.get("attributes") or [] if str(a).strip()]
        if not attributes:
            return error("Enter at least one attribute.", 400)
        if len(attributes) > MAX_ATTRIBUTES:
            return error(f"At most {MAX_ATTRIBUTES} attributes can be analysed at once.", 400)

        table = tasks.analyse_reports(library, get_llm(), attributes)
        return jsonify(save_result("cdc-reports", table))

    @app.post("/api/recommendations")
    def recommendations():
        file = request.files.get("file")
        if file and file.filename:
            if not file.filename.lower().endswith(NARRATIVE_EXTENSIONS):
                return error("Patient narratives are uploaded as a .txt or .docx file.", 400)
            text = read_narrative_file(file.filename, file.read())
        else:
            text = (request.get_json(silent=True) or {}).get("text") or request.form.get("text") or ""

        if not text.strip():
            return error("Enter or upload at least one patient narrative.", 400)

        try:
            table = tasks.recommend_for_patients(library, get_llm(), text)
        except tasks.NoReports:
            raise
        except ValueError as exception:
            return error(str(exception), 400)
        return jsonify(save_result("personal-recommendations", table))

    @app.get("/api/downloads/<path:file_name>")
    def download(file_name):
        return send_from_directory(settings.results_dir, file_name, as_attachment=True)

    return app


def safe_file_name(name: str) -> str:
    """The bare file name of an upload, without folders and without characters a path could abuse.

    Spaces are kept, so a report shows in the results under the name it was uploaded with.
    """
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w .()\-]", "_", name).strip(" .")
    return name or "report.pdf"


def _public(reports):
    """The report list without the opening text, which the page does not need."""
    return [{"file": r["file"], "pages": r["pages"], "chunks": r["chunks"]} for r in reports]


# `flask --app app run` finds the factory by its name (create_app).
if __name__ == "__main__":
    create_app().run(debug=True)
