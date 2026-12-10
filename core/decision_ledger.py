"""결정 장부(2026-12-09 · Plan-결정장부): 사용자 결정을 말씀을 받는 순간 한 번 적고, 도구는 장부만 본다.

- 쓰는 손 = 말씀 훅(adapters/claude-code/prompt_hook.py)이 부르는 heard 하나. 장부 파일은 보호 목록에 있어 AI 가 파일 도구 · 셸로 고치지 못한다(core/protect_guard.py).
- 바로 앞 AI 답의 「결정 요청:」 줄마다 그 말씀을 묶어 한 줄씩 적는다. 그 줄이 없으면 마지막 질문 줄에, 질문도 없으면 「사용자가 먼저 하신 말씀」 으로 한 줄 적는다.
- 한 줄 = 결정 기록 여덟 칸(core/record_fields.py FIELDS) + 바뀌는 것 + 결정 번호 · 요청 · 말씀 번호 · 원문. 결정 요청 줄 끝 〔분류: … | 확인한 범위: … | 계기: … | 바뀌는 것: …〕 은 AI 가 미리 적은 칸이라 「AI 가 채운 칸」 에 이름을 남긴다.
- 「N번 취소」 = 그 결정을 취소로 하는 줄 · 「N번은 …」 = 같은 요청의 새 줄. 결정마다 가장 나중 줄이 효력.
- lookup = 도구가 「사용자가 이 일을 정했는가」를 묻는 곳(spoken_log.fresh_last 가 이리로 넘긴다). 가장 나중 말씀인지는 보지 않고, 작은 AI 판정도 부르지 않는다.
파이썬 표준 라이브러리만 · 도구에 묶이지 않는다. 시험 = adapters/claude-code/test_decision_ledger.py.
"""
import json
import os
import re
from datetime import datetime

import record_fields
import spoken_log

FILE = "결정장부.jsonl"
ASK = re.compile(r"^[ \t>*\-「]*결정 요청\s*[:：]」?[ \t]*(?!없음)(\S.*)$", re.M)
BOX = re.compile(r"〔([^〔〕]*)〕[ \t]*$")
AI_FIELDS = ("분류", "확인한 범위", "계기", record_fields.CHANGE)
# 말씀 첫머리의 「N번 취소」 만(독립 검토 M1: 「주문 2번 취소 버튼」 이 결정 2 를 취소함) · 번호 여럿(「79번, 80번 취소」) · 「취소하지 마세요」 는 취소가 아님(2026-12-10)
CANCEL = re.compile(r"^\s*(?:결정\s*)?(\d[\d\s,，·、번과와및]*?)\s*(?:결정\s*)?(?:은|는|도)?\s*(?:모두|다|전부)?\s*취소(?!\s*(?:하지|안|않|말))"
                    r"(?:합니다|할게요|해\s*주세요|해\s*주십시오|하세요|해요|하구요|하고요|하고|요)?[\s.,!。]*")
AMEND = re.compile(r"^\s*(\d+)\s*번\s*(?:결정\s*)?(?:은|는)\s*(\S.*)$", re.S)
CITE = re.compile(r"〔\s*결정\s*(\d+)\s*〕")
FIRST = "(앞 답에 결정 요청 없음 · 사용자가 먼저 하신 말씀)"
ASKING = re.compile(r"(?:[?？]|(?<!으)니까|까요|나요|는지요|냐)[\s.…」』)]*$")  # 판정이 없을 때 말씀 끝이 묻는 꼴(「…아닙니까」 · 「…되었나요.」 · 물음표) · 「다 봤으니까」 는 묻는 꼴이 아님
QUESTION = re.compile(r"[?？][ \t」』)\]*]*$")
ASK_HOW = ("답에 「결정 요청: <정하실 일 · 고를 것>」 줄을 넣어 한 번 여쭙고, 말씀을 받으면 말씀 훅이 장부에 적은 〔결정 N〕 을 --record 에 적습니다"
           "(결정 요청 줄에 이 일의 이름을 넣어야 이 일의 결정으로 받습니다)")


def read(project):
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 오류기록에 남긴다
                    import error_log
                    error_log.note_broken("decision_ledger:read", _err, project)
    return out


