from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.enums import TA_LEFT, TA_CENTER


def text_to_pdf(text: str, title: str = "Document") -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()
    normal = ParagraphStyle(
        "normal", parent=styles["Normal"],
        fontSize=10, leading=14, spaceAfter=4,
    )
    heading = ParagraphStyle(
        "heading", parent=styles["Normal"],
        fontSize=11, leading=14, spaceBefore=8, spaceAfter=4,
        textColor=colors.HexColor("#1a1a2e"), fontName="Helvetica-Bold",
    )
    name_style = ParagraphStyle(
        "name", parent=styles["Normal"],
        fontSize=16, leading=20, spaceAfter=6,
        fontName="Helvetica-Bold", alignment=TA_CENTER,
    )

    story = []
    lines = text.split("\n")

    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            story.append(Spacer(1, 4))
            continue

        # First non-empty line = name (centred, large)
        if i == 0 or (i <= 2 and story == []):
            story.append(Paragraph(line, name_style))
        # ALL CAPS section headers
        elif line.isupper() and len(line) < 40:
            story.append(Paragraph(line, heading))
        # Bullet points
        elif line.startswith("•") or line.startswith("-"):
            story.append(Paragraph(line.replace("•", "•&nbsp;"), normal))
        else:
            story.append(Paragraph(line, normal))

    doc.build(story)
    return buffer.getvalue()
