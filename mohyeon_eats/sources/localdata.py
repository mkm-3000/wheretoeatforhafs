"""행정안전부 지방행정 인허가 자료로 영업·휴업·폐업과 업종을 확인합니다.

- 받는 곳: 공공데이터포털 https://www.data.go.kr
  (2026년 1월부터 옛 '지방행정 인허가데이터 개방 포털' 자료가 공공데이터포털로 통합됐어요)
- 검색할 이름: 행정안전부_식품_유흥주점영업, 행정안전부_식품_단란주점영업,
  행정안전부_식품_일반음식점, 행정안전부_식품_휴게음식점
- 유흥주점·단란주점은 청소년이 들어갈 수 없는 업소라, 이 자료에 이름이 있으면 회식 후보에서 뺍니다.

CSV(옛 형식, 한글 열 이름)와 공공데이터포털 API의 JSON(영문 코드 열 이름)을 모두 읽습니다.
열 이름이 파일마다 다를 수 있어, COLUMN_CANDIDATES 에 있는 이름을 차례로 시도합니다.
API 응답의 영문 코드 이름(BPLC_NM, SALS_STTS_NM, ROAD_NM_ADDR, LOTNO_ADDR, CLSBIZ_YMD, CRD_INFO_X 등)은
공공데이터포털 API 명세(2026-12-11 확인)와 같아요. 휴업 기간 열은 명세에 없어 비어 있을 수 있어요.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

COLUMN_CANDIDATES = {
    "name": ["사업장명", "업소명", "BPLC_NM", "bplcNm"],
    "service": ["개방서비스명", "업종명", "OPN_SVC_NM", "opnSvcNm"],
    "state": ["영업상태명", "영업상태", "SALS_STTS_NM", "trdStateNm"],
    "state_code": ["영업상태코드", "영업상태구분코드", "SALS_STTS_CD", "trdStateGbn"],
    "state_detail": ["상세영업상태명", "DTL_SALS_STTS_NM", "dtlStateNm"],
    "closed_on": ["폐업일자", "CLSBIZ_YMD", "dcbYmd"],
    "pause_from": ["휴업시작일자", "TCBIZ_BGNG_YMD", "clgStdt"],
    "pause_to": ["휴업종료일자", "TCBIZ_END_YMD", "clgEnddt"],
    "addr_jibun": ["소재지전체주소", "지번주소", "소재지주소", "LOTNO_ADDR", "siteWhlAddr"],
    "addr_road": ["도로명전체주소", "도로명주소", "ROAD_NM_ADDR", "rdnWhlAddr"],
    "biz_type": ["업태구분명", "위생업태명", "BZSTAT_SE_NM", "uptaeNm"],
    "opened_on": ["인허가일자", "LCPMT_YMD", "apvPermYmd"],
    "x": ["좌표정보(X)", "좌표정보(x)", "CRD_INFO_X", "x"],
    "y": ["좌표정보(Y)", "좌표정보(y)", "CRD_INFO_Y", "y"],
    "updated_at": ["데이터갱신시점", "DAT_UPDT_PNT", "updateDt"],
}

# 영업상태코드 (인허가 자료 공통 코드). 이름 열이 없을 때만 씁니다.
STATE_CODES = {"01": "영업/정상", "02": "휴업", "03": "폐업", "04": "취소/말소/만료/정지/중지", "05": "제외/삭제/전출"}

ADULT_SERVICES = ("유흥주점", "단란주점")
# 술집으로 보는 업태. '호프/통닭'은 치킨집이 대부분 이 업태로 등록돼 있어 넣지 않습니다.
ALCOHOL_BIZ_TYPES = ("감성주점", "정종", "대포집", "소주방", "라이브카페", "룸살롱", "노래")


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


def _pick(header) -> dict[str, str | None]:
    header = list(header)
    lower = {h.lower(): h for h in header}
    return {k: next((lower[c.lower()] for c in cands if c.lower() in lower), None) for k, cands in COLUMN_CANDIDATES.items()}


def _json_records(path: Path) -> list[dict]:
    """API 응답(JSON)에서 업소 목록을 찾아 꺼냅니다. 여러 쪽을 이어 붙인 목록([응답, 응답, ...])도 받습니다."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    found: list[dict] = []

    def walk(x):
        if isinstance(x, list):
            if x and all(isinstance(i, dict) for i in x) and any(_pick(i.keys())["name"] for i in x[:3]):
                found.extend(x)
            else:
                for i in x:
                    walk(i)
        elif isinstance(x, dict):
            if _pick(x.keys())["name"]:
                found.append(x)
            else:
                for v in x.values():
                    walk(v)

    walk(data)
    return found


def _records(path: Path) -> list[dict]:
    if path.suffix.lower() == ".json":
        return _json_records(path)
    with _open(path) as f:
        return list(csv.DictReader(f))


