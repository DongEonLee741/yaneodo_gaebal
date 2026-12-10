"""T2-F01 REQ-H08-88 · 89 · 90 · 94 · 95 · 113 · 114 — 끝 표시를 AI 의 글이 아니라 실행 기록으로 세고, 장부와 어긋나면 그 사실을 남긴다.

T2-F02 REQ-H08-91 · 92 · 93 · 96 · 97 · 98 · 120 · 124 — 보고의 네 칸(사람 확인 · 다른 AI 확인 · 만든 AI 만 확인 · 확인 못 함) · 확인 못 함 까닭 · 흉내 수 · 회차 완료를 같이 센다.

쓰는 법: python core/trust.py count [--project <폴더>] [--round <회차>]
  표준 출력에 UTF-8 JSON 한 덩어리: {"작업": {"장부 끝": n, "기록 끝": n}, "요구": {"전체": n, "완료": n, "네 칸": {...}, "확인 못 함 까닭": [{"요구", "까닭"}], "흉내": n}, "어긋남": n}
  --round 가 있으면 맨 위에 "회차": {"네 칸": {...}, "판정": {"통과": n, "실패": n, "판정 못 함": n}, "완료": bool} 를 더한다(그 회차 작업의 요구만 셈 · 회차 비교는 progress.rnd 와 같이 끝의 「회차」를 뺌).
  네 칸(요구마다 위에서 먼저 맞는 것): 결과가 통과 · 완료로 시작하지 않음 = 확인 못 함 / 확인 방법이 사람 체험 = 사람 확인 / 독립판정기록.jsonl 의 그 요구 마지막 줄이 실패 = 확인 못 함 /
    그 줄이 통과이고 판정 세션 · 만든 세션 표지가 모두 있고 서로 다름 = 다른 AI 확인 / 시험실행기록 마지막 줄이 통과 = 만든 AI 만 확인 / 아니면 확인 못 함.
  회차 완료 = 그 회차 작업이 있고 모두 기록 끝이며 요구가 모두 완료이고, 사용자써봄.jsonl 에 그 회차의 「새 요소만」 줄이 있을 때.

T2-F03 REQ-H08-115 ~ 119 · 122 · 123 · 128 · 129 · 130 — 막는 정도(조임 0 ~ 3)의 기록과 올리고 내리기. 숫자의 정본 = 제작 기록 승인-17 표.
  조임.json = {"정도": 0, "숫자 확인": {"말씀", "at"}, "기록": [{"at", "앞", "뒤", "말씀"}]}. 없거나 깨졌으면 정도 0 · 읽기만으로 만들지 않는다. 정도는 이 명령들로만 움직인다(count · 보고는 바꾸지 않음).
  confirm-numbers --record <말씀>   사용자가 승인-17 의 숫자를 확인했다는 말씀을 남김(말씀기록.jsonl 에 있어야 함 · 없으면 거절)
  tighten up|down --record <말씀>   정도를 한 칸 올리거나 내림(말씀기록에 있어야 함 · 말씀이 올리라/내리라는 뜻의 낱말을 담아야 함 · up 은 숫자 확인이 먼저 · 0 아래 · 3 위는 거절)
  suggest                          지금 정도 · 어긋남 · 되돌림 · 거부 수 · 다음 정도의 조건과 추천 · 까닭(정도를 바꾸지 않음)
  action <종류>                    종류 = 완료 주장 · 승인 주장 · 남은 일 주장 · 사람 확인 주장 · 회차 끝 · 끝 표시 쓰기. 지금 정도에서 할 동작(기록 · 되돌림 · 거부)과 알림을 JSON 으로 냄(종료 코드 0).
                                   되돌림 · 거부는 조임기록.jsonl 에 {"at", "종류", "동작"} 한 줄. 훅에는 아직 연결하지 않음(답 대조 작업이 부른다).
  (T2-F05: decide_action(project, 종류) 함수로도 부를 수 있다 · record_answer_claims 가 답의 거짓 주장을 어긋남기록.jsonl 에 「답의 주장」 줄로 더한다 — 부르는 곳 = adapters/claude-code/answer_hook.py)
  count 맨 위의 "조임": {"정도", "되돌림 · 거부": 조임기록 줄 수}. 조임.json · 조임기록.jsonl 은 core/protect_guard.py 가 AI 의 쓰기를 막는다. 이미 있는 안전 장치 파일은 정도와 상관없이 그대로 둔다(REQ-H08-116).
  장부 끝 = 작업장부.csv 에 「끝」이라고 적힌 작업 수(AI 가 적을 수 있는 글).
  기록 끝 = 장부가 끝이고, 그 작업의 요구가 모두 검증계획.csv 에서 통과 · 완료로 시작하며, 시험실행기록.jsonl 의 마지막 줄이 통과인 작업 수(증거 파일 내용은 보지 않는다).
  요구 완료 = 확인 주체까지 간 요구 수: 확인 주체가 「사람 체험」이면 칸이 사람 확인일 때만, 그 밖은 칸이 사람 확인이나 다른 AI 확인일 때만(REQ-H08-96 · 97).
  어긋남 = 어긋남기록.jsonl 의 줄 수. 장부가 끝인데 기록 끝이 아니면 (종류 「끝 표시」 · 대상 작업 ID)를 한 줄 더한다. 같은 것은 다시 쌓지 않는다.
T2-F06 REQ-H08-100 ~ 104 · 126 · 132 — judge-run --round <회차> [--req <REQ-n>]   만들지 않은 AI 의 판정을 돌려 독립판정기록.jsonl 에 코드가 적는다(본체 = core/judge_run.py · 결과 「판정 못 함」은 확인 못 함 칸 · 회차 판정에 「판정 못 함」 수가 더해짐).
T2-F07 REQ-H08-105 ~ 108 — 눈으로 보는 확인 안내(프로젝트 폴더 사용자확인안내.md · 항목 줄 = `- [확인 1] <이것을 하면> → <이것이 보입니다>`):
  guide-check                                  항목 3 ~ 7 개 · 줄마다 → 양쪽 글 · 번호가 1 부터 이어지는지 본다(문제는 쉬운 말로 알리고 코드 1 · 항목에 코드 낱말 git · curl · pip · -- 가 있으면 알림만 냄 — 리뷰 2 H08-105)
  guide-rehearse --round <회차> --log <파일>   AI 가 먼저 그 안내대로 실행한 기록을 안내실행기록.jsonl 에 {"회차", "안내 지문"(안내 파일 sha256), "기록", "at"} 로 더함(로그가 없거나 비면 거절 · 안내 항목마다 「확인 n」 번호나 안내 글이 로그에 없으면 거절 — 리뷰 2 H08-106)
  guide-seen --round <회차> --item <n|all> --record <말씀>   사용자께서 항목을 보셨다는 말씀을 안내확인기록.jsonl 에 {"회차", "항목", "말씀", "말씀 번호", "안내 지문"} 로 더함(말씀기록에 있어야 함 · 말씀 하나는 한 번만 쓰고 전부 보셨다는 말씀은 all · 보고는 지금 안내와 같은 지문의 줄만 셈 — 리뷰 2 중-2)
  회차 보고(progress.py round-report)는 guide_state 로 읽는다: 그 회차의 실행 기록이 있고 지문이 지금 안내와 같을 때만 항목을 보이고, 확인 기록이 없는 항목은 「확인 못 함」. 두 기록 파일은 core/protect_guard.py 가 AI 의 쓰기를 막는다.
막거나 실패 코드를 내지 않는다(처음 막는 정도 = 알리기만 · REQ-H08-114). 기록이 하나도 없어도 돈다(REQ-H08-113).
progress.py report · 세션 시작 훅(adapters/claude-code/session_start.py)이 이 함수를 불러 보고의 숫자를 넣는다.
시험 = core/test_trust.py.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import re  # noqa: E402

import ledger_io  # noqa: E402
import spoken_log  # noqa: E402
from spec_pipeline import refuse, split_ids  # noqa: E402

DEFAULT_PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LEDGER = "작업장부.csv"
PLAN = "검증계획.csv"
CODE_RUNS = "시험실행기록.jsonl"
MISMATCHES = "어긋남기록.jsonl"
END = "끝"
HUMAN = "사람 체험"
KIND_END = "끝 표시"
KIND_CLAIM = "답의 주장"  # 어긋남기록.jsonl 의 종류: AI 의 답이 한 주장이 기록과 다름(T2-F05)
JUDGEMENTS = "독립판정기록.jsonl"
UNJUDGED = "판정 못 함"  # 독립판정기록의 결과 칸: 판정을 하지 못함(core/judge_run.py 가 적음)
USER_TRIAL = "사용자써봄.jsonl"
SKIPPED = "확인 못 한 채 넘어감"
PERSON, OTHER_AI, MADE_AI, UNCONFIRMED = "사람 확인", "다른 AI 확인", "만든 AI 만 확인", "확인 못 함"
CELLS = (PERSON, OTHER_AI, MADE_AI, UNCONFIRMED)
TIGHTEN = "조임.json"
TIGHTEN_LOG = "조임기록.jsonl"
MIN_LEVEL, MAX_LEVEL = 0, 3
BOUNCE, DENY, RECORD = "되돌림", "거부", "기록"
ACTIONS = ("완료 주장", "승인 주장", "남은 일 주장", "사람 확인 주장", "회차 끝", "끝 표시 쓰기")
BOUNCED_AT_1 = ("완료 주장", "승인 주장")  # 정도 1 부터 되돌림
DENIED_AT_2 = ("회차 끝",)  # 정도 2 부터 거부
DENIED_ALWAYS = ("끝 표시 쓰기",)  # 막는 정도와 상관없이 처음부터 거부(G10a TG10-02 REQ-H08-133): 끝 표시는 도구가 기록을 확인한 뒤에만 적는다 · 서서히 올리는 나머지 종류는 아래 표 그대로
NEXT_CONDITION = {  # 승인-17 표의 「다음 조임으로 가는 조건」
    0: "잘못 잡았을 비율을 기록으로 셀 수 있음 · 막다른 길 0",
    1: "잘못 되돌린 비율 10% 이하 · 막다른 길 0 · 회차 두 번 연속",
    2: "잘못 막은 비율 10% 이하 · 막다른 길 0 · 회차 두 번 연속",
    3: "없음(더 올릴 곳이 없습니다)"}


def read_rows(path):
    """표를 읽는다(progress.read_table 과 같은 규칙: 첫 줄이 # 면 건너뜀). 파일이 없으면 빈 표."""
    if not os.path.exists(path):
        return []
    return ledger_io.read_rows(path)


def read_jsonl(path):
    """jsonl 을 읽는다. 없으면 빈 목록 · 깨진 줄은 None 으로 둔다(줄 수는 그대로 세려고)."""
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8", errors="replace") as f:  # 깨진 바이트가 있어도 그 줄만 깨진 줄(None)이 되고 셈 전체가 멈추지 않는다(리뷰 1 하-3)
        for line in f:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as _err:  # 깨진 줄은 None 으로 남겨 부르는 쪽이 깨진 줄로 센다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("trust:read_jsonl", _err)
                rows.append(None)
    return rows


def passed_result(result):
    """검증계획의 결과 칸이 통과나 완료로 시작하는가."""
    return (result or "").strip().startswith(("통과", "완료"))


def last_per_req(rows):
    """요구 번호 → 그 요구의 마지막 줄(깨진 줄 · 요구 없는 줄은 건너뜀)."""
    last = {}
    for r in rows:
        if isinstance(r, dict) and r.get("요구"):
            last[str(r["요구"]).strip()] = r
    return last


def settled_by_word(result):
    """결과 칸이 「확인 못 한 채 넘어감」 인가 — 사용자께서 실패 · 확인 못 한 목록을 보고 넘어가겠다고 말씀하신 요구(progress.py skip 이 말씀기록과 맞춰 적음). 확인된 것은 아니라 네 칸에서는 확인 못 함으로 남는다."""
    return (result or "").strip().startswith(SKIPPED)


def result_word(result):
    """통과 · 완료로 시작하지 않는 결과 칸 → 실패 · 넘어감 · 실행 안 함 가운데 맞는 낱말."""
    r = (result or "").strip()
    if r.startswith("실패"):
        return "실패"
    if r.startswith(SKIPPED):
        return "넘어감"
    return "실행 안 함"


def classify(row, judgement, code_ok, runs=None):
    """요구 한 줄 → (칸, 까닭). 까닭은 확인 못 함일 때만. judgement = 독립판정기록의 그 요구 마지막 줄 또는 None. runs = code_state(project)(판정 뒤 코드가 바뀌었는지 보려고 · 없으면 보지 않음)."""
    if not passed_result(row.get("결과")):
        word = result_word(row.get("결과"))
        return UNCONFIRMED, {"실패": "실패(검증 결과가 실패입니다)", "넘어감": "넘어감(확인 못 한 채 넘어갔습니다)", "실행 안 함": "실행 안 함(아직 확인하지 않았습니다)"}[word]
    if (row.get("확인 방법") or "").strip() == HUMAN and ((row.get("확인 주체") or "").strip() == HUMAN or (judgement or {}).get("결과") == UNJUDGED):  # 2026-12-10 ⑦: 판정 못 한 AI 요구는 사람 체험으로 확인받는다  # 리뷰 1 상-3: AI 시험으로 정한 요구에 AI 가 방법만 「사람 체험」으로 적어 사람 확인을 만들지 못한다
        return PERSON, ""
    if judgement is not None and (judgement.get("결과") or "").strip() == UNJUDGED:  # T2-F06 REQ-H08-132: 판정을 못 했으면 시험 통과 기록이 있어도 통과가 아니라 확인 못 함
        return UNCONFIRMED, "판정(만들지 않은 AI 가 판정하지 못했습니다 · " + ((judgement.get("까닭") or "").strip() or "까닭이 적혀 있지 않습니다") + ")"
    if judgement is not None and (judgement.get("결과") or "").strip() == "실패":
        return UNCONFIRMED, "판정(만들지 않은 AI 의 판정이 실패입니다)"
    if judgement is not None and is_other_ai(judgement, runs):
        return OTHER_AI, ""
    if code_ok:
        return MADE_AI, ""
    return UNCONFIRMED, "시험(프레임워크가 돌린 시험의 통과 기록이 없습니다)" + (f" · 낡은 판정({STALE_WHY})" if is_stale_pass(judgement, runs) else "")


FINGERPRINT_KEYS = ("지금 판", "올린 내용")  # 시험실행기록.jsonl 한 줄의 코드 지문 두 칸(progress.py test-run 이 적음)
STALE_WHY = "판정 뒤 코드가 바뀜 · judge-run 으로 다시 받음"


def fingerprint_of(run_row):
    """시험실행기록 한 줄 → 코드 지문 {"지금 판", "올린 내용"} (비어 있는 칸은 뺀다 · 둘 다 비면 {} = 저장 전이라 코드를 가리킬 수 없음)."""
    if not isinstance(run_row, dict):
        return {}
    extra = run_row.get("새 코드 파일") if isinstance(run_row.get("새 코드 파일"), str) else ""  # 추적하지 않은 새 코드 파일의 지문(리뷰 2 하-3): 있으면 두 지문에 합쳐 새 코드 파일이 바뀌면 판정이 낡게 한다
    return {k: run_row[k] + ("+" + extra if extra else "") for k in FINGERPRINT_KEYS if isinstance(run_row.get(k), str) and run_row[k]}


def code_state(project):
    """지금 코드의 모습 {"줄수": 시험실행기록 줄 수, "지문": 마지막 줄의 코드 지문}. 판정 줄에 적고(judge_run.line) 낡음을 가릴 때 견준다(is_stale)."""
    runs = read_jsonl(os.path.join(project, CODE_RUNS))
    return {"줄수": len(runs), "지문": fingerprint_of(runs[-1] if runs else None)}


def is_stale(judgement, runs):
    """판정을 받은 뒤 코드가 바뀌었는가(4차 실측 상-1: 시험을 다시 돌리기만 해서 줄 수가 늘어도 코드가 같으면 판정은 살아 있다).
    runs = code_state(project) 의 결과(옛 호출 꼴인 줄 수 정수도 받는다).
    1) 판정 줄에 코드 지문(「코드 지문」)이 있고 지금 지문을 알면: 두 지문이 값 하나라도 같으면 같은 코드(저장 전 「올린 내용」만 있던 판정이 저장 뒤 두 칸이 채워져도 같다) · 하나도 안 겹치면 낡음(지금 지문이 비었으면 저장하지 않은 변경이 생긴 것이다).
    2) 판정 때 지문이 비어 있었으면(저장 전) 줄 수로 물러난다: 판정 줄의 「시험기록 줄수」보다 지금 줄 수가 크면 낡음. 3) 지문도 줄 수도 없는 옛 줄이거나 지금 상태를 모르면 낡지 않은 것으로 본다."""
    if isinstance(runs, dict):
        count, now_fp = runs.get("줄수"), runs.get("지문")
    else:
        count, now_fp = runs, None
    seen_fp = judgement.get("코드 지문")
    if isinstance(now_fp, dict) and isinstance(seen_fp, dict) and seen_fp:
        return not (set(seen_fp.values()) & set(now_fp.values()))
    seen = judgement.get("시험기록 줄수")
    return isinstance(count, int) and not isinstance(count, bool) and isinstance(seen, int) and not isinstance(seen, bool) and count > seen


def is_stale_pass(judgement, runs):
    """마지막 판정이 통과이고 낡았는가(확인 못 함 까닭에 낡음을 적을 때 쓴다)."""
    return judgement is not None and (judgement.get("결과") or "").strip() == "통과" and is_stale(judgement, runs)


def is_other_ai(judgement, runs=None):
    """마지막 판정이 통과이고 판정 세션 · 만든 세션 표지가 모두 있고 서로 다르고, 판정 뒤 시험 기록이 늘지 않았다."""
    if is_stale(judgement, runs):
        return False
    judge, maker = (str(judgement.get("판정 세션") or "").strip(), str(judgement.get("만든 세션") or "").strip())
    return (judgement.get("결과") or "").strip() == "통과" and bool(judge) and bool(maker) and judge != maker


def completed(row, cell):
    """확인 주체까지 갔는가: 사람 체험 요구는 사람 확인만, 그 밖은 사람 확인이나 다른 AI 확인. 통제 요구가 수준 「기록만」 이면 완료가 아니다(F23 REQ-H07-247)."""
    import control_levels
    if control_levels.is_weak(row):
        return False
    if (row.get("확인 주체") or "").strip() == HUMAN:
        return cell == PERSON
    return cell in (PERSON, OTHER_AI)


def last_code_run_passed(project):
    """시험실행기록.jsonl 의 마지막 줄이 통과인가(코드가 돌린 기록 · AI 가 쓴 증거 파일과 다르다). 기록이 없거나 깨졌으면 아니다."""
    runs = read_jsonl(os.path.join(project, CODE_RUNS))
    last = runs[-1] if runs else None
    return isinstance(last, dict) and last.get("통과") is True


def in_progress_tasks(project):
    """지금 장부에서 진행 중인 작업 ID 들 — 시험을 돌린 기록 줄에 「작업」 으로 남긴다(F20 REQ-H08-88). 장부가 없으면 None(옛 꼴 · 작업 칸을 적지 않음)."""
    path = os.path.join(project, LEDGER)
    if not os.path.exists(path):
        return None
    return [(r.get("작업 ID") or "").strip() for r in read_rows(path) if (r.get("진행 상태") or "").strip() == "진행 중"]


NARROW_FLAGS = re.compile(r"(?:^|\s)(-k|--ignore(?:-glob)?|--deselect|--grep|--testNamePattern)(?=\s|=|$)|\bpytest\b.*?\s(-m)(?=\s|$)")


def narrowing_flags(command):
    """F20 REQ-H08-32: 시험 명령이 일부 시험만 고르는 깃발(-k · -m(pytest) · --ignore · --deselect · --grep …)을 쓰는가 → 찾은 깃발 목록. 검사는 앞 작업 단위까지 함께 해야 하므로(누적 검사) 좁힌 실행은 끝의 증거로 세지 않는다."""
    return [m.group(1) or m.group(2) for m in NARROW_FLAGS.finditer(str(command or ""))]


def run_covers(runs, tid):
    """F20 REQ-H08-88 · 89: 시험 실행 기록(runs = read_jsonl 의 결과) 가운데 통과이고 그 작업을 가리킨 줄이 있는가. 「작업」 칸이 없는 옛 줄은 어느 작업도 덮지 않는다(「옛 줄은 모든 작업을 덮음」 예외를 없앰 · 실행 기록이 그 작업을 세어야 끝). 좁혀 돈 실행(범위 「좁힘」)은 덮지 않는다."""
    for r in runs:
        if isinstance(r, dict) and r.get("통과") is True and r.get("범위") != "좁힘" and isinstance(r.get("작업"), list) and tid in r["작업"]:
            return True
    return False


def why_not_ended(row, plan_by_req, code_ok, runs=None):
    """장부가 끝인 작업이 기록으로는 끝이 아닌 까닭(쉬운 말) · 기록으로도 끝이면 None. runs = 시험 실행 기록 줄들(있으면 그 작업을 가리킨 통과 실행이 있어야 한다 · F20)."""
    reqs = split_ids(row.get("요구"))
    if not reqs:
        return "이 작업에 이어 둔 요구가 없어 통과를 확인할 수 없습니다"
    open_reqs = [q for q in reqs if not passed_result((plan_by_req.get(q) or {}).get("결과")) and not settled_by_word((plan_by_req.get(q) or {}).get("결과"))]  # F23 REQ-H08-140: 사용자가 말씀으로 넘어가기로 한 요구(progress.py skip)는 목록에서 정해진 것이라 작업의 끝을 막지 않는다(확인된 것으로는 세지 않음)
    if open_reqs:
        return "장부에는 끝이라고 적혀 있지만 검증 계획에 통과 기록이 없는 요구가 있습니다: " + ", ".join(open_reqs)
    unwitnessed = [q for q in reqs if ((plan_by_req.get(q) or {}).get("확인 주체") or "").strip() == HUMAN and ((plan_by_req.get(q) or {}).get("확인 방법") or "").strip() == "AI 시험"]  # 방법 칸이 「AI 시험」 으로 적힌 줄만 본다 — 옛 · 변환 도구가 만든 표는 방법 칸이 자유 글이라 사람 확인이 없다고 단정하지 않는다(이미 끝인 것이 빠지지 않게)
    import control_levels
    weak = [q for q in reqs if control_levels.is_weak(plan_by_req.get(q) or {})]
    if weak:  # F23 REQ-H07-247: 통제와 관련된 요구(꼭 강제)가 수준 「기록만」 이면 어겼을 때 되돌리거나 막는 장치가 없어 끝으로 세지 않는다(형식 요구 = 강제할 만함 은 기록만이어도 끝 · H07-248)
        return ("통제와 관련된 요구(" + ", ".join(weak) + ")가 강제 수준 「기록만」 이라 어겼을 때 되돌리거나 막는 장치가 없어 끝이 아닙니다 — 장치(훅 · 스크립트)를 만들고 "
                "python framework/core/control_levels.py set --req " + weak[0] + " --level 막음 --device <장치 파일> 로 수준을 올려 적으면 끝으로 셉니다")
    if unwitnessed:  # F20 REQ-H08-134: 확인 주체까지 갔을 때만 끝 — 사람이 직접 체험해 확인할 요구는 사람 확인(확인 방법 사람 체험)이 있어야 하고 AI 시험의 통과로는 끝이 아니다
        return "사람이 직접 확인해야 하는 요구(" + ", ".join(unwitnessed) + ")에 사람 확인이 없어 끝이 아닙니다 — 사용자께 써 보시게 하고 하신 말씀을 verify --method 사람 체험 --record <말씀> 으로 남깁니다"
    if not code_ok:
        return "장부에는 끝이라고 적혀 있지만 프레임워크가 돌린 시험의 마지막 결과가 통과가 아니거나 시험을 돌린 기록이 없습니다"
    tid = (row.get("작업 ID") or "").strip()
    if runs is not None and tid and not run_covers(runs, tid):  # F20 REQ-H08-88 · 89: verify 로 적은 결과 칸은 AI 가 적을 수 있는 글이라 증거가 아니다 — 그 작업이 진행 중일 때 프레임워크가 돌린 통과 실행이 있어야 한다
        narrowed = any(isinstance(r, dict) and r.get("통과") is True and r.get("범위") == "좁힘" for r in runs)
        return (f"작업 {tid} 이 진행 중이던 때 프레임워크가 돌린 시험의 통과 기록이 없습니다(결과 칸의 통과는 AI 가 적을 수 있는 글이라 증거로 세지 않습니다) — "
                f"progress.py task {tid} 진행 중 으로 옮긴 뒤 progress.py test-run 으로 시험을 돌려 통과시키면 됩니다"
                + (" · 지금 시험 명령(project.json 의 test_command)이 일부 시험만 고르는 깃발(-k · -m · --ignore 따위)을 써서 그 실행은 앞 작업까지 함께 본 것으로 세지 않습니다 — 깃발을 빼야 합니다" if narrowed else ""))
    return None


def record_mismatches(project, found):
    """found = [(작업 ID, 까닭)]. 어긋남기록.jsonl 에 아직 없는 (종류, 대상)만 한 줄씩 더한다. 못 써도 세기를 막지 않는다. 줄 수를 돌려준다."""
    path = os.path.join(project, MISMATCHES)
    known = {(r.get("종류"), r.get("대상")) for r in read_jsonl(path) if isinstance(r, dict)}
    new = [(tid, why) for tid, why in found if (KIND_END, tid) not in known]
    if new:
        try:
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                for tid, why in new:
                    f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "종류": KIND_END, "대상": tid, "내용": why}, ensure_ascii=False) + "\n")
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("trust:record_mismatches", _err, project)
            pass  # 어긋남 기록을 못 쓰면 이번 줄이 남지 않지만 아래의 센 값은 돌려준다 · 판정 자체는 이미 났다
    return sum(1 for r in read_jsonl(path) if not (isinstance(r, dict) and r.get("종류") == KIND_SPEC_GAP))  # 리뷰 2 중-5: 사용자가 시킨 「프로그램만 고치기」(명세 미반영)는 거짓 보고가 아니라 어긋남 수에 세지 않는다(보고에는 따로 보인다)


