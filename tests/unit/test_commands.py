import asyncio
from typing import Any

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
    assert subcommands["add"]["options"][0]["autocomplete"] is True
    assert "choices" not in subcommands["add"]["options"][0]
    assert subcommands["remove"]["options"][0]["autocomplete"] is True


def test_filter_presets_default_extend_replace_and_duplicates() -> None:
    import pytest

    from dismusic import PRESETS, Filter

    mine = Filter("telephone", "Tinny phone line", {"lowPass": {"smoothing": 5.0}})
    assert Music(make_bot(), NODES).filter_presets == PRESETS
    extended = Music(make_bot(), NODES, filters=[*PRESETS.values(), mine]).filter_presets
    assert list(extended)[-1] == "telephone" and len(extended) == len(PRESETS) + 1
    assert list(Music(make_bot(), NODES, filters=[mine]).filter_presets) == ["telephone"]
    with pytest.raises(ValueError, match="Duplicate"):
        Music(make_bot(), NODES, filters=[mine, mine])


def test_filter_presets_are_per_cog() -> None:
    from dismusic import PRESETS

    cog = Music(make_bot(), NODES)
    cog.filter_presets.pop("bassboost")
    assert "bassboost" in PRESETS
    assert "bassboost" in Music(make_bot(), NODES).filter_presets


def _autocomplete_interaction(active: dict | None = None) -> Any:
    from types import SimpleNamespace

    from dismusic import Player

    player = None
    if active is not None:
        player = Player.__new__(Player)
        player.filters = active
    return SimpleNamespace(guild=SimpleNamespace(voice_client=player))


async def test_add_autocomplete_lists_first_25_then_searches() -> None:
    from dismusic import PRESETS, Filter

    many = [*PRESETS.values(), *(Filter(f"custom-{i}", f"Custom {i}", {}) for i in range(30))]
    cog = Music(make_bot(), NODES, filters=many)
    complete: Any = cog._filter_preset_choices  # bound autocomplete callback

    empty = await complete(_autocomplete_interaction(), "")
    assert len(empty) == 25 and empty[0].value == "bassboost"

    night = await complete(_autocomplete_interaction(), "NIGHT")
    assert [c.value for c in night] == ["nightcore"]

    customs = await complete(_autocomplete_interaction(), "custom-2")
    assert customs[0].value == "custom-2" and len(customs) == 1 + 10  # custom-2, custom-20..29

    active = await complete(_autocomplete_interaction({"8d": PRESETS["8d"]}), "8d")
    assert active[0].name.startswith("✓ 8d")
    assert all(len(c.name) <= 100 for c in empty + night + customs)
