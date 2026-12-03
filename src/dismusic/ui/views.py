"""Interactive components."""

from __future__ import annotations

import contextlib
from collections.abc import Sequence

import discord

from ..lavalink import Track
from .embeds import PAGE_SIZE, queue_embed


class QueueView(discord.ui.View):
    """Button paginator for the queue, usable only by the member who opened it."""

    def __init__(self, author: discord.abc.User, tracks: Sequence[Track]) -> None:
        super().__init__(timeout=120)
        self.author = author
        # Snapshot so pages stay stable while the live queue changes.
        self.tracks = list(tracks)
        self.page = 0
        self.last_page = max(0, (len(self.tracks) - 1) // PAGE_SIZE)
        self.message: discord.InteractionMessage | None = None
        self._sync_buttons()

    def embed(self) -> discord.Embed:
        return queue_embed(self.tracks, self.page)

    def _sync_buttons(self) -> None:
        self.first.disabled = self.previous.disabled = self.page == 0
        self.next.disabled = self.last.disabled = self.page == self.last_page

    async def _show(self, interaction: discord.Interaction, page: int) -> None:
        self.page = page
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(
                "Run `/queue` yourself to browse it.", ephemeral=True
            )
            return False
        return True

    async def on_timeout(self) -> None:
        if self.message:
            with contextlib.suppress(discord.HTTPException):
                await self.message.edit(view=None)

    @discord.ui.button(emoji="⏮️", style=discord.ButtonStyle.secondary)
    async def first(
        self, interaction: discord.Interaction, _: discord.ui.Button[QueueView]
    ) -> None:
        await self._show(interaction, 0)

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def previous(
        self, interaction: discord.Interaction, _: discord.ui.Button[QueueView]
    ) -> None:
        await self._show(interaction, self.page - 1)

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, _: discord.ui.Button[QueueView]) -> None:
        await self._show(interaction, self.page + 1)

    @discord.ui.button(emoji="⏭️", style=discord.ButtonStyle.secondary)
    async def last(self, interaction: discord.Interaction, _: discord.ui.Button[QueueView]) -> None:
        await self._show(interaction, self.last_page)
