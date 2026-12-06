"""Unit and CLI tests for playlist validation."""

import json
from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.parser import parse_m3u
from m3utool.validate import validate_playlist

runner = CliRunner()


def test_validate_clean_playlist_passes_strict() -> None:
    """A well-formed playlist with complete metadata has zero errors and warnings."""
    content = """#EXTM3U
#EXTINF:-1 tvg-id="news.1" group-title="News",Example News
https://stream.example.com/news.m3u8
"""
    report = validate_playlist(parse_m3u(content))

    assert report.error_count == 0
    assert report.warning_count == 0
    assert report.is_valid(strict=True) is True


def test_validate_detects_errors_and_warnings_and_redacts_urls() -> None:
    """Reports parse warnings, invalid URLs, duplicates, and missing fields safely."""
    content = """#EXTM3U
#EXTINF:-1,Orphan Entry
#EXTINF:-1 tvg-id="c1" group-title="News",Channel 1
https://user:secret@stream.example.com/1.m3u8
#EXTINF:-1,Duplicate Channel
https://user:secret@stream.example.com/1.m3u8
#EXTINF:-1 tvg-id="c3" group-title="News",Bad URL
not-a-valid-url
"""
    report = validate_playlist(parse_m3u(content))
    codes = {issue.code for issue in report.issues}

    assert "parse_warning" in codes
    assert "invalid_url" in codes
    assert "duplicate_url" in codes
    assert "missing_group" in codes
    assert "missing_tvg_id" in codes
    assert report.is_valid() is False
    assert all("secret" not in issue.message for issue in report.issues)


def test_validate_cli_exit_codes_and_json(tmp_path: Path) -> None:
    """Returns exit code 0 for valid, 1 in strict mode with warnings, and supports --json."""
    warn_only = tmp_path / "warn.m3u"
    warn_only.write_text(
        "#EXTM3U\n#EXTINF:-1,No Group Or ID\nhttps://stream.example.com/1.m3u8\n",
        encoding="utf-8",
    )

    normal = runner.invoke(app, ["validate", str(warn_only)])
    assert normal.exit_code == 0
    assert "Result: VALID" in normal.stdout

    strict_res = runner.invoke(app, ["validate", str(warn_only), "--strict", "--json"])
    assert strict_res.exit_code == 1
    data = json.loads(strict_res.stdout)
    assert data["valid"] is False
    assert data["warning_count"] == 2
