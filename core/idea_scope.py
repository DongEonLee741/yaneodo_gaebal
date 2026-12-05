"""사람용 명세의 「확인·승인 범위 표」 검사(3회차 E1 T3-B036 · 도구에 묶이지 않는 핵심).

REQ-H04-38(꼭) 판마다 표가 말씀 원문과 함께 있다 · REQ-H04-34 어느 범위를 확인했는지가 말씀 원문과 함께 기록된다 · REQ-H04-15 기능마다 1차 확인의 근거(말씀)가 남는다
REQ-H04-22(꼭) 고치기 전후와 승인 상태가 구별된다 · REQ-H04-36(꼭) 기능 하나의 확정을 문서 전체 승인으로 넓혀 읽지 않는다 · REQ-H04-25 승인한 구현 방식이 「프로젝트 제약」으로 남는다.
표 꼴(사람용명세.md 의 `## 확인·승인 범위` 아래): `| 판 | 범위 | 상태 | 말씀 | 고친 내용 |` — 범위 = `전체` 또는 `기능: 이름` · 상태 = 확인함 · 고침 · 승인 ·
말씀 = `〔말씀 N〕 「말씀 원문」` · 고친 내용 = 상태가 고침일 때 `전: … → 후: …`.
쓰는 곳 = core/idea_check.py scope · core/spec_pipeline.py approve 기계용명세. 이 표는 사람용 명세에 있는 말씀 기록이지 구현 권한이 아니다 —
구현 권한은 기계용 명세 · 설계 계획 · 작업 계획 승인과 개발 준비 관문(spec_pipeline.py ready)을 지나야 생긴다(REQ-H04-06). 시험 = adapters/claude-code/test_round3_e1.py.
"""
import os
import re

import spoken_log

FEATURE_LINE = re.compile(r"^###\s*기능\s*[:：]\s*(.*?)\s*$")
ITEM_LINE = re.compile(r"^\s*[-*]\s*\[([^\]]*)\]\s*(.+?)\s*$")
LINK = re.compile(r"〔[^〕]*〕")
SECTION = re.compile(r"^##\s*확인·승인 범위\s*$", re.M)
CONSTRAINT = re.compile(r"^##\s*프로젝트 제약\s*$", re.M)
COLUMNS = ("판", "범위", "상태", "말씀", "고친 내용")
STATUSES = ("확인함", "고침", "승인", "맡김")  # G4: 맡김 = 사용자가 「알아서 정해 주세요」 처럼 맡긴 말씀을 근거로 적는 상태(확인함의 근거가 아니다 · 문서 전체 승인을 대신하지 못한다)
WORD_CELL = re.compile(r"〔\s*말씀\s*(\d+)\s*〕\s*[「『\"“'‘](.+?)[」』\"”'’]", re.S)
EXEMPT_STATES = ("확인 필요", "미결정·보류", "제외")
IMPLEMENTATION_TAG = "〔구현 방식〕"


def _squeeze(text):
    return re.sub(r"\s+", "", text or "")


def _section(text, head):
    m = head.search(text)
    if not m:
        return None
    rest = text[m.end():]
    n = re.search(r"^#{1,3}\s", rest, re.M)
    return rest[:n.start()] if n else rest


def applies(project, text):
    """표를 요구하는 프로젝트인가 — 사람용 명세에 표 제목이 있거나, 3회차 흐름을 켠 프로젝트(단계동의.json 이 있음 · 건너뛰기도 표시를 남긴다).
    shortcut: 단계동의.json 도 구현차례.json 도 없이 사람용 명세를 직접 쓴 옛 꼴 프로젝트는 표를 요구하지 않음, 고칠 때 = 옛 프로젝트에도 걸어야 할 때."""
    import work_plan  # 흐름 조건은 work_plan.flow_on 하나(회차 끝 리뷰 1 상-4)
    return bool(SECTION.search(text)) or work_plan.flow_on(project)


def parse(text):
    """표 줄 목록 [{판, 범위, 상태, 말씀, 고친 내용}] (표 제목이 없으면 None · 머리 줄이 칸을 못 갖추면 빈 목록)."""
    body = _section(text, SECTION)
    if body is None:
        return None
    rows, head = [], None
    for line in body.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if head is None:
            head = cells
            continue
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(dict(zip(head, cells)))
    return rows if head and all(c in head for c in COLUMNS) else []


