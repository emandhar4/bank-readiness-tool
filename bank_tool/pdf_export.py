"""Turn the markdown memo into a simple one- or two-page PDF (fpdf2, core fonts only)."""
from __future__ import annotations

import re
from datetime import date

from fpdf import FPDF

_REPLACE = {"\u2192": "->", "\u2013": "-", "\u2014": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"',
            "\u201d": '"', "\u2026": "...", "\u00b7": "-", "\u2022": "-", "\u2264": "<=", "\u2265": ">="}


def _latin1(text: str) -> str:
    for k, v in _REPLACE.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


def memo_pdf(bank: str, memo_md: str, disclaimer: str, source_note: str) -> bytes:
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(True, margin=18)
    pdf.set_margins(20, 18, 20)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 8, _latin1(f"Innovation Readiness Memo: {bank}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(90, 90, 90)
    pdf.multi_cell(0, 5, _latin1(f"Prepared {date.today():%B %d, %Y} - {source_note}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_text_color(0, 0, 0)
    for raw in memo_md.splitlines():
        line = _latin1(raw.rstrip())
        if not line.strip():
            pdf.ln(2)
            continue
        if line.startswith("#"):
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 12)
            pdf.multi_cell(0, 7, line.lstrip("#").strip(), new_x="LMARGIN", new_y="NEXT")
            continue
        pdf.set_font("Helvetica", "", 10.5)
        indent = 4 if re.match(r"^\s*([-*]|\d+\.)\s", line) else 0
        line = re.sub(r"^\s*[-*]\s", "- ", line)
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(0, 5.5, line, markdown=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(110, 110, 110)
    pdf.multi_cell(0, 4.5, _latin1(disclaimer), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
