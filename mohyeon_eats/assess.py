"""가게 한 곳을 동아리 회식 관점에서 판단합니다.

판단마다 근거(evidence)를 함께 남겨서, 화면에서 '왜 이렇게 봤는지'를 보여 줍니다.
"""

from __future__ import annotations

import re
from datetime import date

from . import config, hours, menu


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    y, m, d = (int(x) for x in s.split("-"))
    return date(y, m, d)


def status(rec: dict, as_of: date) -> dict:
    """영업 상태 판단: active / likely / check / missing / street."""
    src = rec.get("match")
    if src == "street_vendor":
        return {"code": "street", "label": "노점 (지도 미등록)",
                "evidence": ["가이드에 적힌 노점 트럭이라 지도에 없어요. 운영 요일은 가이드 기준이에요."]}
    if src == "not_found":
        return {"code": "missing", "label": "지도에서 찾을 수 없음 · 폐업·이전 의심",
                "evidence": [f"{as_of.isoformat()}에 카카오맵에서 이름과 '모현', 비슷한 업종으로 다시 검색했지만 없었어요.",
                             "간판을 바꿨거나 이전했을 수도 있으니 확정하려면 공식 인허가 자료(refresh 단계)나 현장 확인이 필요해요."]}

    ev = []
    last = max(filter(None, [_parse_date(rec.get("last_review")), _parse_date(rec.get("last_blog"))]), default=None)
    sched = hours.parse(rec.get("hours"))
    if last:
        months = _months_between(last, as_of)
        ev.append(f"가장 최근 후기·블로그 글: {last.isoformat()} (약 {months}개월 전)")
    else:
        months = None
        ev.append("최근 후기·블로그 글을 찾지 못했어요.")
    if sched.registered:
        ev.append("카카오맵에 영업시간이 등록돼 있어요.")
    else:
        ev.append("카카오맵에 영업시간이 등록돼 있지 않아요.")

    if months is not None and months <= 12 and sched.registered:
        code, label = "active", "영업 중으로 보임"
    elif months is not None and months <= 24:
        code, label = "likely", "영업 추정 · 최근 활동 적음"
    else:
        code, label = "check", "영업 여부 확인 필요"
    if not sched.registered and code == "active":
        code, label = "likely", "영업 추정 · 영업시간 미등록"
    closed = (rec.get("mentions") or {}).get("closed") or 0
    if closed:
        ev.append(f"보이는 후기·블로그 글 {closed}건에 '폐업·휴업·문 닫음' 같은 말이 있어요.")
        if closed == 1 and months is not None and months <= 3:
            # 한 건뿐이고 최근 3개월 안에도 새 글이 있으면 '명절 휴업' 같은 일시적인 휴무 이야기로 봐요
            ev.append("한 건뿐이고 최근 3개월 안에도 새 글이 있어 일시적인 휴무 이야기로 보고 상태를 바꾸지 않았어요.")
        else:
            code, label = "check", "영업 여부 확인 필요"
    return {"code": code, "label": label, "evidence": ev}


