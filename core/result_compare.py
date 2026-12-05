"""저장할 때와 단계를 넘어갈 때의 결과 대조(G12b) — AI 가 해당 도구를 부르지 않아도 파일과 기록을 읽어 같은 검사를 돌린다.

두 곳에서 부른다(어긋나면 AI 의 일을 거절할 뿐 사용자께 한 번 더 여쭙게 하지 않는다):
- save_problems(project, first_line) — core/repo_guard.py 의 git commit 길목. → [(무슨 일, 까닭, AI 가 할 일)]
- stage_problems(project) — core/stage.py 의 result_problems(단계를 옮길 때). → [쉬운 말 글]
다섯 요구(각각 원래의 검사는 그대로 두고, 도구를 안 부른 길을 이 대조가 메운다):
- REQ-H02-12 늘림 — 사용자가 채택하지 않은 늘림에 딸린 작업은 저장 · 단계 이동 때도 진행되어 있지 않다(expansion_*).
- REQ-H07-50 버그 고치기 — 신고만 받고 열지 않은 채 코드를 저장하지 못하고, 닫은 버그의 재현 시험은 저장에 남아 있다(bug_*).
- REQ-H01-06 · REQ-H01-18 변경 · 기술 — 코드 저장은 장부의 작업 · 요구와 이어져 있고, 새 의존 라이브러리는 승인한 설계에 있다(link_* · tech_*).
- REQ-H07-149 위험 — 코드에 보안 · 돈 · 데이터 · 되돌리기 어려운 일이 보이는 작업은 그 작업의 리뷰가 닫혀 있다(risk_*).
시험 = adapters/claude-code/test_final_g12b.py.
"""
import os
import re
from datetime import datetime

import ledger_io
import expansion

LEDGER = "작업장부.csv"
STARTED = ("진행 중", "끝")


