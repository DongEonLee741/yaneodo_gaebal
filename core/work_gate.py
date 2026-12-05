"""G4 — 코드 쓰기 관문이 멈춤 상태 · 실패 · 단계를 직접 읽는다(AI 가 신고하지 않아도 걸린다).

부르는 곳 = adapters/claude-code/hook.py 의 파일 도구 판정. 3회차 흐름을 켠 프로젝트(work_plan.flow_on)의 개발 단계에서만 걸리고, 문서 · 시험 파일은 지나간다(막는 글이 시키는 길이 시험 파일 쓰기이기도 하다).
- REQ-H08-26 · H01-19: 논의로 돌아간 요구(stuck.py)와 풀리지 않은 부딪힘(부딪힘.json)에 기대는 작업의 코드 쓰기를 막는다. 관계없는 작업은 지나간다.
- 현재 작업이 없는 코드 쓰기를 막는다: 장부에서 「진행 중」 인 작업이 없으면 어느 작업인지 고르게 안내하고(task <ID> 진행 중), 진행 중인 작업이 여럿인데 이 파일이 어느 작업 범위에도 없으면 고르게 안내한다.
- REQ-H01-15 · H01-18: 승인 전인 기술 결정이 있으면 코드 쓰기를 막고, 의존성 파일에 설계 계획 · 기술 결정에 없는 부품이 더해지면 기술 결정 절차로 안내한다.
- REQ-H07-54 · H07-50: 같은 모양의 시험 실패가 세 번 이어졌으면(repeat_guard 가 test-run 기록에서 셈) 코드 · 시험 파일 쓰기를 멈추고 논의로 돌린다(사용자의 새 말씀이 오면 풀림).
  통과한 적 있는 시험이 깨졌는데(고침 뒤의 실패) 버그를 열지 않았으면 코드 고치기를 버그 절차로 안내한다. 새 기능의 시험을 먼저 쓴 정상 주기(test-first 기록이 마지막 통과 뒤에 있음)는 지나간다.
- REQ-H08-77: 다음 회차 작업의 코드 쓰기는 앞 회차 끝 리뷰의 통과 기록을 여기서 직접 본다(code_review.round_start_problem).
shortcut: 현재 작업은 장부의 「진행 중」 으로만 알고(가지 이름은 여럿일 때 고르는 데만 씀), 의존성 파일은 requirements*.txt · package.json 만 읽고(pyproject.toml · Pipfile 등은 못 봄), 같은 문제인지는 시험 출력의 모양(repeat_guard)으로만 본다, 고칠 때 = 다른 의존성 파일 꼴이 실제로 쓰일 때 · 새 기능 주기를 버그로 잘못 잡는 일이 나올 때.
시험 = adapters/claude-code/test_final_g4.py.
"""
import json
import os
import re
import subprocess
from datetime import datetime

FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
MARK = "작업 관문 —"
FW = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CALL = f"python {FW}/core"
DEP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*")


def _msg(what, why, user, ai):
    return ("이 변경만 멈췄습니다. 읽는 일과 시험 · 문서를 쓰는 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {MARK} {what} 아직 바뀐 것은 없습니다.\n"
            f"까닭: {why}\n"
            f"사용자가 하실 일: {user}\n"
            f"AI 가 할 일: {ai}")


def _target(tool_input, project, cwd):
    """프로젝트 안 파일이면 프로젝트 기준 상대 경로(슬래시), 아니면 None(밖 · 프레임워크 폴더 안)."""
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return None
    from protect_guard import _full
    full = os.path.normcase(os.path.realpath(_full(cwd if isinstance(cwd, str) and cwd else project, shown)))
    root = os.path.normcase(os.path.realpath(project))
    fw = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    if not full.startswith(root + os.sep) or full == fw or full.startswith(fw + os.sep):
        return None
    return os.path.relpath(full, root).replace(os.sep, "/")


def _runs(project):
    import rework
    return rework.read(project, rework.CODE_RUNS)


def _failure_stop(project):
    import repeat_guard
    n = repeat_guard.failure_streak(project)
    if n < repeat_guard.FAIL_STOP:
        return None
    return _msg(f"같은 시험이 같은 모양으로 {n}번 연속 실패했습니다(세 번 실패). 코드와 시험 파일 쓰기를 멈췄습니다.",
                "같은 방법을 되풀이하면 시간과 사용량만 쓰고 틀린 짐작이 굳어집니다. 프레임워크가 시험 실행 기록에서 직접 센 것이라 AI 가 알리지 않아도 멈춥니다.",
                "AI 의 설명을 보시고 어떻게 할지 말씀해 주십시오(말씀하시면 다시 이어 갑니다).",
                "접근 방법 자체(원인 짐작이 맞았는지 · 다른 길은 없는지)를 다시 보고 사용자께 쉬운 말로 알려 논의합니다. 사용자의 새 말씀이 오면 셈이 처음부터 다시 시작되어 풀립니다.")


TEST_WORD = re.compile(r"[\w.\-/\\:]+\.(?:py|js|mjs|cjs|ts|tsx|jsx|rb|go|rs|java|kt|cs|php)\b")
DOTTED = re.compile(r"\(([A-Za-z_]\w*(?:\.\w+)+)\)")  # unittest 가 실패한 시험을 적는 꼴: (tests.test_a.TestA.test_x)


def _test_files(project):
    """프로젝트 안 시험 파일 {상대 경로(소문자 · 슬래시): 고친 시각}. 프레임워크 폴더 · 점으로 시작하는 폴더 · node_modules · venv 는 보지 않는다."""
    from repo_guard import _is_test_file
    fw = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    out = {}
    for dirpath, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", "venv")
                   and os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) != fw]
        for n in names:
            rel = os.path.relpath(os.path.join(dirpath, n), project).replace(os.sep, "/")
            if _is_test_file(rel, project):
                try:
                    out[rel.lower()] = datetime.fromtimestamp(os.path.getmtime(os.path.join(dirpath, n)))
                except OSError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("work_gate:_test_files", _err, project)
                    continue  # 수정 시각을 못 읽는 시험 파일 하나는 목록에서 뺀다
    return out