def capacity(rec: dict, people: int = 6) -> dict:
    """매장이 너무 좁지 않은지. 동아리 회식은 나누어 앉아도 되므로 '좁다'는 근거가 있을 때만 감점해요.

    confirmed: 넓다는 근거가 뚜렷함 / likely: 넓은 편으로 보임 / unknown: 좁다는 말 없음(보통으로 봄)
    caution: 좁다는 후기가 더 많음 / unlikely: 배달 위주로 보여 매장에서 먹기 어려움
    """
    fac = rec.get("facilities") or []
    summary = rec.get("blog_summary") or {}
    m = rec.get("mentions") or {}
    nb = rec.get("naver_blog") or {}
    ev = []
    level = "unknown"
    if "단체석" in fac or "프라이빗룸" in fac:
        ev.append("카카오맵 매장 정보에 " + "·".join(f"'{x}'" for x in fac if x in ("단체석", "프라이빗룸")) + "이 있어요.")
        level = "confirmed"
    purpose = " ".join(summary.get("방문 목적", []))
    if "단체" in purpose:
        ev.append(f"블로그 리뷰 요약의 방문 목적에 '{purpose}'가 있어요.")
        level = "confirmed"
    if level != "confirmed":
        group = m.get("group", 0) + (nb.get("group_mentions") or 0)
        if group >= 2 or m.get("spacious", 0) >= 1:
            ev.append(f"후기·블로그에 단체·회식·모임 언급 {group}회, 넓다는 언급 {m.get('spacious', 0)}회가 있어요.")
            level = "likely"
    com = rec.get("community") or {}
    if com.get("group_ok"):
        ev.append(f"승인된 후기 {com['group_ok']}건: 여럿이 가서 자리가 괜찮았대요.")
        level = "confirmed"
    cramped = m.get("cramped", 0) + (nb.get("cramped_posts") or 0)
    if com.get("seating_bad") and com.get("seating_bad", 0) > com.get("group_ok", 0):
        ev.append(f"승인된 후기 {com['seating_bad']}건: 자리가 좁았대요.")
        level = "caution"
    elif cramped > m.get("spacious", 0) + (1 if level in ("confirmed", "likely") else 0):
        ev.append(f"후기·블로그에 '좁다·협소·자리 없음' 같은 말이 {cramped}회 나와요.")
        level = "caution"
    if rec.get("delivery_suspect"):
        ev.append("방문 후기 없이 배달앱 정보만 보여서 배달 위주 가게일 수 있어요.")
        level = "unlikely"
    labels = {
        "confirmed": "매장 넓은 편",
        "likely": "매장 넓은 편으로 보임",
        "unknown": "좁다는 말 없음",
        "caution": "매장이 좁을 수 있음",
        "unlikely": "배달 위주로 보임",
    }
    if not ev:
        ev.append("좁다는 후기가 없어요. 나누어 앉아도 되니 큰 문제는 없어 보여요. 인원이 많으면 미리 전화해 보세요.")
    return {"level": level, "label": labels[level], "evidence": ev}


def alcohol(rec: dict) -> dict:
    """술 관련 판단: focused(술집) / common(술 손님 많을 수 있음) / low."""
    cat = (rec.get("category") or "") + " " + (rec.get("kakao_group") or "")
    summary = rec.get("blog_summary") or {}
    m = rec.get("mentions") or {}
    ev = []
    if any(k in cat for k in config.ALCOHOL_FOCUSED_CATEGORIES):
        ev.append(f"카카오맵 업종이 '{rec.get('category')}'(술집)이에요.")
        return {"level": "focused", "label": "술집 · 고등학생 회식엔 부적합", "evidence": ev}
    purpose = " ".join(summary.get("방문 목적", []))
    if "술자리" in purpose or "2차" in purpose:
        ev.append("블로그 리뷰 요약의 방문 목적에 '술자리'나 '2차'가 있어요.")
    if m.get("alcohol", 0) >= 3:
        ev.append(f"보이는 후기에 술 관련 말이 {m['alcohol']}회 나와요.")
    if any(k in cat for k in config.ALCOHOL_COMMON_CATEGORIES):
        ev.append("저녁에 술 손님이 흔한 업종이에요.")
    drinking = (rec.get("community") or {}).get("drinking", 0)
    if drinking >= 2:
        ev.append(f"승인된 후기 {drinking}건: 저녁에 술손님이 많았대요.")
    if ev:
        return {"level": "common", "label": "저녁엔 술 손님이 많을 수 있음", "evidence": ev}
    return {"level": "low", "label": "식사 위주", "evidence": ["술 위주라는 단서가 없어요."]}


def enrich(rec: dict, as_of: date, people: int = 6) -> dict:
    """원자료 한 건에 판단 결과를 붙입니다."""
    out = dict(rec)
    out["status"] = status(rec, as_of)
    if rec.get("match") in ("not_found", "street_vendor"):
        out["capacity"] = {"level": "unknown", "label": "정보 없음", "evidence": []}
        out["alcohol"] = {"level": "low", "label": "정보 없음", "evidence": []}
        out["estimate"] = {"per_person": None, "method": "정보 없음", "band": "가격 정보 부족"}
        return out
    out["capacity"] = capacity(rec, people)
    out["alcohol"] = alcohol(rec)
    items = menu.parse(rec.get("menu"))
    est = menu.estimate_per_person(rec.get("category") or "", items, people)
    com = rec.get("community") or {}
    if com.get("cost_n", 0) >= 2:
        est = menu.Estimate(com["cost_median"], f"승인된 후기 {com['cost_n']}건의 실제 1인 비용 중앙값 (메뉴로 어림한 값: {est.per_person:,}원)" if est.per_person else f"승인된 후기 {com['cost_n']}건의 실제 1인 비용 중앙값")
    out["estimate"] = {"per_person": est.per_person, "method": est.method, "band": menu.price_band(est.per_person)}
    # 2~3명일 때의 1인 비용 (큰 메뉴를 빼고 계산). 후기의 실제 비용이 있으면 그 값을 그대로 써요.
    out["estimate_by"] = {}
    lunch = [i for i in items if re.search(r"점심|런치|lunch", i.name, re.I)]
    if lunch and com.get("cost_n", 0) < 2:  # 점심 메뉴가 따로 있으면 점심(15시 전 시작) 1인 비용으로 써요
        cheap = min(lunch, key=lambda i: i.price)
        out["estimate_by"]["lunch"] = {"per_person": menu._round500(cheap.price + 1000),
                                       "method": f"점심 메뉴 '{cheap.name}' {cheap.price:,}원 + 음료 1천 원"}
    for n in config.SMALL_PARTY_SIZES:
        e = est if com.get("cost_n", 0) >= 2 else menu.estimate_per_person(rec.get("category") or "", items, n)
        if e.per_person is not None and e.per_person != est.per_person:
            out["estimate_by"][str(n)] = {"per_person": e.per_person, "method": e.method}
    out.update(rate(out))
    sched = hours.parse(rec.get("hours"))
    out["closed_days"] = "".join(sched.closed_days())
    out["weekday_close"] = hours.fmt(sched.weekday_close()) if sched.weekday_close() is not None else None
    return out


