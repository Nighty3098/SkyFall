import unittest
from unittest.mock import Mock, patch

from src.updates_manager import UpdatesManager


class CheckVersionTest(unittest.TestCase):
    def _check(self, new_version, current="1.1.1"):
        manager = UpdatesManager()
        with (
            patch.object(
                UpdatesManager, "_parse_new_version", return_value=new_version
            ),
            patch("src.updates_manager.app_version", current),
        ):
            return manager.check_version()

    def test_newer_remote_version_is_an_update(self):
        self.assertEqual(self._check("1.2.0"), (True, "1.2.0"))

    def test_version_parts_are_compared_numerically(self):
        self.assertEqual(self._check("1.10.0", current="1.9.9"), (True, "1.10.0"))
        self.assertEqual(self._check("1.9.9", current="1.10.0"), (False, ""))

    def test_same_version_is_not_an_update(self):
        self.assertEqual(self._check("1.1.1"), (False, ""))

    def test_older_remote_version_is_not_an_update(self):
        self.assertEqual(self._check("1.0.9"), (False, ""))

    def test_prerelease_is_older_than_the_same_final_release(self):
        self.assertEqual(self._check("1.1.1-rc1"), (False, ""))
        self.assertEqual(self._check("1.1.1", current="1.1.0-rc1"), (True, "1.1.1"))

    def test_empty_remote_version_means_no_update(self):
        self.assertEqual(self._check(""), (False, ""))

    def test_invalid_remote_version_does_not_crash(self):
        self.assertEqual(self._check("not-a-version"), (False, ""))


class ParseNewVersionTest(unittest.TestCase):
    @staticmethod
    def _response(text):
        response = Mock()
        response.text = text
        return response

    def _parse(self, text):
        with patch(
            "src.updates_manager.requests.get",
            return_value=self._response(text),
        ) as get:
            version = UpdatesManager()._parse_new_version()
        return version, get

    def test_parses_plain_assignment(self):
        version, _ = self._parse('app_version = "1.2.3"\n')
        self.assertEqual(version, "1.2.3")

    def test_parses_type_annotation_and_single_quotes(self):
        version, _ = self._parse("app_version: str = '2.0.0'\n")
        self.assertEqual(version, "2.0.0")

    def test_returns_empty_string_when_version_is_absent(self):
        version, _ = self._parse("other_version = '1.2.3'\n")
        self.assertEqual(version, "")

    def test_network_error_returns_empty_string(self):
        with patch(
            "src.updates_manager.requests.get",
            side_effect=OSError("network is down"),
        ):
            version = UpdatesManager()._parse_new_version()

        self.assertEqual(version, "")

    def test_uses_the_version_file_url(self):
        _, get = self._parse('app_version = "1.2.3"\n')
        self.assertTrue(get.call_args.args[0].endswith("/main/version.py"))


if __name__ == "__main__":
    unittest.main()
