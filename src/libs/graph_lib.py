import base64
import copy
import json
import math
import os
import re
import sys
import urllib.parse
import uuid
from pathlib import Path

import networkx as nx
from PySide6.QtCore import (
    QEvent,
    QLineF,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QColorDialog,
    QComboBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.modules.entity_resolution import (
    DEFAULT_CONFIG,
    DuplicateGroup,
    EntityRecord,
    find_duplicate_groups_from_graph,
    merge_record_group,
)

ENTITY_TYPES = [
    ("Person", "#4ecdc4", "\U0001f464"),
    ("Domain", "#45b7d1", "\U0001f310"),
    ("IP", "#f9ca24", "\U0001f4e1"),
    ("Email", "#6c5ce7", "\u2709\ufe0f"),
    ("Phone", "#fd79a8", "\U0001f4f1"),
    ("MAC", "#d35400", "\U0001f50c"),
    ("Username", "#00b894", "@"),
    ("Crypto", "#f39c12", "\u20bf"),
    ("Organization", "#e17055", "\U0001f3e2"),
    ("Passport", "#e84393", "\U0001f4c4"),
    ("Photo", "#a29bfe", "\U0001f5bc\ufe0f"),
    ("Geolocation", "#55efc4", "\U0001f4cd"),
    ("URL", "#0984e3", "\U0001f517"),
    ("ASN", "#00cec9", "\U0001f6f0\ufe0f"),
    ("Netblock", "#e1b12c", "\U0001f9f1"),
    ("Port", "#74b9ff", "\U0001f6aa"),
    ("Service", "#8e44ad", "\U0001f6e0\ufe0f"),
    ("Certificate", "#fdcb6e", "\U0001f4dc"),
    ("Hash", "#b2bec3", "#\ufe0f\u20e3"),
    ("SocialMedia", "#ff7675", "\U0001f4ac"),
    ("Device", "#6ab04c", "\U0001f4bb"),
    ("Event", "#f0932b", "\U0001f4c5"),
    ("Document", "#d63031", "\U0001f4c1"),
    ("Vehicle", "#40739e", "\U0001f697"),
    ("Malware", "#c23616", "\U0001f9a0"),
    ("Nameserver", "#0097e6", "\U0001f5c4\ufe0f"),
    ("Phrase", "#9c88ff", "\U0001f524"),
    ("Telegram Channel", "#229ed9", "\U0001f4e2"),
    ("Telegram Group", "#0088cc", "\U0001f465"),
    ("Telegram Profile", "#4a90e2", "\U0001f464"),
    ("Telegram Author", "#7b61ff", "\u270d\ufe0f"),
    ("Telegram Referral", "#00a884", "\U0001f517"),
    ("Telegram Photo", "#e67e22", "\U0001f5bc\ufe0f"),
    ("Telegram Video", "#e74c3c", "\U0001f3a5"),
    ("Telegram Circle", "#f39c12", "\U0001f4f9"),
    ("Telegram Raw Photo", "#d35400", "\U0001f4f7"),
    ("Telegram Sticker Set", "#a569bd", "\U0001f3a8"),
    ("Telegram Message Gap", "#7f8c8d", "\u22ef"),
    ("Custom", "#636e72", "\u2699\ufe0f"),
]

ENTITY_NAMES = [e[0] for e in ENTITY_TYPES]
ENTITY_COLORS = {e[0]: e[1] for e in ENTITY_TYPES}
ENTITY_SYMBOLS = {e[0]: e[2] for e in ENTITY_TYPES}

MEDIA_ENTITY_TYPES = {
    "Photo",
    "Document",
    "Telegram Photo",
    "Telegram Video",
    "Telegram Circle",
    "Telegram Raw Photo",
    "Telegram Sticker Set",
}
IDENTITY_ENTITY_TYPES = {
    "Person",
    "Username",
    "SocialMedia",
    "Telegram Profile",
    "Telegram Author",
}
TECHNICAL_ENTITY_TYPES = {
    "Domain",
    "IP",
    "MAC",
    "URL",
    "ASN",
    "Netblock",
    "Port",
    "Service",
    "Certificate",
    "Hash",
    "Device",
    "Malware",
    "Nameserver",
}
GROUP_ENTITY_TYPES = {"Organization", "Telegram Channel", "Telegram Group"}
DETAIL_ENTITY_TYPES = {
    "Email",
    "Phone",
    "Crypto",
    "Passport",
    "Event",
    "Vehicle",
    "Phrase",
    "Telegram Referral",
    "Telegram Message Gap",
    "Custom",
}

PORT_DIR = {
    "left": (-1, 0),
    "right": (1, 0),
    "top": (0, -1),
    "bottom": (0, 1),
}

RELATIONSHIP_TYPES = [
    "owns",
    "registered_at",
    "resolved_to",
    "member_of",
    "located_at",
    "communicates_with",
    "associated_with",
    "works_at",
    "created_by",
    "attends",
    "hosted_by",
    "linked_to",
    "related_to",
    "archived_at",
    "subdomain_of",
    "contains",
    "has_port",
    "runs",
    "serves",
    "secured_by",
    "issued_by",
    "issued_to",
    "signed_by",
    "registered_by",
    "aliases",
    "mentions",
    "participates_in",
    "assigned_to",
    "delegated_to",
    "redirects_to",
]

EDGE_STYLES = {
    "normal": {"label": "Normal", "width": 3, "pen_style": Qt.PenStyle.SolidLine},
    "dashed": {"label": "Dashed", "width": 3, "pen_style": Qt.PenStyle.DashLine},
    "bold": {"label": "Bold", "width": 6, "pen_style": Qt.PenStyle.SolidLine},
}

# The application renders its chrome in this bundled monospace face; the graph
# uses it too so cards do not fall back to an unrelated system font.
UI_FONT_FAMILY = "Iosevka Charon Mono"

ENTITY_DESCRIPTIONS = {
    "Person": "A human identity or named individual",
    "Domain": "A website or hostname",
    "IP": "An IP address",
    "Email": "An e-mail address",
    "Phone": "A phone number",
    "MAC": "A MAC / BSSID hardware address",
    "Username": "A handle or account name",
    "Crypto": "A wallet or blockchain address",
    "Organization": "A company, group or service",
    "Passport": "An identity document",
    "Photo": "An image or photo evidence",
    "Geolocation": "A location or coordinates",
    "URL": "A web address or link",
    "ASN": "An autonomous system number",
    "Netblock": "An IP network / CIDR range",
    "Port": "A network port and transport",
    "Service": "A network service or product",
    "Certificate": "A TLS/SSL certificate",
    "Hash": "A file hash or checksum",
    "SocialMedia": "A social media profile or account",
    "Device": "A host, device or endpoint",
    "Event": "An event, incident or meeting",
    "Document": "A document or file artefact",
    "Vehicle": "A vehicle or registration",
    "Malware": "Malicious software or an exploit",
    "Nameserver": "A DNS nameserver",
    "Phrase": "A free-form phrase or keyword",
    "Telegram Channel": "A Telegram broadcast channel",
    "Telegram Group": "A Telegram group or discussion chat",
    "Telegram Profile": "A Telegram account visible to this session",
    "Telegram Author": "A public post author signature",
    "Telegram Referral": "A Telegram bot referral link",
    "Telegram Photo": "A photo posted in a Telegram channel",
    "Telegram Video": "A video posted in a Telegram channel",
    "Telegram Circle": "A round video note posted in a Telegram channel",
    "Telegram Raw Photo": "An image document posted in a Telegram channel",
    "Telegram Sticker Set": "A sticker or custom emoji set used in a channel",
    "Telegram Message Gap": "A gap in observed message IDs, not proof of deletion",
    "Custom": "Anything that does not fit another type",
}


def _ui_font(size: int, bold: bool = False) -> QFont:
    font = QFont(UI_FONT_FAMILY, size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return font


_ENTITY_ALIASES = {
    "human": "Person",
    "individual": "Person",
    "name": "Person",
    "person": "Person",
    "hostname": "Domain",
    "website": "Domain",
    "url": "URL",
    "web": "Domain",
    "ipaddress": "IP",
    "ip_address": "IP",
    "ipv4": "IP",
    "ipv6": "IP",
    "mail": "Email",
    "e-mail": "Email",
    "telephone": "Phone",
    "number": "Phone",
    "msisdn": "Phone",
    "macaddress": "MAC",
    "mac_address": "MAC",
    "bssid": "MAC",
    "wifi": "MAC",
    "handle": "Username",
    "account": "Username",
    "nickname": "Username",
    "nick": "Username",
    "wallet": "Crypto",
    "bitcoin": "Crypto",
    "btc": "Crypto",
    "ethereum": "Crypto",
    "eth": "Crypto",
    "company": "Organization",
    "org": "Organization",
    "group": "Organization",
    "employer": "Organization",
    "image": "Photo",
    "picture": "Photo",
    "media": "Photo",
    "location": "Geolocation",
    "geo": "Geolocation",
    "address": "Geolocation",
    "coordinates": "Geolocation",
    "place": "Geolocation",
    "city": "Geolocation",
    "country": "Geolocation",
    "uri": "URL",
    "link": "URL",
    "hyperlink": "URL",
    "asn": "ASN",
    "as_number": "ASN",
    "autonomous_system": "ASN",
    "autonomoussystem": "ASN",
    "netblock": "Netblock",
    "cidr": "Netblock",
    "subnet": "Netblock",
    "network": "Netblock",
    "prefix": "Netblock",
    "port": "Port",
    "tcp_port": "Port",
    "udp_port": "Port",
    "service": "Service",
    "banner": "Service",
    "product": "Service",
    "certificate": "Certificate",
    "cert": "Certificate",
    "ssl_cert": "Certificate",
    "tls_cert": "Certificate",
    "x509": "Certificate",
    "hash": "Hash",
    "md5": "Hash",
    "sha1": "Hash",
    "sha256": "Hash",
    "checksum": "Hash",
    "fingerprint": "Hash",
    "social": "SocialMedia",
    "social_media": "SocialMedia",
    "socialmedia": "SocialMedia",
    "social_profile": "SocialMedia",
    "device": "Device",
    "endpoint": "Device",
    "iot": "Device",
    "router": "Device",
    "server": "Device",
    "event": "Event",
    "incident": "Event",
    "meeting": "Event",
    "document": "Document",
    "file": "Document",
    "doc": "Document",
    "attachment": "Document",
    "pdf": "Document",
    "passport": "Passport",
    "id_card": "Passport",
    "identity_document": "Passport",
    "vehicle": "Vehicle",
    "car": "Vehicle",
    "plate": "Vehicle",
    "license_plate": "Vehicle",
    "malware": "Malware",
    "exploit": "Malware",
    "virus": "Malware",
    "trojan": "Malware",
    "nameserver": "Nameserver",
    "name_server": "Nameserver",
    "dns_server": "Nameserver",
    "ns": "Nameserver",
    "phrase": "Phrase",
    "keyword": "Phrase",
    "text": "Phrase",
    "snippet": "Phrase",
    "quote": "Phrase",
    "other": "Custom",
    "unknown": "Custom",
    "note": "Custom",
}

_RELATIONSHIP_ALIASES = {
    "own": "owns",
    "owned": "owns",
    "owner": "owns",
    "has": "owns",
    "controls": "owns",
    "registered": "registered_at",
    "registered_on": "registered_at",
    "registration": "registered_at",
    "signup": "registered_at",
    "signed_up": "registered_at",
    "resolves": "resolved_to",
    "resolves_to": "resolved_to",
    "dns": "resolved_to",
    "points_to": "resolved_to",
    "hosted_on": "resolved_to",
    "member": "member_of",
    "belongs_to": "member_of",
    "part_of": "member_of",
    "affiliated_with": "member_of",
    "located": "located_at",
    "location": "located_at",
    "lives_in": "located_at",
    "resides_in": "located_at",
    "communicates": "communicates_with",
    "communicated_with": "communicates_with",
    "contacted": "communicates_with",
    "talked_to": "communicates_with",
    "messaged": "communicates_with",
    "associated": "associated_with",
    "linked": "associated_with",
    "connection": "associated_with",
    "connected_to": "associated_with",
    "uses": "associated_with",
    "employed_by": "works_at",
    "employee_of": "works_at",
    "works_for": "works_at",
    "created": "created_by",
    "creator": "created_by",
    "made_by": "created_by",
    "author": "created_by",
    "posted_by": "created_by",
    "attended": "attends",
    "participates_in": "attends",
    "provider": "hosted_by",
    "registrar": "hosted_by",
    "managed_by": "hosted_by",
    "link": "linked_to",
    "url": "linked_to",
    "same_as": "linked_to",
    "alias_of": "linked_to",
    "duplicate_of": "linked_to",
    "related": "related_to",
    "related_to": "related_to",
    "archived": "archived_at",
    "wayback": "archived_at",
    "snapshot_of": "archived_at",
    "subdomain": "subdomain_of",
    "child_domain": "subdomain_of",
    "child_of": "subdomain_of",
    "hosts": "contains",
    "has_child": "contains",
    "has_children": "contains",
    "port": "has_port",
    "open_port": "has_port",
    "listens_on": "has_port",
    "run": "runs",
    "running": "runs",
    "runs_on": "runs",
    "serve": "serves",
    "served_by": "serves",
    "service": "serves",
    "secure": "secured_by",
    "ssl": "secured_by",
    "tls": "secured_by",
    "certificate": "secured_by",
    "issuer": "issued_by",
    "issued": "issued_by",
    "subject": "issued_to",
    "issued_for": "issued_to",
    "signed": "signed_by",
    "signature": "signed_by",
    "registered_by": "registered_by",
    "registrant": "registered_by",
    "alias": "aliases",
    "same_identity": "aliases",
    "also_known_as": "aliases",
    "aka": "aliases",
    "mention": "mentions",
    "mentioned": "mentions",
    "mentioned_in": "mentions",
    "participates": "participates_in",
    "participant": "participates_in",
    "assigned": "assigned_to",
    "allocated_to": "assigned_to",
    "delegated": "delegated_to",
    "delegation": "delegated_to",
    "redirect": "redirects_to",
    "redirects": "redirects_to",
    "redirected_to": "redirects_to",
}


def normalize_entity_type(raw) -> str:
    """Resolve a free-form entity type to a canonical name.

    Returns ``""`` when the value cannot be mapped.
    """
    if raw is None:
        return ""
    key = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
    for name in ENTITY_NAMES:
        if name.lower() == key:
            return name
    return _ENTITY_ALIASES.get(key, "")


def normalize_relationship(raw) -> str:
    """Normalise a relationship label to the canonical vocabulary.

    Unknown values are kept (lower-cased, underscored) so domain-specific
    relations are still allowed.
    """
    if raw is None or str(raw).strip() == "":
        return "associated_with"
    key = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
    if key in RELATIONSHIP_TYPES:
        return key
    return _RELATIONSHIP_ALIASES.get(key, key)


def auto_ports(source, target) -> tuple[str, str]:
    """Pick sensible ports for an edge based on the nodes' relative position."""
    sp = source.scenePos()
    tp = target.scenePos()
    dx = (tp.x() + target._width / 2.0) - (sp.x() + source._width / 2.0)
    dy = (tp.y() + target._height / 2.0) - (sp.y() + source._height / 2.0)
    if abs(dx) >= abs(dy):
        return ("right", "left") if dx >= 0 else ("left", "right")
    return ("bottom", "top") if dy >= 0 else ("top", "bottom")


def build_edge_path(src, tgt, sdir, tdir):
    path = QPainterPath()
    path.moveTo(src)
    dist = QLineF(src, tgt).length()
    if dist <= 0:
        path.lineTo(tgt)
        return path

    straight = min(24.0, dist * 0.3)
    bend = min(max(dist * 0.25, 16.0), 80.0)
    bend = min(bend, max((dist - 2 * straight) * 0.5, 4.0))

    p1 = QPointF(src.x() + sdir.x() * straight, src.y() + sdir.y() * straight)
    p2 = QPointF(tgt.x() + tdir.x() * straight, tgt.y() + tdir.y() * straight)
    c1 = QPointF(p1.x() + sdir.x() * bend, p1.y() + sdir.y() * bend)
    c2 = QPointF(p2.x() + tdir.x() * bend, p2.y() + tdir.y() * bend)

    path.lineTo(p1)
    path.cubicTo(c1, c2, p2)
    path.lineTo(tgt)
    return path


def _circle_edge_anchors(source_center, target_center, source_radius, target_radius):
    dx = target_center.x() - source_center.x()
    dy = target_center.y() - source_center.y()
    length = math.hypot(dx, dy)
    if length <= 1e-6:
        dx, dy, length = 1.0, 0.0, 1.0
    ux, uy = dx / length, dy / length
    source_point = QPointF(
        source_center.x() + ux * source_radius,
        source_center.y() + uy * source_radius,
    )
    target_point = QPointF(
        target_center.x() - ux * target_radius,
        target_center.y() - uy * target_radius,
    )
    return source_point, target_point, QPointF(ux, uy), QPointF(-ux, -uy)


def _theme_colors(dark=None):
    from src.ui.theme import current_theme, get_palette

    if dark is None:
        palette = get_palette(current_theme())
    else:
        palette = get_palette("dark" if dark else "light")
    return {
        "card_bg": QColor(palette["surface"]),
        "card_border": QColor(palette["border"]),
        "card_title": QColor(palette["text"]),
        "card_content": QColor(palette["text_muted"]),
        "port_color": QColor(palette["text"]),
        "edge_color": QColor(palette["border"]),
    }


def _contrast_color(bg: QColor) -> QColor:
    lum = (bg.red() * 0.299 + bg.green() * 0.587 + bg.blue() * 0.114) / 255.0
    return QColor("#1a1a1a") if lum > 0.5 else QColor("#f5f5f5")


def _center_dialog(dialog):
    screen = QApplication.primaryScreen()
    if not screen:
        return
    sg = screen.availableGeometry()
    dialog.adjustSize()
    dialog.move(
        sg.center().x() - dialog.width() // 2,
        sg.center().y() - dialog.height() // 2,
    )


IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".bmp",
    ".webp",
    ".tif",
    ".tiff",
    ".ico",
    ".avif",
    ".svg",
}

_MISSING = object()

_HTTP: QNetworkAccessManager | None = None
_REMOTE_CACHE: dict[str, QPixmap | None] = {}
_REMOTE_PENDING: set[str] = set()


def _is_image_path(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in IMAGE_EXTS


def _pixmap_from_data_uri(uri: str) -> QPixmap | None:
    header, sep, payload = uri.partition(",")
    if not sep:
        return None
    try:
        if ";base64" in header.lower():
            raw = base64.b64decode(re.sub(r"\s+", "", payload))
        else:
            raw = urllib.parse.unquote_to_bytes(payload)
    except Exception:
        return None
    if not raw:
        return None
    pix = QPixmap()
    if not pix.loadFromData(raw):
        return None
    return pix


def _http_manager() -> QNetworkAccessManager:
    global _HTTP
    if _HTTP is None:
        _HTTP = QNetworkAccessManager()
    return _HTTP


def _load_remote_pixmap(url: str, node: "NodeItem") -> QPixmap | None:
    cached = _REMOTE_CACHE.get(url, _MISSING)
    if cached is not _MISSING:
        return cached
    if url in _REMOTE_PENDING:
        return None
    _REMOTE_PENDING.add(url)
    request = QNetworkRequest(QUrl(url))
    request.setTransferTimeout(15000)
    request.setHeader(
        QNetworkRequest.KnownHeaders.UserAgentHeader,
        "Mozilla/5.0 (X11; Linux x86_64) SkyFall/1.0",
    )
    reply = _http_manager().get(request)
    reply.finished.connect(lambda r=reply: _on_remote_reply(r, url, node))
    return None


def _on_remote_reply(reply, url: str, node: "NodeItem"):
    _REMOTE_PENDING.discard(url)
    try:
        data = bytes(reply.readAll())
        pix = QPixmap()
        if data:
            pix.loadFromData(data)
        _REMOTE_CACHE[url] = pix if not pix.isNull() else None
    finally:
        reply.deleteLater()
    try:
        node.update()
    except RuntimeError:
        pass


MAP_ZOOM = 13
MAP_ZOOM_MIN = 5
MAP_ZOOM_MAX = 18
MAP_MAX_GRID = 6
_MAP_CACHE: dict[tuple, QPixmap | None] = {}
_MAP_PENDING: dict[tuple, list] = {}


def _map_key(lat: float, lon: float, grid: int, zoom: int = MAP_ZOOM) -> tuple:
    return (round(lat, 5), round(lon, 5), zoom, grid)


def _map_grid_for_size(node: "NodeItem", scale: float) -> int:
    w = (node._width - 20) * scale
    h = (node._get_height() - 32 - 6) * scale
    grid = math.ceil(max(w, h) * 1.15 / 256.0)
    return max(2, min(grid, MAP_MAX_GRID))


def _map_zoom_target(node: "NodeItem", scene_pos) -> "NodeItem | None":
    if node.entity_type != "Geolocation" or _resolve_coordinates(node) is None:
        return None
    local = node.mapFromScene(scene_pos)
    w, h = node._width, node._get_height()
    map_rect = QRectF(10, 32, w - 20, h - 38)
    return node if map_rect.contains(local) else None


def _parse_coord(text: str) -> float | None:
    try:
        return float(text.strip().rstrip("\u00b0"))
    except ValueError:
        return None


def _node_coordinates(node: "NodeItem") -> tuple[float, float] | None:
    match = re.fullmatch(
        r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", node.title or ""
    )
    if match:
        lat, lon = float(match.group(1)), float(match.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    lat = lon = None
    for line in (node.content or "").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip().lower()
            if key == "latitude":
                lat = _parse_coord(value)
            elif key == "longitude":
                lon = _parse_coord(value)
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def _world_pixel(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    n = 2**zoom
    lat_rad = math.radians(lat)
    x = (lon + 180.0) / 360.0 * n * 256.0
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n * 256.0
    return x, y


_GEO_CACHE: dict[str, tuple[float, float] | None] = {}
_GEO_PENDING: set[str] = set()


def _location_query(node: "NodeItem") -> str:
    for source in (node.title, node.content or ""):
        text = (source or "").strip()
        if text:
            return text.splitlines()[0].strip()
    return ""


def _map_urls(node: "NodeItem") -> list[tuple[str, str]]:
    coordinates = _node_coordinates(node)
    if coordinates is not None:
        lat, lon = coordinates
        query = f"{lat},{lon}"
        center = f"{lon},{lat}"
        return [
            (
                "Google Maps",
                "https://www.google.com/maps/search/?"
                + urllib.parse.urlencode({"api": "1", "query": query}),
            ),
            ("Yandex Maps", f"https://yandex.com/maps/?ll={center}&z=16"),
            ("2GIS", f"https://2gis.ru/geo/{center}"),
            (
                "OpenStreetMap",
                f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}"
                f"#map=16/{lat}/{lon}",
            ),
            ("Bing Maps", f"https://www.bing.com/maps?cp={lat}~{lon}&lvl=16"),
        ]

    query = _location_query(node)
    if not query:
        return []
    encoded_query = urllib.parse.quote(query, safe="")
    return [
        (
            "Google Maps",
            "https://www.google.com/maps/search/?"
            + urllib.parse.urlencode({"api": "1", "query": query}),
        ),
        ("Yandex Maps", f"https://yandex.com/maps/?text={encoded_query}"),
        ("2GIS", f"https://2gis.ru/search/{encoded_query}"),
        (
            "OpenStreetMap",
            "https://www.openstreetmap.org/search?"
            + urllib.parse.urlencode({"query": query}),
        ),
        ("Bing Maps", f"https://www.bing.com/maps?q={encoded_query}"),
    ]


def _local_node_files(node: "NodeItem") -> list[str]:
    candidates = [*getattr(node, "evidence", []), getattr(node, "title", "")]
    for key in ("file", "file_path", "filename", "local_path", "path", "source_file"):
        value = (getattr(node, "metadata", None) or {}).get(key)
        if value:
            candidates.append(value)
    for line in str(getattr(node, "content", "") or "").splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip().casefold() in {
            "file",
            "file path",
            "filepath",
            "filename",
            "local file",
            "path",
            "source file",
        }:
            candidates.append(value.strip())

    paths = []
    seen = set()
    for candidate in candidates:
        if not isinstance(candidate, str):
            continue
        value = candidate.strip().strip("\"'")
        if value.lower().startswith("file:"):
            value = QUrl(value).toLocalFile()
        elif value.lower().startswith(("http://", "https://", "tg://")):
            continue
        if not value:
            continue
        path = Path(value).expanduser()
        if not path.is_file():
            continue
        resolved = str(path.resolve())
        normalized = os.path.normcase(resolved)
        if normalized not in seen:
            seen.add(normalized)
            paths.append(resolved)
    return paths


def _location_label(node: "NodeItem") -> str:
    coords = _node_coordinates(node)
    if coords:
        return f"{coords[0]:.5f}, {coords[1]:.5f}"
    label = _location_query(node)
    return label[:48] if label else ""


def _geocode_query(query: str, node: "NodeItem"):
    url = (
        "https://nominatim.openstreetmap.org/search"
        f"?format=jsonv2&limit=1&q={urllib.parse.quote(query)}"
    )
    request = QNetworkRequest(QUrl(url))
    request.setTransferTimeout(15000)
    request.setHeader(
        QNetworkRequest.KnownHeaders.UserAgentHeader,
        "Mozilla/5.0 (X11; Linux x86_64) SkyFall/1.0",
    )
    reply = _http_manager().get(request)
    reply.finished.connect(lambda r=reply: _on_geocode_reply(r, query, node))


def _on_geocode_reply(reply, query: str, node: "NodeItem"):
    _GEO_PENDING.discard(query)
    coords = None
    try:
        data = bytes(reply.readAll())
        if data:
            try:
                results = json.loads(data)
                if results:
                    lat = _parse_coord(str(results[0].get("lat", "")))
                    lon = _parse_coord(str(results[0].get("lon", "")))
                    if lat is not None and lon is not None:
                        coords = (lat, lon)
            except ValueError:
                pass
    finally:
        reply.deleteLater()
    _GEO_CACHE[query] = coords
    try:
        node.update()
    except RuntimeError:
        pass


def _resolve_coordinates(node: "NodeItem") -> tuple[float, float] | None:
    coords = _node_coordinates(node)
    if coords:
        return coords
    if node.entity_type != "Geolocation":
        return None
    query = _location_query(node)
    if not query:
        return None
    cached = _GEO_CACHE.get(query, _MISSING)
    if cached is not _MISSING:
        return cached
    if query not in _GEO_PENDING:
        _GEO_PENDING.add(query)
        _geocode_query(query, node)
    return None


def _load_map_pixmap(
    node: "NodeItem", grid: int = 2, zoom: int = MAP_ZOOM
) -> QPixmap | None:
    coords = _resolve_coordinates(node)
    if coords is None:
        return None
    key = _map_key(*coords, grid, zoom)
    cached = _MAP_CACHE.get(key, _MISSING)
    if cached is not _MISSING:
        return cached
    waiters = _MAP_PENDING.setdefault(key, [])
    waiters.append(node)
    if len(waiters) == 1:
        _download_map_tiles(key, *coords, grid, zoom)
    return None


def _invalidate_map_cache(node: "NodeItem"):
    coords = _resolve_coordinates(node)
    if coords is None:
        return
    rlat, rlon = round(coords[0], 5), round(coords[1], 5)
    for key in list(_MAP_CACHE):
        if key[0] == rlat and key[1] == rlon:
            del _MAP_CACHE[key]
    for key in list(_MAP_PENDING):
        if key[0] == rlat and key[1] == rlon:
            try:
                node.update()
            except RuntimeError:
                pass
            del _MAP_PENDING[key]


def _download_map_tiles(key: tuple, lat: float, lon: float, grid: int, zoom: int):
    x, y = _world_pixel(lat, lon, zoom)
    tx, ty = int(x // 256), int(y // 256)
    tx0, ty0 = tx - grid // 2, ty - grid // 2
    pending = {"n": 0}
    total = grid * grid
    tiles = [None] * total
    manager = _http_manager()
    for i in range(total):
        xt = tx0 + (i % grid)
        yt = ty0 + (i // grid)
        url = f"https://tile.openstreetmap.org/{zoom}/{xt}/{yt}.png"
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(15000)
        request.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader,
            "Mozilla/5.0 (X11; Linux x86_64) SkyFall/1.0",
        )
        reply = manager.get(request)
        pending["n"] += 1
        reply.finished.connect(
            lambda r=reply, i=i, t=tiles: _on_map_tile(
                r, key, i, t, pending, grid, tx0, ty0
            )
        )


def _on_map_tile(
    reply, key: tuple, index: int, tiles: list, pending: dict, grid, tx0, ty0
):
    try:
        data = bytes(reply.readAll())
        img = QImage()
        if data and img.loadFromData(data):
            tiles[index] = img
    finally:
        reply.deleteLater()
    pending["n"] -= 1
    if pending["n"] > 0:
        return
    size = grid * 256
    mosaic = QImage(size, size, QImage.Format.Format_RGB32)
    mosaic.fill(QColor("#DDDDDD"))
    painter = QPainter(mosaic)
    for i, tile in enumerate(tiles):
        if tile is None:
            continue
        xt = tx0 + (i % grid)
        yt = ty0 + (i // grid)
        painter.drawImage((xt - tx0) * 256, (yt - ty0) * 256, tile)
    painter.end()
    _MAP_CACHE[key] = QPixmap.fromImage(mosaic)
    for node in _MAP_PENDING.pop(key, []):
        try:
            node.update()
        except RuntimeError:
            pass


class NodeItem(QGraphicsItem):
    _ICON_TOP = 4
    _ICON_SIZE = 68
    _TEXT_GAP = 6
    _TEXT_FONT_SIZE = 8
    _TEXT_SIDE_PADDING = 10

    def __init__(
        self, title="Node", content="", entity_type="Custom", node_id=None, parent=None
    ):
        super().__init__(parent)
        self.id = node_id if node_id is not None else uuid.uuid4().hex
        self.title = title
        self.entity_type = entity_type if entity_type in ENTITY_NAMES else "Custom"
        self.evidence = []
        self.color = None
        self.metadata = {}
        self.aliases = []
        self.merged_from = []
        self._edges = []
        self._photo_cache = {}
        self._map_zoom = MAP_ZOOM
        self._width = 160
        self._height = 120
        self._content_lines_key = None
        self._content_lines_cache = []
        self._media_evidence_key = None
        self._media_evidence_cache = []
        self._tooltip_signature = None
        self.content = content
        self._dragging_edge = False
        self._temp_edge = None
        self._hovered = False

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setToolTip(
            "Shift+drag from this icon to another icon to create a connection"
        )
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)

    @property
    def content(self):
        return self._content

    @content.setter
    def content(self, value):
        content = str(value or "")
        if content == getattr(self, "_content", None) and self._content_lines_key == (
            content,
            self._width,
        ):
            return
        new_lines = self._content_lines_for(content, self._width)
        new_height = self._height_for_lines(new_lines)
        if hasattr(self, "_content") and new_height != self._height:
            self.prepareGeometryChange()
        self._content = content
        self._height = new_height
        if hasattr(self, "_edges"):
            self.update()
            for edge in self._edges:
                edge.adjust()

    def _content_lines_for(self, content, width):
        key = (content, width)
        if key != self._content_lines_key:
            font_metrics = QFontMetrics(_ui_font(self._TEXT_FONT_SIZE))
            self._content_lines_cache = self._wrap_content_lines(
                content,
                font_metrics,
                width - 2 * self._TEXT_SIDE_PADDING,
            )
            self._content_lines_key = key
        return self._content_lines_cache

    @staticmethod
    def _height_for_content(content, width=160):
        font_metrics = QFontMetrics(_ui_font(NodeItem._TEXT_FONT_SIZE))
        lines = NodeItem._wrap_content_lines(
            content,
            font_metrics,
            width - 2 * NodeItem._TEXT_SIDE_PADDING,
        )
        return NodeItem._height_for_lines(lines)

    @staticmethod
    def _height_for_lines(lines):
        if not lines:
            return 120
        font_metrics = QFontMetrics(_ui_font(NodeItem._TEXT_FONT_SIZE))
        title_height = QFontMetrics(
            _ui_font(NodeItem._TEXT_FONT_SIZE, bold=True)
        ).height()
        content_top = (
            NodeItem._ICON_TOP
            + NodeItem._ICON_SIZE
            + NodeItem._TEXT_GAP
            + title_height
            + NodeItem._TEXT_GAP
        )
        return max(
            120,
            math.ceil(content_top + font_metrics.height() * len(lines) - 8),
        )

    @staticmethod
    def _wrap_content_lines(content, font_metrics, width):
        wrapped = []
        width = max(1, width)

        def append_long_word(word):
            while font_metrics.horizontalAdvance(word) > width:
                low, high, fit = 1, len(word), 1
                while low <= high:
                    middle = (low + high) // 2
                    if font_metrics.horizontalAdvance(word[:middle]) <= width:
                        fit = middle
                        low = middle + 1
                    else:
                        high = middle - 1
                wrapped.append(word[:fit])
                word = word[fit:]
            return word

        for raw_line in str(content or "").strip().splitlines():
            words = raw_line.split()
            if not words:
                wrapped.append("")
                continue
            current = ""
            for word in words:
                candidate = f"{current} {word}".strip()
                if font_metrics.horizontalAdvance(candidate) <= width:
                    current = candidate
                    continue
                if current:
                    wrapped.append(current)
                    current = ""
                current = append_long_word(word)
            if current:
                wrapped.append(current)
        return wrapped

    def symbol(self):
        return ENTITY_SYMBOLS.get(self.entity_type, "\u2699\ufe0f")

    def _icon_rect(self):
        return QRectF(
            self._width / 2 - self._ICON_SIZE / 2,
            self._ICON_TOP,
            self._ICON_SIZE,
            self._ICON_SIZE,
        )

    def _connection_center(self):
        return self._icon_rect().center()

    def _connection_radius(self):
        return self._icon_rect().width() / 2 - 2

    def _contains_connection_circle(self, pos):
        center = self._connection_center()
        return math.hypot(pos.x() - center.x(), pos.y() - center.y()) <= (
            self._connection_radius() + 4
        )

    def _media_evidence(self):
        if (
            self.entity_type not in MEDIA_ENTITY_TYPES
            and self.entity_type not in IDENTITY_ENTITY_TYPES
        ):
            return []
        cache_key = (self.entity_type, tuple(self.evidence))
        if cache_key == self._media_evidence_key:
            return self._media_evidence_cache
        images = []
        pending = False
        for ev in self.evidence:
            if not isinstance(ev, str) or not ev:
                continue
            if ev.startswith("data:image/"):
                pix = self._photo_cache.get(ev, _MISSING)
                if pix is _MISSING:
                    pix = _pixmap_from_data_uri(ev)
                    self._photo_cache[ev] = pix
            elif ev.startswith(("http://", "https://")):
                if self.entity_type != "Photo" and not _is_image_path(
                    urllib.parse.urlparse(ev).path
                ):
                    continue
                pix = _REMOTE_CACHE.get(ev, _MISSING)
                if pix is _MISSING:
                    pix = _load_remote_pixmap(ev, self)
                if pix is None and ev in _REMOTE_PENDING:
                    pending = True
            else:
                pix = self._photo_cache.get(ev, _MISSING)
                if pix is _MISSING:
                    pix = None
                    if _is_image_path(ev) and os.path.exists(ev):
                        pm = QPixmap(ev)
                        if not pm.isNull():
                            pix = pm
                    self._photo_cache[ev] = pix
            if pix is not None:
                images.append(pix)
        if not pending:
            self._media_evidence_key = cache_key
            self._media_evidence_cache = images
        return images

    def _draw_scaled_pixmap(self, painter, pm, rect, clip_path=None):
        if rect.width() < 2 or rect.height() < 2:
            return
        scaled = pm.scaled(
            int(rect.width()),
            int(rect.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if scaled.isNull():
            return
        x = rect.x() + (rect.width() - scaled.width()) / 2.0
        y = rect.y() + (rect.height() - scaled.height()) / 2.0
        if clip_path is None:
            clip_path = QPainterPath()
            clip_path.addRoundedRect(rect, 6, 6)
        painter.save()
        painter.setClipPath(clip_path, Qt.ClipOperation.IntersectClip)
        painter.drawPixmap(int(x), int(y), scaled)
        painter.restore()

    def _paint_photo_gallery(self, painter, photos, y_offset, area_h):
        count = len(photos)
        avail_w = self._width - 20
        gap = 5.0
        pad = 2.0
        if count == 0 or area_h <= 0 or avail_w <= 0:
            return
        target = 90.0
        cols = max(1, int((avail_w + gap) / (target + gap)))
        cols = min(cols, count)
        rows = math.ceil(count / cols)
        cell = (avail_w - (cols - 1) * gap) / cols
        cell = min(cell, (area_h - (rows - 1) * gap) / rows)
        cell = max(cell, 1.0)
        max_visible = cols * rows
        c = _theme_colors()
        for i, pm in enumerate(photos[:max_visible]):
            col = i % cols
            row = i // cols
            cx = 10 + col * (cell + gap)
            cy = y_offset + row * (cell + gap)
            draw_rect = QRectF(cx + pad, cy + pad, cell - 2 * pad, cell - 2 * pad)
            self._draw_scaled_pixmap(painter, pm, draw_rect)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(c["card_border"], 1))
            painter.drawRoundedRect(draw_rect, 6, 6)
        extra = count - max_visible
        if extra > 0:
            badge = QRectF(10 + avail_w - 42, y_offset + area_h - 26, 36, 20)
            painter.setBrush(QBrush(QColor(0, 0, 0, 150)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(badge, 10, 10)
            painter.setPen(QPen(QColor("#ffffff")))
            painter.setFont(_ui_font(8, bold=True))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, f"+{extra}")

    def _paint_media_card(self, painter, y_offset, content_area, images):
        if images:
            self._paint_photo_gallery(painter, images, y_offset, content_area)
            return

        c = _theme_colors()
        media_rect = QRectF(10, y_offset, self._width - 20, content_area).adjusted(
            1, 1, -1, -1
        )
        painter.setBrush(QBrush(c["card_bg"].darker(108)))
        painter.setPen(QPen(c["card_border"], 1))
        painter.drawRoundedRect(media_rect, 8, 8)

        center = QPointF(media_rect.center().x(), media_rect.top() + 29)
        symbol = self.symbol()
        if self.entity_type == "Telegram Video":
            painter.setBrush(QBrush(QColor(ENTITY_COLORS[self.entity_type])))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(center, 16, 16)
            painter.setBrush(QBrush(QColor("#ffffff")))
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(center.x() - 4, center.y() - 7),
                        QPointF(center.x() + 7, center.y()),
                        QPointF(center.x() - 4, center.y() + 7),
                    ]
                )
            )
        elif self.entity_type == "Telegram Circle":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(ENTITY_COLORS[self.entity_type]), 3))
            painter.drawEllipse(center, 17, 17)
            painter.setFont(_ui_font(16, bold=True))
            painter.drawText(
                QRectF(center.x() - 16, center.y() - 16, 32, 32),
                Qt.AlignmentFlag.AlignCenter,
                symbol,
            )
        else:
            painter.setBrush(QBrush(QColor(ENTITY_COLORS[self.entity_type])))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(
                QRectF(center.x() - 18, center.y() - 18, 36, 36), 10, 10
            )
            painter.setPen(QPen(QColor("#ffffff")))
            painter.setFont(_ui_font(16, bold=True))
            painter.drawText(
                QRectF(center.x() - 18, center.y() - 18, 36, 36),
                Qt.AlignmentFlag.AlignCenter,
                symbol,
            )

        labels = {
            "Telegram Sticker Set": "STICKER PACK",
            "Telegram Raw Photo": "IMAGE FILE",
            "Telegram Circle": "VIDEO NOTE",
            "Telegram Video": "VIDEO",
        }
        painter.setPen(QPen(c["card_title"]))
        painter.setFont(_ui_font(7, bold=True))
        painter.drawText(
            QRectF(media_rect.left() + 6, center.y() + 20, media_rect.width() - 12, 12),
            Qt.AlignmentFlag.AlignCenter,
            labels.get(self.entity_type, self.entity_type.upper()),
        )

        details = self.content.strip() or self.title
        painter.setPen(QPen(c["card_content"]))
        painter.setFont(_ui_font(7))
        self._draw_wrapped(
            painter,
            details,
            QRectF(
                media_rect.left() + 7,
                center.y() + 32,
                media_rect.width() - 14,
                max(0, media_rect.bottom() - center.y() - 34),
            ),
        )

    def _paint_identity_card(self, painter, y_offset, content_area):
        avatar = QRectF(12, y_offset + 4, 48, 48)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(ENTITY_COLORS[self.entity_type]).darker(125)))
        painter.drawEllipse(avatar)
        painter.setPen(QPen(QColor("#ffffff")))
        painter.setFont(_ui_font(18, bold=True))
        painter.drawText(avatar, Qt.AlignmentFlag.AlignCenter, self.symbol())

        c = _theme_colors()
        painter.setPen(QPen(c["card_title"]))
        painter.setFont(_ui_font(7, bold=True))
        painter.drawText(
            QRectF(68, y_offset + 3, self._width - 80, 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "IDENTITY",
        )
        detail = self.content.strip()
        if not detail:
            for evidence in self.evidence:
                parsed = urllib.parse.urlparse(str(evidence))
                if parsed.netloc.lower().endswith("t.me"):
                    detail = "@" + parsed.path.strip("/").split("/")[0]
                    break
        self._draw_wrapped(
            painter,
            detail or self.title,
            QRectF(68, y_offset + 18, self._width - 80, max(0, content_area - 20)),
        )

    def _paint_technical_card(self, painter, y_offset, content_area):
        c = _theme_colors()
        panel = QRectF(10, y_offset + 2, self._width - 20, content_area - 4)
        painter.setBrush(QBrush(c["card_bg"].darker(108)))
        painter.setPen(QPen(c["card_border"], 1))
        painter.drawRoundedRect(panel, 6, 6)
        painter.setPen(QPen(QColor(ENTITY_COLORS[self.entity_type]), 3))
        painter.drawLine(
            panel.topLeft() + QPointF(1, 5), panel.bottomLeft() - QPointF(1, 5)
        )

        lines = [line.strip() for line in self.content.splitlines() if line.strip()]
        primary = lines[0] if lines else self.title
        painter.setPen(QPen(c["card_title"]))
        painter.setFont(_ui_font(9, bold=True))
        self._draw_wrapped(
            painter,
            primary,
            QRectF(panel.left() + 9, panel.top() + 5, panel.width() - 17, 28),
        )
        if len(lines) > 1:
            painter.setPen(QPen(c["card_content"]))
            painter.setFont(_ui_font(7))
            self._draw_wrapped(
                painter,
                "\n".join(lines[1:]),
                QRectF(
                    panel.left() + 9,
                    panel.top() + 34,
                    panel.width() - 17,
                    max(0, panel.height() - 38),
                ),
            )

    def _paint_group_card(self, painter, y_offset, content_area):
        c = _theme_colors()
        badge = QRectF(12, y_offset + 4, 42, 42)
        painter.setBrush(QBrush(QColor(ENTITY_COLORS[self.entity_type])))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(badge, 10, 10)
        painter.setPen(QPen(QColor("#ffffff")))
        painter.setFont(_ui_font(15, bold=True))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.symbol())
        painter.setPen(QPen(c["card_title"]))
        painter.setFont(_ui_font(7, bold=True))
        painter.drawText(
            QRectF(62, y_offset + 4, self._width - 74, 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "GROUP / ORGANIZATION",
        )
        self._draw_wrapped(
            painter,
            self.content or self.title,
            QRectF(62, y_offset + 20, self._width - 74, max(0, content_area - 22)),
        )

    def _paint_detail_card(self, painter, y_offset, content_area):
        labels = {
            "Email": "CONTACT",
            "Phone": "CONTACT",
            "Crypto": "WALLET",
            "Passport": "DOCUMENT",
            "Event": "EVENT",
            "Vehicle": "VEHICLE",
            "Phrase": "KEYWORD",
            "Telegram Referral": "INVITE LINK",
            "Telegram Message Gap": "OBSERVED GAP",
            "Custom": "CUSTOM ENTITY",
        }
        c = _theme_colors()
        color = QColor(self.color or ENTITY_COLORS[self.entity_type])
        icon = QRectF(12, y_offset + 4, 42, 42)
        painter.setBrush(QBrush(color.darker(125)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(icon)
        painter.setPen(QPen(QColor("#ffffff")))
        painter.setFont(_ui_font(14, bold=True))
        painter.drawText(icon, Qt.AlignmentFlag.AlignCenter, self.symbol())
        painter.setPen(QPen(color))
        painter.setFont(_ui_font(7, bold=True))
        painter.drawText(
            QRectF(62, y_offset + 3, self._width - 74, 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            labels[self.entity_type],
        )
        painter.setPen(QPen(c["card_content"]))
        painter.setFont(_ui_font(8))
        self._draw_wrapped(
            painter,
            self.content or self.title,
            QRectF(62, y_offset + 19, self._width - 74, max(0, content_area - 21)),
        )

    def _paint_map(self, painter, pm, y_offset, area_h, coords, zoom=MAP_ZOOM):
        rect = QRectF(10, y_offset, self._width - 20, area_h)
        if rect.width() < 2 or rect.height() < 2:
            return
        lat, lon = coords
        x, y = _world_pixel(lat, lon, zoom)
        grid = pm.width() // 256
        tx, ty = int(x // 256), int(y // 256)
        tx0, ty0 = tx - grid // 2, ty - grid // 2
        px, py = x - tx0 * 256, y - ty0 * 256

        dst_ar = rect.width() / rect.height()
        src_ar = pm.width() / pm.height()
        if src_ar > dst_ar:
            sw = pm.height() * dst_ar
            sx = (pm.width() - sw) / 2
            sy, sh = 0.0, float(pm.height())
        else:
            sh = pm.width() / dst_ar
            sy = (pm.height() - sh) / 2
            sx, sw = 0.0, float(pm.width())

        clip = QPainterPath()
        clip.addRoundedRect(rect, 6, 6)
        painter.save()
        painter.setClipPath(clip)
        painter.drawPixmap(rect.toRect(), pm, QRectF(sx, sy, sw, sh).toRect())
        painter.restore()

        pin_x = rect.x() + (px - sx) / sw * rect.width()
        pin_y = rect.y() + (py - sy) / sh * rect.height()
        pin = QPainterPath()
        pin.addEllipse(QPointF(pin_x, pin_y - 9), 6, 6)
        pin.moveTo(pin_x - 3.5, pin_y - 2)
        pin.lineTo(pin_x + 3.5, pin_y - 2)
        pin.lineTo(pin_x, pin_y + 7)
        pin.closeSubpath()
        painter.setBrush(QBrush(QColor("#e74c3c")))
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.drawPath(pin)

        c = _theme_colors()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(c["card_border"], 1))
        painter.drawRoundedRect(rect, 6, 6)

        label = f"{lat:.5f}, {lon:.5f}"
        painter.setFont(_ui_font(7))
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(label) + 12
        chip = QRectF(
            rect.x() + 4,
            rect.bottom() - 18,
            min(tw, rect.width() - 8),
            14,
        )
        painter.setBrush(QBrush(QColor(0, 0, 0, 150)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(chip, 7, 7)
        painter.setPen(QPen(QColor("#ffffff")))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, label)

    def _get_height(self):
        return self._height

    def _paint_node_icon(self, painter, icon_rect, images):
        colors = _theme_colors()
        color = QColor(self.color or ENTITY_COLORS[self.entity_type])
        neutral = QColor(colors["card_bg"])
        center = icon_rect.center()

        if images:
            image_rect = icon_rect.adjusted(2, 2, -2, -2)
            clip = QPainterPath()
            clip.addEllipse(image_rect)
            self._draw_scaled_pixmap(painter, images[0], image_rect, clip)
            if len(images) > 1:
                badge = QRectF(
                    image_rect.right() - 22, image_rect.bottom() - 16, 20, 14
                )
                painter.save()
                painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)
                painter.setBrush(QBrush(QColor(0, 0, 0, 175)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(badge, 7, 7)
                painter.setPen(QPen(QColor("#ffffff")))
                painter.setFont(_ui_font(6, bold=True))
                painter.drawText(
                    badge, Qt.AlignmentFlag.AlignCenter, f"+{len(images) - 1}"
                )
                painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, 1.5))
            painter.drawEllipse(image_rect)
            return

        painter.setBrush(QBrush(neutral))
        painter.setPen(QPen(color, 2.5))
        painter.drawEllipse(icon_rect.adjusted(1.5, 1.5, -1.5, -1.5))

        if self.entity_type == "Geolocation":
            coords = _resolve_coordinates(self)
            map_pix = None
            if coords:
                zoom = self._map_zoom
                scale = max(0.5, abs(painter.worldTransform().m11()))
                grid = _map_grid_for_size(self, scale)
                map_pix = _load_map_pixmap(self, grid, zoom)
                if map_pix is None:
                    for fallback_grid in range(grid - 1, 1, -1):
                        map_pix = _MAP_CACHE.get(_map_key(*coords, fallback_grid, zoom))
                        if map_pix is not None:
                            break
            if map_pix is not None:
                map_rect = icon_rect.adjusted(2, 2, -2, -2)
                clip = QPainterPath()
                clip.addEllipse(map_rect)
                self._draw_scaled_pixmap(painter, map_pix, map_rect, clip)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(color, 2.5))
                painter.drawEllipse(map_rect)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ffffff"), 2))
                painter.drawEllipse(center, 6, 6)
                painter.setBrush(QBrush(QColor("#e74c3c")))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(center, 4, 4)
                return

            pin = QPainterPath()
            pin.addEllipse(QPointF(center.x(), center.y() - 4), 10, 10)
            pin.moveTo(center.x() - 7, center.y() + 3)
            pin.lineTo(center.x() + 7, center.y() + 3)
            pin.lineTo(center.x(), center.y() + 22)
            pin.closeSubpath()
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(pin)
            painter.setBrush(QBrush(neutral))
            painter.drawEllipse(QPointF(center.x(), center.y() - 4), 3, 3)
        elif self.entity_type == "Telegram Video":
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(center.x() - 7, center.y() - 12),
                        QPointF(center.x() + 13, center.y()),
                        QPointF(center.x() - 7, center.y() + 12),
                    ]
                )
            )
        elif self.entity_type == "Telegram Circle":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, 2.5))
            painter.drawEllipse(center, 19, 19)
            painter.setPen(QPen(colors["card_title"]))
            painter.setFont(_ui_font(18, bold=True))
            painter.drawText(icon_rect, Qt.AlignmentFlag.AlignCenter, self.symbol())
        else:
            symbol_size = (
                24
                if self.entity_type in IDENTITY_ENTITY_TYPES
                else 23
                if self.entity_type in GROUP_ENTITY_TYPES
                or self.entity_type in MEDIA_ENTITY_TYPES
                else 18
                if self.entity_type in TECHNICAL_ENTITY_TYPES
                else 22
            )
            painter.setPen(QPen(colors["card_title"]))
            painter.setFont(_ui_font(symbol_size, bold=True))
            painter.drawText(icon_rect, Qt.AlignmentFlag.AlignCenter, self.symbol())

    def boundingRect(self):
        m = 8
        return QRectF(-m, -m, self._width + 2 * m, self._get_height() + 2 * m)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        c = _theme_colors()
        type_color = QColor(
            self.color or ENTITY_COLORS.get(self.entity_type, "#636e72")
        )
        selected = self.isSelected()
        hovered = self._hovered
        icon_rect = self._icon_rect()
        ring_color = QColor("#f0a52b") if selected else type_color
        if selected or hovered:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring_color, 2 if selected else 1.5))
            painter.drawEllipse(icon_rect.adjusted(-5, -5, 5, 5))

        images = self._media_evidence()
        self._paint_node_icon(painter, icon_rect, images)

        painter.setPen(QPen(c["card_title"]))
        painter.setFont(_ui_font(self._TEXT_FONT_SIZE, bold=True))
        title_fm = painter.fontMetrics()
        title_rect = QRectF(
            4,
            icon_rect.bottom() + self._TEXT_GAP,
            self._width - 8,
            title_fm.height(),
        )
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignCenter,
            title_fm.elidedText(
                self.title or self.entity_type,
                Qt.TextElideMode.ElideRight,
                int(title_rect.width()),
            ),
        )

        content = str(self.content or "").strip()
        if content:
            painter.setFont(_ui_font(self._TEXT_FONT_SIZE))
            content_fm = painter.fontMetrics()
            painter.setPen(QPen(c["card_title"]))
            line_height = content_fm.height()
            lines = self._content_lines_for(self.content, self._width)
            content_top = title_rect.bottom() + self._TEXT_GAP
            for index, line in enumerate(lines):
                line_rect = QRectF(
                    self._TEXT_SIDE_PADDING,
                    content_top + index * line_height,
                    self._width - 2 * self._TEXT_SIDE_PADDING,
                    line_height,
                )
                painter.drawText(
                    line_rect,
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                    line,
                )

        signature = (self.title, self.entity_type, self.content)
        if signature != self._tooltip_signature:
            tooltip = f"{self.title or self.entity_type}\n{self.entity_type}"
            if content:
                tooltip += f"\n\n{content}"
            tooltip += (
                "\n\nShift+drag from this icon to another icon to create a connection"
            )
            self.setToolTip(tooltip)
            self._tooltip_signature = signature

    @staticmethod
    def _draw_wrapped(painter, text, rect):
        """Draw wrapped text, eliding the final line instead of clipping it."""
        fm = painter.fontMetrics()
        line_h = fm.height()
        max_lines = max(1, int(rect.height() // line_h))
        words = str(text).split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if fm.horizontalAdvance(candidate) <= rect.width() or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
            if len(lines) > max_lines:
                break
        if current:
            lines.append(current)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = fm.elidedText(
                lines[-1] + "\u2026", Qt.TextElideMode.ElideRight, int(rect.width())
            )
        y = rect.top()
        painter.save()
        painter.setClipRect(rect)
        for line in lines:
            painter.drawText(
                QRectF(rect.left(), y, rect.width(), line_h),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                line,
            )
            y += line_h
        painter.restore()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for edge in self._connected_edges():
                edge.adjust()
        elif change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            for edge in self._connected_edges():
                edge.update()
        return super().itemChange(change, value)

    def add_edge_ref(self, edge):
        if edge not in self._edges:
            self._edges.append(edge)

    def remove_edge_ref(self, edge):
        if edge in self._edges:
            self._edges.remove(edge)

    def _connected_edges(self):
        return list(self._edges)

    def _set_connected_edges_highlight(self, highlighted):
        for edge in self._connected_edges():
            edge.set_node_highlight(id(self), highlighted)

    def hoverEnterEvent(self, event):
        self._hovered = True
        self._set_connected_edges_highlight(True)
        self.update()
        super().hoverEnterEvent(event)

    def hoverMoveEvent(self, event):
        if (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
            and self._contains_connection_circle(event.pos())
        ):
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self._set_connected_edges_highlight(False)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        super().hoverLeaveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            for view in self.scene().views():
                if isinstance(view, GraphWidget):
                    view.edit_node(self)
                    break
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
            and self._contains_connection_circle(event.pos())
        ):
            self._start_edge_drag()
            event.accept()
            return
        super().mousePressEvent(event)

    def _start_edge_drag(self):
        self._temp_edge = QGraphicsPathItem()
        pen = QPen(QColor(self.color or ENTITY_COLORS[self.entity_type]), 2)
        self._temp_edge.setPen(pen)
        self._temp_edge.setZValue(-1)
        self.scene().addItem(self._temp_edge)
        self._dragging_edge = True

    def mouseMoveEvent(self, event):
        if self._dragging_edge and self._temp_edge:
            center = self.mapToScene(self._connection_center())
            end = event.scenePos()
            start, _, direction, _ = _circle_edge_anchors(
                center,
                end,
                self._connection_radius(),
                0,
            )
            path = build_edge_path(start, end, direction, QPointF())
            self._temp_edge.setPath(path)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_edge:
            self._dragging_edge = False
            if self._temp_edge:
                self.scene().removeItem(self._temp_edge)
                self._temp_edge = None

            target_node = None
            for item in self.scene().items(event.scenePos()):
                if (
                    isinstance(item, NodeItem)
                    and item != self
                    and item._contains_connection_circle(
                        item.mapFromScene(event.scenePos())
                    )
                ):
                    target_node = item
                    break

            if target_node:
                for view in self.scene().views():
                    if isinstance(view, GraphWidget):
                        view.add_edge(self, target_node)
                        break
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class EdgeItem(QGraphicsPathItem):
    def __init__(
        self,
        source: NodeItem,
        target: NodeItem,
        source_port="right",
        target_port="left",
        label="",
        relationship_type="",
        style="normal",
        parent=None,
    ):
        super().__init__(parent)
        self.source = source
        self.target = target
        self.source_port = source_port
        self.target_port = target_port
        self.label = label
        self.relationship_type = relationship_type
        self.style = style if style in EDGE_STYLES else "normal"
        self._hovered = False
        self._node_highlights = set()
        self.setPen(self._make_pen())
        self.setZValue(-1)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)
        self.adjust()

    def _make_pen(self):
        spec = EDGE_STYLES.get(self.style, EDGE_STYLES["normal"])
        color = QColor(_theme_colors()["edge_color"])
        # A clicked (selected) endpoint keeps its connections highlighted after
        # the pointer leaves, until the node is deselected.
        node_exposed = (
            bool(self._node_highlights)
            or self.source.isSelected()
            or self.target.isSelected()
        )
        highlighted = self.isSelected() or self._hovered or node_exposed
        if highlighted:
            color = QColor(_theme_colors()["card_title"])
        width = {"normal": 2, "dashed": 2, "bold": 4}.get(self.style, 2)
        if node_exposed and not (self.isSelected() or self._hovered):
            width += 1
        pen = QPen(
            color,
            width,
            spec["pen_style"],
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        if self.style == "dashed":
            pen.setDashPattern([6, 4])
        return pen

    def set_node_highlight(self, node_key, highlighted):
        """Highlight this edge while one of its endpoint nodes is hovered."""
        before = bool(self._node_highlights)
        if highlighted:
            self._node_highlights.add(node_key)
        else:
            self._node_highlights.discard(node_key)
        if before != bool(self._node_highlights):
            self.update()

    def hoverEnterEvent(self, event):
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def adjust(self):
        source_center = self.source.mapToScene(self.source._connection_center())
        target_center = self.target.mapToScene(self.target._connection_center())
        src, tgt, source_direction, target_direction = _circle_edge_anchors(
            source_center,
            target_center,
            self.source._connection_radius(),
            self.target._connection_radius(),
        )
        path = build_edge_path(src, tgt, source_direction, target_direction)
        self.setPath(path)

    def shape(self):
        stroker = QPainterPathStroker()
        stroker.setWidth(24)
        return stroker.createStroke(self.path())

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = _theme_colors()
        pen = self._make_pen()
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())

        relation = self.relationship_type or "associated_with"
        tip = f"{self.source.title} \u2192 {self.target.title}\n{relation}"
        if self.label:
            tip += f"\n{self.label}"
        if self.toolTip() != tip:
            self.setToolTip(tip)

        if self.path().elementCount() > 0:
            last_pt = self.path().currentPosition()
            path_length = self.path().length()
            if path_length > 10:
                percent = 1.0 - 10 / path_length
                prev_pt = self.path().pointAtPercent(percent)
            else:
                prev_pt = self.path().pointAtPercent(0)

            line = QLineF(prev_pt, last_pt)
            angle = -line.angle()

            painter.save()
            painter.translate(last_pt)
            painter.rotate(angle)
            arrow_size = 8.0 + pen.widthF()
            painter.setBrush(QBrush(pen.color()))
            painter.setPen(Qt.PenStyle.NoPen)
            arrow_path = QPainterPath()
            arrow_path.moveTo(0, 0)
            arrow_path.lineTo(-arrow_size, -arrow_size / 2)
            arrow_path.lineTo(-arrow_size, arrow_size / 2)
            arrow_path.closeSubpath()
            painter.drawPath(arrow_path)
            painter.restore()

        # Edge labels are opt-in: a user label is always shown, the automatic
        # relationship chip only when the edge is hovered or selected.  This
        # keeps dense graphs readable instead of painting a chip per edge.
        user_label = self.label
        display = user_label or self.relationship_type
        if display and (user_label or self.isSelected() or self._hovered):
            path_length = self.path().length()
            if path_length > 40:
                mid = self.path().pointAtPercent(0.5)
                painter.save()
                painter.setFont(_ui_font(7))
                fm = painter.fontMetrics()
                text_w = fm.horizontalAdvance(display) + 12
                text_h = fm.height() + 6
                bg = QRectF(mid.x() - text_w / 2, mid.y() - text_h / 2, text_w, text_h)
                chip_bg = QColor(c["card_bg"])
                chip_bg.setAlpha(235)
                painter.setBrush(QBrush(chip_bg))
                painter.setPen(QPen(QColor(c["card_border"]), 1))
                painter.drawRoundedRect(bg, 6, 6)
                painter.setPen(QPen(c["card_title"]))
                painter.drawText(bg, Qt.AlignmentFlag.AlignCenter, display)
                if user_label and self.relationship_type:
                    painter.setFont(_ui_font(6))
                    rfm = painter.fontMetrics()
                    rw = rfm.horizontalAdvance(self.relationship_type) + 8
                    rh = rfm.height() + 3
                    rbg = QRectF(mid.x() - rw / 2, bg.bottom() + 2, rw, rh)
                    painter.setPen(QPen(QColor(c["card_content"])))
                    painter.drawText(
                        rbg,
                        Qt.AlignmentFlag.AlignCenter,
                        self.relationship_type,
                    )
                painter.restore()


