"""Content-alignment regressions, including independent Pandoc projections.

Run with Python + lxml and Quarto/Pandoc available:
  python -m unittest discover -s scripts/tests -p 'test_track_changes*.py'
"""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "track_changes.py"
SPEC = importlib.util.spec_from_file_location("track_changes", SCRIPT)
TC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TC)


def parts(body, styles="", relationships="", media=None):
    document = ('<w:document xmlns:w="' + TC.W + '" xmlns:r="' + TC.R
                + '" xmlns:m="' + TC.M + '" xmlns:a="' + TC.A
                + '"><w:body>' + body + '</w:body></w:document>')
    result = {TC.MAIN: document.encode(),
              "word/styles.xml": ('<w:styles xmlns:w="' + TC.W + '">' + styles + '</w:styles>').encode(),
              TC.REL: ('<Relationships xmlns="' + TC.P + '">' + relationships + '</Relationships>').encode()}
    result.update(media or {})
    return result


def paragraph(text, properties=""):
    return '<w:p>' + properties + '<w:r><w:t>' + text + '</w:t></w:r></w:p>'


class ContentProtectionTest(unittest.TestCase):
    def assert_content_differs(self, first, second):
        self.assertNotEqual(TC.canonical_content_signature(first), TC.canonical_content_signature(second))

    def test_heading_role_is_protected_and_direct_body_override_works(self):
        style = ('<w:style w:type="paragraph" w:styleId="H"><w:name w:val="Heading 1"/>'
                 '<w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>')
        body = parts(paragraph("Identical words"), style)
        heading = parts(paragraph("Identical words", '<w:pPr><w:pStyle w:val="H"/></w:pPr>'), style)
        overridden = parts(paragraph("Identical words", '<w:pPr><w:pStyle w:val="H"/>'
                                     '<w:outlineLvl w:val="9"/></w:pPr>'), style)
        self.assert_content_differs(body, heading)
        self.assertEqual(TC.canonical_content_signature(body), TC.canonical_content_signature(overridden))

    def test_subscript_and_table_merge_structure_are_protected(self):
        regular = parts(paragraph("CO2"))
        subscript = parts('<w:p><w:r><w:t>CO</w:t></w:r><w:r><w:rPr>'
                          '<w:vertAlign w:val="subscript"/></w:rPr><w:t>2</w:t></w:r></w:p>')
        self.assert_content_differs(regular, subscript)
        table = '<w:tbl><w:tr><w:tc>{}' + paragraph("Same cell") + '</w:tc></w:tr></w:tbl>'
        self.assert_content_differs(parts(table.format('')), parts(table.format(
            '<w:tcPr><w:gridSpan w:val="2"/></w:tcPr>')))

    def test_link_destination_and_image_bytes_are_protected(self):
        link = '<w:p><w:hyperlink r:id="link"><w:r><w:t>Same label</w:t></w:r></w:hyperlink></w:p>'
        relationship = '<Relationship Id="link" Type="' + TC.R + '/hyperlink" Target="{}" TargetMode="External"/>'
        self.assert_content_differs(parts(link, relationships=relationship.format('https://example.org/a')),
                                    parts(link, relationships=relationship.format('https://example.org/b')))
        drawing = '<w:p><w:r><w:drawing><a:blip r:embed="image"/></w:drawing></w:r></w:p>'
        relationship = '<Relationship Id="image" Type="' + TC.R + '/image" Target="media/test.png"/>'
        self.assert_content_differs(parts(drawing, relationships=relationship, media={'word/media/test.png': b'one'}),
                                    parts(drawing, relationships=relationship, media={'word/media/test.png': b'two'}))

    def test_math_font_noise_is_ignored_but_fraction_order_is_protected(self):
        equation = ('<w:p><m:oMath><m:f><m:num><m:r>{}<m:t>a</m:t></m:r></m:num>'
                    '<m:den><m:r><m:t>b</m:t></m:r></m:den></m:f></m:oMath></w:p>')
        original = parts(equation.format(''))
        fonts = '<w:rPr><w:rFonts w:ascii="Cambria Math"/><w:sz w:val="24"/></w:rPr>'
        self.assertEqual(TC.canonical_content_signature(original),
                         TC.canonical_content_signature(parts(equation.format(fonts))))
        reversed_fraction = equation.format('').replace('<m:t>a</m:t>', '<m:t>temp</m:t>')
        reversed_fraction = reversed_fraction.replace('<m:t>b</m:t>', '<m:t>a</m:t>')
        reversed_fraction = reversed_fraction.replace('<m:t>temp</m:t>', '<m:t>b</m:t>')
        self.assert_content_differs(original, parts(reversed_fraction))

    def test_empty_hyperlinks_are_ignored_but_other_empty_fields_are_protected(self):
        field = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>{}</w:instrText></w:r>'
                 '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>')
        clean = parts(paragraph('Visible'))
        empty_link = '<w:hyperlink r:id="missing"/>' + field.format('HYPERLINK "https://example.org"')
        with_link = parts(paragraph('Visible').replace('</w:p>', empty_link + '</w:p>'))
        self.assertEqual(TC.canonical_content_signature(clean), TC.canonical_content_signature(with_link))
        with_page = parts(paragraph('Visible').replace('</w:p>', field.format('PAGE') + '</w:p>'))
        self.assert_content_differs(clean, with_page)

    def test_word_hyperlink_field_and_xml_hyperlink_are_equivalent(self):
        relationship = '<Relationship Id="link" Type="' + TC.R + '/hyperlink" Target="https://example.org/a" TargetMode="External"/>'
        link = parts('<w:p><w:hyperlink r:id="link"><w:r><w:t>Visible</w:t></w:r></w:hyperlink></w:p>',
                     relationships=relationship)
        field = ('<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                 '<w:r><w:instrText> HYPERLINK "https://example.org/a" \\h </w:instrText></w:r>'
                 '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>Visible</w:t></w:r>'
                 '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
        self.assertEqual(TC.canonical_content_signature(link), TC.canonical_content_signature(parts(field)))
        self.assert_content_differs(link, parts(field.replace('https://example.org/a', 'https://example.org/b')))


class ContentProjectionTest(unittest.TestCase):
    def test_word_save_noise_does_not_hide_edits_or_create_full_document_redline(self):
        old = '# Heading\n\nStable *emphasis* and [link](https://example.org/).\n\nOld words.\n\nInline $x+1$.\n\n| A | B |\n|---|---|\n| one | two |\n'
        new = old.replace('Old words.', 'Revised words.')
        with tempfile.TemporaryDirectory(prefix='docx-content-revisions-') as directory:
            folder = Path(directory)
            def run(*args):
                return subprocess.run(args, check=True, text=True, capture_output=True).stdout
            for label, source in [('old', old), ('new', new)]:
                (folder / (label + '.md')).write_text(source)
                run('quarto', 'pandoc', str(folder / (label + '.md')), '-o', str(folder / (label + '.docx')))
            baseline = TC.package(folder / 'old.docx')
            root = TC.xml(baseline[TC.MAIN])
            # Represent a Word save: run splitting, proofing IDs, direct fonts,
            # neutral bookmarks and the math font properties Word inserts.
            for p in root.iter(TC.q('p')):
                p.set(TC.q('rsidR'), '12345678')
                for run_node in list(p.iter(TC.q('r'))):
                    texts = run_node.findall(TC.q('t'))
                    if len(texts) != 1 or len(texts[0].text or '') < 2: continue
                    text = texts[0].text; cut = len(text) // 2
                    left, right = copy.deepcopy(run_node), copy.deepcopy(run_node)
                    left.find(TC.q('t')).text = text[:cut]; right.find(TC.q('t')).text = text[cut:]
                    parent = run_node.getparent(); index = parent.index(run_node)
                    parent.remove(run_node); parent.insert(index, left); parent.insert(index + 1, right)
            for run_node in list(root.iter(TC.q('r'))) + list(root.iter('{' + TC.M + '}r')):
                prop = run_node.find(TC.q('rPr'))
                if prop is None: prop = TC.E.Element(TC.q('rPr')); run_node.insert(0, prop)
                TC.E.SubElement(prop, TC.q('rFonts'), {TC.q('ascii'): 'Cambria Math'})
            # Word sometimes converts a visible hyperlink to a field code.
            link = next(n for n in root.iter(TC.q('hyperlink')) if n.get('{' + TC.R + '}id'))
            target = TC.rels(baseline, TC.MAIN)[link.get('{' + TC.R + '}id')].get('Target')
            parent = link.getparent(); index = parent.index(link)
            field_runs = []
            for kind in ('begin', 'instruction', 'separate'):
                run_node = TC.E.Element(TC.q('r'))
                if kind == 'instruction':
                    TC.E.SubElement(run_node, TC.q('instrText')).text = ' HYPERLINK "' + target + '" '
                else: TC.E.SubElement(run_node, TC.q('fldChar'), {TC.q('fldCharType'): kind})
                field_runs.append(run_node)
            field_runs.extend(copy.deepcopy(list(link)))
            end = TC.E.Element(TC.q('r')); TC.E.SubElement(end, TC.q('fldChar'), {TC.q('fldCharType'): 'end'})
            field_runs.append(end); parent.remove(link)
            for offset, run_node in enumerate(field_runs): parent.insert(index + offset, run_node)
            baseline[TC.MAIN] = TC.encode(root)
            noisy = folder / 'word-saved.docx'; TC.save_package(baseline, noisy)
            output = folder / 'redline.docx'
            report = json.loads(run(sys.executable, str(SCRIPT), str(noisy), str(folder / 'new.docx'),
                                    str(output), '--alignment', 'content'))
            self.assertTrue(all(report['checks'].values()))
            self.assertEqual(report['counts']['unchanged_blocks'], 4)
            self.assertEqual(report['counts']['deleted_blocks'], 1)
            self.assertEqual(report['counts']['inserted_blocks'], 1)
            # Pandoc is independent of the script's OOXML projection code.
            for action, reference in [('accept', 'new'), ('reject', 'old')]:
                actual = run('quarto', 'pandoc', str(output), '--from=docx', '--to=markdown', '--track-changes=' + action)
                expected = run('quarto', 'pandoc', str(folder / (reference + '.docx')), '--from=docx', '--to=markdown')
                self.assertEqual(actual, expected, action)
            default = json.loads(run(sys.executable, str(SCRIPT), str(noisy), str(folder / 'new.docx'),
                                     str(folder / 'formatting.docx')))
            self.assertEqual(default['alignment'], 'formatting')
            self.assertEqual(default['counts']['unchanged_blocks'], 0)


if __name__ == '__main__':
    unittest.main()
