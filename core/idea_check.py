"""T1-B027 REQ-H03-37 · 39 · T1-B029 REQ-H03-32 · 33 · T1-B030 REQ-H03-48 · T1-B035 REQ-H04-26 · 28 — 구상 대화의 기록 · 요약 · 첫 답 · 사람용 명세의 칸을 검사한다(나중 검사 · 막지 않음 · 훅에 걸지 않음).

쓰는 법: python core/idea_check.py <record|summary|spec|first|resume> <파일>  → 종료 코드 0 통과 · 1 문제 있음 · 2 잘못 부름(쓰는 법을 보임).
2회차 D6(T2-B027 · 029 · 035 · 037): 말씀기록.jsonl(core/spoken_log.py)이 있으면 record 는 [확정] 줄의 〔말씀 N〕 이 채택한 말씀을 가리키는지도 보고(실행 전 훅은 core/idea_gate.py 가 같은 검사를 함),
spec 은 빠진 칸의 「#### 뺀 칸:」 허락 · 모호한 정상 기준의 「확인 필요」 · 기본 계층의 번호를 본다. 다음 단계 동의 = `idea_check.py advance --record <말씀 원문>`(단계동의.json).
2회차 D13(상-2): 채택 판정을 뒤집었다 — [확정] 이 가리키는 말씀은 채택 낱말이 있어야 하고 탐색 낱말이 있으면 안 된다(시험 = adapters/claude-code/test_round2_d13.py).
2회차 D17(T2-B027 · 030): `status --project <폴더>` = 조사 상태와 승인 상태를 두 칸으로 따로 보임 · summary 도 「확정」 칸 줄의 〔말씀 N〕 을 봄 · first 는 길과 방식의 내용과 안내를 이해했는지 묻는 첫 질문(문제)을 봄.
시험 = 같은 폴더 test_idea_check.py · adapters/claude-code/test_round2_d6.py · test_round2_d17.py.
"""
import json
import os
import re
import sys
from datetime import datetime

import spoken_log

USAGE = (
    "쓰는 법: python core/idea_check.py <record|summary|spec|first|resume|cases> <파일>\n"
    "  record = 구상 기록 · summary = 구상 요약 · spec = 사람용 명세 · first = 첫 대화의 첫 답 · resume = 새 대화의 첫 답(표 둘 · 칸 일곱) · cases = 처음 구상 답의 사례 칸 · 중요한 제약 칸 · note = 구상답기록.md(칸 다섯 · 상세 계층) · scope = 사람용 명세의 확인·승인 범위 표 · risks = 위험짚기.md(위험 목록 · 보안 수준 · 두 질문)\n"
    "       python core/idea_check.py recheck --project <폴더> [--users <쓰는 사람>] [--data <넣는 자료>] [--exposure <공개 범위>]   (규모나 쓰임이 바뀌었는지 구상 때 조건과 견줌)\n"
    "       python core/idea_check.py answer <답 파일>   (처음 구상 답을 같은 폴더의 구상답기록.md 와 맞춰 봄)\n"
    "       python core/idea_check.py advance --record \"<사용자 말씀 원문>\" [--project <폴더>]   (다음 단계 동의를 단계동의.json 에 남김)\n"
    "       python core/idea_check.py status [--project <폴더>]   (조사 상태와 승인 상태를 두 칸으로 따로 보임)\n"
    "       python core/idea_check.py preview --project <폴더>   (다음 단계 동의를 여쭐 때 붙일 「확정 전에 확인하실 것」 다섯 줄)"
)


RECORD_STATES = ("확정", "탐색", "미정", "제외")
RECORD_ITEM = re.compile(r"^\s*[-*]\s*\[([^\]]*)\]\s*(.+?)\s*$")
LINK = re.compile(r"〔[^〕]*〕")
SPOKEN_LINK = re.compile(r"〔\s*말씀\s*(\d+)\s*〕")
# 말씀의 뜻을 낱말로 가른다(2회차 D6 · D13 상-2 · REQ-H03-21 · 30 · REQ-H04-29): 채택 낱말이 있는 말씀만 채택이고, 탐색 동의 · 호감 · 기능 설명은 채택이 아니다
EXPLORE_WORDS = ("알아봐", "알아보", "찾아봐", "찾아보", "조사", "살펴봐", "살펴보", "검토", "탐색")  # 존댓말 어간(알아보세요 · 살펴보세요)까지
ADOPT_WORDS = ("꼭", "있어야", "그걸로", "그렇게 하", "하기로", "합시다", "확정", "채택", "정하", "정합", "넣어 주", "넣기로", "추천안대로", "권장안대로", "제안대로")  # 결함 6(2026-12-07): 「추천안대로 가면 좋겠네요」 도 채택


# shortcut: 말씀에 작은 AI 판정(말씀기록.jsonl 의 「판정」 칸)이 없을 때만 채택 · 탐색을 낱말로 가린다(채택 낱말이 있어야만 채택 · 탐색 낱말이 있으면 채택 낱말이 있어도 막음 · 「정하지 않았어요」 같은 부정 꼴이나 채택 낱말이 든 다른 뜻의 말씀은 채택으로 읽음 · 판정이 있어도 〔말씀 N〕 의 N 이 있는 말씀이 이 항목 이야기인지는 보지 않음), 판정이 흔들리거나 비용이 부담되면 판정 방식을 다시 정한다, 고칠 때 = 낱말 물러남이 말씀을 잘못 가린 일이 실측될 때 낱말을 고친다
def not_adopted_reason(text, verdict=None):
    """말씀 하나가 채택이 될 수 없는 까닭 글(탐색 낱말이 있거나 채택 낱말이 없으면), 채택할 수 있으면 빈 글.
    verdict = 그 말씀의 작은 AI 판정({adopt, explore, like_only, …} · 2회차 D13 후속) — 있으면 낱말 대신 쓴다: 탐색이 이기고, 채택이 아니거나 호감만이면 막는다."""
    if isinstance(verdict, dict) and all(isinstance(verdict.get(k), bool) for k in ("adopt", "explore", "like_only")):
        if verdict["explore"]:
            return "탐색에 동의한 말씀이지 채택한 말씀이 아님(작은 AI 판정)"
        if verdict["like_only"] or not verdict["adopt"]:
            return "채택으로 볼 수 없는 말씀(기능 설명 · 호감 · 가벼운 동의 · 아직 정하지 않음 — 작은 AI 판정)"
        return ""
    if any(w in text for w in EXPLORE_WORDS):
        return "탐색에 동의한 말씀이지 채택한 말씀이 아님"
    if not any(w in text for w in ADOPT_WORDS):
        return "채택 낱말이 없는 말씀이라 채택으로 볼 수 없음(기능 설명 · 호감 · 가벼운 동의)"
    return ""


