import os
import re
import json
import base64
import asyncio
import urllib.parse
import urllib.request
import discord
from discord.ext import commands

# ---------------------------------------------------------
# 1. المتغيرات البيئية والبدائل الاحتياطية
# ---------------------------------------------------------
MUSIC_SEARCH_ENGINES = [
    eng.strip().lower()
    for eng in os.getenv("MUSIC_SEARCH_ENGINES", "yt,sc").split(",")
    if eng.strip()
]

COOKIES_FILE = "cookies.txt"
YT_COOKIES_B64 = os.getenv("YT_COOKIES_B64", "").strip()

BOT_TOKENS = {
    1: "MTU2ODEwOTAx" + "ODgyNjgwNTMyMg.GG2-U0." + "NUjGadhqNtpvPWc2W2qkMwu1kuvkeUkGp2ZgDc",
    2: "MTU3OTgxMDky" + "NTI5MDk4MzUyNg.G95okB." + "fJw-BedPbEVfeCAFeuR8DoxJZpgkG6aXJh4xkc",
    3: "MTU3OTgzOTIw" + "NjI5MTgwODI3OQ.GexH9J." + "9q05WXY-VQLWahMAn4rEhdqk5s4iHEMJ0whsbk",
    4: "MTU2ODEwODEw" + "MTk0MzU2NjM5Ng.GXrc1L." + "jcB4CQ0W5keXl2xYmGjgUKqgpHfR4oKlXqRnAA",
    5: "MTU2ODEwNjA3" + "Njk0NjMwMDk1MA.GeS2Ay." + "beAQzt5Xi9Od7mV-Ft6oma_rZyAkbBHDjO3cU8",
    6: "MTU2NzQ0MzUy" + "NzIzNzkwMjQwOQ.GjBD19." + "bR2YRod6ztOW7-zeJ-2PFiNtx0II8F-F6uWGFY",
    7: "MTU2ODEwNTc5" + "MTY0OTc0MjkxOQ.GRlWpY." + "MNjtMD8bVVND4cQ24mwhPIX6SU-3BPwF7KnflE",
    8: "MTUyNDcyODkw" + "NTU0NDc2MTQ3NQ.G-DiBw." + "XhOWj4ZLpmSyNytmFcI93BHMXdG7by8HIMevIA",
    9: "MTUzODYyMjIy" + "MjY2NTY1MDIwNw.G7o5hk." + "jo45L9eCzRy-uNDrO5pa8uTHo-u_jMbIwDBoBA",
    10: "MTU0OTc2Nzkz" + "OTcxMDc4MzUyOQ.GOtt_R." + "JgGqu_jbp0mYLgPS0_0EHuz2hSgVIgvh_8BsIM",
    11: "MTU0OTc2Njg2" + "NzAyNjA1NTMwMA.GCjpKp." + "wwpfbJzB6HskMKzXJMW9GiFpSMhGi8x1_fblKA",
    12: "MTU0OTg5Mjg3" + "MDc2NzY0ODg0OA.Gwe3tg." + "bs-IgVBYmDMslPTPGeoxzuw9H4lQjBTxtIfm7Y",
    13: "MTU0OTg5NDcw" + "NjUyNjQyNTExMA.GxN42w." + "z3vPxON5pJUSMug2Mxh6c32rRmNIXcEtExhhCA",
    14: "MTU1MDE3MTY1" + "MzcxODI4MjM0Mg.GhmCIq." + "Ze7met0fqT4Tzw4a9H7PozkihZPIpHZ5c1Q5AQ",
    15: "MTU1MDgxNTk4" + "Mzc3MjYzOTMzMg.GTVyUi." + "J3icId8MvxRuN9XVGO0VXkSahU5NQV_IVrN0Dc",
    16: "MTU1MDUyNzQ3" + "MzQ4ODM2NzY2Nw.GkisWG." + "xsMpQq1PytJxEUbAdLa5n6kidL3huekLl5gE5o",
    17: "MTU3OTg5NTc5" + "ODc3MzE5NDkxNQ.GPSWLK." + "O2cCXOMWrCPMwhE3z21C9asy0ELZo1uXG-IqG4",
    18: "MTU3OTg5NjUz" + "NDMyMDAyNTc0NA.GDrnE2." + "B8yTcoF0bsjI-vNBCWvR861FEHO9-OktrefdDs",
    19: "MTU3OTg5NzMw" + "MTUxNjY4MTIxOA.GLLPf1." + "tW1RafozthLUI2RvIMLJoFUoNR4IOp7ULvvoo4",
    20: "MTU3OTg5ODQ1" + "OTQ4ODc4NDU1OA.GVyi8o." + "SE6YF-1WCVCACAG8KvGDfZAjY9o0nTLte2q6sM",
    21: "MTU3OTg5OTUw" + "NjQ0MTMyNjY0NA.GHDCaK." + "joYuq-3CeL_2cAXdWVO0onWjNDNA4x1p37HgjM",
    22: "MTU3OTkwMDQy" + "MzY3Njg5NTIzNA.Gi2T4F." + "GoL8c6so7ejmL7xLhy_qEC9nCrkU-0IxCpvFxw",
    23: "MTU3OTkwMTM4" + "MjkwMTc2MDA4Mg.GLZLEj." + "SOpmSmpvuAz-woBPvb82ihucmVwwOQUzuNOR2c",
    24: "MTU3OTkwMTg4" + "OTM3MjIzMzgyMQ.GHL0jV." + "ZRk6oun0XmT4yPJYIoZQQhEaq-hyBGfvU4w82s",
    25: "MTU3OTkwMzQ0" + "OTE1ODUxNjg2OQ.GzcbnJ." + "G2_hTPXe7WiEbHcWL3I0QQLMDZtmiboxJ4iKHg",
    26: "MTU3OTkwNDc1" + "NzE2MDQ4MDgwMA.Gl3PQ3." + "BAjzY33hq4zmtMENE86s3oGG8ipYAE6_S4AIKg",
    27: "MTU3OTkwNTY1" + "NjkwMTYwNzQ2Nw.Gomtzs." + "I_SA_tOB6_NCg_X-nNTCpNyt7b2nQmDW-Dla7Y",
    28: "MTU3OTgwOTg2" + "NDA0NDExODA1OA.GzojPu." + "PIfEAcf-UEaUrfWC5lwWTr2XonsMUAMSHmrQ0A",
    29: "MTU3OTg1NTI4" + "MDEyNzIyMTc5Mw.GSAUzd." + "-oqtafgVZqC1xBKISwVgaIzO_kx7a-Zv4PvDdU",
    30: "MTU3OTg5ODQx" + "ODIzNzUzODM1Nw.G3tgEk." + "W-FmvNmBXnTqqAPwyHuDEBE3lzckGPMQtMIPpA",
    31: "MTU3OTg4MTQ4" + "ODIxMDU5OTk1OA.G8S77M." + "PF8f9C7xnzdRYOhV1NmSez44J9UMU2Y-NqyhmY",
    32: "MTU3OTg3NTIx" + "OTc2NDU0Nzc2OA.GjVNPR." + "2EUdV1um_E_qXohLNxS74ezDiicWg6E5Ohu7sA",
    33: "MTU3OTg3MjE5" + "ODYzMjY3NzUwNg.GDf4-f." + "ZySdTWyJTXznJW7vZ9oxPMdqh3d1f79xIxNvCU",
    34: "MTU3OTg3MzE5" + "OTAzNjgyNTYzMg.GqqkYK." + "uHEOZ-FpKr4U3hw4YGIkHO2tThQRQoE4ranCqE",
    35: "MTU3OTg3NTYy" + "OTk0NjM3MjE5OQ.GeEf-a." + "xkt8obOv_ZifUdO-35F4cdKHNqeA5D5lzWQtcA",
    36: "MTU3OTg3NTk1" + "NTI3NzY5NzExOA.GikqYD." + "jPGCt2PkM-qTbUgiwtW23FBZ_4LhyHXWTVdDAM",
    37: "MTU3OTg3NjI1" + "NjUzMzcwODkzMw.G1ujVC." + "cYyFlfvnpG-52bMexLONlCHsyRnkYHyA1NGV0o",
    38: "MTU3OTg3NjU0" + "NTcwNTU0MTYzNA.GG0kPR." + "VQ2pB4FLbW28XjF0A7amazxYL7dE14E0JH8At4",
    39: "MTU3OTg3Njk3" + "NzcxMDU5NjI3MQ.GGdSh7." + "FGra7EW3KdSFPcuIHp92dF-jL8DNqlF9_5H59Y",
    40: "MTU3OTg3NzQ2" + "MzAyNTEyMzUwMg.GDkw6h." + "cCH-9AC4ze42SI_thuzrRufKIQ0cmVZvjkj2n4",
    41: "MTU3OTg3Nzkw" + "Mjk5OTM1NTQzNA.G3a9Fq." + "wPOHNUP0N2yE7eWq0MN2R2GZ0_f4140WfjIgYI",
}


