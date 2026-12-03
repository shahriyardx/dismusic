# Configuration

## Nodes

```python
dismusic.Node(
    uri="http://localhost:2333",  # http(s) base URL; the websocket URL is derived from it
    password="youshallnotpass",
    identifier="main",  # optional, for logs
    resume_timeout=60,  # seconds Lavalink keeps players alive after a disconnect
)
```

Pass several nodes to spread load. New players go to the available node with the fewest players. Nodes
that fail to connect at startup are logged and skipped. Startup fails only if **none** connect.

## Choosing commands

Register only the commands you want. Use `commands=` to list the ones to keep, or `exclude=` to list
the ones to drop:

```python
dismusic.Music(bot, nodes, commands={"play", "skip", "queue", "leave"})
dismusic.Music(bot, nodes, exclude={"volume", "seek"})
```

Names come from `dismusic.Music.COMMAND_NAMES`. An unknown name raises `ValueError`, so typos fail at
startup. Commands you leave out are never registered with Discord. Playback features such as
announcements, idle disconnect and events keep working.

:::{note}
`load_extension("dismusic")` always registers every command. To choose commands, use `add_cog` as shown
above.
:::

## Player settings

`Player` settings are class attributes. Change them once at startup:

```python
dismusic.Player.idle_timeout = 600  # seconds before leaving an idle or empty channel
dismusic.Player.max_queue_size = 500  # None for no limit
```

## Spotify and other sources

Spotify, Apple Music and Deezer need the [LavaSrc](https://github.com/topi314/LavaSrc) plugin on your
Lavalink server. Uncomment the LavaSrc blocks in `lavalink/application.yml` and add your Spotify credentials.

## Logging

dismusic logs under the `dismusic` logger:

```python
import logging

logging.getLogger("dismusic").setLevel(logging.DEBUG)
```
