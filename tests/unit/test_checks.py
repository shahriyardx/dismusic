from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import discord
import pytest

from dismusic import (
    BotMissingVoicePermissions,
    MustBeSameChannel,
    NotConnectedToVoice,
    NothingIsPlaying,
    Player,
    PlayerNotConnected,
    VoiceChannelFull,
)
from dismusic.commands import requires_player, requires_playing, requires_voice

ALL_VOICE = discord.Permissions(view_channel=True, connect=True, speak=True)


def voice_channel(*, perms=ALL_VOICE, limit: int = 0, members: int = 1) -> Any:
    channel = MagicMock(spec=discord.VoiceChannel)
    channel.permissions_for.return_value = perms
    channel.user_limit = limit
    channel.members = [object()] * members
    channel.mention = "#music"
    return channel


def player_in(channel: Any, *, playing: bool = True) -> Any:
    player = MagicMock(spec=Player)
    player.channel = channel
    player.playing = playing
    return player


def interaction(user_channel: Any = None, voice_client: Any = None) -> Any:
    voice = SimpleNamespace(channel=user_channel) if user_channel else None
    return SimpleNamespace(
        user=SimpleNamespace(voice=voice),
        guild=SimpleNamespace(voice_client=voice_client, me=object()),
    )


def run(decorator: Any, inter: Any) -> None:
    """Run a check decorator's predicates in discord.py's order."""

    async def command(interaction: Any) -> None: ...

    for predicate in decorator(command).__discord_app_commands_checks__:
        predicate(inter)


def test_requires_voice_user_not_in_voice() -> None:
    with pytest.raises(NotConnectedToVoice):
        run(requires_voice(), interaction())


def test_requires_voice_missing_permissions() -> None:
    perms = discord.Permissions(view_channel=True, connect=True)
    with pytest.raises(BotMissingVoicePermissions) as info:
        run(requires_voice(), interaction(voice_channel(perms=perms)))
    assert info.value.missing == ["speak"]
    assert "Speak" in str(info.value)


def test_requires_voice_full_channel() -> None:
    with pytest.raises(VoiceChannelFull):
        run(requires_voice(), interaction(voice_channel(limit=2, members=2)))


def test_requires_voice_full_channel_ok_with_move_members() -> None:
    perms = ALL_VOICE | discord.Permissions(move_members=True)
    run(requires_voice(), interaction(voice_channel(perms=perms, limit=2, members=2)))


def test_requires_voice_bot_busy_elsewhere() -> None:
    mine, other = voice_channel(), voice_channel()
    with pytest.raises(MustBeSameChannel, match="#music"):
        run(requires_voice(), interaction(mine, player_in(other)))


def test_requires_voice_already_together_skips_permission_check() -> None:
    channel = voice_channel(perms=discord.Permissions.none())
    run(requires_voice(), interaction(channel, player_in(channel)))


def test_requires_player() -> None:
    channel = voice_channel()
    with pytest.raises(PlayerNotConnected):
        run(requires_player(), interaction(channel))
    with pytest.raises(MustBeSameChannel):
        run(requires_player(), interaction(channel, player_in(voice_channel())))
    run(requires_player(), interaction(channel, player_in(channel)))


def test_requires_playing_reports_channel_errors_first() -> None:
    idle_elsewhere = player_in(voice_channel(), playing=False)
    with pytest.raises(NotConnectedToVoice):
        run(requires_playing(), interaction(None, idle_elsewhere))
    with pytest.raises(MustBeSameChannel):
        run(requires_playing(), interaction(voice_channel(), idle_elsewhere))


def test_requires_playing() -> None:
    channel = voice_channel()
    with pytest.raises(NothingIsPlaying):
        run(requires_playing(), interaction(channel, player_in(channel, playing=False)))
    run(requires_playing(), interaction(channel, player_in(channel)))
