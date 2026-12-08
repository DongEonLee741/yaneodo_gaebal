"""4회차 F4a T4-B100 · T4-B080 — 코드 리뷰 기록(다른 AI 의 리뷰) · 회차 끝 리뷰 · 위험 예외 작업의 리뷰 · 고치기 상한 · 남은 지적.

T4-B100 REQ-H08-70 ~ 76 · 78 · 79 · 81: 리뷰는 만든 AI 가 아닌 다른 세션이 하고, 그 기록(코드리뷰기록.jsonl)은 이 도구만 쓴다.
  기록에는 정확한 저장 시점(전체 해시) · 「명세에 맞는가」 판정과 「코드 품질」 판정(따로 · 둘 다 통과여야 통과) · 통과의 증거 / 반려의 까닭 · 읽은 곳 · 지적(사례 · 고치는 법 · 고치지 않으면 생길 일 · 인용한 코드 줄)이 든다.
  기계가 보는 것: 리뷰어가 만든 쪽과 다른가 · 저장 시점이 실제로 있는가 · 인용이 그 저장 시점의 코드와 맞는가 · 바뀐 줄마다 · 검사 도구(code_honesty)가 찾은 곳마다 리뷰의 답이 있는가 ·
  바뀐 파일을 쓰는 곳 · 부르는 곳 · 시험을 읽었거나 안 읽은 까닭을 적었는가. 사례가 맞는지 · 증거가 맞는지는 못 본다(지침 + limits.md).
T4-B080 REQ-H07-147 ~ 149 · REQ-H08-77 · 80 · 84 ~ 86: 회차 끝 리뷰(범위 회차 · 그 회차 작업의 저장 전체)와 위험 예외 작업의 리뷰(범위 작업)를 같은 기록에 둔다.
  상 · 중 지적은 고친 기록(fixed)이 있어야 다시 리뷰받고, 하 지적은 기록으로 남는다. 고치기는 project.json 의 review_fix_limit(없으면 두 번)까지이고 위험 예외(작업 리뷰)는 늘 두 번을 넘지 못한다.
  상한까지 고친 뒤에도 남은 지적은 leftover 가 여섯 칸 기록 줄(core/record_fields.py 꼴)로 남기고, report 가 사용자께 보일 글을 내며 보고한 기록을 남긴다. 그 뒤 사용자의 새 말씀이 있어야 닫힌다.
  관문: progress.py task <다음 회차 작업> 진행 중 = 앞 회차 리뷰가 닫혀야 · progress.py task <위험 예외 작업> 끝 = 그 작업 리뷰가 닫혀야. 구현 차례를 적은 프로젝트(work_plan.flow_on)만 건다.

쓰는 법(모두 --project <폴더> 를 붙입니다):
  python code_review.py prepare --scope <작업|회차> --target <T-n|회차> [--commit <저장>] [--json]   리뷰어에게 줄 목록(바뀐 곳 · 읽을 곳 · 검사 지적)
  python code_review.py run --scope <작업|회차> --target <…> [--commit <저장>]                      새 세션의 리뷰어를 불러 답을 기록(judge_run 의 호출 길)
  python code_review.py record --scope … --target … --commit <저장> --file <리뷰 JSON> --reviewer <세션> --record <사용자 말씀>   사용자가 다른 도구에서 받아 온 리뷰 답을 기록(사용자 말씀이 있어야 함 · run 은 말씀 없이 스스로 기록)
  python code_review.py fixed <R-n> <F-n> --commit <고친 저장>     상 · 중 지적을 고친 기록
  python code_review.py dispute <R-n> <F-n> --why <까닭> --file <파일> --quote <실제 코드 줄>   코드에 없는 줄을 인용한(확인 안 됨) 지적을 틀린 지적으로 닫음(G6d)
  python code_review.py leftover --scope … --target … [--why <글>]  고치기 상한 뒤 남은 지적을 여섯 칸으로 기록
  python code_review.py report --scope … --target …                  남은 지적을 사용자께 보일 글을 내고 보고한 기록을 남김
  python code_review.py risk <T-n> --kind <보안|돈|데이터|되돌리기 어려움> --why <글>   위험 예외 작업으로 선언 · risk-clear <T-n> --record <말씀>
  python code_review.py status
시험 = adapters/claude-code/test_round4_f4a.py.
F5d 상-4: --commit 을 적지 않은 회차 리뷰는 그 회차 작업의 마지막 저장까지만 본다(다음 회차 저장이 섞인 HEAD 는 막고 쓸 저장을 알림) · 바뀐 곳에서 빈 줄은 뺀다 · 「...」 로 줄인 인용은 조각이 차례대로 있으면 받는다. 시험 = test_round4_f5d.py.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime

FILE = "코드리뷰기록.jsonl"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
DEFAULT_LIMIT = 2  # 리뷰 뒤 고치기 상한(project.json 의 review_fix_limit 로 바꿀 수 있다)
RISK_CAP = 2  # 위험 예외 작업(범위 작업)의 고치기는 설정과 상관없이 두 번을 넘지 못한다(요구 원문)
SEVERITIES = ("상", "중", "하")
VERDICTS = ("명세 판정", "품질 판정")
RISK_KINDS = ("보안", "돈", "데이터", "되돌리기 어려움")
CODE_EXT = (".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".go", ".rs", ".rb", ".php", ".sh")
SCAN_LIMIT = 400  # 이어진 코드를 찾느라 읽는 코드 파일 수의 상한
RELATED_LIMIT = 40
# shortcut: 위험 예외는 작업 목적 · 요구 문장에 이 낱말이 있거나 AI 가 선언한 것만 잡는다(낱말 밖의 위험은 놓침 · 사용자가 위험이라고 한 작업은 risk 로 선언), 위험을 놓친 일이 실제로 나올 때 고친다
RISK_WORDS = ("보안", "비밀번호", "비밀키", "암호화", "결제", "환불", "송금", "금액", "개인정보", "데이터 삭제", "데이터를 삭제", "데이터 지우", "마이그레이션", "되돌리기 어려")
KO_NUM = {1: "한", 2: "두", 3: "세", 4: "네", 5: "다섯"}


class Stop(Exception):
    def __init__(self, why, how):
        super().__init__(why)
        self.why, self.how = why, how


class AnswerRefused(Stop):
    """리뷰어의 답을 기록 규칙 때문에 받지 못함(G6b 상-2: run 이 이것을 리뷰 시도로 센다)."""


def now():
    return datetime.now().isoformat(timespec="microseconds")


def count_ko(n):
    return KO_NUM.get(n, str(n))


# ---- 기록 파일 ----
def read(project):
    out = []
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return out  # 리뷰 기록이 아직 없으면(리뷰를 한 번도 하지 않았으면) 빈 목록이다
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("code_review:read", _err, project)
                    continue
                if isinstance(row, dict):
                    out.append(row)
    except OSError as e:  # 있는데 못 읽는 기록을 빈 목록으로 보면 리뷰 실패 횟수 · 번호가 0 으로 돌아가 세 번 실패 멈춤이 말없이 풀린다
        raise OSError(f"리뷰 기록({FILE})이 있는데 읽지 못했습니다: {e}. 읽을 수 있을 때까지(동기화 · 파일 잠김 확인) 멈춥니다") from e
    return out


def append(project, row):
    with open(os.path.join(project, FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": now()}, ensure_ascii=False) + "\n")


# ---- git ----
def git(project, *args):
    """→ (성공 여부, 표준 출력 글). git 이 없거나 저장소가 아니면 (False, "")."""
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=project, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as _err:  # git 을 못 부르면 실패로 돌려주고 부르는 쪽이 실패로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:git", _err, project)
        return False, ""
    return p.returncode == 0, p.stdout.decode("utf-8", errors="replace")


def resolve(project, rev):
    ok, out = git(project, "rev-parse", "--verify", "-q", f"{rev}^{{commit}}")
    return out.strip() if ok and out.strip() else None


def is_ancestor(project, older, newer):
    return git(project, "merge-base", "--is-ancestor", older, newer)[0]


def show_file(project, commit, path):
    ok, out = git(project, "show", f"{commit}:{path}")
    return out if ok else None


def project_setting(project, key):
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            return json.load(f).get(key)
    except (OSError, ValueError, AttributeError) as _err:  # project.json 이 없거나 깨졌으면 그 설정은 정하지 않은 것(None)이다 · 부르는 쪽이 기본 동작을 쓴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:project_setting", _err, project)
        return None


PLAN_LIMIT = re.compile(r"리뷰\s*뒤\s*고치기\s*(?:상한|횟수)\s*[:：]\s*(\d+)\s*(?:번|회)?")


def plan_limit(project):
    """설계계획.md 의 「리뷰 뒤 고치기 상한: N번」 줄이 정한 횟수(없거나 못 읽으면 None) — 사용자가 승인한 설계 계획이 정한 값이다(F19 REQ-H08-80)."""
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8-sig", errors="replace") as f:
            m = PLAN_LIMIT.search(f.read())
    except OSError as _err:  # 설계계획.md 가 없거나 못 읽으면 사용자가 정한 상한이 없는 것(None)이다 · 부르는 쪽이 기본 상한을 쓴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:plan_limit", _err, project)
        return None
    return int(m.group(1)) if m else None


def fix_limit(project, scope):
    """리뷰 뒤 고치기를 되풀이할 수 있는 횟수의 상한: 설계 계획이 정한 값 → project.json 의 review_fix_limit → 기본 두 번. 작업 리뷰(위험 예외)는 늘 두 번 이하."""
    value = project_setting(project, "review_fix_limit")
    limit = plan_limit(project)
    if limit is None:
        limit = value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else DEFAULT_LIMIT
    return min(limit, RISK_CAP) if scope == "작업" else limit


# ---- 장부 ----
def ledger(project):
    import ledger_io
    path = os.path.join(project, "작업장부.csv")
    if not os.path.isfile(path):
        return []
    return ledger_io.read_rows(path)


def plan_sentences(project):
    import ledger_io
    import csv
    import io
    path = os.path.join(project, "검증계획.csv")
    if not os.path.isfile(path):
        return {}
    return {(r.get("요구 번호") or "").strip(): (r.get("요구 문장") or "").strip() for r in csv.DictReader(io.StringIO(ledger_io.read_text(path), newline=""))}


def rnd(text):
    return re.sub(r"\s*회차$", "", str(text or "").strip())


def norm_target(scope, target):
    return rnd(target) if scope == "회차" else str(target or "").strip()


def label(scope, target):
    return f"{target}회차" if scope == "회차" else f"작업 {target}"


def task_ids(project, scope, target):
    """그 작업(또는 회차)에 든 작업 ID 들."""
    if scope == "작업":
        return [target]
    return [(r.get("작업 ID") or "").strip() for r in ledger(project) if rnd(r.get("회차")) == target and (r.get("작업 ID") or "").strip()]


def scope_commits(project, scope, target):
    """HEAD 에서 거슬러 오르는 저장 가운데 메시지 첫 낱말이 그 작업(회차의 작업들)인 것 → [해시] 새것부터."""
    tids = set(task_ids(project, scope, target))
    ok, out = git(project, "log", "--format=%H%x09%s", "HEAD")
    found = []
    for line in out.splitlines() if ok else []:
        sha, _, subject = line.partition("\t")
        words = subject.split()
        if words and words[0] in tids:
            found.append(sha)
    return found


def unlabeled_commits(project, scope, target):
    """F19 REQ-H07-147: 회차 안에서 작업 번호 없이 한 저장(메시지 첫 낱말이 장부의 어떤 작업 ID 도 아닌 저장) → [해시] 새것부터.
    그 회차의 첫 저장 뒤부터 다음 회차 작업의 첫 저장 앞까지에 있는 것만 그 회차의 변경으로 묶는다(앞 회차 · 시작 전 저장은 아님).
    shortcut: 작업 번호 없는 저장이 어느 회차 것인지는 저장 순서로만 정한다(두 회차가 같은 때 번갈아 저장되면 앞선 회차에 묶임), 고칠 때 = 회차를 나란히 돌리는 프로젝트가 나올 때."""
    if scope != "회차" or not str(target).isdigit():
        return []
    mine, later, every = set(), set(), set()
    for r in ledger(project):
        tid, rd = (r.get("작업 ID") or "").strip(), rnd(r.get("회차"))
        if not tid:
            continue
        every.add(tid)
        if rd == target:
            mine.add(tid)
        elif rd.isdigit() and int(rd) > int(target):
            later.add(tid)
    ok, out = git(project, "log", "--format=%H%x09%s", "HEAD")
    started, extra = False, []
    for line in reversed(out.splitlines() if ok else []):  # 오래된 것부터
        sha, _, subject = line.partition("\t")
        words = subject.split()
        word = words[0] if words else ""
        if word in mine:
            started = True
        elif word in later:
            if started:
                break
        elif started and word not in every:
            extra.append(sha)
    return extra[::-1]


def round_top(project, scope, target):
    """그 범위의 가장 새 저장(작업 번호가 붙은 저장과 회차 안의 번호 없는 저장 가운데) 또는 None."""
    own = scope_commits(project, scope, target)
    pool = set(own) | set(unlabeled_commits(project, scope, target))
    if not pool:
        return None
    ok, out = git(project, "rev-list", "HEAD")
    return next((s for s in out.split() if s in pool), own[0] if own else None) if ok else (own[0] if own else None)


def base_for(project, scope, target):
    commits = scope_commits(project, scope, target)
    if not commits:
        raise Stop(f"{label(scope, target)} 의 이름으로 한 저장(메시지가 작업 번호로 시작하는 저장)이 없어 리뷰할 변경을 찾지 못했습니다",
                   "저장 메시지를 `<작업 번호> <요구 번호> — <한 줄>` 로 쓴 저장을 만든 뒤 다시 부르십시오")
    parent = resolve(project, commits[-1] + "^")
    return parent or EMPTY_TREE


# ---- 바뀐 곳 · 이어진 코드 · 검사 도구 ----
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def hunks(project, base, commit):
    """→ [{"파일", "시작", "끝"}] — 더하거나 바꾼 줄 범위(지운 줄만 있는 곳은 그 자리 한 줄)."""
    ok, out = git(project, "diff", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=AM", base, commit)
    result, current = [], None
    for line in out.splitlines() if ok else []:
        if line.startswith("+++ "):
            path = line[4:].split("\t")[0]
            current = path[2:] if path.startswith("b/") else None
            continue
        m = HUNK.match(line)
        if m and current:
            start, count = int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1
            result.append({"파일": current, "시작": max(start, 1), "끝": max(start, 1) if count == 0 else start + count - 1})
    return result


IMPORT_PY = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", re.M)
IMPORT_JS = re.compile(r"""(?:require\(\s*|from\s+|import\s+)['"]\.{0,2}/?([\w./-]+)['"]""")
CONFIG_EXT = (".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env", ".xml", ".properties")
# 이어짐 규칙 표(F19 REQ-H08-73): (이름, 읽는 파일의 확장자, 정규식 틀). {s} = 바뀐 파일의 이름(확장자 뺀 것). 새 이어짐은 이 표에 줄 하나로 더한다.
LINKS = (
    ("불러오기 글", CODE_EXT, r"(?:import|from|require|include|source|using)\b[^\n]*(?<![\w]){s}(?![\w])"),
    ("파일 이름 글", CODE_EXT, r"(?<![\w]){s}\.(?:py|js|mjs|ts)\b"),
    ("문자열로 부름", CODE_EXT, r"""["'`](?:[\w.-]*/)*{s}(?:\.\w+)?["'`]"""),
    ("설정 파일", CONFIG_EXT, r"(?<![\w]){s}(?![\w])"),
)
TESTISH = re.compile(r"(?:^|/)(?:tests?|spec)/|(?:^|/)test_|_test\.|\.test\.|\.spec\.")


def stem_of(path):
    return os.path.splitext(os.path.basename(path))[0]


def related_code(project, commit, changed):
    """바뀐 코드 파일에 이어진 코드 → 정렬된 파일 목록: 그 파일을 불러 쓰는 곳 · 그 파일이 불러 쓰는 곳 · 이름이 겹치는 시험.
    shortcut: 파일 이름(확장자 뺀 이름)이 불러오기 글 · 따옴표 안 문자열 · 설정 파일 글에 나오는지로만 이어짐을 본다(이름을 조각 내어 만들어 부르는 곳은 놓치고 이름이 흔한 파일은 더 잡음), 이어진 곳을 빠뜨린 일이 실제로 나올 때 고친다
    """
    ok, listing = git(project, "ls-tree", "-r", "--name-only", commit)
    tracked = [x for x in listing.splitlines() if x] if ok else []
    code = [x for x in tracked if x.lower().endswith(CODE_EXT)]
    configs = [x for x in tracked if x.lower().endswith(CONFIG_EXT)]
    by_stem = {}
    for x in code:
        by_stem.setdefault(stem_of(x), []).append(x)
    changed_code = [c for c in changed if c.lower().endswith(CODE_EXT)]
    found = set()
    for c in changed_code:
        s = stem_of(c)
        text = show_file(project, commit, c) or ""
        for m in IMPORT_PY.finditer(text):  # 부르는 곳
            names = [m.group(1)] if m.group(1) else [x.strip().split(" as ")[0] for x in m.group(2).split(",")]
            for n in names:
                found.update(by_stem.get(n.split(".")[-1], []) + by_stem.get(n.split(".")[0], []))
        for m in IMPORT_JS.finditer(text):
            found.update(by_stem.get(stem_of(m.group(1)), []))
        for x in code[:SCAN_LIMIT] + configs[:SCAN_LIMIT]:  # 쓰는 곳 · 문자열로 부르는 곳 · 설정으로 이어진 곳(이어짐 규칙 표 LINKS)
            if x == c or x in found:
                continue
            ext = os.path.splitext(x)[1].lower()
            body = show_file(project, commit, x) or ""
            if any(ext in exts and re.search(tpl.replace("{s}", re.escape(s)), body) for _, exts, tpl in LINKS):
                found.add(x)
        found.update(x for x in code if TESTISH.search(x) and s in os.path.basename(x))  # 시험
    return sorted(f for f in found if f not in changed)[:RELATED_LIMIT]


def checker_findings(project, commit, spans):
    """바뀐 줄 안에서 검사 도구(core/code_honesty.py)가 찾은 곳 → [{"파일", "줄", "글"}]."""
    import code_honesty  # 이 검사 도구가 없으면 「찾은 것 없음」 으로 지나가지 않고 가져오기 오류로 멈춘다
    out = []
    for path in sorted({s["파일"] for s in spans if s["파일"].lower().endswith(tuple(code_honesty.CODE_EXTS))}):  # F19 REQ-H08-81: 파이썬만이 아니라 코드 확장자 파일 모두(언어 규칙 표)
        text = show_file(project, commit, path)
        if text is None:
            continue
        if path.lower().endswith(".py"):
            marks_bad = [(m["줄"], "고칠 때 없는 지름길 표시") for m in code_honesty.marks(text) if not m["꼴이 맞음"]]
            items = [(n, f"오류를 조용히 삼킴: {shown[:50]}") for n, shown in code_honesty.swallowed(text)] + \
                    [(n, f"속이 빈 함수 {name}") for n, name in code_honesty.hollow(text)] + marks_bad
        else:
            items = [(n, f"{rule}: {why[:60]}") for n, rule, why in code_honesty.issues(text, path)]
        for n, shown in items:
            if any(s["파일"] == path and s["시작"] <= n <= s["끝"] for s in spans):
                out.append({"파일": path, "줄": n, "글": shown})
    return out


def default_rev(project, scope, target):
    """F5d 상-4: --commit 을 적지 않았을 때 리뷰할 저장 — 회차 리뷰는 그 회차 작업의 마지막 저장, 그 밖은 HEAD."""
    return (round_top(project, scope, target) if scope == "회차" else None) or "HEAD"


def without_blank(project, commit, spans):
    """F5d 상-4: 공백뿐인 줄은 답할 줄이 아니다 → 바뀐 곳을 빈 줄에서 갈라 코드 줄만 남긴다(바뀐 곳이 빈 줄뿐이면 그 곳은 빠진다). 파일을 읽지 못하면 그대로 둔다."""
    texts, out = {}, []
    for s in spans:
        if s["파일"] not in texts:
            texts[s["파일"]] = show_file(project, commit, s["파일"])
        body = texts[s["파일"]]
        if body is None:
            out.append(s)
            continue
        lines = body.splitlines()
        run = None
        for n in range(s["시작"], s["끝"] + 1):
            if n <= len(lines) and not lines[n - 1].strip():
                if run:
                    out.append({"파일": s["파일"], "시작": run[0], "끝": run[1]})
                run = None
            else:
                run = (run[0], n) if run else (n, n)
        if run:
            out.append({"파일": s["파일"], "시작": run[0], "끝": run[1]})
    return out


def later_round_commits(project, scope, target, last, commit):
    """F5d 상-4: 리뷰할 저장(commit)이 그 회차 작업의 마지막 저장(last) 뒤로 더 나아가 있고 그 사이에 다음 회차 작업의 저장이 있으면 → [(해시, 회차)]."""
    if scope != "회차" or not str(target).isdigit() or not last or last == commit or not is_ancestor(project, last, commit):
        return []
    later_tasks = {}
    for r in ledger(project):
        tid, mine = (r.get("작업 ID") or "").strip(), rnd(r.get("회차"))
        if tid and mine.isdigit() and int(mine) > int(target):
            later_tasks[tid] = mine
    ok, out = git(project, "log", "--format=%H%x09%s", f"{last}..{commit}")
    found = []
    for line in out.splitlines() if ok else []:
        sha, _, subject = line.partition("\t")
        words = subject.split()
        if words and words[0] in later_tasks:
            found.append((sha, later_tasks[words[0]]))
    return found


def prepare(project, scope, target, rev=None):
    """리뷰어에게 줄 목록. 같은 입력이면 같은 목록이다. rev 를 적지 않으면 회차 리뷰는 그 회차 작업의 마지막 저장까지(다음 회차 저장이 섞이지 않게), 그 밖은 HEAD."""
    top = round_top(project, scope, target) if scope == "회차" else None
    commit = resolve(project, rev or default_rev(project, scope, target))
    if not commit:
        raise Stop(f"저장 시점 「{rev}」 을(를) 찾지 못했습니다", "git log 로 저장 해시를 확인해 다시 부르십시오")
    later = later_round_commits(project, scope, target, top, commit)
    if later:
        raise Stop(f"{label(scope, target)} 리뷰에 쓰려는 저장({commit[:10]}) 에는 다음 회차({later[0][1]}회차) 작업의 저장({later[0][0][:10]})이 섞여 있어 이 회차의 변경만 볼 수 없습니다",
                   f"이 회차 작업의 마지막 저장 {top[:10]} 로 리뷰하십시오(--commit {top[:10]} 을 붙이거나 --commit 을 적지 않으면 이 저장까지만 봅니다)")
    base = base_for(project, scope, target)
    spans = without_blank(project, commit, hunks(project, base, commit))
    changed = sorted({s["파일"] for s in spans})
    return {"범위": {"종류": scope, "대상": target, "저장": commit, "이전 저장": base}, "바뀐 곳": spans, "이어진 코드": related_code(project, commit, changed),
            "검사 지적": checker_findings(project, commit, spans)}


def render_packet(packet):
    rng = packet["범위"]
    lines = [f"리뷰할 것: {label(rng['종류'], rng['대상'])} · 저장 {rng['저장'][:10]} (바뀐 곳은 {rng['이전 저장'][:10]} 이후)", "", "바뀐 곳(줄마다 답해야 합니다):"]
    lines += [f"  - {h['파일']} {h['시작']}~{h['끝']}줄" for h in packet["바뀐 곳"]] or ["  (없음)"]
    if packet["이어진 코드"]:
        lines += ["", "이어진 코드(읽거나, 안 읽은 까닭을 적어야 합니다):"] + [f"  - {x}" for x in packet["이어진 코드"]]
    else:
        lines += ["", "이어진 코드: 없음"]
    lines +=["", "검사 도구가 찾은 곳(답해야 합니다):"] + ([f"  - {c['파일']} {c['줄']}줄: {c['글']}" for c in packet["검사 지적"]] or ["  (없음)"])
    return "\n".join(lines)


# ---- 리뷰 답 검사 ----
def parse_span(text):
    """「12」 · 「3-9」 → (3, 9). 모르는 꼴이면 None."""
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-~]\s*(\d+))?\s*", str(text))
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    return (a, b) if b >= a >= 1 else None


