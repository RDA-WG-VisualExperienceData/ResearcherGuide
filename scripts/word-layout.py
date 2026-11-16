#!/usr/bin/env python3
"""Apply content-preserving submission layout to Quarto's DOCX (requires lxml).

Unwrap Quarto's single-cell float containers, retain the editable data table,
size captions, preserve template line numbering, and transfer source alt text.
No scientific values or prose are changed. Run after rendering, before redlining.
"""
import argparse
import json
import re
import struct
import posixpath
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree as E

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
WP = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
PIC = 'http://schemas.openxmlformats.org/drawingml/2006/picture'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS = {'w': W, 'wp': WP, 'a': A, 'pic': PIC, 'r': R}
def q(name): return '{' + W + '}' + name
def child(parent, name, **attrs):
    item = parent.find(q(name))
    if item is None: item = E.SubElement(parent, q(name))
    for key, value in attrs.items(): item.set(q(key), str(value))
    return item
def props(node):
    name = {'p': 'pPr', 'r': 'rPr', 'tbl': 'tblPr', 'tr': 'trPr'}[E.QName(node).localname]
    found = node.find(q(name))
    if found is None:
        found = E.Element(q(name)); node.insert(0, found)
    return found
def text(node): return ''.join(node.itertext()) if node.tag == q('t') else ''.join(x.text or '' for x in node.iter(q('t')))
def set_size(p, size):
    for r in p.iter(q('r')):
        rp = props(r); child(rp, 'sz', val=size); child(rp, 'szCs', val=size)
def encode(root): return E.tostring(root, encoding='UTF-8', xml_declaration=True, standalone=True)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('docx', type=Path)
parser.add_argument('--source', type=Path, default=Path('index.qmd'))
args = parser.parse_args()
with ZipFile(args.docx) as z: parts = {n: z.read(n) for n in z.namelist()}
root = E.fromstring(parts['word/document.xml'])
body = root.find(q('body'))
original = text(root)
original_images = len(root.findall('.//wp:inline', NS))
# Quarto's custom title block refers to Author, which the MeLiDos template
# does not define. LibreOffice can ignore direct line-number suppression for
# an undefined style. Define it using the same default paragraph inheritance.
styles = E.fromstring(parts['word/styles.xml'])
author_style = next((s for s in styles.findall(q('style'))
                     if s.get(q('styleId')) == 'Author'), None)
if author_style is None:
    default_style = next(s for s in styles.findall(q('style'))
                         if s.get(q('type')) == 'paragraph' and s.get(q('default')) == '1')
    author_style = E.SubElement(styles, q('style'))
    author_style.set(q('type'), 'paragraph')
    author_style.set(q('styleId'), 'Author')
    author_style.set(q('customStyle'), '1')
    child(author_style, 'name', val='Author')
    child(author_style, 'basedOn', val=default_style.get(q('styleId')))
child(child(author_style, 'pPr'), 'suppressLineNumbers', val='1')
if not any(s.get(q('styleId')) == 'Caption' for s in styles.findall(q('style'))):
    caption_style = E.SubElement(styles, q('style'))
    caption_style.set(q('type'), 'paragraph')
    caption_style.set(q('styleId'), 'Caption')
    child(caption_style, 'name', val='Caption')
    default_style = next(s for s in styles.findall(q('style'))
                         if s.get(q('type')) == 'paragraph' and s.get(q('default')) == '1')
    child(caption_style, 'basedOn', val=default_style.get(q('styleId')))
# Use an installed, portable monospace face so printed R output preserves
# column alignment in Word and in the independent PDF preview.
for style in styles.findall(q('style')):
    if style.get(q('styleId')) == 'AuthorQuery':
        # Preserve author-requested highlighting from the source's explicit
        # custom-style span, including when the document is regenerated.
        child(child(style, 'rPr'), 'highlight', val='yellow')
    if style.get(q('styleId')) in {'SourceCode', 'VerbatimChar'}:
        code_props = child(style, 'rPr')
        fonts = child(code_props, 'rFonts', ascii='Courier New', hAnsi='Courier New', cs='Courier New')
        for attr in ('asciiTheme', 'hAnsiTheme', 'csTheme', 'eastAsiaTheme'):
            fonts.attrib.pop(q(attr), None)
        child(code_props, 'sz', val=20)
        child(code_props, 'szCs', val=20)
