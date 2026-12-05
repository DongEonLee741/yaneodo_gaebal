"""사용자 결정 관문 — 결정 요청을 거르고 「네」만 이어지는 것을 센다(T2-B010 REQ-H01-43 · 44 · 45 · 47 · 핵심 · 도구에 묶이지 않음 · 파이썬 표준 라이브러리만).

결정을 요청하는 것은 다섯 영역(사용자 경험 · 비용 · 데이터와 개인정보 · 운영 · 되돌리기 어려움)에 해당하거나 이미 정한 결정을 바꿀 때뿐이다.
그 밖의 사안은 AI 가 정하고 「제가 정한 것」 한 줄로 보고한다. 명세가 사용자에게 정하도록 한 것(구상 단계의 확정 · 탐색 질문 등)도 여쭙는 까닭으로 인정한다. 부르는 곳 = adapters/claude-code/stop_hook.py(답 끝) · prompt_hook.py(말씀).
시험 = adapters/claude-code/test_round2_d4.py. .
"""
import datetime
import json
import os
import re

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
YES_FILE = "네연속.json"
YES_LIMIT = 4  # 「네」만 세 번 넘게 = 네 번째에 점검 알림
AREAS = ("사용자 경험", "비용", "데이터와 개인정보", "운영", "되돌리기 어려움")
ALREADY = "이미 정한 결정"
SPEC_ASKED = "명세가 사용자에게 정하도록 한 것"  # 구상 단계의 확정 · 탐색 질문처럼 명세가 사용자에게 정하도록 한 것도 여쭙는 까닭이다


PERMISSION_ASKED = "관문이 사용자 허락을 요구한 일"  # 4회차 F5e 중-7: 막는 글이 사용자 허락을 받으라고 한 일(보호된 시험 파일 고치기 등)을 여쭙는 것도 까닭이다 — 시도기록의 막힘 기록이 증거여야 한다
ATTEMPTS = "시도기록.jsonl"  # core/repeat_guard.py 가 막힌 시도를 적는 기록(허락을 받으라고 한 막힘에는 「허락 필요」 칸이 붙는다)
PERMISSION_HOURS = 24


ASK_LINE = re.compile(r"^[ \t>*\-「]*결정 요청\s*:」?", re.M)  # 「…:」 낫표 꼴도 칸으로 읽는다(D6 실측)
ASK_WORDS = ("정할까요", "고를까요", "할까요", "하시겠습니까", "어느 쪽", "정해 주")
QUESTION = re.compile(r"[^?\n]*\?")


# shortcut: 판정이 없을 때(꺼짐 · 실패 · 시간 넘김) 결정 요청을 낱말로 알아봄(「바꿀까요?」 · 「어떤 것이 좋으세요?」 · 물음표 없는 「정해 주세요.」는 놓침), 고칠 때 = 판정이 흔들리거나 비용이 부담될 때 판정 방식을 다시 정한다(adapters/claude-code/limits.md)
def asks_decision(answer, verdict=None):
    """결정 요청인가: 줄 머리의 「결정 요청:」 칸이 있으면 참. 아니면 작은 AI 판정(core/ai_judge.py · 2회차 D13 후속)이 있으면 그 값,
    판정이 없으면 물음표로 끝나는 문장에 고르기 · 정하기 낱말이 있는가."""
    answer = answer or ""
    if ASK_LINE.search(answer):
        return True
    if verdict is not None:
        return verdict["asks_decision"]
    return any(w in q for q in QUESTION.findall(answer) for w in ASK_WORDS)


REASON_LINE = re.compile(r"^[ \t>*\-「]*여쭙는 까닭\s*:」?(.*)$", re.M)


PERMISSION_WORDS = re.compile(r"허락|고쳐|고치|수정|바꿔|바꾸|바꿀|변경|지워|지우|삭제|풀어|열어|승인|동의|해도\s*(?:될|됩|괜찮|좋)")


def _asking_sentences(answer):
    """답에서 「여쭙는 까닭:」 줄을 뺀 글의 물음표 문장들(F5g 중-5: 까닭 줄은 막힌 파일 이름을 담으므로 그 줄의 이름은 세지 않는다)."""
    return [q for q in QUESTION.findall(REASON_LINE.sub("", answer or "")) if q.strip()]


