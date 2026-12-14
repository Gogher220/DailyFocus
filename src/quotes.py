"""Deterministic cross-device daily inspirational quote engine (PC & Mobile identical)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from .paths import get_bundle_dir

ANCHOR_DATE = date(2026, 12, 14)


@dataclass(frozen=True)
class DailyQuote:
    id: str
    theme: str
    zh: str
    en: str
    author: str
    source: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "theme": self.theme,
            "zh": self.zh,
            "en": self.en,
            "author": self.author,
            "source": self.source,
        }


def load_quotes(data_dir: Path | None = None) -> list[DailyQuote]:
    candidates: list[Path] = []
    if data_dir is not None:
        candidates.append(data_dir / "quotes.json")
    candidates.append(get_bundle_dir() / "data" / "quotes.json")
    candidates.append(Path(__file__).resolve().parent.parent / "data" / "quotes.json")

    raw_items: list[dict[str, Any]] = []
    for p in candidates:
        if p.exists():
            try:
                raw_items = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw_items, list) and raw_items:
                    break
            except Exception:
                continue

    out: list[DailyQuote] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        zh = str(item.get("zh") or "").strip()
        author = str(item.get("author") or "").strip()
        if not zh or not author:
            continue
        out.append(
            DailyQuote(
                id=str(item.get("id") or f"q{idx + 1:02d}"),
                theme=str(item.get("theme") or "坚韧前行").strip(),
                zh=zh,
                en=str(item.get("en") or "").strip(),
                author=author,
                source=str(item.get("source") or "").strip(),
            )
        )

    if not out:
        out.append(
            DailyQuote(
                id="q01",
                theme="坚韧前行",
                zh="为你所珍视的事物而奋斗，并用一种能让他人愿与你同行的方式去坚持。",
                en="Fight for the things that you care about, but do it in a way that will lead others to join you.",
                author="鲁斯·巴德·金斯伯格 (Ruth Bader Ginsburg)",
                source="哈佛大学演讲 · 2015",
            )
        )
    return out


def get_quote_for_date(
    target_date: date,
    quotes: list[DailyQuote],
    offset: int = 0,
) -> tuple[DailyQuote, int]:
    """Deterministic index shared identically by Windows EXE and Android APK."""
    n = len(quotes)
    delta_days = (target_date - ANCHOR_DATE).days
    idx = ((delta_days + int(offset)) % n + n) % n
    return quotes[idx], idx