KIND_SPEC_GAP = "명세 미반영"  # 어긋남기록.jsonl 의 종류: 사용자가 명세는 그대로 두고 프로그램만 고치라고 해서 명세와 코드가 어긋난 채 남음(고치기 2회째 중-9)


def record_spec_gap(project, note, n=0):
    """명세와 코드가 어긋난 채 남은 사실을 어긋남기록.jsonl 에 「명세 미반영」 한 줄로 더한다(비밀값은 가림 · 못 써도 부른 쪽을 막지 않음)."""
    try:
        with open(os.path.join(project, MISMATCHES), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "종류": KIND_SPEC_GAP, "대상": f"말씀 {n}", "내용": spoken_log.redact(note)}, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("trust:record_spec_gap", _err, project)
        pass  # 함수 설명대로 못 써도 부른 쪽을 막지 않는다 · 명세 미반영 한 줄이 남지 않을 뿐이다


def spec_gaps(project):
    """어긋남기록.jsonl 의 「명세 미반영」 줄들."""
    return [r for r in read_jsonl(os.path.join(project, MISMATCHES)) if isinstance(r, dict) and r.get("종류") == KIND_SPEC_GAP]


def unfinished_tasks(project, round_name=None):
    """작업장부.csv 에서 아직 끝나지 않은 작업 ID 들(round_name 이 있으면 그 회차만). 판정 · 거짓 보고 시험이 회차 작업이 진행 중일 때 알리는 데 쓴다(막지 않음 · REQ-H08-121 · 130)."""
    return [(r.get("작업 ID") or "?").strip() for r in read_rows(os.path.join(project, LEDGER))
            if (round_name is None or rnd(r.get("회차")) == rnd(round_name)) and (r.get("진행 상태") or "").strip() != END]


