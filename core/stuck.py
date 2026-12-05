"""4회차 F4b T4-B089 REQ-H08-26 · 28 — 구현 중 채울 수 없거나 모호한 요구는 그 요구에 기대는 작업을 멈추고 논의 단계로 돌려보낸다.

progress.py stuck <REQ-n> --kind <채울 수 없음|모호함> --why <까닭> 이 논의로돌아감.jsonl 에 멈춤 줄을 덧붙이고(AI 가 손으로 못 씀), 사용자께 그대로 전할 글을 낸다.
progress.py unstick <REQ-n> --record <말씀> 은 사용자가 논의해 정하신 말씀이 말씀기록에 있을 때만 풀림 줄을 덧붙인다.
멈춤이 걸린 요구가 든 작업과, 그 작업이 끝나야 시작하는 뒤 작업(선행으로 이어진 것)은 progress.py task 가 진행 중 · 끝으로 옮기지 않는다. report · round-report 가 풀릴 때까지 같은 말을 되풀이하고 all-done 이 막는다.
채울 수 없는지 · 모호한지를 가리는 일은 기계가 못 하고(AI 판단) core/instructions.md 의 지침이 맡는다. 시험 = adapters/claude-code/test_round4_f4b.py.
"""
import rework
import wrapup
import work_plan

FILE = "논의로돌아감.jsonl"
KINDS = ("채울 수 없음", "모호함")


def open_rows(project):
    """→ {요구 번호: 멈춤 줄}: 마지막 줄이 멈춤인 요구."""
    state = {}
    for r in rework.read(project, FILE):
        if r.get("event") == "stop":
            state[r.get("요구")] = r
        elif r.get("event") == "release":
            state.pop(r.get("요구"), None)
    return state


def stopped_tasks(project, tasks, reqs=None):
    """멈춘 요구에 기대는 작업 ID 목록(그 요구가 든 작업 + 그 작업이 끝나야 하는 뒤 작업)."""
    wanted = set(open_rows(project) if reqs is None else reqs)
    return work_plan.dependent_tasks(tasks, wanted) if wanted else []


def add(project, req, kind, why, tasks):
    wrapup.append(project, FILE, {"event": "stop", "요구": req, "종류": kind, "까닭": why, "멈춘 작업": tasks})


def release(project, req, record):
    wrapup.append(project, FILE, {"event": "release", "요구": req, "말씀": record})


def user_text(req, kind, why, tasks):
    shut = " · ".join(tasks) if tasks else "없음"
    verb = "채울 수 없습니다" if kind == KINDS[0] else "무엇을 뜻하는지 분명하지 않습니다"
    return (f"요구 {req} 은(는) {verb} — 까닭: {why}\n"
            f"그 요구에 기대는 작업({shut})은 멈추고 논의 단계로 돌아갑니다. 이 요구와 관계없는 작업은 계속할 수 있습니다.\n"
            f"사용자께 이 말을 그대로 전하고 어떻게 할지 함께 정합니다(요구를 고치거나, 다른 길을 찾거나, 빼기로 하거나). 정하신 말씀을 받으면 "
            f"unstick {req} --record <말씀> 으로 남겨 멈춤을 풉니다(명세를 고쳐야 하면 명세 승인 절차를 다시 밟습니다).")


def report_lines(project):
    """report · round-report 에 붙는 줄(멈춘 요구가 없으면 빈 목록)."""
    rows = open_rows(project)
    if not rows:
        return []
    out = [f"논의로 돌아간 요구 {len(rows)}건(풀릴 때까지 그 요구에 기대는 작업은 멈춥니다 · 사용자께 그대로 알립니다):"]
    for req, r in rows.items():
        out.append(f"  - {req}({r.get('종류')}): {r.get('까닭')} · 멈춘 작업 {' · '.join(r.get('멈춘 작업') or []) or '없음'}")
    return out
