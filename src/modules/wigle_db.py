"""Custom WiGLE hotspot database.

Reads a local file or URL in CSV, JSON or SQLite format and exposes the same
normalised hotspot dictionaries used by :mod:`src.modules.wifi_map`.  WiGLE
exports store the MAC address (``bssid``), which the public WiFi Passwords API
does not provide, so this is also the source for MAC lookups.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from loguru import logger

DEFAULT_TIMEOUT = 60
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024

# WiGLE CSV exports do not contain a city/country column.  Coordinates are
# reverse-geocoded through Photon (fast, no API key) with Nominatim as a
# fallback, and results are cached per ~1 km cell so a large export only needs
# a handful of requests.
PHOTON_URL = "https://photon.komoot.io/reverse"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "SkyFallWifiMap/1.0 (+https://github.com/Nighty3098/SkyFall)"
GEO_CACHE_PRECISION = 2
GEO_MAX_NEW = 40
GEO_WORKERS = 6
GEO_TIMEOUT = 3

LAT_KEYS = (
    "lat",
    "latitude",
    "currentlatitude",
    "netlat",
    "wifilat",
    "gpslat",
    "gpslatitude",
    "latitudedeg",
    "latitudedegrees",
)
LNG_KEYS = (
    "lng",
    "lon",
    "long",
    "longitude",
    "currentlongitude",
    "netlng",
    "wifilng",
    "gpslon",
    "gpslong",
    "gpslongitude",
    "longitudedeg",
    "longitudedegrees",
)
SSID_KEYS = (
    "ssid",
    "essid",
    "netssid",
    "networkssid",
    "wifissid",
    "wirelessssid",
    "networkname",
    "wifiname",
    "name",
)
BSSID_KEYS = (
    "bssid",
    "mac",
    "macaddr",
    "macaddress",
    "netbssid",
    "apmac",
    "apmacaddress",
    "accesspointmac",
    "accesspointmacaddress",
    "wifimac",
    "wirelessmac",
)
SECURITY_KEYS = (
    "security",
    "authmode",
    "netauthmode",
    "authentication",
    "encryption",
    "encryptiontype",
    "securitytype",
)
SEEN_KEYS = ("last_seen", "firstseen", "first_seen", "lastseen", "seen", "timestamp")
CITY_KEYS = ("city", "netcity", "location")
COUNTRY_KEYS = ("country", "netcountry", "countryname")
PASSWORD_KEYS = ("password", "pass", "pwd")
RSSI_KEYS = ("rssi", "signal", "level", "signalstrength")
VENDOR_KEYS = ("vendor", "Vendor", "vendors", "Vendors")

MAC_RE = re.compile(r"^(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}$", re.IGNORECASE)
HEX_MAC_RE = re.compile(r"^[0-9a-f]{12}$", re.IGNORECASE)


def normalize_mac(value: str) -> str:
    """Normalise a MAC to lowercase colon-separated form."""
    text = str(value or "").strip().lower()
    text = text.replace("-", ":").replace(".", "").replace(" ", "")
    if HEX_MAC_RE.fullmatch(text):
        text = ":".join(text[i : i + 2] for i in range(0, 12, 2))
    return text


def _column_key(value: str) -> str:
    """Make column matching insensitive to case, spaces and punctuation."""
    return re.sub(r"[\W_]+", "", str(value).casefold())


def _lookup(row: dict, keys: tuple[str, ...]):
    columns = {_column_key(key): value for key, value in row.items()}
    for key in keys:
        value = columns.get(_column_key(key))
        if value not in (None, ""):
            return value
    return None


def _security_name(value) -> str:
    auth = str(value or "").upper()
    if "WPA3" in auth:
        return "WPA3"
    if "WPA2" in auth or "RSN" in auth:
        return "WPA/WPA2"
    if "WPA" in auth:
        return "WPA"
    if "WEP" in auth:
        return "WEP"
    if "ESS" in auth:
        return "Open"
    return str(value or "Unknown")[:40]


class WigleDb:
    def __init__(
        self,
        source: str = "",
        timeout: int = DEFAULT_TIMEOUT,
        geo_cache_path: Path | str | None = None,
        geo_timeout: int = GEO_TIMEOUT,
        geo_workers: int = GEO_WORKERS,
        geo_max_new: int = GEO_MAX_NEW,
    ):
        logger.debug("Init: WigleDb")
        self.source = source or ""
        self.timeout = timeout
        self.hotspots: list[dict] = []
        self.error: str | None = None
        self._loaded_source: str | None = None

        self.geo_cache_path = Path(
            geo_cache_path
            or Path.home() / ".skyfall" / "cache" / "wigle_locations.json"
        )
        self.geo_timeout = geo_timeout
        self.geo_workers = max(1, geo_workers)
        self.geo_max_new = max(0, geo_max_new)
        self._geo_cache: dict[str, tuple[str, str]] | None = None
        self._geo_lock = threading.Lock()

    # ── Source handling ────────────────────────────────────────────

    def set_source(self, source: str) -> None:
        source = source or ""
        if source == self.source:
            return
        self.source = source
        self.hotspots = []
        self.error = None
        self._loaded_source = None

    @staticmethod
    def is_url(source: str) -> bool:
        return urlparse(source).scheme in {"http", "https"}

    def load(self) -> list[dict]:
        if not self.source:
            return []
        if self._loaded_source == self.source:
            return self.hotspots

        temporary_path = None
        try:
            if self.is_url(self.source):
                suffix, text, temporary_path = self._download()
                if suffix in {".db", ".sqlite", ".sqlite3"}:
                    rows = self._read_sqlite(Path(temporary_path))
                else:
                    rows = self._parse_text(text, suffix)
            else:
                path = Path(self.source).expanduser()
                suffix = path.suffix.lower()
                if suffix in {".db", ".sqlite", ".sqlite3"}:
                    rows = self._read_sqlite(path)
                else:
                    rows = self._parse_text(
                        path.read_text(encoding="utf-8-sig"), suffix
                    )

            self.hotspots = [
                hotspot for row in rows if (hotspot := self._normalize(row)) is not None
            ]
            self.error = None
            logger.debug(f"WiGLE DB '{self.source}': {len(self.hotspots)} hotspots")
        except Exception as e:
            self.error = str(e)
            self.hotspots = []
            logger.error(f"WigleDb load failed for '{self.source}': {e}")
        finally:
            if temporary_path is not None:
                try:
                    Path(temporary_path).unlink(missing_ok=True)
                except OSError:
                    pass
        self._loaded_source = self.source
        return self.hotspots

    def _download(self):
        response = requests.get(self.source, timeout=self.timeout)
        response.raise_for_status()
        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > MAX_DOWNLOAD_BYTES:
            raise ValueError("WiGLE database download is too large")

        suffix = Path(unquote(urlparse(self.source).path)).suffix.lower()
        if suffix in {".db", ".sqlite", ".sqlite3"}:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as stream:
                stream.write(response.content)
            return suffix, None, stream.name
        return suffix, response.content.decode("utf-8-sig", errors="replace"), None

    # ── Parsers ────────────────────────────────────────────────────

    @classmethod
    def _parse_text(cls, text: str, suffix: str) -> list[dict]:
        if suffix == ".json" or text.lstrip().startswith(("{", "[")):
            return cls._read_json(text)
        return cls._read_csv(text)

    @staticmethod
    def _read_csv(text: str) -> list[dict]:
        lines = text.splitlines()
        # WiGLE exports start with a metadata line before the column header.
        if lines and lines[0].startswith("WigleWifi-"):
            lines = lines[1:]
        if not lines:
            return []
        return list(csv.DictReader(io.StringIO("\n".join(lines))))

    @staticmethod
    def _read_json(text: str) -> list[dict]:
        data = json.loads(text)
        if isinstance(data, dict):
            for key in ("results", "networks", "hotspots", "data", "objects"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                data = [data]
        if not isinstance(data, list):
            raise ValueError("WiGLE JSON must contain a list of hotspots")
        return [item for item in data if isinstance(item, dict)]

    @staticmethod
    def _read_sqlite(path: Path) -> list[dict]:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            tables = [
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            ]
            for table in tables:
                quoted = '"' + table.replace('"', '""') + '"'
                columns = [
                    row[1] for row in connection.execute(f"PRAGMA table_info({quoted})")
                ]
                column_keys = {_column_key(column) for column in columns}
                if not any(_column_key(key) in column_keys for key in LAT_KEYS):
                    continue
                if not any(_column_key(key) in column_keys for key in LNG_KEYS):
                    continue
                rows = connection.execute(f"SELECT * FROM {quoted}").fetchall()
                return [dict(zip(columns, row)) for row in rows]
        finally:
            connection.close()
        raise ValueError("No table with latitude/longitude columns found in DB")

    @classmethod
    def _normalize(cls, row: dict) -> dict | None:
        try:
            lat = float(_lookup(row, LAT_KEYS))
            lng = float(_lookup(row, LNG_KEYS))
        except (TypeError, ValueError):
            return None
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return None

        bssid = normalize_mac(_lookup(row, BSSID_KEYS)) or ""
        ssid = str(_lookup(row, SSID_KEYS) or "")
        auth = _lookup(row, SECURITY_KEYS)
        vendor = str(_lookup(row, VENDOR_KEYS))
        password = str(_lookup(row, PASSWORD_KEYS) or "")
        security = _security_name(auth)
        has_password = bool(password) or security not in {
            "Open",
            "Unknown",
            "Type None",
        }

        city = str(_lookup(row, CITY_KEYS) or "")
        country = str(_lookup(row, COUNTRY_KEYS) or "")
        try:
            rssi = float(_lookup(row, RSSI_KEYS))
        except (TypeError, ValueError):
            rssi = None
        return {
            "id": f"wigle:{bssid}:{lat:.5f}:{lng:.5f}",
            "ssid": ssid,
            "essid": ssid,
            "bssid": bssid,
            "security": security,
            "has_password": has_password,
            "public_web": False,
            "password": password or None,
            "user_name": "WiGLE DB",
            "city": city,
            "country": country,
            "location": cls._place(city, country, lat, lng),
            "lat": lat,
            "lng": lng,
            "rssi": rssi,
            "last_seen": str(_lookup(row, SEEN_KEYS) or ""),
            "source": "custom",
            "vendor": vendor,
        }

    # ── Location resolution ────────────────────────────────────────

    @staticmethod
    def _place(city: str, country: str, lat: float, lng: float) -> str:
        place = ", ".join(part for part in (city, country) if part)
        return place or f"{lat:.5f}, {lng:.5f}"

    @staticmethod
    def _geo_key(lat: float, lng: float) -> str:
        return f"{lat:.{GEO_CACHE_PRECISION}f},{lng:.{GEO_CACHE_PRECISION}f}"

    def _load_geo_cache(self) -> dict[str, tuple[str, str]]:
        if self._geo_cache is not None:
            return self._geo_cache
        with self._geo_lock:
            if self._geo_cache is not None:
                return self._geo_cache
            cache: dict[str, tuple[str, str]] = {}
            try:
                if self.geo_cache_path.is_file():
                    data = json.loads(self.geo_cache_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        for key, value in data.items():
                            if isinstance(value, (list, tuple)) and len(value) == 2:
                                cache[str(key)] = (str(value[0]), str(value[1]))
            except (OSError, ValueError) as e:
                logger.debug(f"WiGLE location cache ignored: {e}")
            self._geo_cache = cache
            return cache

    def _save_geo_cache(self) -> None:
        with self._geo_lock:
            payload = json.dumps(dict(self._geo_cache or {}), ensure_ascii=False)
        try:
            self.geo_cache_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.geo_cache_path.with_suffix(".tmp")
            temporary.write_text(payload, encoding="utf-8")
            temporary.replace(self.geo_cache_path)
        except OSError as e:
            logger.debug(f"WiGLE location cache not saved: {e}")

    def _reverse_geocode(self, lat: float, lng: float):
        """Return ``(city, country)``; ``None`` means a transient failure."""
        try:
            response = requests.get(
                PHOTON_URL,
                params={"lat": lat, "lon": lng, "lang": "en"},
                headers={"User-Agent": USER_AGENT},
                timeout=self.geo_timeout,
            )
            response.raise_for_status()
            features = response.json().get("features") or []
            props = features[0].get("properties", {}) if features else {}
            city = (
                props.get("city")
                or props.get("district")
                or props.get("county")
                or props.get("name")
                or props.get("state")
                or ""
            )
            country = props.get("country") or ""
            if city or country:
                return str(city), str(country)
        except Exception as e:
            logger.debug(f"Photon reverse geocode failed for {lat},{lng}: {e}")

        try:
            response = requests.get(
                NOMINATIM_REVERSE_URL,
                params={
                    "format": "jsonv2",
                    "lat": lat,
                    "lon": lng,
                    "zoom": 10,
                    "addressdetails": 1,
                    "accept-language": "en",
                },
                headers={"User-Agent": USER_AGENT},
                timeout=self.geo_timeout,
            )
            response.raise_for_status()
            address = response.json().get("address", {})
            city = (
                address.get("city")
                or address.get("town")
                or address.get("village")
                or address.get("municipality")
                or address.get("county")
                or address.get("state")
                or ""
            )
            country = address.get("country") or ""
            return str(city), str(country)
        except Exception as e:
            logger.debug(f"Nominatim reverse geocode failed for {lat},{lng}: {e}")
            return None

    def resolve_locations(self, hotspots: list[dict], max_new: int | None = None):
        """Fill ``city``/``country`` for hotspots using a cached geocoder.

        Returns the number of hotspots whose location was filled.  At most
        ``max_new`` unique ~1 km cells are queried per call so a huge export
        does not block the UI.
        """
        cache = self._load_geo_cache()
        limit = self.geo_max_new if max_new is None else max(0, max_new)

        pending: dict[str, tuple[float, float]] = {}
        for hotspot in hotspots:
            if hotspot.get("city") or hotspot.get("country"):
                continue
            key = self._geo_key(hotspot["lat"], hotspot["lng"])
            if key in cache:
                continue
            if len(pending) < limit:
                pending[key] = (hotspot["lat"], hotspot["lng"])

        if pending:
            with ThreadPoolExecutor(max_workers=self.geo_workers) as pool:
                futures = {
                    pool.submit(self._reverse_geocode, lat, lng): key
                    for key, (lat, lng) in pending.items()
                }
                for future in as_completed(futures):
                    key = futures[future]
                    try:
                        value = future.result()
                    except Exception:
                        value = None
                    if value is not None:
                        with self._geo_lock:
                            cache[key] = value
            self._save_geo_cache()

        filled = 0
        for hotspot in hotspots:
            if not (hotspot.get("city") or hotspot.get("country")):
                value = cache.get(self._geo_key(hotspot["lat"], hotspot["lng"]))
                if value and (value[0] or value[1]):
                    hotspot["city"], hotspot["country"] = value
                    filled += 1
            hotspot["location"] = self._place(
                hotspot.get("city", ""),
                hotspot.get("country", ""),
                hotspot["lat"],
                hotspot["lng"],
            )
        return filled

    # ── Lookups ────────────────────────────────────────────────────

    def in_bbox(self, bbox, limit: int | None = None) -> list[dict]:
        south, north, west, east = bbox
        rows = [
            h
            for h in self.load()
            if south <= h["lat"] <= north and west <= h["lng"] <= east
        ]
        return rows[:limit] if limit is not None else rows

    def by_ssid(self, ssid: str, limit: int | None = None) -> list[dict]:
        needle = str(ssid or "").strip().lower()
        if not needle:
            return []
        rows = [h for h in self.load() if needle in h["ssid"].lower()]
        return rows[:limit] if limit is not None else rows

    def by_bssid(self, bssid: str, limit: int | None = None) -> list[dict]:
        mac = normalize_mac(bssid)
        if not mac:
            return []
        rows = [h for h in self.load() if h["bssid"] == mac]
        if not rows:
            rows = [h for h in self.load() if mac in h["bssid"]]
        return rows[:limit] if limit is not None else rows
