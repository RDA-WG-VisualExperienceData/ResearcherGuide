#!/usr/bin/env python3
"""Create a conservative, genuine OOXML redline between two clean DOCX files.

Scientific content is never computed. Changed paragraphs are replaced in full;
changed tables are represented by deleted old rows and inserted new rows.
The new document supplies the active styles, layout and package settings.
Old relationships, media, styles, numbering and notes are preserved/remapped.
Acceptance and rejection are verified against text/table/image signatures.

The default ``--alignment formatting`` preserves the original, formatting-
sensitive comparison. ``--alignment content`` is intended for a baseline saved
through Word: it ignores run splitting, empty link wrappers, font/layout changes,
bookmarks and save-time metadata. It retains paragraph roles (including heading
levels), list definitions, emphasis/subscripts/superscripts, table-cell structure,
non-empty hyperlink destinations, fields, note content, image bytes/crops/alt text
and mathematical structure. Simple HYPERLINK fields and ordinary hyperlinks are
compared by the same displayed content and destination. The same canonical
signature validates projections in content mode. Body font/layout-only changes
are not shown, and reject-all restores the baseline's canonical content rather
than its original formatting/XML. Existing section revision handling is retained.

Requires lxml. Example:
  python scripts/track_changes.py baseline.docx clean.docx redline.docx \
    --author JZ/Codex --keep-projections --report report.json
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import difflib
import hashlib
import itertools
import json
import posixpath
import re
from pathlib import Path
import zipfile

from lxml import etree as E

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
V = "urn:schemas-microsoft-com:vml"
NS = {"w": W, "r": R, "m": M}
MAIN = "word/document.xml"
REL = "word/_rels/document.xml.rels"


def normalize_body_bookmarks(body):
    """Make hyperlink bookmarks self-contained at their original start positions.

    Cross-paragraph ranges cannot safely span interleaved old/new blocks. REF
    fields that depend on bookmark range text are rejected by validate_inputs.
    """
    last = None
    pending = []
    for node in list(body):
        if node.tag == q("bookmarkStart"):
            pending.append(node); body.remove(node)
        elif node.tag == q("bookmarkEnd"):
            body.remove(node)
            if last is not None: last.append(node)
            else: pending.append(node)
        elif node.tag in {q("p"), q("tbl")}:
            paragraphs = [node] if node.tag == q("p") else list(node.iter(q("p")))
            if paragraphs:
                first = paragraphs[0]
                index = 1 if first.find(q("pPr")) is not None else 0
                for marker in pending:
                    first.insert(index, marker); index += 1
                pending = []
                last = paragraphs[-1]
    if pending and last is not None:
        last.extend(pending)
    for end in list(body.iter(q("bookmarkEnd"))):
        end.getparent().remove(end)
    for start in list(body.iter(q("bookmarkStart"))):
        parent = start.getparent()
        end = E.Element(q("bookmarkEnd"), {q("id"): start.get(q("id"))})
        parent.insert(parent.index(start) + 1, end)


def q(local):
    return f"{{{W}}}{local}"


def xml(data):
    return E.fromstring(data, E.XMLParser(remove_blank_text=False))


def encode(root):
    return E.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def tree_key(node):
    return (node.tag, tuple(sorted(node.attrib.items())), node.text or "",
            tuple(tree_key(child) for child in node))


def package(path):
    with zipfile.ZipFile(path) as z:
        return {name: z.read(name) for name in z.namelist()}


def save_package(parts, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)


def relpath(part):
    parent, leaf = posixpath.split(part)
    return posixpath.join(parent, "_rels", leaf + ".rels")


def resolve(part, target):
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), target))


def rels(parts, part):
    data = parts.get(relpath(part))
    return {} if data is None else {r.get("Id"): r for r in xml(data)}


def relationship_value(parts, part, rid):
    r = rels(parts, part).get(rid)
    if r is None:
        return ("missing-relationship", rid)
    if r.get("TargetMode") == "External":
        return ("external", r.get("Type"), r.get("Target"))
    target = resolve(part, r.get("Target"))
    data = parts.get(target)
    return (r.get("Type"), hashlib.sha256(data).hexdigest() if data else "missing:" + target)


def related_part(parts, relationship_suffix):
    for r in rels(parts, MAIN).values():
        if r.get("Type", "").endswith("/" + relationship_suffix):
            return resolve(MAIN, r.get("Target"))
    return None


def signature(parts, node, part=MAIN):
    """Content, cell structure, hyperlinks, fields, and image identity in order."""
    local = E.QName(node).localname
    if node.tag.startswith("{" + M + "}"):
        # Native Office Math uses m:r/m:t, not Word's w:r/w:t. Preserve the
        # complete equation tree, including operands, operators and structure.
        return ("office-math", tree_key(node))
    if node.tag in {q("pPr"), q("rPr"), q("tblPr"), q("trPr"), q("tcPr"),
                    q("tblGrid"), q("sectPr")}:
        return None
    if node.tag in {q("t"), q("delText"), q("instrText"), q("delInstrText")}:
        return ("instruction" if "Instr" in local or local == "instrText" else "text", node.text or "")
    if node.tag == q("tab"):
        return ("tab",)
    if node.tag in {q("br"), q("cr")}:
        return ("break", node.get(q("type"), "textWrapping"))
    if node.tag in {q("footnoteReference"), q("endnoteReference")}:
        plural = "footnotes" if local.startswith("foot") else "endnotes"
        note_part = related_part(parts, plural)
        if note_part:
            notes = xml(parts[note_part])
            note = next((n for n in notes if n.get(q("id")) == node.get(q("id"))), None)
            return (local, signature(parts, note, note_part) if note is not None else "missing")
    attributes = []
    for key, value in node.attrib.items():
        if key.startswith("{" + R + "}"):
            attributes.append((E.QName(key).localname, relationship_value(parts, part, value)))
        elif node.tag == q("hyperlink") and key == q("anchor"):
            attributes.append(("anchor", value.removeprefix("baseline_")))
        elif node.tag == q("fldSimple") and key == q("instr"):
            attributes.append(("instruction", value))
    children = [s for child in node if (s := signature(parts, child, part)) is not None]
    if node.tag in {q("body"), q("tbl"), q("tr"), q("tc"), q("p"), q("hyperlink"),
                    q("fldSimple"), q("footnote"), q("endnote")}:
        # Runs are deliberately flattened: tracked wrappers do not change text.
        return (local, tuple(attributes), tuple(children))
    if attributes:
        return (local, tuple(attributes), tuple(children))
    return tuple(children) if children else None


def content_signature(parts):
    return signature(parts, xml(parts[MAIN]).find(q("body")))


def normalized_block(parts, node):
    """A formatting-sensitive alignment key with volatile IDs normalised."""
    cloned = copy.deepcopy(node)
    styles = {}
    if "word/styles.xml" in parts:
        styles = {s.get(q("styleId")): hashlib.sha256(E.tostring(s)).hexdigest()
                  for s in xml(parts["word/styles.xml"]).findall(q("style"))}
    for n in cloned.iter():
        for key in list(n.attrib):
            local = E.QName(key).localname
            if local.startswith("rsid") or local in {"paraId", "textId"}:
                del n.attrib[key]
            elif key.startswith("{" + R + "}"):
                n.set(key, repr(relationship_value(parts, MAIN, n.get(key))))
            elif local == "id" and n.tag in {q("bookmarkStart"), q("bookmarkEnd"), f"{{{WP}}}docPr"}:
                n.set(key, "ID")
        if n.tag in {q("pStyle"), q("rStyle"), q("tblStyle")}:
            n.set(q("val"), styles.get(n.get(q("val")), n.get(q("val"))))
        if n.tag in {q("footnoteReference"), q("endnoteReference")}:
            n.set(q("id"), hashlib.sha256(repr(signature(parts, n)).encode()).hexdigest())
    return hashlib.sha256(repr(tree_key(cloned)).encode()).hexdigest()


class ContentCanonicalizer:
    """Stable content keys for Word/Quarto comparisons, without editing inputs."""

    def __init__(self, parts):
        self.parts = parts
        styles = xml(parts["word/styles.xml"]) if "word/styles.xml" in parts else E.Element(q("styles"))
        self.styles = {n.get(q("styleId")): n for n in styles.findall(q("style"))}
        self.default_style = next((n.get(q("styleId")) for n in self.styles.values()
                                   if n.get(q("type")) == "paragraph" and n.get(q("default")) == "1"), None)
        self.numbering = xml(parts["word/numbering.xml"]) if "word/numbering.xml" in parts else E.Element(q("numbering"))

    @staticmethod
    def on(node):
        return node is not None and node.get(q("val"), "true").lower() not in {"0", "false", "off"}

    def style_chain(self, style_id):
        chain, seen = [], set()
        while style_id in self.styles and style_id not in seen:
            seen.add(style_id); node = self.styles[style_id]; chain.append(node)
            parent = node.find(q("basedOn"))
            style_id = parent.get(q("val")) if parent is not None else None
        return list(reversed(chain))

    def emphasis(self, properties, inherited=(), seen_styles=frozenset()):
        values = dict(inherited)
        if properties is None: return tuple(sorted(values.items()))
        style = properties.find(q("rStyle"))
        if style is not None and style.get(q("val")) not in seen_styles:
            style_id = style.get(q("val"))
            for node in self.style_chain(style_id):
                values = dict(self.emphasis(node.find(q("rPr")), tuple(values.items()), seen_styles | {style_id}))
        for name in ("b", "i", "strike", "dstrike", "smallCaps", "caps"):
            child = properties.find(q(name))
            if child is not None:
                if self.on(child): values[name] = True
                else: values.pop(name, None)
        vert = properties.find(q("vertAlign"))
        if vert is not None:
            value = vert.get(q("val"), "baseline")
            if value == "baseline": values.pop("vertAlign", None)
            else: values["vertAlign"] = value
        return tuple(sorted(values.items()))

    def paragraph_context(self, node):
        direct = node.find(q("pPr")); style = direct.find(q("pStyle")) if direct is not None else None
        style_id = style.get(q("val")) if style is not None else self.default_style
        chain = self.style_chain(style_id)
        props = [s.find(q("pPr")) for s in chain] + [direct]
        role, emphasis, numbering, outline_level = "body", (), None, 9
        for style_node in chain:
            name = style_node.find(q("name"))
            label = (name.get(q("val"), "") if name is not None else "").lower().replace(" ", "")
            if label in {"title", "subtitle", "caption", "bibliography", "sourcecode", "verbatim", "blocktext"}:
                role = label
            emphasis = self.emphasis(style_node.find(q("rPr")), emphasis)
        for prop in props:
            if prop is None: continue
            outline = prop.find(q("outlineLvl"))
            if outline is not None: outline_level = int(outline.get(q("val"), "9"))
            num = prop.find(q("numPr"))
            if num is not None: numbering = self.list_key(num)
        if outline_level < 9: role = ("heading", outline_level + 1)
        return role, numbering, emphasis

    def list_key(self, properties):
        ident = properties.find(q("numId")); level = properties.find(q("ilvl"))
        if ident is None or ident.get(q("val")) == "0": return None
        ilvl = level.get(q("val"), "0") if level is not None else "0"
        num = next((x for x in self.numbering.findall(q("num")) if x.get(q("numId")) == ident.get(q("val"))), None)
        if num is None: return ("unresolved-list", ilvl, ident.get(q("val")))
        abstract_id = num.find(q("abstractNumId"))
        abstract = next((x for x in self.numbering.findall(q("abstractNum"))
                         if abstract_id is not None and x.get(q("abstractNumId")) == abstract_id.get(q("val"))), None)
        lvl = next((x for x in abstract.findall(q("lvl")) if x.get(q("ilvl")) == ilvl), None) if abstract is not None else None
        override = next((x for x in num.findall(q("lvlOverride")) if x.get(q("ilvl")) == ilvl), None)
        if override is not None and override.find(q("lvl")) is not None: lvl = override.find(q("lvl"))
        fields = tuple((name, (lvl.find(q(name)).get(q("val")) if lvl is not None and lvl.find(q(name)) is not None else None))
                       for name in ("numFmt", "lvlText", "start"))
        restart = override.find(q("startOverride")) if override is not None else None
        return ("list", ilvl, fields, restart.get(q("val")) if restart is not None else None)

    @staticmethod
    def merge(tokens):
        result = []
        for token in tokens:
            if token[0] == "text" and token[1] == "": continue
            if result and token[0] == result[-1][0] == "text" and token[2] == result[-1][2]:
                result[-1] = ("text", result[-1][1] + token[1], token[2])
            elif result and token[0] == result[-1][0] == "instruction":
                result[-1] = ("instruction", result[-1][1] + token[1])
            elif result and token[0] == result[-1][0] == "hyperlink" and token[1] == result[-1][1]:
                result[-1] = ("hyperlink", token[1], ContentCanonicalizer.merge(result[-1][2] + token[2]))
            else: result.append(token)
        return tuple(result)

    @staticmethod
    def hyperlink_destination(instruction):
        """Recognise simple hyperlink fields without dropping unknown switches."""
        external = re.fullmatch(r'\s*HYPERLINK\s+(?:"([^"]+)"|(?!\\)(\S+))\s*(?:\\h\s*)?', instruction, re.IGNORECASE)
        if external:
            return ("external", R + "/hyperlink", external.group(1) or external.group(2))
        internal = re.fullmatch(r'\s*HYPERLINK\s+\\l\s+"([^"]+)"\s*', instruction, re.IGNORECASE)
        if internal: return ("anchor", internal.group(1).removeprefix("baseline_"))
        return None

    @staticmethod
    def canonical_fields(tokens):
        """Normalise simple HYPERLINK fields to the equivalent link tokens.

        Word can leave these behind after a link edit. Other empty fields are
        retained because their instructions may generate displayed content.
        Complex or nested fields retain their complete instruction structure.
        """
        result, i = [], 0
        while i < len(tokens):
            if (i + 3 < len(tokens) and tokens[i] == ("field-marker", "begin")
                    and tokens[i + 1][0] == "instruction"
                    and re.match(r"^\s*HYPERLINK\s", tokens[i + 1][1], re.IGNORECASE)
                    and tokens[i + 2] == ("field-marker", "separate")):
                end = i + 3
                while end < len(tokens) and tokens[end][0] != "field-marker": end += 1
                if end < len(tokens) and tokens[end] == ("field-marker", "end"):
                    content = tokens[i + 3:end]
                    dest = ContentCanonicalizer.hyperlink_destination(tokens[i + 1][1])
                    if not content or dest:
                        if content: result.append(("hyperlink", dest, ContentCanonicalizer.merge(content)))
                        i = end + 1
                        continue
            result.append(tokens[i]); i += 1
        return ContentCanonicalizer.merge(result)

    def math_key(self, node):
        if node.tag == q("rPr"):
            emphasis = self.emphasis(node)
            return ("math-emphasis", emphasis) if emphasis else None
        attrs = tuple(sorted((key, value) for key, value in node.attrib.items()
                             if not E.QName(key).localname.startswith("rsid")
                             and E.QName(key).localname not in {"paraId", "textId"}))
        children = tuple(key for child in node if (key := self.math_key(child)) is not None)
        if node.tag in {f"{{{M}}}rPr", f"{{{M}}}ctrlPr"} and not attrs and not children: return None
        text = node.text or ""
        if len(node) and not text.strip(): text = ""
        return (node.tag, attrs, text, children)

    def image_key(self, node, part):
        values = []
        for child in node.iter():
            if child.tag in {f"{{{A}}}blip", f"{{{V}}}imagedata"}:
                values.extend(relationship_value(self.parts, part, value) for key, value in child.attrib.items()
                              if key.startswith("{" + R + "}"))
        if not values:
            # Unknown drawing objects must not disappear from a content key.
            return ("drawing", self.math_key(node))
        crop = tuple(tuple(sorted(c.attrib.items())) for c in node.iter(f"{{{A}}}srcRect"))
        alt = tuple((c.get("descr", ""), c.get("title", "")) for c in node.iter(f"{{{WP}}}docPr"))
        return ("image", tuple(values), crop, alt)

    def nodes(self, nodes, part=MAIN, emphasis=()):
        tokens = []
        for node in nodes:
            tag, local = node.tag, E.QName(node).localname
            if tag in {q("pPr"), q("rPr"), q("tblPr"), q("trPr"), q("tcPr"), q("tblGrid"), q("sectPr"),
                       q("bookmarkStart"), q("bookmarkEnd"), q("commentRangeStart"), q("commentRangeEnd"),
                       q("commentReference"), q("proofErr"), q("lastRenderedPageBreak")}:
                continue
            if tag in {q("t"), q("delText")}:
                tokens.append(("text", node.text or "", emphasis))
            elif tag in {q("instrText"), q("delInstrText")}:
                tokens.append(("instruction", node.text or ""))
            elif tag == q("r"):
                tokens.extend(self.nodes(node, part, self.emphasis(node.find(q("rPr")), emphasis)))
            elif tag == q("hyperlink"):
                content = self.nodes(node, part, emphasis)
                if content:
                    rid = node.get(f"{{{R}}}id"); anchor = node.get(q("anchor"))
                    dest = relationship_value(self.parts, part, rid) if rid else ("anchor", (anchor or "").removeprefix("baseline_"))
                    tokens.append(("hyperlink", dest, content))
            elif tag == q("fldSimple"):
                instruction = node.get(q("instr"), "").strip()
                content = self.nodes(node, part, emphasis)
                dest = self.hyperlink_destination(instruction)
                if content and dest:
                    tokens.append(("hyperlink", dest, content))
                elif content or not re.match(r"^HYPERLINK\s", instruction, re.IGNORECASE):
                    tokens.append(("field", instruction, content))
            elif tag == q("fldChar"):
                tokens.append(("field-marker", node.get(q("fldCharType"))))
            elif tag in {q("tab"), q("br"), q("cr")}:
                if node.get(q("type"), "textWrapping") == "textWrapping": tokens.append((local,))
            elif tag == q("noBreakHyphen"): tokens.append(("text", "\u2011", emphasis))
            elif tag == q("softHyphen"): continue
            elif tag == q("sym"): tokens.append(("symbol", node.get(q("font")), node.get(q("char"))))
            elif tag in {q("drawing"), q("pict")}:
                tokens.append(self.image_key(node, part))
            elif tag in {f"{{{M}}}oMath", f"{{{M}}}oMathPara"}:
                tokens.append(("math", self.math_key(node)))
            elif tag in {q("footnoteReference"), q("endnoteReference")}:
                note_part = related_part(self.parts, "footnotes" if local.startswith("foot") else "endnotes")
                note = next((n for n in xml(self.parts[note_part]) if n.get(q("id")) == node.get(q("id"))), None) if note_part else None
                tokens.append((local, self.nodes(note, note_part) if note is not None else "missing"))
            elif tag == q("p"):
                role, numbering, inherited = self.paragraph_context(node)
                tokens.append(("p", role, numbering, self.nodes(node, part, inherited)))
            elif tag == q("tbl"):
                tokens.append(("table", self.nodes(node, part)))
            elif tag == q("tr"):
                prop = node.find(q("trPr")); header = prop.find(q("tblHeader")) if prop is not None else None
                tokens.append(("row", self.on(header), self.nodes(node, part)))
            elif tag == q("tc"):
                prop = node.find(q("tcPr")); cell = []
                for key in ("gridSpan", "vMerge", "hMerge"):
                    value = prop.find(q(key)) if prop is not None else None
                    cell.append((key, value.get(q("val"), "continue") if value is not None else ("1" if key == "gridSpan" else None)))
                tokens.append(("cell", tuple(cell), self.nodes(node, part)))
            else:
                # Neutral save-time wrappers and revision wrappers flatten.
                # Other relationship-bearing objects retain their payload identity.
                relationships = tuple((E.QName(k).localname, relationship_value(self.parts, part, v))
                                      for k, v in node.attrib.items() if k.startswith("{" + R + "}"))
                content = self.nodes(node, part, emphasis)
                if relationships: tokens.append((local, relationships, content))
                else: tokens.extend(content)
        return self.canonical_fields(self.merge(tokens))

    def signature(self, node=None):
        if node is None: node = xml(self.parts[MAIN]).find(q("body"))
        return self.nodes([node])


def canonical_content_signature(parts):
    return ContentCanonicalizer(parts).signature()


class Redline:
    def __init__(self, baseline, clean, author, date, alignment="formatting"):
        self.old, self.new = package(baseline), package(clean)
        self.out = dict(self.new)
        self.author, self.date, self.rev_id = author, date, 0
        if alignment not in {"formatting", "content"}: raise ValueError("Unknown alignment mode: " + alignment)
        self.alignment = alignment
        self.style_map, self.num_map, self.note_maps = {}, {}, {}
        self.rel_map = {}
        self.stats = {"unchanged_blocks": 0, "deleted_blocks": 0, "inserted_blocks": 0}
        self.validate_inputs()

    def revision(self, kind):
        self.rev_id += 1
        return E.Element(q(kind), {q("id"): str(self.rev_id), q("author"): self.author, q("date"): self.date})

    def validate_inputs(self):
        for label, parts in [("baseline", self.old), ("clean", self.new)]:
            body = xml(parts[MAIN]).find(q("body"))
            if body.xpath(".//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo", namespaces=NS):
                raise ValueError(f"{label} already contains tracked revisions; resolve them first")
            instructions = [n.text or "" for n in body.iter(q("instrText"))]
            instructions += [n.get(q("instr"), "") for n in body.iter(q("fldSimple"))]
            if any(s.strip().split(" ", 1)[0].upper() in {"REF", "PAGEREF", "NOTEREF"} for s in instructions):
                raise ValueError(f"{label} contains bookmark-dependent REF/PAGEREF/NOTEREF fields; use static cross-references before comparison")
            unsupported = [E.QName(n).localname for n in body if n.tag not in {q("p"), q("tbl"), q("sectPr"), q("bookmarkStart"), q("bookmarkEnd")}]
            if unsupported:
                raise ValueError(f"Unsupported top-level content in {label}: {unsupported}")

    def copy_baseline_package(self):
        types = xml(self.out["[Content_Types].xml"])
        existing_defaults = {n.get("Extension") for n in types if E.QName(n).localname == "Default"}
        for n in xml(self.old["[Content_Types].xml"]):
            if E.QName(n).localname == "Override":
                n.set("PartName", "/baseline/" + n.get("PartName").lstrip("/"))
                types.append(n)
            elif n.get("Extension") not in existing_defaults:
                types.append(n)
        self.out["[Content_Types].xml"] = encode(types)
        for name, data in self.old.items():
            if name in {"[Content_Types].xml", "_rels/.rels"}:
                continue
            if name.endswith(".rels"):
                root = xml(data)
                for r in root:
                    if r.get("TargetMode") != "External" and r.get("Target", "").startswith("/"):
                        r.set("Target", "/baseline/" + r.get("Target").lstrip("/"))
                data = encode(root)
            self.out["baseline/" + name] = data
        self.rel_map = self.import_relationships(MAIN)

    def import_relationships(self, part):
        target_path = relpath(part)
        root = xml(self.out[target_path]) if target_path in self.out else E.Element(f"{{{P}}}Relationships", nsmap={None:P})
        used = {n.get("Id") for n in root}
        mapping = {}
        for old_id, r in rels(self.old, part).items():
            singleton = {"styles", "numbering", "settings", "theme", "fontTable", "webSettings", "footnotes", "endnotes", "comments"}
            if part == MAIN and r.get("Type", "").rsplit("/", 1)[-1] in singleton:
                existing = next((n for n in root if n.get("Type") == r.get("Type")), None)
                if existing is not None:
                    mapping[old_id] = existing.get("Id")
                    continue
            rid = "baseline_" + old_id
            while rid in used:
                rid += "_"
            used.add(rid)
            mapping[old_id] = rid
            n = copy.deepcopy(r)
            n.set("Id", rid)
            if r.get("TargetMode") != "External":
                n.set("Target", "/baseline/" + resolve(part, r.get("Target")))
            root.append(n)
        self.out[target_path] = encode(root)
        return mapping

    def import_styles_and_numbering(self):
        if "word/styles.xml" in self.old:
            old = xml(self.old["word/styles.xml"])
            new = xml(self.out["word/styles.xml"])
            self.style_map = {n.get(q("styleId")): "baseline_" + n.get(q("styleId")) for n in old.findall(q("style"))}
            for n in old.findall(q("style")):
                n.set(q("styleId"), self.style_map[n.get(q("styleId"))])
                n.attrib.pop(q("default"), None)
                for child in n.iter():
                    if child.tag in {q("basedOn"), q("next"), q("link"), q("pStyle"), q("rStyle")}:
                        value = child.get(q("val"))
                        if value in self.style_map:
                            child.set(q("val"), self.style_map[value])
                new.append(n)
            self.out["word/styles.xml"] = encode(new)
        if "word/numbering.xml" in self.old:
            old = xml(self.old["word/numbering.xml"])
            new = xml(self.out.get("word/numbering.xml", encode(E.Element(q("numbering"), nsmap={"w":W}))))
            abstract_max = max([int(n.get(q("abstractNumId"))) for n in new.findall(q("abstractNum"))] + [-1])
            num_max = max([int(n.get(q("numId"))) for n in new.findall(q("num"))] + [0])
            abstract_map = {n.get(q("abstractNumId")): str(abstract_max+i+1) for i,n in enumerate(old.findall(q("abstractNum")))}
            self.num_map = {n.get(q("numId")): str(num_max+i+1) for i,n in enumerate(old.findall(q("num")))}
            numbering_rels = self.import_relationships("word/numbering.xml")
            for n in old:
                if n.tag == q("abstractNum"):
                    n.set(q("abstractNumId"), abstract_map[n.get(q("abstractNumId"))])
                elif n.tag == q("num"):
                    n.set(q("numId"), self.num_map[n.get(q("numId"))])
                for child in n.iter():
                    if child.tag == q("abstractNumId"):
                        child.set(q("val"), abstract_map[child.get(q("val"))])
                self.remap(n, numbering_rels)
                new.append(n)
            self.out["word/numbering.xml"] = encode(new)
            order = {q("numPicBullet"): 0, q("abstractNum"): 1, q("num"): 2, q("numIdMac"): 3}
            new[:] = sorted(list(new), key=lambda n: order.get(n.tag, 4))
            self.out["word/numbering.xml"] = encode(new)
            styles = xml(self.out["word/styles.xml"])
            for style in styles.findall(q("style")):
                if style.get(q("styleId"), "").startswith("baseline_"):
                    for num in style.iter(q("numId")):
                        if num.get(q("val")) in self.num_map:
                            num.set(q("val"), self.num_map[num.get(q("val"))])
            self.out["word/styles.xml"] = encode(styles)
            if not related_part(self.new, "numbering"):
                root = xml(self.out[REL])
                for relation in root:
                    if relation.get("Type", "").endswith("/numbering"):
                        relation.set("Target", "/word/numbering.xml")
                self.out[REL] = encode(root)
                types = xml(self.out["[Content_Types].xml"])
                E.SubElement(types, f"{{{CT}}}Override", PartName="/word/numbering.xml",
                    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml")
                self.out["[Content_Types].xml"] = encode(types)

    def import_notes(self):
        for plural, singular in [("footnotes","footnote"),("endnotes","endnote"),("comments","comment")]:
            part = related_part(self.old, plural)
            if not part:
                continue
            old = xml(self.old[part])
            target = related_part(self.new, plural) or "word/" + plural + ".xml"
            new = xml(self.out[target]) if target in self.out else E.Element(q(plural), nsmap={"w":W})
            ids = [int(n.get(q("id"))) for n in new if n.get(q("id")) is not None]
            highest = max(ids + [0])
            mapping = {}
            for n in old:
                oldid = n.get(q("id"))
                if oldid is not None and (int(oldid) > 0 or (plural == "comments" and int(oldid) == 0)):
                    highest += 1
                    mapping[oldid] = str(highest)
                    n.set(q("id"), str(highest))
                    self.remap(n, self.import_relationships(part))
                    new.append(n)
            self.note_maps[singular] = mapping
            self.out[target] = encode(new)
            # If the clean document had no note part, make the imported relationship active.
            if not related_part(self.new, plural):
                root = xml(self.out[REL])
                for r in root:
                    if r.get("Type", "").endswith("/" + plural):
                        r.set("Target", "/" + target)
                        break
                self.out[REL] = encode(root)
                types = xml(self.out["[Content_Types].xml"])
                old_type = next((n for n in xml(self.old["[Content_Types].xml"]) if n.get("PartName") == "/" + part),None)
                if old_type is not None:
                    old_type.set("PartName", "/" + target)
                    types.append(old_type)
                    self.out["[Content_Types].xml"] = encode(types)

    def remap(self, node, relationships=None):
        relationships = self.rel_map if relationships is None else relationships
        for n in node.iter():
            for key,value in list(n.attrib.items()):
                if key.startswith("{" + R + "}") and value in relationships:
                    n.set(key, relationships[value])
            if n.tag in {q("pStyle"), q("rStyle"), q("tblStyle")}:
                value = n.get(q("val"))
                if value in self.style_map:
                    n.set(q("val"), self.style_map[value])
            if n.tag == q("numId") and n.get(q("val")) in self.num_map:
                n.set(q("val"), self.num_map[n.get(q("val"))])
            if n.tag == q("bookmarkStart"):
                n.set(q("name"), "baseline_" + n.get(q("name"), ""))
            if n.tag in {q("bookmarkStart"), q("bookmarkEnd")}:
                n.set(q("id"), str(int(n.get(q("id"))) + 100000000))
            if n.tag == q("hyperlink") and n.get(q("anchor")):
                n.set(q("anchor"), "baseline_" + n.get(q("anchor")))
            for singular,mapping in self.note_maps.items():
                if n.tag in {q(singular+"Reference"),q(singular+"RangeStart"),q(singular+"RangeEnd")}:
                    if n.get(q("id")) in mapping:
                        n.set(q("id"), mapping[n.get(q("id"))])

    def mark_paragraph(self, p, kind):
        ppr = p.find(q("pPr"))
        if ppr is None:
            ppr = E.Element(q("pPr")); p.insert(0,ppr)
        rpr = ppr.find(q("rPr"))
        if rpr is None:
            rpr = E.Element(q("rPr"))
            section = ppr.find(q("sectPr"))
            if section is not None: ppr.insert(ppr.index(section), rpr)
            else: ppr.append(rpr)
        rpr.append(self.revision(kind))
        for run in list(p.iter(q("r"))):
            parent = run.getparent()
            wrapper = self.revision(kind)
            parent.replace(run,wrapper); wrapper.append(run)
            if kind == "del":
                for text in run.iter():
                    if text.tag == q("t"): text.tag = q("delText")
                    elif text.tag == q("instrText"): text.tag = q("delInstrText")
        # OMML objects are siblings of Word runs. A deleted paragraph mark
        # alone does not delete them in Word/Pandoc. Track each outer equation
        # explicitly; leave m:r/m:t intact inside the revision wrapper.
        maths = p.xpath(".//m:oMath[not(ancestor::m:oMathPara)] | "
                        ".//m:oMathPara[not(ancestor::m:oMathPara)]", namespaces=NS)
        for math in maths:
            if any(a.tag in {q("ins"), q("del")} for a in math.iterancestors()):
                continue
            parent = math.getparent()
            wrapper = self.revision(kind)
            parent.replace(math, wrapper)
            wrapper.append(math)

    def mark_block(self, block, kind):
        if block.tag == q("p"):
            self.mark_paragraph(block,kind)
        else:
            for row in block.iter(q("tr")):
                pr = row.find(q("trPr"))
                if pr is None: pr = E.Element(q("trPr")); row.insert(0,pr)
                pr.append(self.revision(kind))
            for p in block.iter(q("p")):
                self.mark_paragraph(p,kind)
        return block

    def build(self):
        self.copy_baseline_package()
        self.import_styles_and_numbering()
        self.import_notes()
        oldroot,newroot = xml(self.old[MAIN]),xml(self.new[MAIN])
        oldbody,newbody = oldroot.find(q("body")),newroot.find(q("body"))
        normalize_body_bookmarks(oldbody)
        normalize_body_bookmarks(newbody)
        oldblocks=[n for n in oldbody if n.tag != q("sectPr")]
        newblocks=[n for n in newbody if n.tag != q("sectPr")]
        if self.alignment == "content":
            old_canonical, new_canonical = ContentCanonicalizer(self.old), ContentCanonicalizer(self.new)
            old_keys = [old_canonical.signature(n) for n in oldblocks]
            new_keys = [new_canonical.signature(n) for n in newblocks]
        else:
            old_keys = [normalized_block(self.old,n) for n in oldblocks]
            new_keys = [normalized_block(self.new,n) for n in newblocks]
        matcher=difflib.SequenceMatcher(None, old_keys, new_keys,autojunk=False)
        result=[]
        for tag,a,b,c,d in matcher.get_opcodes():
            if tag=="equal":
                for n in newblocks[c:d]:
                    n = copy.deepcopy(n)
                    for start in list(n.iter(q("bookmarkStart"))):
                        parent = start.getparent()
                        alias = copy.deepcopy(start)
                        alias.set(q("name"), "baseline_" + start.get(q("name"), ""))
                        alias.set(q("id"), str(int(start.get(q("id"))) + 900000000))
                        end = E.Element(q("bookmarkEnd"), {q("id"): alias.get(q("id"))})
                        at = parent.index(start)
                        parent.insert(at, alias); parent.insert(at + 1, end)
                    result.append(n)
                self.stats["unchanged_blocks"] += d-c
            else:
                for oldnode,newnode in itertools.zip_longest(oldblocks[a:b],newblocks[c:d]):
                    if oldnode is not None:
                        n=copy.deepcopy(oldnode); self.remap(n)
                        result.append(self.mark_block(n,"del"))
                        self.stats["deleted_blocks"] += 1
                    if newnode is not None:
                        result.append(self.mark_block(copy.deepcopy(newnode),"ins"))
                        self.stats["inserted_blocks"] += 1
        section=copy.deepcopy(newbody.find(q("sectPr")))
        if section is not None and oldbody.find(q("sectPr")) is not None and normalized_block(self.new,section) != normalized_block(self.old,oldbody.find(q("sectPr"))):
            change=self.revision("sectPrChange")
            oldsection=copy.deepcopy(oldbody.find(q("sectPr"))); self.remap(oldsection)
            change.append(oldsection); section.append(change)
        newbody[:]=result + ([section] if section is not None else [])
        # IDs for bookmarks and drawing properties must be unique in one document.
        bookmark_map={}; next_bookmark=1
        for n in newbody.iter():
            if n.tag==q("bookmarkStart"):
                original=n.get(q("id")); bookmark_map[original]=str(next_bookmark)
                n.set(q("id"),str(next_bookmark)); next_bookmark+=1
            elif n.tag==q("bookmarkEnd") and n.get(q("id")) in bookmark_map:
                n.set(q("id"),bookmark_map[n.get(q("id"))])
        for i,n in enumerate(newbody.iter(f"{{{WP}}}docPr"),1): n.set("id",str(i))
        self.out[MAIN]=encode(newroot)
        if "word/settings.xml" in self.out:
            settings=xml(self.out["word/settings.xml"])
            track=settings.find(q("trackRevisions"))
            if track is None: track=E.SubElement(settings,q("trackRevisions"))
            track.set(q("val"),"true")
            self.out["word/settings.xml"]=encode(settings)
        return self.out


def project(parts, accept):
    out=dict(parts); root=xml(out[MAIN]); body=root.find(q("body"))
    remove_kind="del" if accept else "ins"
    # Whole paragraph and row marks carry the block's existence revision.
    for table in list(body.iter(q("tbl"))):
        for row in list(table.findall(q("tr"))):
            if row.find("w:trPr/w:"+remove_kind,NS) is not None:
                table.remove(row)
        if not table.findall(q("tr")) and table.getparent() is not None:
            table.getparent().remove(table)
    for p in list(body.iter(q("p"))):
        if p.find("w:pPr/w:rPr/w:"+remove_kind,NS) is not None and p.getparent() is not None:
            p.getparent().remove(p)
    for n in list(body.iter()):
        if n.tag==q("sectPrChange"):
            parent=n.getparent()
            if not accept:
                old=copy.deepcopy(n.find(q("sectPr")))
                parent.getparent().replace(parent,old)
            else: parent.remove(n)
    for n in reversed(list(body.iter())):
        parent=n.getparent()
        if parent is None: continue
        if n.tag in {q("ins"),q("del")}:
            if parent.tag in {q("rPr"),q("trPr")}:
                parent.remove(n)
            elif n.tag==q(remove_kind):
                parent.remove(n)
            else:
                index=parent.index(n)
                for child in list(n): parent.insert(index,child); index+=1
                parent.remove(n)
        elif n.tag==q("delText"): n.tag=q("t")
        elif n.tag==q("delInstrText"): n.tag=q("instrText")
    out[MAIN]=encode(root)
    return out


def missing_relationships(parts):
    missing=[]
    for name,data in parts.items():
        if not name.endswith(".rels"): continue
        # The source of foo/_rels/bar.xml.rels is foo/bar.xml.
        folder,leaf=posixpath.split(name)
        source=posixpath.join(posixpath.dirname(folder),leaf.removesuffix(".rels"))
        for r in xml(data):
            if r.get("TargetMode")!="External":
                target=resolve(source,r.get("Target"))
                if target not in parts: missing.append((name,r.get("Id"),target))
    return missing


def structure_checks(parts):
    root = xml(parts[MAIN])
    known = rels(parts, MAIN)
    refs = [value for n in root.iter() for key,value in n.attrib.items()
            if key.startswith("{" + R + "}")]
    starts = [n.get(q("id")) for n in root.iter(q("bookmarkStart"))]
    ends = [n.get(q("id")) for n in root.iter(q("bookmarkEnd"))]
    names = [n.get(q("name")) for n in root.iter(q("bookmarkStart"))]
    drawings = [n.get("id") for n in root.iter(f"{{{WP}}}docPr")]
    return {
        "all_document_relationship_references_resolve": all(r in known for r in refs),
        "bookmark_ids_are_unique_and_paired": len(starts) == len(set(starts)) and sorted(starts) == sorted(ends),
        "bookmark_names_are_unique": len(names) == len(set(names)),
        "drawing_ids_are_unique": len(drawings) == len(set(drawings))
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path); parser.add_argument("clean",type=Path)
    parser.add_argument("output",type=Path); parser.add_argument("--author",default="JZ/Codex")
    parser.add_argument("--date",default=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"))
    parser.add_argument("--keep-projections",action="store_true")
    parser.add_argument("--report",type=Path)
    parser.add_argument("--alignment", choices=("formatting", "content"), default="formatting",
                        help="formatting (default) tracks formatting changes; content ignores Word save-time/font/layout noise while retaining content and structural roles")
    args=parser.parse_args()
    job=Redline(args.baseline,args.clean,args.author,args.date,args.alignment)
    parts=job.build(); accepted=project(parts,True); rejected=project(parts,False)
    verification_signature = canonical_content_signature if args.alignment == "content" else content_signature
    checks={"accept_all_matches_clean_content":verification_signature(accepted)==verification_signature(job.new),
            "reject_all_matches_baseline_content":verification_signature(rejected)==verification_signature(job.old),
            "all_internal_relationship_targets_exist":not missing_relationships(parts)}
    checks.update(structure_checks(parts))
    report={"baseline":str(args.baseline),"clean":str(args.clean),"redline":str(args.output),
            "baseline_sha256":hashlib.sha256(args.baseline.read_bytes()).hexdigest(),
            "clean_sha256":hashlib.sha256(args.clean.read_bytes()).hexdigest(),
            "author":args.author,"revision_date":args.date,"alignment":args.alignment,"checks":checks,
            "counts":dict(job.stats,revision_markers=job.rev_id),
            "comparison_scope":"Ordered body text, native Office Math trees, fields, hyperlinks, paragraph/table-cell structure, referenced note content and image binary hashes.",
            "limitations":["Changed paragraphs and tables are replaced as whole blocks; this is not a word-level redline.",
              "The clean document supplies global theme and document defaults. Rejecting revisions restores baseline content but does not guarantee every baseline visual formatting detail.",
              "Acceptance/rejection is checked by a separate XML projection, not by an interactive Microsoft Word session.",
              "Header/footer and section revisions preserve source parts, but visual pagination and fields must be checked in Word."]}
    report["limitations"].append("Bookmarks are retained as self-contained hyperlink anchors at their original starts; bookmark-dependent REF/PAGEREF/NOTEREF fields are explicitly unsupported.")
    if args.alignment == "content":
        report["comparison_scope"] = "Canonical ordered content: text/emphasis, paragraph roles and heading levels, list definitions, table cells, non-empty hyperlink destinations, fields, note content, image bytes/crops/alt text, and mathematical structure."
        report["limitations"].append("Content alignment ignores formatting-only and Word save-time changes, including run splitting, fonts/layout, empty hyperlinks and math font properties. Reject-all is compared to canonical baseline content, not identical baseline XML or formatting.")
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,indent=2)+"\n")
    if not all(checks.values()):
        if args.keep_projections:
            save_package(accepted,args.output.with_suffix(".accepted.docx"))
            save_package(rejected,args.output.with_suffix(".rejected.docx"))
        raise RuntimeError("Redline validation failed: "+json.dumps(checks))
    save_package(parts,args.output)
    if args.keep_projections:
        save_package(accepted,args.output.with_suffix(".accepted.docx"))
        save_package(rejected,args.output.with_suffix(".rejected.docx"))
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
