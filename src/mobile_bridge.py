"""Local LAN + Gist Cloud two-way sync bridge and APK distribution server for DailyFocus."""

from __future__ import annotations

import json
import socket
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import requests

from .models import TZ_LOCAL
from .paths import get_app_dir, get_bundle_dir
from .quotes import get_quote_for_date, load_quotes

DEFAULT_SYNC_PORT = 18765


def _is_virtual_or_tun_ip(ip: str) -> bool:
    # Filter Clash/Sing-box TUN (198.18.0.0/15), loopback (127.*), APIPA (169.254.*)
    return (
        ip.startswith("127.")
        or ip.startswith("169.254.")
        or ip.startswith("198.18.")
        or ip.startswith("198.19.")
    )


def get_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.3)
        s.connect(("223.5.5.5", 53))
        primary = s.getsockname()[0]
        s.close()
        if primary and not _is_virtual_or_tun_ip(primary):
            ips.append(primary)
    except Exception:
        pass

    try:
        _, _, host_ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in host_ips:
            if ip and not _is_virtual_or_tun_ip(ip) and ip not in ips:
                ips.append(ip)
    except Exception:
        pass

    # Prefer standard private Wi-Fi/hotspot ranges (192.168.*, 10.*, 172.*)
    ips.sort(
        key=lambda x: (
            0 if x.startswith("192.168.") else (1 if x.startswith("172.") else (2 if x.startswith("10.") else 3))
        )
    )
    return ips or ["127.0.0.1"]


