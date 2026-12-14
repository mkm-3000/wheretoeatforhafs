"""원자료(data/raw, data/seed_guide.csv)를 읽어 데이터베이스와 웹페이지용 데이터를 만듭니다."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

from . import holidays as holidays_mod
from . import assess, config, geo
from . import walk as walk_mod

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
DOCS = ROOT / "docs"

FACILITY_WORDS = {"단체석", "프라이빗룸", "유아의자", "키즈메뉴", "장애인 시설", "반려동물 동반", "채식 메뉴", "바테이블"}


def _kv_counts(text: str, numeric_tail: bool = True) -> dict:
    out = {}
    for tok in (text or "").split(","):
        tok = tok.strip()
        if not tok:
            continue
        i = len(tok)
        while i > 0 and tok[i - 1].isdigit():
            i -= 1
        if i < len(tok):
            out[tok[:i]] = int(tok[i:])
    return out


def _blog_summary(text: str) -> dict:
    out = {}
    for part in (text or "").split("|"):
        if not part.startswith("#") or ":" not in part:
            continue
        key, _, vals = part[1:].partition(":")
        out[key.strip()] = [v.strip() for v in vals.split(",") if v.strip()]
    return out


def load_details(path: Path) -> dict[str, dict]:
    recs = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        (kid, name, cat, hrs, store, good, menu_s, rating, nrev, kw, last_r, last_b, bsum, mention) = json.loads(line)
        parts = [p.strip() for p in (store or "").split("/") if p.strip()]
        facilities = [p for p in parts if p in FACILITY_WORDS]
        parking = [p for p in parts if p not in FACILITY_WORDS]
        hours_notes = [p for p in (hrs or "").split(";") if p.strip().startswith("※")]
        recs[kid] = {
            "kakao_id": kid,
            "name": name,
            "category": cat,
            "hours": hrs or None,
            "facilities": facilities,
            "parking": "; ".join(parking) or None,
            "good_price_shop": bool(good),
            "menu": menu_s or None,
            # 카카오맵 별점은 쓰지 않아요 (별점은 assess.rate 에서 네이버 플레이스·블로그·사이트 후기로 다시 매겨요)
            "review_keywords": _kv_counts(kw),
            "last_review": last_r,
            "last_blog": last_b,
            "blog_summary": _blog_summary(bsum),
            "mentions": _kv_counts(mention),
            "delivery_suspect": any("요기요" in n for n in hours_notes) and rating is None,
            "kakao_url": f"https://place.map.kakao.com/{kid}",
        }
    return recs


def load_geo(path: Path) -> dict[str, dict]:
    out = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="|"):
            out[row["kakao_id"]] = row
    return out


def load_guide(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def assemble(details: dict, geos: dict, guide: list[dict], as_of=config.DATA_AS_OF,
             community: dict | None = None, walks: dict | None = None) -> list[dict]:
    by_id = {g["kakao_id"]: g for g in guide if g["kakao_id"]}
    community = community or {}
    records = []
    for kid, d in details.items():
        rec = dict(d)
        g = by_id.get(kid)
        rec["source"] = "guide" if g else "discovered"
        rec["match"] = g["match"] if g else "discovered"
        rec["guide"] = {"name": g["guide_name"], "section": g["section"], "note": g["guide_note"]} if g else None
        geo_row = geos.get(kid)
        if geo_row:
            lat, lon = float(geo_row["lat"]), float(geo_row["lon"])
            rec.update({
                "lat": lat, "lon": lon,
                "address": "경기 용인시 처인구 모현읍 " + geo_row["road_address"],
                "tel": geo_row["tel"] or None,
                "kakao_group": geo_row["kakao_group"] or None,
                "pay_options": [p for p in geo_row["pay_keywords"].split(";") if p],
            })
            rec["distance_m"] = geo.from_school_m(lat, lon)
            rec["walk_min"] = geo.walk_minutes(rec["distance_m"])
            walk_mod.apply(rec, (walks or {}).get(kid))
        if kid in community:
            rec["community"] = community[kid]
        records.append(assess.enrich(rec, as_of))
    for g in guide:
        if g["kakao_id"]:
            continue
        rec = {"kakao_id": None, "name": g["guide_name"], "source": "guide", "match": g["match"],
               "guide": {"name": g["guide_name"], "section": g["section"], "note": g["guide_note"]}}
        records.append(assess.enrich(rec, as_of))
    records.sort(key=lambda r: (r.get("distance_m") is None, r.get("distance_m") or 0, r["name"]))
    return records


FLAT_COLUMNS = [
    "kakao_id", "name", "source", "category", "address", "tel", "lat", "lon", "distance_m", "walk_min", "walk_source", "walk_route_m",
    "status_code", "status_label", "capacity_level", "capacity_label", "alcohol_level", "alcohol_label",
    "est_per_person", "price_band", "weekday_close", "closed_days", "hours", "rating", "rating_evidence",
    "last_review", "last_blog", "community_reviews", "community_rating", "facilities", "parking", "pay_options", "good_price_shop", "guide_section",
    "guide_note", "kakao_url",
]


def flatten(r: dict) -> dict:
    return {
        "kakao_id": r.get("kakao_id"), "name": r["name"], "source": r["source"],
        "category": r.get("category"), "address": r.get("address"), "tel": r.get("tel"),
        "lat": r.get("lat"), "lon": r.get("lon"), "distance_m": r.get("distance_m"), "walk_min": r.get("walk_min"),
        "walk_source": r.get("walk_source"), "walk_route_m": r.get("walk_route_m"),
        "status_code": r["status"]["code"], "status_label": r["status"]["label"],
        "capacity_level": r["capacity"]["level"], "capacity_label": r["capacity"]["label"],
        "alcohol_level": r["alcohol"]["level"], "alcohol_label": r["alcohol"]["label"],
        "est_per_person": r["estimate"]["per_person"], "price_band": r["estimate"]["band"],
        "weekday_close": r.get("weekday_close"), "closed_days": r.get("closed_days"), "hours": r.get("hours"),
        "rating": r.get("rating_combined"), "rating_evidence": " / ".join(r.get("rating_sources") or []),
        "last_review": r.get("last_review"), "last_blog": r.get("last_blog"),
        "community_reviews": (r.get("community") or {}).get("count", 0),
        "community_rating": (r.get("community") or {}).get("rating_avg"),
        "facilities": ", ".join(r.get("facilities") or []), "parking": r.get("parking"),
        "pay_options": ", ".join(r.get("pay_options") or []), "good_price_shop": int(bool(r.get("good_price_shop"))),
        "guide_section": (r.get("guide") or {}).get("section"), "guide_note": (r.get("guide") or {}).get("note"),
        "kakao_url": r.get("kakao_url"),
    }


def write_csv(records: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FLAT_COLUMNS)
        w.writeheader()
        for r in records:
            w.writerow(flatten(r))


def write_sqlite(records: list[dict], path: Path) -> None:
    from . import menu as menu_mod

    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    cols = ", ".join(f'"{c}"' for c in FLAT_COLUMNS)
    con.execute(f"CREATE TABLE restaurants (id INTEGER PRIMARY KEY, {cols})")
    con.execute("CREATE TABLE menu_items (restaurant_id INTEGER, name TEXT, price INTEGER)")
    con.execute("CREATE TABLE review_keywords (restaurant_id INTEGER, keyword TEXT, votes INTEGER)")
    con.execute("CREATE TABLE evidence (restaurant_id INTEGER, aspect TEXT, text TEXT)")
    for i, r in enumerate(records, 1):
        flat = flatten(r)
        con.execute(f"INSERT INTO restaurants VALUES (?, {', '.join('?' for _ in FLAT_COLUMNS)})",
                    [i] + [flat[c] for c in FLAT_COLUMNS])
        for it in menu_mod.parse(r.get("menu")):
            con.execute("INSERT INTO menu_items VALUES (?,?,?)", (i, it.name, it.price))
        for k, v in (r.get("review_keywords") or {}).items():
            con.execute("INSERT INTO review_keywords VALUES (?,?,?)", (i, k, v))
        for aspect in ("status", "capacity", "alcohol"):
            for t in r[aspect]["evidence"]:
                con.execute("INSERT INTO evidence VALUES (?,?,?)", (i, aspect, t))
        con.execute("INSERT INTO evidence VALUES (?,?,?)", (i, "price", r["estimate"]["method"]))
    con.execute("""CREATE VIEW club_dinner_candidates AS
        SELECT name, category, walk_min, est_per_person, capacity_label, weekday_close, status_label, tel
        FROM restaurants
        WHERE status_code IN ('active','likely') AND alcohol_level != 'focused'
          AND capacity_level IN ('confirmed','likely')
        ORDER BY walk_min""")
    con.commit()
    con.close()


def page_payload(records: list[dict], report: dict | None = None) -> dict:
    report = report or {}
    return {
        "adult_venues": report.get("adult_venues") or [],
        "license_checked": (report.get("license_generated") or report.get("generated")) if report.get("license_files") else None,
        "license_kinds": sorted({k for f in report.get("license_files") or [] for k in ("유흥주점", "단란주점", "일반음식점", "휴게음식점") if k in f}),
        "generated": config.DATA_AS_OF.isoformat(),
        "school": {"name": config.SCHOOL_NAME, "lat": config.SCHOOL_LAT, "lon": config.SCHOOL_LON},
        "default_budget": config.DEFAULT_BUDGET_PER_PERSON,
        "bab_budget": config.BAB_BUDGET_PER_PERSON,
        "min_budget": config.MIN_BUDGET_PER_PERSON,
        "weights": config.Weights().__dict__,
        "food_types": config.FOOD_TYPES,
        "holidays": holidays_mod.load(),
        "school_days": (json.loads((ROOT / "data" / "school_days.json").read_text(encoding="utf-8")).get("days", [])
                        if (ROOT / "data" / "school_days.json").exists() else []),
        "group_types": list(config.GROUP_TYPES), "bab_types": list(config.BAB_TYPES),
        "restaurants": records,
    }


def write_page_data(records: list[dict], docs: Path, report: dict | None = None) -> None:
    payload = json.dumps(page_payload(records, report), ensure_ascii=False, separators=(",", ":"))
    (docs / "data.js").write_text("window.MOHYEON_DATA=" + payload + ";\n", encoding="utf-8")
    template = (docs / "index.html").read_text(encoding="utf-8")
    scorer = (docs / "score.js").read_text(encoding="utf-8")
    import re
    tag = lambda name: re.compile(r'<script src="' + re.escape(name) + r'(\?v=[^"]*)?"></script>')  # ?v=… 버전 표시 포함
    standalone = tag("data.js").sub(lambda m: "<script>window.MOHYEON_DATA=" + payload.replace("</", "<\\/") + ";</script>", template)
    standalone = tag("score.js").sub(lambda m: "<script>" + scorer + "</script>", standalone)
    cfg = docs / "config.js"
    if cfg.exists():
        conf = cfg.read_text(encoding="utf-8")
        standalone = tag("config.js").sub(lambda m: "<script>" + conf + "</script>", standalone)
    (OUT / "standalone.html").write_text(standalone, encoding="utf-8")


MANUAL_LABELS = {"closed": "폐업", "paused": "휴업", "open": "영업 중"}


def apply_manual(records: list[dict], path: Path) -> int:
    """사람이 직접 확인한 상태(data/manual_status.csv)를 마지막에 덮어씁니다. 지도·인허가 자료보다 우선해요."""
    if not path.exists():
        return 0
    n = 0
    for row in load_guide(path):
        for r in records:
            if row["name"] in (r["name"], (r.get("guide") or {}).get("name")):
                code = {"closed": "closed", "paused": "paused", "open": "active"}[row["status"]]
                label = f"{MANUAL_LABELS[row['status']]} ({row['source']}, {row['date']})"
                ev = r["status"]["evidence"] + [f"{row['date']} {row['source']}: {row['note']}"]
                r["status"] = {"code": code, "label": label, "evidence": ev}
                r["manual_status"] = row
                n += 1
    return n


def apply_manual_hours(records: list[dict], path: Path) -> int:
    """사람이 직접 확인한 영업시간(data/manual_hours.csv)으로 덮어써요. 형식은 hours.parse 와 같아요."""
    if not path.exists():
        return 0
    n = 0
    for row in load_guide(path):
        for r in records:
            if row["name"] in (r["name"], (r.get("guide") or {}).get("name")):
                r["hours"] = row["hours"]
                r["hours_source"] = f"{row['source']}, {row['date']}"
                n += 1
    return n


def place_unmapped(records: list[dict], path: Path, report: dict | None = None, as_of=config.DATA_AS_OF,
                   community: dict | None = None, walks: dict | None = None) -> int:
    """카카오맵에 없지만 영업 중인 가게를 지도·추천 후보에 넣습니다.

    위치는 ① data/manual_places.csv(사람이 확인한 값) ② 네이버 지역 검색 ③ 공식 인허가 자료 좌표 순서로 찾아요.
    manual_places.csv 에 영업시간·메뉴를 적으면 자리·가격·영업시간 판단에도 써요.
    """
    import hashlib
    from urllib.parse import quote
    manual = {row["name"]: row for row in load_guide(path)} if path.exists() else {}
    report = report or {}
    n = 0
    for r in records:
        if r.get("kakao_id") or r["status"]["code"] not in ("active", "likely"):
            continue
        m = manual.get(r["name"]) or {}
        nl = (report.get("naver_local") or {}).get(r["name"]) or {}
        lic = next((x for x in (r.get("license") or {}).get("matched") or [] if x.get("lat")), {})
        if m.get("lat"):
            lat, lon, src = float(m["lat"]), float(m["lon"]), m.get("source") or "직접 확인"
        elif nl.get("lat"):
            lat, lon, src = nl["lat"], nl["lon"], "네이버 지역 검색"
        elif lic:
            lat, lon, src = lic["lat"], lic["lon"], "공식 인허가 자료 좌표"
        else:
            continue
        status, manual_status, guide, lic_info = r["status"], r.get("manual_status"), r.get("guide"), r.get("license")
        base = {k: v for k, v in r.items() if k not in ("status", "capacity", "alcohol", "estimate")}
        base.update({
            "lat": lat, "lon": lon, "match": "placed",
            "address": m.get("address") or nl.get("address") or (lic.get("address") if lic else None) or r.get("address"),
            "category": m.get("category") or nl.get("category") or r.get("category"),
            "tel": m.get("tel") or nl.get("tel") or r.get("tel"),
            "hours": m.get("hours") or r.get("hours"),
            "menu": m.get("menu") or r.get("menu"),
            "facilities": r.get("facilities") or [], "mentions": r.get("mentions") or {},
        })
        base["distance_m"] = geo.from_school_m(lat, lon)
        base["walk_min"] = geo.walk_minutes(base["distance_m"])
        base["walk_source"] = "estimate"
        map_id = "n" + hashlib.md5(r["name"].encode()).hexdigest()[:10]
        walk_mod.apply(base, (walks or {}).get(map_id))  # 카카오 도보 길찾기로 잰 값이 있으면 써요
        if (community or {}).get(map_id):
            base["community"] = community[map_id]
        new = assess.enrich(base, as_of)
        new.update({"status": status, "guide": guide, "license": lic_info, "location_source": src,
                    "map_id": map_id,
                    "map_url": nl.get("link") or f"https://map.naver.com/p/search/{quote(r['name'] + ' 모현')}"})
        if manual_status:
            new["manual_status"] = manual_status
        r.clear()
        r.update(new)
        n += 1
    return n


def apply_holiday_sources(records: list[dict], kakao_path: Path, naver_place_path: Path) -> None:
    """공휴일 영업 근거를 모아요: 네이버 블로그·카페글(월간 점검), 카카오맵 후기(작성일이 예년 공휴일인 방문 후기와
    '휴무' 언급, data/kakao_holiday.json), 영업 안내(카카오맵 영업정보 문구, 직접 확인한 네이버 플레이스 안내)."""
    kakao = json.loads(kakao_path.read_text(encoding="utf-8")) if kakao_path.exists() else {}
    naver_notes = {}
    if naver_place_path.exists():
        for row in load_guide(naver_place_path):
            if (row.get("holiday_note") or "").strip():
                naver_notes[row["name"]] = row["holiday_note"]
    kakao.pop("_about", None)
    for r in records:
        k = kakao.get(r.get("kakao_id") or "", {})
        r["holiday_open"] = holidays_mod.merge_evidence(("블로그·카페", r.get("holiday_open_blog")),
                                                        ("카카오 후기", {kk: v for kk, v in k.items() if kk in holidays_mod.KIND_LABELS}))
        notes = [("카카오맵", n) for n in holidays_mod.kakao_notes(k.get("kakao_info") or {})]
        if r["name"] in naver_notes:
            notes.append(("네이버 플레이스", naver_notes[r["name"]]))
        r["holiday_rule"] = holidays_mod.rules_from(notes)


def apply_naver_place(records: list[dict], path: Path) -> int:
    """사람이 네이버 플레이스에서 직접 확인한 별점(data/naver_place.csv)을 붙입니다."""
    if not path.exists():
        return 0
    n = 0
    for row in load_guide(path):
        if not (row.get("star") or "").strip():
            continue
        for r in records:
            if row["name"] in (r["name"], (r.get("guide") or {}).get("name")):
                r["naver_place"] = {"star": float(row["star"]), "count": int(row.get("count") or 0),
                                    "checked": row.get("checked") or None}
                n += 1
    return n


def main() -> list[dict]:
    OUT.mkdir(parents=True, exist_ok=True)
    # 기본 수집본(2026-12-11)에 밥약용 카페·양식집 추가분(…_bab) 등 같은 형식의 파일을 모두 합쳐요
    details, geos = {}, {}
    for p in sorted(RAW.glob("kakao_details_*.jsonl")):
        details.update(load_details(p))
    for p in sorted(RAW.glob("kakao_geo_*.psv")):
        geos.update(load_geo(p))
    guide = load_guide(ROOT / "data" / "seed_guide.csv")
    from . import community as community_mod
    community = community_mod.summarize(community_mod.load_reviews())
    records = assemble(details, geos, guide, community=community, walks=walk_mod.load())
    refresh_path = OUT / "refresh_report.json"
    report = None
    if refresh_path.exists():
        from .refresh import apply_report
        report = json.loads(refresh_path.read_text(encoding="utf-8"))
        apply_report(records, report)
    apply_manual(records, ROOT / "data" / "manual_status.csv")
    apply_manual_hours(records, ROOT / "data" / "manual_hours.csv")
    place_unmapped(records, ROOT / "data" / "manual_places.csv", report, community=community, walks=walk_mod.load())
    apply_naver_place(records, ROOT / "data" / "naver_place.csv")
    apply_holiday_sources(records, ROOT / "data" / "kakao_holiday.json", ROOT / "data" / "naver_place.csv")
    stats = assess.blog_stats(records)
    for r in records:
        r.setdefault("map_id", r.get("kakao_id"))
        r.setdefault("map_url", r.get("kakao_url"))
        r["meat"] = assess.is_meat(r)
        r["food_type"] = assess.food_type(r)
        r["solo_meal"] = assess.solo_meal(r)
        r["mood"] = assess.mood(r)
        if r.get("naver_blog") and r.get("match") not in ("not_found", "street_vendor"):
            r["capacity"] = assess.capacity(r)  # 블로그의 단체·좁다 언급까지 반영
        r.update(assess.rate(r, stats))
    community_mod.write_issue_templates(records)
    (OUT / "restaurants.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    write_csv(records, OUT / "restaurants.csv")
    write_sqlite(records, OUT / "mohyeon_eats.sqlite")
    if (DOCS / "index.html").exists():
        write_page_data(records, DOCS, report)
    return records


if __name__ == "__main__":
    recs = main()
    print(f"{len(recs)}곳을 정리했어요 → {OUT}")
