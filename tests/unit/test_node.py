"""Node tests against an in-process fake Lavalink v4 server."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from factories import track_payload

from dismusic.lavalink import LavalinkError, Node

PASSWORD = "youshallnotpass"


class FakeLavalink:
    def __init__(self) -> None:
        self.handshakes: list[dict[str, str]] = []
        self.requests: list[tuple[str, str, Any]] = []
        self.sockets: list[web.WebSocketResponse] = []
        self.app = web.Application()
        self.app.router.add_get("/v4/websocket", self.websocket)
        self.app.router.add_get("/v4/loadtracks", self.loadtracks)
        self.app.router.add_route("*", "/v4/sessions/{tail:.*}", self.sessions)

    def _authorized(self, request: web.Request) -> bool:
        return request.headers.get("Authorization") == PASSWORD

    async def websocket(self, request: web.Request) -> web.StreamResponse:
        if not self._authorized(request):
            raise web.HTTPUnauthorized()
        self.handshakes.append(dict(request.headers))
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.sockets.append(ws)
        resumed = request.headers.get("Session-Id") == "session-1"
        # Real Lavalink can race a stats op ahead of ready.
        await ws.send_json({"op": "stats", "players": 0})
        await ws.send_json({"op": "ready", "resumed": resumed, "sessionId": "session-1"})
        async for _ in ws:
            pass
        return ws

    async def loadtracks(self, request: web.Request) -> web.Response:
        identifier = request.query["identifier"]
        self.requests.append(("GET", request.path, identifier))
        if identifier == "ytsearch:nothing":
            return web.json_response({"loadType": "empty", "data": None})
        return web.json_response({"loadType": "search", "data": [track_payload("a")]})

    async def sessions(self, request: web.Request) -> web.Response:
        body = await request.json() if request.can_read_body else None
        self.requests.append((request.method, request.path, body))
        if "missing" in request.path:
            return web.json_response(
                {"status": 404, "error": "Not Found", "message": "Session not found"}, status=404
            )
        if request.method == "DELETE":
            return web.Response(status=204)
        return web.json_response(body or {})


@pytest.fixture
async def lavalink() -> AsyncIterator[tuple[FakeLavalink, str]]:
    fake = FakeLavalink()
    server = TestServer(fake.app)
    await server.start_server()
    yield fake, str(server.make_url("")).rstrip("/")
    await server.close()


def fake_client() -> Any:
    return SimpleNamespace(user=SimpleNamespace(id=1234), dispatch=lambda *a: None)


async def test_connect_sends_identity_and_enables_resuming(lavalink: tuple[FakeLavalink, str]):
    fake, uri = lavalink
    node = Node(uri=uri, password=PASSWORD)
    await node.connect(fake_client())
    try:
        assert node.available and node.session_id == "session-1"
        headers = fake.handshakes[0]
        assert headers["User-Id"] == "1234"
        assert headers["Client-Name"].startswith("dismusic/")
        assert ("PATCH", "/v4/sessions/session-1", {"resuming": True, "timeout": 60}) in (
            fake.requests
        )
    finally:
        await node.close()


async def test_bad_password_fails_fast(lavalink: tuple[FakeLavalink, str]):
    _, uri = lavalink
    node = Node(uri=uri, password="wrong")
    with pytest.raises(Exception):  # noqa: B017 - aiohttp handshake error
        await node.connect(fake_client())


async def test_connect_requires_logged_in_client(lavalink: tuple[FakeLavalink, str]):
    _, uri = lavalink
    with pytest.raises(RuntimeError):
        await Node(uri=uri, password=PASSWORD).connect(SimpleNamespace(user=None))  # type: ignore[arg-type]


async def test_load_tracks_and_errors(lavalink: tuple[FakeLavalink, str]):
    _fake, uri = lavalink
    node = Node(uri=uri, password=PASSWORD)
    await node.connect(fake_client())
    try:
        result = await node.load_tracks("ytsearch:anything")
        assert result.load_type == "search" and result.tracks[0].identifier == "a"
        assert (await node.load_tracks("ytsearch:nothing")).tracks == []

        node.session_id = "missing"
        with pytest.raises(LavalinkError, match="Session not found") as info:
            await node.update_player(1, {"paused": True})
        assert info.value.status == 404
    finally:
        await node.close()


async def test_request_after_close_raises_lavalink_error(lavalink: tuple[FakeLavalink, str]):
    _, uri = lavalink
    node = Node(uri=uri, password=PASSWORD)
    await node.connect(fake_client())
    await node.close()
    with pytest.raises(LavalinkError):
        await node.load_tracks("ytsearch:x")


async def test_reconnects_and_resumes_session(lavalink: tuple[FakeLavalink, str]):
    fake, uri = lavalink
    node = Node(uri=uri, password=PASSWORD)
    await node.connect(fake_client())
    try:
        await fake.sockets[0].close()
        for _ in range(100):
            if len(fake.handshakes) == 2 and node.available:
                break
            await asyncio.sleep(0.05)
        assert len(fake.handshakes) == 2
        assert fake.handshakes[1]["Session-Id"] == "session-1"
        assert node.available
    finally:
        await node.close()


async def test_routes_events_to_players(lavalink: tuple[FakeLavalink, str]):
    fake, uri = lavalink
    node = Node(uri=uri, password=PASSWORD)
    await node.connect(fake_client())
    seen: list[Any] = []
    player = SimpleNamespace(
        _update_state=lambda state: seen.append(("state", state)),
        _on_event=lambda data: asyncio.sleep(0, result=seen.append(("event", data["type"]))),
    )
    node.players[42] = player  # type: ignore[assignment]
    try:
        ws = fake.sockets[0]
        await ws.send_json({"op": "playerUpdate", "guildId": "42", "state": {"position": 5}})
        await ws.send_json({"op": "event", "type": "TrackStartEvent", "guildId": "42"})
        await ws.send_json({"op": "event", "type": "TrackStartEvent", "guildId": "999"})
        await ws.send_json({"op": "stats", "players": 1})
        for _ in range(50):
            if len(seen) == 2:
                break
            await asyncio.sleep(0.02)
        assert seen == [("state", {"position": 5}), ("event", "TrackStartEvent")]
    finally:
        await node.close()


async def test_retry_waits_for_lavalink_to_come_up() -> None:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    node = Node(uri=f"http://127.0.0.1:{port}", password=PASSWORD)
    await node.connect(fake_client(), retry=True)  # nothing listening yet: must not raise
    assert not node.available

    fake = FakeLavalink()
    server = TestServer(fake.app, port=port)
    await server.start_server()
    try:
        for _ in range(60):
            if node.available:
                break
            await asyncio.sleep(0.1)
        assert node.available and node.session_id == "session-1"
    finally:
        await node.close()
        await server.close()


async def test_retry_still_raises_on_bad_password(lavalink: tuple[FakeLavalink, str]):
    import aiohttp

    _, uri = lavalink
    with pytest.raises(aiohttp.WSServerHandshakeError):
        await Node(uri=uri, password="wrong").connect(fake_client(), retry=True)


async def test_player_requests_need_a_session() -> None:
    with pytest.raises(LavalinkError, match="no session"):
        await Node(uri="http://localhost:1", password="x").update_player(1, {})
