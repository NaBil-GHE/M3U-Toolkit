"""Group summarization and channel filtering utilities."""

import re
from collections import Counter
from dataclasses import dataclass

from m3utool.exceptions import M3UToolError
from m3utool.models import Playlist


@dataclass(frozen=True, slots=True)
class GroupSummary:
    """Summary of channel counts per group in a playlist."""

    groups: list[tuple[str, int]]
    ungrouped_count: int
    total_channels: int


def summarize_groups(playlist: Playlist, *, sort_by: str = "count") -> GroupSummary:
    """Count channels per group and sort by count (descending) or name (ascending)."""
    if sort_by not in {"count", "name"}:
        raise M3UToolError(
            f"Invalid sort option {sort_by!r}. Supported values: 'count', 'name'."
        )

    counts: Counter[str] = Counter()
    ungrouped = 0

    for channel in playlist.channels:
        if channel.group_title is None:
            ungrouped += 1
        else:
            counts[channel.group_title] += 1

    if sort_by == "name":
        ordered = sorted(counts.items(), key=lambda item: item[0].casefold())
    else:
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))

    return GroupSummary(
        groups=ordered,
        ungrouped_count=ungrouped,
        total_channels=len(playlist.channels),
    )


def filter_playlist(
    playlist: Playlist,
    *,
    include_groups: list[str] | None = None,
    exclude_groups: list[str] | None = None,
    name_regex: str | None = None,
    has_logo: bool = False,
    has_tvg_id: bool = False,
) -> Playlist:
    """Return a new Playlist containing only channels matching all active filters."""
    compiled_regex: re.Pattern[str] | None = None
    if name_regex is not None:
        try:
            compiled_regex = re.compile(name_regex, re.IGNORECASE)
        except re.error as exc:
            raise M3UToolError(f"Invalid regular expression {name_regex!r}: {exc}") from exc

    include_set = {g.strip().casefold() for g in (include_groups or []) if g.strip()}
    exclude_set = {g.strip().casefold() for g in (exclude_groups or []) if g.strip()}

    filtered_channels = []
    for channel in playlist.channels:
        group_folded = channel.group_title.casefold() if channel.group_title else None

        if include_set and (group_folded is None or group_folded not in include_set):
            continue
        if exclude_set and group_folded is not None and group_folded in exclude_set:
            continue
        if compiled_regex is not None and compiled_regex.search(channel.name) is None:
            continue
        if has_logo and channel.tvg_logo is None:
            continue
        if has_tvg_id and channel.tvg_id is None:
            continue

        filtered_channels.append(channel)

    return Playlist(
        channels=filtered_channels,
        header_attributes=dict(playlist.header_attributes),
        header_comments=list(playlist.header_comments),
    )
