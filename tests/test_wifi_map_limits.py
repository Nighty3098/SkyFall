"""Offline regression tests for Wi-Fi map request bounds and world sampling."""

import inspect
import unittest
from unittest import mock

from src.modules import wifi_map
from src.modules.wifi_map import WifiMap


class FakeResponse:
    def __init__(self, payload, status_code=200, headers=None):
        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def make_map():
    return WifiMap(api_key="test-key")


def _param(params, name, default=None):
    if not params:
        return default
    if isinstance(params, dict):
        return params.get(name, default)
    for key, value in params:
        if key == name:
            return value
    return default


def hotspot_row(
    hotspot_id,
    lat=52.0,
    lng=4.0,
    public_web=False,
    has_password=True,
):
    return {
        "id": hotspot_id,
        "ssid": f"AP-{hotspot_id}",
        "security_type": 2,
        "has_password": has_password,
        "is_public": True,
        "public_web": public_web,
        "user_name": "anonymous",
        "country": "NL",
        "city": "Amsterdam",
        "lat": lat,
        "lng": lng,
    }


class PagedBackend:
    def __init__(self, total, row_factory=None):
        self.total = total
        self.calls = []
        self.row_factory = row_factory or (lambda index: hotspot_row(index))

    def __call__(self, url, params=None, headers=None, timeout=None):
        limit = int(_param(params, "limit", 0))
        offset = int(_param(params, "offset", 0))
        self.calls.append((offset, limit))
        end = min(offset + limit, self.total)
        rows = [self.row_factory(i) for i in range(offset, end)]
        return FakeResponse(rows)


class WorldBackend:
    def __init__(self, total, respond=None):
        self.total = total
        self.calls = []
        self.respond = respond

    @staticmethod
    def _row(index):
        return hotspot_row(
            str(index),
            lat=10.0 + (index % 60),
            lng=-170.0 + (index % 340),
        )

    def __call__(self, url, params=None, headers=None, timeout=None):
        if headers and headers.get("Prefer") == "count=exact":
            return FakeResponse([], headers={"content-range": f"0-0/{self.total}"})
        limit = int(_param(params, "limit", 0))
        offset = int(_param(params, "offset", 0))
        self.calls.append((offset, limit))
        if self.respond is not None:
            rows = self.respond(offset, limit, self.calls)
        else:
            end = min(offset + limit, self.total)
            rows = [self._row(i) for i in range(offset, end)]
        return FakeResponse(rows)


class DefaultCapsTest(unittest.TestCase):
    def test_all_public_entry_points_have_finite_defaults(self):
        self.assertIsInstance(wifi_map.DEFAULT_LIMIT, int)
        self.assertGreater(wifi_map.DEFAULT_LIMIT, 0)
        self.assertLessEqual(wifi_map.DEFAULT_LIMIT, wifi_map.MAX_LIMIT)
        self.assertIsInstance(wifi_map.PASSWORD_LIMIT, int)
        self.assertGreater(wifi_map.PASSWORD_LIMIT, 0)

        expected = {
            "search": wifi_map.DEFAULT_LIMIT,
            "search_bbox": wifi_map.DEFAULT_LIMIT,
            "search_by_ssid": wifi_map.DEFAULT_LIMIT,
            "search_world": wifi_map.GLOBAL_LIMIT,
            "search_async": wifi_map.DEFAULT_LIMIT,
            "search_bbox_async": wifi_map.DEFAULT_LIMIT,
            "search_by_ssid_async": wifi_map.DEFAULT_LIMIT,
            "search_world_async": wifi_map.GLOBAL_LIMIT,
        }
        for name, value in expected.items():
            default = (
                inspect.signature(getattr(WifiMap, name)).parameters["limit"].default
            )
            self.assertEqual(default, value, name)
            self.assertIsInstance(default, int)
            self.assertGreater(default, 0)
            self.assertLessEqual(default, wifi_map.WORLD_MAX_LIMIT)

    def test_default_search_stops_at_finite_limit(self):
        backend = PagedBackend(5000)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 250),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search("1, 2", with_passwords=False)

        self.assertNotIn("error", result)
        self.assertEqual(result["total"], wifi_map.DEFAULT_LIMIT)
        self.assertEqual(result["limit"], wifi_map.DEFAULT_LIMIT)
        self.assertEqual(result["candidates"], wifi_map.DEFAULT_LIMIT)
        self.assertEqual(result["pages"], 4)
        self.assertTrue(result["limit_reached"])
        self.assertTrue(result["truncated"])
        self.assertFalse(result["limit_clamped"])
        self.assertEqual(len(backend.calls), 4)
        self.assertLessEqual(len(backend.calls), wifi_map.MAX_PAGES)

    def test_default_search_ignores_explicit_none_as_unbounded(self):
        backend = PagedBackend(5000)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 250),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search("1, 2", limit=None, with_passwords=False)

        self.assertEqual(result["limit"], wifi_map.DEFAULT_LIMIT)
        self.assertEqual(result["total"], wifi_map.DEFAULT_LIMIT)
        self.assertTrue(result["truncated"])


