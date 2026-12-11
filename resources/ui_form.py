# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'form.ui'
##
## Created by: Qt User Interface Compiler version 6.11.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient,
    QCursor, QFont, QFontDatabase, QGradient,
    QIcon, QImage, QKeySequence, QLinearGradient,
    QPainter, QPalette, QPixmap, QRadialGradient,
    QTransform)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
    QDateTimeEdit, QDoubleSpinBox, QFrame, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMenuBar, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QSpacerItem,
    QSpinBox, QSplitter, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget)

from src.libs.graph_lib import GraphWidget
from src.libs.graph_panel import EntityPalette
from src.ui.drop_widget import DropWidget

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1322, 897)
        self.actionNew_case = QAction(MainWindow)
        self.actionNew_case.setObjectName(u"actionNew_case")
        self.actionOpen_case = QAction(MainWindow)
        self.actionOpen_case.setObjectName(u"actionOpen_case")
        self.actionExit = QAction(MainWindow)
        self.actionExit.setObjectName(u"actionExit")
        self.actionAbout = QAction(MainWindow)
        self.actionAbout.setObjectName(u"actionAbout")
        self.actionOpenGitHub = QAction(MainWindow)
        self.actionOpenGitHub.setObjectName(u"actionOpenGitHub")
        self.actionToggleNavigation = QAction(MainWindow)
        self.actionToggleNavigation.setObjectName(u"actionToggleNavigation")
        self.actionExportGraph = QAction(MainWindow)
        self.actionExportGraph.setObjectName(u"actionExportGraph")
        self.actionImportGraph = QAction(MainWindow)
        self.actionImportGraph.setObjectName(u"actionImportGraph")
        self.actionClearGraph = QAction(MainWindow)
        self.actionClearGraph.setObjectName(u"actionClearGraph")
        self.actionFitGraph = QAction(MainWindow)
        self.actionFitGraph.setObjectName(u"actionFitGraph")
        self.actionExportGraphImage = QAction(MainWindow)
        self.actionExportGraphImage.setObjectName(u"actionExportGraphImage")
        self.actionLayoutSpring = QAction(MainWindow)
        self.actionLayoutSpring.setObjectName(u"actionLayoutSpring")
        self.actionLayoutSpring.setCheckable(True)
        self.actionLayoutSpring.setChecked(True)
        self.actionLayoutKamadaKawai = QAction(MainWindow)
        self.actionLayoutKamadaKawai.setObjectName(u"actionLayoutKamadaKawai")
        self.actionLayoutKamadaKawai.setCheckable(True)
        self.actionLayoutShell = QAction(MainWindow)
        self.actionLayoutShell.setObjectName(u"actionLayoutShell")
        self.actionLayoutShell.setCheckable(True)
        self.actionLayoutSpectral = QAction(MainWindow)
        self.actionLayoutSpectral.setObjectName(u"actionLayoutSpectral")
        self.actionLayoutSpectral.setCheckable(True)
        self.actionLayoutCircular = QAction(MainWindow)
        self.actionLayoutCircular.setObjectName(u"actionLayoutCircular")
        self.actionLayoutCircular.setCheckable(True)
        self.actionLayoutHierarchical = QAction(MainWindow)
        self.actionLayoutHierarchical.setObjectName(u"actionLayoutHierarchical")
        self.actionLayoutHierarchical.setCheckable(True)
        self.actionLayoutTelegram = QAction(MainWindow)
        self.actionLayoutTelegram.setObjectName(u"actionLayoutTelegram")
        self.actionLayoutTelegram.setCheckable(True)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.horizontalLayout_10 = QHBoxLayout(self.centralwidget)
        self.horizontalLayout_10.setSpacing(0)
        self.horizontalLayout_10.setObjectName(u"horizontalLayout_10")
        self.horizontalLayout_10.setContentsMargins(0, 0, 0, 0)
        self.horizontalLayout_6 = QHBoxLayout()
        self.horizontalLayout_6.setSpacing(0)
        self.horizontalLayout_6.setObjectName(u"horizontalLayout_6")
        self.horizontalLayout_6.setContentsMargins(0, 0, 0, 0)
        self.menuListWidget = QListWidget(self.centralwidget)
        self.menuListWidget.setObjectName(u"menuListWidget")
        self.menuListWidget.setMinimumSize(QSize(210, 0))
        self.menuListWidget.setMaximumSize(QSize(210, 16777215))
        self.menuListWidget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.menuListWidget.setTextElideMode(Qt.TextElideMode.ElideRight)

        self.horizontalLayout_6.addWidget(self.menuListWidget)

        self.mainStackedWidget = QTabWidget(self.centralwidget)
        self.mainStackedWidget.setObjectName(u"mainStackedWidget")
        self.mainStackedWidget.setTabPosition(QTabWidget.TabPosition.North)
        self.mainStackedWidget.setTabBarAutoHide(True)
        self.mainTab = QWidget()
        self.mainTab.setObjectName(u"mainTab")
        self.horizontalLayout_7 = QHBoxLayout(self.mainTab)
        self.horizontalLayout_7.setSpacing(8)
        self.horizontalLayout_7.setObjectName(u"horizontalLayout_7")
        self.horizontalLayout_7.setContentsMargins(12, 12, 12, 12)
        self.verticalLayout_21 = QVBoxLayout()
        self.verticalLayout_21.setSpacing(8)
        self.verticalLayout_21.setObjectName(u"verticalLayout_21")
        self.verticalLayout_21.setContentsMargins(0, 0, 0, 0)
        self.verticalSpacer_5 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_21.addItem(self.verticalSpacer_5)

        self.winTitle = QLabel(self.mainTab)
        self.winTitle.setObjectName(u"winTitle")
        font = QFont()
        font.setBold(True)
        font.setItalic(False)
        self.winTitle.setFont(font)
        self.winTitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_21.addWidget(self.winTitle)

        self.sourceCodeLinkLabel = QLabel(self.mainTab)
        self.sourceCodeLinkLabel.setObjectName(u"sourceCodeLinkLabel")
        self.sourceCodeLinkLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_21.addWidget(self.sourceCodeLinkLabel)

        self.mainTabSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_21.addItem(self.mainTabSpacer)

        self.currentIpLabel = QPushButton(self.mainTab)
        self.currentIpLabel.setObjectName(u"currentIpLabel")

        self.verticalLayout_21.addWidget(self.currentIpLabel)

        self.label_12 = QLabel(self.mainTab)
        self.label_12.setObjectName(u"label_12")
        self.label_12.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_21.addWidget(self.label_12)


        self.horizontalLayout_7.addLayout(self.verticalLayout_21)

        self.mainStackedWidget.addTab(self.mainTab, "")
        self.graphTab = QWidget()
        self.graphTab.setObjectName(u"graphTab")
        self.graphMainLayout = QVBoxLayout(self.graphTab)
        self.graphMainLayout.setSpacing(8)
        self.graphMainLayout.setObjectName(u"graphMainLayout")
        self.graphMainLayout.setContentsMargins(12, 12, 12, 12)
        self.graphSplitter = QSplitter(self.graphTab)
        self.graphSplitter.setObjectName(u"graphSplitter")
        self.graphSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.entityPanel = QWidget(self.graphSplitter)
        self.entityPanel.setObjectName(u"entityPanel")
        self.entityLayout = QVBoxLayout(self.entityPanel)
        self.entityLayout.setSpacing(8)
        self.entityLayout.setObjectName(u"entityLayout")
        self.entityLayout.setContentsMargins(0, 0, 0, 0)
        self.entityPanelCaption = QLabel(self.entityPanel)
        self.entityPanelCaption.setObjectName(u"entityPanelCaption")

        self.entityLayout.addWidget(self.entityPanelCaption)

        self.entitySearchEdit = QLineEdit(self.entityPanel)
        self.entitySearchEdit.setObjectName(u"entitySearchEdit")

        self.entityLayout.addWidget(self.entitySearchEdit)

        self.entityPalette = EntityPalette(self.entityPanel)
        self.entityPalette.setObjectName(u"entityPalette")
        self.entityPalette.setMinimumSize(QSize(200, 0))
        self.verticalLayout_23 = QVBoxLayout(self.entityPalette)
        self.verticalLayout_23.setSpacing(8)
        self.verticalLayout_23.setObjectName(u"verticalLayout_23")
        self.verticalLayout_23.setContentsMargins(0, 0, 0, 0)

        self.entityLayout.addWidget(self.entityPalette)

        self.graphStatsRelationshipsCaption = QLabel(self.entityPanel)
        self.graphStatsRelationshipsCaption.setObjectName(u"graphStatsRelationshipsCaption")

        self.entityLayout.addWidget(self.graphStatsRelationshipsCaption)

        self.graphStatsRelationshipList = QListWidget(self.entityPanel)
        self.graphStatsRelationshipList.setObjectName(u"graphStatsRelationshipList")
        self.graphStatsRelationshipList.setMinimumSize(QSize(0, 200))
        self.graphStatsRelationshipList.setMaximumSize(QSize(16777215, 200))
        self.graphStatsRelationshipList.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.graphStatsRelationshipList.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.graphStatsRelationshipList.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.graphStatsRelationshipList.setIconSize(QSize(12, 12))

        self.entityLayout.addWidget(self.graphStatsRelationshipList)

        self.graphStatsEntitiesCaption = QLabel(self.entityPanel)
        self.graphStatsEntitiesCaption.setObjectName(u"graphStatsEntitiesCaption")

        self.entityLayout.addWidget(self.graphStatsEntitiesCaption)

        self.graphStatsEntityList = QListWidget(self.entityPanel)
        self.graphStatsEntityList.setObjectName(u"graphStatsEntityList")
        self.graphStatsEntityList.setMinimumSize(QSize(0, 200))
        self.graphStatsEntityList.setMaximumSize(QSize(16777215, 200))
        self.graphStatsEntityList.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.graphStatsEntityList.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.graphStatsEntityList.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.graphStatsEntityList.setIconSize(QSize(12, 12))

        self.entityLayout.addWidget(self.graphStatsEntityList)

        self.graphSplitter.addWidget(self.entityPanel)
        self.graphCenterPanel = QWidget(self.graphSplitter)
        self.graphCenterPanel.setObjectName(u"graphCenterPanel")
        self.graphCenterLayout = QVBoxLayout(self.graphCenterPanel)
        self.graphCenterLayout.setSpacing(8)
        self.graphCenterLayout.setObjectName(u"graphCenterLayout")
        self.graphCenterLayout.setContentsMargins(0, 0, 0, 0)
        self.graphHeaderLayout = QHBoxLayout()
        self.graphHeaderLayout.setSpacing(8)
        self.graphHeaderLayout.setObjectName(u"graphHeaderLayout")
        self.graphHeaderLayout.setContentsMargins(0, 0, 0, 0)
        self.graphCenterCaption = QLabel(self.graphCenterPanel)
        self.graphCenterCaption.setObjectName(u"graphCenterCaption")

        self.graphHeaderLayout.addWidget(self.graphCenterCaption)

        self.graphHeaderSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.graphHeaderLayout.addItem(self.graphHeaderSpacer)

        self.graphHintLabel = QLabel(self.graphCenterPanel)
        self.graphHintLabel.setObjectName(u"graphHintLabel")

        self.graphHeaderLayout.addWidget(self.graphHintLabel)


        self.graphCenterLayout.addLayout(self.graphHeaderLayout)

        self.graphSearchLayout = QHBoxLayout()
        self.graphSearchLayout.setSpacing(8)
        self.graphSearchLayout.setObjectName(u"graphSearchLayout")
        self.graphSearchLayout.setContentsMargins(0, 0, 0, 0)
        self.graphSearchEdit = QLineEdit(self.graphCenterPanel)
        self.graphSearchEdit.setObjectName(u"graphSearchEdit")
        self.graphSearchEdit.setClearButtonEnabled(True)

        self.graphSearchLayout.addWidget(self.graphSearchEdit)

        self.graphClearFilterButton = QPushButton(self.graphCenterPanel)
        self.graphClearFilterButton.setObjectName(u"graphClearFilterButton")
        self.graphClearFilterButton.setMinimumSize(QSize(150, 0))

        self.graphSearchLayout.addWidget(self.graphClearFilterButton)

        self.graphFilterCombo = QComboBox(self.graphCenterPanel)
        self.graphFilterCombo.setObjectName(u"graphFilterCombo")
        self.graphFilterCombo.setMinimumSize(QSize(150, 0))

        self.graphSearchLayout.addWidget(self.graphFilterCombo)


        self.graphCenterLayout.addLayout(self.graphSearchLayout)

        self.graphWidget = GraphWidget(self.graphCenterPanel)
        self.graphWidget.setObjectName(u"graphWidget")
        self.graphWidget.setStyleSheet(u"border: none;")

        self.graphCenterLayout.addWidget(self.graphWidget)

        self.horizontalLayout_12 = QHBoxLayout()
        self.horizontalLayout_12.setObjectName(u"horizontalLayout_12")
        self.horizontalLayout_12.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.horizontalLayout_12.setContentsMargins(-1, 0, -1, -1)
        self.graphStatsSummary = QLabel(self.graphCenterPanel)
        self.graphStatsSummary.setObjectName(u"graphStatsSummary")
        self.graphStatsSummary.setMaximumSize(QSize(16777215, 20))
        self.graphStatsSummary.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        self.graphStatsSummary.setWordWrap(True)

        self.horizontalLayout_12.addWidget(self.graphStatsSummary)

        self.graphStatsMeta = QLabel(self.graphCenterPanel)
        self.graphStatsMeta.setObjectName(u"graphStatsMeta")
        self.graphStatsMeta.setMaximumSize(QSize(16777215, 20))
        self.graphStatsMeta.setWordWrap(True)

        self.horizontalLayout_12.addWidget(self.graphStatsMeta)


        self.graphCenterLayout.addLayout(self.horizontalLayout_12)

        self.graphSplitter.addWidget(self.graphCenterPanel)
        self.verticalWidget = QWidget(self.graphSplitter)
        self.verticalWidget.setObjectName(u"verticalWidget")
        self.verticalWidget.setMinimumSize(QSize(0, 0))
        self.verticalWidget.setMaximumSize(QSize(16777215, 16777215))
        self.verticalLayout_13 = QVBoxLayout(self.verticalWidget)
        self.verticalLayout_13.setSpacing(8)
        self.verticalLayout_13.setObjectName(u"verticalLayout_13")
        self.verticalLayout_13.setContentsMargins(0, 0, 0, 0)
        self.selectionPanelCaption = QLabel(self.verticalWidget)
        self.selectionPanelCaption.setObjectName(u"selectionPanelCaption")

        self.verticalLayout_13.addWidget(self.selectionPanelCaption)

        self.graphNodeTitleCaption = QLabel(self.verticalWidget)
        self.graphNodeTitleCaption.setObjectName(u"graphNodeTitleCaption")

        self.verticalLayout_13.addWidget(self.graphNodeTitleCaption)

        self.nodeTitleEdit = QLineEdit(self.verticalWidget)
        self.nodeTitleEdit.setObjectName(u"nodeTitleEdit")

        self.verticalLayout_13.addWidget(self.nodeTitleEdit)

        self.graphNodeTypeCaption = QLabel(self.verticalWidget)
        self.graphNodeTypeCaption.setObjectName(u"graphNodeTypeCaption")

        self.verticalLayout_13.addWidget(self.graphNodeTypeCaption)

        self.nodeTypeCombo = QComboBox(self.verticalWidget)
        self.nodeTypeCombo.setObjectName(u"nodeTypeCombo")

        self.verticalLayout_13.addWidget(self.nodeTypeCombo)

        self.graphNodeContentCaption = QLabel(self.verticalWidget)
        self.graphNodeContentCaption.setObjectName(u"graphNodeContentCaption")

        self.verticalLayout_13.addWidget(self.graphNodeContentCaption)

        self.nodeContentEdit = QPlainTextEdit(self.verticalWidget)
        self.nodeContentEdit.setObjectName(u"nodeContentEdit")
        self.nodeContentEdit.setMinimumSize(QSize(250, 80))

        self.verticalLayout_13.addWidget(self.nodeContentEdit)

        self.graphNodeEvidenceCaption = QLabel(self.verticalWidget)
        self.graphNodeEvidenceCaption.setObjectName(u"graphNodeEvidenceCaption")

        self.verticalLayout_13.addWidget(self.graphNodeEvidenceCaption)

        self.nodeEvidenceList = QListWidget(self.verticalWidget)
        self.nodeEvidenceList.setObjectName(u"nodeEvidenceList")

        self.verticalLayout_13.addWidget(self.nodeEvidenceList)

        self.nodeEvidenceBtnLayout = QHBoxLayout()
        self.nodeEvidenceBtnLayout.setSpacing(8)
        self.nodeEvidenceBtnLayout.setObjectName(u"nodeEvidenceBtnLayout")
        self.nodeEvidenceBtnLayout.setContentsMargins(0, 0, 0, 0)
        self.nodeEvidenceAddFileBtn = QPushButton(self.verticalWidget)
        self.nodeEvidenceAddFileBtn.setObjectName(u"nodeEvidenceAddFileBtn")

        self.nodeEvidenceBtnLayout.addWidget(self.nodeEvidenceAddFileBtn)

        self.nodeEvidenceAddUrlBtn = QPushButton(self.verticalWidget)
        self.nodeEvidenceAddUrlBtn.setObjectName(u"nodeEvidenceAddUrlBtn")

        self.nodeEvidenceBtnLayout.addWidget(self.nodeEvidenceAddUrlBtn)

        self.nodeEvidenceRemoveBtn = QPushButton(self.verticalWidget)
        self.nodeEvidenceRemoveBtn.setObjectName(u"nodeEvidenceRemoveBtn")

        self.nodeEvidenceBtnLayout.addWidget(self.nodeEvidenceRemoveBtn)


        self.verticalLayout_13.addLayout(self.nodeEvidenceBtnLayout)

        self.graphSplitter.addWidget(self.verticalWidget)

        self.graphMainLayout.addWidget(self.graphSplitter)

        self.mainStackedWidget.addTab(self.graphTab, "")
        self.usernameSearchTab = QWidget()
        self.usernameSearchTab.setObjectName(u"usernameSearchTab")
        self.gridLayout_8 = QGridLayout(self.usernameSearchTab)
        self.gridLayout_8.setSpacing(8)
        self.gridLayout_8.setObjectName(u"gridLayout_8")
        self.gridLayout_8.setContentsMargins(12, 12, 12, 12)
        self.usernameResultsDebug = QPlainTextEdit(self.usernameSearchTab)
        self.usernameResultsDebug.setObjectName(u"usernameResultsDebug")

        self.gridLayout_8.addWidget(self.usernameResultsDebug, 2, 0, 1, 2)

        self.horizontalLayout_8 = QHBoxLayout()
        self.horizontalLayout_8.setSpacing(8)
        self.horizontalLayout_8.setObjectName(u"horizontalLayout_8")
        self.horizontalLayout_8.setContentsMargins(0, 0, 0, 0)
        self.usernameEdit = QLineEdit(self.usernameSearchTab)
        self.usernameEdit.setObjectName(u"usernameEdit")

        self.horizontalLayout_8.addWidget(self.usernameEdit)

        self.searchUsernameButton = QPushButton(self.usernameSearchTab)
        self.searchUsernameButton.setObjectName(u"searchUsernameButton")
        self.searchUsernameButton.setMinimumSize(QSize(200, 0))

        self.horizontalLayout_8.addWidget(self.searchUsernameButton)


        self.gridLayout_8.addLayout(self.horizontalLayout_8, 0, 0, 1, 2)

        self.usernameSearchProgress = QProgressBar(self.usernameSearchTab)
        self.usernameSearchProgress.setObjectName(u"usernameSearchProgress")
        self.usernameSearchProgress.setValue(0)

        self.gridLayout_8.addWidget(self.usernameSearchProgress, 3, 0, 1, 2)

        self.mainStackedWidget.addTab(self.usernameSearchTab, "")
        self.mailToolsTab = QWidget()
        self.mailToolsTab.setObjectName(u"mailToolsTab")
        self.horizontalLayout_4 = QHBoxLayout(self.mailToolsTab)
        self.horizontalLayout_4.setSpacing(8)
        self.horizontalLayout_4.setObjectName(u"horizontalLayout_4")
        self.horizontalLayout_4.setContentsMargins(12, 12, 12, 12)
        self.mailSplitter = QSplitter(self.mailToolsTab)
        self.mailSplitter.setObjectName(u"mailSplitter")
        self.mailSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.mailSettingsSection = QWidget(self.mailSplitter)
        self.mailSettingsSection.setObjectName(u"mailSettingsSection")
        self.verticalLayout_19 = QVBoxLayout(self.mailSettingsSection)
        self.verticalLayout_19.setSpacing(8)
        self.verticalLayout_19.setObjectName(u"verticalLayout_19")
        self.verticalLayout_19.setContentsMargins(0, 0, 0, 0)
        self.mailEdit = QLineEdit(self.mailSettingsSection)
        self.mailEdit.setObjectName(u"mailEdit")

        self.verticalLayout_19.addWidget(self.mailEdit)

        self.startMailSearchButton = QPushButton(self.mailSettingsSection)
        self.startMailSearchButton.setObjectName(u"startMailSearchButton")

        self.verticalLayout_19.addWidget(self.startMailSearchButton)

        self.startHibpCheckButton = QPushButton(self.mailSettingsSection)
        self.startHibpCheckButton.setObjectName(u"startHibpCheckButton")

        self.verticalLayout_19.addWidget(self.startHibpCheckButton)

        self.analyzeEmlButton = QPushButton(self.mailSettingsSection)
        self.analyzeEmlButton.setObjectName(u"analyzeEmlButton")

        self.verticalLayout_19.addWidget(self.analyzeEmlButton)

        self.emailAccountsButton = QPushButton(self.mailSettingsSection)
        self.emailAccountsButton.setObjectName(u"emailAccountsButton")

        self.verticalLayout_19.addWidget(self.emailAccountsButton)

        self.verticalSpacer_6 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_19.addItem(self.verticalSpacer_6)

        self.mailSplitter.addWidget(self.mailSettingsSection)
        self.mailDebugSection = QWidget(self.mailSplitter)
        self.mailDebugSection.setObjectName(u"mailDebugSection")
        self.verticalLayout_20 = QVBoxLayout(self.mailDebugSection)
        self.verticalLayout_20.setSpacing(8)
        self.verticalLayout_20.setObjectName(u"verticalLayout_20")
        self.verticalLayout_20.setContentsMargins(0, 0, 0, 0)
        self.mailDebugSplitter = QSplitter(self.mailDebugSection)
        self.mailDebugSplitter.setObjectName(u"mailDebugSplitter")
        self.mailDebugSplitter.setOrientation(Qt.Orientation.Vertical)
        self.mailSearchDebug = QPlainTextEdit(self.mailDebugSplitter)
        self.mailSearchDebug.setObjectName(u"mailSearchDebug")
        self.mailDebugSplitter.addWidget(self.mailSearchDebug)
        self.hibpDebug = QPlainTextEdit(self.mailDebugSplitter)
        self.hibpDebug.setObjectName(u"hibpDebug")
        self.mailDebugSplitter.addWidget(self.hibpDebug)
        self.emailHeaderDebug = QPlainTextEdit(self.mailDebugSplitter)
        self.emailHeaderDebug.setObjectName(u"emailHeaderDebug")
        self.mailDebugSplitter.addWidget(self.emailHeaderDebug)
        self.emailAccountsDebug = QPlainTextEdit(self.mailDebugSplitter)
        self.emailAccountsDebug.setObjectName(u"emailAccountsDebug")
        self.mailDebugSplitter.addWidget(self.emailAccountsDebug)

        self.verticalLayout_20.addWidget(self.mailDebugSplitter)

        self.mailSplitter.addWidget(self.mailDebugSection)

        self.horizontalLayout_4.addWidget(self.mailSplitter)

        self.mainStackedWidget.addTab(self.mailToolsTab, "")
        self.redditOsintTab = QWidget()
        self.redditOsintTab.setObjectName(u"redditOsintTab")
        self.redditHorizontalLayout = QHBoxLayout(self.redditOsintTab)
        self.redditHorizontalLayout.setSpacing(8)
        self.redditHorizontalLayout.setObjectName(u"redditHorizontalLayout")
        self.redditHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.redditSplitter = QSplitter(self.redditOsintTab)
        self.redditSplitter.setObjectName(u"redditSplitter")
        self.redditSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.redditSettingsSection = QWidget(self.redditSplitter)
        self.redditSettingsSection.setObjectName(u"redditSettingsSection")
        self.redditSettingsLayout = QVBoxLayout(self.redditSettingsSection)
        self.redditSettingsLayout.setSpacing(8)
        self.redditSettingsLayout.setObjectName(u"redditSettingsLayout")
        self.redditSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.redditUsernameEdit = QLineEdit(self.redditSettingsSection)
        self.redditUsernameEdit.setObjectName(u"redditUsernameEdit")

        self.redditSettingsLayout.addWidget(self.redditUsernameEdit)

        self.redditSourceCombo = QComboBox(self.redditSettingsSection)
        self.redditSourceCombo.addItem("")
        self.redditSourceCombo.addItem("")
        self.redditSourceCombo.addItem("")
        self.redditSourceCombo.setObjectName(u"redditSourceCombo")

        self.redditSettingsLayout.addWidget(self.redditSourceCombo)

        self.redditSubredditEdit = QLineEdit(self.redditSettingsSection)
        self.redditSubredditEdit.setObjectName(u"redditSubredditEdit")

        self.redditSettingsLayout.addWidget(self.redditSubredditEdit)

        self.redditKeywordsEdit = QLineEdit(self.redditSettingsSection)
        self.redditKeywordsEdit.setObjectName(u"redditKeywordsEdit")

        self.redditSettingsLayout.addWidget(self.redditKeywordsEdit)

        self.redditNsfwCombo = QComboBox(self.redditSettingsSection)
        self.redditNsfwCombo.addItem("")
        self.redditNsfwCombo.addItem("")
        self.redditNsfwCombo.addItem("")
        self.redditNsfwCombo.setObjectName(u"redditNsfwCombo")

        self.redditSettingsLayout.addWidget(self.redditNsfwCombo)

        self.redditMaxPagesSpin = QSpinBox(self.redditSettingsSection)
        self.redditMaxPagesSpin.setObjectName(u"redditMaxPagesSpin")
        self.redditMaxPagesSpin.setMinimum(1)
        self.redditMaxPagesSpin.setMaximum(200)
        self.redditMaxPagesSpin.setValue(40)

        self.redditSettingsLayout.addWidget(self.redditMaxPagesSpin)

        self.redditFullReportButton = QPushButton(self.redditSettingsSection)
        self.redditFullReportButton.setObjectName(u"redditFullReportButton")

        self.redditSettingsLayout.addWidget(self.redditFullReportButton)

        self.redditPostsButton = QPushButton(self.redditSettingsSection)
        self.redditPostsButton.setObjectName(u"redditPostsButton")

        self.redditSettingsLayout.addWidget(self.redditPostsButton)

        self.redditCommentsButton = QPushButton(self.redditSettingsSection)
        self.redditCommentsButton.setObjectName(u"redditCommentsButton")

        self.redditSettingsLayout.addWidget(self.redditCommentsButton)

        self.redditRemovedButton = QPushButton(self.redditSettingsSection)
        self.redditRemovedButton.setObjectName(u"redditRemovedButton")

        self.redditSettingsLayout.addWidget(self.redditRemovedButton)

        self.redditIdentifiersButton = QPushButton(self.redditSettingsSection)
        self.redditIdentifiersButton.setObjectName(u"redditIdentifiersButton")

        self.redditSettingsLayout.addWidget(self.redditIdentifiersButton)

        self.redditActivityButton = QPushButton(self.redditSettingsSection)
        self.redditActivityButton.setObjectName(u"redditActivityButton")

        self.redditSettingsLayout.addWidget(self.redditActivityButton)

        self.redditAffiliationsButton = QPushButton(self.redditSettingsSection)
        self.redditAffiliationsButton.setObjectName(u"redditAffiliationsButton")

        self.redditSettingsLayout.addWidget(self.redditAffiliationsButton)

        self.redditArchiveSearchButton = QPushButton(self.redditSettingsSection)
        self.redditArchiveSearchButton.setObjectName(u"redditArchiveSearchButton")

        self.redditSettingsLayout.addWidget(self.redditArchiveSearchButton)

        self.redditProgressBar = QProgressBar(self.redditSettingsSection)
        self.redditProgressBar.setObjectName(u"redditProgressBar")
        self.redditProgressBar.setMaximum(100)
        self.redditProgressBar.setValue(0)

        self.redditSettingsLayout.addWidget(self.redditProgressBar)

        self.redditVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.redditSettingsLayout.addItem(self.redditVerticalSpacer)

        self.redditSplitter.addWidget(self.redditSettingsSection)
        self.redditDebugSection = QWidget(self.redditSplitter)
        self.redditDebugSection.setObjectName(u"redditDebugSection")
        self.redditDebugLayout = QVBoxLayout(self.redditDebugSection)
        self.redditDebugLayout.setSpacing(8)
        self.redditDebugLayout.setObjectName(u"redditDebugLayout")
        self.redditDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.redditOsintDebug = QPlainTextEdit(self.redditDebugSection)
        self.redditOsintDebug.setObjectName(u"redditOsintDebug")

        self.redditDebugLayout.addWidget(self.redditOsintDebug)

        self.redditSplitter.addWidget(self.redditDebugSection)

        self.redditHorizontalLayout.addWidget(self.redditSplitter)

        self.mainStackedWidget.addTab(self.redditOsintTab, "")
        self.socialToolsTab = QWidget()
        self.socialToolsTab.setObjectName(u"socialToolsTab")
        self.socialHorizontalLayout = QHBoxLayout(self.socialToolsTab)
        self.socialHorizontalLayout.setSpacing(8)
        self.socialHorizontalLayout.setObjectName(u"socialHorizontalLayout")
        self.socialHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.socialSplitter = QSplitter(self.socialToolsTab)
        self.socialSplitter.setObjectName(u"socialSplitter")
        self.socialSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.socialSettingsSection = QWidget(self.socialSplitter)
        self.socialSettingsSection.setObjectName(u"socialSettingsSection")
        self.socialSettingsLayout = QVBoxLayout(self.socialSettingsSection)
        self.socialSettingsLayout.setSpacing(8)
        self.socialSettingsLayout.setObjectName(u"socialSettingsLayout")
        self.socialSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.socialUsernameEdit = QLineEdit(self.socialSettingsSection)
        self.socialUsernameEdit.setObjectName(u"socialUsernameEdit")

        self.socialSettingsLayout.addWidget(self.socialUsernameEdit)

        self.socialInstanceEdit = QLineEdit(self.socialSettingsSection)
        self.socialInstanceEdit.setObjectName(u"socialInstanceEdit")

        self.socialSettingsLayout.addWidget(self.socialInstanceEdit)

        self.socialSearchButton = QPushButton(self.socialSettingsSection)
        self.socialSearchButton.setObjectName(u"socialSearchButton")

        self.socialSettingsLayout.addWidget(self.socialSearchButton)

        self.socialBlueskyButton = QPushButton(self.socialSettingsSection)
        self.socialBlueskyButton.setObjectName(u"socialBlueskyButton")

        self.socialSettingsLayout.addWidget(self.socialBlueskyButton)

        self.socialMastodonButton = QPushButton(self.socialSettingsSection)
        self.socialMastodonButton.setObjectName(u"socialMastodonButton")

        self.socialSettingsLayout.addWidget(self.socialMastodonButton)

        self.socialInstagramButton = QPushButton(self.socialSettingsSection)
        self.socialInstagramButton.setObjectName(u"socialInstagramButton")

        self.socialSettingsLayout.addWidget(self.socialInstagramButton)

        self.socialVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.socialSettingsLayout.addItem(self.socialVerticalSpacer)

        self.socialSplitter.addWidget(self.socialSettingsSection)
        self.socialDebugSection = QWidget(self.socialSplitter)
        self.socialDebugSection.setObjectName(u"socialDebugSection")
        self.socialDebugLayout = QVBoxLayout(self.socialDebugSection)
        self.socialDebugLayout.setSpacing(8)
        self.socialDebugLayout.setObjectName(u"socialDebugLayout")
        self.socialDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.socialDebug = QPlainTextEdit(self.socialDebugSection)
        self.socialDebug.setObjectName(u"socialDebug")

        self.socialDebugLayout.addWidget(self.socialDebug)

        self.socialSplitter.addWidget(self.socialDebugSection)

        self.socialHorizontalLayout.addWidget(self.socialSplitter)

        self.mainStackedWidget.addTab(self.socialToolsTab, "")
        self.telegram = QWidget()
        self.telegram.setObjectName(u"telegram")
        self.verticalLayout_22 = QVBoxLayout(self.telegram)
        self.verticalLayout_22.setObjectName(u"verticalLayout_22")
        self.tabWidget_2 = QTabWidget(self.telegram)
        self.tabWidget_2.setObjectName(u"tabWidget_2")
        self.tg_channel_downloader = QWidget()
        self.tg_channel_downloader.setObjectName(u"tg_channel_downloader")
        self.verticalLayout_25 = QVBoxLayout(self.tg_channel_downloader)
        self.verticalLayout_25.setObjectName(u"verticalLayout_25")
        self.downloaderSplitter = QSplitter(self.tg_channel_downloader)
        self.downloaderSplitter.setObjectName(u"downloaderSplitter")
        self.downloaderSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.downloaderSettingsSection = QWidget(self.downloaderSplitter)
        self.downloaderSettingsSection.setObjectName(u"downloaderSettingsSection")
        self.verticalLayout_5 = QVBoxLayout(self.downloaderSettingsSection)
        self.verticalLayout_5.setSpacing(8)
        self.verticalLayout_5.setObjectName(u"verticalLayout_5")
        self.verticalLayout_5.setContentsMargins(0, 0, 0, 0)
        self.telegramUsernameEdit = QLineEdit(self.downloaderSettingsSection)
        self.telegramUsernameEdit.setObjectName(u"telegramUsernameEdit")

        self.verticalLayout_5.addWidget(self.telegramUsernameEdit)

        self.telegramAccountInfo = QLineEdit(self.downloaderSettingsSection)
        self.telegramAccountInfo.setObjectName(u"telegramAccountInfo")
        self.telegramAccountInfo.setReadOnly(True)

        self.verticalLayout_5.addWidget(self.telegramAccountInfo)

        self.telegramUseProxyCheck = QCheckBox(self.downloaderSettingsSection)
        self.telegramUseProxyCheck.setObjectName(u"telegramUseProxyCheck")

        self.verticalLayout_5.addWidget(self.telegramUseProxyCheck)

        self.groupBox_2 = QGroupBox(self.downloaderSettingsSection)
        self.groupBox_2.setObjectName(u"groupBox_2")
        self.verticalLayout_8 = QVBoxLayout(self.groupBox_2)
        self.verticalLayout_8.setSpacing(8)
        self.verticalLayout_8.setObjectName(u"verticalLayout_8")
        self.verticalLayout_8.setContentsMargins(0, 0, 0, 0)
        self.gridLayout = QGridLayout()
        self.gridLayout.setSpacing(8)
        self.gridLayout.setObjectName(u"gridLayout")
        self.gridLayout.setContentsMargins(0, 0, 0, 0)
        self.label_3 = QLabel(self.groupBox_2)
        self.label_3.setObjectName(u"label_3")

        self.gridLayout.addWidget(self.label_3, 2, 0, 1, 1)

        self.label_4 = QLabel(self.groupBox_2)
        self.label_4.setObjectName(u"label_4")

        self.gridLayout.addWidget(self.label_4, 3, 0, 1, 1)

        self.label_2 = QLabel(self.groupBox_2)
        self.label_2.setObjectName(u"label_2")

        self.gridLayout.addWidget(self.label_2, 1, 0, 1, 1)

        self.label = QLabel(self.groupBox_2)
        self.label.setObjectName(u"label")

        self.gridLayout.addWidget(self.label, 0, 0, 1, 1)

        self.telegramBaseDelay = QDoubleSpinBox(self.groupBox_2)
        self.telegramBaseDelay.setObjectName(u"telegramBaseDelay")

        self.gridLayout.addWidget(self.telegramBaseDelay, 0, 1, 1, 1)

        self.telegramMaxReq = QSpinBox(self.groupBox_2)
        self.telegramMaxReq.setObjectName(u"telegramMaxReq")

        self.gridLayout.addWidget(self.telegramMaxReq, 1, 1, 1, 1)

        self.telegrammembersDelay = QDoubleSpinBox(self.groupBox_2)
        self.telegrammembersDelay.setObjectName(u"telegrammembersDelay")

        self.gridLayout.addWidget(self.telegrammembersDelay, 2, 1, 1, 1)

        self.telegramPause = QDoubleSpinBox(self.groupBox_2)
        self.telegramPause.setObjectName(u"telegramPause")

        self.gridLayout.addWidget(self.telegramPause, 3, 1, 1, 1)


        self.verticalLayout_8.addLayout(self.gridLayout)


        self.verticalLayout_5.addWidget(self.groupBox_2)

        self.groupBox = QGroupBox(self.downloaderSettingsSection)
        self.groupBox.setObjectName(u"groupBox")
        self.verticalLayout_7 = QVBoxLayout(self.groupBox)
        self.verticalLayout_7.setSpacing(8)
        self.verticalLayout_7.setObjectName(u"verticalLayout_7")
        self.verticalLayout_7.setContentsMargins(0, 0, 0, 0)
        self.telegramDownloadMediaCheck = QCheckBox(self.groupBox)
        self.telegramDownloadMediaCheck.setObjectName(u"telegramDownloadMediaCheck")

        self.verticalLayout_7.addWidget(self.telegramDownloadMediaCheck)

        self.telegramCollectMembersCheck = QCheckBox(self.groupBox)
        self.telegramCollectMembersCheck.setObjectName(u"telegramCollectMembersCheck")

        self.verticalLayout_7.addWidget(self.telegramCollectMembersCheck)

        self.telegramCollectLinksCheck = QCheckBox(self.groupBox)
        self.telegramCollectLinksCheck.setObjectName(u"telegramCollectLinksCheck")

        self.verticalLayout_7.addWidget(self.telegramCollectLinksCheck)

        self.telegramMultiAccCheck = QCheckBox(self.groupBox)
        self.telegramMultiAccCheck.setObjectName(u"telegramMultiAccCheck")

        self.verticalLayout_7.addWidget(self.telegramMultiAccCheck)


        self.verticalLayout_5.addWidget(self.groupBox)

        self.verticalSpacer_3 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_5.addItem(self.verticalSpacer_3)

        self.telegramDownloadStart = QPushButton(self.downloaderSettingsSection)
        self.telegramDownloadStart.setObjectName(u"telegramDownloadStart")

        self.verticalLayout_5.addWidget(self.telegramDownloadStart)

        self.telegramDownloadProgress = QProgressBar(self.downloaderSettingsSection)
        self.telegramDownloadProgress.setObjectName(u"telegramDownloadProgress")
        self.telegramDownloadProgress.setValue(0)

        self.verticalLayout_5.addWidget(self.telegramDownloadProgress)

        self.telegramDownloadAvatarsBtn = QPushButton(self.downloaderSettingsSection)
        self.telegramDownloadAvatarsBtn.setObjectName(u"telegramDownloadAvatarsBtn")

        self.verticalLayout_5.addWidget(self.telegramDownloadAvatarsBtn)

        self.downloaderSplitter.addWidget(self.downloaderSettingsSection)
        self.downloaderDebugSection = QWidget(self.downloaderSplitter)
        self.downloaderDebugSection.setObjectName(u"downloaderDebugSection")
        self.verticalLayout_6 = QVBoxLayout(self.downloaderDebugSection)
        self.verticalLayout_6.setSpacing(8)
        self.verticalLayout_6.setObjectName(u"verticalLayout_6")
        self.verticalLayout_6.setContentsMargins(0, 0, 0, 0)
        self.telegramDownloaderDebug = QPlainTextEdit(self.downloaderDebugSection)
        self.telegramDownloaderDebug.setObjectName(u"telegramDownloaderDebug")
        self.telegramDownloaderDebug.setReadOnly(True)

        self.verticalLayout_6.addWidget(self.telegramDownloaderDebug)

        self.downloaderSplitter.addWidget(self.downloaderDebugSection)

        self.verticalLayout_25.addWidget(self.downloaderSplitter)

        self.tabWidget_2.addTab(self.tg_channel_downloader, "")
        self.tg_channel_analyzer = QWidget()
        self.tg_channel_analyzer.setObjectName(u"tg_channel_analyzer")
        self.verticalLayout_27 = QVBoxLayout(self.tg_channel_analyzer)
        self.verticalLayout_27.setObjectName(u"verticalLayout_27")
        self.analyzerSplitter = QSplitter(self.tg_channel_analyzer)
        self.analyzerSplitter.setObjectName(u"analyzerSplitter")
        self.analyzerSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.analyzerSettingsSection = QWidget(self.analyzerSplitter)
        self.analyzerSettingsSection.setObjectName(u"analyzerSettingsSection")
        self.verticalLayout_17 = QVBoxLayout(self.analyzerSettingsSection)
        self.verticalLayout_17.setSpacing(8)
        self.verticalLayout_17.setObjectName(u"verticalLayout_17")
        self.verticalLayout_17.setContentsMargins(0, 0, 0, 0)
        self.telegramAnalyzerLoadDBButton = QPushButton(self.analyzerSettingsSection)
        self.telegramAnalyzerLoadDBButton.setObjectName(u"telegramAnalyzerLoadDBButton")

        self.verticalLayout_17.addWidget(self.telegramAnalyzerLoadDBButton)

        self.telegramAnalyzerLoadChannelsButton = QPushButton(self.analyzerSettingsSection)
        self.telegramAnalyzerLoadChannelsButton.setObjectName(u"telegramAnalyzerLoadChannelsButton")

        self.verticalLayout_17.addWidget(self.telegramAnalyzerLoadChannelsButton)

        self.telegramChannelsList = QListWidget(self.analyzerSettingsSection)
        QListWidgetItem(self.telegramChannelsList)
        self.telegramChannelsList.setObjectName(u"telegramChannelsList")

        self.verticalLayout_17.addWidget(self.telegramChannelsList)

        self.groupBox_3 = QGroupBox(self.analyzerSettingsSection)
        self.groupBox_3.setObjectName(u"groupBox_3")
        self.verticalLayout_10 = QVBoxLayout(self.groupBox_3)
        self.verticalLayout_10.setSpacing(8)
        self.verticalLayout_10.setObjectName(u"verticalLayout_10")
        self.verticalLayout_10.setContentsMargins(0, 0, 0, 0)
        self.gridLayout_3 = QGridLayout()
        self.gridLayout_3.setSpacing(8)
        self.gridLayout_3.setObjectName(u"gridLayout_3")
        self.gridLayout_3.setContentsMargins(0, 0, 0, 0)
        self.label_5 = QLabel(self.groupBox_3)
        self.label_5.setObjectName(u"label_5")

        self.gridLayout_3.addWidget(self.label_5, 0, 0, 1, 1)

        self.includeLinksCheck = QCheckBox(self.groupBox_3)
        self.includeLinksCheck.setObjectName(u"includeLinksCheck")

        self.gridLayout_3.addWidget(self.includeLinksCheck, 5, 0, 1, 1)

        self.label_7 = QLabel(self.groupBox_3)
        self.label_7.setObjectName(u"label_7")

        self.gridLayout_3.addWidget(self.label_7, 4, 0, 1, 1)

        self.telegramAnalyzerEndDate = QDateTimeEdit(self.groupBox_3)
        self.telegramAnalyzerEndDate.setObjectName(u"telegramAnalyzerEndDate")

        self.gridLayout_3.addWidget(self.telegramAnalyzerEndDate, 4, 1, 1, 1)

        self.label_6 = QLabel(self.groupBox_3)
        self.label_6.setObjectName(u"label_6")

        self.gridLayout_3.addWidget(self.label_6, 3, 0, 1, 1)

        self.telegramAnalyzerMinReplies = QSpinBox(self.groupBox_3)
        self.telegramAnalyzerMinReplies.setObjectName(u"telegramAnalyzerMinReplies")

        self.gridLayout_3.addWidget(self.telegramAnalyzerMinReplies, 0, 1, 1, 1)

        self.telegramAnalyzerStartDate = QDateTimeEdit(self.groupBox_3)
        self.telegramAnalyzerStartDate.setObjectName(u"telegramAnalyzerStartDate")

        self.gridLayout_3.addWidget(self.telegramAnalyzerStartDate, 3, 1, 1, 1)

        self.includeForwardingCheck = QCheckBox(self.groupBox_3)
        self.includeForwardingCheck.setObjectName(u"includeForwardingCheck")
        self.includeForwardingCheck.setChecked(True)

        self.gridLayout_3.addWidget(self.includeForwardingCheck, 6, 0, 1, 1)


        self.verticalLayout_10.addLayout(self.gridLayout_3)


        self.verticalLayout_17.addWidget(self.groupBox_3)

        self.groupBox_4 = QGroupBox(self.analyzerSettingsSection)
        self.groupBox_4.setObjectName(u"groupBox_4")
        self.verticalLayout_11 = QVBoxLayout(self.groupBox_4)
        self.verticalLayout_11.setSpacing(8)
        self.verticalLayout_11.setObjectName(u"verticalLayout_11")
        self.verticalLayout_11.setContentsMargins(0, 0, 0, 0)
        self.gridLayout_4 = QGridLayout()
        self.gridLayout_4.setSpacing(8)
        self.gridLayout_4.setObjectName(u"gridLayout_4")
        self.gridLayout_4.setContentsMargins(0, 0, 0, 0)
        self.telegramAnalyzerHTMLCheck = QCheckBox(self.groupBox_4)
        self.telegramAnalyzerHTMLCheck.setObjectName(u"telegramAnalyzerHTMLCheck")

        self.gridLayout_4.addWidget(self.telegramAnalyzerHTMLCheck, 1, 1, 1, 1)

        self.telegramAnalyzerCSVCheck = QCheckBox(self.groupBox_4)
        self.telegramAnalyzerCSVCheck.setObjectName(u"telegramAnalyzerCSVCheck")

        self.gridLayout_4.addWidget(self.telegramAnalyzerCSVCheck, 0, 1, 1, 1)

        self.telegramAnalyzerObsidianCheck = QCheckBox(self.groupBox_4)
        self.telegramAnalyzerObsidianCheck.setObjectName(u"telegramAnalyzerObsidianCheck")

        self.gridLayout_4.addWidget(self.telegramAnalyzerObsidianCheck, 2, 1, 1, 1)

        self.telegramAnalyzerPNGCheck = QCheckBox(self.groupBox_4)
        self.telegramAnalyzerPNGCheck.setObjectName(u"telegramAnalyzerPNGCheck")

        self.gridLayout_4.addWidget(self.telegramAnalyzerPNGCheck, 2, 0, 1, 1)

        self.telegramAnalyzerGraphMLCheck = QCheckBox(self.groupBox_4)
        self.telegramAnalyzerGraphMLCheck.setObjectName(u"telegramAnalyzerGraphMLCheck")

        self.gridLayout_4.addWidget(self.telegramAnalyzerGraphMLCheck, 0, 0, 1, 1)

        self.telegramAnalyzerJSONCheck = QCheckBox(self.groupBox_4)
        self.telegramAnalyzerJSONCheck.setObjectName(u"telegramAnalyzerJSONCheck")

        self.gridLayout_4.addWidget(self.telegramAnalyzerJSONCheck, 1, 0, 1, 1)

        self.checkBox_7 = QCheckBox(self.groupBox_4)
        self.checkBox_7.setObjectName(u"checkBox_7")

        self.gridLayout_4.addWidget(self.checkBox_7, 3, 0, 1, 1)

        self.checkBox_8 = QCheckBox(self.groupBox_4)
        self.checkBox_8.setObjectName(u"checkBox_8")

        self.gridLayout_4.addWidget(self.checkBox_8, 3, 1, 1, 1)


        self.verticalLayout_11.addLayout(self.gridLayout_4)


        self.verticalLayout_17.addWidget(self.groupBox_4)

        self.verticalSpacer_4 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_17.addItem(self.verticalSpacer_4)

        self.runTelegramAnalyzerBtn = QPushButton(self.analyzerSettingsSection)
        self.runTelegramAnalyzerBtn.setObjectName(u"runTelegramAnalyzerBtn")

        self.verticalLayout_17.addWidget(self.runTelegramAnalyzerBtn)

        self.tgToGraphButton = QPushButton(self.analyzerSettingsSection)
        self.tgToGraphButton.setObjectName(u"tgToGraphButton")

        self.verticalLayout_17.addWidget(self.tgToGraphButton)

        self.telegramAnalyzerProgress = QProgressBar(self.analyzerSettingsSection)
        self.telegramAnalyzerProgress.setObjectName(u"telegramAnalyzerProgress")
        self.telegramAnalyzerProgress.setValue(24)

        self.verticalLayout_17.addWidget(self.telegramAnalyzerProgress)

        self.analyzerSplitter.addWidget(self.analyzerSettingsSection)
        self.analyzerDebugSection = QWidget(self.analyzerSplitter)
        self.analyzerDebugSection.setObjectName(u"analyzerDebugSection")
        self.verticalLayout_18 = QVBoxLayout(self.analyzerDebugSection)
        self.verticalLayout_18.setSpacing(8)
        self.verticalLayout_18.setObjectName(u"verticalLayout_18")
        self.verticalLayout_18.setContentsMargins(0, 0, 0, 0)
        self.telegramAnalyzerDebug = QPlainTextEdit(self.analyzerDebugSection)
        self.telegramAnalyzerDebug.setObjectName(u"telegramAnalyzerDebug")
        self.telegramAnalyzerDebug.setReadOnly(True)

        self.verticalLayout_18.addWidget(self.telegramAnalyzerDebug)

        self.analyzerSplitter.addWidget(self.analyzerDebugSection)

        self.verticalLayout_27.addWidget(self.analyzerSplitter)

        self.tabWidget_2.addTab(self.tg_channel_analyzer, "")
        self.tg_osint = QWidget()
        self.tg_osint.setObjectName(u"tg_osint")
        self.gridLayout_12 = QGridLayout(self.tg_osint)
        self.gridLayout_12.setObjectName(u"gridLayout_12")
        self.runTgOsintButton = QPushButton(self.tg_osint)
        self.runTgOsintButton.setObjectName(u"runTgOsintButton")
        self.runTgOsintButton.setMinimumSize(QSize(200, 0))

        self.gridLayout_12.addWidget(self.runTgOsintButton, 0, 1, 1, 1)

        self.tgOsintEdit = QLineEdit(self.tg_osint)
        self.tgOsintEdit.setObjectName(u"tgOsintEdit")

        self.gridLayout_12.addWidget(self.tgOsintEdit, 0, 0, 1, 1)

        self.telegramOsintDebug = QPlainTextEdit(self.tg_osint)
        self.telegramOsintDebug.setObjectName(u"telegramOsintDebug")

        self.gridLayout_12.addWidget(self.telegramOsintDebug, 1, 0, 1, 2)

        self.tabWidget_2.addTab(self.tg_osint, "")

        self.verticalLayout_22.addWidget(self.tabWidget_2)

        self.mainStackedWidget.addTab(self.telegram, "")
        self.ip_logger = QWidget()
        self.ip_logger.setObjectName(u"ip_logger")
        self.gridLayout_13 = QGridLayout(self.ip_logger)
        self.gridLayout_13.setObjectName(u"gridLayout_13")
        self.ipLoggerSplitter = QSplitter(self.ip_logger)
        self.ipLoggerSplitter.setObjectName(u"ipLoggerSplitter")
        self.ipLoggerSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.ipLoggerDebug = QPlainTextEdit(self.ipLoggerSplitter)
        self.ipLoggerDebug.setObjectName(u"ipLoggerDebug")
        self.ipLoggerSplitter.addWidget(self.ipLoggerDebug)
        self.ipLoggerMap = QWebEngineView(self.ipLoggerSplitter)
        self.ipLoggerMap.setObjectName(u"ipLoggerMap")
        self.ipLoggerMap.setUrl(QUrl(u"about:blank"))
        self.ipLoggerSplitter.addWidget(self.ipLoggerMap)

        self.gridLayout_13.addWidget(self.ipLoggerSplitter, 3, 0, 1, 3)

        self.horizontalLayout_3 = QHBoxLayout()
        self.horizontalLayout_3.setObjectName(u"horizontalLayout_3")
        self.horizontalLayout_3.setContentsMargins(-1, 0, -1, -1)
        self.ipLoggerSiteSelector = QComboBox(self.ip_logger)
        self.ipLoggerSiteSelector.setObjectName(u"ipLoggerSiteSelector")
        self.ipLoggerSiteSelector.setMinimumSize(QSize(200, 0))

        self.horizontalLayout_3.addWidget(self.ipLoggerSiteSelector)

        self.ipLoggerPortEdit = QLineEdit(self.ip_logger)
        self.ipLoggerPortEdit.setObjectName(u"ipLoggerPortEdit")

        self.horizontalLayout_3.addWidget(self.ipLoggerPortEdit)

        self.ipLoggerStartButton = QPushButton(self.ip_logger)
        self.ipLoggerStartButton.setObjectName(u"ipLoggerStartButton")
        self.ipLoggerStartButton.setMinimumSize(QSize(200, 0))

        self.horizontalLayout_3.addWidget(self.ipLoggerStartButton)


        self.gridLayout_13.addLayout(self.horizontalLayout_3, 1, 0, 1, 3)

        self.mainStackedWidget.addTab(self.ip_logger, "")
        self.s4facesTab = QWidget()
        self.s4facesTab.setObjectName(u"s4facesTab")
        self.gridLayout_10 = QGridLayout(self.s4facesTab)
        self.gridLayout_10.setSpacing(8)
        self.gridLayout_10.setObjectName(u"gridLayout_10")
        self.gridLayout_10.setContentsMargins(12, 12, 12, 12)
        self.s4fFileDropWidget = DropWidget(self.s4facesTab)
        self.s4fFileDropWidget.setObjectName(u"s4fFileDropWidget")
        self.verticalLayout_24 = QVBoxLayout(self.s4fFileDropWidget)
        self.verticalLayout_24.setSpacing(8)
        self.verticalLayout_24.setObjectName(u"verticalLayout_24")
        self.verticalLayout_24.setContentsMargins(0, 0, 0, 0)
        self.label_9 = QLabel(self.s4fFileDropWidget)
        self.label_9.setObjectName(u"label_9")
        self.label_9.setMinimumSize(QSize(300, 0))
        self.label_9.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_24.addWidget(self.label_9)


        self.gridLayout_10.addWidget(self.s4fFileDropWidget, 2, 0, 1, 1)

        self.horizontalLayout_11 = QHBoxLayout()
        self.horizontalLayout_11.setSpacing(8)
        self.horizontalLayout_11.setObjectName(u"horizontalLayout_11")
        self.horizontalLayout_11.setContentsMargins(0, 0, 0, 0)
        self.runS4FButton = QPushButton(self.s4facesTab)
        self.runS4FButton.setObjectName(u"runS4FButton")
        self.runS4FButton.setMinimumSize(QSize(150, 0))

        self.horizontalLayout_11.addWidget(self.runS4FButton)


        self.gridLayout_10.addLayout(self.horizontalLayout_11, 3, 0, 1, 1)

        self.s4fResultsScrollArea = QScrollArea(self.s4facesTab)
        self.s4fResultsScrollArea.setObjectName(u"s4fResultsScrollArea")
        self.s4fResultsScrollArea.setWidgetResizable(True)
        self.s4fResultsContainer = QWidget()
        self.s4fResultsContainer.setObjectName(u"s4fResultsContainer")
        self.verticalLayout_26 = QVBoxLayout(self.s4fResultsContainer)
        self.verticalLayout_26.setSpacing(8)
        self.verticalLayout_26.setObjectName(u"verticalLayout_26")
        self.verticalLayout_26.setContentsMargins(0, 0, 0, 0)
        self.s4fResultsLayout = QVBoxLayout()
        self.s4fResultsLayout.setSpacing(8)
        self.s4fResultsLayout.setObjectName(u"s4fResultsLayout")
        self.s4fResultsLayout.setContentsMargins(0, 0, 0, 0)

        self.verticalLayout_26.addLayout(self.s4fResultsLayout)

        self.s4fResultsScrollArea.setWidget(self.s4fResultsContainer)

        self.gridLayout_10.addWidget(self.s4fResultsScrollArea, 1, 1, 3, 1)

        self.s4fSearchEdit = QLineEdit(self.s4facesTab)
        self.s4fSearchEdit.setObjectName(u"s4fSearchEdit")

        self.gridLayout_10.addWidget(self.s4fSearchEdit, 0, 1, 1, 1)

        self.s4fTargetLabel = QLabel(self.s4facesTab)
        self.s4fTargetLabel.setObjectName(u"s4fTargetLabel")
        self.s4fTargetLabel.setMinimumSize(QSize(400, 0))
        self.s4fTargetLabel.setMaximumSize(QSize(400, 16777215))

        self.gridLayout_10.addWidget(self.s4fTargetLabel, 0, 0, 2, 1)

        self.mainStackedWidget.addTab(self.s4facesTab, "")
        self.phoneTab = QWidget()
        self.phoneTab.setObjectName(u"phoneTab")
        self.phoneHorizontalLayout = QHBoxLayout(self.phoneTab)
        self.phoneHorizontalLayout.setSpacing(8)
        self.phoneHorizontalLayout.setObjectName(u"phoneHorizontalLayout")
        self.phoneHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.phoneSplitter = QSplitter(self.phoneTab)
        self.phoneSplitter.setObjectName(u"phoneSplitter")
        self.phoneSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.phoneSettingsSection = QWidget(self.phoneSplitter)
        self.phoneSettingsSection.setObjectName(u"phoneSettingsSection")
        self.phoneSettingsLayout = QVBoxLayout(self.phoneSettingsSection)
        self.phoneSettingsLayout.setSpacing(8)
        self.phoneSettingsLayout.setObjectName(u"phoneSettingsLayout")
        self.phoneSettingsLayout.setContentsMargins(12, 12, 12, 12)
        self.phoneNumberEdit = QLineEdit(self.phoneSettingsSection)
        self.phoneNumberEdit.setObjectName(u"phoneNumberEdit")

        self.phoneSettingsLayout.addWidget(self.phoneNumberEdit)

        self.phoneRegionEdit = QLineEdit(self.phoneSettingsSection)
        self.phoneRegionEdit.setObjectName(u"phoneRegionEdit")

        self.phoneSettingsLayout.addWidget(self.phoneRegionEdit)

        self.phoneParseBtn = QPushButton(self.phoneSettingsSection)
        self.phoneParseBtn.setObjectName(u"phoneParseBtn")

        self.phoneSettingsLayout.addWidget(self.phoneParseBtn)

        self.phoneLookupBtn = QPushButton(self.phoneSettingsSection)
        self.phoneLookupBtn.setObjectName(u"phoneLookupBtn")

        self.phoneSettingsLayout.addWidget(self.phoneLookupBtn)

        self.phoneLeakBtn = QPushButton(self.phoneSettingsSection)
        self.phoneLeakBtn.setObjectName(u"phoneLeakBtn")

        self.phoneSettingsLayout.addWidget(self.phoneLeakBtn)

        self.phone7telBtn = QPushButton(self.phoneSettingsSection)
        self.phone7telBtn.setObjectName(u"phone7telBtn")

        self.phoneSettingsLayout.addWidget(self.phone7telBtn)

        self.phoneVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.phoneSettingsLayout.addItem(self.phoneVerticalSpacer)

        self.phoneProgress = QProgressBar(self.phoneSettingsSection)
        self.phoneProgress.setObjectName(u"phoneProgress")
        self.phoneProgress.setValue(0)

        self.phoneSettingsLayout.addWidget(self.phoneProgress)

        self.phoneSplitter.addWidget(self.phoneSettingsSection)
        self.phoneDebugSection = QWidget(self.phoneSplitter)
        self.phoneDebugSection.setObjectName(u"phoneDebugSection")
        self.phoneDebugLayout = QVBoxLayout(self.phoneDebugSection)
        self.phoneDebugLayout.setSpacing(8)
        self.phoneDebugLayout.setObjectName(u"phoneDebugLayout")
        self.phoneDebugLayout.setContentsMargins(12, 12, 12, 12)
        self.phoneDebug = QPlainTextEdit(self.phoneDebugSection)
        self.phoneDebug.setObjectName(u"phoneDebug")
        self.phoneDebug.setReadOnly(True)

        self.phoneDebugLayout.addWidget(self.phoneDebug)

        self.phoneSplitter.addWidget(self.phoneDebugSection)

        self.phoneHorizontalLayout.addWidget(self.phoneSplitter)

        self.mainStackedWidget.addTab(self.phoneTab, "")
        self.geoTab = QWidget()
        self.geoTab.setObjectName(u"geoTab")
        self.geoHorizontalLayout = QHBoxLayout(self.geoTab)
        self.geoHorizontalLayout.setSpacing(8)
        self.geoHorizontalLayout.setObjectName(u"geoHorizontalLayout")
        self.geoHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.geoSplitter = QSplitter(self.geoTab)
        self.geoSplitter.setObjectName(u"geoSplitter")
        self.geoSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.geoSettingsSection = QWidget(self.geoSplitter)
        self.geoSettingsSection.setObjectName(u"geoSettingsSection")
        self.geoSettingsLayout = QVBoxLayout(self.geoSettingsSection)
        self.geoSettingsLayout.setSpacing(8)
        self.geoSettingsLayout.setObjectName(u"geoSettingsLayout")
        self.geoSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.geoCoordEdit = QLineEdit(self.geoSettingsSection)
        self.geoCoordEdit.setObjectName(u"geoCoordEdit")

        self.geoSettingsLayout.addWidget(self.geoCoordEdit)

        self.geoDateTimeEdit = QDateTimeEdit(self.geoSettingsSection)
        self.geoDateTimeEdit.setObjectName(u"geoDateTimeEdit")
        self.geoDateTimeEdit.setCalendarPopup(True)

        self.geoSettingsLayout.addWidget(self.geoDateTimeEdit)

        self.geoShadowRatioEdit = QLineEdit(self.geoSettingsSection)
        self.geoShadowRatioEdit.setObjectName(u"geoShadowRatioEdit")

        self.geoSettingsLayout.addWidget(self.geoShadowRatioEdit)

        self.geoShadowBearingEdit = QLineEdit(self.geoSettingsSection)
        self.geoShadowBearingEdit.setObjectName(u"geoShadowBearingEdit")

        self.geoSettingsLayout.addWidget(self.geoShadowBearingEdit)

        self.geoSunShadowButton = QPushButton(self.geoSettingsSection)
        self.geoSunShadowButton.setObjectName(u"geoSunShadowButton")

        self.geoSettingsLayout.addWidget(self.geoSunShadowButton)

        self.geoShadowSearchButton = QPushButton(self.geoSettingsSection)
        self.geoShadowSearchButton.setObjectName(u"geoShadowSearchButton")

        self.geoSettingsLayout.addWidget(self.geoShadowSearchButton)

        self.geoFirmsButton = QPushButton(self.geoSettingsSection)
        self.geoFirmsButton.setObjectName(u"geoFirmsButton")

        self.geoSettingsLayout.addWidget(self.geoFirmsButton)

        self.geoGdacsButton = QPushButton(self.geoSettingsSection)
        self.geoGdacsButton.setObjectName(u"geoGdacsButton")

        self.geoSettingsLayout.addWidget(self.geoGdacsButton)

        self.geoFullReportButton = QPushButton(self.geoSettingsSection)
        self.geoFullReportButton.setObjectName(u"geoFullReportButton")

        self.geoSettingsLayout.addWidget(self.geoFullReportButton)

        self.geoVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.geoSettingsLayout.addItem(self.geoVerticalSpacer)

        self.geoSplitter.addWidget(self.geoSettingsSection)
        self.geoDebugSection = QWidget(self.geoSplitter)
        self.geoDebugSection.setObjectName(u"geoDebugSection")
        self.geoDebugLayout = QVBoxLayout(self.geoDebugSection)
        self.geoDebugLayout.setSpacing(8)
        self.geoDebugLayout.setObjectName(u"geoDebugLayout")
        self.geoDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.geoDebug = QPlainTextEdit(self.geoDebugSection)
        self.geoDebug.setObjectName(u"geoDebug")

        self.geoDebugLayout.addWidget(self.geoDebug)

        self.geoSplitter.addWidget(self.geoDebugSection)

        self.geoHorizontalLayout.addWidget(self.geoSplitter)

        self.mainStackedWidget.addTab(self.geoTab, "")
        self.leaksTab = QWidget()
        self.leaksTab.setObjectName(u"leaksTab")
        self.leaksHorizontalLayout = QHBoxLayout(self.leaksTab)
        self.leaksHorizontalLayout.setSpacing(8)
        self.leaksHorizontalLayout.setObjectName(u"leaksHorizontalLayout")
        self.leaksHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.leaksSplitter = QSplitter(self.leaksTab)
        self.leaksSplitter.setObjectName(u"leaksSplitter")
        self.leaksSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.leaksSettingsSection = QWidget(self.leaksSplitter)
        self.leaksSettingsSection.setObjectName(u"leaksSettingsSection")
        self.leaksSettingsLayout = QVBoxLayout(self.leaksSettingsSection)
        self.leaksSettingsLayout.setSpacing(8)
        self.leaksSettingsLayout.setObjectName(u"leaksSettingsLayout")
        self.leaksSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.leakTargetEdit = QLineEdit(self.leaksSettingsSection)
        self.leakTargetEdit.setObjectName(u"leakTargetEdit")

        self.leaksSettingsLayout.addWidget(self.leakTargetEdit)

        self.leakSearchAllButton = QPushButton(self.leaksSettingsSection)
        self.leakSearchAllButton.setObjectName(u"leakSearchAllButton")

        self.leaksSettingsLayout.addWidget(self.leakSearchAllButton)

        self.leakInfostealerButton = QPushButton(self.leaksSettingsSection)
        self.leakInfostealerButton.setObjectName(u"leakInfostealerButton")

        self.leaksSettingsLayout.addWidget(self.leakInfostealerButton)

        self.leakLeakCheckButton = QPushButton(self.leaksSettingsSection)
        self.leakLeakCheckButton.setObjectName(u"leakLeakCheckButton")

        self.leaksSettingsLayout.addWidget(self.leakLeakCheckButton)

        self.leakHibpButton = QPushButton(self.leaksSettingsSection)
        self.leakHibpButton.setObjectName(u"leakHibpButton")

        self.leaksSettingsLayout.addWidget(self.leakHibpButton)

        self.leakDehashedButton = QPushButton(self.leaksSettingsSection)
        self.leakDehashedButton.setObjectName(u"leakDehashedButton")

        self.leaksSettingsLayout.addWidget(self.leakDehashedButton)

        self.leaksVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.leaksSettingsLayout.addItem(self.leaksVerticalSpacer)

        self.leaksSplitter.addWidget(self.leaksSettingsSection)
        self.leaksDebugSection = QWidget(self.leaksSplitter)
        self.leaksDebugSection.setObjectName(u"leaksDebugSection")
        self.leaksDebugLayout = QVBoxLayout(self.leaksDebugSection)
        self.leaksDebugLayout.setSpacing(8)
        self.leaksDebugLayout.setObjectName(u"leaksDebugLayout")
        self.leaksDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.leakDebug = QPlainTextEdit(self.leaksDebugSection)
        self.leakDebug.setObjectName(u"leakDebug")

        self.leaksDebugLayout.addWidget(self.leakDebug)

        self.leaksSplitter.addWidget(self.leaksDebugSection)

        self.leaksHorizontalLayout.addWidget(self.leaksSplitter)

        self.mainStackedWidget.addTab(self.leaksTab, "")
        self.archiveTab = QWidget()
        self.archiveTab.setObjectName(u"archiveTab")
        self.archiveHorizontalLayout = QHBoxLayout(self.archiveTab)
        self.archiveHorizontalLayout.setSpacing(8)
        self.archiveHorizontalLayout.setObjectName(u"archiveHorizontalLayout")
        self.archiveHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.archiveSplitter = QSplitter(self.archiveTab)
        self.archiveSplitter.setObjectName(u"archiveSplitter")
        self.archiveSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.archiveSettingsSection = QWidget(self.archiveSplitter)
        self.archiveSettingsSection.setObjectName(u"archiveSettingsSection")
        self.archiveSettingsLayout = QVBoxLayout(self.archiveSettingsSection)
        self.archiveSettingsLayout.setSpacing(8)
        self.archiveSettingsLayout.setObjectName(u"archiveSettingsLayout")
        self.archiveSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.archiveUrlEdit = QLineEdit(self.archiveSettingsSection)
        self.archiveUrlEdit.setObjectName(u"archiveUrlEdit")

        self.archiveSettingsLayout.addWidget(self.archiveUrlEdit)

        self.archiveCheckButton = QPushButton(self.archiveSettingsSection)
        self.archiveCheckButton.setObjectName(u"archiveCheckButton")

        self.archiveSettingsLayout.addWidget(self.archiveCheckButton)

        self.archiveAvailabilityButton = QPushButton(self.archiveSettingsSection)
        self.archiveAvailabilityButton.setObjectName(u"archiveAvailabilityButton")

        self.archiveSettingsLayout.addWidget(self.archiveAvailabilityButton)

        self.archiveSnapshotsButton = QPushButton(self.archiveSettingsSection)
        self.archiveSnapshotsButton.setObjectName(u"archiveSnapshotsButton")

        self.archiveSettingsLayout.addWidget(self.archiveSnapshotsButton)

        self.archiveSaveButton = QPushButton(self.archiveSettingsSection)
        self.archiveSaveButton.setObjectName(u"archiveSaveButton")

        self.archiveSettingsLayout.addWidget(self.archiveSaveButton)

        self.archiveTodayButton = QPushButton(self.archiveSettingsSection)
        self.archiveTodayButton.setObjectName(u"archiveTodayButton")

        self.archiveSettingsLayout.addWidget(self.archiveTodayButton)

        self.archiveVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.archiveSettingsLayout.addItem(self.archiveVerticalSpacer)

        self.archiveSplitter.addWidget(self.archiveSettingsSection)
        self.archiveDebugSection = QWidget(self.archiveSplitter)
        self.archiveDebugSection.setObjectName(u"archiveDebugSection")
        self.archiveDebugLayout = QVBoxLayout(self.archiveDebugSection)
        self.archiveDebugLayout.setSpacing(8)
        self.archiveDebugLayout.setObjectName(u"archiveDebugLayout")
        self.archiveDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.archiveDebug = QPlainTextEdit(self.archiveDebugSection)
        self.archiveDebug.setObjectName(u"archiveDebug")

        self.archiveDebugLayout.addWidget(self.archiveDebug)

        self.archiveSplitter.addWidget(self.archiveDebugSection)

        self.archiveHorizontalLayout.addWidget(self.archiveSplitter)

        self.mainStackedWidget.addTab(self.archiveTab, "")
        self.dorkingTab = QWidget()
        self.dorkingTab.setObjectName(u"dorkingTab")
        self.verticalLayout_12 = QVBoxLayout(self.dorkingTab)
        self.verticalLayout_12.setSpacing(8)
        self.verticalLayout_12.setObjectName(u"verticalLayout_12")
        self.verticalLayout_12.setContentsMargins(12, 12, 12, 12)
        self.gridLayout_5 = QGridLayout()
        self.gridLayout_5.setSpacing(8)
        self.gridLayout_5.setObjectName(u"gridLayout_5")
        self.gridLayout_5.setContentsMargins(0, 0, 0, 0)
        self.dorkCustomEditLayout = QHBoxLayout()
        self.dorkCustomEditLayout.setSpacing(8)
        self.dorkCustomEditLayout.setObjectName(u"dorkCustomEditLayout")
        self.dorkCustomEditLayout.setContentsMargins(0, 0, 0, 0)
        self.customDorkEdit = QLineEdit(self.dorkingTab)
        self.customDorkEdit.setObjectName(u"customDorkEdit")

        self.dorkCustomEditLayout.addWidget(self.customDorkEdit)

        self.dorkItButton = QPushButton(self.dorkingTab)
        self.dorkItButton.setObjectName(u"dorkItButton")
        self.dorkItButton.setMinimumSize(QSize(200, 0))

        self.dorkCustomEditLayout.addWidget(self.dorkItButton)


        self.gridLayout_5.addLayout(self.dorkCustomEditLayout, 3, 0, 1, 3)

        self.splitter = QSplitter(self.dorkingTab)
        self.splitter.setObjectName(u"splitter")
        self.splitter.setOrientation(Qt.Orientation.Horizontal)
        self.categorySection = QWidget(self.splitter)
        self.categorySection.setObjectName(u"categorySection")
        self.verticalLayout_14 = QVBoxLayout(self.categorySection)
        self.verticalLayout_14.setSpacing(8)
        self.verticalLayout_14.setObjectName(u"verticalLayout_14")
        self.verticalLayout_14.setContentsMargins(0, 0, 0, 0)
        self.dorksCategoryList = QListWidget(self.categorySection)
        self.dorksCategoryList.setObjectName(u"dorksCategoryList")

        self.verticalLayout_14.addWidget(self.dorksCategoryList)

        self.dorksCategorySearchEdit = QLineEdit(self.categorySection)
        self.dorksCategorySearchEdit.setObjectName(u"dorksCategorySearchEdit")

        self.verticalLayout_14.addWidget(self.dorksCategorySearchEdit)

        self.splitter.addWidget(self.categorySection)
        self.dorksSection = QWidget(self.splitter)
        self.dorksSection.setObjectName(u"dorksSection")
        self.verticalLayout_15 = QVBoxLayout(self.dorksSection)
        self.verticalLayout_15.setSpacing(8)
        self.verticalLayout_15.setObjectName(u"verticalLayout_15")
        self.verticalLayout_15.setContentsMargins(0, 0, 0, 0)
        self.dorksList = QListWidget(self.dorksSection)
        self.dorksList.setObjectName(u"dorksList")
        self.dorksList.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        self.verticalLayout_15.addWidget(self.dorksList)

        self.dorksListSearchEdit = QLineEdit(self.dorksSection)
        self.dorksListSearchEdit.setObjectName(u"dorksListSearchEdit")

        self.verticalLayout_15.addWidget(self.dorksListSearchEdit)

        self.splitter.addWidget(self.dorksSection)
        self.resultSection = QWidget(self.splitter)
        self.resultSection.setObjectName(u"resultSection")
        self.verticalLayout_16 = QVBoxLayout(self.resultSection)
        self.verticalLayout_16.setSpacing(8)
        self.verticalLayout_16.setObjectName(u"verticalLayout_16")
        self.verticalLayout_16.setContentsMargins(0, 0, 0, 0)
        self.dorksResult = QPlainTextEdit(self.resultSection)
        self.dorksResult.setObjectName(u"dorksResult")

        self.verticalLayout_16.addWidget(self.dorksResult)

        self.dorksResultSearchEdit = QLineEdit(self.resultSection)
        self.dorksResultSearchEdit.setObjectName(u"dorksResultSearchEdit")

        self.verticalLayout_16.addWidget(self.dorksResultSearchEdit)

        self.splitter.addWidget(self.resultSection)

        self.gridLayout_5.addWidget(self.splitter, 0, 0, 1, 3)

        self.groupBox_5 = QGroupBox(self.dorkingTab)
        self.groupBox_5.setObjectName(u"groupBox_5")
        self.groupBox_5.setMaximumSize(QSize(16777215, 80))
        self.horizontalLayout_5 = QHBoxLayout(self.groupBox_5)
        self.horizontalLayout_5.setSpacing(8)
        self.horizontalLayout_5.setObjectName(u"horizontalLayout_5")
        self.horizontalLayout_5.setContentsMargins(0, 0, 0, 0)
        self.useSearxngCheck = QCheckBox(self.groupBox_5)
        self.useSearxngCheck.setObjectName(u"useSearxngCheck")

        self.horizontalLayout_5.addWidget(self.useSearxngCheck)

        self.useCustomDorkCheck = QCheckBox(self.groupBox_5)
        self.useCustomDorkCheck.setObjectName(u"useCustomDorkCheck")

        self.horizontalLayout_5.addWidget(self.useCustomDorkCheck)

        self.horizontalSpacer_3 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_5.addItem(self.horizontalSpacer_3)


        self.gridLayout_5.addWidget(self.groupBox_5, 1, 0, 1, 3)


        self.verticalLayout_12.addLayout(self.gridLayout_5)

        self.mainStackedWidget.addTab(self.dorkingTab, "")
        self.webAnalyzerTab = QWidget()
        self.webAnalyzerTab.setObjectName(u"webAnalyzerTab")
        self.gridLayout_2 = QGridLayout(self.webAnalyzerTab)
        self.gridLayout_2.setSpacing(8)
        self.gridLayout_2.setObjectName(u"gridLayout_2")
        self.gridLayout_2.setContentsMargins(12, 12, 12, 12)
        self.tabWidget = QTabWidget(self.webAnalyzerTab)
        self.tabWidget.setObjectName(u"tabWidget")
        self.webInfraTab = QWidget()
        self.webInfraTab.setObjectName(u"webInfraTab")
        self.gridLayout_webInfra = QGridLayout(self.webInfraTab)
        self.gridLayout_webInfra.setSpacing(8)
        self.gridLayout_webInfra.setObjectName(u"gridLayout_webInfra")
        self.gridLayout_webInfra.setContentsMargins(12, 12, 12, 12)
        self.serverNmapDebug = QTextBrowser(self.webInfraTab)
        self.serverNmapDebug.setObjectName(u"serverNmapDebug")
        self.serverNmapDebug.setMinimumSize(QSize(0, 70))
        self.serverNmapDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webInfra.addWidget(self.serverNmapDebug, 4, 1, 1, 1)

        self.domainDNSCheck = QCheckBox(self.webInfraTab)
        self.domainDNSCheck.setObjectName(u"domainDNSCheck")
        self.domainDNSCheck.setChecked(True)

        self.gridLayout_webInfra.addWidget(self.domainDNSCheck, 1, 1, 1, 1)

        self.serverTlsDebug = QTextBrowser(self.webInfraTab)
        self.serverTlsDebug.setObjectName(u"serverTlsDebug")
        self.serverTlsDebug.setMinimumSize(QSize(0, 70))
        self.serverTlsDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webInfra.addWidget(self.serverTlsDebug, 4, 0, 1, 1)

        self.serverDnsAnalyzeDebug = QTextBrowser(self.webInfraTab)
        self.serverDnsAnalyzeDebug.setObjectName(u"serverDnsAnalyzeDebug")
        self.serverDnsAnalyzeDebug.setMinimumSize(QSize(0, 70))
        self.serverDnsAnalyzeDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webInfra.addWidget(self.serverDnsAnalyzeDebug, 2, 1, 1, 1)

        self.domainLocationCheck = QCheckBox(self.webInfraTab)
        self.domainLocationCheck.setObjectName(u"domainLocationCheck")
        self.domainLocationCheck.setChecked(True)

        self.gridLayout_webInfra.addWidget(self.domainLocationCheck, 1, 0, 1, 1)

        self.hboxLayout = QHBoxLayout()
        self.hboxLayout.setSpacing(8)
        self.hboxLayout.setObjectName(u"hboxLayout")
        self.infraDomainEdit = QLineEdit(self.webInfraTab)
        self.infraDomainEdit.setObjectName(u"infraDomainEdit")
        self.infraDomainEdit.setMinimumSize(QSize(0, 30))
        self.infraDomainEdit.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout.addWidget(self.infraDomainEdit)

        self.runInfraScanButton = QPushButton(self.webInfraTab)
        self.runInfraScanButton.setObjectName(u"runInfraScanButton")
        self.runInfraScanButton.setMinimumSize(QSize(200, 30))
        self.runInfraScanButton.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout.addWidget(self.runInfraScanButton)


        self.gridLayout_webInfra.addLayout(self.hboxLayout, 0, 0, 1, 2)

        self.serverLocationDebug = QTextBrowser(self.webInfraTab)
        self.serverLocationDebug.setObjectName(u"serverLocationDebug")
        self.serverLocationDebug.setMinimumSize(QSize(0, 70))
        self.serverLocationDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webInfra.addWidget(self.serverLocationDebug, 2, 0, 1, 1)

        self.domainNmapCheck = QCheckBox(self.webInfraTab)
        self.domainNmapCheck.setObjectName(u"domainNmapCheck")
        self.domainNmapCheck.setChecked(True)

        self.gridLayout_webInfra.addWidget(self.domainNmapCheck, 3, 1, 1, 1)

        self.domainSSLCheck = QCheckBox(self.webInfraTab)
        self.domainSSLCheck.setObjectName(u"domainSSLCheck")
        self.domainSSLCheck.setChecked(True)

        self.gridLayout_webInfra.addWidget(self.domainSSLCheck, 3, 0, 1, 1)

        self.domainIP2LocationGeoCheck = QCheckBox(self.webInfraTab)
        self.domainIP2LocationGeoCheck.setObjectName(u"domainIP2LocationGeoCheck")
        self.domainIP2LocationGeoCheck.setChecked(True)

        self.gridLayout_webInfra.addWidget(self.domainIP2LocationGeoCheck, 5, 0, 1, 1)

        self.ip2locationGeoDebug = QTextBrowser(self.webInfraTab)
        self.ip2locationGeoDebug.setObjectName(u"ip2locationGeoDebug")
        self.ip2locationGeoDebug.setMinimumSize(QSize(0, 70))
        self.ip2locationGeoDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webInfra.addWidget(self.ip2locationGeoDebug, 6, 0, 1, 2)

        self.tabWidget.addTab(self.webInfraTab, "")
        self.webWebTab = QWidget()
        self.webWebTab.setObjectName(u"webWebTab")
        self.gridLayout_webWeb = QGridLayout(self.webWebTab)
        self.gridLayout_webWeb.setSpacing(8)
        self.gridLayout_webWeb.setObjectName(u"gridLayout_webWeb")
        self.gridLayout_webWeb.setContentsMargins(12, 12, 12, 12)
        self.hboxLayout1 = QHBoxLayout()
        self.hboxLayout1.setSpacing(8)
        self.hboxLayout1.setObjectName(u"hboxLayout1")
        self.webSurfaceDomainEdit = QLineEdit(self.webWebTab)
        self.webSurfaceDomainEdit.setObjectName(u"webSurfaceDomainEdit")
        self.webSurfaceDomainEdit.setMinimumSize(QSize(0, 30))
        self.webSurfaceDomainEdit.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout1.addWidget(self.webSurfaceDomainEdit)

        self.runWebScanButton = QPushButton(self.webWebTab)
        self.runWebScanButton.setObjectName(u"runWebScanButton")
        self.runWebScanButton.setMinimumSize(QSize(200, 30))
        self.runWebScanButton.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout1.addWidget(self.runWebScanButton)


        self.gridLayout_webWeb.addLayout(self.hboxLayout1, 0, 0, 1, 3)

        self.domainHeadersCheck = QCheckBox(self.webWebTab)
        self.domainHeadersCheck.setObjectName(u"domainHeadersCheck")
        self.domainHeadersCheck.setChecked(True)

        self.gridLayout_webWeb.addWidget(self.domainHeadersCheck, 1, 0, 1, 1)

        self.serverWafDebug = QTextBrowser(self.webWebTab)
        self.serverWafDebug.setObjectName(u"serverWafDebug")
        self.serverWafDebug.setMinimumSize(QSize(0, 70))
        self.serverWafDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWeb.addWidget(self.serverWafDebug, 2, 0, 1, 1)

        self.securityTxtCheck = QCheckBox(self.webWebTab)
        self.securityTxtCheck.setObjectName(u"securityTxtCheck")
        self.securityTxtCheck.setChecked(True)

        self.gridLayout_webWeb.addWidget(self.securityTxtCheck, 1, 1, 1, 1)

        self.securityTxtDebug = QTextBrowser(self.webWebTab)
        self.securityTxtDebug.setObjectName(u"securityTxtDebug")
        self.securityTxtDebug.setMinimumSize(QSize(0, 70))
        self.securityTxtDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWeb.addWidget(self.securityTxtDebug, 2, 1, 1, 1)

        self.cookiesCheck = QCheckBox(self.webWebTab)
        self.cookiesCheck.setObjectName(u"cookiesCheck")
        self.cookiesCheck.setChecked(True)

        self.gridLayout_webWeb.addWidget(self.cookiesCheck, 1, 2, 1, 1)

        self.cookiesDebug = QTextBrowser(self.webWebTab)
        self.cookiesDebug.setObjectName(u"cookiesDebug")
        self.cookiesDebug.setMinimumSize(QSize(0, 70))
        self.cookiesDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWeb.addWidget(self.cookiesDebug, 2, 2, 1, 1)

        self.socialTagsCheck = QCheckBox(self.webWebTab)
        self.socialTagsCheck.setObjectName(u"socialTagsCheck")
        self.socialTagsCheck.setChecked(True)

        self.gridLayout_webWeb.addWidget(self.socialTagsCheck, 3, 0, 1, 1)

        self.socialTagsDebug = QTextBrowser(self.webWebTab)
        self.socialTagsDebug.setObjectName(u"socialTagsDebug")
        self.socialTagsDebug.setMinimumSize(QSize(0, 70))
        self.socialTagsDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWeb.addWidget(self.socialTagsDebug, 4, 0, 1, 1)

        self.domainRobotsCheck = QCheckBox(self.webWebTab)
        self.domainRobotsCheck.setObjectName(u"domainRobotsCheck")
        self.domainRobotsCheck.setChecked(True)

        self.gridLayout_webWeb.addWidget(self.domainRobotsCheck, 3, 1, 1, 1)

        self.serverRobotsDebug = QTextBrowser(self.webWebTab)
        self.serverRobotsDebug.setObjectName(u"serverRobotsDebug")
        self.serverRobotsDebug.setMinimumSize(QSize(0, 70))
        self.serverRobotsDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWeb.addWidget(self.serverRobotsDebug, 4, 1, 1, 1)

        self.domainJsSecretsCheck = QCheckBox(self.webWebTab)
        self.domainJsSecretsCheck.setObjectName(u"domainJsSecretsCheck")
        self.domainJsSecretsCheck.setChecked(True)

        self.gridLayout_webWeb.addWidget(self.domainJsSecretsCheck, 3, 2, 1, 1)

        self.serverJsSecretsDebug = QTextBrowser(self.webWebTab)
        self.serverJsSecretsDebug.setObjectName(u"serverJsSecretsDebug")
        self.serverJsSecretsDebug.setMinimumSize(QSize(0, 70))
        self.serverJsSecretsDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWeb.addWidget(self.serverJsSecretsDebug, 4, 2, 1, 1)

        self.tabWidget.addTab(self.webWebTab, "")
        self.webDiscoveryTab = QWidget()
        self.webDiscoveryTab.setObjectName(u"webDiscoveryTab")
        self.gridLayout_webDiscovery = QGridLayout(self.webDiscoveryTab)
        self.gridLayout_webDiscovery.setSpacing(8)
        self.gridLayout_webDiscovery.setObjectName(u"gridLayout_webDiscovery")
        self.gridLayout_webDiscovery.setContentsMargins(12, 12, 12, 12)
        self.hboxLayout2 = QHBoxLayout()
        self.hboxLayout2.setSpacing(8)
        self.hboxLayout2.setObjectName(u"hboxLayout2")
        self.discoveryDomainEdit = QLineEdit(self.webDiscoveryTab)
        self.discoveryDomainEdit.setObjectName(u"discoveryDomainEdit")
        self.discoveryDomainEdit.setMinimumSize(QSize(0, 30))
        self.discoveryDomainEdit.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout2.addWidget(self.discoveryDomainEdit)

        self.runDiscoveryScanButton = QPushButton(self.webDiscoveryTab)
        self.runDiscoveryScanButton.setObjectName(u"runDiscoveryScanButton")
        self.runDiscoveryScanButton.setMinimumSize(QSize(200, 30))
        self.runDiscoveryScanButton.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout2.addWidget(self.runDiscoveryScanButton)


        self.gridLayout_webDiscovery.addLayout(self.hboxLayout2, 0, 0, 1, 3)

        self.domainSubdomainsCheck = QCheckBox(self.webDiscoveryTab)
        self.domainSubdomainsCheck.setObjectName(u"domainSubdomainsCheck")
        self.domainSubdomainsCheck.setChecked(True)

        self.gridLayout_webDiscovery.addWidget(self.domainSubdomainsCheck, 1, 0, 1, 1)

        self.serverSubdomainsDebug = QTextBrowser(self.webDiscoveryTab)
        self.serverSubdomainsDebug.setObjectName(u"serverSubdomainsDebug")
        self.serverSubdomainsDebug.setMinimumSize(QSize(0, 70))
        self.serverSubdomainsDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webDiscovery.addWidget(self.serverSubdomainsDebug, 2, 0, 1, 1)

        self.certTrCheck = QCheckBox(self.webDiscoveryTab)
        self.certTrCheck.setObjectName(u"certTrCheck")
        self.certTrCheck.setChecked(True)

        self.gridLayout_webDiscovery.addWidget(self.certTrCheck, 1, 1, 1, 1)

        self.certTrDebug = QTextBrowser(self.webDiscoveryTab)
        self.certTrDebug.setObjectName(u"certTrDebug")
        self.certTrDebug.setMinimumSize(QSize(0, 70))
        self.certTrDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webDiscovery.addWidget(self.certTrDebug, 2, 1, 1, 1)

        self.domainsOnIpCheck = QCheckBox(self.webDiscoveryTab)
        self.domainsOnIpCheck.setObjectName(u"domainsOnIpCheck")
        self.domainsOnIpCheck.setChecked(True)

        self.gridLayout_webDiscovery.addWidget(self.domainsOnIpCheck, 1, 2, 1, 1)

        self.domainsOnIpDebug = QTextBrowser(self.webDiscoveryTab)
        self.domainsOnIpDebug.setObjectName(u"domainsOnIpDebug")
        self.domainsOnIpDebug.setMinimumSize(QSize(0, 70))
        self.domainsOnIpDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webDiscovery.addWidget(self.domainsOnIpDebug, 2, 2, 1, 1)

        self.tabWidget.addTab(self.webDiscoveryTab, "")
        self.webSecurityTab = QWidget()
        self.webSecurityTab.setObjectName(u"webSecurityTab")
        self.gridLayout_webSecurity = QGridLayout(self.webSecurityTab)
        self.gridLayout_webSecurity.setSpacing(8)
        self.gridLayout_webSecurity.setObjectName(u"gridLayout_webSecurity")
        self.gridLayout_webSecurity.setContentsMargins(12, 12, 12, 12)
        self.domainMalwareCheck = QCheckBox(self.webSecurityTab)
        self.domainMalwareCheck.setObjectName(u"domainMalwareCheck")
        self.domainMalwareCheck.setChecked(True)

        self.gridLayout_webSecurity.addWidget(self.domainMalwareCheck, 1, 0, 1, 1)

        self.domainThreatIntelCheck = QCheckBox(self.webSecurityTab)
        self.domainThreatIntelCheck.setObjectName(u"domainThreatIntelCheck")
        self.domainThreatIntelCheck.setChecked(True)

        self.gridLayout_webSecurity.addWidget(self.domainThreatIntelCheck, 1, 1, 1, 1)

        self.hboxLayout3 = QHBoxLayout()
        self.hboxLayout3.setSpacing(8)
        self.hboxLayout3.setObjectName(u"hboxLayout3")
        self.securityDomainEdit = QLineEdit(self.webSecurityTab)
        self.securityDomainEdit.setObjectName(u"securityDomainEdit")
        self.securityDomainEdit.setMinimumSize(QSize(0, 30))
        self.securityDomainEdit.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout3.addWidget(self.securityDomainEdit)

        self.runSecurityScanButton = QPushButton(self.webSecurityTab)
        self.runSecurityScanButton.setObjectName(u"runSecurityScanButton")
        self.runSecurityScanButton.setMinimumSize(QSize(200, 30))
        self.runSecurityScanButton.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout3.addWidget(self.runSecurityScanButton)


        self.gridLayout_webSecurity.addLayout(self.hboxLayout3, 0, 0, 1, 2)

        self.domainIP2LocationCheck = QCheckBox(self.webSecurityTab)
        self.domainIP2LocationCheck.setObjectName(u"domainIP2LocationCheck")
        self.domainIP2LocationCheck.setChecked(True)

        self.gridLayout_webSecurity.addWidget(self.domainIP2LocationCheck, 3, 0, 1, 1)

        self.domainNetAPICheck = QCheckBox(self.webSecurityTab)
        self.domainNetAPICheck.setObjectName(u"domainNetAPICheck")
        self.domainNetAPICheck.setChecked(True)

        self.gridLayout_webSecurity.addWidget(self.domainNetAPICheck, 3, 1, 1, 1)

        self.serverThreatIntelDebug = QTextBrowser(self.webSecurityTab)
        self.serverThreatIntelDebug.setObjectName(u"serverThreatIntelDebug")
        self.serverThreatIntelDebug.setMinimumSize(QSize(0, 70))
        self.serverThreatIntelDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webSecurity.addWidget(self.serverThreatIntelDebug, 2, 1, 1, 1)

        self.serverMalwareDebug = QTextBrowser(self.webSecurityTab)
        self.serverMalwareDebug.setObjectName(u"serverMalwareDebug")
        self.serverMalwareDebug.setMinimumSize(QSize(0, 70))
        self.serverMalwareDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webSecurity.addWidget(self.serverMalwareDebug, 2, 0, 1, 1)

        self.ip2locationNetworkDebug = QTextBrowser(self.webSecurityTab)
        self.ip2locationNetworkDebug.setObjectName(u"ip2locationNetworkDebug")
        self.ip2locationNetworkDebug.setMinimumSize(QSize(0, 70))
        self.ip2locationNetworkDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webSecurity.addWidget(self.ip2locationNetworkDebug, 4, 0, 1, 1)

        self.ip2locationThreatDebug = QTextBrowser(self.webSecurityTab)
        self.ip2locationThreatDebug.setObjectName(u"ip2locationThreatDebug")
        self.ip2locationThreatDebug.setMinimumSize(QSize(0, 70))
        self.ip2locationThreatDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webSecurity.addWidget(self.ip2locationThreatDebug, 5, 0, 1, 1)

        self.serverNetAPIDebug = QTextBrowser(self.webSecurityTab)
        self.serverNetAPIDebug.setObjectName(u"serverNetAPIDebug")
        self.serverNetAPIDebug.setMinimumSize(QSize(0, 70))
        self.serverNetAPIDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webSecurity.addWidget(self.serverNetAPIDebug, 4, 1, 2, 1)

        self.tabWidget.addTab(self.webSecurityTab, "")
        self.webWhoisTab = QWidget()
        self.webWhoisTab.setObjectName(u"webWhoisTab")
        self.gridLayout_webWhois = QGridLayout(self.webWhoisTab)
        self.gridLayout_webWhois.setSpacing(8)
        self.gridLayout_webWhois.setObjectName(u"gridLayout_webWhois")
        self.gridLayout_webWhois.setContentsMargins(12, 12, 12, 12)
        self.hboxLayout4 = QHBoxLayout()
        self.hboxLayout4.setSpacing(8)
        self.hboxLayout4.setObjectName(u"hboxLayout4")
        self.whoisDomainEdit = QLineEdit(self.webWhoisTab)
        self.whoisDomainEdit.setObjectName(u"whoisDomainEdit")
        self.whoisDomainEdit.setMinimumSize(QSize(220, 30))
        self.whoisDomainEdit.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout4.addWidget(self.whoisDomainEdit)

        self.reverseWhoisQueryEdit = QLineEdit(self.webWhoisTab)
        self.reverseWhoisQueryEdit.setObjectName(u"reverseWhoisQueryEdit")
        self.reverseWhoisQueryEdit.setMinimumSize(QSize(0, 30))
        self.reverseWhoisQueryEdit.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout4.addWidget(self.reverseWhoisQueryEdit)

        self.domainWhoisCheck = QCheckBox(self.webWhoisTab)
        self.domainWhoisCheck.setObjectName(u"domainWhoisCheck")
        self.domainWhoisCheck.setChecked(True)

        self.hboxLayout4.addWidget(self.domainWhoisCheck)

        self.runWhoisAnalyze = QPushButton(self.webWhoisTab)
        self.runWhoisAnalyze.setObjectName(u"runWhoisAnalyze")
        self.runWhoisAnalyze.setMinimumSize(QSize(200, 30))
        self.runWhoisAnalyze.setMaximumSize(QSize(16777215, 30))

        self.hboxLayout4.addWidget(self.runWhoisAnalyze)


        self.gridLayout_webWhois.addLayout(self.hboxLayout4, 0, 0, 1, 3)

        self.serverWhoisDebug = QTextBrowser(self.webWhoisTab)
        self.serverWhoisDebug.setObjectName(u"serverWhoisDebug")
        self.serverWhoisDebug.setMinimumSize(QSize(0, 70))
        self.serverWhoisDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWhois.addWidget(self.serverWhoisDebug, 1, 0, 1, 1)

        self.serverWhoisHistoryDebug = QTextBrowser(self.webWhoisTab)
        self.serverWhoisHistoryDebug.setObjectName(u"serverWhoisHistoryDebug")
        self.serverWhoisHistoryDebug.setMinimumSize(QSize(0, 70))
        self.serverWhoisHistoryDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWhois.addWidget(self.serverWhoisHistoryDebug, 1, 1, 1, 1)

        self.serverReverseWhoisDebug = QTextBrowser(self.webWhoisTab)
        self.serverReverseWhoisDebug.setObjectName(u"serverReverseWhoisDebug")
        self.serverReverseWhoisDebug.setMinimumSize(QSize(0, 70))
        self.serverReverseWhoisDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWhois.addWidget(self.serverReverseWhoisDebug, 1, 2, 1, 1)

        self.serverDomainTimelineDebug = QTextBrowser(self.webWhoisTab)
        self.serverDomainTimelineDebug.setObjectName(u"serverDomainTimelineDebug")
        self.serverDomainTimelineDebug.setMinimumSize(QSize(0, 110))
        self.serverDomainTimelineDebug.setMaximumSize(QSize(16777215, 16777215))

        self.gridLayout_webWhois.addWidget(self.serverDomainTimelineDebug, 2, 0, 1, 3)

        self.tabWidget.addTab(self.webWhoisTab, "")
        self.shodan = QWidget()
        self.shodan.setObjectName(u"shodan")
        self.horizontalLayout_9 = QHBoxLayout(self.shodan)
        self.horizontalLayout_9.setObjectName(u"horizontalLayout_9")
        self.shodanSplitter = QSplitter(self.shodan)
        self.shodanSplitter.setObjectName(u"shodanSplitter")
        self.shodanSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.shodanSplitter.setChildrenCollapsible(False)
        self.shodanSettingsSection = QWidget(self.shodanSplitter)
        self.shodanSettingsSection.setObjectName(u"shodanSettingsSection")
        self.shodanSettingsSection.setMinimumSize(QSize(330, 0))
        self.shodanSettingsLayout = QVBoxLayout(self.shodanSettingsSection)
        self.shodanSettingsLayout.setSpacing(8)
        self.shodanSettingsLayout.setObjectName(u"shodanSettingsLayout")
        self.shodanSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanScrollArea = QScrollArea(self.shodanSettingsSection)
        self.shodanScrollArea.setObjectName(u"shodanScrollArea")
        self.shodanScrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.shodanScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.shodanScrollArea.setWidgetResizable(True)
        self.shodanScrollContainer = QWidget()
        self.shodanScrollContainer.setObjectName(u"shodanScrollContainer")
        self.shodanScrollLayout = QVBoxLayout(self.shodanScrollContainer)
        self.shodanScrollLayout.setSpacing(8)
        self.shodanScrollLayout.setObjectName(u"shodanScrollLayout")
        self.shodanScrollLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanTargetEdit = QLineEdit(self.shodanScrollContainer)
        self.shodanTargetEdit.setObjectName(u"shodanTargetEdit")

        self.shodanScrollLayout.addWidget(self.shodanTargetEdit)

        self.shodanPageLayout = QHBoxLayout()
        self.shodanPageLayout.setSpacing(8)
        self.shodanPageLayout.setObjectName(u"shodanPageLayout")
        self.shodanPageLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanPageLabel = QLabel(self.shodanScrollContainer)
        self.shodanPageLabel.setObjectName(u"shodanPageLabel")

        self.shodanPageLayout.addWidget(self.shodanPageLabel)

        self.shodanPageSpin = QSpinBox(self.shodanScrollContainer)
        self.shodanPageSpin.setObjectName(u"shodanPageSpin")
        self.shodanPageSpin.setMinimum(1)
        self.shodanPageSpin.setMaximum(100)

        self.shodanPageLayout.addWidget(self.shodanPageSpin)


        self.shodanScrollLayout.addLayout(self.shodanPageLayout)

        self.shodanHostBtn = QPushButton(self.shodanScrollContainer)
        self.shodanHostBtn.setObjectName(u"shodanHostBtn")

        self.shodanScrollLayout.addWidget(self.shodanHostBtn)

        self.shodanSearchBtn = QPushButton(self.shodanScrollContainer)
        self.shodanSearchBtn.setObjectName(u"shodanSearchBtn")

        self.shodanScrollLayout.addWidget(self.shodanSearchBtn)

        self.shodanCountBtn = QPushButton(self.shodanScrollContainer)
        self.shodanCountBtn.setObjectName(u"shodanCountBtn")

        self.shodanScrollLayout.addWidget(self.shodanCountBtn)

        self.shodanFacetsBtn = QPushButton(self.shodanScrollContainer)
        self.shodanFacetsBtn.setObjectName(u"shodanFacetsBtn")

        self.shodanScrollLayout.addWidget(self.shodanFacetsBtn)

        self.shodanQueriesBtn = QPushButton(self.shodanScrollContainer)
        self.shodanQueriesBtn.setObjectName(u"shodanQueriesBtn")

        self.shodanScrollLayout.addWidget(self.shodanQueriesBtn)

        self.shodanHoneyscoreBtn = QPushButton(self.shodanScrollContainer)
        self.shodanHoneyscoreBtn.setObjectName(u"shodanHoneyscoreBtn")

        self.shodanScrollLayout.addWidget(self.shodanHoneyscoreBtn)

        self.shodanDnsGroup = QGroupBox(self.shodanScrollContainer)
        self.shodanDnsGroup.setObjectName(u"shodanDnsGroup")
        self.shodanDnsLayout = QVBoxLayout(self.shodanDnsGroup)
        self.shodanDnsLayout.setSpacing(8)
        self.shodanDnsLayout.setObjectName(u"shodanDnsLayout")
        self.shodanDnsLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanDomainEdit = QLineEdit(self.shodanDnsGroup)
        self.shodanDomainEdit.setObjectName(u"shodanDomainEdit")

        self.shodanDnsLayout.addWidget(self.shodanDomainEdit)

        self.shodanDnsBtn = QPushButton(self.shodanDnsGroup)
        self.shodanDnsBtn.setObjectName(u"shodanDnsBtn")

        self.shodanDnsLayout.addWidget(self.shodanDnsBtn)


        self.shodanScrollLayout.addWidget(self.shodanDnsGroup)

        self.shodanExploitsGroup = QGroupBox(self.shodanScrollContainer)
        self.shodanExploitsGroup.setObjectName(u"shodanExploitsGroup")
        self.shodanExploitsLayout = QVBoxLayout(self.shodanExploitsGroup)
        self.shodanExploitsLayout.setSpacing(8)
        self.shodanExploitsLayout.setObjectName(u"shodanExploitsLayout")
        self.shodanExploitsLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanExploitEdit = QLineEdit(self.shodanExploitsGroup)
        self.shodanExploitEdit.setObjectName(u"shodanExploitEdit")

        self.shodanExploitsLayout.addWidget(self.shodanExploitEdit)

        self.shodanExploitsBtn = QPushButton(self.shodanExploitsGroup)
        self.shodanExploitsBtn.setObjectName(u"shodanExploitsBtn")

        self.shodanExploitsLayout.addWidget(self.shodanExploitsBtn)


        self.shodanScrollLayout.addWidget(self.shodanExploitsGroup)

        self.shodanScanGroup = QGroupBox(self.shodanScrollContainer)
        self.shodanScanGroup.setObjectName(u"shodanScanGroup")
        self.shodanScanLayout = QVBoxLayout(self.shodanScanGroup)
        self.shodanScanLayout.setSpacing(8)
        self.shodanScanLayout.setObjectName(u"shodanScanLayout")
        self.shodanScanLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanScanBtn = QPushButton(self.shodanScanGroup)
        self.shodanScanBtn.setObjectName(u"shodanScanBtn")

        self.shodanScanLayout.addWidget(self.shodanScanBtn)

        self.shodanScanIdEdit = QLineEdit(self.shodanScanGroup)
        self.shodanScanIdEdit.setObjectName(u"shodanScanIdEdit")

        self.shodanScanLayout.addWidget(self.shodanScanIdEdit)

        self.shodanScanStatusBtn = QPushButton(self.shodanScanGroup)
        self.shodanScanStatusBtn.setObjectName(u"shodanScanStatusBtn")

        self.shodanScanLayout.addWidget(self.shodanScanStatusBtn)


        self.shodanScrollLayout.addWidget(self.shodanScanGroup)

        self.shodanAlertsGroup = QGroupBox(self.shodanScrollContainer)
        self.shodanAlertsGroup.setObjectName(u"shodanAlertsGroup")
        self.shodanAlertsLayout = QVBoxLayout(self.shodanAlertsGroup)
        self.shodanAlertsLayout.setSpacing(8)
        self.shodanAlertsLayout.setObjectName(u"shodanAlertsLayout")
        self.shodanAlertsLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanAlertNameEdit = QLineEdit(self.shodanAlertsGroup)
        self.shodanAlertNameEdit.setObjectName(u"shodanAlertNameEdit")

        self.shodanAlertsLayout.addWidget(self.shodanAlertNameEdit)

        self.shodanAlertIpEdit = QLineEdit(self.shodanAlertsGroup)
        self.shodanAlertIpEdit.setObjectName(u"shodanAlertIpEdit")

        self.shodanAlertsLayout.addWidget(self.shodanAlertIpEdit)

        self.shodanAlertCreateBtn = QPushButton(self.shodanAlertsGroup)
        self.shodanAlertCreateBtn.setObjectName(u"shodanAlertCreateBtn")

        self.shodanAlertsLayout.addWidget(self.shodanAlertCreateBtn)

        self.shodanAlertIdEdit = QLineEdit(self.shodanAlertsGroup)
        self.shodanAlertIdEdit.setObjectName(u"shodanAlertIdEdit")

        self.shodanAlertsLayout.addWidget(self.shodanAlertIdEdit)

        self.shodanAlertActionsLayout = QHBoxLayout()
        self.shodanAlertActionsLayout.setSpacing(8)
        self.shodanAlertActionsLayout.setObjectName(u"shodanAlertActionsLayout")
        self.shodanAlertActionsLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanAlertListBtn = QPushButton(self.shodanAlertsGroup)
        self.shodanAlertListBtn.setObjectName(u"shodanAlertListBtn")

        self.shodanAlertActionsLayout.addWidget(self.shodanAlertListBtn)

        self.shodanAlertDeleteBtn = QPushButton(self.shodanAlertsGroup)
        self.shodanAlertDeleteBtn.setObjectName(u"shodanAlertDeleteBtn")

        self.shodanAlertActionsLayout.addWidget(self.shodanAlertDeleteBtn)


        self.shodanAlertsLayout.addLayout(self.shodanAlertActionsLayout)


        self.shodanScrollLayout.addWidget(self.shodanAlertsGroup)

        self.shodanApiGroup = QGroupBox(self.shodanScrollContainer)
        self.shodanApiGroup.setObjectName(u"shodanApiGroup")
        self.shodanApiLayout = QHBoxLayout(self.shodanApiGroup)
        self.shodanApiLayout.setSpacing(8)
        self.shodanApiLayout.setObjectName(u"shodanApiLayout")
        self.shodanApiLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanInfoBtn = QPushButton(self.shodanApiGroup)
        self.shodanInfoBtn.setObjectName(u"shodanInfoBtn")

        self.shodanApiLayout.addWidget(self.shodanInfoBtn)

        self.shodanMyIpBtn = QPushButton(self.shodanApiGroup)
        self.shodanMyIpBtn.setObjectName(u"shodanMyIpBtn")

        self.shodanApiLayout.addWidget(self.shodanMyIpBtn)

        self.shodanCatalogBtn = QPushButton(self.shodanApiGroup)
        self.shodanCatalogBtn.setObjectName(u"shodanCatalogBtn")

        self.shodanApiLayout.addWidget(self.shodanCatalogBtn)


        self.shodanScrollLayout.addWidget(self.shodanApiGroup)

        self.shodanToGraphBtn = QPushButton(self.shodanScrollContainer)
        self.shodanToGraphBtn.setObjectName(u"shodanToGraphBtn")

        self.shodanScrollLayout.addWidget(self.shodanToGraphBtn)

        self.shodanVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.shodanScrollLayout.addItem(self.shodanVerticalSpacer)

        self.shodanProgress = QProgressBar(self.shodanScrollContainer)
        self.shodanProgress.setObjectName(u"shodanProgress")
        self.shodanProgress.setValue(0)

        self.shodanScrollLayout.addWidget(self.shodanProgress)

        self.shodanScrollArea.setWidget(self.shodanScrollContainer)

        self.shodanSettingsLayout.addWidget(self.shodanScrollArea)

        self.shodanSplitter.addWidget(self.shodanSettingsSection)
        self.shodanDebugSection = QWidget(self.shodanSplitter)
        self.shodanDebugSection.setObjectName(u"shodanDebugSection")
        self.shodanDebugSection.setMinimumSize(QSize(420, 0))
        self.shodanDebugLayout = QVBoxLayout(self.shodanDebugSection)
        self.shodanDebugLayout.setSpacing(8)
        self.shodanDebugLayout.setObjectName(u"shodanDebugLayout")
        self.shodanDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.shodanDebug = QPlainTextEdit(self.shodanDebugSection)
        self.shodanDebug.setObjectName(u"shodanDebug")
        self.shodanDebug.setReadOnly(True)

        self.shodanDebugLayout.addWidget(self.shodanDebug)

        self.shodanSplitter.addWidget(self.shodanDebugSection)

        self.horizontalLayout_9.addWidget(self.shodanSplitter)

        self.tabWidget.addTab(self.shodan, "")

        self.gridLayout_2.addWidget(self.tabWidget, 5, 0, 1, 1)

        self.mainStackedWidget.addTab(self.webAnalyzerTab, "")
        self.githubTab = QWidget()
        self.githubTab.setObjectName(u"githubTab")
        self.githubHorizontalLayout = QHBoxLayout(self.githubTab)
        self.githubHorizontalLayout.setSpacing(8)
        self.githubHorizontalLayout.setObjectName(u"githubHorizontalLayout")
        self.githubHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.githubSplitter = QSplitter(self.githubTab)
        self.githubSplitter.setObjectName(u"githubSplitter")
        self.githubSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.githubSettingsSection = QWidget(self.githubSplitter)
        self.githubSettingsSection.setObjectName(u"githubSettingsSection")
        self.githubSettingsLayout = QVBoxLayout(self.githubSettingsSection)
        self.githubSettingsLayout.setSpacing(8)
        self.githubSettingsLayout.setObjectName(u"githubSettingsLayout")
        self.githubSettingsLayout.setContentsMargins(12, 12, 12, 12)
        self.githubUserEdit = QLineEdit(self.githubSettingsSection)
        self.githubUserEdit.setObjectName(u"githubUserEdit")

        self.githubSettingsLayout.addWidget(self.githubUserEdit)

        self.githubUserSearchBtn = QPushButton(self.githubSettingsSection)
        self.githubUserSearchBtn.setObjectName(u"githubUserSearchBtn")

        self.githubSettingsLayout.addWidget(self.githubUserSearchBtn)

        self.githubRepoEdit = QLineEdit(self.githubSettingsSection)
        self.githubRepoEdit.setObjectName(u"githubRepoEdit")

        self.githubSettingsLayout.addWidget(self.githubRepoEdit)

        self.githubRepoSearchBtn = QPushButton(self.githubSettingsSection)
        self.githubRepoSearchBtn.setObjectName(u"githubRepoSearchBtn")

        self.githubSettingsLayout.addWidget(self.githubRepoSearchBtn)

        self.githubEmailEdit = QLineEdit(self.githubSettingsSection)
        self.githubEmailEdit.setObjectName(u"githubEmailEdit")

        self.githubSettingsLayout.addWidget(self.githubEmailEdit)

        self.githubEmailSearchBtn = QPushButton(self.githubSettingsSection)
        self.githubEmailSearchBtn.setObjectName(u"githubEmailSearchBtn")

        self.githubSettingsLayout.addWidget(self.githubEmailSearchBtn)

        self.githubCommitEdit = QLineEdit(self.githubSettingsSection)
        self.githubCommitEdit.setObjectName(u"githubCommitEdit")

        self.githubSettingsLayout.addWidget(self.githubCommitEdit)

        self.githubCommitSearchBtn = QPushButton(self.githubSettingsSection)
        self.githubCommitSearchBtn.setObjectName(u"githubCommitSearchBtn")

        self.githubSettingsLayout.addWidget(self.githubCommitSearchBtn)

        self.githubSecretEdit = QLineEdit(self.githubSettingsSection)
        self.githubSecretEdit.setObjectName(u"githubSecretEdit")

        self.githubSettingsLayout.addWidget(self.githubSecretEdit)

        self.githubSecretSearchBtn = QPushButton(self.githubSettingsSection)
        self.githubSecretSearchBtn.setObjectName(u"githubSecretSearchBtn")

        self.githubSettingsLayout.addWidget(self.githubSecretSearchBtn)

        self.githubDorkGroup = QGroupBox(self.githubSettingsSection)
        self.githubDorkGroup.setObjectName(u"githubDorkGroup")
        self.githubDorkLayout = QVBoxLayout(self.githubDorkGroup)
        self.githubDorkLayout.setSpacing(8)
        self.githubDorkLayout.setObjectName(u"githubDorkLayout")
        self.githubDorkLayout.setContentsMargins(0, 0, 0, 0)
        self.githubDorkEdit = QLineEdit(self.githubDorkGroup)
        self.githubDorkEdit.setObjectName(u"githubDorkEdit")

        self.githubDorkLayout.addWidget(self.githubDorkEdit)

        self.githubDorkTypeLayout = QHBoxLayout()
        self.githubDorkTypeLayout.setSpacing(8)
        self.githubDorkTypeLayout.setObjectName(u"githubDorkTypeLayout")
        self.githubDorkTypeLayout.setContentsMargins(0, 0, 0, 0)
        self.githubDorkCodeCheck = QCheckBox(self.githubDorkGroup)
        self.githubDorkCodeCheck.setObjectName(u"githubDorkCodeCheck")
        self.githubDorkCodeCheck.setChecked(True)

        self.githubDorkTypeLayout.addWidget(self.githubDorkCodeCheck)

        self.githubDorkCommitsCheck = QCheckBox(self.githubDorkGroup)
        self.githubDorkCommitsCheck.setObjectName(u"githubDorkCommitsCheck")

        self.githubDorkTypeLayout.addWidget(self.githubDorkCommitsCheck)

        self.githubDorkIssuesCheck = QCheckBox(self.githubDorkGroup)
        self.githubDorkIssuesCheck.setObjectName(u"githubDorkIssuesCheck")

        self.githubDorkTypeLayout.addWidget(self.githubDorkIssuesCheck)

        self.githubDorkReposCheck = QCheckBox(self.githubDorkGroup)
        self.githubDorkReposCheck.setObjectName(u"githubDorkReposCheck")

        self.githubDorkTypeLayout.addWidget(self.githubDorkReposCheck)

        self.githubDorkUsersCheck = QCheckBox(self.githubDorkGroup)
        self.githubDorkUsersCheck.setObjectName(u"githubDorkUsersCheck")

        self.githubDorkTypeLayout.addWidget(self.githubDorkUsersCheck)


        self.githubDorkLayout.addLayout(self.githubDorkTypeLayout)

        self.githubDorkSearchBtn = QPushButton(self.githubDorkGroup)
        self.githubDorkSearchBtn.setObjectName(u"githubDorkSearchBtn")

        self.githubDorkLayout.addWidget(self.githubDorkSearchBtn)


        self.githubSettingsLayout.addWidget(self.githubDorkGroup)

        self.githubVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.githubSettingsLayout.addItem(self.githubVerticalSpacer)

        self.githubProgress = QProgressBar(self.githubSettingsSection)
        self.githubProgress.setObjectName(u"githubProgress")
        self.githubProgress.setValue(0)

        self.githubSettingsLayout.addWidget(self.githubProgress)

        self.githubSplitter.addWidget(self.githubSettingsSection)
        self.githubDebugSection = QWidget(self.githubSplitter)
        self.githubDebugSection.setObjectName(u"githubDebugSection")
        self.githubDebugLayout = QVBoxLayout(self.githubDebugSection)
        self.githubDebugLayout.setSpacing(8)
        self.githubDebugLayout.setObjectName(u"githubDebugLayout")
        self.githubDebugLayout.setContentsMargins(12, 12, 12, 12)
        self.githubDebug = QPlainTextEdit(self.githubDebugSection)
        self.githubDebug.setObjectName(u"githubDebug")
        self.githubDebug.setReadOnly(True)

        self.githubDebugLayout.addWidget(self.githubDebug)

        self.githubSplitter.addWidget(self.githubDebugSection)

        self.githubHorizontalLayout.addWidget(self.githubSplitter)

        self.mainStackedWidget.addTab(self.githubTab, "")
        self.macAddrTab = QWidget()
        self.macAddrTab.setObjectName(u"macAddrTab")
        self.gridLayout_9 = QGridLayout(self.macAddrTab)
        self.gridLayout_9.setSpacing(8)
        self.gridLayout_9.setObjectName(u"gridLayout_9")
        self.gridLayout_9.setContentsMargins(12, 12, 12, 12)
        self.checkMacAddrButton = QPushButton(self.macAddrTab)
        self.checkMacAddrButton.setObjectName(u"checkMacAddrButton")
        self.checkMacAddrButton.setMinimumSize(QSize(150, 0))

        self.gridLayout_9.addWidget(self.checkMacAddrButton, 0, 2, 1, 1)

        self.macAddrEdit = QLineEdit(self.macAddrTab)
        self.macAddrEdit.setObjectName(u"macAddrEdit")

        self.gridLayout_9.addWidget(self.macAddrEdit, 0, 0, 1, 1)

        self.macSplitter = QSplitter(self.macAddrTab)
        self.macSplitter.setObjectName(u"macSplitter")
        self.macSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.macAddrLocationDebug = QPlainTextEdit(self.macSplitter)
        self.macAddrLocationDebug.setObjectName(u"macAddrLocationDebug")
        self.macSplitter.addWidget(self.macAddrLocationDebug)
        self.macLocationMapView = QWebEngineView(self.macSplitter)
        self.macLocationMapView.setObjectName(u"macLocationMapView")
        self.macLocationMapView.setMinimumSize(QSize(300, 0))
        self.macLocationMapView.setVisible(False)
        self.macLocationMapView.setStyleSheet(u"border-radius: 15px;")
        self.macLocationMapView.setUrl(QUrl(u"about:blank"))
        self.macSplitter.addWidget(self.macLocationMapView)

        self.gridLayout_9.addWidget(self.macSplitter, 1, 0, 1, 3)

        self.mainStackedWidget.addTab(self.macAddrTab, "")
        self.wifiTab = QWidget()
        self.wifiTab.setObjectName(u"wifiTab")
        self.wifiGridLayout = QGridLayout(self.wifiTab)
        self.wifiGridLayout.setSpacing(8)
        self.wifiGridLayout.setObjectName(u"wifiGridLayout")
        self.wifiGridLayout.setContentsMargins(12, 12, 12, 12)
        self.wifiCityEdit = QLineEdit(self.wifiTab)
        self.wifiCityEdit.setObjectName(u"wifiCityEdit")

        self.wifiGridLayout.addWidget(self.wifiCityEdit, 0, 1, 1, 1)

        self.wifiSearchButton = QPushButton(self.wifiTab)
        self.wifiSearchButton.setObjectName(u"wifiSearchButton")
        self.wifiSearchButton.setMinimumSize(QSize(150, 0))

        self.wifiGridLayout.addWidget(self.wifiSearchButton, 0, 2, 1, 1)

        self.wifiOpenOnlyCheckBox = QCheckBox(self.wifiTab)
        self.wifiOpenOnlyCheckBox.setObjectName(u"wifiOpenOnlyCheckBox")
        self.wifiOpenOnlyCheckBox.setMaximumSize(QSize(200, 16777215))

        self.wifiGridLayout.addWidget(self.wifiOpenOnlyCheckBox, 0, 0, 1, 1)

        self.wifiSplitter = QSplitter(self.wifiTab)
        self.wifiSplitter.setObjectName(u"wifiSplitter")
        self.wifiSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.wifiDebug = QPlainTextEdit(self.wifiSplitter)
        self.wifiDebug.setObjectName(u"wifiDebug")
        self.wifiDebug.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.wifiDebug.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.wifiSplitter.addWidget(self.wifiDebug)
        self.wifiMapView = QWebEngineView(self.wifiSplitter)
        self.wifiMapView.setObjectName(u"wifiMapView")
        self.wifiMapView.setMinimumSize(QSize(300, 0))
        self.wifiMapView.setVisible(False)
        self.wifiMapView.setStyleSheet(u"border-radius: 15px;")
        self.wifiMapView.setUrl(QUrl(u"about:blank"))
        self.wifiSplitter.addWidget(self.wifiMapView)

        self.wifiGridLayout.addWidget(self.wifiSplitter, 2, 0, 1, 4)

        self.mainStackedWidget.addTab(self.wifiTab, "")
        self.openCamerasTab = QWidget()
        self.openCamerasTab.setObjectName(u"openCamerasTab")
        self.cameraInventoryGridLayout = QGridLayout(self.openCamerasTab)
        self.cameraInventoryGridLayout.setSpacing(8)
        self.cameraInventoryGridLayout.setObjectName(u"cameraInventoryGridLayout")
        self.cameraInventoryGridLayout.setContentsMargins(12, 12, 12, 12)
        self.cameraLoadButton = QPushButton(self.openCamerasTab)
        self.cameraLoadButton.setObjectName(u"cameraLoadButton")
        self.cameraLoadButton.setMinimumSize(QSize(170, 0))

        self.cameraInventoryGridLayout.addWidget(self.cameraLoadButton, 0, 2, 1, 1)

        self.cameraInventorySplitter = QSplitter(self.openCamerasTab)
        self.cameraInventorySplitter.setObjectName(u"cameraInventorySplitter")
        self.cameraInventorySplitter.setOrientation(Qt.Orientation.Horizontal)
        self.cameraInfoText = QPlainTextEdit(self.cameraInventorySplitter)
        self.cameraInfoText.setObjectName(u"cameraInfoText")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.cameraInfoText.sizePolicy().hasHeightForWidth())
        self.cameraInfoText.setSizePolicy(sizePolicy)
        self.cameraInfoText.setMinimumSize(QSize(260, 0))
        self.cameraInventorySplitter.addWidget(self.cameraInfoText)
        self.cameraMapView = QWebEngineView(self.cameraInventorySplitter)
        self.cameraMapView.setObjectName(u"cameraMapView")
        self.cameraMapView.setMinimumSize(QSize(300, 0))
        self.cameraMapView.setStyleSheet(u"border-radius: 15px;")
        self.cameraMapView.setUrl(QUrl(u"about:blank"))
        self.cameraInventorySplitter.addWidget(self.cameraMapView)

        self.cameraInventoryGridLayout.addWidget(self.cameraInventorySplitter, 2, 0, 1, 3)

        self.cameraStatusLabel = QLabel(self.openCamerasTab)
        self.cameraStatusLabel.setObjectName(u"cameraStatusLabel")
        self.cameraStatusLabel.setMaximumSize(QSize(16777215, 40))
        self.cameraStatusLabel.setWordWrap(True)

        self.cameraInventoryGridLayout.addWidget(self.cameraStatusLabel, 3, 0, 1, 3)

        self.cameraFilterEdit = QLineEdit(self.openCamerasTab)
        self.cameraFilterEdit.setObjectName(u"cameraFilterEdit")

        self.cameraInventoryGridLayout.addWidget(self.cameraFilterEdit, 0, 0, 1, 2)

        self.mainStackedWidget.addTab(self.openCamerasTab, "")
        self.blockchainTab = QWidget()
        self.blockchainTab.setObjectName(u"blockchainTab")
        self.bcHorizontalLayout = QHBoxLayout(self.blockchainTab)
        self.bcHorizontalLayout.setSpacing(8)
        self.bcHorizontalLayout.setObjectName(u"bcHorizontalLayout")
        self.bcHorizontalLayout.setContentsMargins(12, 12, 12, 12)
        self.bcSplitter = QSplitter(self.blockchainTab)
        self.bcSplitter.setObjectName(u"bcSplitter")
        self.bcSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.bcSettingsSection = QWidget(self.bcSplitter)
        self.bcSettingsSection.setObjectName(u"bcSettingsSection")
        self.bcSettingsLayout = QVBoxLayout(self.bcSettingsSection)
        self.bcSettingsLayout.setSpacing(8)
        self.bcSettingsLayout.setObjectName(u"bcSettingsLayout")
        self.bcSettingsLayout.setContentsMargins(0, 0, 0, 0)
        self.bcNetworkCombo = QComboBox(self.bcSettingsSection)
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.addItem("")
        self.bcNetworkCombo.setObjectName(u"bcNetworkCombo")

        self.bcSettingsLayout.addWidget(self.bcNetworkCombo)

        self.bcCoinCombo = QComboBox(self.bcSettingsSection)
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.addItem("")
        self.bcCoinCombo.setObjectName(u"bcCoinCombo")

        self.bcSettingsLayout.addWidget(self.bcCoinCombo)

        self.bcDateEdit = QLineEdit(self.bcSettingsSection)
        self.bcDateEdit.setObjectName(u"bcDateEdit")

        self.bcSettingsLayout.addWidget(self.bcDateEdit)

        self.bcTimeEdit = QLineEdit(self.bcSettingsSection)
        self.bcTimeEdit.setObjectName(u"bcTimeEdit")

        self.bcSettingsLayout.addWidget(self.bcTimeEdit)

        self.bcTimeRangeCombo = QComboBox(self.bcSettingsSection)
        self.bcTimeRangeCombo.addItem("")
        self.bcTimeRangeCombo.addItem("")
        self.bcTimeRangeCombo.addItem("")
        self.bcTimeRangeCombo.addItem("")
        self.bcTimeRangeCombo.addItem("")
        self.bcTimeRangeCombo.setObjectName(u"bcTimeRangeCombo")

        self.bcSettingsLayout.addWidget(self.bcTimeRangeCombo)

        self.bcAmountEdit = QLineEdit(self.bcSettingsSection)
        self.bcAmountEdit.setObjectName(u"bcAmountEdit")

        self.bcSettingsLayout.addWidget(self.bcAmountEdit)

        self.bcToleranceSpin = QDoubleSpinBox(self.bcSettingsSection)
        self.bcToleranceSpin.setObjectName(u"bcToleranceSpin")
        self.bcToleranceSpin.setDecimals(2)
        self.bcToleranceSpin.setMaximum(1.000000000000000)
        self.bcToleranceSpin.setSingleStep(0.010000000000000)
        self.bcToleranceSpin.setValue(0.010000000000000)

        self.bcSettingsLayout.addWidget(self.bcToleranceSpin)

        self.bcMemoEdit = QLineEdit(self.bcSettingsSection)
        self.bcMemoEdit.setObjectName(u"bcMemoEdit")

        self.bcSettingsLayout.addWidget(self.bcMemoEdit)

        self.bcSearchButton = QPushButton(self.bcSettingsSection)
        self.bcSearchButton.setObjectName(u"bcSearchButton")

        self.bcSettingsLayout.addWidget(self.bcSearchButton)

        self.bcVerticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.bcSettingsLayout.addItem(self.bcVerticalSpacer)

        self.bcProgressBar = QProgressBar(self.bcSettingsSection)
        self.bcProgressBar.setObjectName(u"bcProgressBar")
        self.bcProgressBar.setValue(0)

        self.bcSettingsLayout.addWidget(self.bcProgressBar)

        self.bcSplitter.addWidget(self.bcSettingsSection)
        self.bcDebugSection = QWidget(self.bcSplitter)
        self.bcDebugSection.setObjectName(u"bcDebugSection")
        self.bcDebugLayout = QVBoxLayout(self.bcDebugSection)
        self.bcDebugLayout.setSpacing(8)
        self.bcDebugLayout.setObjectName(u"bcDebugLayout")
        self.bcDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.bcDebug = QPlainTextEdit(self.bcDebugSection)
        self.bcDebug.setObjectName(u"bcDebug")
        self.bcDebug.setReadOnly(True)

        self.bcDebugLayout.addWidget(self.bcDebug)

        self.bcSplitter.addWidget(self.bcDebugSection)

        self.bcHorizontalLayout.addWidget(self.bcSplitter)

        self.mainStackedWidget.addTab(self.blockchainTab, "")
        self.steganographyTab = QWidget()
        self.steganographyTab.setObjectName(u"steganographyTab")
        self.steganographyLayout = QHBoxLayout(self.steganographyTab)
        self.steganographyLayout.setSpacing(8)
        self.steganographyLayout.setObjectName(u"steganographyLayout")
        self.steganographyLayout.setContentsMargins(12, 12, 12, 12)
        self.steganographySplitter = QSplitter(self.steganographyTab)
        self.steganographySplitter.setObjectName(u"steganographySplitter")
        self.steganographySplitter.setOrientation(Qt.Orientation.Horizontal)
        self.steganoFileDrop = DropWidget(self.steganographySplitter)
        self.steganoFileDrop.setObjectName(u"steganoFileDrop")
        self.verticalLayout_2 = QVBoxLayout(self.steganoFileDrop)
        self.verticalLayout_2.setSpacing(8)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.verticalLayout_2.setContentsMargins(0, 0, 0, 0)
        self.label_8 = QLabel(self.steganoFileDrop)
        self.label_8.setObjectName(u"label_8")
        self.label_8.setMinimumSize(QSize(200, 0))
        font1 = QFont()
        font1.setPointSize(30)
        self.label_8.setFont(font1)
        self.label_8.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.label_8)

        self.steganographySplitter.addWidget(self.steganoFileDrop)
        self.steganoDebugContainer = QWidget(self.steganographySplitter)
        self.steganoDebugContainer.setObjectName(u"steganoDebugContainer")
        self.steganoDebugLayout = QGridLayout(self.steganoDebugContainer)
        self.steganoDebugLayout.setSpacing(8)
        self.steganoDebugLayout.setObjectName(u"steganoDebugLayout")
        self.steganoDebugLayout.setContentsMargins(0, 0, 0, 0)
        self.LSBDebug = QPlainTextEdit(self.steganoDebugContainer)
        self.LSBDebug.setObjectName(u"LSBDebug")

        self.steganoDebugLayout.addWidget(self.LSBDebug, 0, 0, 1, 1)

        self.spectralAnalysisDebug = QPlainTextEdit(self.steganoDebugContainer)
        self.spectralAnalysisDebug.setObjectName(u"spectralAnalysisDebug")

        self.steganoDebugLayout.addWidget(self.spectralAnalysisDebug, 0, 1, 1, 1)

        self.EOIDebug = QPlainTextEdit(self.steganoDebugContainer)
        self.EOIDebug.setObjectName(u"EOIDebug")

        self.steganoDebugLayout.addWidget(self.EOIDebug, 0, 2, 1, 1)

        self.tailDataDetectionDebug = QPlainTextEdit(self.steganoDebugContainer)
        self.tailDataDetectionDebug.setObjectName(u"tailDataDetectionDebug")

        self.steganoDebugLayout.addWidget(self.tailDataDetectionDebug, 1, 0, 1, 2)

        self.elaDebug = QPlainTextEdit(self.steganoDebugContainer)
        self.elaDebug.setObjectName(u"elaDebug")

        self.steganoDebugLayout.addWidget(self.elaDebug, 1, 2, 1, 1)

        self.steganographySplitter.addWidget(self.steganoDebugContainer)

        self.steganographyLayout.addWidget(self.steganographySplitter)

        self.mainStackedWidget.addTab(self.steganographyTab, "")
        self.metadataTab = QWidget()
        self.metadataTab.setObjectName(u"metadataTab")
        self.gridLayout_7 = QGridLayout(self.metadataTab)
        self.gridLayout_7.setSpacing(8)
        self.gridLayout_7.setObjectName(u"gridLayout_7")
        self.gridLayout_7.setContentsMargins(12, 12, 12, 12)
        self.metadataDebug = QPlainTextEdit(self.metadataTab)
        self.metadataDebug.setObjectName(u"metadataDebug")

        self.gridLayout_7.addWidget(self.metadataDebug, 1, 1, 3, 1)

        self.stringsFileDebug = QPlainTextEdit(self.metadataTab)
        self.stringsFileDebug.setObjectName(u"stringsFileDebug")

        self.gridLayout_7.addWidget(self.stringsFileDebug, 1, 3, 3, 1)

        self.fileVirustotalCheck = QCheckBox(self.metadataTab)
        self.fileVirustotalCheck.setObjectName(u"fileVirustotalCheck")
        self.fileVirustotalCheck.setChecked(True)

        self.gridLayout_7.addWidget(self.fileVirustotalCheck, 0, 2, 1, 1)

        self.virustotalFileDebug = QPlainTextEdit(self.metadataTab)
        self.virustotalFileDebug.setObjectName(u"virustotalFileDebug")

        self.gridLayout_7.addWidget(self.virustotalFileDebug, 1, 2, 3, 1)

        self.fileMetadataCheck = QCheckBox(self.metadataTab)
        self.fileMetadataCheck.setObjectName(u"fileMetadataCheck")
        self.fileMetadataCheck.setChecked(True)

        self.gridLayout_7.addWidget(self.fileMetadataCheck, 0, 1, 1, 1)

        self.getMetadataButton = QPushButton(self.metadataTab)
        self.getMetadataButton.setObjectName(u"getMetadataButton")
        self.getMetadataButton.setMaximumSize(QSize(400, 16777215))

        self.gridLayout_7.addWidget(self.getMetadataButton, 2, 0, 1, 1)

        self.fileStringsCheck = QCheckBox(self.metadataTab)
        self.fileStringsCheck.setObjectName(u"fileStringsCheck")
        self.fileStringsCheck.setChecked(True)

        self.gridLayout_7.addWidget(self.fileStringsCheck, 0, 3, 1, 1)

        self.metadataFileDropWidget = DropWidget(self.metadataTab)
        self.metadataFileDropWidget.setObjectName(u"metadataFileDropWidget")
        self.metadataFileDropWidget.setMinimumSize(QSize(300, 0))
        self.metadataFileDropWidget.setMaximumSize(QSize(300, 16777215))
        self.verticalLayout = QVBoxLayout(self.metadataFileDropWidget)
        self.verticalLayout.setSpacing(8)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)
        self.metadataStatusLabel = QLabel(self.metadataFileDropWidget)
        self.metadataStatusLabel.setObjectName(u"metadataStatusLabel")
        font2 = QFont()
        font2.setPointSize(30)
        font2.setBold(True)
        font2.setItalic(True)
        self.metadataStatusLabel.setFont(font2)
        self.metadataStatusLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.metadataStatusLabel.setWordWrap(True)

        self.verticalLayout.addWidget(self.metadataStatusLabel)


        self.gridLayout_7.addWidget(self.metadataFileDropWidget, 0, 0, 2, 1)

        self.cleanMetadataButton = QPushButton(self.metadataTab)
        self.cleanMetadataButton.setObjectName(u"cleanMetadataButton")

        self.gridLayout_7.addWidget(self.cleanMetadataButton, 3, 0, 1, 1)

        self.metadataMapView = QWebEngineView(self.metadataTab)
        self.metadataMapView.setObjectName(u"metadataMapView")
        self.metadataMapView.setMinimumSize(QSize(400, 0))
        self.metadataMapView.setMaximumSize(QSize(400, 16777215))
        self.metadataMapView.setVisible(False)
        self.metadataMapView.setStyleSheet(u"")
        self.metadataMapView.setUrl(QUrl(u"about:blank"))

        self.gridLayout_7.addWidget(self.metadataMapView, 0, 4, 4, 1)

        self.mainStackedWidget.addTab(self.metadataTab, "")
        self.downloaderTab = QWidget()
        self.downloaderTab.setObjectName(u"downloaderTab")
        self.gridLayout_11 = QGridLayout(self.downloaderTab)
        self.gridLayout_11.setSpacing(8)
        self.gridLayout_11.setObjectName(u"gridLayout_11")
        self.gridLayout_11.setContentsMargins(12, 12, 12, 12)
        self.linkToDownloadEdit = QLineEdit(self.downloaderTab)
        self.linkToDownloadEdit.setObjectName(u"linkToDownloadEdit")

        self.gridLayout_11.addWidget(self.linkToDownloadEdit, 0, 0, 1, 2)

        self.downloadFileDebug = QPlainTextEdit(self.downloaderTab)
        self.downloadFileDebug.setObjectName(u"downloadFileDebug")

        self.gridLayout_11.addWidget(self.downloadFileDebug, 3, 0, 1, 2)

        self.downloadFromLinkProgress = QProgressBar(self.downloaderTab)
        self.downloadFromLinkProgress.setObjectName(u"downloadFromLinkProgress")
        self.downloadFromLinkProgress.setValue(24)

        self.gridLayout_11.addWidget(self.downloadFromLinkProgress, 5, 0, 1, 2)

        self.useProxyToDownloadCheck = QCheckBox(self.downloaderTab)
        self.useProxyToDownloadCheck.setObjectName(u"useProxyToDownloadCheck")

        self.gridLayout_11.addWidget(self.useProxyToDownloadCheck, 1, 0, 1, 2)

        self.downloadFromLinkButton = QPushButton(self.downloaderTab)
        self.downloadFromLinkButton.setObjectName(u"downloadFromLinkButton")

        self.gridLayout_11.addWidget(self.downloadFromLinkButton, 2, 0, 1, 1)

        self.label_10 = QLabel(self.downloaderTab)
        self.label_10.setObjectName(u"label_10")

        self.gridLayout_11.addWidget(self.label_10, 4, 0, 1, 2)

        self.openDownloadedFileButton = QPushButton(self.downloaderTab)
        self.openDownloadedFileButton.setObjectName(u"openDownloadedFileButton")

        self.gridLayout_11.addWidget(self.openDownloadedFileButton, 2, 1, 1, 1)

        self.mainStackedWidget.addTab(self.downloaderTab, "")
        self.reportTab = QWidget()
        self.reportTab.setObjectName(u"reportTab")
        self.gridLayout_6 = QGridLayout(self.reportTab)
        self.gridLayout_6.setSpacing(8)
        self.gridLayout_6.setObjectName(u"gridLayout_6")
        self.gridLayout_6.setContentsMargins(12, 12, 12, 12)
        self.aiReportLangEdit = QLineEdit(self.reportTab)
        self.aiReportLangEdit.setObjectName(u"aiReportLangEdit")

        self.gridLayout_6.addWidget(self.aiReportLangEdit, 1, 0, 1, 1)

        self.ollamaModelsSelector = QComboBox(self.reportTab)
        self.ollamaModelsSelector.setObjectName(u"ollamaModelsSelector")
        self.ollamaModelsSelector.setMinimumSize(QSize(150, 0))

        self.gridLayout_6.addWidget(self.ollamaModelsSelector, 1, 1, 1, 1)

        self.updateOllamaListButton = QPushButton(self.reportTab)
        self.updateOllamaListButton.setObjectName(u"updateOllamaListButton")
        self.updateOllamaListButton.setMinimumSize(QSize(150, 0))

        self.gridLayout_6.addWidget(self.updateOllamaListButton, 1, 2, 1, 1)

        self.aiReportDebug = QPlainTextEdit(self.reportTab)
        self.aiReportDebug.setObjectName(u"aiReportDebug")

        self.gridLayout_6.addWidget(self.aiReportDebug, 0, 0, 1, 3)

        self.generateReportButton = QPushButton(self.reportTab)
        self.generateReportButton.setObjectName(u"generateReportButton")

        self.gridLayout_6.addWidget(self.generateReportButton, 2, 0, 1, 3)

        self.saveReportButton = QPushButton(self.reportTab)
        self.saveReportButton.setObjectName(u"saveReportButton")

        self.gridLayout_6.addWidget(self.saveReportButton, 3, 0, 1, 3)

        self.mainStackedWidget.addTab(self.reportTab, "")
        self.settingsTab = QWidget()
        self.settingsTab.setObjectName(u"settingsTab")
        self.settingsTabOuterLayout = QVBoxLayout(self.settingsTab)
        self.settingsTabOuterLayout.setSpacing(8)
        self.settingsTabOuterLayout.setObjectName(u"settingsTabOuterLayout")
        self.settingsTabOuterLayout.setContentsMargins(12, 12, 12, 12)
        self.settingsTabWidget = QTabWidget(self.settingsTab)
        self.settingsTabWidget.setObjectName(u"settingsTabWidget")
        self.apiKeysTab = QWidget()
        self.apiKeysTab.setObjectName(u"apiKeysTab")
        self.apiKeysTabLayout = QVBoxLayout(self.apiKeysTab)
        self.apiKeysTabLayout.setSpacing(8)
        self.apiKeysTabLayout.setObjectName(u"apiKeysTabLayout")
        self.apiKeysTabLayout.setContentsMargins(0, 0, 0, 0)
        self.apiKeysScrollArea = QScrollArea(self.apiKeysTab)
        self.apiKeysScrollArea.setObjectName(u"apiKeysScrollArea")
        self.apiKeysScrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.apiKeysScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.apiKeysScrollArea.setWidgetResizable(True)
        self.apiKeysScrollContainer = QWidget()
        self.apiKeysScrollContainer.setObjectName(u"apiKeysScrollContainer")
        self.apiKeysScrollContainerLayout = QGridLayout(self.apiKeysScrollContainer)
        self.apiKeysScrollContainerLayout.setSpacing(8)
        self.apiKeysScrollContainerLayout.setObjectName(u"apiKeysScrollContainerLayout")
        self.apiKeysScrollContainerLayout.setContentsMargins(16, 8, 16, 8)
        self.googleSafeApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.googleSafeApiKeyEdit.setObjectName(u"googleSafeApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.googleSafeApiKeyEdit, 6, 2, 1, 1)

        self.githubTokenEdit = QLineEdit(self.apiKeysScrollContainer)
        self.githubTokenEdit.setObjectName(u"githubTokenEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.githubTokenEdit, 8, 2, 1, 1)

        self.ipinfoApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.ipinfoApiKeyEdit.setObjectName(u"ipinfoApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.ipinfoApiKeyEdit, 7, 2, 1, 1)

        self.whoisfreaksApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.whoisfreaksApiKeyEdit.setObjectName(u"whoisfreaksApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.whoisfreaksApiKeyEdit, 19, 2, 1, 1)

        self.label_numverifyApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_numverifyApiKeyEdit.setObjectName(u"label_numverifyApiKeyEdit")
        self.label_numverifyApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_numverifyApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_numverifyApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_numverifyApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_numverifyApiKeyEdit, 10, 1, 1, 1)

        self.label_tonapiApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_tonapiApiKeyEdit.setObjectName(u"label_tonapiApiKeyEdit")
        self.label_tonapiApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_tonapiApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_tonapiApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_tonapiApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_tonapiApiKeyEdit, 15, 1, 1, 1)

        self.label_bscscanApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_bscscanApiKeyEdit.setObjectName(u"label_bscscanApiKeyEdit")
        self.label_bscscanApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_bscscanApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_bscscanApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_bscscanApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_bscscanApiKeyEdit, 14, 1, 1, 1)

        self.telegramApiHashEdit = QLineEdit(self.apiKeysScrollContainer)
        self.telegramApiHashEdit.setObjectName(u"telegramApiHashEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.telegramApiHashEdit, 1, 2, 1, 1)

        self.virustotalApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.virustotalApiKeyEdit.setObjectName(u"virustotalApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.virustotalApiKeyEdit, 5, 2, 1, 1)

        self.label_greynoiseApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_greynoiseApiKeyEdit.setObjectName(u"label_greynoiseApiKeyEdit")
        self.label_greynoiseApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_greynoiseApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_greynoiseApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_greynoiseApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_greynoiseApiKeyEdit, 18, 1, 1, 1)

        self.tonapiApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.tonapiApiKeyEdit.setObjectName(u"tonapiApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.tonapiApiKeyEdit, 15, 2, 1, 1)

        self.firmsMapKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.firmsMapKeyEdit.setObjectName(u"firmsMapKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.firmsMapKeyEdit, 25, 2, 1, 1)

        self.trongridApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.trongridApiKeyEdit.setObjectName(u"trongridApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.trongridApiKeyEdit, 12, 2, 1, 1)

        self.ipgeolocationApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.ipgeolocationApiKeyEdit.setObjectName(u"ipgeolocationApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.ipgeolocationApiKeyEdit, 20, 2, 1, 1)

        self.intelligentXApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.intelligentXApiKeyEdit.setObjectName(u"intelligentXApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.intelligentXApiKeyEdit, 3, 2, 1, 1)

        self.label_virustotalApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_virustotalApiKeyEdit.setObjectName(u"label_virustotalApiKeyEdit")
        self.label_virustotalApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_virustotalApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_virustotalApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_virustotalApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_virustotalApiKeyEdit, 5, 1, 1, 1)

        self.label_googleSafeApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_googleSafeApiKeyEdit.setObjectName(u"label_googleSafeApiKeyEdit")
        self.label_googleSafeApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_googleSafeApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_googleSafeApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_googleSafeApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_googleSafeApiKeyEdit, 6, 1, 1, 1)

        self.label_redditClientSecretEdit = QLabel(self.apiKeysScrollContainer)
        self.label_redditClientSecretEdit.setObjectName(u"label_redditClientSecretEdit")
        self.label_redditClientSecretEdit.setMinimumSize(QSize(320, 0))
        self.label_redditClientSecretEdit.setMaximumSize(QSize(320, 16777215))
        self.label_redditClientSecretEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_redditClientSecretEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_redditClientSecretEdit, 27, 1, 1, 1)

        self.abuseipdbApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.abuseipdbApiKeyEdit.setObjectName(u"abuseipdbApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.abuseipdbApiKeyEdit, 17, 2, 1, 1)

        self.horizontalSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.apiKeysScrollContainerLayout.addItem(self.horizontalSpacer, 0, 0, 1, 1)

        self.label_hibpApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_hibpApiKeyEdit.setObjectName(u"label_hibpApiKeyEdit")
        self.label_hibpApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_hibpApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_hibpApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_hibpApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_hibpApiKeyEdit, 4, 1, 1, 1)

        self.etherscanApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.etherscanApiKeyEdit.setObjectName(u"etherscanApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.etherscanApiKeyEdit, 13, 2, 1, 1)

        self.heliusApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.heliusApiKeyEdit.setObjectName(u"heliusApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.heliusApiKeyEdit, 16, 2, 1, 1)

        self.label_leakcheckApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_leakcheckApiKeyEdit.setObjectName(u"label_leakcheckApiKeyEdit")
        self.label_leakcheckApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_leakcheckApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_leakcheckApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_leakcheckApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_leakcheckApiKeyEdit, 22, 1, 1, 1)

        self.shodanApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.shodanApiKeyEdit.setObjectName(u"shodanApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.shodanApiKeyEdit, 9, 2, 1, 1)

        self.dehashedApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.dehashedApiKeyEdit.setObjectName(u"dehashedApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.dehashedApiKeyEdit, 24, 2, 1, 1)

        self.ip2locationioApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.ip2locationioApiKeyEdit.setObjectName(u"ip2locationioApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.ip2locationioApiKeyEdit, 21, 2, 1, 1)

        self.label_ip2locationioApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_ip2locationioApiKeyEdit.setObjectName(u"label_ip2locationioApiKeyEdit")
        self.label_ip2locationioApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_ip2locationioApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_ip2locationioApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_ip2locationioApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_ip2locationioApiKeyEdit, 21, 1, 1, 1)

        self.label_firmsMapKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_firmsMapKeyEdit.setObjectName(u"label_firmsMapKeyEdit")
        self.label_firmsMapKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_firmsMapKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_firmsMapKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_firmsMapKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_firmsMapKeyEdit, 25, 1, 1, 1)

        self.redditClientIdEdit = QLineEdit(self.apiKeysScrollContainer)
        self.redditClientIdEdit.setObjectName(u"redditClientIdEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.redditClientIdEdit, 26, 2, 1, 1)

        self.leakcheckApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.leakcheckApiKeyEdit.setObjectName(u"leakcheckApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.leakcheckApiKeyEdit, 22, 2, 1, 1)

        self.redditClientSecretEdit = QLineEdit(self.apiKeysScrollContainer)
        self.redditClientSecretEdit.setObjectName(u"redditClientSecretEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.redditClientSecretEdit, 27, 2, 1, 1)

        self.label_ipinfoApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_ipinfoApiKeyEdit.setObjectName(u"label_ipinfoApiKeyEdit")
        self.label_ipinfoApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_ipinfoApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_ipinfoApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_ipinfoApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_ipinfoApiKeyEdit, 7, 1, 1, 1)

        self.bscscanApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.bscscanApiKeyEdit.setObjectName(u"bscscanApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.bscscanApiKeyEdit, 14, 2, 1, 1)

        self.hibpApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.hibpApiKeyEdit.setObjectName(u"hibpApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.hibpApiKeyEdit, 4, 2, 1, 1)

        self.label_tgApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_tgApiKeyEdit.setObjectName(u"label_tgApiKeyEdit")
        self.label_tgApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_tgApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_tgApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_tgApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_tgApiKeyEdit, 0, 1, 1, 1)

        self.label_abuseipdbApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_abuseipdbApiKeyEdit.setObjectName(u"label_abuseipdbApiKeyEdit")
        self.label_abuseipdbApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_abuseipdbApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_abuseipdbApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_abuseipdbApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_abuseipdbApiKeyEdit, 17, 1, 1, 1)

        self.dehashedEmailEdit = QLineEdit(self.apiKeysScrollContainer)
        self.dehashedEmailEdit.setObjectName(u"dehashedEmailEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.dehashedEmailEdit, 23, 2, 1, 1)

        self.label_ipgeolocationApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_ipgeolocationApiKeyEdit.setObjectName(u"label_ipgeolocationApiKeyEdit")
        self.label_ipgeolocationApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_ipgeolocationApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_ipgeolocationApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_ipgeolocationApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_ipgeolocationApiKeyEdit, 20, 1, 1, 1)

        self.label_redditClientIdEdit = QLabel(self.apiKeysScrollContainer)
        self.label_redditClientIdEdit.setObjectName(u"label_redditClientIdEdit")
        self.label_redditClientIdEdit.setMinimumSize(QSize(320, 0))
        self.label_redditClientIdEdit.setMaximumSize(QSize(320, 16777215))
        self.label_redditClientIdEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_redditClientIdEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_redditClientIdEdit, 26, 1, 1, 1)

        self.abstractapiApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.abstractapiApiKeyEdit.setObjectName(u"abstractapiApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.abstractapiApiKeyEdit, 11, 2, 1, 1)

        self.label_githubTokenEdit = QLabel(self.apiKeysScrollContainer)
        self.label_githubTokenEdit.setObjectName(u"label_githubTokenEdit")
        self.label_githubTokenEdit.setMinimumSize(QSize(320, 0))
        self.label_githubTokenEdit.setMaximumSize(QSize(320, 16777215))
        self.label_githubTokenEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_githubTokenEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_githubTokenEdit, 8, 1, 1, 1)

        self.label_telegramApiHashEdit = QLabel(self.apiKeysScrollContainer)
        self.label_telegramApiHashEdit.setObjectName(u"label_telegramApiHashEdit")
        self.label_telegramApiHashEdit.setMinimumSize(QSize(320, 0))
        self.label_telegramApiHashEdit.setMaximumSize(QSize(320, 16777215))
        self.label_telegramApiHashEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_telegramApiHashEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_telegramApiHashEdit, 1, 1, 1, 1)

        self.numverifyApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.numverifyApiKeyEdit.setObjectName(u"numverifyApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.numverifyApiKeyEdit, 10, 2, 1, 1)

        self.label_intelligentXApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_intelligentXApiKeyEdit.setObjectName(u"label_intelligentXApiKeyEdit")
        self.label_intelligentXApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_intelligentXApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_intelligentXApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_intelligentXApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_intelligentXApiKeyEdit, 3, 1, 1, 1)

        self.label_etherscanApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_etherscanApiKeyEdit.setObjectName(u"label_etherscanApiKeyEdit")
        self.label_etherscanApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_etherscanApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_etherscanApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_etherscanApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_etherscanApiKeyEdit, 13, 1, 1, 1)

        self.label_telegramPhoneEdit = QLabel(self.apiKeysScrollContainer)
        self.label_telegramPhoneEdit.setObjectName(u"label_telegramPhoneEdit")
        self.label_telegramPhoneEdit.setMinimumSize(QSize(320, 0))
        self.label_telegramPhoneEdit.setMaximumSize(QSize(320, 16777215))
        self.label_telegramPhoneEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_telegramPhoneEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_telegramPhoneEdit, 2, 1, 1, 1)

        self.label_dehashedApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_dehashedApiKeyEdit.setObjectName(u"label_dehashedApiKeyEdit")
        self.label_dehashedApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_dehashedApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_dehashedApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_dehashedApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_dehashedApiKeyEdit, 24, 1, 1, 1)

        self.label_shodanApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_shodanApiKeyEdit.setObjectName(u"label_shodanApiKeyEdit")
        self.label_shodanApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_shodanApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_shodanApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_shodanApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_shodanApiKeyEdit, 9, 1, 1, 1)

        self.telegramPhoneEdit = QLineEdit(self.apiKeysScrollContainer)
        self.telegramPhoneEdit.setObjectName(u"telegramPhoneEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.telegramPhoneEdit, 2, 2, 1, 1)

        self.tgApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.tgApiKeyEdit.setObjectName(u"tgApiKeyEdit")
        self.tgApiKeyEdit.setMinimumSize(QSize(500, 0))

        self.apiKeysScrollContainerLayout.addWidget(self.tgApiKeyEdit, 0, 2, 1, 1)

        self.label_heliusApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_heliusApiKeyEdit.setObjectName(u"label_heliusApiKeyEdit")
        self.label_heliusApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_heliusApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_heliusApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_heliusApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_heliusApiKeyEdit, 16, 1, 1, 1)

        self.greynoiseApiKeyEdit = QLineEdit(self.apiKeysScrollContainer)
        self.greynoiseApiKeyEdit.setObjectName(u"greynoiseApiKeyEdit")

        self.apiKeysScrollContainerLayout.addWidget(self.greynoiseApiKeyEdit, 18, 2, 1, 1)

        self.label_abstractapiApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_abstractapiApiKeyEdit.setObjectName(u"label_abstractapiApiKeyEdit")
        self.label_abstractapiApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_abstractapiApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_abstractapiApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_abstractapiApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_abstractapiApiKeyEdit, 11, 1, 1, 1)

        self.label_whoisfreaksApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_whoisfreaksApiKeyEdit.setObjectName(u"label_whoisfreaksApiKeyEdit")
        self.label_whoisfreaksApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_whoisfreaksApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_whoisfreaksApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_whoisfreaksApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_whoisfreaksApiKeyEdit, 19, 1, 1, 1)

        self.label_dehashedEmailEdit = QLabel(self.apiKeysScrollContainer)
        self.label_dehashedEmailEdit.setObjectName(u"label_dehashedEmailEdit")
        self.label_dehashedEmailEdit.setMinimumSize(QSize(320, 0))
        self.label_dehashedEmailEdit.setMaximumSize(QSize(320, 16777215))
        self.label_dehashedEmailEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_dehashedEmailEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_dehashedEmailEdit, 23, 1, 1, 1)

        self.label_trongridApiKeyEdit = QLabel(self.apiKeysScrollContainer)
        self.label_trongridApiKeyEdit.setObjectName(u"label_trongridApiKeyEdit")
        self.label_trongridApiKeyEdit.setMinimumSize(QSize(320, 0))
        self.label_trongridApiKeyEdit.setMaximumSize(QSize(320, 16777215))
        self.label_trongridApiKeyEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_trongridApiKeyEdit.setWordWrap(True)

        self.apiKeysScrollContainerLayout.addWidget(self.label_trongridApiKeyEdit, 12, 1, 1, 1)

        self.horizontalSpacer_2 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.apiKeysScrollContainerLayout.addItem(self.horizontalSpacer_2, 1, 3, 1, 1)

        self.apiKeysScrollArea.setWidget(self.apiKeysScrollContainer)

        self.apiKeysTabLayout.addWidget(self.apiKeysScrollArea)

        self.settingsTabWidget.addTab(self.apiKeysTab, "")
        self.customDbTab = QWidget()
        self.customDbTab.setObjectName(u"customDbTab")
        self.gridLayout_14 = QGridLayout(self.customDbTab)
        self.gridLayout_14.setObjectName(u"gridLayout_14")
        self.horizontalSpacer_10 = QSpacerItem(171, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.gridLayout_14.addItem(self.horizontalSpacer_10, 0, 0, 1, 1)

        self.verticalSpacer_8 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.gridLayout_14.addItem(self.verticalSpacer_8, 1, 1, 1, 1)

        self.horizontalSpacer_11 = QSpacerItem(170, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.gridLayout_14.addItem(self.horizontalSpacer_11, 0, 4, 1, 1)

        self.customDbWigle = QLineEdit(self.customDbTab)
        self.customDbWigle.setObjectName(u"customDbWigle")
        self.customDbWigle.setMinimumSize(QSize(400, 0))

        self.gridLayout_14.addWidget(self.customDbWigle, 0, 2, 1, 1)

        self.label_11 = QLabel(self.customDbTab)
        self.label_11.setObjectName(u"label_11")

        self.gridLayout_14.addWidget(self.label_11, 0, 1, 1, 1)

        self.openWigleDbFileButton = QPushButton(self.customDbTab)
        self.openWigleDbFileButton.setObjectName(u"openWigleDbFileButton")
        self.openWigleDbFileButton.setMinimumSize(QSize(100, 0))

        self.gridLayout_14.addWidget(self.openWigleDbFileButton, 0, 3, 1, 1)

        self.settingsTabWidget.addTab(self.customDbTab, "")
        self.appearanceTab = QWidget()
        self.appearanceTab.setObjectName(u"appearanceTab")
        self.appearanceTabLayout = QVBoxLayout(self.appearanceTab)
        self.appearanceTabLayout.setSpacing(8)
        self.appearanceTabLayout.setObjectName(u"appearanceTabLayout")
        self.appearanceTabLayout.setContentsMargins(0, 0, 0, 0)
        self.appearanceScrollArea = QScrollArea(self.appearanceTab)
        self.appearanceScrollArea.setObjectName(u"appearanceScrollArea")
        self.appearanceScrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.appearanceScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.appearanceScrollArea.setWidgetResizable(True)
        self.appearanceScrollContainer = QWidget()
        self.appearanceScrollContainer.setObjectName(u"appearanceScrollContainer")
        self.appearanceScrollContainerLayout = QGridLayout(self.appearanceScrollContainer)
        self.appearanceScrollContainerLayout.setSpacing(8)
        self.appearanceScrollContainerLayout.setObjectName(u"appearanceScrollContainerLayout")
        self.appearanceScrollContainerLayout.setContentsMargins(16, 8, 16, 8)
        self.fontSizeSpinBox = QSpinBox(self.appearanceScrollContainer)
        self.fontSizeSpinBox.setObjectName(u"fontSizeSpinBox")
        self.fontSizeSpinBox.setMinimum(8)
        self.fontSizeSpinBox.setMaximum(24)
        self.fontSizeSpinBox.setValue(10)

        self.appearanceScrollContainerLayout.addWidget(self.fontSizeSpinBox, 3, 2, 1, 1)

        self.lightThemeCheck = QCheckBox(self.appearanceScrollContainer)
        self.lightThemeCheck.setObjectName(u"lightThemeCheck")
        self.lightThemeCheck.setMinimumSize(QSize(500, 0))

        self.appearanceScrollContainerLayout.addWidget(self.lightThemeCheck, 0, 1, 1, 2)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.appearanceScrollContainerLayout.addItem(self.verticalSpacer, 5, 1, 1, 1)

        self.horizontalSpacer_5 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.appearanceScrollContainerLayout.addItem(self.horizontalSpacer_5, 3, 3, 1, 1)

        self.fontSizeLabel = QLabel(self.appearanceScrollContainer)
        self.fontSizeLabel.setObjectName(u"fontSizeLabel")

        self.appearanceScrollContainerLayout.addWidget(self.fontSizeLabel, 3, 1, 1, 1)

        self.horizontalSpacer_4 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.appearanceScrollContainerLayout.addItem(self.horizontalSpacer_4, 5, 0, 1, 1)

        self.windowBlurCheck = QCheckBox(self.appearanceScrollContainer)
        self.windowBlurCheck.setObjectName(u"windowBlurCheck")

        self.appearanceScrollContainerLayout.addWidget(self.windowBlurCheck, 2, 1, 1, 1)

        self.appearanceScrollArea.setWidget(self.appearanceScrollContainer)

        self.appearanceTabLayout.addWidget(self.appearanceScrollArea)

        self.settingsTabWidget.addTab(self.appearanceTab, "")
        self.skyfallTab = QWidget()
        self.skyfallTab.setObjectName(u"skyfallTab")
        self.skyfallTabLayout = QVBoxLayout(self.skyfallTab)
        self.skyfallTabLayout.setSpacing(8)
        self.skyfallTabLayout.setObjectName(u"skyfallTabLayout")
        self.skyfallTabLayout.setContentsMargins(0, 0, 0, 0)
        self.skyfallScrollArea = QScrollArea(self.skyfallTab)
        self.skyfallScrollArea.setObjectName(u"skyfallScrollArea")
        self.skyfallScrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.skyfallScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.skyfallScrollArea.setWidgetResizable(True)
        self.skyfallScrollContainer = QWidget()
        self.skyfallScrollContainer.setObjectName(u"skyfallScrollContainer")
        self.skyfallScrollContainerLayout = QGridLayout(self.skyfallScrollContainer)
        self.skyfallScrollContainerLayout.setSpacing(8)
        self.skyfallScrollContainerLayout.setObjectName(u"skyfallScrollContainerLayout")
        self.skyfallScrollContainerLayout.setContentsMargins(16, 8, 16, 8)
        self.horizontalSpacer_6 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.skyfallScrollContainerLayout.addItem(self.horizontalSpacer_6, 0, 0, 1, 1)

        self.horizontalSpacer_7 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.skyfallScrollContainerLayout.addItem(self.horizontalSpacer_7, 0, 3, 1, 1)

        self.pathToStorageEdit = QLineEdit(self.skyfallScrollContainer)
        self.pathToStorageEdit.setObjectName(u"pathToStorageEdit")
        self.pathToStorageEdit.setMinimumSize(QSize(500, 0))

        self.skyfallScrollContainerLayout.addWidget(self.pathToStorageEdit, 0, 2, 1, 1)

        self.label_pathToStorageEdit = QLabel(self.skyfallScrollContainer)
        self.label_pathToStorageEdit.setObjectName(u"label_pathToStorageEdit")
        self.label_pathToStorageEdit.setMinimumSize(QSize(320, 0))
        self.label_pathToStorageEdit.setMaximumSize(QSize(320, 16777215))
        self.label_pathToStorageEdit.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.label_pathToStorageEdit.setWordWrap(True)

        self.skyfallScrollContainerLayout.addWidget(self.label_pathToStorageEdit, 0, 1, 1, 1)

        self.verticalSpacer_2 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.skyfallScrollContainerLayout.addItem(self.verticalSpacer_2, 1, 2, 1, 1)

        self.skyfallScrollArea.setWidget(self.skyfallScrollContainer)

        self.skyfallTabLayout.addWidget(self.skyfallScrollArea)

        self.settingsTabWidget.addTab(self.skyfallTab, "")
        self.mcpTab = QWidget()
        self.mcpTab.setObjectName(u"mcpTab")
        self.mcpTabLayout = QVBoxLayout(self.mcpTab)
        self.mcpTabLayout.setSpacing(8)
        self.mcpTabLayout.setObjectName(u"mcpTabLayout")
        self.mcpTabLayout.setContentsMargins(0, 0, 0, 0)
        self.mcpScrollArea = QScrollArea(self.mcpTab)
        self.mcpScrollArea.setObjectName(u"mcpScrollArea")
        self.mcpScrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.mcpScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mcpScrollArea.setWidgetResizable(True)
        self.mcpScrollContainer = QWidget()
        self.mcpScrollContainer.setObjectName(u"mcpScrollContainer")
        self.mcpScrollContainerLayout = QGridLayout(self.mcpScrollContainer)
        self.mcpScrollContainerLayout.setSpacing(8)
        self.mcpScrollContainerLayout.setObjectName(u"mcpScrollContainerLayout")
        self.mcpScrollContainerLayout.setContentsMargins(16, 8, 16, 8)
        self.verticalSpacer_7 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.mcpScrollContainerLayout.addItem(self.verticalSpacer_7, 3, 1, 1, 1)

        self.horizontalSpacer_8 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.mcpScrollContainerLayout.addItem(self.horizontalSpacer_8, 2, 0, 1, 1)

        self.mcpStatusLabel = QLabel(self.mcpScrollContainer)
        self.mcpStatusLabel.setObjectName(u"mcpStatusLabel")
        self.mcpStatusLabel.setMinimumSize(QSize(0, 30))
        self.mcpStatusLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.mcpScrollContainerLayout.addWidget(self.mcpStatusLabel, 0, 1, 1, 2)

        self.mcpAuthCheck = QCheckBox(self.mcpScrollContainer)
        self.mcpAuthCheck.setObjectName(u"mcpAuthCheck")
        self.mcpAuthCheck.setEnabled(False)
        self.mcpAuthCheck.setChecked(True)

        self.mcpScrollContainerLayout.addWidget(self.mcpAuthCheck, 1, 1, 1, 2)

        self.mcpToggleButton = QPushButton(self.mcpScrollContainer)
        self.mcpToggleButton.setObjectName(u"mcpToggleButton")
        self.mcpToggleButton.setMinimumSize(QSize(400, 0))

        self.mcpScrollContainerLayout.addWidget(self.mcpToggleButton, 2, 1, 1, 2)

        self.horizontalSpacer_9 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.mcpScrollContainerLayout.addItem(self.horizontalSpacer_9, 2, 3, 1, 1)

        self.mcpScrollArea.setWidget(self.mcpScrollContainer)

        self.mcpTabLayout.addWidget(self.mcpScrollArea)

        self.settingsTabWidget.addTab(self.mcpTab, "")

        self.settingsTabOuterLayout.addWidget(self.settingsTabWidget)

        self.settingsSaveLayout = QGridLayout()
        self.settingsSaveLayout.setSpacing(8)
        self.settingsSaveLayout.setObjectName(u"settingsSaveLayout")
        self.settingsSaveLayout.setContentsMargins(0, 0, 0, 0)
        self.pushButton = QPushButton(self.settingsTab)
        self.pushButton.setObjectName(u"pushButton")
        self.pushButton.setMaximumSize(QSize(300, 16777215))

        self.settingsSaveLayout.addWidget(self.pushButton, 0, 0, 1, 1)


        self.settingsTabOuterLayout.addLayout(self.settingsSaveLayout)

        self.mainStackedWidget.addTab(self.settingsTab, "")
        self.proxyTab = QWidget()
        self.proxyTab.setObjectName(u"proxyTab")
        self.verticalLayout_3 = QVBoxLayout(self.proxyTab)
        self.verticalLayout_3.setSpacing(8)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.verticalLayout_3.setContentsMargins(12, 12, 12, 12)
        self.horizontalLayout_2 = QHBoxLayout()
        self.horizontalLayout_2.setSpacing(8)
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.horizontalLayout_2.setContentsMargins(0, 0, 0, 0)
        self.proxyListEdit = QPlainTextEdit(self.proxyTab)
        self.proxyListEdit.setObjectName(u"proxyListEdit")

        self.horizontalLayout_2.addWidget(self.proxyListEdit)


        self.verticalLayout_3.addLayout(self.horizontalLayout_2)

        self.useSystemProxyCheck = QCheckBox(self.proxyTab)
        self.useSystemProxyCheck.setObjectName(u"useSystemProxyCheck")

        self.verticalLayout_3.addWidget(self.useSystemProxyCheck)

        self.saveProxiesButton = QPushButton(self.proxyTab)
        self.saveProxiesButton.setObjectName(u"saveProxiesButton")

        self.verticalLayout_3.addWidget(self.saveProxiesButton)

        self.mainStackedWidget.addTab(self.proxyTab, "")

        self.horizontalLayout_6.addWidget(self.mainStackedWidget)


        self.horizontalLayout_10.addLayout(self.horizontalLayout_6)

        MainWindow.setCentralWidget(self.centralwidget)
        self.menuBar = QMenuBar(MainWindow)
        self.menuBar.setObjectName(u"menuBar")
        self.menuFile = QMenu(self.menuBar)
        self.menuFile.setObjectName(u"menuFile")
        self.menuGraph = QMenu(self.menuBar)
        self.menuGraph.setObjectName(u"menuGraph")
        self.menuGraphLayout = QMenu(self.menuGraph)
        self.menuGraphLayout.setObjectName(u"menuGraphLayout")
        self.menuView = QMenu(self.menuBar)
        self.menuView.setObjectName(u"menuView")
        self.menuHelp = QMenu(self.menuBar)
        self.menuHelp.setObjectName(u"menuHelp")
        self.menu_SkyFall = QMenu(self.menuBar)
        self.menu_SkyFall.setObjectName(u"menu_SkyFall")
        MainWindow.setMenuBar(self.menuBar)

        self.menuBar.addAction(self.menu_SkyFall.menuAction())
        self.menuBar.addAction(self.menuFile.menuAction())
        self.menuBar.addAction(self.menuGraph.menuAction())
        self.menuBar.addAction(self.menuView.menuAction())
        self.menuBar.addAction(self.menuHelp.menuAction())
        self.menuFile.addAction(self.actionNew_case)
        self.menuFile.addAction(self.actionOpen_case)
        self.menuFile.addSeparator()
        self.menuFile.addAction(self.actionExit)
        self.menuGraph.addAction(self.actionExportGraph)
        self.menuGraph.addAction(self.actionImportGraph)
        self.menuGraph.addSeparator()
        self.menuGraph.addAction(self.actionClearGraph)
        self.menuGraph.addAction(self.actionFitGraph)
        self.menuGraph.addAction(self.menuGraphLayout.menuAction())
        self.menuGraph.addSeparator()
        self.menuGraph.addAction(self.actionExportGraphImage)
        self.menuGraphLayout.addAction(self.actionLayoutSpring)
        self.menuGraphLayout.addAction(self.actionLayoutKamadaKawai)
        self.menuGraphLayout.addAction(self.actionLayoutShell)
        self.menuGraphLayout.addAction(self.actionLayoutSpectral)
        self.menuGraphLayout.addAction(self.actionLayoutCircular)
        self.menuGraphLayout.addAction(self.actionLayoutHierarchical)
        self.menuGraphLayout.addAction(self.actionLayoutTelegram)
        self.menuView.addAction(self.actionToggleNavigation)
        self.menuHelp.addAction(self.actionAbout)
        self.menuHelp.addAction(self.actionOpenGitHub)

        self.retranslateUi(MainWindow)

        self.mainStackedWidget.setCurrentIndex(0)
        self.tabWidget_2.setCurrentIndex(0)
        self.tabWidget.setCurrentIndex(0)
        self.settingsTabWidget.setCurrentIndex(0)


        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"MainWindow", None))
        self.actionNew_case.setText(QCoreApplication.translate("MainWindow", u"New case", None))
        self.actionOpen_case.setText(QCoreApplication.translate("MainWindow", u"Open case", None))
        self.actionExit.setText(QCoreApplication.translate("MainWindow", u"Exit", None))
        self.actionAbout.setText(QCoreApplication.translate("MainWindow", u"About", None))
        self.actionOpenGitHub.setText(QCoreApplication.translate("MainWindow", u"Open GitHub", None))
        self.actionToggleNavigation.setText(QCoreApplication.translate("MainWindow", u"Toggle Navigation", None))
        self.actionExportGraph.setText(QCoreApplication.translate("MainWindow", u"Save Graph as JSON...", None))
        self.actionImportGraph.setText(QCoreApplication.translate("MainWindow", u"Import Graph...", None))
        self.actionClearGraph.setText(QCoreApplication.translate("MainWindow", u"Clear Graph", None))
        self.actionFitGraph.setText(QCoreApplication.translate("MainWindow", u"Fit View", None))
        self.actionExportGraphImage.setText(QCoreApplication.translate("MainWindow", u"Export Graph Image...", None))
        self.actionLayoutSpring.setText(QCoreApplication.translate("MainWindow", u"Force-directed (Spring)", None))
        self.actionLayoutKamadaKawai.setText(QCoreApplication.translate("MainWindow", u"Kamada-Kawai", None))
        self.actionLayoutShell.setText(QCoreApplication.translate("MainWindow", u"Shell (Circular)", None))
        self.actionLayoutSpectral.setText(QCoreApplication.translate("MainWindow", u"Spectral", None))
        self.actionLayoutCircular.setText(QCoreApplication.translate("MainWindow", u"Circular", None))
        self.actionLayoutHierarchical.setText(QCoreApplication.translate("MainWindow", u"Hierarchical (Top-Down)", None))
        self.actionLayoutTelegram.setText(QCoreApplication.translate("MainWindow", u"Telegram Hub-and-Cluster", None))
        self.winTitle.setText(QCoreApplication.translate("MainWindow", u"SkyFall", None))
        self.sourceCodeLinkLabel.setText(QCoreApplication.translate("MainWindow", u"Source Code By Nighty3098", None))