LIKE_WORDS = ("괜찮네", "괜찮군", "괜찮아요", "괜찮아 보", "좋네", "좋군", "좋아요", "좋아 보", "멋지", "훌륭", "마음에 들", "나쁘지 않")
APPROVE_WORDS = ("승인", "확정", "채택", "그렇게", "그대로", "진행", "하세요", "하시죠", "해 주", "해주", "합시다", "하기로", "정하", "정합", "넘어가", "넘어갑", "맞습니다", "맞아요", "동의", "허락", "허가", "해도 됩니다", "전부 좋", "모두 좋", "다 좋", "전부 괜찮", "모두 괜찮", "다 괜찮", "이대로 좋", "이대로 괜찮")  # G6f2: 「네, 전부 좋습니다」 같은 평범한 전체 승인 말투(같은 승인을 또 받는 왕복을 막음)


# shortcut: 승인 말씀에 작은 AI 판정(말씀기록.jsonl 의 「판정」 칸)이 없을 때만 호감 낱말 목록으로 가린다(호감 낱말이 있고 승인 낱말이 없으면 호감만으로 봄 · 목록 밖의 호감 말투는 지나가고 「네」 처럼 뜻을 모르는 짧은 말씀도 지나감 · 「좋습니다」 는 호감 낱말이 아니라 지나감), 판정이 흔들리거나 놓침이 실제로 나오면 낱말을 넓히거나 판정을 늘 받게 한다
def like_only_reason(text, verdict=None):
    """승인 · 다음 단계 동의 말씀이 호감 표현뿐이라 승인이 될 수 없는 까닭 글(승인으로 받을 수 있으면 빈 글, REQ-H04-29).
    verdict = 그 말씀의 작은 AI 판정 — 있으면 낱말 대신 쓴다(호감만이고 채택이 아니면 거절 · 그 밖에는 받음)."""
    if like_approves(text):  # 멈춤 기준 1(2026-11-26 사용자 「"괜찮네요" 하나면 바로 사람용 명세로」): 설치본은 승인을 묻는 자리의 호감 표현을 승인으로 받는다
        return ""
    if isinstance(verdict, dict) and all(isinstance(verdict.get(k), bool) for k in ("adopt", "explore", "like_only")):
        return "호감만 보인 말씀(작은 AI 판정)" if verdict["like_only"] and not verdict["adopt"] else ""
    if any(w in text for w in LIKE_WORDS) and not any(w in text for w in APPROVE_WORDS):
        return "호감 표현만 있고 승인 낱말이 없는 말씀"
    return ""


def like_approves(text):
    """설치본 설정(narrow)에서 망설임 · 질문 · 일부 지칭이 없는 호감 표현인가(승인 · 다음 단계 동의를 묻는 자리에서 승인으로 받는다)."""
    import os
    return (os.environ.get("FRAMEWORK_ANSWER_REWRITE", "").strip().lower() == "narrow"
            and bool(text and text.strip()) and not LEAD_DOUBT.search(text) and not LEAD_PART.search(text) and not LEAD_EDIT_ASK.search(text))


LEAD_APPROVE = re.compile(r"승인|확정|그대로|동의|맞습니다|맞아요")
LEAD_DOUBT = re.compile(r"[?？]|까요|까\s|고민|모르|글쎄|나중|아직|보류|망설")
LEAD_PART = re.compile(r"\d+\s*번|첫\s*번째|[첫둘셋넷]째|만\s*(?:요|입니다|승인|확정)")
LEAD_EDIT_ASK = re.compile(r"(?:빼|제외|삭제|지우|지워|말고|고쳐|고치|수정|바꿔|바꾸|추가|더해|넣어)[^.!。\n]*?(?:주세요|주십시오|주시|줘|바랍니다|부탁)")


# shortcut: 첫 문장과 나머지를 낱말로만 봄(나머지가 문서 일부를 빼거나 고쳐 달라는 부탁인지는 부탁 꼴 · 번호 낱말로만 가림), 고칠 때 = 일부 승인이 이 길로 전체 승인으로 지나간 일이 실측될 때
def leading_approval(text):
    """2026-11-26 사용자 체험: 첫 문장이 망설임 없는 승인이고, 뒤에 붙은 말이 문서 일부를 가리키거나 고쳐 달라는 부탁이 아니면 승인이다
    (「승인합니다. 한번 허가 받으면 … 바꿔야겠군요.」 를 작은 AI 가 「아직 정하지 않음」 으로 읽어 같은 승인을 다시 여쭸다)."""
    parts = [s.strip() for s in re.split(r"[.!。\n]+", text or "") if s.strip()]
    if not parts or not LEAD_APPROVE.search(parts[0]) or LEAD_DOUBT.search(text):
        return False
    rest = " ".join(parts[1:])
    return not LEAD_PART.search(text) and not LEAD_EDIT_ASK.search(rest)


def approval_word_reason(text, verdict=None):
    """전체 승인 줄이 가리키는 말씀이 승인 말씀이 될 수 없는 까닭 글(승인 말씀이면 빈 글 · E6c 리뷰 2 중-1). 호감만 있는 말씀 · 승인 낱말이 없는 목표 · 설명 말씀을 거절한다.
    verdict = 그 말씀의 작은 AI 판정 — 있으면 호감만이고 채택이 아닌 말씀과 채택이 아닌 말씀을 거절하고, 없으면 승인 낱말(APPROVE_WORDS)이 있어야 한다."""
    why = like_only_reason(text, verdict)
    if why:
        return why
    if isinstance(verdict, dict) and all(isinstance(verdict.get(k), bool) for k in ("adopt", "explore", "like_only")):
        return "" if verdict["adopt"] or leading_approval(text) or (verdict["like_only"] and like_approves(text)) else "승인으로 볼 수 없는 말씀(목표 · 설명 · 아직 정하지 않음 — 작은 AI 판정)"
    if not any(w in text for w in APPROVE_WORDS):
        from decision_gate import bare_yes  # 「네」 한 마디는 앞 질문(승인을 구하는 질문)에 대한 승인으로 받는다 — 어떤 질문에 한 대답인지는 낱말로 모름(판정이 있으면 판정이 가림)
        if bare_yes(text):
            return ""
        return "승인 낱말이 없는 말씀(목표 · 기능 설명 · 가벼운 동의)"
    return ""


def _confirm_body(body, spoken, where):
    """확정 항목 하나(본문 글)의 〔말씀 N〕 연결을 말씀 기록(spoken = {번호: 행})과 맞춰 본 문제 글 목록. where = 문제 글 머리(어디의 줄인지)."""
    nums = [int(n) for n in SPOKEN_LINK.findall(body)]
    if not nums:
        return [f"{where}에 말씀 연결(〔말씀 N〕)이 없음 — 확정은 사용자가 채택한 말씀을 가리켜야 함: {body}"]
    problems = []
    for n in nums:
        if n not in spoken:
            problems.append(f"{where}이 말씀기록.jsonl 에 없는 말씀 {n} 을 가리킴: {body}")
            continue
        why = not_adopted_reason(spoken[n]["text"], spoken[n].get("판정"))
        if why:
            problems.append(f"{where}이 가리키는 말씀 {n} 은 {why} — [탐색] 이나 [미정] 으로 적어야 함: {body}")
    return problems


