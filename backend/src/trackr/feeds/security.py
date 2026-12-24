from __future__ import annotations

import ipaddress
import socket
from collections.abc import Sequence
from ipaddress import IPv4Address, IPv6Address
from urllib.parse import urlsplit

IPAddress = IPv4Address | IPv6Address
BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "metadata.google"}


class UnsafeUrlError(ValueError):
    pass


def validate_public_url(url: str) -> str:
    parts = urlsplit(url)
    scheme = parts.scheme.casefold()
    hostname = (parts.hostname or "").rstrip(".").casefold()
    if scheme not in {"http", "https"} or not hostname:
        raise UnsafeUrlError("only absolute http and https URLs are allowed")
    if parts.username is not None or parts.password is not None:
        raise UnsafeUrlError("URLs cannot contain credentials")
    if hostname in BLOCKED_HOSTS or hostname.endswith((".localhost", ".local", ".internal")):
        raise UnsafeUrlError("local and metadata hosts are not allowed")
    try:
        direct_address = ipaddress.ip_address(hostname)
    except ValueError:
        direct_address = None
    if direct_address is not None:
        if not direct_address.is_global:
            raise UnsafeUrlError("private and reserved IP addresses are not allowed")
        return url
    port = parts.port or (443 if scheme == "https" else 80)
    try:
        resolved = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise UnsafeUrlError("host could not be resolved") from error
    addresses: Sequence[IPAddress] = tuple(
        ipaddress.ip_address(record[4][0]) for record in resolved
    )
    if not addresses or any(not address.is_global for address in addresses):
        raise UnsafeUrlError("host resolves to a private or reserved IP address")
    return url
