# Events

dismusic dispatches these events on your bot. Listen with `@bot.listen()` or `@commands.Cog.listener()`.

| Event | Arguments | When |
|---|---|---|
| `on_dismusic_player_connect` | `player` | The bot joined a voice channel. |
| `on_dismusic_player_stop` | `player` | The player disconnected for any reason, including kicks and idle timeouts. |
| `on_dismusic_track_start` | `player, track` | A track started playing. |
| `on_dismusic_player_update` | `player` | Player state changed: track, queue, pause, seek, volume or filters. The panel refreshes on it. |
| `on_dismusic_track_end` | `player, track, reason` | A track ended. `reason` is Lavalink's: `finished`, `loadFailed`, `stopped`, `replaced` or `cleanup`. |
| `on_dismusic_track_exception` | `player, track, exception` | A track errored. `exception` is Lavalink's exception object. |
| `on_dismusic_track_stuck` | `player, track` | A track got stuck; the player moves on. |
| `on_dismusic_track_skip` | `player` | `/skip` was used. |
| `on_dismusic_player_pause` | `player` | `/pause` was used. |
| `on_dismusic_player_resume` | `player` | `/resume` was used. |
| `on_dismusic_player_seek` | `player, old_ms, new_ms` | `/seek` was used. |

```python
@bot.listen()
async def on_dismusic_track_start(player: dismusic.Player, track: dismusic.Track) -> None:
    print(f"{player.guild.name}: now playing {track.title}")
```
