import asyncio
import json
import os
import re
import unicodedata
from urllib.parse import parse_qs, quote, urlsplit

import aiohttp

from .audio import supported
from .youtube_metadata import titles

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library")


def norm(s):
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    s = re.sub(r"[\u0640\u064B-\u065F]", "", s)
    s = re.sub(r"[أإآ]", "ا", s)
    return re.sub(r"[\W_]+", " ", s).strip()


def source(query):
    try:
        u = urlsplit(query)
        host = re.sub(r"^(www|m|music)\.", "", u.hostname or "")
    except ValueError:
        return None
    if u.scheme not in ("https", "http") or not host:
        return None
    parts = [p for p in u.path.split("/") if p]
    params = parse_qs(u.query)
    param = lambda name: params.get(name, [None])[0]
    valid = lambda i: bool(i) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", i)
    if host in ("youtube.com", "youtu.be"):
        first = parts[0] if parts else None
        playlist = (first == "playlist" or (first == "watch" and "v" not in params)) and param("list")
        second = parts[1] if len(parts) > 1 else None
        ident = playlist or param("v") or (first if host == "youtu.be" else second)
        if valid(ident):
            return {"platform": "YouTube", "id": ident, "list": bool(playlist),
                    "url": "https://www.youtube.com/" + ("playlist?list=" if playlist else "watch?v=") + ident}
    if host == "open.spotify.com" and len(parts) >= 2:
        kind, ident = parts[-2:]
        if kind in ("track", "playlist") and valid(ident):
            return {"platform": "Spotify", "id": ident, "list": kind == "playlist",
                    "url": f"https://open.spotify.com/{kind}/{ident}"}
    if host == "soundcloud.com" and len(parts) >= 2:
        return {"platform": "SoundCloud", "list": parts[1] == "sets",
                "url": "https://soundcloud.com/" + "/".join(parts)}
    return None


async def get_json(endpoint, params=None, auth=None):
    headers = {"Authorization": auth} if auth else {}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5.5)) as session:
        async with session.get(endpoint, params=params, headers=headers, allow_redirects=False) as res:
            if res.status != 200:
                raise RuntimeError("Metadata unavailable")
            return await res.json(content_type=None)


# These APIs return names and links only. Never pass remote URLs to the audio pipeline.
async def metadata(q, link, env=os.environ, search=titles):
    jobs = []

    def add(platform, token, request):
        if token and (not link or link["platform"] == platform):
            jobs.append(request(token))

    if not env.get("YOUTUBE_API_KEY") and (not link or (link["platform"] == "YouTube" and link["list"])):
        jobs.append(search(q, link))

    async def youtube(key):
        if not link:
            op, params = "search", {"q": q, "type": "video", "maxResults": 3}
        elif link["list"]:
            op, params = "playlistItems", {"playlistId": link["id"], "maxResults": 50}
        else:
            op, params = "videos", {"id": link["id"]}
        result = await get_json("https://www.googleapis.com/youtube/v3/" + op,
                                {**params, "part": "snippet", "key": key})
        rows = []
        for x in result["items"]:
            s = x["snippet"]
            ident = (s.get("resourceId") or {}).get("videoId") or \
                (x["id"].get("videoId") if isinstance(x["id"], dict) else x["id"])
            rows.append({"title": s.get("title"),
                         "artist": s.get("videoOwnerChannelTitle") or s.get("channelTitle"),
                         "url": f"https://www.youtube.com/watch?v={ident}"})
        return rows

    async def spotify(token):
        get = lambda p, params=None: get_json("https://api.spotify.com/v1/" + p, params, "Bearer " + token)
        if not link:
            items = (await get("search", {"q": q, "type": "track", "limit": 3}))["tracks"]["items"]
        elif link["list"]:
            found = await get(f"playlists/{link['id']}/items", {"limit": 50})
            items = [x.get("item") or x.get("track") for x in found["items"]]
        else:
            items = [await get("tracks/" + link["id"])]
        return [{"title": x.get("name"), "artist": (x.get("artists") or [{}])[0].get("name"),
                 "url": (x.get("external_urls") or {}).get("spotify")} for x in items if x]

    async def soundcloud(token):
        result = await get_json("https://api.soundcloud.com/" + ("resolve" if link else "tracks"),
                                {"url": link["url"]} if link else {"q": q, "limit": 3}, "OAuth " + token)
        if link:
            items = result.get("tracks") or [result]
        else:
            items = result.get("collection", result) if isinstance(result, dict) else result
        return [{"title": x.get("title"), "artist": (x.get("user") or {}).get("username"),
                 "url": x.get("permalink_url")} for x in items[:50]]

    add("YouTube", env.get("YOUTUBE_API_KEY"), youtube)
    add("Spotify", env.get("SPOTIFY_ACCESS_TOKEN"), spotify)
    add("SoundCloud", env.get("SOUNDCLOUD_ACCESS_TOKEN"), soundcloud)
    results = await asyncio.gather(*jobs, return_exceptions=True)
    rows = [row for result in results if isinstance(result, list) for row in result]
    if not rows and link:
        endpoint = {"YouTube": "https://www.youtube.com/oembed", "Spotify": "https://open.spotify.com/oembed",
                    "SoundCloud": "https://soundcloud.com/oembed"}[link["platform"]]
        try:
            item = await get_json(endpoint, {"url": link["url"], "format": "json"})
        except Exception:
            item = None
        if item and item.get("title"):
            rows.append({"title": item["title"], "artist": item.get("author_name"),
                         "url": link["url"], "list": link["list"]})
    return [r for r in rows if r.get("title") and source(r.get("url") or "")]


