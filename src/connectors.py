import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog

from src.context_menus import open_dorks_list_menu
from src.controllers.username_search_controller import UsernameController
from src.libs.graph_lib import ENTITY_NAMES, GraphDropFilter
from src.modules.metadata_cleaner import remove_metadata
from src.utils import filter_list, find_text

if TYPE_CHECKING:
    from src.controllers.blockchain_controller import BlockchainController
    from src.controllers.camera_inventory_controller import CameraInventoryController
    from src.controllers.domain_controller import DomainController
    from src.controllers.dorking_controller import DorkingController
    from src.controllers.download_controller import DownloadController
    from src.controllers.file_analyzer_controller import FileAnalyzeController
    from src.controllers.github_controller import GitHubController
    from src.controllers.ip_logger_controller import IpLoggerController
    from src.controllers.mac_location_controller import MacLocationController
    from src.controllers.mail_controller import MailController
    from src.controllers.phone_controller import PhoneController
    from src.controllers.proxy_controller import Proxy
    from src.controllers.reddit_osint_controller import RedditOsintController
    from src.controllers.search4faces_controller import S4FController
    from src.controllers.settings_controller import Settings
    from src.controllers.shodan_controller import ShodanController
    from src.controllers.steganography_controller import SteganographyController
    from src.controllers.tg_analyzer_controller import TgAnalyzerController
    from src.controllers.tg_downloader_controller import TgDownloaderController
    from src.controllers.tg_osint_controller import TgOSINTController
    from src.controllers.wifi_map_controller import WifiMapController


def setup_dorking_connectors(controller: "DorkingController"):
    controller.ui.dorksCategoryList.itemDoubleClicked.connect(
        lambda item: asyncio.ensure_future(controller.load_dorks_by_category(item))
    )
    controller.ui.dorksList.itemDoubleClicked.connect(
        lambda item: asyncio.ensure_future(controller.search_dork(item))
    )

    controller.ui.dorksList.customContextMenuRequested.connect(
        lambda pos: open_dorks_list_menu(
            controller.ui.dorksList, controller.ui.customDorkEdit, pos
        )
    )

    controller.ui.dorksCategorySearchEdit.textChanged.connect(
        lambda text: filter_list(controller.ui.dorksCategoryList, text)
    )
    controller.ui.dorksListSearchEdit.textChanged.connect(
        lambda text: filter_list(controller.ui.dorksList, text)
    )

    controller.ui.dorksResultSearchEdit.textChanged.connect(
        lambda text: find_text(controller, text)
    )

    controller.ui.dorkItButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_dork())
    )


def setup_settings_connectors(settings: "Settings"):
    settings.ui.pushButton.clicked.connect(settings.save)

    button = getattr(settings.ui, "openWigleDbFileButton", None)
    if button is not None:
        button.clicked.connect(lambda: _choose_wigle_db(settings))


def _choose_wigle_db(settings: "Settings"):
    path, _ = QFileDialog.getOpenFileName(
        settings.ui,
        "Select WiGLE database",
        "",
        "WiGLE database (*.csv *.json *.db *.sqlite *.sqlite3);;All files (*)",
    )
    if not path:
        return
    edit = getattr(settings.ui, "customDbWigle", None)
    if edit is not None:
        edit.setText(path)


def setup_download_connectors(controller: "DownloadController"):
    controller.ui.downloadFromLinkButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.start_download())
    )
    controller.ui.linkToDownloadEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.start_download())
    )
    controller.ui.openDownloadedFileButton.clicked.connect(
        controller.open_last_downloaded
    )


def setup_proxies_connectors(proxy: "Proxy"):
    proxy.ui.saveProxiesButton.clicked.connect(proxy.save_proxies)


