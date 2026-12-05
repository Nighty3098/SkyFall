"""Unit tests for :mod:`src.controllers.wifi_map_controller` formatting."""

import asyncio
import unittest

from src.controllers.wifi_map_controller import WifiMapController


def hotspot(ssid, security="WPA/WPA2", password=None, has_password=True, city="Berlin"):
    return {
        "ssid": ssid,
        "security": security,
        "security_type": 2,
        "password": password,
        "has_password": has_password,
        "public_web": password is not None,
        "user_name": "anonymous",
        "city": city,
        "country": "Germany",
        "lat": 52.5,
        "lng": 13.4,
        "p_internet": 1,
        "last_seen": "2026-01-02T10:00:00+00:00",
        "created_at": "2020-01-01T00:00:00+00:00",
        "id": 1,
    }


def sample(extra=None):
    hotspots = [
        hotspot("Illnet", password="ostern0815"),
        hotspot("Parter@", city="Potsdam"),
        hotspot("REWE", security="Open", has_password=False, password=None),
    ]
    if extra:
        hotspots.extend(extra)
    for index, item in enumerate(hotspots):
        item["id"] = f"sample-{index}"
    return {
        "query": "Berlin",
        "location": "Berlin, Deutschland",
        "lat": 52.5,
        "lng": 13.4,
        "bbox": (52.3382, 52.6755, 13.0883, 13.7612),
        "total": len(hotspots),
        "public_web": 1,
        "passwords": sum(1 for h in hotspots if h["password"]),
        "hotspots": hotspots,
    }


def controller():
    return WifiMapController(ui=object(), wifi=object())


class ClipTest(unittest.TestCase):
    def test_short_kept(self):
        self.assertEqual(WifiMapController._clip("abc", 5), "abc")

    def test_long_truncated_with_ellipsis(self):
        self.assertEqual(WifiMapController._clip("abcdefgh", 4), "abc…")


class ReportTest(unittest.TestCase):
    def test_summary_lines(self):
        text = controller()._report(sample())
        self.assertIn("Berlin — Public Wi-Fi hotspots", text)
        self.assertIn("Location   Berlin, Deutschland", text)
        self.assertIn("Total      3", text)
        self.assertIn("open 1  ·  secured 2", text)

    def test_published_and_other_sections(self):
        text = controller()._report(sample())
        self.assertIn("Shared passwords (1)", text)
        self.assertIn("ostern0815", text)
        self.assertIn("Other hotspots (2)", text)
        self.assertIn("SECURITY", text)

    def test_open_access_column(self):
        text = controller()._report(sample())
        self.assertIn("open", text)
        self.assertIn("locked", text)

    def test_listings_are_not_capped(self):
        extra = [hotspot(f"AP-{i}", password="pw") for i in range(200)]
        text = controller()._report(sample(extra))
        self.assertIn("Shared passwords (201)", text)
        self.assertIn("AP-199", text)

    def test_report_columns_align(self):
        text = controller()._report(sample())
        header = [ln for ln in text.splitlines() if ln.startswith("SSID")][0]
        self.assertIn("PASSWORD", header)

    def test_location_falls_back_to_coordinates(self):
        item = hotspot("NoCity")
        item["city"] = ""
        item["country"] = ""
        item["location"] = "55.03745, 82.97590"
        text = controller()._report(sample([item]))
        self.assertIn("55.03745, 82.97590", text)

    def test_report_has_coordinates_column(self):
        text = controller()._report(sample())
        header = [ln for ln in text.splitlines() if ln.startswith("SSID")][0]
        self.assertIn("COORDS", header)
        self.assertIn("52.50000,13.40000", text)

    def test_other_hotspots_table_shows_vendor(self):
        item = hotspot("VendorNet")
        item["vendor"] = "TP-Link"
        text = controller()._report(sample([item]))
        self.assertIn("VENDOR", text)
        self.assertIn("TP-Link", text)


