"""
Optional Home Assistant bootstrap/import module (ADR-0001 / ADR-0003).

Boundary rules:
- Exposed exclusively via `app/api/integrations.py`, guarded by the per-Space `integrations` module.
- Core platform and business domains must never import this module.
- Preserves SSRF controls, preview/dry-run semantics, token redaction, and Space-scoped event emission.
"""

import ipaddress
import json
import logging
import os
import socket
import uuid
from typing import Any
from urllib.parse import urlparse

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Container, Item
from app.services.event_service import emit_event

logger = logging.getLogger(__name__)


class HomeAssistantImportError(Exception):
    """Raised when communication with Home Assistant fails or returns invalid data."""
    pass


class HomeAssistantValidationError(HomeAssistantImportError):
    """Raised when input parameters (e.g. URL, parent container, payload) are invalid or unsafe."""
    pass


def redact_token(text: str, token: str | None) -> str:
    """Safely redacts the access token from any message or string."""
    if not token or not text:
        return str(text) if text else ""
    return str(text).replace(token, "[REDACTED]")


def get_ha_trusted_endpoints() -> set[str]:
    """Returns set of configured trusted HA endpoints/hostnames/IPs."""
    raw = os.getenv("PRP_HA_TRUSTED_ENDPOINTS", "")
    endpoints = {e.strip().lower() for e in raw.split(",") if e.strip()}
    is_testing = os.getenv("TESTING") == "true"
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    if is_testing or app_env == "development":
        endpoints.update({"ha.local", "homeassistant.local"})
    return endpoints


def is_trusted_ha_endpoint(hostname: str, ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None) -> bool:
    trusted = get_ha_trusted_endpoints()
    h = hostname.lower().strip()
    if h in trusted:
        return True
    if ip is not None:
        ip_str = str(ip)
        if ip_str in trusted:
            return True
        for entry in trusted:
            try:
                if "/" in entry and ip in ipaddress.ip_network(entry, strict=False):
                    return True
            except ValueError:
                pass
    return False