def _features(text):
    out = []
    for line in text.splitlines():
        m = FEATURE_LINE.match(line)
        if m:
            sm = re.search(r"〔([^〔〕]*)〕\s*$", m.group(1))
            out.append((m.group(1)[:sm.start()].strip() if sm else m.group(1).strip(), sm.group(1).strip() if sm else None))
    return out


# shortcut: 말씀 원문은 그 번호의 말씀에 글자가 들어 있는지로만 봄(그 말씀이 그 범위를 정말 확인한 말씀인지는 사람과 다른 AI 가 봄) · 범위 이름은 글자로만 맞춤, 놓침이 실제로 나오면 말씀 판정(채택 · 호감)을 함께 본다
def scope_problems(text, project):
    """사람용 명세 글의 확인·승인 범위 표 문제 글 목록."""
    rows = parse(text)
    if rows is None:
        return ["「## 확인·승인 범위」 표가 없음 — 판마다 사용자가 어느 범위를 확인했는지를 말씀 원문과 함께 적는다(| 판 | 범위 | 상태 | 말씀 | 고친 내용 |)"]
    if not rows:
        return ["확인·승인 범위 표에 줄이 없거나 머리 줄이 칸(" + " · ".join(COLUMNS) + ")을 갖추지 않음"]
    log = os.path.exists(os.path.join(project, spoken_log.LOG_NAME))
    out, last_ok, last_fix = [], -1, -1
    for i, r in enumerate(rows):
        where = f"표 {i + 1}번째 줄({r.get('범위', '')})"
        scope, status = r.get("범위", ""), r.get("상태", "")
        if not r.get("판"):
            out.append(f"{where}에 판이 없음")
        if not (scope == "전체" or re.match(r"^기능\s*[:：]\s*\S", scope)):
            out.append(f"{where}의 범위는 「전체」 또는 「기능: 이름」이어야 함")
        if status not in STATUSES:
            out.append(f"{where}의 상태는 {' · '.join(STATUSES)} 가운데 하나여야 함")
        m = WORD_CELL.search(r.get("말씀", ""))
        if not m:
            out.append(f"{where}에 말씀 원문이 없음 — `〔말씀 N〕 「받은 말씀 그대로」` 꼴로 적는다")
        elif log:
            heard = spoken_log.by_number(project, int(m.group(1)))
            if heard is None:
                out.append(f"{where}의 〔말씀 {m.group(1)}〕 이 말씀기록.jsonl 에 없음")
            elif _squeeze(m.group(2)) not in _squeeze(heard["text"]):
                out.append(f"{where}의 말씀 원문이 말씀 {m.group(1)} 의 글에 들어 있지 않음 — 말씀을 지어 적지 않는다")
            elif status == "승인" and scope == "전체":  # E6c 리뷰 2 중-1: 전체 승인 줄이 가리키는 말씀은 승인 말씀이어야 한다(목표 · 설명 · 호감 말씀이면 안 된다)
                import idea_check
                why = idea_check.approval_word_reason(heard["text"], heard.get("판정"))
                if why:
                    out.append(f"{where}이 가리키는 말씀 {m.group(1)} 은 {why} — 전체를 승인하신 말씀을 가리켜야 함")
        if status == "맡김" and scope == "전체":
            out.append(f"{where}은 전체 범위인데 맡김입니다 — 전체 승인은 맡김으로 대신하지 못합니다(전체를 승인하신 말씀을 따로 받아 상태를 승인으로 적습니다)")
        if status == "고침":
            fix = r.get("고친 내용", "")
            parts = re.match(r"^전\s*[:：]\s*(.+?)\s*(?:→|->)\s*후\s*[:：]\s*(.+)$", fix, re.S)
            if not parts:
                out.append(f"{where}은 고침인데 고친 내용이 `전: … → 후: …` 꼴이 아님 — 고치기 전과 뒤를 구별해 적는다")
            elif _squeeze(parts.group(1)) == _squeeze(parts.group(2)):
                out.append(f"{where}의 고치기 전과 뒤가 같음")
            last_fix = i
        if status == "승인" and scope == "전체":
            last_ok = i
    if last_fix > last_ok >= 0:
        out.append("전체 승인 뒤에 고친 줄이 있음 — 고친 뒤의 모습은 승인받지 않았으니 다시 승인을 받는다(승인 상태를 구별해 보임)")
    covered = {_squeeze(re.sub(r"^기능\s*[:：]\s*", "", r.get("범위", ""))) for r in rows if r.get("범위", "").startswith("기능")}
    for name, state in _features(text):
        if state not in EXEMPT_STATES and _squeeze(name) not in covered:
            out.append(f"기능 「{name}」을 사용자와 1차 확인한 근거(말씀)가 표에 없음 — 사용자가 말하지 않은 조건은 지어 적지 않고 「확인 필요」로 둔다")
    return out + constraint_problems(text, project)