def parse_spans(text):
    """G6b 상-1: 「44」 · 「3-9」 · 「44, 54」 · 「3-4, 9」 처럼 떨어진 줄도 받는다 → [(시작, 끝), …]. 모르는 꼴이면 빈 목록."""
    parts = [p for p in re.split(r"[,·、]|\s+및\s+|\s*와\s*", str(text)) if p.strip()]
    spans = [parse_span(p) for p in parts]
    return spans if spans and all(spans) else []


def squeeze(text):
    return re.sub(r"\s+", "", str(text))


def text_of(value):
    return value.strip() if isinstance(value, str) else ""


PLACEHOLDERS = {"없음", "문제없음", "이상없음", "해당없음", "ok", "okay", "x", "통과", "반려", "확인", "확인함", "좋음", "맞음", "-", "n/a"}  # 내용이 없는 대답(요구 H08-79 · 81) — 답이 이것뿐이면 답한 것으로 세지 않는다
EVIDENCE_MIN = 5  # 증거 · 까닭의 최소 글자 수(공백 뺀 것)
BULK_LINES = 20  # 내용 없는 한 줄 답으로 덮을 수 있는 바뀐 줄 수의 상한(이보다 길면 줄 범위를 나눠 따로 읽었다는 근거가 있어야 한다)


def is_placeholder(text):
    s = squeeze(text_of(text)).lower().strip(".·")
    return not s or s in PLACEHOLDERS


