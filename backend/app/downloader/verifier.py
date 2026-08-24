"""Post-download verification: size + streaming SHA-256."""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.downloader.exceptions import VerificationError

_HASH_BUFSIZE = 1024 * 1024


async def file_sha256(path: str | Path, progress_cb=None) -> str:
    """Compute SHA-256 without loading the file into RAM."""
    h = hashlib.sha256()
    looped_bytes = 0
    with Path(path).open("rb") as f:
        while True:
            block = f.read(_HASH_BUFSIZE)
            if not block:
                break
            h.update(block)
            looped_bytes += len(block)
            if progress_cb:
                await progress_cb(looped_bytes)
    return h.hexdigest()


async def verify_download(
    part_path: str | Path,
    *,
    expected_size: int | None = None,
    expected_sha256: str | None = None,
    progress_cb=None,
) -> str:
    """Verify size (when known) and checksum (when known).

    Returns the computed hex digest. Raises VerificationError on mismatch so a
    file is NEVER marked completed without actually being valid.
    """
    p = Path(part_path)
    actual_size = p.stat().st_size
    if expected_size is not None and actual_size != expected_size:
        raise VerificationError(
            f"Size mismatch: expected {expected_size} bytes, got {actual_size} bytes."
        )
    actual_sha = await file_sha256(p, progress_cb=progress_cb)
    if expected_sha256:
        expected = expected_sha256.strip().lower()
        if actual_sha.lower() != expected:
            raise VerificationError(
                f"Checksum mismatch: expected {expected}, got {actual_sha}. "
                "The file may be corrupted or was modified in transit."
            )
    return actual_sha
