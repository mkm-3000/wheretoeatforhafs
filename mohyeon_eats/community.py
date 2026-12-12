"""후기와 영업 상태 제보를 다룹니다.

- 이슈 본문(GitHub 이슈 양식, 익명 후기 중계 서버가 만든 이슈 모두 같은 '### 항목' 형식)을 읽어
  data/reviews.csv 또는 data/manual_status.csv 에 한 줄로 더합니다. 관리자가 '승인' 라벨을 붙였을 때만 실행돼요.
- 승인된 후기를 가게별로 모아 판단(자리, 실제 1인 비용, 별점)에 씁니다.
"""

from __future__ import annotations

import csv
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEWS = ROOT / "data" / "reviews.csv"
MANUAL = ROOT / "data" / "manual_status.csv"

REVIEW_FIELDS = ["issue", "approved_on", "kakao_id", "name", "rating", "people", "cost", "seating", "vibe", "visited", "text", "channel"]

# 이슈 본문의 '### 제목' → 내부 이름
HEADINGS = {
    "가게": "place", "가게 이름": "place",
    "별점": "rating",
    "함께 간 인원": "people",
    "1인 실제 비용": "cost", "1인 실제 비용(원)": "cost",
    "여럿이 앉기": "seating",
    "저녁 분위기": "vibe",
    "방문 시기": "visited",
    "한 줄 후기": "text",
    "지금 상태": "status",
    "확인한 날짜": "date",
    "확인 방법": "how",
    "메모": "note",
    "카카오 장소 번호": "kakao_id",
}
SEATING = {"편했다": "good", "보통": "ok", "어려웠다": "bad", "모름": ""}
VIBE = {"조용했다": "quiet", "보통": "normal", "술손님 많았다": "drinking", "모름": ""}
STATUS = {"폐업": "closed", "휴업": "paused", "영업 중": "open"}
_PRIVATE = re.compile(r"(?:https?://|www\.)\S+|[\w.+-]+@[\w-]+\.\w+|01[016789][-\s]?\d{3,4}[-\s]?\d{4}|0\d{1,2}[-\s]?\d{3,4}[-\s]?\d{4}")


def parse_body(body: str) -> dict:
    """'### 제목\\n\\n값' 형식의 본문을 사전으로 바꿉니다. 비어 있으면 None."""
    out: dict = {}
    for block in re.split(r"^###\s+", body or "", flags=re.M)[1:]:
        title, _, value = block.partition("\n")
        key = HEADINGS.get(title.strip())
        if not key:
            continue
        value = value.strip()
        out[key] = None if value in ("", "_No response_", "None") else value
    return out


def _int(v, lo, hi):
    try:
        n = int(re.sub(r"[^\d]", "", str(v)))
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def resolve_place(text: str | None, kakao_id: str | None, records: list[dict]) -> dict | None:
    if kakao_id:
        for r in records:
            if kakao_id in (r.get("kakao_id"), r.get("map_id")):  # 카카오맵에 없는 가게는 map_id 로 찾아요
                return r
    if not text:
        return None
    t = re.sub(r"\s+", "", text.split("(")[0])
    exact = [r for r in records if re.sub(r"\s+", "", r["name"]) == t]
    if exact:
        return exact[0]
    part = [r for r in records if t and (t in re.sub(r"\s+", "", r["name"]) or re.sub(r"\s+", "", r["name"]) in t)]
    return part[0] if len(part) == 1 else None


def review_row(issue: dict, fields: dict, place: dict | None, approved_on: str) -> dict:
    rating = _int((fields.get("rating") or "").count("★") or fields.get("rating"), 1, 5)
    text = (fields.get("text") or "").strip().replace("\r", "")
    text = _PRIVATE.sub("[지움]", text)[:300]
    visited = fields.get("visited") or ""
    visited = visited if re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", visited) else ""
    return {
        "issue": issue["number"],
        "approved_on": approved_on,
        "kakao_id": (place or {}).get("kakao_id") or (place or {}).get("map_id") or "",
        "name": (place or {}).get("name") or (fields.get("place") or "").strip()[:40],
        "rating": rating or "",
        "people": _int(fields.get("people"), 1, 60) or "",
        "cost": _int(fields.get("cost"), 1000, 200000) or "",
        "seating": SEATING.get((fields.get("seating") or "").strip(), ""),
        "vibe": VIBE.get((fields.get("vibe") or "").strip(), ""),
        "visited": visited,
        "text": text,
        "channel": "익명" if any(l in ("익명", "anonymous") for l in issue.get("labels", [])) else "GitHub",
    }


