"""Typed views over Lavalink v4 REST/websocket payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

LoadType = Literal["track", "playlist", "search", "empty", "error"]
SearchSource = Literal["youtube", "youtube_music", "soundcloud", "spotify"]

SEARCH_PREFIXES: dict[SearchSource, str] = {
    "youtube": "ytsearch",
    "youtube_music": "ytmsearch",
    "soundcloud": "scsearch",
    "spotify": "spsearch",  # requires the LavaSrc plugin on the Lavalink server
}


def build_identifier(query: str, source: SearchSource = "youtube") -> str:
    """URLs are loaded as-is; anything else becomes a search on ``source``."""
    query = query.strip().strip("<>")
    if query.startswith(("http://", "https://")):
        return query
    return f"{SEARCH_PREFIXES[source]}:{query}"


@dataclass(frozen=True, slots=True)
class Track:
    encoded: str
    identifier: str
    title: str
    author: str
    length: int  # milliseconds
    uri: str | None
    artwork_url: str | None
    source_name: str
    is_stream: bool
    is_seekable: bool

    @classmethod
    def from_payload(cls, data: dict[str, Any]) -> Track:
        info = data["info"]
        return cls(
            encoded=data["encoded"],
            identifier=info["identifier"],
            title=info["title"],
            author=info["author"],
            length=info["length"],
            uri=info.get("uri"),
            artwork_url=info.get("artworkUrl"),
            source_name=info["sourceName"],
            is_stream=info["isStream"],
            is_seekable=info["isSeekable"],
        )


@dataclass(frozen=True, slots=True)
class LoadResult:
    load_type: LoadType
    tracks: list[Track] = field(default_factory=list)
    playlist_name: str | None = None
    error: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> LoadResult:
        load_type: LoadType = payload["loadType"]
        data: Any = payload.get("data")

        if load_type == "track":
            return cls(load_type, [Track.from_payload(data)])
        if load_type == "search":
            return cls(load_type, [Track.from_payload(t) for t in data])
        if load_type == "playlist":
            tracks = [Track.from_payload(t) for t in data["tracks"]]
            return cls(load_type, tracks, playlist_name=data["info"]["name"])
        if load_type == "error":
            return cls(load_type, error=data.get("message") or data.get("cause"))
        return cls(load_type)
