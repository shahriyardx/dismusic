"""Track queue with loop modes. Pure data structure: no I/O, no Discord."""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Iterable, Iterator
from enum import StrEnum

from ..lavalink import Track


class LoopMode(StrEnum):
    OFF = "off"
    TRACK = "track"
    QUEUE = "queue"


class Queue:
    """Upcoming tracks plus the current one.

    ``advance()`` is the single place that decides what plays next, so loop semantics live here.
    """

    def __init__(self, *, max_size: int | None = None) -> None:
        self.current: Track | None = None
        self.loop = LoopMode.OFF
        self.max_size = max_size
        self._upcoming: deque[Track] = deque()

    def __len__(self) -> int:
        return len(self._upcoming)

    def __iter__(self) -> Iterator[Track]:
        return iter(self._upcoming)

    def __getitem__(self, index: int) -> Track:
        return self._upcoming[index]

    def add(self, tracks: Iterable[Track]) -> int:
        """Append tracks, truncating at ``max_size``. Returns how many were added."""
        tracks = list(tracks)
        if self.max_size is not None:
            tracks = tracks[: max(0, self.max_size - len(self._upcoming))]
        self._upcoming.extend(tracks)
        return len(tracks)

    def advance(self, *, finished: bool = True, skipping: bool = False) -> Track | None:
        """Move to and return the next track, or ``None`` when the queue is exhausted.

        ``finished=False`` means the current track failed; it is never repeated or re-queued,
        so a broken track can't loop forever. ``skipping=True`` bypasses track-loop.
        """
        previous = self.current
        if previous is not None and finished:
            if self.loop is LoopMode.TRACK and not skipping:
                return previous
            if self.loop is LoopMode.QUEUE:
                self._upcoming.append(previous)

        self.current = self._upcoming.popleft() if self._upcoming else None
        return self.current

    def snapshot(self) -> tuple[Track | None, list[Track]]:
        """Capture current and upcoming tracks, to undo a change that Lavalink rejected."""
        return self.current, list(self._upcoming)

    def restore(self, state: tuple[Track | None, list[Track]]) -> None:
        self.current, upcoming = state
        self._upcoming = deque(upcoming)

    def shuffle(self) -> None:
        random.shuffle(self._upcoming)

    def remove(self, index: int) -> Track:
        """Remove and return the upcoming track at ``index`` (0-based)."""
        track = self._upcoming[index]
        del self._upcoming[index]
        return track

    def clear(self) -> None:
        self._upcoming.clear()

    @property
    def duration(self) -> int:
        """Total length of upcoming tracks in milliseconds."""
        return sum(track.length for track in self._upcoming)
