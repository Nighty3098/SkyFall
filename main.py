import time

start = time.perf_counter()

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "thirdparty" / "txfetch"))

# Windows consoles default to a legacy code page (e.g. cp1251 on Russian
# systems), which cannot encode the box-drawing characters in the startup
# banner and crashes the app with UnicodeEncodeError. Force UTF-8 and fall
# back to replacement characters so printing never kills startup.
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from loguru import logger

from logger_setup import setup_logging

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--debug", action="store_true")
    args = parser.parse_args()
    setup_logging(args.debug)

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
from qasync import QEventLoop

from src.case_manager import CaseManager
from src.connectors import (
    setup_archive_connectors,
    setup_blockchain_connectors,
    setup_camera_inventory_connectors,
    setup_domain_connectors,
    setup_dorking_connectors,
    setup_download_connectors,
    setup_geo_connectors,
    setup_github_connectors,
    setup_graph_connectors,
    setup_graph_layout_connectors,
    setup_graph_transform_connectors,
    setup_ip_logger_connectors,
    setup_leak_connectors,
    setup_mac_location_connectors,
    setup_mail_connectors,
    setup_mcp_connectors,
    setup_metadata_connectors,
    setup_phone_connectors,
    setup_proxies_connectors,
    setup_reddit_connectors,
    setup_s4f_connectors,
    setup_settings_connectors,
    setup_shodan_connectors,
    setup_social_connectors,
    setup_steganography_connectors,
    setup_tg_analyzer_connectors,
    setup_tg_connectors,
    setup_tg_downloader_connectors,
    setup_username_connectors,
    setup_wifi_map_connectors,
)
from src.controllers.archive_controller import ArchiveController
from src.controllers.blockchain_controller import BlockchainController
from src.controllers.camera_inventory_controller import CameraInventoryController
from src.controllers.domain_controller import DomainController
from src.controllers.dorking_controller import DorkingController
from src.controllers.download_controller import DownloadController
from src.controllers.file_analyzer_controller import FileAnalyzeController
from src.controllers.geo_controller import GeoController
from src.controllers.github_controller import GitHubController
from src.controllers.graph_entity_controller import GraphEntityController
from src.controllers.graph_layout_controller import GraphLayoutController
from src.controllers.graph_node_controller import GraphNodeController
from src.controllers.graph_stats_controller import GraphStatsController
from src.controllers.graph_transform_controller import GraphTransformController
from src.controllers.ip_logger_controller import IpLoggerController
from src.controllers.leak_controller import LeakController
from src.controllers.mac_location_controller import MacLocationController
from src.controllers.mail_controller import MailController
from src.controllers.phone_controller import PhoneController
from src.controllers.proxy_controller import Proxy
from src.controllers.reddit_osint_controller import RedditOsintController
from src.controllers.search4faces_controller import S4FController
from src.controllers.settings_controller import Settings
from src.controllers.shodan_controller import ShodanController
from src.controllers.social_controller import SocialController
from src.controllers.steganography_controller import SteganographyController
from src.controllers.tg_analyzer_controller import TgAnalyzerController
from src.controllers.tg_downloader_controller import TgDownloaderController
from src.controllers.tg_osint_controller import TgOSINTController
from src.controllers.username_search_controller import UsernameController
from src.controllers.wifi_map_controller import WifiMapController
from src.libs.graph_lib import GraphWidget, NodeItem
from src.libs.graph_panel import EntityPalette
from src.mcp_controller import McpController
from src.modules.archive_search import ArchiveSearch
from src.modules.blockchain_search import BlockchainSearch
from src.modules.domain_analyzer import DomainAnalyzer
from src.modules.dorks_search_engine import DorksSearchEngine
from src.modules.downloader import DownloadManager
from src.modules.email_accounts import EmailAccounts
from src.modules.email_header_analyzer import EmailHeaderAnalyzer
from src.modules.file_analyzer import FileAnalyzer
from src.modules.geo_analysis import GeoAnalysis
from src.modules.github_search import GitHubSearch
from src.modules.google_dorks import GoogleDorksDB
from src.modules.ip_logger import IpLogger
from src.modules.leak_search import LeakSearch
from src.modules.mac import MacTools
from src.modules.maigret_search import MaigretSearch
from src.modules.mail_search_engine import MailSearchEngine
from src.modules.phone_search import PhoneSearch
from src.modules.reddit_osint import RedditOsint
from src.modules.registry import MODULES
from src.modules.search4faces import Search4Faces
from src.modules.shodan_search import ShodanSearch
from src.modules.social_search import SocialSearch
from src.modules.steganography import SteganographyAnalyzer
from src.modules.tg.proxy import (
    proxy_text_for,
    refresh_engine_proxy,
)
from src.modules.tg_analyzer import TgAnalyzer
from src.modules.tg_downloader import TgDownloader
from src.modules.tg_osint import TgOSINT
from src.modules.username_search import UsernameSearch
from src.modules.wifi_map import WifiMap
from src.modules.wigle_db import WigleDb
from src.shortcuts import ShortcutManager
from src.ui.drop_widget import DropWidget
from src.ui.rich_output_browser import RichOutputBrowser, is_rich_output_widget
from src.ui.setup_blur import set_window_blur, setup_window_effects
from src.ui.setup_ui import setup_ui
from src.ui.tg_settings_tab import augment_settings_tabs
from src.ui.window_controls import setup_window_controls
from src.ui.window_resize import WindowResizeFilter
from src.updates_manager import UpdatesManager
from version import app_version


