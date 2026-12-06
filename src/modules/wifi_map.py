"""Public Wi-Fi hotspot lookup.

Backed by the Supabase/PostgREST ``hotspots_public`` view used by the
"WiFi Passwords" mobile app.  A city name (or an explicit ``lat, lng`` pair)
is resolved to a geographic bounding box through Nominatim, the hotspots
inside that box are fetched, and - for the subset the owner published on the
web (``public_web``) - their passwords are pulled from the
``get_hotspot_password`` RPC.
"""

import asyncio
import random
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from loguru import logger

BASE_URL = "https://auth.wifi-passwords.com/rest/v1/hotspots_public"
PASSWORD_RPC_URL = "https://auth.wifi-passwords.com/rest/v1/rpc/get_hotspot_password"
API_KEY = "sb_publishable_DSQWCiq5aRxSI-NDPwDhjw_ybBv976h"

HOTSPOT_COLUMNS = (
    "id,ssid,security_type,has_password,has_password_or_open,is_public,"
    "public_web,user_name,country,city,lat,lng,p_internet,region_id,"
    "last_seen,last_connection_at,created_at"
)
# The public view does not expose a vendor column; vendor data comes from the
# optional local WiGLE database.

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "SkyFallWifiMap/1.0 (+https://github.com/Nighty3098/SkyFall)"

DEFAULT_LIMIT = None
COORD_DELTA = 0.1
PAGE_SIZE = 1000
MAX_PAGES = 1000
PASSWORD_WORKERS = 16

# The public view holds millions of hotspots, so the worldwide layer is a
# bounded sample spread across the whole id range instead of every row.
GLOBAL_LIMIT = 10000
WORLD_BBOX = (-85.0, 85.0, -180.0, 180.0)

# ``security_type`` is a numeric enum in the app.  The names below are a
# best-effort mapping inferred from the API (4 == open, 2 == WPA/WPA2); codes
# without a confident name fall back to ``Type <n>``.
SECURITY_TYPES = {
    -1: "Unknown",
    0: "WPA",
    1: "WEP",
    2: "WPA/WPA2",
    3: "WPA2",
    4: "Open",
    5: "WPA3",
}