def setup_domain_connectors(controller: "DomainController"):
    ui = controller.ui
    category_actions = (
        ("infraDomainEdit", "runInfraScanButton", controller.analyze_infra),
        ("webSurfaceDomainEdit", "runWebScanButton", controller.analyze_web_surface),
        ("discoveryDomainEdit", "runDiscoveryScanButton", controller.analyze_discovery),
        ("securityDomainEdit", "runSecurityScanButton", controller.analyze_security),
        ("whoisDomainEdit", "runWhoisAnalyze", controller.analyze_whois),
    )
    for edit_name, button_name, method in category_actions:
        button = getattr(ui, button_name, None)
        if button is not None:
            button.clicked.connect(lambda _=False, m=method: asyncio.ensure_future(m()))
        edit = getattr(ui, edit_name, None)
        if edit is not None:
            edit.returnPressed.connect(lambda m=method: asyncio.ensure_future(m()))
    whois_query = getattr(ui, "reverseWhoisQueryEdit", None)
    if whois_query is not None:
        whois_query.returnPressed.connect(
            lambda: asyncio.ensure_future(controller.analyze_whois())
        )


def setup_mail_connectors(controller: "MailController"):
    controller.ui.startMailSearchButton.clicked.connect(
        lambda: (
            asyncio.ensure_future(
                controller.start_intelx_search(controller.ui.mailEdit.text())
            ),
        )
    )
    controller.ui.startHibpCheckButton.clicked.connect(
        lambda: (
            asyncio.ensure_future(
                controller.start_hibp_check(controller.ui.mailEdit.text())
            ),
        )
    )

    def _analyze_eml():
        path, _ = QFileDialog.getOpenFileName(
            controller.ui,
            "Open EML file",
            str(Path.home()),
            "Email (*.eml *.emltpl *.mbox *.txt);;All files (*)",
        )
        if path:
            asyncio.ensure_future(controller.analyze_eml_file(path))
            return
        pasted = controller.ui.mailEdit.text()
        if pasted and ("Received:" in pasted or "Authentication-Results:" in pasted):
            asyncio.ensure_future(controller.analyze_headers_text(pasted))

    if hasattr(controller.ui, "analyzeEmlButton"):
        controller.ui.analyzeEmlButton.clicked.connect(_analyze_eml)

    if hasattr(controller.ui, "emailAccountsButton"):
        controller.ui.emailAccountsButton.clicked.connect(
            lambda: asyncio.ensure_future(
                controller.check_accounts(controller.ui.mailEdit.text())
            )
        )


def setup_social_connectors(controller):
    controller.ui.socialSearchButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.search(controller.ui.socialUsernameEdit.text())
        )
    )
    controller.ui.socialUsernameEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(
            controller.search(controller.ui.socialUsernameEdit.text())
        )
    )
    controller.ui.socialBlueskyButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.search_bluesky(controller.ui.socialUsernameEdit.text())
        )
    )
    controller.ui.socialMastodonButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.search_mastodon(controller.ui.socialUsernameEdit.text())
        )
    )
    if hasattr(controller.ui, "socialInstagramButton"):
        controller.ui.socialInstagramButton.clicked.connect(
            lambda: asyncio.ensure_future(
                controller.search_instagram(controller.ui.socialUsernameEdit.text())
            )
        )


def setup_leak_connectors(controller):
    controller.ui.leakSearchAllButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.search_all(controller.ui.leakTargetEdit.text())
        )
    )
    controller.ui.leakTargetEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(
            controller.search_all(controller.ui.leakTargetEdit.text())
        )
    )
    controller.ui.leakInfostealerButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.infostealer(controller.ui.leakTargetEdit.text())
        )
    )
    controller.ui.leakLeakCheckButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.leakcheck(controller.ui.leakTargetEdit.text())
        )
    )
    controller.ui.leakHibpButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.hibp(controller.ui.leakTargetEdit.text())
        )
    )
    controller.ui.leakDehashedButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.dehashed(controller.ui.leakTargetEdit.text())
        )
    )


def setup_geo_connectors(controller):
    controller.ui.geoSunShadowButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.sun_shadow())
    )
    controller.ui.geoShadowSearchButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.shadow_search())
    )
    controller.ui.geoFirmsButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.firms())
    )
    controller.ui.geoGdacsButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.gdacs())
    )
    controller.ui.geoFullReportButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.full_report())
    )


