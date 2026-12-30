from __future__ import annotations

import calendar
from datetime import date, timedelta
from functools import lru_cache

ALL_SLOTS = ("BREAKFAST", "LUNCH", "DINNER")
LD_SLOTS = ("LUNCH", "DINNER")

FIXED_EVENTS = {
    (1, 1): ("NEW_YEAR", "HOLIDAY", "Yeni il bayramı", "New Year Holiday", ALL_SLOTS, True),
    (1, 2): ("NEW_YEAR", "HOLIDAY", "Yeni il bayramı (2-ci gün)", "New Year Holiday (Day 2)", ALL_SLOTS, True),
    (1, 20): ("JAN_20", "MOURNING", "20 Yanvar — Ümumxalq Hüzn Günü", "Jan 20 — National Mourning Day", (), False),
    (2, 14): ("VALENTINES", "HOLIDAY", "Sevgililər günü", "Valentine's Day", LD_SLOTS, False),
    (3, 8): ("WOMENS_DAY", "HOLIDAY", "8 Mart — Qadınlar Günü", "International Women's Day", ALL_SLOTS, True),
    (3, 20): ("NOVRUZ", "HOLIDAY", "Novruz bayramı", "Novruz Holiday", ALL_SLOTS, True),
    (3, 21): ("NOVRUZ", "HOLIDAY", "Novruz bayramı", "Novruz Holiday", ALL_SLOTS, True),
    (3, 22): ("NOVRUZ", "HOLIDAY", "Novruz bayramı", "Novruz Holiday", ALL_SLOTS, True),
    (3, 23): ("NOVRUZ", "HOLIDAY", "Novruz bayramı", "Novruz Holiday", ALL_SLOTS, True),
    (3, 24): ("NOVRUZ", "HOLIDAY", "Novruz bayramı", "Novruz Holiday", ALL_SLOTS, True),
    (5, 9): ("VICTORY_9MAY", "HOLIDAY", "9 May — Qələbə Günü", "May 9 Holiday", ALL_SLOTS, True),
    (5, 28): ("INDEPENDENCE", "HOLIDAY", "28 May — Müstəqillik Günü", "Independence Day", ALL_SLOTS, True),
    (6, 15): ("SALVATION", "HOLIDAY", "Milli Qurtuluş Günü", "National Salvation Day", ALL_SLOTS, True),
    (6, 26): ("ARMED_FORCES", "HOLIDAY", "Silahlı Qüvvələr Günü", "Armed Forces Day", ALL_SLOTS, True),
    (11, 8): ("VICTORY_DAY", "HOLIDAY", "8 Noyabr — Zəfər Günü", "Victory Day", ALL_SLOTS, True),
    (11, 9): ("FLAG_DAY", "HOLIDAY", "Dövlət Bayrağı Günü", "State Flag Day", ALL_SLOTS, True),
    (12, 31): ("SOLIDARITY_NYE", "HOLIDAY", "Həmrəylik Günü və Yeni il axşamı", "Solidarity Day & New Year's Eve", ALL_SLOTS, True),
}

