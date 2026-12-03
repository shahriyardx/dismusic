# dismusic

**Slash-command music for [discord.py](https://discordpy.readthedocs.io), powered by [Lavalink](https://lavalink.dev) v4.**

Add one cog and your bot gets `/play`, `/queue`, `/loop`, `/seek` and the rest. YouTube, YouTube Music,
SoundCloud and Spotify are supported. Audio runs on Lavalink, so your bot process never touches it.
dismusic talks to Lavalink directly, with no extra client library in between.

```python
import dismusic


async def setup_hook(self):
    node = dismusic.Node(uri="http://localhost:2333", password="youshallnotpass")
    await self.add_cog(dismusic.Music(self, nodes=[node]))
```


For AI assistants, a condensed guide is available at [`/llms.txt`](https://dismusic.readthedocs.io/en/latest/llms.txt).

```{toctree}
:maxdepth: 2
:caption: Guide

getting-started
commands
panel
filters
configuration
events
custom-commands
```

```{toctree}
:maxdepth: 2
:caption: Reference

api
architecture
roadmap
changelog
```
