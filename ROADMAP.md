# Roadmap

Planned work, roughly in priority order. Each item lists why it matters and its rough size
(S, M or L). Suggestions and pull requests are welcome in the issue tracker.

## Next

| Feature | Why | Size |
|---|---|---|
| **DJ permissions and vote-skip** | Stop any listener from skipping, stopping or clearing for everyone. An optional DJ role (plus Manage Channels and "alone with the bot") would gate the destructive commands, and everyone else gets `/voteskip`. | M |
| **Player controls** | Buttons under the now-playing message (pause, skip, loop, stop) that update in place, instead of a new message per track. | M |
| **`/search` picker** | Show the top 5 results in a select menu, so users pick the right version instead of getting the first hit. | S |
| **Queue editing** | `/move`, `/skipto`, `/previous` (with play history) and `/replay`. | S |
| **Autoplay** | When the queue runs out, keep playing related tracks (YouTube Mix or LavaSrc recommendations). Opt-in per guild. | M |

## Later

| Feature | Why | Size |
|---|---|---|
| **Per-guild settings** | Default volume, announce channel, idle timeout, a "24/7" mode and the DJ role, with a small storage interface (memory by default, plug in your own database). | M |
| **Node failover** | When a node dies for good, move its players to a healthy node, keeping track and position. Today they wait for that node to come back. | M |
| **Resume after restart** | Save queues and positions on shutdown, and restore them when the bot starts again. Builds on per-guild storage. | L |
| **Lyrics** | `/lyrics` via the LavaLyrics plugin, with the current line highlighted. | S |
| **Localization** | Translate command names and messages with discord.py's `app_commands.Translator`. | M |
| **Filter presets in settings** | Let guilds save their own filter combinations as named presets. | S |
| **Diagnostics** | `/music status` for admins: node health, latency, players and memory. | S |

## Done

- 2.1: 23 stackable audio filters, a `/filter` group with search, and a filter registry you can extend.
- 2.0: discord.py 2.x rewrite with slash commands, a built-in Lavalink v4 client, and a choice of which
  commands to register.
