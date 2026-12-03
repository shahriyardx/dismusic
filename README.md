# dismusic

[![CI](https://github.com/shahriyardx/dismusic/actions/workflows/ci.yml/badge.svg)](https://github.com/shahriyardx/dismusic/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dismusic)](https://pypi.org/project/dismusic)
[![Python](https://img.shields.io/pypi/pyversions/dismusic)](https://pypi.org/project/dismusic)
[![Docs](https://readthedocs.org/projects/dismusic/badge/?version=latest)](https://dismusic.readthedocs.io)
[![Downloads](https://static.pepy.tech/badge/dismusic)](https://pepy.tech/project/dismusic)

Slash-command music for [discord.py](https://github.com/Rapptz/discord.py), powered by
[Lavalink](https://lavalink.dev) v4. It supports YouTube, YouTube Music, SoundCloud and Spotify (via LavaSrc).

**[Documentation](https://dismusic.readthedocs.io)**

## Quickstart

```bash
uv add dismusic                                 # or: pip install dismusic
docker compose -f lavalink/compose.yml up -d    # from this repo: Lavalink 4 + YouTube plugin
```

```python
import discord
from discord.ext import commands

import dismusic


class Bot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default())

    async def setup_hook(self) -> None:
        node = dismusic.Node(uri="http://localhost:2333", password="youshallnotpass")
        await self.add_cog(dismusic.Music(self, nodes=[node]))
        await self.tree.sync()


Bot().run("TOKEN")
```

## Commands

`/play` `/join` `/leave` `/pause` `/resume` `/skip` `/stop` `/seek` `/volume` `/loop` `/nowplaying`
`/queue` `/shuffle` `/remove` `/clear`

See the [command reference](https://dismusic.readthedocs.io/en/latest/commands.html),
[events](https://dismusic.readthedocs.io/en/latest/events.html) and how to
[build your own commands](https://dismusic.readthedocs.io/en/latest/custom-commands.html).

## Development

```bash
uv sync                                         # install with dev tools
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest tests/unit                        # fast, no network
docker compose -f lavalink/compose.yml up -d
uv run pytest                                   # + integration tests against real Lavalink
uv run --group docs sphinx-autobuild docs docs/_build/html
```

## License

MIT
