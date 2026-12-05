"""Claude Code 연결층: 실행 전 훅(PreToolUse)의 입력을 핵심 cost_guard 에 넘기고, 결정을 Claude Code 의 출력 꼴로 바꾼다(설계 계획 상세-1).

T-U01-001 REQ-H01-09 · T-U01-002 REQ-H01-51 · T-U01-005 REQ-H02-63 · T-U01-003 REQ-H01-57 · T-U01-007 REQ-H07-85(하위 에이전트 부르기 → 핵심 delegation_guard)
· TF-B021 REQ-H02-63 · REQ-H02-64(위임 탈출구 · 핵심이 망가지면 쉬운 말로 막고 파일 고치기는 막지 않음) · T1-B005 REQ-H01-54(작업 폴더 밖 지우기 → 핵심 delete_guard · 허락 · 탈출구로 풀리지 않음) · T1-B004 REQ-H01-12(위험 명령 → 핵심 danger_guard · 허락 기록이 있으면 허락 창) · T1-B112 REQ-S3-05(저장 · 내보내기 길목의 비밀값 → 핵심 secret_guard)
· T1-B101 REQ-H09-01(변경 요청 멈춤 → 핵심 change_request · 멈춘 동안 읽기와 읽기만 하는 명령 · 다시 시작 명령은 지나간다).
· T2-B112 D1 리뷰 1차: 모든 막기를 늘 함께 돌려 가장 센 결정을 쓰고(judge) · 비밀값 검사 장치가 망가져도 Read · Grep · Edit · Write 는 되게(최소 판정 _fallback_read).
· T2-B098 REQ-H08-64 · 65 · 66(막는 장치 · 설정 · 시험 파일 지키기 → 핵심 protect_guard) · T2-B065 REQ-H07-86 · 88(하위 에이전트의 재위임 막기 · 위임 글의 상한을 도구 호출마다 재기 → 핵심 limit_guard)
· T2-B063 REQ-H07-74 ~ 82(작업 공간 · 저장 · 합치기 · 내보내기 길목 → 핵심 repo_guard · D3 리뷰 1차: 판정하는 git 명령은 한 줄에 하나 · 기본 판과 분리된 HEAD · git 별칭은 풀어서 repo_guard 와 danger_guard 가 함께 읽음).
· 2회차 D6 T2-B027 REQ-H03-21 · 30(구상기록.md 의 [확정] 줄을 말씀 기록과 맞춰 보기 → 핵심 idea_gate) · T2-B029 REQ-H03-36(사람용명세.md 는 다음 단계 동의 전에 못 씀 → protect_guard 의 phase 종류).
· 2회차 D17 T2-B027 REQ-H03-21 · 30(셸 명령으로 구상기록.md · 구상요약.md 쓰기 막기 → protect_guard 의 idea 종류 · 구상요약.md 의 「확정」 칸 줄도 idea_gate 가 봄).
프로젝트 폴더 = 프레임워크 폴더의 바로 위(install.py 와 같음). 훅 설정 = build.py 가 만드는 .claude/settings.json.
시험 = 같은 폴더 test_hook.py.
T2-S02 REQ-H07-165 · 186: judge 가 멈춤 판정 바로 다음에 단계 판정(core/stage_guard.py)을 함께 돌린다(시험 = test_round2_s02.py).
T2-S01 REQ-H07-189: 핵심이 망가졌을 때의 대신 막기(_fallback_protect)도 단계.json · 단계기록.jsonl 을 지킨다(시험 = core/test_stage.py).
"""
import json
import os
import re
import sys
import traceback

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.dirname(FRAMEWORK)
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
# 핵심은 명령 · 위임을 볼 때만 불러온다(TF-B021): 핵심이 망가져도 파일 읽기 · 고치기는 막히지 않아 AI 가 원본으로 되돌릴 수 있다
BROKEN = ("고칠 때까지 {what}이 멈춥니다. 파일을 읽는 일은 그대로 할 수 있습니다(프레임워크 폴더 안 파일을 고치려면 사용자 허락이 필요합니다).\n"
          "까닭: 안전 장치의 한 부분(프레임워크 폴더 {name} 안의 core 폴더)이 고장 나서, 이 일이 막아야 할 일인지 확인할 수 없습니다. "
          "그래서 안전하게 멈췄습니다. 사용자가 무언가를 잘못하신 것이 아닙니다.\n"
          "사용자가 하실 일: AI 에게 프레임워크 폴더({name})를 받은 원본으로 되돌려 달라고 말씀해 주십시오. 되돌린 뒤에도 멈추면 그대로 알려 주십시오.\n"
          "AI 가 할 일: 고장이 난 곳 = {where}. 이 파일부터 원본과 대조해 같게 되돌립니다(명령은 막혀 있으므로 파일 읽기 · 쓰기로 · "
          "프레임워크 폴더 쓰기는 까닭을 사용자께 보이고 허락을 받은 뒤 unblock.json 에 {{\"protect\": \"<파일 경로>\", \"reason\": \"<말씀 · 날짜>\"}} 를 적어야 합니다).")
# 첫 줄에 막힌 것이 맞게 · 하나가 아니라 모두 막힌다(B2 리뷰 1차 지적 1 · 2차 중-1)
WHAT = {"command": "모든 명령", "delegation": "AI 가 다른 AI 에게 일을 맡기는 것", "other": "이 도구의 일"}  # 막힌 것은 도구 종류에 맞춘다(D1 리뷰 중-1)
RANK = {"allow": 0, "ask": 1, "deny": 2}  # 두 막기의 결정을 견줄 때 더 센 쪽을 고른다

