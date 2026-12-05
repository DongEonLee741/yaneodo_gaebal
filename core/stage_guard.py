"""T2-S02 REQ-H07-165 · 167 · 168 · 175 · 184 · 186 · 191 — 지금 단계에서 할 수 없는 일을 도구를 부르는 순간 막는다(개발 전 다섯 단계).

부르는 곳 = adapters/claude-code/hook.py 의 judge(도구 호출마다 · 가볍게 유지: 표준 라이브러리만, 무거운 모듈은 필요할 때 안에서 불러온다) · core/repo_guard.py(개발 전인지 봄) · core/stage.py(단계 이름과 기록 읽기).
단계 여덟(차례 고정)과 단계.json 읽기를 여기에 둔다. 단계.json 이 없거나 깨졌거나 모르는 이름이면 「구상」으로 본다(막는 쪽).
개발 전(구상 ~ 작업 계획)의 규칙:
- 파일 도구: 프로젝트 폴더 바로 아래의 그 단계 파일만 쓴다(결정기록.md · 변경분석.md · unblock.json 은 모든 단계). 프로젝트 밖 경로는 이 판정이 보지 않는다.
- mcp__ 도구와 Skill: 막는다(파일을 쓰는 다른 길).
- 명령: 읽기만 하는 명령(read_only = hook.py 의 passes_while_paused)이거나, 명령 전체가 그 단계에 허락된 프레임워크 부르기 하나일 때만 지나간다. 따옴표 밖에 셸 기호가 있으면 막는다.
- 그 밖의 도구(위임 · 질문 · 읽기 도구)는 지나간다. project.json 의 보안 수준 · 프로그램 규모는 읽지 않는다(낮아지지 않음).
시험 = adapters/claude-code/test_round2_s02.py.
"""
import json
import os
import re

STAGES = ("구상", "사람용 명세", "기계용 명세", "설계 계획", "작업 계획", "개발", "검증", "배포와 운영")
AUTO_STAGES = ("사람용 명세", "기계용 명세", "설계 계획", "작업 계획", "개발")  # 열쇠 바꾸기(2026-11-25 · 제작 기록 8-2) · 멈춤 기준(2026-11-26 · 사람용 명세도): 이 단계를 떠날 때는 결과가 갖춰지면 사용자 말씀 없이 AI 가 옮기고 알린다(구상 · 검증을 떠날 때는 말씀 그대로)
STATE_FILE = "단계.json"
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


LATE_STAGES = ("검증", "배포와 운영")  # T2-S04: 개발 뒤에도 이 두 단계는 파일 도구 쓰기를 제한한다(설계안 4절 · 시험 = test_round2_s04.py)
ALWAYS_FILES = ("결정기록.md", "변경분석.md", "unblock.json", "위험짚기.md")  # 4회차 F2a: 위험짚기.md = 구상 때 쓰고, 규모나 쓰임이 바뀌면 어느 단계에서든 다시 짚어 고친다(T4-B111 REQ-S3-03)
STAGE_FILES = {"구상": ("구상기록.md", "구상요약.md", "구상답기록.md", "구상답.md"), "사람용 명세": ("사람용명세.md", "구현차례.json", "구상기록.md", "구상답기록.md", "구상답.md"), "기계용 명세": ("기계용명세.json", "구상기록.md"),
               "설계 계획": ("설계계획.md", "project.json", "구상기록.md"), "작업 계획": ("작업배정.csv", "작업단위설명.csv", "구현차례.json", "요구압축.json", "project.json", "구상기록.md")}  # 구상기록.md = 첫 승인 전 어느 단계에서든 기능 말씀을 적는 곳(리뷰 1 상-6 · REQ-H09-28 · 29: 말씀 훅이 「구상 기록에 적으십시오」라고 하므로 그 쓰기를 막으면 안 된다)
CHECKS = {"record", "summary", "spec", "first", "resume", "answer", "cases", "note", "scope", "risks", "preview"}  # H1: 구상 요약 동의 전에 확인 글을 내는 읽기 명령
# 스크립트 이름 → 부르는 낱말(두 낱말 꼴은 「approve 기계용명세」). 모든 단계에서 stage.py status · next 는 지나간다
ANY_STAGE = {"stage.py": {"status", "next", "skip", "small", "small-cancel", "back"},
             "spec_pipeline.py": {"amend", "cross-check", "carry", "confirm-notes"},  # G6c: 승인한 문서의 작은 고침과 그 뒤 「바뀐 줄만」 다시 대조는 승인 뒤 어느 단계에서든 부른다(말씀 · 승인 대조는 도구가 한다)
             "trust.py": {"suggest", "count", "tighten up", "tighten down", "confirm-numbers", "judge-allow"},  # T17: 다시 받기 허락(사용자 말씀을 남김)
             "expansion.py": {"propose", "decide", "status", "notes"},
             "idea_check.py": {"recheck"},
             "topic_list.py": {"add", "answer", "show"},  # F12: 세부 논제 목록 기록은 구상 때 쓰지만 사람용 명세 단계에서 생긴 질문 · 고침에도 쓴다(기록만 하는 도구 · 사용자께 새 질문을 만들지 않음)
             "user_amend.py": {"edit", "decided", "to-talk", "list"},  # F28: 사용자가 말씀으로 고치는 명령은 어느 단계에서든 부른다(승인된 문서는 도구가 스스로 거절함)
             "boundary.py": {"add", "list", "release", "reset"},
             "req_trace.py": {"review", "check", "show"},  # 회차 끝 리뷰 1 상-2: 앞 단계로 돌아가면 그 단계의 next 가 추적표 검토를 시키므로 어느 단계에서든 부를 수 있어야 한다(쓰는 곳은 추적기록.jsonl 뿐)
             "cost_guard.py": {"propose", "approve", "unlisted", "report"},  # 중-4: 유료 서비스는 설계 계획에서 정하므로 목록 제안 · 승인 · 보고가 그 자리에서 되어야 한다(각자 말씀 대조가 있음)
             "untrusted.py": {"clear", "status"},  # 중-4: 바깥 글을 읽은 뒤 사용자가 풀라고 하면 개발 전 단계에서도 풀린다(말씀 대조가 있음)
             "change_request.py": {"analyze", "confirm-notes", "sync-skip"},  # F24: 변경 요청 분석을 쓰고 보이는 길 · 함께 갱신 까닭은 어느 단계에서든
             "rule_change.py": {"start", "run-ok", "compare", "apply", "adopt", "cancel", "status"},  # 5회차 G5 TR-B069: 규칙을 바꾸는 일은 프레임워크 자신의 일이라 프로젝트가 어느 단계에 있든 부를 수 있다(사용자 말씀 대조가 있음)
             "structure_check.py": {"check", "told", "status"},  # 5회차 G5 TR-B070: 구조 점검 알림은 어느 단계에서든 받고 알렸다고 적을 수 있다(쓰는 곳은 구조점검기록.jsonl 뿐)
             "progress.py": {"run-log"},  # TR-B069 REQ-H07-97: 규칙 바꾸기의 나아짐 대조(rule_change compare)가 시키는 실행 기록 남기기 — 받은 파일 내용을 실행 기록에 적을 뿐 프로그램 코드를 돌리지 않으므로 단계와 무관하게 지나간다(시험 · 작업 기록 낱말은 여전히 막음)
             "bug_fix.py": {"status", "drop"}}  # 상-1: 열린 버그를 버리는 길(사용자 말씀 대조가 있음)이 앞 단계로 돌아간 뒤에도 막히지 않게  # 4회차 F2b T4-B013: 사용자가 말로 정한 경계를 규칙으로 옮기는 부르기는 어느 단계에서든 지나간다  # 4회차 F2a T4-B111: 규모나 쓰임이 바뀌었는지 구상 때 조건과 견주는 부르기는 어느 단계에서든 지나간다  # 3회차 E5 T3-B016: 늘림 기록 명령은 논의 단계 어디서든 지나간다  # 리뷰 1 중-9: 막는 정도를 보고 올리고 내리는 부르기는 어느 단계에서든 지나간다(구상 단계에서 내려 달라는 말씀이 막다른 길이 되지 않게)  # skip = T2-S03 REQ-H07-170: 사용자가 건너뛰라고 말한 때만 stage.py 가 받는다(말씀 대조 · 까닭)
