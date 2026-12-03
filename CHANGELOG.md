# Changelog

This project follows [Semantic Versioning](https://semver.org).

## 2.0.1

Requires discord.py **2.6** or newer, for Components V2.

### Added
- **Player panel.** One shared message per session, edited in place, with track details and Pause,
  Skip, Queue and Filters controls. Queue and filters open as private views. Controls follow the
  registered commands, and only listeners in the bot's channel can use them.
- **Audio filters.** 23 presets that can be stacked, plus custom speed and pitch, under the `/filter`
  group. `/filter add` searches presets by name or effect.
- Customizable presets via `Music(..., filters=...)` and `music.filter_presets`.
- `Player.search()`, `Player.ended` and the `on_dismusic_player_update` event.
- `llms.txt` in the documentation.

### Changed
- `/nowplaying` moves the player panel to the current channel. `/queue` and `/filter list` open
  private views.
- Player actions run one at a time per guild. If Lavalink rejects a change, local state is left
  unchanged.

### Fixed
- The bot starts even when Lavalink is unreachable. Nodes retry in the background.
- A `/play` that finishes after the bot has left no longer affects a later session.
- A rejected `/stop` or `/skip` no longer clears the queue.
- Two filter changes made at the same time are both applied.
- With the same song queued twice, a late end event no longer skips the second copy.
- `/play` searches on the node that will play the result.
- Commands acknowledge within Discord's 3-second window, even when Lavalink is slow.
- Joining voice fails right away, instead of after a timeout, when Lavalink rejects the connection.
- The timeout for loading large playlists is raised to 60 seconds.

## 2.0.0

Complete rewrite for discord.py 2.x and Lavalink v4.

### Breaking
- **Slash commands only.** Prefix commands are removed.
- Requires Python 3.11+, discord.py 2.5+ and a Lavalink **v4** server.
- `wavelink` is no longer used. dismusic now includes its own Lavalink v4 client.
- Configuration: pass `nodes=[dismusic.Node(uri=..., password=...)]` to `Music`, or set `bot.lavalink_nodes`
  to a list of `{"uri", "password"}` dicts. `host`/`port` keys and `bot.spotify_credentials` are gone;
  Spotify now goes through the LavaSrc plugin.
- `DisPlayer` was renamed to `Player`. Loop modes are now `off`, `track` and `queue`.
- `on_dismusic_track_end` now also receives `reason`, and `on_dismusic_track_exception` receives `exception`.
- `DISMUSIC_TIMEOUT` was replaced by `Player.idle_timeout`.

### Added
- Choose which commands to register with `Music(..., commands=...)` or `exclude=...`.
- `/stop`, `/shuffle`, `/remove` and `/clear`, and a `from` option on `/play`.
- Button-based queue pagination.
- Permission checks (Connect, Speak, full channels) and Stage channel support.
- Disconnects after inactivity, including when everyone else leaves the channel.
- Node session resuming and automatic reconnect.
- A reusable `Pool` / `Player` / `Queue` API and `requires_*` checks for custom commands.
- Type hints (`py.typed`), a test suite, and a documentation site.