def verdict_problems(data):
    out = []
    for key in VERDICTS:
        v = data.get(key)
        if not isinstance(v, dict):
            out.append(f"「{key}」 이 없습니다(명세에 맞는가와 코드 품질은 따로 판정해야 합니다)")
            continue
        result = v.get("결과")
        if result not in ("통과", "반려"):
            out.append(f"「{key}」 의 결과는 통과 · 반려 가운데 하나여야 합니다")
        elif result == "통과" and not text_of(v.get("증거")):
            out.append(f"「{key}」 이 통과인데 증거가 없습니다(무엇을 보고 통과라고 했는지)")
        elif result == "반려" and not text_of(v.get("까닭")):
            out.append(f"「{key}」 이 반려인데 까닭이 없습니다")
        else:
            field = "증거" if result == "통과" else "까닭"
            if is_placeholder(v.get(field)) or len(squeeze(text_of(v.get(field)))) < EVIDENCE_MIN:
                out.append(f"「{key}」 의 {field} 「{text_of(v.get(field))[:20]}」 은(는) 내용이 없는 대답입니다({'무엇을 보고 통과라고 했는지' if result == '통과' else '무엇이 왜 문제인지'} 한 문장 이상으로 적습니다)")
    return out


FINDING_CELLS = ("사례", "고치는 법", "안 고치면")
CASE_MIN = 10  # 사례의 최소 글자 수(공백 뺀 것)


def finding_cell_problems(findings):
    """F19 REQ-H08-74 · 75: 지적은 구체적인 사례 · 고치는 법 · 고치지 않으면 생길 일이 모두 있어야 한다 — 칸이 비었거나 사례가 한두 낱말이거나 세 칸이 같은 글이면 지적을 받지 않고 리뷰어에게 다시 받는다.
    사례가 실제로 일어나는지는 못 본다(지침 · 리뷰어 몫). 틀린 지적이 사라지지 않게 사례 앞부분을 글에 남긴다(리뷰 시도 기록에 이 글이 남는다)."""
    out = []
    for f in findings:
        case = text_of(f.get("사례"))
        name = f"지적 {f.get('번호')}({f.get('심각도')}: {case[:40] or '사례 칸이 비어 있음'})"
        blank = [k for k in FINDING_CELLS if not text_of(f.get(k))]
        if blank:
            out.append(f"{name} 의 {' · '.join('「' + k + '」' for k in blank)} 칸이 비어 있습니다(지적은 구체적인 사례 · 고치는 법 · 고치지 않으면 생길 일이 모두 있어야 합니다 · 사례를 댈 수 없으면 지적하지 않습니다)")
        elif len(squeeze(case)) < CASE_MIN:
            out.append(f"{name} 의 「사례」 가 너무 짧습니다(어떤 입력이나 상황에서 무엇이 어떻게 되는지 구체적으로 적습니다)")
        elif len({squeeze(text_of(f.get(k))) for k in FINDING_CELLS}) < len(FINDING_CELLS):
            out.append(f"{name} 의 「사례」 · 「고치는 법」 · 「안 고치면」 가운데 같은 글이 있습니다(칸마다 다른 내용을 적습니다)")
    return out


ELLIPSIS = re.compile(r"\.{3,}|…+|⋯+")


def quote_missing(quote, window):
    """F5d 상-4: 인용이 둘레 코드에 있는가 → 없는 조각(없으면 None). 「...」 · 「…」 로 줄인 인용은 줄임표로 나눈 조각이 차례대로 있으면 받는다(조각 하나라도 없으면 지어낸 인용)."""
    pieces = [p.strip() for p in ELLIPSIS.split(str(quote)) if squeeze(p)]
    if sum(len(squeeze(p)) for p in pieces) < 3:
        return str(quote).strip()  # 줄임표만 있거나 거의 비면 인용이 아니다
    where = squeeze(window)
    pos = 0
    for p in pieces:
        found = where.find(squeeze(p), pos)
        if found < 0:
            return p
        pos = found + len(squeeze(p))
    return None


def finding_marks(project, commit, findings):
    """G6b 상-1: 지적 목록 → (남길 지적들, 버린 항목 알림 글들). 지적 하나의 칸이 틀렸다고 답 전체를 버리지 않는다 — 틀린 지적에는 「확인 안 됨」 칸에 까닭을 적어 남기고(상 · 중이면 그대로 열린 지적으로 센다 · 몰래 지워 통과하지 못하게), 나머지 지적은 그대로 받는다."""
    kept, dropped, seen = [], [], set()
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            if f is None or not str(f).strip():
                dropped.append(f"지적 {i} 번이 비어 있어 기록하지 않았습니다")
                continue
            # G6d 새-중-1: 글로 쓴 지적은 버리지 않는다 — 글 전체를 사례로 하는 상 지적으로 남기고(칸을 모르니 확인 안 됨 표시) 열린 지적으로 센다
            f = {"번호": f"F{i}-{len(seen) + 1}", "심각도": "상", "사례": str(f).strip()[:300], "고치는 법": "", "안 고치면": "", "파일": "", "줄": "", "인용": "",
                 "확인 안 됨": "항목이 아니라 글로 쓴 지적이라 칸을 알 수 없음 · 상으로 셈 · 리뷰어에게 칸을 채워 다시 받으십시오"}
            seen.add(f["번호"])
            kept.append(f)
            continue
        f = dict(f)
        why = []
        number = text_of(f.get("번호"))
        if not number or number in seen:
            why.append("번호가 없거나 다른 지적과 겹쳐 새 번호를 붙임")
            number = f"F{i}-{len(seen) + 1}"
            f["번호"] = number
        seen.add(number)
        if f.get("심각도") not in SEVERITIES:  # G6d 새-중-1: 낱말이 달라도 지적을 놓치지 않는다 — 모르는 심각도는 상으로 센다(고쳐야 하거나 코드로 반박해야 닫힌다)
            why.append(f"심각도 「{text_of(f.get('심각도'))[:20]}」 은(는) 상 · 중 · 하가 아니라 상으로 셈")
            f["원래 심각도"] = text_of(f.get("심각도"))
            f["심각도"] = "상"
        for key in ("사례", "고치는 법", "안 고치면"):
            if not text_of(f.get(key)):
                why.append(f"「{key}」 칸이 비어 있음")
        spans, path, quote = parse_spans(f.get("줄")), text_of(f.get("파일")), text_of(f.get("인용"))
        if not path or not spans or len(squeeze(quote)) < 3:
            why.append("파일 · 줄 · 인용 칸 가운데 비었거나 읽을 수 없는 칸이 있음")
        else:
            body = show_file(project, commit, path)
            if body is None:
                why.append(f"파일 「{path}」 이 이 저장 시점에 없음")
            else:
                lines = body.splitlines()
                window = "".join("".join(lines[max(a - 3, 0):b + 2]) for a, b in spans)
                missing = quote_missing(quote, window)
                if missing is not None:
                    why.append(f"「인용」 칸의 「{missing[:40]}」 이(가) {path} {f.get('줄')}줄 둘레의 실제 코드에 없음")
        if why:
            f["확인 안 됨"] = " · ".join(why)
        kept.append(f)
    return kept, dropped


def covered_lines(data):
    """리뷰가 답한 줄 {파일: {줄}} — 바뀐 곳 답과 지적의 줄을 합친다."""
    got = {}
    for entry in list(data.get("바뀐 곳 답") or []) + list(data.get("지적") or []):
        if not isinstance(entry, dict):
            continue
        answered = text_of(entry.get("답")) or text_of(entry.get("사례"))
        if answered and text_of(entry.get("파일")):
            for span in parse_spans(entry.get("줄")):
                got.setdefault(text_of(entry["파일"]), set()).update(range(span[0], span[1] + 1))
    return got


def finding_lines(data):
    """지적이 가리킨 줄 {파일: {줄}}."""
    got = {}
    for f in data.get("지적") or []:
        if isinstance(f, dict) and text_of(f.get("파일")):
            for span in parse_spans(f.get("줄")):
                got.setdefault(text_of(f["파일"]), set()).update(range(span[0], span[1] + 1))
    return got


def ranges(numbers):
    out, run = [], []
    for n in sorted(numbers):
        if run and n == run[-1] + 1:
            run.append(n)
        else:
            if run:
                out.append(run)
            run = [n]
    if run:
        out.append(run)
    return [f"{r[0]}" if len(r) == 1 else f"{r[0]}~{r[-1]}" for r in out]


def coverage_problems(packet, data):
    out = []
    if not isinstance(data.get("바뀐 곳 답", []), list) or not isinstance(data.get("검사 답", []), list):
        return ["「바뀐 곳 답」 · 「검사 답」 은 목록이어야 합니다"]
    got = covered_lines(data)
    missing = {}
    for h in packet["바뀐 곳"]:
        for n in range(h["시작"], h["끝"] + 1):
            if n not in got.get(h["파일"], set()):
                missing.setdefault(h["파일"], set()).add(n)
    for path, nums in sorted(missing.items()):
        out.append(f"「바뀐 곳 답」 칸에 {path} 의 {' · '.join(ranges(nums))}줄 답이 없습니다(코드가 있는 줄마다 답해야 합니다 · 빈 줄은 답하지 않아도 됩니다)")
    for e in data.get("바뀐 곳 답") or []:  # F19 REQ-H08-81: 「문제 없음」 같은 내용 없는 한 줄로 긴 줄 범위를 덮지 못한다
        if isinstance(e, dict) and is_placeholder(e.get("답")):
            for a, b in parse_spans(e.get("줄")):
                if b - a + 1 > BULK_LINES:
                    out.append(f"「바뀐 곳 답」 칸의 {text_of(e.get('파일'))} {a}~{b}줄({b - a + 1}줄)을 「{text_of(e.get('답'))[:20] or '빈 답'}」 한 줄로 덮었습니다({BULK_LINES}줄이 넘는 곳은 줄 범위를 나누어 무엇을 보았는지 답마다 적습니다)")
    answers = [e for e in data.get("검사 답") or [] if isinstance(e, dict) and text_of(e.get("답"))]
    for c in packet["검사 지적"]:
        near = {c["줄"] - 1, c["줄"], c["줄"] + 1}
        by_answer = any(text_of(e.get("파일")) == c["파일"] and any(sp[0] in near for sp in parse_spans(e.get("줄"))) for e in answers)
        if not by_answer and not (near & finding_lines(data).get(c["파일"], set())):  # 「바뀐 곳 답」의 문제 없음은 검사 도구가 찾은 곳의 답이 아니다(그곳을 따로 보았다는 답이나 지적이어야 한다)
            out.append(f"「검사 답」 칸에 검사 도구가 찾은 곳 {c['파일']} {c['줄']}줄({c['글']})의 답이 없습니다")
    return out


def reading_problems(packet, data):
    read_ = {str(x).replace("\\", "/") for x in data.get("읽은 곳") or []}
    skipped = {text_of(e.get("파일")).replace("\\", "/") for e in data.get("안 읽은 곳") or [] if isinstance(e, dict) and text_of(e.get("까닭"))}
    left = [x for x in packet["이어진 코드"] if x not in read_ and x not in skipped]
    return [f"「읽은 곳」 · 「안 읽은 곳」 칸에 이어진 코드 {' · '.join(left)} 이(가) 없습니다(읽었으면 「읽은 곳」 에, 안 읽었으면 까닭과 함께 「안 읽은 곳」 에 적습니다)"] if left else []


