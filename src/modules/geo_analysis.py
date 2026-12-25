"""Geo analysis: sun/shadow geometry, NASA FIRMS fires and GDACS disasters.

* **Sun / shadow** — computed locally with ``suncalc`` (no API key).  From a
  coordinate and a UTC time it returns the sun position and the direction /
  length ratio of a cast shadow.  The inverse search finds candidate
  coordinates whose shadow matches an observed ratio and direction.
* **NASA FIRMS** — active fire detections (requires a free ``MAP_KEY``).
* **GDACS** — global disaster alerts (no key).

Shadow-search inputs are validated and raise :class:`GeoValidationError` (a
``ValueError``) for invalid measurements or grids that exceed the documented
limits.  All network providers are best-effort and never raise.
"""

import csv
import io
import math
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, quote_plus

import httpx
from loguru import logger

TIMEOUT = 30.0
_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:151.0) Gecko/20100101 Firefox/151.0"

FIRMS_API = "https://firms.modaps.eosdis.nasa.gov/api"
GDACS_API = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"

# Inverse shadow-search limits.  A shadow ratio is shadow length / object
# height.  Ratios above MAX_SHADOW_RATIO correspond to a sun altitude below
# MIN_SHADOW_ALTITUDE_DEG (~0.057 deg), where shadows are effectively
# unbounded and measurements are not physically meaningful for a grid search.
MAX_SHADOW_RATIO = 1000.0
MIN_SHADOW_ALTITUDE_DEG = math.degrees(math.atan2(1.0, MAX_SHADOW_RATIO))
MIN_SHADOW_STEP_DEG = 0.01
MAX_SHADOW_SEARCH_CANDIDATES = 100_000


class GeoValidationError(ValueError):
    """Raised for malformed geo-analysis inputs or unsafe search grids."""


GDACS_EVENTS = {
    "EQ": "Earthquakes",
    "TC": "Tropical cyclones",
    "FL": "Floods",
    "VO": "Volcanoes",
    "WF": "Wildfires",
    "DR": "Droughts",
}

FIRMS_SOURCES = {
    "VIIRS_SNPP_NRT": "VIIRS SNPP (NRT)",
    "VIIRS_NOAA20_NRT": "VIIRS NOAA-20 (NRT)",
    "MODIS_NRT": "MODIS (NRT)",
    "VIIRS_SNPP_SP": "VIIRS SNPP (standard)",
}


def _normalize_deg(value: float) -> float:
    return value % 360.0


