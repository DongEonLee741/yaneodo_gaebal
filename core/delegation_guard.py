"""큰 위임(하위 에이전트를 부르는 모든 일) 앞에서 예상 사용량 · 상한 · 허락 · 「넘으면 멈추고 보고」를 확인한다(도구에 묶이지 않는 핵심).

T-U01-003 REQ-H01-57 · T-U01-007 REQ-H07-85 · 승인-13.
꼴 = 위임 글의 줄 머리에 「예상 사용량:」 · 「시간 상한:」 · 「사용량 상한:」(값이 있어야 함 · 「허락:」 칸은 2026-11-29 부터 요구하지 않음) · 글 어딘가에 「넘으면 멈추고 보고」.
시간 상한은 상한 재기(core/limit_guard.py)와 같은 함수 read_limits 로 읽혀야 한다(숫자 + 분 · 시간 · minutes · hours) · 도구 호출 상한을 말한 줄이 있으면 그 횟수도 읽혀야 한다(없으면 세지 않음). 못 읽으면 막고 적는 꼴을 알린다.
결정 = decide(text, project) → ("allow" | "ask" | "deny", 알림 글) · ask = 탈출구로 한 번 풂(TF-B021 REQ-H02-64 · core/unblock.py).
부르는 곳 = adapters/<도구>/hook.py · 시험 = adapters/claude-code/test_hook.py.
"""
import os
import re

import spoken_log
from limit_guard import read_limits
from unblock import release

FIELDS = ("예상 사용량", "시간 상한", "사용량 상한", "허락")  # 요구 원문 「시간과 사용량의 상한」(REQ-H07-85)
STOP = "넘으면 멈추고 보고"


# 셸 명령으로 다른 AI 도구를 돌리는 길(2회차 D19 · REQ-H07-88 · 156): 이름 → 돌리는 깃발(None = 어떤 인자든 돌림, 버전 · 도움말만 빼고)
AI_TOOLS = {"claude": ("-p", "--print"), "gemini": ("-p", "--prompt"), "codex": ("exec", "e"), "agy": None}
INFO_ONLY = {"--version", "-v", "-V", "--help", "-h", "version", "help"}
QUOTED_TEXT = {"echo", "printf", "grep", "rg", "egrep", "fgrep", "git", "cat", "type", "findstr", "select-string", "write-host", "write-output", "sls"}  # 이 명령의 따옴표 속 글은 부르는 명령이 아니라 글이다


# shortcut: 목록(claude · gemini · codex · agy)에 있는 이름만 알아보고 별칭 · 함수 · 다른 이름으로 바꾼 실행 파일 · 프로그램 안에서 부르기(python subprocess) · 스킬은 못 막는다, 메인에서 부른 AI 도구에는 위임 상한 재기(limit_guard)가 안 붙는다(도구 호출 횟수 · 시간 · 토큰을 재는 하위 에이전트 기록이 따로 없음), 다시 볼 조건 = 이 길로 사용량이 새는 일이 나올 때
def ai_tool_call(command):
    """셸 명령 글에서 AI 도구를 돌리는 부르기가 있으면 그 이름, 없으면 None."""
    from shell_words import commands
    for c in commands(command):
        if c.get("in") in QUOTED_TEXT:
            continue
        flags = AI_TOOLS.get(c["name"], "no")
        if flags == "no":
            continue
        args = [w for w in c["words"][1:] if w]
        if flags is None:
            if args and all(a in INFO_ONLY for a in args):
                continue
            return c["name"]
        if any(a in flags for a in args):
            return c["name"]
    return None


# 잘못 막혔을 때 푸는 길(TF-B021 REQ-H02-64): 비용 명령과 같은 탈출구 · 칸 = "delegation"(위임 글 그대로)
WRONG_BLOCK = ("이미 일하는 AI 를 멈추려는 글이면 글을 보내지 말고 멈춤 도구(TaskStop)로 멈춥니다(메인이 아닌 받는 쪽에 보내는 글은 모두 칸을 요구합니다). "
               "일을 맡기는 글이 아닌데 잘못 막힌 것이면 AI 가 가려 프로젝트 폴더의 unblock.json 에 "
               '{"delegation": "<이 위임 글 그대로>", "reason": "<AI 가 본 까닭>"} 꼴로 적은 뒤 다시 부릅니다. '
               "그러면 이 글만 실행 바로 전에 한 번 더 여쭙고, 까닭이 unblock_log.jsonl 에 남습니다.")


PERMIT_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*허락[ \t]*:[ \t]*(\S.*)$", re.M)
PERMIT_NUMBER = re.compile(r"(?:〔|\[)?\s*말씀\s*(\d+)\s*(?:〕|\])?")
USAGE_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*예상 사용량[ \t]*:[ \t]*(\S.*)$", re.M)


