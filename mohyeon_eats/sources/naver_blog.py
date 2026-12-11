"""네이버 검색 API(블로그, 공식)로 가게의 최근 방문 후기 흐름을 확인합니다.

후기 본문은 저장하지 않고 날짜, 글 수, '폐업·휴업' 같은 말이 몇 번 나왔는지만 셉니다.
API 문서: https://developers.naver.com/docs/serviceapi/search/blog/blog.md
환경 변수 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET 를 씁니다.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Callable

from .http import get_json

URL = "https://openapi.naver.com/v1/search/blog.json"
CLOSED = re.compile(r"폐업|휴업|문을? 닫|영업 종료|없어졌")
GROUP = re.compile(r"단체|회식|모임|동아리|여럿이")
TAG = re.compile(r"<[^>]+>")


def search(client_id: str, secret: str, query: str, display: int = 100,
           fetch: Callable[..., dict] = get_json) -> list[dict]:
    data = fetch(URL, {"query": query, "display": display, "sort": "date"},
                 {"X-Naver-Client-Id": client_id, "X-Naver-Client-Secret": secret})
    return data.get("items", [])


def activity(items: list[dict], name: str, as_of: date) -> dict:
    """가게 이름이 제목·요약에 들어간 글만 세어 최근 활동을 요약합니다."""
    key = re.sub(r"\s+", "", name.split(" ")[0])
    rel = []
    for it in items:
        text = TAG.sub("", it.get("title", "") + " " + it.get("description", ""))
        if key in re.sub(r"\s+", "", text):
            rel.append((it.get("postdate", ""), text, it.get("link")))
    dates = sorted(d for d, _, _ in rel if len(d) == 8)
    latest = f"{dates[-1][:4]}-{dates[-1][4:6]}-{dates[-1][6:]}" if dates else None
    recent = sum(1 for d in dates if int(d[:4]) * 12 + int(d[4:6]) >= as_of.year * 12 + as_of.month - 12)
    return {
        "posts_found": len(rel),
        "posts_last_12m": recent,
        "latest_post": latest,
        "latest_link": max(rel, key=lambda x: x[0])[2] if rel else None,
        "closed_mentions": sum(1 for _, t, _ in rel if CLOSED.search(t)),
        "group_mentions": sum(1 for _, t, _ in rel if GROUP.search(t)),
    }
