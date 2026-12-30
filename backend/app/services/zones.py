from __future__ import annotations

from datetime import date

ZONES = ("TOURIST", "BUSINESS", "MALL", "RESIDENTIAL")


def zone_multiplier(zone: str, d: date, slot: str, weather: str, cal_event: dict | None) -> float:
    kind = cal_event["kind"] if cal_event else None
    code = cal_event["code"] if cal_event else None
    if kind == "MOURNING":
        return 0.85
    z = zone if zone in ZONES else "TOURIST"
    is_weekend = d.weekday() >= 5
    is_fri_dinner = d.weekday() == 4 and slot == "DINNER"
    is_nonworking_holiday = kind == "HOLIDAY" and code not in ("VALENTINES", "ILAXIR_CERSENBE")
    is_evening_celebration = code in ("VALENTINES", "ILAXIR_CERSENBE", "WOMENS_DAY", "SOLIDARITY_NYE")
    is_payday = kind == "PAYDAY"
    m = 1.0
    if z == "TOURIST":
        if is_nonworking_holiday:
            m *= 1.24
        elif is_weekend:
            m *= 1.20 if d.weekday() == 5 else 1.15
        elif is_fri_dinner:
            m *= 1.12
        if is_evening_celebration and slot == "DINNER":
            m *= 1.12
        if is_payday and slot in ("LUNCH", "DINNER"):
            m *= 1.08
        if weather == "RAINY":
            m *= 0.92
    elif z == "BUSINESS":
        if is_nonworking_holiday and not is_evening_celebration:
            m *= 0.70
        elif is_weekend:
            m *= 0.72
        else:
            if slot == "LUNCH":
                m *= 1.18
            elif slot == "BREAKFAST":
                m *= 1.10
            if is_payday and slot in ("LUNCH", "DINNER"):
                m *= 1.12
        if is_evening_celebration and slot == "DINNER":
            m = max(m, 1.15)
    elif z == "MALL":
        if is_nonworking_holiday:
            m *= 1.30
        elif is_weekend:
            m *= 1.28 if d.weekday() == 5 else 1.24
        elif is_fri_dinner:
            m *= 1.14
        elif slot == "BREAKFAST":
            m *= 0.88
        if is_payday and slot in ("LUNCH", "DINNER"):
            m *= 1.12
        if weather == "RAINY" and slot in ("LUNCH", "DINNER"):
            m *= 1.08
    else:
        if is_nonworking_holiday or is_weekend:
            m *= 1.12
        else:
            if slot == "LUNCH":
                m *= 0.94
            elif slot == "DINNER":
                m *= 1.06
        if is_payday and slot == "DINNER":
            m *= 1.10
        if weather == "RAINY" and slot == "DINNER":
            m *= 1.04
    return round(min(1.65, max(0.55, m)), 3)
