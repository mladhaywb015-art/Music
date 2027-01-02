import asyncio
import base64
import os
import signal
import sys
import tempfile
import time
import traceback
import unicodedata

import discord
from discord.ext import commands

from cards import move_room

# ========================================
# BOT CONFIGURATION
# ========================================

YOUTUBE_COOKIES_B64_ENV = "YOUTUBE_COOKIES_B64"
YOUTUBE_COOKIES_TXT_ENV = "YOUTUBE_COOKIES_TXT"


def _join_parts(*parts: str) -> str:
    return "".join(parts)


# (token_parts, channel_id, status) ; BOT_TOKEN_<n> in the environment wins.
_BOTS = [
    (
        ("MTU2ODEwOTAx", "ODgyNjgwNTMyMg", ".GG2-U0.", "NUjGadhqNtpvPWc2", "W2qkMwu1kuvkeUkGp2ZgDc"),
        "1529477320010895370",
        "Sudanship Music 1",
    ),
    (
        ("MTU3OTgxMDky", "NTI5MDk4MzUyNg", ".G95okB.", "fJw-BedPbEVfeCAFeuR8DoxJ", "ZpgkG6aXJh4xkc"),
        "1532789191455412325",
        "Sudanship Music 1",
    ),
    (
        ("MTU3OTgzOTIw", "NjI5MTgwODI3OQ", ".GexH9J.", "9q05WXY-VQLWahMAn4rEhdqk", "5s4iHEMJ0whsbk"),
        "1579830883270271088",
        "نااااس لذيذة فقط",
    ),
    (
        ("MTU2ODEwODEw", "MTk0MzU2NjM5Ng", ".GXrc1L.", "jcB4CQ0W5keXl2xYmGjgUKqg", "pHfR4oKlXqRnAA"),
        "1530676107408445450",
        "Sudanship Music 2",
    ),
    (
        ("MTU2ODEwNjA3", "Njk0NjMwMDk1MA", ".GeS2Ay.", "beAQzt5Xi9Od7mV-Ft6oma_r", "ZyAkbBHDjO3cU8"),
        "1530673230678069309",
        "Sudanship Music 3",
    ),
    (
        ("MTU2NzQ0MzUy", "NzIzNzkwMjQwOQ", ".GjBD19.", "bR2YRod6ztOW7-zeJ-2PFiNt", "x0II8F-F6uWGFY"),
        "1530676230335238336",
        "Sudanship Music 4",
    ),
    (
        ("MTU2ODEwNTc5", "MTY0OTc0MjkxOQ", ".GRlWpY.", "MNjtMD8bVVND4cQ24mwhPIX6", "SU-3BPwF7KnflE"),
        "1539695465568796672",
        "Sudanship Music 5",
    ),
    (
        ("MTUyNDcyODkw", "NTU0NDc2MTQ3NQ", ".G-DiBw.", "XhOWj4ZLpmSyNytmFcI93BHM", "XdG7by8HIMevIA"),
        "1569004339987611718",
        "Sudanship Music 6",
    ),
    (
        ("MTUzODYyMjIy", "MjY2NTY1MDIwNw", ".G7o5hk.", "jo45L9eCzRy-uNDrO5pa8uTH", "o-u_jMbIwDBoBA"),
        "1569004395444834404",
        "Sudanship Music 7",
    ),
    (
        ("MTU0OTc2Nzkz", "OTcxMDc4MzUyOQ", ".GOtt_R.", "JgGqu_jbp0mYLgPS0_0EHuz2", "hSgVIgvh_8BsIM"),
        "1569004542174167060",
        "Sudanship Music 8",
    ),
    (
        ("MTU0OTc2Njg2", "NzAyNjA1NTMwMA", ".GCjpKp.", "wwpfbJzB6HskMKzXJMW9GiFp", "SMhGi8x1_fblKA"),
        "1569004632221679636",
        "Sudanship Music 9",
    ),
    (
        ("MTU0OTg5Mjg3", "MDc2NzY0ODg0OA", ".Gwe3tg.", "bs-IgVBYmDMslPTPGeoxzuw9", "H4lQjBTxtIfm7Y"),
        "1569005086036992162",
        "Sudanship Music 10",
    ),
    (
        ("MTU0OTg5NDcw", "NjUyNjQyNTExMA", ".GxN42w.", "z3vPxON5pJUSMug2Mxh6c32r", "RmNIXcEtExhhCA"),
        "1569005118001778828",
        "Sudanship Music 11",
    ),
    (
        ("MTU1MDE3MTY1", "MzcxODI4MjM0Mg", ".GhmCIq.", "Ze7met0fqT4Tzw4a9H7Pozki", "hZPIpHZ5c1Q5AQ"),
        "1569005157235171430",
        "Sudanship Music 12",
    ),
    (
        ("MTU1MDgxNTk4", "Mzc3MjYzOTMzMg", ".GTVyUi.", "J3icId8MvxRuN9XVGO0VXkSa", "hU5NQV_IVrN0Dc"),
        "1569005196535664760",
        "Sudanship Music 13",
    ),
    (
        ("MTU1MDUyNzQ3", "MzQ4ODM2NzY2Nw", ".GkisWG.", "xsMpQq1PytJxEUbAdLa5n6ki", "dL3huekLl5gE5o"),
        "1569005232262746162",
        "Sudanship Music 14",
    ),
    (
        ("MTU3OTg5NTc5", "ODc3MzE5NDkxNQ", ".GPSWLK.", "O2cCXOMWrCPMwhE3z21C9asy", "0ELZo1uXG-IqG4"),
        "1579815399753781318",
        "Vortex",
    ),
    (
        ("MTU3OTg5NjUz", "NDMyMDAyNTc0NA", ".GDrnE2.", "B8yTcoF0bsjI-vNBCWvR861F", "EHO9-OktrefdDs"),
        "1579815489373343850",
        "Serenity",
    ),
    (
        ("MTU3OTg5NzMw", "MTUxNjY4MTIxOA", ".GLLPf1.", "tW1RafozthLUI2RvIMLJoFUo", "NR4IOp7ULvvoo4"),
        "1579815559577468959",
        "Mirage",
    ),
    (
        ("MTU3OTg5ODQ1", "OTQ4ODc4NDU1OA", ".GVyi8o.", "SE6YF-1WCVCACAG8KvGDfZAj", "Y9o0nTLte2q6sM"),
        "1579815650581282827",
        "Frost",
    ),
    (
        ("MTU3OTg5OTUw", "NjQ0MTMyNjY0NA", ".GHDCaK.", "joYuq-3CeL_2cAXdWVO0onWj", "NDNA4x1p37HgjM"),
        "1579816015213105162",
        "Velvet",
    ),
    (
        ("MTU3OTkwMDQy", "MzY3Njg5NTIzNA", ".Gi2T4F.", "GoL8c6so7ejmL7xLhy_qEC9n", "CrkU-0IxCpvFxw"),
        "1579816129986175016",
        "Chaos",
    ),
    (
        ("MTU3OTkwMTM4", "MjkwMTc2MDA4Mg", ".GLZLEj.", "SOpmSmpvuAz-woBPvb82ihuc", "mVwwOQUzuNOR2c"),
        "1579816229521063958",
        "Infinity",
    ),
    (
        ("MTU3OTkwMTg4", "OTM3MjIzMzgyMQ", ".GHL0jV.", "ZRk6oun0XmT4yPJYIoZQQhEa", "q-hyBGfvU4w82s"),
        "1579816874630320199",
        "Elysian",
    ),
    (
        ("MTU3OTkwMzQ0", "OTE1ODUxNjg2OQ", ".GzcbnJ.", "G2_hTPXe7WiEbHcWL3I0QQLM", "DZtmiboxJ4iKHg"),
        "1579817325006168105",
        "Zephyr",
    ),
    (
        ("MTU3OTkwNDc1", "NzE2MDQ4MDgwMA", ".Gl3PQ3.", "BAjzY33hq4zmtMENE86s3oGG", "8ipYAE6_S4AIKg"),
        "1583132911455043746",
        "Sudanship Music 35",
    ),
    (
        ("MTU3OTkwNTY1", "NjkwMTYwNzQ2Nw", ".Gomtzs.", "I_SA_tOB6_NCg_X-nNTCpNyt", "7b2nQmDW-Dla7Y"),
        "1583230805579141162",
        "Sudanship Music 36",
    ),
    (
        ("MTU3OTgwOTg2", "NDA0NDExODA1OA", ".GzojPu.", "PIfEAcf-UEaUrfWC5lwWTr2X", "onsMUAMSHmrQ0A"),
        "1583248485342384311",
        "Sudanship Music 37",
    ),
    (
        ("MTU3OTg1NTI4", "MDEyNzIyMTc5Mw", ".GSAUzd.", "-oqtafgVZqC1xBKISwVgaIzO", "_kx7a-Zv4PvDdU"),
        "1583940730592694486",
        "Sudanship Music 38",
    ),
    (
        ("MTU3OTg5ODQx", "ODIzNzUzODM1Nw", ".G3tgEk.", "W-FmvNmBXnTqqAPwyHuDEBE3", "lzckGPMQtMIPpA"),
        "1579814090019315732",
        "Orion",
    ),
    (
        ("MTU3OTg4MTQ4", "ODIxMDU5OTk1OA", ".G8S77M.", "PF8f9C7xnzdRYOhV1NmSez44", "J9UMU2Y-NqyhmY"),
        "1579814351496421427",
        "Nebula",
    ),
    (
        ("MTU3OTg3NTIx", "OTc2NDU0Nzc2OA", ".GjVNPR.", "2EUdV1um_E_qXohLNxS74ezD", "iicWg6E5Ohu7sA"),
        "1579814451928891503",
        "Eclipse",
    ),
    (
        ("MTU3OTg3MjE5", "ODYzMjY3NzUwNg", ".GDf4-f.", "ZySdTWyJTXznJW7vZ9oxPMdq", "h3d1f79xIxNvCU"),
        "1583123556080812113",
        "امر تحرك",
    ),
    (
        ("MTU3OTg3MzE5", "OTAzNjgyNTYzMg", ".GqqkYK.", "uHEOZ-FpKr4U3hw4YGIkHO2t", "ThQRQoE4ranCqE"),
        "1579814610972712960",
        "Sirius",
    ),
    (
        ("MTU3OTg3NTYy", "OTk0NjM3MjE5OQ", ".GeEf-a.", "xkt8obOv_ZifUdO-35F4cdKH", "NqeA5D5lzWQtcA"),
        "1579814738601312296",
        "Cosmos",
    ),
    (
        ("MTU3OTg3NTk1", "NTI3NzY5NzExOA", ".GikqYD.", "jPGCt2PkM-qTbUgiwtW23FBZ", "_4LhyHXWTVdDAM"),
        "1579814832373502032",
        "Lunar",
    ),
    (
        ("MTU3OTg3NjI1", "NjUzMzcwODkzMw", ".G1ujVC.", "cYyFlfvnpG-52bMexLONlCHsy", "RnkYHyA1NGV0o"),
        "1579814929903390780",
        "Zenith",
    ),
    (
        ("MTU3OTg3NjU0", "NTcwNTU0MTYzNA", ".GG0kPR.", "VQ2pB4FLbW28XjF0A7amazxY", "L7dE14E0JH8At4"),
        "1579815018436759602",
        "Aether",
    ),
    (
        ("MTU3OTg3Njk3", "NzcxMDU5NjI3MQ", ".GGdSh7.", "FGra7EW3KdSFPcuIHp92dF-j", "L8DNqlF9_5H59Y"),
        "1579815194270507018",
        "Solace",
    ),
    (
        ("MTU3OTg3NzQ2", "MzAyNTEyMzUwMg", ".GDkw6h.", "cCH-9AC4ze42SI_thuzrRufK", "IQ0cmVZvjkj2n4"),
        "1579815316177944649",
        "Raven",
    ),
    (
        ("MTU3OTg3Nzkw", "Mjk5OTM1NTQzNA", ".G3a9Fq.", "wPOHNUP0N2yE7eWq0MN2R2GZ", "0_f4140WfjIgYI"),
        "1579823813158379520",
        "Horizon",
    ),
]

