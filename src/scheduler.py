"""Pure scheduling and real-time countdown calculation engine."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable

from .models import CalendarEvent, DaySnapshot, TZ_LOCAL


def get_local_now() -> datetime:
    return datetime.now().astimezone(TZ_LOCAL)


def format_duration_brief(total_seconds: int) -> str:
    """Format duration cleanly for duration badges, e.g. '3h', '1h 30m', '45分钟'."""
    total_seconds = max(0, int(total_seconds))
    total_minutes = (total_seconds + 30) // 60
    hours, minutes = divmod(total_minutes, 60)
    if hours > 0 and minutes > 0:
        return f"{hours}小时{minutes}分"
    if hours > 0:
        return f"{hours}小时"
    if minutes > 0:
        return f"{minutes}分钟"
    return f"{total_seconds}秒"


def format_countdown(total_seconds: float, include_seconds: bool = True) -> str:
    """Format remaining/until countdown clearly."""
    secs = max(0, int(total_seconds))
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    if days > 0:
        if hours > 0:
            return f"{days}天 {hours}小时{minutes:02d}分"
        return f"{days}天 {minutes}分"
    if hours > 0:
        if include_seconds:
            return f"{hours}小时 {minutes:02d}分 {seconds:02d}秒"
        return f"{hours}小时{minutes:02d}分"
    if minutes > 0:
        if include_seconds:
            return f"{minutes}分 {seconds:02d}秒"
        return f"{minutes}分钟"
    return f"{seconds}秒"


def compute_progress(start: datetime, end: datetime, now: datetime) -> float:
    total = (end - start).total_seconds()
    if total <= 0:
        return 1.0
    elapsed = (now - start).total_seconds()
    return max(0.0, min(1.0, elapsed / total))


def build_snapshot(
    events: Iterable[CalendarEvent],
    now: datetime | None = None,
    target_date: date | None = None,
    manual_done_ids: set[str] | None = None,
) -> DaySnapshot:
    """Compute real-time Now, Next, and target-day Agenda from all events."""
    now_dt = now.astimezone(TZ_LOCAL) if now else get_local_now()
    today = now_dt.date()
    view_date = target_date or today
    done_ids = manual_done_ids or set()

    all_events = list(events)
    timed_all = [e for e in all_events if not e.all_day and e.start_dt and e.end_dt]
    timed_all.sort(key=lambda e: (e.start_dt, e.end_dt, e.title))  # type: ignore[arg-type]

    # Target day agenda (today or user-browsed date)
    day_timed = [e for e in timed_all if e.covers_date(view_date)]
    day_all_day = [e for e in all_events if e.all_day and e.covers_date(view_date)]
    day_all_day.sort(key=lambda e: (e.start_date, e.category, e.title))

    # Live NOW (always based on actual current clock now_dt)
    current_events = [
        e for e in timed_all if e.start_dt <= now_dt < e.end_dt  # type: ignore[operator]
    ]
    # Sort concurrent events: shortest remaining / most recently started or non-gray priority
    current_events.sort(
        key=lambda e: (e.source == "outlook_calendar", e.start_dt, e.end_dt)  # type: ignore[arg-type]
    )

    # Live NEXT (strictly starts after now_dt; search today first, then up to +7 days)
    future_horizon = now_dt + timedelta(days=7)
    upcoming = [
        e
        for e in timed_all
        if now_dt < e.start_dt <= future_horizon  # type: ignore[operator]
    ]
    next_event = upcoming[0] if upcoming else None
    next_is_future_day = bool(
        next_event and next_event.start_dt and next_event.start_dt.date() > today
    )

    # Free gap bounds when nothing is active right now
    free_since: datetime | None = None
    free_until: datetime | None = None
    if not current_events:
        today_only = [e for e in timed_all if e.covers_date(today)]
        past_today = [e for e in today_only if e.end_dt <= now_dt]  # type: ignore[operator]
        if past_today:
            free_since = max(e.end_dt for e in past_today if e.end_dt)
        else:
            free_since = datetime(today.year, today.month, today.day, 0, 0, tzinfo=TZ_LOCAL)
        if next_event and next_event.start_dt and not next_is_future_day:
            free_until = next_event.start_dt

    # Progress stats for target day
    completed = 0
    for e in day_timed:
        is_past = e.end_dt is not None and e.end_dt <= now_dt
        if is_past or e.id in done_ids:
            completed += 1

    return DaySnapshot(
        now=now_dt,
        target_date=view_date,
        is_viewing_today=(view_date == today),
        current_events=current_events,
        free_since=free_since,
        free_until=free_until,
        next_event=next_event,
        next_is_future_day=next_is_future_day,
        today_timed=day_timed,
        today_all_day=day_all_day,
        completed_timed=completed,
        total_timed=len(day_timed),
    )


def format_day_header(d: date, today: date) -> str:
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    wd = weekdays[d.weekday()]
    delta = (d - today).days
    if delta == 1:
        return f"{d.month}月{d.day}日 {wd} · 明天"
    if delta == -1:
        return f"{d.month}月{d.day}日 {wd} · 昨天"
    return f"{d.month}月{d.day}日 {wd}"