def constraint_problems(text, project):
    """구상기록.md 에서 〔구현 방식〕 표지를 단 [확정] 줄(논의에서 이야기하고 승인한 구현 방식)이 사람용 명세 「## 프로젝트 제약」 에 남아 있는지(REQ-H04-25)."""
    try:
        with open(os.path.join(project, "구상기록.md"), encoding="utf-8-sig", errors="replace") as f:
            record = f.read()
    except OSError as _err:  # 구상기록을 못 읽으면 빈 글로 보아 근거가 없는 것으로 센다(더 엄격)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_scope:constraint_problems", _err, project)
        record = ""
    section = _squeeze(_section(text, CONSTRAINT) or "")
    out = []
    for line in record.splitlines():
        m = ITEM_LINE.match(line)
        if m and m.group(1).strip() == "확정" and IMPLEMENTATION_TAG in m.group(2):
            item = LINK.sub("", m.group(2)).strip()
            if _squeeze(item) not in section:
                out.append(f"승인한 구현 방식이 「## 프로젝트 제약」 에 없음 — {item}")
    import topic_list  # REQ-H03-91: 세부 논제 목록에서 구현 방식으로 적고(--impl) 논의해 정한(고친 값 포함) 줄도 프로젝트 제약에 남아야 한다
    for topic, item, decided in topic_list.impl_decisions(project):
        if _squeeze(decided) not in section:
            out.append(f"논의해 정한 구현 방식이 「## 프로젝트 제약」 에 없음 — {topic} 「{item}」: {decided}")
    return out


# F5g 하-2: 「문서 올리기」 · 「전체 목록 보기」 처럼 기능 이름에 들어간 낱말은 전체 승인이 아니다 — 승인 대상을 가리키는 꼴(사람용 · 기계용 명세 · 명세 · 문서 전체 · 이 명세 · 명세 승인 · 전체 승인 · 개발 시작)만 센다.
WHOLE_NAME = re.compile(r"(?:사람용|기계용)\s*명세|(?:명세(?:서)?|문서)\s*전체|전체\s*(?:명세|문서|내용)|(?:이|위|지금|해당)\s*(?:명세|문서)|(?:명세(?:서)?|문서)(?:를|은|는|도)?\s*(?:모두\s*|전부\s*)?(?:승인|확정|동의)|전체(?:를|가|도)?\s*(?:승인|확정|동의)|개발\s*시작")


# shortcut: 승인 말씀이면서 문서 전체를 가리키는 꼴(WHOLE_NAME)이 든 말씀만 문서 전체 승인을 분명히 담은 것으로 봄(그 꼴이 아닌 다른 말투 「명세 다 괜찮아요」 같은 말은 못 받음), 고칠 때 = 잘못 받거나 못 받은 말씀이 실제로 나올 때
def explicit_whole(project, n):
    """4회차 F5e 중-1: 말씀 n 이 문서 전체를 승인한다는 뜻을 분명히 담았는가(승인 말씀이고 문서 전체를 가리키는 낱말이 있음). 기능 하나의 확정만 한 말씀이나 말씀기록이 없으면 False."""
    heard = spoken_log.by_number(project, n)
    if heard is None:
        return False
    import idea_check
    return not idea_check.approval_word_reason(heard["text"], heard.get("판정")) and bool(WHOLE_NAME.search(heard["text"])) and not _hedged(heard["text"])  # G6f2: 일부를 빼라는 말 · 망설임 · 질문이 있으면 문서 전체 승인이 아니다


