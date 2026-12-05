"""H1 — 구상 요약이 확정되는 지점(다음 단계 동의를 받는 순간)의 확인 항목 모음.

답마다 검사하지 않고, 사용자가 구상 요약에 동의해 다음 단계로 넘어가는 순간에 구상 기록 · 구상 요약 · 위험짚기의 칸이 채워졌는지 한 번에 본다.
빈 곳이 있으면 core/idea_check.py advance 가 동의를 남기지 않고 아래 문제 글을 AI 에게 돌려준다(막힘은 모두 AI 가 파일을 고치면 풀린다 — 사용자께 다시 묻지 않는다).
확인 항목은 CHECKS 표 한 곳에 모은다: 항목이 늘면 표의 줄만 늘어난다. 칸에 든 내용이 알맞은지는 보지 않는다(글 모양 검사만) — 그것은 `preview` 가 만드는 「확정 전에 확인하실 것」 몇 줄을 사용자가 보고 판단한다.
쓰는 곳: core/idea_check.py(advance · status · preview). 시험 = adapters/claude-code/test_final_h1.py. 한계 = 제작 기록.
"""
import os
import re

import spoken_log

LINK = re.compile(r"〔[^〕]*〕")
RECORD_ITEM = re.compile(r"^\s*[-*]\s*\[([^\]]*)\]\s*(.+?)\s*$")
FEATURE = re.compile(r"^기능\s*[:：]\s*(.*)$")
FEATURE_LABELS = ("장단점", "제약과 부담", "꺼낸 쪽")
LABEL = re.compile(r"(" + "|".join(FEATURE_LABELS) + r")\s*[:：]")
ORIGINS = ("사용자", "AI 제안")
TRIM = " \t—–·|/,"


class Ctx:
    """확인에 쓰는 글을 한 번만 읽어 둔 묶음(파일이 없으면 그 글은 None)."""

    def __init__(self, project):
        self.project = project
        self.record = _read(project, "구상기록.md")
        self.summary = _read(project, "구상요약.md")
        self.rows = spoken_log.read(project)


def _read(project, name):
    try:
        with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError as _err:  # 파일이 없거나 못 읽으면 None 이다 · 부르는 쪽이 기록 없음으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_confirm:_read", _err, project)
        return None


def feature_lines(record):
    """구상 기록의 [확정] 줄 가운데 「기능: …」 로 시작하는 줄 → [{이름, 칸: {장단점 · 제약과 부담 · 꺼낸 쪽: 값}}]. shortcut: 기능 표지는 AI 가 다는 것이라 표지 없는 기능 줄은 못 잡음(한계 조각 참고), 고칠 때 = 표지 없는 기능 줄이 실측될 때 표지 없는 줄도 읽는다."""
    out = []
    for line in (record or "").splitlines():
        m = RECORD_ITEM.match(line)
        if not m or m.group(1).strip() != "확정":
            continue
        body = LINK.sub("", m.group(2)).strip()
        f = FEATURE.match(body)
        if not f:
            continue
        text = f.group(1)
        marks = list(LABEL.finditer(text))
        name = (text[:marks[0].start()] if marks else text).strip(TRIM)
        cells = {}
        for i, mk in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            cells[mk.group(1)] = text[mk.end():end].strip(TRIM)
        out.append({"이름": name or "(이름 없음)", "칸": cells})
    return out


def _is_bare_none(value):
    return value.strip().strip("*").strip() in ("없음", "- 없음")


