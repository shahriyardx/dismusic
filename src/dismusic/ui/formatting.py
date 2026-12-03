"""Text formatting shared by the panels."""

from __future__ import annotations

import discord

from ..lavalink import Track

#: Accent colour of every panel (Discord blurple).
ACCENT = discord.Colour(0x5865F2)
#: Tracks per queue page.
PAGE_SIZE = 10


def format_duration(milliseconds: int) -> str:
    """Format a duration as ``m:ss`` or ``h:mm:ss``."""
    minutes, seconds = divmod(milliseconds // 1000, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def escape(text: str, limit: int = 100) -> str:
    """Escape markdown and cap length, so track metadata can't break the layout."""
    text = text if len(text) <= limit else text[: limit - 1] + "…"
    return discord.utils.escape_markdown(text)


def track_link(track: Track) -> str:
    title = escape(track.title)
    return f"[{title}]({track.uri})" if track.uri else title


def track_length(track: Track) -> str:
    return "LIVE" if track.is_stream else format_duration(track.length)
