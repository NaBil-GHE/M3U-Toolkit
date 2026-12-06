"""Unit and CLI tests for playlist comparison."""

from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.diff import diff_playlists
from m3utool.parser import parse_m3u

runner = CliRunner()

OLD_PLAYLIST = """#EXTM3U
#EXTINF:-1 tvg-id="news.1" group-title="News",Example News
https://stream.example.com/news.m3u8
#EXTINF:-1 tvg-id="sports.1" group-title="Sports",Example Sports
https://stream.example.com/sports.m3u8
#EXTINF:-1 tvg-id="old.dup" group-title="News",Duplicate Old News
https://stream.example.com/news.m3u8
"""

NEW_PLAYLIST = """#EXTM3U
#EXTINF:-1 tvg-id="news.1" group-title="World News",Example News HD
https://stream.example.com/news.m3u8
#EXTINF:-1 tvg-id="music.1" group-title="Music",Example Music
https://stream.example.com/music.m3u8
#EXTINF:-1 tvg-id="music.dup" group-title="Music",Duplicate New Music
https://stream.example.com/music.m3u8
"""


def test_diff_playlists_detects_added_removed_changed_and_duplicates() -> None:
    """Accurately identifies additions, removals, metadata changes, and duplicates."""
    old_pl = parse_m3u(OLD_PLAYLIST)
    new_pl = parse_m3u(NEW_PLAYLIST)

    report = diff_playlists(old_pl, new_pl)

    assert report.has_differences is True
    assert [ch.name for ch in report.added] == ["Example Music"]
    assert [ch.name for ch in report.removed] == ["Example Sports"]
    assert len(report.changed) == 1
    assert report.changed[0].url == "https://stream.example.com/news.m3u8"
    assert report.changed[0].changes == {
        "name": ("Example News", "Example News HD"),
        "group_title": ("News", "World News"),
    }
    assert [ch.name for ch in report.duplicates_in_old] == ["Duplicate Old News"]
    assert [ch.name for ch in report.duplicates_in_new] == ["Duplicate New Music"]


def test_diff_identical_playlists_reports_no_differences() -> None:
    """Identical playlists without duplicates report zero differences."""
    content = """#EXTM3U
#EXTINF:-1 tvg-id="a" group-title="Group",Channel A
https://stream.example.com/a.m3u8
"""
    report = diff_playlists(parse_m3u(content), parse_m3u(content))

    assert report.has_differences is False
    assert report.added == []
    assert report.removed == []
    assert report.changed == []
    assert report.duplicates_in_old == []
    assert report.duplicates_in_new == []


def test_diff_cli_displays_full_report(tmp_path: Path) -> None:
    """The diff CLI command prints added, removed, changed, and duplicate sections."""
    old_file = tmp_path / "old.m3u"
    new_file = tmp_path / "new.m3u"
    old_file.write_text(OLD_PLAYLIST, encoding="utf-8")
    new_file.write_text(NEW_PLAYLIST, encoding="utf-8")

    result = runner.invoke(app, ["diff", str(old_file), str(new_file)])

    assert result.exit_code == 0
    assert "Added entries: 1" in result.stdout
    assert "+ Example Music" in result.stdout
    assert "Removed entries: 1" in result.stdout
    assert "- Example Sports" in result.stdout
    assert "Changed metadata: 1" in result.stdout
    assert "group_title: 'News' -> 'World News'" in result.stdout
    assert "Duplicate entries (old): 1" in result.stdout
    assert "Duplicate entries (new): 1" in result.stdout


def test_diff_cli_missing_file_returns_error(tmp_path: Path) -> None:
    """Exits with code 1 when either playlist file is missing."""
    existing = tmp_path / "old.m3u"
    existing.write_text("#EXTM3U\n", encoding="utf-8")
    missing = tmp_path / "missing.m3u"

    result = runner.invoke(app, ["diff", str(existing), str(missing)])

    assert result.exit_code == 1
    assert "Error:" in result.output
