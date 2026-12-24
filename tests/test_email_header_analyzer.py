"""Unit tests for email header analyzer IP parsing and classification."""

import unittest
from email import message_from_string
from unittest.mock import AsyncMock, MagicMock, patch

from src.modules.email_header_analyzer import (
    EmailHeaderAnalyzer,
    _extract_ips,
    _parse_global_ip,
    _parse_received,
)

NON_GLOBAL_IPS = (
    # Finding examples
    "0.0.0.1",
    "100.64.0.1",
    "192.0.2.1",
    "198.51.100.1",
    "203.0.113.1",
    # Private, loopback and link-local boundaries
    "10.0.0.1",
    "172.16.0.1",
    "172.31.255.255",
    "192.168.1.1",
    "127.0.0.1",
    "169.254.1.1",
    # Other non-global IPv4 special-purpose ranges
    "0.0.0.0",
    "100.127.255.255",
    "192.0.0.8",
    "198.18.0.1",
    "224.0.0.1",
    "239.255.255.255",
    "240.0.0.1",
    "255.255.255.255",
    # Malformed IPv4
    "999.1.1.1",
    "010.0.0.1",
    "",
    "not-an-ip",
    # Non-global IPv6
    "::",
    "::1",
    "fe80::1",
    "fc00::1",
    "fd12::1",
    "2001:db8::1",
    "ff02::1",
    "ff0e::1",
    # Scoped IPv6 is not usable for external lookups
    "fe80::1%eth0",
    "2606:4700:4700::1111%eth0",
    # IPv4-mapped forms follow the embedded IPv4 classification
    "::ffff:127.0.0.1",
    "::ffff:100.64.0.1",
    "::ffff:192.0.2.1",
)

GLOBAL_IPS = (
    ("8.8.8.8", "8.8.8.8"),
    ("172.32.0.1", "172.32.0.1"),
    ("100.128.0.1", "100.128.0.1"),
    ("2606:4700:4700::1111", "2606:4700:4700::1111"),
    ("2001:4860:4860::8888", "2001:4860:4860::8888"),
    ("::ffff:8.8.8.8", "8.8.8.8"),
)


class GlobalIpClassificationTest(unittest.TestCase):
    def test_non_global_and_malformed_rejected(self):
        for raw in NON_GLOBAL_IPS:
            with self.subTest(raw=raw):
                self.assertIsNone(_parse_global_ip(raw))

    def test_global_unicast_accepted_and_normalized(self):
        for raw, expected in GLOBAL_IPS:
            with self.subTest(raw=raw):
                addr = _parse_global_ip(raw)
                self.assertIsNotNone(addr)
                self.assertEqual(str(addr), expected)


class ExtractIpsTest(unittest.TestCase):
    def test_extracts_ipv4_and_bracketed_ipv6(self):
        ips = _extract_ips(
            "from [IPv6:2001:db8::1] ([192.0.2.10]) "
            "by mx.example (2606:4700:4700::1111)."
        )
        self.assertIn("2001:db8::1", ips)
        self.assertIn("192.0.2.10", ips)
        self.assertIn("2606:4700:4700::1111", ips)

    def test_parse_received_rejects_invalid_dotted_quads(self):
        parsed = _parse_received("from host (999.1.1.1) by mx.example")
        self.assertEqual(parsed["ips"], [])


class PickSenderIpTest(unittest.TestCase):
    def test_skips_non_global_and_malformed_candidates(self):
        analyzer = EmailHeaderAnalyzer()
        received = [
            {"ips": ["8.8.8.8"]},
            {
                "ips": [
                    "100.64.0.1",
                    "203.0.113.1",
                    "999.1.1.1",
                    "::ffff:127.0.0.1",
                ]
            },
        ]
        self.assertEqual(analyzer._pick_sender_ip(received), "8.8.8.8")

    def test_returns_none_when_no_global_candidate_exists(self):
        analyzer = EmailHeaderAnalyzer()
        received = [
            {"ips": ["0.0.0.1", "100.64.0.1", "192.0.2.1", "not-an-ip"]},
            {"ips": ["198.51.100.1", "203.0.113.1", "::1"]},
        ]
        self.assertIsNone(analyzer._pick_sender_ip(received))


class GeoSectionGuardTest(unittest.IsolatedAsyncioTestCase):
    async def test_non_global_addresses_skip_all_external_lookups(self):
        analyzer = EmailHeaderAnalyzer()
        with (
            patch("src.modules.email_header_analyzer.socket.gethostbyaddr") as rdns,
            patch("src.modules.email_header_analyzer.httpx.AsyncClient") as client,
            patch("src.modules.ip2location_io.IP2LocationIO") as ip2location,
        ):
            for raw in (
                "100.64.0.1",
                "192.0.2.1",
                "not-an-ip",
                "::1",
                "2606:4700:4700::1111%eth0",
                "::ffff:127.0.0.1",
            ):
                with self.subTest(raw=raw):
                    lines = await analyzer._geo_section(raw)
                    text = "\n".join(lines)
                    self.assertIn("no (non-global or invalid", text)
                    self.assertNotIn("no (public)", text)

            rdns.assert_not_called()
            client.assert_not_called()
            ip2location.assert_not_called()

    async def test_public_mapped_address_is_looked_up_as_normalized_ipv4(self):
        analyzer = EmailHeaderAnalyzer()
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {
            "status": "success",
            "country": "US",
            "regionName": "California",
            "city": "Mountain View",
            "isp": "Example ISP",
            "org": "Example Org",
            "as": "AS15169",
        }
        http_client = MagicMock()
        http_client.get = AsyncMock(return_value=response)
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=http_client)
        context.__aexit__ = AsyncMock(return_value=False)

        ip2location = MagicMock()
        ip2location.return_value.lookup = AsyncMock(return_value={"status": "SKIPPED"})

        with (
            patch(
                "src.modules.email_header_analyzer.socket.gethostbyaddr",
                return_value=("dns.google", [], ["8.8.8.8"]),
            ) as rdns,
            patch(
                "src.modules.email_header_analyzer.httpx.AsyncClient",
                return_value=context,
            ) as client,
            patch(
                "src.modules.ip2location_io.IP2LocationIO",
                ip2location,
            ),
        ):
            lines = await analyzer._geo_section("::ffff:8.8.8.8")

        text = "\n".join(lines)
        self.assertIn("Global unicast: yes (public)", text)
        rdns.assert_called_once_with("8.8.8.8")
        http_client.get.assert_awaited_once()
        self.assertTrue(
            http_client.get.call_args.args[0].endswith(
                "/json/8.8.8.8?fields=status,country,regionName,city,isp,org,as,proxy,hosting,query"
            )
        )
        self.assertTrue(client.called)
        ip2location.return_value.lookup.assert_awaited_once_with("8.8.8.8")

    async def test_message_with_only_non_global_chain_skips_geo(self):
        analyzer = EmailHeaderAnalyzer()
        msg = message_from_string(
            "Received: from internal ([100.64.0.1]) by mx.example\n\nbody\n"
        )
        with (
            patch.object(analyzer, "_dns_section", AsyncMock(return_value=[])) as dns,
            patch.object(analyzer, "_geo_section", AsyncMock()) as geo,
        ):
            output = await analyzer.analyze_message(msg)

        dns.assert_awaited_once()
        geo.assert_not_awaited()
        self.assertIn("No public origin IP found in Received chain.", output)


if __name__ == "__main__":
    unittest.main()
