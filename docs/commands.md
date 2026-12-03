# Commands

All commands are guild-only. Preconditions are checked before a command runs, and failures are sent as
ephemeral messages. You can register only some of them; see
{doc}`configuration`.

| Command | Description | Requires |
|---|---|---|
| `/play <query> [from]` | Play or queue a song, URL or playlist. `from`: YouTube (default), YouTube Music, SoundCloud, Spotify. | You in voice |
| `/join` | Join your voice channel. | You in voice |
| `/leave` | Stop, clear the queue and disconnect. | Same channel |
| `/pause` · `/resume` | Pause or resume playback. | Something playing |
| `/skip` | Skip the current track. | Something playing |
| `/stop` | Stop and clear the queue; stay connected. | Same channel |
| `/seek <seconds>` | Move forward, or backward with a negative number. | Something playing |
| `/volume <0-100>` | Set the volume. | Same channel |
| `/loop <off\|track\|queue>` | Set the loop mode. | Same channel |
| `/nowplaying` | Move the player panel to this channel. | Same channel |
| `/queue` | Browse the queue privately. | Same channel |
| `/shuffle` | Shuffle the queue. | Same channel |
| `/remove <position>` | Remove a track from the queue. | Same channel |
| `/clear` | Clear the queue; keep the current track. | Same channel |
| `/filter add\|remove\|clear\|list\|speed\|pitch` | Audio filters, see {doc}`filters`. | Same channel |

## Behaviour

- **Player panel**: one shared message per session shows the current track and holds the controls. It
  is edited in place rather than re-posted, see {doc}`panel`.
- **Idle disconnect**: the player leaves after 5 minutes with nothing playing or no listeners
  (see {doc}`configuration`).
- **Loop modes**: `track` repeats the current track, and `/skip` still moves on. `queue` sends finished tracks
  to the back of the queue. A track that fails to load is never repeated.
- **Queue limit**: 1000 tracks per guild by default. Larger playlists are truncated, and the reply says so.
- **Stage channels**: the bot unsuppresses itself if it can, otherwise it requests to speak.
