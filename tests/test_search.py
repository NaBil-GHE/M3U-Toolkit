"""Unit and CLI tests for channel search."""

from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.parser import parse_m3u
from m3utool.search import search_channels

runner = CliRunner()

SAMPLE_PLAYLIST = """#EXTM3U
#EXTINF:-1 tvg-id="news.global" tvg-name="Global News" group-title="News",World News HD
https://stream.example.com/news.m3u8
#EXTINF:-1 tvg-id="sports.one" tvg-name="Sports One" group-title="Sports",Arena Sports 1
https://stream.example.com/sports1.m3u8
#EXTINF:-1 tvg-id="jazz.fm" group-title="Music",Smooth Jazz Radio
https://stream.example.com/jazz.m3u8
#EXTINF:-1,Local Weather
https://stream.example.com/weather.m3u8
"""


def test_search_matches_by_channel_name_case_insensitive() -> None:
    """Matches channel display name regardless of letter casing."""
    playlist = parse_m3u(SAMPLE_PLAYLIST)
    results = search_channels(playlist, "WORLD news")

    assert [ch.name for ch in results] == ["World News HD"]


def test_search_matches_by_tvg_id_and_tvg_name() -> None:
    """Matches channels by tvg-id or tvg-name."""
    playlist = parse_m3u(SAMPLE_PLAYLIST)

    by_id = search_channels(playlist, "JAZZ.FM")
    assert [ch.name for ch in by_id] == ["Smooth Jazz Radio"]

    by_tvg_name = search_channels(playlist, "global news")
    assert [ch.name for ch in by_tvg_name] == ["World News HD"]


def test_search_matches_by_group_title() -> None:
    """Matches channels by group-title."""
    playlist = parse_m3u(SAMPLE_PLAYLIST)
    results = search_channels(playlist, "sports")

    assert [ch.name for ch in results] == ["Arena Sports 1"]


def test_search_empty_or_unmatched_query_returns_empty_list() -> None:
    """Returns an empty list for blank queries or queries with no matches."""
    playlist = parse_m3u(SAMPLE_PLAYLIST)

    assert search_channels(playlist, "   ") == []
    assert search_channels(playlist, "nonexistent-channel") == []


def test_search_cli_outputs_matching_channels(tmp_path: Path) -> None:
    """The search CLI command displays matching channel details."""
    playlist_file = tmp_path / "channels.m3u"
    playlist_file.write_text(SAMPLE_PLAYLIST, encoding="utf-8")

    result = runner.invoke(app, ["search", str(playlist_file), "sports"])

    assert result.exit_code == 0
    assert "Found 1 matching channel(s):" in result.stdout
    assert "Arena Sports 1" in result.stdout
    assert "group: Sports" in result.stdout
    assert "tvg-id: sports.one" in result.stdout
    assert "https://stream.example.com/sports1.m3u8" in result.stdout


def test_search_cli_no_matches_message(tmp_path: Path) -> None:
    """The search CLI command prints a helpful message when nothing matches."""
    playlist_file = tmp_path / "channels.m3u"
    playlist_file.write_text(SAMPLE_PLAYLIST, encoding="utf-8")

    result = runner.invoke(app, ["search", str(playlist_file), "comedy"])

    assert result.exit_code == 0
    assert 'No matching channels found for "comedy".' in result.stdout


def test_search_cli_missing_file_returns_error(tmp_path: Path) -> None:
    """The search CLI command exits with code 1 when the playlist does not exist."""
    missing = tmp_path / "missing.m3u"

    result = runner.invoke(app, ["search", str(missing), "news"])

    assert result.exit_code == 1
    assert "Error:" in result.output
