"""판단 규칙이 의도대로 동작하는지 확인하는 테스트. 실행: python -m unittest -v"""

import json
import unittest
from datetime import date
from pathlib import Path

from mohyeon_eats import assess, build, config, geo, hours, menu, recommend
from mohyeon_eats.sources import data_go_kr, kakao_local, localdata, naver_blog

AS_OF = date(2026, 12, 11)


class HoursTest(unittest.TestCase):
    def test_parse_groups_and_breaks(self):
        s = hours.parse("월화수목금토 11:30-21:00; 일 휴무; BT 14:30-17:00; LO 20:00")
        self.assertEqual(s.closed_days(), ["일"])
        self.assertTrue(s.open_during("금", hours.to_minutes("18:00"), 120))
        self.assertFalse(s.open_during("금", hours.to_minutes("14:00"), 60), "쉬는 시간과 겹침")
        self.assertFalse(s.open_during("일", hours.to_minutes("18:00"), 60), "정기 휴무")
        self.assertFalse(s.open_during("금", hours.to_minutes("20:30"), 30), "주문 마감 이후")

    def test_past_midnight(self):
        s = hours.parse("월화수목금토일 11:30-01:00")
        self.assertTrue(s.open_during("금", hours.to_minutes("22:00"), 150))
        self.assertEqual(hours.fmt(s.weekday_close()), "다음 날 01:00")

    def test_unknown_and_unregistered(self):
        self.assertIsNone(hours.parse("월화수목금토 11:30-21:00; 일 ?").open_during("일", 1080, 60))
        self.assertFalse(hours.parse("").registered)
        self.assertIsNone(hours.parse("").open_during("금", 1080, 60))


class MenuTest(unittest.TestCase):
    def test_servings(self):
        self.assertEqual(menu.servings("닭도리탕 (대)", 48000), 3.5)
        self.assertEqual(menu.servings("곤드레가마솥밥(2인이상)", 15000), 1.0)
        self.assertEqual(menu.servings("맵닭(2~3인분)", 19000), 2.5)
        self.assertEqual(menu.servings("김치찌개", 9000), 1.0)

    def test_meat_uses_cheapest_serving(self):
        items = menu.parse("갈매기살 (200g)=12000;삼겹살 (200g)=9500;벌집껍데기 (200g)=12000")
        est = menu.estimate_per_person("육류,고기", items)
        self.assertEqual(est.per_person, 19000)  # 9500 × 1.5(300g) + 4500 = 18750 → 500원 단위 올림

    def test_kg_is_converted_to_200g(self):
        it = menu.MenuItem("돼지한마리수제양념갈비(1kg)", 65000)
        self.assertAlmostEqual(menu.meat_serving_price(it), 13000)

    def test_weight_priced_is_skipped(self):
        est = menu.estimate_per_person("중국요리", menu.parse("마라탕(100g)=1600;마라상궈(100g)=3000"))
        self.assertIsNone(est.per_person)

    def test_no_menu(self):
        self.assertIsNone(menu.estimate_per_person("한식", []).per_person)


class GeoTest(unittest.TestCase):
    def test_distance_and_walk(self):
        d = geo.from_school_m(37.33659656, 127.25159266)  # 리오브리또
        self.assertTrue(800 <= d <= 850, d)
        self.assertEqual(geo.walk_minutes(700), 14)


def _rec(**kw):
    base = {"name": "테스트식당", "category": "찌개,전골", "hours": "월화수목금토일 11:00-22:00",
            "menu": "김치찌개=9000;제육볶음=10000", "rating": 4.5, "rating_count": 10,
            "last_review": "2026-11-01", "last_blog": None, "facilities": [], "blog_summary": {},
            "mentions": {}, "match": "discovered", "distance_m": 700, "walk_min": 14}
    base.update(kw)
    return assess.enrich(base, AS_OF)


