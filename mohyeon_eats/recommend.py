"""회식 조건을 받아 추천 순위를 만듭니다."""

from __future__ import annotations

from . import assess, config


def rank(records: list[dict], payer: str = "students", people: int = 6, day: str = "금", start: str = "18:00",
         duration_min: int = 120, budget: int | None = None, max_walk: int | None = None,
         include_alcohol_focused: bool = False) -> list[dict]:
    out = []
    for r in records:
        if r["alcohol"]["level"] == "focused" and not include_alcohol_focused:
            continue
        s = assess.score(r, payer, people, day, start, duration_min, budget)
        if not s["eligible"]:
            continue
        if max_walk is not None and (r.get("walk_min") or 99) > max_walk:
            continue
        out.append({**s, "name": r["name"], "category": r.get("category"), "tel": r.get("tel"),
                    "walk_min": r.get("walk_min"), "est": r["estimate"]["per_person"],
                    "capacity": r["capacity"]["label"], "kakao_url": r.get("kakao_url")})
    out.sort(key=lambda x: (-x["score"], x["walk_min"] or 99))
    return out


def checklist(payer: str, people: int) -> list[str]:
    mode = config.PAYER_MODES[payer]
    items = [
        f"전화로 {people}명 자리와 예약 가능 여부를 확인하세요.",
        "가게 마감 시간과 쉬는 시간(브레이크타임), 주문 마감 시간을 다시 확인하세요.",
    ]
    if payer == "teacher":
        items.append("카드 결제와 영수증(지출 증빙) 발급이 되는지 미리 물어보세요.")
    if payer == "club":
        items.append("한 번에 결제하고 영수증을 받아 두면 회비 정산이 쉬워요.")
    items.append(mode.note)
    return items
