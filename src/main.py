"""Entrypoint for DailyFocus — From Notion Calendar to Pinned Focus Plan."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from src.paths import get_data_dir
from src.sync_engine import ConfigManager, ScheduleRepository
from src.widget import DailyFocusWidget

SINGLE_INSTANCE_KEY = "DailyFocus_NotionToPinned_OpenSource_v1"


def _notify_existing_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_INSTANCE_KEY)
    if sock.waitForConnected(250):
        sock.write(b"SHOW")
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--smoke-screenshot", default="")
    parser.add_argument("--smoke-mini-screenshot", default="")
    args, _ = parser.parse_known_args(argv)

    is_smoke = bool(args.smoke_screenshot or args.smoke_mini_screenshot)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("DailyFocus")

    server: QLocalServer | None = None
    if not is_smoke:
        if _notify_existing_instance():
            return 0
        QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        server = QLocalServer()
        server.listen(SINGLE_INSTANCE_KEY)

    data_dir = get_data_dir()
    config = ConfigManager(data_dir)
    repo = ScheduleRepository(data_dir, config)
    widget = DailyFocusWidget(data_dir, config, repo, enable_server=not is_smoke)

    if server is not None:
        def _on_new_conn() -> None:
            conn = server.nextPendingConnection()
            if conn:
                conn.readAll()
                conn.close()
            widget.bring_to_front()

        server.newConnection.connect(_on_new_conn)

    widget.show()

    if is_smoke:
        def _capture_and_quit() -> None:
            if args.smoke_screenshot:
                Path(args.smoke_screenshot).parent.mkdir(parents=True, exist_ok=True)
                widget.set_compact_mode(False, save=False)
                QApplication.processEvents()
                widget.grab().save(args.smoke_screenshot)
            if args.smoke_mini_screenshot:
                Path(args.smoke_mini_screenshot).parent.mkdir(parents=True, exist_ok=True)
                widget.set_compact_mode(True, save=False)
                QApplication.processEvents()
                widget.grab().save(args.smoke_mini_screenshot)
            widget.tray.hide()
            app.quit()

        QTimer.singleShot(450, _capture_and_quit)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