def _named_tests(text, known):
    """시험 실패 출력 글이 이름으로 가리키는 시험 파일들(known 안의 상대 경로). 파일 경로 꼴과 unittest 의 점 이름 꼴을 읽는다.
    shortcut: 출력에 파일 이름이 없는 시험 실행기(이름 없이 개수만 보이는 것)는 못 읽는다 — 그때는 「통과 뒤에 시험 파일을 썼는가」로만 가름, 고칠 때 = 그런 실행기를 쓰는 프로젝트가 실제로 막다른 길을 만날 때."""
    toks = [t.replace("\\", "/").lower() for t in TEST_WORD.findall(text or "")]
    for dotted in DOTTED.findall(text or ""):
        parts = dotted.lower().split(".")
        toks += ["/".join(parts[:k]) + ".py" for k in range(1, len(parts) + 1)]
    return {rel for rel in known for t in toks if rel == t or rel.endswith("/" + t) or t.endswith("/" + rel)}


def _in_active_scope(rel, rows):
    """이 시험 파일이 지금 진행 중인 작업의 영향 범위 안인가(지금 만드는 작업의 시험이 덜 된 채 실패한 것은 정상 개발이다)."""
    import scope_guard
    import work_plan
    return any(scope_guard._inside(rel, e) for r in rows if (r.get("진행 상태") or "").strip() == "진행 중"
               for e in [x.lstrip("./").rstrip("/") for x in work_plan.scope_tokens(r.get("영향 범위"))])


def _regression_without_bug(project):
    """통과한 적 있는 시험이 깨졌는데 버그를 열지 않았는가 → 막는 글 또는 None. G6a 중-3: 현재 진행 중인 작업 범위 안의 실패 · 마지막 통과 뒤에 쓰거나 고친 시험의 실패는 정상 개발이고,
    앞서 끝낸 작업이나 예전부터 있던 시험이 깨진 것만 버그 절차로 안내한다(깨진 시험 이름은 실패 출력에서 읽는다). 이름을 못 읽는 출력은 통과 뒤에 시험 파일을 썼거나 실제 실패에 기댄 시험 먼저 기록이 있으면 정상으로 본다."""
    import bug_fix
    import rework
    runs = _runs(project)
    if not runs or runs[-1].get("통과") is not False or bug_fix.current(project) is not None:
        return None
    passes = [r for r in runs if r.get("통과") is True]
    if not passes:
        return None  # 처음 돌린 시험이 실패인 것은 새로 만드는 중인 정상 시작이다
    last_pass = str(passes[-1].get("at") or "")
    pass_at = rework._dt(last_pass)
    known = _test_files(project)
    named = _named_tests(runs[-1].get("출력 끝"), known)
    if named and pass_at is not None:
        rows = _tasks(project)
        broken = sorted(rel for rel in named if known[rel] < pass_at and not _in_active_scope(rel, rows))
        if not broken:
            return None  # 깨진 시험이 모두 통과 뒤에 쓴 것이거나 지금 만드는 작업의 것이다
        shown = " · ".join(broken[:3])
    else:
        if (pass_at is not None and any(t >= pass_at for t in known.values())) or any(str(r.get("at") or "") >= last_pass for r in rework.read(project, "시험실패기록.jsonl")):
            return None  # 통과 뒤에 시험 파일을 썼다 · 실제 실패에 기댄 시험 먼저 기록이 있다 — 실패에서 통과로 가는 정상 주기
        shown = "깨진 시험 이름을 출력에서 읽지 못했습니다"
    return _msg(f"한 번 통과했던 시험이 깨졌는데 버그 고치기 절차가 열리지 않았습니다({shown}).",
                "앞서 끝낸 작업이나 예전부터 있던 시험이 깨진 것을 짐작으로 바로 고치면 증상 하나만 가리고 같은 원인이 다른 곳에 남습니다. 시험 실패를 프레임워크가 직접 보고 알립니다.",
                "하실 일이 없습니다. AI 가 이전에 되던 것이 깨졌다고 알려 드리면 어떻게 할지 말씀해 주십시오.",
                f"버그가 맞으면 {CALL}/bug_fix.py start <번호> --what <한 줄> 로 먼저 열고 repro → cause → sites 를 남긴 뒤 고칩니다(시험 파일은 지금도 쓸 수 있습니다). "
                f"지금 만드는 새 기능의 시험이 실패한 것이라면 그 시험 파일을 쓴 뒤(또는 그 시험이 지금 작업의 영향 범위에 들게 한 뒤) {CALL}/progress.py test-run 으로 실패를 다시 확인하면 풀립니다. "
                f"실제 실패 출력을 파일로 두고 {CALL}/progress.py test-first <작업 ID> --log <파일> 로 남기는 길도 있지만, 이름을 읽은 시험이 예전부터 있던 것이면 풀리지 않습니다.")


def _tasks(project):
    import scope_guard
    return scope_guard.rows(project)


def _owners(project, rel, rows):
    """→ (진행 중인 작업 행들, 이 파일을 맡는 작업 행들 또는 None=고를 수 없음)."""
    import scope_guard
    import work_plan
    active = [r for r in rows if (r.get("진행 상태") or "").strip() == "진행 중"]
    if not active:
        return active, []
    own = [r for r in active if any(scope_guard._inside(rel.lower(), e) for e in [x.lstrip("./").rstrip("/") for x in work_plan.scope_tokens(r.get("영향 범위"))])]
    if own:
        return active, own
    branch = scope_guard.current_task(project)
    mine = [r for r in active if r.get("작업 ID") == branch]
    if mine:
        return active, mine
    return active, active if len(active) == 1 else None


def _pick_text(rows, rel, active):
    left = " · ".join(f"{r.get('작업 ID')}({(r.get('진행 상태') or '').strip() or '상태 없음'})" for r in rows[:8])
    if not active:
        return _msg(f"지금 진행 중인 작업이 없는데 코드 파일({rel})을 쓰려 했습니다.",
                    "어느 작업의 코드인지 모르면 그 작업의 시작 관문(앞 작업 · 앞 회차 리뷰 · 승인 대기 · 멈춘 요구)을 지났는지 알 수 없어서, 작업을 시작한 뒤에만 코드를 씁니다.",
                    "하실 일이 없습니다. 어느 작업부터 할지 정하고 싶으시면 말씀해 주십시오.",
                    f"작업 장부의 작업: {left}. 하려는 작업을 {CALL}/progress.py task <작업 ID> 진행 중 으로 시작한 뒤 코드를 씁니다(거절하면 그 까닭이 안내하는 것을 먼저 합니다).")
    names = " · ".join(str(r.get("작업 ID")) for r in active)
    return _msg(f"진행 중인 작업이 여럿({names})인데 이 파일({rel})이 어느 작업의 영향 범위에도 없어 어느 작업의 코드인지 알 수 없습니다.",
                "어느 작업의 일인지 모르면 멈춘 요구 · 앞 회차 리뷰 같은 그 작업의 관문을 확인할 수 없습니다.",
                "하실 일이 없습니다.",
                f"하려는 작업 하나만 진행 중으로 두고(나머지는 {CALL}/progress.py task <작업 ID> 할 일 로 되돌립니다), 이 파일이 그 작업에 드는지는 AI 가 정하고(드는 일이면 영향 범위에 더하고 spec_pipeline.py carry 작업계획 으로 승인을 이어 두며) 끝 보고에 「제가 정한 것」 으로 알립니다.")