def session_marks(project):
    out = set()
    try:
        with open(os.path.join(project, "세션표지.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄의 세션만 모은다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("code_review:session_marks", _err, project)
                    continue
                if isinstance(row, dict) and isinstance(row.get("세션"), str):
                    out.add(row["세션"])
    except OSError as _err:  # 세션표지 파일이 없거나 못 읽으면 빈 집합이다 · 같은 파일을 읽는 last_maker 가 만든 쪽을 몰라 record 가 「만든 쪽 세션을 알 수 없습니다」 로 멈추므로 리뷰어 검사가 풀리지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:session_marks", _err, project)
        pass
    return out


def last_maker(project):
    try:
        with open(os.path.join(project, "세션표지.jsonl"), encoding="utf-8", errors="replace") as f:
            rows = [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError) as _err:  # 세션표지를 못 읽으면 만든 쪽을 모르는 것(빈 글)이다 · record 가 「만든 쪽 세션을 알 수 없습니다」 로 리뷰 기록을 거절한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:last_maker", _err, project)
        return ""
    sessions = [r["세션"] for r in rows if isinstance(r, dict) and isinstance(r.get("세션"), str)]
    return sessions[-1] if sessions else ""


# shortcut: 리뷰어 세션의 호출 기록은 Claude Code 가 <설정 폴더>/projects/<폴더>/<세션 번호>.jsonl 에 남기는 꼴(2026-11-13 이 PC 의 기록 폴더에서 본 대로 · assistant 줄의 tool_use)을 읽는다 — 폴더 이름 규칙은 따지지 않고 세션 번호(uuid)로 찾고 못 찾으면 대조하지 못했다고 알리며 받는다, 고칠 때 = 그 꼴이 바뀌어 실제 run 의 흔적이 안 찾아질 때
def session_calls(sid):
    """G12d: 그 세션이 부른 도구의 수와 입력 글(파일 경로 · 명령) 전체 — 프로그램이 남긴 호출 기록에서 읽는다. 기록을 못 찾으면 None. (REQ-H08-70 · H08-51 이 함께 쓴다)"""
    import glob
    roots = [os.environ.get("FRAMEWORK_CLAUDE_PROJECTS") or os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")]
    found = next((p for root in roots for p in glob.glob(os.path.join(root, "*", f"{sid}.jsonl"))), None) if sid else None
    if not found:
        return None
    calls, blob = 0, []
    try:
        with open(found, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄의 도구 호출을 센다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("code_review:session_calls", _err)
                    continue
                m = d.get("message") if isinstance(d, dict) else None
                for part in (m.get("content") if isinstance(m, dict) and isinstance(m.get("content"), list) else []):
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        calls += 1
                        blob.append(json.dumps(part.get("input"), ensure_ascii=False).replace("\\\\", "/").replace("\\", "/"))
    except OSError as _err:  # 호출 기록 파일을 못 읽으면 None(기록을 못 찾음)이다 · reviewer_trace 가 {찾음: False} 로 남기고 받는다(다른 PC 에서 리뷰가 막다른 길이 되지 않게 · 위 shortcut)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:session_calls", _err)
        return None
    return calls, "\n".join(blob)


def reviewer_trace(project, sid, data):
    """G12d REQ-H08-70: 리뷰어 세션이 실제로 코드를 열어 봤는지를 프로그램이 남긴 그 세션의 호출 기록과 견준다 → (줄에 남길 흔적, 못 받는 까닭 글 · 빈 글).
    기록을 못 찾으면 {"찾음": False} 로 남기고 받는다(AI 가 적은 값이 아니라 기록을 대조하지만, 기록이 없을 때까지 막으면 다른 PC 에서 리뷰가 막다른 길이 된다).
    통과 답만 따진다: 도구 호출이 하나도 없으면(읽지 않은 통과) · 「읽은 곳」 에 적은 파일이 호출 기록 어디에도 없으면 받지 않는다. 반려는 고칠 것을 이미 알린 답이라 흔적만 남긴다."""
    got = session_calls(sid)
    if got is None:
        return {"찾음": False}, ""
    calls, text = got
    claimed = [x for x in (data.get("읽은 곳") or []) if isinstance(x, str)] if isinstance(data, dict) else []
    missing = [x for x in claimed if os.path.basename(x.replace("\\", "/")) not in text]
    trace = {"찾음": True, "도구 호출": calls, "읽었다는데 기록에 없음": missing}
    passed = isinstance(data, dict) and all(isinstance(data.get(k), dict) and data[k].get("결과") == "통과" for k in VERDICTS)
    if passed and calls == 0:
        return trace, "리뷰어 세션의 호출 기록(프로그램이 남긴 것)에 파일을 열거나 찾은 도구 호출이 하나도 없습니다 — 코드를 직접 읽지 않은 통과 답은 받지 않습니다"
    if passed and missing:
        return trace, f"리뷰어가 「읽은 곳」 에 적은 파일 {' · '.join(missing)} 이(가) 그 세션의 호출 기록에 없습니다 — 열어 보지 않은 파일을 읽었다고 적은 통과 답은 받지 않습니다"
    return trace, ""


# ---- 기록 읽기 ----
def reviews_of(project, scope, target):
    return [r for r in read(project) if r.get("event") == "review" and r.get("범위") == scope and r.get("대상") == target]


def open_findings(project, review):
    """리뷰의 상 · 중 지적 가운데 고친 기록이 없는 것의 번호들."""
    fixed = {r.get("지적") for r in read(project) if r.get("event") in ("fixed", "disputed") and r.get("리뷰") == review["번호"]}  # 고쳤다는 기록 · 틀린 지적이라고 코드 근거와 함께 반박한 기록(G6d 새-중-4)
    return [f["번호"] for f in review.get("지적", []) if f.get("심각도") in ("상", "중") and f["번호"] not in fixed]


def disputed_of(project, review):
    """리뷰의 지적 가운데 「틀린 지적」 으로 반박해 닫은 것들의 기록 줄(G6d 새-중-4)."""
    return [r for r in read(project) if r.get("event") == "disputed" and r.get("리뷰") == review["번호"]]


# ---- 명령 ----
def cmd_prepare(a):
    packet = prepare(a.project, a.scope, norm_target(a.scope, a.target), a.commit)
    print(json.dumps(packet, ensure_ascii=False) if a.json else render_packet(packet))
    return 0


def record(project, scope, target, rev, data, reviewer, maker, by_user=""):
    if scope not in ("작업", "회차"):
        raise Stop("리뷰 범위는 작업 · 회차 가운데 하나입니다", "--scope 작업 또는 --scope 회차 로 다시 부르십시오")
    target = norm_target(scope, target)
    reviewer, maker = (reviewer or "").strip(), (maker or "").strip()
    if not reviewer:
        raise Stop("리뷰한 세션(--reviewer)이 적혀 있지 않습니다", "리뷰를 한 다른 AI 의 세션 번호를 적어 다시 부르십시오")
    if not maker:
        raise Stop("만든 쪽 세션을 알 수 없습니다(세션표지.jsonl 이 비어 있습니다 · 만든 쪽은 말씀 받는 훅이 남긴 세션표지에서만 읽습니다)", "세션표지가 남는 설치 상태에서 다시 부르십시오(만든 쪽과 리뷰어가 다른지 확인해야 합니다)")
    if reviewer == maker or reviewer in session_marks(project):
        raise Stop("리뷰어가 코드를 만든 쪽(만든 AI 의 세션)과 같습니다 · 만든 AI 의 자기 검토는 리뷰로 세지 않습니다", "코드를 만들지 않은 새 세션(code_review.py run)이 리뷰하게 한 뒤 그 답을 기록하십시오")
    if not isinstance(data, dict):
        raise Stop("리뷰 답이 JSON 항목이 아닙니다", "리뷰 답 형식(code_review.py prepare 가 보인 항목)대로 다시 만드십시오")
    commit = resolve(project, rev or default_rev(project, scope, target))
    if not commit:
        raise Stop(f"저장 시점 「{rev}」 이(가) 이 프로젝트에 없습니다(리뷰는 정확히 어느 저장 시점의 코드를 봤는지 적어야 합니다)", "git log 로 있는 저장 해시를 확인해 다시 부르십시오")
    head = resolve(project, "HEAD")
    if head and not is_ancestor(project, commit, head):
        raise Stop("그 저장 시점은 지금 가지의 기록에 들어 있지 않습니다", "지금 작업 중인 가지의 저장 해시로 다시 부르십시오")
    prior = reviews_of(project, scope, target)
    limit = fix_limit(project, scope)
    if len(prior) + 1 > limit + 1:
        raise Stop(f"{label(scope, target)} 의 리뷰 뒤 고치기는 {count_ko(limit)} 번까지입니다 · 이미 {len(prior)} 번 리뷰받았습니다",
                   f"더 고치지 말고 남은 지적을 `code_review.py leftover` 로 여섯 칸 기록에 남기고 `code_review.py report` 로 사용자께 보고하십시오")
    if prior and not prior[-1].get("통과"):
        left = open_findings(project, prior[-1])
        if left:
            raise Stop(f"앞 리뷰({prior[-1]['번호']})의 상 · 중 지적 {' · '.join(left)} 에 고친 기록이 없습니다", f"지적을 고친 저장을 만들고 code_review.py fixed {prior[-1]['번호']} {left[0]} --commit <고친 저장> 으로 남긴 뒤 다시 리뷰받으십시오")
        if commit == prior[-1]["저장"] and not disputed_of(project, prior[-1]):  # 틀린 지적으로 반박한 것만 남겼다면 코드는 그대로여도 다시 리뷰받을 수 있다(G6d 새-중-4)
            raise Stop("앞 리뷰에서 반려된 저장 시점 그대로라 다시 리뷰받을 수 없습니다", "고친 저장을 만든 뒤 그 저장 시점으로 다시 리뷰받으십시오")
        for r in read(project):
            if r.get("event") == "fixed" and r.get("리뷰") == prior[-1]["번호"] and not is_ancestor(project, r["저장"], commit):
                raise Stop(f"리뷰한 저장 시점이 고친 저장({r['저장'][:10]}) 뒤가 아닙니다", "고친 저장을 포함한 저장 시점으로 다시 리뷰받으십시오")
    packet = prepare(project, scope, target, commit)
    problems = verdict_problems(data)
    if not isinstance(data.get("지적", []), list):
        problems.append("「지적」 은 목록이어야 합니다")
    findings, dropped = finding_marks(project, commit, data.get("지적") if isinstance(data.get("지적"), list) else [])
    problems += finding_cell_problems(findings)  # F19 REQ-H08-74 · 75: 칸이 빈 지적은 받지 않고 리뷰어에게 다시 받는다(통과 · 반려 모두)
    gaps = coverage_problems(packet, data) + reading_problems(packet, data)
    passed = all(isinstance(data.get(k), dict) and data[k].get("결과") == "통과" for k in VERDICTS)
    if passed:  # 통과는 「다 보았다」는 주장이라 빠진 답이 있으면 받지 않는다 · 반려는 이미 고칠 것이 있다는 답이라 빠진 곳을 적어 두고 받는다(G6b 상-1: 일부 칸이 틀렸다고 답 전체를 버리지 않는다)
        problems += gaps
    if passed and any(f.get("심각도") in ("상", "중") for f in findings):
        problems.append("두 판정이 모두 통과인데 상 · 중 지적이 있습니다(상 · 중 지적이 있으면 반려로 적거나 심각도를 다시 보십시오)")
    trace, trace_why = reviewer_trace(project, reviewer, data)  # G12d REQ-H08-70: 리뷰어 세션의 호출 기록과 대조(run 의 새 세션 · record 로 넣는 세션 번호 모두)
    if trace_why:
        problems.append(trace_why)
    if problems:
        raise AnswerRefused("리뷰 답을 기록으로 받지 않았습니다 — 리뷰어가 낸 답의 칸이 규칙에 맞지 않아서입니다(리뷰한 코드나 시험 파일 때문이 아닙니다 · 옛 시험 파일을 지우거나 고쳐도 풀리지 않습니다). 틀린 칸:\n- " + "\n- ".join(problems),
                            "리뷰어에게 위의 칸만 채우거나 고쳐 다시 답하게 한 뒤 다시 기록하십시오(채우지 못하는 것을 채운 것처럼 적지 않습니다)")
    number = f"R-{sum(1 for r in read(project) if r.get('event') == 'review') + 1}"
    row = {"event": "review", "번호": number, "범위": scope, "대상": target, "차수": len(prior) + 1, "저장": commit, "이전 저장": packet["범위"]["이전 저장"], "리뷰어": reviewer, "만든 쪽": maker,
           "명세": data["명세 판정"], "품질": data["품질 판정"], "통과": passed, "지적": findings, "읽은 곳": list(data.get("읽은 곳") or [])}
    if not passed and gaps:
        row["빠진 답"] = gaps
    if dropped:
        row["버린 항목"] = dropped
    row["호출 흔적"] = trace
    if by_user:
        row["사용자 전달"] = by_user
    append(project, row)
    return row


def cmd_record(a):
    import spoken_log
    said = (a.record or "").strip()
    saved = resolve(a.project, a.commit or default_rev(a.project, a.scope, norm_target(a.scope, a.target)))
    ok, when = git(a.project, "show", "-s", "--format=%cI", saved) if saved else (False, "")
    start = None
    if ok:  # 리뷰하는 저장이 만들어진 뒤에 하신 말씀이어야 한다(저장 시각은 시간대가 붙어 있어 이 PC 시각으로 바꿔 견준다)
        try:
            start = datetime.fromisoformat(when.strip()).astimezone().replace(tzinfo=None).isoformat(timespec="seconds")
        except ValueError as _err:  # 시각을 못 읽으면 모름(None)으로 두고 부르는 쪽이 그 조건을 걸지 않거나 더 엄격하게 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("code_review:cmd_record", _err)
            start = None
    row_said, why_not = spoken_log.fresh_last(a.project, said, after_at=start)  # 회차 끝 리뷰 2 중-2: 통째로 · 저장 뒤 · 마지막 말씀(옛 「좋아요」로 지어낸 리뷰어의 리뷰를 넣을 수 없게)
    if row_said is None:
        raise Stop(f"record 는 사용자가 다른 도구에서 받은 리뷰를 넣는 길이라 리뷰할 저장 뒤에 하신 마지막 사용자 말씀이 있어야 합니다 — {why_not}(만든 AI 가 리뷰 답을 스스로 쓰고 리뷰어 이름만 붙여 기록할 수 없게 막아 둔 것입니다)",
                   "코드를 만들지 않은 새 세션의 리뷰는 `code_review.py run` 이 부르고 기록합니다. 사용자가 직접 받아 온 리뷰를 넣어 달라고 하신 때만, 그 말씀을 한 글자도 빼지 말고 --record 에 적어 다시 부르십시오")
    try:
        with open(a.file, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise Stop(f"리뷰 답 파일을 읽지 못했습니다({e})", "JSON 파일 경로를 확인해 다시 부르십시오")
    maker = last_maker(a.project)  # 회차 끝 리뷰 2 중-2: 만든 쪽은 말씀 받는 훅이 남긴 세션표지에서만 읽는다(--maker 로 적은 이름은 받지 않는다 · AI 가 이름을 바꿔 「만든 쪽과 같은 리뷰어 거절」을 피하지 못하게)
    row = record(a.project, a.scope, a.target, a.commit or None, data, a.reviewer, maker, said)
    print_result(a.project, row)
    return 0


def print_result(project, row):
    n_find = len(row["지적"])
    word = "통과" if row["통과"] else "반려"
    print(f"{row['번호']}: {label(row['범위'], row['대상'])} 리뷰 {row['차수']}차 — {word}로 기록했습니다(저장 {row['저장'][:10]} · 지적 {n_find}개).")
    for f in row["지적"]:
        if f.get("확인 안 됨"):
            case = re.sub(r"\s+", " ", str(f.get("사례") or "")).strip()[:80]
            print(f"지적 {f['번호']}({f.get('심각도')}{': ' + case if case else ''}) 는 칸이 맞지 않아 「확인 안 됨」 으로 표시해 두었습니다({f['확인 안 됨']}) · 지적 자체는 기록했습니다. 고치기 전에 그 지적이 맞는지 코드를 직접 보십시오 — 틀린 지적이면 `code_review.py dispute {row['번호']} {f['번호']} --why … --file … --quote …` 로 까닭과 실제 코드 줄을 적어 닫습니다.")
    for d in row.get("버린 항목") or []:
        print(f"기록하지 않은 항목이 있습니다: {d}")
    if (row.get("호출 흔적") or {}).get("찾음") is False:
        print("리뷰어 세션의 호출 기록을 찾지 못해 읽었다는 말을 실제 호출과 대조하지 못했습니다(기록에는 「호출 흔적: 찾지 못함」 으로 남겼습니다).")
    for g in row.get("빠진 답") or []:
        print(f"리뷰어가 답하지 않은 곳이 있습니다(반려라서 기록은 받았습니다): {g}")
    if not row["통과"]:
        left = open_findings(project, row)
        limit = fix_limit(project, row["범위"])
        if row["차수"] >= limit + 1:
            print(f"고치기 상한({count_ko(limit)} 번)까지 왔습니다 · 더 고치지 말고 `code_review.py leftover --scope {row['범위']} --target {row['대상']}` 으로 남은 지적을 기록하고 `report` 로 사용자께 보고하십시오.")
        elif left:
            print(f"상 · 중 지적 {' · '.join(left)} 을(를) 고친 뒤 `code_review.py fixed {row['번호']} <지적 번호> --commit <고친 저장>` 으로 남기고 다시 리뷰받습니다.")


def cmd_run(a):
    import judge_run
    scope, target = a.scope, norm_target(a.scope, a.target)
    maker = judge_run.maker_session(a.project)
    if not maker:
        raise Stop("만든 쪽 세션을 알 수 없습니다(세션표지.jsonl 이 비어 있습니다)", "코드를 만든 세션 번호를 알면 code_review.py record --maker 로 직접 기록하십시오")
    problem = run_limit_problem(a.project, scope, target)  # G6d 새-중-3: 상한을 넘으면 리뷰어를 더 부르지 않는다(체험에서 이 일로 346,798 토큰이 들었다)
    if problem:
        raise problem
    packet = prepare(a.project, scope, target, a.commit)
    sid = str(uuid.uuid4())
    prompt = ("당신은 이 코드를 만든 AI 가 아닙니다. 아래 저장 시점의 코드를 리뷰하십시오. 바뀐 곳과 이어진 코드(그 코드를 쓰는 곳 · 부르는 곳 · 시험)까지 직접 읽으십시오.\n"
              "「명세에 맞는가」와 「코드 품질」을 따로 판정하고, 통과에는 증거를 반려에는 까닭을 적으십시오. 지적마다 구체적인 사례 · 고치는 법 · 고치지 않으면 생길 일 · 인용한 코드 줄을 붙이고(세 칸 가운데 하나라도 비면 그 답은 기록되지 않고 다시 받습니다), 사례를 댈 수 없으면 지적하지 마십시오. 「문제 없음」 같은 짧은 말로 20줄이 넘는 곳을 덮지 말고 무엇을 보았는지 적으십시오.\n"
              "바뀐 줄마다, 검사 도구가 찾은 곳마다 답하십시오. 줄 칸은 한 곳이면 「44」 나 「3-9」, 떨어진 두 곳이면 「44, 54」 처럼 씁니다. 심각도는 상(쓰면 틀린 결과 · 보안 · 데이터 손상) · 중(조건에 따라 틀림 · 고치기 어려워짐) · 하(보기 나쁨)입니다.\n\n"
              + render_packet(packet) + dispute_notes(a.project, scope, target) + "\n\nJSON 항목 하나로만 답하십시오: "
              '{"명세 판정": {"결과": "통과|반려", "증거": "…", "까닭": "…"}, "품질 판정": {…}, "읽은 곳": ["파일"], "안 읽은 곳": [{"파일": "…", "까닭": "…"}], '
              '"바뀐 곳 답": [{"파일": "…", "줄": "3-9", "답": "문제 없음 또는 지적 F1"}], "검사 답": [{"파일": "…", "줄": 12, "답": "…"}], '
              '"지적": [{"번호": "F1", "심각도": "상|중|하", "파일": "…", "줄": "3-4", "인용": "실제 코드 줄", "사례": "…", "고치는 법": "…", "안 고치면": "…"}]}')
    try:
        out = judge_run.call_judge(a.project, prompt, sid)
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as e:
        raise Stop(f"리뷰어를 부르지 못했습니다({e})", "claude 가 설치돼 있는지 보고 다시 부르십시오(리뷰를 받지 못한 채 통과로 적지 않습니다)")
    outer = judge_run.outer_json(out)
    body = outer["result"] if outer and isinstance(outer.get("result"), str) else out
    data, pos = None, 0
    decoder = json.JSONDecoder()
    while True:
        pos = body.find("{", pos)
        if pos < 0:
            break
        try:
            item, _ = decoder.raw_decode(body, pos)
        except ValueError:  # JSON 이 아닌 글자는 한 글자씩 넘기며 다음 JSON 을 찾는다
            pos += 1
            continue
        if isinstance(item, dict) and "명세 판정" in item:
            data = item
            break
        pos += 1
    if data is None:
        raise failed_attempt(a.project, scope, target, packet["범위"]["저장"], AnswerRefused("리뷰어의 답에서 리뷰 항목을 꺼내지 못했습니다", "다시 부르십시오(꺼내지 못한 답을 통과로 적지 않습니다)"))
    try:
        row = record(a.project, scope, target, packet["범위"]["저장"], data, sid, maker)
    except AnswerRefused as e:
        raise failed_attempt(a.project, scope, target, packet["범위"]["저장"], e)
    print_result(a.project, row)
    return 0


def fails_of(project, scope, target):
    return [r for r in read(project) if r.get("event") == "review-fail" and r.get("범위") == scope and r.get("대상") == target]


FAIL_CAP = 3  # 기록되지 못한 리뷰 시도의 상한(이만큼 쌓이면 사용자의 새 말씀 뒤에만 한 번 더 · 한 번에 큰 토큰이 드는 일이라 끝없이 부르지 않는다)


def attempts_of(project, scope, target):
    """리뷰를 시도한 횟수 = 기록된 리뷰 + 기록되지 못한 리뷰(G6b 상-2)."""
    return len(reviews_of(project, scope, target)) + len(fails_of(project, scope, target))


def exhausted_text(project, scope, target):
    """상한에 닿았을 때 AI 가 할 일 글: 기록된 리뷰가 하나도 없으면 사용자께 넘어갈지 여쭙는 길(accept), 기록된 리뷰가 있으면 그 지적을 쉬운 말로 보고하는 길(leftover → report)."""
    if last_review(project, scope, target):
        return (f"기록된 리뷰가 있고 상한에 닿았으니 더 받지 말고 `python framework/core/code_review.py leftover --scope {scope} --target {target}` 로 남은 지적(또는 반려 까닭)을 기록한 뒤 "
                f"`report --scope {scope} --target {target}` 로 사용자께 쉬운 말로 보고하고 사용자의 말씀을 받으십시오(기록된 지적이 있어 「기록이 안 됐으니 넘어갈까요」 로 여쭙지 않습니다)")
    return way_out_text(project, scope, target)


def run_limit_problem(project, scope, target):
    """run 앞에서: 상한을 넘었으면 리뷰어를 부르지 않게 Stop 을 돌려준다(아니면 None). 시도 수 = 기록된 리뷰 + 기록되지 못한 리뷰.
    기록된 리뷰만으로 상한이면 사용자의 말씀이 있어도 더 못 받는다(record 가 어차피 받지 않는다). 기록되지 못한 시도가 섞여 상한이면 사용자가 그 뒤에 새로 말씀하신 때(다시 받아 보자는 말씀)만 한 번 더 부른다.
    shortcut: 그 말씀이 「다시 받자」 는 뜻인지는 보지 않는다(새 말씀이 있기만 하면 한 번 허락), 고칠 때 = 말씀 뜻을 작은 AI 판정으로 가를 때."""
    last = last_review(project, scope, target)
    if last and last.get("통과"):
        return None
    limit = fix_limit(project, scope)
    name = label(scope, target)
    if len(reviews_of(project, scope, target)) >= limit + 1:
        return Stop(f"{name} 은 기록된 리뷰가 이미 {len(reviews_of(project, scope, target))} 번이라 상한(고치기 {count_ko(limit)} 번)에 닿았습니다 · 리뷰어를 더 부르지 않습니다", exhausted_text(project, scope, target))
    attempts = attempts_of(project, scope, target)
    if attempts >= limit + 1:
        fails = fails_of(project, scope, target)
        if len(fails) < FAIL_CAP:  # 2026-12-06 방안 찾기: 기록되지 못한 시도는 고치기 상한을 쓰지 않는다(고친 결과를 다시 받지 못했다) · 기록 못 한 시도만 따로 FAIL_CAP 번까지
            return None
        base = int((fails[-1].get("말씀 기준") if fails else 0) or 0)
        if latest_spoken(project) > base:
            return None
        return Stop(f"{name} 의 리뷰를 {attempts} 번 시도했고 상한({count_ko(limit)} 번 고친 뒤 한 번 더)에 닿았습니다 · 사용자의 새 말씀 없이는 리뷰어를 더 부르지 않습니다", exhausted_text(project, scope, target))
    return None


def dispute_notes(project, scope, target):
    """앞 리뷰에서 「틀린 지적」 으로 반박돼 닫힌 지적들을 다음 리뷰어에게 보이는 글(없으면 빈 글)."""
    lines = []
    for review in reviews_of(project, scope, target):
        cases = {f.get("번호"): f for f in review.get("지적", [])}
        for d in disputed_of(project, review):
            f = cases.get(d.get("지적"), {})
            lines.append(f"- {review['번호']} 의 지적 {d.get('지적')}({f.get('심각도')}): {str(f.get('사례') or '')[:120]} → 틀린 지적이라는 반박: {d.get('까닭')} (근거 코드 {d.get('파일')}: {str(d.get('인용'))[:120]})")
    if not lines:
        return ""
    return ("\n\n앞 리뷰의 아래 지적은 코드를 만든 쪽이 「틀린 지적」 이라고 까닭과 실제 코드 줄을 대어 반박했습니다. 반박이 맞는지 코드를 직접 읽고 판단하십시오(반박이 틀렸다면 다시 지적하십시오):\n" + "\n".join(lines))


def way_out_text(project, scope, target):
    """리뷰가 상한까지 기록되지 못했을 때 AI 가 사용자께 전할 길(쉬운 말)."""
    return (f"{label(scope, target)} 리뷰를 {attempts_of(project, scope, target)} 번 받았지만 리뷰 결과가 끝내 기록 규칙에 맞지 않아 통과 기록이 없습니다. "
            f"사용자께 쉬운 말로 알리십시오: 「다른 AI 의 코드 검토를 여러 번 받았지만 결과 기록이 되지 않았습니다. 이 검토 없이 다음으로 넘어가도 될까요? 아니면 다시 받아 볼까요?」 "
            f"사용자가 넘어가자고 하시면 그 말씀을 한 글자도 빼지 말고 `python framework/core/code_review.py accept --scope {scope} --target {target} --record \"<사용자 말씀>\"` 로 남기십시오(말씀은 이 시도들 뒤에 하신 가장 나중 말씀이어야 합니다)")


def failed_attempt(project, scope, target, commit, err):
    """리뷰어의 답이 기록되지 못한 것을 시도로 적고, 상한에 닿았으면 사용자께 가는 길을 막는 글에 붙여 돌려준다."""
    append(project, {"event": "review-fail", "범위": scope, "대상": target, "저장": commit, "까닭": str(err)[:600], "말씀 기준": latest_spoken(project)})  # 말씀 기준 = 이때까지 사용자 말씀 수(run 이 그 뒤의 새 말씀이 있는지 본다)
    if attempts_of(project, scope, target) >= fix_limit(project, scope) + 1:
        return Stop(err.why, err.how + " — 다만 상한에 닿았습니다. " + exhausted_text(project, scope, target))
    return err


def cmd_fixed(a):
    reviews = {r.get("번호"): r for r in read(a.project) if r.get("event") == "review"}
    review = reviews.get(a.review)
    if not review:
        raise Stop(f"리뷰 {a.review} 이(가) 없습니다", "code_review.py status 로 리뷰 번호를 확인하십시오")
    finding = next((f for f in review.get("지적", []) if f.get("번호") == a.finding), None)
    if not finding:
        raise Stop(f"리뷰 {a.review} 에 지적 {a.finding} 이(가) 없습니다", "지적 번호를 확인해 다시 부르십시오")
    limit = fix_limit(a.project, review["범위"])
    if review["차수"] > limit:
        raise Stop(f"{label(review['범위'], review['대상'])} 은 이미 {count_ko(limit)} 번 고쳤습니다 · 리뷰 뒤 고치기는 {count_ko(limit)} 번까지입니다",
                   f"더 고치지 말고 `code_review.py leftover --scope {review['범위']} --target {review['대상']}` 으로 남은 지적을 기록하십시오")
    commit = resolve(a.project, a.commit)
    if not commit or commit == review["저장"] or not is_ancestor(a.project, review["저장"], commit):
        raise Stop("고친 저장이 없거나 리뷰한 저장 시점보다 뒤의 저장이 아닙니다", "지적을 고친 새 저장을 만든 뒤 그 해시로 다시 부르십시오")
    ok, changed = git(a.project, "diff", "--name-only", review["저장"], commit)  # F19 REQ-H07-148: 아무 파일도 바꾸지 않은 저장은 고친 기록이 아니다
    if ok and not changed.strip():
        raise Stop(f"고친 저장 {commit[:10]} 은(는) 리뷰한 저장 시점({review['저장'][:10]})과 견줘 바뀐 파일이 없습니다(아무것도 고치지 않은 저장은 고친 기록으로 세지 않습니다)",
                   f"지적을 실제로 고친 파일을 저장한 뒤 그 해시로 다시 부르십시오. 지적이 틀린 것이면 고치지 말고 `code_review.py dispute {a.review} {a.finding} --why … --file … --quote …` 로 코드 근거와 함께 닫습니다")
    append(a.project, {"event": "fixed", "리뷰": a.review, "지적": a.finding, "심각도": finding.get("심각도"), "저장": commit})
    print(f"{a.review} 의 지적 {a.finding}({finding.get('심각도')}) 을(를) 고친 저장 {commit[:10]} 으로 기록했습니다.")
    return 0


def cmd_dispute(a):
    """G6d 새-중-4: 코드에 없는 줄을 인용한 지적(확인 안 됨)을 「틀린 지적」 으로 까닭과 실제 코드 줄을 대어 닫는다 — 고치지 않고 「고쳤다」 고 적는 거짓 기록을 대신한다.
    shortcut: 인용한 줄이 실제로 그 파일에 있는지까지만 본다(그 줄이 반박 까닭을 뒷받침하는지는 못 봄 · 다음 리뷰어와 끝 보고가 본다), 고칠 때 = 반박이 남용되는 일이 실측에서 나올 때."""
    review = next((r for r in read(a.project) if r.get("event") == "review" and r.get("번호") == a.review), None)
    if not review:
        raise Stop(f"리뷰 {a.review} 이(가) 없습니다", "code_review.py status 로 리뷰 번호를 확인하십시오")
    finding = next((f for f in review.get("지적", []) if f.get("번호") == a.finding), None)
    if not finding:
        raise Stop(f"리뷰 {a.review} 에 지적 {a.finding} 이(가) 없습니다", "지적 번호를 확인해 다시 부르십시오")
    if a.finding not in open_findings(a.project, review):
        raise Stop(f"지적 {a.finding} 은 열린 상 · 중 지적이 아닙니다(하 지적이거나 이미 고침 · 반박으로 닫혔습니다)", "닫을 일이 없습니다")
    if not finding.get("확인 안 됨"):
        raise Stop(f"지적 {a.finding} 은 인용한 코드까지 확인된 지적이라 틀린 지적으로 닫을 수 없습니다(맞는 지적일 수 있습니다)",
                   f"지적을 고친 저장을 만들고 `code_review.py fixed {a.review} {a.finding} --commit <고친 저장>` 으로 남기십시오")
    why = (a.why or "").strip()
    quote = (a.quote or "").strip()
    if len(squeeze(why)) < 10:
        raise Stop("틀린 지적이라고 하는 까닭이 없거나 너무 짧습니다", "--why 에 리뷰가 무엇을 잘못 봤는지 한두 문장으로 적으십시오")
    if not a.file.strip() or len(squeeze(quote)) < 3:
        raise Stop("코드 근거(--file 과 --quote)가 없습니다", "--file 에 파일, --quote 에 리뷰가 말한 것과 다른 실제 코드 줄을 적으십시오")
    body = show_file(a.project, review["저장"], a.file.strip())
    if body is None:
        raise Stop(f"파일 「{a.file}」 이(가) 리뷰한 저장 시점에 없습니다", "리뷰한 저장 시점에 있는 파일 경로를 적으십시오")
    if quote_missing(quote, body) is not None:
        raise Stop("적은 코드 줄이 그 파일에 실제로 없습니다 · 코드 근거로 받지 않습니다", "파일을 열어 실제로 있는 줄을 한 글자도 바꾸지 말고 --quote 에 적으십시오")
    append(a.project, {"event": "disputed", "리뷰": a.review, "지적": a.finding, "심각도": finding.get("심각도"), "까닭": why[:400], "파일": a.file.strip(), "인용": quote[:300], "저장": review["저장"]})
    print(f"{a.review} 의 지적 {a.finding}({finding.get('심각도')}) 을(를) 「틀린 지적」 으로 닫았습니다 · 까닭: {why[:200]}\n"
          f"끝 보고에 「리뷰 지적 {a.finding} 을(를) 틀린 지적으로 반박함(까닭: …)」 이라고 그대로 적으십시오. 다음 리뷰어에게도 이 까닭이 보입니다(맞는지 코드를 다시 읽고 판단합니다).")
    return 0


def last_review(project, scope, target):
    reviews = reviews_of(project, scope, target)
    return reviews[-1] if reviews else None


EMPTY_CELL = "(칸 비어 있음)"


def leftover_items(project, last, limit):
    """상한에 닿은 마지막 반려 리뷰에 남은 일들 → [(일 글, 안 고치면 글, 계기 글)].
    열린 상 · 중 지적이 있으면 그것들, 없으면 반려 까닭(판정 까닭 · 하 지적 · 빠진 답)을 남은 일로 센다 — 어떤 반려도 사용자께 보고하는 길(report)로 갈 수 있게(G6d 새-중-5). 칸이 비어 있어도 죽지 않는다(새-중-2)."""
    def cell(value):
        text = re.sub(r"\s+", " ", str(value if value is not None else "").replace("|", "/").replace("〔", "[").replace("〕", "]")).strip()
        return text or EMPTY_CELL
    opened = open_findings(project, last)
    items = []
    for f in last.get("지적", []):
        if f.get("번호") in opened:
            where = f"{cell(f.get('파일'))} {cell(f.get('줄'))}줄"
            items.append((cell(f.get("사례")), cell(f.get("안 고치면")), f"{last['번호']} 리뷰가 {where}에서 찾은 지적 {cell(f.get('번호'))}({cell(f.get('심각도'))})을 {count_ko(limit)} 번 고친 뒤에도 남음"))
    if items:
        return items
    for key in VERDICTS:
        verdict = last.get(key.replace(" 판정", "")) if isinstance(last.get(key.replace(" 판정", "")), dict) else {}
        if verdict.get("결과") != "통과":
            items.append((f"{key}이 반려입니다: {cell(verdict.get('까닭') or verdict.get('증거'))}", "반려 까닭이 해결됐는지 확인되지 않은 채 다음 일이 쌓임", f"{last['번호']} 리뷰의 {key} 반려 까닭이 {count_ko(limit)} 번 고친 뒤에도 남음"))
    for f in last.get("지적", []):
        if f.get("번호") not in opened and f.get("심각도") == "하":
            items.append((f"하 지적: {cell(f.get('사례'))}", cell(f.get("안 고치면")), f"{last['번호']} 리뷰의 하 지적 {cell(f.get('번호'))}이 남음"))
    for gap in last.get("빠진 답") or []:
        items.append((f"리뷰어가 답하지 않은 곳: {cell(gap)}", "그 곳은 리뷰되지 않은 채 남음", f"{last['번호']} 리뷰에서 답이 빠진 곳이 남음"))
    return items or [("리뷰가 반려로 끝났는데 까닭 칸이 비어 있음", "반려 까닭을 모른 채 다음 일이 쌓임", f"{last['번호']} 리뷰가 반려로 끝남")]


def cmd_leftover(a):
    scope, target = a.scope, norm_target(a.scope, a.target)
    last = last_review(a.project, scope, target)
    limit = fix_limit(a.project, scope)
    if not last or last.get("통과") or attempts_of(a.project, scope, target) < limit + 1:
        raise Stop(f"{label(scope, target)} 은 아직 고치기 상한({count_ko(limit)} 번)에 닿지 않았거나 반려로 끝난 리뷰가 없습니다",
                   "남은 지적을 기록하는 것은 상한까지 리뷰받은 뒤에도 반려가 남았을 때뿐입니다. 먼저 고치고 다시 리뷰받으십시오")
    today = datetime.now().strftime("%Y-%m-%d")
    lines = []
    why = f" · {a.why.strip()}" if a.why.strip() else ""
    for case, unfixed, cause in leftover_items(a.project, last, limit):
        lines.append(f"- {case} (안 고치면: {unfixed}) 〔누가: AI 판단 | 적은 쪽: AI | 확인한 범위: 없음 | 정한 날: {today} | 적은 날: {today} | 계기: {cause}{why} | 분류: 남은 지적 | 상태: 결정 전〕")
    import record_fields
    bad = [p for line in lines for p in record_fields.line_problems(line, False)]
    if bad:
        raise Stop("여섯 칸 기록 줄이 꼴에 맞지 않습니다: " + " / ".join(bad), "지적의 사례 · 파일 글을 확인해 다시 부르십시오")
    append(a.project, {"event": "leftover", "범위": scope, "대상": target, "리뷰": last["번호"], "지적": open_findings(a.project, last), "기록 줄": lines})
    print(f"남은 지적 {len(lines)}개를 여섯 칸 기록으로 남겼습니다(사용자께 보고해야 다음으로 갈 수 있습니다: code_review.py report):")
    print("\n".join(lines))
    return 0


def latest_spoken(project):
    import spoken_log
    return max((r["n"] for r in spoken_log.read(project)), default=0)


def round_of_target(project, scope, target):
    """G7e2 새-중-3: 그 범위 · 대상이 속한 회차 번호(글 · 「회차」 를 뺀 것) — 범위가 회차면 대상 자체, 작업이면 작업 장부의 그 작업 회차(없으면 빈 글)."""
    if scope == "회차":
        return rnd(target)
    row = next((r for r in ledger(project) if (r.get("작업 ID") or "").strip() == str(target).strip()), None)
    return rnd((row or {}).get("회차"))


def _moved_stage_since(project, at_text):
    """G7e2 새-중-3: 단계기록.jsonl 에 at_text 이후(같은 초 포함)의 단계 이동 줄이 있는가(시각을 못 읽으면 이동한 것으로 봐 이어 쓰지 않는다)."""
    try:
        since = datetime.fromisoformat(str(at_text)).replace(microsecond=0)
    except ValueError as _err:  # 시각 글을 못 읽으면 단계가 이동한 것으로 본다(True) · 이어 쓰지 않는 안전한 쪽이다(위 설명)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:_moved_stage_since", _err, project)
        return True
    try:
        with open(os.path.join(project, "단계기록.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    if isinstance(row, dict) and row.get("후") and datetime.fromisoformat(str(row.get("at"))).replace(microsecond=0) >= since:
                        return True
                except (ValueError, TypeError) as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄에서 단계 이동을 찾는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("code_review:_moved_stage_since", _err, project)
                    continue
    except OSError as _err:  # 단계기록 파일이 없으면 이동한 적이 없다(False) · 이어 쓴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:_moved_stage_since", _err, project)
        pass
    return False


# shortcut: 앞 보고에 답한 말씀인지를 작은 AI 판정(leave: 이 남은 지적을 그대로 두라고 답했다)으로만 가른다 — 판정을 받지 못하면(꺼짐 · 실패) 이어 쓰지 않고 새 말씀을 받는 지금 길을 따른다, 같은 회차인지는 보고 줄의 회차 칸과 보고 뒤 단계 이동이 없는지로만 보며(회차 칸이 없는 옛 줄은 이어 쓰지 않음) 지적 내용이 앞 보고와 달라졌는지는 보고 글을 그대로 건네 판정에 맡긴다
def carried_answer(project, scope, target, lines):
    """같은 범위 · 대상 · 회차의 앞 보고 뒤에 하신 말씀 가운데, 이번 남은 지적(lines)을 더 고치지 않고 그대로 두라는 답으로 판정된 가장 최근 말씀 번호(없거나 판정을 못 받으면 0)."""
    import spoken_log
    prev = [r for r in read(project) if r.get("event") == "report" and r.get("범위") == scope and r.get("대상") == target]
    if not prev:
        return 0
    mine = round_of_target(project, scope, target)
    if not mine or str(prev[-1].get("회차") or "") != mine or _moved_stage_since(project, prev[-1].get("at")):
        return 0  # 다른 회차의 보고이거나 그 뒤 단계가 옮겨졌다 — 그때의 답을 이 지적에 이어 쓰지 않는다
    base = int(prev[-1].get("말씀 기준") or 0)
    try:
        import word_match
        item = "남은 지적 보고 — " + " / ".join(str(x) for x in lines)[:300]
        later = [word_match.Claim("leave", r["n"], item) for r in spoken_log.read(project) if r["n"] > base][-5:]
        results = word_match.verify(project, later) if later else []
    except Exception as _err:  # 판정 모듈이 없거나 판정이 실패하면 이어 쓸 말씀이 없는 것(0)이다 · 남은 지적을 다시 사용자께 여쭙는 안전한 쪽이다(위 shortcut)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return 0
    ok = [r.claim.n for r in results if r.status == "ok"]
    return max(ok) if ok else 0


def cmd_report(a):
    scope, target = a.scope, norm_target(a.scope, a.target)
    rows = read(a.project)
    last = last_review(a.project, scope, target)
    mine = [r for r in rows if r.get("event") == "leftover" and r.get("범위") == scope and r.get("대상") == target and last and r.get("리뷰") == last["번호"]]
    if not mine:
        raise Stop("보고할 남은 지적 기록이 없습니다", "code_review.py leftover 로 남은 지적을 먼저 기록하십시오")
    carried = carried_answer(a.project, scope, target, mine[-1].get("기록 줄") or [])
    if carried:  # G7c REQ-H07-220 · 하-3: 같은 범위 · 대상의 앞 보고에 이미 답하셨으면 그 말씀을 이어 쓴다(같은 것을 다시 여쭙지 않는다)
        append(a.project, {"event": "report", "범위": scope, "대상": target, "회차": round_of_target(a.project, scope, target), "리뷰": last["번호"], "말씀 기준": carried, "이어쓴 말씀": carried})  # 기준 = 이어 쓴 말씀 자신: 같은 말씀이 다음 보고에서 다시 후보가 되지 않는다(닫힘 검사는 이어쓴 말씀 줄을 따로 본다)
        print(f"{label(scope, target)} 의 남은 지적은 같은 회차에서 말씀 {carried} 로 이미 답하셨으므로 다시 여쭙지 않고 그 말씀을 이어 씁니다. 사용자께는 끝 보고에 「앞서 말씀 {carried} 로 남은 지적을 그대로 두기로 하신 것을 이어 썼습니다」 라고만 알리십시오. 남은 지적:")
        print("\n".join(mine[-1]["기록 줄"]))
        return 0
    append(a.project, {"event": "report", "범위": scope, "대상": target, "회차": round_of_target(a.project, scope, target), "리뷰": last["번호"], "말씀 기준": latest_spoken(a.project)})
    print(f"사용자께 이대로 전해 주십시오 —{label(scope, target)} 의 코드 리뷰에서 지적을 {count_ko(fix_limit(a.project, scope))} 번 고친 뒤에도 아래가 남았습니다. 더 고치지 않고 다음으로 넘어가도 되는지 말씀해 주십시오:")
    print("\n".join(mine[-1]["기록 줄"]))
    print("(보고 뒤 사용자의 새 말씀이 말씀기록에 있어야 다음 단계로 넘어갑니다.)")
    return 0


def cmd_risk(a):
    if a.kind not in RISK_KINDS or not a.why.strip():
        raise Stop("위험 종류(보안 · 돈 · 데이터 · 되돌리기 어려움)와 까닭이 필요합니다", "--kind 와 --why 를 적어 다시 부르십시오")
    if not any((r.get("작업 ID") or "").strip() == a.task for r in ledger(a.project)):
        raise Stop(f"작업 {a.task} 이(가) 작업 장부에 없습니다", "작업 ID 를 확인해 다시 부르십시오")
    append(a.project, {"event": "risk", "작업": a.task, "종류": a.kind, "까닭": a.why.strip()})
    print(f"작업 {a.task} 을(를) 위험 예외 작업({a.kind})으로 적었습니다 · 끝으로 옮기려면 그 작업의 리뷰가 닫혀야 합니다.")
    return 0


def cmd_risk_clear(a):
    import spoken_log
    marked = [r for r in read(a.project) if r.get("event") == "risk" and r.get("작업") == a.task]  # 위험 표시를 한 뒤에 하신 마지막 말씀이어야 한다(회차 끝 리뷰 2 중-2 같은 갈래)
    row, why = spoken_log.fresh_last(a.project, a.record or "", after_at=marked[-1].get("at") if marked else None)
    if row is None or not os.path.exists(os.path.join(a.project, spoken_log.LOG_NAME)):
        raise Stop(f"위험 표시를 푸는 것은 사용자의 말씀이 있어야 합니다 — {why}", "사용자께 이 작업이 위험 예외가 아닌지 쉬운 말로 여쭙고, 그 뒤 가장 나중에 하신 말씀을 그대로 --record 에 적으십시오")
    append(a.project, {"event": "risk-clear", "작업": a.task, "말씀": a.record.strip()})
    print(f"작업 {a.task} 의 위험 예외 표시를 풀었습니다(사용자 말씀을 기록했습니다).")
    return 0


# ---- 관문 ----
def enforced(project):
    import work_plan
    return work_plan.flow_on(project)


def risk_reason(project, row):
    """위험 예외 작업이면 그 까닭 글(아니면 빈 글): 선언이 풀리지 않았거나 목적 · 요구 문장에 위험 낱말이 있다."""
    tid = (row.get("작업 ID") or "").strip()
    events = [r for r in read(project) if r.get("event") in ("risk", "risk-clear") and r.get("작업") == tid]
    if events and events[-1]["event"] == "risk-clear":
        return ""
    if events:
        return f"{events[-1].get('종류')}({events[-1].get('까닭')})"
    sentences = plan_sentences(project)
    text = " ".join([row.get("목적") or ""] + [sentences.get(q, "") for q in re.split(r"[,\s]+", row.get("요구") or "") if q])
    hit = next((w for w in RISK_WORDS if w in text), None)
    if hit:
        return f"목적 · 요구에 「{hit}」 이(가) 든 작업"
    code = code_risk_hit(project, tid) if tid else None  # G12b REQ-H07-149: 목적 · 요구 낱말에 안 보여도 저장한 코드를 대조한다
    return f"저장한 코드({code[1]})에 {code[0]}와 관련된 꼴 「{code[2]}」 이(가) 더해진 작업" if code else ""


# shortcut: 더해진 코드 줄의 낱말 · 호출 꼴(비밀번호 · 결제 · 파일 지우기 · 표 지우기 · 강제 되돌리기 등)만 본다 — 꼴이 없는 위험(권한 판단 · 돈이 걸린 계산 · 개인정보를 다루는 로직)은 못 가린다 · 시험 파일 · 주석 줄은 뺀다, 고칠 때 = 꼴 밖의 위험 작업이 리뷰 없이 끝난 일이 실제로 나올 때
CODE_RISK = (("보안", re.compile(r"(?i)\bpasswd\b|\bpassword\b|비밀번호|secret[_-]?key|api[_-]?key|private[_-]?key|\bbcrypt\b|\bjwt\b|os\.system\s*\(|shell\s*=\s*True|\beval\s*\(|\bexec\s*\(|\bchmod\b")),
             ("돈", re.compile(r"(?i)\bpayment\b|\brefund\b|\bstripe\b|결제|환불|송금")),
             ("데이터", re.compile(r"(?i)\bDROP\s+TABLE\b|\bDELETE\s+FROM\b|\bTRUNCATE\b|\bos\.(?:remove|unlink|rmdir)\s*\(|\bshutil\.rmtree\b|\.unlink\s*\(|\brm\s+-rf\b|\brmSync\b|\bunlinkSync\b")),
             ("되돌리기 어려움", re.compile(r"(?i)\bALTER\s+TABLE\b|\breset\s+--hard\b|\bpush\b[^\n]*--force\b|\bmigrat(?:e|ion)\b")))


def code_risk_hit(project, tid):
    """그 작업 이름으로 저장한 코드(시험 파일 밖)에 더해진 줄 가운데 위험한 꼴이 처음 보이는 것 → (종류, 파일, 꼴) 또는 None."""
    try:  # 프로젝트 안에 설치된 프레임워크 자신의 코드는 그 작업이 만든 코드가 아니다(G6h1Scene: 설치본의 os.remove 가 평범한 작업을 위험 작업으로 만들어 배포로 못 넘어감)
        own = os.path.relpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), project).replace("\\", "/").strip("/") + "/"
    except ValueError as _err:  # 프레임워크 폴더와 프로젝트가 다른 드라이브면 상대 경로가 없어 빼지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("code_review:code_risk_hit", _err, project)
        own = ""
    own = "" if own.startswith("../") or own == "./" else own
    for sha in scope_commits(project, "작업", tid):
        ok, out = git(project, "show", "--format=", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=AM", sha)
        path = ""
        for line in out.splitlines() if ok else []:
            if line.startswith("+++ "):
                shown = line[4:].split("\t")[0]
                path = shown[2:] if shown.startswith("b/") else ""
                continue
            body = line[1:].strip()
            if not path or (own and path.startswith(own)) or not line.startswith("+") or not path.lower().endswith(CODE_EXT) or TESTISH.search(path) or body.startswith(("#", "//", "*", "/*")):
                continue
            for kind, rx in CODE_RISK:
                m = rx.search(body)
                if m:
                    return kind, path, m.group(0).strip()
    return None


def accepted_row(project, scope, target):
    """사용자가 말씀으로 이 리뷰 없이 넘어가자고 정한 기록(accept) → 그 줄 또는 None. 그 뒤에 리뷰 시도가 다시 있었거나 그 저장보다 뒤의 이 범위 저장이 생기면 낡은 것이라 None."""
    mine = [(i, r) for i, r in enumerate(read(project)) if r.get("범위") == scope and r.get("대상") == target]
    acc = [(i, r) for i, r in mine if r.get("event") == "accepted"]
    if not acc:
        return None
    pos, row = acc[-1]
    if any(r.get("event") in ("review", "review-fail") for i, r in mine if i > pos):
        return None
    if any(not is_ancestor(project, c, row.get("저장") or "HEAD") for c in scope_commits(project, scope, target)):
        return None
    return row


def cmd_accept(a):
    """G6b 상-2: 리뷰가 끝내 기록되지 못한 회차(작업)를 사용자가 정한 말씀으로 넘어간다."""
    import spoken_log
    scope, target = a.scope, norm_target(a.scope, a.target)
    last = last_review(a.project, scope, target)
    if last and last.get("통과"):
        raise Stop(f"{label(scope, target)} 은 이미 리뷰가 통과로 기록돼 있어 받아들일 것이 없습니다", "다음 일을 이어 가십시오")
    if last:  # G6d 새-상-1: 기록된 리뷰가 있으면 그 지적(또는 반려 까닭)을 사용자께 쉬운 말로 보고하고 정하시게 한다 — 「기록이 안 됐으니 넘어갈까요」 로 여쭈면 거짓 설명이다
        raise Stop(f"{label(scope, target)} 은 기록된 리뷰({last['번호']})가 있어 「리뷰 없이 넘어가기」 로는 넘어갈 수 없습니다(기록된 지적이 있는데 기록이 없다고 설명하게 됩니다)",
                   exhausted_text(a.project, scope, target))
    fails = fails_of(a.project, scope, target)
    if not fails or attempts_of(a.project, scope, target) < fix_limit(a.project, scope) + 1:
        raise Stop(f"{label(scope, target)} 은 리뷰를 아직 상한까지 시도하지 않았거나 기록되지 못한 리뷰가 없어 말씀만으로 넘어갈 수 없습니다(지금 {attempts_of(a.project, scope, target)} 번 시도 · 기록되지 못한 것 {len(fails)} 번)",
                   f"`python framework/core/code_review.py run --scope {scope} --target {target}` 로 리뷰를 다시 받으십시오(반려로 기록된 리뷰가 상한까지 간 때는 leftover → report 길입니다)")
    since = max(r["at"] for r in read(a.project) if r.get("event") in ("review", "review-fail") and r.get("범위") == scope and r.get("대상") == target)
    said, why = spoken_log.fresh_last(a.project, a.record or "", after_at=since)
    if said is None:
        raise Stop(f"사용자 말씀으로 받을 수 없습니다 — {why}", way_out_text(a.project, scope, target))
    try:
        import word_match
        item = f"{label(scope, target)} 다른 AI 코드 리뷰가 기록되지 않았는데 리뷰 없이 다음으로 넘어가도 되는지"
        result = word_match.verify(a.project, [word_match.Claim("skip", said["n"], item)])[0]
    except Exception as _err:  # 대조가 망가져도 지금의 번호 검사 결과를 따른다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        result = None
    if result is not None and result.status == "no":
        raise Stop(result.message, word_match.HOW["skip"])
    if result is not None and result.status == "unknown":  # G10c TG10-07 REQ-H07-260: 판정을 못 받으면 조용히 지나가지 않고 이 항목을 짚어 사용자께 한 번 여쭙게 한다(넘어가기 말씀은 허락과 관련된 판정)
        held = word_match.ask_once(a.project, f"skip:{scope}:{target}", [result])  # G12e REQ-H08-35: 알림만이 아니라 판정을 켜 두고도 못 받았으면 막고 한 번 여쭙는다(꺼진 설치는 알림만)
        if held:
            raise Stop(held, "사용자께 이 항목을 리뷰 없이 넘어가도 되는지 짚어 여쭙고, 답하신 말씀을 받은 뒤 다시 부르십시오")
        print(word_match.notice_if_unknown(result))
    head = resolve(a.project, "HEAD") or ""
    append(a.project, {"event": "accepted", "범위": scope, "대상": target, "저장": head, "말씀": a.record.strip(), "말씀 번호": said["n"], "시도": attempts_of(a.project, scope, target)})
    print(f"{label(scope, target)} 을(를) 다른 AI 의 리뷰 통과 기록 없이 넘어가기로 한 사용자 말씀(말씀 {said['n']})으로 기록했습니다. 이 일은 끝 보고에 「리뷰가 기록되지 않은 채 사용자 말씀으로 넘어감」 이라고 그대로 적으십시오.")
    return 0


def closed(project, scope, target):
    """→ (닫혔는가, 이유 글, 하실 일 글). 닫힘 = 마지막 리뷰가 통과이고 그 작업(회차)의 저장 전체를 본 것이거나, 상한까지 고친 뒤 남은 지적을 기록해 사용자께 보고하고 사용자의 새 말씀이 있는 것."""
    last = last_review(project, scope, target)
    name = label(scope, target)
    run = f"python framework/core/code_review.py run --scope {scope} --target {target}"
    if accepted_row(project, scope, target) and not (last and last.get("통과")):
        return True, "", ""  # G6b 상-2: 리뷰가 끝내 기록되지 못해 사용자가 넘어가자고 정한 회차(통과 리뷰가 아니라 말씀으로 닫힘 · accept 가 사용자 말씀을 기록)
    exhausted = bool(fails_of(project, scope, target)) and attempts_of(project, scope, target) >= fix_limit(project, scope) + 1 and not (last and last.get("통과"))
    if last is None:
        if exhausted:  # 2026-11-29 관점 3-7: 리뷰가 끝내 기록되지 못했으면 사용자께 넘어가도 되는지 묻지 않고 「하지 못한 것」 으로 알리고 넘어간다
            return True, "", ""
        return False, f"{name} 의 다른 AI 코드 리뷰 기록이 없습니다", f"`{run}` 으로 만든 AI 가 아닌 새 세션에게 리뷰받으십시오(통과 기록이 있어야 넘어갑니다)"
    if last.get("통과"):
        later = [c for c in scope_commits(project, scope, target) if not is_ancestor(project, c, last["저장"])]
        if later:
            return False, f"{name} 의 마지막 리뷰({last['저장'][:10]}) 뒤에 이 {scope}의 저장 {later[0][:10]} 이(가) 더 있어 변경 전체를 본 리뷰가 아닙니다", f"`{run}` 으로 지금 저장 시점을 다시 리뷰받으십시오"
        for earlier in reviews_of(project, scope, target)[:-1]:  # F19 REQ-H07-148: 앞 반려 리뷰의 상 · 중 지적마다 고친(또는 틀린 지적으로 반박한) 기록이 있어야 닫힌다
            left = [] if earlier.get("통과") else open_findings(project, earlier)
            if left:
                return False, f"{name} 의 앞 반려 리뷰({earlier['번호']})의 상 · 중 지적 {' · '.join(left)} 에 고친 기록이 없어 닫지 않습니다", f"`code_review.py fixed {earlier['번호']} {left[0]} --commit <고친 저장>` 으로 남기거나(틀린 지적이면 dispute) 다시 리뷰받으십시오"
        loose = [c for c in unlabeled_commits(project, scope, target) if not is_ancestor(project, c, last["저장"])]  # F19 REQ-H07-147: 작업 번호 없이 한 저장도 그 회차의 변경이다
        if loose:
            return False, f"{name} 의 마지막 리뷰({last['저장'][:10]}) 뒤에 작업 번호 없이 한 저장 {loose[0][:10]} 이(가) 이 회차 안에 더 있어 변경 전체를 본 리뷰가 아닙니다", f"`{run}` 으로 지금 저장 시점을 다시 리뷰받으십시오(저장 메시지는 앞으로 `<작업 번호> <요구 번호> — <한 줄>` 로 씁니다)"
        return True, "", ""
    limit = fix_limit(project, scope)
    if attempts_of(project, scope, target) < limit + 1:  # 기록되지 못한 시도도 센다(G6d 새-상-1): 기록된 리뷰가 있으면 상한 뒤에는 기록 실패 설명이 아니라 남은 지적 보고 길이다
        left = open_findings(project, last)
        return False, f"{name} 의 마지막 리뷰({last['번호']})가 반려입니다", (f"상 · 중 지적 {' · '.join(left)} 을(를) 고쳐 fixed 로 남기고 다시 리뷰받으십시오" if left else "반려 까닭을 고치고 다시 리뷰받으십시오")
    rows = read(project)
    pos = max(i for i, r in enumerate(rows) if r.get("event") == "review" and r.get("번호") == last["번호"])
    after = rows[pos + 1:]
    leftover = next((r for r in after if r.get("event") == "leftover" and r.get("범위") == scope and r.get("대상") == target), None)
    if not leftover:
        return False, f"{name} 은 리뷰를 {attempts_of(project, scope, target)} 번 받아 고치기 상한({count_ko(limit)} 번)에 닿았는데 마지막 기록된 리뷰({last['번호']})가 반려로 남았고 남은 지적 기록이 없습니다", f"`code_review.py leftover --scope {scope} --target {target}` 으로 남은 지적(또는 반려 까닭)을 여섯 칸 기록으로 남긴 뒤 `report` 로 사용자께 쉬운 말로 보고하십시오"
    report = next((r for r in after if r.get("event") == "report" and r.get("범위") == scope and r.get("대상") == target), None)
    if not report:
        return False, f"{name} 의 남은 지적을 사용자께 보고한 기록이 없습니다", f"`code_review.py report --scope {scope} --target {target}` 으로 보고 글을 내서 사용자께 전하십시오"
    # 2026-11-29 공개 재검증 관점 1-6 · 3-7: 남은 지적을 보고했으면 닫힌다 — 남은 지적의 무게를 사용자께 판단하게 하지 않고, 보고 글이 「하지 못한 것」 에 남는다
    return True, "", ""


def trial_ready_problem(project, scope, targets):
    """사용자께 써 보시게 하기 전에 그 범위의 코드 리뷰가 닫혔는가 → (이유, 하실 일) 또는 None.
    리뷰 지적을 고치면 코드가 바뀌어 써 보신 결과가 재확인 대상으로 풀린다(2026-12-08 방안 찾기 W-07: 써 보신 11:30 뒤 리뷰 11:40 ~ 12:19 · 다시 써 보셔야 했음)."""
    if not enforced(project):
        return None
    for target in targets:
        ok, reason, how = closed(project, scope, target)
        if not ok:
            return (f"사용자께 써 보시게 하기 전에 코드 리뷰를 먼저 닫습니다 — 리뷰 지적을 고치면 코드가 바뀌어 써 보신 결과를 다시 받아야 합니다: {reason}", how)
    return None


def task_end_problem(project, row):
    """위험 예외 작업을 끝으로 옮기려 할 때의 막는 글 (이유, 하실 일) 또는 None."""
    if not enforced(project):
        return None
    why = risk_reason(project, row)
    if not why:
        return None
    ok, reason, how = closed(project, "작업", (row.get("작업 ID") or "").strip())
    return None if ok else (f"작업 {row.get('작업 ID')} 은 위험 예외 작업({why})이라 그 작업의 리뷰가 닫혀야 끝으로 옮깁니다: {reason}", how)


def round_start_problem(project, rows, row):
    """다음 회차 작업을 시작하려 할 때, 앞 회차 가운데 작업이 모두 끝났는데 끝 리뷰가 닫히지 않은 회차가 있으면 (이유, 하실 일)."""
    if not enforced(project):
        return None
    mine = rnd(row.get("회차"))
    if not mine.isdigit():
        return None
    for r in sorted({rnd(x.get("회차")) for x in rows if rnd(x.get("회차")).isdigit() and int(rnd(x.get("회차"))) < int(mine)}, key=int):
        tasks = [x for x in rows if rnd(x.get("회차")) == r]
        if tasks and all((x.get("진행 상태") or "").strip() == "끝" for x in tasks):
            ok, reason, how = closed(project, "회차", r)
            if not ok:
                return (f"앞 회차({r}회차)의 끝 리뷰가 닫히지 않아 {mine}회차 작업을 시작하지 않습니다: {reason}", how)
        elif tasks:  # G13b REQ-H08-77: 앞 회차 작업이 아직 남아 있으면 그 회차의 끝 리뷰를 받을 수 없어 통과 기록도 있을 수 없다 → 다음 회차로 넘어가지 못한다
            left = [(x.get("작업 ID") or "").strip() for x in tasks if (x.get("진행 상태") or "").strip() != "끝"]
            return (f"앞 회차({r}회차)에 아직 끝나지 않은 작업({' · '.join(left)})이 있어 끝 리뷰를 받지 못했고 {mine}회차 작업을 시작하지 않습니다",
                    f"먼저 {' · '.join(left)} 을(를) 끝낸 뒤 `python framework/core/code_review.py run --scope 회차 --target {r}` 으로 {r}회차 끝 리뷰(만든 AI 가 아닌 다른 AI 의 리뷰)를 받아 통과 기록을 남기십시오")
    return None


def cmd_status(a):
    rows = read(a.project)
    reviews = [r for r in rows if r.get("event") == "review"]
    if not reviews:
        print("코드 리뷰 기록이 없습니다.")
        return 0
    for r in reviews:
        low = [f["번호"] for f in r.get("지적", []) if f.get("심각도") == "하"]
        print(f"{r['번호']} {label(r['범위'], r['대상'])} {r['차수']}차 {'통과' if r['통과'] else '반려'} · 저장 {r['저장'][:10]} · 지적 {len(r.get('지적', []))}개 (하 지적 기록: {' · '.join(low) or '없음'}) · 열린 상·중: {' · '.join(open_findings(a.project, r)) or '없음'} · 틀린 지적으로 닫음: {' · '.join(str(d.get('지적')) for d in disputed_of(a.project, r)) or '없음'}")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="code_review.py")
    sub = p.add_subparsers(dest="cmd")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

    def scoped(name):
        sp = sub.add_parser(name, parents=[common])
        sp.add_argument("--scope", required=True, choices=("작업", "회차"))
        sp.add_argument("--target", required=True)
        return sp
    sp = scoped("prepare")
    sp.add_argument("--commit", default=None)
    sp.add_argument("--json", action="store_true")
    sp = scoped("run")
    sp.add_argument("--commit", default=None)
    sp = scoped("record")
    sp.add_argument("--commit", default=None)
    sp.add_argument("--file", required=True)
    sp.add_argument("--reviewer", default="")
    sp.add_argument("--maker", default="")  # 받지 않는다(무시) — 옛 호출이 깨지지 않게 남겨 둠, 만든 쪽은 세션표지에서만 읽는다
    sp.add_argument("--record", default="")
    sp = scoped("accept")
    sp.add_argument("--record", default="")
    sp = scoped("leftover")
    sp.add_argument("--why", default="")
    scoped("report")
    sp = sub.add_parser("fixed", parents=[common])
    sp.add_argument("review")
    sp.add_argument("finding")
    sp.add_argument("--commit", required=True)
    sp = sub.add_parser("dispute", parents=[common])
    sp.add_argument("review")
    sp.add_argument("finding")
    sp.add_argument("--why", default="")
    sp.add_argument("--file", default="")
    sp.add_argument("--quote", default="")
    sp = sub.add_parser("risk", parents=[common])
    sp.add_argument("task")
    sp.add_argument("--kind", default="")
    sp.add_argument("--why", default="")
    sp = sub.add_parser("risk-clear", parents=[common])
    sp.add_argument("task")
    sp.add_argument("--record", default="")
    sub.add_parser("status", parents=[common])
    a = p.parse_args(argv)
    if a.cmd is None:
        sys.stderr.write(__doc__ + "\n")
        return 2
    funcs = {"prepare": cmd_prepare, "run": cmd_run, "record": cmd_record, "fixed": cmd_fixed, "dispute": cmd_dispute, "accept": cmd_accept, "leftover": cmd_leftover, "report": cmd_report, "risk": cmd_risk, "risk-clear": cmd_risk_clear, "status": cmd_status}
    try:
        return funcs[a.cmd](a)
    except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        print(f"{e.why}\n하실 일(AI): {e.how}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