def _blog_signal(nb: dict) -> tuple[float, int] | None:
    """블로그 글의 (글 하나당 평균 평가 -2~+2, 평가가 담긴 글 수). 예전 자료는 좋은 말 +1, 아쉬운 말 -1 로 봐요."""
    if "polarity_posts" in nb:
        n, s = nb.get("polarity_posts") or 0, nb.get("polarity_sum") or 0
    else:
        pos, neg = nb.get("positive_posts") or 0, nb.get("negative_posts") or 0
        n, s = pos + neg, pos - neg
    return (s / n, n) if n else None


def blog_stats(records: list[dict]) -> dict:
    """모든 가게의 블로그 평가 분포(평균·표준편차). 상대 평가의 기준이 돼요."""
    import statistics
    sigs = [s for s in (_blog_signal(r.get("naver_blog") or {}) for r in records) if s and s[1] >= config.RATING_BLOG_MIN_POSTS]
    if len(sigs) < 5:
        return {}
    raw_mean = statistics.mean(a for a, _ in sigs)
    k = config.RATING_BLOG_SHRINK
    vals = [(a * n + raw_mean * k) / (n + k) for a, n in sigs]  # 글 수만큼 믿음을 준 값들의 분포
    # 표준편차가 너무 작으면(거의 모두 칭찬) 아쉬운 글 한두 개로 별점이 크게 떨어지므로 아래 한계를 둬요
    new = any("polarity_posts" in (r.get("naver_blog") or {}) for r in records)
    floor = config.RATING_BLOG_SD_FLOOR if new else config.RATING_BLOG_SD_FLOOR / 2  # 예전 자료는 -1~+1 척도
    return {"mean": raw_mean, "sd": max(statistics.pstdev(vals), floor), "n": len(vals)}


def blog_star(nb: dict, stats: dict | None) -> tuple[float, int] | None:
    """블로그 평가를 다른 가게와 비교해 별점으로 바꿔요. 글이 적으면 전체 평균 쪽으로 끌어당겨요."""
    sig = _blog_signal(nb or {})
    if not sig or sig[1] < config.RATING_BLOG_MIN_POSTS:
        return None
    avg, n = sig
    if not stats:  # 비교할 가게가 부족하면 -2~+2 를 1~5점에 그대로 대응
        return max(1.0, min(5.0, 3 + avg)), n
    k = config.RATING_BLOG_SHRINK
    shrunk = (avg * n + stats["mean"] * k) / (n + k)
    z = (shrunk - stats["mean"]) / stats["sd"]
    return max(2.5, min(5.0, config.RATING_BLOG_CENTER + config.RATING_BLOG_SPREAD * z)), n


