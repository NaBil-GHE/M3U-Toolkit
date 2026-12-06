"""Command-line interface for M3U Toolkit."""

from pathlib import Path
from typing import Annotated

import typer

from m3utool import __version__
from m3utool.exceptions import PlaylistParseError
from m3utool.info import analyze_playlist
from m3utool.parser import parse_m3u_file

app = typer.Typer(
    name="m3utool",
    help="Parse, analyze, clean, and manage M3U/M3U8 playlists.",
    no_args_is_help=True,
)


@app.callback()
def main() -> None:
    """M3U Toolkit command-line interface."""


@app.command()
def version() -> None:
    """Show the installed version of m3utool."""
    typer.echo(f"m3utool {__version__}")


@app.command()
def info(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the M3U/M3U8 playlist file."),
    ],
) -> None:
    """Display summary statistics for an M3U playlist."""
    try:
        playlist = parse_m3u_file(playlist_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    stats = analyze_playlist(playlist)

    typer.echo(f"Playlist: {playlist_path}")
    typer.echo(f"Total entries: {stats.total_entries}")
    typer.echo(f"Unique stream URLs: {stats.unique_urls}")
    typer.echo(f"Groups: {stats.group_count}")
    typer.echo(f"Entries without group: {stats.without_group}")
    typer.echo(f"Entries without TVG ID: {stats.without_tvg_id}")
    if stats.warning_count > 0:
        typer.echo(f"Parse warnings: {stats.warning_count}")


if __name__ == "__main__":
    app()
