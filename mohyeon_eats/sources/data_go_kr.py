"""공공데이터포털(data.go.kr) 인허가 조회 API에서 모현읍 업소만 받아 저장합니다.

    python -m mohyeon_eats fetch-licenses --kind 유흥주점영업 --endpoint <호출 주소>

- 인증키는 환경 변수 DATA_GO_KR_SERVICE_KEY 로 넘깁니다. 공공데이터포털 '마이페이지'의 일반 인증키 중
  'Decoding' 키를 쓰세요(이 코드가 주소에 넣을 때 알아서 인코딩해요).
- 호출 주소는 공공데이터포털에서 '행정안전부_식품_유흥주점영업' 등을 검색해 상세 페이지의
  '호출 주소'(https://apis.data.go.kr/1741000/... 형태)를 그대로 넣으세요. 업종마다 주소가 달라요.
- 도로명주소에 '모현읍'이 들어간 업소만 요청하고(cond[ROAD_NM_ADDR::LIKE]), 한 번에 100건씩 받습니다.
- 받은 결과는 data/localdata/<업종>.json 으로 저장되고, refresh --localdata 로 바로 읽을 수 있어요.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .http import get_json


def _items(page: dict) -> list[dict]:
    """응답 구조가 문서에 없어, 업소 목록으로 보이는 첫 번째 리스트를 찾습니다."""
    stack = [page]
    while stack:
        x = stack.pop(0)
        if isinstance(x, list) and x and all(isinstance(i, dict) for i in x):
            return x
        if isinstance(x, dict):
            if "item" in x and isinstance(x["item"], dict):
                return [x["item"]]
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
    return []


def fetch(endpoint: str, service_key: str, area: str = "모현읍", rows: int = 100, max_pages: int = 50,
          fetch_fn: Callable[..., dict] = get_json) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        data = fetch_fn(endpoint, {"serviceKey": service_key, "pageNo": page, "numOfRows": rows,
                                   "returnType": "json", "cond[ROAD_NM_ADDR::LIKE]": area}, {})
        items = _items(data)
        out.extend(items)
        if len(items) < rows:
            break
    return out


def save(items: list[dict], kind: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}.json"
    path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
