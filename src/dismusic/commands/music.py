"""The bundled ``Music`` cog: slash commands over :class:`dismusic.Pool`."""

from __future__ import annotations

import logging
from collections.abc import Collection, Iterable
from typing import cast

import discord
from discord import app_commands
from discord.ext import commands

from ..errors import DismusicError, LavalinkError
from ..lavalink import Node, SearchSource, Track
from ..playback import PRESETS, Filter, LoopMode, Player, Pool
from ..playback.filters import search as search_filters
from ..ui import FilterPanel, PanelManager, PlayerPanel, QueuePanel, track_link
from .checks import (
    get_player,
    require_user_voice_channel,
    requires_player,
    requires_playing,
    requires_voice,
)

log = logging.getLogger(__name__)


class Music(commands.Cog):
    """Slash-command music player backed by Lavalink.

    Either pass ``nodes`` or set ``bot.lavalink_nodes`` (a list of ``Node`` kwargs) before loading.

    Register a subset of commands with ``commands`` (only these) or ``exclude`` (all but these),
    using names from :attr:`COMMAND_NAMES`::

        Music(bot, nodes, commands={"play", "skip", "queue", "leave"})
        Music(bot, nodes, exclude={"volume", "seek"})

    ``filters`` sets the presets offered by ``/filter add`` (default: :data:`PRESETS`)::

        Music(bot, nodes, filters=[*PRESETS.values(), my_filter])   # extend
        Music(bot, nodes, filters=[PRESETS["bassboost"], my_filter])  # replace
    """

    #: Names of every slash command this cog provides.
    COMMAND_NAMES: frozenset[str]

    def __init__(
        self,
        bot: commands.Bot,
        nodes: Iterable[Node] | None = None,
        *,
        commands: Collection[str] | None = None,
        exclude: Collection[str] = (),
        filters: Iterable[Filter] | None = None,
    ) -> None:
        self.bot = bot
        if nodes is None:
            configs = getattr(bot, "lavalink_nodes", [])
            nodes = [Node(**config) for config in configs]
        self.pool = Pool(bot, nodes)

        #: Presets offered by ``/filter add``, by name. Safe to modify at runtime.
        self.filter_presets: dict[str, Filter] = {}
        for flt in PRESETS.values() if filters is None else filters:
            if flt.name in self.filter_presets:
                raise ValueError(f"Duplicate filter name: {flt.name!r}")
            self.filter_presets[flt.name] = flt

        enabled = self.COMMAND_NAMES if commands is None else frozenset(commands)
        unknown = (enabled | frozenset(exclude)) - self.COMMAND_NAMES
        if unknown:
            raise ValueError(f"Unknown dismusic commands: {', '.join(sorted(unknown))}")
        enabled -= frozenset(exclude)
        # discord.py copies these per instance and registers only what's left here.
        self.__cog_app_commands__ = [c for c in self.__cog_app_commands__ if c.name in enabled]
        #: The shared player messages. Controls follow the registered commands.
        self.panels = PanelManager(enabled_commands=enabled, filter_presets=self.filter_presets)

    async def cog_load(self) -> None:
        await self.pool.connect()

    async def cog_unload(self) -> None:
        # End panels first: stop events from pool.close() would arrive after this cog is gone.
        for node in self.pool.nodes:
            for player in list(node.players.values()):
                await self.panels.end(player)
        await self.pool.close()
        await self.panels.close()

    async def _join_user_channel(self, interaction: discord.Interaction) -> Player:
        announce_channel = cast(discord.abc.Messageable, interaction.channel)
        channel = require_user_voice_channel(interaction)
        return await self.pool.join(channel, announce_channel=announce_channel)

    # ----- connection -----------------------------------------------------

    @app_commands.command(description="Join your voice channel.")
    @app_commands.guild_only()
    @requires_voice()
    async def join(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        player = await self._join_user_channel(interaction)
        await interaction.followup.send(f"Connected to {player.channel.mention}.")

    @app_commands.command(description="Stop playback, clear the queue and leave.")
    @app_commands.guild_only()
    @requires_player()
    async def leave(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        await get_player(interaction).disconnect()
        await interaction.followup.send("Disconnected. ⏹️")

    # ----- playback -------------------------------------------------------

    @app_commands.command(description="Play a song or playlist, or add it to the queue.")
    @app_commands.guild_only()
    @app_commands.describe(
        query="Search terms or a URL",
        source="Where to search (ignored for URLs). Defaults to YouTube.",
    )
    @app_commands.rename(source="from")
    @requires_voice()
    async def play(
        self,
        interaction: discord.Interaction,
        query: app_commands.Range[str, 1, 500],
        source: SearchSource = "youtube",
    ) -> None:
        if not query.strip().strip("<>"):
            await interaction.response.send_message(
                "Give me something to search for.", ephemeral=True
            )
            return

        await interaction.response.defer()
        player = await self._join_user_channel(interaction)
        result = await player.search(query, source)  # the node that will play it

        if result.load_type == "error":
            log.warning("Lavalink failed to load %r: %s", query, result.error)
            await interaction.followup.send(
                f"Couldn't load that: {result.error or 'unknown error'}"
            )
            return
        if not result.tracks:
            hint = " Spotify needs the LavaSrc plugin on Lavalink." if source == "spotify" else ""
            await interaction.followup.send(f"No tracks found.{hint}")
            return

        tracks = result.tracks if result.load_type == "playlist" else result.tracks[:1]
        added = await player.enqueue(tracks)
        await interaction.followup.send(_queued_message(tracks, added, result.playlist_name))

    @app_commands.command(description="Pause playback.")
    @app_commands.guild_only()
    @requires_playing()
    async def pause(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        if player.paused:
            await interaction.response.send_message("Already paused.", ephemeral=True)
            return
        await interaction.response.defer()
        await player.pause()
        self.bot.dispatch("dismusic_player_pause", player)
        await interaction.followup.send("Paused. ⏸️")

    @app_commands.command(description="Resume playback.")
    @app_commands.guild_only()
    @requires_playing()
    async def resume(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        if not player.paused:
            await interaction.response.send_message("Not paused.", ephemeral=True)
            return
        await interaction.response.defer()
        await player.resume()
        self.bot.dispatch("dismusic_player_resume", player)
        await interaction.followup.send("Resumed. ▶️")

    @app_commands.command(description="Skip the current track.")
    @app_commands.guild_only()
    @requires_playing()
    async def skip(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        await interaction.response.defer()
        await player.skip()
        self.bot.dispatch("dismusic_track_skip", player)
        await interaction.followup.send("Skipped. ⏭️")

    @app_commands.command(description="Stop playback and clear the queue.")
    @app_commands.guild_only()
    @requires_player()
    async def stop(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        await get_player(interaction).stop()
        await interaction.followup.send("Stopped and cleared the queue. ⏹️")

    @app_commands.command(description="Seek forward or backward in the current track.")
    @app_commands.guild_only()
    @app_commands.describe(seconds="Seconds to move; negative seeks backward")
    @requires_playing()
    async def seek(self, interaction: discord.Interaction, seconds: int) -> None:
        player = get_player(interaction)
        track = cast(Track, player.current)
        if not track.is_seekable or track.is_stream:
            await interaction.response.send_message("This track can't be seeked.", ephemeral=True)
            return

        old = player.position
        new = max(0, old + seconds * 1000)
        if new >= track.length:
            await interaction.response.send_message(
                "Can't seek past the end of the track.", ephemeral=True
            )
            return
        await interaction.response.defer()
        await player.seek(new)
        self.bot.dispatch("dismusic_player_seek", player, old, new)
        await interaction.followup.send(f"Seeked {seconds:+} seconds. ⏩")

    @app_commands.command(description="Set the playback volume.")
    @app_commands.guild_only()
    @requires_player()
    async def volume(
        self, interaction: discord.Interaction, percent: app_commands.Range[int, 0, 100]
    ) -> None:
        await interaction.response.defer()
        await get_player(interaction).set_volume(percent)
        await interaction.followup.send(f"Volume set to {percent}%. 🔊")

    @app_commands.command(description="Loop the current track, the whole queue, or nothing.")
    @app_commands.guild_only()
    @requires_player()
    async def loop(self, interaction: discord.Interaction, mode: LoopMode) -> None:
        player = get_player(interaction)
        player.queue.loop = mode
        self.panels.refresh(player)
        await interaction.response.send_message(f"Loop set to **{mode}**. 🔁")

    @app_commands.command(description="Bring the player panel to this channel.")
    @app_commands.guild_only()
    @requires_player()
    async def nowplaying(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        view = PlayerPanel(self.panels, player)
        await interaction.response.send_message(view=view)
        await self.panels.adopt(player, await interaction.original_response(), view)

    # ----- queue ----------------------------------------------------------

    @app_commands.command(description="Show the queue.")
    @app_commands.guild_only()
    @requires_player()
    async def queue(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        view = QueuePanel(self.panels, player, owner=interaction.user)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(description="Shuffle the queue.")
    @app_commands.guild_only()
    @requires_player()
    async def shuffle(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        player.queue.shuffle()
        self.panels.refresh(player)
        await interaction.response.send_message("Shuffled the queue. 🔀")

    @app_commands.command(description="Remove a track from the queue.")
    @app_commands.guild_only()
    @app_commands.describe(position="Position as shown in /queue")
    @requires_player()
    async def remove(
        self, interaction: discord.Interaction, position: app_commands.Range[int, 1]
    ) -> None:
        player = get_player(interaction)
        queue = player.queue
        if position > len(queue):
            await interaction.response.send_message(
                f"The queue only has {len(queue)} tracks.", ephemeral=True
            )
            return
        track = queue.remove(position - 1)
        self.panels.refresh(player)
        await interaction.response.send_message(f"Removed {track_link(track)}.")

    @app_commands.command(description="Clear the queue (the current track keeps playing).")
    @app_commands.guild_only()
    @requires_player()
    async def clear(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        player.queue.clear()
        self.panels.refresh(player)
        await interaction.response.send_message("Cleared the queue. 🧹")

    # ----- filters --------------------------------------------------------

    filter = app_commands.Group(
        name="filter",
        description="Audio filters like bass boost and nightcore.",
        guild_only=True,
        allowed_contexts=app_commands.AppCommandContext(guild=True),
    )

    @filter.command(name="add", description="Apply a filter. Filters stack.")
    @app_commands.describe(preset="Start typing to search filters")
    @requires_player()
    async def filter_add(self, interaction: discord.Interaction, preset: str) -> None:
        # Autocomplete only suggests; users can still submit any text.
        flt = self.filter_presets.get(preset.strip().lower())
        if flt is None:
            await interaction.response.send_message(
                f"Unknown filter `{discord.utils.escape_markdown(preset)[:50]}`. "
                "Pick one from the suggestions or see /filter list.",
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await get_player(interaction).add_filter(flt)
        await interaction.followup.send(f"Applied **{flt.name}**. 🎛️")

    @filter_add.autocomplete("preset")
    async def _filter_preset_choices(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        player = interaction.guild.voice_client if interaction.guild else None
        active = player.filters if isinstance(player, Player) else {}
        return [
            app_commands.Choice(name=_choice_label(flt, flt.name in active), value=flt.name)
            for flt in search_filters(self.filter_presets.values(), current)
        ]

    @filter.command(name="remove", description="Remove one active filter.")
    @app_commands.describe(name="An active filter")
    @requires_player()
    async def filter_remove(self, interaction: discord.Interaction, name: str) -> None:
        player = get_player(interaction)
        if name not in player.filters:
            await interaction.response.send_message(
                f"`{discord.utils.escape_markdown(name)[:50]}` isn't active.", ephemeral=True
            )
            return
        await interaction.response.defer()
        await player.remove_filter(name)
        await interaction.followup.send(f"Removed **{name}**.")

    @filter_remove.autocomplete("name")
    async def _active_filter_names(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        player = interaction.guild.voice_client if interaction.guild else None
        names = player.filters if isinstance(player, Player) else {}
        return [
            app_commands.Choice(name=name, value=name)
            for name in names
            if current.lower() in name.lower()
        ][:25]

    @filter.command(name="clear", description="Remove all filters.")
    @requires_player()
    async def filter_clear(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        await get_player(interaction).clear_filters()
        await interaction.followup.send("Cleared all filters.")

    @filter.command(name="list", description="Open the filter panel.")
    @requires_player()
    async def filter_list(self, interaction: discord.Interaction) -> None:
        view = FilterPanel(self.panels, get_player(interaction))
        await interaction.response.send_message(view=view, ephemeral=True)

    @filter.command(name="speed", description="Change tempo without changing pitch.")
    @app_commands.describe(value="1.0 is normal; 0.5 is half speed, 2.0 is double")
    @requires_player()
    async def filter_speed(
        self, interaction: discord.Interaction, value: app_commands.Range[float, 0.25, 3.0]
    ) -> None:
        await _apply_custom(interaction, Filter.speed(value), value)

    @filter.command(name="pitch", description="Change pitch without changing tempo.")
    @app_commands.describe(value="1.0 is normal; 0.5 is an octave down, 2.0 an octave up")
    @requires_player()
    async def filter_pitch(
        self, interaction: discord.Interaction, value: app_commands.Range[float, 0.25, 3.0]
    ) -> None:
        await _apply_custom(interaction, Filter.pitch(value), value)

    # ----- errors & listeners --------------------------------------------

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        original = getattr(error, "original", error)
        name = interaction.command.name if interaction.command else "?"
        if isinstance(original, LavalinkError):
            log.warning("Lavalink error in /%s: %s", name, original)
            message = "The music server returned an error. Try again shortly."
        elif isinstance(original, DismusicError):
            message = str(original)
        else:
            # A cog error handler suppresses the tree's default logging, so log here.
            log.error("Error in /%s", name, exc_info=error)
            message = "Something went wrong while running that command."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            pass  # interaction expired

    @commands.Cog.listener()
    async def on_dismusic_track_start(self, player: Player, track: Track) -> None:
        self.panels.refresh(player, delay=0)

    @commands.Cog.listener()
    async def on_dismusic_player_update(self, player: Player) -> None:
        self.panels.refresh(player)

    @commands.Cog.listener()
    async def on_dismusic_player_stop(self, player: Player) -> None:
        await self.panels.end(player)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        # Someone joined/left the bot's channel: re-evaluate the "nobody listening" timer.
        player = self.pool.get_player(member.guild)
        if player and player.channel in (before.channel, after.channel):
            player.refresh_idle_timer()


Music.COMMAND_NAMES = frozenset(c.name for c in Music.__cog_app_commands__)


def _choice_label(flt: Filter, active: bool) -> str:
    label = f"{'✓ ' if active else ''}{flt.name} · {flt.description}"
    return label if len(label) <= 100 else label[:99] + "…"


async def _apply_custom(interaction: discord.Interaction, flt: Filter, value: float) -> None:
    """Apply a value-based filter; 1.0 means "back to normal", so remove it instead."""
    player = get_player(interaction)
    if value == 1.0 and flt.name not in player.filters:
        await interaction.response.send_message(
            f"**{flt.name}** is already normal.", ephemeral=True
        )
        return
    await interaction.response.defer()
    if value == 1.0:
        await player.remove_filter(flt.name)
        await interaction.followup.send(f"Reset **{flt.name}** to normal.")
    else:
        await player.add_filter(flt)
        await interaction.followup.send(f"Set **{flt.name}** to x{value:g}. 🎛️")


def _queued_message(tracks: list[Track], added: int, playlist: str | None) -> str:
    if added == 0:
        return "The queue is full."
    if playlist is None:
        return f"Queued {track_link(tracks[0])}."
    name = discord.utils.escape_markdown(playlist)
    note = f" (queue limit reached, {len(tracks) - added} skipped)" if added < len(tracks) else ""
    return f"Queued **{added}** tracks from **{name}**{note}."
