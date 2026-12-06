"""Custom exceptions for M3U Toolkit."""


class M3UToolError(Exception):
    """Base exception for all M3U Toolkit errors."""


class PlaylistParseError(M3UToolError):
    """Raised when an M3U playlist file cannot be read or parsed."""
