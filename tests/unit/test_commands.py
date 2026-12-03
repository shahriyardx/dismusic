import asyncio

import discord
from discord.ext import commands

from dismusic import Music, Node

EXPECTED = {
    "join", "leave", "play", "pause", "resume", "skip", "stop", "seek",
    "volume", "loop", "nowplaying", "queue", "shuffle", "remove", "clear", "filter",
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


def make_bot() -> commands.Bot:
    return commands.Bot(command_prefix=[], intents=discord.Intents.default())


NODES = [Node(uri="http://localhost:2333", password="x")]


def test_command_names_constant() -> None:
    assert Music.COMMAND_NAMES == EXPECTED


def test_choose_commands() -> None:
    cog = Music(make_bot(), NODES, commands={"play", "skip"})
    assert {c.name for c in cog.get_app_commands()} == {"play", "skip"}


def test_exclude_commands() -> None:
    cog = Music(make_bot(), NODES, exclude={"volume", "seek"})
    assert {c.name for c in cog.get_app_commands()} == EXPECTED - {"volume", "seek"}


def test_filter_is_per_instance() -> None:
    Music(make_bot(), NODES, commands={"play"})
    assert len(Music(make_bot(), NODES).get_app_commands()) == len(EXPECTED)


def test_unknown_command_names_rejected() -> None:
    import pytest

    with pytest.raises(ValueError, match="plya"):
        Music(make_bot(), NODES, commands={"plya"})
    with pytest.raises(ValueError, match="nope"):
        Music(make_bot(), NODES, exclude={"nope"})


async def test_only_chosen_commands_reach_the_tree() -> None:
    bot = make_bot()
    cog = Music(bot, NODES, commands={"play", "queue"})
    cog.pool.connect = lambda: asyncio.sleep(0)  # type: ignore[method-assign]
    await bot.add_cog(cog)
    assert {c.name for c in bot.tree.get_commands()} == {"play", "queue"}


def test_filter_group() -> None:
    group = payloads()["filter"]
    subcommands = {o["name"]: o for o in group["options"]}
    assert set(subcommands) == {"add", "remove", "clear", "list", "speed", "pitch"}
    choices = subcommands["add"]["options"][0]["choices"]
    assert 20 <= len(choices) <= 25  # Discord allows at most 25 choices
    assert all(len(c["name"]) <= 100 for c in choices)
    assert subcommands["remove"]["options"][0]["autocomplete"] is True
