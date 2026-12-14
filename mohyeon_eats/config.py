"""기준 위치와 판단 기준값. 숫자를 바꾸면 판단 결과도 바뀝니다."""

from dataclasses import dataclass, field
from datetime import date

# 학사일정(나이스 교육정보 개방 포털)을 볼 때 쓰는 교육청·학교 코드
NEIS_OFFICE = "J10"
NEIS_SCHOOL = "7531146"
NEIS_DAYS_AHEAD = 180  # 오늘부터 이 기간의 학사일정을 봐요

# 기준 학교 (경기 용인시 처인구 모현읍). 학교 이름은 밝히지 않아요.
# 좌표 출처: 카카오맵 장소 정보, 2026-12-11 확인
SCHOOL_NAME = "학교"
SCHOOL_LAT = 37.32972247
SCHOOL_LON = 127.2550247

# 데이터를 확인한 날. 영업 상태(최근 후기 날짜)를 판단하는 기준일입니다.
DATA_AS_OF = date(2026, 12, 11)

# 걷는 거리 추정: 직선거리 × 우회 계수 ÷ 분당 걸음
WALK_DETOUR = 1.35
WALK_M_PER_MIN = 70


# 1인 예상 지출액 기본값(원). 웹페이지·명령줄에서 바꿀 수 있어요.
DEFAULT_BUDGET_PER_PERSON = 15000
# 혼자 한 그릇 먹는 식사 위주라 여럿이 나눠 먹는 회식엔 덜 어울리는 업종 (동아리 회식에서만 점수 × SOLO_MEAL_FACTOR)
SOLO_MEAL_CATEGORIES = ("우동", "돈까스", "칼국수", "국수", "국밥", "해장국", "추어", "패스트푸드", "햄버거", "김밥", "도시락", "덮밥")
SOLO_MEAL_FACTOR = 0.88
MIN_BUDGET_PER_PERSON = 10000      # 너무 낮게 적어도 1만 원으로 봐요

# 밥약·동팅(선후배 1:1 식사) 모드: 2명, 1시간 30분, 1인 1만 2천 원 안팎.
# 2명이라 매장 크기는 거의 보지 않고, 대화가 중요하니 저녁에 술 손님이 많은 곳은 조금 감점해요.
GROUP_DURATION_MIN = 120  # 동아리 회식은 길어야 2시간으로 보고 마감 여유를 따져요
BAB_PEOPLE = 2
BAB_DURATION_MIN = 60     # 밥약·동팅은 30분~1시간이라 1시간 기준으로 따져요
BAB_MIN_ROOM = 30         # 밥약은 마감까지 30분도 안 남으면 사실상 어려워요
BAB_BUDGET_PER_PERSON = 20000   # 보통 선배가 사 주므로 양식집 가격대(2만 원 안팎)까지 넉넉히 봐요
BAB_MEAT_PENALTY = 0.85        # 밥약은 고깃집을 잘 가지 않아요
BAB_CAPACITY_WEIGHT = 3
BAB_ALCOHOL_PENALTY = 0.9
# 인원이 적을 때 따로 계산해 두는 1인 비용 (큰 메뉴를 빼고 계산)
SMALL_PARTY_SIZES = (2, 3)

# 회식은 주로 고깃집에서 하므로, '고깃집 먼저 보기'를 켜면 조건에 맞는 고깃집을 맨 위에 둡니다.
# 여기서 고깃집은 '소고기·돼지고기를 구워 먹는 곳'만 뜻해요.
# 카카오맵 업종명에 아래 말이 들어가거나 가이드 분류가 '고깃집'이면 후보로 보고,
MEAT_CATEGORIES = ("육류", "고기", "갈비")
MEAT_GUIDE_SECTIONS = ("고깃집",)
# 업종·이름에 아래 말이 있으면 고깃집에서 빼요 (해물·생선·회, 닭·오리, 곱창·막창, 육회).
MEAT_EXCLUDE = ("해물", "생선", "회", "횟집", "조개", "장어", "낙지", "쭈꾸미", "주꾸미", "새우", "게장", "연어",
                "닭", "치킨", "오리", "곱창", "막창", "대창", "육회")
# 업종이 '갈비'뿐이면 갈비탕집일 수 있어, 메뉴에 구이 단서가 있을 때만 고깃집으로 봐요.
MEAT_GRILL_MENU = ("삼겹", "목살", "항정", "갈매기", "가브리", "등심", "안심", "채끝", "차돌", "우삼겹", "생갈비", "막갈비",
                   "돼지갈비", "소갈비", "양념갈비", "갈비살", "꽃살", "구이", "생고기", "한우", "200g", "250g", "300g", "1인분")