ISLAMIC_HOLIDAYS = {
    2024: {
        (4, 10): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (4, 11): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (6, 16): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (6, 17): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2025: {
        (3, 30): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (3, 31): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (6, 6): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (6, 7): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2026: {
        (3, 20): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (3, 21): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (5, 27): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (5, 28): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2027: {
        (3, 9): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (3, 10): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (5, 16): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (5, 17): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2028: {
        (2, 26): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (2, 27): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (5, 5): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (5, 6): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2029: {
        (2, 14): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (2, 15): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (4, 24): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (4, 25): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2030: {
        (2, 4): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (2, 5): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (4, 13): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (4, 14): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2031: {
        (1, 24): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (1, 25): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (4, 3): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (4, 4): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
    2032: {
        (1, 14): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (1, 15): ("RAMAZAN", "Ramazan bayramı", "Ramadan Holiday"),
        (3, 22): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
        (3, 23): ("QURBAN", "Qurban bayramı", "Qurban Holiday"),
    },
}


def _pack(code: str, kind: str, name_az: str, name_en: str, slots: tuple[str, ...]) -> dict:
    return {"code": code, "kind": kind, "name_az": name_az, "name_en": name_en, "slots": slots}


def _shift_to_workday(d: date, blocked: set[date]) -> date:
    cur = d
    while cur.weekday() >= 5 or cur in blocked:
        cur -= timedelta(days=1)
        if cur.month != d.month:
            return d
    return cur


@lru_cache(maxsize=32)
def _year_map(year: int) -> dict[date, dict]:
    events: dict[date, dict] = {}
    official_nonworking: list[date] = []
    for (m, day), (code, kind, az, en, slots, nonwork) in FIXED_EVENTS.items():
        dt = date(year, m, day)
        events[dt] = _pack(code, kind, az, en, slots)
        if nonwork:
            official_nonworking.append(dt)
    for (m, day), (code, az, en) in ISLAMIC_HOLIDAYS.get(year, {}).items():
        dt = date(year, m, day)
        if dt not in events:
            events[dt] = _pack(code, "HOLIDAY", az, en, ALL_SLOTS)
            official_nonworking.append(dt)
    tue = date(year, 3, 19)
    while tue.weekday() != 1:
        tue -= timedelta(days=1)
    if tue not in events:
        events[tue] = _pack("ILAXIR_CERSENBE", "HOLIDAY", "İlaxır çərşənbəsi", "Last Pre-Novruz Tuesday", ("DINNER",))
    blocked_nonwork = set(official_nonworking) | {date(year, 1, 20)}
    for dt in sorted(official_nonworking):
        if dt.weekday() >= 5:
            cand = dt + timedelta(days=1)
            while cand.weekday() >= 5 or cand in blocked_nonwork:
                cand += timedelta(days=1)
            if cand.year == year and cand not in events:
                events[cand] = _pack("HOLIDAY_BRIDGE", "HOLIDAY", "Qeyri-iş günü (bayram əvəzi)", "Observed Public Holiday", ALL_SLOTS)
                blocked_nonwork.add(cand)
    paydays: set[date] = set()
    for month in range(1, 13):
        last_dom = calendar.monthrange(year, month)[1]
        early = 0
        for dom in range(1, min(10, last_dom + 1)):
            dt = date(year, month, dom)
            if dt.weekday() < 5 and dt not in blocked_nonwork:
                paydays.add(dt)
                early += 1
                if early >= 2:
                    break
        mid = _shift_to_workday(date(year, month, 15), blocked_nonwork)
        if mid.weekday() < 5 and mid not in blocked_nonwork:
            paydays.add(mid)
        end_dt = _shift_to_workday(date(year, month, last_dom), blocked_nonwork)
        if end_dt.weekday() < 5 and end_dt not in blocked_nonwork:
            paydays.add(end_dt)
    for dt in paydays:
        if dt not in events:
            events[dt] = _pack("PAYDAY", "PAYDAY", "Maaş və avans günü", "Payday Window", LD_SLOTS)
    return events


def day_event(d: date) -> dict | None:
    return _year_map(d.year).get(d)


def is_auto_event(d: date, slot: str) -> bool:
    ev = day_event(d)
    return bool(ev and ev["kind"] in ("HOLIDAY", "PAYDAY") and slot in ev["slots"])


def upcoming_events(start: date, days: int) -> list[dict]:
    out = []
    for k in range(days):
        d = start + timedelta(days=k)
        ev = day_event(d)
        if ev is not None:
            out.append({
                "date": d.isoformat(),
                "code": ev["code"],
                "kind": ev["kind"],
                "name_az": ev["name_az"],
                "name_en": ev["name_en"],
            })
    return out
