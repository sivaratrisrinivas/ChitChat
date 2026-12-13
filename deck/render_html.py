"""Render the deck spec to HTML, so Chromium can preview it and print it to PDF."""
import html as htmlesc
from pathlib import Path

from spec import CREAM, FONT, SLIDE_H, SLIDE_W, slides

HERE = Path(__file__).parent


def esc(text):
    return htmlesc.escape(text).replace("“", "&ldquo;").replace("”", "&rdquo;")


def runs_html(runs, size, colour, bold):
    """Turn the spec's run format into HTML."""
    if isinstance(runs, str):
        paras = [[(runs, colour, bold)]]
    elif runs and isinstance(runs[0], tuple):
        paras = [runs]
    else:
        paras = runs
    out = []
    for para in paras:
        if isinstance(para, str):
            para = [(para, colour, bold)]
        parts = []
        for chunk in para:
            if isinstance(chunk, str):
                parts.append(f'<span>{esc(chunk)}</span>')
                continue
            text, c = chunk[0], chunk[1]
            b = chunk[2] if len(chunk) > 2 else bold
            style = f"color:{c};" + ("font-weight:700;" if b else "")
            parts.append(f'<span style="{style}">{esc(text)}</span>')
        out.append(f'<p class="para">{"".join(parts)}</p>')
    return "".join(out)


def render():
    parts = [f"""<!doctype html>
<html><head><meta charset="utf-8"><title>ChitChat</title>
<style>
  @page {{ size: {SLIDE_W}in {SLIDE_H}in; margin: 0; }}
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ background:#333; font-family:"{FONT}",sans-serif; }}
  .slide {{
    position:relative; width:{SLIDE_W}in; height:{SLIDE_H}in; overflow:hidden;
    page-break-after:always; break-after:page;
  }}
  .slide:last-child {{ page-break-after:auto; break-after:auto; }}
  .text {{ position:absolute; }}
  .text .para {{ line-height:inherit; margin-bottom:0; }}
  .rect {{ position:absolute; }}
  .bubble {{
    position:absolute; border-radius:0.45in; display:flex; align-items:center;
    justify-content:center; text-align:center; padding:0.12in 0.2in;
  }}
  .bubble.tl::after {{
    content:""; position:absolute; left:0.45in; bottom:-0.3in;
    border:0.16in solid transparent; border-top-color:inherit;
  }}
  .bubble.tr::after {{
    content:""; position:absolute; right:0.45in; bottom:-0.3in;
    border:0.16in solid transparent; border-top-color:inherit;
  }}
  .bubble.td::after {{
    content:""; position:absolute; left:0.55in; bottom:-0.32in;
    border:0.17in solid transparent; border-top-color:inherit;
  }}
  .num {{ position:absolute; right:0.5in; bottom:0.3in; font-size:12px; color:#9a9286; }}
</style></head><body>"""]

    for slide in slides():
        bg = slide["bg"]
        parts.append(f'<div class="slide" style="background:{bg}">')
        for el in slide["elements"]:
            k = el["kind"]
            if k == "text":
                style = (f"left:{el['x']}in; top:{el['y']}in; width:{el['w']}in; "
                         f"height:{el['h']}in; font-size:{el['size']}pt; color:{el['colour']}; "
                         f"text-align:{el['align']}; line-height:{el['spacing']}; "
                         f"font-weight:{700 if el['bold'] else 400};")
                body = runs_html(el["runs"], el["size"], el["colour"], el["bold"])
                parts.append(f'<div class="text" style="{style}">{body}</div>')
            elif k == "rect":
                parts.append(f'<div class="rect" style="left:{el["x"]}in; top:{el["y"]}in; '
                             f'width:{el["w"]}in; height:{el["h"]}in; background:{el["colour"]};"></div>')
            elif k == "bubble":
                tail = {"left": "tl", "right": "tr", "down": "td"}[el["tail"]]
                parts.append(f'<div class="bubble {tail}" style="left:{el["x"]}in; top:{el["y"]}in; '
                             f'width:{el["w"]}in; height:{el["h"]}in; background:{el["fill"]}; '
                             f'color:{el["ink"]}; font-size:{el["size"]}pt; font-weight:700;">'
                             f'{esc(el["words"])}</div>')
            elif k == "pic":
                path = Path(el["path"])
                rel = path.relative_to(HERE).as_posix()
                parts.append(f'<img src="{rel}" style="position:absolute; left:{el["x"]}in; '
                             f'top:{el["y"]}in; width:{el["w"]}in; height:{el["h"]}in; '
                             f'object-fit:cover;">')
            elif k == "num":
                parts.append(f'<div class="num">{el["n"]}</div>')
        parts.append("</div>")

    parts.append("</body></html>")
    out = HERE / "deck.html"
    out.write_text("\n".join(parts), encoding="utf-8")
    print("wrote", out)
    return out


if __name__ == "__main__":
    render()
