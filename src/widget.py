"""Frameless high-DPI dark-mode desktop focus widget built with PySide6."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import (
    QPoint,
    QRect,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .dialogs import QuickAddDialog, SettingsDialog
from .mobile_bridge import (
    MobileSyncServer,
    build_sync_bundle,
    get_effective_quote_offset,
    push_gist_sync,
)
from .models import CalendarEvent, DaySnapshot
from .paths import get_asset_path
from .quotes import DailyQuote, get_quote_for_date, load_quotes
from .scheduler import (
    build_snapshot,
    compute_progress,
    format_countdown,
    format_day_header,
    format_duration_brief,
    get_local_now,
)
from .sync_engine import ConfigManager, ScheduleRepository


WIDGET_QSS = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QFrame#Shell {
    background-color: #16181D;
    border: 1px solid #2C313D;
    border-radius: 16px;
}
QFrame#NowCard {
    background-color: #1E232C;
    border: 1px solid #303746;
    border-radius: 12px;
}
QFrame#NextCard {
    background-color: #1B1F27;
    border: 1px solid #2A303C;
    border-radius: 12px;
}
QFrame#AgendaCard {
    background-color: #1A1D24;
    border: 1px solid #272C37;
    border-radius: 12px;
}
QFrame#QuoteCard {
    background-color: #1B1F28;
    border: 1px solid #2E3545;
    border-radius: 11px;
}
QFrame#MiniCard {
    background-color: #16181D;
    border: 1px solid #323846;
    border-radius: 14px;
}
QLabel#HeaderDate {
    color: #F2F5FA;
    font-size: 14px;
    font-weight: 700;
}
QLabel#HeaderClock {
    color: #9AA3B5;
    font-size: 12px;
    font-weight: 600;
}
QLabel#ProgressPill {
    background-color: #242934;
    color: #A8B3C6;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#SectionTag {
    color: #8D96A8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.5px;
}
QLabel#NowTitle {
    color: #F6F8FC;
    font-size: 15px;
    font-weight: 700;
}
QLabel#NextTitle {
    color: #E7ECF5;
    font-size: 13px;
    font-weight: 600;
}
QLabel#SubMeta {
    color: #9BA5B8;
    font-size: 11.5px;
}
QLabel#EndHighlight {
    background-color: #2A3140;
    color: #F3F6FC;
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11.5px;
    font-weight: 700;
}
QLabel#NextTimePill {
    background-color: #242A36;
    color: #DCE3F0;
    border-radius: 7px;
    padding: 3px 8px;
    font-size: 11.5px;
    font-weight: 600;
}
QLabel#CountdownNow {
    color: #8CD9B8;
    font-size: 12px;
    font-weight: 700;
}
QLabel#CountdownNext {
    color: #A7B4CA;
    font-size: 11.5px;
    font-weight: 600;
}
QLabel#OverlapNote {
    color: #D4A548;
    font-size: 11px;
}
QLabel#FooterStatus {
    color: #70798C;
    font-size: 10.5px;
}
QPushButton#IconBtn {
    background-color: transparent;
    color: #9AA3B5;
    border: none;
    border-radius: 7px;
    padding: 3px 6px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#IconBtn:hover {
    background-color: #272D38;
    color: #F3F5FA;
}
QPushButton#NavBtn {
    background-color: #222731;
    color: #B4BDCE;
    border: 1px solid #2E3442;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}
QPushButton#NavBtn:hover {
    background-color: #2D3340;
    color: #FFFFFF;
}
QScrollArea {
    background: transparent;
    border: none;
}
QWidget#ScrollBody {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 5px;
    margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: #353C4B;
    border-radius: 2px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #4C566A;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


def _hex_rgba(hex_color: str, alpha: int) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long

    _HWND_TOPMOST = wintypes.HWND(-1)
    _HWND_NOTOPMOST = wintypes.HWND(-2)
    _HWND_BOTTOM = wintypes.HWND(1)
    _SWP_NOSIZE = 0x0001
    _SWP_NOMOVE = 0x0002
    _SWP_NOACTIVATE = 0x0010
    _GWL_EXSTYLE = -20
    _WS_EX_TOPMOST = 0x00000008


def _win32_set_layer(hwnd_int: int, layer: str) -> None:
    if sys.platform != "win32" or not hwnd_int:
        return
    hwnd = wintypes.HWND(hwnd_int)
    target = (
        _HWND_TOPMOST
        if layer == "top"
        else (_HWND_BOTTOM if layer == "bottom" else _HWND_NOTOPMOST)
    )
    _user32.SetWindowPos(
        hwnd, target, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE
    )


def _win32_is_topmost(hwnd_int: int) -> bool:
    if sys.platform != "win32" or not hwnd_int:
        return False
    ex = _user32.GetWindowLongW(wintypes.HWND(hwnd_int), _GWL_EXSTYLE)
    return bool(ex & _WS_EX_TOPMOST)


class SyncWorker(QThread):
    finished_sync = Signal(bool, str)

    def __init__(self, repo: ScheduleRepository) -> None:
        super().__init__()
        self.repo = repo

    def run(self) -> None:
        ok, msg = self.repo.sync_remote()
        self.finished_sync.emit(ok, msg)


class GistPushWorker(QThread):
    finished_push = Signal(bool, str)

    def __init__(self, config: ConfigManager, bundle: dict) -> None:
        super().__init__()
        self.config = config
        self.bundle = bundle

    def run(self) -> None:
        ok, msg = push_gist_sync(self.config, self.bundle)
        self.finished_push.emit(ok, msg)


class AgendaRow(QFrame):
    toggled_done = Signal(str)
    deleted_custom = Signal(str)

    def __init__(
        self,
        event: CalendarEvent,
        state: str,  # "done" | "now" | "next" | "upcoming"
        manually_done: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.cal_event = event
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        if state == "now":
            bg = _hex_rgba(event.color, 38)
            border = _hex_rgba(event.color, 130)
        elif state == "next":
            bg = "#212631"
            border = "#353D4E"
        else:
            bg = "transparent"
            border = "transparent"

        self.setStyleSheet(
            f"AgendaRow {{ background-color: {bg}; border: 1px solid {border}; border-radius: 8px; }}"
            f"AgendaRow:hover {{ background-color: #242A35; }}"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(8)

        # Check button
        chk_btn = QPushButton("✓" if (state == "done" or manually_done) else ("●" if state == "now" else "○"))
        chk_btn.setFixedSize(20, 20)
        chk_btn.setToolTip("点击切换完成状态")
        if state == "done" or manually_done:
            chk_color = "#6E778A"
        elif state == "now":
            chk_color = event.color
        else:
            chk_color = "#778195"
        chk_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; color: {chk_color}; font-size: 12px; font-weight: bold; }}"
            f"QPushButton:hover {{ color: #FFFFFF; }}"
        )
        chk_btn.clicked.connect(lambda: self.toggled_done.emit(event.id))
        row.addWidget(chk_btn)

        # Category vertical bar
        bar = QFrame()
        bar.setFixedWidth(3)
        bar.setFixedHeight(26)
        bar_alpha = 110 if (state == "done" or manually_done) else 255
        bar.setStyleSheet(f"background-color: {_hex_rgba(event.color, bar_alpha)}; border-radius: 1.5px;")
        row.addWidget(bar)

        # Time range column
        time_lbl = QLabel(event.time_range_label)
        time_lbl.setFixedWidth(84)
        time_color = "#636B7C" if (state == "done" or manually_done) else ("#ECEFF5" if state == "now" else "#9BA5B8")
        time_lbl.setStyleSheet(f"color: {time_color}; font-size: 11px; font-weight: 600;")
        row.addWidget(time_lbl)

        # Title + optional location
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        title_lbl = QLabel(event.title)
        title_lbl.setWordWrap(True)
        title_color = "#6B7385" if (state == "done" or manually_done) else ("#FFFFFF" if state == "now" else "#DDE2EC")
        strike = "text-decoration: line-through;" if manually_done else ""
        weight = "700" if state == "now" else "500"
        title_lbl.setStyleSheet(f"color: {title_color}; font-size: 12px; font-weight: {weight}; {strike}")
        text_col.addWidget(title_lbl)

        if event.location:
            loc_lbl = QLabel(f"📍 {event.location}")
            loc_lbl.setStyleSheet("color: #798296; font-size: 10.5px;")
            text_col.addWidget(loc_lbl)

        row.addLayout(text_col, 1)

        # Right status pill
        if state == "now":
            tag = QLabel("进行中")
            tag.setFixedHeight(20)
            tag.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            tag.setStyleSheet(
                f"background-color: {_hex_rgba(event.color, 55)}; color: #FFFFFF;"
                f"border: 1px solid {_hex_rgba(event.color, 170)}; border-radius: 6px;"
                f"padding: 1px 7px; font-size: 10px; font-weight: 700;"
            )
            row.addWidget(tag, 0, Qt.AlignmentFlag.AlignVCenter)
        elif state == "next":
            tag = QLabel("下一件")
            tag.setFixedHeight(20)
            tag.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            tag.setStyleSheet(
                "background-color: #2A3242; color: #C7D4EC; border-radius: 6px;"
                "padding: 1px 7px; font-size: 10px; font-weight: 600;"
            )
            row.addWidget(tag, 0, Qt.AlignmentFlag.AlignVCenter)

        if event.is_custom:
            del_btn = QPushButton("×")
            del_btn.setFixedSize(18, 18)
            del_btn.setToolTip("删除这条临时日程")
            del_btn.setStyleSheet(
                "QPushButton { background: transparent; border: none; color: #788092; font-size: 13px; }"
                "QPushButton:hover { color: #E06C75; }"
            )
            del_btn.clicked.connect(lambda: self.deleted_custom.emit(event.id))
            row.addWidget(del_btn)

        # Tooltip with details
        tips = [
            f"{event.title}",
            f"时间：{event.time_range_label}（{format_duration_brief(event.duration_seconds)}）",
            f"分类：{event.category}",
        ]
        if event.location:
            tips.append(f"地点：{event.location}")
        if event.description:
            tips.append(f"备注：{event.description[:140]}")
        if event.url:
            tips.append("双击可在浏览器中打开原日程")
        self.setToolTip("\n".join(tips))

    def mouseDoubleClickEvent(self, a0) -> None:  # type: ignore[override]
        if self.cal_event.url:
            QDesktopServices.openUrl(QUrl(self.cal_event.url))
        super().mouseDoubleClickEvent(a0)


class DailyFocusWidget(QWidget):
    remote_mutated = Signal()

    def __init__(
        self,
        data_dir: Path,
        config: ConfigManager,
        repo: ScheduleRepository,
        enable_server: bool = True,
    ) -> None:
        super().__init__()
        self.data_dir = data_dir
        self.config = config
        self.repo = repo
        self._quotes: list[DailyQuote] = load_quotes(self.data_dir)
        self._current_quote: DailyQuote = self._quotes[0]
        self._gist_worker: GistPushWorker | None = None

        self._drag_pos: QPoint | None = None
        self._viewing_date: date = get_local_now().date()
        self._last_day: date = self._viewing_date
        self._agenda_signature: tuple | None = None
        self._all_day_expanded: bool = False
        self._pulse_on: bool = True
        self._last_tray_tip: str = ""
        self._notified_keys: set[tuple[str, str]] = set()
        self._sync_worker: SyncWorker | None = None
        self._compact_mode: bool = bool(self.config.get("compact_mode", False))
        self._full_size_cache: tuple[int, int] = (432, 748)
        self._topmost_tick_counter: int = 0
        self._quote_sig: tuple | None = None

        self.remote_mutated.connect(self._on_remote_mutated)
        self.mobile_server: MobileSyncServer | None = None
        if enable_server and bool(self.config.get("mobile_sync_enabled", True)):
            self.mobile_server = MobileSyncServer(
                self.data_dir,
                self.config,
                self.repo,
                on_remote_mutation=lambda: self.remote_mutated.emit(),
            )
            self.mobile_server.start()

        self.setWindowTitle("DailyFocus · 从 Notion 日历到置顶计划")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(WIDGET_QSS)

        icon_path = get_asset_path("app.ico")
        if icon_path.exists():
            self.app_icon = QIcon(str(icon_path))
        else:
            self.app_icon = self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon)
        self.setWindowIcon(self.app_icon)

        self._build_ui()
        self._setup_tray()
        self._pin_shortcut = QShortcut(QKeySequence("Ctrl+P"), self)
        self._pin_shortcut.activated.connect(self.toggle_pinned)
        self._apply_window_settings(initial=True)
        self._restore_geometry()

        # 1-second live clock & countdown timer
        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(1000)
        self.tick_timer.timeout.connect(self._on_tick)
        self.tick_timer.start()

        # 5-second local schedule.json hot-reload check
        self.watch_timer = QTimer(self)
        self.watch_timer.setInterval(5000)
        self.watch_timer.timeout.connect(self._on_watch_local)
        self.watch_timer.start()

        # Remote sync timer (active only when Notion Token or ICS is configured)
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self.trigger_sync)
        self._reset_sync_timer()

        self._on_tick()

    # ---------------- UI Construction ----------------

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(0)

        # ---- FULL MODE SHELL ----
        self.full_shell = QFrame()
        self.full_shell.setObjectName("Shell")
        full_lay = QVBoxLayout(self.full_shell)
        full_lay.setContentsMargins(14, 12, 14, 10)
        full_lay.setSpacing(10)

        # Header Bar
        hdr = QHBoxLayout()
        hdr.setSpacing(3)

        hdr_left = QVBoxLayout()
        hdr_left.setSpacing(1)
        self.hdr_date_lbl = QLabel("")
        self.hdr_date_lbl.setObjectName("HeaderDate")
        self.hdr_date_lbl.setMinimumWidth(104)
        self.hdr_clock_lbl = QLabel("")
        self.hdr_clock_lbl.setObjectName("HeaderClock")
        self.hdr_clock_lbl.setMinimumWidth(104)
        hdr_left.addWidget(self.hdr_date_lbl)
        hdr_left.addWidget(self.hdr_clock_lbl)
        hdr.addLayout(hdr_left)

        self.progress_pill = QLabel("今日 0/0")
        self.progress_pill.setObjectName("ProgressPill")
        self.progress_pill.setFixedHeight(22)
        hdr.addWidget(self.progress_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        hdr.addStretch(1)

        self.pin_btn = QPushButton("📌 已置顶")
        self.pin_btn.setFixedHeight(22)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.clicked.connect(self.toggle_pinned)

        self.mini_btn = QPushButton("▬")
        self.mini_btn.setObjectName("IconBtn")
        self.mini_btn.setFixedSize(22, 22)
        self.mini_btn.setToolTip("切换到桌面精简浮条模式")
        self.mini_btn.clicked.connect(lambda: self.set_compact_mode(True))

        self.add_btn = QPushButton("＋")
        self.add_btn.setObjectName("IconBtn")
        self.add_btn.setFixedSize(22, 22)
        self.add_btn.setToolTip("快速添加临时日程")
        self.add_btn.clicked.connect(self._open_quick_add)

        self.sync_btn = QPushButton("↻")
        self.sync_btn.setObjectName("IconBtn")
        self.sync_btn.setFixedSize(22, 22)
        self.sync_btn.setToolTip("刷新本地/远端日程")
        self.sync_btn.clicked.connect(self.trigger_sync)

        self.phone_btn = QPushButton("📱")
        self.phone_btn.setObjectName("IconBtn")
        self.phone_btn.setFixedSize(22, 22)
        self.phone_btn.setToolTip("手机同步小程序（APK 小组件置顶 & 扫码同步）")
        self.phone_btn.clicked.connect(lambda: self._open_settings(initial_tab=2))

        self.cfg_btn = QPushButton("⚙")
        self.cfg_btn.setObjectName("IconBtn")
        self.cfg_btn.setFixedSize(22, 22)
        self.cfg_btn.setToolTip("设置（层级/透明度/语录/Notion同步）")
        self.cfg_btn.clicked.connect(lambda: self._open_settings(initial_tab=0))

        self.hide_btn = QPushButton("×")
        self.hide_btn.setObjectName("IconBtn")
        self.hide_btn.setFixedSize(22, 22)
        self.hide_btn.setToolTip("隐藏到右下角托盘")
        self.hide_btn.clicked.connect(self.hide)

        for b in (self.pin_btn, self.mini_btn, self.add_btn, self.sync_btn, self.phone_btn, self.cfg_btn, self.hide_btn):
            hdr.addWidget(b)
        full_lay.addLayout(hdr)

        # ---- CARD 0: DAILY INSPIRATIONAL QUOTE (双端每日同步励志语录) ----
        self.quote_card = QFrame()
        self.quote_card.setObjectName("QuoteCard")
        self.quote_card.setCursor(Qt.CursorShape.PointingHandCursor)
        q_outer = QHBoxLayout(self.quote_card)
        q_outer.setContentsMargins(0, 0, 0, 0)
        q_outer.setSpacing(0)

        self.quote_accent = QFrame()
        self.quote_accent.setFixedWidth(4)
        self.quote_accent.setStyleSheet(
            "background-color: #E08E79; border-top-left-radius: 11px; border-bottom-left-radius: 11px;"
        )
        q_outer.addWidget(self.quote_accent)

        q_body = QVBoxLayout()
        q_body.setContentsMargins(11, 8, 10, 8)
        q_body.setSpacing(4)

        q_top = QHBoxLayout()
        q_top.setSpacing(6)
        self.quote_tag_lbl = QLabel("✦ 每日共鸣")
        self.quote_tag_lbl.setStyleSheet("color: #E08E79; font-size: 10.5px; font-weight: 700;")
        self.quote_author_lbl = QLabel("")
        self.quote_author_lbl.setStyleSheet("color: #B4BECE; font-size: 10.5px; font-weight: 600;")
        self.quote_next_btn = QPushButton("⟳")
        self.quote_next_btn.setObjectName("IconBtn")
        self.quote_next_btn.setFixedSize(20, 18)
        self.quote_next_btn.setToolTip("换一条今日语录（手机同步时将自动对齐；次日 00:00 自动更新）")
        self.quote_next_btn.clicked.connect(self.cycle_daily_quote)
        q_top.addWidget(self.quote_tag_lbl)
        q_top.addStretch()
        q_top.addWidget(self.quote_author_lbl)
        q_top.addWidget(self.quote_next_btn)
        q_body.addLayout(q_top)

        self.quote_zh_lbl = QLabel("")
        self.quote_zh_lbl.setWordWrap(True)
        self.quote_zh_lbl.setStyleSheet("color: #EFF3FA; font-size: 11.5px; font-weight: 600;")
        q_body.addWidget(self.quote_zh_lbl)

        self.quote_en_lbl = QLabel("")
        self.quote_en_lbl.setWordWrap(True)
        self.quote_en_lbl.setStyleSheet("color: #8D98AD; font-size: 10px; font-style: italic;")
        q_body.addWidget(self.quote_en_lbl)

        q_outer.addLayout(q_body, 1)
        self.quote_card.mouseDoubleClickEvent = self._copy_quote_to_clipboard  # type: ignore[method-assign]
        full_lay.addWidget(self.quote_card)

        # ---- CARD 1: NOW (此刻要做的事情 + 持续时间的终末) ----
        self.now_card = QFrame()
        self.now_card.setObjectName("NowCard")
        now_outer = QHBoxLayout(self.now_card)
        now_outer.setContentsMargins(0, 0, 0, 0)
        now_outer.setSpacing(0)

        self.now_accent = QFrame()
        self.now_accent.setFixedWidth(4)
        self.now_accent.setStyleSheet("background-color: #4FA882; border-top-left-radius: 12px; border-bottom-left-radius: 12px;")
        now_outer.addWidget(self.now_accent)

        now_body = QVBoxLayout()
        now_body.setContentsMargins(12, 10, 12, 10)
        now_body.setSpacing(6)

        now_top = QHBoxLayout()
        now_top.setSpacing(6)
        self.now_dot = QLabel("●")
        self.now_dot.setStyleSheet("color: #4FA882; font-size: 11px;")
        self.now_tag = QLabel("此刻进行中")
        self.now_tag.setObjectName("SectionTag")
        self.now_cat_pill = QLabel("")
        self.now_end_pill = QLabel("")
        self.now_end_pill.setObjectName("EndHighlight")
        now_top.addWidget(self.now_dot)
        now_top.addWidget(self.now_tag)
        now_top.addWidget(self.now_cat_pill)
        now_top.addStretch()
        now_top.addWidget(self.now_end_pill)
        now_body.addLayout(now_top)

        self.now_title = QLabel("正在加载日程…")
        self.now_title.setObjectName("NowTitle")
        self.now_title.setWordWrap(True)
        now_body.addWidget(self.now_title)

        now_meta = QHBoxLayout()
        now_meta.setSpacing(8)
        self.now_span_lbl = QLabel("")
        self.now_span_lbl.setObjectName("SubMeta")
        self.now_countdown_lbl = QLabel("")
        self.now_countdown_lbl.setObjectName("CountdownNow")
        now_meta.addWidget(self.now_span_lbl)
        now_meta.addStretch()
        now_meta.addWidget(self.now_countdown_lbl)
        now_body.addLayout(now_meta)

        self.now_progress = QProgressBar()
        self.now_progress.setRange(0, 1000)
        self.now_progress.setTextVisible(False)
        self.now_progress.setFixedHeight(6)
        now_body.addWidget(self.now_progress)

        self.now_overlap_lbl = QLabel("")
        self.now_overlap_lbl.setObjectName("OverlapNote")
        self.now_overlap_lbl.setWordWrap(True)
        self.now_overlap_lbl.hide()
        now_body.addWidget(self.now_overlap_lbl)

        now_outer.addLayout(now_body, 1)
        full_lay.addWidget(self.now_card)

        # ---- CARD 2: NEXT (下一件要做的事情 + 持续时间的始终) ----
        self.next_card = QFrame()
        self.next_card.setObjectName("NextCard")
        next_outer = QHBoxLayout(self.next_card)
        next_outer.setContentsMargins(0, 0, 0, 0)
        next_outer.setSpacing(0)

        self.next_accent = QFrame()
        self.next_accent.setFixedWidth(4)
        self.next_accent.setStyleSheet("background-color: #9575CD; border-top-left-radius: 12px; border-bottom-left-radius: 12px;")
        next_outer.addWidget(self.next_accent)

        next_body = QVBoxLayout()
        next_body.setContentsMargins(12, 9, 12, 9)
        next_body.setSpacing(5)

        next_top = QHBoxLayout()
        next_top.setSpacing(6)
        self.next_tag = QLabel("下一件事")
        self.next_tag.setObjectName("SectionTag")
        self.next_cat_pill = QLabel("")
        self.next_countdown_lbl = QLabel("")
        self.next_countdown_lbl.setObjectName("CountdownNext")
        next_top.addWidget(self.next_tag)
        next_top.addWidget(self.next_cat_pill)
        next_top.addStretch()
        next_top.addWidget(self.next_countdown_lbl)
        next_body.addLayout(next_top)

        self.next_title = QLabel("暂无后续日程")
        self.next_title.setObjectName("NextTitle")
        self.next_title.setWordWrap(True)
        next_body.addWidget(self.next_title)

        next_bottom = QHBoxLayout()
        next_bottom.setSpacing(6)
        self.next_span_pill = QLabel("")
        self.next_span_pill.setObjectName("NextTimePill")
        self.next_dur_lbl = QLabel("")
        self.next_dur_lbl.setObjectName("SubMeta")
        next_bottom.addWidget(self.next_span_pill)
        next_bottom.addWidget(self.next_dur_lbl)
        next_bottom.addStretch()
        next_body.addLayout(next_bottom)

        next_outer.addLayout(next_body, 1)
        full_lay.addWidget(self.next_card)

        # ---- CARD 3: TODAY AGENDA (今天要做的事情全览) ----
        self.agenda_card = QFrame()
        self.agenda_card.setObjectName("AgendaCard")
        ag_lay = QVBoxLayout(self.agenda_card)
        ag_lay.setContentsMargins(10, 9, 10, 9)
        ag_lay.setSpacing(6)

        ag_hdr = QHBoxLayout()
        ag_hdr.setSpacing(5)
        self.ag_title_lbl = QLabel("今日日程")
        self.ag_title_lbl.setObjectName("SectionTag")
        ag_hdr.addWidget(self.ag_title_lbl)

        self.allday_toggle_btn = QPushButton("")
        self.allday_toggle_btn.setObjectName("NavBtn")
        self.allday_toggle_btn.clicked.connect(self._toggle_allday_section)
        self.allday_toggle_btn.hide()
        ag_hdr.addWidget(self.allday_toggle_btn)

        ag_hdr.addStretch()

        prev_btn = QPushButton("‹")
        prev_btn.setObjectName("NavBtn")
        prev_btn.setFixedWidth(24)
        prev_btn.setToolTip("查看前一天")
        prev_btn.clicked.connect(lambda: self._shift_view_date(-1))

        today_btn = QPushButton("今天")
        today_btn.setObjectName("NavBtn")
        today_btn.clicked.connect(self._reset_to_today)

        next_btn = QPushButton("›")
        next_btn.setObjectName("NavBtn")
        next_btn.setFixedWidth(24)
        next_btn.setToolTip("查看后一天")
        next_btn.clicked.connect(lambda: self._shift_view_date(1))

        ag_hdr.addWidget(prev_btn)
        ag_hdr.addWidget(today_btn)
        ag_hdr.addWidget(next_btn)
        ag_lay.addLayout(ag_hdr)

        # Collapsible all-day milestone strip
        self.allday_box = QWidget()
        self.allday_lay = QVBoxLayout(self.allday_box)
        self.allday_lay.setContentsMargins(2, 0, 2, 4)
        self.allday_lay.setSpacing(3)
        self.allday_box.hide()
        ag_lay.addWidget(self.allday_box)

        # Scrollable timed agenda list
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_body = QWidget()
        self.scroll_body.setObjectName("ScrollBody")
        self.agenda_list_lay = QVBoxLayout(self.scroll_body)
        self.agenda_list_lay.setContentsMargins(0, 0, 2, 0)
        self.agenda_list_lay.setSpacing(4)
        self.agenda_list_lay.addStretch()
        self.scroll_area.setWidget(self.scroll_body)
        ag_lay.addWidget(self.scroll_area, 1)

        full_lay.addWidget(self.agenda_card, 1)

        # Footer status + resize grip
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 0, 0)
        self.footer_lbl = QLabel("实时刷新中")
        self.footer_lbl.setObjectName("FooterStatus")
        footer.addWidget(self.footer_lbl, 1)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(14, 14)
        self.grip.setStyleSheet("background: transparent;")
        footer.addWidget(self.grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        full_lay.addLayout(footer)

        outer.addWidget(self.full_shell)

        # ---- MINI HUD BAR SHELL ----
        self.mini_shell = QFrame()
        self.mini_shell.setObjectName("MiniCard")
        mini_lay = QVBoxLayout(self.mini_shell)
        mini_lay.setContentsMargins(12, 8, 10, 8)
        mini_lay.setSpacing(4)

        m_row1 = QHBoxLayout()
        m_row1.setSpacing(6)
        self.mini_now_dot = QLabel("●")
        self.mini_now_title = QLabel("")
        self.mini_now_title.setStyleSheet("color: #F4F7FC; font-size: 12.5px; font-weight: 700;")
        self.mini_now_end = QLabel("")
        self.mini_now_end.setStyleSheet("color: #8CD9B8; font-size: 11.5px; font-weight: 700;")
        self.mini_pin_btn = QPushButton("📌")
        self.mini_pin_btn.setFixedSize(24, 22)
        self.mini_pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mini_pin_btn.clicked.connect(self.toggle_pinned)

        expand_btn = QPushButton("展开")
        expand_btn.setObjectName("NavBtn")
        expand_btn.setFixedHeight(22)
        expand_btn.setToolTip("展开完整今日日程面板（也可双击浮条）")
        expand_btn.clicked.connect(lambda: self.set_compact_mode(False))
        m_row1.addWidget(self.mini_now_dot)
        m_row1.addWidget(self.mini_now_title, 1)
        m_row1.addWidget(self.mini_now_end)
        m_row1.addWidget(self.mini_pin_btn)
        m_row1.addWidget(expand_btn)
        mini_lay.addLayout(m_row1)

        self.mini_progress = QProgressBar()
        self.mini_progress.setRange(0, 1000)
        self.mini_progress.setTextVisible(False)
        self.mini_progress.setFixedHeight(3)
        mini_lay.addWidget(self.mini_progress)

        m_row2 = QHBoxLayout()
        m_row2.setSpacing(6)
        self.mini_next_dot = QLabel("▸")
        self.mini_next_title = QLabel("")
        self.mini_next_title.setStyleSheet("color: #B4BDCE; font-size: 11.5px;")
        self.mini_next_span = QLabel("")
        self.mini_next_span.setStyleSheet("color: #939EB2; font-size: 11px; font-weight: 600;")
        m_row2.addWidget(self.mini_next_dot)
        m_row2.addWidget(self.mini_next_title, 1)
        m_row2.addWidget(self.mini_next_span)
        mini_lay.addLayout(m_row2)

        self.mini_quote_lbl = QLabel("")
        self.mini_quote_lbl.setStyleSheet("color: #CFA86A; font-size: 10.5px; font-weight: 500;")
        mini_lay.addWidget(self.mini_quote_lbl)

        self.mini_shell.hide()
        outer.addWidget(self.mini_shell)

    # ---------------- Tray & Window Behavior ----------------

    def _build_context_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background-color: #1B1E25; color: #ECEFF4; border: 1px solid #303746; padding: 4px; }"
            "QMenu::item { padding: 6px 16px; border-radius: 4px; }"
            "QMenu::item:selected { background-color: #2D3442; }"
        )

        act_show = QAction("显示 / 置前", menu)
        act_show.triggered.connect(self.bring_to_front)
        menu.addAction(act_show)

        act_pin = QAction("📌 钉在所有应用上方 (Pinned)", menu)
        act_pin.setCheckable(True)
        act_pin.setChecked(self.is_pinned())
        act_pin.triggered.connect(self.set_pinned)
        menu.addAction(act_pin)

        act_lock = QAction("🔒 锁定窗口位置（防误触拖动）", menu)
        act_lock.setCheckable(True)
        act_lock.setChecked(self.is_position_locked())
        act_lock.triggered.connect(self.set_position_locked)
        menu.addAction(act_lock)

        act_compact = QAction("▬ 精简浮条模式", menu)
        act_compact.setCheckable(True)
        act_compact.setChecked(self.is_compact())
        act_compact.triggered.connect(lambda checked: self.set_compact_mode(checked))
        menu.addAction(act_compact)

        op_menu = menu.addMenu("窗口透明度")
        cur_op = int(round(float(self.config.get("opacity", 0.94)) * 100))
        for pct, lbl in [(100, "100%（不透明）"), (94, "94%（默认微透）"), (85, "85%（半透明）"), (75, "75%（高透）")]:
            a = QAction(lbl, op_menu)
            a.setCheckable(True)
            a.setChecked(abs(cur_op - pct) <= 3)
            a.triggered.connect(lambda _=False, p=pct: self._set_opacity_percent(p))
            op_menu.addAction(a)

        menu.addSeparator()

        act_add = QAction("＋ 快速添加临时日程", menu)
        act_add.triggered.connect(self._open_quick_add)
        menu.addAction(act_add)

        act_sync = QAction("↻ 立即刷新 / 同步", menu)
        act_sync.triggered.connect(self.trigger_sync)
        menu.addAction(act_sync)

        act_quote = QAction("✦ 切换下一条励志语录", menu)
        act_quote.triggered.connect(self.cycle_daily_quote)
        menu.addAction(act_quote)

        act_mob = QAction("📱 手机同步与小组件安装…", menu)
        act_mob.triggered.connect(lambda: self._open_settings(initial_tab=2))
        menu.addAction(act_mob)

        act_cfg = QAction("⚙ 设置…", menu)
        act_cfg.triggered.connect(lambda: self._open_settings(initial_tab=0))
        menu.addAction(act_cfg)

        menu.addSeparator()
        act_hide = QAction("隐藏到托盘", menu)
        act_hide.triggered.connect(self.hide)
        menu.addAction(act_hide)

        act_quit = QAction("退出 DailyFocus", menu)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)
        return menu

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.app_icon, self)
        self.tray.setToolTip("DailyFocus · 桌面实时日程")
        self.tray.setContextMenu(self._build_context_menu())
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _refresh_tray_menu(self) -> None:
        if hasattr(self, "tray"):
            self.tray.setContextMenu(self._build_context_menu())

    def contextMenuEvent(self, event) -> None:  # type: ignore[override]
        menu = self._build_context_menu()
        menu.exec(event.globalPos())

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isVisible():
                self.raise_()
                self.activateWindow()
            else:
                self.bring_to_front()

    def bring_to_front(self) -> None:
        self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self._enforce_native_layer()

    def is_pinned(self) -> bool:
        return self.config.get("window_layer", "top") == "top"

    def is_position_locked(self) -> bool:
        return bool(self.config.get("lock_position", False))

    def set_position_locked(self, locked: bool) -> None:
        self.config.set("lock_position", bool(locked))
        self._update_pin_visuals()
        self._refresh_tray_menu()

    def _set_opacity_percent(self, pct: int) -> None:
        val = round(max(70, min(100, pct)) / 100.0, 2)
        self.config.set("opacity", val)
        self.setWindowOpacity(val)
        self._refresh_tray_menu()

    def toggle_pinned(self) -> None:
        self.set_pinned(not self.is_pinned())

    def set_pinned(self, pinned: bool) -> None:
        new_layer = "top" if pinned else "normal"
        self.config.set("window_layer", new_layer)
        # Update Qt flag state + immediately enforce native Win32 HWND_TOPMOST/HWND_NOTOPMOST without losing visibility
        self._apply_window_settings(initial=False)
        self._refresh_tray_menu()

    def is_compact(self) -> bool:
        return self._compact_mode

    def _mini_target_height(self) -> int:
        return 102 if bool(self.config.get("show_daily_quote", True)) else 82

    def set_compact_mode(self, compact: bool, save: bool = True) -> None:
        mh = self._mini_target_height()
        if compact and not self.mini_shell.isVisible():
            if not self._compact_mode and self.height() >= 400:
                self._full_size_cache = (self.width(), self.height())
            self._compact_mode = True
            self.full_shell.hide()
            self.mini_shell.show()
            self.setMinimumSize(360, mh - 4)
            self.setMaximumHeight(mh + 8)
            self.resize(max(414, self._full_size_cache[0]), mh)
        elif not compact and not self.full_shell.isVisible():
            self._compact_mode = False
            self.mini_shell.hide()
            self.full_shell.show()
            self.setMinimumSize(356, 480)
            self.setMaximumHeight(16777215)
            w, h = self._full_size_cache
            self.resize(max(380, w), max(560, h))
        else:
            self._compact_mode = compact
        if save:
            self.config.set("compact_mode", compact)

    def _update_pin_visuals(self) -> None:
        layer = self.config.get("window_layer", "top")
        locked = self.is_position_locked()
        lock_mark = "🔒" if locked else "📌"
        if hasattr(self, "grip"):
            self.grip.setVisible(not locked)

        if layer == "top":
            self.pin_btn.setText(f"{lock_mark} 已置顶")
            self.pin_btn.setToolTip(
                "当前：已钉在所有应用上方（点击取消置顶；右键可锁定位置；快捷键 Ctrl+P）"
            )
            self.pin_btn.setStyleSheet(
                "QPushButton { background-color: rgba(79, 168, 130, 48); color: #8EF0C4;"
                "border: 1px solid rgba(79, 168, 130, 170); border-radius: 7px;"
                "padding: 2px 6px; font-size: 11px; font-weight: 700; }"
                "QPushButton:hover { background-color: rgba(79, 168, 130, 78); color: #FFFFFF; }"
            )
            self.mini_pin_btn.setText(lock_mark)
            self.mini_pin_btn.setToolTip("当前：已钉在所有应用上方（点击取消置顶）")
            self.mini_pin_btn.setStyleSheet(
                "QPushButton { background-color: rgba(79, 168, 130, 52); color: #8EF0C4;"
                "border: 1px solid rgba(79, 168, 130, 165); border-radius: 6px; font-size: 11px; }"
                "QPushButton:hover { background-color: rgba(79, 168, 130, 82); }"
            )
        else:
            lbl = "贴桌面" if layer == "bottom" else "置顶"
            self.pin_btn.setText(f"{lock_mark} {lbl}")
            self.pin_btn.setToolTip("当前：未置顶（点击即可钉在所有应用上方；快捷键 Ctrl+P）")
            self.pin_btn.setStyleSheet(
                "QPushButton { background-color: #222731; color: #9AA3B5;"
                "border: 1px solid #2F3645; border-radius: 7px;"
                "padding: 2px 8px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { background-color: #2D3443; color: #F2F5FA; }"
            )
            self.mini_pin_btn.setText("📌")
            self.mini_pin_btn.setToolTip("当前：未置顶（点击即可钉在所有应用上方）")
            self.mini_pin_btn.setStyleSheet(
                "QPushButton { background-color: #222731; color: #7F889B;"
                "border: 1px solid #2E3442; border-radius: 6px; font-size: 11px; }"
                "QPushButton:hover { background-color: #2D3443; color: #FFFFFF; }"
            )

    def _enforce_native_layer(self) -> None:
        if not self.isVisible():
            return
        layer = self.config.get("window_layer", "top")
        _win32_set_layer(int(self.winId()), layer)

    def _apply_window_settings(self, initial: bool = False) -> None:
        layer = self.config.get("window_layer", "top")
        if initial:
            flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
            if layer == "top":
                flags |= Qt.WindowType.WindowStaysOnTopHint
            elif layer == "bottom":
                flags |= Qt.WindowType.WindowStaysOnBottomHint
            self.setWindowFlags(flags)
        else:
            # Update Qt WindowStaysOnTopHint flag cleanly without losing geometry, then enforce native HWND_TOPMOST
            geom = self.geometry()
            was_visible = self.isVisible()
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, layer == "top")
            self.setWindowFlag(Qt.WindowType.WindowStaysOnBottomHint, layer == "bottom")
            self.setGeometry(geom)
            if was_visible:
                self.show()
            self._enforce_native_layer()

        self.setWindowOpacity(float(self.config.get("opacity", 0.94)))
        self._update_pin_visuals()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(20, self._enforce_native_layer)

    def _restore_geometry(self) -> None:
        geom = self.config.get("geometry")
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        w, h = 428, 680
        x = avail.right() - w - 22
        y = avail.top() + 34
        if isinstance(geom, dict):
            w = max(348, min(720, int(geom.get("w", w))))
            h = max(460, min(avail.height() - 40, int(geom.get("h", h))))
            gx = int(geom.get("x", x))
            gy = int(geom.get("y", y))
            if avail.left() - 100 <= gx <= avail.right() - 80 and avail.top() <= gy <= avail.bottom() - 60:
                x, y = gx, gy

        self._full_size_cache = (w, h)
        self.setMinimumSize(356, 480)
        self.setGeometry(x, y, w, h)
        if self._compact_mode:
            self._compact_mode = False
            self.set_compact_mode(True, save=False)

    def _save_geometry(self) -> None:
        if self._compact_mode or self.height() < 400:
            w, h = self._full_size_cache
        else:
            w, h = self.width(), self.height()
            self._full_size_cache = (w, h)
        self.config.set("geometry", {"x": self.x(), "y": self.y(), "w": max(356, w), "h": max(480, h)})

    # Frameless drag support (respects lock_position)
    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and not self.is_position_locked():
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if (
            self._drag_pos is not None
            and not self.is_position_locked()
            and (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_pos is not None:
            self._drag_pos = None
            self._save_geometry()
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if self.is_compact():
            self.set_compact_mode(False)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._save_geometry()
        event.ignore()
        self.hide()

    def _quit_app(self) -> None:
        self._save_geometry()
        if self.mobile_server is not None:
            self.mobile_server.stop()
        self.tray.hide()
        QApplication.quit()

    # ---------------- Scheduling & Real-Time Rendering ----------------

    def _clip_text(self, text: str, max_len: int) -> str:
        return text if len(text) <= max_len else text[: max_len - 1] + "…"

    def _set_pill(self, label: QLabel, text: str, color_hex: str) -> None:
        if not text:
            label.hide()
            return
        label.setText(text)
        label.setStyleSheet(
            f"background-color: {_hex_rgba(color_hex, 42)}; color: {color_hex};"
            f"border: 1px solid {_hex_rgba(color_hex, 120)}; border-radius: 7px;"
            f"padding: 1px 7px; font-size: 10.5px; font-weight: 700;"
        )
        label.show()

    def _set_bar_style(self, bar: QProgressBar, color_hex: str) -> None:
        bar.setStyleSheet(
            "QProgressBar { background-color: #262C38; border: none; border-radius: 3px; }"
            f"QProgressBar::chunk {{ background-color: {color_hex}; border-radius: 3px; }}"
        )

    def _on_tick(self) -> None:
        now = get_local_now()
        if now.date() != self._last_day:
            # Automatically follow midnight rollover if user was on previous "today"
            if self._viewing_date == self._last_day:
                self._viewing_date = now.date()
            self._last_day = now.date()
            self._agenda_signature = None

        if self.config.get("window_layer") == "bottom":
            self._pulse_on = True
        else:
            self._pulse_on = not self._pulse_on

        # Keep-alive guard: ensure WS_EX_TOPMOST is never silently lost when pinned
        self._topmost_tick_counter = (self._topmost_tick_counter + 1) % 3
        if (
            self._topmost_tick_counter == 0
            and self.is_pinned()
            and self.isVisible()
            and QApplication.activeModalWidget() is None
        ):
            hwnd_int = int(self.winId())
            if not _win32_is_topmost(hwnd_int):
                _win32_set_layer(hwnd_int, "top")

        events = self.repo.get_visible_events()
        snap = build_snapshot(
            events=events,
            now=now,
            target_date=self._viewing_date,
            manual_done_ids=self.repo.done_mgr.done_ids,
        )
        self._render_header(snap)
        self._render_quote(snap)
        self._render_now(snap)
        self._render_next(snap)
        self._render_agenda(snap)
        self._check_notifications(snap)

    def _update_tray_tip(self, text: str) -> None:
        if text != self._last_tray_tip:
            self._last_tray_tip = text
            self.tray.setToolTip(text)

    def _render_header(self, snap: DaySnapshot) -> None:
        self.hdr_date_lbl.setText(format_day_header(snap.target_date, snap.now.date()))
        self.hdr_clock_lbl.setText(f"实时 {snap.now.strftime('%H:%M:%S')}")
        label_prefix = "今日" if snap.is_viewing_today else f"{snap.target_date.month}/{snap.target_date.day}"
        self.progress_pill.setText(f"{label_prefix} {snap.completed_timed}/{snap.total_timed}")
        self.ag_title_lbl.setText("今日日程" if snap.is_viewing_today else f"{snap.target_date.month}月{snap.target_date.day}日 日程")
        self.footer_lbl.setText(self.repo.last_sync_status)

    def _render_quote(self, snap: DaySnapshot) -> None:
        show_q = bool(self.config.get("show_daily_quote", True))
        show_en = bool(self.config.get("show_quote_english", True))
        today_str = snap.now.date().isoformat()
        offset = get_effective_quote_offset(self.config, today_str) if snap.is_viewing_today else 0
        q, idx = get_quote_for_date(snap.target_date, self._quotes, offset=offset)
        self._current_quote = q

        sig = (show_q, show_en, snap.target_date, q.id, idx)
        if sig == self._quote_sig:
            return
        self._quote_sig = sig

        self.quote_card.setVisible(show_q)
        self.mini_quote_lbl.setVisible(show_q)
        if self._compact_mode:
            mh = self._mini_target_height()
            self.setMinimumSize(360, mh - 4)
            self.setMaximumHeight(mh + 8)
            self.resize(self.width(), mh)

        if not show_q:
            return

        theme_colors = {
            "坚韧前行": "#E08E79",
            "相信未来": "#D4A548",
            "纯粹求知": "#9575CD",
        }
        accent = theme_colors.get(q.theme, "#D4A548")
        self.quote_accent.setStyleSheet(
            f"background-color: {accent}; border-top-left-radius: 11px; border-bottom-left-radius: 11px;"
        )
        prefix = "今日语录" if snap.is_viewing_today else f"{snap.target_date.month}/{snap.target_date.day} 语录"
        self.quote_tag_lbl.setText(f"✦ {prefix} · {q.theme}")
        self.quote_tag_lbl.setStyleSheet(f"color: {accent}; font-size: 10.5px; font-weight: 700;")
        short_author = q.author.split("(")[0].strip()
        self.quote_author_lbl.setText(f"— {short_author}")
        self.quote_zh_lbl.setText(f"“{q.zh}”")
        self.quote_en_lbl.setText(q.en)
        self.quote_en_lbl.setVisible(bool(show_en and q.en))
        tip = f"“{q.zh}”\n{q.en}\n—— {q.author}（{q.source}）\n双击可复制整段名言"
        self.quote_card.setToolTip(tip)
        self.mini_quote_lbl.setText(f"✦ {self._clip_text(q.zh, 23)} — {short_author}")
        self.mini_quote_lbl.setToolTip(tip)

    def cycle_daily_quote(self) -> None:
        now_d = get_local_now().date()
        if self._viewing_date != now_d:
            self._viewing_date = now_d
        today_str = now_d.isoformat()
        cur = get_effective_quote_offset(self.config, today_str)
        self.config.data["quote_offset_date"] = today_str
        self.config.data["quote_offset"] = (cur + 1) % max(1, len(self._quotes))
        self.config.save()
        self._quote_sig = None
        self._on_tick()
        self._trigger_gist_push_if_configured()

    def _copy_quote_to_clipboard(self, event) -> None:
        q = self._current_quote
        QApplication.clipboard().setText(f"“{q.zh}”\n{q.en}\n—— {q.author}")
        self.repo.last_sync_status = f"已复制语录：{q.author.split('(')[0].strip()}"
        self.footer_lbl.setText(self.repo.last_sync_status)
        event.accept()

    def _render_now(self, snap: DaySnapshot) -> None:
        if snap.current_events:
            ev = snap.current_events[0]
            rem_sec = (ev.end_dt - snap.now).total_seconds() if ev.end_dt else 0.0
            prog = compute_progress(ev.start_dt, ev.end_dt, snap.now) if (ev.start_dt and ev.end_dt) else 0.0
            pct = int(round(prog * 100))

            self.now_accent.setStyleSheet(
                f"background-color: {ev.color}; border-top-left-radius: 12px; border-bottom-left-radius: 12px;"
            )
            dot_alpha = 255 if self._pulse_on else 120
            self.now_dot.setStyleSheet(f"color: {_hex_rgba(ev.color, dot_alpha)}; font-size: 11px;")
            self.now_tag.setText("此刻进行中")
            self._set_pill(self.now_cat_pill, ev.category, ev.color)
            self.now_end_pill.setText(f"至 {ev.end_time_label} 结束")
            self.now_end_pill.setStyleSheet(
                f"background-color: {_hex_rgba(ev.color, 48)}; color: #F5F8FC;"
                f"border: 1px solid {_hex_rgba(ev.color, 150)}; border-radius: 8px;"
                f"padding: 2px 8px; font-size: 11.5px; font-weight: 700;"
            )
            self.now_title.setText(ev.title)
            loc_str = f" · 📍{ev.location}" if ev.location else ""
            self.now_span_lbl.setText(f"{ev.time_range_label}{loc_str}")
            self.now_countdown_lbl.setText(f"还剩 {format_countdown(rem_sec)} · {pct}%")
            self.now_countdown_lbl.setStyleSheet(f"color: {ev.color}; font-size: 12px; font-weight: 700;")
            self._set_bar_style(self.now_progress, ev.color)
            self.now_progress.setValue(int(prog * 1000))

            if len(snap.current_events) > 1:
                others = "、".join(f"{o.title}（至 {o.end_time_label}）" for o in snap.current_events[1:])
                self.now_overlap_lbl.setText(f"同时进行：{others}")
                self.now_overlap_lbl.show()
            else:
                self.now_overlap_lbl.hide()

            # Mini HUD update
            self.mini_now_dot.setStyleSheet(f"color: {_hex_rgba(ev.color, dot_alpha)}; font-size: 11px;")
            self.mini_now_title.setText(self._clip_text(ev.title, 20))
            self.mini_now_end.setText(f"至 {ev.end_time_label} · 剩 {format_countdown(rem_sec, include_seconds=False)}")
            self.mini_now_end.setStyleSheet(f"color: {ev.color}; font-size: 11.5px; font-weight: 700;")
            self._set_bar_style(self.mini_progress, ev.color)
            self.mini_progress.setValue(int(prog * 1000))
            self._update_tray_tip(f"此刻：{ev.title}（至 {ev.end_time_label}）")
        else:
            gap_color = "#56B6C2"
            self.now_accent.setStyleSheet(
                f"background-color: {gap_color}; border-top-left-radius: 12px; border-bottom-left-radius: 12px;"
            )
            self.now_dot.setStyleSheet("color: #56B6C2; font-size: 11px;")
            self.now_tag.setText("此刻空档")
            self._set_pill(self.now_cat_pill, "缓冲 / 休整", gap_color)
            self.now_overlap_lbl.hide()

            if snap.free_until is not None:
                rem_sec = (snap.free_until - snap.now).total_seconds()
                end_hm = snap.free_until.strftime("%H:%M")
                start_hm = snap.free_since.strftime("%H:%M") if snap.free_since else snap.now.strftime("%H:%M")
                prog = (
                    compute_progress(snap.free_since, snap.free_until, snap.now)
                    if snap.free_since
                    else 0.0
                )
                self.now_end_pill.setText(f"空档至 {end_hm}")
                self.now_end_pill.setStyleSheet(
                    "background-color: rgba(86, 182, 194, 42); color: #E2F6F9;"
                    "border: 1px solid rgba(86, 182, 194, 130); border-radius: 8px;"
                    "padding: 2px 8px; font-size: 11.5px; font-weight: 700;"
                )
                self.now_title.setText("当前空闲 · 课间休整或机动安排")
                self.now_span_lbl.setText(f"{start_hm} – {end_hm}")
                self.now_countdown_lbl.setText(f"距下一项 {format_countdown(rem_sec)}")
                self.now_countdown_lbl.setStyleSheet("color: #7ED0DB; font-size: 12px; font-weight: 700;")
                self._set_bar_style(self.now_progress, gap_color)
                self.now_progress.setValue(int(prog * 1000))

                self.mini_now_dot.setStyleSheet("color: #56B6C2; font-size: 11px;")
                self.mini_now_title.setText("当前空闲 · 休整缓冲")
                self.mini_now_end.setText(f"至 {end_hm} · 剩 {format_countdown(rem_sec, include_seconds=False)}")
                self.mini_now_end.setStyleSheet("color: #7ED0DB; font-size: 11.5px; font-weight: 700;")
                self._set_bar_style(self.mini_progress, gap_color)
                self.mini_progress.setValue(int(prog * 1000))
                self._update_tray_tip(f"当前空闲（至 {end_hm}）")
            else:
                self.now_end_pill.setText("今日已收官")
                self.now_end_pill.setStyleSheet(
                    "background-color: #252B36; color: #B4BECE; border-radius: 8px;"
                    "padding: 2px 8px; font-size: 11.5px; font-weight: 700;"
                )
                self.now_title.setText("今日既定日程已全部结束")
                self.now_span_lbl.setText("安心休整，明日继续")
                self.now_countdown_lbl.setText("")
                self._set_bar_style(self.now_progress, "#4FA882")
                self.now_progress.setValue(1000)

                self.mini_now_dot.setStyleSheet("color: #4FA882; font-size: 11px;")
                self.mini_now_title.setText("今日既定日程已全部结束")
                self.mini_now_end.setText("已完成")
                self.mini_progress.setValue(1000)
                self._update_tray_tip("DailyFocus · 今日日程已结束")

    def _render_next(self, snap: DaySnapshot) -> None:
        ev = snap.next_event
        if ev and ev.start_dt and ev.end_dt:
            until_sec = (ev.start_dt - snap.now).total_seconds()
            day_prefix = ""
            if snap.next_is_future_day:
                delta = (ev.start_dt.date() - snap.now.date()).days
                day_prefix = "明日 " if delta == 1 else f"{ev.start_dt.month}/{ev.start_dt.day} "

            self.next_accent.setStyleSheet(
                f"background-color: {ev.color}; border-top-left-radius: 12px; border-bottom-left-radius: 12px;"
            )
            self.next_tag.setText("下一件事" if not snap.next_is_future_day else "明日首件事")
            self._set_pill(self.next_cat_pill, ev.category, ev.color)
            self.next_countdown_lbl.setText(f"{format_countdown(until_sec, include_seconds=False)}后开始")
            self.next_title.setText(ev.title)
            self.next_span_pill.setText(f"始终：{day_prefix}{ev.time_range_label}")
            loc_str = f" · 📍{ev.location}" if ev.location else ""
            self.next_dur_lbl.setText(f"时长 {format_duration_brief(ev.duration_seconds)}{loc_str}")

            self.mini_next_dot.setStyleSheet(f"color: {ev.color}; font-size: 11px; font-weight: bold;")
            self.mini_next_title.setText(f"下：{self._clip_text(ev.title, 22)}")
            self.mini_next_span.setText(f"{day_prefix}{ev.time_range_label}")
        else:
            self.next_accent.setStyleSheet(
                "background-color: #3A4150; border-top-left-radius: 12px; border-bottom-left-radius: 12px;"
            )
            self.next_tag.setText("下一件事")
            self._set_pill(self.next_cat_pill, "", "#3A4150")
            self.next_countdown_lbl.setText("")
            self.next_title.setText("未来 7 天暂无待办定时日程")
            self.next_span_pill.setText("无后续安排")
            self.next_dur_lbl.setText("")

            self.mini_next_dot.setStyleSheet("color: #6B7385; font-size: 11px;")
            self.mini_next_title.setText("暂无后续日程")
            self.mini_next_span.setText("")

    def _render_agenda(self, snap: DaySnapshot) -> None:
        # Rebuild agenda widgets only when state/list actually changes (keeps scrolling silky smooth!)
        now_ids = tuple(e.id for e in snap.current_events)
        next_id = snap.next_event.id if (snap.next_event and not snap.next_is_future_day) else None
        done_ids = self.repo.done_mgr.done_ids
        show_allday = bool(self.config.get("show_all_day", True))

        row_states: list[tuple[str, str, bool]] = []
        for ev in snap.today_timed:
            is_manual = ev.id in done_ids
            if ev.id in now_ids:
                st = "now"
            elif ev.id == next_id:
                st = "next"
            elif ev.end_dt is not None and ev.end_dt <= snap.now:
                st = "done"
            else:
                st = "upcoming"
            row_states.append((ev.id, st, is_manual))

        allday_sig = tuple(e.id for e in snap.today_all_day) if show_allday else ()
        sig = (snap.target_date, tuple(row_states), allday_sig, self._all_day_expanded)
        if sig == self._agenda_signature:
            return
        self._agenda_signature = sig

        # All-day milestones strip
        while self.allday_lay.count():
            item = self.allday_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if show_allday and snap.today_all_day:
            arrow = "▾" if self._all_day_expanded else "▸"
            self.allday_toggle_btn.setText(f"阶段目标 {len(snap.today_all_day)} {arrow}")
            self.allday_toggle_btn.show()
            for ev in snap.today_all_day:
                chip = QLabel(f"◆ {ev.title}")
                chip.setWordWrap(True)
                chip.setStyleSheet(
                    f"background-color: {_hex_rgba(ev.color, 32)}; color: #D8DFEC;"
                    f"border-left: 3px solid {ev.color}; border-radius: 5px;"
                    f"padding: 3px 7px; font-size: 11px;"
                )
                self.allday_lay.addWidget(chip)
            self.allday_box.setVisible(self._all_day_expanded)
        else:
            self.allday_toggle_btn.hide()
            self.allday_box.hide()

        # Timed agenda rows
        while self.agenda_list_lay.count():
            item = self.agenda_list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        focus_widget: QWidget | None = None
        if not snap.today_timed:
            empty = QLabel("当天暂无定时日程\n点右上角 ＋ 可快速添加临时事项")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color: #70798C; font-size: 12px; padding: 36px 0;")
            self.agenda_list_lay.addWidget(empty)
        else:
            for ev, (_, st, is_manual) in zip(snap.today_timed, row_states):
                row_w = AgendaRow(ev, st, is_manual)
                row_w.toggled_done.connect(self._on_toggle_done)
                row_w.deleted_custom.connect(self._on_delete_custom)
                self.agenda_list_lay.addWidget(row_w)
                if focus_widget is None and st in ("now", "next"):
                    focus_widget = row_w

        self.agenda_list_lay.addStretch()

        if focus_widget is not None:
            def _scroll_focus(w: QWidget = focus_widget) -> None:
                try:
                    sb = self.scroll_area.verticalScrollBar()
                    sb.setValue(max(0, w.y() - 56))
                except RuntimeError:
                    pass

            QTimer.singleShot(50, _scroll_focus)

    # ---------------- Notifications & Actions ----------------

    def _check_notifications(self, snap: DaySnapshot) -> None:
        if not self.tray.isVisible():
            return
        pre_min = int(self.config.get("notify_before_minutes", 5))
        on_start = bool(self.config.get("notify_on_start", True))

        if pre_min > 0 and snap.next_event and snap.next_event.start_dt and not snap.next_is_future_day:
            until_sec = (snap.next_event.start_dt - snap.now).total_seconds()
            key = (snap.next_event.id, "pre")
            if 0 < until_sec <= pre_min * 60 and key not in self._notified_keys:
                self._notified_keys.add(key)
                self.tray.showMessage(
                    f"即将开始（{max(1, int(round(until_sec / 60)))} 分钟后）",
                    f"{snap.next_event.title}\n时间：{snap.next_event.time_range_label}",
                    self.app_icon,
                    6000,
                )

        if on_start and snap.current_events:
            ev = snap.current_events[0]
            if ev.start_dt:
                elapsed = (snap.now - ev.start_dt).total_seconds()
                key = (ev.id, "start")
                if 0 <= elapsed <= 30 and key not in self._notified_keys:
                    self._notified_keys.add(key)
                    self.tray.showMessage(
                        "此刻开始",
                        f"{ev.title}\n持续至 {ev.end_time_label} 结束",
                        self.app_icon,
                        6000,
                    )

    def _toggle_allday_section(self) -> None:
        self._all_day_expanded = not self._all_day_expanded
        self._agenda_signature = None
        self._on_tick()

    def _shift_view_date(self, days: int) -> None:
        self._viewing_date = self._viewing_date + timedelta(days=days)
        self._agenda_signature = None
        self._on_tick()

    def _reset_to_today(self) -> None:
        self._viewing_date = get_local_now().date()
        self._agenda_signature = None
        self._on_tick()

    def _on_toggle_done(self, event_id: str) -> None:
        self.repo.done_mgr.toggle(event_id)
        self._agenda_signature = None
        self._on_tick()
        self._trigger_gist_push_if_configured()

    def _on_delete_custom(self, event_id: str) -> None:
        self.repo.custom_mgr.delete_event(event_id)
        self.repo.reload()
        self._agenda_signature = None
        self._on_tick()
        self._trigger_gist_push_if_configured()

    def _open_quick_add(self) -> None:
        extra_cats = [
            meta.get("category", "")
            for meta in self.repo.available_sources.values()
            if meta.get("category")
        ]
        dlg = QuickAddDialog(self._viewing_date, self, extra_categories=extra_cats)
        if dlg.exec() and dlg.result_payload:
            p = dlg.result_payload
            self.repo.custom_mgr.add_event(
                title=p["title"],
                day=p["day"],
                start_hm=p["start_hm"],
                end_hm=p["end_hm"],
                category=p["category"],
                location=p["location"],
            )
            self.repo.reload()
            self._viewing_date = p["day"]
            self._agenda_signature = None
            self._on_tick()
            self._trigger_gist_push_if_configured()

    def _open_settings(self, initial_tab: int = 0) -> None:
        sync_url = self.mobile_server.primary_url() if self.mobile_server else "http://127.0.0.1:18765"
        dlg = SettingsDialog(
            self.config,
            str(self.data_dir),
            self,
            initial_tab=initial_tab,
            sync_url=sync_url,
            available_sources=self.repo.available_sources,
        )
        if dlg.exec():
            self._apply_window_settings()
            self._refresh_tray_menu()
            self._reset_sync_timer()
            self._agenda_signature = None
            self._quote_sig = None
            self._on_tick()
            if self.config.get("notion_token") or self.config.get("ics_urls"):
                self.trigger_sync()
            elif self.config.get("gist_token"):
                self._trigger_gist_push_if_configured()

    def _on_remote_mutated(self) -> None:
        self.repo.reload()
        self._agenda_signature = None
        self._quote_sig = None
        self.repo.last_sync_status = f"手机端已同步 ({get_local_now().strftime('%H:%M:%S')})"
        self._on_tick()
        self._trigger_gist_push_if_configured()

    def _trigger_gist_push_if_configured(self) -> None:
        if not str(self.config.get("gist_token") or "").strip():
            return
        if self._gist_worker is not None and self._gist_worker.isRunning():
            return
        bundle = build_sync_bundle(self.repo, self.config, self.data_dir)
        self._gist_worker = GistPushWorker(self.config, bundle)
        self._gist_worker.finished_push.connect(self._on_gist_pushed)
        self._gist_worker.start()

    def _on_gist_pushed(self, ok: bool, msg: str) -> None:
        self.repo.last_sync_status = msg
        self.footer_lbl.setText(msg)

    def _on_watch_local(self) -> None:
        if self.repo.check_hot_reload():
            self._agenda_signature = None
            self._on_tick()
            self._trigger_gist_push_if_configured()

    def _reset_sync_timer(self) -> None:
        mins = max(2, int(self.config.get("sync_interval_minutes", 10)))
        if self.config.get("notion_token") or self.config.get("ics_urls"):
            self.sync_timer.start(mins * 60 * 1000)
        else:
            self.sync_timer.stop()

    def trigger_sync(self) -> None:
        if self._sync_worker is not None and self._sync_worker.isRunning():
            return
        self.footer_lbl.setText("正在同步日程…")
        self._sync_worker = SyncWorker(self.repo)
        self._sync_worker.finished_sync.connect(self._on_sync_done)
        self._sync_worker.start()

    def _on_sync_done(self, ok: bool, msg: str) -> None:
        self.footer_lbl.setText(msg)
        self._agenda_signature = None
        self._on_tick()
        if ok:
            self._trigger_gist_push_if_configured()
