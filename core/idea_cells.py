"""처음 구상 답의 사례 · 칸 검사(3회차 E1 · 나중 검사 · 막지 않음 · 도구에 묶이지 않는 핵심).

T3-B025 REQ-H03-10 · 11 · 23: 확인된 사례 칸은 사실 · 적용 가능성 · 확인되지 않은 것으로 나누고 확인 가능한 출처를 함께 적는다 · 기능을 소개하면 중요한 제약 칸이 비어 있지 않다(비면 까닭을 적는다).
쓰는 법: python core/idea_check.py cases <답 파일>   → 종료 코드 0 통과 · 1 문제 있음.
시험 = adapters/claude-code/test_round3_e1.py.
"""
import os
import re

from report_fields import FIRST_IDEA, _label, fields_in

CASE_PARTS = ("사실", "적용 가능성", "확인되지 않은 것")
SOURCE = "출처"
URL = re.compile(r"https?://\S+")
NO_SOURCE = ("없음", "확인하지 못함", "확인 못 함", "모름")


def is_none(value):
    """칸 값이 「없음」인가(「없음」 한 줄 · 목록 표지 · 「없음 (까닭 …)」 꼴까지 · 비어 있으면 아님)."""
    v = re.sub(r"^[-*][ \t]+", "", (value or "").strip()).strip()
    return v == "없음" or bool(re.match(r"^없음\s*[\(（—\-:：]", v))


def cells_of(text):
    """답 글에서 처음 구상 칸 다섯의 값 {칸 이름: 값}(글에 나온 칸만)."""
    return fields_in(text, FIRST_IDEA)


# shortcut: 사례가 여러 개여도 칸 전체에서 사실 · 적용 가능성 · 확인되지 않은 것 · 출처가 한 번씩 있는지만 봄(사례마다 갖췄는지는 못 봄 · 출처가 그 내용을 뒷받침하는지는 사람이 봄), 사례마다 빠뜨림이 실측되면 사례 줄 단위로 나눠 본다, 고칠 때 = 사례마다 빠뜨림이 실측될 때 사례 줄 단위로 나눠 본다
def case_problems(cell):
    """확인된 사례 칸 값 하나의 문제 글 목록(칸이 없거나 「없음」이면 검사하지 않음)."""
    if cell is None or is_none(cell):
        return []
    out = []
    missing = [p for p in CASE_PARTS if not _label(p).search(cell)]
    if missing:
        out.append("확인된 사례 칸에 나누는 이름이 빠짐 — 빠진 이름 = " + " · ".join(missing) + " (사례는 사실 · 적용 가능성 · 확인되지 않은 것으로 나누어 적음)")
    src = _label(SOURCE).search(cell)
    named = bool(src) and cell[src.end():].split("\n", 1)[0].strip().strip("*").strip() not in ("",) + NO_SOURCE
    if not (URL.search(cell) or named):
        out.append("확인된 사례 칸에 확인 가능한 출처가 없음 — 출처 = 공식 도움말 · 제품 문서의 주소나 문서 이름(찾지 못했으면 그 사례를 확인된 사례로 쓰지 않고 「확인하지 못함」으로 둠)")
    return out


# shortcut: 「중요한」 제약인지는 AI 가 따진다 — 기계는 기능 · 사례를 소개했는데 제약 칸이 비었거나 「없음」 뿐인 것만 잡음, 실제로 놓친 제약이 나오면 다른 AI 대조로 본다
def constraint_problems(cells):
    """기능 칸을 썼는데 중요한 제약 칸이 없거나 까닭 없이 「없음」이면 문제 글(REQ-H03-23 — 장단점과 별개로 부담을 기본 보고에서 알림)."""
    if not (cells.get("기능") and not is_none(cells["기능"])):  # 기능 칸이 비었거나 「없음」이면 소개한 기능이 없다(사례만 보인 답은 사례 검사가 따로 봄)
        return []
    c = cells.get("중요한 제약")
    if c is None or not c.strip():
        return ["기능을 소개했는데 중요한 제약 칸이 없음 — 계정 · 개인정보 · 운영 · 비용 · 제공 조건에 부담이 정말 없는지 따져 적는다"]
    if c.strip().strip("*").strip() in ("없음", "- 없음"):
        return ["중요한 제약이 「없음」인데 까닭이 없음 — 기능을 소개했으니 「없음 (까닭: …)」 꼴로 왜 없다고 보는지 적는다"]
    return []


