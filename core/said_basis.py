"""F13 말씀 근거 확인(도구에 묶이지 않는다 · 파이썬 표준 라이브러리 + 같은 폴더의 spoken_log · idea_scope).

명세 · 구상 요약이 확정되는 지점(사람용 명세 승인 · 구상에서 넘어가기)에서 문서의 줄이 사용자가 한 말씀과 어긋나지 않는지 글자와 기록으로만 대조한다.
- 답마다 검사하지 않는다. 작은 AI 판정은 새로 부르지 않는다(비용) — 이미 있는 말씀 대조(word_match)의 동작은 그대로 두고, 이 파일은 코드가 글자와 기록으로 확정할 수 있는 부분만 본다.
- 항목 꼴 = (이름, 요구 번호들, 함수(project, text) → 문제 글 목록) — spec_confirm.HUMAN_ITEMS 와 같다. 항목이 늘면 줄만 는다.
  HUMAN_ITEMS = 사람용명세.md 에 걸 것 · SUMMARY_ITEMS = 구상요약.md 에 걸 것. 문서를 승인 · 단계 옮김에 잇는 한 줄은 spec_confirm · idea_check 몫이다(F07_끝.txt 의 이음 줄).
- 막는 글은 AI 가 문서를 고치면 풀리는 것만 적는다: 말씀을 가리키거나 · 「확인 필요」 로 두거나 · 그 줄을 빼거나 · 사용자께 쉬운 말로 여쭙고 새 말씀을 받는다. 사용자가 풀어야 하는 막힘은 없다.
- 말씀기록(말씀기록.jsonl)이 없는 옛 프로젝트와 표를 요구하지 않는 프로젝트는 건드리지 않는다(음성 대조).
이 파일은 spec_confirm 을 가져오지 않는다(spec_confirm 이 이 파일을 불러도 서로 물리지 않게 필요한 때 함수 안에서만 불러온다). 시험 = adapters/claude-code/test_final_f13.py.
"""
import re

import idea_scope
import spoken_log

CRITERION, DESCRIPTION, EXCEPT_SECTION = "정상 작동 확인 기준", "설명", "중요한 오류·예외"
MARK = re.compile(r"〔\s*말씀\s*(\d+)\s*〕")
ANY_MARK = re.compile(r"〔[^〕]*〕")
NUM = re.compile(r"\d+(?:\.\d+)?")
KO_NUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10, "하나": 1, "둘": 2, "셋": 3, "넷": 4}
KO_NUM_RE = re.compile(r"(?<![가-힣])(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|하나|둘|셋|넷)(?=\s*(?:번|개|명|초|분|시간|일|장|자|줄|가지|회|곳|단계|시|달|주))")
# shortcut: 복구 정책인지는 낱말로만 봄(다른 말로 풀어 쓴 복구 정책은 놓침), 고칠 때 = 놓친 말투가 실제로 나올 때
RECOVERY = re.compile(r"복구|되돌려|되돌리|다시\s*시도|재시도|자동으로\s*(?:다시|이어|저장|복원)|자동\s*(?:저장|복원|백업)|백업에서|롤백|임시\s*저장")
DEFER = re.compile(r"나중|미루|미뤄|추후|천천히|다음에|그때|아직|생각해\s*보|생각\s*좀|정하지\s*(?:않|말)|뒤로")
DELEGATE = re.compile(r"맡[기길겨]|알아서|추천|정해\s*주|정해주|그대로\s*(?:해|하|가)|좋을\s*대로|편한\s*대로|골라\s*주|해\s*주세요|해주세요|너가|네가|당신이")
APPROVAL = re.compile(r"승인|확정|채택|그렇게|그대로|진행|하세요|하시죠|합시다|하기로|맞아요|맞습니다|좋아요|좋습니다|네[,.! ]|예[,.! ]|넘어가")
TOPICS = ("기능", "자료", "쓰는 곳", "화면과 사용 흐름", "외부 연결", "보안과 권한", "비용과 운영", "실패와 예외")


def _sc():
    import spec_confirm
    return spec_confirm