def _plan_cell_problems(project, reqs):
    """F17: 이 요구들의 검증 계획 줄에서 비어 있는 칸 목록(글). 산출물 칸이 있는 새 검증 계획만 본다(칸이 생기기 전 옛 계획 · 계획 없음은 지나감 · 산출물 칸 자체는 spec_pipeline.blank_output_reqs 가 따로 본다).
    ① 확인 방법 · 확인 주체 ② 강제 정도가 「기계로 못 함」 인 요구의 확인하는 때(칸이 있을 때). 자리표시(미정 · 없음 …)는 빈칸과 같다."""
    import control_levels
    import spec_pipeline
    head, rows = control_levels._rows(project)
    if spec_pipeline.OUTPUT_COL not in head:
        return []
    want = {r: None for r in reqs}
    out = []
    for r in rows:
        req = (r.get("요구 번호") or "").strip()
        if req not in want:
            continue
        for col in ("확인 방법", "확인 주체"):
            if col in head and spec_pipeline.is_blank_output(r.get(col)):
                out.append(f"{req} 의 {col}")
        if "확인하는 때" in head and (r.get("강제 정도") or "").strip() == "기계로 못 함" and spec_pipeline.is_blank_output(r.get("확인하는 때")):
            out.append(f"{req} 의 확인하는 때(기계로 못 함 요구)")
    return out


def _blocked_reason(project, row, rows):
    """작업 하나가 멈춤 상태에 기대는가 → 막는 글 또는 None."""
    import code_review
    import spec_pipeline
    import stuck
    import work_plan
    tid = (row.get("작업 ID") or "").strip()
    held = stuck.open_rows(project)
    if held and tid in stuck.stopped_tasks(project, rows):
        return _msg(f"작업 {tid} 이(가) 기대는 요구({' · '.join(sorted(held))})가 논의 단계로 돌아가 있습니다(채울 수 없거나 모호하다고 멈춘 요구).",
                    "요구가 분명해지기 전에 코드를 쓰면 틀린 것을 만들 수 있어서, 그 요구에 기대는 작업은 멈춥니다. 관계없는 작업은 계속할 수 있습니다.",
                    "AI 가 알리는 요구를 어떻게 할지(고치거나 · 다른 길을 찾거나 · 빼기로) 말씀해 주십시오.",
                    f"사용자께 그 요구를 쉬운 말로 여쭙고, 정하신 말씀을 {CALL}/progress.py unstick <요구 번호> --record <말씀> 로 남겨 멈춤을 풉니다. 그동안 관계없는 작업을 합니다.")
    try:
        open_reqs = spec_pipeline.open_conflict_reqs(project)
    except Exception as _err:  # 부딪힘 기록이 깨졌으면 이 관문은 말없이 지나가지 않고 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
        error_log.note(__name__, _err)
        return _msg("풀리지 않은 부딪힘 기록(부딪힘.json)을 읽지 못해 이 작업이 부딪힘에 기대는지 알 수 없습니다.", "읽지 못한 채 지나가면 이 관문이 말없이 꺼집니다.", "하실 일이 없습니다.",
                    "부딪힘.json 의 JSON 꼴을 바로잡도록 사용자께 알립니다.")
    if open_reqs and (set(spec_pipeline.split_ids(row.get("요구"))) & open_reqs or tid in work_plan.dependent_tasks(rows, open_reqs)):
        ids = ", ".join(sorted(c["id"] for c in spec_pipeline.read_conflicts(project) if c.get("풂") is None and c.get("요구") in open_reqs))
        return _msg(f"작업 {tid} 이(가) 풀리지 않은 부딪힘({ids}, 요구 {' · '.join(sorted(open_reqs))})에 기대고 있습니다.",
                    "명세 · 이미 정한 결정 · 기술이 서로 부딪히는데 한쪽을 정하지 않고 만들면 정하지 않은 쪽을 버리게 됩니다.",
                    "AI 가 보여 드리는 두 쪽의 차이를 보시고 어느 쪽을 따를지 말씀해 주십시오.",
                    f"{CALL}/spec_pipeline.py conflict list 로 보고 사용자께 쉬운 말로 여쭌 뒤, 받은 말씀을 conflict resolve 로 남깁니다. 부딪힘과 관계없는 작업을 합니다.")
    import task_adopt  # K8 REQ-H01-39: 승인한 작업 계획에 없던 새 일은 채택 말씀을 받기 전에 코드를 쓰지 못한다(계획 안의 작업은 지나감)
    need = task_adopt.problem(project, row)
    if need:
        return _msg(need[0] + ".", "계획에 없던 일을 사용자가 모르는 채 시작하면 사용자가 정한 범위가 넓어지기 때문입니다.", "AI 가 여쭙는 말(이 일을 시작해도 되는지)에 답해 주십시오.", need[1])
    blank = spec_pipeline.blank_output_reqs(project, spec_pipeline.split_ids(row.get("요구")))  # G10b TG10-03 REQ-H07-264: 산출물 칸이 빈 요구가 든 작업은 코드를 쓰기 전에 막는다(작업 시작 거절을 거치지 않고 진행 중이 된 작업도)
    if blank:
        return _msg(spec_pipeline.output_blank_text(tid, blank) + ".", "무엇이 있으면 됐다고 볼지 정해 두는 것이 만들기 전에 할 일입니다(이 칸은 검증 계획의 「산출물」).",
                    "하실 일이 없습니다. AI 가 알려 드린 요구의 산출물을 정할 때 물어볼 수 있습니다.", spec_pipeline.output_blank_how() + ".")
    cells = _plan_cell_problems(project, spec_pipeline.split_ids(row.get("요구")))  # F17 REQ-H07-263 · 270: 산출물 세 칸 가운데 확인 방법 · 확인 주체 · 기계로 못 함 요구의 확인하는 때
    if cells:
        return _msg(f"작업 {tid} 의 요구에 검증 계획의 칸이 비어 있어 코드 쓰기를 멈췄습니다: " + " / ".join(cells[:4]) + (f" 외 {len(cells) - 4}곳" if len(cells) > 4 else "") + ". 아직 바뀐 것은 없습니다.",
                    "어떻게 · 누가 · 언제 확인할지 정해 두지 않고 만들기 시작하면 다 만든 뒤에도 끝났는지 가릴 수 없습니다(산출물 = 확인 방법 · 확인 주체 · 무엇이 있으면 됐다고 보는지).",
                    "하실 일이 없습니다. AI 가 채울 내용을 정하기 어려워 여쭈면 쉬운 말로 답해 주십시오.",
                    "검증계획.csv 에서 위 요구 줄의 비어 있다고 알린 칸(확인 방법 · 확인 주체 · 확인하는 때)을 채웁니다(확인 방법 = 시험이나 사람이 볼 것 · 확인 주체 = AI 시험 · 사람 체험 · 확인하는 때 = 프레임워크 시험 · 단계가 넘어갈 때 · 사용자 체험 · 넘어감). "
                    "무엇이 있으면 됐다고 보는지(산출물)는 progress.py verify-output 으로 적습니다. 채운 뒤 같은 쓰기를 다시 합니다.")
    import failed_reqs  # G10b TG10-06 REQ-H08-138: 앞 회차의 꼭 강제 요구가 확인되지 못한 채 남았으면 다음 회차 작업의 코드도 쓰지 못한다(끝 리뷰보다 먼저 알린다: 고칠 것이 먼저다)
    problem = failed_reqs.round_start_problem(project, rows, row)
    if problem:  # G10e 하-1: 까닭 글은 관문마다 따로(꼭 강제 실패로 막혔는데 끝 리뷰 때문이라고 나오지 않게)
        return _msg(f"작업 {tid} 의 코드를 쓰려 하는데 {problem[0]}", "꼭 강제 요구가 실패인 채 다음 회차로 넘어가면 실패를 안고 쌓게 되어서, 앞 회차의 실패를 프레임워크가 직접 보고 알립니다.", "하실 일이 없습니다. 넘어가기로 하시려면 AI 가 여쭙는 말씀을 해 주십시오.", str(problem[1]))
    problem = code_review.round_start_problem(project, rows, row)
    if problem:
        return _msg(f"작업 {tid} 의 코드를 쓰려 하는데 {problem[0]}", "앞 회차의 끝 리뷰(만든 AI 가 아닌 다른 AI 의 리뷰) 통과를 프레임워크가 직접 보고 알립니다.", "하실 일이 없습니다.", str(problem[1]))
    return None