def answer_case_problems(text):
    """답 글 하나의 사례 · 제약 문제 글 목록."""
    cells = cells_of(text)
    return case_problems(cells.get("확인된 사례")) + constraint_problems(cells)


# ---- 상세 계층 기록(구상답기록.md)과 답(기본 계층) 맞춤 · 3회차 E1 T3-B032 REQ-H03-54 ~ 56 · 65 ~ 67 ----
NOTE_FILE = "구상답기록.md"
DETAIL_ITEMS = ("검토한 사례 출처", "사례 비교", "다른 대안", "기술적 전제", "추가 위험", "발견 근거", "이전 결정과 변경 내역")
ENTRY = re.compile(r"^##\s*답\s*(\d+)\s*$", re.M)
DETAIL_HEAD = re.compile(r"^###\s*상세\s*$", re.M)
IMPORTANT = "[중요]"
WORD = re.compile(r"[가-힣A-Za-z0-9]{2,}")


def last_entry(text):
    """기록 글의 마지막 `## 답 N` 항목 글(없으면 None)."""
    found = list(ENTRY.finditer(text or ""))
    return text[found[-1].end():] if found else None


def _split_entry(entry):
    """항목 글을 (기본 칸 글, 상세 글)로 나눈다(`### 상세` 가 없으면 상세 글은 None)."""
    m = DETAIL_HEAD.search(entry)
    return (entry[:m.start()], entry[m.end():]) if m else (entry, None)


def note_problems(text):
    """구상답기록.md 의 마지막 항목이 칸 다섯(내용이 없으면 「없음」)과 상세 계층 일곱을 갖췄는지 본 문제 글 목록."""
    entry = last_entry(text)
    if entry is None:
        return [f"{NOTE_FILE} 에 `## 답 N` 항목이 없음 — 답마다 항목 하나를 덧붙인다"]
    head, detail = _split_entry(entry)
    cells = fields_in(head, FIRST_IDEA)
    out = []
    lacking = [n for n in FIRST_IDEA if n not in cells]
    if lacking:
        out.append("기록에 칸이 빠짐 = " + " · ".join(lacking) + " (칸 다섯을 모두 따져 적고 내용이 없으면 「없음」)")
    empty = [n for n, v in cells.items() if not v.strip()]
    if empty:
        out.append("기록에 비어 있는 칸 = " + " · ".join(empty) + " (내용이 없으면 「없음」)")
    if detail is None:
        out.append("상세 계층(`### 상세`)이 없음 — " + " · ".join(DETAIL_ITEMS) + " 을 둔다")
    else:
        items = fields_in(detail, DETAIL_ITEMS)
        gone = [n for n in DETAIL_ITEMS if not items.get(n, "").strip()]
        if gone:
            out.append("상세 계층에 빠지거나 비어 있는 것 = " + " · ".join(gone) + " (내용이 없으면 「없음」)")
        if cells.get("확인된 사례") and not is_none(cells["확인된 사례"]) and is_none(items.get("검토한 사례 출처", "없음")):
            out.append("확인된 사례를 적었는데 상세 계층의 「검토한 사례 출처」가 「없음」임 — 어떤 출처를 검토했는지 적는다")
    out += constraint_problems(cells)
    return out


def _covered(item, answer):
    """기록의 중요한 항목 글이 답에 말해졌는가(낱말 60% 이상이 답에 있으면 말한 것으로 봄)."""
    words = list(dict.fromkeys(WORD.findall(item)))
    return not words or sum(1 for w in words if w in answer) >= 0.6 * len(words)


