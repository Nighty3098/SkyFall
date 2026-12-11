"""Case manifests and the global case registry.

This module is intentionally free of Qt imports so the MCP server and the GUI
can share exactly the same on-disk contract.  A case is a directory that
contains a ``case.json`` manifest; the registry at ``~/.skyfall/cases.json``
keeps the list of known cases and the one that is currently open.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import uuid
import zipfile
from contextlib import contextmanager
from datetime import UTC, datetime
from errno import EACCES, EDEADLK
from pathlib import Path

MANIFEST_NAME = "case.json"
REGISTRY_VERSION = 1
CASE_SCHEMA_VERSION = 1
CASE_ROOT_NAME = ".skyfall"
DEFAULT_CASE_DIR = "cases"
LEGACY_CASE_DIR = "data"


class ManifestCorruptError(ValueError):
    """Raised when an existing case manifest cannot be read safely."""


@contextmanager
def _registry_lock():
    lock_path = config_dir() / "cases.json.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    locked = False
    try:
        if os.name == "nt":
            import msvcrt

            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            while True:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in {EACCES, EDEADLK}:
                        raise
                    time.sleep(0.05)
            locked = True
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
            locked = True
        yield
    finally:
        try:
            if locked:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def config_dir() -> Path:
    return Path.home() / CASE_ROOT_NAME


def registry_path() -> Path:
    return config_dir() / "cases.json"


def default_case_root() -> Path:
    """Directory where new cases are created (``~/.skyfall/cases``)."""
    return (config_dir() / DEFAULT_CASE_DIR).resolve()


def legacy_case_root() -> Path:
    """Old default case directory, kept readable for existing installations."""
    return (config_dir() / LEGACY_CASE_DIR).resolve()


def manifest_path(case_dir: Path) -> Path:
    return Path(case_dir) / MANIFEST_NAME


def _atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_write_text(path: Path, text: str) -> None:
    _atomic_write(path, text)


def atomic_write_json(path: Path, data: dict) -> None:
    _atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return default


def normalize_case_dir(case_dir: str | Path) -> Path:
    return Path(case_dir).expanduser().resolve()


def default_manifest(case_dir: str | Path, name: str | None = None) -> dict:
    path = normalize_case_dir(case_dir)
    return {
        "id": uuid.uuid4().hex,
        "name": (name or path.name or "case").strip() or "case",
        "created_at": utc_now(),
        "description": "",
        "tags": [],
        "schema_version": CASE_SCHEMA_VERSION,
    }


def read_manifest(case_dir: str | Path) -> dict | None:
    data = _read_json(manifest_path(normalize_case_dir(case_dir)), None)
    if not isinstance(data, dict):
        return None
    if not str(data.get("id") or "").strip():
        return None
    data.setdefault("name", Path(case_dir).name)
    data.setdefault("schema_version", CASE_SCHEMA_VERSION)
    data.setdefault("created_at", utc_now())
    data.setdefault("description", "")
    data.setdefault("tags", [])
    return data


def ensure_manifest(
    case_dir: str | Path,
    name: str | None = None,
    *,
    recover_corrupt: bool = False,
) -> tuple[dict, bool]:
    """Return ``(manifest, created)`` for a case directory."""
    path = normalize_case_dir(case_dir)
    path.mkdir(parents=True, exist_ok=True)
    manifest_file = manifest_path(path)
    manifest = read_manifest(path)
    if manifest is not None:
        return manifest, False
    if manifest_file.exists():
        if not recover_corrupt:
            raise ManifestCorruptError(
                f"Existing case manifest is invalid: {manifest_file}"
            )
        backup = manifest_file.with_name(
            f"{manifest_file.name}.{datetime.now().strftime('%Y%m%d-%H%M%S')}.corrupt.bak"
        )
        suffix = 1
        while backup.exists():
            backup = manifest_file.with_name(
                f"{manifest_file.name}.{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                f".{suffix}.corrupt.bak"
            )
            suffix += 1
        shutil.copy2(manifest_file, backup)
    manifest = default_manifest(path, name)
    atomic_write_json(manifest_file, manifest)
    return manifest, True


def write_manifest(case_dir: str | Path, manifest: dict) -> None:
    atomic_write_json(manifest_path(normalize_case_dir(case_dir)), manifest)


def load_registry() -> dict:
    data = _read_json(registry_path(), None)
    if not isinstance(data, dict):
        return {"version": REGISTRY_VERSION, "cases": [], "current": None}
    cases = data.get("cases")
    if not isinstance(cases, list):
        cases = []
    cleaned = []
    for entry in cases:
        if not isinstance(entry, dict):
            continue
        path = str(entry.get("path") or "").strip()
        if not path:
            continue
        cleaned.append(
            {
                "id": str(entry.get("id") or ""),
                "name": str(entry.get("name") or Path(path).name),
                "path": str(Path(path).expanduser()),
                "created_at": str(entry.get("created_at") or ""),
                "last_opened": str(entry.get("last_opened") or ""),
            }
        )
    current = data.get("current")
    if current is not None:
        current = str(Path(str(current)).expanduser())
    return {"version": REGISTRY_VERSION, "cases": cleaned, "current": current}


def save_registry(data: dict) -> None:
    with _registry_lock():
        _save_registry_unlocked(data)


def _save_registry_unlocked(data: dict) -> None:
    payload = {
        "version": REGISTRY_VERSION,
        "cases": list(data.get("cases") or []),
        "current": data.get("current"),
    }
    atomic_write_json(registry_path(), payload)


def _find_entry(data: dict, path: Path) -> dict | None:
    target = str(path)
    for entry in data.get("cases") or []:
        if str(Path(entry.get("path") or "").expanduser()) == target:
            return entry
    return None


def register_case(case_dir: str | Path, *, make_current: bool = True) -> dict:
    path = normalize_case_dir(case_dir)
    manifest, _ = ensure_manifest(path)
    with _registry_lock():
        data = load_registry()
        entry = _find_entry(data, path)
        if entry is None:
            entry = {
                "id": str(manifest.get("id") or ""),
                "name": str(manifest.get("name") or path.name),
                "path": str(path),
                "created_at": str(manifest.get("created_at") or utc_now()),
                "last_opened": utc_now(),
            }
            data.setdefault("cases", []).append(entry)
        else:
            entry["id"] = str(manifest.get("id") or entry.get("id") or "")
            entry["name"] = str(manifest.get("name") or entry.get("name") or path.name)
            entry["last_opened"] = utc_now()
        if make_current:
            data["current"] = str(path)
        _save_registry_unlocked(data)
    return entry


def set_current_case(case_dir: str | Path | None) -> None:
    with _registry_lock():
        data = load_registry()
        if case_dir is None:
            data["current"] = None
        else:
            data["current"] = str(normalize_case_dir(case_dir))
        _save_registry_unlocked(data)


def get_current_case() -> dict | None:
    """Return the registry entry for the current case, if it still exists."""
    data = load_registry()
    current = data.get("current")
    if not current:
        return None
    path = Path(str(current)).expanduser()
    entry = _find_entry(data, path)
    manifest = read_manifest(path) if path.is_dir() else None
    if manifest is None:
        return None
    result = dict(entry or {})
    result.update(
        {
            "path": str(path),
            "name": str(manifest.get("name") or path.name),
            "id": str(manifest.get("id") or result.get("id") or ""),
            "manifest": manifest,
        }
    )
    return result


def list_cases(*, limit: int | None = None) -> list[dict]:
    data = load_registry()
    cases = []
    for entry in data.get("cases") or []:
        path = Path(entry.get("path") or "").expanduser()
        if not path.is_dir():
            continue
        manifest = read_manifest(path)
        merged = dict(entry)
        merged["exists"] = True
        merged["manifest"] = manifest or {}
        cases.append(merged)
    cases.sort(
        key=lambda item: str(item.get("last_opened") or item.get("created_at") or ""),
        reverse=True,
    )
    if limit is not None:
        return cases[: max(0, int(limit))]
    return cases


def _validate_case_name(name: str) -> str:
    from pathlib import PureWindowsPath

    name = str(name or "").strip()
    if (
        not name
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
        or PureWindowsPath(name).drive
    ):
        raise ValueError("Invalid case name")
    return name


def resolve_case(name_or_path: str | Path) -> Path:
    """Resolve a registered case, a name under ``~/.skyfall/cases`` or legacy data."""
    raw = str(name_or_path or "").strip()
    if not raw:
        raise ValueError("Case name is required")

    data = load_registry()
    registered = []
    for entry in data.get("cases") or []:
        path = Path(entry.get("path") or "").expanduser()
        if path.is_dir():
            registered.append((entry, path.resolve()))

    id_matches = [
        path for entry, path in registered if raw == str(entry.get("id") or "")
    ]
    if len(id_matches) > 1:
        raise ValueError("Case ID is ambiguous; use its registered absolute path")
    if id_matches:
        return id_matches[0]

    name_matches = [
        path for entry, path in registered if raw == str(entry.get("name") or "")
    ]
    if len(name_matches) > 1:
        choices = ", ".join(sorted(str(path) for path in name_matches))
        raise ValueError(f"Case name is ambiguous; use its ID or path: {choices}")
    if name_matches:
        return name_matches[0]

    raw_path = Path(raw).expanduser()
    if raw_path.is_absolute():
        target = raw_path.resolve()
        for _, path in registered:
            if target == path:
                return path
        raise ValueError("Absolute paths are only allowed for registered cases")

    name = _validate_case_name(raw)
    for root in (default_case_root(), legacy_case_root()):
        try:
            path = (root / name).resolve(strict=True)
        except OSError:
            continue
        if not path.is_relative_to(root) or path.is_symlink():
            raise ValueError("Invalid case name")
        if path.is_dir():
            return path
    raise FileNotFoundError(f"Case '{name}' not found")


def is_case_directory(case_dir: str | Path) -> bool:
    path = Path(case_dir).expanduser()
    if not path.is_dir() or path.is_symlink():
        return False
    if read_manifest(path) is not None or (path / "graph" / "graph.json").is_file():
        return True
    legacy_categories = ("domains", "email", "reports", "telegram")
    return sum((path / category).is_dir() for category in legacy_categories) >= 2


def export_case(case_dir: str | Path, destination: str | Path | None = None) -> Path:
    """Write a portable zip of a case and return its path."""
    path = normalize_case_dir(case_dir)
    if read_manifest(path) is None:
        raise ValueError("Not a SkyFall case (case.json is missing)")
    if destination is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        destination = path.parent / f"{path.name}-{stamp}.zip"
    destination = Path(destination).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)

    from src.case_store import CaseStore

    with tempfile.TemporaryDirectory() as temp_dir:
        database_snapshot = Path(temp_dir) / "case.db"
        with CaseStore(path) as store:
            store.backup_to(database_snapshot)

        fd, archive_temp = tempfile.mkstemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
        )
        os.close(fd)
        archive_temp = Path(archive_temp)
        try:
            with zipfile.ZipFile(archive_temp, "w", zipfile.ZIP_DEFLATED) as archive:
                for item in sorted(path.rglob("*")):
                    if not item.is_file() or item.is_symlink():
                        continue
                    if (
                        item.name in {"case.db", "case.db-wal", "case.db-shm"}
                        or item == destination
                        or item == archive_temp
                    ):
                        continue
                    archive.write(item, item.relative_to(path).as_posix())
                archive.write(database_snapshot, "case.db")
            os.replace(archive_temp, destination)
        except Exception:
            try:
                archive_temp.unlink()
            except OSError:
                pass
            raise
    return destination
