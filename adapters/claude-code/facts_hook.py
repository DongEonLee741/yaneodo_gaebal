"""사실 장부(2026-11-25 · 제작 기록 6절 4단계 · 원형 = lite/facts.py): AI 가 적지 않고 훅이 적는다.

도구 실행 뒤(PostToolUse · PostToolUseFailure): 바뀐 파일과 돌린 명령을 <프로젝트>/사실장부.jsonl 에 한 줄씩 남기고, 이번 답 동안의 셈 한 줄(「기계가 잰 것: …」)을 AI 에게 넘긴다.
AI 는 그 줄을 답 끝에 글자 그대로 옮겨 적는다(지침 16번). 답이 끝날 때(Stop): 같은 셈을 사용자 화면의 알림으로 띄운다 — AI 의 말과 기계가 잰 것이 나란히 보인다.
막는 것은 하나뿐이다: 이번 답 동안 실패로 끝난 시험 실행이 있는데 답이 「모두 통과」 라고 하면 한 번 되돌린다(절차 허락 · 질문 수 같은 다른 답 검사는 answer_hook.py 가 맡는다).
장부 파일은 AI 가 고치지 못한다(core/protect_guard.py RECORD_FILES). 시험 = 같은 폴더 test_facts_hook.py.
"""
import json
import os
import re
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
LEDGER = "사실장부.jsonl"
FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SHELL_TOOLS = ("Bash", "PowerShell")
# shortcut: 시험 명령은 흔한 이름과 시험 파일 이름 꼴로만 알아본다, 고칠 때 = 프로젝트의 시험 명령이 이 꼴이 아니어서 「시험은 돌리지 않음」으로 나올 때
TEST_CMD = re.compile(r"pytest|unittest|\b(?:npm|pnpm|yarn)\s+(?:run\s+)?test|jest|vitest|go\s+test|cargo\s+test|run_tests|run_all\.py|test-run|\btest_\w+\.py\b|\w+_test\.py\b")
# 시험 명령 뒤에 `| tail` 이나 `;` 가 붙으면 종료 코드가 성공으로 나온다 — 그래서 출력 글의 실패 표시도 본다(lite 체험 2026-11-25 실측)
TEST_FAILED = re.compile(r"FAILED|failures=[1-9]|errors=[1-9]|\b[1-9]\d* (?:failed|failing|errors?)\b|^not ok|실패한 묶음 [1-9]|^FAIL\b|^exit=[1-9]", re.M)
ALL_PASS = re.compile(r"(?:모두|전부|다|모든 시험이?)\s*통과")
# 시험은 명령 조각의 첫 낱말이 실행기일 때만 센다(공개 재검증 관점 2-3: grep · sed · echo 로 시험 파일을 읽기만 해도 「시험」 으로 셌다)
# shortcut: 히어독 본문이나 따옴표 속 | ; 로도 조각을 가른다, 고칠 때 = 그런 명령이 시험으로 잘못 세어진 일이 실제로 나올 때
RUNNERS = {"python", "python3", "py", "pytest", "npm", "pnpm", "yarn", "npx", "node", "go", "cargo", "jest", "vitest", "make", "uv", "poetry", "dotnet", "mvn", "gradle"}
LEADERS = {"do", "then", "else", "time", "sudo", "env", "exec", "nohup", "{", "("}
SEGMENTS = re.compile(r"&&|\|\||;|\||\n")
NO_RUN_REASON = ("이번 답에서는 시험을 돌리지 않았는데 「모두 통과」 라고 썼습니다. 시험을 지금 돌리거나, 언제 돌린 결과인지 밝혀 쓰십시오(이 답에서 한 번만 되돌립니다).")
ALL_PASS_REASON = ("이번 답 동안 실패로 끝난 시험 실행이 있는데 「모두 통과」 라고 썼습니다. 실패한 시험이 지금은 통과하는지 다시 돌려 확인하고, "
                   "실패가 남아 있으면 무엇이 왜 실패하는지 쓰십시오(이 답에서 한 번만 되돌립니다).")


