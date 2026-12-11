"""Case lifecycle, panel autosave and graph persistence.

``CaseManager`` owns the current case and is the only writer of case-side
state.  It is a ``QObject`` now so the window can react to ``caseChanged``
without the manager knowing about individual widgets.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from loguru import logger
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox

from src import case_registry
from src.case_store import CaseStore
from src.modules.registry import (
    CASE_CATEGORIES,
    CATEGORY_MAP,
    MODULES,
    REPORT_PLACEHOLDERS,
    category_for_widget,
    report_key_for_widget,
    spec_for_widget,
)
from src.result_bus import RESULT_BUS, ModuleResult

SAVE_DEBOUNCE_MS = 800
GRAPH_DEBOUNCE_MS = 1500
GRAPH_SNAPSHOT_LIMIT = 10


def _app_version() -> str:
    try:
        from version import app_version

        return str(app_version)
    except Exception:
        return ""


def _slug(value: str) -> str:
    value = str(value or "").strip()
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value)
    return value.strip("_")[:80] or "result"


class CaseManager(QObject):
    caseAboutToChange = Signal(str)  # noqa: N815
    caseChanged = Signal(str)  # noqa: N815

    CATEGORY_MAP = CATEGORY_MAP
    MODULES = MODULES

    def __init__(self, menu=None, parent=None):
        super().__init__(parent)
        self.current_case_path: Path | None = None
        self.current_case_name: str = ""
        self.manifest: dict = {}
        self._menu = menu
        self._pending: dict[str, str] = {}
        self._timers: dict[str, QTimer] = {}
        self._hashes: dict[str, str] = {}
        self._current_files: dict[str, Path] = {}
        self._store: CaseStore | None = None
        self._graph_widget = None
        self._graph_timer = QTimer(self)
        self._graph_timer.setSingleShot(True)
        self._graph_timer.setInterval(GRAPH_DEBOUNCE_MS)
        self._graph_timer.timeout.connect(self.save_graph)
        self._loading_graph = False
        self._recent_menu: QMenu | None = None
        self._closed = False
        self._rebuild_recent_menu()
        RESULT_BUS.subscribe(self._on_module_result)

    # --------------------------------------------------------------- lifecycle

    def create_case(self):
        case_root = case_registry.default_case_root()
        case_root.mkdir(parents=True, exist_ok=True)
        path_str = QFileDialog.getExistingDirectory(
            None,
            "Create New Case \u2014 select or create a folder",
            str(case_root),
        )
        if path_str:
            self.create_case_at(path_str)

    def open_case(self):
        case_root = case_registry.default_case_root()
        case_root.mkdir(parents=True, exist_ok=True)
        path_str = QFileDialog.getExistingDirectory(
            None, "Open Case Folder", str(case_root)
        )
        if path_str:
            self.open_case_at(path_str)

    def create_case_at(self, path: str | Path, *, make_current: bool = True) -> bool:
        return self._activate_case(path, create=True, make_current=make_current)

    def open_case_at(
        self,
        path: str | Path,
        *,
        initialize: bool | None = None,
        make_current: bool = True,
    ) -> bool:
        return self._activate_case(
            path,
            create=False,
            initialize=initialize,
            make_current=make_current,
        )

    def close_case(self) -> bool:
        if self.current_case_path is None:
            return True
        old = str(self.current_case_path)
        if not self.flush_all() or not self.save_graph(force=True):
            return False
        self.caseAboutToChange.emit(old)
        self._close_store()
        self._clear_graph_silent()
        self.current_case_path = None
        self.current_case_name = ""
        self.manifest = {}
        self._pending.clear()
        self._hashes.clear()
        self._current_files.clear()
        case_registry.set_current_case(None)
        self._update_menu_title()
        self.caseChanged.emit("")
        return True

    def _activate_case(
        self,
        path: str | Path,
        *,
        create: bool,
        initialize: bool | None = None,
        make_current: bool = True,
    ) -> bool:
        try:
            case_dir = Path(path).expanduser().resolve()
        except OSError as exc:
            logger.error("Invalid case path {}: {}", path, exc)
            return False

        if create:
            try:
                case_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                logger.exception("Could not create case directory {}", case_dir)
                return False
        elif not case_dir.is_dir():
            logger.error("Case folder does not exist: {}", case_dir)
            return False

        if self.current_case_path == case_dir and self._store is not None:
            case_registry.register_case(case_dir, make_current=make_current)
            return True

        manifest_file = case_registry.manifest_path(case_dir)
        existing = case_registry.read_manifest(case_dir)
        manifest_corrupt = manifest_file.exists() and existing is None
        adopted = existing is None
        if adopted and not create:
            if initialize is None:
                initialize = self._ask_initialize(case_dir, corrupt=manifest_corrupt)
            if not initialize:
                logger.info("Case opening cancelled: no manifest in {}", case_dir)
                return False

        new_store = self._open_store(case_dir)
        if new_store is None:
            return False

        try:
            manifest, created = case_registry.ensure_manifest(
                case_dir,
                recover_corrupt=manifest_corrupt and bool(initialize),
            )
            if manifest_corrupt:
                created = False
            manifest["name"] = case_dir.name
            case_registry.write_manifest(case_dir, manifest)
            self._ensure_case_structure(case_dir)
        except Exception:
            new_store.close()
            logger.exception("Could not prepare case {}", case_dir)
            return False

        old = str(self.current_case_path or "")
        if not self.flush_all() or not self.save_graph(force=True):
            new_store.close()
            return False
        self.caseAboutToChange.emit(old)
        self._close_store()

        self.current_case_path = case_dir
        self.current_case_name = case_dir.name
        self.manifest = manifest
        self._store = new_store
        self._hashes.clear()
        self._pending.clear()
        self._current_files.clear()
        self._restore_panel_state()
        if self._store is not None and (created or adopted):
            try:
                imported = self._store.import_legacy_tree()
                if imported:
                    logger.info("Imported {} legacy markdown files", imported)
            except Exception:
                logger.exception("Legacy case import failed")

        if created:
            self._clear_graph_silent()
        else:
            self._load_graph()

        if make_current:
            case_registry.register_case(case_dir)
        self._update_menu_title()
        self._rebuild_recent_menu()
        self.caseChanged.emit(str(case_dir))
        logger.info("Case opened: {} ({})", self.current_case_name, case_dir)
        return True

    def _ask_initialize(self, case_dir: Path, *, corrupt: bool = False) -> bool:
        if QApplication.instance() is None:
            return True
        if corrupt:
            prompt = (
                f"'{case_dir}' contains an invalid case manifest.\n"
                "Initialize this folder with a new manifest? A backup of the "
                "invalid file will be kept."
            )
        else:
            prompt = (
                f"'{case_dir}' does not contain a SkyFall case manifest.\n"
                "Initialize this folder as an investigation case?"
            )
        answer = QMessageBox.question(
            None,
            "Initialize case?",
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _open_store(self, case_dir: Path) -> CaseStore | None:
        try:
            return CaseStore(case_dir)
        except Exception:
            logger.exception("Could not open case database in {}", case_dir)
            return None

    def _close_store(self) -> None:
        if self._store is not None:
            try:
                self._store.close()
            finally:
                self._store = None

    def shutdown(self) -> bool:
        if self._closed:
            return True
        if not self.flush_all() or not self.save_graph(force=True):
            return False
        self._close_store()
        RESULT_BUS.unsubscribe(self._on_module_result)
        self._closed = True
        return True

    # ------------------------------------------------------------------ paths

    @staticmethod
    def _ensure_case_structure(case_dir: Path) -> None:
        for category in CASE_CATEGORIES:
            (case_dir / category).mkdir(parents=True, exist_ok=True)

    def _case_dir(self, name: str) -> Path | None:
        if self.current_case_path is None:
            return None
        path = self.current_case_path / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_graph_dir(self) -> str:
        path = self._case_dir("graph")
        if path is not None:
            return str(path)
        fallback = Path.home() / ".skyfall" / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)

    def get_reports_dir(self) -> str:
        path = self._case_dir("reports")
        if path is not None:
            return str(path)
        fallback = Path.home() / ".skyfall" / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)

    def get_downloads_dir(self) -> str:
        path = self._case_dir("downloads")
        if path is not None:
            return str(path)
        fallback = Path.home() / ".skyfall" / "data" / "downloads"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)

    def get_tg_dir(self) -> str:
        path = self._case_dir("telegram")
        if path is not None:
            return str(path)
        fallback = Path.home() / ".skyfall" / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)

    def get_files_dir(self) -> str:
        path = self._case_dir("files")
        if path is not None:
            return str(path)
        fallback = Path.home() / ".skyfall" / "data" / "files"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)

    # --------------------------------------------------------------- autosave

    def save_result(self, widget_name: str, content: str):
        """Queue a debounced panel save; safe to call on every textChanged."""
        if self.current_case_path is None:
            return
        if category_for_widget(widget_name) is None:
            return
        self._pending[widget_name] = str(content or "")
        timer = self._timers.get(widget_name)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(SAVE_DEBOUNCE_MS)
            timer.timeout.connect(lambda n=widget_name: self._flush(n))
            self._timers[widget_name] = timer
        timer.start()

    def flush_all(self) -> bool:
        success = True
        for name in list(self._pending):
            timer = self._timers.get(name)
            if timer is not None:
                timer.stop()
            if not self._flush(name):
                success = False
        for timer in self._timers.values():
            timer.stop()
        return success

    def _flush(self, name: str) -> bool:
        if name not in self._pending:
            return True
        content = self._pending[name]
        if self.current_case_path is None:
            return False
        category = category_for_widget(name)
        if category is None:
            logger.error("Cannot autosave unknown panel: {}", name)
            return False
        if self._store is None:
            logger.error("Cannot save panel {} without an open case database", name)
            return False
        digest = hashlib.blake2b(content.encode("utf-8"), digest_size=16).hexdigest()

        if not content.strip():
            try:
                self._store.record_panel(
                    name,
                    category,
                    "",
                    file_path="",
                    app_version=_app_version(),
                )
            except Exception:
                logger.exception("Could not clear panel {} in case.db", name)
                return False
            self._pending.pop(name, None)
            self._hashes[name] = digest
            self._current_files.pop(name, None)
            return True

        previous = self._previous_content(name)
        if previous == content:
            self._hashes[name] = digest
            self._pending.pop(name, None)
            return True

        current = self._current_files.get(name)
        if (
            self._hashes.get(name) == digest
            and current is not None
            and current.exists()
        ):
            path = current
        else:
            try:
                path = self._target_file(name, content, previous, category)
                path = self._validated_case_file(path)
                case_registry.atomic_write_text(path, content)
            except (OSError, ValueError):
                logger.exception("Autosave failed: {}", name)
                return False
            self._current_files[name] = path
            self._hashes[name] = digest

        try:
            relative_path = path.relative_to(self.current_case_path.resolve())
            self._store.record_panel(
                name,
                category,
                content,
                file_path=relative_path.as_posix(),
                app_version=_app_version(),
            )
        except Exception:
            logger.exception("Could not store panel {} in case.db", name)
            return False
        self._pending.pop(name, None)
        self._hashes[name] = digest
        return True

    def _validated_case_file(self, path: str | Path) -> Path:
        if self.current_case_path is None:
            raise ValueError("No active case")
        case_dir = self.current_case_path.resolve()
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = case_dir / candidate
        resolved = candidate.resolve()
        if resolved == case_dir or not resolved.is_relative_to(case_dir):
            raise ValueError("Panel file path is outside the active case")
        return resolved

    def _previous_content(self, widget_name: str) -> str:
        if self._store is None:
            return ""
        try:
            return self._store.panel_markdown(widget_name)
        except Exception:
            return ""

    def _target_file(
        self, widget_name: str, content: str, previous: str, category: str
    ) -> Path:
        current = self._current_files.get(widget_name)
        if (
            previous
            and content.startswith(previous)
            and len(content) > len(previous)
            and current is not None
            and current.exists()
        ):
            return current

        case_dir = self._case_dir(category)
        assert case_dir is not None
        spec = spec_for_widget(widget_name)
        label = _slug(spec.title if spec else widget_name.removesuffix("Debug"))
        now = datetime.now()
        stamp = now.strftime("%Y-%m-%d_%H-%M-%S") + f".{now.microsecond // 1000:03d}"
        path = case_dir / f"{stamp}_{label}.md"
        counter = 1
        while path.exists():
            path = case_dir / f"{stamp}_{label}_{counter}.md"
            counter += 1
        return path

    def _restore_panel_state(self) -> None:
        if self._store is None:
            return
        try:
            state = self._store.panel_state()
        except Exception:
            logger.exception("Could not restore panel state")
            return
        for widget, info in state.items():
            markdown = str(info.get("markdown") or "")
            if markdown:
                self._hashes[widget] = hashlib.blake2b(
                    markdown.encode("utf-8"), digest_size=16
                ).hexdigest()
            file_path = str(info.get("file") or "")
            path = None
            if file_path:
                try:
                    path = self._validated_case_file(file_path)
                except ValueError:
                    logger.warning(
                        "Ignoring panel file path outside case for {}", widget
                    )
            if not markdown:
                continue

            category = category_for_widget(widget)
            if path is None:
                if category is None:
                    logger.warning("Cannot restore Markdown export for unknown panel")
                    continue
                path = self._target_file(widget, markdown, "", category)
                try:
                    path = self._validated_case_file(path)
                except ValueError:
                    logger.exception("Invalid Markdown export path for {}", widget)
                    continue

            relative_path = path.relative_to(
                self.current_case_path.resolve()
            ).as_posix()
            try:
                if file_path != relative_path:
                    if category is None:
                        logger.warning("Cannot update file path for unknown panel")
                        continue
                    self._store.record_panel(
                        widget,
                        category,
                        markdown,
                        file_path=relative_path,
                        app_version=_app_version(),
                    )
                try:
                    saved_text = path.read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    saved_text = None
                if saved_text != markdown:
                    case_registry.atomic_write_text(path, markdown)
                self._current_files[widget] = path
            except Exception:
                logger.exception("Could not reconcile Markdown export for {}", widget)

    # ------------------------------------------------------------------ graph

    def set_graph_widget(self, widget) -> None:
        if widget is None or widget is self._graph_widget:
            return
        self._graph_widget = widget
        try:
            widget.graphChanged.connect(self._on_graph_changed)
        except Exception:
            logger.debug("Graph widget has no graphChanged signal")

    def _on_graph_changed(self, _action: str = "") -> None:
        if self._loading_graph or self.current_case_path is None:
            return
        self._graph_timer.start()

    def save_graph(self, force: bool = False) -> bool:
        if self._graph_widget is None or self.current_case_path is None:
            return True
        self._graph_timer.stop()
        try:
            data = self._graph_widget.to_dict()
        except Exception:
            logger.exception("Could not serialize graph")
            return False
        empty = not data.get("nodes") and not data.get("edges")
        graph_dir = Path(self.get_graph_dir())
        repository = graph_dir / "graph.json"
        if empty and not repository.exists():
            return True
        try:
            case_registry.atomic_write_json(repository, data)
        except OSError:
            logger.exception("Graph autosave failed")
            return False
        if not empty:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            snapshot = graph_dir / f"graph-{stamp}.json"
            try:
                case_registry.atomic_write_json(snapshot, data)
                self._prune_graph_snapshots(graph_dir)
            except OSError:
                logger.exception("Graph snapshot failed")
        return True

    def _prune_graph_snapshots(self, graph_dir: Path) -> None:
        snapshots = sorted(graph_dir.glob("graph-*.json"))
        for path in snapshots[:-GRAPH_SNAPSHOT_LIMIT]:
            try:
                path.unlink()
            except OSError:
                pass

    def _load_graph(self) -> None:
        if self._graph_widget is None or self.current_case_path is None:
            return
        path = self.current_case_path / "graph" / "graph.json"
        if not path.is_file():
            self._clear_graph_silent()
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.exception("Could not read graph snapshot {}", path)
            self._clear_graph_silent()
            return
        self._loading_graph = True
        try:
            self._graph_widget.from_dict(data)
        except Exception:
            logger.exception("Could not restore graph")
            self._clear_graph_silent()
        finally:
            self._loading_graph = False

    def _clear_graph_silent(self) -> None:
        if self._graph_widget is None:
            return
        self._loading_graph = True
        try:
            self._graph_widget.clear_graph()
        except Exception:
            logger.exception("Could not clear graph")
        finally:
            self._loading_graph = False

    # --------------------------------------------------------------- reporting

    def record_result(self, result: ModuleResult) -> str | None:
        if self._store is None:
            return None
        try:
            return self._store.record_result(
                result.module,
                result.target,
                result.payload,
                markdown=result.markdown,
                kind=result.kind,
                entity_type=result.entity_type,
                entity_value=result.entity_value,
                params=result.params,
                started_at=result.started_at or None,
                finished_at=result.finished_at or None,
                status=result.status,
                app_version=result.app_version or _app_version(),
                run_id=result.run_id or None,
            )
        except Exception:
            logger.exception("Could not record module result")
            return None

    def _on_module_result(self, result) -> None:
        if isinstance(result, ModuleResult):
            self.record_result(result)

    def publish_result(
        self,
        module: str,
        target: str,
        payload=None,
        *,
        markdown: str = "",
        kind: str = "result",
        entity_type: str | None = None,
        entity_value: str | None = None,
        params=None,
    ) -> None:
        RESULT_BUS.publish(
            ModuleResult(
                module=module,
                target=target,
                payload=payload or {},
                markdown=markdown,
                kind=kind,
                entity_type=entity_type,
                entity_value=entity_value,
                params=params or {},
            )
        )

    def panel_state(self) -> dict:
        if self._store is None:
            return {}
        try:
            return self._store.panel_state()
        except Exception:
            logger.exception("Could not read panel state")
            return {}

    def collect_report_data(self) -> dict:
        if self._store is None:
            return {}
        try:
            rows = self._store.report_rows()
        except Exception:
            logger.exception("Could not read report data")
            return {}
        data: dict = {}
        seen_markdown: set[str] = set()
        for row in rows:
            markdown = str(row.get("markdown") or "").strip()
            if not markdown or markdown in REPORT_PLACEHOLDERS:
                continue
            if markdown in seen_markdown:
                continue
            seen_markdown.add(markdown)
            module = str(row.get("module") or row.get("id") or "")
            if module.startswith("panel."):
                key = report_key_for_widget(module.removeprefix("panel."))
            else:
                key = module
            data[key] = markdown
        return data

    def search(self, query: str, limit: int = 50) -> list[dict]:
        if self._store is None:
            return []
        return self._store.search(query, limit=limit)

    def case_summary(self) -> dict:
        if self.current_case_path is None:
            return {}
        summary = {
            "name": self.current_case_name,
            "path": str(self.current_case_path),
            "manifest": dict(self.manifest),
        }
        if self._store is not None:
            try:
                summary["stats"] = self._store.stats()
            except Exception:
                summary["stats"] = {}
        return summary

    # -------------------------------------------------------------------- menu

    def _update_menu_title(self):
        if self._menu is None:
            return
        self._menu.setTitle(self.current_case_name or "SkyFall")

    def _rebuild_recent_menu(self) -> None:
        if self._menu is None or not hasattr(self._menu, "addMenu"):
            return
        if self._recent_menu is not None:
            self._menu.removeAction(self._recent_menu.menuAction())
            self._recent_menu.deleteLater()
            self._recent_menu = None
        cases = case_registry.list_cases(limit=10)
        if not cases:
            return
        menu = QMenu("Recent cases", self._menu)
        for entry in cases:
            path = Path(str(entry.get("path") or "")).expanduser()
            if not path.is_dir():
                continue
            label = str(entry.get("name") or path.name)
            action = menu.addAction(label)
            action.setToolTip(str(path))
            action.triggered.connect(
                lambda _checked=False, p=path: self.open_case_at(p, initialize=True)
            )
        if menu.actions():
            self._menu.addMenu(menu)
            self._recent_menu = menu