# 구상-2 (REQ-H03-18 · 22 · 23): 확정된 기능 줄마다 장단점 · 제약과 부담 · 꺼낸 쪽이 비어 있지 않음. 칸이 실질적인지는 못 봄 — 확정 전에 보이는 글(preview)을 사용자가 봄
def feature_cells(ctx):
    out = []
    for feat in feature_lines(ctx.record):
        cells, name = feat["칸"], feat["이름"]
        where = f"구상기록.md 의 기능 「{name}」 줄"
        if not cells.get("장단점"):
            out.append(f"{where}에 「장단점:」 이 없거나 비어 있음 — 이 기능의 좋은 점과 나쁜 점을 한 줄로 적음")
        burden = cells.get("제약과 부담")
        if not burden:
            out.append(f"{where}에 「제약과 부담:」 이 없거나 비어 있음 — 계정 · 개인정보 · 운영 · 비용 · 제공 조건의 부담을 적음(정말 없으면 「없음 (까닭: …)」)")
        elif _is_bare_none(burden):
            out.append(f"{where}의 「제약과 부담」 이 까닭 없는 「없음」 — 「없음 (까닭: …)」 꼴로 왜 부담이 없다고 보는지 적음")
        origin = cells.get("꺼낸 쪽")
        if origin is None or not origin:
            out.append(f"{where}에 「꺼낸 쪽:」 이 없거나 비어 있음 — 「사용자」 또는 「AI 제안」 으로 적음(AI 가 먼저 꺼낸 기능이면 사용자께 그렇게 보임)")
        elif origin not in ORIGINS:
            out.append(f"{where}의 「꺼낸 쪽」 이 「{origin}」 — 「사용자」 또는 「AI 제안」 가운데 하나로 적음")
    return out


def topic_rows(summary):
    """구상 요약 「논의 주제」 표의 줄 → [칸 목록](머리 줄 · 구분 줄은 뺌)."""
    import idea_check
    out = []
    for line in idea_check._sections(summary or "").get("논의 주제", []):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3 or cells[0] == "주제" or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        out.append(cells)
    return out


# 구상-6 (REQ-H03-76 · 77): 「해당 없음」 주제에 까닭이 있고, 여덟 주제 밖에 더한 주제 줄에 까닭이 있음. 까닭이 맞는 말인지는 못 봄 — 「정할 것」 칸 글이나 「까닭」 열이 비어 있지 않은지만 봄
def topic_reasons(ctx):
    import idea_check
    out = []
    for cells in topic_rows(ctx.summary):
        name, what, result = cells[0], cells[1], cells[2]
        reason_col = cells[3] if len(cells) > 3 else ""
        if result == "해당 없음" and not reason_col and not what.replace("해당 없음", "").strip(TRIM):
            out.append(f"구상요약.md 「논의 주제」 표의 「{name}」 이 「해당 없음」 이라고만 적혀 있음 — 「정할 것」 칸에 왜 해당하지 않는지 까닭을 적음")
        if name not in idea_check.TOPICS and not reason_col and "까닭" not in " ".join(cells):
            out.append(f"구상요약.md 「논의 주제」 표에 여덟 주제 밖의 주제 「{name}」 이 있는데 까닭이 없음 — 표에 「까닭」 열을 더해 왜 이 주제를 더했는지 한 줄 적음")
    return out


# shortcut: 고른 말씀이 호감 표현뿐인지는 호감 낱말(또는 말씀 기록의 작은 AI 판정)로만 보고, 고른 주제가 그 말씀에서 왔는지(주제 이름이 나오는지)는 보지 않음 — 「네」 한 마디가 어느 주제를 고른 것인지는 앞 질문을 봐야 해 낱말로는 못 가름, 고칠 때 = 호감 표현을 놓치는 일이 실측될 때 낱말을 넓힌다
# 구상-3 (REQ-H03-70 · 72 · 81): 「어떻게 만들지」 가 생길 때 주제 표에 아직 미정인 줄이 없고(사용자가 나중으로 미룬 줄은 뺌), 「고른 말씀」 이 호감 표현뿐이 아님
def topics_finished(ctx):
    import idea_check
    sections = idea_check._sections(ctx.summary or "")
    if not sections.get("어떻게 만들지"):
        return []
    out = []
    for cells in topic_rows(ctx.summary):
        if cells[2] == "미정" and "나중에" not in " ".join(cells):
            out.append(f"구상요약.md 「논의 주제」 표의 「{cells[0]}」 이 아직 미정인데 「어떻게 만들지」 설명이 있음 — 고른 주제의 논의가 끝난 뒤에 설명으로 넘어감. 논의가 끝났으면 결과를 "
                       "논의함 · 맡김 · 해당 없음 가운데 하나로 고치고, 아직 정하지 않으셨으면 사용자께 추천안과 함께 한 번에 여쭙습니다(사용자가 나중에 정하겠다고 하신 것은 「나중에 정하기로 하심 〔말씀 N〕」 을 줄에 적음)")
    picked = next((line for line in sections.get("논의 주제", []) if line.startswith("고른 말씀")), "")
    by_n = {r["n"]: r for r in ctx.rows}
    for n in (int(x) for x in idea_check.SPOKEN_LINK.findall(picked)):
        row = by_n.get(n)
        why = idea_check.like_only_reason(row["text"], row.get("판정")) if row else ""
        if why:
            out.append(f"구상요약.md 「논의 주제」 의 고른 말씀 {n} 이 {why} — 「논의 권장」 표시에 좋다고만 하신 것은 주제를 고른 것이 아님. 사용자께 어느 주제를 논의할지 쉬운 말로 한 번 여쭙고 받은 말씀 번호로 고침")
    return out


