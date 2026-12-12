"""카카오 로컬 API (공식, REST 키 필요)로 학교 주변 음식점을 찾고, 기존 가게가 지도에 남아 있는지 확인합니다.

API 문서: https://developers.kakao.com/docs/latest/ko/local/dev-guide
키는 환경 변수 KAKAO_REST_API_KEY 로 넘깁니다. 코드에 키를 적지 마세요.
"""

from __future__ import annotations

import math
from typing import Callable

from .. import config
from .http import get_json

BASE = "https://dapi.kakao.com/v2/local/search"
FOOD = "FD6"  # 음식점
CAFE = "CE7"  # 카페

Fetcher = Callable[..., dict]


def _headers(key: str) -> dict:
    return {"Authorization": f"KakaoAK {key}"}


def category_search(key: str, lat: float, lon: float, radius: int, code: str = FOOD,
                    fetch: Fetcher = get_json) -> list[dict]:
    """한 지점 주변 업종 검색. 카카오는 한 검색에 최대 45곳(15개×3쪽)까지만 줍니다."""
    docs, page = [], 1
    while page <= 3:
        data = fetch(f"{BASE}/category.json", {"category_group_code": code, "x": lon, "y": lat,
                                               "radius": radius, "sort": "distance", "page": page, "size": 15},
                     _headers(key))
        docs += data.get("documents", [])
        if data.get("meta", {}).get("is_end", True):
            break
        page += 1
    return docs


def grid_points(lat: float, lon: float, radius_m: int, step_m: int) -> list[tuple[float, float]]:
    """45곳 제한을 피하려고 반경 안을 격자로 나눠 여러 번 검색합니다."""
    pts = []
    n = math.ceil(radius_m / step_m)
    dlat = step_m / 111_320
    dlon = step_m / (111_320 * math.cos(math.radians(lat)))
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            if (i * step_m) ** 2 + (j * step_m) ** 2 <= radius_m ** 2:
                pts.append((lat + i * dlat, lon + j * dlon))
    return pts


def discover(key: str, radius_m: int = 1500, step_m: int = 400, codes=(FOOD,),
             fetch: Fetcher = get_json) -> dict[str, dict]:
    """학교 반경 안의 음식점을 모두 모읍니다. {카카오 id: 장소}"""
    found: dict[str, dict] = {}
    for lat, lon in grid_points(config.SCHOOL_LAT, config.SCHOOL_LON, radius_m, step_m):
        for code in codes:
            for d in category_search(key, lat, lon, step_m, code, fetch):
                found.setdefault(d["id"], {
                    "kakao_id": d["id"], "name": d["place_name"], "category": d.get("category_name"),
                    "address": d.get("road_address_name") or d.get("address_name"), "tel": d.get("phone"),
                    "lat": float(d["y"]), "lon": float(d["x"]), "kakao_url": d.get("place_url"),
                })
    return found


def _queries(name: str) -> list[str]:
    """'족발예찬 용인모현점' → ['족발예찬 용인모현점', '족발예찬', '족발예찬 모현'] 처럼 여러 이름으로 찾아봅니다."""
    parts = name.split()
    base = " ".join(p for p in parts if not p.endswith("점")) or parts[0]
    out = []
    for q in (name, base, f"{parts[0]} 모현"):
        if q and q not in out:
            out.append(q)
    return out


def still_listed(key: str, kakao_id: str, name: str, fetch: Fetcher = get_json) -> bool:
    """가게 이름(여러 형태)으로 학교 주변을 검색해 같은 id가 아직 지도에 있는지 확인합니다.
    한 번이라도 같은 id가 나오면 남아 있는 것으로 봐요."""
    for q in _queries(name):
        for page in (1, 2, 3):
            data = fetch(f"{BASE}/keyword.json", {"query": q, "x": config.SCHOOL_LON, "y": config.SCHOOL_LAT,
                                                  "radius": 5000, "sort": "distance", "page": page, "size": 15},
                         _headers(key))
            if any(d.get("id") == kakao_id for d in data.get("documents", [])):
                return True
            if data.get("meta", {}).get("is_end", True):
                break
    return False