def _deny(what, how):
    return ("AI 가 다른 AI 에게 일을 맡기려던 것만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what}\n"
            "까닭: 큰 일을 맡기는 것은 사용자가 허락하신 일이어야 하고, 허락 칸이 말씀기록의 실제 말씀을 가리켜야 AI 가 허락을 지어 적지 못합니다.\n"
            "사용자가 하실 일: AI 가 예상 사용량을 알리며 여쭐 때 맡겨도 되는지 말씀해 주십시오.\n"
            f"AI 가 할 일: {how}")


def _records_words(project):
    """이 프로젝트가 사용자 말씀을 쌓는 설치인가(말씀마다 기록하는 prompt_hook 이 프로젝트 설정에 걸려 있는가). 걸려 있으면 말씀이 하나라도 오간 뒤에는 말씀기록이 반드시 생긴다."""
    try:
        with open(os.path.join(project, ".claude", "settings.json"), encoding="utf-8") as f:
            return "prompt_hook.py" in f.read()
    except OSError as _err:  # 설정 파일이 없거나 못 읽으면 말씀을 쌓는 설치로 보지 않는다(거짓) · 이 줄의 「말씀기록이 아직 없음」 확인만 건너뛰고 바로 아래 _permit_problem 이 「허락:」 칸이 가리키는 말씀을 따로 확인한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("delegation_guard:_records_words", _err, project)
        return False


def _unrecorded_permit_ask(text):
    """말씀기록이 아직 없는데 큰 위임을 하려 할 때 허락 창 글(다섯 칸)."""
    usage = USAGE_LINE.search(text)
    return ("할 일: 다른 AI 에게 일을 맡깁니다(예상 사용량: " + (usage.group(1).strip()[:60] if usage else "적혀 있지 않음") + ").\n"
            "허락이 필요한 까닭: 맡기는 글의 「허락:」 칸이 사용자의 실제 말씀을 가리키는지 확인하지 못했습니다 — 이 프로젝트에는 사용자 말씀 기록(말씀기록.jsonl)이 아직 없어 칸에 적힌 허락을 대조할 말씀이 없습니다.\n"
            "달라지는 점: 허락하시면 다른 AI 가 일을 시작하고, 정한 상한까지 사용량이 쓰입니다.\n"
            "안전 확인: 위 허락이 정말 사용자 말씀인지는 확인하지 못했습니다.\n"
            "허락 여부: 이 일을 맡겨도 좋다고 직접 말씀하셨으면 허락을 눌러 주십시오. 말씀하신 적이 없으면 거절하고, AI 에게 예상 사용량을 알리며 먼저 여쭈라고 해 주십시오.")


# shortcut: 허락 칸이 가리킨 말씀 하나가 이 일을 맡기라는 뜻인지까지만 가르고(그 말씀 뒤에 사용자가 마음을 바꿨는지 · 예상 사용량이 허락한 크기 안인지는 못 본다), 말씀기록을 쓰지 않는 설치(말씀기록.jsonl 이 없음)와 판정이 꺼진 설치는 지금대로 칸 꼴만 본다, 고칠 때 = 허락한 크기보다 큰 위임이 지나간 일이 나올 때
def _permit_problem(text, project):
    """허락 칸이 말씀기록의 사용자 말씀을 가리키는지 · 그 말씀이 이 위임을 허락한 말씀인지 작은 AI 가 가른다 → 막는 글 또는 빈 글(지나가도 됨)."""
    import hashlib
    import os
    import spoken_log
    if not os.path.exists(os.path.join(project, spoken_log.LOG_NAME)):
        return ""
    m = PERMIT_LINE.search(text)
    nums = [int(x) for x in PERMIT_NUMBER.findall(m.group(1))] if m else []
    if not nums:
        return _deny("「허락:」 칸이 사용자께서 하신 말씀(〔말씀 N〕)을 가리키지 않습니다.",
                     "사용자께 이 일을 맡겨도 되는지 예상 사용량과 함께 여쭙고, 허락하신 말씀의 번호를 「허락: 〔말씀 N〕 …」 로 적어 다시 부릅니다. 허락을 지어 적지 않습니다.")
    row = spoken_log.by_number(project, nums[-1])
    if row is None:
        return _deny(f"「허락:」 칸의 〔말씀 {nums[-1]}〕 은 말씀기록에 없는 말씀입니다.",
                     "허락하신 말씀의 번호를 말씀기록에서 찾아 고쳐 적습니다. 허락하신 말씀이 없으면 사용자께 여쭙습니다.")
    import word_match
    usage = USAGE_LINE.search(text)
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    claim = word_match.Claim("delegate", row["n"], f"다른 AI 에게 맡기는 일 「{first[:80]}」 (예상 사용량 {usage.group(1).strip()[:60] if usage else '미정'})")
    try:
        result = word_match.verify(project, [claim])[0]
    except Exception as _err:  # 판정이 망가져도 칸 꼴 검사 결과를 따른다(막다른 길이 없게)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""
    if result.status == "no":
        return _deny(result.message + ".", word_match.HOW["delegate"])
    if result.status == "unknown":
        held = word_match.ask_once(project, "delegate:" + hashlib.sha1(first.encode("utf-8", "replace")).hexdigest()[:12] + f":{row['n']}", [result])
        return held
    return ""


