import asyncio
import html
import json
import math
import re
from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger
from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings

from src.modules.wifi_map import WORLD_BBOX
from src.modules.wigle_db import WigleDb, normalize_mac
from src.ui.output_formatter import render

RESOURCES_DIR = Path(__file__).resolve().parents[2] / "resources"

if TYPE_CHECKING:
    from PySide6.QtWidgets import QMainWindow

    from src.modules.wifi_map import WifiMap


VIEWPORT_LIMIT = 3000
SSID_LIMIT = 500
# QtWebEngine rejects ``setHtml`` pages above roughly 2 MB.  Only a small
# starter set is embedded in the page; the full marker list is sent over
# QWebChannel once the page (and its channel) is ready.
INITIAL_MARKERS = 300
TRIANGULATION_RADIUS_M = 20.0
METERS_PER_DEGREE = 111_320.0
MAC_RE_ANY = re.compile(r"^(?:[0-9a-f]{12}|(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2})$", re.I)


class ViewportBridge(QObject):
    """Bridge between Leaflet's ``moveend`` events and the controller."""

    viewportRequested = Signal(str)  # noqa: N815
    hotspotsUpdated = Signal(str)  # noqa: N815
    markersRequested = Signal()  # noqa: N815

    @Slot(str)
    def requestViewport(self, bounds):  # noqa: N802
        self.viewportRequested.emit(bounds)

    @Slot()
    def requestMarkers(self):  # noqa: N802
        self.markersRequested.emit()


LEAFLET_HTML = """<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="stylesheet" href="{leaflet_css}" />
<link rel="stylesheet" href="{cluster_css}" />
<link rel="stylesheet" href="{cluster_default_css}" />
<script src="{leaflet_js}"></script>
<script src="{cluster_js}"></script>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<style>
  html, body {{ margin: 0; padding: 0; height: 100%; background: {bg}; }}
  #mapWrap {{
    position: relative; border-radius: {radius}; overflow: hidden;
    width: 100%; height: 100vh;
  }}
  #map {{ width: 100%; height: 100%; }}
  #mapStatus {{
    position: absolute; inset: 0; display: flex; align-items: center;
    justify-content: center; padding: 24px; text-align: center;
    color: #555; font: 13px sans-serif; pointer-events: none;
  }}
  .wifi-popup-list {{ padding-right: 4px; }}
  .wifi-popup-item {{ padding: 5px 0; border-top: 1px solid rgba(0,0,0,.12); }}
  .wifi-popup-item:first-child {{ border-top: 0; }}
  .wifi-popup-list hr {{
    border: 0; border-top: 1px solid rgba(0,0,0,.15); margin: 4px 0;
  }}
</style>
</head>
<body>
<div id="mapWrap"><div id="map"></div><div id="mapStatus">Loading map…</div></div>
<script>
(function () {{
  var status = document.getElementById('mapStatus');
  function fail(message) {{
    if (status) {{ status.textContent = message; status.style.display = 'flex'; }}
  }}
  window.onerror = function (message) {{ fail('Map error: ' + message); }};
  if (typeof L === 'undefined') {{
    fail('Map library failed to load. Reinstall SkyFall ' +
         'so resources/leaflet is present.');
    return;
  }}

  var map = L.map('map', {{ zoomControl: true }}).setView([{lat}, {lng}], {zoom});
  L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap'
  }}).addTo(map);
  var layer = typeof L.markerClusterGroup === 'function'
    ? L.markerClusterGroup({{
        maxClusterRadius: 50,
        spiderfyOnMaxZoom: false,
        zoomToBoundsOnClick: false,
        showCoverageOnHover: false,
        chunkedLoading: true
      }})
    : L.layerGroup();
  layer.addTo(map);

  function setHotspots(points) {{
    layer.clearLayers();
    (points || []).forEach(function (h) {{
      var marker = L.marker([h.lat, h.lng]);
      marker.wifi = h;
      marker.bindPopup(h.popup || '', {{ maxWidth: 420, maxHeight: 480 }});
      marker.addTo(layer);
    }});
    if (status) {{ status.style.display = 'none'; }}
  }}
  window.setHotspots = setHotspots;
  var initial = {hotspots};
  if (initial && initial.length) {{ setHotspots(initial); }}

  if (typeof layer.on === 'function') {{
    layer.on('clusterclick', function (e) {{
      if (e.originalEvent) {{ e.originalEvent.stopPropagation(); }}
      var markers = e.layer.getAllChildMarkers();
      var html = markers.map(function (m) {{
        if (!m.wifi) {{ return ''; }}
        return m.wifi.popup || m.wifi.summary || '';
      }}).join('<hr>');
      L.popup({{ maxWidth: 460, maxHeight: 480, autoPan: true }})
        .setLatLng(e.layer.getLatLng())
        .setContent('<div class="wifi-popup-list">' + html + '</div>')
        .openOn(map);
    }});
  }}

  function refreshSize() {{
    try {{ map.invalidateSize(); }} catch (e) {{ /* map not ready yet */ }}
  }}
  window.addEventListener('resize', refreshSize);
  if (window.ResizeObserver) {{
    new ResizeObserver(refreshSize).observe(document.getElementById('map'));
  }}
  setTimeout(refreshSize, 100);
  setTimeout(refreshSize, 600);
  map.whenReady(function () {{
    refreshSize();
    if (status) {{ status.style.display = 'none'; }}
  }});

  var bounds = {bounds};
  var ignoreMovesUntil = 0;
  if ({fit} && bounds.length >= 2) {{
    ignoreMovesUntil = Date.now() + 1500;
    map.fitBounds(bounds, {{ padding: [20, 20], maxZoom: 15 }});
  }}

  function requestViewport() {{
    if (!window.wifiBridge) {{ return; }}
    var b = map.getBounds();
    window.wifiBridge.requestViewport(JSON.stringify([
      b.getSouth(), b.getNorth(), b.getWest(), b.getEast()
    ]));
  }}
  var viewportTimer = null;
  map.on('moveend zoomend', function () {{
    if (Date.now() < ignoreMovesUntil) {{ return; }}
    if (viewportTimer) {{ clearTimeout(viewportTimer); }}
    viewportTimer = setTimeout(requestViewport, 250);
  }});

  if (typeof QWebChannel === 'function') {{
    try {{
      new QWebChannel(qt.webChannelTransport, function (channel) {{
        window.wifiBridge = channel.objects.wifiBridge;
        window.wifiBridge.hotspotsUpdated.connect(function (raw) {{
          setHotspots(JSON.parse(raw));
        }});
        window.wifiBridge.requestMarkers();
      }});
    }} catch (e) {{ fail('Map channel error: ' + e); }}
  }}
}})();
</script>
</body>
</html>"""


