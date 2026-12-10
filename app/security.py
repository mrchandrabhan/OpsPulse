"""Write-access control and SSRF protection for user-supplied monitoring URLs."""

import ipaddress
import secrets
import socket
from urllib.parse import urlsplit

from fastapi import Header, HTTPException, status

from app.config import settings


def require_write(x_api_key: str = Header(default="")) -> None:
    """Writes need the API key, except in public demo mode."""
    if settings.demo_mode:
        return
    if not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing X-API-Key")


def is_public_address(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return addr.is_global and not addr.is_multicast


def assert_public_url(url: str) -> None:
    """Reject URLs that resolve to private, loopback, link-local (cloud metadata) or reserved addresses.

    Without this, anyone using the public demo could make the server probe its own internal network (SSRF).
    """
    host = urlsplit(url).hostname
    if not host:
        raise HTTPException(422, "URL has no host")
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise HTTPException(422, f"cannot resolve host '{host}'") from exc
    for *_, sockaddr in infos:
        if not is_public_address(sockaddr[0]):
            raise HTTPException(422, f"'{host}' resolves to a non-public address; blocked in demo mode")
