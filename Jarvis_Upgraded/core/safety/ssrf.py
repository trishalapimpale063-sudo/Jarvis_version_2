"""
core/safety/ssrf.py — web addresses an AI model must not open on its own.

Cloud metadata endpoints (they hand out machine credentials) are refused outright. Addresses on this computer or the
home network (routers, printers, NAS boxes, local dev servers) need the user's yes unless the user named that host.
file:// links are handed to the file policy instead, so a browser cannot be used to read ~/.ssh.

Adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/security/ssrf.py,
Apache License 2.0 (see THIRD_PARTY_NOTICES.md). Changes for JARVIS: no DNS lookup (a desktop browser resolves names
itself, and a lookup on every click would slow it and fail offline), so only literal and disguised IP addresses and
local host names are judged; private addresses ask instead of being refused.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import unquote, urlparse

METADATA_HOSTS = frozenset({"169.254.169.254", "metadata.google.internal", "metadata.google.com", "100.100.100.200",
                            "fd00:ec2::254", "metadata", "instance-data", "instance-data.ec2.internal"})

_PRIVATE = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16", "100.64.0.0/10",
    "192.0.0.0/24", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4", "::/128", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8")]
_LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".localhost", ".intranet", ".corp")


def _as_ip(host: str):
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        try:                                   # 2130706433, 0x7f000001, 127.1 ... reach 127.0.0.1 too
            addr = ipaddress.IPv4Address(socket.inet_aton(host))
        except OSError:
            return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return addr


def check_url(url: str) -> tuple[str, str] | None:
    """-> None when ordinary, else (verdict, reason) with verdict "refuse", "ask" or "file" (reason = the local path)."""
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    parsed = urlparse(raw if "://" in raw else "http://" + raw)
    scheme = (parsed.scheme or "").lower()
    if scheme == "file":
        return "file", unquote(parsed.path.lstrip("/") if len(parsed.path) > 2 and parsed.path[2] == ":" else parsed.path)
    if scheme not in ("http", "https", "ws", "wss", "ftp"):
        return None
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return None
    addr = _as_ip(host)
    if host in METADATA_HOSTS or (addr is not None and str(addr) in METADATA_HOSTS):
        return "refuse", f"{host} is a cloud metadata address that hands out machine credentials"
    if addr is not None and any(addr in net for net in _PRIVATE):
        return "ask", f"{host} is on this computer or your local network"
    if host == "localhost" or host.endswith(_LOCAL_SUFFIXES):
        return "ask", f"{host} is on this computer or your local network"
    return None