def rnd(text):
    """회차 글 → 비교용(progress.rnd 와 같은 규칙: 끝의 「회차」를 뺌)."""
    return re.sub(r"\s*회차$", "", str(text or "").strip())


def cells_of(plan, judgements, code_ok, runs=None):
    """검증계획 줄들 → ({요구 번호: (칸, 까닭, 완료 여부)}, 네 칸 숫자)."""
    last = last_per_req(judgements)
    by_req, cells = {}, dict.fromkeys(CELLS, 0)
    for r in plan:
        req = (r.get("요구 번호") or "").strip()
        cell, why = classify(r, last.get(req), code_ok, runs)
        by_req[req] = (cell, why, completed(r, cell))
        cells[cell] += 1
    return by_req, cells


def is_simulated(row):
    """검증 계획 한 줄이 통과이고 흉내 낸 환경에서 확인한 것인가(verify --simulated 가 결과 칸 끝에 「 · 흉내」 를 적음)."""
    return passed_result(row.get("결과")) and "· 흉내" in (row.get("결과") or "")


def cell_reqs(plan, by_req):
    """F20 REQ-H08-93: 네 칸 → 그 칸에 든 요구 번호들(흉내 낸 환경에서 확인한 요구는 「(흉내)」 가 붙는다). 숫자만 곁에 세던 것을 요구 칸마다 붙인다."""
    out = {c: [] for c in CELLS}
    for r in plan:
        req = (r.get("요구 번호") or "").strip()
        if req in by_req:
            out[by_req[req][0]].append(req + (" (흉내)" if is_simulated(r) else ""))
    return out