class PageAndCandidateLimitsTest(unittest.TestCase):
    def test_page_cap_is_enforced_and_reported(self):
        backend = PagedBackend(100)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 5),
            mock.patch("src.modules.wifi_map.MAX_PAGES", 2),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search_bbox(
                (0.0, 1.0, 0.0, 1.0), limit=100, with_passwords=False
            )

        self.assertNotIn("error", result)
        self.assertEqual(len(backend.calls), 2)
        self.assertEqual(result["pages"], 2)
        self.assertEqual(result["candidates"], 10)
        self.assertEqual(result["total"], 10)
        self.assertTrue(result["page_limit_reached"])
        self.assertTrue(result["truncated"])
        self.assertFalse(result["limit_reached"])

    def test_candidate_cap_is_enforced(self):
        backend = PagedBackend(100)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 5),
            mock.patch("src.modules.wifi_map.MAX_CANDIDATES", 7),
            mock.patch("src.modules.wifi_map.MAX_PAGES", 10),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search_bbox(
                (0.0, 1.0, 0.0, 1.0), limit=100, with_passwords=False
            )

        self.assertEqual(result["limit"], 7)
        self.assertEqual(result["candidates"], 7)
        self.assertEqual(result["total"], 7)
        self.assertEqual(len(backend.calls), 2)
        self.assertTrue(result["truncated"])

    def test_huge_limit_is_clamped_safely(self):
        backend = PagedBackend(100)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 5),
            mock.patch("src.modules.wifi_map.MAX_PAGES", 2),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search_bbox(
                (0.0, 1.0, 0.0, 1.0),
                limit=10**100,
                with_passwords=False,
            )

        self.assertNotIn("error", result)
        self.assertEqual(result["limit"], wifi_map.MAX_LIMIT)
        self.assertTrue(result["limit_clamped"])
        self.assertTrue(result["truncated"])
        self.assertEqual(result["pages"], 2)
        self.assertEqual(result["candidates"], 10)
        self.assertEqual(len(backend.calls), 2)
        for _offset, size in backend.calls:
            self.assertLessEqual(size, 5)

    def test_huge_inf_and_invalid_limits_are_coerced(self):
        default = wifi_map.DEFAULT_LIMIT
        maximum = wifi_map.MAX_LIMIT
        self.assertEqual(
            WifiMap._coerce_limit(10**100, default, maximum),
            (maximum, True),
        )
        self.assertEqual(
            WifiMap._coerce_limit(float("inf"), default, maximum),
            (maximum, True),
        )
        self.assertEqual(
            WifiMap._coerce_limit(float("-inf"), default, maximum),
            (0, True),
        )
        self.assertEqual(
            WifiMap._coerce_limit(float("nan"), default, maximum),
            (default, True),
        )
        self.assertEqual(
            WifiMap._coerce_limit(-5, default, maximum),
            (0, True),
        )
        self.assertEqual(
            WifiMap._coerce_limit(None, default, maximum),
            (default, False),
        )
        self.assertEqual(
            WifiMap._coerce_limit("not-a-number", default, maximum),
            (default, True),
        )

    def test_zero_limit_skips_network_fetch(self):
        with mock.patch("src.modules.wifi_map.requests.get") as get:
            result = make_map().search_bbox(
                (0.0, 1.0, 0.0, 1.0), limit=0, with_passwords=False
            )
        get.assert_not_called()
        self.assertNotIn("error", result)
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["pages"], 0)
        self.assertFalse(result["truncated"])

    def test_ssid_search_clamps_huge_limit(self):
        backend = PagedBackend(50)
        with mock.patch(
            "src.modules.wifi_map.requests.get", side_effect=backend
        ) as get:
            result = make_map().search_by_ssid(
                "Cafe", limit=10**50, with_passwords=False
            )

        self.assertEqual(get.call_count, 1)
        params = get.call_args.kwargs["params"]
        self.assertEqual(_param(params, "limit"), str(wifi_map.MAX_LIMIT))
        self.assertEqual(result["limit"], wifi_map.MAX_LIMIT)
        self.assertTrue(result["limit_clamped"])
        self.assertTrue(result["truncated"])
        self.assertEqual(result["total"], 50)


