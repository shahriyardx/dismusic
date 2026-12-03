"""Audio filters: presets over Lavalink's ``filters`` object, combinable into one payload.

A :class:`Filter` holds a partial Lavalink filters object. Several can be active at once;
:func:`combine` merges them in order:

- ``equalizer`` gains are summed per band and clamped to Lavalink's ``-0.25..1.0``.
- Object filters (``timescale``, ``rotation``, ...) merge field by field; the later filter wins.
- Anything else is replaced by the later filter.

Lavalink reference: https://lavalink.dev/api/rest.html#filters
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

#: Lavalink's 15 equalizer bands, by index.
EQ_BANDS_HZ = (25, 40, 63, 100, 160, 250, 400, 630, 1000, 1600, 2500, 4000, 6300, 10000, 16000)
EQ_MIN_GAIN, EQ_MAX_GAIN = -0.25, 1.0

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


@dataclass(frozen=True, slots=True)
class Filter:
    """A named, partial Lavalink filters object."""

    #: Unique, lowercase identifier: letters, digits, ``-`` and ``_``, at most 32 characters.
    name: str
    #: Short, user-facing summary of the sound.
    description: str
    #: Partial Lavalink filters object, e.g. ``{"timescale": {"speed": 1.2}}``.
    payload: Mapping[str, Any] = field(hash=False, compare=False)

    def __post_init__(self) -> None:
        if not _NAME_RE.match(self.name):
            raise ValueError(
                f"Invalid filter name {self.name!r}: use 1-32 lowercase letters, digits, - or _."
            )

    @classmethod
    def speed(cls, value: float) -> Filter:
        """Change tempo without changing pitch (1.0 = normal)."""
        return cls("speed", f"Speed x{value:g}", {"timescale": {"speed": value}})

    @classmethod
    def pitch(cls, value: float) -> Filter:
        """Change pitch without changing tempo (1.0 = normal)."""
        return cls("pitch", f"Pitch x{value:g}", {"timescale": {"pitch": value}})

    @classmethod
    def volume(cls, value: float) -> Filter:
        """Scale loudness after other filters (1.0 = normal). Values above 1.0 may clip."""
        return cls("volume", f"Volume x{value:g}", {"volume": value})

    @classmethod
    def equalizer(cls, name: str, description: str, gains: Mapping[int, float]) -> Filter:
        """Build an equalizer filter from ``{band_index: gain}``."""
        bands = [{"band": band, "gain": gain} for band, gain in sorted(gains.items())]
        return cls(name, description, {"equalizer": bands})


def search(filters: Iterable[Filter], query: str, *, limit: int = 25) -> list[Filter]:
    """Rank ``filters`` against ``query`` for autocomplete.

    An empty query returns the first ``limit`` filters in order. Otherwise matches rank as: exact
    name, name prefix, name substring, then description word prefix, then description substring.
    """
    query = query.strip().lower()
    if not query:
        return list(filters)[:limit]

    def rank(flt: Filter) -> int | None:
        description = flt.description.lower()
        if flt.name == query:
            return 0
        if flt.name.startswith(query):
            return 1
        if query in flt.name:
            return 2
        if any(word.startswith(query) for word in description.split()):
            return 3
        if query in description:
            return 4
        return None

    ranked = [(r, i, f) for i, f in enumerate(filters) if (r := rank(f)) is not None]
    return [f for _, _, f in sorted(ranked, key=lambda item: item[:2])][:limit]


def combine(filters: Iterable[Filter]) -> dict[str, Any]:
    """Merge filters into one Lavalink ``filters`` payload. Later filters win conflicts."""
    result: dict[str, Any] = {}
    gains: dict[int, float] = {}

    for flt in filters:
        for key, value in flt.payload.items():
            if key == "equalizer":
                for band in value:
                    gains[band["band"]] = gains.get(band["band"], 0.0) + band["gain"]
            elif isinstance(value, Mapping):
                result[key] = {**result.get(key, {}), **value}
            else:
                result[key] = value

    if gains:
        result["equalizer"] = [
            {"band": band, "gain": round(max(EQ_MIN_GAIN, min(EQ_MAX_GAIN, gain)), 4)}
            for band, gain in sorted(gains.items())
            if gain
        ]
    return result


def speed_factor(filters: Iterable[Filter]) -> float:
    """Combined playback speed of ``filters``, for estimating position between updates."""
    timescale = combine(filters).get("timescale", {})
    return float(timescale.get("speed", 1.0)) * float(timescale.get("rate", 1.0))


# ----- presets --------------------------------------------------------------

_eq = Filter.equalizer

#: Built-in presets by name. The cog copies these; pass ``filters=`` to ``Music`` to customize.
PRESETS: dict[str, Filter] = {
    f.name: f
    for f in [
        # Equalizer
        _eq("bassboost", "Punchier lows", {0: 0.2, 1: 0.15, 2: 0.1, 3: 0.05, 4: 0.0, 5: -0.05}),
        _eq(
            "superbass",
            "Heavy, booming lows",
            {0: 0.4, 1: 0.35, 2: 0.3, 3: 0.2, 4: 0.1, 5: -0.05, 6: -0.1},
        ),
        _eq("treble", "Brighter highs", {10: 0.1, 11: 0.15, 12: 0.2, 13: 0.25, 14: 0.25}),
        _eq("vocal", "Clearer vocals", {0: -0.1, 1: -0.1, 6: 0.1, 7: 0.15, 8: 0.15, 9: 0.1}),
        _eq(
            "pop",
            "Balanced and bright",
            {0: -0.05, 1: 0.0, 4: 0.05, 6: 0.1, 7: 0.1, 8: 0.05, 12: 0.05, 13: 0.05},
        ),
        _eq(
            "rock",
            "Scooped mids, strong lows and highs",
            {0: 0.15, 1: 0.1, 2: 0.05, 6: -0.05, 7: -0.05, 11: 0.1, 12: 0.15, 13: 0.15},
        ),
        _eq(
            "electronic",
            "Deep bass and crisp highs",
            {0: 0.2, 1: 0.15, 2: 0.05, 5: -0.05, 9: 0.05, 12: 0.1, 13: 0.15, 14: 0.15},
        ),
        _eq(
            "classical",
            "Gentle and natural",
            {0: 0.05, 1: 0.05, 2: 0.05, 9: -0.05, 10: -0.05, 13: 0.05, 14: 0.05},
        ),
        _eq(
            "radio",
            "Narrow, AM-radio band",
            {
                0: -0.25,
                1: -0.25,
                2: -0.2,
                3: -0.1,
                7: 0.15,
                8: 0.2,
                9: 0.15,
                12: -0.2,
                13: -0.25,
                14: -0.25,
            },
        ),
        # Lavalink filters
        Filter("soft", "Muffled and mellow", {"lowPass": {"smoothing": 20.0}}),
        Filter("underwater", "Heavily muffled", {"lowPass": {"smoothing": 60.0}}),
        Filter("8d", "Audio circles around your head", {"rotation": {"rotationHz": 0.2}}),
        Filter(
            "karaoke",
            "Removes most center-panned vocals",
            {
                "karaoke": {
                    "level": 1.0,
                    "monoLevel": 1.0,
                    "filterBand": 220.0,
                    "filterWidth": 100.0,
                }
            },
        ),
        Filter("tremolo", "Wavering volume", {"tremolo": {"frequency": 4.0, "depth": 0.75}}),
        Filter("vibrato", "Wavering pitch", {"vibrato": {"frequency": 4.0, "depth": 0.75}}),
        Filter(
            "mono",
            "Both ears hear the same mix",
            {
                "channelMix": {
                    "leftToLeft": 0.5,
                    "leftToRight": 0.5,
                    "rightToLeft": 0.5,
                    "rightToRight": 0.5,
                }
            },
        ),
        Filter(
            "distortion",
            "Gritty, overdriven sound",
            {
                "distortion": {
                    "sinOffset": 0.0,
                    "sinScale": 1.0,
                    "cosOffset": 0.0,
                    "cosScale": 1.0,
                    "tanOffset": 0.0,
                    "tanScale": 1.0,
                    "offset": 0.0,
                    "scale": 1.2,
                }
            },
        ),
        # Timescale
        Filter("nightcore", "Faster and higher", {"timescale": {"speed": 1.2, "pitch": 1.25}}),
        Filter("vaporwave", "Slower and lower", {"timescale": {"speed": 0.85, "pitch": 0.8}}),
        Filter("slowed", "Slowed down, same pitch", {"timescale": {"speed": 0.8}}),
        Filter("chipmunk", "Very high voices", {"timescale": {"pitch": 1.6}}),
        Filter("deep", "Very low voices", {"timescale": {"pitch": 0.7}}),
        # Combos
        Filter(
            "lofi",
            "Slightly slowed and muffled",
            {"timescale": {"speed": 0.9, "pitch": 0.95}, "lowPass": {"smoothing": 15.0}},
        ),
    ]
}
