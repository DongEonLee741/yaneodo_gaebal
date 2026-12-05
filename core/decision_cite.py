"""결정 인용 검사(4회차 F1 T4-B022): 사용자에게 가는 글에서 결정 · 기록을 번호만으로 가리키지 않고, 제안 · 결정 요청에는 「관련 결정」 줄을 붙이게 한다.

REQ-H02-65 ~ 67 · 74 · 75. 도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때: 되돌림 · 첫 답만).
- 결정 번호(D-n)는 이름 옆에 붙여 쓴다(「결정권 결정」). 번호만 있으면 되돌린다. 전후 사정(무엇이 있어서 정했는지 · 그래서 무엇이 바뀌는지)이 맞게 적혔는지는 기계가 못 본다 — core/instructions.md 지침과 사람 · 다른 AI 의 몫이다.
- 결정 색인 = 프로젝트 폴더의 결정색인.md. 줄마다 「- … D-n … 〔누가: … | … | 상태: 유효〕」 꼴(core/record_fields.py 의 기록 칸과 같음 · 번호는 줄에서 처음 나오는 D-n). 이 파일이 있는 프로젝트에서만 「관련 결정」 줄을 요구한다.
- 제안하거나 결정을 요청하는 답(「결정 요청:」 칸 · 작은 AI 판정 · 결정 요청 낱말 · 제안 낱말)에는 「관련 결정:」 줄이 있어야 하고, 그 줄에 「찾아본 분류」와 찾은 결정마다 지금 상태가 색인과 같게 적혀야 한다(찾은 것이 없으면 「찾은 결정 없음」).
시험 = adapters/claude-code/test_round4_f1.py.
"""
import os
import re

import judge_found_forms
from record_fields import BOX
from symbol_check import DECISION, bare_marks, base_of_answer, clean

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
INDEX = "결정색인.md"
RECORD = "결정기록.md"  # shortcut: 옛 줄을 고치지 않는 기록이라 색인이 없으면 뒤에 바뀐 상태를 모름, 고칠 때 = 색인을 만드는 도구가 생길 때 그 색인을 먼저 읽도록 바꾼다
RELATED = re.compile(r"관련 결정\s*(?:\*\*)?\s*[:：]\s*(?:\*\*)?(.*)")
BULLET = re.compile(r"^\s*(?:[-*·•]|\d+[.)])\s+")
PROPOSE = re.compile(r"제안(?:합니다|드립니다|드려요)|권(?:합니다|해 드립니다)|추천(?:합니다|드립니다)")
NEGATED = re.compile(r"(?:바뀐|바뀌|취소된|취소한)\s*(?:적|것|일)\s*(?:은|이)?\s*없|바뀜\s*아님|취소\s*아님|바뀌지\s*않|취소하지\s*않")
# K6 REQ-H02-67: 「」 말고 번호만으로 결정을 가리키는 다른 말투(「결정 93번」 · 「93번 결정」 · 「결정 #93」 · 「결정 번호 93」 · 소문자 「d-93」)도 번호만 가리킨 것으로 본다
BARE_KOREAN = re.compile(r"(?<![\w-])(?:결정\s*(?:번호\s*제?\s*\d{1,4}(?!\d)|제?\s*\d{1,4}\s*번(?![째\d])|#\s*\d{1,4}(?!\d))|\d{1,4}\s*번\s*결정(?![을를은는이가]?\s*(?:했|하|해|내))|d-\d{1,4}(?!\d))")
BARE_DECISION = re.compile(DECISION.pattern + "|" + BARE_KOREAN.pattern)
CHAIN = re.compile(r"바뀜\s*(?:(?:→|->)\s*|[（(]\s*)D-\d{1,4}(?:\s*[·,]\s*D-\d{1,4})*")  # 「바뀜 → 」의 앞선 결정 은 인용이 아니라 바꾼 결정 값
# shortcut: 번호만 가리킨 말투는 정해 둔 꼴(D-n · 결정 n번 · n번 결정 · 결정 #n · 결정 번호 n · d-n)로만 알아봄(「결정 3번 바꿨다」 같은 횟수 말은 헛으로 잡을 수 있고, 「n번 결정했다」는 일부러 뺌 · 다른 말투의 번호 가리킴은 놓침), 고칠 때 = 놓친 꼴이 실측될 때 꼴을 더한다
# shortcut: 제안 · 결정 요청을 「결정 요청:」 칸 · 작은 AI 판정 · 낱말로만 알아봄(다른 말투의 제안은 놓치고 설명 문장을 제안으로 잡을 수 있음), 고칠 때 = 놓침이 실측될 때 낱말을 넓힌다
# shortcut: 찾아본 분류가 충분한지 · 놓친 결정이 없는지는 보지 못한다(줄이 있는지와 인용한 결정의 상태가 색인과 같은지만 봄 · REQ-H02-74 의 「찾아본 범위」 판단), 고칠 때 = 놓친 결정이 실측될 때 색인 전체 대조를 더한다(그 전에는 다른 AI 대조와 사람 판단에 맡긴다)
# shortcut: 인용한 결정의 상태를 번호 뒤 구간에서 상태 낱말이 있는지로만 봄(「유효이며 … 바뀜」 같은 뒤섞인 말은 통과할 수 있음), 고칠 때 = 실측에서 놓칠 때 구간을 좁힌다


