"""Universal Notion Auto-Discovery, RFC 5545 ICS Sync, and Hot-Reload Repository."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dateutil.rrule import rrulestr

from .models import (
    CATEGORY_COLORS,
    HARMONIOUS_PALETTE,
    TZ_LOCAL,
    CalendarEvent,
    parse_iso_datetime,
    pick_harmonious_color,
)
from .paths import ensure_seeded_quotes, ensure_seeded_schedule, is_frozen

PREFERRED_DATE_NAMES = (
    "时间轴",
    "截止日期",
    "日期",
    "时间",
    "日程",
    "Date",
    "Timeline",
    "Schedule",
    "Due",
    "Due Date",
)

DEFAULT_CONFIG: dict[str, Any] = {
    "window_layer": "top",        # "top" | "normal" | "bottom"
    "lock_position": False,
    "opacity": 0.94,
    "compact_mode": False,
    "show_all_day": True,
    "show_daily_quote": True,
    "show_quote_english": True,
    "quote_offset_date": "",
    "quote_offset": 0,
    "mobile_sync_enabled": True,
    "mobile_sync_port": 18765,
    "gist_token": "",
    "gist_id": "",
    "gist_raw_url": "",
    "notify_before_minutes": 5,
    "notify_on_start": True,
    "autostart": False,
    "sync_interval_minutes": 10,
    "notion_token": "",
    "notion_databases": [],       # Auto-discovered or user-configured list of Notion DBs
    "ics_urls": [],               # List of {"source": ..., "url": ..., "category": ..., "color": ...}
    "skip_keywords": ["跳过", "[skip]"],
    "enabled_sources": {
        "custom": True,
    },
    "geometry": None,
}


class ConfigManager:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "config.json"
        self.data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                for k, v in saved.items():
                    if k == "enabled_sources" and isinstance(v, dict):
                        cfg["enabled_sources"].update(v)
                    else:
                        cfg[k] = v
            except Exception:
                pass
        return cfg

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()


def set_windows_autostart(enabled: bool) -> tuple[bool, str]:
    """Toggle current-user Windows Run registry entry cleanly."""
    if sys.platform != "win32":
        return False, "仅支持 Windows"
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        app_name = "DailyFocusPinnedWidget"
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if is_frozen():
                    cmd = f'"{sys.executable}"'
                else:
                    main_script = Path(__file__).resolve().parent / "main.py"
                    pythonw = Path(sys.executable).with_name("pythonw.exe")
                    exe = pythonw if pythonw.exists() else Path(sys.executable)
                    cmd = f'"{exe}" -m src.main' if main_script.exists() else f'"{exe}"'
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
        return True, "已更新开机自启"
    except Exception as exc:
        return False, f"设置开机自启失败：{exc}"


class DoneStateManager:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "done_state.json"
        self.done_ids: set[str] = self._load()

    def _load(self) -> set[str]:
        if not self.path.exists():
            return set()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return set(str(x) for x in raw)
        except Exception:
            pass
        return set()

    def toggle(self, event_id: str) -> bool:
        if event_id in self.done_ids:
            self.done_ids.remove(event_id)
            state = False
        else:
            self.done_ids.add(event_id)
            state = True
        self.path.write_text(
            json.dumps(sorted(self.done_ids), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return state


class CustomEventsManager:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "custom_events.json"

    def load(self) -> list[CalendarEvent]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            out: list[CalendarEvent] = []
            for item in raw if isinstance(raw, list) else []:
                ev = CalendarEvent.from_dict(item, is_custom=True)
                if ev:
                    out.append(ev)
            return out
        except Exception:
            return []

    def add_event(
        self,
        title: str,
        day: date,
        start_hm: str,
        end_hm: str,
        category: str = "临时日程",
        location: str = "",
        description: str = "",
    ) -> CalendarEvent:
        sh, sm = [int(x) for x in start_hm.split(":")]
        eh, em = [int(x) for x in end_hm.split(":")]
        start_dt = datetime(day.year, day.month, day.day, sh, sm, tzinfo=TZ_LOCAL)
        if eh == 24 and em == 0:
            end_dt = datetime(day.year, day.month, day.day, 0, 0, tzinfo=TZ_LOCAL) + timedelta(days=1)
        else:
            end_dt = datetime(day.year, day.month, day.day, eh, em, tzinfo=TZ_LOCAL)
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)

        ev = CalendarEvent(
            id=f"custom_{uuid.uuid4().hex[:10]}",
            title=title.strip(),
            start_dt=start_dt,
            end_dt=end_dt,
            start_date=day,
            end_date=end_dt.date(),
            all_day=False,
            source="custom",
            calendar_name=category,
            category=category,
            color=CATEGORY_COLORS.get(category, "#56B6C2"),
            location=location.strip(),
            description=description.strip(),
            is_custom=True,
        )
        items = [e.to_dict() for e in self.load()]
        items.append(ev.to_dict())
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        return ev

    def delete_event(self, event_id: str) -> None:
        items = [e.to_dict() for e in self.load() if e.id != event_id]
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


# --- Universal Notion Database Auto-Discovery & Sync ---

def _notion_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token.strip()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json",
    }


def _extract_plain_text(rich_list: Any) -> str:
    if not isinstance(rich_list, list):
        return ""
    return "".join(str(p.get("plain_text") or "") for p in rich_list if isinstance(p, dict)).strip()


def discover_notion_databases(token: str) -> list[dict[str, Any]]:
    """Auto-discover all Notion databases shared with the user's integration that have a Date column."""
    headers = _notion_headers(token)
    discovered: list[dict[str, Any]] = []
    cursor: str | None = None

    while True:
        body: dict[str, Any] = {
            "filter": {"value": "database", "property": "object"},
            "page_size": 100,
        }
        if cursor:
            body["start_cursor"] = cursor
        resp = requests.post(
            "https://api.notion.com/v1/search", headers=headers, json=body, timeout=15
        )
        resp.raise_for_status()
        payload = resp.json()

        for db_obj in payload.get("results", []):
            if db_obj.get("archived") or db_obj.get("in_trash"):
                continue
            db_id = str(db_obj.get("id") or "").strip()
            if not db_id:
                continue
            props = db_obj.get("properties") or {}
            date_cols = [
                col_name
                for col_name, meta in props.items()
                if isinstance(meta, dict) and meta.get("type") == "date"
            ]
            if not date_cols:
                continue

            # Pick the most likely primary schedule date column
            chosen_date_col = date_cols[0]
            for pref in PREFERRED_DATE_NAMES:
                for col in date_cols:
                    if col.lower() == pref.lower():
                        chosen_date_col = col
                        break
                else:
                    continue
                break

            db_title = _extract_plain_text(db_obj.get("title")) or f"Notion日历 {len(discovered) + 1}"
            short_id = db_id.replace("-", "")[:10]
            color = pick_harmonious_color(db_title, len(discovered))
            discovered.append(
                {
                    "database_id": db_id,
                    "source": f"notion_{short_id}",
                    "calendar_name": db_title,
                    "category": db_title,
                    "color": color,
                    "date_property": chosen_date_col,
                    "enabled": True,
                }
            )

        if payload.get("has_more") and payload.get("next_cursor"):
            cursor = payload["next_cursor"]
        else:
            break

    return discovered


