"""K8 REQ-H01-39 — 승인한 작업 계획에 없던 새 일은 사용자의 채택 말씀을 받은 뒤에 시작한다(승인한 계획 안의 작업은 묻지 않고 이어 감).

도구에 묶이지 않는다(파이썬 표준 라이브러리 + 이 폴더의 core). 새 일 = 작업 장부에는 있는데 승인본 작업 계획(승인본/작업계획_<판>.csv)에는 없는 작업.
progress.py adopt <작업 ID> --record <말씀> 이 말씀기록과 대조해(progress.check_record · idea_check.not_adopted_reason) 작업채택기록.jsonl 에 줄을 덧붙인다(AI 가 손으로 못 씀 — core/protect_guard.py).
부르는 곳 = progress.py cmd_task(진행 중 · 끝으로 옮길 때) · work_gate._blocked_reason(코드 쓰기). 승인본이 없으면(계획 승인 전) 새 일을 가릴 기준이 없어 묻지 않는다.
shortcut: 채택 말씀이 이 작업 이야기인지는 보지 않고(말씀기록의 마지막 말씀이 채택 말씀인지만 봄), 승인본은 작업 계획 승인 · carry 가 남긴 사본을 기준으로 한다, 고칠 때 = 다른 일의 말씀으로 채택을 받는 일이 실측될 때.
시험 = adapters/claude-code/test_final_k8.py.
"""
import os

import rework
import wrapup

FILE = "작업채택기록.jsonl"


def _approved_ids(project):
    """승인본 작업 계획의 작업 ID 집합(승인 전이거나 사본이 없으면 None)."""
    import spec_pipeline as sp
    from argparse import Namespace
    entry = sp.load_approvals(Namespace(project=project)).get(sp.PLAN_TARGET)  # K12b2: 승인 기록이 깨졌으면 오류가 올라온다(새 일이 없는 것으로 보고 채택 관문을 풀지 않는다)
    if not isinstance(entry, dict) or not entry.get("판"):
        return None  # 작업 계획 승인 전이다
    kept = sp.plan_copy_path(project, entry["판"])
    if not os.path.exists(kept):
        return None
    return {(r.get("작업 ID") or "").strip() for r in sp.read_csv_rows(kept)}


def is_new(project, tid):
    """이 작업이 승인한 작업 계획에 없던 새 일인가."""
    ids = _approved_ids(project)
    return ids is not None and tid not in ids


def adopted(project, tid):
    return any(r.get("작업") == tid for r in rework.read(project, FILE))


def add(project, tid, record):
    wrapup.append(project, FILE, {"작업": tid, "말씀": record})


def problem(project, row):
    """→ (무슨 일, 고치는 길) 또는 None: 새 일인데 채택 기록이 없으면 글 둘."""
    tid = (row.get("작업 ID") or "").strip()
    if not tid or not is_new(project, tid) or adopted(project, tid):
        return None
    return (f"작업 {tid} 은(는) 사용자가 승인한 작업 계획에 없던 새 일인데 사용자의 채택을 받은 기록이 없습니다",
            f"사용자께 이 일을 왜 더하는지와 무엇이 되면 끝인지를 쉬운 말로 알리고 이대로 시작해도 되는지 여쭙습니다. 하시겠다는 말씀을 한 글자도 바꾸지 말고 "
            f"`python framework/core/progress.py adopt {tid} --record \"<말씀>\" --project .` 로 남긴 뒤 다시 시작합니다(승인한 작업 계획 안의 작업은 다시 묻지 않습니다).")
