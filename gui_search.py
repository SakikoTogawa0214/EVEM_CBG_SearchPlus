import html
import json
import math
import os
import ssl
import subprocess
import sys
import threading
import time
import webbrowser
from collections import Counter

import requests
from PySide6.QtCore import QByteArray, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

import scan
from search_logic import (
    NumericFilters,
    filter_records,
    implant_matches_rule,
    implants_match_rules,
    match_wildcard,
    matches_any_wildcard,
    matching_nanocores,
    nanocore_candidates,
    nanocore_sources,
    parse_version,
    safe_int,
    version_gt,
)


if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(BASE_DIR, "eve_full_data.json")
CURRENT_VERSION = "3.0.5"
APP_TITLE = f"EVE藏宝阁检索工具 V{CURRENT_VERSION} by SakikoTogawa0214"
GITHUB_REPO = "SakikoTogawa0214/EVEM_CBG_SearchPlus"
GITHUB_PAGE = f"https://github.com/{GITHUB_REPO}"


APP_STYLE = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 13px;
    color: #1B2832;
}
QMainWindow, QWidget#appRoot {
    background: #EEF1F4;
}
QFrame#topBar {
    background: #14212B;
    border: none;
}
QLabel#appTitle {
    color: #F7FAFB;
    font-size: 22px;
    font-weight: 700;
}
QLabel#appSubtitle {
    color: #9EB0BA;
    font-size: 12px;
}
QLabel[chip="true"] {
    background: #22333E;
    color: #DCE6EA;
    border: 1px solid #334A57;
    border-radius: 6px;
    padding: 7px 11px;
}
QFrame[card="true"] {
    background: #FFFFFF;
    border: 1px solid #D7DEE4;
    border-radius: 12px;
}
QFrame[ruleRow="true"] {
    background: #F5F7F9;
    border: 1px solid #E0E6EB;
    border-radius: 8px;
}
QFrame[metric="true"] {
    background: #F5F8F8;
    border: 1px solid #DCE5E5;
    border-radius: 8px;
}
QFrame[detailSection="true"] {
    background: #FFFFFF;
    border: 1px solid #E0E5E9;
    border-radius: 9px;
}
QLabel#sectionTitle {
    color: #182630;
    font-size: 15px;
    font-weight: 700;
}
QLabel#panelTitle {
    color: #14222C;
    font-size: 17px;
    font-weight: 700;
}
QLabel#detailName {
    color: #14222C;
    font-size: 21px;
    font-weight: 700;
}
QLabel#metricValue {
    color: #17313A;
    font-size: 16px;
    font-weight: 700;
}
QLabel[muted="true"] {
    color: #687984;
    font-size: 12px;
}
QLabel[value="true"] {
    color: #1B2A34;
    font-weight: 600;
}
QLabel[badge="true"] {
    background: #E4F0EE;
    color: #0D615A;
    border: 1px solid #BBD8D4;
    border-radius: 9px;
    padding: 3px 8px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton {
    min-height: 36px;
    padding: 0 15px;
    color: #FFFFFF;
    background: #263A47;
    border: 1px solid #263A47;
    border-radius: 7px;
    font-weight: 650;
}
QPushButton:hover {
    background: #1B2C36;
    border-color: #1B2C36;
}
QPushButton:pressed {
    background: #101D24;
}
QPushButton:disabled {
    color: #8A989F;
    background: #DDE3E6;
    border-color: #D1D9DD;
}
QPushButton[role="primary"] {
    background: #08766E;
    border: 1px solid #08766E;
    color: #FFFFFF;
}
QPushButton[role="primary"]:hover {
    background: #075F59;
    border-color: #075F59;
}
QPushButton[role="outline"] {
    background: #FFFFFF;
    border: 1px solid #98A7B1;
    color: #23333E;
}
QPushButton[role="outline"]:hover {
    background: #EDF2F4;
    border-color: #617683;
}
QPushButton[role="filter"] {
    min-width: 62px;
    background: #DDEDEB;
    border: 1px solid #76AAA5;
    color: #0B5D57;
}
QPushButton[role="filter"]:hover {
    background: #C9E2DF;
    border-color: #4C8E88;
}
QPushButton[role="danger"] {
    background: #F7E8E8;
    border: 1px solid #D6A2A2;
    color: #8B3838;
}
QPushButton[role="danger"]:hover {
    background: #EFD6D6;
    border-color: #BE7777;
}
QPushButton[role="header"] {
    background: #22333E;
    border: 1px solid #48606D;
    color: #E8EFF2;
}
QPushButton[role="header"]:hover {
    background: #314752;
    border-color: #66808D;
}
QLineEdit, QSpinBox, QComboBox {
    min-height: 36px;
    padding: 0 10px;
    color: #1D2B34;
    background: #FFFFFF;
    border: 1px solid #B8C3CA;
    border-radius: 7px;
    selection-background-color: #B9DCD8;
}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover {
    border-color: #7D909C;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 2px solid #158078;
}
QTableWidget, QTreeWidget, QListWidget {
    background: #FFFFFF;
    alternate-background-color: #F7F9FA;
    border: none;
    gridline-color: #E4E9EC;
    selection-background-color: #D6EAE7;
    selection-color: #15262F;
    outline: none;
}
QTableWidget::item, QTreeWidget::item, QListWidget::item {
    padding: 7px 8px;
}
/* 需要高亮的技能、植入体和核心不能使用会覆盖匹配底色的行边框。 */
QTableWidget#results::item, QTableWidget#implantRules::item,
QTreeWidget#assets::item, QListWidget#keywordList::item {
    border-bottom: 1px solid #EDF0F2;
}
QTableWidget::item:selected, QTreeWidget::item:selected, QListWidget::item:selected {
    background: #D6EAE7;
    color: #15262F;
}
QHeaderView::section {
    background: #F0F3F5;
    color: #52636D;
    border: none;
    border-bottom: 1px solid #D6DEE3;
    padding: 10px 8px;
    font-weight: 700;
}
QTabWidget::pane {
    background: #FFFFFF;
    border: 1px solid #DDE3E7;
    border-radius: 8px;
    top: -1px;
}
QTabBar::tab {
    color: #62737D;
    background: #E9EDF0;
    border: 1px solid #D7DEE3;
    padding: 9px 16px;
    margin-right: 3px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    font-weight: 650;
}
QTabBar::tab:selected {
    color: #0B625C;
    background: #FFFFFF;
    border-bottom-color: #FFFFFF;
}
QTabBar::tab:hover:!selected {
    background: #DDE5E8;
}
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #DDE3E7;
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 12px;
    font-weight: 700;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 11px;
    padding: 0 5px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollArea > QWidget > QWidget {
    background: #FFFFFF;
}
QSplitter::handle {
    background: #EEF1F4;
    width: 8px;
}
QDockWidget {
    color: #E7EEF1;
    background: #1B272E;
}
QDockWidget::title {
    background: #1B272E;
    color: #E7EEF1;
    padding: 8px 12px;
    text-align: left;
}
QTextEdit#releaseNotes {
    background: #FFFFFF;
    border: 1px solid #D7DEE4;
    border-radius: 8px;
    padding: 10px;
    selection-background-color: #08766E;
}
QTextEdit#logView, QPlainTextEdit#logView {
    background: #172229;
    color: #D9E4E8;
    border: none;
    padding: 10px;
    font-family: Consolas;
    font-size: 12px;
}
QStatusBar {
    background: #E3E8EB;
    color: #52636D;
    border-top: 1px solid #D0D8DD;
}
QDialog {
    background: #F1F4F6;
}
QScrollBar:vertical {
    background: transparent;
    width: 11px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #B9C4CA;
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


def button(text, role=None, parent=None):
    widget = QPushButton(text, parent)
    if role:
        widget.setProperty("role", role)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def compact_text(value, limit=34):
    value = str(value)
    return value if len(value) <= limit else value[: limit - 1] + "…"


def display_value(value):
    if value in (None, ""):
        return "—"
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value)