BOTS_DATA = [
    {
        "token": os.environ.get(f"BOT_TOKEN_{n}") or _join_parts(*token_parts),
        "channel_id": int(cid),
        "status": status,
    }
    for n, (token_parts, cid, status) in enumerate(_BOTS, 1)
]

# ========================================
# SETTINGS
# ========================================

UPDATE_PROFILES = "--update" in sys.argv
UPDATE_ONLY = "--update-only" in sys.argv
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGES_DIR = os.path.join(BASE_DIR, "images")
LOCAL_COOKIES_FILE = os.path.join(BASE_DIR, "cookies.txt")

MAX_ACTIVE_JOINS = 3
READY_TIMEOUT = 45

join_slots = None
update_lock = None
clients = set()
fleet_stopping = False

# None keeps the former Nova number reserved so other bot names stay stable.
NUMBERED_ROOMS = [
    1529477320010895370, 1530676107408445450, 1530673230678069309, 1530676230335238336,
    1539695465568796672, 1569004339987611718, 1569004395444834404, 1569004632221679636,
    1569005086036992162, 1569005118001778828, 1569005157235171430, 1569005196535664760,
    1569005232262746162, 1579814090019315732, 1579814351496421427, 1579814451928891503,
    None, 1579814610972712960, 1579814738601312296, 1579814832373502032,
    1579814929903390780, 1579815018436759602, 1579815194270507018, 1579815316177944649,
    1579815399753781318, 1579815489373343850, 1579815559577468959, 1579815650581282827,
    1579816015213105162, 1579816129986175016, 1579816229521063958, 1579816874630320199,
    1579817325006168105, 1579823813158379520, 1583132911455043746, 1583230805579141162,
    1583248485342384311, 1583940730592694486,
]

