# 모현 회식 맛집 찾기

용인한국외국어대학교부설고등학교(경기 용인시 처인구 모현읍 외대로54번길 50) 주변 식당을 모으고, **동아리 회식** 조건으로 판단해 추천하는 프로젝트입니다.

선배들이 쓴 맛집 가이드 「모현어제훈민정식」(48곳)에서 출발해, 지금도 영업하는지 확인하고, 학교 주변에서 새로 생긴 식당까지 찾아 하나의 데이터베이스로 정리했습니다.

- 웹페이지: `docs/index.html` (GitHub Pages로 바로 공개할 수 있어요)
- 데이터베이스: `data/processed/mohyeon_eats.sqlite`, `restaurants.csv`, `restaurants.json`
- 명령줄 추천: `python -m mohyeon_eats recommend`

## 무엇을 판단하나요

| 질문 | 판단 방법 | 근거 데이터 |
|---|---|---|
| 지금도 영업하나요? | 지도에 영업시간이 있고 최근 1년 안에 후기·블로그 글이 있으면 '영업 중으로 보임'. 1~2년 사이면 '영업 추정', 그보다 오래됐거나 후기에 '폐업·휴업'이 나오면 '확인 필요'. 가이드에 있는데 지도에서 찾을 수 없으면 '폐업·이전 의심'. | 카카오맵 장소 정보, 후기·블로그 날짜. 공식 인허가 자료를 넣으면 그것을 우선 적용 |
| 누가 결제하나요? | 학생 각자(1인 1만 2천 원), 동아리비(1만 5천 원), 선생님·학교 예산(2만 원) 세 가지 모드. 선생님 결제는 카드·영수증 확인을 안내하고, 술 손님이 많은 곳은 감점 | `mohyeon_eats/config.py`에서 금액 수정 가능 |
| 1인 얼마쯤 드나요? | 메뉴마다 몇 인분인지 어림해서(대·중·소, 2~3인분, 가격대) 1인분 가격의 중앙값 + 음료 1천 원. 고깃집은 가장 싼 고기 1인분 × 1.3 + 2천 원 | 카카오맵 대표 메뉴 가격 |
| 6명이 앉을 수 있나요? | 매장 정보의 '단체석·프라이빗룸', 블로그 요약의 '단체 회식·모임'이 있으면 가능성 높음. 후기에 '좁다·웨이팅'이 많으면 주의. 배달앱 정보만 있으면 어려움 | 카카오맵 매장 정보, 후기 키워드 수 |
| 언제까지 하나요? | 고른 요일·시각부터 머무를 시간 동안 계속 영업하는지 확인(쉬는 시간, 주문 마감, 자정 넘는 영업 포함) | 카카오맵 영업시간 |
| 얼마나 가깝나요? | 학교와의 직선거리 × 1.35(길 우회) ÷ 분당 70m로 걷는 시간을 어림 | 카카오맵 좌표 |
| 술집은 아닌가요? | 호프·요리주점 등 술집은 항상 제외. 곱창·고기·치킨처럼 저녁에 술 손님이 흔한 곳은 표시. 유흥·단란주점은 공식 인허가 자료로만 확정 | 업종 분류, 인허가 자료 |

점수는 자리 30, 예산 25, 영업시간 15, 거리 15, 평판 10, 영업 상태 5의 비율로 100점 만점입니다. 웹페이지와 파이썬 코드는 같은 규칙을 쓰며, 테스트로 두 결과가 같은지 확인합니다.

## 데이터 출처와 한계

- **수집일**: 2026년 12월 11일. 카카오맵 검색과 장소 페이지에서 영업시간, 대표 메뉴 가격, 매장 정보, 후기 키워드 투표 수, 화면에 보이는 최근 후기·블로그 날짜를 모았습니다(`data/raw/`).
- **후기 본문은 저장하지 않습니다.** 날짜, 키워드 수, '단체·좁다·술·폐업' 같은 말이 몇 번 나왔는지만 셉니다. 원문은 각 가게의 카카오맵 링크에서 보세요.
- 가이드 48곳 중 29곳은 지도에서 찾았고, 17곳은 찾지 못했습니다(호가그릴, 이백장, 고기어때 등). 노점 2곳은 지도에 없는 게 정상입니다. '찾지 못함'은 폐업 확정이 아니라 의심입니다.
- 네이버 지도는 이번 수집 환경에서 열 수 없어 쓰지 않았습니다. 네이버 블로그 후기는 아래 refresh 단계에서 **공식 검색 API**로 확인할 수 있습니다.
- 1인 비용과 걷는 시간은 어림값입니다. 회식 전에 전화로 자리, 영업시간, 결제 방법을 꼭 확인하세요.

