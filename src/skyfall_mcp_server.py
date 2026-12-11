import argparse
import asyncio
import hmac
import json
import os
import stat
import sys
import uuid
from datetime import datetime
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace

import anyio.to_thread

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP

from src import case_registry
from src.case_store import CaseStore
from src.modules.registry import CASE_CATEGORIES as _CASE_CATEGORIES
from src.security import (
    SENSITIVE_KEYS,
    TOKEN_ENV,
    decrypt_settings,
    encrypt_settings,
    get_or_create_token,
    restrict_file,
)

CONFIG_DIR = Path.home() / ".skyfall"
CONFIG_FILE = CONFIG_DIR / "settings.json"


def _load_settings() -> dict:
    if CONFIG_FILE.exists():
        try:
            return decrypt_settings(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except Exception:
            return {}
    return {}


_settings = _load_settings()

_SETTINGS_DEFAULTS = {
    "path_to_storage": "",
    "tg_api_key": "",
    "telegram_api_hash": "",
    "telegram_phone": "",
    "intelligent_x_api_key": "",
    "hibp_api_key": "",
    "virustotal_api_key": "",
    "google_safe_api_key": "",
    "ipinfo_api_key": "",
    "github_token": "",
    "shodan_api_key": "",
    "numverify_api_key": "",
    "abstractapi_api_key": "",
    "trongrid_api_key": "",
    "etherscan_api_key": "",
    "bscscan_api_key": "",
    "tonapi_api_key": "",
    "helius_api_key": "",
    "abuseipdb_api_key": "",
    "greynoise_api_key": "",
    "whoisfreaks_api_key": "",
    "ipgeolocation_api_key": "",
    "ip2locationio_api_key": "",
    "leakcheck_api_key": "",
    "dehashed_email": "",
    "dehashed_api_key": "",
    "firms_map_key": "",
    "custom_db_wigle": "",
    "reddit_client_id": "",
    "reddit_client_secret": "",
    "light_theme": False,
    "font_size_pt": 10,
    # "frameless_window": True,  # removed: windows are always frameless
    "window_blur": True,
    "use_system_proxy": False,
    "telegram_use_proxy": False,
    "ollama_model": "hf.co/OBLITERATUS/Gemma-4-12B-OBLITERATED:Q8_0",
    "mcp_investigation_root": "",
    "trusted_proxies": [],
}

_SETTINGS_KEYS = frozenset(_SETTINGS_DEFAULTS)


_MCP_TOKEN = os.environ.get(TOKEN_ENV) or get_or_create_token()


class _StaticTokenVerifier:
    """Accept a single pre-shared bearer token (local, non-OAuth deployment)."""

    def __init__(self, token: str, resource_server_url: str | None = None):
        self._token = token
        self._resource_server_url = resource_server_url

    def set_resource_server_url(self, url: str) -> None:
        self._resource_server_url = url

    async def verify_token(self, token: str) -> AccessToken | None:
        if self._token and hmac.compare_digest(self._token, token):
            return AccessToken(
                token=token,
                client_id="skyfall-local",
                scopes=[],
                resource=self._resource_server_url,
            )
        return None


def _resource_server_url(host: str = "127.0.0.1", port: int = 9877) -> str:
    return f"http://{host}:{port}"


def _auth_settings(host: str = "127.0.0.1", port: int = 9877) -> AuthSettings:
    url = _resource_server_url(host, port)
    return AuthSettings(
        issuer_url=url,
        resource_server_url=url,
        validate_token_resource=True,
    )


class _OllamaClient:
    def __init__(self, base_url: str = "http://127.0.0.1:11434"):
        self.base_url = base_url
        self._model = _settings.get(
            "ollama_model",
            "hf.co/OBLITERATUS/Gemma-4-12B-OBLITERATED:Q8_0",
        )

    def _request(self, method: str, path: str, **kwargs) -> dict:
        import httpx

        with httpx.Client(base_url=self.base_url, timeout=120) as client:
            resp = client.request(method, path, **kwargs)
            resp.raise_for_status()
            return resp.json()

    def _generate(self, prompt: str) -> str:
        import httpx

        logger.debug(f"Prompt length: {len(prompt)} chars, model: {self._model}")
        with httpx.Client(base_url=self.base_url, timeout=600) as client:
            resp = client.post(
                "/api/generate",
                json={
                    "model": self._model,
                    "prompt": prompt,
                    "stream": False,
                    "think": False,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            if "error" in data:
                return f"Error from Ollama: {data['error']}"
            return data.get("response", "")

    def set_model(self, model: str) -> str:
        self._model = model
        return f"Model set to: {self._model}"

    def get_model(self) -> str:
        return self._model

    def list_models(self) -> list[dict]:
        data = self._request("GET", "/api/tags")
        return data.get("models", [])

    def set_base_url(self, url: str) -> str:
        self.base_url = url
        return f"Ollama base URL set to: {self.base_url}"


_ollama = _OllamaClient()

_token_verifier = _StaticTokenVerifier(_MCP_TOKEN, _resource_server_url())

mcp = FastMCP(
    "SkyFall MCP Server",
    host="127.0.0.1",
    port=9877,
    auth=_auth_settings(),
    token_verifier=_token_verifier,
    instructions="""
MCP server for the SkyFall OSINT toolkit. Provides tools to:
- Analyze domains (DNS, WHOIS, WHOIS history + reverse WHOIS via WhoisFreaks,
  SSL, NMAP, WAF, malware, subdomains+brute, threat intel via
  AbuseIPDB/GreyNoise/ThreatFox/URLHaus, JS secrets scan)
- Search usernames across 3300+ sites (Sherlock + Maigret merged view)
- Look up usernames on Bluesky, Mastodon and Instagram
- Reconstruct Reddit activity from public archives (Arctic Shift, PullPush)
- Search emails via IntelX and HIBP, and find accounts registered to an email
- Search leaks and infostealer logs (Hudson Rock, LeakCheck, HIBP, Dehashed)
- Geo analysis: sun/shadow geometry, shadow geolocation, NASA FIRMS fires,
  GDACS disaster alerts
- Web archives: Wayback Machine (check, list, save) and archive.today
- Analyze phone numbers
- GitHub OSINT (users, repos, commits, secrets)
- Blockchain transaction search across 10+ chains
- MAC/BSSID geolocation
- File analysis and steganography
- Dorking with 7974 Google dorks
- Interactive graph building (nodes and edges)
- Generate AI OSINT reports via Ollama

Data tools return JSON strings. Report generation returns plain text markdown.
Graph tools require a running SkyFall GUI. Without GUI they return descriptive errors.

GRAPH BUILDING RULES (investigation graph tools):
- Model each distinct OSINT artefact as a typed node. Put the bare identifier in
  the title ("example.com", "@alice", "1.2.3.4"); put short, sourced notes in
  content. Do not stuff relationships into the title.
- Entity types: Person, Domain, IP, Email, Phone, MAC, Username, Crypto,
  Organization, Passport, Photo, Geolocation, URL, ASN, Netblock, Port, Service,
  Certificate, Hash, SocialMedia, Device, Event, Document, Vehicle, Malware,
  Nameserver, Phrase, Custom. Common synonyms are mapped automatically
  (handle->Username, wallet->Crypto, location->Geolocation, cidr->Netblock, ...).
- Titles are canonical. add_node deduplicates by (entity_type, title) and merges
  content, so call it freely to enrich a node instead of creating duplicates.
  Set allow_duplicate=true only when two distinct entities share a title.
- Always connect new nodes to their context: pass anchor_id to add_node (or
  anchor to a ref inside graph_build) so the node is placed next to its parent.
- Prefer skyfall_graph_build for anything bigger than a couple of nodes: one call
  creates and positions everything and returns a ref->node_id map.
- Relationship vocabulary: owns, registered_at, resolved_to, member_of,
  located_at, communicates_with, associated_with, works_at, created_by, attends,
  hosted_by, linked_to, related_to, archived_at, subdomain_of, contains,
  has_port, runs, serves, secured_by, issued_by, issued_to, signed_by,
  registered_by, aliases, mentions, participates_in, assigned_to, delegated_to,
  redirects_to. Use associated_with when the link is uncertain. Common aliases
  are normalised for you.
- Duplicate edges are merged and self-loops are rejected.
- Call skyfall_graph_summary before editing an existing graph, and
  skyfall_graph_layout afterwards if you want a different arrangement.
""",
)


def _extract_json(obj: str | dict | list, error_msg: str = "No data") -> str:
    try:
        if isinstance(obj, str):
            parsed = json.loads(obj)
        else:
            parsed = obj
        return json.dumps(parsed, ensure_ascii=False, default=str, indent=2)
    except (json.JSONDecodeError, TypeError):
        return json.dumps({"raw": str(obj)}, ensure_ascii=False)


def _resolve_investigation_file(filepath: str) -> Path:
    """Resolve a regular file beneath the configured MCP investigation root."""
    configured_root = os.environ.get("SKYFALL_MCP_INVESTIGATION_ROOT") or _settings.get(
        "mcp_investigation_root"
    )
    if not configured_root:
        raise RuntimeError(
            "File analysis is disabled: configure "
            "SKYFALL_MCP_INVESTIGATION_ROOT or mcp_investigation_root."
        )

    root = Path(configured_root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(
            "The configured investigation root is not a directory."
        )

    requested_path = Path(filepath).expanduser()
    if not requested_path.is_absolute():
        requested_path = root / requested_path
    resolved_path = requested_path.resolve(strict=True)
    if not resolved_path.is_relative_to(root):
        raise PermissionError("The requested file is outside the investigation root.")
    if not stat.S_ISREG(resolved_path.stat().st_mode):
        raise ValueError("The requested path is not a regular file.")
    return resolved_path


def _try_get_qt_app() -> tuple:
    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is None:
            return None, None
        from src.libs.graph_lib import GraphWidget, NodeItem

        for widget in app.allWidgets():
            if isinstance(widget, GraphWidget):
                return widget, NodeItem
        return None, None
    except Exception:
        return None, None


def _graph_not_available() -> str:
    return json.dumps(
        {
            "error": "Graph requires a running SkyFall GUI (PySide6 QApplication)",
        },
        ensure_ascii=False,
    )


def _graph_bridge():
    try:
        from src.graph_bridge import GraphBridgeClient

        return GraphBridgeClient()
    except Exception:
        return None


def _graph_bridge_available() -> bool:
    try:
        import socket

        from src.graph_bridge import GRAPH_BRIDGE_HOST, GRAPH_BRIDGE_PORT

        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(1)
            s.connect((GRAPH_BRIDGE_HOST, GRAPH_BRIDGE_PORT))
            return True
        except Exception:
            return False
        finally:
            s.close()
    except Exception:
        return False


async def _graph_bridge_send(bridge, method: str, *args, **kwargs) -> str:
    """Run a bridge method in a thread to avoid blocking the event loop."""
    func = getattr(bridge, method)
    result = await anyio.to_thread.run_sync(lambda: func(*args, **kwargs))
    return _extract_json(result)


def _graph_not_available_bridge() -> str:
    return json.dumps(
        {
            "error": "Graph bridge not available. "
            "Start SkyFall GUI and click 'Start MCP Server' in SETTINGS.",
        },
        ensure_ascii=False,
    )


async def _graph_bridge_call(bridge, method: str, *args, **kwargs) -> dict:
    """Run a bridge method in a thread and return its parsed result."""
    func = getattr(bridge, method)
    result = await anyio.to_thread.run_sync(lambda: func(*args, **kwargs))
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return {"raw": result}
        return parsed if isinstance(parsed, dict) else {"result": parsed}
    return result if isinstance(result, dict) else {"result": result}


def _clamp_int(value: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = low
    return max(low, min(high, number))


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in str(value or "").split(",") if part.strip()]


def _first_proxy_from_file() -> str | None:
    path = Path.home() / ".skyfall" / "proxies.txt"
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    except OSError:
        return None
    return None


def _default_proxy() -> str | None:
    if _settings.get("use_system_proxy") or _settings.get("telegram_use_proxy"):
        try:
            from src.modules.system_proxy import get_system_proxy

            proxy = get_system_proxy()
            if proxy:
                return proxy
        except Exception:
            pass
    return _first_proxy_from_file()


def _redact_proxy(line: str) -> str:
    import re

    return re.sub(r"(://[^:/@\s]+:)[^@\s]+@", r"\1***@", str(line))


def _build_domain_analyzer():
    from src.modules.domain_analyzer import DomainAnalyzer

    s = _settings
    return DomainAnalyzer(
        virustotal_api_key=s.get("virustotal_api_key", ""),
        google_safe_api_key=s.get("google_safe_api_key", ""),
        ipinfo_api_key=s.get("ipinfo_api_key", ""),
        abuseipdb_api_key=s.get("abuseipdb_api_key", ""),
        greynoise_api_key=s.get("greynoise_api_key", ""),
        whoisfreaks_api_key=s.get("whoisfreaks_api_key", ""),
        ipgeolocation_api_key=s.get("ipgeolocation_api_key", ""),
        ip2locationio_api_key=s.get("ip2locationio_api_key", ""),
    )


def _make_shodan(proxy: str = ""):
    from src.modules.shodan_search import ShodanSearch

    return ShodanSearch(
        str(_settings.get("shodan_api_key", "") or ""),
        str(proxy or "").strip() or None,
    )


def _make_wifi_map():
    from src.modules.wifi_map import WifiMap

    return WifiMap()


def _tg_credentials() -> tuple[str, str]:
    return (
        str(_settings.get("tg_api_key", "") or ""),
        str(_settings.get("telegram_api_hash", "") or ""),
    )


def _make_tg_osint(log_callback):
    from src.modules.tg_osint import TgOSINT

    api_id, api_hash = _tg_credentials()
    proxy = _default_proxy()
    session_path = Path.home() / ".skyfall" / "data"
    current = case_registry.get_current_case()
    data_path = Path(str(current["path"])) / "telegram" if current else session_path
    data_path.mkdir(parents=True, exist_ok=True)
    return TgOSINT(
        {
            "api_id": api_id,
            "api_hash": api_hash,
            "path": str(data_path),
            "session_path": str(session_path),
            "use_proxy": bool(proxy),
            "proxy_list": proxy or "",
        },
        log_callback=log_callback,
    )


def _resolve_tg_db(db_path: str) -> str:
    path = Path(str(db_path or "")).expanduser()
    if not str(path):
        raise ValueError("Telegram database path is required")
    if path.is_dir():
        path = path / "SkyFall_TG.db"
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError("Telegram database path is not a regular file")
    return str(path)


def _case_root() -> Path:
    return case_registry.default_case_root()


def _legacy_case_root() -> Path:
    return case_registry.legacy_case_root()


def _case_roots() -> tuple[Path, ...]:
    return (_case_root(), _legacy_case_root())


def _validate_case_name(name: str) -> str:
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


def _case_dir(name: str, *, must_exist: bool = False) -> Path:
    name = _validate_case_name(name)
    roots = _case_roots() if must_exist else (_case_root(),)
    for root in roots:
        try:
            path = (root / name).resolve(strict=must_exist)
        except OSError:
            continue
        if path.is_relative_to(root) and (not must_exist or path.is_dir()):
            return path
    if must_exist:
        raise FileNotFoundError(f"Case '{name}' not found")
    raise ValueError("Invalid case name")


def _mask_settings(data: dict, mask: bool = True) -> dict:
    safe = {}
    for key, val in data.items():
        if mask and (
            key in SENSITIVE_KEYS
            or "api" in key.lower()
            or "token" in key.lower()
            or "key" in key.lower()
        ):
            safe[key] = (
                val[:8] + "..."
                if isinstance(val, str) and val and len(val) > 8
                else ("set" if val else "not set")
            )
        else:
            safe[key] = val
    return safe


def _save_settings_file(updates: dict) -> dict:
    import tempfile

    existing = {}
    if CONFIG_FILE.exists():
        try:
            existing = decrypt_settings(
                json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            )
        except Exception:
            existing = {}
    existing.update(updates)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = encrypt_settings(existing)
    fd, temporary = tempfile.mkstemp(
        dir=CONFIG_DIR, prefix=f".{CONFIG_FILE.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, CONFIG_FILE)
        restrict_file(CONFIG_FILE)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    _settings.update(updates)
    return existing


_IP_LOGGER = None


def _get_ip_logger():
    global _IP_LOGGER
    if _IP_LOGGER is None:
        from src.modules.ip_logger import IpLogger

        trusted = _settings.get("trusted_proxies") or []
        if isinstance(trusted, str):
            trusted = _split_csv(trusted)
        _IP_LOGGER = IpLogger(
            api_key=str(_settings.get("ip2locationio_api_key", "") or ""),
            trusted_proxies=list(trusted),
        )
    return _IP_LOGGER


def _ip_logger_view() -> dict:
    engine = _get_ip_logger()
    template = engine.current_template
    return {
        "running": engine.is_running,
        "port": engine.port,
        "public_ip": engine.public_ip,
        "urls": engine.urls(),
        "template": template.label if template is not None else "",
        "hits": len(engine.hits),
    }


_TRANSFORM_MODULES = None


def _get_transform_modules() -> dict:
    global _TRANSFORM_MODULES
    if _TRANSFORM_MODULES is not None:
        return _TRANSFORM_MODULES

    from src.modules.archive_search import ArchiveSearch
    from src.modules.blockchain_search import BlockchainSearch
    from src.modules.dorks_search_engine import DorksSearchEngine
    from src.modules.email_accounts import EmailAccounts
    from src.modules.email_header_analyzer import EmailHeaderAnalyzer
    from src.modules.file_analyzer import FileAnalyzer
    from src.modules.geo_analysis import GeoAnalysis
    from src.modules.github_search import GitHubSearch
    from src.modules.leak_search import LeakSearch
    from src.modules.mac import MacTools
    from src.modules.maigret_search import MaigretSearch
    from src.modules.mail_search_engine import MailSearchEngine
    from src.modules.phone_search import PhoneSearch
    from src.modules.reddit_osint import RedditOsint
    from src.modules.search4faces import Search4Faces
    from src.modules.social_search import SocialSearch
    from src.modules.steganography import SteganographyAnalyzer
    from src.modules.tg_analyzer import TgAnalyzer
    from src.modules.username_search import UsernameSearch

    s = _settings
    settings_obj = SimpleNamespace(
        **{key: s.get(key, default) for key, default in _SETTINGS_DEFAULTS.items()}
    )
    domain_analyzer = _build_domain_analyzer()
    shodan = _make_shodan()
    file_analyzer = FileAnalyzer(virustotal_api_key=s.get("virustotal_api_key", ""))
    geo = GeoAnalysis()
    geo.firms_key = str(s.get("firms_map_key", "") or "")
    leak = LeakSearch()
    leak.keys = {
        "leakcheck_api_key": s.get("leakcheck_api_key", ""),
        "dehashed_email": s.get("dehashed_email", ""),
        "dehashed_api_key": s.get("dehashed_api_key", ""),
        "hibp_api_key": s.get("hibp_api_key", ""),
    }
    reddit = RedditOsint(
        client_id=s.get("reddit_client_id", ""),
        client_secret=s.get("reddit_client_secret", ""),
    )
    mail = MailSearchEngine(
        s.get("intelligent_x_api_key", ""),
        s.get("hibp_api_key", ""),
    )
    blockchain = BlockchainSearch(
        {
            "trongrid_api_key": s.get("trongrid_api_key", ""),
            "etherscan_api_key": s.get("etherscan_api_key", ""),
            "bscscan_api_key": s.get("bscscan_api_key", ""),
            "tonapi_api_key": s.get("tonapi_api_key", ""),
            "helius_api_key": s.get("helius_api_key", ""),
        }
    )
    tg_osint = _make_tg_osint(lambda message: logger.debug(message))
    _TRANSFORM_MODULES = {
        "domain_analyzer": domain_analyzer,
        "username_search": UsernameSearch(),
        "maigret_search": MaigretSearch(),
        "reddit_osint": reddit,
        "phone_search": PhoneSearch(),
        "mac_location": MacTools(),
        "mail_search": mail,
        "email_accounts": EmailAccounts(),
        "social_search": SocialSearch(),
        "leak_search": leak,
        "geo_analysis": geo,
        "archive_search": ArchiveSearch(),
        "github_search": GitHubSearch(token=s.get("github_token", "")),
        "shodan_search": shodan,
        "file_analyzer": file_analyzer,
        "steg_analyzer": SteganographyAnalyzer(),
        "search4faces": Search4Faces(),
        "dorks_search_engine": DorksSearchEngine(),
        "blockchain_search": blockchain,
        "email_header_analyzer": EmailHeaderAnalyzer(
            ip2locationio_api_key=s.get("ip2locationio_api_key", "")
        ),
        "tg_analyzer": TgAnalyzer(),
        "tg_osint": tg_osint,
        "proxy": None,
        "settings": settings_obj,
    }
    return _TRANSFORM_MODULES


def _transform_registry():
    from src.transforms.builtin import build_builtin_registry
    from src.transforms.loader import PluginLoader
    from src.transforms.registry import TransformRegistry

    return TransformRegistry(build_builtin_registry(), PluginLoader())


_TG_JOBS: dict[str, dict] = {}
_TG_TASKS: dict[str, asyncio.Task] = {}


def _new_tg_job(kind: str, label: str) -> str:
    job_id = uuid.uuid4().hex[:12]
    _TG_JOBS[job_id] = {
        "id": job_id,
        "kind": kind,
        "label": label,
        "status": "running",
        "progress": 0,
        "stage": "",
        "started": datetime.now().isoformat(timespec="seconds"),
        "finished": None,
        "error": "",
        "result": None,
        "logs": [],
    }
    return job_id


def _job_view(job: dict, log_limit: int = 100) -> dict:
    view = {key: value for key, value in job.items() if key != "logs"}
    view["logs"] = job.get("logs", [])[-_clamp_int(log_limit, 1, 1000) :]
    return view


async def _run_tg_job(job_id: str, factory) -> None:
    job = _TG_JOBS[job_id]

    def log(message) -> None:
        job["logs"].append(str(message))
        if len(job["logs"]) > 2000:
            del job["logs"][:-1000]

    def progress(value) -> None:
        if isinstance(value, (tuple, list)) and value:
            job["stage"] = str(value[0])
            value = value[-1]
        try:
            job["progress"] = int(value)
        except (TypeError, ValueError):
            pass

    try:
        job["result"] = await factory(log, progress)
        job["status"] = "completed"
    except asyncio.CancelledError:
        job["status"] = "cancelled"
        raise
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = str(exc)
        log(f"Error: {exc}")
    finally:
        job["finished"] = datetime.now().isoformat(timespec="seconds")
        _TG_TASKS.pop(job_id, None)


def _start_tg_job(kind: str, label: str, factory) -> str:
    job_id = _new_tg_job(kind, label)
    task = asyncio.create_task(_run_tg_job(job_id, factory))
    _TG_TASKS[job_id] = task
    return job_id


# ── Ollama tools ──────────────────────────────────────────────────────


@mcp.tool()
def skyfall_ollama_list_models() -> str:
    """List all available models in local Ollama."""
    try:
        models = _ollama.list_models()
        return _extract_json(
            [{"name": m["name"], "size": m.get("size", 0)} for m in models]
        )
    except Exception as e:
        return _extract_json({"error": str(e)})


@mcp.tool()
def skyfall_ollama_set_model(model_name: str) -> str:
    """Set the Ollama model to use for report generation."""
    return _ollama.set_model(model_name)


@mcp.tool()
def skyfall_ollama_get_model() -> str:
    """Get the currently configured Ollama model name."""
    return json.dumps({"model": _ollama.get_model()})


@mcp.tool()
def skyfall_ollama_set_url(url: str) -> str:
    """Set the Ollama API base URL."""
    return _ollama.set_base_url(url)


# ── Domain Analyzer ───────────────────────────────────────────────────


async def _make_da():
    return _build_domain_analyzer()


@mcp.tool()
async def skyfall_domain_ip(domain: str) -> str:
    """Resolve domain to IP and get geolocation data."""
    da = await _make_da()
    result = await da.get_ip_and_location(domain)
    if isinstance(result, str):
        return result
    return _extract_json(result)


@mcp.tool()
async def skyfall_ip_domains(ip: str) -> str:
    """Find domains on an IP via PTR + Shodan InternetDB + HackerTarget."""
    da = await _make_da()
    result = await da.get_domains_on_ip(ip)
    return _extract_json(result)


@mcp.tool()
async def skyfall_domain_dns(domain: str) -> str:
    """Get DNS records (A, AAAA, MX, TXT, NS, CNAME, SOA) for a domain."""
    da = await _make_da()
    result = await da.get_dns(domain)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_whois(domain: str) -> str:
    """Get WHOIS information for a domain."""
    da = await _make_da()
    result = await da.get_whois_info(domain)
    if isinstance(result, str):
        return result
    return _extract_json(result)


@mcp.tool()
async def skyfall_domain_whois_history(domain: str, limit: int = 50) -> str:
    """Get historical WHOIS records for a domain (WhoisFreaks, 2 credits).

    Args:
        domain: Target domain (e.g. "example.com")
        limit: Max records to return, newest first (0 = all records)
    """
    da = await _make_da()
    result = await da.get_whois_history(domain, limit=limit or None)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_reverse_whois(
    email: str = "",
    company: str = "",
    owner: str = "",
    keyword: str = "",
    page: int = 1,
    mode: str = "mini",
    exact: bool = False,
) -> str:
    """Find domains registered to an email, company, owner or keyword.

    Provide exactly one of email, company, owner or keyword. Uses WhoisFreaks
    (5 credits per page). Mini mode returns 100 records/page.

    Args:
        email: Registrant email address (exact or wildcard pattern)
        company: Registrant company name
        owner: Registrant full name
        keyword: Domain-name keyword (3-63 characters)
        page: Result page (1-based)
        mode: "mini" (100 records/page) or "default" (50 records/page)
        exact: Exact match for company/owner/keyword (not email)
    """
    da = await _make_da()
    result = await da.reverse_whois(
        email=email,
        company=company,
        owner=owner,
        keyword=keyword,
        page=page,
        mode=mode,
        exact=exact,
    )
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_dns_history(
    domain: str, dns_type: str = "all", max_pages: int = 5
) -> str:
    """Get historical DNS snapshots for a domain (WhoisFreaks).

    Args:
        domain: Target domain (e.g. "example.com")
        dns_type: DNS record type filter (e.g. "all", "a", "ns", "mx")
        max_pages: Max pages to fetch (1-20); capped to limit quota/credit usage
    """
    da = await _make_da()
    result = await da.get_dns_history(domain, dns_type=dns_type, max_pages=max_pages)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_timeline(domain: str, max_pages: int = 5) -> str:
    """Build a chronological DNS+WHOIS investigation timeline for a domain.

    Combines WhoisFreaks historical DNS snapshots and WHOIS history into
    observed/reported events. Use as triage context, not a maliciousness verdict.

    Args:
        domain: Target domain (e.g. "example.com")
        max_pages: Max DNS history pages to fetch (1-20)
    """
    import asyncio

    da = await _make_da()
    whois_history, dns_history = await asyncio.gather(
        da.get_whois_history(domain),
        da.get_dns_history(domain, max_pages=max_pages),
    )
    timeline = await da.build_domain_timeline(
        dns_history=dns_history, whois_history=whois_history
    )
    result = {
        "domain": domain,
        "timeline": timeline,
        "whois_history_status": (whois_history or {}).get("status")
        if isinstance(whois_history, dict)
        else None,
        "dns_history_status": (dns_history or {}).get("status")
        if isinstance(dns_history, dict)
        else None,
    }
    return _extract_json(result)


@mcp.tool()
async def skyfall_ip_security(target: str) -> str:
    """Check IP security/anonymizer signals (IPGeolocation.io, optional key).

    Returns threat score and flags such as VPN/proxy/Tor/bot/cloud/attacker.
    Treat results as triage signals, not proof of malicious activity.

    Args:
        target: IP address or domain name (domains are resolved to an IP)
    """
    import asyncio
    import ipaddress
    import socket

    da = await _make_da()
    target = (target or "").strip()
    ip = target
    try:
        ipaddress.ip_address(target)
    except (TypeError, ValueError):
        try:
            ip = await asyncio.to_thread(socket.gethostbyname, target.split("/")[0])
        except Exception:
            ip = ""
    if not ip:
        return _extract_json(
            {
                "source": "IPGeolocation",
                "status": "ERROR",
                "note": "Could not resolve IP",
            }
        )
    result = await da.check_ip_security(ip)
    if isinstance(result, dict):
        result.setdefault("target", target)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_ssl(domain: str) -> str:
    """Get SSL/TLS certificate info for a domain."""
    da = await _make_da()
    result = await da.get_ssl_tls_info(domain)
    if isinstance(result, str):
        return result
    return _extract_json(result)


@mcp.tool()
async def skyfall_domain_headers(domain: str) -> str:
    """Get HTTP response headers for a domain."""
    da = await _make_da()
    result = await da.get_http_headers(domain)
    if isinstance(result, str):
        return result
    return _extract_json(result)


@mcp.tool()
async def skyfall_domain_web_stack(domain: str) -> str:
    """Detect web technology stack for a domain."""
    da = await _make_da()
    result = await da.analyze_web_stack(domain)
    if isinstance(result, str):
        return result
    return _extract_json(result)


@mcp.tool()
async def skyfall_domain_nmap(domain: str, ports: str = "1-1024") -> str:
    """Run NMAP port scan on a domain.

    Args:
        domain: Target domain or IP
        ports: Port range to scan (e.g. "1-1024", "80,443,8080")
    """
    da = await _make_da()
    result = await da.run_nmap_scan(domain, ports)
    if isinstance(result, (dict, list)):
        return _extract_json(result)
    return str(result)


@mcp.tool()
async def skyfall_domain_waf(domain: str) -> str:
    """Detect WAF (Web Application Firewall) for a domain."""
    da = await _make_da()
    result = await da.detect_waf(domain)
    if isinstance(result, (dict, list)):
        return _extract_json(result)
    return str(result)


@mcp.tool()
async def skyfall_domain_malware(domain: str) -> str:
    """Check domain reputation across VT, Google Safe Browsing, CRDF Labs,
    AbuseIPDB, GreyNoise, ThreatFox and URLHaus (aggregated verdict)."""
    da = await _make_da()
    result = await da.check_malware_reputation(domain)
    if isinstance(result, (dict, list)):
        return _extract_json(result)
    return str(result)


@mcp.tool()
async def skyfall_domain_subdomains(domain: str, use_brute: bool = True) -> str:
    """Discover subdomains via passive sources + DNS brute-force.

    Args:
        domain: Target domain (e.g. "example.com")
        use_brute: Also brute-force common labels via DNS (default: True)
    """
    da = await _make_da()
    result = await da.find_subdomains(domain, use_brute=use_brute)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_threat_intel(target: str) -> str:
    """One-click reputation: AbuseIPDB + GreyNoise + ThreatFox + URLHaus.

    Args:
        target: Domain or IP address
    """
    da = await _make_da()
    result = await da.check_threat_intel(target)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_js_secrets(domain: str, max_files: int = 15) -> str:
    """Scan site JavaScript for exposed API keys, secrets and endpoints.

    Args:
        domain: Target domain (e.g. "example.com")
        max_files: Max JS files to download and scan (default: 15)
    """
    da = await _make_da()
    result = await da.scan_js_secrets(domain, max_files=max_files)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_robots(domain: str) -> str:
    """Get robots.txt content for a domain."""
    da = await _make_da()
    result = await da.get_robots_txt(domain)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_security_txt(domain: str) -> str:
    """Get security.txt content for a domain."""
    da = await _make_da()
    result = await da.get_security_txt(domain)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_social_tags(domain: str) -> str:
    """Get Open Graph and Twitter social tags from a domain."""
    da = await _make_da()
    result = await da.get_social_tags(domain)
    return result if isinstance(result, str) else _extract_json(result)


@mcp.tool()
async def skyfall_domain_cookies(domain: str) -> str:
    """Get cookies set by a domain's landing page."""
    da = await _make_da()
    return _extract_json(await da.get_cookies(domain))


@mcp.tool()
async def skyfall_domain_cert_transparency(domain: str) -> str:
    """List certificates for a domain from Certificate Transparency logs."""
    da = await _make_da()
    return _extract_json(await da.get_certificate_transparency(domain))


@mcp.tool()
async def skyfall_domain_hosts(domain: str) -> str:
    """Enumerate standard hosts (www, mail, vpn, ...) for a domain."""
    da = await _make_da()
    return _extract_json(await da.get_hosts(domain))


@mcp.tool()
async def skyfall_ip_ip2location(target: str) -> str:
    """Look up an IP or host with IP2Location.io (geolocation and network)."""
    da = await _make_da()
    return _extract_json(await da.check_ip2location(target))


@mcp.tool()
async def skyfall_reverse_whois_query(
    query: str, page: int = 1, mode: str = "mini"
) -> str:
    """Run a reverse WHOIS query in ``type:value`` form (email:, company:, ...).

    Args:
        query: Reverse WHOIS query, e.g. "email:admin@example.com"
        page: Result page (1-based)
        mode: "mini" (100 records/page) or "default" (50 records/page)
    """
    da = await _make_da()
    result = await da.reverse_whois_from_query(query, page=page, mode=mode)
    return _extract_json(result)


# ── Shodan ────────────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_shodan_info() -> str:
    """Return the Shodan API plan, credits and query limits."""
    return _extract_json(await _make_shodan().info())


@mcp.tool()
async def skyfall_shodan_my_ip() -> str:
    """Return the public IP address as seen by Shodan."""
    return _extract_json(await _make_shodan().my_ip())


@mcp.tool()
async def skyfall_shodan_host(
    ip: str, history: bool = False, minify: bool = False
) -> str:
    """Look up a host in Shodan: ports, services, banners, CVEs and location.

    Args:
        ip: IP address or hostname
        history: Include historical banners
        minify: Request a compact banner set
    """
    return _extract_json(await _make_shodan().host(ip, history=history, minify=minify))


@mcp.tool()
async def skyfall_shodan_search(
    query: str,
    page: int = 1,
    limit: int | None = None,
    facets: str = "",
    minify: bool = True,
    fields: str = "",
) -> str:
    """Full-text Shodan search.

    Args:
        query: Shodan query (e.g. "apache country:DE")
        page: Result page (1-based)
        limit: Optional maximum number of matches
        facets: Comma-separated facets (e.g. "country,org")
        minify: Return compact banners (default true)
        fields: Comma-separated banner fields to keep
    """
    return _extract_json(
        await _make_shodan().search(
            query,
            page=page,
            limit=limit,
            facets=facets or None,
            minify=minify,
            fields=fields or None,
        )
    )


@mcp.tool()
async def skyfall_shodan_count(query: str, facets: str = "") -> str:
    """Count Shodan results for a query without downloading matches."""
    return _extract_json(await _make_shodan().count(query, facets=facets or None))


@mcp.tool()
async def skyfall_shodan_facets() -> str:
    """List available Shodan search facets."""
    return _extract_json(await _make_shodan().search_facets())


@mcp.tool()
async def skyfall_shodan_filters() -> str:
    """List available Shodan search filters."""
    return _extract_json(await _make_shodan().search_filters())


@mcp.tool()
async def skyfall_shodan_tokens(query: str) -> str:
    """Parse a Shodan query and show the recognised search tokens."""
    return _extract_json(await _make_shodan().search_tokens(query))


@mcp.tool()
async def skyfall_shodan_queries(
    page: int = 1, sort: str = "timestamp", order: str = "desc"
) -> str:
    """Browse the Shodan community query feed."""
    return _extract_json(
        await _make_shodan().queries(page=page, sort=sort, order=order)
    )


@mcp.tool()
async def skyfall_shodan_domain_info(
    domain: str,
    history: bool = False,
    record_type: str = "",
    page: int = 1,
) -> str:
    """Get DNS records and subdomains via the Shodan DNS API.

    Args:
        domain: Target domain
        history: Include historical DNS records
        record_type: Optional record type filter (A, MX, NS, TXT, ...)
        page: Result page (1-based)
    """
    return _extract_json(
        await _make_shodan().domain_info(
            domain,
            history=history,
            record_type=record_type or None,
            page=page,
        )
    )


@mcp.tool()
async def skyfall_shodan_honeyscore(ip: str) -> str:
    """Estimate the probability that an IP is a honeypot (0.0-1.0)."""
    return _extract_json(await _make_shodan().honeyscore(ip))


@mcp.tool()
async def skyfall_shodan_exploits(query: str, page: int = 1, facets: str = "") -> str:
    """Search the Shodan exploit database.

    Args:
        query: Exploit query (CVE, product, author, source, ...)
        page: Result page (1-based)
        facets: Optional comma-separated facets
    """
    return _extract_json(
        await _make_shodan().exploits(query, page=page, facets=facets or None)
    )


@mcp.tool()
async def skyfall_shodan_exploits_count(query: str, facets: str = "") -> str:
    """Count exploit-database results for a query."""
    return _extract_json(
        await _make_shodan().exploits_count(query, facets=facets or None)
    )


@mcp.tool()
async def skyfall_shodan_scan(ips: str, force: bool = False) -> str:
    """Request an on-demand Shodan scan for an IP or network.

    Args:
        ips: IP address or CIDR range
        force: Rescan even if the host was scanned recently
    """
    return _extract_json(await _make_shodan().scan(ips, force=force))


@mcp.tool()
async def skyfall_shodan_scan_status(scan_id: str) -> str:
    """Check the progress of an on-demand Shodan scan."""
    return _extract_json(await _make_shodan().scan_status(scan_id))


@mcp.tool()
async def skyfall_shodan_scans(page: int = 1) -> str:
    """List recent on-demand Shodan scans."""
    return _extract_json(await _make_shodan().scans(page=page))


@mcp.tool()
async def skyfall_shodan_alerts(
    alert_id: str = "", include_expired: bool = True
) -> str:
    """List Shodan alerts, or fetch one alert when ``alert_id`` is given."""
    return _extract_json(
        await _make_shodan().alerts(alert_id or None, include_expired=include_expired)
    )


@mcp.tool()
async def skyfall_shodan_create_alert(name: str, ip: str, expires: int = 0) -> str:
    """Create a Shodan network alert.

    Args:
        name: Alert name
        ip: IP address or CIDR range
        expires: Expiry in seconds (0 = never)
    """
    return _extract_json(await _make_shodan().create_alert(name, ip, expires=expires))


@mcp.tool()
async def skyfall_shodan_delete_alert(alert_id: str) -> str:
    """Delete a Shodan alert."""
    return _extract_json(await _make_shodan().delete_alert(alert_id))


@mcp.tool()
async def skyfall_shodan_edit_alert(alert_id: str, ip: str) -> str:
    """Replace the monitored IP range of a Shodan alert."""
    return _extract_json(await _make_shodan().edit_alert(alert_id, ip))


@mcp.tool()
async def skyfall_shodan_alert_triggers() -> str:
    """List available Shodan alert triggers."""
    return _extract_json(await _make_shodan().alert_triggers())


@mcp.tool()
async def skyfall_shodan_add_alert_notifier(alert_id: str, notifier_id: str) -> str:
    """Attach a notifier to a Shodan alert."""
    return _extract_json(await _make_shodan().add_alert_notifier(alert_id, notifier_id))


@mcp.tool()
async def skyfall_shodan_remove_alert_notifier(alert_id: str, notifier_id: str) -> str:
    """Detach a notifier from a Shodan alert."""
    return _extract_json(
        await _make_shodan().remove_alert_notifier(alert_id, notifier_id)
    )


@mcp.tool()
async def skyfall_shodan_catalog() -> str:
    """Return the Shodan API catalog: ports, protocols and services."""
    shodan = _make_shodan()
    ports, protocols, services = await asyncio.gather(
        shodan.ports(), shodan.protocols(), shodan.services()
    )
    return _extract_json({"ports": ports, "protocols": protocols, "services": services})


# ── Camera inventory / Wi-Fi map ──────────────────────────────────────


@mcp.tool()
async def skyfall_camera_inventory(
    query: str = "",
    limit: int = 100,
    offset: int = 0,
    refresh: bool = False,
    url: str = "",
    filepath: str = "",
) -> str:
    """Load the public camera inventory, optionally from a local JSON file.

    Args:
        query: Filter by city or country (case-insensitive)
        limit: Maximum cameras to return (1-1000)
        offset: Result offset for pagination
        refresh: Ignore the 30-minute cache and refetch from the network
        url: Alternative inventory URL (default: camlist.net)
        filepath: Read a local camera JSON file instead of the network
    """
    from src.modules.camera_inventory import (
        CACHE_PATH,
        CAMERA_API_URL,
        CameraDataError,
        fetch_cameras,
        filter_cameras,
        load_cameras,
    )

    try:
        if filepath:
            cameras = await anyio.to_thread.run_sync(load_cameras, filepath)
        else:
            if refresh:
                CACHE_PATH.unlink(missing_ok=True)
            cameras = await anyio.to_thread.run_sync(
                fetch_cameras, url or CAMERA_API_URL
            )
    except CameraDataError as exc:
        return _extract_json({"error": str(exc)})

    filtered = filter_cameras(cameras, query)
    offset = _clamp_int(offset, 0, max(0, len(filtered)))
    limit = _clamp_int(limit, 1, 1000)
    page = filtered[offset : offset + limit]
    return _extract_json(
        {
            "total": len(cameras),
            "matched": len(filtered),
            "offset": offset,
            "limit": limit,
            "cameras": [camera.__dict__ for camera in page],
        }
    )


@mcp.tool()
async def skyfall_wifi_map_search(
    query: str,
    limit: int = 100,
    with_passwords: bool = False,
    timeout: int = 20,
) -> str:
    """Search public Wi-Fi hotspots around a city, address or ``lat, lng``.

    Args:
        query: City, address or "lat, lng" pair
        limit: Maximum hotspots to return (1-1000)
        with_passwords: Resolve published passwords (default false)
        timeout: Network timeout in seconds
    """
    engine = _make_wifi_map()
    result = await engine.search_async(
        query,
        limit=_clamp_int(limit, 1, 1000),
        timeout=_clamp_int(timeout, 1, 120),
        with_passwords=with_passwords,
    )
    return _extract_json(result)


@mcp.tool()
async def skyfall_wifi_map_bbox(
    south: float,
    north: float,
    west: float,
    east: float,
    limit: int = 100,
    with_passwords: bool = False,
    timeout: int = 20,
) -> str:
    """List public Wi-Fi hotspots inside a bounding box."""
    engine = _make_wifi_map()
    result = await engine.search_bbox_async(
        (south, north, west, east),
        limit=_clamp_int(limit, 1, 1000),
        timeout=_clamp_int(timeout, 1, 120),
        with_passwords=with_passwords,
    )
    return _extract_json(result)


@mcp.tool()
async def skyfall_wifi_map_ssid(
    ssid: str,
    limit: int = 100,
    with_passwords: bool = False,
    timeout: int = 20,
) -> str:
    """Find public hotspots whose SSID contains the given text."""
    engine = _make_wifi_map()
    result = await engine.search_by_ssid_async(
        ssid,
        limit=_clamp_int(limit, 1, 1000),
        timeout=_clamp_int(timeout, 1, 120),
        with_passwords=with_passwords,
    )
    return _extract_json(result)


@mcp.tool()
async def skyfall_wifi_map_world(limit: int = 500, timeout: int = 20) -> str:
    """Return a worldwide sample of public Wi-Fi hotspots."""
    engine = _make_wifi_map()
    result = await engine.search_world_async(
        limit=_clamp_int(limit, 1, 10000),
        timeout=_clamp_int(timeout, 1, 120),
    )
    return _extract_json(result)


# ── Username Search ───────────────────────────────────────────────────


@mcp.tool()
async def skyfall_username_search(username: str, timeout: int = 60) -> str:
    """Search for a username across ~3307 sites (Sherlock-style)."""
    from src.modules.username_search import UsernameSearch

    searcher = UsernameSearch()
    results = await searcher.acheck(username, timeout=timeout)
    claimed = [r for r in results if r["status"] == UsernameSearch.Status.CLAIMED]
    return _extract_json(
        {
            "username": username,
            "total_checked": len(results),
            "claimed": len(claimed),
            "results": [
                {
                    "site": r["site"],
                    "url": r["url_user"],
                    "status": r["status"],
                    "http_status": r.get("http_status", ""),
                }
                for r in claimed
            ],
        }
    )


@mcp.tool()
async def skyfall_maigret_search(username: str) -> str:
    """Search for a username across ~510 sites via Maigret engine."""
    from src.modules.maigret_search import MaigretSearch

    ms = MaigretSearch()
    result = await ms.search_and_report(username)
    return _extract_json(result)


@mcp.tool()
async def skyfall_username_merged(username: str) -> str:
    """Cross-check a username with both engines and confirm shared matches.

    Runs the Sherlock-style engine and Maigret, matches the two result sets by
    normalised profile URL (falling back to the site name) and reports the
    accounts found by **both** engines as confirmed.
    """
    from src.modules.maigret_search import MaigretSearch
    from src.modules.username_merge import merge_sources
    from src.modules.username_search import UsernameSearch

    try:
        results = await UsernameSearch().acheck(username)
        claimed = [r for r in results if r["status"] == UsernameSearch.Status.CLAIMED]
        _, matches = await MaigretSearch().search_and_report_structured(username)
        confirmed, sherlock_only, maigret_only = merge_sources(claimed, matches)
    except Exception as e:
        return _extract_json({"error": str(e)})

    def _row(entry: dict) -> dict:
        return {
            "site": entry.get("site", ""),
            "url": entry.get("url_user", ""),
            "status": entry.get("status", ""),
        }

    return _extract_json(
        {
            "username": username,
            "confirmed_count": len(confirmed),
            "sherlock_only_count": len(sherlock_only),
            "maigret_only_count": len(maigret_only),
            "confirmed": [
                {
                    **_row(sherlock),
                    "maigret_status": maigret.get("status", ""),
                }
                for sherlock, maigret in confirmed
            ],
            "sherlock_only": [_row(r) for r in sherlock_only],
            "maigret_only": [_row(r) for r in maigret_only],
        }
    )


@mcp.tool()
async def skyfall_social_search(username: str, mastodon_instance: str = "") -> str:
    """Find a username on Bluesky and Mastodon (public APIs, no keys)."""
    from src.modules.social_search import SocialSearch

    engine = SocialSearch()
    data = await engine.search_structured(username, mastodon_instance or None)
    return _extract_json(data)


@mcp.tool()
async def skyfall_instagram_profile(username: str) -> str:
    """Look up a public Instagram profile by username (via instaloader)."""
    from src.modules.social_search import SocialSearch

    engine = SocialSearch()
    data = await engine.instagram_profile(username)
    return _extract_json(data)


@mcp.tool()
async def skyfall_bluesky_profile(handle: str) -> str:
    """Fetch a public Bluesky profile by handle (e.g. ``alice.bsky.social``)."""
    from src.modules.social_search import SocialSearch

    engine = SocialSearch()
    data = await engine.bluesky_profile(handle)
    return _extract_json(data if data is not None else {"error": "Profile not found"})


@mcp.tool()
async def skyfall_bluesky_search(query: str, limit: int = 10) -> str:
    """Search public Bluesky accounts by name or handle."""
    from src.modules.social_search import SocialSearch

    engine = SocialSearch()
    data = await engine.bluesky_search(query, limit=_clamp_int(limit, 1, 100))
    return _extract_json({"count": len(data), "accounts": data})


@mcp.tool()
async def skyfall_mastodon_lookup(username: str, instance: str = "") -> str:
    """Look up a Mastodon account on an instance (default mastodon.social).

    Args:
        username: Account name without the leading @
        instance: Mastodon host, e.g. \"mastodon.social\"
    """
    from src.modules.social_search import SocialSearch

    engine = SocialSearch(instance or "mastodon.social")
    data = await engine.mastodon_lookup(username, instance or None)
    return _extract_json(data if data is not None else {"error": "Account not found"})


@mcp.tool()
async def skyfall_mastodon_search(
    query: str, instance: str = "", limit: int = 10
) -> str:
    """Search Mastodon accounts on an instance."""
    from src.modules.social_search import SocialSearch

    engine = SocialSearch(instance or "mastodon.social")
    data = await engine.mastodon_search(
        query, instance or None, limit=_clamp_int(limit, 1, 100)
    )
    return _extract_json({"count": len(data), "accounts": data})


# ── Reddit OSINT ──────────────────────────────────────────────────────

_REDDIT_SOURCES = {
    "both": ("arctic", "pullpush"),
    "arctic": ("arctic",),
    "pullpush": ("pullpush",),
}
_REDDIT_TTL = 900
_REDDIT_CACHE: dict[tuple, tuple[float, dict, list[str]]] = {}


async def _reddit_report(
    username: str,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> tuple[dict, list[str]]:
    """Collect and analyze a Reddit account, reusing a 15-minute cache."""
    import time

    from src.modules.reddit_osint import RedditOsint

    key = (username, source, subreddit, keywords, max_pages)
    cached = _REDDIT_CACHE.get(key)
    now = time.monotonic()
    if cached and now - cached[0] < _REDDIT_TTL:
        return cached[1], cached[2]

    engine = RedditOsint(
        client_id=_settings.get("reddit_client_id", ""),
        client_secret=_settings.get("reddit_client_secret", ""),
    )
    sources = _REDDIT_SOURCES.get((source or "both").lower(), ("arctic", "pullpush"))
    report, errors = await engine.full_report(
        username,
        sources=sources,
        subreddit=subreddit or None,
        keywords=keywords or None,
        max_pages=max_pages,
    )
    _REDDIT_CACHE[key] = (now, report, errors)
    return report, errors


@mcp.tool()
async def skyfall_reddit_report(
    username: str,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """Reconstruct a Reddit account profile from public archives.

    Queries the Arctic Shift and PullPush archives for posts and comments,
    classifies items (live / removed by mods / deleted by author) and returns
    the aggregated report without the raw item list.

    Args:
        username: Reddit username (with or without ``u/``)
        source: ``both`` (default), ``arctic`` or ``pullpush``
        subreddit: optional subreddit filter
        keywords: optional full-text filter
        max_pages: page limit per archive feed (default 40)
    """
    try:
        report, errors = await _reddit_report(
            username, source, subreddit, keywords, max_pages
        )
    except Exception as e:
        return _extract_json({"error": str(e)})

    slim = {key: value for key, value in report.items() if key != "items"}
    slim["errors"] = errors
    return _extract_json(slim)


@mcp.tool()
async def skyfall_reddit_posts(
    username: str,
    limit: int = 100,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """Return the newest archived posts of a Reddit account."""
    report, errors = await _reddit_report(
        username, source, subreddit, keywords, max_pages
    )
    posts = [i for i in report.get("items", []) if i.get("kind") == "posts"]
    posts = list(reversed(posts))[:limit]
    return _extract_json(
        {
            "username": report.get("username"),
            "count": len(posts),
            "posts": posts,
            "errors": errors,
        }
    )


@mcp.tool()
async def skyfall_reddit_comments(
    username: str,
    limit: int = 100,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """Return the newest archived comments of a Reddit account."""
    report, errors = await _reddit_report(
        username, source, subreddit, keywords, max_pages
    )
    comments = [i for i in report.get("items", []) if i.get("kind") == "comments"]
    comments = list(reversed(comments))[:limit]
    return _extract_json(
        {
            "username": report.get("username"),
            "count": len(comments),
            "comments": comments,
            "errors": errors,
        }
    )


@mcp.tool()
async def skyfall_reddit_removed(
    username: str,
    limit: int = 100,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """List posts/comments removed by moderators or deleted by the author."""
    report, errors = await _reddit_report(
        username, source, subreddit, keywords, max_pages
    )
    flagged = report.get("deleted_removed_items", [])[:limit]
    return _extract_json(
        {
            "username": report.get("username"),
            "totals": report.get("totals", {}),
            "count": len(flagged),
            "items": flagged,
            "errors": errors,
        }
    )


@mcp.tool()
async def skyfall_reddit_identifiers(
    username: str,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """Extract identifiers (email, crypto, telegram, domains, mentions)."""
    report, errors = await _reddit_report(
        username, source, subreddit, keywords, max_pages
    )
    return _extract_json(
        {
            "username": report.get("username"),
            "exposure_score_0_100": report.get("score_exposure_0_100", 0),
            "identifiers": report.get("identifiers", []),
            "external_domains": report.get("external_domains", []),
            "mentioned_users": report.get("mentioned_users", []),
            "errors": errors,
        }
    )


@mcp.tool()
async def skyfall_reddit_activity(
    username: str,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """Return the activity histogram and timezone estimate of a Reddit account."""
    report, errors = await _reddit_report(
        username, source, subreddit, keywords, max_pages
    )
    return _extract_json(
        {
            "username": report.get("username"),
            "totals": report.get("totals", {}),
            "timezone_guess": report.get("timezone_guess", {}),
            "activity_by_hour_utc": report.get("activity_by_hour_utc", []),
            "activity_by_weekday": report.get("activity_by_weekday", {}),
            "activity_by_month": report.get("activity_by_month", {}),
            "errors": errors,
        }
    )


@mcp.tool()
async def skyfall_reddit_affiliations(
    username: str,
    source: str = "both",
    subreddit: str = "",
    keywords: str = "",
    max_pages: int = 40,
) -> str:
    """Return the top subreddits and mentioned technologies of a Reddit account."""
    report, errors = await _reddit_report(
        username, source, subreddit, keywords, max_pages
    )
    return _extract_json(
        {
            "username": report.get("username"),
            "top_subreddits": report.get("top_subreddits", []),
            "technologies": report.get("technologies", []),
            "errors": errors,
        }
    )


@mcp.tool()
async def skyfall_reddit_archive_search(
    keywords: str,
    kind: str = "posts",
    subreddit: str = "",
    author: str = "",
    limit: int = 50,
) -> str:
    """Full-text phrase search across the Reddit archive (Arctic Shift).

    Args:
        keywords: phrase to search for
        kind: ``posts`` (default) or ``comments``
        subreddit: optional subreddit scope
        author: optional author scope
        limit: maximum number of hits (default 50)
    """
    from src.modules.reddit_osint import RedditOsint

    engine = RedditOsint(
        client_id=_settings.get("reddit_client_id", ""),
        client_secret=_settings.get("reddit_client_secret", ""),
    )
    try:
        rows = await engine.search_archive(
            keywords=keywords,
            kind=kind,
            subreddit=subreddit or None,
            author=author or None,
            limit=limit,
        )
    except Exception as e:
        return _extract_json({"error": str(e)})
    return _extract_json(
        {"keywords": keywords, "kind": kind, "count": len(rows), "results": rows}
    )


# ── Email Search ──────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_email_intelx(email: str) -> str:
    """Search email in IntelX intelligence database."""
    from src.modules.mail_search_engine import MailSearchEngine

    s = _settings
    engine = MailSearchEngine(
        intelx_api_key=s.get("intelligent_x_api_key", ""),
        hibp_api_key=s.get("hibp_api_key", ""),
    )
    return _extract_json(await engine.get_data(email))


@mcp.tool()
async def skyfall_email_hibp(email: str) -> str:
    """Check email against Have I Been Pwned breach database."""
    from src.modules.mail_search_engine import MailSearchEngine

    s = _settings
    engine = MailSearchEngine(
        intelx_api_key=s.get("intelligent_x_api_key", ""),
        hibp_api_key=s.get("hibp_api_key", ""),
    )
    return _extract_json(await engine.check_hibp(email))


@mcp.tool()
async def skyfall_email_search(email: str) -> str:
    """Search email in all sources (IntelX + HIBP)."""
    from src.modules.mail_search_engine import MailSearchEngine

    s = _settings
    engine = MailSearchEngine(
        intelx_api_key=s.get("intelligent_x_api_key", ""),
        hibp_api_key=s.get("hibp_api_key", ""),
    )
    intelx_result = await engine.get_data(email)
    hibp_result = await engine.check_hibp(email)
    return _extract_json(
        {
            "email": email,
            "intelx": intelx_result,
            "hibp": hibp_result,
        }
    )


@mcp.tool()
async def skyfall_email_accounts(email: str) -> str:
    """Find services where an email is registered (Gravatar, Microsoft, etc.)."""
    from src.modules.email_accounts import EmailAccounts

    engine = EmailAccounts()
    results = await engine.accounts(email)
    return _extract_json({"email": email, "accounts": results})


@mcp.tool()
async def skyfall_email_header_file(filepath: str) -> str:
    """Analyze .eml file headers: Received chain, SPF/DKIM/DMARC, origin IP geo."""
    from src.modules.email_header_analyzer import EmailHeaderAnalyzer

    analyzer = EmailHeaderAnalyzer()
    return await analyzer.analyze_file(filepath)


@mcp.tool()
async def skyfall_email_header_text(headers: str) -> str:
    """Analyze pasted email headers (Received chain, auth, verdict)."""
    from src.modules.email_header_analyzer import EmailHeaderAnalyzer

    analyzer = EmailHeaderAnalyzer()
    return await analyzer.analyze_text(headers)


# ── Leaks / Infostealers ──────────────────────────────────────────────


def _leak_keys() -> dict:
    s = _settings
    return {
        "leakcheck_api_key": s.get("leakcheck_api_key", ""),
        "dehashed_email": s.get("dehashed_email", ""),
        "dehashed_api_key": s.get("dehashed_api_key", ""),
        "hibp_api_key": s.get("hibp_api_key", ""),
    }


@mcp.tool()
async def skyfall_leak_check(target: str) -> str:
    """Search leaks and infostealer logs for an email, username or domain.

    Aggregates Hudson Rock (infostealers, no key), LeakCheck, HIBP and
    Dehashed. Optional providers require API keys in SkyFall settings.
    """
    from src.modules.leak_search import LeakSearch

    engine = LeakSearch()
    data = await engine.search_all(target, _leak_keys())
    return _extract_json(data)


@mcp.tool()
async def skyfall_infostealer_search(target: str) -> str:
    """Search Hudson Rock infostealer logs for an email, username or domain."""
    from src.modules.leak_search import LeakSearch

    engine = LeakSearch()
    data = await engine.infostealer(target)
    return _extract_json(data)


@mcp.tool()
async def skyfall_leakcheck(target: str, api_key: str = "") -> str:
    """Query LeakCheck for breach records (uses the saved API key by default).

    Args:
        target: Email, username, domain or phone number
        api_key: Optional LeakCheck API key override
    """
    from src.modules.leak_search import LeakSearch

    engine = LeakSearch()
    key = api_key or str(_settings.get("leakcheck_api_key", "") or "")
    return _extract_json(await engine.leakcheck(target, key))


@mcp.tool()
async def skyfall_hibp(email: str, api_key: str = "") -> str:
    """Check Have I Been Pwned for an email address.

    Args:
        email: Email address to check
        api_key: Optional HIBP API key override
    """
    from src.modules.leak_search import LeakSearch

    engine = LeakSearch()
    key = api_key or str(_settings.get("hibp_api_key", "") or "")
    return _extract_json(await engine.hibp(email, key))


@mcp.tool()
async def skyfall_dehashed(target: str, email: str = "", api_key: str = "") -> str:
    """Query Dehashed for breach records.

    Args:
        target: Email, username, domain or other search term
        email: Optional Dehashed account email override
        api_key: Optional Dehashed API key override
    """
    from src.modules.leak_search import LeakSearch

    engine = LeakSearch()
    account = email or str(_settings.get("dehashed_email", "") or "")
    key = api_key or str(_settings.get("dehashed_api_key", "") or "")
    return _extract_json(await engine.dehashed(target, account, key))


# ── Phone Search ──────────────────────────────────────────────────────


@mcp.tool()
def skyfall_phone_parse(phone: str, default_region: str = "RU") -> str:
    """Parse and validate a phone number.

    Args:
        phone: Phone number to parse
        default_region: 2-letter ISO country code (e.g. RU, US, DE)
    """
    from src.modules.phone_search import PhoneSearch

    ps = PhoneSearch()
    parse_result = ps.parse_and_validate(phone, default_region=default_region)
    return _extract_json(parse_result)


@mcp.tool()
async def skyfall_phone_reverse_lookup(phone: str) -> str:
    """Reverse phone lookup via NumVerify and AbstractAPI."""
    from src.modules.phone_search import PhoneSearch

    s = _settings
    ps = PhoneSearch()
    result = await ps.reverse_lookup(
        phone,
        numverify_key=s.get("numverify_api_key", ""),
        abstractapi_key=s.get("abstractapi_api_key", ""),
    )
    return _extract_json(result)


@mcp.tool()
async def skyfall_phone_leak_check(phone: str) -> str:
    """Check phone number in IntelX leak database."""
    from src.modules.phone_search import PhoneSearch

    s = _settings
    ps = PhoneSearch()
    result = await ps.check_leaks(
        phone,
        intelx_key=s.get("intelligent_x_api_key", ""),
    )
    return _extract_json(result)


@mcp.tool()
async def skyfall_phone_full(phone: str, default_region: str = "RU") -> str:
    """Full phone OSINT: parse, reverse lookup, leak check."""
    from src.modules.phone_search import PhoneSearch

    s = _settings
    ps = PhoneSearch()
    parse_result = ps.parse_and_validate(phone, default_region=default_region)
    rev_result = await ps.reverse_lookup(
        phone,
        numverify_key=s.get("numverify_api_key", ""),
        abstractapi_key=s.get("abstractapi_api_key", ""),
    )
    leak_result = await ps.check_leaks(
        phone,
        intelx_key=s.get("intelligent_x_api_key", ""),
    )
    return _extract_json(
        {
            "phone": phone,
            "parse": parse_result,
            "reverse_lookup": rev_result,
            "leak_check": leak_result,
        }
    )


@mcp.tool()
async def skyfall_phone_7tel(phone: str) -> str:
    """Search phone number on 7tel.ru for caller ID reviews and reputation.

    Returns rating score, carrier info, region, line type, reviews with dates,
    and similar phone numbers. No API key required.
    """
    from src.modules.phone_search import PhoneSearch

    ps = PhoneSearch()
    return _extract_json(await ps.search_7tel(phone))


# ── GitHub OSINT ──────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_github_user(username: str) -> str:
    """Get GitHub user profile information."""
    from src.modules.github_search import GitHubSearch

    s = _settings
    gh = GitHubSearch(token=s.get("github_token", ""))
    return _extract_json(await gh.search_user(username))


@mcp.tool()
async def skyfall_github_repo_search(query: str) -> str:
    """Search GitHub repositories.

    Args:
        query: GitHub search query (e.g. "skyfall osint" or "user:nighty3098")
    """
    from src.modules.github_search import GitHubSearch

    s = _settings
    gh = GitHubSearch(token=s.get("github_token", ""))
    return _extract_json(await gh.search_repos(query))


@mcp.tool()
async def skyfall_github_commit_search(query: str) -> str:
    """Search GitHub commits for emails or keywords.

    Args:
        query: Search query (e.g. "nighty3098 email" or a domain)
    """
    from src.modules.github_search import GitHubSearch

    s = _settings
    gh = GitHubSearch(token=s.get("github_token", ""))
    return _extract_json(await gh.search_commits(query))


@mcp.tool()
async def skyfall_github_email_search(query: str) -> str:
    """Search GitHub code for emails associated with a query."""
    from src.modules.github_search import GitHubSearch

    s = _settings
    gh = GitHubSearch(token=s.get("github_token", ""))
    return _extract_json(await gh.search_emails(query))


@mcp.tool()
async def skyfall_github_secret_search(query: str) -> str:
    """Search GitHub for exposed secrets/tokens.

    Args:
        query: Search query (e.g. "nighty3098" or org name)
    """
    from src.modules.github_search import GitHubSearch

    s = _settings
    gh = GitHubSearch(token=s.get("github_token", ""))
    return _extract_json(await gh.search_secrets(query))


@mcp.tool()
async def skyfall_github_dork(query: str) -> str:
    """Search GitHub with a custom dork query."""
    from src.modules.github_search import GitHubSearch

    s = _settings
    gh = GitHubSearch(token=s.get("github_token", ""))
    return _extract_json(await gh.search_dork(query))


# ── Blockchain Search ─────────────────────────────────────────────────


@mcp.tool()
async def skyfall_blockchain_search(
    network: str,
    coin: str,
    time_from: str,
    time_to: str,
    amount: float | None = None,
    memo: str | None = None,
) -> str:
    """Search blockchain transactions by time range and optional amount/memo.

    Supported networks: tron, ton, eth, bsc, base, sol, btc, ltc, doge, bch
    Supported coins: USDT, BTC, ETH, TRX, TON, SOL, LTC, DOGE, BCH, BNB, etc.

    Args:
        network: Blockchain network name (e.g. "tron", "eth", "btc")
        coin: Coin/token symbol (e.g. "USDT", "BTC", "ETH")
        time_from: Start time (ISO format, e.g. "2025-01-01T00:00:00")
        time_to: End time (ISO format, e.g. "2025-06-01T00:00:00")
        amount: Optional exact amount to match
        memo: Optional memo text to search for
    """
    from src.modules.blockchain_search import BlockchainSearch

    s = _settings
    bs = BlockchainSearch(
        {
            "trongrid_api_key": s.get("trongrid_api_key", ""),
            "etherscan_api_key": s.get("etherscan_api_key", ""),
            "bscscan_api_key": s.get("bscscan_api_key", ""),
            "tonapi_api_key": s.get("tonapi_api_key", ""),
            "helius_api_key": s.get("helius_api_key", ""),
        }
    )
    try:
        dt_from = datetime.fromisoformat(time_from)
        dt_to = datetime.fromisoformat(time_to)
    except ValueError as e:
        return _extract_json({"error": f"Invalid date format: {e}"})

    result = await bs.search(
        network=network,
        coin=coin,
        time_from=dt_from,
        time_to=dt_to,
        amount=amount,
        memo=memo,
    )
    return result


# ── MAC / BSSID Geolocation ─────────────────────────────────────────────


@mcp.tool()
def skyfall_mac_locate(mac: str, providers: str = "all") -> str:
    """Geolocate a MAC address or BSSID using multiple providers.

    Providers: Yandex, Apple, Google, Microsoft, Mylnikov

    Args:
        mac: MAC address or BSSID (e.g. "00:11:22:33:44:55")
        providers: Comma-separated providers or "all"
    """
    from src.modules.mac import MacTools

    mac_tools = MacTools()
    provider_list = (
        None if providers == "all" else [p.strip() for p in providers.split(",")]
    )
    result = mac_tools.locate_json(mac, providers=provider_list)
    return _extract_json(result)


# ── Geo Analysis ──────────────────────────────────────────────────────


@mcp.tool()
def skyfall_mac_vendor(mac: str) -> str:
    """Look up the registered vendor for a MAC address."""
    import requests

    from src.modules.wigle_db import MAC_RE, normalize_mac

    normalized = normalize_mac(mac)
    if not MAC_RE.fullmatch(normalized):
        return _extract_json({"error": "Invalid MAC address."})

    try:
        response = requests.get(
            f"https://api.macvendors.com/{normalized}",
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning(f"MAC vendor MCP lookup failed for {normalized}: {exc}")
        return _extract_json({"error": f"MAC vendor lookup failed: {exc}"})

    vendor = response.text.strip()
    return _extract_json(
        {
            "mac": normalized,
            "vendor": vendor or None,
            "found": bool(vendor),
        }
    )


@mcp.tool()
def skyfall_wifi_database_search(
    query: str, search_by: str = "bssid", limit: int = 50
) -> str:
    """Search the user-configured WiGLE database by BSSID or SSID.

    Password fields from imported records are deliberately omitted.
    """
    from src.modules.wigle_db import WigleDb

    source = str(_settings.get("custom_db_wigle", "") or "").strip()
    if not source:
        return _extract_json(
            {"error": "Configure a WiGLE database in Settings → CUSTOM DB first."}
        )
    query = str(query or "").strip()
    if not query:
        return _extract_json({"error": "Search query must not be empty."})
    search_by = (search_by or "").strip().lower()
    if search_by not in {"bssid", "ssid"}:
        return _extract_json({"error": "search_by must be 'bssid' or 'ssid'."})

    db = WigleDb(source)
    matches = (
        db.by_bssid(query, limit=max(1, min(100, limit)))
        if search_by == "bssid"
        else db.by_ssid(query, limit=max(1, min(100, limit)))
    )
    if db.error:
        return _extract_json({"error": f"Could not load WiGLE database: {db.error}"})

    safe_fields = (
        "id",
        "ssid",
        "bssid",
        "security",
        "has_password",
        "country",
        "city",
        "lat",
        "lng",
        "last_seen",
        "source",
    )
    hotspots = [{key: hotspot.get(key) for key in safe_fields} for hotspot in matches]
    return _extract_json(
        {
            "source": "configured_wigle_db",
            "search_by": search_by,
            "query": query,
            "count": len(hotspots),
            "hotspots": hotspots,
        }
    )


@mcp.tool()
def skyfall_geo_sun_shadow(latitude: float, longitude: float) -> str:
    """Compute sun position and cast-shadow geometry for a coordinate (UTC now).

    Returns sun altitude/azimuth, shadow bearing and shadow length ratio.
    """
    from src.modules.geo_analysis import GeoAnalysis

    engine = GeoAnalysis()
    data = engine.sun_shadow(latitude, longitude, datetime.now())
    return _extract_json(data)


@mcp.tool()
def skyfall_shadow_geolocate(
    shadow_ratio: float,
    shadow_bearing: float,
    iso_time: str = "",
    step: float = 2.0,
) -> str:
    """Find candidate coordinates matching an observed shadow.

    Args:
        shadow_ratio: Shadow length / object height
        shadow_bearing: Compass direction the shadow points to (degrees)
        iso_time: Observation time (ISO 8601, UTC). Defaults to now.
        step: Grid step in degrees (smaller = slower, more precise)
    """
    from src.modules.geo_analysis import GeoAnalysis

    when = datetime.fromisoformat(iso_time) if iso_time else datetime.now()
    engine = GeoAnalysis()
    results = engine.shadow_search(shadow_ratio, shadow_bearing, when, step=step)
    return _extract_json({"count": len(results), "candidates": results})


@mcp.tool()
async def skyfall_firms_fires(
    latitude: float = 0.0,
    longitude: float = 0.0,
    day_range: int = 1,
) -> str:
    """Active fires near a coordinate from NASA FIRMS (requires MAP_KEY)."""
    from src.modules.geo_analysis import GeoAnalysis

    engine = GeoAnalysis()
    engine.firms_key = _settings.get("firms_map_key", "")
    bbox = (longitude - 2.0, latitude - 2.0, longitude + 2.0, latitude + 2.0)
    data = await engine.firms(
        _settings.get("firms_map_key", ""), bbox=bbox, day_range=day_range
    )
    return _extract_json(data)


@mcp.tool()
async def skyfall_gdacs_disasters(
    event_types: str = "EQ,TC,FL,VO,WF,DR",
    date_from: str = "",
    date_to: str = "",
) -> str:
    """Recent global disaster alerts from GDACS (no key).

    Args:
        event_types: Comma list (EQ,TC,FL,VO,WF,DR)
        date_from: Start date (YYYY-MM-DD)
        date_to: End date (YYYY-MM-DD)
    """
    from src.modules.geo_analysis import GeoAnalysis

    engine = GeoAnalysis()
    data = await engine.gdacs(event_types, date_from or None, date_to or None)
    return _extract_json(data)


@mcp.tool()
async def skyfall_geo_report(
    latitude: float,
    longitude: float,
    when: str = "",
    firms_delta: float = 2.0,
) -> str:
    """Build the full Geo Analysis report for a coordinate.

    Combines sun/shadow geometry with nearby NASA FIRMS fire detections.

    Args:
        latitude: Latitude in decimal degrees
        longitude: Longitude in decimal degrees
        when: Observation time (ISO 8601). Defaults to now (UTC).
        firms_delta: Bounding-box half-size in degrees for FIRMS (default 2.0)
    """
    from src.modules.geo_analysis import GeoAnalysis

    engine = GeoAnalysis()
    timestamp = datetime.fromisoformat(when) if when else None
    data = await engine.report(
        latitude,
        longitude,
        when=timestamp,
        firms_key=str(_settings.get("firms_map_key", "") or ""),
        firms_delta=max(0.1, min(20.0, float(firms_delta))),
    )
    return _extract_json(data)


# ── Archive / Evidence ────────────────────────────────────────────────


@mcp.tool()
async def skyfall_archive_url(url: str) -> str:
    """Check the Wayback Machine and archive.today for an archived URL."""
    from src.modules.archive_search import ArchiveSearch

    engine = ArchiveSearch()
    availability = await engine.availability(url)
    archive_today = await engine.archive_today(url)
    return _extract_json(
        {"url": url, "wayback": availability, "archive_today": archive_today}
    )


@mcp.tool()
async def skyfall_archive_snapshots(url: str, limit: int = 20) -> str:
    """List Wayback Machine snapshots (CDX) for a URL."""
    from src.modules.archive_search import ArchiveSearch

    engine = ArchiveSearch()
    return _extract_json(await engine.snapshots(url, limit))


@mcp.tool()
async def skyfall_archive_save(url: str) -> str:
    """Submit a URL to the Wayback Machine (best-effort, may take a while)."""
    from src.modules.archive_search import ArchiveSearch

    engine = ArchiveSearch()
    return _extract_json(await engine.save(url))


@mcp.tool()
async def skyfall_archive_availability(url: str, timestamp: str = "") -> str:
    """Find the closest Wayback Machine snapshot for a URL.

    Args:
        url: URL to look up
        timestamp: Optional target timestamp (YYYYMMDDhhmmss)
    """
    from src.modules.archive_search import ArchiveSearch

    engine = ArchiveSearch()
    return _extract_json(await engine.availability(url, timestamp))


@mcp.tool()
async def skyfall_archive_today(url: str) -> str:
    """Check archive.today for an archived copy of a URL."""
    from src.modules.archive_search import ArchiveSearch

    engine = ArchiveSearch()
    return _extract_json(await engine.archive_today(url))


@mcp.tool()
async def skyfall_archive_check(url: str) -> str:
    """Check both the Wayback Machine and archive.today in one call."""
    from src.modules.archive_search import ArchiveSearch

    engine = ArchiveSearch()
    return _extract_json(await engine.check(url))


# ── File Analysis ──────────────────────────────────────────────────────


@mcp.tool()
def skyfall_file_info(filepath: str) -> str:
    """Get basic file info: size, MIME type, dimensions, GPS coords."""
    from src.modules.file_analyzer import FileAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    fa = FileAnalyzer(virustotal_api_key="")
    result = fa.extract_file_info_sync(filepath)
    return _extract_json(result)


@mcp.tool()
async def skyfall_file_metadata(filepath: str) -> str:
    """Extract metadata from a file (EXIF, Hachoir)."""
    from src.modules.file_analyzer import FileAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    fa = FileAnalyzer(virustotal_api_key="")
    return await fa.get_metadata(filepath)


@mcp.tool()
async def skyfall_file_virustotal(
    filepath: str, upload_if_unknown: bool = False
) -> str:
    """Check a file hash against VirusTotal; upload only when explicitly requested."""
    from src.modules.file_analyzer import FileAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    s = _settings
    fa = FileAnalyzer(virustotal_api_key=s.get("virustotal_api_key", ""))
    result = await fa.virustotal_analyze(filepath, upload_if_unknown=upload_if_unknown)
    return (
        result
        if result
        else _extract_json(
            {"error": "VirusTotal API key not configured or file not found"}
        )
    )


@mcp.tool()
async def skyfall_file_tail_data(filepath: str) -> str:
    """Check for hidden data after EOF markers in files."""
    from src.modules.file_analyzer import FileAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    fa = FileAnalyzer(virustotal_api_key="")
    return await fa.check_tail_data(filepath)


@mcp.tool()
async def skyfall_file_strings(filepath: str, min_length: int = 6) -> str:
    """Extract ASCII strings from a file.

    Args:
        filepath: Path to the file
        min_length: Minimum string length (default: 6)
    """
    from src.modules.file_analyzer import FileAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    fa = FileAnalyzer(virustotal_api_key="")
    strings = await fa.get_strings(filepath, min_len=min_length)
    return _extract_json({"strings_found": len(strings), "strings": strings[:200]})


# ── Steganography ────────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_steganography_lsb(filepath: str) -> str:
    """Analyze LSB (Least Significant Bit) steganography in an image."""
    from src.modules.steganography import SteganographyAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    sa = SteganographyAnalyzer()
    return await sa.analyze_lsb(filepath)


@mcp.tool()
async def skyfall_steganography_spectral(filepath: str) -> str:
    """Perform spectral analysis of an image for anomalies."""
    from src.modules.steganography import SteganographyAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    sa = SteganographyAnalyzer()
    return await sa.analyze_spectral(filepath)


@mcp.tool()
async def skyfall_steganography_eoi(filepath: str) -> str:
    """Detect hidden data after EOI (End of Image) markers."""
    from src.modules.steganography import SteganographyAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    sa = SteganographyAnalyzer()
    return await sa.analyze_eoi(filepath)


@mcp.tool()
async def skyfall_steganography_tail(filepath: str) -> str:
    """Detect hidden tail data after known image format boundaries."""
    from src.modules.steganography import SteganographyAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    sa = SteganographyAnalyzer()
    return await sa.detect_tail_data(filepath)


@mcp.tool()
async def skyfall_steganography_full(filepath: str) -> str:
    """Run full steganography analysis (LSB, spectral, EOI, tail, ELA)."""
    from src.modules.steganography import SteganographyAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    sa = SteganographyAnalyzer()
    result = await sa.run_full_analysis(filepath)
    return _extract_json(result)


@mcp.tool()
async def skyfall_steganography_ela(filepath: str, quality: int = 90) -> str:
    """Run Error Level Analysis on an image inside the investigation root.

    Args:
        filepath: Path to the image
        quality: JPEG recompress quality for ELA (default: 90)
    """
    from src.modules.steganography import SteganographyAnalyzer

    filepath = str(_resolve_investigation_file(filepath))
    sa = SteganographyAnalyzer()
    return await sa.analyze_ela(filepath, quality=quality)


# ── Telegram OSINT / Analyzer / Downloader ────────────────────────────

_TG_ANALYZER_FORMATS = {
    "graphml",
    "gexf",
    "json",
    "csv-nodes",
    "csv-edges",
    "png",
    "html",
    "obsidian",
}


def _tg_formats(value: str) -> list[str]:
    requested = _split_csv(value)
    if not requested:
        return ["graphml", "png"]
    unknown = [item for item in requested if item not in _TG_ANALYZER_FORMATS]
    if unknown:
        raise ValueError(
            f"Unknown format(s): {', '.join(unknown)}. "
            f"Allowed: {', '.join(sorted(_TG_ANALYZER_FORMATS))}"
        )
    return requested


async def _tg_osint_result(method: str, *args, **kwargs) -> dict:
    logs: list[str] = []
    try:
        engine = _make_tg_osint(logs.append)
    except Exception as exc:
        return {"error": f"Telegram OSINT unavailable: {exc}"}
    try:
        result = await getattr(engine, method)(*args, **kwargs)
    except Exception as exc:
        return {"error": str(exc), "logs": logs[-100:]}
    finally:
        await engine.close()
    payload: dict = {"logs": logs[-100:]}
    if result is None:
        payload["error"] = (
            "Telegram could not resolve the value. Check API_ID/API_HASH and "
            "that an authorized .session file exists in ~/.skyfall/data."
        )
    else:
        payload["result"] = result
    return payload


@mcp.tool()
async def skyfall_telegram_id_by_username(username: str, marked: bool = False) -> str:
    """Resolve a Telegram username to its numeric user/channel ID.

    Requires API_ID/API_HASH in Settings and an authorized Telethon session.

    Args:
        username: Public username (with or without @, or a t.me link)
        marked: Return the marked peer ID (-100...) instead of the raw ID
    """
    return _extract_json(
        await _tg_osint_result("get_id_by_username", username, marked=marked)
    )


@mcp.tool()
async def skyfall_telegram_username_by_id(user_id: str) -> str:
    """Resolve a Telegram user/channel ID to its public username.

    Requires API_ID/API_HASH in Settings and an authorized Telethon session.
    """
    return _extract_json(await _tg_osint_result("get_username_by_id", user_id))


@mcp.tool()
async def skyfall_telegram_username_by_bot_token(bot_token: str) -> str:
    """Validate a Telegram bot token and return the bot's username.

    Requires API_ID/API_HASH in Settings.
    """
    return _extract_json(await _tg_osint_result("get_username_by_bot_token", bot_token))


def _tg_analyzer_params(
    db_path: str,
    channels: str,
    min_replies: int,
    include_forwarded: bool,
    include_links: bool,
    start_date: str,
    end_date: str,
    formats: str,
) -> dict:
    return {
        "db_path": db_path,
        "channels": _split_csv(channels) or None,
        "min_replies": _clamp_int(min_replies, 0, 1000),
        "include_forwarded": bool(include_forwarded),
        "include_links": bool(include_links),
        "start_date": start_date or None,
        "end_date": end_date or None,
        "formats": _tg_formats(formats),
    }


def _tg_analyzer_graph_sync(
    params: dict,
    max_nodes: int,
    log,
) -> dict:
    from src.modules.graph_io import tg_networkx_to_skyfall
    from src.modules.tg_analyzer import TgAnalyzer

    analyzer = TgAnalyzer()
    graph = analyzer.build_graph(
        db_path=params["db_path"],
        channels=params["channels"],
        min_replies=params["min_replies"],
        include_forwarded=params["include_forwarded"],
        include_links=params["include_links"],
        start_date=params["start_date"],
        end_date=params["end_date"],
        log_callback=log,
    )
    data = tg_networkx_to_skyfall(graph, max_nodes=max_nodes)
    node_types: dict[str, int] = {}
    for _, attrs in graph.nodes(data=True):
        node_type = str(attrs.get("node_type") or "unknown")
        node_types[node_type] = node_types.get(node_type, 0) + 1
    return {
        "db_path": params["db_path"],
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "node_types": node_types,
        "imported_nodes": len(data.get("nodes", [])),
        "imported_edges": len(data.get("edges", [])),
        "data": data,
    }


@mcp.tool()
async def skyfall_telegram_analyzer_channels(db_path: str) -> str:
    """List channels collected in a SkyFall Telegram database.

    Args:
        db_path: Path to SkyFall_TG.db or to the directory containing it
    """
    from src.modules.tg_analyzer import TgAnalyzer

    try:
        path = _resolve_tg_db(db_path)
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    try:
        channels = await anyio.to_thread.run_sync(
            lambda: TgAnalyzer().get_channels(path)
        )
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {"db_path": path, "count": len(channels), "channels": channels}
    )


@mcp.tool()
async def skyfall_telegram_analyzer_graph(
    db_path: str,
    channels: str = "",
    min_replies: int = 2,
    include_forwarded: bool = True,
    include_links: bool = False,
    start_date: str = "",
    end_date: str = "",
    max_nodes: int = 3000,
    include_data: bool = False,
    import_to_graph: bool = False,
) -> str:
    """Build the Telegram interaction graph and optionally import it into the GUI.

    Args:
        db_path: Path to SkyFall_TG.db or its directory
        channels: Comma-separated channel usernames (default: all)
        min_replies: Minimum replies for a discussion edge
        include_forwarded: Include forwarded-message edges
        include_links: Include extracted link/domain nodes
        start_date: Start date filter (YYYY-MM-DD)
        end_date: End date filter (YYYY-MM-DD)
        max_nodes: Cap imported nodes (1-20000, default 3000)
        include_data: Return the full SkyFall node/edge payload
        import_to_graph: Import the graph into the running GUI canvas
    """
    try:
        path = _resolve_tg_db(db_path)
        params = _tg_analyzer_params(
            path,
            channels,
            min_replies,
            include_forwarded,
            include_links,
            start_date,
            end_date,
            "graphml",
        )
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})

    logs: list[str] = []
    try:
        result = await anyio.to_thread.run_sync(
            lambda: _tg_analyzer_graph_sync(
                params,
                _clamp_int(max_nodes, 1, 20000),
                logs.append,
            )
        )
    except Exception as exc:
        return _extract_json({"error": str(exc), "logs": logs[-100:]})

    data = result.pop("data", {"nodes": [], "edges": []})
    result["logs"] = logs[-100:]
    if include_data:
        result["data"] = data
    if import_to_graph:
        if not _graph_bridge_available():
            result["import_error"] = _graph_not_available_bridge()
        else:
            bridge = _graph_bridge()
            if bridge is None:
                result["import_error"] = _graph_not_available_bridge()
            else:
                result["import"] = await _graph_bridge_call(bridge, "import_dict", data)
    return _extract_json(result)


@mcp.tool()
async def skyfall_telegram_analyzer_run(
    db_path: str,
    channels: str = "",
    min_replies: int = 2,
    include_forwarded: bool = True,
    include_links: bool = False,
    start_date: str = "",
    end_date: str = "",
    formats: str = "graphml,png",
) -> str:
    """Run the full Telegram analysis and export all requested formats.

    This call blocks until the analysis finishes; for long runs prefer
    ``skyfall_telegram_analyzer_start`` and poll the job status.

    Args:
        db_path: Path to SkyFall_TG.db or its directory
        channels: Comma-separated channel usernames (default: all)
        min_replies: Minimum replies for a discussion edge
        include_forwarded: Include forwarded-message edges
        include_links: Include extracted link/domain nodes
        start_date: Start date filter (YYYY-MM-DD)
        end_date: End date filter (YYYY-MM-DD)
        formats: Comma list: graphml, gexf, json, csv-nodes, csv-edges,
                 png, html, obsidian
    """
    from src.modules.tg_analyzer import TgAnalyzer

    try:
        path = _resolve_tg_db(db_path)
        params = _tg_analyzer_params(
            path,
            channels,
            min_replies,
            include_forwarded,
            include_links,
            start_date,
            end_date,
            formats,
        )
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})

    logs: list[str] = []
    try:
        await anyio.to_thread.run_sync(
            lambda: TgAnalyzer().run_analysis(params, log_callback=logs.append)
        )
    except Exception as exc:
        return _extract_json({"error": str(exc), "logs": logs[-200:]})
    output_dir = path if Path(path).is_dir() else str(Path(path).parent)
    files = sorted(
        str(item) for item in Path(output_dir).glob("graph*") if item.is_file()
    )
    return _extract_json(
        {
            "db_path": path,
            "output_dir": output_dir,
            "formats": params["formats"],
            "files": files,
            "logs": logs[-200:],
        }
    )


@mcp.tool()
def skyfall_telegram_analyzer_start(
    db_path: str,
    channels: str = "",
    min_replies: int = 2,
    include_forwarded: bool = True,
    include_links: bool = False,
    start_date: str = "",
    end_date: str = "",
    formats: str = "graphml,png",
) -> str:
    """Start a background Telegram analysis job and return its job id.

    Use ``skyfall_telegram_job`` to poll progress/logs and
    ``skyfall_telegram_job_cancel`` to stop it.
    """
    from src.modules.tg_analyzer import TgAnalyzer

    try:
        path = _resolve_tg_db(db_path)
        params = _tg_analyzer_params(
            path,
            channels,
            min_replies,
            include_forwarded,
            include_links,
            start_date,
            end_date,
            formats,
        )
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})

    async def factory(log, progress):
        await anyio.to_thread.run_sync(
            lambda: TgAnalyzer().run_analysis(
                params, log_callback=log, progress_callback=progress
            )
        )
        output_dir = path if Path(path).is_dir() else str(Path(path).parent)
        files = sorted(
            str(item) for item in Path(output_dir).glob("graph*") if item.is_file()
        )
        return {"output_dir": output_dir, "files": files}

    job_id = _start_tg_job("telegram_analyzer", f"Analyze {Path(path).name}", factory)
    return _extract_json({"job_id": job_id, "status": "running"})


def _tg_downloader_config(
    path: str,
    channel: str,
    collect_members: bool,
    collect_links: bool,
    download_media: bool,
    multi_acc: bool,
    use_proxy: bool,
    base_delay: int,
    member_delay: int,
    max_requests: int,
    pause_duration: int,
) -> dict:
    target = Path(path or (Path.home() / ".skyfall" / "data" / "telegram"))
    target = target.expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    api_id, api_hash = _tg_credentials()
    proxy = _default_proxy() if use_proxy else ""
    return {
        "api_id": api_id,
        "api_hash": api_hash,
        "channel": str(channel or "").strip().lstrip("@"),
        "path": str(target),
        "session_path": str(target),
        "collect_members": bool(collect_members),
        "collect_links": bool(collect_links),
        "download_media": bool(download_media),
        "multi_acc": bool(multi_acc),
        "use_proxy": bool(use_proxy),
        "proxy_list": proxy or "",
        "base_delay": _clamp_int(base_delay, 0, 120),
        "member_delay": _clamp_int(member_delay, 0, 120),
        "max_requests": _clamp_int(max_requests, 1, 100000),
        "pause_duration": _clamp_int(pause_duration, 0, 3600),
    }


def _make_tg_downloader(config: dict, log, progress):
    from src.modules.file_analyzer import FileAnalyzer
    from src.modules.tg_downloader import TgDownloader

    return TgDownloader(
        config,
        log_callback=log,
        progress_callback=progress,
        file_analyzer=FileAnalyzer(
            virustotal_api_key=str(_settings.get("virustotal_api_key", "") or "")
        ),
    )


async def _run_tg_downloader(config: dict, avatars: bool) -> dict:
    logs: list[str] = []
    progress: list[dict] = []

    def log(message) -> None:
        logs.append(str(message))

    def on_progress(*args) -> None:
        if len(args) == 1 and isinstance(args[0], (tuple, list)):
            stage, value = args[0][0], args[0][-1]
        elif len(args) >= 2:
            stage, value = args[0], args[-1]
        else:
            return
        try:
            progress.append({"stage": str(stage), "progress": int(value)})
        except (TypeError, ValueError):
            pass

    downloader = _make_tg_downloader(config, log, on_progress)
    if avatars:
        await downloader.download_avatars()
    else:
        await downloader.run()
    return {
        "path": config["path"],
        "channel": config["channel"],
        "logs": logs[-500:],
        "progress": progress[-200:],
        "requests": downloader.state.request_counter,
        "proxy": _redact_proxy(str(downloader.state.current_proxy or "")),
    }


@mcp.tool()
async def skyfall_telegram_downloader_run(
    channel: str,
    path: str = "",
    collect_members: bool = True,
    collect_links: bool = True,
    download_media: bool = True,
    multi_acc: bool = False,
    use_proxy: bool = False,
    base_delay: int = 2,
    member_delay: int = 3,
    max_requests: int = 100,
    pause_duration: int = 60,
) -> str:
    """Collect a Telegram channel into a local SkyFall database (blocking).

    Requires API_ID/API_HASH in Settings and an authorized Telethon session in
    the target directory. For long collections prefer
    ``skyfall_telegram_downloader_start``.

    Args:
        channel: Channel username or t.me link
        path: Output directory (default ~/.skyfall/data/telegram)
        collect_members: Collect channel members
        collect_links: Extract links from posts
        download_media: Download photos, videos and documents
        multi_acc: Rotate multiple authorized sessions
        use_proxy: Use the configured proxy
        base_delay: Delay between requests in seconds
        member_delay: Delay between member requests in seconds
        max_requests: Requests before a long pause
        pause_duration: Long pause duration in seconds
    """
    config = _tg_downloader_config(
        path,
        channel,
        collect_members,
        collect_links,
        download_media,
        multi_acc,
        use_proxy,
        base_delay,
        member_delay,
        max_requests,
        pause_duration,
    )
    try:
        return _extract_json(await _run_tg_downloader(config, avatars=False))
    except Exception as exc:
        return _extract_json({"error": str(exc)})


@mcp.tool()
def skyfall_telegram_downloader_start(
    channel: str,
    path: str = "",
    collect_members: bool = True,
    collect_links: bool = True,
    download_media: bool = True,
    multi_acc: bool = False,
    use_proxy: bool = False,
    base_delay: int = 2,
    member_delay: int = 3,
    max_requests: int = 100,
    pause_duration: int = 60,
) -> str:
    """Start a background Telegram channel collection job.

    Returns a job id; poll it with ``skyfall_telegram_job``.
    """
    try:
        config = _tg_downloader_config(
            path,
            channel,
            collect_members,
            collect_links,
            download_media,
            multi_acc,
            use_proxy,
            base_delay,
            member_delay,
            max_requests,
            pause_duration,
        )
    except Exception as exc:
        return _extract_json({"error": str(exc)})

    async def factory(log, progress):
        return await _run_tg_downloader(config, avatars=False)

    job_id = _start_tg_job(
        "telegram_downloader", f"Collect @{config['channel']}", factory
    )
    return _extract_json({"job_id": job_id, "status": "running"})


@mcp.tool()
async def skyfall_telegram_avatars_run(path: str = "") -> str:
    """Download missing avatars for all users in a SkyFall Telegram database.

    Requires API_ID/API_HASH and an authorized session in ``path``.
    """
    try:
        config = _tg_downloader_config(
            path,
            "",
            False,
            False,
            False,
            False,
            False,
            0,
            0,
            100,
            60,
        )
        return _extract_json(await _run_tg_downloader(config, avatars=True))
    except Exception as exc:
        return _extract_json({"error": str(exc)})


@mcp.tool()
def skyfall_telegram_avatars_start(path: str = "") -> str:
    """Start a background avatar-download job for a Telegram database."""
    try:
        config = _tg_downloader_config(
            path,
            "",
            False,
            False,
            False,
            False,
            False,
            0,
            0,
            100,
            60,
        )
    except Exception as exc:
        return _extract_json({"error": str(exc)})

    async def factory(log, progress):
        return await _run_tg_downloader(config, avatars=True)

    job_id = _start_tg_job("telegram_avatars", "Download avatars", factory)
    return _extract_json({"job_id": job_id, "status": "running"})


@mcp.tool()
def skyfall_telegram_jobs() -> str:
    """List all Telegram jobs started in this MCP process."""
    return _extract_json([_job_view(job, log_limit=5) for job in _TG_JOBS.values()])


@mcp.tool()
def skyfall_telegram_job(job_id: str, log_limit: int = 100) -> str:
    """Get the status, progress, result and logs of a Telegram job."""
    job = _TG_JOBS.get(job_id)
    if job is None:
        return _extract_json({"error": f"Unknown job id: {job_id}"})
    return _extract_json(_job_view(job, log_limit))


@mcp.tool()
def skyfall_telegram_job_cancel(job_id: str) -> str:
    """Cancel a running Telegram job."""
    job = _TG_JOBS.get(job_id)
    if job is None:
        return _extract_json({"error": f"Unknown job id: {job_id}"})
    task = _TG_TASKS.get(job_id)
    if task is None or task.done():
        return _extract_json({"job_id": job_id, "status": job["status"]})
    task.cancel()
    return _extract_json({"job_id": job_id, "status": "cancelling"})


# ── IP Logger ─────────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_ip_logger_templates() -> str:
    """List available IP Logger page templates and the selected one."""
    engine = _get_ip_logger()
    templates = engine.refresh_templates()
    current = engine.current_template
    return _extract_json(
        {
            "count": len(templates),
            "templates": [
                {"index": index, "label": template.label, "path": str(template.path)}
                for index, template in enumerate(templates)
            ],
            "current": current.label if current is not None else "",
        }
    )


@mcp.tool()
async def skyfall_ip_logger_select_template(index: int = 0, label: str = "") -> str:
    """Select the IP Logger page template by index or label.

    Args:
        index: Template index from skyfall_ip_logger_templates
        label: Template label (takes precedence over index when non-empty)
    """
    engine = _get_ip_logger()
    templates = engine.refresh_templates()
    selected = None
    if label:
        selected = next(
            (i for i, tpl in enumerate(templates) if tpl.label == label), None
        )
        if selected is None:
            return _extract_json({"error": f"Template not found: {label}"})
    else:
        selected = _clamp_int(index, 0, max(0, len(templates) - 1))
    if not engine.select_template(selected):
        return _extract_json({"error": "Could not select template"})
    current = engine.current_template
    return _extract_json(
        {
            "index": selected,
            "current": current.label if current is not None else "",
        }
    )


@mcp.tool()
async def skyfall_ip_logger_start(
    port: int = 8080, resolve_public_ip: bool = True
) -> str:
    """Start the IP Logger HTTP server and return its tracking URLs.

    Args:
        port: Listening port (1-65535, default 8080)
        resolve_public_ip: Resolve the public IP for the returned URLs
    """
    engine = _get_ip_logger()
    if engine.is_running:
        return _extract_json(
            {"error": "IP Logger is already running", "status": _ip_logger_view()}
        )
    try:
        result = await engine.start_server(_clamp_int(port, 1, 65535))
    except Exception as exc:
        return _extract_json({"error": str(exc), "status": _ip_logger_view()})
    if resolve_public_ip:
        try:
            await engine.resolve_public_ip()
        except Exception as exc:
            logger.debug(f"IP Logger public IP resolution failed: {exc}")
    return _extract_json({"started": result, "status": _ip_logger_view()})


@mcp.tool()
async def skyfall_ip_logger_stop() -> str:
    """Stop the IP Logger HTTP server."""
    engine = _get_ip_logger()
    if not engine.is_running:
        return _extract_json({"error": "IP Logger is not running"})
    await engine.stop()
    return _extract_json({"stopped": True, "status": _ip_logger_view()})


@mcp.tool()
async def skyfall_ip_logger_status() -> str:
    """Show whether the IP Logger is running, its URLs and hit count."""
    return _extract_json(_ip_logger_view())


@mcp.tool()
async def skyfall_ip_logger_hits(limit: int = 100, offset: int = 0) -> str:
    """Return captured IP Logger hits, newest first.

    Args:
        limit: Maximum hits to return (1-1000)
        offset: Result offset for pagination
    """
    engine = _get_ip_logger()
    hits = list(reversed(engine.hits))
    offset = _clamp_int(offset, 0, max(0, len(hits)))
    limit = _clamp_int(limit, 1, 1000)
    page = hits[offset : offset + limit]
    return _extract_json(
        {
            "total": len(hits),
            "offset": offset,
            "limit": limit,
            "hits": page,
        }
    )


# ── Proxy / Downloads ─────────────────────────────────────────────────


def _proxy_file() -> Path:
    return Path.home() / ".skyfall" / "proxies.txt"


def _read_proxy_lines() -> list[str]:
    path = _proxy_file()
    try:
        return [
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    except OSError:
        return []


@mcp.tool()
def skyfall_proxy_list(reveal: bool = False) -> str:
    """List proxies from ~/.skyfall/proxies.txt.

    Args:
        reveal: Return full proxy URLs including credentials (default false)
    """
    proxies = _read_proxy_lines()
    return _extract_json(
        {
            "file": str(_proxy_file()),
            "count": len(proxies),
            "proxies": proxies if reveal else [_redact_proxy(p) for p in proxies],
        }
    )


@mcp.tool()
def skyfall_proxy_get(reveal: bool = False) -> str:
    """Return the proxy SkyFall would use (system proxy or first configured).

    Args:
        reveal: Return the full proxy URL including credentials
    """
    source = "none"
    proxy = None
    if _settings.get("use_system_proxy") or _settings.get("telegram_use_proxy"):
        try:
            from src.modules.system_proxy import get_system_proxy

            proxy = get_system_proxy()
            source = "system"
        except Exception:
            proxy = None
    if not proxy:
        proxy = _first_proxy_from_file()
        source = "file" if proxy else "none"
    return _extract_json(
        {
            "source": source,
            "proxy": (proxy if reveal or not proxy else _redact_proxy(proxy)),
        }
    )


@mcp.tool()
def skyfall_proxy_save(proxies: str) -> str:
    """Replace the proxy list in ~/.skyfall/proxies.txt.

    Args:
        proxies: Newline-separated proxy URLs (comments with # are allowed)
    """
    import tempfile

    text = str(proxies or "").replace("\x00", "")
    lines = [line.rstrip() for line in text.splitlines()]
    path = _proxy_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("\n".join(lines).strip() + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        restrict_file(path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return _extract_json(
        {"saved": True, "file": str(path), "count": len(_read_proxy_lines())}
    )


@mcp.tool()
def skyfall_system_proxy_get(reveal: bool = False) -> str:
    """Read the operating-system proxy configuration."""
    from src.modules.system_proxy import get_system_proxy

    proxy = get_system_proxy()
    return _extract_json(
        {
            "proxy": proxy if reveal or not proxy else _redact_proxy(proxy),
            "configured": bool(proxy),
        }
    )


@mcp.tool()
async def skyfall_download(
    url: str,
    dest_dir: str = "",
    proxy: str = "",
    use_proxy: bool = False,
) -> str:
    """Download a file, GitHub repository, or YouTube media.

    Args:
        url: HTTP(S) URL, GitHub repository URL, or YouTube URL
        dest_dir: Destination directory (default ~/.skyfall/data/downloads)
        proxy: Explicit proxy URL
        use_proxy: Use the configured SkyFall proxy when ``proxy`` is empty
    """
    from src.modules.downloader import DownloadManager

    destination = Path(
        dest_dir or (Path.home() / ".skyfall" / "data" / "downloads")
    ).expanduser()
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    if not destination.is_dir():
        return _extract_json({"error": "Destination is not a directory"})

    proxy_url = str(proxy or "").strip() or (_default_proxy() if use_proxy else None)
    logs: list[str] = []
    progress: list[dict] = []

    def log(message) -> None:
        logs.append(str(message))

    def on_progress(done, total, percent) -> None:
        progress.append(
            {
                "downloaded": done,
                "total": total,
                "percent": percent,
            }
        )

    try:
        path = await DownloadManager().download(
            url,
            str(destination),
            proxy=proxy_url,
            log_callback=log,
            progress_callback=on_progress,
        )
    except Exception as exc:
        return _extract_json({"error": str(exc), "logs": logs[-200:]})
    return _extract_json(
        {
            "url": url,
            "path": path,
            "dest_dir": str(destination),
            "logs": logs[-200:],
            "progress": progress[-100:],
        }
    )


# ── Metadata cleaning ─────────────────────────────────────────────────


@mcp.tool()
def skyfall_metadata_formats() -> str:
    """List file extensions supported by the metadata cleaner."""
    from src.modules.metadata_cleaner import METADATA_SUPPORTED_EXTENSIONS

    return _extract_json(
        {
            "count": len(METADATA_SUPPORTED_EXTENSIONS),
            "extensions": sorted(METADATA_SUPPORTED_EXTENSIONS),
        }
    )


@mcp.tool()
async def skyfall_metadata_remove(filepath: str, backup: bool = False) -> str:
    """Strip metadata from a supported file in place.

    Args:
        filepath: Path to the file (inside the investigation root)
        backup: Keep a ``.bak`` copy before modifying the file
    """
    from src.modules.metadata_cleaner import (
        METADATA_SUPPORTED_EXTENSIONS,
        remove_metadata,
    )

    try:
        path = _resolve_investigation_file(filepath)
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    if path.suffix.lower() not in METADATA_SUPPORTED_EXTENSIONS:
        return _extract_json(
            {
                "error": f"Unsupported extension: {path.suffix or '(none)'}",
                "supported": sorted(METADATA_SUPPORTED_EXTENSIONS),
            }
        )

    backup_path = ""
    if backup:
        import shutil

        candidate = path.with_name(path.name + ".bak")
        counter = 1
        while candidate.exists():
            candidate = path.with_name(f"{path.name}.{counter}.bak")
            counter += 1
        shutil.copy2(path, candidate)
        backup_path = str(candidate)

    size_before = path.stat().st_size
    try:
        removed = await anyio.to_thread.run_sync(lambda: remove_metadata(str(path)))
    except Exception as exc:
        return _extract_json({"error": str(exc), "backup": backup_path})
    size_after = path.stat().st_size if path.exists() else 0
    return _extract_json(
        {
            "file": str(path),
            "removed": bool(removed),
            "size_before": size_before,
            "size_after": size_after,
            "backup": backup_path,
        }
    )


# ── Dorking ────────────────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_dorking_search(dork: str, use_searxng: bool = False) -> str:
    """Search using a Google dork query via DuckDuckGo or SearXNG.

    Args:
        dork: The dork query (e.g. 'site:example.com filetype:pdf')
        use_searxng: Use local SearXNG instance instead of DuckDuckGo
    """
    from src.modules.dorks_search_engine import DorksSearchEngine

    de = DorksSearchEngine()
    return await de.search_dork(dork, use_searxng=use_searxng)


def _google_dorks_db():
    from src.modules.google_dorks import GoogleDorksDB

    database = GoogleDorksDB()
    database.dorks_db_path = str(
        Path(__file__).resolve().parent.parent / "data" / "dorks.json"
    )
    return database


@mcp.tool()
def skyfall_dork_categories() -> str:
    """List the categories in SkyFall's bundled Google dorks database."""
    database = _google_dorks_db()
    try:
        categories = database.get_all_categories()
    except (FileNotFoundError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json({"count": len(categories), "categories": categories})


@mcp.tool()
def skyfall_dork_category(category: str, limit: int = 100, offset: int = 0) -> str:
    """Return ready-to-use dorks from one bundled category.

    Args:
        category: Category name from skyfall_dork_categories
        limit: Maximum dorks to return (1-1000)
        offset: Result offset for pagination
    """
    database = _google_dorks_db()
    try:
        dorks = database.get_dorks_by_category(category)
    except (FileNotFoundError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    offset = _clamp_int(offset, 0, max(0, len(dorks)))
    limit = _clamp_int(limit, 1, 1000)
    page = dorks[offset : offset + limit]
    return _extract_json(
        {
            "category": category,
            "total": len(dorks),
            "offset": offset,
            "limit": limit,
            "dorks": page,
        }
    )


# ── Graph (requires GUI) ──────────────────────────────────────────────────────


@mcp.tool()
async def skyfall_graph_add_node(
    title: str,
    content: str = "",
    entity_type: str = "Custom",
    anchor_id: str = "",
    allow_duplicate: bool = False,
) -> str:
    """Add (or enrich) a typed node in the SkyFall investigation graph.

    Node titles are canonical: calling this again with the same entity_type and
    title returns the existing node and merges any new content, so it is safe to
    call repeatedly.  New nodes are positioned automatically: pass ``anchor_id``
    to fan the node out around a parent, otherwise it is placed near the graph
    centre.

    Args:
        title: Identifier for the entity (e.g. "example.com", "@alice")
        content: Short factual note, ideally with its source
        entity_type: Person, Domain, IP, Email, Phone, MAC, Username, Crypto,
                     Organization, Passport, Photo, Geolocation, URL, ASN,
                     Netblock, Port, Service, Certificate, Hash, SocialMedia,
                     Device, Event, Document, Vehicle, Malware, Nameserver,
                     Phrase, Custom
        anchor_id: Optional id of a related node to position next to
        allow_duplicate: Create a second node even if one already matches
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(
        bridge, "add_node", title, content, entity_type, anchor_id, allow_duplicate
    )


@mcp.tool()
async def skyfall_graph_add_edge(
    source_id: str,
    target_id: str,
    relationship: str = "associated_with",
    label: str = "",
    source_port: str = "",
    target_port: str = "",
) -> str:
    """Connect two graph nodes with a typed edge.

    Duplicate edges are merged (the relationship is refreshed) and self-loops
    are rejected.  Connection ports are chosen automatically from the nodes'
    relative position unless you pass explicit ports.

    Args:
        source_id: ID of the source node
        target_id: ID of the target node
        relationship: owns, registered_at, resolved_to, member_of, located_at,
                      communicates_with, associated_with, works_at, created_by,
                      attends, hosted_by, linked_to (aliases accepted)
        label: Optional free-text edge label
        source_port: left, right, top, bottom (default: auto)
        target_port: left, right, top, bottom (default: auto)
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(
        bridge,
        "add_edge",
        source_id,
        target_id,
        relationship,
        label,
        source_port,
        target_port,
    )


@mcp.tool()
async def skyfall_graph_build(nodes: str, edges: str = "[]") -> str:
    """Build a whole graph in one call — preferred for multi-node graphs.

    Nodes are created and positioned automatically, then edges are added.  Use
    temporary ``ref`` values inside nodes and reference them from edges; the
    response maps every ref to its real node id.

    Args:
        nodes: JSON array of objects, each with:
               ref (optional temp id), title, entity_type, content (optional),
               anchor (optional existing node id or earlier ref), x/y (optional)
        edges: JSON array of objects, each with:
               source, target (refs or node ids), relationship, label (optional)

    Example:
        nodes = [{"ref": "p", "title": "@alice", "entity_type": "Username"},
                 {"ref": "m", "title": "a@b.com", "entity_type": "Email",
                  "anchor": "p"}]
        edges = [{"source": "p", "target": "m", "relationship": "registered_at"}]
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    try:
        node_list = json.loads(nodes) if isinstance(nodes, str) else nodes
        edge_list = json.loads(edges) if isinstance(edges, str) else edges
    except json.JSONDecodeError as e:
        return _extract_json({"error": f"invalid JSON: {e}"})
    if not isinstance(node_list, list) or not isinstance(edge_list, list):
        return _extract_json({"error": "nodes and edges must be JSON arrays"})
    return await _graph_bridge_send(bridge, "build_graph", node_list, edge_list)


@mcp.tool()
async def skyfall_graph_layout(algorithm: str = "spring", fit_view: bool = True) -> str:
    """Re-arrange the whole graph with a layout algorithm and frame it.

    Args:
        algorithm: spring, kamada_kawai, shell, spectral, circular, hierarchical
        fit_view: Zoom the GUI canvas to fit all nodes (default true)
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "apply_layout", algorithm, fit_view)


@mcp.tool()
async def skyfall_graph_get() -> str:
    """Get the current state of the investigation graph as JSON."""
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "get_graph")


@mcp.tool()
async def skyfall_graph_summary() -> str:
    """Get a human-readable summary of the investigation graph.
    Shows total nodes/edges, entity type breakdown, and lists all nodes and connections.
    Use this to understand the current investigation state before making changes."""
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "graph_summary")


@mcp.tool()
async def skyfall_graph_find_duplicates(
    include_review: bool = True,
    selected_only: bool = False,
) -> str:
    """Find graph entities that look like the same real-world record.

    Exact identifiers (e-mail, phone, URL, domain, username, wallet, hash) and
    very close names are grouped. High-confidence groups are marked with
    ``auto=true``; the rest need analyst review.

    Args:
        include_review: Also return medium-confidence groups
        selected_only: Only compare the currently selected nodes
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(
        bridge, "find_duplicates", include_review, selected_only
    )


@mcp.tool()
async def skyfall_graph_merge_duplicates(
    groups: str = "",
    include_review: bool = False,
    auto_only: bool = True,
) -> str:
    """Merge duplicate graph entities, preserving aliases, evidence and edges.

    Without ``groups`` the tool uses detected duplicate clusters. By default
    only high-confidence (auto) clusters are merged.

    Args:
        groups: Optional JSON list of node-id lists to merge, e.g.
                [["id1", "id2"], ["id3", "id4"]]
        include_review: Consider medium-confidence groups when auto_only=false
        auto_only: Merge only groups marked as safe for automatic merging
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    parsed_groups = None
    if groups.strip():
        try:
            parsed_groups = json.loads(groups)
        except json.JSONDecodeError as exc:
            return _extract_json({"error": f"groups must be JSON: {exc}"})
        if not isinstance(parsed_groups, list):
            return _extract_json({"error": "groups must be a JSON list"})
    return await _graph_bridge_send(
        bridge, "merge_duplicates", parsed_groups, include_review, auto_only
    )


@mcp.tool()
async def skyfall_graph_get_node(node_id: str) -> str:
    """Get detailed info about a specific graph node including its connections.

    Args:
        node_id: The node ID to look up
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "get_node", node_id)


@mcp.tool()
async def skyfall_graph_move_node(node_id: str, x: float, y: float) -> str:
    """Move a graph node to a specific position on the canvas.

    Use this to organize and lay out the graph visually. The (x, y) coordinates
    are scene coordinates — get current positions via skyfall_graph_get_node
    or skyfall_graph_get.

    Args:
        node_id: The node ID to move
        x: New X coordinate in scene space
        y: New Y coordinate in scene space
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "move_node", node_id, x, y)


@mcp.tool()
async def skyfall_graph_update_node(
    node_id: str,
    title: str | None = None,
    content: str | None = None,
    entity_type: str | None = None,
) -> str:
    """Update properties of an existing graph node.

    Args:
        node_id: The node ID to update
        title: New title (optional)
        content: New content/description (optional)
        entity_type: New entity type (optional): Person, Domain, IP, Email, Phone,
                     MAC, Username, Crypto, Organization, Passport, Photo,
                     Geolocation, URL, ASN, Netblock, Port, Service, Certificate,
                     Hash, SocialMedia, Device, Event, Document, Vehicle,
                     Malware, Nameserver, Phrase, Custom
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(
        bridge, "update_node", node_id, title, content, entity_type
    )


@mcp.tool()
async def skyfall_graph_remove_node(node_id: str) -> str:
    """Remove a node and all its connected edges from the graph.

    Args:
        node_id: The node ID to remove
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "remove_node", node_id)


@mcp.tool()
async def skyfall_graph_remove_edge(source_id: str, target_id: str) -> str:
    """Remove an edge between two nodes.

    Args:
        source_id: ID of the source node
        target_id: ID of the target node
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "remove_edge", source_id, target_id)


@mcp.tool()
async def skyfall_graph_clear() -> str:
    """Clear all nodes and edges from the graph."""
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "clear_graph")


@mcp.tool()
async def skyfall_graph_import_file(filepath: str) -> str:
    """Import a graph file into the main investigation graph (replaces it).

    Accepts SkyFall JSON, TG Analyzer GraphML/GEXF/node-link JSON/CSV.
    TG graphs get entity mapping + auto-layout.

    Args:
        filepath: Path to the graph file
    """
    from src.modules.graph_io import load_graph_file

    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    try:
        data = await anyio.to_thread.run_sync(lambda: load_graph_file(filepath))
    except Exception as e:
        return _extract_json({"error": str(e)})
    return await _graph_bridge_send(bridge, "import_dict", data)


@mcp.tool()
async def skyfall_graph_export_image(filepath: str) -> str:
    """Export the current investigation graph as PNG or SVG (by suffix).

    Args:
        filepath: Destination path ending with .png or .svg
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "export_image", filepath)


@mcp.tool()
async def skyfall_graph_transforms(node_id: str = "", entity_type: str = "") -> str:
    """List graph transforms available for a node or an entity type.

    Built-in transforms cover domain, IP, username, email, phone, crypto,
    MAC, URL, ASN and other entity types; user plugins from
    ``~/.skyfall/transforms`` are included automatically.

    Args:
        node_id: List transforms for this graph node (recommended)
        entity_type: List transforms for a type when no node id is given
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "list_transforms", node_id, entity_type)


@mcp.tool()
async def skyfall_graph_run_transform(node_id: str, transform: str) -> str:
    """Run a graph transform on a node and materialise the result as children.

    Use ``skyfall_graph_transforms`` to discover transform names. Slow network
    handlers run outside the UI thread; the resulting child nodes and edges are
    added to the graph in one undoable step.

    Args:
        node_id: ID of the source node
        transform: Transform name, e.g. "Shodan Host Lookup"
    """
    if not _graph_bridge_available():
        return _graph_not_available_bridge()
    bridge = _graph_bridge()
    if bridge is None:
        return _graph_not_available_bridge()
    return await _graph_bridge_send(bridge, "run_transform", node_id, transform)


# ── Case Management ──────────────────────────────────────────────────────────


@mcp.tool()
def skyfall_case_create(name: str, path: str = "") -> str:
    """Create a new investigation case with a manifest and case database.

    Args:
        name: Case name (used as the folder name under ~/.skyfall/cases)
        path: Optional custom folder inside ~/.skyfall/cases
    """
    try:
        if path:
            case_dir = Path(path).expanduser().resolve()
            if not any(case_dir.is_relative_to(root) for root in _case_roots()):
                return _extract_json(
                    {"error": "Case path must be inside ~/.skyfall/cases"}
                )
            if not case_dir.name or case_dir.name in {".", ".."}:
                return _extract_json({"error": "Invalid case path"})
            name = case_dir.name
        else:
            case_dir = _case_dir(name)
        case_dir.mkdir(parents=True, exist_ok=True)
        for category in _CASE_CATEGORIES:
            (case_dir / category).mkdir(parents=True, exist_ok=True)
        manifest, _ = case_registry.ensure_manifest(case_dir, name=name)
        case_registry.register_case(case_dir)
        store = CaseStore(case_dir)
        try:
            stats = store.stats()
        finally:
            store.close()
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {
            "name": name,
            "path": str(case_dir),
            "manifest": manifest,
            "categories": sorted(_CASE_CATEGORIES),
            "stats": stats,
        }
    )


def _safe_case_filename(filename: str) -> str:
    import re

    raw = str(filename or "").strip()
    if not raw:
        raise ValueError("Filename is required")
    basename = Path(raw).name
    if basename in {"", ".", ".."} or "\\" in raw or "/" in raw:
        raise ValueError("Invalid filename")
    if not re.fullmatch(r"[A-Za-z0-9._ -]{1,128}", basename):
        raise ValueError(
            "Filename may only contain letters, digits, spaces, dots, "
            "underscores and hyphens"
        )
    if not Path(basename).suffix:
        basename += ".md"
    return basename


@mcp.tool()
def skyfall_case_save(
    name: str,
    category: str,
    filename: str,
    content: str,
    append: bool = False,
) -> str:
    """Save text content into a case category folder.

    Args:
        name: Case folder name
        category: Category folder (domains, email, reports, graph, ...)
        filename: File name; .md is added when no extension is given
        content: UTF-8 text content
        append: Append instead of overwriting
    """
    category = str(category or "").strip()
    if category not in _CASE_CATEGORIES:
        return _extract_json(
            {
                "error": f"Unknown category: {category}",
                "categories": sorted(_CASE_CATEGORIES),
            }
        )
    try:
        case_dir = case_registry.resolve_case(name)
        filename = _safe_case_filename(filename)
        target = (case_dir / category / filename).resolve()
        if not target.is_relative_to(case_dir):
            raise ValueError("Invalid target path")
        target.parent.mkdir(parents=True, exist_ok=True)
        text = str(content or "")
        if append and target.exists():
            text = target.read_text(encoding="utf-8") + text
        case_registry.atomic_write_text(target, text)
        manifest, _ = case_registry.ensure_manifest(case_dir, name=case_dir.name)
        case_registry.register_case(case_dir, make_current=False)
        store = CaseStore(case_dir)
        try:
            key = f"mcp:{category}:{filename}"
            store.record_result(
                f"mcp.{category}",
                filename,
                {
                    "category": category,
                    "file": str(target.relative_to(case_dir)),
                    "case_id": manifest.get("id", ""),
                },
                markdown=text,
                kind="case_file",
                params={"category": category},
                run_id=key,
                result_id=key,
            )
        finally:
            store.close()
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {
            "case": name,
            "category": category,
            "file": str(target),
            "bytes": target.stat().st_size,
            "appended": bool(append),
        }
    )


@mcp.tool()
def skyfall_case_read(name: str, category: str, filename: str) -> str:
    """Read a saved text file from a case category folder."""
    category = str(category or "").strip()
    if category not in _CASE_CATEGORIES:
        return _extract_json({"error": f"Unknown category: {category}"})
    try:
        case_dir = case_registry.resolve_case(name)
        filename = _safe_case_filename(filename)
        target = (case_dir / category / filename).resolve()
        if not target.is_relative_to(case_dir):
            raise ValueError("Invalid target path")
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {filename}")
        content = target.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {
            "case": name,
            "category": category,
            "file": str(target),
            "content": content,
        }
    )


@mcp.tool()
def skyfall_settings_get(mask: bool = True) -> str:
    """Return SkyFall settings (secrets masked by default).

    Args:
        mask: Mask API keys/tokens in the response (default true)
    """
    merged = dict(_SETTINGS_DEFAULTS)
    merged.update(_settings)
    return _extract_json(_mask_settings(merged, mask))


@mcp.tool()
def skyfall_settings_set(updates: str) -> str:
    """Update SkyFall settings and persist them to ~/.skyfall/settings.json.

    Args:
        updates: JSON object with setting names and values, e.g.
                 {"shodan_api_key": "...", "use_system_proxy": true}
    """
    try:
        parsed = json.loads(updates)
    except json.JSONDecodeError as exc:
        return _extract_json({"error": f"updates must be JSON: {exc}"})
    if not isinstance(parsed, dict):
        return _extract_json({"error": "updates must be a JSON object"})

    unknown = sorted(set(parsed) - _SETTINGS_KEYS)
    if unknown:
        return _extract_json({"error": f"Unknown setting(s): {', '.join(unknown)}"})

    cleaned: dict = {}
    for key, value in parsed.items():
        default = _SETTINGS_DEFAULTS[key]
        if isinstance(default, bool):
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered not in {"true", "false", "1", "0", "yes", "no"}:
                    return _extract_json({"error": f"{key} must be a boolean"})
                value = lowered in {"true", "1", "yes"}
            elif not isinstance(value, bool):
                return _extract_json({"error": f"{key} must be a boolean"})
        elif key == "font_size_pt":
            value = _clamp_int(value, 6, 24)
        elif key == "trusted_proxies":
            if isinstance(value, str):
                value = _split_csv(value)
            elif isinstance(value, list):
                value = [str(item).strip() for item in value if str(item).strip()]
            else:
                return _extract_json(
                    {"error": "trusted_proxies must be a list or CSV string"}
                )
        else:
            value = "" if value is None else str(value)
        cleaned[key] = value

    try:
        merged = _save_settings_file(cleaned)
    except Exception as exc:
        return _extract_json({"error": f"Could not save settings: {exc}"})

    global _TRANSFORM_MODULES
    _TRANSFORM_MODULES = None
    if "ollama_model" in cleaned:
        _ollama.set_model(cleaned["ollama_model"])
    if "ip2locationio_api_key" in cleaned and _IP_LOGGER is not None:
        _IP_LOGGER.set_api_key(cleaned["ip2locationio_api_key"])
    return _extract_json(
        {
            "saved": sorted(cleaned),
            "settings": _mask_settings({**dict(_SETTINGS_DEFAULTS), **merged}, True),
        }
    )


def _case_store_stats(case_dir: Path) -> dict:
    try:
        store = CaseStore(case_dir)
        try:
            return store.stats()
        finally:
            store.close()
    except Exception as exc:
        return {"error": str(exc)}


def _resolve_mcp_case(name: str = "") -> Path:
    if name:
        return case_registry.resolve_case(name)
    current = case_registry.get_current_case()
    if current is None:
        raise ValueError("No current case")
    return Path(str(current["path"]))


def _case_payload(case_dir: Path, name: str = "") -> dict:
    manifest = case_registry.read_manifest(case_dir) or {}
    data = {
        "name": name or str(manifest.get("name") or case_dir.name),
        "path": str(case_dir),
        "manifest": manifest,
        "categories": {},
    }
    for cat_dir in case_dir.iterdir():
        resolved_category = cat_dir.resolve()
        if (
            cat_dir.is_dir()
            and not cat_dir.is_symlink()
            and resolved_category.is_relative_to(case_dir)
        ):
            files = []
            for f in sorted(
                (
                    item
                    for item in cat_dir.iterdir()
                    if not item.is_symlink()
                    and item.is_file()
                    and item.resolve().is_relative_to(case_dir)
                ),
                key=lambda x: x.stat().st_mtime,
                reverse=True,
            ):
                file_stat = f.stat()
                files.append(
                    {
                        "name": f.name,
                        "size": file_stat.st_size,
                        "modified": datetime.fromtimestamp(
                            file_stat.st_mtime
                        ).isoformat(),
                    }
                )
            data["categories"][cat_dir.name] = files
    data["stats"] = _case_store_stats(case_dir)
    return data


@mcp.tool()
def skyfall_cases_list() -> str:
    """List investigation cases from the shared registry and legacy root."""
    paths: dict[str, Path] = {}
    for entry in case_registry.list_cases():
        path = Path(str(entry.get("path") or "")).expanduser()
        if case_registry.is_case_directory(path):
            paths[str(path.resolve())] = path
    for cases_dir in _case_roots():
        if not cases_dir.exists():
            continue
        for entry in cases_dir.iterdir():
            if (
                entry.is_dir()
                and not entry.is_symlink()
                and entry.resolve().is_relative_to(cases_dir)
                and case_registry.is_case_directory(entry)
            ):
                paths.setdefault(str(entry.resolve()), entry)
    cases = []
    for path in sorted(paths.values(), key=lambda item: item.name.lower()):
        manifest = case_registry.read_manifest(path) or {}
        cases.append(
            {
                "name": str(manifest.get("name") or path.name),
                "path": str(path),
                "id": str(manifest.get("id") or ""),
                "created_at": str(manifest.get("created_at") or ""),
                "stats": _case_store_stats(path),
            }
        )
    return _extract_json(cases)


@mcp.tool()
def skyfall_case_get(name: str) -> str:
    """Get data from a specific investigation case.

    Args:
        name: Case name in the registry or under ~/.skyfall/cases
    """
    if (
        not name
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
        or PureWindowsPath(name).drive
    ):
        return _extract_json({"error": "Invalid case name"})
    try:
        case_dir = case_registry.resolve_case(name)
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    if not case_dir.is_dir():
        return _extract_json({"error": f"Case '{name}' not found"})
    return _extract_json(_case_payload(case_dir, name))


@mcp.tool()
def skyfall_case_current() -> str:
    """Return the case currently open in the GUI (or selected through MCP)."""
    current = case_registry.get_current_case()
    if current is None:
        return _extract_json({"case": None})
    path = Path(str(current["path"]))
    payload = _case_payload(path, str(current.get("name") or path.name))
    payload["current"] = True
    return _extract_json(payload)


@mcp.tool()
def skyfall_case_open(name: str, initialize: bool = False) -> str:
    """Open a case in the running GUI and make it the shared current case.

    Args:
        name: Registered case name, or a folder name under ~/.skyfall/cases
        initialize: Adopt a folder that does not have a case.json manifest
    """
    try:
        path = case_registry.resolve_case(name)
    except (OSError, ValueError) as exc:
        return _extract_json({"error": str(exc)})
    manifest_path = case_registry.manifest_path(path)
    manifest = case_registry.read_manifest(path)
    manifest_corrupt = manifest_path.exists() and manifest is None
    if manifest is None:
        if not initialize:
            reason = (
                "Case manifest is invalid"
                if manifest_corrupt
                else "Folder is not a SkyFall case (case.json is missing)"
            )
            return _extract_json({"error": reason})
        try:
            case_registry.ensure_manifest(
                path,
                name=path.name,
                recover_corrupt=manifest_corrupt,
            )
        except (OSError, ValueError) as exc:
            return _extract_json({"error": str(exc)})

    # Registering first lets the bridge resolve even a legacy folder; the GUI
    # itself marks it current only after it has opened the case successfully.
    case_registry.register_case(path, make_current=False)

    bridge_result = None
    if _graph_bridge_available():
        bridge = _graph_bridge()
        if bridge is not None:
            try:
                bridge_result = bridge.case_open(str(path), initialize=initialize)
            except Exception as exc:
                bridge_result = {"error": str(exc)}
            if isinstance(bridge_result, dict) and bridge_result.get("error"):
                return _extract_json(bridge_result)
        else:
            case_registry.register_case(path)
    else:
        # No GUI: still make the case available to every MCP caller.
        case_registry.register_case(path)

    payload = _case_payload(path, path.name)
    payload["current"] = True
    if bridge_result is not None:
        payload["gui"] = bridge_result
    return _extract_json(payload)


@mcp.tool()
def skyfall_case_results(name: str = "", limit: int = 50, offset: int = 0) -> str:
    """List structured results stored in a case database, newest first.

    Args:
        name: Case name (default: current case)
        limit: Maximum results to return (1-500)
        offset: Result offset for paging
    """
    try:
        path = (
            case_registry.resolve_case(name)
            if name
            else (Path(str(case_registry.get_current_case()["path"])))
        )
    except (KeyError, OSError, TypeError, ValueError) as exc:
        return _extract_json({"error": str(exc) or "No current case"})
    try:
        page_limit = _clamp_int(limit, 1, 500)
        page_offset = _clamp_int(offset, 0, 1_000_000)
        store = CaseStore(path)
        try:
            rows = store.recent_results(limit=page_limit, offset=page_offset)
            stats = store.stats()
        finally:
            store.close()
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {
            "case": path.name,
            "stats": stats,
            "results": rows,
            "limit": page_limit,
            "offset": page_offset,
        }
    )


@mcp.tool()
def skyfall_case_note_add(text: str, name: str = "") -> str:
    """Add a note to a case.

    Args:
        text: Non-empty note text
        name: Case name or ID (default: current case)
    """
    text = str(text or "").strip()
    if not text:
        return _extract_json({"error": "Note text is required"})
    try:
        path = _resolve_mcp_case(name)
        store = CaseStore(path)
        try:
            note_id = store.add_note(text)
        finally:
            store.close()
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json({"case": path.name, "id": note_id, "text": text})


@mcp.tool()
def skyfall_case_notes(name: str = "", limit: int = 100, offset: int = 0) -> str:
    """List a case's notes, newest first.

    Args:
        name: Case name or ID (default: current case)
        limit: Maximum notes to return (1-500)
        offset: Note offset for paging
    """
    try:
        path = _resolve_mcp_case(name)
        page_limit = _clamp_int(limit, 1, 500)
        page_offset = _clamp_int(offset, 0, 1_000_000)
        store = CaseStore(path)
        try:
            notes = store.list_notes(limit=page_limit, offset=page_offset)
        finally:
            store.close()
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {
            "case": path.name,
            "notes": notes,
            "limit": page_limit,
            "offset": page_offset,
        }
    )


@mcp.tool()
def skyfall_case_timeline(name: str = "", limit: int = 200) -> str:
    """List a case's runs, events and notes in chronological order.

    Args:
        name: Case name or ID (default: current case)
        limit: Maximum entries to return (1-500)
    """
    try:
        path = _resolve_mcp_case(name)
        page_limit = _clamp_int(limit, 1, 500)
        store = CaseStore(path)
        try:
            entries = store.timeline(limit=page_limit)
        finally:
            store.close()
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json({"case": path.name, "timeline": entries, "limit": page_limit})


@mcp.tool()
def skyfall_case_search(query: str, name: str = "", limit: int = 50) -> str:
    """Full-text search across a case's results, panels and entities.

    Args:
        query: Search query
        name: Case name (default: current case)
        limit: Maximum matches to return (1-200)
    """
    try:
        path = (
            case_registry.resolve_case(name)
            if name
            else (Path(str(case_registry.get_current_case()["path"])))
        )
    except (KeyError, OSError, TypeError, ValueError) as exc:
        return _extract_json({"error": str(exc) or "No current case"})
    try:
        store = CaseStore(path)
        try:
            rows = store.search(query, limit=_clamp_int(limit, 1, 200))
        finally:
            store.close()
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json({"case": path.name, "query": query, "results": rows})


@mcp.tool()
def skyfall_case_export(name: str = "", path: str = "") -> str:
    """Export a case as a portable zip archive.

    Args:
        name: Case name (default: current case)
        path: Destination zip path (default: next to the case folder)
    """
    try:
        case_dir = (
            case_registry.resolve_case(name)
            if name
            else (Path(str(case_registry.get_current_case()["path"])))
        )
    except (KeyError, OSError, TypeError, ValueError) as exc:
        return _extract_json({"error": str(exc) or "No current case"})
    try:
        destination = case_registry.export_case(case_dir, path or None)
    except Exception as exc:
        return _extract_json({"error": str(exc)})
    return _extract_json(
        {
            "case": case_dir.name,
            "path": str(destination),
            "bytes": destination.stat().st_size,
        }
    )


# ── Report Generation ────────────────────────────────────────────────────────────


@mcp.tool()
def skyfall_generate_report(data: str, language: str = "Russian") -> str:
    """Generate an AI OSINT report from collected data.

    This is a plain text tool — returns markdown report, not JSON.

    Args:
        data: JSON string containing collected OSINT data
        language: Report language (e.g. Russian, English, German)
    """
    from src.ollama_mcp_server import _build_prompt

    try:
        parsed = json.loads(data)
    except json.JSONDecodeError:
        parsed = {"raw": data}
    prompt = _build_prompt(parsed, language)
    return _ollama._generate(prompt)


# ── Resources ──────────────────────────────────────────────────────────────────────


@mcp.resource("skyfall://modules")
def resource_modules() -> str:
    """List all available MCP tools/modules in SkyFall."""
    tools = [
        "Domain/IP Analysis: skyfall_domain_* (DNS, WHOIS, TLS, WAF, subdomains, "
        "cookies, certificate transparency, hosts, JS secrets), skyfall_ip_domains, "
        "skyfall_reverse_whois, skyfall_reverse_whois_query, skyfall_ip_security, "
        "skyfall_ip_ip2location",
        "Shodan: skyfall_shodan_* (host, search, count, facets, filters, tokens, "
        "queries, domain info, honeyscore, exploits, scans, alerts, catalog)",
        "Username Search: skyfall_username_search, skyfall_maigret_search, "
        "skyfall_username_merged (confirmed by both engines)",
        "Social: skyfall_social_search, skyfall_bluesky_*, skyfall_mastodon_*, "
        "skyfall_instagram_profile",
        "Telegram: skyfall_telegram_* (OSINT id/username/bot token, analyzer "
        "channels/graph/run/start, downloader and avatar jobs)",
        "Reddit OSINT: skyfall_reddit_* (report, posts, comments, removed, "
        "identifiers, activity, affiliations, archive_search)",
        "Email Search: skyfall_email_* (IntelX, HIBP, combined, headers/EML)",
        "Leaks: skyfall_leak_check, skyfall_infostealer_search, skyfall_leakcheck, "
        "skyfall_hibp, skyfall_dehashed",
        "Geo: skyfall_geo_sun_shadow, skyfall_shadow_geolocate, skyfall_firms_fires, "
        "skyfall_gdacs_disasters, skyfall_geo_report",
        "Archive: skyfall_archive_url, skyfall_archive_availability, "
        "skyfall_archive_today, skyfall_archive_check, skyfall_archive_snapshots, "
        "skyfall_archive_save",
        "Phone OSINT: skyfall_phone_* (parse, reverse lookup, leaks, 7tel.ru)",
        "GitHub OSINT: skyfall_github_* (user, repos, commits, secrets, dork)",
        "Blockchain: skyfall_blockchain_search (10 chains)",
        "MAC: skyfall_mac_locate (5 providers), skyfall_mac_vendor (OUI vendor)",
        "Wi-Fi: skyfall_wifi_database_search (configured WiGLE DB; BSSID/SSID; "
        "passwords omitted), skyfall_wifi_map_* (public hotspot map)",
        "Camera Inventory: skyfall_camera_inventory (camlist.net, cached)",
        "IP Logger: skyfall_ip_logger_* (templates, start/stop, status, hits)",
        "Proxy / Downloads: skyfall_proxy_*, skyfall_system_proxy_get, "
        "skyfall_download",
        "File Analysis: skyfall_file_* (info, metadata, VT, tail, strings)",
        "Metadata: skyfall_metadata_formats, skyfall_metadata_remove",
        "Steganography: skyfall_steganography_* (LSB, spectral, EOI, tail, ELA, full)",
        "Dorking: skyfall_dorking_search (DDG/SearXNG), skyfall_dork_categories, "
        "skyfall_dork_category",
        "Graph: skyfall_graph_* (nodes/edges, TG import, transforms, "
        "PNG/SVG export, GUI)",
        "Cases: skyfall_cases_list, skyfall_case_get, skyfall_case_create, "
        "skyfall_case_save, skyfall_case_read, skyfall_case_current, "
        "skyfall_case_open, skyfall_case_results, skyfall_case_search, "
        "skyfall_case_note_add, skyfall_case_notes, skyfall_case_timeline, "
        "skyfall_case_export",
        "Settings: skyfall_settings_get, skyfall_settings_set",
        "Report: skyfall_generate_report (via Ollama)",
        "Ollama: skyfall_ollama_* (list, set model, set URL)",
    ]
    return "\n".join(tools)


@mcp.resource("skyfall://settings")
def resource_settings() -> str:
    """Show configured API keys (masked) and SkyFall settings."""
    safe = {}
    for key, val in _settings.items():
        if "api" in key.lower() or "token" in key.lower() or "key" in key.lower():
            safe[key] = (
                val[:8] + "..."
                if val and len(val) > 8
                else ("set" if val else "not set")
            )
        else:
            safe[key] = val
    return _extract_json(safe)


# ── Main ──────────────────────────────────────────────────────────────────────────


async def _make_s4f():
    from src.modules.search4faces import Search4Faces

    return Search4Faces()


@mcp.tool()
async def skyfall_s4f_search(image_path: str, max_results: int = 500) -> str:
    """Search for face matches on search4faces.com using a local image file."""
    s4f = await _make_s4f()
    profiles = await s4f.search_face(image_path, max_results)
    return _extract_json(profiles)


def main():
    parser = argparse.ArgumentParser(description="SkyFall MCP Server")
    parser.add_argument(
        "--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)"
    )
    parser.add_argument("--port", type=int, default=9877, help="Port (default: 9877)")
    parser.add_argument(
        "--ollama-url", default="http://127.0.0.1:11434", help="Ollama base URL"
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse"],
        default="stdio",
        help="Transport protocol (default: stdio)",
    )
    args = parser.parse_args()

    mcp.settings.host = args.host
    mcp.settings.port = args.port
    mcp.settings.auth = _auth_settings(args.host, args.port)
    _token_verifier.set_resource_server_url(_resource_server_url(args.host, args.port))

    _ollama.set_base_url(args.ollama_url)

    logger.info(f"Starting SkyFall MCP Server ({args.transport})")
    logger.info(f"Ollama URL: {args.ollama_url}")
    logger.info(f"Settings loaded from: {CONFIG_FILE}")
    logger.info("MCP auth: enabled (bearer token required)")

    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