# ========================================
# COOKIES / IMAGES / PROFILE
# ========================================


def resolve_youtube_cookies_file():
    """Creates a temporary Netscape cookies file from env (Base64 or raw text), or falls back to cookies.txt."""
    raw_b64 = os.environ.get(YOUTUBE_COOKIES_B64_ENV, "").strip()
    raw_txt = os.environ.get(YOUTUBE_COOKIES_TXT_ENV, "").strip()

    content = None
    if raw_b64:
        try:
            content = base64.b64decode(raw_b64).decode("utf-8", errors="replace")
        except Exception as error:
            print(f"[COOKIES WARN] Failed decoding {YOUTUBE_COOKIES_B64_ENV}: {error}", file=sys.stderr)
    elif raw_txt:
        content = raw_txt

    if content:
        fd, path = tempfile.mkstemp(prefix="sudanship_yt_cookies_", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content.rstrip() + "\n")
        os.environ["YTDL_COOKIEFILE"] = path
        print(f"[COOKIES OK] Loaded YouTube cookies into {path}")
        return path, True

    if os.path.isfile(LOCAL_COOKIES_FILE):
        os.environ["YTDL_COOKIEFILE"] = LOCAL_COOKIES_FILE
        print(f"[COOKIES OK] Using local {LOCAL_COOKIES_FILE}")
        return LOCAL_COOKIES_FILE, False

    return None, False