## 사용법

파이썬 3.10 이상이면 추가 설치 없이 실행됩니다.

```bash
# 원자료로 데이터베이스와 웹페이지 데이터를 다시 만들기
python -m mohyeon_eats build

# 동아리 회식 추천 (학생 각자 부담, 6명, 금요일 저녁 6시부터 2시간, 걸어서 20분 이내)
python -m mohyeon_eats recommend --payer students --people 6 --day 금 --time 18:00 --max-walk 20

# 선생님이 결제, 1인 2만 5천 원까지
python -m mohyeon_eats recommend --payer teacher --budget 25000

# 테스트
python -m unittest discover -s tests -t .
```

### 공식 데이터로 다시 확인하기 (refresh)

```bash
export KAKAO_REST_API_KEY=...        # 카카오 디벨로퍼스 REST API 키
export NAVER_CLIENT_ID=...           # 네이버 개발자센터 검색 API
export NAVER_CLIENT_SECRET=...
python -m mohyeon_eats refresh --localdata data/localdata/일반음식점.csv data/localdata/유흥주점영업.csv
```

- **카카오 로컬 API**: 학교 반경 1.5km를 격자로 나눠 음식점을 모두 찾고(새 가게 발견), 기존 가게가 지도에서 내려갔는지 확인합니다.
- **네이버 검색 API(블로그)**: 가게별 최근 블로그 글 날짜와 최근 1년 글 수, '폐업·휴업' 언급 수를 셉니다. 본문은 저장하지 않습니다.
- **지방행정 인허가 자료(LOCALDATA)**: [localdata.go.kr](https://www.localdata.go.kr) 또는 공공데이터포털에서 '일반음식점', '휴게음식점', '유흥주점영업', '단란주점영업' CSV를 받아 `data/localdata/`에 넣습니다. 영업·휴업·폐업 상태와 업태(호프·감성주점 등)를 확인하고, 유흥·단란주점이면 후보에서 뺍니다.

키는 환경 변수로만 넘기고 저장소에 올리지 마세요(`.gitignore`에 `.env`가 들어 있어요). 결과는 `data/processed/refresh_report.json`에 저장되고, 다음 build부터 반영됩니다.

## 데이터베이스 구조

`data/processed/mohyeon_eats.sqlite`

- `restaurants`: 가게 한 곳당 한 줄. 위치, 거리, 영업 상태, 자리, 술, 1인 어림값, 마감 시각, 휴무일, 별점, 가이드 메모 등
- `menu_items`: 대표 메뉴와 가격
- `review_keywords`: 카카오맵 후기 키워드(맛·친절·가성비 등) 투표 수
- `evidence`: 판단마다 근거 문장
- `club_dinner_candidates` (뷰): 영업 중이거나 영업 추정, 술집 아님, 자리 근거 있음 조건을 거른 회식 후보

```sql
SELECT name, walk_min, est_per_person, weekday_close
FROM club_dinner_candidates
WHERE est_per_person <= 12000;
```

## 폴더 구조

```
mohyeon_eats/          파이썬 패키지
  assess.py            영업 상태·자리·술 판단과 점수
  hours.py             영업시간 해석 (쉬는 시간, 자정 넘는 영업)
  menu.py              1인 비용 어림
  build.py             원자료 → JSON·CSV·SQLite·웹 데이터
  recommend.py         조건별 순위
  refresh.py           공식 API·공공데이터로 다시 확인
  sources/             카카오 로컬, 네이버 블로그, 인허가 자료 읽기
data/seed_guide.csv    「모현어제훈민정식」 48곳과 지도 매칭 결과
data/raw/              2026-12-11 수집 원자료
data/processed/        만들어진 데이터베이스
docs/                  GitHub Pages 웹페이지 (index.html, score.js, data.js)
tests/                 테스트
```

## 저장소와 웹페이지

- 저장소: https://github.com/mkm-3000/wheretoeatforhafs
- 웹페이지: https://mkm-3000.github.io/wheretoeatforhafs/ (GitHub Pages, `main` 브랜치의 `/docs` 폴더)

```bash
git clone https://github.com/mkm-3000/wheretoeatforhafs.git
cd wheretoeatforhafs
python -m mohyeon_eats recommend
```

## 만든 방법

데이터 수집과 코드 작성에 AI(Claude)를 활용했습니다. 판단 기준(결제자별 예산, 6인 수용 근거, 술집 제외, 영업 상태 기준)은 사람이 정했고, 자동으로 매긴 결과가 맞는지는 테스트와 표본 대조로 확인했습니다.
