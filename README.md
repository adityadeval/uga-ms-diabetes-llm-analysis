# Diabetes Data Analysis Using Large Language Models

***Diabetes Analysis Tool*** is a web tool that analyses the CDC National Diabetes Statistics Reports with a large language model. A Flask backend uses LangChain to find the relevant passages of the uploaded report PDFs and to prompt GPT-3.5-turbo with them. An Angular frontend takes the uploads and the questions, and shows the answers and the result tables, which are also written as Excel files.

- **Course:** CSCI 8380 Advanced Topics in Information Systems, University of Georgia (UGA), Fall 2023 (term project), part of my M.S. in Computer Science
- **Stack:** Python, Flask 3.0, LangChain, OpenAI API (`gpt-3.5-turbo`, `text-embedding-ada-002`), FAISS, pypdf, openpyxl, Angular 17, TypeScript, SheetJS
- **Team:** three people
- **Data:** the [National Diabetes Statistics Reports](https://www.cdc.gov/diabetes/php/data-research/index.html) of the CDC (not part of this repository), and patient values from the [Pima Indians Diabetes Database](https://www.kaggle.com/datasets/uciml/pima-indians-diabetes-database), written out as first-person narratives

## Features

**Reports**
- Upload report PDFs by drag and drop or with the file chooser. Each report is split into overlapping chunks, embedded and added to a FAISS index that is kept on disk.
- A file that is not a PDF, or a PDF without readable text, is refused with a message.

**Ask a question**
- A free question is answered from the passages of all reports that are closest to it in meaning.
- The answer comes with the report files and pages that were given to the model.

**Use case 1: attributes of every report**
- Enter attributes such as *Coexisting Conditions and Complications*, *Risk Factors* and *Prevention*.
- The result is a table with one row per report: Title, Year of Publication, one column per attribute, and the source file.
- Each cell is produced from passages of that report only, so a row never mixes two reports.

**Use case 2: personal recommendations**
- Paste what patients wrote about their values (glucose, blood pressure, insulin, BMI, diabetes pedigree function, age), or upload a `.txt` or `.docx` file.
- The result is a table with one row per patient: Patient Name, Age, Sugar Level, Risk Factors, Likelihood of Diabetes, Preventive Measure. The model reads each narrative against what the reports say about risk factors and prevention.

**Result tables**
- Every table is written as an Excel file, shown in the page by the Excel display component, and can be downloaded.

## Screenshots

![Start page](docs/screenshots/01-start.png)
*Start page: upload area, the three modes, question and answer boxes.*

![Uploaded reports and a question](docs/screenshots/02-reports-and-question.png)
*Three CDC reports uploaded, with their page counts, and a question entered.*

![Report attributes](docs/screenshots/03-report-attributes.png)
*Use case 1: the attributes to fetch from every uploaded report.*

![Personal recommendations](docs/screenshots/04-personal-recommendations.png)
*Use case 2: a patient narrative entered for personal recommendations.*

![Result table](docs/screenshots/05-result-table-2023-output.png)
*Result table of the page, showing the 2023 output sheet of use case 1 (`docs/samples/cdc-reports-output.xlsx`).*

## Architecture

```mermaid
flowchart LR
    U["User"] --> FE["Angular frontend<br/>upload, question, attributes, narratives"]
    FE -- "/api (JSON, files)" --> BE["Flask backend"]
    BE --> LIB["Report library<br/>pypdf, text splitter"]
    LIB --> IDX[("FAISS index<br/>on disk")]
    LIB -- "chunks" --> EMB["OpenAI embeddings"]
    BE --> TASKS["Analyses<br/>question, attributes, recommendations"]
    TASKS -- "closest chunks" --> IDX
    TASKS -- "prompt with report extracts" --> LLM["gpt-3.5-turbo<br/>through LangChain"]
    TASKS --> XL["Excel file<br/>openpyxl"]
    XL -- "download" --> FE
```

| Part | File | Role |
|---|---|---|
| HTTP API | `backend/app.py` | Flask routes, input checks, error messages |
| Report library | `backend/analysis/library.py` | Stores PDFs, splits and embeds them, searches the index (all reports or one) |
| Analyses | `backend/analysis/tasks.py` | Free question, use case 1, use case 2 |
| Prompts | `backend/analysis/prompts.py` | The four prompt templates |
| Model clients | `backend/analysis/llm.py` | Chat model and embeddings, created from `OPENAI_API_KEY` |
| Excel writer | `backend/analysis/tables.py` | Writes a result table to `.xlsx` |
| Page | `frontend/src/app/app.component.*` | Upload area and the three modes |
| Table view | `frontend/src/app/excel-display/` | Reads an Excel file with SheetJS and shows its first sheet |

### Prompt engineering

- **Grounding:** a system message sets the role and limits the model to the report extracts in the prompt. Every extract is labelled with its file and page.
- **A way out:** each prompt names the exact reply for a missing fact (`Unknown`, `Not stated in this report.`), so the model does not fill gaps with guesses.
- **Fixed output format:** title and year of a report, and the six fields of a patient, are requested as JSON and parsed. A reply that is not valid JSON gives `Unknown` cells and not a failed request.
- **One worked example (few-shot):** the patient prompt shows one narrative with its expected JSON.
- **Scoped retrieval:** for use case 1 the search is limited to one report at a time.

### API

| Method and path | Body | Result |
|---|---|---|
| `GET /api/health` | | status, model name, whether the API key is set |
| `GET /api/reports` | | the uploaded reports |
| `POST /api/reports` | form field `files` (PDF, one or more) | the uploaded reports |
| `DELETE /api/reports` | | removes all reports and results |
| `POST /api/ask` | `{"question": "..."}` | answer and sources (file, page) |
| `POST /api/analyze-reports` | `{"attributes": ["...", "..."]}` | table and the path of its Excel file |
| `POST /api/recommendations` | `{"text": "..."}` or form field `file` (`.txt`, `.docx`) | table and the path of its Excel file |
| `GET /api/downloads/<file>` | | the Excel file |

## Results

**Use case 1.** Six files were uploaded and three attributes entered. Part of the result:

![Uploaded reports](docs/results/use-case-1-reports.png)

![Result table of use case 1](docs/results/use-case-1-result.png)

The answer for the 2020 report, next to the page of the report it comes from:

![Answer for the 2020 report](docs/results/use-case-1-check-answer.png)
![Page of the 2020 report](docs/results/use-case-1-check-report-page.png)

**Use case 2.** One narrative and its row in the result:

![Patient narrative](docs/results/use-case-2-narrative.png)

![Result row of use case 2](docs/results/use-case-2-result.png)

Both result sheets are in `docs/samples/` (`cdc-reports-output.xlsx`, `personal-recommendations-output.xlsx`), together with the patient narratives used as input (`patient-narratives.txt`). The interface design is in `docs/design/`.

## Run it

Backend (Python 3.12):

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
export OPENAI_API_KEY=<your key>  # Windows: set OPENAI_API_KEY=<your key>
flask --app app run               # http://127.0.0.1:5000
```

Frontend (Node.js 18 or 20):

```bash
cd frontend
npm install
npm start                         # http://localhost:4200, forwards /api to the backend
```

Then upload the report PDFs from the CDC page linked above and try a question, for example: *For the years 2014 and 2020, which age group (Less than 20, 20-44, 45-64, 65+) experienced the highest rate of increase in diabetes cases?*

Tests:

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest
cd frontend && npm test
```

The backend tests run offline: a scripted chat model and a keyword-based embedding stand in for the OpenAI models, and the reports are small PDFs generated by the tests.

Settings (environment variables): `OPENAI_API_KEY` (required), `DIABETES_TOOL_MODEL` (default `gpt-3.5-turbo`), `DIABETES_TOOL_TEMPERATURE` (default `0`), `DIABETES_TOOL_CHUNKS` (chunks per prompt, default `6`), `DIABETES_TOOL_DATA_DIR` (default `backend/data`).

## Key takeaways

- Limiting retrieval to one report per table row is what makes the source of a cell certain. A search over all reports puts passages from several years into one prompt.
- Naming the reply for a missing fact matters as much as the question. Some reports do not cover prevention, and the result says so in those cells.
- Asking for JSON makes a table possible, but the reply still has to be parsed defensively: the model sometimes wraps the JSON in a code fence or a sentence.
- The model also answers from its general knowledge. The diabetes pedigree function is not explained in the CDC reports, yet the model treated a high value as a risk factor.
- Report PDFs differ a lot in how much text can be read from them, so the number of pages read from each report is shown after an upload.

## Limits

- The answers are produced by a language model and can be wrong. The tool is not medical advice.
- Tables inside the PDFs are read as plain text, so large tables can lose their row and column structure.
- Scanned PDFs without a text layer are refused; there is no OCR.
- Use case 1 makes one model call per report and attribute, so many attributes over many reports take a while.
- One shared report library, no user accounts. The Flask development server is meant for local use.
