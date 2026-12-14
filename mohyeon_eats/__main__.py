"""명령줄에서 쓰는 방법

    python -m mohyeon_eats build
    python -m mohyeon_eats recommend --people 6 --day 금 --time 18:00
    python -m mohyeon_eats fetch-licenses --kind 유흥주점영업 --endpoint https://apis.data.go.kr/1741000/...
    KAKAO_REST_API_KEY=... python -m mohyeon_eats walk-times
    python -m mohyeon_eats refresh --localdata data/localdata/유흥주점영업.json data/localdata/단란주점영업.csv
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import build, config, recommend, refresh
from . import hours as hours_mod


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="mohyeon_eats", description="모현 맛집 탐색기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="원자료로 데이터베이스와 웹페이지 데이터를 만듭니다")

    rc = sub.add_parser("recommend", help="동아리 회식 조건으로 추천합니다")
    rc.add_argument("--mode", choices=["group", "bab"], default="group",
                    help="group=동아리 회식, bab=밥약·동팅(선후배 1:1 식사: 2명·1시간 30분·1인 1만 2천 원 기본)")
    rc.add_argument("--people", type=int)
    rc.add_argument("--day", default="금", help="요일 한 글자 (월~일)")
    rc.add_argument("--time", default="18:00", help="시작 시각 HH:MM")
    rc.add_argument("--hours", type=float, help="마감 여유를 따질 시간 (기본: 회식 2, 밥약 1)")
    rc.add_argument("--budget", type=int, help="1인 예상 지출액(원). 기본: 회식 25,000원, 밥약 20,000원, 최소 20,000원")
    rc.add_argument("--first", default="meat",
                    help="먼저 볼 회식 종류 (쉼표로 여럿: meat=고깃집, chicken=치킨, tteok=떡볶이). 기본 meat")
    rc.add_argument("--no-meat-first", action="store_true", help="종류 구분 없이 점수 순서로만 봅니다")
    rc.add_argument("--max-walk", type=int, help="학교에서 걸어서 최대 몇 분")
    rc.add_argument("--top", type=int, default=10)
    rc.add_argument("--json", action="store_true")

    rf = sub.add_parser("refresh", help="공식 API·공공데이터로 다시 확인합니다")
    rf.add_argument("--localdata", nargs="*", default=[], help="인허가 자료 경로들 (CSV 또는 JSON)")
    rf.add_argument("--localdata-dir", help="이 폴더의 CSV·JSON을 모두 인허가 자료로 씁니다")

    ig = sub.add_parser("ingest-issue", help="승인된 후기·상태 제보 이슈를 데이터에 더합니다 (GitHub Actions용)")
    ig.add_argument("event", help="GitHub 이벤트 JSON 경로 ($GITHUB_EVENT_PATH)")
    ig.add_argument("--out", help="결과 문장을 저장할 파일")

    df = sub.add_parser("diff", help="두 시점의 restaurants.json을 비교해 바뀐 점을 요약합니다")
    df.add_argument("before")
    df.add_argument("after")
    df.add_argument("--out", help="요약(마크다운)을 저장할 파일")

    fl = sub.add_parser("fetch-licenses", help="공공데이터포털 인허가 API에서 모현읍 업소를 받습니다")
    fl.add_argument("--kind", required=True, help="저장할 이름. 예: 유흥주점영업, 단란주점영업, 일반음식점")
    fl.add_argument("--endpoint", help="호출 주소. 비우면 --kind 에 맞는 기본 주소를 씁니다")
    fl.add_argument("--area", default="모현읍")

    wk = sub.add_parser("walk-times", help="카카오 도보 길찾기로 학교에서 각 가게까지 걷는 시간을 잽니다")
    wk.add_argument("--force", action="store_true", help="이미 잰 가게도 모두 다시 잽니다")
    wk.add_argument("--limit", type=int, help="이번에 잴 최대 가게 수")

    a = ap.parse_args(argv)
    if a.cmd == "build":
        recs = build.main()
        print(f"{len(recs)}곳을 정리했어요 → {build.OUT}")
    elif a.cmd == "recommend":
        bab = a.mode == "bab"
        a.people = a.people or (config.BAB_PEOPLE if bab else 6)
        a.hours = a.hours or (config.BAB_DURATION_MIN if bab else config.GROUP_DURATION_MIN) / 60
        a.budget = a.budget or (config.BAB_BUDGET_PER_PERSON if bab else config.DEFAULT_BUDGET_PER_PERSON)
        if bab and a.first == "meat":
            a.first = ",".join(config.BAB_FIRST_TYPES)  # 밥약은 양식을 먼저 봐요
        recs = build.main()
        ranked = recommend.rank(recs, a.people, a.day, a.time, int(a.hours * 60), a.budget, a.max_walk,
                                first_types=() if a.no_meat_first else tuple(t for t in a.first.split(",") if t),
                                mode=a.mode)[: a.top]
        end = hours_mod.fmt(hours_mod.to_minutes(a.time) + int(a.hours * 60))
        cafes = recommend.rank(recs, a.people, a.day, end, 60, a.budget, a.max_walk, first_types=(), mode=a.mode, cafes=True)[:5]
        if a.json:
            print(json.dumps(ranked, ensure_ascii=False, indent=1))
            return
        first = "" if a.no_meat_first or not a.first else " · " + "·".join(config.FOOD_TYPES.get(t, t) for t in a.first.split(",") if t) + " 먼저"
        print(f"{'[밥약·동팅] ' if bab else ''}{a.people}명 · {a.day}요일 {a.time}부터 {a.hours:g}시간 · 1인 예상 지출 {a.budget:,}원{first}\n")
        for i, r in enumerate(ranked, 1):
            est = f"{r['est']:,}원" if r["est"] else "가격 미상"
            tag = f" [{config.FOOD_TYPES[r['food_type']]}]" if r.get("food_type") else ""
            print(f"{i:2d}. {r['name']} ({r['category']}){tag} {r['score']:.0f}점 · 도보 약 {r['walk_min']}분 · 1인 약 {est}")
            print(f"    좋은 점: {' / '.join(r['reasons'])}")
            if r["cautions"]:
                print(f"    주의: {' / '.join(r['cautions'])}")
            print(f"    전화 {r['tel'] or '정보 없음'} · {r['kakao_url']}")
        if cafes:
            print("\n후식 카페")
            for c in cafes:
                print(f" - {c['name']} · 도보 약 {c['walk_min']}분 · 1인 약 {c['est'] or 0:,}원")
        print("\n확인할 것")
        for c in recommend.checklist(a.people):
            print(f" - {c}")
    elif a.cmd == "fetch-licenses":
        from .sources import data_go_kr
        key = os.environ.get("DATA_GO_KR_SERVICE_KEY")
        if not key:
            sys.exit("환경 변수 DATA_GO_KR_SERVICE_KEY 에 공공데이터포털 인증키(Decoding)를 넣어 주세요.")
        endpoint = a.endpoint or data_go_kr.ENDPOINTS.get(a.kind)
        if not endpoint:
            sys.exit(f"--endpoint 를 넣어 주세요. 기본 주소가 있는 업종: {', '.join(data_go_kr.ENDPOINTS)}")
        items = data_go_kr.fetch(endpoint, key, a.area)
        path = data_go_kr.save(items, a.kind, build.ROOT / "data" / "localdata")
        print(f"{a.area} 업소 {len(items)}건을 저장했어요 → {path}")
    elif a.cmd == "ingest-issue":
        from datetime import date
        from . import community
        msg = community.ingest_event(a.event, date.today().isoformat())
        build.main()
        if a.out:
            Path(a.out).write_text(msg, encoding="utf-8")
        print(msg)
    elif a.cmd == "diff":
        from . import diff
        text, changed = diff.summarize(a.before, a.after, build.OUT / "refresh_report.json")
        if a.out:
            Path(a.out).write_text(text, encoding="utf-8")
        print(text)
        print(f"::notice::changes={changed}") if os.environ.get("GITHUB_ACTIONS") else None
    elif a.cmd == "walk-times":
        from datetime import date
        from . import walk
        key = os.environ.get("KAKAO_REST_API_KEY")
        if not key:
            sys.exit("환경 변수 KAKAO_REST_API_KEY 에 카카오 REST API 키를 넣어 주세요.")
        recs = build.main()
        try:
            rows, st = walk.update(recs, key, date.today().isoformat(), walk.load(), a.force, a.limit)
        except PermissionError as e:
            sys.exit(str(e))
        walk.save(rows)
        recs = build.main()
        kakao = sum(1 for r in recs if r.get("walk_source") == "kakao")
        print(f"이번에 {st['checked']}곳을 쟀어요 (성공 {st['ok']}). 카카오 도보 시간이 있는 가게: {kakao}곳")
        if st["failed"]:
            print("길을 찾지 못한 곳(직선거리 어림 유지): " + ", ".join(st["failed"]))
    elif a.cmd == "refresh":
        path = refresh.main(a.localdata, a.localdata_dir)
        print(f"다시 확인한 결과를 저장했어요 → {path}")


if __name__ == "__main__":
    main()