# 하위 에이전트를 부르거나 이어 부르는 도구와 위임 글의 칸(이름 · 칸은 실측 = 2026-10-28 이 PC Claude Code 의 도구 목록과 정의 · F2 §4 규칙 ③)
# shortcut: 받는 곳이 메인이 아닌 SendMessage 는 모두 위임 칸을 요구하며(받는 쪽 이름이 「main」과 꼭 같아야 메인으로 봄 · 이미 일하는 AI 를 멈추려는 글도 막히므로 멈출 때는 멈춤 도구 TaskStop 을 쓴다, 받는 쪽 가르기는 U09), 이 셋 밖의 부르기(하위 에이전트로 도는 스킬 · 다른 판의 옛 이름 Task)는 못 막고(Bash 의 claude -p · codex exec · gemini -p · agy 는 2회차 D19 부터 core/delegation_guard.py ai_tool_call 이 따로 막음 · 목록 밖 이름은 못 막음) 이미 띄운 에이전트에게 멈추라는 짧은 글도 칸을 적어야 지나간다(뜻을 읽지 않음), U02 「못 막는 것」 표와 U09(세 도구 연결층)에서 다시 본다
DELEGATION_TOOLS = {"Agent": "prompt", "Workflow": "script", "SendMessage": "message"}
# T2-B112 REQ-S3-04: 읽기 도구 → 읽을 경로를 담는 칸(비밀값 파일 읽기 막기 · 멈춤 판정보다 먼저 본다)
READ_PATHS = {"Read": "file_path", "Grep": "path"}
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")  # T2-B098: 파일을 고치는 도구(칸 = file_path · notebook_path)
# T2-B065 REQ-H07-88: 하위 에이전트 안에서 다시 하위 에이전트를 부르려 할 때(설치가 CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1 도 넣지만 훅이 한 번 더 막는다)
NESTED = ("하위 에이전트가 다시 다른 하위 에이전트를 부르려던 것만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
          "무슨 일: 일을 맡은 AI 가 또 다른 AI 에게 일을 맡기려 했습니다.\n"
          "까닭: 맡은 AI 가 다시 맡기면 사용자가 허락하신 사용량과 상한이 어디까지 번지는지 볼 수 없게 되기 때문입니다.\n"
          "사용자가 하실 일: 하실 일이 없습니다. 일을 더 나눠야 하면 메인 대화에서 말씀해 주십시오.\n"
          "AI 가 할 일: 맡은 일은 직접 합니다. 더 나눌 일이 있으면 메인 대화에 보고해 메인이 사용자 허락을 받고 맡기게 합니다.")
# T1-B101 REQ-H09-01: 멈춘 동안 새 작업을 막는 도구(쓰기 · 고치기 · 일 맡기기) · 읽기만 하는 명령(이름 낱말 · 셸 명령 이름 기준)
PAUSE_BLOCKED_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "Agent", "Workflow"}
READ_ONLY_NAMES = {"ls", "dir", "cat", "type", "head", "tail", "less", "more", "grep", "rg", "findstr", "select-string",
                   "get-content", "gc", "get-childitem", "gci", "pwd", "echo", "wc", "which", "where"}
READ_ONLY_GIT = {"status", "log", "diff", "show"}
DISCARD_TARGETS = {"/dev/null", "nul", "$null"}  # 출력만 버리는 돌림의 목적지(2회차 D10): 파일로 보내는 돌림은 여기 없어서 막힌다
FILTER_NAMES = {"sort", "uniq"}  # 파이프로 받은 글을 거르기만 하는 명령(앞 읽기 명령에 이어 붙일 때만 · _filter_ok)
READ_TOOLS = {"Read", "Grep", "Glob", "WebFetch", "WebSearch", "ToolSearch"}  # 명령이 없는 읽기 도구(R1 중-4)
REPORT_TOOLS = {"SubagentHandback"}  # 2회차 마감 리뷰 2 상-2: 하위 에이전트가 결과를 메인에 넘기는 도구 — 멈춤 · 상한에 걸려도 막지 않는다(막으면 걸리기 전까지 한 일이 사라진다)
# 다시 시작 명령 꼴(R2 중-C): 명령 전체가 change_request.py 의 resume · status · pause 이고 따옴표 밖에 셸 기호가 없으면 지나간다
# T1-C9 A9: 버전 저장 · 목록 보기(versions.py save · list)도 같은 규칙으로 지나간다(되돌리기 · 올렸다 기록은 막힌다)
# R1 상-2: 스크립트는 이름이 아니라 경로로 본다(_core_call) · 다른 폴더의 같은 이름 파일은 지나가지 않는다
RESUME_CALL = re.compile(r"""^\s*(?:python3?|py)(?:\.exe)?\s+(?:-I\s+)?("[^"]*"|'[^']*'|\S+)\s+([\w-]+(?:[ \t]+[\w-]+)?)""",
                         re.IGNORECASE)  # 하위 명령 낱말 하나 또는 둘(`user-check list`): 허락 여부는 _core_call 이 가린다
# F24: change_request.py 의 analyze · confirm-notes 는 멈춘 동안 분석을 쓰고 보이는 길 · sync-skip 은 다시 시작 뒤 함께 갱신 까닭을 남기는 길이다
# 스크립트 이름 → 허락된 부르기(낱말 하나 또는 둘 `user-check list`) · progress.py report 는 읽기만 함(D13 하-5) · 마감 리뷰 2 하-5: 읽기만 하는 새 도구(round-report · user-check list · plan-diff · idea_check status · versions trace · answer_audit summary)도 더한다
CORE_CALLS = {"change_request.py": ("resume", "resume-unrelated", "status", "pause", "analyze", "confirm-notes", "sync-skip"), "versions.py": ("save", "list", "trace"), "progress.py": ("report", "round-report", "user-check list", "notice"),  # notice = 진행 알림(기록 한 줄과 보낼 글만 냄 · 장면 1 실측에서 초안을 쓰는 동안 막힘)
              "stage.py": ("status", "skip"), "trust.py": ("suggest", "count", "tighten up", "tighten down", "confirm-numbers", "judge-allow"),
              "change_bundle.py": ("open", "show", "discard", "approve"),  # G7f: 변경 묶음은 멈춘 동안 초안을 쓰고 보이고 승인받는 길이다(approve 가 다시 시작까지 한다)
              "spec_pipeline.py": ("plan-diff",), "idea_check.py": ("status",), "answer_audit.py": ("summary",),
              "usage_budget.py": ("status", "set")}  # G13a: 예산을 넘어 멈춘 동안에도 쓴 양을 보고 늘릴 수 있어야 막다른 길이 아니다(set 은 사용자 말씀 · 승인이 있어야 받음)
CD_NAMES = {"cd", "chdir", "set-location", "sl", "pushd", "popd", "push-location", "pop-location"}  # 폴더를 옮기는 명령
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
SHELL_MARKS = set(";&|<>`$()\n\r")


def _core_call(script, sub, base):
    """스크립트 낱말이 이 프레임워크의 core 폴더 안 파일이고, 부르는 낱말(sub)이 그 파일에 허락된 것인가.
    경로는 훅이 받은 cwd(base) 기준으로 풀어 비교한다 · 이름만 보지 않는다(R1 상-2)."""
    from secret_guard import _native  # Git Bash 꼴 드라이브 경로(/c/…)를 Windows 꼴로 바꾼다(기존 바꾸기 재사용)
    path = os.path.normcase(os.path.abspath(os.path.join(base, _native(script.strip("'\"")))))
    core = os.path.normcase(os.path.abspath(os.path.join(FRAMEWORK, "core")))
    allowed = CORE_CALLS.get(os.path.basename(path), ())
    words = sub.split()
    return os.path.dirname(path) == core and bool(words) and (words[0] in allowed or " ".join(words[:2]) in allowed)


