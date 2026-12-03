# Changelog

This project follows [Semantic Versioning](https://semver.org).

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