#if QT_CONFIG(tooltip)
        self.currentIpLabel.setToolTip(QCoreApplication.translate("MainWindow", u"Click to update", None))
#endif // QT_CONFIG(tooltip)
        self.currentIpLabel.setText("")
        self.label_12.setText(QCoreApplication.translate("MainWindow", u"Use proxy for OPSEC", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.mainTab), QCoreApplication.translate("MainWindow", u"SKYFALL", None))
        self.entityPanelCaption.setText(QCoreApplication.translate("MainWindow", u"ENTITY LIBRARY", None))
        self.entitySearchEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Filter entity types", None))
        self.graphStatsRelationshipsCaption.setText(QCoreApplication.translate("MainWindow", u"RELATIONSHIPS", None))
        self.graphStatsEntitiesCaption.setText(QCoreApplication.translate("MainWindow", u"ENTITIES", None))
        self.graphCenterCaption.setText(QCoreApplication.translate("MainWindow", u"LINK ANALYSIS", None))
        self.graphCenterCaption.setProperty(u"role", QCoreApplication.translate("MainWindow", u"panelCaption", None))
        self.graphHintLabel.setText(QCoreApplication.translate("MainWindow", u"Drag entities onto the canvas \u00b7 scroll to zoom", None))
        self.graphHintLabel.setProperty(u"role", QCoreApplication.translate("MainWindow", u"muted", None))
        self.graphSearchEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Search nodes...", None))
        self.graphClearFilterButton.setText(QCoreApplication.translate("MainWindow", u"Clear", None))
        self.graphStatsSummary.setText(QCoreApplication.translate("MainWindow", u"0 nodes \u00b7 0 edges \u00b7 0 evidence", None))
        self.graphStatsMeta.setText(QCoreApplication.translate("MainWindow", u"0 of 0 visible \u00b7 0 selected \u00b7 0 isolated", None))
        self.selectionPanelCaption.setText(QCoreApplication.translate("MainWindow", u"SELECTION", None))
        self.selectionPanelCaption.setProperty(u"role", QCoreApplication.translate("MainWindow", u"panelCaption", None))
        self.graphNodeTitleCaption.setText(QCoreApplication.translate("MainWindow", u"TITLE", None))
        self.nodeTitleEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Title", None))
        self.graphNodeTypeCaption.setText(QCoreApplication.translate("MainWindow", u"TYPE", None))
        self.graphNodeContentCaption.setText(QCoreApplication.translate("MainWindow", u"CONTENT", None))
        self.nodeContentEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Content", None))
        self.graphNodeEvidenceCaption.setText(QCoreApplication.translate("MainWindow", u"EVIDENCE", None))
        self.nodeEvidenceAddFileBtn.setText(QCoreApplication.translate("MainWindow", u"Add File", None))
        self.nodeEvidenceAddUrlBtn.setText(QCoreApplication.translate("MainWindow", u"Add URL", None))
        self.nodeEvidenceRemoveBtn.setText(QCoreApplication.translate("MainWindow", u"Remove", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.graphTab), QCoreApplication.translate("MainWindow", u"GRAPH", None))
        self.usernameResultsDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Username results (Sherlock + Maigret)", None))
        self.usernameEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Username", None))
        self.searchUsernameButton.setText(QCoreApplication.translate("MainWindow", u"Search", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.usernameSearchTab), QCoreApplication.translate("MainWindow", u"USERNAME", None))
        self.mailEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Mail", None))
        self.startMailSearchButton.setText(QCoreApplication.translate("MainWindow", u"IntelX Search", None))
        self.startHibpCheckButton.setText(QCoreApplication.translate("MainWindow", u"HIBP Check", None))
        self.analyzeEmlButton.setText(QCoreApplication.translate("MainWindow", u"EML / Headers", None))
        self.emailAccountsButton.setText(QCoreApplication.translate("MainWindow", u"Registered Accounts", None))
        self.mailSearchDebug.setPlainText("")
        self.mailSearchDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"INTELX", None))
        self.hibpDebug.setPlainText("")
        self.hibpDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"HIBP", None))
        self.emailHeaderDebug.setPlainText("")
        self.emailHeaderDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"EML HEADERS", None))
        self.emailAccountsDebug.setPlainText("")
        self.emailAccountsDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"REGISTERED ACCOUNTS", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.mailToolsTab), QCoreApplication.translate("MainWindow", u"MAIL", None))
        self.redditUsernameEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Reddit username (without u/)", None))
        self.redditSourceCombo.setItemText(0, QCoreApplication.translate("MainWindow", u"Both archives", None))
        self.redditSourceCombo.setItemText(1, QCoreApplication.translate("MainWindow", u"Arctic Shift", None))
        self.redditSourceCombo.setItemText(2, QCoreApplication.translate("MainWindow", u"PullPush", None))

        self.redditSubredditEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Subreddit filter (optional, without r/)", None))
        self.redditKeywordsEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Keywords for archive search (optional)", None))
        self.redditNsfwCombo.setItemText(0, QCoreApplication.translate("MainWindow", u"Any", None))
        self.redditNsfwCombo.setItemText(1, QCoreApplication.translate("MainWindow", u"Safe only", None))
        self.redditNsfwCombo.setItemText(2, QCoreApplication.translate("MainWindow", u"NSFW only", None))