# '먼저 볼 회식 종류'로 고를 수 있는 종류. 고른 종류 중 영업 중·영업 추정인 곳을 맨 위에 모아요.
FOOD_TYPES = {"meat": "고깃집", "chicken": "치킨", "tteok": "떡볶이", "western": "양식", "mood": "분위기 좋은 곳", "cafe": "카페"}
DEFAULT_FIRST_TYPES = ("meat",)
GROUP_TYPES = ("meat", "chicken", "tteok")   # 동아리 회식에서 고를 수 있는 종류
BAB_TYPES = ("western", "mood")              # 밥약·동팅에서 고를 수 있는 종류
BAB_FIRST_TYPES = ("western",)
WESTERN_CATEGORIES = ("양식", "이탈리안", "스테이크", "파스타", "브런치", "레스토랑")
CAFE_CATEGORIES = ("카페", "디저트", "커피", "제과", "베이커리", "빙수", "도넛")
# 블로그 리뷰 요약의 분위기·방문 목적에 이런 말이 있으면 '분위기 좋은 곳'으로 봐요
MOOD_WORDS = ("아늑", "감성", "조용", "차분", "세련", "유럽", "분위기 좋", "따뜻", "데이트", "힐링", "여유")
CHICKEN_CATEGORIES = ("치킨", "닭강정")
TTEOK_CATEGORIES = ("떡볶이",)
# 고깃집 묶음에 올릴 영업 상태 ('확인 필요'인 곳은 점수 순서대로만 보여요)
MEAT_PRIORITY_STATUS = ("active", "likely")


# 별점: 카카오맵 별점은 쓰지 않고, 네이버 플레이스 별점(직접 확인해 data/naver_place.csv 에 적은 값),
# 네이버 블로그 후기의 좋은 말·아쉬운 말 비율, 이 사이트에 승인된 후기 별점을 합쳐 다시 매겨요.
RATING_PRIOR = 4.0        # 근거가 적을 때 끌어당길 기준 별점
RATING_PRIOR_WEIGHT = 2   # 기준 별점을 후기 몇 건만큼으로 볼지 (블로그 별점은 따로 한 번 더 끌어당겨서 작게)
RATING_BLOG_WEIGHT = 0.5  # 블로그 글 1개를 후기 몇 건만큼으로 볼지 (광고성 글이 섞여 있어 낮게)
RATING_BLOG_MAX = 20      # 블로그 글은 최대 이만큼만 반영
RATING_PLACE_MAX = 100    # 네이버 플레이스 별점 참여 수는 최대 이만큼만 반영
RATING_MIN_EVIDENCE = 3   # 근거(가중치 합)가 이보다 적으면 별점을 매기지 않아요
# 블로그 후기는 대부분 칭찬이라 그대로 별점으로 바꾸면 모두 4점대가 돼요. 그래서 가게마다 '글 하나당 평균 평가'를 구한 뒤
# 다른 가게들과 비교해 평균이면 ★4.0, 표준편차 하나만큼 좋으면 +RATING_BLOG_SPREAD 점으로 바꿔요(상대 평가).
RATING_BLOG_CENTER = 4.0
RATING_BLOG_SPREAD = 0.6
RATING_BLOG_MIN_POSTS = 3     # 평가가 담긴 글이 이보다 적으면 블로그 별점을 매기지 않아요
RATING_BLOG_SHRINK = 4        # 글이 적은 가게는 전체 평균 쪽으로 이만큼 끌어당겨요
RATING_BLOG_SD_FLOOR = 0.2    # 상대 평가에 쓸 표준편차의 최솟값 (-2~+2 척도)


# 술 위주 업소로 보고 기본에서 빼는 카테고리 (카카오맵 업종명 기준)
ALCOHOL_FOCUSED_CATEGORIES = ("호프", "요리주점", "술집", "이자카야", "포차", "주점", "바(BAR)", "와인바", "칵테일")
# 일반음식점이지만 저녁에 술 손님이 흔한 업종
ALCOHOL_COMMON_CATEGORIES = ("곱창", "막창", "양꼬치", "육류", "고기", "갈비", "족발", "보쌈", "치킨", "회")


@dataclass
class Weights:
    capacity: float = 15   # 매장이 너무 좁지 않은지 (나누어 앉아도 되므로 비중을 낮춤)
    budget: float = 20
    hours: float = 15
    distance: float = 30  # 가까운 곳을 우선해요
    reputation: float = 15
    status: float = 5


@dataclass
class Settings:
    as_of: date = DATA_AS_OF
    weights: Weights = field(default_factory=Weights)