def _append(path: Path, fields: list[str], row: dict) -> None:
    new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerow(row)


def ingest(issue: dict, records: list[dict], approved_on: str) -> tuple[str, str]:
    """승인된 이슈 하나를 데이터에 더합니다. (종류, 사람이 읽을 결과)를 돌려줘요."""
    labels = [l["name"] if isinstance(l, dict) else l for l in issue.get("labels", [])]
    issue = {**issue, "labels": labels}
    fields = parse_body(issue.get("body") or "")
    if "후기" in labels:
        if any(r["issue"] == str(issue["number"]) for r in load_reviews()):
            return "후기", "이미 반영된 후기예요."
        place = resolve_place(fields.get("place"), fields.get("kakao_id"), records)
        row = review_row(issue, fields, place, approved_on)
        if not row["rating"] and not row["text"]:
            return "후기", "별점과 후기가 모두 비어 있어 반영하지 않았어요."
        _append(REVIEWS, REVIEW_FIELDS, row)
        where = place["name"] if place else f"'{row['name']}'(목록에 없는 이름이라 웹페이지에는 아직 안 보여요)"
        return "후기", f"{where} 후기로 반영했어요."
    if "상태 제보" in labels:
        status = STATUS.get((fields.get("status") or "").strip())
        place = resolve_place(fields.get("place"), fields.get("kakao_id"), records)
        if not status or not place:
            return "상태 제보", "가게 이름이나 상태를 알아보지 못해 반영하지 않았어요. data/manual_status.csv 에 직접 적어 주세요."
        date = fields.get("date") or approved_on
        note = " · ".join(filter(None, [fields.get("how"), (fields.get("note") or "")[:120]]))
        name = (place.get("guide") or {}).get("name") or place["name"]
        _append(MANUAL, ["name", "status", "date", "source", "note"],
                {"name": name, "status": status, "date": date, "source": f"제보 #{issue['number']}", "note": note or "제보"})
        return "상태 제보", f"{place['name']}을(를) '{fields.get('status')}'(으)로 반영했어요."
    return "기타", "후기나 상태 제보 이슈가 아니라 반영하지 않았어요."


def load_reviews(path: Path = REVIEWS) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summarize(reviews: list[dict]) -> dict[str, dict]:
    """가게(kakao_id)별 후기 요약."""
    by: dict[str, list[dict]] = {}
    for r in reviews:
        if r.get("kakao_id"):
            by.setdefault(r["kakao_id"], []).append(r)
    out = {}
    for kid, rs in by.items():
        ratings = [int(r["rating"]) for r in rs if r.get("rating")]
        costs = [int(r["cost"]) for r in rs if r.get("cost")]
        big_ok = [r for r in rs if r.get("people") and int(r["people"]) >= 5 and r.get("seating") in ("good", "ok")]
        big_bad = [r for r in rs if r.get("seating") == "bad"]
        recent = sorted(rs, key=lambda r: (r.get("visited") or "", int(r["issue"])), reverse=True)[:5]
        out[kid] = {
            "count": len(rs),
            "rating_avg": round(statistics.mean(ratings), 2) if ratings else None,
            "rating_n": len(ratings),
            "cost_median": int(statistics.median(costs)) if costs else None,
            "cost_n": len(costs),
            "group_ok": len(big_ok), "seating_bad": len(big_bad),
            "drinking": sum(1 for r in rs if r.get("vibe") == "drinking"),
            "recent": [{k: r.get(k) for k in ("visited", "rating", "people", "cost", "seating", "vibe", "text", "channel")} for r in recent],
        }
    return out


def ingest_event(event_path: str, today: str) -> str:
    from . import build
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    issue = event["issue"]
    records = build.main()
    kind, msg = ingest(issue, records, today)
    return f"{kind}: {msg}"