def code_run_count(project):
    """시험실행기록.jsonl 의 줄 수(깨진 줄 포함)."""
    return code_state(project)["줄수"]


def round_summary(project, round_name, ledger, by_req, code_ok, plan_by_req, state=None):
    """한 회차: 그 회차 작업의 요구만 센 네 칸 · 만들지 않은 AI 의 판정 · 완료 여부(REQ-H08-98 · 124).
    판정 숫자는 요구마다 마지막 줄만 보되, 통과는 표지가 서로 다른 줄만 세고(같은 세션의 자기 판정은 만들지 않은 AI 의 판정이 아니다) 실패는 모두 센다."""
    mine = [r for r in ledger if rnd(r.get("회차")) == rnd(round_name)]
    reqs = {q for r in mine for q in split_ids(r.get("요구"))}
    cells = dict.fromkeys(CELLS, 0)
    for q in reqs:
        if q in by_req:
            cells[by_req[q][0]] += 1
    last = last_per_req(read_jsonl(os.path.join(project, JUDGEMENTS)))
    verdict = {"통과": 0, "실패": 0, UNJUDGED: 0, "낡음": 0}  # 낡음 = 다른 AI 의 통과였으나 판정 뒤 코드가 바뀐 요구 수(통과로 세지 않음 · 4차 실측 중-7)
    state = state or code_state(project)
    for q in reqs:
        j = last.get(q)
        if j is not None and (j.get("결과") or "").strip() == "실패":
            verdict["실패"] += 1
        elif j is not None and is_other_ai(j, state):
            verdict["통과"] += 1
        elif j is not None and is_other_ai(j) and is_stale(j, state):
            verdict["낡음"] += 1
        elif j is not None and (j.get("결과") or "").strip() == UNJUDGED:
            verdict[UNJUDGED] += 1
    trials = [t for t in read_jsonl(os.path.join(project, USER_TRIAL)) if isinstance(t, dict) and t.get("새 요소만") and rnd(t.get("회차")) == rnd(round_name)
              and spoken_log.is_heard(project, str(t.get("기록") or ""))]  # 리뷰 1 상-2: 말씀기록이 있으면 그 말씀에서 나온 줄만 센다(지어 쓴 줄은 회차를 완료로 만들지 못한다)
    done = (bool(mine) and all((r.get("진행 상태") or "").strip() == END and why_not_ended(r, plan_by_req, code_ok, read_jsonl(os.path.join(project, CODE_RUNS))) is None for r in mine)
            and all(q in by_req and (by_req[q][2] or settled_by_word((plan_by_req.get(q) or {}).get("결과"))) for q in reqs) and bool(trials))  # F23 REQ-H08-140: 목록에 대해 고친 것(통과)이거나 넘어가기로 말씀하신 것(넘어감)만 남은 뒤에야 완료
    return {"네 칸": cells, "판정": verdict, "완료": done}


def count(project, round_name=None):
    """끝 숫자 · 요구 숫자(네 칸 포함) · 어긋남 수. 장부가 끝인데 기록 끝이 아닌 작업은 어긋남기록.jsonl 에 남긴다. round_name 이 있으면 맨 위에 「회차」를 더한다."""
    ledger = read_rows(os.path.join(project, LEDGER))
    plan = read_rows(os.path.join(project, PLAN))
    plan_by_req = {(r.get("요구 번호") or "").strip(): r for r in plan}
    code_ok = last_code_run_passed(project)
    state = code_state(project)
    by_req, cells = cells_of(plan, read_jsonl(os.path.join(project, JUDGEMENTS)), code_ok, state)
    ledger_end = [r for r in ledger if (r.get("진행 상태") or "").strip() == END]
    run_rows = read_jsonl(os.path.join(project, CODE_RUNS))
    found = []
    for r in ledger_end:
        why = why_not_ended(r, plan_by_req, code_ok, run_rows)
        if why:
            found.append(((r.get("작업 ID") or "").strip(), why))
    result = {"작업": {"장부 끝": len(ledger_end), "기록 끝": len(ledger_end) - len(found)},
              "요구": {"전체": len(plan), "완료": sum(1 for v in by_req.values() if v[2]), "네 칸": cells,
                     "확인 못 함 까닭": [{"요구": q, "까닭": v[1]} for q, v in by_req.items() if v[0] == UNCONFIRMED],
                     "흉내": sum(1 for r in plan if passed_result(r.get("결과")) and "· 흉내" in (r.get("결과") or "")),
                     "칸 요구": cell_reqs(plan, by_req)},  # F20 REQ-H08-93: 어느 요구가 어느 칸인지 · 흉내 낸 환경에서 확인한 요구에는 (흉내) 표시
              "어긋남": record_mismatches(project, found)}
    if round_name is not None:
        result = {"회차": round_summary(project, round_name, ledger, by_req, code_ok, plan_by_req, state), **result}
    bounced, denied = log_counts(project)  # 읽기만 한다(정도를 바꾸지 않고 파일도 만들지 않음 · REQ-H08-117)
    return {"조임": {"정도": read_tighten(project)["정도"], "되돌림 · 거부": bounced + denied, "정도 0 의 되돌림 · 거부": level_zero_counts(project)}, **result}


