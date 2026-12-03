"""Fixtures: a real Player wired to a fake Lavalink node and fake discord.py objects."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from dismusic import LavalinkError, Player


class FakeNode:
    def __init__(self) -> None:
        self.players: dict[int, Any] = {}
        self.updates: list[dict[str, Any]] = []
        self.destroyed: list[int] = []
        self.fail = False

    async def update_player(self, guild_id: int, payload: dict[str, Any]) -> None:
        await asyncio.sleep(0)  # yield like a real request would
        if self.fail:
            raise LavalinkError("down")
        self.updates.append(payload)

    async def destroy_player(self, guild_id: int) -> None:
        self.destroyed.append(guild_id)

    @property
    def played(self) -> list[str | None]:
        return [u["track"]["encoded"] for u in self.updates if "track" in u]


@pytest.fixture
async def env() -> AsyncIterator[SimpleNamespace]:
    events: list[tuple[Any, ...]] = []

    async def change_voice_state(**kwargs: Any) -> None:
        pass

    guild = SimpleNamespace(id=1, get_channel=lambda _: None, change_voice_state=change_voice_state)
    channel = SimpleNamespace(
        guild=guild,
        mention="<#55>",
        members=[SimpleNamespace(bot=False)],
        _get_voice_client_key=lambda: (1, "guild_id"),
    )
    client = SimpleNamespace(
        dispatch=lambda *args: events.append(args),
        _connection=SimpleNamespace(_remove_voice_client=lambda _: None),
    )
    node = FakeNode()
    player = Player(client, channel, node=node)  # type: ignore[arg-type]
    player.idle_timeout = 3600
    yield SimpleNamespace(player=player, node=node, events=events)
    if player._idle_task:
        player._idle_task.cancel()