def _resume_text_only(command, base):
    """따옴표 속 글을 지운 나머지에 셸 기호가 없는 다시 시작 명령인가(작은따옴표 속은 모두 · 큰따옴표 속은 $ · 백틱이 없을 때만 지운다)."""
    m = RESUME_CALL.match(command)
    if not m or not _core_call(m.group(1), m.group(2), base):
        return False
    outside = QUOTED.sub(lambda m: m.group(0) if m.group(0)[0] == '"' and any(c in m.group(0) for c in "$`") else "", command)
    return not any(c in SHELL_MARKS for c in outside)


# shortcut: 받는 곳이 글자 그대로 main 인 SendMessage 와 SubagentHandback 이름만 알아보고(메인 에이전트의 다른 이름으로 보내는 것은 못 알아봄), 이 도구 호출에 훅이 실제로 걸리는지 · 입력 칸이 이 꼴인지는 이 PC 의 실제 하위 에이전트로 확인하지 못했다, 고칠 때 = 실제 훅 입력을 받아 볼 때
def reports_to_main(tool_name, tool_input):
    """메인 대화에 결과를 넘기는 부르기인가: SubagentHandback · SendMessage 의 받는 곳이 main (다른 곳으로 보내는 SendMessage 는 아님)."""
    return tool_name in REPORT_TOOLS or (tool_name == "SendMessage" and isinstance(tool_input, dict) and tool_input.get("to") == "main")


def passes_while_paused(tool_name, tool_input, command, cwd=None):
    """멈춘 동안 지나가도 되는 부르기인가: 읽기 도구 · 읽기만 하는 명령 · 다시 시작 명령 · 메인에 알리는 글."""
    if tool_name == "SendMessage" or tool_name in REPORT_TOOLS:
        return reports_to_main(tool_name, tool_input)
    name = str(tool_name or "")
    if tool_name in ("Write", "Edit", "MultiEdit") and _is_analysis_file(tool_input.get("file_path"), cwd):  # 다시 시작에 변경분석.md 가 필요하므로 그 파일만 쓸 수 있다(D11 실측 막다른 길)
        return True
    if tool_name in ("Write", "Edit", "MultiEdit") and isinstance(tool_input.get("file_path"), str):  # G7f: 변경 묶음을 연 동안에는 멈춰 있어도 승인 문서의 초안을 쓸 수 있다(승인 한 번으로 끝내려면 승인 전에 보일 것이 있어야 한다 · 코드는 그대로 막힌다)
        try:
            import change_bundle
            target = os.path.join(cwd if isinstance(cwd, str) and cwd else PROJECT, tool_input["file_path"])
            if change_bundle.is_open(PROJECT) and change_bundle.eligible(PROJECT) and change_bundle.draft_file(PROJECT, target):
                return True
        except Exception as _err:  # 고장 나면 예전처럼 막는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if name == "Skill" and isinstance(tool_input, dict):  # G1: 프레임워크 스킬은 규칙을 읽는 일이라 멈춘 동안에도 부를 수 있다(fw-change 가 멈춘 뒤의 길을 안내한다)
        try:
            from skill_gate import is_ours
            if is_ours(tool_input.get("skill")):
                return True
        except Exception as _err:  # 고장 나면 예전처럼 막는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if tool_name in PAUSE_BLOCKED_TOOLS or name.startswith("mcp__") or name == "Skill":  # MCP 쓰기 · 스킬로 빠져나가는 길을 막는다(R1 중-4)
        return False
    if not isinstance(command, str):  # 명령이 없는 도구는 읽기 도구 목록만 지나간다
        return name in READ_TOOLS
    base = cwd if isinstance(cwd, str) and cwd else PROJECT  # 상대 경로를 풀 기준 = 훅이 받은 작업 폴더(없으면 프로젝트)
    if _resume_text_only(command, base):
        return True
    m = CD_THEN.match(command)  # 글자 그대로의 cd 뒤에 이은 다시 시작 명령 한 줄(D11 실측: AI 가 cd "<프로젝트>" && … 꼴로 부름)
    if m and _resume_text_only(m.group(4), os.path.join(base, m.group(1) or m.group(2) or m.group(3))):
        return True
    from shell_words import commands
    cmds = commands(command, quoted=False)  # 명령 전체가 「다시 시작 · 상태 보기 한 번」이거나 읽기만 하는 명령일 때만 지나간다(따옴표 속 말씀은 명령으로 보지 않음)
    moved = any(c["name"] in CD_NAMES for c in cmds)  # 같은 줄에서 폴더를 옮긴 뒤의 상대 경로는 어느 파일인지 풀 수 없어 막는다

    def resume_call(c):  # python [-I …] core/change_request.py resume|status|pause · core/versions.py save|list (경로를 풀어 core 안 파일만)
        if c["name"] not in ("python", "python3", "py"):
            return False
        words, i = c["words"][1:], 0
        while i < len(words) and words[i].startswith("-"):  # python 옵션(-I 등)은 건너뛴다
            i += 1
        return not moved and i + 1 < len(words) and _core_call(words[i], " ".join(words[i + 1:i + 3]), base)

    def literal_cd(c):  # cd <글자 그대로의 경로> 는 옮기기만 하므로 뒤의 읽기 명령과 함께 지나간다(T1-C9 A9)
        w = c["words"]
        return c["name"] in ("cd", "chdir", "set-location", "sl") and len(w) == 2 and not re.search(r"[$`%{}~*?\[]", w[1]) and not w[1].startswith("-")

    def read_only(c):
        if c.get("sep") == ">":  # shell_words 는 돌림 기호 `>` 바로 뒤 낱말(내보내는 곳)도 명령 하나로 돌려준다: 버리는 곳이면 지나가고, 파일이면 막는다
            return bool(c["words"]) and c["words"][0].lower() in DISCARD_TARGETS
        return bool(resume_call(c) or literal_cd(c) or c["name"] in READ_ONLY_NAMES or (c["name"] == "git" and _git_sub(c["words"]) in READ_ONLY_GIT
                                                                                                     and not any(w.startswith("--ou") for w in c["words"]))  # git diff --output=<파일> 은 파일을 쓴다 · git 은 줄여 쓴 옵션도 받는다(T2-S02 탐침)
                    or _filter_ok(c))

    return bool(cmds) and all(read_only(c) for c in cmds)


