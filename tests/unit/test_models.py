from factories import track_payload

from dismusic.lavalink import LoadResult, Track, build_identifier
from dismusic.ui import format_duration, queue_embed


def test_track_result() -> None:
    result = LoadResult.from_payload({"loadType": "track", "data": track_payload("a")})
    assert [t.identifier for t in result.tracks] == ["a"]
    assert result.tracks[0].encoded == "enc-a"


def test_search_result() -> None:
    data = [track_payload("a"), track_payload("b")]
    result = LoadResult.from_payload({"loadType": "search", "data": data})
    assert [t.identifier for t in result.tracks] == ["a", "b"]


def test_playlist_result() -> None:
    payload = {
        "loadType": "playlist",
        "data": {
            "info": {"name": "Mix", "selectedTrack": -1},
            "pluginInfo": {},
            "tracks": [track_payload("a"), track_payload("b")],
        },
    }
    result = LoadResult.from_payload(payload)
    assert result.playlist_name == "Mix"
    assert len(result.tracks) == 2


def test_empty_and_error_results() -> None:
    assert LoadResult.from_payload({"loadType": "empty", "data": None}).tracks == []
    error = LoadResult.from_payload(
        {"loadType": "error", "data": {"message": "blocked", "severity": "common", "cause": "x"}}
    )
    assert error.error == "blocked"
    assert error.tracks == []


def test_format_duration() -> None:
    assert format_duration(0) == "0:00"
    assert format_duration(65_000) == "1:05"
    assert format_duration(3_600_000 + 61_000) == "1:01:01"


def test_queue_embed_pages() -> None:
    tracks = [Track.from_payload(track_payload(str(i))) for i in range(23)]
    first, last = queue_embed(tracks, 0), queue_embed(tracks, 2)
    assert first.description is not None and first.description.count("\n") == 9
    assert last.description is not None and last.description.startswith("`21.`")
    assert last.footer.text is not None and last.footer.text.startswith("Page 3/3 · 23 tracks")


def test_build_identifier() -> None:
    assert build_identifier("lofi") == "ytsearch:lofi"
    assert build_identifier("  lofi ", "soundcloud") == "scsearch:lofi"
    assert build_identifier("<https://youtu.be/x>", "spotify") == "https://youtu.be/x"
