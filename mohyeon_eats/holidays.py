"""법정공휴일 목록(data/holidays.csv)과, 공휴일에 영업하는지 예년 후기로 판단하는 규칙.

날짜는 우주항공청 월력요항(2027년도는 2026-06-29 관보 게재) 기준이에요. 임시공휴일은 지정되면 직접 더해 주세요.
kind: seollal(설), chuseok(추석), christmas(성탄절), holiday(그 밖의 공휴일·대체공휴일)
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIND_LABELS = {"seollal": "설 연휴", "chuseok": "추석 연휴", "christmas": "성탄절", "holiday": "공휴일"}
# 네이버 블로그에서 예년 사례를 찾을 때 붙이는 말
KIND_QUERIES = {"seollal": "설날", "chuseok": "추석", "christmas": "크리스마스", "holiday": "공휴일"}
CLOSED_PENALTY = 0.5
RULE_CLOSED_PENALTY = 0.3
MIXED_PENALTY = 0.8


def load(path: Path = ROOT / "data" / "holidays.csv") -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [row for row in csv.DictReader(f)]


def parse_note(note: str) -> dict:
    """영업 안내 문구(카카오맵 영업정보, 직접 확인한 네이버 플레이스 영업 안내)에서 공휴일 규칙을 읽어요.
    예: '연중무휴' → 모두 영업, '설날·추석 당일 휴무' → 설·추석 휴무, '월요일 휴무, 공휴일 정상영업' → 공휴일 영업."""
    import re
    out: dict = {}
    if re.search(r"연중 ?무휴", note or ""):
        out = {k: "open" for k in KIND_LABELS}
    words = {"seollal": r"명절|설날|설 ?연휴|구정|설 ?(전날|당일|다음날)", "chuseok": r"명절|추석|한가위",
             "christmas": r"크리스마스|성탄", "holiday": r"공휴일|법정 ?휴일|빨간 ?날"}
    for seg in re.split(r"[,;/.\n|]", note or ""):  # 문장·쉼표 단위로 나눠 각각 판단
        closed = re.search(r"휴무|쉼|쉽니다|휴업|영업 ?안|안 ?해", seg)
        opened = re.search(r"정상 ?영업|영업합니다|영업해요|오픈|문 ?엽", seg)
        for kind, w in words.items():
            if re.search(w, seg):
                if closed:
                    out[kind] = "closed"
                elif opened:
                    out[kind] = "open"
        c = canon(seg)
        if c and (closed or opened):
            out["name:" + c] = "closed" if closed else "open"
    return out


def merge_evidence(*parts: dict | None) -> dict:
    """블로그·카페글·카카오 후기에서 센 사례를 합쳐요: {kind: {"open", "closed", "src": {출처: {...}}}}."""
    out: dict = {}
    for src, part in parts:
        for kind, ev in (part or {}).items():
            if kind not in KIND_LABELS or not isinstance(ev, dict):
                continue
            o = out.setdefault(kind, {"open": 0, "closed": 0, "src": {}})
            o["open"] += ev.get("open", 0)
            o["closed"] += ev.get("closed", 0)
            if ev.get("open") or ev.get("closed"):
                o["src"][src] = {"open": ev.get("open", 0), "closed": ev.get("closed", 0)}
    return out


def _src_text(ev: dict, key: str) -> str:
    parts = [f"{name} {v[key]}" for name, v in (ev.get("src") or {}).items() if v.get(key)]
    return f"({' · '.join(parts)})" if len(parts) > 1 else (f"({parts[0].split(' ')[0]})" if parts else "")


NAMED = {"신정": ("신정", "1월1일", "1월 1일", "새해"), "삼일절": ("삼일절", "3·1절", "3.1절"), "노동절": ("노동절", "근로자의 날"),
         "어린이날": ("어린이날",), "부처님오신날": ("부처님오신날", "부처님 오신 날", "석가탄신일"), "현충일": ("현충일",),
         "제헌절": ("제헌절",), "광복절": ("광복절",), "개천절": ("개천절",), "한글날": ("한글날",)}


def canon(name: str) -> str | None:
    """공휴일 이름을 하나로 맞춰요 ('1월1일' → '신정'). 대체공휴일·연휴는 None."""
    n = (name or "").replace(" ", "")
    for key, alts in NAMED.items():
        if any(a.replace(" ", "") in n for a in alts) and "대체" not in n:
            return key
    return None


def kakao_notes(info: dict) -> list[str]:
    """카카오맵 영업정보(휴무일 목록, 연중무휴, 공휴일 영업시간)를 parse_note 가 읽는 문구로 바꿔요."""
    notes = []
    if "연중무휴" in (info.get("days_off") or ""):
        notes.append("연중무휴")
    if info.get("holiday_hours"):
        h = info["holiday_hours"]
        notes.append(h.replace("~", "-") + (" 휴무" if "휴무" in h else " 정상 영업"))
    off = [x.strip() for x in (info.get("off") or "").split(",") if x.strip()]
    for item in off:
        if re.search(r"설|추석|성탄|크리스마스|공휴일|명절", item):
            notes.append(f"{item} 휴무")
        elif canon(item):
            notes.append(f"{canon(item)} 휴무")
    return notes


def judge(rec: dict, kind: str, name: str | None = None) -> dict:
    """예년 후기로 공휴일 영업 여부를 판단해요: {"factor": 점수 배수, "reason": str|None, "caution": str|None}."""
    label = KIND_LABELS.get(kind, "공휴일")
    rules = rec.get("holiday_rule") or {}
    rule = rules.get("name:" + canon(name)) if name and canon(name) else None
    rule = rule or rules.get(kind)
    if rule:  # 가게가 직접 밝힌 영업 안내가 후기보다 우선이에요
        note = rule.get("note", "")
        if rule["state"] == "closed":
            return {"factor": RULE_CLOSED_PENALTY, "reason": None, "caution": f"⚠ 영업 안내({rule['src']})에 '{note}'라고 나와 있어요"}
        return {"factor": 1.0, "reason": f"영업 안내({rule['src']}): {note}", "caution": None}
    ev = (rec.get("holiday_open") or {}).get(kind) or {}
    op, cl = ev.get("open", 0), ev.get("closed", 0)
    if cl and cl == op:  # 쉬었다·열었다 후기가 같은 수면 엇갈린다고 알리고 조금만 낮춰요
        return {"factor": MIXED_PENALTY, "reason": None,
                "caution": f"⚠ 예년 {label} 영업 후기가 엇갈려요(영업 {op}건 · 휴무 {cl}건). 전화로 확인하세요"}
    if cl and cl > op:
        return {"factor": CLOSED_PENALTY, "reason": None,
                "caution": f"⚠ 예년 {label}에 쉬었다는 후기가 {cl}건{_src_text(ev, 'closed')} 있어요. 꼭 전화로 확인하세요"}
    if op:
        return {"factor": 1.0, "reason": f"예년 {label}에도 영업한 후기 {op}건{_src_text(ev, 'open')}", "caution": None}
    # 예년 후기가 없으면 카드에 아무것도 적지 않고 점수도 그대로 둬요 (페이지 요약에 한 번만 안내)
    return {"factor": 1.0, "reason": None, "caution": None}


def rules_from(notes: list[tuple[str, str]]) -> dict:
    """(출처, 영업 안내 문구) 목록을 공휴일 규칙으로: {kind: {"state", "src", "note"}}. 뒤에 오는 출처가 우선이에요."""
    out: dict = {}
    for src, note in notes:
        for kind, state in parse_note(note).items():
            prev = out.get(kind)
            if prev and prev["src"] == src and prev["state"] == state == "closed" and note.endswith(" 휴무") and prev["note"].endswith(" 휴무"):
                note_ = prev["note"][:-3] + "·" + note  # '설전날·설당일·설다음날 휴무'처럼 합쳐요
            else:
                note_ = note.strip()
            out[kind] = {"state": state, "src": src, "note": note_[:60]}
    return out