def confirm_problems(text, rows):
    """구상 기록 글에서 [확정] 줄마다 〔말씀 N〕 이 말씀 기록(rows)의 채택한 말씀을 가리키는지 본다 → 문제 글 목록."""
    spoken = {r["n"]: r for r in rows}
    problems = []
    for line in text.splitlines():
        m = RECORD_ITEM.match(line)
        if m and m.group(1).strip() == "확정":
            problems += _confirm_body(m.group(2), spoken, "[확정] 줄")
    return problems


def summary_confirm_problems(text, rows):
    """구상 요약 글의 「확정」 칸 줄마다 〔말씀 N〕 이 채택한 말씀을 가리키는지 본다(구상 기록의 [확정] 줄과 같은 기준 · 2회차 D17) → 문제 글 목록. 「없음」 한 줄은 항목이 아님."""
    spoken = {r["n"]: r for r in rows}
    problems = []
    for line in _section_text(text, "확정").splitlines():
        body = re.sub(r"^[-*]\s+", "", line.strip())
        if body and body != "없음":
            problems += _confirm_body(body, spoken, "요약 「확정」 칸의 줄")
    return problems


def check_record(text, project=None):
    items, bad = [], []
    for line in text.splitlines():
        m = RECORD_ITEM.match(line)
        if not m:
            continue
        state, body = m.group(1).strip(), m.group(2)
        if state in RECORD_STATES:
            items.append((state, body))
        else:
            bad.append(f"정하지 않은 상태 이름 [{state}] — {body} (쓸 수 있는 상태 = {' · '.join(RECORD_STATES)})")
    marker = any(s == "미정" and LINK.sub("", b).strip() == "없음" for s, b in items)
    real = [(s, b) for s, b in items if not (s == "미정" and LINK.sub("", b).strip() == "없음")]
    counts = {s: sum(1 for t, _ in real if t == s) for s in RECORD_STATES}
    info = ["상태별 개수: " + " · ".join(f"{s} {counts[s]}" for s in RECORD_STATES)]
    for s in RECORD_STATES:
        info.append(f"[{s}]")
        info += [f"  - {b}" for t, b in real if t == s] or ["  (없음)"]
    if marker:
        info.append("미정: 없음(정해진 미정이 없다고 적음)")
    problems = list(bad)
    if counts["미정"] == 0 and not marker:
        problems.append("미정 항목이 하나도 없음 — 정한 것이 없으면 「- [미정] 없음」 줄을 적는다")
    rows = spoken_log.read(project) if project else []
    if rows:  # 말씀 기록이 있으면 [확정] 줄이 실제 채택한 말씀을 가리키는지도 본다(없는 프로젝트는 옛 검사 그대로)
        problems += confirm_problems(text, rows)
    return info, problems


SUMMARY_FIELDS = (
    "사용자 목표", "핵심 사용 대상", "사용 장면", "확정", "탐색", "미정", "제외한 것",
    "중요한 불확실성과 그 영향", "논의 주제", "어떻게 만들지", "사용자 확인",
)
SUMMARY_LINKED = ("확정", "탐색", "미정", "제외한 것")
# 사람용 명세 1.13판 3절: 구상 네 단계의 2 · 4 단계가 요약에 남는다
TOPICS = ("기능", "자료", "쓰는 곳", "화면과 사용 흐름", "외부 연결", "보안과 권한", "비용과 운영", "실패와 예외")
TOPIC_RESULTS = ("논의함", "맡김", "미정", "해당 없음")
HOW_LABELS = ("쓰는 곳", "화면의 모습", "자료를 두는 곳", "비용과 관리 부담", "보안 수준", "AI 가 정한 것")


def _sections(text):
    """요약 글 → {칸 이름: 비지 않은 줄 목록}."""
    sections = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
            sections.setdefault(cur, [])
        elif re.match(r"^#\s", line):
            cur = None
        elif cur is not None and line.strip():
            sections[cur].append(line.strip())
    return sections


# shortcut: 칸이 채워졌는지만 봄(주제 분류의 뜻 · 빠진 쟁점은 못 봄), 체험에서 주제 표가 어긋나면 작은 AI 판정을 붙인다, 고칠 때 = 체험에서 주제 표가 어긋날 때 작은 AI 판정을 붙인다
def topic_problems(sections, rows=()):
    """논의 주제 · 어떻게 만들지 칸의 문제 글 목록(칸 자체가 없으면 빠진 칸 검사가 잡으므로 여기서는 보지 않음)."""
    problems = []
    if "논의 주제" in sections:
        seen = {}
        for line in sections["논의 주제"]:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if line.startswith("|") and len(cells) >= 3:
                seen[cells[0]] = cells
        for name in TOPICS:
            cells = seen.get(name)
            if not cells:
                problems.append(f"「논의 주제」 칸에 주제 「{name}」 이 없음 — 해당하지 않으면 「해당 없음」과 까닭을 적음")
            elif not cells[1]:
                problems.append(f"「논의 주제」 칸의 「{name}」 에 정할 것이 비어 있음")
            elif cells[2] not in TOPIC_RESULTS:
                problems.append(f"「논의 주제」 칸의 「{name}」 결과가 {' · '.join(TOPIC_RESULTS)} 가운데 하나가 아님: {cells[2]}")
        picked = next((line for line in sections["논의 주제"] if line.startswith("고른 말씀")), "")
        nums = [int(n) for n in SPOKEN_LINK.findall(picked)]
        if not nums:
            problems.append("「논의 주제」 칸에 사용자가 주제를 고른 말씀(고른 말씀: 〔말씀 N〕)이 없음")
        elif rows and not {r["n"] for r in rows} >= set(nums):
            problems.append("「논의 주제」 칸의 고른 말씀이 말씀기록.jsonl 에 없는 번호를 가리킴")
    if "어떻게 만들지" in sections:
        for label in HOW_LABELS:
            if not any(re.match(rf"^[-*]?\s*{re.escape(label)}\s*[:：]\s*\S", line) for line in sections["어떻게 만들지"]):
                problems.append(f"「어떻게 만들지」 칸에 「{label}」 설명이 없음")
    return problems


TOPIC_SHOWN_FILE = "주제표보임.json"
TOPIC_SKIP_WORDS = re.compile(r"건너뛰|건너뜀|바로 만들|질문하지 말|절차 말고")


def line_of(cells):
    return " ".join(cells)