# G6e1(전체 과정 2 중-4) · G6f2(리뷰 3 새-중-2 · 3 · 새-하-3): 일부를 빼거나 고치라는 말 · 일부만 가리킨 말 · 망설임과 질문은 목록 전체의 확인이 아니다.
# 「승인 낱말이나 글자가 있으면 전체를 확인했다」 로 치지 않는다 — 뜻이 갈리는 곳은 작은 AI 판정의 scope_all 물음(목록 전체를 승인했는가 · 일부만이 아님)이 마지막으로 가른다.
# shortcut: 낱말로만 봄(다른 말투의 일부 지칭 · 보류는 못 가림 — 그 말씀은 대개 표의 scope_all 판정에서 걸림), 고칠 때 = 놓친 말투가 실측될 때
PARTIAL_WORDS = re.compile(r"빼|말고|제외|지우|지워|삭제|고쳐|고치|고칠|바꿔|바꾸|바꿀|수정|대신|뿐|(?:만|은|는)\s*(?:승인|확인|확정)")
NEGATED_EDIT = re.compile(r"(?:빼|제외|지우|지울|지워|삭제|고쳐|고치|고칠|바꿔|바꾸|바꿀|수정|변경)[가-힣]{0,3}\s*(?:것|거|게|곳|부분|점|사항)?\s*(?:은|는|이|가)?\s*(?:없이|없어|없습|없네|없고|없는|없으|없다|않)")  # 「수정 없이 승인합니다」 「고칠 것 없어요」 는 일부 표시가 아니다
PART_POINTER = re.compile(r"\d+\s*번|첫\s*번째|[첫둘셋넷]째|(?:앞|뒤)의\s*(?:것|거|두|세|네|기능|항목)|(?:처음|마지막)\s*(?:것|거|기능|항목)|(?<!지금)(?<!끝)(?<!마지막)까지")  # 목록의 일부를 번호 · 자리로 가리키는 말(「위의 내용」 · 「앞에 보여 주신」 · 「지금까지」 · 「끝까지」 · 「마지막으로」 는 일상 말투라 넣지 않는다)
COUNT_WORD = re.compile(r"(\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:개|가지)")
COUNT_VALUE = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
HESITATION = re.compile(r"[?？]|모르|고민|글쎄|확실하지|애매|망설|보류|나중에|아직|생각해\s*[보볼봐봤]|생각\s*(?:좀|중)|고려|걱정|불안|(?:건가요|인가요|있나요|없나요|맞나요|까요)(?:\W|$)")
ASKING = re.compile(r"[?？]|까요|십니까|겠습니까|ㅂ니까|세요\b")
APPROVAL_ASK = re.compile(r"승인|확정|확인(?:해|하|하신|해주)|맞(?:나요|습니까|는지|으면)|괜찮|이대로|넘어가도|진행(?:해도|할까|하시|할지)|동의|봐도")  # 앞 답의 끝이 승인을 묻는 말
REMOVAL_PROPOSAL = re.compile(r"빼|제외|삭제|없애|지우")


def _hedged(said):
    """말씀 글 하나가 목록 전체의 확인이 아닌 꼴(일부를 빼 · 고침 · 번호로 일부만 가리킴 · 망설임 · 질문)인가. 작은 AI 판정 없이 낱말로만 본다."""
    body = NEGATED_EDIT.sub(" ", said)
    return bool(PARTIAL_WORDS.search(body) or PART_POINTER.search(body) or HESITATION.search(body))


def _names_partly(said, names):
    """말씀이 기능 이름을 일부만 말하거나 기능 수와 다른 개수를 말하면 참."""
    squeezed = _squeeze(said)
    hit = [n for n in names if _squeeze(n) in squeezed]
    if 0 < len(hit) < len(names):
        return True
    for m in COUNT_WORD.finditer(said):
        value = int(m.group(1)) if m.group(1).isdigit() else COUNT_VALUE.get(m.group(1))
        if value is not None and value != len(names):
            return True
    return False


def _asks_for_approval(before):
    """바로 앞 AI 답의 끝(마지막 두 문장)이 승인을 묻는 글이고 기능을 빼자는 제안이 아닌가(다른 질문 · 설명 요청 · 의견 묻기는 승인을 묻는 글이 아니다)."""
    sentences = [x.strip() for x in re.split(r"(?<=[.!?？。])\s+|\n+", before.strip()) if x.strip()]
    tail = " ".join(sentences[-2:])
    return bool(ASKING.search(tail) and APPROVAL_ASK.search(tail) and not REMOVAL_PROPOSAL.search(tail))


