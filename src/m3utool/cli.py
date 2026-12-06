"""Command-line interface for M3U Toolkit."""

import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer
from rich.progress import Progress

from m3utool import __version__
from m3utool.checker import (
    INDICATIVE_NOTE,
    check_playlist,
    export_report,
    filter_working_playlist,
    summarize_results,
)
from m3utool.convert import convert_file
from m3utool.deduplicate import deduplicate_playlist
from m3utool.diff import diff_playlists
from m3utool.epg import match_epg, parse_xmltv_file
from m3utool.exceptions import M3UToolError, PlaylistParseError
from m3utool.filtering import filter_playlist, summarize_groups
from m3utool.info import analyze_playlist
from m3utool.organize import merge_playlists, sort_playlist, split_playlist_by_group
from m3utool.parser import parse_m3u_file
from m3utool.search import search_channels
from m3utool.validate import validate_playlist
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
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output summary statistics as JSON."),
    ] = False,
) -> None:
    """Display summary statistics for an M3U playlist."""
    try:
        playlist = parse_m3u_file(playlist_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    stats = analyze_playlist(playlist)

    if as_json:
        payload = {"playlist": str(playlist_path), **asdict(stats)}
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return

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
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output matching channels as JSON."),
    ] = False,
) -> None:
    """Search for channels by name, TVG ID, or group."""
    try:
        playlist = parse_m3u_file(playlist_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    matches = search_channels(playlist, query)

    if as_json:
        payload = {
            "query": query,
            "match_count": len(matches),
            "matches": [
                {
                    "name": ch.name,
                    "url": ch.url,
                    "tvg_id": ch.tvg_id,
                    "tvg_name": ch.tvg_name,
                    "group_title": ch.group_title,
                }
                for ch in matches
            ],
        }
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return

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


@app.command()
def diff(
    old_path: Annotated[
        Path,
        typer.Argument(help="Path to the original (old) M3U/M3U8 playlist."),
    ],
    new_path: Annotated[
        Path,
        typer.Argument(help="Path to the updated (new) M3U/M3U8 playlist."),
    ],
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output diff report as JSON."),
    ] = False,
) -> None:
    """Compare two M3U playlists and report additions, removals, changes, and duplicates."""
    try:
        old_playlist = parse_m3u_file(old_path)
        new_playlist = parse_m3u_file(new_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    report = diff_playlists(old_playlist, new_playlist)

    if as_json:
        payload = {
            "has_differences": report.has_differences,
            "added": [{"name": ch.name, "url": ch.url} for ch in report.added],
            "removed": [{"name": ch.name, "url": ch.url} for ch in report.removed],
            "changed": [
                {
                    "name": item.new_channel.name,
                    "url": item.url,
                    "changes": {
                        field: {"old": old_val, "new": new_val}
                        for field, (old_val, new_val) in item.changes.items()
                    },
                }
                for item in report.changed
            ],
            "duplicates_in_old": [
                {"name": ch.name, "url": ch.url} for ch in report.duplicates_in_old
            ],
            "duplicates_in_new": [
                {"name": ch.name, "url": ch.url} for ch in report.duplicates_in_new
            ],
        }
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    typer.echo(f"Added entries: {len(report.added)}")
    for channel in report.added:
        name = channel.name or "(unnamed)"
        typer.echo(f"  + {name} ({channel.url})")

    typer.echo(f"Removed entries: {len(report.removed)}")
    for channel in report.removed:
        name = channel.name or "(unnamed)"
        typer.echo(f"  - {name} ({channel.url})")

    typer.echo(f"Changed metadata: {len(report.changed)}")
    for item in report.changed:
        name = item.new_channel.name or "(unnamed)"
        typer.echo(f"  ~ {name} ({item.url})")
        for field_name, (old_val, new_val) in item.changes.items():
            typer.echo(f"      {field_name}: {old_val!r} -> {new_val!r}")

    typer.echo(f"Duplicate entries (old): {len(report.duplicates_in_old)}")
    for channel in report.duplicates_in_old:
        name = channel.name or "(unnamed)"
        typer.echo(f"  ! {name} ({channel.url})")

    typer.echo(f"Duplicate entries (new): {len(report.duplicates_in_new)}")
    for channel in report.duplicates_in_new:
        name = channel.name or "(unnamed)"
        typer.echo(f"  ! {name} ({channel.url})")


@app.command()
def convert(
    input_path: Annotated[
        Path,
        typer.Argument(help="Path to the input playlist (.m3u, .m3u8, or .json)."),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Path to the output file (.json, .m3u, or .m3u8).",
        ),
    ],
) -> None:
    """Convert a playlist between M3U/M3U8 and JSON formats."""
    if input_path.resolve() == output.resolve():
        typer.echo(
            "Error: Output path must be different from the input path.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        source_fmt, target_fmt, count = convert_file(input_path, output)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Converted {count} channel(s) from {source_fmt.upper()} "
        f"to {target_fmt.upper()}: {output}"
    )