def load_index(project):
    """결정색인.md → {번호(int): 상태 글(예: 유효 · 바뀜)}. 색인이 없으면 설치본이 쓰는 결정기록.md 로 대신 본다(같은 칸 · 색인을 만드는 도구가 없어 색인만 보면 검사가 돌 일이 없다). 둘 다 없으면 None(찾아볼 결정이 없는 것)."""
    lines = None
    for name in (INDEX, RECORD):
        try:
            with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
                lines = f.read().splitlines()
            break
        except OSError as _err:  # 읽을 수 없는 파일은 건너뛰고 다음 파일(결정색인.md → 결정기록.md)을 본다 · 둘 다 못 읽으면 아래에서 None 을 돌려줘 검사를 돌리지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("decision_cite:load_index", _err, project)
            continue
    if lines is None:
        return None
    out = {}
    for line in lines:
        if not line.startswith("- "):
            continue
        m, box = DECISION.search(line), BOX.search(line)
        if not m or not box:
            continue
        status = ""
        for part in box.group(1).split("|"):
            k, sep, v = part.partition(":")
            if sep and k.strip() == "상태":
                status = v.strip()
        out.setdefault(int(m.group(0)[2:]), status)
    return out


def state_word(status):
    return "바뀜" if status.startswith("바뀜") else status


def related_spans(text):
    """「관련 결정:」 칸의 (글, 칸이 차지한 줄 번호 집합) — 같은 줄 · 줄이 비었으면 바로 아래 목록 줄. 칸이 없으면 (None, 빈 집합)."""
    lines = text.splitlines()
    parts, used, seen = [], set(), False
    for k, line in enumerate(lines):
        m = RELATED.search(line)
        if not m:
            continue
        seen = True
        used.add(k)
        if m.group(1).strip().strip("*"):
            parts.append(m.group(1))
            continue
        for j in range(k + 1, len(lines)):
            if not lines[j].strip() or not BULLET.match(lines[j]):
                break
            parts.append(lines[j].strip())
            used.add(j)
    return (" ".join(parts) if seen else None), used


def related_body(text):
    return related_spans(text)[0]


def _asks(answer, verdict):
    from decision_gate import asks_decision
    return bool(asks_decision(answer, verdict)) or bool(PROPOSE.search(clean(answer)))


def related_reasons(answer, index, verdict=None):
    """제안 · 결정 요청 답의 「관련 결정」 줄 검사(색인이 있을 때만 부름)."""
    if not _asks(answer, verdict):
        return []
    body = related_body(clean(answer))
    if body is None:
        return ["결정을 요청하거나 제안하는 답인데 「관련 결정:」 줄이 없습니다. 제안 · 결정 요청 전에 이미 정한 결정 가운데 관련된 것을 찾아, "
                "「관련 결정: 찾아본 분류: … · 결정권 결정(D-93, 유효)」 꼴로 붙이십시오(찾은 것이 없으면 「찾은 결정 없음」). "
                "이미 정한 결정을 모르고 바꾸자고 권하는 일을 막으려는 줄입니다."]
    out = []
    if not re.search(r"(?:찾아본|검색한)\s*분류", body):
        out.append("찾아본 분류가 없습니다(어느 분류의 결정을 찾아봤는지 「찾아본 분류: …」로 쓰십시오)")
    chains = [m.span() for m in CHAIN.finditer(body)]
    cited = [(int(m.group(0)[2:]), m.start(), m.end()) for m in DECISION.finditer(body) if not any(a <= m.start() < b for a, b in chains)]
    if not cited:
        if "찾은 결정 없음" not in body:
            out.append("결정 번호도 「찾은 결정 없음」도 없습니다")
    for k, (n, s, e) in enumerate(cited):
        if n not in index:
            out.append(f"D-{n} 은 결정 색인({INDEX})에 없습니다")
            continue
        nxt = cited[k + 1][1] if k + 1 < len(cited) else len(body)
        seg, want = body[e:nxt], state_word(index[n])
        if want not in seg or (want in ("바뀜", "취소") and NEGATED.search(seg)):
            out.append(f"D-{n} 의 지금 상태는 결정 색인에 「{index[n]}」으로 되어 있는데 번호 뒤에 「{want}」를 적지 않았습니다")
    return ["「관련 결정:」 줄에 문제가 있습니다 — " + " · ".join(out) + ". 상태는 결정 색인에서 읽은 대로 번호 옆에 적으십시오."] if out else []