class NodeEditDialog(QMainWindow):
    data_ready = Signal(str, str, str, list)

    def __init__(
        self, title="", content="", entity_type="Custom", evidence=None, parent=None
    ):
        super().__init__(parent)
        self.setWindowTitle("Edit Node")

        from src.ui.theme import dialog_palette

        pal = dialog_palette()
        bg = pal["bg"]
        surface = pal["surface"]
        border = pal["border"]
        text = pal["text"]
        radius = pal["radius"]

        self.setStyleSheet(f"""
            NodeEditDialog {{
                background-color: {bg};
                color: {text};
                border: 1px solid {border};
                border-radius: {radius};
            }}
            NodeEditDialog QLineEdit, NodeEditDialog QPlainTextEdit {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 5px;
                selection-background-color: {text};
                selection-color: {bg};
            }}
            NodeEditDialog QLineEdit:focus, NodeEditDialog QPlainTextEdit:focus {{
                border: 1px solid {text};
            }}
            NodeEditDialog QLineEdit::placeholder,
            NodeEditDialog QPlainTextEdit::placeholder {{
                color: {border};
            }}
            NodeEditDialog QPushButton {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 6px 16px;
                min-height: 24px;
            }}
            NodeEditDialog QPushButton:hover {{
                background-color: {border};
                color: {text};
            }}
            NodeEditDialog QPushButton:pressed {{
                background-color: {text};
                color: {bg};
            }}
        """)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setSpacing(8)
        self.setCentralWidget(central)

        self.title_edit = QLineEdit(title)
        self.title_edit.setPlaceholderText("Title")
        layout.addWidget(self.title_edit)

        self.content_edit = QPlainTextEdit(content)
        self.content_edit.setPlaceholderText("Content")
        self.content_edit.setMinimumHeight(80)
        layout.addWidget(self.content_edit)

        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Type:"))
        self.type_combo = QComboBox()
        self.type_combo.addItems(ENTITY_NAMES)
        if entity_type in ENTITY_NAMES:
            self.type_combo.setCurrentIndex(ENTITY_NAMES.index(entity_type))
        type_layout.addWidget(self.type_combo)
        layout.addLayout(type_layout)

        evidence_label = QLabel("Evidence:")
        layout.addWidget(evidence_label)

        self.evidence_list = QListWidget()
        self.evidence_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.evidence_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.evidence_list.customContextMenuRequested.connect(
            self._evidence_context_menu
        )
        self.evidence_list.itemDoubleClicked.connect(self._open_evidence)
        evidence = evidence or []
        for ev_path in evidence:
            label = os.path.basename(ev_path) if os.path.exists(ev_path) else ev_path
            self.evidence_list.addItem(f"{label}\n{ev_path}")
        layout.addWidget(self.evidence_list)

        ev_btn_layout = QHBoxLayout()
        btn_add_file = QPushButton("Add File")
        btn_add_file.clicked.connect(self._add_file)
        btn_add_url = QPushButton("Add URL")
        btn_add_url.clicked.connect(self._add_url)
        btn_remove_ev = QPushButton("Remove Selected")
        btn_remove_ev.clicked.connect(self._remove_evidence)
        ev_btn_layout.addWidget(btn_add_file)
        ev_btn_layout.addWidget(btn_add_url)
        ev_btn_layout.addWidget(btn_remove_ev)
        layout.addLayout(ev_btn_layout)

        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_save = QPushButton("Save")
        btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.close)
        btn_layout.addWidget(btn_save)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

    def _save(self):
        evidence = []
        for i in range(self.evidence_list.count()):
            text = self.evidence_list.item(i).text()
            evidence.append(text.split("\n", 1)[-1])
        self.data_ready.emit(
            self.title_edit.text(),
            self.content_edit.toPlainText(),
            self.type_combo.currentText(),
            evidence,
        )
        self.close()

    def _add_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Evidence Files")
        for f in files:
            self.evidence_list.addItem(f"{os.path.basename(f)}\n{f}")

    def _add_url(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Add URL")
        from src.ui.theme import dialog_palette

        pal = dialog_palette()
        bg = pal["bg"]
        surface = pal["surface"]
        border = pal["border"]
        text = pal["text"]
        radius = pal["radius"]
        dialog.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {text};
                border: 1px solid {border};
                border-radius: {radius};
            }}
            QLineEdit {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 5px;
                selection-background-color: {text};
                selection-color: {bg};
            }}
            QPushButton {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 6px 16px;
                min-height: 24px;
            }}
            QPushButton:hover {{
                background-color: {border};
                color: {text};
            }}
            QPushButton:pressed {{
                background-color: {text};
                color: {bg};
            }}
        """)
        layout = QVBoxLayout(dialog)
        line_edit = QLineEdit()
        line_edit.setPlaceholderText("https://example.com/file.pdf")
        layout.addWidget(line_edit)
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("OK")
        btn_ok.clicked.connect(dialog.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(dialog.reject)
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)
        _center_dialog(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted and line_edit.text().strip():
            self.evidence_list.addItem(
                f"{line_edit.text().strip()}\n{line_edit.text().strip()}"
            )

    def _remove_evidence(self):
        for item in self.evidence_list.selectedItems():
            self.evidence_list.takeItem(self.evidence_list.row(item))

    def _evidence_context_menu(self, pos):
        item = self.evidence_list.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        delete_act = QAction("Delete", self)
        delete_act.triggered.connect(lambda: self._remove_evidence())
        menu.addAction(delete_act)
        menu.exec(self.evidence_list.viewport().mapToGlobal(pos))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete and self.evidence_list.hasFocus():
            self._remove_evidence()
        else:
            super().keyPressEvent(event)

    def _open_evidence(self, item):
        path = item.text().split("\n", 1)[-1]
        url = QUrl.fromLocalFile(path) if os.path.exists(path) else QUrl(path)
        QDesktopServices.openUrl(url)

    def get_data(self):
        evidence = []
        for i in range(self.evidence_list.count()):
            path = self.evidence_list.item(i).text().split("\n", 1)[-1]
            evidence.append(path)
        return (
            self.title_edit.text(),
            self.content_edit.toPlainText(),
            self.type_combo.currentText(),
            evidence,
        )


class PropertiesPanel(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Properties", parent)
        self.setAllowedAreas(
            Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea
        )
        self._node = None

        widget = QWidget()
        layout = QVBoxLayout(widget)

        info_group = QGroupBox("Node Info")
        info_layout = QFormLayout()
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Title")
        self.title_edit.textChanged.connect(self._on_title_changed)
        self.type_combo = QComboBox()
        self.type_combo.addItems(ENTITY_NAMES)
        self.type_combo.currentTextChanged.connect(self._on_type_changed)
        self.id_label = QLabel("-")
        info_layout.addRow("Title:", self.title_edit)
        info_layout.addRow("Type:", self.type_combo)
        info_layout.addRow("ID:", self.id_label)
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)

        content_group = QGroupBox("Content")
        content_layout = QVBoxLayout()
        self.content_edit = QPlainTextEdit()
        self.content_edit.setPlaceholderText("Content")
        self.content_edit.textChanged.connect(self._on_content_changed)
        content_layout.addWidget(self.content_edit)
        content_group.setLayout(content_layout)
        layout.addWidget(content_group)

        evidence_group = QGroupBox("Evidence")
        evidence_layout = QVBoxLayout()
        self.evidence_list = QListWidget()
        self.evidence_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.evidence_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.evidence_list.customContextMenuRequested.connect(
            self._evidence_context_menu
        )
        self.evidence_list.itemDoubleClicked.connect(self._open_evidence)
        evidence_layout.addWidget(self.evidence_list)
        ev_btn_layout = QHBoxLayout()
        btn_add_file = QPushButton("Add File")
        btn_add_file.clicked.connect(self._add_file)
        btn_add_url = QPushButton("Add URL")
        btn_add_url.clicked.connect(self._add_url)
        btn_remove = QPushButton("Remove")
        btn_remove.clicked.connect(self._remove_evidence)
        ev_btn_layout.addWidget(btn_add_file)
        ev_btn_layout.addWidget(btn_add_url)
        ev_btn_layout.addWidget(btn_remove)
        evidence_layout.addLayout(ev_btn_layout)
        evidence_group.setLayout(evidence_layout)
        layout.addWidget(evidence_group)

        layout.addStretch()
        widget.setLayout(layout)
        self.setWidget(widget)
        self.clear()

    def show_node(self, node):
        self._node = node
        self.title_edit.blockSignals(True)
        self.title_edit.setText(node.title)
        self.title_edit.blockSignals(False)
        self.type_combo.blockSignals(True)
        self.type_combo.setCurrentIndex(
            ENTITY_NAMES.index(node.entity_type)
            if node.entity_type in ENTITY_NAMES
            else 0
        )
        self.type_combo.blockSignals(False)
        self.id_label.setText(node.id[:8] + "...")
        self.content_edit.blockSignals(True)
        self.content_edit.setPlainText(node.content)
        self.content_edit.blockSignals(False)
        self.evidence_list.clear()
        for ev in node.evidence:
            label = os.path.basename(ev) if os.path.exists(ev) else ev
            self.evidence_list.addItem(f"{label}\n{ev}")

    def clear(self):
        self._node = None
        self.title_edit.blockSignals(True)
        self.title_edit.setText("")
        self.title_edit.blockSignals(False)
        self.type_combo.blockSignals(True)
        self.type_combo.setCurrentIndex(0)
        self.type_combo.blockSignals(False)
        self.id_label.setText("-")
        self.content_edit.blockSignals(True)
        self.content_edit.setPlainText("")
        self.content_edit.blockSignals(False)
        self.evidence_list.clear()

    def _on_title_changed(self, text):
        if self._node:
            self._node.title = text
            self._node.update()

    def _on_type_changed(self, text):
        if self._node:
            self._node.entity_type = text
            self._node.prepareGeometryChange()
            self._node.update()

    def _on_content_changed(self):
        if self._node:
            self._node.content = self.content_edit.toPlainText()
            self._node.update()

    def _add_file(self):
        if not self._node:
            return
        files, _ = QFileDialog.getOpenFileNames(self, "Select Evidence Files")
        for f in files:
            self._node.evidence.append(f)
            self.evidence_list.addItem(f"{os.path.basename(f)}\n{f}")
        self._node._photo_cache.clear()
        self._node.update()

    def _add_url(self):
        if not self._node:
            return
        from src.ui.theme import dialog_palette

        pal = dialog_palette()
        bg = pal["bg"]
        surface = pal["surface"]
        border = pal["border"]
        text = pal["text"]
        radius = pal["radius"]
        dialog = QDialog(self)
        dialog.setWindowTitle("Add URL")
        dialog.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {text};
                border: 1px solid {border};
                border-radius: {radius};
            }}
            QLineEdit {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 5px;
            }}
            QPushButton {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 6px 16px;
                min-height: 24px;
            }}
            QPushButton:hover {{
                background-color: {border};
            }}
            QPushButton:pressed {{
                background-color: {text};
                color: {bg};
            }}
        """)
        dlg_layout = QVBoxLayout(dialog)
        line_edit = QLineEdit()
        line_edit.setPlaceholderText("https://example.com/file.pdf")
        dlg_layout.addWidget(line_edit)
        btn_hlay = QHBoxLayout()
        ok_btn = QPushButton("OK")
        ok_btn.clicked.connect(dialog.accept)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(dialog.reject)
        btn_hlay.addWidget(ok_btn)
        btn_hlay.addWidget(cancel_btn)
        dlg_layout.addLayout(btn_hlay)
        _center_dialog(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted and line_edit.text().strip():
            url = line_edit.text().strip()
            self._node.evidence.append(url)
            self.evidence_list.addItem(f"{url}\n{url}")
            self._node.update()

    def _remove_evidence(self):
        if not self._node:
            return
        for item in self.evidence_list.selectedItems():
            idx = self.evidence_list.row(item)
            if 0 <= idx < len(self._node.evidence):
                del self._node.evidence[idx]
            self.evidence_list.takeItem(idx)
        self._node._photo_cache.clear()
        self._node.update()

    def _evidence_context_menu(self, pos):
        item = self.evidence_list.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        delete_act = QAction("Delete", self)
        delete_act.triggered.connect(self._remove_evidence)
        menu.addAction(delete_act)
        menu.exec(self.evidence_list.viewport().mapToGlobal(pos))

    def _open_evidence(self, item):
        path = item.text().split("\n", 1)[-1]
        url = QUrl.fromLocalFile(path) if os.path.exists(path) else QUrl(path)
        QDesktopServices.openUrl(url)


class TransformPickerDialog(QDialog):
    """Searchable transform launcher.

    Maltego keeps transforms one right-click away, but large transform sets
    become hard to scan in a plain submenu.  This dialog keeps the same
    context-menu flow while adding incremental search and descriptions.
    """

    def __init__(self, transforms, parent=None, title="Run Transform"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(460, 420)
        self._transforms = list(transforms)
        self._rows = []
        self._selected = None

        from src.ui.theme import dialog_palette

        pal = dialog_palette()
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {pal["bg"]};
                color: {pal["text"]};
                border: 1px solid {pal["border"]};
                border-radius: {pal["radius"]};
            }}
            QLineEdit, QListWidget {{
                border-radius: {pal["radius"]};
                border: 1px solid {pal["border"]};
                background-color: {pal["surface"]};
                color: {pal["text"]};
                padding: 5px;
                selection-background-color: {pal["accent"]};
                selection-color: {pal["on_accent"]};
            }}
            QLineEdit:focus {{
                border: 1px solid {pal["accent"]};
            }}
            QListWidget::item {{
                padding: 6px 8px;
                border-radius: 4px;
            }}
            QListWidget::item:selected {{
                background-color: {pal["accent"]};
                color: {pal["on_accent"]};
            }}
            QLabel#transformDescription {{
                color: {pal["text_muted"]};
            }}
            QPushButton {{
                border-radius: {pal["radius"]};
                border: 1px solid {pal["border"]};
                background-color: {pal["surface"]};
                color: {pal["text"]};
                padding: 6px 16px;
                min-height: 24px;
            }}
            QPushButton:hover {{
                background-color: {pal["border"]};
                color: {pal["text"]};
            }}
            QPushButton:pressed {{
                background-color: {pal["accent"]};
                color: {pal["on_accent"]};
            }}
            QPushButton:disabled {{
                color: {pal["text_muted"]};
            }}
        """)

        layout = QVBoxLayout(self)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search transforms…")
        self.search_edit.setClearButtonEnabled(True)
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.setAlternatingRowColors(True)
        layout.addWidget(self.list_widget, 1)

        self.description = QLabel()
        self.description.setObjectName("transformDescription")
        self.description.setWordWrap(True)
        self.description.setMinimumHeight(54)
        layout.addWidget(self.description)

        button_layout = QHBoxLayout()
        button_layout.addStretch(1)
        self.run_button = QPushButton("Run")
        self.run_button.setDefault(True)
        cancel_button = QPushButton("Cancel")
        button_layout.addWidget(self.run_button)
        button_layout.addWidget(cancel_button)
        layout.addLayout(button_layout)

        self.search_edit.textChanged.connect(self._apply_filter)
        self.search_edit.returnPressed.connect(self._accept_current)
        self.list_widget.currentRowChanged.connect(self._show_description)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self._accept_current())
        self.run_button.clicked.connect(self._accept_current)
        cancel_button.clicked.connect(self.reject)
        self._apply_filter("")

    def _apply_filter(self, text):
        needle = (text or "").strip().lower()
        self.list_widget.clear()
        self._rows = []
        for tf in self._transforms:
            haystack = f"{tf.name} {tf.description}".lower()
            if needle and needle not in haystack:
                continue
            self.list_widget.addItem(tf.name)
            self._rows.append(tf)
        self.run_button.setEnabled(bool(self._rows))
        if self._rows:
            self.list_widget.setCurrentRow(0)
        else:
            self.description.setText("No transforms match your search.")

    def _show_description(self, row):
        if not (0 <= row < len(self._rows)):
            self.description.setText("")
            return
        tf = self._rows[row]
        output = tf.output_type or "Custom"
        details = [tf.description or "No description."]
        details.append(f"Output: {output}")
        if tf.relationship:
            details.append(f"Relationship: {tf.relationship}")
        self.description.setText("\n".join(details))

    def _accept_current(self):
        row = self.list_widget.currentRow()
        if not (0 <= row < len(self._rows)):
            return
        self._selected = self._rows[row]
        self.accept()

    def selected_transform(self):
        return self._selected


class GraphMiniMap(QWidget):
    """A compact overview of the graph with a draggable viewport frame."""

    def __init__(self, parent, graph):
        super().__init__(parent)
        self._graph = graph
        self._bounds = QRectF()
        self._scale = 1.0
        self._offset = QPointF()
        self._dragging = False
        self.setFixedSize(190, 130)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Minimap — click or drag to navigate")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event):
        del event
        from src.ui.theme import current_theme, get_palette

        pal = get_palette(current_theme())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        background = QColor(pal["surface"])
        background.setAlpha(232)
        painter.setBrush(QBrush(background))
        painter.setPen(QPen(QColor(pal["border"]), 1))
        painter.drawRoundedRect(outer, 7, 7)

        scene = self._graph.scene()
        if scene is None:
            return
        nodes = [
            item
            for item in scene.items()
            if isinstance(item, NodeItem) and item.isVisible()
        ]
        view_rect = self._graph.mapToScene(self._graph.viewport().rect()).boundingRect()
        if not nodes:
            self._bounds = QRectF()
            return

        scene_rect = QRectF()
        for node in nodes:
            scene_rect = scene_rect.united(node.sceneBoundingRect())
        bounds = scene_rect.united(view_rect)
        pad = max(bounds.width(), bounds.height()) * 0.05 + 8
        bounds = bounds.adjusted(-pad, -pad, pad, pad)
        inner = QRectF(self.rect()).adjusted(7, 7, -7, -7)
        if bounds.width() <= 0 or bounds.height() <= 0:
            return
        self._scale = min(
            inner.width() / bounds.width(), inner.height() / bounds.height()
        )
        self._offset = QPointF(
            inner.left() + (inner.width() - bounds.width() * self._scale) / 2.0,
            inner.top() + (inner.height() - bounds.height() * self._scale) / 2.0,
        )
        self._bounds = bounds

        def to_widget(point):
            return QPointF(
                self._offset.x() + (point.x() - bounds.left()) * self._scale,
                self._offset.y() + (point.y() - bounds.top()) * self._scale,
            )

        painter.setClipRect(inner)
        painter.setPen(Qt.PenStyle.NoPen)
        for node in nodes:
            rect = node.sceneBoundingRect()
            top_left = to_widget(rect.topLeft())
            bottom_right = to_widget(rect.bottomRight())
            color = QColor(node.color or ENTITY_COLORS.get(node.entity_type, "#636e72"))
            if node.isSelected():
                color = QColor(pal["accent"])
            painter.setBrush(QBrush(color))
            mapped = QRectF(top_left, bottom_right).normalized()
            painter.drawRect(
                QRectF(
                    mapped.x(),
                    mapped.y(),
                    max(1.0, mapped.width()),
                    max(1.0, mapped.height()),
                )
            )

        viewport = QRectF(
            to_widget(view_rect.topLeft()), to_widget(view_rect.bottomRight())
        ).normalized()
        viewport = viewport.intersected(inner)
        view_color = QColor(pal["accent"])
        view_color.setAlpha(32)
        painter.setBrush(QBrush(view_color))
        painter.setPen(QPen(QColor(pal["accent"]), 1.2))
        painter.drawRect(viewport)
        painter.setClipping(False)

    def _navigate(self, pos):
        if self._bounds.isNull() or self._scale <= 0:
            return
        scene_x = self._bounds.left() + (pos.x() - self._offset.x()) / self._scale
        scene_y = self._bounds.top() + (pos.y() - self._offset.y()) / self._scale
        self._graph.centerOn(scene_x, scene_y)
        self._graph.viewport().update()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._navigate(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self._navigate(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)


class GraphWidget(QGraphicsView):
    nodeAdded = Signal(object)
    edgeAdded = Signal(object)
    selectionChanged = Signal(object)
    graphChanged = Signal(str)

    # Manual zoom is clamped to this range so the graph can never be lost by
    # scrolling all the way in or out.  ``fit_to_view`` may go below the
    # minimum for very large graphs.
    ZOOM_MIN = 0.02
    ZOOM_MAX = 6.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(
            QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate
        )

        self._scene = QGraphicsScene(self)
        self._scene.setSceneRect(-5000, -5000, 10000, 10000)
        self.setScene(self._scene)
        self._scene.selectionChanged.connect(self._on_selection_changed)

        self._panning = False
        self._pan_start = QPointF()
        self._filter_text = ""
        self._filter_type = ""
        self._path_source = None

        # Lightweight clipboard used by Ctrl+C / Ctrl+V / Ctrl+D.  Keeping the
        # data inside the widget (instead of the system clipboard) preserves
        # node ids, colours and the internal edges of the copied subgraph.
        self._clipboard = None

        # Transient feedback drawn over the viewport.  It intentionally does
        # not create a QStatusBar, so it cannot change the window geometry.
        self._status_text = ""
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._clear_status)

        # Snapshot based undo/redo.  A full ``to_dict`` copy is cheap for the
        # graph sizes this canvas handles and keeps the commands trivial.
        self._undo_stack = []
        self._redo_stack = []
        self._undo_limit = 50
        self._undo_suspend = 0
        self._move_before_positions = None

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._accept_drops = True
        self.setAcceptDrops(True)

        self._minimap_enabled = True
        self._minimap = GraphMiniMap(self.viewport(), self)
        self._minimap.hide()
        self._minimap_timer = QTimer(self)
        self._minimap_timer.setSingleShot(True)
        self._minimap_timer.setInterval(50)
        self._minimap_timer.timeout.connect(self._minimap.update)
        self._scene.changed.connect(self._on_scene_changed)

        # Entity resolution: exact duplicates are merged after transforms by
        # default; fuzzy matches always require an explicit confirmation.
        self._auto_resolve_enabled = True
        self._resolution_config = DEFAULT_CONFIG

    def _on_scene_changed(self, *_args):
        if hasattr(self, "_minimap"):
            self._sync_minimap()

    def _sync_minimap(self):
        if not hasattr(self, "_minimap"):
            return
        visible = self._minimap_enabled and self._has_visible_nodes()
        self._minimap.setVisible(visible)
        if visible:
            self._position_minimap()
            self._minimap.raise_()
            self._schedule_minimap_update()
        else:
            self._minimap_timer.stop()

    def _schedule_minimap_update(self):
        if not self._minimap.isHidden() and not self._minimap_timer.isActive():
            self._minimap_timer.start()

    def _position_minimap(self):
        if not hasattr(self, "_minimap"):
            return
        margin = 14
        width = self._minimap.width()
        height = self._minimap.height()
        self._minimap.move(
            max(0, self.viewport().width() - width - margin),
            max(0, self.viewport().height() - height - margin),
        )

    def set_minimap_visible(self, visible: bool):
        self._minimap_enabled = bool(visible)
        self._sync_minimap()
        self.status_message("Minimap shown" if visible else "Minimap hidden")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_minimap()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        if hasattr(self, "_minimap"):
            self._schedule_minimap_update()

    def _has_nodes(self) -> bool:
        return any(isinstance(i, NodeItem) for i in self._scene.items())

    def _has_visible_nodes(self) -> bool:
        return any(
            isinstance(i, NodeItem) and i.isVisible() for i in self._scene.items()
        )

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        from src.ui.theme import current_theme, get_palette

        palette = get_palette(current_theme())

        bg = QColor(palette["graph_bg"])
        bg.setAlpha(0)
        painter.fillRect(rect, bg)

        dot = QColor(palette["border"])
        dot.setAlpha(90)
        grid = 40.0
        # Keep the number of dots bounded when the view is zoomed far out.
        cols = rect.width() / grid
        if cols > 260:
            grid *= max(1.0, cols / 260)
        left = rect.left() - (rect.left() % grid)
        top = rect.top() - (rect.top() % grid)
        points: list[QPointF] = []
        y = top
        while y < rect.bottom():
            x = left
            while x < rect.right():
                points.append(QPointF(x, y))
                x += grid
            y += grid
        if points:
            pen = QPen(dot, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPoints(QPolygonF(points))

    ZOOM_LABEL_SCALE = 0.55

    def _paint_zoom_labels(self, painter, scene_rect):
        if abs(self.transform().m11()) >= self.ZOOM_LABEL_SCALE:
            return

        scale = max(abs(self.transform().m11()), 1e-6)
        search_rect = scene_rect.adjusted(
            -120 / scale,
            -48 / scale,
            120 / scale,
            48 / scale,
        )
        nodes = [
            item
            for item in self._scene.items(
                search_rect,
                Qt.ItemSelectionMode.IntersectsItemBoundingRect,
                Qt.SortOrder.DescendingOrder,
                self.transform(),
            )
            if isinstance(item, NodeItem) and item.isVisible()
        ]
        if not nodes:
            return

        viewport = self.viewport().rect()
        title_font = _ui_font(9, bold=True)
        content_font = _ui_font(8)
        title_metrics = QFontMetrics(title_font)
        content_metrics = QFontMetrics(content_font)
        label_y = (
            NodeItem._ICON_TOP
            + NodeItem._ICON_SIZE
            + NodeItem._TEXT_GAP
            + QFontMetrics(_ui_font(NodeItem._TEXT_FONT_SIZE, bold=True)).height()
        )
        labels = []
        for node in nodes:
            anchor = self.mapFromScene(
                node.mapToScene(QPointF(node._width / 2, label_y))
            )
            if not viewport.adjusted(-32, -32, 32, 32).contains(anchor):
                continue
            title = node.title or node.entity_type
            content = (node.content or "").partition("\n")[0].strip()
            height = title_metrics.height() + 9
            if content:
                height += content_metrics.height()
            labels.append((node, anchor, title, content, height))

        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = _theme_colors()
        max_width = max(72, min(220, viewport.width() - 16))
        placed = []
        for node, anchor, title, content, height in sorted(
            labels, key=lambda entry: (entry[1].y(), entry[1].x())
        ):
            width = max_width
            for other_node, other_anchor, *_ in labels:
                if other_node is node:
                    continue
                if abs(anchor.y() - other_anchor.y()) < height:
                    distance = abs(anchor.x() - other_anchor.x())
                    if distance > 0:
                        width = min(width, max(72, distance - 8))

            title_line = title_metrics.elidedText(
                title, Qt.TextElideMode.ElideRight, width - 16
            )
            content_line = content_metrics.elidedText(
                content, Qt.TextElideMode.ElideRight, width - 16
            )
            x = max(
                viewport.left() + 8,
                min(anchor.x() - width / 2, viewport.right() - width - 8),
            )
            y = anchor.y() + 2
            candidate = QRectF(x, y, width, height)
            if candidate.bottom() > viewport.bottom() - 4:
                candidate.moveTop(anchor.y() - height - 2)
            while any(candidate.intersects(previous) for previous in placed):
                candidate.translate(0, height + 3)
                if candidate.bottom() > viewport.bottom() - 4:
                    candidate.moveTop(max(viewport.top() + 4, anchor.y() - height - 2))
                    break

            background = QColor(pal["card_bg"])
            background.setAlpha(244)
            painter.setBrush(QBrush(background))
            painter.setPen(QPen(QColor(pal["card_border"]), 1))
            painter.drawRoundedRect(candidate, 6, 6)
            painter.setPen(QPen(QColor(pal["card_title"])))
            painter.setFont(title_font)
            title_rect = QRectF(
                candidate.left() + 8,
                candidate.top() + 3,
                candidate.width() - 16,
                title_metrics.height(),
            )
            painter.drawText(title_rect, Qt.AlignmentFlag.AlignCenter, title_line)
            if content:
                painter.setFont(content_font)
                painter.setPen(QPen(QColor(pal["card_content"])))
                content_rect = QRectF(
                    candidate.left() + 8,
                    title_rect.bottom() + 1,
                    candidate.width() - 16,
                    content_metrics.height(),
                )
                painter.drawText(
                    content_rect, Qt.AlignmentFlag.AlignCenter, content_line
                )
            placed.append(candidate)
        painter.restore()

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        if not self._has_nodes():
            from src.ui.theme import current_theme, get_palette

            muted = QColor(get_palette(current_theme())["text_muted"])
            center = self.mapToScene(self.viewport().rect().center())
            painter.setPen(QPen(muted))
            painter.setFont(_ui_font(12, bold=True))
            title = QRectF(center.x() - 260, center.y() - 34, 520, 26)
            painter.drawText(
                title, Qt.AlignmentFlag.AlignCenter, "Empty investigation graph"
            )
            painter.setFont(_ui_font(9))
            hint = QRectF(center.x() - 260, center.y() - 4, 520, 44)
            painter.drawText(
                hint,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                "Drag an entity from the palette, or double-click the canvas\n"
                "to create one.  The MCP agent can also build the graph.",
            )
        else:
            self._paint_zoom_labels(painter, rect)
        self._paint_status_overlay(painter)

    def _clear_status(self):
        self._status_text = ""
        self._status_timer.stop()
        self.viewport().update()

    def _paint_status_overlay(self, painter):
        if not self._status_text:
            return
        from src.ui.theme import current_theme, get_palette

        pal = get_palette(current_theme())
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        viewport = self.viewport().rect()
        painter.setFont(_ui_font(9, bold=True))
        metrics = painter.fontMetrics()
        max_width = max(160, min(viewport.width() - 28, 680))
        text = metrics.elidedText(
            self._status_text,
            Qt.TextElideMode.ElideRight,
            max_width - 30,
        )
        width = min(max_width, metrics.horizontalAdvance(text) + 30)
        height = metrics.height() + 16
        x = float(viewport.left() + 14)
        y = float(viewport.bottom() - height - 14)
        chip = QRectF(x, y, width, height)
        background = QColor(pal["surface"])
        background.setAlpha(238)
        painter.setBrush(QBrush(background))
        painter.setPen(QPen(QColor(pal["border"]), 1))
        painter.drawRoundedRect(chip, 7, 7)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(pal["accent"])))
        painter.drawRoundedRect(QRectF(x + 1.5, y + 6, 3, height - 12), 1.5, 1.5)
        painter.setPen(QPen(QColor(pal["text"])))
        painter.drawText(
            chip.adjusted(16, 0, -8, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text,
        )
        painter.restore()

    def fit_to_view(self, margin: float = 80.0) -> bool:
        if not self._has_nodes():
            return False
        bounds = self._scene.itemsBoundingRect()
        if bounds.isNull():
            return False
        bounds = bounds.adjusted(-margin, -margin, margin, margin)
        self.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        if hasattr(self, "_minimap"):
            self._minimap.update()
        return True

    def _dropped_graph_file(self, mime):
        """Return the first local path in a drop that is a supported graph file."""
        if not mime.hasUrls():
            return None
        from src.modules.graph_io import GRAPH_FILE_SUFFIXES

        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if Path(path).suffix.lower() in GRAPH_FILE_SUFFIXES:
                return path
        return None

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            if self._dropped_graph_file(mime) is not None:
                event.acceptProposedAction()
            else:
                event.ignore()
            return
        if mime.hasText() and mime.text() in ENTITY_NAMES:
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            if self._dropped_graph_file(mime) is not None:
                event.acceptProposedAction()
            else:
                event.ignore()
            return
        if mime.hasText() and mime.text() in ENTITY_NAMES:
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        path = self._dropped_graph_file(event.mimeData())
        if path is not None:
            self.load_graph_path(path)
            event.acceptProposedAction()
            return
        etype = event.mimeData().text()
        if etype in ENTITY_NAMES:
            scene_pos = self.mapToScene(event.position().toPoint())
            self._add_default_node(scene_pos, etype)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def load_graph_path(self, path):
        """Load a supported graph file into the canvas and frame it.

        Used both by drag & drop and, indirectly, by the import action.
        Returns ``True`` on success.
        """
        from src.modules.graph_io import load_graph_file

        name = Path(path).name
        try:
            data = load_graph_file(path)
        except Exception as e:  # noqa: BLE001 - surface any loader error to the user
            self.status_message(f"Failed to load {name}: {e}")
            return False
        self.push_undo_state()
        self.from_dict(data)
        self.fit_to_view()
        nodes = sum(1 for i in self._scene.items() if isinstance(i, NodeItem))
        edges = sum(1 for i in self._scene.items() if isinstance(i, EdgeItem))
        self.status_message(
            f"Loaded {nodes} node{'s' if nodes != 1 else ''} · "
            f"{edges} edge{'s' if edges != 1 else ''} from {name}"
        )
        return True

    def set_filter(self, text: str):
        """Filter nodes by free text (title / type / content)."""
        self._filter_text = (text or "").lower().strip()
        return self._apply_filters()

    def set_type_filter(self, entity_type: str):
        """Filter nodes by entity type; ``All Types`` / empty clears it."""
        if not entity_type or entity_type == "All Types":
            self._filter_type = ""
        else:
            self._filter_type = entity_type
        return self._apply_filters()

    def clear_filters(self):
        self._filter_text = ""
        self._filter_type = ""
        return self._apply_filters()

    def _apply_filters(self):
        """Hide nodes that fail either filter and any now-dangling edges."""
        nodes = [i for i in self._scene.items() if isinstance(i, NodeItem)]
        visible = 0
        for item in nodes:
            match = True
            if self._filter_text:
                haystack = f"{item.title}\n{item.entity_type}\n{item.content}".lower()
                match = self._filter_text in haystack
            if match and self._filter_type:
                match = item.entity_type == self._filter_type
            item.setVisible(match)
            visible += int(match)
        for item in self._scene.items():
            if isinstance(item, EdgeItem):
                item.setVisible(item.source.isVisible() and item.target.isVisible())
        self._scene.update()
        self._sync_minimap()
        return visible, len(nodes)

    def _update_summary(self):
        """Compatibility hook; status text no longer lives in the canvas layout."""
        return None

    def _on_selection_changed(self):
        selected = self._scene.selectedItems()
        nodes = [i for i in selected if isinstance(i, NodeItem)]
        if len(nodes) == 1:
            self.selectionChanged.emit(nodes[0])
        else:
            self.selectionChanged.emit(None)
        if hasattr(self, "_minimap") and self._minimap.isVisible():
            self._minimap.update()

    def _open_url(self, url: QUrl):
        if not QDesktopServices.openUrl(url):
            self.status_message("Could not open the selected location or file")

    def _add_local_open_actions(self, menu: QMenu, label: str, paths: list[str]):
        def add_action(parent, text, path):
            action = QAction(text, parent)
            action.setToolTip(path)
            action.triggered.connect(
                lambda checked=False, target=path: self._open_url(
                    QUrl.fromLocalFile(target)
                )
            )
            parent.addAction(action)

        if len(paths) == 1:
            add_action(menu, label, paths[0])
            return
        submenu = QMenu(label, menu)
        for path in paths:
            add_action(submenu, Path(path).name or path, path)
        menu.addMenu(submenu)

    def _build_node_open_menu(self, node: NodeItem) -> QMenu | None:
        map_urls = _map_urls(node) if node.entity_type == "Geolocation" else []
        local_files = _local_node_files(node)
        image_files = [path for path in local_files if _is_image_path(path)]
        document_files = (
            [path for path in local_files if path not in image_files]
            if node.entity_type == "Document"
            else []
        )
        if not map_urls and not image_files and not document_files:
            return None

        open_menu = QMenu("Open", self)
        if map_urls:
            maps_menu = QMenu("Open in Maps", open_menu)
            for label, target in map_urls:
                action = QAction(label, maps_menu)
                action.triggered.connect(
                    lambda checked=False, url=target: self._open_url(QUrl(url))
                )
                maps_menu.addAction(action)
            open_menu.addMenu(maps_menu)
        if image_files:
            self._add_local_open_actions(
                open_menu, "Open Image in System Viewer", image_files
            )
        if document_files:
            self._add_local_open_actions(
                open_menu, "Open File in System Viewer", document_files
            )
        return open_menu

    def _show_context_menu(self, pos):
        scene_pos = self.mapToScene(pos)
        item = self._scene.itemAt(scene_pos, self.transform())
        menu = QMenu(self)

        undo_action = QAction("Undo", self)
        undo_action.setShortcut("Ctrl+Z")
        undo_action.setEnabled(bool(self._undo_stack))
        undo_action.triggered.connect(self.undo)
        menu.addAction(undo_action)
        redo_action = QAction("Redo", self)
        redo_action.setShortcut("Ctrl+Shift+Z")
        redo_action.setEnabled(bool(self._redo_stack))
        redo_action.triggered.connect(self.redo)
        menu.addAction(redo_action)
        menu.addSeparator()

        if isinstance(item, EdgeItem):
            label_action = QAction("Edit Edge\u2026", self)
            label_action.triggered.connect(lambda: self.edit_edge_label(item))
            menu.addAction(label_action)

            style_menu = QMenu("Style", self)
            style_group = QActionGroup(self)
            style_group.setExclusive(True)
            for sname in EDGE_STYLES:
                act = QAction(EDGE_STYLES[sname]["label"], self)
                act.setCheckable(True)
                act.setChecked(item.style == sname)
                act.triggered.connect(
                    lambda checked, n=item, s=sname: self._set_edge_style(n, s)
                )
                style_group.addAction(act)
                style_menu.addAction(act)
            menu.addMenu(style_menu)
            menu.addSeparator()
            delete_action = QAction("Delete Edge", self)
            delete_action.triggered.connect(lambda: self.remove_edge(item))
            menu.addAction(delete_action)
        elif isinstance(item, NodeItem):
            # Right-clicking an unselected node should act on that node, not
            # on a stale selection elsewhere in the graph.
            selected_nodes = self._selected_nodes()
            if item not in selected_nodes:
                self._scene.clearSelection()
                item.setSelected(True)
                selected_nodes = [item]
            multi = len(selected_nodes) > 1

            if multi:
                header = QAction(f"{len(selected_nodes)} nodes selected", self)
                header.setEnabled(False)
                menu.addAction(header)

            edit_action = QAction("Edit Node\u2026", self)
            edit_action.triggered.connect(lambda: self.edit_node(item))
            menu.addAction(edit_action)

            open_menu = self._build_node_open_menu(item)
            if open_menu is not None:
                menu.addMenu(open_menu)
                menu.addSeparator()

            duplicate_action = QAction("Duplicate", self)
            duplicate_action.setShortcut("Ctrl+D")
            duplicate_action.triggered.connect(self.duplicate_selection)
            menu.addAction(duplicate_action)
            copy_action = QAction("Copy", self)
            copy_action.setShortcut("Ctrl+C")
            copy_action.triggered.connect(self.copy_selection)
            menu.addAction(copy_action)
            cut_action = QAction("Cut", self)
            cut_action.setShortcut("Ctrl+X")
            cut_action.triggered.connect(self.cut_selection)
            menu.addAction(cut_action)

            center_action = QAction("Center on Node", self)
            center_action.triggered.connect(lambda: self.center_on_node(item))
            menu.addAction(center_action)

            color_action = QAction("Set Color\u2026", self)
            color_action.triggered.connect(lambda: self.set_node_color(item))
            menu.addAction(color_action)
            if item.color:
                reset_color_action = QAction("Reset Color", self)
                reset_color_action.triggered.connect(
                    lambda: self.reset_node_color(item)
                )
                menu.addAction(reset_color_action)
            menu.addSeparator()

            analysis_menu = QMenu("Analysis", self)
            sp_action = QAction("Shortest Path", self)
            sp_action.triggered.connect(lambda: self._start_shortest_path(item))
            analysis_menu.addAction(sp_action)
            cent_action = QAction("Show Centrality", self)
            cent_action.triggered.connect(self._show_centrality)
            analysis_menu.addAction(cent_action)
            cluster_action = QAction("Detect Communities", self)
            cluster_action.triggered.connect(self._detect_communities)
            analysis_menu.addAction(cluster_action)
            menu.addMenu(analysis_menu)

            resolution_menu = QMenu("Entity Resolution", self)
            find_duplicates = QAction("Find Duplicates\u2026", self)
            find_duplicates.triggered.connect(
                lambda checked=False: self.run_entity_resolution(False)
            )
            resolution_menu.addAction(find_duplicates)
            find_in_selection = QAction("Find Duplicates in Selection\u2026", self)
            find_in_selection.triggered.connect(
                lambda checked=False: self.run_entity_resolution(True)
            )
            resolution_menu.addAction(find_in_selection)
            auto_resolve = QAction("Auto-merge Exact Duplicates", self)
            auto_resolve.triggered.connect(
                lambda checked=False: self.auto_merge_exact_duplicates()
            )
            resolution_menu.addAction(auto_resolve)
            auto_after = QAction("Auto-resolve after Transforms", self)
            auto_after.setCheckable(True)
            auto_after.setChecked(self._auto_resolve_enabled)
            auto_after.toggled.connect(self.set_auto_resolve_enabled)
            resolution_menu.addAction(auto_after)
            if multi:
                merge_selected_action = QAction(
                    f"Merge {len(selected_nodes)} Selected Nodes", self
                )
                merge_selected_action.triggered.connect(
                    lambda checked=False: self.merge_selected_entities()
                )
                resolution_menu.addAction(merge_selected_action)
            menu.addMenu(resolution_menu)

            selection_menu = QMenu("Select", self)
            connected_action = QAction("Connected Nodes", self)
            connected_action.triggered.connect(self.select_connected)
            selection_menu.addAction(connected_action)
            same_type_action = QAction("Same Type", self)
            same_type_action.triggered.connect(self.select_same_type)
            selection_menu.addAction(same_type_action)
            invert_action = QAction("Invert Selection", self)
            invert_action.triggered.connect(self.invert_selection)
            selection_menu.addAction(invert_action)
            select_all_action = QAction("All Nodes", self)
            select_all_action.setShortcut("Ctrl+A")
            select_all_action.triggered.connect(self.select_all_nodes)
            selection_menu.addAction(select_all_action)
            menu.addMenu(selection_menu)

            transforms = self._transforms_for_nodes(selected_nodes)
            if transforms:
                tx_menu = QMenu("\u26a1 Transforms", self)
                picker_label = (
                    f"Search Transforms on {len(selected_nodes)} Nodes\u2026"
                    if multi
                    else "Search Transforms\u2026"
                )
                picker_action = QAction(picker_label, self)
                picker_action.triggered.connect(
                    lambda checked=False, nodes=list(selected_nodes): (
                        self.run_transform_picker(nodes)
                    )
                )
                tx_menu.addAction(picker_action)
                tx_menu.addSeparator()
                for tf in transforms:
                    act = QAction(f"  {tf.name}", self)
                    act.setToolTip(tf.description)
                    act.triggered.connect(
                        lambda checked, nodes=list(selected_nodes), t=tf: (
                            self._execute_transform(nodes, t)
                        )
                    )
                    tx_menu.addAction(act)
                menu.addMenu(tx_menu)

            if multi:
                arrange_menu = QMenu("Arrange", self)
                align_menu = QMenu("Align", self)
                for mode, label in (
                    ("left", "Left Edges"),
                    ("hcenter", "Horizontal Centers"),
                    ("right", "Right Edges"),
                    ("top", "Top Edges"),
                    ("vcenter", "Vertical Centers"),
                    ("bottom", "Bottom Edges"),
                ):
                    act = QAction(label, self)
                    act.triggered.connect(
                        lambda checked=False, m=mode: self.align_selected(m)
                    )
                    align_menu.addAction(act)
                arrange_menu.addMenu(align_menu)
                distribute_menu = QMenu("Distribute", self)
                for axis, label in (
                    ("horizontal", "Horizontally"),
                    ("vertical", "Vertically"),
                ):
                    act = QAction(label, self)
                    act.triggered.connect(
                        lambda checked=False, a=axis: self.distribute_selected(a)
                    )
                    distribute_menu.addAction(act)
                arrange_menu.addMenu(distribute_menu)
                connect_menu = QMenu("Connect Selected", self)
                sequence_action = QAction("In Sequence", self)
                sequence_action.triggered.connect(
                    lambda checked=False: self.connect_selected("sequence")
                )
                connect_menu.addAction(sequence_action)
                all_pairs_action = QAction("All Pairs", self)
                all_pairs_action.triggered.connect(
                    lambda checked=False: self.connect_selected("all")
                )
                connect_menu.addAction(all_pairs_action)
                arrange_menu.addMenu(connect_menu)
                menu.addMenu(arrange_menu)

            menu.addSeparator()

            delete_action = QAction("Delete Selection", self)
            delete_action.setShortcut("Delete")
            delete_action.triggered.connect(self.delete_selection)
            menu.addAction(delete_action)
        else:
            add_menu = QMenu("Add", self)
            for etype in ENTITY_NAMES:
                sym = ENTITY_SYMBOLS.get(etype, "")
                act = QAction(f"{sym} {etype}", self)
                act.triggered.connect(
                    lambda checked, t=etype: self._add_default_node(scene_pos, t)
                )
                add_menu.addAction(act)
            menu.addMenu(add_menu)
            add_custom_action = QAction("Add Node\u2026", self)
            add_custom_action.triggered.connect(
                lambda checked=False: self.quick_add_node(scene_pos)
            )
            menu.addAction(add_custom_action)

            paste_action = QAction("Paste", self)
            paste_action.setShortcut("Ctrl+V")
            paste_action.setEnabled(self._clipboard is not None)
            paste_action.triggered.connect(
                lambda checked=False: self.paste_clipboard(scene_pos)
            )
            menu.addAction(paste_action)

            selection_menu = QMenu("Select", self)
            select_all_action = QAction("All Nodes", self)
            select_all_action.setShortcut("Ctrl+A")
            select_all_action.triggered.connect(self.select_all_nodes)
            selection_menu.addAction(select_all_action)
            invert_action = QAction("Invert Selection", self)
            invert_action.triggered.connect(self.invert_selection)
            selection_menu.addAction(invert_action)
            menu.addMenu(selection_menu)

            menu.addSeparator()
            analysis_all = QMenu("Global Analysis", self)
            cent_action = QAction("Show Centrality", self)
            cent_action.triggered.connect(self._show_centrality)
            analysis_all.addAction(cent_action)
            cluster_action = QAction("Detect Communities", self)
            cluster_action.triggered.connect(self._detect_communities)
            analysis_all.addAction(cluster_action)
            dup_action = QAction("Find Duplicate Entities\u2026", self)
            dup_action.triggered.connect(
                lambda checked=False: self.run_entity_resolution(False)
            )
            analysis_all.addAction(dup_action)
            auto_dup_action = QAction("Auto-merge Exact Duplicates", self)
            auto_dup_action.triggered.connect(
                lambda checked=False: self.auto_merge_exact_duplicates()
            )
            analysis_all.addAction(auto_dup_action)
            menu.addMenu(analysis_all)

        menu.addSeparator()
        view_menu = QMenu("View", self)
        fit_act = QAction("Fit to View", self)
        fit_act.triggered.connect(lambda: self.fit_to_view())
        fit_selection_act = QAction("Fit Selection", self)
        fit_selection_act.setEnabled(bool(self._selected_nodes()))
        fit_selection_act.triggered.connect(lambda: self.fit_selection())
        zin_act = QAction("Zoom In", self)
        zin_act.triggered.connect(self.zoom_in)
        zout_act = QAction("Zoom Out", self)
        zout_act.triggered.connect(self.zoom_out)
        reset_act = QAction("Reset Zoom", self)
        reset_act.triggered.connect(self.reset_zoom)
        minimap_act = QAction("Minimap", self)
        minimap_act.setCheckable(True)
        minimap_act.setChecked(self._minimap_enabled)
        minimap_act.triggered.connect(self.set_minimap_visible)
        for action in (
            fit_act,
            fit_selection_act,
            zin_act,
            zout_act,
            reset_act,
        ):
            view_menu.addAction(action)
        view_menu.addSeparator()
        view_menu.addAction(minimap_act)
        menu.addMenu(view_menu)

        menu.exec(self.viewport().mapToGlobal(pos))

    def _current_zoom(self) -> float:
        return self.transform().m11() or 1.0

    def _zoom_by(self, factor: float):
        """Scale by ``factor`` while staying inside the manual zoom range."""
        current = self._current_zoom()
        target = current * factor
        if current >= self.ZOOM_MIN and target < self.ZOOM_MIN:
            target = self.ZOOM_MIN
        elif current <= self.ZOOM_MAX and target > self.ZOOM_MAX:
            target = self.ZOOM_MAX
        factor = target / current
        if abs(factor - 1.0) > 1e-9:
            self.scale(factor, factor)
            if hasattr(self, "_minimap"):
                self._minimap.update()

    def zoom_in(self):
        self._zoom_by(1.25)
        self.status_message(f"Zoom {int(self._current_zoom() * 100)}%")

    def zoom_out(self):
        self._zoom_by(1 / 1.25)
        self.status_message(f"Zoom {int(self._current_zoom() * 100)}%")

    def reset_zoom(self):
        self.resetTransform()
        self.fit_to_view()
        self.status_message("Zoom reset")

    def center_on_node(self, node: NodeItem):
        """Scroll the view so ``node`` is centred without changing zoom."""
        self.centerOn(node)
        node.setSelected(True)

    def focus_search(self):
        """Move keyboard focus to the graph search box (Ctrl+F)."""
        top = self.window()
        if top is None:
            return
        edit = top.findChild(QLineEdit, "graphSearchEdit")
        if edit is not None:
            edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
            edit.selectAll()

    def select_all_nodes(self):
        for item in self._scene.items():
            if isinstance(item, NodeItem) and item.isVisible():
                item.setSelected(True)
        self.status_message("Selected all visible nodes")

    def _selected_nodes(self):
        return [i for i in self._scene.selectedItems() if isinstance(i, NodeItem)]

    def _selected_edges(self):
        return [i for i in self._scene.selectedItems() if isinstance(i, EdgeItem)]

    def _visible_nodes(self):
        return [
            i for i in self._scene.items() if isinstance(i, NodeItem) and i.isVisible()
        ]

    def select_connected(self):
        selected = set(self._selected_nodes())
        if not selected:
            self.status_message("Select a node to expand its neighbourhood")
            return 0
        expanded = set(selected)
        for edge in self._scene.items():
            if not isinstance(edge, EdgeItem) or not edge.isVisible():
                continue
            if edge.source in selected and edge.target.isVisible():
                expanded.add(edge.target)
            if edge.target in selected and edge.source.isVisible():
                expanded.add(edge.source)
        for node in expanded:
            node.setSelected(True)
        self.status_message(
            f"Selected {len(expanded)} connected node"
            f"{'s' if len(expanded) != 1 else ''}"
        )
        return len(expanded)

    def select_same_type(self):
        selected = self._selected_nodes()
        if not selected:
            self.status_message("Select a node to match its type")
            return 0
        types = {node.entity_type for node in selected}
        matched = [node for node in self._visible_nodes() if node.entity_type in types]
        self._scene.clearSelection()
        for node in matched:
            node.setSelected(True)
        self.status_message(
            f"Selected {len(matched)} {', '.join(sorted(types))} node"
            f"{'s' if len(matched) != 1 else ''}"
        )
        return len(matched)

    def invert_selection(self):
        visible = self._visible_nodes()
        selected = set(self._selected_nodes())
        self._scene.clearSelection()
        for node in visible:
            if node not in selected:
                node.setSelected(True)
        count = len(self._selected_nodes())
        self.status_message(f"Selected {count} node{'s' if count != 1 else ''}")
        return count

    def delete_selection(self):
        nodes = self._selected_nodes()
        edges = self._selected_edges()
        if not nodes and not edges:
            self.status_message("Nothing selected")
            return False
        self.push_undo_state()
        for edge in edges:
            if edge.scene() is self._scene:
                self._remove_edge_now(edge)
        for node in nodes:
            if node.scene() is self._scene:
                self._remove_node_now(node)
        self.status_message(
            f"Deleted {len(nodes)} node{'s' if len(nodes) != 1 else ''} · "
            f"{len(edges)} edge{'s' if len(edges) != 1 else ''}"
        )
        return True

    def copy_selection(self):
        nodes = self._selected_nodes()
        if not nodes:
            self.status_message("Select one or more nodes to copy")
            return False
        selected_ids = {node.id for node in nodes}
        data = self.to_dict()
        node_records = [
            copy.deepcopy(record)
            for record in data["nodes"]
            if record["id"] in selected_ids
        ]
        edge_records = [
            copy.deepcopy(record)
            for record in data["edges"]
            if record["source"] in selected_ids and record["target"] in selected_ids
        ]
        if not node_records:
            return False
        min_x = min(record["x"] for record in node_records)
        min_y = min(record["y"] for record in node_records)
        for record in node_records:
            record["x"] -= min_x
            record["y"] -= min_y
        self._clipboard = {
            "nodes": node_records,
            "edges": edge_records,
            "origin": (min_x, min_y),
            "pastes": 0,
        }
        self.status_message(
            f"Copied {len(node_records)} node"
            f"{'s' if len(node_records) != 1 else ''} · "
            f"{len(edge_records)} edge{'s' if len(edge_records) != 1 else ''}"
        )
        return True

    def cut_selection(self):
        nodes = self._selected_nodes()
        edges = self._selected_edges()
        if not nodes and not edges:
            self.status_message("Nothing selected")
            return False
        if nodes and not self.copy_selection():
            return False
        self.push_undo_state()
        for edge in edges:
            if edge.scene() is self._scene:
                self._remove_edge_now(edge)
        for node in nodes:
            if node.scene() is self._scene:
                self._remove_node_now(node)
        if nodes:
            self.status_message(
                f"Cut {len(nodes)} node{'s' if len(nodes) != 1 else ''}"
            )
        else:
            self.status_message(
                f"Cut {len(edges)} edge{'s' if len(edges) != 1 else ''}"
            )
        return True

    def paste_clipboard(self, scene_pos=None):
        if not self._clipboard:
            self.status_message("Clipboard is empty")
            return []
        clip = self._clipboard
        if scene_pos is None:
            offset = 40 * (int(clip.get("pastes", 0)) + 1)
            base = QPointF(
                float(clip["origin"][0]) + offset,
                float(clip["origin"][1]) + offset,
            )
        else:
            base = QPointF(scene_pos)
        clip["pastes"] = int(clip.get("pastes", 0)) + 1
        self.push_undo_state()
        self._scene.clearSelection()
        node_map = {}
        pasted_nodes = []
        for record in clip["nodes"]:
            node = self._add_node_now(
                base + QPointF(record.get("x", 0), record.get("y", 0)),
                record.get("entity_type", "Custom"),
            )
            node.title = record.get("title", "Node")
            node.content = record.get("content", "")
            node.evidence = list(record.get("evidence", []))
            node.color = record.get("color")
            node.prepareGeometryChange()
            node._width = int(record.get("width", node._width))
            node._height = max(
                int(record.get("height", node._height)),
                node._height_for_content(node.content, node._width),
            )
            node.update()
            node_map[record["id"]] = node
            pasted_nodes.append(node)

        pasted_edges = []
        for record in clip["edges"]:
            source = node_map.get(record.get("source"))
            target = node_map.get(record.get("target"))
            if source is None or target is None:
                continue
            edge = self._add_edge_now(
                source,
                target,
                record.get("source_port", "right"),
                record.get("target_port", "left"),
            )
            edge.label = record.get("label", "")
            edge.relationship_type = record.get("relationship_type", "")
            edge.style = record.get("style", "normal")
            edge.setPen(edge._make_pen())
            edge.update()
            pasted_edges.append(edge)

        for node in pasted_nodes:
            node.setSelected(True)
        self.status_message(
            f"Pasted {len(pasted_nodes)} node"
            f"{'s' if len(pasted_nodes) != 1 else ''} · "
            f"{len(pasted_edges)} edge{'s' if len(pasted_edges) != 1 else ''}"
        )
        return pasted_nodes

    def duplicate_selection(self):
        if not self.copy_selection():
            return []
        return self.paste_clipboard()

    def fit_selection(self, margin: float = 80.0) -> bool:
        nodes = self._selected_nodes()
        if not nodes:
            self.status_message("Select nodes to frame")
            return False
        bounds = QRectF()
        for node in nodes:
            bounds = bounds.united(node.sceneBoundingRect())
        if bounds.isNull():
            return False
        bounds = bounds.adjusted(-margin, -margin, margin, margin)
        self.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        if hasattr(self, "_minimap"):
            self._minimap.update()
        self.status_message(f"Framed {len(nodes)} node{'s' if len(nodes) != 1 else ''}")
        return True

    def align_selected(self, mode):
        nodes = self._selected_nodes()
        if len(nodes) < 2:
            self.status_message("Select at least two nodes to align")
            return False
        left = min(node.pos().x() for node in nodes)
        right = max(node.pos().x() + node._width for node in nodes)
        top = min(node.pos().y() for node in nodes)
        bottom = max(node.pos().y() + node._height for node in nodes)
        center_x = (left + right) / 2.0
        center_y = (top + bottom) / 2.0
        self.push_undo_state()
        for node in nodes:
            x, y = node.pos().x(), node.pos().y()
            if mode == "left":
                x = left
            elif mode == "hcenter":
                x = center_x - node._width / 2.0
            elif mode == "right":
                x = right - node._width
            elif mode == "top":
                y = top
            elif mode == "vcenter":
                y = center_y - node._height / 2.0
            elif mode == "bottom":
                y = bottom - node._height
            node.setPos(x, y)
        labels = {
            "left": "left",
            "hcenter": "horizontally centered",
            "right": "right",
            "top": "top",
            "vcenter": "vertically centered",
            "bottom": "bottom",
        }
        self.status_message(f"Aligned {len(nodes)} nodes {labels.get(mode, mode)}")
        return True

    def distribute_selected(self, axis="horizontal"):
        nodes = self._selected_nodes()
        if len(nodes) < 3:
            self.status_message("Select at least three nodes to distribute")
            return False
        horizontal = axis != "vertical"

        def center(node):
            if horizontal:
                return node.pos().x() + node._width / 2.0
            return node.pos().y() + node._height / 2.0

        ordered = sorted(nodes, key=center)
        first = center(ordered[0])
        last = center(ordered[-1])
        if abs(last - first) < 1e-6:
            self.status_message("Nodes overlap; nothing to distribute")
            return False
        step = (last - first) / (len(ordered) - 1)
        self.push_undo_state()
        for index, node in enumerate(ordered[1:-1], start=1):
            target = first + step * index
            if horizontal:
                node.setPos(QPointF(target - node._width / 2.0, node.pos().y()))
            else:
                node.setPos(QPointF(node.pos().x(), target - node._height / 2.0))
        self.status_message(
            f"Distributed {len(nodes)} nodes "
            f"{'horizontally' if horizontal else 'vertically'}"
        )
        return True

    def connect_selected(self, mode="sequence"):
        nodes = self._selected_nodes()
        if len(nodes) < 2:
            self.status_message("Select at least two nodes to connect")
            return 0
        ordered = sorted(
            nodes,
            key=lambda node: (
                node.pos().y() + node._height / 2.0,
                node.pos().x() + node._width / 2.0,
            ),
        )
        if mode == "sequence":
            pairs = list(zip(ordered, ordered[1:]))
        else:
            pairs = []
            for i, source in enumerate(ordered):
                for target in ordered[i + 1 :]:
                    pairs.append((source, target))
        existing = {
            frozenset((edge.source.id, edge.target.id))
            for edge in self._scene.items()
            if isinstance(edge, EdgeItem)
        }
        new_pairs = [
            (source, target)
            for source, target in pairs
            if frozenset((source.id, target.id)) not in existing
        ]
        if not new_pairs:
            self.status_message("Selected nodes are already connected")
            return 0
        self.push_undo_state()
        for source, target in new_pairs:
            self._add_edge_now(source, target)
        self.status_message(
            f"Connected {len(new_pairs)} pair{'s' if len(new_pairs) != 1 else ''}"
        )
        return len(new_pairs)

    def quick_add_node(self, scene_pos, entity_type="Custom"):
        dialog = NodeEditDialog("", "", entity_type, [], self)
        dialog.setWindowTitle("Add Node")

        def create(title, content, etype, evidence):
            node = self.add_node(scene_pos, etype)
            node.title = title.strip() or f"New {etype}"
            node.content = content
            node.evidence = list(evidence)
            node.prepareGeometryChange()
            node.update()
            self._scene.clearSelection()
            node.setSelected(True)
            self.centerOn(node)
            self.status_message(f"Added {node.title}")

        dialog.data_ready.connect(create)
        _center_dialog(dialog)
        dialog.show()

    def _add_default_node(self, scene_pos, entity_type):
        node = self.add_node(scene_pos, entity_type)
        node.title = f"New {entity_type}"
        node.update()
        self._scene.clearSelection()
        node.setSelected(True)
        self.centerOn(node)
        self.status_message(f"Added {node.title}")
        return node

    def _transforms_for_nodes(self, nodes):
        controller = getattr(self, "_transform_controller", None)
        if controller is None or not nodes:
            return []
        first = {tf.name: tf for tf in controller.get_transforms(nodes[0])}
        for node in nodes[1:]:
            available = {tf.name for tf in controller.get_transforms(node)}
            first = {
                name: transform
                for name, transform in first.items()
                if name in available
            }
        return list(first.values())

    def run_transform_picker(self, nodes=None):
        controller = getattr(self, "_transform_controller", None)
        if controller is None:
            return False
        selected = list(self._selected_nodes() if nodes is None else nodes)
        if not selected:
            self.status_message("Select a node before running a transform")
            return False
        transforms = self._transforms_for_nodes(selected)
        if not transforms:
            self.status_message("No transform is available for this selection")
            return False
        label = (
            f"Run Transform on {len(selected)} Nodes"
            if len(selected) > 1
            else "Run Transform"
        )
        dialog = TransformPickerDialog(transforms, self, label)
        _center_dialog(dialog)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        transform = dialog.selected_transform()
        if transform is None:
            return False
        self._execute_transform(selected, transform)
        return True

    def _execute_transform(self, nodes, transform):
        controller = getattr(self, "_transform_controller", None)
        nodes = list(nodes or [])
        if controller is None or not nodes:
            return
        execute_many = getattr(controller, "execute_many", None)
        if len(nodes) > 1 and callable(execute_many):
            execute_many(nodes, transform)
        elif len(nodes) > 1:
            for node in nodes:
                controller.execute(node, transform)
        else:
            controller.execute(nodes[0], transform)

    def edit_node(self, node: NodeItem):
        dialog = NodeEditDialog(
            node.title, node.content, node.entity_type, node.evidence, self
        )
        dialog.data_ready.connect(
            lambda title, content, etype, ev: self._on_node_edited(
                node, title, content, etype, ev
            )
        )
        _center_dialog(dialog)
        dialog.show()

    def _on_node_edited(self, node, title, content, entity_type, evidence):
        if (
            node.title,
            node.content,
            node.entity_type,
            node.evidence,
        ) == (title, content, entity_type, evidence):
            return
        self.push_undo_state()
        node.title = title
        node.content = content
        node.entity_type = entity_type
        node.evidence = evidence
        node._photo_cache.clear()
        node.prepareGeometryChange()
        node.update()
        self._emit_graph_changed("node_edited")

    def set_node_color(self, node: NodeItem):
        current = (
            QColor(node.color)
            if node.color
            else QColor(ENTITY_COLORS.get(node.entity_type, "#636e72"))
        )
        color = QColorDialog.getColor(current, self, "Node Color")
        if color.isValid() and color.name() != node.color:
            self.push_undo_state()
            node.color = color.name()
            node.update()

    def reset_node_color(self, node: NodeItem):
        if node.color is None:
            return
        self.push_undo_state()
        node.color = None
        node.update()

    def _set_edge_style(self, edge, style):
        style = style if style in EDGE_STYLES else "normal"
        if edge.style == style:
            return
        self.push_undo_state()
        edge.style = style
        edge.setPen(edge._make_pen())
        edge.update()

    def edit_edge_label(self, edge: EdgeItem):
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit Edge")
        from src.ui.theme import dialog_palette

        pal = dialog_palette()
        bg = pal["bg"]
        surface = pal["surface"]
        border = pal["border"]
        text = pal["text"]
        radius = pal["radius"]
        dialog.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {text};
                border: 1px solid {border};
                border-radius: {radius};
            }}
            QLineEdit, QComboBox {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 5px;
                selection-background-color: {text};
                selection-color: {bg};
            }}
            QPushButton {{
                border-radius: {radius};
                border: 1px solid {border};
                background-color: {surface};
                color: {text};
                padding: 6px 16px;
                min-height: 24px;
            }}
            QPushButton:hover {{
                background-color: {border};
                color: {text};
            }}
            QPushButton:pressed {{
                background-color: {text};
                color: {bg};
            }}
        """)
        layout = QVBoxLayout(dialog)

        rel_layout = QHBoxLayout()
        rel_layout.addWidget(QLabel("Type:"))
        type_combo = QComboBox()
        type_combo.addItem("")
        for rt in RELATIONSHIP_TYPES:
            type_combo.addItem(rt)
        if edge.relationship_type in RELATIONSHIP_TYPES:
            type_combo.setCurrentText(edge.relationship_type)
        rel_layout.addWidget(type_combo)
        layout.addLayout(rel_layout)

        line_edit = QLineEdit(edge.label)
        line_edit.setPlaceholderText("Additional label (optional)")
        layout.addWidget(line_edit)

        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("OK")
        btn_ok.clicked.connect(dialog.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(dialog.reject)
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)
        _center_dialog(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            relationship = type_combo.currentText()
            label = line_edit.text()
            if relationship != edge.relationship_type or label != edge.label:
                self.push_undo_state()
                edge.relationship_type = relationship
                edge.label = label
                edge.update()

    def add_node(self, scene_pos, entity_type="Custom"):
        self.push_undo_state()
        return self._add_node_now(scene_pos, entity_type)

    def _add_node_now(self, scene_pos, entity_type="Custom"):
        node = NodeItem(title="New node", entity_type=entity_type)
        node.setPos(scene_pos)
        self._scene.addItem(node)
        self.nodeAdded.emit(node)
        self._update_summary()
        self._emit_graph_changed("node_added")
        return node

    def add_edge(
        self, source_node, target_node, source_port="right", target_port="left"
    ):
        self.push_undo_state()
        return self._add_edge_now(source_node, target_node, source_port, target_port)

    def _add_edge_now(
        self, source_node, target_node, source_port="right", target_port="left"
    ):
        edge = EdgeItem(source_node, target_node, source_port, target_port)
        self._scene.addItem(edge)
        source_node.add_edge_ref(edge)
        target_node.add_edge_ref(edge)
        for node in (source_node, target_node):
            if getattr(node, "_hovered", False):
                edge.set_node_highlight(id(node), True)
        self.edgeAdded.emit(edge)
        self._update_summary()
        self._emit_graph_changed("edge_added")
        return edge

    def remove_node(self, node: NodeItem):
        self.push_undo_state()
        self._remove_node_now(node)

    def _remove_node_now(self, node: NodeItem):
        for edge in list(node._connected_edges()):
            self._remove_edge_now(edge)
        self._scene.removeItem(node)
        self._update_summary()
        self._emit_graph_changed("node_removed")

    def remove_edge(self, edge: EdgeItem):
        self.push_undo_state()
        self._remove_edge_now(edge)

    def _remove_edge_now(self, edge: EdgeItem):
        edge.source.remove_edge_ref(edge)
        edge.target.remove_edge_ref(edge)
        self._scene.removeItem(edge)
        self._update_summary()

    def clear_graph(self):
        """Remove every item and reset filters/selection state."""
        self.push_undo_state()
        self._clear_graph_now()

    def _clear_graph_now(self):
        self._path_source = None
        self._filter_text = ""
        self._filter_type = ""
        self._scene.clear()
        self._update_summary()
        self._emit_graph_changed("graph_cleared")

    # ------------------------------------------------------------- undo/redo

    def _snapshot(self):
        """A graph state safe to keep on the undo stack (deep copied)."""
        return copy.deepcopy(self.to_dict())

    def push_undo_state(self):
        """Snapshot the graph so the next change can be undone.

        No-op inside a ``begin_bulk_edit`` group, where a single snapshot was
        already taken for the whole batch of changes.
        """
        if self._undo_suspend > 0:
            return
        self._push_snapshot(self._snapshot())

    def begin_bulk_edit(self):
        """Group subsequent changes into one undo step."""
        if self._undo_suspend == 0:
            self.push_undo_state()
        self._undo_suspend += 1

    def end_bulk_edit(self):
        if self._undo_suspend > 0:
            self._undo_suspend -= 1

    def _push_snapshot(self, snapshot):
        self._undo_stack.append(snapshot)
        if len(self._undo_stack) > self._undo_limit:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> bool:
        if not self._undo_stack:
            self.status_message("Nothing to undo")
            return False
        self._redo_stack.append(self._snapshot())
        self.from_dict(self._undo_stack.pop())
        self.status_message("Undo")
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            self.status_message("Nothing to redo")
            return False
        self._undo_stack.append(self._snapshot())
        self.from_dict(self._redo_stack.pop())
        self.status_message("Redo")
        return True

    def _to_networkx(self):
        g = nx.Graph()
        for item in self._scene.items():
            if isinstance(item, NodeItem):
                g.add_node(item.id, label=item.title, etype=item.entity_type)
        for item in self._scene.items():
            if isinstance(item, EdgeItem):
                g.add_edge(
                    item.source.id,
                    item.target.id,
                    label=item.relationship_type or item.label,
                )
        return g

    # ------------------------------------------------------- entity resolution

    def _emit_graph_changed(self, action: str):
        try:
            self.graphChanged.emit(str(action))
        except RuntimeError:
            # The widget can be shutting down while an async transform finishes.
            pass

    def set_auto_resolve_enabled(self, enabled: bool):
        self._auto_resolve_enabled = bool(enabled)
        self.status_message(
            "Automatic entity resolution enabled"
            if self._auto_resolve_enabled
            else "Automatic entity resolution disabled"
        )

    def _entity_records(self, graph: dict | None = None) -> list[EntityRecord]:
        if graph is None:
            graph = self.to_dict()
        return [EntityRecord.from_dict(node) for node in graph.get("nodes", [])]

    def _entity_degrees(self, graph: dict | None = None) -> dict[str, int]:
        if graph is None:
            graph = self.to_dict()
        degrees: dict[str, int] = {}
        for edge in graph.get("edges", []):
            source = str(edge.get("source", ""))
            target = str(edge.get("target", ""))
            degrees[source] = degrees.get(source, 0) + 1
            degrees[target] = degrees.get(target, 0) + 1
        return degrees

    def find_entity_duplicates(
        self,
        include_review: bool = True,
        selected_only: bool = False,
        config=None,
    ) -> list[DuplicateGroup]:
        """Return duplicate clusters, optionally limited to selected nodes."""
        graph = self.to_dict()
        if selected_only:
            selected = {node.id for node in self._selected_nodes()}
            if not selected:
                return []
            graph = {
                "nodes": [
                    node for node in graph["nodes"] if str(node.get("id")) in selected
                ],
                "edges": [
                    edge
                    for edge in graph["edges"]
                    if str(edge.get("source")) in selected
                    and str(edge.get("target")) in selected
                ],
            }
        return find_duplicate_groups_from_graph(
            graph,
            config=config or self._resolution_config,
            include_review=include_review,
        )

    def _existing_edge(
        self, source: NodeItem, target: NodeItem, relationship: str
    ) -> EdgeItem | None:
        for edge in source._edges:
            if edge.source is source and edge.target is target:
                if (edge.relationship_type or "") == (relationship or ""):
                    return edge
            elif edge.source is target and edge.target is source:
                if (edge.relationship_type or "") == (relationship or ""):
                    return edge
        return None

    def merge_entity_groups(self, groups, notify: bool = True) -> list[dict]:
        """Merge duplicate groups in one undoable graph edit.

        Every alias, content line and evidence item is preserved on the
        surviving node; edges from merged nodes are rewired and self-loops or
        duplicate edges are dropped.
        """
        live_nodes = {
            node.id: node
            for node in self._scene.items()
            if isinstance(node, NodeItem) and node.scene() is self._scene
        }
        records = [
            EntityRecord.from_dict(self._node_to_dict(node))
            for node in live_nodes.values()
        ]
        degrees = self._entity_degrees()
        normalized: list[DuplicateGroup] = []
        for group in groups or []:
            if isinstance(group, DuplicateGroup):
                if len(group.node_ids) >= 2:
                    normalized.append(group)
                continue
            ids = tuple(str(node_id) for node_id in group)
            present = [live_nodes[node_id] for node_id in ids if node_id in live_nodes]
            if len(present) < 2:
                continue
            primary = max(
                present,
                key=lambda node: (
                    len(node._edges),
                    len(node.evidence),
                    len(node.content or ""),
                    node.id,
                ),
            )
            normalized.append(
                DuplicateGroup(
                    node_ids=tuple(node.id for node in present),
                    score=1.0,
                    auto=False,
                    reasons=("manual selection",),
                    primary_id=primary.id,
                    aliases=tuple(node.title for node in present if node.title),
                )
            )
        if not normalized:
            return []

        # Build the plans first so edges can be rewired even when the target
        # node belongs to a group processed later in the batch.
        plans = []
        for group in normalized:
            if any(node_id not in live_nodes for node_id in group.node_ids):
                continue
            report = merge_record_group(records, group, degrees)
            if report and report.get("id") in live_nodes:
                plans.append((group, report))
        if not plans:
            return []

        final_primary: dict[str, str] = {}
        for _, report in plans:
            for removed_id in report.get("removed_ids", []):
                final_primary[removed_id] = report["id"]

        self.begin_bulk_edit()
        edge_specs: list[dict] = []
        reports: list[dict] = []
        try:
            for group, report in plans:
                primary = live_nodes.get(report["id"])
                if primary is None or primary.scene() is not self._scene:
                    continue
                removed_ids = set(report.get("removed_ids", []))
                for removed_id in list(removed_ids):
                    node = live_nodes.get(removed_id)
                    if node is None or node.scene() is not self._scene:
                        continue
                    for edge in list(node._edges):
                        other = edge.target if edge.source is node else edge.source
                        if other.id in removed_ids or other is primary:
                            self._remove_edge_now(edge)
                            continue
                        node_is_source = edge.source is node
                        edge_specs.append(
                            {
                                "primary_id": primary.id,
                                "other_id": other.id,
                                "node_is_source": node_is_source,
                                "relationship": edge.relationship_type or "",
                                "label": edge.label or "",
                                "style": edge.style,
                            }
                        )
                        self._remove_edge_now(edge)
                    self._remove_node_now(node)

                primary.title = report.get("title", primary.title)
                primary.content = report.get("content", primary.content)
                primary.evidence = list(report.get("evidence") or [])
                primary.metadata = dict(report.get("metadata") or {})
                primary.aliases = list(report.get("aliases") or [])
                primary.merged_from = list(report.get("merged_from") or [])
                primary._photo_cache.clear()
                primary.update()
                reports.append(
                    {
                        "primary_id": primary.id,
                        "removed_ids": list(removed_ids),
                        "score": report.get("score", group.score),
                        "auto": report.get("auto", group.auto),
                        "reasons": list(report.get("reasons") or group.reasons),
                        "aliases": list(report.get("aliases") or []),
                    }
                )

            # Rewire the saved edges onto the surviving nodes, skipping
            # self-loops created by merging two endpoints of one edge.
            for spec in edge_specs:
                other_id = final_primary.get(spec["other_id"], spec["other_id"])
                if other_id == spec["primary_id"]:
                    continue
                source = live_nodes.get(
                    spec["primary_id"] if spec["node_is_source"] else other_id
                )
                target = live_nodes.get(
                    other_id if spec["node_is_source"] else spec["primary_id"]
                )
                if source is None or target is None:
                    continue
                if (
                    source.scene() is not self._scene
                    or target.scene() is not self._scene
                ):
                    continue
                relationship = spec.get("relationship") or ""
                existing = self._existing_edge(source, target, relationship)
                if existing is not None:
                    if spec.get("label") and spec["label"] not in (
                        existing.label or ""
                    ):
                        existing.label = (
                            f"{existing.label} · {spec['label']}"
                            if existing.label
                            else spec["label"]
                        )
                        existing.update()
                    continue
                source_port, target_port = auto_ports(source, target)
                edge = self._add_edge_now(source, target, source_port, target_port)
                edge.relationship_type = relationship
                edge.label = spec.get("label") or ""
                edge.style = spec.get("style") or "normal"
                edge.update()
        finally:
            self.end_bulk_edit()

        self.viewport().update()
        if reports:
            self._emit_graph_changed("entities_merged")
            if notify:
                merged_count = sum(len(item["removed_ids"]) for item in reports)
                self.status_message(
                    f"Entity resolution: {merged_count} duplicate node"
                    f"{'s' if merged_count != 1 else ''} merged into "
                    f"{len(reports)} entit{'ies' if len(reports) != 1 else 'y'}"
                )
        return reports

    def merge_selected_entities(self) -> list[dict]:
        nodes = self._selected_nodes()
        if len(nodes) < 2:
            self.status_message("Select at least two nodes to merge")
            return []
        return self.merge_entity_groups([tuple(node.id for node in nodes)])

    def auto_merge_exact_duplicates(self, notify: bool = True) -> list[dict]:
        """Merge high-confidence duplicates after a transform batch."""
        if not self._auto_resolve_enabled:
            return []
        groups = self.find_entity_duplicates(include_review=False)
        auto_groups = [group for group in groups if group.auto]
        if not auto_groups:
            return []
        reports = self.merge_entity_groups(auto_groups, notify=False)
        if reports and notify:
            removed = sum(len(item["removed_ids"]) for item in reports)
            self.status_message(
                f"Auto-resolved {removed} duplicate entit"
                f"{'ies' if removed != 1 else 'y'}"
            )
        return reports

    def run_entity_resolution(self, selected_only: bool = False):
        """Open the duplicate review dialog and merge the chosen groups."""
        groups = self.find_entity_duplicates(
            include_review=True, selected_only=selected_only
        )
        if not groups:
            self.status_message("No duplicate entities found")
            return
        from src.ui.entity_resolution_dialog import EntityResolutionDialog

        records = {record.id: record for record in self._entity_records()}
        dialog = EntityResolutionDialog(groups, self, records=records)
        _center_dialog(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected = dialog.selected_groups()
            if selected:
                self.merge_entity_groups(selected)
            else:
                self.status_message("No duplicate groups selected")

    def _start_shortest_path(self, source_node):
        self._path_source = source_node
        for item in self._scene.items():
            if isinstance(item, NodeItem):
                item.setOpacity(0.3 if item != source_node else 1.0)
        self._path_source.setOpacity(1.0)
        msg = f"Click target node for shortest path from '{source_node.title}'"
        self.status_message(msg)

    def _cancel_shortest_path(self):
        self._path_source = None
        self._clear_highlights()
        self.status_message("Shortest path cancelled")

    def _finish_shortest_path(self, target_node):
        if not self._path_source:
            return
        source_id = self._path_source.id
        target_id = target_node.id
        for item in self._scene.items():
            if isinstance(item, NodeItem):
                item.setOpacity(1.0)

        try:
            g = self._to_networkx()
            path = nx.shortest_path(g, source=source_id, target=target_id)
            self._highlight_path(path)
            self.status_message(f"Shortest path: {' → '.join(path)}")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            self.status_message("No path found between selected nodes")
        self._path_source = None

    def _highlight_path(self, node_ids):
        self._clear_highlights()
        for item in self._scene.items():
            if isinstance(item, NodeItem) and item.id in node_ids:
                item.setOpacity(1.0)
                item.setScale(1.15)
            elif isinstance(item, NodeItem):
                item.setOpacity(0.25)
            if isinstance(item, EdgeItem):
                src_tgt = {item.source.id, item.target.id}
                on_path = any(
                    src_tgt == {node_ids[i], node_ids[i + 1]}
                    for i in range(len(node_ids) - 1)
                )
                item.setOpacity(1.0 if on_path else 0.15)

    def _clear_highlights(self):
        for item in self._scene.items():
            item.setOpacity(1.0)
            if isinstance(item, NodeItem):
                item.setScale(1.0)

    def _show_centrality(self):
        g = self._to_networkx()
        if g.number_of_nodes() == 0:
            self.status_message("Graph is empty")
            return
        cent = nx.degree_centrality(g)
        max_cent = max(cent.values()) if cent else 1
        for item in self._scene.items():
            if isinstance(item, NodeItem):
                c = cent.get(item.id, 0)
                item.setScale(0.8 + c / max_cent * 0.7)
        sorted_nodes = sorted(cent.items(), key=lambda x: x[1], reverse=True)
        top = [f"{g.nodes[n]['label']}: {c:.2f}" for n, c in sorted_nodes[:5]]
        self.status_message(f"Top centrality: {', '.join(top)}")

    def _detect_communities(self):
        g = self._to_networkx()
        if g.number_of_nodes() == 0:
            self.status_message("Graph is empty")
            return
        try:
            from networkx.algorithms.community import greedy_modularity_communities

            communities = list(greedy_modularity_communities(g))
            for i, comm in enumerate(communities):
                for node_id in comm:
                    for item in self._scene.items():
                        if isinstance(item, NodeItem) and item.id == node_id:
                            item.setScale(1.0)
                            break
            self.status_message(f"Found {len(communities)} communities")
        except ImportError:
            self.status_message("Community detection requires networkx 2.x")

    def status_message(self, msg):
        """Show transient feedback without touching the window layout.

        The message is painted as an overlay inside the viewport.  This keeps
        the graph canvas stable (no QStatusBar is created) while still giving
        users feedback for transforms, undo/redo, filters and navigation.
        """
        self._status_text = str(msg or "")
        if self._status_text:
            self._status_timer.start(4200)
        else:
            self._status_timer.stop()
        self.viewport().update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        scene_pos = self.mapToScene(event.position().toPoint())
        item = self._scene.itemAt(scene_pos, self.transform())
        target = None
        if isinstance(item, NodeItem) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            target = _map_zoom_target(item, scene_pos)
        if target is not None:
            new_zoom = target._map_zoom + (1 if delta > 0 else -1)
            if MAP_ZOOM_MIN <= new_zoom <= MAP_ZOOM_MAX:
                target._map_zoom = new_zoom
                _invalidate_map_cache(target)
                target.update()
                event.accept()
                return
        factor = 1.15 if delta > 0 else 1 / 1.15
        self._zoom_by(factor)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())
            if self._scene.itemAt(scene_pos, self.transform()) is None:
                self.quick_add_node(scene_pos)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._pan_start = event.pos()
            self._panning = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._path_source:
            scene_pos = self.mapToScene(event.pos())
            item = self._scene.itemAt(scene_pos, self.transform())
            if isinstance(item, NodeItem) and item != self._path_source:
                self._finish_shortest_path(item)
                event.accept()
                return
        if event.button() == Qt.MouseButton.LeftButton:
            self._begin_move_tracking(event)
        super().mousePressEvent(event)

    def _begin_move_tracking(self, event):
        """Remember node positions before a drag so it can be undone."""
        item = self._scene.itemAt(self.mapToScene(event.pos()), self.transform())
        if not isinstance(item, NodeItem):
            self._move_before_positions = None
            return
        targets = [i for i in self._scene.selectedItems() if isinstance(i, NodeItem)]
        if item not in targets:
            targets.append(item)
        self._move_before_positions = {n: n.pos() for n in targets}

    def _finish_move_tracking(self):
        positions = self._move_before_positions
        self._move_before_positions = None
        if not positions:
            return
        moved = any(
            node.scene() is self._scene and node.pos() != pos
            for node, pos in positions.items()
        )
        if not moved:
            return
        # Snapshot the new state, then rewrite the dragged nodes back to their
        # pre-drag positions so undo restores where they were.
        before = {
            node.id: pos
            for node, pos in positions.items()
            if node.scene() is self._scene
        }
        snapshot = self._snapshot()
        for entry in snapshot["nodes"]:
            pos = before.get(entry["id"])
            if pos is not None:
                entry["x"] = pos.x()
                entry["y"] = pos.y()
        self._push_snapshot(snapshot)
        self.status_message("Moved node")
        self._emit_graph_changed("node_moved")

    def mouseMoveEvent(self, event):
        if self._panning and event.buttons() & Qt.MouseButton.MiddleButton:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x()
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y()
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton and self._panning:
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self._finish_move_tracking()

    def keyPressEvent(self, event):
        key = event.key()
        modifiers = event.modifiers()
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)

        if key == Qt.Key.Key_Delete:
            self.delete_selection()
            return
        if ctrl and key == Qt.Key.Key_C:
            self.copy_selection()
            return
        if ctrl and key == Qt.Key.Key_X:
            self.cut_selection()
            return
        if ctrl and key == Qt.Key.Key_V:
            self.paste_clipboard()
            return
        if ctrl and key == Qt.Key.Key_D:
            self.duplicate_selection()
            return
        if ctrl and shift and key == Qt.Key.Key_M:
            self.set_minimap_visible(not self._minimap_enabled)
            return
        if ctrl and key in (Qt.Key.Key_Z, Qt.Key.Key_Y):
            if key == Qt.Key.Key_Y or shift:
                self.redo()
            else:
                self.undo()
            return
        if key == Qt.Key.Key_Escape:
            if self._path_source:
                self._cancel_shortest_path()
            else:
                self._clear_highlights()
                self._scene.clearSelection()
            return
        if ctrl and key == Qt.Key.Key_F:
            self.focus_search()
            return
        if ctrl and key == Qt.Key.Key_A:
            self.select_all_nodes()
            return
        if ctrl and key == Qt.Key.Key_T:
            self.run_transform_picker()
            return
        if ctrl:
            if key == Qt.Key.Key_Minus or key == Qt.Key.Key_Underscore:
                self._zoom_by(1 / 1.25)
                return
            if key == Qt.Key.Key_Equal or key == Qt.Key.Key_Plus:
                self._zoom_by(1.25)
                return
            if key == Qt.Key.Key_0:
                self.resetTransform()
                self.fit_to_view()
                return
        if key == Qt.Key.Key_F:
            if shift:
                self.fit_selection()
            else:
                self.fit_to_view()
            return
        step = 80
        if key == Qt.Key.Key_Up:
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - step)
            return
        if key == Qt.Key.Key_Down:
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + step)
            return
        if key == Qt.Key.Key_Left:
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - step
            )
            return
        if key == Qt.Key.Key_Right:
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() + step
            )
            return
        super().keyPressEvent(event)

    def _node_to_dict(self, item: NodeItem) -> dict:
        return {
            "id": item.id,
            "title": item.title,
            "content": item.content,
            "entity_type": item.entity_type,
            "evidence": item.evidence,
            "x": item.pos().x(),
            "y": item.pos().y(),
            "width": item._width,
            "height": item._height,
            "color": item.color,
            "metadata": dict(getattr(item, "metadata", {}) or {}),
            "aliases": list(getattr(item, "aliases", []) or []),
            "merged_from": list(getattr(item, "merged_from", []) or []),
        }

    def to_dict(self):
        nodes = []
        edges = []
        for item in self._scene.items():
            if isinstance(item, NodeItem):
                nodes.append(self._node_to_dict(item))
            elif isinstance(item, EdgeItem):
                edges.append(
                    {
                        "source": item.source.id,
                        "target": item.target.id,
                        "source_port": item.source_port,
                        "target_port": item.target_port,
                        "label": item.label,
                        "relationship_type": item.relationship_type,
                        "style": item.style,
                    }
                )
        return {"nodes": nodes, "edges": edges}

    def from_dict(self, data):
        self._scene.clear()
        self._filter_text = ""
        self._filter_type = ""
        self._path_source = None
        node_map = {}
        for n in data.get("nodes", []):
            nid = str(n.get("id", uuid.uuid4().hex))
            node = NodeItem(
                title=n.get("title", "Node"),
                content=n.get("content", ""),
                entity_type=n.get("entity_type", "Custom"),
                node_id=nid,
            )
            node.evidence = n.get("evidence", [])
            node.color = n.get("color")
            node.metadata = dict(n.get("metadata") or {})
            node.aliases = list(n.get("aliases") or node.metadata.get("aliases") or [])
            node.merged_from = list(
                n.get("merged_from") or node.metadata.get("merged_from") or []
            )
            node._width = int(n.get("width", 160))
            node._height = max(
                int(n.get("height", 120)),
                node._height_for_content(node.content, node._width),
            )
            node.setPos(n.get("x", 0), n.get("y", 0))
            self._scene.addItem(node)
            node_map[nid] = node
        for e in data.get("edges", []):
            src = node_map.get(str(e.get("source", "")))
            tgt = node_map.get(str(e.get("target", "")))
            if src and tgt:
                sp = e.get("source_port", "right")
                tp = e.get("target_port", "left")
                edge = EdgeItem(
                    src,
                    tgt,
                    sp,
                    tp,
                    label=e.get("label", ""),
                    relationship_type=e.get("relationship_type", ""),
                    style=e.get("style", "normal"),
                )
                self._scene.addItem(edge)
                src.add_edge_ref(edge)
                tgt.add_edge_ref(edge)
        self._update_summary()
        self._emit_graph_changed("graph_loaded")

    def save_to_json(self, filepath):
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)

    def load_from_json(self, filepath):
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        self.from_dict(data)