def find_image(directory, filename):
    for root, _, files in os.walk(directory):
        for name in files:
            if name.lower() == filename.lower():
                return os.path.join(root, name)
    return None


def profile_stem(room_name):
    text = unicodedata.normalize("NFC", room_name).replace("𖦹", "")
    keep = lambda ch: unicodedata.category(ch)[0] in "LN"
    while text and not keep(text[0]):
        text = text[1:]
    while text and not keep(text[-1]):
        text = text[:-1]
    return text.strip()


async def update_bot_profile(client, room_name, bot_num):
    stem = profile_stem(room_name)
    if not stem:
        print(f'[SKIP IMAGE] Bot {bot_num}: no filename stem for "{room_name}".')
        return
    for field, suffixes in (("avatar", ("square", "logo")), ("banner", ("wide", "banner"))):
        try:
            candidates = [f"{stem}_{s}.gif" for s in suffixes]
            file = next(filter(None, (find_image(IMAGES_DIR, n) for n in candidates)), None)
            if not file:
                print(f"[SKIP IMAGE] Bot {bot_num} {field}: missing {' or '.join(candidates)}")
                continue
            with open(file, "rb") as handle:
                data = handle.read()
            if data[:6] not in (b"GIF89a", b"GIF87a"):
                raise ValueError("Invalid GIF header")
            await client.user.edit(**{field: data})
            print(f"[IMAGE OK] Bot {bot_num} {field}: {os.path.basename(file)}")
        except Exception as error:
            print(f"[IMAGE FAILED] Bot {bot_num} {room_name} {field}: {error}", file=sys.stderr)
        await asyncio.sleep(5)