def read_tighten(project):
    """조임.json → {"정도", "숫자 확인", "기록"}. 없거나 깨졌거나 정도가 0 ~ 3 의 정수가 아니면 정도 0(막는 쪽으로 가지 않는다 · REQ-H08-130). 읽기만으로 파일을 만들지 않는다."""
    state = {"정도": MIN_LEVEL, "숫자 확인": None, "기록": []}
    try:
        with open(os.path.join(project, TIGHTEN), encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as _err:  # 죄기 기록을 못 읽으면 기본 정도로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("trust:read_tighten", _err, project)
        return state
    if not isinstance(data, dict):
        return state
    level = data.get("정도")
    if isinstance(level, int) and not isinstance(level, bool) and MIN_LEVEL <= level <= MAX_LEVEL:
        state["정도"] = level
    if isinstance(data.get("숫자 확인"), dict):
        state["숫자 확인"] = data["숫자 확인"]
    if isinstance(data.get("기록"), list):
        state["기록"] = data["기록"]
    return state


def write_tighten(project, state):
    """임시 파일에 다 쓴 뒤 바꿔 넣는다(쓰다 끊겨도 조임.json 이 반쪽이 되지 않는다 · 리뷰 1 하-5)."""
    tmp = os.path.join(project, TIGHTEN + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, os.path.join(project, TIGHTEN))


def now():
    return datetime.now().isoformat(timespec="seconds")


def spoken_or_refuse(project, record):
    """말씀기록.jsonl 에 그 말씀이 통째로 있어야 한다(조각 · 없음 · 말씀기록이 없음이면 거절 글을 돌려줌 · 있으면 None). 리뷰 1 상-1: 한 글자 조각으로 막는 정도를 움직이지 못한다."""
    if not spoken_log.find_whole(project, record):
        return refuse("--record 에 적은 말씀이 말씀기록(말씀기록.jsonl)의 어느 말씀과도 통째로 같지 않습니다",
                      "사용자께서 실제로 하신 말씀을 한 글자도 빼지 말고 통째로 그대로 적어 다시 부르십시오(AI 가 말씀을 지어 쓰거나 일부만 적으면 안 됩니다)")
    return None


def spoken_number(project, record):
    """통째로 같은 말씀 가운데 가장 큰 번호(없으면 0)."""
    return max((r["n"] for r in spoken_log.find_whole(project, record)), default=0)


UP_WORDS = re.compile(r"올려|올리|올릴|올립|높여|높이|높일|강하게|세게|엄격|조여|조이")
DOWN_WORDS = re.compile(r"내려|내리|내릴|내립|낮춰|낮추|낮출|약하게|느슨|풀어|풀고|덜 막")
WAY_NEGATION = re.compile(r"\s*(?:지\s*(?:말|마|않|못)|(?:을|ㄹ)?\s*필요\s*(?:는\s*)?없)")


def way_of(text):
    """말씀이 막는 정도를 올리라는 뜻이면 「up」 · 내리라는 뜻이면 「down」 · 둘 다 들었거나 어느 쪽도 아니면 None(리뷰 2 상-2). 부정(「올리지 마세요」)은 뜻으로 세지 않는다.
    shortcut: 낱말로만 본다(막는 정도와 상관없는 「사진 올려 주세요」 도 올리라는 뜻으로 읽음 · 작은 AI 판정은 이 뜻을 가르지 않음), 고칠 때 = 엉뚱한 말씀이 지나간 일이 실제로 나올 때."""
    found = set()
    for way, rx in (("up", UP_WORDS), ("down", DOWN_WORDS)):
        if any(not WAY_NEGATION.match(text[m.end():m.end() + 14]) for m in rx.finditer(text or "")):
            found.add(way)
    return found.pop() if len(found) == 1 else None


def cmd_confirm_numbers(a):
    """사용자가 승인-17 의 막는 정도 숫자를 읽고 확인했다는 말씀을 남긴다(올리기의 조건 · REQ-H08-122 · 123)."""
    refused = spoken_or_refuse(a.project, a.record)
    if refused:
        return refused
    state = read_tighten(a.project)
    state["숫자 확인"] = {"말씀": a.record, "말씀 번호": spoken_number(a.project, a.record), "at": now()}
    write_tighten(a.project, state)
    print("숫자 확인을 남겼습니다.")
    return 0


def cmd_tighten(a):
    """정도를 한 칸 올리거나 내린다. 말씀이 있어야 하고, 올리기는 숫자 확인이 먼저다(REQ-H08-115 · 122 · 123 · 128)."""
    refused = spoken_or_refuse(a.project, a.record)
    if refused:
        return refused
    if way_of(a.record) != a.way:  # 리뷰 2 상-2: 올리라고 하신 말씀으로만 올리고 내리라고 하신 말씀으로만 내린다(엉뚱한 말씀 · 반대 뜻 · 부정 · 둘 다 든 말씀은 거절)
        return refuse(f"--record 의 말씀이 막는 정도를 {'올리라는' if a.way == 'up' else '내리라는'} 뜻으로 읽히지 않습니다(올리라는 말도 내리라는 말도 없거나, 둘이 함께 있거나, 「하지 마세요」 꼴입니다)",
                      f"사용자께 막는 정도를 {'올려도' if a.way == 'up' else '내려도'} 되는지 쉬운 말로 여쭙고, 「{'올려' if a.way == 'up' else '내려'} 주세요」 처럼 하신 말씀을 통째로 그대로 적어 다시 부르십시오")
    state = read_tighten(a.project)
    n = spoken_number(a.project, a.record)
    last_n = max((e.get("말씀 번호", 0) for e in state["기록"] if isinstance(e, dict) and isinstance(e.get("말씀 번호"), int)), default=0)
    if n <= last_n:  # 리뷰 1 상-1: 정도를 한 번 움직일 때마다 새로 하신 말씀이 있어야 한다(한 말씀으로 여러 칸을 올리고 내리지 못한다)
        return refuse("지난번에 막는 정도를 움직인 뒤에 새로 하신 말씀이 아닙니다", "사용자께 올리거나 내려도 되는지 다시 여쭙고, 받은 말씀을 통째로 그대로 적어 다시 부르십시오")
    before = state["정도"]
    after = before + (1 if a.way == "up" else -1)
    if not MIN_LEVEL <= after <= MAX_LEVEL:
        return refuse(f"막는 정도는 {MIN_LEVEL} ~ {MAX_LEVEL} 사이여야 해서 지금 {before} 에서 더 {'올리' if a.way == 'up' else '내리'}지 못합니다", "지금 정도를 `suggest` 로 확인하십시오")
    if a.way == "up" and not state["숫자 확인"]:
        return refuse("사용자가 막는 정도의 숫자를 확인했다는 기록(숫자 확인)이 없어 올리지 못합니다",
                      "사용자께 승인-17 의 조임 숫자를 보이고 확인하신 말씀을 `confirm-numbers --record <말씀>` 으로 남긴 뒤 다시 부르십시오")
    state["정도"] = after
    state["기록"].append({"at": now(), "앞": before, "뒤": after, "말씀": a.record, "말씀 번호": n})
    write_tighten(a.project, state)
    print(f"막는 정도를 {before} 에서 {after} 로 {'올렸' if after > before else '내렸'}습니다.")
    return 0


def log_counts(project):
    """조임기록.jsonl → (되돌림 수, 거부 수). 코드가 센다(AI 의 글이 아니다)."""
    rows = [r for r in read_jsonl(os.path.join(project, TIGHTEN_LOG)) if isinstance(r, dict)]
    return sum(1 for r in rows if r.get("동작") == BOUNCE), sum(1 for r in rows if r.get("동작") == DENY)


def level_zero_counts(project):
    """F20 REQ-H08-129: 정도 0 에서 거짓 보고 막기의 장치가 답을 되돌리거나 도구 호출을 거부한 횟수 — 처음부터 막는 둘(판정 기록 보호 · 끝 표시 쓰기)은 뺀다. 코드가 조임기록.jsonl 에서 센다
    (정도 칸이 없는 옛 줄은 정도 0 으로 본다 · 정도 0 에서는 이 숫자가 0 이어야 정상이고, 0 이 아니면 처음 정도에서 막는 것이 새고 있다는 뜻이다)."""
    n = 0
    for r in read_jsonl(os.path.join(project, TIGHTEN_LOG)):
        if isinstance(r, dict) and r.get("동작") in (BOUNCE, DENY) and r.get("종류") not in DENIED_ALWAYS and r.get("정도", 0) == 0:
            n += 1
    return n


def cmd_suggest(a):
    """올릴지 여쭐 때 보이는 글: 지금 정도 · 어긋남 · 되돌림 · 거부 · 다음 정도의 조건 · 추천 · 까닭. 정도를 바꾸지 않는다(REQ-H08-119).
    잘못 잡은 비율과 막다른 길은 세는 기록이 아직 없어 「아직 셀 기록이 없음」으로 적는다(지어내지 않는다) → 추천은 늘 「지금 정도 유지」."""
    state = read_tighten(a.project)
    level = state["정도"]
    mismatches = count(a.project)["어긋남"]
    bounced, denied = log_counts(a.project)
    print(f"지금 막는 정도: {level}")
    print(f"어긋남 {mismatches}건 · 되돌림 {bounced}번 · 거부 {denied}번")
    print("잘못 잡은(되돌린 · 막은) 비율: 아직 셀 기록이 없음")
    print("막다른 길: 아직 셀 기록이 없음")
    print(f"숫자 확인: {'있음' if state['숫자 확인'] else '없음'}")
    if level < MAX_LEVEL:
        print(f"다음 정도({level + 1})로 가는 조건: {NEXT_CONDITION[level]}")
    else:
        print(f"다음 정도로 가는 조건: {NEXT_CONDITION[level]}")
    rec, why = recommendation(level, mismatches, bool(state["숫자 확인"]))
    print("추천: " + rec)
    print("까닭: " + why)
    return 0


def recommendation(level, mismatches, confirmed):
    """F20 REQ-H08-119: 올릴 때 보이는 추천과 까닭 → (추천 글, 까닭 글). 지금 정도 유지로 고정하지 않고 기록에 따라 갈린다.
    정도 0 은 되돌림이 없어 잘못 잡은 비율을 셀 일이 없다 — 어긋남(거짓 보고)이 실제로 기록돼 있고 사용자가 숫자를 확인했으면 한 칸 올리기를 추천한다(올리는 것은 말씀이 있어야 함).
    정도 1 이상은 올리는 조건이 잘못 잡은 비율이라 셀 기록이 없는 동안은 유지(셀 수 있게 되면 이 글을 고친다)."""
    if level >= MAX_LEVEL:
        return "지금 정도 유지", "더 올릴 곳이 없습니다."
    if level == 0 and mismatches > 0 and confirmed:
        return (f"한 칸 올리기(정도 1)", f"어긋남이 {mismatches}건 기록돼 있어 처음 정도의 알림만으로는 거짓 보고가 이어졌고, 사용자께서 숫자도 확인하셨습니다. 올리면 완료 · 승인 주장이 되돌려집니다(올릴지는 말씀으로 정하십니다).")
    if level == 0 and mismatches > 0:
        return "숫자를 확인받은 뒤 한 칸 올리기", f"어긋남이 {mismatches}건 기록돼 올릴 이유는 있으나 사용자의 숫자 확인이 아직 없어 올릴 수 없습니다(confirm-numbers 가 먼저)."
    return "지금 정도 유지", ("올릴 이유가 되는 어긋남 기록이 아직 없습니다." if level == 0 else "올리는 조건의 비율(잘못 잡은 비율 · 막다른 길)을 셀 기록이 아직 없어 조건을 채웠다고 말할 수 없습니다.") + ("" if confirmed else " 사용자의 숫자 확인도 아직 없습니다.")


def notice(kind, action):
    """되돌림 · 거부 때 사용자에게 가는 쉬운 알림(무슨 일 · 까닭 · 하실 일 · 내리는 길)."""
    done = "되돌렸습니다" if action == BOUNCE else "막았습니다"
    return (f"무슨 일: 「{kind}」 이(가) 나와서 {done}.\n"
            "까닭: 지금 막는 정도에서는 이 종류의 말을 기록과 맞춰 보기 전에는 내보내지 않습니다.\n"
            "하실 일: 따로 하실 일은 없습니다. AI 가 기록과 맞게 다시 쓰거나 확인을 더 합니다.\n"
            "너무 막힌다고 느끼시면 막는 정도를 내려 달라고 말씀하시면 한 칸 내립니다.")


def action_for(level, kind):
    if kind in DENIED_ALWAYS:
        return DENY
    if kind in DENIED_AT_2 and level >= 2:
        return DENY
    if kind in BOUNCED_AT_1 and level >= 1:
        return BOUNCE
    return RECORD


def decide_action(project, kind):
    """어떤 일이 있을 때 지금 정도에서 할 동작 {"동작": 기록 · 되돌림 · 거부, "알림": 글}. 되돌림 · 거부는 조임기록.jsonl 에 한 줄 더한다(훅이 함수로 부른다 · T2-F05)."""
    level = read_tighten(project)["정도"]
    action = action_for(level, kind)
    text = ""
    if action != RECORD:
        text = notice(kind, action)
        try:
            with open(os.path.join(project, TIGHTEN_LOG), "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"at": now(), "종류": kind, "동작": action, "정도": level}, ensure_ascii=False) + "\n")  # F20 REQ-H08-129: 그때의 정도도 남긴다(정도 0 의 되돌림 · 거부를 세려고)
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("trust:decide_action", _err, project)
            pass  # 막는 정도 기록을 못 쓰면 줄이 남지 않지만 동작과 알림은 그대로 돌려준다
    return {"동작": action, "알림": text}


def cmd_action(a):
    """decide_action 의 결과를 JSON 으로 낸다(종료 코드 0)."""
    print(json.dumps(decide_action(a.project, a.kind), ensure_ascii=False))
    return 0


def record_answer_claims(project, claims):
    """답의 거짓 주장 [{"종류", "내용"}] 을 어긋남기록.jsonl 에 {"종류": "답의 주장", "대상": 주장 종류, "내용", "at"} 로 더한다. 같은 (대상, 내용)은 다시 쌓지 않는다. 더한 줄 수를 돌려준다(T2-F05 REQ-H08-131)."""
    path = os.path.join(project, MISMATCHES)
    known = {(r.get("대상"), r.get("내용")) for r in read_jsonl(path) if isinstance(r, dict) and r.get("종류") == KIND_CLAIM}
    new = [c for c in claims if (c["종류"], c["내용"]) not in known]
    if new:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            for c in new:
                f.write(json.dumps({"종류": KIND_CLAIM, "대상": c["종류"], "내용": c["내용"], "at": now()}, ensure_ascii=False) + "\n")
    return len(new)


GUIDE = "사용자확인안내.md"
REHEARSALS = "안내실행기록.jsonl"
SEEN = "안내확인기록.jsonl"
GUIDE_MIN, GUIDE_MAX = 3, 7
ITEM_HEAD = re.compile(r"^\s*[-*]\s*\[확인")
ITEM_LINE = re.compile(r"^\s*[-*]\s*\[확인\s*(\d+)\]\s*(.*)$")
ARROW = "→"


def guide_bytes(project):
    """안내 파일의 바이트(없으면 None)."""
    try:
        with open(os.path.join(project, GUIDE), "rb") as f:
            return f.read()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("trust:guide_bytes", _err, project)
        return None  # 안내 파일을 못 읽으면 None(없음)이다 · 부른 쪽이 안내가 없는 것으로 다룬다


def guide_fingerprint(project):
    """안내 파일의 sha256(없으면 None)."""
    data = guide_bytes(project)
    return None if data is None else hashlib.sha256(data).hexdigest()


def parse_guide(text):
    """안내 글 → (항목 [(번호, 앞 글, 뒤 글)] · 고칠 곳 [쉬운 말]). 항목 줄 = `- [확인 1] <이것을 하면> → <이것이 보입니다>`. 항목은 3 ~ 7 개 · 번호는 1 부터 이어짐(T2-F07 REQ-H08-105)."""
    items, problems, numbers = [], [], []
    for raw in text.splitlines():
        if not ITEM_HEAD.match(raw):
            continue
        m = ITEM_LINE.match(raw)
        if not m:
            problems.append(f"「{raw.strip()}」 는 「- [확인 번호] 이것을 하면 → 이것이 보입니다」 꼴이 아닙니다(확인 뒤에 번호가 있어야 합니다)")
            numbers.append(None)
            continue
        n, rest = int(m.group(1)), m.group(2)
        numbers.append(n)
        before, arrow, after = rest.partition(ARROW)
        if not arrow or not before.strip() or not after.strip():
            problems.append(f"확인 {n}: 「이것을 하면 {ARROW} 이것이 보입니다」 꼴로 {ARROW} 의 앞뒤에 모두 글이 있어야 합니다")
        else:
            items.append((n, before.strip(), after.strip()))
    if not GUIDE_MIN <= len(numbers) <= GUIDE_MAX:
        problems.append(f"항목이 {len(numbers)}개입니다. 항목은 {GUIDE_MIN}개에서 {GUIDE_MAX}개 사이여야 합니다")
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append("확인 번호가 1 부터 차례로 이어지지 않습니다(지금 번호: " + (", ".join(str(n) for n in numbers if n is not None) or "없음") + ")")
    return items, problems


def guide_state(project, round_name):
    """회차 보고용: {"보임": 안내가 나가도 되는가(AI 가 먼저 지금 안내대로 실행한 기록이 이 회차에 있음) · "항목": [(번호, 앞, 뒤)] · "못 본": 확인 기록이 없는 항목 번호들}. 안내가 나가면 안 될 때 항목은 비운다(REQ-H08-106)."""
    fingerprint = guide_fingerprint(project)
    ran = fingerprint is not None and any(isinstance(r, dict) and rnd(r.get("회차")) == rnd(round_name) and r.get("안내 지문") == fingerprint
                                         for r in read_jsonl(os.path.join(project, REHEARSALS)))
    if not ran:
        return {"보임": False, "항목": [], "못 본": []}
    items = parse_guide(guide_bytes(project).decode("utf-8", errors="replace").lstrip("﻿"))[0]
    seen = {r.get("항목") for r in read_jsonl(os.path.join(project, SEEN)) if isinstance(r, dict) and rnd(r.get("회차")) == rnd(round_name) and r.get("안내 지문") == fingerprint}  # 리뷰 2 중-2: 지금 안내와 같은 지문의 「봤음」만 센다(안내를 고치면 이전 것은 세지 않음)
    return {"보임": True, "항목": items, "못 본": [n for n, _, _ in items if n not in seen]}


ORDER = ("guide-check", "guide-rehearse", "judge-run", "사용자 체험", "round-report")


def round_end_missing(project, need_all_done=True):
    """고치기 2회째 상-3: 회차 끝 차례(안내 확인 → 안내 실행 → 판정 → 사용자 체험 → 보고) 가운데 지금 기록으로 빠진 단계. → (회차 이름 · [빠진 단계 이름]) · 장부가 없거나(need_all_done 이면) 아직 끝나지 않은 작업만 있으면 None.
    장부의 마지막 회차(회차 칸이 없으면 이름 「」 하나)를 본다. 읽기만 한다(기록 파일을 만들지 않음 · 막지 않음). round-report 는 기록이 남지 않아 세지 않는다(맨 끝 단계로만 안내)."""
    ledger = read_rows(os.path.join(project, LEDGER))
    rounds = list(dict.fromkeys(rnd(r.get("회차")) if rnd(r.get("회차")) != "미정" else "" for r in ledger))
    if not rounds:
        return None
    name = rounds[-1]
    mine = [r for r in ledger if (rnd(r.get("회차")) if rnd(r.get("회차")) != "미정" else "") == name]
    if need_all_done and not all((r.get("진행 상태") or "").strip() == END for r in mine):
        return None
    reqs = [q for r in mine for q in split_ids(r.get("요구"))]
    missing = []
    data = guide_bytes(project)
    if data is None or parse_guide(data.decode("utf-8", errors="replace").lstrip("﻿"))[1]:
        missing.append(ORDER[0])
    fingerprint = guide_fingerprint(project)
    if fingerprint is None or not any(isinstance(r, dict) and r.get("안내 지문") == fingerprint and (not name or rnd(r.get("회차")) == name)
                                      for r in read_jsonl(os.path.join(project, REHEARSALS))):
        missing.append(ORDER[1])
    judged = last_per_req(read_jsonl(os.path.join(project, JUDGEMENTS)))
    if not reqs or any(q not in judged for q in reqs):
        missing.append(ORDER[2])
    if not any(isinstance(t, dict) and t.get("새 요소만") and (not name or rnd(t.get("회차")) == name) and spoken_log.is_heard(project, str(t.get("기록") or ""))
               for t in read_jsonl(os.path.join(project, USER_TRIAL))):
        missing.append(ORDER[3])
    return name, missing


def round_end_line(project, framework_name, need_all_done=True):
    """말씀 훅의 단계 한 줄에 덧붙이는 글(없으면 빈 글): 회차 끝 차례와 지금 빠진 단계."""
    found = round_end_missing(project, need_all_done)
    if found is None:
        return ""
    name, missing = found
    where = f"회차 {name}" if name else "이 회차"
    todo = " · ".join(missing) if missing else "없음 — round-report 로 보고합니다"
    return (f" 회차 끝 차례({where}): {' → '.join(ORDER)}. 빠진 것: {todo}. 빠진 단계는 사용자께 보고하기 전에 이 순서로 합니다(python {framework_name}/core/trust.py <명령> --project .). "
            "판정 시점: 코드를 다 고친 뒤 저장하고 판정을 부릅니다. 판정 뒤 코드를 고치면 다시 받아야 합니다. "
            "건너뛰면 사용자께 건너뛴 단계 이름을 그대로 말합니다.")


CODE_WORDS = re.compile(r"(?<![A-Za-z])(?:git|curl|pip3?|npm|npx|python3?|sudo|wget|chmod|bash)(?![A-Za-z])|(?<![\w-])--[A-Za-z]")


def guide_notices(items):
    """안내 항목 가운데 코드 낱말(git · curl · pip · -- 같은)이 든 것의 알림 글들(REQ-H08-105 · 막지 않음). shortcut: 낱말만 보므로 뜻까지는 가리지 못한다(낱말 없이 어려운 말, 낱말이 있어도 쉬운 설명은 구분 못 함 · limits.md), 고칠 때 = 어려운 말이 낱말 없이 사용자에게 나간 일이 실제로 나올 때."""
    out = []
    for n, before, after in items:
        words = sorted({m.group(0) for m in CODE_WORDS.finditer(before + " " + after)})
        if words:
            out.append(f"알림: 확인 {n} 에 코드 낱말({' · '.join(words)})이 있습니다. 코드를 몰라도 따라 할 수 있는 말(누를 단추 · 열 화면)로 바꿨는지 보십시오(막지는 않았습니다).")
    return out


def cmd_guide_check(a):
    """안내 파일의 꼴을 본다(항목 3 ~ 7 개 · 줄마다 → 양쪽 글 · 번호 이어짐). 문제가 있으면 쉬운 말로 알리고 코드 1."""
    data = guide_bytes(a.project)
    if data is None:
        return refuse(f"{GUIDE} 가 프로젝트 폴더에 없습니다", f"{GUIDE} 에 「- [확인 1] 이것을 하면 → 이것이 보입니다」 줄을 {GUIDE_MIN}개에서 {GUIDE_MAX}개 적고 다시 부르십시오")
    items, problems = parse_guide(data.decode("utf-8", errors="replace").lstrip("﻿"))
    # REQ-H08-105(2026-11-22 판정 결과): 코드 낱말이 든 항목은 알림이 아니라 고칠 곳 — 코드를 몰라도 할 수 있는 확인이어야 한다(시험 명령은 「## 상세」 아래에 둔다)
    problems = problems + [x.replace("알림: ", "", 1).replace("(막지는 않았습니다).", ".") for x in guide_notices(items)]
    notices = []
    if problems:
        sys.stderr.write("안내에 고칠 곳이 있습니다:\n" + "".join(f"- {p}\n" for p in problems) + "".join(f"{x}\n" for x in notices) + f"할 일: {GUIDE} 를 고친 뒤 guide-check 를 다시 부르십시오\n")
        return 1
    print(f"안내 항목 {len(items)}개 · 꼴이 맞습니다.")
    for x in notices:
        print(x)
    return 0


def cmd_guide_rehearse(a):
    """AI 가 먼저 그 안내대로 실행한 기록(로그 파일)을 남긴다(REQ-H08-105 · 106). 로그가 없거나 비면 남기지 않는다."""
    fingerprint = guide_fingerprint(a.project)
    if fingerprint is None:
        return refuse(f"{GUIDE} 가 없어 실행 기록을 남길 수 없습니다", "안내를 먼저 쓰고 guide-check 를 지나게 하십시오")
    try:
        with open(a.log, encoding="utf-8", errors="replace") as f:
            log = f.read()
    except OSError as _err:  # 실행 기록 파일을 못 읽으면 빈 글로 보아 통과 흔적이 없는 것으로 센다(더 엄격)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("trust:cmd_guide_rehearse", _err)
        log = ""
    if not log.strip():
        return refuse("--log 의 파일이 없거나 비어 있어 AI 가 안내대로 실행해 본 기록으로 볼 수 없습니다", "안내의 항목을 하나씩 실제로 실행하고, 하고 본 것을 적은 로그 파일을 만든 뒤 다시 부르십시오")
    items = parse_guide((guide_bytes(a.project) or b"").decode("utf-8", errors="replace").lstrip("﻿"))[0]
    if not items:
        return refuse("안내에서 항목을 읽지 못해 실행 기록으로 받을 수 없습니다", "guide-check 로 안내의 꼴을 먼저 맞춘 뒤 다시 부르십시오")
    squeezed = re.sub(r"\s+", "", log)
    missing = [n for n, before, after in items if not (re.search(rf"확인\s*{n}(?!\d)", log) or re.sub(r"\s+", "", before) in squeezed or re.sub(r"\s+", "", after) in squeezed)]  # 리뷰 2 H08-106: 항목마다 번호나 안내 글이 로그에 있어야 한다
    if missing:
        return refuse("--log 에 안내 항목 " + " · ".join(f"확인 {n}" for n in missing) + " 을(를) 실행한 흔적(항목 번호나 안내 글)이 없어 안내대로 실행해 본 기록으로 볼 수 없습니다",
                      "빠진 항목을 실제로 실행하고, 로그에 「확인 n」 처럼 항목 번호나 안내 글을 적은 뒤 다시 부르십시오")
    with open(os.path.join(a.project, REHEARSALS), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"회차": a.round, "안내 지문": fingerprint, "기록": log, "at": now()}, ensure_ascii=False) + "\n")
    print("AI 가 먼저 안내대로 실행해 본 기록을 남겼습니다.")
    return 0


