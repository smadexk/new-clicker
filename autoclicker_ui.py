"""
new clicker.: список действий. Кнопка «+» добавляет действие мыши или клавиатуры.

Режимы каждого действия:
  - Кликать постоянно: нажатие повторяется с заданным интервалом, пока не нажат стоп
  - Зажать: кнопка/клавиша удерживается, пока не нажат стоп

Клавиша записывается нажатием прямо в поле. Программа шлёт физический скан-код,
поэтому раскладка (RU/EN) и Caps Lock на работу не влияют.

Установка:  pip install PySide6 pynput
Запуск:     python autoclicker_ui.py
Старт/стоп: F6 (работает даже когда окно не в фокусе)

Рядом с программой должен лежать файл logo.png (логотип).
"""

import json
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QObject, QPoint, QPointF, QRectF, QRegularExpression, Signal, QTimer
from PySide6.QtGui import (QAction, QBrush, QColor, QIcon, QPainter, QPainterPath, QPen,
                           QPixmap, QRegularExpressionValidator)
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
    QGridLayout, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget,
)
from pynput import keyboard, mouse

if getattr(sys, "frozen", False):
    # собранный exe: логотип внутри, настройки сохраняем рядом с exe
    RES_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    RES_DIR = DATA_DIR = Path(__file__).resolve().parent
LOGO_PATH = RES_DIR / "logo.png"
SETTINGS_PATH = DATA_DIR / "settings.json"

MARGIN = 18
WIN_W = 430 + 2 * MARGIN
DEFAULT_H = 536
MIN_H = 320
MAX_H = 1100
COMPACT_H = 190 + 2 * MARGIN
KEY_HOLD = 0.03          # сколько держится клавиша при одном нажатии, сек
HOTKEY = keyboard.Key.f6

MOUSE_BUTTONS = [
    ("btn_left", mouse.Button.left),
    ("btn_right", mouse.Button.right),
    ("btn_middle", mouse.Button.middle),
]

