"""회식 조건을 받아 추천 순위를 만듭니다."""

from __future__ import annotations

from . import assess


def rank(records: list[dict], people: int = 6, day: str = "금", start: str = "18:00",
         duration_min: int = 120, budget: int | None = None, max_walk: int | None = None,
         include_alcohol_focused: bool = False, meat_first: bool = True) -> list[dict]:
    """budget은 1인 예상 지출액(원). meat_first면 조건에 맞는 고깃집(영업 중·영업 추정)을 맨 위에 둡니다."""
    out = []
    for r in records:
        if not (r.get("map_id") or r.get("kakao_id")):  # 위치를 모르는 가게는 후보에서 빼요 (웹페이지와 같음)
            continue
        if r["alcohol"]["level"] == "focused" and not include_alcohol_focused:
            continue
        s = assess.score(r, people, day, start, duration_min, budget)
        if not s["eligible"]:
            continue
        if max_walk is not None and (r.get("walk_min") or 99) > max_walk:
            continue
        out.append({**s, "name": r["name"], "category": r.get("category"), "tel": r.get("tel"),
                    "walk_min": r.get("walk_min"), "est": r["estimate"]["per_person"],
                    "capacity": r["capacity"]["label"], "kakao_url": r.get("map_url") or r.get("kakao_url"),
                    "meat": assess.is_meat(r), "meat_priority": assess.meat_priority(r)})
    out.sort(key=lambda x: (-(meat_first and x["meat_priority"]), -x["score"], x["walk_min"] or 99))
    return out


def checklist(people: int) -> list[str]:
    return [
        f"전화로 {people}명 자리와 예약 가능 여부를 확인하세요.",
        "가게 마감 시간과 쉬는 시간(브레이크타임), 주문 마감 시간을 다시 확인하세요.",
        "카드 결제나 영수증(지출 증빙)이 필요하면 미리 물어보세요.",
    ]