class PasswordLimitTest(unittest.TestCase):
    def test_password_enrichment_has_independent_cap(self):
        rows = [
            hotspot_row(f"p{i}", lat=52.0 + i / 1000.0, public_web=True)
            for i in range(8)
        ]
        with (
            mock.patch("src.modules.wifi_map.PASSWORD_LIMIT", 3),
            mock.patch(
                "src.modules.wifi_map.requests.get",
                return_value=FakeResponse(rows),
            ),
            mock.patch(
                "src.modules.wifi_map.requests.post",
                return_value=FakeResponse("secret"),
            ) as post,
        ):
            result = make_map().search_bbox(
                (52.0, 53.0, 4.0, 5.0),
                limit=50,
                with_passwords=True,
            )

        self.assertEqual(post.call_count, 3)
        self.assertEqual(result["public_web"], 8)
        self.assertEqual(result["passwords"], 3)
        self.assertEqual(result["password_candidates"], 8)
        self.assertEqual(result["password_lookups"], 3)
        self.assertEqual(result["password_limit"], 3)
        self.assertTrue(result["password_truncated"])
        self.assertEqual(
            [h["password"] for h in result["hotspots"][:3]],
            ["secret", "secret", "secret"],
        )
        self.assertTrue(all(h["password"] is None for h in result["hotspots"][3:]))

    def test_password_metadata_without_enrichment(self):
        rows = [hotspot_row("p1", public_web=True)]
        with (
            mock.patch(
                "src.modules.wifi_map.requests.get",
                return_value=FakeResponse(rows),
            ),
            mock.patch("src.modules.wifi_map.requests.post") as post,
        ):
            result = make_map().search_bbox(
                (52.0, 53.0, 4.0, 5.0),
                limit=10,
                with_passwords=False,
            )
        post.assert_not_called()
        self.assertEqual(result["password_candidates"], 0)
        self.assertEqual(result["password_lookups"], 0)
        self.assertFalse(result["password_truncated"])