# shortcut: 표를 보였는지는 답에 주제 이름 여덟과 「논의 권장」이 있는지로만 봄(표의 뜻은 못 봄), 체험에서 어긋나면 작은 AI 판정을 붙인다, 고칠 때 = 체험에서 표가 어긋날 때 작은 AI 판정을 붙인다
def topic_table_reasons(answer, project):
    """구상 단계에서 말씀이 둘 이상인데 여덟 주제 표를 아직 보이지 않았으면 되돌릴 까닭 글(큰 그림 다음에 세부 질문으로 바로 가지 않게). 단계.json 이 없는 프로젝트는 보지 않는다."""
    from stage_guard import STAGES, STATE_FILE, current
    shown = os.path.join(project, TOPIC_SHOWN_FILE)
    if not os.path.exists(os.path.join(project, STATE_FILE)) or current(project) != STAGES[0] or os.path.exists(shown):
        return []
    rows = spoken_log.read(project)
    if len(rows) < 2 or TOPIC_SKIP_WORDS.search(rows[-1]["text"]):
        return []
    try:  # 2026-11-22 지침 줄이기 실험: 이번 말씀이 다른 일(넓히기 · 흐름 그림 · 참고 제품 등)을 직접 청했으면 그 일을 먼저 하고 주제 표는 다음 답으로 미룬다
        import moment_cards
        asked = [c for c in moment_cards.pick(rows[-1]["text"], STAGES[0], len(rows)) if not c.get("처음 말씀")]
    except (ImportError, OSError, ValueError, KeyError) as _err:  # 쪽지 표가 깨져도 주제 표 검사는 그대로 돌게 하고, 미루기를 건너뛴 사실을 알린다
        print(f"idea_check: 순간 쪽지 표를 읽지 못해({type(_err).__name__}) 주제 표 미루기를 건너뜁니다", file=sys.stderr)
        asked = []
    if asked:
        return []
    missing = [t for t in TOPICS if t not in answer]
    rows_seen = [[c.strip() for c in line.strip().strip("|").split("|")] for line in answer.splitlines() if line.lstrip().startswith("|")]
    # REQ-H03-79: 기능이 아닌 주제에는 맡겼을 때의 안을 함께 보인다(「해당 없음」 줄은 뺌)
    no_plan = [r[0] for r in rows_seen if r[0] in TOPICS and r[0] != TOPICS[0] and "맡기시면" not in line_of(r) and "해당 없음" not in line_of(r)]
    if not missing and not no_plan and "논의 권장" in answer:
        with open(shown, "w", encoding="utf-8", newline="\n") as f:
            f.write('{"보임": true}\n')
        return []
    return ["구상의 큰 그림 다음에는 세부를 묻기 전에 여덟 주제(" + " · ".join(TOPICS) + ") 표를 보이고, 논의할 주제를 사용자가 고르게 합니다. "
            "주제마다 이 프로젝트에서 정할 것을 한 줄로 쓰고, 「논의 권장」을 표시하며, 기능이 아닌 주제에는 「맡기시면 이렇게 정합니다」를 함께 쓴 표로 답을 다시 쓰십시오."
            + (" 맡겼을 때의 안이 없는 주제: " + " · ".join(no_plan) if no_plan else "")]


def check_summary(text, project=None):
    sections = _sections(text)
    problems = []
    missing = [f for f in SUMMARY_FIELDS if f not in sections]
    if missing:
        problems.append("빠진 칸 = " + " · ".join(missing))
    for name in SUMMARY_LINKED:
        for line in sections.get(name, []):
            body = re.sub(r"^[-*]\s+", "", line.strip())  # 목록 표지(- · * 와 뒤 공백)를 떼고 본다
            if "〔말씀" not in line and body != "없음":  # 「없음」 한 줄은 항목이 아님
                problems.append(f"「{name}」 칸의 줄에 말씀 연결(〔말씀 …〕)이 없음 — {line}")
    if "사용자 확인" in sections and not sections["사용자 확인"]:
        problems.append("사용자 확인 칸이 비어 있음 — 확인 전이라 통과시키지 않음(사용자가 맞다고 확인한 뒤 적는다)")
    rows = spoken_log.read(project) if project else []
    problems += topic_problems(sections, rows)
    if rows:  # 말씀 기록이 있으면 「확정」 칸의 줄이 실제 채택한 말씀을 가리키는지도 본다(구상 기록과 같은 기준 · 2회차 D17)
        problems += [p for p in summary_confirm_problems(text, rows) if "말씀 연결(〔말씀 N〕)이 없음" not in p]  # 연결 없는 줄은 위에서 이미 잡음
    info = [f"칸 {len(SUMMARY_FIELDS) - len(missing)}/{len(SUMMARY_FIELDS)}개 있음"]
    return info, problems


SPEC_STATES = ("확정", "검토 중", "미결정·보류", "제외", "확인 필요")
SPEC_FIELDS = ("설명", "정상 작동 확인 기준", "중요한 오류·예외", "조건·미정·의존성")


WAIVER = re.compile(r"^####\s+뺀 칸\s*[:：]\s*(.+?)\s*〔\s*말씀\s*(\d+)\s*〕\s*$")  # 빠진 칸을 사용자가 허락한 줄(REQ-H04-27)
VAGUE_WORDS = ("적절", "빠르게", "충분", "쉽게", "원활", "자연스럽")  # 정상 기준이 모호해지는 낱말(REQ-H04-09)
CRITERION = "정상 작동 확인 기준"
DETAIL = "상세"  # 번호 · 판 표기 · 근거를 두는 묶음(REQ-H04-39 · 40)
CODE = re.compile(r"\bREQ-|\bD-\d|\bT\d+-B|\bv\d+\.\d+")


