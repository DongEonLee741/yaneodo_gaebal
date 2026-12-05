"""G1 — 단계 규칙은 지시 파일이 아니라 프레임워크 내부 스킬에 있다. 그 스킬을 불렀는지 훅이 보고, 안 불렀으면 알리고 막는다.

원본 = core/skills/<이름>/SKILL.md (설치하면 도구마다 스킬 폴더로 복사 · adapters/skills_install.py). 이 파일은 「어느 단계·일에 어느 스킬이 필요한가」와 「불렀는지」를 안다.
- 불렀는지: 실행 전 훅이 Skill 호출의 skill 값(또는 스킬 파일 읽기)을 스킬호출.json 에 적는다(세션 · 호출한 주체별 · 하위 에이전트는 자기 몫). 실험 = 제작 기록.
- 알림: 말씀 훅 · 세션 시작 훅이 notice() 한 줄을 낸다(아직 안 부른 것만 · 다 불렀으면 빈 글).
- 막기: 그 단계의 산출물 파일 · 코드를 파일 도구로 쓰거나 배포 명령 · 검증 단계의 확인 명령(verify · all-done · user-trial · stage.py next) · stage.py small · back 을 부르기 전에 스킬을 안 불렀으면 막는다(decide_file · decide_shell · G6a 중-6). 스킬 도구는 어느 단계에서도 막지 않는다 → 안내대로 부르면 풀린다.
- 압축 뒤: 세션 시작 훅(source compact)이 reset() 으로 기록을 비운다 → 다시 부르게 한다.
스킬이 설치되지 않은 프로젝트(.claude/skills 에 없음)와 단계.json 이 없는 프로젝트에서는 이 막기가 꺼져 있다(막다른 길을 만들지 않으려고).
shortcut: 파일 도구 · 배포 명령만 본다 — 명령 창으로 코드를 쓰는 길과 스킬 내용을 실제로 따랐는지는 못 본다(limits.md), 한계를 줄일 때 명령 쓰기 판정을 단계 막기와 함께 넓힌다.
시험 = adapters/claude-code/test_final_g1.py.
"""
import datetime
import json
import os
import re

STATE_FILE = "스킬호출.json"
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SKILLS_DIR = os.path.join(".claude", "skills")  # Claude Code 의 스킬 폴더(훅이 있는 도구는 이것뿐)

SKILL_NAMES = ("fw-idea", "fw-idea-talk", "fw-idea-risk", "fw-human-spec", "fw-machine-spec", "fw-design", "fw-work-plan", "fw-work-rounds",
               "fw-develop", "fw-develop-code", "fw-repo", "fw-verify", "fw-verify-tests", "fw-bugfix", "fw-change", "fw-deploy")
STAGE_SKILLS = {"구상": ("fw-idea", "fw-idea-talk", "fw-idea-risk"), "사람용 명세": ("fw-human-spec",), "기계용 명세": ("fw-machine-spec",), "설계 계획": ("fw-design",),
                "작업 계획": ("fw-work-plan", "fw-work-rounds"), "개발": ("fw-develop", "fw-develop-code", "fw-repo"), "검증": ("fw-verify", "fw-verify-tests"),
                "배포와 운영": ("fw-deploy",)}
CODE_SKILLS = ("fw-develop", "fw-develop-code")  # 개발 · 검증 · 배포와 운영 단계에서 코드 파일을 쓸 때
CODE_STAGES = ("개발", "검증", "배포와 운영")
RECORD_EXTS = (".md", ".csv", ".json", ".jsonl", ".txt")  # 프로젝트 맨 위의 이런 파일은 기록이지 코드가 아니다(shortcut: package.json 같은 설정도 기록으로 셈, 고칠 때 = 설정 파일 쓰기에 코드 단계 스킬을 요구해야 한다고 정해질 때)
DEPLOY_CALL = re.compile(r"versions\.py\s+(?:deployed|restore)\b")
MAIN = "메인"


def is_ours(name):
    return isinstance(name, str) and name.strip().lstrip("/") in SKILL_NAMES


def skill_from_call(tool, tool_input):
    """도구 호출이 프레임워크 스킬을 불러 온 것인가 → 스킬 이름 또는 None. Skill 도구의 skill 값, 또는 스킬 파일(…/skills/<이름>/SKILL.md)을 읽기 도구로 읽은 것."""
    if not isinstance(tool_input, dict):
        return None
    if tool == "Skill":
        name = str(tool_input.get("skill") or "").strip().lstrip("/")
        return name if name in SKILL_NAMES else None
    if tool == "Read":
        if tool_input.get("offset") or tool_input.get("limit"):
            return None  # G6a 하-3: 몇 줄만 읽은 것은 스킬 본문을 읽은 것이 아니다(통째로 읽을 때만 부른 것으로 친다)
        m = re.search(r"[/\\]skills[/\\]([a-z0-9-]+)[/\\]SKILL\.md$", str(tool_input.get("file_path") or ""))
        return m.group(1) if m and m.group(1) in SKILL_NAMES else None
    return None


