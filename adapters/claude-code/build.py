"""Claude Code 연결층: 핵심의 지시 원본(core/instructions.md)으로 프로젝트의 CLAUDE.md 를, 실행 전 훅으로 .claude/settings.json 을 만든다
(설계 계획 상세-1 · 상세-2 · 승인-10).

T-U01-004 REQ-H02-51 · T-U01-001 REQ-H01-09.
첫 줄이 표지(MARK)인 CLAUDE.md 와, 지금 만들 것과 같은 settings.json 은 프레임워크가 만든 것이라 새로 만든다.
사용자가 쓴 파일이 하나라도 있으면 아무것도 쓰지 않고 까닭과 함께 멈춘다(승인-2 「사용자 기록은 건드리지 않는다」).
부르는 곳 = install.py 의 build(framework, project) · 시험 = 구현/test_install.py.
T2-S01 REQ-H07-164 · 189: 설치할 때 단계.json 이 없을 때만 {"단계": "구상"} 으로 만들고(다시 설치해도 있던 단계를 그대로 둠) 단계 기록 두 파일을 .gitignore 에 더한다(시험 = core/test_stage.py).
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # adapters/ — 세 연결층이 함께 쓰는 스킬 복사
import skills_install  # noqa: E402

SKILLS_REL = os.path.join(".claude", "skills")  # Claude Code 의 스킬 폴더
STYLE_NAME = "framework-report"  # 출력 스타일(멈춤 기준 2026-11-26): 되돌리지 않게 된 답의 꼴을 권한다 · 원본 = 이 폴더 output_style.md
STYLE_MARK = "<!-- framework-report:"  # 이 표지가 든 스타일 파일만 프레임워크가 만든 것으로 보고 다시 쓴다

MARK = "<!-- 프레임워크가 원본(core/instructions.md)에서 만든 파일입니다. 직접 고치지 말고 원본을 고친 뒤 설치 명령을 다시 실행하십시오. -->"


def _settings(name):
    # shortcut: 맥에는 python3 만 있는 경우가 있다, 맥에서 설치할 때(U09 이후) 명령 이름을 고른다
    command = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/hook.py"'
    check = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/selfcheck.py"'
    # 세션 시작 기록 넘김(T1-B105 REQ-H10-02): 실패하면 글로 알리므로 onFailure 를 두지 않는다
    start = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/session_start.py"'
    # 말씀 · 답 끝 훅(T1-B101 REQ-H09-01 · REQ-H09-03): 표시를 남기고 되돌리는 장치라 onFailure 를 두지 않는다
    prompt = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/prompt_hook.py"'
    stop = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/stop_hook.py"'
    # 답의 꼴 · 답 길이 훅(2회차 D5): 멈춤 보고 · 결정 요청 검사(stop_hook.py)와 따로 건다
    answer = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/answer_hook.py"'
    # matcher "*" = 도구 이름에 기대지 않는다(F2 §4 규칙 ③) · onFailure = 훅이 고장 나면 막는다(승인-10 · F-3 cc_run3)
    # 세션 시작 점검(TF-B099 REQ-H08-68): 점검 자신은 어떤 오류든 알림으로 바꾸므로 onFailure 를 두지 않는다
    # 하위 에이전트가 다시 하위 에이전트를 띄우지 못하게 한다(T2-B065 REQ-H07-88 · Claude Code 공식 문서 sub-agents 의 환경 변수 · 훅도 한 번 더 막음)
    # 실행 뒤 훅(F18 REQ-H07-105): 명령이 실패했으면 시도기록에 남길 뿐이라 같은 hook.py 를 쓰고 onFailure 를 두지 않는다(훅 이름이 PostToolUse 인 입력은 hook.py 가 판정 없이 기록만 한다)
    # 사실 장부 훅(2026-11-25 · 방향분석 6절 4단계): 바뀐 파일과 돌린 명령을 적고 「기계가 잰 것」 줄을 AI 와 화면에 넘긴다 · 막지 않는 기록이라 onFailure 를 두지 않는다
    facts = f'python "$CLAUDE_PROJECT_DIR/{name}/adapters/claude-code/facts_hook.py"'
    return {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command, "onFailure": "block"}]}],
                      "PostToolUse": [{"matcher": "Bash|PowerShell", "hooks": [{"type": "command", "command": command}]},
                                      {"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell", "hooks": [{"type": "command", "command": facts}]}],
                      "PostToolUseFailure": [{"matcher": "Bash|PowerShell", "hooks": [{"type": "command", "command": command}, {"type": "command", "command": facts}]}],
                      "SessionStart": [{"hooks": [{"type": "command", "command": check}, {"type": "command", "command": start}]}],
                      "UserPromptSubmit": [{"hooks": [{"type": "command", "command": prompt}, {"type": "command", "command": facts}]}],
                      "Stop": [{"hooks": [{"type": "command", "command": stop}, {"type": "command", "command": answer}, {"type": "command", "command": facts}]}]},
            # 화면 훅(display_hook.py)은 걸지 않는다(멈춤 기준 2026-11-26): 처음 답을 감추면 사용자가 AI 가 실제로 쓴 글을 못 본다 — 드러내기와 반대 · 파일은 남겨 둠
            # FRAMEWORK_JUDGE=on: 사용자 프로젝트에서는 작은 AI 판정을 켠다(2회차 D13 후속 · core/ai_judge.py 의 켜기 규칙 · 설치하지 않은 곳과 시험은 꺼져 있음)
            # FRAMEWORK_JUDGE_SPEC=on(T7): 명세를 승인하는 때의 판정(core/spec_judge.py)은 기본으로 켠다 · 이용자가 project.json 에 "judge_spec": false 를 적어 끈다(core/ai_judge.py spec_enabled)
            # FRAMEWORK_ANSWER_REWRITE=narrow(2026-11-25 · 방향분석 6절 3단계): 답을 다시 쓰게 하는 검사를 내용 규칙으로 좁힌다(꼴 검사는 기록만 · adapters/claude-code/answer_hook.py _narrow) · 이 줄을 지우면 예전처럼 모든 검사가 다시 쓰게 한다
            "env": {"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1", "FRAMEWORK_JUDGE": "on", "FRAMEWORK_JUDGE_SPEC": "on", "FRAMEWORK_ANSWER_REWRITE": "narrow"},
            "outputStyle": STYLE_NAME}


def _commands(settings):
    return [h.get("command") for entries in settings["hooks"].values() for e in entries for h in e["hooks"]]


def _is_ours_settings(path, expected):
    # 앞 판이 만든 설정도 우리 것으로 본다(B1 리뷰 1차 지적 4): 칸이 hooks 하나뿐이고 모든 훅 명령이 이 판이 만드는 명령 가운데 하나일 때
    # shortcut: 명령 글만 견준다 — 사용자가 자기 훅이나 hooks 밖의 칸을 더하면 사용자 파일로 보고 멈추지만(안전한 쪽), 우리 훅에 붙인 칸(matcher · timeout 등)은 다시 설치할 때 지워진다(막는 쪽으로 돌아감 · B1 리뷰 2차 N2), 고칠 때 = 판 올림(승인-2) 때 합치는 길을 만든다
    with open(path, encoding="utf-8", errors="replace") as f:
        try:
            found = json.load(f)
            # env 칸은 우리가 넣는 값 그대로일 때만(T2-B065) · 앞 판(hooks 만 있던 설정)도 우리 것이다
            # permissions 칸(G12f REQ-H07-258)은 사용자가 적은 값이어도 합칠 수 있는 꼴이면 받는다(그 값은 지우지 않고 합침 · hooks 없이 permissions 만 있는 파일도 합침)
            legacy = {cmd.replace("/stop_hook.py", "/display_hook.py") for cmd in _commands(expected) if cmd.endswith('/stop_hook.py"')}  # 앞 판이 걸던 화면 훅(2026-11-26 뺌)도 우리 것이다 — 없으면 판을 올리는 다시 설치가 멈춘다
            hooks_ok = set(_commands(found)) <= set(_commands(expected)) | legacy if "hooks" in found else True
            return (("hooks" in found or "permissions" in found) and set(found) <= {"hooks", "env", "permissions", "outputStyle"} and hooks_ok
                    and found.get("outputStyle", expected.get("outputStyle")) == expected.get("outputStyle")  # 사용자가 다른 스타일을 골라 두었으면 사용자 파일로 본다
                    and _permission_rules(found.get("permissions", {})) and found.get("env", {}).items() <= expected["env"].items())
        except (ValueError, TypeError, AttributeError, KeyError) as _err:  # 설정 꼴이 예상과 다르면 이 프레임워크가 쓴 설정이 아닌 것으로 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("build:_is_ours_settings", _err)
            return False


def _permission_module(framework):
    # 권한 규칙(permissions.ask · deny)은 core/permission_rules.py 한 곳에서 나온다(위험 판정의 목록과 같은 목록 · G12f REQ-H07-258)
    core = os.path.join(framework, "core")
    if core not in sys.path:
        sys.path.insert(0, core)
    import permission_rules
    return permission_rules


def _permission_rules(value):
    # allow · ask · deny 는 글 목록이어야 하고, 그 밖의 칸(defaultMode 등)은 글이면 그대로 둔다
    return isinstance(value, dict) and all((isinstance(v, list) and all(isinstance(x, str) for x in v)) or (isinstance(v, str) and k not in ("allow", "ask", "deny"))
                                           for k, v in value.items())


def build(framework, project):
    name = os.path.basename(framework)
    if not name.isascii():
        print(f"프레임워크 폴더 이름({name})에 영문이 아닌 글자가 있어서 설치하지 않았습니다. 훅 명령에 한글이 들어가면 도구가 훅을 부르지 못한 일이 있었습니다"
              "(설계 계획 F2 §4 규칙 ②). 폴더 이름을 영문으로 바꾼 뒤 설치 명령을 다시 실행해 주십시오.", file=sys.stderr)
        return 1
    with open(os.path.join(framework, "core", "instructions.md"), encoding="utf-8") as f:
        source = f.read()
    settings = _settings(name)
    target = os.path.join(project, "CLAUDE.md")
    settings_target = os.path.join(project, ".claude", "settings.json")
    users = []
    if os.path.exists(target):
        # 사용자 파일은 어떤 인코딩일지 모른다: 못 읽는 글자는 바꿔 읽고, 표지가 아니면 멈춘다
        with open(target, encoding="utf-8", errors="replace") as f:
            first = f.readline().rstrip("\r\n")
        if first != MARK:
            users.append(target)
    if os.path.exists(settings_target) and not _is_ours_settings(settings_target, settings):
        users.append(settings_target)
    users += skills_install.conflicts(framework, project, SKILLS_REL)  # G1: 같은 이름의 사용자 스킬도 덮지 않는다
    style_target = os.path.join(project, ".claude", "output-styles", STYLE_NAME + ".md")
    if os.path.exists(style_target):
        with open(style_target, encoding="utf-8", errors="replace") as f:
            if STYLE_MARK not in f.read():
                users.append(style_target)
    for p in users:  # 하나라도 사용자 파일이면 아무것도 쓰지 않는다: 반쯤 설치된 상태를 남기지 않게
        print(f"{p} 이(가) 이미 있고 프레임워크가 만든 파일이 아니어서 덮어쓰지 않았습니다. "
              "그 파일의 내용을 다른 곳에 옮겨 두거나 이름을 바꾼 뒤 설치 명령을 다시 실행해 주십시오.", file=sys.stderr)
    if users:
        return 1
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(MARK + "\n" + source)
    os.makedirs(os.path.dirname(settings_target), exist_ok=True)
    existing = {}
    if os.path.exists(settings_target):  # 우리 것으로 본 파일이므로 읽을 수 있다 · 사용자가 적은 permissions 값은 지우지 않고 합친다
        with open(settings_target, encoding="utf-8", errors="replace") as f:
            existing = json.load(f).get("permissions", {})
    settings["permissions"] = _permission_module(framework).merge(existing, project)
    with open(settings_target, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(settings, ensure_ascii=False, indent=2) + "\n")
    made = skills_install.write(framework, project, SKILLS_REL)
    os.makedirs(os.path.dirname(style_target), exist_ok=True)
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_style.md"), style_target)
    _ignore_framework(project)
    _init_flow(project)  # 단계.json 을 만들기 전에 새 설치인지 본다
    _init_stage(project)
    print(f"만듦: {target}\n만듦: {settings_target}" + (f"\n만듦: 스킬 {len(made)}개({SKILLS_REL})" if made else ""))
    print(_permission_module(framework).known_gaps_notice())  # F09 REQ-H07-269: 막지 못하는 길 · 권한 제한을 못 맞추는 도구의 약점을 설치할 때 사실대로 보인다
    return 0


# 프레임워크가 일하는 동안 훅 · 도구가 저절로 덧붙이거나 새로 쓰는 로그 · 표지 · 카운터(쓰는 곳 = core/ 의 delegation_limits(limit_guard) · unblock_log(unblock)
# 시험실행기록 · 실행기록(progress) · 네연속(decision_gate) · 답길이 · 앞지도(answer_shape) · 답검사(answer_audit) · 판정기록(ai_judge) · 첫답대기(session_start) · pause(change_request)) + 작업 증거 폴더 증거/.
# 기준 파일 · 장부 · 사용자가 승인한 기록 · 근거 기록(말씀기록 · 승인기록 · 단계동의 · 결정기록 · 사용자써봄 · 시험실패기록 · versions · change_log 등)은 git 이 추적해야 해서 넣지 않는다.
# shortcut: 목록을 손으로 적어 둠 — core 에 새 로그가 생겨도 자동으로 따라오지 않는다, 기록 파일이 늘 때(core/versions.py RECORD_FILES 를 고칠 때) 함께 고친다
GITIGNORE_ENTRIES = ("framework/", "사실장부.jsonl", "오류기록.jsonl", "delegation_limits.json", "unblock_log.jsonl", "시험실행기록.jsonl", "실행기록.jsonl", "네연속.json", "답길이.jsonl",
                     "판정기록.jsonl", "앞지도.json", "답검사.jsonl", "비용알림기록.json", "첫답대기.json", "첫답검사기록.json", "pause.json", "단계.json", "단계기록.jsonl", "되풀이기록.json", "시도기록.jsonl", "단계확인.json", "스킬호출.json", "세션작업단위.json", "증거/")  # 세션작업단위.json = F17 work_gate 가 대화마다 쓴 작업 단위 표시


def _init_flow(project):
    """G4 REQ-H08-48: 새 설치(단계.json 이 아직 없음)는 늘 3회차 규칙을 켠다 — 흐름켬.json 표시를 남긴다(work_plan.flow_on 이 읽음).
    이 규칙이 생기기 전에 설치해 단계.json 은 있는데 구현 차례 · 단계동의 · 흐름켬 어느 것도 없는 옛 프로젝트는 켜지 않고(호환) 옛꼴프로젝트.json 표시를 남겨 보고가 알리게 한다."""
    flow = os.path.join(project, "흐름켬.json")
    old = os.path.join(project, "옛꼴프로젝트.json")
    has_state = os.path.exists(os.path.join(project, "단계.json"))
    on = any(os.path.exists(os.path.join(project, n)) for n in ("흐름켬.json", "구현차례.json", "단계동의.json"))
    if on or (has_state and os.path.exists(old)):
        return
    target, text = (old, {"흐름": "꺼짐", "까닭": "3회차 규칙이 생기기 전에 설치한 프로젝트라 호환을 위해 켜지 않았습니다. 켜려면 이 파일을 지우고 흐름켬.json 을 만드는 일을 사용자께 맡깁니다."}) if has_state else (flow, {"흐름": "켬", "작업 계획 검사": "요구별", "명세 경계 검사": "경계줄"})
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        json.dump(text, f, ensure_ascii=False)
        f.write("\n")


def _init_stage(project):
    """단계.json 이 없을 때만 {"단계": "구상"} 으로 만든다(T2-S01 · 다시 설치해도 있던 단계를 그대로 둔다)."""
    path = os.path.join(project, "단계.json")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"단계": "구상"}, f, ensure_ascii=False)
            f.write("\n")


def _ignore_framework(project):
    """프로젝트 맨 위 .gitignore 에 framework/ · 로그류 기록 파일 · 증거/ 줄을 더한다(T1-C9 A13). 파일이 없으면 만들고, 같은 뜻의 줄(앞 / 만 다른 줄 포함)이 이미 있으면 그 줄은 더하지 않으며,
    다른 줄은 건드리지 않는다. 글자는 바이트 그대로 옮긴다(모르는 글자를 바꿔 쓰지 않게)."""
    path = os.path.join(project, ".gitignore")
    text = ""
    if os.path.exists(path):
        with open(path, "rb") as f:
            text = f.read().decode("utf-8", errors="surrogateescape")
    have = {line.strip() for line in text.splitlines()}
    missing = [e for e in GITIGNORE_ENTRIES if e not in have and "/" + e not in have]
    if not missing:
        return
    sep = "" if text == "" or text.endswith("\n") else "\n"
    with open(path, "wb") as f:
        f.write((text + sep + "".join(e + "\n" for e in missing)).encode("utf-8", errors="surrogateescape"))
