"""Exception hierarchy. Every ``DismusicError`` message is written to be shown to end users.

::

    DismusicError
    ├── LavalinkError
    ├── NoNodesAvailable
    ├── VoiceConnectionError
    └── MusicCheckFailure            (also an app_commands.CheckFailure)
        ├── NotConnectedToVoice
        ├── PlayerNotConnected
        ├── MustBeSameChannel
        ├── NothingIsPlaying
        ├── BotMissingVoicePermissions
        └── VoiceChannelFull
"""

from __future__ import annotations

from discord import app_commands


class DismusicError(Exception):
    """Base class for all dismusic errors."""


class LavalinkError(DismusicError):
    """Lavalink rejected a request or could not be reached."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class NoNodesAvailable(DismusicError):
    """No connected Lavalink node can take the request."""


class VoiceConnectionError(DismusicError):
    """Joining a voice channel failed."""


class MusicCheckFailure(DismusicError, app_commands.CheckFailure):
    """A precondition of a music command was not met."""


class NotConnectedToVoice(MusicCheckFailure):
    """The user is not in a voice channel."""


class PlayerNotConnected(MusicCheckFailure):
    """The bot is not connected to a voice channel in this guild."""


class MustBeSameChannel(MusicCheckFailure):
    """The user and the player are in different voice channels."""


class NothingIsPlaying(MusicCheckFailure):
    """The player has no current track."""


class BotMissingVoicePermissions(MusicCheckFailure):
    """The bot lacks permissions it needs in the user's voice channel."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        names = ", ".join(name.replace("_", " ").title() for name in missing)
        super().__init__(f"I need these permissions in your voice channel: {names}.")


class VoiceChannelFull(MusicCheckFailure):
    """The user's voice channel is at its user limit."""
