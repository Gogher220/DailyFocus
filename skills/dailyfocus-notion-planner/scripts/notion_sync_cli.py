"""Universal Notion Auto-Discovery, Schedule Exporter, and Zero-Overlap Auditor for DailyFocus."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if (ROOT / "src").exists():
    sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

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
)


def pick_color(name: str, index: int) -> str:
    low = (name or "").lower()
    if any(k in low for k in ("生活", "日常", "餐", "休", "健康", "life", "personal", "habit")):
        return "#D4A548"
    if any(k in low for k in ("课表", "例行", "会议", "class", "schedule", "meeting", "routine")):
        return "#8E929B"
    if any(k in low for k in ("科研", "开发", "工作", "work", "dev", "research", "code")):
        return "#4B8BBE"
    if any(k in low for k in ("阅读", "论文", "逻辑", "思考", "reading", "paper", "notes")):
        return "#9575CD"
    if any(k in low for k in ("学习", "课程", "复习", "考试", "study", "course", "exam")):
        return "#4FA882"
    return HARMONIOUS_PALETTE[index % len(HARMONIOUS_PALETTE)]


def discover_databases(token: str) -> list[dict]:
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json",
    }
    resp = requests.post(
        "https://api.notion.com/v1/search",
        headers=headers,
        json={"filter": {"value": "database", "property": "object"}, "page_size": 100},
        timeout=15,
    )
    resp.raise_for_status()
    dbs: list[dict] = []
    for obj in resp.json().get("results", []):
        if obj.get("archived") or obj.get("in_trash"):
            continue
        props = obj.get("properties") or {}
        date_cols = [k for k, v in props.items() if isinstance(v, dict) and v.get("type") == "date"]
        if not date_cols:
            continue
        chosen = date_cols[0]
        for pref in PREFERRED_DATE_NAMES:
            hit = next((c for c in date_cols if c.lower() == pref.lower()), None)
            if hit:
                chosen = hit
                break
        title = "".join(t.get("plain_text", "") for t in (obj.get("title") or [])).strip() or f"Notion日历 {len(dbs) + 1}"
        db_id = obj["id"]
        dbs.append(
            {
                "database_id": db_id,
                "source": f"notion_{db_id.replace('-', '')[:10]}",
                "calendar_name": title,
                "category": title,
                "color": pick_color(title, len(dbs)),
                "date_property": chosen,
            }
        )
    return dbs


def sync_to_schedule(token: str, out_path: Path) -> None:
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json",
    }
    dbs = discover_databases(token)
    print(f"Discovered {len(dbs)} Notion calendar database(s):")
    for d in dbs:
        print(f"  - {d['calendar_name']} (date={d['date_property']}, color={d['color']}, id={d['database_id']})")

    events: list[dict] = []
    for d in dbs:
        cursor = None
        while True:
            body = {"page_size": 100}
            if cursor:
                body["start_cursor"] = cursor
            r = requests.post(
                f"https://api.notion.com/v1/databases/{d['database_id']}/query",
                headers=headers,
                json=body,
                timeout=15,
            )
            r.raise_for_status()
            data = r.json()
            for page in data.get("results", []):
                if page.get("archived") or page.get("in_trash"):
                    continue
                props = page.get("properties") or {}
                title = ""
                for p in props.values():
                    if isinstance(p, dict) and p.get("type") == "title":
                        title = "".join(x.get("plain_text", "") for x in (p.get("title") or [])).strip()
                        break
                dt_obj = (props.get(d["date_property"]) or {}).get("date")
                if not title or "跳过" in title or not dt_obj or not dt_obj.get("start"):
                    continue
                s_raw = dt_obj["start"]
                e_raw = dt_obj.get("end") or s_raw
                events.append(
                    {
                        "id": page.get("id", ""),
                        "title": title,
                        "start": s_raw,
                        "end": e_raw,
                        "all_day": "T" not in s_raw,
                        "end_exclusive": False,
                        "source": d["source"],
                        "calendar_name": d["calendar_name"],
                        "category": d["category"],
                        "color": d["color"],
                        "location": "",
                        "description": "",
                        "url": page.get("url", ""),
                    }
                )
            if data.get("has_more") and data.get("next_cursor"):
                cursor = data["next_cursor"]
            else:
                break

    events.sort(key=lambda x: (x["all_day"], x["start"], x["end"], x["title"]))
    payload = {
        "schema_version": 2,
        "is_demo": False,
        "remote_synced": True,
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "events": events,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(events)} events -> {out_path}")
    audit_schedule(out_path)


def audit_schedule(schedule_path: Path) -> int:
    raw = json.loads(schedule_path.read_text(encoding="utf-8"))
    timed = [e for e in raw.get("events", []) if not e.get("all_day") and "T" in str(e.get("start", ""))]
    timed.sort(key=lambda x: (x["start"], x["end"]))
    overlaps = 0
    for i in range(len(timed)):
        sa = datetime.fromisoformat(timed[i]["start"].replace("Z", "+00:00"))
        ea = datetime.fromisoformat(timed[i]["end"].replace("Z", "+00:00"))
        for j in range(i + 1, len(timed)):
            sb = datetime.fromisoformat(timed[j]["start"].replace("Z", "+00:00"))
            if sb >= ea:
                break
            overlaps += 1
            print(
                f"  [OVERLAP] {timed[i]['start']}..{timed[i]['end']} ({timed[i]['title']}) "
                f"<-> {timed[j]['start']}..{timed[j]['end']} ({timed[j]['title']})"
            )
    print(f"Audit complete: timed_events={len(timed)}, overlaps={overlaps}")
    return overlaps


def main() -> None:
    ap = argparse.ArgumentParser(description="DailyFocus Universal Notion Sync & Conflict Auditor")
    ap.add_argument("--token", default="", help="Notion Internal Integration Token (ntn_...)")
    ap.add_argument("--discover", action="store_true", help="List auto-discovered Notion calendar databases")
    ap.add_argument("--sync", action="store_true", help="Pull events and export schedule.json")
    ap.add_argument("--audit", default="", help="Path to schedule.json to audit for time overlaps")
    ap.add_argument("--out", default="data/schedule.json", help="Output schedule.json path")
    args = ap.parse_args()

    if args.audit:
        audit_schedule(Path(args.audit))
        return
    if not args.token:
        ap.error("--token is required for --discover or --sync")
    if args.discover:
        dbs = discover_databases(args.token)
        print(json.dumps(dbs, ensure_ascii=False, indent=2))
    if args.sync:
        sync_to_schedule(args.token, Path(args.out))


if __name__ == "__main__":
    main()
