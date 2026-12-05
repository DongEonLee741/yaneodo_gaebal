"""4회차 F4a T4-B073 — 양방향 추적: 요구 ↔ 설계 계획 항목 ↔ 바뀐 파일과 저장 기록 ↔ 시험. (이름이 trace 가 아닌 것은 파이썬 기본 모듈 trace 와 겹치지 않게)

REQ-H07-114: 회차의 첫 작업을 시작할 때 그 회차의 체크리스트(요구 번호 · 문장 · 강제 정도)를 보이고 받았다는 기록을 남긴다(progress.py task 가 부름).
REQ-H07-116: 추적표.csv — 요구 한 줄에 회차 · 작업 단위 · 강제 정도 · 설계 계획 항목(작업) · 바뀐 파일 · 저장 기록 · 시험을 코드가 잇는다(저장 메시지와 시험 파일 글에 적힌 요구 번호로).
REQ-H07-117 · 118: 계획에 있는 요구 번호가 없는 저장 · 시험 파일은 「요구와 이어지지 않은 변경」으로 잡는다. 저장 순간(repo_guard)과 시험 파일을 쓸 때(hook.py)는 알리고, check 와 review 가 모아 보인다.
REQ-H07-119: 검증계획.csv 의 요구 문장이 바뀌면(추적표에 적힌 문장 지문과 다름) 그 요구의 통과 표시를 재확인 대상으로 되돌리고, 바뀐 뒤 그 요구를 다룬 새 저장이 생기기 전까지 「연결이 고쳐지지 않음」으로 잡는다.
REQ-H07-120: review = 추적표를 살핀 기록(추적기록.jsonl). 문제가 남은 채 검토했다고 적으려면 까닭(--ack)이 있어야 하고, 추적표가 있는 프로젝트는 표가 바뀐 뒤 다시 검토하기 전에는 다음 단계로 못 간다(core/stage.py 가 stage_problems 를 부름).
REQ-H07-121: check · round-report 가 요구 몇 개 중 저장과 시험이 이어졌는지 · 회차가 정해졌는지 · 요구에 안 이어진 변경과 시험이 몇 개인지를 센다.
추적표 · 추적기록은 이 도구만 쓴다(core/protect_guard.py). 구현 차례를 적은 프로젝트(work_plan.flow_on)만 건다. 시험 = adapters/claude-code/test_round4_f4a.py 의 B073Trace.

쓰는 법(모두 --project <폴더>): python req_trace.py sync | check | show | review --note <무엇을 봤나> [--ack <남은 문제를 알고 넘어가는 까닭>]
"""
import argparse
import csv
import functools
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime

import ledger_io

