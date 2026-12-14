"""네이버 블로그 검색 API(공식, NAVER API HUB)로 가게의 최근 방문 후기 흐름을 확인합니다.

후기 본문은 저장하지 않고 날짜, 글 수, '폐업·휴업' 같은 말이 몇 번 나왔는지만 셉니다.
검색 API는 네이버 개발자센터에서 네이버 클라우드 플랫폼의 NAVER API HUB로 옮겨졌어요.
API 문서: https://api.ncloud-docs.com/docs/naver-api-hub-search-blog
환경 변수 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET 에 NAVER API HUB 의 Client ID·Client Secret 을 넣어요.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Callable

from .http import get_json

URL = "https://naverapihub.apigw.ntruss.com/search/v1/blog"
CLOSED = re.compile(r"폐업|영업 ?종료|문을? 닫았|없어졌|가게를? 접|장사를? 접")  # '명절 휴업', '10시에 문 닫아요' 같은 말은 빼요
GROUP = re.compile(r"단체|회식|모임|동아리|여럿이")
CRAMPED = re.compile(r"좁|협소|자리가 ?없|웨이팅이 ?길|테이블이 ?적")
# 별점을 어림하려고 글 제목·요약에 나온 좋은 말과 아쉬운 말을 셉니다 (본문은 저장하지 않아요).
# '맛집', '추천'처럼 제목에 습관적으로 붙는 말은 세지 않고, 실제 경험을 말하는 표현만 셉니다.
STRONG_POS = re.compile(r"존맛|JMT|인생|또 ?갈|또 ?올|또 ?가고|재방문|단골|강추|최고|감동|미쳤|대존맛|맛있어서 또")
WEAK_POS = re.compile(r"맛있|맛나|(?<!불)친절|푸짐|가성비 ?(좋|최고|굿)|만족|깔끔|넉넉|분위기 ?좋|부드럽|육즙|든든")
STRONG_NEG = re.compile(r"최악|다시는|비추|불친절|맛없|위생|돈 ?아깝|실망스")
WEAK_NEG = re.compile(r"별로|실망|아쉬|비싸|느려|오래 ?걸|짜더|짰|질기|불만|그저 ?그|평범|애매")
POSITIVE = re.compile(STRONG_POS.pattern + "|" + WEAK_POS.pattern)
NEGATIVE = re.compile(STRONG_NEG.pattern + "|" + WEAK_NEG.pattern)


def polarity(text: str) -> int:
    """글 하나의 평가를 -2(강한 혹평) ~ +2(강한 칭찬)로 매겨요. 좋은 말과 아쉬운 말이 섞이면 약하게 봐요."""
    sp, wp, sn, wn = (bool(rx.search(text)) for rx in (STRONG_POS, WEAK_POS, STRONG_NEG, WEAK_NEG))
    if sn:
        return -1 if (sp or wp) else -2
    if wn:
        return 0 if sp else -1 if not wp else 0
    if sp:
        return 2
    return 1 if wp else 0
AD = re.compile(r"협찬|체험단|원고료|제공받|소정의")
TAG = re.compile(r"<[^>]+>")
LOCAL = re.compile(r"모현|외대|왕산|처인")


CAFE_URL = "https://naverapihub.apigw.ntruss.com/search/v1/cafearticle"  # 네이버 카페글 검색 (지역 카페의 공휴일 영업 이야기)


def search(client_id: str, secret: str, query: str, display: int = 100,
           fetch: Callable[..., dict] = get_json, url: str = URL) -> list[dict]:
    data = fetch(url, {"query": query, "display": display, "sort": "date"},
                 {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": secret})
    return data.get("items", [])


def activity(items: list[dict], name: str, as_of: date) -> dict:
    """가게 이름이 제목·요약에 들어간 글만 세어 최근 활동을 요약합니다."""
    key = re.sub(r"\s+", "", name.split(" ")[0])
    # '맘스터치 한국외대글로벌점'처럼 지점명이 붙은 체인점은 다른 지점 글이 섞이기 쉬워, 동네 이름도 함께 나온 글만 셉니다.
    branch = len(name.split(" ")) > 1 and name.split(" ")[-1].endswith("점")
    rel = []
    for it in items:
        text = TAG.sub("", it.get("title", "") + " " + it.get("description", ""))
        if key in re.sub(r"\s+", "", text) and (not branch or LOCAL.search(text)):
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
        "cramped_posts": sum(1 for _, t, _ in rel if CRAMPED.search(t)),
        # 협찬·체험단 글은 별점 어림에서 빼요
        "positive_posts": sum(1 for _, t, _ in rel if POSITIVE.search(t) and not NEGATIVE.search(t) and not AD.search(t)),
        "negative_posts": sum(1 for _, t, _ in rel if NEGATIVE.search(t) and not AD.search(t)),
        "ad_posts": sum(1 for _, t, _ in rel if AD.search(t)),
        # 글마다 -2~+2 로 매긴 평가의 합과, 평가가 0이 아닌 글 수 (협찬 글 제외)
        "polarity_sum": sum(polarity(t) for _, t, _ in rel if not AD.search(t)),
        "polarity_posts": sum(1 for _, t, _ in rel if not AD.search(t) and polarity(t) != 0),
    }


# 공휴일 영업 여부: '가게 이름 + 모현 + 설날/추석/크리스마스/공휴일'로 찾은 글에서 예년 사례를 셉니다.
HOLIDAY_WORDS = {"seollal": r"설날|설 ?연휴|구정|명절", "chuseok": r"추석|한가위|명절",
                 "christmas": r"크리스마스|성탄|이브", "holiday": r"공휴일|빨간 ?날|연휴|휴일"}
HOLIDAY_CLOSED = re.compile(r"휴무|쉽니다|쉬어요|쉬는 ?날|쉰다|쉬더|문을? 닫|휴업|안 ?열|영업 ?안|영업하지 않")
HOLIDAY_OPEN = re.compile(r"영업|문 ?열|오픈|정상|먹었|먹고 ?왔|다녀|방문|갔어|갔다|웨이팅")


def holiday_evidence(items: list[dict], name: str, kind: str) -> dict:
    """가게 이름과 공휴일 말이 함께 나온 글에서 '쉬었다'와 '열었다(먹었다)' 사례를 셉니다."""
    key = re.sub(r"\s+", "", name.split(" ")[0])
    branch = len(name.split(" ")) > 1 and name.split(" ")[-1].endswith("점")
    word = re.compile(HOLIDAY_WORDS[kind])
    op = cl = 0
    for it in items:
        text = TAG.sub("", it.get("title", "") + " " + it.get("description", ""))
        if key not in re.sub(r"\s+", "", text) or not word.search(text) or (branch and not LOCAL.search(text)):
            continue
        if HOLIDAY_CLOSED.search(text):
            cl += 1
        elif HOLIDAY_OPEN.search(text):
            op += 1
    return {"open": op, "closed": cl}
