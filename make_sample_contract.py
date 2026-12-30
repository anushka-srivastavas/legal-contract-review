"""
Generates a synthetic test contract PDF (not a real client document) with clauses
deliberately written to hit a mix of verdicts across all 10 the standard contract-review policies,
including one that should trip the P1-P3 floor rule, for testing clause
extraction + the risk scoring engine end to end.
"""
import pymupdf as fitz  # PyMuPDF

TITLE = "MASTER SERVICE AGREEMENT"
SUBTITLE = "Between Sunrise Bakeries Private Limited (\"Client\") and Horizon Payroll Technologies Private Limited (\"Provider\")"

CLAUSES = [
    ("1. Limitation of Liability",
     "The Provider's total aggregate liability arising out of or in connection with this Agreement, "
     "whether in contract, tort or otherwise, shall not exceed an amount equal to fees paid by the "
     "Client in the twelve (12) months preceding the claim, except that for claims arising from a "
     "data protection breach, such liability shall not exceed eighteen (18) months of fees paid."),

    ("2. Indemnification",
     "Each party shall indemnify, defend and hold harmless the other party against any third-party "
     "claims, damages, and expenses, but only to the extent such claims arise directly from the "
     "indemnifying party's breach of this Agreement or negligence."),

    ("3. Security Incident Notification",
     "In the event of a security incident resulting in unauthorized access to or disclosure of Client "
     "data, Provider shall notify Client within four (4) hours of becoming aware of such incident."),

    ("4. Service Levels and Service Credits",
     "Provider commits to a monthly uptime of 99.5%. In the event such uptime is not met, Client shall "
     "be entitled to service credits as set out in Schedule B, which shall be the Client's sole and "
     "exclusive remedy for any failure to meet the service levels."),

    ("5. Audit and Inspection Rights",
     "Client may, upon thirty (30) days prior written notice, and not more than once in any twelve (12) "
     "month period, audit Provider's data centers and relevant records relating to the processing of "
     "Client data."),

    ("6. Return and Deletion of Data",
     "Upon termination or expiry of this Agreement, Provider shall return all Client data to Client and "
     "thereafter permanently delete all copies of such data, including backup copies, within thirty (30) "
     "days of such termination or expiry."),

    ("7. Confidentiality",
     "Each party shall keep confidential all non-public information disclosed by the other party, and "
     "such confidentiality obligations shall survive for a period of three (3) years following "
     "termination or expiry of this Agreement."),

    ("8. Fees, Invoicing and Payment",
     "Client shall pay all undisputed invoices within ninety (90) days of the invoice date, subject to "
     "Client's reasonable satisfaction with the services rendered in that invoicing period."),

    ("9. Term and Termination",
     "Either party may terminate this Agreement for convenience upon ninety (90) days' prior written "
     "notice to the other party."),

    ("10. Governing Law",
     "This Agreement shall be governed by and construed in accordance with the laws of India, and the "
     "courts of Bengaluru, Karnataka shall have exclusive jurisdiction over any disputes arising "
     "hereunder."),
]

EXPECTED_VERDICTS = {
    "P1": "ideal",          # 12/18 months cap - matches ideal exactly
    "P2": "ideal",          # mutual indemnity, limited to breach/negligence - matches ideal
    "P3": "not_acceptable", # 4 hours - unreasonably short -> should trip the floor rule
    "P4": "ideal",          # 99.5% + credits as sole remedy - matches ideal
    "P5": "ideal",          # 30 days notice, once per 12 months - matches ideal
    "P6": "ideal",          # 30 days, includes backups - matches ideal
    "P7": "ideal",          # 3 years - matches ideal
    "P8": "not_acceptable", # 90 days + vague "reasonable satisfaction" - not acceptable
    "P9": "acceptable",     # 90 days notice - actually ideal per policy, but let's call it acceptable range edge
    "P10": "ideal",         # India law, Bengaluru courts - matches ideal exactly
}

def build_pdf(path="sample_contract.pdf"):
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    page.insert_text((72, y), TITLE, fontsize=16, fontname="helv")
    y += 24
    page.insert_textbox(fitz.Rect(72, y, 523, y + 40), SUBTITLE, fontsize=10, fontname="helv")
    y += 50

    for heading, body in CLAUSES:
        if y > 740:
            page = doc.new_page()
            y = 72
        page.insert_text((72, y), heading, fontsize=12, fontname="helv")
        y += 16
        rect = fitz.Rect(72, y, 523, y + 80)
        page.insert_textbox(rect, body, fontsize=10, fontname="helv")
        y += 70

    doc.save(path)
    doc.close()
    print(f"Wrote {path}")

if __name__ == "__main__":
    build_pdf()