def rate(rec: dict, stats: dict | None = None) -> dict:
    """별점을 다시 매깁니다 (카카오맵 별점은 쓰지 않아요).

    근거 세 가지를 가중 평균하고, 근거가 적을수록 기준 별점(config.RATING_PRIOR) 쪽으로 끌어당겨요.
    - 네이버 플레이스 별점: 사람이 직접 확인해 data/naver_place.csv 에 적은 값. 참여 수만큼 반영
    - 네이버 블로그 후기: 글마다 -2~+2 로 매긴 평가의 평균을 다른 가게와 비교해 별점으로 바꾼 값(상대 평가).
      글 1개를 후기 0.5건으로 반영(협찬 글 제외). stats 는 blog_stats() 결과
    - 이 사이트에 승인된 후기 별점: 1건을 1건으로 반영
    """
    parts, sources = [], []
    place = rec.get("naver_place") or {}
    if place.get("star") and place.get("count"):
        w = min(int(place["count"]), config.RATING_PLACE_MAX)
        parts.append((float(place["star"]), w))
        sources.append(f"네이버 플레이스 ★{float(place['star']):.2f} ({int(place['count'])}명, {place.get('checked') or '확인일 미상'} 확인)")
    nb = rec.get("naver_blog") or {}
    bs = blog_star(nb, stats)
    if bs:
        star, n = bs
        parts.append((star, min(n, config.RATING_BLOG_MAX) * config.RATING_BLOG_WEIGHT))
        pos, neg = nb.get("positive_posts") or 0, nb.get("negative_posts") or 0
        rel = "다른 가게와 비교한 상대값" if stats else "절대값"
        sources.append(f"네이버 블로그 후기 평가가 담긴 글 {n}개 (칭찬 {pos} · 아쉬움 {neg}) → ★{star:.1f} ({rel}, 협찬 글 제외)")
    com = rec.get("community") or {}
    if com.get("rating_n"):
        parts.append((com["rating_avg"], com["rating_n"]))
        sources.append(f"이 사이트 승인 후기 ★{com['rating_avg']} ({com['rating_n']}건)")
    weight = sum(w for _, w in parts)
    if weight < config.RATING_MIN_EVIDENCE:
        return {"rating_combined": None, "rating_count_combined": 0, "rating_sources": sources}
    k = config.RATING_PRIOR_WEIGHT
    value = (config.RATING_PRIOR * k + sum(v * w for v, w in parts)) / (k + weight)
    return {"rating_combined": round(value, 1), "rating_count_combined": round(weight, 1), "rating_sources": sources}


def is_meat(rec: dict) -> bool:
    """소고기·돼지고기를 구워 먹는 고깃집인지.

    카카오맵 업종이 육류·고기·갈비이거나 가이드 분류가 '고깃집'인 곳 중에서, 해물·생선·회, 닭·오리, 곱창·막창, 육회
    가게는 빼요. 업종이 '갈비'뿐이면(갈비탕집일 수 있어) 메뉴에 구이 단서가 있을 때만 고깃집으로 봐요.
    """
    cat = rec.get("category") or ""
    section = (rec.get("guide") or {}).get("section") or ""
    if any(k in cat or k in (rec.get("name") or "") for k in config.MEAT_EXCLUDE):
        return False
    if section in config.MEAT_GUIDE_SECTIONS or any(k in cat for k in ("육류", "고기")):
        return True
    if "갈비" in cat:
        menu_s = rec.get("menu") or ""
        return not menu_s or any(k in menu_s for k in config.MEAT_GRILL_MENU)
    return False


def food_type(rec: dict) -> str | None:
    """종류: cafe(카페·디저트) / meat(소·돼지고기 구이) / chicken(치킨) / tteok(떡볶이) / western(양식) / None."""
    cat, name, menu_s = rec.get("category") or "", rec.get("name") or "", rec.get("menu") or ""
    if any(k in cat for k in config.CAFE_CATEGORIES) and "만화" not in cat and "애견" not in cat:
        return "cafe"
    if rec.get("meat", None) if "meat" in rec else is_meat(rec):
        return "meat"
    if any(k in cat for k in config.WESTERN_CATEGORIES):
        return "western"
    if any(k in cat for k in config.CHICKEN_CATEGORIES) or "치킨" in name:
        return "chicken"
    if any(k in cat for k in config.TTEOK_CATEGORIES) or "떡볶이" in name or ("분식" in cat and "떡볶이" in menu_s):
        return "tteok"
    return None


def mood(rec: dict) -> list[str]:
    """분위기를 말해 주는 단서들 (블로그 리뷰 요약의 분위기·방문 목적, 후기 키워드 '분위기')."""
    summary = rec.get("blog_summary") or {}
    words = [w for w in summary.get("분위기", []) + summary.get("방문 목적", []) if any(k in w for k in config.MOOD_WORDS)]
    if (rec.get("review_keywords") or {}).get("분위기", 0) >= 3:
        words.append(f"후기 키워드 '분위기' {rec['review_keywords']['분위기']}회")
    return words


