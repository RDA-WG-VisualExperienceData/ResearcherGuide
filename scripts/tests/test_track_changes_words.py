"""Word-redline regressions, checked through OOXML and independent Pandoc reads.

Run with the bundled Python (lxml) and Quarto available:
  python -m unittest discover -s scripts/tests -p 'test_track_changes_words.py'
"""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib

from lxml import etree as E


SCRIPT = Path(__file__).resolve().parents[1] / "track_changes.py"
QUARTO = shutil.which("quarto")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"w": W, "m": M, "r": R}
MAIN = "word/document.xml"
REL = "word/_rels/document.xml.rels"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def package(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def replace_package(path, parts):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)


def revision_text(root, kind):
    return "".join(root.xpath(
        f".//w:{kind}//w:t/text() | .//w:{kind}//w:delText/text()", namespaces=NS))


def unmarked_text(root):
    return "".join(root.xpath(
        ".//w:t[not(ancestor::w:ins) and not(ancestor::w:del)]/text()", namespaces=NS))


def set_paragraph_runs(path, values):
    """Mimic a Word save that splits text without changing emphasis or content."""
    parts = package(path)
    root = E.fromstring(parts[MAIN])
    paragraph = root.find("w:body/w:p", NS)
    for child in list(paragraph):
        if child.tag != f"{{{W}}}pPr":
            paragraph.remove(child)
    for i, value in enumerate(values):
        run = E.SubElement(paragraph, f"{{{W}}}r")
        prop = E.SubElement(run, f"{{{W}}}rPr")
        E.SubElement(prop, f"{{{W}}}rFonts", {f"{{{W}}}ascii": "Arial" if i % 2 else "Calibri"})
        E.SubElement(run, f"{{{W}}}t", {XML_SPACE: "preserve"}).text = value
    parts[MAIN] = E.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    replace_package(path, parts)


