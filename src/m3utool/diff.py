"""Comparison logic for diffing two M3U playlists."""

from dataclasses import dataclass

from m3utool.models import Channel, Playlist

_COMPARED_FIELDS = (
    "name",
    "tvg_id",
    "tvg_name",
    "tvg_logo",
    "group_title",
    "duration",
    "attributes",
)


@dataclass(frozen=True, slots=True)
class ChannelChange:
    """Represents metadata differences for a stream URL present in both playlists."""

    url: str
    old_channel: Channel
    new_channel: Channel
    changes: dict[str, tuple[object, object]]


@dataclass(frozen=True, slots=True)
class PlaylistDiff:
    """Structured diff report between an old and a new playlist."""

    added: list[Channel]
    removed: list[Channel]
    changed: list[ChannelChange]
    duplicates_in_old: list[Channel]
    duplicates_in_new: list[Channel]

    @property
    def has_differences(self) -> bool:
        """Return True if any additions, removals, metadata changes, or duplicates exist."""
        return bool(
            self.added
            or self.removed
            or self.changed
            or self.duplicates_in_old
            or self.duplicates_in_new
        )


def _index_by_url(playlist: Playlist) -> tuple[dict[str, Channel], list[Channel]]:
    """Index first occurrences by URL and collect any duplicate URL entries."""
    unique: dict[str, Channel] = {}
    duplicates: list[Channel] = []

    for channel in playlist.channels:
        if channel.url in unique:
            duplicates.append(channel)
        else:
            unique[channel.url] = channel

    return unique, duplicates


def _compare_channels(
    old_channel: Channel, new_channel: Channel
) -> dict[str, tuple[object, object]]:
    """Return a mapping of metadata fields whose values differ between two channels."""
    diffs: dict[str, tuple[object, object]] = {}
    for field_name in _COMPARED_FIELDS:
        old_val = getattr(old_channel, field_name)
        new_val = getattr(new_channel, field_name)
        if old_val != new_val:
            diffs[field_name] = (old_val, new_val)
    return diffs


def diff_playlists(old_playlist: Playlist, new_playlist: Playlist) -> PlaylistDiff:
    """Compare two playlists by stream URL and report changes and duplicates."""
    old_by_url, duplicates_in_old = _index_by_url(old_playlist)
    new_by_url, duplicates_in_new = _index_by_url(new_playlist)

    added = [
        channel
        for url, channel in new_by_url.items()
        if url not in old_by_url
    ]
    removed = [
        channel
        for url, channel in old_by_url.items()
        if url not in new_by_url
    ]

    changed: list[ChannelChange] = []
    for url, new_channel in new_by_url.items():
        old_channel = old_by_url.get(url)
        if old_channel is None:
            continue
        field_diffs = _compare_channels(old_channel, new_channel)
        if field_diffs:
            changed.append(
                ChannelChange(
                    url=url,
                    old_channel=old_channel,
                    new_channel=new_channel,
                    changes=field_diffs,
                )
            )

    return PlaylistDiff(
        added=added,
        removed=removed,
        changed=changed,
        duplicates_in_old=duplicates_in_old,
        duplicates_in_new=duplicates_in_new,
    )