class GraphDropFilter(QObject):
    """Route file drops that land outside the canvas to the ``GraphWidget``.

    The canvas accepts drops itself; this filter lets the surrounding graph
    tab (toolbar, panels, splitter) also open a dropped graph file.  It only
    intercepts drags that carry a supported graph file, so palette drags and
    other interactions are left untouched.
    """

    def __init__(self, graph_widget: "GraphWidget", parent=None):
        super().__init__(parent or graph_widget)
        self._graph = graph_widget

    def eventFilter(self, obj, event):
        event_type = event.type()
        if event_type in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if self._graph._dropped_graph_file(event.mimeData()) is not None:
                event.acceptProposedAction()
                return True
            return False
        if event_type == QEvent.Type.Drop:
            path = self._graph._dropped_graph_file(event.mimeData())
            if path is not None:
                self._graph.load_graph_path(path)
                event.acceptProposedAction()
                return True
            return False
        return False


if __name__ == "__main__":
    import os

    SAVE_FILE = "graph.json"

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = GraphWidget()
    properties_panel = PropertiesPanel(window)
    window.selectionChanged.connect(properties_panel.show_node)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, properties_panel)
    window.setWindowTitle("Interactive Graph – JSON Persistence")
    window.resize(1100, 650)

    if os.path.exists(SAVE_FILE):
        try:
            window.load_from_json(SAVE_FILE)
        except Exception as e:
            print(f"Error loading graph: {e}")
    else:
        n1 = window.add_node(QPointF(-200, -80))
        n1.title = "Start"
        n1.content = "Beginning of the process"
        n1.update()

        n2 = window.add_node(QPointF(150, 80))
        n2.title = "Finish"
        n2.content = "Final goal"
        n2.update()

        n3 = window.add_node(QPointF(150, -200))
        n3.title = "Intermediate"
        n3.content = "An additional step"
        n3.update()

        window.add_edge(n1, n2)
        window.add_edge(n3, n1)

    def save_on_exit():
        window.save_to_json(SAVE_FILE)

    app.aboutToQuit.connect(save_on_exit)

    window.show()
    sys.exit(app.exec())