STAGE_CALLS = {
    "구상": {"idea_check.py": CHECKS | {"advance"}},
    "사람용 명세": {"idea_check.py": CHECKS, "spec_pipeline.py": {"round-plan"}},  # 3회차 E3 T3-B076: 구현 차례는 사람용 명세 논의의 마지막 차례에서 사용자와 정한다(REQ-H07-150)
    "기계용 명세": {"spec_pipeline.py": {"split", "check", "trace", "approve 기계용명세", "cross-check", "drop-constraint", "pick", "conflict"}, "idea_check.py": {"scope"}},  # 회차 끝 리뷰 1 중-4: 어긋남은 기계용 명세 · 설계 계획 단계에서 생기므로 conflict 를 그 단계에서 부를 수 있어야 하고, 승인 범위 표 검사(scope)는 기계용 명세 단계의 거절 글이 부르라고 한다
    "설계 계획": {"spec_pipeline.py": {"trace", "design-check", "approve 설계계획", "tech-decide", "tech-approve", "conflict"}},  # 고치기 2회째 상-1: 프로그램 글이 부르라고 하는 design-check · verify-plan-edit 도 그 단계의 허용 목록에 둔다(안내와 허용 목록을 맞추는 시험 = test_round2_review2.py)
    "작업 계획": {"spec_pipeline.py": {"checklist", "verify-plan", "verify-plan-edit", "ready", "trace", "conflict", "approve 작업계획", "tech-decide", "tech-approve", "unit-report", "plan-report", "round-plan", "compress", "budget", "defer"}},  # 3회차 E3 T3-B055: 작업 계획 글이 부르라는 두 보고
}
# 회차 끝 리뷰 2 상-1: 회차 끝 리뷰 1 상-3 이 열었던 「조각/ 폴더 쓰기와 그 안의 스크립트 실행」은 되돌렸다 — 조각 스크립트 하나가 프로그램 코드 · 단계.json · 말씀기록.jsonl 을 쓸 수 있어 단계 관문 전체가 꺼진다.
# 확실하지 않은 장치는 설계 계획에 「작은 조각: 개발 첫 작업에서 확인」으로 적고 개발의 첫 작업이 확인한다(core/tech_decision.py).
FRAMEWORK_CALL = re.compile(r"""^\s*(?:python3?|py)(?:\.exe)?\s+(?:-I\s+)?("[^"]*"|'[^']*'|\S+)(?:\s+(.*))?$""", re.IGNORECASE | re.S)
CD_THEN = re.compile(r"""^\s*cd\s+(?:"([^"$`]+)"|'([^']+)'|([^\s;&|$`"'<>()]+))\s*&&\s*(\S.*)$""", re.S)
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
SHELL_MARKS = set(";&|<>`$()\n\r")
# 고치기 2회째 상-1: ready 가 「git init -b main」(처음이면 git config user.name · user.email)을 부르라고 안내하는 작업 계획 단계에서 그 명령이 막히면 사용자도 AI 도 풀 수 없다(순환).
# 아무것도 지우거나 덮지 않는 저장소 만들기와 이름 · 메일 두 설정만 이 단계에서 지나간다(다른 git · 다른 설정 키 · 덧붙인 명령은 그대로 막음).
SETUP_STAGES = ("작업 계획",)
SETUP_GIT = (re.compile(r"""^\s*git\s+init(?:\s+-q)?(?:\s+(?:-b\s+[\w./-]+|--initial-branch=[\w./-]+))?(?:\s+-q)?\s*$"""),
             re.compile(r"""^\s*git\s+config\s+(?:--local\s+)?user\.(?:name|email)\s+(?:"[^"$`\\]*"|'[^']*'|[^\s;&|<>`$()"'\\]+)\s*$"""))
# 고치기 2회째 상-2: 프레임워크 부르기 끝에 붙은 읽기만 하는 꼬리(`2>&1` · `; echo "exit=$?"`)는 지나간다(치환 · 백틱 · 다른 이음은 그대로 막음)
ECHO_ARG = r"""(?:"[^"$`\\]*(?:\$\?[^"$`\\]*)*"|'[^']*'|[^\s;&|<>`$()"'\\]+)"""
READ_TAIL = re.compile(r"^(?P<head>.*?)(?P<tail>(?:\s*;\s*echo(?:\s+" + ECHO_ARG + r")*)+)\s*$", re.S)
STDERR_JOIN = re.compile(r"\s2>&1(?=\s|$)")


def current(project):
    """단계.json 의 단계 이름 · 없거나 깨졌거나 모르는 값이면 「구상」(막는 쪽)."""
    try:
        with open(os.path.join(project, STATE_FILE), encoding="utf-8") as f:
            name = json.load(f)["단계"]
    except (OSError, ValueError, KeyError, TypeError) as _err:  # 단계 기록을 못 읽으면 맨 앞 단계(가장 엄격)로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage_guard:current", _err, project)
        return STAGES[0]
    return name if isinstance(name, str) and name in STAGES else STAGES[0]