def _yaml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_issue_templates(records: list[dict], folder: Path = ROOT / ".github" / "ISSUE_TEMPLATE") -> None:
    """후기·상태 제보 양식의 가게 목록을 지금 데이터로 다시 씁니다(지도에 있는 가게, 가나다순)."""
    folder.mkdir(parents=True, exist_ok=True)
    names = sorted({r["name"] for r in records if r.get("kakao_id") or r.get("map_id")})
    options = "\n".join(f"        - {_yaml_str(n)}" for n in names + ["목록에 없음 (메모에 적어 주세요)"])
    all_names = sorted({(r.get("guide") or {}).get("name") or r["name"] for r in records if r["status"]["code"] != "street"})
    status_options = "\n".join(f"        - {_yaml_str(n)}" for n in all_names + ["목록에 없음 (메모에 적어 주세요)"])
    (folder / "1-review.yml").write_text(REVIEW_TEMPLATE.replace("{{OPTIONS}}", options), encoding="utf-8")
    (folder / "2-status.yml").write_text(STATUS_TEMPLATE.replace("{{OPTIONS}}", status_options), encoding="utf-8")


REVIEW_TEMPLATE = """# 이 파일은 python -m mohyeon_eats build 가 데이터로 다시 만들어요. 가게 목록을 손으로 고치지 마세요.
name: 회식 후기 남기기
description: 다녀온 가게의 회식 후기를 남겨 주세요. 관리자가 확인한 뒤 웹페이지에 반영돼요.
title: "[후기] "
labels: ["후기", "검토 대기"]
body:
  - type: markdown
    attributes:
      value: |
        GitHub 아이디가 드러나는 게 싫다면 웹페이지의 '익명 후기 남기기'를 쓰세요.
        전화번호, 이메일, 인터넷 주소, 다른 사람의 실명은 적지 말아 주세요. 적으면 지워서 반영해요.
  - type: dropdown
    id: place
    attributes:
      label: 가게
      options:
{{OPTIONS}}
    validations:
      required: true
  - type: dropdown
    id: rating
    attributes:
      label: 별점
      options: ["★★★★★ (5)", "★★★★ (4)", "★★★ (3)", "★★ (2)", "★ (1)"]
    validations:
      required: true
  - type: input
    id: people
    attributes:
      label: 함께 간 인원
      placeholder: "6"
  - type: input
    id: cost
    attributes:
      label: 1인 실제 비용
      description: 원 단위 숫자만 (예 12000)
  - type: dropdown
    id: seating
    attributes:
      label: 여럿이 앉기
      options: ["편했다", "보통", "어려웠다", "모름"]
  - type: dropdown
    id: vibe
    attributes:
      label: 저녁 분위기
      options: ["조용했다", "보통", "술손님 많았다", "모름"]
  - type: input
    id: visited
    attributes:
      label: 방문 시기
      placeholder: "2026-12"
  - type: textarea
    id: text
    attributes:
      label: 한 줄 후기
      description: 300자까지 반영돼요.
"""

STATUS_TEMPLATE = """# 이 파일은 python -m mohyeon_eats build 가 데이터로 다시 만들어요. 가게 목록을 손으로 고치지 마세요.
name: 영업 상태 제보
description: 문을 닫았거나 쉬는 가게, 다시 연 가게를 알려 주세요. 관리자가 확인한 뒤 반영돼요.
title: "[상태 제보] "
labels: ["상태 제보", "검토 대기"]
body:
  - type: dropdown
    id: place
    attributes:
      label: 가게
      options:
{{OPTIONS}}
    validations:
      required: true
  - type: dropdown
    id: status
    attributes:
      label: 지금 상태
      options: ["폐업", "휴업", "영업 중"]
    validations:
      required: true
  - type: input
    id: date
    attributes:
      label: 확인한 날짜
      placeholder: "2026-12-11"
  - type: dropdown
    id: how
    attributes:
      label: 확인 방법
      options: ["직접 가 봄", "전화해 봄", "간판·안내문을 봄", "다른 사람에게 들음"]
  - type: textarea
    id: note
    attributes:
      label: 메모
"""
