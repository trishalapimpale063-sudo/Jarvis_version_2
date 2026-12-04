"""Small read-only HTTP client with DNS pinning, redirect checks and bounded bodies."""

import asyncio
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, quote, parse_qsl
from urllib.robotparser import RobotFileParser

from .records import canonical

AGENT = "OracleResearch/1.0"
LIMIT = 3_000_000
TYPES = {
    "text/html": ".html",
    "application/xhtml+xml": ".html",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "application/pdf": ".pdf",
    "application/json": ".json",
    "text/csv": ".csv",
    "application/csv": ".csv",
}


class NetworkError(ValueError):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


def public_ip(value):
    ip = ipaddress.ip_address(value)
    if not ip.is_global or ip.is_multicast or ip.is_reserved or "%" in value:
        return False
    if ip.version == 6 and (
        ip.ipv4_mapped
        or ip.sixtofour
        or ip.teredo
        or ip in ipaddress.ip_network("64:ff9b::/96")
    ):
        return False
    return True


def destination(url, domains=()):
    url = canonical(url)
    p = urlsplit(url)
    if p.scheme not in {"http", "https"} or p.port not in (None, 80, 443):
        raise NetworkError("Research URL scheme or port is disallowed.")
    secret_fields = {
        "token",
        "access_token",
        "api_key",
        "key",
        "password",
        "signature",
        "x-amz-credential",
        "x-amz-signature",
    }
    if any(k.casefold() in secret_fields for k, v in parse_qsl(p.query)):
        raise NetworkError("Credential-bearing research URLs are disallowed.")
    host = p.hostname
    if (
        "%" in host
        or host == "localhost"
        or host.endswith((".localhost", ".local", ".internal", ".onion"))
    ):
        raise NetworkError("Local or restricted destination.")
    if domains and not any(host == d or host.endswith("." + d) for d in domains):
        raise NetworkError("Destination falls outside the domain filter.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if "." not in host or not re.fullmatch(r"[a-z0-9.-]+", host):
            raise NetworkError("Invalid public hostname.")
    else:
        if not public_ip(host):
            raise NetworkError("Nonpublic network address.")
    return url


@dataclass
class Response:
    url: str
    status: int
    headers: dict
    body: bytes


async def read_body(reader, headers, cap):
    coding = headers.get("content-encoding", "identity").lower()
    if coding != "identity":
        raise NetworkError("Compressed responses are disabled.")
    body = bytearray()
    transfer = headers.get("transfer-encoding", "").lower()
    if transfer:
        if transfer != "chunked" or "content-length" in headers:
            raise NetworkError("Ambiguous HTTP framing.")
        for _ in range(16384):
            line = await reader.readline()
            if len(line) > 256 or not re.fullmatch(
                rb"[0-9a-fA-F]+(?:;[^\r\n]*)?\r\n", line
            ):
                raise NetworkError("Invalid chunk header.")
            size = int(line.split(b";")[0].strip(), 16)
            if size == 0:
                return bytes(body)
            if size + len(body) > cap:
                raise NetworkError("Download byte limit exceeded.")
            body += await reader.readexactly(size)
            if await reader.readexactly(2) != b"\r\n":
                raise NetworkError("Invalid chunk terminator.")
        raise NetworkError("Chunk count limit exceeded.")
    if "content-length" in headers:
        size = int(headers["content-length"])
        if not 0 <= size <= cap:
            raise NetworkError("Download byte limit exceeded.")
        return await reader.readexactly(size)
    while len(body) <= cap:
        block = await reader.read(min(65536, cap + 1 - len(body)))
        if not block:
            return bytes(body)
        body.extend(block)
    raise NetworkError("Download byte limit exceeded.")


async def get_once(url, *, domains=(), cap=LIMIT, agent=AGENT):
    if not re.fullmatch(r"[ -~]{1,200}", agent):
        raise NetworkError("Invalid client identification.")
    p = urlsplit(destination(url, domains))
    tls = p.scheme == "https"
    port = p.port or (443 if tls else 80)
    loop = asyncio.get_running_loop()
    addresses = await loop.getaddrinfo(p.hostname, port, type=socket.SOCK_STREAM)
    if not addresses or any(not public_ip(a[4][0]) for a in addresses):
        raise NetworkError("DNS resolved to a nonpublic destination.")
    # Numeric address only at connect time. TLS still verifies the original hostname.
    family, _, _, _, endpoint = addresses[0]
    reader, writer = await asyncio.open_connection(
        endpoint[0],
        port,
        family=family,
        ssl=ssl.create_default_context() if tls else None,
        server_hostname=p.hostname if tls else None,
        limit=32768,
    )
    try:
        path = quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if p.query:
            path += "?" + quote(p.query, safe="=&%/:?@!$'()*+,;~-._")
        writer.write(
            (
                f"GET {path} HTTP/1.1\r\nHost: {p.netloc}\r\nUser-Agent: {agent}\r\n"
                "Accept: */*\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n"
            ).encode("ascii")
        )
        await writer.drain()
        raw = await reader.readuntil(b"\r\n\r\n")
        lines = raw.decode("latin-1").split("\r\n")
        m = re.fullmatch(r"HTTP/1\.[01] (\d{3})(?: .*)?", lines[0])
        if not m:
            raise NetworkError("Malformed HTTP response.")
        status, headers = int(m.group(1)), {}
        for line in filter(None, lines[1:]):
            key, sep, value = line.partition(":")
            if not sep or (
                key.lower() in headers
                and key.lower() in {"content-length", "transfer-encoding", "location"}
            ):
                raise NetworkError("Malformed or ambiguous HTTP headers.")
            headers[key.lower()] = value.strip()
        body = await read_body(reader, headers, cap) if status == 200 else b""
        return Response(url, status, headers, body)
    finally:
        writer.close()


async def robots_allowed(url, domains):
    p = urlsplit(url)
    robots = await get_once(
        f"{p.scheme}://{p.netloc}/robots.txt", domains=domains, cap=256000
    )
    if robots.status in (404, 410):
        return
    if robots.status != 200:
        raise NetworkError("Robots policy unavailable or restricted.", robots.status)
    policy = RobotFileParser()
    policy.parse(robots.body.decode("utf-8-sig", "replace").splitlines())
    if (
        not policy.can_fetch(AGENT, url)
        or policy.crawl_delay(AGENT)
        or policy.request_rate(AGENT)
    ):
        raise NetworkError("Publisher crawl policy restricts automated retrieval.")


async def fetch(url, *, domains=(), timeout=8, public_api=False, agent=AGENT):
    async with asyncio.timeout(timeout):
        visited = set()
        for _ in range(4):
            url = destination(url, domains)
            if url in visited:
                raise NetworkError("Redirect cycle.")
            visited.add(url)
            if not public_api:
                await robots_allowed(url, domains)
            resp = await get_once(url, domains=domains, agent=agent)
            if resp.status in {301, 302, 303, 307, 308} and "location" in resp.headers:
                target = urljoin(url, resp.headers["location"])
                if url.startswith("https:") and not target.startswith("https:"):
                    raise NetworkError("Insecure redirect.")
                url = target
                continue
            if resp.status != 200:
                raise NetworkError(
                    f"Publisher returned HTTP {resp.status}.", resp.status
                )
            mime = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if mime not in TYPES:
                raise NetworkError("Unsupported content type.")
            return resp, TYPES[mime]
        raise NetworkError("Redirect limit exceeded.")
