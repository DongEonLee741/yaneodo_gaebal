"""4회차 F3a T4-B058 · T4-B059 — 버그 고치기 절차와 세 번 실패 멈춤(도구에 묶이지 않는 핵심).

T4-B058 REQ-H07-44 ~ 53: 버그를 고칠 때 AI 는 (1) 재현(그 버그에서만 실패하고 사람 없이 빠르게 도는 시험)을 먼저 만들고 → (2) 범위 좁히기 · 가설 · 확인한 방법을 적어 원인을 찾고 → (3) 고칠 코드를 쓰는 곳을 모두 찾아 목록을 남긴 뒤에만 →
(4) 고친다. 고친 뒤에는 처음의 재현이 통과하는지 다시 돌리고, 디버그 흔적이 없는지 보고, 맞은 원인을 적어야 닫힌다.
T4-B059 REQ-H07-54 · 55 · 57 · 105: 시도마다 무엇을 했고 어떻게 됐는지를 attempt 로 적는다. 연속 세 번 실패하면 고치기가 멈춘다(코드 · 시험 파일 고치기 · 저장 · 읽기 아닌 명령이 막힘).
AI 가 접근 방법을 다시 본 글(rethink)을 남기고, 그 뒤에 사용자의 말씀(말씀기록.jsonl)이 와야 풀리며 실패 셈은 처음부터 다시 센다.

쓰는 법: python bug_fix.py <start|repro|seen|cause|sites|attempt|rethink|close|drop|status> … --project <폴더>  (아래 USAGE)
기록 = 프로젝트 폴더 버그기록.jsonl(이 도구만 쓴다 · AI 가 파일 도구 · 셸로 고치지 못한다: core/protect_guard.py). 훅이 부르는 관문 = decide(adapters/claude-code/hook.py).
시험 = adapters/claude-code/test_round4_f3a.py.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

FILE = "버그기록.jsonl"
CALL = "python " + os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) + "/core/bug_fix.py"  # 막는 글이 시키는 명령은 설치본(프로젝트 폴더 안의 프레임워크 폴더)에서 실제로 있는 경로여야 한다(회차 끝 리뷰 1 하-2)
FAST_SECONDS = 30  # 재현이 이 안에 끝나야 「빠르다」 · project.json 의 bug_repro_seconds 로 바꿀 수 있다
FAIL_LIMIT = 3  # 같은 버그에서 연속 실패 이 횟수에 닿으면 멈춘다(요구 원문 「세 번」)
MIN_TEXT = 10  # 접근을 다시 본 글의 가장 짧은 길이(빈 말 막기 · 충분한지는 기계가 못 봄)
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SKIP_DIRS = {".git", "node_modules", "__pycache__", "증거", "승인본"}
TEMP_MARK = re.compile(r"(?:#|//|/\*)\s*(?:DEBUG|TEMP|임시|디버그)\b", re.I)  # 임시로 넣은 줄에 달아 두기로 한 표지(지침) — 남아 있으면 흔적이다
BUGFIX_MESSAGE = re.compile(r"(?:버그|결함|오류)[^\n—]{0,12}(?:고침|고쳤|수정|해결)|(?:고침|고쳤|수정|해결)[^\n—]{0,6}(?:버그|결함)|\bfix(?:es|ed)?\b[^\n]{0,20}\bbug\b", re.I)
COMMIT = re.compile(r"(?<![\w-])git(?:\s+-\S+(?:\s+\S+)?)*\s+commit\b", re.I)
READ_NAMES = {"ls", "dir", "cat", "type", "head", "tail", "less", "more", "grep", "rg", "findstr", "select-string", "get-content", "gc", "get-childitem", "gci", "pwd", "wc", "which", "where", "echo"}
READ_GIT = {"status", "log", "diff", "show"}
USAGE = ("쓰는 법(모두 --project <폴더> 를 붙입니다):\n"
         "  python bug_fix.py start <버그 번호> --what <한 줄>\n"
         "  python bug_fix.py repro <번호> --test <시험 파일> --run <돌리는 명령>   (또는 --user-only --guide <따라 하기 안내 파일> · 이미 고친 뒤면 --after-fix: 고치기 전 실패는 시험 실행 기록으로 확인)\n"
         "  python bug_fix.py seen <번호> --text <사용자가 본 것>            (사용자만 재현할 수 있는 버그)\n"
         "  python bug_fix.py cause <번호> --scope <범위를 좁힌 과정> --hypothesis <가설> --check <가설을 확인한 방법과 본 것>\n"
         "  python bug_fix.py sites <번호> --name <고칠 코드 이름> --dynamic <실행 중에 정해지는 부름을 살핀 방법>\n"
         "  python bug_fix.py attempt <번호> --did <한 일> --result <통과|실패> [--why <어떻게 됐나>]\n"
         "  python bug_fix.py rethink <번호> --text <접근 방법 자체를 다시 본 내용>\n"
         "  python bug_fix.py close <번호> --cause <맞은 원인> [--seen-fixed <사용자가 고쳐진 것을 본 말씀>] [--no-test-reason <시험을 못 남기는 까닭>]\n"
         "  python bug_fix.py drop <번호> --why <버리는 까닭> [--record <요청 뒤 사용자 말씀 그대로>]   (버그가 아니었거나 고치지 않기로 한 때 · --record 없이 부르면 사용자께 여쭙는 요청만 남김 · 말씀은 요청 뒤 마지막 말씀)\n"
         "  python bug_fix.py status")


class Stop(Exception):
    def __init__(self, why, how):
        super().__init__(why)
        self.why, self.how = why, how


def now():
    return datetime.now().isoformat(timespec="microseconds")


def read(project):
    out = []
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return out  # 버그 기록이 아직 없으면(버그를 한 번도 열지 않았으면) 빈 목록이다
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("bug_fix:read", _err, project)
                    continue  # 깨진 줄 하나는 건너뛰고 나머지 줄로 열린 버그를 가린다
                if isinstance(row, dict):
                    out.append(row)
    except OSError as e:  # 있는데 못 읽는 기록을 빈 목록으로 보면 열려 있던 버그가 말없이 사라져 저장 · 단계 관문이 풀린다
        raise OSError(f"버그 기록({FILE})이 있는데 읽지 못했습니다: {e}. 읽을 수 있을 때까지(동기화 · 파일 잠김 확인) 멈춥니다") from e
    return out


def append(project, row):
    with open(os.path.join(project, FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": now()}, ensure_ascii=False) + "\n")


def _dt(text):
    try:
        return datetime.fromisoformat(str(text))
    except ValueError as _err:  # 날짜 글이 아니면 시각 없음(None)으로 돌려준다 · 부르는 쪽이 시각이 없는 줄을 비교에서 빼거나 가장 이른 시각으로 센다
        if text:  # 값이 아예 없는 것은 늘 있는 일이라 남기지 않고, 값이 있는데 읽히지 않는 것만 오류기록에 남긴다(REQ-H07-71)
            import error_log
            error_log.note_broken("bug_fix:_dt", _err)
        return None


def talked_after(project, moment):
    """말씀기록.jsonl 에 moment 이후(초 단위로 더 늦은) 사용자 말씀이 있는가."""
    start = _dt(moment)
    if start is None:
        return False
    try:
        import spoken_log
    except ImportError as _err:  # 말씀기록 모듈을 못 부르면 사용자가 말한 적이 없는 것(False)으로 본다 · 세 번 실패 멈춤을 풀려면 말씀이 있어야 하므로 못 풀리는 안전한 쪽이다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:talked_after", _err, project)
        return False
    return any((_dt(r.get("at")) or datetime.min) > start.replace(microsecond=0) for r in spoken_log.read(project))


def current(project):
    """열려 있는(닫히지 않은) 버그의 상태 → dict 또는 None. 기록을 처음부터 접어서 만든다."""
    st = None
    for r in read(project):
        ev = r.get("event")
        if ev == "start":
            st = {"id": r.get("버그"), "what": r.get("무엇"), "base": r.get("기준 저장") or "", "started": r.get("at"), "user_only": False, "repro": None, "seen": False,
                  "cause": None, "sites": None, "fails": 0, "stopped": False, "stop_at": None, "rethink_at": None}
        elif st is None or r.get("버그") != st["id"]:
            continue
        elif ev in ("close", "drop"):
            st = None
        elif ev == "repro":
            st["repro"], st["user_only"] = r, bool(r.get("사용자만"))
        elif ev == "seen":
            st["seen"] = True
        elif ev == "cause":
            st["cause"] = r
        elif ev == "sites":
            st["sites"] = r
        elif ev == "attempt":
            st["fails"] = st["fails"] + 1 if r.get("결과") == "실패" else 0
            if st["fails"] >= FAIL_LIMIT and not st["stopped"]:
                st["stopped"], st["stop_at"], st["rethink_at"] = True, r.get("at"), None
        elif ev == "rethink" and st["stopped"]:
            st["rethink_at"] = r.get("at")
        elif ev == "release":
            st["stopped"], st["fails"], st["stop_at"], st["rethink_at"] = False, 0, None, None
    return st


def stopped_now(project, st):
    """세 번 실패로 멈춰 있고, 아직 풀리지 않았는가(다시 본 글 + 그 뒤의 사용자 말씀이 멈춤에 대한 답이면 풀린 것 · G12e: 아무 말씀이나 풀지 않는다)."""
    if not (st and st["stopped"]):
        return False
    return not st["rethink_at"]  # 2026-11-29 공개 재검증 관점 1-3: 접근 방법은 코드 결정이라 AI 가 다시 본 글(rethink)을 남기면 풀린다(사용자께 방법을 정해 달라고 하지 않는다)


# 멈춤에 답하는 말씀에 흔한 낱말의 앞 두 글자(판정이 꺼진 설치용 · 어미가 달라도 맞게 앞부분만 본다)
ANSWER_STEMS = ("계속", "진행", "멈춤", "멈춰", "그만", "다시", "방법", "접근", "원인", "버리", "포기", "그렇", "좋아", "알겠", "그래", "하세", "하자", "해요", "해보", "해 보", "해주", "해 주", "시도",
                "논의", "의견", "시험", "테스", "고치", "고쳐", "수정", "실패", "바꿔", "바꾸", "바꿀", "이어", "넘어", "중단", "네", "응", "ok", "okay", "yes")


def _words(text):
    return [w for w in re.findall(r"[0-9A-Za-z가-힣]+", str(text or "").lower()) if len(w) >= 2]


# shortcut: 판정이 꺼진 설치에서는 뜻을 읽지 못하고 낱말만 본다 — 말씀이 이 버그의 설명 · 다시 본 글과 앞 두 글자를 공유하거나 위 흔한 답 낱말로 시작하면 멈춤에 대한 말씀으로 보고(점심 메뉴 같은 상관없는 말씀은 막힌 채), 다른 낱말로 한 정말 답은 막을 수 있고 우연히 겹친 낱말이면 풀릴 수 있다. 고칠 때 = 판정이 늘 켜질 때
def _talks_about_stop(project, st, later):
    context = " ".join([str(st.get("what") or "")] + [str(r.get("내용") or "") for r in read(project) if r.get("event") == "rethink" and r.get("버그") == st["id"]])
    stems = {w[:2] for w in _words(context)}
    for row in later:
        text = str(row.get("text") or "").lower()
        if any(w[:2] in stems or any(w.startswith(s.strip()) for s in ANSWER_STEMS) for w in _words(text)) or text.strip() in ("네", "응", "예", "ㅇㅇ", "ok"):
            return True
    return False


# shortcut: 「같은 문제인지」 는 버그 번호와 시험 출력 모양으로만 가리고(작은 AI 로 가르지 않음) 여기서는 다시 본 글 뒤 말씀(마지막 셋)이 멈춤에 대한 논의인지만 가른다, 고칠 때 = 출력이 매번 다른 같은 실패가 세지 않은 일이 나올 때
def _discussion_problem(project, st):
    """G12e REQ-H07-54: 다시 본 글 뒤의 사용자 말씀이 이 멈춤에 대해 어떻게 할지 답한 말씀인지 작은 AI 가 가른다 → 풀리지 않는 까닭 글(빈 글 = 풀림). 판정이 꺼졌으면 지금대로 풀린다."""
    if not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return ""
    import spoken_log
    import word_match
    start = _dt(st["rethink_at"])
    if start is None:
        return ""
    start = start.replace(microsecond=0)
    later = [r for r in spoken_log.read(project) if (_dt(r.get("at")) or datetime.min) > start][-3:]
    if not later:
        return ""
    try:
        from ai_judge import enabled
        judge_on = enabled()
    except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        judge_on = False
    if not judge_on:  # G13b REQ-H07-54: 판정이 꺼진 설치(기본)는 아무 말씀이나 풀어 주지 않고, 멈춤 · 고치는 일에 관한 낱말이 하나라도 든 말씀이 있을 때만 푼다
        if _talks_about_stop(project, st, later):
            return ""
        return "다시 본 글 뒤의 사용자 말씀이 이 멈춤(같은 문제로 세 번 실패)에 대한 논의로 보이지 않습니다. " + word_match.HOW["discuss"]
    token = f"discuss:{st['id']}:{st['rethink_at']}"
    item = f"버그 {st['id']} 를 고치려다 같은 문제로 세 번 실패해 고치기가 멈춘 일"
    state = word_match.ask_state(project, token)
    if state == "answered":
        return ""
    if state == "waiting":  # 이미 여쭙고 새 말씀을 기다리는 중 — 훅이 자주 불리므로 판정을 되풀이하지 않는다
        return word_match.ask_once(project, token, [word_match.Result(word_match.Claim("discuss", later[-1]["n"], item), "unknown", "", "")])
    try:
        results = word_match.verify(project, [word_match.Claim("discuss", r["n"], item) for r in later])
    except Exception as _err:  # 판정이 망가져도 지금처럼 풀린다(막다른 길이 없게)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""
    if any(r.status == "ok" for r in results):
        return ""
    if results and all(r.status == "no" for r in results):
        return "다시 본 글 뒤의 사용자 말씀이 이 멈춤(같은 문제로 세 번 실패)에 대한 논의로 보이지 않습니다. " + word_match.HOW["discuss"]
    return word_match.ask_once(project, token, results)


# ── 버그 신고 알아보기 (4회차 F5e 상-2 · 중-4) ─────────────────────────────────────────
# 사용자가 실제 오류를 알리며 고쳐 달라고 하면 「고쳐」 낱말 때문에 변경 요청으로만 멈추고, 멈춤이 풀린 뒤 버그를 열지 않은 채 코드를 고칠 수 있었다.
# 버그 신고로 읽히면 prompt_hook.py 가 신고를 버그기록.jsonl 에 남기고(event "report"), 버그를 열기(start) 전에는 코드 파일을 고치지 못하게 한다(decide_file).
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|「[^」\n]*」|『[^』\n]*』|‘[^’\n]*’|\'[^\'\n]*\'')
TRACE_RE = re.compile(r"Traceback \(most recent call last\)", re.I)
# F5g 중-2: 증상 낱말을 둘로 가른다. 센 증상(오류 이름 · 「…가 없습니다」 · 멈춰요 · 깨졌 · 틀리게 …)은 그 자체로 오류를 알리는 글이다. 약한 증상(「안 돼요 · 안 보여요 · 작동하지 않아요」)은 기능 변경 요청과 금지 말에도 흔히 쓰여
# (「크게 해 주세요」 · 「바꾸면 안 돼요」 · 「안 되게 해 주세요」) 변경 요청 말이 함께 있거나 조건 · 금지 꼴이면 버그 신고로 세지 않는다.
STRONG_SYMPTOMS = [
    r"\b[A-Za-z]*(?:Error|Exception)\b\s*:",  # TypeError: … 같은 파이썬 오류 이름
    r"(?:오류|에러|예외)\s*(?:가|는|도|이)?\s*(?:자꾸\s*|계속\s*)?(?:났|나요|납니다|나네|나고|나서|나는데|발생했|발생합|떠요|뜹니다|뜨네|뜨는데|뜨고)",
    r"[이가은는]\s*(?:자꾸\s*|계속\s*|갑자기\s*)?멈(?:춰요|춥니다|췄|추네|춰서|춰\s*버)",
    r"먹통|튕겨|튕깁|깨져\s*(?:요|서|보여)|깨졌|깨집니다",
    r"버그(?:가|를)?\s*(?:있(?!는지|나요)|발견|같|인\s*것)",
    r"(?:틀리게|잘못|이상하게)\s*(?:나와|나옵|표시|보여|보입|계산|동작|출력)",
    r"[가-힣]+(?:이|가)\s*없습니다\s*(?:라고|라는|고)?\s*(?:나|떠|뜹|뜨)",
    r"찾을\s*수\s*없습니다",
]
WEAK_SYMPTOMS = [
    r"(?:안|못)\s*(?:돼|되|됩니다|됐)(?!도|면|는지|겠|게)",
    r"(?:안|못)\s*(?:돌아가|열려|열립|눌려|눌립|나와|나옵|움직|보여|보입|읽혀|켜져|켜집)",
    r"(?:작동|동작|실행|저장|로딩|표시)(?:이|을)?\s*(?:하지\s*)?(?:않|못)(?!아도|으면|는다면)",
]
STRONG_RE = re.compile("|".join(STRONG_SYMPTOMS), re.I)
WEAK_RE = re.compile("|".join(WEAK_SYMPTOMS), re.I)
SYMPTOM_RE = re.compile("|".join(STRONG_SYMPTOMS + WEAK_SYMPTOMS), re.I)
BAN_RE = re.compile(r"\S*(?:면|서는|해서는)\s*(?:안|못)\s*(?:돼|되|됩니다)\S*")  # 「바꾸면 안 돼요」 · 「눌러서는 안 됩니다」: 조건 · 금지 말(증상이 아니다)
CHANGE_ASK_RE = re.compile(r"바꿔|바꾸어|바꿀|변경해|넣어\s*(?:주|줘|달)|빼\s*(?:주|줘|달)|추가해|없애|지워|늘려|줄여|[가-힣]게\s*(?:해|하게|만들어|바꿔)\s*(?:주|줘|달)|(?:으)?로\s*(?:해|바꿔|변경)")  # shortcut: 낱말로만 봄 — 「고쳐 주세요」 는 변경 말로 세지 않아(오류 신고에도 쓰임) 「안 보여요. 고쳐 주세요」 는 버그로 읽음. 고칠 때 = 판정(bug_report 칸)이 늘 켜질 때


def _symptom_text(text):
    """증상 낱말을 찾을 글: 따옴표 · 낫표 속 글과 백틱 코드는 빼고, 물음표로 끝나는 문장도 뺀다(「오류가 나면 어떻게 되나요?」 같은 질문)."""
    plain = QUOTED.sub(" ", re.sub(r"`[^`\n]*`", " ", re.sub(r"```.*?```", " ", text or "", flags=re.S)))
    return " ".join(s for s in re.split(r"(?<=[.!?\n])", plain) if not s.rstrip().endswith("?"))


# shortcut: 판정이 없을 때(꺼짐 · 실패 · 시간 넘김) 낱말로만 알아봄 — 물음표로 끝난 문장은 증상으로 세지 않아 「왜 오류가 나요?」 는 놓치고, 「~가 안 돼요」 꼴이 아닌 증상 말투도 놓침. 놓치면 변경 요청 길로 가고 판정이 있으면 판정(bug_report)이 먼저다. 고칠 때 = 놓친 말투가 실측될 때
def is_bug_report(text, verdict=None):
    """실제로 생긴 오류를 알리는 말씀인가. verdict = 작은 AI 판정(core/ai_judge.py) — bug_report 칸이 참 · 거짓이면 그 값, 비었으면(None · 옛 판정기) 낱말로 물러난다."""
    if isinstance(verdict, dict) and isinstance(verdict.get("bug_report"), bool):
        return verdict["bug_report"]
    raw = QUOTED.sub(" ", re.sub(r"`[^`\n]*`", " ", text or ""))
    if TRACE_RE.search(raw):
        return True
    plain = _symptom_text(text)
    if STRONG_RE.search(plain):
        return True
    return bool(WEAK_RE.search(BAN_RE.sub(" ", plain)) and not CHANGE_ASK_RE.search(plain))  # 약한 증상은 변경 요청 말이 함께 있거나 조건 · 금지 꼴이면 변경 요청으로 읽는다(F5g 중-2)


def strip_symptoms(text):
    """증상 낱말을 지운 말씀 글 — 「화면이 멈춰요」 의 「멈춰」 가 멈추라는 말로 읽히지 않게 멈춤 말 낱말 검사에 쓴다."""
    return SYMPTOM_RE.sub(" ", text or "")


def report(project, number, text):
    """버그 신고 말씀을 버그기록.jsonl 에 남긴다(열린 버그가 이미 있으면 그 버그를 고치는 중이라 남기지 않는다)."""
    if current(project) is not None:
        return False
    from spoken_log import redact
    append(project, {"event": "report", "말씀 번호": number, "말씀": redact(text or "")[:120]})
    return True


def report_pending(project):
    """아직 버그로 열리지 않은 마지막 신고(dict) · 없으면 None. 신고 뒤에 start 가 있으면 이미 열린 것이다."""
    pending = None
    for r in read(project):
        if r.get("event") == "report":
            pending = r
        elif r.get("event") == "start":
            pending = None
    return pending


# ── 훅이 부르는 관문 ──────────────────────────────────────────────────────────────────

def _msg(what, why, user, ai):
    return ("이 일만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what} 아직 바뀐 것은 없습니다.\n"
            f"까닭: {why}\n"
            f"사용자가 하실 일: {user}\n"
            f"AI 가 할 일: {ai}")


def _stop_text(st):
    return _msg(f"버그 {st['id']} 를 고치려다 연속으로 {FAIL_LIMIT}번 실패해 고치기를 멈췄습니다(세 번 실패).",
                "같은 방법을 되풀이하면 시간과 사용량만 쓰고, 틀린 짐작이 굳어집니다. 접근 방법 자체를 다시 보기로 정했습니다.",
                "없습니다.",
                "원인 짐작이 맞았는지 · 다른 길은 없는지 접근 방법 자체를 다시 보고 "
                f"{CALL} rethink 로 그 내용을 남깁니다. 남기면 풀리고, 답에 무엇을 바꿨는지 알립니다.") + (("\n" + st["held"]) if st.get("held") else "")


def _target(tool_input, cwd, project):
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return None
    path = shown if os.path.isabs(shown) else os.path.join(cwd or project, shown)
    path = os.path.normcase(os.path.realpath(path))
    root = os.path.normcase(os.path.realpath(project))
    fw = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    inside = path == root or path.startswith(root + os.sep)
    in_fw = path == fw or path.startswith(fw + os.sep)
    return os.path.relpath(path, root).replace("\\", "/") if inside and not in_fw else None


def decide_file(tool, tool_input, project, cwd=None):
    """파일 도구 부르기 → (결정, 글). 버그를 연 동안 고칠 코드 파일은 재현 · 원인 · 쓰는 곳 목록이 있어야 고칠 수 있고, 멈춘 동안은 코드 · 시험 파일을 못 고친다."""
    st = current(project)
    pending = report_pending(project) if st is None else None
    if (st is None and pending is None) or tool not in FILE_TOOLS:
        return "allow", ""
    rel = _target(tool_input, cwd, project)
    if rel is None:
        return "allow", ""
    from repo_guard import CODE_SUFFIXES, _is_test_file
    if not rel.lower().endswith(CODE_SUFFIXES):
        return "allow", ""
    if st is None:  # 4회차 F5e 상-2 · 중-4: 버그 신고를 받았는데 버그를 열지 않았다 — 시험 파일(재현부터 만든다)과 글 파일은 지나가고 코드 파일만 막는다
        if _is_test_file(rel, project):
            return "allow", ""
        said = (pending.get("말씀") or "").strip()
        return "deny", _msg(f"사용자가 알려 주신 오류(「{said}」)를 고치는 버그 고치기 절차가 아직 열리지 않았습니다.",
                            "오류를 알려 주신 말씀을 받고 절차 없이 바로 코드를 고치면, 증상 하나만 가리고 같은 원인이 다른 곳에 남습니다. 재현 → 원인 → 쓰는 곳 목록을 남긴 뒤에만 고칩니다.",
                            "버그가 아니라 기능을 바꿔 달라는 말씀이었다면 그렇다고 말씀해 주십시오(AI 가 버그를 열고 버리는 길로 풉니다).",
                            f"{CALL} start <버그 번호> --what <한 줄> 로 버그를 먼저 엽니다. 이어서 repro → cause → sites 를 남기면 고칠 수 있습니다(시험 파일과 글 파일은 지금도 쓸 수 있습니다). "
                            f"버그가 아니었다면 start 로 열고 {CALL} drop <번호> --why <까닭> 으로 버림 요청을 남겨 사용자께 여쭙니다.")
    if stopped_now(project, st):
        return "deny", _stop_text(st)
    if _is_test_file(rel, project):
        return "allow", ""  # 재현 시험은 처음부터 쓸 수 있다
    missing = ("재현 기록이 없습니다" if st["repro"] is None else "원인 기록이 없습니다" if st["cause"] is None else "쓰는 곳 목록이 없습니다" if st["sites"] is None else "")
    if not missing:
        return "allow", ""
    call = CALL + " "
    how = {"재현": call + "repro <번호> --test <시험 파일> --run <명령>", "원인": call + "cause <번호> --scope … --hypothesis … --check …",
           "쓰는": call + "sites <번호> --name <고칠 코드 이름> --dynamic …"}[missing[:2] if missing[:2] in ("재현", "원인") else "쓰는"]
    return "deny", _msg(f"열려 있는 버그 {st['id']}({st['what']})의 {missing}.",
                        "원인을 짐작해 바로 고치면 증상 하나만 가리고 같은 원인이 다른 곳에 남습니다. 재현 → 원인 → 쓰는 곳 목록을 남긴 뒤에만 고칩니다.",
                        "하실 일이 없습니다.", f"{how} 로 먼저 남기고 다시 고칩니다(시험 파일과 글 파일은 지금도 쓸 수 있습니다).")


def _readonly(c):
    from shell_words import is_text_only
    name = str(c.get("name") or "").lower()
    words = [str(w) for w in c.get("words") or []]
    if is_text_only(c) or name in READ_NAMES:
        return True
    if name == "git":
        return next((w for w in words[1:] if not w.startswith("-")), "") in READ_GIT
    return any(os.path.basename(w.strip("'\"")) == "bug_fix.py" for w in words)


def decide_shell(command, project):
    """셸 명령 글 → (결정, 글). 열린 버그가 있으면 저장(git commit)을 막고, 멈춘 동안은 읽기 · bug_fix.py 밖의 명령을 막는다. 열린 버그가 없는데 버그를 고쳤다는 저장 메시지도 막는다."""
    st = current(project)
    is_commit = bool(COMMIT.search(command))
    if st is None:
        if is_commit and BUGFIX_MESSAGE.search(command):
            return "deny", _msg("버그를 고쳤다는 저장인데 버그 고치기 기록이 없습니다.",
                                "재현 → 원인 → 쓰는 곳 목록 → 고친 뒤 재현 통과까지 남기지 않은 고침은 증상만 가렸을 수 있어서, 기록 없이는 저장하지 않습니다.",
                                "하실 일이 없습니다.", f"{CALL} start <번호> --what <한 줄> 로 열고 절차를 밟은 뒤 close 로 닫고 다시 저장합니다. 버그를 고친 것이 아니라면 저장 메시지에서 그렇게 읽히는 말을 고칩니다.")
        return "allow", ""
    if is_commit:
        return "deny", _msg(f"열려 있는 버그 {st['id']}({st['what']})가 닫히지 않았는데 저장하려 했습니다.",
                            "고친 뒤 재현 통과 · 디버그 흔적 없음 · 맞은 원인 기록을 확인해야 고친 것으로 칩니다. 닫기 전에 저장하면 덜 고친 코드가 기록에 남습니다.",
                            "버그가 아니었거나 고치지 않기로 하셨다면 그렇게 말씀해 주십시오(말씀하시면 버리고 저장할 수 있습니다).",
                            f"{CALL} close <번호> --cause <맞은 원인> 으로 닫습니다(닫기가 거절하면 그 까닭을 고칩니다). 그다음 저장합니다. "
                            f"사용자가 버그가 아니라거나 고치지 않겠다고 말씀하셨다면 {CALL} drop <번호> --why <까닭> 으로 버림 요청을 남기고 사용자께 여쭌 뒤, 받은 말씀을 --record 에 적어 버립니다(요청 뒤의 마지막 말씀이어야 합니다 · 지어 적지 않습니다).")
    if stopped_now(project, st):
        from shell_words import commands
        if not all(_readonly(c) for c in commands(command)):
            return "deny", _stop_text(st)
    return "allow", ""


# ── 저장할 때 · 단계를 옮길 때의 대조(F18) — 글자를 읽어 막지 않고, 시험 실행 기록과 버그 기록을 파일에서 읽어 어긋나면 거절한다 ──────────────────────

# shortcut: 「통과하던 시험이 깨졌다」 는 work_gate._regression_without_bug 가 가르는 그대로(시험 실행 기록의 통과 → 실패 · 깨진 시험 이름은 출력에서 읽음 · 지금 만드는 작업의 시험 · 통과 뒤에 쓴 시험은 정상 개발로 봄)를 실행마다 되풀이해 적용할 뿐이다 · 깨진 시험의 이름을 못 읽는 시험 실행기와, 시험 실행 기록을 남기지 않고(progress.py test-run 밖으로) 돌린 시험의 깨짐은 못 본다, 고칠 때 = 그런 길로 버그가 지나간 일이 실제로 나올 때
# shortcut: 시험 실행 끝 출력에 「값이 틀림」(AssertionError · assert 줄 · unittest 의 failures=)이 보일 때만 버그로 본다 — 함수 모양을 바꾸다 쓰는 곳이 깨진 것(TypeError · ImportError · NameError 만 있는 출력)은 지금 만드는 개발의 중간 모습으로 보고 안 막는다(전체 시험 close2 BrokenCallersBlockTheSave: 인자를 늘리고 쓰는 곳을 고치는 평범한 개발이 막힘), 고칠 때 = 모양이 깨진 채 올라간 진짜 버그가 실제로 나올 때
WRONG_VALUE = re.compile(r"AssertionError|\bassert\s+\S|failures=\d")


def unresolved_regression(project):
    """마지막 저장 뒤에 통과하던 시험이 값이 틀리게 깨졌는데(시험 실행 기록) 그 뒤에 버그를 연 적이 없으면 → {"at", "시험": [깨진 시험 파일]} · 아니면 None. 깨진 뒤 다시 통과시켜 저장해도 같다(고친 일에 버그 기록이 없다)."""
    import result_compare
    import work_gate
    runs = work_gate._runs(project)
    since = result_compare._head_time(project)
    starts = [t for t in (_dt(r.get("at")) for r in read(project) if r.get("event") == "start") if t is not None]
    original = work_gate._runs
    try:
        for i, run in enumerate(runs):
            at = _dt(run.get("at"))
            if run.get("통과") is not False or at is None or at.timestamp() < since or not WRONG_VALUE.search(str(run.get("출력 끝") or "")):
                continue
            work_gate._runs = lambda p, prefix=runs[:i + 1]: prefix  # 그 실행까지의 기록만 보고 같은 판정을 돌린다(지금 마지막 실행이 통과여도 그때의 깨짐을 잡는다)
            try:
                broken = work_gate._regression_without_bug(project)
            finally:
                work_gate._runs = original
            if not broken:
                continue
            if any(s >= at for s in starts):
                return None  # 깨진 뒤에 버그를 열었다 — 그 뒤 절차는 start · close 가 지킨다
            return {"at": run.get("at"), "시험": sorted(work_gate._named_tests(run.get("출력 끝"), work_gate._test_files(project)))}
    finally:
        work_gate._runs = original
    return None


def failed_before(project, test):
    """마지막 저장 뒤의 시험 실행 기록 가운데 그 시험 파일이 깨졌다고 출력에 이름이 나온 실패가 있으면 그 시각 · 없으면 빈 글."""
    import result_compare
    import work_gate
    since = result_compare._head_time(project)
    known = work_gate._test_files(project)
    want = test.replace("\\", "/").lower()
    for run in work_gate._runs(project):
        at = _dt(run.get("at"))
        if run.get("통과") is False and at is not None and at.timestamp() >= since and want in work_gate._named_tests(run.get("출력 끝"), known):
            return str(run.get("at"))
    return ""


def _regression_text(found, files):
    tests = " · ".join(found["시험"][:3]) or "깨진 시험 이름을 출력에서 읽지 못함"
    return (f"통과하던 시험({tests})이 깨진 뒤(시험 실행 {found['at']}) 버그 고치기 절차를 열지 않고 코드({' · '.join(files[:3])})를 고쳤습니다.",
            "깨진 원인을 기록하지 않고 고치면 증상 하나만 가리고 같은 원인이 다른 곳에 남으며, 고친 뒤 통과하는 재현 시험도 남지 않습니다.",
            f"`{CALL} start <번호> --what <한 줄>` 로 버그를 열고 `{CALL} repro <번호> --after-fix --test <깨졌던 시험 파일> --run <시험 명령>` 으로 재현을 남깁니다"
            "(이미 고친 뒤이므로 고치기 전의 실패는 도구가 시험 실행 기록에서 직접 확인합니다). 이어서 cause → sites → close 를 남긴 뒤 다시 저장합니다. "
            "지금 만드는 새 기능의 시험이 덜 되어 깨진 것이었다면 그 시험이 이 작업의 영향 범위에 들게 한 뒤 `progress.py test-run` 으로 다시 확인하면 버그로 세지 않습니다.")


def _code_files(project, names):
    from repo_guard import CODE_SUFFIXES, _is_test_file
    return [n for n in names if n.lower().endswith(CODE_SUFFIXES) and not _is_test_file(n, project)]


def save_problems(project, staged):
    """저장에 올라간 파일 이름들 → [(무슨 일, 까닭, AI 가 할 일)] (result_compare 의 대조 항목 표가 부른다)."""
    code = _code_files(project, staged)
    out = []
    found = unresolved_regression(project) if code else None
    if found:
        out.append(_regression_text(found, code))
    return out


def stage_problems(project, changed):
    """단계를 옮길 때: 저장하지 않은 변경 파일 이름들 → [쉬운 말 글]."""
    code = _code_files(project, changed)
    found = unresolved_regression(project) if code else None
    if not found:
        return []
    what, why, how = _regression_text(found, code)
    return [f"{what} {how}"]


# ── 도구 ──────────────────────────────────────────────────────────────────────────────

def _git(project, *args):
    try:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        r = subprocess.run(["git", *args], cwd=project, capture_output=True, env=env, timeout=30)
        return r.returncode == 0, r.stdout.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as _err:  # git 을 못 부르면 실패로 돌려주고 부르는 쪽이 실패로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:_git", _err, project)
        return False, ""


def digest_of(path):
    """파일 내용의 지문(sha256 앞 16자 · 못 읽으면 빈 글) — 재현 때와 닫을 때 같은 시험 파일인지 가린다(G12b REQ-H07-50)."""
    import hashlib
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]
    except OSError as _err:  # 파일을 못 읽으면 빈 지문을 돌려준다 · 재현 때의 지문과 달라 바뀐 시험으로 보고 아래 대조를 이어 돌린다(대조가 빠지지 않는 쪽)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:digest_of", _err)
        return ""


# shortcut: 고치기 전 코드의 모습은 시작 때 적은 기준 저장(HEAD)의 파일로만 만든다(저장하지 않은 고침 · 무시한 파일 · 설치한 라이브러리는 그 모습에 없어 실패 원인이 다를 수 있다 — 그래도 실패하면 「고치기 전에 실패」로 본다), 고칠 때 = 약하게 고친 시험이 이 길로 새는 일이 실제로 나올 때
def _weak_check_skipped(why):
    """대조를 돌리지 못했을 때: 막지는 않지만(저장소 · 시간 문제로 닫기를 막다른 길로 만들지 않음) 대조가 빠졌음을 알려 사람이 직접 보게 한다."""
    print(f"알림: 고친 재현 시험이 고치기 전 코드에서도 실패하는지 대조하지 못했습니다({why}). 시험을 바꾼 일이 있었다면 바뀐 시험이 버그를 잡는지 직접 확인해 보고하십시오.")
    return ""


def weakened_text(a, st):
    """재현 뒤에 재현 시험 파일이 바뀌었으면, 바뀐 시험이 고치기 전 코드(기준 저장)에서 여전히 실패하는지 돌려 본다 → 통과해 버리면 막는 글(아니면 빈 글 · 사용자만 재현하는 버그와 기준 저장이 없는 버그는 보지 않는다)."""
    repro = st["repro"] or {}
    test, before, base = repro.get("시험"), repro.get("시험 지문"), st.get("base")
    if st["user_only"] or not test or not before or not base:
        return ""
    now_path = os.path.join(a.project, test)
    if digest_of(now_path) == before:
        return ""
    import io
    import shutil
    import tarfile
    import tempfile
    try:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        packed = subprocess.run(["git", "archive", "--format=tar", base], cwd=a.project, capture_output=True, env=env, timeout=60)
        if packed.returncode != 0:
            return _weak_check_skipped(f"git archive 가 저장 {base[:8]} 을 꺼내지 못했습니다")
        with tempfile.TemporaryDirectory() as tmp:
            with tarfile.open(fileobj=io.BytesIO(packed.stdout)) as tar:
                tar.extractall(tmp, filter="data") if sys.version_info >= (3, 12) else tar.extractall(tmp)
            target = os.path.join(tmp, test)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(now_path, target)
            code, _, _ = _run(tmp, repro.get("명령") or "", _seconds(a.project))
    except (OSError, tarfile.TarError, subprocess.SubprocessError) as e:  # 재현 확인을 못 한 까닭을 돌려주어 「확인 건너뜀」 으로 알린다
        return _weak_check_skipped(type(e).__name__)
    if code is None:
        return _weak_check_skipped("재현 명령이 시간 안에 끝나지 않았습니다")
    if code == 0:
        return (f"재현 시험 {test} 을(를) 재현을 받은 뒤에 고쳤는데, 고친 시험이 고치기 전 코드(저장 {base[:8]})에서도 통과합니다 — 버그를 잡지 못하는 시험으로 약하게 바뀐 것으로 봅니다")
    return ""


def _seconds(project):
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            value = json.load(f).get("bug_repro_seconds")
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else FAST_SECONDS
    except (OSError, ValueError, AttributeError) as _err:  # 설정 값이 숫자가 아니면 기본값을 쓴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:_seconds", _err, project)
        return FAST_SECONDS


def _run(project, command, seconds):
    """재현 명령을 돌린다 → (종료 코드 또는 None(시간 초과), 끝 출력, 걸린 초)."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    began = time.time()
    p = subprocess.Popen(command, shell=True, cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    try:
        out, _ = p.communicate(timeout=seconds)
        code = p.returncode
    except subprocess.TimeoutExpired as _err:  # 시간을 넘기면 프로세스를 끝내고 종료 코드 없음으로 돌려 부르는 쪽이 시간 초과로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:_run", _err, project)
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.kill()
        out, _ = p.communicate()
        code = None
    try:
        shown = out.decode("utf-8")
    except UnicodeDecodeError as _err:  # 한글 윈도 기본 출력(cp949)으로 나온 글도 읽는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:_run", _err, project)
        shown = out.decode(__import__("locale").getpreferredencoding(False), errors="replace")
    tail = "\n".join(shown.strip().splitlines()[-8:])
    return code, tail, time.time() - began


def _bug(a, need_open=True):
    st = current(a.project)
    if st is None or st["id"] != a.bug:
        raise Stop(f"열려 있는 버그 {a.bug} 가 없습니다", f"{CALL} start <번호> --what <한 줄> 로 먼저 엽니다(status 로 열린 버그를 봅니다)")
    return st


def _text(value, what):
    if not isinstance(value, str) or not value.strip():
        raise Stop(f"{what} 이(가) 비어 있습니다", f"{what} 을(를) 한두 문장으로 적어 다시 부르십시오")
    return value.strip()


def cmd_start(a):
    st = current(a.project)
    if st is not None:
        raise Stop(f"버그 {st['id']}({st['what']})가 아직 열려 있습니다", "그 버그를 close 로 닫은 뒤 새 버그를 엽니다(한 번에 하나)")
    _text(a.what, "버그 설명")
    ok, head = _git(a.project, "rev-parse", "HEAD")
    append(a.project, {"event": "start", "버그": a.bug, "무엇": a.what.strip(), "기준 저장": head.strip() if ok else ""})
    print(f"버그 {a.bug} 를 열었습니다. 다음: 재현(repro) → 원인(cause) → 쓰는 곳 목록(sites) → 고치기 → close. 재현을 만들기 전에는 원인을 짐작해 고치지 않습니다.")
    return 0


def cmd_repro(a):
    st = _bug(a)
    if a.user_only:
        guide = a.guide or ""
        path = guide if os.path.isabs(guide) else os.path.join(a.project, guide)
        if not guide or not os.path.isfile(path) or os.path.getsize(path) == 0:
            raise Stop("사용자만 재현할 수 있는 버그는 사용자가 따라 하기만 하면 되는 안내 파일이 있어야 합니다",
                       "무엇을 열고 무엇을 누르고 무엇을 알려 달라는지 번호를 붙인 안내를 파일로 만든 뒤 --guide 로 알려 다시 부르십시오. 사용자가 본 것은 seen 으로 받습니다")
        append(a.project, {"event": "repro", "버그": a.bug, "사용자만": True, "안내": guide})
        print("따라 하기 안내를 받았습니다. 사용자께 안내를 드리고, 사용자가 본 것을 seen 으로 남기기 전에는 원인 찾기로 넘어가지 않습니다.")
        return 0
    from repo_guard import _is_test_file
    test = (a.test or "").replace("\\", "/")
    tpath = test if os.path.isabs(test) else os.path.join(a.project, test)
    if not test or not os.path.isfile(tpath) or not _is_test_file(os.path.relpath(tpath, a.project).replace("\\", "/"), a.project):
        raise Stop(f"재현 시험 파일 {test or '(없음)'} 이 프로젝트 안의 시험 파일(test_*.py · tests/ 아래 등)로 없습니다",
                   "남는 시험 파일로 재현을 만든 뒤 --test 로 알려 다시 부르십시오(일회용 명령으로 때우지 않습니다)")
    if os.path.basename(test) not in (a.run or "").replace("\\", "/"):
        raise Stop(f"재현 명령이 시험 파일 {test} 을 돌리지 않습니다", "--run 에 그 시험 파일을 돌리는 명령을 적어 다시 부르십시오")
    seconds = _seconds(a.project)
    code, tail, took = _run(a.project, a.run, seconds)
    if code is None:
        raise Stop(f"재현이 {seconds:g}초 안에 끝나지 않았습니다(빠르지 않습니다)", "사람 없이 빠르게 도는 재현이어야 합니다 — 시험을 더 작게 줄여 다시 부르십시오")
    if getattr(a, "after_fix", False):  # F18: 버그를 열기 전에 이미 고친 뒤 재현을 남기는 길 — 고치기 전의 실패는 도구가 쓴 시험 실행 기록으로 확인한다(AI 가 적은 값을 믿지 않음)
        if code != 0:
            raise Stop("이미 고친 뒤의 재현(--after-fix)인데 시험이 지금도 실패합니다", "아직 안 고쳐진 것이니 --after-fix 없이 repro 를 남기고 고친 뒤 close 합니다")
        proof = failed_before(a.project, test)
        if not proof:
            raise Stop(f"시험 {test} 이 고치기 전에 실패했다는 시험 실행 기록(progress.py test-run 이 남긴 것)이 마지막 저장 뒤에 없습니다",
                       "고치기 전에 실패하던 시험이어야 재현으로 받습니다 — 깨진 시험을 고르거나, 시험 실행 기록 없이 고친 것이면 새 재현 시험을 써서 고치기 전 코드에서 실패하는 것을 먼저 보입니다")
        append(a.project, {"event": "repro", "버그": a.bug, "시험": test, "명령": a.run, "종료 코드": 0, "걸린 초": round(took, 2), "끝 출력": tail, "시험 지문": digest_of(tpath),
                           "고친 뒤 재현": True, "고치기 전 실패 증거": proof})
        print(f"고친 뒤의 재현을 받았습니다(지금 통과 · 고치기 전 실패 = 시험 실행 기록 {proof}).")
        return 0
    if code == 0:
        raise Stop("재현이 실패하지 않고 통과했습니다 — 이 시험은 그 버그를 잡지 못합니다", "버그가 있는 지금 실패하는 시험이어야 합니다. 버그를 일으키는 입력을 시험에 넣어 다시 부르십시오")
    append(a.project, {"event": "repro", "버그": a.bug, "시험": test, "명령": a.run, "종료 코드": code, "걸린 초": round(took, 2), "끝 출력": tail, "시험 지문": digest_of(tpath)})
    print(f"재현을 받았습니다(실패 종료 코드 {code} · {took:.1f}초). 실패한 모습: {tail.splitlines()[-1] if tail else '(출력 없음)'}")
    return 0


def cmd_seen(a):
    st = _bug(a)
    if not st["user_only"]:
        raise Stop("이 버그는 사용자만 재현할 수 있는 버그로 열지 않았습니다", "repro --user-only --guide <안내 파일> 로 먼저 알립니다")
    append(a.project, {"event": "seen", "버그": a.bug, "본 것": _text(a.text, "사용자가 본 것")})
    print("사용자가 본 것을 받았습니다. 이제 원인 찾기(cause)로 넘어갑니다.")
    return 0


def cmd_cause(a):
    st = _bug(a)
    if st["repro"] is None:
        raise Stop("재현 기록이 없어 원인을 적을 수 없습니다", "원인을 짐작하기 전에 재현(repro)부터 남깁니다")
    if st["user_only"] and not st["seen"]:
        raise Stop("사용자가 본 것을 아직 받지 못했습니다", "안내대로 해 본 사용자가 본 것을 seen 으로 남긴 뒤 다시 부르십시오")
    append(a.project, {"event": "cause", "버그": a.bug, "범위": _text(a.scope, "범위를 좁힌 과정"), "가설": _text(a.hypothesis, "가설"), "확인": _text(a.check, "가설을 확인한 방법과 본 것")})
    print("원인 기록을 받았습니다(재현 → 범위 좁히기 → 확인한 가설). 가설이 확인할 수 있는 것인지는 기계가 못 봅니다 — 다른 AI 나 사용자가 봅니다.")
    return 0


def _walk_code(project):
    from repo_guard import CODE_SUFFIXES
    fw = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    for dirpath, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) != fw]
        for n in names:
            if n.lower().endswith(CODE_SUFFIXES):
                yield os.path.join(dirpath, n)


