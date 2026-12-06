"""Structural and metadata validation for M3U playlists."""

from dataclasses import asdict, dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

from m3utool.checker import sanitize_url
from m3utool.models import Playlist

Severity = Literal["error", "warning"]


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """Single error or warning discovered while validating a playlist."""

    severity: Severity
    code: str
    message: str
    channel_index: int | None = None


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Aggregated validation report for a playlist."""

    total_channels: int
    issues: list[ValidationIssue]

    @property
    def error_count(self) -> int:
        """Number of error-level issues."""
        return sum(1 for issue in self.issues if issue.severity == "error")

    @property
    def warning_count(self) -> int:
        """Number of warning-level issues."""
        return sum(1 for issue in self.issues if issue.severity == "warning")

    def is_valid(self, *, strict: bool = False) -> bool:
        """Return True if there are no errors (and no warnings in strict mode)."""
        if self.error_count > 0:
            return False
        return not (strict and self.warning_count > 0)

    def to_dict(self) -> dict[str, Any]:
        """Serialize report into a JSON-friendly dictionary."""
        return {
            "total_channels": self.total_channels,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "valid": self.is_valid(),
            "issues": [asdict(issue) for issue in self.issues],
        }


def validate_playlist(playlist: Playlist) -> ValidationReport:
    """Validate a parsed Playlist for syntax warnings, bad URLs, duplicates, and missing fields."""
    issues: list[ValidationIssue] = []

    for warning in playlist.warnings:
        issues.append(
            ValidationIssue(
                severity="error",
                code="parse_warning",
                message=warning,
            )
        )

    seen_urls: dict[str, int] = {}

    for index, channel in enumerate(playlist.channels, start=1):
        parsed_url = urlsplit(channel.url)
        safe_url = sanitize_url(channel.url)

        if not parsed_url.scheme or not parsed_url.netloc:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="invalid_url",
                    message=f"Channel #{index}: invalid or incomplete URL ({safe_url})",
                    channel_index=index,
                )
            )

        if channel.url in seen_urls:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="duplicate_url",
                    message=(
                        f"Channel #{index}: duplicate stream URL "
                        f"(first seen at channel #{seen_urls[channel.url]}): {safe_url}"
                    ),
                    channel_index=index,
                )
            )
        else:
            seen_urls[channel.url] = index

        if not channel.name:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="missing_name",
                    message=f"Channel #{index}: missing display name",
                    channel_index=index,
                )
            )

        if channel.group_title is None:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="missing_group",
                    message=f"Channel #{index} ({channel.name or 'unnamed'}): missing group-title",
                    channel_index=index,
                )
            )

        if channel.tvg_id is None:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="missing_tvg_id",
                    message=f"Channel #{index} ({channel.name or 'unnamed'}): missing tvg-id",
                    channel_index=index,
                )
            )

    return ValidationReport(
        total_channels=len(playlist.channels),
        issues=issues,
    )
