import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from src import case_registry
from src.case_manager import CaseManager

_app = QApplication.instance() or QApplication([])


class FakeGraph(QObject):
    graphChanged = Signal(str)  # noqa: N815

    def __init__(self):
        super().__init__()
        self.data = {"nodes": [], "edges": []}

    def to_dict(self):
        return self.data

    def from_dict(self, data):
        self.data = data
        self.graphChanged.emit("graph_loaded")

    def clear_graph(self):
        self.data = {"nodes": [], "edges": []}
        self.graphChanged.emit("graph_cleared")


class CaseManagerLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.home = Path(self.temp_dir.name)
        self.home_patch = patch.object(Path, "home", return_value=self.home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)

        self.case_a = self.home / "cases" / "alpha"
        self.case_b = self.home / "cases" / "beta"
        self.graph = FakeGraph()
        self.manager = CaseManager()
        self.manager.set_graph_widget(self.graph)
        self.addCleanup(self.manager.shutdown)

    def _domains(self, case_dir):
        return sorted((case_dir / "domains").glob("*.md"))

    def test_create_case_builds_standard_structure(self):
        self.assertTrue(self.manager.create_case_at(self.case_a))
        self.assertTrue((self.case_a / "case.json").is_file())
        self.assertTrue((self.case_a / "case.db").is_file())
        for category in ("domains", "email", "graph", "reports", "telegram"):
            self.assertTrue((self.case_a / category).is_dir())

    def test_switch_flushes_old_case_and_does_not_pollute_new_case(self):
        self.assertTrue(self.manager.create_case_at(self.case_a))
        self.manager.save_result("serverWhoisDebug", "alpha result")
        # Deliberately unsaved: switching must flush it into the old case.
        self.manager.create_case_at(self.case_b)

        files = self._domains(self.case_a)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_text(encoding="utf-8"), "alpha result")
        self.assertEqual(self._domains(self.case_b), [])
        self.assertEqual(self.manager.panel_state(), {})

    def test_graph_is_saved_restored_and_isolated_per_case(self):
        self.manager.create_case_at(self.case_a)
        self.graph.data = {
            "nodes": [{"id": "n1", "title": "example.com"}],
            "edges": [],
        }
        self.manager.save_graph(force=True)
        graph_file = self.case_a / "graph" / "graph.json"
        self.assertTrue(graph_file.is_file())
        graph_data = json.loads(graph_file.read_text("utf-8"))
        self.assertEqual(graph_data["nodes"][0]["id"], "n1")

        self.manager.create_case_at(self.case_b)
        self.assertEqual(self.graph.data, {"nodes": [], "edges": []})

        self.assertTrue(self.manager.open_case_at(self.case_a, initialize=True))
        self.assertEqual(self.graph.data["nodes"][0]["id"], "n1")
        self.assertFalse((self.case_b / "graph" / "graph.json").exists())

    def test_panel_text_is_restored_from_database(self):
        self.manager.create_case_at(self.case_a)
        self.manager.save_result("usernameResultsDebug", "found @alice")
        self.manager.flush_all()

        self.manager.create_case_at(self.case_b)
        self.manager.open_case_at(self.case_a, initialize=True)
        state = self.manager.panel_state()
        self.assertEqual(state["usernameResultsDebug"]["markdown"], "found @alice")
        self.assertEqual(
            self.manager.collect_report_data()["username.username_results"],
            "found @alice",
        )

    def test_clearing_panel_persists_empty_state(self):
        self.manager.create_case_at(self.case_a)
        self.manager.save_result("serverWhoisDebug", "old result")
        self.assertTrue(self.manager.flush_all())

        self.manager.save_result("serverWhoisDebug", "")
        self.assertTrue(self.manager.flush_all())

        self.assertEqual(self.manager.panel_state()["serverWhoisDebug"]["markdown"], "")
        self.assertNotIn(
            "domains.server_whois",
            self.manager.collect_report_data(),
        )

    def test_non_append_saves_create_distinct_files(self):
        self.manager.create_case_at(self.case_a)
        self.manager.save_result("serverWhoisDebug", "first")
        self.manager.flush_all()
        self.manager.save_result("serverWhoisDebug", "completely different")
        self.manager.flush_all()

        contents = {path.read_text("utf-8") for path in self._domains(self.case_a)}
        self.assertEqual(contents, {"first", "completely different"})

    def test_open_without_manifest_requires_confirmation(self):
        legacy = self.home / "legacy"
        legacy.mkdir()
        self.assertFalse(self.manager.open_case_at(legacy, initialize=False))
        self.assertIsNone(self.manager.current_case_path)

        self.assertTrue(self.manager.open_case_at(legacy, initialize=True))
        self.assertTrue((legacy / "case.json").is_file())

    def test_database_open_failure_keeps_previous_case_active(self):
        self.assertTrue(self.manager.create_case_at(self.case_a))
        invalid_case = self.home / "invalid-db"
        invalid_case.mkdir()
        (invalid_case / "case.db").mkdir()

        self.assertFalse(self.manager.open_case_at(invalid_case, initialize=True))

        self.assertEqual(self.manager.current_case_path, self.case_a.resolve())
        self.assertIsNotNone(self.manager._store)
        self.assertFalse((invalid_case / "case.json").exists())

    def test_autosave_without_database_keeps_pending_text(self):
        self.manager.create_case_at(self.case_a)
        store = self.manager._store
        self.manager._store = None

        self.manager.save_result("serverWhoisDebug", "pending")
        self.assertFalse(self.manager.flush_all())

        self.manager._store = store
        self.assertIn("serverWhoisDebug", self.manager._pending)
        self.assertTrue(self.manager.flush_all())
        self.assertEqual(
            self.manager.panel_state()["serverWhoisDebug"]["markdown"], "pending"
        )

    def test_external_panel_file_path_is_ignored_and_replaced(self):
        self.manager.create_case_at(self.case_a)
        self.manager.save_result("serverWhoisDebug", "base")
        self.assertTrue(self.manager.flush_all())

        outside = self.home / "important.txt"
        outside.write_text("untouched", encoding="utf-8")
        with self.manager._store._conn:
            self.manager._store._conn.execute(
                "UPDATE results SET data_json = ? WHERE id = ?",
                (
                    json.dumps(
                        {
                            "widget": "serverWhoisDebug",
                            "category": "domains",
                            "file": str(outside),
                        }
                    ),
                    "panel:serverWhoisDebug",
                ),
            )

        self.manager.create_case_at(self.case_b)
        self.assertTrue(self.manager.open_case_at(self.case_a, initialize=True))
        state = self.manager.panel_state()["serverWhoisDebug"]
        self.assertFalse(Path(state["file"]).is_absolute())

        self.manager.save_result("serverWhoisDebug", "base with more data")
        self.assertTrue(self.manager.flush_all())

        self.assertEqual(outside.read_text(encoding="utf-8"), "untouched")
        relative_path = self.manager.panel_state()["serverWhoisDebug"]["file"]
        stored_path = self.case_a / relative_path
        self.assertEqual(stored_path.read_text(encoding="utf-8"), "base with more data")

    def test_autosave_failure_keeps_pending_text_and_aborts_case_switch(self):
        self.manager.create_case_at(self.case_a)
        with patch.object(
            case_registry, "atomic_write_text", side_effect=OSError("disk")
        ):
            self.manager.save_result("serverWhoisDebug", "not saved")
            self.assertFalse(self.manager.create_case_at(self.case_b))
            self.assertEqual(self.manager.current_case_path, self.case_a.resolve())
            self.assertIn("serverWhoisDebug", self.manager._pending)

        self.assertEqual(self._domains(self.case_a), [])
        self.assertEqual(self.manager.panel_state(), {})
        self.assertTrue(self.manager.flush_all())
        self.assertEqual(
            self.manager.panel_state()["serverWhoisDebug"]["markdown"], "not saved"
        )

    def test_case_changed_signal_fires(self):
        seen = []
        self.manager.caseChanged.connect(seen.append)
        self.manager.create_case_at(self.case_a)
        self.manager.create_case_at(self.case_b)
        self.assertEqual(seen, [str(self.case_a.resolve()), str(self.case_b.resolve())])

    def test_graph_change_is_debounced(self):
        self.manager.create_case_at(self.case_a)
        self.graph.data = {"nodes": [{"id": "n1"}], "edges": []}
        self.manager._on_graph_changed("graph_changed")
        graph_file = self.case_a / "graph" / "graph.json"
        self.assertTrue(self.manager._graph_timer.isActive())
        self.assertFalse(graph_file.exists())

        self.manager.save_graph()
        self.assertFalse(self.manager._graph_timer.isActive())
        self.assertTrue(graph_file.is_file())

    def test_clearing_graph_is_persisted_by_debounced_save(self):
        self.manager.create_case_at(self.case_a)
        self.graph.data = {"nodes": [{"id": "n1"}], "edges": []}
        self.assertTrue(self.manager.save_graph(force=True))

        self.graph.clear_graph()
        self.assertTrue(self.manager.save_graph())

        graph_file = self.case_a / "graph" / "graph.json"
        self.assertEqual(
            json.loads(graph_file.read_text("utf-8")),
            {"nodes": [], "edges": []},
        )

    def test_invalid_graph_does_not_leave_previous_cases_graph_visible(self):
        self.manager.create_case_at(self.case_a)
        self.graph.data = {"nodes": [{"id": "alpha"}], "edges": []}
        self.manager.save_graph(force=True)

        self.manager.create_case_at(self.case_b)
        (self.case_b / "graph" / "graph.json").write_text("{invalid", "utf-8")
        self.assertTrue(self.manager.open_case_at(self.case_a, initialize=True))
        self.assertTrue(self.manager.open_case_at(self.case_b, initialize=True))

        self.assertEqual(self.graph.data, {"nodes": [], "edges": []})

    def test_shutdown_flushes_pending_graph(self):
        self.manager.create_case_at(self.case_a)
        self.graph.data = {"nodes": [{"id": "pending"}], "edges": []}
        self.manager._on_graph_changed("graph_changed")
        self.assertTrue(self.manager._graph_timer.isActive())

        self.manager.shutdown()
        graph_file = self.case_a / "graph" / "graph.json"
        self.assertTrue(graph_file.is_file())
        graph_data = json.loads(graph_file.read_text("utf-8"))
        self.assertEqual(graph_data["nodes"][0]["id"], "pending")

    def test_shutdown_failure_keeps_case_open_for_retry(self):
        self.manager.create_case_at(self.case_a)
        self.manager.save_result("serverWhoisDebug", "pending")
        with patch.object(
            case_registry, "atomic_write_text", side_effect=OSError("disk")
        ):
            self.assertFalse(self.manager.shutdown())
            self.assertEqual(self.manager.current_case_path, self.case_a.resolve())
            self.assertIsNotNone(self.manager._store)
            self.assertFalse(self.manager._closed)

        self.assertTrue(self.manager.shutdown())

    def test_close_case_clears_the_saved_graph_from_the_widget(self):
        self.manager.create_case_at(self.case_a)
        self.graph.data = {"nodes": [{"id": "n1"}], "edges": []}
        self.assertTrue(self.manager.save_graph(force=True))

        self.assertTrue(self.manager.close_case())

        self.assertEqual(self.graph.data, {"nodes": [], "edges": []})


if __name__ == "__main__":
    unittest.main()
