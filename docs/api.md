# API reference

```{eval-rst}
.. module:: dismusic

Playback
--------

.. autoclass:: dismusic.Pool
   :members:

.. autoclass:: dismusic.Player
   :members: queue, current, playing, connected, ended, position, paused, volume,
             announce_channel, idle_timeout, max_queue_size, filters, search, enqueue, skip, stop,
             pause, resume, seek, set_volume, add_filter, remove_filter, set_filters,
             clear_filters, disconnect

.. autoclass:: dismusic.Queue
   :members:

.. autoclass:: dismusic.LoopMode
   :members:

.. autoclass:: dismusic.Filter
   :members:

.. autodata:: dismusic.playback.filters.PRESETS
   :no-value:

.. autofunction:: dismusic.playback.filters.combine

Lavalink
--------

.. autoclass:: dismusic.Node
   :members: connect, close, load_tracks, update_player, destroy_player, request, available, session_id

.. autoclass:: dismusic.Track
   :members:

.. autoclass:: dismusic.LoadResult
   :members:

Panels
------

.. autoclass:: dismusic.ui.PanelManager
   :members: refresh_delay, controls, refresh, post, adopt, end, panel_url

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