FILE = "추적표.csv"
LOG = "추적기록.jsonl"
COLS = ("요구 번호", "요구 지문", "회차", "작업 단위", "강제 정도", "설계 계획 항목", "바뀐 파일", "저장 기록", "시험", "상태")
FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "node_modules", "__pycache__", "증거", "승인본", ".venv", "venv"}
TEST_PATH = re.compile(r"(?:^|/)(?:tests?|spec)/|(?:^|/)test_[^/]*$|_test\.[^/]*$|\.(?:test|spec)\.[^/]*$")
TEXT_EXT = (".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".go", ".rs", ".rb", ".php", ".sh", ".md", ".txt", ".json", ".html")
FILE_LIMIT = 3000
COMMIT_LIMIT = 1000
MIN_NOTE = 10


class Stop(Exception):
    def __init__(self, why, how):
        super().__init__(why)
        self.why, self.how = why, how


def now():
    return datetime.now().isoformat(timespec="microseconds")


def sha12(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def enforced(project):
    import work_plan
    return work_plan.flow_on(project)


def read_log(project):
    out = []
    try:
        with open(os.path.join(project, LOG), encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("req_trace:read_log", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
                if isinstance(row, dict):
                    out.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:read_log", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다(검토 기록이 적게 보인다)
    return out


def append_log(project, row):
    with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": now()}, ensure_ascii=False) + "\n")


def csv_rows(project, name):
    path = os.path.join(project, name)
    if not os.path.isfile(path):
        return []
    return ledger_io.read_rows(path)


def split_ids(text):
    return [x for x in re.split(r"[,\s]+", text or "") if x]


def rnd(text):
    return re.sub(r"\s*회차$", "", str(text or "").strip())


def has_id(text, req):
    return re.search(rf"(?<![\w-]){re.escape(req)}(?![\w-])", text or "") is not None


HEAD_LIST = re.compile(r"REQ-([A-Z]\d+)-(\d+)(?!\w)((?:\s*[·~,]\s*(?:(?:REQ-)?[A-Z]\d+-)?\d+(?!\w))*)")
ITEM = re.compile(r"([·~,])\s*(?:(?:REQ-)?([A-Z]\d+)-)?(\d+)")


# shortcut: 줄여 적은 번호는 「REQ-머리-번호」 꼴(머리 = 알파벳 하나와 숫자)만 펼치고 번호는 두 자리로 맞춰 계획의 번호와 견준다(다른 꼴의 계획 번호는 줄임을 못 읽음), 「· 20 개」 처럼 번호가 아닌 숫자가 번호 뒤에 이어 적히면 그 번호로 잘못 이어질 수 있다, 고칠 때 = 그런 잘못 이음이 실제로 나올 때. 펼치는 규칙의 본보기 = 제작 기록 의 expand
@functools.lru_cache(maxsize=8192)  # 요구 수백 개 × 저장 천 개를 되풀이해 견주므로 저장 메시지마다 한 번만 펼친다
def expand_ids(text):
    """G10b TG10-04 REQ-H07-265: 저장 메시지에서 줄여 적은 요구 번호(「REQ-H07-235 ~ 246」 · 「REQ-H07-224 · 225」 · 「REQ-H08-62 · H09-25」)를 펼친 번호 집합(번호는 두 자리로 맞춤). 「· 2회차」 같은 글은 번호로 읽지 않는다."""
    ids = set()
    for m in HEAD_LIST.finditer(text or ""):
        pre, last = m.group(1), int(m.group(2))
        ids.add("REQ-%s-%02d" % (pre, last))
        for sep, p, n in ITEM.findall(m.group(3)):
            n = int(n)
            if p:
                pre = p
            for k in (range(last + 1, n + 1) if sep == "~" and not p else [n]):
                ids.add("REQ-%s-%02d" % (pre, k))
            last = n
    return frozenset(ids)


def has_id_in_commit(text, req):
    """저장 메시지가 이 요구 번호를 적었는가: 번호 그대로 적었거나 줄여 적은 꼴을 펼치면 들어 있다(시험 파일 본문은 has_id 의 그대로 대조를 쓴다)."""
    return has_id(text, req) or req in expand_ids(text)


LEVELS = ("꼭 강제", "강제할 만함", "기계로 못 함")


def plan_levels(project):
    """G10b TG10-04: 검증 계획(요구 한 줄)의 「강제 정도」 칸 → {요구 번호: 정도}. 칸이 없거나 세 정도가 아닌 값(빈칸 · 미정)은 넣지 않는다 → 부른 쪽이 작업 줄의 값으로 물러난다."""
    return {(r.get("요구 번호") or "").strip(): (r.get("강제 정도") or "").strip() for r in csv_rows(project, "검증계획.csv") if (r.get("강제 정도") or "").strip() in LEVELS}


def confirmed_count(project):
    """G10b TG10-04: 확인 주체까지 간 요구 수(trust.py count 의 「요구 완료」 와 같은 규칙: 사람 체험 요구는 사람 확인만 · 그 밖은 사람 확인이나 다른 AI 확인). 읽기만 한다(어긋남 기록 같은 것을 쓰지 않음). 못 세면 None."""
    try:
        import trust
        plan = trust.read_rows(os.path.join(project, trust.PLAN))
        by_req, _ = trust.cells_of(plan, trust.read_jsonl(os.path.join(project, trust.JUDGEMENTS)), trust.last_code_run_passed(project), trust.code_state(project))
        return sum(1 for v in by_req.values() if v[2])
    except Exception as _err:  # 센 줄은 이 숫자 없이도 이어 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return None


def known_ids(project):
    """계획에 있는 요구 번호(작업 장부의 요구 칸 + 검증 계획) → 차례를 지킨 목록."""
    out = []
    for r in csv_rows(project, "작업장부.csv"):
        out += split_ids(r.get("요구"))
    out += [(r.get("요구 번호") or "").strip() for r in csv_rows(project, "검증계획.csv")]
    return list(dict.fromkeys(x for x in out if x))


def frame_records():
    """프레임워크가 스스로 쓰는 기록 파일 이름(막는 장치 기록 목록 + 버전 기록). 이 파일만 바꾼 저장은 요구와 이어질 변경이 아니다(G6h1 상-2)."""
    try:
        from protect_guard import RECORD_FILES
    except ImportError as _err:  # 보호 목록을 못 불러오면 이 파일이 아는 두 기록 파일만 뺀다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:frame_records", _err)
        return {FILE, LOG}
    return set(RECORD_FILES) | {FILE, LOG, "versions.jsonl"}


def git_log(project):
    """→ [(해시, 첫 줄, [파일])] 새것부터. git 이 없으면 빈 목록. 프레임워크가 쓴 기록 파일만 바꾼 저장은 뺀다(검토가 추적표 · 추적기록을 쓰고, 그 파일을 저장하면 「요구와 이어지지 않은 변경」이 새로 생겨 검토가 낡던 맴돌기 · G6h1 상-2)."""
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", "log", "-n", str(COMMIT_LIMIT), "--name-only", "--format=%x01%H%x09%s"], cwd=project, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:git_log", _err, project)
        return []  # git 이 없거나 로그를 못 읽으면 빈 목록이다(함수 설명) · 저장 기록으로 이어 보는 대조만 건너뛴다
    if p.returncode != 0:
        return []
    out = []
    for block in p.stdout.decode("utf-8", errors="replace").split("\x01")[1:]:
        head, _, files = block.partition("\n")
        sha, _, subject = head.partition("\t")
        out.append((sha.strip(), subject.strip(), [x for x in files.splitlines() if x.strip()]))
    names = frame_records()
    try:
        prefix = subprocess.run(["git", "rev-parse", "--show-prefix"], cwd=project, capture_output=True, timeout=30).stdout.decode("utf-8", errors="replace").strip()
    except (OSError, subprocess.TimeoutExpired) as _err:  # git 이 접두어를 못 주면 저장소 맨 위로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:git_log", _err, project)
        prefix = ""
    only_records = lambda files: bool(files) and all(f.startswith(prefix) and f[len(prefix):] in names for f in files)  # 저장소 맨 위 기준 경로 · 폴더 안 파일은 기록 파일이 아니다
    return [c for c in out if not only_records(c[2])]


def test_files(project):
    """프로젝트 안 시험 파일 → {상대 경로: 글}. 프레임워크 폴더 · 기록 폴더는 뺀다."""
    found, count = {}, 0
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and os.path.abspath(os.path.join(root, d)) != FRAMEWORK]
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), project).replace("\\", "/")
            if not TEST_PATH.search(rel) or not rel.lower().endswith(TEXT_EXT):
                continue
            count += 1
            if count > FILE_LIMIT:
                return found
            try:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                    found[rel] = f.read(1_000_000)
            except OSError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("req_trace:test_files", _err, project)
                continue  # 못 읽는 파일 하나는 이번 대조에서 뺀다 · 나머지 파일의 글은 그대로 읽는다
    return found