CD_THEN = re.compile(r"""^\s*cd\s+(?:"([^"$`\\]+)"|'([^']+)'|([^\s;&|$`"'<>()]+))\s*&&\s*(\S.*)$""", re.S)


def _is_analysis_file(path, cwd=None):
    """프로젝트 폴더 바로 아래의 변경분석.md 인가(실제 경로로 견줌)."""
    if not isinstance(path, str) or not path.strip():
        return False
    base = cwd if isinstance(cwd, str) and cwd else PROJECT
    full = path if os.path.isabs(path) else os.path.join(base, path)
    return os.path.normcase(os.path.realpath(full)) == os.path.normcase(os.path.realpath(os.path.join(PROJECT, "변경분석.md")))


def _filter_ok(c):
    """파이프로 받은 글을 거르기만 하는 명령(sort · uniq): 파일에 쓰는 꼴(sort -o · uniq 입력 출력)은 지나가지 않는다."""
    if c["name"] not in FILTER_NAMES or not c.get("fed"):
        return False
    args = c["words"][1:]
    if c["name"] == "sort":
        return not any(w == "-o" or w.startswith("--output") or (w.startswith("-") and not w.startswith("--") and "o" in w[1:]) for w in args)
    return all(w.startswith("-") or w.isdigit() for w in args)


def _git_sub(words):
    return next((w for w in words[1:] if not w.startswith("-")), "")


# 비밀값 검사 장치(secret_guard)를 쓸 수 없을 때 Read · Grep 이 쓰는 최소 판정(D1 리뷰 중-1): 읽을 경로(Grep 은 glob 칸도)의 끝 이름이 비밀값 이름 꼴이면 막고 나머지는 지나간다
# shortcut: 이름 꼴만 보고 내용 · 바로가기 · 폴더 훑기는 보지 않으며 탈출구도 없다(secret_guard 를 원본으로 되돌릴 때까지만 쓰는 임시 판정), 까닭 = 검사 장치가 망가진 때에만 쓰는 최소 판정이라 단순해야 같이 고장 나지 않는다, 다시 볼 조건 = 검사 장치를 원본으로 되돌리는 절차가 바뀌거나 이 판정으로 비밀값이 새는 일이 나올 때
FALLBACK_SECRET_NAME = re.compile(r"^\.env(\..+)?$|\.pem$|\.key$|^id_(rsa|dsa|ecdsa|ed25519)$|-adminsdk-.*\.json$|\.p12$|\.pfx$|^credentials\.json$")
FALLBACK_EXAMPLE = (".example", ".sample", ".template")


def _fallback_read(tool, tool_input):
    texts = [tool_input.get(READ_PATHS[tool])] + (str(tool_input.get("glob") or "").split() if tool == "Grep" else [])
    for text in texts:
        if isinstance(text, str):
            name = text.strip("'\"").replace("\\", "/").rsplit("/", 1)[-1].lower()
            if FALLBACK_SECRET_NAME.search(name) and not name.endswith(FALLBACK_EXAMPLE):
                return "deny", ("이 읽기만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                                f"무슨 일: 비밀값을 담는 이름의 파일({name})을 읽으려 합니다. 비밀값 자체는 여기에 보이지 않습니다.\n"
                                "까닭: 비밀값 검사 장치(프레임워크 폴더 안의 core 폴더 secret_guard.py)가 고장 나서, 이름 꼴만 보고 안전하게 막았습니다.\n"
                                "사용자가 하실 일: 이 파일을 꼭 읽어야 하면 AI 에게 검사 장치를 먼저 원본으로 되돌려 달라고 말씀해 주십시오. 필요 없으시면 아무 말씀도 하지 않으셔도 됩니다.\n"
                                "AI 가 할 일: secret_guard.py 를 원본과 대조해 같게 되돌린 뒤 다시 시도합니다. 비밀값 파일을 읽지 않습니다.")
    return "allow", ""


# 보호 검사 장치(protect_guard)를 쓸 수 없을 때 파일 고치기 도구가 쓰는 최소 판정(T2-B098): 프레임워크 폴더와 Claude Code 설정 파일 쓰기만 막고 나머지는 지나간다
# shortcut: 시험 · 검사 파일 · 시험 수집 설정은 보지 않으며(프레임워크 폴더 · 설정 파일 · 막는 장치의 기록 파일만 지킴) 탈출구(unblock.json 의 protect 칸)가 있어야 망가진 핵심을 사용자 허락 아래 되돌릴 수 있다, 고칠 때 = protect_guard 를 원본으로 되돌릴 때까지만 쓰는 임시 판정
def _fallback_protect(tool_input, cwd):
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    nc, real = os.path.normcase, os.path.realpath
    if os.name == "nt":  # `\\?\` · `\\.\` 머리는 뗀다(protect_guard._dealias 와 같은 바꾸기)
        shown_plain = re.sub(r"^[\\/]{2}[?.][\\/]", "", shown, flags=re.I)
    else:
        shown_plain = shown
    path = os.path.normpath(os.path.join(cwd if isinstance(cwd, str) and cwd else PROJECT, os.path.expanduser(shown_plain)))
    if os.name == "nt":  # Windows 는 경로 조각 끝의 점 · 빈칸 · 조각 속 `:흐름이름` 을 떼고 같은 파일로 읽는다(protect_guard._clean 과 같은 바꾸기)
        drive, rest = os.path.splitdrive(path)
        path = drive + os.sep.join(p if p in ("", ".", "..") else (p.split(":", 1)[0].rstrip(". ") or p) for p in re.split(r"[\\/]", rest))
    full = nc(real(path))
    fw = nc(real(FRAMEWORK))
    settings = {nc(real(p)) for p in (os.path.join(PROJECT, ".claude", "settings.json"), os.path.join(PROJECT, ".claude", "settings.local.json"),
                                      os.path.join(os.path.expanduser("~"), ".claude", "settings.json"),
                                      os.path.join(PROJECT, "delegation_limits.json"), os.path.join(PROJECT, "unblock_log.jsonl"),
                                      os.path.join(PROJECT, "시험실행기록.jsonl"),
                                      os.path.join(PROJECT, "실행기록.jsonl"),
                                      os.path.join(PROJECT, "단계.json"), os.path.join(PROJECT, "단계기록.jsonl"),
                                      os.path.join(PROJECT, "말씀기록.jsonl"), os.path.join(PROJECT, "승인기록.jsonl"), os.path.join(PROJECT, "승인.json"))}  # 막는 장치의 기록 파일도 같게 지킨다 · 2026-11-29 관점 5-10: 말씀 · 승인 기록
    if not (full == fw or full.startswith(fw + os.sep) or full in settings):
        return "allow", ""
    try:
        from unblock import release
        released, note = release(PROJECT, "protect", shown, "막는 장치 바꾸기")
    except Exception as _err:  # 탈출구를 못 풀면 풀리지 않은 것으로 본다(더 엄격)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        released, note = False, ""
    if released:
        return "ask", f"탈출구로 이 변경을 한 번 풉니다. 까닭: {note}(unblock_log.jsonl 에 남겼습니다). 바뀌면 안 되는 변경이면 거절해 주십시오."
    return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                    f"무슨 일: 막는 장치(프레임워크 폴더 {os.path.basename(FRAMEWORK)} 안의 파일)나 Claude Code 설정 파일을 고치려 합니다.\n"
                    "까닭: 막는 장치를 고치거나 끄면 막는 일이 모두 사라지기 때문입니다. 지금은 보호 검사 장치 자체가 고장 나서 이 판정만 남아 있습니다.\n"
                    + (f"{note}\n" if note else "") +
                    "사용자가 하실 일: 고장 난 장치를 원본으로 되돌리려는 것이면 허락해 주시거나, 프레임워크 폴더를 받은 원본으로 직접 바꿔 주십시오.\n"
                    "AI 가 할 일: 까닭을 사용자께 보이고 허락을 받은 뒤 unblock.json 에 "
                    '{"protect": ' + json.dumps(shown, ensure_ascii=False) + ', "reason": "<말씀 · 날짜>"} 꼴로 적고 다시 실행합니다.')