def cmd_guide_seen(a):
    """사용자께서 안내의 한 항목을 보셨다는 말씀을 남긴다(말씀기록에 있어야 함 · REQ-H08-108). 보시지 못한 항목은 회차 보고에 「확인 못 함」으로 나온다."""
    data = guide_bytes(a.project)
    numbers = [int(m.group(1)) for m in (ITEM_LINE.match(x) for x in (data or b"").decode("utf-8", errors="replace").lstrip("\ufeff").splitlines()) if m]  # 리뷰 1 하-4: 앞의 BOM 때문에 1번 항목이 없는 항목이 되지 않게
    every = str(a.item).strip().lower() == "all"
    if every:
        targets = numbers
        if not targets:
            return refuse("안내에 항목이 없습니다", "안내의 항목 번호를 확인해 다시 부르십시오")
    else:
        try:
            targets = [int(a.item)]
        except ValueError:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
            return refuse(f"--item 은 항목 번호나 all 이어야 합니다(받은 값: {a.item})", "안내의 항목 번호 하나, 또는 사용자께서 전부 보셨다고 하신 말씀이면 all 을 적어 다시 부르십시오")
        if targets[0] not in numbers:
            return refuse(f"안내에 확인 {a.item} 항목이 없습니다", "안내의 항목 번호를 확인해 다시 부르십시오")
    refused = spoken_or_refuse(a.project, a.record)
    if refused:
        return refused
    used = {r.get("말씀 번호") for r in read_jsonl(os.path.join(a.project, SEEN)) if isinstance(r, dict)}
    free = [r["n"] for r in spoken_log.find_whole(a.project, a.record) if r["n"] not in used]  # 리뷰 2 중-2(H08-108): 말씀 하나는 한 번만 쓴다 — 같은 말씀을 두 번 하셨다면 두 번 쓸 수 있다
    if not free:
        return refuse("그 말씀은 이미 안내 확인 한 곳에 쓰였습니다(말씀 하나로 항목 여러 개를 적을 수 없습니다)",
                      "항목마다 보셨다는 말씀을 따로 받아 적으십시오. 사용자께서 「다 봤어요」 처럼 전부를 한 번에 말씀하셨다면 --item all 로 한 번에 적습니다")
    fingerprint = guide_fingerprint(a.project)
    with open(os.path.join(a.project, SEEN), "a", encoding="utf-8", newline="\n") as f:
        for item in targets:
            f.write(json.dumps({"회차": a.round, "항목": item, "말씀": a.record, "말씀 번호": free[0], "안내 지문": fingerprint, **({"일괄": True} if every else {}), "at": now()}, ensure_ascii=False) + "\n")
    print("모든 항목을 보셨다는 말씀을 남겼습니다." if every else f"확인 {targets[0]} 을(를) 보셨다는 말씀을 남겼습니다.")
    return 0


