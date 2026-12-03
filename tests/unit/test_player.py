"""Player tests with a fake node and fake discord.py objects."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from factories import end_event, make_track, track_payload

from dismusic import LavalinkError, LoopMode, NothingIsPlaying


async def test_enqueue_plays_then_advances_and_stops(env) -> None:
    a, b = make_track("a"), make_track("b")
    assert await env.player.enqueue([a, b]) == 2
    await env.player._on_event(end_event(a, "finished"))
    assert env.player.current == b
    await env.player._on_event(end_event(b, "finished"))
    assert env.player.current is None
    assert env.node.played == ["enc-a", "enc-b", None]


async def test_concurrent_enqueue_does_not_replace(env) -> None:
    a, b = make_track("a"), make_track("b")
    await asyncio.gather(env.player.enqueue([a]), env.player.enqueue([b]))
    assert env.node.played == ["enc-a"]
    assert list(env.player.queue) == [b]


async def test_track_loop_repeats_but_never_a_failed_track(env) -> None:
    a, b = make_track("a"), make_track("b")
    env.player.queue.loop = LoopMode.TRACK
    await env.player.enqueue([a, b])
    await env.player._on_event(end_event(a, "finished"))
    assert env.player.current == a
    await env.player._on_event(end_event(a, "loadFailed"))
    assert env.player.current == b


@pytest.mark.parametrize("reason", ["stopped", "replaced", "cleanup"])
async def test_non_advancing_end_reasons(env, reason) -> None:
    a, b = make_track("a"), make_track("b")
    await env.player.enqueue([a, b])
    await env.player._on_event(end_event(a, reason))
    assert env.player.current == a


async def test_stale_track_end_is_ignored(env) -> None:
    a, b, c = make_track("a"), make_track("b"), make_track("c")
    await env.player.enqueue([a, b, c])
    await env.player.skip()  # a -> b, then a's late "finished" arrives
    await env.player._on_event(end_event(a, "finished"))
    assert env.player.current == b


async def test_skip_with_nothing_playing_raises(env) -> None:
    with pytest.raises(NothingIsPlaying):
        await env.player.skip()


async def test_stuck_track_moves_on(env) -> None:
    a, b = make_track("a"), make_track("b")
    await env.player.enqueue([a, b])
    await env.player._on_event({"type": "TrackStuckEvent", "track": track_payload("a")})
    assert env.player.current == b
    assert "dismusic_track_stuck" in [e[0] for e in env.events]


async def test_failed_play_does_not_leave_player_busy(env) -> None:
    env.node.fail = True
    with pytest.raises(LavalinkError):
        await env.player.enqueue([make_track("a")])
    assert not env.player.playing


async def test_stop_clears_queue_and_stays_connected(env) -> None:
    await env.player.enqueue([make_track("a"), make_track("b")])
    await env.player.stop()
    assert not env.player.playing and not env.player.queue
    assert env.node.played[-1] is None and env.node.destroyed == []


async def test_voice_sent_once_both_halves_arrive(env) -> None:
    await env.player.on_voice_server_update({"token": "t", "endpoint": "e", "guild_id": "1"})
    assert env.node.updates == []
    await env.player.on_voice_state_update({"channel_id": "55", "session_id": "s"})
    assert env.node.updates[-1] == {
        "voice": {"token": "t", "endpoint": "e", "sessionId": "s", "channelId": "55"}
    }
    assert env.player.connected


async def test_null_endpoint_is_ignored(env) -> None:
    await env.player.on_voice_state_update({"channel_id": "55", "session_id": "s"})
    await env.player.on_voice_server_update({"token": "t", "endpoint": None, "guild_id": "1"})
    assert env.node.updates == []


async def test_kick_tears_down_exactly_once(env) -> None:
    await env.player.enqueue([make_track("a")])
    await env.player.on_voice_state_update({"channel_id": None, "session_id": "s"})
    await env.player.disconnect()
    assert env.node.destroyed == [1] and 1 not in env.node.players
    assert [e[0] for e in env.events].count("dismusic_player_stop") == 1
    assert not env.player.playing


async def test_idle_timer_follows_playback_and_listeners(env) -> None:
    env.player.refresh_idle_timer()
    assert env.player._idle_task is not None  # nothing playing
    await env.player.enqueue([make_track("a")])
    assert env.player._idle_task is None
    env.player.channel.members = [SimpleNamespace(bot=True)]  # only bots left
    env.player.refresh_idle_timer()
    assert env.player._idle_task is not None


async def test_idle_timeout_disconnects(env) -> None:
    env.player.idle_timeout = 0
    env.player.refresh_idle_timer()
    await asyncio.sleep(0.05)
    assert env.node.destroyed == [1]


async def test_position_is_estimated_clamped_and_frozen_when_paused(env) -> None:
    track = make_track("a")
    await env.player.enqueue([track])
    env.player._update_state({"position": 179_999, "time": 0, "connected": True, "ping": 1})
    await asyncio.sleep(0.01)
    assert env.player.position == track.length
    await env.player.pause()
    frozen = env.player.position
    await asyncio.sleep(0.01)
    assert env.player.position == frozen


async def test_filters_stack_replace_remove_and_clear(env) -> None:
    from dismusic import PRESETS, Filter

    await env.player.add_filter(PRESETS["nightcore"])
    await env.player.add_filter(PRESETS["8d"])
    await env.player.add_filter(Filter.speed(1.5))
    assert list(env.player.filters) == ["nightcore", "8d", "speed"]
    assert env.node.updates[-1]["filters"]["timescale"] == {"speed": 1.5, "pitch": 1.25}

    await env.player.add_filter(PRESETS["nightcore"])  # re-adding moves it last, so it wins
    assert list(env.player.filters) == ["8d", "speed", "nightcore"]
    assert env.node.updates[-1]["filters"]["timescale"]["speed"] == 1.2

    assert await env.player.remove_filter("8d")
    assert not await env.player.remove_filter("8d")
    assert "rotation" not in env.node.updates[-1]["filters"]

    await env.player.clear_filters()
    assert env.player.filters == {} and env.node.updates[-1] == {"filters": {}}


async def test_failed_filter_update_keeps_old_filters(env) -> None:
    from dismusic import PRESETS

    await env.player.add_filter(PRESETS["soft"])
    env.node.fail = True
    with pytest.raises(LavalinkError):
        await env.player.add_filter(PRESETS["8d"])
    assert list(env.player.filters) == ["soft"]


async def test_position_accounts_for_speed(env) -> None:
    from dismusic import Filter

    await env.player.enqueue([make_track("a", length=10_000_000)])
    await env.player.add_filter(Filter.speed(2.0))
    env.player._update_state({"position": 0})
    await asyncio.sleep(0.1)
    assert 180 <= env.player.position <= 400  # ~2x the ~100 ms elapsed


def played_event(reason: str, *, play_id: int) -> dict[str, Any]:
    """A TrackEndEvent for track "a" as Lavalink sends it, echoing the userData we played with."""
    payload = track_payload("a") | {"userData": {"dismusic": play_id}}
    return {"type": "TrackEndEvent", "track": payload, "reason": reason}


async def test_duplicate_track_late_end_does_not_double_advance(env) -> None:
    a1, a2, b = make_track("a"), make_track("a"), make_track("b")
    await env.player.enqueue([a1, a2, b])
    first_play = env.node.updates[-1]["track"]["userData"]["dismusic"]
    await env.player.skip()  # now playing the second copy of "a"
    # The first copy's late "finished" must not skip the second copy.
    await env.player._on_event(played_event("finished", play_id=first_play))
    assert env.player.current is a2
    current_play = env.node.updates[-1]["track"]["userData"]["dismusic"]
    await env.player._on_event(played_event("finished", play_id=current_play))
    assert env.player.current is b


async def test_voice_handoff_failure_fails_connect_fast(env) -> None:
    env.node.fail = True
    connecting = asyncio.create_task(env.player.connect(timeout=30, reconnect=True))
    await asyncio.sleep(0)
    await env.player.on_voice_state_update({"channel_id": "55", "session_id": "s"})
    await env.player.on_voice_server_update({"token": "t", "endpoint": "e", "guild_id": "1"})
    with pytest.raises(LavalinkError):
        await asyncio.wait_for(connecting, 1)  # not the 30 s timeout
    assert not env.player.connected
    assert 1 not in env.node.players  # torn down


async def test_stale_command_cannot_touch_a_destroyed_player(env) -> None:
    """Plan #1: /play's search returns after /leave; the old player must send nothing."""
    from dismusic import PlayerNotConnected

    await env.player.disconnect()
    sent = len(env.node.updates)
    with pytest.raises(PlayerNotConnected):
        await env.player.enqueue([make_track("a")])
    for action in (env.player.pause, env.player.skip, env.player.stop, env.player.clear_filters):
        with pytest.raises(PlayerNotConnected):
            await action()
    assert len(env.node.updates) == sent