#if QT_CONFIG(tooltip)
        self.redditMaxPagesSpin.setToolTip(QCoreApplication.translate("MainWindow", u"Maximum archive pages per feed (100 items each)", None))
#endif // QT_CONFIG(tooltip)
        self.redditFullReportButton.setText(QCoreApplication.translate("MainWindow", u"Full Report", None))
        self.redditPostsButton.setText(QCoreApplication.translate("MainWindow", u"Posts", None))
        self.redditCommentsButton.setText(QCoreApplication.translate("MainWindow", u"Comments", None))
        self.redditRemovedButton.setText(QCoreApplication.translate("MainWindow", u"Removed / Deleted", None))
        self.redditIdentifiersButton.setText(QCoreApplication.translate("MainWindow", u"Identifiers", None))
        self.redditActivityButton.setText(QCoreApplication.translate("MainWindow", u"Activity & Timezone", None))
        self.redditAffiliationsButton.setText(QCoreApplication.translate("MainWindow", u"Subreddits & Tech", None))
        self.redditArchiveSearchButton.setText(QCoreApplication.translate("MainWindow", u"Archive Search", None))
        self.redditOsintDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"REDDIT OSINT", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.redditOsintTab), QCoreApplication.translate("MainWindow", u"REDDIT", None))
        self.socialUsernameEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Username / handle", None))
        self.socialInstanceEdit.setText(QCoreApplication.translate("MainWindow", u"mastodon.social", None))
        self.socialInstanceEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Mastodon instance", None))
        self.socialSearchButton.setText(QCoreApplication.translate("MainWindow", u"Search All", None))
        self.socialBlueskyButton.setText(QCoreApplication.translate("MainWindow", u"Bluesky", None))
        self.socialMastodonButton.setText(QCoreApplication.translate("MainWindow", u"Mastodon", None))
        self.socialInstagramButton.setText(QCoreApplication.translate("MainWindow", u"Instagram", None))
        self.socialDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"SOCIAL / MASTODON", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.socialToolsTab), QCoreApplication.translate("MainWindow", u"SOCIAL", None))
        self.telegramUsernameEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Username", None))
        self.telegramAccountInfo.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Account (auto after download)", None))
        self.telegramUseProxyCheck.setText(QCoreApplication.translate("MainWindow", u"Use Proxy", None))
        self.groupBox_2.setTitle(QCoreApplication.translate("MainWindow", u"Safety Delays", None))
        self.label_3.setText(QCoreApplication.translate("MainWindow", u"Member Delay(S)", None))
        self.label_4.setText(QCoreApplication.translate("MainWindow", u"Pause(S)", None))
        self.label_2.setText(QCoreApplication.translate("MainWindow", u"Max Requests", None))
        self.label.setText(QCoreApplication.translate("MainWindow", u"Base Delay(S)", None))
        self.groupBox.setTitle(QCoreApplication.translate("MainWindow", u"Collection Options", None))
        self.telegramDownloadMediaCheck.setText(QCoreApplication.translate("MainWindow", u"Download Media", None))
        self.telegramCollectMembersCheck.setText(QCoreApplication.translate("MainWindow", u"Collect Members", None))
        self.telegramCollectLinksCheck.setText(QCoreApplication.translate("MainWindow", u"Collect Links", None))
        self.telegramMultiAccCheck.setText(QCoreApplication.translate("MainWindow", u"Multi-Acc Mode", None))
        self.telegramDownloadStart.setText(QCoreApplication.translate("MainWindow", u"Run", None))
        self.telegramDownloadAvatarsBtn.setText(QCoreApplication.translate("MainWindow", u"Download Avatars", None))
        self.tabWidget_2.setTabText(self.tabWidget_2.indexOf(self.tg_channel_downloader), QCoreApplication.translate("MainWindow", u"TG Channel Downloader", None))
        self.telegramAnalyzerLoadDBButton.setText(QCoreApplication.translate("MainWindow", u"Load DB", None))
        self.telegramAnalyzerLoadChannelsButton.setText(QCoreApplication.translate("MainWindow", u"Load Channels", None))

        __sortingEnabled = self.telegramChannelsList.isSortingEnabled()
        self.telegramChannelsList.setSortingEnabled(False)
        ___qlistwidgetitem = self.telegramChannelsList.item(0)
        ___qlistwidgetitem.setText(QCoreApplication.translate("MainWindow", u"All Channels", None))
        self.telegramChannelsList.setSortingEnabled(__sortingEnabled)

        self.groupBox_3.setTitle(QCoreApplication.translate("MainWindow", u"Graph Parameters", None))
        self.label_5.setText(QCoreApplication.translate("MainWindow", u"Min replies", None))
        self.includeLinksCheck.setText(QCoreApplication.translate("MainWindow", u"Include Links", None))
        self.label_7.setText(QCoreApplication.translate("MainWindow", u"End", None))
        self.label_6.setText(QCoreApplication.translate("MainWindow", u"Start", None))
        self.includeForwardingCheck.setText(QCoreApplication.translate("MainWindow", u"Include Forwarding", None))
        self.groupBox_4.setTitle(QCoreApplication.translate("MainWindow", u"Output Formats", None))
        self.telegramAnalyzerHTMLCheck.setText(QCoreApplication.translate("MainWindow", u"HTML", None))
        self.telegramAnalyzerCSVCheck.setText(QCoreApplication.translate("MainWindow", u"CSV", None))
        self.telegramAnalyzerObsidianCheck.setText(QCoreApplication.translate("MainWindow", u"Obsidian", None))
        self.telegramAnalyzerPNGCheck.setText(QCoreApplication.translate("MainWindow", u"PNG", None))
        self.telegramAnalyzerGraphMLCheck.setText(QCoreApplication.translate("MainWindow", u"GraphML", None))
        self.telegramAnalyzerJSONCheck.setText(QCoreApplication.translate("MainWindow", u"JSON", None))
        self.checkBox_7.setText(QCoreApplication.translate("MainWindow", u"CheckBox", None))
        self.checkBox_8.setText(QCoreApplication.translate("MainWindow", u"CheckBox", None))
        self.runTelegramAnalyzerBtn.setText(QCoreApplication.translate("MainWindow", u"Run", None))
        self.tgToGraphButton.setText(QCoreApplication.translate("MainWindow", u"To Main Graph", None))
        self.tabWidget_2.setTabText(self.tabWidget_2.indexOf(self.tg_channel_analyzer), QCoreApplication.translate("MainWindow", u"TG Channel Analyzer", None))
        self.runTgOsintButton.setText(QCoreApplication.translate("MainWindow", u"Search", None))
        self.tgOsintEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"USER ID - USERNAME (WITH @) - BOT TOKEN", None))
        self.tabWidget_2.setTabText(self.tabWidget_2.indexOf(self.tg_osint), QCoreApplication.translate("MainWindow", u"OSINT", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.telegram), QCoreApplication.translate("MainWindow", u"TELEGRAM", None))