class PopupTest(unittest.TestCase):
    def test_popup_shows_password(self):
        popup = controller()._popup(hotspot("Illnet", password="ostern0815"))
        self.assertIn("ostern0815", popup)

    def test_popup_not_published(self):
        popup = controller()._popup(hotspot("Parter@"))
        self.assertIn("not published", popup)

    def test_popup_open_network(self):
        popup = controller()._popup(
            hotspot("REWE", security="Open", has_password=False)
        )
        self.assertIn("open network", popup)

    def test_popup_uses_location_fallback(self):
        item = hotspot("NoCity")
        item["city"] = ""
        item["country"] = ""
        item["location"] = "55.03745, 82.97590"
        self.assertIn("55.03745, 82.97590", controller()._popup(item))

    def test_group_popup_shows_full_details_for_every_member(self):
        first = hotspot("Home", password="secret", city="Novosibirsk")
        first.update(
            {
                "country": "Russia",
                "bssid": "c0:25:e9:ce:eb:e2",
                "rssi": -78.0,
                "vendor": "Rotek",
                "lat": 55.03453,
                "lng": 82.97502,
            }
        )
        second = hotspot("Home_5G", city="Novosibirsk")
        second.update(
            {
                "country": "Russia",
                "bssid": "c0:25:e9:ce:eb:e1",
                "rssi": -91.0,
                "vendor": "TP-Link",
                "lat": 55.03453,
                "lng": 82.97502,
            }
        )
        group = {
            "lat": 55.03451,
            "lng": 82.97499,
            "members": [first, second],
        }

        popup = controller()._popup(group)

        self.assertIn("2 networks", popup)
        self.assertIn("1. Home", popup)
        self.assertIn("2. Home_5G", popup)
        self.assertIn("Password: <b>secret</b>", popup)
        self.assertIn("Security: WPA/WPA2", popup)
        self.assertIn("c0:25:e9:ce:eb:e2", popup)
        self.assertIn("c0:25:e9:ce:eb:e1", popup)
        self.assertIn("RSSI: -78.0", popup)
        self.assertIn("RSSI: -91.0", popup)
        self.assertIn("Vendor: Rotek", popup)
        self.assertIn("Vendor: TP-Link", popup)


class FakeMapView:
    def __init__(self):
        self.html = None
        self.shown = False

    def setHtml(self, html, base_url=None):  # noqa: N802
        self.html = html
        self.base_url = base_url

    def show(self):
        self.shown = True


class FakeDebug:
    def setPlainText(self, text):  # noqa: N802
        self.text = text


class FakeCityEdit:
    def __init__(self):
        self.value = "Berlin"

    def text(self):
        return self.value


class FakeCheckbox:
    def __init__(self, checked=False):
        self.checked = checked

    def isChecked(self):  # noqa: N802
        return self.checked


class FakeUI:
    def __init__(self):
        self.wifiDebug = FakeDebug()
        self.wifiMapView = FakeMapView()
        self.wifiCityEdit = FakeCityEdit()
        self.wifiOpenOnlyCheckBox = FakeCheckbox(False)


class FakeWifi:
    def __init__(self, world_data):
        self.world_data = world_data
        self.calls = []

    async def search_world_async(self, *args, **kwargs):
        self.calls.append("world")
        return self.world_data

    async def search_async(self, query, *args, **kwargs):
        self.calls.append(f"geo:{query}")
        return sample()

    async def search_by_ssid_async(self, ssid, *args, **kwargs):
        self.calls.append(f"ssid:{ssid}")
        return sample()

    async def search_bbox_async(self, bbox, *args, **kwargs):
        self.calls.append("bbox")
        return sample()


