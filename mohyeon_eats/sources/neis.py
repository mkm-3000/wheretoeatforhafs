"""나이스 교육정보 개방 포털(공식)의 학사일정 API로 '외출할 수 있는 날'을 찾습니다.

API: https://open.neis.go.kr/hub/SchoolSchedule  (인증키가 없으면 한 번에 5건까지만 주므로 하루씩 나눠서 물어봐요)
기숙사 학교라 평일엔 외출이 어렵지만, 개교기념일·재량휴업일·전원귀가일 같은 날엔 나가서 회식이나 밥약을 할 수 있어요.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Callable

from .http import get_json

URL = "https://open.neis.go.kr/hub/SchoolSchedule"
# 외출할 수 있는 학사일정 (토요휴업일·공휴일은 이미 금·토·일과 공휴일로 다루고, 방학은 학교 주변에 없으니 빼요)
OUTING = re.compile(r"개교\s*기념|재량\s*휴업|전원\s*귀가|귀가일|외출일|휴교")
SKIP = re.compile(r"토요휴업|방학")


def _rows(data: dict) -> tuple[int, list[dict]]:
    body = data.get("SchoolSchedule")
    if not body:
        return 0, []
    return body[0]["head"][0]["list_total_count"], body[1].get("row", [])


def fetch(office: str, school: str, start: date, end: date, key: str | None = None,
          get: Callable[..., dict] = get_json) -> list[dict]:
    """start~end 학사일정을 [{"date": "YYYY-MM-DD", "name": 행사명, "kind": 수업공제일 구분}] 로 돌려줘요."""
    base = {"Type": "json", "ATPT_OFCDC_SC_CODE": office, "SD_SCHUL_CODE": school}
    out = []
    if key:  # 인증키가 있으면 한 번에 1000건씩
        page = 1
        while True:
            total, rows = _rows(get(URL, {**base, "KEY": key, "pIndex": page, "pSize": 1000,
                                          "AA_FROM_YMD": start.strftime("%Y%m%d"), "AA_TO_YMD": end.strftime("%Y%m%d")}))
            out += rows
            if page * 1000 >= total or not rows:
                break
            page += 1
    else:  # 인증키 없이: 하루씩 (하루 행사는 보통 5건 이하)
        d = start
        while d <= end:
            out += _rows(get(URL, {**base, "AA_YMD": d.strftime("%Y%m%d")}))[1]
            d += timedelta(days=1)
    return [{"date": f"{r['AA_YMD'][:4]}-{r['AA_YMD'][4:6]}-{r['AA_YMD'][6:]}", "name": r["EVENT_NM"].strip(),
             "kind": r.get("SBTR_DD_SC_NM") or ""} for r in out]


def outing_days(rows: list[dict]) -> list[dict]:
    """외출할 수 있는 날만 골라요 (같은 날 여러 행사면 하나로)."""
    seen, out = set(), []
    for r in sorted(rows, key=lambda x: x["date"]):
        if OUTING.search(r["name"]) and not SKIP.search(r["name"]) and r["date"] not in seen:
            seen.add(r["date"])
            out.append({"date": r["date"], "name": r["name"]})
    return out
