"""Case-insensitive channel search across playlist metadata."""

from m3utool.models import Channel, Playlist


def _channel_matches(channel: Channel, needle: str) -> bool:
    """Return True if needle appears in channel name, TVG name, TVG ID, or group."""
    fields = (
        channel.name,
        channel.tvg_name,
        channel.tvg_id,
        channel.group_title,
    )
    return any(field is not None and needle in field.casefold() for field in fields)


def search_channels(playlist: Playlist, query: str) -> list[Channel]:
    """Search channels case-insensitively by name, TVG ID, or group.

    Returns matching channels in their original playlist order.
    """
    needle = query.strip().casefold()
    if not needle:
        return []

    return [
        channel
        for channel in playlist.channels
        if _channel_matches(channel, needle)
    ]