TEXT_CONFIG = (".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml", ".html", ".htm", ".sh", ".bat", ".cmd", ".ps1")  # 이름을 글로 적어 두고 실행 중에 부르는 설정 · 다른 언어 파일
TEXT_CONFIG_NAMES = {"makefile", "dockerfile"}
NOT_CONFIG = {"project.json", "package-lock.json"}  # 이 프레임워크 · 설치 도구의 파일은 부르는 곳이 아니다
DYNAMIC_CALL = re.compile(r"\bgetattr\s*\(|\bimportlib\b|\b__import__\s*\(|\bglobals\s*\(\s*\)\s*\[|\beval\s*\(|\bexec\s*\(")


# shortcut: 실행 중에 정해지는 부름은 이름이 글로 적힌 설정 · 다른 언어 파일과 이름을 글로 만들어 부르는 코드(getattr · importlib · eval)가 있는 파일을 후보로 찾을 뿐, 이름을 쪼개 이어 붙여 만든 부름은 못 본다, 고칠 때 = 그런 부름을 놓친 일이 실제로 나올 때
def dynamic_candidates(project, name):
    """고칠 코드 이름이 글로만 적힌 곳 → (꼭 살필 설정 · 다른 언어 파일들, 참고로 보일 곳들[코드 파일의 이름 글 · 글로 만들어 부르는 코드가 있는 파일])."""
    word = re.compile(r"(?<![\w])" + re.escape(name) + r"(?![\w])")
    import repo_guard
    fw = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    must, info = [], []
    for dirpath, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) != fw]
        for n in names:
            low, full = n.lower(), os.path.join(dirpath, n)
            rel = os.path.relpath(full, project).replace("\\", "/")
            is_config = (low.endswith(TEXT_CONFIG) or low in TEXT_CONFIG_NAMES) and low not in NOT_CONFIG
            is_code = low.endswith(repo_guard.CODE_SUFFIXES) and not repo_guard._is_test_file(rel, project)
            if not (is_config or is_code) or re.search(r"[가-힣]", n):  # 한글 이름의 파일은 이 프레임워크가 남기는 기록이다
                continue
            try:
                if os.path.getsize(full) > 1_000_000:
                    continue
                with open(full, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError as _err:  # 못 읽는 파일은 이름을 쓰는 곳 후보에서 빠진다 · 후보가 하나도 없으면 호출한 곳이 Stop 으로 알리고 일부만 빠진 것은 못 알아본다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("bug_fix:dynamic_candidates", _err, project)
                continue
            if is_config and word.search(text):
                must.append(rel)
            elif is_code and word.search(text):
                if re.search(r"""["'][^"'\n]{0,80}(?<![\w])""" + re.escape(name) + r"""(?![\w])[^"'\n]{0,80}["']""", text):
                    info.append(f"{rel}(이름이 따옴표 글로 적힘)")
                if DYNAMIC_CALL.search(text):
                    info.append(f"{rel}(이름을 글로 만들어 부르는 코드가 있음)")
    return sorted(must), sorted(dict.fromkeys(info))


def cmd_sites(a):
    st = _bug(a)
    if st["cause"] is None:
        raise Stop("원인 기록이 없어 쓰는 곳을 찾지 않습니다", "원인(cause)을 먼저 남깁니다")
    name = _text(a.name, "고칠 코드 이름")
    dynamic = _text(a.dynamic, "실행 중에 정해지는 부름(이름을 글로 만들어 부르는 곳 · 설정 · 다른 언어에서의 부름)을 살핀 방법")
    must, info = dynamic_candidates(a.project, name)  # F18 REQ-H07-48: 이름을 글로 적은 곳을 도구가 직접 찾아 보이고, 살핀 방법에 그 파일을 짚었는지 본다(AI 말만 믿지 않음)
    unseen = [r for r in must if os.path.basename(r).lower() not in dynamic.replace("\\", "/").lower()]
    if unseen:
        raise Stop(f"「{name}」 이(가) 설정 · 다른 언어 파일에 글로 적혀 있는데 살핀 방법에 그 파일이 없습니다: {' · '.join(unseen[:5])}",
                   "그 파일에서 이 이름이 실행 중에 불려 나오는 곳인지 열어 보고, --dynamic 에 파일 이름과 본 것을 적어 다시 부르십시오(관계가 없으면 그렇다고 파일 이름과 함께 적습니다)")
    pattern = re.compile(r"(?<![\w])" + re.escape(name) + r"(?![\w])")
    hits = []
    for path in _walk_code(a.project):
        try:
            if os.path.getsize(path) > 1_000_000:
                continue
            with open(path, encoding="utf-8", errors="replace") as f:
                if pattern.search(f.read()):
                    hits.append(os.path.relpath(path, a.project).replace("\\", "/"))
        except OSError as _err:  # 못 읽는 파일은 쓰는 곳 목록에서 빠진다 · 하나도 못 찾으면 바로 아래에서 Stop 으로 알린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("bug_fix:cmd_sites", _err)
            continue
    if not hits:
        raise Stop(f"프로젝트 안에서 「{name}」 을(를) 쓰는 코드 파일을 하나도 찾지 못했습니다", "고칠 함수 · 값의 이름을 정확히 적어 다시 부르십시오(정의하는 곳도 찾혀야 합니다)")
    append(a.project, {"event": "sites", "버그": a.bug, "이름": name, "파일": sorted(hits), "실행 중 부름": dynamic, "이름이 글로 적힌 곳": must + info})
    print(f"「{name}」 을(를) 쓰는 곳 {len(hits)}개 파일을 목록으로 남겼습니다: {' · '.join(sorted(hits))}\n"
          + (f"이름이 글로 적힌 곳(실행 중에 부르는 곳일 수 있음): {' · '.join((must + info)[:8])}\n" if must or info else "")
          + "여러 곳이 함께 쓰는 코드라면 문제가 드러난 자리 하나가 아니라 함께 쓰는 코드에서 한 번에 고칩니다. 실행 중에 정해지는 부름까지 찾았는지는 기계가 못 봅니다.")
    return 0


def _release_if_ready(a, st):
    if st["stopped"] and stopped_now(a.project, st):
        raise Stop(f"버그 {st['id']} 는 연속 {FAIL_LIMIT}번 실패로 멈춰 있습니다",
                   "rethink 로 접근 방법을 다시 본 내용을 남기고 사용자께 알려 논의한 뒤, 사용자 말씀이 오면 다시 부르십시오" + (("\n" + st["held"]) if st.get("held") else ""))
    if st["stopped"]:
        append(a.project, {"event": "release", "버그": a.bug})


def cmd_attempt(a):
    st = _bug(a)
    _release_if_ready(a, st)
    append(a.project, {"event": "attempt", "버그": a.bug, "한 일": _text(a.did, "한 일"), "결과": a.result, "왜": (a.why or "").strip()})
    st = current(a.project)
    if st and st["stopped"]:
        print(_stop_text(st))
    else:
        print(f"시도를 기록했습니다({a.result}). 연속 실패 {st['fails'] if st else 0}번 — {FAIL_LIMIT}번에 닿으면 고치기가 멈춥니다.")
    return 0


def cmd_rethink(a):
    st = _bug(a)
    if not st["stopped"]:
        raise Stop("지금은 멈춘 상태가 아닙니다", f"연속 {FAIL_LIMIT}번 실패로 멈춘 뒤에 접근을 다시 본 내용을 남깁니다")
    text = _text(a.text, "접근 방법 자체를 다시 본 내용")
    if len(text) < MIN_TEXT:
        raise Stop("다시 본 내용이 너무 짧습니다", "무엇이 틀렸다고 보고 어떤 다른 길로 가려는지 한두 문장으로 적어 다시 부르십시오")
    # F18 REQ-H07-55: 접근 방법 자체를 다시 본 글이 방금까지 해 본 시도를 그대로 되풀이한 글이면 받지 않는다(다시 본 것이 아니라 같은 방법을 다시 적은 것)
    squash = lambda t: re.sub(r"[\s\W_]+", "", str(t or "").lower())  # noqa: E731
    mine = squash(text)
    for r in read(a.project):
        tried = squash(r.get("한 일"))
        if r.get("event") == "attempt" and r.get("버그") == a.bug and tried and tried in mine and len(mine) <= len(tried) + 6:
            raise Stop(f"다시 본 내용이 해 본 시도(「{r.get('한 일')}」)를 그대로 되풀이한 글입니다",
                       "접근 방법 자체를 다시 본다는 것은 지금까지의 방법이 왜 안 됐는지와 이번에는 무엇을 다르게 하는지를 적는 것입니다 — 해 본 일과 다른 접근을 한두 문장으로 적어 다시 부르십시오")
    append(a.project, {"event": "rethink", "버그": a.bug, "내용": text})
    print("접근을 다시 본 내용을 남겼고 멈춤이 풀렸습니다. 답에 무엇을 바꿨는지 쉬운 말로 알립니다. 다시 본 것이 충분한지는 기계가 못 봅니다.")
    return 0


# shortcut: 정해 둔 꼴 밖의 흔적은 「확인용 출력의 흔한 표시 글(here · debug · xxx · *** …)을 찍는 줄」 · 디버거 · 주석으로 막아 둔 파이썬 코드(주석 글이 문장으로 읽히면 코드로 세지 않음)만 찾는다 · 표지 없이 남긴 그 밖의 print( 가 디버그용인지 정상 출력인지는 의도 판단이라 기계가 못 가린다, 고칠 때 = 놓친 흔적이 실제로 나올 때 · project.json 의 debug_patterns 로 프로젝트가 꼴을 더할 수 있다
EXTRA_SHAPES = (("표지 없는 확인용 출력", re.compile(r"""\bprint\s*\(\s*[fFrR]?["'](?:here|HERE|debug|DEBUG|xxx|XXX|zzz|ZZZ|test|TEST|\*{2,}|>{2,}|={4,}|-{4,}|!{2,}|#{3,})""")),
                ("ipdb", re.compile(r"\bimport\s+ipdb\b|\bipdb\.set_trace\b")),
                ("console.debug · trace · dir", re.compile(r"\bconsole\.(?:debug|trace|dir)\s*\(")),
                ("traceback.print_stack", re.compile(r"\btraceback\.print_stack\s*\(")))


def _commented_out_code(line):
    """주석 줄의 글이 파이썬 문장(호출 · 대입 · import · return)으로 읽히면 막아 둔 코드다."""
    import ast
    body = line.lstrip().lstrip("#").strip()
    if len(body) < 4 or not re.search(r"[(=]|^(?:import|from|return)\b", body):
        return False
    try:
        tree = ast.parse(body)
    except (SyntaxError, ValueError):  # 파이썬 글로 읽히지 않으면 코드가 아닌 주석 문장으로 보고 흔적으로 세지 않는다(위 shortcut 의 한계)
        return False
    return any(isinstance(n, (ast.Assign, ast.AugAssign, ast.Import, ast.ImportFrom, ast.Return)) or (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)) for n in tree.body)


