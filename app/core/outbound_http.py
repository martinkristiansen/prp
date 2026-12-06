"""
Strict public-egress HTTPS client for optional outbound media search & image import.

Security guarantees (ADR-0001 / STAB-01 aligned, independent of ha_importer.py):
- Permits HTTPS URLs only (forbids http://, file://, data:, embedded credentials).
- Enforces public/global IP addresses at BOTH pre-flight validation AND socket creation time
  (DNS-rebinding TOCTOU safe), unconditionally blocking loopback, RFC 1918 private,
  link-local/cloud metadata (169.254.0.0/16), RFC 6598 CGNAT (100.64.0.0/10),
  multicast, reserved, and unspecified addresses.
- Disables ambient proxy environment variables (`trust_env = False`).
- Validates every redirect hop (max 3 redirects) and enforces streaming response byte caps.
"""

from __future__ import annotations

import ipaddress
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
import urllib3.connection
import urllib3.poolmanager
from requests.adapters import HTTPAdapter
from urllib3.util import connection as urllib3_conn

BLOCKED_METADATA_HOSTNAMES: set[str] = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.internal",
    "instance-data",
}

CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


class OutboundHttpError(RuntimeError):
    """Base error raised when an outbound remote request fails."""


class UnsafeRemoteUrlError(OutboundHttpError, ValueError):
    """Raised when a remote URL or resolved destination IP violates SSRF policy."""


class RemotePayloadTooLargeError(OutboundHttpError, ValueError):
    """Raised when a remote response exceeds the configured byte cap."""


