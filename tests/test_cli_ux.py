"""Tests for --json CLI output, --export-working, and check progress callbacks."""

import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from m3utool.checker import StreamCheckResult, check_playlist
from m3utool.cli import app
from m3utool.parser import parse_m3u, parse_m3u_file

runner = CliRunner()
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_info_search_diff_json_output() -> None:
    """info, search, and diff support structured --json output."""
    sample = EXAMPLES / "sample.m3u"
    updated = EXAMPLES / "sample_updated.m3u"

    info_res = runner.invoke(app, ["info", str(sample), "--json"])
    assert info_res.exit_code == 0
    info_data = json.loads(info_res.stdout)
    assert info_data["total_entries"] == 3
    assert info_data["unique_urls"] == 3

    search_res = runner.invoke(app, ["search", str(sample), "sports", "--json"])
    assert search_res.exit_code == 0
    search_data = json.loads(search_res.stdout)
    assert search_data["match_count"] == 1
    assert search_data["matches"][0]["name"] == "Example Sports 1"

    diff_res = runner.invoke(app, ["diff", str(sample), str(updated), "--json"])
    assert diff_res.exit_code == 0
    diff_data = json.loads(diff_res.stdout)
    assert diff_data["has_differences"] is True
    assert len(diff_data["added"]) == 1
    assert len(diff_data["removed"]) == 1
    assert len(diff_data["changed"]) == 1


def test_check_progress_callback_and_export_working(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """check invokes on_progress per channel and --export-working writes only 2xx channels."""
    content = """#EXTM3U
#EXTINF:-1,Working Channel
https://stream.example.com/ok.m3u8
#EXTINF:-1,Broken Channel
https://stream.example.com/404.m3u8
"""
    playlist = parse_m3u(content)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200 if request.url.path == "/ok.m3u8" else 404)

    results = check_playlist(
        playlist,
        transport=httpx.MockTransport(handler),
        on_progress=lambda r: seen.append(r.name),
    )
    assert len(seen) == 2

    src = tmp_path / "in.m3u"
    working_out = tmp_path / "working.m3u"
    src.write_text(content, encoding="utf-8")

    monkeypatch.setattr(
        "m3utool.cli.check_playlist",
        lambda playlist, timeout, max_concurrency: results,
    )

    cli_res = runner.invoke(
        app,
        ["check", str(src), "--export-working", str(working_out)],
    )
    assert cli_res.exit_code == 0
    assert "Exported 1 working channel(s)" in cli_res.stdout

    exported = parse_m3u_file(working_out)
    assert [ch.name for ch in exported.channels] == ["Working Channel"]

    same_res = runner.invoke(
        app,
        ["check", str(src), "--export-working", str(src)],
    )
    assert same_res.exit_code == 1
    assert "must be different" in same_res.output
    assert isinstance(results[0], StreamCheckResult)