def find_mobile_apk_path(data_dir: Path) -> Path | None:
    candidates = [
        get_app_dir() / "DailyFocus_Mobile.apk",
        data_dir / "DailyFocus_Mobile.apk",
        get_bundle_dir() / "data" / "DailyFocus_Mobile.apk",
        Path(__file__).resolve().parent.parent / "releases" / "DailyFocus_Mobile.apk",
        Path(__file__).resolve().parent.parent / "dist" / "DailyFocus_Mobile.apk",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def find_mobile_web_path() -> Path | None:
    candidates = [
        get_bundle_dir() / "mobile_web" / "index.html",
        Path(__file__).resolve().parent.parent / "mobile_web" / "index.html",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def build_sync_bundle(repo: Any, config: Any, data_dir: Path) -> dict[str, Any]:
    now = datetime.now(TZ_LOCAL)
    today_str = now.date().isoformat()
    quotes = load_quotes(data_dir)
    offset = get_effective_quote_offset(config, today_str)
    q, q_idx = get_quote_for_date(now.date(), quotes, offset=offset)

    schedule_raw: dict[str, Any] = {"events": []}
    if repo.schedule_path.exists():
        try:
            schedule_raw = json.loads(repo.schedule_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    return {
        "schema_version": 2,
        "synced_at": now.isoformat(timespec="seconds"),
        "today": today_str,
        "quote_offset": offset,
        "quote_index": q_idx,
        "today_quote": q.to_dict(),
        "quotes": [item.to_dict() for item in quotes],
        "done_ids": sorted(repo.done_mgr.done_ids),
        "custom_events": [e.to_dict() for e in repo.custom_mgr.load()],
        "enabled_sources": config.get("enabled_sources", {}),
        "schedule": schedule_raw,
        "apk_available": find_mobile_apk_path(data_dir) is not None,
    }


def get_effective_quote_offset(config: Any, today_str: str) -> int:
    saved_day = str(config.get("quote_offset_date") or "")
    if saved_day != today_str:
        return 0
    try:
        return int(config.get("quote_offset", 0))
    except Exception:
        return 0


def push_gist_sync(config: Any, bundle: dict[str, Any]) -> tuple[bool, str]:
    """Optional cross-network 5G sync via GitHub Gist when gist_token is configured."""
    gist_token = str(config.get("gist_token") or "").strip()
    if not gist_token:
        return False, "未配置云端 Gist Token"
    gist_id = str(config.get("gist_id") or "").strip()
    headers = {
        "Authorization": f"Bearer {gist_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    compact_bundle = dict(bundle)
    body = {
        "description": "DailyFocus PC-Mobile Live Sync Bundle",
        "public": False,
        "files": {
            "dailyfocus_sync.json": {
                "content": json.dumps(compact_bundle, ensure_ascii=False)
            }
        },
    }
    try:
        if gist_id:
            resp = requests.patch(
                f"https://api.github.com/gists/{gist_id}",
                headers=headers,
                json=body,
                timeout=15,
            )
        else:
            resp = requests.post(
                "https://api.github.com/gists",
                headers=headers,
                json=body,
                timeout=15,
            )
        resp.raise_for_status()
        data = resp.json()
        new_id = str(data.get("id") or gist_id)
        raw_url = ""
        files = data.get("files") or {}
        if "dailyfocus_sync.json" in files:
            raw_url = str(files["dailyfocus_sync.json"].get("raw_url") or "")
        if new_id and new_id != gist_id:
            config.set("gist_id", new_id)
        if raw_url:
            config.set("gist_raw_url", raw_url)
        return True, f"云端 Gist 已同步 ({new_id[:8]})"
    except Exception as exc:
        return False, f"云端 Gist 同步失败：{exc}"


class MobileSyncServer:
    """Background HTTP bridge enabling 1-tap phone sync, PWA preview, and APK download."""

    def __init__(
        self,
        data_dir: Path,
        config: Any,
        repo: Any,
        on_remote_mutation: Callable[[], None] | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.config = config
        self.repo = repo
        self.on_remote_mutation = on_remote_mutation
        self.port = int(self.config.get("mobile_sync_port", DEFAULT_SYNC_PORT))
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> int:
        if self._httpd is not None:
            return self.port

        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                return  # silent background daemon

            def _send_cors(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

            def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self._send_cors()
                self.end_headers()
                self.wfile.write(raw)

            def do_OPTIONS(self) -> None:
                self.send_response(204)
                self._send_cors()
                self.end_headers()

            def do_HEAD(self) -> None:
                parsed = urlparse(self.path)
                route = parsed.path.rstrip("/") or "/"
                if route in ("/download/DailyFocus_Mobile.apk", "/apk"):
                    apk = find_mobile_apk_path(bridge.data_dir)
                    if apk is not None and apk.exists():
                        self.send_response(200)
                        self.send_header("Content-Type", "application/vnd.android.package-archive")
                        self.send_header("Content-Length", str(apk.stat().st_size))
                        self._send_cors()
                        self.end_headers()
                        return
                self.send_response(200)
                self._send_cors()
                self.end_headers()

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                route = parsed.path.rstrip("/") or "/"

                if route == "/api/ping":
                    self._send_json(
                        {
                            "ok": True,
                            "app": "DailyFocus",
                            "version": 2,
                            "apk_available": find_mobile_apk_path(bridge.data_dir) is not None,
                        }
                    )
                    return

                if route == "/api/sync":
                    bundle = build_sync_bundle(bridge.repo, bridge.config, bridge.data_dir)
                    self._send_json(bundle)
                    return

                if route in ("/download/DailyFocus_Mobile.apk", "/apk"):
                    apk = find_mobile_apk_path(bridge.data_dir)
                    if apk is None or not apk.exists():
                        self._send_json({"ok": False, "error": "APK 尚未生成"}, status=404)
                        return
                    data = apk.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.android.package-archive")
                    self.send_header(
                        "Content-Disposition", 'attachment; filename="DailyFocus_Mobile.apk"'
                    )
                    self.send_header("Content-Length", str(len(data)))
                    self._send_cors()
                    self.end_headers()
                    self.wfile.write(data)
                    return

                if route in ("/", "/mobile", "/index.html"):
                    web_html = find_mobile_web_path()
                    if web_html and web_html.exists():
                        data = web_html.read_bytes()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Cache-Control", "no-cache")
                        self._send_cors()
                        self.end_headers()
                        self.wfile.write(data)
                        return
                    self._send_json({"ok": True, "message": "DailyFocus Sync Bridge Running"})
                    return

                self._send_json({"ok": False, "error": "Not Found"}, status=404)

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                route = parsed.path.rstrip("/")
                if route != "/api/sync":
                    self._send_json({"ok": False, "error": "Not Found"}, status=404)
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                    body_raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                    incoming = json.loads(body_raw)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=400)
                    return

                mutated = False
                # Merge mobile done toggles (set union or explicit toggle operations)
                toggle_id = str(incoming.get("toggle_done_id") or "").strip()
                if toggle_id:
                    bridge.repo.done_mgr.toggle(toggle_id)
                    mutated = True
                elif isinstance(incoming.get("done_ids"), list):
                    mobile_done = {str(x) for x in incoming["done_ids"] if x}
                    if not mobile_done.issubset(bridge.repo.done_mgr.done_ids):
                        bridge.repo.done_mgr.done_ids.update(mobile_done)
                        bridge.repo.done_mgr.path.write_text(
                            json.dumps(sorted(bridge.repo.done_mgr.done_ids), ensure_ascii=False, indent=2),
                            encoding="utf-8",
                        )
                        mutated = True

                # Merge custom quick-add event from mobile
                add_ev = incoming.get("add_custom_event")
                if isinstance(add_ev, dict) and add_ev.get("title"):
                    from datetime import date as _date

                    try:
                        d_obj = _date.fromisoformat(str(add_ev.get("date") or datetime.now(TZ_LOCAL).date().isoformat()))
                        bridge.repo.custom_mgr.add_event(
                            title=str(add_ev["title"]),
                            day=d_obj,
                            start_hm=str(add_ev.get("start_hm") or "12:30"),
                            end_hm=str(add_ev.get("end_hm") or "13:00"),
                            category=str(add_ev.get("category") or "临时日程"),
                            location=str(add_ev.get("location") or ""),
                        )
                        bridge.repo.reload()
                        mutated = True
                    except Exception:
                        pass

                # Sync daily quote offset if user tapped next quote on mobile
                if "quote_offset" in incoming and incoming["quote_offset"] is not None:
                    today_str = datetime.now(TZ_LOCAL).date().isoformat()
                    new_off = int(incoming["quote_offset"])
                    if new_off != get_effective_quote_offset(bridge.config, today_str):
                        bridge.config.data["quote_offset_date"] = today_str
                        bridge.config.data["quote_offset"] = new_off
                        bridge.config.save()
                        mutated = True

                if mutated and bridge.on_remote_mutation is not None:
                    try:
                        bridge.on_remote_mutation()
                    except Exception:
                        pass

                bundle = build_sync_bundle(bridge.repo, bridge.config, bridge.data_dir)
                self._send_json(bundle)

        for candidate_port in (self.port, 18766, 18767):
            try:
                httpd = ThreadingHTTPServer(("0.0.0.0", candidate_port), Handler)
                self._httpd = httpd
                self.port = candidate_port
                self._thread = threading.Thread(
                    target=httpd.serve_forever, name="DailyFocusMobileBridge", daemon=True
                )
                self._thread.start()
                break
            except OSError:
                continue
        return self.port

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None

    def primary_url(self) -> str:
        ip = get_lan_ips()[0]
        return f"http://{ip}:{self.port}"
