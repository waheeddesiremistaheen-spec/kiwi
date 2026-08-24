"""Security unit tests: allowlist, SSRF, traversal, sanitization."""
from __future__ import annotations

import pytest

from app.services.security import (
    SecurityError,
    check_no_traversal,
    sanitize_filename,
    validate_download_url,
)


# ------------------------------------------------------------ sanitize names
@pytest.mark.parametrize("raw,expected", [
    ("game.zip", "game.zip"),
    ("..\\..\\windows\\system32\\evil.dll", "evil.dll"),
    ("../../etc/passwd", "passwd"),
    ("con", "_con"),
    ("a<b>:c|d?e*.zip", "a_b__c_d_e_.zip"),
    ("   ", "download.bin"),
    ("..", "download.bin"),
    ("normal-game_1.0.2.zip", "normal-game_1.0.2.zip"),
])
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


def test_path_traversal_detected(tmp_path):
    base = str(tmp_path)
    with pytest.raises(SecurityError):
        check_no_traversal(base, "../../etc/passwd")
    ok = check_no_traversal(base, "sub/file.zip")
    assert ok.startswith(base)


# ------------------------------------------------------------------ allowlist
def test_scheme_rejected():
    with pytest.raises(SecurityError, match="scheme"):
        validate_download_url("ftp://example.com/x.zip", allowed_hosts={"example.com"})


def test_credentials_rejected():
    with pytest.raises(SecurityError, match="credentials"):
        validate_download_url("http://user:pass@example.com/x.zip", allowed_hosts={"example.com"})


def test_host_outside_allowlist_rejected():
    with pytest.raises(SecurityError, match="allowlist"):
        validate_download_url("http://evil.example/x.zip", allowed_hosts={"good.example"})


def test_wildcard_subdomains_allowed(monkeypatch):
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
    ])
    check = validate_download_url(
        "http://cdn.files.example.com/x.zip", allowed_hosts={"*.example.com"}
    )
    assert check.host == "cdn.files.example.com"


def test_valid_url_passes():
    check = validate_download_url(
        "https://example.com/file.zip", allowed_hosts={"example.com"}
    )
    assert check.host == "example.com"


def test_private_ip_blocked_without_flag():
    with pytest.raises(SecurityError, match="private"):
        validate_download_url(
            "http://10.0.0.5/file.zip",
            allowed_hosts={"10.0.0.5"},
            allow_local_hosts=False,
        )


def test_localhost_allowed_with_flag():
    validate_download_url(
        "http://127.0.0.1:8000/demo-files/a.zip",
        allowed_hosts={"127.0.0.1"},
        allow_local_hosts=True,
    )
