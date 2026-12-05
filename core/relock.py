"""설계 승인 하나로 작업 장부 승인이 따라오게 하는 판정(G6e1 · 도구에 묶이지 않는다 · 시험 = adapters/claude-code/test_final_g6e1.py).

문제(전체 과정 2 중-1): 설계 계획 한 줄을 고치려고 같은 승인을 여섯 번 다시 받았다. 설계 계획을 고치면 그에 따라 작업 장부(목적 · 선행)도 고쳐지는데,
설계 승인 뒤에야 체크리스트를 다시 만들 수 있어(승인된 문서에 기대어 만든다) 다시 만든 장부를 또 승인받게 됐다.
방향: 사용자가 고친 곳을 보고 설계 계획을 한 번 승인하면, 그 고침에서 따라온 작업 장부의 승인을 함께 다시 잠근다. 승인 자체를 없애지 않는다 — 아래 둘이면 따라오지 않고 사용자께 따로 승인받는다.
- 범위가 넓어졌다: 작업이 더해지거나 빠졌고 · 목적과 선행 말고 다른 칸(요구 · 단계 · 영향 범위 · 회차 …)이 바뀌었고 · 선행이 새로 생겼다
- 고친 곳이 사용자께 보이지 않았다: 승인 말씀과 그 바로 앞 AI 답에 그 작업 번호(낱말 경계 · `T-1` 은 `T-10` 에 맞지 않는다)와 바뀐 값(새 목적 글 · 지운 선행의 번호)이 함께 없다 — 번호만 있으면 보인 것이 아니다
G6f1(리뷰 3 새-상-1): 이 파일은 위의 글자 검사까지만 한다(보이지 않았다고 확실한 것을 거른다). 설계 계획이 작업 계획 승인 뒤에 실제로 다시 승인되었는지는 부르는 쪽(spec_pipeline.follow_plan_approval)이 보고,
  글자가 맞아도 그 말씀이 이 고침을 알고 받아들인 말씀인지는 부르는 쪽이 작은 AI 판정(word_match · 종류 follow)으로 이 단계 전환에서 한 번만 가른다(판정을 못 하면 따라오지 않는다). claim_items 가 그 판정에 보낼 줄을 만든다.
shortcut: 글자 검사는 번호와 바뀐 값이 답 어딘가에 함께 있기만 보고(서로 다른 문장에 흩어져 있어도 지나감 — 뒤의 작은 AI 판정이 가른다), 고칠 때 = 판정 없이도 같은 문장 안에서 보이게 할 때.
"""
import re

FOLLOW_COLS = ("목적", "선행")  # 설계 고침에서 따라오는 칸 — 이 밖의 칸이 바뀌면 범위가 달라진 것이다
IGNORED = ("진행 상태",)
ID_EDGE = "A-Za-z0-9_-"  # 작업 번호의 앞뒤에 이 글자가 붙으면 다른 번호의 일부다(한글 조사는 괜찮다 — 「T-1 의」 「T-1을」)


def has_id(text, tid):
    """text 에 작업 번호 tid 가 낱말 경계로 들어 있는가(T-1 이 T-10 · T-1-2 에 맞지 않는다)."""
    return bool(tid) and re.search(rf"(?<![{ID_EDGE}]){re.escape(tid)}(?![{ID_EDGE}])", text or "") is not None


def _squeeze(text):
    return re.sub(r"\s+", "", text or "")


def _ids(text):
    return [x for x in re.split(r"[,\s]+", text or "") if x]


def _by_id(rows):
    out = {}
    for r in rows:
        out[(r.get("작업 ID") or "").strip()] = r
    return out