def _sq(text):
    return re.sub(r"\s+", "", text or "")


def _said(project):
    """{번호: 말씀 글} (말씀기록이 없으면 빈 사전 — 그러면 이 파일의 항목은 아무 일도 하지 않는다)."""
    return {r["n"]: r["text"] for r in spoken_log.read(project)}


def _numbers(text):
    """글에서 센 수 집합: 숫자와 한글 수(한 번 · 세 개 …). 말씀 번호 표시 · 요구 번호 · 줄머리 번호 매김은 뺀다."""
    body = ANY_MARK.sub(" ", text or "")
    body = re.sub(r"REQ-[A-Za-z0-9-]+", " ", body)
    body = re.sub(r"^\s*(?:[-*]\s*)?\d+[.)]\s+", " ", body)
    found = {float(x) for x in NUM.findall(body)}
    found |= {float(KO_NUM[m.group(1)]) for m in KO_NUM_RE.finditer(body)}
    for m in NATIVE_RE.finditer(body):  # T8b: 고유어 수의 십 단위(스무 자 · 열두 개 · 서른 명)
        if m.group(1) or m.group(2):
            found.add(float(NATIVE_TENS.get(m.group(1), 0) + KO_NUM.get(m.group(2), 0)))
    for m in SINO_RE.finditer(body):  # T8b: 한자어 수(일 초 · 삼십 분 · 백 명)
        value = _sino(m.group(1))
        if value is not None and (len(m.group(1)) > 1 or (m.group(2) and m.group(1) != "이")):  # 한 글자 수는 띄어 쓴 것만(만일 · 일시 · 천장 같은 낱말을 수로 읽지 않게) · 「이 분」 「이 번」 의 「이」 는 수로 읽지 않는다
            found.add(float(value))
    return found


NATIVE_TENS = {"열": 10, "스물": 20, "스무": 20, "서른": 30, "마흔": 40, "쉰": 50, "예순": 60, "일흔": 70, "여든": 80, "아흔": 90}
UNITS = r"(?:번|개|명|초|분|시간|일|장|자|줄|가지|회|곳|단계|시|달|주|원|년|개월|배|퍼센트|%)"
NATIVE_RE = re.compile(r"(?<![가-힣])(열|스물|스무|서른|마흔|쉰|예순|일흔|여든|아흔)?(한|두|세|네|다섯|여섯|일곱|여덟|아홉)?(?=\s*" + UNITS + ")")
SINO_RE = re.compile(r"(?<![가-힣])([일이삼사오육칠팔구십백천만]+)(\s*)(?=" + UNITS + ")")
SINO_DIGIT = {c: i + 1 for i, c in enumerate("일이삼사오육칠팔구")}
SINO_SMALL = re.compile(r"^(?:([일이삼사오육칠팔구]?)천)?(?:([일이삼사오육칠팔구]?)백)?(?:([일이삼사오육칠팔구]?)십)?([일이삼사오육칠팔구]?)$")


def _sino(word):
    """한자어 수 낱말(삼십 · 이백오십 · 이만)의 값. 수의 꼴이 아니면(사이 · 일이) None."""
    head, has_man, tail = word.partition("만")
    total = 0
    for part, scale, default in ((head, 10000, 1), (tail, 1, 0)) if has_man else ((head, 1, 0),):
        m = SINO_SMALL.match(part)
        if m is None:
            return None
        value = sum(SINO_DIGIT.get(d, 1) * place for d, place, hit in zip(m.groups()[:3], (1000, 100, 10), ("천", "백", "십")) if hit in part) + SINO_DIGIT.get(m.group(4), 0)
        total += (value or default) * scale
    return total or None


def _features(text):
    return [f for f in _sc().human_features(text) if f["상태"] != "제외"]


def _row_words(text, name):
    """범위 표에서 이 기능 줄의 사용자 말씀 번호들(없으면 빈 목록)."""
    out = []
    for r in idea_scope.parse(text) or []:
        if _sq(re.sub(r"^기능\s*[:：]\s*", "", r.get("범위", ""))) == _sq(name):
            out += [int(m.group(1)) for m in idea_scope.WORD_CELL.finditer(r.get("말씀", ""))]
    return out


