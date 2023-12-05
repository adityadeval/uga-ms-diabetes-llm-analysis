"""Writes a result table to an Excel file."""
from pathlib import Path
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

# Long answers get a wide column with wrapped text; short values (a year, an age) a narrow one.
WIDE_COLUMN = 60
NARROW_COLUMN = 22
LONG_TEXT = 40


def write_table(columns: List[str], rows: List[List[str]], path: Path, sheet_name: str = "Sheet1") -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name

    sheet.append(columns)
    for cell in sheet[1]:
        cell.font = Font(bold=True)

    for row in rows:
        sheet.append(row)

    for index, column in enumerate(columns, start=1):
        longest = max([len(column)] + [len(str(row[index - 1])) for row in rows])
        sheet.column_dimensions[get_column_letter(index)].width = (
            WIDE_COLUMN if longest > LONG_TEXT else NARROW_COLUMN
        )

    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    sheet.freeze_panes = "A2"
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
    return path