def format_number(value):
    try:
        return f"{safe_int(value):,}"
    except (TypeError, ValueError):
        return display_value(value)


class NumericItem(QTableWidgetItem):
    def __init__(self, text, value):
        super().__init__(text)
        self.setData(Qt.ItemDataRole.UserRole, float(value))

    def __lt__(self, other):
        left = self.data(Qt.ItemDataRole.UserRole)
        right = other.data(Qt.ItemDataRole.UserRole)
        if left is not None and right is not None:
            return left < right
        return super().__lt__(other)


class ReleaseNotesView(QTextEdit):
    def loadResource(self, resource_type, url):
        # 发布说明只展示文本和排版，不加载 Markdown 引用的图片或本地文件。
        return QByteArray()


class UpdateDialog(QDialog):
    def __init__(self, parent, latest, notes):
        super().__init__(parent)
        self.setWindowTitle("发现新版本")
        self.resize(580, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel(f"{latest} 更新内容")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setObjectName("panelTitle")
        header.addWidget(title, 1)
        current = QLabel(f"当前版本 v{CURRENT_VERSION}")
        current.setProperty("muted", True)
        header.addWidget(current)
        layout.addLayout(header)

        view = ReleaseNotesView()
        view.setObjectName("releaseNotes")
        view.setReadOnly(True)
        view.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        if notes:
            features = QTextDocument.MarkdownFeature
            view.document().setMarkdown(notes, features.MarkdownDialectGitHub | features.MarkdownNoHTML)
            view.moveCursor(QTextCursor.MoveOperation.Start)
        else:
            view.setPlainText("暂时无法获取更新内容。请前往 GitHub 发布页查看完整说明。")
        layout.addWidget(view, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        later = button("稍后再说", "outline")
        later.clicked.connect(self.reject)
        actions.addWidget(later)
        download = button("前往 GitHub 下载", "primary")
        download.clicked.connect(self.accept)
        actions.addWidget(download)
        layout.addLayout(actions)


class KeywordDialog(QDialog):
    def __init__(self, parent, title, values, nanocore=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 500 if nanocore else 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)

        heading = QLabel(title)
        heading.setObjectName("panelTitle")
        layout.addWidget(heading)
        help_text = (
            "每条规则都需要满足。通配符只在单个真实核心名称内匹配，"
            "例如“元帅级*”或“*碎星*”。"
            if nanocore
            else "每个关键词都需要同时出现在对应的数据范围中。"
        )
        help_label = QLabel(help_text)
        help_label.setProperty("muted", True)
        help_label.setWordWrap(True)
        layout.addWidget(help_label)

        add_row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("输入规则后按回车")
        add_action = button("添加", "primary")
        add_action.clicked.connect(self.add_value)
        self.input.returnPressed.connect(self.add_value)
        add_row.addWidget(self.input, 1)
        add_row.addWidget(add_action)
        layout.addLayout(add_row)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("keywordList")
        self.list_widget.addItems(values)
        layout.addWidget(self.list_widget, 1)

        actions = QHBoxLayout()
        remove_action = button("删除所选", "outline")
        remove_action.clicked.connect(self.remove_selected)
        clear_action = button("全部清空", "outline")
        clear_action.clicked.connect(self.list_widget.clear)
        cancel_action = button("取消", "outline")
        cancel_action.clicked.connect(self.reject)
        save_action = button("保存规则", "primary")
        save_action.clicked.connect(self.accept)
        actions.addWidget(remove_action)
        actions.addWidget(clear_action)
        actions.addStretch()
        actions.addWidget(cancel_action)
        actions.addWidget(save_action)
        layout.addLayout(actions)

    def add_value(self):
        value = self.input.text().strip()
        existing = [self.list_widget.item(i).text() for i in range(self.list_widget.count())]
        if value and value not in existing:
            self.list_widget.addItem(value)
            self.input.clear()

    def remove_selected(self):
        for item in self.list_widget.selectedItems():
            self.list_widget.takeItem(self.list_widget.row(item))

    def values(self):
        return [self.list_widget.item(i).text() for i in range(self.list_widget.count())]


class ImplantRuleDialog(QDialog):
    def __init__(self, parent, rule=None):
        super().__init__(parent)
        self.setWindowTitle("植入体条件")
        self.resize(430, 300)
        rule = rule or {"name": "", "model": "全部", "lv": 0}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        heading = QLabel("植入体条件")
        heading.setObjectName("panelTitle")
        layout.addWidget(heading)

        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        self.name_input = QLineEdit(rule.get("name", ""))
        self.name_input.setPlaceholderText("留空表示任意名称")
        self.model_input = QComboBox()
        self.model_input.addItems(["全部", "实验型", "基础型", "标准型", "进阶型"])
        self.model_input.setCurrentText(rule.get("model", "全部"))
        self.level_input = QSpinBox()
        self.level_input.setRange(0, 999)
        self.level_input.setValue(int(rule.get("lv", 0)))
        form.addWidget(QLabel("名称包含"), 0, 0)
        form.addWidget(self.name_input, 0, 1)
        form.addWidget(QLabel("型号"), 1, 0)
        form.addWidget(self.model_input, 1, 1)
        form.addWidget(QLabel("最低等级"), 2, 0)
        form.addWidget(self.level_input, 2, 1)
        form.setColumnStretch(1, 1)
        layout.addLayout(form)
        note = QLabel("每条规则会分配到一个不同的植入体。")
        note.setProperty("muted", True)
        layout.addWidget(note)
        layout.addStretch()

        actions = QHBoxLayout()
        actions.addStretch()
        cancel_action = button("取消", "outline")
        cancel_action.clicked.connect(self.reject)
        save_action = button("保存", "primary")
        save_action.clicked.connect(self.accept)
        actions.addWidget(cancel_action)
        actions.addWidget(save_action)
        layout.addLayout(actions)

    def value(self):
        return {
            "name": self.name_input.text().strip(),
            "model": self.model_input.currentText(),
            "lv": self.level_input.value(),
        }


class ImplantRulesDialog(QDialog):
    def __init__(self, parent, rules):
        super().__init__(parent)
        self.setWindowTitle("植入体规则")
        self.resize(680, 480)
        self.rules = [dict(rule) for rule in rules]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)
        heading = QLabel("植入体规则")
        heading.setObjectName("panelTitle")
        layout.addWidget(heading)
        note = QLabel("所有规则需要同时满足，并且每条规则对应不同的植入体。")
        note.setProperty("muted", True)
        layout.addWidget(note)

        self.table = QTableWidget(0, 3)
        self.table.setObjectName("implantRules")
        self.table.setHorizontalHeaderLabels(["名称包含", "型号", "最低等级"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self.edit_rule)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        add_action = button("新增条件", "filter")
        add_action.clicked.connect(self.add_rule)
        edit_action = button("修改", "outline")
        edit_action.clicked.connect(self.edit_rule)
        remove_action = button("删除", "danger")
        remove_action.clicked.connect(self.remove_rule)
        cancel_action = button("取消", "outline")
        cancel_action.clicked.connect(self.reject)
        save_action = button("保存规则", "primary")
        save_action.clicked.connect(self.accept)
        actions.addWidget(add_action)
        actions.addWidget(edit_action)
        actions.addWidget(remove_action)
        actions.addStretch()
        actions.addWidget(cancel_action)
        actions.addWidget(save_action)
        layout.addLayout(actions)
        self.refresh()

    def refresh(self):
        self.table.setRowCount(len(self.rules))
        for row, rule in enumerate(self.rules):
            self.table.setItem(row, 0, QTableWidgetItem(rule.get("name") or "任意"))
            self.table.setItem(row, 1, QTableWidgetItem(rule.get("model", "全部")))
            self.table.setItem(row, 2, QTableWidgetItem(str(rule.get("lv", 0))))

    def add_rule(self):
        dialog = ImplantRuleDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.rules.append(dialog.value())
            self.refresh()

    def edit_rule(self):
        row = self.table.currentRow()
        if row < 0:
            return
        dialog = ImplantRuleDialog(self, self.rules[row])
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.rules[row] = dialog.value()
            self.refresh()
            self.table.selectRow(row)

    def remove_rule(self):
        row = self.table.currentRow()
        if row >= 0:
            del self.rules[row]
            self.refresh()


class MetricCard(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setProperty("metric", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)
        label = QLabel(title)
        label.setProperty("muted", True)
        self.value_label = QLabel("—")
        self.value_label.setObjectName("metricValue")
        layout.addWidget(label)
        layout.addWidget(self.value_label)

    def set_value(self, value):
        self.value_label.setText(display_value(value))


class CharacterDetailWidget(QFrame):
    open_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setProperty("card", True)
        self.setMinimumWidth(420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.account = None
        self.filters = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.name_label = QLabel("选择一个角色")
        self.name_label.setObjectName("detailName")
        self.id_label = QLabel("右侧会显示整理后的角色档案")
        self.id_label.setProperty("muted", True)
        title_box.addWidget(self.name_label)
        title_box.addWidget(self.id_label)
        header.addLayout(title_box, 1)
        self.open_button = button("打开藏宝阁", "outline")
        self.open_button.setVisible(False)
        self.open_button.clicked.connect(self.open_page)
        header.addWidget(self.open_button)
        layout.addLayout(header)

        metrics_layout = QGridLayout()
        metrics_layout.setSpacing(7)
        self.metrics = {}
        for index, key in enumerate(("价格", "技能点", "保险点", "洗点", "自由点")):
            metric = MetricCard(key)
            metrics_layout.addWidget(metric, index // 3, index % 3)
            self.metrics[key] = metric
        layout.addLayout(metrics_layout)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self._build_overview_tab()
        self._build_skills_tab()
        self._build_implants_tab()
        self._build_assets_tab()

    def _build_overview_tab(self):
        self.overview_scroll = QScrollArea()
        self.overview_scroll.setWidgetResizable(True)
        self.overview_content = QWidget()
        self.overview_layout = QVBoxLayout(self.overview_content)
        self.overview_layout.setContentsMargins(12, 12, 12, 12)
        self.overview_layout.setSpacing(10)
        self.overview_layout.addStretch()
        self.overview_scroll.setWidget(self.overview_content)
        self.tabs.addTab(self.overview_scroll, "概览")

    def _build_skills_tab(self):
        self.skills_tree = QTreeWidget()
        self.skills_tree.setHeaderLabels(["技能分类 / 技能", "数量或等级"])
        self.skills_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.skills_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.skills_tree.setAlternatingRowColors(True)
        self.tabs.addTab(self.skills_tree, "技能")

    def _build_implants_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        implant_title = QLabel("植入体")
        implant_title.setObjectName("sectionTitle")
        layout.addWidget(implant_title)
        self.implant_table = QTableWidget(0, 3)
        self.implant_table.setHorizontalHeaderLabels(["名称与型号", "等级", "通用元件"])
        implant_header = self.implant_table.horizontalHeader()
        implant_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        implant_header.resizeSection(0, 180)
        implant_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        implant_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.implant_table.verticalHeader().setVisible(False)
        self.implant_table.setAlternatingRowColors(True)
        self.implant_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.implant_table, 3)
        core_header = QHBoxLayout()
        core_header.setSpacing(2)
        self.core_title = QLabel("纳米核心")
        self.core_title.setObjectName("sectionTitle")
        core_header.addWidget(self.core_title)
        self.core_summary = QLabel()
        self.core_summary.setProperty("muted", True)
        self.core_summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.core_summary.setWordWrap(True)
        self.core_summary.setToolTip("同名核心可能有多个来源，总数按名称去重。")
        core_header.addWidget(self.core_summary, 1)
        layout.addLayout(core_header)
        self.core_list = QListWidget()
        self.core_list.setAlternatingRowColors(True)
        layout.addWidget(self.core_list, 2)
        self.tabs.addTab(tab, "植入体与核心")

    def _build_assets_tab(self):
        self.assets_tree = QTreeWidget()
        self.assets_tree.setObjectName("assets")
        self.assets_tree.setHeaderLabels(["资产", "数量 / 内容"])
        self.assets_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.assets_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.assets_tree.setAlternatingRowColors(True)
        self.tabs.addTab(self.assets_tree, "资产")

    def set_account(self, sn, account, filters):
        self.account = account
        self.filters = filters
        assets = account.get("精简资产数据", {})
        basic = assets.get("人物", {}).get("基础信息", {})
        currency = assets.get("货币", {})

        self.name_label.setText(account.get("真实昵称") or "未命名角色")
        self.id_label.setText(f"编号 {sn}  ·  {account.get('服务器') or '未知服务器'}")
        self.open_button.setVisible(bool(account.get("藏宝阁链接")))
        self.metrics["价格"].set_value(f"¥{float(account.get('价格', 0) or 0):,.0f}")
        self.metrics["技能点"].set_value(format_number(basic.get("技能点", 0)))
        self.metrics["保险点"].set_value(format_number(currency.get("保险点", 0)))
        self.metrics["洗点"].set_value(format_number(basic.get("洗点点数", 0)))
        self.metrics["自由点"].set_value(format_number(basic.get("自由技能点", 0)))

        self._populate_overview(account, assets)
        self._populate_skills(assets.get("技能", {}), filters.get("skill", []))
        self._populate_implants_and_cores(assets, filters)
        self._populate_assets(assets.get("资产", {}))

    def clear_account(self):
        self.account = None
        self.filters = {}
        self.name_label.setText("未选择角色")
        self.id_label.setText("当前检索没有可显示的角色")
        self.open_button.setVisible(False)
        for metric in self.metrics.values():
            metric.set_value(None)

        clear_layout(self.overview_layout)
        hint = QLabel("调整筛选条件后重新检索")
        hint.setProperty("muted", True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.overview_layout.addWidget(hint)
        self.overview_layout.addStretch()
        self.skills_tree.clear()
        self.implant_table.setRowCount(0)
        self.core_title.setText("纳米核心")
        self.core_summary.clear()
        self.core_list.clear()
        self.assets_tree.clear()
        self.tabs.setCurrentIndex(0)

    def _detail_section(self, title, mapping):
        section = QFrame()
        section.setProperty("detailSection", True)
        layout = QVBoxLayout(section)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(9)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        items = list(mapping.items())
        for index, (key, value) in enumerate(items):
            pair_column = index % 2
            row = index // 2
            label = QLabel(str(key))
            label.setProperty("muted", True)
            value_label = QLabel(display_value(value))
            value_label.setProperty("value", True)
            value_label.setWordWrap(True)
            grid.addWidget(label, row, pair_column * 2)
            grid.addWidget(value_label, row, pair_column * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addLayout(grid)
        return section

    def _populate_overview(self, account, assets):
        clear_layout(self.overview_layout)
        basic = dict(assets.get("人物", {}).get("基础信息", {}))
        basic.pop("技能点", None)
        basic.pop("洗点点数", None)
        basic.pop("自由技能点", None)
        listing = {
            "服务器": account.get("服务器"),
            "在售状态": account.get("在售状态", "在售"),
            "AUR": account.get("AUR"),
            "PLEX": account.get("PLEX"),
            "最后更新": account.get("抓取时间"),
        }
        self.overview_layout.addWidget(self._detail_section("交易信息", listing))
        if basic:
            self.overview_layout.addWidget(self._detail_section("角色信息", basic))
        cognition = assets.get("人物", {}).get("认知神经科学", {})
        if cognition:
            self.overview_layout.addWidget(self._detail_section("认知神经科学", cognition))
        currency = assets.get("货币", {})
        if currency:
            self.overview_layout.addWidget(self._detail_section("货币与积分", currency))
        self.overview_layout.addStretch()

    def _populate_skills(self, skills, keywords):
        self.skills_tree.clear()
        match_color = QColor("#F7E7A9")
        for category, entries in skills.items():
            parent = QTreeWidgetItem([str(category), f"{len(entries)} 项"])
            parent.setFont(0, QFont("Microsoft YaHei UI", 10, QFont.Weight.DemiBold))
            self.skills_tree.addTopLevelItem(parent)
            for skill in entries:
                child = QTreeWidgetItem([str(skill), ""])
                if keywords and any(keyword.lower() in str(skill).lower() for keyword in keywords):
                    child.setBackground(0, match_color)
                parent.addChild(child)
        if self.skills_tree.topLevelItemCount():
            self.skills_tree.topLevelItem(0).setExpanded(True)

    def _populate_implants_and_cores(self, assets, filters):
        implants = assets.get("人物", {}).get("植入体", [])
        rules = filters.get("imp", [])
        self.implant_table.setRowCount(len(implants))
        for row, implant in enumerate(implants):
            values = [
                implant.get("名称", "—"),
                str(implant.get("等级", "—")),
                implant.get("通用元件", "无"),
            ]
            matched = bool(rules and any(implant_matches_rule(implant, rule) for rule in rules))
            for column, value in enumerate(values):
                item = QTableWidgetItem(display_value(value))
                item.setToolTip(display_value(value))
                if matched:
                    item.setBackground(QColor("#DCEAF4"))
                self.implant_table.setItem(row, column, item)

        self.core_list.clear()
        cores = nanocore_sources(assets)
        self.core_title.setText(f"纳米核心（{len(cores)} 种）")
        counts = Counter(source for sources in cores.values() for source in sources)
        self.core_summary.setText(" · ".join(
            f"{source}\u00a0{count}" for source, count in counts.items()
        ))
        core_rules = filters.get("nanocore", [])
        for core_name, sources in cores.items():
            item = QListWidgetItem(f"{core_name}  ·  {' / '.join(sources)}")
            item.setToolTip(item.text())
            if matches_any_wildcard(core_rules, core_name):
                item.setBackground(QColor("#CFE8E3"))
            self.core_list.addItem(item)
        if not self.core_list.count():
            self.core_list.addItem("未发现可识别的纳米核心")

    def _populate_assets(self, assets):
        self.assets_tree.clear()
        for key, value in assets.items():
            item = QTreeWidgetItem([str(key), ""])
            item.setFont(0, QFont("Microsoft YaHei UI", 10, QFont.Weight.DemiBold))
            self.assets_tree.addTopLevelItem(item)
            self._append_asset_nodes(item, value)
        if self.assets_tree.topLevelItemCount():
            self.assets_tree.topLevelItem(0).setExpanded(True)

    def _append_asset_nodes(self, parent, value):
        if isinstance(value, dict):
            for key, child_value in value.items():
                if isinstance(child_value, (dict, list)):
                    child = QTreeWidgetItem([str(key), ""])
                    parent.addChild(child)
                    self._append_asset_nodes(child, child_value)
                else:
                    parent.addChild(QTreeWidgetItem([str(key), display_value(child_value)]))
        elif isinstance(value, list):
            for child_value in value:
                if isinstance(child_value, (dict, list)):
                    child = QTreeWidgetItem(["项目", ""])
                    parent.addChild(child)
                    self._append_asset_nodes(child, child_value)
                else:
                    parent.addChild(QTreeWidgetItem([display_value(child_value), ""]))
        else:
            parent.setText(1, display_value(value))

    def open_page(self):
        if self.account and self.account.get("藏宝阁链接"):
            self.open_requested.emit(self.account["藏宝阁链接"])


class CrawlWorker(QThread):
    log = Signal(str, str)

    def __init__(self, max_scrolls, stop_event, parent=None):
        super().__init__(parent)
        self.max_scrolls = max_scrolls
        self.stop_event = stop_event
        self.result = None

    def run(self):
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.connect_over_cdp("http://localhost:9222")
                if not browser.contexts:
                    raise scan.ScanError("Chrome 中没有可用页面")
                context = browser.contexts[0]
                page = next((page for page in context.pages if "/cgi/mweb/pl" in page.url), None)
                if page is None:
                    page = context.new_page()
                    self.log.emit("正在打开藏宝阁商品列表", "")
                    page.goto("https://evem.cbg.163.com/cgi/mweb/pl", wait_until="domcontentloaded")
                    if self.stop_event.wait(1):
                        self.result = scan.ScanResult(True, stopped=True, message="任务已停止")
                        return

            self.result = scan.run_scan(
                self.max_scrolls,
                db_file=DB_FILE,
                logger=lambda message: self.log.emit(str(message), ""),
                stop_event=self.stop_event,
            )
        except Exception as exc:
            self.result = scan.ScanResult(
                False,
                stopped=self.stop_event.is_set(),
                message=f"连接藏宝阁失败，请检查调试浏览器（{scan.error_summary(exc)}）",
            )
            self.log.emit(self.result.message, "error")


class EveSearchApp(QMainWindow):
    update_found = Signal(str, str)

    # 兼容既有调用，同时让筛选逻辑保持可独立测试。
    _safe_int = staticmethod(safe_int)
    _match_wildcard = staticmethod(match_wildcard)
    _nanocore_candidates = staticmethod(nanocore_candidates)
    _matching_nanocores = staticmethod(matching_nanocores)
    _implants_match_rules = staticmethod(implants_match_rules)
    _parse_version = staticmethod(parse_version)
    _version_gt = staticmethod(version_gt)

    def __init__(self, *, check_updates=True):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1520, 930)
        self.setMinimumSize(1180, 760)

        self.all_data = {}
        self._db_revision = None
        self.filtered_data = {}
        self.filter_lists = {"skill": [], "global": [], "imp": [], "nanocore": []}
        self.rule_summaries = {}
        self.stop_event = threading.Event()
        self.crawl_worker = None
        self._close_after_crawl = False
        self.log_lines = []

        self.build_ui()
        self.do_search()
        self.update_found.connect(self.prompt_update)
        if check_updates:
            self.check_for_updates()

    def build_ui(self):
        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self.build_top_bar())

        workspace = QWidget()
        workspace_layout = QHBoxLayout(workspace)
        workspace_layout.setContentsMargins(18, 16, 18, 16)
        workspace_layout.setSpacing(14)
        workspace_layout.addWidget(self.build_filter_panel())

        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        content_splitter.setChildrenCollapsible(False)
        content_splitter.addWidget(self.build_results_panel())
        self.detail_panel = CharacterDetailWidget()
        self.detail_panel.open_requested.connect(webbrowser.open)
        content_splitter.addWidget(self.detail_panel)
        content_splitter.setSizes([680, 570])
        workspace_layout.addWidget(content_splitter, 1)
        root_layout.addWidget(workspace, 1)
        self.setCentralWidget(root)

        status = QStatusBar()
        status.showMessage("就绪")
        self.setStatusBar(status)
        self.build_log_dock()

    def build_top_bar(self):
        top = QFrame()
        top.setObjectName("topBar")
        top.setFixedHeight(82)
        layout = QHBoxLayout(top)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("EVE藏宝阁检索工具")
        title.setObjectName("appTitle")
        subtitle = QLabel("by SakikoTogawa0214")
        subtitle.setObjectName("appSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)
        layout.addStretch()

        self.data_chip = QLabel("本地数据 0")
        self.data_chip.setProperty("chip", True)
        self.browser_chip = QLabel("浏览器未检测")
        self.browser_chip.setProperty("chip", True)
        log_button = button("运行日志", "header")
        log_button.clicked.connect(self.toggle_log)
        layout.addWidget(self.data_chip)
        layout.addWidget(self.browser_chip)
        layout.addWidget(log_button)
        return top

    def build_filter_panel(self):
        panel = QFrame()
        panel.setProperty("card", True)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(17, 16, 17, 16)
        layout.setSpacing(7)

        title = QLabel("筛选条件")
        title.setObjectName("panelTitle")
        note = QLabel("所有已设置条件均需同时满足")
        note.setProperty("muted", True)
        layout.addWidget(title)
        layout.addWidget(note)

        numeric_grid = QGridLayout()
        numeric_grid.setHorizontalSpacing(9)
        numeric_grid.setVerticalSpacing(7)
        self.price_input = self.add_numeric_field(numeric_grid, 0, 0, "最高价格")
        self.skill_input = self.add_numeric_field(numeric_grid, 0, 1, "最低技能点（万）")
        self.insurance_input = self.add_numeric_field(numeric_grid, 1, 0, "最低保险点")
        self.reset_input = self.add_numeric_field(numeric_grid, 1, 1, "最低洗点（万）")
        self.free_input = self.add_numeric_field(numeric_grid, 2, 0, "最低自由点（万）", span=2)
        layout.addLayout(numeric_grid)

        rule_title = QLabel("关键词与资产规则")
        rule_title.setObjectName("sectionTitle")
        layout.addWidget(rule_title)
        self.add_rule_row(layout, "skill", "技能关键词", self.edit_skill_rules)
        self.add_rule_row(layout, "global", "全局包含", self.edit_global_rules)
        self.add_rule_row(layout, "imp", "植入体规则", self.edit_implant_rules)
        self.add_rule_row(layout, "nanocore", "纳米核心", self.edit_nanocore_rules)

        search_button = button("开始检索", "primary")
        search_button.setMinimumHeight(44)
        search_button.clicked.connect(self.do_search)
        reset_button = button("清空全部条件", "outline")
        reset_button.clicked.connect(self.reset_filters)
        layout.addWidget(search_button)
        layout.addWidget(reset_button)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("color:#DDE3E7;")
        layout.addWidget(divider)

        data_title = QLabel("在售数据")
        data_title.setObjectName("sectionTitle")
        layout.addWidget(data_title)
        self.crawl_status = QLabel("尚未运行更新任务")
        self.crawl_status.setProperty("muted", True)
        self.crawl_status.setWordWrap(True)
        layout.addWidget(self.crawl_status)

        browser_button = button("检测浏览器", "outline")
        browser_button.clicked.connect(self.check_browser)
        self.update_button = button("更新数据")
        self.update_button.clicked.connect(self.start_crawl)
        self.stop_button = button("停止任务", "danger")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_crawl)
        data_actions = QHBoxLayout()
        data_actions.setSpacing(7)
        data_actions.addWidget(browser_button, 1)
        data_actions.addWidget(self.update_button, 1)
        layout.addLayout(data_actions)
        layout.addWidget(self.stop_button)
        layout.addStretch()
        panel.setMinimumHeight(panel.sizeHint().height())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(300)
        scroll.setMaximumWidth(340)
        scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        scroll.setWidget(panel)
        return scroll

    def add_numeric_field(self, grid, row, column, label, span=1):
        box = QWidget()
        box.setMinimumHeight(58)
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(4)
        text = QLabel(label)
        text.setProperty("muted", True)
        field = QLineEdit()
        field.setPlaceholderText("不限")
        field.returnPressed.connect(self.do_search)
        box_layout.addWidget(text)
        box_layout.addWidget(field)
        grid.addWidget(box, row, column, 1, span)
        return field

    def add_rule_row(self, parent_layout, key, label, callback):
        row = QFrame()
        row.setProperty("ruleRow", True)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(9, 6, 7, 6)
        row_layout.setSpacing(8)
        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        title = QLabel(label)
        title.setProperty("value", True)
        summary = QLabel("未设置")
        summary.setProperty("muted", True)
        text_box.addWidget(title)
        text_box.addWidget(summary)
        row_layout.addLayout(text_box, 1)
        edit_button = button("编辑", "filter")
        edit_button.clicked.connect(callback)
        row_layout.addWidget(edit_button)
        parent_layout.addWidget(row)
        self.rule_summaries[key] = summary

    def build_results_panel(self):
        panel = QFrame()
        panel.setProperty("card", True)
        panel.setMinimumWidth(380)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 13, 16, 11)
        title = QLabel("检索结果")
        title.setObjectName("panelTitle")
        self.result_badge = QLabel("0 条")
        self.result_badge.setProperty("badge", True)
        header_layout.addWidget(title)
        header_layout.addWidget(self.result_badge)
        header_layout.addStretch()
        layout.addWidget(header)

        self.result_table = QTableWidget(0, 7)
        self.result_table.setObjectName("results")
        self.result_table.setHorizontalHeaderLabels(
            ["角色", "价格", "技能点", "保险点", "洗点", "自由点", "编号"]
        )
        self.result_table.verticalHeader().setVisible(False)
        self.result_table.setAlternatingRowColors(True)
        self.result_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.result_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.result_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.result_table.setSortingEnabled(True)
        self.result_table.itemSelectionChanged.connect(self.show_selected_account)
        self.result_table.itemDoubleClicked.connect(lambda _item: self.open_selected_account())
        layout.addWidget(self.result_table, 1)
        return panel

    def build_log_dock(self):
        self.log_dock = QDockWidget("运行日志", self)
        self.log_dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.log_view = QTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_dock.setWidget(self.log_view)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.log_dock)
        self.log_dock.hide()

    def load_data(self, show_error=True):
        try:
            # 抓取程序按批次原子替换文件。连续检索时复用同一版本，换库后再读取。
            try:
                info = os.stat(DB_FILE)
                revision = (DB_FILE, info.st_ino, info.st_mtime_ns, info.st_size)
            except FileNotFoundError:
                revision = (DB_FILE, None)
            if revision != self._db_revision:
                self.all_data = scan.load_database(DB_FILE)
                self._db_revision = revision
            return True
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            if show_error:
                QMessageBox.critical(self, "无法读取数据", f"数据库读取失败：{exc}")
            return False

    def parse_numeric_filters(self):
        def number(field, multiplier=1, as_float=False):
            text = field.text().strip().replace(",", "")
            if not text:
                return float("inf") if as_float else 0
            value = float(text) if as_float else int(text)
            if value < 0 or (as_float and not math.isfinite(value)):
                raise ValueError
            return value * multiplier

        return NumericFilters(
            max_price=number(self.price_input, as_float=True),
            min_skill_points=number(self.skill_input, 10000),
            min_insurance=number(self.insurance_input),
            min_reset_points=number(self.reset_input, 10000),
            min_free_points=number(self.free_input, 10000),
        )

    def do_search(self):
        try:
            numeric = self.parse_numeric_filters()
        except ValueError:
            QMessageBox.warning(self, "输入有误", "数值条件必须是大于或等于 0 的数字。")
            return False
        if not self.load_data(show_error=True):
            return False

        self.filtered_data, stats = filter_records(
            self.all_data, numeric, self.filter_lists
        )
        self.populate_results()
        self.result_badge.setText(f"{stats.matched} 条")
        self.data_chip.setText(f"本地 {stats.total} · 在售 {stats.active}")
        self.statusBar().showMessage(
            f"已检索 {stats.active} 条在售数据，找到 {stats.matched} 条符合条件的记录"
        )
        if stats.invalid:
            self.append_log(f"检索时跳过 {stats.invalid} 条格式异常记录", "warning")
        return True

    def populate_results(self):
        # 可见表格逐格更新时，ResizeToContents 会反复测量整列。
        # blockSignals 只屏蔽选择信号，填表期间还需暂停自动列宽。
        header = self.result_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.result_table.blockSignals(True)
        try:
            # 清除旧检索留下的当前行；否则新结果也只有第 0 行时不会触发选中事件。
            self.result_table.setSortingEnabled(False)
            self.result_table.clearSelection()
            self.result_table.setCurrentCell(-1, -1)
            self.result_table.clearContents()
            self.result_table.setRowCount(len(self.filtered_data))
            for row, (sn, account) in enumerate(self.filtered_data.items()):
                assets = account.get("精简资产数据", {})
                basic = assets.get("人物", {}).get("基础信息", {})
                currency = assets.get("货币", {})
                price = float(account.get("价格", 0) or 0)
                values = [
                    QTableWidgetItem(account.get("真实昵称") or "未命名角色"),
                    NumericItem(f"¥{price:,.0f}", price),
                    NumericItem(format_number(basic.get("技能点", 0)), safe_int(basic.get("技能点", 0))),
                    NumericItem(format_number(currency.get("保险点", 0)), safe_int(currency.get("保险点", 0))),
                    NumericItem(format_number(basic.get("洗点点数", 0)), safe_int(basic.get("洗点点数", 0))),
                    NumericItem(format_number(basic.get("自由技能点", 0)), safe_int(basic.get("自由技能点", 0))),
                    QTableWidgetItem(sn),
                ]
                values[0].setData(Qt.ItemDataRole.UserRole, sn)
                for column, item in enumerate(values):
                    if 1 <= column <= 5:
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.result_table.setItem(row, column, item)
            self.result_table.setSortingEnabled(True)
            if self.result_table.rowCount():
                self.result_table.setCurrentCell(0, 0)
                self.result_table.selectRow(0)
        finally:
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            self.result_table.blockSignals(False)

        if self.result_table.rowCount():
            self.show_selected_account()
        else:
            self.detail_panel.clear_account()

    def show_selected_account(self):
        row = self.result_table.currentRow()
        if row < 0:
            return
        name_item = self.result_table.item(row, 0)
        if not name_item:
            return
        sn = name_item.data(Qt.ItemDataRole.UserRole)
        account = self.filtered_data.get(sn)
        if account:
            self.detail_panel.set_account(sn, account, self.filter_lists)

    def open_selected_account(self):
        row = self.result_table.currentRow()
        if row < 0:
            return
        sn = self.result_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        url = self.filtered_data.get(sn, {}).get("藏宝阁链接")
        if url:
            webbrowser.open(url)

    def update_rule_summary(self, key):
        values = self.filter_lists[key]
        if key == "imp":
            parts = [
                f"{rule.get('name') or '任意'} / {rule.get('model')} / Lv{rule.get('lv')}"
                for rule in values
            ]
        else:
            parts = [str(value) for value in values]
        full = " AND ".join(parts) if parts else "未设置"
        self.rule_summaries[key].setText(compact_text(full, 27))
        self.rule_summaries[key].setToolTip(full if parts else "")

    def edit_keyword_rules(self, key, title, nanocore=False):
        dialog = KeywordDialog(self, title, self.filter_lists[key], nanocore=nanocore)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.filter_lists[key] = dialog.values()
            self.update_rule_summary(key)

    def edit_skill_rules(self):
        self.edit_keyword_rules("skill", "技能关键词")

    def edit_global_rules(self):
        self.edit_keyword_rules("global", "全局包含")

    def edit_nanocore_rules(self):
        self.edit_keyword_rules("nanocore", "纳米核心规则", nanocore=True)

    def edit_implant_rules(self):
        dialog = ImplantRulesDialog(self, self.filter_lists["imp"])
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.filter_lists["imp"] = dialog.rules
            self.update_rule_summary("imp")

    def reset_filters(self):
        for field in (
            self.price_input,
            self.skill_input,
            self.insurance_input,
            self.reset_input,
            self.free_input,
        ):
            field.clear()
        self.filter_lists = {"skill": [], "global": [], "imp": [], "nanocore": []}
        for key in self.filter_lists:
            self.update_rule_summary(key)
        self.do_search()

    def check_browser(self):
        try:
            response = requests.get("http://localhost:9222/json", timeout=2)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, (list, dict)):
                raise ValueError("调试端口返回内容无效")
            self.browser_chip.setText("浏览器已连接")
            self.statusBar().showMessage("Chrome 调试环境可用")
            QMessageBox.information(self, "浏览器已就绪", "已连接 Chrome 调试环境，可以更新在售数据。")
            return True
        except (requests.RequestException, ValueError):
            self.browser_chip.setText("浏览器未连接")
            answer = QMessageBox.question(
                self,
                "浏览器未连接",
                "没有检测到调试模式下的 Chrome。是否现在启动？\n\n启动后请在新窗口中完成藏宝阁登录。",
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.launch_chrome()
            return False

    def launch_chrome(self):
        candidates = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        path = next((candidate for candidate in candidates if candidate and os.path.exists(candidate)), None)
        if not path:
            QMessageBox.warning(self, "未找到 Chrome", "请安装 Google Chrome 后重试。")
            return
        subprocess.Popen(
            [
                path,
                "--remote-debugging-port=9222",
                f"--user-data-dir={os.path.join(BASE_DIR, 'cbg_chrome_profile')}",
                "https://evem.cbg.163.com",
            ],
            shell=False,
        )
        self.browser_chip.setText("浏览器启动中")

    def start_crawl(self):
        if self.crawl_worker is not None:
            QMessageBox.information(self, "任务运行中", "当前更新任务尚未结束。")
            return
        answer = QMessageBox.question(
            self,
            "更新在售数据",
            "请确认已在调试浏览器中登录藏宝阁。\n\n完整扫描会刷新账号并标记下架记录。是否继续？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        max_scrolls, accepted = QInputDialog.getInt(
            self,
            "扫描深度",
            "滚动次数（0 表示扫描至列表底部）：",
            0,
            0,
            100000,
        )
        if not accepted:
            return

        self.stop_event.clear()
        self.update_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.crawl_status.setText("正在更新在售数据…")
        self.log_dock.show()
        self.append_log("开始更新在售数据")
        self.crawl_worker = CrawlWorker(max_scrolls, self.stop_event, self)
        self.crawl_worker.log.connect(self.append_log)
        self.crawl_worker.finished.connect(self._crawl_finished)
        self.crawl_worker.start()

    def stop_crawl(self):
        if self.crawl_worker and self.crawl_worker.isRunning():
            self.stop_event.set()
            self.stop_button.setEnabled(False)
            self.crawl_status.setText("正在安全停止并保存当前批次…")
            self.append_log("已请求停止任务", "warning")

    def _crawl_finished(self):
        # 收到 finished 后才允许下一轮复用 stop_event 或销毁窗口。
        result = self.crawl_worker.result
        self.crawl_worker.deleteLater()
        self.crawl_worker = None
        if self._close_after_crawl:
            if not result.success:
                QMessageBox.critical(self, "更新失败", result.message or "抓取任务未完成。")
            self.close()
            return
        self.finish_crawl(result)

    def finish_crawl(self, result):
        self.update_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        summary = f"新增 {result.added}，刷新 {result.updated}"
        if result.retained_assets:
            summary += f"，其中 {result.retained_assets} 条沿用上次资产"
        if result.withdrawn:
            summary += f"，卖家取回 {result.withdrawn}"
        summary += f"，失败 {result.failed}"
        if not result.success:
            if result.processed or result.withdrawn:
                self.do_search()
            self.crawl_status.setText(f"更新未完成：{summary}")
            reason = result.message or "抓取任务未完成。"
            QMessageBox.critical(self, "更新未完成", f"{reason}\n{summary}")
            return
        if not self.do_search():
            self.crawl_status.setText("更新已结束，检索结果未刷新")
            self.append_log("检索结果未刷新，请检查数据或筛选条件后重新检索。", "warning")
            return
        if result.stopped:
            self.crawl_status.setText("任务已停止，已完成批次已保存")
            self.statusBar().showMessage("抓取任务已停止")
        elif result.failed or result.retained_assets:
            self.crawl_status.setText(f"部分更新：{summary}")
            self.append_log(f"部分更新：{summary}", "warning")
            note = result.message if result.failed else "部分商品的资产未能刷新，请稍后重试。"
            QMessageBox.warning(self, "部分更新", f"{note}\n{summary}")
        else:
            self.crawl_status.setText(f"最近一次更新完成：{summary}")
            self.append_log(f"更新完成：{summary}", "success")
            QMessageBox.information(self, "更新完成", summary)

    def append_log(self, message, level=""):
        message = str(message).strip()
        if not message:
            return
        color = {
            "error": "#F3A7A7",
            "warning": "#E8C27C",
            "success": "#8BCBAD",
        }.get(level, "#D9E4E8")
        line = f"{time.strftime('%H:%M:%S')}  {message}"
        self.log_lines.append(line)
        self.log_view.append(
            f'<span style="color:#7F959F">{time.strftime("%H:%M:%S")}</span>'
            f'&nbsp;&nbsp;<span style="color:{color}">{html.escape(message)}</span>'
        )

    def toggle_log(self):
        self.log_dock.setVisible(not self.log_dock.isVisible())

    def check_for_updates(self):
        def worker():
            latest, notes = self.fetch_latest_release()
            if latest and version_gt(latest, CURRENT_VERSION):
                self.update_found.emit(latest, notes or self.fetch_changelog(latest))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def fetch_latest_release():
        try:
            response = requests.get(
                f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                headers={"User-Agent": "EVECBG-SearchPlus"},
                timeout=8,
            )
            if response.status_code == 200:
                release = response.json()
                if isinstance(release, dict):
                    tag, body = release.get("tag_name"), release.get("body")
                    if isinstance(tag, str) and len(tag) <= 64 and parse_version(tag):
                        return tag.strip(), body.strip() if isinstance(body, str) else ""
        except (requests.RequestException, OSError, ValueError):
            pass

        # GitHub API 限流或不可用时，沿用原有的 Git 标签检查。
        try:
            result = subprocess.run(
                ["git", "ls-remote", "--tags", f"https://github.com/{GITHUB_REPO}.git"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            best_tag = None
            best_version = None
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    if "\trefs/tags/" not in line:
                        continue
                    tag = line.split("\trefs/tags/", 1)[1]
                    if len(tag) > 64 or tag.endswith("^{}"):
                        continue
                    parsed = parse_version(tag)
                    if parsed and (best_version is None or parsed > best_version):
                        best_tag, best_version = tag, parsed
            return best_tag, ""
        except (OSError, subprocess.SubprocessError):
            return None, ""

    @staticmethod
    def fetch_changelog(tag):
        version = tag.lstrip("vV")
        try:
            response = requests.get(
                f"https://raw.githubusercontent.com/{GITHUB_REPO}/{tag}/CHANGELOGV{version}.md",
                timeout=8,
            )
            if response.status_code == 200:
                return response.content.decode("utf-8-sig").strip()
        except (requests.RequestException, OSError, ValueError):
            pass
        return ""

    def prompt_update(self, latest, notes):
        if UpdateDialog(self, latest, notes).exec() == QDialog.DialogCode.Accepted:
            webbrowser.open(f"{GITHUB_PAGE}/releases/tag/{latest}")

    def closeEvent(self, event):
        if self.crawl_worker is not None:
            event.ignore()
            if not self._close_after_crawl:
                self._close_after_crawl = True
                self.stop_crawl()
                self.crawl_status.setText("正在停止更新，保存完成后自动退出…")
            return
        event.accept()


def main():
    smoke_test = "--smoke-test" in sys.argv
    if smoke_test:
        # 在打包后的 Python 中验证 TLS 初始化和 Requests 的 CA 文件，无需联网。
        try:
            ssl.create_default_context(cafile=requests.certs.where())
        except OSError:
            return 2
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    window = EveSearchApp(check_updates=not smoke_test)
    window.show()
    if smoke_test:
        QTimer.singleShot(250, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
