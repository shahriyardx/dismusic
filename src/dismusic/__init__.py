"""Slash-command music for discord.py, powered by Lavalink v4.

Layers, lowest first:

- :mod:`dismusic.lavalink` - Lavalink v4 protocol client (``Node``, ``Track``).
- :mod:`dismusic.playback` - ``Pool``, per-guild ``Player`` and ``Queue``. No commands.
- :mod:`dismusic.ui` - embeds and views.
- :mod:`dismusic.commands` - the bundled ``Music`` cog.
"""

from __future__ import annotations

from discord.ext import commands

from ._version import __version__
from .commands import Music
from .errors import (
    BotMissingVoicePermissions,
    DismusicError,
    LavalinkError,
    MusicCheckFailure,
    MustBeSameChannel,
    NoNodesAvailable,
    NotConnectedToVoice,
    NothingIsPlaying,
    PlayerNotConnected,
    VoiceChannelFull,
    VoiceConnectionError,
)
from .lavalink import LoadResult, Node, SearchSource, Track
from .playback import PRESETS, Filter, LoopMode, Player, Pool, Queue

__all__ = [
    "PRESETS",
    "BotMissingVoicePermissions",
    "DismusicError",
    "Filter",
    "LavalinkError",
    "LoadResult",
    "LoopMode",
    "Music",
    "MusicCheckFailure",
    "MustBeSameChannel",
    "NoNodesAvailable",
    "Node",
    "NotConnectedToVoice",
    "NothingIsPlaying",
    "Player",
    "PlayerNotConnected",
    "Pool",
    "Queue",
    "SearchSource",
    "Track",
    "VoiceChannelFull",
    "VoiceConnectionError",
    "__version__",
    "setup",
]


async def setup(bot: commands.Bot) -> None:
    """Extension entry point for ``await bot.load_extension("dismusic")``."""
    await bot.add_cog(Music(bot))
