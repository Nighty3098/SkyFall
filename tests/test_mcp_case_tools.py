import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import src.skyfall_mcp_server as mcp_server


class McpCaseToolsTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.home = Path(self.temp_dir.name)
        self.patch = patch.object(Path, "home", return_value=self.home)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_case_create_save_search_open_and_export(self):
        created = json.loads(mcp_server.skyfall_case_create("alpha"))
        self.assertEqual(created["name"], "alpha")
        self.assertEqual(
            Path(created["path"]),
            (self.home / ".skyfall" / "cases" / "alpha").resolve(),
        )
        self.assertTrue((Path(created["path"]) / "case.json").is_file())

        saved = json.loads(
            mcp_server.skyfall_case_save(
                "alpha",
                "domains",
                "whois.md",
                "example.com registered by alice@example.com",
            )
        )
        self.assertNotIn("error", saved)

        current = json.loads(mcp_server.skyfall_case_current())
        self.assertEqual(current["name"], "alpha")

        found = json.loads(mcp_server.skyfall_case_search("alice@example.com"))
        self.assertEqual(len(found["results"]), 1)

        results = json.loads(mcp_server.skyfall_case_results())
        self.assertGreaterEqual(len(results["results"]), 1)

        listed = json.loads(mcp_server.skyfall_cases_list())
        self.assertIn("alpha", {entry["name"] for entry in listed})

        reopened = json.loads(mcp_server.skyfall_case_open("alpha"))
        self.assertNotIn("error", reopened)
        self.assertEqual(reopened["name"], "alpha")

        exported = json.loads(mcp_server.skyfall_case_export("alpha"))
        self.assertNotIn("error", exported)
        self.assertTrue(Path(exported["path"]).is_file())

    def test_current_case_database_contains_structured_file_result(self):
        mcp_server.skyfall_case_create("beta")
        mcp_server.skyfall_case_save("beta", "email", "hit.md", "breach hit")

        results = json.loads(mcp_server.skyfall_case_results("beta"))
        self.assertEqual(results["results"][0]["kind"], "case_file")
        self.assertEqual(results["results"][0]["module"], "mcp.email")


if __name__ == "__main__":
    unittest.main()
