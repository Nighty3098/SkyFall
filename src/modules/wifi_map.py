"""Public Wi-Fi hotspot lookup.

Backed by the Supabase/PostgREST ``hotspots_public`` view used by the
"WiFi Passwords" mobile app.  A city name (or an explicit ``lat, lng`` pair)
is resolved to a geographic bounding box through Nominatim, the hotspots
inside that box are fetched, and - for the subset the owner published on the
web (``public_web``) - their passwords are pulled from the
``get_hotspot_password`` RPC.
"""

import asyncio
import math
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

# Hard bounds for every public entry point.  ``None`` in a caller's argument
# list means "use the documented default", never "fetch everything".
DEFAULT_LIMIT = 1000
MAX_LIMIT = 10000
MAX_CANDIDATES = MAX_LIMIT
COORD_DELTA = 0.1
PAGE_SIZE = 1000
MAX_PAGES = 10
PASSWORD_WORKERS = 16
PASSWORD_LIMIT = 100

# The public view holds millions of hotspots, so the worldwide layer is a
# bounded sample spread across the whole id range instead of every row.
GLOBAL_LIMIT = 10000
WORLD_MAX_LIMIT = GLOBAL_LIMIT
WORLD_MAX_REFILL_PAGES = 4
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

    @staticmethod
    def _coerce_limit(limit, default: int, maximum: int):
        """Return ``(bounded_limit, clamped)`` for a caller supplied limit.

        ``None`` selects ``default``.  Negative limits become zero, huge or
        non-finite limits clamp to ``maximum``, and invalid values fall back
        to ``default``.  The result is always a finite non-negative integer
        no larger than ``maximum``.
        """
        maximum = max(0, int(maximum))
        default = max(0, min(int(default), maximum))
        if limit is None:
            return default, False
        if isinstance(limit, bool):
            return default, True
        clamped = False
        try:
            if isinstance(limit, float):
                if math.isnan(limit):
                    return default, True
                if math.isinf(limit):
                    return (maximum if limit > 0 else 0), True
                value = int(limit)
                if value != limit:
                    clamped = True
            elif isinstance(limit, int):
                value = limit
            else:
                text = str(limit).strip()
                if not text:
                    return default, True
                value = int(text)
        except (TypeError, ValueError, OverflowError):
            return default, True
        if value < 0:
            return 0, True
        if value > maximum:
            return maximum, True
        return value, clamped

    def _attach_passwords(self, hotspots, timeout: int = 20):
        targets = [h for h in hotspots if h.get("public_web") and h.get("has_password")]
        limit = max(0, int(PASSWORD_LIMIT))
        selected = targets[:limit]
        meta = {
            "password_candidates": len(targets),
            "password_lookups": len(selected),
            "password_truncated": len(selected) < len(targets),
            "password_limit": limit,
        }
        if not selected:
            return meta

        workers = max(1, min(int(PASSWORD_WORKERS), len(selected)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self.get_password, h["id"], timeout): h for h in selected
            }
            for future in as_completed(futures):
                hotspot = futures[future]
                try:
                    hotspot["password"] = future.result()
                except Exception as e:
                    logger.debug(f"Password lookup failed for {hotspot['id']}: {e}")
                    hotspot["password"] = None
        return meta

    # ── Hotspots ──────────────────────────────────────────────────

    def _fetch_all_with_meta(self, bbox, limit, timeout: int = 20):
        """Fetch hotspots in ``bbox`` and return ``(records, metadata)``.

        Paging is bounded by both the (finite) requested limit and
        ``MAX_PAGES``.  The metadata reports the applied limit, pages and
        candidate rows fetched, and whether any bound truncated the result.
        """
        effective_limit, limit_clamped = self._coerce_limit(
            limit, DEFAULT_LIMIT, MAX_LIMIT
        )
        max_pages = max(0, int(MAX_PAGES))
        candidate_cap = max(0, min(int(MAX_CANDIDATES), MAX_LIMIT))
        effective_limit = min(effective_limit, candidate_cap)
        meta = {
            "limit": effective_limit,
            "requested_limit": effective_limit,
            "limit_clamped": limit_clamped,
            "pages": 0,
            "candidates": 0,
            "page_cap": max_pages,
            "limit_reached": False,
            "page_limit_reached": False,
            "truncated": limit_clamped,
        }
        if effective_limit <= 0:
            return [], meta
        if max_pages <= 0:
            meta["page_limit_reached"] = True
            meta["truncated"] = True
            return [], meta

        page_size = min(PAGE_SIZE, effective_limit)
        records = []
        offset = 0
        pages = 0
        last_batch_full = False
        for _ in range(max_pages):
            remaining = effective_limit - len(records)
            if remaining <= 0:
                break
            size = min(page_size, remaining)
            response = requests.get(
                self.base_url,
                params=self.build_params(bbox, size, offset),
                headers=self.headers,
                timeout=timeout,
            )
            response.raise_for_status()
            raw_batch = response.json() or []
            pages += 1
            batch = list(raw_batch)[:size]
            records.extend(batch)
            offset += len(batch)
            last_batch_full = len(batch) == size
            if not last_batch_full:
                break

        meta["pages"] = pages
        meta["candidates"] = len(records)
        if len(records) >= effective_limit:
            meta["limit_reached"] = True
            if last_batch_full:
                meta["truncated"] = True
        elif pages >= max_pages and last_batch_full:
            meta["page_limit_reached"] = True
            meta["truncated"] = True
        if limit_clamped:
            meta["truncated"] = True
        return records, meta

    def _fetch_all(self, bbox, limit, timeout: int = 20):
        """Fetch bounded hotspot rows in ``bbox`` (compatibility wrapper).

        ``limit=None`` now uses ``DEFAULT_LIMIT`` rather than fetching every
        row; pass a larger finite value up to ``MAX_LIMIT`` if needed.
        """
        records, _ = self._fetch_all_with_meta(bbox, limit, timeout)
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
        fetch_meta: dict | None = None,
    ):
        hotspots = [
            self._normalize(item)
            for item in records
            if item.get("lat") is not None and item.get("lng") is not None
        ]
        password_count = 0
        password_meta = {
            "password_candidates": 0,
            "password_lookups": 0,
            "password_truncated": False,
            "password_limit": max(0, int(PASSWORD_LIMIT)),
        }
        if with_passwords:
            password_meta = self._attach_passwords(hotspots, timeout=timeout)
            password_count = sum(1 for h in hotspots if h.get("password"))

        result = {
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
        if fetch_meta:
            result.update(fetch_meta)
        result.update(password_meta)
        return result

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
            records, fetch_meta = self._fetch_all_with_meta(
                location["bbox"], limit, timeout
            )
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
            fetch_meta=fetch_meta,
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
            records, fetch_meta = self._fetch_all_with_meta(bbox, limit, timeout)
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
            fetch_meta=fetch_meta,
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
        effective_limit, limit_clamped = self._coerce_limit(
            limit, DEFAULT_LIMIT, MAX_LIMIT
        )
        candidate_cap = max(0, min(int(MAX_CANDIDATES), MAX_LIMIT))
        effective_limit = min(effective_limit, candidate_cap)
        fetch_meta = {
            "limit": effective_limit,
            "requested_limit": effective_limit,
            "limit_clamped": limit_clamped,
            "pages": 0,
            "candidates": 0,
            "page_cap": 1,
            "limit_reached": False,
            "page_limit_reached": False,
            "truncated": limit_clamped,
        }
        records = []
        if effective_limit > 0:
            params = [
                ("select", HOTSPOT_COLUMNS),
                ("ssid", f"ilike.*{self._escape_like(ssid)}*"),
                ("order", "id.desc"),
                ("limit", str(effective_limit)),
            ]
            try:
                response = requests.get(
                    self.base_url, params=params, headers=self.headers, timeout=timeout
                )
                response.raise_for_status()
                records = list(response.json() or [])[:effective_limit]
            except Exception as e:
                logger.error(f"WifiMap SSID search failed for '{ssid}': {e}")
                return {"query": ssid, "error": f"SSID search failed: {e}"}
            fetch_meta["pages"] = 1
            fetch_meta["candidates"] = len(records)
            if len(records) >= effective_limit:
                fetch_meta["limit_reached"] = True
                fetch_meta["truncated"] = True
        return self._result(
            records,
            ssid,
            f"SSID contains '{ssid}'",
            0.0,
            0.0,
            None,
            with_passwords,
            timeout,
            fetch_meta=fetch_meta,
        )

    def search_world(
        self,
        limit: int | None = GLOBAL_LIMIT,
        timeout: int = 20,
        *,
        rng: random.Random | None = None,
        seed: int | None = None,
    ):
        """Return a bounded, deterministic sample of hotspots worldwide.

        No bounding box and no password lookups.  Planned pages are taken
        from non-overlapping windows spread across the whole id range.  A
        caller may pass ``rng`` or ``seed`` for reproducible jitter inside each
        window; without either, offsets are deterministic centres.  If a page
        is short or contains duplicate ids, bounded refill pages sample
        unvisited gaps until the requested unique target is reached or the
        retry/page caps are hit.  Result metadata reports requested/returned
        counts, the sampling method, and whether the sample was truncated.
        """
        try:
            total = self._count(timeout)
        except Exception as e:
            logger.error(f"WifiMap count failed: {e}")
            return {"query": "Worldwide", "error": f"Hotspot count failed: {e}"}

        if not total:
            return {"query": "Worldwide", "error": "No hotspots available."}
        total = int(total)
        if total <= 0:
            return {"query": "Worldwide", "error": "No hotspots available."}

        effective_limit, limit_clamped = self._coerce_limit(
            limit, GLOBAL_LIMIT, WORLD_MAX_LIMIT
        )
        target = min(total, effective_limit)
        max_pages = max(0, int(MAX_PAGES))
        page_size = min(PAGE_SIZE, target) if target > 0 else 0
        desired_chunks = (
            max(1, (target + page_size - 1) // page_size) if target > 0 else 0
        )
        planned_pages = min(desired_chunks, max_pages) if target > 0 else 0

        boundaries = (
            [
                (i * total // planned_pages, (i + 1) * total // planned_pages)
                for i in range(planned_pages)
            ]
            if planned_pages
            else []
        )
        capacities = [min(PAGE_SIZE, end - start) for start, end in boundaries]
        planned_target = target
        if desired_chunks > planned_pages and planned_pages:
            planned_target = min(target, planned_pages * page_size)
        planned_target = min(planned_target, sum(capacities))

        sizes = []
        if planned_pages and planned_target > 0:
            suffix_capacities = [0] * (planned_pages + 1)
            for i in range(planned_pages - 1, -1, -1):
                suffix_capacities[i] = suffix_capacities[i + 1] + capacities[i]
            remaining_target = planned_target
            for i in range(planned_pages):
                slots = planned_pages - i
                min_take = max(0, remaining_target - suffix_capacities[i + 1])
                desired = (remaining_target + slots - 1) // slots
                take = min(capacities[i], remaining_target, max(min_take, desired))
                sizes.append(take)
                remaining_target -= take

        if rng is None and seed is not None:
            rng = random.Random(seed)
        method = (
            "seeded_non_overlapping_windows"
            if rng is not None
            else "deterministic_non_overlapping_windows"
        )

        records = []
        seen = set()
        visited = []
        pages_fetched = 0
        refill_pages = 0
        try:
            for i, (start, end) in enumerate(boundaries):
                size = sizes[i]
                if size <= 0:
                    continue
                slack = (end - start) - size
                if rng is not None and slack > 0:
                    offset = start + rng.randint(0, slack)
                else:
                    offset = start + max(0, slack) // 2
                offset = max(0, min(offset, max(0, total - size)))
                response = requests.get(
                    self.base_url,
                    params=self.build_global_params(size, offset),
                    headers=self.headers,
                    timeout=timeout,
                )
                response.raise_for_status()
                pages_fetched += 1
                visited.append((offset, min(total, offset + size)))
                batch = list(response.json() or [])[:size]
                for item in batch:
                    hotspot_id = item.get("id")
                    if hotspot_id in seen:
                        continue
                    seen.add(hotspot_id)
                    records.append(item)
                    if len(records) >= planned_target:
                        break
                if len(records) >= planned_target:
                    break

            refill_attempts = 0
            max_refills = max(0, int(WORLD_MAX_REFILL_PAGES))
            while (
                len(records) < planned_target
                and pages_fetched < max_pages
                and refill_attempts < max_refills
            ):
                merged = sorted(
                    (max(0, start), min(total, end))
                    for start, end in visited
                    if end > start
                )
                gaps = []
                cursor = 0
                for start, end in merged:
                    if start > cursor:
                        gaps.append((cursor, start))
                    cursor = max(cursor, end)
                if cursor < total:
                    gaps.append((cursor, total))
                if not gaps:
                    break
                gap_start, gap_end = max(
                    gaps, key=lambda gap: (gap[1] - gap[0], -gap[0])
                )
                need = planned_target - len(records)
                size = min(PAGE_SIZE, need, gap_end - gap_start)
                if size <= 0:
                    break
                slack = (gap_end - gap_start) - size
                if rng is not None and slack > 0:
                    offset = gap_start + rng.randint(0, slack)
                else:
                    offset = gap_start + max(0, slack) // 2
                response = requests.get(
                    self.base_url,
                    params=self.build_global_params(size, offset),
                    headers=self.headers,
                    timeout=timeout,
                )
                response.raise_for_status()
                pages_fetched += 1
                refill_pages += 1
                refill_attempts += 1
                visited.append((offset, min(total, offset + size)))
                batch = list(response.json() or [])[:size]
                for item in batch:
                    hotspot_id = item.get("id")
                    if hotspot_id in seen:
                        continue
                    seen.add(hotspot_id)
                    records.append(item)
                    if len(records) >= planned_target:
                        break
        except Exception as e:
            logger.error(f"WifiMap worldwide hotspot fetch failed: {e}")
            return {"query": "Worldwide", "error": f"Hotspot request failed: {e}"}

        hotspots = [
            self._normalize(item)
            for item in records
            if item.get("lat") is not None and item.get("lng") is not None
        ]
        returned = len(hotspots)
        truncated = bool(limit_clamped or returned < target)
        limit_reached = bool(target > 0 and (target < total or limit_clamped))
        page_limit_reached = bool(
            desired_chunks > planned_pages
            or (returned < target and max_pages > 0 and pages_fetched >= max_pages)
        )
        sampling = {
            "requested": target,
            "returned": returned,
            "method": method,
            "truncated": truncated,
            "requested_limit": effective_limit,
            "limit_clamped": limit_clamped,
            "limit_reached": limit_reached,
            "page_limit_reached": page_limit_reached,
            "total_available": total,
            "pages": pages_fetched,
            "planned_pages": planned_pages,
            "refill_pages": refill_pages,
            "candidates": len(records),
            "unique": len(seen),
            "page_cap": max_pages,
        }
        return {
            "query": "Worldwide",
            "location": "Worldwide",
            "lat": 20.0,
            "lng": 0.0,
            "bbox": WORLD_BBOX,
            "total": returned,
            "total_available": total,
            "public_web": sum(1 for h in hotspots if h.get("public_web")),
            "passwords": 0,
            "hotspots": hotspots,
            "sampled": returned < total,
            "limit": effective_limit,
            "requested": target,
            "returned": returned,
            "method": method,
            "sampling_method": method,
            "truncated": truncated,
            "limit_clamped": limit_clamped,
            "limit_reached": limit_reached,
            "page_limit_reached": page_limit_reached,
            "pages": pages_fetched,
            "candidates": len(records),
            "sampling": sampling,
        }

    async def search_world_async(
        self,
        limit: int | None = GLOBAL_LIMIT,
        timeout: int = 20,
        *,
        rng: random.Random | None = None,
        seed: int | None = None,
    ):
        return await asyncio.to_thread(
            self.search_world, limit, timeout, rng=rng, seed=seed
        )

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