class FakeWigle:
    def __init__(self):
        self.ap = hotspot("CustomNet")
        self.ap.update(
            {
                "id": "wigle:aa:bb:cc:dd:ee:ff",
                "bssid": "aa:bb:cc:dd:ee:ff",
                "lat": 52.5,
                "lng": 13.4,
                "source": "custom",
            }
        )

    def in_bbox(self, bbox, limit=None):
        south, north, west, east = bbox
        if south <= 52.5 <= north and west <= 13.4 <= east:
            return [self.ap]
        return []

    def by_ssid(self, ssid, limit=None):
        return [self.ap] if ssid.lower() in "customnet" else []

    def by_bssid(self, mac, limit=None):
        return [self.ap] if mac == "aa:bb:cc:dd:ee:ff" else []


def world_sample():
    point = hotspot("GlobalAP")
    point.update({"id": "global", "lat": 10.0, "lng": 20.0})
    data = sample()
    data.update(
        {
            "query": "Worldwide",
            "location": "Worldwide",
            "lat": 20.0,
            "lng": 0.0,
            "bbox": (-85.0, 85.0, -180.0, 180.0),
            "total_available": 3000000,
            "total": 1,
            "hotspots": [point],
            "sampled": True,
        }
    )
    return data


class AssetsTest(unittest.TestCase):
    def test_bundled_leaflet_assets_exist(self):
        from src.controllers.wifi_map_controller import RESOURCES_DIR

        for name in (
            "leaflet/leaflet.css",
            "leaflet/leaflet.js",
            "leaflet/leaflet.markercluster.js",
            "leaflet/MarkerCluster.css",
            "leaflet/MarkerCluster.Default.css",
        ):
            self.assertTrue((RESOURCES_DIR / name).is_file(), name)


class MapHtmlTest(unittest.TestCase):
    def test_large_marker_set_is_sent_over_channel(self):
        ui = FakeUI()
        ctrl = WifiMapController(ui=ui, wifi=object())
        points = [hotspot(f"AP-{i}") for i in range(1000)]
        for index, item in enumerate(points):
            item["lat"] = 52.5 + index * 0.001
            item["lng"] = 13.4
        data = sample(points)

        ctrl._render_map(data, points)

        self.assertLess(len(ui.wifiMapView.html.encode()), 200_000)
        self.assertEqual(len(ctrl._pending_markers), 1000)
        self.assertIn("requestMarkers", ui.wifiMapView.html)
        self.assertIn("invalidateSize", ui.wifiMapView.html)
        self.assertIn("ResizeObserver", ui.wifiMapView.html)
        self.assertNotIn("AP-999", ui.wifiMapView.html)


class TriangulationTest(unittest.TestCase):
    def test_nearby_observations_become_one_weighted_marker(self):
        strong = hotspot("He4vyL0v3")
        strong.update({"lat": 55.03745, "lng": 82.97589, "rssi": -40, "bssid": "aa:aa"})
        weak = hotspot("He4vyL0v3")
        weak.update({"lat": 55.037451, "lng": 82.975891, "rssi": -80, "bssid": "bb:bb"})
        far = hotspot("He4vyL0v3")
        far.update({"lat": 55.03845, "lng": 82.97589, "rssi": -50, "bssid": "cc:cc"})

        result = WifiMapController._triangulate([strong, weak, far])

        self.assertEqual(len(result), 2)
        group = next(item for item in result if item.get("count") == 2)
        self.assertGreater(group["lat"], strong["lat"])
        self.assertLess(group["lat"], weak["lat"])
        popup = WifiMapController(ui=object(), wifi=object())._popup(group)
        self.assertIn("2 observations", popup)
        self.assertIn("RSSI: -40", popup)

    def test_single_observation_is_unchanged(self):
        item = hotspot("OnlyOne")
        self.assertEqual(WifiMapController._triangulate([item]), [item])


