"""Example bot using dismusic.

cp .env.example .env               # fill in DISCORD_TOKEN
docker compose -f lavalink/compose.yml up -d
uv run python examples/bot.py
"""

from __future__ import annotations

import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import dismusic
from dismusic.commands import requires_voice

load_dotenv()
log = logging.getLogger("example")


class Bot(commands.Bot):
    music: dismusic.Music

    def __init__(self) -> None:
        # Slash commands need no privileged intents; voice_states is in the defaults.
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default())

    async def setup_hook(self) -> None:
        # setup_hook runs after login, which Lavalink needs for the bot's user id.
        node = dismusic.Node(
            uri=os.getenv("LAVALINK_URI", "http://localhost:2333"),
            password=os.getenv("LAVALINK_PASSWORD", "youshallnotpass"),
        )
        self.music = dismusic.Music(self, nodes=[node])
        await self.add_cog(self.music)

        if guild_id := os.getenv("DEV_GUILD_ID"):
            guild = discord.Object(int(guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)  # instant, for development
        else:
            await self.tree.sync()  # global; can take up to an hour to appear

    async def on_ready(self) -> None:
        log.info("Logged in as %s", self.user)


bot = Bot()


@bot.tree.command(description="Never gonna give you up")
@app_commands.guild_only()
@requires_voice()
async def rickroll(interaction: discord.Interaction) -> None:
    """Custom command built on the same Pool/Player API the bundled cog uses."""
    await interaction.response.defer()
    member = interaction.user
    assert isinstance(member, discord.Member) and member.voice and member.voice.channel

    player = await bot.music.pool.join(member.voice.channel)
    result = await bot.music.pool.search("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    await player.enqueue(result.tracks)
    await interaction.followup.send("Never gonna give you up 🎶")


@bot.listen()
async def on_dismusic_track_start(player: dismusic.Player, track: dismusic.Track) -> None:
    log.info("Guild %s is now playing %s", player.guild.id, track.title)


if __name__ == "__main__":
    bot.run(os.environ["DISCORD_TOKEN"], root_logger=True)
