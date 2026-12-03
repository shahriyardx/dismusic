"""Components V2 panels: layout, controls, permissions, pagination and the shared message."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from factories import make_track, track_payload

from dismusic import PRESETS, Filter, LoopMode, Music, Track
from dismusic.ui import FilterPanel, PanelManager, PlayerPanel, QueuePanel

ALL_COMMANDS = Music.COMMAND_NAMES


def manager(enabled=ALL_COMMANDS, presets=PRESETS) -> PanelManager:
    return PanelManager(enabled_commands=enabled, filter_presets=presets)


def texts(view: discord.ui.LayoutView) -> str:
    return "\n".join(
        item.content for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay)
    )


def buttons(view: discord.ui.LayoutView) -> dict[str, discord.ui.Button[Any]]:
    return {
        str(item.label or item.emoji): item
        for item in view.walk_children()
        if isinstance(item, discord.ui.Button)
    }


def assert_within_discord_limits(view: discord.ui.LayoutView) -> None:
    view.to_components()  # serializes without error
    assert view.content_length() <= 4000
    assert view.total_children_count <= 40


def selects(view: discord.ui.LayoutView) -> list[Any]:
    return [item for item in view.walk_children() if isinstance(item, discord.ui.Select)]


def user(user_id: int = 1) -> Any:
    return SimpleNamespace(id=user_id)


def interaction(player: Any = None, user_channel: Any = None, user_id: int = 1) -> Any:
    voice = SimpleNamespace(channel=user_channel) if user_channel is not None else None
    return SimpleNamespace(
        guild=SimpleNamespace(voice_client=player),
        user=SimpleNamespace(id=user_id, voice=voice),
        client=SimpleNamespace(dispatch=MagicMock()),
        response=SimpleNamespace(
            send_message=AsyncMock(),
            defer=AsyncMock(),
            edit_message=AsyncMock(),
            is_done=lambda: False,
        ),
        followup=SimpleNamespace(send=AsyncMock()),
        edit_original_response=AsyncMock(),
    )


# ----- controls --------------------------------------------------------------


def test_controls_follow_registered_commands() -> None:
    assert manager().controls == {"pause", "skip", "queue", "filters"}
    assert manager(ALL_COMMANDS - {"skip", "filter"}).controls == {"pause", "queue"}
    assert "pause" not in manager(ALL_COMMANDS - {"resume"}).controls  # needs both


# ----- shared player -----------------------------------------------------------


async def test_player_panel_playing(env) -> None:
    await env.player.enqueue([make_track("a"), make_track("b")])
    view = PlayerPanel(manager(), env.player)
    assert_within_discord_limits(view)
    content = texts(view)
    assert "Now playing in <#55>" in content and "Song" in content and "0:00 / 3:00" in content
    assert "Loop off" in content and "Filters none" in content
    assert set(buttons(view)) == {"Pause", "Skip", "Queue (1)", "Filters"}


async def test_player_panel_artwork_and_live_stream(env) -> None:
    payload = track_payload("live")
    payload["info"] |= {"artworkUrl": "https://img.example/a.png", "isStream": True}
    await env.player.enqueue([Track.from_payload(payload)])
    view = PlayerPanel(manager(), env.player)
    assert any(isinstance(i, discord.ui.Thumbnail) for i in view.walk_children())
    assert "/ LIVE" in texts(view)


async def test_player_panel_paused_idle_and_ended(env) -> None:
    await env.player.enqueue([make_track("a")])
    await env.player.pause()
    paused = PlayerPanel(manager(), env.player)
    assert "Paused" in texts(paused) and "Resume" in buttons(paused)

    await env.player.stop()
    idle = PlayerPanel(manager(), env.player)
    assert "Nothing playing" in texts(idle)
    assert buttons(idle)["Pause"].disabled and buttons(idle)["Skip"].disabled

    ended = PlayerPanel(manager(), env.player, ended=True)
    assert "session ended" in texts(ended) and not buttons(ended)


async def test_up_next_honours_track_loop(env) -> None:
    await env.player.enqueue([make_track("a"), make_track("b")])
    env.player.queue.loop = LoopMode.TRACK
    assert "Up next**\nSong · Artist" in texts(PlayerPanel(manager(), env.player))


async def test_long_metadata_is_escaped_and_capped(env) -> None:
    payload = track_payload("x", title="*" * 500)
    await env.player.enqueue([Track.from_payload(payload)])
    view = PlayerPanel(manager(), env.player)
    assert_within_discord_limits(view)
    assert "\\*" in texts(view)


# ----- permissions -----------------------------------------------------------


async def test_controls_require_the_players_channel_and_session(env) -> None:
    await env.player.enqueue([make_track("a")])
    view = PlayerPanel(manager(), env.player)

    assert await view.interaction_check(interaction(env.player, env.player.channel))

    elsewhere = interaction(env.player, user_channel=object())
    assert not await view.interaction_check(elsewhere)
    assert "Join <#55>" in elsewhere.response.send_message.call_args.args[0]

    replaced = interaction(player=object(), user_channel=env.player.channel)
    assert not await view.interaction_check(replaced)
    assert "ended" in replaced.response.send_message.call_args.args[0]


async def test_pause_and_skip_buttons_drive_the_player(env) -> None:
    await env.player.enqueue([make_track("a"), make_track("b")])
    view = PlayerPanel(manager(), env.player)
    inter = interaction(env.player, env.player.channel)

    await buttons(view)["Pause"].callback(inter)
    assert env.player.paused
    inter.client.dispatch.assert_called_with("dismusic_player_pause", env.player)

    await buttons(view)["Skip"].callback(inter)
    assert env.player.current.identifier == "b"


# ----- private queue ---------------------------------------------------------


async def test_queue_panel_pages_and_owner(env) -> None:
    await env.player.enqueue([make_track(str(i)) for i in range(24)])
    view = QueuePanel(manager(), env.player, owner=user())
    assert_within_discord_limits(view)
    assert "`1` **Song**" in texts(view) and "Page 1/3 · 23 tracks" in texts(view)

    inter = interaction(env.player, env.player.channel)
    await buttons(view)["▶️"].callback(inter)
    assert "`11` **Song**" in texts(view) and buttons(view)["◀️"].disabled is False
    inter.response.edit_message.assert_awaited()

    stranger = interaction(user_id=2)
    assert not await view.interaction_check(stranger)
    assert await view.interaction_check(interaction(user_id=1))


async def test_queue_panel_empty_and_back_link(env) -> None:
    mgr = manager()
    mgr._messages[env.player.guild.id] = fake_message(1, jump_url="https://discord.com/x")
    view = QueuePanel(mgr, env.player, owner=user())
    assert "The queue is empty." in texts(view)
    assert buttons(view)["Back to player"].url == "https://discord.com/x"


# ----- private filters -------------------------------------------------------


async def test_filter_panel_add_remove_clear(env) -> None:
    await env.player.enqueue([make_track("a")])
    view = FilterPanel(manager(), env.player)
    assert_within_discord_limits(view)
    found = selects(view)
    assert len(found) == 1 and len(found[0].options) == 23

    inter = interaction(env.player, env.player.channel)
    await found[0]._action(inter, "nightcore")
    assert list(env.player.filters) == ["nightcore"]
    inter.edit_original_response.assert_awaited()
    assert "Active · **nightcore**" in texts(view)

    found = selects(view)
    assert len(found) == 2  # add + remove
    await found[1]._action(inter, "nightcore")
    assert env.player.filters == {}

    await env.player.add_filter(PRESETS["8d"])
    view = FilterPanel(manager(), env.player)
    await buttons(view)["Clear all"].callback(inter)
    assert env.player.filters == {}


async def test_filter_panel_caps_options_at_25(env) -> None:
    many = {f"x{i}": Filter(f"x{i}", "d", {}) for i in range(30)}
    view = FilterPanel(manager(presets=many), env.player)
    select = selects(view)[0]
    assert len(select.options) == 25
    assert "Showing 25 of 30" in texts(view)


async def test_filter_removed_from_registry_while_open(env) -> None:
    presets = dict(PRESETS)
    view = FilterPanel(manager(presets=presets), env.player)
    presets.pop("soft")
    inter = interaction(env.player, env.player.channel)
    select = selects(view)[0]
    await select._action(inter, "soft")
    assert "no longer exists" in inter.response.send_message.call_args.args[0]


# ----- shared message lifecycle ----------------------------------------------


def fake_message(message_id: int = 1, *, jump_url: str | None = None) -> Any:
    url = jump_url or f"u{message_id}"
    return SimpleNamespace(id=message_id, jump_url=url, edit=AsyncMock(), delete=AsyncMock())


async def test_refresh_posts_once_then_edits_coalesced(env) -> None:
    mgr = manager()
    mgr.refresh_delay = 0.01
    message = fake_message()
    env.player.announce_channel = SimpleNamespace(send=AsyncMock(return_value=message))
    await env.player.enqueue([make_track("a")])

    mgr.refresh(env.player)
    await asyncio.sleep(0.05)
    env.player.announce_channel.send.assert_awaited_once()

    for _ in range(5):
        mgr.refresh(env.player)
    await asyncio.sleep(0.05)
    assert message.edit.await_count == 1  # five changes, one edit


async def test_adopt_replaces_previous_message(env) -> None:
    mgr = manager()
    old, new = fake_message(1), fake_message(2)
    await mgr.adopt(env.player, old, PlayerPanel(mgr, env.player))
    await mgr.adopt(env.player, new, PlayerPanel(mgr, env.player))
    old.delete.assert_awaited_once()
    assert mgr.panel_url(env.player) == "u2"


async def test_end_shows_ended_card_and_forgets(env) -> None:
    mgr = manager()
    message = fake_message()
    await mgr.adopt(env.player, message, PlayerPanel(mgr, env.player))
    await mgr.end(env.player)
    view = message.edit.call_args.kwargs["view"]
    assert "session ended" in texts(view)
    assert mgr.panel_url(env.player) is None


async def test_deleted_panel_is_forgotten(env) -> None:
    mgr = manager()
    message = fake_message()
    message.edit.side_effect = discord.NotFound(MagicMock(status=404), "gone")
    await mgr.adopt(env.player, message, PlayerPanel(mgr, env.player))
    mgr.refresh(env.player, delay=0)
    await asyncio.sleep(0.01)
    assert mgr.panel_url(env.player) is None


@pytest.mark.parametrize("ended", [True, False])
async def test_no_refresh_after_session_ends(env, ended: bool) -> None:
    mgr = manager()
    env.player.announce_channel = SimpleNamespace(send=AsyncMock(return_value=fake_message()))
    await env.player.enqueue([make_track("a")])
    if ended:
        await env.player.disconnect()
    mgr.refresh(env.player, delay=0)
    await asyncio.sleep(0.01)
    assert env.player.announce_channel.send.await_count == (0 if ended else 1)


async def test_interaction_message_is_adopted_as_channel_message(env) -> None:
    mgr = manager()
    partial = fake_message(9)
    message = MagicMock(spec=discord.InteractionMessage)
    message.id = 9
    message.channel = SimpleNamespace(get_partial_message=lambda message_id: partial)
    await mgr.adopt(env.player, message, PlayerPanel(mgr, env.player))
    assert mgr._messages[env.player.guild.id] is partial  # edits won't expire with the token


async def test_cancelled_refresh_does_not_unregister_newer_one(env) -> None:
    mgr = manager()
    mgr.refresh_delay = 10
    env.player.announce_channel = SimpleNamespace(send=AsyncMock(return_value=fake_message()))
    await env.player.enqueue([make_track("a")])
    mgr.refresh(env.player)
    await mgr.end(env.player)  # cancels the pending refresh
    mgr.refresh(env.player)  # a newer one, scheduled before the old task finishes
    newer = mgr._pending[env.player.guild.id]
    await asyncio.sleep(0)  # let the cancelled task's done-callback run
    assert mgr._pending.get(env.player.guild.id) is newer
    newer.cancel()