def old_table(project):
    path = os.path.join(project, FILE)
    if not os.path.isfile(path):
        return None
    return {r.get("요구 번호"): r for r in csv_rows(project, FILE)}


def analyse(project, write=True):
    """추적표를 새로 만들고(write) 문제를 센다 → {"rows", "problems": [(열쇠, 글)], "counts", "fingerprint"}."""
    tasks = csv_rows(project, "작업장부.csv")
    sentences = {(r.get("요구 번호") or "").strip(): (r.get("요구 문장") or "").strip() for r in csv_rows(project, "검증계획.csv")}
    levels = plan_levels(project)
    ids = known_ids(project)
    log = git_log(project)
    tests = test_files(project)
    before = old_table(project)
    events = read_log(project)
    rows, problems = [], []
    import compress_plan
    exempt = compress_plan.all_round_ids(project)
    changed_now = []
    for req in ids:
        mine = [t for t in tasks if req in split_ids(t.get("요구"))]
        first = mine[0] if mine else {}
        commits = [c for c in log if has_id_in_commit(c[1], req)]
        files = sorted({f for c in commits for f in c[2]})
        mine_tests = sorted(p for p, body in tests.items() if has_id(body, req))
        level = levels.get(req) or (first.get("강제 정도") or "").strip()  # 요구 줄의 값이 먼저 · 없으면 작업 줄의 값(옛 검증 계획)
        sentence = sentences.get(req, "")
        fp = sha12(sentence) if sentence else ""
        if before is not None and req in before and fp and before[req].get("요구 지문") and before[req]["요구 지문"] != fp:
            changed_now.append((req, [c[0] for c in commits]))
        last = [e for e in events if e.get("event") == "요구 바뀜" and e.get("요구") == req]
        pending = bool(last) and not (set(c[0] for c in commits) - set(last[-1].get("그때 저장") or []))
        if changed_now and changed_now[-1][0] == req:
            pending = True
        started = any((t.get("진행 상태") or "").strip() != "할 일" for t in mine)
        state = "요구 바뀜 · 연결 다시 확인" if pending else ("연결됨" if commits and mine_tests else ("시작 전" if not started and not commits else "연결 모자람"))
        rows.append({"요구 번호": req, "요구 지문": fp, "회차": (first.get("회차") or "").strip(), "작업 단위": (first.get("작업 단위") or "").strip(), "강제 정도": level,
                     "설계 계획 항목": " / ".join(f"{(t.get('작업 ID') or '').strip()} {(t.get('목적') or '').strip()}".strip() for t in mine), "바뀐 파일": " ".join(files),
                     "저장 기록": " ".join(c[0][:8] for c in commits), "시험": " ".join(mine_tests), "상태": state})
        if pending:
            problems.append((f"요구바뀜:{req}", f"요구 {req} 의 문장이 바뀌었는데 바뀐 뒤 이 요구를 다룬 저장이 없습니다(요구가 바뀐 뒤 연결이 고쳐지지 않음)"))
        if tasks and not mine and req not in exempt:  # REQ-H07-116: 체크리스트의 줄이 설계 계획 항목(작업)에 이어지지 않음 — 「모든 회차 적용」 규칙은 작업으로 세지 않으므로 뺀다
            problems.append((f"설계없음:{req}", f"요구 {req} 에 이어진 설계 계획 항목(작업)이 없습니다 — 작업 장부의 요구 칸에 이 요구를 적은 작업을 둡니다"))
        if not rnd(first.get("회차")) and mine:
            problems.append((f"회차없음:{req}", f"요구 {req} 에 회차가 정해져 있지 않습니다"))
        if started and not commits:
            problems.append((f"저장없음:{req}", f"요구 {req} 의 작업이 시작됐는데 요구 번호가 적힌 저장 기록이 없습니다"))
        if started and not mine_tests and level != "기계로 못 함":
            problems.append((f"시험없음:{req}", f"요구 {req} 의 작업이 시작됐는데 요구 번호가 적힌 시험 파일이 없습니다"))
    unlinked_commits = [c for c in log if not any(has_id_in_commit(c[1], q) for q in ids) and not c[1].startswith("Merge")] if ids else []
    unlinked_tests = sorted(p for p, body in tests.items() if not any(has_id(body, q) for q in ids)) if ids else []
    for c in unlinked_commits:
        problems.append((f"변경:{c[0]}", f"요구와 이어지지 않은 변경: 저장 {c[0][:8]} 「{c[1][:50]}」"))
    for p in unlinked_tests:
        problems.append((f"시험:{p}", f"요구와 이어지지 않은 변경: 시험 파일 {p} 에 계획의 요구 번호가 없습니다"))
    both = sum(1 for r in rows if r["저장 기록"] and r["시험"])
    counts = {"요구": len(rows), "이어진 요구": both, "회차 있음": sum(1 for r in rows if rnd(r["회차"])), "안 이어진 변경": len(unlinked_commits), "안 이어진 시험": len(unlinked_tests),
              "확인 주체까지 간": confirmed_count(project)}
    fingerprint = sha12(json.dumps([rows, sorted(k for k, _ in problems)], ensure_ascii=False, sort_keys=True))
    if write and rows:
        for req, hashes in changed_now:
            append_log(project, {"event": "요구 바뀜", "요구": req, "그때 저장": hashes})
            mark_for_recheck(project, req)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        path = os.path.join(project, FILE)
        text = buf.getvalue()
        try:
            same = open(path, encoding="utf-8-sig", newline="").read() == text
        except OSError as _err:  # 앞 글을 못 읽으면 다른 것으로 보고 다시 쓴다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("req_trace:analyse", _err, project)
            same = False
        if not same:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(text)
    return {"rows": rows, "problems": problems, "counts": counts, "fingerprint": fingerprint}


