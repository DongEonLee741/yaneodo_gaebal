"""확정 지점 확인(도구에 묶이지 않는다 · 파이썬 표준 라이브러리만): 사람용 명세 · 설계 계획을 사용자가 승인하는 순간에 문서를 한 번 대조하고, 승인을 여쭙는 자리에 「확정 전에 확인하실 것」 을 코드가 문서에서 채워 보인다.

답마다 검사하지 않고 결정이 굳는 때에 결과를 본다. 확인 항목은 아래 표(HUMAN_ITEMS · DESIGN_ITEMS) 한 곳에 모여 있어 항목이 늘면 줄만 는다.
- 거절 항목: 승인 도구(core/spec_pipeline.py approve)가 부른다. 막는 글은 무엇이 비었는지와 AI 가 문서를 어떻게 고치면 풀리는지를 쉬운 말로 적는다(사용자가 풀어야 하는 막힘은 만들지 않는다).
- 보임 항목: 코드가 칸이 있는지만 확인하고 내용이 알맞은지는 「확정 전에 확인하실 것」(notes)으로 사용자에게 보인다. 내용을 낱말 검사로 판정하지 않는다.
- 작은 AI 판정은 사람용 명세 승인 때 요구 다섯(REQ-H04-04 · 09 · 10 · 31 · 40)에만 부른다(K4 · core/spec_judge.py · 미리 보기에서는 부르지 않음). 그 밖은 부르지 않는다(비용).
이 파일은 spec_pipeline 을 불러오지 않는다(spec_pipeline 이 이 파일을 불러온다). 시험 = adapters/claude-code/test_final_h2.py. 한계 = 아래 shortcut 줄과 제작 기록.
"""
import json
import os
import re

import idea_scope
import risk_check
import spoken_log
import tech_decision

SHOW_MAX = 5  # 문안에서 줄마다 보이는 항목 수 상한(나머지는 「외 n개」)
GLOSSARY = "용어집.json"  # 선택 파일: {"용어": [{"이름": 정한 이름, "대화용 이름": [..], "풀이": 글}]} — 없으면 용어 확인은 아무 일도 하지 않는다(만드는 도구는 없다)
BASE_SECTIONS = ("설명", "정상 작동 확인 기준", "중요한 오류·예외", "조건·미정·의존성")
EXCEPT_SECTION = "중요한 오류·예외"
MARK = re.compile(r"〔\s*(?:말씀\s*(\d+)|AI 해석|출처\s*[:：]\s*[^〕\s][^〕]*)\s*〕")
AI_MARK = re.compile(r"〔\s*AI 해석\s*〕")
DEVICE_SECTION = "막는 장치"  # 설계계획.md 의 「## 막는 장치」 — 줄마다 `- 위험 이름: 장치`
SECURITY_LEVEL = "보안 수준"
DEVICE_WORDS = re.compile(r"보안|백업|알림")
UNBLOCKABLE_CELL = "막지 못하는 것"
PENDING_CELL = "정해질 때까지의 동작"
SAID_FIX = "사용자가 말하지 않은 조건은 지어 적지 않고 「확인 필요」 로 둡니다"


def _read(project, name):
    try:
        with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
            return f.read().replace("\r\n", "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_read", _err, project)
        return ""  # 문서를 못 읽으면 빈 글이다 · 그 문서가 없는 것으로 보고 글자 대조를 건너뛴다


def _sq(text):
    return re.sub(r"\s+", "", text or "")


def _short(items, limit=SHOW_MAX):
    """항목 목록을 한 줄 글로: 다섯 개까지만 보이고 나머지 수는 「외 n개」."""
    items = [x for x in items if x]
    if not items:
        return "없음"
    return " · ".join(items[:limit]) + (f" 외 {len(items) - limit}개" if len(items) > limit else "")


def _cut(line, n=36):
    line = re.sub(r"^[-*]\s*", "", line.strip())
    return line if len(line) <= n else line[:n] + "…"


# ==== 사람용 명세 ====
def human_features(text):
    """사람용명세.md → [{이름, 상태, 칸: {칸 이름: 비지 않은 줄 목록}}] (「### 기능: 이름 〔상태〕」 묶음)."""
    out, cur, sec = [], None, None
    for line in text.splitlines():
        m = idea_scope.FEATURE_LINE.match(line)
        if m:
            rest = m.group(1)
            sm = re.search(r"〔([^〔〕]*)〕\s*$", rest)
            cur = {"이름": (rest[:sm.start()] if sm else rest).strip(), "상태": sm.group(1).strip() if sm else None, "칸": {}}
            out.append(cur)
            sec = None
        elif re.match(r"^#{1,3}\s", line):
            cur, sec = None, None
        elif cur is not None:
            h = re.match(r"^####\s+(.+?)\s*$", line)
            if h:
                sec = h.group(1)
                cur["칸"].setdefault(sec, [])
            elif line.strip() and sec is not None:
                cur["칸"][sec].append(line.strip())
    for f in out:
        f["옛"] = [ln for sec in BASE_SECTIONS for ln in f["칸"].get(sec, []) if MARK.search(ln)]  # 기본 계층 줄 끝에 직접 적은 옛 꼴 표지(알림용 · 계속 받는다)
        links = detail_links(f)
        if links:  # K14 REQ-H04-39: 상세 묶음의 「줄 → 말씀」 대응표가 덮는 줄에는 그 표지가 줄 끝에 달린 것으로 읽는다(아래 모든 검사가 한 곳에서 같은 꼴을 본다)
            for sec in BASE_SECTIONS:
                f["칸"][sec] = [ln if MARK.search(ln) else _fold(ln, links) for ln in f["칸"].get(sec, [])]
    return out


DETAIL_SECTION = "상세"  # 번호 · 판 표기 · 근거(「줄 → 말씀」 대응표)를 두는 묶음(idea_check.DETAIL 과 같은 이름 · 이 파일은 idea_check 를 위에서 가져오지 않는다)
LINK = re.compile(r"「([^」]+)」\s*(?:→|->|=>)\s*(〔[^〕]*〕)")
LINK_MIN = 3  # 대응표의 줄 조각이 이보다 짧으면(공백을 뺀 글자 수) 아무 줄에나 맞으므로 덮는 것으로 세지 않는다


def detail_links(feature):
    """기능의 「#### 상세」 칸에 적은 「줄 → 말씀」 대응표 → [(공백을 뺀 줄 조각, 근거 표지)]. 표지가 말씀 · AI 해석 · 출처 꼴이 아니면 뺀다."""
    out = []
    for ln in feature["칸"].get(DETAIL_SECTION, []):
        m = LINK.search(ln)
        if m and MARK.fullmatch(m.group(2)) and len(_sq(m.group(1))) >= LINK_MIN:
            out.append((_sq(m.group(1)), m.group(2)))
    return out


def _fold(line, links):
    """줄이 대응표의 어느 줄 조각을 담거나(조각이 줄 안에 있음) 조각이 이 줄 전체이면 그 표지를 줄 끝에 붙인 글, 아니면 줄 그대로."""
    sl = _sq(line)
    for frag, mark in links:
        if frag in sl or (len(sl) >= LINK_MIN and sl in frag):
            return f"{line} {mark}"
    return line


def _unconfirmed(line):
    """「없음」 · 「확인 필요」 줄은 확정한 내용이 아니라 비어 있음을 드러낸 줄이라 근거 표시를 요구하지 않는다."""
    bare = re.sub(r"^[-*]\s*", "", line).strip()
    return bare == "없음" or "확인 필요" in bare


def _confirmed_names(text):
    """확인·승인 범위 표에서 사용자 말씀(〔말씀 N〕 「원문」)이 붙은 「기능: 이름」 줄의 이름(공백을 뺀 꼴)."""
    return {_sq(re.sub(r"^기능\s*[:：]\s*", "", r.get("범위", ""))) for r in (idea_scope.parse(text) or [])
            if r.get("범위", "").startswith("기능") and idea_scope.WORD_CELL.search(r.get("말씀", ""))}


APPROVAL_LOG = "승인기록.jsonl"  # core/spec_pipeline.py 의 APPROVAL_LOG 와 같은 이름(이 파일은 spec_pipeline 을 불러오지 않는다)


