import math
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from src.modules import geo_analysis
from src.modules.geo_analysis import (
    MAX_SHADOW_RATIO,
    MIN_SHADOW_STEP_DEG,
    GeoAnalysis,
    GeoValidationError,
)

WHEN = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def _position(altitude_deg, azimuth_deg):
    return {
        "altitude": math.radians(altitude_deg),
        "azimuth": math.radians(azimuth_deg),
    }


class FakeResponse:
    def __init__(self, status_code=200, text=""):
        self.status_code = status_code
        self.text = text


class FakeAsyncClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.requested_url = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url, **kwargs):
        self.requested_url = url
        if self.error is not None:
            raise self.error
        return self.response


class ShadowSearchValidationTest(unittest.TestCase):
    def _search(self, ratio=1.0, bearing=0.0, **kwargs):
        kwargs.setdefault("lat_range", (0.0, 0.0))
        kwargs.setdefault("lon_range", (0.0, 0.0))
        kwargs.setdefault("step", 1.0)
        return GeoAnalysis.shadow_search(ratio, bearing, WHEN, **kwargs)

    def test_rejects_invalid_ratios(self):
        for ratio in (
            0,
            0.0,
            -1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
            MAX_SHADOW_RATIO + 0.001,
            MAX_SHADOW_RATIO * 2,
            "not-a-number",
            None,
            True,
        ):
            with self.subTest(ratio=ratio):
                with self.assertRaises(GeoValidationError):
                    self._search(ratio=ratio)

    def test_rejects_invalid_bearings(self):
        for bearing in (
            float("nan"),
            float("inf"),
            float("-inf"),
            -0.001,
            360.001,
            "east",
            None,
        ):
            with self.subTest(bearing=bearing):
                with self.assertRaises(GeoValidationError):
                    self._search(bearing=bearing)

    def test_accepts_bearing_boundaries(self):
        for bearing in (0.0, 360.0):
            with self.subTest(bearing=bearing):
                with patch(
                    "suncalc.get_position",
                    return_value=_position(45.0, 0.0),
                ):
                    results = self._search(ratio=1.0, bearing=bearing)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0]["error_deg"], 0.0)

    def test_rejects_invalid_ranges(self):
        invalid_lat = (
            (-91.0, 0.0),
            (0.0, 91.0),
            (float("nan"), 0.0),
            (0.0, float("inf")),
            (0.0,),
            "ab",
            (None, 0.0),
        )
        invalid_lon = (
            (-181.0, 0.0),
            (0.0, 181.0),
            (float("-inf"), 0.0),
            (0.0, float("nan")),
            (0.0, 1.0, 2.0),
            object(),
        )
        for lat_range in invalid_lat:
            with self.subTest(lat_range=lat_range):
                with self.assertRaises(GeoValidationError):
                    self._search(lat_range=lat_range)
        for lon_range in invalid_lon:
            with self.subTest(lon_range=lon_range):
                with self.assertRaises(GeoValidationError):
                    self._search(lon_range=lon_range)

    def test_reversed_ranges_are_normalized(self):
        positions = {
            (1.0, 1.0): _position(45.0, 0.0),
        }

        def fake_position(when, lon, lat):
            return positions.get((round(lat, 4), round(lon, 4)), _position(-5.0, 0.0))

        with patch("suncalc.get_position", side_effect=fake_position):
            results = self._search(
                lat_range=(1.0, 0.0),
                lon_range=(1.0, 0.0),
            )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["latitude"], 1.0)
        self.assertEqual(results[0]["longitude"], 1.0)

    def test_rejects_invalid_step(self):
        for step in (
            0,
            0.0,
            -1.0,
            float("nan"),
            float("inf"),
            MIN_SHADOW_STEP_DEG / 2,
            "fast",
            None,
        ):
            with self.subTest(step=step):
                with self.assertRaises(GeoValidationError):
                    self._search(step=step)

    def test_rejects_invalid_tolerances_and_result_limit(self):
        for kwargs in (
            {"altitude_tol": -0.1},
            {"altitude_tol": float("nan")},
            {"altitude_tol": float("inf")},
            {"bearing_tol": -0.1},
            {"bearing_tol": float("nan")},
            {"bearing_tol": float("inf")},
            {"max_results": 0},
            {"max_results": -1},
            {"max_results": 1.5},
            {"max_results": True},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(GeoValidationError):
                    self._search(**kwargs)

    def test_candidate_limit_is_checked_before_array_allocation(self):
        with patch.object(geo_analysis, "MAX_SHADOW_SEARCH_CANDIDATES", 4):
            with (
                patch(
                    "numpy.arange",
                    side_effect=AssertionError("np.arange must not be called"),
                ),
                patch(
                    "suncalc.get_position",
                    side_effect=AssertionError("get_position must not be called"),
                ),
            ):
                with self.assertRaises(GeoValidationError) as ctx:
                    self._search(
                        lat_range=(0.0, 2.0),
                        lon_range=(0.0, 2.0),
                        step=1.0,
                    )
        self.assertIn("maximum", str(ctx.exception).lower())

    def test_tiny_step_over_default_grid_cap_is_rejected_fast(self):
        with (
            patch(
                "numpy.arange",
                side_effect=AssertionError("np.arange must not be called"),
            ),
            patch(
                "suncalc.get_position",
                side_effect=AssertionError("get_position must not be called"),
            ),
        ):
            with self.assertRaises(GeoValidationError) as ctx:
                GeoAnalysis.shadow_search(1.0, 0.0, WHEN, step=0.02)
        self.assertIn("maximum", str(ctx.exception).lower())

    def test_valid_grid_filters_below_horizon_and_sorts_candidates(self):
        positions = {
            (0.0, 0.0): _position(45.0, 10.0),
            (0.0, 1.0): _position(45.0, 12.0),
            (1.0, 0.0): _position(-1.0, 10.0),
            (1.0, 1.0): _position(0.0, 10.0),
        }

        def fake_position(when, lon, lat):
            return positions[(round(lat, 4), round(lon, 4))]

        with patch("suncalc.get_position", side_effect=fake_position):
            results = self._search(
                ratio=1.0,
                bearing=10.0,
                lat_range=(0.0, 1.0),
                lon_range=(0.0, 1.0),
                step=1.0,
            )
        self.assertEqual([r["error_deg"] for r in results], [0.0, 2.0])
        self.assertEqual(
            results[0],
            {
                "latitude": 0.0,
                "longitude": 0.0,
                "sun_altitude_deg": 45.0,
                "shadow_bearing_deg": 10.0,
                "error_deg": 0.0,
            },
        )
        with patch("suncalc.get_position", side_effect=fake_position):
            limited = self._search(
                ratio=1.0,
                bearing=10.0,
                lat_range=(0.0, 1.0),
                lon_range=(0.0, 1.0),
                step=1.0,
                max_results=1,
            )
        self.assertEqual(len(limited), 1)
        self.assertEqual(limited[0]["error_deg"], 0.0)

    def test_skips_non_finite_sun_positions(self):
        for position in (
            _position(0.0, 0.0),
            _position(-10.0, 0.0),
            {"altitude": float("nan"), "azimuth": 0.0},
            {"altitude": float("inf"), "azimuth": 0.0},
            {"altitude": math.radians(45.0), "azimuth": float("nan")},
        ):
            with self.subTest(position=position):
                with patch("suncalc.get_position", return_value=position):
                    results = self._search(ratio=1.0, bearing=0.0)
                self.assertEqual(results, [])

    def test_max_ratio_boundary_is_accepted(self):
        target_altitude = math.degrees(math.atan2(1.0, MAX_SHADOW_RATIO))
        with patch(
            "suncalc.get_position",
            return_value=_position(target_altitude, 0.0),
        ):
            results = self._search(ratio=MAX_SHADOW_RATIO, bearing=0.0)
        self.assertEqual(len(results), 1)
        self.assertAlmostEqual(
            results[0]["sun_altitude_deg"], target_altitude, places=3
        )


class SunShadowBoundaryTest(unittest.TestCase):
    def test_normal_sun_position(self):
        with patch(
            "suncalc.get_position",
            return_value=_position(30.0, 0.0),
        ):
            data = GeoAnalysis.sun_shadow(10.0, 20.0, WHEN)
        self.assertTrue(data["sun_up"])
        self.assertAlmostEqual(
            data["shadow_ratio"], round(1.0 / math.tan(math.radians(30.0)), 4)
        )
        self.assertEqual(data["shadow_bearing_deg"], 0.0)

    def test_sun_on_or_below_horizon_has_no_shadow_ratio(self):
        for altitude in (0.0, -0.001, -30.0):
            with self.subTest(altitude=altitude):
                with patch(
                    "suncalc.get_position",
                    return_value=_position(altitude, 0.0),
                ):
                    data = GeoAnalysis.sun_shadow(10.0, 20.0, WHEN)
                self.assertFalse(data["sun_up"])
                self.assertIsNone(data["shadow_ratio"])

    def test_near_zero_altitude_does_not_return_infinite_ratio(self):
        with patch(
            "suncalc.get_position",
            return_value={"altitude": 1e-320, "azimuth": 0.0},
        ):
            data = GeoAnalysis.sun_shadow(10.0, 20.0, WHEN)
        self.assertTrue(data["sun_up"])
        self.assertIsNone(data["shadow_ratio"])

    def test_rejects_invalid_coordinates_and_non_finite_sun_data(self):
        for lat, lon in (
            (91.0, 0.0),
            (-91.0, 0.0),
            (0.0, 181.0),
            (float("nan"), 0.0),
            (0.0, float("inf")),
        ):
            with self.subTest(lat=lat, lon=lon):
                with self.assertRaises(GeoValidationError):
                    GeoAnalysis.sun_shadow(lat, lon, WHEN)
        with patch(
            "suncalc.get_position",
            return_value={"altitude": float("nan"), "azimuth": 0.0},
        ):
            with self.assertRaises(GeoValidationError):
                GeoAnalysis.sun_shadow(0.0, 0.0, WHEN)


class FirmsSecretRedactionTest(unittest.IsolatedAsyncioTestCase):
    SECRET = "FIRMS_SUPER_SECRET_MAP_KEY_123"

    async def test_request_exception_does_not_leak_key_in_result_or_log(self):
        secret_url = (
            "https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
            f"{self.SECRET}/VIIRS_SNPP_NRT/world/1"
        )
        client = FakeAsyncClient(error=RuntimeError(f"failed requesting {secret_url}"))
        engine = GeoAnalysis()
        with (
            patch.object(geo_analysis.httpx, "AsyncClient", return_value=client),
            patch("src.modules.geo_analysis.logger.debug") as debug,
        ):
            result = await engine.firms(self.SECRET)

        self.assertIn("error", result)
        self.assertNotIn(self.SECRET, str(result))
        self.assertNotIn("https://", result["error"])
        self.assertNotIn("http://", result["error"])
        self.assertIn("RuntimeError", result["error"])
        logged = " ".join(str(call) for call in debug.call_args_list)
        self.assertNotIn(self.SECRET, logged)
        self.assertNotIn("https://", logged)

    async def test_exception_text_with_key_but_no_url_is_redacted(self):
        client = FakeAsyncClient(
            error=RuntimeError(f"credential {self.SECRET} was rejected")
        )
        engine = GeoAnalysis()
        with (
            patch.object(geo_analysis.httpx, "AsyncClient", return_value=client),
            patch("src.modules.geo_analysis.logger.debug") as debug,
        ):
            result = await engine.firms(self.SECRET)

        self.assertIn("error", result)
        self.assertNotIn(self.SECRET, str(result))
        self.assertIn("[REDACTED]", result["error"])
        logged = " ".join(str(call) for call in debug.call_args_list)
        self.assertNotIn(self.SECRET, logged)

    async def test_client_constructor_failure_is_sanitized(self):
        engine = GeoAnalysis()
        error = RuntimeError(f"proxy setup failed for key {self.SECRET}")
        with (
            patch.object(geo_analysis.httpx, "AsyncClient", side_effect=error),
            patch("src.modules.geo_analysis.logger.debug") as debug,
        ):
            result = await engine.firms(self.SECRET)

        self.assertIn("error", result)
        self.assertNotIn(self.SECRET, str(result))
        self.assertNotIn(self.SECRET, str(debug.call_args_list))

    async def test_error_response_echoing_key_and_url_is_redacted(self):
        body = (
            f"Invalid MAP_KEY {self.SECRET} at "
            "https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
            f"{self.SECRET}/VIIRS_SNPP_NRT/world/1"
        )
        client = FakeAsyncClient(response=FakeResponse(401, body))
        engine = GeoAnalysis()
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            result = await engine.firms(self.SECRET)

        self.assertTrue(result["error"].startswith("HTTP 401:"))
        self.assertNotIn(self.SECRET, result["error"])
        self.assertNotIn("https://", result["error"])
        self.assertIn("[REDACTED]", result["error"])
        self.assertNotIn(self.SECRET, str(GeoAnalysis.summarize_firms(result)))

    async def test_invalid_200_response_is_sanitized(self):
        client = FakeAsyncClient(
            response=FakeResponse(200, f"Invalid key {self.SECRET} supplied")
        )
        engine = GeoAnalysis()
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            result = await engine.firms(self.SECRET)

        self.assertNotIn(self.SECRET, result["error"])
        self.assertIn("[REDACTED]", result["error"])

    async def test_empty_error_response_reports_status_only(self):
        client = FakeAsyncClient(response=FakeResponse(503, "   "))
        engine = GeoAnalysis()
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            result = await engine.firms(self.SECRET)
        self.assertEqual(result["error"], "HTTP 503")

    async def test_url_encoded_key_and_raw_key_are_both_redacted(self):
        key = "abc/def+ghi"
        encoded = "abc%2Fdef%2Bghi"
        client = FakeAsyncClient(
            response=FakeResponse(
                400,
                f"bad {key} and encoded {encoded} for https://example.test/{encoded}",
            )
        )
        engine = GeoAnalysis()
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            result = await engine.firms(key)

        error = result["error"]
        self.assertNotIn(key, error)
        self.assertNotIn(encoded, error)
        self.assertNotIn("https://", error)
        self.assertIn(encoded, client.requested_url)

    async def test_valid_csv_response_path(self):
        csv_text = (
            "latitude,longitude,bright_ti4,frp,confidence,acq_date,acq_time,satellite\n"
            "37.5,-122.1,331.2,12.3,n,2026-01-02,1234,VIIRS\n"
            "not-a-number,-122.0,300.0,1.0,l,2026-01-02,1235,VIIRS\n"
        )
        client = FakeAsyncClient(response=FakeResponse(200, csv_text))
        engine = GeoAnalysis(timeout=5.0)
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            result = await engine.firms(
                self.SECRET,
                source="MODIS_NRT",
                bbox=(-1.0, 2.0, 3.0, 4.0),
                day_range=99,
            )

        expected_url = (
            f"{geo_analysis.FIRMS_API}/area/csv/{self.SECRET}/MODIS_NRT/"
            "-1.0,2.0,3.0,4.0/10"
        )
        self.assertEqual(client.requested_url, expected_url)
        self.assertEqual(result["source"], "MODIS_NRT")
        self.assertEqual(result["area"], "-1.0,2.0,3.0,4.0")
        self.assertEqual(result["day_range"], 10)
        self.assertEqual(result["count"], 2)
        self.assertEqual(len(result["fires"]), 1)
        fire = result["fires"][0]
        self.assertEqual(fire["latitude"], 37.5)
        self.assertEqual(fire["longitude"], -122.1)
        self.assertEqual(fire["brightness"], "331.2")
        self.assertEqual(fire["frp"], "12.3")
        self.assertEqual(fire["confidence"], "n")
        self.assertEqual(fire["date"], "2026-01-02")
        self.assertEqual(fire["time"], "1234")
        self.assertEqual(fire["satellite"], "VIIRS")

    async def test_unknown_source_and_low_day_range_fall_back_to_defaults(self):
        client = FakeAsyncClient(response=FakeResponse(200, ""))
        engine = GeoAnalysis()
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            result = await engine.firms(self.SECRET, source="UNKNOWN", day_range=0)

        self.assertEqual(
            client.requested_url,
            f"{geo_analysis.FIRMS_API}/area/csv/{self.SECRET}/VIIRS_SNPP_NRT/world/1",
        )
        self.assertEqual(result["source"], "VIIRS_SNPP_NRT")
        self.assertEqual(result["day_range"], 1)
        self.assertEqual(result["count"], 0)

    async def test_instance_key_is_used_when_argument_is_empty(self):
        client = FakeAsyncClient(response=FakeResponse(200, ""))
        engine = GeoAnalysis()
        engine.firms_key = self.SECRET
        with patch.object(geo_analysis.httpx, "AsyncClient", return_value=client):
            await engine.firms("")
        self.assertIn(f"/{self.SECRET}/", client.requested_url)

    async def test_missing_key_does_not_create_client(self):
        engine = GeoAnalysis()
        with patch.object(geo_analysis.httpx, "AsyncClient") as client_class:
            result = await engine.firms("")
        client_class.assert_not_called()
        self.assertEqual(result, {"error": "NASA FIRMS MAP_KEY not configured"})

    async def test_sanitize_truncates_long_messages_and_redacts_urls(self):
        long_message = (
            f"{self.SECRET} " + "x" * 500 + " ftp://example.test/secret " + self.SECRET
        )
        sanitized = geo_analysis._sanitize_firms_error(long_message, self.SECRET)
        self.assertNotIn(self.SECRET, sanitized)
        self.assertLessEqual(len(sanitized), 203)
        self.assertTrue(sanitized.endswith("..."))
        short = geo_analysis._sanitize_firms_error(
            f"failed at FTP://example.test/{self.SECRET}", self.SECRET
        )
        self.assertEqual(short, "failed at [REDACTED_URL]")


if __name__ == "__main__":
    unittest.main()
