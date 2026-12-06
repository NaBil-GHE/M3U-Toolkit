"""Serializer for writing Playlist objects back to M3U/M3U8 format."""

from pathlib import Path

from m3utool.exceptions import M3UToolError
from m3utool.models import Channel, Playlist


def _format_duration(duration: float | None) -> str:
    """Format #EXTINF duration as an integer when whole, otherwise as a float."""
    if duration is None:
        return "-1"
    if duration.is_integer():
        return str(int(duration))
    return str(duration)


def _format_attributes(attributes: dict[str, str]) -> str:
    """Format key/value metadata pairs as M3U quoted attributes."""
    parts = [f'{key}="{value}"' for key, value in attributes.items()]
    return " ".join(parts)


def _format_extinf(channel: Channel) -> str:
    """Build the #EXTINF directive line for a channel."""
    attrs: dict[str, str] = {}
    if channel.tvg_id is not None:
        attrs["tvg-id"] = channel.tvg_id
    if channel.tvg_name is not None:
        attrs["tvg-name"] = channel.tvg_name
    if channel.tvg_logo is not None:
        attrs["tvg-logo"] = channel.tvg_logo
    if channel.group_title is not None:
        attrs["group-title"] = channel.group_title
    attrs.update(channel.attributes)

    duration_str = _format_duration(channel.duration)
    attr_str = _format_attributes(attrs)
    if attr_str:
        return f"#EXTINF:{duration_str} {attr_str},{channel.name}"
    return f"#EXTINF:{duration_str},{channel.name}"


def format_m3u(playlist: Playlist) -> str:
    """Serialize a Playlist object into M3U text."""
    lines: list[str] = []

    if playlist.header_attributes:
        header_attrs = _format_attributes(playlist.header_attributes)
        lines.append(f"#EXTM3U {header_attrs}")
    else:
        lines.append("#EXTM3U")

    lines.extend(playlist.header_comments)

    for channel in playlist.channels:
        lines.append(_format_extinf(channel))
        lines.extend(channel.extra_lines)
        lines.append(channel.url)

    return "\n".join(lines) + "\n"


def write_m3u_file(playlist: Playlist, path: Path | str) -> None:
    """Write a Playlist object to disk as UTF-8 M3U text."""
    file_path = Path(path)
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(format_m3u(playlist), encoding="utf-8")
    except OSError as exc:
        raise M3UToolError(f"Failed to write playlist file: {file_path}") from exc
