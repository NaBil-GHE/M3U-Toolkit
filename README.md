# M3U Toolkit

A beginner-friendly, open-source Python command-line toolkit for parsing, analyzing, searching, filtering, organizing, validating, comparing, converting, and checking M3U/M3U8 playlists.

## Features

- **Resilient M3U/M3U8 parser**: Supports `#EXTM3U`, `#EXTINF`, `tvg-id`, `tvg-name`, `tvg-logo`, `group-title`, extra attributes, multi-line directives (`#EXTGRP`, `#EXTVLCOPT`, comments), UTF-8 / UTF-8 BOM, and graceful handling of malformed entries.
- **Playlist insights (`info`, `groups`, `search`)**: Inspect summary stats, list group counts, and run case-insensitive searches—with `--json` output for scripting.
- **Playlist organization (`filter`, `sort`, `merge`, `split`, `deduplicate`)**: Filter by group/regex/metadata, sort channels, merge multiple playlists, split by group, and remove duplicates safely without modifying original files unless explicitly requested.
- **Quality & EPG tools (`validate`, `epg`, `diff`)**: Validate playlist structure/URLs/metadata, match `tvg-id` entries against XMLTV EPG guides (`.xml` / `.xml.gz`), and compare two playlists.
- **M3U ↔ JSON conversion (`convert`)**: Lossless bidirectional conversion preserving playlist and channel metadata.
- **Indicative stream checker (`check`)**: Bounded-concurrency `httpx` availability checks with a live progress bar, configurable timeouts, redirect handling, automatic credential redaction, CSV/JSON reports, and optional `--export-working` output.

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

All examples below use the fictional files bundled in `examples/` (`*.example.com` URLs only).

### Version & Help

```bash
m3utool --help
m3utool version
```

### Playlist Information & Groups (`info`, `groups`)

```bash
m3utool info examples/sample.m3u
m3utool info examples/sample.m3u --json

m3utool groups examples/sample.m3u
m3utool groups examples/sample.m3u --sort name --json
```

### Search Channels (`search`)

```bash
m3utool search examples/sample.m3u "sports"
m3utool search examples/sample.m3u "news.example" --json
```

### Filter, Sort, Merge, and Split (`filter`, `sort`, `merge`, `split`)

```bash
# Keep only News channels that have a logo
m3utool filter examples/sample.m3u -o news.m3u --group News --has-logo

# Exclude a group and match a name pattern
m3utool filter examples/sample.m3u -o filtered.m3u --exclude-group Music --name-regex "HD|1"

# Sort channels by group then name (default), or by name only
m3utool sort examples/sample.m3u -o sorted.m3u --by group-name

# Merge multiple playlists and remove duplicate URLs
m3utool merge examples/sample.m3u examples/sample_updated.m3u -o merged.m3u --deduplicate

# Split a playlist into one M3U file per group
m3utool split examples/sample.m3u -o by_group/
```

### Deduplicate Playlist (`deduplicate`)

```bash
# Deduplicate by stream URL (original file stays untouched)
m3utool deduplicate examples/sample_updated.m3u -o clean.m3u

# Also deduplicate by normalized channel name
m3utool deduplicate examples/sample_updated.m3u -o clean.m3u --by-name

# Explicitly overwrite the original file in place
m3utool deduplicate my_playlist.m3u --in-place
```

### Validate & Match XMLTV EPG (`validate`, `epg`)

```bash
# Check for parse warnings, invalid URLs, duplicates, and missing metadata
m3utool validate examples/sample.m3u
m3utool validate examples/sample_updated.m3u --strict --json

# Match playlist tvg-id values against an XMLTV guide (.xml or .xml.gz)
m3utool epg examples/sample.m3u examples/sample_epg.xml
m3utool epg examples/sample.m3u examples/sample_epg.xml --json
```

### Compare Two Playlists (`diff`)

```bash
m3utool diff examples/sample.m3u examples/sample_updated.m3u
m3utool diff examples/sample.m3u examples/sample_updated.m3u --json
```

### Convert Between M3U and JSON (`convert`)

```bash
m3utool convert examples/sample.m3u -o playlist.json
m3utool convert playlist.json -o rebuilt.m3u
```

### Check Stream Availability (`check`)

```bash
# Check with default settings (5s timeout, 10 concurrent requests)
m3utool check my_playlist.m3u --output report.csv

# Export JSON report and save only HTTP 2xx channels to a new playlist
m3utool check my_playlist.m3u -o report.json --export-working working.m3u --timeout 3 --concurrency 5
```

## Limitations & Responsible Use

- **Indicative HTTP checks only**: `m3utool check` sends lightweight `HEAD` requests (falling back to a header-only streaming `GET` on `405`/`501`) and **never** downloads or saves media streams. An HTTP `200 OK` response is indicative only and does not guarantee that a media stream is valid or playable in a video player.
- **No authentication bypass**: Protected streams (`401`/`403`) are reported as HTTP errors without attempting to bypass access controls.
- **Credential protection**: Embedded URL credentials (`user:pass@host`) and sensitive query parameters (`token`, `password`, `api_key`, etc.) are automatically stripped or redacted before writing terminal output or CSV/JSON reports.
- **Authorization**: Only check URLs and playlists that you are authorized to access. Never commit private playlists, real credentials, or personal data.

## Development, CI & Releases

Run the test suite, linter, and static type checker locally:

```bash
pytest -v
ruff check src tests
mypy src tests
```

- **CI**: [.github/workflows/ci.yml](.github/workflows/ci.yml) runs `ruff`, `mypy`, and `pytest` on pushes and pull requests to `main`.
- **PyPI Releases**: [.github/workflows/release.yml](.github/workflows/release.yml) builds and publishes releases automatically via PyPI Trusted Publishing when a version tag (`v*`) is pushed.

## Project Structure

```text
m3u-toolkit/
├── .github/workflows/
│   ├── ci.yml                 # Automated CI (pytest, ruff, mypy)
│   └── release.yml            # Tag-triggered PyPI release workflow
├── examples/
│   ├── sample.m3u             # Sample playlist (fictional URLs)
│   ├── sample_updated.m3u     # Updated sample for diff/deduplicate demos
│   └── sample_epg.xml         # Sample XMLTV EPG guide
├── src/m3utool/
│   ├── __init__.py            # Package version
│   ├── checker.py             # Async httpx stream availability checker
│   ├── cli.py                 # Typer CLI commands
│   ├── convert.py             # M3U <-> JSON conversion
│   ├── deduplicate.py         # Duplicate detection and removal
│   ├── diff.py                # Playlist comparison
│   ├── epg.py                 # XMLTV EPG parser and matcher
│   ├── exceptions.py          # Custom toolkit exceptions
│   ├── filtering.py           # Group counts and channel filtering
│   ├── info.py                # Playlist summary statistics
│   ├── models.py              # Typed Channel and Playlist dataclasses
│   ├── organize.py            # Sort, merge, and split utilities
│   ├── parser.py              # Standalone M3U/M3U8 parser
│   ├── search.py              # Case-insensitive channel search
│   ├── validate.py            # Playlist validator
│   └── writer.py              # M3U serializer
├── tests/                     # Unit and CLI test suite
└── pyproject.toml             # Packaging, ruff, mypy, and pytest config
```