def _state(project):
    try:
        with open(os.path.join(project, STATE_FILE), encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("skill_gate:_state", _err, project)
        return {}  # 부른 기록을 못 읽으면 스킬을 부른 적이 없는 것으로 본다(더 막는 쪽 · 스킬을 다시 부르면 풀린다)


def record(project, session, who, name):
    """스킬을 불렀다고 적는다. 다른 세션의 기록이면 비우고 새로 시작한다. 못 써도 일은 막지 않는다."""
    session = str(session or "")
    state = _state(project)
    if state.get("세션") != session or not isinstance(state.get("호출"), dict):
        state = {"세션": session, "호출": {}}
    state["호출"].setdefault(who or MAIN, {})[name] = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        with open(os.path.join(project, STATE_FILE), "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(state, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("skill_gate:record", _err, project)
        pass  # 부른 기록을 못 쓰면 다음 관문에서 스킬을 다시 부르라고 한다(더 막는 쪽)


def reset(project):
    """압축 뒤: 부른 기록을 비워 스킬을 다시 부르게 한다."""
    try:
        os.remove(os.path.join(project, STATE_FILE))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("skill_gate:reset", _err, project)
        pass  # 부른 기록이 이미 없거나 지우지 못하면 그대로 둔다 · 남은 기록이 있으면 스킬을 다시 부르지 않아도 되는 쪽이라 압축 뒤 한 번 더 부르게 하는 효과만 줄어든다


def called(project, session, who, name):
    state = _state(project)
    if state.get("세션") != str(session or "") or not isinstance(state.get("호출"), dict):
        return False
    return name in (state["호출"].get(who or MAIN) or {})


def installed(project, name):
    return os.path.isfile(os.path.join(project, SKILLS_DIR, name, "SKILL.md"))


def _stage(project):
    """단계.json 이 있는 프로젝트의 지금 단계 · 없으면 None(막기가 꺼진 프로젝트)."""
    from stage_guard import STATE_FILE as STAGE_STATE, current
    return current(project) if os.path.exists(os.path.join(project, STAGE_STATE)) else None


def _event_skills(project):
    """지금 열린 일에서 필요한 스킬: 버그가 열렸거나 신고가 기다리면 fw-bugfix · 변경 요청으로 멈춰 있으면 fw-change."""
    out = []
    try:
        import bug_fix
        if bug_fix.current(project) or bug_fix.report_pending(project):
            out.append("fw-bugfix")
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass  # 버그 절차 기록이 읽히지 않으면 fw-bugfix 만 요구 목록에서 빠진다 · 나머지 단계 스킬 요구는 그대로다
    try:
        if os.path.exists(os.path.join(project, "pause.json")):
            out.append("fw-change")
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass  # pause.json 존재 확인이 실패하면 fw-change 만 요구 목록에서 빠진다 · 나머지 단계 스킬 요구는 그대로다
    return out


def needed_now(project):
    """알림에 쓸 지금 필요한 스킬: (단계 스킬, 일 스킬) · 설치된 것만."""
    stage = _stage(project)
    if stage is None:
        return [], []
    return [n for n in STAGE_SKILLS[stage] if installed(project, n)], [n for n in _event_skills(project) if installed(project, n)]


def notice(project, session, who=MAIN):
    """말씀 훅 · 세션 시작 훅이 AI 에게 넣는 한 줄: 아직 안 부른 스킬만 · 다 불렀거나 막기가 꺼진 프로젝트면 빈 글."""
    stage_names, event_names = needed_now(project)
    stage_missing = [n for n in stage_names if not called(project, session, who, n)]
    event_missing = [n for n in event_names if not called(project, session, who, n)]
    if not stage_missing and not event_missing:
        return ""
    parts = []
    if stage_missing:
        parts.append(f"이 단계의 스킬: {' · '.join(stage_missing)}")
    if event_missing:
        parts.append(f"지금 일의 스킬: {' · '.join(event_missing)}")
    return (" · ".join(parts) + " · 아직 부르지 않았으면 먼저 부르십시오(스킬 도구에 이름을 그대로 적습니다 · 압축 뒤에는 다시 부릅니다). "
            "부르지 않은 채 이 단계의 파일이나 코드를 쓰면 막힙니다.")


def _blocked(what, why, names, project):
    paths = " · ".join(os.path.join(SKILLS_DIR, n, "SKILL.md").replace("\\", "/") for n in names)
    return ("deny", "이 일만 멈췄습니다. 읽는 일과 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what} 아직 바뀐 것은 없습니다.\n"
            f"까닭: {why} 그 단계에서 지킬 규칙이 스킬({' · '.join(names)})에 들어 있는데 이 대화에서 아직 부르지 않았습니다. 대화가 압축된 뒤에는 다시 불러야 합니다.\n"
            "사용자가 하실 일: 하실 일이 없습니다.\n"
            f"AI 가 할 일: 스킬 도구로 {' · '.join(names)} 를 이름 그대로 부른 뒤 같은 일을 다시 합니다. 스킬 도구가 없으면 {paths} 를 파일 읽기 도구로 읽으면 같습니다.")


def _required_for_file(project, rel, stage):
    """쓰려는 파일(프로젝트 안 상대 경로)에 필요한 스킬 이름들과 까닭 → (이름들, 까닭) · 필요 없으면 ([], "")."""
    from stage_guard import ALWAYS_FILES, STAGE_FILES
    base, root_level = os.path.basename(rel), os.sep not in rel.replace("/", os.sep)
    out, why = [], ""
    if root_level and base == "변경분석.md":
        if os.path.exists(os.path.join(project, "pause.json")):
            return ["fw-change"], "변경 요청으로 멈춘 뒤 변경분석.md 를 쓰는 일이라"
        return [], ""
    if root_level and base in ALWAYS_FILES:
        return [], ""
    if root_level and base in STAGE_FILES.get(stage, ()):
        return list(STAGE_SKILLS[stage]), f"{stage} 단계의 산출물({base})을 쓰는 일이라"
    if root_level and base == "사용자확인안내.md":
        return ["fw-verify"], "회차 끝의 사용자 확인 안내를 쓰는 일이라"
    if stage in CODE_STAGES and (not root_level or not base.lower().endswith(RECORD_EXTS)):
        out, why = list(CODE_SKILLS), "코드를 쓰는 일이라"
        if _event_skills(project) and "fw-bugfix" in _event_skills(project):
            out.append("fw-bugfix")
            why = "버그를 고치며 코드를 쓰는 일이라"
    return out, why


def decide_file(tool, tool_input, project, framework, cwd, session, who=MAIN):
    """파일 도구 쓰기 앞의 판정 → (결정, 글). 막기가 꺼진 프로젝트 · 프로젝트 밖 파일 · 필요한 스킬을 이미 부른 경우는 지나간다."""
    if tool not in FILE_TOOLS or not isinstance(tool_input, dict):
        return "allow", ""
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    stage = _stage(project)
    if stage is None or not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    from stage_guard import _resolve
    full = _resolve(cwd if isinstance(cwd, str) and cwd else project, shown)
    root = os.path.normcase(os.path.realpath(project))
    if not full.startswith(root + os.sep):
        return "allow", ""
    rel = os.path.relpath(full, root)
    if rel.replace("\\", "/").split("/")[0] in (os.path.basename(framework), ".git", ".claude", "증거"):
        return "allow", ""  # 프레임워크 폴더 · 설정 · 증거는 다른 막기가 맡는다
    names, why = _required_for_file(project, rel, stage)
    names = [n for n in names if installed(project, n)]
    missing = [n for n in names if not called(project, session, who, n)]
    if not missing:
        return "allow", ""
    return _blocked(f"지금 단계: {stage}. 파일({rel.replace(os.sep, '/')})을 쓰거나 고치려 했습니다.", f"{why} 스킬 없이 쓰면 그 단계의 규칙을 놓치기 쉽습니다.", missing, project)


# G6a 중-6: 파일을 거의 쓰지 않는 일도 스킬이 필요한 순간이다 — 검증 단계의 확인 명령(verify · all-done · user-trial · stage.py next)과 작은 수정 · 앞 단계로 돌아가기(stage.py small · back)
# shortcut: 명령 글에서 `python … progress.py|stage.py <낱말>` 꼴만 읽는다(별칭 · 스크립트 속 부르기 · 인수 순서가 다른 꼴은 못 봄), 고칠 때 = 그런 길로 스킬 없이 지나간 일이 실제로 나올 때
FRAMEWORK_CALL = r"(?:^|[\s;&|(])python3?(?:\.exe)?\s+(?:-\S+\s+)*\S*"
VERIFY_CALL = re.compile(FRAMEWORK_CALL + r"(?:progress\.py\s+(?:verify|all-done|user-trial)|stage\.py\s+next)\b")
CHANGE_CALL = re.compile(FRAMEWORK_CALL + r"stage\.py\s+(?:small|back)\b")


def decide_shell(command, project, session, who=MAIN):
    """배포 · 되돌리기 기록 명령(versions.py deployed · restore) · 검증 단계의 확인 명령 · stage.py small · back 앞의 판정."""
    stage = _stage(project)
    if stage is None or not isinstance(command, str):
        return "allow", ""
    if DEPLOY_CALL.search(command):
        names, what, why = ["fw-deploy"], "배포 또는 되돌리기 기록 명령을 부르려 했습니다.", "실제 서비스에 올리거나 되돌리는 일이라"
    elif stage == "검증" and VERIFY_CALL.search(command):
        names, what, why = list(STAGE_SKILLS["검증"]), "검증 단계의 확인 명령(검증 결과 · 다 됐다 점검 · 사용자 체험 기록 · 단계 넘기기)을 부르려 했습니다.", "검증 결과를 남기고 단계를 넘기는 일이라"
    elif CHANGE_CALL.search(command):
        names, what, why = ["fw-change"], "작은 수정이나 앞 단계로 돌아가기 명령을 부르려 했습니다.", "이미 확인받은 단계를 다시 여는 일이라"
    else:
        return "allow", ""
    names = [n for n in names if installed(project, n)]
    missing = [n for n in names if not called(project, session, who, n)]
    if not missing:
        return "allow", ""
    return _blocked(what, why, missing, project)