class WifiMapController:
    def __init__(
        self, ui: "QMainWindow", wifi: "WifiMap", wigle: WigleDb | None = None
    ):
        logger.debug("Init: WifiMapController")
        self.ui = ui
        self.wifi = wifi
        self.wigle = wigle
        self._world_data: dict | None = None
        self._bridge: ViewportBridge | None = None
        self._web_channel: QWebChannel | None = None
        self._viewport_token = 0
        self._viewport_task = None
        self._last_bounds: tuple[float, float, float, float] | None = None
        self._pending_hotspots: list = []
        self._pending_markers: list = []
        self._search_mode = False

    # ── Formatting helpers ────────────────────────────────────────

    @staticmethod
    def _clip(text, width: int) -> str:
        text = str(text)
        if len(text) <= width:
            return text
        return text[: width - 1] + "…"

    @classmethod
    def _table(cls, headers, rows, widths) -> list[str]:
        def fmt(cells):
            return "  ".join(
                cls._clip(cell, w).ljust(w) for cell, w in zip(cells, widths)
            )

        lines = [fmt(headers), "  ".join("─" * w for w in widths)]
        lines.extend(fmt(row) for row in rows)
        return lines

    @staticmethod
    def _password_label(hotspot: dict) -> str:
        if hotspot.get("password"):
            return hotspot["password"]
        if hotspot.get("has_password"):
            return "not published"
        return "open (no password)"

    @classmethod
    def _location(cls, hotspot: dict) -> str:
        place = ", ".join(p for p in (hotspot.get("city"), hotspot.get("country")) if p)
        if place:
            return place
        if hotspot.get("location"):
            return str(hotspot["location"])
        return f"{hotspot['lat']:.5f}, {hotspot['lng']:.5f}"

    @classmethod
    def _location_with_coords(cls, hotspot: dict) -> str:
        return f"{cls._location(hotspot)} ({hotspot['lat']:.5f}, {hotspot['lng']:.5f})"

    # ── Map popups ────────────────────────────────────────────────

    @classmethod
    def _detail_rows(cls, hotspot: dict, title: str | None = None) -> list[str]:
        """Full popup body for one observation."""
        ssid = html.escape(hotspot.get("ssid") or "(hidden)")
        security = html.escape(str(hotspot.get("security") or "unknown"))
        rows = [f"<b>{title or ssid}</b>", f"Security: {security}"]

        password = hotspot.get("password")
        if password:
            rows.append(f"Password: <b>{html.escape(str(password))}</b>")
        elif hotspot.get("has_password"):
            rows.append("Password: not published")
        else:
            rows.append("Password: open network")

        rows.append(html.escape(cls._location(hotspot)))
        if hotspot.get("user_name"):
            rows.append(f"Added by: {html.escape(str(hotspot['user_name']))}")
        if hotspot.get("last_seen"):
            rows.append(f"Last seen: {html.escape(str(hotspot['last_seen']))}")
        if hotspot.get("vendor"):
            rows.append(f"Vendor: {html.escape(str(hotspot['vendor']))}")
        if hotspot.get("bssid"):
            rows.append(f"BSSID: {html.escape(str(hotspot['bssid']))}")
        if hotspot.get("rssi") is not None:
            rows.append(f"RSSI: {html.escape(str(hotspot['rssi']))}")
        rows.append(f"{hotspot['lat']:.5f}, {hotspot['lng']:.5f}")
        return rows

    def _popup(self, hotspot: dict) -> str:
        members = hotspot.get("members")
        if members and len(members) > 1:
            return self._group_popup(hotspot, members)
        return "<br>".join(self._detail_rows(hotspot))

    @staticmethod
    def _group_title(members: list) -> str:
        ssids = sorted({str(m.get("ssid") or "") for m in members if m.get("ssid")})
        if len(ssids) == 1:
            return html.escape(ssids[0])
        if len(ssids) > 1:
            return f"{len(ssids)} networks"
        return "(hidden networks)"

    def _group_popup(self, hotspot: dict, members: list) -> str:
        header = "<br>".join(
            [
                f"<b>{self._group_title(members)}</b> — {len(members)} observations",
                f"Triangulated: {hotspot['lat']:.5f}, {hotspot['lng']:.5f}",
                f"Location: {html.escape(self._location(hotspot))}",
            ]
        )
        items = []
        for index, member in enumerate(members, 1):
            ssid = html.escape(member.get("ssid") or "(hidden)")
            items.append(
                '<div class="wifi-popup-item">'
                + "<br>".join(self._detail_rows(member, f"{index}. {ssid}"))
                + "</div>"
            )
        return header + '<div class="wifi-popup-list">' + "".join(items) + "</div>"

    def _marker_summary(self, hotspot: dict) -> str:
        members = hotspot.get("members") or [hotspot]
        count = len(members)
        suffix = f" — {count} observations" if count > 1 else ""
        return (
            f"<b>{self._group_title(members)}</b>{suffix}<br>"
            f"{html.escape(self._location_with_coords(hotspot))}"
        )

    # ── Report ────────────────────────────────────────────────────

    @staticmethod
    def _seen(hotspot: dict) -> str:
        return str(hotspot.get("last_seen") or "")[:10] or "—"

    @staticmethod
    def _coords(hotspot: dict) -> str:
        return f"{hotspot['lat']:.5f},{hotspot['lng']:.5f}"

    @staticmethod
    def _sort_key(hotspot: dict):
        return (hotspot.get("city") or "", hotspot.get("ssid") or "")

    def _report(self, data: dict) -> str:
        hotspots = data.get("hotspots", [])
        south, north, west, east = data["bbox"]
        open_count = sum(1 for h in hotspots if not h.get("has_password"))
        secured = len(hotspots) - open_count
        published = [h for h in hotspots if h.get("password")]
        others = [h for h in hotspots if not h.get("password")]

        published.sort(key=self._sort_key)
        others.sort(key=self._sort_key)

        public_web = data.get("public_web", 0)
        out = [
            f"{data.get('query')} — Public Wi-Fi hotspots",
            "─" * 60,
            f"  Location   {data.get('location')}",
            f"  Bounds     lat {south:.4f}..{north:.4f}  ·  lng {west:.4f}..{east:.4f}",
            f"  Total      {len(hotspots)}   open {open_count}  ·  secured {secured}",
            f"  Passwords  {len(published)} of {public_web} public hotspots",
        ]
        if data.get("api_error"):
            out.append(f"  API        unavailable: {data['api_error']}")
        if data.get("total_available"):
            out.append(
                f"  Sample     {len(hotspots):,} of "
                f"{data['total_available']:,} hotspots worldwide"
            )
        if data.get("custom_total"):
            out.append(f"  Custom DB  {data['custom_total']} WiGLE hotspots")
        out.append("")

        if published:
            out.append(f"Shared passwords ({len(published)})")
            rows = [
                (
                    h.get("ssid") or "(hidden)",
                    h.get("security") or "unknown",
                    h.get("password") or "",
                    self._seen(h),
                    self._location(h),
                    self._coords(h),
                    h.get("bssid") or h.get("mac") or "unknown",
                    h.get("vendor") or "unknown",
                )
                for h in published
            ]
            out += self._table(
                [
                    "SSID",
                    "SECURITY",
                    "PASSWORD",
                    "LAST SEEN",
                    "LOCATION",
                    "COORDS",
                    "MAC",
                    "VENDOR",
                ],
                rows,
                [24, 9, 14, 10, 22, 18, 32, 64],
            )
            out.append("")

        out.append(f"Other hotspots ({len(others)})")
        rows = [
            (
                h.get("ssid") or "(hidden)",
                h.get("security") or "unknown",
                "open" if not h.get("has_password") else "locked",
                self._seen(h),
                self._location(h),
                self._coords(h),
                h.get("bssid") or h.get("mac") or "unknown",
                h.get("vendor") or "unknown",
            )
            for h in others
        ]
        out += self._table(
            [
                "SSID",
                "SECURITY",
                "ACCESS",
                "LAST SEEN",
                "LOCATION",
                "COORDS",
                "MAC",
                "VENDOR",
            ],
            rows,
            [24, 9, 7, 10, 22, 18, 32, 64],
        )
        return "\n".join(out)

    # ── Helpers ───────────────────────────────────────────────────

    @staticmethod
    def _dedupe(hotspots: list) -> list:
        seen = set()
        result = []
        for h in hotspots:
            key = h.get("id") or (
                h.get("bssid"),
                h.get("ssid"),
                h.get("lat"),
                h.get("lng"),
            )
            if key in seen:
                continue
            seen.add(key)
            result.append(h)
        return result

    def _open_only(self) -> bool:
        checkbox = getattr(self.ui, "wifiOpenOnlyCheckBox", None)
        return bool(checkbox and checkbox.isChecked())

    def _filter_hotspots(self, hotspots: list) -> list:
        if not self._open_only():
            return list(hotspots)
        return [h for h in hotspots if not h.get("has_password")]

    @staticmethod
    def _bounds_of(hotspots: list):
        if not hotspots:
            return WORLD_BBOX
        lats = [h["lat"] for h in hotspots]
        lngs = [h["lng"] for h in hotspots]
        return min(lats), max(lats), min(lngs), max(lngs)

    @staticmethod
    def _distance_m(lat1, lng1, lat2, lng2) -> float:
        dlat = (lat2 - lat1) * METERS_PER_DEGREE
        dlng = (
            (lng2 - lng1)
            * METERS_PER_DEGREE
            * math.cos(math.radians((lat1 + lat2) / 2))
        )
        return math.hypot(dlat, dlng)

    @staticmethod
    def _rssi_weight(hotspot: dict) -> float:
        try:
            rssi = float(hotspot.get("rssi"))
        except (TypeError, ValueError):
            return 1.0
        # Stronger observations pull the estimate towards their position.
        return max(0.01, 10 ** ((rssi + 100) / 20))

    @classmethod
    def _triangulate(cls, hotspots: list, radius_m: float = TRIANGULATION_RADIUS_M):
        """Merge observations within ``radius_m`` into one weighted marker.

        The position is a signal-strength weighted centroid (RSSI when the
        source provides it), so several observations of the same router are
        drawn as one circle instead of a fan of almost identical markers.
        """
        if len(hotspots) < 2:
            return list(hotspots)

        step_lat = radius_m / METERS_PER_DEGREE
        clusters = []
        grid = {}

        for hotspot in hotspots:
            lat, lng = hotspot["lat"], hotspot["lng"]
            step_lng = step_lat / max(math.cos(math.radians(lat)), 0.01)
            cell = (math.floor(lat / step_lat), math.floor(lng / step_lng))
            match = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for index in grid.get((cell[0] + dx, cell[1] + dy), ()):
                        cluster = clusters[index]
                        if (
                            cls._distance_m(lat, lng, cluster["lat"], cluster["lng"])
                            <= radius_m
                        ):
                            match = cluster
                            break
                    if match is not None:
                        break
                if match is not None:
                    break

            weight = cls._rssi_weight(hotspot)
            if match is None:
                cluster = {
                    "lat": lat,
                    "lng": lng,
                    "weight": weight,
                    "items": [hotspot],
                }
                clusters.append(cluster)
                grid.setdefault(cell, []).append(len(clusters) - 1)
            else:
                total = match["weight"] + weight
                match["lat"] = (match["lat"] * match["weight"] + lat * weight) / total
                match["lng"] = (match["lng"] * match["weight"] + lng * weight) / total
                match["weight"] = total
                match["items"].append(hotspot)

        result = []
        for cluster in clusters:
            members = cluster["items"]
            if len(members) == 1:
                result.append(members[0])
                continue
            display = dict(members[0])
            display["lat"] = cluster["lat"]
            display["lng"] = cluster["lng"]
            display["count"] = len(members)
            display["members"] = members
            display["id"] = (
                f"tri:{cluster['lat']:.5f}:{cluster['lng']:.5f}:{len(members)}"
            )
            result.append(display)
        return result

    async def _resolve_custom_locations(self, hotspots: list) -> None:
        """Fill city/country for custom WiGLE rows that only have coordinates."""
        if self.wigle is None:
            return
        pending = [
            h
            for h in hotspots
            if h.get("source") == "custom" and not (h.get("city") or h.get("country"))
        ]
        if not pending:
            return
        try:
            await asyncio.to_thread(self.wigle.resolve_locations, pending)
        except Exception as e:
            logger.debug(f"WiGLE location lookup failed: {e}")

    def _ensure_bridge(self, map_view) -> None:
        if self._bridge is None:
            self._bridge = ViewportBridge()
            self._bridge.viewportRequested.connect(self._on_viewport_request)
            self._bridge.markersRequested.connect(self._on_markers_requested)

        # The map is a local HTML page, so Qt has to allow remote OSM tiles.
        settings = getattr(map_view, "settings", None)
        if callable(settings):
            web_settings = settings()
            for attribute in (
                QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,
                QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,
            ):
                web_settings.setAttribute(attribute, True)

        page = getattr(map_view, "page", None)
        if not callable(page):
            return
        page = page()
        if page is None or getattr(page, "webChannel", None) is None:
            return
        if self._web_channel is None:
            self._web_channel = QWebChannel(page)
            self._web_channel.registerObject("wifiBridge", self._bridge)
            page.setWebChannel(self._web_channel)

    # ── Viewport loading ──────────────────────────────────────────

    def _on_viewport_request(self, raw: str) -> None:
        try:
            bounds = tuple(float(v) for v in json.loads(raw))
            if len(bounds) != 4:
                return
        except (TypeError, ValueError):
            return
        south, north, west, east = bounds
        if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
            return

        self._last_bounds = bounds
        if self._search_mode:
            # A focused SSID/MAC search must not be replaced by nearby
            # networks when the user pans the map.
            return
        self._schedule_viewport()

    def _schedule_viewport(self) -> None:
        if self._last_bounds is None or self._search_mode:
            return
        self._viewport_token += 1
        coroutine = self._load_viewport(self._last_bounds, self._viewport_token)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            coroutine.close()
            logger.debug("No asyncio loop available for the map viewport")
            return
        self._viewport_task = loop.create_task(coroutine)

    async def _load_viewport(self, bounds, token: int) -> None:
        if self._search_mode:
            return
        south, north, west, east = bounds
        # At world scale a bbox query returns an arbitrary id range; use the
        # spread-out global sample there instead.
        if north - south >= 60 or east - west >= 180:
            data = await self.wifi.search_world_async(limit=VIEWPORT_LIMIT)
        else:
            data = await self.wifi.search_bbox_async(bounds, limit=VIEWPORT_LIMIT)

        custom = (
            await asyncio.to_thread(self.wigle.in_bbox, bounds, VIEWPORT_LIMIT)
            if self.wigle is not None
            else []
        )
        hotspots = self._filter_hotspots(
            self._dedupe(custom + data.get("hotspots", []))
        )
        custom = self._filter_hotspots(custom)

        if token != self._viewport_token:
            return
        self._send_markers(hotspots)
        if custom:
            asyncio.create_task(self._resolve_viewport_locations(custom, token))

    async def _resolve_viewport_locations(self, hotspots: list, token: int) -> None:
        """Resolve locations without delaying the marker update."""
        if self.wigle is None:
            return
        try:
            resolved = await asyncio.to_thread(self.wigle.resolve_locations, hotspots)
        except Exception as e:
            logger.debug(f"WiGLE location lookup failed: {e}")
            return
        if resolved and token == self._viewport_token:
            self._send_markers(self._pending_hotspots)

    def _send_markers(self, hotspots: list) -> None:
        self._pending_hotspots = list(hotspots)
        display = self._triangulate(hotspots)
        markers = [
            {
                "lat": h["lat"],
                "lng": h["lng"],
                "popup": self._popup(h),
                "summary": self._marker_summary(h),
            }
            for h in display
        ]
        self._pending_markers = markers
        if self._bridge is None:
            return
        self._bridge.hotspotsUpdated.emit(json.dumps(markers))

    def _on_markers_requested(self) -> None:
        """Send the current marker set after the Leaflet page has loaded."""
        self._send_markers(self._pending_hotspots)

    def custom_db_changed(self) -> None:
        """Forget cached custom rows when the settings path changes."""
        self._schedule_viewport()

    # ── Map rendering ─────────────────────────────────────────────

    def _render_map(self, data: dict, hotspots: list, world: bool = False) -> None:
        map_view = getattr(self.ui, "wifiMapView", None)
        if map_view is None:
            return
        self._ensure_bridge(map_view)

        display = self._triangulate(hotspots)
        markers = [
            {
                "lat": h["lat"],
                "lng": h["lng"],
                "popup": self._popup(h),
                "summary": self._marker_summary(h),
            }
            for h in display
        ]
        south, north, west, east = data.get("bbox", (0, 0, 0, 0))
        bounds = [[south, west], [north, east]]

        from src.ui.theme import dialog_palette

        leaflet_dir = RESOURCES_DIR / "leaflet"
        if (leaflet_dir / "leaflet.js").is_file():
            leaflet = "leaflet/"
            cluster = "leaflet/"
        else:
            # A source checkout or a stripped install may not have the
            # vendored assets; fall back to the CDN instead of a blank map.
            leaflet = "https://unpkg.com/leaflet@1.9.4/dist/"
            cluster = "https://unpkg.com/leaflet.markercluster@1.5.3/dist/"

        pal = dialog_palette()
        page = LEAFLET_HTML.format(
            lat=data.get("lat", (south + north) / 2) if not world else 20.0,
            lng=data.get("lng", (west + east) / 2) if not world else 0.0,
            zoom=2 if world else 12,
            fit="false" if world else "true",
            hotspots=json.dumps(markers[:INITIAL_MARKERS]),
            bounds=json.dumps(bounds),
            bg=pal["bg"],
            radius=pal["radius"],
            leaflet_css=f"{leaflet}leaflet.css",
            leaflet_js=f"{leaflet}leaflet.js",
            cluster_css=f"{cluster}MarkerCluster.css",
            cluster_default_css=f"{cluster}MarkerCluster.Default.css",
            cluster_js=f"{cluster}leaflet.markercluster.js",
        )
        self._pending_hotspots = list(hotspots)
        self._pending_markers = markers
        map_view.setHtml(page, QUrl.fromLocalFile(str(RESOURCES_DIR) + "/"))
        map_view.show()

    def _with_world_hotspots(self, hotspots: list) -> list:
        """Keep the worldwide layer visible when a city search is shown."""
        world = (self._world_data or {}).get("hotspots", [])
        return self._filter_hotspots(self._dedupe(hotspots + world))

    # ── Entry point ───────────────────────────────────────────────

    async def show_world(self, message: str | None = None, force: bool = False) -> None:
        """Load and render hotspots from all countries on the map."""
        widget = getattr(self.ui, "wifiDebug", None)
        self._search_mode = False

        if self._world_data is not None and not force:
            source = dict(self._world_data)
            hotspots = self._filter_hotspots(source.get("hotspots", []))
            data = dict(source)
            data["hotspots"] = hotspots
            data["total"] = len(hotspots)
            data["custom_total"] = sum(
                1 for h in hotspots if h.get("source") == "custom"
            )
            if widget is not None:
                widget.setPlainText(self._report(data))
            self._render_map(data, hotspots, world=True)
            return

        if widget is not None:
            widget.setPlainText(
                message or "Loading public Wi-Fi hotspots from all countries..."
            )
        data = await self.wifi.search_world_async()
        api_error = data.get("error")

        custom = (
            await asyncio.to_thread(self.wigle.in_bbox, WORLD_BBOX, VIEWPORT_LIMIT)
            if self.wigle is not None
            else []
        )
        all_hotspots = self._dedupe(custom + data.get("hotspots", []))
        await self._resolve_custom_locations(custom)

        if api_error and not all_hotspots:
            if widget is not None:
                widget.setPlainText(render(data, "Public Wi-Fi hotspots"))
            self._render_map(
                {"bbox": WORLD_BBOX, "lat": 20.0, "lng": 0.0},
                [],
                world=True,
            )
            return

        data = (
            dict(data)
            if not api_error
            else {
                "query": "Worldwide",
                "location": "Worldwide",
                "lat": 20.0,
                "lng": 0.0,
                "bbox": WORLD_BBOX,
                "public_web": 0,
                "passwords": 0,
            }
        )
        data.update(
            {
                "hotspots": all_hotspots,
                "total": len(all_hotspots),
                "custom_total": len(custom),
            }
        )
        if api_error:
            # The local WiGLE database is still useful when the public API is
            # unavailable, so keep showing it and note the failure.
            data["api_error"] = str(api_error)
        self._world_data = data

        # Keep the unfiltered rows cached so toggling "Open only" can show
        # them again without another API request.
        hotspots = self._filter_hotspots(all_hotspots)
        display = dict(data)
        display.update(
            {
                "hotspots": hotspots,
                "total": len(hotspots),
                "custom_total": sum(1 for h in hotspots if h.get("source") == "custom"),
            }
        )
        if widget is not None:
            widget.setPlainText(self._report(display))
        self._render_map(display, hotspots, world=True)

    @staticmethod
    def _parse_query(raw: str):
        text = raw.strip()
        lower = text.lower()
        for prefix in ("ssid:", "essid:"):
            if lower.startswith(prefix):
                return "ssid", text[len(prefix) :].strip()
        for prefix in ("bssid:", "mac:"):
            if lower.startswith(prefix):
                return "bssid", text[len(prefix) :].strip()
        if MAC_RE_ANY.fullmatch(text):
            return "bssid", text
        return "geo", text

    async def _search_ssid(self, ssid: str, widget, fallback: bool = False) -> None:
        label = f"SSID '{ssid}'"
        if fallback:
            label += " (location not found, treated as SSID)"
        widget.setPlainText(f"Searching hotspots with {label}...")
        api_data = await self.wifi.search_by_ssid_async(ssid, limit=SSID_LIMIT)
        custom = (
            await asyncio.to_thread(self.wigle.by_ssid, ssid, SSID_LIMIT)
            if self.wigle
            else []
        )
        hotspots = self._filter_hotspots(
            self._dedupe(custom + api_data.get("hotspots", []))
        )
        custom = self._filter_hotspots(custom)
        await self._resolve_custom_locations(custom)

        if not hotspots:
            if api_data.get("error") and not fallback:
                widget.setPlainText(render(api_data, "Public Wi-Fi hotspots"))
            elif self._open_only():
                widget.setPlainText(
                    f"No open hotspots found for {label}. "
                    "Uncheck 'Open only' to include secured networks."
                )
            else:
                widget.setPlainText(f"No hotspots found for {label}.")
            return

        data = dict(api_data) if not api_data.get("error") else {}
        bbox = data.get("bbox") if api_data.get("hotspots") else None
        data.update(
            {
                "query": ssid,
                "location": f"SSID contains '{ssid}'",
                "lat": data.get("lat") or hotspots[0]["lat"],
                "lng": data.get("lng") or hotspots[0]["lng"],
                "bbox": bbox or self._bounds_of(hotspots),
                "total": len(hotspots),
                "custom_total": len(custom),
                "hotspots": hotspots,
            }
        )
        self._search_mode = True
        widget.setPlainText(self._report(data))
        self._render_map(data, hotspots)

    async def _search_bssid(self, value: str, widget) -> None:
        mac = normalize_mac(value)
        found = (
            await asyncio.to_thread(self.wigle.by_bssid, mac, SSID_LIMIT)
            if self.wigle
            else []
        )
        custom = self._filter_hotspots(found)
        if not custom:
            if found and self._open_only():
                widget.setPlainText(
                    f"No open hotspots found for MAC {mac}. "
                    "Uncheck 'Open only' to include secured networks."
                )
            else:
                widget.setPlainText(
                    f"No hotspots found for MAC {mac}.\n"
                    "Set a WiGLE database in Settings → CUSTOM DB to search by MAC."
                )
            return
        await self._resolve_custom_locations(custom)

        data = {
            "query": mac,
            "location": f"MAC {mac}",
            "lat": custom[0]["lat"],
            "lng": custom[0]["lng"],
            "bbox": self._bounds_of(custom),
            "total": len(custom),
            "public_web": 0,
            "passwords": 0,
            "custom_total": len(custom),
            "hotspots": custom,
        }
        self._search_mode = True
        widget.setPlainText(self._report(data))
        self._render_map(data, custom)

    async def search(self) -> None:
        widget = getattr(self.ui, "wifiDebug", None)
        if widget is None:
            return

        query = self.ui.wifiCityEdit.text().strip()
        if not query or query.lower() in {"world", "worldwide", "all", "все"}:
            await self.show_world(
                "Showing worldwide hotspots. Enter a city, SSID or MAC address."
            )
            return

        kind, value = self._parse_query(query)
        if not value:
            widget.setPlainText("Enter a city, SSID or MAC address.")
            return
        if kind == "bssid":
            await self._search_bssid(value, widget)
            return
        if kind == "ssid":
            await self._search_ssid(value, widget)
            return

        widget.setPlainText(f"Searching public Wi-Fi hotspots in {query}...")
        data = await self.wifi.search_async(query)

        if data.get("error"):
            await self._search_ssid(query, widget, fallback=True)
            return

        custom = (
            await asyncio.to_thread(self.wigle.in_bbox, data["bbox"], VIEWPORT_LIMIT)
            if self.wigle is not None
            else []
        )
        hotspots = self._filter_hotspots(
            self._dedupe(data.get("hotspots", []) + custom)
        )
        custom = self._filter_hotspots(custom)
        await self._resolve_custom_locations(custom)
        report_data = dict(data)
        report_data.update({"hotspots": hotspots, "total": len(hotspots)})
        if custom:
            report_data["custom_total"] = len(custom)
        self._search_mode = False
        widget.setPlainText(self._report(report_data))
        self._render_map(report_data, self._with_world_hotspots(hotspots))
