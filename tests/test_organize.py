"""Unit and CLI tests for sort, merge, and split commands."""

from pathlib import Path

from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.organize import merge_playlists, sort_playlist, split_playlist_by_group
from m3utool.parser import parse_m3u, parse_m3u_file

runner = CliRunner()

UNSORTED_PLAYLIST = """#EXTM3U
#EXTINF:-1 group-title="Sports",Zeta Sports
https://stream.example.com/z.m3u8
#EXTINF:-1,Ungrouped Alpha
https://stream.example.com/u.m3u8
#EXTINF:-1 group-title="News",Beta News
https://stream.example.com/b.m3u8
#EXTINF:-1 group-title="News",Alpha News
https://stream.example.com/a.m3u8
"""


def test_sort_playlist_by_name_and_group_name() -> None:
    """Sorts channels by name or group-name with ungrouped entries placed last."""
    playlist = parse_m3u(UNSORTED_PLAYLIST)

    by_group_name = sort_playlist(playlist, by="group-name")
    assert [ch.name for ch in by_group_name.channels] == [
        "Alpha News",
        "Beta News",
        "Zeta Sports",
        "Ungrouped Alpha",
    ]

    by_name = sort_playlist(playlist, by="name")
    assert [ch.name for ch in by_name.channels] == [
        "Alpha News",
        "Beta News",
        "Ungrouped Alpha",
        "Zeta Sports",
    ]


def test_merge_playlists_with_optional_deduplication() -> None:
    """Merges multiple playlists and supports optional URL deduplication."""
    pl1 = parse_m3u("#EXTM3U\n#EXTINF:-1,Ch1\nhttps://stream.example.com/1.m3u8\n")
    pl2 = parse_m3u(
        "#EXTM3U\n"
        "#EXTINF:-1,Ch1 Dup\nhttps://stream.example.com/1.m3u8\n"
        "#EXTINF:-1,Ch2\nhttps://stream.example.com/2.m3u8\n"
    )

    merged_all = merge_playlists([pl1, pl2])
    assert len(merged_all.channels) == 3

    merged_dedup = merge_playlists([pl1, pl2], deduplicate=True)
    assert [ch.name for ch in merged_dedup.channels] == ["Ch1", "Ch2"]


def test_split_playlist_by_group_sanitizes_filenames(tmp_path: Path) -> None:
    """Splits channels into safe per-group M3U files inside the target directory."""
    content = """#EXTM3U
#EXTINF:-1 group-title="../News & Info",Channel 1
https://stream.example.com/1.m3u8
#EXTINF:-1 group-title="Sports/Live",Channel 2
https://stream.example.com/2.m3u8
#EXTINF:-1,Channel 3
https://stream.example.com/3.m3u8
"""
    playlist = parse_m3u(content)
    written = split_playlist_by_group(playlist, tmp_path / "groups")

    assert len(written) == 3
    for path in written.values():
        assert path.parent == tmp_path / "groups"
        assert path.exists()


def test_sort_merge_split_cli(tmp_path: Path) -> None:
    """Exercises sort, merge, and split CLI commands end-to-end."""
    p1 = tmp_path / "p1.m3u"
    p2 = tmp_path / "p2.m3u"
    p1.write_text(UNSORTED_PLAYLIST, encoding="utf-8")
    p2.write_text("#EXTM3U\n#EXTINF:-1 group-title=\"News\",Alpha News\nhttps://stream.example.com/a.m3u8\n", encoding="utf-8")

    sorted_out = tmp_path / "sorted.m3u"
    sort_res = runner.invoke(app, ["sort", str(p1), "-o", str(sorted_out), "--by", "name"])
    assert sort_res.exit_code == 0
    assert [ch.name for ch in parse_m3u_file(sorted_out).channels] == [
        "Alpha News",
        "Beta News",
        "Ungrouped Alpha",
        "Zeta Sports",
    ]

    merged_out = tmp_path / "merged.m3u"
    merge_res = runner.invoke(
        app, ["merge", str(p1), str(p2), "-o", str(merged_out), "--deduplicate"]
    )
    assert merge_res.exit_code == 0
    assert len(parse_m3u_file(merged_out).channels) == 4

    split_dir = tmp_path / "split_out"
    split_res = runner.invoke(app, ["split", str(p1), "-o", str(split_dir)])
    assert split_res.exit_code == 0
    assert "Split into 3 group file(s)" in split_res.stdout