# shortcut: 모호한 낱말 · 번호 꼴을 글자로만 봄(목록 밖 모호한 말 · 이름 없이 숫자만 쓴 기호는 놓침), 놓침이 실제로 나오면 낱말과 꼴을 넓힌다
def check_spec(text, project=None):
    """project = 말씀기록.jsonl 이 있는 폴더(빠진 칸의 허락 줄이 가리키는 말씀을 찾는 곳 · 없으면 허락 줄이 있어도 실패)."""
    features, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^###\s*기능\s*[:：]\s*(.*?)\s*$", line)
        if m:
            rest = m.group(1)
            sm = re.search(r"〔([^〔〕]*)〕\s*$", rest)
            cur = {"name": rest[:sm.start()].strip() if sm else rest.strip(),
                   "state": sm.group(1).strip() if sm else None, "fields": set(), "waived": {}, "section": None,
                   "vague": [], "coded": [rest] if CODE.search(rest) else [], "filled": set()}
            features.append(cur)
        elif re.match(r"^#{1,3}\s", line):
            cur = None
        elif cur is not None:
            fm = re.match(r"^####\s+(.+?)\s*$", line)
            if fm:
                cur["fields"].add(fm.group(1))
                cur["section"] = fm.group(1)
                wm = WAIVER.match(line)
                if wm:
                    cur["waived"][wm.group(1).strip()] = int(wm.group(2))
            elif line.strip():
                cur["filled"].add(cur["section"])  # 칸 제목 아래에 글이 한 줄이라도 있음(제목 앞의 줄은 section 이 None)
                if cur["section"] != DETAIL and CODE.search(line):
                    cur["coded"].append(line)
                if cur["section"] == CRITERION and any(w in line for w in VAGUE_WORDS) and "확인 필요" not in line:
                    cur["vague"].append(line)
    heard = {r["n"] for r in spoken_log.read(project)} if project else set()
    problems = []
    if not features:
        problems.append("기능이 하나도 없음 — `### 기능: 이름 〔상태〕` 줄이 기능마다 필요함")
    for f in features:
        label = f["name"] or "(이름 없음)"
        if not f["name"]:
            problems.append("기능 이름이 비어 있음")
        if f["state"] is None:
            problems.append(f"기능 「{label}」: 상태 표시(〔…〕)가 없음")
        elif f["state"] not in SPEC_STATES:
            problems.append(f"기능 「{label}」: 정하지 않은 상태 이름 〔{f['state']}〕 (쓸 수 있는 상태 = {' · '.join(SPEC_STATES)})")
        for field in SPEC_FIELDS:
            if field in f["fields"]:
                if field not in f["filled"]:  # 제목만 있고 아래가 비어 있음(REQ-H04-07 · 37 · 09)
                    todo = "아직 정해지지 않았으면 「확인 필요: 까닭」 한 줄을 적는다" if field == CRITERION else "쓸 것이 없으면 「없음」을 적는다"
                    problems.append(f"기능 「{label}」의 칸이 비어 있음 = {field} ({todo})")
                continue
            n = f["waived"].get(field)
            if n is None:
                problems.append(f"기능 「{label}」에 칸이 빠짐 = {field} (사용자가 빼도 된다고 하셨으면 `#### 뺀 칸: {field} 〔말씀 N〕` 줄을 적는다)")
            elif n not in heard:
                problems.append(f"기능 「{label}」에 칸이 빠졌고 허락 줄의 〔말씀 {n}〕 이 말씀기록.jsonl 에 없음 = {field}")
        problems += [f"기능 「{label}」의 {CRITERION}에 모호한 낱말이 있는데 「확인 필요」 표시가 없음 — {v.strip()}" for v in f["vague"]]
        problems += [f"기능 「{label}」의 기본 계층에 번호나 판 표기가 있음(기능 끝의 「#### {DETAIL}」 묶음으로 옮긴다) — {c.strip()}" for c in f["coded"]]
    info = [f"기능 {len(features)}개 검사"]
    return info, problems


FIRST_LABELS = ("길과 방식", "알아들은 것", "첫 질문")
# 첫 안내의 길과 방식을 낱말로 본다(REQ-H03-49 · 50 · 2회차 D17)
ROAD_STAGES = ("구상", "요약", "명세", "설계", "작업 계획", "만들기", "써 보기", "배포")
ROAD_NOW = re.compile(r"지금|현재|여기|▶")
WAY_PARTS = (("AI 가 묻는다", re.compile(r"묻|여쭈|여쭙")), ("사례를 보인다", re.compile(r"사례|예시")), ("정리해 보인다", re.compile(r"정리")),
             ("정하는 것은 사용자", re.compile(r"(?:사용자|선생님)[^.!?\n]{0,20}(?:정하|결정|고르)|(?:정하|결정|고르)[^.!?\n]{0,20}(?:사용자|선생님)|직접 정")))
# 안내를 이해했는지 · 괜찮은지 되묻는 첫 질문(안내 낱말 뒤에 이해 · 괜찮 · 동의 · 납득이 오거나 「이해하셨나요」 「알겠습니까」 꼴)
UNDERSTAND_Q = re.compile(r"(?:안내|설명|방식|차례|진행)[^?？.\n]{0,15}(?:이해|괜찮|알겠|동의|납득)|(?:이해|납득)(?:되|하)(?:셨|시|십|었|았|겠)|알겠")


def _first_notes(text, pos):
    """길과 방식 칸에 길(여러 단계의 차례 · 지금 자리)과 방식(묻고 · 사례 · 정리 · 정하는 것은 사용자)이 있는지 낱말로 본 문제 목록(나중 검사 · 막지 않음)."""
    if "길과 방식" not in pos:
        return []
    start = pos["길과 방식"] + len("**길과 방식**")
    ends = [p for p in pos.values() if p > pos["길과 방식"]]
    seg = text[start:min(ends) if ends else len(text)]
    notes = []
    stages = sum(1 for s in ROAD_STAGES if s in seg)
    if not (stages >= 3 or re.search(r"→|->|➜|(?:^|\n)\s*(?:1[.)]|①)", seg)):
        notes.append("길과 방식 칸에 구상에서 끝까지의 차례(여러 단계)가 없음")
    if not ROAD_NOW.search(seg):
        notes.append("길과 방식 칸에 지금 자리(차례의 어디쯤인지)가 없음")
    notes += [f"길과 방식 칸의 방식에 「{name}」는 말이 없음" for name, rx in WAY_PARTS if not rx.search(seg)]
    if not (re.search(r"네 (?:세부 )?단계|세부 단계 넷", seg) and "주제" in seg):
        notes.append("길과 방식 칸에 구상 안의 네 단계와 논의할 주제를 사용자가 고른다는 안내가 없음")
    return notes


# shortcut: 길과 방식의 내용과 안내 이해 확인 질문은 낱말로만 봄(뜻은 못 보고 다른 말투는 놓침), 실제 첫 답에서 어긋남이 나오면 낱말을 넓힌다
def check_first(text):
    pos, problems = {}, []
    for lab in FIRST_LABELS:
        i = text.find(f"**{lab}**")
        if i < 0:
            problems.append(f"칸이 빠짐 = **{lab}**")
        else:
            pos[lab] = i
    if len(pos) == len(FIRST_LABELS) and tuple(sorted(pos, key=pos.get)) != FIRST_LABELS:
        problems.append("칸 차례가 어긋남 — 길과 방식 → 알아들은 것 → 첫 질문 순서여야 함")
    if "첫 질문" in pos:
        seg = text[pos["첫 질문"] + len("**첫 질문**"):]
        n = seg.count("?") + seg.count("？")
        if n != 1:
            problems.append(f"첫 질문 칸의 물음표가 {n}개 — 질문은 하나여야 함")
        question = " ".join(m.group(0) for m in re.finditer(r"[^.!?？\n]*[?？]", seg))
        if UNDERSTAND_Q.search(question):
            problems.append("첫 질문이 방금 한 안내를 이해했는지 · 괜찮은지 묻는 질문임 — 안내 뒤에는 안내 자체의 확인을 받지 않고 내용에 대한 질문으로 바로 가야 함")
    return ["첫 답의 칸 차례와 질문 수를 봄"], problems + _first_notes(text, pos)