class AssessTest(unittest.TestCase):
    def test_status_levels(self):
        self.assertEqual(_rec()["status"]["code"], "active")
        self.assertEqual(_rec(last_review="2025-06-01")["status"]["code"], "likely")
        self.assertEqual(_rec(last_review="2023-01-01")["status"]["code"], "check")
        self.assertEqual(_rec(hours="")["status"]["code"], "likely")
        self.assertEqual(_rec(mentions={"closed": 1})["status"]["code"], "active")  # 한 건 + 최근 글 → 일시 휴무로 봄
        self.assertEqual(_rec(mentions={"closed": 2})["status"]["code"], "check")
        self.assertEqual(_rec(mentions={"closed": 1}, last_review="2026-06-01")["status"]["code"], "check")
        self.assertEqual(assess.enrich({"name": "x", "match": "not_found"}, AS_OF)["status"]["code"], "missing")

    def test_capacity_evidence(self):
        self.assertEqual(_rec(facilities=["단체석"])["capacity"]["level"], "confirmed")
        self.assertEqual(_rec(blog_summary={"방문 목적": ["단체 회식"]})["capacity"]["level"], "confirmed")
        self.assertEqual(_rec(mentions={"group": 2})["capacity"]["level"], "likely")
        self.assertEqual(_rec(mentions={"cramped": 2})["capacity"]["level"], "caution")
        self.assertEqual(_rec(delivery_suspect=True)["capacity"]["level"], "unlikely")
        self.assertEqual(_rec()["capacity"]["level"], "unknown")

    def test_alcohol(self):
        self.assertEqual(_rec(category="호프,요리주점")["alcohol"]["level"], "focused")
        self.assertEqual(_rec(category="곱창,막창")["alcohol"]["level"], "common")
        self.assertEqual(_rec()["alcohol"]["level"], "low")

    def test_score_excludes_closed_hours_and_bars(self):
        r = _rec(hours="월화수목금토일 11:00-15:00")
        self.assertFalse(assess.score(r, 6, "금", "18:00")["eligible"])
        bar = _rec(category="호프,요리주점")
        self.assertFalse(assess.score(bar, 6, "금", "18:00")["eligible"])

    def test_budget_changes_score(self):
        r = _rec(menu="불고기정식(1인)=18000;특선 1인 세트=20000", facilities=["단체석"])
        cheap = assess.score(r, 6, "금", "18:00", budget=12000)
        rich = assess.score(r, 6, "금", "18:00", budget=25000)
        self.assertLess(cheap["score"], rich["score"])

    def test_default_budget_and_no_alcohol_penalty(self):
        r = _rec(category="곱창,막창", menu="야채곱창=12000", facilities=["단체석"])
        default = assess.score(r, 6, "금", "18:00")
        explicit = assess.score(r, 6, "금", "18:00", budget=config.DEFAULT_BUDGET_PER_PERSON)
        self.assertEqual(default["score"], explicit["score"])
        plain = assess.score({**r, "alcohol": {**r["alcohol"], "level": "low"}}, 6, "금", "18:00")
        self.assertEqual(default["score"], plain["score"])  # 술 손님 흔한 업종도 감점 없이 주의 표시만
        self.assertTrue(any("술" in c for c in default["cautions"]))

    def test_is_meat(self):
        self.assertTrue(assess.is_meat(_rec(category="육류,고기")))
        self.assertTrue(assess.is_meat(_rec(category="갈비", menu="돼지갈비 (250g)=15000")))
        self.assertFalse(assess.is_meat(_rec(category="갈비", menu="갈비탕=12000;냉면=9000")))  # 갈비탕집
        self.assertTrue(assess.is_meat({**_rec(category=None), "guide": {"section": "고깃집"}}))
        self.assertFalse(assess.is_meat(_rec(category="곱창,막창")))
        self.assertFalse(assess.is_meat(_rec(category="해물,생선")))
        self.assertFalse(assess.is_meat(_rec(category="육류,고기", name="장어구이 명가")))
        self.assertFalse(assess.is_meat(_rec(category="닭요리")))
        self.assertFalse(assess.is_meat(_rec(category="한식")))

    def test_small_party_estimate(self):
        items = menu.parse("닭볶음탕(대)=48000;닭볶음탕(중)=35000;제육볶음(소)=18000;된장찌개=8000")
        six = menu.estimate_per_person("한식", items, 6).per_person
        two = menu.estimate_per_person("한식", items, 2)
        self.assertNotEqual(six, two.per_person)
        self.assertIn("2명 기준", two.method)
        meat = menu.parse("삼겹살 (200g)=15000;한우 등심(200g)=45000")
        self.assertEqual(menu.estimate_per_person("육류,고기", meat, 2).per_person,
                         menu.estimate_per_person("육류,고기", meat, 6).per_person)  # 고깃집은 인원과 무관

    def test_bab_mode(self):
        r = _rec(category="곱창,막창", menu="야채곱창=12000", facilities=["단체석"])
        group = assess.score(r, 2, "금", "18:00", 90, 12000)
        bab = assess.score(r, 2, "금", "18:00", 90, 12000, mode="bab")
        self.assertLess(bab["score"], group["score"])  # 술 손님 많은 곳은 밥약에서 조금 낮춰요
        tight = _rec(mentions={"cramped": 3})
        gap_group = assess.score(_rec(), 6, "금", "18:00")["score"] - assess.score(tight, 6, "금", "18:00")["score"]
        gap_bab = assess.score(_rec(), 2, "금", "18:00", mode="bab")["score"] - assess.score(tight, 2, "금", "18:00", mode="bab")["score"]
        self.assertLess(gap_bab, gap_group)  # 2명이면 매장 크기는 덜 중요

    def test_bab_prefers_western_and_cafes_are_separate(self):
        recs = build.main()
        names = {r["name"] for r in recs}
        self.assertTrue({"보나리체타", "당신", "노옥다"} <= names)
        self.assertEqual(next(r for r in recs if r["name"] == "노옥다")["food_type"], "cafe")
        self.assertEqual(next(r for r in recs if r["name"] == "보나리체타")["food_type"], "western")
        bab = recommend.rank(recs, 2, "금", "18:00", 90, 20000, max_walk=20, mode="bab")
        self.assertTrue(all(x["food_type"] != "cafe" for x in bab))
        n = sum(x["type_priority"] and x["fit"] for x in bab)
        self.assertTrue(n and all(x["food_type"] == "western" for x in bab[:n]))
        cafes = recommend.rank(recs, 2, "금", "19:30", 60, 10000, max_walk=20, mode="bab", cafes=True)
        self.assertTrue(cafes and all(x["food_type"] == "cafe" for x in cafes))
        meat = next(r for r in recs if r["name"] == "철뚝집 모현외대점")
        self.assertLess(assess.score(meat, 2, "금", "18:00", 90, 20000, mode="bab")["score"],
                        assess.score(meat, 2, "금", "18:00", 90, 20000)["score"])

    def test_closing_room(self):
        r = _rec(hours="월화수목금토일 11:00-21:00; BT 15:00-17:00; LO 20:30")
        ok = assess.score(r, 6, "금", "18:00")
        self.assertIn("21:00 마감까지 3시간 여유", ok["reasons"])
        tight = assess.score(r, 6, "금", "19:30")
        self.assertTrue(tight["eligible"] and any("1시간 30분 안에 끝내야" in c for c in tight["cautions"]))
        self.assertLess(tight["score"], ok["score"])
        self.assertTrue(any("주문 마감이 20:30" in c for c in tight["cautions"]))
        lunch = assess.score(r, 6, "금", "14:00")
        self.assertTrue(any("15:00 쉬는 시간 시작" in c for c in lunch["cautions"]))
        self.assertFalse(assess.score(r, 6, "금", "16:00")["eligible"])  # 쉬는 시간
        self.assertFalse(assess.score(r, 6, "금", "20:45")["eligible"])  # 주문 마감 뒤
        late = assess.score(_rec(hours="월화수목금토일 11:00-21:00"), 2, "금", "20:40", mode="bab")
        self.assertTrue(any("다른 곳을 추천" in c for c in late["cautions"]))
        self.assertTrue(any("1시간 30분 여유" in x for x in assess.score(r, 2, "금", "19:30", mode="bab")["reasons"]))

    def test_holiday_judgement(self):
        from mohyeon_eats import holidays
        from mohyeon_eats.sources import naver_blog
        items = [{"title": "보나리체타 크리스마스 데이트", "description": "모현 보나리체타 크리스마스에도 영업해서 다녀왔어요"},
                 {"title": "모현 보나리체타", "description": "크리스마스 이브 웨이팅"},
                 {"title": "노옥다 크리스마스 휴무", "description": "노옥다는 크리스마스 휴무예요"}]
        self.assertEqual(naver_blog.holiday_evidence(items, "보나리체타", "christmas"), {"open": 2, "closed": 0})
        self.assertEqual(naver_blog.holiday_evidence(items, "노옥다", "christmas"), {"open": 0, "closed": 1})
        r = _rec()
        base = assess.score(r, 6, "금", "18:00")["score"]
        opened = assess.score({**r, "holiday_open": {"christmas": {"open": 2, "closed": 0}}}, 6, "금", "18:00", holiday="christmas")
        self.assertEqual(opened["score"], base)
        self.assertIn("예년 성탄절에도 영업한 후기 2건", opened["reasons"])
        shut = assess.score({**r, "holiday_open": {"christmas": {"open": 0, "closed": 1}}}, 6, "금", "18:00", holiday="christmas")
        self.assertLess(shut["score"], base * 0.6)
        mixed = assess.score({**r, "holiday_open": {"christmas": {"open": 2, "closed": 2}}}, 6, "금", "18:00", holiday="christmas")
        self.assertTrue(any("엇갈려요" in c for c in mixed["cautions"]) and shut["score"] < mixed["score"] < base)
        unknown = assess.score(r, 6, "금", "18:00", holiday="chuseok")
        self.assertEqual(unknown["score"], base)  # 예년 후기가 없으면 표시도 감점도 하지 않아요
        self.assertFalse(any("추석" in c for c in unknown["cautions"] + unknown["reasons"]))
        self.assertTrue(len(holidays.load()) >= 20)

    def test_holiday_rules_from_notices(self):
        from mohyeon_eats import holidays
        notes = holidays.kakao_notes({"off": "매주 일요일, 1월1일, 설전날, 설당일, 설다음날, 어린이날, 성탄절",
                                      "holiday_hours": "공휴일 12:00 ~ 24:00"})
        rules = holidays.rules_from([("카카오맵", n) for n in notes] + [("네이버 플레이스", "추석 당일 휴무")])
        self.assertEqual(rules["seollal"]["state"], "closed")
        self.assertEqual(rules["seollal"]["note"], "설전날·설당일·설다음날 휴무")
        self.assertEqual(rules["holiday"]["state"], "open")
        self.assertEqual(rules["chuseok"]["src"], "네이버 플레이스")
        r = {**_rec(), "holiday_rule": rules}
        base = assess.score(_rec(), 6, "금", "18:00")["score"]
        kids = assess.score(r, 6, "금", "18:00", holiday="holiday", holiday_name="어린이날")
        self.assertLess(kids["score"], base * 0.4)  # 어린이날은 휴무 목록에 있어요
        other = assess.score(r, 6, "금", "18:00", holiday="holiday", holiday_name="한글날")
        self.assertIn("영업 안내(카카오맵): 공휴일 12:00 - 24:00 정상 영업", other["reasons"])
        self.assertEqual(holidays.parse_note("월요일 휴무, 공휴일 정상영업"), {"holiday": "open"})

    def test_lunch_price(self):
        r = _rec(category="육류,고기", menu="냉동삼겹살=11000;점심메뉴-숯불돼지불백=9000")
        self.assertEqual(assess.estimate_for(r, 2, "12:00"), 10000)
        self.assertEqual(assess.estimate_for(r, 2, "18:00"), r["estimate"]["per_person"])

    def test_food_types(self):
        self.assertEqual(assess.food_type(_rec(category="육류,고기")), "meat")
        self.assertEqual(assess.food_type(_rec(category="치킨")), "chicken")
        self.assertEqual(assess.food_type(_rec(category="떡볶이")), "tteok")
        self.assertEqual(assess.food_type(_rec(category="분식", menu="떡볶이=4000;순대=4000")), "tteok")
        self.assertIsNone(assess.food_type(_rec(category="분식", menu="김밥=3000")))
        r = _rec(category="치킨")
        self.assertFalse(assess.type_priority(r, ("meat",)))
        self.assertTrue(assess.type_priority(r, ("meat", "chicken")))

    def test_space_only_penalizes_cramped(self):
        self.assertEqual(_rec()["capacity"]["level"], "unknown")  # 정보가 없으면 보통으로 봐요
        self.assertEqual(_rec(mentions={"cramped": 3})["capacity"]["level"], "caution")
        self.assertEqual(_rec(facilities=["단체석"])["capacity"]["level"], "confirmed")
        plain = assess.score(_rec(), 6, "금", "18:00")["score"]
        tight = assess.score(_rec(mentions={"cramped": 3}), 6, "금", "18:00")["score"]
        self.assertLess(tight, plain)

    def test_rating_ignores_kakao_and_blends_naver(self):
        r = _rec()  # _rec 에는 카카오 별점 4.5가 들어 있지만 쓰지 않아요
        self.assertIsNone(r["rating_combined"])
        place = assess.rate({**r, "naver_place": {"star": 4.6, "count": 40, "checked": "2026-12-12"}})
        self.assertTrue(4.4 <= place["rating_combined"] <= 4.6)
        few = assess.rate({**r, "naver_place": {"star": 5.0, "count": 3}})
        self.assertLess(few["rating_combined"], 4.7)  # 참여가 적으면 기준 별점 쪽으로 끌려와요
        blog = assess.rate({**r, "naver_blog": {"positive_posts": 2, "negative_posts": 8}})
        self.assertLess(blog["rating_combined"], config.RATING_PRIOR)
        self.assertTrue(any("블로그" in x for x in blog["rating_sources"]))

    def test_blog_polarity_and_relative_rating(self):
        from mohyeon_eats.sources import naver_blog
        self.assertEqual(naver_blog.polarity("인생 삼겹살, 또 갈 거예요"), 2)
        self.assertEqual(naver_blog.polarity("고기가 맛있고 친절해요"), 1)
        self.assertEqual(naver_blog.polarity("모현 맛집 추천"), 0)  # 습관적인 제목 말은 세지 않아요
        self.assertEqual(naver_blog.polarity("맛있는데 좀 비싸요"), 0)
        self.assertEqual(naver_blog.polarity("고기가 질기고 별로"), -1)
        self.assertEqual(naver_blog.polarity("불친절하고 최악"), -2)
        recs = [{"naver_blog": {"polarity_sum": s, "polarity_posts": n}} for s, n in
                ((30, 20), (22, 20), (20, 20), (18, 20), (10, 20), (25, 20), (5, 20))]
        stats = assess.blog_stats(recs)
        stars = [assess.blog_star(r["naver_blog"], stats)[0] for r in recs]
        self.assertGreater(stars[0], 4.4)   # 강한 칭찬이 많은 곳
        self.assertLess(stars[-1], 3.6)     # 평가가 미지근한 곳
        self.assertGreater(max(stars) - min(stars), 1.0)  # 4점대에 몰리지 않아요
        few = assess.blog_star({"polarity_sum": 6, "polarity_posts": 3}, stats)[0]
        self.assertLess(few, stars[0])      # 글이 적으면 평균 쪽으로 끌려와요

    def test_meat_first_ranking(self):
        from mohyeon_eats import recommend
        recs = json.loads((build.ROOT / "data" / "processed" / "restaurants.json").read_text(encoding="utf-8"))
        ranked = recommend.rank(recs, 6, "금", "18:00")
        flags = [x["type_priority"] and x["fit"] for x in ranked]
        self.assertTrue(any(flags))
        n = sum(flags)
        self.assertTrue(all(flags[:n]) and not any(flags[n:]))  # 고깃집 묶음이 맨 위에 모여 있음
        top = ranked[:n]
        self.assertEqual([x["walk_min"] for x in top], sorted(x["walk_min"] for x in top))  # 묶음 안은 가까운 순
        plain = recommend.rank(recs, 6, "금", "18:00", meat_first=False)
        self.assertEqual([x["score"] for x in plain], sorted([x["score"] for x in plain], reverse=True))
        self.assertEqual(sorted(x["name"] for x in ranked), sorted(x["name"] for x in plain))