# ---- 사람용 명세 ----
def criteria_problems(project, text):
    """말씀근거-1(REQ-H04-14): 확정한 기능마다 기대 결과(설명)와 확인 기준이 비어 있지 않다 — 기능마다 사용자와 1차로 확인한 내용이 문서에 남아 있어야 한다."""
    if not _said(project) or not idea_scope.applies(project, text):  # T16: 말씀기록이 없는 프로젝트는 건드리지 않는다(승인 경로에 이은 뒤에도 정상 흐름이 막히지 않게)
        return []
    out = []
    for f in _features(text):
        if f["상태"] != "확정":
            continue
        for sec in (DESCRIPTION, CRITERION):
            if sec not in f["칸"]:  # T16: 칸 제목 자체가 없는 것은 다른 검사가 잡는다(명세-7 · 구상 단계의 명세 칸 검사) — 이 항목은 칸이 있는데 비었거나 「없음」 뿐인 것만 본다
                continue
            lines = [x for x in f["칸"].get(sec, []) if re.sub(r"^[-*]\s*", "", x).strip() not in ("", "없음")]
            if not lines:
                out.append(f"기능 「{f['이름']}」 은 확정인데 「{sec}」 칸이 비었거나 「없음」 뿐입니다 — 사용자께 이 기능이 어떻게 되면 됐다고 보시는지 쉬운 말로 여쭙고 말씀대로 적습니다. 아직 정하지 않으셨으면 그 줄을 「확인 필요」 로 적고 기능 상태도 「확인 필요」 로 둡니다")
    return out


# shortcut: 수는 숫자 · 고유어 수(한 … 아흔아홉) · 한자어 수(일 … 만 단위)를 단위 낱말 앞에서만 읽고 「반」 · 「절반」 · 「몇」 · 단위 없는 수 말투는 읽지 못한다(말씀은 이 수들이 말씀에 있는지만 봄 · 단위가 같은지는 못 봄 · 숫자가 아닌 지어낸 조건은 명세 판정 몫), 고칠 때 = 올바른 수가 막히거나 놓친 말투가 실제로 나올 때
def number_problems(project, text):
    """말씀근거-2(REQ-H04-08 · 30): 확정한 기능의 확인 기준 줄에 적힌 수(초 · 개 · % 같은 숫자 조건)가 그 줄이 가리킨 말씀(가리킨 말씀이 없으면 사용자의 모든 말씀 · 범위 표 줄의 말씀 포함)에 있다. 사용자가 말하지 않은 수는 지어 적지 않는다."""
    said = _said(project)
    if not said or not idea_scope.applies(project, text):
        return []
    everything = set().union(*(_numbers(t) for t in said.values()))
    out = []
    for f in _features(text):
        row_nums = set().union(set(), *(_numbers(said.get(n, "")) for n in _row_words(text, f["이름"])))
        for line in f["칸"].get(CRITERION, []):
            if "확인 필요" in line or _sc()._unconfirmed(line):
                continue
            mine = _numbers(line)
            if not mine:
                continue
            cited = [int(m.group(1)) for m in MARK.finditer(line)]
            pool = (set().union(set(), *(_numbers(said.get(n, "") + "\n" + (spoken_log.before_of(project, n) or "")) for n in cited)) if cited else everything) | row_nums  # 결함 6: 가리킨 말씀 바로 앞 AI 답(보인 추천안)의 수도 받는다(small_amend ⑥ 과 같은 기준)
            lost = sorted(x for x in mine if x not in pool)
            if lost:
                shown = " · ".join(str(int(x)) if x == int(x) else str(x) for x in lost)
                out.append(f"기능 「{f['이름']}」 확인 기준 「{_sc()._cut(line)}」 의 수 {shown} 이(가) " + ("가리킨 말씀" if cited else "사용자 말씀") + "에 없습니다 — 사용자가 정하지 않은 수는 지어 적지 않습니다. "
                           "사용자께 쉬운 말로 여쭙고 받은 말씀 번호를 그 기능 끝 「#### 상세」 묶음의 「줄 → 말씀」 대응표에 적거나(이미 승인받은 옛 명세는 줄 끝에 붙여도 됩니다), 아직 정하지 않았다면 수를 빼고 「확인 필요」 로 적습니다")
    return out