# shortcut: 질문 문장에 막힌 파일 이름과 허락 낱말(고쳐 · 수정 · 허락 …)이 함께 있는지만 본다(그 질문이 정말 그 허락을 구하는 것인지의 뜻까지는 못 봄), 고칠 때 = 상관있어 보이는 낱말로 상관없는 질문이 지나간 일이 실제로 나올 때
def permission_asked(project, answer):
    """최근(24시간) 막힘 가운데 사용자 허락을 받으라고 한 것이 있고, 답의 물음표 문장이 그 막힌 파일(또는 명령 속 파일) 이름과 허락 낱말(고쳐도 될까 · 허락 …)을 함께 들고 있는가(막힌 일과 상관없는 질문이 까닭 줄만 붙여 지나가지 않게 — F5g 중-5)."""
    now = datetime.datetime.now()
    try:
        with open(os.path.join(project or PROJECT, ATTEMPTS), encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError) as _err:  # 막힘 기록을 못 읽으면 허락을 받으라는 막힘이 없는 것으로 본다(거짓) · 「허락을 여쭙는다」 까닭을 받아 주지 않는 엄격한 쪽이다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("decision_gate:permission_asked", _err, project)
        return False
    for r in reversed(rows[-200:]):
        if not isinstance(r, dict) or r.get("허락 필요") is not True:
            continue
        try:
            if now - datetime.datetime.fromisoformat(str(r.get("at"))) > datetime.timedelta(hours=PERMISSION_HOURS):
                continue
        except ValueError as _err:  # 시각을 못 읽는 줄은 건너뛰고 나머지 줄로 본다
            if r.get("at"):  # 값이 아예 없는 것은 늘 있는 일이라 남기지 않고, 값이 있는데 읽히지 않는 것만 오류기록에 남긴다(REQ-H07-71)
                import error_log
                error_log.note_broken("decision_gate:permission_asked", _err)
            continue
        shown = str(r.get("시도") or "").replace("\\", "/")
        names = {os.path.basename(t.strip("\"'`")) for t in shown.split() if "/" in t or "." in t} | {os.path.basename(shown.strip())}
        names = {n for n in names if len(n) >= 3}
        if any(PERMISSION_WORDS.search(q) and (not names or any(n in q for n in names)) for q in _asking_sentences(answer)):
            return True  # 질문 문장 자체가 그 막힌 일(파일)의 고치기 · 허락을 청한다
    return False


MATTER = re.compile(r"화면|버튼|글자|색깔|문구|디자인|배치|메뉴|안내문|쓰는 방식|"                      # 사용자 경험
                    r"비용|요금|유료|결제|가격|돈|토큰|사용량|구독|"                                    # 비용
                    r"데이터|개인정보|학생|전화|주소|비밀|암호|"                                          # 데이터와 개인정보
                    r"배포|서버|서비스|운영|장애|도메인|올리|릴리스|"                                     # 운영
                    r"되돌|삭제|지우|지운|덮어|영구|강제|복구|잃")                                        # 되돌리기 어려움


def _without_labels(answer):
    """답 글에서 「여쭙는 까닭:」 줄의 영역 이름(AREAS)을 뺀 글: 영역 이름은 사안을 말하는 낱말로 세지 않는다."""
    def strip(m):
        text = m.group(0)
        for w in AREAS:
            text = text.replace(w, "")
        return text
    return REASON_LINE.sub(strip, answer or "")


# shortcut: 판정이 없을 때(또는 판정에 사안 값이 없을 때)는 「여쭙는 까닭」 줄의 영역 이름 말고 답 글에 사안 쪽 영역 낱말(MATTER)이 하나라도 있으면 뜻이 맞지 않아도 지나가고, 낱말이 없는 진짜 영역 질문은 되돌아가 다시 쓰게 된다(오탐·미탐 둘 다 있음), 판정이 있으면 사안 판단을 판정(decision_in_scope)에 맡기는 것이 정본이다. 고칠 때 = 가짜 영역 표기가 보이면 그때 판정을 AI 눈(문체 판정 훅)에 맡길지 정한다
SPEC_ITEMS = ("구상 단계의 확정", "탐색 질문", "논의 주제", "우선순위", "문서 승인", "다음 단계 동의", "빠진 칸", "계획 승인", "기술 결정", "비용 목록",
              "경계", "건너뛰", "넘어감", "배포 허락", "남은 지적", "범위 표")  # G3 REQ-H01-43: 명세(core/instructions.md · 스킬)가 사용자에게 정하도록 한 항목의 낱말. 시험이 이 낱말이 지시 파일에 실제로 있는지 대조한다


