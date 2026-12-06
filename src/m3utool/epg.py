"""XMLTV EPG parsing and channel TVG-ID matching."""

import gzip
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from m3utool.exceptions import PlaylistParseError
from m3utool.models import Channel, Playlist


@dataclass(frozen=True, slots=True)
class EpgMatchReport:
    """Comparison result between playlist channels and an XMLTV EPG guide."""

    epg_channel_count: int
    matched: list[Channel]
    unmatched: list[Channel]
    missing_tvg_id: list[Channel]

    @property
    def total_channels(self) -> int:
        """Total number of playlist channels evaluated."""
        return len(self.matched) + len(self.unmatched) + len(self.missing_tvg_id)

    def to_dict(self) -> dict[str, Any]:
        """Serialize EPG match summary into a JSON-friendly dictionary."""
        return {
            "total_channels": self.total_channels,
            "epg_channel_count": self.epg_channel_count,
            "matched_count": len(self.matched),
            "unmatched_count": len(self.unmatched),
            "missing_tvg_id_count": len(self.missing_tvg_id),
            "unmatched_channels": [
                {"name": ch.name, "tvg_id": ch.tvg_id} for ch in self.unmatched
            ],
            "missing_tvg_id_channels": [ch.name for ch in self.missing_tvg_id],
        }


def parse_xmltv_channels(content: str) -> dict[str, str]:
    """Parse XMLTV XML content and return a mapping of channel id -> display name."""
    cleaned = content.removeprefix("\ufeff")
    upper_prefix = cleaned[:4096].upper()
    if "<!ENTITY" in upper_prefix:
        raise PlaylistParseError("XMLTV files with <!ENTITY declarations are not supported.")

    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise PlaylistParseError(f"Invalid XMLTV content: {exc}") from exc

    channels: dict[str, str] = {}
    for elem in root.findall("channel"):
        channel_id = (elem.get("id") or "").strip()
        if not channel_id:
            continue
        display_elem = elem.find("display-name")
        display_name = (
            display_elem.text.strip()
            if display_elem is not None and display_elem.text
            else ""
        )
        channels[channel_id] = display_name

    return channels


def parse_xmltv_file(path: Path | str) -> dict[str, str]:
    """Read and parse an XMLTV guide file (.xml or .xml.gz) from disk."""
    file_path = Path(path)
    if not file_path.exists():
        raise PlaylistParseError(f"EPG file not found: {file_path}")
    if not file_path.is_file():
        raise PlaylistParseError(f"EPG path is not a file: {file_path}")

    try:
        if file_path.suffix.lower() == ".gz":
            with gzip.open(file_path, "rt", encoding="utf-8-sig") as handle:
                content = handle.read()
        else:
            content = file_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise PlaylistParseError(f"Failed to read EPG file: {file_path}") from exc

    return parse_xmltv_channels(content)


def match_epg(playlist: Playlist, epg_channels: dict[str, str]) -> EpgMatchReport:
    """Match playlist channels against XMLTV channel IDs (case-insensitively)."""
    epg_ids_folded = {channel_id.casefold() for channel_id in epg_channels}

    matched: list[Channel] = []
    unmatched: list[Channel] = []
    missing_tvg_id: list[Channel] = []

    for channel in playlist.channels:
        if channel.tvg_id is None:
            missing_tvg_id.append(channel)
        elif channel.tvg_id.casefold() in epg_ids_folded:
            matched.append(channel)
        else:
            unmatched.append(channel)

    return EpgMatchReport(
        epg_channel_count=len(epg_channels),
        matched=matched,
        unmatched=unmatched,
        missing_tvg_id=missing_tvg_id,
    )
