"""저장 때 파일로 대조하는 통제 요구 둘(K10 ·  — 알림만 하던 것을 거절로).

core/repo_guard.py 의 git commit 길목이 save_problems(project) 를 부른다 → [(무슨 일, 까닭, AI 가 할 일)]. 어긋나면 AI 의 일을 거절할 뿐 사용자께 한 번 더 여쭙게 하지 않는다.
- REQ-H01-59 비용이 드는 명령 목록의 명령마다 AI 의 제안과 사용자 승인 기록이 있다: project.json 을 올린 저장이면 cost_commands 의 모든 항목을 본다
  (2026-11-19: 전에 저장된 손으로 적은 옛 항목도 — 판정 실패 까닭. project.json 을 올리지 않은 저장은 보지 않는다). 승인은 말씀기록에 있는 말씀이어야 한다(cost_guard.audit 와 같은 기준).
- REQ-H07-62 갈래 · 반복 · 파서 · 돈 · 보안이 든 로직과 새 스크립트에는 작은 시험이나 자체 검사가 남아 있다: progress.py check-tests --strict 의 결과를 그대로 거절로 옮긴다.
- REQ-H07-71 · 72(K12a): 올린 변경에서 새로 더해진 줄에 오류를 삼키는 코드 · 속이 빈 함수 · 고칠 때 없는 지름길 표시가 있으면 거절한다(core/code_honesty.py 의 같은 검사 · 이미 있던 줄은 보지 않는다).
- REQ-H07-259 · 54(K18b): 같은 시험 실패가 세 번 이어져 멈춘 뒤 코드 파일이 바뀌어 있으면 그 코드를 올린 저장을 거절한다(멈춘 동안 코드를 고치는 명령을 글자로 막는 대신 결과로 대조 · 사용자의 논의 말씀이 오면 풀린다).
시험 = adapters/claude-code/test_final_k10.py · test_final_k12a.py · test_final_k18b.py.
"""
import json
import os
import subprocess
import sys

import secret_guard

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _entries(project, ref):
    """ref(:./project.json 올린 것 · HEAD:./project.json 저장된 것)의 cost_commands → {명령: 항목}. 파일이 없거나 못 읽으면 빈 사전."""
    ok, text = secret_guard._git(project, "show", ref)
    if not ok:
        return {}
    try:
        data = json.loads(text.lstrip("﻿"))
        items = data.get("cost_commands", []) if isinstance(data, dict) else []
        return {str(e.get("command") or "").strip(): e for e in items if isinstance(e, dict)}
    except ValueError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("save_records:_entries", _err, project)
        return {}  # project.json 이 JSON 이 아니면 비용 목록이 없는 것으로 본다(빈 사전) · 비용 명령 승인 검사가 목록 없는 쪽으로 돌아간다


def cost_list_problems(project):
    """REQ-H01-59: 올려 둔 project.json 이 목록에 넣은 새 항목 · 바꾼 기록 칸에 제안 · 승인 기록이 모자라면 문제 글."""
    ok, changed = secret_guard._git(project, "diff", "--cached", "--name-only", "--", "project.json")
    if not ok or not changed.strip():
        return []
    import spoken_log
    now = _entries(project, ":./project.json")
    out = []
    for name, e in now.items():
        # 2026-11-19 REQ-H01-59 판정 실패: 이미 저장돼 있던 옛 항목도 project.json 을 올린 저장이면 기록을 갖추게 한다(목록의 명령마다 기록이 있어야 함 · project.json 을 올리지 않은 저장은 위에서 이미 빠짐)
        lacks = []
        if not str(e.get("proposed") or "").strip():
            lacks.append("AI 가 목록에 넣자고 제안한 기록")
        if not str(e.get("approved") or "").strip():
            lacks.append("사용자가 목록에 넣기를 승인한 기록")
        elif not spoken_log.find_record(project, str(e["approved"])):
            lacks.append("말씀기록에 있는 사용자 말씀인 승인(적힌 승인이 사용자 말씀이 아님)")
        if lacks:
            out.append((name, lacks))
    if not out:
        return []
    shown = " · ".join(f"「{n}」({' · '.join(l)} 없음)" for n, l in out[:3]) + (f" 외 {len(out) - 3}곳" if len(out) > 3 else "")
    first = out[0][0]
    return [(f"비용이 드는 명령 목록에 제안 · 승인 기록이 갖춰지지 않은 항목을 올려 두고 저장하려 합니다: {shown}.",
             "돈이 드는 명령을 어떤 것으로 칠지는 AI 가 정하는 일이 아니라 사용자가 정하는 일이라서, 목록에 넣기 전에 AI 의 제안과 사용자의 승인 말씀이 함께 남아 있어야 합니다.",
             f"사용자께 이 명령을 비용 목록에 넣어도 되는지 쉬운 말로 여쭙고, `python framework/core/cost_guard.py propose --entry \"{first}\" --what \"<무슨 명령인지>\" --reason \"<까닭>\"` 로 제안을 남긴 뒤 "
             f"승인하신 말씀을 그대로 `python framework/core/cost_guard.py approve --entry \"{first}\" --approval \"<말씀>\"` 로 남기고 git add project.json 으로 다시 올려 저장합니다. 목록에 넣지 않으려면 그 항목을 project.json 에서 빼고 다시 올립니다.")]