parts['word/styles.xml'] = encode(styles)
# Materialise the explicit author-query highlight on runs as well: some DOCX
# readers do not display highlighting inherited from a character style.
for run in root.iter(q('r')):
    run_props = run.find(q('rPr'))
    run_style = run_props.find(q('rStyle')) if run_props is not None else None
    if run_style is not None and run_style.get(q('val')) == 'AuthorQuery':
        child(run_props, 'highlight', val='yellow')
alt = {}
widths = {}
sources = [args.source] + list((args.source.parent / '_includes').glob('*.qmd'))
for source in sources:
    source_text = source.read_text()
    for line in source_text.splitlines():
        if line.startswith('![') and 'fig-alt=' in line:
            label = re.search(r'\{#(fig-[\w-]+)', line)
            desc = re.search(r'fig-alt="([^"]+)"', line)
            if label and desc: alt[label[1]] = desc[1]
            width = re.search(r'\bwidth=["\x27]?([0-9.]+)%', line)
            if label and width: widths[label[1]] = float(width[1]) / 100
    # Executable R figures declare accessibility text in chunk options rather
    # than in an image attribute. Require the same explicit source description.
    for chunk in re.finditer(r'^```\{r[^\n]*\}\s*\n(.*?)^```\s*$',
                             source_text, re.M | re.S):
        label = re.search(r'^#\| label:\s*(fig-[\w-]+)\s*$', chunk[1], re.M)
        desc = re.search(r'^#\| fig-alt:\s*([\"\x27])(.*?)\1\s*$', chunk[1], re.M)
        if label and desc: alt[label[1]] = desc[2]

section = body.find(q('sectPr'))
page_size, margins = section.find(q('pgSz')), section.find(q('pgMar'))
text_width = (int(page_size.get(q('w'))) - int(margins.get(q('left'))) -
              int(margins.get(q('right'))) - int(margins.get(q('gutter'), '0'))) * 635
relationships = {n.get('Id'): n.get('Target')
                 for n in E.fromstring(parts['word/_rels/document.xml.rels'])}
resized = []

def size_figure(cell, label):
    """Apply percent-of-text-width intent without resampling image pixels."""
    if label not in widths: return
    for inline in cell.findall('.//wp:inline', NS):
        extent = inline.find('wp:extent', NS)
        blip = inline.find('.//a:blip', NS)
        if extent is None or blip is None: continue
        old_width, old_height = int(extent.get('cx')), int(extent.get('cy'))
        target = relationships.get(blip.get('{' + R + '}embed'))
        if not target: continue
        part = target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('word', target))
        data = parts.get(part, b'')
        wanted = min(text_width, round(text_width * widths[label]))
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            pixel_width, _ = struct.unpack('>II', data[16:24])
            # Preserve at least 300 pixels per printed inch for raster artwork.
            wanted = min(wanted, int(pixel_width * 914400 / 300))
        else:
            # Do not enlarge uninspected formats beyond their existing extent.
            wanted = min(wanted, old_width)
        height = round(old_height * wanted / old_width)
        extent.set('cx', str(wanted)); extent.set('cy', str(height))
        for picture_extent in inline.findall('.//pic:spPr/a:xfrm/a:ext', NS):
            picture_extent.set('cx', str(wanted)); picture_extent.set('cy', str(height))
        resized.append({'figure': label, 'width_inches': round(wanted / 914400, 3)})