#if QT_CONFIG(tooltip)
        self.ipLoggerSiteSelector.setToolTip(QCoreApplication.translate("MainWindow", u"HTML site served on the port (src/templates or ~/.skyfall/data/www_templates)", None))
#endif // QT_CONFIG(tooltip)
        self.ipLoggerPortEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"PORT", None))
        self.ipLoggerStartButton.setText(QCoreApplication.translate("MainWindow", u"START SERVER", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.ip_logger), QCoreApplication.translate("MainWindow", u"IP LOGGER", None))
        self.label_9.setText(QCoreApplication.translate("MainWindow", u"DROP", None))
        self.runS4FButton.setText(QCoreApplication.translate("MainWindow", u"Run", None))
        self.s4fSearchEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Search", None))
        self.s4fTargetLabel.setText("")
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.s4facesTab), QCoreApplication.translate("MainWindow", u"SEARCH4FACES", None))
        self.phoneNumberEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Phone number (+1234567890)", None))
        self.phoneRegionEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Region code (US, RU, DE... optional)", None))
        self.phoneParseBtn.setText(QCoreApplication.translate("MainWindow", u"Parse / Validate", None))
        self.phoneLookupBtn.setText(QCoreApplication.translate("MainWindow", u"Reverse Lookup", None))
        self.phoneLeakBtn.setText(QCoreApplication.translate("MainWindow", u"Check Leaks", None))
        self.phone7telBtn.setText(QCoreApplication.translate("MainWindow", u"7tel.ru Search", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.phoneTab), QCoreApplication.translate("MainWindow", u"PHONE", None))
        self.geoCoordEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Latitude, Longitude", None))
        self.geoShadowRatioEdit.setText(QCoreApplication.translate("MainWindow", u"1.0", None))
        self.geoShadowRatioEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Shadow ratio (length / height)", None))
        self.geoShadowBearingEdit.setText(QCoreApplication.translate("MainWindow", u"0", None))
        self.geoShadowBearingEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Shadow bearing (deg)", None))
        self.geoSunShadowButton.setText(QCoreApplication.translate("MainWindow", u"Sun / Shadow", None))
        self.geoShadowSearchButton.setText(QCoreApplication.translate("MainWindow", u"Shadow Geolocation", None))
        self.geoFirmsButton.setText(QCoreApplication.translate("MainWindow", u"FIRMS Fires", None))
        self.geoGdacsButton.setText(QCoreApplication.translate("MainWindow", u"GDACS Disasters", None))
        self.geoFullReportButton.setText(QCoreApplication.translate("MainWindow", u"Full Report", None))
        self.geoDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"GEO / SATELLITE / SHADOW", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.geoTab), QCoreApplication.translate("MainWindow", u"GEO", None))
        self.leakTargetEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Email / username / domain", None))
        self.leakSearchAllButton.setText(QCoreApplication.translate("MainWindow", u"Search All", None))
        self.leakInfostealerButton.setText(QCoreApplication.translate("MainWindow", u"Infostealer (Hudson Rock)", None))
        self.leakLeakCheckButton.setText(QCoreApplication.translate("MainWindow", u"LeakCheck", None))
        self.leakHibpButton.setText(QCoreApplication.translate("MainWindow", u"Have I Been Pwned", None))
        self.leakDehashedButton.setText(QCoreApplication.translate("MainWindow", u"Dehashed", None))
        self.leakDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"LEAKS / INFOSTEALERS", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.leaksTab), QCoreApplication.translate("MainWindow", u"LEAKS", None))
        self.archiveUrlEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"URL to archive / check", None))
        self.archiveCheckButton.setText(QCoreApplication.translate("MainWindow", u"Check Archives", None))
        self.archiveAvailabilityButton.setText(QCoreApplication.translate("MainWindow", u"Wayback Closest", None))
        self.archiveSnapshotsButton.setText(QCoreApplication.translate("MainWindow", u"Wayback Snapshots", None))
        self.archiveSaveButton.setText(QCoreApplication.translate("MainWindow", u"Save to Wayback", None))
        self.archiveTodayButton.setText(QCoreApplication.translate("MainWindow", u"archive.today", None))
        self.archiveDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"ARCHIVE / EVIDENCE", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.archiveTab), QCoreApplication.translate("MainWindow", u"ARCHIVE", None))
        self.customDorkEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Custom Dork", None))
        self.dorkItButton.setText(QCoreApplication.translate("MainWindow", u"Dork", None))
        self.dorksCategorySearchEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Category Search", None))
        self.dorksListSearchEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Dork Search", None))
        self.dorksResultSearchEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Result Search", None))
        self.groupBox_5.setTitle(QCoreApplication.translate("MainWindow", u"Settings", None))
        self.useSearxngCheck.setText(QCoreApplication.translate("MainWindow", u"Use SearXNG", None))
        self.useCustomDorkCheck.setText(QCoreApplication.translate("MainWindow", u"Cusom Dork", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.dorkingTab), QCoreApplication.translate("MainWindow", u"DORKING", None))
        self.serverNmapDebug.setPlaceholderText("")
        self.domainDNSCheck.setText(QCoreApplication.translate("MainWindow", u"DNS", None))
        self.serverTlsDebug.setPlaceholderText("")
        self.serverDnsAnalyzeDebug.setPlaceholderText("")
        self.domainLocationCheck.setText(QCoreApplication.translate("MainWindow", u"IP / Location", None))
        self.infraDomainEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"https://example.com", None))
        self.runInfraScanButton.setText(QCoreApplication.translate("MainWindow", u"Scan", None))
        self.serverLocationDebug.setPlaceholderText("")
        self.domainNmapCheck.setText(QCoreApplication.translate("MainWindow", u"Ports (NMAP)", None))
        self.domainSSLCheck.setText(QCoreApplication.translate("MainWindow", u"SSL / TLS", None))
        self.domainIP2LocationGeoCheck.setText(QCoreApplication.translate("MainWindow", u"IP2Location.io (geolocation)", None))
        self.ip2locationGeoDebug.setPlaceholderText("")
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.webInfraTab), QCoreApplication.translate("MainWindow", u"Infra", None))
        self.webSurfaceDomainEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"https://example.com", None))
        self.runWebScanButton.setText(QCoreApplication.translate("MainWindow", u"Scan", None))
        self.domainHeadersCheck.setText(QCoreApplication.translate("MainWindow", u"Headers / WAF", None))
        self.serverWafDebug.setPlaceholderText("")
        self.securityTxtCheck.setText(QCoreApplication.translate("MainWindow", u"Security.txt", None))
        self.securityTxtDebug.setPlaceholderText("")
        self.cookiesCheck.setText(QCoreApplication.translate("MainWindow", u"Cookies", None))
        self.cookiesDebug.setPlaceholderText("")
        self.socialTagsCheck.setText(QCoreApplication.translate("MainWindow", u"Social Tags", None))
        self.socialTagsDebug.setPlaceholderText("")
        self.domainRobotsCheck.setText(QCoreApplication.translate("MainWindow", u"robots.txt", None))
        self.serverRobotsDebug.setPlaceholderText("")
        self.domainJsSecretsCheck.setText(QCoreApplication.translate("MainWindow", u"JS Secrets", None))
        self.serverJsSecretsDebug.setPlaceholderText("")
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.webWebTab), QCoreApplication.translate("MainWindow", u"Web", None))
        self.discoveryDomainEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"https://example.com", None))
        self.runDiscoveryScanButton.setText(QCoreApplication.translate("MainWindow", u"Scan", None))
        self.domainSubdomainsCheck.setText(QCoreApplication.translate("MainWindow", u"Subdomains", None))
        self.serverSubdomainsDebug.setPlaceholderText("")
        self.certTrCheck.setText(QCoreApplication.translate("MainWindow", u"Cert Transparency", None))
        self.certTrDebug.setPlaceholderText("")
        self.domainsOnIpCheck.setText(QCoreApplication.translate("MainWindow", u"Domains on IP", None))
        self.domainsOnIpDebug.setPlaceholderText("")
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.webDiscoveryTab), QCoreApplication.translate("MainWindow", u"Discovery", None))
        self.domainMalwareCheck.setText(QCoreApplication.translate("MainWindow", u"Malware / Reputation", None))
        self.domainThreatIntelCheck.setText(QCoreApplication.translate("MainWindow", u"Threat Intel", None))
        self.securityDomainEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"https://example.com", None))
        self.runSecurityScanButton.setText(QCoreApplication.translate("MainWindow", u"Scan", None))
        self.domainIP2LocationCheck.setText(QCoreApplication.translate("MainWindow", u"IP2Location.io (ASN, proxy/fraud)", None))
        self.domainNetAPICheck.setText(QCoreApplication.translate("MainWindow", u"NetAPI (compromised IPs)", None))
        self.serverThreatIntelDebug.setPlaceholderText("")
        self.serverMalwareDebug.setPlaceholderText("")
        self.ip2locationNetworkDebug.setPlaceholderText("")
        self.ip2locationThreatDebug.setPlaceholderText("")
        self.serverNetAPIDebug.setPlaceholderText("")
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.webSecurityTab), QCoreApplication.translate("MainWindow", u"Security", None))
        self.whoisDomainEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Domain (example.com)", None))
        self.reverseWhoisQueryEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Email / company (blank = from WHOIS)", None))
        self.domainWhoisCheck.setText(QCoreApplication.translate("MainWindow", u"Basic WHOIS", None))
        self.runWhoisAnalyze.setText(QCoreApplication.translate("MainWindow", u"Analyze", None))
        self.serverWhoisDebug.setPlaceholderText("")
        self.serverWhoisHistoryDebug.setPlaceholderText("")
        self.serverReverseWhoisDebug.setPlaceholderText("")
        self.serverDomainTimelineDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Domain timeline (DNS history + WHOIS events)", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.webWhoisTab), QCoreApplication.translate("MainWindow", u"WHOIS", None))
        self.shodanTargetEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"IP, hostname or Shodan query", None))
        self.shodanPageLabel.setText(QCoreApplication.translate("MainWindow", u"Page", None))
        self.shodanHostBtn.setText(QCoreApplication.translate("MainWindow", u"Host Lookup", None))
        self.shodanSearchBtn.setText(QCoreApplication.translate("MainWindow", u"Search", None))
        self.shodanCountBtn.setText(QCoreApplication.translate("MainWindow", u"Count Results", None))
        self.shodanFacetsBtn.setText(QCoreApplication.translate("MainWindow", u"Search Facets", None))
        self.shodanQueriesBtn.setText(QCoreApplication.translate("MainWindow", u"Community Queries", None))
        self.shodanHoneyscoreBtn.setText(QCoreApplication.translate("MainWindow", u"Honeyscore", None))
        self.shodanDnsGroup.setTitle(QCoreApplication.translate("MainWindow", u"DNS", None))
        self.shodanDomainEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"example.com", None))
        self.shodanDnsBtn.setText(QCoreApplication.translate("MainWindow", u"Domain Info", None))
        self.shodanExploitsGroup.setTitle(QCoreApplication.translate("MainWindow", u"Exploits", None))
        self.shodanExploitEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Exploit query (CVE, product, author...)", None))
        self.shodanExploitsBtn.setText(QCoreApplication.translate("MainWindow", u"Search Exploits", None))
        self.shodanScanGroup.setTitle(QCoreApplication.translate("MainWindow", u"On-Demand Scan", None))
        self.shodanScanBtn.setText(QCoreApplication.translate("MainWindow", u"Scan Target IP", None))
        self.shodanScanIdEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Scan ID", None))
        self.shodanScanStatusBtn.setText(QCoreApplication.translate("MainWindow", u"Scan Status", None))
        self.shodanAlertsGroup.setTitle(QCoreApplication.translate("MainWindow", u"Alerts", None))
        self.shodanAlertNameEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Alert name", None))
        self.shodanAlertIpEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"IP or network (e.g. 1.2.3.0/24)", None))
        self.shodanAlertCreateBtn.setText(QCoreApplication.translate("MainWindow", u"Create Alert", None))
        self.shodanAlertIdEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Alert ID", None))
        self.shodanAlertListBtn.setText(QCoreApplication.translate("MainWindow", u"List", None))
        self.shodanAlertDeleteBtn.setText(QCoreApplication.translate("MainWindow", u"Delete", None))
        self.shodanApiGroup.setTitle(QCoreApplication.translate("MainWindow", u"API", None))
        self.shodanInfoBtn.setText(QCoreApplication.translate("MainWindow", u"Account", None))
        self.shodanMyIpBtn.setText(QCoreApplication.translate("MainWindow", u"My IP", None))
        self.shodanCatalogBtn.setText(QCoreApplication.translate("MainWindow", u"Catalog", None))
        self.shodanToGraphBtn.setText(QCoreApplication.translate("MainWindow", u"Send Last Result to Graph", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.shodan), QCoreApplication.translate("MainWindow", u"Shodan", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.webAnalyzerTab), QCoreApplication.translate("MainWindow", u"WEB", None))
        self.githubUserEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"GitHub Username", None))
        self.githubUserSearchBtn.setText(QCoreApplication.translate("MainWindow", u"User Info", None))
        self.githubRepoEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Search Repositories", None))
        self.githubRepoSearchBtn.setText(QCoreApplication.translate("MainWindow", u"Search Repos", None))
        self.githubEmailEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Email search (org/domain/repo)", None))
        self.githubEmailSearchBtn.setText(QCoreApplication.translate("MainWindow", u"Search Emails", None))
        self.githubCommitEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Commit search (user/repo)", None))
        self.githubCommitSearchBtn.setText(QCoreApplication.translate("MainWindow", u"Search Commits", None))
        self.githubSecretEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Secret scan (org/repo)", None))
        self.githubSecretSearchBtn.setText(QCoreApplication.translate("MainWindow", u"Scan Secrets", None))
        self.githubDorkGroup.setTitle(QCoreApplication.translate("MainWindow", u"GitHub Dorking", None))
        self.githubDorkEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Dork query", None))
        self.githubDorkCodeCheck.setText(QCoreApplication.translate("MainWindow", u"Code", None))
        self.githubDorkCommitsCheck.setText(QCoreApplication.translate("MainWindow", u"Commits", None))
        self.githubDorkIssuesCheck.setText(QCoreApplication.translate("MainWindow", u"Issues", None))
        self.githubDorkReposCheck.setText(QCoreApplication.translate("MainWindow", u"Repos", None))
        self.githubDorkUsersCheck.setText(QCoreApplication.translate("MainWindow", u"Users", None))
        self.githubDorkSearchBtn.setText(QCoreApplication.translate("MainWindow", u"Dork", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.githubTab), QCoreApplication.translate("MainWindow", u"GITHUB", None))
        self.checkMacAddrButton.setText(QCoreApplication.translate("MainWindow", u"Check", None))
        self.macAddrEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Mac Addr", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.macAddrTab), QCoreApplication.translate("MainWindow", u"MAC ADDR", None))
        self.wifiCityEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"City, lat, lng, ssid:NAME or bssid:MAC", None))
        self.wifiSearchButton.setText(QCoreApplication.translate("MainWindow", u"Search", None))
