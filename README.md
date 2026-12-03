# dismusic

![dismusic — Slash-command music for discord.py](docs/assets/dismusic-banner.webp)

[![CI](https://github.com/shahriyardx/dismusic/actions/workflows/ci.yml/badge.svg)](https://github.com/shahriyardx/dismusic/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dismusic)](https://pypi.org/project/dismusic/)
[![Python](https://img.shields.io/pypi/pyversions/dismusic)](https://pypi.org/project/dismusic/)
[![Docs](https://readthedocs.org/projects/dismusic/badge/?version=latest)](https://dismusic.readthedocs.io/)

dismusic adds server-only music slash commands to a discord.py bot. It connects directly to Lavalink v4, which handles audio streaming.

- Play tracks and playlists from YouTube, YouTube Music and SoundCloud. Spotify requires the LavaSrc plugin.
- Control playback from one shared player panel, with private queue and filter views.
- Stack 23 audio filters, including bass boost, nightcore, 8D and karaoke, or register your own.
- Register the commands you want, or build your own with the playback API and reusable voice checks.

## Quickstart

**Requires Python 3.11+, discord.py 2.6+ and Lavalink v4.** The example below uses Docker Compose to run Lavalink and uv to run the bot.

### Run the example bot

```bash
git clone https://github.com/shahriyardx/dismusic.git
cd dismusic
cp .env.example .env
```

Set `DISCORD_TOKEN` in `.env`. Set `DEV_GUILD_ID` to your test server ID to sync commands there during development. Invite the bot to that server and give it **View Channel**, **Connect** and **Speak** in the voice channel.

```bash
docker compose -f lavalink/compose.yml up -d --wait
uv run python examples/bot.py
```

The bundled Lavalink config installs the YouTube plugin. If plugin installation fails with a permission error, ensure the container user can write to `lavalink/plugins/`.

Join a voice channel and try `/play <song name or URL>`.

### Add dismusic to an existing bot

```bash
pip install dismusic
# Or, in a uv project:
uv add dismusic
```

Add this method to your existing `commands.Bot` subclass. Set `LAVALINK_URI` and `LAVALINK_PASSWORD` in the bot's environment to match your server.

```python
import os

import dismusic
from discord.ext import commands


class Bot(commands.Bot):
    async def setup_hook(self) -> None:
        node = dismusic.Node(
            uri=os.environ["LAVALINK_URI"],
            password=os.environ["LAVALINK_PASSWORD"],
        )
        await self.add_cog(dismusic.Music(self, nodes=[node]))
        await self.tree.sync()
```

If your bot already syncs its command tree, load the cog before that sync.

### Choose which commands to register

By default, the cog registers all 16 commands. Replace the cog constructor in the example with either of these:

```python
dismusic.Music(self, nodes=[node], commands={"play", "skip", "queue", "leave"})
dismusic.Music(self, nodes=[node], exclude={"volume", "seek"})
```

`commands` keeps only the listed names. `exclude` removes the listed names. Use names from `dismusic.Music.COMMAND_NAMES` without the leading slash.

## Commands

| Purpose | Commands |
| --- | --- |
| Voice | `/join`, `/leave` |
| Playback | `/play`, `/pause`, `/resume`, `/skip`, `/stop`, `/seek`, `/volume`, `/nowplaying` |
| Queue | `/queue`, `/loop`, `/shuffle`, `/remove`, `/clear` |
| Filters | `/filter add`, `/filter remove`, `/filter clear`, `/filter list`, `/filter speed`, `/filter pitch` |

## Documentation

- [Getting started](https://dismusic.readthedocs.io/en/latest/getting-started.html)
- [Configuration and source plugins](https://dismusic.readthedocs.io/en/latest/configuration.html)
- [Command reference](https://dismusic.readthedocs.io/en/latest/commands.html), [player panel](https://dismusic.readthedocs.io/en/latest/panel.html) and [filters](https://dismusic.readthedocs.io/en/latest/filters.html)
- [Custom commands](https://dismusic.readthedocs.io/en/latest/custom-commands.html) and [events](https://dismusic.readthedocs.io/en/latest/events.html)
- [Changelog and upgrade notes](https://dismusic.readthedocs.io/en/latest/changelog.html)

## Development

```bash
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest tests/unit
```

With the bundled Lavalink server running, use `uv run pytest tests/integration` to run the integration suite. Build the docs with `uv run --group docs sphinx-build -W docs docs/_build/html`.

## License

[MIT](LICENSE)
