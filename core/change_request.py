"""변경 요청이 오면 새 작업 시작을 멈춘다(T1-B101 REQ-H09-01 · REQ-H09-03 · 핵심 · 도구에 묶이지 않음).

멈춤 표시 = 프로젝트 폴더의 pause.json {"at", "excerpt"(말씀 앞 120자 또는 AI 가 적은 까닭), "reason"}.
다시 시작 기록 = 프로젝트 폴더의 change_log.jsonl (한 줄에 JSON 하나 · {"at", "excerpt", "note"}).
부르는 곳 = adapters/claude-code/prompt_hook.py(말씀을 받는 순간) · hook.py(도구를 부르기 전) · stop_hook.py(답을 끝낼 때)
· 명령줄 = status · pause --reason · resume --note. 시험 = adapters/claude-code/test_change_request.py.

2회차 D11(T2-B101 · T2-B102): 멈출 때 pause.json 에 「바뀐 것」(git status 의 바뀐 파일) · 「검증하지 않은 작업」(작업장부의 진행 중 · 끝 작업 가운데 요구가
검증계획에서 통과 · 완료로 시작하지 않는 것) · 「돌아갈 상태」(HEAD 저장 해시 · 없으면 versions.jsonl 마지막 이름 · 없으면 「없음」)를 남기고 status 가 셋을 따로 보인다.
다시 시작(resume)은 멈춘 뒤에 쓴 변경분석.md(줄 머리 「새 요청:」 · 「관계:」 · 「영향 범위:」 · 「고칠 단계:」)가 있어야 하고,
말씀기록.jsonl 이 있으면 --note 가 그 기록의 말씀 속에 있어야 한다. 시험 = adapters/claude-code/test_round2_d11.py.
"""
import csv
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))  # report_fields · spoken_log · progress 를 같은 폴더에서 부른다
from report_fields import fields_in  # noqa: E402
PAUSE = os.path.join(PROJECT, "pause.json")
LOG = os.path.join(PROJECT, "change_log.jsonl")
ANALYSIS = os.path.join(PROJECT, "변경분석.md")
APPROVAL = os.path.join(PROJECT, "승인.json")  # 승인 기록: protect_guard.py 와 같이 파일이 있으면 승인한 것으로 본다
ANALYSIS_FIELDS = ("새 요청", "관계", "영향 범위", "고칠 단계")
STATE_KEYS = ("바뀐 것", "검증하지 않은 작업", "돌아갈 상태")
LIST_MAX = 50  # 멈춤 표시에 싣는 목록 길이 상한
EXCERPT_MAX = 120
CHANGE_WORDS = ("바꿔", "바꾸", "바꿀", "고쳐", "고치", "수정", "빼 ", "빼줘", "빼주", "빼 주", "빼고", "빼자", "삭제", "지워", "지우", "없애", "추가", "더해",
                "넣어", "넣", "변경", "제거", "교체", "다르게", "새로 ", "대신", "말고", "취소", "멈춰", "멈추", "중단", "그만")  # 중-3: 어간 · 변경 · 제거 · 교체 더함
ENGLISH_WORDS = ("change", "modify", "remove", "delete", "add", "instead", "cancel", "stop")  # 낱말 경계로만(nonstop · address 는 아님)
CHANGE_RE = re.compile("|".join([re.escape(w) for w in CHANGE_WORDS if w not in ("중단", "그만")] + [r"중단(?!원|점)", r"그만(?!큼|한|치)"] + [rf"\b{w}\b" for w in ENGLISH_WORDS]), re.IGNORECASE)  # 리뷰 1 중-6: 「중단원」 · 「그만큼」 은 변경 요청 낱말도 아니다
USAGE = ("쓰는 법:\n"
         "  python <프레임워크 폴더>/core/change_request.py status\n"
         "  python <프레임워크 폴더>/core/change_request.py pause --reason \"<까닭>\"\n"
         "  python <프레임워크 폴더>/core/change_request.py resume --note \"<받아들인 방향>\"\n"
         "  python <프레임워크 폴더>/core/change_request.py resume-unrelated --reason \"<새 요청과 관계없다고 본 까닭>\"\n"
         "  python <프레임워크 폴더>/core/change_request.py analyze --request \"<새 요청>\" --unit \"<요구 하나>\"(요구마다 한 번씩) --relation-base \"<기준과의 관계>\" --relation-task \"<작업과의 관계>\" "
         "--relation-code \"<코드와의 관계>\" --relation-check \"<검증 결과와의 관계>\" --scope \"<영향 범위>\" --fix-stage \"<고칠 단계>\"\n"
         "  python <프레임워크 폴더>/core/change_request.py confirm-notes | sync-skip --part <기준|작업 계획|검증 계획> --reason \"<고칠 것이 없는 까닭>\"")


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


# T2-S06 REQ-H09-30: 멈추라는 말(어느 단계에서든 바로 멈춤). 뒤에 부정이 붙은 꼴(「멈추지 말고」 · 「그만두지 마세요」 · 「중단하지 않아도」 · 「멈출 필요 없어요」 · 「멈추라는 게 아니라」)은 멈춤 말이 아니다.
# shortcut: 낱말로만 알아봄(「멈추면 어떻게 되나요」 같은 질문도 멈춤 말로 셈 · 멈춤은 resume 한 번이면 풀려 잘못 멈춰도 비용이 작다), 고칠 때 = 놓친 말투가 실측될 때 낱말을 넓힌다
STOP_WORD = r"(?:멈춰|멈추|멈춥|멈출|멈춤|그만(?!큼|한|치)|중단(?!원|점)|스톱|\bstop\b)"  # 리뷰 1 중-6: 「중단원 평가」 · 「그만큼 쉽게」 처럼 다른 낱말의 앞부분은 멈춤 말이 아니다
STOP_NEGATION = r"\s*(?:지\s*(?:말|마|않|못)|(?:을|ㄹ)?\s*필요\s*(?:는\s*)?없|라는\s*(?:게|건|것|말)\s*(?:은\s*)?아니)"
NEGATED_STOP_RE = re.compile(r"[가-힣a-zA-Z]{0,2}" + STOP_WORD + r"[가-힣]{0,2}" + STOP_NEGATION, re.IGNORECASE)
STOP_RE = re.compile(STOP_WORD, re.IGNORECASE)


