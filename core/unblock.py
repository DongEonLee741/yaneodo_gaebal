"""잘못 막힌 일을 한 번 푸는 탈출구(도구에 묶이지 않는 핵심 · cost_guard 에서 옮김).

T-U01-006 · TF-B021 REQ-H02-64.
탈출구 = 프로젝트 폴더 unblock.json: {"<칸>": "<막힌 것 그대로>", "reason": "<사용자 말씀 · 날짜>"} → 그 것만 한 번 풀고 unblock_log.jsonl 에 덧붙인 뒤 지운다.
칸 = "command"(비용 명령 · cost_guard) · "delegation"(하위 에이전트 위임 글 · delegation_guard).
부르는 곳 = core/cost_guard.py · core/delegation_guard.py · 시험 = adapters/claude-code/test_hook.py.
"""
import json
import os
from datetime import datetime


# shortcut: 기록 폴더가 아직 정해지지 않아 탈출구와 그 기록을 프로젝트 폴더 바로 아래에 두고, 허락 창에서 거절해도 탈출구는 쓰인 것으로 기록되며 탈출구를 지우지 못해 풀지 않은 때에도 기록에 한 줄이 남고, 까닭이 정말 사용자의 말인지는 확인하지 못한다(AI 가 적을 수 있음 · B2 리뷰 1차 지적 4), 고칠 때 = 기록 폴더를 정하는 단계에서 그 폴더로 옮기며 창의 결과도 기록한다
def release(project, key, value, name):
    """탈출구가 이 것을 까닭과 함께 적었으면 기록을 덧붙이고 탈출구를 지운다 → (풀림, 풀렸으면 까닭 · 아니면 알릴 문제)."""
    path = os.path.join(project, "unblock.json")
    if not os.path.exists(path):
        return False, ""
    try:
        with open(path, encoding="utf-8-sig") as f:
            e = json.load(f)
        if e.get(key) != value:
            return False, ""
        why = e.get("reason")
    except (OSError, ValueError, AttributeError) as err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return False, f"탈출구 {path} 를 읽지 못해서 풀지 않았습니다({err})."
    if not isinstance(why, str) or not why.strip():
        return False, f"탈출구 {path} 에 까닭이 비어 있어서 풀지 않았습니다."
    # 기록을 먼저 쓴다: 기록 없이는 풀리지 않는다 · 지우기가 실패하면 풀지 않지만 기록에 한 줄이 남는다
    log = os.path.join(project, "unblock_log.jsonl")
    try:
        with open(log, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), key: value, "entry": name, "reason": why},
                               ensure_ascii=False) + "\n")
    except OSError as err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return False, f"탈출구 기록 {log} 를 남기지 못해서 풀지 않았습니다({err})."
    try:
        os.remove(path)
    except OSError as err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return False, f"탈출구 {path} 를 지우지 못해서 풀지 않았습니다({err})."
    return True, why
