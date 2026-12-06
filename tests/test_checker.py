"""Unit and CLI tests for the stream availability checker."""

import asyncio
import csv
import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from m3utool.checker import (
    INDICATIVE_NOTE,
    StreamCheckResult,
    check_playlist,
    export_report,
    sanitize_url,
)
from m3utool.cli import app
from m3utool.exceptions import M3UToolError
from m3utool.parser import parse_m3u

runner = CliRunner()


def test_sanitize_url_strips_userinfo_and_redacts_sensitive_params() -> None:
    """Removes embedded credentials and redacts secret query parameters."""
    raw = (
        "https://alice:supersecret@stream.example.com:8443/live/ch1.m3u8"
        "?token=abc123&quality=hd&password=pw"
    )
    sanitized = sanitize_url(raw)

    assert "alice" not in sanitized
    assert "supersecret" not in sanitized
    assert "abc123" not in sanitized
    assert "pw" not in sanitized
    assert "stream.example.com:8443/live/ch1.m3u8" in sanitized
    assert "token=REDACTED" in sanitized
    assert "password=REDACTED" in sanitized
    assert "quality=hd" in sanitized


def test_check_playlist_handles_ok_redirect_fallback_errors_and_schemes() -> None:
    """Handles 200, redirects, 405 HEAD->GET fallback, HTTP errors, timeouts, and connect errors."""
    content = """#EXTM3U
#EXTINF:-1 group-title="News",OK Stream
https://stream.example.com/ok.m3u8
#EXTINF:-1 group-title="News",Redirect Stream
https://stream.example.com/old.m3u8?token=secret1
#EXTINF:-1 group-title="Sports",Head Not Allowed
https://stream.example.com/get-only.m3u8
#EXTINF:-1 group-title="Auth",Auth Required
https://user:pass@stream.example.com/private.m3u8
#EXTINF:-1 group-title="Slow",Timeout Stream
https://stream.example.com/timeout.m3u8
#EXTINF:-1 group-title="Down",Connect Error
https://user:secretpass@stream.example.com/down.m3u8
#EXTINF:-1 group-title="Other",RTMP Stream
rtmp://stream.example.com/live/1
"""
    playlist = parse_m3u(content)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/ok.m3u8":
            return httpx.Response(200)
        if path == "/old.m3u8":
            return httpx.Response(
                302,
                headers={
                    "Location": "https://cdn.example.com/new.m3u8?token=secret2"
                },
            )
        if path == "/new.m3u8":
            return httpx.Response(200)
        if path == "/get-only.m3u8":
            if request.method == "HEAD":
                return httpx.Response(405)
            return httpx.Response(200)
        if path == "/private.m3u8":
            return httpx.Response(401)
        if path == "/timeout.m3u8":
            raise httpx.ReadTimeout("timed out", request=request)
        if path == "/down.m3u8":
            raise httpx.ConnectError(
                f"Failed to connect to {request.url}", request=request
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    results = check_playlist(playlist, timeout=2.0, max_concurrency=4, transport=transport)

    assert len(results) == 7

    ok_res = results[0]
    assert ok_res.status == "ok"
    assert ok_res.http_status == 200
    assert ok_res.redirected is False
    assert ok_res.response_time_ms is not None

    redir_res = results[1]
    assert redir_res.status == "ok"
    assert redir_res.http_status == 200
    assert redir_res.redirected is True
    assert redir_res.final_url == "https://cdn.example.com/new.m3u8?token=REDACTED"
    assert "secret1" not in redir_res.url
    assert "secret2" not in (redir_res.final_url or "")

    fallback_res = results[2]
    assert fallback_res.status == "ok"
    assert fallback_res.http_status == 200

    auth_res = results[3]
    assert auth_res.status == "http_error"
    assert auth_res.http_status == 401
    assert "user" not in auth_res.url
    assert "pass" not in auth_res.url

    timeout_res = results[4]
    assert timeout_res.status == "timeout"
    assert timeout_res.http_status is None

    conn_res = results[5]
    assert conn_res.status == "connection_error"
    assert "secretpass" not in conn_res.url
    assert "secretpass" not in (conn_res.error or "")

    rtmp_res = results[6]
    assert rtmp_res.status == "unsupported_scheme"
    assert rtmp_res.http_status is None


def test_check_playlist_respects_concurrency_limit() -> None:
    """Enforces the configured maximum number of concurrent requests."""
    lines = ["#EXTM3U"]
    for idx in range(6):
        lines.append(f"#EXTINF:-1,Channel {idx}")
        lines.append(f"https://stream.example.com/ch{idx}.m3u8")
    playlist = parse_m3u("\n".join(lines))

    active = 0
    peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return httpx.Response(200)

    transport = httpx.MockTransport(handler)
    results = check_playlist(playlist, max_concurrency=2, transport=transport)

    assert len(results) == 6
    assert all(r.status == "ok" for r in results)
    assert peak <= 2


def test_export_report_csv_and_json(tmp_path: Path) -> None:
    """Exports sanitized check results to both CSV and JSON files."""
    sample_results = [
        StreamCheckResult(
            name="News HD",
            group_title="News",
            url="https://stream.example.com/news.m3u8?token=REDACTED",
            status="ok",
            http_status=200,
            response_time_ms=42.5,
            redirected=False,
            final_url=None,
            error=None,
        )
    ]

    csv_path = tmp_path / "report.csv"
    json_path = tmp_path / "report.json"

    assert export_report(sample_results, csv_path) == "csv"
    assert export_report(sample_results, json_path) == "json"

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["name"] == "News HD"
    assert rows[0]["http_status"] == "200"

    json_data = json.loads(json_path.read_text(encoding="utf-8"))
    assert json_data["note"] == INDICATIVE_NOTE
    assert json_data["summary"]["ok"] == 1
    assert json_data["results"][0]["url"].endswith("token=REDACTED")


def test_check_playlist_validates_arguments() -> None:
    """Raises M3UToolError for non-positive timeout or concurrency."""
    playlist = parse_m3u("#EXTM3U\n")

    with pytest.raises(M3UToolError, match="Timeout"):
        check_playlist(playlist, timeout=0)

    with pytest.raises(M3UToolError, match="Concurrency"):
        check_playlist(playlist, max_concurrency=0)


def test_check_cli_writes_report_and_prints_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI check command exports CSV report and displays summary with indicative note."""
    playlist_file = tmp_path / "playlist.m3u"
    playlist_file.write_text(
        "#EXTM3U\n#EXTINF:-1,Example News\nhttps://stream.example.com/news.m3u8\n",
        encoding="utf-8",
    )
    report_csv = tmp_path / "report.csv"

    mock_results = [
        StreamCheckResult(
            name="Example News",
            group_title=None,
            url="https://stream.example.com/news.m3u8",
            status="ok",
            http_status=200,
            response_time_ms=15.0,
            redirected=False,
            final_url=None,
            error=None,
        )
    ]

    monkeypatch.setattr(
        "m3utool.cli.check_playlist",
        lambda playlist, timeout, max_concurrency: mock_results,
    )

    result = runner.invoke(
        app,
        ["check", str(playlist_file), "--output", str(report_csv), "--timeout", "3"],
    )

    assert result.exit_code == 0
    assert "Checked entries: 1" in result.stdout
    assert "OK (2xx): 1" in result.stdout
    assert "Report saved to:" in result.stdout
    assert INDICATIVE_NOTE in result.stdout
    assert report_csv.exists()


def test_check_cli_rejects_unsupported_report_format(tmp_path: Path) -> None:
    """Exits with code 1 for unsupported report file extensions."""
    playlist_file = tmp_path / "playlist.m3u"
    playlist_file.write_text("#EXTM3U\n", encoding="utf-8")

    result = runner.invoke(
        app,
        ["check", str(playlist_file), "--output", str(tmp_path / "report.xml")],
    )

    assert result.exit_code == 1
    assert "Unsupported report format" in result.output
