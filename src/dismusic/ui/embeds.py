"""Embed builders. Pure functions of player/track state."""

from __future__ import annotations

from collections.abc import Sequence

import discord

from ..lavalink import Track
from ..playback import PRESETS, Player

COLOR = discord.Color(0x2F3136)
PAGE_SIZE = 10


def format_duration(milliseconds: int) -> str:
    """Format a duration as ``m:ss`` or ``h:mm:ss``."""
    minutes, seconds = divmod(milliseconds // 1000, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def track_link(track: Track) -> str:
    title = discord.utils.escape_markdown(track.title[:100])
    return f"[{title}]({track.uri})" if track.uri else title


def now_playing_embed(player: Player) -> discord.Embed:
    track = player.current
    if track is None:
        return discord.Embed(description="Nothing is playing.", color=COLOR)

    embed = discord.Embed(title=track.title[:256], url=track.uri, color=COLOR)
    embed.set_author(name=track.author[:256])
    if track.artwork_url:
        embed.set_thumbnail(url=track.artwork_url)

    length = "Live" if track.is_stream else format_duration(track.length)
    embed.add_field(name="Position", value=f"{format_duration(player.position)} / {length}")
    embed.add_field(name="Loop", value=player.queue.loop.value.title())
    embed.add_field(name="Volume", value=f"{player.volume}%")

    if player.filters:
        embed.add_field(name="Filters", value=", ".join(player.filters), inline=False)
    if player.queue:
        embed.add_field(name="Up next", value=track_link(player.queue[0]), inline=False)
    return embed


def queue_embed(tracks: Sequence[Track], page: int) -> discord.Embed:
    """Render one page (0-indexed) of ``tracks``."""
    pages = max(1, -(-len(tracks) // PAGE_SIZE))
    start = page * PAGE_SIZE
    lines = [
        f"`{start + i}.` {track_link(track)} `{format_duration(track.length)}`"
        for i, track in enumerate(tracks[start : start + PAGE_SIZE], start=1)
    ]

    embed = discord.Embed(title="Queue", description="\n".join(lines), color=COLOR)
    total = format_duration(sum(track.length for track in tracks))
    embed.set_footer(text=f"Page {page + 1}/{pages} · {len(tracks)} tracks · {total}")
    return embed


def filters_embed(player: Player) -> discord.Embed:
    """Active filters plus every preset, for ``/filter list``."""
    embed = discord.Embed(title="Filters", color=COLOR)
    active = "\n".join(f"**{f.name}** · {f.description}" for f in player.filters.values())
    embed.add_field(name="Active", value=active or "None", inline=False)
    presets = "\n".join(f"`{f.name}` {f.description}" for f in PRESETS.values())
    embed.add_field(name="Presets", value=presets, inline=False)
    embed.set_footer(text="Stack with /filter add · fine-tune with /filter speed and /filter pitch")
    return embed