# Физические скан-коды (набор 1, US). Не зависят от раскладки и Caps Lock.
LETTER_SCANS = {
    "a": 0x1E, "b": 0x30, "c": 0x2E, "d": 0x20, "e": 0x12, "f": 0x21, "g": 0x22,
    "h": 0x23, "i": 0x17, "j": 0x24, "k": 0x25, "l": 0x26, "m": 0x32, "n": 0x31,
    "o": 0x18, "p": 0x19, "q": 0x10, "r": 0x13, "s": 0x1F, "t": 0x14, "u": 0x16,
    "v": 0x2F, "w": 0x11, "x": 0x2D, "y": 0x15, "z": 0x2C,
}
DIGIT_SCANS = {"1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06,
               "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B}
SCAN_NAMES = {scan: name for name, scan in {**LETTER_SCANS, **DIGIT_SCANS}.items()}

# Служебные клавиши: Qt-код -> (название, скан-код, расширенная ли клавиша)
SPECIAL = {
    int(Qt.Key.Key_Space): ("space", 0x39, False),
    int(Qt.Key.Key_Return): ("enter", 0x1C, False),
    int(Qt.Key.Key_Enter): ("enter", 0x1C, False),
    int(Qt.Key.Key_Tab): ("tab", 0x0F, False),
    int(Qt.Key.Key_Escape): ("esc", 0x01, False),
    int(Qt.Key.Key_Backspace): ("backspace", 0x0E, False),
    int(Qt.Key.Key_Shift): ("shift", 0x2A, False),
    int(Qt.Key.Key_Control): ("ctrl", 0x1D, False),
    int(Qt.Key.Key_Alt): ("alt", 0x38, False),
    int(Qt.Key.Key_Up): ("up", 0x48, True),
    int(Qt.Key.Key_Down): ("down", 0x50, True),
    int(Qt.Key.Key_Left): ("left", 0x4B, True),
    int(Qt.Key.Key_Right): ("right", 0x4D, True),
    int(Qt.Key.Key_Insert): ("insert", 0x52, True),
    int(Qt.Key.Key_Delete): ("delete", 0x53, True),
    int(Qt.Key.Key_Home): ("home", 0x47, True),
    int(Qt.Key.Key_End): ("end", 0x4F, True),
    int(Qt.Key.Key_PageUp): ("pageup", 0x49, True),
    int(Qt.Key.Key_PageDown): ("pagedown", 0x51, True),
    int(Qt.Key.Key_F11): ("f11", 0x57, False),
    int(Qt.Key.Key_F12): ("f12", 0x58, False),
}
for _i in range(1, 11):
    SPECIAL[int(Qt.Key.Key_F1) + _i - 1] = (f"f{_i}", 0x3A + _i, False)

# Окно: цвета и размеры
T = {
    "title": ("new clicker.", "new clicker."),
    "add_mouse": ("Действие мыши", "Mouse action"),
    "add_keyboard": ("Действие клавиатуры", "Keyboard action"),
    "add_tip": ("Добавить действие", "Add action"),
    "caption_mouse": ("МЫШЬ", "MOUSE"),
    "caption_keyboard": ("КЛАВИАТУРА", "KEYBOARD"),
    "action_n": ("Действие {n}", "Action {n}"),
    "btn_left": ("Левая", "Left"),
    "btn_right": ("Правая", "Right"),
    "btn_middle": ("Средняя", "Middle"),
    "key_hint": ("нажмите клавишу", "press a key"),
    "mode_repeat": ("Кликать постоянно", "Repeat"),
    "mode_hold": ("Зажать", "Hold"),
    "every": ("каждые", "every"),
    "ms": ("мс", "ms"),
    "ready": ("Готово", "Ready"),
    "running": ("Работает", "Running"),
    "held": ("Зажата", "Held"),
    "remove": ("Удалить", "Remove"),
    "hint_empty": ("Нажмите «+», чтобы добавить действие",
                   "Press “+” to add an action"),
    "idle_summary": ("Остановлено · F6 — старт/стоп", "Stopped · F6 — start/stop"),
    "running_summary": ("Работает действий: {n} · F6 — стоп",
                        "Running actions: {n} · F6 — stop"),
    "err_interval": ("{name}: интервал — целое число больше 0",
                     "{name}: interval must be a whole number above 0"),
    "err_key": ("{name}: нажмите клавишу в поле", "{name}: press a key in the field"),
    "err_none": ("Добавьте хотя бы одно действие (+)", "Add at least one action (+)"),
    "start": ("Старт (F6)", "Start (F6)"),
    "stop": ("Стоп (F6)", "Stop (F6)"),
    "change_theme": ("Смена темы", "Change theme"),
    "compact_on": ("Компактный режим", "Compact mode"),
    "pin": ("Поверх всех окон", "Always on top"),
    "opacity": ("Прозрачность окна", "Window opacity"),
    "compact_off": ("Обычный режим", "Full view"),
    "minimize": ("Свернуть", "Minimize"),
    "close": ("Закрыть", "Close"),
}

THEMES = {
    "black": {
        "bg": "#000000", "card": "#0c0c0c", "border": "#232323", "input": "#000000",
        "text": "#f2f2f2", "muted": "#7d7d7d", "idle": "#161616", "hover": "#333333",
        "accent": "#ff2d55", "accent_hover": "#ff5573", "accent_text": "#ffffff",
    },
    "white": {
        "bg": "#f3f4f6", "card": "#ffffff", "border": "#e2e5ea", "input": "#f7f8fa",
        "text": "#111827", "muted": "#6b7280", "idle": "#f0f2f5", "hover": "#c9cfd8",
        "accent": "#2563eb", "accent_hover": "#1d4ed8", "accent_text": "#ffffff",
    },
}

# ---------- посылка нажатий клавиатуры по скан-коду (Windows) ----------
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t
    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_SCANCODE = 0x0008

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]

    class _InputUnion(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


def send_scancode(scan: int, ext: bool, down: bool) -> None:
    """Нажатие или отпускание клавиши по физическому скан-коду."""
    flags = KEYEVENTF_SCANCODE
    if ext:
        flags |= KEYEVENTF_EXTENDEDKEY
    if not down:
        flags |= KEYEVENTF_KEYUP
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki = KEYBDINPUT(0, scan, flags, 0, 0)
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def key_from_event(ev):
    """(название, скан-код, расширенная) для нажатой клавиши или None."""
    k = int(ev.key())
    if k in SPECIAL:
        return SPECIAL[k]
    scan = ev.nativeScanCode()
    if scan in SCAN_NAMES:
        return SCAN_NAMES[scan], scan, False
    return None


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(cfg: dict) -> None:
    try:
        SETTINGS_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def load_logo(size: int) -> QPixmap:
    pix = QPixmap(str(LOGO_PATH))
    if pix.isNull():
        # запасной вариант, если logo.png не нашли рядом с программой
        fallback = QPixmap(size, size)
        fallback.fill(Qt.transparent)
        p = QPainter(fallback)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor("#ff2d55")))
        p.drawEllipse(QPointF(size / 2, size / 2), size * 0.35, size * 0.35)
        p.end()
        return fallback
    return pix.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def qss(t: dict) -> str:
    return f"""
    QWidget {{ color: {t['text']}; font-family: 'Segoe UI'; font-size: 13px; }}
    QLabel {{ background: transparent; }}
    QScrollArea {{ background: transparent; border: none; }}
    QWidget#list {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 6px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 3px; min-height: 24px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QLabel#brand {{ color: {t['muted']}; font-size: 13px; font-weight: 600; letter-spacing: 1px; }}
    QLabel#cap {{ color: {t['muted']}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
    QLabel#sub {{ color: {t['muted']}; font-size: 12px; }}
    QLabel#by {{ color: {t['muted']}; font-size: 11px; }}
    QLabel#status {{ color: {t['muted']}; font-size: 12px; font-weight: 600; }}
    QLabel#status[on="true"] {{ color: {t['accent']}; }}
    QFrame#card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 14px; }}
    QComboBox, QLineEdit {{
        background: {t['input']}; border: 1px solid {t['border']}; border-radius: 8px;
        padding: 6px 8px; min-height: 18px;
    }}
    QComboBox:hover, QLineEdit:focus {{ border-color: {t['accent']}; }}
    QComboBox:disabled, QLineEdit:disabled {{ color: {t['muted']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{
        background: {t['card']}; border: 1px solid {t['border']};
        selection-background-color: {t['idle']}; selection-color: {t['text']}; outline: 0;
    }}
    QMenu {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
    QMenu::item {{ padding: 8px 18px; border-radius: 6px; color: {t['text']}; }}
    QMenu::item:selected {{ background: {t['idle']}; }}
    QPushButton#plus {{
        background: {t['accent']}; color: {t['accent_text']}; border: none; border-radius: 8px;
        font-size: 18px; font-weight: 600; min-width: 26px; max-width: 26px;
        min-height: 26px; max-height: 26px; padding: 0;
    }}
    QPushButton#plus:hover {{ background: {t['accent_hover']}; }}
    QPushButton#primary {{
        background: {t['accent']}; color: {t['accent_text']}; border: none;
        border-radius: 10px; padding: 10px; font-weight: 600;
    }}
    QPushButton#primary:hover {{ background: {t['accent_hover']}; }}
    QPushButton#icon {{ background: transparent; border: none; color: {t['muted']}; font-size: 16px; padding: 2px 8px; }}
    QPushButton#icon:hover {{ color: {t['text']}; }}
    QSlider::groove:horizontal {{ background: {t['border']}; height: 4px; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {t['accent']}; height: 4px; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {t['accent']}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
    QPushButton#pin {{ background: transparent; border: none; color: {t['muted']}; font-size: 13px; padding: 2px 6px; }}
    QPushButton#pin:hover {{ color: {t['text']}; }}
    QPushButton#pin[on="true"] {{ color: {t['accent']}; }}
    QPushButton#ghost {{
        background: transparent; border: 1px solid {t['border']}; border-radius: 8px;
        color: {t['muted']}; padding: 5px 12px; font-size: 12px;
    }}
    QPushButton#ghost:hover {{ color: {t['text']}; border-color: {t['hover']}; }}
    QPushButton#remove {{
        background: transparent; border: none; color: {t['muted']}; font-size: 15px; padding: 0 4px;
    }}
    QPushButton#remove:hover {{ color: {t['accent']}; }}
    """