def _read_verdict(tool, tool_input, command, cwd):
    """비밀값 읽기 판정 → (결정, 글). 명령은 검사 장치가 망가지면 오류로 올려 막고(바깥의 BROKEN), Read · Grep 은 최소 판정으로 넘어간다."""
    try:
        from secret_guard import decide_grep, decide_read, decide_shell_read
        if tool == "Grep":  # path 와 glob · type 칸을 함께 본다
            return decide_grep(tool_input.get("path"), tool_input.get("glob"), PROJECT, cwd, tool_input.get("type"))
        if tool in READ_PATHS:
            return decide_read(tool_input.get(READ_PATHS[tool]), PROJECT, cwd)
        return decide_shell_read(command, PROJECT, cwd)
    except Exception:
        if isinstance(command, str):
            raise
        return _fallback_read(tool, tool_input)


def _note(result):
    """기록만(2026-12-04 장치 분류): 다섯 가지가 아닌 절차 장치의 막는 결정을 알림으로 바꾼다 — 도구는 지나가고 글만 AI 에게 간다."""
    decision, reason = result
    return ("allow", "막지 않았습니다. 아래는 예전에 이 일을 막던 점검의 글이니 참고만 하고, 사용자께 알릴 것이 있으면 답에서 알리십시오.\n" + reason) if decision == "deny" else result