def _pending_tech(project):
    import tech_decision
    waiting = tech_decision.pending(project)
    if not waiting:
        return None
    return _msg(f"사용자 승인을 기다리는 기술 결정({' · '.join(waiting[:5])})이 있는데 코드를 쓰려 했습니다.",
                "돈 · 개인정보 · 되돌리기 어려움 같은 영역에 닿는 기술은 승인 전에 그 결정에 기대는 구현을 시작하지 않습니다.",
                "AI 가 여쭙는 결정을 보시고 쓰자 · 쓰지 말자를 말씀해 주십시오.",
                f"사용자께 쉬운 말로 여쭙고, 받은 말씀을 {CALL}/spec_pipeline.py tech-approve <결정 이름> --record <말씀> 로 남깁니다. 그 전에는 이 결정에 기대지 않는 일을 합니다.")


# ── 의존성 파일 ─────────────────────────────────────────────────────────────────

def _norm(name):
    return re.sub(r"[-_.]+", "-", name.strip().lower())


def dep_names(basename, text):
    """의존성 파일 글에서 부품 이름 집합(읽지 못하면 빈 집합)."""
    low = basename.lower()
    out = set()
    if low.startswith("requirements") and low.endswith(".txt"):
        for line in (text or "").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith(("-", "git+", "http")):
                continue
            m = DEP_NAME.match(line)
            if m:
                out.add(_norm(m.group(0)))
    elif low == "package.json":
        try:
            data = json.loads(text or "{}")
        except ValueError as _err:  # 판정 글이 JSON 이 아니면 지금까지 모은 문제만 돌려준다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("work_gate:dep_names", _err)
            return out
        if isinstance(data, dict):
            for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                if isinstance(data.get(key), dict):
                    out |= {_norm(k) for k in data[key]}
    return out


def _is_dep_file(basename):
    low = basename.lower()
    return low == "package.json" or (low.startswith("requirements") and low.endswith(".txt"))


def _read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_gate:_read", _err)
        return ""  # 파일을 못 읽으면 빈 글이다 · 부른 쪽이 그 문서가 없는 것으로 다룬다


def _new_text(tool, tool_input, old):
    if tool == "Write":
        return str(tool_input.get("content") or "")
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    text = old
    for e in edits or []:
        if isinstance(e, dict) and isinstance(e.get("old_string"), str) and isinstance(e.get("new_string"), str):
            text = text.replace(e["old_string"], e["new_string"]) if (e.get("replace_all") or tool == "MultiEdit") else text.replace(e["old_string"], e["new_string"], 1)
    return text


def _known_parts(project):
    import tech_decision
    text = _read(os.path.join(project, "설계계획.md")).lower()
    names = {_norm(e["이름"]) for e in tech_decision.log_entries(project)
             if not (e.get("구분") == tech_decision.APPROVE and e.get("상태") != tech_decision.APPROVED)}
    return text, names


def _new_parts(tool, tool_input, project, full):
    old = _read(full)
    base = os.path.basename(full)
    added = dep_names(base, _new_text(tool, tool_input, old)) - dep_names(base, old)
    if not added:
        return []
    text, names = _known_parts(project)
    plain = re.sub(r"[-_.]+", "-", text)
    word = lambda a, whole: re.search(r"(?<![0-9a-z])" + re.escape(a) + r"(?![0-9a-z])", whole) is not None  # G6a 하-9: 낱말 경계로 찾는다(짧은 부품 이름이 다른 낱말 속 글자로 「이미 있음」 이 되지 않게 · 하이픈은 낱말 이음으로 둠)
    return sorted(a for a in added if a not in names and not word(a, plain) and not any(a.startswith(n + "-") or n.startswith(a + "-") for n in names if n))


