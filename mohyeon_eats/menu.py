"""메뉴 가격으로 여럿이 갔을 때 1인 비용을 어림합니다.

카카오맵 대표 메뉴 몇 개만 보고 계산하므로 '추정'입니다. 계산 방법을 함께 돌려줘서
결과 화면에 근거를 보여 줄 수 있게 했습니다.
"""

from __future__ import annotations

# 회식 1인 비용 어림 (한국소비자원 참가격: 삼겹살 200g 외식 값이 서울 약 2만 1천 원, 식당 1인분은 150~180g이 흔해
# 여럿이 가면 인원보다 고기를 더 시켜요)
MEAT_GRAMS_PER_PERSON = 300
MEAT_EXTRA = 4500      # 공기밥·냉면·된장찌개 + 음료
SHARE_FACTOR = 1.2     # 고깃집이 아닌 곳: 1인 메뉴에 함께 나눠 먹는 사이드
OTHER_EXTRA = 2000     # 음료·공기밥

import math
import re
import statistics
from dataclasses import dataclass

SNACK_CATEGORIES = ("도넛", "디저트카페", "카페", "제과", "베이커리")
WESTERN_CATEGORIES = ("양식", "이탈리안", "스테이크", "파스타", "브런치", "레스토랑")
MEAT_CATEGORIES = ("육류", "고기", "갈비", "곱창", "막창", "양꼬치")
_GRAMS = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g)\b", re.I)


def servings(name: str, price: int) -> float:
    """메뉴 하나가 몇 명분인지 어림합니다. 이름의 단서를 먼저 보고, 없으면 가격으로 판단합니다."""
    n = name.replace(" ", "")
    if re.search(r"2인이상|1인|혼밥|혼자|도시락", n):
        return 1.0  # '2인 이상 주문' 메뉴는 표시 가격이 1인분 가격
    if "(대)" in n:
        return 3.5
    if "(중)" in n:
        return 2.5
    if "(소)" in n:
        return 1.5
    if re.search(r"\(\d{1,2}p\)", n, re.I):
        return 1.5  # 초밥 12p처럼 조각 수로 파는 메뉴
    m = re.search(r"(\d)~(\d)인분", n)
    if m:
        return (int(m[1]) + int(m[2])) / 2
    if re.search(r"2인|커플", n):
        return 2.0
    if price <= 15000:
        return 1.0
    if price <= 30000:
        return 2.5
    return 3.5


def meat_serving_price(item: "MenuItem") -> float | None:
    """고기 메뉴의 200g(1인분) 가격. 무게가 없으면 '1인분' 표시나 가격대로 판단합니다."""
    m = _GRAMS.search(item.name)
    if m:
        grams = float(m[1]) * (1000 if m[2].lower() == "kg" else 1)
        if grams >= 100:
            return item.price / (grams / 200)
    if re.search(r"1인분|\(1인\)", item.name):
        return float(item.price)
    if 8000 <= item.price <= 25000 and not re.search(r"정식|국|찌개|냉면|밥|전골|탕|점심|런치|불백|덮밥|라면|면", item.name):
        return float(item.price)
    return None


@dataclass
class MenuItem:
    name: str
    price: int


@dataclass
class Estimate:
    per_person: int | None
    method: str


def parse(text: str | None) -> list[MenuItem]:
    items = []
    for chunk in (text or "").split(";"):
        name, _, price = chunk.rpartition("=")
        price = price.strip().replace(",", "")
        if name and price.isdigit():
            items.append(MenuItem(name.strip(), int(price)))
    return items


def _round500(x: float) -> int:
    return int(math.ceil(x / 500.0) * 500)


def estimate_per_person(category: str, items: list[MenuItem], people: int = 6) -> Estimate:
    """1인 비용 어림. 인원이 적으면(2~3명) 여럿이 나눠 먹는 큰 메뉴(대 등)는 시키기 어려우니 빼고 계산해요."""
    if not items:
        return Estimate(None, "메뉴 가격 정보 없음")
    cat = category or ""
    note = ""
    # 고깃집은 무게(200g)·1인분 단위로 시키므로 인원이 적어도 그대로 계산해요
    if people <= 3 and not any(k in cat for k in MEAT_CATEGORIES):
        fit = [i for i in items if servings(i.name, i.price) <= people + 0.5]
        if fit and len(fit) < len(items):
            items, note = fit, f" ({people}명 기준: {people}명이 시키기 어려운 큰 메뉴는 빼고 계산)"
        elif not fit:
            small = min(items, key=lambda i: i.price)
            return Estimate(_round500(small.price / people + 1000),
                            f"{people}명이 가장 작은 메뉴('{small.name}')를 나눠 먹는 값 + 음료 1천 원으로 계산")

    if all(re.search(r"\(?100g\)?", i.name) for i in items):
        return Estimate(None, "무게 단위 판매라 1인 비용을 어림하지 않음")

    if any(k in cat for k in SNACK_CATEGORIES):
        small = [i.price for i in items if i.price <= 12000] or [min(i.price for i in items)]
        return Estimate(_round500(statistics.median(small)), "간식·디저트 메뉴 가격 중앙값" + note)

    if any(k in cat for k in WESTERN_CATEGORIES):
        # 양식은 파스타·스테이크가 1인 1메뉴이고, 2만 원이 넘는 화덕피자 같은 메뉴는 나눠 먹는 경우가 많아요
        mains = [i.price if i.price <= 20000 else i.price / 1.5 for i in items if i.price >= 8000 and not re.search(r"에이드|음료|콜라|사이드|추가", i.name)]
        if mains:
            return Estimate(_round500(statistics.median(mains) + 2000),
                            "양식 메인 메뉴 가격의 중앙값(2만 원 넘는 메뉴는 나눠 먹는 것으로 봄) + 음료 2천 원으로 계산" + note)

    if any(k in cat for k in MEAT_CATEGORIES):
        per = [p for p in (meat_serving_price(i) for i in items) if p]
        if per:
            base = min(per)
            return Estimate(_round500(base * MEAT_GRAMS_PER_PERSON / 200 + MEAT_EXTRA),
                            f"가장 싼 고기 200g 값 × {MEAT_GRAMS_PER_PERSON / 200:g}(1인 약 {MEAT_GRAMS_PER_PERSON}g) + 공기밥·냉면·찌개와 음료 {MEAT_EXTRA:,}원으로 계산" + note)
        return Estimate(None, "고기 1인분 가격을 찾지 못함")

    per_person = [i.price / servings(i.name, i.price) for i in items if i.price >= 2000]
    if not per_person:
        return Estimate(None, "1인 비용을 어림할 메뉴가 없음")
    return Estimate(_round500(statistics.median(per_person) * SHARE_FACTOR + OTHER_EXTRA),
                    f"메뉴를 1인분으로 나눈 가격의 중앙값 × {SHARE_FACTOR:g}(함께 시키는 사이드) + 음료·공기밥 {OTHER_EXTRA:,}원으로 계산" + note)


def price_band(per_person: int | None) -> str:
    if per_person is None:
        return "가격 정보 부족"
    if per_person <= 10000:
        return "1만 원 이하"
    if per_person <= 15000:
        return "1만~1만 5천 원"
    if per_person <= 20000:
        return "1만 5천~2만 원"
    return "2만 원 초과"