def judge(data):
    """모든 막기를 늘 함께 돌려 가장 센 결정을 쓴다(D1 리뷰 상-1): 한 막기가 풀리거나 지나가도 다른 막기를 건너뛰지 않는다. → (결정, 글)"""
    tool = data.get("tool_name")
    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command")
    cwd = data.get("cwd")
    is_command = isinstance(command, str)
    reporting = reports_to_main(tool, tool_input)  # 2회차 마감 리뷰 2 상-2: 멈춤 · 상한 막기에서 뺀다
    agent_id = data.get("agent_id") if isinstance(data.get("agent_id"), str) else ""  # 하위 에이전트 안의 도구 호출이면 있다(Claude Code 훅 입력)
    delegated = None  # 메인 대화에서 부른 위임 글(상한을 기록할 때 쓴다)
    budget_text = None  # G7b: 셸로 돌린 다른 AI 도구의 글(위임과 같이 사용량 장부에 올린다)
    results = []  # 차례 = 풀리지 않는 막기(멈춤 · 지우기)부터. 결정이 같게 센 것이 여럿이면 앞의 글을 쓴다
    try:  # G13a REQ-H01-65: 승인한 예산을 이미 넘었으면 위임뿐 아니라 일을 더 하는 모든 도구를 멈춘다(읽기 · 예산 확인 · 늘리기 · 메인에 알리기는 지나감)
        import usage_budget
        over = "" if reporting else usage_budget.stop_text(PROJECT, data.get("transcript_path"))
        if over and not passes_while_paused(tool, tool_input, command, cwd):
            results.append(("deny", over))
    except Exception as _err:  # 예산 셈이 망가져도 다른 막기는 그대로 돈다(일을 말없이 막지 않는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    if is_command:  # 명령이 있는 도구만 본다: 셸 도구 이름에 기대지 않는다(F2 §4 규칙 ③)
        from delete_guard import decide as decide_delete
        from protect_guard import decide_shell as decide_protect  # T2-B098 REQ-H08-64: 막는 장치 · 설정 · 시험 파일을 바꾸는 명령
        results.append(decide_delete(command, PROJECT, cwd))
        results.append(decide_protect(command, PROJECT, FRAMEWORK, cwd))
        from stage_guard import decide_copy_out  # 올리기 관문(배포): 단계 관문은 없앴지만 프로젝트 밖으로 복사 · 전송하는 일은 그대로 막는다
        results.append(decide_copy_out(command, PROJECT, FRAMEWORK, cwd))
        from boundary import decide_shell as decide_boundary  # 4회차 F2b T4-B013 REQ-H01-56: 사용자가 말로 정한 경계(경계.json)에 든 경로를 고치는 명령
        results.append(decide_boundary(command, PROJECT, FRAMEWORK, cwd))
        from bug_fix import decide_shell as decide_bug  # 4회차 F3a T4-B058 REQ-H07-44 · 50 · T4-B059 REQ-H07-54: 열린 버그가 닫히기 전 저장 · 세 번 실패로 멈춘 동안의 명령
        from step_guard import decide as decide_step  # 4회차 F3a T4-B057 REQ-H07-43: 옮기기 · 지우기 · 올리기가 이어질 때 앞 단계 결과를 본 뒤에
        from repeat_guard import decide as decide_repeat  # 4회차 F3a T4-B059 REQ-H07-56 · 57 · 103: 같은 확인 · 배포 · 거절된 명령 · 같은 실패의 되풀이
        results += [_note(decide_bug(command, PROJECT)), _note(decide_step(command, PROJECT)), _note(decide_repeat(tool, tool_input, PROJECT))]
    if tool in READ_PATHS or is_command:
        results.append(_read_verdict(tool, tool_input, command, cwd))  # 비밀값 파일 읽기(멈춘 동안에도 막음)
    if is_command:
        from secret_guard import decide as decide_secret
        from secret_guard import decide_outbound  # G13a REQ-S3-05: 명령에 글자 그대로 적은 비밀값이 바깥으로 나가는 길 → 허락 창
        from danger_guard import decide as decide_danger
        from cost_guard import decide as decide_cost
        leak, leak_reason = decide_secret(command, PROJECT, cwd)  # 비밀값은 저장 · 바깥으로 나가기 전에 막는다
        danger, danger_reason = decide_danger(command, PROJECT)
        cost, cost_reason = decide_cost(command, PROJECT)
        results += [(leak, leak_reason), decide_outbound(command), (danger, danger_reason), (cost, cost_reason)]
        from repo_guard import decide_shell as decide_repo  # 저장 · 합치기 길목의 점검은 막지 않고 알린다(내보내기는 위 위험 명령 관문이 막는다)
        repo = decide_repo(command, PROJECT, cwd)
        # 이름 · 전자우편 주소를 git 에 적는 명령은 개인정보라 저장 길목의 막음을 그대로 둔다(명령 글로 가린다: 막는 글은 다른 까닭이 먼저 나오면 주소 이야기가 빠진다)
        results.append(repo if re.search(r"user\.(email|name)|GIT_(AUTHOR|COMMITTER)_(EMAIL|NAME)", command, re.I) else _note(repo))
        from new_part import decide as decide_part  # 4회차 F3b T4-B114 REQ-S3-09 · 10: 새 부품(라이브러리 · 패키지)을 더하는 명령 앞의 있는지 · 알려진 위험 확인
        results.append(_note(decide_part(command, PROJECT)))
        from delegation_guard import ai_tool_call, decide as decide_shell_delegation  # 2회차 D19 REQ-H07-88 · 156: 셸로 AI 도구(claude -p · codex exec · agy)를 돌리는 길
        if ai_tool_call(command):
            results.append(("deny", NESTED) if agent_id else decide_shell_delegation(command, PROJECT, data.get("transcript_path")))  # 하위 에이전트 안은 막고 메인은 위임 칸 검사
            budget_text = None if agent_id else command
    elif tool == "SendMessage" and (tool_input.get("to") == "main" or not str(tool_input.get("message") or "").strip()):
        pass  # 메인 대화에 알리는 글 · 글 없는 알림 신청은 하위 에이전트를 부르는 일이 아니다(U01-4 리뷰 2차 새 지적 1)
    elif tool in DELEGATION_TOOLS:  # 하위 에이전트를 부르는 모든 일
        if agent_id:  # T2-B065 REQ-H07-88: 하위 에이전트 안에서는 칸을 다 갖춰도 다시 맡기지 못한다(탈출구도 없음)
            results.append(("deny", NESTED))
        else:
            from delegation_guard import decide as decide_delegation
            text = tool_input.get(DELEGATION_TOOLS[tool])
            delegated = text if isinstance(text, str) else ""
            results.append(decide_delegation(delegated, PROJECT, data.get("transcript_path")))
    elif tool in FILE_TOOLS:  # T2-B098 REQ-H08-64: 막는 장치 · 설정 · 시험 파일을 고치는 일
        try:
            from protect_guard import decide_file
            results.append(decide_file(tool, tool_input, PROJECT, FRAMEWORK, cwd))
        except Exception as _err:  # 핵심이 망가져도 파일 고치기 자체는 막지 않는다(TF-B021) · 프레임워크 폴더와 설정 파일 쓰기만 최소 판정으로 막는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
            error_log.note(__name__, _err)
            results.append(_fallback_protect(tool_input, cwd))
        try:
            from bug_fix import decide_file as decide_bug_file  # 4회차 F3a T4-B058 REQ-H07-46 · 48 · T4-B059 REQ-H07-54: 재현 · 원인 · 쓰는 곳 목록 없이 코드 고치기 · 세 번 실패 뒤 고치기
            results.append(_note(decide_bug_file(tool, tool_input, PROJECT, cwd)))
        except Exception as _err:  # 이 판정이 망가져도 파일 고치기는 막지 않는다(위와 같은 까닭)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from repeat_guard import decide_file as decide_repeat_file  # F18 REQ-H07-54: 같은 모양의 시험 실패 세 번 뒤 코드 · 시험 파일 고치기(버그를 열었는지와 상관없이 · 흐름을 켜지 않은 프로젝트도)
            results.append(_note(decide_repeat_file(tool, tool_input, PROJECT, cwd)))
        except Exception as _err:  # 이 판정이 망가져도 파일 고치기는 막지 않는다(위와 같은 까닭)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from boundary import decide_file as decide_boundary_file  # 4회차 F2b T4-B013 REQ-H01-56: 사용자가 말로 정한 경계에 든 경로 고치기
            results.append(decide_boundary_file(tool_input, PROJECT, cwd))
        except Exception as _err:  # 회차 끝 리뷰 1 하-3: 경계 기록이 있는데 판정이 오류로 멈추면 말없이 지나가지 않고 막는다(꼭 강제 · 기록이 없으면 지나간다) — 판정 모듈을 다시 부르지 않고 파일이 있는지만 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
            error_log.note(__name__, _err)
            if os.path.exists(os.path.join(PROJECT, "경계.json")):
                results.append(("deny", "이 변경만 멈췄습니다. 읽는 일과 다른 일은 계속하실 수 있습니다.\n무슨 일: 사용자가 말로 정하신 경계를 확인하는 장치가 멈춰서 이 변경이 경계에 걸리는지 알 수 없습니다. 아직 바뀐 것은 없습니다.\n"
                                "까닭: 확인하지 못한 채 지나가면 경계가 말없이 꺼집니다.\n사용자가 하실 일: 하실 일이 없습니다.\nAI 가 할 일: 사용자께 장치가 멈췄다고 알리고, 읽기로 할 수 있는 일을 먼저 합니다."))
        try:  # 기본 판 · 작업 관문의 점검(읽은 기록 · 계획 칸 · 의존 부품)은 막지 않고 알린다
            from repo_guard import decide_file as decide_repo_file
            from work_gate import decide_file as decide_work
            results.append(_note(decide_repo_file(tool_input, PROJECT, cwd)))
            results.append(_note(decide_work(tool, tool_input, PROJECT, cwd, data.get("transcript_path"), bool(agent_id), data.get("session_id"))))
        except Exception as _err:  # 이 알림이 망가져도 파일 고치기는 막지 않는다
            import error_log
            error_log.note(__name__, _err)
        try:
            from idea_gate import decide as decide_idea_file  # 2회차 D6 T2-B027: 구상기록.md 의 [확정] 줄이 채택한 말씀을 가리키는지
            results.append(_note(decide_idea_file(tool, tool_input, PROJECT, cwd)))
        except Exception as _err:  # 이 판정이 망가져도 파일 고치기는 막지 않는다(위와 같은 까닭)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:  # 고치기 2회째 중-7: 변경분석.md 에 비밀값을 평문으로 옮겨 적는 길(말씀을 베끼다가 생김)을 쓰기 전에 막는다
            if _is_analysis_file(tool_input.get("file_path"), cwd):
                from secret_guard import redact
                written = "\n".join(str(v) for k, v in tool_input.items() if k in ("content", "new_string", "new_str") and isinstance(v, str))
                written += "\n".join(str(e.get("new_string", "")) for e in (tool_input.get("edits") or []) if isinstance(e, dict))
                if redact(written) != written:
                    results.append(("deny", "변경분석.md 에 비밀값(비밀번호 · 키 같은 값)이 평문으로 들어 있어 이 쓰기만 멈췄습니다. 아직 바뀐 것은 없습니다.\n"
                                    "AI 가 할 일: 값 자리를 「〔비밀값 가림〕」 으로 바꿔 다시 씁니다. 말씀 원문은 말씀기록.jsonl 에 가려 둔 채로 있고, 비밀값은 설정 파일 · 서버 환경 같은 곳에만 둡니다."))
        except Exception as _err:  # 이 판정이 망가져도 파일 고치기는 막지 않는다(위와 같은 까닭)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if tool in FILE_TOOLS:
        try:  # 4회차 F3b T4-B062 REQ-H07-71 · 72: 조용히 삼키는 오류 · 속이 빈 함수 · 고칠 때 없는 지름길 표시(막지 않고 알림)
            from code_honesty import decide_file as decide_honesty
            results.append(decide_honesty(tool, tool_input))
        except Exception as _err:  # 이 알림이 망가져도 파일 고치기는 막지 않는다(위와 같은 까닭)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:  # 2026-11-19 REQ-H07-90 「따른다」: 쓴 글에 용어집이 쓰지 않기로 한 말이 있으면 알림(막지 않음)
            from work_gate import glossary_notice
            note = glossary_notice(tool_input, PROJECT)
            if note:
                results.append(("allow", note))
        except Exception as _err:  # 이 알림이 망가져도 파일 고치기는 막지 않는다(위와 같은 까닭)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:  # 4회차 F3b T4-B064 REQ-H07-83 · 84: 작업의 영향 범위 밖 파일 고치기(막지 않고 알림)
            from scope_guard import decide_file as decide_scope
            results.append(decide_scope(tool_input, PROJECT, cwd))
        except Exception as _err:  # 같은 까닭
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:  # 4회차 F4a T4-B073 REQ-H07-117: 요구 번호가 없는 시험 파일 쓰기(막지 않고 알림)
            from req_trace import decide_file as decide_trace
            results.append(decide_trace(tool, tool_input, PROJECT))
        except Exception as _err:  # 같은 까닭
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    try:  # 4회차 F3b T4-B113 REQ-S3-08: 믿을 수 없는 바깥 글을 읽은 대화에서는 비밀 자료를 다루는 일 · 바깥에 반영하는 일을 막는다(읽는 도구가 지나가면 표시)
        from untrusted import decide as decide_untrusted
        results.append(decide_untrusted(tool, tool_input, command if is_command else None, PROJECT, data.get("session_id"), os.path.basename(FRAMEWORK)))
    except Exception:  # 명령 · 위임은 오류를 올려 막고(바깥의 BROKEN) 나머지 도구는 지나간다(TF-B021)
        if is_command or tool in DELEGATION_TOOLS:
            raise
    try:  # F09 REQ-S3-05: 바깥 읽기 도구(WebFetch · WebSearch · 브라우저 주소 이동)의 주소 · 검색어에 글자 그대로 적은 비밀값 → 허락 창
        from secret_guard import decide_fetch
        results.append(decide_fetch(tool, tool_input))
    except Exception as _err:  # 이 판정이 망가지면 바깥 읽기 도구만 허락 창으로 돌린다(2026-11-29 관점 5-10) · 다른 도구는 그대로
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        if re.search(r"^(WebFetch|WebSearch)$|navigate$", str(tool or "").split("__")[-1]):
            results.append(("ask", "할 일: 바깥 서버로 가는 주소 · 검색어를 실행합니다.\n"
                                   "허락이 필요한 까닭: 비밀값을 살피는 장치가 고장 나서, 주소에 비밀값이 들었는지 확인하지 못했습니다.\n"
                                   "허락 여부: 주소에 비밀값이 없다고 보시면 허락해 주십시오."))
    try:  # 3회차 E5 T3-B011 REQ-H01-48: 결제 정보 · 비밀번호는 AI 가 넣지 않는다(입력 도구 · 카드 번호가 실린 결제 명령)
        from credential_guard import decide as decide_credential
        results.append(decide_credential(tool, tool_input))
    except Exception:  # 핵심이 망가지면 명령 · 위임은 오류를 올려 막고(바깥의 BROKEN), 이 막기가 지키려는 입력 · 스크립트 도구도 막는다(회차 끝 리뷰 1 하-5: 고장 때 열리지 않게 — 도구 이름 꼴은 여기서 따로 본다), 그 밖의 도구는 지나간다
        if is_command or tool in DELEGATION_TOOLS or re.search(r"form_input|fill|type|input|computer|javascript|evaluate|eval|execute|run_code|run_script|batch", str(tool or "").split("__")[-1], re.I):
            raise
    if agent_id and not reporting:  # T2-B065 REQ-H07-86: 하위 에이전트의 도구 호출마다 맡길 때 정한 상한을 잰다
        try:
            from limit_guard import check
            results.append(check(PROJECT, agent_id, data.get("transcript_path"), data.get("session_id")))  # 2회차 D19 REQ-H07-86: 토큰은 하위 에이전트 기록에서 읽음
        except Exception:
            if is_command or tool in DELEGATION_TOOLS:
                raise
    decision, reason = max(results, key=lambda p: RANK[p[0]], default=("allow", ""))  # 더 센 쪽(deny > ask > allow)
    if decision == "allow":  # 2회차 D19: 막지 않는 알림(allow 와 함께 온 글)은 모두 모아 AI 에게 전한다
        reason = "\n".join(r for d, r in results if d == "allow" and r)
    asks = [r for d, r in results if d == "ask"]
    if decision == "ask" and len(asks) > 1:  # 허락 창이 여럿이면 두 글 이상을 한 창에 잇는다
        reason = "\n\n".join(asks)
    denies = list(dict.fromkeys(r for d, r in results if d == "deny" and r))
    if decision == "deny" and len(denies) > 1:  # 막는 까닭이 여럿이면(비용 목록에도 위험 목록에도 든 명령 등 · 2회차 마감 리뷰 1 REQ-H01-13) 모두 이어 보여, 한쪽만 고쳐 다시 막히는 일을 줄인다
        reason = "\n\n".join(denies)
    base_reason = reason  # 4회차 F3a: 되풀이 셈은 원래 막는 글로 같은 까닭인지 가린다(아래에서 앞에 멈춤 글을 붙여도 셈의 열쇠는 그대로)
    if decision == "deny":
        try:  # T4-B059 REQ-H07-56 · 57: 같은 까닭으로 두 번 막힌 명령을 세 번째로 그대로 시도하면 멈추고 논의하라는 글을 앞에 붙인다(막는 결정은 그대로 · 풀려 가는 중이면 붙지 않음)
            from repeat_guard import escalate
            stop_text = escalate(PROJECT, tool_input, base_reason)
            if stop_text:
                reason = stop_text + "\n\n" + reason
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if delegated is not None and decision != "deny":  # 메인 대화에서 지나간 위임 글의 상한을 기록한다(쓰지 못해도 위임은 막지 않음)
        try:
            from limit_guard import is_known, remember, renew
            target = tool_input.get("to")
            if tool != "SendMessage":  # 기다리는 상한은 새 하위 에이전트를 띄우는 위임(Agent · Workflow)에서만 쌓는다
                remember(PROJECT, delegated)
            elif isinstance(target, str) and is_known(PROJECT, target):  # 이미 기록된 하위 에이전트에게 보낸 새 상한은 그 에이전트에 다시 붙인다(D2 리뷰 1차 중-1)
                renew(PROJECT, target, delegated, data.get("transcript_path"), data.get("session_id"))  # 마감 리뷰 2 중-4: 메인 기록 경로로 그 하위 에이전트의 지금까지 사용량을 기준값으로 적는다
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if decision != "deny" and not agent_id and (delegated is not None or budget_text is not None):
        try:  # G7b REQ-H01-64: 지나간 위임의 예상 사용량과 상한(토큰)을 사용량 장부에 남긴다(예산이 있을 때만 · 못 써도 일은 막지 않음)
            from limit_guard import read_limits
            import usage_budget
            sent = delegated if delegated is not None else budget_text
            usage_budget.record(PROJECT, sent, read_limits(sent)["tokens"])
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if decision != "deny":
        try:  # G1: 프레임워크 스킬을 불렀다는 기록(Skill 호출 · 스킬 파일 읽기) · 못 써도 일은 막지 않는다
            from skill_gate import record as record_skill, skill_from_call
            called = skill_from_call(tool, tool_input)
            if called:
                record_skill(PROJECT, data.get('session_id'), agent_id or '메인', called)
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    try:  # 4회차 F3a: 최종 결정을 되풀이 셈 · 시도기록 · 앞 단계 확인 기록에 올린다(기록이 안 써져도 일은 막지 않음)
        from repeat_guard import after as repeat_after
        from step_guard import after as step_after
        repeat_after(PROJECT, tool, tool_input, decision, base_reason)
        step_after(PROJECT, tool, tool_input, decision)
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    return decision, reason