def recovery_problems(project, text):
    """말씀근거-3(REQ-H04-24): 확정 기능의 「중요한 오류·예외」 줄이 복구 정책(복구 · 되돌림 · 다시 시도 · 자동 저장 …)을 적으면 사용자가 승인한 말씀(〔말씀 N〕)이 붙어 있거나 「확인 필요」 이다 — 사용자께 승인받지 않은 복구 정책은 확정한 것처럼 적지 않는다."""
    if not _said(project) or not idea_scope.applies(project, text):  # T16: 말씀기록이 없는 프로젝트는 건드리지 않는다(T8 보고: 기록 없이도 돌아 정상 흐름을 막을 위험)
        return []
    covered, out =_sc()._confirmed_names(text), []
    for f in _features(text):
        if f["상태"] != "확정" or _sq(f["이름"]) in covered:
            continue
        for line in f["칸"].get(EXCEPT_SECTION, []):
            if RECOVERY.search(line) and not MARK.search(line) and "확인 필요" not in line:
                out.append(f"기능 「{f['이름']}」 「{_sc()._cut(line)}」 은 복구 정책인데 사용자가 승인하신 말씀이 붙어 있지 않습니다 — 사용자께 이 복구 방식을 쉬운 말로 여쭙고 받은 말씀 번호(〔말씀 N〕)를 붙이거나, 아직 정하지 않았다면 「확인 필요」 로 바꿔 적습니다")
    return out


# shortcut: 이름의 낱말(두 글자 이상)이 사용자 말씀의 어디에든 글자로 있는지만 본다(다른 말로 옮긴 기능 이름은 막힘 — 그때는 줄에 〔말씀 N〕 을 붙이면 지나감 · 같은 낱말이 다른 이야기에 있어도 지나감), 고칠 때 = 놓침이 실제로 나올 때
def invented_feature_problems(project, text):
    """말씀근거-4(REQ-H03-83): 사람용 명세의 기능마다 그 기능의 이름 낱말이 사용자 말씀에 나오거나, 범위 표 줄 · 줄 끝에 사용자 말씀 번호가 붙어 있다. AI 가 사용자가 말하지 않은 기능을 더하지 않는다."""
    said = _said(project)
    if not said or not idea_scope.applies(project, text):
        return []
    pool = _sq(" ".join(said.values()))
    out = []
    for f in _features(text):
        if _row_words(text, f["이름"]) or any(MARK.search(x) for sec in f["칸"].values() for x in sec):
            continue
        tokens = [t for t in re.split(r"[\s·,/()\[\]]+", f["이름"]) if len(t) >= 2 and t != "기능"]
        if tokens and not any(t in pool for t in tokens):
            out.append(f"기능 「{f['이름']}」 이 사용자 말씀에서 나온 기능으로 보이지 않습니다 — 사용자가 말씀하신 기능이면 그 말씀을 범위 표나 그 기능 끝 「#### 상세」 묶음의 대응표에 〔말씀 N〕 으로 적고(이미 승인받은 옛 명세는 줄 끝에 붙여도 됩니다), 제가 더한 기능이면 사용자께 이 기능을 넣을지 쉬운 말로 여쭙기 전까지 「확인 필요」 로 두거나 명세에서 뺍니다")
    return out


