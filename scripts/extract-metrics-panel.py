"""Extract published panel 2A without changing its contents.

This is PDF infrastructure only; it performs no scientific computation.
Requires pypdf and Poppler's pdftoppm. Run from the repository root.
"""
from pathlib import Path
import subprocess
from pypdf import PdfReader, PdfWriter

root = Path(__file__).resolve().parents[1]
source = root / "assets/figure-sources/Spitschan-Zauner-2026-Figure-2.pdf"
output = root / "images/generated/metrics-dimensions.pdf"
page = PdfReader(source).pages[0]
# Coordinates are PDF points, from the lower-left page corner.
page.cropbox.lower_left = (0, 94.0)
page.cropbox.upper_right = (231.84, 277.44)
writer = PdfWriter()
writer.add_page(page)
with output.open("wb") as stream:
    writer.write(stream)
subprocess.run([
    "pdftoppm", "-cropbox", "-r", "600", "-png", "-singlefile",
    str(output), str(output.with_suffix(""))
], check=True)
