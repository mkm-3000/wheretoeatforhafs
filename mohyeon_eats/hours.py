"""영업시간 문자열 해석.

수집 단계에서 영업시간을 다음처럼 줄여 저장합니다.
    "월화수목금토 11:30-21:00; 일 휴무; BT 14:30-17:00; LO 20:00; ※메모"
'?'는 그 요일 정보가 없다는 뜻입니다. 자정을 넘기는 마감(예: 01:00)은 다음 날로 계산합니다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DAYS = "월화수목금토일"
_RANGE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")


def _mins(h: str, m: str) -> int:
    return int(h) * 60 + int(m)


@dataclass
class DayHours:
    open: int | None = None  # 분 단위, 00:00 기준
    close: int | None = None  # open보다 작으면 자정을 넘긴 것으로 보정해 저장
    closed: bool = False  # 정기 휴무
    unknown: bool = False


@dataclass
class Schedule:
    days: dict[str, DayHours] = field(default_factory=dict)
    breaks: list[tuple[int, int]] = field(default_factory=list)
    last_order: int | None = None
    notes: list[str] = field(default_factory=list)
    registered: bool = False  # 지도에 영업시간이 등록돼 있는지

    def for_day(self, day: str) -> DayHours:
        return self.days.get(day, DayHours(unknown=True))

    def closed_days(self) -> list[str]:
        return [d for d in DAYS if self.for_day(d).closed]

    def open_during(self, day: str, start: int, minutes: int) -> bool | None:
        """day 요일 start(분)부터 minutes 동안 계속 영업하는지. 정보가 없으면 None."""
        h = self.for_day(day)
        if h.unknown:
            return None
        if h.closed or h.open is None or h.close is None:
            return False
        end = start + minutes
        if start < h.open or end > h.close:
            return False
        for b0, b1 in self.breaks:
            if start < b1 and end > b0:
                return False
        if self.last_order is not None:
            lo = self.last_order if self.last_order >= h.open else self.last_order + 1440
            if start > lo:
                return False
        return True

    def room(self, day: str, start: int) -> dict | None:
        """start(분)에 들어갈 수 있으면 언제까지 있을 수 있는지: {"until": 분, "why": "close"|"break", "last_order": 분|None}.
        시작 시각에 문을 닫았거나 쉬는 시간·주문 마감 뒤면 {"until": None}, 정보가 없으면 None."""
        ok = self.open_during(day, start, 0)
        if ok is None:
            return None
        if not ok:
            return {"until": None}
        h = self.for_day(day)
        until, why = h.close, "close"
        for b0, _ in self.breaks:
            if start < b0 < until:
                until, why = b0, "break"
        lo = None
        if self.last_order is not None:
            lo = self.last_order if self.last_order >= h.open else self.last_order + 1440
            if lo < start or lo > until:
                lo = None
        return {"until": until, "why": why, "last_order": lo}

    def weekday_close(self) -> int | None:
        """평일(월~금) 중 가장 이른 마감 시각(분). 자정을 넘기면 1440 이상."""
        closes = [self.for_day(d).close for d in "월화수목금" if self.for_day(d).close is not None]
        return min(closes) if closes else None


def parse(text: str | None) -> Schedule:
    s = Schedule()
    if not text:
        return s
    for part in (p.strip() for p in text.split(";")):
        if not part:
            continue
        if part.startswith("※"):
            s.notes.append(part[1:].strip())
            continue
        if part.startswith("BT "):
            for rng in part[3:].split(","):
                m = _RANGE.match(rng.strip())
                if m:
                    s.breaks.append((_mins(m[1], m[2]), _mins(m[3], m[4])))
            continue
        if part.startswith("LO "):
            hh, mm = part[3:].split(",")[0].strip().split(":")
            s.last_order = _mins(hh, mm)
            continue
        days, _, value = part.partition(" ")
        if not days or any(ch not in DAYS for ch in days):
            s.notes.append(part)
            continue
        value = value.strip()
        for d in days:
            if value == "휴무":
                s.days[d] = DayHours(closed=True)
            elif value == "?":
                s.days[d] = DayHours(unknown=True)
            else:
                m = _RANGE.match(value)
                if not m:
                    s.days[d] = DayHours(unknown=True)
                    continue
                o, c = _mins(m[1], m[2]), _mins(m[3], m[4])
                if c <= o:
                    c += 1440
                s.days[d] = DayHours(open=o, close=c)
    s.registered = any(not h.unknown for h in s.days.values())
    return s


def fmt(minutes: int | None) -> str:
    if minutes is None:
        return "?"
    nxt = minutes >= 1440
    minutes %= 1440
    t = f"{minutes // 60:02d}:{minutes % 60:02d}"
    return f"다음 날 {t}" if nxt and minutes else ("24:00" if nxt else t)


def to_minutes(hhmm: str) -> int:
    hh, mm = hhmm.split(":")
    return _mins(hh, mm)