# shortcut: 보류인지는 질문 · 망설임 낱말이 있고 승인 낱말이 하나도 없는 말씀으로만 본다(승인과 보류가 한 말씀에 섞이면 지나감 · 작은 AI 판정은 부르지 않음), 고칠 때 = 보류를 승인으로 적은 일이 실제로 나올 때
def held_problems(project, text):
    """말씀근거-5(REQ-H03-09): 확정 줄 끝의 〔말씀 N〕 · 범위 표 줄의 말씀이 망설임 · 질문 · 보류로만 읽히는 말씀이면 승인으로 받지 않는다."""
    said = _said(project)
    if not said or not idea_scope.applies(project, text):
        return []
    cites = {}
    for f in _sc().human_features(text):  # _features 는 〔제외〕 를 빼므로 여기서는 전체를 본다
        if f["상태"] not in ("확정", "제외"):  # 2026-11-19: 보류를 거절(〔제외〕)로 적는 길도 막는다(판정 실패 까닭)
            continue
        for sec in f["칸"].values():
            for line in sec:
                for m in MARK.finditer(line):
                    cites.setdefault(int(m.group(1)), f["이름"])
        for n in _row_words(text, f["이름"]):
            cites.setdefault(n, f["이름"])
    out = []
    for n, name in sorted(cites.items()):
        body = said.get(n, "")
        if body and idea_scope.HESITATION.search(body) and not APPROVAL.search(body):
            out.append(f"기능 「{name}」 의 근거 〔말씀 {n}〕 은 보류하거나 되묻는 말씀으로 읽힙니다 — 보류하신 것을 승인이나 거절로 적지 않습니다. 그 항목을 사용자께 쉬운 말로 다시 여쭙고 새 말씀 번호로 바꾸거나, 그 줄을 「확인 필요」 로 되돌립니다")
    return out


HUMAN_ITEMS = (
    ("말씀근거-1", ("REQ-H04-14",), criteria_problems),
    ("말씀근거-2", ("REQ-H04-08", "REQ-H04-30"), number_problems),
    ("말씀근거-3", ("REQ-H04-24",), recovery_problems),
    ("말씀근거-4", ("REQ-H03-83",), invented_feature_problems),
    ("말씀근거-5", ("REQ-H03-09",), held_problems),
)


# ---- 구상 요약 ----
def _sections(text):
    import idea_check
    return idea_check._sections(text)


# shortcut: 「나중에」 말씀인지는 미룸 낱말이 말씀에 있는지로만 봄(미룸 말투가 낱말에 없으면 막힘 — 그때는 사용자께 다시 여쭙고 새 말씀을 가리키면 지나감), 고칠 때 = 올바른 미룸이 막힌 일이 실제로 나올 때
def deferred_problems(project, text):
    """구상-1(REQ-H03-107 · 108): 구상 요약 「미정」 줄이 「나중에」 라고 적었으면 그 줄이 가리킨 말씀(〔말씀 N〕)이 사용자가 정말 미루신 말씀이다. 추천안이 있는 줄은 보지 않는다. 미룬 것은 미정으로 남고 바로 정하라고 하지 않는다."""
    said = _said(project)
    if not said:
        return []
    out = []
    for line in _sections(text).get("미정", []):
        body = re.sub(r"^[-*]\s+", "", line.strip())
        if not body or body == "없음" or "추천" in body or "나중에" not in body:
            continue
        nums = [int(m.group(1)) for m in MARK.finditer(body)]
        label = ANY_MARK.sub("", body).strip()[:40]
        if not nums:
            out.append(f"미정 「{label}」 은 「나중에」 라고만 적고 사용자가 미루신 말씀이 붙어 있지 않습니다 — 사용자께서 나중에 정하겠다고 하신 말씀의 번호(〔말씀 N〕)를 붙이거나, 추천안을 적어 다음 단계에서 정하시게 합니다")
        elif not any(DEFER.search(said.get(n, "")) for n in nums):
            out.append(f"미정 「{label}」 이 가리킨 〔말씀 {nums[0]}〕 은 나중으로 미루신 말씀으로 보이지 않습니다 — 미루신 말씀이 없다면 추천안을 적고 사용자께 여쭙습니다(미루라고 하시지 않은 것을 미룬 것으로 적지 않습니다)")
    return out


