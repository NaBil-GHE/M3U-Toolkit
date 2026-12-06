"""Asynchronous HTTP stream availability checker with credential redaction.

Note: HTTP status checks are indicative only and do not guarantee that a media
stream is playable. Only check URLs that you are authorized to access.
"""

import asyncio
import csv
import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from m3utool.exceptions import M3UToolError
from m3utool.models import Channel, Playlist

INDICATIVE_NOTE = (
    "HTTP results are indicative only and are not definitive proof that a "
    "media stream is playable."
)

_SENSITIVE_QUERY_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "auth",
        "key",
        "pass",
        "password",
        "pwd",
        "secret",
        "sig",
        "signature",
        "token",
        "user",
        "username",
    }
)

_HEAD_FALLBACK_STATUSES = frozenset({405, 501})


@dataclass(frozen=True, slots=True)
class StreamCheckResult:
    """Indicative HTTP availability result for a single playlist entry."""

    name: str
    group_title: str | None
    url: str
    status: str
    http_status: int | None
    response_time_ms: float | None
    redirected: bool
    final_url: str | None
    error: str | None = None


def sanitize_url(url: str) -> str:
    """Remove embedded userinfo and redact sensitive query parameters from a URL."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<invalid-url>"

    hostname = parts.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"

    netloc = hostname
    if parts.port is not None:
        netloc = f"{hostname}:{parts.port}"
    elif not hostname and parts.netloc:
        # Preserve host portion while stripping any userinfo before '@'
        netloc = parts.netloc.rsplit("@", 1)[-1]

    if parts.query:
        sanitized_pairs = [
            (key, "REDACTED" if key.lower() in _SENSITIVE_QUERY_KEYS else value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
        ]
        query = urlencode(sanitized_pairs)
    else:
        query = ""

    return urlunsplit((parts.scheme, netloc, parts.path, query, ""))


def _sanitize_error_message(message: str, raw_url: str, safe_url: str) -> str:
    """Ensure raw URLs containing credentials never appear in error strings."""
    if raw_url and raw_url in message:
        return message.replace(raw_url, safe_url)
    return message


async def _check_single_channel(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    channel: Channel,
) -> StreamCheckResult:
    """Check one channel's HTTP responsiveness without downloading media data."""
    safe_url = sanitize_url(channel.url)
    scheme = urlsplit(channel.url).scheme.lower()
    if scheme not in {"http", "https"}:
        return StreamCheckResult(
            name=channel.name,
            group_title=channel.group_title,
            url=safe_url,
            status="unsupported_scheme",
            http_status=None,
            response_time_ms=None,
            redirected=False,
            final_url=None,
            error=f"Unsupported URL scheme: {scheme or 'none'}",
        )

    async with semaphore:
        start = time.perf_counter()
        try:
            response = await client.head(channel.url, follow_redirects=True)
            if response.status_code in _HEAD_FALLBACK_STATUSES:
                # Fall back to streaming GET and close immediately without reading body.
                async with client.stream(
                    "GET", channel.url, follow_redirects=True
                ) as streamed_response:
                    status_code = streamed_response.status_code
                    redirected = bool(streamed_response.history)
                    final_url = (
                        sanitize_url(str(streamed_response.url))
                        if redirected
                        else None
                    )
            else:
                status_code = response.status_code
                redirected = bool(response.history)
                final_url = sanitize_url(str(response.url)) if redirected else None

            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            status = "ok" if 200 <= status_code < 300 else "http_error"

            return StreamCheckResult(
                name=channel.name,
                group_title=channel.group_title,
                url=safe_url,
                status=status,
                http_status=status_code,
                response_time_ms=elapsed_ms,
                redirected=redirected,
                final_url=final_url,
                error=None,
            )
        except httpx.TimeoutException:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return StreamCheckResult(
                name=channel.name,
                group_title=channel.group_title,
                url=safe_url,
                status="timeout",
                http_status=None,
                response_time_ms=elapsed_ms,
                redirected=False,
                final_url=None,
                error="Request timed out",
            )
        except httpx.ConnectError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return StreamCheckResult(
                name=channel.name,
                group_title=channel.group_title,
                url=safe_url,
                status="connection_error",
                http_status=None,
                response_time_ms=elapsed_ms,
                redirected=False,
                final_url=None,
                error=_sanitize_error_message(str(exc), channel.url, safe_url),
            )
        except httpx.HTTPError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return StreamCheckResult(
                name=channel.name,
                group_title=channel.group_title,
                url=safe_url,
                status="error",
                http_status=None,
                response_time_ms=elapsed_ms,
                redirected=False,
                final_url=None,
                error=_sanitize_error_message(str(exc), channel.url, safe_url),
            )


