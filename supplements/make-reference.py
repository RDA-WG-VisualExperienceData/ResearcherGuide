"""Build the checklist's Word reference document from Pandoc's default.

Requires Quarto and python-docx. No research data are read or calculated.
"""

from io import BytesIO
from pathlib import Path
import subprocess

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor


reference = subprocess.check_output(
    ["quarto", "pandoc", "--print-default-data-file", "reference.docx"]
)
document = Document(BytesIO(reference))

for style in document.styles:
    if style.type == 1:
        style.font.name = "Arial"
        style.font.size = Pt(10.5)
        style.paragraph_format.line_spacing = 1
        style.paragraph_format.space_before = Pt(0)
        style.paragraph_format.space_after = Pt(4)

for name in ("Normal", "Body Text", "First Paragraph", "Compact", "Block Text"):
    style = document.styles[name]
    style.font.color.rgb = RGBColor.from_string("24313A")
    style.paragraph_format.widow_control = True

document.styles["Compact"].paragraph_format.space_after = Pt(2)
for level, size in ((1, 16), (2, 13), (3, 11)):
    style = document.styles[f"Heading {level}"]
    style.font.size = Pt(size)
    style.font.bold = True
    style.font.color.rgb = RGBColor.from_string("153A52" if level < 3 else "0F6D78")
    style.paragraph_format.space_before = Pt(9 if level > 1 else 0)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.keep_with_next = True

quote = document.styles["Block Text"]
shade = OxmlElement("w:shd")
shade.set(qn("w:fill"), "FFF4D6")
quote.element.get_or_add_pPr().append(shade)

for section in document.sections:
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = section.bottom_margin = Mm(17)
    section.left_margin = section.right_margin = Mm(20)
    section.footer_distance = Mm(8)
    footer = section.footer.paragraphs[0]
    footer.text = "Supplementary file 1 · "
    footer.runs[0].font.size = Pt(8)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)

document.save(Path(__file__).with_name("field-study-checklist-reference.docx"))