# shortcut: 구상 요약 동의 경로(idea_confirm)에서는 require_mark=False 로 불러 「말씀 번호가 아예 없는 맡김」 줄은 막지 않는다(T16: 구상 지침이 알려 준 표 꼴 `| 주제 | 정할 것 | 결과 |` 에는 말씀 번호 칸이 없어 모든 맡김 줄이 막다른 길이 된다 — 이 판정은 가리킨 말씀이 미루신 말씀인 줄만 막고, 번호 없는 맡김이 답하지 않은 주제인지는 못 가림), 고칠 때 = 구상 지침이 맡김 줄에 말씀 번호를 쓰게 한 뒤
CHOOSE_ONLY = re.compile(r"만\s*(?:같이\s*|함께\s*)?(?:논의|이야기|얘기|정)")  # 고른 주제만 논의하겠다는 말 = 나머지 주제는 맡김(2026-11-19)


def _entrusted_by_judge(project, nums, topic):
    """REQ-H03-84: 가리킨 말씀 가운데 하나라도 이 주제를 맡긴 말씀인지 작은 AI 가 대조 → True · False · None(판정을 받지 못함 → 낱말로 물러남)."""
    try:
        import word_match
        results = word_match.verify(project, [word_match.Claim("entrust", n, topic) for n in nums])
    except Exception as _err:  # 대조를 못 부르면 낱말로 물러난다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return None
    states = [r.status for r in results]
    if "ok" in states:
        return True
    return False if states and all(s == "no" for s in states) else None


def delegation_problems(project, text, require_mark=True):
    """구상-2(REQ-H03-84): 논의 주제 표에서 「맡김」 으로 적은 줄은 사용자가 맡기신 말씀(〔말씀 N〕)이 붙어 있고, 그 말씀이 맡긴 말이어야 한다. 답하지 않았거나 나중으로 미룬 주제는 맡긴 것으로 보지 않고 「미정」 으로 둔다."""
    said = _said(project)
    if not said:
        return []
    out = []
    lines = _sections(text).get("논의 주제", [])
    section_nums = [int(m.group(1)) for ln in lines if not ln.startswith("|") for m in MARK.finditer(ln)]  # 2026-11-19: 표 밖 「고른 말씀: 〔말씀 N〕」 은 표 전체의 근거
    for line in lines:
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not line.startswith("|") or len(cells) < 3 or cells[2] != "맡김":
            continue
        nums = [int(m.group(1)) for m in MARK.finditer(" ".join(cells))] or section_nums
        if not nums:
            # require_mark=False(구상 요약 동의 경로)도 줄 · 절 어디에도 근거가 없는 맡김은 받지 않는다(2026-11-19 판정: 답하지 않은 주제를 맡김으로 적어도 지나감)
            out.append(f"논의 주제 「{cells[0]}」 이 「맡김」 인데 사용자가 맡기신 말씀(〔말씀 N〕)이 줄에도 논의 주제 절에도 없습니다 — 맡기신 말씀 번호를 붙이거나, 아직 답하지 않으셨다면 결과를 「미정」 으로 바꿉니다")
            continue
        words = [said.get(n, "") for n in nums]
        judged = _entrusted_by_judge(project, nums, cells[0])
        if judged is True:
            continue
        if judged is False:
            out.append(f"논의 주제 「{cells[0]}」 이 「맡김」 인데 가리킨 〔말씀 {nums[0]}〕 은 이 주제를 맡기신 말씀으로 보이지 않습니다(작은 AI 대조) — 맡기신 말씀의 번호로 바꿔 적거나, 맡기신 적이 없다면 결과를 「미정」 으로 둡니다")
            continue
        if any(DELEGATE.search(w) or CHOOSE_ONLY.search(w) for w in words):  # 「논의 권장만 논의합니다」 처럼 일부만 고른 말은 나머지를 맡긴 말(구상 지침의 주제 고르기)
            continue
        if any(DEFER.search(w) for w in words):
            out.append(f"논의 주제 「{cells[0]}」 이 「맡김」 인데 가리킨 〔말씀 {nums[0]}〕 은 나중으로 미루신 말씀으로 읽힙니다 — 미루신 주제는 맡긴 것으로 보지 않고 결과를 「미정」 으로 둡니다")
        else:  # T16b: 맡기는 말이 없는 상관없는 말씀을 근거로 적은 맡김
            out.append(f"논의 주제 「{cells[0]}」 이 「맡김」 인데 가리킨 〔말씀 {nums[0]}〕 은 맡기신 말씀으로 보이지 않습니다 — 사용자께서 맡기신 말씀의 번호로 바꿔 적거나, 맡기신 적이 없다면 결과를 「미정」 으로 둡니다")
    return out