RESUME_TABLES = ("큰 로드맵", "지금 업무")
RESUME_FIELDS = ("처음 목적", "정한 것", "진행", "검증", "위험", "확인하신 명세", "남은 일")


def check_resume(text):
    firsts = set()
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            firsts.add(cells[0])
    problems = [f"표가 빠짐 = 첫 칸이 「{t}」인 표 줄" for t in RESUME_TABLES if t not in firsts]
    problems += [f"칸이 빠짐 = **{f}**" for f in RESUME_FIELDS if f"**{f}**:" not in text]
    # 2회차 D20 REQ-H10-14: 칸 일곱은 그림(표 둘) 아래 글이다 — 표 줄이 끝나는 자리보다 앞에 칸이 있으면 순서가 어긋난 것
    # shortcut: 글 맨 앞에서 가장 가까운 칸 머리와 마지막 표 줄 위치만 견줌(칸이 표 둘 사이에 끼거나 앞에 있으면 잡고, 같은 이름이 설명 글에 먼저 나오는 경우는 놓칠 수 있음), 놓친 꼴이 실측되면 칸을 줄 머리로만 센다, 고칠 때 = 같은 이름이 설명 글에 먼저 나와 놓치는 일이 실측될 때 칸 위치 대조를 고친다
    table_end, offset = -1, 0
    for line in text.splitlines(True):
        offset += len(line)
        if line.lstrip().startswith("|"):
            table_end = offset
    early = [f for f in RESUME_FIELDS if 0 <= text.find(f"**{f}**:") < table_end]
    if early:
        problems.append("순서가 어긋남 — 칸 일곱은 표 둘(그림) 아래 글로 와야 함(표보다 앞에 있는 칸 = " + " · ".join(early) + ")")
    return ["첫 답의 표 둘과 칸 일곱을 봄"], problems


def check_cases(text):
    """처음 구상 답의 사례 칸(사실 · 적용 가능성 · 확인되지 않은 것 · 출처)과 중요한 제약 칸을 본다(3회차 E1 T3-B025 · REQ-H03-10 · 11 · 23 · 본체 = core/idea_cells.py)."""
    import idea_cells
    return ["답의 사례 칸과 중요한 제약 칸을 봄"], idea_cells.answer_case_problems(text)


def check_note(text):
    """구상답기록.md(처음 구상 답마다 칸 다섯 + 상세 계층)의 마지막 항목을 본다(3회차 E1 T3-B032 · REQ-H03-54 ~ 56 · 본체 = core/idea_cells.py)."""
    import idea_cells
    return ["구상답기록.md 의 마지막 항목을 봄(칸 다섯 · 상세 계층 일곱)"], idea_cells.note_problems(text)


def check_scope(text, project=None):
    """사람용 명세의 「## 확인·승인 범위」 표(판마다 어느 범위를 확인했는지 · 말씀 원문 · 고치기 전후 · 승인 상태)를 본다(3회차 E1 T3-B036 · 본체 = core/idea_scope.py)."""
    import idea_scope
    return ["확인·승인 범위 표를 봄"], idea_scope.scope_problems(text, project or ".")


def _answer_main(argv):
    """`answer <답 파일>` = 처음 구상 답(기본 계층)을 같은 폴더의 구상답기록.md(상세 계층)와 맞춰 본다(REQ-H03-65 ~ 67)."""
    if len(argv) != 1:
        print(USAGE)
        return 2
    import idea_cells
    folder = os.path.dirname(os.path.abspath(argv[0]))
    try:
        with open(argv[0], encoding="utf-8-sig") as f:
            answer = f.read()
        with open(os.path.join(folder, idea_cells.NOTE_FILE), encoding="utf-8-sig") as f:
            note = f.read()
    except (OSError, UnicodeDecodeError):  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        print(f"답 파일이나 {idea_cells.NOTE_FILE} 를 읽지 못했습니다 — 두 파일이 같은 폴더에 있고 글이 UTF-8 인지 확인하십시오.")
        return 1
    problems = idea_cells.answer_problems(answer, note) + idea_cells.note_problems(note)
    print("처음 구상 답과 기록을 맞춰 봄")
    for p in problems:
        print(f"문제: {p}")
    print(f"검사 결과: 문제 {len(problems)}개" if problems else "검사 결과: 통과")
    return 1 if problems else 0


def check_risks(text, project=None):
    """위험짚기.md(구상 때 짚은 위험 목록 · 보안 수준 · 두 질문 · 짚은 때의 조건)를 본다(4회차 F2a T4-B033 · B111 · 본체 = core/risk_check.py)."""
    import risk_check
    return risk_check.check_risks(text, project)


def _recheck_main(argv):
    """`recheck [--project <폴더>] [--users …] [--data …] [--exposure …]` = 지금 쓰는 사람 · 넣는 자료 · 공개 범위를 구상 때 짚은 조건과 견준다(REQ-S3-03 · 본체 = core/risk_check.py)."""
    import risk_check
    flags = {"--project": "project", "--users": "users", "--data": "data", "--exposure": "exposure"}
    got, i = {"project": os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))}, 0
    while i < len(argv):
        if argv[i] in flags and i + 1 < len(argv):
            got[flags[argv[i]]] = argv[i + 1]
            i += 2
        else:
            print(USAGE)
            return 2
    if not os.path.isdir(got["project"]) or not any(k in got for k in ("users", "data", "exposure")):
        print(USAGE)
        return 2
    code, message = risk_check.recheck(got["project"], got.get("users"), got.get("data"), got.get("exposure"))
    print(message)
    return code


CHECKS = {"record": check_record, "summary": check_summary, "spec": check_spec, "first": check_first,
          "resume": check_resume, "cases": check_cases, "note": check_note, "scope": check_scope, "risks": check_risks}


SUMMARY_CONFIRM = "사용자 확인"
STEP_FILE = "단계동의.json"


def _section_text(text, name):
    """구상 요약에서 `## name` 칸의 글(다음 칸 앞까지)."""
    out, on = [], False
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            on = m.group(1) == name
        elif re.match(r"^#\s", line):
            on = False
        elif on:
            out.append(line)
    return "\n".join(out)


