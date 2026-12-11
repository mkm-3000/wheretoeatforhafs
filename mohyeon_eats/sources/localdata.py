"""행정안전부 지방행정 인허가 자료(LOCALDATA, 공공데이터)로 영업·휴업·폐업과 업종을 확인합니다.

- 받는 곳: https://www.localdata.go.kr (또는 공공데이터포털 data.go.kr의 '식품' 인허가 파일)
- 필요한 파일: 일반음식점, 휴게음식점, 그리고 유흥주점·단란주점 (경기도 또는 전국 CSV)
- '유흥주점·단란주점'은 청소년이 들어갈 수 없는 업소라, 이 파일에 이름이 있으면 회식 후보에서 뺍니다.

파일마다 열 이름이 조금씩 다를 수 있어, 아래 COLUMN_CANDIDATES 에서 찾을 수 있는 이름을 차례로 시도합니다.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

COLUMN_CANDIDATES = {
    "name": ["사업장명", "업소명"],
    "service": ["개방서비스명", "업종명"],
    "state": ["영업상태명", "영업상태"],
    "state_detail": ["상세영업상태명"],
    "closed_on": ["폐업일자"],
    "pause_from": ["휴업시작일자"],
    "pause_to": ["휴업종료일자"],
    "addr_jibun": ["소재지전체주소", "지번주소"],
    "addr_road": ["도로명전체주소", "도로명주소"],
    "biz_type": ["업태구분명", "위생업태명"],
}

ADULT_SERVICES = ("유흥주점", "단란주점")
ALCOHOL_BIZ_TYPES = ("호프", "감성주점", "정종", "대포집", "소주방", "라이브카페", "룸살롱", "노래")


def _open(path: Path):
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            f = path.open(encoding=enc, newline="")
            f.readline()
            f.seek(0)
            return f
        except UnicodeDecodeError:
            continue
    raise ValueError(f"인코딩을 알 수 없어요: {path}")


def _pick(header: list[str]) -> dict[str, str | None]:
    return {k: next((c for c in cands if c in header), None) for k, cands in COLUMN_CANDIDATES.items()}


def load(paths: list[Path], area_keyword: str = "모현읍") -> list[dict]:
    rows = []
    for p in paths:
        with _open(Path(p)) as f:
            reader = csv.DictReader(f)
            cols = _pick(reader.fieldnames or [])
            service_from_name = next((s for s in ("유흥주점", "단란주점", "휴게음식점", "일반음식점") if s in Path(p).name), None)
            for r in reader:
                addr = " ".join(filter(None, [r.get(cols["addr_road"] or "", ""), r.get(cols["addr_jibun"] or "", "")]))
                if area_keyword not in addr:
                    continue
                rows.append({
                    "name": (r.get(cols["name"] or "", "") or "").strip(),
                    "service": (r.get(cols["service"] or "", "") or service_from_name or "").strip(),
                    "state": (r.get(cols["state"] or "", "") or "").strip(),
                    "state_detail": (r.get(cols["state_detail"] or "", "") or "").strip(),
                    "closed_on": (r.get(cols["closed_on"] or "", "") or "").strip(),
                    "pause_from": (r.get(cols["pause_from"] or "", "") or "").strip(),
                    "pause_to": (r.get(cols["pause_to"] or "", "") or "").strip(),
                    "address": addr,
                    "biz_type": (r.get(cols["biz_type"] or "", "") or "").strip(),
                })
    return rows


def _norm(s: str) -> str:
    s = re.sub(r"\(.*?\)|\s+|용인|모현|외대|본점|점$", "", s or "")
    return s.lower()


def match(name: str, address: str | None, rows: list[dict]) -> list[dict]:
    """이름(지점명 제외)이 겹치고, 주소가 있으면 도로명이 같은 행을 찾습니다."""
    key = _norm(name.split(" ")[0])
    if len(key) < 2:
        return []
    road = None
    if address:
        m = re.search(r"([가-힣0-9]+(로|길)\s*[0-9-]+)", address)
        road = m.group(1).replace(" ", "") if m else None
    out = []
    for r in rows:
        rn = _norm(r["name"])
        if key in rn or (len(rn) >= 2 and rn in key):
            if road and road not in r["address"].replace(" ", "") and r["state"].startswith("영업"):
                continue
            out.append(r)
    return out


def verdict(matches: list[dict]) -> dict | None:
    """여러 행이 맞으면(같은 자리에 폐업 후 재개업 등) 영업 중인 행을 우선합니다."""
    if not matches:
        return None
    adult = [m for m in matches if any(a in m["service"] for a in ADULT_SERVICES)]
    if adult:
        return {"state": "adult_venue", "label": f"인허가상 {adult[0]['service']}", "rows": adult}
    active = [m for m in matches if m["state"].startswith("영업") or "정상" in m["state_detail"]]
    if active:
        heavy = [m for m in active if any(t in m["biz_type"] for t in ALCOHOL_BIZ_TYPES)]
        return {"state": "open", "label": "인허가상 영업 중", "alcohol_biz_type": heavy[0]["biz_type"] if heavy else None, "rows": active}
    paused = [m for m in matches if "휴업" in m["state"]]
    if paused:
        return {"state": "paused", "label": "인허가상 휴업", "rows": paused}
    closed = [m for m in matches if "폐업" in m["state"]]
    if closed:
        latest = max(closed, key=lambda m: m["closed_on"])
        return {"state": "closed", "label": f"인허가상 폐업 ({latest['closed_on'] or '날짜 미상'})", "rows": closed}
    return {"state": "unknown", "label": "인허가 상태 불명", "rows": matches}
