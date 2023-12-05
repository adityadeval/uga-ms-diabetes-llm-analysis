"""The prompts of the tool.

Techniques used:
  - a system message that fixes the model's role and keeps it to the supplied text (grounding),
  - an explicit way out ("Unknown", "not stated") so that a missing fact is not invented,
  - a required output format (JSON) wherever the answer is put into a table,
  - one worked example (few-shot) for the patient analysis, where the format matters most.
"""
from langchain.prompts import ChatPromptTemplate

ANALYST_ROLE = (
    "You are an analyst of public-health statistics on diabetes. You work with the National "
    "Diabetes Statistics Reports published by the Centers for Disease Control and Prevention (CDC). "
    "Answer only from the report extracts you are given. Each extract starts with its file name "
    "and page in square brackets."
)

# ---------------------------------------------------------------------------- free question

QUESTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", ANALYST_ROLE),
        (
            "human",
            "Report extracts:\n\n{context}\n\n"
            "Question: {question}\n\n"
            "Rules:\n"
            "- When the question compares years, give the figure of each year and name the year.\n"
            "- Quote numbers exactly as the reports print them, with their unit.\n"
            "- If the extracts do not contain the answer, reply exactly: "
            "The uploaded reports do not state this.\n"
            "Answer in at most five sentences.",
        ),
    ]
)

# ---------------------------------------------------------------------------- use case 1

REPORT_DETAILS_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", ANALYST_ROLE),
        (
            "human",
            "This is the opening text of the file \"{file_name}\":\n\n{opening_text}\n\n"
            "Give the title of the document and its year of publication.\n"
            "Reply with JSON only, in this form:\n"
            '{{"title": "...", "year": "..."}}\n'
            'Use "Unknown" for a value that the text does not print. Do not guess a year from the file name.',
        ),
    ]
)

ATTRIBUTE_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", ANALYST_ROLE),
        (
            "human",
            "Extracts from the report \"{file_name}\":\n\n{context}\n\n"
            "Topic: {attribute}\n\n"
            "Summarise what this report states about the topic, in at most three sentences. "
            "Name the conditions, factors or measures the report lists. "
            "If the report does not address the topic, reply exactly: Not stated in this report.",
        ),
    ]
)

# ---------------------------------------------------------------------------- use case 2

PATIENT_FIELDS = [
    "patient_name",
    "age",
    "sugar_level",
    "risk_factors",
    "likelihood_of_diabetes",
    "preventive_measure",
]

PATIENT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an analyst of public-health statistics on diabetes. You read what a person "
            "writes about their own health values and relate it to the CDC report extracts you are "
            "given. You do not diagnose; you point out risk factors and preventive measures.",
        ),
        (
            "human",
            "CDC report extracts on risk factors and prevention:\n\n{context}\n\n"
            "Reply with JSON only, with exactly these keys: patient_name, age, sugar_level, "
            "risk_factors, likelihood_of_diabetes, preventive_measure.\n"
            "- sugar_level is the glucose value the person states.\n"
            "- risk_factors names the stated values that raise the risk, with the value in brackets.\n"
            "- likelihood_of_diabetes is High, Medium or Low, or Unknown when the stated values do not allow a judgement.\n"
            "- preventive_measure lists measures that fit this person.\n"
            'Use "Unknown" for anything the person does not state.\n\n'
            "Example\n"
            "Text: Hi, I'm Dana. My glucose came back at 182 and my BMI is 36.1. I am 47 and my "
            "mother has diabetes.\n"
            'JSON: {{"patient_name": "Dana", "age": "47", "sugar_level": "182", '
            '"risk_factors": "High glucose level (182), high BMI (36.1) and a family history of diabetes", '
            '"likelihood_of_diabetes": "High", '
            '"preventive_measure": "Lose weight through a balanced diet and regular physical activity, '
            'and have blood glucose checked regularly with a healthcare provider"}}\n\n'
            "Text: {narrative}\n"
            "JSON:",
        ),
    ]
)
