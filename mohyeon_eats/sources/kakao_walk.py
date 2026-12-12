"""카카오맵 도보 경로 조회 API (2026년 7월 공개, 별도 신청 없이 REST API 키로 사용).

문서: https://developers.kakao.com/docs/ko/kakaomap/rest-api  (도보 경로 조회)
    GET https://dapi.kakao.com/v2/routing/walk
    start_x/start_y, end_x/end_y = 경도/위도(WGS84)
    응답 status == "OK" 일 때 route.properties.totalTime(초), totalDistance(미터)

경로 전체(좌표 목록, 안내 문장)는 저장하지 않고 걸리는 시간과 거리 두 숫자만 씁니다.
"""

from __future__ import annotations

from . import http

URL = "https://dapi.kakao.com/v2/routing/walk"
ROUTE_MODE = "BROAD_FIRST"  # 카카오 기본값: 큰길 우선. 학생 여럿이 걷기에 무난한 길


def route(key: str, start_lat: float, start_lon: float, end_lat: float, end_lon: float,
          mode: str = ROUTE_MODE, fetch=http.get_json) -> dict:
    """{"status": "OK", "sec": 초, "m": 미터} 또는 {"status": 실패 사유}."""
    params = {"start_x": f"{start_lon:.7f}", "start_y": f"{start_lat:.7f}",
              "end_x": f"{end_lon:.7f}", "end_y": f"{end_lat:.7f}", "route_mode": mode}
    try:
        data = fetch(URL, params, {"Authorization": f"KakaoAK {key}"})
    except http.ApiError as e:
        # 키 문제(401/403)나 쿼터 초과(429) 등. 주소에는 좌표만 있고 키는 들어 있지 않아요.
        return {"status": "ERROR", "error": str(e).split(":")[0]}
    status = (data or {}).get("status") or "UNKNOWN"
    if status != "OK":
        return {"status": status}
    p = data["route"]["properties"]
    return {"status": "OK", "sec": int(p["totalTime"]), "m": int(p["totalDistance"])}