def confirms_shown_list(project, n, text):
    """G6e1 · G6f2: 말씀 n 이 「바로 앞 AI 답이 보인 기능 목록 전체의 확인」인가 — 승인 낱말이 있는 말씀이고(「네」 한 마디는 아님) · 일부를 빼거나 고치라는 말 · 일부만 가리킨 말 · 망설임 · 질문이 없고 ·
    그 말씀 바로 앞 AI 답(앞답기록.jsonl)이 사람용 명세의 확인된 기능 이름을 하나도 빠짐없이 보이고 그 답의 끝이 승인을 묻는 글일 때 참. 사용자가 「기능 다섯 가지 모두 확인합니다」 같은 정해진 문장을 말하지 않아도 된다."""
    heard = spoken_log.by_number(project, n)
    if heard is None:
        return False
    import idea_check
    said = heard["text"]
    names = [name for name, state in _features(text) if state not in EXEMPT_STATES]
    if idea_check.approval_word_reason(said, heard.get("판정")) or not any(w in said for w in idea_check.APPROVE_WORDS) or _hedged(said) or _names_partly(said, names):
        return False
    before = spoken_log.before_of(project, n)
    return bool(before and names and _asks_for_approval(before) and all(_squeeze(name) in _squeeze(before) for name in names))


def whole_verdicts(project, nums):
    """G6g(리뷰 4 새-중-1 ~ 3): 말씀 번호 → 작은 AI 판정(scope_all) 결과 — True(맞음 · 목록 전체를 승인함) · False(아님) · None(판정을 받지 못함). 말씀기록에 없는 번호는 담지 않는다.
    한 번의 확인에 모델을 한 번만 부른다(word_match.verify 가 줄을 묶고, 이미 가른 줄은 말씀대조기록.jsonl 에서 다시 쓴다 — 쓰기 관문 · 단계 전환의 대조와 같은 줄이라 캐시를 같이 쓴다)."""
    import word_match
    claims = [word_match.Claim("scope_all", n, "사람용 명세 전체") for n in sorted(nums) if spoken_log.by_number(project, n) is not None]
    if not claims:
        return {}
    try:
        results = word_match.verify(project, claims)
    except Exception as _err:  # 대조가 망가져도 낱말로 물러난다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 고장과 「판정을 받지 못함」 이 구별되게)
        error_log.note(__name__, _err, project)
        return {c.n: None for c in claims}
    return {r.claim.n: {"ok": True, "no": False}.get(r.status) for r in results}


# shortcut: 판정을 받지 못했을 때(None)만 낱말로 물러난다 — 기능 확인과 같은 말씀이면 explicit_whole · confirms_shown_list, 따로인 말씀이면 _hedged 만 본다(다른 말투의 일부 지칭 · 보류는 못 가림), 고칠 때 = 판정 없이 잘못 받거나 못 받은 말씀이 실측될 때
def _whole_ok(project, n, text, verdicts=None):
    """말씀 n 이 문서 전체 승인인가 — 작은 AI 판정이 있으면 그것이 정하고(낱말로 되돌리지 않는다), 판정을 못 받았을 때만 낱말(explicit_whole · confirms_shown_list)로 본다."""
    verdict = (verdicts if verdicts is not None else whole_verdicts(project, {n})).get(n)
    if verdict is not None:
        return verdict
    return explicit_whole(project, n) or confirms_shown_list(project, n, text)


MISSING_JUDGE = "(작은 AI 판정을 받지 못해 낱말로만 봤습니다. 같은 명령을 한 번 더 불러 판정을 다시 받아 보십시오)"


