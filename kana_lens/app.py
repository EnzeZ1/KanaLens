"""Qt desktop UI. Only explicit lookup actions send selected text/image bytes."""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import os
from pathlib import Path
import sys
import threading
import time
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSystemTrayIcon, QVBoxLayout,
    QWidget,
)

from . import __version__
from .capture import SelectionOverlay, image_to_png
from .i18n import tr
from .instances import find_existing_instances
from .lookup import KanaLensError, LookupClient, LookupResult, WordEntry, validate_settings
from .platform_windows import WindowsHotkeys
from .settings import AppSettings, ConfigStore
from .vocabulary import collect_result, export_vocabulary


STYLE = """
QWidget { font-family: 'Segoe UI', 'Microsoft YaHei UI', 'Noto Sans CJK SC';
          font-size: 13px; color: #243834; }
QMainWindow, QDialog { background: #f5f6f2; }
QWidget#body { background: #f5f6f2; }
QLabel { background: transparent; }
QLabel#brand { font-size: 24px; font-weight: 700; color: #164b40; }
QLabel#subtitle { color: #75847d; font-size: 12px; }
QLabel#eyebrow { color: #518d7d; font-size: 11px; font-weight: 600; }
QLabel#reading { color: #15836c; font-size: 19px; font-weight: 600; }
QLabel#word { color: #183c32; font-size: 27px; font-weight: 600; }
QLabel#meaning { font-size: 15px; color: #314b42; }
QLabel#sentence { font-size: 16px; line-height: 1.5; }
QLabel#muted { color: #78867e; font-size: 12px; }
QLabel#note { color: #7e6535; font-size: 12px; }
QFrame#card { background: #ffffff; border: 1px solid #e0e7df; border-radius: 14px; }
QFrame#context { background: #eaf0e9; border: none; border-radius: 12px; }
QFrame#example { background: #f6f8f3; border: none; border-radius: 10px; }
QPushButton { background: #ffffff; border: 1px solid #dce4db; border-radius: 8px;
              padding: 8px 12px; font-weight: 500; }
QPushButton:hover { background: #edf3ed; border-color: #acc4b7; }
QPushButton:pressed { background: #dce9e0; }
QPushButton:disabled { color: #9aa69f; background: #eff1ed; border-color: #e4e8e1; }
QPushButton#primary { color: #ffffff; background: #237c65; border: 1px solid #237c65; }
QPushButton#primary:hover { background: #196650; }
QPushButton#primary:disabled { background: #8eb5a8; border-color: #8eb5a8; }
QPushButton#quiet { background: transparent; border: none; padding: 5px 8px; color: #6d8176; }
QLineEdit, QSpinBox { background: #ffffff; border: 1px solid #d9e1d8;
                     border-radius: 8px; padding: 8px; selection-background-color: #a7d4c0; }
QLineEdit:focus, QSpinBox:focus { border-color: #3b9c7d; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 7px; margin: 3px; }
QScrollBar::handle:vertical { background: #cbd6cc; border-radius: 3px; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QProgressBar { border: none; background: #e3ece2; height: 3px; border-radius: 1px; }
QProgressBar::chunk { background: #3e9e7c; }
QToolTip { color: #ffffff; background: #25483c; border: none; padding: 6px; }
"""

WINDOW_TITLE = f"Kana Lens v{__version__}"


def label(text: str, name: str = "", selectable: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(True)
    # Model and OCR text are data, including any '<...>' strings in a game.
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#237c65"))
    painter.drawRoundedRect(1, 1, 62, 62, 17, 17)
    painter.setPen(QColor("#ffffff"))
    font = QFont("Yu Gothic", 31)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "あ")
    painter.end()
    return QIcon(pixmap)