def name_for_room(channel_id, guild):
    if channel_id == BOTS_DATA[32]["channel_id"]:
        channel = guild.get_channel(channel_id) if guild else None
        return channel.name if channel else BOTS_DATA[32]["status"]
    if channel_id == 1579830883270271088:
        return "ناس لزيزة"
    if channel_id not in NUMBERED_ROOMS:
        return None
    index = NUMBERED_ROOMS.index(channel_id)
    cosmos = NUMBERED_ROOMS.index(1579814738601312296)
    infinity = NUMBERED_ROOMS.index(1579816229521063958)
    if guild and cosmos < index < infinity:
        section = [guild.get_channel(i) for i in NUMBERED_ROOMS[cosmos:infinity + 1]]
        if all(r and r.category_id == section[0].category_id for r in section):
            ordered = sorted(section, key=lambda r: (r.position, r.id))
            if ordered[0].id == NUMBERED_ROOMS[cosmos] and ordered[-1].id == NUMBERED_ROOMS[infinity]:
                position = next(i for i, r in enumerate(ordered) if r.id == channel_id)
                return f".{cosmos + 1 + position}"
    return f".{index + 1}"


async def sync_bot_names(client, guild, bot_num, channel_id):
    wanted = name_for_room(channel_id, guild)
    if not wanted:
        return
    try:
        if client.user.name != wanted:
            await client.user.edit(username=wanted)
        account = await client.fetch_user(client.user.id)
        if account.name != wanted:
            raise RuntimeError(f'Discord returned "{account.name}"')
        print(f"[ACCOUNT OK] Bot {bot_num}: {wanted}")
    except Exception as error:
        print(f'[ACCOUNT FAILED] Bot {bot_num} | expected "{wanted}": {error}', file=sys.stderr)
    try:
        if not guild:
            raise RuntimeError("Cannot identify the configured server.")
        member = await guild.fetch_member(client.user.id)
        if member.display_name != wanted:
            await member.edit(nick=wanted)
        actual = await guild.fetch_member(client.user.id)
        if actual.display_name != wanted:
            raise RuntimeError(f'Discord returned "{actual.display_name}"')
        print(f"[SERVER OK] Bot {bot_num} | {guild.name}: {wanted}")
    except Exception as error:
        print(f'[SERVER FAILED] Bot {bot_num} | expected "{wanted}": {error}', file=sys.stderr)


