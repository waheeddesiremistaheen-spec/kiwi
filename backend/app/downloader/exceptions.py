"""Exception taxonomy for the download engine."""
from __future__ import annotations

import errno


class DownloadError(Exception):
    """Base class for download failures."""


class RetryableHTTPError(DownloadError):
    """408/429/5xx — worth retrying with backoff."""

    def __init__(self, status_code: int, reason: str = "", retry_after: float | None = None):
        self.status_code = status_code
        self.reason = reason
        self.retry_after = retry_after
        super().__init__(f"HTTP {status_code} {reason}".rstrip())


class PermanentHTTPError(DownloadError):
    """4xx that will not fix itself (403, 404, 410...)."""

    def __init__(self, status_code: int, reason: str = ""):
        self.status_code = status_code
        self.reason = reason
        super().__init__(f"HTTP {status_code} {reason}".rstrip())


class RangeNotSatisfiable(DownloadError):
    """HTTP 416 — the local .part file is longer than the remote file."""


class NetworkError(DownloadError):
    """Connection reset / DNS failure / timeout — wait for network."""


class DiskSpaceError(DownloadError):
    pass


class FileTooLargeError(DownloadError):
    pass


class VerificationError(DownloadError):
    pass


class PauseRequested(Exception):
    """Internal control-flow signal (not an error)."""


class CancelRequested(Exception):
    """Internal control-flow signal (not an error)."""


def is_disk_full(exc: OSError) -> bool:
    return exc.errno in (errno.ENOSPC, errno.EDQUOT)