def _extract_notion_title(props: dict[str, Any]) -> str:
    for prop in props.values():
        if isinstance(prop, dict) and prop.get("type") == "title":
            return _extract_plain_text(prop.get("title"))
    return ""


def _extract_notion_date(props: dict[str, Any], preferred_name: str) -> dict[str, Any] | None:
    if preferred_name and preferred_name in props and props[preferred_name].get("type") == "date":
        return props[preferred_name].get("date")
    for pref in PREFERRED_DATE_NAMES:
        if pref in props and isinstance(props[pref], dict) and props[pref].get("type") == "date":
            return props[pref].get("date")
    for prop in props.values():
        if isinstance(prop, dict) and prop.get("type") == "date":
            return prop.get("date")
    return None


def fetch_notion_databases(
    token: str,
    databases: list[dict[str, Any]],
    skip_keywords: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query user's Notion databases (auto-discovered or specified) via official Notion REST API."""
    headers = _notion_headers(token)
    collected: list[dict[str, Any]] = []
    synced_sources: list[str] = []
    skips = [k for k in (skip_keywords or []) if k]

    for idx, db in enumerate(databases):
        if not db.get("enabled", True):
            continue
        db_id = str(db.get("database_id") or "").strip()
        if not db_id:
            continue
        source = str(db.get("source") or f"notion_{db_id.replace('-', '')[:10]}")
        cal_name = str(db.get("calendar_name") or db.get("category") or f"Notion {idx + 1}")
        category = str(db.get("category") or cal_name)
        color = str(db.get("color") or pick_harmonious_color(cal_name, idx))
        date_prop = str(db.get("date_property") or "")

        url = f"https://api.notion.com/v1/databases/{db_id}/query"
        cursor: str | None = None
        db_ok = False
        while True:
            body: dict[str, Any] = {"page_size": 100}
            if cursor:
                body["start_cursor"] = cursor
            resp = requests.post(url, headers=headers, json=body, timeout=15)
            if resp.status_code == 404:
                break
            resp.raise_for_status()
            db_ok = True
            payload = resp.json()
            for page in payload.get("results", []):
                if page.get("archived") or page.get("in_trash"):
                    continue
                props = page.get("properties", {})
                title = _extract_notion_title(props)
                if not title or any(sk in title for sk in skips):
                    continue
                dt_obj = _extract_notion_date(props, date_prop)
                if not dt_obj or not dt_obj.get("start"):
                    continue
                start_raw = dt_obj["start"]
                end_raw = dt_obj.get("end") or start_raw
                all_day = "T" not in start_raw
                if not all_day and end_raw == start_raw:
                    try:
                        end_raw = (parse_iso_datetime(start_raw) + timedelta(hours=1)).isoformat()
                    except Exception:
                        pass
                collected.append(
                    {
                        "id": page.get("id", ""),
                        "title": title,
                        "start": start_raw,
                        "end": end_raw,
                        "all_day": all_day,
                        "end_exclusive": False,
                        "source": source,
                        "calendar_name": cal_name,
                        "category": category,
                        "color": color,
                        "location": "",
                        "description": "",
                        "url": page.get("url", ""),
                    }
                )
            if payload.get("has_more") and payload.get("next_cursor"):
                cursor = payload["next_cursor"]
            else:
                break
        if db_ok:
            synced_sources.append(source)

    return collected, synced_sources


# --- Lightweight RFC 5545 ICS Parser with RRULE Support ---

def _unfold_ics_lines(text: str) -> list[str]:
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: list[str] = []
    for line in raw_lines:
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    return lines


def _parse_ics_dt(raw_val: str, params: str) -> tuple[datetime | date | None, bool]:
    val = raw_val.strip()
    is_date = "VALUE=DATE" in params.upper() or (len(val) == 8 and val.isdigit())
    try:
        if is_date:
            return date(int(val[0:4]), int(val[4:6]), int(val[6:8])), True
        if val.endswith("Z"):
            dt = datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return dt.astimezone(TZ_LOCAL), False
        if len(val) == 15 and "T" in val:
            dt = datetime.strptime(val, "%Y%m%dT%H%M%S").replace(tzinfo=TZ_LOCAL)
            return dt, False
    except Exception:
        return None, is_date
    return None, is_date


def fetch_ics_url(
    url: str,
    source: str = "ics_calendar",
    calendar_name: str = "课表与例行",
    category: str = "课表与例行",
    color: str = "#8E929B",
) -> list[dict[str, Any]]:
    """Download and expand ICS events across [today - 2d, today + 35d]."""
    clean_url = url.strip()
    if clean_url.lower().startswith("webcal://"):
        clean_url = "https://" + clean_url[9:]
    resp = requests.get(clean_url, timeout=20)
    resp.raise_for_status()
    lines = _unfold_ics_lines(resp.text)

    now = datetime.now(TZ_LOCAL)
    win_start = now - timedelta(days=2)
    win_end = now + timedelta(days=35)

    events: list[dict[str, Any]] = []
    in_ev = False
    cur: dict[str, Any] = {}

    for line in lines:
        if line == "BEGIN:VEVENT":
            in_ev = True
            cur = {"exdates": []}
            continue
        if line == "END:VEVENT" and in_ev:
            in_ev = False
            title = (cur.get("summary") or "").strip()
            dtstart = cur.get("dtstart")
            if not title or dtstart is None:
                continue
            is_date = bool(cur.get("is_date"))
            dtend = cur.get("dtend")
            uid = cur.get("uid") or uuid.uuid4().hex[:8]
            loc = cur.get("location", "")
            desc = cur.get("description", "")
            rrule_str = cur.get("rrule")

            if is_date and isinstance(dtstart, date) and not isinstance(dtstart, datetime):
                ed = dtend if isinstance(dtend, date) else dtstart
                events.append(
                    {
                        "id": f"ics_{uid}_{dtstart.isoformat()}",
                        "title": title,
                        "start": dtstart.isoformat(),
                        "end": ed.isoformat(),
                        "all_day": True,
                        "end_exclusive": ed > dtstart,
                        "source": source,
                        "calendar_name": calendar_name,
                        "category": category,
                        "color": color,
                        "location": loc,
                        "description": desc,
                        "url": "",
                    }
                )
            elif isinstance(dtstart, datetime):
                dur = (
                    (dtend - dtstart)
                    if isinstance(dtend, datetime) and dtend > dtstart
                    else timedelta(minutes=60)
                )
                if rrule_str:
                    try:
                        rule = rrulestr(rrule_str, dtstart=dtstart.replace(tzinfo=None))
                        ex_naive = {
                            x.replace(tzinfo=None)
                            for x in cur.get("exdates", [])
                            if isinstance(x, datetime)
                        }
                        occs = rule.between(
                            win_start.replace(tzinfo=None),
                            win_end.replace(tzinfo=None),
                            inc=True,
                        )
                        for occ in occs:
                            if occ in ex_naive:
                                continue
                            st = occ.replace(tzinfo=TZ_LOCAL)
                            en = st + dur
                            events.append(
                                {
                                    "id": f"ics_{uid}_{st.strftime('%Y%m%dT%H%M')}",
                                    "title": title,
                                    "start": st.isoformat(),
                                    "end": en.isoformat(),
                                    "all_day": False,
                                    "source": source,
                                    "calendar_name": calendar_name,
                                    "category": category,
                                    "color": color,
                                    "location": loc,
                                    "description": desc,
                                    "url": "",
                                }
                            )
                    except Exception:
                        pass
                else:
                    en = dtstart + dur
                    if en >= win_start and dtstart <= win_end:
                        events.append(
                            {
                                "id": f"ics_{uid}_{dtstart.strftime('%Y%m%dT%H%M')}",
                                "title": title,
                                "start": dtstart.isoformat(),
                                "end": en.isoformat(),
                                "all_day": False,
                                "source": source,
                                "calendar_name": calendar_name,
                                "category": category,
                                "color": color,
                                "location": loc,
                                "description": desc,
                                "url": "",
                            }
                        )
            continue

        if not in_ev or ":" not in line:
            continue
        left, val = line.split(":", 1)
        prop_name = left.split(";", 1)[0].upper()
        params = left[len(prop_name):]
        val_unesc = val.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";")
        if prop_name == "SUMMARY":
            cur["summary"] = val_unesc
        elif prop_name == "UID":
            cur["uid"] = val.strip()
        elif prop_name == "LOCATION":
            cur["location"] = val_unesc.strip()
        elif prop_name == "DESCRIPTION":
            cur["description"] = val_unesc.strip()
        elif prop_name == "RRULE":
            cur["rrule"] = val.strip()
        elif prop_name == "DTSTART":
            dt_v, is_d = _parse_ics_dt(val, params)
            cur["dtstart"] = dt_v
            cur["is_date"] = is_d
        elif prop_name == "DTEND":
            dt_v, _ = _parse_ics_dt(val, params)
            cur["dtend"] = dt_v
        elif prop_name == "EXDATE":
            for part in val.split(","):
                ex_v, _ = _parse_ics_dt(part, params)
                if ex_v:
                    cur["exdates"].append(ex_v)

    return events


