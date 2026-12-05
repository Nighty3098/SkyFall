"""Unit tests for :mod:`src.modules.wigle_db` (no network access)."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.modules.wigle_db import WigleDb

CSV = '''WigleWifi-1.6,appRelease=2.111,model=test
MAC,SSID,AuthMode,CurrentLatitude,CurrentLongitude,Vendor
c0:b3:c8:cb:f0:9d,HomeNet,[WPA2-PSK-CCMP][ESS],55.03,82.97,"LLC ""NTC Rotek"""
a8:63:7d:12:c8:ea,Cafe,[ESS],40.71,-74.00,
'''

JSON_DATA = {
    "results": [
        {
            "netBSSID": "AA:BB:CC:DD:EE:FF",
            "netSSID": "JsonNet",
            "netAuthMode": "[WPA3-SAE][ESS]",
            "netLat": 10.5,
            "netLng": 20.5,
            "firstSeen": "2026-01-01",
        }
    ]
}


class CsvTest(unittest.TestCase):
    def test_wigle_header_is_skipped_and_rows_normalised(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "WigleWifi_test.csv"
            path.write_text(CSV, encoding="utf-8")
            db = WigleDb(str(path))
            rows = db.load()

        self.assertIsNone(db.error)
        self.assertEqual(len(rows), 2)
        first = rows[0]
        self.assertEqual(first["bssid"], "c0:b3:c8:cb:f0:9d")
        self.assertEqual(first["ssid"], "HomeNet")
        self.assertEqual(first["security"], "WPA/WPA2")
        self.assertTrue(first["has_password"])
        self.assertEqual(first["lat"], 55.03)
        self.assertTrue(first["id"].startswith("wigle:c0:b3:c8:cb:f0:9d:"))
        self.assertEqual(first["location"], "55.03000, 82.97000")
        self.assertEqual(first["vendor"], 'LLC "NTC Rotek"')
        self.assertEqual(rows[1]["security"], "Open")

    def test_lookups(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wigle.csv"
            path.write_text(CSV, encoding="utf-8")
            db = WigleDb(str(path))

            self.assertEqual(len(db.by_ssid("home")), 1)
            self.assertEqual(len(db.by_ssid("nope")), 0)
            self.assertEqual(len(db.by_bssid("C0-B3-C8-CB-F0-9D")), 1)
            self.assertEqual(len(db.in_bbox((50, 60, 80, 90))), 1)
            self.assertEqual(len(db.in_bbox((0, 1, 0, 1))), 0)

    def test_alternate_csv_column_names(self):
        text = (
            "Access Point MAC Address,Network Name,GPS Latitude,GPS Longitude,"
            "Encryption Type\n"
            "AABBCCDDEEFF,AltNet,12.5,-8.5,[WPA2-PSK][ESS]\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "alternate.csv"
            path.write_text(text, encoding="utf-8")
            rows = WigleDb(str(path)).load()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["bssid"], "aa:bb:cc:dd:ee:ff")
        self.assertEqual(rows[0]["ssid"], "AltNet")
        self.assertEqual((rows[0]["lat"], rows[0]["lng"]), (12.5, -8.5))
        self.assertEqual(rows[0]["security"], "WPA/WPA2")


class JsonTest(unittest.TestCase):
    def test_json_results_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "networks.json"
            path.write_text(json.dumps(JSON_DATA), encoding="utf-8")
            rows = WigleDb(str(path)).load()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["bssid"], "aa:bb:cc:dd:ee:ff")
        self.assertEqual(rows[0]["ssid"], "JsonNet")
        self.assertEqual(rows[0]["security"], "WPA3")


class SqliteTest(unittest.TestCase):
    def test_sqlite_table_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wigle.db"
            connection = sqlite3.connect(path)
            connection.execute(
                'CREATE TABLE networks ("MAC Address" TEXT, "Wi-Fi SSID" TEXT, '
                '"Auth Mode" TEXT, "First Seen" TEXT, "GPS Latitude" REAL, '
                '"GPS Longitude" REAL)'
            )
            connection.execute(
                "INSERT INTO networks VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "11:22:33:44:55:66",
                    "SqliteNet",
                    "[WEP][ESS]",
                    "2026-02-02",
                    12.5,
                    -8.5,
                ),
            )
            connection.commit()
            connection.close()
            rows = WigleDb(str(path)).load()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["bssid"], "11:22:33:44:55:66")
        self.assertEqual(rows[0]["ssid"], "SqliteNet")
        self.assertEqual(rows[0]["security"], "WEP")
        self.assertEqual((rows[0]["lat"], rows[0]["lng"]), (12.5, -8.5))


class LocationTest(unittest.TestCase):
    class PhotonResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "features": [
                    {
                        "properties": {
                            "city": "Novosibirsk",
                            "country": "Russia",
                        }
                    }
                ]
            }

    def test_resolve_locations_caches_photon_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wigle.csv"
            path.write_text(CSV, encoding="utf-8")
            cache_path = Path(tmp) / "geo.json"
            db = WigleDb(str(path), geo_cache_path=cache_path)
            rows = db.load()

            with mock.patch(
                "src.modules.wigle_db.requests.get",
                return_value=self.PhotonResponse(),
            ) as get:
                filled = db.resolve_locations(rows)

            self.assertEqual(filled, 2)
            self.assertEqual(rows[0]["city"], "Novosibirsk")
            self.assertEqual(rows[0]["country"], "Russia")
            self.assertEqual(rows[0]["location"], "Novosibirsk, Russia")
            self.assertTrue(cache_path.is_file())
            self.assertEqual(get.call_count, 2)

            cached = WigleDb(str(path), geo_cache_path=cache_path)
            cached_rows = cached.load()
            with mock.patch("src.modules.wigle_db.requests.get") as cached_get:
                filled = cached.resolve_locations(cached_rows)

            self.assertEqual(filled, 2)
            cached_get.assert_not_called()

    def test_failed_lookup_keeps_coordinate_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wigle.csv"
            path.write_text(CSV, encoding="utf-8")
            db = WigleDb(
                str(path),
                geo_cache_path=Path(tmp) / "geo.json",
                geo_max_new=1,
            )
            rows = db.load()

            with mock.patch(
                "src.modules.wigle_db.requests.get", side_effect=OSError("offline")
            ):
                filled = db.resolve_locations(rows)

            self.assertEqual(filled, 0)
            self.assertEqual(rows[0]["location"], "55.03000, 82.97000")


class UrlTest(unittest.TestCase):
    def test_url_source_downloads_csv(self):
        class Response:
            headers = {"content-length": str(len(CSV))}

            def raise_for_status(self):
                return None

            content = CSV.encode("utf-8")

        with mock.patch(
            "src.modules.wigle_db.requests.get", return_value=Response()
        ) as get:
            db = WigleDb("https://example.test/wigle.csv")
            rows = db.load()

        self.assertEqual(len(rows), 2)
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], "https://example.test/wigle.csv")

    def test_set_source_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wigle.csv"
            path.write_text(CSV, encoding="utf-8")
            db = WigleDb(str(path))
            self.assertEqual(len(db.load()), 2)

            db.set_source("")
            self.assertEqual(db.load(), [])


if __name__ == "__main__":
    unittest.main()
