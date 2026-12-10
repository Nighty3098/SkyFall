import unittest

from src.version_manager import Version


class VersionParsingTest(unittest.TestCase):
    def test_plain_version_is_split_into_numbers(self):
        self.assertEqual(Version("1.2.3").parts, (1, 2, 3))

    def test_short_versions_are_padded_to_three_parts(self):
        self.assertEqual(Version("1.2").parts, (1, 2, 0))
        self.assertEqual(Version("2").parts, (2, 0, 0))

    def test_prefix_and_build_metadata_are_ignored(self):
        self.assertEqual(Version("v1.2.3+build.5").parts, (1, 2, 3))

    def test_prerelease_label_is_parsed(self):
        version = Version("1.2.3-rc2")

        self.assertEqual(version.parts, (1, 2, 3))
        self.assertEqual(version.pre_label, "rc")
        self.assertEqual(version.pre_number, 2)

    def test_prerelease_separator_is_optional(self):
        self.assertEqual(Version("1.2.3beta2"), Version("1.2.3-beta2"))

    def test_invalid_versions_raise_value_error(self):
        for value in ("", "abc", "1.2.3-dev", "1..2", "1.2.x"):
            with self.assertRaises(ValueError):
                Version(value)


class VersionComparisonTest(unittest.TestCase):
    def test_numeric_ordering_is_not_lexicographic(self):
        self.assertGreater(Version("1.10.0"), Version("1.9.9"))
        self.assertGreater(Version("2.0"), Version("1.99.99"))
        self.assertGreater(Version("1.2.10"), Version("1.2.9"))

    def test_trailing_zeroes_do_not_change_version(self):
        self.assertEqual(Version("1.2"), Version("1.2.0"))
        self.assertEqual(Version("1.2.0.0"), Version("1.2"))

    def test_final_release_is_newer_than_prereleases(self):
        self.assertGreater(Version("1.0.0"), Version("1.0.0-r1"))
        self.assertGreater(Version("1.0.0-r1"), Version("1.0.0-rc1"))
        self.assertGreater(Version("1.0.0-rc1"), Version("1.0.0-beta2"))
        self.assertGreater(Version("1.0.0-beta2"), Version("1.0.0-alpha1"))

    def test_prerelease_numbers_are_compared_numerically(self):
        self.assertGreater(Version("1.0.0-beta10"), Version("1.0.0-beta2"))
        self.assertEqual(Version("1.0.0-b2"), Version("1.0.0-beta2"))
        self.assertEqual(Version("1.0.0-alpha"), Version("1.0.0-a0"))


if __name__ == "__main__":
    unittest.main()