def untested_problems(project):
    """REQ-H07-62: 올려 둔 코드 가운데 시험도 자체 검사도 없는 로직 · 이름만 같은 시험이 있는 로직이 있으면 문제 글(progress.py check-tests --strict 의 글)."""
    try:
        r = subprocess.run([sys.executable, os.path.join(FRAMEWORK, "core", "progress.py"), "check-tests", "--strict", "--project", project], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:  # K12b2: 점검을 못 돌렸는데 지나가게 두지 않는다(확인 못 함) · 저장 길목은 다른 점검과 같은 방식으로 이 글을 보인다
        return [("올려 둔 코드의 시험 점검(check-tests)을 돌리지 못했습니다(확인 못 함: " + type(e).__name__ + ")",
                 "저장 때 시험 없는 로직이 올라가는지 보는 점검이 실행되지 않았습니다.",
                 "잠시 뒤 같은 저장을 다시 합니다. 계속 같으면 사용자께 알리고 프레임워크 core/progress.py 가 실행되는지 확인합니다.",
                 "확인하지 못한 것을 통과로 세지 않습니다.")]
    if r.returncode == 0:
        return []
    text = r.stdout.decode("utf-8", errors="replace")
    lines = [x[3:].strip() for x in text.splitlines() if x.startswith("막음:")]
    if not lines:
        return []
    return [("올려 둔 코드에 시험이나 자체 검사가 없는 로직이 있습니다: " + " / ".join(lines),
             "갈래 · 반복 · 파서 · 돈 · 보안이 든 코드와 새 스크립트는 시험 없이 저장되면, 고쳤을 때 깨져도 알 방법이 없기 때문입니다.",
             "그 코드를 부르는 작은 시험 파일을 같은 저장에 올리거나(test_<이름>.py), 코드 안에 assert 로 스스로 확인하는 줄을 두고 git add 로 올린 뒤 시험 통과 기록을 다시 남기고 저장합니다. "
             "이름만 같은 시험은 그 코드의 이름을 부르는 글이 있어야 시험으로 셉니다.")]


def _added_ranges(project):
    """올린 변경(git diff --cached)에서 더해지거나 바뀐 줄 범위 → {경로: [(시작, 끝)]} · git 이 실패하면 빈 사전."""
    import code_review
    ok, diff = code_review.git(project, "diff", "--cached", "--no-color", "--no-ext-diff", "-U0", "--diff-filter=AM")
    out, path = {}, None
    for line in diff.splitlines() if ok else []:
        if line.startswith("+++ "):
            path = line[6:].split("\t")[0] if line.startswith("+++ b/") else None
            continue
        m = code_review.HUNK.match(line)
        if m and path:
            start, count = int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1
            if count:
                out.setdefault(path, []).append((start, start + count - 1))
    return out


def honesty_problems(project):
    """REQ-H07-71 · 72(K12a): 올려 둔 코드의 새로 더해진 줄에 삼킨 오류 · 속 빈 함수 · 고칠 때 없는 지름길 표시가 있으면 문제 글(검사 = code_honesty.issues · 이미 있던 줄은 보지 않는다)."""
    import code_honesty
    import code_review
    found = []
    for path, spans in sorted(_added_ranges(project).items()):
        if not path.lower().endswith(tuple(code_honesty.CODE_EXTS)):
            continue
        text = code_review.show_file(project, "", path)  # 커밋 이름이 빈 글이면 `git show :경로` = 올려 둔 글
        if text is None:
            continue
        for n, rule, why in code_honesty.issues(text, path):
            if any(a <= n <= b for a, b in spans):
                found.append((path, n, rule, why))
    if not found:
        return []
    shown = " · ".join(f"{p} {n}번째 줄({r})" for p, n, r, _ in found[:4]) + (f" 외 {len(found) - 4}곳" if len(found) > 4 else "")
    return [("올려 둔 변경에 새로 더해진 줄에 정직하지 못할 수 있는 코드가 있습니다: " + shown + ".",
             "오류를 아무 말 없이 삼키거나, 속이 빈 함수를 만든 것처럼 두거나, 한계만 적고 고칠 때를 안 적은 지름길은 나중에 일이 틀어져도 이유를 알 수 없게 만들기 때문입니다"
             "(이미 저장돼 있던 줄은 이 검사가 보지 않습니다). 찾은 것: " + " / ".join(w for _, _, _, w in found[:3]),
             "걸린 줄마다 아래 중 하나를 합니다. ① 오류를 받고 넘겨도 되는 자리면 그 까닭을 같은 줄이나 다음 줄에 `#` 글로 적습니다. ② 아니면 오류를 올리거나(raise) 알리는 코드로 바꿉니다. "
             "③ 아직 못 만든 함수면 비워 두지 말고 오류를 올리고 `shortcut: <한계>, <고칠 때>` 꼴로 한계와 고칠 때를 함께 적습니다(예: `# shortcut: 목록을 통째로 읽는다, 파일이 커질 때`). "
             "고친 뒤 git add <파일> 로 다시 올리고 저장합니다.")]


def stopped_problems(project):
    """REQ-H07-259 · 54(K18b): 세 번 실패로 멈춘 동안 바뀐 코드 파일이 올라가 있으면 문제 글(멈춘 때의 코드 상태와 지금을 견줌 · 글 파일만 올린 저장은 보지 않는다)."""
    import repeat_guard
    from repo_guard import CODE_SUFFIXES
    fail = repeat_guard.stopped_code_changed(project)
    if not fail:
        return []
    ok, names = secret_guard._git(project, "diff", "--cached", "--name-only")
    code = [n for n in names.splitlines() if ok and n.lower().endswith(CODE_SUFFIXES) and "__pycache__" not in n]
    if not code:
        return []
    shown = " · ".join(code[:4]) + (f" 외 {len(code) - 4}곳" if len(code) > 4 else "")
    return [(f"시험이 같은 모양으로 {fail.get('횟수', 0)}번 연속 실패해 멈춘 뒤에 고친 코드를 저장하려 합니다(같은 실패의 되풀이, 세 번 실패): {shown}.",
             "같은 방법을 되풀이하면 시간과 사용량만 쓰고 틀린 짐작이 굳어집니다. 명령 창으로 고친 것도 같은 고치기라서, 접근 방법을 다시 정하기 전에는 저장하지 않습니다.",
             "고친 코드는 저장하지 말고(git restore --staged <파일>), 무엇이 바뀌지 않았는지 · 다른 길은 없는지 접근 방법 자체를 다시 본 뒤 "
             "`python <프레임워크 폴더>/core/repeat_guard.py rethink --text \"<다시 본 내용>\"` 로 남깁니다. 남기면 멈춤이 풀리고 저장할 수 있습니다(사용자께 방법을 정해 달라고 하지 않습니다)."
             + (" " + fail["논의 안 된 까닭"] if fail.get("논의 안 된 까닭") else ""))]


def save_problems(project):
    out = []
    for check in (cost_list_problems, untested_problems, honesty_problems, stopped_problems):
        try:
            out += check(project)
        except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다(다른 검사가 따로 돈다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            continue
    return out