def _shift_demo_events_to_today(raw_events: list[dict[str, Any]], anchor_str: str) -> list[dict[str, Any]]:
    """Keep onboarding demo schedule dynamically anchored to user's actual today date."""
    try:
        anchor_d = date.fromisoformat(anchor_str[:10])
    except Exception:
        return raw_events
    today_d = datetime.now(TZ_LOCAL).date()
    delta = today_d - anchor_d
    if delta.days == 0:
        return raw_events

    shifted: list[dict[str, Any]] = []
    for item in raw_events:
        cp = dict(item)
        try:
            if cp.get("all_day"):
                s_d = date.fromisoformat(str(cp["start"])[:10]) + delta
                e_d = date.fromisoformat(str(cp.get("end") or cp["start"])[:10]) + delta
                cp["start"] = s_d.isoformat()
                cp["end"] = e_d.isoformat()
            else:
                s_dt = parse_iso_datetime(str(cp["start"])) + delta
                e_dt = parse_iso_datetime(str(cp["end"])) + delta
                cp["start"] = s_dt.isoformat()
                cp["end"] = e_dt.isoformat()
        except Exception:
            pass
        shifted.append(cp)
    return shifted


class ScheduleRepository:
    def __init__(self, data_dir: Path, config: ConfigManager) -> None:
        self.data_dir = data_dir
        self.config = config
        self.schedule_path = ensure_seeded_schedule(data_dir)
        self.quotes_path = ensure_seeded_quotes(data_dir)
        self.custom_mgr = CustomEventsManager(data_dir)
        self.done_mgr = DoneStateManager(data_dir)
        self._last_mtime: float = 0.0
        self.exported_at: str = ""
        self.is_demo: bool = False
        self.available_sources: dict[str, dict[str, str]] = {}
        self.last_sync_status: str = "已就绪 · 点右上角 ⚙ 连接你的 Notion 日历"
        self._events: list[CalendarEvent] = []
        self.reload()

    def check_hot_reload(self) -> bool:
        try:
            mtime = self.schedule_path.stat().st_mtime if self.schedule_path.exists() else 0.0
            if mtime != self._last_mtime:
                self.reload()
                return True
        except OSError:
            pass
        return False

    def reload(self) -> list[CalendarEvent]:
        events: list[CalendarEvent] = []
        sources_seen: dict[str, dict[str, str]] = {}
        if self.schedule_path.exists():
            try:
                self._last_mtime = self.schedule_path.stat().st_mtime
                raw = json.loads(self.schedule_path.read_text(encoding="utf-8"))
                self.exported_at = str(raw.get("exported_at") or "")
                self.is_demo = bool(raw.get("is_demo", False))
                raw_items = list(raw.get("events", []))
                if self.is_demo:
                    raw_items = _shift_demo_events_to_today(
                        raw_items, str(raw.get("demo_anchor_date") or "2026-12-14")
                    )
                    self.last_sync_status = "当前为内置示例日程 · 点 ⚙ 填入 Notion Token 自动接入你的日历"
                elif self.last_sync_status.startswith("当前为内置示例"):
                    self.last_sync_status = "已加载本地同步日程"

                for item in raw_items:
                    ev = CalendarEvent.from_dict(item, is_custom=False)
                    if ev:
                        events.append(ev)
                        if ev.source not in sources_seen:
                            sources_seen[ev.source] = {
                                "category": ev.category,
                                "color": ev.color,
                            }
            except Exception:
                pass
        events.extend(self.custom_mgr.load())
        self.available_sources = sources_seen
        self._events = events
        return self.get_visible_events()

    def get_visible_events(self) -> list[CalendarEvent]:
        enabled = self.config.get("enabled_sources", {}) or {}
        return [e for e in self._events if enabled.get(e.source, True)]

    def sync_remote(self) -> tuple[bool, str]:
        """Auto-discover and sync user's Notion databases + ICS feeds into schedule.json."""
        token = str(self.config.get("notion_token") or "").strip()
        ics_urls = self.config.get("ics_urls") or []
        if not token and not ics_urls:
            self.reload()
            msg = (
                "请先在 ⚙ 设置中填入 Notion Token 或 ICS 链接"
                if self.is_demo
                else "本地刷新完成（未配置远端 Token/ICS）"
            )
            self.last_sync_status = msg
            return True, msg

        existing_raw: dict[str, Any] = {}
        if self.schedule_path.exists():
            try:
                existing_raw = json.loads(self.schedule_path.read_text(encoding="utf-8"))
            except Exception:
                existing_raw = {}

        # Drop demo placeholder events as soon as real sync runs
        kept_events = (
            []
            if existing_raw.get("is_demo")
            else list(existing_raw.get("events", []))
        )
        replaced_sources: set[str] = set()
        new_events: list[dict[str, Any]] = []
        notes: list[str] = []

        try:
            if token:
                configured_dbs = list(self.config.get("notion_databases") or [])
                discovered = discover_notion_databases(token)
                # Merge newly discovered databases while keeping user's custom colors/enabled flags
                by_id = {str(d.get("database_id")): d for d in configured_dbs if d.get("database_id")}
                for d in discovered:
                    did = d["database_id"]
                    if did not in by_id:
                        configured_dbs.append(d)
                        by_id[did] = d
                self.config.set("notion_databases", configured_dbs)

                if not configured_dbs:
                    notes.append("Notion 0 个数据库（请在数据库右上角 ··· → Connections 关联你的 Integration）")
                else:
                    notion_evs, synced_srcs = fetch_notion_databases(
                        token,
                        configured_dbs,
                        skip_keywords=self.config.get("skip_keywords") or ["跳过", "[skip]"],
                    )
                    replaced_sources.update(synced_srcs)
                    new_events.extend(notion_evs)
                    notes.append(f"Notion {len(synced_srcs)} 库 / {len(notion_evs)} 条")

            for idx, entry in enumerate(ics_urls):
                url = (entry.get("url") or "").strip() if isinstance(entry, dict) else str(entry).strip()
                if not url:
                    continue
                src = (entry.get("source") if isinstance(entry, dict) else None) or f"ics_cal_{idx + 1}"
                cat = (entry.get("category") if isinstance(entry, dict) else None) or (
                    "课表与例行" if idx == 0 else f"订阅日历 {idx + 1}"
                )
                col = (entry.get("color") if isinstance(entry, dict) else None) or (
                    "#8E929B" if idx == 0 else HARMONIOUS_PALETTE[idx % len(HARMONIOUS_PALETTE)]
                )
                ics_evs = fetch_ics_url(url, source=src, calendar_name=cat, category=cat, color=col)
                replaced_sources.add(src)
                new_events.extend(ics_evs)
                notes.append(f"ICS {len(ics_evs)} 条")

            merged = [e for e in kept_events if e.get("source") not in replaced_sources]
            merged.extend(new_events)
            now_iso = datetime.now(TZ_LOCAL).isoformat(timespec="seconds")
            payload = {
                "schema_version": 2,
                "is_demo": False,
                "remote_synced": True,
                "exported_at": now_iso,
                "timezone": str(TZ_LOCAL),
                "events": merged,
            }
            self.schedule_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.reload()
            self.last_sync_status = f"同步成功（{' · '.join(notes)} · {datetime.now(TZ_LOCAL).strftime('%H:%M')}）"
            return True, self.last_sync_status
        except Exception as exc:
            self.last_sync_status = f"远端同步失败：{exc}"
            return False, self.last_sync_status