# A float is a one-cell outer table, identified by its figure/table bookmark.
unwrapped = 0
for table in list(body.findall(q('tbl'))):
    rows = table.findall(q('tr'))
    if len(rows) != 1 or len(rows[0].findall(q('tc'))) != 1: continue
    cell = rows[0].find(q('tc'))
    bookmarks = cell.findall(q('bookmarkStart'))
    label = next((b.get(q('name')) for b in bookmarks if b.get(q('name'), '').startswith(('fig-', 'tbl-'))), None)
    if not label: continue
    if label.startswith('fig-'):
        if label not in alt: raise ValueError('Missing source alt text: ' + label)
        for prop in cell.findall('.//wp:docPr', NS) + cell.findall('.//pic:cNvPr', NS):
            prop.set('descr', alt[label])
        size_figure(cell, label)
    # Keep a float and any intervening empty paragraph with its caption.
    # Captions themselves remain free to end the keep-with-next chain.
    for paragraph in cell.iter(q('p')):
        if re.match(r'^(Figure|Table)\s+\d+:', text(paragraph)):
            break
        child(props(paragraph), 'keepNext')
    at = body.index(table)
    for node in list(cell):
        if node.tag == q('tcPr'): continue
        if node.tag == q('p') and node.find('.//'+q('drawing')) is not None:
            pp = props(node)
            child(pp, 'keepNext'); child(pp, 'keepLines')
            child(pp, 'spacing', before=120, after=60, line=240, lineRule='auto')
        body.insert(at, node); at += 1
    body.remove(table); unwrapped += 1

# Preserve the MeLiDos page settings and continuous body line numbering.
for part in list(parts):
    if re.fullmatch(r'word/(footer|header)\d+\.xml', part):
        tree = E.fromstring(parts[part])
        for p in tree.iter(q('p')): child(props(p), 'suppressLineNumbers')
        parts[part] = encode(tree)

title_page = True
captions = 0
for p in body.findall(q('p')):
    value = text(p)
    pp = props(p)
    paragraph_style = pp.find(q('pStyle'))
    if paragraph_style is not None and paragraph_style.get(q('val')) in {'Bibliography', 'Literaturverzeichnis'}:
        child(pp, 'keepLines')
    if paragraph_style is not None and paragraph_style.get(q('val')) == 'SourceCode':
        set_size(p, 20)
        for run in p.iter(q('r')):
            child(props(run), 'rFonts', ascii='Courier New', hAnsi='Courier New', cs='Courier New')
    if value == 'Abstract':
        title_page = False
        child(pp, 'pageBreakBefore')
    if title_page:
        child(pp, 'suppressLineNumbers')
        if value.startswith('1 ') or 'Correspondence:' in value or value.startswith('ORCID:'):
            set_size(p, 20)
            child(pp, 'spacing', before=0, after=100, line=240, lineRule='auto')
    if re.match(r'^(Figure|Table)\s+\d+:', value):
        captions += 1
        # Preserve the caption's semantic role across Word saves and comparisons.
        child(pp, 'pStyle', val='Caption')
        child(pp, 'jc', val='left')
        child(pp, 'spacing', before=0, after=160, line=240, lineRule='auto')
        child(pp, 'keepLines')
        set_size(p, 20)
        for r in p.iter(q('r')): child(props(r), 'i', val=0)

for table in body.findall(q('tbl')):
    tp = props(table)
    child(tp, 'tblW', type='pct', w=5000)
    borders = child(tp, 'tblBorders')
    for edge in ('left', 'right', 'insideV'): child(borders, edge, val='nil')
    for edge in ('top', 'bottom'): child(borders, edge, val='single', sz=6, color='666666')
    for row_number, row in enumerate(table.findall(q('tr'))):
        child(props(row), 'cantSplit')
        if row_number == 0: child(props(row), 'tblHeader')
        for p in row.iter(q('p')):
            child(props(p), 'spacing', before=40, after=40, line=240, lineRule='auto')
            set_size(p, 20)

assert text(root) == original, 'Layout processing changed manuscript text'
assert len(root.findall('.//wp:inline', NS)) == original_images, 'Image lost'
parts['word/document.xml'] = encode(root)
with ZipFile(args.docx, 'w', ZIP_DEFLATED) as z:
    for name, data in parts.items(): z.writestr(name, data)
print(json.dumps({'docx': str(args.docx), 'unwrapped_floats': unwrapped,
                  'captions': captions, 'images': original_images,
                  'editable_tables': len(body.findall(q('tbl'))),
                  'approximate_words_including_references': sum(
                      len(''.join(
                          ' ' if E.QName(n).localname in {'br', 'tab'} else (n.text or '')
                          for n in p.iter() if E.QName(n).localname in {'t', 'br', 'tab'}
                      ).split()) for p in body.iter(q('p'))),
                  'figure_widths': resized}, indent=2))