def follow(old_rows, new_rows, shown):
    """승인한 작업 계획(old_rows)에서 지금 장부(new_rows)로 바뀐 것이 설계 승인에서 따라온 고침뿐이고 사용자께 보였는가 → (참 · 거짓, 까닭 글, 고친 작업 번호 목록).
    shown = 승인 말씀과 그 바로 앞 AI 답을 이은 글."""
    old, new = _by_id(old_rows), _by_id(new_rows)
    if len(old) != len(old_rows) or len(new) != len(new_rows):
        return False, "작업 번호가 겹치는 줄이 있어 어느 작업이 바뀌었는지 가릴 수 없습니다", []
    if set(old) != set(new):
        moved = sorted(set(old) ^ set(new))
        return False, f"작업이 더해지거나 빠졌습니다({' · '.join(moved)}) — 범위가 달라져 작업 계획을 따로 승인받아야 합니다", []
    cols = sorted({c for r in [*old_rows, *new_rows] for c in r if c and c not in IGNORED})
    changed, unseen = [], []
    seen = _squeeze(shown)
    for tid, row in new.items():
        before = old[tid]
        for col in cols:
            a, b = (before.get(col) or "").strip(), (row.get(col) or "").strip()
            if a == b:
                continue
            if col not in FOLLOW_COLS:
                return False, f"작업 {tid} 의 「{col}」 칸이 바뀌었습니다(범위 · 순서에 걸린 칸이라 설계 승인에서 따라오지 않습니다) — 작업 계획을 따로 승인받아야 합니다", []
            if col == "선행" and not set(_ids(b)) <= set(_ids(a)):
                return False, f"작업 {tid} 에 새 선행이 생겼습니다 — 범위가 달라져 작업 계획을 따로 승인받아야 합니다", []
            if col == "목적" and not b:
                return False, f"작업 {tid} 의 목적이 비었습니다(목적을 비우는 일은 설계 승인에서 따라오지 않습니다) — 작업 계획을 따로 승인받아야 합니다", []
            changed.append(tid)
            if col == "목적":  # 그 작업 번호와 새 목적 글이 함께 보여야 한다
                shown_ok = has_id(shown, tid) and _squeeze(b) in seen
            else:  # 선행: 그 작업 번호와 지운 선행의 번호가 함께 보여야 한다(번호만 있으면 무엇이 빠졌는지 모른다)
                shown_ok = has_id(shown, tid) and all(has_id(shown, gone) for gone in _ids(a) if gone not in _ids(b))
            if not shown_ok:
                unseen.append(f"작업 {tid} 의 {col}")
    order_old, order_new = list(old_rows), list(new_rows)
    if [(r.get("작업 ID") or "").strip() for r in order_old] != [(r.get("작업 ID") or "").strip() for r in order_new]:
        pos_old = {(r.get("작업 ID") or "").strip(): i for i, r in enumerate(order_old)}
        for i, r in enumerate(order_new):
            tid = (r.get("작업 ID") or "").strip()
            if pos_old.get(tid) != i:
                changed.append(tid)
                if not has_id(shown, tid):
                    unseen.append(f"작업 {tid} 의 자리")
    changed = list(dict.fromkeys(changed))
    if unseen:
        return False, "고친 곳이 사용자께 보이지 않았습니다(" + " · ".join(dict.fromkeys(unseen)) + " — 승인 말씀과 바로 앞 AI 답에 없습니다) — 고친 곳을 쉬운 말로 보이고 작업 계획을 따로 승인받아야 합니다", changed
    return True, "", changed


def claim_items(old_rows, new_rows):
    """작은 AI 판정(word_match · 종류 follow)에 보낼 줄: 바뀐 작업마다 (작업 번호, 「무엇이 어떻게 바뀌었는가」 한 줄). follow 가 참을 돌려준 뒤에만 부른다(작업 번호가 같고 목적 · 선행 · 자리만 바뀐 때)."""
    old, new = _by_id(old_rows), _by_id(new_rows)
    out = {}
    for tid, row in new.items():
        before = old.get(tid)
        if before is None:
            continue
        parts = []
        for col in FOLLOW_COLS:
            a, b = (before.get(col) or "").strip(), (row.get(col) or "").strip()
            if a != b:
                parts.append(f"{col}을 「{a or '없음'}」 에서 「{b or '없음'}」 으로")
        out[tid] = parts
    ids_old = [(r.get("작업 ID") or "").strip() for r in old_rows]
    ids_new = [(r.get("작업 ID") or "").strip() for r in new_rows]
    if ids_old != ids_new:
        pos_old = {tid: i for i, tid in enumerate(ids_old)}
        for i, tid in enumerate(ids_new):
            if pos_old.get(tid) != i and tid in out:
                out[tid].append(f"차례를 {pos_old.get(tid, -1) + 1} 번째에서 {i + 1} 번째로")
    return [(tid, f"작업 {tid} 의 " + " · ".join(parts) + " 고침") for tid, parts in out.items() if parts]