def _spec_item(reason):
    """「명세가 사용자에게 정하도록 한 것」 뒤에 어느 명세 항목인지가 적혀 있는가(4회차 F5e 하-3: 같은 글이 답마다 되풀이되지 않게 항목을 적게 한다).
    G3: 네 글자만 넘으면 되던 것을, 명세가 실제로 정하게 한 항목(SPEC_ITEMS)의 낱말이 들어 있어야 인정한다."""
    if SPEC_ASKED not in reason:
        return False
    item = reason.split(SPEC_ASKED, 1)[1]
    return len(re.sub(r"[\s—\-:·()\[\]「」,.]", "", item)) >= 4 and any(w in item for w in SPEC_ITEMS)


SPEC_ITEMS_HINT = "명세가 사용자에게 정하도록 한 항목은 " + " · ".join(SPEC_ITEMS) + " 입니다(이 가운데 하나를 「" + SPEC_ASKED + " — <항목>」 으로 적습니다. 어느 것도 아니면 사용자께 여쭙지 말고 AI 가 정한 뒤 「제가 정한 것」 한 줄로 보고합니다)."
SPOKEN_REF = re.compile(r"〔\s*말씀\s*(\d+)\s*〕")
QUOTE = re.compile(r"[「『\"“‘'](.+?)[」』\"”’']")
DECISION_FILES = ("구상기록.md", "구상요약.md", "설계계획.md", "기술결정기록.jsonl", "결정기록.md")  # 「이미 정한 결정」 이 가리킬 수 있는 기록(정상 흐름이 만드는 파일)


# shortcut: 「이미 정한 결정」 은 실제 말씀 번호(〔말씀 N〕)를 달았거나 기록 파일에 있는 문장을 「」 로 인용했을 때만 인정한다(그 말씀 · 문장이 지금 사안에 정말 닿는지는 못 봄 · 말씀기록이 없는 프로젝트는 옛 믿음 그대로), 고칠 때 = 상관없는 말씀 번호로 지나간 일이 실제로 나올 때
def _already_problem(reason, project):
    """「이미 정한 결정」 줄이 실제 결정을 가리키는가 → 아니면 되돌릴 글, 맞으면 빈 글. 말씀기록이 없는 프로젝트는 맞춰 볼 것이 없어 빈 글."""
    import spoken_log
    root = project or PROJECT
    if not os.path.exists(os.path.join(root, spoken_log.LOG_NAME)):
        return ""
    if any(spoken_log.by_number(root, int(n)) for n in SPOKEN_REF.findall(reason)):
        return ""
    squeeze = lambda t: re.sub(r"\s+", "", t)
    quotes = [squeeze(q) for q in QUOTE.findall(reason.split(ALREADY, 1)[1]) if len(squeeze(q)) >= 4]
    for name in DECISION_FILES:
        try:
            with open(os.path.join(root, name), encoding="utf-8-sig", errors="replace") as f:
                body = squeeze(f.read())
        except OSError as _err:  # 읽을 수 없는 결정 파일은 건너뛰고 다음 파일을 본다 · 어느 파일에서도 인용을 못 찾으면 아래에서 되돌릴 글을 돌려준다(막는 쪽)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("decision_gate:_already_problem", _err, project)
            continue
        if any(q in body for q in quotes):
            return ""
    return ("「여쭙는 까닭: " + ALREADY + "」 라고 적었지만 어느 결정인지 확인되지 않습니다. 「" + ALREADY + "」 은 사용자가 이미 정하신 것이어야 하므로, 그 결정을 정하신 말씀의 번호(〔말씀 N〕)를 줄에 적거나 "
            "구상기록.md · 구상요약.md · 설계계획.md 에 적힌 결정 문장을 「」 로 인용해 다시 쓰십시오. 사용자가 정하신 적이 없는 일이면 여쭙지 말고 AI 가 정한 뒤 「제가 정한 것: <내용 · 한 줄>」 로 보고합니다.")


