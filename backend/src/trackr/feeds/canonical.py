from hashlib import sha256
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMETERS = {"fbclid", "gclid", "mc_cid", "mc_eid"}


def canonicalize_url(value: str) -> str:
    parts = urlsplit(value.strip())
    scheme = parts.scheme.casefold()
    hostname = (parts.hostname or "").casefold()
    if scheme not in {"http", "https"} or not hostname:
        raise ValueError("article URL must use http or https and include a host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("article URL cannot contain credentials")
    port = parts.port
    authority = hostname
    if port is not None and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        authority = f"{hostname}:{port}"
    query = [
        (key, item)
        for key, item in parse_qsl(parts.query, keep_blank_values=True)
        if not key.casefold().startswith("utm_") and key.casefold() not in TRACKING_PARAMETERS
    ]
    query.sort()
    path = parts.path or "/"
    return urlunsplit((scheme, authority, path, urlencode(query, doseq=True), ""))


def url_hash(canonical_url: str) -> str:
    return sha256(canonical_url.encode("utf-8")).hexdigest()
