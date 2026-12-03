"""Composable slash-command checks for music commands.

Each check raises a :class:`~dismusic.errors.MusicCheckFailure` subclass with a user-facing
message. They run before the command body, so commands can assume their preconditions::

    @app_commands.command()
    @requires_playing()
    async def skip(self, interaction): ...
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import discord
from discord import app_commands

from ..errors import (
    BotMissingVoicePermissions,
    MustBeSameChannel,
    NotConnectedToVoice,
    NothingIsPlaying,
    PlayerNotConnected,
    VoiceChannelFull,
)
from ..playback import Player

T = TypeVar("T")

VoiceChannel = discord.VoiceChannel | discord.StageChannel

# ----- helpers (usable from command bodies too) ----------------------------


def user_voice_channel(interaction: discord.Interaction) -> VoiceChannel | None:
    voice = getattr(interaction.user, "voice", None)
    return voice.channel if voice else None


def require_user_voice_channel(interaction: discord.Interaction) -> VoiceChannel:
    channel = user_voice_channel(interaction)
    if channel is None:
        raise NotConnectedToVoice("Join a voice channel first.")
    return channel


def get_player(interaction: discord.Interaction) -> Player:
    """Return this guild's player, or raise ``PlayerNotConnected``."""
    voice_client = interaction.guild.voice_client if interaction.guild else None
    if not isinstance(voice_client, Player):
        raise PlayerNotConnected("I'm not in a voice channel. Use /play or /join first.")
    return voice_client


def ensure_bot_can_join(channel: VoiceChannel) -> None:
    """Raise if the bot can't connect and be heard in ``channel``."""
    me = channel.guild.me
    perms = channel.permissions_for(me)

    needed = ["view_channel", "connect"]
    if isinstance(channel, discord.VoiceChannel):
        needed.append("speak")  # stage speakers are granted on join, see Player.connect
    missing = [name for name in needed if not getattr(perms, name)]
    if missing:
        raise BotMissingVoicePermissions(missing)

    limit = channel.user_limit
    if limit and len(channel.members) >= limit and not perms.move_members:
        raise VoiceChannelFull("Your voice channel is full.")


def _check(predicate: Callable[[discord.Interaction], object]) -> Callable[[T], T]:
    def run(interaction: discord.Interaction) -> bool:
        predicate(interaction)
        return True

    return app_commands.check(run)


# ----- decorators ----------------------------------------------------------


def requires_voice() -> Callable[[T], T]:
    """User is in voice, and the bot is either already with them or able to join them."""

    def predicate(interaction: discord.Interaction) -> None:
        channel = require_user_voice_channel(interaction)
        voice_client = interaction.guild.voice_client if interaction.guild else None
        if voice_client is None:
            ensure_bot_can_join(channel)
        elif voice_client.channel != channel:
            current = getattr(voice_client.channel, "mention", "another channel")
            raise MustBeSameChannel(f"I'm already playing in {current}.")

    return _check(predicate)


def requires_player() -> Callable[[T], T]:
    """A player exists and the user is in its voice channel."""

    def predicate(interaction: discord.Interaction) -> None:
        channel = require_user_voice_channel(interaction)
        player = get_player(interaction)
        if player.channel != channel:
            raise MustBeSameChannel(f"Join {player.channel.mention} to control playback.")

    return _check(predicate)


def requires_playing() -> Callable[[T], T]:
    """Like :func:`requires_player`, and a track is currently loaded."""

    def predicate(interaction: discord.Interaction) -> None:
        if not get_player(interaction).playing:
            raise NothingIsPlaying("Nothing is playing right now.")

    # Checks run in the order they're applied (innermost first), so channel errors win.
    return lambda func: _check(predicate)(requires_player()(func))