def reason_problem(answer, verdict=None, project=None):
    """결정 요청인데 「여쭙는 까닭:」 줄이 없거나 그 줄에 다섯 영역 · 「이미 정한 결정」 · 「명세가 사용자에게 정하도록 한 것(항목)」 · 「관문이 사용자 허락을 요구한 일」이 하나도 없으면 되돌릴 글, 아니면 빈 글.
    하-3: 묻지 않는 답이 「명세가 사용자에게 정하도록 한 것」 을 까닭으로 적었으면 「없음」 으로 고치게 되돌린다. 중-7: 막힘 기록(시도기록.jsonl)이 허락을 받으라고 한 일과 이어지는 질문만 「관문이 사용자 허락을 요구한 일」 로 받는다."""
    reasons = [m.group(1) for m in REASON_LINE.finditer(answer or "")]
    if not asks_decision(answer, verdict):
        if any(r.strip().startswith(SPEC_ASKED) for r in reasons):
            return ("이 답에는 여쭙는 질문이 없는데 「여쭙는 까닭」 줄에 「" + SPEC_ASKED + "」 이 적혀 있습니다. 여쭙지 않는 답의 그 줄은 「여쭙는 까닭: 없음」 으로 고쳐 다시 쓰십시오"
                    "(여쭙는 질문이 정말 있으면 질문을 답에 쓰고, 어느 명세 항목을 정하시도록 한 것인지 줄에 적습니다).")
        return ""
    spec_ok = [r for r in reasons if _spec_item(r)]
    perm_ok = [r for r in reasons if PERMISSION_ASKED in r and permission_asked(project, answer)]
    # 2회차 D16(REQ-H01-43 「뿐」): 작은 AI 판정이 사안을 영역 밖이라고 하면(decision_in_scope 거짓) 영역 낱말이 적혀 있어도 AI 가 정하고 한 줄로 보고하게 되돌린다.
    # 「명세가 사용자에게 정하도록 한 것」이라고 적은 질문은 그 말을 믿고 지나가며, 판정이 없거나 그 값이 없으면(None) 아래 낱말 검사로 물러난다.
    if verdict is not None and verdict.get("decision_in_scope") is False and not (spec_ok or perm_ok):
        return ("결정을 여쭙는 답인데 사안이 다섯 영역(" + " · ".join(AREAS) + ")에도 · " + ALREADY + "을 바꾸는 일에도 해당하지 않는다고 판정되었습니다. "
                "사용자께 여쭙지 말고 AI 가 정한 뒤 「제가 정한 것: <정한 내용 · 한 줄>」 로 보고하십시오(사용자는 언제든 뒤집을 수 있습니다). "
                "사용자가 이미 말씀으로 정하신 것이면 「제가 정한 것」이 아니라 말씀대로 하겠다고 쓰십시오. "
                "사안이 정말 영역에 해당하면 그 영역과 까닭을 「여쭙는 까닭:」 에 한 줄로 분명히 적어 다시 쓰십시오."
                + (" " + SPEC_ITEMS_HINT if any(SPEC_ASKED in r for r in reasons) else ""))
    already_bad = ""
    for r in reasons:
        if ALREADY in r:  # G3 REQ-H01-43: 이미 정한 결정은 실제 말씀 · 기록을 가리켜야 한다(말씀기록이 있는 프로젝트)
            bad = _already_problem(r, project)
            if not bad:
                return ""
            already_bad = already_bad or bad
            continue
        if r in spec_ok or r in perm_ok:
            return ""  # 영역이 아니라 「명세가 정하게 한 것(실제 항목)」 · 「관문이 허락을 요구한 일(막힘 기록)」: 사안 쪽 낱말로는 가릴 수 없어 그 말을 믿는다(위 shortcut)
        if any(w in r for w in AREAS):
            # 2회차 마감 리뷰 1(REQ-H01-43 「뿐」): 판정이 사안을 영역 안이라고 했으면 그 판정을 믿고, 판정이 없거나 그 값이 없으면(낱말 물러남) 「여쭙는 까닭」 줄의 영역 이름만 믿지 않고
            # 줄에 적힌 영역 이름을 뺀 답 글에 사안 쪽 영역 낱말도 있어야 한다(제목 질문에 「여쭙는 까닭: 운영」 만 붙인 답을 거른다)
            if (verdict is not None and verdict.get("decision_in_scope") is True) or MATTER.search(_without_labels(answer)):
                return ""
            return ("결정을 여쭙는 답인데 「여쭙는 까닭:」 줄에는 영역이 적혀 있지만 여쭙는 사안 자체에는 그 영역(" + " · ".join(AREAS) + ")으로 볼 만한 내용이 보이지 않습니다. "
                    "사안이 정말 영역에 해당하면 무엇이 어떻게 영역에 걸리는지(화면 · 비용 · 데이터 · 배포 · 되돌리기 같은 낱말로) 질문과 까닭 줄에 구체적으로 적어 다시 쓰고, 해당하지 않으면 "
                    "사용자께 여쭙지 말고 AI 가 정한 뒤 「제가 정한 것: <정한 내용 · 한 줄>」 로 보고하십시오(사용자는 언제든 뒤집을 수 있습니다).")
    if already_bad:
        return already_bad
    bare = any(SPEC_ASKED in r and not _spec_item(r) for r in reasons)
    return ((SPEC_ITEMS_HINT + " ") if bare else "") + ("결정을 여쭙는 답인데 「여쭙는 까닭:」 줄에 해당 영역이 적혀 있지 않습니다. 결정을 여쭙는 것은 "
            + " · ".join(AREAS) + " 다섯 영역에 해당하거나 " + ALREADY + "을 바꿀 때, 또는 " + SPEC_ASKED + "(구상 단계의 확정 · 탐색 질문처럼 명세가 정하도록 한 것)일 때뿐입니다"
            + ("(「" + SPEC_ASKED + "」 뒤에 어느 명세 항목인지 적어야 합니다 — 예: 「" + SPEC_ASKED + " — 구상 단계의 확정」). " if bare else ". ")
            + "막는 글이 사용자 허락을 받으라고 한 일(보호된 시험 파일 고치기 등)을 여쭙는 것이면 「여쭙는 까닭: " + PERMISSION_ASKED + " — <막힌 파일 이름>」 으로 적습니다. "
            "해당하면 「여쭙는 까닭: <영역 또는 " + SPEC_ASKED + "> — <한 줄>」 줄을 더해 다시 쓰고, 해당하지 않으면 여쭙지 말고 AI 가 정한 뒤 "
            "다섯 영역 밖은 AI 가 정하고 「제가 정한 것」 한 줄로 보고합니다(사용자는 언제든 뒤집을 수 있습니다).")


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            n = json.load(f).get("count", 0)
        return n if isinstance(n, int) and n >= 0 else 0
    except (OSError, ValueError, AttributeError) as _err:  # 없거나 깨진 기록은 0 부터 다시 센다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("decision_gate:_load", _err)
        return 0


