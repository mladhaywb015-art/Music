import asyncio
import json
import re


async def _execute(args):
    process = await asyncio.create_subprocess_exec(
        "yt-dlp", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), 12)
    finally:
        if process.returncode is None:
            process.kill()
    if process.returncode:
        raise RuntimeError("yt-dlp failed")
    return stdout.decode("utf-8", "replace")


# Only accept a text search or a canonical playlist ID. Individual video
# links are resolved through YouTube oEmbed in catalog.py.
async def titles(query, link, execute=_execute):
    if link and (link["platform"] != "YouTube" or not link["list"]
                 or not re.fullmatch(r"[\w-]{1,128}", link["id"], re.ASCII)):
        return []
    if not link and (not query.strip() or len(query) > 240 or re.search(r"[\0\r\n]|://", query)):
        return []
    target = "https://www.youtube.com/playlist?list=" + link["id"] if link else "ytsearch3:" + query
    count = 50 if link else 3
    stdout = await execute([
        "--ignore-config", "--no-plugin-dirs", "--no-cache-dir", "--no-update",
        "--simulate", "--skip-download", "--flat-playlist", "--playlist-end", str(count),
        "--socket-timeout", "5", "--retries", "0", "--extractor-retries", "0", "--encoding", "utf-8",
        "--print", "%(.{id,title,channel,uploader})j", "--", target])
    rows = []
    for row in stdout.split("\n"):
        if not row.strip():
            continue
        entry = json.loads(row)
        if not re.fullmatch(r"[\w-]{11}", str(entry.get("id")), re.ASCII) \
                or not str(entry.get("title") or "").strip():
            continue
        rows.append({"title": entry["title"], "artist": entry.get("channel") or entry.get("uploader") or "",
                     "url": "https://www.youtube.com/watch?v=" + entry["id"]})
        if len(rows) == count:
            break
    return rows