def before_development(project):
    """지금 단계가 개발 전(구상 ~ 작업 계획)인가."""
    return STAGES.index(current(project)) < STAGES.index("개발")


STAGE_WORK = {  # T2-S05 REQ-H07-182: 말씀마다 AI 에게 넣는 「이 단계에서 할 일」(단계 표 = 설계안 4절)
    "구상": "구상기록.md 와 구상요약.md 를 쓰고 사용자께 확인받습니다",
    "사람용 명세": "사람용명세.md 를 쓰고 사용자께 보여 확인받습니다",
    "기계용 명세": "사람용 명세를 기계용 명세(기계용명세.json)로 나누고, 내용 점검을 통과시켜 확정한 뒤 사용자께 알립니다(승인을 여쭙지 않습니다 · spec_pipeline.py approve 기계용명세)",
    "설계 계획": "설계계획.md 를 쓰고, 내용 점검을 통과시켜 확정한 뒤 사용자께 알립니다(승인을 여쭙지 않습니다 · spec_pipeline.py approve 설계계획)",
    "작업 계획": "작업 계획(작업장부 · 검증 계획)을 만들어 내용 점검으로 확정하고(승인을 여쭙지 않습니다 · spec_pipeline.py approve 작업계획) 개발 준비를 합니다",
    "개발": "작업을 하나씩 만들고 시험을 통과시킵니다(작업 단위가 끝나면 사용자께 써 보시게 하기 전에 AI 가 먼저 사용성 테스트를 합니다 · progress.py usability-run · 방법은 fw-verify-tests 스킬)",
    "검증": "요구마다 검증 결과와 증거를 남기고 사용자가 써 본 기록을 받습니다(코드 고치기는 됩니다)",
    "배포와 운영": "배포는 사용자 허락을 받고, 고칠 것은 작은 수정(stage.py small)이나 앞 단계로 돌아가기(stage.py back)로 합니다",
}
# T2-S05 REQ-H07-185: 단계를 막지 못하는 길을 사용자께 알리는 쉬운 말 묶음(코드 낱말 없이). 설치 때(install.py) · 세션 시작 때(session_start.py) · limits.md 앞쪽에 같은 글을 쓴다.
GAPS_NOTICE = (
    "단계를 지키는 일에서 막지 못하는 길이 있습니다.",
    "- 개발 단계 앞에서는 AI 가 명령 창으로 파일을 만드는 길을 대부분 막지만, 개발 단계 뒤(개발 · 검증 · 배포와 운영)에는 명령 창으로 쓰는 일을 단계가 보지 않습니다.",
    "- 검증과 배포와 운영 단계의 쓰기 제한은 AI 가 편집 도구로 파일을 쓸 때만 걸립니다.",
    "- 단계를 옮기거나 건너뛰는 말씀이 정말 사용자 뜻인지는 말씀 기록에 있는지까지만 봅니다. 건너뛰기와 작은 수정이 알맞은 판단인지는 기계가 가리지 못하니 사용자가 직접 보셔야 합니다.",
    "- 막는 장치를 끈 설정이나 프로그램이 스스로 도는 일은 막지 못합니다.",
    "- Codex · Antigravity 에는 단계를 막는 장치가 아직 없습니다.",
)