def approval_problems(text, project, record=None, judge=True):
    """표가 갖춰졌고, 「전체」 승인 줄이 있으며, 그 말씀(그리고 이번 승인 말씀 record)이 기능 하나의 확정에 쓰인 말씀이 아니어야 한다(REQ-H04-36).
    회차 끝 리뷰 1 상-2: 전체 승인 줄은 사람용 명세 승인이라 사람용 명세 단계에서 넘어갈 때(stage.py next) 검사하고, 기계용 명세 승인에서는 표가 갖춰졌는지만 본다 —
    사람용 명세는 기계용 명세 단계에서 고칠 수 없으므로 「이번 승인 말씀이 표의 전체 승인 줄이 가리키는 말씀이어야 한다」는 요구를 없앴다."""
    rows = parse(text) or []
    whole = [r for r in rows if r.get("범위") == "전체" and r.get("상태") == "승인"]
    if not whole:  # 멈춤 기준(2026-11-26 · 사용자 「맞습니다」): 전체 승인 말씀이 없으면 사용자께 여쭙지 않고 내용 점검 통과로 확정한다(표에 적은 줄이 있으면 그 줄은 지금처럼 본다)
        return (scope_problems(text, project) if rows else []) + human_checks(project, text, judge)
    out = scope_problems(text, project)
    nums = lambda r: {int(n) for n in re.findall(r"〔\s*말씀\s*(\d+)", r.get("말씀", ""))}  # noqa: E731
    whole_nums = set().union(*(nums(r) for r in whole))
    feature_nums = set().union(*(nums(r) for r in rows if r.get("범위", "").startswith("기능")))
    used = set()
    if record and os.path.exists(os.path.join(project, spoken_log.LOG_NAME)):
        used = {r["n"] for r in spoken_log.find_labeled_whole(project, record)}
    verdicts = whole_verdicts(project, whole_nums | used)  # G6g: 전체 승인 말씀은 기능 확인과 같든 따로든 같은 작은 AI 판정을 거친다(한 번 묶어 부름)
    unjudged = lambda n: n in verdicts and verdicts[n] is None  # noqa: E731
    shared = {n for n in whole_nums & feature_nums if not _whole_ok(project, n, text, verdicts)}  # 4회차 F5e 중-1: 한 말씀이 문서 전체 승인을 분명히 담았으면 기능 확인과 함께 받는다
    if shared:
        out.append("같은 말씀을 기능 하나의 확인과 문서 전체 승인에 함께 쓸 수 없음 — 기능 하나의 확정을 전체 승인으로 넓혀 읽지 않는다(한 말씀에 「사람용 명세 승인합니다」 처럼 문서 전체를 승인한다는 말이 분명히 있으면 함께 쓸 수 있습니다)"
                   + (" " + MISSING_JUDGE if any(unjudged(n) for n in shared) else ""))
    for n in sorted(whole_nums - feature_nums):  # 기능 확인과 따로인 전체 승인 말씀: 판정이 아님이면 거절 · 판정을 못 받았으면 일부 · 망설임 낱말이 있을 때만 거절
        heard = spoken_log.by_number(project, n)
        if verdicts.get(n) is False:
            out.append(f"〔말씀 {n}〕 은 문서 전체를 승인하신 말씀으로 보이지 않음(작은 AI 가 말씀과 바로 앞 답을 견주어 봤습니다) — 전체 승인을 따로 받는다")
        elif unjudged(n) and heard is not None and _hedged(heard["text"]):
            out.append(f"〔말씀 {n}〕 에 일부만 가리키거나 망설이는 말이 있어 문서 전체 승인으로 받지 않음 " + MISSING_JUDGE)
    if {n for n in used & feature_nums if not _whole_ok(project, n, text, verdicts)}:
        out.append("이번 승인 말씀이 기능 하나를 확인하신 말씀과 같음 — 기능 하나의 확정을 전체 승인으로 넓혀 읽지 않는다(전체를 승인하신 말씀을 따로 받는다)")
    return out + human_checks(project, text, judge)


PASSED_KEY = "통과한 명세 판"  # 명세판정기록.json 안의 칸 — 점검(작은 AI 판정 포함)을 모두 통과한 사람용 명세 글의 해시


def human_checks(project, text, judge=True):
    """H2: 사람용 명세가 확정되는 지점(사람용 명세에서 넘어갈 때 · 기계용 명세 승인)에서 줄마다 근거 표시와 위험 연결을 본다 — 항목은 spec_confirm.HUMAN_ITEMS 한 곳.
    2026-11-26 사용자 체험: 같은 글을 두 지점에서 다시 판정하면 작은 AI 가 새 곳을 짚어, 승인받은 명세를 고치고 승인을 다시 여쭙게 됐다 → 판정을 모두 통과한 글은 다시 판정하지 않는다(글이 바뀌면 다시 본다)."""
    import hashlib
    import spec_confirm
    import spec_judge  # 두 모듈 모두 이 파일을 불러오므로 함수 안에서만 가져온다
    sha = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    rec = spec_judge.read_record(project)
    if rec.get(PASSED_KEY) == sha:
        return []
    found = [msg for _, msg in spec_confirm.human_problems(project, text, judge)]  # K4: judge 가 거짓이면(승인 미리 보기) 작은 AI 명세 판정은 부르지 않는다
    if judge and not found:
        rec = spec_judge.read_record(project)  # 판정이 이 기록을 고쳤으므로 다시 읽는다
        rec[PASSED_KEY] = sha
        spec_judge._write_record(project, rec)
    return found