class WorldSamplingTest(unittest.TestCase):
    def test_deterministic_non_overlapping_windows(self):
        backend = WorldBackend(20)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 4),
            mock.patch("src.modules.wifi_map.MAX_PAGES", 10),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            first = make_map().search_world(limit=10)
            first_calls = list(backend.calls)
            backend.calls.clear()
            second = make_map().search_world(limit=10)
            second_calls = list(backend.calls)

        self.assertEqual(first_calls, second_calls)
        self.assertEqual(
            [h["id"] for h in first["hotspots"]],
            [h["id"] for h in second["hotspots"]],
        )
        self.assertEqual(first["requested"], 10)
        self.assertEqual(first["returned"], 10)
        self.assertEqual(len(first["hotspots"]), 10)
        self.assertEqual(len({h["id"] for h in first["hotspots"]}), 10)
        self.assertFalse(first["truncated"])
        self.assertTrue(first["sampled"])
        self.assertEqual(first["method"], "deterministic_non_overlapping_windows")
        self.assertEqual(first["sampling"]["method"], first["method"])
        self.assertEqual(first["sampling"]["requested"], 10)
        self.assertEqual(first["sampling"]["returned"], 10)
        self.assertFalse(first["sampling"]["truncated"])
        self.assertEqual(first["sampling"]["refill_pages"], 0)

        intervals = sorted((offset, offset + size) for offset, size in first_calls)
        for previous, current in zip(intervals, intervals[1:]):
            self.assertLessEqual(previous[1], current[0])

    def test_seeded_sampling_is_reproducible_and_non_overlapping(self):
        calls = []
        results = []
        for _ in range(2):
            backend = WorldBackend(20)
            with (
                mock.patch("src.modules.wifi_map.PAGE_SIZE", 4),
                mock.patch("src.modules.wifi_map.MAX_PAGES", 10),
                mock.patch(
                    "src.modules.wifi_map.requests.get",
                    side_effect=backend,
                ),
            ):
                results.append(make_map().search_world(limit=10, seed=42))
            calls.append(list(backend.calls))

        self.assertEqual(calls[0], calls[1])
        self.assertEqual(
            [h["id"] for h in results[0]["hotspots"]],
            [h["id"] for h in results[1]["hotspots"]],
        )
        self.assertEqual(results[0]["method"], "seeded_non_overlapping_windows")
        intervals = sorted((offset, offset + size) for offset, size in calls[0])
        for previous, current in zip(intervals, intervals[1:]):
            self.assertLessEqual(previous[1], current[0])

    def test_refill_after_duplicates_reaches_requested_unique_count(self):
        def respond(offset, limit, calls):
            if len(calls) == 1:
                return [
                    hotspot_row("dup1"),
                    hotspot_row("dup1"),
                    hotspot_row("d2"),
                    hotspot_row("d3"),
                ]
            if len(calls) == 2:
                return [
                    hotspot_row("d4"),
                    hotspot_row("d5"),
                    hotspot_row("d6"),
                    hotspot_row("d7"),
                ]
            return [hotspot_row("d8")]

        backend = WorldBackend(30, respond=respond)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 4),
            mock.patch("src.modules.wifi_map.MAX_PAGES", 10),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search_world(limit=8)

        self.assertEqual(result["requested"], 8)
        self.assertEqual(result["returned"], 8)
        self.assertEqual(len({h["id"] for h in result["hotspots"]}), 8)
        self.assertFalse(result["truncated"])
        self.assertEqual(result["pages"], 3)
        self.assertEqual(result["sampling"]["refill_pages"], 1)
        self.assertGreaterEqual(len(backend.calls), 3)

    def test_persistent_duplicates_stop_at_bounded_retries(self):
        def respond(offset, limit, calls):
            return [hotspot_row("same") for _ in range(limit)]

        backend = WorldBackend(30, respond=respond)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 2),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search_world(limit=6)

        self.assertEqual(result["requested"], 6)
        self.assertEqual(result["returned"], 1)
        self.assertTrue(result["truncated"])
        self.assertLessEqual(result["pages"], wifi_map.MAX_PAGES)
        self.assertLessEqual(
            result["sampling"]["refill_pages"],
            wifi_map.WORLD_MAX_REFILL_PAGES,
        )
        self.assertLessEqual(len(backend.calls), wifi_map.MAX_PAGES)
        self.assertGreater(result["sampling"]["refill_pages"], 0)

    def test_small_dataset_returns_all_rows(self):
        backend = WorldBackend(3)
        with mock.patch("src.modules.wifi_map.requests.get", side_effect=backend):
            result = make_map().search_world(limit=100)

        self.assertNotIn("error", result)
        self.assertEqual(result["requested"], 3)
        self.assertEqual(result["returned"], 3)
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["total_available"], 3)
        self.assertFalse(result["truncated"])
        self.assertFalse(result["sampled"])
        self.assertEqual(result["pages"], 1)
        self.assertEqual(result["sampling"]["refill_pages"], 0)
        self.assertEqual(len(result["hotspots"]), 3)

    def test_world_huge_limit_and_page_cap_are_reported(self):
        backend = WorldBackend(1000)
        with (
            mock.patch("src.modules.wifi_map.PAGE_SIZE", 5),
            mock.patch("src.modules.wifi_map.MAX_PAGES", 2),
            mock.patch("src.modules.wifi_map.requests.get", side_effect=backend),
        ):
            result = make_map().search_world(limit=10**100)

        self.assertNotIn("error", result)
        self.assertEqual(result["limit"], wifi_map.WORLD_MAX_LIMIT)
        self.assertTrue(result["limit_clamped"])
        self.assertEqual(result["pages"], 2)
        self.assertEqual(len(backend.calls), 2)
        self.assertLessEqual(result["returned"], 10)
        self.assertEqual(result["requested"], 1000)
        self.assertTrue(result["truncated"])
        self.assertTrue(result["page_limit_reached"])
        self.assertTrue(result["sampling"]["truncated"])
        self.assertTrue(result["sampling"]["page_limit_reached"])

    def test_world_count_and_fetch_failures_are_preserved(self):
        with mock.patch(
            "src.modules.wifi_map.requests.get",
            side_effect=RuntimeError("offline"),
        ) as get:
            count_error = make_map().search_world(limit=2)
        self.assertIn("error", count_error)
        self.assertIn("offline", count_error["error"])
        self.assertEqual(get.call_count, 1)

        def fail_after_count(url, params=None, headers=None, timeout=None):
            if headers and headers.get("Prefer") == "count=exact":
                return FakeResponse([], headers={"content-range": "0-0/100"})
            raise RuntimeError("offline")

        with (
            mock.patch(
                "src.modules.wifi_map.requests.get",
                side_effect=fail_after_count,
            ),
            mock.patch("src.modules.wifi_map.requests.post") as post,
        ):
            fetch_error = make_map().search_world(limit=5)
        self.assertIn("error", fetch_error)
        self.assertIn("Hotspot request failed", fetch_error["error"])
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
