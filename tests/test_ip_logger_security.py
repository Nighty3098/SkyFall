import asyncio
import base64
import json
import re
import socket
import tempfile
import unittest
from pathlib import Path

from aiohttp import ClientSession
from multidict import CIMultiDict

from src.modules.ip_logger import (
    BEACON_TOKEN_BYTES,
    VIEW_ID_BYTES,
    IpLogger,
)


class FakeGeo:
    api_key = ""

    async def lookup(self, ip):
        return {
            "status": "CLEAN",
            "city": "Testville",
            "country": "Testland",
            "lat": 10.5,
            "lon": 20.5,
        }


class BlockingGeo:
    api_key = ""

    def __init__(self):
        self.calls = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def lookup(self, ip):
        self.calls += 1
        self.started.set()
        await self.release.wait()
        return {
            "status": "CLEAN",
            "city": "Testville",
            "country": "Testland",
            "lat": 10.5,
            "lon": 20.5,
        }


class FakeRequest:
    def __init__(self, remote, headers=None):
        self.remote = remote
        self.headers = headers if headers is not None else CIMultiDict()


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def decoded_token_len(token: str) -> int:
    padded = token + "=" * (-len(token) % 4)
    return len(base64.urlsafe_b64decode(padded.encode("ascii")))


def extract_beacon(html: str) -> tuple[str, str]:
    match = re.search(
        r'"(/__skyfall_iplogger/[^"]+/pixel\.gif)\?v=([A-Za-z0-9_-]+)"',
        html,
    )
    if match is None:
        raise AssertionError("beacon URL not found in served page")
    return match.group(1), match.group(2)