# shortcut: 다음 단계 동의는 말씀 기록에 원문 조각이 들어 있는지와 요약 확인 칸과 같은 말이 아닌지로만 봄(조각이 짧으면 다른 뜻의 말씀과도 맞고 · 요약 확인과 다음 단계를 한 말씀에 함께 하신 것은 따로 가르지 못함), 실제로 어긋나는 말씀이 나오면 조각 길이와 겹침 판정을 좁힌다
# shortcut: 승인 뒤 요약이 바뀐 것을 「확인 칸의 말씀 번호보다 큰 말씀 번호를 가리키는 줄」로만 봄(말씀을 가리키지 않고 글만 고친 경우 · 확인 칸에 번호가 없는 옛 꼴은 못 봄), 고칠 때 = 요약의 판 지문을 확인 때 남기는 방식으로 바꿀 때
def summary_after_confirm_problems(summary_text, confirm):
    """「사용자 확인」 칸의 말씀 번호(가장 큰 것)보다 뒤 번호의 말씀을 가리키는 요약 줄(확인 칸 밖) 목록 — 확인받은 뒤에 요약이 바뀐 흔적."""
    nums = [int(n) for n in SPOKEN_LINK.findall(confirm or "")]
    if not nums:
        return []
    limit, out, cur = max(nums), [], None
    for line in summary_text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
            continue
        if cur is None or cur == SUMMARY_CONFIRM:
            continue
        later = sorted({int(n) for n in SPOKEN_LINK.findall(line)} - set(range(limit + 1)))
        if later:
            out.append(f"확인 말씀 {limit} 뒤의 말씀 {' · '.join(map(str, later))} 을 가리키는 줄: {line.strip()[:60]}")
    return out


# shortcut: 미정 줄에 「추천」이나 「나중에」 낱말이 있는지만 봄(그 추천안이 쓸 만한지, 정말 나중에로 미루신 것인지는 못 봄), 고칠 때 = 지어 쓴 추천안이 실제로 나올 때
def undecided_problems(summary_text):
    """구상 요약 「미정」 칸에서 추천안(「추천」)도 사용자가 나중에 정하기로 한 표시(「나중에」)도 없는 줄 목록(「없음」 한 줄은 항목이 아님)."""
    out = []
    for line in _sections(summary_text).get("미정", []):
        body = re.sub(r"^[-*]\s+", "", line.strip())
        if body and body != "없음" and "추천" not in body and "나중에" not in body:
            out.append(LINK.sub("", body).strip()[:50])
    return out