def mark_for_recheck(project, req):
    """바뀐 요구의 통과 표시를 재확인 대상으로 되돌린다(검증계획.csv · 재확인대상.jsonl)."""
    import progress
    import rework
    path = os.path.join(project, progress.PLAN)
    if not os.path.isfile(path):
        return
    head, fields, plan = progress.read_table(path)
    hit = False
    for r in plan:
        if (r.get("요구 번호") or "").strip() == req and progress.result_kind(r.get("결과")) == "통과":
            rework.append(project, {"event": "mark", "요구": req, "까닭": "요구 문장이 바뀜", "파일": [], "이전": r.get("결과"), "바뀐 이유": "추적표가 요구 문장 바뀜을 알아챔"})
            r["결과"] = rework.marked_text(r.get("결과"), "요구 문장이 바뀜")
            hit = True
    if hit:
        progress.write_table(path, head, fields, plan)


def count_line(data):
    c = data["counts"]
    sure = c.get("확인 주체까지 간")
    return (f"추적: 요구 {c['요구']} 중 저장과 시험이 이어진 것 {c['이어진 요구']}(저장 · 시험에 요구 번호가 적혔다는 뜻일 뿐 요구가 이루어졌다는 뜻이 아닙니다) · "
            + (f"확인 주체까지 간 것 {sure} · " if sure is not None else "확인 주체까지 간 것은 세지 못함 · ")
            + f"회차가 정해진 것 {c['회차 있음']} · 요구에 안 이어진 변경 {c['안 이어진 변경']}(안 이어진 시험 {c['안 이어진 시험']})")


def acknowledged(project):
    return {k for e in read_log(project) if e.get("event") == "검토" for k in e.get("알려 둔") or []}


def open_problems(project, data):
    ack = acknowledged(project)
    return [(k, t) for k, t in data["problems"] if k not in ack]


# ---- 명령 ----
def cmd_sync(a):
    data = analyse(a.project)
    print(f"추적표.csv 를 갱신했습니다. {count_line(data)}")
    return 0


def cmd_check(a):
    data = analyse(a.project)
    print(count_line(data))
    rest = open_problems(a.project, data)
    if rest:
        print("문제:")
        for _, text in rest:
            print(f"- {text}")
        print("하실 일: 요구 번호를 저장 메시지(`<작업 번호> <요구 번호> — …`)와 시험 파일에 적어 잇거나, 정말 이을 곳이 없는 것이면 review --ack 로 까닭을 남깁니다.")
        return 1
    print("문제 없음.")
    return 0


def cmd_show(a):
    data = analyse(a.project)
    for r in data["rows"]:
        print(" | ".join(f"{k}: {r[k]}" for k in ("요구 번호", "회차", "작업 단위", "강제 정도", "설계 계획 항목", "저장 기록", "시험", "상태")))
    print(count_line(data))
    return 0


def cmd_review(a):
    note, ack = (a.note or "").strip(), (a.ack or "").strip()
    if len(note) < MIN_NOTE:
        raise Stop("무엇을 살폈는지 적은 글(--note)이 너무 짧거나 없습니다", "추적표를 보고 요구마다 저장과 시험이 이어졌는지 · 안 이어진 변경이 무엇인지 살핀 내용을 한두 문장으로 적어 다시 부르십시오")
    data = analyse(a.project)
    rest = open_problems(a.project, data)
    if rest and not ack:
        raise Stop("추적표에 남은 문제가 있어 검토했다고 적지 않았습니다:\n- " + "\n- ".join(t for _, t in rest[:10]) + (f"\n(외 {len(rest) - 10}개)" if len(rest) > 10 else ""),
                   "문제를 고치거나(요구 번호를 저장 · 시험에 잇기), 그대로 두는 까닭을 --ack 에 적어 다시 부르십시오(까닭은 기록에 남습니다)")
    append_log(a.project, {"event": "검토", "표 지문": data["fingerprint"], "메모": note, "알려 둔": [k for k, _ in rest], "까닭": ack})
    print(f"추적표 검토를 기록했습니다(남은 문제 {len(rest)}개를 알고 넘김). {count_line(data)}")
    return 0


