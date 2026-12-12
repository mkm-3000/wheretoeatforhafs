"""네이버 지역 검색 API(공식, NAVER API HUB)로 카카오맵에 없는 가게의 위치를 찾습니다.

API 문서: https://api.ncloud-docs.com/docs/naver-api-hub-search-local
환경 변수 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET (블로그 검색과 같은 키)를 씁니다.
"""

from __future__ import annotations

import re
from typing import Callable

from .http import get_json

URL = "https://naverapihub.apigw.ntruss.com/search/v1/local"
TAG = re.compile(r"<[^>]+>")


def search(client_id: str, secret: str, query: str, fetch: Callable[..., dict] = get_json) -> list[dict]:
    data = fetch(URL, {"query": query, "display": 5},
                 {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": secret})
    return data.get("items", [])


def _coord(v) -> float | None:
    """mapx·mapy 는 위경도에 1천만을 곱한 정수예요 (예: 1272518266 → 127.2518266)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f / 1e7 if f > 1000 else f


def pick(items: list[dict], name: str, area: str = "모현") -> dict | None:
    """이름이 맞고 주소가 동네(모현)인 첫 결과를 고릅니다."""
    key = re.sub(r"\s+", "", name.split(" ")[0])
    for it in items:
        title = TAG.sub("", it.get("title", ""))
        addr = it.get("roadAddress") or it.get("address") or ""
        if key in re.sub(r"\s+", "", title) and area in (addr + (it.get("address") or "")):
            lat, lon = _coord(it.get("mapy")), _coord(it.get("mapx"))
            if lat is None or lon is None:
                continue
            return {"name": title, "address": addr.replace("경기도 ", "경기 "), "lat": lat, "lon": lon,
                    "category": (it.get("category") or "").split(">")[-1] or None,
                    "tel": it.get("telephone") or None, "link": it.get("link") or None}
    return None
