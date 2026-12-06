"""Command-line interface for M3U Toolkit."""

from pathlib import Path
from typing import Annotated

import typer

from m3utool import __version__
from m3utool.deduplicate import deduplicate_playlist
from m3utool.exceptions import M3UToolError, PlaylistParseError
from m3utool.info import analyze_playlist
from m3utool.parser import parse_m3u_file
from m3utool.search import search_channels
from m3utool.writer import write_m3u_file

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


@app.command()
def search(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the M3U/M3U8 playlist file."),
    ],
    query: Annotated[
        str,
        typer.Argument(
            help="Case-insensitive search term matching name, TVG ID, or group."
        ),
    ],
) -> None:
    """Search for channels by name, TVG ID, or group."""
    try:
        playlist = parse_m3u_file(playlist_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    matches = search_channels(playlist, query)
    if not matches:
        typer.echo(f'No matching channels found for "{query}".')
        return

    typer.echo(f"Found {len(matches)} matching channel(s):")
    for index, channel in enumerate(matches, start=1):
        name = channel.name or "(unnamed)"
        group = channel.group_title or "-"
        tvg_id = channel.tvg_id or "-"
        typer.echo(f"{index}. {name} [group: {group} | tvg-id: {tvg_id}]")
        typer.echo(f"   {channel.url}")


@app.command()
def deduplicate(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the input M3U/M3U8 playlist file."),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Path to write the cleaned playlist.",
        ),
    ] = None,
    by_name: Annotated[
        bool,
        typer.Option(
            "--by-name",
            help="Also detect duplicates using normalized channel names.",
        ),
    ] = False,
    in_place: Annotated[
        bool,
        typer.Option(
            "--in-place",
            help="Explicitly overwrite the original playlist file.",
        ),
    ] = False,
) -> None:
    """Remove duplicate channels from an M3U playlist."""
    if output is not None and in_place:
        typer.echo(
            "Error: Use either --output/-o or --in-place, not both.",
            err=True,
        )
        raise typer.Exit(code=1)

    if output is None and not in_place:
        typer.echo(
            "Error: Specify an output file with -o/--output "
            "(or pass --in-place to overwrite the original playlist).",
            err=True,
        )
        raise typer.Exit(code=1)

    target_path = playlist_path if in_place else output
    assert target_path is not None

    if not in_place and target_path.resolve() == playlist_path.resolve():
        typer.echo(
            "Error: Output path matches the input playlist. "
            "Use --in-place to explicitly overwrite the original file.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        playlist = parse_m3u_file(playlist_path)
        result = deduplicate_playlist(playlist, by_name=by_name)
        write_m3u_file(result.playlist, target_path)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Original entries: {result.original_count}")
    typer.echo(f"Kept entries: {result.kept_count}")
    typer.echo(f"Removed duplicates: {result.removed_count}")
    typer.echo(f"Wrote cleaned playlist to: {target_path}")


if __name__ == "__main__":
    app()
