import re

import pdfplumber


def clean_pdf_text(text):
    """Remove the (cid:NNN) codes pdfplumber prints for glyphs it cannot decode.

    A code at the start of a line is a bullet symbol, so it becomes a real bullet that the
    section extractors already strip. Any other code is dropped."""
    text = re.sub(r"^[ \t]*\(cid:\d+\)[ \t]*", "\u2022 ", text, flags=re.MULTILINE)
    return re.sub(r"\(cid:\d+\)", "", text)


def extract_text_pdf(path):
    text = ""
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text = text + page_text + "\n"
    return clean_pdf_text(text)