def tiny_png(colour):
    """A deterministic one-pixel image fixture, with no external image library."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"\x00" + bytes(colour))) + chunk(b"IEND", b""))


def normalize_pandoc(value):
    """Ignore physical link/run fragmentation, retaining text and destinations.

    Pandoc may read adjacent Word hyperlinks with the same destination as
    separate links. Joining only identical adjacent contexts prevents that
    serialization detail from obscuring a content change. Extracted images
    are compared by bytes because imported baseline paths are intentionally
    renamed in the redline package.
    """
    if isinstance(value, dict):
        value = {key: normalize_pandoc(item) for key, item in value.items()}
        if value.get("t") == "Image":
            target = Path(value["c"][2][0])
            value["c"][2][0] = "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest()
        return value
    if isinstance(value, list):
        result = []
        for item in map(normalize_pandoc, value):
            previous = result[-1] if result else None
            if isinstance(previous, dict) and isinstance(item, dict):
                if previous.get("t") == item.get("t") == "Str":
                    previous["c"] += item["c"]
                    continue
                if (previous.get("t") == item.get("t") == "Link" and
                        previous["c"][0] == item["c"][0] and
                        previous["c"][2] == item["c"][2]):
                    previous["c"][1] = normalize_pandoc(previous["c"][1] + item["c"][1])
                    continue
            result.append(item)
        return result
    return value


@unittest.skipUnless(QUARTO, "Quarto/Pandoc is required for independent DOCX projections")
class WordRevisionTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="docx-word-revisions-")
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.serial = 0

    def run_command(self, *args):
        result = subprocess.run(args, text=True, capture_output=True)
        if result.returncode:
            self.fail(f"Command failed ({result.returncode}): {' '.join(map(str, args))}\n"
                      f"{result.stdout}\n{result.stderr}")
        return result.stdout

    def document(self, name, source):
        markdown = self.folder / (name + ".md")
        markdown.write_text(source, encoding="UTF-8")
        docx = self.folder / (name + ".docx")
        self.run_command(QUARTO, "pandoc", str(markdown), "--from=markdown", "-o", str(docx))
        return docx

    def compare(self, old, new):
        self.serial += 1
        output = self.folder / f"redline-{self.serial}.docx"
        report = json.loads(self.run_command(
            sys.executable, str(SCRIPT), str(old), str(new), str(output),
            "--alignment", "content", "--granularity", "word", "--author", "Regression Test"))
        self.assertEqual(report["granularity"], "word")
        self.assertTrue(all(report["checks"].values()), report["checks"])
        root = E.fromstring(package(output)[MAIN])
        self.assert_pandoc_projections(output, old, new)
        return root, report, output

    def pandoc_content(self, path, action="accept"):
        self.serial += 1
        extracted = self.folder / f"media-{self.serial}"
        source = json.loads(self.run_command(
            QUARTO, "pandoc", str(path), "--from=docx", "--to=json",
            "--track-changes=" + action, "--extract-media=" + str(extracted)))
        return normalize_pandoc(source["blocks"])

    def assert_pandoc_projections(self, redline, old, new):
        self.assertEqual(self.pandoc_content(redline, "accept"), self.pandoc_content(new),
                         "Independent Pandoc accept-all differs from the new document")
        self.assertEqual(self.pandoc_content(redline, "reject"), self.pandoc_content(old),
                         "Independent Pandoc reject-all differs from the baseline")

    def assert_inline_only(self, root):
        self.assertEqual(len(root.findall("w:body/w:p", NS)), 1)
        self.assertFalse(root.xpath(".//w:pPr/w:rPr/w:ins | .//w:pPr/w:rPr/w:del", namespaces=NS),
                         "A small edit must not mark the whole paragraph")

    def test_one_word_edit_leaves_shared_words_unmarked(self):
        old = self.document("old", "The measured light remains stable.\n")
        new = self.document("new", "The estimated light remains stable.\n")
        root, _, _ = self.compare(old, new)
        self.assert_inline_only(root)
        self.assertEqual(revision_text(root, "del"), "measured")
        self.assertEqual(revision_text(root, "ins"), "estimated")
        self.assertEqual(unmarked_text(root), "The  light remains stable.")

    def test_shared_word_spanning_word_runs_stays_unmarked(self):
        for split_side in ("old", "new"):
            with self.subTest(split_side=split_side):
                old = self.document("old-" + split_side, "The measurement remains stable.\n")
                new = self.document("new-" + split_side, "The measurement remains clear.\n")
                ending = "stable." if split_side == "old" else "clear."
                set_paragraph_runs(old if split_side == "old" else new,
                                   ["The mea", "sure", "ment remains " + ending])
                root, _, _ = self.compare(old, new)
                self.assert_inline_only(root)
                self.assertEqual(revision_text(root, "del"), "stable")
                self.assertEqual(revision_text(root, "ins"), "clear")
                self.assertEqual(unmarked_text(root), "The measurement remains .")

    def test_punctuation_and_spacing_changes_do_not_mark_shared_words(self):
        old = self.document("old", "A clear result, with two samples.\n")
        new = self.document("new", "A clear result; with two samples.\n")
        set_paragraph_runs(old, ["A clear result, with  two samples."])
        set_paragraph_runs(new, ["A clear result; with two samples."])
        root, _, _ = self.compare(old, new)
        self.assert_inline_only(root)
        self.assertEqual(revision_text(root, "del"), ",  ")
        self.assertEqual(revision_text(root, "ins"), "; ")
        self.assertEqual(unmarked_text(root), "A clear result withtwo samples.")
        for node in root.xpath(".//w:delText | .//w:ins//w:t", namespaces=NS):
            self.assertEqual(node.get(XML_SPACE), "preserve")

    def test_link_label_edit_keeps_shared_label_and_destination(self):
        target = "https://example.org/guide"
        old = self.document("old", f"Read the [old guide]({target}) today.\n")
        new = self.document("new", f"Read the [new guide]({target}) today.\n")
        root, _, output = self.compare(old, new)
        self.assert_inline_only(root)
        self.assertEqual(revision_text(root, "del"), "old")
        self.assertEqual(revision_text(root, "ins"), "new")
        self.assertEqual(unmarked_text(root), "Read the  guide today.")
        relationships = {item.get("Id"): item.get("Target")
                         for item in E.fromstring(package(output)[REL])}
        for link in root.findall(".//w:hyperlink", NS):
            self.assertEqual(relationships[link.get(f"{{{R}}}id")], target)
        self.assertFalse(root.xpath(".//w:ins/w:hyperlink | .//w:del/w:hyperlink", namespaces=NS))

    def test_changed_link_destination_is_not_hidden_by_identical_label(self):
        old = self.document("old", "Read the [shared guide](https://example.org/old) today.\n")
        new = self.document("new", "Read the [shared guide](https://example.org/new) today.\n")
        root, _, output = self.compare(old, new)
        self.assert_inline_only(root)
        self.assertEqual(revision_text(root, "del"), "shared guide")
        self.assertEqual(revision_text(root, "ins"), "shared guide")
        self.assertEqual(unmarked_text(root), "Read the  today.")
        relationships = {item.get("Id"): item.get("Target")
                         for item in E.fromstring(package(output)[REL])}
        for kind, expected in (("del", "old"), ("ins", "new")):
            links = root.xpath(f".//w:hyperlink[.//w:{kind}]", namespaces=NS)
            self.assertTrue(links)
            self.assertEqual({relationships[link.get(f"{{{R}}}id")] for link in links},
                             {"https://example.org/" + expected})

    def test_changed_equation_is_atomic_and_surrounding_words_are_unmarked(self):
        old = self.document("old", "The stable equation $x + 1$ remains useful.\n")
        new = self.document("new", "The stable equation $x + 2$ remains useful.\n")
        root, _, _ = self.compare(old, new)
        self.assert_inline_only(root)
        self.assertEqual(unmarked_text(root), "The stable equation  remains useful.")
        equations = root.findall(".//m:oMath", NS)
        self.assertEqual(len(equations), 2)
        self.assertEqual({E.QName(node.getparent()).localname for node in equations}, {"ins", "del"})
        for equation in equations:
            self.assertFalse(equation.xpath(".//w:ins | .//w:del", namespaces=NS))
            self.assertEqual(len(equation.findall(".//m:t", NS)), 3)

    def test_changed_image_is_atomic_and_surrounding_words_are_unmarked(self):
        before, after = self.folder / "before.png", self.folder / "after.png"
        before.write_bytes(tiny_png((255, 0, 0)))
        after.write_bytes(tiny_png((0, 0, 255)))
        old = self.document("old", f"A stable image ![example]({before}){{width=0.2in}} remains useful.\n")
        new = self.document("new", f"A stable image ![example]({after}){{width=0.2in}} remains useful.\n")
        root, _, _ = self.compare(old, new)
        self.assert_inline_only(root)
        self.assertEqual(unmarked_text(root), "A stable image  remains useful.")
        drawings = root.findall(".//w:drawing", NS)
        self.assertEqual(len(drawings), 2)
        self.assertEqual({E.QName(node.getparent().getparent()).localname for node in drawings}, {"ins", "del"})
        for drawing in drawings:
            self.assertFalse(drawing.xpath(".//w:ins | .//w:del", namespaces=NS))

    def test_cell_word_edit_preserves_table_and_unchanged_cells(self):
        old_source = "| Measure | Description |\n|---|---|\n| Morning | Bright light recorded |\n| Evening | Stable low light |\n"
        old = self.document("old", old_source)
        new = self.document("new", old_source.replace("Bright", "Dim"))
        root, _, _ = self.compare(old, new)
        tables = root.findall("w:body/w:tbl", NS)
        self.assertEqual(len(tables), 1, "An inline cell edit must not duplicate the table")
        self.assertEqual(len(tables[0].findall("w:tr", NS)), 3)
        self.assertEqual(len(tables[0].findall(".//w:tc", NS)), 6)
        self.assertFalse(root.xpath(".//w:trPr/w:ins | .//w:trPr/w:del", namespaces=NS))
        self.assertEqual(revision_text(root, "del"), "Bright")
        self.assertEqual(revision_text(root, "ins"), "Dim")
        self.assertEqual(unmarked_text(root), "MeasureDescriptionMorning light recordedEveningStable low light")

    def test_replaced_figure_precedes_replacement_without_linking_both_pages(self):
        before, after = self.folder / "before.png", self.folder / "after.png"
        before.write_bytes(tiny_png((255, 0, 0)))
        after.write_bytes(tiny_png((0, 0, 255)))
        documents = [self.document(name, f"Shared introduction.\n\n![]({path}){{width=1in}}\n\nShared caption.\n")
                     for name, path in (("old", before), ("new", after))]
        for document in documents:
            parts = package(document)
            root = E.fromstring(parts[MAIN])
            paragraph = root.xpath(".//w:p[w:r/w:drawing]", namespaces=NS)[0]
            prop = paragraph.find(f"{{{W}}}pPr")
            if prop is None:
                prop = E.Element(f"{{{W}}}pPr"); paragraph.insert(0, prop)
            E.SubElement(prop, f"{{{W}}}keepNext")
            parts[MAIN] = E.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            replace_package(document, parts)
        root, _, _ = self.compare(*documents)
        figures = root.xpath(".//w:body/w:p[.//w:drawing]", namespaces=NS)
        self.assertEqual(len(figures), 2)
        self.assertTrue(figures[0].xpath(".//w:del//w:drawing", namespaces=NS))
        self.assertTrue(figures[1].xpath(".//w:ins//w:drawing", namespaces=NS))
        self.assertEqual(figures[0].find("w:pPr/w:keepNext", NS).get(f"{{{W}}}val"), "false")
        self.assertIsNotNone(figures[1].find("w:pPr/w:keepNext", NS))
        self.assertIn("Shared caption.", unmarked_text(root))

    def test_inserted_paragraph_does_not_shift_neighbouring_word_edits(self):
        old_source = "Alpha stable context old value.\n\nBeta stable context old result.\n"
        new_source = ("Alpha stable context revised value.\n\n"
                      "Entirely new standalone paragraph.\n\n"
                      "Beta stable context revised result.\n")
        old = self.document("old", old_source)
        new = self.document("new", new_source)
        root, _, _ = self.compare(old, new)
        paragraphs = root.findall("w:body/w:p", NS)
        self.assertEqual(len(paragraphs), 3)
        self.assertEqual(unmarked_text(paragraphs[0]), "Alpha stable context  value.")
        self.assertEqual(unmarked_text(paragraphs[2]), "Beta stable context  result.")
        for paragraph in (paragraphs[0], paragraphs[2]):
            self.assertEqual(revision_text(paragraph, "del"), "old")
            self.assertEqual(revision_text(paragraph, "ins"), "revised")
            self.assertFalse(paragraph.xpath("w:pPr/w:rPr/w:ins | w:pPr/w:rPr/w:del", namespaces=NS))
        self.assertEqual(revision_text(paragraphs[1], "ins"), "Entirely new standalone paragraph.")
        self.assertIsNotNone(paragraphs[1].find("w:pPr/w:rPr/w:ins", NS))


if __name__ == "__main__":
    unittest.main()