class LocationResolutionTest(unittest.TestCase):
    def test_custom_rows_are_resolved_before_report(self):
        class LocatingWigle:
            def __init__(self):
                self.called = False

            def resolve_locations(self, hotspots, *args, **kwargs):
                self.called = True
                for item in hotspots:
                    item["city"] = "Novosibirsk"
                    item["country"] = "Russia"
                    item["location"] = "Novosibirsk, Russia"
                return len(hotspots)

        item = hotspot("NoCity")
        item["city"] = ""
        item["country"] = ""
        item["location"] = "55.03745, 82.97590"
        item["source"] = "custom"
        wigle = LocatingWigle()
        ctrl = WifiMapController(ui=FakeUI(), wifi=object(), wigle=wigle)

        asyncio.run(ctrl._resolve_custom_locations([item]))

        self.assertTrue(wigle.called)
        self.assertEqual(item["city"], "Novosibirsk")
        self.assertEqual(item["location"], "Novosibirsk, Russia")


class WorldMapTest(unittest.TestCase):
    def test_report_mentions_sample_size(self):
        text = controller()._report(world_sample())
        self.assertIn("Sample     1 of 3,000,000 hotspots worldwide", text)

    def test_show_world_renders_visible_map(self):
        ui = FakeUI()
        ctrl = WifiMapController(ui=ui, wifi=FakeWifi(world_sample()))
        asyncio.run(ctrl.show_world())

        self.assertTrue(ui.wifiMapView.shown)
        self.assertIn("markerClusterGroup", ui.wifiMapView.html)
        self.assertIn("leaflet/leaflet.js", ui.wifiMapView.html)
        self.assertIn("clusterclick", ui.wifiMapView.html)
        self.assertIn("m.wifi.popup || m.wifi.summary", ui.wifiMapView.html)
        self.assertIn("spiderfyOnMaxZoom: false", ui.wifiMapView.html)
        self.assertIn("GlobalAP", ui.wifiMapView.html)
        self.assertIn("fitBounds", ui.wifiMapView.html)
        self.assertIn("3,000,000", ui.wifiDebug.text)
        self.assertTrue(ui.wifiMapView.base_url.isLocalFile())

    def test_search_keeps_worldwide_layer(self):
        ui = FakeUI()
        ctrl = WifiMapController(ui=ui, wifi=FakeWifi(world_sample()))
        asyncio.run(ctrl.show_world())
        asyncio.run(ctrl.search())

        self.assertIn("Illnet", ui.wifiMapView.html)
        self.assertIn("GlobalAP", ui.wifiMapView.html)

    def test_load_error_still_renders_empty_map(self):
        class FailingWifi:
            async def search_world_async(self):
                return {"error": "offline"}

        ui = FakeUI()
        ctrl = WifiMapController(ui=ui, wifi=FailingWifi())
        asyncio.run(ctrl.show_world())

        self.assertTrue(ui.wifiMapView.shown)
        self.assertIn("var initial = []", ui.wifiMapView.html)
        self.assertIn("offline", ui.wifiDebug.text)

    def test_load_error_still_shows_local_wigle_db(self):
        class FailingWifi:
            async def search_world_async(self):
                return {"query": "Worldwide", "error": "offline"}

        ui = FakeUI()
        ctrl = WifiMapController(ui=ui, wifi=FailingWifi(), wigle=FakeWigle())
        asyncio.run(ctrl.show_world())

        self.assertIn("offline", ui.wifiDebug.text)
        self.assertIn("Custom DB", ui.wifiDebug.text)
        self.assertIn("CustomNet", ui.wifiDebug.text)
        self.assertIn("CustomNet", ui.wifiMapView.html)

    def test_empty_query_shows_worldwide_map(self):
        ui = FakeUI()
        ui.wifiCityEdit.value = ""
        ctrl = WifiMapController(ui=ui, wifi=FakeWifi(world_sample()))
        asyncio.run(ctrl.search())

        self.assertIn("GlobalAP", ui.wifiMapView.html)
        self.assertIn("worldwide", ui.wifiDebug.text.lower())

    def test_open_only_toggle_restores_cached_world_rows(self):
        ui = FakeUI()
        ctrl = WifiMapController(ui=ui, wifi=FakeWifi(world_sample()))
        asyncio.run(ctrl.show_world())

        ui.wifiOpenOnlyCheckBox.checked = True
        asyncio.run(ctrl.show_world())
        self.assertNotIn("GlobalAP", ui.wifiMapView.html)

        ui.wifiOpenOnlyCheckBox.checked = False
        asyncio.run(ctrl.show_world())
        self.assertIn("GlobalAP", ui.wifiMapView.html)