def validate_public_ip(
    hostname: str,
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> None:
    """Strictly requires a globally routable public IP address."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if ip.is_link_local:
        raise UnsafeRemoteUrlError(f"Access to link-local address '{ip}' is forbidden.")
    if ip.is_loopback:
        raise UnsafeRemoteUrlError(f"Access to loopback address '{hostname}' ({ip}) is forbidden.")
    if ip.is_private:
        raise UnsafeRemoteUrlError(f"Access to private network address '{hostname}' ({ip}) is forbidden.")
    if ip.is_multicast:
        raise UnsafeRemoteUrlError(f"Access to multicast address '{ip}' is forbidden.")
    if ip.is_reserved:
        raise UnsafeRemoteUrlError(f"Access to reserved address '{ip}' is forbidden.")
    if ip.is_unspecified:
        raise UnsafeRemoteUrlError(f"Access to unspecified address '{ip}' is forbidden.")
    if isinstance(ip, ipaddress.IPv4Address) and ip in CGNAT_NETWORK:
        raise UnsafeRemoteUrlError(f"Access to non-global CGNAT address '{ip}' is forbidden.")
    if not ip.is_global:
        raise UnsafeRemoteUrlError(f"Access to non-global address '{hostname}' ({ip}) is forbidden.")


def validate_public_https_url(url: str) -> str:
    """Validates that a URL is HTTPS, has no embedded credentials, and resolves only to public IPs."""
    if not url or not isinstance(url, str) or not url.strip():
        raise UnsafeRemoteUrlError("Remote URL cannot be empty.")

    raw = url.strip()
    try:
        parsed = urlparse(raw)
    except Exception as exc:
        raise UnsafeRemoteUrlError(f"Invalid URL format: {exc}") from None

    scheme = (parsed.scheme or "").lower()
    if scheme != "https":
        raise UnsafeRemoteUrlError(f"Unsafe URL scheme '{parsed.scheme}'. Only 'https' is permitted.")

    if not parsed.hostname:
        raise UnsafeRemoteUrlError("Remote URL must contain a valid hostname.")

    if parsed.username or parsed.password:
        raise UnsafeRemoteUrlError("Embedded credentials in remote URL are not permitted.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeRemoteUrlError(f"Invalid port: {exc}") from None

    if port is not None and not (1 <= port <= 65535):
        raise UnsafeRemoteUrlError(f"Invalid port: {port}")

    hostname = parsed.hostname.lower().strip(".")
    if (
        hostname in BLOCKED_METADATA_HOSTNAMES
        or hostname.endswith(".internal")
        or hostname.endswith(".local")
        or hostname.endswith(".localhost")
        or "169.254." in hostname
    ):
        raise UnsafeRemoteUrlError(f"Access to restricted host '{hostname}' is forbidden.")

    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        validate_public_ip(hostname, ip_literal)
    else:
        try:
            addr_info = socket.getaddrinfo(hostname, port or 443, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise UnsafeRemoteUrlError(f"Could not resolve remote hostname '{hostname}': {exc}") from None
        if not addr_info:
            raise UnsafeRemoteUrlError(f"Hostname '{hostname}' resolved to no addresses.")
        for entry in addr_info:
            resolved_ip = ipaddress.ip_address(entry[4][0])
            validate_public_ip(hostname, resolved_ip)

    return raw


def _safe_public_create_connection(
    address: tuple[str, int],
    timeout=urllib3_conn._DEFAULT_TIMEOUT,
    source_address=None,
    socket_options=None,
) -> socket.socket:
    host, port = address
    if host.startswith("["):
        host = host.strip("[]")

    family = urllib3_conn.allowed_gai_family()
    try:
        addr_info = socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeRemoteUrlError(f"Could not resolve remote host '{host}': {exc}") from exc

    for res in addr_info:
        resolved_ip = ipaddress.ip_address(res[4][0])
        validate_public_ip(host, resolved_ip)

    err: OSError | None = None
    for res in addr_info:
        af, socktype, proto, _, sa = res
        sock = None
        try:
            sock = socket.socket(af, socktype, proto)
            urllib3_conn._set_socket_options(sock, socket_options)
            if timeout is not urllib3_conn._DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            return sock
        except OSError as exc:
            err = exc
            if sock is not None:
                sock.close()

    if err is not None:
        raise err
    raise OSError(f"Could not establish connection to {host}:{port}")


class _SafePublicHTTPSConnection(urllib3.connection.HTTPSConnection):
    def _new_conn(self) -> socket.socket:
        extra_kw: dict[str, Any] = {}
        if self.source_address:
            extra_kw["source_address"] = self.source_address
        if self.socket_options:
            extra_kw["socket_options"] = self.socket_options
        try:
            return _safe_public_create_connection(
                (self._dns_host, self.port),
                self.timeout,
                **extra_kw,
            )
        except UnsafeRemoteUrlError:
            raise
        except socket.timeout as exc:
            raise urllib3.exceptions.ConnectTimeoutError(
                self,
                f"Connection to {self.host} timed out. (connect timeout={self.timeout})",
            ) from exc
        except OSError as exc:
            raise urllib3.exceptions.NewConnectionError(
                self, f"Failed to establish a new connection: {exc}"
            ) from exc


class _SafePublicHTTPSConnectionPool(urllib3.connectionpool.HTTPSConnectionPool):
    ConnectionCls = _SafePublicHTTPSConnection


class _SafePublicPoolManager(urllib3.poolmanager.PoolManager):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pool_classes_by_scheme = {
            "https": _SafePublicHTTPSConnectionPool,
        }


class SafePublicHTTPSAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        self.poolmanager = _SafePublicPoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            **pool_kwargs,
        )


def build_safe_public_session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False
    session.mount("https://", SafePublicHTTPSAdapter())
    return session


def fetch_public_bytes(
    url: str,
    *,
    max_bytes: int,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: tuple[float, float] = (5.0, 10.0),
    max_redirects: int = 3,
    require_image_content_type: bool = False,
) -> tuple[bytes, str]:
    """
    Fetches bytes from a validated public HTTPS URL with manual redirect validation
    and streaming size limits. Returns (raw_bytes, normalized_content_type).
    """
    current_url = validate_public_https_url(url)
    session = build_safe_public_session()

    try:
        for hop in range(max_redirects + 1):
            req_params = params if hop == 0 else None
            try:
                resp = session.get(
                    current_url,
                    params=req_params,
                    headers=headers,
                    timeout=timeout,
                    allow_redirects=False,
                    stream=True,
                )
            except UnsafeRemoteUrlError:
                raise
            except requests.RequestException as exc:
                # Unwrap nested UnsafeRemoteUrlError if raised inside urllib3
                cause = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
                if isinstance(cause, UnsafeRemoteUrlError):
                    raise cause from None
                raise OutboundHttpError(f"Remote request failed: {exc}") from None

            try:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("Location")
                    if not location:
                        raise OutboundHttpError("Remote server returned redirect without Location header.")
                    if hop >= max_redirects:
                        raise OutboundHttpError("Too many redirects while fetching remote resource.")
                    next_url = urljoin(current_url, location.strip())
                    current_url = validate_public_https_url(next_url)
                    continue

                if resp.status_code < 200 or resp.status_code >= 300:
                    raise OutboundHttpError(f"Remote server returned HTTP {resp.status_code}.")

                content_type = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                if require_image_content_type:
                    if not content_type.startswith("image/") or "svg" in content_type:
                        raise UnsafeRemoteUrlError(
                            f"Remote resource returned unsupported Content-Type '{content_type or 'unknown'}'."
                        )

                content_length = resp.headers.get("Content-Length")
                if content_length:
                    try:
                        if int(content_length) > max_bytes:
                            raise RemotePayloadTooLargeError(
                                f"Remote resource exceeds maximum allowed size ({max_bytes} bytes)."
                            )
                    except ValueError:
                        pass

                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        raise RemotePayloadTooLargeError(
                            f"Remote resource exceeds maximum allowed size ({max_bytes} bytes)."
                        )
                    chunks.append(chunk)

                return b"".join(chunks), content_type
            finally:
                resp.close()
    finally:
        session.close()

    raise OutboundHttpError("Failed to fetch remote resource.")


def fetch_public_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_bytes: int = 2 * 1024 * 1024,
    timeout: tuple[float, float] = (5.0, 10.0),
) -> Any:
    import json

    raw_bytes, _ = fetch_public_bytes(
        url,
        max_bytes=max_bytes,
        params=params,
        headers=headers,
        timeout=timeout,
        max_redirects=2,
        require_image_content_type=False,
    )
    try:
        return json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OutboundHttpError(f"Remote provider returned invalid JSON: {exc}") from None
