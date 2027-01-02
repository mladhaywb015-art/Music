import asyncio
import io
import json
import os
import re
import time

import discord

from .render import join_card, roster_card, load_image

DELETE_AFTER = 2 * 60
ROWS_PER_PAGE = 12
HERE = os.path.dirname(os.path.abspath(__file__))
MUSIC_FILE = os.path.join(HERE, "sudanship-music.png")
STATE_DIR = os.path.join(HERE, "..", "card-state")


class RoomCards:
    def __init__(self, client, room_id):
        self.client, self.room_id = client, room_id
        self.entries, self.serial, self.closed = {}, 0, False
        self.send_lock = asyncio.Lock()
        self.tasks = set()
        self.pending_file = os.path.join(STATE_DIR, f"{room_id}.json")
        self.pending = {}
        try:
            with open(self.pending_file, encoding="utf-8") as f:
                # the JS version stored milliseconds
                self.pending = {k: v / 1000 if v > 1e11 else v for k, v in json.load(f).items()}
        except FileNotFoundError:
            pass
        except Exception as error:
            self.log(error)
        self.listeners = [(self.moved, "on_voice_state_update"), (self.command, "on_message"),
                          (self.clear_entries, "on_ready"), (self.clear_guild, "on_guild_unavailable")]
        for func, name in self.listeners:
            client.add_listener(func, name)
        self.cleaner = asyncio.create_task(self.clean_loop())

    def log(self, error):
        print(f"[CARDS {self.room_id}] {error}")

    def save_pending(self):
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(self.pending_file + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.pending, f)
            os.replace(self.pending_file + ".tmp", self.pending_file)
        except OSError as error:
            self.log(error)

    async def clean_loop(self):
        await self.client.wait_until_ready()
        while not self.closed:
            for mid, at in list(self.pending.items()):
                if at > time.time():
                    continue
                try:
                    room = self.client.get_channel(self.room_id) or \
                        await self.client.fetch_channel(self.room_id)
                    await room.get_partial_message(int(mid)).delete()
                    self.pending.pop(mid, None)
                except discord.NotFound:
                    self.pending.pop(mid, None)
                except Exception as error:
                    self.pending[mid] = time.time() + 60
                    self.log(error)
                self.save_pending()
            await asyncio.sleep(5)

    async def send(self, room, **options):
        if self.closed:
            return
        options.setdefault("allowed_mentions", discord.AllowedMentions.none())
        message = await room.send(**options)
        self.pending[str(message.id)] = time.time() + DELETE_AFTER
        self.save_pending()

    def enqueue(self, job):
        async def run():
            async with self.send_lock:  # FIFO
                if not self.closed:
                    try:
                        await job()
                    except Exception as error:
                        self.log(error)
        task = asyncio.create_task(run())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def avatar_for(self, member):
        try:
            data = await asyncio.wait_for(
                member.display_avatar.replace(format="png", size=512).read(), 5)
            return load_image(data)
        except Exception as error:
            self.log(error)
            return None

    async def moved(self, member, before, after):
        before_id = before.channel.id if before.channel else None
        after_id = after.channel.id if after.channel else None
        if before_id == after_id:
            return
        if before_id == self.room_id:
            self.entries.pop(member.id, None)
        if after_id != self.room_id or member.bot:
            return
        self.serial += 1
        record = {"time": time.time(), "serial": self.serial}
        self.entries[member.id] = record
        room = after.channel

        async def job():
            avatar = await self.avatar_for(member)
            card = await asyncio.to_thread(join_card, member.display_name, record["time"], avatar)
            await self.send(room, content=member.mention,
                            allowed_mentions=discord.AllowedMentions(
                                everyone=False, roles=False, users=[member]),
                            file=discord.File(io.BytesIO(card), "sudanship-join.png"))
        self.enqueue(job)

    def roster(self, room):
        known, unknown = [], []
        for member in room.members:
            if member.bot:
                continue
            record = self.entries.get(member.id)
            if record:
                known.append({"name": member.display_name, **record})
            else:
                unknown.append({"name": member.display_name, "time": None, "position": None})
        known.sort(key=lambda r: r["serial"])
        for i, row in enumerate(known):
            row["position"] = len(unknown) + i + 1
        return unknown + known

    async def command(self, message):
        if not message.guild or message.author.bot:
            return
        name = (message.content or "").strip()
        mention = re.match(r"^<@!?(\d+)>\s*", name)
        if mention:
            if int(mention[1]) != self.client.user.id:
                return
            name = name[mention.end():]
        if name not in ("$تسلسل", "$موسيقى"):
            return
        room = message.guild.get_channel(self.room_id)
        here = message.channel.id == self.room_id
        if isinstance(message.channel, discord.VoiceChannel) and not here:
            return
        voice = getattr(message.author, "voice", None)
        if not room or (not here and not (voice and voice.channel and voice.channel.id == self.room_id)):
            return

        async def job():
            if name == "$موسيقى":
                await self.send(room, file=discord.File(MUSIC_FILE))
                return
            rows = self.roster(room)
            pages = max(1, -(-len(rows) // ROWS_PER_PAGE))
            for page in range(pages):
                part = rows[page * ROWS_PER_PAGE:(page + 1) * ROWS_PER_PAGE]
                data = await asyncio.to_thread(roster_card, room.name, part, page + 1, pages)
                await self.send(room, file=discord.File(io.BytesIO(data), f"sudanship-order-{page + 1}.png"))
        self.enqueue(job)

    async def clear_entries(self):
        self.entries.clear()

    async def clear_guild(self, guild):
        if guild.get_channel(self.room_id):
            self.entries.clear()

    def close(self):
        self.closed = True
        self.cleaner.cancel()
        self.entries.clear()
        for func, name in self.listeners:
            self.client.remove_listener(func, name)
