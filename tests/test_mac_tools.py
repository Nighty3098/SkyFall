import unittest
from unittest.mock import Mock, patch

from src.modules.mac import MacTools


class MacToolsVendorTest(unittest.TestCase):
    def test_get_vendor_returns_vendor_name(self):
        response = Mock()
        response.text = " CIMSYS Inc\n"
        response.raise_for_status.return_value = None

        with patch("requests.get", return_value=response) as get:
            vendor = MacTools().get_vendor(" 00:11:22:33:44:55 ")

        self.assertEqual(vendor, "CIMSYS Inc")
        get.assert_called_once_with(
            "https://api.macvendors.com/00:11:22:33:44:55",
            timeout=10,
        )

    def test_get_vendor_returns_empty_string_on_error(self):
        with patch("requests.get", side_effect=OSError("network down")):
            vendor = MacTools().get_vendor("00:11:22:33:44:55")

        self.assertEqual(vendor, "")