def _plain(text):
    """백틱으로 감싼 코드 글은 낱말 찾기에서 뺀다."""
    return re.sub(r"`[^`\n]*`", " ", re.sub(r"```.*?```", " ", text or "", flags=re.S))


RESUME_RE = re.compile(r"다시|이어")
RESUME_NEGATION = re.compile(r"(?:다시|이어)[가-힣 ]{0,6}지\s*(?:말|마|않|못)")


def is_resume_request(text):
    """다시 시작하라는 말인가(리뷰 2 중-4: 멈춘 뒤의 「중단한 작업 다시 시작해 주세요」 는 멈춤 번호를 새로 적지 않는다). 「다시 하지 마세요」 꼴은 아니다.
    shortcut: 낱말(다시 · 이어)로만 본다 — 이미 멈춰 있을 때만 쓰이므로 「다시는 하지 말고 멈춰요」 같은 말이 멈춤을 놓치게 하지는 않지만 멈춤 번호가 새로 안 적힌다."""
    plain = _plain(text)
    return bool(RESUME_RE.search(plain)) and not RESUME_NEGATION.search(plain)


def is_stop_request(text, verdict=None):
    """멈추라는 말인가(REQ-H09-30). verdict = 작은 AI 판정 — stop_request 칸이 참 · 거짓이면 그 값을 쓰고, 없으면(None · 옛 판정기) 낱말로 물러난다."""
    if isinstance(verdict, dict) and isinstance(verdict.get("stop_request"), bool):
        return verdict["stop_request"]
    return bool(STOP_RE.search(NEGATED_STOP_RE.sub(" ", _plain(text))))


# shortcut: 판정이 없을 때(꺼짐 · 실패 · 시간 넘김) 낱말로만 알아봄(잘못 멈추면 resume 한 번 · 「글자를 키워 주세요」 같은 낱말 없는 변경 요청은 놓치고 「추가 질문이 있어요」는 잘못 멈춤), 고칠 때 = 판정이 흔들리거나 비용이 부담될 때 판정 방식을 다시 정한다
def is_change_request(text, verdict=None):
    """verdict = 작은 AI 판정(core/ai_judge.py judge("utterance", 말씀)) — 있으면 그 change_request 값을 쓰고 낱말은 보지 않는다(2회차 D13 후속)."""
    if verdict is not None:
        return verdict["change_request"]
    # 백틱으로 감싼 코드 글(`git add` · ``` 울타리)은 낱말 찾기에서 뺀다(1회차 · D3 · D6 오탐)
    plain = NEGATED_STOP_RE.sub(" ", _plain(text))  # 「멈추지 말고」 같은 부정문의 멈춤 낱말은 변경 요청 낱말로 세지 않는다(T2-S06)
    return bool(CHANGE_RE.search(plain))


# G6d 리뷰 2 중-12: 「앞 답 끝 300 글자의 물음표로 멈춤을 끄는」 낱말 판정(answers_ai_question)을 없앴다 — 대답인지 새 변경 요청인지는 작은 AI 판정의 answers_question 칸이 가른다(core/ai_judge.py).


def approved():
    """첫 승인 뒤인가: 승인.json 이 있으면 참 — 내용을 읽지 못해도 protect_guard.py 처럼 승인한 것으로 본다(막는 쪽)."""
    return os.path.exists(APPROVAL)


def paused():
    """멈춤 표시가 있으면 그 내용(dict), 없으면 None. 표시 파일이 깨졌으면 멈춘 것으로 본다(막는 쪽)."""
    if not os.path.exists(PAUSE):
        return None
    try:
        with open(PAUSE, encoding="utf-8") as f:
            record = json.load(f)
        if isinstance(record, dict):
            return record
    except (OSError, ValueError) as _err:  # 표시 파일이 읽히지 않으면 아래에서 「읽지 못함」 표시가 든 기록을 돌려준다 · 멈춘 것으로 본다(막는 쪽)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:paused", _err)
        pass
    return {"at": "", "excerpt": "(멈춤 표시 파일을 읽지 못함)", "reason": "표시 파일이 깨져 있음"}


