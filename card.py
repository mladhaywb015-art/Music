import asyncio
import io
import math
import os
from functools import lru_cache

import aiohttp
from PIL import Image

from cards.render import cover, gradient, label, load_image, paint, round_mask, shape

HERE = os.path.dirname(os.path.abspath(__file__))


def fmt(n):
    return f"{int(n // 60)}:{int(n % 60):02d}"


async def avatar(url):
    if not url or not url.startswith("https://cdn.discordapp.com/"):
        return None
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as session:
        async with session.get(url, allow_redirects=False) as res:
            return await res.read() if res.status == 200 else None


@lru_cache(maxsize=1)
def theme():
    return load_image(os.path.join(HERE, "..", "event", "theme.png"))


def _safe(source):
    try:
        return load_image(source) if source else None
    except Exception:
        return None


def _draw(track, position, volume, paused, loop):
    gold, cream, rose = "#f1c38c", "#fff3e8", "#f36779"
    base = theme()
    art, pic = _safe(track.get("cover")), _safe(track.get("avatar"))
    img = base.resize((960, 400), Image.LANCZOS)

    def box(x, y, w, h, r, color):
        shape(img, "rect", (x, y, x + w, y + h), fill=color, radius=r)

    def text(s, x, y, size, color, w):
        label(img, str(s)[:120], x, y, size, color=color, bold=True, width=w)

    box(64, 48, 832, 304, 28, "#a97857")
    panel = gradient((830, 302), (5, -29), (685, 311), [(0, "#47271c"), (1, "#1c100f")])
    paint(img, panel, (65, 49), round_mask((830, 302), 27))
    square = Image.new("RGBA", (244, 244), "#130c0a")
    if art:
        square.alpha_composite(cover(art, 244, 244))
    else:
        square.alpha_composite(base.resize((244, 137), Image.LANCZOS))
        for i in range(39):
            h = 6 + abs(math.sin(i * .46) * math.cos(i * .14)) * 61
            x, y = 17 + i * 5.5, 189 - h / 2
            shape(square, "rect", (x, y, x + 3, y + h), fill=rose if i < 19 else gold, radius=1)
    paint(img, square, (94, 78), round_mask((244, 244), 16))
    text("Ⅱ   PAUSED" if paused else "▶   NOW PLAYING", 373, 105, 17, rose, 230)
    text("S U D A N   S H I P", 689, 105, 16, gold, 175)
    text(track["title"], 371, 164, 40, cream, 485)
    text(track.get("artist"), 373, 199, 23, gold, 480)
    progress = min(1, position / track["duration"])
    box(374, 225, 480, 6, 3, "#634539")
    box(374, 225, max(5, 480 * progress), 6, 3, rose)
    box(368 + 480 * progress, 222, 12, 12, 6, cream)
    text(fmt(position), 374, 256, 16, cream, 80)
    text(fmt(track["duration"]), 798, 256, 16, cream, 65)
    box(374, 278, 42, 42, 21, "#81433d")
    if pic:
        paint(img, cover(pic, 42, 42), (374, 278), round_mask((42, 42), 21))
    else:
        text("S", 387, 308, 22, cream, 25)
    text(track["requester"], 429, 307, 20, cream, 270)
    text(("LOOP   " if loop else "") + f"VOL  {volume}%", 711, 306, 16, gold, 150)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


async def card(track, position, volume, paused, loop):
    return await asyncio.to_thread(_draw, track, position, volume, paused, loop)