#if QT_CONFIG(tooltip)
        self.wifiOpenOnlyCheckBox.setToolTip(QCoreApplication.translate("MainWindow", u"Show only networks without a password", None))
#endif // QT_CONFIG(tooltip)
        self.wifiOpenOnlyCheckBox.setText(QCoreApplication.translate("MainWindow", u"Open only", None))
        self.wifiDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"PUBLIC WIFI HOTSPOTS", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.wifiTab), QCoreApplication.translate("MainWindow", u"WIFI", None))
        self.cameraLoadButton.setText(QCoreApplication.translate("MainWindow", u"Refresh cameras", None))
        self.cameraInfoText.setPlaceholderText(QCoreApplication.translate("MainWindow", u"CAMERA DETAILS", None))
        self.cameraStatusLabel.setText(QCoreApplication.translate("MainWindow", u"Camera metadata is loaded from http://localhost/cams/.", None))
        self.cameraFilterEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Filter by city or country", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.openCamerasTab), QCoreApplication.translate("MainWindow", u"OPEN CAMERAS", None))
        self.bcNetworkCombo.setItemText(0, QCoreApplication.translate("MainWindow", u"TRON", None))
        self.bcNetworkCombo.setItemText(1, QCoreApplication.translate("MainWindow", u"TON", None))
        self.bcNetworkCombo.setItemText(2, QCoreApplication.translate("MainWindow", u"ETH", None))
        self.bcNetworkCombo.setItemText(3, QCoreApplication.translate("MainWindow", u"BSC", None))
        self.bcNetworkCombo.setItemText(4, QCoreApplication.translate("MainWindow", u"BASE", None))
        self.bcNetworkCombo.setItemText(5, QCoreApplication.translate("MainWindow", u"SOL", None))
        self.bcNetworkCombo.setItemText(6, QCoreApplication.translate("MainWindow", u"BTC", None))
        self.bcNetworkCombo.setItemText(7, QCoreApplication.translate("MainWindow", u"LTC", None))
        self.bcNetworkCombo.setItemText(8, QCoreApplication.translate("MainWindow", u"DOGE", None))
        self.bcNetworkCombo.setItemText(9, QCoreApplication.translate("MainWindow", u"BCH", None))

        self.bcCoinCombo.setItemText(0, QCoreApplication.translate("MainWindow", u"USDT", None))
        self.bcCoinCombo.setItemText(1, QCoreApplication.translate("MainWindow", u"USDC", None))
        self.bcCoinCombo.setItemText(2, QCoreApplication.translate("MainWindow", u"BTC", None))
        self.bcCoinCombo.setItemText(3, QCoreApplication.translate("MainWindow", u"ETH", None))
        self.bcCoinCombo.setItemText(4, QCoreApplication.translate("MainWindow", u"TON", None))
        self.bcCoinCombo.setItemText(5, QCoreApplication.translate("MainWindow", u"SOL", None))
        self.bcCoinCombo.setItemText(6, QCoreApplication.translate("MainWindow", u"BNB", None))
        self.bcCoinCombo.setItemText(7, QCoreApplication.translate("MainWindow", u"LTC", None))
        self.bcCoinCombo.setItemText(8, QCoreApplication.translate("MainWindow", u"DOGE", None))
        self.bcCoinCombo.setItemText(9, QCoreApplication.translate("MainWindow", u"BCH", None))
        self.bcCoinCombo.setItemText(10, QCoreApplication.translate("MainWindow", u"NOT", None))
        self.bcCoinCombo.setItemText(11, QCoreApplication.translate("MainWindow", u"RAY", None))
        self.bcCoinCombo.setItemText(12, QCoreApplication.translate("MainWindow", u"JUP", None))

        self.bcDateEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Date DD.MM.YYYY or range DD.MM.YYYY-DD.MM.YYYY", None))
        self.bcTimeEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Time HH:MM (UTC)", None))
        self.bcTimeRangeCombo.setItemText(0, QCoreApplication.translate("MainWindow", u"exact", None))
        self.bcTimeRangeCombo.setItemText(1, QCoreApplication.translate("MainWindow", u"\u00b11min", None))
        self.bcTimeRangeCombo.setItemText(2, QCoreApplication.translate("MainWindow", u"\u00b15min", None))
        self.bcTimeRangeCombo.setItemText(3, QCoreApplication.translate("MainWindow", u"\u00b115min", None))
        self.bcTimeRangeCombo.setItemText(4, QCoreApplication.translate("MainWindow", u"custom", None))

        self.bcAmountEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Amount or range (e.g. 800 or 500-800)", None))
        self.bcMemoEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Memo (optional)", None))
        self.bcSearchButton.setText(QCoreApplication.translate("MainWindow", u"Search", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.blockchainTab), QCoreApplication.translate("MainWindow", u"BLOCKCHAIN", None))
        self.label_8.setText(QCoreApplication.translate("MainWindow", u"DROP", None))
        self.LSBDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"LSB", None))
        self.spectralAnalysisDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Spectral Analysis", None))
        self.EOIDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"EOI/EOD", None))
        self.tailDataDetectionDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Tail Data Detection", None))
        self.elaDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"ELA", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.steganographyTab), QCoreApplication.translate("MainWindow", u"STEGANOGRAPHY", None))
        self.metadataDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"METADATA", None))
        self.stringsFileDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"STRINGS", None))
        self.fileVirustotalCheck.setText(QCoreApplication.translate("MainWindow", u"Check", None))
        self.virustotalFileDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"VIRUSTOTAL", None))
        self.fileMetadataCheck.setText(QCoreApplication.translate("MainWindow", u"Check", None))
        self.getMetadataButton.setText(QCoreApplication.translate("MainWindow", u"Analyze", None))
        self.fileStringsCheck.setText(QCoreApplication.translate("MainWindow", u"Check", None))
        self.metadataStatusLabel.setText(QCoreApplication.translate("MainWindow", u"DROP", None))
        self.cleanMetadataButton.setText(QCoreApplication.translate("MainWindow", u"Clean Metadata", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.metadataTab), QCoreApplication.translate("MainWindow", u"FILE ANALYZE", None))
        self.linkToDownloadEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Link", None))
        self.useProxyToDownloadCheck.setText(QCoreApplication.translate("MainWindow", u"Use proxy", None))
        self.downloadFromLinkButton.setText(QCoreApplication.translate("MainWindow", u"Download", None))
        self.label_10.setText(QCoreApplication.translate("MainWindow", u"Support: files, YT videos, github repos", None))
        self.openDownloadedFileButton.setText(QCoreApplication.translate("MainWindow", u"Open file", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.downloaderTab), QCoreApplication.translate("MainWindow", u"DOWNLOADER", None))
        self.aiReportLangEdit.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Lang", None))
        self.updateOllamaListButton.setText(QCoreApplication.translate("MainWindow", u"Update", None))
        self.aiReportDebug.setPlaceholderText(QCoreApplication.translate("MainWindow", u"REPORT", None))
        self.generateReportButton.setText(QCoreApplication.translate("MainWindow", u"Generate Report", None))
        self.saveReportButton.setText(QCoreApplication.translate("MainWindow", u"Save Report", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.reportTab), QCoreApplication.translate("MainWindow", u"AI REPORT", None))
        self.label_numverifyApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"NumVerify API Key", None))
        self.label_tonapiApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"TON API Key", None))
        self.label_bscscanApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"BscScan API Key", None))
        self.label_greynoiseApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"GreyNoise API Key (optional)", None))
        self.label_virustotalApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Virustotal", None))
        self.label_googleSafeApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Google Safe API KEY", None))
        self.label_redditClientSecretEdit.setText(QCoreApplication.translate("MainWindow", u"Reddit Client Secret (optional, live profile)", None))
        self.label_hibpApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"HIBP API KEY", None))
        self.label_leakcheckApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"LeakCheck API Key (optional)", None))
        self.label_ip2locationioApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"IP2Location.io API Key (optional, 50k/month; keyless 1k/day)", None))
        self.label_firmsMapKeyEdit.setText(QCoreApplication.translate("MainWindow", u"NASA FIRMS MAP KEY (optional)", None))
        self.label_ipinfoApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"IpInfo", None))
        self.label_tgApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Telegram API KEY", None))
        self.label_abuseipdbApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"AbuseIPDB API Key", None))
        self.label_ipgeolocationApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"IPGeolocation.io API Key (optional, IP security/threat score)", None))
        self.label_redditClientIdEdit.setText(QCoreApplication.translate("MainWindow", u"Reddit Client ID (optional, live profile)", None))
        self.label_githubTokenEdit.setText(QCoreApplication.translate("MainWindow", u"GitHub Token split by ;", None))
        self.label_telegramApiHashEdit.setText(QCoreApplication.translate("MainWindow", u"Telegram API HASH", None))
        self.label_intelligentXApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"IntelligentX API KEY", None))
        self.label_etherscanApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Etherscan API Key", None))
        self.label_telegramPhoneEdit.setText(QCoreApplication.translate("MainWindow", u"Telegram Phone Number", None))
        self.label_dehashedApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Dehashed API Key (optional)", None))
        self.label_shodanApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Shodan API Key", None))
        self.label_heliusApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"Helius API Key", None))
        self.label_abstractapiApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"AbstractAPI API Key", None))
        self.label_whoisfreaksApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"WhoisFreaks API Key (optional, WHOIS history + reverse)", None))
        self.label_dehashedEmailEdit.setText(QCoreApplication.translate("MainWindow", u"Dehashed account email (optional)", None))
        self.label_trongridApiKeyEdit.setText(QCoreApplication.translate("MainWindow", u"TronGrid API Key", None))
        self.settingsTabWidget.setTabText(self.settingsTabWidget.indexOf(self.apiKeysTab), QCoreApplication.translate("MainWindow", u"API KEYS", None))
        self.label_11.setText(QCoreApplication.translate("MainWindow", u"Path or URL to DB for WIFI DB (recommend: WiGLE)", None))
        self.openWigleDbFileButton.setText(QCoreApplication.translate("MainWindow", u"Open file", None))
        self.settingsTabWidget.setTabText(self.settingsTabWidget.indexOf(self.customDbTab), QCoreApplication.translate("MainWindow", u"CUSTOM DB", None))
        self.fontSizeSpinBox.setSuffix(QCoreApplication.translate("MainWindow", u" pt", None))
        self.lightThemeCheck.setText(QCoreApplication.translate("MainWindow", u"Light Theme", None))
        self.fontSizeLabel.setText(QCoreApplication.translate("MainWindow", u"Font size", None))