class Bridge(QObject):
    """Передаёт нажатие F6 из фонового потока в окно."""
    hotkey = Signal()


class Panel(QFrame):
    """Скруглённая панель: сама рисует фон и рамку."""

    def __init__(self):
        super().__init__()
        self.bg = QColor("#000000")
        self.border = QColor("#232323")

    def set_colors(self, bg: str, border: str):
        self.bg, self.border = QColor(bg), QColor(border)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        p.fillPath(path, QBrush(self.bg))
        p.setPen(QPen(self.border, 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()


class ResizeGrip(QWidget):
    """Полоска внизу окна: тянуть только вниз или вверх, ширина не меняется."""

    def __init__(self, win: "Window"):
        super().__init__()
        self.win = win
        self.setFixedHeight(12)
        self.setCursor(Qt.SizeVerCursor)
        self._start_y = None
        self._start_h = 0

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.win.theme()["muted"]))
        p.drawRoundedRect(QRectF(self.width() / 2 - 22, 4, 44, 4), 2, 2)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_y = event.globalPosition().y()
            self._start_h = self.win.height()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._start_y is not None:
            dy = event.globalPosition().y() - self._start_y
            self.win.set_height(int(self._start_h + dy))
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._start_y is not None:
            self._start_y = None
            self.win.save_height()
            event.accept()