class Loader(QUiLoader):
    def createWidget(self, class_name, parent=None, name=""):
        if is_rich_output_widget(class_name, name):
            widget = RichOutputBrowser(parent)
            widget.setObjectName(name)
            return widget
        if class_name == "DropWidget":
            widget = DropWidget(parent)
            widget.setObjectName(name)
            return widget
        if class_name == "GraphWidget":
            widget = GraphWidget(parent)
            widget.setObjectName(name)
            return widget
        if class_name == "EntityPalette":
            widget = EntityPalette(parent)
            widget.setObjectName(name)
            return widget
        if class_name == "QWebEngineView":
            widget = QWebEngineView(parent)
            widget.setObjectName(name)
            widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            widget.page().setBackgroundColor(Qt.GlobalColor.transparent)
            return widget
        return super().createWidget(class_name, parent, name)


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        self.__version__ = app_version

        print(f"""
┌─────────────────────────────────────────────────────────────────┐
│                                                                 │
│            _______ __          _______       __ __              │
│           |   _   |  |--.--.--|   _   .---.-|  |  |             │
│           |   1___|    <|  |  |.  1___|  _  |  |  |             │
│           |____   |__|__|___  |.  __) |___._|__|__|             │
│           |:  1   |     |_____|:  |                             │
│           |::.. . |           |::.|                             │
│           `-------'           `---'                             │
│                                                                 │
│                       SkyFall Ver {self.__version__}                         │
│                      Coded by Nighty3098                        │
│                 https://nighty3098.vercel.app                   │
└─────────────────────────────────────────────────────────────────┘
            """)
        super().__init__(parent)

        ui_file = Path(__file__).parent / "resources" / "form.ui"
        self.ui = Loader().load(ui_file)
        self.setCentralWidget(self.ui)
        augment_settings_tabs(self.ui)

        self.settings = Settings(self.ui)
        setup_settings_connectors(self.settings)
        # Always frameless: the "Frameless Window" checkbox was removed from
        # the settings UI, so there is no longer a user-controlled flag here.
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)

        self.case_manager = CaseManager(self.ui.menu_SkyFall)
        self._init_modules()
        self.settings.on_save(self._sync_tokens)
        self.settings.on_save(self._apply_window_blur)
        setup_ui(self)
        self.case_manager.set_graph_widget(self.ui.graphWidget)
        self._wire_case_auto_save()
        self.case_manager.caseChanged.connect(self._on_case_changed)
        setup_window_controls(self)
        self._window_resize_filter = WindowResizeFilter(self)
        self._window_resize_filter.install()
        self.ui.actionNew_case.triggered.connect(self.case_manager.create_case)
        self.ui.actionOpen_case.triggered.connect(self.case_manager.open_case)
        self.ui.actionExit.triggered.connect(self.close)
        self.ui.actionAbout.triggered.connect(self._show_about)
        self.ui.actionOpenGitHub.triggered.connect(self._open_github)
        self._shortcuts_manager = ShortcutManager(
            self, self.ui.mainStackedWidget, self.ui.menuListWidget
        )

        resources_dir = Path(__file__).resolve().parent / "resources"
        self.init_font(resources_dir / "Caveat-VariableFont_wght.ttf")
        self.init_font(resources_dir / "IosevkaCharonMono-Regular.ttf")
        self.init_font(resources_dir / "BebasNeue-Regular.ttf")

        self._fit_to_screen()
        setup_window_effects(self, self.settings.window_blur)

        self._updates_manager = UpdatesManager()
        is_update_available, new_version = self._updates_manager.check_version()
        if is_update_available:
            self._show_update_info(new_version)

    def _fit_to_screen(self):
        # Defer until the layout has calculated the real size hints.
        QTimer.singleShot(0, self._do_fit_to_screen)

    def _apply_screen_limits(self):
        """Constrain the window to the current screen (windowed mode only).

        Returns the screen's available geometry, or None when no screen is
        available.
        """
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return None

        available = screen.availableGeometry()
        minimum = self.minimumSizeHint()

        # The layout minimum can be wider than the screen (e.g. macOS with
        # display scaling), and then the window manager keeps the window wider
        # than the display. An explicit minimum lets it shrink to fit; resetting
        # it to 0 keeps the layout-driven minimum on larger screens.
        if minimum.width() > available.width() or minimum.height() > available.height():
            self.setMinimumSize(
                min(minimum.width(), available.width()),
                min(minimum.height(), available.height()),
            )
        else:
            self.setMinimumSize(0, 0)

        self.setMaximumSize(available.width(), available.height())
        return available

    def _do_fit_to_screen(self):
        if self.isFullScreen():
            return

        available = self._apply_screen_limits()
        if available is None:
            return

        # Maximized/minimized windows are positioned by the window manager.
        if self.isMaximized() or self.isMinimized():
            return

        minimum = self.minimumSizeHint()

        # Startup size: 2/3 of screen width, 70% of screen height.
        width = min(int(available.width() * 2 / 3), available.width())
        height = min(int(available.height() * 0.7), available.height())
        width = max(width, min(minimum.width(), available.width()))
        height = max(height, min(minimum.height(), available.height()))

        self.resize(width, height)

        frame = self.frameGeometry()
        frame.moveCenter(available.center())
        self.move(frame.topLeft())

    def changeEvent(self, event):
        # Track fullscreen transitions: macOS needs the size limits lifted so
        # the window manager can take over the screen, and re-applied on exit.
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isFullScreen():
                self.setMaximumSize(16777215, 16777215)  # QWIDGETSIZE_MAX
            else:
                self._apply_screen_limits()

        super().changeEvent(event)

    def init_font(self, font_path: Path):
        font_id = QFontDatabase.addApplicationFont(str(font_path))

        if font_id == -1:
            logger.error(f"Error loading font: {font_path}")
            return None

        font_families = QFontDatabase.applicationFontFamilies(font_id)
        if font_families:
            logger.debug(f"Loaded font: {font_path}")
            return font_families[0]
        return None

    def closeEvent(self, event):
        if not getattr(self, "_shutdown_complete", False):
            event.ignore()
            if not getattr(self, "_shutdown_started", False):
                self._shutdown_started = True
                self._close_task = asyncio.ensure_future(self._shutdown())
            return
        super().closeEvent(event)

    async def _shutdown(self):
        if hasattr(self, "case_manager"):
            try:
                case_saved = self.case_manager.shutdown()
            except Exception:
                logger.exception("Failed to flush the current case")
                case_saved = False
            if not case_saved:
                self._shutdown_started = False
                QMessageBox.warning(
                    self,
                    "Case not saved",
                    "The current case could not be saved. Resolve the storage "
                    "problem and close SkyFall again.",
                )
                return
        if hasattr(self, "mcpController"):
            try:
                self.mcpController.cleanup()
            except Exception:
                logger.exception("Failed to stop the MCP controller")
        if hasattr(self, "fileAnalyzer"):
            try:
                await self.fileAnalyzer.close()
            except Exception:
                logger.exception("Failed to close the file analyzer")
        if hasattr(self, "tgOSINT"):
            try:
                await self.tgOSINT.close()
            except Exception:
                logger.exception("Failed to close the TG OSINT client")
        if hasattr(self, "ipLogger"):
            try:
                await self.ipLogger.stop()
            except Exception:
                logger.exception("Failed to stop the IP logger server")
        self._shutdown_complete = True
        self.close()

    def eventFilter(self, obj, event):
        if obj is getattr(self.ui, "sourceCodeLinkLabel", None) and event.type() in (
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseButtonDblClick,
        ):
            self._open_github()
            return True
        return super().eventFilter(obj, event)

    def _wire_case_auto_save(self):
        for module in MODULES:
            for name in module.widgets:
                widget = getattr(self.ui, name, None)
                if widget is None:
                    continue
                widget.textChanged.connect(
                    lambda n=name, w=widget: self.case_manager.save_result(
                        n, w.toPlainText()
                    )
                )

    def _on_case_changed(self, _path: str):
        """Swap panel contents without triggering autosave."""
        state = self.case_manager.panel_state()
        for module in MODULES:
            for name in module.widgets:
                widget = getattr(self.ui, name, None)
                if widget is None:
                    continue
                widget.blockSignals(True)
                try:
                    setter = getattr(widget, "setPlainText", None)
                    if callable(setter):
                        setter("")
                    else:
                        clear = getattr(widget, "clear", None)
                        if callable(clear):
                            clear()
                    restored = str((state.get(name) or {}).get("markdown") or "")
                    if restored:
                        widget.setPlainText(restored)
                finally:
                    widget.blockSignals(False)

        if hasattr(self, "tgDownloader"):
            try:
                self.tgDownloader.path = self.case_manager.get_tg_dir()
            except Exception:
                logger.exception("Could not switch Telegram downloader storage")

    def _init_modules(self):
        logger.debug("Init modules")

        self.proxy = Proxy(self.ui, settings=self.settings)
        from pathlib import Path

        from src.modules.tg.session import default_session_dir

        tg_data_path = str(Path.home() / ".skyfall" / "data")
        tg_session_dir = str(default_session_dir())
        tg_case_path = (
            self.case_manager.get_tg_dir()
            if self.case_manager.current_case_path
            else tg_data_path
        )
        self.dorksSearchEngine = DorksSearchEngine()
        self.downloadManager = DownloadManager()
        self.googleDorksDB = GoogleDorksDB()
        self.githubSearch = GitHubSearch(self.settings.github_token)
        self.shodanSearch = ShodanSearch(self.settings.shodan_api_key)
        self.phoneSearch = PhoneSearch()
        self.usernameSearch = UsernameSearch()
        self.macTools = MacTools()
        self.wifiMap = WifiMap()
        self.wigleDb = WigleDb(getattr(self.settings, "custom_db_wigle", ""))
        self.ipLogger = IpLogger()
        self.cameraInventoryController = CameraInventoryController(self.ui)
        self.maigretSearch = MaigretSearch()
        self.domainAnalyzer = DomainAnalyzer(
            self.settings.virustotal_api_key,
            self.settings.google_safe_api_key,
            self.settings.ipinfo_api_key,
            getattr(self.settings, "abuseipdb_api_key", ""),
            getattr(self.settings, "greynoise_api_key", ""),
            getattr(self.settings, "whoisfreaks_api_key", ""),
            getattr(self.settings, "ipgeolocation_api_key", ""),
            getattr(self.settings, "ip2locationio_api_key", ""),
        )
        self.tgAnalyzer = TgAnalyzer()
        telegram_proxy_text = proxy_text_for(self.proxy)
        telegram_use_proxy = bool(
            telegram_proxy_text
            and (
                (
                    getattr(self.ui, "telegramUseProxyCheck", None)
                    and self.ui.telegramUseProxyCheck.isChecked()
                )
                or (
                    getattr(self.ui, "useSystemProxyCheck", None)
                    and self.ui.useSystemProxyCheck.isChecked()
                )
            )
        )
        self.tgOSINT = TgOSINT(
            {
                "api_id": self.ui.tgApiKeyEdit.text(),
                "api_hash": self.ui.telegramApiHashEdit.text(),
                "phone": self.ui.telegramPhoneEdit.text(),
                "path": tg_case_path,
                "session_path": tg_session_dir,
                "use_proxy": telegram_use_proxy,
                "proxy_list": telegram_proxy_text if telegram_use_proxy else "",
            }
        )
        self.tgDownloader = TgDownloader(
            {
                "api_id": self.ui.tgApiKeyEdit.text(),
                "api_hash": self.ui.telegramApiHashEdit.text(),
                "channel": "",
                "path": tg_case_path,
                "session_path": tg_session_dir,
                "use_proxy": telegram_use_proxy,
                "proxy_list": telegram_proxy_text if telegram_use_proxy else "",
            }
        )
        self.fileAnalyzer = FileAnalyzer(self.settings.virustotal_api_key)
        self.stegAnalyzer = SteganographyAnalyzer()
        self.search4faces = Search4Faces()
        self.mailSearchEngine = MailSearchEngine(
            self.settings.intelligent_x_api_key,
            self.settings.hibp_api_key,
        )
        self.emailHeaderAnalyzer = EmailHeaderAnalyzer(
            ip2locationio_api_key=getattr(self.settings, "ip2locationio_api_key", "")
        )
        self.emailAccounts = EmailAccounts()
        self.socialSearch = SocialSearch()
        self.redditOsint = RedditOsint(
            client_id=getattr(self.settings, "reddit_client_id", ""),
            client_secret=getattr(self.settings, "reddit_client_secret", ""),
        )
        self.leakSearch = LeakSearch()
        self.geoAnalysis = GeoAnalysis()
        self.archiveSearch = ArchiveSearch()
        self.blockchainSearch = BlockchainSearch(
            {
                "trongrid_api_key": self.settings.trongrid_api_key,
                "etherscan_api_key": self.settings.etherscan_api_key,
                "bscscan_api_key": self.settings.bscscan_api_key,
                "tonapi_api_key": self.settings.tonapi_api_key,
                "helius_api_key": self.settings.helius_api_key,
            }
        )

        self._sync_tokens(self.settings)

    def _apply_window_blur(self, settings):
        set_window_blur(self, settings.window_blur)

    def _sync_tokens(self, settings):
        self.githubSearch._token = settings.github_token
        self.githubSearch._headers["Authorization"] = f"Bearer {settings.github_token}"

        self.shodanSearch.set_api_key(settings.shodan_api_key)

        self.domainAnalyzer.API_KEYS["VIRUSTOTAL"] = settings.virustotal_api_key
        self.domainAnalyzer.API_KEYS["GOOGLE_SAFE"] = settings.google_safe_api_key
        self.domainAnalyzer.API_KEYS["IPINFO"] = settings.ipinfo_api_key
        self.domainAnalyzer.update_threat_keys(
            getattr(settings, "abuseipdb_api_key", ""),
            getattr(settings, "greynoise_api_key", ""),
            getattr(settings, "whoisfreaks_api_key", ""),
            getattr(settings, "ipgeolocation_api_key", ""),
            getattr(settings, "ip2locationio_api_key", ""),
        )

        self.mailSearchEngine.api_key = settings.intelligent_x_api_key
        self.mailSearchEngine.headers["x-key"] = settings.intelligent_x_api_key
        self.mailSearchEngine.hibp_api_key = settings.hibp_api_key

        self.fileAnalyzer.update_api_key(settings.virustotal_api_key)

        if hasattr(self, "emailHeaderAnalyzer"):
            self.emailHeaderAnalyzer.ip2locationio_api_key = getattr(
                settings, "ip2locationio_api_key", ""
            )

        if hasattr(self, "ipLogger"):
            self.ipLogger.set_api_key(getattr(settings, "ip2locationio_api_key", ""))

        if hasattr(self, "wigleDb"):
            self.wigleDb.set_source(getattr(settings, "custom_db_wigle", ""))
        if hasattr(self, "wifiMapController"):
            self.wifiMapController.custom_db_changed()

        self.blockchainSearch._set_env_keys(
            {
                "trongrid_api_key": settings.trongrid_api_key,
                "etherscan_api_key": settings.etherscan_api_key,
                "bscscan_api_key": settings.bscscan_api_key,
                "tonapi_api_key": settings.tonapi_api_key,
                "helius_api_key": settings.helius_api_key,
            }
        )

        if hasattr(self, "tgDownloader"):
            self.tgDownloader.api_id = settings.tg_api_key
            self.tgDownloader.api_hash = settings.telegram_api_hash
            proxy_text = (
                proxy_text_for(self.proxy) if hasattr(self, "proxy") else ""
            )
            downloader_use_proxy = bool(
                proxy_text
                and (
                    (
                        getattr(self.ui, "telegramUseProxyCheck", None)
                        and self.ui.telegramUseProxyCheck.isChecked()
                    )
                    or (
                        getattr(self.ui, "useSystemProxyCheck", None)
                        and self.ui.useSystemProxyCheck.isChecked()
                    )
                )
            )
            if isinstance(getattr(self.tgDownloader, "config", None), dict):
                self.tgDownloader.config["proxy_list"] = (
                    proxy_text if downloader_use_proxy else ""
                )
                self.tgDownloader.config["use_proxy"] = downloader_use_proxy
            self.tgDownloader.proxy_list_str = (
                proxy_text if downloader_use_proxy else ""
            )
            self.tgDownloader.use_proxy = downloader_use_proxy

        if hasattr(self, "tgOSINT"):
            self.tgOSINT.api_id = settings.tg_api_key
            self.tgOSINT.api_hash = settings.telegram_api_hash
            self.tgOSINT.phone = getattr(settings, "telegram_phone", "")
            if hasattr(self, "proxy"):
                refresh_engine_proxy(self.tgOSINT, self.proxy)

        if hasattr(self, "leakSearch"):
            self.leakSearch.keys = {
                "leakcheck_api_key": getattr(settings, "leakcheck_api_key", ""),
                "dehashed_email": getattr(settings, "dehashed_email", ""),
                "dehashed_api_key": getattr(settings, "dehashed_api_key", ""),
                "hibp_api_key": settings.hibp_api_key,
            }
            if hasattr(self, "leakController"):
                self.leakController.keys = self.leakSearch.keys
        if hasattr(self, "geoAnalysis"):
            self.geoAnalysis.firms_key = getattr(settings, "firms_map_key", "")
            if hasattr(self, "geoController"):
                self.geoController.firms_key = self.geoAnalysis.firms_key

        if hasattr(self, "redditOsint"):
            self.redditOsint.set_credentials(
                getattr(settings, "reddit_client_id", ""),
                getattr(settings, "reddit_client_secret", ""),
            )

    def _show_update_info(self, new_version):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import QDialog, QLabel, QSpacerItem, QVBoxLayout

        dlg = QDialog(self)
        dlg.setWindowTitle("SkyFall Updates")
        dlg.resize(600, 600)
        dlg.setMinimumSize(300, 400)

        bg_path = Path(__file__).parent / "resources" / "bg.webp"
        bg_pixmap = QPixmap(str(bg_path)) if bg_path.exists() else QPixmap()

        if not bg_pixmap.isNull():
            from PySide6.QtGui import QColor, QPainter

            def on_paint(event):
                painter = QPainter(dlg)
                scaled = bg_pixmap.scaled(
                    dlg.size(),
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                )
                x = (dlg.width() - scaled.width()) // 2
                y = (dlg.height() - scaled.height()) // 2
                painter.drawPixmap(x, y, scaled)
                painter.fillRect(dlg.rect(), QColor(0, 0, 0, 140))

            dlg.paintEvent = on_paint

        layout = QVBoxLayout(dlg)
        layout.setAlignment(Qt.AlignCenter)

        layout.addSpacerItem(QSpacerItem(0, 300))

        text = QLabel(
            f"""<h1>SkyFall {self.__version__}</h1>"""
            f"<p>New version available: {new_version}</p>"
            "<p><a href='https://github.com/Nighty3098/SkyFall' "
            "style='color: #00BCD4; text-decoration: none;'"
            ">Download new version</a></p>"
        )
        text.setMinimumWidth(300)
        text.setMinimumHeight(100)
        text.setStyleSheet("background-color: black; border-radius: 20px;")
        text.setAlignment(Qt.AlignCenter)
        text.setOpenExternalLinks(True)
        layout.addWidget(text)

        dlg.exec()

    def _show_about(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import QDialog, QLabel, QSpacerItem, QVBoxLayout

        dlg = QDialog(self)
        dlg.setWindowTitle("About SkyFall")
        dlg.resize(400, 500)
        dlg.setMinimumSize(300, 400)

        bg_path = Path(__file__).parent / "resources" / "bg.webp"
        bg_pixmap = QPixmap(str(bg_path)) if bg_path.exists() else QPixmap()

        if not bg_pixmap.isNull():
            from PySide6.QtGui import QColor, QPainter

            def on_paint(event):
                painter = QPainter(dlg)
                scaled = bg_pixmap.scaled(
                    dlg.size(),
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                )
                x = (dlg.width() - scaled.width()) // 2
                y = (dlg.height() - scaled.height()) // 2
                painter.drawPixmap(x, y, scaled)
                painter.fillRect(dlg.rect(), QColor(0, 0, 0, 140))

            dlg.paintEvent = on_paint

        layout = QVBoxLayout(dlg)
        layout.setAlignment(Qt.AlignCenter)

        layout.addSpacerItem(QSpacerItem(0, 300))

        text = QLabel(
            f"""<h1>SkyFall {self.__version__}</h1>"""
            "<p>OSINT investigation toolkit</p>"
            "<p>Coded by <a href='https://nighty3098.vercel.app' "
            "style='color: #00BCD4; text-decoration: none;'>Nighty3098</a></p>"
        )
        text.setMinimumWidth(300)
        text.setMinimumHeight(100)
        text.setStyleSheet("background-color: black; border-radius: 20px;")
        text.setAlignment(Qt.AlignCenter)
        text.setOpenExternalLinks(True)
        layout.addWidget(text)

        dlg.exec()

    def _open_github(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl("https://github.com/Nighty3098/SkyFall"))

    async def _async_init(self):
        logger.debug("Init controllers")

        self.dorkingController = DorkingController(
            self.ui, self.googleDorksDB, self.dorksSearchEngine
        )
        await self.dorkingController.load_categories()

        self.downloadController = DownloadController(
            self.ui,
            self.downloadManager,
            settings=self.settings,
            case_manager=self.case_manager,
            proxy=self.proxy,
        )
        setup_download_connectors(self.downloadController)

        self.domainController = DomainController(self.ui, self.domainAnalyzer)
        self.fileAnalyzeController = FileAnalyzeController(self.ui, self.fileAnalyzer)
        self.stegController = SteganographyController(self.ui, self.stegAnalyzer)
        self.mailController = MailController(
            self.ui,
            self.mailSearchEngine,
            header_analyzer=self.emailHeaderAnalyzer,
            email_accounts=self.emailAccounts,
        )
        self.usernameController = UsernameController(
            self.ui,
            self.usernameSearch,
            self.maigretSearch,
            proxy=self.proxy,
            case_manager=self.case_manager,
        )
        self.socialController = SocialController(self.ui, self.socialSearch)
        self.redditController = RedditOsintController(
            self.ui,
            self.redditOsint,
            proxy=self.proxy,
            case_manager=self.case_manager,
        )
        self.leakController = LeakController(
            self.ui,
            self.leakSearch,
            keys={
                "leakcheck_api_key": getattr(self.settings, "leakcheck_api_key", ""),
                "dehashed_email": getattr(self.settings, "dehashed_email", ""),
                "dehashed_api_key": getattr(self.settings, "dehashed_api_key", ""),
                "hibp_api_key": self.settings.hibp_api_key,
            },
        )
        self.geoController = GeoController(
            self.ui,
            self.geoAnalysis,
            firms_key=getattr(self.settings, "firms_map_key", ""),
        )
        self.archiveController = ArchiveController(self.ui, self.archiveSearch)
        self.macLocationController = MacLocationController(self.ui, self.macTools)
        self.wifiMapController = WifiMapController(self.ui, self.wifiMap, self.wigleDb)
        self.ipLoggerController = IpLoggerController(self.ui, self.ipLogger)
        self.tgOsintController = TgOSINTController(
            self.ui, self.tgOSINT, proxy=self.proxy
        )
        self.tgDownloaderController = TgDownloaderController(
            self.ui,
            self.tgDownloader,
            self.proxy,
            self.case_manager,
            file_analyzer=self.fileAnalyzer,
        )
        self.tgAnalyzerController = TgAnalyzerController(
            self.ui, self.tgAnalyzer, graph_widget=self.ui.graphWidget
        )
        self.githubController = GitHubController(self.ui, self.githubSearch)
        self.shodanController = ShodanController(
            self.ui,
            self.shodanSearch,
            graph_widget=self.ui.graphWidget,
        )
        self.phoneController = PhoneController(
            self.ui,
            self.phoneSearch,
            numverify_key=self.settings.numverify_api_key,
            abstractapi_key=self.settings.abstractapi_api_key,
            intelx_key=self.settings.intelligent_x_api_key,
        )

        self.blockchainController = BlockchainController(self.ui, self.blockchainSearch)
        self.nodeController = GraphNodeController(self.ui)
        self.graphStatsController = GraphStatsController(self.ui, self.ui.graphWidget)
        self.s4fController = S4FController(self.ui, self.search4faces)

        setup_dorking_connectors(self.dorkingController)
        setup_domain_connectors(self.domainController)
        setup_metadata_connectors(self.fileAnalyzeController)
        setup_steganography_connectors(self.stegController)
        setup_mail_connectors(self.mailController)
        setup_username_connectors(self.usernameController)
        setup_social_connectors(self.socialController)
        setup_reddit_connectors(self.redditController)
        setup_leak_connectors(self.leakController)
        setup_geo_connectors(self.geoController)
        setup_archive_connectors(self.archiveController)
        setup_tg_downloader_connectors(self.tgDownloaderController)
        setup_tg_analyzer_connectors(self.tgAnalyzerController)
        setup_proxies_connectors(self.proxy)
        setup_github_connectors(self.githubController)
        setup_shodan_connectors(self.shodanController)
        setup_phone_connectors(self.phoneController)
        setup_mac_location_connectors(self.macLocationController)
        setup_wifi_map_connectors(self.wifiMapController)
        asyncio.ensure_future(self.wifiMapController.show_world())
        setup_ip_logger_connectors(self.ipLoggerController)
        setup_tg_connectors(self.tgOsintController)
        from src.controllers.tg_login_controller import setup_tg_login_connectors

        setup_tg_login_connectors(
            self.ui, self.tgOSINT, self.proxy, settings=self.settings
        )
        setup_camera_inventory_connectors(self.cameraInventoryController)
        asyncio.ensure_future(self.cameraInventoryController.load_from_url())
        setup_blockchain_connectors(self.blockchainController)
        setup_s4f_connectors(self.s4fController)

        self.graphTransformController = GraphTransformController(
            self.ui.graphWidget,
            {
                "domain_analyzer": self.domainAnalyzer,
                "username_search": self.usernameSearch,
                "maigret_search": self.maigretSearch,
                "reddit_osint": self.redditOsint,
                "phone_search": self.phoneSearch,
                "mac_location": self.macTools,
                "mail_search": self.mailSearchEngine,
                "email_accounts": self.emailAccounts,
                "social_search": self.socialSearch,
                "leak_search": self.leakSearch,
                "geo_analysis": self.geoAnalysis,
                "archive_search": self.archiveSearch,
                "github_search": self.githubSearch,
                "shodan_search": self.shodanSearch,
                "file_analyzer": self.fileAnalyzer,
                "steg_analyzer": self.stegAnalyzer,
                "search4faces": self.search4faces,
                "dorks_search_engine": self.dorksSearchEngine,
                "blockchain_search": self.blockchainSearch,
                "email_header_analyzer": self.emailHeaderAnalyzer,
                "tg_analyzer": self.tgAnalyzer,
                "tg_osint": self.tgOSINT,
                "proxy": self.proxy,
                "settings": self.settings,
            },
        )
        setup_graph_transform_connectors(self.ui, self.graphTransformController)
        setup_graph_connectors(self.ui, self.nodeController, self.case_manager)

        self.graphEntityController = GraphEntityController(self.ui, self.ui.graphWidget)

        self.graphLayoutController = GraphLayoutController(self.ui, self.ui.graphWidget)
        setup_graph_layout_connectors(self.graphLayoutController)

        self.mcpController = McpController(self.ui)
        self.mcpController.set_graph_bridge(
            self.ui.graphWidget,
            NodeItem,
            self.graphTransformController,
            case_manager=self.case_manager,
        )
        setup_mcp_connectors(self.mcpController)


if __name__ == "__main__":
    # QtWebEngine needs shared OpenGL contexts; without this the map view can
    # stay blank on some drivers even though the page itself loaded.
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)

    app = QApplication(sys.argv)

    app.setApplicationName("skyfall")
    app.setOrganizationName("skyfall")
    app.setDesktopFileName("skyfall")
    widget = MainWindow()

    logger.debug(f"Startup time: {time.perf_counter() - start:.2f} sec")
    widget.show()

    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    widget._async_init_task = asyncio.ensure_future(widget._async_init())
    loop.run_forever()
    loop.close()