class WifiMap:
    def __init__(self, api_key: str = API_KEY):
        logger.debug("Init: WifiMap")
        self.base_url = BASE_URL
        self.password_rpc_url = PASSWORD_RPC_URL
        self.api_key = api_key
        self.headers = {
            "apikey": self.api_key,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }

    # ── Helpers ───────────────────────────────────────────────────

    @staticmethod
    def parse_coords(text: str):
        """Parse ``"lat, lng"`` into a ``(lat, lng)`` tuple (or ``None``)."""
        if not text or "," not in text:
            return None
        parts = [p.strip() for p in text.split(",")]
        if len(parts) != 2:
            return None
        try:
            lat, lng = float(parts[0]), float(parts[1])
        except ValueError:
            return None
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return None
        return lat, lng

    @staticmethod
    def security_name(code):
        if code is None:
            return "Unknown"
        return SECURITY_TYPES.get(code, f"Type {code}")

    @staticmethod
    def build_params(
        bbox,
        limit: int = PAGE_SIZE,
        offset: int = 0,
        select: str = HOTSPOT_COLUMNS,
    ):
        """Build the PostgREST query parameters for a ``(s, n, w, e)`` box."""
        south, north, west, east = bbox
        return [
            ("select", select),
            ("lat", f"gte.{south}"),
            ("lat", f"lte.{north}"),
            ("lng", f"gte.{west}"),
            ("lng", f"lte.{east}"),
            ("order", "id.asc"),
            ("limit", str(limit)),
            ("offset", str(offset)),
        ]

    @staticmethod
    def build_global_params(limit: int, offset: int, select: str = HOTSPOT_COLUMNS):
        """Build query parameters for an unbounded (worldwide) page."""
        return [
            ("select", select),
            ("order", "id.asc"),
            ("limit", str(limit)),
            ("offset", str(offset)),
        ]

    def _count(self, timeout: int = 20):
        """Return the exact row count reported by PostgREST, if available."""
        headers = {**self.headers, "Prefer": "count=exact"}
        response = requests.get(
            self.base_url,
            params={"select": "id", "limit": 1},
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()
        content_range = response.headers.get("content-range", "")
        try:
            return int(content_range.rsplit("/", 1)[1])
        except (IndexError, ValueError):
            return None

    # ── Geocoding ─────────────────────────────────────────────────

    def geocode(self, query: str, timeout: int = 20):
        """Resolve a city name or ``lat, lng`` pair into a bounding box."""
        coords = self.parse_coords(query)
        if coords is not None:
            lat, lng = coords
            return {
                "display_name": f"{lat:.5f}, {lng:.5f}",
                "lat": lat,
                "lng": lng,
                "bbox": (
                    lat - COORD_DELTA,
                    lat + COORD_DELTA,
                    lng - COORD_DELTA,
                    lng + COORD_DELTA,
                ),
            }

        response = requests.get(
            NOMINATIM_URL,
            params={"q": query, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        if not data:
            return None

        top = data[0]
        south, north, west, east = (float(v) for v in top["boundingbox"])
        return {
            "display_name": top.get("display_name", query),
            "lat": float(top.get("lat", (south + north) / 2)),
            "lng": float(top.get("lon", (west + east) / 2)),
            "bbox": (south, north, west, east),
        }

    # ── Passwords ─────────────────────────────────────────────────

    def get_password(self, hotspot_id, timeout: int = 20):
        """Fetch a hotspot password via the ``get_hotspot_password`` RPC.

        The RPC only returns a value for hotspots whose owner published the
        password on the web (``public_web == true``); it is ``null`` for the
        rest.  Returns the password string or ``None``.
        """
        response = requests.post(
            self.password_rpc_url,
            json={"p_id": hotspot_id},
            headers=self.headers,
            timeout=timeout,
        )
        response.raise_for_status()
        value = response.json()
        return value if isinstance(value, str) and value else None

    def _attach_passwords(self, hotspots, timeout: int = 20):
        targets = [h for h in hotspots if h.get("public_web") and h.get("has_password")]
        if not targets:
            return

        with ThreadPoolExecutor(max_workers=PASSWORD_WORKERS) as pool:
            futures = {
                pool.submit(self.get_password, h["id"], timeout): h for h in targets
            }
            for future in as_completed(futures):
                hotspot = futures[future]
                try:
                    hotspot["password"] = future.result()
                except Exception as e:
                    logger.debug(f"Password lookup failed for {hotspot['id']}: {e}")
                    hotspot["password"] = None

    # ── Hotspots ──────────────────────────────────────────────────

    def _fetch_all(self, bbox, limit, timeout: int = 20):
        """Fetch every hotspot in ``bbox``, paging past the 1000-row server cap.

        ``limit`` caps the total number of rows; ``None`` means "all".
        """
        page_size = PAGE_SIZE
        if limit is not None:
            page_size = min(PAGE_SIZE, limit)

        records = []
        offset = 0
        for _ in range(MAX_PAGES):
            size = page_size
            if limit is not None:
                size = min(size, limit - len(records))
                if size <= 0:
                    break
            response = requests.get(
                self.base_url,
                params=self.build_params(bbox, size, offset),
                headers=self.headers,
                timeout=timeout,
            )
            response.raise_for_status()
            batch = response.json()
            records.extend(batch)
            if len(batch) < size:
                break
            offset += len(batch)
        return records

    @staticmethod
    def _bbox_of(hotspots):
        if not hotspots:
            return WORLD_BBOX
        lats = [h["lat"] for h in hotspots]
        lngs = [h["lng"] for h in hotspots]
        return min(lats), max(lats), min(lngs), max(lngs)

    def _result(
        self,
        records,
        query: str,
        location: str,
        lat: float,
        lng: float,
        bbox,
        with_passwords: bool,
        timeout: int,
    ):
        hotspots = [
            self._normalize(item)
            for item in records
            if item.get("lat") is not None and item.get("lng") is not None
        ]
        password_count = 0
        if with_passwords:
            self._attach_passwords(hotspots, timeout=timeout)
            password_count = sum(1 for h in hotspots if h.get("password"))

        return {
            "query": query,
            "location": location,
            "lat": lat,
            "lng": lng,
            "bbox": bbox or self._bbox_of(hotspots),
            "total": len(hotspots),
            "public_web": sum(1 for h in hotspots if h.get("public_web")),
            "passwords": password_count,
            "hotspots": hotspots,
        }

    def search(
        self,
        query: str,
        limit: int | None = DEFAULT_LIMIT,
        timeout: int = 20,
        with_passwords: bool = True,
    ):
        """Return the public hotspots inside the bounding box of ``query``."""
        if not query or not query.strip():
            return {"query": query, "error": "Empty query."}
        query = query.strip()

        try:
            location = self.geocode(query, timeout=timeout)
        except Exception as e:
            logger.error(f"WifiMap geocoding failed for '{query}': {e}")
            return {"query": query, "error": f"Geocoding failed: {e}"}

        if location is None:
            return {"query": query, "error": f"Could not locate '{query}'."}

        try:
            records = self._fetch_all(location["bbox"], limit, timeout)
        except Exception as e:
            logger.error(f"WifiMap hotspot fetch failed for '{query}': {e}")
            return {"query": query, "error": f"Hotspot request failed: {e}"}

        return self._result(
            records,
            query,
            location["display_name"],
            location["lat"],
            location["lng"],
            location["bbox"],
            with_passwords,
            timeout,
        )

    def search_bbox(
        self,
        bbox,
        limit: int | None = DEFAULT_LIMIT,
        timeout: int = 20,
        with_passwords: bool = False,
    ):
        """Return hotspots inside an explicit ``(s, n, w, e)`` bounding box."""
        try:
            records = self._fetch_all(bbox, limit, timeout)
        except Exception as e:
            logger.error(f"WifiMap bbox fetch failed for {bbox}: {e}")
            return {"query": "viewport", "error": f"Hotspot request failed: {e}"}
        south, north, west, east = bbox
        return self._result(
            records,
            "viewport",
            "Map viewport",
            (south + north) / 2,
            (west + east) / 2,
            bbox,
            with_passwords,
            timeout,
        )

    @staticmethod
    def _escape_like(text: str) -> str:
        value = str(text).strip()
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def search_by_ssid(
        self,
        ssid: str,
        limit: int | None = DEFAULT_LIMIT,
        timeout: int = 20,
        with_passwords: bool = True,
    ):
        """Return hotspots whose SSID contains ``ssid`` (case-insensitive)."""
        ssid = str(ssid or "").strip()
        if not ssid:
            return {"query": ssid, "error": "Empty SSID."}
        params = [
            ("select", HOTSPOT_COLUMNS),
            ("ssid", f"ilike.*{self._escape_like(ssid)}*"),
            ("order", "id.desc"),
            ("limit", str(limit if limit is not None else PAGE_SIZE)),
        ]
        try:
            response = requests.get(
                self.base_url, params=params, headers=self.headers, timeout=timeout
            )
            response.raise_for_status()
            records = response.json()
        except Exception as e:
            logger.error(f"WifiMap SSID search failed for '{ssid}': {e}")
            return {"query": ssid, "error": f"SSID search failed: {e}"}
        return self._result(
            records,
            ssid,
            f"SSID contains '{ssid}'",
            0.0,
            0.0,
            None,
            with_passwords,
            timeout,
        )

    def search_world(
        self,
        limit: int | None = GLOBAL_LIMIT,
        timeout: int = 20,
    ):
        """Return a bounded sample of hotspots from every country.

        No bounding box and no password lookups: the view has millions of
        rows, so pages are taken from evenly spread offsets across the whole
        dataset to keep the map worldwide and responsive.
        """
        try:
            total = self._count(timeout)
        except Exception as e:
            logger.error(f"WifiMap count failed: {e}")
            return {"query": "Worldwide", "error": f"Hotspot count failed: {e}"}

        if not total:
            return {"query": "Worldwide", "error": "No hotspots available."}

        target = min(total, limit) if limit is not None else total
        page_size = min(PAGE_SIZE, target)
        chunk_count = max(1, (target + page_size - 1) // page_size)
        step = max(1, (total - page_size) // chunk_count)
        rng = random.Random()

        records = []
        seen = set()
        try:
            for i in range(chunk_count):
                size = min(page_size, target - len(records))
                if size <= 0:
                    break
                offset = i * step + rng.randint(0, step)
                offset = min(offset, max(0, total - size))
                response = requests.get(
                    self.base_url,
                    params=self.build_global_params(size, offset),
                    headers=self.headers,
                    timeout=timeout,
                )
                response.raise_for_status()
                for item in response.json():
                    hotspot_id = item.get("id")
                    if hotspot_id in seen:
                        continue
                    seen.add(hotspot_id)
                    records.append(item)
                    if len(records) >= target:
                        break
        except Exception as e:
            logger.error(f"WifiMap worldwide hotspot fetch failed: {e}")
            return {"query": "Worldwide", "error": f"Hotspot request failed: {e}"}

        hotspots = [
            self._normalize(item)
            for item in records
            if item.get("lat") is not None and item.get("lng") is not None
        ]
        return {
            "query": "Worldwide",
            "location": "Worldwide",
            "lat": 20.0,
            "lng": 0.0,
            "bbox": WORLD_BBOX,
            "total": len(hotspots),
            "total_available": total,
            "public_web": sum(1 for h in hotspots if h.get("public_web")),
            "passwords": 0,
            "hotspots": hotspots,
            "sampled": len(hotspots) < total,
        }

    async def search_world_async(
        self,
        limit: int | None = GLOBAL_LIMIT,
        timeout: int = 20,
    ):
        return await asyncio.to_thread(self.search_world, limit, timeout)

    async def search_bbox_async(
        self,
        bbox,
        limit: int | None = DEFAULT_LIMIT,
        timeout: int = 20,
        with_passwords: bool = False,
    ):
        return await asyncio.to_thread(
            self.search_bbox, bbox, limit, timeout, with_passwords
        )

    async def search_by_ssid_async(
        self,
        ssid: str,
        limit: int | None = DEFAULT_LIMIT,
        timeout: int = 20,
        with_passwords: bool = True,
    ):
        return await asyncio.to_thread(
            self.search_by_ssid, ssid, limit, timeout, with_passwords
        )

    async def search_async(
        self,
        query: str,
        limit: int | None = DEFAULT_LIMIT,
        timeout: int = 20,
        with_passwords: bool = True,
    ):
        return await asyncio.to_thread(
            self.search, query, limit, timeout, with_passwords
        )

    @classmethod
    def _normalize(cls, item: dict) -> dict:
        code = item.get("security_type")
        return {
            "id": item.get("id"),
            "ssid": item.get("ssid") or "",
            "security_type": code,
            "security": cls.security_name(code),
            "has_password": bool(item.get("has_password")),
            "has_password_or_open": bool(item.get("has_password_or_open")),
            "is_public": bool(item.get("is_public")),
            "public_web": bool(item.get("public_web")),
            "user_name": item.get("user_name") or "",
            "country": item.get("country") or "",
            "city": item.get("city") or "",
            "region_id": item.get("region_id"),
            "lat": float(item["lat"]),
            "lng": float(item["lng"]),
            "p_internet": item.get("p_internet"),
            "last_seen": item.get("last_seen") or "",
            "last_connection_at": item.get("last_connection_at") or "",
            "created_at": item.get("created_at") or "",
            "password": None,
            "vendor": item.get("Vendor") or item.get("vendor") or "",
        }
