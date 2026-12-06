"""Unit tests for the M3U/M3U8 playlist parser."""

from pathlib import Path

import pytest

from m3utool.exceptions import PlaylistParseError
from m3utool.parser import parse_m3u, parse_m3u_file


def test_parse_valid_playlist_with_full_metadata() -> None:
    """Parses standard #EXTM3U playlist with all core #EXTINF attributes."""
    content = """#EXTM3U url-tvg="https://epg.example.com/guide.xml"
# Sample header comment
#EXTINF:-1 tvg-id="news.example" tvg-name="Example News" tvg-logo="https://assets.example.com/news.png" group-title="News",Example News HD
https://stream.example.com/live/news/index.m3u8
#EXTINF:120 tvg-id="doc.example" group-title="Documentary",Nature Special
https://stream.example.com/vod/nature.m3u8
"""
    playlist = parse_m3u(content)

    assert playlist.header_attributes == {"url-tvg": "https://epg.example.com/guide.xml"}
    assert playlist.header_comments == ["# Sample header comment"]
    assert playlist.warnings == []
    assert len(playlist.channels) == 2

    first = playlist.channels[0]
    assert first.name == "Example News HD"
    assert first.url == "https://stream.example.com/live/news/index.m3u8"
    assert first.duration == -1.0
    assert first.tvg_id == "news.example"
    assert first.tvg_name == "Example News"
    assert first.tvg_logo == "https://assets.example.com/news.png"
    assert first.group_title == "News"
    assert first.attributes == {}
    assert first.extra_lines == []

    second = playlist.channels[1]
    assert second.name == "Nature Special"
    assert second.duration == 120.0
    assert second.tvg_id == "doc.example"
    assert second.tvg_name is None
    assert second.tvg_logo is None
    assert second.group_title == "Documentary"


def test_parse_additional_lines_between_extinf_and_url() -> None:
    """Handles directives, comments, and blank lines between #EXTINF and the stream URL."""
    content = """#EXTM3U
#EXTINF:-1 tvg-id="sports.example" tvg-chno="10" catchup="default",Sports Live
#EXTGRP:Sports
#EXTVLCOPT:http-user-agent=ExamplePlayer/1.0
# Custom note about stream

https://stream.example.com/live/sports/index.m3u8
"""
    playlist = parse_m3u(content)

    assert playlist.warnings == []
    assert len(playlist.channels) == 1
    channel = playlist.channels[0]
    assert channel.name == "Sports Live"
    assert channel.url == "https://stream.example.com/live/sports/index.m3u8"
    assert channel.group_title == "Sports"
    assert channel.attributes == {"tvg-chno": "10", "catchup": "default"}
    assert channel.extra_lines == [
        "#EXTGRP:Sports",
        "#EXTVLCOPT:http-user-agent=ExamplePlayer/1.0",
        "# Custom note about stream",
    ]


def test_extgrp_does_not_override_existing_group_title() -> None:
    """An #EXTGRP line only populates group_title if #EXTINF did not already specify one."""
    content = """#EXTM3U
#EXTINF:-1 group-title="Primary Group",Channel A
#EXTGRP:Fallback Group
https://stream.example.com/a.m3u8
"""
    playlist = parse_m3u(content)

    assert len(playlist.channels) == 1
    assert playlist.channels[0].group_title == "Primary Group"
    assert playlist.channels[0].extra_lines == ["#EXTGRP:Fallback Group"]


def test_parse_commas_inside_quoted_attributes_and_display_name() -> None:
    """Commas inside quoted attribute values do not prematurely split the display name."""
    content = """#EXTM3U
#EXTINF:-1 tvg-name="News, World" group-title="News, Live",World News, 24/7
https://stream.example.com/world.m3u8
"""
    playlist = parse_m3u(content)

    assert len(playlist.channels) == 1
    channel = playlist.channels[0]
    assert channel.tvg_name == "News, World"
    assert channel.group_title == "News, Live"
    assert channel.name == "World News, 24/7"