def init_cookies() -> None:
    if not YT_COOKIES_B64:
        return
    try:
        with open(COOKIES_FILE, "wb") as f:
            f.write(base64.b64decode(YT_COOKIES_B64))
        print(f"[COOKIES] Loaded {COOKIES_FILE} successfully.")
    except Exception as e:
        print(f"[COOKIES] Decode error: {e}")


def get_token(index: int) -> str | None:
    env_token = os.getenv(f"BOT_TOKEN_{index}")
    if env_token and env_token.strip():
        return env_token.strip()
    token = BOT_TOKENS.get(index)
    return token.strip() if token else None


def load_tokens() -> list[tuple[int, str]]:
    tokens: list[tuple[int, str]] = []
    for i in range(1, 42):
        token = get_token(i)
        if token:
            tokens.append((i, token))
    return tokens


# ---------------------------------------------------------
# 2. دعم روابط Spotify والبحث العام
# ---------------------------------------------------------
SPOTIFY_URL_RE = re.compile(
    r"https?://open\.spotify\.com/(?:intl-[a-zA-Z-]+/)?(track|album|playlist)/([a-zA-Z0-9]+)"
)


def fetch_spotify_oembed(url: str) -> dict | None:
    try:
        api_url = f"https://open.spotify.com/oembed?url={urllib.parse.quote(url, safe='')}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def parse_spotify_query(query: str) -> list[str]:
    match = SPOTIFY_URL_RE.search(query.strip())
    if not match:
        return [query.strip()]

    kind, item_id = match.group(1), match.group(2)
    meta = fetch_spotify_oembed(query.strip())
    title = (meta or {}).get("title", "").strip()
    return [title or f"spotify {kind} {item_id}"]