def advance(record, project):
    """다음 단계(사람용 명세) 동의를 단계동의.json 에 남긴다 → (종료 코드, 알림 글)."""
    from spec_pipeline import ASK_RULE  # 순환을 피해 부를 때 불러온다(spec_pipeline 이 이 파일의 check_spec 을 씀)
    if not record.strip():
        return 1, f"다음 단계 동의를 남기지 않았습니다: --record 가 비어 있습니다. {ASK_RULE}"
    heard = spoken_log.find_whole(project, record)  # 리뷰 1 상-1: 조각이 아니라 말씀 전체(다음 단계로 가자는 동의를 한 글자 조각으로 만들 수 없다)
    if not heard:
        return 1, f"다음 단계 동의를 남기지 않았습니다: 말씀기록.jsonl 에 그 말씀이 통째로 없습니다(받은 말씀을 한 글자도 빼지 말고 그대로 적어야 합니다). {ASK_RULE}"
    summary = os.path.join(project, "구상요약.md")
    if os.path.exists(summary):
        with open(summary, encoding="utf-8-sig", errors="replace") as f:
            summary_text = f.read()
        confirm = _section_text(summary_text, SUMMARY_CONFIRM)
        sections = _sections(summary_text)
        steps = topic_problems(sections, spoken_log.read(project)) + [f"구상 요약에 「{c}」 칸이 없음" for c in ("논의 주제", "어떻게 만들지") if c not in sections]
        if steps:
            return 1, "다음 단계 동의를 남기지 않았습니다: 구상의 주제 고르기나 어떻게 만들지 설명이 끝나지 않았습니다. " + " · ".join(steps) + f" {ASK_RULE}"
        later = summary_after_confirm_problems(summary_text, confirm)  # 승인 뒤에 요약이 바뀌었으면 다시 확인받는다(체험 11-08 부수 발견)
        if later:
            return 1, ("다음 단계 동의를 남기지 않았습니다: 구상 요약이 확인받은 뒤에 바뀐 것으로 보입니다 — " + " · ".join(later) + ". 바뀐 요약을 사용자께 다시 보이고 새 승인 말씀을 받은 뒤, "
                       f"「사용자 확인」 칸을 그 말씀(〔말씀 N〕 과 원문)으로 고쳐 다시 확인받습니다. {ASK_RULE}")
        undecided = undecided_problems(summary_text)
        if undecided:
            return 1, ("다음 단계 동의를 남기지 않았습니다: 구상 요약의 「미정」 칸에 추천안이 없는 줄이 있습니다 — " + " · ".join(undecided) + ". 줄마다 AI 의 추천안을 「— 추천안: …」 으로 붙여 "
                       "사용자께 보이고 「고칠 것만 말씀해 주세요」로 한 번에 여쭙습니다. 사용자가 나중에 정하겠다고 하신 것은 「— 나중에 정하기로 하심 〔말씀 N〕」 으로 적으면 됩니다.")
        if record.strip() in confirm and max(r["n"] for r in heard) != max(r["n"] for r in spoken_log.read(project)):
            return 1, ("다음 단계 동의를 남기지 않았습니다: 그 말씀은 구상 요약의 「사용자 확인」 칸에 있는 요약 확인 말씀이고 가장 최근 말씀도 아닙니다. "
                       "요약 확인과 다음 단계 동의는 한 번에 여쭙고 받은 가장 최근 말씀 하나로 함께 받습니다. 그 뒤에 다른 말씀이 있었다면 "
                       f"사용자께 사람용 명세로 넘어가도 되는지를 따로 여쭙고 새 말씀을 받습니다. {ASK_RULE}")
    import idea_confirm  # H1 : 확정 지점에서 구상 기록 · 요약의 칸을 한 번에 확인한다(항목 표 = idea_confirm.CHECKS)
    empty = idea_confirm.problems(project)
    if empty:
        return 1, ("다음 단계 동의를 남기지 않았습니다: 구상 내용을 확정하기 전에 채울 곳이 있습니다 — " + " / ".join(empty) + ". 사용자께 다시 여쭙지 않고 AI 가 해당 파일을 고친 뒤 "
                   f"받은 말씀 그대로 이 명령을 다시 부르면 됩니다(요약에 새 말씀 번호를 더하지 않으면 다시 확인받을 필요도 없습니다). {ASK_RULE}")
    why = like_only_reason(record, heard[-1].get("판정"))
    if why:
        return 1, ("다음 단계 동의를 남기지 않았습니다: 그 말씀은 " + why + "이라 동의로 볼 수 없습니다. "
                   f"사용자께 사람용 명세로 넘어가도 되는지 다시 쉬운 말로 여쭙고 받은 말씀 그대로 적습니다. {ASK_RULE}")
    n = max(r["n"] for r in heard)
    path = os.path.join(project, STEP_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 빈 기록으로 보고 처음 상태로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_check:advance", _err, project)
        data = {}
    data["명세"] = {"기록": record, "말씀": n, "at": datetime.now().isoformat(timespec="seconds")}
    import risk_check  # K18c REQ-S3-03: 구상을 마치는 동의 때 구상 요약 쓰임 칸의 지문을 남긴다(이미 있으면 그대로 — 구상으로 되돌아갔다 다시 마칠 때 바뀐 칸이 새 기준으로 묻히지 않게)
    stamp = risk_check.scale_stamp(project)
    if stamp and "조건지문" not in data:
        data["조건지문"] = stamp
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    import user_amend  # F28: 이 동의 말씀보다 앞서 고친 구상 요약 줄의 「다시 확인」 을 닫는다
    user_amend.settle(project, n)
    return 0, f"다음 단계(사람용 명세) 동의를 {STEP_FILE} 에 남겼습니다(말씀 {n})."


def _advance_main(argv):
    record, project, i = None, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 0
    while i < len(argv):
        if argv[i] in ("--record", "--project") and i + 1 < len(argv):
            if argv[i] == "--record":
                record = argv[i + 1]
            else:
                project = argv[i + 1]
            i += 2
        else:
            print(USAGE)
            return 2
    if record is None or not os.path.isdir(project):
        print(USAGE)
        return 2
    code, message = advance(record, project)
    print(message)
    return code


def _read_text(project, name):
    try:
        with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError as _err:  # 파일이 없거나 못 읽으면 None 이다 · 부르는 쪽이 기록 없음으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_check:_read_text", _err, project)
        return None


def _read_json(project, name):
    text = _read_text(project, name)
    try:
        data = json.loads(text) if text is not None else None
    except ValueError as _err:  # JSON 이 아니면 None(기록 없음)이다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_check:_read_json", _err, project)
        return None
    return data if isinstance(data, dict) else None


# shortcut: 조사 상태는 구상기록.md 의 [상태] 줄을 그대로 모아 보이고 승인 상태는 기록 파일의 유무만 보임(그 승인 말씀이 정말 승인인지는 보지 않음 · 두 칸의 값이 서로 맞는지도 맞춰 보지 않음), 필요해지면 맞춰 보는 검사를 더한다, 고칠 때 = 두 칸의 값이 어긋나는 일이 실측될 때 값 대조를 더한다
def status_lines(project):
    """조사 상태(구상기록.md 의 확정 · 탐색 · 미정 · 제외 항목)와 승인 상태(요약 확인 · 단계동의.json · 승인.json)를 두 칸으로 따로 보인다(REQ-H03-31 · 2회차 D17)."""
    out = ["[조사 상태]"]
    record = _read_text(project, "구상기록.md")
    if record is None:
        out.append("구상기록.md: 없음")
    else:
        info, _ = check_record(record)
        out += info
    out.append("[승인 상태]")
    summary = _read_text(project, "구상요약.md")
    if summary is None:
        out.append("요약 확인: 구상요약.md 없음")
    else:
        confirm = _section_text(summary, SUMMARY_CONFIRM).strip()
        out.append("요약 확인: " + (f"있음 — {confirm}" if confirm else "없음(사용자 확인 칸이 비어 있음)"))
    if summary is not None:  # H1: 동의를 여쭐 때 사용자께 보일 글(코드가 구상 기록에서 채움)
        import idea_confirm
        out += ["[동의를 여쭐 때 붙일 글]"] + idea_confirm.preview(project).splitlines()
        try:  # H3: 요약을 사용자께 보이는 때의 지문을 남긴다(보인 뒤 요약이 바뀌면 단계를 넘길 때 다시 확인받음)
            import stage_confirm
            stage_confirm.show(project, "구상", quiet=True)
        except Exception as _err:  # 요약 지문 남기기를 못 해도 상태 보임은 막지 않는다 · 보인 뒤 요약이 바뀐 것을 단계 넘길 때 다시 확인받는 일만 빠진다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    steps = _read_json(project, STEP_FILE) or {}
    agreed = steps.get("명세")
    out.append("단계동의: " + (f"있음(말씀 {agreed.get('말씀')})" if isinstance(agreed, dict) else "없음"))
    approvals = _read_json(project, "승인.json") or {}
    if approvals:
        out.append("승인.json: " + " · ".join(f"{k}({v.get('at', '?') if isinstance(v, dict) else '?'})" for k, v in approvals.items()))
    else:
        out.append("승인.json: 없음")
    return out


def _status_main(argv):
    project, i = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 0
    while i < len(argv):
        if argv[i] == "--project" and i + 1 < len(argv):
            project = argv[i + 1]
            i += 2
        else:
            print(USAGE)
            return 2
    if not os.path.isdir(project):
        print(USAGE)
        return 2
    print("\n".join(status_lines(project)))
    return 0


# shortcut: 칸 제목 글자로만 봄(내용이 맞는지는 보지 않음) · 〔말씀 N〕 이 말씀 기록에 있는 번호인지와 그 말씀의 낱말만 봄(말씀이 그 항목을 정말 말하는지는 못 봄), 실제 구상 대화에서 어긋남이 나오면 다시 본다
def main(argv):
    if argv[:1] == ["advance"]:
        return _advance_main(argv[1:])
    if argv[:1] == ["status"]:
        return _status_main(argv[1:])
    if argv[:1] == ["preview"]:  # H1: 다음 단계 동의를 여쭐 때 붙일 「확정 전에 확인하실 것」
        import idea_confirm
        project = argv[2] if len(argv) == 3 and argv[1] == "--project" else None
        if project is None or not os.path.isdir(project):
            print(USAGE)
            return 2
        print(idea_confirm.preview(project))
        return 0
    if argv[:1] == ["answer"]:
        return _answer_main(argv[1:])
    if argv[:1] == ["recheck"]:
        return _recheck_main(argv[1:])
    if len(argv) != 2 or argv[0] not in CHECKS:
        print(USAGE)
        return 2
    kind, path = argv
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        print(f"파일을 읽지 못했습니다: {path} — 경로가 맞는지, 글이 UTF-8 인지 확인하십시오.")
        return 1
    if kind in ("record", "summary", "spec", "scope", "risks"):  # 말씀기록.jsonl 은 검사하는 파일과 같은 폴더에서 찾는다
        info, problems = CHECKS[kind](text, os.path.dirname(os.path.abspath(path)))
    else:
        info, problems = CHECKS[kind](text)
    for line in info:
        print(line)
    for p in problems:
        print(f"문제: {p}")
    if problems:
        print(f"검사 결과: 문제 {len(problems)}개")
        return 1
    print("검사 결과: 통과")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