class PlacementTest(unittest.TestCase):
    def test_hoga_grill_is_placed_and_ranked(self):
        recs = build.main()
        r = next(x for x in recs if x["name"] == "호가그릴")
        self.assertIsNone(r.get("kakao_id"))
        self.assertTrue(r["map_id"].startswith("n") and r["lat"] and r["lon"])
        self.assertEqual(r["status"]["code"], "active")
        self.assertTrue(r["meat"])
        self.assertIn("naver", r["map_url"])
        ranked = recommend.rank(recs, 6, "금", "18:00", max_walk=20)
        self.assertIn("호가그릴", [x["name"] for x in ranked if x["type_priority"]])
        both = recommend.rank(recs, 6, "금", "18:00", max_walk=20, first_types=("meat", "chicken"))
        n = sum(x["type_priority"] and x["fit"] for x in both)
        self.assertTrue({x["food_type"] for x in both[:n]} <= {"meat", "chicken"} and "chicken" in {x["food_type"] for x in both[:n]})

    def test_naver_local_pick(self):
        from mohyeon_eats.sources import naver_local
        items = [{"title": "<b>호가</b>그릴 강남점", "address": "서울특별시 강남구", "mapx": "1270000000", "mapy": "375000000"},
                 {"title": "<b>호가그릴</b>", "roadAddress": "경기도 용인시 처인구 모현읍 백옥대로2384번길 21-8",
                  "address": "경기도 용인시 처인구 모현읍 왕산리 506-2", "mapx": "1272518266", "mapy": "373363762",
                  "category": "한식>육류,고기요리", "telephone": ""}]
        hit = naver_local.pick(items, "호가그릴")
        self.assertAlmostEqual(hit["lat"], 37.3363762, places=6)
        self.assertAlmostEqual(hit["lon"], 127.2518266, places=6)
        self.assertEqual(hit["category"], "육류,고기요리")