class SearchModeTest(unittest.TestCase):
    def test_query_prefixes_and_mac_are_detected(self):
        parse = WifiMapController._parse_query
        self.assertEqual(parse("ssid:HomeNet"), ("ssid", "HomeNet"))
        self.assertEqual(parse("essid:HomeNet"), ("ssid", "HomeNet"))
        self.assertEqual(
            parse("bssid:aa:bb:cc:dd:ee:ff"), ("bssid", "aa:bb:cc:dd:ee:ff")
        )
        self.assertEqual(parse("AA-BB-CC-DD-EE-FF"), ("bssid", "AA-BB-CC-DD-EE-FF"))
        self.assertEqual(parse("Amsterdam"), ("geo", "Amsterdam"))

    def test_city_search_includes_custom_db_rows(self):
        ui = FakeUI()
        ctrl = WifiMapController(
            ui=ui, wifi=FakeWifi(world_sample()), wigle=FakeWigle()
        )
        asyncio.run(ctrl.search())

        self.assertIn("Illnet", ui.wifiMapView.html)
        self.assertIn("CustomNet", ui.wifiMapView.html)
        self.assertIn("Custom DB", ui.wifiDebug.text)

    def test_ssid_search_merges_api_and_custom_db(self):
        ui = FakeUI()
        ui.wifiCityEdit.value = "ssid:CustomNet"
        wifi = FakeWifi(world_sample())
        ctrl = WifiMapController(ui=ui, wifi=wifi, wigle=FakeWigle())
        asyncio.run(ctrl.search())

        self.assertIn("Illnet", ui.wifiMapView.html)
        self.assertIn("CustomNet", ui.wifiMapView.html)
        self.assertIn("ssid:CustomNet", wifi.calls)

    def test_bssid_search_uses_custom_db_only(self):
        ui = FakeUI()
        ui.wifiCityEdit.value = "AA-BB-CC-DD-EE-FF"
        wifi = FakeWifi(world_sample())
        ctrl = WifiMapController(ui=ui, wifi=wifi, wigle=FakeWigle())
        asyncio.run(ctrl.search())

        self.assertIn("CustomNet", ui.wifiMapView.html)
        self.assertIn("MAC aa:bb:cc:dd:ee:ff", ui.wifiDebug.text)
        self.assertFalse(any(call.startswith("geo:") for call in wifi.calls))

    def test_ssid_search_hides_world_layer(self):
        ui = FakeUI()
        ui.wifiCityEdit.value = "ssid:CustomNet"
        ctrl = WifiMapController(
            ui=ui, wifi=FakeWifi(world_sample()), wigle=FakeWigle()
        )
        asyncio.run(ctrl.show_world())
        asyncio.run(ctrl.search())

        self.assertIn("CustomNet", ui.wifiMapView.html)
        self.assertNotIn("GlobalAP", ui.wifiMapView.html)

    def test_open_only_filters_secured_networks(self):
        ui = FakeUI()
        ui.wifiOpenOnlyCheckBox.checked = True
        ui.wifiCityEdit.value = "ssid:CustomNet"
        ctrl = WifiMapController(
            ui=ui, wifi=FakeWifi(world_sample()), wigle=FakeWigle()
        )
        asyncio.run(ctrl.search())

        self.assertIn("REWE", ui.wifiMapView.html)
        self.assertNotIn("CustomNet", ui.wifiMapView.html)
        self.assertNotIn("Illnet", ui.wifiMapView.html)

    def test_city_search_open_only_filters_world_layer(self):
        ui = FakeUI()
        ctrl = WifiMapController(
            ui=ui, wifi=FakeWifi(world_sample()), wigle=FakeWigle()
        )
        asyncio.run(ctrl.show_world())
        ui.wifiOpenOnlyCheckBox.checked = True
        asyncio.run(ctrl.search())

        self.assertIn("REWE", ui.wifiMapView.html)
        self.assertNotIn("GlobalAP", ui.wifiMapView.html)
        self.assertNotIn("CustomNet", ui.wifiMapView.html)

    def test_open_only_bssid_explains_filter(self):
        ui = FakeUI()
        ui.wifiOpenOnlyCheckBox.checked = True
        ui.wifiCityEdit.value = "bssid:aa:bb:cc:dd:ee:ff"
        ctrl = WifiMapController(
            ui=ui, wifi=FakeWifi(world_sample()), wigle=FakeWigle()
        )
        asyncio.run(ctrl.search())

        self.assertIn("No open hotspots", ui.wifiDebug.text)
        self.assertIn("Uncheck 'Open only'", ui.wifiDebug.text)

    def test_ssid_search_without_api_results_uses_custom_db_bounds(self):
        class EmptyWifi:
            async def search_by_ssid_async(self, ssid, *args, **kwargs):
                return {
                    "query": ssid,
                    "location": "SSID",
                    "lat": 0.0,
                    "lng": 0.0,
                    "bbox": (-85.0, 85.0, -180.0, 180.0),
                    "total": 0,
                    "public_web": 0,
                    "passwords": 0,
                    "hotspots": [],
                }

        ui = FakeUI()
        ui.wifiCityEdit.value = "ssid:CustomNet"
        ctrl = WifiMapController(ui=ui, wifi=EmptyWifi(), wigle=FakeWigle())
        asyncio.run(ctrl.search())

        self.assertIn("CustomNet", ui.wifiMapView.html)
        self.assertNotIn("-85.0000..85.0000", ui.wifiDebug.text)

    def test_bssid_search_without_db_explains_how_to_enable_it(self):
        ui = FakeUI()
        ui.wifiCityEdit.value = "bssid:aa:bb:cc:dd:ee:ff"
        ctrl = WifiMapController(ui=ui, wifi=FakeWifi(world_sample()))
        asyncio.run(ctrl.search())

        self.assertIn("CUSTOM DB", ui.wifiDebug.text)


