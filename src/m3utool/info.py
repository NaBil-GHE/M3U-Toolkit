"""Playlist summary statistics calculation."""

from dataclasses import dataclass

from m3utool.models import Playlist


@dataclass(frozen=True, slots=True)
class PlaylistInfo:
    """Summary metrics computed from a parsed Playlist."""

    total_entries: int
    unique_urls: int
    group_count: int
    without_group: int
    without_tvg_id: int
    warning_count: int = 0


def analyze_playlist(playlist: Playlist) -> PlaylistInfo:
    """Compute summary statistics for a parsed M3U playlist."""
    channels = playlist.channels
    unique_urls = {channel.url for channel in channels}
    groups = {
        channel.group_title
        for channel in channels
        if channel.group_title is not None
    }
    without_group = sum(1 for channel in channels if channel.group_title is None)
    without_tvg_id = sum(1 for channel in channels if channel.tvg_id is None)

    return PlaylistInfo(
        total_entries=len(channels),
        unique_urls=len(unique_urls),
        group_count=len(groups),
        without_group=without_group,
        without_tvg_id=without_tvg_id,
        warning_count=len(playlist.warnings),
    )