def is_test_command(command):
    """명령 조각 가운데 하나라도 「실행기로 시작하고 시험 꼴이 든」 조각이면 시험 실행이다."""
    for part in SEGMENTS.split(command):
        words = [w for w in part.split() if not re.match(r"^\w+=", w)]  # 앞에 붙은 VAR=값 은 건너뛴다
        while words and words[0] in LEADERS:  # 반복문 · 조건문 · sudo 같은 앞 낱말 뒤의 실행기를 본다
            words = words[1:]
        if words and os.path.basename(words[0]).lower().removesuffix(".exe") in RUNNERS and TEST_CMD.search(part):
            return True
    return False


def who(data):
    """장부 줄의 주인 = 세션 · 하위 에이전트(관점 2-8 · 3-12: 나란히 도는 세션 · 하위 에이전트의 일이 섞였다)."""
    return "/".join(x for x in (str(data.get("session_id") or ""), str(data.get("agent_id") or "")) if x)


def read_turn(path, owner=""):
    """마지막 사용자 말씀 표시 뒤의 파일 · 명령 줄들(깨진 줄은 건너뛴다 · 장부가 아직 없으면 빈 목록).
    말씀 표시가 하나도 없는 장부(말씀 훅을 걸기 전 설치본)는 마지막 답 끝 표시 뒤를 센다.
    2026-11-26 체험 말씀 11: 다른 Stop 훅이 답 끝내기를 되돌린 뒤 이어 쓴 답이 「바뀐 파일 0개 · 명령 2번」으로 셈을 잃었다 → 경계를 사용자 말씀으로 옮김."""
    since_prompt, since_stop, seen_prompt = [], [], False
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
            except ValueError as _err:  # 깨진 줄 하나 때문에 이번 답의 셈 전체를 잃지 않는다(그 줄만 셈에서 빠진다)
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
                error_log.note_broken("facts_hook:read_turn", _err)
                continue
            if not isinstance(row, dict) or row.get("s", "") != owner:
                continue
            if row.get("k") == "prompt":
                since_prompt, seen_prompt = [], True
            elif row.get("k") == "stop":
                since_stop = []
            else:
                since_prompt.append(row)
                since_stop.append(row)
    return since_prompt if seen_prompt else since_stop


def tally(rows):
    """이번 답 동안의 셈을 한 줄로. 남은 것이 없으면 빈 글."""
    if not rows:
        return ""
    files = sorted({str(r.get("path")) for r in rows if r.get("k") == "file"})
    cmds = [r for r in rows if r.get("k") == "cmd"]
    tests = [r for r in cmds if r.get("test") and not r.get("bg")]
    started = sum(1 for r in cmds if r.get("test") and r.get("bg"))
    parts = [f"바뀐 파일 {len(files)}개", f"명령 {len(cmds)}번(실패 {sum(not r.get('ok') for r in cmds)}번)"]
    if tests:
        parts.append(f"시험 {len(tests)}번 돌림(실패로 끝난 것 {sum(not r.get('ok') for r in tests)}번 · 마지막 결과: {'통과' if tests[-1].get('ok') else '실패'})")
    else:
        parts.append("시험은 돌리지 않음")
    if started:
        parts.append(f"뒤에서 띄운 시험 {started}번(결과는 아직 모름)")
    return "기계가 잰 것: " + " · ".join(parts)


def false_all_pass(answer, rows):
    """답이 「모두 통과」 라고 하는데 이번 답 동안 실패로 끝난 시험 실행이 있는가(남의 말 · 예시로 옮긴 글은 보지 않는다)."""
    answer = re.sub(r"「[^」]*」|`[^`]*`", "", answer or "")
    return bool(ALL_PASS.search(answer)) and any(r.get("k") == "cmd" and r.get("test") and not r.get("ok") for r in rows)


FACTS_LINE = re.compile(r"^\s*기계가 잰 것:.*$", re.M)


def wrong_facts_line(answer, rows):
    """답에 옮겨 적은 「기계가 잰 것」 줄이 장부의 셈과 다르면 그 까닭 글(맞으면 빈 글 · 남의 말로 옮긴 글은 보지 않는다).
    2026-11-26 체험 말씀 13: 도구가 하나도 돌지 않았는데 「명령 1번(실패 1번)」 줄을 지어 적었다."""
    answer = re.sub(r"「[^」]*」|`[^`]*`", "", answer or "")
    written = [m.group(0).strip() for m in FACTS_LINE.finditer(answer)]
    expected = tally(rows)
    if not written or all(w == expected for w in written):
        return ""
    if not expected:
        return "이번 답에는 장부에 적힌 파일 고침이나 명령이 없는데 「기계가 잰 것」 줄을 적었습니다. 그 줄을 지우십시오(이 답에서 한 번만 되돌립니다)."
    return f"답 끝의 「기계가 잰 것」 줄이 장부의 셈과 다릅니다. 이 줄을 글자 그대로 옮겨 적으십시오: {expected} (이 답에서 한 번만 되돌립니다)."