#if QT_CONFIG(tooltip)
        self.windowBlurCheck.setToolTip(QCoreApplication.translate("MainWindow", u"Translucent window with a blurred background (requires compositor support on Linux)", None))
#endif // QT_CONFIG(tooltip)
        self.windowBlurCheck.setText(QCoreApplication.translate("MainWindow", u"Window Blur", None))
        self.settingsTabWidget.setTabText(self.settingsTabWidget.indexOf(self.appearanceTab), QCoreApplication.translate("MainWindow", u"APPEREANCE", None))
        self.label_pathToStorageEdit.setText(QCoreApplication.translate("MainWindow", u"Path to SkyFall folder (do not edit)", None))
        self.settingsTabWidget.setTabText(self.settingsTabWidget.indexOf(self.skyfallTab), QCoreApplication.translate("MainWindow", u"SKYFALL", None))
        self.mcpStatusLabel.setText(QCoreApplication.translate("MainWindow", u"Stopped", None))
#if QT_CONFIG(tooltip)
        self.mcpAuthCheck.setToolTip(QCoreApplication.translate("MainWindow", u"MCP authentication is always required (token stored at ~/.skyfall/mcp_token)", None))
#endif // QT_CONFIG(tooltip)
        self.mcpAuthCheck.setText(QCoreApplication.translate("MainWindow", u"MCP Auth (required)", None))
        self.mcpToggleButton.setText(QCoreApplication.translate("MainWindow", u"Start MCP Server", None))
        self.settingsTabWidget.setTabText(self.settingsTabWidget.indexOf(self.mcpTab), QCoreApplication.translate("MainWindow", u"MCP", None))
        self.pushButton.setText(QCoreApplication.translate("MainWindow", u"Save", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.settingsTab), QCoreApplication.translate("MainWindow", u"SETTINGS", None))
        self.useSystemProxyCheck.setText(QCoreApplication.translate("MainWindow", u"Use system proxy", None))
        self.saveProxiesButton.setText(QCoreApplication.translate("MainWindow", u"Save Proxies", None))
        self.mainStackedWidget.setTabText(self.mainStackedWidget.indexOf(self.proxyTab), QCoreApplication.translate("MainWindow", u"PROXY", None))
        self.menuFile.setTitle(QCoreApplication.translate("MainWindow", u"File", None))
        self.menuGraph.setTitle(QCoreApplication.translate("MainWindow", u"Graph", None))
        self.menuGraphLayout.setTitle(QCoreApplication.translate("MainWindow", u"Layout", None))
        self.menuView.setTitle(QCoreApplication.translate("MainWindow", u"View", None))
        self.menuHelp.setTitle(QCoreApplication.translate("MainWindow", u"Help", None))
        self.menu_SkyFall.setTitle(QCoreApplication.translate("MainWindow", u"SkyFall", None))
    # retranslateUi

