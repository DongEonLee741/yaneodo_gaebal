"""4회차 F4b T4-B085 · B075 REQ-H08-08 · 30 · 31 · REQ-H07-124 — 개발이 끝났다는 기록과 끝난 뒤의 요청 접수.

- 개발끝기록.jsonl: progress.py all-done 이 끝났다고 해도 되는 조건을 모두 지났을 때만 한 줄 덧붙인다. 프로그램 전체를 따로 평가하는 인수 단계는 두지 않으므로 이 기록이 곧 「개발의 끝」이다.
- 접수기록.jsonl: progress.py intake 가 요청 하나를 세 종류 가운데 하나로 덧붙인다. 개발이 끝나기 전 = 「이번 개발의 일」 · 끝난 뒤 = 「보완 · 업데이트」(기본) · 완성된 소프트웨어에 기능을 더하는 일은 사용자 말씀이 있어야 「업그레이드」.
두 파일은 AI 가 손으로 쓰지 못한다(core/protect_guard.py 기록 목록). 보완인지 새 요구(업그레이드)인지 가리는 판단은 기계가 못 하고 사용자 말씀과 core/instructions.md 의 지침이 맡는다.
시험 = adapters/claude-code/test_round4_f4b.py.
"""
import os
import json

import rework

FINISH_FILE = "개발끝기록.jsonl"
INTAKE_FILE = "접수기록.jsonl"
THIS, FIX, UPGRADE = "이번 개발의 일", "보완 · 업데이트", "업그레이드"
KINDS = (THIS, FIX, UPGRADE)
NO_REVIEW = "전체를 다시 평가하는 단계 없이"


def append(project, name, row):
    with open(os.path.join(project, name), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": rework.stamp()}, ensure_ascii=False) + "\n")


def finished(project):
    return bool(rework.read(project, FINISH_FILE))


def record_finish(project, requirements, tasks, skipped, simulated):
    append(project, FINISH_FILE, {"요구": requirements, "작업": tasks, "넘어간 요구": list(skipped), "흉내 낸 환경": list(simulated)})


def finish_text():
    return ("개발이 끝났다고 보고합니다 — 마지막 작업 단위까지 요구의 검증이 모두 통과해, 프로그램 전체를 다시 평가하는 별도 단계(인수 단계) 없이 끝냅니다. "
            "이 뒤에 들어오는 요청은 보완 · 업데이트로 접수합니다(progress.py intake).")


def finish_line(project):
    """report 에 붙는 한 줄(끝난 기록이 없으면 빈 글)."""
    rows = rework.read(project, FINISH_FILE)
    if not rows:
        return ""
    last = rows[-1]
    return f"개발 끝: {str(last.get('at') or '')[:19]} 에 끝났다고 보고함 · 요구 {last.get('요구')} · 작업 {last.get('작업')} · {NO_REVIEW} 끝냄"


def kind_for(project, upgrade):
    """→ (종류 또는 None, 거절 까닭). 업그레이드는 개발이 끝난 프로그램에만 쓴다."""
    done = finished(project)
    if upgrade and not done:
        return None, "업그레이드는 완성된 소프트웨어에 기능을 더하는 일인데 아직 개발이 끝나지 않았습니다(all-done 이 끝났다고 한 기록이 없습니다) — 지금 요청은 이번 개발의 일입니다. --upgrade 없이 접수하십시오"
    if upgrade:
        return UPGRADE, ""
    return (FIX if done else THIS), ""


PROCESSED = "처리한 접수"


def open_intakes(project):
    """개발이 끝난 기록 뒤에 접수되었고 아직 고침으로 처리되지 않은 접수 줄들(개발이 끝나지 않았으면 빈 목록)."""
    done = rework.read(project, FINISH_FILE)
    if not done:
        return []
    fin = str(done[-1].get("at") or "")
    rows = rework.read(project, INTAKE_FILE)
    used = {str(r.get(PROCESSED)) for r in rows if r.get(PROCESSED)}
    return [r for r in rows if r.get("종류") in KINDS and str(r.get("at") or "") > fin and str(r.get("at")) not in used]


def intake_problem(project, what):
    """F24 REQ-H07-124 · REQ-H08-31: 개발이 끝난 뒤 새 요청에 따른 고침(작은 수정 · 앞 단계로 돌아가기)을 시작하려면 그 요청이 접수 기록(progress.py intake)에 있어야 한다 → 막는 까닭 글 또는 빈 글.
    shortcut: 접수가 그 요청의 것인지(요청 글이 고침과 이어지는지)는 못 보고 「끝난 뒤 접수가 하나 남아 있는지」만 본다(보완인지 새 요구인지 가르는 판단은 사용자 말씀과 지침 몫), 고칠 때 = 접수와 다른 일을 고친 일이 실제로 나올 때."""
    if not finished(project) or open_intakes(project):
        return ""
    return (f"개발이 끝난 뒤의 요청이라 {what} 전에 그 요청을 접수해야 합니다 — 접수한 기록이 없습니다. "
            "`python <프레임워크 폴더>/core/progress.py intake \"<사용자가 하신 요청 한 줄>\" --project .` 로 접수합니다(사용자께 다시 여쭙지 않습니다 · 완성된 프로그램에 기능을 더하는 일이면 사용자께서 그렇게 말씀하신 말씀을 --upgrade --record 로 함께 적습니다)")


def take_intake(project):
    """고침을 시작했으면 가장 오래된 열린 접수 하나를 처리한 것으로 적는다(접수 하나는 고침 하나에만 쓰인다)."""
    rows = open_intakes(project)
    if rows:
        append(project, INTAKE_FILE, {PROCESSED: str(rows[0].get("at"))})


def counts_line(project):
    rows = rework.read(project, INTAKE_FILE)
    if not rows:
        return ""
    got = [sum(1 for r in rows if r.get("종류") == k) for k in KINDS]
    return "접수: " + " · ".join(f"{k} {n}" for k, n in zip(KINDS, got))
