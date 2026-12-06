"""Bidirectional conversion between M3U/M3U8 playlists and JSON."""

import json
from pathlib import Path
from typing import Any, Literal

from m3utool.exceptions import M3UToolError, PlaylistParseError
from m3utool.models import Channel, Playlist
from m3utool.parser import parse_m3u_file
from m3utool.writer import write_m3u_file

PlaylistFormat = Literal["m3u", "json"]


def _channel_to_dict(channel: Channel) -> dict[str, Any]:
    """Convert a Channel dataclass into a JSON-serializable dictionary."""
    duration: int | float | None = channel.duration
    if isinstance(duration, float) and duration.is_integer():
        duration = int(duration)

    return {
        "name": channel.name,
        "url": channel.url,
        "duration": duration,
        "tvg_id": channel.tvg_id,
        "tvg_name": channel.tvg_name,
        "tvg_logo": channel.tvg_logo,
        "group_title": channel.group_title,
        "attributes": dict(channel.attributes),
        "extra_lines": list(channel.extra_lines),
    }


def _optional_str(value: Any, field_name: str, index: int) -> str | None:
    """Validate an optional string field from JSON input."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise PlaylistParseError(
            f"Channel {index}: field '{field_name}' must be a string or null"
        )
    stripped = value.strip()
    return stripped if stripped else None


def _channel_from_dict(raw: Any, index: int) -> Channel:
    """Construct and validate a Channel from a parsed JSON dictionary."""
    if not isinstance(raw, dict):
        raise PlaylistParseError(f"Channel {index}: expected a JSON object")

    url = raw.get("url")
    if not isinstance(url, str) or not url.strip():
        raise PlaylistParseError(
            f"Channel {index}: missing or invalid required string field 'url'"
        )

    name_raw = raw.get("name", "")
    if name_raw is None:
        name = ""
    elif isinstance(name_raw, str):
        name = name_raw.strip()
    else:
        raise PlaylistParseError(f"Channel {index}: field 'name' must be a string")

    duration_raw = raw.get("duration")
    if duration_raw is None:
        duration: float | None = None
    elif isinstance(duration_raw, (int, float)) and not isinstance(duration_raw, bool):
        duration = float(duration_raw)
    else:
        raise PlaylistParseError(
            f"Channel {index}: field 'duration' must be a number or null"
        )

    attrs_raw = raw.get("attributes", {})
    if not isinstance(attrs_raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in attrs_raw.items()
    ):
        raise PlaylistParseError(
            f"Channel {index}: field 'attributes' must be an object of string pairs"
        )

    extra_raw = raw.get("extra_lines", [])
    if not isinstance(extra_raw, list) or not all(
        isinstance(line, str) for line in extra_raw
    ):
        raise PlaylistParseError(
            f"Channel {index}: field 'extra_lines' must be a list of strings"
        )

    return Channel(
        name=name,
        url=url.strip(),
        duration=duration,
        tvg_id=_optional_str(raw.get("tvg_id"), "tvg_id", index),
        tvg_name=_optional_str(raw.get("tvg_name"), "tvg_name", index),
        tvg_logo=_optional_str(raw.get("tvg_logo"), "tvg_logo", index),
        group_title=_optional_str(raw.get("group_title"), "group_title", index),
        attributes=dict(attrs_raw),
        extra_lines=list(extra_raw),
    )


def playlist_to_dict(playlist: Playlist) -> dict[str, Any]:
    """Convert a Playlist into a JSON-serializable dictionary."""
    return {
        "header_attributes": dict(playlist.header_attributes),
        "header_comments": list(playlist.header_comments),
        "channels": [_channel_to_dict(channel) for channel in playlist.channels],
    }


def playlist_to_json(playlist: Playlist, *, indent: int = 2) -> str:
    """Serialize a Playlist to a formatted UTF-8 JSON string."""
    return json.dumps(playlist_to_dict(playlist), indent=indent, ensure_ascii=False) + "\n"


def playlist_from_dict(data: Any) -> Playlist:
    """Convert a parsed JSON object (or list of channel objects) into a Playlist."""
    raw_channels: Any
    if isinstance(data, list):
        raw_channels = data
        header_attributes: dict[str, str] = {}
        header_comments: list[str] = []
    elif isinstance(data, dict):
        raw_channels = data.get("channels")
        if not isinstance(raw_channels, list):
            raise PlaylistParseError("JSON playlist must contain a 'channels' list")

        raw_header_attrs = data.get("header_attributes", {})
        if not isinstance(raw_header_attrs, dict) or not all(
            isinstance(k, str) and isinstance(v, str)
            for k, v in raw_header_attrs.items()
        ):
            raise PlaylistParseError(
                "'header_attributes' must be an object of string key/value pairs"
            )
        header_attributes = dict(raw_header_attrs)

        raw_header_comments = data.get("header_comments", [])
        if not isinstance(raw_header_comments, list) or not all(
            isinstance(line, str) for line in raw_header_comments
        ):
            raise PlaylistParseError("'header_comments' must be a list of strings")
        header_comments = list(raw_header_comments)
    else:
        raise PlaylistParseError(
            "JSON playlist must be an object with a 'channels' list or a list of channels"
        )

    channels = [
        _channel_from_dict(item, index)
        for index, item in enumerate(raw_channels, start=1)
    ]
    return Playlist(
        channels=channels,
        header_attributes=header_attributes,
        header_comments=header_comments,
    )


def playlist_from_json(content: str) -> Playlist:
    """Parse a JSON string into a Playlist object."""
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise PlaylistParseError(f"Invalid JSON content: {exc.msg}") from exc
    return playlist_from_dict(data)


def read_json_file(path: Path | str) -> Playlist:
    """Read and parse a JSON playlist file from disk."""
    file_path = Path(path)
    if not file_path.exists():
        raise PlaylistParseError(f"Playlist file not found: {file_path}")
    if not file_path.is_file():
        raise PlaylistParseError(f"Path is not a file: {file_path}")

    try:
        content = file_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PlaylistParseError(
            f"Failed to decode JSON playlist as UTF-8: {file_path}"
        ) from exc
    except OSError as exc:
        raise PlaylistParseError(f"Failed to read playlist file: {file_path}") from exc

    return playlist_from_json(content)


def write_json_file(playlist: Playlist, path: Path | str) -> None:
    """Write a Playlist object to disk as formatted UTF-8 JSON."""
    file_path = Path(path)
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(playlist_to_json(playlist), encoding="utf-8")
    except OSError as exc:
        raise M3UToolError(f"Failed to write JSON file: {file_path}") from exc


def detect_format(path: Path) -> PlaylistFormat:
    """Determine playlist format ('m3u' or 'json') from a file extension."""
    suffix = path.suffix.lower()
    if suffix in {".m3u", ".m3u8"}:
        return "m3u"
    if suffix == ".json":
        return "json"
    raise M3UToolError(
        f"Unsupported file extension {suffix!r} for {path}. "
        "Supported extensions: .m3u, .m3u8, .json"
    )


def convert_file(
    input_path: Path | str,
    output_path: Path | str,
) -> tuple[PlaylistFormat, PlaylistFormat, int]:
    """Convert a playlist file between M3U/M3U8 and JSON formats."""
    src = Path(input_path)
    dst = Path(output_path)

    source_format = detect_format(src)
    target_format = detect_format(dst)

    playlist = parse_m3u_file(src) if source_format == "m3u" else read_json_file(src)

    if target_format == "json":
        write_json_file(playlist, dst)
    else:
        write_m3u_file(playlist, dst)

    return source_format, target_format, len(playlist.channels)
