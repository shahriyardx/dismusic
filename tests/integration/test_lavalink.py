"""Runs against a real Lavalink v4 server.

Start one with ``docker compose -f lavalink/compose.yml up -d``; tests are skipped if
``LAVALINK_URI`` (default ``http://localhost:2333``) isn't reachable. Voice playback needs a real
Discord gateway, so this covers everything up to it: auth, sessions, search, players, resume.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import aiohttp
import pytest

from dismusic import PRESETS, Filter, LavalinkError, Node, Pool
from dismusic.playback.filters import combine

pytestmark = pytest.mark.integration

URI = os.getenv("LAVALINK_URI", "http://localhost:2333")
PASSWORD = os.getenv("LAVALINK_PASSWORD", "youshallnotpass")
RICKROLL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def fake_client() -> Any:
    return SimpleNamespace(user=SimpleNamespace(id=1234567890), dispatch=lambda *a: None)


@pytest.fixture(scope="module", autouse=True)
def require_lavalink() -> None:
    async def probe() -> bool:
        try:
            async with (
                aiohttp.ClientSession() as session,
                session.get(f"{URI}/version", headers={"Authorization": PASSWORD}) as resp,
            ):
                return resp.status == 200
        except aiohttp.ClientError:
            return False

    if not asyncio.run(probe()):
        pytest.skip(f"Lavalink not reachable at {URI}")


@pytest.fixture
async def node() -> AsyncIterator[Node]:
    node = Node(uri=URI, password=PASSWORD)
    await node.connect(fake_client())
    yield node
    await node.close()


async def test_wrong_password_is_rejected() -> None:
    with pytest.raises(aiohttp.WSServerHandshakeError):
        await Node(uri=URI, password="wrong").connect(fake_client())


async def test_session_established(node: Node) -> None:
    assert node.available and node.session_id
    players = await node.request("GET", f"/v4/sessions/{node.session_id}/players")
    assert players == []


@pytest.mark.parametrize(
    ("query", "source", "load_type"),
    [
        ("never gonna give you up", "youtube", "search"),
        ("daft punk", "youtube_music", "search"),
        (RICKROLL, "youtube", "track"),
    ],
)
async def test_search(node: Node, query: str, source: Any, load_type: str) -> None:
    pool = Pool(fake_client(), [node])
    result = await pool.search(query, source)
    assert result.load_type == load_type
    track = result.tracks[0]
    assert track.encoded and track.title and track.length > 0


async def test_load_playlist(node: Node) -> None:
    result = await node.load_tracks(
        "https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI"
    )
    assert result.load_type == "playlist"
    assert result.playlist_name and len(result.tracks) > 1


async def test_empty_search(node: Node) -> None:
    assert (await node.load_tracks("ytsearch:")).load_type in ("empty", "error")


async def test_player_lifecycle(node: Node) -> None:
    track = (await node.load_tracks(RICKROLL)).tracks[0]
    path = f"/v4/sessions/{node.session_id}/players/42"

    await node.update_player(42, {"volume": 55, "paused": True})
    await node.update_player(42, {"track": {"encoded": track.encoded}, "paused": True})
    state = await node.request("GET", path)
    assert state["volume"] == 55 and state["paused"] is True
    assert state["track"]["info"]["identifier"] == "dQw4w9WgXcQ"

    await node.update_player(42, {"track": {"encoded": None}})
    assert (await node.request("GET", path))["track"] is None

    await node.destroy_player(42)
    with pytest.raises(LavalinkError) as info:
        await node.request("GET", path)
    assert info.value.status == 404


async def test_invalid_track_is_a_lavalink_error(node: Node) -> None:
    with pytest.raises(LavalinkError) as info:
        await node.update_player(1, {"track": {"encoded": "not-a-track"}})
    assert info.value.status is not None and info.value.status >= 400


async def test_websocket_drop_resumes_session_and_keeps_players(node: Node) -> None:
    await node.update_player(7, {"volume": 30})
    session = node.session_id

    assert node._ws is not None
    await node._ws.close()  # simulate a network drop
    for _ in range(100):
        if node.available and node._ws is not None and not node._ws.closed:
            break
        await asyncio.sleep(0.1)

    assert node.available and node.session_id == session
    state = await node.request("GET", f"/v4/sessions/{session}/players/7")
    assert state["volume"] == 30
    await node.destroy_player(7)


@pytest.mark.parametrize("preset", sorted(PRESETS))
async def test_preset_accepted_by_lavalink(node: Node, preset: str) -> None:
    payload = combine([PRESETS[preset]])
    await node.update_player(50, {"filters": payload})
    state = await node.request("GET", f"/v4/sessions/{node.session_id}/players/50")
    for key in payload:
        assert state["filters"].get(key), f"{preset}: Lavalink dropped {key!r}"
    await node.destroy_player(50)


async def test_all_presets_stacked_and_cleared(node: Node) -> None:
    extras = [Filter.speed(1.3), Filter.pitch(0.9), Filter.volume(0.8)]
    await node.update_player(51, {"filters": combine([*PRESETS.values(), *extras])})
    path = f"/v4/sessions/{node.session_id}/players/51"
    assert len((await node.request("GET", path))["filters"]) >= 9

    await node.update_player(51, {"filters": {}})
    assert (await node.request("GET", path))["filters"] == {}
    await node.destroy_player(51)


async def test_lavalink_echoes_play_id_in_user_data(node: Node) -> None:
    track = (await node.load_tracks(RICKROLL)).tracks[0]
    await node.update_player(
        60, {"track": {"encoded": track.encoded, "userData": {"dismusic": 7}}, "paused": True}
    )
    state = await node.request("GET", f"/v4/sessions/{node.session_id}/players/60")
    assert state["track"]["userData"] == {"dismusic": 7}
    await node.destroy_player(60)
