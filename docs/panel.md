# Player panel

Each voice session has one shared player message, built with Discord's Components V2. It shows what is
playing and holds the controls. Queue and filter views open privately, so each listener can browse them
without affecting anyone else.

## Shared player

The panel shows:
- the track title, artist, artwork and position;
- the next track;
- volume, loop mode and active filters;
- **Pause/Resume**, **Skip**, **Queue** and **Filters** buttons.

- It is posted when the first track starts, in the channel where playback was started.
- It is **edited in place** whenever the track, queue, pause state, position, volume, loop or filters
  change. Updates are coalesced to at most one edit per second, which keeps within Discord's rate limits.
- `/nowplaying` moves the panel to the current channel and deletes the old one.
- When the session ends, the panel turns into a "session ended" card with no controls.

### Who can use the controls

Only listeners in the bot's voice channel can use the buttons. Everyone else gets a private hint telling
them which channel to join. A panel never controls a later session: after the bot leaves and rejoins,
the old panel's buttons stop working.

### Controls follow your commands

A button only appears if its commands are registered:

| Button | Requires |
|---|---|
| Pause/Resume | `pause` and `resume` |
| Skip | `skip` |
| Queue | `queue` |
| Filters | `filter` |

For example, `Music(bot, nodes, exclude={"skip"})` hides **Skip**.

## Private queue

**Queue** (or `/queue`) opens a private view: the current track, then the upcoming tracks numbered from
1, matching `/remove`. Ten tracks show per page. Only the listener who opened the view can turn its
pages. **Back to player** jumps to the shared panel.

The view is a snapshot: its pages stay stable while the queue changes. Open it again to see updates.

## Private filters

**Filters** (or `/filter list`) opens a private view with:
- the active filters;
- an **Add a preset** menu (active presets are marked ✅);
- a **Remove a filter** menu and a **Clear all** button, while any filter is active.

Changes follow the stacking rules in {doc}`filters`, and the shared panel updates. A menu holds at most
25 presets. With more registered, use `/filter add`, which searches all of them.

## Requirements

Components V2 needs **discord.py 2.6 or newer**. The panel uses no privileged intents.

## In custom code

The cog's `PanelManager` is available as `music.panels`:

```python
music.panels.refresh(player)  # schedule an update after changing state yourself
await music.panels.post(player, channel)  # post a fresh panel somewhere
```

`Player` methods (`enqueue`, `skip`, `pause`, `set_volume`, filters...) dispatch
`on_dismusic_player_update`, which refreshes the panel automatically. Changing `player.queue` directly
(for example with `shuffle()`) does not, so call `refresh` yourself.
