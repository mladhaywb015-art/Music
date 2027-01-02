import asyncio
import json
import os
import re
import uuid
from urllib.parse import urlsplit

import aiohttp
import discord

FORMATS = {".wav": "wav", ".flac": "flac", ".mp3": "mp3", ".m4a": "mov", ".ogg": "ogg",
           ".opus": "ogg", ".aac": "aac", ".webm": "matroska"}
LIMIT = 25 * 1024 * 1024
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")


def extension(file):
    return os.path.splitext(file)[1].lower()


def supported(file):
    return extension(file) in FORMATS


async def erase(track):
    if not track or not track.get("temporary") or not track.get("file"):
        return
    for _ in range(4):
        try:
            os.remove(track["file"])
            return
        except FileNotFoundError:
            return
        except OSError:
            await asyncio.sleep(0.25)
    print("[MUSIC] Could not clear temporary upload")


async def download(attachment):
    url = urlsplit(attachment.url)
    if not supported(attachment.filename) or not attachment.size or attachment.size > LIMIT \
            or url.scheme != "https" or url.netloc != "cdn.discordapp.com" \
            or not re.match(r"^/attachments/\d+/\d+/", url.path):
        raise ValueError("invalid attachment")
    os.makedirs(CACHE, exist_ok=True)
    file = os.path.join(CACHE, str(uuid.uuid4()) + extension(attachment.filename))
    track = {"file": file, "temporary": True,
             "title": os.path.splitext(attachment.filename)[0], "artist": "Discord"}
    try:
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(attachment.url, allow_redirects=False) as res:
                if res.status != 200:
                    raise ValueError("attachment unavailable")
                received = 0
                with open(file, "xb") as out:
                    async for data in res.content.iter_chunked(65536):
                        received += len(data)
                        if received > attachment.size:
                            raise ValueError("oversized")
                        out.write(data)
        if received != attachment.size:
            raise ValueError("incomplete")
    except BaseException:
        await erase(track)
        raise
    return track


def input_args(file):
    if not os.path.isabs(file) or not supported(file):
        raise ValueError("Unsupported format")
    return ["-protocol_whitelist", "file,pipe", "-f", FORMATS[extension(file)], "-i", file]


async def probe(track):
    process = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
        "format=duration:format_tags=title,artist:stream=codec_name", "-of", "json",
        *input_args(track["file"]), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), 8)
    finally:
        if process.returncode is None:
            process.kill()
    data = json.loads(stdout)
    fmt = data.get("format", {})
    duration = float(fmt.get("duration", 0))
    if not data.get("streams") or not 0.1 <= duration <= 7200:
        raise ValueError("Invalid audio or duration")
    tags = fmt.get("tags", {})
    return {**track, "duration": duration,
            "title": tags.get("title") or track["title"],
            "artist": tags.get("artist") or track.get("artist")}


class Stream(discord.AudioSource):
    """ffmpeg opus source that tracks the playback position."""

    def __init__(self, track, volume=100, offset=0):
        input_args(track["file"])  # validate
        self.offset, self.frames = offset, 0
        self.source = discord.FFmpegOpusAudio(
            track["file"], bitrate=192,
            before_options=f"-nostdin -protocol_whitelist file,pipe -ss {offset} -f {FORMATS[extension(track['file'])]}",
            options=f"-map 0:a:0 -sn -dn -t {track['duration'] - offset} -af volume={volume / 100}")

    def read(self):
        data = self.source.read()
        if data:
            self.frames += 1
        return data

    def is_opus(self):
        return True

    def cleanup(self):
        self.source.cleanup()

    @property
    def played(self):
        return self.frames * 0.02