def type_priority(rec: dict, types=config.DEFAULT_FIRST_TYPES) -> bool:
    """'먼저 볼 종류'에서 맨 위 묶음에 올릴지 (고른 종류이면서 영업 중이거나 영업 추정). 'mood'는 분위기 단서가 있는 곳."""
    if rec["status"]["code"] not in config.MEAT_PRIORITY_STATUS:
        return False
    ft = rec.get("food_type", food_type(rec))
    has_mood = bool(rec.get("mood", mood(rec)))
    return ft in (types or ()) or ("mood" in (types or ()) and has_mood)


def meat_priority(rec: dict) -> bool:
    """고깃집이면서 영업 중이거나 영업 추정 (type_priority 의 고깃집 경우)."""
    return type_priority(rec, ("meat",))


def solo_meal(rec: dict) -> bool:
    """혼자 한 그릇 먹는 식사 위주 업종인지 (우동·칼국수·국밥·패스트푸드 등). 떡볶이 분식은 나눠 먹으니 빼요."""
    cat = rec.get("category") or ""
    if rec.get("food_type", food_type(rec)) in ("meat", "chicken", "tteok", "western", "cafe"):
        return False
    return any(k in cat for k in config.SOLO_MEAL_CATEGORIES) or cat == "분식"


def caution_capacity(people: int) -> float:
    """좁다는 후기가 많은 곳의 자리 점수: 6명 이하는 나누어 앉으면 되니 가볍게, 많을수록 크게 깎아요."""
    return 0.6 if people <= 6 else 0.3 if people <= 11 else 0.1


def _dur(m: int) -> str:
    """분을 '1시간 30분' 꼴로."""
    h, mm = divmod(int(m), 60)
    return (f"{h}시간" if h else "") + (" " if h and mm else "") + (f"{mm}분" if mm or not h else "")


def estimate_for(rec: dict, people: int, start: str | None = None) -> int | None:
    """인원·시간에 맞는 1인 비용: 15시 전에 시작하면 점심 메뉴 값, 2~3명이면 큰 메뉴를 뺀 값, 아니면 기본값."""
    by = rec.get("estimate_by") or {}
    if start and start < "15:00" and by.get("lunch"):
        return by["lunch"]["per_person"]
    alt = by.get(str(people))
    return alt["per_person"] if alt else rec["estimate"]["per_person"]


