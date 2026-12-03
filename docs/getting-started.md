# Getting started

## Requirements

- Python 3.11+
- discord.py 2.6+
- A [Lavalink v4](https://lavalink.dev) server. The repository ships a ready-made Docker setup.

## Install

```bash
uv add dismusic          # or: pip install dismusic
```

## Run Lavalink

```bash
git clone https://github.com/shahriyardx/dismusic
cd dismusic/lavalink
docker compose up -d     # Lavalink 4 + YouTube plugin on http://localhost:2333
```

The default password is `youshallnotpass`. Set `LAVALINK_PASSWORD` to change it.

## Add the cog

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

:::{important}
Add the cog in `setup_hook` (or later). Lavalink needs the bot's user ID, which is only known after login.
:::

### As an extension

If you prefer `load_extension`, set the nodes on the bot first:

```python
self.lavalink_nodes = [{"uri": "http://localhost:2333", "password": "youshallnotpass"}]
await self.load_extension("dismusic")
```

## Syncing commands

`tree.sync()` registers commands globally, which can take a while to appear. While developing, sync to one
guild for instant updates:

```python
guild = discord.Object(id=123456789)
self.tree.copy_global_to(guild=guild)
await self.tree.sync(guild=guild)
```

## Intents and permissions

`discord.Intents.default()` is enough; no privileged intents are needed. In the voice channel the bot needs
**View Channel**, **Connect** and **Speak**. `/play` reports any that are missing.
