"""Overlay layers as full-canvas transparent PNGs (Pillow).

Every layer is drawn on a W x H RGBA canvas so the renderer can place all of
them at 0,0. Each draw function returns (image, info); info["box"] is the
drawn area (x0, y0, x1, y1) for safe-zone checks.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .style import find_font


def _rgb(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha


def _font(style: dict, role: str, size: int) -> ImageFont.FreeTypeFont:
    path = find_font(style, role)
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word).casefold()


def wrap(text: str, font, max_w: float) -> list[str]:
    lines: list[str] = []
    for para in str(text).split("\n"):
        cur = ""
        for w in para.split():
            trial = f"{cur} {w}".strip()
            if cur and font.getlength(trial) > max_w:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        lines.append(cur)
    return [ln for ln in lines if ln] or [""]


def fit_text(text: str, style: dict, role: str, size: int, max_w: float, max_lines: int):
    """Largest size (down to 65 %) at which text wraps into max_lines."""
    s = size
    while True:
        font = _font(style, role, s)
        lines = wrap(text, font, max_w)
        if len(lines) <= max_lines or s <= size * 0.65:
            return font, lines, s
        s = int(s * 0.94)


def _canvas(style: dict) -> Image.Image:
    c = style["canvas"]
    return Image.new("RGBA", (c["width"], c["height"]), (0, 0, 0, 0))


def caption(layer: dict, style: dict) -> tuple[Image.Image, dict]:
    cs = style["caption"]
    img = _canvas(style)
    W, H = img.size
    max_w = W - 2 * max(cs["margin_x"], style["safe"]["right_px"])  # centred: clear the buttons
    font, lines, size = fit_text(layer["text"], style, "caption", int(layer.get("size", cs["size"])),
                                 max_w, cs["max_lines"])
    hl = {_norm(w) for w in ([layer["highlight"]] if isinstance(layer.get("highlight"), str)
                             else layer.get("highlight") or [])}
    line_h = int(size * cs["line_spacing"])
    block_h = line_h * len(lines)
    y0 = int(H * float(layer.get("y", cs["y"])) - block_h / 2)

    text_l = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dt, ds = ImageDraw.Draw(text_l), ImageDraw.Draw(shadow)
    space = font.getlength(" ")
    x_min, x_max = W, 0
    for i, line in enumerate(lines):
        lw = font.getlength(line)
        x = (W - lw) / 2
        x_min, x_max = min(x_min, x), max(x_max, x + lw)
        y = y0 + i * line_h
        for w in line.split(" "):
            color = cs["highlight"] if _norm(w) in hl else cs["color"]
            dt.text((x, y), w, font=font, fill=_rgb(color))
            ds.text((x, y + 4), w, font=font, fill=_rgb(cs["shadow"], cs["shadow_alpha"]))
            x += font.getlength(w) + space
    shadow = shadow.filter(ImageFilter.GaussianBlur(cs["shadow_blur"]))
    img = Image.alpha_composite(Image.alpha_composite(img, shadow), text_l)
    return img, {"box": (int(x_min), y0, int(x_max), y0 + block_h), "lines": len(lines),
                 "size": size}


def pill(layer: dict, style: dict) -> tuple[Image.Image, dict]:
    ps, cs = style["pill"], style["caption"]
    img = _canvas(style)
    W, H = img.size
    max_w = W - 2 * max(cs["margin_x"], style["safe"]["right_px"]) - 2 * ps["pad_x"]
    font, lines, size = fit_text(layer["text"], style, "caption", int(layer.get("size", ps["size"])),
                                 max_w, cs["max_lines"])
    line_h = int(size * cs["line_spacing"])
    text_w = max(font.getlength(ln) for ln in lines)
    bw, bh = text_w + 2 * ps["pad_x"], line_h * len(lines) + 2 * ps["pad_y"]
    x0 = (W - bw) / 2
    y0 = H * float(layer.get("y", ps["y"])) - bh / 2
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=ps["radius"],
                        fill=_rgb(ps["bg"], ps["bg_alpha"]))
    for i, ln in enumerate(lines):
        d.text(((W - font.getlength(ln)) / 2, y0 + ps["pad_y"] + i * line_h), ln, font=font,
               fill=_rgb(ps["color"]))
    return img, {"box": (int(x0), int(y0), int(x0 + bw), int(y0 + bh)), "lines": len(lines),
                 "size": size}


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return m


def meme(layer: dict, style: dict, image_path: Path) -> tuple[Image.Image, dict]:
    ms = style["meme"]
    img = _canvas(style)
    W, H = img.size
    b = int(layer.get("border", ms["border"]))
    pic = Image.open(image_path).convert("RGBA")
    inner_w = int(W * float(layer.get("width", ms["width"]))) - 2 * b
    inner_h = int(pic.height * inner_w / pic.width)
    max_h = int(H * float(layer.get("max_h", 0.45)))
    if inner_h > max_h:
        inner_w, inner_h = int(inner_w * max_h / inner_h), max_h
    pic = pic.resize((inner_w, inner_h), Image.LANCZOS)
    cw, ch = inner_w + 2 * b, inner_h + 2 * b
    x0, y0 = (W - cw) // 2, int(H * float(layer.get("y", ms["y"])))

    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 10, x0 + cw, y0 + ch + 10),
                                             radius=ms["radius"], fill=(0, 0, 0, 140))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(ms["shadow_blur"])))
    card = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
    card.paste(pic, (b, b), _rounded_mask(pic.size, max(ms["radius"] - b, 4)))
    img.paste(card, (x0, y0), _rounded_mask(card.size, ms["radius"]))

    if layer.get("label"):
        font, lines, size = fit_text(layer["label"], style, "caption", ms["label_size"], inner_w - 20, 2)
        d = ImageDraw.Draw(img)
        line_h = int(size * 1.1)
        ty = y0 + b + inner_h - 16 - line_h * len(lines)
        for i, ln in enumerate(lines):
            d.text(((W - font.getlength(ln)) / 2, ty + i * line_h), ln, font=font, fill=(255, 255, 255, 255),
                   stroke_width=max(3, size // 14), stroke_fill=(0, 0, 0, 255))
    return img, {"box": (x0, y0, x0 + cw, y0 + ch)}


KEYWORDS = set("""abstract and as async await base bool break case catch class const continue def
default del do double elif else enum except false False final finally float for foreach from func
function if import in int interface internal is lambda let new None not null object or out override
pass private protected public raise readonly ref return static string struct switch this throw
true True try using var virtual void while with yield""".split())
TOKEN = re.compile(r"(//.*|#.*)|(\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*')|(\b\d+(?:\.\d+)?f?\b)|([A-Za-z_]\w*)|(\s+)|(.)")


def _tokens(line: str, cs: dict) -> list[tuple[str, str]]:
    out = []
    for m in TOKEN.finditer(line):
        com, s, num, word, ws, other = m.groups()
        if com:
            out.append((com, cs["comment"]))
        elif s:
            out.append((s, cs["string"]))
        elif num:
            out.append((num, cs["number"]))
        elif word:
            out.append((word, cs["keyword"] if word in KEYWORDS else
                        cs["type"] if word[0].isupper() else cs["fg"]))
        else:
            out.append((ws or other, cs["fg"]))
    return out


def code(layer: dict, style: dict) -> tuple[Image.Image, dict]:
    cs = style["code"]
    img = _canvas(style)
    W, H = img.size
    card_w = int(W * float(layer.get("width", cs["width"])))
    lines = str(layer["code"]).expandtabs(4).rstrip("\n").split("\n")
    size = int(layer.get("size", cs["size"]))
    font = _font(style, "code", size)
    longest = max(lines, key=len)
    while font.getlength(longest) > card_w - 2 * cs["pad"] and size > 18:
        size -= 2
        font = _font(style, "code", size)
    line_h = int(size * 1.45)
    bar = 64
    card_h = bar + cs["pad"] + line_h * len(lines) + cs["pad"] // 2
    x0, y0 = (W - card_w) // 2, int(H * float(layer.get("y", cs["y"])))

    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 12, x0 + card_w, y0 + card_h + 12),
                                             radius=cs["radius"], fill=(0, 0, 0, 150))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(22)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((x0, y0, x0 + card_w, y0 + card_h), radius=cs["radius"], fill=_rgb(cs["bg"]))
    for k, col in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        cx = x0 + 36 + k * 34
        d.ellipse((cx - 10, y0 + bar // 2 - 10, cx + 10, y0 + bar // 2 + 10), fill=_rgb(col))
    if layer.get("title"):
        tf = _font(style, "code", 26)
        d.text((x0 + (card_w - tf.getlength(layer["title"])) / 2, y0 + bar // 2 - 15), layer["title"],
               font=tf, fill=_rgb(cs["title"]))
    y = y0 + bar + cs["pad"] // 2
    for ln in lines:
        x = x0 + cs["pad"]
        for text, color in _tokens(ln, cs):
            d.text((x, y), text, font=font, fill=_rgb(color))
            x += font.getlength(text)
        y += line_h
    return img, {"box": (x0, y0, x0 + card_w, y0 + card_h), "size": size}


def picture(layer: dict, style: dict, image_path: Path) -> tuple[Image.Image, dict]:
    img = _canvas(style)
    W, H = img.size
    pic = Image.open(image_path).convert("RGBA")
    if pic.size == (W, H):
        return pic, {"box": pic.getbbox() or (0, 0, 0, 0)}
    w = int(W * float(layer.get("width", min(1.0, pic.width / W))))
    h = int(pic.height * w / pic.width)
    pic = pic.resize((w, h), Image.LANCZOS)
    x0 = int(W * float(layer.get("x", 0.5)) - w / 2)
    y0 = int(H * float(layer.get("y", 0.5)) - h / 2)
    img.alpha_composite(pic, (max(x0, 0), max(y0, 0)))
    return img, {"box": (x0, y0, x0 + w, y0 + h)}


def render_layer(layer: dict, style: dict, image_path: Path | None = None) -> tuple[Image.Image, dict]:
    t = layer["type"]
    if t == "caption":
        return caption(layer, style)
    if t == "pill":
        return pill(layer, style)
    if t == "meme":
        return meme(layer, style, image_path)
    if t == "card":     # a screenshot (code, UI, comment) floating over the footage
        return meme({"border": 0, "width": 0.9, "max_h": 0.6, **layer}, style, image_path)
    if t == "code":
        return code(layer, style)
    if t == "image":
        return picture(layer, style, image_path)
    raise ValueError(f"unknown layer type {t}")


def safe_zone_issues(info: dict, style: dict, kind: str) -> list[str]:
    """Text in the bottom band or under the right-side buttons gets covered by the app UI."""
    W, H = style["canvas"]["width"], style["canvas"]["height"]
    s = style["safe"]
    x0, y0, x1, y1 = info["box"]
    out = []
    if kind in ("caption", "pill", "code", "meme", "card") and y1 > H * (1 - s["bottom"]):
        out.append(f"reaches the bottom {s['bottom']:.0%} (covered by caption/likes UI)")
    if kind in ("caption", "pill") and x1 > W - s["right_px"] and y1 > H * 0.45:
        out.append("runs under the right-side buttons")
    if y0 < H * s["top"]:
        out.append(f"starts in the top {s['top']:.0%}")
    if kind == "code" and info.get("size", 99) < 28:
        out.append(f"code text shrank to {info['size']} px to fit, unreadable on a phone: "
                   "shorten the lines (≤ 36 characters) or show fewer")
    if info.get("lines", 0) > style["caption"]["max_lines"]:
        out.append(f"{info['lines']} lines (style max {style['caption']['max_lines']})")
    return out