def library(directory=ROOT):
    files = [f.name for f in os.scandir(directory) if f.is_file()]
    config = {}
    if "catalog.json" in files:
        with open(os.path.join(directory, "catalog.json"), encoding="utf-8") as f:
            config = json.load(f)
    tracks = []
    for name in filter(supported, files):
        stem = os.path.splitext(name)[0]
        parts = stem.split(" - ")
        extra = config.get("tracks", {}).get(name, {})
        art = next((stem + e for e in (".jpg", ".png") if stem + e in files), None)
        tracks.append({
            "file": os.path.join(directory, name), "name": name,
            "title": extra.get("title") or parts[-1],
            "artist": extra.get("artist") or " - ".join(parts[:-1]) or "Sudan Ship",
            "links": [source(x)["url"] for x in extra.get("links", []) if source(x)],
            "cover": os.path.join(directory, art) if art else None})
    lists = [{"name": n, "entries": e} for n, e in config.get("playlists", {}).items()]
    for file in files:
        if re.search(r"\.m3u8?$", file, re.I):
            with open(os.path.join(directory, file), encoding="utf-8-sig") as f:
                rows = [x.strip() for x in f.read().splitlines()]
            lists.append({"name": os.path.splitext(file)[0],
                          "entries": [x for x in rows if x and not x.startswith("#")]})
    return {"tracks": tracks, "lists": lists}


async def resolve(q, db=None, lookup=metadata):
    q = re.sub(r"^<(https?://[^<>\s]+)>$", r"\1", q.strip(), flags=re.I)
    db = db or library()
    link = source(q)
    key = norm(q)
    if not key or (not link and "://" in q):
        return {"tracks": [], "notice": "أرسل رابط أغنية أو قائمة من YouTube أو Spotify أو SoundCloud."}

    def same_list(entry):
        if link:
            other = source(entry["name"])
            return bool(other) and other["url"] == link["url"]
        return norm(entry["name"]) == key

    playlist = next((x for x in db["lists"] if same_list(x)), None)

    def find_link(url):
        return next((t for t in db["tracks"] if url in t["links"]), None)

    if playlist:
        found = (next((t for t in db["tracks"] if t["name"] == n), None) for n in playlist["entries"][:50])
        tracks = [t for t in found if t]
        return {"tracks": tracks, "notice": "" if len(tracks) == len(playlist["entries"])
                else "بعض ملفات القائمة غير متاحة أو تجاوزت حد 50 مقطع."}
    if link:
        local = find_link(link["url"])
    else:
        local = next((t for t in db["tracks"] if any(norm(x) == key for x in (
            t["title"], os.path.splitext(t["name"])[0], f"{t['title']} {t['artist']}",
            f"{t['artist']} {t['title']}"))), None) or \
            next((t for t in db["tracks"] if key in norm(f"{t['artist']} {t['title']}")), None)
    if local:
        return {"tracks": [local]}
    rows = await lookup(q, link)
    tracks = []
    for row in rows:
        if row.get("list"):
            continue
        by_id = find_link((source(row["url"]) or {}).get("url"))
        if by_id:
            tracks.append(by_id)
            continue
        title = re.sub(r" (official (music )?(video|audio)|lyrics? video)$", "", norm(row["title"]))
        artist = re.sub(r" topic$", "", norm(row.get("artist")))
        matches = [t for t in db["tracks"]
                   if norm(f"{t['artist']} {t['title']}") == title
                   or norm(f"{t['title']} {t['artist']}") == title
                   or (norm(t["title"]) == title and norm(t["artist"]) == artist)]
        if len(matches) == 1:
            tracks.append(matches[0])
    if tracks:
        whole = bool(link and link["list"])
        return {"tracks": tracks if whole else tracks[:1],
                "notice": "شغّلت النسخ المتوفرة من أول 50 عنصر فقط." if whole else ""}
    links = {}
    for row in rows:
        item = source(row["url"])
        if item:
            links.setdefault(item["platform"], item["url"])
    if not link:
        term = quote(q, safe="")
        for name, url in (("YouTube", "https://www.youtube.com/results?search_query="),
                          ("Spotify", "https://open.spotify.com/search/"),
                          ("SoundCloud", "https://soundcloud.com/search?q=")):
            links.setdefault(name, url + term)
    title = re.sub(r"[\r\n<>]", " ", rows[0]["title"])[:90] if rows else ""
    notice = (f"🎧 {title}\n" if title else "") + "المقطع غير متوفر في مكتبة SHIP. جرّب $ش تجربة."
    if links:
        notice += "\n" + " • ".join(f"[{k}](<{v}>)" for k, v in links.items())
    return {"tracks": [], "notice": notice}