# shortcut: 기록 한 줄이 있다는 사실로만 옛 명세를 가른다(사람용 명세가 아니라 기계용 명세 승인 기록 · 승인기록.jsonl 은 도구만 쓰게 보호되지만 옛 줄을 지어 쓰면 속는다), 고칠 때 = 옛 명세를 모두 새 꼴로 옮겨 이 예외를 없앨 때
def legacy_form(project):
    """REQ-H04-39 「이 판부터 적용한다」: 이 규칙이 생기기 전에 첫 승인을 받은 옛 명세인가. 기록되는 값에서 가른다 — 승인기록.jsonl 에 기계용 명세 승인 줄이 이미 있는데
    그 가운데 새 꼴 표시(「새꼴」 · 이 규칙 뒤의 승인 도구가 남김)가 하나도 없으면 옛 명세다. 첫 승인 기록이 없거나 새 꼴 표시가 있으면 새 명세."""
    try:
        with open(os.path.join(project, APPROVAL_LOG), encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:legacy_form", _err, project)
        return False  # 승인 기록을 못 읽으면 False(첫 승인 기록 없음)로 보아 새 명세 쪽 규칙을 적용한다(더 엄격한 쪽)
    rows = []
    for ln in lines:
        try:
            row = json.loads(ln)
        except ValueError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("spec_confirm:legacy_form", _err, project)
            continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 승인은 없는 것으로 본다
        if isinstance(row, dict) and row.get("대상") == "기계용명세":
            rows.append(row)
    return bool(rows) and not any(r.get("새꼴") for r in rows)


def _old_form_refusal(features):
    """새 명세의 기본 계층 줄 끝에 직접 적은 표지(〔말씀 N〕 · 〔AI 해석〕 · 〔출처: …〕)가 있으면 거절 글(어느 줄인지와 옮기는 본보기), 없으면 빈 목록."""
    hits = [(f["이름"], ln) for f in features if f["상태"] != "제외" for ln in f["옛"]]
    if not hits:
        return []
    shown = [f"기능 「{name}」 「{_cut(MARK.sub('', ln).strip())}」" for name, ln in hits]
    plain = re.sub(r"^[-*]\s*", "", MARK.sub("", hits[0][1]).strip())
    frag, mark = plain.rstrip(" .。")[:30], MARK.search(hits[0][1]).group(0)
    return [f"기본 계층(설명 · 정상 작동 확인 기준 · 중요한 오류·예외 · 조건·미정·의존성)의 줄 끝에 근거 표지를 직접 적은 곳이 {len(hits)}곳 있습니다: {_short(shown)}. "
            "이 규칙이 생긴 뒤 새로 만드는 사람용 명세는 기본 계층에 번호 · 표지를 두지 않고 이름만 씁니다. 고치는 법: 줄은 그대로 두고 끝의 〔…〕 만 떼어 낸 뒤, "
            f"그 기능 끝 「#### 상세」 묶음에 줄마다 한 줄씩 `- 「줄의 앞부분」 → 〔…〕` 대응표로 옮겨 적습니다. 예) 「{plain}」 줄의 표지를 옮기려면 줄 끝의 {mark} 를 떼고 "
            f"상세 묶음에 `- 「{frag}」 → {mark}` 를 적습니다. (이미 승인받은 옛 명세는 지금처럼 받습니다 — 이 명세는 첫 승인 기록이 없어 새 명세로 봅니다.)"]


# shortcut: 줄에 근거 표시가 있는지와 말씀 번호가 말씀기록에 있는지만 본다(그 표시가 정말 그 줄의 근거인지는 사람과 구상 쪽 말씀 대조가 봄 · 표를 요구하는 프로젝트(idea_scope.applies)만 건다 · 기본 계층 네 칸의 줄만 본다), 고칠 때 = 표지를 달았는데 뜻이 안 맞는 일이 실제로 나올 때
def evidence_problems(project, text):
    """명세-2(REQ-H02-07): 확정한 기능의 줄마다 근거 표시(〔말씀 N〕 · 〔AI 해석〕 · 〔출처: …〕)가 있거나, 그 기능이 확인·승인 범위 표에서 사용자 말씀으로 확인된 기능이어야 한다."""
    if not idea_scope.applies(project, text) or idea_scope.parse(text) is None:  # 표가 아예 없으면 표를 요구하는 쪽 검사(idea_scope)가 먼저 그 일을 알린다
        return []
    covered, heard = _confirmed_names(text), {r["n"] for r in spoken_log.read(project)}
    bare, unreal = [], []
    feats = human_features(text)
    refusal = [] if legacy_form(project) else _old_form_refusal(feats)  # K20 REQ-H04-39: 새 명세의 옛 꼴은 거절 · 이미 승인받은 옛 명세는 받고 확인 문안 8번이 알린다
    for f in feats:
        if f["상태"] != "확정":
            continue
        for sec in BASE_SECTIONS:
            for line in f["칸"].get(sec, []):
                if _unconfirmed(line):
                    continue
                marks = list(MARK.finditer(line))
                unreal += [f"기능 「{f['이름']}」 「{_cut(line)}」 의 〔말씀 {m.group(1)}〕 이 말씀기록.jsonl 에 없습니다(번호는 지어 쓰지 않습니다)" for m in marks if m.group(1) and heard and int(m.group(1)) not in heard]
                if not marks and _sq(f["이름"]) not in covered:
                    bare.append(f"기능 「{f['이름']}」 · {sec} · 「{_cut(line)}」")
    out = []
    if bare:
        out.append("확정한 줄에 근거 표시가 없습니다: " + _short(bare) + ". 기능 한 줄 전체를 사용자 말씀으로 확인했다면 확인·승인 범위 표에 그 기능 줄을 말씀과 함께 더합니다. "
                   "줄마다 따로 밝히려면 그 기능 끝의 「#### 상세」 묶음에 「줄 → 말씀」 대응표를 적습니다(기본 계층의 줄에는 표지를 달지 않습니다). 한 줄에 하나씩 "
                   "`- 「줄의 앞부분」 → 〔말씀 N〕`(사용자가 정하신 말씀) · `→ 〔AI 해석〕`(제가 해석해 옮긴 곳) · `→ 〔출처: …〕`(확인한 사실의 출처) 가운데 하나입니다. "
                   f"{SAID_FIX}")
    return refusal + out + unreal


def _hit_risks(project):
    """위험짚기.md 에서 「해당」 인 중요한 공통 위험 이름(파일이 없으면 빈 목록)."""
    text = _read(project, risk_check.FILE)
    return [n for n, (kind, hit, _) in risk_check.table(text).items() if hit == "해당" and kind == risk_check.LIST_NAMES["공통 위험"]] if text else []


# shortcut: 위험 이름 글자(또는 〔위험: 이름〕)가 「중요한 오류·예외」 칸에 있는지만 본다(다른 말로 풀어 쓴 같은 위험은 놓치고, 쓴 내용이 알맞은지는 「확정 전에 확인하실 것」 로 사용자가 봄 · 목록 밖 위험은 이 방법으로 잡히지 않음), 고칠 때 = 놓친 말투가 실제로 나올 때
def risk_link_problems(project, text):
    """명세-3(REQ-H04-11): 위험짚기에서 「해당」 인 공통 위험이 사람용 명세의 「중요한 오류·예외」 칸에 이어져 있어야 한다."""
    hits, feats = _hit_risks(project), [f for f in human_features(text) if f["상태"] != "제외"]
    if not hits or not feats:
        return []
    pool = _sq("\n".join(line for f in feats for line in f["칸"].get(EXCEPT_SECTION, [])))
    missing = [n for n in hits if _sq(n) not in pool]
    if not missing:
        return []
    return ["위험짚기에서 「해당」 으로 정한 위험이 사람용 명세의 「중요한 오류·예외」 칸에 없습니다: " + _short(missing) + ". 해당하는 기능의 그 칸에 그 위험이 일어나는 경우와 그때 어떻게 되는지를 한 줄 적고 "
            "줄에 위험 이름(예: 〔위험: " + missing[0] + "〕)을 넣습니다. 이 프로그램에서 일어나지 않는 위험이면 위험짚기.md 를 고치고 사용자께 알려 정하시게 합니다"]


CRITERION_SECTION = "정상 작동 확인 기준"
# shortcut: 모호한 말은 아래 낱말 목록(idea_check.VAGUE_WORDS 에 더한 것)이 줄에 글자로 있는지만 봄(목록 밖 모호한 말은 놓치고, 직접 해 볼 수 있는 문장인지는 「확정 전에 확인하실 것」 2번으로 사용자가 봄), 고칠 때 = 놓친 말투가 실제로 나올 때
EXTRA_VAGUE = ("알맞", "적당", "편하게", "편리", "깔끔", "보기 좋", "빠른", "느리지 않", "무리 없이", "문제없이", "문제 없이", "정상적으로", "제대로", "대략", "웬만")


def _is_none_only(lines):
    return all(re.sub(r"^[-*]\s*", "", x).strip() == "없음" for x in lines)


def criterion_problems(project, text):
    """명세-4(REQ-H04-09 · H04-32): 확정한 기능의 정상 작동 확인 기준이 「없음」뿐이 아니고(정상 상황이 빠지지 않음), 모호한 말이 「확인 필요」 표시 없이 쓰이지 않는다. 오류 칸이 까닭 없는 「없음」뿐인 곳은 K4 부터 명세-6 이 거절한다(경계 칸은 문안 5-1 에서 사용자가 봄)."""
    if not idea_scope.applies(project, text):
        return []
    import idea_check
    out = []
    for f in human_features(text):
        if f["상태"] != "확정":
            continue
        lines = f["칸"].get(CRITERION_SECTION, [])
        # 칸 제목이 아예 없는 기능은 K18b 부터 명세-7(missing_section_problems)이 거절하므로 여기서는 보지 않는다(뼈대 명세가 지나가던 K7 의 꼴은 없어짐). 칸에 줄이 있는데 까닭 없는 「없음」뿐일 때만 거절한다(「없음 — 까닭」 은 지나감 · 명세-6 과 같은 조건)
        if lines and _is_none_only(lines):
            out.append(f"기능 「{f['이름']}」 의 「{CRITERION_SECTION}」 이 까닭 없이 「없음」 뿐이라 정상 상황이 빠져 있습니다 — 이 기능이 잘 되면 무엇이 보이는지 직접 해 볼 수 있는 문장 한 줄을 적습니다. "
                       "아직 정하지 않았으면 「확인 필요: 무엇을 정하지 않았는지」 로, 정말 확인할 정상 상황이 없으면 「없음 — 그 까닭」 처럼 까닭을 한 줄 붙입니다(사용자가 말하지 않은 기준은 지어 적지 않습니다)")
        for line in lines:
            hit = next((w for w in EXTRA_VAGUE if w in line), None)
            if hit and "확인 필요" not in line and not any(w in line for w in idea_check.VAGUE_WORDS):  # 옛 목록의 낱말은 idea_check.check_spec 이 이미 알린다
                out.append(f"기능 「{f['이름']}」 의 정상 기준 「{_cut(line)}」 에 모호한 말 「{hit}」 이 있는데 「확인 필요」 표시가 없습니다 — 무엇을 보면 됐다고 할 수 있는지 직접 해 볼 수 있는 말로 고치거나, "
                           "정해지지 않았으면 줄 앞에 「확인 필요:」 를 붙여 비어 있음을 드러냅니다")
    return out


# shortcut: 「중요한 오류·예외」 칸이 「없음」 한 줄뿐인 확정 기능만 거절한다(칸 자체가 없거나 빈 기능 · 「조건·미정·의존성」 칸의 「없음」 · 다른 말로 얼버무린 칸은 못 가리고 문안 5-1 로 사용자가 봄 · 정말 해당하는 상황이 없는지는 뜻이라 코드가 못 가림), 고칠 때 = 놓침이 실측될 때
def empty_exception_problems(project, text):
    """명세-6(K4 · REQ-H04-32 ·  통제 요구): 확정한 기능의 「중요한 오류·예외」 칸이 까닭 없이 「없음」뿐이면 경계 · 오류 상황이 빠졌을 수 있어 거절한다. 「없음 — 까닭」 처럼 까닭을 적으면 지나간다."""
    if not idea_scope.applies(project, text):
        return []
    return [f"기능 「{f['이름']}」 의 「{EXCEPT_SECTION}」 칸이 「없음」 뿐입니다 — 경계(입력이 비었을 때 · 너무 많을 때 등)와 오류(실패했을 때 등) 가운데 이 기능에 해당하는 상황이 빠졌는지 확인해 한 줄씩 적습니다. "
            "확인해 보니 정말 해당하는 상황이 없으면 「없음 — 그 까닭」 처럼 까닭을 한 줄 붙입니다(까닭이 있으면 이 확인은 지나갑니다)"
            for f in human_features(text) if f["상태"] == "확정" and f["칸"].get(EXCEPT_SECTION) and _is_none_only(f["칸"][EXCEPT_SECTION])]


# shortcut: 칸이 있는지(제목 줄)만 보고 칸 안의 줄이 정상 · 경계 · 오류 상황을 정말 다뤘는지는 못 본다(칸 안의 「없음」 은 위 명세-4 · 명세-6 이 보고, 경계 상황은 「중요한 오류·예외」 칸의 「경계:」 줄을 명세-9 가 봄), 고칠 때 = 놓침이 실측될 때(경계 상황은 T4 부터 새 설치에서 명세-9 가 오류·예외 칸의 「경계:」 줄로 거절)
def missing_section_problems(project, text):
    """명세-7(K18b · REQ-H04-32): 확정한 기능에 「정상 작동 확인 기준」 · 「중요한 오류·예외」 칸이 아예 없으면(제목이 없음) 거절한다. 사용자가 빼도 된다고 한 「뺀 칸: 칸 이름 〔말씀 N〕」 줄(말씀 N 이 말씀기록에 있음)이 있으면 지나간다."""
    if not idea_scope.applies(project, text):
        return []
    import idea_check
    out = []
    for f in human_features(text):
        if f["상태"] != "확정":
            continue
        waived = set()
        for sec in f["칸"]:
            m = idea_check.WAIVER.match("#### " + sec)
            if m and spoken_log.by_number(project, int(m.group(2))) is not None:
                waived.add(m.group(1).strip())
        for sec in (CRITERION_SECTION, EXCEPT_SECTION):
            if sec not in f["칸"] and sec not in waived:
                out.append(f"기능 「{f['이름']}」 에 「{sec}」 칸이 없어 " + ("정상 상황" if sec == CRITERION_SECTION else "경계 · 오류 상황") + "이 빠져 있습니다 — 「#### " + sec + "」 칸을 만들고 해당하는 상황을 한 줄 적습니다"
                           "(아직 정하지 않았으면 「확인 필요: 무엇을 정하지 않았는지」, 정말 없으면 「없음 — 그 까닭」). 사용자가 이 칸을 빼도 된다고 말씀하셨으면 「#### 뺀 칸: " + sec + " 〔말씀 N〕」 줄을 적습니다")
    return out


EDGE_MARK_KEY = "명세 경계 검사"  # 흐름켬.json 의 칸: 새 설치만 「경계:」 줄을 거절로 거는 표시(옛 명세가 갑자기 막히지 않게 · 설치 도구 adapters/claude-code/build.py 가 남김)
EDGE_MARK_VALUE = "경계줄"
EDGE_LINE = re.compile(r"^(?:[-*]\s*)?경계(?:\s*상황)?\s*[:：]\s*(.*)$")


def edge_strict(project):
    """T4 REQ-H04-32: 「경계:」 줄을 요구하는 새 설치인가. 흐름켬.json 에 표시가 있고, 이 규칙 전에 첫 승인을 받은 옛 명세(legacy_form)가 아니어야 한다. 표시 파일을 못 읽으면 옛 설치로 본다(새 검사를 걸지 않음)."""
    try:
        with open(os.path.join(project, "흐름켬.json"), encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as _err:  # 표시 파일이 없거나 못 읽으면 옛 설치로 본다(새 검사를 걸지 않음 · 설치 도구가 새 설치에만 남김)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:edge_strict", _err, project)
        return False
    return isinstance(data, dict) and data.get(EDGE_MARK_KEY) == EDGE_MARK_VALUE and not legacy_form(project)


def _edge_covered(lines):
    """오류·예외 칸의 줄에 경계 상황이 다뤄져 있는가: 「경계: 내용」 줄(내용이 있고 까닭 없는 「없음」 뿐이 아님) · 칸 전체가 「없음 — 까닭」 한 줄일 때 참."""
    for ln in lines:
        m = EDGE_LINE.match(ln.strip())
        if m:
            body = m.group(1).strip(" .。")
            if body and body != "없음":
                return True
    body = [re.sub(r"^[-*]\s*", "", x).strip() for x in lines]
    return len(body) == 1 and body[0].startswith("없음") and len(body[0].strip(" .。")) > len("없음")  # 칸 전체가 「없음 — 까닭」 이면 경계도 없다는 까닭이 이미 적힌 것(명세-6 이 받는 꼴)


# shortcut: 「경계:」 로 시작하는 줄이 오류·예외 칸에 있고 내용이 있는지만 본다(적은 경계가 이 기능의 진짜 경계인지 · 빈 값 · 가장 큰 값 · 동시에 같은 경계가 빠졌는지는 못 봄 — 문안 5-1 과 사용자 확인이 봄 · 경계 줄 없이 「오류」 줄에 경계를 풀어 쓴 명세는 줄을 하나 더 적게 함), 고칠 때 = 놓침이나 잘못 막힘이 실제로 나올 때
def edge_line_problems(project, text):
    """명세-9(T4 · REQ-H04-32): 새 설치에서 확정한 기능의 「중요한 오류·예외」 칸에 「경계:」 줄(경계 상황 또는 「경계: 없음 — 까닭」)이 없으면 거절한다. 칸 자체가 없는 기능은 명세-7 이 거절한다."""
    if not idea_scope.applies(project, text) or not edge_strict(project):
        return []
    return [f"기능 「{f['이름']}」 의 「{EXCEPT_SECTION}」 칸에 「경계:」 줄이 없습니다 — 경계 상황은 오류와 따로 한 줄로 적습니다. 이 기능에서 값이 비었을 때 · 가장 크거나 많을 때 · 동시에 여럿이 할 때 · 찾는 것이 없을 때 "
            "어떻게 되는지를 `- 경계: …` 줄로 적습니다(예: `- 경계: 공지가 하나도 없을 때는 빈 목록 안내를 보인다.`). 사용자가 아직 정하지 않았으면 `- 경계: 확인 필요: 무엇을 정하지 않았는지`, "
            "확인해 보니 이 기능에 해당하는 경계가 정말 없으면 `- 경계: 없음 — 그 까닭` 으로 까닭을 붙입니다(사용자가 말하지 않은 경계는 지어 적지 않습니다)"
            for f in human_features(text)
            if f["상태"] == "확정" and EXCEPT_SECTION in f["칸"] and not _edge_covered(f["칸"][EXCEPT_SECTION])]


def said_number_problems(project, text):
    """말씀근거-2(T8 · REQ-H04-08 · 16 · 30): 확정 기능의 확인 기준에 적힌 수가 사용자 말씀에 있다. 검사 본체는 core/said_basis.py 이고 이 파일은 승인 경로(HUMAN_ITEMS)에 잇기만 한다(said_basis 가 이 파일을 함수 안에서 불러오므로 여기서도 함수 안에서만 가져온다)."""
    import said_basis
    return said_basis.number_problems(project, text)


def _said_item(name):
    """말씀근거 항목 하나(T16 · said_basis 의 함수 이름)를 승인 경로의 거절 함수로 만든다(said_number_problems 와 같은 이음 — 함수 안에서만 가져온다)."""
    def run(project, text):
        import said_basis
        return getattr(said_basis, name)(project, text)
    return run


ONE_MEANING_SPLIT = re.compile(r"[.!?。]\s+(?=\S)|;\s*|\s그리고\s|\s또한\s|\s동시에\s")


# shortcut: 한 줄 안의 뜻이 둘인지는 문장 끝이 중간에 있거나 「;」 · 「그리고」 · 「또한」 · 「동시에」 낱말이 있는지로만 봄(「~하고 ~한다」 처럼 이어 쓴 두 뜻 · 쉼표로 이은 두 뜻은 놓침 · 하나의 뜻을 길게 풀어 쓴 줄이 걸릴 수 있음 — 그때는 줄을 둘로 나누거나 낱말을 빼면 지나감), 고칠 때 = 놓침이나 잘못 막힘이 실제로 나올 때
def one_meaning_problems(project, text):
    """명세-8(T8 · REQ-H04-33 ·  단계가 넘어갈 때): 확정한 기능의 정상 작동 확인 기준 한 줄에는 한 뜻만 있다. 줄 하나에 확인할 일이 둘 이상 섞여 있으면 거절한다(「확인 필요」 줄은 보지 않는다)."""
    if not idea_scope.applies(project, text):
        return []
    out = []
    for f in human_features(text):
        if f["상태"] != "확정":
            continue
        for line in f["칸"].get(CRITERION_SECTION, []):
            body = re.sub(r"^[-*]\s*", "", MARK.sub("", line)).strip()
            if not body or body == "없음" or "확인 필요" in body or _unconfirmed(line):
                continue
            parts = [p for p in ONE_MEANING_SPLIT.split(body) if p and p.strip(" .")]
            if len(parts) >= 2:
                out.append(f"기능 「{f['이름']}」 의 정상 기준 「{_cut(body)}」 한 줄에 확인할 일이 둘 이상 들어 있는 것으로 보입니다 — 직접 해 보고 됐는지 아닌지 가를 수 있는 일 하나가 한 줄이 되게 줄을 나눠 적습니다"
                           "(예: 「올리면 목록에 보인다」 · 「올린 글은 수정할 수 있다」 를 각각 한 줄로). 하나의 일을 길게 풀어 쓴 것이라면 낱말(「그리고」 · 「또한」 · 「동시에」 · 세미콜론)을 빼고 한 문장으로 고쳐 씁니다")
    return out


HUMAN_ITEMS = (  # (이름, 요구 번호, 거절 함수) — 항목이 늘면 줄만 늘린다
    ("명세-2", ("REQ-H02-07",), evidence_problems),
    ("명세-3", ("REQ-H04-11",), risk_link_problems),
    ("명세-4", ("REQ-H04-09", "REQ-H04-32"), criterion_problems),
    ("명세-6", ("REQ-H04-32",), empty_exception_problems),  # K4: 오류 · 예외 칸이 까닭 없는 「없음」뿐인 확정 기능
    ("명세-7", ("REQ-H04-32",), missing_section_problems),  # K18b: 정상 · 오류 칸이 아예 없는 확정 기능(뺀 칸 허락 줄이 없을 때)
    ("명세-8", ("REQ-H04-33",), one_meaning_problems),  # T8: 확인 기준 한 줄에 여러 뜻이 든 확정 기능
    ("명세-9", ("REQ-H04-32",), edge_line_problems),  # T4: 오류 · 예외 칸에 「경계:」 줄이 없는 확정 기능(새 설치만)
    ("말씀근거-2", ("REQ-H04-08", "REQ-H04-16", "REQ-H04-30"), said_number_problems),  # T8: 사용자가 말하지 않은 수 조건(said_basis.number_problems 를 승인 경로에 잇는다)
    ("말씀근거-1", ("REQ-H04-14",), _said_item("criteria_problems")),  # T16: 확정 기능의 설명 · 확인 기준 칸이 비어 있지 않다(말씀 기록이 없으면 지나감)
    ("말씀근거-3", ("REQ-H04-24",), _said_item("recovery_problems")),  # T16: 사용자가 승인하지 않은 복구 정책(말씀 기록이 없으면 지나감)
    ("말씀근거-4", ("REQ-H03-83",), _said_item("invented_feature_problems")),  # T16: 사용자 말씀에 없는 기능
    ("말씀근거-5", ("REQ-H03-09",), _said_item("held_problems")),  # T16: 보류하신 말씀을 확정 근거로 단 줄
)


AI_ITEM = ("명세-5", ("REQ-H04-04", "REQ-H04-09", "REQ-H04-10", "REQ-H04-31", "REQ-H04-40"))  # K4: 낱말로 못 가리는 요구 다섯은 승인하는 때에만 작은 AI 가 읽는다(core/spec_judge.py · 미리 보기에서는 부르지 않는다)


def human_problems(project, text, judge=True):
    """사람용 명세 승인 때 돌리는 거절 항목 → [(항목 이름, 문제 글)]. judge 가 거짓이면(승인 미리 보기) 작은 AI 판정은 부르지 않는다."""
    out = [(name, msg) for name, _, fn in HUMAN_ITEMS for msg in fn(project, text)]
    if judge:
        import spec_judge  # spec_judge 가 이 파일을 불러오므로 함수 안에서만 가져온다
        out += [(AI_ITEM[0], msg) for msg in spec_judge.problems(project, text)]
    return out


def _glossary(project):
    try:
        with open(os.path.join(project, GLOSSARY), encoding="utf-8-sig") as f:
            data = json.load(f)
        return [t for t in (data.get("용어") or []) if isinstance(t, dict) and t.get("이름")]
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_glossary", _err, project)
        return []  # 용어집을 못 읽으면 용어 목록이 비어 용어 대조를 건너뛴다


EXPLAIN_AFTER = re.compile(r"^\s*(?:[（(][^)）\n]{4,}[)）]|(?:은|는|이란|란)\s[^.\n]{4,}|[—–]\s*\S)")


def glossary_notes(project, text):
    """명세-1(REQ-H02-36 · 37 · 38 · 39 · H04-04 · 39 · 40): 용어집 파일이 있을 때만 문서에서 대화용 이름이 쓰인 곳 · 풀이 없이 처음 나온 용어를 찾아 보인다(거절하지 않는다 · 파일이 없으면 빈 목록)."""
    out = []
    for t in _glossary(project):
        for alias in t.get("대화용 이름") or []:
            if alias and alias in text:
                out.append(f"문서에는 정한 이름 「{t['이름']}」 을 그대로 두는데 대화용 이름 「{alias}」 이 쓰였습니다")
        m = re.search(re.escape(t["이름"]), text)
        if m and t.get("풀이") and not EXPLAIN_AFTER.match(text[m.end():m.end() + 80]):
            out.append(f"「{t['이름']}」 이 처음 나오는 곳에 풀이가 붙어 있지 않습니다(용어집 풀이: {t['풀이']})")
    return out


def _vague_lines(features):
    return [f"{f['이름']}: {_cut(line)}" for f in features for line in f["칸"].get("정상 작동 확인 기준", []) if "확인 필요" in line]


def _cross_note(project):
    import spec_review
    rec = spec_review.read_record(project, "1차")
    if not rec:
        return None
    many = [u for u in rec.get("미해결") or [] if u.get("판정") == "여러 요구 빠짐"]
    return (f"다른 AI 대조(1차): {rec.get('상태', '?')} · 풀리지 않은 줄 {len(rec.get('미해결') or [])}개 · 그 가운데 「한 줄에 한 뜻」 이 아니라고 본 줄 {len(many)}개"
            + (": " + _short([str(u.get("원문")) for u in many]) if many else ""))


def term_line(project, text, feats):
    """확정 전에 확인하실 것의 6번(K14 REQ-H02-39): 사람용 명세를 승인할 때 쓰는 용어와 뜻(용어 칸)을 함께 확정한다. 용어집이 있으면 쓰는 용어와 뜻을 보이고, 없으면 없다는 사실과
    뜻을 정해 두지 않은 기호 꼴을 보인다(거절하지 않는다 — 막다른 길을 만들지 않음). 답 검사가 같은 용어집으로 답을 대조한다(core/answer_audit.py)."""
    import symbol_check  # 이 파일 위쪽에서는 가져오지 않는다(답 끝 훅 쪽 모듈과 서로 물리지 않게)
    base = symbol_check.clean("\n".join(ln for f in feats for sec in BASE_SECTIONS for ln in f["칸"].get(sec, [])))
    loose = symbol_check.unexplained(base, project)
    terms = _glossary(project)
    if terms:
        shown = [f"{t['이름']} = {t.get('풀이') or '(풀이 없음)'}" for t in terms]
        problems = glossary_notes(project, text) + ([f"뜻을 정해 두지 않은 기호 꼴 {' · '.join(loose)}(용어집에 이름과 뜻을 적거나 이름 옆에 뜻을 붙입니다)"] if loose else [])
        return f"6. 용어 확인(용어집 기준 · 쓰는 용어와 뜻): {_short(shown)} · 고칠 곳: {_short(problems)}"
    why = "용어집을 읽을 수 없습니다" if os.path.exists(os.path.join(project, GLOSSARY)) else "용어집이 아직 없습니다"
    return (f"6. 용어 확인: {why} — 명세에 쓰는 용어와 뜻을 함께 정해 두지 않았습니다(쓰는 전문 용어 · 기호가 있으면 용어집.json 에 이름과 뜻을 적어 함께 확정합니다)."
            + (f" 뜻을 정해 두지 않은 기호 꼴: {' · '.join(loose)}." if loose else ""))


def human_notes(project, text):
    """「확정 전에 확인하실 것 — 사람용 명세」 문안을 문서에서 채운다(사용자께 승인을 여쭙기 전에 그대로 보인다 · 줄마다 다섯 개까지)."""
    feats = [f for f in human_features(text) if f["상태"] != "제외"]
    aimark = [f"{f['이름']}: {_cut(line)}" for f in feats for sec in BASE_SECTIONS for line in f["칸"].get(sec, []) if AI_MARK.search(line)]
    delegated = [r.get("범위", "") for r in (idea_scope.parse(text) or []) if r.get("상태") == "맡김"]
    vague = _vague_lines(feats)
    ways = [f"{f['이름']}: {_cut((f['칸'].get('정상 작동 확인 기준') or ['(비어 있음)'])[0])}" for f in feats if f["상태"] == "확정"]
    lines = ["확정 전에 확인하실 것 — 사람용 명세",
             f"1. 아직 「확인 필요」 로 둔 곳 {len(vague)}개: {_short(vague)} — 지금 정하지 않으셔도 됩니다.",
             f"2. 기능마다 직접 해 보실 확인 방법: {_short(ways)} — 해 볼 수 없는 문장이 있으면 말씀해 주세요.",
             f"3. 제가 해석해 옮긴 곳 {len(aimark) + len(delegated)}개(〔AI 해석〕 표시 · 맡기신 기능): {_short(aimark + [d + ' (맡기심)' for d in delegated])}",
             f"4. 명세에 옮긴 큰 위험: {_short(_hit_risks(project))}"]
    cross = _cross_note(project)
    if cross:
        lines.append("5. " + cross)
    bare = [f"{f['이름']}: {sec}" for f in feats if f["상태"] == "확정" for sec in (EXCEPT_SECTION, "조건·미정·의존성") if f["칸"].get(sec) and _is_none_only(f["칸"][sec])]
    if bare:  # REQ-H04-32: 경계 · 오류 상황이 정말 없는지는 뜻이라 코드가 못 가림 — 「없음」 이라고만 적힌 칸을 사용자께 보인다
        lines.append(f"5-1. 「없음」 이라고만 적고 까닭을 적지 않은 칸 {len(bare)}개: {_short(bare)} — 정말 해당하는 상황(경계 · 오류)이 없는지 봐 주세요.")
    lines.append(term_line(project, text, feats))
    import spec_judge  # K4: 작은 AI 명세 점검을 하지 못한 적이 있으면 그 사실을 보인다(허락과 관련 없는 판정이라 막지 않고 숫자로만)
    missed = spec_judge.note(project)
    lines += ["7. " + missed] if missed else []
    old = [f"{f['이름']}: {_cut(re.sub(MARK, '', ln).strip())}" for f in feats for ln in f["옛"]]
    if old and legacy_form(project):  # K14 REQ-H04-39 · K20: 이미 승인받은 옛 명세일 때만(새 명세는 거절 항목이 같은 일을 한다): 기본 계층 줄 끝에 직접 적은 옛 꼴 표지는 계속 받되(막다른 길을 만들지 않음) 기능 끝 상세 묶음의 대응표로 옮기게 알린다
        lines.append(f"8. 기본 계층의 줄 끝에 〔말씀 N〕 을 직접 적은 옛 꼴 {len(old)}곳: {_short(old)} — 지금은 받지만, 다음에 고칠 때 기능 끝 「#### 상세」 묶음의 「줄 → 말씀」 대응표로 옮깁니다.")
    return lines


# ==== 설계 계획 ====
def _blocks(text, head):
    """설계계획.md 의 「### head: 이름」 묶음 → [{이름, 칸: {칸 이름: 값}}] (tech_decision.parse_blocks 와 같은 문법 · 묶음 머리만 다름)."""
    blocks, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^###\s*" + re.escape(head) + r"\s*[:：]\s*(.*)$", line.strip())
        if m:
            cur = {"이름": m.group(1).strip() or "(이름 없음)", "칸": {}}
            blocks.append(cur)
        elif line.startswith("#"):
            cur = None
        elif cur is not None:
            f = re.match(r"^-\s*([^:：]+?)\s*[:：]\s*(.*)$", line.strip())
            if f:
                cur["칸"].setdefault(f.group(1), f.group(2).strip())
    return blocks


def _section_lines(text, head):
    """「## head」 절의 비지 않은 줄(절이 없으면 None)."""
    lines, inside = None, False
    for line in text.splitlines():
        if line.startswith("#"):
            inside = re.match(r"^##\s*" + re.escape(head) + r"\s*$", line.strip()) is not None
            if inside:
                lines = []
        elif inside and line.strip():
            lines.append(line.strip())
    return lines


def _cell(block, name):
    return (block["칸"].get(name) or "").strip()


def _strict_blocks(project, text):
    """새 칸(영향 영역 · 구분)을 쓰는 설계 계획의 결정 묶음(옛 꼴 계획은 빈 목록 — tech_decision.strict_on 과 같은 조건)."""
    blocks = tech_decision.parse_blocks(text)
    return blocks if tech_decision.strict_on(project, blocks) else []


def no_impact_problems(project, text):
    """설계-1(REQ-H01-10): 사용자에게 영향이 없는(영향 영역 「없음」) 결정이 「승인할 것」 으로 올라가 있지 않고, AI 가 정하는 결정은 이름 · 까닭이 기술결정목록에 남을 수 있게 까닭이 있다."""
    out = []
    for b in _strict_blocks(project, text):
        if _cell(b, tech_decision.AREA_CELL) != tech_decision.NONE:
            continue
        kind = _cell(b, tech_decision.KIND_CELL)
        if kind == tech_decision.APPROVE:
            out.append(f"결정 「{b['이름']}」 은 영향 영역이 「없음」 인데 「승인할 것」 으로 올라 있습니다(사용자께 새로 허락을 받지 않습니다) — 「구분」 을 「AI 가 정함」 으로 고치고 까닭을 적으면 AI 가 정하고 기술결정목록.md 에 남습니다")
        elif kind == tech_decision.AI_DECIDES and not _cell(b, "까닭"):
            out.append(f"결정 「{b['이름']}」 은 AI 가 정하는 결정인데 「까닭」 이 비었습니다 — 까닭을 한 줄 적으면 기술결정목록.md 에 이름과 까닭이 남습니다")
    return out


def _omitted_names(text):
    return [b["이름"] for b in tech_decision.omitted_blocks(text)]


# shortcut: 위험 이름 글자가 「## 막는 장치」 줄 머리(쌍점 앞) 또는 「빠진 것」 이름에 있는지만 본다(장치가 정말 그 위험을 막는지는 사람이 봄 · 보안 · 백업 · 알림 장치는 낱말로만 알아봄), 고칠 때 = 낱말에 안 걸리는 장치 줄이 실제로 나올 때
def device_problems(project, text):
    """설계-2(REQ-H05-60 · S3-02): 위험짚기에서 「해당」 인 공통 위험마다 설계 계획에 막는 장치 줄이 있고(장치를 넣지 못하면 「빠진 것」 으로 옮김), 보안 · 백업 · 알림 장치 줄은 위험짚기의 보안 수준 줄을 가리킨다."""
    hits = _hit_risks(project)
    if not hits:
        return []
    lines = _section_lines(text, DEVICE_SECTION)
    heads = [re.split(r"[:：]", re.sub(r"^[-*]\s*", "", ln), 1)[0] for ln in (lines or [])]
    missing = [n for n in hits if not any(n in h for h in heads) and not any(n in o for o in _omitted_names(text))]
    out = []
    if missing:
        out.append("위험짚기에서 「해당」 으로 정한 위험을 막는 장치 줄이 설계 계획에 없습니다: " + _short(missing) + f". 설계계획.md 에 「## {DEVICE_SECTION}」 절을 두고 위험마다 `- 위험 이름: 막는 장치` 한 줄을 적습니다. "
                   "장치를 넣을 수 없는 위험이면 「## 넣지 못한 것」 의 「### 빠진 것: 이름」 으로 옮기고 무엇이 빠졌고 그래서 생길 수 있는 일을 적습니다(넘어갈지는 사용자가 정합니다)")
    level = risk_check.LEVEL_LABELS
    loose = [_cut(ln) for ln in (lines or []) if DEVICE_WORDS.search(ln) and not re.search(SECURITY_LEVEL + r"\s*[:：]?\s*(?:" + "|".join(level) + ")", ln)]
    if loose:
        out.append("보안 · 백업 · 알림 장치 줄이 위험짚기의 보안 수준 줄을 가리키지 않습니다: " + _short(loose) + f". 줄 끝에 (보안 수준: {level[0]}) 처럼 위험짚기.md 의 「보안 수준」 줄({' · '.join(level)}) 가운데 이 장치가 맞추는 줄의 이름을 적습니다. 처음에는 가볍게, 구상 때 정한 보안 수준에 맞춥니다")
    return out


def omitted_blank_problems(project, text):
    """설계-3(REQ-H05-57): 「넣지 못한 것」 마다 무엇이 빠졌고 그래서 생길 수 있는 일이 비어 있지 않다."""
    return [f"빠진 것 「{b['이름']}」 의 「{c}」 이 비었습니다 — 필요하지만 만들 수 없어 넣지 않은 것은 무엇이 빠졌고 그래서 생길 수 있는 일을 쉬운 말로 적어 사용자께 알립니다"
            for b in tech_decision.omitted_blocks(text) for c in tech_decision.OMIT_CELLS if not _cell(b, c)]


def _scope_messages(project, text):
    """tech_decision.scope_problems 를 새 칸을 쓰고 뜻 분류를 쓰는 계획에서만 돌린다(design_issues 가 점검만 하던 같은 조건)."""
    import spec_review
    blocks = _strict_blocks(project, text)
    if not blocks or not spec_review.class_required(project) or not any(tech_decision.AREA_CELL in b["칸"] for b in blocks):
        return []
    return tech_decision.scope_problems(project, text, blocks)


def hard_condition_problems(project, text):
    """설계-5(REQ-H05-16): 늦게 바꾸기 어려운 조건 네 칸(시스템 구성 · 보안 · 데이터 · 배포)이 비어 있지 않고 보안을 미루지 않는다."""
    return [m for m in _scope_messages(project, text) if tech_decision.SECTION in m or "「보안」" in m]


def now_later_problems(project, text):
    """설계-3(REQ-H05-59): 결정마다 지금 필요 · 나중에 구분이 있고, 나중에는 지금 만들지 않는 까닭이 있으며 지금 만들 일(작업 장부)에 들지 않는다."""
    return [m for m in _scope_messages(project, text) if tech_decision.SECTION not in m and "「보안」" not in m]


def pending_value_problems(project, text):
    """설계-3(REQ-H05-61): 「### 미정: 이름」 묶음(아직 정하지 않았거나 사용자께 여쭙는 중인 값)마다 정해질 때까지의 동작이 있다."""
    return [f"미정 값 「{b['이름']}」 에 「- {PENDING_CELL}:」 줄이 없거나 비었습니다 — 값이 정해질 때까지 프로그램이 어떻게 움직이는지(예: 기본값으로 계속 · 그 기능만 쉼)를 적어 프로그램 전체가 멈추지 않게 합니다"
            for b in _blocks(text, "미정") if not _cell(b, PENDING_CELL)]


def cost_unblockable_problems(project, text):
    """설계-3(REQ-H01-60): 비용 영역 결정이 있으면 훅이 막지 못하는 유료 명령을 적는 「막지 못하는 것」 칸이 비어 있지 않다."""
    return [f"비용에 닿는 결정 「{b['이름']}」 에 「- {UNBLOCKABLE_CELL}:」 줄이 없거나 비었습니다 — 비용 명령 목록에 없어 훅이 막지 못하는 유료 명령을 쉬운 말로 적습니다(없으면 「없음」 과 까닭)"
            for b in _strict_blocks(project, text) if "비용" in tech_decision.split_areas(_cell(b, tech_decision.AREA_CELL))[0] and not _cell(b, UNBLOCKABLE_CELL)]


BASE_LAYER_SECTIONS = ("가정", "제약")  # 설계계획.md 의 「## 가정」 · 「## 제약」 절(기본 계층에서 쉬운 말로 보이는 칸 · 결정은 「### 결정:」 묶음)


def base_layer_problems(project, text):
    """설계-6(REQ-H05-19): 기본 계층에 「## 가정」 · 「## 제약」 절이 있고 비어 있지 않다(쓸 것이 없으면 「없음」 과 까닭). 절을 아예 안 쓴 계획도 거절한다(「옛 꼴 계획은 절이 없어도 지나감」 예외를 없앰)."""
    out = []
    for head in BASE_LAYER_SECTIONS:
        lines = _section_lines(text, head)
        if lines is None:
            out.append(f"설계계획.md 에 「## {head}」 절이 없습니다 — 이 계획이 기대는 {head}을 「## {head}」 절에 쉬운 말로 한두 줄 적습니다(정말 없으면 「없음」 과 까닭)")
        elif not lines:
            out.append(f"설계계획.md 의 「## {head}」 절이 비어 있습니다 — 이 계획이 기대는 {head}을 쉬운 말로 한두 줄 적습니다(정말 없으면 「없음」 과 까닭)")
    return out


# shortcut: 「구조에 영향: 예」 값은 AI 가 적은 것을 믿음(영향이 있는데 「아니오」 라고 적은 결정은 문안 6-1 이 영향 영역이 있는 「아니오」 결정으로 사용자께 보일 뿐 가려내지 못함), 고칠 때 = 구조를 바꾼 결정이 「아니오」 로 지나간 일이 실제로 나올 때
def structure_record_problems(project, text):
    """설계-7(REQ-H05-22): 구조에 영향을 주는 결정(「구조에 영향: 예」)은 결정마다 따로 까닭 · 배경 · 결과가 모두 적혀 나중에 찾아볼 수 있다."""
    out = []
    for b in tech_decision.parse_blocks(text):
        if _cell(b, "구조에 영향") != "예":
            continue
        blank = [c for c in ("까닭", "배경", "결과") if not _cell(b, c)]
        if blank:
            out.append(f"구조에 영향을 주는 결정 「{b['이름']}」 의 {' · '.join(blank)} 이 비었습니다 — 구조를 바꾸는 결정은 배경(왜 필요해졌나) · 결정(까닭) · 결과(그래서 무엇이 달라지나)를 결정 묶음마다 따로 한 줄씩 적어 나중에 찾아볼 수 있게 합니다")
    return out


DESIGN_ITEMS = (  # (이름, 요구 번호, 거절 함수) — 항목이 늘면 줄만 늘린다
    ("설계-1", ("REQ-H01-10",), no_impact_problems),
    ("설계-6", ("REQ-H05-19",), base_layer_problems),
    ("설계-7", ("REQ-H05-22",), structure_record_problems),
    ("설계-2", ("REQ-H05-60", "REQ-S3-02"), device_problems),
    ("설계-3", ("REQ-H05-57",), omitted_blank_problems),
    ("설계-3", ("REQ-H05-59",), now_later_problems),
    ("설계-3", ("REQ-H05-61",), pending_value_problems),
    ("설계-3", ("REQ-H01-60",), cost_unblockable_problems),
    ("설계-5", ("REQ-H05-16",), hard_condition_problems),
)


def design_problems(project, text):
    """설계 계획 승인 때 돌리는 거절 항목 → [(항목 이름, 문제 글)]."""
    import req_trace  # REQ-H07-116(F14): 설계 결정마다 관련 요구와 까닭이 있고 그 요구가 사람용 명세 말과 이어져 있어야 체크리스트의 줄이 설계 계획 항목으로 이어진다 — 항목은 req_trace.DESIGN_LINK_ITEMS 한 곳
    # 실패 11 묶음 1(REQ-H05-23 · H05-56): 기술 결정 확인 표(tech_decision.CONFIRM_ITEMS)도 승인 때 돌린다 — 표만 있고 승인 경로에서 부르지 않았다
    return [(name, msg) for name, _, fn in DESIGN_ITEMS + req_trace.DESIGN_LINK_ITEMS + tech_decision.CONFIRM_ITEMS for msg in fn(project, text)]


def _approved_blocks(project):
    """지난 승인판 설계계획(승인본 폴더 사본)의 결정 묶음(없으면 빈 목록)."""
    try:
        with open(os.path.join(project, "승인.json"), encoding="utf-8") as f:
            ver = (json.load(f).get("설계계획") or {}).get("판")
        import spec_pipeline  # 사본 경로는 spec_pipeline.kept_copy_path 한 곳에서만 계산한다(G7d 새-하-3 · 서로 불러오므로 함수 안에서 불러옴)
        with open(spec_pipeline.kept_copy_path(project, "설계계획", ver), encoding="utf-8") as f:
            return tech_decision.parse_blocks(f.read())
    except (OSError, ValueError, AttributeError, TypeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_approved_blocks", _err, project)
        return []  # 설계 계획 사본을 못 읽으면 기술 결정 블록이 없다(빈 목록) · 승인 사본이 없는 프로젝트와 같게 다룬다


def _cost_unlisted(project):
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            return [str(u.get("what", "?")) for u in json.load(f).get("cost_unlisted") or [] if isinstance(u, dict)]
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_cost_unlisted", _err, project)
        return []  # project.json 을 못 읽으면 비용 목록 밖 항목이 없는 것으로 보인다 · 안내 줄만 빠진다


def _new_parts(project):
    out = []
    try:
        with open(os.path.join(project, "새부품확인.jsonl"), encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    e = json.loads(line)
                    out.append(str(e.get("name") or e.get("이름") or "?"))
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_new_parts", _err, project)
        pass  # 못 읽는 줄 뒤는 건너뛰고 그때까지 모은 이름을 돌려준다(보임 줄만 빠진다)
    return list(dict.fromkeys(out))


def design_notes(project, text):
    """「확정 전에 확인하실 것 — 설계 계획」 문안을 문서에서 채운다(사용자께 승인을 여쭙기 전에 그대로 보인다 · 줄마다 다섯 개까지 · 마지막 줄이 승인 요청의 마친 것 · 보류한 것 · 넘길 것 칸)."""
    blocks = tech_decision.parse_blocks(text)
    kept = {b["이름"]: b["칸"] for b in _approved_blocks(project)}
    core = lambda f: {k: v for k, v in f.items() if k not in tech_decision.CHANGED_CELLS}  # noqa: E731
    changed = [f"{b['이름']}(바뀌는 점: {_cell(b, '바뀌는 점') or '적지 않음'})" for b in blocks if b["이름"] in kept and core(kept[b["이름"]]) != core(b["칸"])]
    hard = tech_decision.hard_cells(text) or {}
    omitted = [f"{b['이름']} → 생길 수 있는 일: {_cut(_cell(b, '생길 수 있는 일') or '적지 않음')}" for b in tech_decision.omitted_blocks(text)]
    costly = [f"{b['이름']} → 막지 못하는 것: {_cut(_cell(b, UNBLOCKABLE_CELL) or '적지 않음')}" for b in blocks if "비용" in tech_decision.split_areas(_cell(b, tech_decision.AREA_CELL))[0]]
    costly += [f"{w}(목록에 없어 막지 못함)" for w in _cost_unlisted(project)]
    later = [b["이름"] for b in blocks if _cell(b, tech_decision.WHEN_CELL) == tech_decision.LATER]
    pending = [b["이름"] for b in _blocks(text, "미정")]
    passed = [b["이름"] for b in tech_decision.omitted_blocks(text) if "〔말씀" in _cell(b, tech_decision.SKIP_CELL)]
    lines = ["확정 전에 확인하실 것 — 설계 계획",
             f"1. 앞서 정하신 것과 달라지는 결정 {len(changed)}개: {_short(changed)}",
             f"2. 나중에 바꾸기 어려운 것(자료를 두는 곳 · 보안 · 올리는 곳): {_short([f'{k}: {_cut(v)}' for k, v in hard.items()])}",
             f"3. 필요하지만 이번에 넣지 못한 것과 그래서 생길 수 있는 일 {len(omitted)}개: {_short(omitted)}",
             f"4. 돈이 드는 것과 막지 못하는 돈 드는 명령: {_short(costly)}",
             f"5. 이번에 만들지 않고 미뤄 둔 것 {len(later) + len(pending)}개: {_short(later + [p + ' (값 미정)' for p in pending])}",
             "승인 요청(설계 계획 승인을 받는 글의 세 칸)",
             f"- 마친 것: 설계 결정 {len(blocks)}개",
             f"- 보류한 것: {_short(later + pending)}",
             f"- 넘길 것: {_short(passed or [o.split(' →')[0] for o in omitted])}"]
    devices = [ln for ln in (_section_lines(text, DEVICE_SECTION) or []) if DEVICE_WORDS.search(ln)]
    if devices:
        lines.append("장치와 보안 수준: " + _short([_cut(d, 60) for d in devices]))
    names = [b["이름"] for b in blocks]
    if names or _new_parts(project):
        lines.append(f"결정 목록과 새 부품: 결정 {_short(names)} / 새 부품 {_short(_new_parts(project))}")
    if blocks:  # REQ-H05-19: 기본 계층에서 주요 결정 · 가정 · 제약을 한 줄씩 쉬운 말로 본다
        assume = _section_lines(text, "가정") or []
        limit = _section_lines(text, "제약") or []
        lines.append(f"6. 주요 결정 · 가정 · 제약(쉬운 말): 결정 {len(blocks)}개 — " + _short([f"{b['이름']}({_cut(_cell(b, '까닭') or '까닭 적지 않음', 24)})" for b in blocks])
                     + f" · 가정: {_short([_cut(x, 30) for x in assume]) if assume else '적지 않음'} · 제약: {_short([_cut(x, 30) for x in limit] + [f'{k}: {_cut(v, 20)}' for k, v in hard.items()]) if (limit or hard) else '적지 않음'}")
        odd = [b["이름"] for b in blocks if _cell(b, "구조에 영향") == "아니오" and _cell(b, tech_decision.AREA_CELL) not in ("", tech_decision.NONE)]
        if odd:
            lines.append(f"6-1. 영향 영역이 있는데 「구조에 영향: 아니오」 로 적은 결정 {len(odd)}개: {_short(odd)} — 구조에 정말 영향이 없는지 봐 주세요.")
    import req_trace  # 실패 11 묶음 1(REQ-H05-23 · H03-92): AI 의 추천과 까닭 · 구상 요약에서 이어받지 않은 것을 승인 전에 보인다(함수만 있고 부르지 않았다)
    lines += tech_decision.confirm_notes(project, text) + req_trace.inherit_notes(project, text)
    return lines


# ==== 작업 계획 (H4) ===
PLAN_REPORT = "작업계획보고.md"  # spec_pipeline.py plan-report 가 쓰는 계획 전체 보기 글


def _overview_cells(data):
    """구현차례.json → 계획 전체 보기의 칸 [(칸 이름, 채워졌는가)]. 「동시에 해도 되는 일」 은 도구가 계산해 늘 값이 있으므로 여기서 보지 않는다."""
    rounds = [r for r in data.get("회차") or [] if isinstance(r, dict)]
    time = data.get("들일 시간")
    sessions = time.get("세션 수") if isinstance(time, dict) else time
    return [("이 순서로 정한 까닭", bool(str(data.get("순서 까닭") or "").strip() and str(data.get("먼저 만들 것") or "").strip())),
            ("생략 사항 확인", bool(str(data.get("생략 사항") or "").strip())),
            ("회차 수", bool(rounds)),
            ("회차마다 써 볼 것", bool(rounds) and all(str(r.get("써 볼 것") or "").strip() for r in rounds)),
            ("예산(들일 시간의 세션 수)", isinstance(sessions, int) and not isinstance(sessions, bool) and sessions >= 1)]


# shortcut: 계획 전체 보기는 칸이 비었는지와 낸 글이 지금 계획과 같은지만 본다(승인을 여쭙기 전에 사용자께 실제로 보였는지는 못 봄 — 보고 파일이 아예 없는 평범한 계획도 지나가고, 같은 칸을 confirm-notes 문안이 보인다), 고칠 때 = 보이지 않은 채 승인된 일이 실제로 나올 때
def overview_problems(project, fresh=None):
    """작업-1(REQ-H07-37): 계획 전체 보기(순서 까닭 · 동시에 해도 되는 일 · 생략 사항 · 회차 수 · 회차마다 써 볼 것 · 예산)의 칸이 비어 있지 않고, 이미 낸 계획 전체 보기 글이 있으면 지금 계획과 같다. fresh = (지금 계획으로 만든 보고 글 또는 None, 문제 목록)."""
    import work_plan
    data, _ = work_plan.load_round(project)
    if data is None:  # 구현 차례를 아직 적지 않은 프로젝트는 구현 차례 검사(round-plan · ready)가 그 일을 알린다
        return []
    blank = [name for name, ok in _overview_cells(data) if not ok]
    if blank:
        return ["승인하려는 계획의 「계획 전체 보기」 칸이 비어 있습니다: " + " · ".join(blank) + ". 사용자께 보일 계획 전체 보기는 구현차례.json 에서 만들어지므로 그 칸이 비면 사용자가 무엇을 승인하는지 알 수 없습니다. "
                "구현차례.json 의 그 칸을 이미 사용자와 정한 내용으로 쉬운 말로 채운 뒤(정하지 않은 것은 지어 적지 말고 그 칸만 사용자께 여쭙습니다) `spec_pipeline.py plan-report` 로 계획 전체 보기를 내어 보이고 다시 승인합니다"]
    text, found = fresh if fresh else (None, [])
    try:
        with open(os.path.join(project, PLAN_REPORT), encoding="utf-8-sig") as f:
            shown = f.read().replace("\r\n", "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:overview_problems", _err, project)
        return []  # 보고 파일을 못 읽으면 대조할 글이 없어 빈 목록이다 · 파일이 없을 때와 같다
    if text is not None and not found and shown.strip() != text.strip():
        return [f"이미 낸 계획 전체 보기({PLAN_REPORT})가 지금 계획과 다릅니다(그 뒤에 구현 차례나 작업 장부가 바뀌었습니다). 사용자가 낡은 보고를 보고 승인하시게 될 수 있으니 "
                "`spec_pipeline.py plan-report` 를 다시 불러 새 계획 전체 보기를 내고, 바뀐 곳을 사용자께 쉬운 말로 보인 뒤 승인 말씀을 받습니다"]
    return []


TASK_COUNT_MIN_REQS = 4  # 요구가 이보다 적은(셋 이하) 작은 프로젝트만 작업 수와 요구 수를 견주지 않는다(작업이 요구만큼 있어도 이상하지 않음 · 요구 문장 예외는 명세 변경으로 따로 넣는다)
ORDER_CELL = "먼저 할 요구"  # 요구압축.json 의 묶음 칸: 같은 회차에서 먼저 해야 할 요구(순서가 상관없으면 「없음 — 까닭」)
TASK_COUNT_CELL = "작업 수 까닭"  # 구현차례.json 에 적는 칸: 작업 수에 대해 적어 둔 까닭 — 거절을 풀지 않고 확인 문안 14번에 보이기만 한다


def _plan_req_ids(project):
    """작업으로 세는 요구 번호(기계용 명세의 요구 가운데 「모든 회차 적용」 이 아닌 것 · 명세가 없으면 빈 목록)."""
    import compress_plan
    spec = _json(project, "기계용명세.json") or {}
    exempt = compress_plan.all_round_ids(project)
    return [r.get("id") for r in spec.get("요구") or [] if isinstance(r, dict) and r.get("id") and r.get("id") not in exempt]


# shortcut: 작업 수와 요구 수만 견줌(작업이 정말 필요한 단위로 묶였는지는 뜻이라 문안 7번 「묶은 까닭과 크기」 로 사용자가 봄), 요구 셋 이하의 작은 프로젝트는 견주지 않음, 고칠 때 = 묶지 않은 계획이 숫자만 맞춰 지나간 일이 실제로 나올 때
def task_count_problems(project, fresh=None):
    """작업-5(REQ-H07-135): 작업 수가 요구 수보다 적다 — 요구가 네 개 이상일 때 같거나 많으면 승인을 거절한다. 「작업 수 까닭」 칸을 적어도 풀리지 않는다(문안 14번에 보이기만 함)."""
    tasks, ids = _ledger_rows(project), _plan_req_ids(project)
    if len(ids) < TASK_COUNT_MIN_REQS or len(tasks) < len(ids):
        return []
    return [f"작업이 {len(tasks)}개로 요구 {len(ids)}개보다 적지 않습니다 — 요구를 묶지 않고 하나씩 작업으로 둔 계획일 수 있어 작업 계획 승인을 거절합니다. "
            "같은 파일을 고치거나 같은 기술로 한 번에 구현되는 요구를 한 작업으로 묶어(작업 배정의 「요구」 칸에 요구 번호를 함께 적음) 작업 수를 요구 수보다 적게 줄이면 풀립니다. "
            f"구현차례.json 의 「{TASK_COUNT_CELL}」 칸에 까닭을 적어도 거절은 풀리지 않습니다(그 글은 확정 전 확인 문안 14번에 보이기만 합니다)"]


# shortcut: 묶음에 든 요구마다 이어진 작업 가운데 하나라도 강제 정도가 「미정」 이 아닌 값인지만 봄(값이 맞는지 · 먼저 해야 할 요구(선행)가 맞는지는 뜻이라 묶음의 「배정 까닭」 을 문안 7번이 보임), 고칠 때 = 맞지 않는 강제 정도가 실제로 나올 때
def bundle_assign_problems(project, fresh=None):
    """작업-6(REQ-H07-110): 묶음 안의 요구마다 이어진 작업에 회차가 있고 강제 정도가 정해져 있다(회차 · 작업 단위는 개발 준비 관문이 이미 거절하고, 여기서는 강제 정도가 미정으로 남은 요구를 거절)."""
    import compress_plan
    import work_plan
    data, _ = compress_plan.load(project)
    tasks = _ledger_rows(project)
    if not data or not tasks:
        return []
    exempt = compress_plan.all_round_ids(project)
    blank, no_round = [], []
    for b in compress_plan.bundles(data):
        for rid in compress_plan._ids(b.get("요구")):
            mine = [t for t in tasks if rid in work_plan.ids_of(t.get("요구"))]
            if rid in exempt or not mine:
                continue
            if all((t.get("강제 정도") or "미정").strip() in ("미정", "") for t in mine):
                blank.append(rid)
            if not any(work_plan._has_round(t.get("회차")) for t in mine):
                no_round.append(rid)  # 묶음이 여러 회차에 걸치면 요구마다 회차가 붙어야 한다
    out = []
    if blank:
        out.append(f"묶음에 든 요구 {len(blank)}개({_short(blank)})의 강제 정도가 「미정」 으로 남아 있습니다 — 요구마다 그 요구를 어느 정도로 지킬지(꼭 강제 · 강제할 만함 · 기계로 못 함)를 정해 작업 배정의 「강제 정도」 칸에 적고, 그렇게 정한 까닭은 묶음의 「배정 까닭」 에 적습니다")
    if no_round:
        out.append(f"묶음에 든 요구 {len(no_round)}개({_short(no_round)})에 이어진 작업의 회차가 비어 있습니다 — 묶음이 여러 회차에 걸치면 요구마다 어느 회차에 하는지가 붙어야 합니다. 작업 배정의 「회차」 칸에 적습니다")
    out += per_requirement_problems(project, data, tasks, exempt)  # T5 REQ-H07-110: 요구마다 강제 정도와 그렇게 판단한 까닭(새 설치만)
    unordered = unordered_bundles(project)  # K18b REQ-H07-110: 문안에 알리기만 하던 것을 요구 문장대로 거절한다(순서가 상관없으면 「없음 — 까닭」 으로 풀림)
    if unordered:
        out.append(f"같은 회차에서 여러 작업으로 나뉜 묶음 {len(unordered)}개({_short(unordered)})에 먼저 할 요구가 적혀 있지 않습니다 — 나뉜 작업끼리 먼저 해야 하는 순서가 있는지 정해 적습니다. "
                   f"순서가 있으면 뒤 작업의 작업 배정 「선행」 칸에 앞 작업 번호를 적고, 순서가 상관없으면 요구압축.json 그 묶음의 「{ORDER_CELL}」 칸에 「없음 — 서로 따로 해도 되는 까닭」 처럼 까닭과 함께 적습니다")
    return out


JUDGE_CELL = "요구별 판단"  # 요구압축.json 묶음의 칸: {요구 번호: "강제 정도 — 그렇게 판단한 까닭"}
JUDGE_MIN = 8  # 강제 정도 이름을 뺀 까닭 글의 최소 글자 수(「그냥」 같은 한두 낱말은 까닭이 아니다)
FIRST_RX = re.compile(r"먼저 할 요구\s*[:：]\s*(.*)")  # 요구별 판단 글 끝의 「먼저 할 요구: REQ-… 또는 없음」
FIRST_ID_RX = re.compile(r"REQ-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


# shortcut: 까닭 글이 짧지 않은지와 강제 정도 이름이 작업 장부와 같은지만 봄(까닭이 맞는 말인지는 뜻이라 사용자가 확정 전 문안에서 봄), 고칠 때 = 맞지 않는 까닭이 실제로 나올 때
def per_requirement_problems(project, data, tasks, exempt):
    """REQ-H07-110: 새 설치에서는 묶음에 든 요구마다 「요구별 판단」 에 강제 정도와 까닭이 있고 그 강제 정도가 작업 장부와 같아야 한다 → 문제 글 목록(옛 프로젝트는 빈 목록)."""
    import compress_plan
    import work_plan
    if not work_plan.plan_strict(project):
        return []
    missing, thin, differ, no_first, bad_first = [], [], [], [], []

    def rounds(rid):
        return {work_plan.round_key(t.get("회차")) for t in tasks if rid in work_plan.ids_of(t.get("요구")) and work_plan._has_round(t.get("회차"))}
    for b in compress_plan.bundles(data):
        per = b.get(JUDGE_CELL) if isinstance(b.get(JUDGE_CELL), dict) else {}
        for rid in compress_plan._ids(b.get("요구")):
            mine = [t for t in tasks if rid in work_plan.ids_of(t.get("요구"))]
            if rid in exempt or not mine:
                continue
            text = str(per.get(rid) or "").strip()
            if not text:
                missing.append(rid)
                continue
            first = FIRST_RX.search(text)  # 2026-11-20 REQ-H07-110: 먼저 할 요구도 묶음마다가 아니라 요구마다
            if not first or not (FIRST_ID_RX.findall(first.group(1)) or "없음" in first.group(1)):
                no_first.append(rid)
            else:
                bad_first += [f"{rid}→{x}" for x in FIRST_ID_RX.findall(first.group(1)) if x == rid or not rounds(rid) & rounds(x)]
                text = text[:first.start()]
            labels = {(t.get("강제 정도") or "").strip() for t in mine} - {"", "미정"}
            named = [w for w in labels if w in text]
            if labels and not named:
                differ.append(f"{rid}(장부는 {' · '.join(sorted(labels))})")
                continue
            if len(re.sub(r"[\s·,.—\-:]+", "", text.replace(named[0] if named else "", "", 1))) < JUDGE_MIN:
                thin.append(rid)
    how = (f"요구압축.json 그 묶음의 「{JUDGE_CELL}」 칸에 요구 번호마다 「강제 정도 — 그렇게 판단한 까닭 · 먼저 할 요구: <같은 회차의 요구 번호 또는 없음>」 을 한 줄씩 적습니다"
           "(강제 정도는 꼭 강제 · 강제할 만함 · 기계로 못 함 가운데 작업 배정의 「강제 정도」 칸과 같은 것, 까닭은 쉬운 말로 한 문장)")
    out = []
    if no_first:
        out.append(f"요구별 판단에 먼저 할 요구가 없습니다: {_short(no_first)} — 요구마다 같은 회차에서 먼저 해야 할 요구가 있는지 정해 「먼저 할 요구: <요구 번호>」 또는 「먼저 할 요구: 없음」 을 붙입니다. {how}")
    if bad_first:
        out.append(f"요구별 판단의 먼저 할 요구가 같은 회차의 다른 요구가 아닙니다: {_short(bad_first)} — 먼저 할 요구는 그 요구와 같은 회차에 배정된 다른 요구 번호여야 합니다(없는 번호 · 자기 자신 · 다른 회차의 요구는 안 됨). {how}")
    if missing:
        out.append(f"묶음에 든 요구 {len(missing)}개({_short(missing)})에 요구별 판단이 없습니다 — 한 묶음에 든 요구라도 요구마다 지키는 정도와 까닭이 다를 수 있어 묶음 하나의 까닭으로는 갈음하지 않습니다. {how}")
    if differ:
        out.append(f"요구별 판단에 적은 강제 정도가 작업 장부와 다릅니다: {_short(differ)} — 둘 중 맞는 쪽으로 한 곳을 고쳐 두 곳이 같은 말을 하게 합니다(작업 배정의 「강제 정도」 칸 또는 「{JUDGE_CELL}」)")
    if thin:
        out.append(f"요구별 판단의 까닭이 너무 짧습니다: {_short(thin)} — 강제 정도 이름 뒤에 왜 그 정도로 정했는지를 한 문장으로 적습니다. {how}")
    return out


# shortcut: 같은 회차에서 여러 작업으로 나뉜 묶음에 먼저 할 것(작업의 선행 또는 묶음의 「먼저 할 요구」)이 적혔는지만 셈 — 적혔는지만 거절하고 적힌 순서가 맞는지는 뜻이라 문안 15번으로 사용자가 봄(요구마다의 먼저 할 요구는 per_requirement_problems 가 요구별 판단에서 본다 · 2026-11-20), 고칠 때= 순서를 틀리게 적은 계획이 실제로 부딪힐 때
def unordered_bundles(project):
    """같은 회차에서 서로 다른 작업으로 나뉜데 먼저 할 것이 적히지 않은 묶음 → [묶음 이름(회차: 작업 목록)]."""
    import compress_plan
    import work_plan
    data, _ = compress_plan.load(project)
    tasks = _ledger_rows(project)
    if not data or not tasks:
        return []
    exempt = compress_plan.all_round_ids(project)
    out = []
    for b in compress_plan.bundles(data):
        if str(b.get(ORDER_CELL) or "").strip():
            continue
        by_round = {}
        for rid in compress_plan._ids(b.get("요구")):
            for t in tasks:
                if rid in work_plan.ids_of(t.get("요구")) and rid not in exempt and work_plan._has_round(t.get("회차")):
                    by_round.setdefault(work_plan.round_key(t.get("회차")), {}).setdefault(t.get("작업 ID"), t)
        for rnd, group in by_round.items():
            if len(group) >= 2 and not any(set(work_plan.ids_of(t.get("선행"))) & set(group) for t in group.values()):
                out.append(f"{b.get('이름')}({rnd}회차: {' · '.join(group)})")
    return out


SHARED_CELL = "함께 쓰는 곳 까닭"  # 구현차례.json 에 적는 칸: 기능 작업끼리 함께 고치는 곳을 기반 단계 작업이 맡지 않은 채 그대로 둔 까닭


def _shared_places(tasks):
    """기능 작업 둘 이상이 함께 고치는데 기반 단계 작업이 맡지 않은 곳(문서 · 설정 파일뿐인 곳은 기술 기반이 아니라 뺌) → [(경로 조각, 작업 ID 목록)]."""
    import compress_plan
    return [(tok, ids) for tok, ids in compress_plan.shared_without_base(tasks) if not compress_plan.only_docs_or_config(tok)]


# shortcut: 같은 경로 조각을 겹쳐 고치는 기능 작업만 가림(경로가 달라도 같은 기술을 쓰는 작업은 못 가림 · 겹쳐도 기술 기반이 아닌 곳은 까닭 한 줄로 지나감, 까닭이 맞는 말인지는 문안 11번으로 사용자가 봄), 고칠 때 = 놓친 공통 기반이 실제로 나올 때
def shared_base_problems(project, fresh=None):
    """작업-7(REQ-H07-154 · 통제 요구): 여러 기능 작업이 함께 고치는 곳은 기반 단계 작업이 맡거나 구현차례.json 의 「함께 쓰는 곳 까닭」 이 있어야 승인한다."""
    import work_plan
    tasks = _ledger_rows(project)
    shared = _shared_places(tasks)
    strict = work_plan.plan_strict(project)
    out = _common_in_feature(tasks) if strict else []  # T14: 새 설치는 알림이던 「공통 · 생성기」 낱말 작업도 기능 단계에 두면 거절
    if not shared:
        return out
    data, _ = work_plan.load_round(project)
    if data is not None and str(data.get(SHARED_CELL) or "").strip():
        if not strict:
            return out
        out.append(f"「{SHARED_CELL}」 칸에 까닭을 적어도 기반 단계 작업이 맡지 않은 이 곳은 승인되지 않습니다(까닭 한 줄로는 여러 기능이 같은 곳을 따로 고쳐 부딪히는 일을 막지 못합니다): "
                   + " · ".join(f"{tok}({' · '.join(i for i in ids if i)})" for tok, ids in shared[:SHOW_MAX])
                   + ". 그곳을 맡는 작업 하나를 만들어 단계를 「기반」 으로 두고 작업 장부의 영향 범위에 적습니다(기능마다 한 줄씩 더하는 목록이어도 그 목록 파일을 맡는 기반 작업을 둡니다)")
        return out
    where = " · ".join(f"{tok}({' · '.join(i for i in ids if i)})" for tok, ids in shared[:SHOW_MAX]) + (f" 외 {len(shared) - SHOW_MAX}곳" if len(shared) > SHOW_MAX else "")
    tail = ("그곳을 맡는 작업 하나를 만들어 단계를 「기반」 으로 두고 작업 장부의 영향 범위에 적습니다(기능마다 한 줄씩 더하는 목록이어도 그 목록 파일을 맡는 기반 작업을 둡니다 · 까닭 칸으로는 풀리지 않습니다)" if strict else
            f"그곳을 맡는 작업을 만들어 단계를 「기반」 으로 두고 작업 장부의 영향 범위에 적습니다. 정말 기반 작업이 필요 없는 곳이면(예: 기능마다 한 줄씩 더하는 목록) 구현차례.json 에 「{SHARED_CELL}」 칸을 두고 왜 그런지 쉬운 말로 한 줄 적습니다(이 칸은 확정 전 문안 11번에 보입니다)")
    return out + [f"기능 작업 여러 개가 함께 고치는데 기반 단계 작업이 맡지 않은 곳이 {len(shared)}곳 있습니다: {where}. 여러 기능이 같이 쓰는 기술 기반은 기능보다 먼저 만들어야 나중에 기능끼리 부딪히지 않습니다. " + tail]


# shortcut: 낱말(공통 · 공용 · 생성기 · 기반 · 틀 · 프레임)이 목적에 든 기능 단계 작업을 다른 기능 작업이 선행으로 삼을 때만 거절(낱말이 없는 이름의 공통 작업 · 선행을 적지 않고 기대는 작업은 못 가림), 고칠 때 = 놓친 공통 작업이 실제로 나올 때
def _common_in_feature(tasks):
    """REQ-H07-154: 여러 기능이 함께 쓸 것을 만드는 것으로 보이는 작업(목적의 낱말)이 기능 단계에 있고 다른 기능 작업이 그 작업을 먼저 할 일로 삼으면 → 문제 글 목록."""
    import compress_plan
    import work_plan
    out = []
    for t in tasks:
        if (t.get("단계") or "").strip() != "기능" or not compress_plan.SUPPORT_WORDS.search(t.get("목적") or ""):
            continue
        users = [o.get("작업 ID") for o in tasks if o is not t and (o.get("단계") or "").strip() == "기능" and t.get("작업 ID") in work_plan.ids_of(o.get("선행"))]
        if users:
            out.append(f"작업 {t.get('작업 ID')} 「{t.get('목적')}」 는 여러 기능이 함께 쓸 것을 만드는 작업으로 보이는데(작업 {' · '.join(users)} 가 먼저 하라고 기댐) 단계가 「기능」 입니다 — 함께 쓰는 기술 기반은 단계를 「기반」 으로 두어야 기능보다 먼저 만들어집니다. 작업 배정의 「단계」 칸을 「기반」 으로 고칩니다(정말 한 기능만의 작업이면 목적 글에서 공통 · 틀 같은 말을 빼고 그 기능 이름으로 다시 씁니다)")
    return out


# shortcut: 「모든 회차 적용」 규칙마다 검증 계획에 확인 방법이 있는지만 봄(작업 단위를 끝낼 때마다 그 규칙을 실제로 돌리는 길은 작업 진행 쪽 몫이라 아직 없음 · 검증 계획 파일이 없는 프로젝트는 지나감), 고칠 때 = 단위마다 규칙을 돌리는 길을 만들 때
def all_round_rule_problems(project, fresh=None):
    """작업-8(REQ-H07-111): 작업으로 세지 않는 「모든 회차 적용」 규칙마다 검증 계획에 줄과 확인 방법이 있어야 한다(없으면 모든 작업 단위에 걸린다는 말이 어느 단위에서도 확인되지 않는다)."""
    import compress_plan
    rules = sorted(compress_plan.all_round_ids(project))
    plan = _ledger_rows(project, "검증계획.csv")
    if not rules or not plan:
        return []
    how = {r.get("요구 번호"): (r.get("확인 방법") or "").strip() for r in plan}
    bare = [rid for rid in rules if not how.get(rid)]
    if not bare:
        return []
    return [f"모든 회차에서 지키기로 한 규칙 {len(bare)}개({_short(bare)})의 확인 방법이 검증 계획에 없습니다 — 이런 규칙은 작업으로 세지 않고 모든 작업 단위에 걸리므로, 어떻게 확인하는지가 적혀 있어야 작업 단위마다 지켜졌는지 볼 수 있습니다. "
            "검증 계획의 그 요구 줄에 「확인 방법」 을 적습니다(검증 계획 파일은 `spec_pipeline.py verify-plan` 으로 다룹니다)"]


PLAN_ITEMS = (  # (이름, 요구 번호, 거절 함수) — 항목이 늘면 줄만 늘린다
    ("작업-1", ("REQ-H07-37",), overview_problems),
    ("작업-5", ("REQ-H07-135",), task_count_problems),
    ("작업-6", ("REQ-H07-110",), bundle_assign_problems),
    ("작업-7", ("REQ-H07-154",), shared_base_problems),
    ("작업-8", ("REQ-H07-111",), all_round_rule_problems),
    ("작업-9", ("REQ-H04-01",), lambda project, fresh=None: _plan_against(project)),  # 2026-11-20: 작업 계획도 사람용 명세와 어긋나는지(작은 AI · against)
)


def _plan_against(project):
    """REQ-H04-01: 작업 장부의 작업 목적 줄들을 사람용 명세와 견준다(판정을 못 하면 막지 않음)."""
    import req_trace
    text = "\n".join(f"- {t.get('작업 ID')}: {t.get('목적')}" for t in _ledger_rows(project) if (t.get("목적") or "").strip())
    return req_trace.against_spec_problems(project, text, "작업 계획") if text else []


def plan_problems(project, fresh=None):
    """작업 계획 승인 때 돌리는 거절 항목 → [(항목 이름, 문제 글)]."""
    return [(name, msg) for name, _, fn in PLAN_ITEMS for msg in fn(project, fresh)]


def _ledger_rows(project, name="작업장부.csv"):
    import ledger_io
    try:
        return [r for r in ledger_io.read_rows(os.path.join(project, name)) if r.get("작업 ID") or r.get("요구 번호")]
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_ledger_rows", _err, project)
        return []  # 장부를 못 읽으면 빈 목록으로 보인다 · 이 함수는 확인 글에 줄을 모으는 읽기 전용이다


def _risk_rounds(project, tasks):
    """위험짚기에서 「해당」 인 공통 위험마다 그 이름이 목적에 든 작업 가운데 가장 이른 회차(없으면 None) → [(위험 이름, 회차 또는 None)]."""
    import work_plan
    out = []
    for name in _hit_risks(project):
        rounds = sorted(work_plan.round_key(t.get("회차")) for t in tasks if name in (t.get("목적") or "") and work_plan._has_round(t.get("회차")))
        out.append((name, rounds[0] if rounds else None))
    return out


# shortcut: 위험을 다루는 작업은 위험 이름이 작업 목적에 글자로 있는지로만 찾고 처음 필요한 회차인지는 사람이 본다(다른 말로 쓴 작업은 「보이지 않음」 으로 나옴), 고칠 때 = 놓침이 실제로 나올 때
def plan_notes(project, changes=None):
    """「확정 전에 확인하실 것 — 작업 계획」 문안을 문서에서 채운다(사용자께 승인을 여쭙기 전에 그대로 보인다 · 줄마다 다섯 개까지 · 끝의 네 줄이 승인 요청의 바꾼 차례 · 마친 것 · 보류한 것 · 넘길 것 칸).
    changes = 지난 승인본과 견준 바뀐 곳 글 목록(spec_pipeline 이 계산해 넘김 · 처음 승인이면 None)."""
    import compress_plan
    import work_plan
    tasks = _ledger_rows(project)
    if not tasks:
        return []
    data = (work_plan.load_round(project)[0]) or {}
    stage = {n: i for i, n in enumerate(work_plan.STAGE_NAMES)}
    order = sorted(range(len(tasks)), key=lambda i: (stage.get((tasks[i].get("단계") or "").strip(), 99), i))
    order_names = [(tasks[i].get("작업 ID") or "") + "(" + ((tasks[i].get("단계") or "").strip() or "미정") + ")" for i in order]
    rounds = [r for r in data.get("회차") or [] if isinstance(r, dict)]
    time = data.get("들일 시간")
    sessions = time.get("세션 수") if isinstance(time, dict) else time
    risks = _risk_rounds(project, tasks)
    late = work_plan.deferred_must_early(tasks)
    skipped = str(data.get("생략 사항") or "").strip()
    deferred = [f"{r}({k})" for r, k in compress_plan.deferred(project).items()]
    first = [t for t in tasks if work_plan.round_key(t.get("회차")) == "1"]
    first_reqs = {r for t in first for r in work_plan.ids_of(t.get("요구"))}
    cdata = compress_plan.load(project)[0] or {}
    bundles = compress_plan.bundles(cdata)
    core_by = [f"{b.get('이름')}: {' · '.join(i for i in compress_plan._ids(b.get('요구')) if i in first_reqs)}" for b in bundles if first_reqs & set(compress_plan._ids(b.get("요구")))]
    sized = [f"{b.get('이름')}(요구 {len(compress_plan._ids(b.get('요구')))}개 · 한 묶음 {compress_plan.BUNDLE_MAX}개까지): {_cut(str(b.get('까닭') or '적지 않음'), 30)}" for b in bundles]
    how = {r.get("요구 번호"): (r.get("확인 방법") or "").strip() for r in _ledger_rows(project, "검증계획.csv")}
    no_how = [t.get("작업 ID") for t in tasks if not any(how.get(r) for r in work_plan.ids_of(t.get("요구")))]
    units = work_plan.unit_table(project) or []
    unit = next((u for u in units if (u.get("작업 단위") or "").strip() in work_plan.feature_units(tasks)[:1]), None)
    done = [t.get("작업 ID") for t in tasks if (t.get("진행 상태") or "") == "끝"]
    later = [t.get("작업 ID") for t in tasks if work_plan.round_key(t.get("회차")).isdigit() and work_plan.round_key(t.get("회차")) != "1"]
    lines = ["확정 전에 확인하실 것 — 작업 계획",
             f"1. 만드는 차례와 그 까닭: {_short(order_names)} — 먼저 만들 것 「{data.get('먼저 만들 것') or '적지 않음'}」, 까닭: {_cut(str(data.get('순서 까닭') or '적지 않음'), 60)}",
             f"2. 회차 수 · 회차마다 써 보실 것 · 예산: 회차 {len(rounds)}개 — " + _short([f"{r.get('회차')}회차 {_cut(str(r.get('써 볼 것') or '적지 않음'), 30)}" for r in rounds]) + f" · 세션 {sessions}번 안팎",
             "3. 보안 · 자료 지키기를 처음 다루는 회차: " + (_short([f"{n} → {r}회차" if r else f"{n} → 다루는 작업이 장부에 보이지 않습니다" for n, r in risks]) if risks else "위험짚기에서 해당으로 정한 위험이 없습니다")
             + (f" · 오류 · 보안 · 무결성 일을 뒤 단계로 미룬 작업: {_short(late)}" if late else ""),
             f"4. 빼거나 미룬 것: {_short(([skipped] if skipped and skipped != work_plan.NONE else []) + deferred)}",
             "5. 첫 작업 단위를 끝내고 나면 해 보실 수 있는 것: " + (f"{_cut(str(rounds[0].get('써 볼 것') or ''), 50)}" if rounds else "구현 차례에 적지 않았습니다") + (f" · 「{unit.get('작업 단위')}」 은 {_cut(unit.get('써 보는 방법') or '', 40)}" if unit else ""),
             f"6. 1회차에 둔 핵심 요구: {_short(core_by or sorted(first_reqs))}",
             f"7. 요구를 묶은 까닭과 크기: {_short(sized)}",
             f"8. 작업마다 확인할 방법: 작업 {len(tasks)}개 가운데 {len(tasks) - len(no_how)}개에 적혀 있습니다" + (f" · 적히지 않은 작업 {_short(no_how)}" if no_how else "")]
    if _glossary(project):
        lines.append("9. 기술 이름 풀이(용어집 기준): " + _short(glossary_notes(project, " ".join((t.get("목적") or "") for t in tasks))))
    rules = sorted(compress_plan.all_round_ids(project))
    lines.append(f"10. 모든 회차 적용 규칙(작업으로 세지 않고 작업 단위 {len(work_plan.feature_units(tasks))}개 모두에 걸리는 규칙) {len(rules)}개: {_short(rules)}")  # REQ-H07-111
    shared = compress_plan.shared_without_base(tasks)
    shared_text = [tok + "(" + " · ".join(ids) + ")" for tok, ids in shared]
    shared_why = str(data.get(SHARED_CELL) or "").strip()
    lines.append(f"11. 여러 기능 작업이 함께 고치는데 기반 단계 작업이 맡지 않은 곳 {len(shared)}개: {_short(shared_text)}" + (" — 함께 쓰는 기술 기반이면 기반 단계로 옮길지 봐 주세요." if shared else "")
                 + (f" · 그대로 둔 까닭: {_cut(shared_why, 60)}" if shared_why and shared else ""))  # REQ-H07-154
    unit_rows = work_plan.unit_table(project)
    unit_msgs = work_plan.unit_lines(unit_rows, tasks, work_plan.decision_rows(project))
    no_reason = [m for m in unit_msgs if "까닭이 설계 계획의 결정" in m]
    lines.append(f"12. 작업 단위 설명: 기능 작업 단위 {len(work_plan.feature_units(tasks))}개 · 칸이 비었거나 기술 풀이 · 까닭이 빠진 곳 {len(unit_msgs)}개(그 가운데 추천 기술의 까닭이 상세 계층에 없는 곳 {len(no_reason)}개) — "
                 "쉬운 말로 적혔는지 봐 주세요. 더 깊은 설명이 필요한 단위는 `spec_pipeline.py unit-report <단위> --deeper` 로 청하시면 자세해지고, 승인할 것은 그대로입니다.")  # REQ-H07-14 · 16 · 19 · 20
    import usage_budget
    plan_rec = usage_budget._approvals(project).get(usage_budget.PLAN)
    budget = plan_rec.get("예산") if isinstance(plan_rec, dict) else None
    lines.append("13. 개발 단계 사용량 예산: " + (f"작업 계획 승인 기록에 {usage_budget.fmt(budget['tokens'])} 로 남아 있습니다" if isinstance(budget, dict) and budget.get("tokens")
                                              else "아직 승인 기록에 없습니다 — 승인을 여쭐 때 「이번 개발에서 AI 가 쓸 사용량을 ○○ 토큰까지로 해도 될까요?」 를 함께 여쭙고 `approve 작업계획 --budget` 으로 남깁니다"))  # REQ-H01-63
    data_round = work_plan.load_round(project)[0] or {}
    if str(data_round.get(TASK_COUNT_CELL) or "").strip():
        lines.append(f"14. 작업 수에 적어 둔 까닭(이 글은 거절을 풀지 않습니다 — 작업이 요구보다 적어야 합니다): {_cut(str(data_round[TASK_COUNT_CELL]), 60)}")
    reasons = [f"{b.get('이름')}: {_cut(str(b.get('배정 까닭') or '적지 않음'), 30)}" for b in bundles]
    unordered = unordered_bundles(project)
    lines.append(f"15. 묶음을 회차 · 작업 단위 · 강제 정도에 붙인 까닭: {_short(reasons)}"
                 + (f" · 같은 회차에서 여러 작업으로 나뉘었는데 먼저 할 것이 적히지 않은 묶음 {len(unordered)}개: {_short(unordered)} — 먼저 해야 하는 작업이 있는지 정해 적어야 승인됩니다(순서가 상관없으면 묶음의 「먼저 할 요구」 칸에 「없음 — 까닭」)." if unordered else ""))  # REQ-H07-110
    if data:  # REQ-H07-125 · 150: 회차마다 남은 이야기의 요소가 들어 있는지와 이야기가 대표 상황에서 출발했는지(장부 칸 · 출처 글 대조)를 센 결과
        gaps = [m for m in work_plan.round_ledger_lines(project, data, tasks) if "의 작업이 없습니다" in m]
        origin = [m for m in work_plan.round_file_lines(project, data) if "출처" in m]
        lines.append(f"16. 회차 구조: 회차마다 남은 이야기의 요소가 빠진 곳 {len(gaps)}개 · 사용자가 접하게 될 대표 상황에서 출발했다는 근거(출처)가 맞지 않는 이야기 {len(origin)}개" + (f": {_short([_cut(m, 40) for m in gaps + origin])}" if gaps or origin else ""))
    plan_rows = _ledger_rows(project, "검증계획.csv")
    human = [(r.get("요구 번호"), (r.get("써 보는 방법") or "").strip()) for r in plan_rows if "사람" in (r.get("확인 방법") or "")]
    if human:  # REQ-H08-22: 사람이 직접 써 보실 확인은 어느 작업 단위가 끝난 뒤 무엇을 해 보면 되는지가 적혀 있다
        blank_way = [rid for rid, way in human if not way]
        lines.append(f"17. 직접 써 보실 확인 {len(human)}개: " + _short([f"{rid}: {_cut(way, 30)}" for rid, way in human if way]) + (f" · 써 보는 방법이 비어 있는 {len(blank_way)}개: {_short(blank_way)}" if blank_way else "") + " — 쉬운 말인지 봐 주세요.")
    lines += ["승인 요청(작업 계획 승인을 받는 글의 네 칸)",
              "- 바꾼 차례: " + (" / ".join(changes) if changes else "처음 승인을 여쭙는 것이라 바뀐 곳이 없습니다"),
              f"- 마친 것: 끝난 작업 {len(done)}개" + (f"({_short(done)})" if done else ""),
              f"- 보류한 것: {_short(deferred)}",
              f"- 넘길 것: 1회차 뒤로 넘기는 작업 {len(later)}개" + (f"({_short(later)})" if later else "")]
    return lines


# ==== 기계용 명세 (H4) ===
def _json(project, name):
    try:
        with open(os.path.join(project, name), encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_confirm:_json", _err, project)
        return None  # 못 읽으면 None 이다 · 부르는 쪽은 파일이 없을 때와 같게 다룬다


# shortcut: 의무가 하나뿐인 원문 단위의 글이 문장 둘 이상 · 부정 끝맺음 · 조건 낱말을 함께 가졌는지만 봄(할 일 · 하지 말 일 · 조건을 나눴는지는 뜻이라 사용자와 다른 AI 대조가 봄), 고칠 때 = 놓친 단위가 실제로 나올 때
NOT_WORDS = re.compile(r"않는다|않아야|못한다|말아야|금지|안 된다|없어야|아니한다")
COND_WORDS = re.compile(r"[면는]\s*경우|일 때|할 때|한 뒤|하면|이면|라면|때만")
SENTENCE_END = re.compile(r"(?<=[다요])[.。]\s*|[;；]")


def duty_notes(units, spec):
    """REQ-H05-25: 요구를 품은 원문 단위마다 의무(할 일 · 하지 말 일 · 조건)가 하나씩 적혔는지 — 의무가 하나뿐인데 글에 종류가 둘 이상 섞여 보이는 단위 목록."""
    duties = [d for d in spec.get("의무") or [] if isinstance(d, dict)]
    out = []
    for u in units:
        text = str(u.get("글") or "")
        if len([d for d in duties if d.get("원문") == u.get("id")]) != 1:
            continue
        kinds = sum(1 for hit in (bool(NOT_WORDS.search(text)), bool(COND_WORDS.search(text)), len([x for x in SENTENCE_END.split(text) if x.strip()]) > 1) if hit)
        if kinds >= 2:
            out.append(f"{u.get('id')}: {_cut(text, 30)}")
    return out


# shortcut: 「같은 뜻」 은 문장이 글자까지(띄어쓰기만 빼고) 같은 요구 쌍만 찾고, 「확인할 수 있음」 은 확인 기준 · 확인 방법 칸이 비었는지만 봄 · 「한 가지로 읽힘」 · 「합쳐진 판정」 은 뜻 판단이라 코드가 못 가림(다른 AI 대조의 기존 판정을 그대로 보임 · 문안 4번의 글자 비교에 더해 K14 부터 승인 때 작은 AI 가 뜻이 같은 쌍을 따로 찾는다 = core/spec_judge.py dup_problems · 승인 거절 · 이 문안은 그 결과(그대로 둔 쌍 · 판정을 못 한 횟수)만 6번 · 7번으로 보임), 고칠 때 = 같은 뜻의 다른 글이 실제로 나올 때
def machine_notes(project):
    """「확정 전에 확인하실 것 — 기계용 명세」 문안을 문서에서 채운다(사용자께 기계용 명세 승인을 여쭙기 전에 그대로 보인다 · 줄마다 다섯 개까지 · 새 질문은 만들지 않는다)."""
    import spec_report
    spec = _json(project, "기계용명세.json")
    if spec is None:
        return []
    units = (_json(project, "원문단위.json") or {}).get("단위", [])
    reqs = [r for r in spec.get("요구") or [] if isinstance(r, dict)]
    blank = [f"{r.get('id')}(확인 기준 · 확인 방법 중 빈 칸)" for r in reqs if not str(r.get("확인 기준") or "").strip() or not r.get("확인 방법")]
    left = []
    for kind in ("1차", "2차"):
        import spec_review
        rec = spec_review.read_record(project, kind) or {}
        left += [f"{kind} 대조 「{_cut(str(u.get('원문') or ''), 24)}」 {u.get('판정')}" for u in rec.get("미해결") or []]
    seen, twins = {}, []
    for r in reqs:
        key = _sq(str(r.get("문장") or ""))
        if key and key in seen:
            twins.append(f"{seen[key]} 와 {r.get('id')}")
        seen.setdefault(key, r.get("id"))
    cand = spec_report.candidates(project, units, spec, {p.get("대상") for p in spec_report.read_picks(project)})
    ai = cand.get("AI 가 해석해 옮긴 곳", [])
    mixed = duty_notes(units, spec)
    import spec_judge  # K14: 같은 뜻 요구 찾기의 결과(그대로 둔 쌍 · 판정을 못 한 횟수)를 6번 · 7번으로 보인다
    extra = [f"{6 + i}. {ln}" for i, ln in enumerate(spec_judge.dup_notes(project) + spec_judge.ambig_notes(project))]  # 2026-11-19 REQ-H05-29: 고쳐 써도 모호하다고 지적된 요구도 보인다
    return ["확정 전에 확인하실 것 — 기계용 명세",
            f"1. 두 가지로 읽히거나 확인할 수 없는 요구 {len(blank) + len(left)}개: {_short(blank + left)}",
            f"2. 제가 해석해 옮긴 곳 {len(ai)}개: {_short([_cut(x, 40) for x in ai])}",
            f"3. 처음 목적과 관련되어 먼저 보셔야 할 곳 {len(cand.get('처음 목적과 관련된 곳', []))}개: {_short([_cut(x, 40) for x in cand.get('처음 목적과 관련된 곳', [])])} · 꼭 막아야 할 일 {len(cand.get('꼭 막아야 할 일', []))}개: {_short([_cut(x, 40) for x in cand.get('꼭 막아야 할 일', [])])} — 고르시거나 더하실 곳이 있으면 말씀해 주세요.",
            f"4. 글자까지 같은 요구(같은 뜻이 두 번 든 곳): {_short(twins)}",
            f"5. 의무를 하나씩 나눴는지 봐야 할 원문 단위 {len(mixed)}개(의무는 하나인데 글에 할 일 · 하지 말 일 · 조건이 섞여 보임): {_short(mixed)}"] + extra


def pending_problems(project, target):
    """승인 때 걸릴 거절 항목을 승인 말씀을 받기 전에 미리 본다(confirm-notes 가 부름) → [(항목 이름, 문제 글)]."""
    text = _read(project, {"사람용명세": "사람용명세.md", "설계계획": "설계계획.md"}[target])
    if not text:
        return []
    return human_problems(project, text) if target == "사람용명세" else design_problems(project, text)


def notes(project, target):
    """target = 「사람용명세」 · 「설계계획」 → 확정 전에 확인하실 것 문안 줄 목록(문서가 없으면 빈 목록)."""
    name = {"사람용명세": "사람용명세.md", "설계계획": "설계계획.md"}[target]
    text = _read(project, name)
    if not text:
        return []
    return human_notes(project, text) if target == "사람용명세" else design_notes(project, text)