def _rows(project):
    path = os.path.join(project, LEDGER)
    if not os.path.isfile(path):
        return []
    try:
        return ledger_io.read_rows(path)
    except (OSError, UnicodeError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("result_compare:_rows", _err, project)
        return []  # 표를 못 읽으면 빈 목록이다 · 파일이 없는 경우는 위에서 이미 빈 목록으로 돌아갔다


def _task_of(first_line):
    words = (first_line or "").split()
    return words[0] if words else ""


# ── REQ-H02-12 ─────────────────────────────────────────────────────────────────────────

def expansion_started(project):
    """사용자가 채택하지 않은 늘림(대기 · 거절)에 딸린 작업 가운데 장부에서 이미 진행 중 · 끝인 것 → [(작업 번호, 늘림 번호, 항목, 상태)]."""
    started = {(r.get("작업 ID") or "").strip(): (r.get("진행 상태") or "").strip() for r in _rows(project)}
    out = []
    for e in expansion.read(project):
        if e.get("상태") == "채택":
            continue
        for tid in e.get("작업") or []:
            if started.get(tid) in STARTED:
                out.append((tid, e["번호"], e.get("항목", ""), e.get("상태", "대기")))
    return out


def expansion_save(project, first_line):
    tid = _task_of(first_line)
    held = expansion.blocked_reason(project, tid) if tid else ""
    if not held:
        return []
    return [(held + " — 그 작업의 저장은 늘어난 것을 사용자가 정하기 전에 올리는 일입니다.",
             "사용자가 정하지 않은 늘어난 일이 저장되면 사용자가 아는 것보다 큰 프로그램이 기록에 남기 때문입니다.",
             "사용자께 늘리는 이유와 단계 표를 쉬운 말로 보이고 정하시게 합니다. 정하시면 받은 말씀을 `python framework/core/expansion.py decide <번호> --accept|--reject --record \"<말씀>\"` 로 남긴 뒤 다시 저장합니다"
             "(expansion.py status 로 봅니다). 거절하셨으면 그 작업의 변경은 저장하지 않습니다.")]


def expansion_stage(project):
    return [f"작업 {tid} 이(가) 이미 「{state_of(project, tid)}」 인데, 그 작업은 늘어난 것({n}번 「{item}」)에 딸려 있고 사용자가 아직 채택하지 않았습니다"
            f"({st}) — 사용자께 이유와 단계 표를 보이고 정하시게 한 뒤 expansion.py decide 로 남기거나, 정하시기 전이면 progress.py task {tid} 할 일 로 되돌립니다"
            for tid, n, item, st in expansion_started(project)]


def state_of(project, tid):
    return next(((r.get("진행 상태") or "").strip() for r in _rows(project) if (r.get("작업 ID") or "").strip() == tid), "")


# ── REQ-H07-50 ─────────────────────────────────────────────────────────────────────────

def staged_files(project):
    """올려 둔(git add 한) 파일 이름들(git 이 실패하면 None)."""
    from secret_guard import _git
    ok, names = _git(project, "diff", "--cached", "--name-only", "-z")
    return [n for n in names.split("\0") if n] if ok else None


def _head_time(project):
    from secret_guard import _git
    ok, out = _git(project, "log", "-1", "--format=%ct")
    try:
        return float(out.strip()) if ok else 0.0
    except ValueError as _err:  # 숫자를 못 읽으면 0 으로 보아 비교에서 진 쪽으로 센다
        import error_log  # 잘못 적힌 설정이나 깨진 값은 기본값으로 넘어가되 오류기록에 남긴다(REQ-H07-71)
        error_log.note_broken("result_compare:_head_time", _err, project)
        return 0.0


def bug_save(project, first_line):
    """(a) 사용자가 알린 오류(신고)를 버그로 열지 않은 채 코드 변경을 올렸다 (b) 마지막 저장 뒤에 닫은 버그의 재현 시험 파일이 이 저장에 없다."""
    import bug_fix
    from repo_guard import CODE_SUFFIXES, _is_test_file
    staged = staged_files(project)
    if not staged:
        return []
    out = []
    pending = bug_fix.report_pending(project) if bug_fix.current(project) is None else None
    code = [n for n in staged if n.lower().endswith(CODE_SUFFIXES) and not _is_test_file(n, project)]
    if pending and code:
        said = (pending.get("말씀") or "").strip()
        out.append((f"사용자가 알려 주신 오류(「{said}」)를 버그 고치기 절차로 열지 않은 채 코드 변경({' · '.join(code[:3])})을 저장하려 합니다.",
                    "오류를 알린 말씀을 받고 재현 시험 없이 코드만 고치면, 증상 하나만 가리고 같은 원인이 남으며 고친 뒤에 통과하는 시험도 남지 않기 때문입니다.",
                    "`python framework/core/bug_fix.py start <번호> --what <한 줄>` 로 버그를 열고 repro(고치기 전에 실패하는 시험) → cause → sites 를 남긴 뒤 고치고 close 로 닫은 다음 재현 시험 파일과 함께 저장합니다. "
                    "버그가 아니라 기능을 바꿔 달라는 말씀이었다면 start 로 연 뒤 `drop <번호> --why <까닭>` 으로 버림 요청을 남겨 사용자께 여쭙습니다."))
    since, tests, closed = _head_time(project), {}, []
    for r in bug_fix.read(project):
        if r.get("event") == "repro" and not r.get("사용자만") and r.get("시험"):
            tests[r.get("버그")] = r["시험"]
        elif r.get("event") == "close":
            at = bug_fix._dt(r.get("at"))
            if at is not None and at.timestamp() > since and r.get("버그") in tests:
                closed.append(tests[r["버그"]])
    missing = [t for t in dict.fromkeys(closed) if t.replace("\\", "/") not in staged and not _tracked(project, t)]
    if missing:
        out.append((f"마지막 저장 뒤에 닫은 버그의 재현 시험 {' · '.join(missing[:3])} 이(가) 저장에 올라 있지 않습니다.",
                    "고치기 전에는 실패하고 고친 뒤에는 통과하는 시험이 기록에 남아야 같은 버그가 다시 생겼을 때 기계가 잡기 때문입니다.",
                    "`git add " + " ".join(missing[:3]) + "` 로 재현 시험 파일을 올리고 시험 통과 기록을 다시 남긴 뒤 저장합니다."))
    return out


def _tracked(project, path):
    from secret_guard import _git
    ok, out = _git(project, "ls-files", "--", path)
    return bool(ok and out.strip())


# ── REQ-H01-06 ─────────────────────────────────────────────────────────────────────────

def _code_staged(project):
    """올려 둔 파일 가운데 시험이 아닌 코드 파일(없으면 빈 목록)."""
    from repo_guard import CODE_SUFFIXES, _is_test_file
    return [n for n in staged_files(project) or [] if n.lower().endswith(CODE_SUFFIXES) and not _is_test_file(n, project)]


# shortcut: 연결은 저장 메시지의 작업 번호 · 요구 번호가 장부의 그 작업 줄과 이어지는지만 본다(번호만 맞추고 다른 일을 한 변경과 장부 · 계획 자체가 틀린 경우는 못 가린다 — 그것은 다른 AI 의 리뷰 · 사용자 판단 몫), 고칠 때 = 번호만 맞춘 변경이 실제로 나올 때
def link_save(project, first_line):
    """코드 파일을 올린 저장은 작업 장부의 작업 번호와 그 작업의 요구에 이어져 있어야 한다(장부가 없거나 「작업 ID」 · 「요구」 칸이 없으면 보지 않는다 · 코드가 아닌 글 파일만 올린 저장도 보지 않는다)."""
    import req_trace
    rows = [r for r in _rows(project) if "작업 ID" in r]
    words = (first_line or "").split("—", 1)[0].split()
    if not rows or len(words) < 2 or not _code_staged(project):
        return []
    tid = words[0]
    row = next((r for r in rows if (r.get("작업 ID") or "").strip() == tid), None)
    advice = "작업 번호와 요구 번호는 작업장부.csv 의 그 작업 줄(요구 칸)과 같게 적습니다. 계획에 없는 새 일이면 사용자께 쉬운 말로 여쭙고 정하신 뒤 계획(작업 장부)에 먼저 올려 승인받은 다음 저장합니다."
    if row is None:
        return [(f"작업 {tid} 은(는) 작업장부.csv 에 없는데 코드 변경을 저장하려 합니다.",
                 "승인한 계획에 없는 일을 사용자가 정하기 전에 코드에 적용하면 사용자가 아는 것과 다른 프로그램이 만들어지기 때문입니다.", advice)]
    mine = [q for q in re.split(r"[,\s·]+", row.get("요구") or "") if q]
    known = set(req_trace.known_ids(project))
    if not mine or any(req_trace.has_id_in_commit(" ".join(words[1:]), q) for q in mine):
        return []
    if not any(w in known for w in words[1:]):
        return []  # 계획에 아예 없는 요구 번호는 4회차 F4a(REQ-H07-118)가 정한 대로 막지 않고 알리기만 한다(repo_guard 의 unknown_requirement_note) — 여기서는 계획에 있는 다른 요구의 번호를 단 저장만 막는다
    return [(f"저장 메시지의 요구({' '.join(words[1:])})가 작업 {tid} 의 요구({' · '.join(mine[:4])}{' …' if len(mine) > 4 else ''})와 이어지지 않는데 코드 변경을 저장하려 합니다.",
             "승인한 계획의 작업이 맡은 요구 밖의 변경은 사용자가 정하기 전에 코드에 적용되는 변경이기 때문입니다.", advice)]


# ── REQ-H01-18 ─────────────────────────────────────────────────────────────────────────

NOT_DEPENDENCY = {"version", "name", "python", "requires-python", "description", "main", "license", "edition", "authors", "readme", "type", "module"}
VERSION_VALUE = r"""(?:[\^~<>=*]*\s*\d|latest|\*|git\+|github:|file:|npm:)"""
RE_REQ_TXT = re.compile(r"^\+\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
RE_JSON_DEP = re.compile(r'^\+\s*"(@?[\w./-]+)"\s*:\s*"' + VERSION_VALUE)
RE_TOML_STR = re.compile(r'^\+\s*"([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*(?:[<>=!~;]|")')
RE_TOML_KEY = re.compile(r'^\+\s*([A-Za-z0-9][\w.-]*)\s*=\s*(?:"' + VERSION_VALUE + r'|\{)')
RE_GO_MOD = re.compile(r"^\+\s*(?:require\s+)?([\w.-]+\.[\w.-]+/[\w./-]+)\s+v\d")


def _added(project, path):
    from secret_guard import _git
    ok, diff = _git(project, "diff", "--cached", "-U0", "--no-color", "--", path)
    return [x for x in diff.splitlines() if x.startswith("+") and not x.startswith("+++")] if ok else []


# shortcut: 의존 목록 파일(requirements*.txt · package.json · pyproject.toml · Cargo.toml · go.mod)에 새로 더한 줄의 이름만 본다 — 코드의 import · 프레임워크를 바꾸는 고침 · 목록 밖에서 정하는 기술(서버 · 저장 방식)은 못 가린다, 고칠 때 = 목록에 안 보이는 기술 바꿈이 실제로 나올 때
def added_dependencies(project):
    """올려 둔 의존 목록 파일에 새로 더한 줄의 라이브러리 이름 → [이름](순서 유지 · 중복 없음)."""
    return list(dict.fromkeys(name for _, name in added_dependency_files(project)))


def added_dependency_files(project):
    """올려 둔 의존 목록 파일에 새로 더한 줄 → [(파일 이름, 라이브러리 이름)](G12c: 어느 목록 파일인지가 등록부를 가린다)."""
    names = []
    for path in staged_files(project) or []:
        base = os.path.basename(path).lower()
        if re.fullmatch(r"requirements[\w.-]*\.txt", base):
            rules = (RE_REQ_TXT,)
        elif base == "package.json":
            rules = (RE_JSON_DEP,)
        elif base in ("pyproject.toml", "cargo.toml"):
            rules = (RE_TOML_STR, RE_TOML_KEY)
        elif base == "go.mod":
            rules = (RE_GO_MOD,)
        else:
            continue
        for line in _added(project, path):
            if base.startswith("requirements") and line[1:].strip().startswith(("#", "-")):
                continue
            for rule in rules:
                m = rule.match(line)
                if m and m.group(1).lower() not in NOT_DEPENDENCY:
                    names.append((base, m.group(1)))
                    break
    return names


PY_IMPORT = re.compile(r"^\+\s*(?:import\s+([A-Za-z_]\w*)|from\s+([A-Za-z_]\w*)[\w.]*\s+import\b)")
JS_IMPORT = re.compile(r"""^\+.*?(?:\bfrom\s+|\brequire\(\s*|^\+\s*import\s+)['"]([^'"]+)['"]""")
JS_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")
NODE_BUILTINS = {"fs", "path", "http", "https", "os", "url", "util", "crypto", "events", "stream", "child_process", "assert", "buffer", "zlib", "readline",
                 "net", "tls", "dns", "querystring", "timers", "vm", "worker_threads", "cluster", "process", "module", "string_decoder", "perf_hooks"}


# K17 REQ-H01-18: 표준 라이브러리여도 저장 방식 · 메일 · 서버를 바꾸는 기술을 고르는 것(데이터베이스 · 메일 · 파일 전송 · 소켓 서버)이면 바깥 라이브러리처럼 승인한 설계 계획 · 기술 결정에 이름이 있어야 한다.
# shortcut: 이 목록의 모듈 이름만 본다 — 목록 밖 표준 라이브러리(urllib · http 처럼 흔히 쓰는 것)로 하는 기술 바꿈은 못 본다, 고칠 때 = 그런 길로 승인 없는 기술이 들어왔을 때 그 이름을 더한다
STDLIB_TECH = {"sqlite3", "dbm", "shelve", "smtplib", "imaplib", "poplib", "ftplib", "socketserver", "xmlrpc", "telnetlib"}


# shortcut: 코드의 import 줄(파이썬 import · from, 자바스크립트 import · require)에서 새로 더한 바깥 라이브러리 이름만 본다 — 표준 라이브러리 · 프로젝트 안 파일 이름 · 상대 경로는 뺀다. 줄 하나에 감춘 import · 동적 import · 프레임워크를 같은 라이브러리의 다른 이름으로 바꾸는 고침은 못 본다, 고칠 때 = 그런 길로 승인 없는 기술이 들어왔을 때
def added_imports(project):
    """올려 둔 코드 파일에 새로 더한 import 가운데 바깥 라이브러리 이름 → [이름](순서 유지 · 중복 없음)."""
    import sys
    from secret_guard import _git
    ok, listed = _git(project, "ls-files", "-z")
    local = set()
    for p in (listed.split("\0") if ok else []):
        local.update(x.rsplit(".", 1)[0] for x in p.replace("\\", "/").split("/") if x)
    names = []
    for path in staged_files(project) or []:
        low = path.lower()
        if low.endswith(".py"):
            for line in _added(project, path):
                m = PY_IMPORT.match(line)
                name = (m.group(1) or m.group(2)) if m else None
                if name and (name in STDLIB_TECH or (name not in sys.stdlib_module_names and name not in local and name != "__future__")):
                    names.append(name)
        elif low.endswith(JS_SUFFIXES):
            for line in _added(project, path):
                m = JS_IMPORT.match(line)
                spec = m.group(1) if m else ""
                if not spec or spec.startswith((".", "/", "node:", "~", "@/", "#")):
                    continue
                name = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0]
                if name not in NODE_BUILTINS and name not in local:
                    names.append(name)
    return list(dict.fromkeys(names))


def approved_tech_text(project):
    """승인 · 결정한 기술이 적힌 글: 설계 계획 + 기술 결정 기록에서 AI 가 정했거나 사용자가 승인한 것(승인 전 「여쭙기 전」 은 뺀다) → 글 또는 None(설계 계획도 기술 결정도 없으면 비교할 승인본이 없다)."""
    import tech_decision
    parts, found = [], False
    try:  # 기술 결정 목록(기술결정목록.md)은 승인 전 줄도 담은 파생 파일이라 읽지 않고 그 원본(기록)만 본다
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8-sig", errors="replace") as f:
            parts.append(f.read())
        found = True
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("result_compare:approved_tech_text", _err, project)
        pass  # 설계계획.md 가 없으면 found 가 거짓으로 남고 아래 기술 결정 기록만으로 대조한다
    entries = [e for e in tech_decision.log_entries(project) if e.get("상태") in ("정함", tech_decision.APPROVED)]
    parts += [" ".join(str(e.get(k, "")) for k in ("이름", "값")) for e in entries]
    return "\n".join(parts).lower().replace("_", "-") if (found or entries) else None


def tech_save(project, first_line):
    """새로 들이는 의존 라이브러리는 승인한 설계 계획 · 기술 결정(AI 가 정함 · 사용자 승인)에 이름이 있어야 한다."""
    names = list(dict.fromkeys(added_dependencies(project) + added_imports(project)))  # G13a REQ-H01-18: 의존 목록뿐 아니라 코드의 import 로 들인 라이브러리도 본다
    if not names:
        return []
    text = approved_tech_text(project)
    if text is None:
        return []
    import tech_decision
    design = tech_decision.design_text(project)
    approved = tech_decision.user_approved_names(project)
    refused = [n for n in names if tech_decision.refused_in_design(design, n) and not any(n.lower() in t for t in approved)]  # K17: 설계 계획에서 쓰지 않기로 한 것은 이름이 글에 있어도 승인된 것이 아니다 · AI 가 정함으로도 풀리지 않는다
    if refused:
        shown = " · ".join(f"「{n}」" for n in refused[:5])
        return [(f"설계 계획에서 사용자께서 쓰지 않기로 하신 기술을 들이려 합니다: {shown}.",
                 "사용자께서 거절하신 기술이 승인 없이 들어오면 사용자가 정한 것과 다른 프로그램이 되기 때문입니다(설계 계획에 이름이 있어도 「쓰지 않는다」 로 적힌 것입니다).",
                 "그 기술이 꼭 필요하면 `python framework/core/spec_pipeline.py tech-decide --name <결정 이름> --area <영역> --why <까닭> --value <기술 이름> --change <바뀌는 점> --intent <사람용 명세의 의도가 지켜지는 까닭>` 으로 남기고, "
                 "그 둘을 사용자께 쉬운 말로 보인 뒤 받은 말씀을 tech-approve 로 남긴 다음 저장합니다. 필요 없었다면 의존 목록 · import 에서 빼고 `git add` 로 다시 올립니다.")]
    unknown = [n for n in names if n.lower().replace("_", "-") not in text and (len(n.rstrip("0123456789")) < 4 or n.lower().rstrip("0123456789") not in text)]  # sqlite3 는 설계 계획에 sqlite 로 적혀 있어도 이름이 있는 것으로 본다
    if not unknown:
        return []
    shown =" · ".join(f"「{n}」" for n in unknown[:5]) + (f" 외 {len(unknown) - 5}개" if len(unknown) > 5 else "")
    return [(f"승인한 설계 계획 · 기술 결정에 없는 라이브러리를 의존 목록에 들이려 합니다: {shown}.",
             "기술이 사용자가 승인한 것과 다르게 바뀌면 비용 · 운영 · 개인정보에 영향이 가는데도 사용자가 모르는 채 굳기 때문입니다.",
             "`python framework/core/spec_pipeline.py tech-decide --name <결정 이름> --area <없음|사용자 경험 · 비용 · 데이터와 개인정보 · 운영 · 되돌리기 어려움> --why <까닭> --value <라이브러리 이름>` 으로 남깁니다. "
             "영향 영역이 없으면 AI 가 정하고 「제가 정한 것:」 줄로 보고하면 이 저장이 풀리고, 영역이 있으면 사용자께 쉬운 말로 여쭙고 받은 말씀을 tech-approve 로 남긴 뒤 저장합니다. "
             "그 라이브러리가 필요 없었다면 의존 목록에서 빼고 `git add` 로 다시 올립니다.")]


# ── REQ-H07-149 ────────────────────────────────────────────────────────────────────────

def risk_stage(project):
    """끝으로 옮긴 작업 가운데 위험 예외(선언 · 목적 · 요구 낱말 · 저장한 코드에 보이는 위험한 꼴)인데 그 작업의 다른 AI 리뷰가 닫히지 않은 것 → [쉬운 말 글](작업 흐름을 켠 프로젝트만 · 작업을 끝으로 옮길 때의 같은 검사를 끝낸 뒤 저장된 코드까지 다시 본다)."""
    import code_review
    if not code_review.enforced(project):
        return []
    out = []
    for r in _rows(project):
        tid = (r.get("작업 ID") or "").strip()
        if not tid or (r.get("진행 상태") or "").strip() != "끝":
            continue
        why = code_review.risk_reason(project, r)
        if not why:
            continue
        ok, reason, how = code_review.closed(project, "작업", tid)
        if not ok:
            out.append(f"작업 {tid} 은 위험 예외 작업({why})인데 끝으로 옮긴 뒤에도 그 작업의 리뷰가 닫히지 않았습니다: {reason} — {how}")
    return out


# ── G12c: 파일 도구가 아닌 길(명령 창 · 스크립트 · 도구 밖 쓰기)로 바뀐 결과 ───────────────────────────

def worktree_files(project, untracked=True):
    """저장하지 않은 변경 파일 이름들: 올려 둔 것 + 안 올린 고침 · 지움 + 새 파일(untracked=False 면 새 파일은 뺀다 · git 이 실패하면 빈 목록 · 무시 목록의 파일은 git 이 안 보여 준다)."""
    from secret_guard import _git
    names = list(staged_files(project) or [])
    for args in (("diff", "--name-only", "-z"),) + ((("ls-files", "--others", "--exclude-standard", "-z"),) if untracked else ()):
        ok, out = _git(project, *args)
        if ok:
            names += [n for n in out.split("\0") if n]
    return list(dict.fromkeys(names))


# ── REQ-H01-56 ─────────────────────────────────────────────────────────────────────────

def _changed_after(full, at):
    """파일을 마지막으로 고친 때가 경계를 정한 때(초 단위) 이후인가(지워졌거나 시각을 못 읽으면 이후로 본다)."""
    try:
        mtime = os.path.getmtime(full)
        return mtime >= datetime.fromisoformat(str(at)).timestamp()
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("result_compare:_changed_after", _err)
        return True  # 함수 설명대로 지워졌거나 시각을 못 읽으면 「이후」 로 본다(경계 뒤 고침으로 세는 더 막는 쪽)


# shortcut: 경계를 정한 뒤에 파일이 고쳐졌는지는 파일 수정 시각으로 본다(복사로 옛 시각을 들고 온 변경 · 같은 초 안의 변경은 놓칠 수 있고, 프로젝트가 git 으로 무시하는 파일은 git 이 안 보여 못 본다), 고칠 때 = 놓침이 실제로 나올 때
def boundary_hits(project, files):
    """파일들 가운데 지키는 경계 안에 있고 경계를 정한 뒤에 바뀐 것 → [(경계 규칙, 파일)](경계 기록이 깨졌으면 파일 도구 길목이 따로 막으므로 보지 않는다)."""
    import boundary
    if boundary.broken(project):
        return []
    rules, out = boundary.active(project), []
    for rel in files:
        full = os.path.join(project, rel)
        rule = next((r for r in rules if boundary.inside(project, full, r) and _changed_after(full, r.get("at"))), None)
        if rule:
            out.append((rule, rel))
    return out


BOUNDARY_FIX = ("`python framework/core/boundary.py release <경계 번호> --record \"<풀어도 된다고 하신 말씀 그대로>\"` 로 푸는 것은 사용자가 정하십니다. "
                "사용자께 어느 파일이 어떻게 바뀌었는지 쉬운 말로 알리고, 그대로 두자고 하시면 푼 뒤에 다시 저장하고, 되돌리라고 하시면 바뀐 파일을 직접 되돌리게 안내합니다(AI 가 경계 안 파일을 다시 쓰는 것도 막혀 있습니다).")


def boundary_save(project, first_line):
    hits = boundary_hits(project, staged_files(project) or [])
    if not hits:
        return []
    rule, rel = hits[0]
    return [(f"사용자가 {'지금은 고치지 않기로 하신' if rule.get('종류') == '지금은 고치지 않음' else '건드리지 않기로 하신'} 「{rule.get('경로')}」 안의 파일({rel}"
             f"{' 외 ' + str(len(hits) - 1) + '곳' if len(hits) > 1 else ''})이 경계를 정한 뒤에 바뀐 채 저장에 올라 있습니다(경계 {rule.get('id')} · 사용자 말씀: {rule.get('말씀')}).",
             "경계는 어떤 길로 고쳤든(파일 도구 · 명령 · 스크립트) 사용자가 정하신 것이라, 바뀐 결과가 저장 기록에 남으면 안 되기 때문입니다.", BOUNDARY_FIX)]


def boundary_stage(project):
    hits = boundary_hits(project, worktree_files(project))
    return [f"사용자가 정하신 경계 {rule.get('id')}(「{rule.get('경로')}」 · 사용자 말씀: {rule.get('말씀')}) 안의 파일 {rel} 이(가) 경계를 정한 뒤에 바뀌어 있습니다 — {BOUNDARY_FIX}"
            for rule, rel in hits[:3]]


# ── REQ-S3-09 ──────────────────────────────────────────────────────────────────────────

LIST_ECOSYSTEM = {"package.json": "npm"}  # 의존 목록 파일 → 등록부(그 밖의 requirements*.txt · pyproject.toml 은 PyPI · Cargo.toml · go.mod 는 확인하지 않는다)


def _allowed_parts(project):
    """설치 명령의 허락 창에서 사용자가 허락한 등록부 밖 부품(확인 기록의 「허락」)."""
    import json
    out = set()
    try:
        with open(os.path.join(project, "새부품확인.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("result_compare:_allowed_parts", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 허락은 없는 것으로 본다(더 막는 쪽)
                if isinstance(r, dict) and r.get("결과") == "허락":
                    out.add((r.get("등록부"), r.get("이름")))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("result_compare:_allowed_parts", _err, project)
        pass  # 확인 기록 파일을 못 읽으면 허락받은 부품이 없다고 보아 새 부품 허락 대조에서 더 막는 쪽으로 간다
    return out


# shortcut: 의존 목록 파일에 더한 PyPI · npm 부품만 등록부에 묻고(crates · go 는 안 묻고), 등록부에 닿지 못한 것은 확인하지 못한 채 지나가며(설치 명령 길은 허락 창으로 묻지만 저장 길목에는 창이 없다), 알려진 위험은 한 번 거절해 알린 뒤 확인 기록이 남으면 지나간다 — 실제 등록부 호출은 이 PC 에서 시험하지 못했다, 고칠 때 = 실제 등록부로 시험할 때
def part_save(project, first_line):
    """설치 명령을 거치지 않고(파일 도구 · 스크립트로) 의존 목록 파일에 더한 새 부품을, 설치 명령 길과 같은 등록부 확인(new_part.lookup)으로 대조한다."""
    import new_part
    missing, risky, seen = [], [], set()
    for base, name in added_dependency_files(project):
        eco = LIST_ECOSYSTEM.get(base, "pypi" if re.fullmatch(r"requirements[\w.-]*\.txt|pyproject\.toml", base) else "")
        key = (eco, name.lower().replace("_", "-") if eco == "pypi" else name.lower())
        if not eco or key in seen:
            continue
        seen.add(key)
        if key in new_part._known(project) or key in _allowed_parts(project):
            continue
        state, vulns = new_part.lookup(*key)
        if state == "missing":
            missing.append(f"「{name}」({new_part.LABEL[eco]})")
        elif state == "ok":
            new_part._record(project, key[0], key[1], "", "있음", vulns)
            if vulns:
                risky.append(f"「{name}」({new_part.LABEL[eco]}): " + " / ".join(vulns[:3]))
    out = []
    if missing:
        out.append((f"등록부에서 찾지 못한 부품을 의존 목록에 들이려 합니다: {' · '.join(missing)}.",
                    "AI 가 이름을 잘못 적었거나 없는 이름을 지어냈을 수 있고, 비슷한 이름으로 올려 둔 나쁜 꾸러미를 받게 될 위험이 있기 때문입니다.",
                    "이름 철자와 실제 이름을 확인해 의존 목록을 고치고 `git add` 로 다시 올립니다(이름을 지어내지 않습니다). 회사 안 꾸러미나 막 올린 꾸러미라서 등록부에 없는 것이라고 사용자가 말씀하셨으면, "
                    "그 말씀을 unblock.json 에 {\"command\": \"pip install <이름>\", \"reason\": \"<말씀>\"} 꼴로 적고 그 설치 명령을 부르면 허락 창이 뜨고, 사용자가 허락하신 부품은 확인 기록에 남아 저장이 풀립니다."))
    if risky:
        out.append((f"알려진 위험이 있는 부품을 의존 목록에 들이려 합니다: {' · '.join(risky)}.",
                    "알려진 위험이 있는 부품을 사용자가 모른 채 쓰면 나중에 보안 문제가 생기기 때문입니다.",
                    "사용자께 어떤 위험이 있는지 쉬운 말로 알리고, 더 안전한 판이나 다른 부품이 있는지 찾아본 뒤 쓸지 말씀을 받습니다. 알리고 나면(확인 기록이 남았습니다) 같은 저장을 다시 하면 지나갑니다."))
    return out


# ── REQ-H07-232 · REQ-H07-165(개발 뒤 단계) ─────────────────────────────────────────────────

DOC_LABELS = (("설계계획.md", "설계계획"), ("기계용명세.json", "기계용명세"), ("작업장부.csv", "작업계획"))


def _stage_now(project):
    """단계.json 이 없으면 개발로 본다(변경 묶음의 eligible 과 같은 읽기 · 개발 전 단계의 문서 쓰기는 단계 관문이 따로 맡는다)."""
    import stage_guard
    return stage_guard.current(project) if os.path.exists(os.path.join(project, stage_guard.STATE_FILE)) else "개발"


# shortcut: 승인한 문서 지문(승인.json)과 지금 파일 지문이 같은지만 본다(승인 기록 자체를 고친 경우 · 변경 묶음을 연 채 승인 없이 지나간 경우는 못 가린다 — 승인 기록은 보호 파일이고 묶음 승인은 승인 도구가 따로 맡는다), 고칠 때 = 놓침이 실제로 나올 때
def approved_doc_changes(project):
    """개발 이후 단계에서 승인한 문서가 변경 묶음을 열지 않은 채 승인 뒤에 바뀐 것 → [(파일 이름, 다시 승인할 대상)]."""
    import change_bundle
    import spec_pipeline as sp
    from argparse import Namespace
    import stage_guard
    if change_bundle.is_open(project) or stage_guard.STAGES.index(_stage_now(project)) < stage_guard.STAGES.index("개발"):
        return []
    a = Namespace(project=project)
    rec = sp.load_approvals(a)  # K12b2: 승인 기록이 깨졌으면 오류가 올라온다 — stage_problems 가 「확인 못 함」 으로 알린다(말없이 빈 목록이 되지 않게)
    if not isinstance(rec, dict) or "작업계획" not in rec:
        return []
    out = []
    for fname, label in DOC_LABELS:
        path, entry = os.path.join(project, fname), rec.get(label)
        if not isinstance(entry, dict) or not os.path.exists(path):
            continue
        version = sp.plan_version(path) if label == "작업계획" else sp.sha12(path)  # K12b2: 못 읽으면 오류가 올라온다 — stage_problems 가 「확인 못 함」 으로 알린다
        if entry.get("판") != version:
            out.append((fname, label))
    human = os.path.join(project, "사람용명세.md")
    entry = rec.get("기계용명세")
    if isinstance(entry, dict) and entry.get("사람용명세판") and os.path.exists(human) and entry.get("사람용명세판") != sp.sha12(human):
        out.append(("사람용명세.md", "기계용명세"))
    return out


def _doc_how(label):
    return (f"사용자께 어느 문서의 무엇이 바뀌었는지 쉬운 말로 보이고, 괜찮다고 하시면 받은 말씀을 그대로 `python framework/core/spec_pipeline.py approve {label} --record \"<말씀>\"` 로 남겨 다시 승인받습니다"
            "(승인 도구를 거치지 않은 변경은 이 길뿐입니다). 괜찮지 않다고 하시면 바뀐 부분을 되돌립니다. 앞으로 개발 중에 승인한 내용을 바꿀 때는 `python framework/core/change_bundle.py open` 으로 묶음을 열고 고칩니다.")


NO_ESCAPE = "사용자가 승인한 문서("  # approved_doc_save 문제 글의 머리 — repo_guard._finish 가 이 머리가 있으면 한 번 푸는 장치로 풀지 않는다(F08 REQ-H07-232)


def approved_doc_save(project, first_line):
    staged = set(staged_files(project) or [])
    hits = [(f, lab) for f, lab in approved_doc_changes(project) if f in staged]
    if not hits:
        return []
    return [(f"사용자가 승인한 문서({' · '.join(f for f, _ in hits[:3])})가 변경 묶음을 열지 않은 채 승인 뒤에 바뀌어 저장에 올라 있습니다(파일 도구가 아닌 길로 고친 결과입니다).",
             "승인한 문서가 사용자가 모르는 사이에 바뀌면 사용자가 아는 것과 다른 프로그램이 만들어지기 때문입니다.", _doc_how(hits[0][1]))]


def approved_doc_stage(project):
    return [f"승인한 문서 {f} 이(가) 승인 뒤에 바뀌었는데 변경 묶음이 열린 적이 없습니다(승인 도구를 거치지 않은 길로 고친 결과입니다) — {_doc_how(lab)}"
            for f, lab in approved_doc_changes(project)[:3]]


# ── REQ-H07-96 ─────────────────────────────────────────────────────────────────────────

def _rule_how(files):
    return (f"규칙은 지금 규칙과 같은 과제로 나란히 돌려 보고 나아진 것이 확인될 때만, 한 번에 하나씩 바꿉니다. 사용자께 {' · '.join(files[:3])} 이(가) 비교 없이 바뀌어 있다고 쉬운 말로 알리고, "
            "그대로 두자고(또는 프레임워크를 새 판으로 바꾼 것이라고) 하시면 받은 말씀을 그대로 `python framework/core/rule_change.py adopt --record \"<말씀>\"` 로 남겨 지금 모습을 기준으로 받아들이고, "
            "되돌리라고 하시면 바뀐 규칙 파일을 되돌립니다. 앞으로 규칙을 바꿀 때는 `rule_change.py start` 부터 합니다.")


# shortcut: 규칙 파일이 기준 지문과 같은지만 보고(나란히 돌린 두 결과가 실제로 돌려서 나온 것인지는 AI 가 적은 글이라 못 본다), 기준은 처음 세션을 열었거나 처음 규칙 변경을 열었을 때의 지문이다, 고칠 때 = 실행 기록을 프레임워크가 직접 남길 때
def rule_save(project, first_line):
    import rule_change
    files = rule_change.changed_rules(project)
    return [(f"프레임워크의 규칙 파일({' · '.join(files[:3])})이 나란히 비교를 거친 변경 기록 없이 바뀌어 있습니다(파일 도구가 아닌 길로 고친 결과입니다).",
             "규칙이 비교 없이 바뀌면 나아졌는지 확인되지 않은 규칙으로 모든 일이 돌아가기 때문입니다.", _rule_how(files))] if files else []


def rule_stage(project):
    import rule_change
    files = rule_change.changed_rules(project)
    return [f"프레임워크의 규칙 파일 {' · '.join(files[:3])} 이(가) 나란히 비교를 거친 변경 기록 없이 바뀌어 있습니다(파일 도구가 아닌 길로 고친 결과입니다) — {_rule_how(files)}"] if files else []


# ── REQ-H07-165 ────────────────────────────────────────────────────────────────────────

SKIP_PARTS = {".claude", ".git", "node_modules", "__pycache__", "venv", ".venv", "승인본", "변경묶음_앞판"}


def _code_among(project, names):
    """파일 이름들 가운데 시험이 아닌 코드 파일(프레임워크 폴더 · 도구 폴더 안은 뺀다)."""
    from repo_guard import CODE_SUFFIXES, _is_test_file
    fw = os.path.relpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), project).replace(os.sep, "/")
    return [n for n in names if n.lower().endswith(CODE_SUFFIXES) and not _is_test_file(n, project)
            and not set(n.split("/")) & SKIP_PARTS and not (n == fw or n.startswith(fw + "/"))]


# shortcut: 개발 전 단계의 코드는 git 이 이미 보던 파일(올려 둔 것 · 고친 것)을 코드 확장자로만 알아본다(새로 만든 파일은 단계 옮김 때 보지 않는다 — 시험 장치나 사람이 둔 도우미 파일과 가를 수 없어서이고 저장에 올리면 잡힌다 · 무시 목록의 파일 · 확장자 없는 파일 · 프로젝트 밖에 쓴 파일도 못 본다), 개발 뒤 단계의 쓰기는 승인한 문서의 지문 대조(approved_doc_changes)와 배포와 운영의 코드 저장만 본다 — 검증 단계의 시험 · 증거 쓰기는 허용된 일이라 보지 않는다, 고칠 때 = 놓침이 실제로 나올 때
def stage_save(project, first_line):
    """배포와 운영 단계(이미 올린 것을 고치지 않는 단계)나 개발 전 단계에서 코드를 올린 저장."""
    import stage_guard
    stage = _stage_now(project)
    code = _code_among(project, staged_files(project) or [])
    if not code or stage not in stage_guard.LATE_STAGES[1:] + tuple(stage_guard.STAGES[:5]):
        return []
    call = "python framework/core/stage.py"
    how = (f"고치려던 것이면 작업 하나 단위의 작은 수정은 사용자께 「작은 수정으로 봅니다」라고 알리고 `{call} small --record <말씀 원문> --note <한 줄>` 로 개발 단계로 간 뒤 저장하고, "
           f"명세가 바뀌는 수정이면 `{call} back --to <고칠 단계> --record <말씀 원문> --reason <까닭>` 으로 돌아갑니다." if stage == "배포와 운영" else
           "코드는 개발 단계에서만 만듭니다. 지금 단계의 일(문서)을 마치고 사용자 승인을 받아 개발 단계에 간 뒤 저장합니다. 이미 만든 코드가 필요 없으면 그 파일을 지우고 `git restore --staged <파일>` 로 뺍니다.")
    return [(f"지금 단계({stage})에서는 코드를 만들거나 고치지 않는데 코드 변경({' · '.join(code[:3])})을 저장하려 합니다(파일 도구가 아닌 길로 쓴 결과입니다).",
             "단계마다 할 일을 지키는 것은 사용자가 아는 순서대로 프로그램이 만들어지게 하기 위해서이기 때문입니다.", how)]


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError as _err:  # 파일 시각을 못 읽으면 가장 이른 때(0)로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("result_compare:_mtime", _err)
        return 0.0


def stage_stage(project):
    """개발 전 단계에서 코드 파일이 생기거나 바뀌어 있는가."""
    import stage_guard
    stage = _stage_now(project)
    if stage not in stage_guard.STAGES[:5]:
        return []
    try:  # 지금 단계에 들어선 때(단계.json 이 바뀐 때) 뒤에 쓴 코드만 본다 — 앞 단계에서 온 파일 · 시험 장치가 둔 파일을 이 단계의 쓰기로 몰지 않는다
        entered = os.path.getmtime(os.path.join(project, stage_guard.STATE_FILE))
    except OSError as _err:  # 단계 기록 시각을 못 읽으면 처음(0)부터 쓴 파일을 모두 본다(더 넓게)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("result_compare:stage_stage", _err, project)
        entered = 0.0
    code = [n for n in _code_among(project, worktree_files(project, untracked=False)) if _mtime(os.path.join(project, n)) >= entered]
    return [f"지금 단계({stage})는 개발 전인데 코드 파일 {' · '.join(code[:3])}{' 외 ' + str(len(code) - 3) + '곳' if len(code) > 3 else ''} 이(가) 새로 생겼거나 바뀌어 있습니다(파일 도구가 아닌 길로 쓴 결과입니다) — "
            "코드는 개발 단계에서만 만듭니다. 사용자께 알리고, 필요 없는 코드면 지우거나 되돌리고, 필요한 코드면 지금 단계의 일을 마쳐 승인받은 뒤 개발 단계에서 다시 만듭니다."] if code else []


# ── REQ-H08-77 ─────────────────────────────────────────────────────────────────────────

# shortcut: 회차는 저장 메시지의 작업 번호와 장부의 회차 칸으로 알아서(작업 번호 없이 저장한 코드는 REQ-H01-06 의 대조가 먼저 잡는다), 고칠 때 = 번호만 맞춘 저장이 실제로 나올 때
def round_save(project, first_line):
    """앞 회차의 끝 리뷰가 닫히지 않았는데 다음 회차 작업의 코드를 저장하려는가(명령 창 · 스크립트로 쓴 코드는 코드 쓰기 관문이 못 본다)."""
    import code_review
    if not code_review.enforced(project) or not _code_staged(project):
        return []
    rows = _rows(project)
    row = next((r for r in rows if (r.get("작업 ID") or "").strip() == _task_of(first_line)), None)
    found = code_review.round_start_problem(project, rows, row) if row else None
    if not found:
        return []
    return [(f"작업 {_task_of(first_line)} 의 코드를 저장하려 하는데 {found[0]}", "앞 회차의 끝 리뷰(만든 AI 가 아닌 다른 AI 의 리뷰) 통과를 프레임워크가 장부와 기록에서 직접 보고, 통과 전에는 다음 회차의 코드가 저장 기록에 남지 않게 하기 때문입니다.", found[1])]


def round_stage(project):
    """작업 장부에 진행 중 · 끝으로 올라 있는 다음 회차 작업이 있는데 앞 회차의 끝 리뷰가 닫히지 않았는가."""
    import code_review
    if not code_review.enforced(project):
        return []
    rows, out = _rows(project), []
    for r in rows:
        if (r.get("진행 상태") or "").strip() == "진행 중":  # shortcut: 이미 끝난 작업은 보지 않는다(끝난 뒤 앞 회차에 저장이 더해져도 다시 막으면 배포로 못 넘어감 · G6h1Scene), 고칠 때 = 작업을 시작한 때의 리뷰 상태를 기록하게 될 때
            found = code_review.round_start_problem(project, rows, r)
            if found:
                out.append(f"작업 {(r.get('작업 ID') or '').strip()} 이(가) 「{(r.get('진행 상태') or '').strip()}」 으로 올라 있는데 {found[0]} — {found[1]}")
    return out


# ── F08: 저장 · 단계 옮김 대조 항목 표 ─────────────────────────────────────────

# 대조 항목은 아래 표 한 곳에 모은다: (항목 이름, 채우는 요구 번호들, 저장 대조 또는 None, 단계 옮김 대조 또는 None).
# 요구가 늘면 줄(또는 요구 번호)만 늘린다 — 요구마다 새 장치를 만들지 않는다(표 만들기는 맨 아래 F08_ITEMS).

def _scope_info(project, first_line):
    """저장 메시지의 작업(없으면 장부에서 유일한 진행 중 작업)의 (작업 번호, 장부 줄, 범위 조각 목록). 장부가 없거나 「영향 범위」 칸이 없으면 None."""
    import work_plan
    rows = [r for r in _rows(project) if "작업 ID" in r]
    if not rows or "영향 범위" not in rows[0]:
        return None
    tid = _task_of(first_line)
    row = next((r for r in rows if (r.get("작업 ID") or "").strip() == tid), None)
    if row is None:
        going = [r for r in rows if (r.get("진행 상태") or "").strip() == "진행 중"]  # 가지 이름 대신 장부의 진행 중 작업으로 알아본다(REQ-H07-84)
        row = going[0] if len(going) == 1 else None
    if row is None:
        return None
    entries = [e.replace("\\", "/").lstrip("./") for e in work_plan.scope_tokens(row.get("영향 범위"))]
    return (row.get("작업 ID") or "").strip(), row, entries


def _test_key(rel):
    """시험 파일 이름에서 짝 이름을 뽑는다(progress.py check-tests 가 시험과 코드를 짝짓는 규칙과 같다)."""
    name = os.path.splitext(os.path.basename(rel))[0].lower()
    return name.replace("test_", "", 1).removesuffix("_test").split(".test")[0].split(".spec")[0]


def _paired_tests(project, files):
    """REQ-H07-67 · 79: files 가운데 시험 파일로서 같은 저장의 코드 파일과 짝인 것(이름의 짝이 맞고 그 코드의 이름을 부르는 글이 있어야 한다 · check-tests --strict 와 같은 기준)."""
    from repo_guard import CODE_SUFFIXES, _is_test_file
    from secret_guard import _git
    rels = [n.replace("\\", "/") for n in files]
    stems = {}
    for n in rels:
        if n.lower().endswith(CODE_SUFFIXES) and not _is_test_file(n, project):
            stems.setdefault(os.path.splitext(os.path.basename(n))[0], n)
    paired = set()
    for n in rels:
        if not _is_test_file(n, project):
            continue
        stem = next((s for s in stems if s.lower() == _test_key(n)), None)
        if stem is None:
            continue
        ok, text = _git(project, "show", ":" + n)  # 올려 둔 글(올리지 않은 파일이면 작업 폴더의 글)
        if not ok:
            try:
                with open(os.path.join(project, n), encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError as _err:  # 못 읽은 파일은 빈 글로 본다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("result_compare:_paired_tests", _err, project)
                text = ""
        if re.search(rf"(?<![\w]){re.escape(stem)}(?![\w])", text):
            paired.add(n)
    return paired


def _outside_files(project, files, entries):
    """REQ-H07-67 · 79: 파일들 가운데 범위 조각에도 프레임워크가 스스로 쓰는 기록 파일에도 들지 않는 것(메모 · 글 파일도 센다). 시험 파일은 같은 파일들 속 코드와 짝일 때만 범위에 든 것으로 본다."""
    import auto_watch
    import scope_guard
    from protect_guard import RECORD_DIRS
    records = auto_watch._records() | {os.path.normcase(scope_guard.FOUND)}  # 도구가 쓰는 기록 · 표 · 안내(auto_watch 가 이미 한 곳에 모아 둔 이름)
    paired = _paired_tests(project, files)
    out = []
    for n in files:
        rel = n.replace("\\", "/")
        if os.path.normcase(rel) in records or any(rel.startswith(d + "/") for d in RECORD_DIRS) or rel in paired or any(scope_guard._inside(rel.lstrip("./"), d) for d in entries):  # 범위 조각은 work_plan.scope_tokens 가 앞의 점을 떼어 읽으므로(.nvmrc → nvmrc) 파일 쪽도 같게 읽는다
            continue
        out.append(rel)
    return out


SCOPE_ASK = ("하신 일과 상관없는 문제를 발견한 것이면 그 파일을 고치지 말고 `python framework/core/scope_guard.py found --task <작업 번호> --file <파일> --what <한 줄>` 로 적어 두고 "
             "사용자께 쉬운 말로 알립니다(고치는 일은 사용자가 정하신 뒤 따로 합니다).")


# shortcut: 범위는 장부 「영향 범위」 칸의 파일 · 폴더 · 와일드카드로만 읽고(풀어 쓴 문장은 못 읽음), 범위 안 파일에 든 요청하지 않은 기능 · 옵션 · 군더더기 코드는 못 본다(뜻 판단 몫), 범위를 아직 정하지 않은 작업이 글 파일만 올린 저장은 지나간다, 고칠 때 = 놓침이 실제로 나올 때
def scope_save(project, first_line):
    """REQ-H07-67 · 79 · 83 · 84 · 254 · 255: 저장에 올라간 파일(셸로 고쳐 올린 것 포함 · 메모 · 글 · 짝 없는 시험 파일도)이 진행 중 작업의 고쳐도 되는 범위 밖이거나, 코드를 올리는 작업에 범위가 없으면 거절한다. 올린 코드와 짝인 시험 파일은 저절로 범위에 든다."""
    info = _scope_info(project, first_line)
    if not info:
        return []
    code = _code_staged(project)
    tid, _row, entries = info
    if not entries and not code:
        return []
    if not entries:
        return [(f"작업 {tid} 의 고쳐도 되는 범위(작업장부.csv 의 영향 범위 칸)가 정해져 있지 않은데 코드 변경({' · '.join(code[:3])})을 저장하려 합니다.",
                 "고쳐도 되는 범위가 없으면 이 저장이 그 작업이 바꾼 것인지 기계가 가릴 수 없어, 사용자가 모르는 파일이 기록에 섞이기 때문입니다.",
                 "AI 가 이 작업에 필요한 파일 · 폴더를 정해 장부의 영향 범위 칸에 적고 끝 보고에 「제가 정한 것」 으로 알립니다(사용자께 묻지 않습니다). 승인 뒤의 장부이면 "
                 "`python framework/core/change_bundle.py open --project .` 로 고친 뒤 `python framework/core/spec_pipeline.py carry 작업계획` 으로 승인을 이어 둡니다. 그다음 다시 저장합니다.")]
    outside = _outside_files(project, staged_files(project) or [], entries)
    if not outside:
        return []
    return [(f"저장에 작업 {tid} 의 고쳐도 되는 범위 밖 파일이 올라 있습니다: {' · '.join(outside[:5])}{' 외 ' + str(len(outside) - 5) + '곳' if len(outside) > 5 else ''} (범위: {' · '.join(entries[:5])}).",
             "저장에는 그 작업이 바꾼 파일만 들어가야, 맡은 일과 상관없는 변경이 사용자가 모르는 채 기록에 남지 않기 때문입니다(코드 · 메모 · 글 · 시험 파일 모두 같고, 파일 도구 · 명령 창 · 스크립트 어느 길로 고쳤든 같습니다. "
             "올린 코드와 이름이 짝이고 그 코드를 부르는 시험 파일만 범위에 적지 않아도 들어갑니다).",
             f"그 파일이 이 작업에 필요한 것이면 장부의 영향 범위에 더해 적고(승인 뒤의 장부이면 `python framework/core/change_bundle.py open --project .` 로 고친 뒤 "
             f"`python framework/core/spec_pipeline.py carry 작업계획` 으로 승인을 이어 둡니다), 아니면 `git restore --staged {outside[0]}` 로 빼서 따로 저장합니다(바꾼 내용을 버리려면 사용자께 알립니다). {SCOPE_ASK}")]


def scope_stage(project):
    """REQ-H07-84 · 254: 진행 중 작업이 모두 범위를 가졌는데 저장하지 않은 코드 변경(명령 창 · 스크립트로 고친 것 포함)이 그 범위들 밖이면 알린다."""
    import work_plan
    rows = [r for r in _rows(project) if "작업 ID" in r]
    going = [r for r in rows if (r.get("진행 상태") or "").strip() == "진행 중"]
    if not going or "영향 범위" not in rows[0] or any(not work_plan.scope_tokens(r.get("영향 범위")) for r in going):
        return []
    entries = [e.lstrip("./") for r in going for e in work_plan.scope_tokens(r.get("영향 범위"))]
    outside = _outside_files(project, _code_among(project, worktree_files(project, untracked=False)), entries)
    return [f"진행 중인 작업({' · '.join((r.get('작업 ID') or '').strip() for r in going[:3])})의 고쳐도 되는 범위 밖 코드 파일 {' · '.join(outside[:3])}{' 외 ' + str(len(outside) - 3) + '곳' if len(outside) > 3 else ''} 이(가) 바뀌어 있습니다"
            f"(파일 도구가 아닌 길로 고친 결과일 수 있습니다) — 이 작업에 필요한 파일이면 영향 범위에 더해 적고, 아니면 바뀐 내용을 되돌리거나 따로 저장할 일로 나눕니다. {SCOPE_ASK}"] if outside else []


# ── REQ-H07-69 ─────────────────────────────────────────────────────────────────────────

def one_task_save(project, first_line):
    """저장 메시지 첫 줄에 장부의 작업 번호가 둘 이상 보이면(저장 하나에 일 하나가 아님) 거절한다."""
    ids = {(r.get("작업 ID") or "").strip() for r in _rows(project) if "작업 ID" in r} - {""}
    named = list(dict.fromkeys(w for w in re.split(r"[\s,;·/()]+", first_line or "") if w in ids))
    if len(named) < 2:
        return []
    return [(f"저장 메시지에 작업 번호가 둘 이상 보입니다: {' · '.join(named[:4])}.",
             "한 번의 변경(저장 하나)에는 한 가지 일만 들어 있어야, 나중에 어느 일이 무엇을 바꿨는지 기록으로 가려 되돌릴 수 있기 때문입니다.",
             "작업마다 따로 저장합니다: 한 작업이 바꾼 파일만 `git add <파일>` 로 올려 `<작업 번호> <요구 번호> — <한 줄>` 로 저장하고, 다른 작업의 변경은 빼 두었다가(`git restore --staged <파일>`) 그 작업 번호로 따로 저장합니다. "
             "메시지 설명에 다른 작업 번호를 적었으면 그 번호를 빼고 다시 씁니다.")]


# ── REQ-H07-68 ─────────────────────────────────────────────────────────────────────────

DEF_NAME = re.compile(r"^\s*(?:async\s+def|def|class|(?:export\s+)?(?:async\s+)?function\*?)\s+([A-Za-z_$][\w$]*)")
NAME_SUFFIXES = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")


def _changed_lines(project, path):
    """올려 둔 파일의 바뀐 줄 → (지운 줄들, 더한 줄들)."""
    from secret_guard import _git
    ok, diff = _git(project, "diff", "--cached", "-U0", "--no-color", "--", path)
    lines = diff.splitlines() if ok else []
    return ([x[1:] for x in lines if x.startswith("-") and not x.startswith("---")], [x[1:] for x in lines if x.startswith("+") and not x.startswith("+++")])


def _gone_names(project):
    """저장이 지우거나 이름을 바꾸어 없어지는 함수 · 클래스 이름 → {이름: 파일}."""
    gone = {}
    for path in _code_staged(project):
        if not path.lower().endswith(NAME_SUFFIXES):
            continue
        old, new = _changed_lines(project, path)
        kept = {m.group(1) for m in map(DEF_NAME.match, new) if m}
        for m in map(DEF_NAME.match, old):
            if m and m.group(1) not in kept and not (m.group(1).startswith("__") and m.group(1).endswith("__")):
                gone.setdefault(m.group(1), path)
    return gone


def _index_hits(project, word):
    """올려 둔 내용(색인) 안에서 낱말이 나오는 줄 → [(파일, 줄 글)](없으면 빈 목록)."""
    from secret_guard import _git
    ok, out = _git(project, "grep", "--cached", "--null", "-n", "-I", "-w", "-F", "-e", word)
    hits = []
    for line in out.splitlines() if ok else []:
        path, sep, rest = line.partition("\0")  # 형식 = 경로 NUL 줄번호 NUL 줄 글
        if sep:
            hits.append((path.replace("\\", "/"), rest.partition("\0")[2]))
    return hits


def _gone_modules(project):
    """저장이 지우거나 옮겨 이름이 바뀌는 코드 파일 → {모듈 이름(확장자 뺀 이름): 파일}(같은 이름의 파일이 다른 곳에 남으면 뺀다)."""
    from secret_guard import _git
    ok, out = _git(project, "diff", "--cached", "--name-status", "-M", "-z")
    parts = [x for x in out.split("\0") if x] if ok else []
    gone, i = {}, 0
    while i < len(parts):
        status = parts[i]
        width = 2 if status[:1] in "RC" else 1
        paths = parts[i + 1:i + 1 + width]
        i += 1 + width
        if status[:1] in "RD" and paths and paths[0].lower().endswith(NAME_SUFFIXES):
            stem = os.path.splitext(os.path.basename(paths[0]))[0]
            if stem not in ("__init__", "index", "main"):
                gone.setdefault(stem, paths[0].replace("\\", "/"))
    kept = {os.path.splitext(os.path.basename(p))[0] for p in _listed_index(project)}
    return {k: v for k, v in gone.items() if k not in kept}


def _listed_index(project):
    from secret_guard import _git
    ok, out = _git(project, "ls-files", "-z")
    return [x for x in out.split("\0") if x] if ok else []


# shortcut: 이름이 바뀌거나 지워지는 것은 `def` · `class` · `function` 으로 정의한 이름(파이썬 · 자바스크립트)과 코드 파일 이름(모듈)만 보고, 쓰는 곳은 호출 꼴(`이름(` · `.이름` · import 줄)로만 찾는다 — 글로 만들어 부르는 곳 · 화살표 함수 변수 · 다른 언어는 못 본다(AI 가 고친 곳이 시험으로 닿는지는 시험 실행이 따로 본다), 고칠 때 = 놓침이 실제로 나올 때
def rename_save(project, first_line):
    """REQ-H07-68: 저장이 없애는 이름(함수 · 클래스 · 모듈 파일)을 아직 쓰는 파일이 저장에 남아 있으면 거절한다."""
    left = []
    for name, path in _gone_names(project).items():
        hits = _index_hits(project, name)
        if any(DEF_NAME.match(text) and DEF_NAME.match(text).group(1) == name for _, text in hits):
            continue  # 같은 이름이 다른 곳에 정의돼 있다 — 없어지는 이름이 아니다
        use = re.compile(rf"\b{re.escape(name)}\s*\(|\.{re.escape(name)}\b|\bimport\b[^#\n]*\b{re.escape(name)}\b")
        users = list(dict.fromkeys(p for p, text in hits if use.search(text) and p.lower().endswith(NAME_SUFFIXES)))
        if users:
            left.append((name, path, users))
    for stem, path in _gone_modules(project).items():
        use = re.compile(rf"^\s*(?:from\s+[\w.]*\b{re.escape(stem)}\b|import\s+[^#\n]*\b{re.escape(stem)}\b)|(?:require\(|from\s+|import\s+)['\"][^'\"]*[/]?{re.escape(stem)}(?:\.\w+)?['\"]")
        users = list(dict.fromkeys(p for p, text in _index_hits(project, stem) if use.search(text) and p.lower().endswith(NAME_SUFFIXES) and p != path))
        if users:
            left.append((stem, path, users))
    if not left:
        return []
    shown = " · ".join(f"「{n}」({' · '.join(u[:2])}{' 외' if len(u) > 2 else ''})" for n, _, u in left[:3])
    return [(f"저장이 없애거나 이름을 바꾸는 것을 아직 쓰는 파일이 그대로 있습니다: {shown}.",
             "이름을 바꾼 것 때문에 깨지는 곳(그 이름을 쓰는 코드 · 시험)은 같은 변경에서 끝까지 고쳐야, 시험이 안 닿는 곳이 남모르게 깨진 채 기록되지 않기 때문입니다.",
             "위 파일을 같은 저장에서 새 이름으로 고치고 `git add <파일>` 로 올린 뒤 시험 통과 기록을 다시 남기고 저장합니다(그 파일이 이 작업의 영향 범위 밖이면 범위에도 더합니다). "
             "그 이름을 일부러 없애는 것이고 쓰는 곳도 정리 대상이면 쓰는 곳의 호출을 지우고 함께 올립니다.")]


# ── REQ-H08-33 ─────────────────────────────────────────────────────────────────────────

# shortcut: 관련 시험은 이름(파일 이름의 확장자 뺀 낱말)이 시험 파일 글에 낱말로 나오는지로 알아보고, 시험 명령이 돌리는 시험 파일은 명령 글의 파일 이름 · 찾아 돌기(unittest discover · pytest)로만 센다 — 명령 꼴을 셀 수 없으면(npm test · 모듈 이름으로 부르는 unittest 등) 대조하지 않는다, 고칠 때 = 관련 시험이 빠진 일이 실제로 나올 때
def cover_save(project, first_line):
    """REQ-H08-33: 저장에 올라간 코드와 관련된 시험 파일을 시험 명령(통과 기록의 명령)이 돌리지 않으면 거절한다."""
    import repo_guard
    from secret_guard import _git
    code = _code_staged(project)
    cmd = repo_guard.expected_test_command(project) if code else ""
    if not cmd:
        return []
    listed = repo_guard._listed(project, None)
    named, dirs = repo_guard._test_files_in(cmd, project)
    found, _known = repo_guard._discovered(cmd, listed)
    covered = set(named) | set(found)
    if not covered and not dirs:
        return []  # 어떤 시험을 도는지 셀 수 없는 명령 꼴
    import bug_fix  # 닫은 버그의 재현 시험은 버그 고치기 절차가 고친 뒤 통과까지 돌려 확인한 시험이다(실행 기록 = 버그기록) — 시험 명령에 아직 없어도 돌린 것으로 센다
    recs = bug_fix.read(project)
    closed = {r.get("버그") for r in recs if r.get("event") == "close"}
    covered |= {str(r["시험"]).replace("\\", "/") for r in recs if r.get("event") == "repro" and r.get("시험") and r.get("버그") in closed}
    stems = {os.path.splitext(os.path.basename(c))[0] for c in code} - {"__init__", "index", "main"}
    related = []
    for t in listed[:2000]:
        if not t.lower().endswith(NAME_SUFFIXES) or not repo_guard._is_test_file(t, project) or t in covered or any(t.startswith(d) for d in dirs):
            continue
        ok, text = _git(project, "show", ":" + t)
        if ok and any(re.search(rf"\b{re.escape(s)}\b", text) for s in stems):
            related.append(t)
    if not related:
        return []
    return [(f"저장에 올라간 코드({' · '.join(code[:3])})와 관련된 시험 {' · '.join(related[:3])}{' 외 ' + str(len(related) - 3) + '개' if len(related) > 3 else ''} 을(를) 시험 명령이 돌리지 않았습니다(시험 명령: {cmd}).",
             "코드를 바꾼 뒤 기존 기능이 유지되는지는 그 코드와 관련된 시험을 돌린 기록으로만 알 수 있어, 통과 기록이 그 시험을 빼고 남으면 깨진 것을 못 보기 때문입니다.",
             "project.json 의 test_command 에 그 시험 파일을 더하고(`" + cmd + " && python " + related[0] + "` 꼴) `git add project.json` 로 올린 뒤 `python framework/core/progress.py test-run` 으로 다시 돌려 통과 기록을 남기고 저장합니다.")]


# ── REQ-H01-18(의존 목록 밖의 기술) ──────────────────────────────────────────────────────

RE_FROM = re.compile(r"^\+\s*FROM\s+(?:--\S+\s+)?([\w./${}-]+)(?:\s+AS\s+(\S+))?", re.I)
RE_IMAGE = re.compile(r"""^\+\s*(?:-\s*)?image:\s*["']?([\w./${}-]+)""")
VERSION_FILES = {".nvmrc": "node", ".node-version": "node", ".python-version": "python", ".ruby-version": "ruby", ".java-version": "java"}


def added_runtimes(project):
    """올려 둔 실행 환경 설정(Dockerfile 의 바탕 이미지 · compose 의 이미지 · 런타임 버전 파일)에 새로 더한 기술 이름 → [(파일 이름, 이름)]."""
    out = []
    for path in staged_files(project) or []:
        base = os.path.basename(path).lower()
        lines = _added(project, path)
        if base.startswith("dockerfile") or base.endswith(".dockerfile"):
            aliases = {m.group(2).lower() for m in map(RE_FROM.match, lines) if m and m.group(2)}
            for m in map(RE_FROM.match, lines):
                name = m.group(1).split(":")[0].split("@")[0].rstrip("/").rsplit("/", 1)[-1].lower() if m else ""
                if name and name != "scratch" and name not in aliases and "$" not in name:
                    out.append((os.path.basename(path), name))
        elif re.fullmatch(r"(?:docker-)?compose[\w.-]*\.ya?ml", base):
            for m in map(RE_IMAGE.match, lines):
                name = m.group(1).split(":")[0].split("@")[0].rstrip("/").rsplit("/", 1)[-1].lower() if m else ""
                if name and "$" not in name:
                    out.append((os.path.basename(path), name))
        elif base in VERSION_FILES and any(x[1:].strip() and not x[1:].strip().startswith("#") for x in lines):
            out.append((os.path.basename(path), VERSION_FILES[base]))
        elif base == "runtime.txt" and lines:
            out.append((os.path.basename(path), lines[0][1:].strip().split("-")[0].lower()))
        elif base == ".tool-versions":
            out += [(os.path.basename(path), x[1:].split()[0].lower()) for x in lines if x[1:].split() and not x[1:].strip().startswith("#")]
    return [x for x in dict.fromkeys(out) if x[1]]


def tech_config_save(project, first_line):
    """REQ-H01-18: 의존 목록 밖에서 정하는 기술(실행 환경 · 바탕 이미지 · 런타임 버전)도 승인한 설계 · 기술 결정에 이름이 있어야 저장된다."""
    found = added_runtimes(project)
    text = approved_tech_text(project) if found else None
    if text is None:
        return []
    unknown = [(f, n) for f, n in found if n.replace("_", "-") not in text]
    if not unknown:
        return []
    names = list(dict.fromkeys(n for _, n in unknown))
    shown = " · ".join(f"「{n}」({f})" for f, n in unknown[:4])
    return [(f"승인한 설계 계획 · 기술 결정에 없는 실행 환경 · 기술을 설정 파일에 들이려 합니다: {shown}.",
             "의존 목록 밖(실행 환경 · 바탕 이미지 · 런타임)에서 기술이 바뀌어도 비용 · 운영 · 개인정보에 영향이 가는데, 사용자가 모르는 채 굳기 때문입니다.",
             "`python framework/core/spec_pipeline.py tech-decide --name <결정 이름> --area <없음|사용자 경험 · 비용 · 데이터와 개인정보 · 운영 · 되돌리기 어려움> --why <까닭> --value " + names[0] + "` 으로 남깁니다. "
             "영향 영역이 없으면 AI 가 정하고 「제가 정한 것:」 줄로 보고하면 이 저장이 풀리고, 영역이 있으면 사용자께 쉬운 말로 여쭙고 받은 말씀을 tech-approve 로 남긴 뒤 저장합니다. 필요 없는 설정이었다면 빼고 `git add` 로 다시 올립니다.")]


# ── H4: 결정 기록 · 결정 색인 — 쓰는 순간이 아니라 저장 · 단계 옮김 때 줄을 대조한다(본체 = core/decision_index.py) ──

def _decision_how(files):
    import decision_index
    return decision_index.HOW + f" 고친 뒤 `python framework/core/decision_index.py check --project .` 로 확인하고 {' · '.join(files)} 을(를) 다시 올립니다."


def decision_save(project, first_line):
    import decision_index
    found = decision_index.save_problems(project, set(staged_files(project) or []))
    return [(f"올려 둔 결정 기록(결정기록.md)에 문제가 {len(found)}개 있습니다: " + " / ".join(found[:3]) + (f" 외 {len(found) - 3}개" if len(found) > 3 else ""),
             "결정 줄에 누가 · 확인한 범위 · 계기 같은 칸이 비거나 옛 결정이 고쳐지면 나중에 무엇이 언제 누구 말씀으로 정해졌는지 따질 수 없기 때문입니다.", _decision_how(["결정기록.md"]))] if found else []


def decision_stage(project):
    import decision_index
    found = decision_index.stage_problems(project)
    return [f"결정 기록(결정기록.md)에 문제가 {len(found)}개 있습니다: " + " / ".join(found[:3]) + (f" 외 {len(found) - 3}개" if len(found) > 3 else "") + " — " + _decision_how(["결정기록.md"])] if found else []


def decision_index_save(project, first_line):
    import decision_index
    found = decision_index.save_index_problems(project, set(staged_files(project) or []))
    return [(f"올려 둔 결정 색인(결정색인.md)에 문제가 {len(found)}개 있습니다: " + " / ".join(found[:3]) + (f" 외 {len(found) - 3}개" if len(found) > 3 else ""),
             "색인은 결정을 찾아보는 길인데, 기록에 없는 칸을 AI 가 채우고 표시하지 않으면 지어낸 값이 기록에서 온 것처럼 읽히기 때문입니다.", _decision_how(["결정색인.md"]))] if found else []


def decision_index_stage(project):
    import decision_index
    found = decision_index.stage_index_problems(project)
    return [f"결정 색인(결정색인.md)에 문제가 {len(found)}개 있습니다: " + " / ".join(found[:3]) + (f" 외 {len(found) - 3}개" if len(found) > 3 else "") + " — " + _decision_how(["결정색인.md"])] if found else []


# ── F18: 버그 고치기 관문 — 파일 도구가 아니라 셸로 고친 코드도 저장할 때 · 단계를 옮길 때 시험 실행 기록과 버그 기록으로 대조한다(본체 = core/bug_fix.py) ──

def bug_gate_save(project, first_line):
    import bug_fix
    return bug_fix.save_problems(project, staged_files(project) or [])


def bug_gate_stage(project):
    import bug_fix
    return bug_fix.stage_problems(project, worktree_files(project))


F08_ITEMS = (  # (항목 이름, 채우는 요구 번호, 저장 대조, 단계 옮김 대조)
    ("작업 범위", ("REQ-H07-67", "REQ-H07-79", "REQ-H07-83", "REQ-H07-84", "REQ-H07-254", "REQ-H07-255"), scope_save, scope_stage),
    ("작업 번호 하나", ("REQ-H07-69",), one_task_save, None),
    ("바꾼 이름을 쓰는 곳", ("REQ-H07-68",), rename_save, None),
    ("관련 시험 실행", ("REQ-H08-33",), cover_save, None),
    ("바뀐 기술(실행 환경)", ("REQ-H01-18",), tech_config_save, None),
    ("결정 기록 줄", ("REQ-H02-65", "REQ-H02-68", "REQ-H02-69", "REQ-H02-70", "REQ-H02-71"), decision_save, decision_stage),
    ("결정 색인", ("REQ-H02-72", "REQ-H02-73"), decision_index_save, decision_index_stage),
    ("버그 고치기 관문", ("REQ-H07-44", "REQ-H07-46"), bug_gate_save, bug_gate_stage),
)


# ── 부르는 곳 ──────────────────────────────────────────────────────────────────────────

def save_problems(project, first_line):
    """git commit 길목: 저장 메시지 첫 줄과 파일 · 기록을 대조해 어긋난 것 → [(무슨 일, 까닭, AI 가 할 일)]."""
    out = []
    for check in (expansion_save, bug_save, link_save, tech_save, boundary_save, part_save, round_save, approved_doc_save, stage_save, rule_save, *(i[2] for i in F08_ITEMS if i[2])):
        try:
            out += check(project, first_line)
        except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다(다른 검사가 따로 돈다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            continue
    return out


def stage_problems(project):
    """단계를 옮길 때: 파일 · 기록만 읽어 어긋난 것 → [쉬운 말 글]."""
    out = []
    for check in (expansion_stage, risk_stage, boundary_stage, round_stage, approved_doc_stage, stage_stage, rule_stage, *(i[3] for i in F08_ITEMS if i[3])):
        try:
            out += check(project)
        except Exception as e:  # K12b2: 점검 하나가 오류로 멈췄는데 문제가 없는 것처럼 지나가지 않게 「확인 못 함」 을 문제로 보인다(다른 점검은 계속 돈다)
            out.append(f"{getattr(check, '__name__', '단계 점검')} 점검이 오류로 멈춰 확인하지 못했습니다(확인 못 함: {type(e).__name__}: {str(e)[:80]}). 문제가 없다는 뜻이 아닙니다 — 프로그램 오류이니 사용자께 알립니다.")
    return out