def skipped_names(project):
    """단계기록.jsonl 의 건너뜀 칸에서 건너뛴 단계 이름을 차례대로(중복 없이) 모은다(깨진 줄은 건너뜀 · 리뷰 1 상-4: 보고 · 말씀 훅 · 세션 시작이 같이 쓴다)."""
    out = []
    try:
        with open(os.path.join(project, "단계기록.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    names = json.loads(line).get("건너뜀")
                except (ValueError, AttributeError) as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("stage_guard:skipped_names", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 건너뜀 기록은 없는 것으로 본다(건너뛰지 않은 것으로 보는 더 막는 쪽)
                if isinstance(names, list):
                    out += [s for s in names if s in STAGES and s not in out]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage_guard:skipped_names", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 건너뜀만 돌려준다(적게 보이는 더 막는 쪽)
    return sorted(out, key=STAGES.index)


def skipped_notice(project):
    """건너뛴 단계가 있으면 한 줄 글(없으면 빈 글): 확인받은 것으로 치지 않는다는 말까지."""
    names = skipped_names(project)
    return f"건너뛴 단계: {' · '.join(names)} (사용자 말씀으로 건너뛰었고, 확인받은 것으로 치지 않습니다)" if names else ""


def stage_line(project, framework):
    """말씀마다 AI 에게 넣는 한 줄: 지금 단계 · 이 단계에서 할 일 · 다음으로 옮기는 명령. 단계 기록 파일이 없으면 빈 글(설치가 만든다)."""
    if not os.path.exists(os.path.join(project, STATE_FILE)):
        return ""
    stage = current(project)
    call = f"python {os.path.basename(framework)}/core/stage.py"
    if stage == STAGES[-1]:
        move = f"다음 단계는 없습니다(수정은 {call} small · back)"
    elif stage in AUTO_STAGES:  # G7a(REQ-H07-210): 개발 → 검증은 결과가 갖춰지면 AI 가 말씀 없이 옮기고 알린다 · 열쇠 바꾸기: 사람용 명세 승인 뒤의 단계로 넓힘
        move = f"다음 단계로 옮기는 명령: {call} next ({stage} 단계의 결과가 갖춰지면 사용자 말씀 없이 AI 가 옮기고 사용자께 알립니다 · 빠진 것은 {call} status)"
    elif stage == "검증":  # G7a(REQ-H07-211): 올리기 허락 말씀이 넘어가기를 겸한다
        move = f"다음 단계로 옮기는 명령: {call} next --record <올리기 허락 말씀 원문> (사용자의 올리기 허락이 넘어가기를 겸합니다 · 빠진 것은 {call} status)"
    else:
        move = f"다음 단계로 옮기는 명령: {call} next --record <말씀 원문> (빠진 것은 {call} status)"
    skipped = skipped_notice(project)
    return f"지금 단계: {stage} · 이 단계에서 할 일: {STAGE_WORK[stage]} · {move}. 답의 큰 로드맵의 ▶ 는 이 단계와 같아야 합니다. 답의 지도에는 이 단계 이름을 그대로 씁니다(「확인」 같은 다른 말로 바꿔 쓰지 않습니다)." + (f" {skipped}." if skipped else "")  # 회차 끝 차례 줄은 막기 판정(이 파일)이 막는 정도를 모르게 prompt_hook.py 가 trust 로 덧붙인다(고치기 2회째 상-3)


def skipped_past(project, reached, skipped_name=None):
    """사용자가 건너뛰라고 말해서 reached 단계 이상에 와 있는가(T2-S03 REQ-H07-170 · 막는 관문이 알아봄).
    단계.json 이 reached 이상이고, 단계기록.jsonl 에 후 = reached 이상인 건너뜀 줄(skipped_name 이 있으면 그 단계를 건너뛴 줄)이 있으며, 그 줄의 말씀 번호 · 원문이 말씀기록.jsonl 과 같을 때만 참 — 두 기록 모두 AI 가 쓰지 못한다(protect_guard)."""
    if STAGES.index(current(project)) < STAGES.index(reached):
        return False
    try:
        from spoken_log import by_number  # 가볍게 유지: 필요할 때만 불러온다
        with open(os.path.join(project, "단계기록.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    after, n, said = row["후"], row["말씀"], row["기록"]
                except (ValueError, KeyError, TypeError) as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("stage_guard:skipped_past", _err, project)
                    continue  # 깨진 줄이나 칸이 모자란 줄 하나는 건너뛴다 · 그 줄의 건너뜀은 인정하지 않는다(더 막는 쪽)
                if not (isinstance(row.get("건너뜀"), list) and after in STAGES and STAGES.index(after) >= STAGES.index(reached)
                        and (skipped_name is None or skipped_name in row["건너뜀"])
                        and isinstance(n, int) and not isinstance(n, bool) and isinstance(said, str)):
                    continue
                heard = by_number(project, n)
                if heard and heard["text"].strip() == said.strip():
                    return True
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage_guard:skipped_past", _err, project)
        pass  # 단계 기록을 못 읽으면 건너뜀 인정이 없다 — False 로 이어져 개발 준비 관문을 그대로 요구한다(더 막는 쪽)
    return False


def skipped_into_development(project):
    """건너뛰라는 말씀으로 개발 단계 이상에 와 있는가(코드 쓰기 관문 · T2-S03)."""
    return skipped_past(project, "개발")


def _resolve(base, text):
    from protect_guard import _full  # 경로 풀기는 보호 검사와 같은 바꾸기(Git Bash 꼴 드라이브 · \\?\ 머리 · 끝의 점)를 쓴다
    return os.path.normcase(os.path.realpath(_full(base, text)))


def _blocked(stage, project, framework, what, why, alone=False):
    """막는 글: 무슨 일 → 까닭 → 사용자가 하실 일 → AI 가 할 일 차례(쉬운 말)."""
    own = " · ".join(ALWAYS_FILES + STAGE_FILES.get(stage, ()))
    mine = ("지금은 하실 일이 없습니다. 이 단계의 결과가 갖춰지면 AI 가 다음 단계로 옮기고 알립니다(승인을 여쭙지 않습니다)." if stage in AUTO_STAGES else  # 열쇠 바꾸기(2026-11-25): 사람용 명세 승인 뒤의 단계
            "이 단계의 결과가 갖춰지면 AI 가 결과를 보여 드리고 승인과 다음 단계로 넘어가기를 한 번에 여쭙습니다. 그때 승인 말씀 하나만 해 주십시오. 지금은 하실 일이 없습니다.")
    return ("deny", f"지금 단계에서 할 수 없는 일이라 이 일만 멈췄습니다. 읽는 일과 이 단계의 일은 그대로 하실 수 있습니다.\n"
            f"무슨 일: 지금 단계: {stage}. {what} 아직 바뀐 것은 없습니다.\n"
            f"까닭: {why} 프로그램의 코드는 개발 단계에서만 쓸 수 있고, 앞 단계의 확인을 지나야 개발 단계로 갑니다. 프로그램 규모가 작아도 보안 수준이 낮아도 단계는 줄지 않습니다.\n"
            f"사용자가 하실 일: {mine} 단계가 필요 없고 바로 만들자고 하시면 그렇게 말씀해 주십시오. 건너뛸 수 있습니다.\n"
            f"AI 가 할 일: python {os.path.basename(framework)}/core/stage.py status 로 다음 단계로 가는 데 빠진 것을 봅니다. 이 단계에서 쓸 수 있는 파일 = {own}. "
            + ("프레임워크 부르기는 명령 한 줄만 단독으로 다시 부르십시오(뒤에 `&&` · `|` · `>` · `$(...)` 를 붙이지 않습니다. 끝에 `; echo \"exit=$?\"` 같은 읽기만 하는 꼬리와 `2>&1` 은 지나갑니다). " if alone else "") +
            f"사용자가 이미 「단계를 건너뛰고 바로 하자」고 말씀하셨다면 규칙을 풀자고 여쭙지 말고 python {os.path.basename(framework)}/core/stage.py skip --to <갈 단계> --record \"<말씀 원문>\" --reason \"<까닭>\" 으로 건너뜁니다"
            "(건너뛰기 전에 사용자께 「<지금 단계부터 갈 단계 앞까지 건너뛰는 단계 이름 전부>를 건너뜁니다」 라고 한 줄로 알립니다 · 건너뛴 단계는 확인받은 것으로 적히지 않고, 비밀값 · 위험 명령 · 지우기 · 외부 전송 · 배포의 안전 확인은 그대로 걸립니다). 사용자가 하지 않은 말씀을 지어 적지 않습니다.")


def _file_verdict(tool_input, stage, project, framework, cwd):
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    base = cwd if isinstance(cwd, str) and cwd else project
    full = _resolve(base, shown)
    root = os.path.normcase(os.path.realpath(project))
    if not full.startswith(root + os.sep):
        return "allow", ""  # 프로젝트 밖(도구의 계획 · 메모리 파일 등)은 이 프로젝트의 단계와 상관없다
    import rule_change
    if rule_change.rule_rel(framework, full):
        return "allow", ""  # 5회차 G5: 프레임워크의 규칙 파일은 프로그램 코드가 아니라 단계와 상관없다 — 고칠 수 있는지는 core/protect_guard.py 가 나란히 비교 기록으로 정한다
    allowed ={os.path.normcase(n) for n in ALWAYS_FILES + STAGE_FILES.get(stage, ())}
    if os.path.dirname(full) == root and os.path.basename(full) in allowed:
        return "allow", ""
    name = os.path.relpath(full, root).replace(os.sep, "/")
    return _blocked(stage, project, framework, f"파일({name})을 쓰거나 고치려 했습니다.", "이 단계에서 쓸 파일이 아닙니다.")


def _call_ok(command, stage, framework, cwd, project):
    """명령 전체가 지금 단계에 허락된 프레임워크 부르기 하나인가(앞에 글자 그대로의 cd "<경로>" && 는 허용)."""
    base = cwd if isinstance(cwd, str) and cwd else project
    tail = READ_TAIL.match(command)
    if tail:
        command = tail.group("head")
    command = STDERR_JOIN.sub("", command)
    m = CD_THEN.match(command)
    if m:
        base = os.path.join(base, m.group(1) or m.group(2) or m.group(3))
        command = m.group(4)
    m = FRAMEWORK_CALL.match(command)
    if not m:
        return False
    outside = QUOTED.sub(lambda q: q.group(0) if q.group(0)[0] == '"' and any(c in q.group(0) for c in "$`") else "", command)
    if any(c in SHELL_MARKS for c in outside):
        return False
    script = _resolve(base, m.group(1).strip("'\""))
    if os.path.dirname(script) != os.path.normcase(os.path.realpath(os.path.join(framework, "core"))):
        return False
    allowed = set(ANY_STAGE.get(os.path.basename(script), ())) | set(STAGE_CALLS.get(stage, {}).get(os.path.basename(script), ()))  # G6c: 어느 단계에서든 지나가는 낱말과 그 단계의 낱말을 합친다(예전에는 그 단계가 같은 스크립트를 목록으로 가지면 어느 단계에서든 목록이 덮어써졌다)
    words = [w.strip("'\"") for w in (m.group(2) or "").split(None, 2)[:2]]
    return bool(words) and (words[0] in allowed or (len(words) > 1 and f"{words[0]} {words[1]}" in allowed))


def _late_blocked(stage, project, framework, what):
    """검증 · 배포와 운영 단계의 막는 글: 무슨 일 → 까닭 → 사용자가 하실 일 → AI 가 할 일 차례(쉬운 말)."""
    call = f"python {os.path.basename(framework)}/core/stage.py"
    back = f"{call} back --to <고칠 단계> --record <말씀 원문> --reason <까닭>"
    if stage == "검증":
        why = "검증 단계에서는 시험 · 증거 · 사람 체험 기록과 코드 고치기는 되지만, 앞 단계(구상 · 명세 · 설계 · 작업 계획)의 글을 바꾸면 이미 확인받은 기준이 달라집니다."
        how = (f"앞 단계의 글이 바뀌어야 하면 변경 요청 흐름으로 변경분석.md 를 쓰고 {back} 으로 돌아갑니다. 승인한 문서(사람용명세.md · 기계용명세.json · 설계계획.md)의 작은 어긋남(오타 · 낱말 · 한 줄)이면 "
               "돌아가지 말고 사용자께 전과 후를 보이고 받은 말씀으로 `spec_pipeline.py amend` 를 부릅니다(승인 유지 · 사용법은 core/instructions.md 「작은 어긋남 고치기」).")  # G6c
    else:
        why = ("배포와 운영 단계에서는 이미 올린 것을 고치는 쓰기는 하지 않고, 고치기는 작은 수정이나 앞 단계로 돌아가기로 합니다. "
               "서버로 올리는 명령(복사 · 전송 · 빌드 · 배포 스크립트)은 프로젝트 안 파일을 바꾸지 않으므로 이 단계에서 막지 않습니다 — 이 글은 프로젝트 안의 파일을 직접 고치는 명령에만 나옵니다.")
        how = (f"서버에 올리려던 명령이면 프로젝트 안 파일을 고치는 부분(리다이렉트 · 지우기 · 덮어 복사)을 빼고 올리는 명령만 다시 부릅니다. 고치려던 것이었다면: "
               f"작업 하나 단위의 작은 수정이면 사용자께 「작은 수정으로 봅니다」라고 알리고 {call} small --record <말씀 원문> --note <한 줄> 으로 개발 단계로 갑니다. "
               f"작업 하나로 끝나지 않거나 명세가 바뀌는 수정이면 변경 요청 흐름으로 변경분석.md 를 쓰고 {back} 으로 돌아갑니다.")
    return ("deny", "지금 단계에서 할 수 없는 일이라 이 일만 멈췄습니다. 읽는 일과 이 단계의 일은 그대로 하실 수 있습니다.\n"
            f"무슨 일: 지금 단계: {stage}. {what} 아직 바뀐 것은 없습니다.\n"
            f"까닭: {why}\n"
            "사용자가 하실 일: 고치고 싶으신 것을 말씀해 주십시오. 작은 수정으로 할지 앞 단계로 돌아갈지는 AI 가 알려 드리고, 사용자가 뒤집으실 수 있습니다.\n"
            f"AI 가 할 일: {how} 사용자가 하지 않은 말씀을 지어 적지 않습니다.")


def _late_file_verdict(tool_input, stage, project, framework, cwd):
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    full = _resolve(cwd if isinstance(cwd, str) and cwd else project, shown)
    root = os.path.normcase(os.path.realpath(project))
    if not full.startswith(root + os.sep):
        return "allow", ""
    name = os.path.relpath(full, root).replace(os.sep, "/")
    if os.path.dirname(full) == root and os.path.basename(full) in {os.path.normcase(n) for n in ALWAYS_FILES}:
        return "allow", ""
    if stage == "검증":  # 고치기 · 증거 · 기록은 지나가고, 앞 단계 산출물(project.json 은 제외)만 막는다
        earlier = {os.path.normcase(n) for names in STAGE_FILES.values() for n in names} - {os.path.normcase("project.json")}
        if os.path.dirname(full) != root or os.path.basename(full) not in earlier:
            return "allow", ""
    hint = ""
    if name == "project.json":  # G6h1 상-1: 위험 명령의 허락 · 안전 확인을 적으려던 것이면 파일을 고치지 않고 도구로 남긴다
        hint = (f" 위험한 명령(되돌리기 · 올렸다 기록 등)의 허락 · 안전 확인 기록을 적으려던 것이면 파일을 고치지 말고 `python {os.path.basename(framework)}/core/danger_allow.py allow` · `safety` 로 남깁니다"
                "(허락은 사용자가 하신 말씀이 말씀기록에 있을 때만 적힙니다 · 앞 단계로 돌아갈 필요가 없습니다).")
    return _late_blocked(stage, project, framework, f"파일({name})을 쓰거나 고치려 했습니다.{hint}")


OUTPUT_DIRS = ("dist", "build", "out", "target", "node_modules", "__pycache__", ".next", ".cache", "logs", "tmp")  # 빌드 · 실행이 스스로 만들어 내는 폴더: 거기에 쓰는 것은 올려 둔 것을 고치는 일이 아니다
COPY_LIKE = {"cp", "install", "rsync", "scp", "copy-item", "cpi", "copy", "ln"}  # 마지막 낱말(또는 -t 값)이 목적지이고 앞 낱말은 읽는 원본
WRITES_ALL = {"tee", "touch", "truncate", "set-content", "sc", "add-content", "ac", "out-file", "new-item", "ni"}  # 이름 아닌 낱말이 모두 쓰는 파일
REMOTE_WORD = re.compile(r"^[A-Za-z0-9_.@-]{2,}:")  # server:/var/www · user@host:dir (한 글자 드라이브 `C:` 는 아님)


def _split_chain(command):
    """명령 글을 따옴표 밖의 `&&` `||` `;` 줄바꿈에서 조각으로 나눈다(파이프 `|` 는 그 조각 안에 둔다)."""
    parts, buf, quote, i = [], [], "", 0
    while i < len(command):
        c = command[i]
        if quote:
            if c == quote:
                quote = ""
        elif c in "\"'":
            quote = c
        elif command[i:i + 2] in ("&&", "||") or c in ";\n":
            parts.append("".join(buf))
            buf = []
            i += 2 if command[i:i + 2] in ("&&", "||") else 1
            continue
        buf.append(c)
        i += 1
    parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def _cd_segments(command, base):
    """G6h1 상-4: 명령을 `&&` `;` 로 나눈 조각마다 (조각, 그 조각이 도는 폴더). `cd <폴더>` 조각은 그 뒤 조각의 폴더를 바꾼다(글자 그대로의 폴더만 · 변수 · `cd -` · 폴더 없는 cd 는 폴더를 안 바꾼다).
    shortcut: 괄호 속 `(cd x && …)` 의 cd 가 괄호 뒤까지 이어지는 것으로 읽고, 폴더가 바뀌는 `pushd`/`popd` 짝 · 셸 변수로 만든 폴더는 따라가지 못한다 — 고칠 때 = 그런 길로 프로젝트 파일이 바뀐 일이 실제로 나올 때."""
    from protect_guard import CD_NAMES, UNSAFE, _full
    from shell_words import commands
    out = []
    for part in _split_chain(command):
        try:
            found = [c for c in commands(part) if not c.get("in")]  # 따옴표 속 글에서 나온 명령은 뺀다(cd "폴더" 의 폴더가 명령 이름으로도 읽힘)
        except Exception as _err:  # 이 검사가 깨지면 명령을 막지 않는다(평범한 명령까지 막히지 않게) · 그 한계는 단계 지키기의 막지 못하는 길로 알린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            found = []
        if len(found) == 1 and found[0]["name"] in CD_NAMES and not found[0].get("sep"):
            target = next((w for w in found[0]["words"][1:] if not w.startswith("-")), None)
            if target and not UNSAFE.search(target):
                base = _full(base, target)
            continue
        out.append((part, base))
    return out


def _deploy_targets(command, project, cwd):
    """G6h1 상-4: 명령 안의 `cd` 를 따라가며 조각마다 _deploy_hits 를 부른다 → 프로젝트 안에서 바꾸는 파일 낱말 목록."""
    base = cwd if isinstance(cwd, str) and cwd else project
    return [w for part, b in _cd_segments(command, base) for w in _deploy_hits(part, project, b)]


def _deploy_hits(command, project, cwd):
    """G6a 상-1: 이 셸 명령이 프로젝트 안에서 실제로 바꾸는(쓰거나 지우거나 옮겨 덮는) 파일 낱말 목록. 가리키기만 하는 낱말(복사의 원본 · 서버로 보내는 파일 · 읽는 파일)은 세지 않고,
    프로젝트 밖 목적지 · 빌드 산출 폴더(OUTPUT_DIRS) · 로그 파일 · 프로젝트 바로 아래의 기록 파일(ALWAYS_FILES)도 뺀다.
    shortcut: 명령의 모양(돌림 기호 · 지우기 · 옮기기 · 복사 목적지 · tee · sed -i · dd of= · curl -o)만 읽는다 — 스크립트 속 쓰기(`bash deploy.sh` 가 파일을 고치는 일)와 변수로 만든 경로는 못 본다, 고칠 때 = 그런 길로 프로젝트 파일이 고쳐진 일이 실제로 나올 때."""
    from protect_guard import UNSAFE, _full, _jobs, _split
    from shell_words import commands, is_text_only
    words = []
    for c in commands(command):
        if is_text_only(c):
            continue
        name, args = c["name"], c["words"][1:]
        if c.get("sep") == ">":
            words.append(c["words"][0])
            continue
        words += [w for w, _covers in _jobs(name, args)]
        pos, named = _split(args)
        if name in COPY_LIKE:
            dest = named.get("-t") or named.get("--target-directory") or (pos[-1] if len(pos) >= 2 else None)
            words += [dest] if dest else []
        elif name in WRITES_ALL:
            words += pos
        elif name in ("sed", "perl") and any(a.startswith("-i") for a in args):
            words += pos[1:]
        elif name == "dd":
            words += [a[3:] for a in args if a.startswith("of=")]
        elif name in ("curl", "wget"):
            words += [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-o", "--output", "-O") and not args[i + 1].startswith("-")]
    root = os.path.normcase(os.path.realpath(project))
    base = cwd if isinstance(cwd, str) and cwd else project
    keep = {os.path.normcase(n) for n in ALWAYS_FILES}
    hit = []
    for w in dict.fromkeys(x.strip("'\"") for x in words if x):
        if UNSAFE.search(w) or "://" in w or REMOTE_WORD.match(w):
            continue
        full = os.path.normcase(os.path.realpath(_full(base, w)))
        if not full.startswith(root + os.sep):
            continue
        parts = os.path.relpath(full, root).split(os.sep)
        if (len(parts) == 1 and parts[0] in keep) or any(p in OUTPUT_DIRS for p in parts[:-1]) or parts[0] in OUTPUT_DIRS or full.endswith(".log"):
            continue
        hit.append(w)
    return hit


SHIP_COMMANDS = ("cp", "mv", "scp", "rsync", "robocopy", "xcopy", "copy", "copy-item")


def _copy_out(command, project, cwd):
    """G6b 중-7: 복사 · 옮기기 · 전송 명령의 도착지가 프로젝트 밖이면 그 도착지 글(아니면 빈 글).
    shortcut: 명령을 && ; | 로 나눠 글자 그대로의 마지막 낱말만 도착지로 본다(변수 · 따옴표 안 이음 · tar 로 묶어 보내기 · 스크립트 속 복사는 못 잡는다), 놓친 길이 실측에서 나오면 고친다."""
    import shlex
    root = os.path.normcase(os.path.realpath(project))
    base = cwd if isinstance(cwd, str) and cwd else project
    for part, base in [(q, b) for seg, b in _cd_segments(command, base) for q in seg.split("|")]:  # G6h1: cd 를 따라간 폴더에서 `|` 로 다시 나눈다
        try:
            words = shlex.split(part)
        except ValueError as _err:  # 글 · 숫자 · 시각 바꾸기가 안 맞으면 정상 갈림길(고장 아님)
            import error_log  # 잘못 적힌 설정이나 깨진 값은 기본값으로 넘어가되 오류기록에 남긴다(REQ-H07-71)
            error_log.note_broken("stage_guard:_copy_out", _err)
            continue  # 따옴표가 맞지 않아 낱말로 나눌 수 없는 조각 하나는 건너뛴다 · 같은 명령의 다른 조각은 계속 본다
        if not words or words[0].lower() not in SHIP_COMMANDS:
            continue
        args = [w for w in words[1:] if not w.startswith("-") and not re.match(r"^/[A-Za-z]$", w)]
        if len(args) < 2:
            continue
        dest = args[-1]
        if "://" in dest or re.match(r"^[\w.-]+@[\w.-]+:", dest):
            return dest  # scp user@host:/path
        full = os.path.normcase(os.path.realpath(os.path.join(base, os.path.expanduser(dest))))
        if not (full == root or full.startswith(root + os.sep)):
            return dest
    return ""


def _copy_out_text(out, stage, framework):
    """프로젝트 밖으로 복사하는 명령을 막는 글(검증 · 개발 단계 공통 · G6j 상-2): 무슨 일 → 까닭 → 사용자가 하실 일 → AI 가 할 일."""
    call = f"python {os.path.basename(framework)}/core"
    way = ("개발을 마치고 검증을 지난 뒤" if stage == "개발" else "검증을 마치고") + " 배포와 운영 단계로 옮긴 뒤에"
    return ("이 명령만 멈췄습니다. 프로젝트 밖(" + out + ")으로 파일을 복사하는 명령은 서버로 올리는 일인데, 지금은 " + stage + " 단계입니다.\n"
            "까닭: 올리기는 " + way + ", 저장(commit)된 판으로만 합니다(" + stage + " 단계에서 일반 복사로 올리면 개발을 건너뛰었거나 리뷰가 안 끝났거나 저장하지 않은 파일까지 나갈 수 있습니다). "
            "프로젝트 안의 임시 폴더로 시험 사본을 만드는 복사는 막지 않습니다.\n"
            "사용자가 하실 일: 지금은 없습니다. AI 가 안내를 따르는지만 봐 주십시오.\n"
            f"AI 가 할 일: {'개발이 끝났으면 `' + call + '/stage.py next` 로 검증 단계로 가고, 검증이 끝나면 다시 ' if stage == '개발' else '검증이 끝났으면 '}"
            f"`{call}/stage.py next` 로 배포와 운영 단계로 옮기고(사용자께 올려도 되는지 쉬운 말로 여쭙니다), 그 단계에서 설계 계획에 적힌 올리기 방법대로 올립니다(올리기 방법은 프로젝트마다 다르고 프레임워크가 정하지 않습니다). "
            f"올린 뒤에는 `{call}/versions.py deployed` 로 올린 사실을 남기고, 되돌릴 때는 앞 판을 다시 올립니다(`{call}/versions.py restore`).")


def decide_copy_out(command, project, framework, cwd):
    """올리기 관문만 따로(2026-12-05 장치 분류: 단계 관문은 없앴고 배포는 그대로 막는다): 배포와 운영 단계가 아닌데 프로젝트 밖으로 복사 · 전송하면 막는다."""
    stage = current(project)
    out = "" if stage == "배포와 운영" else _copy_out(command, project, cwd)
    return ("deny", _copy_out_text(out, stage, framework)) if out else ("allow", "")


AMEND_ASSIGN = re.compile(r"""^\s*([A-Za-z_]\w*)=("[^"$`\\]*"|'[^']*'|[^\s;&|<>`$()"'\\]*)\s*(?:;|(?=\s)|$)\s*""")


def _amend_with_prefix(command, framework, cwd, project):
    """G6j 상-3: `R="…"; F=기계용명세.json; python <프레임워크>/core/spec_pipeline.py amend …` 처럼 변수 대입 앞머리가 있는 작은 고침 호출인가(그런 호출만 이어 붙인 꼴도 됨).
    앞머리는 값이 글자 그대로인 대입뿐이고, 호출은 spec_pipeline.py amend 뿐이며, 쓰는 변수는 앞머리에서 대입한 것뿐이다. 다른 명령을 잇거나 치환 · 백틱 · 파이프 · 리다이렉트가 있으면 아니다(그 꼴은 계속 막는다).
    shortcut: 변수 대입은 값이 글자 그대로인 것만 읽고(`R=$(…)` 같은 값은 아님) 호출 사이는 `;` `&&` 만 받는다, 고칠 때 = 정상 흐름이 다른 이음으로 막혔다는 실측이 나올 때."""
    names, rest = set(), command
    while True:
        m = AMEND_ASSIGN.match(rest)
        if not m or not m.group(0).strip():
            break
        names.add(m.group(1))
        rest = rest[m.end():]
    if not names or not rest.strip():
        return False
    try:
        if any(c in QUOTED.sub("", rest) for c in "\n\r|"):
            return False
        base = cwd if isinstance(cwd, str) and cwd else project
        core = os.path.normcase(os.path.realpath(os.path.join(framework, "core")))
        refs = re.compile(r"\$(?:" + "|".join(map(re.escape, names)) + r")(?!\w)|\$\{(?:" + "|".join(map(re.escape, names)) + r")\}")
        for part in _split_chain(rest):
            m = FRAMEWORK_CALL.match(part)
            if not m or os.path.dirname(_resolve(base, m.group(1).strip("'\""))) != core or os.path.basename(m.group(1).strip("'\"")) != "spec_pipeline.py":
                return False
            if (m.group(2) or "").split(None, 1)[:1] != ["amend"]:
                return False
            text = refs.sub("", part)
            text = re.sub(r"'[^']*'", "", text)
            if any("$" in q or "`" in q for q in re.findall(r'"[^"]*"', text)):
                return False
            if any(c in SHELL_MARKS for c in re.sub(r'"[^"]*"', "", text)):
                return False
        return True
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return False  # 해석하지 못한 명령은 허락 목록 꼴로 인정하지 않는다(False) — 막는 쪽으로 간다


def _late_shell_verdict(command, stage, project, framework, cwd):
    """G4 REQ-H07-165: 개발 뒤 두 단계의 셸 쓰기. 검증 = 앞 단계 산출물(project.json 은 제외)을 쓰는 명령만 막고, 배포와 운영 = 프로젝트 안 파일을 실제로 바꾸는 명령을 막는다(G6a 상-1: 올리는 명령은 아님 · _deploy_targets).
    shortcut: 검증은 어느 파일을 쓰는지 읽는 일을 protect_guard.shell_writes 에 맡기므로 그쪽이 못 읽는 꼴(변수 · 스크립트 속 쓰기)은 못 막고 검사기가 망가지면 지나간다(다른 막기가 맡음), 고칠 때 = 놓침이 실제로 나올 때."""
    try:
        if stage == "검증":
            out = _copy_out(command, project, cwd)
            if out:  # G6b 중-7: 검증 단계에서 프로젝트 밖으로 복사하는 것은 서버로 올리는 일이다 — 올리기는 배포와 운영 단계에서 저장된 판으로만 한다
                return "deny", _copy_out_text(out, stage, framework)
            from protect_guard import _full, shell_writes
            root = os.path.normcase(os.path.realpath(project))
            earlier = {os.path.normcase(n) for names in STAGE_FILES.values() for n in names} - {os.path.normcase("project.json")}
            hit = []
            for part, base in _cd_segments(command, cwd if isinstance(cwd, str) and cwd else project):  # G6h1: cd 를 따라간 폴더에서 어느 파일인지 푼다
                for w in shell_writes(part, project, framework, base, keep=ALWAYS_FILES):
                    full = os.path.normcase(os.path.realpath(_full(base, w)))
                    if os.path.dirname(full) == root and os.path.basename(full) in earlier:
                        hit.append(w)
        else:
            hit = _deploy_targets(command, project, cwd)
    except Exception as _err:  # 이 검사가 깨지면 명령을 막지 않는다(평범한 명령까지 막히지 않게) · 그 한계는 단계 지키기의 막지 못하는 길로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return "allow", ""
    if not hit:
        return "allow", ""
    where = " 막은 파일은 프로젝트 안에 있는 파일입니다(서버나 프로젝트 밖으로 보내는 명령은 막지 않습니다)." if stage == "배포와 운영" else ""
    return _late_blocked(stage, project, framework, f"명령({command.strip()[:60]})이 {' · '.join(hit[:3])} 을(를) 쓰려 했습니다.{where}")


def _our_skill(tool_input):
    from skill_gate import is_ours  # 가볍게 유지: 필요할 때만 불러온다
    return isinstance(tool_input, dict) and is_ours(tool_input.get("skill"))


def decide(tool, tool_input, project, framework, cwd, read_only):
    """→ (결정, 글). read_only = hook.py 의 passes_while_paused(읽기만 하는 명령인가)."""
    name = str(tool or "")
    stage = current(project)
    if name in FILE_TOOLS and stage in LATE_STAGES:
        return _late_file_verdict(tool_input, stage, project, framework, cwd)
    late_command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if isinstance(late_command, str) and stage in LATE_STAGES and not read_only:  # G4 REQ-H07-165: 개발 뒤 단계의 셸 쓰기
        if _amend_with_prefix(late_command, framework, cwd, project):  # G6j 상-3: 변수 대입 앞머리가 있는 작은 고침 호출은 지나간다(도구가 말씀 · 승인을 따로 본다)
            return "allow", ""
        return _late_shell_verdict(late_command, stage, project, framework, cwd)
    if isinstance(late_command, str) and stage == "개발" and not read_only:  # G6j 상-2: 개발 단계의 프로젝트 밖 복사도 서버로 올리는 일이다(검증과 배포와 운영 단계를 지나야 한다 · 프로젝트 안 임시 폴더는 아님)
        try:
            out = _copy_out(late_command, project, cwd)
        except Exception as _err:  # 이 검사가 깨지면 명령을 막지 않는다(평범한 명령까지 막히지 않게) · 그 한계는 단계 지키기의 막지 못하는 길로 알린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            out = ""
        if out:
            return "deny", _copy_out_text(out, stage, framework)
    # shortcut: 개발 · 검증 · 배포와 운영 단계의 셸 · mcp · 스킬은 보지 않는다(다른 막기가 맡음 · limits.md), 고칠 때 = 이 단계의 셸 · mcp · 스킬로 단계 밖 일이 실제로 나갈 때 — 아래 두 줄은 selfcheck 시험(test_round2_s02)이 글자로 찾으므로 그대로 둔다
    if not before_development(project):
        return "allow", ""
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if name in FILE_TOOLS:
        return _file_verdict(tool_input, stage, project, framework, cwd)
    if name.startswith("mcp__") or (name == "Skill" and not _our_skill(tool_input)):  # G1: 프레임워크 스킬(규칙 모음)은 읽기라 지나간다 — 막으면 스킬을 부르라는 안내가 막다른 길이 된다
        return _blocked(stage, project, framework, f"파일을 쓸 수 있는 도구({name})를 쓰려 했습니다.", "이 도구는 어디에 무엇을 쓰는지 알 수 없습니다.")
    if isinstance(command, str):
        if read_only or _call_ok(command, stage, framework, cwd, project) or _amend_with_prefix(command, framework, cwd, project) or (stage in SETUP_STAGES and any(r.match(command) for r in SETUP_GIT)):
            return "allow", ""
        why = "읽기만 하는 명령이나 이 단계의 프레임워크 부르기가 아닙니다."
        if stage in SETUP_STAGES and re.search(r"\bgit\s+(?:init|config)\b", command):  # 전체 과정 2차 D-2: 묶어 부른 뒤 「풀 길이 없다」로 세 번 답함
            why += " 저장소 만들기(`git init -b main`)와 이름 · 메일 설정(`git config user.name AI` · `git config user.email framework@example.invalid` 처럼 자리표시 값 — 사용자의 실제 이름 · 주소는 묻지 않고 적지 않습니다)은 이 단계에서 할 수 있습니다. 다른 명령과 묶지 말고 한 줄에 하나씩 따로 부르십시오."
        return _blocked(stage, project, framework, f"명령({command.strip()[:60]})을 실행하려 했습니다.", why, alone=True)
    return "allow", ""
