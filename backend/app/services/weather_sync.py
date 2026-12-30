from __future__ import annotations

import os
import time
from datetime import date, timedelta

import httpx

DEFAULT_COORDS = (40.3777, 49.8920)
CACHE_TTL_SEC = 6 * 3600

CITY_COORDS = {
    "baku": (40.3777, 49.8920),
    "baki": (40.3777, 49.8920),
    "ganja": (40.6828, 46.3606),
    "gence": (40.6828, 46.3606),
    "sumqayit": (40.5897, 49.6686),
    "sumgayit": (40.5897, 49.6686),
    "mingachevir": (40.7703, 47.0489),
    "mingecevir": (40.7703, 47.0489),
    "lankaran": (38.7543, 48.8506),
    "lenkeran": (38.7543, 48.8506),
    "sheki": (41.1919, 47.1706),
    "seki": (41.1919, 47.1706),
    "quba": (41.3611, 48.5134),
    "guba": (41.3611, 48.5134),
    "gabala": (40.9814, 47.8458),
    "qebele": (40.9814, 47.8458),
    "shusha": (39.7601, 46.7496),
    "susa": (39.7601, 46.7496),
    "nakhchivan": (39.2089, 45.4122),
    "naxcivan": (39.2089, 45.4122),
    "khankendi": (39.8153, 46.7519),
    "xankendi": (39.8153, 46.7519),
    "tbilisi": (41.7151, 44.8271),
    "almaty": (43.2389, 76.8897),
    "tashkent": (41.2995, 69.2401),
    "istanbul": (41.0082, 28.9784),
}

MONTHLY_NORMALS = {
    1: 8.2, 2: 8.6, 3: 11.4, 4: 16.5, 5: 22.8, 6: 27.6,
    7: 30.8, 8: 30.6, 9: 26.2, 10: 20.1, 11: 14.3, 12: 10.2,
}

_GEO_CACHE: dict[str, tuple[float, float]] = {}
_WX_CACHE: dict[tuple, tuple[float, dict[date, dict], str]] = {}


def _norm_city(city: str) -> str:
    rep = str.maketrans("əğıöüşçƏĞIİÖÜŞÇ", "egiouscegiiousc")
    return city.strip().lower().translate(rep)


def resolve_coords(city: str | None, lat: float | None, lon: float | None) -> tuple[float, float]:
    if lat is not None and lon is not None:
        return round(float(lat), 5), round(float(lon), 5)
    if not city or not city.strip():
        return DEFAULT_COORDS
    key = _norm_city(city)
    if key in CITY_COORDS:
        return CITY_COORDS[key]
    if key in _GEO_CACHE:
        return _GEO_CACHE[key]
    if os.getenv("KC_OFFLINE_WEATHER") == "1":
        return DEFAULT_COORDS
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city.strip(), "count": 1})
            if r.status_code == 200:
                results = r.json().get("results") or []
                if results:
                    coords = (round(float(results[0]["latitude"]), 5), round(float(results[0]["longitude"]), 5))
                    _GEO_CACHE[key] = coords
                    return coords
    except Exception:
        pass
    return DEFAULT_COORDS


def _wmo_to_weather(code: int, precip_mm: float) -> str:
    if precip_mm >= 1.5 or code >= 51:
        return "RAINY"
    if code in (2, 3, 45, 48):
        return "CLOUDY"
    return "SUNNY"


def _seasonal_fallback(start: date, days: int) -> dict[date, dict]:
    pattern = ("CLOUDY", "SUNNY", "SUNNY", "CLOUDY", "RAINY", "SUNNY", "CLOUDY")
    out: dict[date, dict] = {}
    for k in range(days):
        d = start + timedelta(days=k)
        base_t = MONTHLY_NORMALS.get(d.month, 15.0)
        w = pattern[(d.toordinal()) % len(pattern)]
        temp = round(base_t + (1.4 if w == "SUNNY" else -1.6 if w == "RAINY" else 0.0), 1)
        precip = 3.2 if w == "RAINY" else 0.0
        out[d] = {"weather": w, "temp_max_c": temp, "precip_mm": precip}
    return out


def fetch_daily_weather(lat: float, lon: float, start: date, days: int) -> tuple[dict[date, dict], str]:
    key = (round(lat, 2), round(lon, 2), start, days)
    now = time.monotonic()
    hit = _WX_CACHE.get(key)
    if hit and (now - hit[0]) < CACHE_TTL_SEC:
        return hit[1], hit[2]
    if os.getenv("KC_OFFLINE_WEATHER") == "1":
        fb = _seasonal_fallback(start, days)
        _WX_CACHE[key] = (now, fb, "seasonal-fallback")
        return fb, "seasonal-fallback"
    end = start + timedelta(days=days - 1)
    today = date.today()
    if end < today - timedelta(days=5):
        url = "https://archive-api.open-meteo.com/v1/archive"
    else:
        url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": "weather_code,temperature_2m_max,precipitation_sum",
        "timezone": "auto",
    }
    try:
        with httpx.Client(timeout=3.5) as client:
            res = client.get(url, params=params)
            res.raise_for_status()
            daily = res.json().get("daily") or {}
            times = daily.get("time") or []
            codes = daily.get("weather_code") or []
            temps = daily.get("temperature_2m_max") or []
            precs = daily.get("precipitation_sum") or []
            out: dict[date, dict] = {}
            for i, ds in enumerate(times):
                d = date.fromisoformat(ds)
                code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
                precip = round(float(precs[i]), 2) if i < len(precs) and precs[i] is not None else 0.0
                temp = round(float(temps[i]), 1) if i < len(temps) and temps[i] is not None else MONTHLY_NORMALS.get(d.month, 15.0)
                out[d] = {"weather": _wmo_to_weather(code, precip), "temp_max_c": temp, "precip_mm": precip}
            if len(out) >= days:
                _WX_CACHE[key] = (now, out, "open-meteo")
                return out, "open-meteo"
            fb = _seasonal_fallback(start, days)
            fb.update(out)
            _WX_CACHE[key] = (now, fb, "open-meteo")
            return fb, "open-meteo"
    except Exception:
        fb = _seasonal_fallback(start, days)
        _WX_CACHE[key] = (now, fb, "seasonal-fallback")
        return fb, "seasonal-fallback"
