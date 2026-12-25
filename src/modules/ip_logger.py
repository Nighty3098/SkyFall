"""HTTP site + hit logger backing the IP LOGGER tab.

The selected HTML template is served on the chosen port.  Every page response
gets a small tracking beacon injected into it; the beacon records the visitor
and stores browser-side details (title, URL, screen, timezone) on the same hit.
Geolocation is resolved in the background and pushed to the UI via a callback.

Ports below 1024 are handled by ``PrivilegedForwarder``: the app listens on an
ephemeral loopback port while a native admin prompt starts an elevated helper
that owns the low port and relays connections back to the app.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import ipaddress
import json
import math
import secrets
import socket
import threading
import time
import urllib.request
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape as escape_html
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from aiohttp import web
from loguru import logger

from src.modules.ip2location_io import IP2LocationIO
from src.modules.ip_logger_privilege import (
    PrivilegedForwarder,
    needs_elevation,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable

HitCallback = Callable[[dict[str, Any]], "Awaitable[None] | None"]

# 1x1 transparent GIF — invisible to whoever opens the link.
PIXEL = bytes.fromhex(
    "47494638396101000100800000000000ffffff21f90401000000002c"
    "00000000010001000002024401003b"
)
BEACON_PREFIX = "/__skyfall_iplogger/"
HTML_SUFFIXES = (".html", ".htm")
META_KEYS = (
    "page_title",
    "page_url",
    "page_referrer",
    "screen",
    "timezone",
    "browser_language",
)

# Security and resource bounds.  Tokens use 256/192 bits of entropy; history,
# enrichment work and outstanding page view tickets are all bounded per run.
BEACON_TOKEN_BYTES = 32
VIEW_ID_BYTES = 24
MAX_VIEW_ID_LENGTH = 128
DEFAULT_MAX_HITS = 500
DEFAULT_MAX_PENDING_ENRICHMENT = 16
DEFAULT_MAX_PENDING_VIEWS = 1024
DEFAULT_VIEW_TTL = 300.0
GEO_BACKPRESSURE_NOTE = "Geolocation skipped: enrichment queue full"

# Public-IP services used to advertise a reachable external link.  Tried in
# order; the first valid answer wins.
PUBLIC_IP_ENDPOINTS = (
    "https://api.ipify.org",
    "https://ifconfig.me/ip",
    "https://icanhazip.com",
)
# PROXY protocol v1 (text) header.  The elevated forwarder emits it so the
# real client address survives the low-port relay.
PROXY_PREFIX = b"PROXY "
PROXY_MAX_HEADER = 108

FALLBACK_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>SkyFall IP Logger</title></head>
<body>
  <h1>SkyFall IP Logger</h1>
  <p>Add HTML files to <code>src/templates</code> or
  <code>~/.skyfall/data/www_templates</code>, then pick one in the site
  selector to serve it on this port.</p>
</body>
</html>"""


@dataclass(frozen=True)
class SiteTemplate:
    label: str
    path: Path


@dataclass(slots=True)
class ViewTicket:
    """Server-side record authorising one beacon for a served page view."""

    expires_at: float
    client_ip: str
    user_agent_digest: bytes
    hit: dict[str, Any] | None = None


