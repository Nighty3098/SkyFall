from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from src.modules.tg.proxy import first_proxy_from_text

if TYPE_CHECKING:
    from PySide6.QtWidgets import QMainWindow

    from src.controllers.settings_controller import Settings

CONFIG_DIR = Path.home() / ".skyfall"
PROXY_FILE = CONFIG_DIR / "proxies.txt"


class Proxy:
    def __init__(self, ui: "QMainWindow", settings: "Settings | None" = None):
        logger.debug("Init: Proxy")
        self.ui = ui
        self.settings = settings
        self._load_proxies()

    def _load_proxies(self):
        try:
            with open(PROXY_FILE, encoding="utf-8") as proxies_file:
                content = proxies_file.read()
                logger.debug(f"Loaded: {PROXY_FILE}")
                self.ui.proxyListEdit.setPlainText(content)
        except FileNotFoundError:
            logger.error("Proxy file not found")

    def get_proxies_text(self) -> str:
        return self.ui.proxyListEdit.toPlainText()

    def get_proxy_url(self) -> str | None:
        """Return the proxy URL used across the app.

        Returns the system proxy if useSystemProxyCheck is enabled,
        otherwise the first valid proxy from the proxy editor.
        """
        if self.ui.useSystemProxyCheck.isChecked():
            from src.modules.system_proxy import get_system_proxy

            proxy = get_system_proxy()
            if proxy:
                return proxy
        return self.get_first_proxy()

    def get_first_proxy(self) -> str | None:
        return first_proxy_from_text(self.get_proxies_text())

    def save_proxies(self):
        try:
            PROXY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(PROXY_FILE, "w", encoding="utf-8") as proxies_file:
                logger.debug(f"Saving proxies to: {PROXY_FILE}")
                proxies_file.write(self.ui.proxyListEdit.toPlainText())
        except Exception as e:
            logger.error(f"Saving proxy error: {e}")
            return
        if self.settings is not None:
            self.settings.save()
