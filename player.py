import asyncio
import io
import re
import time

import discord

from . import audio, online
from .card import card, avatar, fmt
from .catalog import resolve

HELP = ("اكتب `$ش تجربة` أو `$ش اسم المقطع أو القائمة` أو أرفق ملف صوت مع `$ش`.\n"
        "الروابط تبحث عن نسخة متاحة في مكتبة SHIP. الملفات حتى 25 ميجابايت.\n"
        "`$تخطي`  `$مؤقت`  `$كمل`  `$وقف`  `$صوت 70`  `$تكرار`  `$قائمة`  `$حذف 3`  `$الان`")
COMMANDS = ["ش", "مؤقت", "كمل", "تخطي", "وقف", "تكرار", "قائمة", "الان", "الآن", "حذف", "صوت"]
NO_MENTIONS = discord.AllowedMentions.none()


def number(s):
    s = s.strip()
    return int(s) if s.isdecimal() else None  # int() accepts Arabic digits


def report(error):
    print(f"[MUSIC] {type(error).__name__}")


class Music:
    def __init__(self, client, room_id):
        self.client, self.id = client, room_id
        self.queue, self.cooldown, self.tasks = [], {}, set()
        self.voice = None
        self.closed = self.loading = self.paused = self.loop = False
        self.generation, self.volume, self.version = 0, 100, 0
        self.current = self.stream = self.display = self.empty_task = None
        self.resume_at = 0
        self.render_lock = asyncio.Lock()
        client.add_listener(self.on_message, "on_message")
        client.add_listener(self.on_button, "on_interaction")
        client.add_listener(self.occupants, "on_voice_state_update")
        self.timer = asyncio.create_task(self.tick())

    # ---------- helpers ----------
    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def room(self):
        return self.client.get_channel(self.id)

    def inside(self, uid):
        room = self.room()
        return bool(room) and uid in room.voice_states

    async def say(self, content):
        try:
            await self.room().send(content[:1950], allowed_mentions=NO_MENTIONS)
        except Exception as error:
            report(error)

    def position(self):
        if not self.current or "duration" not in self.current:
            return 0
        at = self.stream.offset + self.stream.played if self.stream else self.resume_at
        return min(self.current["duration"], at)

    def buttons(self):
        view = discord.ui.View(timeout=None)
        styles = discord.ButtonStyle
        for name, style in (("كمل" if self.paused else "مؤقت", styles.primary),
                            ("تخطي", styles.secondary),
                            ("تكرار", styles.success if self.loop else styles.secondary),
                            ("قائمة", styles.secondary), ("وقف", styles.danger)):
            view.add_item(discord.ui.Button(label=name, style=style,
                                            custom_id=f"ship:{self.version}:{name}"))
        return view

    async def refresh(self):
        track, sequence = self.current, self.version

        def stale():
            return track is not self.current or sequence != self.version

        async with self.render_lock:
            if not track or not self.stream or stale():
                return
            try:
                if "avatar" not in track:
                    try:
                        track["avatar"] = await avatar(track.get("avatar_url"))
                    except Exception:
                        track["avatar"] = None
                if stale():
                    return
                png = None
                try:
                    png = await card(track, self.position(), self.volume, self.paused, self.loop)
                except Exception as error:
                    report(error)
                if stale():
                    return
                files = [discord.File(io.BytesIO(png), "ship.png")] if png else []
                content = None if png else \
                    f"🎧 {track['title'][:150]} • {fmt(self.position())} / {fmt(track['duration'])}"
                if self.display:
                    sent = await self.display.edit(content=content, view=self.buttons(),
                                                   attachments=files, allowed_mentions=NO_MENTIONS)
                else:
                    sent = await self.room().send(content=content, view=self.buttons(),
                                                  files=files, allowed_mentions=NO_MENTIONS)
                if sequence == self.version:
                    self.display = sent
                else:
                    await sent.edit(view=None)
            except discord.NotFound as error:
                self.display = None
                report(error)
            except Exception as error:
                report(error)

    # ---------- playback ----------
    def release(self):
        old, self.stream = self.stream, None  # after() of the old stream is now ignored
        if old:
            if self.voice and self.voice.source is old:
                self.voice.stop()
            old.cleanup()

    async def _remove_buttons(self, message):
        try:
            await message.edit(view=None)
        except Exception as error:
            report(error)

    def finish(self, repeat=False):
        track, self.current = self.current, None
        self.version += 1
        self.release()
        self.resume_at = 0
        if self.display:
            self.spawn(self._remove_buttons(self.display))
        self.display = None
        if repeat and track:
            self.queue.insert(0, track)
        else:
            self.loop = False
            self.spawn(audio.erase(track))
        self.paused = False
        self.spawn(self.next())

    def stop(self):
        self.generation += 1
        for track in self.queue:
            self.spawn(audio.erase(track))
        self.queue.clear()
        self.finish()

    def fail(self):
        self.spawn(self.say("ما قدرت أشغّل الملف. تأكد من صيغة الصوت."))
        self.finish()

    def start(self, offset=0):
        self.release()
        self.resume_at = offset
        if not self.voice or not self.voice.is_connected():
            return
        run = self.stream = audio.Stream(self.current, self.volume, offset)
        loop = asyncio.get_running_loop()
        self.voice.play(run, after=lambda e: loop.call_soon_threadsafe(self.ended, run, e))
        if self.paused:
            self.voice.pause()

    def ended(self, run, error):
        if self.closed or run is not self.stream:
            return
        if not self.voice or not self.voice.is_connected():
            self.resume_at = self.position()
            self.stream = None  # resumed by connect()
            return
        if error or not run.frames:
            if error:
                report(error)
            self.fail()
        else:
            self.finish(self.loop)

    async def next(self):
        if self.closed or self.current or not self.queue:
            return
        item = self.current = self.queue.pop(0)
        try:
            if not item.get("file"):
                file = await online.fetch_audio(item["url"])
                item.update(file=file, temporary=True)
                if item is not self.current:
                    return await audio.erase(item)
            if not item.get("duration"):
                item.update(await audio.probe(item))
            if item is not self.current:
                return
            self.start()
            await self.refresh()
        except Exception as error:
            if item is not self.current:
                return
            report(error)
            await self.say("تعذرت قراءة المقطع. استخدم ملفًا صوتيًا صالحًا حتى ساعتين.")
            self.finish()

    # ---------- commands ----------
    async def enqueue(self, message, q):
        file = message.attachments[0] if message.attachments else None
        if not q and not file:
            return await self.say(HELP)
        if len(q) > 240:
            return await self.say("اختصر الاسم أو الرابط إلى 240 حرفًا.")
        if self.loading:
            return await self.say("في طلب قيد التجهيز، جرّب بعد لحظات.")
        if len(self.queue) >= 50:
            return await self.say("القائمة ممتلئة.")
        if not self.voice or not self.voice.is_connected() or not self.inside(self.client.user.id):
            return await self.say("انتظر اتصال البوت بالفويس وجرب تاني.")
        self.loading = True
        ticket, author = self.generation, message.author
        try:
            result = {"tracks": [await audio.download(file)]} if file else await resolve(q)
            if ticket != self.generation or self.closed or not self.inside(author.id):
                for t in result["tracks"]:
                    await audio.erase(t)
                return
            if not result["tracks"]:
                found = await online.search(q)
                if ticket != self.generation or self.closed or not self.inside(author.id):
                    return
                if found:
                    result = {"tracks": found}
            chosen = result["tracks"][:50 - len(self.queue)]
            notice = result.get("notice")
            if not chosen:
                return await self.say(notice or "القائمة فاضية.")
            was_playing = bool(self.current)
            for track in chosen:
                self.queue.append({**track, "requester": author.display_name,
                                   "avatar_url": author.display_avatar.replace(format="png", size=128).url})
            self.spawn(self.next())
            if was_playing or len(chosen) > 1 or notice:
                return await self.say(f"أضفت {len(chosen)} للقائمة." + (f"\n{notice}" if notice else ""))
        except Exception as error:
            report(error)
            if ticket == self.generation:
                return await self.say(
                    "ارفع MP3 أو WAV أو M4A أو FLAC أو OGG أو OPUS أو AAC حتى 25 ميجابايت."
                    if file else "تعذّر البحث في المكتبة.")
        finally:
            self.loading = False

    async def command(self, cmd, arg="", message=None):
        if cmd == "ش":
            return await self.enqueue(message, arg)
        if cmd == "وقف":
            self.stop()
            return await self.say("تم إيقاف التشغيل وتفريغ القائمة.")
        if not self.current:
            return await self.say("ما في مقطع شغّال. اكتب $ش تجربة")
        if cmd == "قائمة":
            rows = "\n".join(f"{i}. {t['title'][:30]}" for i, t in enumerate(self.queue, 1))
            return await self.say(f"🎧 {self.current['title'][:60]}\n" + (rows or "ما في مقاطع بالانتظار."))
        if cmd == "حذف":
            n = number(arg)
            if n is None or not 1 <= n <= len(self.queue):
                return await self.say("حدد رقم المقطع من $قائمة")
            await audio.erase(self.queue.pop(n - 1))
            return await self.say("حذفت المقطع من القائمة.")
        if cmd == "تخطي":
            self.finish()
            return await self.say("تم التخطي.")
        if not self.stream:
            return await self.say("المقطع قيد التجهيز.")
        if cmd == "مؤقت":
            self.paused = True
            self.voice.pause()
        if cmd == "كمل":
            self.paused = False
            self.voice.resume()
        if cmd == "تكرار":
            self.loop = not self.loop
        if cmd == "صوت":
            n = number(arg)
            if n is None or not 0 <= n <= 100:
                return await self.say("اختر مستوى من 0 إلى 100.")
            pos = self.position()
            self.volume = n
            if self.current["duration"] - pos > 0.15:
                self.start(pos)
        await self.refresh()

    def limited(self, uid):
        now = time.monotonic()
        if now - self.cooldown.get(uid, -999) < 0.9:
            return True
        self.cooldown[uid] = now
        return False

    async def on_message(self, m):
        if self.closed or m.author.bot or m.channel.id != self.id or not self.inside(m.author.id):
            return
        content = re.sub(rf"^<@!?{self.client.user.id}>\s*", "", m.content.strip())
        if not content.startswith("$"):
            return
        parts = content[1:].split()
        if not parts or parts[0] not in COMMANDS or self.limited(m.author.id):
            return
        try:
            await self.command(parts[0], " ".join(parts[1:]), m)
        except Exception as error:
            report(error)

    async def on_button(self, i):
        custom = (i.data or {}).get("custom_id", "")
        if i.type != discord.InteractionType.component or i.channel_id != self.id \
                or not custom.startswith("ship:"):
            return
        _, v, cmd = custom.split(":")

        async def note(content):
            await i.response.send_message(content, ephemeral=True)

        try:
            if not self.inside(i.user.id):
                return await note("ادخل روم SHIP للتحكم في الصوت.")
            if v != str(self.version) or not self.display or i.message.id != self.display.id:
                return await note("هذه البطاقة انتهت.")
            if self.limited(i.user.id):
                return await note("انتظر لحظة.")
            await i.response.defer()
            if v == str(self.version) and self.inside(i.user.id):
                await self.command(cmd)
        except Exception as error:
            report(error)

    async def _empty_stop(self):
        await asyncio.sleep(30)
        self.stop()

    async def occupants(self, member, before, after):
        before_id = before.channel.id if before.channel else None
        after_id = after.channel.id if after.channel else None
        if self.id not in (before_id, after_id):
            return
        if self.empty_task:
            self.empty_task.cancel()
        room = self.room()
        if not room or not any(not m.bot for m in room.members):
            self.empty_task = asyncio.create_task(self._empty_stop())

    async def tick(self):
        while True:
            await asyncio.sleep(15)
            if self.stream and not self.paused:
                await self.refresh()
            now = time.monotonic()
            self.cooldown = {u: t for u, t in self.cooldown.items() if now - t <= 60}

    def connect(self, voice):
        if self.closed:
            return
        changed = voice is not self.voice
        self.voice = voice
        if changed:
            print(f"[MUSIC] SHIP subscribed {self.id}")
        if self.current and "duration" in self.current and (changed or not self.stream):
            self.start(self.position())

    def close(self):
        self.closed = True
        self.timer.cancel()
        if self.empty_task:
            self.empty_task.cancel()
        self.client.remove_listener(self.on_message, "on_message")
        self.client.remove_listener(self.on_button, "on_interaction")
        self.client.remove_listener(self.occupants, "on_voice_state_update")
        self.stop()