def setup_reddit_connectors(controller: "RedditOsintController"):
    ui = controller.ui
    handlers = {
        "redditFullReportButton": controller.full_report,
        "redditPostsButton": controller.posts,
        "redditCommentsButton": controller.comments,
        "redditRemovedButton": controller.removed,
        "redditIdentifiersButton": controller.identifiers,
        "redditActivityButton": controller.activity,
        "redditAffiliationsButton": controller.affiliations,
        "redditArchiveSearchButton": controller.archive_search,
    }
    for widget_name, handler in handlers.items():
        button = getattr(ui, widget_name, None)
        if button is not None:
            button.clicked.connect(
                lambda _=False, h=handler: asyncio.ensure_future(h())
            )
    username = getattr(ui, "redditUsernameEdit", None)
    if username is not None:
        username.returnPressed.connect(
            lambda: asyncio.ensure_future(controller.full_report())
        )
    keywords = getattr(ui, "redditKeywordsEdit", None)
    if keywords is not None:
        keywords.returnPressed.connect(
            lambda: asyncio.ensure_future(controller.archive_search())
        )


def setup_archive_connectors(controller):
    controller.ui.archiveCheckButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.check(controller.ui.archiveUrlEdit.text())
        )
    )
    controller.ui.archiveUrlEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(
            controller.check(controller.ui.archiveUrlEdit.text())
        )
    )
    controller.ui.archiveAvailabilityButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.availability(controller.ui.archiveUrlEdit.text())
        )
    )
    controller.ui.archiveSnapshotsButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.snapshots(controller.ui.archiveUrlEdit.text())
        )
    )
    controller.ui.archiveSaveButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.save(controller.ui.archiveUrlEdit.text())
        )
    )
    controller.ui.archiveTodayButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.archive_today(controller.ui.archiveUrlEdit.text())
        )
    )


def setup_metadata_connectors(controller: "FileAnalyzeController"):
    controller.ui.metadataFileDropWidget.file_dropped.connect(
        lambda path: (
            asyncio.ensure_future(
                controller.start_file_analyzer(
                    controller.ui.metadataFileDropWidget.get_file_path()
                )
            ),
        )
    )

    controller.ui.getMetadataButton.clicked.connect(
        lambda: (
            asyncio.ensure_future(
                controller.start_file_analyzer(
                    controller.ui.metadataFileDropWidget.get_file_path()
                )
            ),
        )
    )

    controller.ui.cleanMetadataButton.clicked.connect(
        lambda: (
            remove_metadata(controller.ui.metadataFileDropWidget.get_file_path()),
            asyncio.ensure_future(
                controller.start_file_analyzer(
                    controller.ui.metadataFileDropWidget.get_file_path()
                )
            ),
        )
    )


def setup_steganography_connectors(controller: "SteganographyController"):
    controller.ui.steganoFileDrop.file_dropped.connect(
        lambda path: asyncio.ensure_future(
            controller.start_steganography_analysis(
                controller.ui.steganoFileDrop.get_file_path()
            )
        )
    )


def setup_s4f_connectors(controller: "S4FController"):
    controller.ui.s4fFileDropWidget.file_dropped.connect(
        lambda path: controller.on_image_dropped(
            controller.ui.s4fFileDropWidget.get_file_path()
        )
    )
    controller.ui.runS4FButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.run_search())
    )
    controller.ui.s4fSearchEdit.returnPressed.connect(controller.search_next)


def setup_username_connectors(controller: "UsernameController"):
    controller.ui.searchUsernameButton.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.start_searching(controller.ui.usernameEdit.text())
        )
    )


def setup_tg_downloader_connectors(controller: "TgDownloaderController"):
    controller.ui.telegramDownloadStart.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.start_collection(controller.build_collection_config())
        )
    )
    controller.ui.telegramDownloadAvatarsBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.start_avatar_download())
    )