class ViewportTest(unittest.TestCase):
    def test_small_viewport_uses_bbox_api_and_custom_db(self):
        ui = FakeUI()
        wifi = FakeWifi(world_sample())
        ctrl = WifiMapController(ui=ui, wifi=wifi, wigle=FakeWigle())
        ctrl._ensure_bridge(ui.wifiMapView)
        received = []

        def on_markers(raw):
            received.append(raw)

        ctrl._bridge.hotspotsUpdated.connect(on_markers)

        asyncio.run(ctrl._load_viewport((52.0, 53.0, 13.0, 14.0), ctrl._viewport_token))

        self.assertIn("bbox", wifi.calls)
        self.assertEqual(len(received), 1)
        self.assertIn("CustomNet", received[0])
        self.assertIn("Illnet", received[0])

    def test_world_viewport_uses_global_sample(self):
        ui = FakeUI()
        wifi = FakeWifi(world_sample())
        ctrl = WifiMapController(ui=ui, wifi=wifi)
        ctrl._ensure_bridge(ui.wifiMapView)

        asyncio.run(
            ctrl._load_viewport((-90.0, 90.0, -180.0, 180.0), ctrl._viewport_token)
        )

        self.assertIn("world", wifi.calls)
        self.assertNotIn("bbox", wifi.calls)


if __name__ == "__main__":
    unittest.main()
