"""Duplicate detection and removal for M3U playlists."""

from dataclasses import dataclass

from m3utool.models import Channel, Playlist


@dataclass(frozen=True, slots=True)
class DeduplicationResult:
    """Result of deduplicating a playlist."""

    playlist: Playlist
    removed: list[Channel]
    original_count: int
    kept_count: int
    removed_count: int


def normalize_channel_name(name: str) -> str:
    """Normalize a channel name for case- and whitespace-insensitive comparison."""
    return " ".join(name.split()).casefold()


def deduplicate_playlist(
    playlist: Playlist,
    *,
    by_name: bool = False,
) -> DeduplicationResult:
    """Remove duplicate channels, preserving the first occurrence.

    Duplicates are always detected by exact stream URL. When ``by_name`` is True,
    channels with the same normalized non-empty display name are also treated as
    duplicates.
    """
    seen_urls: set[str] = set()
    seen_names: set[str] = set()
    kept: list[Channel] = []
    removed: list[Channel] = []

    for channel in playlist.channels:
        is_duplicate = channel.url in seen_urls
        normalized_name = normalize_channel_name(channel.name) if by_name else ""

        if by_name and normalized_name and normalized_name in seen_names:
            is_duplicate = True

        if is_duplicate:
            removed.append(channel)
        else:
            seen_urls.add(channel.url)
            if by_name and normalized_name:
                seen_names.add(normalized_name)
            kept.append(channel)

    cleaned = Playlist(
        channels=kept,
        header_attributes=dict(playlist.header_attributes),
        header_comments=list(playlist.header_comments),
    )

    return DeduplicationResult(
        playlist=cleaned,
        removed=removed,
        original_count=len(playlist.channels),
        kept_count=len(kept),
        removed_count=len(removed),
    )