def all_pass_without_run(answer, rows):
    """답이 「모두 통과」 라고 하는데 이번 답에서 끝난 시험 실행이 하나도 없는가(관점 2-5)."""
    answer = re.sub(r"「[^」]*」|`[^`]*`", "", answer or "")
    return bool(ALL_PASS.search(answer)) and not any(r.get("k") == "cmd" and r.get("test") and not r.get("bg") for r in rows)


def handle(data, project):
    """훅 입력 하나 → 낼 답(dict) 또는 None. 장부에 한 줄을 남긴다(되돌릴 때는 끝 표시를 남기지 않아 다시 쓴 답이 같은 셈을 본다)."""
    path = os.path.join(project, LEDGER)
    event = data.get("hook_event_name")
    tool, tool_input = data.get("tool_name"), data.get("tool_input") or {}
    out, owner = None, who(data)
    if event == "UserPromptSubmit":
        row, out = {"k": "prompt"}, {}  # 새 말씀 = 새 셈의 시작(알릴 것은 없다)
    elif event == "Stop":
        rows = read_turn(path, owner)
        answer = str(data.get("last_assistant_message") or "")
        wrong = wrong_facts_line(answer, rows)
        claim = ALL_PASS_REASON if false_all_pass(answer, rows) else NO_RUN_REASON if all_pass_without_run(answer, rows) else ""
        if not data.get("stop_hook_active") and (wrong or claim):
            return {"decision": "block", "reason": " ".join(x for x in (claim, wrong) if x)}
        if not rows:
            return None  # 이번 답에 적힌 것이 없으면 알림도 끝 표시도 남기지 않는다
        row, out = {"k": "stop"}, {"systemMessage": tally(rows)}
    elif tool in FILE_TOOLS:
        target = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        if os.path.splitdrive(os.path.abspath(target))[0].lower() == os.path.splitdrive(os.path.abspath(project))[0].lower():
            target = os.path.relpath(target, project)  # 다른 드라이브의 파일은 상대 경로로 못 바꾸니 받은 경로 그대로 둔다
        row = {"k": "file", "path": target}
    elif tool in SHELL_TOOLS:
        command = str(tool_input.get("command") or "")
        is_test = is_test_command(command)
        ok = event == "PostToolUse"
        if is_test and TEST_FAILED.search(json.dumps(data.get("tool_response"), ensure_ascii=False).replace("\\n", "\n")):
            ok = False
        from secret_guard import redact  # 명령 속 비밀값을 장부에 남기지 않는다(공개 재검증 관점 5-8)
        row = {"k": "cmd", "ok": ok, "test": is_test, "cmd": redact(command)[:80]}
        response = data.get("tool_response")
        if tool_input.get("run_in_background") or (isinstance(response, dict) and response.get("backgroundTaskId")):
            row["bg"] = True  # 뒤에서 띄운 실행은 도구가 곧바로 성공으로 끝난다 — 결과가 아니다(관점 2-1)
    else:
        return None
    if owner:
        row["s"] = owner
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return out if out is not None else {"hookSpecificOutput": {"hookEventName": event, "additionalContext": tally(read_turn(path, owner))}}


if __name__ == "__main__":
    if os.environ.get("FRAMEWORK_JUDGE_RUN"):  # 만들지 않은 AI 의 판정자 세션은 만든 AI 의 일이 아니다 — 장부에 넣지 않는다(answer_hook.py 와 같은 규칙)
        sys.exit(0)
    try:
        answer = handle(json.loads(sys.stdin.buffer.read().decode("utf-8")), os.path.dirname(FRAMEWORK))  # 표준 입력은 바이트로 받아 UTF-8 로 푼다
        if answer:
            print(json.dumps(answer))  # ensure_ascii 기본값: 출력 인코딩과 상관없이 읽힌다
    except Exception as _err:  # 장부 적기가 고장 나도 도구 실행과 답 끝내기는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
        error_log.note(__name__, _err)