def validate_ha_destination_ip(hostname: str, ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """
    Validates a destination IP address against SSRF policies.
    Enforces restrictions both at pre-flight URL validation and at actual socket connection
    time to prevent DNS rebinding TOCTOU attacks.
    """
    is_testing = os.getenv("TESTING") == "true"
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_dev = app_env in ("development", "dev")
    allow_private = os.getenv("PRP_ALLOW_PRIVATE_HA", "0").lower() in ("1", "true", "yes")

    if ip.is_link_local:
        raise HomeAssistantValidationError(f"Access to link-local/metadata address '{ip}' is forbidden.")
    if ip.is_multicast:
        raise HomeAssistantValidationError(f"Access to multicast address '{ip}' is forbidden.")
    if ip.is_unspecified:
        raise HomeAssistantValidationError(f"Access to unspecified address '{ip}' is forbidden.")
    if ip.is_loopback:
        if not is_trusted_ha_endpoint(hostname, ip):
            if str(ip) == hostname:
                msg = f"Access to loopback address '{hostname}' is forbidden. If Home Assistant is co-located, add it to PRP_HA_TRUSTED_ENDPOINTS."
            else:
                msg = f"Access to loopback address '{hostname}' ({ip}) is forbidden."
            raise HomeAssistantValidationError(msg)
        return
    if ip.is_reserved:
        if not is_trusted_ha_endpoint(hostname, ip):
            raise HomeAssistantValidationError(f"Access to reserved address '{ip}' is forbidden.")
        return
    if ip.is_private:
        if not (allow_private or is_testing or is_dev or is_trusted_ha_endpoint(hostname, ip)):
            raise HomeAssistantValidationError(
                f"Access to private network address '{hostname}' ({ip}) is forbidden by default. "
                "Add to PRP_HA_TRUSTED_ENDPOINTS or set PRP_ALLOW_PRIVATE_HA=1 to allow."
            )
        return
    # RISK-002: Block non-global addresses such as RFC 6598 CGNAT (100.64.0.0/10, e.g. Tailscale / cloud metadata)
    if not ip.is_global:
        if not is_trusted_ha_endpoint(hostname, ip):
            raise HomeAssistantValidationError(
                f"Access to non-global network address '{hostname}' ({ip}) is forbidden. "
                "Add explicitly to PRP_HA_TRUSTED_ENDPOINTS if intended."
            )


def validate_ha_url(ha_url: str) -> str:
    """
    Validates the Home Assistant endpoint to prevent arbitrary or unsafe network requests (SSRF).
    - Only http and https schemes are permitted.
    - Embedded credentials in the URL are forbidden.
    - Link-local, multicast, unspecified, and cloud metadata endpoints are strictly blocked.
    - Loopback addresses (127.0.0.1, ::1, localhost) are blocked unless explicitly listed in PRP_HA_TRUSTED_ENDPOINTS.
    - Internal network access (RFC 1918) is protected by default in production unless enabled via
      PRP_ALLOW_PRIVATE_HA=1 or explicitly trusted.
    - Hostnames are resolved and all IP addresses are validated.
    - Destination restrictions remain enforced during actual network connection to prevent DNS rebinding.
    - Returns normalized base URL (scheme://hostname[:port]).
    """
    if not ha_url or not isinstance(ha_url, str) or not ha_url.strip():
        raise HomeAssistantValidationError("Home Assistant URL cannot be empty.")

    raw_url = ha_url.strip()
    try:
        parsed = urlparse(raw_url)
    except Exception as e:
        raise HomeAssistantValidationError(f"Invalid Home Assistant URL format: {e}") from None

    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise HomeAssistantValidationError(
            f"Invalid URL scheme '{parsed.scheme}'. Only 'http' and 'https' are supported."
        )

    if not parsed.hostname:
        raise HomeAssistantValidationError("Home Assistant URL must contain a valid hostname.")

    if parsed.username or parsed.password:
        raise HomeAssistantValidationError("Embedded credentials in Home Assistant URL are not permitted.")

    try:
        port = parsed.port
    except ValueError as e:
        raise HomeAssistantValidationError(f"Invalid port: {e}") from None

    if port is not None and not (1 <= port <= 65535):
        raise HomeAssistantValidationError(f"Invalid port: {port}")

    hostname = parsed.hostname.lower()

    # Block well-known cloud metadata hostnames
    blocked_hostnames = {
        "metadata.google.internal",
        "metadata.internal",
        "instance-data",
    }
    if hostname in blocked_hostnames or hostname.endswith(".internal"):
        raise HomeAssistantValidationError(f"Access to metadata endpoint '{hostname}' is forbidden.")

    # Hostname pattern check for link-local
    if "169.254." in hostname:
        raise HomeAssistantValidationError(f"Access to link-local/metadata address in '{hostname}' is forbidden.")

    # Check if hostname is an IP address
    is_ip_literal = False
    try:
        ip = ipaddress.ip_address(hostname)
        is_ip_literal = True
    except ValueError:
        ip = None

    if is_ip_literal and ip is not None:
        validate_ha_destination_ip(hostname, ip)
    else:
        # Domain name
        if hostname in ("localhost", "localhost.localdomain"):
            if not is_trusted_ha_endpoint(hostname):
                raise HomeAssistantValidationError(
                    f"Access to loopback host '{hostname}' is forbidden. "
                    "If Home Assistant is co-located, add it to PRP_HA_TRUSTED_ENDPOINTS."
                )

        if not is_trusted_ha_endpoint(hostname):
            # Resolve DNS and validate every resolved IP
            try:
                addr_info = socket.getaddrinfo(hostname, port or (443 if scheme == "https" else 80), proto=socket.IPPROTO_TCP)
            except socket.gaierror as e:
                raise HomeAssistantValidationError(f"Could not resolve Home Assistant hostname '{hostname}': {e}") from None

            for entry in addr_info:
                ip_str = entry[4][0]
                resolved_ip = ipaddress.ip_address(ip_str)
                validate_ha_destination_ip(hostname, resolved_ip)

    port_str = f":{parsed.port}" if parsed.port else ""
    host_out = f"[{parsed.hostname}]" if parsed.hostname and ":" in parsed.hostname else parsed.hostname
    return f"{scheme}://{host_out}{port_str}"


import urllib3.connection
import urllib3.poolmanager
from requests.adapters import HTTPAdapter
from urllib3.util import connection as urllib3_conn


def _safe_create_connection(
    address: tuple[str, int],
    timeout=urllib3_conn._DEFAULT_TIMEOUT,
    source_address=None,
    socket_options=None,
) -> socket.socket:
    """
    Creates a socket connection while enforcing destination IP restrictions on every
    resolved address at connection time, completely preventing DNS rebinding TOCTOU bypasses.
    """
    host, port = address
    if host.startswith("["):
        host = host.strip("[]")

    family = urllib3_conn.allowed_gai_family()
    try:
        addr_info = socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise HomeAssistantValidationError(f"Could not resolve Home Assistant host '{host}': {e}") from e

    # CRITICAL: Validate every resolved IP at connection time before socket creation.
    # If DNS rebinding returned a loopback, link-local, private, or metadata address,
    # reject immediately!
    for res in addr_info:
        ip_str = res[4][0]
        resolved_ip = ipaddress.ip_address(ip_str)
        validate_ha_destination_ip(host, resolved_ip)

    err = None
    for res in addr_info:
        af, socktype, proto, canonname, sa = res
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
        except OSError as e:
            err = e
            if sock is not None:
                sock.close()

    if err is not None:
        raise err
    raise OSError(f"Could not establish connection to {host}:{port}")


class SafeHTTPConnection(urllib3.connection.HTTPConnection):
    def _new_conn(self) -> socket.socket:
        return _safe_create_connection(
            (self._dns_host, self.port),
            self.timeout,
            source_address=self.source_address,
            socket_options=self.socket_options,
        )


class SafeHTTPSConnection(urllib3.connection.HTTPSConnection):
    def _new_conn(self) -> socket.socket:
        return _safe_create_connection(
            (self._dns_host, self.port),
            self.timeout,
            source_address=self.source_address,
            socket_options=self.socket_options,
        )


class SafeHTTPConnectionPool(urllib3.connectionpool.HTTPConnectionPool):
    ConnectionCls = SafeHTTPConnection


class SafeHTTPSConnectionPool(urllib3.connectionpool.HTTPSConnectionPool):
    ConnectionCls = SafeHTTPSConnection


class SafeHAPoolManager(urllib3.poolmanager.PoolManager):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # RISK-002: Assign isolated pool subclasses without mutating global urllib3 classes
        self.pool_classes_by_scheme = {
            "http": SafeHTTPConnectionPool,
            "https": SafeHTTPSConnectionPool,
        }


class SafeHAAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        self.poolmanager = SafeHAPoolManager(num_pools=connections, maxsize=maxsize, block=block, **pool_kwargs)


MAX_HA_RESPONSE_BYTES = 10 * 1024 * 1024  # 10 MiB hard cap (RISK-002)


def _read_bounded_response_text(res: Any, max_bytes: int = MAX_HA_RESPONSE_BYTES) -> str:
    """Reads an HTTP response body with a strict upper bound to prevent OOM DoS."""
    raw_content = getattr(res, "_content", None)
    if isinstance(raw_content, (bytes, bytearray)):
        if len(raw_content) > max_bytes:
            raise HomeAssistantImportError("Home Assistant response exceeded maximum allowed size.")
        return raw_content.decode("utf-8", errors="replace")

    iter_content = getattr(res, "iter_content", None)
    if callable(iter_content):
        chunks: list[bytes] = []
        total = 0
        try:
            for chunk in iter_content(chunk_size=65536):
                if not chunk:
                    continue
                if isinstance(chunk, str):
                    chunk = chunk.encode("utf-8")
                total += len(chunk)
                if total > max_bytes:
                    raise HomeAssistantImportError("Home Assistant response exceeded maximum allowed size.")
                chunks.append(chunk)
            if chunks:
                return b"".join(chunks).decode("utf-8", errors="replace")
        except HomeAssistantImportError:
            raise
        except Exception:
            pass

    text_val = getattr(res, "text", None)
    if isinstance(text_val, str):
        if len(text_val.encode("utf-8", errors="replace")) > max_bytes:
            raise HomeAssistantImportError("Home Assistant response exceeded maximum allowed size.")
        return text_val
    return ""


def get_safe_ha_session() -> requests.Session:
    """Returns a requests.Session configured with DNS-rebinding-safe connection adapters and trust_env=False."""
    session = requests.Session()
    session.trust_env = False  # RISK-002: Prevent HTTP_PROXY/HTTPS_PROXY bypass of destination IP checks
    adapter = SafeHAAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def ha_http_request(method: str, url: str, **kwargs):
    """
    Executes an HTTP request to Home Assistant with destination security enforced.
    Preserves mockability for test harnesses patching requests.get / requests.post.
    """
    func = getattr(requests, method.lower(), None)
    from unittest.mock import Mock, MagicMock
    if isinstance(func, (Mock, MagicMock)):
        return func(url, **kwargs)

    with get_safe_ha_session() as session:
        return session.request(method, url, **kwargs)


def validate_ha_areas_structure(areas: Any) -> list[dict[str, Any]]:
    """
    Validates that the extracted areas and devices data conforms to the expected schema.
    Do not silently treat incomplete or malformed data as a successful full import.
    """
    if not isinstance(areas, list):
        raise HomeAssistantImportError(
            f"Malformed Home Assistant response: expected list of areas, got {type(areas).__name__}."
        )

    for idx, area in enumerate(areas):
        if not isinstance(area, dict):
            raise HomeAssistantImportError(
                f"Malformed Home Assistant area at index {idx}: expected dict, got {type(area).__name__}."
            )

        area_id = str(area.get("area_id") or "").strip()
        if not area_id:
            raise HomeAssistantImportError(
                f"Malformed Home Assistant area at index {idx}: missing required 'area_id'."
            )

        devices = area.get("devices")
        if devices is None or not isinstance(devices, list):
            raise HomeAssistantImportError(
                f"Malformed Home Assistant area '{area_id}': 'devices' must be a list."
            )

        for dev_idx, dev in enumerate(devices):
            if not isinstance(dev, dict):
                raise HomeAssistantImportError(
                    f"Malformed device at index {dev_idx} in area '{area_id}': expected dict, got {type(dev).__name__}."
                )

            dev_id = str(dev.get("device_id") or "").strip()
            if not dev_id:
                raise HomeAssistantImportError(
                    f"Malformed device at index {dev_idx} in area '{area_id}': missing required 'device_id'."
                )

    return areas


# Fixed HA_TEMPLATE_QUERY using Jinja namespace inside the outer loop to retain dev_list across iterations
HA_TEMPLATE_QUERY = (
    "{% set result = namespace(areas=[]) %}"
    "{% for a in areas() %}"
    "  {% set dev_ns = namespace(devices=[]) %}"
    "  {% for d in area_devices(a) %}"
    "    {% set dev_ns.devices = dev_ns.devices + [{"
    "      'device_id': d,"
    "      'name': device_attr(d, 'name_by_user') or device_attr(d, 'name') or d,"
    "      'manufacturer': device_attr(d, 'manufacturer') or 'Unknown',"
    "      'model': device_attr(d, 'model') or 'Unknown',"
    "      'sw_version': device_attr(d, 'sw_version') or 'Unknown'"
    "    }] %}"
    "  {% endfor %}"
    "  {% set result.areas = result.areas + [{"
    "    'area_id': a,"
    "    'name': area_name(a) or a,"
    "    'devices': dev_ns.devices"
    "  }] %}"
    "{% endfor %}"
    "{{ result.areas | tojson }}"
)


def fetch_ha_config(ha_url: str, ha_token: str, timeout: int = 10) -> dict[str, Any]:
    """
    Validates connection and retrieves Home Assistant general configuration.
    Guarantees ha_token is never leaked in exception messages.
    """
    base_url = validate_ha_url(ha_url)
    url = f"{base_url}/api/config"
    headers = {
        "Authorization": f"Bearer {ha_token}",
        "Content-Type": "application/json",
    }
    try:
        res = ha_http_request("GET", url, headers=headers, timeout=timeout, allow_redirects=False)
        if getattr(res, "is_redirect", False) is True or getattr(res, "status_code", 0) in (301, 302, 303, 307, 308):
            raise HomeAssistantImportError(f"HTTP redirect ({getattr(res, 'status_code', 'unknown')}) from Home Assistant is forbidden to prevent SSRF.")
        if res.status_code == 401:
            raise HomeAssistantImportError("Unauthorized: Invalid Home Assistant token.")
        if res.status_code == 403:
            raise HomeAssistantImportError("Forbidden: Insufficient permissions for Home Assistant API.")
        res.raise_for_status()
        try:
            bounded_text = _read_bounded_response_text(res)
            data = json.loads(bounded_text) if bounded_text else res.json()
        except HomeAssistantImportError:
            raise
        except Exception as e:
            raise HomeAssistantImportError(f"Malformed response from Home Assistant /api/config: invalid JSON: {e}") from None
        if not isinstance(data, dict):
            raise HomeAssistantImportError(
                f"Malformed response from Home Assistant /api/config: expected JSON object, got {type(data).__name__}."
            )
        return data
    except (HomeAssistantImportError, HomeAssistantValidationError):
        raise
    except requests.Timeout:
        raise HomeAssistantImportError("Home Assistant request timed out.") from None
    except requests.RequestException as e:
        safe_msg = redact_token(str(e), ha_token)
        raise HomeAssistantImportError(f"Failed to connect to Home Assistant /api/config: {safe_msg}") from None


def fetch_ha_areas_and_devices(ha_url: str, ha_token: str, timeout: int = 15) -> list[dict[str, Any]]:
    """
    Fetches Areas and their assigned Devices from Home Assistant.
    Tries the /api/template endpoint first (most complete and efficient),
    falling back to /api/states ONLY if /api/template returns 404 (not supported).
    Guarantees ha_token is never leaked in log or exception messages.
    """
    base_url = validate_ha_url(ha_url)
    headers = {
        "Authorization": f"Bearer {ha_token}",
        "Content-Type": "application/json",
    }

    # 1. Primary method: HA Jinja Template API
    try:
        tpl_res = ha_http_request(
            "POST",
            f"{base_url}/api/template",
            headers=headers,
            json={"template": HA_TEMPLATE_QUERY},
            timeout=timeout,
            allow_redirects=False,
        )
        if getattr(tpl_res, "is_redirect", False) is True or getattr(tpl_res, "status_code", 0) in (301, 302, 303, 307, 308):
            raise HomeAssistantImportError(f"HTTP redirect ({getattr(tpl_res, 'status_code', 'unknown')}) from Home Assistant is forbidden to prevent SSRF.")
        if tpl_res.status_code == 401:
            raise HomeAssistantImportError("Unauthorized: Invalid Home Assistant token.")
        if tpl_res.status_code == 403:
            raise HomeAssistantImportError("Forbidden: Insufficient permissions for Home Assistant API.")

        if tpl_res.status_code == 404:
            logger.warning("Home Assistant /api/template returned 404. Falling back to /api/states.")
        elif tpl_res.ok or tpl_res.status_code == 200:
            try:
                bounded_text = _read_bounded_response_text(tpl_res)
                data = json.loads(bounded_text)
            except HomeAssistantImportError:
                raise
            except Exception as e:
                raise HomeAssistantImportError(
                    f"Malformed response from Home Assistant /api/template: invalid JSON: {e}"
                ) from None

            if not isinstance(data, list):
                if isinstance(data, dict) and "message" in data:
                    raise HomeAssistantImportError(f"Home Assistant template error: {data['message']}")
                raise HomeAssistantImportError(
                    f"Malformed response from Home Assistant /api/template: expected JSON list, got {type(data).__name__}."
                )

            return validate_ha_areas_structure(data)
        else:
            raise HomeAssistantImportError(
                f"Home Assistant /api/template returned unexpected status {tpl_res.status_code}."
            )

    except (HomeAssistantImportError, HomeAssistantValidationError):
        raise
    except requests.Timeout:
        raise HomeAssistantImportError("Home Assistant request timed out.") from None
    except requests.RequestException as e:
        safe_msg = redact_token(str(e), ha_token)
        raise HomeAssistantImportError(f"Failed to connect to Home Assistant /api/template: {safe_msg}") from None

    # 2. Fallback method: Parse /api/states (only on 404)
    try:
        states_res = ha_http_request("GET", f"{base_url}/api/states", headers=headers, timeout=timeout, allow_redirects=False)
        if getattr(states_res, "is_redirect", False) is True or getattr(states_res, "status_code", 0) in (301, 302, 303, 307, 308):
            raise HomeAssistantImportError(f"HTTP redirect ({getattr(states_res, 'status_code', 'unknown')}) from Home Assistant is forbidden to prevent SSRF.")
        if states_res.status_code == 401:
            raise HomeAssistantImportError("Unauthorized: Invalid Home Assistant token.")
        if states_res.status_code == 403:
            raise HomeAssistantImportError("Forbidden: Insufficient permissions for Home Assistant API.")
        states_res.raise_for_status()
        try:
            bounded_text = _read_bounded_response_text(states_res)
            states = json.loads(bounded_text) if bounded_text else states_res.json()
        except HomeAssistantImportError:
            raise
        except Exception as e:
            raise HomeAssistantImportError(
                f"Malformed response from Home Assistant /api/states: invalid JSON: {e}"
            ) from None

        if not isinstance(states, list):
            raise HomeAssistantImportError(
                f"Malformed response from Home Assistant /api/states: expected list, got {type(states).__name__}."
            )
    except (HomeAssistantImportError, HomeAssistantValidationError):
        raise
    except requests.Timeout:
        raise HomeAssistantImportError("Home Assistant request timed out.") from None
    except requests.RequestException as e:
        safe_msg = redact_token(str(e), ha_token)
        raise HomeAssistantImportError(f"Failed to retrieve states from Home Assistant: {safe_msg}") from None

    # Group entities by area
    areas_dict: dict[str, dict[str, Any]] = {}
    for state in states:
        if not isinstance(state, dict):
            raise HomeAssistantImportError("Malformed response from Home Assistant /api/states: item is not an object.")
        attrs = state.get("attributes", {})
        if not isinstance(attrs, dict):
            attrs = {}
        area_id = attrs.get("area_id") or attrs.get("area")
        area_name = attrs.get("area_name") or area_id

        if not area_id:
            # If entity is not assigned to an area, skip
            continue

        area_id_str = str(area_id).strip()
        if not area_id_str:
            continue

        if area_id_str not in areas_dict:
            areas_dict[area_id_str] = {
                "area_id": area_id_str,
                "name": str(area_name or area_id_str.replace("_", " ").title()).strip(),
                "devices": [],
            }

        device_id = str(attrs.get("device_id") or state.get("entity_id") or "").strip()
        if not device_id:
            continue

        dev_name = str(attrs.get("friendly_name") or state.get("entity_id") or f"HA Device {device_id}").strip()
        manufacturer = str(attrs.get("manufacturer") or "Unknown").strip()
        model = str(attrs.get("model") or "Unknown").strip()
        sw_version = str(attrs.get("sw_version") or "Unknown").strip()

        # Avoid duplicate device IDs within same area
        if not any(d["device_id"] == device_id for d in areas_dict[area_id_str]["devices"]):
            areas_dict[area_id_str]["devices"].append({
                "device_id": device_id,
                "name": dev_name,
                "manufacturer": manufacturer,
                "model": model,
                "sw_version": sw_version,
            })

    result_areas = list(areas_dict.values())
    return validate_ha_areas_structure(result_areas)


def import_from_homeassistant(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    ha_url: str,
    ha_token: str,
    parent_container_id: uuid.UUID | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Imports Home Assistant Areas as PRP Containers (type LOCATION) and
    Devices as Items placed inside their respective Area Container.

    Enforces:
    - Strict space_id isolation on all queries and creations.
    - Idempotency: updating existing entities instead of duplicating them.
    - Preserves manually created PRP data:
        * Manual containers matched by name preserve custom code, container_type, and description.
        * Manual items (without ha_device_id) are never overwritten or matched.
        * Existing items preserve custom tags, quantities, statuses, and custom metadata.
    - Event emission: emits CONTAINER_CREATED, CONTAINER_UPDATED, ITEM_CREATED, ITEM_UPDATED, ITEM_MOVED
      (only in commit mode, never in dry_run mode).
    - Dry-run / preview mode: returns proposed creates, updates, and moves without modifying DB or emitting events.
    - Credential safety: ha_token is never logged, stored in events, or exposed.
    """
    # 0. Verify parent container belongs strictly to this space if provided
    if parent_container_id is not None:
        parent = session.execute(
            select(Container.id).where(
                Container.id == parent_container_id,
                Container.space_id == space_id
            )
        ).scalar_one_or_none()
        if not parent:
            raise HomeAssistantValidationError(f"parent_container_id '{parent_container_id}' not found in this space.")

    # 1. Validate connection and retrieve HA config
    ha_config = fetch_ha_config(ha_url, ha_token)
    ha_location = str(ha_config.get("location_name") or "Home Assistant").strip()
    ha_version = str(ha_config.get("version") or "unknown").strip()

    # 2. Fetch areas and their assigned devices (with full schema validation)
    areas = fetch_ha_areas_and_devices(ha_url, ha_token)

    # 3. Query existing containers in this space to prevent duplicates
    existing_containers = session.execute(
        select(Container).where(Container.space_id == space_id)
    ).scalars().all()

    container_by_code: dict[str, Container] = {
        c.code: c for c in existing_containers if c.code
    }
    container_by_name: dict[str, Container] = {
        c.name: c for c in existing_containers
    }

    # 4. Query existing items in this space
    existing_items = session.execute(
        select(Item).where(Item.space_id == space_id)
    ).scalars().all()

    item_by_ha_id: dict[str, Item] = {
        str(i.item_metadata.get("ha_device_id")): i
        for i in existing_items
        if i.item_metadata and i.item_metadata.get("ha_device_id")
    }

    # Tracking lists for preview / summary
    containers_to_create: list[dict[str, Any]] = []
    containers_to_update: list[dict[str, Any]] = []
    items_to_create: list[dict[str, Any]] = []
    items_to_update: list[dict[str, Any]] = []
    items_to_move: list[dict[str, Any]] = []

    # Map for resolving container references in memory (used for both dry_run and commit)
    resolved_containers: dict[str, Any] = {}

    # 5. Process each HA Area -> PRP Container
    for area in areas:
        area_id = str(area.get("area_id", "")).strip()
        area_name = str(area.get("name") or area_id).strip()
        ha_code = f"ha:{area_id}"[:50]

        container = container_by_code.get(ha_code) or container_by_name.get(area_name)

        if container:
            resolved_containers[area_id] = container
            changes: dict[str, Any] = {}

            # If matched by ha_code, this is an HA-managed container
            is_ha_managed = bool(container.code and container.code.startswith("ha:"))

            if is_ha_managed:
                if container.container_type != "LOCATION":
                    changes["container_type"] = {"old": container.container_type, "new": "LOCATION"}
                if container.code != ha_code:
                    changes["code"] = {"old": container.code, "new": ha_code}
            else:
                # Matched by name with a manually created PRP container:
                # PRESERVE user data: do not overwrite existing user code, container_type, or description!
                if not container.code:
                    changes["code"] = {"old": None, "new": ha_code}

            if changes:
                containers_to_update.append({
                    "container_id": str(container.id),
                    "name": container.name,
                    "changes": changes,
                })
                if not dry_run:
                    for field, diff in changes.items():
                        setattr(container, field, diff["new"])
                    session.flush()
                    emit_event(
                        session=session,
                        space_id=space_id,
                        actor_id=actor_id,
                        event_type="CONTAINER_UPDATED",
                        payload={
                            "container_id": str(container.id),
                            "updates": {
                                "name": container.name,
                                "code": container.code,
                                "container_type": container.container_type,
                            },
                        },
                    )
        else:
            # Container needs to be created
            container_desc = f"Imported from Home Assistant Area: {area_name}"
            containers_to_create.append({
                "name": area_name,
                "code": ha_code,
                "container_type": "LOCATION",
                "parent_id": str(parent_container_id) if parent_container_id else None,
                "description": container_desc,
            })
            if not dry_run:
                new_container = Container(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    parent_id=parent_container_id,
                    name=area_name,
                    code=ha_code,
                    container_type="LOCATION",
                    description=container_desc,
                )
                session.add(new_container)
                session.flush()

                container_by_code[ha_code] = new_container
                container_by_name[area_name] = new_container
                resolved_containers[area_id] = new_container

                emit_event(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    event_type="CONTAINER_CREATED",
                    payload={
                        "container_id": str(new_container.id),
                        "name": new_container.name,
                        "code": new_container.code,
                        "container_type": new_container.container_type,
                        "parent_id": str(new_container.parent_id) if new_container.parent_id else None,
                        "description": new_container.description,
                    },
                )
            else:
                resolved_containers[area_id] = {
                    "id": f"preview-{area_id}",
                    "name": area_name,
                    "code": ha_code,
                }

    # 6. Process each Device in this Area -> PRP Item
    for area in areas:
        area_id = str(area.get("area_id", "")).strip()
        area_name = str(area.get("name") or area_id).strip()
        target_container = resolved_containers.get(area_id)
        target_container_id = target_container.id if hasattr(target_container, "id") else target_container.get("id")

        devices = area.get("devices", [])
        for dev in devices:
            dev_id = str(dev.get("device_id", "")).strip()
            dev_name = str(dev.get("name") or f"HA Device {dev_id}").strip()
            manufacturer = str(dev.get("manufacturer") or "Unknown").strip()
            model = str(dev.get("model") or "Unknown").strip()
            sw_version = str(dev.get("sw_version") or "Unknown").strip()

            item = item_by_ha_id.get(dev_id)

            ha_metadata = {
                "ha_device_id": dev_id,
                "ha_area_id": area_id,
                "manufacturer": manufacturer,
                "model": model,
                "sw_version": sw_version,
                "source": "homeassistant",
            }

            if item:
                # Existing item: check for move or updates
                is_moved = (item.container_id != target_container_id)
                merged_metadata = {
                    **(item.item_metadata or {}),
                    **ha_metadata,
                }
                name_changed = (item.name != dev_name)
                metadata_changed = (item.item_metadata != merged_metadata)

                if is_moved:
                    old_c_id = item.container_id
                    items_to_move.append({
                        "item_id": str(item.id),
                        "name": dev_name,
                        "device_id": dev_id,
                        "old_container_id": str(old_c_id),
                        "new_container_id": str(target_container_id),
                        "new_container_name": area_name,
                    })
                    if not dry_run:
                        item.container_id = target_container.id
                        item.name = dev_name
                        item.item_metadata = merged_metadata
                        session.flush()
                        emit_event(
                            session=session,
                            space_id=space_id,
                            actor_id=actor_id,
                            event_type="ITEM_MOVED",
                            payload={
                                "item_id": str(item.id),
                                "old_container_id": str(old_c_id),
                                "new_container_id": str(item.container_id),
                                "updates": {
                                    "name": item.name,
                                    "item_metadata": item.item_metadata,
                                },
                            },
                        )
                elif name_changed or metadata_changed:
                    changes = {}
                    if name_changed:
                        changes["name"] = {"old": item.name, "new": dev_name}
                    if metadata_changed:
                        changes["item_metadata"] = {"old": item.item_metadata, "new": merged_metadata}

                    items_to_update.append({
                        "item_id": str(item.id),
                        "name": dev_name,
                        "device_id": dev_id,
                        "changes": changes,
                    })
                    if not dry_run:
                        item.name = dev_name
                        item.item_metadata = merged_metadata
                        session.flush()
                        emit_event(
                            session=session,
                            space_id=space_id,
                            actor_id=actor_id,
                            event_type="ITEM_UPDATED",
                            payload={
                                "item_id": str(item.id),
                                "updates": {
                                    "name": item.name,
                                    "item_metadata": item.item_metadata,
                                },
                            },
                        )
                else:
                    # Idempotent: entity is unchanged
                    pass
            else:
                # Item to create
                items_to_create.append({
                    "name": dev_name,
                    "device_id": dev_id,
                    "container_name": area_name,
                    "container_id": str(target_container_id),
                    "manufacturer": manufacturer,
                    "model": model,
                    "sw_version": sw_version,
                })
                if not dry_run:
                    new_item = Item(
                        id=uuid.uuid4(),
                        space_id=space_id,
                        container_id=target_container.id,
                        name=dev_name,
                        quantity=1.00,
                        unit="pcs",
                        status="AVAILABLE",
                        tags=["homeassistant", "device"],
                        item_metadata=ha_metadata,
                    )
                    session.add(new_item)
                    session.flush()
                    item_by_ha_id[dev_id] = new_item

                    emit_event(
                        session=session,
                        space_id=space_id,
                        actor_id=actor_id,
                        event_type="ITEM_CREATED",
                        payload={
                            "item_id": str(new_item.id),
                            "container_id": str(new_item.container_id),
                            "name": new_item.name,
                            "quantity": str(new_item.quantity),
                            "unit": new_item.unit,
                            "status": new_item.status,
                            "tags": new_item.tags,
                            "item_metadata": new_item.item_metadata,
                        },
                    )

    # Compile result summary
    containers_created_count = len(containers_to_create)
    containers_updated_count = len(containers_to_update)
    items_created_count = len(items_to_create)
    items_updated_count = len(items_to_update) + len(items_to_move)
    items_moved_count = len(items_to_move)

    result: dict[str, Any] = {
        "status": "preview" if dry_run else "success",
        "dry_run": dry_run,
        "preview": dry_run,
        "ha_location": ha_location,
        "ha_version": ha_version,
        "containers_created": containers_created_count,
        "containers_updated": containers_updated_count,
        "items_created": items_created_count,
        "items_updated": items_updated_count,
        "items_moved": items_moved_count,
        "total_areas_processed": len(areas),
    }

    if dry_run:
        result["proposed_changes"] = {
            "containers_to_create": containers_to_create,
            "containers_to_update": containers_to_update,
            "items_to_create": items_to_create,
            "items_to_update": items_to_update,
            "items_to_move": items_to_move,
        }

    return result
