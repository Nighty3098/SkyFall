"""The WiGLE database path is a persisted, UI-bound setting."""

import unittest

from src.controllers.settings_controller import DEFAULT_SETTINGS, FIELD_MAP


class WigleSettingTest(unittest.TestCase):
    def test_default_and_widget_binding(self):
        self.assertIn("custom_db_wigle", DEFAULT_SETTINGS)
        self.assertEqual(FIELD_MAP["custom_db_wigle"], "customDbWigle")


if __name__ == "__main__":
    unittest.main()
