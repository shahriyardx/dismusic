from factories import make_track

from dismusic import LoopMode, Queue

A, B, C = make_track("a"), make_track("b"), make_track("c")


def queue_with(*tracks, loop=LoopMode.OFF, current=None) -> Queue:
    queue = Queue()
    queue.add(tracks)
    queue.loop = loop
    queue.current = current
    return queue


def test_advance_in_order_then_exhausts() -> None:
    queue = queue_with(A, B)
    assert [queue.advance(), queue.advance(), queue.advance()] == [A, B, None]
    assert queue.current is None


def test_track_loop_repeats_finished_track() -> None:
    queue = queue_with(B, loop=LoopMode.TRACK, current=A)
    assert queue.advance() == A
    assert list(queue) == [B]


def test_track_loop_skip_moves_on() -> None:
    queue = queue_with(B, loop=LoopMode.TRACK, current=A)
    assert queue.advance(skipping=True) == B


def test_queue_loop_requeues_finished_and_skipped() -> None:
    queue = queue_with(B, loop=LoopMode.QUEUE, current=A)
    assert queue.advance() == B
    assert queue.advance(skipping=True) == A
    assert list(queue) == [B]


def test_queue_loop_single_track_keeps_playing() -> None:
    queue = queue_with(loop=LoopMode.QUEUE, current=A)
    assert queue.advance() == A


def test_failed_track_never_repeats_or_requeues() -> None:
    for loop in LoopMode:
        queue = queue_with(B, loop=loop, current=A)
        assert queue.advance(finished=False) == B, loop
        assert A not in list(queue), loop


def test_max_size_truncates() -> None:
    queue = Queue(max_size=2)
    assert queue.add([A, B, C]) == 2
    assert queue.add([C]) == 0
    assert list(queue) == [A, B]


def test_remove_clear_duration_and_shuffle() -> None:
    queue = queue_with(A, B, C)
    assert queue.duration == 3 * 180_000
    assert queue.remove(1) == B and list(queue) == [A, C]
    queue.shuffle()
    assert sorted(t.identifier for t in queue) == ["a", "c"]
    queue.clear()
    assert len(queue) == 0 and not queue