@app.command()
def check(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the M3U/M3U8 playlist file to check."),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Optional report output path (.csv or .json).",
        ),
    ] = None,
    export_working: Annotated[
        Path | None,
        typer.Option(
            "--export-working",
            help="Optional path to save only HTTP 2xx channels as a new M3U playlist.",
        ),
    ] = None,
    timeout: Annotated[
        float,
        typer.Option(
            "--timeout",
            "-t",
            help="Per-request timeout in seconds.",
        ),
    ] = 5.0,
    concurrency: Annotated[
        int,
        typer.Option(
            "--concurrency",
            "-c",
            help="Maximum number of concurrent HTTP requests.",
        ),
    ] = 10,
) -> None:
    """Check indicative HTTP availability of stream URLs in a playlist."""
    if output is not None and output.suffix.lower() not in {".csv", ".json"}:
        typer.echo(
            f"Error: Unsupported report format {output.suffix!r}. "
            "Supported extensions: .csv, .json",
            err=True,
        )
        raise typer.Exit(code=1)

    if export_working is not None and export_working.resolve() == playlist_path.resolve():
        typer.echo(
            "Error: --export-working path must be different from the input playlist.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        playlist = parse_m3u_file(playlist_path)
        if sys.stdout.isatty() and playlist.channels:
            with Progress() as progress:
                task_id = progress.add_task(
                    "Checking streams...", total=len(playlist.channels)
                )
                results = check_playlist(
                    playlist,
                    timeout=timeout,
                    max_concurrency=concurrency,
                    on_progress=lambda _res: progress.advance(task_id),
                )
        else:
            results = check_playlist(
                playlist,
                timeout=timeout,
                max_concurrency=concurrency,
            )

        if output is not None:
            export_report(results, output)

        working_count = 0
        if export_working is not None:
            working_playlist = filter_working_playlist(playlist, results)
            working_count = len(working_playlist.channels)
            write_m3u_file(working_playlist, export_working)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    summary = summarize_results(results)
    typer.echo(f"Checked entries: {summary['total']}")
    typer.echo(f"OK (2xx): {summary['ok']}")
    typer.echo(f"HTTP errors: {summary['http_error']}")
    typer.echo(f"Timeouts: {summary['timeout']}")
    typer.echo(f"Connection errors: {summary['connection_error']}")
    if summary["other_error"] > 0:
        typer.echo(f"Other errors: {summary['other_error']}")
    if output is not None:
        typer.echo(f"Report saved to: {output}")
    if export_working is not None:
        typer.echo(
            f"Exported {working_count} working channel(s) to: {export_working}"
        )
    typer.echo(f"Note: {INDICATIVE_NOTE}")


@app.command()
def groups(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the M3U/M3U8 playlist file."),
    ],
    sort_by: Annotated[
        str,
        typer.Option(
            "--sort",
            help="Sort groups by 'count' (default) or 'name'.",
        ),
    ] = "count",
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output group counts as JSON."),
    ] = False,
) -> None:
    """List all channel groups and their entry counts."""
    try:
        playlist = parse_m3u_file(playlist_path)
        summary = summarize_groups(playlist, sort_by=sort_by)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if as_json:
        payload = {
            "total_channels": summary.total_channels,
            "group_count": len(summary.groups),
            "ungrouped_count": summary.ungrouped_count,
            "groups": [
                {"name": name, "count": count} for name, count in summary.groups
            ],
        }
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    typer.echo(f"Total channels: {summary.total_channels}")
    typer.echo(f"Distinct groups: {len(summary.groups)}")
    for name, count in summary.groups:
        typer.echo(f"  {name}: {count}")
    if summary.ungrouped_count > 0:
        typer.echo(f"  (ungrouped): {summary.ungrouped_count}")


