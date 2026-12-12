"""학교에서 가게까지 실제로 걷는 시간 (카카오 도보 길찾기).

한 번 잰 결과는 data/walk_times.csv 에 두고, 새 가게나 좌표가 바뀐 가게, 지난번에 오류가 난 가게만 다시 잽니다.
키가 없거나 길을 못 찾은 가게는 예전처럼 직선거리로 어림한 시간을 씁니다.

    KAKAO_REST_API_KEY=... python -m mohyeon_eats walk-times
"""

from __future__ import annotations

import csv
from pathlib import Path

from . import config
from .sources import kakao_walk

COLUMNS = ["kakao_id", "name", "lat", "lon", "status", "walk_sec", "walk_m", "route_mode", "checked_on"]
RETRY = {"ERROR", "UNKNOWN", "TOO_MANY_SEARCH_LINK"}  # 일시적일 수 있는 실패만 다시 시도


def default_path() -> Path:
    from .build import ROOT
    return ROOT / "data" / "walk_times.csv"


def load(path: Path | None = None) -> dict[str, dict]:
    path = path or default_path()
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {row["kakao_id"]: row for row in csv.DictReader(f)}


def save(rows: dict[str, dict], path: Path | None = None) -> Path:
    path = path or default_path()
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for kid in sorted(rows, key=lambda k: (rows[k]["name"], k)):
            w.writerow({c: rows[kid].get(c, "") for c in COLUMNS})
    return path


def _same_place(rec: dict, row: dict) -> bool:
    try:
        return abs(float(row["lat"]) - rec["lat"]) < 1e-6 and abs(float(row["lon"]) - rec["lon"]) < 1e-6
    except (KeyError, TypeError, ValueError):
        return False


def place_key(rec: dict) -> str | None:
    """걷는 시간 기록의 열쇠: 카카오 장소 번호, 없으면(카카오맵에 없는 가게) map_id."""
    return rec.get("kakao_id") or rec.get("map_id")


def needs_check(rec: dict, row: dict | None) -> bool:
    if rec.get("lat") is None or not place_key(rec):
        return False
    return row is None or not _same_place(rec, row) or row.get("status") in RETRY


def update(records: list[dict], key: str, today: str, rows: dict[str, dict] | None = None,
           force: bool = False, limit: int | None = None, fetch=None) -> tuple[dict[str, dict], dict]:
    """필요한 가게만 카카오에 물어 rows를 고칩니다. (rows, {"checked": n, "ok": n, "failed": [이름…]})"""
    rows = dict(rows or {})
    kwargs = {"fetch": fetch} if fetch else {}
    stats = {"checked": 0, "ok": 0, "failed": []}
    for rec in records:
        kid = place_key(rec)
        if not (force and rec.get("lat") is not None and kid) and not needs_check(rec, rows.get(kid)):
            continue
        if limit is not None and stats["checked"] >= limit:
            break
        res = kakao_walk.route(key, config.SCHOOL_LAT, config.SCHOOL_LON, rec["lat"], rec["lon"], **kwargs)
        stats["checked"] += 1
        if res["status"] == "ERROR" and res.get("error", "").startswith(("401", "403")):
            raise PermissionError(f"카카오가 키를 거절했어요 ({res['error']}). 카카오맵 API 사용 설정과 REST API 키를 확인해 주세요.")
        rows[kid] = {"kakao_id": kid, "name": rec["name"], "lat": f"{rec['lat']:.7f}", "lon": f"{rec['lon']:.7f}",
                     "status": res["status"], "walk_sec": res.get("sec", ""), "walk_m": res.get("m", ""),
                     "route_mode": kakao_walk.ROUTE_MODE, "checked_on": today}
        if res["status"] == "OK":
            stats["ok"] += 1
        else:
            stats["failed"].append(f"{rec['name']}({res['status']})")
    return rows, stats


def apply(rec: dict, row: dict | None) -> None:
    """카카오 결과가 있고 좌표가 같으면 걷는 시간을 바꿔 넣습니다. 없으면 직선거리 어림을 그대로 둡니다."""
    if rec.get("lat") is None:
        return
    if row and row.get("status") == "OK" and _same_place(rec, row):
        sec = int(row["walk_sec"])
        rec["walk_min"] = max(1, round(sec / 60))
        rec["walk_route_m"] = int(row["walk_m"])
        rec["walk_source"] = "kakao"
    else:
        rec["walk_source"] = "estimate"