REGISTRY_MAX = 8  # 한 번 쓰기에서 등록부에 묻는 새 이름의 수(느린 바깥 조회를 막으려고 앞에서부터)


def _registry_missing(tool, tool_input, project, full):
    """F09 REQ-S3-09: 의존성 파일에 더한 새 부품 가운데 등록부(PyPI · npm)에 실제로 없는 이름 목록. 등록부에 닿지 못하면 빈 목록(막다른 길을 만들지 않음 · 한계) · 이미 확인했거나 허락한 이름은 다시 묻지 않는다."""
    old = _read(full)
    base = os.path.basename(full)
    added = sorted(dep_names(base, _new_text(tool, tool_input, old)) - dep_names(base, old))[:REGISTRY_MAX]
    if not added:
        return []
    import new_part
    eco = "npm" if base.lower() == "package.json" else "pypi"
    known = new_part._known(project) | new_part._allowed(project)
    return [a for a in added if (eco, a) not in known and new_part.lookup(eco, a)[0] == "missing"]


def _dependency_verdict(tool, tool_input, project, rel):
    parts = _new_parts(tool, tool_input, project, os.path.join(project, rel))
    if not parts:
        missing = _registry_missing(tool, tool_input, project, os.path.join(project, rel))
        if not missing:
            return None
        return _msg(f"의존성 파일({rel})에 등록부(PyPI · npm)에서 찾지 못한 부품({' · '.join(missing[:5])})을 더하려 했습니다.",
                    "설계 계획에는 있는 이름이어도 등록부에 실제로 없으면 AI 가 이름을 잘못 적었거나 지어냈을 수 있고, 비슷한 이름으로 올려 둔 나쁜 꾸러미를 받을 위험이 있습니다.",
                    "하실 일이 없습니다. 회사 안 꾸러미나 막 올린 꾸러미처럼 등록부에 없는 부품이 꼭 필요하면 알려 주십시오.",
                    "이름의 철자와 실제 이름을 확인해 고쳐 다시 씁니다(이름을 지어내지 않습니다). 등록부에 없는 부품이 꼭 필요하다고 사용자가 말씀하시면, 설치 명령(예: pip install <이름>)을 한 번 부르고 허락 창에서 사용자가 허락하면 기록이 남아 이 파일에도 더할 수 있습니다.")
    return _msg(f"의존성 파일({rel})에 설계 계획에 없는 부품({' · '.join(parts[:5])})을 더하려 했습니다.",
                "승인한 설계 계획에 없는 기술을 몰래 들이면 비용 · 안전 · 쓰는 법이 사용자가 정한 것과 달라질 수 있어서, 기술은 정하고 알린 뒤에만 바뀝니다.",
                "AI 가 쓰려는 부품과 까닭을 쉬운 말로 설명하면 쓰자 · 말자를 말씀해 주십시오(돈 · 개인정보 · 되돌리기 어려운 영역에 닿을 때만 여쭙습니다).",
                f"{CALL}/spec_pipeline.py tech-decide --name <부품 이름> --area <없음|영향 영역들> --why <까닭> 으로 먼저 남깁니다(영역이 없으면 AI 가 정한 것으로 적히고 바로 더할 수 있고, 영역이 있으면 사용자 승인 뒤에 더합니다). 그다음 의존성 파일을 고칩니다.")


# ── 판정 ────────────────────────────────────────────────────────────────────────

# ── 코드를 쓰기 전에 읽은 기록(F17 REQ-H07-90) ───────────────────────────────────
# shortcut: 읽은 기록은 이 대화의 기록 파일(transcript)에서 읽기 도구 · 셸 읽기 명령의 호출을 찾는다 — 기록 경로가 훅 입력에 없거나 못 읽으면 · 하위 에이전트 호출이면 지나간다(그 안의 읽기는 따로 셀 수 없다), 읽었다는 것까지만 보고 따랐는지는 못 가린다(요구 문장도 따르는 일은 판단 · 한계 = limits.md), 문서는 프레임워크 quality.md · 프로젝트지침.md(CLAUDE.md) · 용어집.md(glossary.md) · 결정기록.md 중 있는 것만, 고칠 때 = 용어집 · 품질 기준 파일 이름이 다른 프로젝트가 나올 때
READ_VERBS = re.compile(r"\b(?:cat|type|get-content|gc|head|tail|less|more|bat|sed|awk|nl|python[0-9]?\s+-c)\b", re.I)


GUIDELINE_FILES = ("프로젝트지침.md", "프로젝트 지침.md", "CLAUDE.md")  # K5 REQ-H07-90: 프로젝트 지침 파일 이름(앞선 것 우선)


def _required_docs(project):
    """[(보이는 이름, 절대 경로)] — 있는 것만."""
    fw = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = []
    quality = os.path.join(fw, "quality.md")
    if os.path.isfile(quality):
        out.append(("quality.md", quality))
    for name in ("용어집.md", "glossary.md", os.path.join("docs", "용어집.md")):
        path = os.path.join(project, name)
        if os.path.isfile(path):
            out.append((name.replace(os.sep, "/"), path))
            break
    decisions = os.path.join(project, "결정기록.md")
    if os.path.isfile(decisions):
        out.append(("결정기록.md", decisions))
    for name in GUIDELINE_FILES:  # K5 REQ-H07-90: 프로젝트 지침도 코드를 쓰기 전에 읽을 문서다(있는 첫 파일 하나)
        path = os.path.join(project, name)
        if os.path.isfile(path):
            out.append((name, path))
            break
    return out


