"""Unit and CLI tests for playlist deduplication and M3U writing."""

from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.deduplicate import deduplicate_playlist, normalize_channel_name
from m3utool.parser import parse_m3u, parse_m3u_file
from m3utool.writer import format_m3u

runner = CliRunner()

DUPLICATE_PLAYLIST = """#EXTM3U url-tvg="https://epg.example.com/guide.xml"
# Header note
#EXTINF:-1 tvg-id="news.1" group-title="News",Example News HD
https://stream.example.com/news.m3u8
#EXTINF:-1 tvg-id="news.dup" group-title="News",Example News Duplicate URL
https://stream.example.com/news.m3u8
#EXTINF:-1 tvg-id="news.mirror" group-title="News",  example   news hd
https://stream.example.com/news-backup.m3u8
#EXTINF:-1 tvg-id="sports.1" group-title="Sports",Sports 1
https://stream.example.com/sports1.m3u8
"""


def test_normalize_channel_name() -> None:
    """Normalizes casing and collapses redundant whitespace."""
    assert normalize_channel_name("  Example   News  HD ") == "example news hd"


def test_deduplicate_by_url_preserves_first_occurrence() -> None:
    """Removes duplicate URLs by default while keeping distinct URLs with similar names."""
    playlist = parse_m3u(DUPLICATE_PLAYLIST)
    result = deduplicate_playlist(playlist)

    assert result.original_count == 4
    assert result.kept_count == 3
    assert result.removed_count == 1
    assert [ch.name for ch in result.playlist.channels] == [
        "Example News HD",
        "example   news hd",
        "Sports 1",
    ]
    assert [ch.name for ch in result.removed] == ["Example News Duplicate URL"]
    assert result.playlist.header_attributes == {
        "url-tvg": "https://epg.example.com/guide.xml"
    }
    assert result.playlist.header_comments == ["# Header note"]


def test_deduplicate_by_url_and_normalized_name() -> None:
    """Removes both URL duplicates and normalized channel-name duplicates when enabled."""
    playlist = parse_m3u(DUPLICATE_PLAYLIST)
    result = deduplicate_playlist(playlist, by_name=True)

    assert result.original_count == 4
    assert result.kept_count == 2
    assert result.removed_count == 2
    assert [ch.name for ch in result.playlist.channels] == [
        "Example News HD",
        "Sports 1",
    ]


def test_deduplicate_by_name_does_not_collapse_unnamed_channels() -> None:
    """Unnamed channels with distinct URLs are not treated as name duplicates."""
    content = """#EXTM3U
https://stream.example.com/unnamed1.m3u8
https://stream.example.com/unnamed2.m3u8
"""
    playlist = parse_m3u(content)
    result = deduplicate_playlist(playlist, by_name=True)

    assert result.kept_count == 2
    assert result.removed_count == 0


def test_format_m3u_round_trip() -> None:
    """Serialized M3U output can be parsed back with metadata intact."""
    playlist = parse_m3u(DUPLICATE_PLAYLIST)
    deduped = deduplicate_playlist(playlist, by_name=True).playlist

    serialized = format_m3u(deduped)
    reparsed = parse_m3u(serialized)

    assert reparsed.header_attributes == deduped.header_attributes
    assert reparsed.header_comments == deduped.header_comments
    assert [ch.name for ch in reparsed.channels] == ["Example News HD", "Sports 1"]
    assert [ch.url for ch in reparsed.channels] == [
        "https://stream.example.com/news.m3u8",
        "https://stream.example.com/sports1.m3u8",
    ]


def test_deduplicate_cli_writes_new_file_without_modifying_original(
    tmp_path: Path,
) -> None:
    """Writing with -o leaves the original playlist completely unchanged."""
    source = tmp_path / "playlist.m3u"
    output = tmp_path / "clean.m3u"
    source.write_text(DUPLICATE_PLAYLIST, encoding="utf-8")

    result = runner.invoke(app, ["deduplicate", str(source), "-o", str(output)])

    assert result.exit_code == 0
    assert "Original entries: 4" in result.stdout
    assert "Kept entries: 3" in result.stdout
    assert "Removed duplicates: 1" in result.stdout
    assert source.read_text(encoding="utf-8") == DUPLICATE_PLAYLIST

    cleaned = parse_m3u_file(output)
    assert len(cleaned.channels) == 3


def test_deduplicate_cli_refuses_to_overwrite_without_in_place(tmp_path: Path) -> None:
    """Refuses to overwrite the source file unless --in-place is explicitly passed."""
    source = tmp_path / "playlist.m3u"
    source.write_text(DUPLICATE_PLAYLIST, encoding="utf-8")

    no_output = runner.invoke(app, ["deduplicate", str(source)])
    assert no_output.exit_code == 1
    assert "Error:" in no_output.output

    same_output = runner.invoke(app, ["deduplicate", str(source), "-o", str(source)])
    assert same_output.exit_code == 1
    assert "--in-place" in same_output.output
    assert source.read_text(encoding="utf-8") == DUPLICATE_PLAYLIST


def test_deduplicate_cli_in_place_and_by_name(tmp_path: Path) -> None:
    """Supports explicit --in-place overwrite combined with --by-name."""
    source = tmp_path / "playlist.m3u"
    source.write_text(DUPLICATE_PLAYLIST, encoding="utf-8")

    result = runner.invoke(
        app,
        ["deduplicate", str(source), "--by-name", "--in-place"],
    )

    assert result.exit_code == 0
    assert "Removed duplicates: 2" in result.stdout
    updated = parse_m3u_file(source)
    assert [ch.name for ch in updated.channels] == ["Example News HD", "Sports 1"]