# ---- 다른 도구가 부르는 길 ----
def stage_problems(project):
    """다음 단계로 가기 전에 빠진 추적표 검토 → 쉬운 말 글 목록. 추적표가 없는 프로젝트는 건드리지 않는다."""
    if not os.path.isfile(os.path.join(project, FILE)):
        return []
    changed = changed_requirements(project)  # F14 REQ-H07-119: 요구 문장이 바뀐 것을 표 갱신(sync · 작업 상태 바꿈)을 기다리지 않고 단계를 떠나는 자리에서도 알아본다
    if changed:
        return [f"요구 문장이 바뀌었는데 추적표에 아직 반영되지 않았습니다(요구 {' · '.join(changed[:6])}" + (" …" if len(changed) > 6 else "") + ") — "
                "`python framework/core/req_trace.py sync` 를 불러 그 요구의 연결을 고치고 통과 표시를 다시 확인할 대상으로 돌린 뒤, 바뀐 요구를 다룬 저장과 시험을 이어 다시 검토합니다"]
    data = analyse(project, write=False)  # 단계를 보는 일이 추적표를 다시 쓰지 않는다(쓰면 저장 안 한 변경이 새로 생김 · G6h1 상-2) — 표는 sync · check · review 가 쓴다
    if any(e.get("event") == "검토" and e.get("표 지문") == data["fingerprint"] for e in read_log(project)):
        return []
    return [f"추적표({FILE})를 검토한 기록이 없거나 검토한 뒤 저장 · 시험이 바뀌었습니다 — `python framework/core/req_trace.py review --note \"<살핀 내용>\"` 으로 다시 검토해 기록합니다({count_line(data)})"]


def round_checklist(project, row):
    """회차 첫 작업을 시작할 때 보일 그 회차의 체크리스트 글 (이미 받았으면 빈 글). 받았다는 기록을 남긴다."""
    r = rnd(row.get("회차"))
    if not r or r == "미정" or not enforced(project):
        return ""
    if any(e.get("event") == "체크리스트 받음" and e.get("회차") == r for e in read_log(project)):
        return ""
    sentences = {(x.get("요구 번호") or "").strip(): (x.get("요구 문장") or "").strip() for x in csv_rows(project, "검증계획.csv")}
    levels = plan_levels(project)
    lines = [f"{r}회차 체크리스트 — 이 회차에서 채울 요구입니다. 줄마다 따라 구현하고, 저장 메시지와 시험에 요구 번호를 적습니다:"]
    for t in csv_rows(project, "작업장부.csv"):
        if rnd(t.get("회차")) != r:
            continue
        for q in split_ids(t.get("요구")):
            lines.append(f"  - {q} [{levels.get(q) or (t.get('강제 정도') or '').strip() or '미정'}] {sentences.get(q) or '(검증 계획에 요구 문장 없음)'} (작업 {(t.get('작업 ID') or '').strip()} · {(t.get('작업 단위') or '').strip()})")
    append_log(project, {"event": "체크리스트 받음", "회차": r})
    return "\n".join(lines)


def sync_note(project):
    """작업 상태가 바뀔 때 추적표를 갱신한다. 구현 차례를 적은 프로젝트만. 실패해도 작업 상태 바꾸기는 막지 않고 알린다 → 알림 글(없으면 빈 글)."""
    if not enforced(project):
        return ""
    try:
        analyse(project)
    except Exception as e:  # 추적표를 못 만들어도 작업 상태 바꾸기는 막지 않는다 · 아래 글로 알린다
        return f"알림: 추적표를 갱신하지 못했습니다({e}). req_trace.py sync 로 다시 해 보십시오."
    return ""


def report_line(project):
    """회차 보고에 보일 한 줄(추적표를 거는 프로젝트가 아니거나 못 세면 빈 글)."""
    if not enforced(project) or not csv_rows(project, "작업장부.csv"):
        return ""
    try:
        return count_line(analyse(project, write=False))
    except Exception as _err:  # 보고는 이 줄 없이도 이어 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""


def unknown_requirement_note(project, first_line):
    """저장 메시지(`<작업> <요구> — …`)의 요구 번호가 계획에 없으면 알림 글(아니면 빈 글)."""
    if not enforced(project):
        return ""
    ids = known_ids(project)
    words = first_line.split("—", 1)[0].split()
    if not ids or len(words) < 2:
        return ""
    if any(w in ids for w in words[1:]):
        return ""
    return (f"알림: 이 저장의 요구 번호 「{' '.join(words[1:])}」 이(가) 계획(작업 장부 · 검증 계획)에 없어 요구와 이어지지 않은 변경으로 잡힙니다. "
            "저장은 막지 않았습니다 · 요구 번호가 계획과 다르면 메시지의 번호를 고치고 다시 저장하십시오(저장한 뒤라면 req_trace.py check 에 남습니다).")