async def check_playlist_async(
    playlist: Playlist,
    *,
    timeout: float = 5.0,
    max_concurrency: int = 10,
    transport: httpx.AsyncBaseTransport | None = None,
    on_progress: Callable[[StreamCheckResult], None] | None = None,
) -> list[StreamCheckResult]:
    """Check all channels in a playlist concurrently with bounded concurrency."""
    if timeout <= 0:
        raise M3UToolError("Timeout must be greater than 0 seconds.")
    if max_concurrency < 1:
        raise M3UToolError("Concurrency must be at least 1.")

    semaphore = asyncio.Semaphore(max_concurrency)
    client_timeout = httpx.Timeout(timeout)

    async def _run_one(client: httpx.AsyncClient, channel: Channel) -> StreamCheckResult:
        result = await _check_single_channel(client, semaphore, channel)
        if on_progress is not None:
            on_progress(result)
        return result

    async with httpx.AsyncClient(
        timeout=client_timeout,
        follow_redirects=True,
        transport=transport,
    ) as client:
        tasks = [_run_one(client, channel) for channel in playlist.channels]
        return list(await asyncio.gather(*tasks))


def check_playlist(
    playlist: Playlist,
    *,
    timeout: float = 5.0,
    max_concurrency: int = 10,
    transport: httpx.AsyncBaseTransport | None = None,
    on_progress: Callable[[StreamCheckResult], None] | None = None,
) -> list[StreamCheckResult]:
    """Synchronous wrapper around check_playlist_async."""
    return asyncio.run(
        check_playlist_async(
            playlist,
            timeout=timeout,
            max_concurrency=max_concurrency,
            transport=transport,
            on_progress=on_progress,
        )
    )


def filter_working_playlist(
    playlist: Playlist,
    results: list[StreamCheckResult],
) -> Playlist:
    """Return a new Playlist containing only channels that responded with HTTP 2xx."""
    working_channels = [
        channel
        for channel, result in zip(playlist.channels, results, strict=True)
        if result.status == "ok"
    ]
    return Playlist(
        channels=working_channels,
        header_attributes=dict(playlist.header_attributes),
        header_comments=list(playlist.header_comments),
    )


def summarize_results(results: list[StreamCheckResult]) -> dict[str, int]:
    """Count results by status category."""
    return {
        "total": len(results),
        "ok": sum(1 for r in results if r.status == "ok"),
        "http_error": sum(1 for r in results if r.status == "http_error"),
        "timeout": sum(1 for r in results if r.status == "timeout"),
        "connection_error": sum(1 for r in results if r.status == "connection_error"),
        "other_error": sum(
            1
            for r in results
            if r.status not in {"ok", "http_error", "timeout", "connection_error"}
        ),
    }


def export_report_csv(results: list[StreamCheckResult], path: Path | str) -> None:
    """Export stream check results to a CSV file with sanitized URLs."""
    file_path = Path(path)
    fieldnames = [
        "name",
        "group_title",
        "url",
        "status",
        "http_status",
        "response_time_ms",
        "redirected",
        "final_url",
        "error",
    ]
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with file_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for result in results:
                writer.writerow(asdict(result))
    except OSError as exc:
        raise M3UToolError(f"Failed to write CSV report: {file_path}") from exc


def export_report_json(results: list[StreamCheckResult], path: Path | str) -> None:
    """Export stream check results to a formatted UTF-8 JSON file."""
    file_path = Path(path)
    payload: dict[str, Any] = {
        "note": INDICATIVE_NOTE,
        "summary": summarize_results(results),
        "results": [asdict(result) for result in results],
    }
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise M3UToolError(f"Failed to write JSON report: {file_path}") from exc


def export_report(results: list[StreamCheckResult], path: Path | str) -> str:
    """Export results as CSV or JSON based on the output file extension."""
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        export_report_csv(results, file_path)
        return "csv"
    if suffix == ".json":
        export_report_json(results, file_path)
        return "json"
    raise M3UToolError(
        f"Unsupported report format {suffix!r} for {file_path}. "
        "Supported extensions: .csv, .json"
    )
