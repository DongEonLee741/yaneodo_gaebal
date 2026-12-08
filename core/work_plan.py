"""3회차 E3 — 작업 계획의 차례 · 작업 단위 설명 · 회차 구조(T3-B054 · B055 · B076 · 시험 = adapters/claude-code/test_round3_e3.py).

spec_pipeline.py 의 checklist · ready 와 새 명령(round-plan · plan-report · unit-report)이 부르는 검사 모음. 표 · 기록을 읽기만 하고 아무것도 고치지 않는다(보고 글만 낸다).
파이썬 표준 라이브러리와 같은 폴더의 ledger_io · spoken_log · tech_decision 만 쓴다(spec_pipeline 을 부르지 않는다 — 돌고 도는 import 를 피한다).

- 작업 계획의 차례(T3-B054): 단계는 준비 → 기반 → 기능 → 다듬기 → 업그레이드 다섯뿐(REQ-H07-11) · 앞 단계 작업이 뒤 단계 작업을 먼저 끝나야 할 일로 두지 않음(REQ-H07-07 · 104) ·
  작업 계획 파일은 하나(REQ-H07-10) · 같은 파일을 고치는 작업은 「동시에 해도 됨」에 넣지 않음(REQ-H07-13) · 오류 · 보안 · 무결성 일이 뒤 단계로 밀리면 알림(REQ-H07-42).
- 작업 단위 설명(T3-B055): 기능 작업 단위마다 작업단위설명.csv 한 줄(다섯 칸 · 쓰는 기술의 풀이 · 까닭 · 승인할 것 · REQ-H07-12 · 14 ~ 17 · 38) · 한 단위 설명(unit-report) · 계획 전체 보고(plan-report · REQ-H07-37).
- 회차 구조(T3-B076): 구현차례.json 의 칸과 작업의 회차 · 이야기 칸을 맞춘다 — 이야기 출처 · 회차마다 남은 이야기의 요소 · 회차 없는 요구 · 채워 뺀 이야기의 뒤 회차 작업과 통과 · 써 본 기록(REQ-H07-125 ~ 130 · 150).
"""
import csv
import io
import json
import os
import re

import ledger_io

STAGE_NAMES = ("준비", "기반", "기능", "다듬기", "업그레이드")
PLAN_FILES = ("작업배정.csv", "작업장부.csv")
# shortcut: 오류 · 보안 · 무결성 일을 목적 글의 낱말로만 가림(낱말 없는 말투는 놓치고 헛으로 잡을 수 있어 알림만 낸다), 고칠 때 = 놓침이 실제로 나올 때(다른 AI 대조 몫)
MUST_EARLY = re.compile(r"오류|에러|예외|보안|무결성|인증|암호|개인정보|백업|데이터 손상")


def ids_of(text):
    """작업장부 · 작업배정의 「요구」 · 「선행」 칸(공백 · 쉼표로 나눈 번호들)."""
    return [x for x in re.split(r"[,\s]+", text or "") if x]


def unlinked_tasks(tasks, req_ids):
    """요구와 이어지지 않은 작업 ID: 요구 칸이 비었거나 없는 요구를 가리킴. 「준비」 단계(틀 · 장치 확인)는 요구가 비어도 된다(결함 11 · 11-24 Codex 전용화 「고칩니다.」)."""
    return [t.get("작업 ID") for t in tasks
            if (not ids_of(t.get("요구")) and (t.get("단계") or "").strip() != "준비") or any(r not in req_ids for r in ids_of(t.get("요구")))]


def stage_problems(tasks):
    """→ (허용되지 않은 단계 이름의 작업 목록 [(작업 ID, 단계)], 거꾸로 걸린 선행 [(작업 ID, 선행 작업 ID)]).
    빈 단계는 여기서 보지 않는다(「단계 없는 작업」을 ready 가 따로 센다)."""
    index = {n: i for i, n in enumerate(STAGE_NAMES)}
    stage = {t.get("작업 ID"): (t.get("단계") or "").strip() for t in tasks}
    unknown = [(tid, s) for tid, s in stage.items() if s and s not in index]
    inverted = []
    for t in tasks:
        tid = t.get("작업 ID")
        if stage[tid] not in index:
            continue
        for p in ids_of(t.get("선행")):
            if stage.get(p) in index and index[stage[p]] > index[stage[tid]]:
                inverted.append((tid, p))
    return unknown, inverted


def stage_lines(tasks):
    """checklist 가 거절 이유로 보이는 글 목록(없으면 빈 목록)."""
    unknown, inverted = stage_problems(tasks)
    out = [f"작업 {tid} 의 단계 「{s}」 는 허용되지 않습니다({' · '.join(STAGE_NAMES)} 가운데 하나)" for tid, s in unknown]
    out += [f"작업 {tid} 이(가) 더 뒤 단계 작업 {p} 를 먼저 끝나야 할 일로 두었습니다(단계가 거꾸로 걸렸습니다 · 기초가 앞서야 합니다)" for tid, p in inverted]
    return out


PLAN_HEAD = {"작업 ID", "요구", "목적"}  # 작업 계획 표의 머리(작업배정 · 작업장부 · 체크리스트가 모두 이 칸을 가진다)


