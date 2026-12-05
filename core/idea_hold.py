"""제외 · 미정 · 보류가 계획에 새지 않게 막는 검사(3회차 E1 T3-B028 · 도구에 묶이지 않는 핵심).

REQ-H03-44(꼭): 사용자가 제외한 기능은 사용자가 요청하지 않는 한 구현 계획(설계 계획 · 작업 계획)에 들어가지 않는다.
  제외한 기능 = 구상기록.md 의 `[제외]` 줄 + 사람용명세.md 의 〔제외〕 상태 기능. 뒤에 같은 이름의 `[확정]` 줄(사용자가 다시 요청해 채택)이 있으면 제외가 풀린 것으로 본다.
REQ-H03-40: 미정에 기대는 작업만 보류된다 — 기계용명세.json 에서 상태가 「미결정·보류」인 요구에 기대는 작업은 진행 중 · 끝으로 옮기지 못한다(다른 작업은 영향이 없다).
부르는 곳 = core/spec_pipeline.py(approve 작업계획 · 설계계획 · ready) · core/progress.py(task). 시험 = adapters/claude-code/test_round3_e1.py.
"""
import json
import os
import re

import ledger_io

RECORD = "구상기록.md"
SPEC = "사람용명세.md"
LEDGER = "작업장부.csv"
DESIGN = "설계계획.md"
MACHINE = "기계용명세.json"
ITEM = re.compile(r"^\s*[-*]\s*\[([^\]]*)\]\s*(.+?)\s*$")
LINK = re.compile(r"〔[^〕]*〕")
FEATURE = re.compile(r"^###\s*기능\s*[:：]\s*(.*?)\s*$")
WAITING = ("미결정·보류",)
# 「- [제외] 없음」 은 제외한 기능이 없다는 표시다(스킬 fw-idea 가 「- [미정] 없음」 꼴을 안내함) — 2026-11-26 체험: 「없음」 을 기능 이름으로 읽어 설계 계획을 거절했다
NOTHING = re.compile(r"^(?:해당\s*)?(?:없음|없습니다|아직\s*없음)[.。]?$")
MAX_PAIRS = 12  # G12e: 한 번에 작은 AI 에게 묻는 (제외한 기능, 계획 글) 짝의 상한(넘으면 앞쪽만 · 비용)


def _read(project, name):
    try:
        with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace", newline="") as f:
            return f.read().replace("\r\n", "\n")
    except OSError as _err:  # 파일이 없거나 못 읽으면 None 이다 · 부르는 쪽이 기록 없음으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_hold:_read", _err, project)
        return None


def _name(body):
    """항목 글에서 기능 이름만(〔…〕 표지와 「 — 」 「 : 」 「(」 뒤 설명은 뗀다)."""
    text = LINK.sub("", body)
    text = re.split(r"\s[—–-]\s|\s*[:：(（]", text, maxsplit=1)[0]
    return text.strip()


def _squeeze(text):
    return re.sub(r"\s+", "", text)


# shortcut: 같은 기능인지는 이름 글자가 계획 글에 그대로 들어 있는지로만 봄(다른 말로 바꿔 쓴 같은 기능은 놓치고 · 이름이 짧으면 다른 뜻의 글에도 맞을 수 있음 — 「같은 기능인지」는 다른 AI 대조와 사용자 확인이 봄), 놓침이 실제로 나오면 이름 칸을 따로 두게 한다
def excluded_names(project):
    """제외한 기능 이름들(구상기록.md 의 [제외] 줄 가운데 뒤에 같은 이름의 [확정] 줄이 없는 것 + 사람용명세.md 의 〔제외〕 기능)."""
    names = []
    record = _read(project, RECORD)
    if record:
        items = [(m.group(1).strip(), _name(m.group(2))) for m in (ITEM.match(line) for line in record.splitlines()) if m]
        for i, (state, name) in enumerate(items):
            if state == "제외" and len(name) >= 2 and not any(s == "확정" and name in n for s, n in items[i + 1:]):
                names.append(name)
    spec = _read(project, SPEC)
    for line in (spec or "").splitlines():
        m = FEATURE.match(line)
        if m:
            sm = re.search(r"〔([^〔〕]*)〕\s*$", m.group(1))
            if sm and sm.group(1).strip() == "제외":
                names.append(m.group(1)[:sm.start()].strip())
    return list(dict.fromkeys(n for n in names if len(n) >= 2 and not NOTHING.match(n)))


def _ledger_texts(project):
    try:
        rows = ledger_io.read_rows(os.path.join(project, LEDGER))  # 장부를 읽는 곳과 같은 읽기(UTF-8 → cp949) · # 로 시작하는 머리 줄은 뺀다
    except (OSError, UnicodeError) as _err:  # 장부를 못 읽으면 빈 목록이다 · 장부에서 보류 대상을 찾지 못해 보류 알림이 나오지 않을 수 있다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_hold:_ledger_texts", _err, project)
        return []
    return [(r.get("작업 ID") or "?", (r.get("목적") or "") + " " + (r.get("영향 범위") or "")) for r in rows]


def excluded_in_plan(project, ledger=True, design=True):
    """제외한 기능이 작업 계획(작업장부.csv 의 목적 · 영향 범위)이나 설계 계획 글에 들어 있는 곳의 문제 글 목록(없으면 빈 목록)."""
    names = excluded_names(project)
    out = []
    if not names:
        return out
    pairs = []  # G12e REQ-H03-44: 이름 대조에 걸리지 않은 (제외한 기능, 계획 글) 짝 — 다른 말로 풀어 쓴 같은 기능인지 작은 AI 가 가른다
    if ledger:
        for tid, text in _ledger_texts(project):
            for n in names:
                if _squeeze(n) in _squeeze(text):
                    out.append(f"제외한 기능 「{n}」이 작업 {tid} 에 들어 있음")
                elif len(text.strip()) >= 6:
                    pairs.append((n, f"작업 {tid} ", text))
    if design:
        text = _read(project, DESIGN)
        if text:
            for n in names:
                if _squeeze(n) in _squeeze(text):
                    out.append(f"제외한 기능 「{n}」이 설계 계획에 들어 있음")
                else:
                    pairs.append((n, "설계 계획", text))
    pairs = pairs[:MAX_PAIRS]
    if pairs:
        import word_match
        got = word_match.verify_texts(project, "same_feature", [f"제외한 기능: {n} / 계획 글: {t[:1200]}" for n, _, t in pairs])
        out += [f"제외한 기능 「{n}」을(를) 다른 말로 풀어 쓴 것으로 읽히는 글이 {where}에 들어 있음(작은 AI 가 뜻으로 가렸습니다)" for (n, where, _), r in zip(pairs, got) if r.status == "ok"]
    return out


def waiting_reqs(project):
    """기계용명세.json 에서 상태가 미결정 · 보류인 요구 번호들."""
    text = _read(project, MACHINE)
    try:
        spec = json.loads(text) if text else {}
    except ValueError as _err:  # 기계용 명세 JSON 이 깨졌으면 보류 요구를 가리지 못해 빈 집합을 돌려준다(깨진 파일 자체는 이 함수가 알리지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("idea_hold:waiting_reqs", _err, project)
        return set()
    reqs = spec.get("요구") if isinstance(spec, dict) else None
    return {r.get("id") for r in reqs if isinstance(r, dict) and r.get("상태") in WAITING} if isinstance(reqs, list) else set()


def waiting_for_task(project, req_ids):
    """작업이 기대는 요구(req_ids) 가운데 미결정 · 보류인 것(정렬한 목록 · 없으면 빈 목록)."""
    return sorted(set(req_ids) & waiting_reqs(project))
