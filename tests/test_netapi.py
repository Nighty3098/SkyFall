import unittest
from unittest.mock import patch

from src.controllers.domain_controller import DomainController
from src.modules.threat_intel import ThreatIntel


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


DOMAIN_PAYLOAD = {
    "value": "ognyxyjnrmpe.info",
    "type": "domain",
    "listed_now": True,
    "listed_ever": True,
    "matched_value": "ognyxyjnrmpe.info",
    "first_seen": "2026-11-21",
    "last_seen": "2026-12-09 16:01:23 UTC",
    "block_reason": "NetAPI: sinkholed malware domain",
    "threat_type": "sinkhole-ns",
    "registrar": {
        "id": 2482,
        "name": "Stichting Registrar of Last Resort Foundation",
        "brand_name": "Registrar of Last Resort",
        "page": "https://netapi.com/whois-stichting-registrar-of-last-resort-foundation/",
    },
    "note": "In the current compromised domain list.",
}


class NetAPILookupTest(unittest.IsolatedAsyncioTestCase):
    async def test_listed_domain_is_malicious(self):
        with patch(
            "src.modules.threat_intel.requests.get",
            return_value=FakeResponse(payload=DOMAIN_PAYLOAD),
        ) as get:
            result = await ThreatIntel().check_netapi(
                "https://ognyxyjnrmpe.info/some/path"
            )

        self.assertEqual(get.call_args.kwargs["params"]["value"], "ognyxyjnrmpe.info")
        self.assertEqual(result["status"], "MALICIOUS")
        self.assertTrue(result["listed_now"])
        self.assertTrue(result["listed_ever"])
        self.assertEqual(result["threat_type"], "sinkhole-ns")
        self.assertEqual(
            result["registrar"], "Stichting Registrar of Last Resort Foundation"
        )

    async def test_historical_listing_is_suspicious(self):
        payload = {
            "value": "old.example",
            "type": "domain",
            "listed_now": False,
            "listed_ever": True,
            "note": "Not in the current compromised feed.",
        }
        with patch(
            "src.modules.threat_intel.requests.get",
            return_value=FakeResponse(payload=payload),
        ):
            result = await ThreatIntel().check_netapi("old.example")

        self.assertEqual(result["status"], "SUSPICIOUS")

    async def test_unlisted_domain_is_clean(self):
        payload = {
            "value": "example.com",
            "type": "domain",
            "listed_now": False,
            "listed_ever": False,
            "note": "Not in the current or historical compromised feed.",
        }
        with patch(
            "src.modules.threat_intel.requests.get",
            return_value=FakeResponse(payload=payload),
        ):
            result = await ThreatIntel().check_netapi("example.com")

        self.assertEqual(result["status"], "CLEAN")

    async def test_http_error_is_reported(self):
        with patch(
            "src.modules.threat_intel.requests.get",
            return_value=FakeResponse(status_code=503),
        ):
            result = await ThreatIntel().check_netapi("example.com")

        self.assertEqual(result["status"], "ERROR")
        self.assertIn("503", result["note"])

    async def test_network_error_is_reported(self):
        with patch(
            "src.modules.threat_intel.requests.get",
            side_effect=OSError("timed out"),
        ):
            result = await ThreatIntel().check_netapi("example.com")

        self.assertEqual(result["status"], "ERROR")
        self.assertIn("timed out", result["note"])


class NetAPIBlockTest(unittest.TestCase):
    def test_renders_labelled_fields(self):
        block = DomainController._netapi_block(DOMAIN_PAYLOAD)

        self.assertIn("Listed now: yes", block)
        self.assertIn("Block reason: NetAPI: sinkholed malware domain", block)
        self.assertIn("Threat type: sinkhole-ns", block)

    def test_error_is_reported(self):
        block = DomainController._netapi_block({"status": "ERROR", "note": "HTTP 503"})

        self.assertIn("HTTP 503", block)


if __name__ == "__main__":
    unittest.main()
