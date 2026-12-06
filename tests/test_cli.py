"""Tests for the m3utool CLI."""

from typer.testing import CliRunner

from m3utool import __version__
from m3utool.cli import app

runner = CliRunner()


def test_version_command() -> None:
    """The version command prints the package version and exits cleanly."""
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert f"m3utool {__version__}" in result.stdout


def test_help_option() -> None:
    """The --help flag displays usage information."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Parse, analyze, clean, and manage M3U/M3U8 playlists." in result.stdout
    assert "version" in result.stdout
