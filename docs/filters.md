# Filters

Filters change how playback sounds: bass boost, nightcore, 8D, karaoke and more. Lavalink applies them on
the server, so they cost your bot nothing. Filters **stack**, **stay on across tracks**, and **survive
Lavalink reconnects**.

## Commands

| Command | What it does |
|---|---|
| `/filter add <preset>` | Apply a preset on top of the active filters. Search by name or effect. |
| `/filter remove <name>` | Remove one active filter. Autocompletes from the active filters. |
| `/filter clear` | Remove every filter. |
| `/filter list` | Show the active filters and every preset (only you see the reply). |
| `/filter speed <0.25-3.0>` | Change tempo, keeping pitch. `1.0` resets it. |
| `/filter pitch <0.25-3.0>` | Change pitch, keeping tempo. `1.0` resets it. |

You must be in the bot's voice channel to use them. Active filters also appear in `/nowplaying`.

### Searching

`/filter add` autocompletes:

- With nothing typed, it lists the first 25 presets in order (Discord shows at most 25 suggestions).
- As you type, it searches every preset and ranks the matches: exact name, then names that start with
  what you typed, then names that contain it, then descriptions. Typing `bass` shows `bassboost` and
  `superbass`; typing `vocals` finds `vocal` and `karaoke`.
- Active filters are marked with ✓. Adding one again moves it to the top of the stack.

Since the suggestions are searched rather than fixed, you can register any number of presets.

## Presets

```{include} _generated/presets.md
```

Equalizer presets adjust some of Lavalink's 15 bands. The band frequencies are 25, 40, 63, 100, 160,
250, 400, 630, 1k, 1.6k, 2.5k, 4k, 6.3k, 10k and 16k Hz.

## How stacking works

Active filters are merged in the order they were applied:

- **Equalizer**: gains add up per band and are clamped to Lavalink's range of −0.25 to 1.0.
  `bassboost` + `treble` boosts both ends, and `bassboost` + `superbass` boosts the lows even more.
- **Effects of the same kind** (`timescale`, `lowPass`, `rotation`, ...) merge field by field, and the
  newest wins. `nightcore` followed by `/filter speed 1.5` keeps nightcore's pitch and uses speed 1.5.
- **Re-adding an active filter** moves it to the top, so it wins any conflict again.

Speed changes are taken into account for the position shown in `/nowplaying`, and `/seek` still works.

:::{tip}
Combinations worth trying: `vaporwave` + `soft`, `nightcore` + `bassboost`, `8d` + `superbass`.
:::

## Server requirements

Every filter is enabled in Lavalink by default. If a filter doesn't work, check that it isn't turned off
under `lavalink.server.filters` in your `application.yml`. The bundled `lavalink/application.yml` lists
them all explicitly.

## Using filters in code

```python
from dismusic import PRESETS, Filter

await player.add_filter(PRESETS["nightcore"])
await player.add_filter(Filter.speed(1.1))  # value-based filters
await player.add_filter(Filter.pitch(0.9))
await player.add_filter(Filter.volume(0.8))
await player.remove_filter("nightcore")
await player.set_filters([PRESETS["8d"], PRESETS["soft"]])  # replace all
await player.clear_filters()

player.filters  # {"8d": Filter(...), "soft": Filter(...)}, in applied order
```

### Custom filters

A `Filter` is a name, a description and a partial
[Lavalink filters object](https://lavalink.dev/api/rest.html#filters):

```python
telephone = Filter(
    "telephone",
    "Tinny phone line",
    {"lowPass": {"smoothing": 5.0}, "channelMix": {"leftToRight": 0.5, "rightToLeft": 0.5}},
)
await player.add_filter(telephone)

warm = Filter.equalizer("warm", "Warmer mids", {4: 0.1, 5: 0.1, 6: 0.05})
```

### Adding presets to `/filter add`

Pass `filters=` to the cog. It replaces the preset list for that cog, so include `PRESETS` to keep the
built-in ones:

```python
from dismusic import PRESETS, Filter, Music

telephone = Filter("telephone", "Tinny phone line", {"lowPass": {"smoothing": 5.0}})

Music(bot, nodes, filters=[*PRESETS.values(), telephone])  # built-ins + yours
Music(bot, nodes, filters=[PRESETS["bassboost"], telephone])  # only these two
```

The list can also change while the bot runs, and autocomplete picks up changes immediately:

```python
music.filter_presets["telephone"] = telephone
del music.filter_presets["chipmunk"]
```

Filter names must be unique, 1-32 characters long, and use only lowercase letters, digits, `-` and `_`.
Invalid or duplicate names raise `ValueError` at startup.