async def wait_until(predicate, timeout: float = 2.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() > deadline:
            raise AssertionError("condition was not met before timeout")
        await asyncio.sleep(0.01)


class RetentionAndTaskCapTest(unittest.IsolatedAsyncioTestCase):
    async def test_history_retention_and_enrichment_backpressure(self):
        geo = BlockingGeo()
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(
                geo=geo,
                template_dirs=[Path(folder)],
                max_hits=3,
                max_pending_enrichment=2,
            )
            await logger.start_server(free_port())
            try:
                async with ClientSession() as client:
                    base = f"http://127.0.0.1:{logger.port}"
                    for _ in range(5):
                        async with client.get(base + "/") as response:
                            await response.read()
                            self.assertEqual(response.status, 200)

                self.assertEqual(len(logger.hits), 3)
                self.assertEqual(logger.stats["hits_recorded"], 5)
                self.assertEqual(logger.stats["hits_evicted"], 2)
                self.assertEqual(logger.stats["max_hits"], 3)
                self.assertEqual(logger.stats["enrichment_scheduled"], 2)
                self.assertEqual(logger.stats["enrichment_dropped"], 3)
                self.assertEqual(geo.calls, 2)
                self.assertLessEqual(
                    len(logger._enrich_tasks), logger.max_pending_enrichment
                )

                dropped = [hit for hit in logger.hits if hit.get("geo_dropped")]
                # The two scheduled hits were the oldest and were evicted by
                # history retention; the retained three were dropped.
                self.assertEqual(len(dropped), 3)
                self.assertTrue(all(hit["geo_status"] == "SKIPPED" for hit in dropped))
                self.assertTrue(all("queue full" in hit["geo_note"] for hit in dropped))

                geo.release.set()
                await wait_until(lambda: logger.stats["enrichment_completed"] == 2)
                self.assertEqual(logger.stats["enrichment_active"], 0)
            finally:
                geo.release.set()
                await logger.stop()

    async def test_stop_cancels_and_cleans_pending_tasks_and_views(self):
        geo = BlockingGeo()
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(
                geo=geo,
                template_dirs=[Path(folder)],
                max_hits=10,
                max_pending_enrichment=4,
            )
            await logger.start_server(free_port())
            async with ClientSession() as client:
                async with client.get(f"http://127.0.0.1:{logger.port}/") as response:
                    await response.read()
            await wait_until(lambda: geo.started.is_set())
            tasks = list(logger._enrich_tasks)
            self.assertEqual(len(tasks), 1)
            self.assertEqual(logger.stats["views_pending"], 1)

            await logger.stop()
            self.assertTrue(tasks[0].cancelled())
            self.assertEqual(len(logger._enrich_tasks), 0)
            self.assertEqual(len(logger._tasks), 0)
            self.assertEqual(logger.stats["enrichment_active"], 0)
            self.assertEqual(logger.stats["views_pending"], 0)


class TrustedProxyChainTest(unittest.TestCase):
    def test_right_to_left_strips_trusted_hops_and_ignores_spoofed_left(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["127.0.0.1", "10.0.0.0/8"],
        )
        request = FakeRequest(
            "127.0.0.1",
            CIMultiDict({"X-Forwarded-For": "198.51.100.66, 203.0.113.7, 10.1.2.3"}),
        )
        ip, source, trust = logger._resolve_client_details(request)
        self.assertEqual(ip, "203.0.113.7")
        self.assertEqual(source, "x-forwarded-for")
        self.assertTrue(trust["accepted_forwarded"])
        self.assertEqual(trust["stripped_trusted_hops"], 1)
        self.assertEqual(trust["chain_length"], 3)
        self.assertEqual(trust["reason"], "trusted_proxy_chain")

    def test_untrusted_rightmost_hop_is_client_not_leftmost_value(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["127.0.0.1"],
        )
        request = FakeRequest(
            "127.0.0.1",
            CIMultiDict({"X-Forwarded-For": "198.51.100.66, 10.0.0.1"}),
        )
        ip, source, trust = logger._resolve_client_details(request)
        self.assertEqual(ip, "10.0.0.1")
        self.assertEqual(source, "x-forwarded-for")
        self.assertEqual(trust["stripped_trusted_hops"], 0)

    def test_multiple_xff_headers_are_combined_in_order(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["127.0.0.1", "10.0.0.0/8"],
        )
        headers = CIMultiDict()
        headers.add("X-Forwarded-For", "198.51.100.66")
        headers.add("X-Forwarded-For", "203.0.113.7, 10.1.2.3")
        request = FakeRequest("127.0.0.1", headers)
        ip, source, trust = logger._resolve_client_details(request)
        self.assertEqual(ip, "203.0.113.7")
        self.assertEqual(source, "x-forwarded-for")
        self.assertEqual(trust["chain_length"], 3)

    def test_invalid_entries_reject_whole_xff_chain(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["127.0.0.1", "10.0.0.0/8"],
        )
        for header in (
            "not-an-ip, 203.0.113.7, 10.1.2.3",
            "203.0.113.7, , 10.1.2.3",
            "203.0.113.7:443, 10.1.2.3",
            "",
        ):
            request = FakeRequest("127.0.0.1", CIMultiDict({"X-Forwarded-For": header}))
            ip, source, trust = logger._resolve_client_details(request)
            self.assertEqual(ip, "127.0.0.1")
            self.assertEqual(source, "direct")
            self.assertFalse(trust["accepted_forwarded"])
            self.assertEqual(trust["reason"], "invalid_x_forwarded_for")

    def test_all_trusted_hops_fall_back_to_peer(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["127.0.0.1", "10.0.0.0/8"],
        )
        request = FakeRequest(
            "127.0.0.1",
            CIMultiDict({"X-Forwarded-For": "10.1.2.3, 10.4.5.6"}),
        )
        ip, source, trust = logger._resolve_client_details(request)
        self.assertEqual(ip, "127.0.0.1")
        self.assertEqual(source, "direct")
        self.assertEqual(trust["reason"], "all_forwarded_hops_trusted")

    def test_x_real_ip_requires_single_untrusted_canonical_value(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["127.0.0.1", "10.0.0.0/8"],
        )
        request = FakeRequest("127.0.0.1", CIMultiDict({"X-Real-IP": "203.0.113.8"}))
        ip, source, trust = logger._resolve_client_details(request)
        self.assertEqual(ip, "203.0.113.8")
        self.assertEqual(source, "x-real-ip")
        self.assertEqual(trust["reason"], "canonical_x_real_ip")

        repeated = CIMultiDict()
        repeated.add("X-Real-IP", "203.0.113.8")
        repeated.add("X-Real-IP", "203.0.113.9")
        for headers, expected_reason in (
            (repeated, "multiple_x_real_ip_headers"),
            (CIMultiDict({"X-Real-IP": "203.0.113.8, 10.1.2.3"}), "invalid_x_real_ip"),
            (CIMultiDict({"X-Real-IP": "10.1.2.3"}), "x_real_ip_is_trusted_hop"),
            (
                CIMultiDict({"X-Real-IP": "203.0.113.8", "X-Forwarded-For": "bad"}),
                "invalid_x_forwarded_for",
            ),
        ):
            ip, source, trust = logger._resolve_client_details(
                FakeRequest("127.0.0.1", headers)
            )
            self.assertEqual(ip, "127.0.0.1")
            self.assertEqual(source, "direct")
            self.assertEqual(trust["reason"], expected_reason)

    def test_ipv6_chain_and_untrusted_peer_ignores_headers(self):
        logger = IpLogger(
            geo=FakeGeo(),
            template_dirs=[],
            trusted_proxies=["::1", "2001:db8:1::/48"],
        )
        request = FakeRequest(
            "::1",
            CIMultiDict({"X-Forwarded-For": "2001:db8:ffff::5, 2001:db8:1::2"}),
        )
        ip, source, trust = logger._resolve_client_details(request)
        self.assertEqual(ip, "2001:db8:ffff::5")
        self.assertEqual(source, "x-forwarded-for")
        self.assertEqual(trust["stripped_trusted_hops"], 1)

        untrusted = FakeRequest(
            "198.51.100.20",
            CIMultiDict({"X-Forwarded-For": "203.0.113.7"}),
        )
        ip, source, trust = logger._resolve_client_details(untrusted)
        self.assertEqual(ip, "198.51.100.20")
        self.assertEqual(source, "direct")
        self.assertEqual(trust["reason"], "peer_not_trusted")

    def test_trusted_chain_decision_is_recorded_on_hit(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as folder:
                logger = IpLogger(
                    geo=FakeGeo(),
                    template_dirs=[Path(folder)],
                    trusted_proxies=["127.0.0.1", "10.0.0.0/8"],
                )
                await logger.start_server(free_port())
                try:
                    async with ClientSession() as client:
                        async with client.get(
                            f"http://127.0.0.1:{logger.port}/",
                            headers={
                                "X-Forwarded-For": (
                                    "198.51.100.66, 203.0.113.7, 10.1.2.3"
                                )
                            },
                        ) as response:
                            await response.read()
                    hit = logger.hits[0]
                    self.assertEqual(hit["ip"], "203.0.113.7")
                    self.assertEqual(hit["ip_source"], "x-forwarded-for")
                    self.assertTrue(hit["ip_trust"]["peer_trusted"])
                    self.assertEqual(hit["ip_trust"]["reason"], "trusted_proxy_chain")
                finally:
                    await logger.stop()

        asyncio.run(scenario())


class BeaconSecurityTest(unittest.IsolatedAsyncioTestCase):
    async def test_beacon_and_view_tokens_have_sufficient_entropy(self):
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(geo=FakeGeo(), template_dirs=[Path(folder)])
            first_token = logger._beacon_token
            self.assertGreaterEqual(decoded_token_len(first_token), BEACON_TOKEN_BYTES)
            result = await logger.start_server(free_port())
            try:
                token = result["beacon"].split("/")[2]
                self.assertGreaterEqual(decoded_token_len(token), BEACON_TOKEN_BYTES)
                self.assertNotEqual(token, first_token)
                async with ClientSession() as client:
                    async with client.get(
                        f"http://127.0.0.1:{logger.port}/"
                    ) as response:
                        html = await response.text()
                _beacon_path, view_id = extract_beacon(html)
                self.assertGreaterEqual(decoded_token_len(view_id), VIEW_ID_BYTES)
            finally:
                await logger.stop()

    async def test_unknown_view_id_is_rejected_without_recording_hit(self):
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(geo=FakeGeo(), template_dirs=[Path(folder)])
            await logger.start_server(free_port())
            try:
                async with ClientSession() as client:
                    base = f"http://127.0.0.1:{logger.port}"
                    async with client.get(base + "/") as response:
                        html = await response.text()
                    beacon_path, _view_id = extract_beacon(html)
                    async with client.get(
                        base + beacon_path,
                        params={
                            "v": "known-looking-but-never-issued",
                            "e": json.dumps({"page_title": "Forged"}),
                        },
                    ) as response:
                        self.assertEqual(response.status, 200)
                self.assertEqual(len(logger.hits), 1)
                hit = logger.hits[0]
                self.assertNotIn("page_title", hit)
                self.assertEqual(logger.stats["beacons_accepted"], 0)
                self.assertEqual(logger.stats["beacons_rejected_unknown"], 1)
            finally:
                await logger.stop()

    async def test_expired_view_id_is_rejected(self):
        now = [100.0]
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(
                geo=FakeGeo(),
                template_dirs=[Path(folder)],
                view_ttl=10.0,
                clock=lambda: now[0],
            )
            await logger.start_server(free_port())
            try:
                async with ClientSession() as client:
                    base = f"http://127.0.0.1:{logger.port}"
                    async with client.get(base + "/") as response:
                        html = await response.text()
                    beacon_path, view_id = extract_beacon(html)
                    now[0] += 11.0
                    async with client.get(
                        base + beacon_path,
                        params={
                            "v": view_id,
                            "e": json.dumps({"page_title": "Too Late"}),
                        },
                    ) as response:
                        self.assertEqual(response.status, 200)
                self.assertEqual(len(logger.hits), 1)
                self.assertNotIn("page_title", logger.hits[0])
                self.assertEqual(logger.stats["beacons_rejected_expired"], 1)
                self.assertEqual(logger.stats["views_expired"], 1)
            finally:
                await logger.stop()

    async def test_valid_view_id_accepts_once_and_rejects_context_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(
                geo=FakeGeo(),
                template_dirs=[Path(folder)],
                trusted_proxies=["127.0.0.1"],
            )
            await logger.start_server(free_port())
            try:
                async with ClientSession() as client:
                    base = f"http://127.0.0.1:{logger.port}"
                    headers = {"X-Forwarded-For": "203.0.113.10"}
                    async with client.get(base + "/", headers=headers) as response:
                        html = await response.text()
                    beacon_path, view_id = extract_beacon(html)

                    async with client.get(
                        base + beacon_path,
                        headers={"X-Forwarded-For": "203.0.113.11"},
                        params={
                            "v": view_id,
                            "e": json.dumps({"page_title": "Wrong Client"}),
                        },
                    ) as response:
                        self.assertEqual(response.status, 200)
                    self.assertEqual(len(logger.hits), 1)
                    self.assertNotIn("page_title", logger.hits[0])
                    self.assertEqual(logger.stats["beacons_rejected_context"], 1)

                    async with client.get(
                        base + beacon_path,
                        headers=headers,
                        params={
                            "v": view_id,
                            "e": json.dumps(
                                {
                                    "page_title": "Legit",
                                    "screen": "1920x1080",
                                }
                            ),
                        },
                    ) as response:
                        self.assertEqual(response.status, 200)
                    self.assertEqual(logger.hits[0]["page_title"], "Legit")
                    self.assertEqual(logger.hits[0]["screen"], "1920x1080")
                    self.assertEqual(logger.stats["beacons_accepted"], 1)

                    # View IDs are single-use.
                    async with client.get(
                        base + beacon_path,
                        headers=headers,
                        params={
                            "v": view_id,
                            "e": json.dumps({"page_title": "Replay"}),
                        },
                    ) as response:
                        self.assertEqual(response.status, 200)
                    self.assertEqual(len(logger.hits), 1)
                    self.assertEqual(logger.hits[0]["page_title"], "Legit")
                    self.assertEqual(logger.stats["beacons_accepted"], 1)
                    self.assertEqual(logger.stats["beacons_rejected_unknown"], 1)
            finally:
                await logger.stop()

    async def test_wrong_beacon_path_does_not_record_or_serve_page(self):
        with tempfile.TemporaryDirectory() as folder:
            logger = IpLogger(geo=FakeGeo(), template_dirs=[Path(folder)])
            await logger.start_server(free_port())
            try:
                async with ClientSession() as client:
                    async with client.get(
                        f"http://127.0.0.1:{logger.port}"
                        "/__skyfall_iplogger/wrong-token/pixel.gif"
                    ) as response:
                        self.assertEqual(response.status, 404)
                self.assertEqual(len(logger.hits), 0)
            finally:
                await logger.stop()


if __name__ == "__main__":
    unittest.main()