# shortcut: 프로젝트 폴더 바로 아래의 .csv 만 머리 칸으로 알아봄(하위 폴더 · 다른 확장자의 둘째 계획과 머리 칸 이름을 바꾼 계획은 못 가림 — 승인본 사본 폴더 · 복사해 둔 프레임워크 폴더의 표를 둘째 계획으로 세지 않으려고 하위 폴더는 보지 않음), 고칠 때 = 놓친 둘째 계획이 실제로 나올 때
def _is_plan_table(path):
    try:
        text = ledger_io.read_text(path)
    except (OSError, ValueError, ledger_io.LedgerEncodingError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:_is_plan_table", _err)
        return False  # 표를 읽지 못하면 작업 계획 표가 아닌 것(False)으로 본다 · 이름이 작업배정 · 작업장부로 시작하는 파일은 이름만으로 따로 걸린다(stray_plan_files)
    lines = [x for x in text.splitlines() if x.strip() and not x.lstrip("﻿").lstrip().startswith("#")]
    try:
        head = next(csv.reader([lines[0]])) if lines else []
    except csv.Error as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:_is_plan_table", _err)
        return False  # 머리 줄을 csv 로 읽지 못하면 작업 계획 표가 아닌 것(False)으로 본다 · 이름 검사는 따로 걸린다(stray_plan_files)
    return PLAN_HEAD <= {c.strip() for c in head}


def stray_plan_files(project):
    """프로젝트 폴더 바로 아래에서 작업 계획 파일 가운데 이름이 정해진 둘이 아닌 것 — 이름이 작업배정 · 작업장부로 시작하는 .csv 이거나, 이름과 상관없이 작업 계획 표의 머리 칸(작업 ID · 요구 · 목적)을 가진 .csv. 전체 업무 계획은 하나다(REQ-H07-10)."""
    try:
        names = sorted(os.listdir(project))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:stray_plan_files", _err, project)
        return []  # 프로젝트 폴더를 못 읽으면 빈 목록이다 · 다른 작업 계획 파일 알림만 빠진다
    return [n for n in names if n.endswith(".csv") and n not in PLAN_FILES and (n.startswith(("작업배정", "작업장부")) or _is_plan_table(os.path.join(project, n)))]


from testpath import TEST_DIRS  # noqa: E402  (G6j 상-1 · 중-2: 어느 작업이든 시험 파일이 필요하므로 영향 범위에 저절로 들어가는 시험 폴더 이름 · 시험 폴더 판정 한 곳 = testpath)
TEST_SCOPE = "tests/"


def _scope_words(text):
    return [w for w in re.split(r"[,;·\s]+", (text or "").strip()) if w]


def _is_test_word(word):
    return word.replace("\\", "/").strip().lstrip("./").rstrip("/").lower() in TEST_DIRS


def without_test_folder(text):
    """영향 범위 칸 글에서 시험 폴더 항목을 뺀 글(시험 폴더 항목이 없으면 글 그대로 · 작업 계획 승인의 판에 시험 폴더 항목이 들지 않게)."""
    words = _scope_words(text)
    return text if not any(_is_test_word(w) for w in words) else " ".join(w for w in words if not _is_test_word(w))


def with_test_folder(text):
    """영향 범위 칸 글에 시험 폴더 항목(tests/)을 더한 글. 범위가 비었거나 「미정」 · 「없음」 이면 글 그대로(정해지지 않은 범위를 시험 폴더만으로 채우지 않는다)."""
    words = _scope_words(text)
    if not scope_tokens(text) or any(_is_test_word(w) for w in words):
        return text
    return (text or "").strip() + " · " + TEST_SCOPE


def scope_tokens(text):
    """영향 범위 칸 → 정리한 경로 조각 집합(「미정」 · 「없음」 은 뺌)."""
    out = set()
    for tok in re.split(r"[,;·\s]+", (text or "").replace("\\", "/")):
        tok = tok.strip().lstrip("./").rstrip("/").lower()
        if tok and tok not in ("미정", "없음"):
            out.add(tok)
    return out


def scopes_overlap(a, b):
    """두 영향 범위가 같은 파일(또는 한쪽이 다른 쪽 폴더 안의 파일)을 가리키는가."""
    return any(x == y or x.startswith(y + "/") or y.startswith(x + "/") for x in scope_tokens(a) for y in scope_tokens(b))


def split_layer(layer, scope_of):
    """같은 층(서로 선행이 아닌 작업들)을 (정말 동시에 해도 되는 작업 목록, 영향 범위가 겹치는 작업 쌍 목록)으로 가른다."""
    # G7d 새-중-3: 저절로 들어간 시험 폴더 항목은 여기(작업 나누기)에서만 겹침으로 세지 않는다(모든 작업에 있어서, 세면 「동시에 해도 됨」이 늘 「없음」이 된다) · scopes_overlap 자체는 옛 뜻 그대로라 바뀐 파일을 알아채는 곳(auto_watch · rework · change_request)이 시험 폴더를 계속 본다
    pairs = [(x, y) for i, x in enumerate(layer) for y in layer[i + 1:] if scopes_overlap(without_test_folder(scope_of.get(x)), without_test_folder(scope_of.get(y)))]
    touched = {t for pair in pairs for t in pair}
    return [t for t in layer if t not in touched], pairs


def deferred_must_early(tasks):
    """오류 · 보안 · 무결성 일이 다듬기 · 업그레이드 단계에 있는 작업 ID 목록(알림용 · REQ-H07-42)."""
    return [t.get("작업 ID") for t in tasks if (t.get("단계") or "").strip() in STAGE_NAMES[3:] and MUST_EARLY.search(t.get("목적") or "")]


CONCERNS = ("오류|에러|예외", "보안|인증|암호|개인정보", "무결성|데이터 손상|백업")  # K4(REQ-H07-42): 처음 필요한 단계에서 함께 다뤄야 하는 일의 세 갈래(오류 · 보안 · 무결성)


def deferred_without_early(tasks):
    """K4(REQ-H07-42 ·  통제 요구): 오류 · 보안 · 무결성 일이 다듬기 · 업그레이드 단계에만 있고 같은 갈래를 준비 · 기반 · 기능 단계에서 다루는 작업이 없는 작업 ID 목록(개발 준비를 막는다).
    마지막 점검을 다듬기에 두는 것은 괜찮다: 같은 갈래의 작업이 앞 단계에도 있으면 미룬 것이 아니다.
    shortcut: 갈래는 작업 「목적」 칸의 낱말로만 알아본다(다른 말로 쓴 오류 · 보안 일은 놓침), 고칠 때 = 놓친 말투가 실측될 때."""
    early = [t.get("목적") or "" for t in tasks if (t.get("단계") or "").strip() in STAGE_NAMES[:3]]
    out = []
    for t in tasks:
        purpose = t.get("목적") or ""
        if (t.get("단계") or "").strip() not in STAGE_NAMES[3:] or not MUST_EARLY.search(purpose):
            continue
        groups = [rx for rx in CONCERNS if re.search(rx, purpose)]
        if not groups or any(not any(re.search(rx, e) for e in early) for rx in groups):
            out.append(t.get("작업 ID"))
    return out


# ---- T3-B055 작업 단위 설명 · 계획 보고 -------------------------------------------------------------------------------------------------------------------------------------

UNIT_FILE = "작업단위설명.csv"
UNIT_COLS = ("작업 단위", "만들 것", "만드는 방법", "동작 방식", "써 보는 방법", "이 작업 단위만 쓸 때", "쓰는 기술", "승인할 것")  # 「이 작업 단위만 쓸 때」 = 「이것만으로 동작하는가」를 확인하는 지점(REQ-H07-12 · 38)
ROUND_FILE = "구현차례.json"
STEP_FILE = "단계동의.json"
FLOW_MARK = "흐름켬.json"  # G4 REQ-H08-48: 새로 설치한 프로젝트가 늘 3회차 규칙을 켜도록 설치가 남기는 표시(adapters/claude-code/build.py)
OLD_MARK = "옛꼴프로젝트.json"  # 이 규칙이 생기기 전에 설치한 프로젝트라 규칙이 꺼져 있다는 표시(설치가 남김 · 보고가 알림)
NONE = "없음"


def flow_on(project):
    """3회차 규칙(구현 차례 · 작업 단위 설명 · 뜻 분류 · 승인 범위 표 · 설계 결정 칸 · 목표 연결 · 사용성 관문)을 거절로 거는 프로젝트인가 — 이 조건은 이 함수 하나뿐이고 다른 모듈은 이것을 부른다(회차 끝 리뷰 1 상-4).
    구현 차례를 적었거나 흐름켬.json(새 설치가 남김 · G4)이나 단계동의.json 이 있는 프로젝트 — 그 파일은 구상을 벗어나는 모든 길이 남긴다(stage.py next = 다음 단계 동의 · stage.py skip = 건너뜀 표시). 옛 꼴 프로젝트(두 파일이 없음)가 그대로 지나가게 좁힌 조건 · limits.md."""
    if any(os.path.exists(os.path.join(project, n)) for n in (ROUND_FILE, FLOW_MARK)):
        return True
    try:
        with open(os.path.join(project, STEP_FILE), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:  # 세 파일이 모두 없는 옛 꼴 프로젝트(꺼짐)
        return False
    except (OSError, ValueError) as _err:  # 있는데 못 읽는 기록은 앞과 같이 있는 것으로 본다(켜짐)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:flow_on", _err, project)
        return True
    return not (isinstance(data, dict) and set(data) == {"조건지문"})  # 옛 꼴 프로젝트가 recheck 로 위험 짚기 기준만 남긴 기록은 구상을 벗어난 동의 · 건너뜀이 아니다


PLAN_STRICT_KEY = "작업 계획 검사"  # 흐름켬.json 의 칸: 새 설치만 「요구별 판단 · 기반 작업 배정」 을 거절로 거는 표시(옛 프로젝트의 계획이 갑자기 막히지 않게 · T5 T14 )
PLAN_STRICT_VALUE = "요구별"


def plan_strict(project):
    """작업 계획 승인이 요구별 판단(REQ-H07-110)과 기반 작업 배정(REQ-H07-154)을 거절로 요구하는가 — 모든 프로젝트에서 참(2026-11-19).
    옛 프로젝트를 빼 두던 예외(새 설치 표시가 없으면 거짓)는 판정자가 「조건이 붙어 요구가 모든 프로젝트에서 지켜지지 않는다」 로 실패를 준 까닭이라 없앴다.
    이 검사는 작업 계획을 승인하는 순간에만 돌므로 이미 승인한 옛 계획을 다시 막지는 않는다."""
    return True


def unit_table(project):
    """작업단위설명.csv 의 줄(없으면 None). 글자 저장 방식은 ledger_io 한 곳에서."""
    path = os.path.join(project, UNIT_FILE)
    if not os.path.exists(path):
        return None
    return list(csv.DictReader(io.StringIO(ledger_io.read_text(path), newline="")))


def feature_units(tasks):
    """기능 단계 작업의 작업 단위 이름(차례대로 · 빈 칸과 「미정」은 뺌)."""
    units = [(t.get("작업 단위") or "").strip() for t in tasks if (t.get("단계") or "").strip() == "기능"]
    return list(dict.fromkeys(u for u in units if u and u != "미정"))


def blank_unit_tasks(tasks):
    """기능 단계 작업 가운데 작업 단위 칸이 비었거나 「미정」인 작업 ID 목록(회차 끝 리뷰 1 상-5: 이 칸이 비면 설명 표 · 사용성 · 사람 확인 관문이 그 작업을 보지 못한다)."""
    return [t.get("작업 ID") for t in tasks if (t.get("단계") or "").strip() == "기능" and (t.get("작업 단위") or "").strip() in ("", "미정")]


def decision_rows(project):
    """설계 계획의 결정 묶음과 구현 중 기술 결정에서 [{이름, 구분, 까닭}](상세 계층 · REQ-H07-16 · 17)."""
    import tech_decision
    rows = []
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8") as f:
            rows += [{"이름": b["이름"], "구분": b["칸"].get(tech_decision.KIND_CELL, ""), "까닭": b["칸"].get("까닭", "")} for b in tech_decision.parse_blocks(f.read())]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:decision_rows", _err, project)
        pass  # 설계계획.md 가 없으면 그 문서의 기술 결정 줄은 없고 아래 기술 결정 기록만 쓴다
    rows += [{"이름": e["이름"], "구분": e.get("구분", ""), "까닭": e.get("까닭", "")} for e in tech_decision.log_entries(project)]
    return rows


def tech_names(cell):
    return [x.strip() for x in re.split(r"[,;·/]", cell or "") if x.strip() and x.strip() != NONE]


def _matches(tech, name):
    a, b = tech.lower(), (name or "").lower()
    return bool(a and b and (a in b or b in a))


# shortcut: 기술 이름은 「쓰는 기술」 칸에 적힌 것만 풀이 · 까닭을 봄(칸에 적지 않은 기술 이름은 못 잡음), 풀이는 이름 바로 뒤 괄호에 두 글자 이상이 있는지만 봄(뜻이 맞는지 · 쉬운지는 사람이 봄), 고칠 때 = 놓침이 실제로 나올 때
def unit_lines(rows, tasks, decisions):
    """기능 작업 단위마다 설명 표 한 줄이 갖춰졌는지 → 문제 글 목록(REQ-H07-12 · 14 · 15 · 16 · 17 · 38). 쓸 내용이 없는 칸은 「없음」으로 적는다."""
    units = feature_units(tasks)
    if not units:
        return []
    if rows is None:
        return [f"{UNIT_FILE} 이 없습니다(기능 작업 단위 {len(units)}개 「{' · '.join(units)}」 의 설명을 표로 씁니다 · 칸 = {' · '.join(UNIT_COLS)})"]
    by = {(r.get("작업 단위") or "").strip(): r for r in rows}
    out = [f"작업 단위 「{u}」 의 설명 줄이 {UNIT_FILE} 에 없습니다" for u in units if u not in by]
    seen = set()
    for u in units:
        row = by.get(u)
        if row is None:
            continue
        out += [f"작업 단위 「{u}」 의 「{c}」 칸이 비었습니다(쓸 것이 없으면 「{NONE}」)" for c in UNIT_COLS[1:] if not (row.get(c) or "").strip()]
        text = " ".join((row.get(c) or "") for c in ("만들 것", "만드는 방법", "동작 방식", "써 보는 방법"))
        for tech in tech_names(row.get("쓰는 기술")):
            if tech not in text:
                out.append(f"작업 단위 「{u}」: 쓰는 기술 「{tech}」 이(가) 설명 글에 나오지 않습니다(기술 이름은 처음 나올 때 풀이를 붙입니다)")
            elif tech not in seen and not re.match(re.escape(tech) + r"\s*[(（][^)）]{2,}[)）]", text[text.index(tech):]):
                out.append(f"작업 단위 「{u}」: 기술 이름 「{tech}」 이(가) 처음 나올 때 풀이가 없습니다(예: {tech}(쉬운 풀이))")
            seen.add(tech)
            matched = [d for d in decisions if _matches(tech, d.get("이름"))]
            if not any((d.get("까닭") or "").strip() for d in matched):
                out.append(f"작업 단위 「{u}」: 쓰는 기술 「{tech}」 의 까닭이 설계 계획의 결정(상세 계층)에 없습니다(결정 묶음의 「까닭」을 적습니다)")
            out += [f"작업 단위 「{u}」: 쓰는 기술 「{tech}」 은(는) 승인할 것 결정 「{d['이름']}」 인데 「승인할 것」 칸에 보이지 않습니다"
                    for d in matched if d.get("구분") == "승인할 것" and d["이름"] not in (row.get("승인할 것") or "")]
    return out


def unit_report_text(row, tasks, reqs, decisions, deeper):
    """작업 단위 하나를 설명하는 글(REQ-H07-38 · 19 · 20): 기본은 다섯 칸 + 승인할 것, --deeper 는 이어진 요구 · 작업 · 기술의 까닭을 더한다(승인할 것은 늘리지 않는다)."""
    lines = [f"작업 단위 「{row.get('작업 단위')}」 설명"]
    lines += [f"- {c}: {row.get(c)}" for c in UNIT_COLS[1:6]]
    lines.append(f"- 승인할 것: {row.get('승인할 것')}")
    if deeper:
        for rid in dict.fromkeys(r for t in tasks for r in ids_of(t.get("요구"))):
            req = reqs.get(rid) or {}
            lines.append(f"- 자세히 — 이어진 요구 {rid}: {req.get('문장', '')}" + (f" (확인 기준: {req['확인 기준']})" if req.get("확인 기준") else ""))
        for t in tasks:
            lines.append(f"- 자세히 — 이어진 작업 {t.get('작업 ID')}: {t.get('목적')} · 영향 범위 {t.get('영향 범위') or '미정'} · 먼저 끝날 일 {t.get('선행') or '없음'}")
        for tech in tech_names(row.get("쓰는 기술")):
            lines += [f"- 자세히 — 기술 「{tech}」 의 까닭({d['이름']}): {d.get('까닭')}" for d in decisions if _matches(tech, d.get("이름")) and (d.get("까닭") or "").strip()]
        lines.append("승인할 것은 늘지 않았습니다 — 자세히 설명하는 것과 승인을 받는 것은 다릅니다. 승인할 것은 위 「승인할 것」 칸 그대로이고, 설명을 보고 이야기하고 싶은 부분은 그때 이야기합니다.")
    return "\n".join(lines) + "\n"


def load_round(project):
    """구현차례.json → (내용, 오류 글). 파일이 없으면 (None, 안내)."""
    path = os.path.join(project, ROUND_FILE)
    if not os.path.exists(path):
        return None, f"{ROUND_FILE} 이 없습니다(사용자와 정한 구현 차례를 적습니다)"
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:load_round", _err, project)
        return None, f"{ROUND_FILE} 을 읽지 못했습니다(JSON 꼴이 깨졌습니다)"
    return (data, "") if isinstance(data, dict) else (None, f"{ROUND_FILE} 의 맨 바깥이 목록이 아닌 칸 묶음({{...}})이어야 합니다")


def plan_report_text(data, together):
    """계획 전체를 한눈에 보이는 글(REQ-H07-37). together = 「동시에 해도 되는 일」에 보일 글(계산한 값)."""
    rounds = [r for r in data.get("회차") or [] if isinstance(r, dict)]
    sessions = (data.get("들일 시간") or {}).get("세션 수") if isinstance(data.get("들일 시간"), dict) else data.get("들일 시간")
    lines = ["작업 계획 전체를 한눈에 보여 드립니다.",
             f"- 이 순서로 정한 까닭: 먼저 만들 것은 「{data.get('먼저 만들 것')}」입니다. {data.get('순서 까닭')}",
             f"- 동시에 해도 되는 일: {together}",
             f"- 생략 사항 확인: {data.get('생략 사항')}",
             f"- 회차 수: {len(rounds)}",
             "- 회차마다 써 볼 것: " + " / ".join(f"{r.get('회차')}회차 — {r.get('써 볼 것')}" for r in rounds),
             f"- 예산: 세션 {sessions}번 안팎(회차 끝 판정과 거짓 보고 시험의 사용량도 이 예산에 듭니다)"]
    return "\n".join(lines) + "\n"


def missing_units(rows, tasks):
    """설명 줄이 없는 기능 작업 단위 이름 목록(표 파일이 없으면 모두)."""
    have = {(r.get("작업 단위") or "").strip() for r in rows or []}
    return [u for u in feature_units(tasks) if u not in have]


# ---- T3-B076 회차 구조와 배정 기록 ------------------------------------------------------------------------------------------------------------------------------------------
# 구현차례.json(AI 가 사용자와 정한 대로 적음) 칸: 이야기[{이름, 출처}] · 먼저 만들 것 · 순서 까닭 · 회차[{회차, 써 볼 것}] · 들일 시간{세션 수} · 묶는 기준 · 생략 사항 ·
# 말씀 · 배정 말씀 · (선택) 뺀 이야기[{이야기, 회차}]. 요구의 회차 배정은 작업배정.csv 의 회차 · 이야기 칸이 맡는다.
# shortcut: 구현차례.json 의 말씀이 말씀기록에 있는지만 보고(그 말씀이 정말 구현 차례를 정한 말씀인지는 못 봄) 이야기가 대표 상황에서 나왔는지는 출처 글이 구상 요약의 사용 장면이나 사람용 명세에 들어 있는지로만 가림(글이 같다고 뜻이 같은 것은 아님), 고칠 때 = 다른 AI 대조가 이 기록을 읽을 때(3회차 끝 리뷰)


def round_key(value):
    """회차 칸의 글 → 비교 열쇠(「2회차」 · 「2」 모두 「2」, 비면 「」, 「미정」은 그대로)."""
    m = re.search(r"\d+", value or "")
    return m.group(0) if m else (value or "").strip()


def _has_round(value):
    return round_key(value) not in ("", "미정")


def _norm(text):
    return re.sub(r"\s+", " ", text or "").strip()


def story_match(name, cell):
    """작업 장부의 이야기 칸이 구현 차례의 이야기 이름을 가리키는가(글자 포함)."""
    cell = _norm(cell)
    return bool(cell) and (name in cell or cell in name)


SCENE_HEADING = re.compile(r"사용 장면|대표 상황|접하게 될")  # K5 REQ-H07-150: 사람용 명세에서 「사용자가 접하게 될 대표 상황」 을 적는 칸의 제목에 나오는 말


def _scene_sections(text):
    """K5 REQ-H07-150: 마크다운 글에서 제목에 SCENE_HEADING 이 든 칸의 본문만 이어 붙인 글."""
    out, keep = [], False
    for line in text.splitlines():
        head = re.match(r"^#{1,6}\s*(.*)$", line)
        if head:
            keep = bool(SCENE_HEADING.search(head.group(1)))
        elif keep:
            out.append(line)
    return "\n".join(out)


def _source_text(project):
    """이야기의 출처를 찾을 글: 구상요약.md 의 「## 사용 장면」 칸 + 사람용명세.md 의 「사용자가 접하게 될 대표 상황」 칸(제목에 사용 장면 · 대표 상황이 든 칸)만 → (정리한 글, 읽을 파일이 있었는가).
    K5 REQ-H07-150: 사람용 명세 전체를 출처로 받지 않는다 — 대표 상황이 아닌 다른 부분에서 나온 이야기는 출처가 맞지 않는다."""
    parts, found = [], False
    for name in ("구상요약.md", "사람용명세.md"):
        try:
            with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("work_plan:_source_text", _err, project)
            continue  # 못 읽는 문서 하나는 이번 점검에서 뺀다 · found 는 읽은 문서에서만 참이 된다
        found = True
        if name == "구상요약.md":
            m = re.search(r"^##\s*사용 장면[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S)
            text = m.group(1) if m else ""
        else:
            text = _scene_sections(text)
        parts.append(text)
    return _norm(" ".join(parts)), found


def requirements_without_round(tasks, req_ids):
    """회차가 하나도 붙지 않은 요구 번호 목록(그 요구에 이어진 작업의 회차 칸이 모두 비었거나 미정 · 작업이 없는 요구도 포함)."""
    return [rid for rid in req_ids if not any(rid in ids_of(t.get("요구")) and _has_round(t.get("회차")) for t in tasks)]


def skipped_round_count(project):
    """작업 계획 단계를 건너뛰고 개발로 들어갈 때 쓰는 셈(G12a REQ-H07-128): 지금 기계용 명세의 요구 가운데 회차가 붙은 작업이 없는 요구의 수와 전체 요구 수 → (없는 수, 전체). 기계용 명세를 못 읽으면 None.
    작업 장부가 아직 없으면 요구가 모두 회차 없는 것이다. ready 를 지나지 않는 길이라 막지 않고 숫자로 보이기만 한다(건너뛰기는 사용자가 말씀으로 정한 일)."""
    try:
        with open(os.path.join(project, "기계용명세.json"), encoding="utf-8") as f:
            ids = [r.get("id") for r in json.load(f).get("요구", []) if isinstance(r, dict)]
        path = os.path.join(project, "작업장부.csv")
        tasks = ledger_io.read_rows(path) if os.path.exists(path) else []
        import compress_plan
        exempt = compress_plan.all_round_ids(project)
        return len([r for r in requirements_without_round(tasks, ids) if r not in exempt]), len(ids)
    except (OSError, ValueError, AttributeError, TypeError, ImportError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("work_plan:skipped_round_count", _err, project)
        return None  # 세지 못하면 None 을 돌려 숫자를 보이지 않는다 · 이 길은 막지 않고 숫자로 보이기만 한다(함수 설명)


def assignment_started(tasks):
    """작업 배정에 회차가 하나라도 적혔는가(사람용 명세 단계의 round-plan 은 배정을 아직 보지 않는다)."""
    return any(_has_round(t.get("회차")) for t in tasks)


def _last_turn_problems(project, said):
    """K5 REQ-H07-150: 구현 차례는 사람용 명세 논의의 마지막 차례에서 정한다 — 구현 차례를 정한 말씀(구현차례.json 의 「말씀」)보다 뒤에 정한 세부 논제가 있거나 아직 미정인 세부 논제가 있으면 → 문제 글 목록.
    세부논제목록.json 이 없거나 말씀을 말씀기록에서 못 찾으면 견줄 것이 없어 지나간다(말씀이 없는 것은 다른 검사가 알린다).
    shortcut: 논의가 정말 끝났는지는 세부 논제 목록에 적힌 것만 본다(목록에 안 적은 논의는 못 봄), 고칠 때 = 논의 주제 표 전체와 대조하는 길이 생길 때"""
    import spoken_log
    import topic_list
    heard = spoken_log.find_labeled_whole(project, said) if said else []
    topics, err = topic_list.load(project)
    if not heard or err:
        return []
    at = max(r["n"] for r in heard)
    later = [f"{name} / {item.get('논제')}(말씀 {item.get('말씀')})" for name, topic in topics.items() for item in topic["줄"] if isinstance(item.get("말씀"), int) and item["말씀"] > at]
    still_open = [f"{name} / {item.get('논제')}" for name, topic in topics.items() for item in topic["줄"] if item.get("상태") == "미정"]
    out = []
    if later:
        out.append(f"구현 차례는 사람용 명세 논의의 마지막 차례에서 정합니다 — 「말씀」 칸의 말씀(말씀 {at})보다 뒤에 정한 논의 항목이 있습니다: {' · '.join(later[:3])}. 논의가 모두 끝난 뒤 구현 차례를 사용자와 다시 정하고 그 말씀을 「말씀」 칸에 적습니다")
    if still_open:
        out.append(f"구현 차례는 사람용 명세 논의의 마지막 차례에서 정합니다 — 아직 정하지 않은(미정) 논의 항목이 남아 있습니다: {' · '.join(still_open[:3])}. 남은 논의를 마친 뒤 구현 차례를 정합니다")
    return out


def round_file_lines(project, data):
    """구현차례.json 한 파일의 문제 글 목록(REQ-H07-127 · 150)."""
    out, names = [], []
    stories = data.get("이야기")
    if not isinstance(stories, list) or not stories:
        out.append("「이야기」(사용자 이야기 목록)가 없거나 비었습니다")
    else:
        source, have = _source_text(project)
        for i, s in enumerate(stories, 1):
            name = str(s.get("이름") or "").strip() if isinstance(s, dict) else ""
            if not name:
                out.append(f"「이야기」 {i}번에 「이름」이 없습니다")
                continue
            names.append(name)
            origin = _norm(str(s.get("출처") or ""))
            if not origin:
                out.append(f"이야기 「{name}」 의 「출처」(대표 상황에서 출발한 글)가 없습니다")
            elif not have:
                out.append(f"이야기 「{name}」 의 출처를 찾을 구상요약.md 도 사람용명세.md 도 없습니다")
            elif origin not in source:
                out.append(f"이야기 「{name}」 의 출처 「{origin[:30]}」 이(가) 구상 요약의 사용 장면이나 사람용 명세의 「사용자가 접하게 될 대표 상황」 칸에 없습니다(사용자가 접하게 될 대표 상황에서 출발한 이야기만 적습니다 · 사람용 명세의 다른 부분에서 가져온 글은 받지 않습니다)")
        if len(set(names)) != len(names):
            out.append("「이야기」 이름이 겹칩니다")
    first = str(data.get("먼저 만들 것") or "").strip()
    if not first:
        out.append("「먼저 만들 것」(무엇부터 만들지)이 없습니다")
    elif names and first not in names:
        out.append(f"「먼저 만들 것」 「{first}」 이(가) 이야기 목록에 없습니다")
    if not str(data.get("순서 까닭") or "").strip():
        out.append("「순서 까닭」(이 순서로 정한 까닭)이 없습니다")
    rounds = data.get("회차")
    keys = []
    if not isinstance(rounds, list) or not rounds:
        out.append("「회차」(회차마다 써 볼 것)가 없거나 비었습니다")
    else:
        for i, r in enumerate(rounds, 1):
            key = round_key(str(r.get("회차") or "")) if isinstance(r, dict) else ""
            if not _has_round(key):
                out.append(f"「회차」 {i}번의 회차 번호가 없습니다")
                continue
            keys.append(key)
            if not str(r.get("써 볼 것") or "").strip():
                out.append(f"{key}회차의 「써 볼 것」이 비었습니다(회차마다 사용자가 써 볼 것을 정합니다)")
        if len(set(keys)) != len(keys):
            out.append("「회차」 번호가 겹칩니다")
    time = data.get("들일 시간")
    sessions = time.get("세션 수") if isinstance(time, dict) else time
    if not (isinstance(sessions, int) and not isinstance(sessions, bool) and sessions >= 1):
        out.append("「들일 시간」(세션 수 · 예: 세션 수 3)이 없거나 숫자가 아닙니다")
    for cell in ("묶는 기준", "생략 사항"):
        if not str(data.get(cell) or "").strip():
            out.append(f"「{cell}」이 없거나 비었습니다" + ("(요구를 작업으로 묶는 기준을 사용자와 정합니다)" if cell == "묶는 기준" else "(미루거나 안 하기로 한 것이 없으면 「없음」)"))
    log_there = os.path.exists(os.path.join(project, "말씀기록.jsonl"))
    for cell, what in (("말씀", "구현 차례를 정한"), ("배정 말씀", "요구를 회차에 넣기로 정한")):
        said = str(data.get(cell) or "").strip()
        if not said:  # 멈춤 기준(2026-11-26): 말씀이 없으면 AI 가 정한 차례다 — 막지 않고, 보고에 「AI 가 정한 것」 으로 드러낸다(round-plan 이 알림)
            continue
        if log_there:
            import spoken_log
            if not spoken_log.find_labeled_whole(project, said):  # 회차 끝 리뷰 1 중-9: 구현 차례를 정한 말씀도 통째로 맞아야 한다(조각은 어느 말씀에나 들어 있다)
                out.append(f"「{cell}」 의 글이 말씀기록.jsonl 에 통째로 없습니다(받은 말씀을 한 글자도 빼지 말고 그대로 적습니다 · 지어 적지 않습니다)")
    if log_there:
        out += _last_turn_problems(project, str(data.get("말씀") or "").strip())
    for item in data.get("뺀 이야기") or []:
        if not isinstance(item, dict) or str(item.get("이야기") or "").strip() not in names or round_key(str(item.get("회차") or "")) not in keys:
            out.append(f"「뺀 이야기」 줄 {item} 의 이야기가 이야기 목록에 없거나 회차가 구현 차례의 회차에 없습니다")
    return out


def _verify_passed(project):
    """검증계획.csv 에서 결과가 「통과」로 시작하는 요구 번호 집합."""
    path = os.path.join(project, "검증계획.csv")
    if not os.path.exists(path):
        return set()
    rows = ledger_io.read_rows(path)
    return {r.get("요구 번호") for r in rows if (r.get("결과") or "").startswith("통과")}


def _trials(project):
    """사용자써봄.jsonl 에서 말씀기록의 실제 말씀에서 나온 줄의 작업 단위 집합과 그런 줄이 있었는지."""
    path = os.path.join(project, "사용자써봄.jsonl")
    units, any_row = set(), False
    if not os.path.exists(path):
        return units, any_row
    import spoken_log
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
            except ValueError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("work_plan:_trials", _err, project)
                continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
            if isinstance(row, dict) and spoken_log.is_heard(project, str(row.get("기록") or "")):
                any_row = True
                if row.get("작업 단위"):
                    units.add(str(row["작업 단위"]).strip())
    return units, any_row


def _named_unit(task):
    unit = (task.get("작업 단위") or "").strip()
    return bool(unit) and unit != "미정"


def round_ledger_lines(project, data, tasks):
    """구현 차례와 작업의 회차 · 이야기 칸을 맞춰 본 문제 글 목록(REQ-H07-125 · 126 · 129 · 130). tasks = 작업배정.csv 또는 작업장부.csv 의 줄."""
    out = []
    names = [str(s.get("이름")).strip() for s in data.get("이야기") or [] if isinstance(s, dict) and s.get("이름")]
    keys = [round_key(str(r.get("회차"))) for r in data.get("회차") or [] if isinstance(r, dict) and _has_round(str(r.get("회차") or ""))]
    done = {str(i.get("이야기")).strip(): round_key(str(i.get("회차"))) for i in data.get("뺀 이야기") or [] if isinstance(i, dict) and i.get("이야기")}
    unknown = sorted({round_key(t.get("회차")) for t in tasks if _has_round(t.get("회차"))} - set(keys))
    out += [f"작업 배정의 {k}회차는 구현 차례에 없는 회차입니다(구현 차례의 「회차」에 쓰거나 작업의 회차를 고칩니다)" for k in unknown]
    for key in keys:
        for name in names:
            earlier = name in done and done[name].isdigit() and key.isdigit() and int(done[name]) < int(key)
            if not earlier and not any(story_match(name, t.get("이야기")) and round_key(t.get("회차")) == key for t in tasks):
                out.append(f"{key}회차에 이야기 「{name}」 의 작업이 없습니다(회차마다 아직 남은 모든 이야기의 요소를 함께 더합니다 · 1회차는 모든 이야기를 잇는 가장 간단한 구조입니다)")
    passed, (trial_units, any_trial) = _verify_passed(project), _trials(project)
    for name, key in done.items():
        mine = [t for t in tasks if story_match(name, t.get("이야기"))]
        out += [f"구현에서 뺀 이야기 「{name}」({key}회차에 채움)의 작업 {t.get('작업 ID')} 이(가) 뒤 회차({round_key(t.get('회차'))}회차)에 남아 있습니다"
                for t in mine if key.isdigit() and round_key(t.get("회차")).isdigit() and int(round_key(t.get("회차"))) > int(key) and (t.get("진행 상태") or "할 일") != "끝"]
        reqs = sorted({r for t in mine for r in ids_of(t.get("요구"))})
        lacking = [r for r in reqs if r not in passed]
        if not reqs or lacking:
            out.append(f"구현에서 뺀 이야기 「{name}」: 체크리스트 줄이 모두 통과한 기록이 없습니다(검증 계획에서 통과가 아닌 요구: {' · '.join(lacking) or '이어진 요구 없음'})")
        units = sorted({(t.get("작업 단위") or "").strip() for t in mine if _named_unit(t)})
        missing = [u for u in units if u not in trial_units]
        if (units and missing) or (not units and not any_trial):
            out.append(f"구현에서 뺀 이야기 「{name}」: 사용자가 써 보고 확인한 기록(써 본 기록)이 없습니다" + (f"(작업 단위 {' · '.join(missing)})" if missing else ""))
    return out


def round_lines(project, tasks):
    """구현 차례 전체 문제 글 목록(checklist · ready · round-plan 이 같은 글을 쓴다). 파일이 없으면 그 안내 한 줄."""
    data, err = load_round(project)
    if data is None:
        return [err]
    return round_file_lines(project, data) + round_ledger_lines(project, data, tasks)


def round_summary(data):
    time = data.get("들일 시간")
    sessions = time.get("세션 수") if isinstance(time, dict) else time
    return f"이야기 {len(data.get('이야기') or [])} · 회차 {len(data.get('회차') or [])} · 세션 {sessions} · 뺀 이야기 {len(data.get('뺀 이야기') or [])}"


# ---- 4회차 F2b T4-B006 충돌에 기대는 작업 --------------------------------------------------------------------------------------------------------------------------------

def dependent_tasks(tasks, reqs):
    """풀리지 않은 부딪힘이 걸린 요구(reqs)에 기대는 작업 ID 목록: 그 요구가 든 작업과, 그 작업이 끝나야 하는 선행으로 거꾸로 이어진 작업(그 결정에 기대는 진행 · REQ-H01-19)."""
    hit = {t.get("작업 ID") for t in tasks if set(ids_of(t.get("요구"))) & set(reqs)}
    grew = True
    while grew:
        grew = False
        for t in tasks:
            if t.get("작업 ID") not in hit and set(ids_of(t.get("선행"))) & hit:
                hit.add(t.get("작업 ID"))
                grew = True
    return [t.get("작업 ID") for t in tasks if t.get("작업 ID") in hit]
