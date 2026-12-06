"""Unit and CLI tests for the playlist information feature."""

from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.info import analyze_playlist
from m3utool.parser import parse_m3u

runner = CliRunner()


def test_analyze_playlist_counts_metrics_accurately() -> None:
    """Computes total entries, unique URLs, groups, and missing metadata counts."""
    content = """#EXTM3U
#EXTINF:-1 tvg-id="news.1" group-title="News",News One
https://stream.example.com/news1.m3u8
#EXTINF:-1 tvg-id="news.2" group-title="News",News Two
https://stream.example.com/news1.m3u8
#EXTINF:-1 group-title="Sports",Sports One
https://stream.example.com/sports1.m3u8
#EXTINF:-1 tvg-id="misc.1",Ungrouped Channel
https://stream.example.com/misc1.m3u8
#EXTINF:-1,Bare Channel
https://stream.example.com/bare.m3u8
"""
    playlist = parse_m3u(content)
    stats = analyze_playlist(playlist)

    assert stats.total_entries == 5
    assert stats.unique_urls == 4
    assert stats.group_count == 2
    assert stats.without_group == 2
    assert stats.without_tvg_id == 2
    assert stats.warning_count == 0


def test_analyze_empty_playlist() -> None:
    """Returns zero for all metrics on an empty playlist."""
    playlist = parse_m3u("#EXTM3U\n")
    stats = analyze_playlist(playlist)

    assert stats.total_entries == 0
    assert stats.unique_urls == 0
    assert stats.group_count == 0
    assert stats.without_group == 0
    assert stats.without_tvg_id == 0
    assert stats.warning_count == 0


def test_info_cli_displays_summary(tmp_path: Path) -> None:
    """The info command outputs all required playlist statistics."""
    playlist_file = tmp_path / "test.m3u"
    playlist_file.write_text(
        """#EXTM3U
#EXTINF:-1 tvg-id="ch1" group-title="News",Channel 1
https://stream.example.com/1.m3u8
#EXTINF:-1 group-title="News",Channel 2
https://stream.example.com/1.m3u8
#EXTINF:-1,Channel 3
https://stream.example.com/3.m3u8
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["info", str(playlist_file)])

    assert result.exit_code == 0
    assert "Total entries: 3" in result.stdout
    assert "Unique stream URLs: 2" in result.stdout
    assert "Groups: 1" in result.stdout
    assert "Entries without group: 1" in result.stdout
    assert "Entries without TVG ID: 2" in result.stdout


def test_info_cli_missing_file_returns_error(tmp_path: Path) -> None:
    """The info command exits with code 1 and prints an error for a missing file."""
    missing_file = tmp_path / "missing.m3u"

    result = runner.invoke(app, ["info", str(missing_file)])

    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "not found" in result.output