@app.command(name="filter")
def filter_cmd(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the input M3U/M3U8 playlist file."),
    ],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Path to write the filtered playlist."),
    ],
    group: Annotated[
        list[str] | None,
        typer.Option(
            "--group",
            "-g",
            help="Keep only channels in these groups (repeatable, case-insensitive).",
        ),
    ] = None,
    exclude_group: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude-group",
            "-x",
            help="Exclude channels in these groups (repeatable, case-insensitive).",
        ),
    ] = None,
    name_regex: Annotated[
        str | None,
        typer.Option(
            "--name-regex",
            help="Keep only channels whose display name matches this regex.",
        ),
    ] = None,
    has_logo: Annotated[
        bool,
        typer.Option("--has-logo", help="Keep only channels with a tvg-logo."),
    ] = False,
    has_tvg_id: Annotated[
        bool,
        typer.Option("--has-tvg-id", help="Keep only channels with a tvg-id."),
    ] = False,
) -> None:
    """Filter channels into a new M3U playlist."""
    if playlist_path.resolve() == output.resolve():
        typer.echo(
            "Error: Output path must be different from the input playlist.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        playlist = parse_m3u_file(playlist_path)
        filtered = filter_playlist(
            playlist,
            include_groups=group,
            exclude_groups=exclude_group,
            name_regex=name_regex,
            has_logo=has_logo,
            has_tvg_id=has_tvg_id,
        )
        write_m3u_file(filtered, output)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Filtered {len(filtered.channels)} of {len(playlist.channels)} "
        f"channel(s) to: {output}"
    )


@app.command(name="sort")
def sort_cmd(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the input M3U/M3U8 playlist file."),
    ],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Path to write the sorted playlist."),
    ],
    by: Annotated[
        str,
        typer.Option(
            "--by",
            help="Sort key: 'group-name' (default), 'group', or 'name'.",
        ),
    ] = "group-name",
    reverse: Annotated[
        bool,
        typer.Option("--reverse", "-r", help="Reverse the sort order."),
    ] = False,
) -> None:
    """Sort channels in an M3U playlist and write to a new file."""
    if playlist_path.resolve() == output.resolve():
        typer.echo(
            "Error: Output path must be different from the input playlist.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        playlist = parse_m3u_file(playlist_path)
        sorted_pl = sort_playlist(playlist, by=by, reverse=reverse)
        write_m3u_file(sorted_pl, output)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Sorted {len(sorted_pl.channels)} channel(s) by {by} to: {output}")


@app.command()
def merge(
    playlist_paths: Annotated[
        list[Path],
        typer.Argument(help="Two or more M3U/M3U8 playlist files to merge."),
    ],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Path to write the merged playlist."),
    ],
    deduplicate_entries: Annotated[
        bool,
        typer.Option(
            "--deduplicate",
            help="Remove duplicate stream URLs while merging.",
        ),
    ] = False,
    by_name: Annotated[
        bool,
        typer.Option(
            "--by-name",
            help="When used with --deduplicate, also deduplicate by normalized name.",
        ),
    ] = False,
) -> None:
    """Merge multiple M3U playlists into a single playlist file."""
    if len(playlist_paths) < 2:
        typer.echo("Error: Provide at least two playlists to merge.", err=True)
        raise typer.Exit(code=1)

    output_resolved = output.resolve()
    if any(path.resolve() == output_resolved for path in playlist_paths):
        typer.echo(
            "Error: Output path must be different from all input playlists.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        playlists = [parse_m3u_file(path) for path in playlist_paths]
        merged = merge_playlists(
            playlists,
            deduplicate=deduplicate_entries,
            by_name=by_name,
        )
        write_m3u_file(merged, output)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Merged {len(playlist_paths)} playlists ({len(merged.channels)} channel(s)) "
        f"to: {output}"
    )