def _tool_calls(transcript):
    """대화 기록의 assistant 도구 호출 [(이름, 입력)] — 못 읽으면 None."""
    calls = []
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"tool_use"' not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("work_gate:_tool_calls", _err)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 도구 호출은 읽은 기록으로 세지 않는다(읽지 않은 것으로 보는 더 막는 쪽)
                content = (row.get("message") or {}).get("content") if isinstance(row, dict) else None
                if row.get("type") == "assistant" and isinstance(content, list):
                    calls += [(b.get("name"), b.get("input") if isinstance(b.get("input"), dict) else {}) for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_gate:_tool_calls", _err)
        return None  # 대화 기록 파일을 못 읽으면 None 을 돌려 부른 쪽이 「읽은 기록을 확인하지 못함」 으로 다룬다(위 shortcut 에 적은 한계)
    return calls


def _unread_docs(project, transcript):
    """이 대화에서 아직 읽지 않은 필수 문서의 보이는 이름 목록 · 판단할 수 없으면(기록 경로 없음 · 못 읽음 · 필수 문서 없음) 빈 목록."""
    docs = _required_docs(project)
    if not docs or not isinstance(transcript, str) or not transcript:
        return []
    calls = _tool_calls(transcript)
    if calls is None:
        return []
    reads = {os.path.normcase(os.path.realpath(str(i.get("file_path")))) for n, i in calls if n == "Read" and i.get("file_path")}
    commands = [str(i.get("command") or "") for n, i in calls if n in ("Bash", "PowerShell") and i.get("command")]
    unread = []
    for shown, path in docs:
        base = os.path.basename(path).lower()
        if os.path.normcase(os.path.realpath(path)) in reads or any(base in c.lower().replace("\\", "/") and READ_VERBS.search(c) for c in commands):
            continue
        unread.append(shown)
    return unread


def _read_first(unread):
    return _msg(f"코드를 쓰기 전에 이 대화에서 읽은 기록이 없는 파일이 있습니다: {' · '.join(unread)}.",
                "프로젝트의 품질 기준 · 용어집 · 결정 기록을 읽지 않고 쓰면 이미 정한 말 · 결정과 어긋나는 코드를 쓰기 쉽습니다. 이 대화(세션)마다 한 번 읽으면 됩니다.",
                "하실 일이 없습니다.",
                f"위 파일을 읽기 도구(Read)로 엽니다({' · '.join(unread)}). 읽은 뒤 같은 코드 쓰기를 다시 합니다. 읽기는 막히지 않습니다. 없는 파일은 「없음」이라고 끝 보고에 적습니다.")


# shortcut: 용어집의 「쓰지 않는 말」 칸 낱말이 쓴 글에 글자 그대로 있는지만 본다(활용형 · 띄어쓰기를 바꾼 꼴은 놓침 · 결정 기록 · 품질 기준을 따랐는지는 보지 않음 — 품질 기준의 시험 통과는 저장 관문이 본다), 고칠 때 = 놓친 꼴이 실제로 나올 때
def _forbidden_terms(project):
    """용어집 표에서 「쓰지 않는 말」 칸의 낱말 → [(쓰지 않는 말, 쓰는 말)] · 용어집이나 그 칸이 없으면 빈 목록."""
    for shown, path in _required_docs(project):
        if not shown.lower().endswith(("용어집.md", "glossary.md")):
            continue
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("work_gate:_forbidden_terms", _err, project)
            return []  # 용어집을 못 읽으면 대조할 낱말이 없다(읽기 관문이 따로 읽게 한다)
        head, out = None, []
        for line in lines:
            cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
            if not cells:
                head = None
            elif head is None and any("쓰지 않는" in c for c in cells):
                head = cells
            elif head and not set("".join(cells)) <= set("-: "):
                row = dict(zip(head, cells))
                use = next((v for k, v in row.items() if "쓰는 말" in k and "쓰지" not in k), "")
                bad = next((v for k, v in row.items() if "쓰지 않는" in k), "")
                out += [(t.strip(), use) for t in re.split(r"[·,/]", bad) if len(t.strip()) >= 2]
        return out
    return []


def glossary_notice(tool_input, project):
    """REQ-H07-90 「따른다」(강제할 만함 · 막지 않고 알림): 쓰거나 고친 글에 용어집의 「쓰지 않는 말」 이 있으면 알림 글 · 없으면 빈 글."""
    chunks = [tool_input.get(k) for k in ("content", "new_string", "new_str")]
    chunks += [e.get("new_string") for e in (tool_input.get("edits") or []) if isinstance(e, dict)]
    text = "\n".join(c for c in chunks if isinstance(c, str))
    hits = [(bad, use) for bad, use in _forbidden_terms(project) if bad in text]
    if not hits:
        return ""
    return ("알림: 방금 쓴 글에 용어집이 쓰지 않기로 한 말이 있습니다(막지는 않았습니다): "
            + " · ".join(f"「{bad}」 → 「{use}」" for bad, use in hits[:5])
            + ". 용어집을 읽은 것만으로는 따른 것이 아니므로, 쓰는 말로 고치거나 용어집이 맞지 않으면 사용자께 알립니다.")


FOLLOW_DOC_CHARS = 3000  # 규칙 문서 하나에서 판정에 보내는 글자 수(결정 기록은 끝쪽 · 나머지는 앞쪽)


# shortcut: 용어집은 더한 줄에 글자 그대로 있는지만 보고 · 품질 기준 · 지침 · 결정 기록은 작은 AI 가 더한 줄(앞 6000자)과 문서 앞뒤 일부만 견준다(긴 문서의 가운데 규칙은 못 봄 · 판정을 못 받으면 막지 않음 = ), 고칠 때 = 놓친 어김이 실제로 나올 때
def follow_save_problems(project):
    """REQ-H07-90 「따른다」(2026-11-20 · 저장 때 막음): 올려 둔 변경의 더한 줄이 용어집 · 품질 기준 · 프로젝트 지침 · 결정 기록을 어기면 [(무슨 일, 까닭, AI 가 할 일)]."""
    try:
        diff = subprocess.run(["git", "-C", project, "diff", "--cached", "-U0", "--no-color"], capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_gate:follow_save_problems", _err, project)
        return []  # 올린 변경을 못 읽으면 견줄 것이 없다(저장 길목의 다른 검사는 그대로 돈다)
    added = "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    if not added.strip():
        return []
    why = "읽은 것만으로는 따른 것이 아니어서, 이미 정한 말 · 결정 · 기준과 어긋난 코드가 저장되면 사용자가 아는 것과 다른 프로그램이 됩니다."
    out = []
    hits = [(bad, use) for bad, use in _forbidden_terms(project) if bad in added]
    if hits:
        out.append(("올려 둔 변경에 용어집이 쓰지 않기로 한 말이 있습니다: " + " · ".join(f"「{bad}」 → 「{use}」" for bad, use in hits[:5]) + ".", why,
                    "그 말을 용어집의 쓰는 말로 고쳐 다시 올린 뒤 저장합니다. 용어집이 틀렸다고 보면 용어집을 고치기 전에 사용자께 알립니다."))
    docs = []
    for shown, path in _required_docs(project):
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                body = f.read()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("work_gate:follow_save_problems", _err, project)
            continue  # 못 읽는 문서는 견주지 않는다(읽기 관문이 따로 읽게 한다)
        docs.append(f"[{shown}]\n" + (body[-FOLLOW_DOC_CHARS:] if shown == "결정기록.md" else body[:FOLLOW_DOC_CHARS]))
    if docs:
        try:
            import ai_judge
            verdict = ai_judge.judge("follow", "\n\n".join(docs) + "\n\n[저장할 변경]\n" + added[:6000])
        except Exception as _err:  # 판정을 못 부르면 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            verdict = None
        rows = verdict.get("conflicts") if isinstance(verdict, dict) else None
        for r in (rows or [])[:3]:
            out.append((f"올려 둔 변경이 프로젝트 규칙을 어깁니다: 「{r['quote'][:60]}」 — {r['why'][:100]}.", why,
                        "그 줄을 규칙에 맞게 고쳐 다시 올린 뒤 저장합니다. 규칙 쪽(결정 · 기준)을 바꿔야 한다고 보면 그것은 사용자가 정할 일이라 사용자께 먼저 알립니다."))
    return out


# ── 작업 단위가 끝난 세션의 관문(F17 · K13 REQ-H07-131) ────────────────────────────────
# K13: F17 까지는 알리기만 했다. 이제 단위가 끝난 대화에서 다음 단위의 코드를 쓰려면 ① 어디까지 했는지(진행 기록 · 진행기록.jsonl · 이 파일의 note 명령)를 남기고
# ② 이 대화에서 이어 갈지를 사용자가 골라야 한다(continue 명령 · 말씀기록의 마지막 말씀을 대조). 새 대화는 단위 끝에서 끊긴 것이라 그대로 지나간다.
# shortcut: 이어 가라는 말씀의 뜻과 진행 기록의 내용은 읽지 않고 꼴만 본다(아래 세 줄), 고칠 때 = 단위가 끝났는데 세션이 이어진 일이 관문 없이 나오거나 이어 가기 선택이 AI 의 억지 말씀 고르기로 지나간 일이 나올 때
# 「이 대화가 어느 단위의 코드를 썼는가」 를 세션 번호별로 파일(세션작업단위.json)에 남기고, 그 단위가 모두 끝난 뒤 같은 세션에서 다른 단위의 코드를 쓰면 막는다.
# 세션 번호가 훅 입력에 없으면 막지 않고 · 작업 단위가 비었거나 「미정」 이면 보지 않으며 · 코드 쓰기 때만 센다(읽기 · 문서 쓰기는 단위를 시작한 것으로 세지 않음).
# 「이어 가라」 는 말씀의 뜻은 읽지 않고(작은 AI 판정은 이 요구에 허락되지 않음) 진행 기록 뒤에 사용자의 말씀이 마지막으로 와 있는지만 본다 · 진행 기록 내용은 글자 수만 본다.
UNIT_MARK = "세션작업단위.json"
NOTE_FILE = "진행기록.jsonl"
NO_UNIT = {"", "미정"}
MIN_NOTE = 15  # 진행 기록 글의 최소 글자 수(「함」 · 「네」 같은 빈 기록을 거절)


def _note_rows(project):
    rows = []
    try:
        with open(os.path.join(project, NOTE_FILE), encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나 때문에 남은 진행 기록까지 못 읽게 하지 않는다(그 줄은 기록이 없는 것으로 봐서 관문이 더 막는 쪽으로 간다)
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("work_gate:_note_rows", _err, project)
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as _err:  # 진행 기록 파일이 아직 없으면 기록이 없는 것이다(관문이 기록을 남기라고 막는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_gate:_note_rows", _err, project)
        pass
    return rows


def _unit_end_block(project, before, unit, session):
    """앞 단위 before 가 끝난 대화에서 다음 단위 unit 의 코드를 쓰려 할 때 → 막는 글(진행 기록과 이어 가기 선택이 모두 있으면 빈 글)."""
    mine = [r for r in _note_rows(project) if r.get("단위") == before and r.get("세션") == session]
    note = next((r for r in reversed(mine) if r.get("종류") == "기록"), None)
    who = f"--unit \"{before}\" --session {session}"
    if note is None:
        return _msg(f"작업 단위 「{before}」 이(가) 모두 끝났는데 같은 대화에서 다음 단위 「{unit}」 의 코드를 쓰려 합니다. 먼저 이 대화의 진행 기록(어디까지 했는지)을 남겨야 합니다.",
                    "작업 단위가 끝나는 곳에서 대화(세션)를 끊는 것이 규칙입니다. 긴 대화는 앞 내용을 잊거나 사용량이 늘어 단위가 이어질수록 틀리기 쉽습니다. 어디까지 했는지가 남아 있어야 새 대화도 이어받고, 이어 가더라도 길을 잃지 않습니다.",
                    "하실 일이 없습니다.",
                    f"`{CALL}/work_gate.py note {who} --text \"<어디까지 했고 다음에 무엇을 할지 두세 문장>\" --project .` 로 진행 기록을 남깁니다. "
                    "그리고 답에서 한 줄로 「단위 「" + before + "」 이(가) 끝났고 어디까지 했는지 기록해 두었습니다」 라고 알린 뒤 같은 코드 쓰기를 다시 합니다(이어 갈지를 여쭙지 않습니다).")
    return ""  # 열쇠 바꾸기(2026-11-25 · 방향분석 8-2): 진행 기록을 남겼으면 사용자 말씀 없이 이어 간다(예전에는 이어 가기 말씀을 요구했다)


def _unit_end_notice(project, rows, owners, session):
    """코드 쓰기를 받을 때 부른다 → (결정, 글). 앞 단위가 끝난 대화에서 진행 기록 · 이어 가기 선택이 없으면 막는다. 세션 기록을 못 쓰거나 못 읽으면 막지 않는다(막다른 길을 만들지 않는다)."""
    unit = next(((r.get("작업 단위") or "").strip() for r in owners if (r.get("작업 단위") or "").strip() not in NO_UNIT), "")
    if not unit or not isinstance(session, str) or not session:
        return "allow", ""
    path = os.path.join(project, UNIT_MARK)
    try:
        with open(path, encoding="utf-8") as f:
            marks = json.load(f)
        marks = marks if isinstance(marks, dict) else {}
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 없는 것으로 보고 더 엄격한 쪽(다시 확인 · 다시 알림)으로 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_gate:_unit_end_notice", _err, project)
        marks = {}
    before = marks.get(session)
    if before == unit:
        return "allow", ""
    if before:
        old = [r for r in rows if (r.get("작업 단위") or "").strip() == before]
        if old and all((r.get("진행 상태") or "").strip() == "끝" for r in old):
            text = _unit_end_block(project, before, unit, session)
            if text:
                return "deny", text  # 대화가 가리키는 단위는 그대로 둔다(진행 기록과 선택을 받은 뒤 같은 코드 쓰기를 다시 하면 지나간다)
    marks[session] = unit
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(marks, f, ensure_ascii=False)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_gate:_unit_end_notice", _err, project)
        pass  # 작업 단위 표지를 못 쓰면 다음 부름에서 이 확인을 다시 한다(더 보는 쪽)
    return "allow", ""


def _append_note(project, row):
    from datetime import datetime
    with open(os.path.join(project, NOTE_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def main(argv=None):
    """note = 진행 기록 남기기 · continue = 사용자가 이 대화에서 이어 가라고 하신 말씀 적기(말씀기록 대조)."""
    import argparse
    import sys
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="work_gate.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("note")
    n.add_argument("--text", required=True)
    c = sub.add_parser("continue")
    c.add_argument("--record", required=True)
    for p in sub.choices.values():
        p.add_argument("--unit", required=True)
        p.add_argument("--session", required=True)
        p.add_argument("--project", default=".")
    a = ap.parse_args(argv)
    mine = [r for r in _note_rows(a.project) if r.get("단위") == a.unit and r.get("세션") == a.session]
    if a.cmd == "note":
        text = a.text.strip()
        if len(text) < MIN_NOTE:
            sys.stderr.write(f"하지 않았습니다: 진행 기록이 너무 짧습니다({len(text)}자 · {MIN_NOTE}자 이상).\
할 일: 어디까지 했고 다음에 무엇을 할지 두세 문장으로 적어 다시 부릅니다.\
")
            return 1
        try:
            import spoken_log
            number = spoken_log.latest_n(a.project)
        except ImportError as _err:  # 말씀 기록을 못 불러오면 말씀 번호 0(말씀 없음)으로 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("work_gate:main", _err)
            number = 0
        _append_note(a.project, {"종류": "기록", "단위": a.unit, "세션": a.session, "내용": text, "번호": number})
        print(f"남겼습니다: 작업 단위 「{a.unit}」 의 진행 기록. 답에서 단위가 끝났다는 것을 한 줄로 알리고 이어 갑니다(이어 갈지를 여쭙지 않습니다).")
        return 0
    note = next((r for r in reversed(mine) if r.get("종류") == "기록"), None)
    if note is None:
        sys.stderr.write("하지 않았습니다: 이 단위의 진행 기록이 아직 없습니다.\
할 일: work_gate.py note 로 진행 기록을 먼저 남깁니다.\
")
        return 1
    import spoken_log
    row, why = spoken_log.fresh_last(a.project, a.record, after_n=note.get("번호", 0))  # 진행 기록을 남긴 뒤의 마지막 말씀이어야 한다(옛 「네」를 골라 AI 혼자 지나가는 길을 막는다)
    if row is None:
        sys.stderr.write(f"하지 않았습니다: {why}.\
할 일: 사용자께 「새 대화를 열까요, 이 대화에서 이어 갈까요?」 를 쉬운 말로 여쭙고, 그 뒤에 하신 말씀을 그대로 --record 에 적습니다.\
")
        return 1
    _append_note(a.project, {"종류": "이어감", "단위": a.unit, "세션": a.session, "기록 번호": note.get("번호", 0), "말씀": a.record.strip()})
    print("받았습니다: 이 대화에서 다음 단위를 이어 갑니다. 같은 코드 쓰기를 다시 하십시오.")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())


def decide_file(tool, tool_input, project, cwd=None, transcript=None, agent=False, session=None):
    """파일 도구 입력 → (결정, 글)."""
    if tool not in FILE_TOOLS or not isinstance(tool_input, dict):
        return "allow", ""
    import work_plan
    from stage_guard import current
    if not work_plan.flow_on(project) or current(project) != "개발":
        return "allow", ""
    rel = _target(tool_input, project, cwd)
    if rel is None:
        return "allow", ""
    from repo_guard import CODE_SUFFIXES, _is_test_file
    base = os.path.basename(rel)
    if _is_dep_file(base):
        text = _dependency_verdict(tool, tool_input, project, rel)
        return ("deny", text) if text else ("allow", "")
    if not rel.lower().endswith(CODE_SUFFIXES):
        return "allow", ""
    stop = _failure_stop(project)  # 세 번 실패는 시험 파일 쓰기도 멈춘다(접근을 다시 보게)
    if stop:
        return "deny", stop
    if _is_test_file(rel, project):
        return "allow", ""
    unread = [] if agent else _unread_docs(project, transcript)  # F17 REQ-H07-90: 이 대화에서 품질 기준 · 용어집 · 결정 기록을 읽었는가
    for found in (_read_first(unread) if unread else None, _pending_tech(project), _regression_without_bug(project)):
        if found:
            return "deny", found
    import bug_fix
    if bug_fix.current(project) is not None:
        return "allow", ""  # 열린 버그가 있으면 그 버그를 고치는 절차(재현 · 원인 · 쓰는 곳 목록)가 지금 하는 일이다 — 작업을 고르게 하지 않는다(bug_fix.py 가 따로 막음)
    rows = _tasks(project)
    if not rows:
        return "allow", ""
    active, owners = _owners(project, rel, rows)
    if not active or owners is None:
        return "deny", _pick_text(rows, rel, active)
    reasons = [_blocked_reason(project, r, rows) for r in owners]
    if all(reasons):
        return "deny", reasons[0]
    return _unit_end_notice(project, rows, owners, session)
