"""T1-B040 REQ-H05-01 · 04 · T1-B042 REQ-H05-08 · 46 · T1-B047 REQ-H05-15 · 20 · T1-B051 REQ-H07-22 · 35 · T1-B053 REQ-H07-32 · T1-B087 REQ-H08-16 · 24
사람용 명세 → 원문 단위 → 기계용 명세 검사 → 설계 계획 승인 → 체크리스트(작업 장부) → 검증 계획.

쓰는 법: python core/spec_pipeline.py <split|check|trace REQ-n|approve <기계용명세|설계계획|작업계획> --record <말씀>|checklist|verify-plan|ready> --project <폴더>
파일 = 프로젝트 폴더 안의 사람용명세.md · 원문단위.json · 기계용명세.json · 설계계획.md · 승인.json · 작업배정.csv · 작업장부.csv · 검증계획.csv · 원문추적표.csv · 변환검증보고서.md
판 = 그 파일 바이트의 sha256 앞 12자. 시험 = core/test_spec_pipeline.py.
2회차 D8(T2-B047 · 050 · 051 · 052 · 053 · 056 · 071 · 087 · 시험 = core/test_round2_d8.py):
- 작업계획 승인: 작업장부.csv 에서 「진행 상태」 칸을 뺀 구조의 지문(plan_version)이 판 — 진행 상태가 바뀌어도 승인이 깨지지 않는다. 말씀기록.jsonl 이 있으면 --record 가 그 기록의 말씀에 들어 있어야 한다.
- 승인할 때마다 승인기록.jsonl 에 한 줄 덧붙임(승인.json 은 최신만) · 설계계획 승인 때 승인본/설계계획_<판>.md 로 복사해 남김.
- ready(개발 준비 관문): 세 승인이 지금 판인지 보고 · 넷(작업 없는 요구 · 요구와 이어지지 않은 작업 · 순환 · 중복)과 검증 계획 없는 요구를 세고 · 덮음 표 · 순서 · 동시에 해도 됨을 보이고 · 모두 0 이면 개발준비.json 을 쓴다(progress.py task 가 읽음).
- checklist 가 체크리스트.csv(요구 한 줄) 도 만들고 · verify-plan 의 줄마다 「확인 주체」와 「나눈 까닭」을 적는다.
2회차 D18(T2-B040 ~ 087 묶음 · 시험 = adapters/claude-code/test_round2_d18.py):
- approve 작업계획 이 승인본/작업계획_<판>.csv 를 남기고 · plan-diff 가 승인본과 지금 장부를 견주어 바뀐 곳만(바뀐 작업 · 더한 작업 · 지운 작업 · 잃은 요구) 보이고 · ready 는 잃은 요구 · 단계 없는 작업이 있으면 거절한다(미정 칸 수는 알림만).
- design-check · approve 설계계획 이 설계 결정 묶음(「### 결정: 이름」)의 칸을 점검한다(승인은 거절하지 않음) · verify-plan-edit 이 확인 주체를 고친 표시 · 옛 값 · 까닭(원래 있던 확인을 뺄 때)을 남긴다.
- 작업배정.csv 의 선택 칸 회차 · 작업 단위 · 이야기 · 강제 정도를 작업장부.csv · 체크리스트.csv 로 옮긴다(비면 「미정」).
"""
import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

import small_amend  # noqa: E402
import approval_carry  # noqa: E402
import compress_plan  # noqa: E402
import idea_hold  # noqa: E402
import idea_scope  # noqa: E402
import ledger_io  # noqa: E402
import relock  # noqa: E402
import spec_confirm  # noqa: E402
import spec_report  # noqa: E402
import spec_review  # noqa: E402
import spoken_log  # noqa: E402
import stage_guard  # noqa: E402
import tech_decision  # noqa: E402
import word_match  # noqa: E402
import work_plan  # noqa: E402
from idea_check import check_spec, like_only_reason  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

USAGE = ("쓰는 법:\n"
         "  python spec_pipeline.py split --project <폴더>\n"
         "  python spec_pipeline.py check --project <폴더>\n"
         "  python spec_pipeline.py trace <요구 번호> --project <폴더>\n"
         "  python spec_pipeline.py approve <기계용명세|설계계획|작업계획> --record <말씀> --project <폴더>\n"
         "  python spec_pipeline.py checklist --project <폴더>\n"
         "  python spec_pipeline.py verify-plan --project <폴더>\n"
         "  python spec_pipeline.py verify-plan-edit <요구 번호> --subject <AI 시험|사람 체험> [--why <까닭>] --project <폴더>\n"
         "  python spec_pipeline.py ready --project <폴더>\n"
         "  python spec_pipeline.py plan-diff --project <폴더>\n"
         "  python spec_pipeline.py unit-report <작업 단위> [--deeper] --project <폴더>\n"
         "  python spec_pipeline.py plan-report --project <폴더>\n"
         "  python spec_pipeline.py round-plan --project <폴더>\n"
         "  python spec_pipeline.py design-check --project <폴더>\n"
         "  python spec_pipeline.py cross-check <1차|2차> [--changed] --project <폴더>\n"
         "  python spec_pipeline.py amend --file <사람용명세.md|기계용명세.json|설계계획.md> --old <고칠 줄 원문> --new <새 글> --record <말씀> --project <폴더>\n"
         "  python spec_pipeline.py carry <설계계획|작업계획> --project <폴더>\n"
         "  python spec_pipeline.py pick <원문 줄 번호 U-n 또는 요구 번호> --record <말씀> --project <폴더>\n"
         "  python spec_pipeline.py tech-decide --name <결정> --area <없음|영향 영역들> --why <까닭> [--value <값>] --project <폴더>\n"
         "  python spec_pipeline.py tech-approve <결정> --record <말씀> --project <폴더>\n"
         "  python spec_pipeline.py compress <init|check> --project <폴더>\n"
         "  python spec_pipeline.py budget --project <폴더>\n"
         "  python spec_pipeline.py defer <요구 번호> --kind <이번에 꼭|나중|이번엔 안 함> --record <말씀> --project <폴더>\n"
         "  python spec_pipeline.py conflict add --req <요구 번호> --note <내용> [--kind <사람용 명세|이미 정한 결정|기술끼리>] [--now <지금 정해진 것> --propose <바꾸자는 것> --why <까닭> --change <달라지는 점>] --project <폴더>\n"
         "  python spec_pipeline.py conflict list --project <폴더>\n"
         "  python spec_pipeline.py conflict resolve <C-n> --record <말씀> --project <폴더>")
TARGETS = {"기계용명세": "기계용명세.json", "설계계획": "설계계획.md"}
PLAN_TARGET = "작업계획"  # 승인 대상이지만 checklist · verify-plan 의 승인 검사(TARGETS)에는 들지 않는다 — 작업장부.csv 가 checklist 의 산출이라서
LEDGER_FILE = "작업장부.csv"
SELF_TARGETS = ("기계용명세", "설계계획", PLAN_TARGET)  # 사용자 말씀 없이 AI 의 점검 통과로 승인 기록을 남기는 문서(열쇠 바꾸기 · 제작 기록 8절 · 한 번에 하나씩 넓힌다)
SELF_RECORD = "AI 점검 통과(사용자 말씀 없이 내용 점검을 모두 통과해 AI 가 남긴 승인 기록)"
APPROVAL_LOG = "승인기록.jsonl"
READY_FILE = "개발준비.json"
KEPT_DIR = "승인본"
CONFLICT_FILE = "부딪힘.json"
STATES = ("확정", "검토 중", "미결정·보류", "제외", "확인 필요")
REQ_COLS = {"id": "요구 번호", "문장": "문장", "원문": "원문", "상태": "상태"}
CHECKS = ("미분류", "출처 누락", "중복", "필수 칸 누락", "허용되지 않은 상태", "판 불일치", "요구 새 칸", "의무", "분류 안 함 까닭", "뜻 분류", "승인 안 된 목표치", "설계 내용", "한 줄 한 뜻")
# 2회차 D7(T2-B040 · B041 · B042 · B045): 요구마다 새 칸 · 의무 목록 · 분류 안 함 까닭(REQ-H05-03 · 25 ~ 28 · 30 ~ 33 · 35 ~ 39)
# shortcut: 한 줄에 행동이 둘인지를 이음 낱말 꼴(문장 끝 · 그리고 · 세미콜론 · 쉼표 뒤 또한 · -고 · -며 · 및 · -거나 · … 뒤 · …기와 …기를)로만 가른다(「최고 점수」 처럼 고로 끝나는 낱말도 걸리고, 이음 낱말 없이 합친 행동은 놓침 · 쉼표 없는 「또한」 은 옛 시험 문장 CrossB044 과 겹쳐 뺌), 고칠 때 = 뜻으로 가려야 하는 꼴이 실측되면 작은 AI 판정(spec_judge)에 맡긴다
ONE_LINE_SPLIT = re.compile(r"[.!?。]\s+(?=\S)|;\s*|\s그리고\s|[,，]\s*또한\s|(?<=[가-힣]고)[,，]?\s+(?=\S)|\s및\s|(?<=[가-힣])거나\s+"
                            r"|(?<=[가-힣])(?:며|면서)[,，]?\s+|\s뒤[,，]?\s+|(?<=기)(?:와|과)\s+(?=\S+(?:\s\S+)?기(?:를|을|가|도)\s)")  # 2026-11-23 두 번째 판정: 「…올리고, 학생은」 · 「…올리며 …」 · 「…올린 뒤 …」 · 「올리기와 댓글 달기를」
NEW_COLS = ("누가", "무엇을", "조건", "확인 방법", "판단이 남는 것", "확인 기준", "기준 출처")
METHODS = ("기계", "AI 시험", "사람 확인")
SOURCES = ("승인된 확인 기준", "결정 문장에서 직접")
EXTRA_COLS = ["회차", "작업 단위", "이야기", "강제 정도"]  # 2회차 D18(REQ-H07-134 · 138): 작업배정.csv 의 선택 칸 · 비면 「미정」
FORCE_LEVELS = ("꼭 강제", "강제할 만함", "기계로 못 함", "미정")
LEDGER_COLS = ["작업 ID", "요구", "목적", "단계", "선행", "진행 상태", "영향 범위", *EXTRA_COLS]
STRUCT_COLS = [c for c in LEDGER_COLS if c != "진행 상태"]  # 작업 계획 승인의 구조 칸(진행 상태가 바뀌어도 승인은 안 깨진다)
VERIFY_COLS = ["요구 번호", "요구 문장", "확인 대상", "확인 방법", "결과", "확인 주체", "나눈 까닭", "써 보는 방법", "고친 표시", "옛 값", "고친 까닭", "산출물", "강제 정도", "확인하는 때", "고치는 방식", "강제 수준"]
OUTPUT_COL, LEVEL_COL = "산출물", "강제 정도"  # G10b TG10-03 · 04: 산출물 = 무엇이 있으면 됐다고 보는지(시험의 이름이나 사람이 볼 것 · 정할 수 없으면 확인하는 때) · 강제 정도 = 요구마다(작업 줄의 값은 요구가 여럿이면 합친 글)
BLANK_OUTPUTS = ("미정", "없음", "해당 없음", "-", "?", "tbd", "TBD")  # 산출물 칸에 적어도 빈칸과 같은 자리표시
BLANK_WORDS = frozenset(re.sub(r"\W+", "", w.casefold()) for w in (*BLANK_OUTPUTS, "나중에 정함", "추후 정함", "추후 결정", "해당 사항 없음", "N/A", "todo", "none", "공란"))  # G10e 중-2: 띄어쓰기 · 문장 부호 · 대소문자를 뗀 꼴
BLANK_ENDINGS = ("입니다", "이에요", "예요", "이다", "임")  # 「미정입니다」 「미정임」 처럼 자리표시 뒤에 붙는 끝말


def is_blank_output(text):
    """G10e 중-2 REQ-H07-264: 산출물 글이 빈칸이거나 자리표시인가 — 글자가 똑같을 때만이 아니라 앞뒤 공백 · 문장 부호 · 대소문자 · 띄어쓰기 · 끝말(입니다 등)을 뗀 뒤에도 본다.
    shortcut: 목록에 든 낱말과 같은 글만 거른다 — 자리표시 낱말로 시작하는 긴 글이나 처음 보는 자리표시(「차차 정해요」 같은)는 못 거르고 글이 맞는지(뜻)는 사람 판단으로 남음, 고칠 때 = 이런 말이 실제로 지나간 일이 나올 때."""
    import unicodedata
    folded = re.sub(r"\W+", "", unicodedata.normalize("NFKC", text or "").casefold())
    if not folded or folded in BLANK_WORDS:
        return True
    return any(folded.endswith(e) and folded[:-len(e)] in BLANK_WORDS for e in BLANK_ENDINGS)
SUBJECTS = ("AI 시험", "사람 체험")
COVERS = {"AI 시험": ("기계", "AI 시험"), "사람 체험": ("사람 확인",)}  # 확인 주체가 맡는 확인 방법(요구의 「확인 방법」 낱말)
CHECKLIST_COLS = ["요구 번호", "요구 문장", "원문 문장", "작업", *EXTRA_COLS]
TRACE_COLS = ["요구 번호", "원문 단위", "줄", "글"]


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(f"잘못 불렀습니다: {message}\n{USAGE}\n")
        sys.exit(2)


class Stop(Exception):
    def __init__(self, why, how):
        super().__init__(why)
        self.why = why
        self.how = how


def refuse(why, how):
    sys.stderr.write(f"하지 않았습니다: {why}\n할 일: {how}\n")
    return 1


def sha12(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def path_in(a, name):
    return os.path.join(a.project, name)


def need(a, name, how):
    p = path_in(a, name)
    if not os.path.exists(p):
        raise Stop(f"{name} 이 없습니다", how)
    return p


def load(a, name, how):
    p = need(a, name, how)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except ValueError:
        raise Stop(f"{name} 을 읽지 못했습니다(JSON 꼴이 깨졌습니다)", "파일을 고친 뒤 다시 부르십시오")


def write_json(p, obj):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_text(p, text):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def load_spec(a):
    return load(a, "기계용명세.json", "기계용명세.json 을 만든 뒤 다시 부르십시오")


def read_conflicts(project):
    p = os.path.join(project, CONFLICT_FILE)
    if not os.path.exists(p):
        return []
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)["부딪힘"]
    except ValueError:
        raise Stop(f"{CONFLICT_FILE} 을 읽지 못했습니다(JSON 꼴이 깨졌습니다)", "파일을 고친 뒤 다시 부르십시오")


def open_conflict_reqs(project):
    """완료 판단 쪽이 쓰는 겉면: 풀리지 않은 부딪힘의 요구 번호 집합(파일이 없으면 빈 집합)."""
    return {c["요구"] for c in read_conflicts(project) if c.get("풂") is None}


def check_no_conflict(a):
    """checklist · verify-plan 공통: 풀리지 않은 부딪힘이 하나라도 있으면 멈춘다."""
    open_ = [c for c in read_conflicts(a.project) if c.get("풂") is None]
    if open_:
        raise Stop("풀리지 않은 부딪힘이 있어 멈춥니다: " + " · ".join(f"{c['id']}({c['요구']}) {c['내용']}" for c in open_),
                   "사용자께 여쭈어 conflict resolve 로 푼 뒤 다시 부르십시오")


# shortcut: 원문 단위가 줄 하나(문단을 묶지 않음 · 줄 안의 할 일은 「의무」 목록이 나눠 받음), 고칠 때 = 문단 단위가 필요해질 때(3회차 이후)
def cmd_split(a):
    src = need(a, "사람용명세.md", "사람이 쓴 명세 「사람용명세.md」를 프로젝트 폴더에 두십시오")
    with open(src, encoding="utf-8") as f:
        text = f.read()
    _, problems = check_spec(text, a.project)  # 빠진 칸의 허락 줄이 가리키는 말씀은 프로젝트 폴더의 말씀기록.jsonl 에서 찾는다
    if problems:
        for p in problems:
            sys.stderr.write(f"문제: {p}\n")
        return refuse(f"사람용명세.md 의 꼴이 지시서와 달라 원문단위.json 을 만들지 않았습니다(문제 {len(problems)}개)",
                      "위 문제를 고친 뒤 split 을 다시 부르십시오(기능 제목은 `### 기능: 이름 〔상태〕` 꼴)")
    lines = text.splitlines()
    units = []
    for no, line in enumerate(lines, 1):
        if line.strip():
            units.append({"id": f"U-{len(units) + 1:03d}", "줄": no, "글": line.rstrip()})
    doc = {"판": sha12(src), "단위": units}
    write_json(path_in(a, "원문단위.json"), doc)
    print(f"원문 단위 {len(units)}개를 원문단위.json 에 적었습니다(판 {doc['판']}).")
    return 0


def find_problems(units, spec, doc_ver, cur_ver, require_class=False, project=None):
    """변환 검사의 본체(파일 입출력 없음): 원문 단위 목록 · 기계용 명세 dict → {검사 항목: [문제 글]}.
    check 가 실제 자료에 쓰기 전에 selftest_checker 가 같은 함수에 일부러 망가뜨린 입력을 넣어 본다(REQ-H05-39)."""
    unit_map = {u["id"]: u for u in units}
    reqs = spec.get("요구", [])
    problems = {item: [] for item in CHECKS}

    if spec.get("원문판") != doc_ver:
        problems["판 불일치"].append(f"기계용명세의 원문판 {spec.get('원문판')} 이 원문단위.json 의 판 {doc_ver} 과 다릅니다")
    if doc_ver != cur_ver:
        problems["판 불일치"].append(f"원문단위.json 의 판 {doc_ver} 이 지금 사람용명세.md({cur_ver})와 다릅니다 · split 을 다시 실행하십시오")

    covered, counts = set(), {}
    for r in reqs:
        rid = r.get("id")
        counts[rid] = counts.get(rid, 0) + 1
        for key, label in REQ_COLS.items():
            if key not in r:
                problems["필수 칸 누락"].append(f"{rid} 에 「{label}」 칸이 없습니다")
        for col in NEW_COLS:  # 값이 비었거나(빈 글 · 빈 목록) 칸이 없으면 그 칸 이름을 알린다
            value = r.get(col)
            if col == "확인 방법":
                if not isinstance(value, list) or not value:
                    problems["요구 새 칸"].append(f"{rid} 의 「{col}」 칸이 없거나 비었습니다(기계 · AI 시험 · 사람 확인 가운데 하나 이상을 목록으로)")
                else:
                    for m in value:
                        if m not in METHODS:
                            problems["요구 새 칸"].append(f"{rid} 의 「{col}」 값 「{m}」 는 허용되지 않습니다(기계 · AI 시험 · 사람 확인만)")
            elif not isinstance(value, str) or not value.strip():
                problems["요구 새 칸"].append(f"{rid} 의 「{col}」 칸이 없거나 비었습니다(해당이 없으면 「없음」이라고 적습니다)")
            elif col == "기준 출처" and value not in SOURCES:
                problems["요구 새 칸"].append(f"{rid} 의 「{col}」 값 「{value}」 는 허용되지 않습니다(승인된 확인 기준 · 결정 문장에서 직접만)")
        parts = [p for p in ONE_LINE_SPLIT.split(str(r.get("문장") or "")) if p.strip(" .")]
        if len(parts) >= 2:  # REQ-H05-05: 따로 판정할 행동 둘이 한 요구에 합쳐짐(가르는 꼴은 ONE_LINE_SPLIT 위 설명)
            problems["한 줄 한 뜻"].append(f"{rid} 의 문장 「{str(r.get('문장'))[:40]}」 에 따로 판정해야 하는 행동이 둘 이상 들어 있습니다 — 요구를 행동마다 하나씩 나눕니다")
        if r.get("상태") not in STATES:
            problems["허용되지 않은 상태"].append(f"{rid} 의 상태 「{r.get('상태')}」 는 허용되지 않습니다")
        srcs = r.get("원문") or []
        if not srcs:
            problems["출처 누락"].append(f"{rid} 에 원문 단위가 없습니다")
        for uid in srcs:
            if uid in unit_map:
                covered.add(uid)
            else:
                problems["출처 누락"].append(f"{rid} 가 가리키는 {uid} 가 원문단위.json 에 없습니다")
    for rid, n in counts.items():
        if n > 1:
            problems["중복"].append(f"요구 번호 {rid} 가 {n}번 나옵니다")
    for c in spec.get("분류 안 함", []):
        uid = c.get("원문")
        if uid in unit_map:
            covered.add(uid)
        else:
            problems["출처 누락"].append(f"분류 안 함의 {uid} 가 원문단위.json 에 없습니다")
        if not isinstance(c.get("까닭"), str) or not c["까닭"].strip():
            problems["분류 안 함 까닭"].append(f"분류 안 함의 {uid} 에 「까닭」이 없거나 비었습니다")
    for u in units:
        if u["id"] not in covered:
            problems["미분류"].append(f"{u['id']}(줄 {u['줄']}) 「{u['글']}」 이 어느 요구에도, 분류 안 함에도 없습니다")

    # 의무 목록(REQ-H05-25 · 26 · 28 · 35): 요구를 품은 원문 단위마다 의무가 있고, 의무마다 갈 곳(실제 요구)이 있다
    req_ids = {r.get("id") for r in reqs}
    duties = spec.get("의무")
    if not isinstance(duties, list) or not duties:
        problems["의무"].append("맨 위 「의무」 목록이 없거나 비었습니다")
        duties = []
    for d in duties:
        did, uid = d.get("id"), d.get("원문")
        if uid not in unit_map:
            problems["의무"].append(f"의무 {did} 의 「원문」 {uid} 가 원문단위.json 에 없습니다")
        targets = d.get("요구")
        same = d.get("같은 뜻")
        if targets is not None and (not isinstance(targets, list) or not targets):
            problems["의무"].append(f"의무 {did} 의 「요구」가 비었습니다(갈 곳 없는 의무)")
        elif targets is None and same is None:
            problems["의무"].append(f"의무 {did} 에 「요구」도 「같은 뜻」도 없습니다(갈 곳 없는 의무)")
        for rid in (targets if isinstance(targets, list) else []) + ([same] if same is not None else []):
            if rid not in req_ids:
                problems["의무"].append(f"의무 {did} 가 가리키는 요구 {rid} 가 기계용명세.json 에 없습니다")
    for uid in sorted({u for r in reqs for u in (r.get("원문") or []) if u in unit_map}):
        if not any(d.get("원문") == uid for d in duties):
            problems["의무"].append(f"요구를 품은 원문 단위 {uid} 에 의무가 하나도 없습니다")
    for r in reqs:
        for uid in r.get("원문") or []:
            if uid in unit_map and not any(d.get("원문") == uid and r.get("id") in (d.get("요구") or []) for d in duties):
                problems["의무"].append(f"요구 {r.get('id')} 의 원문 {uid} 에 그 요구를 「요구」로 가진 의무가 없습니다")
    problems["뜻 분류"] += spec_review.class_problems(units, spec, require_class)  # 3회차 E2 T3-B043 REQ-H05-09 · 10
    if require_class or spec_review.CLASS_KEY in spec:  # 3회차 E2 T3-B039 REQ-H04-20: 뜻 분류를 쓰는 명세에서만(좁힌 조건 · limits.md)
        problems["승인 안 된 목표치"] += spec_review.target_problems(units, spec)
        if project:  # G12e REQ-H04-20: 숫자가 아닌 조건 · 목표치는 작은 AI 가 뜻으로 가른다
            problems["승인 안 된 목표치"] += spec_review.target_meaning_problems(project, units, spec)
    problems["설계 내용"] += tech_decision.design_content_problems(spec)  # 3회차 E2 T3-B049 REQ-H05-17
    return problems


