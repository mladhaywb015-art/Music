import io
import os
import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFont, features

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = [
    ("Manrope-Medium.ttf", "Manrope-Bold.ttf"),
    ("Tajawal-Medium.ttf", "Tajawal-Bold.ttf"),
] + [(n, n) for n in (
    "NotoSansMath-Regular.ttf", "NotoSansSymbols-Regular.ttf", "NotoSansSymbols2-Regular.ttf",
    "ShipOrnaments.otf", "NotoSansJavanese-Regular.ttf",
    "NotoSansEgyptianHieroglyphs-Regular.ttf", "NotoNaskhArabic-Regular.ttf", "NotoColorEmoji.ttf")]
EMOJI = "NotoColorEmoji.ttf"
RAQM = features.check("raqm")
if not RAQM:
    print("[CARDS] libraqm/fribidi missing: Arabic text will not be shaped correctly")

PAPER, GOLD, MUTED = "#fff5e7", "#e1b57f", "#d4bcad"
TZ = ZoneInfo("Asia/Riyadh")


def format_time(at):
    d = datetime.fromtimestamp(at, TZ)
    return f"{d.hour % 12 or 12}:{d.minute:02d} " + ("صباحًا" if d.hour < 12 else "مساءً")


def format_date(at):
    return datetime.fromtimestamp(at, TZ).strftime("%d/%m/%Y")


def load_image(source):
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    return Image.open(source).convert("RGBA")


@lru_cache(maxsize=None)
def cmap(filename):
    return set(TTFont(os.path.join(HERE, "fonts", filename), lazy=True).getBestCmap())


@lru_cache(maxsize=256)
def font(filename, size):
    layout = ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC
    return ImageFont.truetype(os.path.join(HERE, "fonts", filename), size, layout_engine=layout)


def runs(text, bold):
    names = [f[1 if bold else 0] for f in FONTS]
    out = []
    for ch in text:
        last = out[-1][0] if out else None
        joiner = ch in "\u200c\u200d\ufe0f" or unicodedata.category(ch).startswith("M")
        if last and (joiner or (ch == " " and ord(ch) in cmap(last))):
            name = last
        else:
            name = next((n for n in names if ord(ch) in cmap(n)), names[0])
        if name == last:
            out[-1][1] += ch
        else:
            out.append([name, ch])
    return out


def piece_width(name, value, size, rtl):
    if name == EMOJI:  # bitmap font: only loads at 109
        return font(name, 109).getlength(value) * size / 109
    extra = {"direction": "rtl" if rtl else "ltr"} if RAQM else {}
    return font(name, size).getlength(value, **extra)


def text_width(text, size, bold, rtl):
    return sum(piece_width(n, v, size, rtl) for n, v in runs(text, bold))


def label(img, value, x, y, size, color=PAPER, align="left", bold=False, width=None, rtl=False):
    """(x, y) is the text baseline, like canvas fillText."""
    value = re.sub(r"[\u202A-\u202E\u2066-\u2069]", "", re.sub(r"[\r\n\t]", " ", str(value)))
    if width and text_width(value, size, bold, rtl) > width:
        while value and text_width(value + "…", size, bold, rtl) > width:
            value = value[:-1]
        value += "…"
    total = text_width(value, size, bold, rtl)
    cursor = x - total if align == "right" else x - total / 2 if align == "center" else x
    parts = runs(value, bold)
    draw = ImageDraw.Draw(img)
    for name, part in (reversed(parts) if rtl else parts):
        w = piece_width(name, part, size, rtl)
        if name == EMOJI:
            f = font(name, 109)
            tile = Image.new("RGBA", (max(1, int(f.getlength(part))), 140))
            ImageDraw.Draw(tile).text((0, 110), part, font=f, anchor="ls", embedded_color=True)
            tile = tile.resize((max(1, int(w)), max(1, int(140 * size / 109))))
            img.alpha_composite(tile, (int(cursor), max(0, int(y - 110 * size / 109))))
        else:
            extra = {"direction": "rtl" if rtl else "ltr"} if RAQM else {}
            draw.text((cursor, y), part, font=font(name, size), fill=color, anchor="ls", **extra)
        cursor += w


def right(img, value, x, y, size, **options):
    options.setdefault("rtl", True)
    options.setdefault("align", "right")
    label(img, value, x, y, size, **options)


def rgba(color):
    h = color.lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in range(0, len(h), 2)) + ((255,) if len(h) == 6 else ())


def gradient(size, start, end, stops):
    """Linear gradient; built small then scaled up for speed."""
    w, h = size
    sw, sh = min(w, 128), min(h, 128)
    (x1, y1), (x2, y2) = start, end
    dx, dy = x2 - x1, y2 - y1
    norm = dx * dx + dy * dy or 1
    colors = [(o, rgba(c)) for o, c in stops]

    def at(t):
        t = min(1, max(0, t))
        if t <= colors[0][0]:
            return colors[0][1]
        for (a, ca), (b, cb) in zip(colors, colors[1:]):
            if t <= b:
                k = (t - a) / (b - a or 1)
                return tuple(round(p + (q - p) * k) for p, q in zip(ca, cb))
        return colors[-1][1]

    small = Image.new("RGBA", (sw, sh))
    small.putdata([at((((i + .5) * w / sw - x1) * dx + ((j + .5) * h / sh - y1) * dy) / norm)
                   for j in range(sh) for i in range(sw)])
    return small.resize((w, h), Image.BILINEAR)


def round_mask(size, radius):
    big = Image.new("L", (size[0] * 2, size[1] * 2))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius * 2, fill=255)
    return big.resize(size, Image.LANCZOS)