def demo_result(language: str = "zh") -> LookupResult:
    english = language == "en"
    return LookupResult(
        recognized_text="この先は危険だ。油断するな。",
        sentence_reading="このさきはきけんだ。ゆだんするな。",
        translation_zh="It's dangerous ahead. Don't let your guard down." if english else "前面很危险。别掉以轻心。",
        words=(WordEntry(
            surface="油断", reading="ゆだん",
            meaning_zh="Carelessness; letting your guard down; being off guard." if english else "疏忽大意；掉以轻心；放松警惕。",
            base_form="油断する",
            example_ja="簡単な問題でも、油断しないでください。",
            example_reading="かんたんなもんだいでも、ゆだんしないでください。",
            example_zh="Even if the question is easy, please don't let your guard down." if english else "即使是简单的题目，也请不要掉以轻心。",
        ),),
        note=("油断するな uses dictionary-form verb + な to say 'don't'. "
              "This direct prohibition is common in game dialogue.") if english else
             "「油断するな」是禁止表达：动词原形 + な。语气直接，游戏台词里很常见。",
        uncertain=False,
        language=language,
    )


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, api_key: str, parent=None):
        super().__init__(parent)
        self.language = settings.language
        self.setWindowTitle(self.t("Kana Lens · 设置"))
        self.setMinimumWidth(560 if self.language == "en" else 485)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.addWidget(label(self.t("连接你的视觉模型"), "brand"))
        layout.addWidget(label(self.t("填一次即可。每次查询会将选中的截图或输入文字发送到这里。"), "muted"))
        form = QFormLayout()
        form.setSpacing(10)
        self.endpoint = QLineEdit(settings.base_url)
        self._original_endpoint = settings.base_url.strip().rstrip("/")
        self.model = QLineEdit(settings.model)
        self.key = QLineEdit(api_key)
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(self.t("API Key；本机服务可留空"))
        self.endpoint.textEdited.connect(self._endpoint_edited)
        self.remember = QCheckBox(self.t("在这台电脑上记住 Key（Windows 用户加密）"))
        self.remember.setChecked(settings.remember_key and sys.platform == "win32")
        self.remember.setEnabled(sys.platform == "win32")
        self.language_input = QComboBox()
        self.language_input.addItem("中文", "zh")
        self.language_input.addItem("English", "en")
        self.language_input.setCurrentIndex(self.language_input.findData(settings.language))
        self.language_input.setToolTip(self.t("界面和解释语言"))
        form.addRow(self.t("语言 / Language"), self.language_input)
        form.addRow(self.t("API 地址"), self.endpoint)
        form.addRow(self.t("模型名称"), self.model)
        form.addRow("API Key", self.key)
        form.addRow("", self.remember)
        layout.addLayout(form)
        layout.addWidget(label(self.t(
            "默认使用 gpt-6-luna，需可用的 API 额度。也可填写支持图片输入的兼容接口。\n"
            "本地服务示例：http://127.0.0.1:11434/v1；模型需自行安装并支持视觉。\n"
            "只保存设置和你主动收藏的生词；截图不写入文件。"), "muted"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(self.t("保存设置"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self.t("取消"))
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def t(self, source: str, **values: object) -> str:
        return tr(self.language, source, **values)

    def _endpoint_edited(self, text: str) -> None:
        # A key belongs to the selected service. Changing that address requires
        # an explicit new key instead of forwarding the previously saved one.
        if text.strip().rstrip("/") != self._original_endpoint:
            self.key.clear()

    def _validate(self) -> None:
        try:
            # Preferences (including language and offline examples) can be saved
            # before API setup. Actual lookups still require a ready client.
            validate_settings(self.endpoint.text().strip(), self.model.text().strip(), self.key.text().strip(),
                              language=self.language_input.currentData())
        except (KanaLensError, ValueError) as exc:
            QMessageBox.warning(self, self.t("请检查设置"), str(exc))
            return
        self.accept()

    def values(self) -> AppSettings:
        return AppSettings(base_url=self.endpoint.text().strip(), model=self.model.text().strip(),
                           remember_key=self.remember.isChecked(), language=self.language_input.currentData())


class FloatingButton(QWidget):
    clicked = Signal()
    menu_requested = Signal(QPoint)

    def __init__(self, language: str = "zh"):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(54, 54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_language(language)
        self.origin: QPoint | None = None
        self.start_pos = QPoint()
        self.dragged = False

    def set_language(self, language: str) -> None:
        self.setToolTip(tr(language, "Kana Lens {version}\n点击显示 / 隐藏主窗口；拖动可移动；右键菜单",
                           version=__version__))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(22, 52, 40, 35))
        painter.drawEllipse(3, 4, 49, 49)
        painter.setBrush(QColor("#237c65"))
        painter.drawEllipse(1, 1, 49, 49)
        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Yu Gothic", 24, QFont.Weight.Bold))
        painter.drawText(QRect(1, 0, 49, 49), Qt.AlignmentFlag.AlignCenter, "あ")

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.menu_requested.emit(event.globalPosition().toPoint())
        elif event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.globalPosition().toPoint()
            self.start_pos = self.pos()
            self.dragged = False

    def mouseMoveEvent(self, event) -> None:
        if self.origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self.origin
            if delta.manhattanLength() > 6:
                self.dragged = True
            if self.dragged:
                self.move(self.start_pos + delta)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.origin is not None:
            self.origin = None
            if not self.dragged:
                self.clicked.emit()


class WorkerSignals(QObject):
    completed = Signal(object, str, float)
    failed = Signal(str)


class MainWindow(QMainWindow):
    def __init__(self, store: ConfigStore | None = None, start_services: bool = True,
                 demo: bool = False):
        super().__init__()
        self.store = store or ConfigStore()
        self.settings = self.store.load()
        self.api_key = self.store.load_key()
        try:
            if not self.api_key and urlsplit(self.settings.base_url).hostname == "api.openai.com":
                self.api_key = os.environ.get("OPENAI_API_KEY", "")
        except ValueError:
            pass  # Let the settings dialog explain an invalid persisted URL.
        self.busy = False
        self.capture_active = False
        self.overlay: SelectionOverlay | None = None
        self.current_result: LookupResult | None = None
        self.is_demo_result = False
        self.cache: OrderedDict[str, LookupResult] = OrderedDict()
        self.history: list[LookupResult] = []
        self.history_index = -1
        self._shutdown = False
        self._bubble_enabled = start_services
        self._services = start_services
        self._before_capture_visible = True
        self._settings_open = False
        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowIcon(app_icon())
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumSize(470, 460)
        self.resize(540, 770)
        screen = QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            self.resize(min(540, available.width() - 24), min(770, available.height() - 42))
        self._build_ui()
        self.signals = WorkerSignals(self)
        self.signals.completed.connect(self._complete)
        self.signals.failed.connect(self._failed)
        self.bubble = FloatingButton(self.settings.language)
        self.bubble.clicked.connect(self.toggle_panel)
        self.menu = QMenu(self)
        self._build_menu()
        self.bubble.menu_requested.connect(self.menu.popup)
        self.tray: QSystemTrayIcon | None = None
        self.hotkeys = WindowsHotkeys(self, enable_quick=False)
        if start_services:
            self.hotkeys.capture_requested.connect(self.start_capture)
            self.hotkeys.register()
            self.hotkey_hint.setToolTip(self._hotkey_status())
            if self.hotkeys.errors or sys.platform != "win32":
                self.status.setText(self._hotkey_status())
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray = QSystemTrayIcon(self.windowIcon(), self)
                self.tray.setToolTip(self.t("Kana Lens {version} · Ctrl+Alt+Q 拖框截图", version=__version__))
                self.tray.setContextMenu(self.menu)
                self.tray.activated.connect(self._tray_clicked)
                self.tray.show()
            screen = QApplication.primaryScreen()
            if screen:
                area = screen.availableGeometry()
                self.bubble.move(area.right() - 74, area.center().y())
            self.bubble.show()
        if demo:
            self.show_demo()
        else:
            self._welcome()

    def t(self, source: str, **values: object) -> str:
        return tr(self.settings.language, source, **values)

    def _hotkey_status(self) -> str:
        if self.settings.language != "en":
            return self.hotkeys.status_message
        if sys.platform != "win32":
            return "Global shortcuts are available on Windows. Use Capture text in this window."
        if self.hotkeys.errors:
            return "Ctrl+Alt+Q is unavailable; another app may be using it. Use Capture text in this window."
        return "Global shortcut enabled: Ctrl+Alt+Q."

    def _build_menu(self) -> None:
        self.menu.clear()
        self.menu.addAction(self.t("打开 Kana Lens {version}", version=__version__), self.show_panel)
        self.menu.addAction(self.t("框选查询  Ctrl+Alt+Q"), self.start_capture)
        self.bubble_action = self.menu.addAction(self.t("显示悬浮按钮"))
        self.bubble_action.setCheckable(True)
        self.bubble_action.setChecked(self._bubble_enabled)
        self.bubble_action.toggled.connect(self._toggle_bubble)
        self.menu.addSeparator()
        self.menu.addAction(self.t("设置"), self.open_settings)
        self.menu.addAction(self.t("版本 / 程序位置"), self.show_about)
        self.menu.addAction(self.t("退出"), self.quit_app)

    def _retranslate_ui(self) -> None:
        """Refresh labels without moving the panel or discarding session work."""
        geometry = self.saveGeometry()
        draft = self.text_input.text()
        result, is_demo = self.current_result, self.is_demo_result
        old = self.takeCentralWidget()
        if old is not None:
            old.deleteLater()
        self._build_ui()
        self.text_input.setText(draft)
        self._build_menu()
        self.bubble.set_language(self.settings.language)
        if self.tray:
            self.tray.setToolTip(self.t("Kana Lens {version} · Ctrl+Alt+Q 拖框截图", version=__version__))
        if self._services:
            self.hotkey_hint.setToolTip(self._hotkey_status())
        if is_demo:
            self.show_demo()
        elif result is not None:
            self.render_result(result)
        else:
            self._welcome()
        self.restoreGeometry(geometry)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("body")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)
        top = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(label(f"Kana Lens {__version__}", "brand"))
        heading.addWidget(label(self.t("固定窗口 ·「あ」开关 · 手动拖框"), "subtitle"))
        top.addLayout(heading)
        top.addStretch()
        self.settings_button = QPushButton(self.t("设置"))
        self.settings_button.setObjectName("quiet")
        self.settings_button.clicked.connect(self.open_settings)
        top.addWidget(self.settings_button)
        hide_button = QPushButton(self.t("收起"))
        hide_button.setObjectName("quiet")
        hide_button.clicked.connect(self.hide_panel)
        top.addWidget(hide_button)
        layout.addLayout(top)
        capture_row = QHBoxLayout()
        self.capture_button = QPushButton(self.t("＋  截图查词"))
        self.capture_button.setObjectName("primary")
        self.capture_button.clicked.connect(self.start_capture)
        capture_row.addWidget(self.capture_button, 1)
        demo_button = QPushButton(self.t("看示例"))
        demo_button.clicked.connect(self.show_demo)
        capture_row.addWidget(demo_button)
        layout.addLayout(capture_row)
        self.hotkey_hint = label(self.t("Ctrl+Alt+Q  拖动截图　 ·　「あ」显示 / 隐藏窗口"), "muted")
        layout.addWidget(self.hotkey_hint)
        text_row = QHBoxLayout()
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText(self.t("也可以输入日语，如：油断するな"))
        self.text_input.setMaxLength(1200)
        self.text_input.returnPressed.connect(self.lookup_text)
        self.query_button = QPushButton(self.t("查词"))
        self.query_button.clicked.connect(self.lookup_text)
        text_row.addWidget(self.text_input, 1)
        text_row.addWidget(self.query_button)
        layout.addLayout(text_row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        footer = QHBoxLayout()
        self.previous = QPushButton("←")
        self.previous.setToolTip(self.t("上一条查询"))
        self.previous.clicked.connect(lambda: self._history_move(-1))
        self.following = QPushButton("→")
        self.following.setToolTip(self.t("下一条查询"))
        self.following.clicked.connect(lambda: self._history_move(1))
        self.copy_button = QPushButton(self.t("复制"))
        self.copy_button.clicked.connect(self.copy_result)
        self.save_button = QPushButton(self.t("收藏本次"))
        self.save_button.clicked.connect(self.save_result)
        export_button = QPushButton(self.t("导出生词"))
        export_button.clicked.connect(self.export_words)
        for widget in (self.previous, self.following, self.copy_button, self.save_button, export_button):
            footer.addWidget(widget)
        layout.addLayout(footer)
        self.status = label(self.t("就绪 · 点「截图查词」后按住鼠标拖框"), "muted")
        layout.addWidget(self.status)
        self._update_actions()

    def _replace_content(self) -> QVBoxLayout:
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        body = QWidget()
        body.setObjectName("body")
        content = QVBoxLayout(body)
        content.setContentsMargins(0, 0, 3, 0)
        content.setSpacing(12)
        self.scroll.setWidget(body)
        return content

    def _welcome(self) -> None:
        layout = self._replace_content()
        card = QFrame()
        card.setObjectName("card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(22, 22, 22, 22)
        inner.setSpacing(15)
        inner.addWidget(label("あ → ひらがな", "reading"))
        inner.addWidget(label(self.t("遇到生词，框起来。"), "word"))
        inner.addWidget(label(self.t("1　点「あ」显示或隐藏主窗口\n\n2　点「截图查词」，按住鼠标拖框\n\n3　松开鼠标，在原位置查看解释"), "sentence"))
        inner.addWidget(label(self.t("想更准确？把生词和附近一句台词一起框进去。"), "muted"))
        layout.addWidget(card)
        layout.addWidget(label(self.t("「看示例」无需联网。查询使用你配置的视觉模型；没有后台自动识别。"), "muted"))
        layout.addStretch()

    def show_demo(self) -> None:
        if self.busy or self.capture_active:
            return
        self.render_result(demo_result(self.settings.language), demo=True)
        self.status.setText(self.t("界面示例 · 这条内容未调用 API"))

    def render_result(self, result: LookupResult, demo: bool = False) -> None:
        self.current_result = result
        self.is_demo_result = demo
        layout = self._replace_content()
        context = QFrame()
        context.setObjectName("context")
        inner = QVBoxLayout(context)
        inner.setContentsMargins(17, 14, 17, 14)
        inner.setSpacing(6)
        inner.addWidget(label(self.t("示例台词 · 非实时识别" if demo else "识别到的日语"), "eyebrow"))
        inner.addWidget(label(result.recognized_text or self.t("未识别到清晰的日语文字。"), "sentence", True))
        if result.sentence_reading:
            inner.addWidget(label(result.sentence_reading, "muted", True))
        if result.translation_zh:
            inner.addWidget(label(result.translation_zh, "", True))
        if result.language != self.settings.language:
            inner.addWidget(label(self.t("这条记录的解释语言是{language}；新查询将使用当前语言。",
                                         language=self.t("英语" if result.language == "en" else "中文")), "muted"))
        layout.addWidget(context)
        for word in result.words:
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(19, 16, 19, 17)
            card_layout.setSpacing(7)
            card_layout.addWidget(label(word.reading, "reading", True))
            card_layout.addWidget(label(word.surface, "word", True))
            if word.base_form and word.base_form != word.surface:
                card_layout.addWidget(label(self.t("原形  ") + word.base_form, "muted", True))
            card_layout.addWidget(label(word.meaning_zh, "meaning", True))
            if word.example_ja:
                example = QFrame()
                example.setObjectName("example")
                example_layout = QVBoxLayout(example)
                example_layout.setContentsMargins(12, 11, 12, 11)
                example_layout.setSpacing(5)
                example_layout.addWidget(label(self.t("例句"), "eyebrow"))
                example_layout.addWidget(label(word.example_ja, "", True))
                if word.example_reading:
                    example_layout.addWidget(label(word.example_reading, "muted", True))
                if word.example_zh:
                    example_layout.addWidget(label(word.example_zh, "", True))
                card_layout.addWidget(example)
            layout.addWidget(card)
        if result.note:
            layout.addWidget(label(self.t("读音待确认：" if result.uncertain else "补充：") + result.note, "note", True))
        elif result.uncertain:
            layout.addWidget(label(self.t("读音或识别有不确定之处，建议框入更多上下文。"), "note"))
        layout.addStretch()
        self.scroll.verticalScrollBar().setValue(0)
        self._update_actions()

    def _update_actions(self) -> None:
        if not hasattr(self, "previous"):
            return
        self.previous.setEnabled(not self.busy and self.history_index > 0)
        self.following.setEnabled(not self.busy and 0 <= self.history_index < len(self.history) - 1)
        self.copy_button.setEnabled(self.current_result is not None)
        self.save_button.setEnabled(bool(self.current_result and self.current_result.words) and not self.is_demo_result)

    def _history_move(self, delta: int) -> None:
        target = self.history_index + delta
        if 0 <= target < len(self.history) and not self.busy:
            self.history_index = target
            self.render_result(self.history[target])
            self.status.setText(self.t("本次启动的查询记录 · {index} / {total}", index=target + 1, total=len(self.history)))

    def _ensure_ready(self) -> bool:
        if self.busy or self.capture_active or self._settings_open:
            return False
        try:
            LookupClient(self.settings.base_url, self.settings.model, self.api_key, language=self.settings.language)
            return True
        except (KanaLensError, ValueError):
            self.show_panel()
            self.open_settings()
            try:
                LookupClient(self.settings.base_url, self.settings.model, self.api_key, language=self.settings.language)
                return True
            except (KanaLensError, ValueError):
                self.status.setText(self.t("请先在设置里填写可用的 API Key 或本地模型地址。"))
                return False

    def start_capture(self) -> None:
        if not self._ensure_ready():
            return
        self.capture_active = True
        self._before_capture_visible = self.isVisible()
        point = QCursor.pos()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        self.hide()
        self.bubble.hide()
        # Let the desktop repaint after hiding our own windows.
        QTimer.singleShot(160, lambda: self._take_screen(screen))

    def _take_screen(self, screen) -> None:
        if self._shutdown:
            return
        try:
            if screen is None:
                raise ValueError(self.t("没有找到显示器。"))
            image = screen.grabWindow(0).toImage()
            if image.isNull():
                raise ValueError(self.t("没有截取到游戏画面。请将游戏切换到无边框窗口模式后再试。"))
            geometry = screen.geometry()
            self.overlay = SelectionOverlay(image, geometry, language=self.settings.language)
            self.overlay.selected.connect(self._image_selected)
            self.overlay.cancelled.connect(self._cancel_capture)
            self.overlay.show()
            self.overlay.raise_()
            self.overlay.activateWindow()
            self.overlay.setFocus()
        except (RuntimeError, ValueError) as exc:
            self._cancel_capture()
            self.show_panel()
            self._failed(str(exc))

    def _cancel_capture(self) -> None:
        self.capture_active = False
        overlay = self.overlay
        self.overlay = None
        if overlay:
            overlay.deleteLater()
        self._show_bubble()
        if self._before_capture_visible:
            self.show_panel()

    def _image_selected(self, image: QImage, _point: QPoint) -> None:
        self.capture_active = False
        overlay = self.overlay
        self.overlay = None
        if overlay:
            overlay.deleteLater()
        self.show_panel()
        try:
            self._lookup(image_to_png(image, language=self.settings.language), image=True)
        except ValueError as exc:
            self._failed(str(exc))

    def lookup_text(self) -> None:
        text = self.text_input.text().strip()
        if text and self._ensure_ready():
            self._lookup(text, image=False)

    def _lookup(self, payload: bytes | str, image: bool) -> None:
        if self.busy:
            return
        raw = payload if isinstance(payload, bytes) else payload.encode("utf-8")
        language = self.settings.language
        cache_prefix = "\0".join((self.settings.base_url, self.settings.model, language, str(image)))
        key = hashlib.sha256(cache_prefix.encode() + b"\0" + raw).hexdigest()
        if key in self.cache:
            self.cache.move_to_end(key)
            self._complete(self.cache[key], key, -1.0)
            return
        try:
            client = LookupClient(self.settings.base_url, self.settings.model, self.api_key, language=language)
        except (KanaLensError, ValueError) as exc:
            self._failed(str(exc))
            return
        self._set_busy(True)
        self.status.setText(self.t("正在读日语并整理解释… 可按 Esc 收起，结果会在窗口里保留。"))
        signals = self.signals

        def work() -> None:
            started = time.monotonic()
            try:
                result = client.lookup_image(payload) if image else client.lookup_text(payload)
                signals.completed.emit(result, key, time.monotonic() - started)
            except KanaLensError as exc:
                try:
                    signals.failed.emit(str(exc))
                except RuntimeError:
                    pass  # User has exited; do not revive the window.
            except Exception:
                try:
                    signals.failed.emit(tr(language, "查询未完成。请检查网络和模型设置后重试。"))
                except RuntimeError:
                    pass

        # Daemon avoids blocking application exit on a stalled network request.
        threading.Thread(target=work, daemon=True, name="KanaLens-lookup").start()

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        for control in (self.capture_button, self.query_button, self.settings_button):
            control.setEnabled(not busy)
        self.progress.setVisible(busy)
        self._update_actions()

    def _complete(self, result: LookupResult, cache_key: str, elapsed: float) -> None:
        if self._shutdown:
            return
        self._set_busy(False)
        self.cache[cache_key] = result
        self.cache.move_to_end(cache_key)
        while len(self.cache) > 40:
            self.cache.popitem(last=False)
        self.history.append(result)
        self.history = self.history[-40:]
        self.history_index = len(self.history) - 1
        self.render_result(result)
        self.status.setText(self.t("使用本次启动的缓存 · 未重复请求") if elapsed < 0 else
                            self.t("已读懂 · {elapsed:.1f} 秒 · Esc 收起", elapsed=elapsed))
        # A hidden result stays hidden: avoid stealing focus when gameplay resumes.

    def _failed(self, message: str) -> None:
        if self._shutdown:
            return
        self._set_busy(False)
        self.status.setText(message)
        if self.current_result is None:
            layout = self._replace_content()
            layout.addWidget(label(self.t("这次没有查到"), "word"))
            layout.addWidget(label(message, "note", True))
            layout.addWidget(label(self.t("可以重新框选更清楚的文字，或检查设置后再试。"), "muted"))
            layout.addStretch()

    def open_settings(self) -> None:
        if self.busy or self.capture_active or self._settings_open:
            return
        self._settings_open = True
        dialog = SettingsDialog(self.settings, self.api_key, self)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                settings = dialog.values()
                key = dialog.key.text().strip()
                language_changed = settings.language != self.settings.language
                self.store.save(settings)
                persisted = False
                if dialog.remember.isChecked() and key:
                    persisted = self.store.save_key(key)
                else:
                    self.store.clear_key()
                self.settings, self.api_key = settings, key
                if language_changed:
                    self._retranslate_ui()
                self.status.setText(self.t("设置已保存。" if persisted or not key else "设置已保存；Key 仅在本次启动中保留。"))
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, self.t("设置未保存"), str(exc))
        finally:
            self._settings_open = False
            dialog.deleteLater()

    def copy_result(self) -> None:
        result = self.current_result
        if result is None:
            return
        parts = [result.recognized_text, result.sentence_reading, result.translation_zh]
        for word in result.words:
            parts.extend(["", f"{word.surface}（{word.reading}）", word.meaning_zh,
                          word.example_ja, word.example_reading, word.example_zh])
        if result.note:
            parts.extend(["", result.note])
        QApplication.clipboard().setText("\n".join(parts))
        self.status.setText(self.t("已复制读音、解释和例句。"))

    def save_result(self) -> None:
        if self.current_result is None or self.is_demo_result:
            return
        try:
            count = collect_result(self.store.config_dir / "vocabulary.json", self.current_result)
            self.status.setText(self.t("已收藏本次生词 · 新增 {count} 条，已有词条已更新", count=count))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, self.t("收藏未完成"), self.t(str(exc)))

    def export_words(self) -> None:
        source = self.store.config_dir / "vocabulary.json"
        if not source.exists():
            self.status.setText(self.t("还没有收藏生词。查词后点「收藏本次」，再导出 CSV。"))
            return
        destination, _ = QFileDialog.getSaveFileName(self, self.t("导出生词"), str(Path.home() / "KanaLens-vocabulary.csv"),
                                                    self.t("CSV 文件 (*.csv)"))
        if destination:
            try:
                count = export_vocabulary(source, Path(destination), language=self.settings.language)
                self.status.setText(self.t("已导出 {count} 条生词。", count=count))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, self.t("导出未完成"), str(exc))

    def _toggle_bubble(self, enabled: bool) -> None:
        self._bubble_enabled = enabled
        if enabled:
            self._show_bubble()
        else:
            self.bubble.hide()

    def show_about(self) -> None:
        entry = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent / "run.py"
        message = QMessageBox(self)
        message.setWindowTitle(self.t("版本 / 程序位置"))
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setText(self.t("Kana Lens {version}\n\n「あ」显示 / 隐藏主窗口\n「截图查词」开始手动拖框\n查询结果保持窗口原位置",
                               version=__version__))
        message.setInformativeText(self.t("当前运行的程序：\n") + str(entry))
        message.setStandardButtons(QMessageBox.StandardButton.Ok)
        message.button(QMessageBox.StandardButton.Ok).setText(self.t("确定"))
        message.exec()

    def _show_bubble(self) -> None:
        if self._bubble_enabled and not self.capture_active and not self._shutdown:
            self.bubble.show()
            self.bubble.raise_()

    def toggle_panel(self) -> None:
        if self.capture_active or self._settings_open or self._shutdown:
            return
        if self.isVisible() and not self.isMinimized():
            self.hide_panel()
        else:
            self.show_panel()

    def _tray_clicked(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_panel()

    def show_panel(self, checked=False) -> None:
        if self.capture_active or self._shutdown:
            return
        # Showing a result preserves the panel's position, size and maximized
        # state; screenshot coordinates never drive the window geometry.
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        self._show_bubble()

    def hide_panel(self) -> None:
        if self.tray or self._bubble_enabled:
            self.hide()
            self._show_bubble()
        else:
            self.showMinimized()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide_panel()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        if self._shutdown:
            event.accept()
        elif self.tray or self._bubble_enabled:
            event.ignore()
            self.hide_panel()
        else:
            self._shutdown = True
            self.hotkeys.close()
            event.accept()
            QApplication.instance().quit()

    def quit_app(self) -> None:
        self._shutdown = True
        self.hotkeys.close()
        if self.overlay:
            self.overlay.finished = True
            self.overlay.close()
        self.bubble.close()
        if self.tray:
            self.tray.hide()
        self.close()
        QApplication.instance().quit()


def launch(demo: bool = False) -> int:
    from .platform_windows import enable_dpi_awareness
    enable_dpi_awareness()
    app = QApplication(sys.argv)
    app.setApplicationName("Kana Lens")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("KanaLens")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    font = app.font()
    font.setPointSize(10)
    app.setFont(font)
    # A previously launched copy can keep owning Ctrl+Alt+Q even after its
    # source files are replaced. Check exact app window titles before creating
    # another panel/bubble, including hidden legacy windows.
    existing = find_existing_instances(WINDOW_TITLE)
    if existing:
        language = ConfigStore().load().language
        QMessageBox.warning(
            None, tr(language, "Kana Lens {version} · 启动提示", version=__version__),
            tr(language, "检测到已有 Kana Lens 正在运行。\n\n"
            "请先右键旧程序的「あ」或系统托盘图标，选择「退出」。\n"
            "点窗口的 × 只是隐藏，旧快捷键仍然会生效。\n\n"
            "完全退出后，请重新启动 Kana Lens。\n"
            "新版窗口左上角会明确显示 Kana Lens {version}。", version=__version__))
        return 0
    window = MainWindow(demo=demo)
    app.setQuitOnLastWindowClosed(False)
    window.show_panel()
    return app.exec()