class SourcesTest(unittest.TestCase):
    def test_kakao_discover_pages_and_dedupes(self):
        calls = []

        def fake(url, params, headers):
            calls.append(params.get("page"))
            self.assertTrue(headers["Authorization"].startswith("KakaoAK "))
            doc = {"id": "1", "place_name": "가게", "x": "127.25", "y": "37.33", "category_name": "음식점 > 한식"}
            return {"documents": [doc], "meta": {"is_end": params["page"] >= 2}}

        found = kakao_local.discover("KEY", radius_m=400, step_m=400, fetch=fake)
        self.assertEqual(list(found), ["1"])
        self.assertIn(2, calls)

    def test_naver_activity_counts_only(self):
        items = [
            {"title": "<b>리오브리또</b> 재방문", "description": "모현 브리또", "postdate": "20261204", "link": "a"},
            {"title": "리오브리또 폐업했나요", "description": "", "postdate": "20240101", "link": "b"},
            {"title": "다른 가게", "description": "", "postdate": "20261201", "link": "c"},
        ]
        a = naver_blog.activity(items, "리오브리또", AS_OF)
        self.assertEqual(a["posts_found"], 2)
        self.assertEqual(a["posts_last_12m"], 1)
        self.assertEqual(a["latest_post"], "2026-12-04")
        self.assertEqual(a["closed_mentions"], 1)
        self.assertNotIn("title", a)

    def test_localdata_verdicts(self):
        rows = [
            {"name": "호가그릴", "service": "일반음식점", "state": "폐업", "state_detail": "폐업", "closed_on": "2024-03-02",
             "pause_from": "", "pause_to": "", "address": "경기도 용인시 처인구 모현읍 외대로 10", "biz_type": "한식"},
            {"name": "밤하늘", "service": "유흥주점영업", "state": "영업/정상", "state_detail": "영업", "closed_on": "",
             "pause_from": "", "pause_to": "", "address": "경기도 용인시 처인구 모현읍 외대로 12", "biz_type": ""},
            {"name": "한솔상회", "service": "일반음식점", "state": "영업/정상", "state_detail": "영업", "closed_on": "",
             "pause_from": "", "pause_to": "", "address": "경기도 용인시 처인구 모현읍 왕담로 160", "biz_type": "정종/대포집/소주방"},
        ]
        self.assertEqual(localdata.verdict(localdata.match("호가그릴", None, rows))["state"], "closed")
        self.assertEqual(localdata.verdict(localdata.match("밤하늘", None, rows))["state"], "adult_venue")
        v = localdata.verdict(localdata.match("한솔상회", "경기 용인시 처인구 모현읍 왕담로 160", rows))
        self.assertEqual(v["state"], "open")
        self.assertEqual(v["alcohol_biz_type"], "정종/대포집/소주방")