def setup_tg_analyzer_connectors(controller: "TgAnalyzerController"):
    from datetime import datetime, timedelta

    from PySide6.QtCore import QDateTime

    controller.ui.telegramAnalyzerLoadDBButton.clicked.connect(
        controller.choose_database
    )

    controller.ui.telegramAnalyzerStartDate.setDateTime(
        QDateTime(datetime.now() - timedelta(days=365))
    )
    controller.ui.telegramAnalyzerEndDate.setDateTime(QDateTime(datetime.now()))
    controller.ui.telegramAnalyzerMinReplies.setValue(1)

    controller.ui.telegramAnalyzerLoadChannelsButton.clicked.connect(
        lambda: controller.load_channels(controller.ui.pathToStorageEdit.text())
    )
    controller.ui.runTelegramAnalyzerBtn.clicked.connect(
        lambda: asyncio.ensure_future(
            controller.run_analysis(controller.build_analysis_params())
        )
    )
    if hasattr(controller.ui, "tgToGraphButton"):
        controller.ui.tgToGraphButton.clicked.connect(
            lambda: asyncio.ensure_future(controller.send_to_main_graph())
        )


def setup_github_connectors(controller: "GitHubController"):
    controller.ui.githubUserSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_user())
    )
    controller.ui.githubRepoSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_repos())
    )
    controller.ui.githubEmailSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_emails())
    )
    controller.ui.githubCommitSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_commits())
    )
    controller.ui.githubSecretSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_secrets())
    )
    controller.ui.githubDorkSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_dork())
    )


def setup_shodan_connectors(controller: "ShodanController"):
    ui = controller.ui
    ui.shodanHostBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.host_lookup())
    )
    ui.shodanSearchBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search())
    )
    ui.shodanCountBtn.clicked.connect(lambda: asyncio.ensure_future(controller.count()))
    ui.shodanFacetsBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.facets())
    )
    ui.shodanQueriesBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.community_queries())
    )
    ui.shodanDnsBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.domain_info())
    )
    ui.shodanHoneyscoreBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.honeyscore())
    )
    ui.shodanExploitsBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.exploits())
    )
    ui.shodanInfoBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.account_info())
    )
    ui.shodanMyIpBtn.clicked.connect(lambda: asyncio.ensure_future(controller.my_ip()))
    ui.shodanCatalogBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.catalog())
    )
    ui.shodanScanBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.request_scan())
    )
    ui.shodanScanStatusBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.scan_status())
    )
    ui.shodanAlertCreateBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.create_alert())
    )
    ui.shodanAlertListBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.list_alerts())
    )
    ui.shodanAlertDeleteBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.delete_alert())
    )
    ui.shodanToGraphBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.send_to_graph())
    )
    ui.shodanTargetEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.search())
    )
    ui.shodanDomainEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.domain_info())
    )
    ui.shodanExploitEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.exploits())
    )


def setup_phone_connectors(controller: "PhoneController"):
    controller.ui.phoneParseBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.parse_validate())
    )
    controller.ui.phoneLookupBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.reverse_lookup())
    )
    controller.ui.phoneLeakBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.check_leaks())
    )
    controller.ui.phone7telBtn.clicked.connect(
        lambda: asyncio.ensure_future(controller.search_7tel())
    )


def setup_mac_location_connectors(controller: "MacLocationController"):
    controller.ui.checkMacAddrButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.start_searching())
    )


def setup_ip_logger_connectors(controller: "IpLoggerController"):
    controller.ui.ipLoggerStartButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.toggle_server())
    )
    controller.ui.ipLoggerPortEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.toggle_server())
    )
    controller.ui.ipLoggerSiteSelector.currentIndexChanged.connect(
        controller.site_changed
    )


def setup_tg_connectors(controller: "TgOSINTController"):
    controller.ui.runTgOsintButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.analyze())
    )
    controller.ui.tgOsintEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.analyze())
    )


def setup_wifi_map_connectors(controller: "WifiMapController"):
    controller.ui.wifiSearchButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.search())
    )
    controller.ui.wifiCityEdit.returnPressed.connect(
        lambda: asyncio.ensure_future(controller.search())
    )
    open_only = getattr(controller.ui, "wifiOpenOnlyCheckBox", None)
    if open_only is not None:
        open_only.toggled.connect(
            lambda _checked: asyncio.ensure_future(controller.search())
        )


