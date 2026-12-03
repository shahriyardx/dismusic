# Architecture

```text
dismusic/
├── lavalink/     Lavalink v4 protocol: Node (websocket + REST), Track, LoadResult
├── playback/     Pool (nodes, join, search), Player (VoiceProtocol), Queue (loop logic)
├── ui/           Components V2 panels (player, queue, filters) and formatting
├── commands/     the Music cog and reusable checks
└── errors.py     DismusicError hierarchy
```

Each layer only imports the layers above it in this list. `lavalink` knows nothing about playback, and
`playback` knows nothing about slash commands.

## Voice flow

1. `Pool.join` calls `channel.connect(cls=Player)`. discord.py sends the voice state update to Discord.
2. Discord answers with `VOICE_STATE_UPDATE` (session ID) and `VOICE_SERVER_UPDATE` (token, endpoint).
   discord.py forwards both to `Player`.
3. Once it has both, `Player` sends `{token, endpoint, sessionId, channelId}` to Lavalink.
   From then on, Lavalink streams the audio itself.

## Reliability

- **Websocket drops**: the node reconnects with exponential backoff, up to 60 s. It sends `Session-Id`, so
  Lavalink resumes the session and players keep playing. If the session expired, players are re-created
  with their current track, position, volume and voice state.
- **Event races**: a late `TrackEndEvent` for a track the player has already left is ignored. Only
  `finished` and `loadFailed` move the queue forward.
- **Concurrency**: joins are serialized per guild. The current track is set before any network call, so
  two quick `/play`s never replace each other.
- **Shutdown**: unloading the cog disconnects every player, then closes the nodes.