def decide_file(tool, tool_input, project):
    """시험 파일을 통째로 쓸 때 계획의 요구 번호가 없으면 알림 → ("allow", 글). 막지 않는다."""
    if tool != "Write" or not isinstance(tool_input, dict) or not enforced(project):
        return "allow", ""
    path = tool_input.get("file_path")
    content = tool_input.get("content")
    if not isinstance(path, str) or not isinstance(content, str):
        return "allow", ""
    rel = path.replace("\\", "/")
    if not TEST_PATH.search(rel) or not rel.lower().endswith(TEXT_EXT):
        return "allow", ""
    ids = known_ids(project)
    if not ids or any(has_id(content, q) for q in ids):
        return "allow", ""
    return "allow", ("알림: 방금 쓴 시험 파일에 계획의 요구 번호가 없습니다(막지는 않았습니다). 시험이 어느 요구를 확인하는지 거꾸로 찾을 수 있게, "
                     f"시험 파일 맨 위 주석이나 시험 이름에 요구 번호를 적습니다. 지금 계획의 요구 번호: {' · '.join(ids[:6])}" + (" …" if len(ids) > 6 else ""))


# ==== F14 요구 번호 연결 대조 ===
# 문서 · 저장 · 시험이 확정되는 지점에서 요구 번호의 연결을 글자와 기록으로 대조한다. 작은 AI 판정은 부르지 않는다(비용).
NO_REQ = re.compile(r"\[\s*요구 없음\s*[:：]\s*[^\]\s][^\]]*\]")


def changed_requirements(project):
    """검증계획.csv 의 요구 문장이 추적표에 적힌 요구 지문과 달라진 요구 번호 목록(읽기만 한다 · 추적표가 없으면 빈 목록) — 표를 다시 쓰기 전의 바뀜(REQ-H07-119)."""
    before = old_table(project)
    if before is None:
        return []
    out = []
    for r in csv_rows(project, "검증계획.csv"):
        req, sentence = (r.get("요구 번호") or "").strip(), (r.get("요구 문장") or "").strip()
        old = ((before.get(req) or {}).get("요구 지문") or "").strip()
        if req and sentence and old and old != sha12(sentence):
            out.append(req)
    return out


def unlinked_commit_reason(project, first_line):
    """REQ-H07-117: 저장 메시지의 첫 줄에 계획의 요구 번호가 없으면 저장을 거절할 까닭 글(아니면 빈 글). 알림(unknown_requirement_note)을 거절로 올린 판정 — 부르는 저장 관문이 막는다.
    요구와 이어질 곳이 없는 정리 작업은 메시지에 「[요구 없음: 까닭]」 을 붙이면 지나가고, 합치기(Merge) · 되돌리기(Revert) 메시지는 보지 않는다. 구현 차례를 쓰지 않는 프로젝트는 건드리지 않는다."""
    line = (first_line or "").strip()
    if not enforced(project) or not line or line.startswith(("Merge", "Revert")) or NO_REQ.search(line):
        return ""
    ids = known_ids(project)
    if not ids or any(has_id_in_commit(line, q) for q in ids):
        return ""
    return (f"저장 메시지 「{line[:50]}」 에 계획의 요구 번호가 없어 저장하지 않았습니다(요구와 이어지지 않은 변경이 됩니다). "
            f"메시지를 `<작업 번호> <요구 번호> — 한 줄` 꼴로 고쳐 다시 저장합니다(지금 계획의 요구 번호: {' · '.join(ids[:5])}" + (" …" if len(ids) > 5 else "") + "). "
            "정말 이을 요구가 없는 정리 작업이면 메시지 끝에 [요구 없음: 까닭] 을 붙입니다")


def unlinked_test_reason(path, content, project):
    """REQ-H07-117: 시험 파일을 쓸 때 계획의 요구 번호가 없으면 쓰기를 거절할 까닭 글(아니면 빈 글). decide_file 의 알림과 같은 판정이다."""
    _, note = decide_file("Write", {"file_path": path, "content": content}, project)
    return note.replace("알림: ", "", 1).replace("(막지는 않았습니다)", "(요구 번호가 있어야 시험 파일을 씁니다)") if note else ""


def machine_spec_ids(project):
    """기계용명세.json 의 요구 번호 → {번호: 요구} (없거나 깨졌으면 빈 사전)."""
    try:
        with open(os.path.join(project, "기계용명세.json"), encoding="utf-8-sig") as f:
            data = json.load(f)
        return {r.get("id"): r for r in data.get("요구") or [] if isinstance(r, dict) and r.get("id")}
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:machine_spec_ids", _err, project)
        return {}  # 기계용명세.json 이 없거나 못 읽으면 요구 목록이 비어 이 대조를 건너뛴다


