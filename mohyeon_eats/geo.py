"""거리 계산."""

import math

from . import config


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """두 좌표 사이 직선거리(미터)."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(h)))


def from_school_m(lat: float, lon: float) -> int:
    return haversine_m(config.SCHOOL_LAT, config.SCHOOL_LON, lat, lon)


def walk_minutes(straight_m: int) -> int:
    """직선거리로 걷는 시간을 어림합니다. 실제 길은 지도 앱으로 확인해야 해요."""
    return max(1, round(straight_m * config.WALK_DETOUR / config.WALK_M_PER_MIN))
