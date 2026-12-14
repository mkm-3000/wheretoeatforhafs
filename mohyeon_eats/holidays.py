"""법정공휴일 목록(data/holidays.csv)과, 공휴일에 영업하는지 예년 후기로 판단하는 규칙.

날짜는 우주항공청 월력요항(2027년도는 2026-06-29 관보 게재) 기준이에요. 임시공휴일은 지정되면 직접 더해 주세요.
kind: seollal(설), chuseok(추석), christmas(성탄절), holiday(그 밖의 공휴일·대체공휴일)
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIND_LABELS = {"seollal": "설 연휴", "chuseok": "추석 연휴", "christmas": "성탄절", "holiday": "공휴일"}
# 네이버 블로그에서 예년 사례를 찾을 때 붙이는 말
KIND_QUERIES = {"seollal": "설날", "chuseok": "추석", "christmas": "크리스마스", "holiday": "공휴일"}
# 근거가 없을 때: 설·추석 연휴엔 쉬는 가게가 많아 조금 낮추고, 다른 공휴일은 안내만 해요
NO_EVIDENCE_PENALTY = {"seollal": 0.85, "chuseok": 0.85, "christmas": 1.0, "holiday": 1.0}
CLOSED_PENALTY = 0.5
MIXED_PENALTY = 0.8


def load(path: Path = ROOT / "data" / "holidays.csv") -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [row for row in csv.DictReader(f)]


def judge(rec: dict, kind: str) -> dict:
    """예년 후기로 공휴일 영업 여부를 판단해요: {"factor": 점수 배수, "reason": str|None, "caution": str|None}."""
    label = KIND_LABELS.get(kind, "공휴일")
    ev = (rec.get("holiday_open") or {}).get(kind) or {}
    op, cl = ev.get("open", 0), ev.get("closed", 0)
    if cl and cl == op:  # 쉬었다·열었다 후기가 같은 수면 엇갈린다고 알리고 조금만 낮춰요
        return {"factor": MIXED_PENALTY, "reason": None,
                "caution": f"⚠ 예년 {label} 영업 후기가 엇갈려요(영업 {op}건 · 휴무 {cl}건). 전화로 확인하세요"}
    if cl and cl > op:
        return {"factor": CLOSED_PENALTY, "reason": None, "caution": f"⚠ 예년 {label}에 쉬었다는 후기가 {cl}건 있어요. 꼭 전화로 확인하세요"}
    if op:
        return {"factor": 1.0, "reason": f"예년 {label}에도 영업한 후기 {op}건", "caution": None}
    if NO_EVIDENCE_PENALTY.get(kind, 1.0) < 1:
        return {"factor": NO_EVIDENCE_PENALTY[kind], "reason": None,
                "caution": f"{label}엔 쉬는 가게가 많은데 예년 후기가 없어요. 전화로 확인하세요"}
    return {"factor": 1.0, "reason": None, "caution": f"{label} 영업은 예년 후기가 없어 전화로 확인하세요"}