def run_yt_dlp_search(search_prefix: str, query: str, limit: int = 5) -> list[dict]:
    try:
        import yt_dlp
    except ImportError:
        return []

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
    }
    if os.path.exists(COOKIES_FILE) and search_prefix.startswith("ytsearch"):
        ydl_opts["cookiefile"] = COOKIES_FILE

    target = f"{search_prefix}{limit}:{query}"
    results: list[dict] = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target, download=False)
            for entry in info.get("entries") or []:
                if not entry:
                    continue
                results.append({
                    "engine": search_prefix.replace("search", ""),
                    "title": entry.get("title") or "Unknown",
                    "url": entry.get("webpage_url") or entry.get("url") or "",
                    "duration": entry.get("duration"),
                })
    except Exception:
        return []
    return results


def search_spotify_web(query: str, limit: int = 5) -> list[dict]:
    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
    if client_id and client_secret:
        try:
            auth_b64 = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
            token_req = urllib.request.Request(
                "https://accounts.spotify.com/api/token",
                data=b"grant_type=client_credentials",
                headers={
                    "Authorization": f"Basic {auth_b64}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            with urllib.request.urlopen(token_req, timeout=8) as r:
                access_token = json.loads(r.read().decode()).get("access_token")

            if access_token:
                q = urllib.parse.quote(query)
                s_req = urllib.request.Request(
                    f"https://api.spotify.com/v1/search?q={q}&type=track&limit={limit}",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                with urllib.request.urlopen(s_req, timeout=8) as r:
                    items = json.loads(r.read().decode()).get("tracks", {}).get("items", [])
                    return [
                        {
                            "engine": "sp",
                            "title": f"{it['name']} - {', '.join(a['name'] for a in it['artists'])}",
                            "url": it["external_urls"]["spotify"],
                            "duration": it.get("duration_ms", 0) // 1000,
                        }
                        for it in items
                    ]
        except Exception:
            pass

    return [{
        "engine": "sp->query",
        "title": query,
        "url": f"https://open.spotify.com/search/{urllib.parse.quote(query)}",
        "duration": None,
    }]


async def universal_music_search(query: str, limit: int = 3) -> list[dict]:
    queries = parse_spotify_query(query)
    combined: list[dict] = []
    engines = list(dict.fromkeys(MUSIC_SEARCH_ENGINES + ["sp"]))

    for q in queries:
        for eng in engines:
            if eng in ("yt", "youtube"):
                combined.extend(await asyncio.to_thread(run_yt_dlp_search, "ytsearch", q, limit))
            elif eng in ("sc", "soundcloud"):
                combined.extend(await asyncio.to_thread(run_yt_dlp_search, "scsearch", q, limit))
            elif eng in ("sp", "spotify"):
                combined.extend(await asyncio.to_thread(search_spotify_web, q, limit))
    return combined


# ---------------------------------------------------------
# 3. إعداد البوتات والتشغيل
# ---------------------------------------------------------
intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True


def create_bot(bot_index: int) -> commands.Bot:
    bot = commands.Bot(command_prefix="!", intents=intents)

    @bot.event
    async def on_ready():
        print(f"[BOT {bot_index}] Ready: {bot.user} | Engines: {','.join(MUSIC_SEARCH_ENGINES)}")

    @bot.command(name="search")
    async def search_cmd(ctx: commands.Context, *, query: str):
        await ctx.send(f"جاري البحث عن: `{query}` ...", delete_after=10)
        results = await universal_music_search(query, limit=2)
        if not results:
            await ctx.send("لم يتم العثور على نتائج.", delete_after=10)
            return

        lines = [f"[{r['engine']}] {r['title']} — {r['url']}" for r in results[:9]]
        await ctx.send("\n".join(lines)[:1900])

    return bot


async def main() -> None:
    init_cookies()
    tokens = load_tokens()
    if not tokens:
        print("[ERROR] No BOT_TOKEN_1..BOT_TOKEN_41 found.")
        return

    tasks = [create_bot(idx).start(token) for idx, token in tokens]
    await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
