"""Playlist organization utilities: sort, merge, and split by group."""

import re
from collections import defaultdict
from pathlib import Path

from m3utool.deduplicate import deduplicate_playlist
from m3utool.exceptions import M3UToolError
from m3utool.models import Channel, Playlist
from m3utool.writer import write_m3u_file

_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def sort_playlist(
    playlist: Playlist,
    *,
    by: str = "group-name",
    reverse: bool = False,
) -> Playlist:
    """Return a new Playlist with channels sorted by name, group, or group-name."""
    if by not in {"name", "group", "group-name"}:
        raise M3UToolError(
            f"Invalid sort key {by!r}. Supported values: 'name', 'group', 'group-name'."
        )

    def sort_key(channel: Channel) -> tuple[object, ...]:
        name_key = channel.name.casefold()
        group_key = (channel.group_title is None, (channel.group_title or "").casefold())
        if by == "name":
            return (name_key,)
        if by == "group":
            return group_key
        return (*group_key, name_key)

    sorted_channels = sorted(playlist.channels, key=sort_key, reverse=reverse)
    return Playlist(
        channels=sorted_channels,
        header_attributes=dict(playlist.header_attributes),
        header_comments=list(playlist.header_comments),
    )


def merge_playlists(
    playlists: list[Playlist],
    *,
    deduplicate: bool = False,
    by_name: bool = False,
) -> Playlist:
    """Merge multiple playlists into a single Playlist, optionally deduplicating."""
    if not playlists:
        raise M3UToolError("At least one playlist is required to merge.")

    merged_channels: list[Channel] = []
    header_attributes: dict[str, str] = {}
    header_comments: list[str] = []
    seen_comments: set[str] = set()

    for playlist in playlists:
        for key, value in playlist.header_attributes.items():
            header_attributes.setdefault(key, value)
        for comment in playlist.header_comments:
            if comment not in seen_comments:
                seen_comments.add(comment)
                header_comments.append(comment)
        merged_channels.extend(playlist.channels)

    merged = Playlist(
        channels=merged_channels,
        header_attributes=header_attributes,
        header_comments=header_comments,
    )

    if deduplicate:
        return deduplicate_playlist(merged, by_name=by_name).playlist
    return merged


def _safe_group_slug(group_name: str) -> str:
    """Convert an arbitrary group name into a safe filesystem stem."""
    slug = _UNSAFE_FILENAME_CHARS.sub("_", group_name.strip()).strip("._")
    return slug.lower() if slug else "group"


def split_playlist_by_group(
    playlist: Playlist,
    output_dir: Path | str,
) -> dict[str, Path]:
    """Split a playlist into one M3U file per group inside output_dir."""
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    grouped: dict[str, list[Channel]] = defaultdict(list)
    for channel in playlist.channels:
        label = channel.group_title if channel.group_title is not None else "ungrouped"
        grouped[label].append(channel)

    used_stems: set[str] = set()
    written_files: dict[str, Path] = {}

    for group_name, channels in grouped.items():
        base_slug = _safe_group_slug(group_name)
        stem = base_slug
        counter = 2
        while stem in used_stems:
            stem = f"{base_slug}_{counter}"
            counter += 1
        used_stems.add(stem)

        file_path = target_dir / f"{stem}.m3u"
        sub_playlist = Playlist(
            channels=channels,
            header_attributes=dict(playlist.header_attributes),
        )
        write_m3u_file(sub_playlist, file_path)
        written_files[group_name] = file_path

    return written_files
