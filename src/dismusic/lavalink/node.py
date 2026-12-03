"""Minimal Lavalink v4 client: one websocket for events, REST for everything else."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

import aiohttp
import discord

from .._version import __version__
from ..errors import LavalinkError
from .models import LoadResult

if TYPE_CHECKING:
    from ..playback.player import Player

log = logging.getLogger(__name__)


class Node:
    """A connection to one Lavalink v4 server.

    ``uri`` is the HTTP base, e.g. ``http://localhost:2333``; the websocket URL is derived from it.
    """

    def __init__(
        self, *, uri: str, password: str, identifier: str | None = None, resume_timeout: int = 60
    ) -> None:
        self.uri = uri.rstrip("/")
        self.password = password
        self.identifier = identifier or self.uri
        self.resume_timeout = resume_timeout

        self.players: dict[int, Player] = {}
        #: Lavalink session ID from the last ``ready`` op.
        self.session_id: str | None = None
        #: Whether the websocket is connected and requests can be made.
        self.available = False

        self._client: discord.Client | None = None
        self._http: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._listener: asyncio.Task[None] | None = None
        self._closing = False

    def __repr__(self) -> str:
        return f"<Node {self.identifier!r} available={self.available} players={len(self.players)}>"

    # ----- lifecycle ------------------------------------------------------

    async def connect(self, client: discord.Client) -> None:
        """Open the websocket. Raises if the first connection fails (bad URI, bad password)."""
        if client.user is None:
            raise RuntimeError("Connect Lavalink nodes after login, e.g. in setup_hook().")
        self._client = client
        self._closing = False
        self._http = aiohttp.ClientSession(headers={"Authorization": self.password})
        try:
            await self._open()
        except BaseException:
            await self._http.close()
            raise
        self._listener = asyncio.create_task(self._listen(), name=f"lavalink:{self.identifier}")

    async def close(self) -> None:
        self._closing = True
        self.available = False
        if self._listener:
            self._listener.cancel()
        if self._ws:
            await self._ws.close()
        if self._http:
            await self._http.close()

    async def _open(self) -> None:
        assert self._http is not None and self._client is not None and self._client.user
        headers = {"User-Id": str(self._client.user.id), "Client-Name": f"dismusic/{__version__}"}
        if self.session_id:
            headers["Session-Id"] = self.session_id

        if self._ws and not self._ws.closed:
            await self._ws.close()
        ws_url = self.uri.replace("http", "ws", 1) + "/v4/websocket"
        self._ws = await self._http.ws_connect(ws_url, headers=headers, heartbeat=30)

        ready = await self._wait_for_ready()

        self.session_id = ready["sessionId"]
        self.available = True
        log.info("Lavalink node %s ready (resumed=%s)", self.identifier, ready["resumed"])

        # Let Lavalink keep our players alive across short websocket drops.
        await self.request(
            "PATCH",
            f"/v4/sessions/{self.session_id}",
            json={"resuming": True, "timeout": self.resume_timeout},
        )
        if not ready["resumed"]:
            # A fresh session has no players; push ours back.
            for player in list(self.players.values()):
                try:
                    await player._resync()
                except LavalinkError:
                    log.exception("Failed to restore player for guild %s", player.guild.id)

    async def _wait_for_ready(self) -> dict[str, Any]:
        """Return the ``ready`` op. Lavalink may send ``stats`` first, so skip anything else."""
        assert self._ws is not None
        async with asyncio.timeout(10):
            while True:
                message = await self._ws.receive()
                if message.type is not aiohttp.WSMsgType.TEXT:
                    raise LavalinkError(f"Lavalink closed the websocket ({message.type.name})")
                data: dict[str, Any] = message.json()
                if data.get("op") == "ready":
                    return data
                log.debug("Ignoring %r op received before ready", data.get("op"))

    async def _listen(self) -> None:
        backoff = 1
        while not self._closing:
            assert self._ws is not None
            async for message in self._ws:
                if message.type is aiohttp.WSMsgType.TEXT:
                    try:
                        await self._handle(message.json())
                    except Exception:
                        log.exception("Error handling Lavalink message")

            if self._closing:
                return
            self.available = False
            log.warning("Lavalink node %s disconnected; reconnecting", self.identifier)

            while not self._closing:
                await asyncio.sleep(backoff)
                try:
                    await self._open()
                    backoff = 1
                    break
                except Exception as error:  # keep retrying whatever went wrong
                    backoff = min(backoff * 2, 60)
                    log.warning("Reconnect to %s failed: %s", self.identifier, error)

    async def _handle(self, data: dict[str, Any]) -> None:
        op = data.get("op")
        if op not in ("playerUpdate", "event"):
            return  # stats: not needed for player selection by player count

        player = self.players.get(int(data["guildId"]))
        if player is None:
            return
        if op == "playerUpdate":
            player._update_state(data["state"])
        else:
            await player._on_event(data)

    # ----- REST -----------------------------------------------------------

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> Any:
        if self._http is None or self._http.closed:
            raise LavalinkError("Node is not connected")
        try:
            async with self._http.request(
                method, self.uri + path, json=json, params=params, timeout=aiohttp.ClientTimeout(15)
            ) as resp:
                data = None if resp.status == 204 else await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as error:
            raise LavalinkError(f"Request to Lavalink failed: {error!r}") from error

        if resp.status >= 400:
            message = data.get("message") if isinstance(data, dict) else None
            raise LavalinkError(message or f"HTTP {resp.status}", resp.status)
        return data

    async def load_tracks(self, identifier: str) -> LoadResult:
        data = await self.request("GET", "/v4/loadtracks", params={"identifier": identifier})
        return LoadResult.from_payload(data)

    async def update_player(self, guild_id: int, payload: dict[str, Any]) -> None:
        await self.request(
            "PATCH", f"/v4/sessions/{self.session_id}/players/{guild_id}", json=payload
        )

    async def destroy_player(self, guild_id: int) -> None:
        await self.request("DELETE", f"/v4/sessions/{self.session_id}/players/{guild_id}")
