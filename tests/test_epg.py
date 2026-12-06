"""Unit and CLI tests for XMLTV EPG matching."""

import gzip
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.epg import match_epg, parse_xmltv_channels, parse_xmltv_file
from m3utool.exceptions import PlaylistParseError
from m3utool.parser import parse_m3u

runner = CliRunner()

SAMPLE_XMLTV = """<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <channel id="news.example">
    <display-name>Example News</display-name>
  </channel>
  <channel id="sports.example">
    <display-name>Example Sports</display-name>
  </channel>
</tv>
"""


def test_parse_xmltv_and_match_epg() -> None:
    """Matches playlist tvg-ids case-insensitively against XMLTV channels."""
    epg_channels = parse_xmltv_channels(SAMPLE_XMLTV)
    assert epg_channels == {
        "news.example": "Example News",
        "sports.example": "Example Sports",
    }

    playlist = parse_m3u(
        """#EXTM3U
#EXTINF:-1 tvg-id="NEWS.EXAMPLE",News HD
https://stream.example.com/news.m3u8
#EXTINF:-1 tvg-id="unknown.id",Mystery TV
https://stream.example.com/mystery.m3u8
#EXTINF:-1,No ID Channel
https://stream.example.com/noid.m3u8
"""
    )

    report = match_epg(playlist, epg_channels)
    assert report.epg_channel_count == 2
    assert [ch.name for ch in report.matched] == ["News HD"]
    assert [ch.name for ch in report.unmatched] == ["Mystery TV"]
    assert [ch.name for ch in report.missing_tvg_id] == ["No ID Channel"]


def test_parse_xmltv_gzip_and_rejects_entity_or_invalid_xml(tmp_path: Path) -> None:
    """Supports .xml.gz files and rejects invalid XML or entity declarations."""
    gz_path = tmp_path / "guide.xml.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8") as handle:
        handle.write(SAMPLE_XMLTV)

    assert len(parse_xmltv_file(gz_path)) == 2

    with pytest.raises(PlaylistParseError, match="ENTITY"):
        parse_xmltv_channels('<!DOCTYPE tv [<!ENTITY x "y">]><tv/>')

    with pytest.raises(PlaylistParseError, match="Invalid XMLTV"):
        parse_xmltv_channels("<tv><unclosed>")


def test_epg_cli_with_bundled_examples() -> None:
    """CLI epg command works in text and JSON modes against bundled examples."""
    examples = Path(__file__).resolve().parent.parent / "examples"
    sample_m3u = examples / "sample.m3u"
    sample_epg = examples / "sample_epg.xml"

    text_res = runner.invoke(app, ["epg", str(sample_m3u), str(sample_epg)])
    assert text_res.exit_code == 0
    assert "Matched TVG IDs: 2" in text_res.stdout
    assert "Unmatched TVG IDs: 1" in text_res.stdout
    assert "music.example" in text_res.stdout

    json_res = runner.invoke(app, ["epg", str(sample_m3u), str(sample_epg), "--json"])
    assert json_res.exit_code == 0
    data = json.loads(json_res.stdout)
    assert data["matched_count"] == 2
    assert data["unmatched_count"] == 1
