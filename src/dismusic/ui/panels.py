"""Components V2 panels.

- :class:`PlayerPanel` is the one shared message per voice session: track, progress, up next,
  status and controls. :class:`PanelManager` keeps it current by editing it in place.
- :class:`QueuePanel` and :class:`FilterPanel` open privately, so each listener browses alone.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Collection, Mapping
from typing import Any

import discord
from discord import ui

from ..errors import DismusicError, LavalinkError
from ..playback import Filter, LoopMode, Player
from .formatting import ACCENT, PAGE_SIZE, escape, format_duration, track_length, track_link

log = logging.getLogger(__name__)

#: Panel controls, each shown only if the matching slash commands are registered.
CONTROL_COMMANDS: Mapping[str, frozenset[str]] = {
    "pause": frozenset({"pause", "resume"}),
    "skip": frozenset({"skip"}),
    "queue": frozenset({"queue"}),
    "filters": frozenset({"filter"}),
}

Action = Callable[[discord.Interaction], Awaitable[None]]


class _Button(ui.Button[Any]):
    def __init__(self, action: Action, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._action = action

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._action(interaction)


class _Select(ui.Select[Any]):
    def __init__(
        self, action: Callable[[discord.Interaction, str], Awaitable[None]], **kwargs: Any
    ):
        super().__init__(**kwargs)
        self._action = action

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._action(interaction, self.values[0])


def _back_button(url: str | None) -> list[ui.Button[Any]]:
    return [ui.Button(label="Back to player", emoji="↩️", url=url)] if url else []


async def _reply_error(interaction: discord.Interaction, error: Exception) -> None:
    if isinstance(error, LavalinkError):
        message = "The music server returned an error. Try again shortly."
    elif isinstance(error, DismusicError):
        message = str(error)
    else:
        log.error("Error in music panel", exc_info=error)
        message = "Something went wrong."
    with contextlib.suppress(discord.HTTPException):
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


class _SessionView(ui.LayoutView):
    """A view bound to one player. Controls only work for listeners in that player's channel,
    and never on a later session in the same guild."""

    def __init__(self, manager: PanelManager, player: Player, *, timeout: float | None) -> None:
        super().__init__(timeout=timeout)
        self.manager = manager
        self.player = player

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        guild_player = interaction.guild.voice_client if interaction.guild else None
        voice = getattr(interaction.user, "voice", None)
        if guild_player is not self.player or self.player.ended:
            message = "This player has ended. Use /play to start a new one."
        elif voice is None or voice.channel != self.player.channel:
            message = f"Join {self.player.channel.mention} to use these controls."
        else:
            return True
        await interaction.response.send_message(message, ephemeral=True)
        return False

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: ui.Item[Any]
    ) -> None:
        await _reply_error(interaction, error)


# ----- shared player ---------------------------------------------------------


class PlayerPanel(_SessionView):
    """The shared now-playing message with playback controls."""

    def __init__(self, manager: PanelManager, player: Player, *, ended: bool = False) -> None:
        super().__init__(manager, player, timeout=None)
        container = ui.Container[Any](accent_colour=ACCENT)
        if ended:
            container.add_item(
                ui.TextDisplay("-# ♪ Music session ended\nUse /play to start again.")
            )
            self.add_item(container)
            return

        mention = player.channel.mention
        track = player.current
        if track is None:
            container.add_item(
                ui.TextDisplay(f"-# ♪ Connected to {mention}\n### Nothing playing\nUse /play.")
            )
        else:
            state = "⏸ Paused" if player.paused else "♪ Now playing"
            progress = f"{format_duration(player.position)} / {track_length(track)}"
            body = ui.TextDisplay[Any](
                f"-# {state} in {mention}\n### {track_link(track)}\n"
                f"{escape(track.author)}\n`{progress}`"
            )
            if track.artwork_url:
                container.add_item(ui.Section(body, accessory=ui.Thumbnail(track.artwork_url)))
            else:
                container.add_item(body)

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**Up next**\n{self._up_next()}"))
        filters = ", ".join(player.filters) or "none"
        container.add_item(
            ui.TextDisplay(
                f"-# Volume {player.volume}% · Loop {player.queue.loop} · Filters {filters}"
            )
        )
        if buttons := self._buttons():
            container.add_item(ui.ActionRow(*buttons))
        self.add_item(container)

    def _up_next(self) -> str:
        queue = self.player.queue
        nxt = queue.current if queue.loop is LoopMode.TRACK else (queue[0] if queue else None)
        if nxt is None:
            return "Nothing queued"
        return f"{escape(nxt.title)} · {escape(nxt.author, 50)}"

    def _buttons(self) -> list[ui.Button[Any]]:
        controls, player = self.manager.controls, self.player
        buttons: list[ui.Button[Any]] = []
        if "pause" in controls:
            paused = player.paused
            buttons.append(
                _Button(
                    self._toggle_pause,
                    label="Resume" if paused else "Pause",
                    emoji="▶️" if paused else "⏸️",
                    style=discord.ButtonStyle.primary,
                    disabled=not player.playing,
                )
            )
        if "skip" in controls:
            buttons.append(
                _Button(self._skip, label="Skip", emoji="⏭️", disabled=not player.playing)
            )
        if "queue" in controls:
            buttons.append(_Button(self._open_queue, label=f"Queue ({len(player.queue)})"))
        if "filters" in controls:
            buttons.append(_Button(self._open_filters, label="Filters", emoji="🎛️"))
        return buttons

    async def _toggle_pause(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        if self.player.paused:
            await self.player.resume()
            interaction.client.dispatch("dismusic_player_resume", self.player)
        else:
            await self.player.pause()
            interaction.client.dispatch("dismusic_player_pause", self.player)

    async def _skip(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        await self.player.skip()
        interaction.client.dispatch("dismusic_track_skip", self.player)

    async def _open_queue(self, interaction: discord.Interaction) -> None:
        view = QueuePanel(self.manager, self.player, owner=interaction.user)
        await interaction.response.send_message(view=view, ephemeral=True)

    async def _open_filters(self, interaction: discord.Interaction) -> None:
        view = FilterPanel(self.manager, self.player)
        await interaction.response.send_message(view=view, ephemeral=True)


# ----- private queue ---------------------------------------------------------


class QueuePanel(ui.LayoutView):
    """A paginated snapshot of the queue. Only ``owner`` can turn its pages."""

    def __init__(
        self, manager: PanelManager, player: Player, *, owner: discord.abc.User, page: int = 0
    ) -> None:
        super().__init__(timeout=180)
        self.manager, self.player, self.owner = manager, player, owner
        self.current = player.current
        self.tracks = list(player.queue)  # snapshot: pages stay stable while the queue changes
        self.pages = max(1, -(-len(self.tracks) // PAGE_SIZE))
        self.page = min(max(page, 0), self.pages - 1)
        self._render()

    def _render(self) -> None:
        self.clear_items()
        container = ui.Container[Any](accent_colour=ACCENT)
        playing = track_link(self.current) if self.current else "nothing"
        container.add_item(
            ui.TextDisplay(f"-# {self.player.channel.mention}\n### Queue\nPlaying now · {playing}")
        )
        container.add_item(ui.Separator())

        start = self.page * PAGE_SIZE
        lines = [
            f"`{i}` **{escape(t.title, 80)}** · {escape(t.author, 40)} `{track_length(t)}`"
            for i, t in enumerate(self.tracks[start : start + PAGE_SIZE], start=start + 1)
        ]
        container.add_item(ui.TextDisplay("\n".join(lines) or "The queue is empty."))
        total = format_duration(sum(t.length for t in self.tracks if not t.is_stream))
        container.add_item(
            ui.TextDisplay(
                f"-# Page {self.page + 1}/{self.pages} · {len(self.tracks)} tracks · {total}"
            )
        )

        row: list[ui.Button[Any]] = []
        if self.pages > 1:
            row += [
                _Button(self._previous, emoji="◀️", disabled=self.page == 0),
                _Button(self._next, emoji="▶️", disabled=self.page == self.pages - 1),
            ]
        row += _back_button(self.manager.panel_url(self.player))
        if row:
            container.add_item(ui.ActionRow(*row))
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner.id:
            return True
        await interaction.response.send_message(
            "Open the queue yourself to browse it.", ephemeral=True
        )
        return False

    async def _turn(self, interaction: discord.Interaction, delta: int) -> None:
        self.page = min(max(self.page + delta, 0), self.pages - 1)
        self._render()
        await interaction.response.edit_message(view=self)

    async def _previous(self, interaction: discord.Interaction) -> None:
        await self._turn(interaction, -1)

    async def _next(self, interaction: discord.Interaction) -> None:
        await self._turn(interaction, 1)


# ----- private filters -------------------------------------------------------


class FilterPanel(_SessionView):
    """Active filters plus selectors to add and remove them."""

    def __init__(self, manager: PanelManager, player: Player) -> None:
        super().__init__(manager, player, timeout=300)
        self._render()

    def _render(self) -> None:
        self.clear_items()
        player, presets = self.player, list(self.manager.filter_presets.values())
        container = ui.Container[Any](accent_colour=ACCENT)
        active = ", ".join(f"**{name}**" for name in player.filters) or "None"
        container.add_item(
            ui.TextDisplay(f"-# {player.channel.mention}\n### Audio filters\nActive · {active}")
        )
        container.add_item(ui.Separator())

        if presets:
            options = [
                discord.SelectOption(
                    label=flt.name,
                    value=flt.name,
                    description=flt.description[:100],
                    emoji="✅" if flt.name in player.filters else None,
                )
                for flt in presets[:25]  # Discord's per-select limit
            ]
            add = _Select(self._add, placeholder="Add a preset", options=options)
            container.add_item(ui.ActionRow(add))
            if len(presets) > 25:
                container.add_item(
                    ui.TextDisplay(
                        f"-# Showing 25 of {len(presets)}. /filter add searches them all."
                    )
                )
        if player.filters:
            options = [discord.SelectOption(label=name, value=name) for name in player.filters]
            remove = _Select(self._remove, placeholder="Remove a filter", options=options[:25])
            container.add_item(ui.ActionRow(remove))

        row: list[ui.Button[Any]] = []
        if player.filters:
            row.append(_Button(self._clear, label="Clear all", style=discord.ButtonStyle.danger))
        row += _back_button(self.manager.panel_url(player))
        if row:
            container.add_item(ui.ActionRow(*row))
        self.add_item(container)

    async def _apply(self, interaction: discord.Interaction, change: Awaitable[Any]) -> None:
        await interaction.response.defer()
        await change
        self._render()
        await interaction.edit_original_response(view=self)

    async def _add(self, interaction: discord.Interaction, name: str) -> None:
        flt = self.manager.filter_presets.get(name)
        if flt is None:  # removed from the registry since this panel opened
            await interaction.response.send_message("That preset no longer exists.", ephemeral=True)
            return
        await self._apply(interaction, self.player.add_filter(flt))

    async def _remove(self, interaction: discord.Interaction, name: str) -> None:
        await self._apply(interaction, self.player.remove_filter(name))

    async def _clear(self, interaction: discord.Interaction) -> None:
        await self._apply(interaction, self.player.clear_filters())


# ----- manager ---------------------------------------------------------------


class PanelManager:
    """Owns the shared player message of each guild and keeps it up to date.

    Refreshes are coalesced (at most one edit per ``refresh_delay``) to respect Discord's rate
    limits when many things change at once.
    """

    refresh_delay: float = 1.0

    def __init__(
        self,
        *,
        enabled_commands: Collection[str],
        filter_presets: Mapping[str, Filter],
    ) -> None:
        enabled = frozenset(enabled_commands)
        #: Controls shown on the panel, derived from the registered commands.
        self.controls = frozenset(c for c, needs in CONTROL_COMMANDS.items() if needs <= enabled)
        self.filter_presets = filter_presets
        self._messages: dict[int, discord.Message | discord.PartialMessage] = {}
        self._views: dict[int, PlayerPanel] = {}
        self._pending: dict[int, asyncio.Task[None]] = {}

    def panel_url(self, player: Player) -> str | None:
        message = self._messages.get(player.guild.id)
        return message.jump_url if message else None

    def refresh(self, player: Player, *, delay: float | None = None) -> None:
        """Schedule an update of the shared panel; posts one if a track plays and none exists."""
        guild_id = player.guild.id
        if player.ended or guild_id in self._pending:
            return
        wait = self.refresh_delay if delay is None else delay
        task = asyncio.create_task(self._refresh_later(player, wait))
        self._pending[guild_id] = task

        def done(finished: asyncio.Task[None]) -> None:
            # A cancelled task may finish after a newer one was scheduled; keep the newer one.
            if self._pending.get(guild_id) is finished:
                del self._pending[guild_id]

        task.add_done_callback(done)

    async def _refresh_later(self, player: Player, delay: float) -> None:
        await asyncio.sleep(delay)
        if player.ended:
            return
        message = self._messages.get(player.guild.id)
        if message is None:
            if player.playing and player.announce_channel is not None:
                await self.post(player, player.announce_channel)
            return
        view = PlayerPanel(self, player)
        try:
            await message.edit(view=view)
        except discord.NotFound:  # someone deleted it; post a new one next time
            self._forget(player.guild.id)
            return
        except discord.HTTPException as error:
            log.debug("Could not update player panel: %s", error)
            return
        self._replace_view(player.guild.id, view)

    async def post(
        self, player: Player, channel: discord.abc.Messageable
    ) -> discord.Message | None:
        """Post a fresh shared panel in ``channel``, removing the previous one."""
        view = PlayerPanel(self, player)
        try:
            message = await channel.send(view=view)
        except discord.HTTPException as error:
            log.debug("Could not post player panel: %s", error)
            return None
        await self.adopt(player, message, view)
        return message

    async def adopt(
        self, player: Player, message: discord.Message | discord.PartialMessage, view: PlayerPanel
    ) -> None:
        """Make ``message`` (already showing ``view``) the guild's shared panel.

        Pass a channel message, not an ``InteractionMessage``: editing through an interaction token
        stops working after 15 minutes.
        """
        if isinstance(message, discord.InteractionMessage):
            get_partial = getattr(message.channel, "get_partial_message", None)
            if get_partial is not None:
                message = get_partial(message.id)
        old = self._messages.get(player.guild.id)
        self._messages[player.guild.id] = message
        self._replace_view(player.guild.id, view)
        if old is not None and old.id != message.id:
            with contextlib.suppress(discord.HTTPException):
                await old.delete()

    async def end(self, player: Player) -> None:
        """Turn the shared panel into a 'session ended' card with no controls."""
        guild_id = player.guild.id
        if task := self._pending.pop(guild_id, None):
            task.cancel()
        message = self._messages.get(guild_id)
        self._forget(guild_id)
        if message is not None:
            with contextlib.suppress(discord.HTTPException):
                await message.edit(view=PlayerPanel(self, player, ended=True))

    async def close(self) -> None:
        for task in self._pending.values():
            task.cancel()
        for view in self._views.values():
            view.stop()
        self._pending.clear()
        self._views.clear()
        self._messages.clear()

    def _replace_view(self, guild_id: int, view: PlayerPanel) -> None:
        if old := self._views.get(guild_id):
            old.stop()
        self._views[guild_id] = view

    def _forget(self, guild_id: int) -> None:
        self._messages.pop(guild_id, None)
        if view := self._views.pop(guild_id, None):
            view.stop()
