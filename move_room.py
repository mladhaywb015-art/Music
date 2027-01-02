import re
import unicodedata

import discord


def matches(channel):
    """Only follow a recreated voice room inside the original server and category."""
    if not isinstance(channel, discord.VoiceChannel):
        return False
    name = re.sub(r"[\s_-]+", " ", unicodedata.normalize("NFKC", channel.name).strip())
    return (channel.guild.id == 1443679367132877033
            and channel.category_id == 1579828654681358408
            and name == "امر تحرك")


def find_replacement(channels):
    candidates = [c for c in channels if matches(c)]
    return candidates[0] if len(candidates) == 1 else None
