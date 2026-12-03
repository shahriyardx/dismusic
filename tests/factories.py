"""Builders for Lavalink payloads and fake discord.py objects used across tests."""

from __future__ import annotations

from typing import Any

from dismusic import Track


def track_payload(
    identifier: str = "abc", *, title: str = "Song", length: int = 180_000
) -> dict[str, Any]:
    return {
        "encoded": f"enc-{identifier}",
        "info": {
            "identifier": identifier,
            "isSeekable": True,
            "author": "Artist",
            "length": length,
            "isStream": False,
            "position": 0,
            "title": title,
            "uri": f"https://example.com/{identifier}",
            "artworkUrl": None,
            "isrc": None,
            "sourceName": "youtube",
        },
        "pluginInfo": {},
        "userData": {},
    }


def make_track(identifier: str, *, length: int = 180_000) -> Track:
    return Track.from_payload(track_payload(identifier, length=length))


def end_event(track: Track, reason: str) -> dict[str, Any]:
    return {"type": "TrackEndEvent", "track": track_payload(track.identifier), "reason": reason}
