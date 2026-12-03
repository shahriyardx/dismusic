import discord
from discord.ext import commands

from dismusic import Music, Node

EXPECTED = {
    "join", "leave", "play", "pause", "resume", "skip", "stop", "seek",
    "volume", "loop", "nowplaying", "queue", "shuffle", "remove", "clear",
}  # fmt: skip


def payloads() -> dict[str, dict]:
    bot = commands.Bot(command_prefix=[], intents=discord.Intents.default())
    cog = Music(bot, nodes=[Node(uri="http://localhost:2333", password="x")])
    return {c.name: c.to_dict(bot.tree) for c in cog.get_app_commands()}


def test_all_commands_registered_and_guild_only() -> None:
    commands_ = payloads()
    assert set(commands_) == EXPECTED
    assert all(c["contexts"] == [0] for c in commands_.values())


def test_choice_options() -> None:
    commands_ = payloads()
    play = {o["name"]: o for o in commands_["play"]["options"]}
    assert [c["value"] for c in play["from"]["choices"]] == [
        "youtube", "youtube_music", "soundcloud", "spotify",
    ]  # fmt: skip
    loop = commands_["loop"]["options"][0]
    assert [c["value"] for c in loop["choices"]] == ["off", "track", "queue"]


def test_nodes_from_bot_attribute() -> None:
    bot = commands.Bot(command_prefix=[], intents=discord.Intents.default())
    bot.lavalink_nodes = [{"uri": "http://a:2333", "password": "p"}]  # type: ignore[attr-defined]
    assert [n.uri for n in Music(bot).pool.nodes] == ["http://a:2333"]