# shortcut: 관련 요구 번호가 실제 요구인지와 그 요구가 사람용 명세의 말(원문 단위)과 이어졌는지만 본다(그 결정이 정말 그 요구를 이루는지는 뜻 판단이라 못 봄 · 「관련 요구」 칸을 한 결정에도 쓰지 않은 옛 꼴 설계 계획은 건드리지 않음), 고칠 때 = 이어졌는데 뜻이 안 맞는 결정이 실제로 나올 때
def design_link_problems(project, text):
    """연결-1(REQ-H05-18 · H03-92): 설계 결정마다 관련 요구 번호와 까닭이 적혀 있고, 그 번호가 실제 요구이며 기계용 명세에서 사람용 명세의 말과 이어져 있다 → 문제 글 목록. 승인 때 돌린다."""
    import tech_decision
    blocks = tech_decision.parse_blocks(text)
    if not blocks or not (any("관련 요구" in b["칸"] for b in blocks) or tech_decision.strict_on(project, blocks)):
        return []
    spec = machine_spec_ids(project)
    ids = set(spec) | set(known_ids(project))
    out = []
    for b in blocks:
        f, n = b["칸"], b["이름"]
        refs = re.findall(r"REQ-[A-Za-z0-9-]+", f.get("관련 요구", ""))
        if not refs:
            out.append(f"결정 「{n}」 에 「관련 요구」(요구 번호)가 없습니다 — 이 결정이 이루려는 요구의 번호를 적습니다. 어느 요구와도 관련이 없다면 이 결정은 설계에서 빼거나 사용자께 필요한 까닭을 여쭙습니다")
        for r in refs:
            if ids and r not in ids:
                out.append(f"결정 「{n}」 의 관련 요구 {r} 는 이 프로그램의 요구 목록에 없습니다 — 기계용 명세나 검증 계획에 있는 요구 번호로 고칩니다")
            elif r in spec and not spec[r].get("원문"):
                out.append(f"결정 「{n}」 의 관련 요구 {r} 는 사람용 명세의 말과 이어져 있지 않습니다(기계용 명세의 「원문」 칸이 빔) — 설계는 사람용 명세에서 이어받은 요구를 따라야 하므로 그 요구의 원문 연결을 먼저 고칩니다")
        if not (f.get("까닭") or "").strip():
            out.append(f"결정 「{n}」 의 「까닭」 이 비었습니다 — 왜 이 결정이 그 요구에 필요한지 쉬운 말로 한 줄 적습니다")
    return out


def _inherit_items(project):
    """구상 요약 「어떻게 만들지」 의 (항목 이름, 정한 값) 목록 · 구상 요약이 없으면 빈 목록."""
    try:
        with open(os.path.join(project, "구상요약.md"), encoding="utf-8-sig", errors="replace") as f:
            summary = f.read().replace("\r\n", "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:_inherit_items", _err, project)
        return []  # 구상요약.md 가 없으면 대조할 구상이 없어 빈 목록이다
    import idea_check
    items = []
    for line in idea_check._sections(summary).get("어떻게 만들지", []):
        m = re.match(r"^[-*]?\s*([^:：]+?)\s*[:：]\s*(\S.*)$", line)
        if m and m.group(1).strip() in idea_check.HOW_LABELS:
            items.append((m.group(1).strip(), re.sub(r"〔[^〕]*〕", "", m.group(2)).strip()))
    return items


def _carried_by_words(label, value, text):
    """낱말 길(판정이 없을 때): 값의 낱말이 모두 설계 계획에 있거나, 항목 이름이 든 줄에 바뀐 까닭이 적혀 있다(2026-11-19: 낱말 하나만 보여도 이어받은 것으로 치던 것을 고침)."""
    tokens = [t for t in re.split(r"[\s·,/()]+", value) if len(t) >= 2]
    if tokens and all(t in text for t in tokens):
        return True
    return any(label in line and "까닭" in line for line in text.splitlines())


def _inherit_missing(project, text):
    """이어받지 않은 「어떻게 만들지」 항목 이름(값) 목록. 판정이 켜져 있으면 작은 AI 가 뜻으로 대조하고(바꾼 까닭을 적은 것도 이어받은 것), 못 받으면 낱말 길."""
    items = _inherit_items(project)
    if not items:
        return []
    got = None
    try:
        import ai_judge
        payload = "[설계 계획]\n" + text[:6000] + "\n\n[구상에서 정한 항목]\n" + "\n".join(f"{i}: {l}: {v}" for i, (l, v) in enumerate(items, 1))
        verdict = ai_judge.judge("inherit", payload)
        got = verdict.get("results") if isinstance(verdict, dict) else None
    except Exception as _err:  # 판정을 못 부르면 낱말 길로 물러난다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        got = None
    missing = []
    for i, (label, value) in enumerate(items, 1):
        carried = got[i] if isinstance(got, dict) and isinstance(got.get(i), bool) else _carried_by_words(label, value, text)
        if not carried:
            missing.append(f"{label}({value[:20]})")
    return missing


def inherit_problems(project, text):
    """연결-2(REQ-H03-92): 구상 요약에서 정한 「어떻게 만들지」 를 설계 계획이 이어받지 않았으면(바꾼 까닭도 없으면) 승인을 받지 않는다."""
    missing = _inherit_missing(project, text)
    return [f"구상 요약에서 정한 「어떻게 만들지」 가운데 설계 계획이 이어받지 않은 것: {' · '.join(missing[:5])} — 설계 계획에 그대로 옮겨 적거나, 바꿨다면 그 줄에 바뀐 까닭을 적고 사용자께 알립니다"] if missing else []


