"""표준 라이브러리만 쓰는 간단한 HTTP 도우미 (추가 설치 없이 실행되도록)."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request


class ApiError(RuntimeError):
    pass


def get_json(url: str, params: dict | None = None, headers: dict | None = None,
             timeout: float = 10.0, pause: float = 0.2) -> dict:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:  # type: ignore[attr-defined]
        raise ApiError(f"{e.code} {e.reason}: {url}") from e
    time.sleep(pause)  # 공개 API에 부담을 주지 않도록 요청 사이를 띄웁니다
    return json.loads(body)