def test_parse_utf8_and_bom_and_crlf(tmp_path: Path) -> None:
    """Supports UTF-8 characters, UTF-8 BOM, and Windows CRLF line endings."""
    raw_text = (
        "#EXTM3U\r\n"
        '#EXTINF:-1 tvg-id="intl.example" group-title="Cinéma",Chaîne Étoile ★\r\n'
        "https://stream.example.com/etoile.m3u8\r\n"
    )
    bom_file = tmp_path / "bom_playlist.m3u8"
    bom_file.write_bytes(b"\xef\xbb\xbf" + raw_text.encode("utf-8"))

    from_file = parse_m3u_file(bom_file)
    assert from_file.warnings == []
    assert len(from_file.channels) == 1
    assert from_file.channels[0].name == "Chaîne Étoile ★"
    assert from_file.channels[0].group_title == "Cinéma"

    from_string = parse_m3u("\ufeff" + raw_text)
    assert len(from_string.channels) == 1
    assert from_string.channels[0].name == "Chaîne Étoile ★"


def test_parse_empty_and_whitespace_attributes_normalized() -> None:
    """Empty or whitespace-only standard attributes normalize to None."""
    content = """#EXTM3U
#EXTINF:-1 tvg-id="" tvg-name="   " tvg-logo="" group-title="",Minimal Channel
https://stream.example.com/minimal.m3u8
"""
    playlist = parse_m3u(content)

    channel = playlist.channels[0]
    assert channel.tvg_id is None
    assert channel.tvg_name is None
    assert channel.tvg_logo is None
    assert channel.group_title is None
    assert channel.name == "Minimal Channel"


def test_parse_malformed_entries_records_warnings_and_recovers() -> None:
    """Malformed entries generate warnings without crashing or losing valid channels."""
    content = """#EXTM3U
#EXTINF:-1 tvg-id="orphan.extinf",Missing URL Channel
#EXTINF:abc tvg-id="bad.duration",Bad Duration Channel
https://stream.example.com/bad-duration.m3u8
https://stream.example.com/no-extinf.m3u8
#EXTINF:-1 tvg-id="no.comma"
https://stream.example.com/no-comma.m3u8
#EXTINF:-1,Trailing Missing URL
"""
    playlist = parse_m3u(content)

    assert len(playlist.channels) == 3
    assert playlist.channels[0].name == "Bad Duration Channel"
    assert playlist.channels[0].duration is None
    assert playlist.channels[0].tvg_id == "bad.duration"

    assert playlist.channels[1].name == ""
    assert playlist.channels[1].url == "https://stream.example.com/no-extinf.m3u8"

    assert playlist.channels[2].name == ""
    assert playlist.channels[2].tvg_id == "no.comma"
    assert playlist.channels[2].url == "https://stream.example.com/no-comma.m3u8"

    assert len(playlist.warnings) == 4
    assert any("missing stream URL" in w for w in playlist.warnings)
    assert any("invalid #EXTINF duration" in w for w in playlist.warnings)
    assert any("without preceding #EXTINF" in w for w in playlist.warnings)
    assert any("trailing #EXTINF" in w for w in playlist.warnings)


def test_parse_empty_playlist() -> None:
    """An empty or blank playlist returns zero channels and no warnings."""
    playlist = parse_m3u("   \n\n\t\n")
    assert playlist.channels == []
    assert playlist.warnings == []


def test_parse_sample_playlist_file() -> None:
    """Successfully parses the bundled examples/sample.m3u file."""
    sample_path = Path(__file__).resolve().parent.parent / "examples" / "sample.m3u"
    playlist = parse_m3u_file(sample_path)

    assert playlist.warnings == []
    assert len(playlist.channels) == 3
    assert [ch.name for ch in playlist.channels] == [
        "Example News HD",
        "Example Sports 1",
        "Example Music FM",
    ]


def test_parse_m3u_file_raises_for_missing_file(tmp_path: Path) -> None:
    """Raises PlaylistParseError when the file does not exist."""
    missing = tmp_path / "does_not_exist.m3u"
    with pytest.raises(PlaylistParseError, match="not found"):
        parse_m3u_file(missing)


def test_parse_m3u_file_raises_for_directory(tmp_path: Path) -> None:
    """Raises PlaylistParseError when the path is a directory."""
    with pytest.raises(PlaylistParseError, match="not a file"):
        parse_m3u_file(tmp_path)


def test_parse_m3u_file_raises_for_invalid_utf8(tmp_path: Path) -> None:
    """Raises PlaylistParseError when the file contains invalid UTF-8 bytes."""
    bad_file = tmp_path / "invalid.m3u"
    bad_file.write_bytes(b"\xff\xfe\x80\x81")
    with pytest.raises(PlaylistParseError, match="UTF-8"):
        parse_m3u_file(bad_file)