TOPIC_KEYS = {"기능": "기능", "자료": "자료", "쓰는 곳": "쓰는 곳", "화면과 사용 흐름": "화면", "외부 연결": "외부", "보안과 권한": "보안", "비용과 운영": "비용", "실패와 예외": "실패"}  # 주제 이름 → 말씀 · 앞 답에서 찾을 낱말


def _listed(text):
    """글에 논의 주제 목록이 보이는가(주제 낱말 둘 이상)."""
    return sum(1 for k in TOPIC_KEYS.values() if k in (text or "")) >= 2


def topic_pick_problems(project, text):
    """구상-3(REQ-H03-80): 논의 주제 표의 「고른 말씀」 이 AI 가 주제 목록을 보인 글(앞 답)에 대한 사용자의 답이다 — 사용자가 한 답에서 주제를 고른다. 앞 답 기록이 없으면 보지 않는다."""
    out = []
    lines = _sections(text).get("논의 주제", [])
    picked = False
    for line in lines:
        if not line.startswith("고른 말씀"):
            continue
        for m in MARK.finditer(line):
            picked = True
            before = spoken_log.before_of(project, int(m.group(1)))
            if before and sum(1 for t in TOPICS if t in before) < 2 and not _listed(before):
                out.append(f"고른 〔말씀 {m.group(1)}〕 바로 앞의 제 답에 논의 주제 목록이 보이지 않습니다 — 주제 목록을 사용자께 쉬운 말로 보이고 고르시게 한 뒤, 그때 받은 말씀 번호로 바꿔 적습니다")
            elif before:  # T16b: 앞 답이 보인 목록에 없는 주제를 고른 것으로 적지 않는다
                word = next((r["text"] for r in spoken_log.read(project) if r["n"] == int(m.group(1))), "")
                outside = [k for k in TOPIC_KEYS.values() if k in word and k not in before]
                if outside:
                    out.append(f"고른 〔말씀 {m.group(1)}〕 의 주제 「{' · '.join(outside)}」 은(는) 바로 앞의 제 답이 보인 주제 목록에 없습니다 — 그 주제를 목록에 넣어 사용자께 다시 보이고 고르시게 한 뒤, 그때 받은 말씀 번호로 바꿔 적습니다")
    rows = [x for x in lines if x.startswith("|") and not re.match(r"^\|\s*(?:주제|-+)", x)]
    if rows and not picked and any(_listed(spoken_log.before_of(project, r["n"])) for r in spoken_log.read(project)):  # T16b: 주제 목록을 보였는데 고른 말씀 없이 주제 표만 적은 요약
        out.append("논의 주제 표는 있는데 「고른 말씀」 줄이 없습니다 — 사용자께서 주제를 고르신 말씀의 번호를 「고른 말씀: 〔말씀 N〕」 으로 적습니다(고르신 적이 없다면 주제 목록을 다시 보이고 고르시게 합니다)")
    return out


SUMMARY_ITEMS = (
    ("구상-1", ("REQ-H03-107", "REQ-H03-108"), deferred_problems),
    ("구상-2", ("REQ-H03-84",), delegation_problems),
    ("구상-3", ("REQ-H03-80",), topic_pick_problems),
)


def human_problems(project, text):
    """사람용 명세 승인 때 돌릴 말씀 근거 항목 → [(항목 이름, 문제 글)]."""
    return [(n, m) for n, _, fn in HUMAN_ITEMS for m in fn(project, text)]


def summary_problems(project, text):
    """구상 요약을 확정하고 넘어갈 때 돌릴 말씀 근거 항목 → [(항목 이름, 문제 글)]."""
    return [(n, m) for n, _, fn in SUMMARY_ITEMS for m in fn(project, text)]
