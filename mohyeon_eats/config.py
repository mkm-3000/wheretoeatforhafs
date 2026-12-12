"""기준 위치와 판단 기준값. 숫자를 바꾸면 판단 결과도 바뀝니다."""

from dataclasses import dataclass, field
from datetime import date

# 용인한국외국어대학교부설고등학교 (경기 용인시 처인구 모현읍 외대로54번길 50, 지번 왕산리 266)
# 좌표 출처: 카카오맵 장소 8133135, 2026-12-11 확인
SCHOOL_NAME = "용인한국외국어대학교부설고등학교"
SCHOOL_LAT = 37.32972247
SCHOOL_LON = 127.2550247

# 데이터를 확인한 날. 영업 상태(최근 후기 날짜)를 판단하는 기준일입니다.
DATA_AS_OF = date(2026, 12, 11)

# 걷는 거리 추정: 직선거리 × 우회 계수 ÷ 분당 걸음
WALK_DETOUR = 1.35
WALK_M_PER_MIN = 70


# 1인 예상 지출액 기본값(원). 웹페이지·명령줄에서 바꿀 수 있어요.
DEFAULT_BUDGET_PER_PERSON = 15000

# 회식은 주로 고깃집에서 하므로, '고깃집 먼저 보기'를 켜면 조건에 맞는 고깃집을 맨 위에 둡니다.
# 카카오맵 업종명에 아래 말이 들어가거나 가이드 분류가 '고깃집'이면 고깃집으로 봐요.
MEAT_CATEGORIES = ("육류", "고기", "갈비")
MEAT_GUIDE_SECTIONS = ("고깃집",)
# 고깃집 묶음에 올릴 영업 상태 ('확인 필요'인 곳은 점수 순서대로만 보여요)
MEAT_PRIORITY_STATUS = ("active", "likely")


# 술 위주 업소로 보고 기본에서 빼는 카테고리 (카카오맵 업종명 기준)
ALCOHOL_FOCUSED_CATEGORIES = ("호프", "요리주점", "술집", "이자카야", "포차", "주점", "바(BAR)", "와인바", "칵테일")
# 일반음식점이지만 저녁에 술 손님이 흔한 업종
ALCOHOL_COMMON_CATEGORIES = ("곱창", "막창", "양꼬치", "육류", "고기", "갈비", "족발", "보쌈", "치킨", "회")


@dataclass
class Weights:
    capacity: float = 30
    budget: float = 25
    hours: float = 15
    distance: float = 15
    reputation: float = 10
    status: float = 5


@dataclass
class Settings:
    as_of: date = DATA_AS_OF
    weights: Weights = field(default_factory=Weights)