def paint(img, layer, xy=(0, 0), mask=None):
    if mask is not None:
        layer = layer.copy()
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    img.alpha_composite(layer, (int(xy[0]), int(xy[1])))


def shape(img, kind, box, fill=None, outline=None, width=1, radius=0):
    layer = Image.new("RGBA", img.size)
    draw = ImageDraw.Draw(layer)
    options = {"fill": rgba(fill) if fill else None,
               "outline": rgba(outline) if outline else None, "width": width}
    if kind == "circle":
        x, y, r = box
        draw.ellipse((x - r, y - r, x + r, y + r), **options)
    else:
        draw.rounded_rectangle(box, radius, **options)
    img.alpha_composite(layer)


def line(img, x, y, x2, y2, color, width=1):
    layer = Image.new("RGBA", img.size)
    ImageDraw.Draw(layer).line((x, y, x2, y2), fill=rgba(color), width=width)
    img.alpha_composite(layer)


def cover(image, w, h):
    scale = max(w / image.width, h / image.height)
    sw, sh = w / scale, h / scale
    left, top = (image.width - sw) / 2, (image.height - sh) / 2
    return image.convert("RGBA").resize((w, h), Image.LANCZOS, box=(left, top, left + sw, top + sh))


@lru_cache(maxsize=1)
def brand_art():
    return load_image(os.path.join(HERE, "ship.png"))


def sheet(w, h):
    return gradient((w, h), (0, 0), (w, h), [(0, "#351c23"), (.47, "#211519"), (1, "#130e13")])


def flowers(img, x, y, w, mirror=False):
    h = int(w * .28 + .999)
    patch = brand_art().crop((0, 0, 420, 118)).resize((w, h), Image.LANCZOS)
    down = gradient((w, h), (0, 0), (0, h), [(0, "#000f"), (.6, "#000c"), (1, "#0000")])
    side = gradient((w, h), (0, 0), (w, 0), [(0, "#000f"), (.72, "#000f"), (1, "#0000")])
    mask = ImageChops.multiply(down.getchannel("A"), side.getchannel("A"))
    patch.putalpha(ImageChops.multiply(patch.getchannel("A"), mask))
    if mirror:
        patch = patch.transpose(Image.FLIP_LEFT_RIGHT)
    img.alpha_composite(patch, (x, y))


def finish(img):
    w, h = img.size
    shape(img, "rect", (1, 1, w - 2, h - 2), outline="#aa84615c", width=2, radius=23)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), round_mask((w, h), 24)))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def is_arabic(text):
    return bool(re.search(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", text))


def music_card():
    with open(os.path.join(HERE, "sudanship-music.png"), "rb") as f:
        return f.read()


def join_card(member_name, at, avatar):
    img = sheet(970, 360)
    portrait = avatar or brand_art()
    paint(img, cover(portrait, 520, 360))
    paint(img, gradient((520, 360), (0, 0), (520, 0),
                        [(0, "#20121830"), (.4, "#22131950"), (.72, "#24171cba"), (1, "#24171cff")]))
    paint(img, gradient((450, 360), (0, 0), (450, 360), [(0, "#24171c"), (1, "#150f14")]), (520, 0))
    flowers(img, 760, 0, 210, mirror=True)
    x, y, r = 210, 180, 92
    shape(img, "circle", (x, y, r + 9), fill="#201419c9")
    shape(img, "circle", (x, y, r + 5), outline=GOLD, width=2)
    paint(img, cover(portrait, 2 * r, 2 * r), (x - r, y - r), round_mask((2 * r, 2 * r), r))
    label(img, "SudanShip", 458, 62, 31, bold=True)
    right(img, "دخل الفويس", 912, 119, 23, color=GOLD)
    right(img, member_name, 912, 207, 61, bold=True, width=473, rtl=is_arabic(member_name))
    line(img, 459, 239, 910, 239, "#b88b615e")
    right(img, "وقت الدخول · بتوقيت الرياض", 912, 277, 19, color=MUTED)
    right(img, format_time(at), 912, 322, 32, bold=True)
    label(img, format_date(at), 459, 321, 21, color=MUTED)
    return finish(img)


def roster_card(room_name, rows, page, total_pages):
    h = 206 + max(len(rows), 1) * 76 + 52
    img = sheet(960, h)
    flowers(img, 0, 0, 239)
    label(img, "SudanShip", 65, 110, 31, bold=True)
    right(img, "تسلسل الدخول", 906, 95, 43, bold=True)
    right(img, room_name, 906, 140, 23, color=GOLD, width=550)
    right(img, "العضو", 826, 191, 18, color=MUTED)
    right(img, "وقت الدخول · الرياض", 240, 191, 19, color=MUTED)
    for i, row in enumerate(rows):
        top = 206 + i * 76
        line(img, 58, top, 908, top, "#ba8a6c48")
        number = "—" if row["position"] is None else str(row["position"]).zfill(2)
        label(img, number, 887, top + 48, 26, color=GOLD, align="center", bold=True)
        right(img, row["name"], 826, top + 49, 29, bold=True, rtl=is_arabic(row["name"]), width=492)
        if row["time"] is None:
            right(img, "قبل بدء التتبّع", 240, top + 46, 21, color=MUTED)
        else:
            right(img, format_time(row["time"]), 240, top + 35, 25, bold=True)
            label(img, format_date(row["time"]), 240, top + 60, 16, align="right", color=MUTED)
    if not rows:
        right(img, "الروم فاضي", 906, 256, 26, color=MUTED)
    line(img, 58, h - 52, 908, h - 52, "#ba8a6c48")
    label(img, f"{page} / {total_pages}", 64, h - 19, 18, color=GOLD)
    return finish(img)