# shortcut: 「중요한」 표시는 AI 가 기록에 단 [중요] 만 믿고(표시 안 한 위험은 못 잡음) · 답에 말했는지는 낱말이 60% 겹치는지로만 봄(같은 낱말을 쓰고 뜻을 뒤집은 글은 못 잡음) · 칸 내용이 기록과 같은 뜻인지는 못 봄, 놓침이 실제로 나오면 다른 AI 대조로 본다
def answer_problems(answer, note_text, project=None):
    """처음 구상 답(기본 계층)이 기록(상세 계층)의 마지막 항목과 맞는지 본 문제 글 목록(REQ-H03-65 · 66 · 67). project 가 있으면 [중요] 를 달지 않은 상세 글도 작은 AI 가 읽는다(G12e)."""
    entry = last_entry(note_text)
    if entry is None:
        return [f"{NOTE_FILE} 에 `## 답 N` 항목이 없음 — 답을 내기 전에 칸 다섯을 기록에 먼저 채운다"]
    head, detail = _split_entry(entry)
    recorded, shown = fields_in(head, FIRST_IDEA), cells_of(answer)
    out = []
    for name in FIRST_IDEA:
        if name not in recorded:
            continue  # 기록에 칸이 빠진 문제는 note_problems 가 말한다
        if is_none(recorded[name]):
            if name in shown:
                out.append(f"「{name}」은 기록에서 「없음」인데 답에 칸이 있음 — 「없음」인 칸은 답에서 빼고 기록에만 둔다")
        elif not shown.get(name, "").strip() or is_none(shown[name]):
            out.append(f"「{name}」은 기록에서 「없음」이 아닌데 답에 없음 — 「없음」이 아닌 칸은 빠짐없이 말한다")
    for line in entry.splitlines():
        if IMPORTANT in line:
            item = re.sub(r"^[\s\-*]*", "", line.replace(IMPORTANT, " ")).strip()
            if not _covered(item, answer):
                out.append(f"기록의 중요한 항목이 답(기본 계층)에 없음 — 중요한 위험 · 모순 · 결정 요청은 상세 계층에만 두지 않는다: {item}")
    if project and detail:  # G12e REQ-H03-65: [중요] 표시는 AI 가 달기 나름이라, 표시 없는 상세 글도 작은 AI 가 중요한 위험 · 모순 · 결정 요청인지 읽는다(판정을 못 받으면 지금처럼 표시한 것만 · 기록과 숫자로만 남김)
        found = fields_in(detail, DETAIL_ITEMS)
        lines = [re.sub(r"^[\s\-*]*", "", v).strip() for k, v in found.items() if k != "검토한 사례 출처" and v.strip() and not is_none(v) and IMPORTANT not in v]
        lines = [x for x in lines if len(x) >= 8][:6]
        if lines:
            import word_match
            for result in word_match.verify_texts(project, "important", lines, answer):
                if result.status == "ok" and not _covered(result.claim.item, answer):
                    out.append(f"상세 계층의 글이 중요한 위험 · 모순 · 결정 요청으로 읽히는데 [중요] 표시 없이 상세에만 있고 답(기본 계층)에 없음 — 기본 계층에 말하고 [중요] 를 단다: {result.claim.item}")
    return out + answer_case_problems(answer)


def hook_reasons(answer, project):
    """답을 끝낼 때 부르는 되돌림 글 목록: 처음 구상 칸(AI 의 현재 이해 · 확인된 사례 · 활용 가능성 · 중요한 제약 가운데 하나라도)을 쓴 답이면 기록과 맞춰 본다. 칸을 쓰지 않은 답은 지나간다."""
    shown = cells_of(answer)
    if not any(n in shown for n in FIRST_IDEA if n != "기능"):  # 「기능:」 한 줄은 다른 장면에서도 쓰므로 단독으로는 처음 구상 답으로 보지 않는다
        return []
    try:
        with open(os.path.join(project, NOTE_FILE), encoding="utf-8-sig", errors="replace") as f:
            note = f.read()
    except OSError as _err:  # 구상 메모를 못 읽으면 없음(None)으로 두고 부르는 쪽이 메모 없는 경우로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_cells:hook_reasons", _err, project)
        note = None
    found = [f"처음 구상 답의 칸 다섯을 {NOTE_FILE} 에 먼저 채워야 합니다(파일이 없습니다)."] if note is None else answer_problems(answer, note, project) + note_problems(note)
    return ["처음 구상 답이 기록과 맞지 않습니다: " + " / ".join(found) + " 기록을 고치거나 답을 고쳐 다시 씁니다."] if found else []
