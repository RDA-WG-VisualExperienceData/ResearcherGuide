#!/usr/bin/env python3
"""Export this project's editable draw.io diagrams without a GUI.

The uncompressed mxGraph XML is the source of geometry, text and styles.
This deliberately bounded renderer supports only the native primitives used in
the supplied diagrams. It fails for unsupported shapes, HTML labels or linked
edges instead of silently dropping content. A native draw.io desktop export is
also possible; see assets/diagrams/README.md. No scientific values are computed.
"""
from __future__ import annotations

import argparse
import base64
import io
import math
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)


def style_dict(raw):
    parts = raw.split(";")
    return dict(p.split("=", 1) if "=" in p else (p, "1")
                for p in parts if p)


def arrow_points(points, size=11):
    (x0, y0), (x1, y1) = points[-2:]
    theta = math.atan2(y1-y0, x1-x0)
    return [(x1, y1),
            (x1-size*math.cos(theta)+size*.45*math.sin(theta),
             y1-size*math.sin(theta)-size*.45*math.cos(theta)),
            (x1-size*math.cos(theta)-size*.45*math.sin(theta),
             y1-size*math.sin(theta)+size*.45*math.cos(theta))]


def render(source, outdir, width_inches, dpi):
    model = ET.parse(source).find(".//mxGraphModel")
    if model is None:
        raise ValueError("Expected uncompressed mxGraph XML")
    width, height = float(model.get("pageWidth")), float(model.get("pageHeight"))
    scale = width_inches*72/width
    outdir.mkdir(parents=True, exist_ok=True)
    pdf = outdir / (source.stem + ".pdf")
    c = canvas.Canvas(str(pdf), pagesize=(width*scale, height*scale), invariant=1)
    c.setTitle(source.stem.replace("-", " "))
    c.setAuthor("Researcher Guide authors; JZ/Codex")
    c.scale(scale, scale)
    c.setLineCap(1); c.setLineJoin(1)
    svg = ET.Element(f"{{{SVG}}}svg", {"width": f"{width_inches}in",
        "height": f"{height/width*width_inches}in", "viewBox":f"0 0 {width} {height}",
        "role":"img"})
    ET.SubElement(svg, f"{{{SVG}}}title").text = model.get("diagramTitle", source.stem)
    ET.SubElement(svg, f"{{{SVG}}}desc").text = model.get("diagramDescription", "")
    ET.SubElement(svg, f"{{{SVG}}}rect", {"width":str(width), "height":str(height), "fill":"white"})
    c.setFillColor(HexColor("#ffffff")); c.rect(0, 0, width, height, fill=1, stroke=0)
    for cell in model.findall("root/mxCell"):
        if cell.get("id") in ("0", "1"):
            continue
        st = style_dict(cell.get("style", ""))
        if st.get("html", "0") != "0":
            raise ValueError(f"HTML labels are unsupported: {cell.get('id')}")
        g = cell.find("mxGeometry")
        if g is None:
            raise ValueError("Cell has no geometry")
        if cell.get("parent") != "1":
            raise ValueError("Grouped/relative cells need native draw.io export")
        fill, stroke = st.get("fillColor", "none"), st.get("strokeColor", "none")
        sw = float(st.get("strokeWidth", "1"))
        c.setLineWidth(sw)
        if stroke != "none": c.setStrokeColor(HexColor(stroke))
        if fill != "none": c.setFillColor(HexColor(fill))
        if cell.get("edge") == "1":
            if cell.get("source") or cell.get("target"):
                raise ValueError("Connected edges need native draw.io layout")
            sp, tp = g.find("mxPoint[@as='sourcePoint']"), g.find("mxPoint[@as='targetPoint']")
            pts = [(float(sp.get("x")), float(sp.get("y")))]
            pts += [(float(p.get("x")), float(p.get("y"))) for p in g.findall("Array/mxPoint")]
            pts += [(float(tp.get("x")), float(tp.get("y")))]
            ET.SubElement(svg, f"{{{SVG}}}polyline", {"points":" ".join(f"{x},{y}" for x,y in pts),
                "fill":"none", "stroke":stroke, "stroke-width":str(sw), "stroke-linecap":"round", "stroke-linejoin":"round"})
            path=c.beginPath(); path.moveTo(pts[0][0],height-pts[0][1])
            for x,y in pts[1:]: path.lineTo(x,height-y)
            c.drawPath(path)
            if st.get("endArrow", "none") != "none":
                ap = arrow_points(pts, float(st.get("endSize", "11")))
                ET.SubElement(svg, f"{{{SVG}}}polygon", {"points":" ".join(f"{x},{y}" for x,y in ap),"fill":stroke})
                c.setFillColor(HexColor(stroke)); path=c.beginPath(); path.moveTo(ap[0][0],height-ap[0][1])
                for x,y in ap[1:]: path.lineTo(x,height-y)
                path.close(); c.drawPath(path,fill=1,stroke=0)
            continue
        x,y,w,h = [float(g.get(k,"0")) for k in ["x","y","width","height"]]
        shape = st.get("shape", "ellipse" if "ellipse" in st else "rect")
        attrs = {"fill":fill, "stroke":stroke,"stroke-width":str(sw)}
        if shape == "image":
            image=st["image"]
            if not image.startswith("data:image/png,"):
                raise ValueError("Only embedded PNG images are supported")
            payload=image.split(",",1)[1]
            raw=base64.b64decode(payload)
            ET.SubElement(svg,f"{{{SVG}}}image",{"x":str(x),"y":str(y),"width":str(w),"height":str(h),
                "href":"data:image/png;base64,"+payload})
            c.drawImage(ImageReader(io.BytesIO(raw)),x,height-y-h,w,h,mask='auto')
        elif shape == "ellipse":
            ET.SubElement(svg,f"{{{SVG}}}ellipse",{**attrs,"cx":str(x+w/2),"cy":str(y+h/2),"rx":str(w/2),"ry":str(h/2)})
            c.ellipse(x,height-y-h,x+w,height-y,fill=fill!="none",stroke=stroke!="none")
        elif shape == "rect":
            radius = min(w,h)*float(st.get("arcSize","10"))/100 if st.get("rounded") == "1" else 0
            ET.SubElement(svg,f"{{{SVG}}}rect",{**attrs,"x":str(x),"y":str(y),"width":str(w),"height":str(h),"rx":str(radius)})
            c.roundRect(x,height-y-h,w,h,radius,fill=fill!="none",stroke=stroke!="none")
        else:
            raise ValueError(f"Unsupported shape: {shape}")
        value = cell.get("value", "")
        if value:
            lines=value.split("\n")
            fs=float(st.get("fontSize","24")); lh=fs*1.25
            if len(lines)*lh > h+.1:
                raise ValueError(f"Text exceeds its source box height: {source.name}: {value}")
            baseline = y+(h-len(lines)*lh)/2+fs
            align=st.get("align","center"); anchor={"left":"start","center":"middle","right":"end"}[align]
            tx={"left":x,"center":x+w/2,"right":x+w}[align]
            color=st.get("fontColor","#183446"); bold=st.get("fontStyle","0")=="1"
            text=ET.SubElement(svg,f"{{{SVG}}}text",{"x":str(tx),"font-family":"Arial, sans-serif", "font-size":str(fs),
                "font-weight":"bold" if bold else "normal","fill":color,"text-anchor":anchor})
            c.setFont("Arial-Bold" if bold else "Arial",fs); c.setFillColor(HexColor(color))
            for i,line in enumerate(lines):
                yy=baseline+i*lh
                ET.SubElement(text,f"{{{SVG}}}tspan",{"x":str(tx),"y":str(yy)}).text=line
                if pdfmetrics.stringWidth(line,"Arial-Bold" if bold else "Arial",fs)>w+.1:
                    raise ValueError(f"Text exceeds its source box: {source.name}: {line}")
                fn={"left":c.drawString,"center":c.drawCentredString,"right":c.drawRightString}[align]
                fn(tx,height-yy,line)
    c.showPage(); c.save()
    ET.ElementTree(svg).write(outdir/(source.stem+".svg"),encoding="utf-8",xml_declaration=True)
    subprocess.run(["pdftoppm","-png","-singlefile","-r",str(dpi),str(pdf),str(outdir/source.stem)],check=True)
    print(f"{source.name}: SVG, vector PDF and {dpi}-dpi PNG exported")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources",nargs="+",type=Path)
    parser.add_argument("--output-dir",type=Path,default=Path("images/generated"))
    parser.add_argument("--width-inches",type=float,default=7.1)
    parser.add_argument("--dpi",type=int,default=600)
    parser.add_argument("--font-dir",type=Path,default=Path("/System/Library/Fonts/Supplemental"),
                        help="Directory containing Arial.ttf and Arial Bold.ttf")
    args=parser.parse_args()
    fontdir=args.font_dir
    for name,file in [("Arial","Arial.ttf"),("Arial-Bold","Arial Bold.ttf")]:
        p=fontdir/file
        if not p.is_file():
            raise SystemExit("Arial is required. Use --font-dir with an approved Arial copy.")
        pdfmetrics.registerFont(TTFont(name,str(p)))
    if not shutil.which("pdftoppm"):
        raise SystemExit("Poppler pdftoppm is required")
    for source in args.sources:
        render(source,args.output_dir,args.width_inches,args.dpi)
