from __future__ import annotations

import ipaddress
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx


@dataclass(frozen=True)
class PortalCheckResult:
    url: str
    domain: str
    allowed: bool
    reachable: bool
    status_code: int | None = None
    latency_ms: float | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "url": self.url,
            "domain": self.domain,
            "allowed": self.allowed,
            "reachable": self.reachable,
            "status_code": self.status_code,
            "latency_ms": self.latency_ms,
            "error": self.error,
        }


def _is_unsafe_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_portal_url(url: str, allowed_domains: set[str]) -> tuple[bool, str, str | None]:
    """Validates URL scheme, exact allowlisted domain, and non-private DNS resolution."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False, "", "Malformed URL."

    if parsed.scheme not in {"https", "http"}:
        return False, "", f"Disallowed scheme '{parsed.scheme}'. Only http/https are permitted."

    if parsed.username or parsed.password:
        return False, "", "Embedded credentials in URL are not permitted."

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False, "", "Missing hostname."

    if hostname in {"localhost", "metadata.google.internal"} or hostname.endswith(
        (".local", ".internal", ".localhost")
    ):
        return False, hostname, f"Blocked internal hostname '{hostname}'."

    # Reject raw IP addresses immediately.
    try:
        ipaddress.ip_address(hostname)
        return False, hostname, f"Direct IP target '{hostname}' is blocked by SSRF policy."
    except ValueError:
        pass

    normalized_allowlist = {d.lower().lstrip(".") for d in allowed_domains}
    if hostname not in normalized_allowlist:
        return False, hostname, f"Domain '{hostname}' is not in Civic Pack allowlist."

    if parsed.port is not None and parsed.port not in {80, 443}:
        return False, hostname, f"Non-standard port {parsed.port} is blocked."

    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        return True, hostname, f"DNS resolution failed: {exc}"

    for _, _, _, _, sockaddr in addr_info:
        resolved_ip = sockaddr[0]
        if _is_unsafe_ip(resolved_ip):
            return False, hostname, f"Resolved IP '{resolved_ip}' belongs to a private or reserved range."

    return True, hostname, None


def check_portal_status(
    url: str,
    allowed_domains: set[str],
    timeout_seconds: float = 4.0,
) -> PortalCheckResult:
    allowed, domain, reason = validate_portal_url(url, allowed_domains)
    if not allowed:
        return PortalCheckResult(
            url=url,
            domain=domain,
            allowed=False,
            reachable=False,
            error=reason,
        )

    if reason and reason.startswith("DNS resolution failed"):
        return PortalCheckResult(
            url=url,
            domain=domain,
            allowed=True,
            reachable=False,
            error=reason,
        )

    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_seconds, follow_redirects=False) as client:
            resp = client.head(url)
            if resp.status_code in {405, 501}:
                resp = client.get(url)
            if resp.is_redirect and "location" in resp.headers:
                target = resp.headers["location"]
                red_allowed, _, red_reason = validate_portal_url(target, allowed_domains)
                if not red_allowed:
                    return PortalCheckResult(
                        url=url,
                        domain=domain,
                        allowed=False,
                        reachable=False,
                        error=f"Blocked unsafe redirect: {red_reason}",
                    )
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return PortalCheckResult(
            url=url,
            domain=domain,
            allowed=True,
            reachable=resp.status_code < 500,
            status_code=resp.status_code,
            latency_ms=elapsed_ms,
        )
    except httpx.HTTPError as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return PortalCheckResult(
            url=url,
            domain=domain,
            allowed=True,
            reachable=False,
            latency_ms=elapsed_ms,
            error=str(exc),
        )