class NoWheelCombo(QComboBox):
    """Колёсико над выпадающим списком не меняет значение: прокручивается список действий."""

    def wheelEvent(self, event):
        event.ignore()


class KeyCapture(QLineEdit):
    """Поле, куда записывается клавиша нажатием. Печатать текст нельзя."""

    def __init__(self):
        super().__init__()
        self.captured = None        # (название, скан-код, расширенная)
        self.setReadOnly(True)
        self.setContextMenuPolicy(Qt.NoContextMenu)

    def keyPressEvent(self, event):
        res = key_from_event(event)
        if res is not None:
            self.captured = res
            name = res[0]
            self.setText(name.upper() if len(name) == 1 else name)
        event.accept()


def set_prop(widget, name: str, value: str):
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def icon_button(handler) -> QPushButton:
    b = QPushButton()
    b.setObjectName("icon")
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(handler)
    return b


class ActionCard(QFrame):
    """Одно действие: что нажимать, как (постоянно или зажать) и с каким интервалом."""

    def __init__(self, kind: str, win: "Window", on_remove):
        super().__init__()
        self.kind = kind            # "mouse" или "keyboard"
        self.win = win
        self.on_remove = on_remove
        self.status_key = "ready"
        self.setObjectName("card")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        self.cap = QLabel()
        self.cap.setObjectName("cap")
        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.setProperty("on", "false")
        self.remove_btn = QPushButton("×")
        self.remove_btn.setObjectName("remove")
        self.remove_btn.setCursor(Qt.PointingHandCursor)
        self.remove_btn.clicked.connect(lambda: self.on_remove(self))
        head.addWidget(self.cap)
        head.addStretch(1)
        head.addWidget(self.status)
        head.addSpacing(6)
        head.addWidget(self.remove_btn)
        lay.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.target = NoWheelCombo()     # кнопка мыши
        self.key = KeyCapture()          # клавиша (записывается нажатием)
        self.mode = NoWheelCombo()       # повтор или зажатие
        if kind == "mouse":
            row.addWidget(self.target, 1)
        else:
            row.addWidget(self.key, 1)
        row.addWidget(self.mode, 1)
        lay.addLayout(row)

        # Интервал нужен только в режиме «Кликать постоянно»
        self.interval_box = QWidget()
        ib = QHBoxLayout(self.interval_box)
        ib.setContentsMargins(0, 0, 0, 0)
        ib.setSpacing(8)
        self.every = QLabel()
        self.interval = QLineEdit("1000")
        self.interval.setFixedWidth(90)
        # Только цифры, буквы не вводятся
        self.interval.setValidator(QRegularExpressionValidator(QRegularExpression(r"^\d{0,7}$")))
        self.ms = QLabel()
        ib.addWidget(self.every)
        ib.addWidget(self.interval)
        ib.addWidget(self.ms)
        ib.addStretch(1)
        lay.addWidget(self.interval_box)

        self.mode.currentIndexChanged.connect(self.refresh_enabled)
        self.retranslate()
        self.refresh_enabled()

    def retranslate(self):
        t = self.win.tr
        self.cap.setText(t("caption_mouse" if self.kind == "mouse" else "caption_keyboard"))
        self.remove_btn.setToolTip(t("remove"))
        self.every.setText(t("every"))
        self.ms.setText(t("ms"))
        self.key.setPlaceholderText(t("key_hint"))

        # Списки пересоздаём, но выбранный пункт сохраняем
        combos = [(self.mode, [t("mode_repeat"), t("mode_hold")])]
        if self.kind == "mouse":
            combos.append((self.target, [t(k) for k, _ in MOUSE_BUTTONS]))
        for combo, items in combos:
            idx = max(combo.currentIndex(), 0)
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(items)
            combo.setCurrentIndex(idx)
            combo.blockSignals(False)

        self.render_status()

    def render_status(self):
        text = self.win.tr(self.status_key)
        on = self.status_key in ("running", "held")
        if self.status.text() != text:
            self.status.setText(text)
        flag = "true" if on else "false"
        if self.status.property("on") != flag:
            set_prop(self.status, "on", flag)

    def set_status(self, key: str):
        self.status_key = key
        self.render_status()

    def refresh_enabled(self):
        repeat = self.mode.currentIndex() == 0
        self.interval_box.setVisible(repeat)
        self.apply_busy(self.win.running)

    def apply_busy(self, busy: bool):
        """Во время работы менять действие нельзя: только остановить."""
        self.target.setEnabled(not busy)
        self.key.setEnabled(not busy)
        self.mode.setEnabled(not busy)
        self.interval.setEnabled(not busy)
        self.remove_btn.setEnabled(not busy)

    def config(self):
        """Разбор настроек карточки. Возвращает (код ошибки, данные действия)."""
        repeat = self.mode.currentIndex() == 0
        if self.kind == "mouse":
            target = {"kind": "mouse", "button": MOUSE_BUTTONS[self.target.currentIndex()][1]}
        else:
            if self.key.captured is None:
                return "err_key", None
            name, scan, ext = self.key.captured
            target = {"kind": "keyboard", "name": name, "scan": scan, "ext": ext}
        if repeat:
            text = self.interval.text()
            if not text.isdigit() or int(text) < 1:
                return "err_interval", None
            target["hold"] = False
            target["interval"] = int(text) / 1000
        else:
            target["hold"] = True
        return None, target


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load_settings()
        self.lang = self.cfg.get("lang", "en")
        if self.lang not in ("ru", "en"):
            self.lang = "ru"
        self.theme_name = self.cfg.get("theme", "black")
        if self.theme_name not in THEMES:
            self.theme_name = "black"

        self.mouse_ctl = mouse.Controller()
        self.stop_event = threading.Event()
        self.running = False
        self.compact = False
        self.cards = []
        self.held = []               # что сейчас зажато (отпустим при стопе)
        self._drag = None
        self._summary = ("idle_summary", {})
        self._run_start = None      # момент старта (time.monotonic)
        self._elapsed = 0.0         # накопленное время, сек

        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(WIN_W)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.panel = Panel()
        outer.addWidget(self.panel)

        root = QVBoxLayout(self.panel)
        root.setContentsMargins(16, 12, 16, 0)
        root.setSpacing(10)

        # Верхняя строка: логотип, название, «+», кнопки окна
        top = QHBoxLayout()
        self.logo = QLabel()
        self.logo.setPixmap(load_logo(28))
        self.brand = QLabel()
        self.brand.setObjectName("brand")
        top.addWidget(self.logo)
        top.addSpacing(8)
        top.addWidget(self.brand)
        top.addStretch(1)

        # Обычная кнопка; меню открывается по нажатию (без стрелки, которая сдвигала значок)
        self.add_btn = QPushButton("+")
        self.add_btn.setObjectName("plus")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.clicked.connect(self.show_add_menu)
        self.add_menu = QMenu(self)
        self.act_add_mouse = QAction(self.add_menu)
        self.act_add_keyboard = QAction(self.add_menu)
        self.act_add_mouse.triggered.connect(lambda: self.add_card("mouse"))
        self.act_add_keyboard.triggered.connect(lambda: self.add_card("keyboard"))
        self.add_menu.addAction(self.act_add_mouse)
        self.add_menu.addAction(self.act_add_keyboard)
        top.addWidget(self.add_btn)
        top.addSpacing(4)

        self.pinned = bool(self.cfg.get("on_top", False))
        self.pin_btn = QPushButton("📌")
        self.pin_btn.setObjectName("pin")
        self.pin_btn.setCursor(Qt.PointingHandCursor)
        self.pin_btn.clicked.connect(self.toggle_pin)
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setFixedWidth(70)
        self.opacity_slider.setCursor(Qt.PointingHandCursor)
        self.opacity_slider.setValue(int(self.cfg.get("opacity", 100)))
        self.opacity_slider.valueChanged.connect(self.set_opacity)
        self.opacity_slider.sliderReleased.connect(self.save_opacity)
        top.addWidget(self.opacity_slider)
        top.addWidget(self.pin_btn)
        self.compact_btn = icon_button(self.toggle_compact)
        self.min_btn = icon_button(self.showMinimized)
        self.close_btn = icon_button(self.quit_app)
        self.min_btn.setText("–")
        self.close_btn.setText("×")
        top.addWidget(self.compact_btn)
        top.addWidget(self.min_btn)
        top.addWidget(self.close_btn)
        root.addLayout(top)

        # Список действий: прокручивается, ограничения по количеству нет
        self.list_widget = QWidget()
        self.list_widget.setObjectName("list")
        self.list_lay = QVBoxLayout(self.list_widget)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(10)
        self.hint = QLabel()
        self.hint.setObjectName("sub")
        self.hint.setAlignment(Qt.AlignCenter)
        self.list_lay.addWidget(self.hint)
        self.list_lay.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.list_widget)
        root.addWidget(self.scroll, 1)

        # Итог и кнопка запуска
        self.summary = QLabel()
        self.summary.setObjectName("sub")
        self.summary.setAlignment(Qt.AlignCenter)
        # Итог по центру, таймер работы справа от него
        status_row = QGridLayout()
        status_row.setColumnStretch(0, 1)
        status_row.setColumnStretch(1, 0)
        status_row.setColumnStretch(2, 1)
        status_row.addWidget(self.summary, 0, 1, Qt.AlignCenter)
        self.timer_label = QLabel("00:00:00")
        self.timer_label.setObjectName("sub")
        status_row.addWidget(self.timer_label, 0, 2, Qt.AlignRight)
        root.addLayout(status_row)

        self.tick = QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self._update_timer)

        self.start_btn = QPushButton()
        self.start_btn.setObjectName("primary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self.toggle)
        root.addWidget(self.start_btn)

        # Нижняя строка: тема слева, метка строго по центру, язык справа
        bottom = QGridLayout()
        bottom.setColumnStretch(0, 1)
        bottom.setColumnStretch(1, 0)
        bottom.setColumnStretch(2, 1)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("ghost")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.clicked.connect(self.toggle_theme)
        bottom.addWidget(self.theme_btn, 0, 0, Qt.AlignLeft)
        self.by_label = QLabel("by aporiaxk")
        self.by_label.setObjectName("by")
        bottom.addWidget(self.by_label, 0, 1, Qt.AlignCenter)
        self.lang_btn = QPushButton()
        self.lang_btn.setObjectName("ghost")
        self.lang_btn.setCursor(Qt.PointingHandCursor)
        self.lang_btn.setFixedWidth(56)
        self.lang_btn.clicked.connect(self.toggle_lang)
        bottom.addWidget(self.lang_btn, 0, 2, Qt.AlignRight)
        root.addLayout(bottom)

        # Полоска для изменения высоты (только вниз/вверх)
        self.grip = ResizeGrip(self)
        root.addSpacing(6)
        root.addWidget(self.grip)

        # Горячая клавиша F6 из любого окна
        self.bridge = Bridge()
        self.bridge.hotkey.connect(self.toggle)
        self.listener = keyboard.Listener(on_press=self._on_key_press)
        self.listener.daemon = True
        self.listener.start()


        self.apply_theme()
        self.retranslate()
        self.set_compact(False, initial=True)
        self.apply_pin()
        self.set_opacity(self.opacity_slider.value())

    # ---------- язык и тексты ----------

    def tr(self, key: str, **kw) -> str:
        ru, en = T[key]
        text = ru if self.lang == "ru" else en
        return text.format(**kw) if kw else text

    def toggle_lang(self):
        self.lang = "en" if self.lang == "ru" else "ru"
        self.cfg["lang"] = self.lang
        save_settings(self.cfg)
        self.retranslate()

    def retranslate(self):
        self.setWindowTitle(self.tr("title"))
        self.brand.setText(self.tr("title"))
        self.add_btn.setToolTip(self.tr("add_tip"))
        self.act_add_mouse.setText(self.tr("add_mouse"))
        self.act_add_keyboard.setText(self.tr("add_keyboard"))
        self.lang_btn.setText("RU" if self.lang == "ru" else "EN")
        self.lang_btn.setToolTip("Язык интерфейса" if self.lang == "ru" else "Interface language")
        self.theme_btn.setText(self.tr("change_theme"))
        self.min_btn.setToolTip(self.tr("minimize"))
        self.close_btn.setToolTip(self.tr("close"))
        self.hint.setText(self.tr("hint_empty"))
        self.set_compact_texts()
        for card in self.cards:
            card.retranslate()
        self.renumber()
        self.render_summary()
        self.render_start()

    def render_summary(self):
        key, kw = self._summary
        self.summary.setText(self.tr(key, **kw))

    def render_start(self):
        self.start_btn.setText(self.tr("stop") if self.running else self.tr("start"))

    def flash(self, key: str, **kw):
        self._summary = (key, kw)
        self.render_summary()

    # ---------- оформление ----------

    def theme(self) -> dict:
        return THEMES[self.theme_name]

    def apply_theme(self):
        t = self.theme()
        self.panel.set_colors(t["bg"], t["border"])
        self.setStyleSheet(qss(t))
        self.grip.update()

    def toggle_theme(self):
        self.theme_name = "white" if self.theme_name == "black" else "black"
        self.cfg["theme"] = self.theme_name
        save_settings(self.cfg)
        self.apply_theme()

    def set_compact_texts(self):
        self.compact_btn.setText("▴" if self.compact else "▾")
        self.compact_btn.setToolTip(self.tr("compact_off" if self.compact else "compact_on"))
        self.pin_btn.setToolTip(self.tr("pin"))
        self.opacity_slider.setToolTip(self.tr("opacity"))

    def set_compact(self, on: bool, initial: bool = False):
        self.compact = on
        self.scroll.setVisible(not on)
        self.grip.setVisible(not on)
        self.set_compact_texts()
        if on:
            self.setMinimumHeight(COMPACT_H)
            self.setMaximumHeight(COMPACT_H)
            self.resize(WIN_W, COMPACT_H)
        else:
            self.setMinimumHeight(MIN_H)
            self.setMaximumHeight(MAX_H)
            saved = int(self.cfg.get("height", DEFAULT_H))
            self.resize(WIN_W, max(MIN_H, min(MAX_H, saved)))

    def set_opacity(self, value: int):
        # не даём окну полностью исчезнуть: минимум 30%
        self.setWindowOpacity(max(30, value) / 100)

    def save_opacity(self):
        self.cfg["opacity"] = self.opacity_slider.value()
        save_settings(self.cfg)

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.cfg["on_top"] = self.pinned
        save_settings(self.cfg)
        self.apply_pin()

    def apply_pin(self):
        flags = Qt.FramelessWindowHint
        if self.pinned:
            flags |= Qt.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if was_visible:
            # смена флагов окна прячет его, поэтому показываем снова
            self.show()
        set_prop(self.pin_btn, "on", "true" if self.pinned else "false")

    def toggle_compact(self):
        self.set_compact(not self.compact)

    def set_height(self, h: int):
        h = max(MIN_H, min(MAX_H, h))
        self.resize(WIN_W, h)

    def save_height(self):
        self.cfg["height"] = self.height()
        save_settings(self.cfg)

    # ---------- список действий ----------

    def show_add_menu(self):
        if self.running:
            return
        pos = self.add_btn.mapToGlobal(QPoint(0, self.add_btn.height()))
        self.add_menu.popup(pos)

    def add_card(self, kind: str):
        if self.running:
            return
        card = ActionCard(kind, self, self.remove_card)
        self.cards.append(card)
        self.list_lay.insertWidget(self.list_lay.count() - 1, card)
        self.renumber()
        self.update_hint()

    def remove_card(self, card: ActionCard):
        if self.running:
            return
        self.cards.remove(card)
        self.list_lay.removeWidget(card)
        card.deleteLater()
        self.renumber()
        self.update_hint()

    def renumber(self):
        for i, card in enumerate(self.cards, 1):
            kind = "caption_mouse" if card.kind == "mouse" else "caption_keyboard"
            card.cap.setText(f"{self.tr('action_n', n=i)}  ·  {self.tr(kind)}")

    def update_hint(self):
        self.hint.setVisible(not self.cards)

    # ---------- запуск и остановка ----------

    def _on_key_press(self, key):
        # Вызывается из фонового потока pynput: передаём сигналом в окно
        if key == HOTKEY:
            self.bridge.hotkey.emit()

    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self):
        if not self.cards:
            self.flash("err_none")
            return

        jobs = []
        for i, card in enumerate(self.cards, 1):
            err, target = card.config()
            if err:
                self.flash(err, name=self.tr("action_n", n=i))
                return
            jobs.append((card, target))

        self.running = True
        self.stop_event.clear()
        for card in self.cards:
            card.apply_busy(True)
        for card, target in jobs:
            if target["hold"]:
                self._press(target)
                self.held.append(target)
                card.set_status("held")
            else:
                card.set_status("running")
                threading.Thread(target=self._repeat_worker, args=(target,), daemon=True).start()
        self._elapsed = 0.0
        self._run_start = time.monotonic()
        self.tick.start()
        self._update_timer()
        self.render_start()
        self.flash("running_summary", n=len(jobs))

    def stop(self):
        self.running = False
        self.stop_event.set()
        if self._run_start is not None:
            self._elapsed += time.monotonic() - self._run_start
            self._run_start = None
        self.tick.stop()
        self._update_timer()
        for target in self.held:
            self._release(target)
        self.held.clear()
        for card in self.cards:
            card.set_status("ready")
            card.apply_busy(False)
        self.render_start()
        self.flash("idle_summary")

    def _update_timer(self):
        total = self._elapsed
        if self._run_start is not None:
            total += time.monotonic() - self._run_start
        secs = int(total)
        h, rem = divmod(secs, 3600)
        m, sec = divmod(rem, 60)
        self.timer_label.setText(f"{h:02d}:{m:02d}:{sec:02d}")

    def _press(self, target: dict):
        if target["kind"] == "mouse":
            self.mouse_ctl.press(target["button"])
        else:
            send_scancode(target["scan"], target["ext"], True)

    def _release(self, target: dict):
        if target["kind"] == "mouse":
            self.mouse_ctl.release(target["button"])
        else:
            send_scancode(target["scan"], target["ext"], False)

    def _repeat_worker(self, target: dict):
        """Кликать постоянно: нажатие повторяется на своём интервале до стопа."""
        while not self.stop_event.is_set():
            if target["kind"] == "mouse":
                self.mouse_ctl.click(target["button"])
            else:
                send_scancode(target["scan"], target["ext"], True)
                time.sleep(KEY_HOLD)
                send_scancode(target["scan"], target["ext"], False)
            self.stop_event.wait(target["interval"])

    # ---------- окно ----------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag = None

    def closeEvent(self, event):
        # Закрытие любым способом (в том числе Alt+F4) полностью выходит из программы
        self.quit_app()
        event.accept()

    def quit_app(self):
        self.stop()
        self.listener.stop()
        QApplication.quit()


def main():
    if sys.platform == "win32":
        # Отдельный идентификатор приложения: панель задач показывает наш логотип, а не значок Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("aporiaxk.newclicker")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(load_logo(256)))
    win = Window()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
