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


@dataclass
class PayerMode:
    key: str
    label: str
    budget_per_person: int  # 1인 예산(원)
    exclude_alcohol_heavy: bool  # 술 손님이 많은 업소를 감점할지
    note: str


PAYER_MODES = {
    "students": PayerMode(
        "students", "학생들이 각자 부담", 12000, False,
        "학생이 각자 내는 경우예요. 1인 1만 2천 원 안팎을 기준으로 봐요.",
    ),
    "club": PayerMode(
        "club", "동아리비로 결제", 15000, False,
        "동아리 회비로 내는 경우예요. 한 장의 영수증으로 정산하기 쉬운 곳이 편해요.",
    ),
    "teacher": PayerMode(
        "teacher", "선생님(학교 예산) 결제", 20000, True,
        "선생님이나 학교 예산으로 내는 경우예요. 카드 결제와 영수증 발급을 미리 확인하고, 술 손님이 많은 곳은 피하도록 감점해요.",
    ),
}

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
