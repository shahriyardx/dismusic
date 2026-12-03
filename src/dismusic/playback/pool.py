"""Node pool: the entry point for connecting to Lavalink, searching and joining voice."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Iterable

import discord

from ..errors import MustBeSameChannel, NoNodesAvailable, VoiceConnectionError
from ..lavalink import LoadResult, Node, SearchSource, build_identifier
from .player import Player

log = logging.getLogger(__name__)

VoiceChannel = discord.VoiceChannel | discord.StageChannel


class Pool:
    """Owns the Lavalink nodes for one bot and hands out players.

    Usable without the bundled cog::

        pool = Pool(bot, [Node(uri="http://localhost:2333", password="...")])
        await pool.connect()            # in setup_hook
        player = await pool.join(member.voice.channel)
        result = await pool.search("never gonna give you up")
        await player.enqueue(result.tracks[:1])
    """

    def __init__(self, client: discord.Client, nodes: Iterable[Node]) -> None:
        self.client = client
        self.nodes = list(nodes)
        self._join_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def connect(self) -> None:
        """Connect every node.

        Unreachable nodes keep retrying in the background, so the bot can start before Lavalink.
        Raises ``NoNodesAvailable`` if no nodes are configured or every node rejects its
        credentials.
        """
        if not self.nodes:
            raise NoNodesAvailable("No Lavalink nodes configured.")

        results = await asyncio.gather(
            *(node.connect(self.client, retry=True) for node in self.nodes),
            return_exceptions=True,
        )
        for node, result in zip(self.nodes, results, strict=True):
            if isinstance(result, BaseException):
                log.error("Lavalink node %s rejected the connection: %r", node.identifier, result)
        self.nodes = [n for n, r in zip(self.nodes, results, strict=True) if r is None]
        if not self.nodes:
            raise NoNodesAvailable("Every Lavalink node rejected its credentials.")

    async def close(self) -> None:
        """Disconnect every player, then close every node."""
        for node in self.nodes:
            for player in list(node.players.values()):
                await player.disconnect(force=True)
            await node.close()

    def best_node(self) -> Node:
        available = [node for node in self.nodes if node.available]
        if not available:
            raise NoNodesAvailable("The music server is unavailable right now. Try again shortly.")
        return min(available, key=lambda node: len(node.players))

    def get_player(self, guild: discord.abc.Snowflake) -> Player | None:
        for node in self.nodes:
            if player := node.players.get(guild.id):
                return player
        return None

    async def search(self, query: str, source: SearchSource = "youtube") -> LoadResult:
        """Search ``source`` for ``query``, or load it directly if it's a URL."""
        return await self.best_node().load_tracks(build_identifier(query, source))

    async def join(
        self, channel: VoiceChannel, *, announce_channel: discord.abc.Messageable | None = None
    ) -> Player:
        """Return the guild's player in ``channel``, connecting first if needed.

        Raises ``MustBeSameChannel`` if the bot is already in a different channel there.
        """
        guild = channel.guild
        # Serialize so two quick commands don't both try to connect.
        async with self._join_locks[guild.id]:
            voice_client = guild.voice_client
            if voice_client is not None:
                if not isinstance(voice_client, Player):
                    raise VoiceConnectionError("Voice is already in use by something else here.")
                if voice_client.channel != channel:
                    raise MustBeSameChannel("You must be in the same voice channel as me.")
                return voice_client

            node = self.best_node()
            try:
                player = await channel.connect(
                    cls=lambda client, ch: Player(client, ch, node=node), self_deaf=True
                )
            except (TimeoutError, discord.ClientException) as error:
                raise VoiceConnectionError("I couldn't connect to your voice channel.") from error

        player.announce_channel = announce_channel
        self.client.dispatch("dismusic_player_connect", player)
        return player