def _num(v: str) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load(paths: list[Path], area_keyword: str = "모현읍") -> list[dict]:
    rows = []
    for p in paths:
        p = Path(p)
        service_from_name = next((s for s in ("유흥주점", "단란주점", "휴게음식점", "일반음식점") if s in p.name), None)
        for r in _records(p):
            cols = _pick(r.keys())
            get = lambda key: str(r.get(cols[key]) or "").strip() if cols[key] else ""
            addr = " ".join(filter(None, [get("addr_road"), get("addr_jibun")]))
            if area_keyword not in addr:
                continue
            state = get("state") or STATE_CODES.get(get("state_code").zfill(2) if get("state_code") else "", "")
            rows.append({
                "name": get("name"),
                "service": get("service") or service_from_name or "",
                "state": state,
                "state_detail": get("state_detail"),
                "closed_on": get("closed_on"),
                "pause_from": get("pause_from"),
                "pause_to": get("pause_to"),
                "address": addr,
                "biz_type": get("biz_type"),
                "opened_on": get("opened_on"),
                "updated_at": get("updated_at"),
                "x": _num(get("x")),
                "y": _num(get("y")),
            })
    return rows


def _norm(s: str) -> str:
    """상호에서 괄호 속 지점명과 끝의 '…점' 지점 표기, 띄어쓰기를 지웁니다.
    '냉면 불타오르냉 용인모현점' → '냉면불타오르냉', '보쌈주는족발집(용인외대점)' → '보쌈주는족발집'"""
    s = re.sub(r"\(.*?\)", "", s or "").strip()
    toks = s.split()
    while len(toks) > 1 and toks[-1].endswith("점"):
        toks.pop()
    return "".join(toks).lower()


def match(name: str, address: str | None, rows: list[dict], max_dist_m: int | None = None) -> list[dict]:
    """같은 가게로 볼 인허가 행을 찾습니다.

    - 주소를 아는 가게: 이름이 겹치고 같은 건물(도로명+번호)인 행만
    - 주소를 모르는 가게(지도에서 못 찾은 곳): 이름이 겹치고 학교에서 max_dist_m 안인 행
    """
    key = _norm(name)
    if len(key) < 2:
        return []
    building = building_key(address)
    out = []
    for r in rows:
        rn = _norm(r["name"])
        if not rn or not (key in rn or rn in key):
            continue
        if building:
            if building_key(r["address"]) != building:
                continue
        elif max_dist_m is not None and r.get("dist_m") is not None and r["dist_m"] > max_dist_m:
            continue
        out.append(r)
    return out


def verdict(matches: list[dict]) -> dict | None:
    """여러 행이 맞으면(같은 자리에 폐업 후 재개업 등) 영업 중인 행을 우선합니다."""
    if not matches:
        return None
    # 폐업한 유흥·단란주점 기록은 지금 그 자리 가게를 빼는 근거로 쓰지 않습니다.
    adult = [m for m in matches if any(a in m["service"] for a in ADULT_SERVICES) and "폐업" not in m["state"]]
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


def building_key(address: str | None) -> str | None:
    """'경기도 용인시 처인구 모현읍 외대로 20, 지층' → '외대로20'. 같은 건물인지 비교할 때 씁니다."""
    if not address:
        return None
    m = re.search(r"([가-힣0-9]+(?:로|길))\s*([0-9]+(?:-[0-9]+)?)", address)
    return f"{m[1]}{m[2]}" if m else None


def adult_venues(rows: list[dict]) -> list[dict]:
    """영업 중이거나 휴업 중인 유흥·단란주점 목록."""
    out = []
    for r in rows:
        if any(a in r["service"] for a in ADULT_SERVICES) and "폐업" not in r["state"]:
            out.append({"name": r["name"], "service": r["service"], "state": r["state"], "biz_type": r["biz_type"],
                        "address": r["address"], "building": building_key(r["address"]), "opened_on": r["opened_on"]})
    # 자료 형식(CSV·API)에 따라 순서가 달라져 불필요한 변경 커밋이 생기지 않도록 정렬합니다
    return sorted(out, key=lambda v: (v["name"], v["address"]))


def fit_affine(pairs: list[tuple[float, float, float, float]]):
    """인허가 자료 좌표(EPSG:5174, 미터)를 위경도로 바꾸는 식을, 위치를 아는 가게들로 맞춥니다.

    pairs: (x, y, 위도, 경도). 모현읍처럼 좁은 범위에서는 1차식(평행이동·회전·축척)으로 충분히 맞아요.
    점이 3개 미만이면 None.
    """
    if len(pairs) < 3:
        return None
    # 최소제곱(정규방정식)을 표준 라이브러리만으로 풉니다. 큰 좌표값 때문에 먼저 평균을 뺍니다.
    mx = sum(p[0] for p in pairs) / len(pairs)
    my = sum(p[1] for p in pairs) / len(pairs)
    rows = [(x - mx, y - my, 1.0) for x, y, _, _ in pairs]

    def solve(target):
        ata = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
        atb = [sum(r[i] * t for r, t in zip(rows, target)) for i in range(3)]
        m = [ata[i] + [atb[i]] for i in range(3)]
        for c in range(3):
            piv = max(range(c, 3), key=lambda k: abs(m[k][c]))
            if abs(m[piv][c]) < 1e-12:
                return None
            m[c], m[piv] = m[piv], m[c]
            for k in range(3):
                if k != c:
                    f = m[k][c] / m[c][c]
                    m[k] = [a - f * b for a, b in zip(m[k], m[c])]
        return [m[i][3] / m[i][i] for i in range(3)]

    clat = solve([p[2] for p in pairs])
    clon = solve([p[3] for p in pairs])
    if clat is None or clon is None:
        return None
    return lambda x, y: (clat[0] * (x - mx) + clat[1] * (y - my) + clat[2],
                         clon[0] * (x - mx) + clon[1] * (y - my) + clon[2])
