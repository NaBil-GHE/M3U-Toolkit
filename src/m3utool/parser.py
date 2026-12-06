"""Parser for M3U and M3U8 playlists."""

from dataclasses import dataclass, field
from pathlib import Path
import re

from m3utool.exceptions import PlaylistParseError
from m3utool.models import Channel, Playlist

_ATTRIBUTE_PATTERN = re.compile(r'([A-Za-z0-9_-]+)=(?:"([^"]*)"|([^\s,]+))')
_KNOWN_ATTRIBUTES = frozenset({"tvg-id", "tvg-name", "tvg-logo", "group-title"})


@dataclass(slots=True)
class _PendingEntry:
    """Intermediate state while collecting lines between #EXTINF and its stream URL."""

    line_number: int
    name: str
    duration: float | None = None
    tvg_id: str | None = None
    tvg_name: str | None = None
    tvg_logo: str | None = None
    group_title: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)
    extra_lines: list[str] = field(default_factory=list)


def _split_extinf_payload(payload: str) -> tuple[str, str]:
    """Split an #EXTINF payload into (metadata, display_name) at the first unquoted comma."""
    in_quotes = False
    for index, char in enumerate(payload):
        if char == '"':
            in_quotes = not in_quotes
        elif char == "," and not in_quotes:
            return payload[:index], payload[index + 1 :]
    return payload, ""


def _parse_attributes(text: str) -> dict[str, str]:
    """Extract key=value attributes from an #EXTM3U or #EXTINF metadata segment."""
    attributes: dict[str, str] = {}
    for match in _ATTRIBUTE_PATTERN.finditer(text):
        key = match.group(1)
        value = match.group(2) if match.group(2) is not None else match.group(3)
        attributes[key] = value
    return attributes


def _normalize_optional(value: str | None) -> str | None:
    """Return None for missing or whitespace-only metadata strings."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _parse_extinf(line: str, line_number: int, warnings: list[str]) -> _PendingEntry:
    """Parse an #EXTINF directive line into a pending channel entry."""
    payload = line[len("#EXTINF:") :]
    meta_part, display_name = _split_extinf_payload(payload)
    meta_stripped = meta_part.strip()

    duration: float | None = None
    attr_segment = meta_stripped

    if meta_stripped:
        parts = meta_stripped.split(None, 1)
        first_token = parts[0]
        if "=" not in first_token:
            try:
                duration = float(first_token)
            except ValueError:
                warnings.append(
                    f"Line {line_number}: invalid #EXTINF duration {first_token!r}"
                )
            attr_segment = parts[1] if len(parts) > 1 else ""

    raw_attributes = _parse_attributes(attr_segment)

    tvg_id: str | None = None
    tvg_name: str | None = None
    tvg_logo: str | None = None
    group_title: str | None = None
    extra_attributes: dict[str, str] = {}

    for key, value in raw_attributes.items():
        lowered = key.lower()
        if lowered == "tvg-id":
            tvg_id = _normalize_optional(value)
        elif lowered == "tvg-name":
            tvg_name = _normalize_optional(value)
        elif lowered == "tvg-logo":
            tvg_logo = _normalize_optional(value)
        elif lowered == "group-title":
            group_title = _normalize_optional(value)
        elif lowered not in _KNOWN_ATTRIBUTES:
            extra_attributes[key] = value

    return _PendingEntry(
        line_number=line_number,
        name=display_name.strip(),
        duration=duration,
        tvg_id=tvg_id,
        tvg_name=tvg_name,
        tvg_logo=tvg_logo,
        group_title=group_title,
        attributes=extra_attributes,
    )


def parse_m3u(content: str) -> Playlist:
    """Parse M3U/M3U8 playlist text into a structured Playlist object.

    Handles UTF-8 BOM, empty lines, optional metadata tags, additional comment or
    directive lines between #EXTINF and the stream URL, and malformed entries.
    """
    cleaned_content = content.removeprefix("\ufeff")

    channels: list[Channel] = []
    header_attributes: dict[str, str] = {}
    header_comments: list[str] = []
    warnings: list[str] = []

    pending: _PendingEntry | None = None
    seen_header = False
    seen_any_entry = False

    for line_number, raw_line in enumerate(cleaned_content.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        upper_line = line.upper()

        if upper_line.startswith("#EXTM3U"):
            if not seen_header:
                seen_header = True
                header_rest = line[len("#EXTM3U") :].strip()
                if header_rest:
                    header_attributes.update(_parse_attributes(header_rest))
            continue

        if upper_line.startswith("#EXTINF:"):
            if pending is not None:
                warnings.append(
                    f"Line {pending.line_number}: #EXTINF entry missing stream URL "
                    f"before line {line_number}"
                )
            pending = _parse_extinf(line, line_number, warnings)
            seen_any_entry = True
            continue

        if line.startswith("#"):
            if pending is not None:
                pending.extra_lines.append(line)
                if upper_line.startswith("#EXTGRP:") and pending.group_title is None:
                    group_value = _normalize_optional(line[len("#EXTGRP:") :])
                    if group_value is not None:
                        pending.group_title = group_value
            elif not seen_any_entry:
                header_comments.append(line)
            continue

        if pending is not None:
            channels.append(
                Channel(
                    name=pending.name,
                    url=line,
                    duration=pending.duration,
                    tvg_id=pending.tvg_id,
                    tvg_name=pending.tvg_name,
                    tvg_logo=pending.tvg_logo,
                    group_title=pending.group_title,
                    attributes=pending.attributes,
                    extra_lines=pending.extra_lines,
                )
            )
            pending = None
        else:
            warnings.append(
                f"Line {line_number}: stream URL without preceding #EXTINF metadata"
            )
            channels.append(Channel(name="", url=line))
            seen_any_entry = True

    if pending is not None:
        warnings.append(
            f"Line {pending.line_number}: trailing #EXTINF entry missing stream URL"
        )

    return Playlist(
        channels=channels,
        header_attributes=header_attributes,
        header_comments=header_comments,
        warnings=warnings,
    )


def parse_m3u_file(path: Path | str) -> Playlist:
    """Read and parse an M3U/M3U8 playlist file from disk.

    Supports both UTF-8 and UTF-8 with BOM. Raises PlaylistParseError if the file
    does not exist, is not a regular file, or cannot be decoded as UTF-8.
    """
    file_path = Path(path)

    if not file_path.exists():
        raise PlaylistParseError(f"Playlist file not found: {file_path}")
    if not file_path.is_file():
        raise PlaylistParseError(f"Path is not a file: {file_path}")

    try:
        content = file_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PlaylistParseError(
            f"Failed to decode playlist as UTF-8: {file_path}"
        ) from exc
    except OSError as exc:
        raise PlaylistParseError(f"Failed to read playlist file: {file_path}") from exc

    return parse_m3u(content)