@app.command()
def split(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the input M3U/M3U8 playlist file."),
    ],
    output_dir: Annotated[
        Path,
        typer.Option(
            "--output-dir",
            "-o",
            help="Directory where per-group playlist files will be created.",
        ),
    ],
) -> None:
    """Split a playlist into separate M3U files by group-title."""
    try:
        playlist = parse_m3u_file(playlist_path)
        written = split_playlist_by_group(playlist, output_dir)
    except M3UToolError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Split into {len(written)} group file(s) in: {output_dir}")
    for group_name, file_path in written.items():
        typer.echo(f"  {group_name} -> {file_path.name}")


@app.command()
def validate(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the M3U/M3U8 playlist file to validate."),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Treat warnings (duplicates, missing metadata) as failures.",
        ),
    ] = False,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output validation report as JSON."),
    ] = False,
) -> None:
    """Validate playlist structure, URLs, duplicates, and metadata completeness."""
    try:
        playlist = parse_m3u_file(playlist_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    report = validate_playlist(playlist)
    passed = report.is_valid(strict=strict)

    if as_json:
        payload = report.to_dict()
        payload["valid"] = passed
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        typer.echo(f"Validated {report.total_channels} channel(s) in {playlist_path}")
        typer.echo(f"Errors: {report.error_count} | Warnings: {report.warning_count}")
        for issue in report.issues:
            tag = "ERROR" if issue.severity == "error" else "WARN "
            typer.echo(f"  [{tag}] ({issue.code}) {issue.message}")
        if passed:
            typer.echo("Result: VALID")
        else:
            typer.echo("Result: INVALID")

    if not passed:
        raise typer.Exit(code=1)


@app.command()
def epg(
    playlist_path: Annotated[
        Path,
        typer.Argument(help="Path to the M3U/M3U8 playlist file."),
    ],
    epg_path: Annotated[
        Path,
        typer.Argument(help="Path to the XMLTV EPG guide file (.xml or .xml.gz)."),
    ],
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output EPG match report as JSON."),
    ] = False,
) -> None:
    """Match playlist channel TVG IDs against an XMLTV EPG guide."""
    try:
        playlist = parse_m3u_file(playlist_path)
        epg_channels = parse_xmltv_file(epg_path)
    except PlaylistParseError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    report = match_epg(playlist, epg_channels)

    if as_json:
        typer.echo(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return

    typer.echo(f"Playlist channels: {report.total_channels}")
    typer.echo(f"EPG channels available: {report.epg_channel_count}")
    typer.echo(f"Matched TVG IDs: {len(report.matched)}")
    typer.echo(f"Unmatched TVG IDs: {len(report.unmatched)}")
    for channel in report.unmatched:
        typer.echo(f"  - {channel.name or '(unnamed)'} (tvg-id: {channel.tvg_id})")
    typer.echo(f"Missing TVG ID: {len(report.missing_tvg_id)}")


if __name__ == "__main__":
    app()