def _positive_int(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _positive_float(name: str, value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a positive finite number")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive finite number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError(f"{name} must be a positive finite number")
    return parsed


def _header_values(headers: Any, name: str) -> list[str]:
    """Return every value for a header, including repeated header lines."""
    getall = getattr(headers, "getall", None)
    if callable(getall):
        try:
            values = getall(name, [])
        except TypeError:
            values = getall(name)
        if values is None:
            return []
        if isinstance(values, (str, bytes)):
            return [values.decode("latin-1") if isinstance(values, bytes) else values]
        return [str(value) for value in values]
    value = None
    if hasattr(headers, "get"):
        value = headers.get(name)
        if value is None and hasattr(headers, "keys"):
            lowered = name.lower()
            for key in headers.keys():
                if str(key).lower() == lowered:
                    value = headers.get(key)
                    break
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return [str(value)]


def _user_agent_digest(user_agent: str) -> bytes:
    return hashlib.sha256(user_agent.encode("utf-8", "replace")).digest()


def default_template_dirs() -> list[Path]:
    """Built-in template folder plus the per-user SkyFall data folder."""
    root = Path(__file__).resolve().parents[2]
    return [
        root / "src" / "templates",
        root / "src" / "www_templates",
        Path.home() / ".skyfall" / "data" / "www_templates",
    ]


def tracker_snippet(beacon_src: str) -> str:
    """Tracking code appended to a served HTML page."""
    return Template("""<script>
(function () {
  var info = {
    page_title: document.title || '',
    page_url: location.href,
    page_referrer: document.referrer || '',
    screen: window.screen ? screen.width + 'x' + screen.height : '',
    timezone: (Intl.DateTimeFormat().resolvedOptions().timeZone || ''),
    browser_language: navigator.language || ''
  };
  var pixel = new Image(1, 1);
  pixel.src = $src + '&e=' + encodeURIComponent(JSON.stringify(info));
})();
</script>
<noscript><img src="$plain" alt="" width="1" height="1"></noscript>""").substitute(
        src=json.dumps(beacon_src), plain=escape_html(beacon_src, quote=True)
    )


def inject_tracker(html: str, beacon_src: str) -> str:
    """Insert the tracking beacon without changing the template's own markup."""
    snippet = tracker_snippet(beacon_src)
    lowered = html.lower()
    for closing_tag in ("</body>", "</html>"):
        position = lowered.rfind(closing_tag)
        if position != -1:
            return html[:position] + snippet + html[position:]
    return html + snippet


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address((value or "").strip())
        return True
    except (TypeError, ValueError):
        return False


def _parse_networks(
    values: list[str] | None,
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    """Parse trusted-proxy entries (IPs or CIDRs), ignoring invalid ones."""
    networks = []
    for value in values or []:
        try:
            networks.append(ipaddress.ip_network(value.strip(), strict=False))
        except ValueError:
            logger.warning(f"IP logger: ignoring invalid trusted proxy {value!r}")
    return tuple(networks)


def _url_host(host: str) -> str:
    """Wrap IPv6 literals in brackets so they form a valid URL authority."""
    return f"[{host}]" if ":" in host else host


def _fetch_public_ip(timeout: float = 4.0) -> str:
    """Best-effort public IP lookup; returns "" when offline or blocked."""
    for url in PUBLIC_IP_ENDPOINTS:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                text = response.read(64).decode("ascii", "ignore").strip()
        except Exception:
            continue
        if _is_ip(text):
            return text
    return ""


def parse_proxy_header(line: bytes) -> tuple[str, int] | None:
    """Parse a PROXY protocol v1 line into ``(address, port)`` or ``None``."""
    try:
        parts = line.decode("ascii").split()
    except UnicodeDecodeError:
        return None
    if len(parts) < 6 or parts[0] != "PROXY" or parts[1] not in ("TCP4", "TCP6"):
        return None
    source = parts[2]
    if not _is_ip(source):
        return None
    try:
        port = int(parts[4])
    except ValueError:
        return None
    return source, port


class _PeerTransport:
    """Transport wrapper that reports a substituted peer address.

    aiohttp reads ``request.remote`` from ``transport.get_extra_info("peername")``;
    overriding just that key lets the PROXY header's client address flow through
    without patching aiohttp internals.
    """

    __slots__ = ("_transport", "_peer", "__weakref__")

    def __init__(self, transport: asyncio.Transport, peer: tuple[str, int] | None):
        self._transport = transport
        self._peer = peer

    def get_extra_info(self, name: str, default: Any = None) -> Any:
        if name == "peername" and self._peer is not None:
            return self._peer
        return self._transport.get_extra_info(name, default)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._transport, item)


class ProxyProtocolHandler(asyncio.Protocol):
    """Strip an optional PROXY v1 header, then hand the stream to aiohttp.

    Connections that do not start with ``PROXY `` (direct clients on a
    non-privileged port) are passed through untouched.
    """

    def __init__(self, factory: Callable[[], asyncio.Protocol]):
        self._factory = factory
        self._protocol: asyncio.Protocol | None = None
        self._buffer = b""
        self._transport: asyncio.Transport | None = None

    def connection_made(self, transport: asyncio.Transport) -> None:
        self._transport = transport

    def data_received(self, data: bytes) -> None:
        if self._protocol is not None:
            self._protocol.data_received(data)
            return
        self._buffer += data
        if not self._buffer.startswith(PROXY_PREFIX):
            self._start(None, self._buffer)
            return
        end = self._buffer.find(b"\r\n")
        if end == -1:
            if len(self._buffer) > PROXY_MAX_HEADER:
                self._start(None, self._buffer)
            return
        peer = parse_proxy_header(self._buffer[:end])
        self._start(peer, self._buffer[end + 2 :])

    def _start(self, peer: tuple[str, int] | None, remainder: bytes) -> None:
        protocol = self._factory()
        self._protocol = protocol
        assert self._transport is not None
        transport = (
            self._transport if peer is None else _PeerTransport(self._transport, peer)
        )
        protocol.connection_made(transport)
        if remainder:
            protocol.data_received(remainder)

    def eof_received(self) -> bool | None:
        if self._protocol is None:
            return False
        return self._protocol.eof_received()

    def connection_lost(self, exc: Exception | None) -> None:
        if self._protocol is not None:
            self._protocol.connection_lost(exc)


class IpLogger:
    def __init__(
        self,
        api_key: str = "",
        geo: IP2LocationIO | None = None,
        geo_timeout: float = 6.0,
        template_dirs: list[Path] | None = None,
        trusted_proxies: list[str] | None = None,
        max_hits: int = DEFAULT_MAX_HITS,
        max_pending_enrichment: int = DEFAULT_MAX_PENDING_ENRICHMENT,
        view_ttl: float = DEFAULT_VIEW_TTL,
        max_pending_views: int = DEFAULT_MAX_PENDING_VIEWS,
        clock: Callable[[], float] | None = None,
    ):
        logger.debug("Init: IP Logger")
        self._geo_timeout = geo_timeout
        self._geo = geo or IP2LocationIO(api_key=api_key, timeout=geo_timeout)
        self._template_dirs = list(template_dirs or default_template_dirs())
        self._trusted_networks = _parse_networks(trusted_proxies)
        self._max_hits = _positive_int("max_hits", max_hits)
        self._max_pending_enrichment = _positive_int(
            "max_pending_enrichment", max_pending_enrichment
        )
        self._view_ttl = _positive_float("view_ttl", view_ttl)
        self._max_pending_views = _positive_int("max_pending_views", max_pending_views)
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._runner: web.AppRunner | None = None
        self._server: asyncio.Server | None = None
        self._forwarder: PrivilegedForwarder | None = None
        self._on_hit: HitCallback | None = None
        self._on_state: Callable[[], None] | None = None
        self._tasks: set[asyncio.Task] = set()
        self._enrich_tasks: set[asyncio.Task] = set()
        self._closing = False
        self.port: int | None = None
        self.public_ip = ""
        self.hits: deque[dict[str, Any]] = deque(maxlen=self._max_hits)
        self._views: OrderedDict[str, ViewTicket] = OrderedDict()
        self._stats: dict[str, int] = {}
        self._reset_stats()
        self._beacon_token = secrets.token_urlsafe(BEACON_TOKEN_BYTES)
        self._templates: list[SiteTemplate] = []
        self._template_index = 0
        self.refresh_templates()

    def _reset_stats(self) -> None:
        self._stats = {
            "hits_recorded": 0,
            "hits_evicted": 0,
            "enrichment_scheduled": 0,
            "enrichment_completed": 0,
            "enrichment_dropped": 0,
            "beacons_accepted": 0,
            "beacons_rejected": 0,
            "beacons_rejected_unknown": 0,
            "beacons_rejected_expired": 0,
            "beacons_rejected_context": 0,
            "views_expired": 0,
            "views_evicted": 0,
        }

    @property
    def max_hits(self) -> int:
        return self._max_hits

    @property
    def max_pending_enrichment(self) -> int:
        return self._max_pending_enrichment

    @property
    def view_ttl(self) -> float:
        return self._view_ttl

    @property
    def max_pending_views(self) -> int:
        return self._max_pending_views

    @property
    def stats(self) -> dict[str, int]:
        """Snapshot of retention, enrichment and beacon decisions."""
        with self._lock:
            snapshot = dict(self._stats)
            snapshot.update(
                {
                    "hits_retained": len(self.hits),
                    "max_hits": self._max_hits,
                    "max_pending_enrichment": self._max_pending_enrichment,
                    "enrichment_active": len(self._enrich_tasks),
                    "views_pending": len(self._views),
                    "max_pending_views": self._max_pending_views,
                }
            )
            return snapshot

    @property
    def is_running(self) -> bool:
        return self._runner is not None

    @property
    def templates(self) -> list[SiteTemplate]:
        return list(self._templates)

    @property
    def current_template(self) -> SiteTemplate | None:
        if 0 <= self._template_index < len(self._templates):
            return self._templates[self._template_index]
        return None

    def set_api_key(self, key: str) -> None:
        self._geo.api_key = (key or "").strip()

    def on_hit(self, callback: HitCallback) -> None:
        self._on_hit = callback

    def on_state(self, callback: Callable[[], None]) -> None:
        """Register a callback fired when server state changes (e.g. public IP)."""
        self._on_state = callback

    def _notify_state(self) -> None:
        callback = self._on_state
        if callback is None:
            return
        try:
            callback()
        except Exception:
            logger.exception("IP logger state callback failed")

    async def resolve_public_ip(self, timeout: float = 4.0) -> str:
        """Look up the router's public IP and advertise it as a link.

        Best-effort: failures (offline, CGNAT, blocked service) are silent and
        simply leave the link list without a public entry.
        """
        ip = await asyncio.to_thread(_fetch_public_ip, timeout)
        if ip and self.is_running:
            self.public_ip = ip
            self._notify_state()
        return ip

    def _is_trusted_ip(self, ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
        if not self._trusted_networks:
            return False
        return any(ip in network for network in self._trusted_networks)

    def _is_trusted_proxy(self, address: str) -> bool:
        try:
            ip = ipaddress.ip_address((address or "").strip())
        except ValueError:
            return False
        return self._is_trusted_ip(ip)

    def refresh_templates(self) -> list[SiteTemplate]:
        """Re-scan template folders, keeping the same site selected if possible."""
        previous = self.current_template
        found: list[SiteTemplate] = []
        seen: set[Path] = set()
        for directory in self._template_dirs:
            if not directory.is_dir():
                continue
            try:
                paths = sorted(directory.iterdir(), key=lambda item: item.name.lower())
            except OSError:
                continue
            for path in paths:
                if not path.is_file() or path.suffix.lower() not in HTML_SUFFIXES:
                    continue
                resolved = path.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                found.append(SiteTemplate(path.name, path))

        counts = {
            item.label: sum(t.label == item.label for t in found) for item in found
        }
        templates = [
            SiteTemplate(
                f"{item.label} [{item.path.parent.name}]"
                if counts[item.label] > 1
                else item.label,
                item.path,
            )
            for item in found
        ]
        self._templates = templates
        self._template_index = 0
        if previous is not None:
            for index, template in enumerate(templates):
                if template.path == previous.path:
                    self._template_index = index
                    break
        return self.templates

    def select_template(self, index: int) -> bool:
        if not isinstance(index, int) or not 0 <= index < len(self._templates):
            return False
        self._template_index = index
        return True

    @staticmethod
    def _parse_port(port: str | int) -> int:
        try:
            value = int(str(port).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError("Port must be a number") from exc
        if not 1 <= value <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        return value

    @staticmethod
    def _lan_ip() -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))
                return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"

    def _resolve_client_details(
        self, request: web.Request
    ) -> tuple[str, str, dict[str, Any]]:
        """Resolve the client address using a trusted-proxy chain algorithm.

        The immediate TCP peer is authoritative unless it belongs to a
        configured trusted proxy network.  For a trusted peer,
        ``X-Forwarded-For`` is walked right-to-left: each entry in a trusted
        network is treated as another proxy hop and stripped, and the first
        untrusted valid address is the client.  Spoofed values to the left of
        the client are therefore ignored.  Malformed chains are rejected as a
        whole rather than partially trusted.

        ``X-Real-IP`` is only considered when no ``X-Forwarded-For`` header is
        present.  It must be a single valid, untrusted address supplied by the
        trusted proxy; repeated or comma-separated values are rejected.
        """
        remote = request.remote or "unknown"
        headers = request.headers
        decision: dict[str, Any] = {
            "peer": remote,
            "peer_trusted": False,
            "source": "direct",
            "accepted_forwarded": False,
            "reason": "peer_not_trusted",
            "stripped_trusted_hops": 0,
            "chain_length": 0,
        }

        if not self._is_trusted_proxy(remote):
            decision["reason"] = (
                "peer_not_trusted" if self._trusted_networks else "no_trusted_proxies"
            )
            return remote, "direct", decision

        decision["peer_trusted"] = True
        xff_values = _header_values(headers, "X-Forwarded-For")
        if xff_values:
            chain: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
            valid = True
            for raw in xff_values:
                for part in raw.split(","):
                    token = part.strip()
                    if not token:
                        valid = False
                        break
                    try:
                        chain.append(ipaddress.ip_address(token))
                    except ValueError:
                        valid = False
                        break
                if not valid:
                    break
            decision["chain_length"] = len(chain)
            if not valid or not chain:
                decision["reason"] = "invalid_x_forwarded_for"
                return remote, "direct", decision

            stripped = 0
            for hop in reversed(chain):
                if self._is_trusted_ip(hop):
                    stripped += 1
                    continue
                decision.update(
                    {
                        "source": "x-forwarded-for",
                        "accepted_forwarded": True,
                        "reason": "trusted_proxy_chain",
                        "stripped_trusted_hops": stripped,
                    }
                )
                return str(hop), "x-forwarded-for", decision

            decision["reason"] = "all_forwarded_hops_trusted"
            decision["stripped_trusted_hops"] = stripped
            return remote, "direct", decision

        real_values = _header_values(headers, "X-Real-IP")
        if real_values:
            decision["chain_length"] = len(real_values)
            if len(real_values) != 1:
                decision["reason"] = "multiple_x_real_ip_headers"
                return remote, "direct", decision
            token = real_values[0].strip()
            if not token or "," in token:
                decision["reason"] = "invalid_x_real_ip"
                return remote, "direct", decision
            try:
                candidate = ipaddress.ip_address(token)
            except ValueError:
                decision["reason"] = "invalid_x_real_ip"
                return remote, "direct", decision
            if self._is_trusted_ip(candidate):
                decision["reason"] = "x_real_ip_is_trusted_hop"
                return remote, "direct", decision
            decision.update(
                {
                    "source": "x-real-ip",
                    "accepted_forwarded": True,
                    "reason": "canonical_x_real_ip",
                }
            )
            return str(candidate), "x-real-ip", decision

        decision["reason"] = "no_forwarded_header"
        return remote, "direct", decision

    def _resolve_client(self, request: web.Request) -> tuple[str, str]:
        """Return ``(client_ip, source)`` using the trusted-proxy chain policy."""
        client_ip, source, _ = self._resolve_client_details(request)
        return client_ip, source

    def _client_ip(self, request: web.Request) -> str:
        return self._resolve_client(request)[0]

    @staticmethod
    def _decode_meta(raw: str) -> dict[str, str]:
        if not raw or len(raw) > 4096:
            return {}
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        meta: dict[str, str] = {}
        for key in META_KEYS:
            value = data.get(key)
            if isinstance(value, (str, int, float)) and str(value):
                meta[key] = str(value)[:300]
        return meta

    def urls(self) -> list[str]:
        if self.port is None:
            return []
        hosts = []
        if self.public_ip:
            hosts.append(self.public_ip)
        lan_ip = self._lan_ip()
        if lan_ip != "127.0.0.1":
            hosts.append(lan_ip)
        hosts.append("127.0.0.1")
        return [
            f"http://{_url_host(host)}:{self.port}/" for host in dict.fromkeys(hosts)
        ]

    async def start_server(self, port: str | int) -> dict[str, Any]:
        if self.is_running:
            raise RuntimeError("IP logger server is already running")

        port_number = self._parse_port(port)
        self.refresh_templates()
        self._beacon_token = secrets.token_urlsafe(BEACON_TOKEN_BYTES)
        beacon_path = f"{BEACON_PREFIX}{self._beacon_token}/pixel.gif"

        app = web.Application()
        app.router.add_get(beacon_path, self._handle_beacon)
        app.router.add_route("*", "/{tail:.*}", self._handle_page)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        server_protocol = runner.server
        assert server_protocol is not None

        def protocol_factory() -> asyncio.Protocol:
            return ProxyProtocolHandler(server_protocol)

        loop = asyncio.get_running_loop()
        forwarder: PrivilegedForwarder | None = None
        server: asyncio.Server | None = None
        elevated = needs_elevation(port_number)
        try:
            if elevated:
                # Loopback only; the elevated forwarder owns the low port and
                # relays here with a PROXY header carrying the real client.
                server = await loop.create_server(
                    protocol_factory, host="127.0.0.1", port=0
                )
                local_port = server.sockets[0].getsockname()[1]
                forwarder = PrivilegedForwarder(port_number, local_port)
                await forwarder.start()
            else:
                # Dual-stack: bind IPv4 and IPv6 on the requested port.
                try:
                    server = await loop.create_server(
                        protocol_factory, host=None, port=port_number
                    )
                except OSError:
                    server = await loop.create_server(
                        protocol_factory, host="0.0.0.0", port=port_number
                    )
        except Exception:
            if server is not None:
                server.close()
                await server.wait_closed()
            if forwarder is not None:
                await forwarder.stop()
            await runner.cleanup()
            raise

        self._runner = runner
        self._server = server
        self._forwarder = forwarder
        self.port = port_number
        self.public_ip = ""
        self._closing = False
        with self._lock:
            self.hits.clear()
            self._views.clear()
            self._reset_stats()
        template = self.current_template
        logger.info(
            f"IP logger listening on port {port_number}"
            + (f" (site: {template.label})" if template else "")
        )
        return {
            "port": port_number,
            "urls": self.urls(),
            "template": template.label if template else "",
            "elevated": elevated,
            "beacon": beacon_path,
            "limits": {
                "max_hits": self._max_hits,
                "max_pending_enrichment": self._max_pending_enrichment,
                "max_pending_views": self._max_pending_views,
                "view_ttl": self._view_ttl,
            },
        }

    async def stop(self) -> None:
        self._closing = True
        runner = self._runner
        server = self._server
        forwarder = self._forwarder
        self._runner = None
        self._server = None
        self._forwarder = None
        self.port = None
        self.public_ip = ""

        if server is not None:
            server.close()
            await server.wait_closed()

        for _ in range(2):
            tasks = list(set(self._enrich_tasks) | set(self._tasks))
            if not tasks:
                break
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        self._enrich_tasks.clear()
        self._tasks.clear()
        with self._lock:
            self._views.clear()
        if forwarder is not None:
            await forwarder.stop()
        if runner is not None:
            await runner.cleanup()

    def _purge_expired_views_locked(self, now: float) -> None:
        while self._views:
            view_id, ticket = next(iter(self._views.items()))
            if ticket.expires_at > now:
                break
            self._views.pop(view_id, None)
            self._stats["views_expired"] += 1

    def _register_view(self, view_id: str, client_ip: str, user_agent: str) -> None:
        ticket = ViewTicket(
            expires_at=self._clock() + self._view_ttl,
            client_ip=client_ip,
            user_agent_digest=_user_agent_digest(user_agent),
        )
        with self._lock:
            now = self._clock()
            self._purge_expired_views_locked(now)
            while len(self._views) >= self._max_pending_views:
                self._views.popitem(last=False)
                self._stats["views_evicted"] += 1
            self._views[view_id] = ticket

    def _bind_view_hit(self, view_id: str, hit: dict[str, Any]) -> None:
        with self._lock:
            ticket = self._views.get(view_id)
            if ticket is not None:
                ticket.hit = hit

    def _consume_view_ticket(
        self, view_id: str, request: web.Request
    ) -> tuple[ViewTicket | None, str]:
        if not view_id or len(view_id) > MAX_VIEW_ID_LENGTH:
            with self._lock:
                self._stats["beacons_rejected"] += 1
                self._stats["beacons_rejected_unknown"] += 1
            return None, "unknown"

        client_ip, _, _ = self._resolve_client_details(request)
        user_agent = request.headers.get("User-Agent", "")
        digest = _user_agent_digest(user_agent)
        now = self._clock()
        with self._lock:
            ticket = self._views.get(view_id)
            if ticket is not None and ticket.expires_at <= now:
                self._views.pop(view_id, None)
                self._stats["views_expired"] += 1
                self._stats["beacons_rejected"] += 1
                self._stats["beacons_rejected_expired"] += 1
                return None, "expired"
            self._purge_expired_views_locked(now)
            ticket = self._views.get(view_id)
            if ticket is None:
                self._stats["beacons_rejected"] += 1
                self._stats["beacons_rejected_unknown"] += 1
                return None, "unknown"
            if not (
                secrets.compare_digest(ticket.client_ip, client_ip)
                and secrets.compare_digest(ticket.user_agent_digest, digest)
            ):
                self._stats["beacons_rejected"] += 1
                self._stats["beacons_rejected_context"] += 1
                return None, "context_mismatch"
            self._views.pop(view_id, None)
            self._stats["beacons_accepted"] += 1
            return ticket, "accepted"

    async def _handle_page(self, request: web.Request) -> web.Response:
        if request.path.startswith(BEACON_PREFIX):
            return web.Response(status=404, text="Not found")
        template = self.current_template
        path = request.path.lstrip("/")
        target: Path | None = None

        if not path:
            target = template.path if template else None
        elif template is not None:
            try:
                candidate = (template.path.parent / unquote(path)).resolve()
                candidate.relative_to(template.path.parent.resolve())
            except (ValueError, OSError):
                candidate = None
            if candidate is not None and candidate.is_file():
                target = candidate

        if target is None or not target.is_file():
            suffix = Path(path).suffix.lower()
            if suffix and suffix not in HTML_SUFFIXES:
                return web.Response(status=404, text="Not found")
            target = template.path if template else None

        is_page = target is None or target.suffix.lower() in HTML_SUFFIXES
        if not is_page:
            return web.FileResponse(target, headers={"Cache-Control": "no-store"})

        view_id = secrets.token_urlsafe(VIEW_ID_BYTES)
        client_ip, _, _ = self._resolve_client_details(request)
        self._register_view(view_id, client_ip, request.headers.get("User-Agent", ""))
        hit = self._record_hit(request, view_id=view_id, page_path="/" + path)
        self._bind_view_hit(view_id, hit)
        try:
            source = target.read_text(encoding="utf-8") if target else FALLBACK_HTML
        except OSError:
            source = FALLBACK_HTML
        beacon_src = f"{BEACON_PREFIX}{self._beacon_token}/pixel.gif?v={view_id}"
        return web.Response(
            text=inject_tracker(source, beacon_src),
            content_type="text/html",
            headers={"Cache-Control": "no-store"},
        )

    async def _handle_beacon(self, request: web.Request) -> web.Response:
        view_id = request.query.get("v", "")
        ticket, _reason = self._consume_view_ticket(view_id, request)
        if ticket is not None:
            meta = self._decode_meta(request.query.get("e", ""))
            hit = ticket.hit
            if hit is not None:
                with self._lock:
                    hit.update(meta)
                self._notify(hit)
        return web.Response(
            body=PIXEL,
            content_type="image/gif",
            headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
        )

    def _record_hit(
        self,
        request: web.Request,
        view_id: str = "",
        page_path: str = "",
        extras: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        client_ip, ip_source, trust = self._resolve_client_details(request)
        hit: dict[str, Any] = {
            "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "ip": client_ip,
            "ip_source": ip_source,
            "ip_trust": trust,
            "method": request.method,
            "path": page_path or request.path,
            "page_path": page_path or request.path,
            "host": request.headers.get("Host", ""),
            "user_agent": request.headers.get("User-Agent", ""),
            "referer": request.headers.get("Referer", ""),
            "language": request.headers.get("Accept-Language", ""),
            "x_forwarded_for": request.headers.get("X-Forwarded-For", ""),
            "x_real_ip": request.headers.get("X-Real-IP", ""),
            "forwarded": request.headers.get("Forwarded", ""),
            "view_id": view_id,
        }
        if extras:
            hit.update(extras)
        with self._lock:
            if len(self.hits) >= self._max_hits:
                self._stats["hits_evicted"] += 1
            self.hits.append(hit)
            self._stats["hits_recorded"] += 1
        self._notify(hit)
        self._schedule_enrichment(hit)
        return hit

    def _mark_geo_dropped(self, hit: dict[str, Any], note: str) -> None:
        with self._lock:
            self._stats["enrichment_dropped"] += 1
            hit["geo_status"] = "SKIPPED"
            hit["geo_note"] = note
            hit["geo_dropped"] = True
        self._notify(hit)

    def _schedule_enrichment(self, hit: dict[str, Any]) -> None:
        if self._closing:
            self._mark_geo_dropped(hit, "Geolocation skipped: logger stopping")
            return
        if len(self._enrich_tasks) >= self._max_pending_enrichment:
            self._mark_geo_dropped(hit, GEO_BACKPRESSURE_NOTE)
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            self._mark_geo_dropped(hit, "Geolocation skipped: no running loop")
            return
        task = asyncio.create_task(self._enrich(hit))
        self._enrich_tasks.add(task)
        task.add_done_callback(self._on_enrich_done)
        with self._lock:
            self._stats["enrichment_scheduled"] += 1

    def _on_enrich_done(self, task: asyncio.Task) -> None:
        self._enrich_tasks.discard(task)
        if task.cancelled():
            return
        try:
            exc = task.exception()
        except asyncio.CancelledError:
            return
        if exc is not None:
            logger.debug(f"IP logger enrichment failed: {type(exc).__name__}")
        with self._lock:
            self._stats["enrichment_completed"] += 1

    async def _enrich(self, hit: dict[str, Any]) -> None:
        try:
            geo = await asyncio.wait_for(
                self._geo.lookup(hit["ip"]), timeout=self._geo_timeout
            )
        except Exception as exc:
            geo = {"status": "ERROR", "note": str(exc)[:200]}
        if not isinstance(geo, dict):
            geo = {}

        updates: dict[str, Any] = {
            "location": ", ".join(
                str(geo[key]) for key in ("city", "region", "country") if geo.get(key)
            ),
            "lat": _as_float(geo.get("lat", geo.get("latitude"))),
            "lng": _as_float(geo.get("lon", geo.get("longitude"))),
            "isp": geo.get("isp", ""),
            "asn": geo.get("asn", ""),
            "geo_status": geo.get("status", ""),
        }
        if geo.get("note"):
            updates["geo_note"] = str(geo["note"])[:200]
        with self._lock:
            hit.update(updates)
        self._notify(hit)

    def _notify(self, hit: dict[str, Any]) -> None:
        callback = self._on_hit
        if callback is None:
            return
        try:
            result = callback(dict(hit))
        except Exception:
            logger.exception("IP logger hit callback failed")
            return
        if inspect.isawaitable(result):
            task = asyncio.create_task(result)
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