def good_sample():
    """검사기 먼저 시험의 바탕: 모든 검사를 통과하는 작은 (원문 단위 목록, 기계용 명세 dict)."""
    units = [{"id": "U-001", "줄": 1, "글": "제목"}, {"id": "U-002", "줄": 2, "글": "교사가 글을 쓴다"}]
    req = {"id": "REQ-1", "문장": "교사는 글을 쓴다", "원문": ["U-002"], "상태": "확정", "누가": "교사", "무엇을": "글을 쓴다", "조건": "없음",
           "확인 방법": ["기계"], "판단이 남는 것": "없음", "확인 기준": "글이 저장된다", "기준 출처": "승인된 확인 기준"}
    spec = {"원문판": "v", "요구": [req], "의무": [{"id": "O-1", "원문": "U-002", "글": "교사가 글을 쓴다", "요구": ["REQ-1"]}],
            "분류 안 함": [{"원문": "U-001", "까닭": "제목"}],
            "뜻 분류": [{"원문": "U-001", "분류": "배경", "근거": "제목 줄"}, {"원문": "U-002", "분류": "구현 요구", "근거": "교사가 할 일을 말하는 줄"}]}
    return units, spec


def _drop(spec, col):
    del spec["요구"][0][col]


# 검사기 먼저 시험의 망가뜨리는 법: (이름, 걸려야 할 검사 항목, 바탕을 망가뜨리는 함수)
def broken_cases():
    return [
        ("미분류 원문", "미분류", lambda u, s: u.append({"id": "U-003", "줄": 3, "글": "남은 줄"})),
        ("없는 원문을 가리키는 요구", "출처 누락", lambda u, s: s["요구"][0].update({"원문": ["U-002", "U-999"]})),
        ("번호가 두 번 나온 요구", "중복", lambda u, s: s["요구"].append(dict(s["요구"][0]))),
        ("새 칸이 빠진 요구", "요구 새 칸", lambda u, s: _drop(s, "확인 기준")),
        ("새 칸이 빈 요구", "요구 새 칸", lambda u, s: s["요구"][0].update({"누가": ""})),
        ("허용 밖 확인 방법", "요구 새 칸", lambda u, s: s["요구"][0].update({"확인 방법": ["눈으로 봄"]})),
        ("허용 밖 기준 출처", "요구 새 칸", lambda u, s: s["요구"][0].update({"기준 출처": "짐작"})),
        ("의무 목록 없음", "의무", lambda u, s: s.pop("의무")),
        ("갈 곳 없는 의무", "의무", lambda u, s: s["의무"][0].update({"요구": []})),
        ("없는 요구로 이은 같은 뜻", "의무", lambda u, s: s["의무"].append({"id": "O-2", "원문": "U-002", "글": "같음", "같은 뜻": "REQ-9"})),
        ("요구의 의무가 없는 원문 줄", "의무", lambda u, s: s["의무"].clear() or s["의무"].append({"id": "O-9", "원문": "U-001", "글": "딴 줄", "요구": ["REQ-1"]})),
        ("까닭 없는 분류 안 함", "분류 안 함 까닭", lambda u, s: s["분류 안 함"][0].update({"까닭": ""})),
        ("분류가 빠진 원문", "뜻 분류", lambda u, s: s["뜻 분류"].pop()),
        ("모르는 분류 이름", "뜻 분류", lambda u, s: s["뜻 분류"][0].update({"분류": "아무거나"})),
        ("근거 없는 분류", "뜻 분류", lambda u, s: s["뜻 분류"][0].update({"근거": ""})),
        ("요구가 이어진 줄을 배경으로 분류", "뜻 분류", lambda u, s: s["뜻 분류"][1].update({"분류": "배경"})),
        ("원문에 없는 수치가 든 확정 요구", "승인 안 된 목표치", lambda u, s: s["요구"][0].update({"문장": "교사는 글을 3초 안에 쓴다"})),
        ("설계 칸이 든 기계용 명세", "설계 내용", lambda u, s: s.update({"설계": {"저장": "파일"}})),
        ("행동 둘을 합친 요구", "한 줄 한 뜻", lambda u, s: s["요구"][0].update({"문장": "교사는 글을 쓴다. 학생은 글을 읽는다"})),
        ("판이 다른 명세", "판 불일치", lambda u, s: s.update({"원문판": "x"})),
        ("필수 칸이 빠진 요구", "필수 칸 누락", lambda u, s: _drop(s, "문장")),
        ("허용 밖 상태", "허용되지 않은 상태", lambda u, s: s["요구"][0].update({"상태": "거의 확정"})),
    ]


def selftest_checker():
    """바탕은 문제 0이고, 망가뜨린 입력마다 해당 검사 항목에 문제가 나오는지 본다. 하나라도 어긋나면 Stop. 시험한 가짓수를 돌려준다."""
    units, spec = good_sample()
    base = find_problems(units, spec, "v", "v")
    if any(base.values()):
        raise Stop("검사기가 망가져 검사를 멈춥니다: 맞는 바탕 자료를 문제로 봅니다", "core/spec_pipeline.py 의 검사 함수를 고친 뒤 다시 부르십시오")
    cases = broken_cases()
    for name, item, breaker in cases:
        units, spec = good_sample()
        breaker(units, spec)
        if not find_problems(units, spec, "v", "v")[item]:
            raise Stop(f"검사기가 망가져 검사를 멈춥니다: 일부러 망가뜨린 입력 「{name}」 에서 「{item}」 문제를 잡지 못했습니다",
                       "core/spec_pipeline.py 의 검사 함수를 고친 뒤 다시 부르십시오")
    return len(cases)


def write_user_report(a, units, spec, bad, ok):
    """3회차 E2 T3-B046 REQ-H05-42 ~ 51: 사용자께 보일 기본 보고(사용자보고.md)를 쓴다 — 검사가 실패해도 쓴다. 전체는 상세 계층(변환검증보고서.md 등)."""
    files = [spec_report.DETAIL]
    if ok:
        files += ["원문추적표.csv"] + ([spec_review.CLASS_TABLE] if spec_review.class_counts(spec) else [])
    files += [name for name, _ in spec_review.KINDS.values() if os.path.exists(path_in(a, name))]
    open_ = [c for c in read_conflicts(a.project) if c.get("풂") is None]
    write_text(path_in(a, spec_report.REPORT), spec_report.render(a.project, units, spec, bad, open_, ok, files))
    print(f"사용자께 보일 기본 보고를 {spec_report.REPORT} 에 썼습니다(확인이 필요한 곳과 고르신 부분만 · 전체는 {spec_report.DETAIL}).")


