"""Universal Settings (with Notion Auto-Discovery), Mobile Sync QR, and Quick-Add Dialogs."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, QTime, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from .models import CATEGORY_COLORS, HARMONIOUS_PALETTE, TZ_LOCAL
from .qr_mini import render_qr_pixmap
from .sync_engine import (
    ConfigManager,
    discover_notion_databases,
    set_windows_autostart,
)

DIALOG_QSS = """
QDialog {
    background-color: #181A1F;
    color: #ECEFF4;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QLabel {
    color: #DCE1EB;
}
QLabel#Hint {
    color: #8E95A5;
    font-size: 11px;
}
QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {
    background-color: #222630;
    color: #F2F4F8;
    border: 1px solid #323846;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus {
    border-color: #4FA882;
}
QTabWidget::pane {
    border: 1px solid #2A2F3A;
    border-radius: 8px;
    background-color: #1D2028;
    padding: 8px;
}
QTabBar::tab {
    background-color: #222630;
    color: #9BA3B4;
    padding: 7px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    background-color: #2E3442;
    color: #F2F4F8;
    font-weight: bold;
}
QCheckBox {
    color: #DCE1EB;
    spacing: 8px;
}
QPushButton {
    background-color: #2A303D;
    color: #ECEFF4;
    border: 1px solid #394152;
    border-radius: 6px;
    padding: 7px 14px;
}
QPushButton:hover {
    background-color: #343C4C;
}
QPushButton#Primary {
    background-color: #3E8E6E;
    border-color: #4FA882;
    color: #FFFFFF;
    font-weight: bold;
}
QPushButton#Primary:hover {
    background-color: #48A17D;
}
"""


class QuickAddDialog(QDialog):
    def __init__(
        self,
        target_date: date,
        parent: QWidget | None = None,
        extra_categories: list[str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("快速添加临时日程")
        self.setMinimumWidth(380)
        self.setStyleSheet(DIALOG_QSS)
        self.result_payload: dict[str, Any] | None = None

        now = datetime.now(TZ_LOCAL)
        minute_round = ((now.minute // 15) + 1) * 15
        start_dt = now.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=minute_round)
        end_dt = start_dt + timedelta(minutes=45)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(18, 18, 18, 18)

        form = QFormLayout()
        form.setSpacing(10)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("例如：【深度专注】算法推导 / 项目文档整理")
        form.addRow("事项名称：", self.title_edit)

        self.category_combo = QComboBox()
        cats = ["临时日程", "核心学习", "深度工作", "专题研究", "个人生活", "课表与例行"]
        for c in extra_categories or []:
            if c and c not in cats:
                cats.append(c)
        for cat in cats:
            self.category_combo.addItem(cat)
        form.addRow("分类配色：", self.category_combo)

        self.date_edit = QDateEdit(QDate(target_date.year, target_date.month, target_date.day))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        form.addRow("日期：", self.date_edit)

        time_row = QHBoxLayout()
        self.start_edit = QTimeEdit(QTime(start_dt.hour, start_dt.minute))
        self.start_edit.setDisplayFormat("HH:mm")
        self.end_edit = QTimeEdit(QTime(end_dt.hour, end_dt.minute))
        self.end_edit.setDisplayFormat("HH:mm")
        time_row.addWidget(self.start_edit)
        time_row.addWidget(QLabel("至"))
        time_row.addWidget(self.end_edit)
        form.addRow("起止时间：", time_row)

        self.location_edit = QLineEdit()
        self.location_edit.setPlaceholderText("可选，如 图书馆 / 线上会议室")
        form.addRow("地点备注：", self.location_edit)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("添加到桌面日程")
        ok_btn.setObjectName("Primary")
        ok_btn.clicked.connect(self._on_submit)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    def _on_submit(self) -> None:
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "提示", "请先填写事项名称。")
            return
        qd = self.date_edit.date()
        self.result_payload = {
            "title": title,
            "day": date(qd.year(), qd.month(), qd.day()),
            "start_hm": self.start_edit.time().toString("HH:mm"),
            "end_hm": self.end_edit.time().toString("HH:mm"),
            "category": self.category_combo.currentText(),
            "location": self.location_edit.text().strip(),
        }
        self.accept()


class SettingsDialog(QDialog):
    def __init__(
        self,
        config: ConfigManager,
        data_dir_str: str,
        parent: QWidget | None = None,
        initial_tab: int = 0,
        sync_url: str = "",
        available_sources: dict[str, dict[str, str]] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("DailyFocus · Notion 自适应同步与双端设置")
        self.setMinimumSize(520, 500)
        self.setStyleSheet(DIALOG_QSS)
        self.config = config
        self._data_dir_str = data_dir_str
        self._sync_url = sync_url or "http://127.0.0.1:18765"
        self._discovered_dbs: list[dict[str, Any]] = list(self.config.get("notion_databases") or [])

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        tabs = QTabWidget()

        # --- Tab 1: Display, Quotes & Dynamic Source Toggles ---
        tab_disp = QWidget()
        f1 = QFormLayout(tab_disp)
        f1.setSpacing(9)

        self.layer_combo = QComboBox()
        self.layer_combo.addItem("始终置顶（覆盖所有窗口 · Pinned）", "top")
        self.layer_combo.addItem("普通窗口（正常层级切换）", "normal")
        self.layer_combo.addItem("贴近桌面（固定于壁纸层）", "bottom")
        cur_layer = self.config.get("window_layer", "top")
        idx = self.layer_combo.findData(cur_layer)
        if idx >= 0:
            self.layer_combo.setCurrentIndex(idx)
        f1.addRow("窗口层级：", self.layer_combo)

        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(70, 100)
        self.opacity_slider.setValue(int(round(float(self.config.get("opacity", 0.94)) * 100)))
        self.opacity_lbl = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_slider.valueChanged.connect(lambda v: self.opacity_lbl.setText(f"{v}%"))
        op_row.addWidget(self.opacity_slider)
        op_row.addWidget(self.opacity_lbl)
        f1.addRow("窗口透明度：", op_row)

        self.notify_spin = QSpinBox()
        self.notify_spin.setRange(0, 30)
        self.notify_spin.setSuffix(" 分钟（0=关闭）")
        self.notify_spin.setValue(int(self.config.get("notify_before_minutes", 5)))
        f1.addRow("开始前提醒：", self.notify_spin)

        self.notify_start_chk = QCheckBox("事项开始瞬间弹出托盘提醒")
        self.notify_start_chk.setChecked(bool(self.config.get("notify_on_start", True)))
        f1.addRow("", self.notify_start_chk)

        self.allday_chk = QCheckBox("在今日清单顶部显示全天目标 / 里程碑")
        self.allday_chk.setChecked(bool(self.config.get("show_all_day", True)))
        f1.addRow("", self.allday_chk)

        self.quote_chk = QCheckBox("显示双端每日同步励志语录")
        self.quote_chk.setChecked(bool(self.config.get("show_daily_quote", True)))
        f1.addRow("", self.quote_chk)

        self.quote_en_chk = QCheckBox("语录卡片同时展示英文原句")
        self.quote_en_chk.setChecked(bool(self.config.get("show_quote_english", True)))
        f1.addRow("", self.quote_en_chk)

        self.autostart_chk = QCheckBox("随 Windows 开机自动启动")
        self.autostart_chk.setChecked(bool(self.config.get("autostart", False)))
        f1.addRow("", self.autostart_chk)

        # Dynamic calendar source visibility checkboxes
        src_box = QVBoxLayout()
        self.source_checks: dict[str, QCheckBox] = {}
        enabled = self.config.get("enabled_sources", {}) or {}
        merged_sources: dict[str, str] = {}
        for db in self._discovered_dbs:
            s_key = str(db.get("source") or "")
            if s_key:
                merged_sources[s_key] = f"{db.get('calendar_name', s_key)}（Notion 数据库）"
        for s_key, meta in (available_sources or {}).items():
            if s_key not in merged_sources and s_key != "custom":
                merged_sources[s_key] = f"{meta.get('category', s_key)}"
        merged_sources["custom"] = "本地快捷添加的临时事项"

        for key, lbl in merged_sources.items():
            chk = QCheckBox(lbl)
            chk.setChecked(bool(enabled.get(key, True)))
            self.source_checks[key] = chk
            src_box.addWidget(chk)
        f1.addRow("显示日历源：", src_box)

        tabs.addTab(tab_disp, "显示与语录")

        # --- Tab 2: Universal Notion Auto-Discovery & ICS Feeds ---
        tab_sync = QWidget()
        v2 = QVBoxLayout(tab_sync)
        v2.setSpacing(10)

        f2 = QFormLayout()
        f2.setSpacing(8)

        tok_row = QHBoxLayout()
        self.token_edit = QLineEdit(str(self.config.get("notion_token") or ""))
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("粘贴你的 Notion Internal Integration Token (ntn_...)")
        discover_btn = QPushButton("🔍 自动发现数据库")
        discover_btn.clicked.connect(self._on_discover_clicked)
        tok_row.addWidget(self.token_edit, 1)
        tok_row.addWidget(discover_btn)
        f2.addRow("Notion Token：", tok_row)

        self.discovered_lbl = QLabel(self._format_discovered_summary())
        self.discovered_lbl.setObjectName("Hint")
        self.discovered_lbl.setWordWrap(True)
        f2.addRow("已接入数据库：", self.discovered_lbl)

        ics_list = self.config.get("ics_urls") or []
        ics_lines = [
            (x.get("url") or "").strip() if isinstance(x, dict) else str(x).strip()
            for x in ics_list
        ]
        self.ics_edit = QPlainTextEdit("\n".join([u for u in ics_lines if u]))
        self.ics_edit.setPlaceholderText(
            "可选：粘贴 Outlook / Google / Apple / 飞书 / 教务课表的 .ics 订阅链接（支持多条，每行一条）"
        )
        self.ics_edit.setFixedHeight(64)
        f2.addRow("ICS 日历订阅：", self.ics_edit)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(2, 120)
        self.interval_spin.setSuffix(" 分钟")
        self.interval_spin.setValue(int(self.config.get("sync_interval_minutes", 10)))
        f2.addRow("自动同步周期：", self.interval_spin)
        v2.addLayout(f2)

        hint = QLabel(
            "三步连接你自己的 Notion（无需手动查找数据库 ID）：\n"
            "1) 打开 https://www.notion.so/profile/integrations 新建 Internal Integration 并复制 Token (ntn_...)；\n"
            "2) 在你任意带「日期 (Date)」属性的 Notion 数据库右上角点「··· → Connections」关联该 Integration；\n"
            "3) 将 Token 粘贴到上方，点击「🔍 自动发现数据库」或直接点「保存并生效」，程序会自动识别全部数据库并分配和谐深色配色！\n"
            f"• 本地便携数据目录：{data_dir_str}"
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        v2.addWidget(hint)
        v2.addStretch()

        tabs.addTab(tab_sync, "接入 Notion")

        # --- Tab 3: Mobile App (APK Widget + Global Pin) & Cross-Device Sync ---
        tab_mob = QWidget()
        vm = QVBoxLayout(tab_mob)
        vm.setSpacing(10)

        top_box = QHBoxLayout()
        top_box.setSpacing(14)

        qr_lbl = QLabel()
        qr_lbl.setFixedSize(164, 164)
        qr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_lbl.setStyleSheet("background-color: #FFFFFF; border-radius: 10px; padding: 4px;")
        qr_lbl.setPixmap(render_qr_pixmap(self._sync_url, 152))
        top_box.addWidget(qr_lbl, 0, Qt.AlignmentFlag.AlignTop)

        right_col = QVBoxLayout()
        right_col.setSpacing(6)
        mob_title = QLabel("📱 DailyFocus 手机同步端（桌面小组件 + 全局置顶）")
        mob_title.setStyleSheet("color: #F3F6FC; font-size: 13px; font-weight: 700;")
        right_col.addWidget(mob_title)

        url_row = QHBoxLayout()
        self.mob_url_edit = QLineEdit(self._sync_url)
        self.mob_url_edit.setReadOnly(True)
        copy_url_btn = QPushButton("复制地址")
        copy_url_btn.clicked.connect(lambda: QApplication.clipboard().setText(self._sync_url))
        url_row.addWidget(self.mob_url_edit, 1)
        url_row.addWidget(copy_url_btn)
        right_col.addLayout(url_row)

        act_row = QHBoxLayout()
        open_dir_btn = QPushButton("📂 打开手机 APK 安装包目录")
        open_dir_btn.setObjectName("Primary")
        open_dir_btn.clicked.connect(self._open_apk_folder)
        act_row.addWidget(open_dir_btn)
        act_row.addStretch()
        right_col.addLayout(act_row)

        mob_steps = QLabel(
            "1. 安装：同 Wi-Fi / 热点下用手机扫码下载安装 DailyFocus_Mobile.apk，或直接从文件夹发到手机安装。\n"
            "2. 置顶：支持 ① 手机主屏原生小组件；② 跨应用全局悬浮窗置顶；③ 锁屏与通知栏常驻。\n"
            "3. 同步：手机端既可填上方地址与电脑双向同步，也可直接填 Notion Token 独立自动发现并同步。"
        )
        mob_steps.setObjectName("Hint")
        mob_steps.setWordWrap(True)
        right_col.addWidget(mob_steps)
        top_box.addLayout(right_col, 1)
        vm.addLayout(top_box)

        fg = QFormLayout()
        fg.setSpacing(7)
        self.gist_token_edit = QLineEdit(str(self.config.get("gist_token") or ""))
        self.gist_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.gist_token_edit.setPlaceholderText("可选：GitHub Token (含 gist 权限)，用于 5G 跨网自动云同步")
        fg.addRow("5G 云同步 Token：", self.gist_token_edit)

        self.gist_url_edit = QLineEdit(str(self.config.get("gist_raw_url") or ""))
        self.gist_url_edit.setReadOnly(True)
        self.gist_url_edit.setPlaceholderText("保存后自动生成私密 Gist 云端 JSON 链接")
        fg.addRow("云端同步链接：", self.gist_url_edit)
        vm.addLayout(fg)
        vm.addStretch()

        tabs.addTab(tab_mob, "📱 手机同步")
        if 0 <= initial_tab < tabs.count():
            tabs.setCurrentIndex(initial_tab)
        root.addWidget(tabs)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存并生效")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

    def _format_discovered_summary(self) -> str:
        if not self._discovered_dbs:
            return "尚未配置（填入 Token 后自动发现所有含日期属性的已授权数据库）"
        names = [f"{d.get('calendar_name')} [{d.get('date_property')}]" for d in self._discovered_dbs]
        return f"共 {len(names)} 个：" + " · ".join(names)

    def _on_discover_clicked(self) -> None:
        tok = self.token_edit.text().strip()
        if not tok:
            QMessageBox.information(self, "提示", "请先粘贴你的 Notion Integration Token (ntn_...)。")
            return
        try:
            dbs = discover_notion_databases(tok)
            self._discovered_dbs = dbs
            self.discovered_lbl.setText(self._format_discovered_summary())
            if not dbs:
                QMessageBox.warning(
                    self,
                    "未发现已授权数据库",
                    "连接 Notion 成功，但当前没有发现包含「日期」属性的已授权数据库。\n\n"
                    "请打开你的 Notion 日历/任务数据库，点击右上角「··· → Connections」关联你的 Integration 后重试。",
                )
            else:
                QMessageBox.information(
                    self,
                    "自动发现成功",
                    f"已成功识别 {len(dbs)} 个 Notion 日历数据库：\n"
                    + "\n".join(f"• {d['calendar_name']}（日期列：{d['date_property']}）" for d in dbs)
                    + "\n\n点击右下角「保存并生效」即可立即拉取日程！",
                )
        except Exception as exc:
            QMessageBox.critical(self, "连接 Notion 失败", f"请检查 Token 是否正确或网络是否畅通：\n{exc}")

    def _on_save(self) -> None:
        self.config.data["window_layer"] = self.layer_combo.currentData()
        self.config.data["opacity"] = round(self.opacity_slider.value() / 100.0, 2)
        self.config.data["notify_before_minutes"] = self.notify_spin.value()
        self.config.data["notify_on_start"] = self.notify_start_chk.isChecked()
        self.config.data["show_all_day"] = self.allday_chk.isChecked()
        self.config.data["show_daily_quote"] = self.quote_chk.isChecked()
        self.config.data["show_quote_english"] = self.quote_en_chk.isChecked()
        self.config.data["sync_interval_minutes"] = self.interval_spin.value()
        self.config.data["notion_token"] = self.token_edit.text().strip()
        self.config.data["gist_token"] = self.gist_token_edit.text().strip()
        if self._discovered_dbs:
            self.config.data["notion_databases"] = self._discovered_dbs

        raw_lines = [
            ln.strip() for ln in self.ics_edit.toPlainText().splitlines() if ln.strip()
        ]
        ics_entries: list[dict[str, str]] = []
        for idx, u in enumerate(raw_lines):
            cat = "课表与例行" if idx == 0 else f"订阅日历 {idx + 1}"
            col = CATEGORY_COLORS["课表与例行"] if idx == 0 else HARMONIOUS_PALETTE[idx % len(HARMONIOUS_PALETTE)]
            ics_entries.append({"source": f"ics_cal_{idx + 1}", "url": u, "category": cat, "color": col})
        self.config.data["ics_urls"] = ics_entries

        enabled = dict(self.config.data.get("enabled_sources", {}))
        for k, chk in self.source_checks.items():
            enabled[k] = chk.isChecked()
        self.config.data["enabled_sources"] = enabled

        want_auto = self.autostart_chk.isChecked()
        if want_auto != bool(self.config.data.get("autostart", False)):
            ok, msg = set_windows_autostart(want_auto)
            if ok:
                self.config.data["autostart"] = want_auto
            else:
                QMessageBox.warning(self, "开机自启提示", msg)

        self.config.save()
        self.accept()

    def _open_apk_folder(self) -> None:
        from .paths import get_app_dir

        app_dir = get_app_dir()
        rel_dir = Path(__file__).resolve().parent.parent / "releases"
        dist_dir = Path(__file__).resolve().parent.parent / "dist"
        for cand in (app_dir, rel_dir, dist_dir):
            if (cand / "DailyFocus_Mobile.apk").exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(cand)))
                return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self._data_dir_str))))
