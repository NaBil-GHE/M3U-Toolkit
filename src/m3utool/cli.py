"""Command-line interface for M3U Toolkit."""

import typer

from m3utool import __version__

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


if __name__ == "__main__":
    app()