class PortalFormatTest(unittest.TestCase):
    """공공데이터포털 통합 이후 형식(영문 코드 열 이름, JSON 응답)도 읽는지 확인합니다."""

    def test_json_with_code_columns_and_state_code(self):
        import tempfile
        page = {"response": {"body": {"items": {"item": [
            {"BPLC_NM": "달빛노래클럽", "SALS_STTS_CD": "01", "ROAD_NM_ADDR": "경기도 용인시 처인구 모현읍 외대로 99"},
            {"BPLC_NM": "서울가요", "SALS_STTS_CD": "01", "ROAD_NM_ADDR": "서울특별시 중구 세종대로 1"},
        ]}}}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "유흥주점영업.json"
            p.write_text(json.dumps([page], ensure_ascii=False), encoding="utf-8")
            rows = localdata.load([p])
        self.assertEqual(len(rows), 1, "모현읍 업소만 남아야 해요")
        self.assertEqual(rows[0]["state"], "영업/정상")
        self.assertEqual(rows[0]["service"], "유흥주점")
        self.assertEqual(localdata.verdict(localdata.match("달빛노래클럽", None, rows))["state"], "adult_venue")

    def test_csv_with_korean_columns_cp949(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "단란주점영업.csv"
            p.write_text("사업장명,영업상태명,도로명전체주소\n별빛단란,폐업,경기도 용인시 처인구 모현읍 외대로 7\n",
                         encoding="cp949")
            rows = localdata.load([p])
        self.assertEqual(rows[0]["service"], "단란주점")
        self.assertEqual(localdata.verdict(rows)["state"], "closed", "폐업한 단란주점은 제외 근거가 아니에요")

    def test_fetch_pages_until_short_page(self):
        calls = []

        def fake(url, params, headers):
            calls.append(params)
            n = 100 if params["pageNo"] == 1 else 3
            return {"response": {"body": {"items": {"item": [{"BPLC_NM": f"x{i}"} for i in range(n)]}}}}

        items = data_go_kr.fetch("https://example.invalid/api", "KEY", fetch_fn=fake)
        self.assertEqual(len(items), 103)
        self.assertEqual(calls[0]["cond[ROAD_NM_ADDR::LIKE]"], "모현읍")
        self.assertEqual(len(calls), 2)


class SameBuildingTest(unittest.TestCase):
    def test_building_key(self):
        self.assertEqual(localdata.building_key("경기도 용인시 처인구 모현읍 외대로 20, 지층"), "외대로20")
        self.assertEqual(localdata.building_key("경기 용인시 처인구 모현읍 백옥대로2384번길 21-31"), "백옥대로2384번길21-31")
        self.assertIsNone(localdata.building_key(None))

    def test_same_building_adds_caution_not_exclusion(self):
        from mohyeon_eats import refresh
        r = _rec(address="경기 용인시 처인구 모현읍 외대로 20 신보빌딩 1층", kakao_id="1")
        report = {"generated": "2026-12-11", "same_building": {"1": [{"name": "채플린유흥주점", "service": "유흥주점", "address": "x"}]}}
        refresh.apply_report([r], report)
        s = assess.score(r, 6, "금", "18:00")
        self.assertTrue(s["eligible"])
        self.assertIn("같은 건물에 유흥주점이 있어요 (다른 업소)", s["cautions"])

    def test_closed_adult_venues_are_not_listed(self):
        rows = [{"name": "옛클럽", "service": "유흥주점", "state": "폐업", "biz_type": "", "address": "모현읍 외대로 1", "opened_on": ""},
                {"name": "새클럽", "service": "유흥주점", "state": "영업/정상", "biz_type": "", "address": "모현읍 외대로 2", "opened_on": ""}]
        self.assertEqual([v["name"] for v in localdata.adult_venues(rows)], ["새클럽"])


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build.assemble(
            build.load_details(build.RAW / "kakao_details_2026-12-11.jsonl"),
            build.load_geo(build.RAW / "kakao_geo_2026-12-11.psv"),
            build.load_guide(build.ROOT / "data" / "seed_guide.csv"))

    def test_every_guide_entry_is_kept(self):
        guide = build.load_guide(build.ROOT / "data" / "seed_guide.csv")
        names = {(r.get("guide") or {}).get("name") for r in self.records}
        self.assertTrue({g["guide_name"] for g in guide} <= names)

    def test_missing_guide_places_are_flagged(self):
        missing = [r for r in self.records if r["status"]["code"] == "missing"]
        self.assertIn("호가그릴", {r["name"] for r in missing})

    def test_all_mapped_places_have_distance(self):
        for r in self.records:
            if r.get("kakao_id"):
                self.assertIsNotNone(r.get("distance_m"), r["name"])

    def test_no_review_text_is_stored(self):
        blob = json.dumps(self.records, ensure_ascii=False)
        self.assertNotIn("사장님 너무 친절하시고", blob)

    def test_recommend_excludes_bars_and_lunch_only(self):
        ranked = recommend.rank(self.records, 6, "금", "18:00", meat_first=False)
        names = {r["name"] for r in ranked}
        self.assertNotIn("한솔상회", names)  # 술집
        self.assertNotIn("짬백", names)  # 점심만 영업
        self.assertTrue(ranked and ranked[0]["score"] >= ranked[-1]["score"])


if __name__ == "__main__":
    unittest.main()


class WebParityTest(unittest.TestCase):
    """웹페이지(docs/score.js)와 파이썬 점수가 같은지 확인합니다. node가 없으면 건너뜁니다."""

    def test_js_matches_python(self):
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node 없음")
        build.main()
        root = build.ROOT
        script = (
            "const S=require(process.argv[1]);const fs=require('fs');"
            "const t=fs.readFileSync(process.argv[2],'utf8');const D=JSON.parse(t.slice(t.indexOf('=')+1).replace(/;\\s*$/,''));"
            "console.log(JSON.stringify(D.restaurants.filter(r=>r.kakao_id).map(r=>[r.kakao_id,S.score(r,"
            "{people:6,day:'토',start:'19:00',duration:120,budget:0},D.weights).score,S.meatPriority(r),"
            "S.score(r,{people:2,day:'금',start:'12:00',duration:90,budget:12000,mode:'bab',holiday:'holiday',holidayName:'어린이날'},D.weights).score])))"
        )
        out = subprocess.run(["node", "-e", script, str(root / "docs" / "score.js"), str(root / "docs" / "data.js")],
                             capture_output=True, text=True, check=True).stdout
        js = {k: (sc, mp, bab) for k, sc, mp, bab in json.loads(out)}
        recs = json.loads((root / "data" / "processed" / "restaurants.json").read_text(encoding="utf-8"))
        for r in recs:
            if r.get("kakao_id"):
                py = assess.score(r, 6, "토", "19:00", 120)["score"]
                self.assertAlmostEqual(py, js[r["kakao_id"]][0], delta=0.11, msg=r["name"])
                self.assertEqual(assess.meat_priority(r), js[r["kakao_id"]][1], msg=r["name"])
                pb = assess.score(r, 2, "금", "12:00", 90, 12000, mode="bab", holiday="holiday", holiday_name="어린이날")["score"]
                self.assertAlmostEqual(pb, js[r["kakao_id"]][2], delta=0.11, msg=r["name"] + " (밥약)")


class LicenseMatchTest(unittest.TestCase):
    def _row(self, name, state, addr, dist=None, biz="한식"):
        return {"name": name, "service": "일반음식점", "state": state, "state_detail": "", "closed_on": "2025-01-01" if state == "폐업" else "",
                "pause_from": "", "pause_to": "", "address": addr, "biz_type": biz, "dist_m": dist}

    def test_branch_suffix_and_building(self):
        rows = [self._row("팔당냉면", "폐업", "경기도 용인시 처인구 모현읍 오포로 91", 7000),
                self._row("냉면불타오르냉", "영업/정상", "경기도 용인시 처인구 모현읍 백옥대로2384번길 9", 830)]
        m = localdata.match("냉면 불타오르냉 용인모현점", "경기 용인시 처인구 모현읍 백옥대로2384번길 9", rows)
        self.assertEqual([r["name"] for r in m], ["냉면불타오르냉"], "'냉면'만 같은 다른 가게를 잡으면 안 돼요")

    def test_missing_place_uses_distance_limit(self):
        rows = [self._row("큰맘할매순대국", "영업/정상", "경기도 용인시 처인구 모현읍 오포로 101", 7023)]
        self.assertEqual(localdata.match("큰맘할매순대국", None, rows, 2500), [])

    def test_hof_chicken_is_not_a_bar(self):
        rows = [self._row("페리카나", "영업/정상", "경기도 용인시 처인구 모현읍 외대로 36", 690, "호프/통닭")]
        v = localdata.verdict(localdata.match("페리카나 모현점", "경기 용인시 처인구 모현읍 외대로 36", rows))
        self.assertEqual(v["state"], "open")
        self.assertIsNone(v["alcohol_biz_type"])

    def test_affine_fit(self):
        f = localdata.fit_affine([(0, 0, 37.0, 127.0), (1000, 0, 37.0, 127.011), (0, 1000, 37.009, 127.0)])
        la, lo = f(500, 500)
        self.assertAlmostEqual(la, 37.0045, places=4)
        self.assertAlmostEqual(lo, 127.0055, places=4)


class ManualStatusTest(unittest.TestCase):
    def test_manual_closed_overrides(self):
        import tempfile
        recs = [assess.enrich({"name": "고기어때", "match": "not_found", "guide": {"name": "고기어때"}}, AS_OF)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.csv"
            p.write_text("name,status,date,source,note\n고기어때,closed,2026-12-11,제보,직접 확인\n", encoding="utf-8")
            self.assertEqual(build.apply_manual(recs, p), 1)
        self.assertEqual(recs[0]["status"]["code"], "closed")
        self.assertIn("제보", recs[0]["status"]["label"])


class MonthlyCheckTest(unittest.TestCase):
    def test_merge_keeps_previous_license_results(self):
        from mohyeon_eats import refresh
        old = {"generated": "2026-12-11", "localdata": {"1": {"state": "closed"}}, "adult_venues": [{"name": "A"}],
               "license_files": ["x.csv"], "same_building": {}, "license_generated": "2026-12-11", "kakao": None, "naver": {}}
        new = {"generated": "2027-01-02", "localdata": {}, "kakao": None, "naver": {}}
        m = refresh.merge_with_previous(new, old)
        self.assertEqual(m["localdata"], {"1": {"state": "closed"}})
        self.assertEqual(m["license_generated"], "2026-12-11")
        self.assertEqual(m["generated"], "2027-01-02")

    def test_merge_replaces_when_rechecked(self):
        from mohyeon_eats import refresh
        old = {"localdata": {"1": {"state": "closed"}}, "license_files": ["x.csv"]}
        new = {"localdata": {"2": {"state": "open"}}, "license_files": ["y.json"]}
        self.assertEqual(refresh.merge_with_previous(new, old)["localdata"], {"2": {"state": "open"}})

    def test_diff_reports_status_change(self):
        import tempfile
        from mohyeon_eats import diff
        a = {"kakao_id": "1", "name": "가게", "status": {"code": "active", "label": "영업 중으로 보임"}, "alcohol": {"level": "low", "label": "식사 위주"}}
        b = json.loads(json.dumps(a)); b["status"] = {"code": "closed", "label": "인허가상 폐업 (2027-01-01)"}
        with tempfile.TemporaryDirectory() as d:
            pa, pb = Path(d) / "a.json", Path(d) / "b.json"
            pa.write_text(json.dumps([a], ensure_ascii=False), encoding="utf-8")
            pb.write_text(json.dumps([b], ensure_ascii=False), encoding="utf-8")
            text, n = diff.summarize(pa, pb)
            self.assertEqual(n, 1)
            self.assertIn("영업 중으로 보임 → 인허가상 폐업", text)
            self.assertEqual(diff.summarize(pa, pa)[1], 0)


class CommunityTest(unittest.TestCase):
    BODY = """### 가게

리오브리또

### 별점

★★★★ (4)

### 함께 간 인원

6

### 1인 실제 비용

9,000원

### 여럿이 앉기

어려웠다

### 저녁 분위기

조용했다

### 방문 시기

2026-11

### 한 줄 후기

맛있어요! 사장님 번호 010-1234-5678 로 예약했어요 https://example.com
"""

    def _records(self):
        return [assess.enrich({"kakao_id": "1245898045", "name": "리오브리또", "match": "guide", "category": "멕시칸",
                               "hours": "월화수목금일 09:00-19:30; 토 휴무", "menu": "브리또=4000", "rating": 4.8,
                               "rating_count": 31, "last_review": "2026-10-07"}, AS_OF)]

    def test_parse_and_private_info_removed(self):
        from mohyeon_eats import community
        f = community.parse_body(self.BODY)
        row = community.review_row({"number": 7, "labels": ["후기", "익명"]}, f, self._records()[0], "2026-12-11")
        self.assertEqual((row["rating"], row["people"], row["cost"], row["seating"], row["vibe"], row["visited"]),
                         (4, 6, 9000, "bad", "quiet", "2026-11"))
        self.assertNotIn("010-1234-5678", row["text"])
        self.assertNotIn("example.com", row["text"])
        self.assertEqual(row["channel"], "익명")

    def test_summary_feeds_judgment(self):
        from mohyeon_eats import community
        reviews = [{"issue": str(i), "kakao_id": "1", "rating": "5", "people": "6", "cost": str(c), "seating": "good",
                    "vibe": "drinking", "visited": "2026-11", "text": "", "channel": "GitHub"} for i, c in ((1, 11000), (2, 13000))]
        com = community.summarize(reviews)["1"]
        self.assertEqual((com["count"], com["cost_median"], com["group_ok"], com["drinking"]), (2, 12000, 2, 2))
        r = _rec(kakao_id="1", community=com)
        self.assertEqual(r["capacity"]["level"], "confirmed")
        self.assertEqual(r["estimate"]["per_person"], 12000)
        self.assertIn("후기", r["estimate"]["method"])
        self.assertEqual(r["alcohol"]["level"], "common")
        self.assertEqual(r["rating_count_combined"], 0)  # 후기 2건은 근거 부족(3 미만)이라 별점을 매기지 않아요
        self.assertIn("승인 후기", " ".join(r["rating_sources"]))

    def test_resolve_place(self):
        from mohyeon_eats import community
        recs = self._records()
        self.assertEqual(community.resolve_place("리오브리또", None, recs)["kakao_id"], "1245898045")
        self.assertEqual(community.resolve_place(None, "1245898045", recs)["name"], "리오브리또")
        self.assertIsNone(community.resolve_place("없는가게", None, recs))


class WorkerTest(unittest.TestCase):
    """익명 후기 중계 서버(worker/)의 테스트와, 서버가 만든 이슈 본문을 파이썬이 읽는지 확인합니다."""

    def test_worker_and_round_trip(self):
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node 없음")
        root = build.ROOT
        subprocess.run(["node", "--test", str(root / "worker" / "review-worker.test.mjs")], check=True, capture_output=True)
        script = ("import('" + (root / "worker" / "review-worker.js").as_uri() + "').then(m=>{const t=m.default._test;const v=t.validate({kakao_id:'1245898045',"
                  "name:'리오브리또',rating:4,people:7,cost:'12000',seating:'편했다',vibe:'술손님 많았다',visited:'2026-10',"
                  "text:'여럿이 가기 좋아요',hp:'',elapsed:9000});process.stdout.write(t.issueBody(v.clean))})")
        body = subprocess.run(["node", "--input-type=module", "-e", script], check=True, capture_output=True, text=True).stdout
        from mohyeon_eats import community
        f = community.parse_body(body)
        row = community.review_row({"number": 1, "labels": ["후기", "익명"]}, f, None, "2026-12-11")
        self.assertEqual(f["kakao_id"], "1245898045")
        self.assertEqual((row["rating"], row["people"], row["cost"], row["seating"], row["vibe"]), (4, 7, 12000, "good", "drinking"))


class WalkTimesTest(unittest.TestCase):
    """카카오 도보 길찾기 결과를 읽고, 필요한 가게만 다시 재고, 점수에 반영하는지 확인합니다."""

    OK = {"status": "OK", "route": {"properties": {"totalDistance": 812, "totalTime": 690}}}

    def test_route_parses_ok_and_failure(self):
        from mohyeon_eats.sources import kakao_walk
        seen = {}

        def fake(url, params, headers):
            seen.update(params)
            self.assertEqual(url, "https://dapi.kakao.com/v2/routing/walk")
            self.assertEqual(headers["Authorization"], "KakaoAK KEY")
            return self.OK

        self.assertEqual(kakao_walk.route("KEY", 37.33, 127.25, 37.34, 127.26, fetch=fake), {"status": "OK", "sec": 690, "m": 812})
        self.assertEqual(seen["start_x"], "127.2500000")  # x는 경도
        self.assertEqual(seen["end_y"], "37.3400000")
        miss = kakao_walk.route("KEY", 37.33, 127.25, 37.34, 127.26, fetch=lambda *a: {"status": "END_LINK_NOT_FOUND"})
        self.assertEqual(miss, {"status": "END_LINK_NOT_FOUND"})

    def test_update_only_checks_new_moved_or_failed(self):
        from mohyeon_eats import walk
        recs = [{"kakao_id": "1", "name": "가", "lat": 37.33, "lon": 127.25},
                {"kakao_id": "2", "name": "나", "lat": 37.331, "lon": 127.251},
                {"kakao_id": "3", "name": "다", "lat": 37.332, "lon": 127.252},
                {"kakao_id": "4", "name": "라", "lat": 37.333, "lon": 127.253},
                {"kakao_id": None, "name": "가이드만", "lat": None, "lon": None}]
        rows = {"1": {"kakao_id": "1", "name": "가", "lat": "37.3300000", "lon": "127.2500000", "status": "OK", "walk_sec": "300", "walk_m": "400"},
                "2": {"kakao_id": "2", "name": "나", "lat": "37.3200000", "lon": "127.2510000", "status": "OK", "walk_sec": "300", "walk_m": "400"},
                "3": {"kakao_id": "3", "name": "다", "lat": "37.3320000", "lon": "127.2520000", "status": "ERROR", "walk_sec": "", "walk_m": ""}}
        calls = []

        def fake(url, params, headers):
            calls.append(params["end_y"])
            return self.OK

        rows, st = walk.update(recs, "KEY", "2026-12-12", rows, fetch=fake)
        self.assertEqual(st["checked"], 3)  # 2(좌표 바뀜), 3(지난번 오류), 4(새 가게)
        self.assertNotIn("37.3300000", calls)
        self.assertEqual(rows["4"]["walk_sec"], 690)

    def test_rejected_key_stops(self):
        from mohyeon_eats import walk
        from mohyeon_eats.sources import http

        def fake(url, params, headers):
            raise http.ApiError("401 Unauthorized: https://dapi.kakao.com/v2/routing/walk")

        with self.assertRaises(PermissionError):
            walk.update([{"kakao_id": "1", "name": "가", "lat": 37.33, "lon": 127.25}], "BAD", "2026-12-12", fetch=fake)

    def test_apply_and_score_reason(self):
        from mohyeon_eats import walk
        rec = {"kakao_id": "1", "lat": 37.33, "lon": 127.25, "walk_min": 5, "distance_m": 250}
        walk.apply(rec, {"status": "OK", "lat": "37.3300000", "lon": "127.2500000", "walk_sec": "690", "walk_m": "812"})
        self.assertEqual((rec["walk_min"], rec["walk_route_m"], rec["walk_source"]), (12, 812, "kakao"))
        moved = {"kakao_id": "1", "lat": 37.40, "lon": 127.25, "walk_min": 5}
        walk.apply(moved, {"status": "OK", "lat": "37.3300000", "lon": "127.2500000", "walk_sec": "690", "walk_m": "812"})
        self.assertEqual((moved["walk_min"], moved["walk_source"]), (5, "estimate"))

    def test_build_and_web_use_kakao_time(self):
        import shutil
        import subprocess
        import tempfile
        from mohyeon_eats import walk
        details = build.load_details(build.RAW / "kakao_details_2026-12-11.jsonl")
        geos = build.load_geo(build.RAW / "kakao_geo_2026-12-11.psv")
        guide = build.load_guide(build.ROOT / "data" / "seed_guide.csv")
        kid = next(k for k in details if k in geos)
        g = geos[kid]
        rows = {kid: {"kakao_id": kid, "status": "OK", "lat": g["lat"], "lon": g["lon"], "walk_sec": "1500", "walk_m": "1900"}}
        recs = build.assemble(details, geos, guide, walks=rows)
        rec = next(r for r in recs if r["kakao_id"] == kid)
        self.assertEqual((rec["walk_min"], rec["walk_source"]), (25, "kakao"))
        self.assertTrue(all(r["walk_source"] == "estimate" for r in recs if r.get("lat") is not None and r["kakao_id"] != kid))
        py = assess.score(rec, 6, "금", "18:00", 120)
        if py["eligible"]:
            self.assertIn("카카오 도보 길찾기, 1,900m", " ".join(py["reasons"]))
        if not shutil.which("node"):
            return
        payload = build.page_payload(recs)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump({"rec": rec, "weights": payload["weights"]}, f, ensure_ascii=False)
        script = ("const S=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
                  "console.log(JSON.stringify(S.score(d.rec,{people:6,day:'금',start:'18:00',duration:120,budget:0},d.weights)))")
        js = json.loads(subprocess.run(["node", "-e", script, str(build.DOCS / "score.js"), f.name],
                                       capture_output=True, text=True, check=True).stdout)
        self.assertAlmostEqual(js["score"], py["score"], delta=0.11)
        self.assertEqual(js["reasons"], py["reasons"])


class DelistingTest(unittest.TestCase):
    """지도 검색에서 한 번 못 찾았다고 '내려감'으로 바꾸지 않는지 확인합니다 (2026-12-12 오탐 7곳 재발 방지)."""

    def test_two_strikes_needed(self):
        from mohyeon_eats import refresh
        first = refresh.confirm_delisted({"kakao": {"missed": ["1", "2"], "delisted": []}}, None)
        self.assertEqual(first["kakao"]["delisted"], [])
        second = refresh.confirm_delisted({"kakao": {"missed": ["2", "3"], "delisted": []}}, first)
        self.assertEqual(second["kakao"]["delisted"], ["2"])

    def test_old_style_report_does_not_count_as_strike(self):
        from mohyeon_eats import refresh
        old = {"kakao": {"delisted": ["1"]}}  # 예전 방식(한 번에 확정)으로 기록된 결과
        new = refresh.confirm_delisted({"kakao": {"missed": ["1"], "delisted": []}}, old)
        self.assertEqual(new["kakao"]["delisted"], [])

    def test_license_open_beats_delisting(self):
        from mohyeon_eats import refresh
        recs = [r for r in build.main() if r.get("kakao_id")][:1]
        kid = recs[0]["kakao_id"]
        report = {"generated": "2026-12-12", "kakao": {"delisted": [kid]},
                  "localdata": {kid: {"state": "open", "label": "영업/정상", "matched_names": ["x"]}}}
        refresh.apply_report(recs, report)
        self.assertNotEqual(recs[0]["status"]["label"], "지도에서 내려감 · 확인 필요")

    def test_still_listed_tries_short_name(self):
        tried = []

        def fake(url, params, headers):
            tried.append(params["query"])
            docs = [{"id": "280711596"}] if params["query"] == "족발예찬" else []
            return {"documents": docs, "meta": {"is_end": True}}

        self.assertTrue(kakao_local.still_listed("KEY", "280711596", "족발예찬 용인모현점", fetch=fake))
        self.assertEqual(tried, ["족발예찬 용인모현점", "족발예찬"])


def test_neis_outing_days():
    from mohyeon_eats.sources import neis
    rows = [{"date": "2026-10-14", "name": "개교기념일", "kind": "해당없음"},
            {"date": "2026-10-16", "name": "전원귀가일", "kind": "해당없음"},
            {"date": "2026-10-23", "name": "재량휴업일", "kind": "휴업일"},
            {"date": "2026-10-24", "name": "토요휴업일", "kind": "휴업일"},
            {"date": "2026-12-25", "name": "성탄절", "kind": "공휴일"},
            {"date": "2027-01-07", "name": "방학식", "kind": "해당없음"}]
    assert [d["name"] for d in neis.outing_days(rows)] == ["개교기념일", "전원귀가일", "재량휴업일"]


def test_neis_fetch_day_by_day_without_key():
    from datetime import date
    from mohyeon_eats.sources import neis
    calls = []

    def fake(url, params):
        calls.append(params["AA_YMD"])
        if params["AA_YMD"] == "20261014":
            return {"SchoolSchedule": [{"head": [{"list_total_count": 1}]},
                                       {"row": [{"AA_YMD": "20261014", "EVENT_NM": "개교기념일", "SBTR_DD_SC_NM": "해당없음"}]}]}
        return {"RESULT": {"CODE": "INFO-200"}}
    rows = neis.fetch("J10", "0", date(2026, 10, 13), date(2026, 10, 15), get=fake)
    assert calls == ["20261013", "20261014", "20261015"]
    assert rows == [{"date": "2026-10-14", "name": "개교기념일", "kind": "해당없음"}]


def test_update_school_days_keeps_old_file_on_error(tmp_path, monkeypatch):
    from mohyeon_eats import refresh

    def boom(*a, **k):
        raise OSError("down")
    assert refresh.update_school_days(get=boom) == -1


def test_budget_never_below_minimum():
    from mohyeon_eats import assess, config
    r = _rec(category="육류,고기", menu="삼겹살 (200g)=12000")
    low = assess.score(r, 6, "금", "18:00", budget=10000)
    floor = assess.score(r, 6, "금", "18:00", budget=config.MIN_BUDGET_PER_PERSON)
    assert low["score"] == floor["score"]


def test_priority_needs_known_hours_and_budget():
    """'우선' 종류라도 영업시간을 모르거나 곧 마감이면 맨 위로 올리지 않아요."""
    from mohyeon_eats import assess
    r = _rec(category="육류,고기", menu="삼겹살 (200g)=12000")
    unk = assess.score({**r, "hours": None}, 6, "금", "18:00")
    assert unk["eligible"] and not unk["fit"]


def test_cramped_penalty_grows_with_people():
    from mohyeon_eats import assess
    r = _rec()
    r = {**r, "capacity": {**r["capacity"], "level": "caution"}}
    s6, s8, s14 = (assess.score(r, n, "금", "18:00")["score"] for n in (6, 8, 14))
    assert s6 > s8 > s14