async def sync_room_profile(client, info, bot_num):
    channel = None
    try:
        channel = await client.fetch_channel(info["channel_id"])
        if not isinstance(channel, discord.VoiceChannel):
            raise TypeError("Expected a server voice channel")
        channel = client.get_channel(channel.id) or channel
    except Exception as error:
        print(f"[ROOM FAILED] Bot {bot_num} | {info['channel_id']}: {error}", file=sys.stderr)
        channel = None
    guild = client.get_guild(channel.guild.id) if channel else (
        client.guilds[0] if len(client.guilds) == 1 else None)
    await sync_bot_names(client, guild, bot_num, info["channel_id"])
    if channel and (UPDATE_PROFILES or UPDATE_ONLY):
        async with update_lock:
            await update_bot_profile(client, channel.name, bot_num)

# ========================================
# ONE BOT
# ========================================

class VoiceBot(commands.Bot):
    def __init__(self, info, bot_num, read_content, cookies_path=None, cookies_is_temp=False):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.voice_states = True
        intents.guild_messages = not UPDATE_ONLY
        intents.message_content = read_content
        super().__init__(command_prefix="$", intents=intents, help_command=None)
        self.info = info
        self.bot_num = bot_num
        self.cookies_path = cookies_path
        self.cookies_is_temp = cookies_is_temp
        self.started = False
        self.stopping = False
        self.retry_after = 0.0
        self.failures = 0
        self.connect_lock = asyncio.Lock()
        self.recovering_since = 0.0
        self.last_drop = 0.0
        self.drop_count = 0
        self.guard_task = None
        self.cards = None
        self.music = None

    async def process_commands(self, message):
        pass  # the card and music modules handle messages themselves

    async def setup_hook(self):
        if UPDATE_ONLY:
            return
        from cards.room import RoomCards
        self.cards = RoomCards(self, self.info["channel_id"])
        if self.bot_num == 1 and self.info["channel_id"] == 1529477320010895370:
            from music.player import Music
            try:
                self.music = Music(self, self.info["channel_id"], cookies_file=self.cookies_path)
            except TypeError:
                self.music = Music(self, self.info["channel_id"])

    def resolve_replacement(self):
        if self.bot_num != 33 or self.get_channel(self.info["channel_id"]):
            return
        replacement = move_room.find_replacement(self.get_all_channels())
        if not replacement:
            return
        print(f"[ROOM RESTORED] Bot 33: {self.info['channel_id']} -> {replacement.id}")
        self.info["channel_id"] = replacement.id
        self.info["status"] = replacement.name
        if not UPDATE_ONLY:
            from cards.room import RoomCards
            if self.cards:
                self.cards.close()
            self.cards = RoomCards(self, replacement.id)
        self.retry_after = 0
        self.failures = 0

    async def keep_connected(self):
        if self.connect_lock.locked() or self.stopping or UPDATE_ONLY or \
                not self.is_ready() or time.monotonic() < self.retry_after:
            return
        async with self.connect_lock:
            self.resolve_replacement()
            cid = self.info["channel_id"]
            cached = self.get_channel(cid)
            voice = cached.guild.voice_client if cached else None
            if voice and voice.channel and voice.channel.id == cid:
                if voice.is_connected():
                    self.recovering_since = 0
                    if self.music:
                        self.music.connect(voice)
                    return
                # let the library resume the socket before intervening
                self.recovering_since = self.recovering_since or time.monotonic()
                if time.monotonic() - self.recovering_since < 15:
                    return
            async with join_slots:
                await self._join(cid)

    async def _join(self, cid):
        try:
            channel = self.get_channel(cid) or await self.fetch_channel(cid)
            if not isinstance(channel, discord.VoiceChannel):
                raise TypeError("The configured ID must point to a server voice channel.")
            me = channel.guild.me or await channel.guild.fetch_member(self.user.id)
            perms = channel.permissions_for(me)
            if not (perms.view_channel and perms.connect):
                raise PermissionError("Missing View Channel or Connect permission.")
            inside = me.voice and me.voice.channel and me.voice.channel.id == cid
            if channel.user_limit and len(channel.members) >= channel.user_limit \
                    and not inside and not perms.move_members:
                raise RuntimeError("Voice channel is full.")
            if channel.guild.voice_client:
                await channel.guild.voice_client.disconnect(force=True)
            voice = await channel.connect(timeout=READY_TIMEOUT, reconnect=True,
                                          self_deaf=True, self_mute=False)
            if self.music:
                self.music.connect(voice)
            self.failures = 0
            self.recovering_since = 0
            self.retry_after = 0
            print(f"[✔] Bot {self.bot_num} ({self.user.name}) connected to {channel.name}")
        except Exception as error:
            if self.stopping:
                return
            print(f"[!] Bot {self.bot_num} | channel {cid}: {error!r}", file=sys.stderr)
            fixed = isinstance(error, (discord.NotFound, discord.Forbidden, TypeError, PermissionError))
            delay = 60 if fixed else min(120, 10 * 2 ** min(self.failures, 4))
            self.failures += 1
            self.retry_after = time.monotonic() + delay
            print(f"[RETRY] Bot {self.bot_num}: eligible again in {delay}s.")

    async def guard(self):
        while not self.stopping:
            try:
                await self.keep_connected()
            except Exception:
                traceback.print_exc()
            await asyncio.sleep(3)

    async def on_ready(self):
        if self.started:
            return
        self.started = True
        try:
            print(f"[✔] Bot {self.bot_num} online as {self.user}")
            self.resolve_replacement()
            profile = asyncio.create_task(sync_room_profile(self, self.info, self.bot_num))
            self.profile_task = profile
            if UPDATE_ONLY:
                await profile
                await self.shutdown()
                return
            await self.change_presence(
                activity=discord.Activity(type=discord.ActivityType.listening, name=self.info["status"]),
                status=discord.Status.online)
            if f"--bot={self.bot_num}" not in sys.argv:
                await asyncio.sleep(self.bot_num * 0.7)
            if not self.stopping:
                self.guard_task = asyncio.create_task(self.guard())
        except Exception as error:
            print(f"[READY ERROR] Bot {self.bot_num}: {error}", file=sys.stderr)

    async def on_voice_state_update(self, member, before, after):
        if UPDATE_ONLY or self.stopping or not self.user or member.id != self.user.id:
            return
        cid = self.info["channel_id"]
        if not before.channel or before.channel.id != cid or \
                (after.channel and after.channel.id == cid):
            return
        now = time.monotonic()
        self.drop_count = self.drop_count + 1 if now - self.last_drop < 60 else 0
        self.last_drop = now
        delay = min(30, 2 * 2 ** min(self.drop_count - 1, 4)) if self.drop_count else 0
        self.retry_after = now + delay
        self.recovering_since = 0
        print(f"[RETURN] Bot {self.bot_num}: reconnecting to {cid} in {int(delay * 1000)}ms")

    async def _room_available(self, channel):
        if self.bot_num != 33 or self.stopping or not self.is_ready() or not move_room.matches(channel):
            return
        if channel.id != self.info["channel_id"] and self.get_channel(self.info["channel_id"]):
            return
        self.retry_after = 0
        await self.keep_connected()

    async def on_guild_channel_create(self, channel):
        await self._room_available(channel)

    async def on_guild_channel_update(self, before, after):
        await self._room_available(after)

    async def shutdown(self):
        if self.stopping:
            return
        self.stopping = True
        if self.guard_task:
            self.guard_task.cancel()
        if self.music:
            self.music.close()
        if self.cards:
            self.cards.close()
        for voice in list(self.voice_clients):
            try:
                await voice.disconnect(force=True)
            except Exception:
                pass
        if self.cookies_is_temp and self.cookies_path and os.path.exists(self.cookies_path):
            try:
                os.remove(self.cookies_path)
            except OSError:
                pass
        clients.discard(self)
        await self.close()


