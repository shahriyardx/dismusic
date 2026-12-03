# API reference

```{eval-rst}
.. module:: dismusic

Playback
--------

.. autoclass:: dismusic.Pool
   :members:

.. autoclass:: dismusic.Player
   :members: queue, current, playing, connected, position, paused, volume, announce_channel,
             idle_timeout, max_queue_size, enqueue, skip, stop, pause, resume, seek, set_volume,
             disconnect

.. autoclass:: dismusic.Queue
   :members:

.. autoclass:: dismusic.LoopMode
   :members:

Lavalink
--------

.. autoclass:: dismusic.Node
   :members: connect, close, load_tracks, update_player, destroy_player, request, available, session_id

.. autoclass:: dismusic.Track
   :members:

.. autoclass:: dismusic.LoadResult
   :members:

Commands
--------

.. autoclass:: dismusic.Music

.. autofunction:: dismusic.commands.requires_voice
.. autofunction:: dismusic.commands.requires_player
.. autofunction:: dismusic.commands.requires_playing

Errors
------

.. automodule:: dismusic.errors
   :members:
   :show-inheritance:
```