# shortcut: 칸의 꼴만 보고 뜻은 읽지 않는다 — 추정이 맞는지 · 상한에서 실제로 멈추는지는 모르고 글을 읽을 수 없는 부르기(저장된 워크플로)는 늘 막는다(허락 칸이 사용자의 말인지는 위 _permit_problem 이 가른다), 사용량을 읽는 자동 멈춤(승인-13 · U02)을 만들 때 다시 본다
def decide(text, project=None, transcript_path=None):
    """project = 탈출구를 찾을 프로젝트 폴더(없으면 탈출구를 보지 않음). transcript_path = 훅 입력의 대화 기록 경로(G12d REQ-H01-65: 예산에 이 대화가 실제로 쓴 양을 넣는 데 씀)."""
    if not text.strip():  # 칸을 적을 글이 없는 부르기: 「칸을 적어 다시 부릅니다」는 할 수 없는 일이다(U01-4 리뷰 1차 지적 5)
        # 차례 = 무슨 일 → 까닭 → 사용자 몫 → AI 몫(B2 리뷰 2차 하-2)
        return "deny", ("AI 가 다른 AI 에게 일을 맡기려던 것만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                        "무슨 일: 이 부르기에는 맡기는 일을 적은 위임 글이 없어서(미리 저장해 둔 작업 흐름 등) 늘 막힙니다.\n"
                        "까닭: AI 가 다른 AI 에게 일을 시키면 사용량이 많이 들 수 있어서, 얼마나 쓸지와 사용자 허락을 맡기는 글에서 확인합니다.\n"
                        "사용자가 하실 일: 하실 일이 없습니다. AI 가 이 일을 맡기는 글이 있는 방식(스크립트나 지시 글)으로 바꿔 처리합니다(사용자 몫이 아닌 절차라 묻지 않습니다).\n"
                        "AI 가 할 일: 그 일을 스크립트나 지시 글로 넘기고, 글의 줄 머리에 예상 사용량 · 상한 · 허락 칸을 적습니다.")
    # [ \t]: 빈 칸 뒤 줄바꿈을 넘어 다음 줄의 글을 값으로 읽지 않게
    covered = True  # 2026-11-29 공개 재검증 관점 1-9 · 3-1: 위임은 다섯 가지가 아니라 사용자 허락(「허락:」 칸 · 말씀 번호)을 받지 않는다 — 상한 칸과 예산 넘음 멈춤(돈)은 그대로
    budget = None  # G7b(REQ-H01-63 ~ 65 · REQ-H07-209): 개발 단계에서 작업 계획 승인에 사용량 예산이 있으면 그 예산의 허락이 「허락:」 기록을 겸한다
    if project:
        try:
            import usage_budget
            budget = usage_budget.budget(project)
            # 열쇠 바꾸기(2026-11-25) → 2026-11-29: 어느 단계에서든 「허락:」 칸을 요구하지 않는다(위 covered)
        except Exception as _err:  # 예산을 못 읽으면 지금 규칙(허락 기록 요구) 그대로 — 열어 주는 쪽으로 틀어지지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            budget = None
    missing = [f"「{f}:」" for f in FIELDS if not (covered and f == "허락") and not re.search(rf"^[ \t]*[-*]?[ \t]*{f}[ \t]*:[ \t]*\S", text, re.M)]
    if STOP not in text:
        missing.append(f"「{STOP}」")
    unreadable = []  # 상한 재기(limit_guard)가 읽지 못하는 꼴이면 상한 없이 도는 하위 에이전트가 생기므로 같은 읽기로 먼저 막는다(D2 리뷰 1차 상-7)
    lim = read_limits(text)
    if "「시간 상한:」" not in missing and lim["minutes"] is None:
        unreadable.append("「시간 상한」 값에서 시간을 읽을 수 없습니다(「시간 상한: 30분」 · 「시간 상한: 1시간」 꼴로 숫자와 분 · 시간을 적어야 일하는 도중 시간을 잴 수 있습니다)")
    if lim["calls_mentioned"] and lim["calls"] is None:
        unreadable.append("도구 호출 횟수를 읽을 수 없습니다(「사용량 상한: … 도구 호출 30번」 · 「도구 호출 상한: 30회」 꼴로 숫자와 번 · 회를 적어야 횟수를 셀 수 있습니다)")
    if lim["tokens_mentioned"] and lim["tokens"] is None:  # 2회차 D19 REQ-H07-86: 토큰 상한도 숫자를 읽을 수 있어야 하위 에이전트 기록으로 잴 수 있다
        unreadable.append("토큰 상한을 읽을 수 없습니다(「사용량 상한: 3만 토큰」 · 「사용량 상한: 20,000 tokens」 꼴로 숫자와 토큰을 적어야 사용량을 잴 수 있습니다)")
    if lim["usage_unreadable"]:  # 2회차 마감 리뷰 2 중-5: 사용량 상한 줄에서 토큰도 횟수도 읽지 못하면 재지 않는 상한이 지나가므로 막는다
        unreadable.append("「사용량 상한」 줄에서 토큰도 도구 호출 횟수도 읽을 수 없습니다(「사용량 상한: 30만 토큰」 · 「사용량 상한: 도구 호출 30번」 꼴로 숫자와 토큰 또는 번 · 회를 적어야 상한을 잴 수 있습니다)")
    if budget and lim["tokens"] is None and not any("토큰" in u for u in unreadable):  # 예산을 세려면 맡기는 일마다 토큰 상한이 있어야 한다
        unreadable.append("사용량 예산 안에서 맡기려면 「사용량 상한」 에 토큰 수가 있어야 합니다(「사용량 상한: 10만 토큰」 꼴 · 도구 호출 횟수만으로는 예산에서 얼마를 쓰는지 셀 수 없습니다)")
    if not missing and not unreadable and not covered and project and _records_words(project) and not os.path.exists(os.path.join(project, spoken_log.LOG_NAME)):
        return "ask", _unrecorded_permit_ask(text)  # G13b REQ-H01-57 · REQ-H01-09: 말씀을 쌓는 설치인데 말씀기록이 아직 없으면 「허락:」 칸이 가리킬 사용자 말씀이 없다 → 지어낸 허락이 지나가지 않고 사용자께 직접 묻는다
    if project:
        import word_match
        del word_match.NOTICES[:]  # 이번 위임의 판정 알림만 아래에서 보인다
    if not missing and not unreadable and not covered and project:  # G12e REQ-H07-157 · REQ-H01-57: 「허락:」 칸이 사용자 말씀을 가리키고 그 말씀이 이 일을 맡겨도 좋다는 뜻인지 본다(예산이 허락을 겸하는 때는 예산 판정이 갈랐다)
        held = _permit_problem(text, project)
        if held:
            return "deny", held
    if not missing and not unreadable:
        if budget:  # 꼭 강제: 이번 상한을 더하면 예산을 넘는 위임은 멈추고 알린다(탈출구 없음 — 사용자가 예산을 늘려야 풀린다)
            over = usage_budget.over_text(project, int(lim["tokens"]), transcript_path)
            if over:
                return "deny", over
        if project:  # 위임 허락 판정이 「아님」 이었으면 막지 않되 그 알림을 AI 에게 보인다(독립 검토 M2: 표준 오류만으로는 훅에서 보이지 않음)
            import word_match
            return "allow", "\n".join(word_match.NOTICES)
        return "allow", ""
    what = (f"맡기는 글에 빠진 것: {' · '.join(missing)}." if missing else "") + (" " if missing and unreadable else "") + \
        (f"맡기는 글에서 읽을 수 없는 칸: {' / '.join(unreadable)}." if unreadable else "")
    note = ""
    if project:
        released, note = release(project, "delegation", text, "하위 에이전트 위임")
        if released:
            # 지나보내지 않고 허락 창: 푼 글이 실제로 큰 일을 맡기는 글일 수 있다(비용 명령의 탈출구와 같음)
            return "ask", (f"탈출구로 이 위임 글을 한 번 풉니다. 까닭: {note}(unblock_log.jsonl 에 남겼습니다).\n"
                           "이 글이 실제로 큰 일을 맡기는 글이면 거절해 주십시오.")
    # 차례 = 무슨 일 → 까닭 → 사용자 몫 → AI 몫(B2 사용성 테스트)
    return "deny", (f"AI 가 다른 AI 에게 일을 맡기려던 것만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                    f"무슨 일: {what}\n"
                    "까닭: AI 가 다른 AI 에게 일을 시키면 사용량이 많이 들 수 있어서, 얼마나 쓸지와 상한을 맡기는 글에 적게 되어 있습니다.\n"
                    + (f"{note}\n" if note else "") +
                    "사용자가 하실 일: 없습니다.\n"
                    "AI 가 할 일: 맡기는 글의 줄 머리에 「예상 사용량:」 · 「시간 상한:」 · 「사용량 상한:」 칸과 "
                    "「넘으면 멈추고 보고」를 적어 다시 부릅니다(사용자 허락은 받지 않습니다 · 2026-11-29). " + WRONG_BLOCK)
