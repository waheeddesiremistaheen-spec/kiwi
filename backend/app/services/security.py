"""Security helpers: URL allowlisting, SSRF protection, filename sanitization.

Every download URL must pass :func:`validate_download_url`:

* only http/https schemes;
* host must be present in the allowlist (source domains + extra hosts);
* hosts resolving to private / link-local / loop-back ranges are rejected
  unless explicitly allowed (needed for the built-in demo catalog);
* userinfo (``user:pass@host``) is rejected.

Filenames are sanitized and any ``..`` traversal is rejected.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

_UNSAFE_FILENAME = re.compile(r"[<>:\"/\\|?*\x00-\x1f]")
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class SecurityError(ValueError):
    """Raised when a URL or filename fails a security check."""


def sanitize_filename(name: str, fallback: str = "download.bin") -> str:
    """Return a filesystem-safe filename (no directories, no traversal)."""
    name = (name or "").strip().replace("\\", "/")
    name = name.rsplit("/", 1)[-1]  # drop any directory component
    name = unicodedata.normalize("NFKD", name)
    name = _UNSAFE_FILENAME.sub("_", name).strip(" .")
    if not name or name in {".", ".."}:
        return fallback
    if "." in name:
        stem, ext = name.rsplit(".", 1)
    else:
        stem, ext = name, None
    if stem.upper() in _WINDOWS_RESERVED:
        stem = f"_{stem}"
        name = f"{stem}.{ext}" if ext else stem
    return name[:255]


def check_no_traversal(base_dir: str, candidate: str) -> str:
    """Ensure *candidate* stays inside *base_dir*; return the resolved path."""
    from pathlib import Path

    base = Path(base_dir).resolve()
    target = (base / candidate).resolve() if not Path(candidate).is_absolute() else Path(candidate).resolve()
    if base != target and base not in target.parents:
        raise SecurityError(f"path traversal detected: {candidate!r} escapes {base_dir!r}")
    return str(target)


def _host_ip_allowed(host: str) -> bool:
    """True if host is a public internet host (not private/loopback/link-local)."""
    try:
        addr = ipaddress.ip_address(host)
        return addr.is_global
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise SecurityError(f"cannot resolve host {host!r}: {exc}") from exc
    for info in infos:
        try:
            addr = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if not addr.is_global:
            return False
    return True


def _domain_matches(host: str, allowed: str) -> bool:
    host = host.lower().rstrip(".")
    allowed = allowed.lower().rstrip(".")
    if allowed.startswith("*."):
        suffix = allowed[1:]  # ".example.com"
        return host.endswith(suffix) or host == allowed[2:]
    return host == allowed


@dataclass
class UrlCheck:
    url: str
    host: str


def validate_download_url(
    url: str,
    *,
    allowed_hosts: list[str] | set[str],
    allow_local_hosts: bool = False,
) -> UrlCheck:
    """Validate a download URL against the allowlist + SSRF rules."""
    if not url or not isinstance(url, str):
        raise SecurityError("empty URL")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SecurityError(f"scheme {parsed.scheme!r} not allowed (http/https only)")
    if parsed.username or parsed.password:
        raise SecurityError("URLs with embedded credentials are not allowed")
    host = (parsed.hostname or "").lower()
    if not host:
        raise SecurityError("URL has no host")

    host_ip = host
    try:  # avoid a DNS lookup when it's already an IP literal
        ipaddress.ip_address(host)
    except ValueError:
        host_ip = host

    if not any(_domain_matches(host_ip, a) for a in allowed_hosts):
        raise SecurityError(
            f"host {host!r} is not in the download allowlist. "
            f"Allowed: {', '.join(sorted(allowed_hosts))}"
        )

    if not allow_local_hosts and not _host_ip_allowed(host):
        raise SecurityError(
            f"host {host!r} resolves to a private/local address — blocked (SSRF protection). "
            "Enable 'allow local hosts' in Settings if this is an internal source."
        )
    return UrlCheck(url=url, host=host)


def validate_redirect_url(url: str, *, allowed_hosts: list[str] | set[str]) -> bool:
    """Check that a redirect target stays inside the allowlist (scheme+host only)."""
    try:
        parsed = httpx.URL(url)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    return any(_domain_matches(parsed.host, a) for a in allowed_hosts)
