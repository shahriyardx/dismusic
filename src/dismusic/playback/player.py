"""Guild player: a discord.py ``VoiceProtocol`` that hands voice to Lavalink."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, cast

import discord

from ..errors import LavalinkError, NothingIsPlaying, PlayerNotConnected
from ..lavalink import LoadResult, SearchSource, Track, build_identifier
from .filters import Filter, combine, speed_factor
from .queue import Queue

if TYPE_CHECKING:
    from ..lavalink import Node

log = logging.getLogger(__name__)

# Lavalink handles audio, so discord.py's native-voice extras (PyNaCl, davey) aren't needed;
# without this, discord.py warns on startup that voice "will NOT be supported".
discord.VoiceClient.warn_nacl = False
discord.VoiceClient.warn_dave = False


class Player(discord.VoiceProtocol):
    """One per guild. Create it through :meth:`dismusic.Pool.join`, not directly.

    Dispatches ``dismusic_track_start``, ``dismusic_track_end``, ``dismusic_track_exception``,
    ``dismusic_track_stuck`` and ``dismusic_player_stop`` on the bot.
    """

    # Narrower than VoiceProtocol.channel: players only ever join voice or stage channels.
    channel: discord.VoiceChannel | discord.StageChannel  # pyright: ignore[reportIncompatibleVariableOverride]

    #: Seconds to stay connected with nothing playing or nobody listening.
    idle_timeout: float = 300
    #: Most tracks one guild may queue, so a huge playlist can't hog memory. ``None`` = no limit.
    max_queue_size: int | None = 1000

    def __init__(self, client: discord.Client, channel: discord.abc.Connectable, *, node: Node):
        super().__init__(client, channel)
        self.channel = cast(Any, channel)
        self.guild = self.channel.guild
        self.node = node

        #: Upcoming tracks, the current track and the loop mode.
        self.queue = Queue(max_size=self.max_queue_size)
        #: Where the bundled cog announces new tracks. ``None`` disables announcements.
        self.announce_channel: discord.abc.Messageable | None = None
        #: Whether playback is paused.
        self.paused = False
        #: Volume in percent (Lavalink accepts 0-1000).
        self.volume = 100
        #: Active filters by name, in the order they were applied.
        self.filters: dict[str, Filter] = {}
        self._speed = 1.0

        self._position = 0
        self._position_at = time.monotonic()
        self._voice_state: dict[str, str] = {}
        self._voice_server: dict[str, str] = {}
        self._voice_ready = asyncio.Event()
        self._voice_error: LavalinkError | None = None
        # Sent as Lavalink userData and echoed in events, so events for an earlier play of the
        # same track (e.g. a duplicate in the queue) can't be mistaken for the current one.
        self._play_id = 0
        # Serializes every change to playback state, so concurrent commands and Lavalink events
        # apply one at a time and local state only commits after Lavalink accepts a change.
        self._lock = asyncio.Lock()
        self._idle_task: asyncio.Task[None] | None = None
        self._destroyed = False

        node.players[self.guild.id] = self

    def __repr__(self) -> str:
        current = self.current.title if self.current else None
        return f"<Player guild={self.guild.id} current={current!r} queued={len(self.queue)}>"

    @property
    def current(self) -> Track | None:
        return self.queue.current

    @property
    def playing(self) -> bool:
        return self.queue.current is not None

    @property
    def ended(self) -> bool:
        """Whether this player has disconnected for good. Ended players refuse every action."""
        return self._destroyed

    @property
    def connected(self) -> bool:
        return self._voice_ready.is_set() and not self._destroyed and self._voice_error is None

    @property
    def position(self) -> int:
        """Estimated playback position in milliseconds."""
        if self.current is None:
            return 0
        if self.paused:
            return self._position
        elapsed = int((time.monotonic() - self._position_at) * 1000 * self._speed)
        return min(self._position + elapsed, self.current.length)

    def _set_position(self, position: int) -> None:
        self._position = position
        self._position_at = time.monotonic()

    # ----- discord.py VoiceProtocol --------------------------------------

    async def connect(
        self,
        *,
        timeout: float,  # noqa: ASYNC109 - signature fixed by discord.VoiceProtocol
        reconnect: bool,
        self_deaf: bool = False,
        self_mute: bool = False,
    ) -> None:
        await self.guild.change_voice_state(
            channel=self.channel, self_deaf=self_deaf, self_mute=self_mute
        )
        # On timeout discord.py calls disconnect(force=True) for us.
        await asyncio.wait_for(self._voice_ready.wait(), timeout)
        if self._voice_error is not None:
            await self.disconnect(force=True)
            raise self._voice_error
        if isinstance(self.channel, discord.StageChannel):
            await self._become_speaker()
        self.refresh_idle_timer()

    async def _become_speaker(self) -> None:
        """Stage audiences are muted: become a speaker, or at least raise a hand."""
        me = self.guild.me
        try:
            if self.channel.permissions_for(me).mute_members:
                await me.edit(suppress=False)
            else:
                await me.request_to_speak()
        except discord.HTTPException as error:
            log.warning("Could not become a stage speaker in %s: %s", self.channel.id, error)

    async def disconnect(self, *, force: bool = False) -> None:
        """Leave the voice channel and destroy the Lavalink player."""
        try:
            await self.guild.change_voice_state(channel=None)
        except Exception:  # gateway gone (shutdown) or guild left; still clean up locally
            log.debug("change_voice_state failed during disconnect", exc_info=True)
        await self._teardown()

    async def on_voice_state_update(self, data: Any, /) -> None:
        channel_id = data["channel_id"]
        if channel_id is None:  # kicked, channel deleted, or our own disconnect
            await self._teardown()
            return

        channel = self.guild.get_channel(int(channel_id))
        if isinstance(channel, discord.VoiceChannel | discord.StageChannel):
            self.channel = channel  # pyright: ignore[reportIncompatibleVariableOverride] - moved
        self._voice_state = {"sessionId": data["session_id"], "channelId": str(channel_id)}
        await self._send_voice()
        self.refresh_idle_timer()

    async def on_voice_server_update(self, data: Any, /) -> None:
        if data.get("endpoint") is None:  # voice server going away; a new update follows
            return
        self._voice_server = {"token": data["token"], "endpoint": data["endpoint"]}
        await self._send_voice()

    async def _send_voice(self) -> None:
        if self._destroyed or not (self._voice_state and self._voice_server):
            return
        try:
            await self.node.update_player(
                self.guild.id, {"voice": {**self._voice_server, **self._voice_state}}
            )
        except LavalinkError as error:
            if self._voice_ready.is_set():
                raise  # already connected; discord.py logs it
            self._voice_error = error  # fail connect() now instead of after its timeout
        self._voice_ready.set()

    async def _teardown(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        self.queue.clear()
        self.queue.current = None

        if self._idle_task and self._idle_task is not asyncio.current_task():
            self._idle_task.cancel()
        self.node.players.pop(self.guild.id, None)
        # Wait for an in-flight change, so it can't recreate the player on Lavalink after this.
        async with self._lock:
            try:
                await self.node.destroy_player(self.guild.id)
            except LavalinkError as error:
                log.debug("destroy_player failed: %s", error)

        self.cleanup()
        self.client.dispatch("dismusic_player_stop", self)

    # ----- playback -------------------------------------------------------

    async def search(self, query: str, source: SearchSource = "youtube") -> LoadResult:
        """Search on this player's node, which is the node that will have to play the result."""
        return await self.node.load_tracks(build_identifier(query, source))

    async def enqueue(self, tracks: Iterable[Track]) -> int:
        """Queue tracks and start playback if idle. Returns how many were queued.

        If Lavalink rejects the play request, nothing is queued and ``LavalinkError`` is raised.
        """
        tracks = list(tracks)
        async with self._lock:
            self._ensure_alive()
            saved = self.queue.snapshot()
            added = self.queue.add(tracks)
            if not self.playing:
                await self._transition(self.queue.advance, rollback=saved)
            self._changed()
            return added

    async def skip(self) -> Track | None:
        """Skip to the next track (track-loop doesn't apply). Returns the new current track."""
        async with self._lock:
            self._ensure_alive()
            if not self.playing:
                raise NothingIsPlaying("Nothing is playing.")
            return await self._transition(lambda: self.queue.advance(skipping=True))

    async def stop(self) -> None:
        """Stop playback and clear the queue, but stay connected."""

        def clear() -> None:
            self.queue.clear()
            self.queue.current = None

        async with self._lock:
            self._ensure_alive()
            await self._transition(clear)

    async def pause(self) -> None:
        await self._set_paused(True)

    async def resume(self) -> None:
        await self._set_paused(False)

    async def _set_paused(self, paused: bool) -> None:
        async with self._lock:
            self._ensure_alive()
            await self.node.update_player(self.guild.id, {"paused": paused})
            self._set_position(self.position)  # freeze/unfreeze the position estimate
            self.paused = paused
            self._changed()

    async def seek(self, position: int) -> None:
        async with self._lock:
            self._ensure_alive()
            await self.node.update_player(self.guild.id, {"position": position})
            self._set_position(position)
            self._changed()

    async def set_volume(self, volume: int) -> None:
        async with self._lock:
            self._ensure_alive()
            await self.node.update_player(self.guild.id, {"volume": volume})
            self.volume = volume
            self._changed()

    # ----- filters --------------------------------------------------------

    async def set_filters(self, filters: Iterable[Filter]) -> None:
        """Replace all active filters. An empty iterable removes every filter."""
        async with self._lock:
            await self._apply_filters(list(filters))

    async def add_filter(self, flt: Filter) -> None:
        """Apply ``flt`` on top of the active filters, replacing one with the same name."""
        async with self._lock:
            others = [f for name, f in self.filters.items() if name != flt.name]
            await self._apply_filters([*others, flt])

    async def remove_filter(self, name: str) -> bool:
        """Remove the active filter called ``name``. Returns whether it was active."""
        async with self._lock:
            if name not in self.filters:
                return False
            await self._apply_filters([f for n, f in self.filters.items() if n != name])
            return True

    async def clear_filters(self) -> None:
        await self.set_filters([])

    async def _apply_filters(self, filters: list[Filter]) -> None:
        self._ensure_alive()
        active = {f.name: f for f in filters}
        await self.node.update_player(self.guild.id, {"filters": combine(active.values())})
        self._set_position(self.position)  # bank progress made at the old speed
        self.filters = active
        self._speed = speed_factor(active.values())
        self._changed()

    # ----- internals (call with self._lock held) --------------------------

    def _changed(self) -> None:
        """Announce a committed state change (track, queue, pause, volume, filters...)."""
        self.client.dispatch("dismusic_player_update", self)

    def _ensure_alive(self) -> None:
        if self._destroyed:
            raise PlayerNotConnected("This music session has ended.")

    async def _transition(
        self,
        change: Callable[[], Track | None],
        *,
        rollback: tuple[Track | None, list[Track]] | None = None,
    ) -> Track | None:
        """Apply a queue change and play its result; undo it all if Lavalink says no."""
        saved = rollback or self.queue.snapshot()
        track = change()
        self._play_id += 1  # before the request: its events may arrive before the response
        payload: dict[str, Any] = {"encoded": None}
        if track is not None:
            payload = {"encoded": track.encoded, "userData": {"dismusic": self._play_id}}
        try:
            await self.node.update_player(self.guild.id, {"track": payload, "paused": False})
        except LavalinkError:
            self.queue.restore(saved)
            self._play_id -= 1
            raise
        self.paused = False
        self._set_position(0)
        self.refresh_idle_timer()
        self._changed()
        return track

    async def _resync(self) -> None:
        """Recreate this player on a fresh Lavalink session after a non-resumed reconnect."""
        payload: dict[str, Any] = {
            "volume": self.volume,
            "paused": self.paused,
            "filters": combine(self.filters.values()),
        }
        if self._voice_state and self._voice_server:
            payload["voice"] = {**self._voice_server, **self._voice_state}
        if self.current:
            payload["track"] = {
                "encoded": self.current.encoded,
                "userData": {"dismusic": self._play_id},
            }
            payload["position"] = self.position
        await self.node.update_player(self.guild.id, payload)

    # ----- Lavalink events (called by Node) ------------------------------

    def _update_state(self, state: dict[str, Any]) -> None:
        if self.current is not None:
            self._set_position(state["position"])

    async def _on_event(self, data: dict[str, Any]) -> None:
        kind = data["type"]
        track = Track.from_payload(data["track"]) if data.get("track") else None
        is_current = self.current is not None and self._is_current_play(data.get("track") or {})

        match kind:
            case "TrackStartEvent":
                self.client.dispatch("dismusic_track_start", self, track)
            case "TrackEndEvent":
                self.client.dispatch("dismusic_track_end", self, track, data["reason"])
                # stopped/replaced/cleanup: whoever caused it already chose what's next.
                # A stale end (for a track we already moved past) is ignored too.
                if data["reason"] in ("finished", "loadFailed") and is_current:
                    finished = data["reason"] == "finished"
                    await self._advance_after_event(
                        data, lambda: self.queue.advance(finished=finished)
                    )
            case "TrackExceptionEvent":
                # Lavalink follows this with TrackEndEvent(reason="loadFailed"), which advances.
                log.warning("Track %r failed: %s", track and track.title, data["exception"])
                self.client.dispatch("dismusic_track_exception", self, track, data["exception"])
            case "TrackStuckEvent":
                self.client.dispatch("dismusic_track_stuck", self, track)
                if is_current:
                    await self._advance_after_event(
                        data, lambda: self.queue.advance(finished=False)
                    )
            case "WebSocketClosedEvent":
                log.info("Discord voice websocket closed for guild %s: %s", self.guild.id, data)

    async def _advance_after_event(
        self, data: dict[str, Any], change: Callable[[], Track | None]
    ) -> None:
        async with self._lock:
            # Recheck under the lock: a command may have moved on while we waited.
            if self._destroyed or not self._is_current_play(data.get("track") or {}):
                return
            try:
                await self._transition(change)
            except LavalinkError as error:
                # The old track has ended on Lavalink, so don't keep showing it as playing.
                self.queue.current = None
                self.refresh_idle_timer()
                log.warning("Could not start the next track in guild %s: %s", self.guild.id, error)

    def _is_current_play(self, track: dict[str, Any]) -> bool:
        play_id = (track.get("userData") or {}).get("dismusic")
        if play_id is not None:
            return bool(play_id == self._play_id)
        # No userData (track started elsewhere): fall back to comparing the track itself.
        return self.current is not None and track.get("encoded") == self.current.encoded

    # ----- idle disconnect -----------------------------------------------

    def refresh_idle_timer(self) -> None:
        """Start the idle timer when nothing plays or nobody listens; cancel it otherwise."""
        if self._destroyed:
            return
        listeners = any(not member.bot for member in self.channel.members)
        idle = not self.playing or not listeners

        if idle and self._idle_task is None:
            self._idle_task = asyncio.create_task(self._idle_disconnect())
        elif not idle and self._idle_task is not None:
            self._idle_task.cancel()
            self._idle_task = None

    async def _idle_disconnect(self) -> None:
        await asyncio.sleep(self.idle_timeout)
        log.info("Disconnecting idle player in guild %s", self.guild.id)
        await self.disconnect()
