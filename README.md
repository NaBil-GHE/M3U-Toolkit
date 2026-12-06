# M3U Toolkit

A beginner-friendly, open-source Python command-line toolkit for parsing, analyzing, searching, cleaning, comparing, converting, and checking M3U/M3U8 playlists.

## Features

- **Resilient M3U/M3U8 parser**: Supports `#EXTM3U`, `#EXTINF`, `tvg-id`, `tvg-name`, `tvg-logo`, `group-title`, extra attributes, multi-line directives (`#EXTGRP`, `#EXTVLCOPT`, comments), UTF-8 / UTF-8 BOM, and graceful handling of malformed entries.
- **Playlist statistics (`info`)**: Quickly inspect entry counts, unique stream URLs, groups, and missing metadata.
- **Channel search (`search`)**: Case-insensitive search across channel names, TVG IDs, and groups.
- **Safe deduplication (`deduplicate`)**: Remove duplicate stream URLs (and optionally normalized channel names) without modifying your original file unless explicitly requested.
- **Playlist comparison (`diff`)**: Report added entries, removed entries, changed metadata, and duplicate URLs between two playlists.
- **M3U ↔ JSON conversion (`convert`)**: Lossless bidirectional conversion preserving playlist and channel metadata.
- **Indicative stream checker (`check`)**: Bounded-concurrency `httpx` availability checks with configurable timeouts, redirect handling, automatic credential redaction, and CSV/JSON reports.

## Requirements

- Python 3.12+

## Installation

Create a virtual environment and install the package in editable mode with development tools:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Or with [`uv`](https://docs.astral.sh/uv/):

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

## CLI Usage & Examples

All examples below use the fictional playlists bundled in `examples/` (`*.example.com` URLs only).

### Check Version & Help

```bash
m3utool --help
m3utool version
```

### Playlist Information (`info`)

```bash
m3utool info examples/sample.m3u
```

Displays total entries, unique stream URLs, distinct groups, entries without a group, and entries without a TVG ID.

### Search Channels (`search`)

```bash
m3utool search examples/sample.m3u "sports"
m3utool search examples/sample.m3u "news.example"
```

Performs a case-insensitive search across channel display name, `tvg-name`, `tvg-id`, and `group-title`.

### Deduplicate Playlist (`deduplicate`)

```bash
# Deduplicate by stream URL and write to a new file (original stays untouched)
m3utool deduplicate examples/sample_updated.m3u -o clean.m3u

# Also deduplicate by normalized channel name (case- and whitespace-insensitive)
m3utool deduplicate examples/sample_updated.m3u -o clean.m3u --by-name

# Explicitly overwrite the original file in place
m3utool deduplicate my_playlist.m3u --in-place
```

### Compare Two Playlists (`diff`)

```bash
m3utool diff examples/sample.m3u examples/sample_updated.m3u
```

Reports added entries, removed entries, field-level metadata changes, and duplicate entries in either playlist.

### Convert Between M3U and JSON (`convert`)

```bash
# M3U -> JSON
m3utool convert examples/sample.m3u -o playlist.json

# JSON -> M3U
m3utool convert playlist.json -o rebuilt.m3u
```

### Check Stream Availability (`check`)

```bash
# Check with default settings (5s timeout, 10 concurrent requests)
m3utool check my_playlist.m3u --output report.csv

# Custom timeout, concurrency, and JSON report
m3utool check my_playlist.m3u -o report.json --timeout 3 --concurrency 5
```

## Limitations & Responsible Use

- **Indicative HTTP checks only**: `m3utool check` sends lightweight `HEAD` requests (falling back to a header-only streaming `GET` on `405`/`501`) and **never** downloads or saves media streams. An HTTP `200 OK` response is indicative only and does not guarantee that a media stream is valid or playable in a video player.
- **No authentication bypass**: Protected streams (`401`/`403`) are reported as HTTP errors without attempting to bypass access controls.
- **Credential protection**: Embedded URL credentials (`user:pass@host`) and sensitive query parameters (`token`, `password`, `api_key`, etc.) are automatically stripped or redacted before writing terminal output or CSV/JSON reports.
- **Authorization**: Only check URLs and playlists that you are authorized to access. Never commit private playlists, real credentials, or personal data.

## Development & Quality Checks

Run the test suite, linter, and static type checker locally:

```bash
pytest -v
ruff check src tests
mypy src tests
```

GitHub Actions automatically runs these checks on pushes and pull requests to `main` via `.github/workflows/ci.yml`.

## Project Structure

```text
m3u-toolkit/
├── .github/workflows/ci.yml   # Automated CI (pytest, ruff, mypy)
├── examples/
│   ├── sample.m3u             # Sample playlist (fictional URLs)
│   └── sample_updated.m3u     # Updated sample for diff/deduplicate demos
├── src/m3utool/
│   ├── __init__.py            # Package version
│   ├── checker.py             # Async httpx stream availability checker
│   ├── cli.py                 # Typer CLI commands
│   ├── convert.py             # M3U <-> JSON conversion
│   ├── deduplicate.py         # Duplicate detection and removal
│   ├── diff.py                # Playlist comparison
│   ├── exceptions.py          # Custom toolkit exceptions
│   ├── info.py                # Playlist summary statistics
│   ├── models.py              # Typed Channel and Playlist dataclasses
│   ├── parser.py              # Standalone M3U/M3U8 parser
│   ├── search.py              # Case-insensitive channel search
│   └── writer.py              # M3U serializer
├── tests/                     # Unit and CLI test suite
└── pyproject.toml             # Packaging, ruff, mypy, and pytest config
```