async def test_rejected_stop_keeps_queue_and_track(env) -> None:
    """Plan #2: local state only changes after Lavalink accepts the stop."""
    a, b = make_track("a"), make_track("b")
    await env.player.enqueue([a, b])
    env.node.fail = True
    with pytest.raises(LavalinkError):
        await env.player.stop()
    assert env.player.current is a and list(env.player.queue) == [b]
    env.node.fail = False
    await env.player.stop()  # retry works
    assert not env.player.playing and not env.player.queue


async def test_rejected_skip_and_enqueue_roll_back(env) -> None:
    a, b, c = make_track("a"), make_track("b"), make_track("c")
    await env.player.enqueue([a, b])
    env.node.fail = True
    with pytest.raises(LavalinkError):
        await env.player.skip()
    assert env.player.current is a and list(env.player.queue) == [b]
    assert await env.player.enqueue([c]) == 1  # already playing: queued without a request
    assert list(env.player.queue) == [b, c]


async def test_rejected_first_play_queues_nothing(env) -> None:
    env.node.fail = True
    with pytest.raises(LavalinkError):
        await env.player.enqueue([make_track("a"), make_track("b")])
    assert not env.player.playing and not env.player.queue


async def test_concurrent_filter_changes_both_apply(env) -> None:
    """Plan #4: two listeners adding different filters at once keep both."""
    from dismusic import PRESETS

    await asyncio.gather(
        env.player.add_filter(PRESETS["8d"]), env.player.add_filter(PRESETS["soft"])
    )
    assert set(env.player.filters) == {"8d", "soft"}
    assert {"rotation", "lowPass"} <= set(env.node.updates[-1]["filters"])


async def test_failed_auto_advance_does_not_show_stale_track(env) -> None:
    a, b = make_track("a"), make_track("b")
    await env.player.enqueue([a, b])
    env.node.fail = True
    await env.player._on_event(end_event(a, "finished"))
    assert env.player.current is None and list(env.player.queue) == [b]


async def test_search_uses_the_players_node(env) -> None:
    """Plan #6: search on the node that will play the result."""
    calls: list[str] = []

    async def load_tracks(identifier: str) -> Any:
        calls.append(identifier)
        return "result"

    env.node.load_tracks = load_tracks
    assert await env.player.search("lofi", "spotify") == "result"
    assert calls == ["spsearch:lofi"]