# shortcut: 형식 검사만(칸이 있는지 · 값 꼴 · 의무 연결). 요구 한 줄이 한 뜻인지 · 같은 뜻 요구 중복 · 의무가 원문 줄 뜻을 빠짐없이 나눴는지는 기계로 못 봄(의미 검증은 사람 · AI), 고칠 때 = AI 의미 검증을 붙일 때(3회차 이후)
def cmd_check(a):
    tested = selftest_checker()  # 실제 자료를 보기 전에 검사기부터 시험한다(REQ-H05-39)
    cur = sha12(need(a, "사람용명세.md", "사람이 쓴 명세 「사람용명세.md」를 프로젝트 폴더에 두십시오"))
    doc = load(a, "원문단위.json", "split 을 먼저 실행하십시오")
    spec = load_spec(a)
    units = doc.get("단위", [])
    unit_map = {u["id"]: u for u in units}
    reqs = spec.get("요구", [])
    problems = find_problems(units, spec, doc.get("판"), cur, spec_review.class_required(a.project), a.project)

    report = ["# 변환 검증 보고서", "", f"- 판: {cur}", f"- 요구 {len(reqs)}개 · 원문 단위 {len(units)}개", "", "## 검사 항목"]
    report += [f"- {item}: " + ("통과" if not problems[item] else f"문제 {len(problems[item])}건") for item in CHECKS]
    bad = [f"- {item}: {msg}" for item in CHECKS for msg in problems[item]]
    approved_before = (load_approvals(a).get("기계용명세") or {}).get("제약")  # 3회차 E2 T3-B039 REQ-H04-05(꼭): 승인 때 제약이던 줄이 사라지면 잡는다
    bad += [f"- 제약 삭제: {m}" for m in spec_review.constraint_problems(a.project, units, spec, approved_before)]
    report += ["", "## 검사 결과", f"- 검사기 먼저 시험: 통과({tested}가지)",
               "- 형식 검사: " + ("통과" if not bad else f"문제 {len(bad)}건"),
               "- 의미 검증: 미완료(요구 한 줄이 한 뜻인지 · 같은 뜻의 요구가 두 번 있지 않은지 · 확인할 수 있게 쓰였는지는 사람 · AI 가 봅니다)"]
    counts = spec_review.class_counts(spec)
    if counts:  # 3회차 E2 T3-B043 REQ-H05-09: 뜻 분류의 결과(분류별 줄 수)를 보고서에도 남긴다
        report += ["- 뜻 분류: " + " · ".join(f"{k} {counts[k]}줄" for k in spec_review.CLASSES if k in counts) + f"(줄마다 분류와 근거 = {spec_review.CLASS_TABLE})"]
    report += ["", "## 문제"]
    open_c = [f"- 부딪힘: {c['id']}({c['요구']}) {c['내용']}" for c in read_conflicts(a.project) if c.get("풂") is None]
    report += (bad + open_c) or ["없음"]
    write_text(path_in(a, "변환검증보고서.md"), "\n".join(report) + "\n")
    for line in open_c:
        print(line)
    if open_c:
        print("풀리지 않은 부딪힘이 있어 checklist · verify-plan 이 멈춥니다(사용자께 여쭈어 conflict resolve 로 푸십시오)")

    if bad:
        for line in bad:
            sys.stderr.write(line + "\n")
        write_user_report(a, units, spec, bad, False)
        return refuse(f"변환 검사에서 문제 {len(bad)}건이 나왔습니다(변환검증보고서.md 에도 적었습니다)",
                      "위 문제를 기계용명세.json 에서 고친 뒤 check 를 다시 부르십시오")

    if counts:  # 줄마다 분류와 근거를 표로 남긴다(REQ-H05-09 · 10)
        with open(path_in(a, spec_review.CLASS_TABLE), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["원문", "줄", "글", "분류", "근거"])
            for r in spec.get(spec_review.CLASS_KEY) or []:
                u = unit_map.get(r.get("원문")) or {}
                w.writerow([r.get("원문"), u.get("줄", ""), u.get("글", ""), r.get("분류"), r.get("근거")])
    with open(path_in(a, "원문추적표.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(TRACE_COLS)
        for r in reqs:
            for uid in r.get("원문") or []:
                w.writerow([r["id"], uid, unit_map[uid]["줄"], unit_map[uid]["글"]])
    write_user_report(a, units, spec, bad, True)
    print(f"변환 검사 통과 · 요구 {len(reqs)}개 · 원문 단위 {len(units)}개 · 원문추적표.csv 와 변환검증보고서.md 를 썼습니다.")
    return 0


def cmd_trace(a):
    spec = load_spec(a)
    unit_map = {u["id"]: u for u in load(a, "원문단위.json", "split 을 먼저 실행하십시오").get("단위", [])}
    rq = next((r for r in spec.get("요구", []) if r.get("id") == a.req), None)
    if rq is None:
        raise Stop(f"요구 번호 {a.req} 가 기계용명세.json 에 없습니다", "기계용명세.json 의 요구 번호를 확인해 다시 부르십시오")
    code = 0
    for uid in rq.get("원문") or []:
        u = unit_map.get(uid)
        if u is None:
            print(f"{uid}: 원문단위.json 에 없는 번호입니다")
            code = 1
        else:
            print(f"줄 {u['줄']}: {u['글']}")
    return code


def load_approvals(a):
    if not os.path.exists(path_in(a, "승인.json")):
        return {}
    return load(a, "승인.json", "")


def read_csv_rows(p):
    """작업장부.csv · 검증계획.csv 의 줄(# 으로 시작하는 머리 줄은 뺌)."""
    return ledger_io.read_rows(p)  # 글자 저장 방식 · 판 줄(#) 거르기는 ledger_io 한 곳에서(엑셀 일반 CSV = cp949 도 읽음)


def split_ids(text):
    """작업장부의 「요구」 · 「선행」 칸(공백 · 쉼표로 나눈 번호들)."""
    return [x for x in re.split(r"[,\s]+", text or "") if x]


def plan_version(path):
    """작업장부.csv 의 구조 지문: 「진행 상태」 칸과 판 머리 줄(#)을 뺀 나머지 칸의 sha256 앞 12자(진행 상태가 바뀌어도 승인이 깨지지 않게).
    회차 · 작업 단위 · 이야기 · 강제 정도 칸은 그 칸이 있는 장부에서만 지문에 든다(칸이 생기기 전에 승인한 옛 장부의 판이 그대로이게)."""
    rows = read_csv_rows(path)
    cols = [c for c in STRUCT_COLS if c not in EXTRA_COLS or any(c in r for r in rows)]
    body = [[work_plan.without_test_folder(r.get(c) or "") if c == "영향 범위" else (r.get(c) or "") for c in cols] for r in rows]  # G6j: 시험 폴더 항목은 범위가 넓어진 것이 아니라 판에 들지 않는다
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def design_problems(text, req_ids):
    """설계계획.md 의 「### 결정: 이름」 묶음마다 「- 관련 요구:」(요구 번호) · 「- 까닭:」 · 「- 구조에 영향: 예|아니오」, 영향이 「예」면 「- 배경:」 · 「- 결과:」를 본다(REQ-H05-18 · 22) → 문제 글 목록.
    req_ids = 기계용 명세의 요구 번호 집합(None 이면 명세에 있는 번호인지는 보지 않음)."""
    blocks, cur = [], None
    for line in text.splitlines():
        head = re.match(r"^###\s*결정\s*[:：]\s*(.*)$", line.strip())
        if head:
            cur = {"이름": head.group(1).strip() or "(이름 없음)", "칸": {}}
            blocks.append(cur)
        elif line.startswith("#"):
            cur = None
        elif cur is not None:
            field = re.match(r"^-\s*([^:：]+?)\s*[:：]\s*(.*)$", line.strip())
            if field:
                cur["칸"].setdefault(field.group(1), field.group(2).strip())
    if not blocks:
        return ["「### 결정: 이름」 묶음이 하나도 없습니다(설계 결정마다 한 묶음씩 적습니다)"]
    out = []
    for b in blocks:
        f, n = b["칸"], b["이름"]
        refs = re.findall(r"REQ-[A-Za-z0-9-]+", f.get("관련 요구", ""))
        if not refs:
            out.append(f"결정 「{n}」: 「관련 요구」(요구 번호)가 없습니다")
        out += [f"결정 「{n}」: 「관련 요구」의 {r} 가 기계용 명세에 없습니다" for r in refs if req_ids is not None and r not in req_ids]
        if not f.get("까닭"):
            out.append(f"결정 「{n}」: 「까닭」이 없거나 비었습니다")
        if f.get("구조에 영향") not in ("예", "아니오"):
            out.append(f"결정 「{n}」: 「구조에 영향」 칸(예 또는 아니오)이 없습니다")
        elif f["구조에 영향"] == "예":
            out += [f"결정 「{n}」: 구조에 영향을 주는 결정인데 「{col}」이 없거나 비었습니다" for col in ("배경", "결과") if not f.get(col)]
    return out


def design_blocks(project):
    """설계계획.md 의 결정 묶음(파일이 없으면 빈 목록) — 3회차 E2 T3-B003."""
    p = os.path.join(project, "설계계획.md")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return tech_decision.parse_blocks(f.read())


def design_report(a):
    """지금 설계계획.md 의 설계 결정 점검 → 문제 글 목록(기계용 명세를 읽을 수 없으면 번호가 명세에 있는지는 보지 않음). 새 칸(영향 영역 · 구분)을 요구하는 계획이면 그 점검도 하고, 기술결정목록.md(상세 계층)를 다시 쓴다."""
    try:
        ids = {r.get("id") for r in load_spec(a).get("요구", [])}
    except Stop as _err:  # 기계용 명세를 못 읽으면 모름(None)으로 두고 번호 대조를 건너뛴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:design_report", _err)
        ids = None
    with open(need(a, "설계계획.md", "설계계획.md 를 쓴 뒤 다시 부르십시오"), encoding="utf-8") as f:
        text = f.read()
    found = design_problems(text, ids) + tech_decision.design_issues(a.project, text)
    tech_decision.write_list(a.project, tech_decision.parse_blocks(text))
    return found


def cmd_design_check(a):
    """설계 결정 점검(막지 않는 나중 검사의 명령 꼴): 문제가 있으면 종료 코드 1. approve 설계계획 은 같은 점검을 출력만 한다."""
    found = design_report(a)
    for msg in found:
        print(f"- {msg}")
    print("설계 결정 점검: " + ("문제 없음" if not found else f"문제 {len(found)}건"))
    return 1 if found else 0


def plan_copy_path(project, ver):
    return os.path.join(project, KEPT_DIR, f"작업계획_{ver}.csv")


def kept_copy_path(project, label, ver):
    """G7d 새-하-3: 승인한 문서의 승인본 사본 경로를 계산하는 곳은 여기 하나다(설계 계획 · 기계용 명세 · 작업 계획 · 그 밖의 대상은 None) — 이름 꼴이 바뀌어도 이어가기 · 작은 고침 · 승인이 같은 경로를 본다."""
    if label == PLAN_TARGET:
        return plan_copy_path(project, ver)
    name = {"설계계획": f"설계계획_{ver}.md", "기계용명세": f"기계용명세_{ver}.json"}.get(label)
    return os.path.join(project, KEPT_DIR, name) if name else None


def plan_changes(old, new):
    """승인본 줄과 지금 장부 줄을 구조 칸(진행 상태 뺀 칸)으로 견준다 → (바뀐 작업 [(작업 ID, [바뀐 칸])], 더한 작업, 지운 작업, 잃은 요구 = 승인본에서는 작업이 있었는데 지금은 없는 요구)."""
    o, n = {r.get("작업 ID"): r for r in old}, {r.get("작업 ID"): r for r in new}
    changed = [(t, [c for c in STRUCT_COLS if (o[t].get(c) or "") != (n[t].get(c) or "")]) for t in n if t in o]
    reqs = lambda rows: {x for r in rows for x in split_ids(r.get("요구"))}  # noqa: E731
    return [(t, cols) for t, cols in changed if cols], [t for t in n if t not in o], [t for t in o if t not in n], sorted(reqs(old) - reqs(new))


def plan_lines(changed, added, deleted, lost):
    if not (changed or added or deleted or lost):
        return ["바뀐 곳 없음"]
    lines = []
    if changed:
        lines.append("바뀐 작업: " + " · ".join(f"{t}({' · '.join(cols)})" for t, cols in changed))
    if added:
        lines.append("더한 작업: " + " · ".join(added))
    if deleted:
        lines.append("지운 작업: " + " · ".join(deleted))
    lines.append("잃은 요구: " + (" · ".join(lost) or "없음") + "  (승인한 계획에서는 작업이 있었는데 지금은 없는 요구)")
    return lines


def cmd_plan_diff(a):
    """승인한 작업 계획(승인본 사본)과 지금 작업 장부를 견주어 바뀐 곳만 보인다(REQ-H07-34 · 40): 막지 않는 영향 검사."""
    entry = load_approvals(a).get(PLAN_TARGET)
    if entry is None:
        raise Stop("작업 계획 승인이 없어 견줄 승인본이 없습니다", "작업 계획을 사용자께 보이고 approve 작업계획 --record <말씀> 으로 승인받은 뒤 다시 부르십시오")
    kept = plan_copy_path(a.project, entry["판"])
    if not os.path.exists(kept):
        raise Stop("승인본 사본이 없어 견주지 못합니다(사본을 남기기 전에 승인한 계획입니다)", "approve 작업계획 --record <말씀> 으로 다시 승인받으면 사본이 남습니다")
    ledger = need(a, LEDGER_FILE, "checklist 를 먼저 실행하십시오")
    print(f"승인한 작업 계획(판 {entry['판']})과 지금 작업 장부를 견줍니다.")
    for line in plan_lines(*plan_changes(read_csv_rows(kept), read_csv_rows(ledger))):
        print(line)
    return 0


def ready_status(project):
    """개발준비.json 이 지금 기계용명세 판 · 작업계획 구조 판과 같은가(progress.py task 와 protect_guard 의 코드 쓰기 관문이 같은 기준을 쓴다): "ok" · "missing"(없거나 못 읽음) · "changed"(지난 뒤 바뀜) · "decision"(승인 전인 기술 결정이 있음 · 3회차 E2 T3-B003 REQ-H01-15)."""
    if tech_decision.pending(project):
        return "decision"
    try:
        import req_trace  # 2026-11-19 REQ-H04-01: 승인한 기계용 명세 · 설계 계획 · 작업 계획 뒤에 사람용 명세가 바뀌었으면 사람용 명세를 따라 고쳐 다시 승인받기 전까지 개발 준비가 풀린다
        if req_trace.human_spec_stale(project):
            return "changed"
    except ImportError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:ready_status", _err, project)
        pass  # 대조 모듈을 못 불러오면 이 대조만 건너뛴다(아래 판 대조는 그대로)
    try:
        with open(os.path.join(project, READY_FILE), encoding="utf-8") as f:
            saved = json.load(f)
        same = saved.get("기계용명세 판") == sha12(os.path.join(project, "기계용명세.json")) and saved.get("작업계획 구조 판") == plan_version(os.path.join(project, LEDGER_FILE))
    except ledger_io.LedgerEncodingError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:ready_status", _err, project)
        return "unreadable"  # 작업 장부를 읽지 못함 — 「승인 뒤 바뀜」이 아니다(2회차 마감 2회째 중-5)
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:ready_status", _err, project)
        return "missing"  # 명세 · 장부 판을 못 읽으면 「없음(missing)」 으로 돌려준다 — 부른 쪽이 개발 준비 관문을 지나지 못한 것으로 다룬다(더 막는 쪽)
    return "ok" if same else "changed"


def check_approved(a):
    """checklist · verify-plan 공통: 사람용명세가 나눈 뒤 바뀌지 않았고, 두 대상이 지금 파일 그대로 승인돼 있어야 한다(R1 중-1)."""
    human = sha12(need(a, "사람용명세.md", "사람용명세.md 를 만든 뒤 승인받으십시오"))
    if load(a, "원문단위.json", "split 을 먼저 실행하십시오").get("판") != human:
        raise Stop("사람용 명세가 나눈 뒤에 바뀌었습니다", "split · check · 승인을 다시 하십시오")
    rec = load_approvals(a)
    for label, fname in TARGETS.items():
        p = need(a, fname, f"{fname} 을 만든 뒤 승인받으십시오")
        entry = rec.get(label)
        if entry is None:
            raise Stop(f"「{label}」의 승인이 없습니다", f"approve {label} --record <말씀> 으로 승인받으십시오. {APPROVE_RULE}")
        stale_human = entry.get("사람용명세판") != human if label == "기계용명세" else bool(entry.get("사람용명세판")) and entry.get("사람용명세판") != human  # 2026-11-19 REQ-H04-01: 설계 계획도(판을 적어 둔 승인만 · 옛 승인은 그대로)
        if entry.get("판") != sha12(p) or stale_human:
            raise Stop(f"「{label}」이 승인 뒤에 바뀌었습니다 · 다시 승인받으십시오", f"approve {label} --record <말씀> 으로 다시 승인받으십시오. {APPROVE_RULE}"
                       + (" 다만 고친 곳이 기능 · 화면에 보이는 글 · 비용 · 결정 영역을 바꾸지 않는(파일 범위 · 차례 · 표기) 것이면 사용자께 묻지 말고 `carry 설계계획` 으로 승인을 이어 둡니다(만들지 않은 AI 가 판정하고 「제가 정한 것」 으로 알립니다)." if label == "설계계획" else ""))


# shortcut: 승인 기록이 정말 사용자 말인지 확인하지 못함(입력한 말씀을 그대로 적음 · 2회차 D17 에서 호감만 있는 말씀은 거절하게 했지만 AI 가 지어 적은 말씀까지는 가리지 못함), 고칠 때 = 3회차 이후 말씀 훅이 승인 말씀에 표지를 남겨 approve 가 그 표지를 요구하게 할 때
APPROVE_RULE = "사용자께 쉬운 말로 보이고, 받은 말씀을 그대로 --record 에 적습니다. AI 가 말씀을 지어 적지 않습니다."
# 사용자 말씀을 받는 다른 명령(풀이 · 써 봄)의 거절 글에도 같은 뜻을 알린다(2회차 D5 · 1회차 AI 사용성 테스트 8)
ASK_RULE = "먼저 사용자께 쉬운 말로 여쭙고, 받은 말씀을 그대로 적습니다. AI 가 말씀을 지어 적지 않습니다."
WHOLE_RULE = "받은 말씀을 한 글자도 빼지 말고 통째로 --record 에 적습니다(말씀의 한 조각만 적으면 받지 않습니다 · 날짜 · 「사용자」 표시를 앞에 붙인 꼴은 됩니다). AI 가 말씀을 지어 적지 않습니다."


def stated_whole(a):
    """말씀기록이 있으면 --record 가 말씀 하나와 통째로 같아야 한다(3회차 새 관문: 승인 · 기술 승인 · 중요한 부분 · 제약 빼기 · 회차 끝 리뷰 1 중-9). 기록 파일이 없으면 맞춰 볼 것이 없어 참."""
    return not os.path.exists(path_in(a, spoken_log.LOG_NAME)) or bool(spoken_log.find_labeled_whole(a.project, a.record))


LEDGER_SIDE_COUNTS = ("작업 없는 요구", "요구와 이어지지 않은 작업", "순환", "중복", "없는 선행 작업", "단계 없는 작업", "허용되지 않은 단계", "거꾸로 걸린 선행", "회차 없는 요구", "작업 단위 없는 기능 작업", "뒤 단계로 미룬 오류 · 보안 · 무결성 작업")  # G6b 중-4 · K4(REQ-H07-42): 뒤 단계로 미룬 일도 장부 구조라 승인 전에 막는다
RECOMMEND_WORDS = re.compile(r"추천\s*(?:안|한\s*것|하신\s*것)?\s*대로|제안\s*(?:안)?\s*대로|권장\s*(?:안)?\s*대로")  # G6b 중-1
SEEN_SLACK = 2.0  # 초 — 말씀 시각은 초 단위로 잘려 적히므로 파일 수정이 이만큼까지 늦은 것은 같은 순간으로 본다


SHOWN_MAX_LINES = 6  # G6h2 중-3: 보여 준 전 · 후로 인정하는 바뀐 줄 수 상한(한쪽)


def _old_copy_path(project, target, rec):
    """이 승인 대상의 지난 승인판 사본(승인본 폴더) 경로 · 사본을 남기지 않는 대상(작업 계획)은 None."""
    ver = (rec.get(target) or {}).get("판")
    if not ver:
        return None
    return kept_copy_path(project, target, ver) if target != PLAN_TARGET else None


def _line_value(line):
    """한 줄의 글 값 — JSON 의 `"칸": "값",` 이나 `"값",` 은 값만, 나머지는 줄 그대로."""
    s = line.strip()
    m = re.match(r'^(?:"[^"]*"\s*:\s*)?"(.*)",?$', s)
    if m:
        try:
            return json.loads('"' + m.group(1) + '"')
        except ValueError as _err:  # JSON 글자 풀기에 실패하면 받은 글을 그대로 쓴다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("spec_pipeline:_line_value", _err)
            return m.group(1)
    return s


def _flat(text):
    return re.sub(r"[\s\"'`,|]+", "", text or "")


# shortcut: 지난 승인판 사본과 줄 단위로만 견주고(사본이 없는 작업 계획 · 한 번도 승인 안 한 문서는 못 가려 다시 승인) 앞 AI 답이 그 변경을 보였는지는 작은 AI 판정에 맡긴다(판정이 틀리거나 못 받으면 다시 승인받는 안전한 쪽 · 바뀐 줄이 여섯 줄을 넘으면 판정도 부르지 않음), 고칠 때 = 상한 때문에 다시 승인받는 일이 실제로 잦을 때
def shown_change(project, record, target, path):
    """G6h2 중-3: 승인 말씀 뒤에 고쳐진 문서가 「승인 말씀 바로 앞 AI 답에 전과 후로 보인 줄만」 바뀐 것이고 작은 AI 가 그 말씀을 그 고침의 허락으로 보면 (전 줄들, 후 줄들), 아니면 None(= 다시 승인)."""
    import difflib
    import word_match
    rec = {}
    try:
        with open(os.path.join(project, "승인.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:shown_change", _err, project)
        pass  # 승인 기록이 없거나 깨졌으면 빈 기록으로 본다 · 아래 이전 사본을 찾지 못해 비교를 건너뛴다(그 비교는 알림용 차이 목록이다)
    old_path = _old_copy_path(project, target, rec)
    if not old_path or not os.path.exists(old_path):
        return None
    try:
        with open(old_path, encoding="utf-8-sig", errors="replace") as f:
            old = f.read().replace("\r\n", "\n").splitlines()
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            new = f.read().replace("\r\n", "\n").splitlines()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:shown_change", _err, project)
        return None  # 이전 사본이나 지금 글을 못 읽으면 None 을 돌려 차이 목록을 만들지 않는다 · 승인 여부 판정과는 별개다
    gone, came = [], []
    for line in difflib.unified_diff(old, new, n=0, lineterm=""):
        if line.startswith(("---", "+++", "@@")):
            continue
        (gone if line.startswith("-") else came).append(line[1:])
    gone, came = [x for x in gone if x.strip()], [x for x in came if x.strip()]
    if (not gone and not came) or len(gone) > SHOWN_MAX_LINES or len(came) > SHOWN_MAX_LINES:  # G6i 새-중-4: 더하기만 · 빼기만 한 고침도 같은 길(바뀐 줄 수 상한은 그대로)
        return None
    heard = spoken_log.find_record(project, record)
    if not heard:
        return None
    n = max(r["n"] for r in heard)
    if not spoken_log.before_of(project, n):
        return None
    # G6i 새-중-4: 앞 답에 줄이 글자 그대로 있는지는 보지 않는다(AI 는 쉬운 말로 나눠 보인다 · 실제 체험에서 0/2 · 0/31) — 실제 바뀐 줄(전 · 후)을 앞 답과 함께 작은 AI 에게 주어 보였는지와 허락인지를 가른다
    claim = word_match.Claim("shown", n, "전(지워진 줄): " + (" / ".join(_line_value(x) for x in gone) or "없음") + " → 후(더해진 줄): " + (" / ".join(_line_value(x) for x in came) or "없음"))
    try:
        result = word_match.verify(project, [claim])[0]
    except Exception as _err:  # 판정이 망가지면 다시 승인(안전한 쪽)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return None
    return (gone, came) if result.status == "ok" else None


# shortcut: 말씀 시각과 파일의 마지막 수정 시각만 견준다(파일을 사용자에게 보인 뒤 AI 가 글자 하나 고친 경우도 못 보인 것으로 셈 · 시각을 읽지 못하면 지나감), 고칠 때 = 보인 판을 기록하는 방식으로 바꿀 때(3회차 이후)
def unseen_reason(project, record, path, fname):
    """승인 말씀이 대상 파일을 마지막으로 고치기 전의 말씀이면 거절 글, 아니면(또는 시각을 재지 못하면) None(전체 과정 말 12: 말씀 뒤에 만든 파일은 사용자가 본 적이 없다)."""
    try:
        mtime = os.path.getmtime(path)
        said = []
        for r in spoken_log.find_record(project, record):
            try:
                said.append(datetime.fromisoformat(r["at"]).timestamp())
            except (KeyError, ValueError, TypeError, OverflowError, OSError) as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("spec_pipeline:unseen_reason", _err, project)
                continue  # 시각을 못 읽는 말씀 한 줄은 건너뛰고 읽히는 줄로 판정한다
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:unseen_reason", _err, project)
        return None  # 말씀 기록 읽기가 실패하면 None 을 돌려 부른 쪽이 「확인 못 함」 으로 다룬다
    if not said or max(said) + SEEN_SLACK >= mtime:
        return None
    return (f"그 말씀을 받은 뒤에 {fname} 이 만들어지거나 고쳐졌습니다(말씀 {datetime.fromtimestamp(max(said)).strftime('%H:%M:%S')} · 파일 {datetime.fromtimestamp(mtime).strftime('%H:%M:%S')}). "
            "사용자가 아직 보지 못한 내용이라 그 말씀을 승인으로 칠 수 없습니다")


def cmd_drop_constraint(a):
    """3회차 E2 T3-B039 REQ-H04-05: 사용자가 승인된 제약을 일부러 빼라고 하신 말씀을 남긴다(말씀기록에 있어야 하고 호감 표현만이면 거절)."""
    if not a.record.strip() or not a.text.strip():
        raise Stop("뺄 제약 글이나 말씀이 비어 있습니다", f"뺄 제약 글과 --record 에 사용자의 말씀을 적습니다. {APPROVE_RULE}")
    if not stated_whole(a):
        raise Stop("그 말씀이 말씀기록.jsonl 에 통째로 없습니다", f"다시 부르십시오. {WHOLE_RULE}")
    with open(path_in(a, spec_review.DROPPED), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"글": a.text, "기록": a.record, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
    print("제약을 빼기로 한 말씀을 남겼습니다. check 를 다시 부르고 기계용 명세를 다시 승인받으십시오.")
    return 0


def cmd_pick(a):
    """3회차 E2 T3-B046 REQ-H05-43: 사용자가 고른 중요한 부분(원문 줄 번호 또는 요구 번호)을 받은 말씀과 함께 남긴다 — 기본 보고의 「사용자가 고른 중요한 부분」."""
    if not a.record.strip():
        raise Stop("고르신 말씀이 비어 있습니다", f"--record 에 사용자의 말씀을 적어 다시 부르십시오. {ASK_RULE}")
    if not stated_whole(a):
        raise Stop("그 말씀이 말씀기록.jsonl 에 통째로 없습니다", f"다시 부르십시오. {WHOLE_RULE}")
    text = spec_report.target_text(load(a, "원문단위.json", "split 을 먼저 실행하십시오").get("단위", []), load_spec(a), a.target)
    if text is None:
        raise Stop(f"{a.target} 은 원문단위.json 에도 기계용명세.json 에도 없는 번호입니다", "원문 줄 번호(U-n)나 요구 번호(REQ-n)를 확인해 다시 부르십시오")
    spec_report.add_pick(a.project, a.target, text, a.record)
    print(f"{a.target} 을 사용자가 고른 중요한 부분으로 남겼습니다. check 를 다시 부르면 기본 보고에 오릅니다.")
    return 0


def cmd_tech_decide(a):
    """3회차 E2 T3-B003 REQ-H01-11 · 20 · 22: 구현 중에 생긴 기술 결정을 다섯 영역 기준으로 가른다 — 해당 없음이면 AI 가 정하고 「제가 정한 것:」 줄을 내고, 해당하면 멈춘다."""
    code, lines = tech_decision.decide(a.project, a.name, a.area, a.why, a.value, a.change, a.intent)
    for line in lines:
        (print if code == 0 else lambda m: sys.stderr.write(m + "\n"))(line)
    tech_decision.write_list(a.project, design_blocks(a.project))
    return code


def cmd_tech_approve(a):
    """3회차 E2 T3-B003 REQ-H01-15: 멈춘 기술 결정(승인할 것)에 사용자 승인 말씀을 남긴다 — 호감 표현만이면 거절."""
    heard = spoken_log.find_text(a.project, a.record) if a.record.strip() else []
    why = like_only_reason(a.record, heard[-1].get("판정") if heard else None) if a.record.strip() else "빈 말씀"
    if why:
        raise Stop(f"그 말씀은 {why}이라 승인으로 볼 수 없습니다", f"승인해도 되는지 쉬운 말로 다시 여쭙고 받은 말씀을 그대로 --record 에 적습니다. {APPROVE_RULE}")
    if not stated_whole(a):
        raise Stop("그 말씀이 말씀기록.jsonl 에 통째로 없습니다", f"다시 부르십시오. {WHOLE_RULE}")
    if not tech_decision.approve(a.project, a.name, a.record):
        raise Stop(f"승인을 기다리는 기술 결정 「{a.name}」 이 없습니다", "tech-decide 로 남긴 이름을 확인해 다시 부르십시오")
    tech_decision.write_list(a.project, design_blocks(a.project))
    print(f"기술 결정 「{a.name}」 의 승인을 남겼습니다.")
    return 0


def cmd_cross_check(a):
    """3회차 E2 T3-B044 · B039: 만든 AI 와 다른 AI 의 대조(함정을 섞어 돌림) → 대조기록.json(1차) · 2차대조기록.json(2차). 믿을 수 있을 때만 종료 코드 0."""
    need(a, "원문단위.json", "split 을 먼저 실행하십시오")
    load_spec(a)
    try:
        rec, code = spec_review.run_cross(a.project, a.kind, bool(getattr(a, "changed", False)))
    except ValueError as e:  # G6c: --changed 인데 바뀐 줄 표시가 없거나 이전 대조를 믿을 수 없음
        raise Stop(str(e), "작은 고침(amend) 뒤에는 `cross-check 1차 --changed` · `cross-check 2차 --changed` 로 바뀐 줄만 다시 대조합니다. 그 밖에는 --changed 없이 전체를 대조합니다")
    print(spec_review.summary_line(a.kind, rec))
    for line in spec_review.unresolved_lines(rec):  # REQ-H07-239: 미해결은 숫자만이 아니라 하나씩, 바뀐 줄과 함께 보인다(사용자께 그대로 옮겨 보입니다)
        print(line)
    if rec.get("까닭"):
        print(f"  까닭: {rec['까닭']}")
    if rec["상태"] != spec_review.TRUSTED:
        sys.stderr.write("다른 AI 의 대조 결과를 그대로 믿지 않습니다 · 승인에 쓸 수 없습니다. 다른 AI 를 다시 불러 대조를 다시 하십시오.\n")
    return code


ASK_AGAIN = ("고친 곳은 사용자가 보지 못한 내용이라 쉬운 말로 보이고 새 말씀을 받아 다시 승인합니다.", "고친 문서는 승인 말씀 뒤에 바뀐 것이라 사용자께 고친 곳을 쉬운 말로 보이고 새 말씀을 받아 다시 승인합니다.")
SELF_HOW = (" 말씀 없는 길: 문서를 고친 뒤 이 명령을 말씀 없이 다시 불러 점검을 다시 받고, 답에서 고친 곳을 쉬운 말로 알립니다(사용자께 승인을 여쭙지 않습니다). "
            "까닭이 사용자가 정하실 일(위험과 관련된 빠진 것을 넘어갈지 · 제외한 기능을 다시 넣을지 · 정하지 않은 값)이면 그 한 가지만 추천과 함께 여쭙습니다.")


def cmd_approve(a):
    """열쇠 바꾸기(2026-11-25): 말씀 없는 길(SELF_TARGETS)의 거절 글은 「새 말씀을 받아 다시 승인」 대신 「고치고 다시 점검」 을 안내한다. 본체 = _approve."""
    try:
        return _approve(a)
    except Stop as e:
        if getattr(a, "dry", False) or a.record.strip() or a.target not in SELF_TARGETS:
            raise
        how = e.how
        for said in ASK_AGAIN:
            how = how.replace(said, "")
        raise Stop(e.why, how.strip() + SELF_HOW)


def _approve(a):
    dry = getattr(a, "dry", False)  # G7f: 미리 보기 — 말씀과 상관없는 검사만 모두 돌리고 아무것도 기록하지 않는다(change_bundle.py show 가 승인받기 전에 문제를 한 번에 알리려고 부른다)
    self_ok = not dry and not a.record.strip() and a.target in SELF_TARGETS  # 열쇠 바꾸기 1단계(2026-11-25 사용자 「네, 한번만 합니다」): 말씀 없이 부르면 내용 점검만으로 AI 가 승인 기록을 남긴다
    wordless = dry or self_ok  # 말씀 점검(말씀기록 대조 · 말씀 뒤에 문서가 바뀌었는지)을 하지 않는 길
    if not wordless and not a.record.strip():
        raise Stop("승인 기록(말씀)이 비어 있습니다", f"--record 에 사용자의 말씀을 적어 다시 부르십시오. {APPROVE_RULE}")
    heard = [] if wordless else spoken_log.find_text(a.project, a.record)  # 같은 말씀이 말씀기록에 있고 작은 AI 판정이 있으면 그 판정을 먼저 쓴다(없으면 낱말 · REQ-H04-29)
    why = None if wordless else like_only_reason(a.record, heard[-1].get("판정") if heard else None)
    if why:
        raise Stop(f"그 말씀은 {why}이라 승인으로 볼 수 없습니다",
                   f"호감 표현(괜찮네요 · 좋네요 등)은 승인이 아닙니다. 승인해도 되는지 쉬운 말로 다시 여쭙고 받은 말씀을 그대로 --record 에 적습니다. {APPROVE_RULE}")
    import risk_check  # K18c REQ-S3-03: 구상 요약의 쓰임 칸이 위험을 짚은 때와 달라졌으면 문서 승인도 다시 짚음 확인 뒤로 미룬다(알림 · 미리 보기에서도 같음)
    notice = risk_check.scale_notice(a.project)
    if notice:
        raise Stop(*notice)
    plan = a.target == PLAN_TARGET
    budget_entry = None
    if (getattr(a, "budget", "") or "").strip():  # G7b REQ-H01-63: 개발 단계의 사용량은 작업 계획 승인 때 예산으로 한 번 허락받고 승인 기록에 남긴다
        import usage_budget
        if not plan:
            raise Stop("예산은 작업 계획 승인에만 붙일 수 있습니다", "--budget 은 `approve 작업계획` 에서만 씁니다")
        try:
            budget_entry = {**usage_budget.entry_for(a.budget), "말씀": a.record.strip()}
        except ValueError as e:
            raise Stop(str(e), "사용자께 예산(토큰)을 쉬운 말로 여쭙고 받은 값을 「30만 토큰」 꼴로 --budget 에 적어 다시 부르십시오")
        ok, why = usage_budget.confirm(a.project, budget_entry["tokens"], heard[-1]["n"] if heard else None)  # G7d 새-상-1: 예산 숫자가 사용자 말씀(또는 그 바로 앞 AI 답)에 있고 그 말씀이 예산을 정하는 뜻이어야 한다 · 판정을 받지 못하면 받지 않는다
        if not ok:
            raise Stop(f"예산을 승인 기록에 넣지 않았습니다: {why}", "사용자께 쉬운 말로 「이번 개발에서 AI 가 쓸 사용량을 ○○ 토큰까지로 해도 될까요?」 하고 숫자를 보이며 여쭙고, 허락하신 말씀을 그대로 --record 에 적어 다시 부르십시오(작업 계획 승인에는 예산이 있어야 합니다 · REQ-H01-63)")
    fname = LEDGER_FILE if plan else TARGETS[a.target]
    p = need(a, fname, f"{fname} 이 있어야 승인할 수 있습니다" + (" · checklist 를 먼저 실행하십시오" if plan else ""))
    if a.target in ("설계계획", PLAN_TARGET):  # 3회차 E1 T3-B028 REQ-H03-44(꼭): 사용자가 제외한 기능은 구현 계획(설계 계획 · 작업 계획)에 들어가지 않는다
        found = idea_hold.excluded_in_plan(a.project, ledger=plan, design=not plan)
        if found:
            raise Stop("사용자가 제외한 기능이 계획에 들어 있어 승인으로 기록하지 않았습니다: " + " · ".join(found),
                       "제외한 기능을 계획에서 빼고 다시 승인받으십시오. 사용자가 그 기능을 다시 요청하셨다면 그 말씀을 구상기록.md 에 [확정] 줄(〔말씀 N〕)로 적은 뒤 승인받습니다.")
    if plan and work_plan.flow_on(a.project):  # G6b 중-4: 승인 뒤에야 칸을 요구하면 같은 계획을 다시 승인받게 된다 — 개발 준비 관문의 계획 쪽 검사를 승인을 기록하기 전에 한다
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = cmd_ready(argparse.Namespace(project=a.project, check=True))
        # 승인 판(작업 장부 구조)에 드는 칸의 문제만 승인을 막는다 — 고치면 작업 장부가 바뀌어 승인이 풀리는 것들이다. 작업 단위 설명표 · 예산 확인 · 구현 차례는 장부 밖이라 승인 뒤에 채워도 승인이 풀리지 않는다(ready --check 는 그것들도 보여 준다)
        stale = re.compile(r"^(" + "|".join(LEDGER_SIDE_COUNTS) + r"): [1-9]", re.M)
        found = stale.findall(buf.getvalue())
        if rc != 0 and found:
            lines = [ln.strip() for ln in buf.getvalue().splitlines() if stale.match(ln.strip())]
            raise Stop("작업 장부에 개발 준비 관문이 요구하는 칸이 비었거나 어긋나 있어 승인으로 기록하지 않았습니다: " + " / ".join(lines[:8]),
                       "계획을 고쳐 `ready --check` 로 이 줄들이 0 이 된 것을 확인한 뒤에 사용자께 쉬운 말로 보이고 승인을 받으십시오(승인 뒤에 장부 칸을 고치면 승인이 풀려 사용자가 같은 계획을 다시 승인해야 합니다)")
    if plan and work_plan.flow_on(a.project):  # H4: 작업 계획이 확정되는 이 지점에서 계획 전체 보기의 칸을 한 번 대조한다 — 거절 글은 AI 가 구현차례.json 을 고치고 plan-report 를 다시 내면 풀리는 것만 적는다(항목 = spec_confirm.PLAN_ITEMS)
        confirm = spec_confirm.plan_problems(a.project, plan_report_fresh(a.project))
        if confirm:
            raise Stop("작업 계획의 확정 지점 확인에 걸려 승인으로 기록하지 않았습니다: " + " · ".join(f"[{name}] {msg}" for name, msg in confirm),
                       "위 안내대로 고칩니다(문서 고침은 AI 가 하고, 사용자가 풀어야 할 것은 없습니다 — 사용자와 정하지 않은 값만 그 한 가지를 쉬운 말로 여쭙습니다). 고친 곳은 사용자가 보지 못한 내용이라 쉬운 말로 보이고 새 말씀을 받아 다시 승인합니다. 다음부터는 승인을 여쭙기 전에 `spec_pipeline.py confirm-notes 작업계획` 을 먼저 불러 고칠 곳이 없는지 보고, 그 글(확정 전에 확인하실 것)을 사용자께 보이십시오")
    if a.target == "설계계획":  # 4회차 F2a T4-B048 REQ-H05-58(꼭): 필요하지만 만들 수 없어 넣지 않은 것이 위험한 문제와 관련되면, 사용자가 넘어가기로 정하신 말씀이 있어야 승인(넘어감)으로 기록한다
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            found = tech_decision.risky_omissions(a.project, f.read().replace("\r\n", "\n"))
        if found:
            raise Stop("위험한 문제와 관련된 빠진 것이 있어 승인으로 기록하지 않았습니다: " + " · ".join(found),
                       "만들 수 있는 방법을 찾아 설계에 넣거나, 여쭙지 않고 넘어가기로 정해 설계계획.md 의 「- 넘어가기:」 줄에 「〔AI 가 정함〕 <까닭>」 을 적은 뒤, 답의 「AI 가 정한 것:」 에 그 빠진 것과 생길 수 있는 일을 쉬운 말로 보입니다(사용자가 정하신 말씀이 있으면 〔말씀 N〕 으로 붙입니다).")
    if a.target == "설계계획":  # H2: 설계 계획이 확정되는 이 지점에서 위험짚기 · 결정 묶음의 칸을 한 번 대조한다 — 거절 글은 AI 가 설계계획.md 를 고치면 풀리는 것만 적는다(항목 = spec_confirm.DESIGN_ITEMS)
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            confirm = spec_confirm.design_problems(a.project, f.read().replace("\r\n", "\n"))
        if confirm:
            raise Stop("설계 계획의 확정 지점 확인에 걸려 승인으로 기록하지 않았습니다: " + " · ".join(f"[{name}] {msg}" for name, msg in confirm),
                       "설계계획.md 를 위 안내대로 고칩니다(문서 고침은 AI 가 하고, 사용자가 풀어야 할 것은 없습니다). 고친 문서는 승인 말씀 뒤에 바뀐 것이라 사용자께 고친 곳을 쉬운 말로 보이고 새 말씀을 받아 다시 승인합니다. 다음부터는 승인을 여쭙기 전에 `spec_pipeline.py confirm-notes 설계계획` 을 먼저 불러 고칠 곳이 없는지 보고, 그 글(확정 전에 확인하실 것)을 사용자께 보이십시오")
    if a.target == "기계용명세" and os.path.exists(path_in(a, "사람용명세.md")):  # 3회차 E1 T3-B036 REQ-H04-36 · 38(꼭): 표를 요구하는 프로젝트는 확인·승인 범위 표가 갖춰지고 전체 승인 줄이 이번 말씀을 가리켜야 한다
        with open(path_in(a, "사람용명세.md"), encoding="utf-8-sig", errors="replace", newline="") as f:
            human_text = f.read().replace("\r\n", "\n")
        if idea_scope.applies(a.project, human_text):
            # G7f: 변경 묶음의 승인은 보인 판 · 보인 뒤의 가장 나중 말씀을 change_bundle 이 이미 확인했다 — 표가 갖춰졌는지만 본다(더한 기능의 표 줄은 사람용 명세 승인 순서에서 받는다)
            found = [] if getattr(a, "bundle", False) else idea_scope.approval_problems(human_text, a.project, None if self_ok else a.record, judge=not dry)
            if found:
                raise Stop("사람용 명세의 확인·승인 범위 표가 갖춰지지 않아 승인으로 기록하지 않았습니다: " + " · ".join(found),
                           "사람용명세.md 의 「## 확인·승인 범위」 표를 고칩니다(기능 확인 줄 · 전체 승인 줄을 받은 말씀 원문과 함께). 기능 하나를 확정하신 말씀을 전체 승인으로 쓰지 않고, 전체를 승인하신 말씀을 따로 받습니다. 검사 = idea_check.py scope 사람용명세.md")
    if a.target == "기계용명세" and not dry:  # K14(REQ-H05-34): 기계용 명세를 승인하는 때에만 작은 AI 가 뜻이 같은 요구 쌍을 찾는다(미리 보기 · 판정을 꺼 둔 설치는 부르지 않고, 판정을 못 하면 막지 않고 숫자로만)
        import spec_judge  # spec_judge 가 spec_confirm 을 불러오므로 함수 안에서만 가져온다
        import req_trace  # 2026-11-20 REQ-H04-01: 기계용 명세도 사람용 명세와 어긋나는지 같은 때에
        same = spec_judge.dup_problems(a.project) + spec_judge.ambig_problems(a.project) + req_trace.machine_against_problems(a.project)  # 2026-11-19 REQ-H05-29: 두 가지로 읽히는 요구도 같은 때에
        if same:
            raise Stop("같은 뜻으로 보이는 요구가 있어 승인으로 기록하지 않았습니다: " + " · ".join(same),
                       "위 안내대로 기계용명세.json 에서 같은 뜻의 요구를 하나로 합치거나 다르게 고칩니다(문서 고침은 AI 가 하고, 사용자가 풀어야 할 것은 없습니다). 고친 곳은 사용자가 보지 못한 내용이라 쉬운 말로 보이고 새 말씀을 받아 다시 승인합니다.")
    if not wordless and work_plan.flow_on(a.project) and not stated_whole(a):  # 회차 끝 리뷰 1 중-9: 3회차 흐름을 켠 프로젝트의 승인 말씀은 통째로 맞아야 한다(2회차 꼴 프로젝트는 아래 조각 확인 그대로)
        raise Stop("그 말씀이 말씀기록.jsonl 에 통째로 없습니다", f"다시 부르십시오. {WHOLE_RULE}")
    if not wordless and os.path.exists(path_in(a, spoken_log.LOG_NAME)) and not spoken_log.find_record(a.project, a.record):
        # shortcut: 말씀이 기록에 들어 있는지만 보고(작업 계획 · 기계용 명세 · 설계 계획 모두 · 날짜 · 「사용자」 표시를 붙인 꼴과 조각, 띄어쓰기는 가리지 않음) 그 말씀이 정말 그 승인 대상을 본 뒤의 승인인지는 못 봄, 고칠 때 = 3회차 이후 승인 말씀에 표지를 남길 때
        raise Stop("그 말씀이 말씀기록.jsonl 에 없습니다", f"받은 말씀을 그대로 --record 에 적어 다시 부르십시오(날짜 · 「사용자」 표시를 앞에 붙이거나 말씀의 한 조각만 적어도 됩니다). {ASK_RULE}")
    recommended = False
    shown_lines = None
    carried_item, carried_notice = "", []
    if not wordless and os.path.exists(path_in(a, spoken_log.LOG_NAME)):
        # G6b 중-1: 「추천대로」 라고 승인하신 말씀은 AI 가 추천을 문서에 반영한 뒤에도 그 승인으로 기록할 수 있다(문서가 말씀 뒤에 고쳐졌다고 같은 승인을 다시 받지 않는다) — shortcut: 말씀에 추천 낱말이 있으면 말씀 뒤 수정이 추천 반영만인지는 보지 않는다(AI 가 그 밖의 곳을 고쳤어도 지나감 · 문서 판은 승인 기록에 남음), 고칠 때 = 말씀 때 보인 판과 지금 판의 차이를 견줄 때
        unseen = unseen_reason(a.project, a.record, p, fname)
        if unseen and RECOMMEND_WORDS.search(a.record):  # G6c: 추천을 문서에 반영한 뒤의 승인은 지나가되, 반영했다는 사실을 작은고침기록에 남긴다(승인 판 · 말씀과 함께 · 사용자가 보지 못한 수정이 섞였는지 나중에 가려낼 수 있게)
            recommended = True
            unseen = None
        if unseen:  # G6h2 중-3: 사용자께 보인 전 · 후 그 줄만 고쳐졌고 작은 AI 가 그 말씀을 허락으로 보면 첫 승인으로 받는다(판정을 못 받으면 지금처럼 다시 승인)
            shown_lines = shown_change(a.project, a.record, a.target, p)
            if shown_lines:
                unseen = None
        if unseen and not shown_lines:  # G7a(REQ-H07-221 · 222): 말씀 뒤에 만들어지거나 고쳐진 파일이 기능 · 화면 글 · 비용 · 결정 영역에 닿지 않는 그 밖의 고침뿐이면(만들지 않은 AI 판정) 첫 승인으로 받는다 — 판정을 못 받으면 다시 승인
            carried = approval_carry.unseen_items(a.project, a.target, a.record, p, sys.modules[__name__])
            if carried:
                carried_item, carried_notice = carried
                unseen = None
        if unseen:
            raise Stop(unseen, f"먼저 {fname} 의 내용을 사용자께 쉬운 말로 보이고, 그다음에 받은 말씀을 그대로 --record 에 적어 다시 부르십시오. {ASK_RULE}")
    if a.target == "기계용명세" and cmd_check(a) != 0:  # 변환 검사가 통과해야 승인한다(R1 중-1 · 검사 글은 cmd_check 가 적었다)
        if self_ok:  # 열쇠 바꾸기(2026-11-25): 말씀 없는 길
            sys.stderr.write("할 일: 위 안내대로 고칩니다(문서 고침은 AI 가 하고 사용자가 풀어야 할 것은 없습니다)." + SELF_HOW + "\n")
            return 1
        sys.stderr.write("할 일: 위 안내대로 고칩니다(문서 고침은 AI 가 하고 사용자가 풀어야 할 것은 없습니다). 고친 곳은 사용자가 보지 못한 내용이라 쉬운 말로 보이고 새 말씀을 받아 다시 승인합니다. 다음부터는 승인을 여쭙기 전에 `spec_pipeline.py confirm-notes 기계용명세` 를 먼저 불러 고칠 곳이 없는지 보고, 그 글(확정 전에 확인하실 것)을 사용자께 보이십시오.\n")  # H4
        return 1
    if a.target == "기계용명세" and spec_review.cross_required(a.project, load_spec(a)):  # 3회차 E2 T3-B044 REQ-H05-11 · 41(꼭): 믿을 수 있는 최신 다른 AI 대조가 있어야 승인한다
        found = spec_review.cross_problems(a.project, spec_review.APPROVAL_KINDS)
        if found:
            raise Stop("다른 AI 대조가 갖춰지지 않아 승인으로 기록하지 않았습니다: " + " · ".join(found),
                       "cross-check 1차(2차도) 를 불러 만든 AI 가 아닌 다른 AI 에게 원문과 견주게 하고, 함정을 모두 잡아 「믿을 수 있음」 이 나온 뒤 다시 승인받으십시오. 명세를 고치면 대조도 다시 합니다. 다음부터는 승인을 여쭙기 전에 `spec_pipeline.py confirm-notes 기계용명세` 를 먼저 불러 고칠 곳이 없는지 보십시오.")
        left = spec_review.unresolved_items(a.project, spec_review.APPROVAL_KINDS)  # 회차 끝 리뷰 1 중-6: 미해결이 남았으면 승인 말씀이 그 대조 뒤에 사용자께 미해결을 보인 뒤의 말씀이어야 한다
        if not wordless and left and os.path.exists(path_in(a, spoken_log.LOG_NAME)):
            newest = max(at for _, _, at in left)
            if not any(str(r.get("at") or "") >= newest for r in spoken_log.find_record(a.project, a.record)):
                raise Stop("다른 AI 대조에 미해결 항목이 남아 있는데(" + " · ".join(f"{k} {n}개" for k, n, _ in left) + ") 그 대조 뒤에 사용자께 보인 뒤의 승인 말씀이 아니어서 승인으로 기록하지 않았습니다",
                           "사용자보고.md 의 「확인이 필요한 곳」 · 대조 기록의 미해결을 쉬운 말로 보이고, 그다음에 받은 말씀을 그대로 --record 에 적어 다시 부르십시오(미해결을 고치고 대조를 다시 해도 됩니다).")
    rec = load_approvals(a)
    if a.target == "설계계획" and rec.get("설계계획"):  # 3회차 E2 T3-B003 REQ-H01-17 · 18(꼭): 승인된 설계 결정을 바꾸는 계획은 바뀌는 점 · 의도가 지켜지는 까닭을 먼저 보여야 다시 승인된다(새 칸을 쓰는 계획만 · 좁힌 조건)
        old_copy = kept_copy_path(a.project, "설계계획", rec["설계계획"]["판"])
        blocks = design_blocks(a.project)
        if os.path.exists(old_copy) and tech_decision.strict_on(a.project, blocks):
            with open(old_copy, encoding="utf-8") as f:
                found = tech_decision.change_problems(blocks, tech_decision.parse_blocks(f.read()))
            if found:
                raise Stop("승인된 설계 결정을 바꾸는데 먼저 보일 것이 빠져 승인으로 기록하지 않았습니다: " + " · ".join(found),
                           "바뀐 결정 묶음에 「- 바뀌는 점:」 과 「- 의도가 지켜지는 까닭:」 을 쉬운 말로 적고, 사용자께 보인 뒤 받은 말씀으로 다시 승인받으십시오.")
    if dry:
        return 0
    if self_ok:
        a.record = SELF_RECORD  # 승인 기록의 꼴(기록 · 판 · 시각)은 그대로 둔다 — 이 기록을 읽는 뒤의 관문은 고치지 않는다
    version = plan_version(p) if plan else sha12(p)
    prev = rec.get(a.target)
    if plan and not self_ok and not budget_entry and not (prev or {}).get("예산"):  # REQ-H01-63 「작업 계획 승인 기록에 그 예산이 있다」: 예산 없는 승인을 「옛 규칙」 으로 받던 예외를 없앰 · 열쇠 바꾸기(2026-11-25): AI 점검 통과 승인은 예산을 여쭙지 않는다(쓴 양은 사용량 장부와 보고로 알린다)
        raise Stop("작업 계획 승인에 개발 단계 사용량 예산이 없어 승인으로 기록하지 않았습니다",
                   "사용자께 쉬운 말로 「이번 개발에서 AI 가 쓸 사용량을 ○○ 토큰까지로 해도 될까요?」 하고 숫자를 보이며 여쭙고, 허락하신 말씀을 --record 에, 그 숫자를 --budget 에 적어 다시 부르십시오.")
    rec[a.target] = {"기록": a.record, "판": version, "at": datetime.now().isoformat(timespec="seconds")}
    if self_ok:
        rec[a.target]["스스로"] = True
    if plan and (budget_entry or (prev or {}).get("예산")):  # G7b: 새 예산이 없으면 앞 승인의 예산을 이어 받는다(판이 바뀌어도 사용자가 정한 예산은 그대로)
        rec[a.target]["예산"] = budget_entry or prev["예산"]
    if plan:  # G6e1: 이 작업 계획 승인 때 유효하던 설계 계획의 판 — 그 뒤 설계 계획이 다시 승인되면 따라온 작업 장부를 함께 잠그는 길(follow_plan_approval)이 이 값과 견준다
        rec[a.target]["설계 판"] = (rec.get("설계계획") or {}).get("판")
        rec[a.target]["설계 기록"] = (rec.get("설계계획") or {}).get("기록")  # G6f1: 설계 계획이 이 승인 뒤에 실제로 다시 승인되었는지 가르는 데 쓴다(작은 고침은 기록 · 시각을 바꾸지 않는다)
    if a.target == "기계용명세":  # 승인 때의 제약 줄을 남겨 두고 나중에 사라졌는지 본다(REQ-H04-05)
        rec[a.target]["제약"] = spec_review.constraint_texts(load(a, "원문단위.json", "split 을 먼저 실행하십시오").get("단위", []), load_spec(a))
    if a.target == "기계용명세":  # 승인 때의 사람용명세 판을 함께 적어 두고, 나중에 사람용명세가 바뀌었는지 본다
        rec[a.target]["사람용명세판"] = sha12(need(a, "사람용명세.md", "사람용명세.md 를 만든 뒤 승인받으십시오"))
    elif os.path.exists(path_in(a, "사람용명세.md")):  # 2026-11-19 REQ-H04-01: 설계 계획 · 작업 계획도 승인 때의 사람용명세 판을 적어 두고 check_approved · ready 가 견준다
        rec[a.target]["사람용명세판"] = sha12(path_in(a, "사람용명세.md"))
    write_json(path_in(a, "승인.json"), rec)
    entry = rec[a.target]
    new_form = a.target == "기계용명세" and not spec_confirm.legacy_form(a.project)  # K20 REQ-H04-39: 이 규칙 뒤의 첫 승인이면 새 꼴 표시를 남겨 두고, 뒤에 옛 꼴을 다시 달면 거절한다(옛 기록 위의 승인에는 붙지 않는다)
    with open(path_in(a, APPROVAL_LOG), "a", encoding="utf-8", newline="\n") as f:  # 승인.json 은 최신만 · 바뀐 기준의 승인은 이 기록에 판마다 남는다(REQ-H06-04)
        f.write(json.dumps({"대상": a.target, "판": entry["판"], "기록": a.record, "at": entry["at"], **({"새꼴": True} if new_form else {}), **({"추천 반영": True} if recommended else {}), **({"보인 고침": True} if shown_lines else {}), **({"이어짐": True} if carried_item else {})}, ensure_ascii=False) + "\n")
    if carried_item:
        small_amend.note_carried(a.project, a.target, fname, entry["판"], carried_item, a.record)
    if recommended:
        small_amend.note_recommended(a.project, a.target, fname, entry["판"], a.record)
    if shown_lines:
        small_amend.note_shown(a.project, a.target, fname, entry["판"], a.record, shown_lines)
    if a.target == "기계용명세":  # G6h2 중-3: 다음 승인에서 바뀐 줄을 가릴 수 있게 승인한 기계용 명세의 사본도 남긴다
        kept = kept_copy_path(a.project, "기계용명세", entry["판"])
        if not os.path.exists(kept):
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            shutil.copyfile(p, kept)
    if a.target == "설계계획":  # 승인 전 초안과 승인된 설계 계획을 구분해 남긴다(REQ-H05-24)
        kept = kept_copy_path(a.project, "설계계획", entry["판"])
        if not os.path.exists(kept):
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            shutil.copyfile(p, kept)
    print(f"「{a.target}」을 승인으로 기록했습니다(판 {entry['판']}).")
    if self_ok:
        print(f"알림: 사용자 말씀 없이, 내용 점검을 모두 통과해 AI 가 남긴 승인 기록입니다. 사용자께 승인을 여쭙지 말고, 답에서 「{a.target}」을 점검 통과로 확정했다는 것과 사용자가 아실 것(요구의 수 · 확인하지 못한 것)을 쉬운 말로 알리십시오. 문서를 고치면 이 명령을 다시 불러 점검을 다시 받습니다.")
    if plan and entry.get("예산"):
        import usage_budget
        print(f"개발 단계 사용량 예산: {usage_budget.fmt(entry['예산']['tokens'])} — 이 안의 위임과 되풀이 실행은 다시 묻지 않고, 넘게 되면 멈추고 알립니다.")
        print(f"이번 예산 {usage_budget.fmt(entry['예산']['tokens'])} · 이 예산을 정한 뒤 지금까지 맡긴 상한의 합 {usage_budget.fmt(usage_budget.used(a.project))}" + ("" if budget_entry else " (이번 승인에 새 예산을 적지 않아 앞 승인의 예산과 시작 시각을 그대로 이어 받았습니다)"))  # G7d 새-중-4
    for line in carried_notice:
        print(line)
    if shown_lines:
        print(f"알림: 승인 말씀 뒤에 {fname} 이 고쳐져 있었지만, 말씀 바로 앞 답에 보인 전 · 후 줄만 바뀐 것이라 승인으로 기록했습니다({small_amend.LOG_NAME} 에 「보인 고침 반영」 으로 남겼습니다). 끝 보고에 고친 줄을 그대로 적으십시오.")
    if recommended:
        print(f"알림: 「추천대로」 승인 말씀 뒤에 {fname} 이 고쳐져 있었습니다(추천을 반영한 것으로 보고 승인으로 기록했고 {small_amend.LOG_NAME} 에 「추천 반영」 으로 남겼습니다). 끝 보고에 반영한 곳을 그대로 적으십시오.")
    if a.target == "설계계획":  # 거절하지 않고 문제를 보이기만 한다(REQ-H05-18 · 22): 사용자가 승인한 계획을 AI 가 막아 세우지 않는다
        found = design_report(a)
        print("설계 결정 점검: " + ("문제 없음" if not found else f"문제 {len(found)}건(승인은 그대로 기록했습니다 · 고치면 다시 승인받아야 합니다)"))
        for msg in found:
            print(f"  - {msg}")
    if plan:  # 승인한 작업 계획의 사본을 남기고, 이전 승인본이 있으면 바뀐 곳만 보인다(REQ-H07-34 · 40 · 41)
        if not prev:  # 결함 13: 처음 승인한 초안 표가 지운 줄 대조의 기준이 된다(승인 전에 뺀 작업은 지운 줄로 세지 않음)
            import end_gate
            end_gate.record_tables(a.project, reset=True)
        kept = plan_copy_path(a.project, entry["판"])
        old_kept = plan_copy_path(a.project, prev["판"]) if prev else None
        if not os.path.exists(kept):
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            shutil.copyfile(p, kept)
        if old_kept and old_kept != kept and os.path.exists(old_kept):
            print("이전에 승인한 계획에서 바뀐 곳:")
            for line in plan_lines(*plan_changes(read_csv_rows(old_kept), read_csv_rows(p))):
                print("  " + line)
    return 0


def _approve_preview(a):
    """승인 도구를 미리 보기(dry)로 한 번 돌려 승인 때 거절될 곳을 모은다(아무것도 기록하지 않는다) → [(무엇이 문제, 어떻게 고치나)]."""
    buf, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = cmd_approve(argparse.Namespace(project=a.project, target=a.target, record="", budget="", bundle=False, dry=True))
    except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return [(e.why, e.how)]
    return [] if rc == 0 else [((buf.getvalue() + err.getvalue()).strip() or "승인 전 검사가 통과하지 못했습니다", "")]


def cmd_confirm_notes_gate(a):
    """H4: 작업 계획 · 기계용 명세 승인을 여쭙기 전에 「확정 전에 확인하실 것」 문안을 문서에서 채워 보이고, 승인 때 거절될 곳을 먼저 보인다(읽기만 한다)."""
    plan = a.target == PLAN_TARGET
    path = os.path.join(a.project, LEDGER_FILE if plan else TARGETS[a.target])
    if not os.path.exists(path):
        raise Stop(f"{os.path.basename(path)} 가 없습니다", "checklist 를 먼저 실행하거나 문서를 쓴 뒤 다시 부르십시오")
    changes = None
    if plan:
        entry = load_approvals(a).get(PLAN_TARGET)
        kept = plan_copy_path(a.project, entry["판"]) if entry else None
        if kept and os.path.exists(kept):
            changes = [ln for ln in plan_lines(*plan_changes(read_csv_rows(kept), read_csv_rows(path))) if ln != "바뀐 곳 없음"]
    lines = spec_confirm.plan_notes(a.project, changes) if plan else spec_confirm.machine_notes(a.project)
    found = _approve_preview(a)
    if found:
        print("먼저 고칠 곳(AI 가 문서를 고칩니다 · 사용자께 묻지 않습니다 · 고친 뒤 이 명령을 다시 불러 문제가 없는지 보고 나서 승인을 여쭙니다):")
        for why, how in found:
            print(f"- {why}" + (f"\n  고치는 길: {how}" if how else ""))
        print()
    for line in lines:
        print(line)
    return 1 if found else 0


def cmd_confirm_notes(a):
    """H2: 사용자께 사람용 명세 · 설계 계획 승인을 여쭙기 전에 보일 「확정 전에 확인하실 것」 문안을 문서에서 채워 낸다(읽기만 하고 아무것도 바꾸지 않는다)."""
    if a.target in (PLAN_TARGET, "기계용명세"):
        return cmd_confirm_notes_gate(a)
    lines = spec_confirm.notes(a.project, a.target)
    if not lines:
        raise Stop(f"{'사람용명세.md' if a.target == '사람용명세' else '설계계획.md'} 가 없습니다", "문서를 쓴 뒤 다시 부르십시오")
    found = spec_confirm.pending_problems(a.project, a.target)  # 승인 말씀을 받은 뒤에 문서를 고치면 사용자가 보지 못한 내용이 되어 다시 여쭙게 된다 — 그래서 여쭙기 전에 승인 때의 거절 항목을 미리 보인다
    if found:
        print("먼저 고칠 곳(AI 가 문서를 고칩니다 · 사용자께 묻지 않습니다 · 고친 뒤 이 명령을 다시 불러 문제가 없는지 보고 나서 승인을 여쭙니다):")
        for name, msg in found:
            print(f"- [{name}] {msg}")
        print()
    for line in lines:
        print(line)
    return 1 if found else 0


def cmd_carry(a):
    """G7a(REQ-H07-221 · 222): 승인한 설계 계획 · 작업 계획이 승인 뒤에 바뀌었을 때, 고친 곳이 기능 · 화면에 보이는 글 · 비용 · 결정 영역에 닿지 않는 그 밖의 고침이면(만들지 않은 AI 가 판정) 승인을 이어 둔다 — 사용자께 다시 묻지 않는다(본체 = core/approval_carry.py)."""
    try:
        for line in approval_carry.carry(a.project, a.target, sys.modules[__name__]):
            print(line)
    except approval_carry.Refused as e:
        raise Stop(e.why, e.how)
    return 0


def cmd_amend(a):
    """G6c: 승인된 문서(사람용명세 · 기계용명세 · 설계계획)의 작은 어긋남을 사용자 말씀 하나로 코드가 고친다 — 승인은 유지된다(본체 = core/small_amend.py)."""
    def content_check():  # 열쇠 바꾸기(2026-11-25): 말씀 없는 작은 고침은 고친 글로 내용 점검을 다시 돌린다 → 걸린 까닭 글(통과면 빈 글)
        label = small_amend.FILES[a.file][0]
        if a.file == "사람용명세.md":  # 2026-11-26: 말씀 없이 고친 사람용 명세는 승인 때와 같은 점검(작은 AI 판정 포함)을 고친 글로 다시 받는다
            with open(path_in(a, a.file), encoding="utf-8-sig", errors="replace", newline="") as f:
                found = idea_scope.human_checks(a.project, f.read().replace("\r\n", "\n"))
            return " · ".join(found)  # 기계용 명세 변환 검사는 원문 단위가 새 글로 바뀐 뒤(small_amend 의 기록)에야 맞으므로 여기서 돌리지 않는다 — 다시 옮길 요구는 고침 알림이 짚는다
        probe = argparse.Namespace(project=a.project, target=label, record="", budget="", bundle=False, dry=True)
        try:
            code = cmd_check(probe) if label == "기계용명세" else cmd_approve(probe)  # 기계용 명세는 변환 검사만(다른 AI 대조는 바뀐 줄만 다시 하라고 작은 고침이 따로 알린다)
        except Stop as e:  # 점검이 거절한 까닭을 글로 돌려준다(삼키지 않음 · small_amend 가 고친 글을 되돌리고 이 까닭을 보인다)
            return f"{e.args[0]}"
        return "" if code == 0 else "변환 검사가 통과하지 못했습니다(위에 적힌 문제)"
    try:
        for line in small_amend.apply(a.project, a.file, a.old, a.new, a.record, content_check):
            print(line)
    except small_amend.Refused as e:
        raise Stop(e.why, e.how)
    return 0


# shortcut: 문장 끝을 「. ! ? 뒤에 공백」으로만 가름(따옴표 속 문장 · 「예: A. B」 같은 말머리 · 줄임말의 점 뒤 공백은 잘못 가를 수 있음), 고칠 때 = 오분할이 실제 체크리스트에서 나올 때(3회차 이후)
def sentences(line):
    """한 줄을 문장으로 나눈다(체크리스트의 「원문 문장」 칸에서만 · 원문 단위 번호는 줄 단위 그대로 · REQ-H07-30)."""
    return [s for s in re.split(r"(?<=[.!?。])\s+", line.strip()) if s]


def write_checklist(a, ledger_rows):
    """체크리스트.csv: 요구 한 줄 · 요구 문장은 기계용 명세의 「문장」 그대로 · 원문 문장은 그 요구의 원문 단위 글을 이음 · 작업은 그 요구가 걸린 작업 ID 들(REQ-H07-108 · 109 · 115)."""
    units = {u["id"]: u["글"] for u in load(a, "원문단위.json", "split 을 먼저 실행하십시오").get("단위", [])}
    exempt = compress_plan.all_round_ids(a.project)
    with open(path_in(a, "체크리스트.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CHECKLIST_COLS)
        for r in load_spec(a).get("요구", []):
            mine = [t for t in ledger_rows if r.get("id") in split_ids(t.get("요구"))]
            extra = [" / ".join(dict.fromkeys(v for v in ((t.get(c) or "").strip() for t in mine) if v)) or "미정" for c in EXTRA_COLS]  # 요구에 걸린 작업들의 값(다르면 모두 · 없으면 미정)
            if r.get("id") in exempt and not mine:
                extra[0] = compress_plan.ALL_ROUNDS  # 회차 칸: 작업이 없는 규칙 요구(REQ-H07-111)
            w.writerow([r.get("id"), r.get("문장"), " / ".join(s for u in r.get("원문") or [] for s in sentences(units.get(u, ""))), " ".join(t.get("작업 ID") for t in mine), *extra])


def design_reapproved(plan, design):
    """설계 계획이 작업 계획 승인 뒤에 실제로 다시 승인되었는가: 설계 승인 시각이 작업 계획 승인 시각보다 뒤이거나(작은 고침은 시각 · 기록을 바꾸지 않는다), 같은 시각이면 승인 말씀이 작업 계획 승인 때의 설계 기록과 다르다.
    시각을 읽지 못하면 아니다(안전한 쪽 — 따라오지 않고 따로 승인받는다)."""
    try:
        started, redone = datetime.fromisoformat(str(plan.get("at"))), datetime.fromisoformat(str(design.get("at")))
    except ValueError as _err:  # 글 · 숫자 · 시각 바꾸기가 안 맞으면 정상 갈림길(고장 아님)
        if plan.get("at") and design.get("at"):  # 값이 아예 없는 것은 늘 있는 일이라 남기지 않고, 값이 있는데 읽히지 않는 것만 오류기록에 남긴다(REQ-H07-71)
            import error_log
            error_log.note_broken("spec_pipeline:design_reapproved", _err)
        return False  # 함수 설명대로 시각을 읽지 못하면 「아니다」 로 본다(따로 승인받는 안전한 쪽)
    if redone != started:
        return redone > started
    return plan.get("설계 기록") is not None and plan.get("설계 기록") != design.get("기록")


def follow_plan_approval(a):
    """G6e1(전체 과정 2 중-1): 설계 계획이 다시 승인된 뒤 체크리스트가 작업 장부를 다시 만들었을 때, 바뀐 것이 그 설계 고침에서 따라온 것뿐이고 사용자께 보였으면 작업 계획 승인도 새 장부로 함께 잠근다
    (본체 = core/relock.py). 그렇지 않으면 이유와 함께 따로 승인받으라고 알린다 → 알릴 글 목록(바뀐 것이 없으면 빈 목록)."""
    rec = load_approvals(a)
    plan, design = rec.get(PLAN_TARGET), rec.get("설계계획")
    ledger = path_in(a, LEDGER_FILE)
    if not plan or not design or not os.path.exists(ledger) or plan.get("판") == plan_version(ledger) or plan.get("설계 판") in (None, design.get("판")) or not design_reapproved(plan, design):
        return []  # 승인한 작업 계획이 없거나 · 장부가 그대로이거나 · 그 승인 뒤에 설계 계획이 실제로 다시 승인되지 않았으면(작은 고침으로 판만 바뀐 것은 다시 승인이 아니다) 따라올 것이 없다
    new_ver, kept = plan_version(ledger), plan_copy_path(a.project, plan["판"])
    how = ("`approve 작업계획` 을 말씀 없이 다시 불러 내용 점검으로 확정하십시오(사용자께 승인을 여쭙지 않습니다)." if design.get("스스로") else  # 열쇠 바꾸기: 설계 계획을 AI 점검 통과로 승인했으면 따라올 말씀이 없다
           "작업 계획을 사용자께 쉬운 말로 보이고 `approve 작업계획 --record <말씀>` 으로 따로 승인받으십시오.")
    heard = spoken_log.find_record(a.project, design.get("기록") or "")
    if not os.path.exists(kept) or not heard:
        return [f"작업 계획 승인은 이어지지 않습니다: 승인한 작업 계획의 사본이나 설계 승인 말씀을 찾지 못했습니다 — {how}"]
    said = heard[-1]
    ok, why, changed = relock.follow(read_csv_rows(kept), read_csv_rows(ledger), said["text"] + "\n" + spoken_log.before_of(a.project, said["n"]))
    if not ok:
        return [f"작업 계획 승인은 이어지지 않습니다: {why}. {how}"]
    # 글자 검사를 지났다 — 그 말씀이 이 고침을 알고 받아들인 말씀인지는 작은 AI 가 이 단계 전환에서 한 번 가른다(판정을 못 하면 따라오지 않고 따로 승인받는다 · 안전한 쪽)
    items = relock.claim_items(read_csv_rows(kept), read_csv_rows(ledger))
    if items:
        try:
            results = word_match.verify(a.project, [word_match.Claim("follow", said["n"], text) for _, text in items])
        except Exception as _err:  # 판정을 못 받으면 빈 결과로 두고 바로 아래에서 「확인하지 못해 이어지지 않는다」 로 거절한다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            results = []
        bad = [r for r in results if r.status == "no"]
        if bad:
            return ["작업 계획 승인은 이어지지 않습니다: 설계 계획 승인 말씀이 작업 장부의 이 고침을 알고 받아들인 말씀으로 보이지 않습니다("
                    + " · ".join(f"작업 {tid}" for (tid, _), r in zip(items, results) if r.status == "no") + f"). {how}"]
        if len(results) != len(items) or any(r.status != "ok" for r in results):
            return [f"작업 계획 승인은 이어지지 않습니다: 설계 승인 말씀이 작업 장부의 고침을 받아들인 말씀인지 작은 AI 판정으로 확인하지 못했습니다(확인하지 못하면 따라오지 않습니다). {how}"]
    now = datetime.now().isoformat(timespec="seconds")
    rec[PLAN_TARGET] = {"기록": design.get("기록"), "판": new_ver, "at": now, "설계 판": design.get("판"), "설계 기록": design.get("기록"), "따라온 승인": f"설계 계획 승인 말씀(말씀 {said['n']})에서 · 고친 작업 {' · '.join(changed) or '없음'}"}
    write_json(path_in(a, "승인.json"), rec)
    with open(path_in(a, APPROVAL_LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"대상": PLAN_TARGET, "판": new_ver, "기록": design.get("기록"), "at": now, "따라온 승인": "설계계획", "고친 작업": changed}, ensure_ascii=False) + "\n")
    copy = plan_copy_path(a.project, new_ver)
    if not os.path.exists(copy):
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        shutil.copyfile(ledger, copy)
    return [f"작업 계획 승인이 설계 계획 승인(말씀 {said['n']})을 따라 새 작업 장부(판 {new_ver})로 이어졌습니다(고친 작업 {' · '.join(changed) or '없음'} — 사용자께 보인 고침뿐입니다). "
            f"같은 계획을 한 번 더 승인받지 않아도 됩니다. {APPROVAL_LOG} 에 「따라온 승인」 으로 남겼습니다. 끝 보고에 따라온 고침을 그대로 적으십시오."]


def cmd_checklist(a):
    check_approved(a)
    check_no_conflict(a)
    ledger = path_in(a, "작업장부.csv")
    old = read_csv_rows(ledger) if os.path.exists(ledger) else []
    started = any(r.get("진행 상태") != "할 일" for r in old)  # 개발이 시작된 뒤에는 다시 만들지 않고 새 작업만 더한다(R1 상-1 · R2 중-A)
    ids =[r.get("id") for r in load_spec(a).get("요구", [])]
    tasks = list(csv.DictReader(io.StringIO(ledger_io.read_text(need(a, "작업배정.csv", "작업 배정표 「작업배정.csv」를 프로젝트 폴더에 두십시오")), newline="")))
    exempt = compress_plan.all_round_ids(a.project)  # 4회차 F2b T4-B072 REQ-H07-111: 「모든 회차 적용」 요구는 작업으로 세지 않는다
    problems, covered = [], set(exempt)
    for t in tasks:
        tid = t.get("작업 ID") or "(번호 없음)"
        rqs = (t.get("요구") or "").split()
        if tid in ids:  # 요구 번호와 작업 번호는 별도 개체(REQ-H05-07)
            problems.append(f"작업 ID {tid} 가 요구 번호와 같습니다(요구 번호와 작업 번호는 따로 둡니다)")
        if not rqs:
            problems.append(f"요구 칸이 빈 작업: {tid}")
        if (t.get("강제 정도") or "미정").strip() not in FORCE_LEVELS:
            problems.append(f"작업 {tid} 의 강제 정도 「{t.get('강제 정도')}」 는 허용되지 않습니다({' · '.join(FORCE_LEVELS)} 가운데 하나)")
        for rid in rqs:
            if rid in ids:
                covered.add(rid)
            else:
                problems.append(f"없는 요구 번호 {rid}: 작업 {tid}")
    for rid in ids:
        if rid not in covered:
            problems.append(f"어느 작업에도 없는 요구: {rid}")
    problems += work_plan.stage_lines(tasks)  # 3회차 E3 T3-B054 REQ-H07-11 · 07 · 104: 다섯 단계 이름 · 단계가 거꾸로 걸린 선행
    problems += [f"작업 계획 파일 「{n}」 이(가) 따로 있습니다(기능 영역이 달라도 전체 업무 계획은 작업배정.csv 하나입니다)" for n in work_plan.stray_plan_files(a.project)]  # REQ-H07-10
    if work_plan.flow_on(a.project):  # 3회차 E3 T3-B076 REQ-H07-125 ~ 130 · 150: 구현 차례(구현차례.json)를 사용자와 정한 기록이 체크리스트보다 앞서고, 모든 요구에 회차가 있어야 한다
        problems += work_plan.round_lines(a.project, tasks)
        problems += compress_plan.problems(a.project, load_spec(a).get("요구", []))  # 4회차 F2b T4-B072 REQ-H07-160 ~ 162: 체크리스트보다 앞서 요구 압축의 결과가 있고 세 수가 0 이며 요구 문장이 같다
        problems += compress_plan.task_lines(tasks, ids, exempt)  # REQ-H07-111 · 136 · 155
        none = [r for r in work_plan.requirements_without_round(tasks, ids) if r not in exempt]
        if none:
            problems.append(f"회차 없는 요구: {' · '.join(none)} (개발 전에 모든 요구를 회차에 배정합니다 · 작업배정.csv 의 회차 칸)")
    if problems:
        for line in problems:
            sys.stderr.write(f"- {line}\n")
        return refuse("작업 배정에 문제가 있어 작업장부.csv 를 만들지 않았습니다", "작업배정.csv 의 위 문제를 고친 뒤 checklist 를 다시 부르십시오")
    head = f"# 기계용명세 판 {sha12(path_in(a, '기계용명세.json'))} · 설계계획 판 {sha12(path_in(a, '설계계획.md'))}"
    new = [{"작업 ID": t.get("작업 ID"), "요구": t.get("요구"), "목적": t.get("목적"), "단계": t.get("단계"), "선행": t.get("선행"),
            "진행 상태": "할 일", "영향 범위": work_plan.with_test_folder(t.get("영향 범위")), **{c: (t.get(c) or "").strip() or "미정" for c in EXTRA_COLS}} for t in tasks]
    if not started:
        rows = new
    else:
        gone = sorted({r.get("작업 ID") for r in old} - {t.get("작업 ID") for t in tasks}) + \
            sorted({rid for r in old for rid in (r.get("요구") or "").split()} - set(ids))
        if gone:
            return refuse(f"지운 작업 · 요구가 있습니다: {', '.join(gone)}",
                          "개발이 시작된 뒤에는 장부의 작업 · 요구를 지우지 않습니다. 작업배정 · 명세에 되돌려 넣은 뒤 checklist 를 다시 부르십시오")
        kept = {r.get("작업 ID") for r in old}
        added = [r for r in new if r["작업 ID"] not in kept]
        moved, bundle = [], os.path.exists(path_in(a, "변경묶음.json"))  # 결함 12: 변경 묶음이 열려 있으면(사용자 말씀으로 여는 고침 길) 있던 줄의 요구 칸을 새 배정대로 옮긴다(진행 상태는 그대로)
        synced = []  # G6j 상-1: 있던 줄의 범위 칸이 새 배정과 시험 폴더 항목만 다르면 칸을 맞춘다(범위가 넓어진 것이 아니므로 작업 계획 승인은 그대로 · 프로그램 파일이 다르면 맞추지 않는다)
        for r in old:
            t = next((x for x in new if x["작업 ID"] == r.get("작업 ID")), None)
            if t is not None and (r.get("영향 범위") or "") != (t.get("영향 범위") or "") and work_plan.scope_tokens(work_plan.without_test_folder(r.get("영향 범위"))) == work_plan.scope_tokens(work_plan.without_test_folder(t.get("영향 범위"))):
                r["영향 범위"] = t["영향 범위"]
                synced.append(r["작업 ID"])
            if bundle and t is not None and (r.get("요구") or "").split() != (t.get("요구") or "").split():
                r["요구"] = t["요구"]
                moved.append(r["작업 ID"])
        if not added and not synced and not moved:
            return refuse("더할 작업이 없습니다(작업장부.csv 는 그대로 둡니다)", "새 작업을 작업배정.csv 에 적은 뒤 checklist 를 다시 부르십시오")
        rows = old + added
    with open(path_in(a, "작업장부.csv"), "w", encoding="utf-8-sig", newline="") as f:
        f.write(head + "\n")
        w = csv.writer(f, lineterminator="\n")
        w.writerow(LEDGER_COLS)
        for r in rows:
            w.writerow([r.get(c) for c in LEDGER_COLS])
    import end_gate  # K21: 도구가 쓴 작업 장부의 줄 목록 · 칸 이름을 도구 기록에 남긴다(지운 줄 · 머리 줄 고침 대조)
    end_gate.record_table(a.project, "작업장부.csv")
    write_checklist(a, rows)
    if started:
        if synced:
            print(f"작업 {' · '.join(synced)} 의 영향 범위 칸에 시험 폴더({work_plan.TEST_SCOPE})를 맞췄습니다(범위가 넓어진 것이 아니라서 작업 계획 승인은 그대로입니다).")
        if len(rows) > len(old):
            print(f"작업장부.csv 에 새 작업 {len(rows) - len(old)}개를 「할 일」로 더했습니다(기존 줄은 그대로).")
    else:
        print(f"작업장부.csv 를 만들었습니다(작업 {len(tasks)}개 · 모두 「할 일」).")
        for line in follow_plan_approval(a):  # G6e1: 설계 승인 뒤 다시 만든 장부 — 따라온 고침뿐이면 작업 계획 승인도 함께 잠근다
            print(line)
    return 0


def who_checks(req):
    """요구의 「확인 방법」으로 확인 주체와 나눈 까닭을 정한다: 사람 확인이 있으면 사람 체험, 아니면 AI 시험(REQ-H08-20 · 21)."""
    methods = req.get("확인 방법") if isinstance(req.get("확인 방법"), list) else []
    named = " · ".join(methods) or "적힌 것 없음"
    if "사람 확인" in methods:
        both = bool({"기계", "AI 시험"} & set(methods))  # 회차 끝 리뷰 1 중-7: 기계와 사람이 둘 다 든 요구는 사람 체험 하나로 끝내지 않는다 — progress.py verify 가 이 표지를 보고 두 결과를 따로 받는다
        return "사람 체험", f"확인 방법({named})에 사람 확인이 있어 사람이 체험" + (" · 기계 시험도 필요(기계 시험 통과와 사람 체험을 따로 받음)" if both else "")
    return "AI 시험", f"확인 방법({named})에 사람 확인이 없어 AI 가 시험"


def output_default(req):
    """verify-plan 이 산출물 칸을 처음 채우는 값: 요구의 확인 기준(무엇이 있으면 됐다고 보는지). 확인 기준이 없으면 빈 글(작업 시작이 막히고 progress.py verify-output 으로 채운다)."""
    return (req.get("확인 기준") or "").strip()


def level_of(req_id, tasks):
    """요구가 든 첫 작업 줄의 강제 정도(미정이면 빈 글) — 검증 계획의 강제 정도 칸을 처음 채우는 값(G10b TG10-04)."""
    for t in tasks:
        if req_id in split_ids(t.get("요구")):
            v = (t.get(LEVEL_COL) or "").strip()
            return "" if v == "미정" else v
    return ""


def blank_output_reqs(project, reqs):
    """G10b TG10-03 REQ-H07-264: 이 요구들 가운데 검증 계획의 산출물 칸이 빈 것(빈 글 · 자리표시)의 번호 목록.
    검증 계획이 없거나 · 산출물 칸이 아예 없거나 · 검증 계획에 그 요구 줄이 없으면 그 요구의 산출물은 빈 것이다(「칸이 생기기 전 프로젝트는 빈 목록」 예외를 없앰)."""
    path = os.path.join(project, "검증계획.csv")
    rows = read_csv_rows(path) if os.path.exists(path) else []
    by_req = {(r.get("요구 번호") or "").strip(): r for r in rows}
    return [q for q in reqs if q not in by_req or is_blank_output(by_req[q].get(OUTPUT_COL))]


def output_blank_text(tid, blank):
    """산출물 칸이 빈 요구가 든 작업의 시작을 막는 글(무엇이 · 왜)."""
    return (f"작업 {tid} 의 요구({' · '.join(blank)})에 「무엇이 있으면 됐다고 보는지」(산출물)가 적혀 있지 않아 이 작업을 시작하지 않습니다. "
            "무엇이 있으면 끝났다고 볼지 정하지 않고 만들기 시작하면, 다 만든 뒤에도 끝났는지 가릴 수 없습니다")


def output_blank_how():
    """산출물을 채우는 길(막는 글의 「무엇을 하면 되는지」)."""
    return ("요구마다 무엇이 있으면 됐다고 보는지(시험의 이름이나 사람이 볼 것)를 쉬운 말로 정해 python framework/core/progress.py verify-output <요구 번호> --output <글> 로 적은 뒤 다시 부르십시오. "
            "기계로 정할 수 없는 요구는 언제 누가 확인하는지(예: 「회차 끝에 사용자가 화면으로 봄」)를 적으면 됩니다")


def trial_way(req, tasks):
    """사람이 체험할 요구의 「써 보는 방법」: 어느 작업 단위(미정이면 작업)가 끝난 뒤 무엇을 해 보는지 — 해 볼 것은 요구의 확인 기준에서 옮긴다(REQ-H08-22)."""
    mine = [t for t in tasks if req.get("id") in split_ids(t.get("요구"))]
    units = list(dict.fromkeys(u for u in ((t.get("작업 단위") or "").strip() for t in mine) if u and u != "미정"))
    where = f"작업 단위 「{' · '.join(units)}」" if units else f"작업 {' · '.join(t.get('작업 ID') for t in mine)}" if mine else "만들기"
    todo = req.get("확인 기준") or (f"「{req.get('문장')}」 이 그대로 되는지 직접 써 보고 봅니다" if req.get("문장") else "확인 필요")  # 2026-11-22 REQ-H08-22: 확인 기준이 없어도 요구 문장으로 무엇을 해 볼지 적는다(판정 2026-11-21)
    return f"{where} 가 끝난 뒤 해 볼 것: {todo}"


def way_for(subject, req, tasks):
    return trial_way(req, tasks) if subject == "사람 체험" else ""


def cmd_verify_plan(a):
    check_approved(a)
    check_no_conflict(a)
    rows = read_csv_rows(need(a, "작업장부.csv", "checklist 를 먼저 실행하십시오"))
    plan = path_in(a, "검증계획.csv")
    old = read_csv_rows(plan) if os.path.exists(plan) else []
    started = any(r.get("진행 상태") != "할 일" for r in rows) or any((r.get("결과") or "").strip() for r in old)  # 개발이 시작된 뒤에는 다시 만들지 않고 새 요구만 더한다(R1 상-1 · R2 중-A)
    reqs = load_spec(a).get("요구", [])
    if started and not os.path.exists(plan):  # 더하기는 개발 전에 만든 검증계획.csv 에만 된다(없는 파일을 개발 뒤에 새로 만들지 않는다 · REQ-H08-24)
        return refuse("개발이 이미 시작되어 검증 계획을 새로 만들지 않습니다", "검증계획.csv 를 지우지 말고 두십시오(새 요구는 그 파일에 더합니다)")
    who = {r.get("id"): who_checks(r) for r in reqs}
    fresh = [[r.get("id"), r.get("문장"), "만들어질 프로그램", "요구 문장대로 동작하는지 직접 확인한다", "", *who[r.get("id")], way_for(who[r.get("id")][0], r, rows), "", "", "", output_default(r), level_of(r.get("id"), rows), "", "", ""] for r in reqs]
    if not started:
        edited = {r.get("요구 번호"): r for r in old if (r.get("고친 표시") or "").strip()}  # 고친 확인 주체는 다시 만들어도 지우지 않는다(REQ-H08-82)
        body = []
        for req, f in zip(reqs, fresh):
            e = edited.get(f[0])
            if e:
                f = [*f[:5], e.get("확인 주체") or f[5], e.get("나눈 까닭") or f[6], way_for(e.get("확인 주체"), req, rows), e.get("고친 표시"), e.get("옛 값") or "", e.get("고친 까닭") or "", *f[11:]]
            keep = {r.get("요구 번호"): r for r in old}.get(f[0]) or {}  # 도구로 채운 산출물 · 강제 정도는 다시 만들어도 지우지 않는다(G10b)
            f = [*f[:11], (keep.get(OUTPUT_COL) or "").strip() or f[11], (keep.get(LEVEL_COL) or "").strip() or f[12], *[(keep.get(c) or "").strip() for c in VERIFY_COLS[13:]]]  # G10c: 확인하는 때 · 고치는 방식 · 강제 수준도 지우지 않는다
            body.append(f)
    else:
        gone = sorted({r.get("요구 번호") for r in old} - {r.get("id") for r in reqs})
        if gone:
            return refuse(f"지운 요구가 있습니다: {', '.join(gone)}",
                          "개발이 시작된 뒤에는 검증 계획의 요구를 지우지 않습니다. 명세에 되돌려 넣은 뒤 verify-plan 을 다시 부르십시오")
        have = {r.get("요구 번호") for r in old}
        added = [f for f in fresh if f[0] not in have]
        if not added:
            return refuse("더할 요구가 없습니다(검증계획.csv 는 그대로 둡니다)", "새 요구를 명세에 적어 승인받은 뒤 verify-plan 을 다시 부르십시오")
        body = []
        for r in old:  # 새 두 칸이 비어 있던 옛 줄은 같은 규칙으로 채운다(다른 칸은 그대로)
            line = [r.get(c) for c in VERIFY_COLS]
            for i in (5, 6):
                line[i] = line[i] or who[r.get("요구 번호")][i - 5]
            mine = next(q for q in reqs if q.get("id") == r.get("요구 번호"))
            line[7] = line[7] or way_for(line[5], mine, rows)
            line[11] = (line[11] or "").strip() or output_default(mine)  # G10b: 칸이 생기기 전의 옛 줄도 같은 규칙으로 채운다(이미 적힌 값은 그대로)
            line[12] = (line[12] or "").strip() or level_of(r.get("요구 번호"), rows)
            body.append(line)
        body += added
    import end_gate  # K19 REQ-H07-259: 도구가 검증 계획에 적은 칸을 도구 기록에 남긴다(저장 때 명령 창으로 고친 칸과 가림)
    changed = end_gate.plan_changes(plan, [dict(zip(VERIFY_COLS, line)) for line in body])
    with open(plan, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(VERIFY_COLS)
        w.writerows(body)
    end_gate.record_plan_cells(a.project, changed)
    end_gate.record_table(a.project, "검증계획.csv")
    if started:
        print(f"검증계획.csv 에 새 요구 {len(body) - len(old)}개를 빈 결과로 더했습니다(기존 줄은 그대로).")
    else:
        print("검증계획.csv 를 만들었습니다(요구마다 한 줄 · 확인 대상 = 만들어질 프로그램).")
    return 0


def cmd_verify_plan_edit(a):
    """검증 계획의 확인 주체를 고친다: 고쳤다는 표시와 옛 값을 남기고(REQ-H08-82), 원래 있던 확인을 빼는 고침은 --why(까닭)가 있어야 한다(REQ-H08-83)."""
    check_approved(a)
    check_no_conflict(a)
    plan = need(a, "검증계획.csv", "verify-plan 을 먼저 실행하십시오")
    rows, ledger = read_csv_rows(plan), read_csv_rows(need(a, LEDGER_FILE, "checklist 를 먼저 실행하십시오"))
    row = next((r for r in rows if r.get("요구 번호") == a.req), None)
    req = next((r for r in load_spec(a).get("요구", []) if r.get("id") == a.req), None)
    if row is None or req is None:
        raise Stop(f"요구 번호 {a.req} 가 검증계획.csv 나 기계용명세.json 에 없습니다", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    if a.subject not in SUBJECTS:
        raise Stop(f"확인 주체 「{a.subject}」 는 허용되지 않습니다", "AI 시험 · 사람 체험 가운데 하나로 다시 부르십시오")
    old = row.get("확인 주체") or ""
    if a.subject == old:
        raise Stop(f"{a.req} 의 확인 주체는 이미 「{old}」 입니다", "고칠 값이 다른지 확인한 뒤 다시 부르십시오")
    methods = req.get("확인 방법") if isinstance(req.get("확인 방법"), list) else []
    dropped = [m for m in methods if m in COVERS.get(old, ()) and m not in COVERS[a.subject]]  # 옛 확인 주체가 맡던 확인 가운데 새 확인 주체가 맡지 않는 것
    if dropped and not a.why.strip():
        raise Stop(f"{a.req} 의 확인 주체를 「{old}」에서 「{a.subject}」로 고치면 원래 있던 확인({' · '.join(dropped)})이 빠집니다 · 까닭이 없습니다",
                   "빼는 까닭을 사용자께 여쭙고 --why 에 적어 다시 부르십시오(까닭 없이 확인을 빼지 않습니다)")
    row["확인 주체"] = a.subject
    row["나눈 까닭"] = who_checks(req)[1] if a.subject == "사람 체험" and "사람 확인" in methods else f"확인 주체를 「{a.subject}」로 고침(검증 계획 고치기)"  # E6c 리뷰 2 중-4: 옛 「기계 시험도 필요」 표지를 새 확인 주체에 맞게 다시 쓴다
    row["써 보는 방법"] = way_for(a.subject, req, ledger)
    row["고친 표시"] = f"고침 · {datetime.now().isoformat(timespec='seconds')}"
    row["옛 값"] = f"{row.get('옛 값')} → {old}" if row.get("옛 값") else old
    if a.why.strip():
        row["고친 까닭"] = f"{row.get('고친 까닭')} / {a.why}" if row.get("고친 까닭") else a.why
    import end_gate  # K19 REQ-H07-259: 확인 주체를 고친 칸도 도구가 적은 것으로 남긴다
    new_rows = [{c: r.get(c) or "" for c in VERIFY_COLS} for r in rows]
    changed = end_gate.plan_changes(plan, new_rows)
    with open(plan, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=VERIFY_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(new_rows)
    end_gate.record_plan_cells(a.project, changed)
    end_gate.record_table(a.project, "검증계획.csv")
    print(f"{a.req} 의 확인 주체를 「{old}」에서 「{a.subject}」로 고쳤습니다(고친 표시와 옛 값을 검증계획.csv 에 남겼습니다).")
    return 0


def approval_problems(a):
    """세 승인(기계용 명세 · 설계 계획 · 작업 계획)이 지금 파일 그대로인지: 어긋난 것을 말하는 글 목록(없으면 빈 목록)."""
    rec = load_approvals(a)
    human = path_in(a, "사람용명세.md")
    human_ver = sha12(human) if os.path.exists(human) else None
    out = []
    for label, name, fname, ver in (("기계용 명세", "기계용명세", "기계용명세.json", sha12), ("설계 계획", "설계계획", "설계계획.md", sha12),
                                     ("작업 계획", PLAN_TARGET, LEDGER_FILE, plan_version)):
        p, entry = path_in(a, fname), rec.get(name)
        if entry is None:
            out.append(f"{label} 승인이 없습니다")
        elif not os.path.exists(p) or entry.get("판") != ver(p):
            out.append(f"{label}이 승인 뒤에 바뀌었습니다")
        elif name == "기계용명세" and entry.get("사람용명세판") != human_ver:
            out.append("사람용 명세가 기계용 명세 승인 뒤에 바뀌었습니다")
    return out + spec_review.live_constraint_problems(a.project) + tech_decision.gate_problems(a.project)  # G12a REQ-H04-05: 승인한 제약이 지워졌으면 개발 준비도 지나지 못한다 · 3회차 E2 T3-B003 REQ-H01-14 · 15: 승인 전인 기술 결정 · 다섯 영역 결정을 승인할 것으로 안 보인 설계 계획


def find_cycles(nodes, preds):
    """선행 그래프의 순환 수(서로 돌고 도는 작업 묶음 또는 자기 자신을 선행으로 둔 작업 하나가 1)."""
    index, low, stack, on, found = {}, {}, [], set(), []

    def walk(n):
        index[n] = low[n] = len(index)
        stack.append(n)
        on.add(n)
        for m in preds[n]:
            if m not in index:
                walk(m)
                low[n] = min(low[n], low[m])
            elif m in on:
                low[n] = min(low[n], index[m])
        if low[n] == index[n]:
            group = set()
            while True:
                m = stack.pop()
                on.discard(m)
                group.add(m)
                if m == n:
                    break
            if len(group) > 1 or n in preds[n]:
                found.append(group)
    for n in nodes:
        if n not in index:
            walk(n)
    return len(found)


def layers_of(nodes, preds):
    """위상 정렬을 층으로: 같은 층의 작업은 서로 선행이 아니라 동시에 해도 된다. 순환이 있으면 닿을 수 없는 작업은 층에 못 든다."""
    left, layers = list(nodes), []
    while left:
        layer = [n for n in left if not (preds[n] & set(left))]
        if not layer:
            break
        layers.append(layer)
        left = [n for n in left if n not in layer]
    return layers, left


# shortcut: 영향 범위 겹침은 칸에 적힌 경로 조각이 글자까지 같거나 한쪽이 다른 쪽 폴더일 때만 봄(`app.py` 와 `src/app.py` 는 같은 파일이어도 못 알아봄 · 칸이 비었거나 미정이면 못 봄), 고칠 때 = 영향 범위 표기를 기계가 정해야 할 때(3회차 끝 리뷰)
def in_git_repo(project):
    """프로젝트 폴더가 git 작업 트리 안인가(repo_guard 의 저장 · 합치기 관문이 보는 것과 같은 기준)."""
    try:
        r = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=project, capture_output=True)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:in_git_repo", _err, project)
        return False  # git 을 부를 수 없으면 git 작업 트리가 아닌 것으로 본다(False)
    return r.returncode == 0 and r.stdout.strip() == b"true"


def git_problem(project):
    """개발 준비 관문이 git 때문에 막는 까닭 → (무엇이 · 무엇을 하면 되는지) 글 둘, 막을 것이 없으면 None. 승인을 받은 뒤의 ready 와 승인 전의 ready --check 가 이 함수 하나를 부른다(G6e1)."""
    if shutil.which("git") is None:  # 2회차 마감 2회째 중-4: git 이 이 PC 에 없으면 「저장소가 아닙니다」 가 아니라 설치가 먼저다(안내대로 git init 을 불러도 할 수 없다)
        return ("git 이 설치되어 있지 않습니다. 저장 · 합치기 관문이 git 을 쓰므로 개발 준비 관문을 지날 수 없습니다",
                "사용자께 git 이 필요하다고 쉬운 말로 알리고 설치를 도와 드립니다(Windows 는 `winget install --id Git.Git -e` 로 설치하고, 설치 뒤에는 Claude Code 를 닫았다 다시 열어야 합니다). "
                "설치되기 전에도 구상 · 명세 · 작업 계획 단계는 계속할 수 있고 코드만 쓰지 못합니다.",
                "git 이 설치되어 있지 않습니다(사용자께 git 설치가 필요하다고 알립니다)")
    if not in_git_repo(project):  # REQ-H07-74(마감 리뷰 1): 저장소가 아니면 저장 · 합치기 관문이 아무것도 막지 못하므로 개발 준비를 지나기 전에 만들게 한다
        return ("이 프로젝트 폴더는 git 저장소가 아니라 개발 준비 관문을 지날 수 없습니다(만드는 일은 기본 판과 떼어 둔 작업 공간에서 하고, 저장과 합치기를 관문이 지킵니다)",
                "프로젝트 폴더에서 `git init -b main` 을 한 번 부른 뒤 ready 를 다시 부르십시오(git 이 처음이면 `git config user.name AI` · `git config user.email framework@example.invalid` 처럼 자리표시 값으로 한 번 정합니다(사용자의 실제 이름 · 주소는 묻지 않고 적지 않습니다) · 묶지 말고 한 줄에 하나씩 따로 부릅니다). "
                + ("작업 공간 열기 · 올리기 · 저장은 이 단계에서 막히므로 지금 하지 않습니다(개발 단계로 넘어간 뒤에 합니다). " if stage_guard.before_development(project) else
                   "그다음 첫 저장은 이 순서로 합니다(관문을 거쳐 실제로 걸어 본 순서): ① 작업 공간을 엽니다(`git switch -c 작업/<작업 번호>`) → ② 저장할 파일을 `git add <파일>` 로 하나씩 올립니다(`git add .` 는 막힙니다) → "
                "③ 올린 뒤에 `progress.py test-run` 으로 시험 통과 기록을 남깁니다(올리기 전에 돌린 기록은 올린 내용과 맞지 않습니다) → ④ `git commit -m \"<작업 번호> <요구 번호> — <한 줄>\"`. "
                "기본 판(`main`)은 첫 저장에는 아직 없습니다 — 작업 결과를 기본 판에 들이려면 실행 기록(`progress.py run-log`)을 남긴 뒤 `git branch main` 으로 만듭니다."),
                "프로젝트 폴더가 git 저장소가 아닙니다(`git init -b main` 을 한 번 부르면 됩니다 · 개발 준비 관문이 저장소를 요구합니다)")
    return None


def development_gate_problems(a):
    """승인 뒤 개발 준비 관문이 승인과 상관없이 막는 항목의 글 목록: git 저장소 · 승인 전인 기술 결정 · 작은 조각 확인 · 설계 결정 점검 · 위험 다시 짚기.
    ready --check(승인을 여쭙기 전)도 이 함수를 그대로 불러, 승인을 받은 뒤에야 처음 드러나는 관문 항목이 없게 한다(G6e1 · 전체 과정 2 중-2)."""
    gp = git_problem(a.project)
    return ([gp[2]] if gp else []) + tech_decision.gate_problems(a.project)


def cmd_ready(a):
    check = bool(getattr(a, "check", False))  # G6b 중-4: --check = 승인을 받기 전의 미리 보기(승인 검사를 건너뛰고 개발준비.json 을 쓰지도 지우지도 않는다) · G6e1: git · 기술 결정 · 작은 조각 확인은 이 미리 보기도 센다
    gp = git_problem(a.project)
    if gp and not check:
        return refuse(gp[0], gp[1])
    spec = load_spec(a)
    req_ids = [r.get("id") for r in spec.get("요구", [])]
    ledger = need(a, LEDGER_FILE, "checklist 를 먼저 실행하십시오")
    tasks = read_csv_rows(ledger)
    ids = [t.get("작업 ID") for t in tasks]
    nodes = list(dict.fromkeys(ids))
    preds = {n: set() for n in nodes}
    dangling = set()
    for t in tasks:
        for p in split_ids(t.get("선행")):
            if p in preds:
                preds[t.get("작업 ID")].add(p)
            else:
                dangling.add(p)
    entry = load_approvals(a).get(PLAN_TARGET)  # 승인한 계획에서는 작업이 있었는데 지금은 없는 요구(REQ-H07-34): 승인본 사본이 없으면 견줄 것이 없어 0
    kept = plan_copy_path(a.project, entry["판"]) if entry else None
    lost = plan_changes(read_csv_rows(kept), tasks)[3] if kept and os.path.exists(kept) else []
    plan_file = path_in(a, "검증계획.csv")
    verified = {r.get("요구 번호") for r in read_csv_rows(plan_file)} if os.path.exists(plan_file) else set()
    covered = {rid: sorted({t.get("작업 ID") for t in tasks if rid in split_ids(t.get("요구"))}) for rid in req_ids}
    stage_bad, stage_inverted = work_plan.stage_problems(tasks)
    exempt = compress_plan.all_round_ids(a.project)  # 4회차 F2b T4-B072 REQ-H07-111: 「모든 회차 적용」 요구는 작업으로 세지 않는다
    counts = [("작업 없는 요구", sum(1 for rid, v in covered.items() if not v and rid not in exempt)),
              ("요구와 이어지지 않은 작업", sum(1 for t in tasks if not split_ids(t.get("요구")) or any(r not in req_ids for r in split_ids(t.get("요구"))))),
              ("순환", find_cycles(nodes, preds)),
              ("중복", len({i for i in ids if ids.count(i) > 1})),
              ("없는 선행 작업", len(dangling)),
              ("단계 없는 작업", sum(1 for t in tasks if not (t.get("단계") or "").strip())),
              ("검증 계획 없는 요구", sum(1 for rid in req_ids if rid not in verified)),
              ("잃은 요구", len(lost)), ("풀리지 않은 부딪힘", len([c for c in read_conflicts(a.project) if c.get("풂") is None])),  # 4회차 F2b T4-B006 REQ-H01-19: 사용자와 풀기 전에는 개발 준비를 지나지 않는다
              ("제외한 기능이 든 계획", len(idea_hold.excluded_in_plan(a.project))),  # 3회차 E1 T3-B028 REQ-H03-44
              ("허용되지 않은 단계", len(stage_bad)), ("거꾸로 걸린 선행", len(stage_inverted)), ("흩어진 작업 계획 파일", len(work_plan.stray_plan_files(a.project)))]  # 3회차 E3 T3-B054 REQ-H07-11 · 10
    unit_rows = work_plan.unit_table(a.project)  # 3회차 E3 T3-B055 REQ-H07-12 · 14 ~ 17 · 38: 기능 작업 단위마다 설명 표 한 줄(구현 차례를 적은 프로젝트는 거절 · 옛 꼴은 알림만)
    unit_msgs = work_plan.unit_lines(unit_rows, tasks, work_plan.decision_rows(a.project))
    strict_flow = work_plan.flow_on(a.project)
    no_round = [r for r in work_plan.requirements_without_round(tasks, req_ids) if r not in exempt]  # 3회차 E3 T3-B076 REQ-H07-128(꼭): 개발을 시작하기 전에 회차가 없는 요구가 하나도 없음을 센다
    round_msgs = work_plan.round_lines(a.project, tasks) if strict_flow else []
    plan_msgs = []
    if strict_flow:  # 4회차 F2b T4-B072 · B081 · B082: 요구 압축 · 배정 규칙 · 기반 단계 · 예산(미룬 요구는 계획에 남김)
        plan_msgs = [*compress_plan.problems(a.project, spec.get("요구", [])), *compress_plan.task_lines(tasks, req_ids, exempt),
                     *compress_plan.budget_problems(a.project, req_ids, tasks, plan_version(ledger))]
        counts += [("작업 단위 설명 문제", len(unit_msgs)), ("구현 차례 문제", len(round_msgs)), ("회차 없는 요구", len(no_round)), ("작업 단위 없는 기능 작업", len(work_plan.blank_unit_tasks(tasks))),
                   ("요구 압축 · 배정 · 예산 문제", len(plan_msgs))]
    late_blocked = work_plan.deferred_without_early(tasks) if strict_flow else []  # K4(REQ-H07-42 ·  통제 요구): 3회차 규칙을 거는 프로젝트는 오류 · 보안 · 무결성 일을 뒤 단계로만 미룬 계획을 개발 준비 · 계획 승인에서 막는다(옛 꼴은 아래 알림만)
    if strict_flow:
        counts.append(("뒤 단계로 미룬 오류 · 보안 · 무결성 작업", len(late_blocked)))
    for name, n in counts:
        print(f"{name}: {n}")
    if late_blocked:
        print(f"  - 오류 · 보안 · 무결성을 다루는 작업({' · '.join(late_blocked)})이 다듬기 · 업그레이드 단계에만 있습니다 — 이 일은 처음 필요한 작업 단위에서 함께 다뤄야 하고 나중에 다듬는 단계로 몰아 미루지 않습니다. "
              "그 작업의 단계를 준비 · 기반 · 기능 가운데 처음 필요한 단계로 옮기거나, 앞 단계에 같은 일(오류 · 보안 · 무결성)을 다루는 작업을 따로 두십시오(마지막 점검 작업은 다듬기에 남겨도 됩니다)")
    for msg in [*(unit_msgs if strict_flow else []), *round_msgs, *plan_msgs]:
        print(f"  - {msg}")
    if strict_flow:  # 알림만(REQ-H07-135 · 154): 작업이 요구보다 많으면 묶지 않은 계획일 수 있고 · 공통 낱말이 든 작업이 기반 단계 밖에 있으면 기반이 아닌지 본다
        shown = [r for r in req_ids if r not in exempt]
        print(f"작업 수 {len(tasks)} · 요구 수 {len(shown)}" + (" (알림: 작업이 요구보다 많거나 같습니다 · 요구를 묶어 작업을 줄일 수 있는지 봅니다 · 개발을 막지는 않습니다)" if len(tasks) >= len(shown) else ""))
        notice = compress_plan.support_notice(tasks)
        print(f"기반 단계 밖의 공통 일(알림): {len(notice)}" + (f" ({' · '.join(notice)}) · 여러 기능이 함께 쓰는 기술 기반이면 기반 단계로 옮깁니다 · 개발을 막지는 않습니다" if notice else ""))
    if strict_flow and no_round:
        print(f"  - 회차 없는 요구: {' · '.join(no_round)}")
    if not strict_flow:
        print(f"회차 없는 요구(알림): {len(no_round)}  (개발 전에 모든 요구를 회차에 배정합니다 · 구현 차례를 적은 프로젝트에서는 거절합니다)")
        print(f"작업 단위 없는 기능 작업(알림): {len(work_plan.blank_unit_tasks(tasks))}  (기능 작업마다 작업 단위를 적습니다 · 구현 차례를 적은 프로젝트에서는 거절합니다)")
        print(f"작업 단위 설명 없는 단위(알림): {len(work_plan.missing_units(unit_rows, tasks))}  (기능 작업 단위마다 {work_plan.UNIT_FILE} 에 설명 줄이 있어야 합니다 · 구현 차례를 적은 프로젝트에서는 거절합니다)")
    undecided = sum(1 for t in tasks if any((t.get(c) or "미정").strip() == "미정" for c in EXTRA_COLS))  # 알림만(거절하지 않음 · REQ-H07-134 · 138)
    print(f"미정 칸이 있는 작업(알림): {undecided}  (회차 · 작업 단위 · 이야기 · 강제 정도 가운데 비었거나 미정인 칸이 있는 작업 · 개발을 막지는 않습니다)")
    late = work_plan.deferred_must_early(tasks)  # 알림만(REQ-H07-42): 오류 · 보안 · 무결성을 다루는 일은 처음 필요한 작업 단위에서 함께 다루고 뒤 단계로 몰아 미루지 않는다
    if not strict_flow:  # K4: 3회차 규칙을 거는 프로젝트는 위 숫자(뒤 단계로 미룬 오류 · 보안 · 무결성 작업)가 막으므로 알림 줄을 따로 내지 않는다
        print(f"뒤 단계로 미룬 오류 · 보안 · 무결성 일(알림): {len(late)}" + (f" ({' · '.join(late)}) · 처음 필요한 작업 단위에서 함께 다루도록 단계를 앞으로 옮길지 봅니다 · 개발을 막지는 않습니다" if late else ""))
    done = sum(1 for v in covered.values() if v)
    print(f"덮음 표(요구별 작업 수) · 덮인 비율: {round(100 * done / max(len(req_ids), 1))}% ({done}/{len(req_ids)})")
    for rid, v in covered.items():
        print(f"  {rid}: 작업 {len(v)}개" + (f" ({' · '.join(v)})" if v else ""))
    layers, stuck = layers_of(nodes, preds)
    print("순서: " + (" → ".join(" · ".join(layer) for layer in layers) if layers else "계산하지 못했습니다") +
          (f" (순환에 걸려 순서를 못 정한 작업: {' · '.join(stuck)})" if stuck else ""))
    scope_of = {t.get("작업 ID"): t.get("영향 범위") for t in tasks}  # 3회차 E3 T3-B054 REQ-H07-13 · 104: 같은 파일을 고치는 작업은 서로 선행이 아니어도 동시에 해도 됨에 넣지 않는다
    free, clash = [], []
    for layer in layers:
        alone, pairs = work_plan.split_layer(layer, scope_of)
        if len(alone) > 1:
            free.append(alone)
        clash += pairs
    print("동시에 해도 됨: " + (" / ".join(" · ".join(group) for group in free) if free else "없음") + " (선행 관계와 영향 범위 겹침을 본 것입니다)")
    print("순서를 정해야 할 후보: " + (" / ".join(f"{x} · {y}" for x, y in clash) if clash else "없음") + " (같은 파일을 고칠 수 있는데 먼저 끝날 일이 적혀 있지 않은 작업 쌍 · 선행을 적거나 영향 범위를 고칩니다 · 개발을 막지는 않습니다)")
    problems = (development_gate_problems(a) if check else approval_problems(a)) + [f"{name} {n}" for name, n in counts if n]  # 승인 뒤 관문(approval_problems)이 부르는 기술 결정 · 작은 조각 확인 · 설계 점검을 미리 보기도 같은 함수로 센다(G6e1)
    ready = path_in(a, READY_FILE)
    if check:
        confirm = plan_confirm_preview(a.project)
        for msg in confirm:
            print(f"  - 작업 계획 확정 지점: {msg}")
        problems += [f"작업 계획 확정 지점 문제 {len(confirm)}"] if confirm else []
        if problems:
            return refuse("승인을 여쭙기 전에 고칠 것이 있습니다: " + " · ".join(problems),
                          "위 숫자가 모두 0 이 되게 작업배정.csv · 작업단위설명.csv · 명세 · 검증 계획을 고쳐 checklist · verify-plan · budget 을 다시 하고, `ready --check` 를 다시 불러 모두 0 이 된 다음에 사용자께 작업 계획을 쉬운 말로 보이십시오. "
                          "(사용자께 보인 뒤에 칸을 고치면 사용자가 같은 계획을 한 번 더 승인해야 합니다)")
        print("승인을 여쭈어도 됩니다: 개발 준비 관문의 계획 쪽 검사가 모두 0 입니다(승인을 받은 뒤 `ready` 를 부르면 git · 승인 판까지 보고 개발 준비를 지납니다).")
        return 0
    if problems:
        if os.path.exists(ready):
            os.remove(ready)
        return refuse("개발 준비 관문을 지나지 못했습니다: " + " · ".join(problems),
                      "위 숫자가 모두 0 이 되게 작업배정.csv · 명세 · 검증 계획을 고쳐 checklist · verify-plan 을 다시 하고, 작업 계획 승인이 없거나 바뀌었으면 "
                      f"사용자께 작업 계획을 쉬운 말로 보이고 approve 작업계획 --record <말씀> 으로 승인받은 뒤 ready 를 다시 부르십시오. {ASK_RULE} "
                      "다만 작업 장부가 승인 뒤에 바뀐 것이고 그 고침이 기능 · 화면에 보이는 글 · 비용 · 결정 영역을 바꾸지 않는(작업 범위 · 차례 · 표기) 것이면 사용자께 다시 묻지 말고 `carry 작업계획` 으로 승인을 이어 둔 뒤 ready 를 다시 부릅니다.")
    write_json(ready, {"기계용명세 판": sha12(path_in(a, "기계용명세.json")), "설계계획 판": sha12(path_in(a, "설계계획.md")),
                       "작업계획 구조 판": plan_version(ledger), "검증계획 요구 번호": sorted(verified), "at": datetime.now().isoformat(timespec="seconds")})
    print("개발 준비 관문을 지났습니다(개발준비.json 을 썼습니다). 이제 작업을 진행 중으로 옮길 수 있습니다.")
    return 0


def cmd_unit_report(a):
    """작업 단위 하나의 설명(만들 것 · 만드는 방법 · 동작 방식 · 써 보는 방법 · 이 작업 단위만 쓸 때 · 승인할 것)을 보인다. --deeper 는 이어진 요구 · 작업 · 기술의 까닭을 더한다(승인할 것은 늘지 않는다 · 3회차 E3 T3-B055 REQ-H07-38 · 19 · 20)."""
    rows = work_plan.unit_table(a.project)
    if rows is None:
        raise Stop(f"{work_plan.UNIT_FILE} 이 없습니다", f"기능 작업 단위마다 설명 줄을 {work_plan.UNIT_FILE} 에 쓴 뒤 다시 부르십시오(칸 = {' · '.join(work_plan.UNIT_COLS)})")
    row = next((r for r in rows if (r.get("작업 단위") or "").strip() == a.unit), None)
    if row is None:
        raise Stop(f"작업 단위 「{a.unit}」 의 설명 줄이 없습니다", "설명 표에 있는 작업 단위: " + (" · ".join((r.get("작업 단위") or "").strip() for r in rows) or "없음"))
    tasks = [t for t in read_csv_rows(need(a, LEDGER_FILE, "checklist 를 먼저 실행하십시오")) if (t.get("작업 단위") or "").strip() == a.unit]
    reqs = {r.get("id"): r for r in load_spec(a).get("요구", [])}
    sys.stdout.write(work_plan.unit_report_text(row, tasks, reqs, work_plan.decision_rows(a.project), a.deeper))
    return 0


def cmd_round_plan(a):
    """사용자와 정한 구현 차례(구현차례.json)를 확인한다: 이야기 출처 · 회차마다 써 볼 것 · 들일 시간 · 말씀 · (작업 배정이 있으면) 회차마다 남은 이야기의 요소 · 회차 없는 요구 · 채워 뺀 이야기의 기록(3회차 E3 T3-B076 REQ-H07-125 ~ 130 · 150)."""
    data, err = work_plan.load_round(a.project)
    if data is None:
        raise Stop(err, f"사용자와 함께 정한 이야기 목록 · 무엇부터 · 회차마다 써 볼 것 · 들일 시간 · 묶는 기준을 {work_plan.ROUND_FILE} 에 적은 뒤 다시 부르십시오(칸 이름은 지침의 「구현 차례」 절)")
    found = work_plan.round_file_lines(a.project, data)
    source = LEDGER_FILE if os.path.exists(path_in(a, LEDGER_FILE)) else "작업배정.csv"
    tasks = read_csv_rows(path_in(a, source)) if os.path.exists(path_in(a, source)) else []
    note = "작업 배정의 회차는 아직 보지 않았습니다(배정을 적은 뒤 다시 부르거나 checklist 가 봅니다)"
    if work_plan.assignment_started(tasks):
        found += work_plan.round_ledger_lines(a.project, data, tasks)
        try:
            ids = [r.get("id") for r in load_spec(a).get("요구", [])]
        except Stop as _err:  # 기계용 명세를 못 읽으면 번호 목록을 비워 둔다(부르는 쪽이 없음으로 알린다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("spec_pipeline:cmd_round_plan", _err)
            ids = []
        none = work_plan.requirements_without_round(tasks, ids)
        if none:
            found.append(f"회차 없는 요구: {' · '.join(none)}")
        note = f"작업 배정({source})의 회차 · 이야기까지 맞춰 봤습니다"
    if found:
        for line in found:
            sys.stderr.write(f"- {line}\n")
        return refuse(f"구현 차례에 문제가 {len(found)}개 있습니다", f"{work_plan.ROUND_FILE} 이나 작업 배정을 고친 뒤 round-plan 을 다시 부르십시오(말씀은 받은 그대로 적습니다)")
    print(f"구현 차례를 확인했습니다 — {work_plan.round_summary(data)}. {note}.")
    if not str(data.get("말씀") or "").strip():  # 멈춤 기준(2026-11-26): 말씀 없이 AI 가 정한 차례는 여쭙지 않고 드러낸다
        print("AI 가 정한 것: 구현 차례(회차 · 들일 시간)는 사용자 말씀 없이 AI 가 정했습니다 — 답의 「AI 가 정한 것」 에 그 내용과 까닭을 적습니다(사용자께 승인을 여쭙지 않습니다).")
    return 0


def plan_confirm_preview(project):
    """작업 계획을 승인하기 전의 ready --check 가 approve 작업계획 의 확정 지점 항목도 함께 센다(2026-11-24 Codex 전용화: 미리 보기가 통과해도 승인에서 새로 걸림).
    작은 AI 를 부르는 항목(작업-9)은 미리 보기마다 부르지 않는다 — 그 항목은 `confirm-notes 작업계획` 이 본다."""
    if not work_plan.flow_on(project) or PLAN_TARGET in (_read_json_or_empty(os.path.join(project, "승인.json"))):
        return []
    fresh = plan_report_fresh(project)
    return [f"[{name}] {msg}" for name, _, fn in spec_confirm.PLAN_ITEMS if name != "작업-9" for msg in fn(project, fresh)]


def _read_json_or_empty(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as _err:  # 승인 기록이 없거나 깨졌으면 승인 전으로 본다(미리 보기만 늘어난다 · 승인 자체는 load_approvals 가 따로 막는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_pipeline:_read_json_or_empty", _err)
        return {}


def plan_report_fresh(project):
    """지금 구현 차례 · 작업 장부로 만든 계획 전체 보기 글 → (글 또는 None, 문제 글 목록). plan-report 와 작업 계획 승인 확인(H4)이 같은 글을 쓴다."""
    path = os.path.join(project, LEDGER_FILE)
    if not os.path.exists(path):
        return None, [f"{LEDGER_FILE} 이 없습니다"]
    tasks = read_csv_rows(path)
    data, err = work_plan.load_round(project)
    found = [err] if data is None else work_plan.round_lines(project, tasks)
    if found:
        return None, found
    ids = list(dict.fromkeys(t.get("작업 ID") for t in tasks))
    preds = {n: set() for n in ids}
    for t in tasks:
        preds[t.get("작업 ID")] |= {p for p in split_ids(t.get("선행")) if p in preds}
    layers, _ = layers_of(ids, preds)
    scope_of = {t.get("작업 ID"): t.get("영향 범위") for t in tasks}
    free = [alone for alone, _ in (work_plan.split_layer(layer, scope_of) for layer in layers) if len(alone) > 1]
    return work_plan.plan_report_text(data, " / ".join(" · ".join(group) for group in free) or "없음"), []


def cmd_plan_report(a):
    """계획 전체를 한눈에 보이는 글(이 순서로 정한 까닭 · 동시에 해도 되는 일 · 생략 사항 확인 · 회차 수 · 회차마다 써 볼 것 · 예산)을 작업계획보고.md 로 쓰고 보인다(3회차 E3 T3-B055 REQ-H07-37)."""
    need(a, LEDGER_FILE, "checklist 를 먼저 실행하십시오")
    text, found = plan_report_fresh(a.project)
    if found:
        for line in found:
            sys.stderr.write(f"- {line}\n")
        return refuse("구현 차례에 문제가 있어 계획 전체 보고를 만들지 않았습니다", f"사용자와 정한 구현 차례를 {work_plan.ROUND_FILE} 에 고쳐 적은 뒤 다시 부르십시오(지어 적지 않습니다)")
    write_text(path_in(a, "작업계획보고.md"), text)
    sys.stdout.write(text)
    return 0


CONFLICT_KINDS = ("사람용 명세", "이미 정한 결정", "기술끼리")


def stop_dependents(project, req):
    """부딪힘이 생긴 요구에 기대는 작업(work_plan.dependent_tasks) 가운데 「진행 중」인 것을 「할 일」로 되돌린다 → 되돌린 작업 ID 목록(T4-B006 REQ-H01-19). 진행 상태는 작업 계획 승인의 판에 들지 않는다."""
    path = os.path.join(project, LEDGER_FILE)
    if not os.path.exists(path):
        return []
    head, fieldnames, rows = ledger_io.read_table(path)
    mine = set(work_plan.dependent_tasks(rows, [req]))
    stopped = [r.get("작업 ID") for r in rows if r.get("작업 ID") in mine and r.get("진행 상태") == "진행 중"]
    if stopped:
        import end_gate  # K19 REQ-H07-259: 도구가 되돌린 상태도 도구 기록에 남겨 저장 때 명령 창으로 고친 상태와 가린다
        for r in rows:
            if r.get("작업 ID") in stopped:
                r["진행 상태"] = "할 일"
                end_gate.record(project, r.get("작업 ID"), "할 일")
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            if head:
                f.write(head.rstrip("\r") + "\n")
            w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        end_gate.record_table(project, LEDGER_FILE)
    return stopped


def conflict_add(a):
    if not a.req.strip() or not a.note.strip():
        raise Stop("요구 번호나 부딪힘 내용이 비어 있습니다", "--req 에 요구 번호, --note 에 두 명세가 부딪히는 내용을 적어 다시 부르십시오")
    items = read_conflicts(a.project)
    cid = f"C-{len(items) + 1}"
    cells = {name: (getattr(a, arg, "") or "").strip() for name, arg in spec_report.CONFLICT_ARGS.items()}  # 3회차 E2 T3-B046 REQ-H05-52: 지금 정해진 것 · 바꾸자는 것 · 까닭 · 달라지는 점(안 적으면 보일 때 「적지 않음」)
    kind = (getattr(a, "kind", "") or "").strip()  # 4회차 F2b T4-B006 REQ-H01-19: 충돌의 갈래(사람용 명세 · 이미 정한 결정 · 기술끼리)
    if kind and kind not in CONFLICT_KINDS:
        raise Stop(f"충돌 갈래 「{kind}」 는 허용되지 않습니다", f"{' · '.join(CONFLICT_KINDS)} 가운데 하나로 다시 부르십시오")
    items.append({"id": cid, "요구": a.req, "내용": a.note, **({"종류": kind} if kind else {}), **cells, "at": datetime.now().isoformat(timespec="seconds"), "풂": None})
    write_json(path_in(a, CONFLICT_FILE), {"부딪힘": items})
    print(f"부딪힘 {cid} 을 기록했습니다. 사용자께 두 명세의 차이를 보이고 어느 쪽을 따를지 여쭈십시오")
    stopped = stop_dependents(a.project, a.req)
    if stopped:
        print(f"이 요구에 기대는 작업 중 진행 중이던 {' · '.join(stopped)} 을(를) 「할 일」로 되돌려 멈췄습니다(사용자와 풀기 전에는 다시 시작하지 못합니다 · 부딪힘과 관계없는 작업은 계속할 수 있습니다). 멈춘 까닭을 사용자께 알리십시오.")
    return 0


def conflict_list(a):
    items = read_conflicts(a.project)
    open_ = [c for c in items if c.get("풂") is None]
    done = [c for c in items if c.get("풂") is not None]
    print(f"풀리지 않은 부딪힘 {len(open_)}건:")
    for c in open_:
        print(f"  {c['id']} · {c['요구']} · {c['내용']}")
        print("\n".join(spec_report.conflict_lines(c)[1:]))
    print(f"푼 부딪힘 {len(done)}건:")
    for c in done:
        print(f"  {c['id']} · {c['요구']} · {c['내용']} · 푼 기록: {c['풂']['기록']}")
        print("\n".join(spec_report.conflict_lines(c)[1:]))
    return 0


def conflict_resolve(a):
    if not a.record.strip():
        raise Stop("풀이 기록(말씀)이 비어 있습니다", f"--record 에 사용자 말씀을 적어 다시 부르십시오. {ASK_RULE}")
    if os.path.exists(path_in(a, spoken_log.LOG_NAME)) and not spoken_log.find_whole(a.project, a.record):  # 리뷰 1 상-1(같은 갈래 전수): 부딪힘을 푸는 말씀도 말씀기록에 통째로 있는 것이어야 한다
        raise Stop("--record 에 적은 말씀이 말씀기록(말씀기록.jsonl)의 어느 말씀과도 통째로 같지 않습니다", f"사용자께서 실제로 하신 말씀을 한 글자도 빼지 말고 그대로 적어 다시 부르십시오. {ASK_RULE}")
    items = read_conflicts(a.project)
    c = next((x for x in items if x["id"] == a.cid), None)
    if c is None:
        raise Stop(f"부딪힘 {a.cid} 이 없습니다", "conflict list 로 번호를 확인해 다시 부르십시오")
    if c.get("풂") is not None:
        raise Stop(f"부딪힘 {a.cid} 은 이미 풀렸습니다", "다시 풀어야 하면 사용자께 여쭈십시오")
    c["풂"] = {"기록": a.record, "at": datetime.now().isoformat(timespec="seconds")}
    write_json(path_in(a, CONFLICT_FILE), {"부딪힘": items})
    print(f"부딪힘 {a.cid} 을 풀었습니다.")
    return 0


def cmd_compress(a):
    """요구 압축(T4-B072): init = 틀을 만들고 요구 문장을 코드로 옮겨 적는다 · check = 세 수(묶음에 들지 않음 · 두 곳 · 열두 개 넘음)와 까닭 · 문장 대조를 보인다(REQ-H07-159 ~ 162)."""
    reqs = load_spec(a).get("요구", [])
    if a.sub == "init":
        err = compress_plan.init_file(a.project, reqs)
        if err:
            return refuse(err, "묶음을 고치려면 요구압축.json 을 직접 고칩니다")
        print(f"{compress_plan.COMPRESS_FILE} 의 틀을 만들었습니다(요구 {len(reqs)}개의 문장을 옮겨 적음). 묶음마다 이름 · 요구 · 기준 · 까닭 · 배정 까닭을 적고, 모든 회차에서 지킬 요구는 「{compress_plan.ALL_ROUNDS}」 칸에 둡니다.")
        return 0
    if a.sub == "rules":
        err = compress_plan.confirm_all_rounds(a.project, a.record)
        if err:
            return refuse(err, f"「{compress_plan.ALL_ROUNDS}」 요구 목록을 확인해 다시 부르십시오(말씀 없이 부르면 AI 가 정한 목록으로 남깁니다)")
        if not a.record.strip():  # 열쇠 바꾸기(2026-11-25)
            print(f"「{compress_plan.ALL_ROUNDS}」 요구 {len(compress_plan.all_round_ids(a.project))}개를 AI 가 정해 남겼습니다. 답에서 이 목록(요구마다 어떤 규율인지)을 쉬운 말로 사용자께 알리십시오(승인을 여쭙지 않습니다). 목록이 바뀌면 다시 남깁니다.")
            return 0
        print(f"「{compress_plan.ALL_ROUNDS}」 요구 {len(compress_plan.all_round_ids(a.project))}개를 사용자께 확인받은 기록을 남겼습니다. 목록이 바뀌면 다시 확인받아야 합니다.")
        return 0
    data, err = compress_plan.load(a.project)
    found = compress_plan.problems(a.project, reqs)
    if data is not None:
        missing, double, over, _ = compress_plan.counts(data, [r.get("id") for r in reqs])
        print(f"묶음에 들지 않은 요구: {len(missing)} · 두 곳에 든 요구: {len(double)} · 열두 개를 넘은 묶음: {len(over)}")
    for line in found:
        sys.stderr.write(f"- {line}\n")
    if found:
        return refuse(f"요구 압축에 문제 {len(found)}개가 있습니다", "위 문제를 고친 뒤 compress check 를 다시 부르십시오")
    print("요구 압축이 갖춰졌습니다(세 수가 모두 0 · 요구 문장은 압축 전과 글자까지 같음).")
    return 0


def cmd_budget(a):
    """체크리스트를 만든 뒤 들일 시간을 넘는지만 확인한다(T4-B081 REQ-H07-151 ~ 153): 확인 기록을 예산확인.json 에 남기고, 넘으면 나누기 후보를 보인다."""
    req_ids = [r.get("id") for r in load_spec(a).get("요구", [])]
    ledger = need(a, LEDGER_FILE, "checklist 를 먼저 실행하십시오")
    tasks = read_csv_rows(ledger)
    sessions, per, cap, defaulted = compress_plan.capacity(a.project)
    if cap is None:
        return refuse("구현차례.json 에서 들일 시간(세션 수)을 읽지 못했습니다", "사용자와 정한 세션 수를 구현차례.json 의 「들일 시간」에 적은 뒤 다시 부르십시오")
    mine = compress_plan.needed(a.project, req_ids)
    kept = compress_plan.deferred(a.project)
    over = len(mine) > cap
    lines = compress_plan.deferral_lines(a.project)
    write_json(path_in(a, compress_plan.BUDGET_FILE), {"판": plan_version(ledger), "필요": len(mine), "가용": cap, "넘음": over, "미룸 줄 수": len(lines), "at": datetime.now().isoformat(timespec="seconds")})
    print(f"이번에 할 요구 {len(mine)}개 · 예산 {sessions}세션 × {per}개 = {cap}개" + (" (세션당 개수는 기본 짐작입니다 · 구현차례.json 의 들일 시간에 「세션당 요구 수」를 적으면 그 값을 씁니다)" if defaulted else ""))
    if kept:
        print("미룬 요구(계획에는 그대로 남아 있습니다): " + " · ".join(f"{k}({v})" for k, v in kept.items()))
    if not over:
        print("예산 안입니다. 확인 기록을 남겼습니다.")
        return 0
    now, later = compress_plan.split_proposal(a.project, req_ids, tasks)
    print(f"예산을 넘습니다. 회차 차례로 채운 나누기 후보 — 이번에 꼭: {' · '.join(now)} / 나중: {' · '.join(later)}")
    print("이 후보는 시작점입니다. AI 가 요구마다 쉬운 말로 다듬어 「이번에 꼭 · 나중 · 이번엔 안 함」으로 제안하고, 요구를 미루는 것은 사용자가 정합니다. "
          f"정하신 말씀을 `defer <요구 번호> --kind <나중|이번엔 안 함> --record <말씀>` 으로 남긴 뒤 budget 을 다시 부릅니다. {ASK_RULE}")
    return 1


def cmd_defer(a):
    """요구 하나를 미룬다고 사용자가 정한 말씀을 남긴다(T4-B081 REQ-H07-152): 계획에서 지우지 않는다."""
    if a.kind not in compress_plan.KINDS:
        raise Stop(f"구분 「{a.kind}」 는 허용되지 않습니다", f"{' · '.join(compress_plan.KINDS)} 가운데 하나로 다시 부르십시오")
    if a.req not in [r.get("id") for r in load_spec(a).get("요구", [])]:
        raise Stop(f"요구 번호 {a.req} 가 기계용명세.json 에 없습니다", "요구 번호를 확인해 다시 부르십시오")
    if not a.record.strip():
        raise Stop("미루기로 정한 말씀(--record)이 비어 있습니다", f"요구를 미루는 것은 사용자가 정합니다. 사용자께 쉬운 말로 여쭙고 받은 말씀을 적어 다시 부르십시오. {ASK_RULE}")
    if os.path.exists(path_in(a, spoken_log.LOG_NAME)) and not spoken_log.find_whole(a.project, a.record):
        raise Stop("--record 에 적은 말씀이 말씀기록(말씀기록.jsonl)의 어느 말씀과도 통째로 같지 않습니다", f"사용자께서 실제로 하신 말씀을 한 글자도 빼지 말고 그대로 적어 다시 부르십시오. {ASK_RULE}")
    compress_plan.add_deferral(a.project, a.req, a.kind, a.record)
    print(f"{a.req} 을(를) 「{a.kind}」로 남겼습니다" + ("(미룬 요구도 계획에 그대로 남습니다 · 이번에 할 요구 수에서만 빠집니다)" if a.kind != compress_plan.KINDS[0] else "(미룸을 되돌렸습니다)") + ". budget 을 다시 부르십시오.")
    return 0


def cmd_conflict(a):
    if a.sub is None:
        raise Stop("conflict 는 add · list · resolve 중 하나와 함께 불러야 합니다", "conflict add|list|resolve 중 하나로 다시 부르십시오")
    return {"add": conflict_add, "list": conflict_list, "resolve": conflict_resolve}[a.sub](a)


def main(argv=None):
    p = Parser(prog="spec_pipeline.py")
    sub = p.add_subparsers(dest="cmd")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", required=True, help="프로젝트 폴더")
    sub.add_parser("split", parents=[common])
    sub.add_parser("check", parents=[common])
    t = sub.add_parser("trace", parents=[common])
    t.add_argument("req")
    ap = sub.add_parser("approve", parents=[common])
    ap.add_argument("target", choices=[*TARGETS, PLAN_TARGET])
    ap.add_argument("--record", default="")  # 비우면 SELF_TARGETS 의 문서는 내용 점검만으로 AI 가 승인 기록을 남긴다(그 밖의 문서는 지금처럼 거절)
    ap.add_argument("--budget", default="", help="작업계획 승인 때 함께 받은 개발 단계 사용량 예산(예: \"30만 토큰\" · G7b)")
    sub.add_parser("checklist", parents=[common])
    sub.add_parser("verify-plan", parents=[common])
    ve = sub.add_parser("verify-plan-edit", parents=[common])
    ve.add_argument("req")
    ve.add_argument("--subject", required=True)
    ve.add_argument("--why", default="")
    sp = sub.add_parser("ready", parents=[common])
    sp.add_argument("--check", action="store_true")  # 승인을 받기 전 미리 보기(G6b 중-4)
    sub.add_parser("plan-diff", parents=[common])
    ur = sub.add_parser("unit-report", parents=[common])
    ur.add_argument("unit")
    ur.add_argument("--deeper", action="store_true")
    sub.add_parser("plan-report", parents=[common])
    sub.add_parser("round-plan", parents=[common])
    sub.add_parser("design-check", parents=[common])
    cn = sub.add_parser("confirm-notes", parents=[common])  # H2: 승인을 여쭙기 전에 보일 「확정 전에 확인하실 것」
    cn.add_argument("target", choices=["사람용명세", "설계계획", "작업계획", "기계용명세"])
    dc = sub.add_parser("drop-constraint", parents=[common])
    dc.add_argument("text")
    dc.add_argument("--record", required=True)
    td = sub.add_parser("tech-decide", parents=[common])
    td.add_argument("--name", required=True)
    td.add_argument("--area", required=True)
    td.add_argument("--why", required=True)
    td.add_argument("--value", default="")
    td.add_argument("--change", default="")  # K17 REQ-H01-18: 승인된 결정을 바꿀 때 보일 바뀌는 점
    td.add_argument("--intent", default="")  # K17 REQ-H01-18: 사람용 명세의 의도가 지켜지는 까닭
    ta = sub.add_parser("tech-approve", parents=[common])
    ta.add_argument("name")
    ta.add_argument("--record", required=True)
    pk = sub.add_parser("pick", parents=[common])
    pk.add_argument("target")
    pk.add_argument("--record", required=True)
    cc = sub.add_parser("cross-check", parents=[common])
    cc.add_argument("kind", choices=list(spec_review.KINDS))
    cc.add_argument("--changed", action="store_true")  # 작은 고침이 바꾼 줄만 다시 대조(G6c)
    am = sub.add_parser("amend", parents=[common])  # 승인된 문서의 작은 고침(G6c)
    am.add_argument("--file", required=True, choices=list(small_amend.FILES))
    am.add_argument("--old", required=True)
    am.add_argument("--new", required=True)
    am.add_argument("--record", default="")  # 비우면 AI 가 점검 통과로 승인한 문서만 고치고 내용 점검을 다시 돌린다(사람용 명세는 말씀이 있어야 한다)
    cy = sub.add_parser("carry", parents=[common])  # 승인 이어가기(G7a)
    cy.add_argument("target", choices=list(approval_carry.LABELS))
    cp = sub.add_parser("compress", parents=[common])
    cp.add_argument("sub", choices=["init", "check", "rules"])
    cp.add_argument("--record", default="")  # rules 일 때: 「모든 회차 적용」 요구 목록을 보여 받은 사용자 말씀(4회차 F5a 회차 끝 리뷰 1 중-7)
    sub.add_parser("budget", parents=[common])
    df = sub.add_parser("defer", parents=[common])
    df.add_argument("req")
    df.add_argument("--kind", required=True)
    df.add_argument("--record", default="")
    cf = sub.add_parser("conflict")
    cs = cf.add_subparsers(dest="sub")
    ca = cs.add_parser("add", parents=[common])
    ca.add_argument("--req", required=True)
    ca.add_argument("--note", required=True)
    ca.add_argument("--kind", default="")
    for _arg in spec_report.CONFLICT_ARGS.values():
        ca.add_argument(f"--{_arg}", default="")
    cs.add_parser("list", parents=[common])
    cr = cs.add_parser("resolve", parents=[common])
    cr.add_argument("cid")
    cr.add_argument("--record", required=True)
    a = p.parse_args(argv)
    if a.cmd is None:
        sys.stderr.write(USAGE + "\n")
        return 2
    if not os.path.isdir(a.project):
        return refuse("프로젝트 폴더를 찾지 못했습니다", "--project 에 적은 폴더 경로를 확인하십시오")
    funcs = {"split": cmd_split, "check": cmd_check, "trace": cmd_trace, "approve": cmd_approve,
             "checklist": cmd_checklist, "verify-plan": cmd_verify_plan, "verify-plan-edit": cmd_verify_plan_edit, "ready": cmd_ready, "plan-diff": cmd_plan_diff, "unit-report": cmd_unit_report, "round-plan": cmd_round_plan, "plan-report": cmd_plan_report, "design-check": cmd_design_check, "cross-check": cmd_cross_check, "drop-constraint": cmd_drop_constraint, "pick": cmd_pick, "tech-decide": cmd_tech_decide, "tech-approve": cmd_tech_approve, "conflict": cmd_conflict, "amend": cmd_amend, "carry": cmd_carry,
             "compress": cmd_compress, "budget": cmd_budget, "defer": cmd_defer, "confirm-notes": cmd_confirm_notes}
    try:
        return funcs[a.cmd](a)
    except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return refuse(e.why, e.how)
    except ledger_io.LedgerEncodingError as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return refuse(str(e), "저장 방식을 바꾼 뒤 같은 명령을 다시 부르십시오")


if __name__ == "__main__":
    sys.exit(main())
