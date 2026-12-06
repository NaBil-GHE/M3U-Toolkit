"""End-to-end tests verifying CLI workflows against the bundled example playlists."""

from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app

runner = CliRunner()
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_examples_info_and_search() -> None:
    """Bundled sample.m3u works cleanly with info and search commands."""
    sample = EXAMPLES_DIR / "sample.m3u"

    info_result = runner.invoke(app, ["info", str(sample)])
    assert info_result.exit_code == 0
    assert "Total entries: 3" in info_result.stdout
    assert "Unique stream URLs: 3" in info_result.stdout

    search_result = runner.invoke(app, ["search", str(sample), "news"])
    assert search_result.exit_code == 0
    assert "Example News HD" in search_result.stdout


def test_examples_diff_deduplicate_and_convert(tmp_path: Path) -> None:
    """Bundled sample playlists work end-to-end with diff, deduplicate, and convert."""
    old_sample = EXAMPLES_DIR / "sample.m3u"
    new_sample = EXAMPLES_DIR / "sample_updated.m3u"

    diff_result = runner.invoke(app, ["diff", str(old_sample), str(new_sample)])
    assert diff_result.exit_code == 0
    assert "Added entries: 1" in diff_result.stdout
    assert "Removed entries: 1" in diff_result.stdout
    assert "Changed metadata: 1" in diff_result.stdout
    assert "Duplicate entries (new): 1" in diff_result.stdout

    cleaned_m3u = tmp_path / "clean.m3u"
    dedup_result = runner.invoke(
        app, ["deduplicate", str(new_sample), "-o", str(cleaned_m3u)]
    )
    assert dedup_result.exit_code == 0
    assert "Removed duplicates: 1" in dedup_result.stdout
    assert cleaned_m3u.exists()

    out_json = tmp_path / "sample.json"
    to_json = runner.invoke(app, ["convert", str(cleaned_m3u), "-o", str(out_json)])
    assert to_json.exit_code == 0
    assert "Converted 3 channel(s) from M3U to JSON" in to_json.stdout

    rebuilt_m3u = tmp_path / "rebuilt.m3u"
    to_m3u = runner.invoke(app, ["convert", str(out_json), "-o", str(rebuilt_m3u)])
    assert to_m3u.exit_code == 0
    assert "Converted 3 channel(s) from JSON to M3U" in to_m3u.stdout
