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
from ..playback import LoopMode, Player, Pool
from ..ui import QueueView, now_playing_embed, track_link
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
    ) -> None:
        self.bot = bot
        if nodes is None:
            configs = getattr(bot, "lavalink_nodes", [])
            nodes = [Node(**config) for config in configs]
        self.pool = Pool(bot, nodes)

        enabled = self.COMMAND_NAMES if commands is None else frozenset(commands)
        unknown = (enabled | frozenset(exclude)) - self.COMMAND_NAMES
        if unknown:
            raise ValueError(f"Unknown dismusic commands: {', '.join(sorted(unknown))}")
        enabled -= frozenset(exclude)
        # discord.py copies these per instance and registers only what's left here.
        self.__cog_app_commands__ = [c for c in self.__cog_app_commands__ if c.name in enabled]

    async def cog_load(self) -> None:
        await self.pool.connect()

    async def cog_unload(self) -> None:
        await self.pool.close()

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
        result = await self.pool.search(query, source)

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
        await player.pause()
        self.bot.dispatch("dismusic_player_pause", player)
        await interaction.response.send_message("Paused. ⏸️")

    @app_commands.command(description="Resume playback.")
    @app_commands.guild_only()
    @requires_playing()
    async def resume(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        if not player.paused:
            await interaction.response.send_message("Not paused.", ephemeral=True)
            return
        await player.resume()
        self.bot.dispatch("dismusic_player_resume", player)
        await interaction.response.send_message("Resumed. ▶️")

    @app_commands.command(description="Skip the current track.")
    @app_commands.guild_only()
    @requires_playing()
    async def skip(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        await player.skip()
        self.bot.dispatch("dismusic_track_skip", player)
        await interaction.response.send_message("Skipped. ⏭️")

    @app_commands.command(description="Stop playback and clear the queue.")
    @app_commands.guild_only()
    @requires_player()
    async def stop(self, interaction: discord.Interaction) -> None:
        await get_player(interaction).stop()
        await interaction.response.send_message("Stopped and cleared the queue. ⏹️")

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
        await player.seek(new)
        self.bot.dispatch("dismusic_player_seek", player, old, new)
        await interaction.response.send_message(f"Seeked {seconds:+} seconds. ⏩")

    @app_commands.command(description="Set the playback volume.")
    @app_commands.guild_only()
    @requires_player()
    async def volume(
        self, interaction: discord.Interaction, percent: app_commands.Range[int, 0, 100]
    ) -> None:
        await get_player(interaction).set_volume(percent)
        await interaction.response.send_message(f"Volume set to {percent}%. 🔊")

    @app_commands.command(description="Loop the current track, the whole queue, or nothing.")
    @app_commands.guild_only()
    @requires_player()
    async def loop(self, interaction: discord.Interaction, mode: LoopMode) -> None:
        get_player(interaction).queue.loop = mode
        await interaction.response.send_message(f"Loop set to **{mode}**. 🔁")

    @app_commands.command(description="Show the current track.")
    @app_commands.guild_only()
    @requires_playing()
    async def nowplaying(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=now_playing_embed(get_player(interaction)))

    # ----- queue ----------------------------------------------------------

    @app_commands.command(description="Show the queue.")
    @app_commands.guild_only()
    @requires_player()
    async def queue(self, interaction: discord.Interaction) -> None:
        player = get_player(interaction)
        if not player.queue:
            await interaction.response.send_message("The queue is empty.", ephemeral=True)
            return

        view = QueueView(interaction.user, list(player.queue))
        await interaction.response.send_message(embed=view.embed(), view=view)
        view.message = await interaction.original_response()

    @app_commands.command(description="Shuffle the queue.")
    @app_commands.guild_only()
    @requires_player()
    async def shuffle(self, interaction: discord.Interaction) -> None:
        get_player(interaction).queue.shuffle()
        await interaction.response.send_message("Shuffled the queue. 🔀")

    @app_commands.command(description="Remove a track from the queue.")
    @app_commands.guild_only()
    @app_commands.describe(position="Position as shown in /queue")
    @requires_player()
    async def remove(
        self, interaction: discord.Interaction, position: app_commands.Range[int, 1]
    ) -> None:
        queue = get_player(interaction).queue
        if position > len(queue):
            await interaction.response.send_message(
                f"The queue only has {len(queue)} tracks.", ephemeral=True
            )
            return
        track = queue.remove(position - 1)
        await interaction.response.send_message(f"Removed {track_link(track)}.")

    @app_commands.command(description="Clear the queue (the current track keeps playing).")
    @app_commands.guild_only()
    @requires_player()
    async def clear(self, interaction: discord.Interaction) -> None:
        get_player(interaction).queue.clear()
        await interaction.response.send_message("Cleared the queue. 🧹")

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
        # Don't re-announce the same track on every repeat.
        if player.announce_channel is None or player.queue.loop is LoopMode.TRACK:
            return
        try:
            await player.announce_channel.send(embed=now_playing_embed(player))
        except discord.HTTPException as error:
            log.debug("Could not announce track: %s", error)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        # Someone joined/left the bot's channel: re-evaluate the "nobody listening" timer.
        player = self.pool.get_player(member.guild)
        if player and player.channel in (before.channel, after.channel):
            player.refresh_idle_timer()


Music.COMMAND_NAMES = frozenset(c.name for c in Music.__cog_app_commands__)


def _queued_message(tracks: list[Track], added: int, playlist: str | None) -> str:
    if added == 0:
        return "The queue is full."
    if playlist is None:
        return f"Queued {track_link(tracks[0])}."
    name = discord.utils.escape_markdown(playlist)
    note = f" (queue limit reached, {len(tracks) - added} skipped)" if added < len(tracks) else ""
    return f"Queued **{added}** tracks from **{name}**{note}."
