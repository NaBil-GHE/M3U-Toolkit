# M3U Toolkit

A beginner-friendly, open-source Python command-line toolkit for parsing, analyzing, cleaning, and managing M3U/M3U8 playlists.

## Requirements

- Python 3.12+

## Installation

Create a virtual environment and install the package in editable mode with development dependencies:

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

## Usage

Check that the CLI is installed:

```bash
m3utool --help
m3utool version
```

## Running Tests

```bash
pytest
```

## Project Structure

```text
m3u-toolkit/
├── examples/
│   └── sample.m3u        # Sample playlist using fictional URLs
├── src/
│   └── m3utool/
│       ├── __init__.py   # Package metadata and version
│       └── cli.py        # Typer CLI entry point
├── tests/
│   └── test_cli.py       # CLI tests
└── pyproject.toml        # Packaging and tool configuration
```
