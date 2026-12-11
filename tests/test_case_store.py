import tempfile
import unittest
from pathlib import Path

from src.case_store import CaseStore


class CaseStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.case_dir = Path(self.temp_dir.name) / "case"
        self.store = CaseStore(self.case_dir)
        self.addCleanup(self.store.close)

    def test_results_are_searchable_and_linked_to_entities(self):
        self.store.record_result(
            "email.hibp",
            "alice@example.com",
            {"breaches": ["Example"]},
            markdown="alice@example.com appears in Example breach",
            entity_type="Email",
            entity_value="alice@example.com",
        )

        hits = self.store.search("alice@example.com")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["module"], "email.hibp")

        by_entity = self.store.results_for_entity("Email", "alice@example.com")
        self.assertEqual(len(by_entity), 1)
        self.assertEqual(self.store.stats()["results"], 1)

    def test_panel_updates_are_upserted_not_duplicated(self):
        self.store.record_panel("usernameResultsDebug", "username", "first")
        self.store.record_panel("usernameResultsDebug", "username", "second")

        self.assertEqual(self.store.panel_markdown("usernameResultsDebug"), "second")
        self.assertEqual(len(self.store.recent_results()), 1)
        self.assertEqual(len(self.store.search("second")), 1)
        self.assertEqual(len(self.store.search("first")), 0)

    def test_legacy_markdown_is_imported_once(self):
        legacy = self.case_dir / "domains" / "old-report.md"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("legacy WHOIS content", encoding="utf-8")

        self.assertEqual(self.store.import_legacy_tree(), 1)
        self.assertEqual(self.store.import_legacy_tree(), 1)
        self.assertEqual(len(self.store.search("legacy WHOIS")), 1)

    def test_evidence_is_content_addressed_and_deduplicated(self):
        source_text = Path(self.temp_dir.name) / "avatar.txt"
        source_binary = Path(self.temp_dir.name) / "avatar.bin"
        source_text.write_bytes(b"same bytes")
        source_binary.write_bytes(b"same bytes")

        first = self.store.add_evidence(source_text, mime="text/plain")
        second = self.store.add_evidence(source_binary, mime="application/octet-stream")

        self.assertEqual(first["sha256"], second["sha256"])
        self.assertEqual(first["rel_path"], second["rel_path"])
        self.assertEqual(first["path"], second["path"])
        self.assertTrue(Path(first["path"]).is_file())
        self.assertEqual(
            self.store._conn.execute("SELECT rel_path FROM evidence").fetchone()[0],
            second["rel_path"],
        )
        self.assertEqual(
            sum(path.is_file() for path in (self.case_dir / "files").rglob("*")), 1
        )
        self.assertEqual(self.store.stats()["evidence"], 1)

    def test_timeline_merges_runs_and_events(self):
        self.store.record_result("domain.whois", "example.com", {"ok": True})
        self.store.add_event("case_note", {"text": "interesting"})

        timeline = self.store.timeline()
        self.assertEqual({entry["kind"] for entry in timeline}, {"run", "case_note"})


if __name__ == "__main__":
    unittest.main()