# shortcut: 구상답기록.md 가 있을 때만 봄(처음 구상 답을 했는데 기록 파일을 아예 만들지 않은 경우는 답 끝 훅이 칸을 쓴 답에서 따로 되돌림 · 이 지점에서는 못 봄), 고칠 때 = 답 수를 센 장부가 생길 때
# 구상-8 (REQ-H03-55): 구상답기록.md 의 답마다 칸 다섯이 모두 있고 비어 있지 않음(내용이 없으면 「없음」). 칸 내용이 실질적인지는 못 봄
def note_cells(ctx):
    import idea_cells
    from report_fields import FIRST_IDEA, fields_in
    note = _read(ctx.project, idea_cells.NOTE_FILE)
    if note is None:
        return []
    out = []
    marks = list(idea_cells.ENTRY.finditer(note))
    for i, mk in enumerate(marks):
        entry = note[mk.end():(marks[i + 1].start() if i + 1 < len(marks) else len(note))]
        head = idea_cells._split_entry(entry)[0]
        cells = fields_in(head, FIRST_IDEA)
        lacking = [n for n in FIRST_IDEA if n not in cells or not cells[n].strip()]
        if lacking:
            out.append(f"{idea_cells.NOTE_FILE} 의 답 {mk.group(1)} 에 칸이 빠졌거나 비어 있음 = " + " · ".join(lacking) + " — 칸 다섯을 모두 적고 내용이 없는 칸은 「없음」 이라고 적음")
    return out


# 구상-10 (REQ-H01-24): 구상 요약의 목적(사용자 목표) · 흐름(사용 장면) 칸이 비어 있지 않음. 기반(어떻게 만들지의 쓰는 곳 · 자료를 두는 곳)은 idea_check.topic_problems 가 이미 봄. 칸이 아예 없는 것도 이미 있던 빠진 칸 검사가 봄
def summary_basis(ctx):
    import idea_check
    sections = idea_check._sections(ctx.summary or "")
    return [f"구상요약.md 의 「{name}」 칸이 비어 있음 — {what}을 한두 줄로 적음" for name, what in (("사용자 목표", "프로그램의 목적(왜 만드는지)"), ("사용 장면", "쓰이는 흐름(누가 어떤 장면에서 어떻게 쓰는지)"))
            if name in sections and not sections[name]]


# shortcut: 주제표가 「논의 권장」 · 「맡기시면」 꼴을 한 줄이라도 쓰고 있을 때만 줄마다 그 꼴을 요구함(꼴을 아예 안 쓴 옛 요약은 막다른 길이 되지 않게 지나가고, 어느 주제에 「논의 권장」 을 붙여야 맞는지는 문안 6번으로 사용자가 봄), 고칠 때 = 꼴 없이 지나간 요약이 실제로 나올 때
# 구상-12 (REQ-H03-78 · 79): 주제표 줄마다 「논의 권장」 여부(권장이 적혀 있음)가 있고, 기능이 아닌 주제 줄마다 「맡기시면 이렇게 정합니다」 한 줄이 있다(「해당 없음」 줄은 뺌)
def topic_marks(ctx):
    import idea_check
    rows = topic_rows(ctx.summary)
    if not any("논의 권장" in " ".join(c) or "맡기시면" in " ".join(c) for c in rows):
        return []
    out = []
    for cells in rows:
        text = " ".join(cells)
        if "권장" not in text and cells[2] != "해당 없음":
            out.append(f"구상요약.md 「논의 주제」 표의 「{cells[0]}」 줄에 「논의 권장」 여부가 없음 — 다르게 정하면 사용자 눈에 보이는 결과나 쓰는 방식이 달라지거나 나중에 바꾸기 어려운 주제면 「정할 것」 칸에 「논의 권장」 을, 아니면 「논의 권장 아님」 을 적음")
        if cells[0] in idea_check.TOPICS and cells[0] != idea_check.TOPICS[0] and cells[2] != "해당 없음" and "맡기시면" not in text:
            out.append(f"구상요약.md 「논의 주제」 표의 「{cells[0]}」 줄에 「맡기시면 이렇게 정합니다: …」 가 없음 — 사용자가 이 주제를 맡기면 제가 어떻게 정할지 한 줄을 「정할 것」 칸에 적음")
    return out


