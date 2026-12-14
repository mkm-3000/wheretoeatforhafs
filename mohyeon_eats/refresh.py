"""공식 API와 공공데이터로 데이터를 다시 확인합니다.

    python -m mohyeon_eats refresh --localdata data/localdata/*.csv

- KAKAO_REST_API_KEY 가 있으면: 학교 반경 안 음식점을 새로 찾고, 기존 가게가 지도에 남아 있는지 봅니다.
- NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 가 있으면: 가게별 최근 블로그 후기 날짜와 '폐업' 언급을 셉니다.
- --localdata 로 인허가 자료(CSV·JSON)를 주면: 영업·휴업·폐업과 유흥·단란주점 여부를 확인합니다.

결과는 data/processed/refresh_report.json 에 저장되고, build 할 때 반영됩니다.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from . import assess


def run(records: list[dict], localdata_paths: list[Path] | None = None, as_of: date | None = None,
        kakao_key: str | None = None, naver_id: str | None = None, naver_secret: str | None = None) -> dict:
    as_of = as_of or date.today()
    report: dict = {"generated": as_of.isoformat(), "kakao": None, "naver": {}, "localdata": {}}

    if kakao_key:
        from .sources import kakao_local
        found = kakao_local.discover(kakao_key)
        known = {r["kakao_id"] for r in records if r.get("kakao_id")}
        report["kakao"] = {
            "checked_on": as_of.isoformat(),
            "new_candidates": [v for k, v in found.items() if k not in known],
            # 이번 점검에서 못 찾은 곳. 검색 누락일 수 있어서 바로 '내려감'으로 보지 않고,
            # 두 번 연속(다음 점검에서도) 못 찾을 때만 delisted로 올립니다(confirm_delisted).
            "missed": [r["kakao_id"] for r in records
                       if r.get("kakao_id") and r["kakao_id"] not in found
                       and not kakao_local.still_listed(kakao_key, r["kakao_id"], r["name"])],
            "delisted": [],
        }

    if naver_id and naver_secret:
        from .sources import naver_blog
        for r in records:
            q = f"{r['name'].split(' ')[0]} 모현"
            items = naver_blog.search(naver_id, naver_secret, q)
            report["naver"][r.get("kakao_id") or r["name"]] = naver_blog.activity(items, r["name"], as_of)
        # 공휴일 영업 여부를 예년 후기로 판단하려고 설날·추석·크리스마스·공휴일 글을 따로 찾아요
        from . import holidays as holidays_mod
        report["naver_holiday"] = {}
        for r in records:
            if r["status"]["code"] in ("closed", "street"):
                continue
            ev = {}
            for kind, word in holidays_mod.KIND_QUERIES.items():
                q = f"{r['name'].split(' ')[0]} 모현 {word}"
                try:
                    items = naver_blog.search(naver_id, naver_secret, q)
                except Exception:
                    items = []
                try:  # 네이버 카페글(동네 카페의 '오늘 OO 열었나요?' 같은 글)도 함께 봐요
                    items += naver_blog.search(naver_id, naver_secret, q, display=50, url=naver_blog.CAFE_URL)
                except Exception:
                    pass
                ev[kind] = naver_blog.holiday_evidence(items, r["name"], kind)
            report["naver_holiday"][r.get("kakao_id") or r["name"]] = ev
        # 카카오맵에 없는 가게는 네이버 지역 검색으로 위치를 찾아 둡니다 (지도·추천 후보에 넣기 위해)
        from .sources import naver_local
        report["naver_local"] = {}
        for r in records:
            if r.get("kakao_id") or r["status"]["code"] in ("closed", "street"):
                continue
            try:
                hit = naver_local.pick(naver_local.search(naver_id, naver_secret, f"{r['name'].split(' ')[0]} 모현"), r["name"])
            except Exception as e:  # 한 가게 실패로 전체 점검을 멈추지 않아요
                hit = {"error": str(e)[:200]}
            report["naver_local"][r["name"]] = hit

    if localdata_paths:
        from .sources import localdata
        rows = localdata.load(localdata_paths)
        # 위치를 아는 가게(이름·건물이 같은 행)로 좌표 변환식을 맞춰 모든 행에 학교까지 거리를 붙입니다
        from . import geo
        pairs = []
        for r in records:
            if r.get("lat") and r.get("address"):
                b = localdata.building_key(r["address"])
                for m in localdata.match(r["name"], r["address"], rows):
                    if m["x"] and m["y"] and localdata.building_key(m["address"]) == b:
                        pairs.append((m["x"], m["y"], r["lat"], r["lon"]))
                        break
        to_wgs = localdata.fit_affine(pairs)
        if to_wgs:
            for row in rows:
                if row["x"] and row["y"]:
                    la, lo = to_wgs(row["x"], row["y"])
                    row["dist_m"] = geo.from_school_m(la, lo)
                    row["lat"], row["lon"] = round(la, 7), round(lo, 7)
        report["coordinate_fit_points"] = len(pairs)
        venues = localdata.adult_venues(rows)
        report["adult_venues"] = venues
        report["license_files"] = [Path(p).name for p in localdata_paths]
        by_building: dict[str, list[dict]] = {}
        for v in venues:
            if v["building"]:
                by_building.setdefault(v["building"], []).append(v)
        report["same_building"] = {}
        for r in records:
            b = localdata.building_key(r.get("address"))
            if b and b in by_building:
                report["same_building"][r.get("kakao_id") or r["name"]] = [
                    {"name": v["name"], "service": v["service"], "address": v["address"]} for v in by_building[b]]
        for r in records:
            # 주소를 모르는 가게(지도에서 못 찾은 곳)는 학교 2.5km 안의 같은 이름만 같은 가게로 봅니다
            limit = None if r.get("address") else 2500
            v = localdata.verdict(localdata.match(r["name"], r.get("address"), rows, limit))
            if v:
                v = {k: val for k, val in v.items() if k != "rows"} | {
                    "matched_names": sorted({x["name"] for x in v["rows"]}),
                    "matched": [{"name": x["name"], "state": x["state"], "closed_on": x["closed_on"],
                                 "address": x["address"].split(" 경기도")[0], "biz_type": x["biz_type"],
                                 "dist_m": x.get("dist_m"), "lat": x.get("lat"), "lon": x.get("lon")} for x in v["rows"]][:5]}
                report["localdata"][r.get("kakao_id") or r["name"]] = v
    return report


def apply_report(records: list[dict], report: dict) -> None:
    """refresh 결과를 각 가게 판단에 덧붙입니다. 공식 인허가 자료가 지도·후기보다 우선합니다."""
    delisted = set((report.get("kakao") or {}).get("delisted") or [])
    for r in records:
        key = r.get("kakao_id") or r["name"]
        hol = (report.get("naver_holiday") or {}).get(key)
        if hol:
            r["holiday_open_blog"] = hol
        nv = (report.get("naver") or {}).get(key)
        if nv:
            r["naver_blog"] = nv
            if nv.get("latest_post") and (not r.get("last_blog") or nv["latest_post"] > r["last_blog"]):
                r["last_blog"] = nv["latest_post"]
            if nv.get("closed_mentions"):
                r.setdefault("mentions", {})["closed"] = (r.get("mentions") or {}).get("closed", 0) + nv["closed_mentions"]
            if r.get("match") not in ("not_found", "street_vendor"):
                r["status"] = assess.status(r, date.fromisoformat(report["generated"]))
        lic_open = ((report.get("localdata") or {}).get(key) or {}).get("state") == "open"
        if key in delisted and not lic_open:  # 공식 인허가 자료상 영업 중이면 지도 검색 누락으로 봅니다
            r["status"] = {"code": "check", "label": "지도에서 내려감 · 확인 필요",
                           "evidence": r["status"]["evidence"] + ["다시 확인했을 때 카카오맵에서 찾을 수 없었어요."]}
        sb = (report.get("same_building") or {}).get(key)
        if sb:
            names = ", ".join(f"{v['name']}({v['service']})" for v in sb)
            r["same_building_adult"] = sb
            r["alcohol"]["evidence"] = r["alcohol"]["evidence"] + [
                f"공식 인허가 자료상 같은 건물에 영업 중인 {names}가 있어요. 이 가게와는 다른 업소예요."]
        ld = (report.get("localdata") or {}).get(key)
        if not ld:
            continue
        r["license"] = ld
        ev = r["status"]["evidence"] + [f"공식 인허가 자료: {ld['label']} (일치한 상호: {', '.join(ld['matched_names'])})"]
        if ld["state"] == "adult_venue":
            r["alcohol"] = {"level": "focused", "label": "유흥·단란주점 · 청소년 출입 불가",
                            "evidence": [f"공식 인허가 자료에 {ld['label']}로 등록돼 있어요."]}
        elif ld["state"] == "closed":
            r["status"] = {"code": "closed", "label": ld["label"], "evidence": ev}
        elif ld["state"] == "paused":
            r["status"] = {"code": "paused", "label": ld["label"], "evidence": ev}
        elif ld["state"] == "open":
            if r["status"]["code"] == "missing":
                r["status"] = {"code": "check", "label": "지도엔 없지만 인허가상 영업 중", "evidence": ev}
            else:
                r["status"]["evidence"] = ev
            if ld.get("alcohol_biz_type"):
                r["alcohol"] = {"level": "focused", "label": f"인허가 업태 '{ld['alcohol_biz_type']}' · 술집으로 봄",
                                "evidence": [f"공식 인허가 자료의 업태가 '{ld['alcohol_biz_type']}'예요."]}


def confirm_delisted(new: dict, old: dict | None) -> dict:
    """지난 점검과 이번 점검에서 연달아 못 찾은 곳만 '지도에서 내려감'으로 확정합니다."""
    kakao = new.get("kakao")
    if not kakao:
        return new
    before = set(((old or {}).get("kakao") or {}).get("missed") or [])
    kakao["delisted"] = [k for k in kakao.get("missed") or [] if k in before]
    return new


LICENSE_KEYS = ("localdata", "adult_venues", "license_files", "same_building", "coordinate_fit_points", "license_generated")


def merge_with_previous(new: dict, old: dict | None) -> dict:
    """이번에 확인하지 않은 부분(키가 없던 API, 넣지 않은 인허가 자료)은 지난 결과를 이어 씁니다.
    그래야 자동 점검에서 일부만 확인해도 앞서 확인한 결과가 지워지지 않아요."""
    if not old:
        return new
    out = dict(new)
    if not new.get("license_files"):
        for k in LICENSE_KEYS:
            if k in old:
                out[k] = old[k]
    if new.get("kakao") is None and old.get("kakao") is not None:
        out["kakao"] = old["kakao"]
    if not new.get("naver") and old.get("naver"):
        out["naver"] = old["naver"]
    if not new.get("naver_holiday") and old.get("naver_holiday"):
        out["naver_holiday"] = old["naver_holiday"]
    if not new.get("naver_local") and old.get("naver_local"):
        out["naver_local"] = old["naver_local"]
    return out


def license_files_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*") if p.suffix.lower() in (".csv", ".json"))


def main(localdata_paths: list[str], localdata_dir: str | None = None) -> Path:
    from .build import OUT, main as build_main
    records = build_main()
    paths = [Path(p) for p in localdata_paths]
    if localdata_dir:
        paths += license_files_in(Path(localdata_dir))
    report = run(records, paths or None, as_of=date.today(),
                 kakao_key=os.environ.get("KAKAO_REST_API_KEY"),
                 naver_id=os.environ.get("NAVER_CLIENT_ID"), naver_secret=os.environ.get("NAVER_CLIENT_SECRET"))
    if paths:
        report["license_generated"] = report["generated"]
    path = OUT / "refresh_report.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    report = merge_with_previous(confirm_delisted(report, old), old)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    update_school_days()
    build_main()
    return path


def update_school_days(today: date | None = None, get=None) -> int:
    """나이스 학사일정에서 외출할 수 있는 날(개교기념일·재량휴업일·전원귀가일 등)을 data/school_days.json 에 적어요.
    실패하면 예전 파일을 그대로 둬요."""
    from datetime import timedelta
    from .sources import neis
    from . import config as cfg
    today = today or date.today()
    path = Path(__file__).resolve().parents[1] / "data" / "school_days.json"
    try:
        kw = {"get": get} if get else {}
        rows = neis.fetch(cfg.NEIS_OFFICE, cfg.NEIS_SCHOOL, today, today + timedelta(days=cfg.NEIS_DAYS_AHEAD),
                          key=os.environ.get("NEIS_API_KEY"), **kw)
    except Exception as e:  # 한 번 실패로 점검 전체를 멈추지 않아요
        print("학사일정을 가져오지 못했어요:", e)
        return -1
    days = neis.outing_days(rows)
    path.write_text(json.dumps({"checked": today.isoformat(), "days": days}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(days)
