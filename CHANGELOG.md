# Changelog

This project follows [Semantic Versioning](https://semver.org).

## 2.1.0

### Added
- Audio filters: 23 presets (bass boost, nightcore, 8D, karaoke and more), plus custom speed and
  pitch. They stack, stay on across tracks and survive Lavalink reconnects.
- A `/filter` command group: `add`, `remove`, `clear`, `list`, `speed` and `pitch`. `/filter add`
  searches presets by name or effect, so there is no limit on how many presets you register.
- `Music(..., filters=...)` and `music.filter_presets` to extend or replace the presets.
- `Player.add_filter`, `remove_filter`, `set_filters` and `clear_filters`, the `Filter` class and
  `PRESETS` for use in code.
- `/nowplaying` shows the active filters, and position tracking accounts for speed changes.

### Fixed
- The bot no longer fails to start when Lavalink is down. Nodes keep retrying in the background, and
  commands reply "the music server is unavailable" until a node connects. A wrong password still fails
  at startup.
- Commands that call Lavalink now reply within Discord's 3-second window, even when Lavalink is slow.
- Joining voice fails right away, instead of after a 30-second wait, when Lavalink rejects the voice
  connection.
- With the same song queued twice, a late "track ended" event from the first copy could skip the second.
  Each play now carries its own ID.
- Loading large playlists no longer hits the 15-second request timeout (it is now 60 seconds).
- `/filter speed 1` and `/filter pitch 1` no longer say they reset a filter that wasn't on.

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