# shortcut: 줄에 적힌 글(추천안 · 사례 · 「제가 정한 것」 표시가 맞는지)은 못 봄 — 칸이 비지 않았고 정해진 값인지만 봄. 목록을 「먼저」 보였는지 차례는 대화 중이라 못 봄 · 목록 파일이 아예 없으면(옛 구상) 지나가며 기록(topic_list.note_skip), 고칠 때 = 줄 내용이 틀린 채 지나가는 일이 실측될 때 내용 대조를 더한다
# 구상-5 (REQ-H03-100 · 102 · 112 · 115 · 116 · 117 · 118 · 120 · 121): 논의한 주제마다 세부 논제 목록 기록이 있고, 줄마다 추천안(기능 고르기 줄은 사례와 장단점) · 제가 정한 것 · 논의 권장 칸이 차 있고, 맡김에 정한 내용이 있고, 뒤에 더한 줄에 까닭이 있고, 답 없는 줄이 맡김으로 바뀌지 않음
def topic_lists(ctx):
    import idea_check
    import topic_list
    picked = [(c[0], c[2]) for c in topic_rows(ctx.summary)]
    return topic_list.problems(ctx.project, picked, idea_check._sections(ctx.summary or "").get("미정", []))


# shortcut: 고치신 줄이 다시 확인받았는지를 「고치라고 하신 말씀이 가장 나중 말씀인가」로만 봄(고친 뒤 요약을 보고 승인하신 것인지 뜻은 못 가름 · 고친 뒤 요약을 사용자께 보였는지는 H3 의 요약 지문 대조가 따로 봄), 고칠 때 = 고친 뒤 요약을 보지 않고 승인한 일이 실측될 때 고친 뒤 요약 대조를 더한다
# 구상-11 (REQ-H03-34 · 69 · 85): 사용자가 고치라고 하셔서 고친 구상 요약의 줄은 고친 뒤 새로 승인하신 말씀을 받아야 다시 확인된 것이다
def amended_lines(ctx):
    import user_amend
    latest = max((r["n"] for r in ctx.rows), default=0)
    return user_amend.problems(ctx.project, latest)


IMPORTED_FILE = "가져온문서.md"
SHOW_MAX = 5
# shortcut: 가져온 문서의 확정 줄이 구상 기록의 확정 줄 안에 글자 그대로 들어 있는지만 견줌(뜻이 같은데 말만 바꾼 줄도 「달라짐」 으로 뜨고, 취향대로 바꾼 것과의 구별은 사용자가 봄) · 가져온문서.md 는 AI 가 가져온 문서의 확정 줄을 옮겨 두는 파일(이 이름은 이 변경에서 정함 — 파일이 없으면 보이지 않음), 고칠 때 = 말만 바꾼 줄이 헛으로 뜨는 일이 자주 실측될 때 뜻 대조를 더한다
def imported_changes(project, record):
    """가져온문서.md 의 [확정] 줄 가운데 구상 기록의 [확정] 줄에 글자 그대로 옮겨지지 않은 것의 목록."""
    imported = _read(project, IMPORTED_FILE)
    if imported is None:
        return []

    def flat(text):
        return re.sub(r"\s+", "", LINK.sub("", text))
    kept = [flat(m.group(2)) for m in (RECORD_ITEM.match(x) for x in (record or "").splitlines()) if m and m.group(1).strip() == "확정"]
    out = []
    for line in imported.splitlines():
        m = RECORD_ITEM.match(line)
        if m and m.group(1).strip() == "확정" and flat(m.group(2)) and not any(flat(m.group(2)) in k for k in kept):
            out.append(LINK.sub("", m.group(2)).strip())
    return out


