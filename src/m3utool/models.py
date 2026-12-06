"""Typed data models representing M3U playlists and channels."""

from dataclasses import dataclass, field


@dataclass(slots=True)
class Channel:
    """Represents a single channel entry in an M3U playlist."""

    name: str
    url: str
    duration: float | None = None
    tvg_id: str | None = None
    tvg_name: str | None = None
    tvg_logo: str | None = None
    group_title: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)
    extra_lines: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Playlist:
    """Represents a parsed M3U/M3U8 playlist."""

    channels: list[Channel] = field(default_factory=list)
    header_attributes: dict[str, str] = field(default_factory=dict)
    header_comments: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
