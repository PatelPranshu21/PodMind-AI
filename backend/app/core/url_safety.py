import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import status

from app.core.exceptions import AppException

ALLOWED_SCHEMES = {"http", "https"}
MAX_FEED_BYTES = 5 * 1024 * 1024  # 5 MB
DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_REDIRECTS = 5


def _is_ip_allowed(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False
    return ip.is_global


def validate_external_url(url: str) -> str:
    """Validate URL scheme and ensure DNS resolves only to public global IPs (SSRF protection)."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise AppException(
            message="Only HTTP and HTTPS URLs are allowed.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_URL_SCHEME",
        )

    hostname = parsed.hostname
    if not hostname:
        raise AppException(
            message="URL must include a valid hostname.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_URL_HOST",
        )

    lower_host = hostname.lower()
    if lower_host in {"localhost", "localhost.localdomain"} or lower_host.endswith(".local"):
        raise AppException(
            message="Localhost and local network addresses are not permitted.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="SSRF_BLOCKED",
        )

    try:
        addr_infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise AppException(
            message="Unable to resolve feed hostname.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="DNS_RESOLUTION_FAILED",
        )

    resolved_ips = {info[4][0] for info in addr_infos if info[4]}
    if not resolved_ips:
        raise AppException(
            message="Hostname did not resolve to any IP address.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="DNS_RESOLUTION_FAILED",
        )

    for ip_str in resolved_ips:
        if not _is_ip_allowed(ip_str):
            raise AppException(
                message="Destination IP address is restricted for security reasons.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="SSRF_BLOCKED",
            )

    return cleaned


def fetch_url_safely(
    url: str,
    max_bytes: int = MAX_FEED_BYTES,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_redirects: int = MAX_REDIRECTS,
) -> tuple[str, bytes]:
    """Fetch an external URL with SSRF revalidation on every redirect and response size cap."""
    current_url = validate_external_url(url)

    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": "PodMindAI-FeedFetcher/0.3 (+https://podmind.local)"},
        ) as client:
            for _ in range(max_redirects + 1):
                with client.stream("GET", current_url) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise AppException(
                                message="Feed server returned a redirect without a Location header.",
                                status_code=status.HTTP_502_BAD_GATEWAY,
                                code="FEED_FETCH_ERROR",
                            )
                        next_url = urljoin(current_url, location)
                        current_url = validate_external_url(next_url)
                        continue

                    if response.status_code != 200:
                        raise AppException(
                            message=f"Feed server returned HTTP {response.status_code}.",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            code="FEED_FETCH_ERROR",
                        )

                    chunks: list[bytes] = []
                    total = 0
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > max_bytes:
                            raise AppException(
                                message="RSS feed exceeds the maximum allowed size (5 MB).",
                                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                code="FEED_TOO_LARGE",
                            )
                        chunks.append(chunk)
                    return current_url, b"".join(chunks)

            raise AppException(
                message="Too many redirects while fetching RSS feed.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="TOO_MANY_REDIRECTS",
            )
    except AppException:
        raise
    except httpx.TimeoutException:
        raise AppException(
            message="Timed out while fetching the RSS feed.",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            code="FEED_TIMEOUT",
        )
    except httpx.HTTPError:
        raise AppException(
            message="Network error while fetching the RSS feed.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="FEED_FETCH_ERROR",
        )
