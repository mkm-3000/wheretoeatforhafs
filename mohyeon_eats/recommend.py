"""회식 조건을 받아 추천 순위를 만듭니다."""

from __future__ import annotations

from . import assess, config


def rank(records: list[dict], people: int = 6, day: str = "금", start: str = "18:00",
         duration_min: int | None = None, budget: int | None = None, max_walk: int | None = None,
         include_alcohol_focused: bool = False, meat_first: bool = True,
         first_types: tuple[str, ...] | None = None, mode: str = "group", cafes: bool = False,
         holiday: str | None = None) -> list[dict]:
    """budget은 1인 예상 지출액(원). first_types(기본: 고깃집)에 든 종류 중 영업 중·영업 추정인 곳을 맨 위에 둡니다.
    meat_first=False 이고 first_types 를 주지 않으면 점수 순서로만 봐요."""
    if first_types is None:
        first_types = (config.BAB_FIRST_TYPES if mode == "bab" else config.DEFAULT_FIRST_TYPES) if meat_first else ()
    out = []
    for r in records:
        if not (r.get("map_id") or r.get("kakao_id")):  # 위치를 모르는 가게는 후보에서 빼요 (웹페이지와 같음)
            continue
        if (assess.food_type(r) == "cafe") != cafes:  # 식사 목록과 카페 목록을 따로 만들어요
            continue
        if r["alcohol"]["level"] == "focused" and not include_alcohol_focused:
            continue
        s = assess.score(r, people, day, start, duration_min, budget, mode=mode, holiday=holiday)
        if not s["eligible"]:
            continue
        if max_walk is not None and (r.get("walk_min") or 99) > max_walk:
            continue
        out.append({**s, "name": r["name"], "category": r.get("category"), "tel": r.get("tel"),
                    "walk_min": r.get("walk_min"), "est": assess.estimate_for(r, people, start),
                    "capacity": r["capacity"]["label"], "kakao_url": r.get("map_url") or r.get("kakao_url"),
                    "meat": assess.is_meat(r), "food_type": r.get("food_type", assess.food_type(r)),
                    "meat_priority": assess.meat_priority(r), "type_priority": assess.type_priority(r, first_types)})
    # '우선' 종류라도 영업시간이 확인돼 넉넉히 머물 수 있고 예산에 맞을 때만 맨 위로 올려요 (fit)
    # 묶음 안에서는 가까운 순서, 나머지는 점수(거리 비중이 가장 큼) 순서
    out.sort(key=lambda x: (-(x["type_priority"] and x["fit"]),
                            (x["walk_min"] or 99) if (x["type_priority"] and x["fit"]) else 0, -x["score"], x["walk_min"] or 99))
    return out


def checklist(people: int) -> list[str]:
    return [
        f"전화로 {people}명 자리와 예약 가능 여부를 확인하세요.",
        "가게 마감 시간과 쉬는 시간(브레이크타임), 주문 마감 시간을 다시 확인하세요.",
        "카드 결제나 영수증(지출 증빙)이 필요하면 미리 물어보세요.",
    ]
