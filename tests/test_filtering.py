"""Unit and CLI tests for groups and filter commands."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from m3utool.cli import app
from m3utool.exceptions import M3UToolError
from m3utool.filtering import filter_playlist, summarize_groups
from m3utool.parser import parse_m3u, parse_m3u_file

runner = CliRunner()

MULTI_GROUP_PLAYLIST = """#EXTM3U
#EXTINF:-1 tvg-id="n1" tvg-logo="https://assets.example.com/n1.png" group-title="News",News HD 1
https://stream.example.com/n1.m3u8
#EXTINF:-1 tvg-id="n2" group-title="News",News SD 2
https://stream.example.com/n2.m3u8
#EXTINF:-1 tvg-id="s1" tvg-logo="https://assets.example.com/s1.png" group-title="Sports",Sports Live HD
https://stream.example.com/s1.m3u8
#EXTINF:-1 group-title="Music",Jazz Radio
https://stream.example.com/m1.m3u8
#EXTINF:-1,Ungrouped Stream
https://stream.example.com/u1.m3u8
"""


def test_summarize_groups_sorts_by_count_and_name() -> None:
    """Counts channels per group and supports sorting by count or name."""
    playlist = parse_m3u(MULTI_GROUP_PLAYLIST)

    by_count = summarize_groups(playlist, sort_by="count")
    assert by_count.total_channels == 5
    assert by_count.ungrouped_count == 1
    assert by_count.groups == [("News", 2), ("Music", 1), ("Sports", 1)]

    by_name = summarize_groups(playlist, sort_by="name")
    assert by_name.groups == [("Music", 1), ("News", 2), ("Sports", 1)]

    with pytest.raises(M3UToolError, match="Invalid sort option"):
        summarize_groups(playlist, sort_by="invalid")


def test_filter_playlist_supports_all_criteria() -> None:
    """Filters by include/exclude groups, regex, logo, and tvg-id."""
    playlist = parse_m3u(MULTI_GROUP_PLAYLIST)

    by_group = filter_playlist(playlist, include_groups=["news", "sports"])
    assert [ch.name for ch in by_group.channels] == [
        "News HD 1",
        "News SD 2",
        "Sports Live HD",
    ]

    excluded = filter_playlist(playlist, exclude_groups=["news"])
    assert [ch.name for ch in excluded.channels] == [
        "Sports Live HD",
        "Jazz Radio",
        "Ungrouped Stream",
    ]

    hd_with_logo = filter_playlist(playlist, name_regex=r"\bHD\b", has_logo=True, has_tvg_id=True)
    assert [ch.name for ch in hd_with_logo.channels] == ["News HD 1", "Sports Live HD"]

    with pytest.raises(M3UToolError, match="Invalid regular expression"):
        filter_playlist(playlist, name_regex="[unclosed")


def test_groups_and_filter_cli(tmp_path: Path) -> None:
    """Tests groups (text & JSON) and filter commands via CLI."""
    src = tmp_path / "in.m3u"
    out = tmp_path / "out.m3u"
    src.write_text(MULTI_GROUP_PLAYLIST, encoding="utf-8")

    groups_res = runner.invoke(app, ["groups", str(src)])
    assert groups_res.exit_code == 0
    assert "News: 2" in groups_res.stdout
    assert "(ungrouped): 1" in groups_res.stdout

    groups_json = runner.invoke(app, ["groups", str(src), "--json"])
    assert groups_json.exit_code == 0
    data = json.loads(groups_json.stdout)
    assert data["group_count"] == 3
    assert data["ungrouped_count"] == 1

    filter_res = runner.invoke(
        app,
        ["filter", str(src), "-o", str(out), "--group", "News", "--has-logo"],
    )
    assert filter_res.exit_code == 0
    assert "Filtered 1 of 5" in filter_res.stdout
    written = parse_m3u_file(out)
    assert [ch.name for ch in written.channels] == ["News HD 1"]
