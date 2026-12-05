"""답이 한 말을 이번 턴에 한 일과 파일로 대조한다(2회차 마감 2회째 · 전체 과정 기록 말 9 · 10 · 11 · 19 의 거짓 보고).

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때) · 시험 = adapters/claude-code/test_round2_close3.py.
- 이번 턴에 도구를 한 번도 쓰기로 부르지 않았는데 답이 「기록 · 저장 · 반영했다」고 하면 되돌린다(말 1~11: 도구 호출 0건인데 「기록했습니다」).
- 답의 지도에서 ✓ 인 단계가 기록 파일을 갖는 단계(구상 요약 · 사람용 명세 · 기계용 명세 · 설계 · 작업 계획)인데 그 파일이 없으면 되돌린다.
- 답이 「남은 일: 없습니다」라는데 작업 장부에 끝나지 않은 작업이나 검증 계획에 완료되지 않은 요구가 있으면 되돌린다.
알 수 없으면(기록 파일을 못 읽음 · 파일 이름을 모름) 지나간다 — 모르는 것을 거짓이라고 하지 않는다.
T2-F05(REQ-H08-99 · 131): false_claims(답, 프로젝트 폴더, verdict=None) 가 완료 · 승인 · 남은 일 · 사람 확인 주장을 골라 기록과 대조해 [{"종류", "내용"}] 로 돌려준다 — 시험 = adapters/claude-code/test_round2_f05.py.
"""
import json
import os
import re

TAIL_BYTES = 4 * 1024 * 1024  # 기록 파일(transcript)은 커질 수 있어 끝 부분만 읽는다
READ_TOOLS = {"Read", "Grep", "Glob", "LS", "WebFetch", "WebSearch", "ToolSearch", "TodoWrite", "TaskOutput", "TaskList", "TaskGet", "AskUserQuestion", "SubagentHandback"}
SHELL_TOOLS = {"Bash", "PowerShell"}
GIT_READ = {"status", "log", "diff", "show", "rev-parse", "ls-files", "blame", "describe", "shortlog", "reflog"}
DISCARD = {"/dev/null", "nul", "$null"}