def _git(*args):
    """프로젝트 폴더에서 git 을 불러 나온 글(UTF-8)을 돌려준다. git 이 없거나 저장소가 아니거나 실패하면 None. GIT_* 환경 변수는 지운다."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=PROJECT, capture_output=True, env=env, timeout=15)
    except (OSError, subprocess.SubprocessError) as _err:  # git 을 못 부르거나 실패하면 None(모르는 것)으로 돌려준다 · 호출한 쪽이 git 없는 길로 물러나거나 값 없음으로 처리한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:_git", _err)
        return None
    return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else None


def _changed_files():
    """git status --porcelain 의 바뀐 파일 줄 목록(프로젝트 폴더 안만 · 저장소가 아니면 빈 목록)."""
    out = _git("status", "--porcelain", "--", ".")
    return [line.rstrip("\r") for line in (out or "").split("\n") if line.strip()][:LIST_MAX]


def _unverified_tasks():
    """작업장부.csv 의 진행 중 · 끝 작업 가운데 이어진 요구가 검증계획.csv 에서 통과 · 완료로 시작하지 않는 것의 목록(파일이 없으면 빈 목록)."""
    from progress import LEDGER, PLAN, read_table
    from spec_pipeline import split_ids
    ledger, plan = os.path.join(PROJECT, LEDGER), os.path.join(PROJECT, PLAN)
    if not (os.path.exists(ledger) and os.path.exists(plan)):
        return []
    results = {(r.get("요구 번호") or "").strip(): (r.get("결과") or "").strip() for r in read_table(plan)[2]}
    out = []
    for row in read_table(ledger)[2]:
        if row.get("진행 상태") not in ("진행 중", "끝"):
            continue
        open_reqs = [q for q in split_ids(row.get("요구")) if not results.get(q, "").startswith(("통과", "완료"))]
        if open_reqs:
            out.append(f"{row.get('작업 ID')} ({row.get('진행 상태')} · 요구 {' '.join(open_reqs)} 아직 검증되지 않음)")
    return out[:LIST_MAX]


def _return_point():
    """돌아갈 상태 = HEAD 저장 해시 · 없으면 versions.jsonl 마지막 이름 · 없으면 「없음」."""
    head = (_git("rev-parse", "HEAD") or "").strip()
    if head:
        return head
    name = ""
    try:
        with open(os.path.join(PROJECT, "versions.jsonl"), encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    rec = json.loads(raw)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 마지막 정상 줄의 이름을 쓴다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("change_request:_return_point", _err)
                    continue
                if isinstance(rec, dict) and rec.get("name"):
                    name = str(rec["name"])
    except OSError as _err:  # 올린 기록 파일이 없으면 이름을 모른 채 아래에서 「없음」 을 돌려준다 · 돌아갈 상태를 못 정한 것이 사용자 글에 「없음」 으로 보인다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:_return_point", _err)
        pass
    return name or "없음"


def keep_state():
    """멈출 때 남길 세 가지 {바뀐 것, 검증하지 않은 작업, 돌아갈 상태}. 무엇이 실패해도 멈추기를 막지 않는다."""
    state = {"바뀐 것": [], "검증하지 않은 작업": [], "돌아갈 상태": "없음"}
    for key, fn in (("바뀐 것", _changed_files), ("검증하지 않은 작업", _unverified_tasks), ("돌아갈 상태", _return_point)):
        try:
            state[key] = fn()
        except Exception as _err:  # 상태를 못 모아도 멈추기는 한다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    return state


# shortcut: 분석 내용이 맞는지 · 영향 범위가 빠짐없는지는 기계로 못 보고 칸이 있는지 · 멈춘 뒤에 쓴 파일인지(수정 시각, 초 단위)만 봄, 회차 끝 리뷰(D13)에서 다시 본다
def analysis_problem(held):
    """다시 시작 전 변경분석.md 검사. 문제가 없으면 None, 있으면 알림 글."""
    how = (f"변경분석.md 를 프로젝트 폴더에 쓰고(줄 머리 {' · '.join(f'「{n}:」' for n in ANALYSIS_FIELDS)} — 끝난 단계까지 포함해 영향을 설명) 사용자께 보인 뒤 다시 부르십시오. "
           "`change_request.py analyze` 로 쓰면 요구 단위 · 관계 네 칸이 빠지지 않고 사용자께 보일 「확정 전에 확인하실 것」 도 함께 나옵니다.")
    if not os.path.exists(ANALYSIS):
        return "변경분석.md 가 없어 다시 시작하지 않았습니다. 요청 분석이 끝나기 전에는 멈춘 작업을 다시 시작하지 않습니다. " + how
    try:
        at = datetime.datetime.fromisoformat(str((held or {}).get("at") or "")).timestamp()
    except ValueError as _err:  # 시각을 못 읽으면 모름(None)으로 두고 부르는 쪽이 그 조건을 걸지 않거나 더 엄격하게 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:analysis_problem", _err)
        at = None
    if at is not None and os.path.getmtime(ANALYSIS) < at:
        return "변경분석.md 가 멈추기 전에 쓴 것이라 다시 시작하지 않았습니다. 이번 말씀에 맞춰 새로 쓰십시오. " + how
    with open(ANALYSIS, encoding="utf-8", errors="replace") as f:
        text = f.read()
    got = fields_in(text, ANALYSIS_FIELDS)
    missing = [n for n in ANALYSIS_FIELDS if not got.get(n)]
    if missing:
        return f"변경분석.md 에 빠진 칸이 있어 다시 시작하지 않았습니다: {' · '.join(missing)}. " + how
    relation = relation_problem(text)  # F24 REQ-H09-06 · 07 · 14
    if relation:
        return relation + " " + how
    return None


# ---- F24: 요구 단위 · 관계 네 칸 · 확정 전에 확인하실 것 · 함께 갱신 ----
UNIT_FIELD = "요구 단위"
RELATION_FIELDS = ("기준 관계", "작업 관계", "코드 관계", "검증 결과 관계")
NEW_FIELDS = (UNIT_FIELD,) + RELATION_FIELDS
PART_OF = {"기준 관계": "기준", "작업 관계": "작업 계획", "검증 결과 관계": "검증 계획"}  # 관계 칸 → 함께 갱신 대상(코드 관계는 코드라 이 셋에 없다)
def _cells(text):
    """분석 글에서 새 칸(요구 단위 · 관계 네 칸)만 {이름: 글}로 — 값이 다음 칸 머리 앞에서 끊기도록 옛 칸 이름까지 함께 읽는다."""
    got = fields_in(text, ANALYSIS_FIELDS + NEW_FIELDS)
    return {n: got[n] for n in NEW_FIELDS if n in got}


NONE_WORD = re.compile(r"^(?:관계\s*없음|상관\s*없음)\s*[:：\-—·]?\s*(.*)$", re.S)


# shortcut: 칸이 모두 있고 「관계없음」 칸마다 까닭이 있는지까지 코드가 보고(옛 꼴 「관계:」 한 칸 분석도 칸이 빠진 것으로 거절 · REQ-H09-11), 칸의 내용이 맞는지 · 관계없음 판단이 맞는지는 못 본다(사용자가 「확정 전에 확인하실 것」 으로 봄 · 지침 + limits.md), 고칠 때 = 칸만 채우고 관계를 빠뜨리는 일이 실제로 나올 때
def relation_problem(text):
    """분석의 칸 검사 → 문제 글 또는 None. 요구 단위 · 관계 네 칸이 하나도 없는 옛 꼴도 칸이 빠진 것으로 본다."""
    got = _cells(text)
    missing = [n for n in NEW_FIELDS if not got.get(n)]
    if missing:
        return (f"변경분석.md 의 새 요청 분석 칸이 비어 있거나 빠졌습니다: {' · '.join(missing)}. 요구 단위는 새 요청을 가장 작은 요구 하나씩으로 나눈 목록이고, "
                "관계 네 칸은 기존 기준 · 작업 · 코드 · 검증 결과와 새 요청의 관계를 칸마다 따로 적습니다(관계가 없으면 「관계없음: 까닭」).")
    bare = [n for n in RELATION_FIELDS if NONE_WORD.match(got[n]) and not NONE_WORD.match(got[n]).group(1).strip()]
    if bare:
        return f"변경분석.md 의 {' · '.join(bare)} 칸이 「관계없음」 만 적고 까닭이 없습니다 — 「관계없음: 왜 관계없다고 보았는지」 로 적습니다(관계없음은 AI 가 판단한 것이라 까닭을 사용자께 보입니다)."
    return None


def relation_cells(text):
    """새 꼴 분석의 관계 네 칸 → {칸 이름: 글}(옛 꼴이면 빈 dict)."""
    got = _cells(text)
    return {n: got[n] for n in RELATION_FIELDS if got.get(n)}


def update_parts(text):
    """새 꼴 분석에서 「관계없음」 이 아닌 칸이 가리키는 함께 갱신 대상(기준 · 작업 계획 · 검증 계획)."""
    cells = relation_cells(text)
    return [PART_OF[n] for n in RELATION_FIELDS if n in PART_OF and n in cells and not NONE_WORD.match(cells[n])]


def confirm_notes_text(text, started=()):
    """ 「그 밖: 변경 요청 결정」: 사용자께 방향을 여쭙기 전에 보이는 「확정 전에 확인하실 것」(변경분석에서 코드가 채운다). started = 지금 진행 중인 작업 ID 들."""
    got = fields_in(text, ANALYSIS_FIELDS + NEW_FIELDS)
    cells = relation_cells(text)
    none_cells = [f"{n}: {NONE_WORD.match(v).group(1).strip()}" for n, v in cells.items() if NONE_WORD.match(v)]
    third = "없음(관계없다고 본 칸이 없습니다)"
    if none_cells:
        third = " · ".join(none_cells) + (f" — 다시 시작할 작업: {' · '.join(started)}" if started else "")
    lines = ["확정 전에 확인하실 것 — 변경 요청",
             f"1. 영향받는 곳(이미 끝난 단계 포함): {' '.join((got.get('영향 범위') or '(비어 있음)').split())}",
             f"2. 고칠 단계: {' '.join((got.get('고칠 단계') or '(비어 있음)').split())}",
             f"3. 관계없다고 보고 다시 시작한 작업과 까닭: {third}"]
    if got.get(UNIT_FIELD):
        lines.append(f"(새 요청의 요구 단위: {' '.join(got[UNIT_FIELD].split())})")
    return "\n".join(lines)


def _analysis_sha():
    try:
        with open(ANALYSIS, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]
    except OSError as _err:  # 변경분석.md 가 없거나 못 읽으면 지문 없음(None)이다 · 분석이 없으면 사용자께 보일 「확인하실 것」 도 없어 지문이 필요하지 않다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:_analysis_sha", _err)
        return None


def mark_notes_shown():
    """멈춰 있으면 pause.json 에 지금 변경분석.md 의 지문을 「분석 보임」 으로 적는다(다시 시작이 이 지문과 맞는지 본다). 멈춰 있지 않거나 못 쓰면 아무것도 하지 않는다."""
    held = paused()
    sha = _analysis_sha()
    if held is None or sha is None or not os.path.exists(PAUSE):
        return
    held["분석 보임"] = sha
    with open(PAUSE, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(held, ensure_ascii=False) + "\n")


def notes_problem(held):
    """분석은 「확정 전에 확인하실 것」 을 보인 뒤 다시 시작한다 → 문제 글 또는 None(분석 꼴과 상관없음)."""
    if not os.path.exists(ANALYSIS):  # 변경분석.md 가 없으면 보일 「확인하실 것」 이 없다(분석이 없는 것은 relation_problem · 다시 시작 관문이 따로 막는다)
        return None
    if (held or {}).get("분석 보임") == _analysis_sha():
        return None
    return ("변경분석.md 가 사용자께 보인 「확정 전에 확인하실 것」 이후에 바뀌었거나 아직 보이지 않았습니다. `change_request.py confirm-notes` 로 지금 분석에서 만든 글을 사용자께 보이고(방향이 달라지지 않았으면 바뀐 곳만 알립니다), "
            "resume 을 다시 부릅니다.")


def sync_problem(project):
    """REQ-H09-11: 다시 시작할 때 관계가 있다고 한 판(기준 · 작업 계획 · 검증 계획)이 그 뒤 바뀌지 않았으면 문제 글(없으면 None). 건너뛴 대상(sync-skip)은 뺀다. 옛 꼴로 다시 시작했으면 None."""
    if os.path.exists(os.path.join(project, "pause.json")):
        return None
    last, skipped = None, {}
    try:
        with open(os.path.join(project, "change_log.jsonl"), encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    rec = json.loads(raw)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄로 마지막 판을 찾는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("change_request:sync_problem", _err, project)
                    continue
                if not isinstance(rec, dict):
                    continue
                if isinstance(rec.get("판"), dict):
                    last, skipped = rec, {}
                elif rec.get("함께 갱신 건너뜀") and last is not None:
                    skipped[rec["함께 갱신 건너뜀"]] = rec.get("까닭", "")
    except OSError as _err:  # 변경 기록을 못 읽으면 알릴 것이 없다(None) · 함께 갱신을 권하는 참고 알림이라 읽기 실패가 사용자 일을 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:sync_problem", _err, project)
        return None
    parts = [p for p in ((last or {}).get("함께 갱신") or []) if p not in skipped]
    if not parts:
        return None
    now = baseline_digest(project)
    stale = [p for p in parts if now.get(p) == last["판"].get(p)]
    if not stale:
        return None
    return (f"다시 시작할 때 관계가 있다고 본 {' · '.join(stale)} 이(가) 그 뒤 바뀌지 않았습니다 — 방향을 정한 뒤에는 기준 · 작업 계획 · 검증 계획이 함께 맞춰 갱신되어야 합니다. "
            f"그 문서를 이 방향에 맞게 고치거나, 고칠 것이 없으면 `change_request.py sync-skip --part <{' | '.join(stale)}> --reason \"<고칠 것이 없는 까닭>\"` 로 까닭을 남깁니다(사용자께 그 까닭을 알립니다).")


FINISHED_STAGE = re.compile(r"끝난 단계|마친 단계|이전 단계|지난 단계|앞 단계|앞선 단계")


# shortcut: 「영향 범위」 칸에 끝난 단계 낱말이 있는지만 봄(내용이 맞는지는 못 보고, 막지 않고 알림만 냄 — 기존 분석 쓰는 시험 · 쓰는 곳을 깨지 않으려고), 고칠 때 = 낱말만 채우는 일이 실측될 때 다시 시작 전 막는 쪽으로 올린다
def finished_stage_notice():
    """다시 시작할 때 변경분석.md 의 「영향 범위」 칸이 이전에 끝난 단계를 다뤘는지 낱말로 본다(2회차 D20 REQ-H09-08). 다뤘으면 None, 아니면 알림 글."""
    try:
        with open(ANALYSIS, encoding="utf-8", errors="replace") as f:
            scope = fields_in(f.read(), ANALYSIS_FIELDS).get("영향 범위", "")
    except OSError as _err:  # 변경분석.md 가 없으면 영향 범위를 볼 수 없어 알림을 내지 않는다(None) · 알림만 하는 검사다(위 shortcut)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:finished_stage_notice", _err)
        return None
    if FINISHED_STAGE.search(scope):
        return None
    return ("알림: 변경분석.md 의 「영향 범위」에 이전에 끝난 단계 이야기가 없습니다. 끝난 단계까지 포함해 영향받는 범위를 사용자께 설명해야 하니, "
            "영향받는 끝난 단계가 없으면 「끝난 단계: 없음」이라고 적어 두십시오.")


def late_stage_notice():
    """G6b 중-9: 검증 · 배포와 운영 단계에서 받아들인 변경은 코드만 바뀌고 명세 고침과 저장이 빠지기 쉽다(체험 말 39 · 40) → 다시 시작하는 자리에서 절차를 알린다. 그 앞 단계이면 빈 글.
    shortcut: 알림만 한다(명세를 실제로 고쳤는지 · 저장했는지는 끝낼 때의 검사 몫이 아니다), 빠진 일이 실측에서 또 나오면 끝 검사로 건다."""
    try:
        from stage_guard import STAGES, current
        stage = current(PROJECT)
        if STAGES.index(stage) < STAGES.index("검증"):
            return ""
    except Exception as _err:  # 단계 기록이나 단계 모듈을 못 읽으면 알림을 내지 않는다(빈 글) · 알림만 하는 안내라 막지 않으며 단계에 따른 막기는 stage_guard 가 따로 한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""
    return (f"알림: 지금은 {stage} 단계입니다. 받아들인 변경으로 코드를 고치려면 먼저 작업 하나 단위의 작은 수정이면 `stage.py small --record <말씀 원문> --note <한 줄>` 로, 아니면 `stage.py back` 으로 고칠 단계로 간 뒤에 고칩니다. "
            "고친 뒤에는 ① 사람용명세.md 에 그 변경을 한 줄 반영하고 ② 저장(git commit)하고 ③ 시험 통과 기록을 남겨야 끝난 것입니다 — 명세 반영과 저장이 없으면 끝났다고 보고하지 않고 빠진 것을 그대로 알립니다.")


PARTS = ("기준", "작업 계획", "검증 계획")  # 방향을 정한 뒤 함께 맞춰 갱신되어야 하는 셋(REQ-H09-11)


def _sha(data):
    return hashlib.sha256(data).hexdigest()[:12]


# shortcut: 판은 파일 내용의 지문으로만 비교(사람용명세 · 기계용명세 · 설계계획 = 기준 · 작업장부의 구조 칸 = 작업 계획 · 검증계획의 결과를 뺀 칸 = 검증 계획), 한 곳을 고쳐 다른 곳이 맞춰 바뀌어야 하는지 뜻은 못 봄 · 일부만 바뀌면 끝까지 알리고 풀 방법이 따로 없음, 거슬리면 다음 변경 말씀으로 다시 시작할 때 새로 잡힌다
def baseline_digest(project):
    """기준 · 작업 계획 · 검증 계획의 지금 판(지문). 파일이 없으면 「없음」."""
    out = {}
    blobs = []
    for name in ("사람용명세.md", "기계용명세.json", "설계계획.md"):
        try:
            with open(os.path.join(project, name), "rb") as f:
                blobs.append(name.encode("utf-8") + b"\0" + f.read())
        except OSError as _err:  # 못 읽는 파일은 기준 지문에서 뺀다 · 읽을 수 있게 된 뒤에는 지문이 달라져 바뀐 것으로 센다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("change_request:baseline_digest", _err, project)
            pass
    out["기준"] = _sha(b"\1".join(blobs)) if blobs else "없음"
    ledger = os.path.join(project, "작업장부.csv")
    try:
        from spec_pipeline import plan_version
        out["작업 계획"] = plan_version(ledger) if os.path.exists(ledger) else "없음"
    except Exception as e:  # 지문을 못 내면 「없음」 이 아니라 못 읽었다고 적는다(앞 지문과 달라 바뀐 것으로 세는 쪽 · 2026-11-20 REQ-H07-71)
        out["작업 계획"] = f"읽지 못함({type(e).__name__})"
    plan = os.path.join(project, "검증계획.csv")
    try:
        with open(plan, encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.reader([ln for ln in f.read().splitlines() if not ln.startswith("#")]) if r]
        skip = rows[0].index("결과") if rows and "결과" in rows[0] else None  # 검증 결과가 쌓이는 것은 계획이 바뀐 것이 아니다
        out["검증 계획"] = _sha(json.dumps([[c for i, c in enumerate(r) if i != skip] for r in rows], ensure_ascii=False).encode("utf-8"))
    except FileNotFoundError:  # 검증 계획 파일이 아직 없으면 정말 없음
        out["검증 계획"] = "없음"
    except (OSError, ValueError) as e:  # 있는데 못 읽으면 「없음」 이 아니라 못 읽었다고 적는다(2026-11-20 REQ-H07-71)
        out["검증 계획"] = f"읽지 못함({type(e).__name__})"
    return out


def sync_notice(project=None):
    """다시 시작한 뒤 기준 · 작업 계획 · 검증 계획 가운데 일부만 바뀌었으면 알림 글(2회차 D20 REQ-H09-11). 멈춰 있거나 다시 시작한 적이 없거나 아무것도 · 모두 바뀌었으면 None."""
    project = project or PROJECT
    if os.path.exists(os.path.join(project, "pause.json")):
        return None
    last = None
    try:
        with open(os.path.join(project, "change_log.jsonl"), encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    rec = json.loads(raw)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄로 마지막 다시 시작 기록을 찾는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("change_request:sync_notice", _err, project)
                    continue
                if isinstance(rec, dict) and isinstance(rec.get("판"), dict):
                    last = rec
    except OSError as _err:  # 변경 기록을 못 읽으면 알릴 것이 없다(None) · 일부만 바뀐 것을 알리는 참고 알림이라 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_request:sync_notice", _err, project)
        return None
    if last is None:
        return None
    now = baseline_digest(project)
    changed = [n for n in PARTS if now.get(n) != last["판"].get(n)]
    if not changed or len(changed) == len(PARTS):
        return None
    return (f"알림: 마지막 다시 시작({last.get('at', '')}) 뒤 기준 · 작업 계획 · 검증 계획 가운데 일부만 바뀌었습니다(바뀐 것: {' · '.join(changed)}). "
            f"방향을 정한 뒤에는 셋이 함께 맞춰 갱신되어야 하니, 아직 안 바뀐 {' · '.join(n for n in PARTS if n not in changed)}이 이 방향에 맞는지 살피고 필요하면 고쳐 사용자께 보이십시오.")


def spoken_problem(note, held=None):
    """말씀기록.jsonl 이 있을 때 --note 가 멈춘 뒤에 한 말씀 속에 있는지(멈추게 한 요청 글 자체는 방향이 아님 · D11 실측). 문제가 없으면 None, 있으면 알림 글."""
    import spoken_log
    after = (held or {}).get("말씀 번호") or 0
    from mandate import STOP_WORDS
    own = not STOP_WORDS.search(note or "")  # 2026-11-29 관점 3-4: 멈추게 한 변경 요청 말씀 자체도 방향이다 — 다만 「멈춰」 같은 멈춤 말씀은 방향이 아니다
    if not os.path.exists(os.path.join(PROJECT, spoken_log.LOG_NAME)) or any(r["n"] > after or (own and r["n"] == after) for r in spoken_log.find_whole(PROJECT, note)):  # 리뷰 1 상-1: 조각이 아니라 말씀 전체
        return None
    if spoken_log.find_whole(PROJECT, note):  # 리뷰 2 중-4: 말씀은 기록에 있다 — 멈추게 한 말씀이거나 멈추기 전 말씀일 뿐이라 사실대로 말한다
        return ("그 말씀은 멈추게 한 말씀이거나 멈추기 전에 하신 말씀이라 다시 시작하지 않았습니다. 멈춘 뒤에 방향을 쉬운 말로 새로 여쭙고, 새로 받은 말씀을 그대로 적습니다. "
                "AI 가 말씀을 지어 적지 않습니다.")
    return ("받아들인 방향이 말씀 기록에 없어 다시 시작하지 않았습니다. 방향은 먼저 사용자께 쉬운 말로 여쭙고, 받은 말씀을 그대로 적습니다. "
            "AI 가 말씀을 지어 적지 않습니다.")


def pause(text, reason):
    from spoken_log import redact  # 고치기 2회째 중-7: 비밀값은 가린 글만 기록한다(앞 120자로 자르기 전에 가려 잘린 비밀값 조각이 남지 않게)
    record = {"at": _now(), "excerpt": redact(text or "")[:EXCERPT_MAX], "reason": redact(reason)}
    try:
        import spoken_log
        record["말씀 번호"] = max((r["n"] for r in spoken_log.read(PROJECT)), default=0)  # 다시 시작의 방향은 이 번호 뒤의 말씀이어야 한다
    except Exception as _err:  # 말씀 기록을 못 읽어도 멈추기는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    record.update(keep_state())
    with open(PAUSE, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def refresh_pause_number():
    """이미 멈춰 있을 때 새 멈춤 말씀이 오면 pause.json 의 「말씀 번호」를 지금 가장 큰 번호로 새로 적는다(리뷰 1 중-5: 그 말씀이 다시 시작의 방향으로 쓰이지 않게). 못 쓰면 아무것도 하지 않는다."""
    try:
        import spoken_log
        held = paused()
        if held is None or not os.path.exists(PAUSE):
            return
        held["말씀 번호"] = max((r["n"] for r in spoken_log.read(PROJECT)), default=0)
        with open(PAUSE, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(held, ensure_ascii=False) + "\n")
    except Exception as e:  # 멈추기는 이미 되어 있어 막지는 않지만, 새로 적지 못하면 다시 시작의 방향 대조가 옛 번호를 기준으로 하므로 알린다
        sys.stderr.write(f"알림: 멈춤 표시의 말씀 번호를 새로 적지 못했습니다({type(e).__name__}). 다시 시작할 때 방향 말씀 대조가 옛 번호 뒤의 말씀까지 방향으로 셀 수 있으니 방향은 멈춘 뒤에 새로 받은 말씀인지 직접 확인하십시오.\n")


def resume(note):
    """멈춤을 풀고 받아들인 방향을 기록한다. 멈춰 있지 않았으면 None."""
    held = paused()
    if held is None:
        return None
    from spoken_log import redact  # 고치기 2회째 중-7
    record = {"at": _now(), "excerpt": held.get("excerpt", ""), "note": redact(note)}
    try:
        record["판"] = baseline_digest(PROJECT)  # 2회차 D20 REQ-H09-11: 다시 시작할 때의 판 — 뒤에 일부만 바뀌었는지 견준다
        with open(ANALYSIS, encoding="utf-8", errors="replace") as f:
            record["함께 갱신"] = update_parts(f.read())  # F24 REQ-H09-11: 관계가 있다고 한 판은 그 뒤 함께 바뀌어야 한다(새 꼴 분석만 · 옛 꼴은 빈 목록)
    except Exception as _err:  # 판을 못 잡아도 다시 시작은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    with open(LOG, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    os.remove(PAUSE)
    return record


# shortcut: 「관계없음」은 변경분석.md 의 「관계:」 칸 글(관계없 · 상관없)과 영향 범위 칸에 작업 번호가 없는지로만 가린다(AI 가 영향 분석을 틀리게 쓰면 승인 없이 지나감 · H09-035 알려진 약점), 고칠 때 = 잘못 재개한 사례가 실측될 때 사용자 확인 줄을 더한다
UNRELATED = re.compile(r"관계\s*없|상관\s*없")
NEGATED = re.compile(r"(?:관계|상관)\s*없[^.\n]{0,12}(?:볼\s*수\s*없|할\s*수\s*없|않|아닙|아니|어렵)|관계\s*(?:가\s*)?있")  # 회차 끝 리뷰 1 중-8: 「관계없다고 볼 수 없습니다」 · 「관계가 있습니다」 는 관계없음이 아니다


def _ledger_ids():
    """작업장부.csv 의 (작업 ID 목록, 진행 중인 작업 ID 목록) — 장부가 없으면 둘 다 빈 목록."""
    from progress import LEDGER, read_table
    path = os.path.join(PROJECT, LEDGER)
    if not os.path.exists(path):
        return [], []
    rows = read_table(path)[2]
    ids = [(r.get("작업 ID") or "").strip() for r in rows if (r.get("작업 ID") or "").strip()]
    return ids, [(r.get("작업 ID") or "").strip() for r in rows if r.get("진행 상태") == "진행 중" and (r.get("작업 ID") or "").strip()]


def unrelated_problem(held):
    """3회차 E5 T3-B103 REQ-H09-13 · 14: 멈춘 작업이 새 요청과 관계없는지 영향 분석(변경분석.md)으로 본 문제 글(문제가 없으면 None). 분석이 먼저 있어야 한다."""
    problem = analysis_problem(held)
    if problem:
        return problem
    with open(ANALYSIS, encoding="utf-8", errors="replace") as f:
        got = fields_in(f.read(), ANALYSIS_FIELDS)
    if not UNRELATED.search(got["관계"]) or NEGATED.search(got["관계"]):
        return ("변경분석.md 의 「관계:」 칸이 새 요청과 멈춘 작업이 관계없다고 하지 않아 사용자의 다시 승인 없이는 다시 시작하지 않았습니다. "
                "관계가 있거나 모르면 사용자께 방향을 여쭙고 resume --note 로 다시 시작합니다.")
    inside = [t for t in _ledger_ids()[0] if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", got["영향 범위"] + " " + got["관계"])]
    if inside:
        return f"변경분석.md 의 영향 범위에 멈춘 작업({' · '.join(inside)})이 들어 있어 관계없다고 볼 수 없습니다. 사용자께 방향을 여쭙고 resume --note 로 다시 시작합니다."
    import work_plan  # 회차 끝 리뷰 1 중-8: 작업 번호 없이 파일만 적어도 진행 중 작업의 영향 범위와 겹치면 관계없다고 보지 않는다
    from progress import LEDGER, read_table
    path = os.path.join(PROJECT, LEDGER)
    touched = [(r.get("작업 ID") or "").strip() for r in (read_table(path)[2] if os.path.exists(path) else [])
               if r.get("진행 상태") == "진행 중" and work_plan.scopes_overlap(r.get("영향 범위") or "", got["영향 범위"])]
    if touched:
        return f"변경분석.md 의 영향 범위가 진행 중인 작업({' · '.join(touched)})의 영향 범위와 겹쳐 관계없다고 볼 수 없습니다. 사용자께 방향을 여쭙고 resume --note 로 다시 시작합니다."
    return None


def resume_unrelated(reason):
    """관계없는 멈춘 작업을 사용자의 다시 승인 없이 다시 시작하고(멈춤을 풂) 보고 글 세 칸을 돌려준다. 멈춰 있지 않으면 None."""
    held = paused()
    if held is None:
        return None
    from spoken_log import redact
    started = _ledger_ids()[1]
    record = {"at": _now(), "excerpt": held.get("excerpt", ""), "note": "관계없는 작업 다시 시작", "판단": "AI 영향 분석", "까닭": redact(reason), "작업": started}
    try:
        record["판"] = baseline_digest(PROJECT)
        with open(ANALYSIS, encoding="utf-8", errors="replace") as f:
            record["함께 갱신"] = update_parts(f.read())  # 관계없음으로 다시 시작해도 관계가 있다고 한 칸이 있으면(새 꼴 분석) 함께 갱신 대상
    except Exception as _err:  # 판을 못 잡아도 다시 시작은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    with open(LOG, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    os.remove(PAUSE)
    return {"다시 시작한 작업": " · ".join(started) or "멈춰 있던 작업 전체(진행 중인 작업 없음)", "상관없다고 본 까닭": reason.strip(),
            "멈춘 작업": f"「{held.get('excerpt', '')}」 때문에 멈췄던 작업" + (f"({' · '.join(started)})" if started else "")}


def cmd_analyze(args):
    """F24 REQ-H09-06 · 07: 새 요청을 요구 단위로 나누고 기존 기준 · 작업 · 코드 · 검증 결과와의 관계를 칸마다 따로 적어 변경분석.md 를 쓴다(빈 칸이면 쓰지 않고 거절). 쓴 뒤 「확정 전에 확인하실 것」 을 보인다."""
    import argparse
    p = argparse.ArgumentParser(prog="change_request.py analyze", add_help=False)
    p.add_argument("--request", default="")
    p.add_argument("--unit", action="append", default=[])
    for name in ("base", "task", "code", "check"):
        p.add_argument(f"--relation-{name}", default="")
    p.add_argument("--scope", default="")
    p.add_argument("--fix-stage", default="")
    a = p.parse_args(args)
    cells = {"기준 관계": a.relation_base, "작업 관계": a.relation_task, "코드 관계": a.relation_code, "검증 결과 관계": a.relation_check}
    units = [u.strip() for u in a.unit if u.strip()]
    flags = dict(zip(RELATION_FIELDS, ("base", "task", "code", "check")))
    blank = [n for n, v in (("새 요청(--request)", a.request), ("요구 단위(--unit · 요구 하나에 한 번씩)", " ".join(units)), ("영향 범위(--scope)", a.scope), ("고칠 단계(--fix-stage)", a.fix_stage),
                            *((f"{k}(--relation-{flags[k]})", v) for k, v in cells.items())) if not v.strip()]
    if blank:
        print("변경분석.md 를 쓰지 않았습니다 — 빈 칸이 있습니다: " + " · ".join(blank) + ". 관계가 없는 칸은 「관계없음: 왜 관계없다고 보았는지」 로 적습니다(칸마다 따로).", file=sys.stderr)
        return 1
    related = [n for n, v in cells.items() if not NONE_WORD.match(v.strip())]
    summary = ("관계 있음 — " + " · ".join(related) + " 칸 참고") if related else "관계없음 — 아래 네 칸 모두 관계없음(까닭은 칸마다)"
    one = lambda s: " ".join(s.split())  # noqa: E731
    text = "\n".join([f"새 요청: {one(a.request)}", f"{UNIT_FIELD}: " + " / ".join(one(u) for u in units), f"관계: {summary}",
                      *[f"{n}: {one(v)}" for n, v in cells.items()], f"영향 범위: {one(a.scope)}", f"고칠 단계: {one(a.fix_stage)}"]) + "\n"
    problem = relation_problem(text)
    if problem:
        print("변경분석.md 를 쓰지 않았습니다 — " + problem, file=sys.stderr)
        return 1
    with open(ANALYSIS, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("변경분석.md 를 썼습니다. 아래 글을 사용자께 그대로 보이고 어떻게 할지 여쭙니다(방향을 받은 뒤 resume --note 로 다시 시작합니다):")
    print(confirm_notes_text(text, _ledger_ids()[1]))
    mark_notes_shown()
    return 0


def cmd_confirm_notes():
    """F24 REQ-H09-08 · 09 · 14: 변경분석.md 에서 「확정 전에 확인하실 것」 을 만들어 보이고 보였다고 적는다. 분석에 문제가 있으면 먼저 고치게 한다."""
    problem = analysis_problem(paused())
    if problem:  # 분석이 없거나 빠진 칸이 있으면 확인할 것을 만들 수 없다 — 분석부터 고치게 한다
        print("확정 전에 확인하실 것을 만들지 않았습니다. " + problem, file=sys.stderr)
        return 1
    with open(ANALYSIS, encoding="utf-8", errors="replace") as f:
        text = f.read()
    print(confirm_notes_text(text, _ledger_ids()[1]))
    print("위 글을 사용자께 그대로 보이고 어떻게 할지 여쭙니다. 영향받는 곳이 빠졌는지 · 관계없다는 판단이 맞는지는 사용자가 보시고 정하십니다.")
    mark_notes_shown()
    return 0


def cmd_sync_skip(args):
    """F24 REQ-H09-11: 관계가 있다고 한 판에서 고칠 것이 없다고 보았으면 까닭을 남긴다(다시 시작 뒤 함께 갱신 관문이 그 대상을 건너뜀 · 까닭은 사용자께 알린다)."""
    if len(args) != 4 or args[0] != "--part" or args[2] != "--reason":
        print(USAGE, file=sys.stderr)
        return 2
    part, why = args[1].strip(), args[3].strip()
    if part not in ("기준", "작업 계획", "검증 계획") or not why:
        print("--part 는 기준 · 작업 계획 · 검증 계획 가운데 하나이고 --reason 은 비지 않아야 합니다.", file=sys.stderr)
        return 1
    from spoken_log import redact
    with open(LOG, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": _now(), "함께 갱신 건너뜀": part, "까닭": redact(why)}, ensure_ascii=False) + "\n")
    print(f"{part} 은(는) 고칠 것이 없다고 적었습니다(까닭: {why}). 사용자께 이 판단과 까닭을 그대로 알립니다.")
    return 0


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    if cmd == "analyze":
        return cmd_analyze(args)
    if cmd == "confirm-notes" and not args:
        return cmd_confirm_notes()
    if cmd == "sync-skip":
        return cmd_sync_skip(args)
    if cmd == "status" and not args:
        held = paused()
        if held is None:
            print("멈춰 있지 않습니다.")
            notice = sync_notice()  # 2회차 D20 REQ-H09-11
            if notice:
                print(notice)
        else:
            print(f"멈춰 있습니다: {held.get('excerpt', '')} (까닭: {held.get('reason', '')})")
            for key in STATE_KEYS:  # 셋을 따로 보인다(REQ-H09-04 · 05)
                value = held.get(key, "기록 없음")
                print(f"{key}: " + (" / ".join(str(v) for v in value) if isinstance(value, list) and value else "없음" if isinstance(value, list) else value))
        return 0
    if cmd == "resume-unrelated" and len(args) == 2 and args[0] == "--reason":  # 3회차 E5 T3-B103 REQ-H09-13 ~ 15 · 18: 사용자 말씀 없이 영향 분석으로 다시 시작(보고 세 칸을 보임)
        why = args[1].strip()
        held = paused()
        if held is None:
            print("멈춰 있지 않습니다. 다시 시작할 것이 없습니다.")
            return 0
        problem = "까닭이 비어 있습니다. 새 요청과 왜 관계없다고 보았는지 한 줄로 적어 주십시오." if not why else unrelated_problem(held)
        if problem:
            print(problem, file=sys.stderr)
            return 1
        report = resume_unrelated(why)
        print("관계없는 작업을 사용자의 다시 승인 없이 다시 시작합니다(영향 분석으로 판단). 아래 세 칸을 사용자께 그대로 알립니다.")
        for cell, value in report.items():
            print(f"{cell}: {value}")
        return 0
    flag = {"pause": "--reason", "resume": "--note"}.get(cmd)
    if flag and len(args) == 2 and args[0] == flag:
        text = args[1].strip()
        if not text:
            ask = " 받아들인 방향은 먼저 사용자께 쉬운 말로 여쭙고, 받은 말씀을 그대로 적습니다. AI 가 말씀을 지어 적지 않습니다." if cmd == "resume" else ""
            print("빈칸이라서 멈춤이나 다시 시작을 적지 않았습니다. 까닭이나 방향을 한 줄로 적어 주십시오." + ask + "\n" + USAGE, file=sys.stderr)
            return 1
        if cmd == "pause":
            pause(text, text)
            print(f"멈췄습니다: {text}")
            return 0
        held = paused()
        if held is None:
            print("멈춰 있지 않습니다. 다시 시작할 것이 없습니다.")
            return 0
        problem = analysis_problem(held) or notes_problem(held) or spoken_problem(text, held)  # 분석이 먼저, 확정 전에 확인하실 것을 보였는지(새 꼴 분석), 방향 말씀은 그다음
        if problem:
            print(problem, file=sys.stderr)
            return 1
        notice = finished_stage_notice()  # 막지 않는 알림(2회차 D20 REQ-H09-08)
        resume(text)
        print(f"다시 시작합니다. 받아들인 방향: {text}")
        if notice:
            print(notice)
        late = late_stage_notice()
        if late:
            print(late)
        return 0
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
