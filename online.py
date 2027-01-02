# البحث والتشغيل من YouTube و SoundCloud عن طريق yt-dlp
import asyncio
import base64
import json
import os
import re
import uuid
from urllib.parse import quote

import aiohttp

from .catalog import source

# ===== المتغيرات =====
MUSIC_SEARCH_ENGINES = "yt,sc"
HERE = os.path.dirname(os.path.abspath(__file__))
YT_COOKIES = os.path.join(HERE, "..", "YT_COOKIES.txt")  # ختّ الملف جنب voicebots.py
# =====================

# في Railway الكوكيز بتجي من متغير، وبنكتبها في الملف
if os.environ.get("YT_COOKIES_B64"):
    fd = os.open(YT_COOKIES, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(base64.b64decode(os.environ["YT_COOKIES_B64"]))

CACHE = os.path.join(HERE, "uploads")
PREFIXES = {"yt": "ytsearch1:", "sc": "scsearch1:"}


async def run_ytdlp(args, timeout):
    process = await asyncio.create_subprocess_exec(
        "yt-dlp", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        env={**os.environ, "PYTHONUTF8": "1"})
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout)
    finally:
        if process.returncode is None:
            process.kill()
    if process.returncode:
        raise RuntimeError("yt-dlp failed")
    return stdout.decode("utf-8", "replace")


async def ytdlp(args, timeout):
    base = ["--ignore-config", "--no-warnings", "--js-runtimes", "node"]
    if os.path.exists(YT_COOKIES):
        base += ["--cookies", YT_COOKIES]
    return await run_ytdlp(base + args, timeout)


async def info(target):
    return json.loads(await ytdlp(["--flat-playlist", "--playlist-end", "50", "-J", "--", target], 30))


def to_track(x):
    return {"title": x.get("title") or "مقطع", "artist": x.get("uploader") or x.get("channel") or "Online",
            "url": x.get("webpage_url") or x.get("url"), "cover": None}


async def search(q):
    q = re.sub(r"^<(.+)>$", r"\1", q.strip())
    link = source(q)
    if not link and "://" in q:
        return []
    if link and link["platform"] == "Spotify":
        # سبوتيفاي ما بيدي صوت: بناخد اسم الأغنية ونفتش عنها
        if link["list"]:
            return []
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as session:
            async with session.get("https://open.spotify.com/oembed?url=" + quote(link["url"], safe="")) as res:
                if res.status != 200:
                    return []
                q = (await res.json(content_type=None))["title"]
        link = None
    if link:
        data = await info(link["url"])
        return [to_track(x) for x in (data.get("entries") or [data]) if x]
    for engine in MUSIC_SEARCH_ENGINES.split(","):
        prefix = PREFIXES.get(engine.strip())
        if not prefix:
            continue
        try:
            entries = (await info(prefix + q)).get("entries") or []
            if entries:
                return [to_track(entries[0])]
        except Exception:
            print(f"[MUSIC] search failed: {engine}")
    return []


async def fetch_audio(url):
    os.makedirs(CACHE, exist_ok=True)
    ident = str(uuid.uuid4())
    await ytdlp(["--no-playlist", "-f", "bestaudio", "--max-filesize", "200M",
                 "--match-filter", "!is_live & duration<=7200",
                 "-o", os.path.join(CACHE, ident + ".%(ext)s"), "--", url], 180)
    name = next((f for f in os.listdir(CACHE) if f.startswith(ident + ".") and not f.endswith(".part")), None)
    if not name:
        raise RuntimeError("download failed")
    return os.path.join(CACHE, name)
