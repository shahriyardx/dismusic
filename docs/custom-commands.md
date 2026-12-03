# Custom commands

The bundled cog is a thin layer over a reusable API. You can build your own commands on it, or skip the cog
entirely.

## With the bundled cog

```python
from discord import app_commands
from dismusic.commands import requires_voice


@bot.tree.command()
@app_commands.guild_only()
@requires_voice()
async def rickroll(interaction: discord.Interaction) -> None:
    await interaction.response.defer()
    player = await music.pool.join(interaction.user.voice.channel)
    result = await music.pool.search("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    await player.enqueue(result.tracks)
    await interaction.followup.send("Never gonna give you up")
```

## Checks

| Decorator | Passes when |
|---|---|
| `requires_voice()` | The user is in voice, and the bot is either already there or can join (permissions, user limit). |
| `requires_player()` | A player exists and the user is in its channel. |
| `requires_playing()` | The same as `requires_player()`, and a track is loaded. |

Failures raise subclasses of `MusicCheckFailure`, and every message is safe to show users.

## Without the cog

```python
pool = dismusic.Pool(bot, [dismusic.Node(uri="http://localhost:2333", password="...")])
await pool.connect()  # in setup_hook

player = await pool.join(voice_channel)  # connects, or returns the existing player
result = await pool.search("lofi", "youtube_music")
await player.enqueue(result.tracks[:1])  # starts playback if idle

player.queue.loop = dismusic.LoopMode.QUEUE
await player.skip()
await player.pause()
await player.set_volume(50)
await player.disconnect()

await pool.close()  # on shutdown
```
