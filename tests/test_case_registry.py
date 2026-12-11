import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from src import case_registry
from src.case_store import CaseStore


class CaseRegistryTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.home = Path(self.temp_dir.name)
        self.patch = patch.object(Path, "home", return_value=self.home)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_manifest_registry_and_current_case_roundtrip(self):
        case_dir = self.home / "work" / "case-a"
        manifest, created = case_registry.ensure_manifest(case_dir)
        self.assertTrue(created)
        self.assertTrue((case_dir / "case.json").is_file())

        entry = case_registry.register_case(case_dir)
        self.assertEqual(entry["name"], "case-a")

        current = case_registry.get_current_case()
        self.assertEqual(current["path"], str(case_dir.resolve()))
        self.assertEqual(current["manifest"]["id"], manifest["id"])

        self.assertEqual(case_registry.resolve_case("case-a"), case_dir.resolve())
        self.assertEqual(case_registry.resolve_case(manifest["id"]), case_dir.resolve())
        self.assertEqual(case_registry.resolve_case(str(case_dir)), case_dir.resolve())

    def test_new_cases_default_to_cases_and_legacy_data_still_resolves(self):
        self.assertEqual(
            case_registry.default_case_root(),
            (self.home / ".skyfall" / "cases").resolve(),
        )

        new_case = case_registry.default_case_root() / "new-case"
        case_registry.ensure_manifest(new_case)
        self.assertEqual(case_registry.resolve_case("new-case"), new_case.resolve())

        legacy_case = case_registry.legacy_case_root() / "old-case"
        case_registry.ensure_manifest(legacy_case)
        self.assertEqual(case_registry.resolve_case("old-case"), legacy_case.resolve())

    def test_unregistered_absolute_path_is_rejected(self):
        outside = self.home / "outside"
        outside.mkdir()
        with self.assertRaises(ValueError):
            case_registry.resolve_case(str(outside))

    def test_symlink_escape_is_rejected(self):
        root = case_registry.default_case_root()
        (root / "valid").mkdir(parents=True)
        outside = self.home / "outside"
        outside.mkdir()
        (root / "escape").symlink_to(outside, target_is_directory=True)

        with self.assertRaises(ValueError):
            case_registry.resolve_case("escape")
        self.assertEqual(
            case_registry.resolve_case("valid"), (root / "valid").resolve()
        )

    def test_export_contains_manifest_database_and_files(self):
        case_dir = self.home / "case"
        case_registry.ensure_manifest(case_dir)
        (case_dir / "files").mkdir()
        (case_dir / "files" / "evidence.txt").write_text("evidence", encoding="utf-8")

        archive_path = case_registry.export_case(case_dir)
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())
        self.assertIn("case.json", names)
        self.assertIn("case.db", names)
        self.assertIn("files/evidence.txt", names)

    def test_export_includes_committed_rows_when_wal_checkpoint_is_blocked(self):
        case_dir = self.home / "active-case"
        case_registry.ensure_manifest(case_dir)
        store = CaseStore(case_dir)
        self.addCleanup(store.close)
        store.record_result("test", "before", {"saved": True})

        reader = sqlite3.connect(store.path)
        self.addCleanup(reader.close)
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM results").fetchone()
        store.record_result("test", "after", {"saved": True})

        archive_path = case_registry.export_case(case_dir)
        with zipfile.ZipFile(archive_path) as archive:
            snapshot = self.home / "exported.db"
            snapshot.write_bytes(archive.read("case.db"))
        exported = sqlite3.connect(snapshot)
        try:
            count = exported.execute("SELECT COUNT(*) FROM results").fetchone()[0]
        finally:
            exported.close()
        self.assertEqual(count, 2)

    def test_manifest_is_valid_json(self):
        case_dir = self.home / "case"
        case_registry.ensure_manifest(case_dir)
        data = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
        self.assertIn("id", data)
        self.assertIn("created_at", data)

    def test_legacy_case_discovery_skips_storage_subfolders(self):
        data_root = case_registry.legacy_case_root()
        (data_root / "downloads").mkdir(parents=True)
        (data_root / "files").mkdir()
        self.assertFalse(case_registry.is_case_directory(data_root / "downloads"))
        self.assertFalse(case_registry.is_case_directory(data_root / "files"))

        legacy_case = data_root / "old-case"
        (legacy_case / "domains").mkdir(parents=True)
        (legacy_case / "reports").mkdir()
        self.assertTrue(case_registry.is_case_directory(legacy_case))


if __name__ == "__main__":
    unittest.main()
