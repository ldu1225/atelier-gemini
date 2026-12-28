"""Live Seoul Gangnam weather service (Open-Meteo with 15-minute TTL cache & graceful fallback)."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import httpx

logger = logging.getLogger("atelier.weather")

GANGNAM_LAT = 37.5172
GANGNAM_LON = 127.0473
OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={GANGNAM_LAT}&longitude={GANGNAM_LON}"
    "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
    "&timezone=Asia%2FSeoul&forecast_days=1"
)

_WMO_MAP: dict[int, tuple[str, str]] = {
    0: ("맑음", "sun"),
    1: ("대체로 맑음", "sun"),
    2: ("구름 조금", "cloud-sun"),
    3: ("흐림", "cloud"),
    45: ("안개", "cloud"),
    48: ("안개", "cloud"),
    51: ("이슬비", "rain"),
    53: ("이슬비", "rain"),
    55: ("이슬비", "rain"),
    56: ("진눈깨비", "rain"),
    57: ("진눈깨비", "rain"),
    61: ("약한 비", "rain"),
    63: ("비", "rain"),
    65: ("강한 비", "rain"),
    66: ("진눈깨비", "rain"),
    67: ("진눈깨비", "rain"),
    71: ("약한 눈", "snow"),
    73: ("눈", "snow"),
    75: ("함박눈", "snow"),
    77: ("눈날림", "snow"),
    80: ("소나기", "rain"),
    81: ("소나기", "rain"),
    82: ("강한 소나기", "rain"),
    85: ("눈소나기", "snow"),
    86: ("눈소나기", "snow"),
    95: ("뇌우", "rain"),
    96: ("우박 뇌우", "rain"),
    99: ("우박 뇌우", "rain"),
}

_cache_lock = threading.Lock()
_fetch_lock = threading.Lock()
_cache_data: dict[str, Any] | None = None
_cache_expires_at = 0.0
_CACHE_TTL_SEC = 900.0
_NEGATIVE_TTL_SEC = 60.0


def _styling_tip(temp_c: float, feels_c: float, icon: str, rain_prob: int) -> str:
    parts = []
    if feels_c <= 2:
        parts.append("영하·한파 추위: 캐시미어 이너, 울·캐시미어 코트, 머플러·부츠 보온 레이어링 추천")
    elif feels_c <= 10:
        parts.append("쌀쌀한 기온: 트위드·울 재킷, 트렌치코트, 니트와 실크 스카프 추천")
    elif feels_c <= 18:
        parts.append("선선한 환절기: 블레이저·가디건·얇은 코트 레이어링 추천")
    elif feels_c <= 24:
        parts.append("쾌적한 날씨: 실크 블라우스, 포플린 셔츠, 가벼운 아우터 추천")
    else:
        parts.append("더운 날씨: 통기성 좋은 리넨·실크·반팔과 선글라스·모자 추천")
    if icon in ("rain", "snow") or rain_prob >= 50:
        parts.append("강수 대비 방수 아우터와 가죽 손상이 적은 슈즈 권장")
    return " / ".join(parts)


def get_gangnam_weather() -> dict[str, Any]:
    global _cache_data, _cache_expires_at
    now = time.monotonic()
    with _cache_lock:
        if _cache_data is not None and now < _cache_expires_at:
            return dict(_cache_data)

    with _fetch_lock:
        now = time.monotonic()
        with _cache_lock:
            if _cache_data is not None and now < _cache_expires_at:
                return dict(_cache_data)
        try:
            with httpx.Client(timeout=5.0) as client:
                r = client.get(OPEN_METEO_URL)
                r.raise_for_status()
                raw = r.json()
            cur = raw.get("current") or {}
            daily = raw.get("daily") or {}
            temp_c = round(float(cur.get("temperature_2m", 0.0)), 1)
            feels_c = round(float(cur.get("apparent_temperature", temp_c)), 1)
            code = int(cur.get("weather_code", 0))
            wind_kmh = round(float(cur.get("wind_speed_10m", 0.0)), 1)
            humidity = int(round(float(cur.get("relative_humidity_2m", 50))))
            max_list = daily.get("temperature_2m_max") or [temp_c]
            min_list = daily.get("temperature_2m_min") or [temp_c]
            rain_list = daily.get("precipitation_probability_max") or [0]
            high_c = round(float(max_list[0]), 1)
            low_c = round(float(min_list[0]), 1)
            rain_prob = int(round(float(rain_list[0] or 0)))
            cond, icon = _WMO_MAP.get(code, ("맑음", "sun"))
            temp_int = int(round(temp_c))
            payload = {
                "location": "서울 강남",
                "temp_c": temp_c,
                "feels_like_c": feels_c,
                "high_c": high_c,
                "low_c": low_c,
                "humidity": humidity,
                "wind_kmh": wind_kmh,
                "rain_prob": rain_prob,
                "condition": cond,
                "icon": icon,
                "summary": f"서울 강남 {temp_int}°C · {cond}",
                "detail": f"체감 {int(round(feels_c))}°C · 최저 {int(round(low_c))}°C / 최고 {int(round(high_c))}°C · 강수확률 {rain_prob}%",
                "styling_tip": _styling_tip(temp_c, feels_c, icon, rain_prob),
                "source": "open-meteo",
            }
            with _cache_lock:
                _cache_data = payload
                _cache_expires_at = time.monotonic() + _CACHE_TTL_SEC
            return dict(payload)
        except Exception as exc:
            logger.warning("weather fetch failed: %s", str(exc)[:160])
            with _cache_lock:
                if _cache_data is not None:
                    _cache_expires_at = time.monotonic() + _NEGATIVE_TTL_SEC
                    return dict(_cache_data)
                fallback = {
                    "location": "서울 강남",
                    "temp_c": 1.0,
                    "feels_like_c": -2.0,
                    "high_c": 4.0,
                    "low_c": -4.0,
                    "humidity": 48,
                    "wind_kmh": 8.0,
                    "rain_prob": 10,
                    "condition": "맑음",
                    "icon": "sun",
                    "summary": "서울 강남 1°C · 맑음",
                    "detail": "체감 -2°C · 최저 -4°C / 최고 4°C",
                    "styling_tip": _styling_tip(1.0, -2.0, "sun", 10),
                    "source": "fallback",
                }
                _cache_data = fallback
                _cache_expires_at = time.monotonic() + _NEGATIVE_TTL_SEC
                return dict(fallback)