def _save(path, n):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"count": n}, ensure_ascii=False) + "\n")


SHORT_YES = re.compile(r"^(?:네|예|넵|넹|응|그래|그래요|좋아요|좋습니다)+$")  # 한 단어 동의(G2: 「네」 셈은 위 count_yes 가 그대로 「네」 하나만 셈 · 이쪽은 질문 묶기 · 승인 낱말 검사가 같이 씀)


def bare_yes(text):
    """말씀이 공백 · 문장 부호를 뺀 뒤 짧은 동의 한 마디(네 · 예 · 넵 · 네네 · 좋아요 …)뿐인가 — 무엇에 대한 동의인지는 이 글만으로는 모른다."""
    return bool(SHORT_YES.match(re.sub(r"[\W_]+", "", text or "")))


def count_yes(project, prompt):
    """말씀이 앞뒤 빈칸 · 끝의 . ! 를 뗀 뒤 「네」 하나뿐이면 셈을 올리고 아니면 0 으로 되돌린다 → 새 셈. 한도에 닿으면 기록은 0 으로 되돌린다."""
    path = os.path.join(project, YES_FILE)
    n = _load(path) + 1 if (prompt or "").strip().rstrip(".!").strip() == "네" else 0
    _save(path, 0 if n >= YES_LIMIT else n)
    return n


def self_check_notice():
    """「네」 셈이 한도에 닿았을 때 AI 에게 내는 점검 알림."""
    return ("점검: 사용자가 제안에 「네」만 세 번 넘게 이어서 답하셨습니다. 제 설명이 어려워 그냥 따라오시는 것일 수 있습니다. "
            "(1) 여쭌 결정 요청이 다섯 영역(" + " · ".join(AREAS) + ")에 정말 맞았는지, 「여쭙는 까닭」에 영역을 적었는지, "
            "(2) 설명이 쉬웠는지를 스스로 점검하고, 영역 밖이었던 것은 「제가 정한 것」 한 줄로 바꿔 알리십시오. "
            "필요하면 지난 제안을 쉬운 말로 다시 설명해 드립니다.")
