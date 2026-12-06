"""Unit and CLI tests for M3U <-> JSON conversion."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.convert import playlist_from_json, playlist_to_json
from m3utool.exceptions import PlaylistParseError
from m3utool.parser import parse_m3u, parse_m3u_file

runner = CliRunner()

RICH_PLAYLIST = """#EXTM3U url-tvg="https://epg.example.com/guide.xml"
# Sample comment
#EXTINF:-1 tvg-id="news.example" tvg-name="Example News" tvg-logo="https://assets.example.com/news.png" group-title="News" tvg-chno="1",Example News HD
#EXTVLCOPT:http-user-agent=ExamplePlayer/1.0
https://stream.example.com/live/news/index.m3u8
#EXTINF:90 tvg-id="music.example" group-title="Music",Étoile FM
https://stream.example.com/live/music/index.m3u8
"""


def test_m3u_json_round_trip_preserves_metadata() -> None:
    """Converting M3U -> JSON -> Playlist preserves all supported metadata."""
    original = parse_m3u(RICH_PLAYLIST)

    json_text = playlist_to_json(original)
    parsed_back = playlist_from_json(json_text)

    assert parsed_back.header_attributes == original.header_attributes
    assert parsed_back.header_comments == original.header_comments
    assert len(parsed_back.channels) == 2

    first = parsed_back.channels[0]
    assert first.name == "Example News HD"
    assert first.url == "https://stream.example.com/live/news/index.m3u8"
    assert first.duration == -1.0
    assert first.tvg_id == "news.example"
    assert first.tvg_name == "Example News"
    assert first.tvg_logo == "https://assets.example.com/news.png"
    assert first.group_title == "News"
    assert first.attributes == {"tvg-chno": "1"}
    assert first.extra_lines == ["#EXTVLCOPT:http-user-agent=ExamplePlayer/1.0"]

    second = parsed_back.channels[1]
    assert second.name == "Étoile FM"
    assert second.duration == 90.0


def test_playlist_from_json_supports_channel_list_shortcut() -> None:
    """Accepts a top-level JSON array of channel objects."""
    raw = json.dumps(
        [
            {
                "name": "Channel One",
                "url": "https://stream.example.com/one.m3u8",
                "group_title": "General",
            }
        ]
    )
    playlist = playlist_from_json(raw)

    assert len(playlist.channels) == 1
    assert playlist.channels[0].name == "Channel One"
    assert playlist.channels[0].group_title == "General"


def test_playlist_from_json_rejects_invalid_input() -> None:
    """Raises PlaylistParseError for malformed JSON or missing required fields."""
    with pytest.raises(PlaylistParseError, match="Invalid JSON"):
        playlist_from_json("{not valid json")

    with pytest.raises(PlaylistParseError, match="channels"):
        playlist_from_json('{"unexpected": true}')

    with pytest.raises(PlaylistParseError, match="url"):
        playlist_from_json('{"channels": [{"name": "Missing URL"}]}')


def test_convert_cli_m3u_to_json_and_back_to_m3u(tmp_path: Path) -> None:
    """CLI supports converting M3U -> JSON and JSON -> M3U cleanly."""
    m3u_in = tmp_path / "input.m3u"
    json_out = tmp_path / "playlist.json"
    m3u_out = tmp_path / "rebuilt.m3u"
    m3u_in.write_text(RICH_PLAYLIST, encoding="utf-8")

    to_json = runner.invoke(app, ["convert", str(m3u_in), "-o", str(json_out)])
    assert to_json.exit_code == 0
    assert "Converted 2 channel(s) from M3U to JSON" in to_json.stdout

    json_data = json.loads(json_out.read_text(encoding="utf-8"))
    assert len(json_data["channels"]) == 2
    assert json_data["channels"][0]["tvg_id"] == "news.example"

    to_m3u = runner.invoke(app, ["convert", str(json_out), "-o", str(m3u_out)])
    assert to_m3u.exit_code == 0
    assert "Converted 2 channel(s) from JSON to M3U" in to_m3u.stdout

    rebuilt = parse_m3u_file(m3u_out)
    assert [ch.name for ch in rebuilt.channels] == ["Example News HD", "Étoile FM"]
    assert rebuilt.channels[0].tvg_logo == "https://assets.example.com/news.png"
    assert rebuilt.channels[0].extra_lines == [
        "#EXTVLCOPT:http-user-agent=ExamplePlayer/1.0"
    ]


def test_convert_cli_rejects_unsupported_extension_and_same_path(
    tmp_path: Path,
) -> None:
    """Rejects unsupported file extensions and refuses overwriting the input path."""
    source = tmp_path / "input.m3u"
    source.write_text(RICH_PLAYLIST, encoding="utf-8")
    bad_ext = tmp_path / "output.txt"

    bad_result = runner.invoke(app, ["convert", str(source), "-o", str(bad_ext)])
    assert bad_result.exit_code == 1
    assert "Unsupported file extension" in bad_result.output

    same_result = runner.invoke(app, ["convert", str(source), "-o", str(source)])
    assert same_result.exit_code == 1
    assert "different from the input path" in same_result.output
