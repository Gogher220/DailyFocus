"""Embed latest schedule.json and quotes.json into mobile_web/index.html and android_app/assets/."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TZ_SHANGHAI = timezone(timedelta(hours=8))


def main() -> None:
    sched_path = ROOT / "data" / "schedule.json"
    quotes_path = ROOT / "data" / "quotes.json"
    tpl_path = ROOT / "mobile_web" / "template.html"

    schedule = json.loads(sched_path.read_text(encoding="utf-8"))
    quotes = json.loads(quotes_path.read_text(encoding="utf-8"))

    bundle = {
        "schema_version": 2,
        "synced_at": datetime.now(TZ_SHANGHAI).isoformat(timespec="seconds"),
        "quote_offset": 0,
        "quote_offset_date": "",
        "quotes": quotes,
        "done_ids": [],
        "custom_events": [],
        "enabled_sources": {
            "outlook_calendar": True,
            "notion_fall_2026": True,
            "notion_ai_research": True,
            "notion_logic_research": True,
            "notion_personal_life": True,
            "notion_spinoza": False,
            "custom": True,
        },
        "schedule": schedule,
    }

    bundle_json = json.dumps(bundle, ensure_ascii=False)
    html = tpl_path.read_text(encoding="utf-8").replace("__SEED_BUNDLE_JSON__", bundle_json)

    out_web = ROOT / "mobile_web" / "index.html"
    out_web.write_text(html, encoding="utf-8")

    android_assets = ROOT / "android_app" / "assets"
    android_assets.mkdir(parents=True, exist_ok=True)
    (android_assets / "index.html").write_text(html, encoding="utf-8")
    (android_assets / "seed_bundle.json").write_text(bundle_json, encoding="utf-8")
    print(f"Built mobile assets: events={len(schedule.get('events', []))}, quotes={len(quotes)}")


if __name__ == "__main__":
    main()
