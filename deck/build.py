"""Render the deck spec as a PowerPoint.

The HTML and the PDF come from the same spec, so all three are the same deck.

    python build.py
"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from spec import SLIDE_H, SLIDE_W, slides

HERE = Path(__file__).parent
FONT = "DejaVu Sans"


def rgb(hex_colour):
    hex_colour = hex_colour.lstrip("#")
    return RGBColor(int(hex_colour[0:2], 16), int(hex_colour[2:4], 16), int(hex_colour[4:6], 16))


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def fill_bg(slide, colour):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(colour)


def add_text(slide, el):
    box = slide.shapes.add_textbox(Inches(el["x"]), Inches(el["y"]),
                                   Inches(el["w"]), Inches(el["h"]))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    runs = el["runs"]
    if isinstance(runs, str):
        paras = [[(runs, el["colour"], el["bold"])]]
    elif runs and isinstance(runs[0], tuple):
        paras = [runs]
    else:
        paras = runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
                       "right": PP_ALIGN.RIGHT}[el["align"]]
        p.line_spacing = el["spacing"]
        p.space_after = Pt(el["space_after"])
        if isinstance(para, str):
            para = [(para, el["colour"], el["bold"])]
        for chunk in para:
            text_, colour = chunk[0], chunk[1]
            bold = chunk[2] if len(chunk) > 2 else el["bold"]
            r = p.add_run()
            r.text = text_
            r.font.size = Pt(el["size"])
            r.font.name = FONT
            r.font.bold = bold
            r.font.color.rgb = rgb(colour)


def add_rect(slide, el):
    from pptx.enum.shapes import MSO_SHAPE
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(el["x"]), Inches(el["y"]),
                                Inches(el["w"]), Inches(el["h"]))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(el["colour"])
    sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def add_bubble(slide, el):
    from pptx.enum.shapes import MSO_SHAPE
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(el["x"]), Inches(el["y"]),
                                Inches(el["w"]), Inches(el["h"]))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(el["fill"])
    sh.line.fill.background()
    sh.shadow.inherit = False
    try:
        sh.adjustments[0] = 0.18
    except (IndexError, ValueError):
        pass
    tf = sh.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.15)
    tf.margin_right = Inches(0.15)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = el["words"]
    r.font.size = Pt(el["size"])
    r.font.bold = True
    r.font.name = FONT
    r.font.color.rgb = rgb(el["ink"])

    # The tail: a small triangle pointing at whoever is speaking.
    from pptx.enum.shapes import MSO_SHAPE
    tail = {"left": (0.55, "down"), "right": (el["w"] - 0.75, "down"),
            "down": (0.55, "down")}[el["tail"]]
    tx = el["x"] + tail[0]
    ty = el["y"] + el["h"]
    tri = slide.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE,
                                 Inches(tx), Inches(ty), Inches(0.3), Inches(0.26))
    tri.rotation = 180
    tri.fill.solid()
    tri.fill.fore_color.rgb = rgb(el["fill"])
    tri.line.fill.background()
    tri.shadow.inherit = False
    return sh


def add_picture(slide, el):
    from PIL import Image
    path = Path(el["path"])
    im = Image.open(path)
    iw, ih = im.size
    x, y, w, h = el["x"], el["y"], el["w"], el["h"]
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    box_ratio = w / h
    img_ratio = iw / ih
    if img_ratio > box_ratio:
        keep = int(ih * box_ratio)
        left = (iw - keep) // 2
        pic.crop_left = left / iw * 100
        pic.crop_right = (iw - left - keep) / iw * 100
    else:
        keep = int(iw / box_ratio)
        top = (ih - keep) // 2
        pic.crop_top = top / ih * 100
        pic.crop_bottom = (ih - top - keep) / ih * 100
    return pic


def build():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)

    for spec in slides():
        slide = blank(prs)
        fill_bg(slide, spec["bg"])
        for el in spec["elements"]:
            kind = el["kind"]
            if kind == "text":
                add_text(slide, el)
            elif kind == "rect":
                add_rect(slide, el)
            elif kind == "bubble":
                add_bubble(slide, el)
            elif kind == "pic":
                add_picture(slide, el)
            elif kind == "num":
                add_text(slide, {"x": SLIDE_W - 1.1, "y": SLIDE_H - 0.55, "w": 0.8, "h": 0.35,
                                 "runs": str(el["n"]), "size": 12, "colour": "#9a9286",
                                 "bold": False, "align": "right", "spacing": 1.0, "space_after": 0})

    out = HERE / "ChitChat.pptx"
    prs.save(out)
    print("wrote", out)


if __name__ == "__main__":
    build()
