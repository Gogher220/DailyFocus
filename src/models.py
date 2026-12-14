"""Core data models and adaptive harmonious Morandi dark-mode color palette."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

# Auto-detect system local timezone (defaults cleanly to user's OS timezone)
TZ_LOCAL = datetime.now().astimezone().tzinfo or timezone(timedelta(hours=8))

# Harmonized 8-color dark-mode Morandi palette for multi-database Notion Calendars
HARMONIOUS_PALETTE: list[str] = [
    "#4FA882",  # Sage Mint — 学习 / 核心主线
    "#4B8BBE",  # Cobalt Blue — 深度工作 / 科研开发
    "#9575CD",  # Lavender Purple — 专题研读 / 思考创作
    "#D4A548",  # Warm Amber — 个人生活 / 餐饮休整
    "#E08E79",  # Rose Coral — 冲刺目标 / 重点里程碑
    "#56B6C2",  # Soft Teal — 机动事项 / 习惯打卡
    "#D97A54",  # Terracotta — 协作项目 / 外部事务
    "#7FB069",  # Olive Meadow — 运动健康 / 长期积累
]

CATEGORY_COLORS: dict[str, str] = {
    "课表与例行": "#8E929B",
    "核心学习": "#4FA882",
    "深度工作": "#4B8BBE",
    "专题研究": "#9575CD",
    "个人生活": "#D4A548",
    "目标冲刺": "#E08E79",
    "临时日程": "#56B6C2",
    "其他项目": "#D97A54",
}


def pick_harmonious_color(name: str, index: int = 0) -> str:
    """Assign a semantically fitting, visually harmonious color to any Notion database."""
    low = (name or "").lower()
    if any(k in low for k in ("生活", "日常", "餐", "休", "健康", "运动", "life", "personal", "habit", "health")):
        return "#D4A548"
    if any(k in low for k in ("课表", "例行", "会议", "日程表", "class", "schedule", "meeting", "routine", "outlook")):
        return "#8E929B"
    if any(k in low for k in ("科研", "开发", "工作", "工程", "代码", "work", "dev", "research", "code", "sprint")):
        return "#4B8BBE"
    if any(k in low for k in ("阅读", "论文", "逻辑", "思考", "写作", "reading", "paper", "notes", "writing")):
        return "#9575CD"
    if any(k in low for k in ("学习", "课程", "复习", "考试", "学期", "study", "course", "exam", "school")):
        return "#4FA882"
    return HARMONIOUS_PALETTE[index % len(HARMONIOUS_PALETTE)]


def parse_iso_datetime(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ_LOCAL)
    return dt.astimezone(TZ_LOCAL)


def parse_iso_date(value: str) -> date:
    return date.fromisoformat(value[:10])


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    title: str
    start_dt: datetime | None
    end_dt: datetime | None
    start_date: date
    end_date: date
    all_day: bool = False
    end_exclusive: bool = False
    source: str = "custom"
    calendar_name: str = "临时日程"
    category: str = "临时日程"
    color: str = "#56B6C2"
    location: str = ""
    description: str = ""
    url: str = ""
    is_custom: bool = False

    def covers_date(self, day: date) -> bool:
        if self.all_day:
            if self.end_exclusive:
                return self.start_date <= day < self.end_date
            return self.start_date <= day <= self.end_date
        if self.start_dt is None or self.end_dt is None:
            return False
        day_start = datetime(day.year, day.month, day.day, 0, 0, 0, tzinfo=TZ_LOCAL)
        day_end = day_start + timedelta(days=1)
        return self.start_dt < day_end and self.end_dt > day_start

    @property
    def duration_seconds(self) -> int:
        if self.all_day or self.start_dt is None or self.end_dt is None:
            return 0
        return max(0, int((self.end_dt - self.start_dt).total_seconds()))

    @property
    def time_range_label(self) -> str:
        if self.all_day or self.start_dt is None or self.end_dt is None:
            return "全天"
        end_str = (
            "24:00"
            if (
                self.end_dt.hour == 0
                and self.end_dt.minute == 0
                and self.end_dt.date() > self.start_dt.date()
            )
            else self.end_dt.strftime("%H:%M")
        )
        return f"{self.start_dt.strftime('%H:%M')} – {end_str}"

    @property
    def end_time_label(self) -> str:
        if self.all_day or self.start_dt is None or self.end_dt is None:
            return "全天"
        if (
            self.end_dt.hour == 0
            and self.end_dt.minute == 0
            and self.end_dt.date() > self.start_dt.date()
        ):
            return "24:00"
        return self.end_dt.strftime("%H:%M")

    @classmethod
    def from_dict(cls, item: dict[str, Any], is_custom: bool = False) -> "CalendarEvent | None":
        title = (item.get("title") or "").strip()
        if not title:
            return None
        all_day = bool(item.get("all_day", False))
        start_raw = item.get("start")
        end_raw = item.get("end") or start_raw
        if not start_raw:
            return None

        try:
            if all_day:
                sd = parse_iso_date(start_raw)
                ed = parse_iso_date(end_raw)
                start_dt, end_dt = None, None
            else:
                start_dt = parse_iso_datetime(start_raw)
                end_dt = parse_iso_datetime(end_raw)
                if end_dt <= start_dt:
                    end_dt = start_dt + timedelta(minutes=30)
                sd = start_dt.date()
                ed = end_dt.date()
        except Exception:
            return None

        category = item.get("category") or "其他项目"
        color = item.get("color") or CATEGORY_COLORS.get(category, "#56B6C2")
        return cls(
            id=str(item.get("id") or f"{start_raw}_{title[:20]}"),
            title=title,
            start_dt=start_dt,
            end_dt=end_dt,
            start_date=sd,
            end_date=ed,
            all_day=all_day,
            end_exclusive=bool(item.get("end_exclusive", False)),
            source=str(item.get("source") or ("custom" if is_custom else "local")),
            calendar_name=str(item.get("calendar_name") or category),
            category=category,
            color=color,
            location=str(item.get("location") or "").strip(),
            description=str(item.get("description") or "").strip(),
            url=str(item.get("url") or "").strip(),
            is_custom=is_custom or bool(item.get("is_custom", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "start": self.start_date.isoformat()
            if self.all_day
            else (self.start_dt.isoformat() if self.start_dt else ""),
            "end": self.end_date.isoformat()
            if self.all_day
            else (self.end_dt.isoformat() if self.end_dt else ""),
            "all_day": self.all_day,
            "end_exclusive": self.end_exclusive,
            "source": self.source,
            "calendar_name": self.calendar_name,
            "category": self.category,
            "color": self.color,
            "location": self.location,
            "description": self.description,
            "url": self.url,
            "is_custom": self.is_custom,
        }


@dataclass
class DaySnapshot:
    now: datetime
    target_date: date
    is_viewing_today: bool
    current_events: list[CalendarEvent] = field(default_factory=list)
    free_since: datetime | None = None
    free_until: datetime | None = None
    next_event: CalendarEvent | None = None
    next_is_future_day: bool = False
    today_timed: list[CalendarEvent] = field(default_factory=list)
    today_all_day: list[CalendarEvent] = field(default_factory=list)
    completed_timed: int = 0
    total_timed: int = 0