def _angle_diff(a: float, b: float) -> float:
    """Smallest absolute difference between two compass angles in degrees."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _finite_number(value, name: str) -> float:
    if isinstance(value, bool):
        raise GeoValidationError(f"{name} must be a finite number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise GeoValidationError(f"{name} must be a finite number.") from exc
    if not math.isfinite(number):
        raise GeoValidationError(f"{name} must be finite.")
    return number


def _validate_range(
    value, name: str, minimum: float, maximum: float
) -> tuple[float, float]:
    if isinstance(value, (str, bytes)):
        raise GeoValidationError(f"{name} must be a two-value range.")
    try:
        first, second = value
    except (TypeError, ValueError) as exc:
        raise GeoValidationError(f"{name} must be a two-value range.") from exc
    lo = _finite_number(first, name)
    hi = _finite_number(second, name)
    if not (minimum <= lo <= maximum and minimum <= hi <= maximum):
        raise GeoValidationError(
            f"{name} bounds must be between {minimum:g} and {maximum:g} degrees."
        )
    return (lo, hi) if lo <= hi else (hi, lo)


def _redact_firms_key(text: str, map_key: str) -> str:
    """Remove a FIRMS key (including URL-encoded forms) from a message."""
    if not map_key or not text:
        return text
    variants = {map_key, quote(map_key, safe=""), quote_plus(map_key)}
    for variant in sorted(variants, key=len, reverse=True):
        if variant:
            text = re.sub(
                re.escape(variant),
                "[REDACTED]",
                text,
                flags=re.IGNORECASE,
            )
    return text


def _sanitize_firms_error(text, map_key: str, limit: int = 200) -> str:
    """Return a bounded FIRMS error string with secrets and URLs removed."""
    message = _redact_firms_key(str(text or ""), map_key)
    message = re.sub(
        r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s'\"<>]+", "[REDACTED_URL]", message
    )
    message = " ".join(message.split())
    if len(message) > limit:
        message = message[:limit].rstrip() + "..."
    return message


class GeoAnalysis:
    """Sun/shadow math plus FIRMS and GDACS lookups."""

    def __init__(self, timeout: float = TIMEOUT):
        logger.debug("Init: GeoAnalysis")
        self.timeout = timeout
        self.firms_key = ""

    # ── Sun / shadow ──────────────────────────────────────────────

    @staticmethod
    def sun_shadow(lat: float, lon: float, when: datetime) -> dict:
        from suncalc import get_position

        lat = _finite_number(lat, "latitude")
        lon = _finite_number(lon, "longitude")
        if not -90.0 <= lat <= 90.0:
            raise GeoValidationError("latitude must be between -90 and 90 degrees.")
        if not -180.0 <= lon <= 180.0:
            raise GeoValidationError("longitude must be between -180 and 180 degrees.")
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        pos = get_position(when, lon, lat)
        azimuth = float(pos["azimuth"])
        altitude = float(pos["altitude"])
        if not (math.isfinite(azimuth) and math.isfinite(altitude)):
            raise GeoValidationError(
                "Sun position calculation returned non-finite data."
            )

        # suncalc azimuth: radians from south, positive towards west.
        sun_bearing = _normalize_deg(math.degrees(azimuth) + 180.0)
        shadow_bearing = _normalize_deg(sun_bearing + 180.0)
        altitude_deg = math.degrees(altitude)

        ratio = None
        if altitude > 0.0:
            tan_altitude = math.tan(altitude)
            if math.isfinite(tan_altitude) and tan_altitude > 0.0:
                candidate = 1.0 / tan_altitude
                if math.isfinite(candidate):
                    ratio = candidate

        return {
            "latitude": lat,
            "longitude": lon,
            "time_utc": when.astimezone(UTC).isoformat(),
            "sun_altitude_deg": round(altitude_deg, 3),
            "sun_azimuth_deg": round(sun_bearing, 3),
            "shadow_bearing_deg": round(shadow_bearing, 3),
            "shadow_ratio": round(ratio, 4) if ratio is not None else None,
            "sun_up": altitude > 0.0,
        }

    @staticmethod
    def shadow_search(
        shadow_ratio: float,
        shadow_bearing: float,
        when: datetime,
        lat_range: tuple[float, float] = (-60.0, 60.0),
        lon_range: tuple[float, float] = (-180.0, 180.0),
        step: float = 2.0,
        altitude_tol: float = 1.0,
        bearing_tol: float = 3.0,
        max_results: int = 100,
    ) -> list[dict]:
        """Search a coordinate grid for locations matching an observed shadow.

        ``shadow_ratio`` must be finite and in ``(0, MAX_SHADOW_RATIO]``;
        ``shadow_bearing`` must be a finite compass bearing in ``[0, 360]``.
        Ranges must lie within latitude ``[-90, 90]`` / longitude
        ``[-180, 180]``; ``step`` must be at least ``MIN_SHADOW_STEP_DEG``.
        Grid cardinality is checked against ``MAX_SHADOW_SEARCH_CANDIDATES``
        before arrays are allocated or position calculations start.
        Invalid inputs raise :class:`GeoValidationError`.
        """
        ratio = _finite_number(shadow_ratio, "shadow_ratio")
        if ratio <= 0.0:
            raise GeoValidationError("shadow_ratio must be greater than 0.")
        if ratio > MAX_SHADOW_RATIO:
            raise GeoValidationError(
                f"shadow_ratio must be at most {MAX_SHADOW_RATIO:g}; "
                "larger values place the sun at or below the horizon."
            )
        bearing_input = _finite_number(shadow_bearing, "shadow_bearing")
        if not 0.0 <= bearing_input <= 360.0:
            raise GeoValidationError(
                "shadow_bearing must be between 0 and 360 degrees."
            )
        lat_lo, lat_hi = _validate_range(lat_range, "lat_range", -90.0, 90.0)
        lon_lo, lon_hi = _validate_range(lon_range, "lon_range", -180.0, 180.0)
        step = _finite_number(step, "step")
        if step <= 0.0:
            raise GeoValidationError("step must be greater than 0.")
        if step < MIN_SHADOW_STEP_DEG:
            raise GeoValidationError(
                f"step must be at least {MIN_SHADOW_STEP_DEG:g} degrees."
            )
        altitude_tol = _finite_number(altitude_tol, "altitude_tol")
        if altitude_tol < 0.0:
            raise GeoValidationError("altitude_tol must be non-negative.")
        bearing_tol = _finite_number(bearing_tol, "bearing_tol")
        if bearing_tol < 0.0:
            raise GeoValidationError("bearing_tol must be non-negative.")
        if (
            isinstance(max_results, bool)
            or not isinstance(max_results, int)
            or max_results <= 0
        ):
            raise GeoValidationError("max_results must be a positive integer.")

        target_altitude = math.degrees(math.atan2(1.0, ratio))
        if target_altitude <= 0.0:
            raise GeoValidationError(
                "shadow_ratio implies a sun altitude at or below the horizon."
            )
        if target_altitude < MIN_SHADOW_ALTITUDE_DEG - 1e-12:
            raise GeoValidationError(
                "shadow_ratio implies a sun altitude too close to the horizon."
            )
        target_bearing = _normalize_deg(bearing_input + 180.0)

        lat_count = int(math.floor((lat_hi - lat_lo) / step + 1e-9)) + 1
        lon_count = int(math.floor((lon_hi - lon_lo) / step + 1e-9)) + 1
        candidate_count = lat_count * lon_count
        if candidate_count > MAX_SHADOW_SEARCH_CANDIDATES:
            raise GeoValidationError(
                f"Shadow search grid has {candidate_count} candidates, "
                f"exceeding the maximum of {MAX_SHADOW_SEARCH_CANDIDATES}. "
                "Increase step or narrow the coordinate ranges."
            )

        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)

        import numpy as np
        from suncalc import get_position

        lats = np.arange(lat_lo, lat_hi + 1e-9, step)
        lons = np.arange(lon_lo, lon_hi + 1e-9, step)

        results: list[dict] = []
        for lat in lats:
            lat_value = float(lat)
            for lon in lons:
                lon_value = float(lon)
                pos = get_position(when, lon_value, lat_value)
                alt_deg = math.degrees(float(pos["altitude"]))
                if not math.isfinite(alt_deg) or alt_deg <= 0.0:
                    continue
                if abs(alt_deg - target_altitude) > altitude_tol:
                    continue
                azimuth = float(pos["azimuth"])
                if not math.isfinite(azimuth):
                    continue
                bearing = _normalize_deg(math.degrees(azimuth) + 180.0)
                diff = _angle_diff(bearing, target_bearing)
                if diff > bearing_tol:
                    continue
                results.append(
                    {
                        "latitude": round(lat_value, 4),
                        "longitude": round(lon_value, 4),
                        "sun_altitude_deg": round(alt_deg, 3),
                        "shadow_bearing_deg": round(_normalize_deg(bearing + 180.0), 3),
                        "error_deg": round(diff, 3),
                    }
                )
        results.sort(key=lambda r: r["error_deg"])
        return results[:max_results]

    # ── NASA FIRMS ────────────────────────────────────────────────

    async def firms(
        self,
        map_key: str = "",
        source: str = "VIIRS_SNPP_NRT",
        bbox: tuple[float, float, float, float] | None = None,
        day_range: int = 1,
    ) -> dict:
        """Fetch FIRMS CSV detections without exposing the API key on failure.

        The FIRMS API only accepts ``MAP_KEY`` as a URL path segment, so the
        key cannot be moved to a header.  Every exception/error message is
        sanitized before logging or returning; raw URLs and key values are
        never surfaced.
        """
        map_key = str(map_key or self.firms_key or "")
        if not map_key:
            return {"error": "NASA FIRMS MAP_KEY not configured"}
        source = source if source in FIRMS_SOURCES else "VIIRS_SNPP_NRT"
        day_range = max(1, min(int(day_range), 10))
        if bbox:
            lon_lo, lat_lo, lon_hi, lat_hi = bbox
            area = f"{lon_lo},{lat_lo},{lon_hi},{lat_hi}"
        else:
            area = "world"
        encoded_key = quote(map_key, safe="")
        url = f"{FIRMS_API}/area/csv/{encoded_key}/{source}/{area}/{day_range}"

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout, headers={"User-Agent": _USER_AGENT}
            ) as client:
                resp = await client.get(url)
        except Exception as exc:
            detail = _sanitize_firms_error(f"{type(exc).__name__}: {exc}", map_key)
            logger.debug(f"FIRMS request failed: {detail}")
            return {"error": f"NASA FIRMS request failed: {detail}"}
        text = resp.text.strip()
        if resp.status_code != 200 or text.lower().startswith("invalid"):
            detail = _sanitize_firms_error(text, map_key)
            if detail:
                if resp.status_code != 200:
                    detail = f"HTTP {resp.status_code}: {detail}"
            else:
                detail = f"HTTP {resp.status_code}"
            return {"error": detail}

        rows = list(csv.DictReader(io.StringIO(text)))
        fires = []
        for row in rows[:500]:
            try:
                fires.append(
                    {
                        "latitude": float(row.get("latitude", 0)),
                        "longitude": float(row.get("longitude", 0)),
                        "brightness": row.get("bright_ti4")
                        or row.get("brightness", ""),
                        "frp": row.get("frp", ""),
                        "confidence": row.get("confidence", ""),
                        "date": row.get("acq_date", ""),
                        "time": row.get("acq_time", ""),
                        "satellite": row.get("satellite", ""),
                    }
                )
            except (TypeError, ValueError):
                continue
        return {
            "source": source,
            "area": area,
            "day_range": day_range,
            "count": len(rows),
            "fires": fires,
        }

    # ── GDACS ─────────────────────────────────────────────────────

    async def gdacs(
        self,
        event_types: str = "EQ,TC,FL,VO,WF,DR",
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict:
        today = datetime.now(UTC).date()
        date_to = date_to or today.isoformat()
        date_from = date_from or (today - timedelta(days=30)).isoformat()
        params = {
            "eventlist": event_types,
            "from": date_from,
            "to": date_to,
        }
        async with httpx.AsyncClient(
            timeout=self.timeout, headers={"User-Agent": _USER_AGENT}
        ) as client:
            try:
                resp = await client.get(GDACS_API, params=params)
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                logger.debug(f"GDACS error: {exc}")
                return {"error": str(exc)}

        events = []
        for feat in data.get("features", [])[:500]:
            props = feat.get("properties", {})
            coords = (feat.get("geometry") or {}).get("coordinates") or [None, None]
            events.append(
                {
                    "event_type": props.get("eventtype", "?"),
                    "event_id": props.get("eventid", "?"),
                    "name": props.get("name") or props.get("eventname", "?"),
                    "alert_level": props.get("alertlevel", "?"),
                    "country": props.get("country", "?"),
                    "from_date": props.get("fromdate", "?"),
                    "longitude": coords[0],
                    "latitude": coords[1],
                }
            )
        return {
            "date_from": date_from,
            "date_to": date_to,
            "event_types": event_types,
            "count": len(events),
            "events": events,
        }

    # ── Summaries (structured, display-ready) ─────────────────────

    @staticmethod
    def summarize_sun_shadow(data: dict) -> dict:
        out: dict = {
            "Coordinates": f"{data['latitude']}, {data['longitude']}",
            "Time (UTC)": data["time_utc"],
            "Sun altitude (deg)": data["sun_altitude_deg"],
            "Sun azimuth (deg)": data["sun_azimuth_deg"],
        }
        if data["sun_up"]:
            out["Shadow bearing (deg)"] = data["shadow_bearing_deg"]
            out["Shadow length ratio"] = f"{data['shadow_ratio']} x height"
        else:
            out["Status"] = "Sun is below the horizon"
        return out

    @staticmethod
    def summarize_shadow_search(results: list[dict], params: dict) -> dict:
        return {
            "Ratio": params["ratio"],
            "Bearing (deg)": params["bearing"],
            "Time (UTC)": params["time"],
            "Candidates": len(results),
            "Matches": (
                [
                    f"{r['latitude']}, {r['longitude']} "
                    f"(alt {r['sun_altitude_deg']} deg, "
                    f"err {r['error_deg']} deg)"
                    for r in results[:30]
                ]
                if results
                else ["No matching coordinates found"]
            ),
        }

    @staticmethod
    def summarize_firms(data: dict) -> dict:
        if data.get("error"):
            return {"error": data["error"]}
        return {
            "Source": data.get("source", "?"),
            "Area": data.get("area", "?"),
            "Detections": data.get("count", 0),
            "Fires": [
                f"{f['latitude']}, {f['longitude']} "
                f"(FRP {f.get('frp', '?')}, "
                f"{f.get('date', '?')} {f.get('time', '?')})"
                for f in (data.get("fires") or [])[:25]
            ],
        }

    @staticmethod
    def summarize_gdacs(data: dict) -> dict:
        if data.get("error"):
            return {"error": data["error"]}
        return {
            "Period": f"{data.get('date_from')} .. {data.get('date_to')}",
            "Events": data.get("count", 0),
            "Alerts": [
                f"[{e['alert_level']}] "
                f"{GDACS_EVENTS.get(e['event_type'], e['event_type'])}: "
                f"{e['name']} ({e['country']}, {e['from_date']})"
                for e in (data.get("events") or [])[:40]
            ],
        }

    # ── Combined entry point ──────────────────────────────────────

    async def report(
        self,
        lat: float,
        lon: float,
        when: datetime | None = None,
        firms_key: str = "",
        firms_delta: float = 2.0,
    ) -> dict:
        when = when or datetime.now(UTC)
        bbox = (
            lon - firms_delta,
            lat - firms_delta,
            lon + firms_delta,
            lat + firms_delta,
        )
        sun = self.sun_shadow(lat, lon, when)
        return {
            "Sun / shadow": self.summarize_sun_shadow(sun),
            "Nearby active fires (NASA FIRMS)": self.summarize_firms(
                await self.firms(firms_key, bbox=bbox)
            ),
        }

    @staticmethod
    def parse_coords(raw: str) -> tuple[float, float] | None:
        import re

        m = re.fullmatch(
            r"\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*", raw or ""
        )
        if not m:
            return None
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return lat, lon