def _append(project, row):
    with open(os.path.join(project, FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def asks(before):
    """앞 답의 결정 요청 줄들 → [(요청 글, AI 가 적은 칸 dict)]."""
    out = []
    for m in ASK.finditer(before or ""):
        text, fields = m.group(1).strip(), {}
        box = BOX.search(text)
        if box:
            for part in box.group(1).split("|"):
                k, sep, v = part.partition(":")
                if sep and k.strip() in AI_FIELDS and v.strip():
                    fields[k.strip()] = v.strip()
            text = text[:box.start()].strip()
        out.append((text, fields))
    if not out:  # 결정 요청 줄을 빠뜨린 답도 마지막 질문 줄을 요청으로 받는다(빠뜨렸다고 사용자가 같은 말씀을 되풀이하지 않게)
        qs = [ln.strip() for ln in (before or "").splitlines() if QUESTION.search(ln)]
        if qs:
            out.append((qs[-1], {}))
    return out


def current(project):
    """결정 번호 → 그 결정의 가장 나중 줄."""
    return {r["결정"]: r for r in read(project)}


def sync(project):
    """말씀기록에 있는데 장부에 아직 없는 말씀(말씀 훅이 장부를 못 쓴 때 · 말씀기록을 바로 쓰는 시험)을 차례대로 장부에 적는다.
    말씀기록 · 앞답기록도 보호 목록에 있어 훅만 쓰므로, 여기서 적는 것은 훅이 적었을 것과 같다."""
    have = {r.get("말씀") for r in read(project)}  # 가장 큰 번호만 보면 중간에 빠진 말씀이 영영 안 들어간다(독립 검토 L2)
    for r in sorted(spoken_log.read(project), key=lambda x: x["n"]):
        if r["n"] not in have:
            heard(project, r["n"], r.get("text", ""), spoken_log.before_of(project, r["n"]), at=r.get("at"), judged=r.get("판정"))


def _row(number, request, fields, said_n, text, status="유효", at=None):
    now = datetime.now()
    at = at or now.isoformat(timespec="seconds")
    row = {"결정": number, "요청": request, "말씀": said_n, "원문": text, "at": at,
           "누가": "사용자 원문", "적은 쪽": "사용자", "정한 날": at[:10], "적은 날": now.date().isoformat(), "상태": status}
    for k in AI_FIELDS:
        row[k] = fields.get(k, record_fields.NOT_FOUND)
    row["AI 가 채운 칸"] = [k for k in AI_FIELDS if k in fields]
    return row


def answers(text, judged=None):
    """이 말씀이 앞 답의 질문에 대한 답인가. 작은 AI 판정(answers_question)이 있으면 그것을, 없으면 말씀 끝이 묻는 꼴인지를 본다."""
    if isinstance(judged, dict) and isinstance(judged.get("answers_question"), bool):
        return judged["answers_question"]
    return not ASKING.search(text)


def heard(project, said_n, text, before, at=None, judged=None):
    """말씀 훅이 말씀마다 부른다 → 이번에 적은 줄들. 취소 · 고침 말씀이면 그 결정에 줄을 더하고, 아니면 앞 답의 결정 요청마다 한 줄씩(답이 아닌 말씀은 먼저 하신 말씀으로 한 줄)."""
    if not isinstance(text, str) or not text.strip() or not said_n:
        return []
    text = spoken_log.redact(text.strip())
    now = current(project)
    written = []
    asked = asks(before)
    fixing = not asked  # 앞 답이 결정을 여쭈었으면 이 말씀은 그 답이다(「3번은 좋아요」 는 보기 3번을 고른 것 · 독립 검토 M1) — 고침은 여쭘이 없을 때만 읽는다
    cancel = CANCEL.match(text)  # 취소는 「취소」 낱말이 있어 보기 고르기와 헷갈리지 않으니 여쭘이 있어도 읽는다(2026-12-10: AI 답은 거의 질문으로 끝나 취소가 막혔다)
    if cancel:
        for n in dict.fromkeys(int(x) for x in re.findall(r"\d+", cancel.group(1))):
            if n in now:
                old = now[n]
                row = _row(n, old["요청"], {k: old[k] for k in old.get("AI 가 채운 칸", [])}, said_n, text, status="취소", at=at)
                _append(project, row)
                written.append(row)
        rest = text[cancel.end():].strip()
        if not rest:  # 취소만 하신 말씀은 새 결정(질문의 답 · 먼저 하신 말씀)으로 적지 않는다
            return written
        if not asked:
            fixing = False  # 「79번 취소하고 이어서 하세요」 의 뒷말은 먼저 하신 말씀이지 고침이 아니다
    amend = AMEND.match(text) if fixing else None
    if amend and int(amend.group(1)) in now:
        old = now[int(amend.group(1))]
        row = _row(old["결정"], old["요청"], {k: old[k] for k in old.get("AI 가 채운 칸", [])}, said_n, text, at=at)
        row["바꾼 말씀"] = old.get("말씀")
        _append(project, row)
        return [row]
    number = max(now, default=0)
    if asked and not answers(text, judged):  # 되물음 · 다른 이야기는 그 결정 요청의 답으로 묶지 않는다(2026-12-10: 「…아닙니까?」 가 「써 보셨는지」 의 답으로 적힘)
        asked = []
    for request, fields in asked or [(FIRST, {})]:  # 묻지 않았는데 먼저 하신 말씀도 결정이다(되묻게 하지 않게 · 다른 일에 쓰는 것은 항목 · 시점 검사가 막음)
        number += 1
        row = _row(number, request, fields, said_n, text, at=at)
        _append(project, row)
        written.append(row)
    return written


def receipt(rows):
    """말씀 훅이 AI 에게 넘기는 글(적은 결정을 답 첫머리에 알리게)."""
    if not rows:
        return ""
    told = [r for r in rows if r["상태"] != "취소" and r["요청"] != FIRST]  # 여쭌 일의 답만 사용자께 알린다(먼저 하신 말씀 · 취소까지 알리면 「N번 취소」 안내가 매 답에 붙어 대화가 불어남 · 2026-12-10)
    quiet = [r for r in rows if r not in told]
    out = []
    if told:
        parts = [f"결정 {r['결정']}(요청 「{r['요청'][:80]}」 ← 「{r['원문'][:60]}」)" for r in told]
        out.append("결정 장부에 적었습니다: " + " · ".join(parts) + ". 답 첫머리에 「결정 N 으로 적었습니다: 요청 → 말씀」 을 한 줄로 알립니다(바로잡는 법을 덧붙여 사용자께 일을 넘기지 않습니다).")
    if quiet:
        parts = [f"결정 {r['결정']}" + ("(취소됨)" if r["상태"] == "취소" else "") for r in quiet]
        out.append("결정 장부에 조용히 적었습니다: " + " · ".join(parts) + ". 사용자께 따로 알리지 않습니다.")
    return " ".join(out) + " 이 결정을 쓰는 명령의 --record 에는 〔결정 N〕 을 적습니다."


def _after(row, after_n, after_at, spoken):
    if isinstance(after_n, int) and (row.get("말씀") or 0) <= after_n:
        return False
    if after_at is not None:  # 말씀한 시각은 말씀기록이 정본이다(장부 줄의 시각은 적은 때)
        start, said = spoken_log._when(after_at), spoken_log._when(spoken.get(row.get("말씀"), row.get("at")))
        if start is not None and (said is None or said < start):
            return False
    return True


def _nums(rows):
    return " · ".join(str(r["결정"]) for r in rows)


def lookup(project, record, after_n=None, after_at=None, item=None, last=False):
    """→ (말씀 한 줄 모양의 dict 또는 None, 안 되는 까닭 글). 받는 것 = 장부의 유효한 결정 가운데 record 가 가리키는 것(〔결정 N〕 또는 그 결정의 말씀) ·
    그 일이 생긴 뒤에 받은 것(after_n · after_at) · item 을 주면 요청 글이나 말씀이 그 항목을 가리키는 것. 가장 나중 말씀인지는 보지 않는다."""
    if not isinstance(record, str) or not record.strip():
        return None, "사용자 결정(--record)이 비어 있습니다 — " + ASK_HOW
    sync(project)
    now = current(project)
    if not now:
        return None, "결정 장부에 아직 사용자 결정이 없습니다 — " + ASK_HOW
    cited = sorted({int(n) for n in CITE.findall(record)})
    if cited:
        cands = [now[n] for n in cited if n in now]
        if not cands:
            return None, "〔결정 " + " · ".join(map(str, cited)) + "〕 은 결정 장부에 없는 번호입니다 — " + ASK_HOW
    else:
        said = {r["n"] for r in spoken_log.find_labeled_whole(project, record)}
        cands = [r for r in now.values() if r.get("말씀") in said]
        if not cands:
            return None, "그 말씀은 결정 요청에 대한 답으로 결정 장부에 적혀 있지 않습니다 — " + ASK_HOW
    live = [r for r in cands if r.get("상태") == "유효"]
    if not live:
        return None, f"그 결정(결정 {_nums(cands)})은 사용자께서 취소하셨습니다 — " + ASK_HOW
    spoken = {s["n"]: s.get("at") for s in spoken_log.read(project)}
    timely = [r for r in live if _after(r, after_n, after_at, spoken)]
    if not timely:
        return None, f"그 결정(결정 {_nums(live)})은 이 일이 생기기 전에 받은 결정입니다 — " + ASK_HOW
    if item:
        named = [r for r in timely if spoken_log.names_item(r.get("요청", "") + " " + r.get("원문", ""), item)]
        if not named:
            words = item if isinstance(item, str) else " · ".join(w for w in item if w)
            return None, f"그 결정(결정 {_nums(timely)})의 요청은 「{words}」 을(를) 가리키지 않습니다 — " + ASK_HOW
        timely = named
    else:  # 항목을 넘기지 않는 도구(맡김 · 작은 고침 · 시험 지우기 등)는 무엇에 대한 결정인지 가릴 수 없으므로 가장 나중 말씀만 받는다(독립 검토 H1: 상관없는 옛 「네」 가 받아짐)
        last = True
    best = max(timely, key=lambda r: (r.get("말씀") or 0, r["결정"]))
    if last and best.get("말씀") != max(spoken, default=0):  # 다섯 가지(위험 명령 · 배포)는 가장 나중 말씀만 받는다(그 사이 다른 말씀이 끼면 다시 여쭙는다)
        return None, f"그 결정(결정 {best['결정']}) 뒤에 사용자께서 다른 말씀을 하셨습니다 — 위험 명령 · 배포 허락과 무엇에 대한 것인지 가릴 항목이 없는 허락은 가장 나중 말씀으로만 받습니다(다시 여쭙습니다)"
    return {"n": best.get("말씀"), "text": best.get("원문", ""), "at": spoken.get(best.get("말씀"), best.get("at")), "결정": best["결정"], "요청": best.get("요청", "")}, ""
