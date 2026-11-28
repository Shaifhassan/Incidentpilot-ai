"""SSRF protection for outgoing webhooks.

* only http(s); no embedded credentials; no localhost/.local/.internal/metadata hostnames;
* every resolved address must be globally routable (blocks private, loopback, link-local incl.
  169.254.169.254, CGNAT, multicast, reserved, IPv4-mapped private IPv6);
* the request is sent to the *validated IP* (Host header + TLS SNI keep the original name), which
  prevents DNS-rebinding between validation and connection;
* redirects are never followed.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from app.core.errors import ValidationFailedError

Resolver = Callable[[str, int], Awaitable[list[str]]]

BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal", "metadata", "instance-data", "kubernetes.default"}
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain", ".home.arpa", ".svc", ".cluster.local")


class UnsafeDestinationError(ValidationFailedError):
    code = "unsafe_webhook_destination"


@dataclass(slots=True)
class ResolvedDestination:
    url: str  # URL with the host replaced by a validated IP
    host_header: str
    sni_hostname: str | None
    ip: str


async def default_resolver(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(info[4][0] for info in infos))


def is_public_ip(raw: str) -> bool:
    ip = ipaddress.ip_address(raw.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
        or ip.is_unspecified
    )


def check_url_shape(url: str, *, allow_http: bool) -> tuple[str, str, int]:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in ("https", "http") or (scheme == "http" and not allow_http):
        raise UnsafeDestinationError("Webhook URL must use https" + (" or http" if allow_http else ""))
    if parts.username or parts.password:
        raise UnsafeDestinationError("Webhook URL must not contain credentials")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeDestinationError("Webhook URL must include a hostname")
    if host in BLOCKED_HOSTNAMES or host.endswith(BLOCKED_SUFFIXES):
        raise UnsafeDestinationError("Webhook destination is not allowed")
    port = parts.port or (443 if scheme == "https" else 80)
    return scheme, host, port


async def resolve_destination(url: str, *, allow_http: bool, allow_private: bool,
                              resolver: Resolver = default_resolver) -> ResolvedDestination:
    scheme, host, port = check_url_shape(url, allow_http=allow_http)
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
        addresses = [str(literal)]
    except ValueError:
        try:
            addresses = await resolver(host, port)
        except OSError as exc:
            raise UnsafeDestinationError("Webhook hostname could not be resolved") from exc
    if not addresses:
        raise UnsafeDestinationError("Webhook hostname could not be resolved")
    if not allow_private:
        for addr in addresses:
            if not is_public_ip(addr):
                raise UnsafeDestinationError("Webhook destination resolves to a private or reserved address")
    ip = addresses[0]
    parts = urlsplit(url)
    ip_host = f"[{ip}]" if ":" in ip else ip
    netloc = f"{ip_host}:{parts.port}" if parts.port else ip_host
    pinned = urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))
    host_header = host if not parts.port else f"{host}:{parts.port}"
    return ResolvedDestination(url=pinned, host_header=host_header,
                               sni_hostname=host if scheme == "https" else None, ip=ip)
