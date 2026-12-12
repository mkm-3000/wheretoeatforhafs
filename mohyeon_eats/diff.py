"""두 시점의 데이터(restaurants.json)를 비교해, 사람이 읽을 변경 요약(마크다운)을 만듭니다.
매달 자동 점검이 이 요약으로 커밋 메시지와 이슈를 씁니다."""

from __future__ import annotations

import json
from pathlib import Path


def _load(path) -> dict[str, dict]:
    p = Path(path)
    if not p.exists():
        return {}
    return {(r.get("kakao_id") or r["name"]): r for r in json.loads(p.read_text(encoding="utf-8"))}


def summarize(before_path, after_path, report_path=None) -> tuple[str, int]:
    before, after = _load(before_path), _load(after_path)
    lines: list[str] = []
    changed = 0

    status_changes = []
    for k, a in after.items():
        b = before.get(k)
        if not b:
            continue
        if b["status"]["code"] != a["status"]["code"] or b["status"]["label"] != a["status"]["label"]:
            status_changes.append(f"- **{a['name']}**: {b['status']['label']} → {a['status']['label']}")
        if b["alcohol"]["level"] != a["alcohol"]["level"]:
            status_changes.append(f"- **{a['name']}** 술 판단: {b['alcohol']['label']} → {a['alcohol']['label']}")
        sb_b = {v["name"] for v in b.get("same_building_adult") or []}
        sb_a = {v["name"] for v in a.get("same_building_adult") or []}
        if sb_b != sb_a:
            status_changes.append(f"- **{a['name']}** 같은 건물 유흥·단란주점: {', '.join(sorted(sb_b)) or '없음'} → {', '.join(sorted(sb_a)) or '없음'}")
    if status_changes:
        lines += ["### 상태가 바뀐 가게", *status_changes, ""]
        changed += len(status_changes)

    added = [after[k]["name"] for k in after if k not in before]
    removed = [before[k]["name"] for k in before if k not in after]
    if added:
        lines += ["### 새로 들어온 가게", *[f"- {n}" for n in added], ""]
        changed += len(added)
    if removed:
        lines += ["### 목록에서 빠진 가게", *[f"- {n}" for n in removed], ""]
        changed += len(removed)

    if report_path and Path(report_path).exists():
        rep = json.loads(Path(report_path).read_text(encoding="utf-8"))
        kakao = rep.get("kakao") or {}
        known = set(after)
        new = [c for c in kakao.get("new_candidates") or [] if c.get("kakao_id") not in known]
        # 이번 실행에서 카카오를 실제로 확인했을 때만 알립니다(지난 결과를 이어 쓴 경우 제외)
        if new and kakao.get("checked_on") == rep.get("generated"):
            lines += ["### 카카오맵에서 새로 찾은 음식점 (사람이 보고 추가할지 정해 주세요)",
                      *[f"- {c['name']} · {c.get('category') or ''} · {c.get('address') or ''}" for c in new[:40]], ""]
            changed += len(new)
        pending = [after[k]["name"] for k in kakao.get("missed") or []
                   if k in after and k not in (kakao.get("delisted") or [])]
        if pending and kakao.get("checked_on") == rep.get("generated"):
            # 상태는 바꾸지 않고 알리기만 합니다(검색 누락일 수 있음). 다음 점검에서도 못 찾으면 '내려감'으로 바뀌어요.
            lines += ["### 이번 지도 검색에서 못 찾은 곳 (상태는 그대로, 다음 점검에서 다시 확인)",
                      *[f"- {n}" for n in pending], ""]

    if not lines:
        return "이번 점검에서 바뀐 점이 없어요.\n", 0
    return "\n".join(lines), changed
