import sqlite3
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

    def test_search_finds_entity_values_missing_from_markdown(self):
        self.store.record_result(
            "network.scan",
            "203.0.113.17",
            {"open_ports": [443]},
            markdown="A remote service was discovered.",
            entity_type="IP",
            entity_value="203.0.113.17",
        )

        hits = self.store.search("203.0.113.17")

        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["entity_value"], "203.0.113.17")

    def test_recent_results_uses_sql_offset(self):
        for index in range(5):
            timestamp = f"2026-01-01T00:00:0{index}.000+00:00"
            self.store.record_result(
                "test",
                str(index),
                {},
                started_at=timestamp,
                finished_at=timestamp,
            )

        rows = self.store.recent_results(limit=2, offset=2)

        self.assertEqual([row["target"] for row in rows], ["2", "1"])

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

        first = self.store.add_evidence(
            source_text,
            mime="text/plain",
            source_url="https://first.example/file",
            collector="import-a",
        )
        second = self.store.add_evidence(
            source_binary,
            mime="application/octet-stream",
            source_url="https://second.example/file",
            collector="import-b",
        )

        self.assertEqual(first["sha256"], second["sha256"])
        self.assertEqual(first["rel_path"], second["rel_path"])
        self.assertEqual(first["path"], second["path"])
        self.assertNotEqual(first["source_id"], second["source_id"])
        self.assertTrue(Path(first["path"]).is_file())
        self.assertEqual(
            self.store._conn.execute("SELECT rel_path FROM evidence").fetchone()[0],
            second["rel_path"],
        )
        self.assertEqual(
            sum(path.is_file() for path in (self.case_dir / "files").rglob("*")), 1
        )
        sources = self.store.evidence_sources(first["sha256"])
        self.assertEqual(
            [source["source_url"] for source in sources],
            ["https://first.example/file", "https://second.example/file"],
        )
        self.assertEqual(self.store.stats()["evidence"], 1)
        self.assertEqual(self.store.stats()["evidence_sources"], 2)

    def test_existing_evidence_metadata_is_migrated_to_sources(self):
        source = Path(self.temp_dir.name) / "legacy.txt"
        source.write_text("legacy bytes", encoding="utf-8")
        evidence = self.store.add_evidence(
            source,
            source_url="https://legacy.example/file",
            collector="legacy-import",
        )
        db_path = self.store.path
        self.store.close()

        connection = sqlite3.connect(db_path)
        try:
            connection.execute("DROP TABLE evidence_sources")
            connection.execute("PRAGMA user_version=1")
            connection.commit()
        finally:
            connection.close()

        migrated = CaseStore(self.case_dir)
        self.addCleanup(migrated.close)
        sources = migrated.evidence_sources(evidence["sha256"])
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["source_url"], "https://legacy.example/file")
        self.assertEqual(sources[0]["collector"], "")

    def test_timeline_merges_runs_and_events(self):
        self.store.record_result("domain.whois", "example.com", {"ok": True})
        self.store.add_event("case_note", {"text": "interesting"})
        self.store.add_note("Important lead")

        timeline = self.store.timeline()
        self.assertEqual(
            {entry["kind"] for entry in timeline},
            {"run", "case_note", "note"},
        )

    def test_notes_can_be_read_with_pagination(self):
        self.store.add_note("first")
        self.store.add_note("second")

        notes = self.store.list_notes(limit=1)

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["text"], "second")


if __name__ == "__main__":
    unittest.main()