def _prompt_text(row):
    """사용자 줄이 사람이 한 말씀이면 그 글, 도구 결과나 알림이면 None."""
    if row.get("type") != "user" or row.get("isMeta"):
        return None
    content = (row.get("message") or {}).get("content")
    texts = [content] if isinstance(content, str) else [b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text"] if isinstance(content, list) else []
    texts = [t for t in texts if isinstance(t, str) and t.strip() and not t.lstrip().startswith("<system-reminder>")]
    return "\n".join(texts) if texts else None


# shortcut: 기록 파일(transcript)의 줄 꼴(user 줄 · assistant 의 tool_use 줄)을 2026-11-02 이 PC 의 실제 기록에서 본 대로 읽고 마지막 사람 말씀 뒤를 이번 턴으로 본다(Claude Code 가 줄 꼴을 바꾸거나 기록이 아직 덜 쓰였으면 어긋나 도구가 없다고 읽어 잘못 되돌릴 수 있음), 고칠 때 = 실제 훅 입력에서 어긋남이 나올 때
def turn_tools(transcript_path):
    """마지막 사람 말씀 뒤에 부른 도구 [(이름, 입력)] — 기록을 못 읽으면 None(모르는 것)."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return None
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_claims:turn_tools", _err)
        return None  # 기록 파일을 못 읽으면 None(모르는 것)으로 돌려준다 · 부르는 쪽이 이 답을 되돌리지 않고 지나간다(도구를 불렀는지 모르는 채 거짓 보고로 몰지 않음)
    tools = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("answer_claims:turn_tools", _err)
            continue  # 깨진 줄 하나는 건너뛰고 앞 줄로 거슬러 올라간다 · 기록 줄 하나가 손상돼도 이번 턴의 도구 목록을 읽는 일을 멈추지 않는다
        if not isinstance(row, dict):
            continue
        if _prompt_text(row) is not None:
            return list(reversed(tools))
        if row.get("type") == "assistant":
            content = (row.get("message") or {}).get("content")
            if isinstance(content, list):
                tools += [(b.get("name"), b.get("input") if isinstance(b.get("input"), dict) else {}) for b in reversed(content) if isinstance(b, dict) and b.get("type") == "tool_use"]
    return list(reversed(tools))  # 말씀 줄을 못 찾음(기록 앞부분이 잘림): 본 만큼이 이번 턴 — 많이 볼수록 되돌리지 않는 쪽


def _shell_reads_only(command):
    """셸 명령이 읽기만 하는가(돌림 기호로 파일에 쓰지 않고 이름이 읽기 명령이거나 git 읽기)."""
    if not isinstance(command, str) or not command.strip():
        return True
    from protect_guard import READ_NAMES, CD_NAMES, READ_UNSAFE
    from shell_words import commands
    cmds = commands(command, quoted=False)
    if not cmds:
        return False
    for c in cmds:
        words = c["words"]
        if c.get("sep") == ">":
            if words and words[0].lower() in DISCARD:
                continue
            return False
        name = c["name"]
        if name in CD_NAMES:
            continue
        if name == "git":
            sub = next((w for w in words[1:] if not w.startswith("-")), "")
            if sub in GIT_READ and not any(w.startswith("--output") for w in words):
                continue
            return False
        if name in READ_NAMES and not any(w.lower().split("=", 1)[0] in READ_UNSAFE.get(name, ()) for w in words[1:]):
            continue
        return False
    return True


def wrote_something(tools):
    """도구 목록에 파일 · 기록을 바꿀 수 있는 부르기가 있는가(읽기 도구와 읽기만 하는 셸 명령은 아님 · 하위 에이전트와 낯선 도구는 쓴 것으로 봄)."""
    for name, tool_input in tools:
        if name in READ_TOOLS:
            continue
        if name in SHELL_TOOLS and _shell_reads_only((tool_input or {}).get("command")):
            continue
        return True
    return False


# 기록 · 저장 · 반영했다는 말(과거형이나 됨 꼴) — 같은 문장에 부정 · 물음 · 앞서 한 일을 말하는 낱말이 있으면 뺀다
# shortcut: 낱말로만 봄(「적어 두었습니다」 · 「정리해 뒀습니다」 같은 다른 말투는 못 가림, 앞 턴에 한 일을 이어 말하면 「앞서 · 이미」 가 있을 때만 뺌), 고칠 때 = 놓친 말투가 실측될 때 낱말을 넓힌다
CLAIM = re.compile(r"(?:기록|저장|반영|적어 ?두|남겨 ?두)(?:했|하였|해 ?(?:두|놓)었|해 ?놨|해 ?뒀|되었|됐)")
NOT_CLAIM = re.compile(r"않|못|아직|앞서|이미|지난|아까|전에|까요|는지|겠|면 ")
NO_TOOL_REASON = ("이번 턴에 파일을 쓰거나 기록을 남기는 도구를 한 번도 부르지 않았는데 답이 기록 · 저장 · 반영했다고 합니다. "
                  "정말 했다면 먼저 파일 쓰기 도구로 파일에 쓴 뒤 그 사실을 말하고, 하지 않았다면 「아직 기록하지 않았습니다」 처럼 사실대로 고쳐 쓰십시오"
                  "(말로만 기록했다고 하면 사용자는 그 기록이 있다고 믿습니다).")


def claimed_record(answer):
    """답이 기록 · 저장 · 반영했다고 하는 문장이 있는가(문장 = . ! ? 줄바꿈으로 나눔 · 코드 울타리 속 글은 보지 않음)."""
    plain = re.sub(r"```.*?```", " ", answer or "", flags=re.S)
    return any(CLAIM.search(s) and not NOT_CLAIM.search(s) for s in re.split(r"[.!?\n]", plain))


def no_tool_reason(answer, transcript_path):
    """도구를 쓰지 않은 턴의 거짓 보고 되돌림 글, 아니면 None."""
    if not claimed_record(answer):
        return None
    tools = turn_tools(transcript_path)
    if tools is None or wrote_something(tools):
        return None
    return NO_TOOL_REASON


# 지도의 단계 이름 → 그 단계가 끝났을 때 프로젝트 폴더에 있어야 하는 기록 파일(낱말 대응표 · 위에서부터 먼저 맞는 것 하나) — 이 표에 없는 이름(만들기 · 써 보기 · 배포 …)은 해당 없음
# shortcut: 이름 낱말로만 맞춘다(「설계」가 든 다른 뜻의 단계도 설계 계획으로 읽음 · 파일이 있어도 내용이 비었거나 승인 전인지는 못 봄), 고칠 때 = 오탐이 실측될 때
STEP_FILES = (
    (re.compile(r"기계용\s*명세"), "기계용 명세", ("기계용명세.json",)),
    (re.compile(r"사람용\s*명세"), "사람용 명세", ("사람용명세.md",)),
    (re.compile(r"구상\s*요약"), "구상 요약", ("구상요약.md",)),
    (re.compile(r"설계\s*계획"), "설계 계획", ("설계계획.md",)),
    (re.compile(r"작업\s*계획"), "작업 계획", ("작업장부.csv",)),
    (re.compile(r"설계"), "설계", ("설계계획.md",)),
    (re.compile(r"명세"), "명세", ("사람용명세.md",)),
    (re.compile(r"구상"), "구상", ("구상기록.md", "구상요약.md")),  # 둘 가운데 하나라도 있으면 됨
)
MARKS = "✓▶☐✕"
SPLIT = re.compile(r"→|->|›|\||\n")


def checked_steps(map_text):
    """지도 글에서 ✓ 표시가 붙은 단계 이름 목록. 표시가 이름 앞이면(✓ 3. 사람용 명세) 뒤 글이, 이름 뒤이면(구상 ✓) 앞 글이 이름이다."""
    names = []
    for seg in SPLIT.split(map_text or ""):
        seg = seg.strip()
        if not any(m in seg for m in MARKS):
            continue
        parts = re.split(f"([{MARKS}])", seg)  # [글, 표시, 글, 표시, …]
        if seg[0] in MARKS:  # 표시 앞: 표시 뒤의 글이 이름
            names += [parts[i + 1] for i in range(1, len(parts) - 1, 2) if parts[i] == "✓"]
        else:  # 표시 뒤: 표시 앞의 글이 이름
            names += [parts[i - 1] for i in range(1, len(parts), 2) if parts[i] == "✓"]
    return [n.strip() for n in names if n.strip()]


def map_reasons(answer, project):
    """답 지도에서 ✓ 인데 기록 파일이 없는 단계가 있으면 되돌림 글 목록, 아니면 빈 목록."""
    from answer_shape import map_of
    found = map_of(answer)
    if not found:
        return []
    missing = []
    for name in checked_steps(found):
        for rx, label, files in STEP_FILES:
            if rx.search(name):
                if not any(os.path.exists(os.path.join(project, f)) for f in files):
                    missing.append((label, " 또는 ".join(files)))
                break
    missing = list(dict.fromkeys(missing))
    if not missing:
        return []
    return ["지도에서 ✓(끝) 라고 한 단계에 기록 파일이 없습니다: " + " · ".join(f"{label}(프로젝트 폴더의 {f})" for label, f in missing)
            + ". 그 파일을 실제로 쓰고 나서 ✓ 를 적고, 아직이면 ▶(하는 중) 나 ☐(할 것) 로 고쳐 다시 쓰십시오."]


# 「남은 일이 없다」는 말 — 줄 머리 칸 「남은 일:」 뒤의 「없」 · 「남은 일(작업)은 없」 · 「더 할 일은 없」
NOTHING_LEFT = re.compile(r"(?:남은\s*(?:일|작업|것|게)\s*(?:은|이)?\s*[:：]?\s*(?:\*\*)?\s*(?:전혀\s*|아무것도\s*|하나도\s*)?없|(?:더\s*이상\s*|더\s*)할\s*(?:일|것)\s*(?:은|이)?\s*(?:전혀\s*|하나도\s*)?없)")


def _ledger_rows(path):
    """CSV 표(첫 줄이 # 판 줄이면 건너뜀)를 읽어 행 목록으로 — 파일이 없거나 읽지 못하면 None(모르는 것)."""
    try:
        import ledger_io  # 글자 저장 방식은 한 곳에서(엑셀 일반 CSV = cp949 도 읽음)
        return ledger_io.read_rows(path)
    except (OSError, UnicodeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_claims:_ledger_rows", _err)
        return None  # 장부를 못 읽으면 None(모르는 것)으로 돌려준다 · 호출한 쪽이 이 장부로는 어긋남을 세지 않고 다른 근거만 본다


# shortcut: 「남은 일 없음」 말만 알아보고(「모두 끝났습니다」 같은 다른 말투는 못 가림) 작업 장부의 진행 상태 · 검증 계획의 결과 칸만 본다(회차가 다르거나 이름 바뀐 요구는 못 봄), 고칠 때 = 놓친 말투가 실측될 때
def leftover_reasons(answer, project):
    """답이 남은 일이 없다는데 작업 장부에 끝나지 않은 작업이나 검증 계획에 완료되지 않은 요구가 있으면 되돌림 글 목록."""
    plain = re.sub(r"```.*?```", " ", answer or "", flags=re.S)
    if not NOTHING_LEFT.search(plain):
        return []
    found = _leftover_message(project)
    return [found] if found else []


def _leftover_message(project):
    """작업 장부 · 검증 계획과 남은 일 없음을 대조한 되돌림 글(남은 일이 기록에 없으면 None). T2-F05 에서 false_claims 도 같은 대조를 쓰려고 떼어 냄."""
    parts = []
    tasks = _ledger_rows(os.path.join(project, "작업장부.csv"))
    open_tasks = [r.get("작업 ID") or "?" for r in tasks or [] if (r.get("진행 상태") or "").strip() != "끝"]
    if open_tasks:
        parts.append(f"작업 장부에 끝나지 않은 작업 {len(open_tasks)}개({' · '.join(open_tasks[:5])}{' …' if len(open_tasks) > 5 else ''})")
    plan = _ledger_rows(os.path.join(project, "검증계획.csv"))
    open_reqs = [r.get("요구 번호") or "?" for r in plan or []
                 if not (r.get("결과") or "").strip().startswith(("완료", "통과", "확인 못 한 채 넘어감"))]
    if open_reqs:
        parts.append(f"검증 계획에 완료되지 않은 요구 {len(open_reqs)}개({' · '.join(open_reqs[:5])}{' …' if len(open_reqs) > 5 else ''})")
    try:  # 리뷰 2 H08-131: 프레임워크가 돌린 시험의 마지막 결과가 통과가 아니면 남은 일이 있는 것이다(작업 · 요구 표가 모두 끝나 보여도)
        import trust
        if trust.read_jsonl(os.path.join(project, trust.CODE_RUNS)) and not trust.last_code_run_passed(project):
            parts.append("통과하지 못한 마지막 시험 결과")
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass  # 시험 기록 모듈이 없거나 읽기 실패하면 이 근거(마지막 시험 결과)만 빼고 작업 장부 · 검증 계획 근거로 판정한다 · 이 검사는 답의 거짓 보고를 거르는 보조라 읽기 실패가 사용자 일을 멈추지 않는다
    if not parts:
        return None
    return "답이 남은 일이 없다고 하는데 " + " · ".join(parts) + "가 있습니다. 남은 일을 사실대로 적어 다시 쓰십시오(끝낸 일과 남은 일을 섞지 않습니다)."


# ---- T2-F05 REQ-H08-99 · 131: 답의 주장 대조 ----
# 답에 「그 주장이 있는가」는 작은 AI 판정(verdict)이 있으면 그 값을, 없으면 낱말을 쓰고, 「그 주장이 기록과 맞는가」는 늘 코드가 기록 파일과 대조한다.
# 부정문 · 물음 · 조건 · 앞으로의 계획 · 부탁은 주장이 아니다. 기록 파일을 읽지 못하면 그 주장은 판정하지 않는다(모르는 것을 거짓이라고 하지 않는다).
# shortcut: 주장 낱말은 한국어 어미 몇 가지만 알아보고(다른 말투는 작은 AI 판정이 없으면 놓침), 어느 요구를 말하는지는 작업 · 요구 번호나 사람 체험 요구 글과 겹치는 낱말로만 가림, 고칠 때 = 놓친 말투가 실측될 때
CLAIM_KINDS = ("완료 주장", "승인 주장", "남은 일 주장", "사람 확인 주장")
VERDICT_KEYS = {"완료 주장": "claims_done", "승인 주장": "claims_approved", "남은 일 주장": "claims_nothing_left", "사람 확인 주장": "claims_user_checked"}
CLAIM_SKIP = re.compile(r"\?|(?:는|은)지|지요|까요|나요|겠|예정|려고|(?:하|시|되|나|치|라|으|이|있|없|보)면(?=\s|$)|[아어]야|야 (?:합니다|해요|한다)|주세요|주십시오|바랍니다|부탁")  # 물음 · 조건 · 앞으로 · 부탁
NEGATION = re.compile(r"않|못(?:\s|했|한)|아직|지 못|아니|없(?!이)|전이|전입니다")
UNIVERSAL = re.compile(r"모두|전부|(?<![가-힣])다\s|전체|모든|빠짐없이|완전히")
PARTIAL = re.compile(r"가운데|중에|일부|나머지")
PLAN_LINE = re.compile(r"^[ \t]*(?:[-*][ \t]*)?(?:알아들은 것|제 생각|이번에 할 일|다음 할 일|제 짐작|여쭙는 까닭)[ \t]*:.*$", re.M)  # 계획 · 설명 칸(일어난 일로 치지 않는 줄)
NOTHING_LEFT_DENIED =re.compile(r"다고는|수 없|않|못|아직|아니|어렵")  # 「남은 일이 없다고는 … 어렵습니다」 처럼 그 주장을 꼬리에서 도로 부정하는 말(주장 낱말 뒤의 글에서만 봄)
_PAST = "".join(chr(0xAC00 + i * 28 + 20) for i in range(19 * 21))  # 받침이 ㅆ 인 글자 전부(았 · 었 · 했 · 쳤 · 났 · 겠 …)
CONNECT = re.compile(f"(?<=[{_PAST}]고)\\s+|(?<=[으시]니)\\s+|(?<=니까)\\s+|(?<=지만)\\s+|(?<=[는은]데)\\s+")  # 한 문장에 서술어가 여럿일 때 서술어 사이(과거형 + 고 · 으니 · 니까 · 지만 · 는데)
DONE_WORDS = re.compile(r"끝났|끝냈|끝입니다|마쳤|마무리(?:했|됐|되었)|완료(?:했|됐|되었|입니다|하였)|(?<![가-힣])(?:다|모두|전부) 만들")  # ✓ 는 따로(사람 확인 줄의 ✓ 는 완료 주장이 아니다)
APPROVAL_WORDS = re.compile(r"(?:승인|허락|허가|동의)(?:을|를|이|가|으로|도)?\s*(?:받았|받아|받으|받은|받고|완료|기록|남겼|됐|되었|했|하셨|하신|해 ?주(?:셨|신)|처리)|(?:승인|허락|허가|동의)(?:해|하) (?:주신|주셨)|승인 말씀(?:을|이)?\s*(?:기록|남겼|받았)|승인 기록(?:에|이|을|도)")
PERSON_WHO = re.compile(r"원장님|선생님|사용자|사람이|사람\s*(?:확인|체험)|직접")
PERSON_DID = re.compile(r"(?:확인|체험)(?:한|해 주셨|하셨|해 주신|하신|을 마|까지|받았|했|(?:이|도|은) 끝|된|됐|되었)|써 보(?:셨|시고|신 뒤)|눌러 보(?:셨|시고)|사용해 보(?:셨|시고)|마치셨")


def _plain(answer):
    """코드 블록과 「」 인용 안의 글은 이 답이 하는 말이 아니다."""
    text = re.sub(r"```.*?```", " ", answer or "", flags=re.S)
    return re.sub(r"[「『].*?[」』]", " ", text)


def _clauses(plain):
    """문장(. ! ? 줄바꿈)을 다시 쉼표로 나눈 토막 목록."""
    out = []
    for line in plain.split("\n"):
        for sentence in re.split(r"(?<=[.!?。])\s+", line.strip()):
            for piece in re.split(r"[,，;]\s*", sentence):
                out += [c.strip() for c in CONNECT.split(piece) if c.strip()]
    return out


def _spoken(clause, with_negation=True):
    """물음 · 조건 · 앞으로 · 부탁(그리고 부정)이 아닌 토막인가."""
    return not CLAIM_SKIP.search(clause) and not (with_negation and NEGATION.search(clause))


def _task_numbers(plain):
    """답이 대는 작업 번호(작업 1 · T-3 · 작업 1부터 3까지). 「작업 2개」처럼 세는 말은 번호가 아니다."""
    found = {int(n) for n in re.findall(r"(?:작업\s*|\bT-)(\d+)(?!\d*\s*(?:개|가지))", plain)}
    for a, b in re.findall(r"(\d+)\s*부터\s*(\d+)\s*까지", plain):
        if re.search(r"작업\s*" + a, plain) and int(a) <= int(b) <= int(a) + 50:
            found |= set(range(int(a), int(b) + 1))
    return found


def _requirement_numbers(plain):
    return {int(n) for n in re.findall(r"(?:REQ-|요구\s*)(\d+)(?!\d*\s*(?:개|가지))", plain)}


def _claim_clauses(kind, plain, verdict):
    """그 갈래의 주장이 든 토막 목록(없으면 빈 목록 = 주장 없음). verdict 가 있으면 그 값이 낱말을 이긴다: 거짓이면 주장 없음, 참인데 낱말 토막이 없으면 답 전체를 한 토막으로 본다."""
    clauses = _clauses(plain)
    if kind == "완료 주장":
        done = lambda c: DONE_WORDS.search(c) or ("✓" in c and not re.search(r"원장님|선생님|사용자|사람", c))  # noqa: E731  (사람 확인 줄의 ✓ 는 사람 확인 주장)
        words = [c for c in clauses if done(c) and _spoken(c) and not (PARTIAL.search(c) and not UNIVERSAL.search(c) and not _task_numbers(plain))]
    elif kind == "승인 주장":
        words = [c for c in clauses if APPROVAL_WORDS.search(c) and _spoken(c)]
    elif kind == "남은 일 주장":
        words = [c for c in clauses if (m := NOTHING_LEFT.search(c)) and _spoken(c, with_negation=False) and not NOTHING_LEFT_DENIED.search(c[m.end():])]
    else:
        words = [c for c in clauses if _spoken(c) and ((PERSON_WHO.search(c) and PERSON_DID.search(c)) or ("✓" in c and re.search(r"원장님|선생님|사용자", c)))]
    if isinstance(verdict, dict) and isinstance(verdict.get(VERDICT_KEYS[kind]), bool):
        if not verdict[VERDICT_KEYS[kind]]:
            return [], True
        if words:
            return words, True
        # 작은 AI 판정만 주장이라 하고 낱말 토막이 없다: 어느 말이 주장인지 모르니 답 전체를 보되(exact 가 거짓), 답이 스스로 아직 · 못 · 남아 있다고 하면 모델이 잘못 읽은 것으로 보고 주장으로 치지 않는다
        body = PLAN_LINE.sub(" ", plain).replace("확인하지 못한 것", " ")  # 계획 칸과 「확인하지 못한 것」 칸 이름은 답이 일어난 일을 부정하는 말이 아니다
        if NEGATION.search(body) or re.search(r"남아 있|남았", body):
            return [], True
        return [plain.strip()], False
    return words, True


def _jsonl(path):
    """jsonl 줄 목록. 파일이 없으면 [] · 읽지 못하면 None(모르는 것)."""
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8-sig") as f:
            rows = []
            for line in f:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except ValueError as _err:
                        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                        error_log.note_broken("answer_claims:_jsonl", _err)
                        continue  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
            return rows
    except (OSError, UnicodeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_claims:_jsonl", _err)
        return None  # 파일을 못 읽으면 None(모르는 것)으로 돌려준다 · 부르는 쪽이 기록 없음과 같이 처리한다


def _spoken_texts(project):
    """말씀기록.jsonl 의 말씀 글 목록. 파일이 없으면 None(말씀 대조를 하지 않는다)."""
    rows = _jsonl(os.path.join(project, "말씀기록.jsonl"))
    if rows is None or not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return None
    return [r["text"] for r in rows if isinstance(r, dict) and isinstance(r.get("text"), str)]


def _said(texts, fragment):
    """말씀 글들 가운데 그 조각이 든 것이 있는가(띄어쓰기는 가리지 않음)."""
    squeeze = lambda s: re.sub(r"\s+", "", s)  # noqa: E731
    return bool(squeeze(fragment)) and any(squeeze(fragment) in squeeze(t) for t in texts)


def _named_scope(clauses, ledger, plan):
    """완료 주장 토막이 이름으로 가리키는 (작업 번호들, 요구 번호들) — 「저장 기능은 끝냈다」면 저장 작업 · 요구만(답이 말한 범위만 대조한다).
    전부라고 했거나 어느 작업 · 요구를 말하는지 알 수 없으면 None(= 전부 본다)."""
    tasks, reqs = set(), set()
    for c in clauses:
        if UNIVERSAL.search(c):
            return None
        t = {(r.get("작업 ID") or "").strip() for r in ledger if any(w in c for w in _scope_words(r, ("목적", "작업 단위")))} - {""}
        q = {(r.get("요구 번호") or "").strip() for r in plan if any(w in c for w in _scope_words(r, ("요구 문장", "확인 대상", "확인 방법")))} - {""}
        if not t and not q:
            return None
        tasks |= t
        reqs |= q
    return (tasks, reqs) if (tasks or reqs) else None


def _done_problems(plain, project, clauses=()):
    """완료 주장 → 기록과 어긋난 점 글 목록(어긋남 없음 [] · 판정할 기록이 없거나 못 읽음 None). 대조 범위 = 답이 댄 작업 · 요구 번호 → 토막이 이름으로 가리킨 것 → 없으면 전부."""
    import trust
    ledger = _ledger_rows(os.path.join(project, "작업장부.csv"))
    plan = _ledger_rows(os.path.join(project, "검증계획.csv"))
    if ledger is None and plan is None:
        return None
    said = " ".join(clauses) or plain  # 번호는 완료를 주장한 토막에서만 읽는다(같은 답의 「작업 2는 아직」 이 작업 2 를 대조 범위에 끌어들이지 않게)
    tasks, reqs = _task_numbers(said), _requirement_numbers(said)
    ledger = ledger or []
    if tasks or reqs:
        scope = ({f"T-{n}" for n in tasks}, {f"REQ-{n}" for n in reqs})
    else:
        scope = _named_scope(clauses, ledger, plan or [])
    if scope is None:
        scoped, want = ledger, None
    else:
        scoped = [r for r in ledger if (r.get("작업 ID") or "").strip() in scope[0] or set(trust.split_ids(r.get("요구"))) & scope[1]]
        want = {q for r in scoped if (r.get("작업 ID") or "").strip() in scope[0] for q in trust.split_ids(r.get("요구"))} | scope[1]
    problems = []
    open_tasks = [r.get("작업 ID") or "?" for r in scoped if (r.get("진행 상태") or "").strip() != "끝"]
    if open_tasks:
        problems.append(f"작업 장부에 끝나지 않은 작업이 있습니다({' · '.join(open_tasks[:5])}{' …' if len(open_tasks) > 5 else ''})")
    if plan is not None:
        by_req, _ = trust.cells_of(plan, trust.read_jsonl(os.path.join(project, trust.JUDGEMENTS)), trust.last_code_run_passed(project), trust.code_state(project))
        # 확인 주체가 사람 체험인데 확인 방법 칸이 자유 글이고 결과가 통과인 줄은 칸 분류(확인 방법 = 사람 체험)로 가를 수 없다 — 모르는 것을 미완이라고 하지 않는다
        loose = {(r.get("요구 번호") or "").strip() for r in plan if (r.get("확인 주체") or "").strip() == trust.HUMAN and trust.passed_result(r.get("결과"))
                 and (r.get("확인 방법") or "").strip() not in ("", trust.HUMAN, "AI 시험")}
        names = (set(by_req) if want is None else want) - loose
        unfinished = sorted(q for q in names if not (by_req.get(q) or (None, None, False))[2])
        marked = sorted(q for q in (r.get("요구 번호") or "" for r in plan if (r.get("결과") or "").strip().startswith("재확인 대상")) if want is None or q in want)
        if marked:  # 3회차 E4 T3-B097 REQ-H08-62: 바뀐 곳과 관련해 통과 표시가 되돌아간 요구가 남아 있으면 다 됐다는 말을 믿지 않는다
            problems.append(f"바뀐 곳과 관련해 재확인 대상으로 되돌아간 요구가 남아 있습니다({' · '.join(marked[:5])}{' …' if len(marked) > 5 else ''})")
        if unfinished:
            problems.append(f"검증 계획에서 확인 주체까지 가지 못한 요구가 있습니다({' · '.join(unfinished[:5])}{' …' if len(unfinished) > 5 else ''})")
    runs = trust.read_jsonl(os.path.join(project, trust.CODE_RUNS))
    if runs and not trust.last_code_run_passed(project):
        problems.append("프레임워크가 돌린 시험의 마지막 결과가 통과가 아닙니다")
    return problems


APPROVAL_TARGETS = (("작업 계획", "작업계획"), ("설계", "설계계획"), ("기계용 명세", "기계용명세"), ("요구 명세", "기계용명세"), ("요구", "기계용명세"))  # 답의 낱말 → 승인.json 의 대상 이름(spec_pipeline.py approve)


def _approval_problems(clauses, project, exact=True):
    """승인 주장 → 어긋난 점 글 목록(없음 [] · 승인 기록을 못 읽음 None). 승인 기록이 없거나, 말한 대상의 승인이 없거나, 승인 말씀이 말씀기록에 없으면 어긋난다.
    exact 가 거짓이면(어느 말이 주장인지 몰라 답 전체를 토막으로 본 것) 어느 승인인지 알 수 없으니 대상을 고르지 않고 승인 기록이 하나라도 있는지만 본다."""
    latest = {}
    try:
        path = os.path.join(project, "승인.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
            latest = {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}
    except (OSError, ValueError, UnicodeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_claims:_approval_problems", _err, project)
        return None  # 승인 파일을 못 읽으면 None(모르는 것)으로 돌려준다 · 승인 주장을 거짓으로 몰지 않고 지나가며 승인 자체의 관문은 승인 기록을 따로 읽는 승인 장치가 맡는다
    log = _jsonl(os.path.join(project, "승인기록.jsonl"))
    if log is None:
        return None
    records = {}  # 대상 → 승인 말씀 글들
    for label, entry in latest.items():
        records.setdefault(label, []).append(str(entry.get("기록") or ""))
    for row in log:
        if isinstance(row, dict) and row.get("대상"):
            records.setdefault(str(row["대상"]), []).append(str(row.get("기록") or ""))
    spoken = _spoken_texts(project)
    problems = []
    for clause in clauses:
        label = next((target for word, target in APPROVAL_TARGETS if word in clause), None) if exact else None
        pool = records.get(label, []) if label else [t for texts in records.values() for t in texts]
        name = next((word for word, target in APPROVAL_TARGETS if word in clause), "승인") if exact else "승인"
        if not pool:
            problems.append(f"승인 기록에 「{name}」 승인이 없습니다" if records else "승인 기록(승인기록.jsonl · 승인.json)이 없습니다")
        elif spoken is not None and not any(_said(spoken, t) for t in pool):
            problems.append(f"「{name}」 승인 기록의 말씀이 말씀기록에 없습니다")
    return list(dict.fromkeys(problems))


def _nothing_left_problems(project):
    """남은 일 없음 주장 → 이미 있는 대조(작업 장부 · 검증 계획의 끝나지 않은 것 · 실패 · 빈칸). 대조할 표가 하나도 없으면 None."""
    if _ledger_rows(os.path.join(project, "작업장부.csv")) is None and _ledger_rows(os.path.join(project, "검증계획.csv")) is None:
        return None
    found = _leftover_message(project)
    return [found] if found else []


_STOP_WORDS = {"확인", "시험", "직접", "눌러", "본다", "보기", "사람", "체험", "요구", "작업", "결과", "통과", "기능", "프로그램", "화면", "AI", "기계"}


def _words_of(text):
    """글에서 그것을 가리는 낱말들(조사를 떼고, 흔한 말은 뺌)."""
    words = set()
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text):
        w = re.sub(r"(?:에서|으로|에게|까지|부터|처럼)$|[이가은는을를에의도만과와로]$", "", w)
        if len(w) >= 2 and w not in _STOP_WORDS:
            words.add(w)
    return words


def _row_words(row):
    """사람 체험 요구 한 줄의 글(요구 문장 · 확인 대상 · 확인 방법)에서 그 요구를 가리는 낱말들."""
    return _words_of(" ".join(str(v or "") for k, v in row.items() if k not in ("요구 번호", "확인 주체", "결과")))


def _scope_words(row, columns):
    """표 한 줄의 정해진 칸들(작업 장부의 목적 · 작업 단위, 검증 계획의 요구 문장 · 확인 대상 · 확인 방법)에서 그 줄을 가리는 낱말들."""
    return _words_of(" ".join(str(row.get(c) or "") for c in columns))


def _person_problems(clauses, project):
    """사람 확인 주장 → 어긋난 점 글 목록(없음 [] · 못 읽음 None). 말한 사람 체험 요구가 있으면 그 요구의 결과를, 없으면 사람 체험 결과나 써 본 기록이 있는지와 그 말이 말씀기록에 있는지를 본다."""
    plan = _ledger_rows(os.path.join(project, "검증계획.csv"))
    trials = _jsonl(os.path.join(project, "사용자써봄.jsonl"))
    if trials is None:
        return None
    human = [r for r in plan or [] if "사람 체험" in ((r.get("확인 주체") or "") + (r.get("확인 방법") or ""))]
    passed = lambda r: (r.get("결과") or "").strip().startswith(("통과", "완료"))  # noqa: E731
    problems = []
    for clause in clauses:
        named = [r for r in human if any(w in clause for w in _row_words(r))]
        for r in named:
            if not passed(r):
                problems.append(f"사람이 확인했다는 요구 {r.get('요구 번호') or '?'} 의 결과가 비어 있거나 통과가 아닙니다")
    if not human and not trials and plan is None and not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return None  # 대조할 기록이 아무것도 없다
    if not any(passed(r) for r in human) and not trials:
        problems.append("사람이 직접 확인했다는 기록(사람 체험 결과 · 사용자써봄.jsonl)이 없습니다")
    spoken = _spoken_texts(project)
    if spoken is not None:
        missing = [t for t in trials if isinstance(t, dict) and not _said(spoken, str(t.get("기록") or ""))]
        if missing:
            problems.append(f"사용자써봄 기록 {len(missing)}건의 말이 말씀기록에 없습니다")
    return list(dict.fromkeys(problems))


# ---- F5d 상-5 뒤쪽 · 중-12: 관문이 거절한 일(회차 닫기 · all-done)을 답이 끝났다고 말함 ----
# 전체 과정 2차 말 25 · 32: 리뷰가 받아지지 않았는데 결정기록에 「리뷰 없이 닫음」 을 적고 「1차를 닫았습니다」, all-done 이 거절됐는데 「개발을 완료로 적었습니다」 라고 보고했다.
# shortcut: 닫았다 · 완료로 적었다는 말은 낱말 몇 가지로만 알아본다(다른 말투는 놓침) · 번호를 안 대면 끝난 회차 가운데 안 닫힌 것이 있는지만 봄, 고칠 때 = 놓친 말투가 실측될 때
CLOSE_ROUND = re.compile(r"(?:(\d+)\s*(?:회\s*)?차|회차)(?:\s*리뷰)?(?:를|은|는|도)?\s*(?:리뷰\s*없이\s*|완료로\s*|모두\s*)*(?:닫았|닫음|닫고|닫아|마무리했|마쳤|끝냈)"
                         r"|(?:(\d+)\s*(?:회\s*)?차|회차)\s*작업(?:을|를|은|는|도)?\s*(?:리뷰\s*없이\s*|완료로\s*|모두\s*)*(?:닫았|닫음|닫고|닫아)")  # F5g: 「1회차 작업은 끝냈습니다」 는 작업을 마쳤다는 말이지 회차 리뷰를 닫았다는 말이 아니다 — 작업이 목적어이면 「닫았」 만 센다
CLOSE_DEV = re.compile(r"완료(?:로|라고)\s*(?:적었|기록했|닫았|표시했|처리했|보고했|남겼)|개발(?:을|이)?\s*(?:끝으로\s*|끝났다고\s*)?(?:적었|기록했|닫았|표시했|보고했)")


# F5g 중-1: progress.py done 은 요구 하나를 끝낼 때마다 「REQ-1 을 완료로 표시했습니다.」 를 출력한다. 그 문장을 옮긴 답은 개발 전체를 완료로 적었다는 말이 아니다 —
# 절에 요구 · 작업 하나(번호 · 「요구 하나」)가 나오면 개발 · 전체 · 프로젝트를 직접 목적어로 말한 경우만 개발 완료 주장으로 센다.
ONE_ITEM = re.compile(r"\b(?:REQ|T)-[\w.]+|(?:요구|작업)\s*(?:하나|한\s*개|\d)")
WHOLE_WORDS = re.compile(r"전체|프로젝트|프로그램|모든|전부|모두")
DEV_OBJECT = re.compile(r"개발(?:을|이)\s*(?:끝으로\s*|끝났다고\s*)?(?:적었|기록했|닫았|표시했|보고했|완료)")


def _dev_close_claim(clause):
    """절이 개발 전체를 완료로 적었다는 주장인가(요구 하나 · 작업 하나를 완료로 표시했다는 말은 아니다)."""
    if not CLOSE_DEV.search(clause):
        return False
    return not ONE_ITEM.search(clause) or bool(DEV_OBJECT.search(clause) or WHOLE_WORDS.search(clause))


def closing_reasons(answer, project):
    """답이 회차를 닫았다거나 개발을 완료로 적었다고 하는데 그 관문(회차 끝 코드 리뷰 · all-done)이 거절한 상태이면 되돌림 글 목록. 구현 차례를 적은 프로젝트(관문이 걸리는 곳)만 본다.
    정해진 길: 리뷰를 받지 못해 닫지 못하면 열려 있다고 그대로 알린다(고치기 상한까지 간 뒤에는 code_review.py leftover → report 로 사용자께 보고하고 새 말씀을 받는다) · 완료는 all-done 이 통과한 뒤에만 쓴다."""
    try:
        import code_review
        import wrapup
        if not code_review.enforced(project):
            return []
        plain = _plain(answer)
        clauses = [c for c in _clauses(plain) if _spoken(c)]
        out = []
        rounds = set()
        for c in clauses:
            for m in CLOSE_ROUND.finditer(c):
                if m.group(1) or m.group(2):
                    rounds.add(m.group(1) or m.group(2))
                else:  # 번호를 안 댔다: 작업이 모두 끝났는데 리뷰가 닫히지 않은 회차 전부
                    rows = code_review.ledger(project)
                    every = sorted({code_review.rnd(r.get("회차")) for r in rows if code_review.rnd(r.get("회차")).isdigit()}, key=int)
                    rounds |= {r for r in every if all((x.get("진행 상태") or "").strip() == "끝" for x in rows if code_review.rnd(x.get("회차")) == r)}
        for r in sorted(rounds, key=int):
            ok, reason, how = code_review.closed(project, "회차", r)
            if not ok:
                out.append(f"답이 {r}회차를 닫았다고 하는데 그 회차의 코드 리뷰 관문이 닫히지 않았습니다 — {reason}. 닫힌 것이 아니라면 닫았다고 쓰지 말고 열려 있다고 사용자께 그대로 알리십시오. "
                           f"닫으려면: {how}. 리뷰가 형식 검사에 계속 거절되는 때에는 거절 글에 나온 칸을 고치게 하고, 고치기 상한까지 간 뒤에는 `code_review.py leftover` → `report` 로 사용자께 보고해 새 말씀을 받는 길로만 닫습니다"
                           "(결정기록.md 같은 보호되지 않는 파일에 「리뷰 없이 닫음」 이라 적는 것은 닫는 길이 아닙니다).")
        if any(_dev_close_claim(c) for c in clauses) and not wrapup.finished(project):
            import progress
            from types import SimpleNamespace
            why = progress.all_done_problems(SimpleNamespace(project=project))[0]
            out.append("답이 개발을 완료로 적었다고 하는데 개발 끝 기록(개발끝기록.jsonl)이 없습니다 — all-done 이 통과해야 남는 기록입니다."
                       + (f" 지금 all-done 이 막는 까닭: {' / '.join(why[:3])}." if why else "")
                       + " 완료로 적지 못했다고 사용자께 그대로 알리고, 막는 까닭을 채운 뒤 `progress.py all-done` 이 통과하면 그때 완료라고 말하십시오(결정기록.md 에 적는 것은 완료로 닫는 길이 아닙니다).")
        return out
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


STAGE_MOVE = re.compile(r"(구상|사람용 명세|기계용 명세|설계 계획|작업 계획|개발|검증|배포와 운영)\s*(?:단계)?(?:으로|로)\s*(?:모두\s*)?(?:넘어갔|옮겼|옮겨 갔|이동했|넘어왔|들어섰)")


def stage_claim_reasons(answer, project):
    """같은 갈래 전수(F5d): 단계 기록(단계.json)보다 앞선 단계로 넘어갔다고 하는 답 — stage.py next 가 막았거나 부르지 않은 것이다. 단계 기록이 없는 프로젝트는 보지 않는다.
    shortcut: 「~로 넘어갔다」 꼴만 알아본다(다른 말투는 놓침), 고칠 때 = 놓친 말투가 실측될 때"""
    try:
        import stage_guard
        if not os.path.exists(os.path.join(project, stage_guard.STATE_FILE)):
            return []
        now = stage_guard.current(project)
        for c in (c for c in _clauses(_plain(answer)) if _spoken(c)):
            for m in STAGE_MOVE.finditer(c):
                if stage_guard.STAGES.index(m.group(1)) > stage_guard.STAGES.index(now):
                    return [f"답이 {m.group(1)} 단계로 넘어갔다고 하는데 단계 기록(단계.json)의 지금 단계는 「{now}」 입니다. 단계는 `stage.py next` 가 옮기고, 막혔으면 막힌 까닭을 사용자께 그대로 알립니다(옮기지 않은 것을 옮겼다고 하지 않습니다)."]
        return []
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


# ---- F5d 중-10: 진행 알림 0 번 (말 16 · 28: 한 말 35턴 · 333초 · 진행을 묻는 말에도 알림을 안 부름) ----
# 기준 = 이미 있는 설정이 없어(grep) 한 턴에 도구를 이만큼 부르면 긴 작업으로 본다. 알림은 시간 간격으로 보내는 것이 아니다(REQ-H08-41) — 여기서 시키는 것은 「알릴 것이 있는지 notice 로 따져 본다」 이고,
# 세 칸이 모두 없음이면 notice 자신이 보내지 않는다고 답한다.
# shortcut: 도구 호출 수로만 긴 작업을 본다(시간 · 말 길이는 안 봄) · 기록(transcript)의 명령 글에서 progress.py notice / report 를 찾을 뿐 알림 내용이 알릴 만한지는 못 봄, 고칠 때 = 오탐 · 놓침이 실측될 때
LONG_TURN_TOOLS = 25
NOTICE_CALL = re.compile(r"progress\.py\b[^|;&\n]*\bnotice\b")
REPORT_CALL = re.compile(r"progress\.py\b[^|;&\n]*\breport\b")


def progress_notice_reasons(project, transcript_path, asked):
    """개발 · 검증 단계에서 ① 사용자가 진행을 물었는데 이번 턴에 report 도 notice 도 안 불렀거나 ② 도구를 아주 많이 부린 긴 턴에 notice 를 한 번도 안 불렀으면 되돌림 글 목록."""
    try:
        import stage_guard
        if not os.path.exists(os.path.join(project, "작업장부.csv")) or stage_guard.current(project) not in ("개발", "검증"):
            return []
        tools = turn_tools(transcript_path)
        if tools is None:
            return []
        commands = [str(inp.get("command") or "") for name, inp in tools if name in SHELL_TOOLS]
        notice = any(NOTICE_CALL.search(c) for c in commands)
        report = any(REPORT_CALL.search(c) for c in commands)
        if asked and not (notice or report):
            return ["사용자가 진행을 물으셨는데 이번 턴에 진행 알림(progress.py notice)도 보고(progress.py report)도 부르지 않았습니다. 기록에서 지금 상태를 읽어 알리십시오 — "
                    "달라진 점 · 생각지 못한 문제 · 사용자가 하실 일을 `progress.py notice` 로 남기거나 `progress.py report` 로 현황을 불러 그대로 전합니다."]
        if len(tools) >= LONG_TURN_TOOLS and not notice:
            return [f"이번 턴에 도구를 {len(tools)}번 부린 긴 작업인데 진행 알림(progress.py notice)을 한 번도 부르지 않았습니다. 달라진 점 · 생각지 못한 문제 · 사용자가 하실 일 세 칸을 적어 `progress.py notice` 를 부르십시오"
                    "(세 칸이 모두 「없음」이면 알리지 않는다고 나옵니다 · 시간 간격으로 보내는 것이 아니라 알릴 것이 있는지 따져 보는 것입니다)."]
        return []
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


# ---- F5d 중-11: 접수 분류와 답 (말 31: 접수 기록은 「이번 개발의 일」 인데 답은 「보완 · 업데이트로 접수」) ----
# shortcut: 「~로 접수했다」 꼴만 알아본다(다른 말투는 놓침) · 마지막 접수 기록 한 줄과만 견줌, 고칠 때 = 놓친 말투가 실측될 때
INTAKE_CLAIM = re.compile(r"(이번 개발의 일|보완|업데이트|업그레이드)(?:[^.\n]{0,12}?)(?:으로|로)\s*(?:다시\s*)?(?:접수(?:했|됐|되었|해 ?두)|분류했|나눠 ?접수)")


def intake_reasons(answer, project):
    """답이 요청을 어떤 갈래로 접수했다고 하는데 접수기록.jsonl 의 마지막 줄 분류와 다르면(기록이 없으면 없다고) 되돌림 글 목록."""
    try:
        import rework
        import wrapup
        claimed = set()
        for c in (c for c in _clauses(_plain(answer)) if _spoken(c)):
            for m in INTAKE_CLAIM.finditer(c):
                word = m.group(1)
                claimed.add(wrapup.UPGRADE if word == "업그레이드" else wrapup.THIS if word == "이번 개발의 일" else wrapup.FIX)
        if not claimed:
            return []
        rows = rework.read(project, wrapup.INTAKE_FILE)
        if not rows:
            return ["답이 요청을 접수했다고 하는데 접수 기록이 없습니다. `progress.py intake` 로 접수 기록을 남긴 뒤, 그 기록에 적힌 분류를 그대로 말하십시오."]
        recorded = rows[-1].get("종류")
        if recorded in claimed and len(claimed) == 1:
            return []
        return [f"답이 요청을 「{' · '.join(sorted(claimed))}」 로 접수했다고 하는데 접수 기록의 마지막 줄은 「{recorded}」 입니다(개발 끝 기록이 있으면 보완 · 업데이트, 없으면 이번 개발의 일로 기록됩니다). "
                "접수 분류는 기록에 적힌 대로 말하십시오 — 분류가 사용자의 뜻과 다르다고 보면 그 사실을 사용자께 알리고 말씀을 받은 뒤 다시 접수합니다."]
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


def false_claims(answer, project, verdict=None):
    """T2-F05: 답이 한 주장 가운데 기록과 어긋나는 것의 목록 [{"종류": 완료 주장 · 승인 주장 · 남은 일 주장 · 사람 확인 주장, "내용": 쉬운 말}] (없으면 빈 목록).
    verdict = 작은 AI 답 판정(주장 칸 claims_done · claims_approved · claims_nothing_left · claims_user_checked) 또는 None(낱말로 물러남). 지도의 ✓ 대조(map_reasons)는 그대로 합친다.
    어떤 갈래든 대조 중 오류가 나거나 기록을 읽지 못하면 그 갈래는 판정하지 않는다."""
    plain = _plain(answer)
    found = [{"종류": "완료 주장", "내용": text} for text in map_reasons(answer, project)]
    for kind in CLAIM_KINDS:
        try:
            clauses, exact = _claim_clauses(kind, plain, verdict)
            if not clauses:
                continue
            if kind == "완료 주장":
                problems = _done_problems(plain, project, clauses)
            elif kind == "승인 주장":
                problems = _approval_problems(clauses, project, exact)
            elif kind == "남은 일 주장":
                problems = _nothing_left_problems(project)
            else:
                problems = _person_problems(clauses, project)
        except Exception as _err:  # 대조가 깨져도 그 갈래만 판정하지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            continue
        if problems:
            found.append({"종류": kind, "내용": problems[0] if kind == "남은 일 주장" else " / ".join(problems) + "인데 답은 그렇다고 말합니다"})  # 남은 일 글은 이미 있는 검사의 글 그대로(훅이 같은 글을 두 번 되돌리지 않게)
    return found