def score(rec: dict, people: int, day: str, start: str, duration_min: int | None = None,
          budget: int | None = None, weights: config.Weights | None = None, mode: str = "group",
          holiday: str | None = None, holiday_name: str | None = None) -> dict:
    """회식 조건에 맞는 정도를 0~100점으로 계산하고 이유를 돌려줍니다. budget은 1인 예상 지출액(원).
    mode="bab"(밥약·동팅)이면 매장 크기는 거의 보지 않고, 술 손님이 많은 곳은 조금 감점해요."""
    import dataclasses
    w = weights or config.Weights()
    if duration_min is None:
        duration_min = config.BAB_DURATION_MIN if mode == "bab" else config.GROUP_DURATION_MIN
    if mode == "bab":
        w = dataclasses.replace(w, capacity=config.BAB_CAPACITY_WEIGHT)
    budget = max(budget or config.DEFAULT_BUDGET_PER_PERSON, config.MIN_BUDGET_PER_PERSON)
    reasons, cautions = [], []

    st = rec["status"]["code"]
    if st in ("missing", "street", "closed", "paused"):
        return {"score": 0, "eligible": False, "reasons": [], "cautions": [rec["status"]["label"]]}
    if rec["alcohol"]["level"] == "focused":
        return {"score": 0, "eligible": False, "reasons": [], "cautions": [rec["alcohol"]["label"]]}

    cap = {"confirmed": 1.0, "likely": 0.9, "unknown": 0.75, "caution": caution_capacity(people), "unlikely": 0.0}[rec["capacity"]["level"]]
    reasons.append(rec["capacity"]["label"])

    est = estimate_for(rec, people, start)
    if est is None:
        bud = 0.4
        cautions.append("1인 비용을 어림할 수 없어요")
    elif est <= budget:
        bud = 1.0
        reasons.append(f"1인 약 {est:,}원 · 예상 지출 {budget:,}원 안")
    elif est <= budget * 1.25:
        bud = 0.5
        cautions.append(f"1인 약 {est:,}원 · 예상 지출을 조금 넘어요")
    else:
        bud = 0.1
        cautions.append(f"1인 약 {est:,}원 · 예상 지출 {budget:,}원을 넘어요")

    # 시작 시각에 들어갈 수 있는지만 걸러 내고, 마감까지 여유는 점수와 안내 문구로 알려 줘요
    sched = hours.parse(rec.get("hours"))
    t0 = hours.to_minutes(start)
    room = sched.room(day, t0)
    if room is None:
        hrs = 0.4
        cautions.append(f"{day}요일 영업시간 정보가 없어요")
    elif room["until"] is None:
        return {"score": 0, "eligible": False, "reasons": [], "cautions": [f"{day}요일 {start}에 문을 닫았거나 쉬는 시간·주문 마감 뒤예요"]}
    else:
        left = room["until"] - t0
        end_txt = hours.fmt(room["until"]) + (" 쉬는 시간 시작" if room["why"] == "break" else " 마감")
        if left >= duration_min:
            hrs = 1.0
            reasons.append(f"{end_txt}까지 {_dur(left)} 여유")
        elif mode == "bab" and left < config.BAB_MIN_ROOM:
            hrs = 0.0
            cautions.append(f"⚠ {end_txt}까지 {_dur(left)}뿐이에요. 다른 곳을 추천해요")
        else:
            hrs = 0.5 if left >= duration_min / 2 else 0.2
            cautions.append(f"⚠ {end_txt}이라 {_dur(left)} 안에 끝내야 해요")
        lo = room.get("last_order")
        if lo is not None and lo - t0 <= 60:
            cautions.append(f"주문 마감이 {hours.fmt(lo)}이에요. 도착하면 바로 주문하세요")

    walk = rec.get("walk_min") or 99
    dist = 1.0 if walk <= 5 else 0.85 if walk <= 10 else 0.65 if walk <= 15 else 0.4 if walk <= 20 else 0.15
    if rec.get("walk_source") == "kakao":
        reasons.append(f"학교에서 걸어서 {walk}분 (카카오 도보 길찾기, {rec.get('walk_route_m', 0):,}m)")
    else:
        reasons.append(f"학교에서 걸어서 약 {walk}분 (직선거리 {rec.get('distance_m', 0):,}m 기준 추정)")

    r = rec.get("rating_combined")  # rate() 에서 이미 근거 수만큼 기준 별점으로 끌어당긴 값
    rep = 0.4 if r is None else min(1.0, max(0.0, (r - 3.0) / 2.0))

    stat = {"active": 1.0, "likely": 0.6, "check": 0.2}[st]
    if st != "active":
        cautions.append(rec["status"]["label"])

    total = (cap * w.capacity + bud * w.budget + hrs * w.hours + dist * w.distance + rep * w.reputation + stat * w.status)
    total = total / (w.capacity + w.budget + w.hours + w.distance + w.reputation + w.status) * 100
    if rec.get("same_building_adult"):
        cautions.append("같은 건물에 유흥주점이 있어요 (다른 업소)")
    if rec["alcohol"]["level"] == "common":
        cautions.append(rec["alcohol"]["label"])
        if mode == "bab":
            total *= config.BAB_ALCOHOL_PENALTY  # 1:1 식사는 대화가 중요해서 조금 감점
    if mode == "group" and rec.get("solo_meal", solo_meal(rec)):
        total *= config.SOLO_MEAL_FACTOR  # 여럿이 나눠 먹는 회식엔 한 그릇 식사집이 덜 어울려요
    if mode == "bab" and rec.get("food_type", food_type(rec)) == "meat":
        total *= config.BAB_MEAT_PENALTY  # 밥약은 고깃집을 잘 가지 않아요
        cautions.append("밥약·동팅엔 고깃집을 잘 가지 않아요")
    if holiday:  # 공휴일이면 예년 후기로 영업 여부를 판단해요 (mohyeon_eats/holidays.py)
        from . import holidays as holidays_mod
        hj = holidays_mod.judge(rec, holiday, holiday_name)
        total *= hj["factor"]
        if hj["reason"]:
            reasons.append(hj["reason"])
        if hj["caution"]:
            cautions.append(hj["caution"])
    mw = rec.get("mood", mood(rec)) if mode == "bab" else []
    if mw:
        reasons.append("분위기: " + ", ".join(mw[:3]))
    fit = (hrs == 1.0 and (not holiday or hj["factor"] >= 1)
           and not (mode == "group" and people > 6 and rec["capacity"]["level"] == "caution"))
    return {"score": round(total, 1), "eligible": True, "reasons": reasons, "cautions": cautions, "fit": fit}