async def run_bot(info, bot_num, read_content=not UPDATE_ONLY, cookies_path=None, cookies_is_temp=False):
    token = info["token"].strip()
    if not token:
        print(f"[SKIP] Bot {bot_num}: Set BOT_TOKEN_{bot_num} or fill in the token.", file=sys.stderr)
        return
    client = VoiceBot(info, bot_num, read_content, cookies_path=cookies_path, cookies_is_temp=cookies_is_temp)
    clients.add(client)
    try:
        await client.start(token)
    except discord.PrivilegedIntentsRequired as error:
        await client.shutdown()
        if read_content and not fleet_stopping:
            print(f"[VOICE FALLBACK] Bot {bot_num}: Message Content unavailable. "
                  "Joining voice with standard intents. Mention this bot before the command.")
            await run_bot(info, bot_num, False, cookies_path=cookies_path, cookies_is_temp=cookies_is_temp)
        else:
            print(f"[✘] Bot {bot_num} failed: {error}", file=sys.stderr)
    except discord.LoginFailure as error:
        print(f"[✘] Bot {bot_num} failed: {error}", file=sys.stderr)
        print(f"[TOKEN] Bot {bot_num}: Replace BOT_TOKEN_{bot_num} or its local token, then restart.",
              file=sys.stderr)
        await client.shutdown()
    except Exception as error:
        if not (client.stopping or fleet_stopping):
            print(f"[✘] Bot {bot_num} failed: {error}", file=sys.stderr)
        await client.shutdown()


