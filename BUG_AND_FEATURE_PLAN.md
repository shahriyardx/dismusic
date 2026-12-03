# dismusic bug fixes and feature plan

Start with playback consistency. Two people using commands in the same voice channel can leave the bot showing a different track or playback state from Lavalink. Fix these cases before adding more controls that change the queue.

## Review scope

Reviewed the local working tree on 2026-12-03, including the in-progress audio filters. The latest unit run passed all 68 tests. Findings 1–4 below were reproduced with the repository’s fake Lavalink node. Findings 5–6 follow from the command paths and need integration coverage. Live Discord voice playback was outside this review.

## Bugs and acceptance tests

### 1. A pending search can start playback after the bot leaves

**High priority.** A listener starts a slow search with `/play`. Another listener runs `/leave`. When the search returns, the first command still has the old player and can send a playback request for that guild. In a local reproduction, a destroyed player sent a track update even though the node had removed the player from its registry. If the guild has since rejoined on that node, the stale command can affect the new session.

**Fix and test.** Reject playback on a destroyed player and recheck the guild’s player identity after search. Delay a search, disconnect, rejoin, then release the search. The old command should report that the session ended and send zero player updates. See [the play command](src/dismusic/commands/music.py) and [Player.enqueue](src/dismusic/playback/player.py).

### 2. A rejected stop discards the local queue

**High priority.** `Player.stop` clears the current track and upcoming queue before Lavalink acknowledges the stop. When the fake node rejected that request, the bot reported no current track while the last accepted node update still selected the previous track. Losing the upcoming queue also prevents a straightforward retry.

**Fix and test.** Serialize the stop with other playback changes. Commit the local state change after acknowledgement. For a timeout where delivery is uncertain, reconcile with Lavalink. Test both a rejected stop with upcoming tracks and a successful retry. See [Player.stop and Player._start](src/dismusic/playback/player.py).

### 3. A late end event can skip a second copy of the same song

**High priority.** Queue A, A, B. Skip from the first A to the second A, then deliver the first A’s delayed finish event. The player compares track values, so both copies match and the queue jumps to B. The existing stale-event test uses distinct tracks and misses this case.

**Fix and test.** Give each playback start its own identifier, pass it through Lavalink track user data, and match returned events to that identifier. Verify the identifier round trip against Lavalink. In the A, A, B test, only the second A’s own finish event should advance to B. See [Player._on_event](src/dismusic/playback/player.py) and [player tests](tests/unit/test_player.py).

### 4. Simultaneous filter additions lose one listener’s change

**Medium priority, in-progress filter feature.** Two concurrent additions of different presets both read the same starting filter list. In a reproduction with `8d` and `soft`, both calls succeeded but only `soft` remained active.

**Fix and test.** Serialize the filter read, modification, node update, and local commit per player. Apply the same ordering to removal and clear. Run two additions concurrently and assert that the final local state and the last Lavalink payload both contain the two effects. See [Player.add_filter and Player.set_filters](src/dismusic/playback/player.py).

### 5. Slow player updates can expire a Discord interaction

**Medium priority.** Commands including `/pause`, `/skip`, and `/volume` wait for Lavalink before acknowledging the interaction. The client allows a 15-second REST request. A four-second response can therefore change playback after Discord’s initial three-second response window closes, leaving the listener unsure whether the action worked.

**Fix and test.** Defer the interaction before the network call and send the result as a follow-up. Cover both a delayed success and a delayed node error. Each should acknowledge promptly and deliver one final result. See [command handlers](src/dismusic/commands/music.py) and [Node.request](src/dismusic/lavalink/node.py).

### 6. Search can use a different node from playback

**Medium priority for multi-node bots.** After joining node A, `/play` calls `Pool.search`, which selects the least-loaded node again. If node B is idle and lacks A’s Spotify plugin, a Spotify search can fail even though the guild’s player supports it. The reverse mismatch can load a track the player cannot decode.

**Fix and test.** Resolve a guild’s search on its player’s node. Keep load-balanced search available for callers without a player. Set up two fake nodes with different source support and verify that a guild on A searches and plays on A. See [Music.play](src/dismusic/commands/music.py) and [Pool.search](src/dismusic/playback/pool.py).

## Feature candidates

| Order | Feature | First useful version | Acceptance check |
| --- | --- | --- | --- |
| 1 | Search result picker | Add an opt-in slash command that lets the requester choose from the first five results. Reuse the current search and enqueue paths. | Selecting the third result queues it exactly once. Expired selections and selections made after leaving voice queue nothing. |
| 2 | Queue reordering | Add an optional `/move from to` command using the same one-based positions as `/remove`. | Moving the last upcoming track to the front preserves every other track’s order and leaves the current track playing. |
| 3 | Requester attribution | Record who queued each entry and show the requester in the queue view. Store attribution on the entry so repeated requests for the same song stay distinct. | Two listeners can queue the same song and each copy retains the correct requester after shuffle and reorder. |

Prioritize fixes 1–3 together because they affect the same playback transitions. Address fix 4 before releasing the filter changes. The search picker is the strongest first feature because the existing search already returns multiple results while the bundled play command always takes the first one.