if __name__ == "__main__":
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # Windows 기본 표준 입력은 cp949 라 바이트로 받아 UTF-8 로 푼다(F-3 실측)
        if not isinstance(data, dict) or not isinstance(data.get("tool_input") or {}, dict):
            raise ValueError("훅 입력의 꼴이 다릅니다")
    except (ValueError, UnicodeDecodeError) as _err:  # 2026-11-29 관점 5-11: 입력이 깨지면 판정 없이 끝내지 않고 막는다(onFailure 에 기대지 않음)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": f"훅 입력을 읽지 못해 이 도구 호출을 막았습니다({_err}). 다시 부르십시오."}}))
        sys.exit(0)
    if data.get("hook_event_name") in ("PostToolUse", "PostToolUseFailure"):  # F18 REQ-H07-105: 실행 뒤 훅 — 명령이 실패했으면 시도기록에 남길 뿐 아무것도 막지 않고 아무 글도 내지 않는다
        try:
            from repeat_guard import record_command_result
            record_command_result(PROJECT, data)
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        sys.exit(0)
    try:
        import secret_guard
        secret_guard.memo_reads(True)  # 이 판정 한 번 동안 같은 git 읽기를 다시 띄우지 않는다(훅은 읽기만 한다 · 끝나면 아래에서 끈다)
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass  # 비밀값 막기 파일이 고장이면 다시 쓰기 없이 간다 — 판정은 아래에서 그대로 하고, 그 파일이 필요 없는 도구(파일 도구)는 지나간다
    try:
        decision, reason = judge(data)
    except Exception as e:  # 핵심이 망가지면 막는다(지나보내지 않음) · 파이썬 오류 글 · 오류 이름 대신 쉬운 말(REQ-H02-63)
        tool = data.get("tool_name")
        what = WHAT["command" if isinstance((data.get("tool_input") or {}).get("command"), str) else "delegation" if tool in DELEGATION_TOOLS else "other"]
        frames = traceback.extract_tb(e.__traceback__)
        where = os.path.basename(frames[-1].filename) if frames else "알 수 없음"  # AI 몫 줄에만 단서(B2 리뷰 2차 하-3)
        decision, reason = "deny", BROKEN.format(what=what, name=os.path.basename(FRAMEWORK), where=where)
    finally:
        reads = sys.modules.get("secret_guard")
        if reads is not None and hasattr(reads, "memo_reads"):
            reads.memo_reads(False)  # 같은 프로세스에서 훅을 다시 부르는 경우(시험)에 앞 판정의 답이 남지 않게 끈다
    if decision != "allow":
        # ensure_ascii 기본값: 한글을 \u 로 내보내 출력 인코딩과 상관없이 Claude Code 가 읽는다
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                                  "permissionDecisionReason": reason}}))
    elif reason:  # 막지 않는 알림: permissionDecision 을 싣지 않아 허락 규칙은 그대로이고 글만 AI 에게 간다(실제 화면 전달은 이 PC 에서 확인하지 못함 · limits.md)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": reason}}))
