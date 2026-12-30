"""
Stage 2: PDF -> clauses.
Extracts text from an uploaded contract PDF and splits it into individual clauses
by detecting numbered headings (e.g. "1. Limitation of Liability", "2. Indemnification").
Each clause keeps its page number and exact text, so later stages can "quote the PDF"
for grounding (prove a flagged clause really says what we claim it says).
"""
import re
import pymupdf

# Matches headings like "1. Limitation of Liability" or "10. Governing Law" at the
# start of a line. Real client contracts won't always number things this cleanly -
# this is a first-pass heuristic; it will need loosening once we test on real files.
HEADING_RE = re.compile(r"^\s*(\d{1,2})\.\s+(.+)$", re.MULTILINE)


def extract_clauses(pdf_bytes: bytes) -> list[dict]:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    full_text = ""
    page_breaks = []  # (char_offset_in_full_text, page_number)
    for page_num, page in enumerate(doc):
        page_breaks.append((len(full_text), page_num + 1))
        full_text += page.get_text()

    headings = list(HEADING_RE.finditer(full_text))
    if not headings:
        doc.close()
        return [{"clause_no": None, "heading": None, "text": full_text.strip(), "page": 1}]

    clauses = []
    for i, m in enumerate(headings):
        start = m.start()
        end = headings[i + 1].start() if i + 1 < len(headings) else len(full_text)
        chunk = full_text[start:end].strip()
        # figure out which page this clause starts on
        page_no = 1
        for offset, pg in page_breaks:
            if offset <= start:
                page_no = pg
        clauses.append({
            "clause_no": m.group(1),
            "heading": m.group(2).strip(),
            "text": chunk,
            "page": page_no,
        })

    doc.close()
    return clauses