# shortcut: 사용자가 바꾸라고 하신 줄인지는 「바꾸라는 말씀(작은 AI 판정 또는 낱말)이 있고 그 말씀과 가져온 줄이 앞 두 글자 낱말을 하나라도 나눠 가짐」으로만 봄(다른 줄을 바꾸라는 말씀과 낱말이 겹치면 놓치고 말씀의 뜻까지는 못 가림), 고칠 때 = 놓침이 실측될 때
def imported_unexplained(project, record=None):
    """K4(REQ-H03-07 ·  통제 요구): 가져온 문서의 확정 줄이 구상 기록에서 달라지거나 빠졌는데 그 줄을 바꾸라고 하신 사용자 말씀이 없는 것(= AI 취향대로 바꾼 것)의 목록."""
    changed = imported_changes(project, record if record is not None else (_read(project, "구상기록.md") or ""))
    if not changed:
        return []
    import change_request
    import spoken_log

    def stems(text):
        return {w[:2] for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", LINK.sub("", text))}
    asked = [stems(r["text"]) for r in spoken_log.read(project) if change_request.is_change_request(r["text"], r.get("판정"))]
    return [line for line in changed if not any(stems(line) & a for a in asked)]


def imported_problems(project):
    """단계를 옮길 때 거절할 문제 글 목록(없으면 빈 목록)."""
    left = imported_unexplained(project)
    if not left:
        return []
    return ["가져오신 문서의 확정 줄이 구상 기록에서 달라지거나 빠졌는데, 그 줄을 바꾸라고 하신 사용자 말씀이 없습니다: " + _cap(left) + ". AI 가 문서 내용을 마음대로 바꾸지 않습니다 — "
            "구상 기록의 그 줄을 원래 문장 그대로 되돌리거나, 사용자께 그 줄을 바꿔도 되는지 쉬운 말로 여쭙고 바꾸라고 하신 말씀을 받은 뒤에 바꿉니다."]


def _cap(items):
    """목록을 다섯 개까지만 보이고 나머지는 「외 n개」 로 센다."""
    shown = " · ".join(items[:SHOW_MAX])
    return shown + (f" 외 {len(items) - SHOW_MAX}개" if len(items) > SHOW_MAX else "")


def _topic_line(ctx):
    """REQ-H03-78 · 79: 주제표에서 「논의 권장」 이 붙은 주제와 「맡기시면」 줄이 있는 주제(없으면 빈 글) — 어느 주제에 붙인 것이 맞는지는 사용자가 본다."""
    rows = topic_rows(ctx.summary)
    rec = [c[0] for c in rows if "논의 권장" in " ".join(c) and "논의 권장 아님" not in " ".join(c)]
    delegate = [c[0] for c in rows if "맡기시면" in " ".join(c)]
    if not rec and not delegate:
        return ""
    return f"6. 주제표에서 논의를 권한 주제 {len(rec)}개: {_cap(rec) if rec else '없음'} · 맡기시면 이렇게 정하겠다고 적은 주제 {len(delegate)}개: {_cap(delegate) if delegate else '없음'} — 권한 주제가 맞는지 봐 주세요."


def preview(project):
    """다음 단계 동의를 여쭙는 자리에 붙일 「확정 전에 확인하실 것」(머리 한 줄 + 번호 다섯 줄). 구상 기록 · 구상 요약 · 위험짚기에서 코드가 채운다 — 사용자가 답해야 하는 질문을 새로 만들지 않는다."""
    import idea_check
    import risk_check
    ctx = Ctx(project)
    feats = feature_lines(ctx.record)
    ai_feats = [f["이름"] for f in feats if f["칸"].get("꺼낸 쪽") == "AI 제안"]
    changed = imported_changes(project, ctx.record)
    first = (f"1. 제가 먼저 꺼낸 기능 {len(ai_feats)}개: {_cap(ai_feats)} — 넣기로 하신 것이 맞는지 봐 주세요." if ai_feats
             else "1. 제가 먼저 꺼낸 기능: 없음(기능은 모두 사용자께서 말씀하신 것입니다).")
    if changed:
        first += f" 가져오신 문서와 달라지거나 빠진 확정 {len(changed)}개: {_cap(changed)}."
    burdens = [f"{f['이름']}: {f['칸'].get('제약과 부담', '(적지 않음)')}" for f in feats]
    sections = idea_check._sections(ctx.summary or "")
    decided = [LINK.sub("", re.sub(r"^[-*]?\s*AI 가 정한 것\s*[:：]\s*", "", line)).strip() for line in sections.get("어떻게 만들지", []) if re.match(r"^[-*]?\s*AI 가 정한 것\s*[:：]", line)]
    decided += [f"맡기신 주제 {c[0]}" for c in topic_rows(ctx.summary) if c[2] == "맡김"]
    import topic_list  # F12: 세부 논제 목록에서 AI 가 정한 줄 · 답 없는 줄도 같은 줄에 모아 보인다(사용자께 새 질문을 만들지 않음)
    decided = topic_list.ai_decided(project) + decided
    undecided = [LINK.sub("", re.sub(r"^[-*]\s+", "", line)).strip() for line in sections.get("미정", []) if re.sub(r"^[-*]\s+", "", line).strip() != "없음"]
    undecided += [u for u in topic_list.unanswered(project) if not any(u.split("(추천")[0] in x for x in undecided)]
    risk = _read(project, risk_check.FILE)
    level = risk_check._labeled(risk_check._sections(risk).get("보안 수준", []), "생길 수 있는 일") if risk else None
    import user_amend
    extra = [x for x in (topic_list.summary_line(project), user_amend.summary_line(project), _topic_line(ctx)) if x]
    return "\n".join([
        "확정 전에 확인하실 것 — 구상 요약",
        first,
        f"2. 기능마다 적은 단점과 부담(계정 · 비용 · 개인정보): {_cap(burdens) if burdens else '없음(기능 줄이 아직 없습니다)'}",
        f"3. 제가 정한 것 {len(decided)}개(맡기신 주제 포함): {_cap(decided) if decided else '없음'} — 바꾸고 싶은 것만 말씀해 주세요.",
        f"4. 아직 정하지 않은 것 {len(undecided)}개와 제 추천안: {_cap(undecided) if undecided else '없음'}",
        f"5. 망가지거나 남에게 보이면 생길 수 있는 일: {level or '아직 적지 않았습니다(위험짚기.md 의 보안 수준을 먼저 채웁니다)'}",
    ] + extra)


def _said_item(name, **options):
    """말씀 근거 항목 하나(T16 · core/said_basis.py 의 구상 요약용 함수 이름)를 확인 함수로 만든다. 구상 요약 파일이 없으면 보지 않는다(말씀 기록이 없으면 said_basis 가 지나간다)."""
    def run(ctx):
        if ctx.summary is None:
            return []
        import said_basis  # said_basis 가 idea_check 를 함수 안에서 불러오므로 여기서도 함수 안에서만 가져온다
        return getattr(said_basis, name)(ctx.project, ctx.summary, **options)
    return run


# 확인 항목 표: (이름, 채우는 요구, 확인 함수). 항목을 늘릴 때는 이 표에 줄을 더한다.
CHECKS = [
    ("구상-2", "REQ-H03-18 · 22 · 23", feature_cells),
    ("구상-3", "REQ-H03-70 · 72 · 81", topics_finished),
    ("구상-6", "REQ-H03-76 · 77", topic_reasons),
    ("구상-8", "REQ-H03-55", note_cells),
    ("구상-10", "REQ-H01-24", summary_basis),
    ("구상-11", "REQ-H03-34 · 69 · 85", amended_lines),
    ("구상-12", "REQ-H03-78 · 79", topic_marks),
    ("구상-5", "REQ-H03-100 · 102 · 112 · 115 · 116 · 117 · 118 · 120 · 121", topic_lists),
    ("말씀근거 구상-1", "REQ-H03-107 · 108", _said_item("deferred_problems")),  # T16: 「나중에」 가 사용자가 미루신 말씀인가
    ("말씀근거 구상-2", "REQ-H03-84", _said_item("delegation_problems", require_mark=False)),  # T16: 가리킨 말씀이 미루신 말씀인 「맡김」 만 막는다(번호 없는 맡김은 구상 지침의 표 꼴이라 막지 않음)
    ("말씀근거 구상-3", "REQ-H03-80", _said_item("topic_pick_problems")),  # T16: 고른 주제가 보인 주제 목록에 대한 답인가
]


def problems(project):
    """확정 지점의 확인 항목을 모두 돌려 문제 글 목록을 만든다(없으면 빈 목록)."""
    ctx = Ctx(project)
    out = []
    for _, _, check in CHECKS:
        out += check(ctx)
    return out