def bare_reasons(answer):
    """기본 보고에서 결정을 번호만으로 가리킨 곳(「관련 결정:」 줄은 상태 검사가 따로 본다)."""
    base = base_of_answer(answer)
    used = related_spans(base)[1]
    text = "\n".join(l for i, l in enumerate(base.splitlines()) if i not in used)
    cleaned = clean(text)
    found = bare_marks(cleaned, BARE_DECISION)
    found += [x for x in judge_found_forms.found_spans("REQ-H02-67", cleaned) + judge_found_forms.generic_named(cleaned) if x not in found]  # K18a REQ-H02-67: 판정자가 찾은 기록 번호 가리킴 · 뜻 없는 이름 옆 번호(꼴 목록 = core/judge_found_forms.py)
    if not found:
        return []
    return ["결정을 번호만으로 가리킨 곳이 있습니다: " + " · ".join(f"「{x}」" for x in found[:5]) +
            ". 결정이나 기록 한 줄을 들 때는 그 줄이 기록된 전후 사정(무엇이 있어서 그렇게 정했는지 · 그래서 무엇이 바뀌는지)을 먼저 알아보고 이름과 함께 쓰십시오"
            "(예: 「결정권 결정(D-93): 사용자가 정하게 하려고 정했고, 그래서 결정 요청 칸이 생겼습니다」). 번호는 거슬러 찾기용이라 「상세:」 아래에 둡니다."]


TRIGGER_WORDS = re.compile(r"정했|정한|하려고|하려는|위해|때문|있어서|없어서|문제가|말씀|요청|물음|결과")  # T1 REQ-H02-65: 무엇이 있어서 정했는지(계기)를 말하는 낱말
CHANGE_WORDS = re.compile(r"그래서|그러므로|따라서|바뀌|바뀝|바뀐|생기|생겼|없애|없앴|막[는아습혀힙고]|하도록|해서 |하게 됩니다|하게 됐|으로 합니다|로 합니다|로 했|으로 했")  # 그래서 무엇이 바뀌는지를 말하는 낱말
NAMED_CITE = re.compile(r"[가-힣A-Za-z0-9][）)]?\s*[（(]\s*" + DECISION.pattern + r"[^)）\n]*[)）]")  # 「이름」 · 「이름(, 유효)」 꼴로 이름 옆에 붙인 결정 번호
# shortcut: 결정을 들 때의 계기와 바뀌는 것을 「이름(D-n)」 뒤 같은 단락 120자 안의 낱말(정했 · 하려고 · 그래서 · 바뀌 …)로만 알아본다(다른 말투의 사정은 놓치고 낱말만 맞춘 엉뚱한 글은 통과함 · 사정이 사실과 맞는지는 못 봄), 고칠 때 = 놓침이 실측될 때 낱말을 넓힌다 — REQ-H02-65


def named_without_reason(text):
    """clean 한 글에서 「이름(D-n)」 으로 들었지만 바로 뒤에 계기와 바뀌는 것이 함께 없는 결정 번호 목록(「관련 결정:」 줄은 상태 검사가 따로 보므로 뺀다)."""
    used = related_spans(text)[1]
    kept = "\n".join("" if i in used else l for i, l in enumerate(text.splitlines()))
    out = []
    for m in NAMED_CITE.finditer(kept):
        para_end = kept.find("\n\n", m.end())
        after = kept[m.end(): min(m.end() + 120, para_end if para_end >= 0 else len(kept))]
        if not (TRIGGER_WORDS.search(after) and CHANGE_WORDS.search(after)):
            out.append(DECISION.search(m.group(0)).group(0))
    return list(dict.fromkeys(out))


def reason_text(found, where):
    return (f"{where}에서 결정을 이름과 번호만 들고 그 결정의 계기(무엇이 있어서 정했는지)와 바뀌는 것(그래서 무엇이 바뀌는지)을 함께 적지 않은 곳이 있습니다: "
            + " · ".join(f"「{x}」" for x in found[:5]) + ". 결정 줄을 들 때는 전후 사정을 그 자리에 한두 문장으로 함께 쓰십시오"
            "(예: 「결정권 결정(D-93): 사용자가 정하게 하려고 정했고, 그래서 결정 요청 칸이 생겼습니다」). 사정을 쓰기 어려우면 번호는 「상세」 아래에만 둡니다.")


def hook_reasons(answer, project, verdict=None, active=False):
    """답을 끝낼 때 되돌릴 까닭 목록(REQ-H02-67 · 74 · 75). active(되돌려 다시 쓴 답)면 빈 목록."""
    if active or not (answer or "").strip():
        return []
    out = bare_reasons(answer)
    index = load_index(project)
    if index:  # 번호 붙은 결정이 없으면 찾아볼 결정이 없다(첫 답의 「기다리자고 권합니다」 같은 말까지 막지 않게)
        out += related_reasons(answer, index, verdict)
    return out