def inherit_notes(project, text):
    """REQ-H03-92: 확정 전에 확인하실 것에 보이는 한 줄(승인 검사 inherit_problems 와 같은 대조 결과)."""
    if not _inherit_items(project):
        return []
    missing = _inherit_missing(project, text)
    return ["구상 요약에서 정한 「어떻게 만들지」 가운데 설계 계획에 보이지 않는 것 " + (" · ".join(missing[:5]) if missing else "없음") + " — 이어받지 않았다면 사용자께 바뀐 까닭을 알립니다"]


def _human_hash(project):
    try:
        with open(os.path.join(project, "사람용명세.md"), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:_human_hash", _err, project)
        return None  # 사람용명세.md 가 없으면 판 지문이 없다(None) · 부른 쪽은 없는 문서로 다룬다


def human_spec_version(project):
    """지금 사람용명세.md 의 판(spec_pipeline.sha12 와 같은 값) — 승인 도구가 설계 계획 · 작업 계획 승인 때 승인.json 에 「사람용명세판」 으로 남길 값(없으면 None)."""
    return _human_hash(project)


def human_spec_stale(project):
    """H04-01: 승인 때 사람용 명세 판(「사람용명세판」)을 적어 둔 문서(기계용 명세 · 설계 계획 · 작업 계획)가 승인 뒤에 사람용 명세가 바뀐 채인 것 → 글 목록. 사람용 명세와 다르면 사람용 명세를 따른다."""
    try:
        with open(os.path.join(project, "승인.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:human_spec_stale", _err, project)
        return []  # 승인.json 이 없거나 못 읽으면 승인 때 적어 둔 사람용 명세 판이 없는 것이라 이 대조를 건너뛴다(빈 목록)
    now = _human_hash(project)
    return [f"{name} 은(는) 승인 뒤에 사람용 명세가 바뀌었습니다 — 문서가 사람용 명세와 다르면 사람용 명세를 따라야 하므로, 바뀐 곳을 따라 {name} 을(를) 고치고 사용자께 고친 곳을 쉬운 말로 보인 뒤 다시 승인받습니다"
            for name, e in (rec.items() if isinstance(rec, dict) else []) if isinstance(e, dict) and e.get("사람용명세판") and now and e["사람용명세판"] != now]


def machine_against_problems(project):
    """REQ-H04-01(2026-11-20 다시 판정): 기계용 명세 승인 때도 요구 문장들이 사람용 명세와 어긋나는지 같은 판정으로 본다."""
    try:
        with open(os.path.join(project, "기계용명세.json"), encoding="utf-8-sig") as f:
            rows = json.load(f).get("요구") or []
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:machine_against_problems", _err, project)
        return []  # 기계용 명세를 못 읽으면 승인 명령이 먼저 멈춘다
    text = "\n".join(f"- {r.get('id')}: {r.get('문장')}" for r in rows if isinstance(r, dict) and r.get("문장"))
    return against_spec_problems(project, text, "기계용 명세") if text else []


def against_spec_problems(project, text, label="설계 계획"):
    """연결-3(REQ-H04-01 · 2026-11-19 다시 판정): 설계 계획이 사람용 명세와 어긋나는 곳을 작은 AI 가 고른다(「어떻게」 라도 명세를 따른다). 판정을 받지 못하면 막지 않는다(다른 명세 판정과 같은 규칙)."""
    try:
        with open(os.path.join(project, "사람용명세.md"), encoding="utf-8-sig", errors="replace") as f:
            human = f.read()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("req_trace:against_spec_problems", _err, project)
        return []  # 사람용 명세가 없으면 견줄 것이 없다
    try:
        import ai_judge
        verdict = ai_judge.judge("against", "[사람용 명세]\n" + human[:6000] + f"\n\n[{label}]\n" + text[:6000])
    except Exception as _err:  # 판정을 못 부르면 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    rows = verdict.get("conflicts") if isinstance(verdict, dict) else None
    if not rows:
        return []
    return [f"{label}이(가) 사람용 명세와 어긋납니다: 「{r['quote'][:60]}」 — {r['why'][:80]}. 「어떻게」 에 관한 것이라도 사람용 명세를 따르므로 {label}을(를) 명세에 맞게 고칩니다"
            "(명세를 바꿔야 한다고 보면 그것은 사용자가 먼저 말씀하셔야 하는 변경 요청입니다)" for r in rows[:3]]


DESIGN_LINK_ITEMS = (  # (이름, 요구 번호들, 함수(project, text) → 문제 글 목록) — spec_confirm.DESIGN_ITEMS 와 같은 꼴
    ("연결-1", ("REQ-H05-18", "REQ-H03-92"), design_link_problems),
    ("연결-2", ("REQ-H03-92",), inherit_problems),
    ("연결-3", ("REQ-H04-01",), against_spec_problems),
)


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="req_trace.py")
    sub = p.add_subparsers(dest="cmd")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=os.path.dirname(FRAMEWORK))
    for name in ("sync", "check", "show"):
        sub.add_parser(name, parents=[common])
    sp = sub.add_parser("review", parents=[common])
    sp.add_argument("--note", default="")
    sp.add_argument("--ack", default="")
    a = p.parse_args(argv)
    if a.cmd is None:
        sys.stderr.write(__doc__ + "\n")
        return 2
    funcs = {"sync": cmd_sync, "check": cmd_check, "show": cmd_show, "review": cmd_review}
    try:
        return funcs[a.cmd](a)
    except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        print(f"{e.why}\n하실 일(AI): {e.how}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
