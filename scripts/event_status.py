#!/usr/bin/env python3
"""Small, side-effect-free helpers for MIMBAR event status decisions."""
import datetime as dt
import re


def event_is_expired(event, now=None):
    """Return True when a dated event has definitely ended in Brunei local time.

    All-day entries remain visible through their event date. Timed entries with
    a known end time remain visible until that end; when only a start time is
    known, they leave the active feed once the start time has passed because
    the collector cannot prove that they are still running.
    """
    tz = dt.timezone(dt.timedelta(hours=8))
    now = now or dt.datetime.now(tz)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    else:
        now = now.astimezone(tz)
    try:
        event_day = dt.date.fromisoformat(event.get("eventDate") or "")
    except (TypeError, ValueError):
        return False
    try:
        last_day = dt.date.fromisoformat(event.get("endDate") or event_day.isoformat())
    except (TypeError, ValueError):
        last_day = event_day
    if last_day < now.date():
        return True
    if event_day > now.date() or last_day > now.date():
        return False

    def parse_clock(value):
        if not value:
            return None
        raw = str(value).strip().lower()
        m = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})\s*(pagi|petang|malam|am|pm)?", raw)
        if not m:
            return None
        hour, minute = int(m.group(1)), int(m.group(2))
        meridiem = m.group(3)
        if minute > 59 or hour > (12 if meridiem else 23) or hour < (1 if meridiem else 0):
            return None
        if meridiem in ("petang", "malam", "pm") and hour < 12:
            hour += 12
        elif meridiem in ("pagi", "am") and hour == 12:
            hour = 0
        return dt.time(hour, minute)

    start = parse_clock(event.get("startTime")) or parse_clock(event.get("time"))
    end = parse_clock(event.get("endTime"))
    if end is not None:
        return now.time().replace(tzinfo=None) >= end
    if start is not None:
        return now.time().replace(tzinfo=None) >= start
    return False