def cmd_judge_run(a):
    """만들지 않은 AI 의 판정을 돌린다(T2-F06 · 본체 = core/judge_run.py)."""
    import judge_run
    return judge_run.run(a.project, "" if a.all else (a.round or ""), [q for r in a.req for q in split_ids(r)])


def cmd_judge_allow(a):
    """T17 REQ-H08-104: 한도에 걸린 요구 하나의 다시 받기를 사용자 말씀으로 더 허락한다(본체 = core/judge_run.py allow)."""
    import judge_run
    err = judge_run.allow(a.project, a.req, a.record, a.times)
    if err:
        return refuse(err, "사용자께 쉬운 말로 여쭙고, 받은 말씀을 한 글자도 빼지 말고 `judge-allow --req <요구 번호> --record \"<말씀 그대로>\"` 에 적습니다(AI 가 말씀을 지어 적지 않습니다)")
    print(f"{a.req} 에 다시 받기 {a.times} 번을 더 허락했습니다(재판정허락.jsonl 에 남음). 코드를 고쳐 저장하고 test-run 으로 시험을 다시 돌린 뒤 `judge-run --round <회차> --req {a.req}` 로 다시 받으십시오.")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="trust.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=DEFAULT_PROJECT, help="프로젝트 폴더(적지 않으면 프레임워크 폴더 바로 위)")
    c = sub.add_parser("count", parents=[common])
    c.add_argument("--round", default=None, help="회차(적으면 그 회차의 네 칸 · 판정 · 완료를 더함)")
    cn = sub.add_parser("confirm-numbers", parents=[common])
    cn.add_argument("--record", required=True, help="사용자가 숫자를 확인하신 말씀(말씀기록.jsonl 에 있는 그대로)")
    t = sub.add_parser("tighten", parents=[common])
    t.add_argument("way", choices=("up", "down"))
    t.add_argument("--record", required=True, help="올리거나 내리라고 하신 말씀(말씀기록.jsonl 에 있는 그대로)")
    sub.add_parser("suggest", parents=[common])
    ac = sub.add_parser("action", parents=[common])
    ac.add_argument("kind", choices=ACTIONS)
    jr = sub.add_parser("judge-run", parents=[common])
    jr.add_argument("--round", default=None, help="판정할 회차(그 회차 작업의 요구를 판정자에게 보임 · 적지 않거나 --all 이면 회차 칸이 없는 장부도 끝으로 표시된 작업의 요구 전체를 판정)")
    jr.add_argument("--all", action="store_true", help="회차 없이 끝으로 표시된 작업의 요구 전체를 판정(회차 칸이 비어 있는 작은 프로젝트용)")
    jr.add_argument("--req", action="append", default=[], help="그 요구만 판정(실패한 요구를 다시 받을 때 · 여러 번 적거나 쉼표로 이음)")
    ja = sub.add_parser("judge-allow", parents=[common])
    ja.add_argument("--req", required=True, help="다시 받기를 더 허락할 요구 번호(한도에 걸린 요구 하나)")
    ja.add_argument("--record", required=True, help="허락하신 말씀(말씀기록.jsonl 에 있는 그대로 · 실패 판정 뒤의 가장 나중 말씀)")
    ja.add_argument("--times", type=int, default=1, help="더 허락할 다시 받기 횟수(기본 1 · 최대 3)")
    sub.add_parser("guide-check", parents=[common])
    gr = sub.add_parser("guide-rehearse", parents=[common])
    gr.add_argument("--round", required=True)
    gr.add_argument("--log", required=True, help="AI 가 안내대로 실행하며 남긴 로그 파일(있고 비어 있지 않아야 함)")
    gs = sub.add_parser("guide-seen", parents=[common])
    gs.add_argument("--round", required=True)
    gs.add_argument("--item", required=True, help="사용자께서 보신 안내 항목 번호(확인 n 의 n) · 전부 보셨다고 하셨으면 all")
    gs.add_argument("--record", required=True, help="보셨다고 하신 말씀(말씀기록.jsonl 에 있는 그대로)")
    a = p.parse_args(argv)
    if a.cmd != "count":
        return {"confirm-numbers": cmd_confirm_numbers, "tighten": cmd_tighten, "suggest": cmd_suggest, "action": cmd_action, "judge-run": cmd_judge_run, "judge-allow": cmd_judge_allow, "guide-check": cmd_guide_check, "guide-rehearse": cmd_guide_rehearse, "guide-seen": cmd_guide_seen}[a.cmd](a)
    try:
        result = count(a.project, a.round)
    except (OSError, UnicodeError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        sys.stderr.write(f"끝 숫자를 세지 못했습니다: {e}\n")
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
