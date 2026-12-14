"""Convert any Notion Calendar MCP list-events JSON snapshot into DailyFocus schedule.json."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

HARMONIOUS_PALETTE = [
    "#4FA882",
    "#4B8BBE",
    "#9575CD",
    "#D4A548",
    "#E08E79",
    "#56B6C2",
    "#D97A54",
    "#7FB069",
]


def pick_color(cal_name: str, idx: int) -> str:
    low = (cal_name or "").lower()
    if low in ("calendar", "日历", "课表"):
        return "#8E929B"
    if any(k in low for k in ("生活", "日常", "life", "personal")):
        return "#D4A548"
    if any(k in low for k in ("科研", "开发", "工作", "work", "research", "ai")):
        return "#4B8BBE"
    if any(k in low for k in ("逻辑", "阅读", "思考", "论文", "logic", "reading")):
        return "#9575CD"
    if any(k in low for k in ("学习", "课程", "学期", "秋季", "春季", "study", "course")):
        return "#4FA882"
    return HARMONIOUS_PALETTE[idx % len(HARMONIOUS_PALETTE)]


def slugify(name: str, idx: int) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return f"cal_{s or idx}"


def export_mcp_snapshot(input_path: Path, output_path: Path) -> None:
    raw_text = input_path.read_text(encoding="utf-8")
    brace_idx = raw_text.find("{")
    raw = json.loads(raw_text[brace_idx:] if brace_idx >= 0 else raw_text)

    events: list[dict] = []
    sources: dict[str, dict] = {}
    seen_ids: set[str] = set()
    cal_idx = 0

    for acc in raw.get("accounts", []):
        for cal in acc.get("calendars", []):
            cal_name = (cal.get("name") or f"日历 {cal_idx + 1}").strip()
            color = pick_color(cal_name, cal_idx)
            src_key = slugify(cal_name, cal_idx)
            cal_idx += 1
            sources[cal_name] = {
                "source": src_key,
                "category": cal_name,
                "color": color,
                "enabled_default": True,
            }

            for ev in cal.get("events", []):
                ev_id = ev.get("eventId") or ""
                if ev_id and ev_id in seen_ids:
                    continue
                if ev_id:
                    seen_ids.add(ev_id)

                title = (ev.get("summary") or "").strip()
                if not title or "跳过" in title or "[skip]" in title:
                    continue
                period = ev.get("period", {})
                ptype = period.get("type")

                if ptype == "DATE_TIME":
                    start_iso = period.get("start", {}).get("dateTime")
                    end_iso = period.get("end", {}).get("dateTime")
                    if not start_iso or not end_iso:
                        continue
                    events.append(
                        {
                            "id": ev_id or f"{src_key}_{start_iso}_{title[:16]}",
                            "title": title,
                            "start": start_iso,
                            "end": end_iso,
                            "all_day": False,
                            "source": src_key,
                            "calendar_name": cal_name,
                            "category": cal_name,
                            "color": color,
                            "location": (ev.get("location") or "").strip(),
                            "description": (ev.get("description") or "").strip(),
                            "url": ev.get("webUrl") or "",
                        }
                    )
                elif ptype == "DATE":
                    start_d = period.get("start", {}).get("date")
                    end_d = period.get("end", {}).get("date")
                    if not start_d:
                        continue
                    events.append(
                        {
                            "id": ev_id or f"{src_key}_{start_d}_{title[:16]}",
                            "title": title,
                            "start": start_d,
                            "end": end_d or start_d,
                            "all_day": True,
                            "end_exclusive": bool(end_d and end_d != start_d),
                            "source": src_key,
                            "calendar_name": cal_name,
                            "category": cal_name,
                            "color": color,
                            "location": (ev.get("location") or "").strip(),
                            "description": (ev.get("description") or "").strip(),
                            "url": ev.get("webUrl") or "",
                        }
                    )

    events.sort(key=lambda x: (x["all_day"], x["start"], x["end"], x["title"]))
    payload = {
        "schema_version": 2,
        "is_demo": False,
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sources": sources,
        "events": events,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exported {len(events)} events across {len(sources)} calendar(s) -> {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python export_mcp_calendar.py <mcp_snapshot.json> <output_schedule.json>")
        raise SystemExit(1)
    export_mcp_snapshot(Path(sys.argv[1]), Path(sys.argv[2]))
