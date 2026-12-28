import os
import random
import socket
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse


def default_proxy_file() -> Path:
    return Path.home() / ".skyfall" / "proxies.txt"


def first_proxy_from_text(text: str) -> str | None:
    for line in str(text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    return None


def first_proxy_from_file(path: str | os.PathLike | None = None) -> str | None:
    proxy_path = Path(path).expanduser() if path else default_proxy_file()
    try:
        return first_proxy_from_text(proxy_path.read_text(encoding="utf-8"))
    except OSError:
        return None


def proxy_url_from_settings(settings: Any) -> str | None:
    if isinstance(settings, dict):
        use_system_proxy = bool(
            settings.get("use_system_proxy") or settings.get("telegram_use_proxy")
        )
    else:
        use_system_proxy = bool(
            getattr(settings, "use_system_proxy", False)
            or getattr(settings, "telegram_use_proxy", False)
        )
    if use_system_proxy:
        try:
            from src.modules.system_proxy import get_system_proxy

            system_proxy = get_system_proxy()
        except Exception:  # noqa: BLE001 - fall back to the proxy file
            system_proxy = None
        if system_proxy:
            return str(system_proxy)
    return first_proxy_from_file()


def normalize_telegram_proxy_type(proxy_type: Any) -> str:
    """Return a Telethon-compatible proxy type for a configured scheme."""
    value = str(proxy_type or "socks5").strip().lower()
    if value in {"http", "https"}:
        return "http"
    if value in {"socks5", "socks5h"}:
        return "socks5"
    if value in {"socks4", "socks4a"}:
        return "socks4"
    return "socks5"


def proxy_url_for(proxy: Any) -> str | None:
    """Resolve the active proxy URL from a proxy controller-like object."""
    if proxy is None:
        return None
    getter = getattr(proxy, "get_proxy_url", None)
    if callable(getter):
        try:
            value = getter()
        except Exception:  # noqa: BLE001 - fall through to the file proxy
            value = None
        if value:
            return str(value)
    fallback = getattr(proxy, "get_first_proxy", None)
    if callable(fallback):
        try:
            value = fallback()
        except Exception:  # noqa: BLE001 - proxy resolution is best effort
            value = None
        if value:
            return str(value)
    return None


def proxy_text_for(proxy: Any) -> str:
    """Return a newline-separated proxy list for Telegram client rotation."""
    lines: list[str] = []

    ui = getattr(proxy, "ui", None)
    use_system = bool(
        ui is not None
        and getattr(ui, "useSystemProxyCheck", None)
        and ui.useSystemProxyCheck.isChecked()
    )
    if use_system:
        try:
            from src.modules.system_proxy import get_system_proxy

            system_proxy = get_system_proxy()
        except Exception:  # noqa: BLE001
            system_proxy = None
        if system_proxy:
            lines.append(str(system_proxy).strip())

    text_getter = getattr(proxy, "get_proxies_text", None)
    if callable(text_getter):
        try:
            text = text_getter()
        except Exception:  # noqa: BLE001
            text = ""
    else:
        text = ""
    for line in str(text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line not in lines:
            lines.append(line)

    if not lines:
        url = proxy_url_for(proxy)
        if url:
            lines.append(str(url).strip())
    return "\n".join(lines)


def refresh_engine_proxy(engine: Any, proxy: Any) -> str | None:
    """Apply the current UI/controller proxy to a Telegram engine if changed."""
    full_text = proxy_text_for(proxy)
    url = full_text or proxy_url_for(proxy)
    if engine is None or proxy is None:
        return url
    desired_url = url or ""
    desired_use = bool(url)
    config = getattr(engine, "config", None)
    unchanged = (
        isinstance(config, dict)
        and config.get("proxy_list", "") == desired_url
        and bool(config.get("use_proxy", False)) == desired_use
    )
    if unchanged:
        return url
    setter = getattr(engine, "set_proxy", None)
    if callable(setter):
        setter(url, use_proxy=desired_use)
    return url


def parse_proxies_text(text: str) -> list[tuple]:
    """Parse proxy text into a list of proxy tuples.

    Supports MTProto links, SOCKS/HTTP URLs, bare host:port and optional
    authentication. Malformed lines are skipped instead of aborting the list.
    """
    proxies = []

    def _split_host_port(value: str, default_port: int) -> tuple[str, int] | None:
        value = value.strip()
        if not value:
            return None
        if value.startswith("["):
            close = value.find("]")
            if close > 0:
                host = value[1:close]
                rest = value[close + 1:].strip()
                if rest.startswith(":"):
                    try:
                        return host, int(rest[1:].strip())
                    except ValueError:
                        return None
                return host, default_port
        if value.count(":") == 1:
            host, port_text = value.rsplit(":", 1)
            try:
                return host, int(port_text)
            except ValueError:
                return None
        if value.count(":") > 1:
            try:
                return value.rsplit(":", 1)[0].strip("[]"), int(value.rsplit(":", 1)[1])
            except ValueError:
                return None
        return value, default_port

    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        if "t.me/proxy" in line or "tg://proxy" in line:
            try:
                parsed = urlparse(
                    line
                    if "://" in line
                    else "tg://proxy?" + line.split("?", 1)[-1]
                )
                params = parse_qs(parsed.query)
                server = params.get("server", [""])[0]
                port = int(params.get("port", ["443"])[0])
                secret = params.get("secret", [""])[0]
                if server and secret:
                    proxies.append(("mtproto", server, port, secret, None))
            except (TypeError, ValueError):
                continue
            continue

        proxy_type = "socks5"
        connection_string = line

        if "://" in line:
            proxy_type, connection_string = line.split("://", 1)
            proxy_type = proxy_type.lower()

        if proxy_type == "mtproto":
            try:
                if "@" in connection_string:
                    secret, host_port = connection_string.rsplit("@", 1)
                    split = _split_host_port(host_port, 443)
                    if split:
                        host, port = split
                        proxies.append(("mtproto", host, port, secret, None))
                else:
                    parts = connection_string.rsplit(":", 2)
                    if len(parts) == 3:
                        host, port_text, secret = parts
                        proxies.append(("mtproto", host, int(port_text), secret, None))
                    else:
                        split = _split_host_port(connection_string, 443)
                        if split:
                            host, port = split
                            proxies.append(("mtproto", host, port, "", None))
            except (TypeError, ValueError):
                continue
            continue

        if proxy_type in {"http", "https"}:
            default_port = 80 if proxy_type == "http" else 443
        else:
            default_port = 1080

        try:
            if "@" in connection_string:
                auth, host_port = connection_string.rsplit("@", 1)
                user, password = auth.split(":", 1) if ":" in auth else (auth, "")
            else:
                user = password = None
                host_port = connection_string
                if ":" in connection_string and not connection_string.startswith("["):
                    parts = connection_string.split(":")
                    if len(parts) == 4:
                        host_port = f"{parts[0]}:{parts[1]}"
                        user = parts[2]
                        password = parts[3]

            split = _split_host_port(host_port, default_port)
            if not split:
                continue
            host, port = split
            if user is not None:
                proxies.append((proxy_type, host, port, user, password))
            else:
                proxies.append((proxy_type, host, port, None, None))
        except (TypeError, ValueError):
            continue

    return proxies


def load_proxies(proxies_file: str = "resources/proxies.txt") -> list[tuple]:
    """Load proxies from a file with support for multiple formats.

    Supports:
    - MTProto proxies (t.me/proxy links or host:port:secret format)
    - SOCKS5/SOCKS4/HTTP proxies with optional authentication
    - Proxies with or without protocol prefix (e.g., socks5://)

    Args:
        proxies_file (str): Path to the proxy list file.

    Returns:
        List[Tuple]: List of tuples (type, host, port, user, password).
    """
    if not os.path.exists(proxies_file):
        return []

    with open(proxies_file, encoding="utf-8") as f:
        return parse_proxies_text(f.read())


def prepare_mtproto_proxy(proxy_tuple: tuple) -> tuple:
    """Normalize an MTProto proxy tuple.

    Ensures the secret is a hex string and formats the tuple correctly.

    Args:
        proxy_tuple: Proxy tuple to normalize.

    Returns:
        tuple: Normalized proxy tuple.
    """
    if not proxy_tuple or proxy_tuple[0] != "mtproto":
        return proxy_tuple
    ptype, host, port, secret, *_ = proxy_tuple
    if isinstance(secret, bytes):
        secret = secret.hex()
    return (ptype, host, port, secret, None)


def test_proxy(proxy) -> bool:
    """Test if a proxy is reachable by attempting a TCP connection.

    Args:
        proxy: Proxy tuple (type, host, port, ...) or dict with addr/host and port.

    Returns:
        bool: True if connection succeeds, False otherwise.
    """
    try:
        if isinstance(proxy, dict):
            addr = proxy.get("addr") or proxy.get("host")
            port = proxy.get("port")
        else:
            _, addr, port, *_ = proxy
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect((str(addr), int(port)))
        sock.close()
        return True
    except Exception:
        return False


def get_working_proxy(proxies: list, max_attempts: int = 30) -> Optional:
    """Find a working proxy from a list by testing connections.

    Tests MTProto proxies first, then falls back to SOCKS proxies.

    Args:
        proxies (List): List of proxy tuples.
        max_attempts (int): Maximum number of tests per proxy type.

    Returns:
        A working proxy tuple or None if no working proxy found.
    """
    if not proxies:
        return None

    mtproto_proxies = [
        p for p in proxies if isinstance(p, tuple) and len(p) > 0 and p[0] == "mtproto"
    ]
    socks_proxies = [
        p
        for p in proxies
        if not (isinstance(p, tuple) and len(p) > 0 and p[0] == "mtproto")
    ]

    for _ in range(max_attempts):
        if mtproto_proxies:
            p = random.choice(mtproto_proxies)
            if test_proxy(p):
                return p

    for _ in range(max_attempts):
        if socks_proxies:
            p = random.choice(socks_proxies)
            if test_proxy(p):
                return p

    return None