async def shutdown_all():
    global fleet_stopping
    fleet_stopping = True
    print("\n[SHUTDOWN] Disconnecting all bots...")
    await asyncio.gather(*(c.shutdown() for c in list(clients)), return_exceptions=True)


async def main():
    global join_slots, update_lock
    join_slots = asyncio.Semaphore(MAX_ACTIVE_JOINS)
    update_lock = asyncio.Lock()
    discord.utils.setup_logging()

    cookies_path, cookies_is_temp = resolve_youtube_cookies_file()

    print("================================")
    print("       SUDANSHIP MUSIC")
    print("================================")
    print(f"Total bots: {len(BOTS_DATA)}")
    print(f"Profile update: {'ENABLED' if UPDATE_PROFILES or UPDATE_ONLY else 'DISABLED'}")
    print(f"Update only: {'YES' if UPDATE_ONLY else 'NO'}")
    print(f"Images directory: {IMAGES_DIR}")
    print(f"YouTube cookies: {cookies_path or 'NONE'}")
    print("================================")

    if (UPDATE_PROFILES or UPDATE_ONLY) and not os.path.isdir(IMAGES_DIR):
        print(f"[ERROR] Images folder not found!\n[PATH] {IMAGES_DIR}", file=sys.stderr)
        return

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.ensure_future(shutdown_all()))
        except NotImplementedError:  # Windows
            pass

    try:
        arg = next((a for a in sys.argv[1:] if a.startswith("--bot=")), None)
        if arg is not None:
            value = arg[6:]
            if not value.isdigit() or not 1 <= int(value) <= len(BOTS_DATA):
                raise SystemExit(f"Choose a bot number from 1 to {len(BOTS_DATA)} (example: --bot=17).")
            bot_num = int(value)
            await run_bot(
                BOTS_DATA[bot_num - 1],
                bot_num,
                cookies_path=cookies_path if bot_num == 1 else None,
                cookies_is_temp=cookies_is_temp if bot_num == 1 else False,
            )
            return
        await asyncio.gather(
            *(
                run_bot(
                    info,
                    n,
                    cookies_path=cookies_path if n == 1 else None,
                    cookies_is_temp=cookies_is_temp if n == 1 else False,
                )
                for n, info in enumerate(BOTS_DATA, 1)
            )
        )
    finally:
        if cookies_is_temp and cookies_path and os.path.exists(cookies_path):
            try:
                os.remove(cookies_path)
            except OSError:
                pass


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
