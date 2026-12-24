from __future__ import annotations

import ipaddress
import socket
from ipaddress import IPv4Address, IPv6Address
from urllib.parse import urlsplit

IPAddress = IPv4Address | IPv6Address
BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "metadata.google"}
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal")


class UnsafeUrlError(ValueError):
    pass


def resolve_public_address(url: str) -> str:
    hostname, port = parse_public_target(url)
    try:
        addresses: tuple[IPAddress, ...] = (ipaddress.ip_address(hostname),)
    except ValueError:
        addresses = lookup_addresses(hostname, port)
    if not addresses or not all(is_public(address) for address in addresses):
        raise UnsafeUrlError("private and reserved IP addresses are not allowed")
    return str(min(addresses, key=lambda address: address.version))


def parse_public_target(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    scheme = parts.scheme.casefold()
    hostname = (parts.hostname or "").rstrip(".").casefold()
    if scheme not in {"http", "https"} or not hostname:
        raise UnsafeUrlError("only absolute http and https URLs are allowed")
    if parts.username is not None or parts.password is not None:
        raise UnsafeUrlError("URLs cannot contain credentials")
    if hostname in BLOCKED_HOSTS or hostname.endswith(BLOCKED_SUFFIXES):
        raise UnsafeUrlError("local and metadata hosts are not allowed")
    return hostname, parts.port or (443 if scheme == "https" else 80)


def lookup_addresses(hostname: str, port: int) -> tuple[IPAddress, ...]:
    try:
        resolved = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise UnsafeUrlError("host could not be resolved") from error
    return tuple(ipaddress.ip_address(record[4][0]) for record in resolved)


def is_public(address: IPAddress) -> bool:
    return address.is_global and not address.is_multicast