def setup_camera_inventory_connectors(controller: "CameraInventoryController"):
    controller.ui.cameraLoadButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.load_from_url())
    )
    controller.ui.cameraFilterEdit.textChanged.connect(controller.filter_changed)


def setup_blockchain_connectors(controller: "BlockchainController"):
    controller.ui.bcSearchButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.search())
    )


def setup_graph_connectors(ui, node_controller, case_manager=None):
    def graph_data_dir() -> str:
        if case_manager:
            return case_manager.get_graph_dir()
        fallback = Path.home() / ".skyfall" / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)

    def export_graph():
        path, _ = QFileDialog.getSaveFileName(
            ui, "Export Graph", graph_data_dir(), "JSON (*.json)"
        )
        if path:
            ui.graphWidget.save_to_json(path)

    def import_graph():
        from PySide6.QtWidgets import QMessageBox

        from src.modules.graph_io import GRAPH_FILE_FILTER, load_graph_file

        if ui.graphWidget._has_nodes():
            answer = QMessageBox.question(
                ui,
                "Import Graph",
                "Importing replaces the current graph.\nContinue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        path, _ = QFileDialog.getOpenFileName(
            ui,
            "Import Graph",
            graph_data_dir(),
            f"{GRAPH_FILE_FILTER};;JSON (*.json);;GraphML (*.graphml);;"
            "GEXF (*.gexf);;CSV (*.csv)",
        )
        if not path:
            return
        try:
            data = load_graph_file(path)
        except Exception as e:
            QMessageBox.critical(ui, "Import Graph", f"Failed to import graph:\n{e}")
            return
        ui.graphWidget.push_undo_state()
        ui.graphWidget.from_dict(data)

    def export_graph_image():
        from src.modules.graph_io import export_scene_image

        path, _ = QFileDialog.getSaveFileName(
            ui, "Export Graph Image", graph_data_dir(), "PNG (*.png);;SVG (*.svg)"
        )
        if not path:
            return
        try:
            export_scene_image(ui.graphWidget.scene(), path)
        except Exception as e:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(ui, "Export Image", f"Failed to export image:\n{e}")

    def clear_graph():
        from PySide6.QtWidgets import QMessageBox

        if ui.graphWidget._has_nodes():
            answer = QMessageBox.question(
                ui,
                "Clear Graph",
                "Remove every node and edge from the canvas?\nThis cannot be undone.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        ui.graphWidget.clear_graph()

    def on_search_text_changed(text):
        ui.graphWidget.set_filter(text)

    def on_filter_combo_changed(text):
        ui.graphWidget.set_type_filter(text)

    def on_clear_filter():
        ui.graphSearchEdit.setText("")
        ui.graphFilterCombo.setCurrentIndex(0)
        ui.graphWidget.clear_filters()

    ui.actionExportGraph.triggered.connect(export_graph)
    ui.actionImportGraph.triggered.connect(import_graph)
    ui.actionExportGraphImage.triggered.connect(export_graph_image)
    ui.actionClearGraph.triggered.connect(clear_graph)
    ui.actionFitGraph.triggered.connect(lambda: ui.graphWidget.fit_to_view())
    ui.graphSearchEdit.textChanged.connect(on_search_text_changed)
    ui.graphClearFilterButton.clicked.connect(on_clear_filter)
    ui.graphFilterCombo.currentTextChanged.connect(on_filter_combo_changed)

    ui.graphFilterCombo.addItem("All Types")
    for etype in ENTITY_NAMES:
        ui.graphFilterCombo.addItem(etype)

    _add_graph_tooltips(ui)

    from PySide6.QtGui import QKeySequence, QShortcut

    focus_search = QShortcut(QKeySequence("Ctrl+F"), ui.graphTab)
    focus_search.activated.connect(ui.graphWidget.focus_search)

    # Let the whole graph tab open a dropped graph file, not only the canvas.
    ui.graphTab.setAcceptDrops(True)
    ui.graphTab.installEventFilter(GraphDropFilter(ui.graphWidget, ui.graphTab))

    ui.entitySearchEdit.textChanged.connect(ui.entityPalette.set_filter)

    ui.nodeTypeCombo.addItems(ENTITY_NAMES)
    ui.nodeEvidenceList.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    ui.nodeEvidenceList.itemDoubleClicked.connect(node_controller._open_evidence)
    ui.nodeEvidenceList.customContextMenuRequested.connect(
        node_controller._evidence_context_menu
    )
    ui.nodeTitleEdit.textChanged.connect(node_controller._on_title_changed)
    ui.nodeTypeCombo.currentTextChanged.connect(node_controller._on_type_changed)
    ui.nodeContentEdit.textChanged.connect(node_controller._on_content_changed)
    ui.nodeEvidenceAddFileBtn.clicked.connect(node_controller._add_file)
    ui.nodeEvidenceAddUrlBtn.clicked.connect(node_controller._add_url)
    ui.nodeEvidenceRemoveBtn.clicked.connect(node_controller._remove_evidence)
    ui.graphWidget.selectionChanged.connect(node_controller.show_node)


# Short hints for graph actions; kept next to the connectors that make them work.
_GRAPH_TOOLTIPS = {
    "actionExportGraph": "Save the graph as a JSON file",
    "actionImportGraph": "Load a graph (JSON, GraphML, GEXF or CSV)",
    "actionExportGraphImage": "Export the canvas as PNG or SVG",
    "actionClearGraph": "Remove every node and edge",
    "actionFitGraph": "Zoom to fit all nodes (F)",
    "graphSearchEdit": "Filter nodes by title, type or content (Ctrl+F)",
    "graphClearFilterButton": "Reset the search and type filters",
    "graphFilterCombo": "Show only one entity type",
    "graphWidget": (
        "Drag to select \u00b7 middle-drag to pan \u00b7 scroll to zoom\n"
        "Double-click empty canvas to add an entity\n"
        "F fits the view \u00b7 Shift+F frames the selection \u00b7 Ctrl+F searches\n"
        "Ctrl+T runs a transform on the selection\n"
        "Ctrl+C / Ctrl+X / Ctrl+V copy, cut and paste \u00b7 Ctrl+D duplicates\n"
        "Ctrl+Z undoes \u00b7 Ctrl+Shift+Z redoes \u00b7 Delete removes the selection\n"
        "Ctrl+Shift+M toggles the minimap\n"
        "Drop a .json / .graphml / .gexf / .csv file to open it"
    ),
}


def _add_graph_tooltips(ui):
    for name, tip in _GRAPH_TOOLTIPS.items():
        widget = getattr(ui, name, None)
        if widget is not None:
            widget.setToolTip(tip)


def setup_graph_transform_connectors(ui, controller):
    ui.graphWidget._transform_controller = controller


def setup_graph_layout_connectors(controller):
    from PySide6.QtGui import QActionGroup

    from src.modules.graph_layout import LAYOUT_ALGORITHMS

    actions = {
        "spring": controller.ui.actionLayoutSpring,
        "kamada_kawai": controller.ui.actionLayoutKamadaKawai,
        "shell": controller.ui.actionLayoutShell,
        "spectral": controller.ui.actionLayoutSpectral,
        "circular": controller.ui.actionLayoutCircular,
        "hierarchical": controller.ui.actionLayoutHierarchical,
        "telegram": controller.ui.actionLayoutTelegram,
    }
    group = QActionGroup(controller.ui.menuGraphLayout)
    group.setExclusive(True)
    controller._layout_action_group = group

    for algorithm, label in LAYOUT_ALGORITHMS.items():
        action = actions[algorithm]
        action.setText(label)
        group.addAction(action)
        action.triggered.connect(
            lambda checked=False, selected=algorithm: controller.apply_layout(selected)
        )


def setup_mcp_connectors(controller):
    controller.ui.mcpToggleButton.clicked.connect(controller.toggle)


def setup_report_connectors(controller):
    controller.ui.generateReportButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.generate_report())
    )
    controller.ui.saveReportButton.clicked.connect(controller.save_report)

    controller.ui.updateOllamaListButton.clicked.connect(
        lambda: asyncio.ensure_future(controller.update_ollama_models())
    )