def _debug_traces(a, st):
    """고치는 동안 더해진 줄 가운데 디버그 꼴 · 임시 표지 → ['경로 N번째 줄(꼴)']"""
    import repo_guard
    from secret_guard import _added
    found = []
    extra = repo_guard._extra_debug(a.project)

    def check(path, num, line):
        if not path or path.lower().endswith(repo_guard.DOC_EXT):
            return
        rel = path.replace("\\", "/")
        if TEMP_MARK.search(line):
            found.append(f"{rel} {num}번째 줄(임시 표지)")
            return
        if line.lstrip().startswith(("#", "//")):
            if rel.endswith(".py") and _commented_out_code(line) and not repo_guard._is_test_file(rel, a.project):
                found.append(f"{rel} {num}번째 줄(주석으로 막아 둔 코드)")
            return
        if not repo_guard._is_test_file(rel, a.project):
            for label, pat in EXTRA_SHAPES:
                if pat.search(line):
                    found.append(f"{rel} {num}번째 줄({label})")
                    return
        for label, pat in repo_guard.DEBUG_ALWAYS + (() if repo_guard._is_test_file(rel, a.project) else tuple(extra)):
            if pat.search(line):
                found.append(f"{rel} {num}번째 줄({label})")
                return

    base = st["base"]
    ok, diff = _git(a.project, "diff", "--no-color", "-U0", base or "HEAD") if base or _git(a.project, "rev-parse", "HEAD")[0] else (False, "")
    if ok:
        for path, num, line in _added(diff):
            check(path, num, line)
        ok2, untracked = _git(a.project, "ls-files", "-o", "--exclude-standard")
        for rel in untracked.splitlines() if ok2 else []:
            full = os.path.join(a.project, rel)
            if rel.startswith(("framework/",)) or not rel.lower().endswith(repo_guard.CODE_SUFFIXES):
                continue
            try:
                with open(full, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        check(rel, n, line)
            except OSError as _err:  # git 이 알려 준 새 파일이 그 사이 사라졌거나 못 읽히면 그 파일의 흔적 검사를 건너뛴다 · 고친 줄은 같은 줄 대조(diff)가 따로 보지만 새 파일은 이 검사만 본다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("bug_fix:_debug_traces", _err)
                continue
    else:  # git 이 없거나 저장이 없으면: 버그를 연 뒤에 고친 코드 파일을 통째로 본다
        began = _dt(st["started"]).timestamp() - 2
        for path in _walk_code(a.project):
            try:
                if os.path.getmtime(path) < began:
                    continue
                with open(path, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        check(os.path.relpath(path, a.project), n, line)
            except OSError as _err:  # git 이 없을 때의 길에서 못 읽는 파일은 검사를 건너뛴다 · 방금 고친 파일이 지워졌다면 볼 코드가 없다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("bug_fix:_debug_traces", _err)
                continue
    return list(dict.fromkeys(found))


HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@(.*)$")
DEF_LINE = re.compile(r"^\s*(?:async\s+def|def|class|(?:export\s+)?(?:async\s+)?function\*?)\s+([A-Za-z_$][\w$]*)")
SKIP_NAMES = {"main", "setUp", "tearDown"}


def _py_functions_at(path, lines):
    """파이썬 파일에서 그 줄 번호들을 품은 가장 안쪽 함수 · 클래스 이름들(문법이 깨졌으면 빈 집합)."""
    import ast
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except (OSError, SyntaxError, ValueError) as _err:  # 함수 설명에 적은 대로 못 읽으면 빈 값을 돌려주고 부르는 쪽이 그 뜻으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("bug_fix:_py_functions_at", _err)
        return set()
    found = set()
    for n in lines:
        best = None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.lineno <= n <= (node.end_lineno or node.lineno):
                if best is None or node.lineno >= best.lineno:
                    best = node
        if best is not None:
            found.add(best.name)
    return found


# shortcut: 파이썬은 문법 트리로 안쪽 함수까지 읽고, 그 밖의 언어는 바뀐 줄 · git 이 붙인 함수 머리 줄에서 정의 이름만 읽는다(안쪽 메서드 · 이름을 글로 만들어 부르는 곳은 못 본다), 고칠 때 = 그런 언어에서 놓친 일이 실제로 나올 때
def touched_functions(project, base):
    """고치는 동안(기준 저장 ~ 지금) 바뀐 시험 아닌 코드 파일의 함수 · 클래스 이름 → {이름: 정의한 파일들}."""
    ok, diff = _git(project, "diff", "--no-color", "-U0", base or "HEAD")
    if not ok:
        return {}
    import repo_guard
    out, path, ranges = {}, None, {}

    def flush():
        if path and not repo_guard._is_test_file(path, project) and path.lower().endswith(repo_guard.CODE_SUFFIXES):
            names = _py_functions_at(os.path.join(project, path), ranges[path]["lines"]) if path.endswith(".py") else set(ranges[path]["names"])
            for n in names:
                out.setdefault(n, set()).add(path)

    for line in diff.splitlines():
        if line.startswith("+++ "):
            flush()
            shown = line[4:].strip()
            path = shown[2:] if shown.startswith("b/") else None
            if path:
                ranges.setdefault(path, {"lines": [], "names": []})
        elif path and (m := HUNK.match(line)):
            start, count = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            ranges[path]["lines"] += list(range(start, start + max(count, 1)))
            d = DEF_LINE.match(m.group(3).strip())
            if d:
                ranges[path]["names"].append(d.group(1))
        elif path and line[:1] in "+-" and not line.startswith(("+++", "---")) and (d := DEF_LINE.match(line[1:])):
            ranges[path]["names"].append(d.group(1))
    flush()
    return {n: sorted(v) for n, v in out.items() if len(n) >= 3 and not n.startswith("__") and not n.startswith("test") and n not in SKIP_NAMES}


def _unsearched(a, st):
    """고친 함수 · 클래스 가운데 다른 코드 파일이 쓰는데도 그 이름으로 쓰는 곳을 찾은 기록(sites)이 이 버그에 없는 것 → [(이름, 쓰는 파일들)]."""
    import repo_guard
    searched = {r.get("이름") for r in read(a.project) if r.get("event") == "sites" and r.get("버그") == st["id"]}
    missing = []
    for name, defined in touched_functions(a.project, st.get("base")).items():
        if name in searched:
            continue
        pattern = re.compile(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])")
        users = []
        for path in _walk_code(a.project):
            rel = os.path.relpath(path, a.project).replace("\\", "/")
            if rel in defined or repo_guard._is_test_file(rel, a.project):
                continue  # 시험 파일은 부르는 곳으로 세지 않는다 — 재현 시험은 고칠 함수를 부르는 것이 당연하다
            try:
                if os.path.getsize(path) <= 1_000_000:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        if pattern.search(f.read()):
                            users.append(rel)
            except OSError as _err:  # 못 읽는 파일은 부르는 곳 목록에서 빠진다 · 일부만 빠진 것은 못 알아보는 한계다(위 sites 검사는 이름마다 한 번 찾은 기록을 요구한다)
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("bug_fix:_unsearched", _err)
                continue
        if users:
            missing.append((name, users))
    return missing


def _definition_pattern(name):
    return re.compile(r"^[ \t]*(?:(?:export[ \t]+)?(?:async[ \t]+)?(?:def|class|function\*?|const|let|var)[ \t]+" + re.escape(name) + r"(?![\w$])|" + re.escape(name) + r"[ \t]*=(?!=))", re.M)


# shortcut: 「함께 쓰는 코드」 는 쓰는 곳 목록(sites)에 오른 이름을 정의하는 파일(def · class · function · const · 맨 앞 대입 줄)로만 읽는다 — 정의를 글로 못 찾는 이름 · 이름을 만들어 부르는 곳은 못 가리고, 고친 곳이 함께 쓰는 코드인지의 뜻은 기계가 못 본다,
# 고칠 때 = 그런 길로 증상 자리만 고친 일이 실제로 나올 때
def _symptom_only(a, st):
    """쓰는 곳 목록의 이름(여러 파일이 씀)을 정의한 파일은 하나도 안 고치고 그 쓰는 파일만 고쳤으면 → (이름, 정의한 파일들, 쓰는 파일들, 고친 쓰는 파일들) · 아니면 None. 목록 가운데 하나라도 정의한 파일을 고쳤으면(함께 쓰는 코드에서 고침) 통과다."""
    import repo_guard
    if not st.get("base"):
        return None
    ok, listed = _git(a.project, "-c", "core.quotepath=false", "diff", "--name-only", st["base"])
    fixed = {n for n in (listed.splitlines() if ok else []) if n.lower().endswith(repo_guard.CODE_SUFFIXES) and not repo_guard._is_test_file(n, a.project)}
    if not fixed:
        return None
    shared = []
    for r in read(a.project):
        if r.get("event") != "sites" or r.get("버그") != st["id"] or not r.get("이름"):
            continue
        files = [f for f in r.get("파일") or [] if not repo_guard._is_test_file(f, a.project)]
        pattern, definers = _definition_pattern(r["이름"]), []
        for f in files:
            try:
                with open(os.path.join(a.project, f), encoding="utf-8", errors="replace") as fh:
                    if pattern.search(fh.read()):
                        definers.append(f)
            except OSError as _err:  # 못 읽는 파일은 정의한 파일 목록에서 빠진다 · 정의 파일을 못 찾으면 아래에서 쓰는 곳만 고친 것으로 다시 판정하지 않고 지나간다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("bug_fix:_symptom_only", _err)
                continue
        if fixed & set(definers):
            return None
        if not definers or len(files) < 2:
            continue
        if fixed & set(files):
            shared.append((r["이름"], definers, files, sorted(fixed & set(files))))
    return shared[0] if shared else None


def cmd_close(a):
    st = _bug(a)
    missing = [n for n, v in (("재현", st["repro"]), ("원인", st["cause"]), ("쓰는 곳 목록", st["sites"])) if v is None]
    if missing:
        raise Stop(f"{' · '.join(missing)} 기록이 없어 닫을 수 없습니다", "재현 → 원인 → 쓰는 곳 목록을 모두 남긴 뒤 고치고 닫습니다")
    _release_if_ready(a, st)  # 세 번 실패로 멈춰 있고 아직 풀리지 않았으면 여기서 멈춘다(다시 본 글 + 그 뒤 사용자 말씀이 있으면 풀림을 적고 이어 간다)
    cause = _text(a.cause, "맞은 원인")
    row = {"event": "close", "버그": a.bug, "맞은 원인": cause, "쓰는 곳 수": len(st["sites"].get("파일") or [])}
    if st["user_only"]:
        row["사용자가 본 고침"] = _text(a.seen_fixed, "사용자가 고쳐진 것을 본 말씀(--seen-fixed)")
        row["시험을 못 남긴 까닭"] = _text(a.no_test_reason, "남는 시험을 못 만든 까닭(--no-test-reason)")
    else:
        test = st["repro"]["시험"]
        if not os.path.isfile(os.path.join(a.project, test)):
            raise Stop(f"재현 시험 파일 {test} 이 없어졌습니다", "고치기 전에는 실패하고 고친 뒤에는 통과하는 시험이 남아 있어야 합니다 — 시험 파일을 되살린 뒤 다시 부르십시오")
        code, tail, took = _run(a.project, st["repro"]["명령"], _seconds(a.project))
        if code != 0:
            raise Stop(f"처음의 재현({st['repro']['명령']})이 여전히 실패하거나 끝나지 않습니다(종료 코드 {code})" + (f": {tail.splitlines()[-1]}" if tail else ""),
                       "고친 뒤에는 그 재현이 통과해야 닫힙니다 — 더 고친 뒤 다시 부르십시오(시도는 attempt 로 남깁니다)")
        weak = weakened_text(a, st)  # G12b REQ-H07-50: 재현 뒤에 시험을 고쳤으면 고친 시험이 고치기 전 코드에서 여전히 실패하는지 대조한다
        if weak:
            raise Stop(weak, "재현 시험을 처음처럼 버그를 잡도록 되돌리거나, 시험을 바꿔야 했다면 바꾼 시험도 버그가 있던 코드에서는 실패하도록 고친 뒤 다시 부르십시오(다른 버그면 이 버그를 drop 으로 버리고 새로 엽니다)")
        row["재현 재실행"] = "통과"
    missing_search = _unsearched(a, st)  # F18 REQ-H07-49: 여러 곳이 함께 쓰는 코드를 고쳤는데 그 부르는 곳을 찾은 기록이 없으면 닫지 않는다
    if missing_search:
        shown = " · ".join(f"「{n}」(쓰는 파일 {len(u)}개: {' · '.join(u[:3])})" for n, u in missing_search[:3])
        raise Stop(f"고친 코드를 다른 파일이 쓰는데 그 부르는 곳을 찾은 기록(sites)이 없습니다: {shown}",
                   f"`{CALL} sites {a.bug} --name <그 이름> --dynamic <살핀 방법>` 으로 이름마다 부르는 곳을 찾아 목록을 남기고, 문제가 드러난 자리 하나가 아니라 함께 쓰는 코드에서 한 번에 고쳤는지 보고 다시 close 합니다")
    symptom = _symptom_only(a, st)  # K7 REQ-H07-49: 쓰는 곳 목록이 있는지만이 아니라 고친 파일이 함께 쓰는 코드(그 이름의 정의 파일)인지 대조한다
    if symptom:
        name, definers, files, fixed = symptom
        raise Stop(f"여러 파일({len(files)}개)이 함께 쓰는 「{name}」 의 정의({' · '.join(definers[:3])})는 그대로인데 쓰는 곳({' · '.join(fixed[:3])})만 고쳤습니다 — 문제가 드러난 자리 하나만 고친 것으로 보입니다",
                   f"함께 쓰는 코드({' · '.join(definers[:3])})에서 한 번에 고칩니다. 버그가 정말 {' · '.join(fixed[:3])} 안의 코드에 있었다면, 거기서 고친 함수 · 클래스 이름으로 "
                   f"`{CALL} sites {a.bug} --name <고친 이름> --dynamic <살핀 방법>` 을 남긴 뒤(그 이름을 정의한 파일이 고친 파일이면 지나갑니다) 다시 close 합니다")
    traces = _debug_traces(a, st)
    if traces:
        raise Stop("고치면서 남긴 디버그 흔적이 있습니다: " + " · ".join(traces[:8]),
                   "디버그 코드와 임시로 넣은 줄(# 임시 표지)을 지운 뒤 다시 부르십시오. 임시로 넣는 줄에는 처음부터 「# 임시」 표지를 달아 두면 이렇게 찾을 수 있습니다")
    append(a.project, row)
    print(f"버그 {a.bug} 를 닫았습니다. 맞은 원인: {cause}\n저장(git commit)할 수 있습니다. 재현 시험 {st['repro'].get('시험', '(사용자 확인)')} 은 남아 있습니다.")
    return 0


def cmd_drop(a):
    """열린 버그를 버린다(회차 끝 리뷰 1 상-1 · 회차 끝 리뷰 2 중-1): 두 걸음이다 — ① `drop <번호> --why <까닭>` 가 버림 요청을 남기고 사용자께 보일 글을 낸다
    ② `drop <번호> --why <까닭> --record <말씀>` 는 그 요청 **뒤**에 하신 마지막 말씀만 받는다(spoken_log.fresh_last · 버그와 상관없는 옛 「네」로는 버려지지 않는다).
    세 번 실패로 멈춘 버그는 접근을 다시 본 글(rethink)이 있어야 버림 요청을 받는다(멈춤을 건너뛰고 닫지 못하게). 버린 버그는 progress.py report 에 「버린 버그」로 나온다."""
    st = _bug(a)
    why = _text(a.why, "버리는 까닭")
    record = (a.record or "").strip()
    if st["stopped"] and not st["rethink_at"]:
        raise Stop("이 버그는 같은 문제를 세 번 실패해 멈춘 상태인데 접근을 다시 본 글(rethink)이 없습니다",
                   f"{CALL} rethink {a.bug} --text <접근 방법 자체를 다시 본 내용> 을 남기고 사용자께 알려 논의한 뒤, 버리기로 하셨으면 그때 버림 요청을 남깁니다(멈춤을 건너뛰고 버리지 않습니다)")
    import spoken_log
    if not record:
        append(a.project, {"event": "drop-ask", "버그": a.bug, "까닭": why, "말씀 번호": spoken_log.latest_n(a.project)})
        print(f"버그 {a.bug} 를 버려도 되는지 사용자께 여쭙는 요청을 남겼습니다(아직 버리지 않았습니다).\n"
              f"사용자께 이대로 쉬운 말로 여쭙습니다 — 「{st['what']}」 버그를 고치지 않고 버려도 될까요? 버리려는 까닭: {why}\n"
              f"사용자가 답하시면 그 말씀을 한 글자도 빼지 말고 `{CALL} drop {a.bug} --why \"{why}\" --record \"<받은 말씀 그대로>\"` 로 남깁니다(이 요청 뒤에 하신 가장 나중 말씀만 받습니다).")
        return 0
    started = (_dt(st["started"]) or datetime.min).replace(microsecond=0)
    asks = [r for r in read(a.project) if r.get("event") == "drop-ask" and r.get("버그") == a.bug and (_dt(r.get("at")) or datetime.min) >= started]
    if not asks:
        raise Stop("이 버그를 버려도 되는지 사용자께 여쭙는 요청이 아직 없습니다",
                   f"먼저 `{CALL} drop {a.bug} --why <까닭>` 로 요청을 남기고(--record 없이), 사용자께 쉬운 말로 여쭌 뒤 받은 말씀을 --record 에 적습니다")
    heard, reason = spoken_log.fresh_last(a.project, record, after_n=asks[-1].get("말씀 번호"))
    if heard is None:
        raise Stop(f"버림 요청 뒤에 받은 말씀이 아닙니다 — {reason}",
                   "버림 요청을 남기고 사용자께 여쭌 다음, 그 뒤 가장 나중에 하신 말씀을 한 글자도 빼지 말고 --record 에 적어 다시 부르십시오(말씀하지 않으셨다면 먼저 여쭙습니다)")
    append(a.project, {"event": "drop", "버그": a.bug, "까닭": why, "말씀": record, "말씀 번호": heard["n"]})
    print(f"버그 {a.bug} 를 버렸습니다(사용자 말씀: {record}). 이제 저장(git commit)할 수 있습니다. 재현 시험 파일을 만들어 두었다면 남길지는 선생님과 정합니다. 버린 버그는 progress.py report 에 「버린 버그」로 나옵니다.")
    return 0


def dropped(project):
    """버린 버그들 [{"버그", "까닭", "말씀"}] — 보고에 반드시 나오게 한다(회차 끝 리뷰 2 중-1)."""
    return [r for r in read(project) if r.get("event") == "drop"]


def cmd_status(a):
    st = current(a.project)
    if st is None:
        print("열려 있는 버그가 없습니다.")
        return 0
    steps = (("재현", st["repro"]), ("사용자가 본 것", st["seen"] if st["user_only"] else True), ("원인", st["cause"]), ("쓰는 곳 목록", st["sites"]))
    print(f"열린 버그 {st['id']}: {st['what']}\n" + " · ".join(f"{n} {'✓' if v else '☐'}" for n, v in steps)
          + f"\n연속 실패 {st['fails']}번" + (" · 멈춤(접근을 다시 보고 사용자와 논의해야 풀림)" if stopped_now(a.project, st) else ""))
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="bug_fix.py")
    sub = p.add_subparsers(dest="cmd")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

    def add(name, *flags, **kw):
        sp = sub.add_parser(name, parents=[common])
        if name != "status":
            sp.add_argument("bug", **({} if name != "status" else {}))
        for flag in flags:
            sp.add_argument(flag, default="")
        return sp
    add("start", "--what")
    r = add("repro", "--test", "--run", "--guide")
    r.add_argument("--user-only", action="store_true")
    r.add_argument("--after-fix", action="store_true")
    add("seen", "--text")
    add("cause", "--scope", "--hypothesis", "--check")
    add("sites", "--name", "--dynamic")
    at = add("attempt", "--did", "--why")
    at.add_argument("--result", required=True, choices=("통과", "실패"))
    add("rethink", "--text")
    add("close", "--cause", "--seen-fixed", "--no-test-reason")
    add("drop", "--record", "--why")
    sub.add_parser("status", parents=[common])
    a = p.parse_args(argv)
    if a.cmd is None:
        sys.stderr.write(USAGE + "\n")
        return 2
    a.seen_fixed = getattr(a, "seen_fixed", "")
    a.no_test_reason = getattr(a, "no_test_reason", "")
    funcs = {"start": cmd_start, "repro": cmd_repro, "seen": cmd_seen, "cause": cmd_cause, "sites": cmd_sites, "attempt": cmd_attempt, "rethink": cmd_rethink, "close": cmd_close, "drop": cmd_drop, "status": cmd_status}
    try:
        return funcs[a.cmd](a)
    except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        print(f"{e.why}\n하실 일(AI): {e.how}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
