"""구조를 다듬을 곳을 주기적으로 찾아 사용자에게 알린다(5회차 G5 TR-B070).

REQ-H07-101(구조가 뭉개지지 않도록 다듬을 곳을 주기적으로 찾는다 · 주기는 설계 계획이 정함) · REQ-H07-102(찾으면 사용자에게 알린다).
찾는 법(기계): 프로젝트의 코드 파일을 점검 종류 표(CHECKS)의 줄마다 본다 — ① 줄 수가 많은 파일(FILE_LINES 줄 넘음)과 파이썬 함수(FUNC_LINES 줄 넘음) ② 같은 코드의 되풀이(의미 있는 줄 DUP_LINES 개가 두 곳 이상에 똑같이 · 시험 파일 제외)
③ 얽힌 의존(파일 맨 위 불러오기로 서로를 부르는 고리 · 파이썬과 JS 상대 경로). 프레임워크 폴더 · 점으로 시작하는 폴더 · 의존 폴더는 보지 않는다.
주기: 설계계획.md 의 「구조 점검 주기: N일」 줄(없으면 DEFAULT_DAYS 일). 때가 되면 세션 시작 훅(adapters/claude-code/session_start.py)이 check 를 돌려 구조점검기록.jsonl 에 남기고,
찾은 것이 있으면 사용자께 알리라는 글을 AI 에게 넘긴다 — AI 가 사용자께 알린 뒤 `told` 를 적을 때까지는 주기 안이어도 세션마다 다시 넘긴다. 찾은 것이 없으면 알리지 않는다.
판단이 남는 것: 길다고 곧 나쁜 구조는 아니다 · 어디를 어떻게 나눌지와 이번에 다듬을지는 AI 가 제안하고 사용자가 정한다(기계는 후보만 댄다).
shortcut: 이름이 알맞은지 · 한 파일이 여러 일을 맡는지는 보지 못하며 파이썬이 아닌 파일은 함수 길이를 못 잰다 · 중복은 글자가 똑같은 줄만 잡아 이름만 다른 복사는 놓친다 · 불러오기는 파이썬 맨 위 줄과 JS 상대 경로만 읽는다, 고칠 때 = 놓친 뭉개짐이 실제로 나올 때.
K4(REQ-H07-102 ·  통제 요구): `told` 는 알렸다는 말만으로 알림을 마친 것으로 적지 않는다 — 사용자께 간 최근 답(앞답기록.jsonl)이나 이 답에 찾은 곳의 파일 이름이 보여야 「알림 마침」(told)이 되고,
보이지 않으면 「알렸다는 말씀」(told_claim)만 남기고 답 끝 훅이 첫 답을 한 번 되돌린다(hook_reasons · 다시 쓴 답에 이름이 보이면 알림을 마친 것으로 기록). 마치지 못한 알림은 세션마다 다시 넘긴다.
shortcut: 알렸는지는 알림에 보인 찾은 곳의 파일 이름이 답에 글자로 있는지만 본다(이름만 늘어놓고 쉬운 설명이 없어도 지나감 · 쉬운 말인지는 사용자가 봄), 고칠 때 = 그런 답이 실측될 때.
시험 = adapters/claude-code/test_final_g5.py.
"""
import argparse
import ast
import datetime
import json
import os
import re
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
LOG = "구조점검기록.jsonl"
FILE_LINES = 400
FUNC_LINES = 80
DUP_LINES = 8  # 의미 있는 줄이 이만큼 이어서 똑같으면 같은 코드의 되풀이
DUP_CHARS = 160  # 그 줄들의 글자 합이 이보다 적으면(짧은 틀 코드) 세지 않는다
DEFAULT_DAYS = 7
SHOW_MAX = 10
PERIOD = re.compile(r"구조\s*점검\s*주기\s*[:：]\s*(\d+)\s*일")
EXTRA_SKIP = ("node_modules", "__pycache__", "venv", "승인본", "dist", "build", "target")
FILE_LIMIT = 3000  # 보는 파일 수 상한(큰 폴더에서 세션 시작이 늘어지지 않게)


def code_exts():
    try:
        from protect_guard import KNOWN_CODE_EXTS
        return tuple(KNOWN_CODE_EXTS)
    except ImportError as _err:  # 같은 목록을 못 불러오면 흔한 확장자만으로 센다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("structure_check:code_exts", _err)
        return (".py", ".js", ".ts", ".html", ".css")


def period_days(project):
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8", errors="replace") as f:
            m = PERIOD.search(f.read())
        if m and int(m.group(1)) > 0:
            return int(m.group(1))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("structure_check:period_days", _err, project)
        pass  # 설계계획.md 를 못 읽으면 기본 점검 주기(DEFAULT_DAYS)를 쓴다
    return DEFAULT_DAYS


def code_files(project):
    fw = os.path.normcase(os.path.realpath(FRAMEWORK))
    exts, out = code_exts(), []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in EXTRA_SKIP and os.path.normcase(os.path.realpath(os.path.join(root, d))) != fw]
        out += [os.path.join(root, n) for n in files if os.path.splitext(n)[1].lower() in exts]
        if len(out) > FILE_LIMIT:
            break
    return out[:FILE_LIMIT]


def size_check(texts, project):
    """줄 수: 파일 · 함수가 너무 길다."""
    found = []
    for rel, text in texts.items():
        lines = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
        if lines > FILE_LINES:
            found.append({"file": rel, "kind": "파일", "size": lines})
        if rel.endswith(".py"):
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError) as _err:  # 문법이 깨진 파일은 함수 길이를 세지 못하므로 오류기록에 남기고 건너뛴다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
                error_log.note_broken("structure_check:size_check", _err, project)
                continue  # 파이썬 문법으로 읽히지 않는 파일은 구조 점검에서 건너뛴다(함수 · 클래스 수를 셀 수 없음) · 파일 크기 점검은 위에서 이미 끝났다
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno and n.end_lineno - n.lineno + 1 > FUNC_LINES:
                    found.append({"file": rel, "kind": "함수", "name": n.name, "size": n.end_lineno - n.lineno + 1})
    return found


def _significant(text):
    """중복을 볼 줄 → [(줄 번호, 앞뒤 공백을 뺀 글)]: 빈 줄 · 주석만 있는 줄 · 짧은 줄(괄호 · else 같은 것)은 뺀다."""
    return [(n, s) for n, s in ((n, line.strip()) for n, line in enumerate(text.splitlines(), 1)) if len(s) > 3 and not s.startswith(("#", "//", "*", "/*", "<!--"))]


def dup_check(texts, project):
    """같은 코드 반복: 의미 있는 줄 DUP_LINES 개가 이어서 두 곳 이상에 똑같이 있고(글자 합 DUP_CHARS 이상) 시험 파일이 아니면 한 묶음으로 센다. 파일 묶음마다 한 줄."""
    import testpath
    seen = {}
    for rel, text in texts.items():
        if testpath.is_test_file(rel, project):
            continue  # 시험 파일은 같은 준비 코드를 되풀이하는 것이 자연스럽다
        sig = _significant(text)
        for i in range(len(sig) - DUP_LINES + 1):
            body = "\n".join(s for _, s in sig[i:i + DUP_LINES])
            if len(body) >= DUP_CHARS:
                seen.setdefault(body, []).append((rel, sig[i][0]))
    groups = {}
    for places in seen.values():
        if len(places) > 1:
            groups.setdefault(tuple(sorted({r for r, _ in places})), []).append(min(n for _, n in places))
    return [{"file": files[0], "kind": "중복", "size": len(starts) + DUP_LINES - 1, "files": list(files), "line": min(starts)} for files, starts in groups.items()]


def _py_imports(text):
    """파일 맨 위(함수 밖)의 불러오기 이름들. 함수 안의 늦은 불러오기는 일부러 고리를 끊는 데 쓰이므로 세지 않는다."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as _err:  # 문법이 깨진 글은 불러오기 이름을 읽지 못하므로 오류기록에 남기고 빈 목록으로 넘어간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
        error_log.note_broken("structure_check:_py_imports", _err)
        return []  #파이썬 문법으로 읽히지 않는 글은 불러오기 이름이 없는 것으로 본다(빈 목록) · 순환 점검에서 그 파일만 빠진다
    names = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.append(node.module)
    return names


JS_IMPORT = re.compile(r"""(?:require\(\s*|from\s+|import\s+)['"](\.{1,2}/[\w./-]*)['"]""")


def dep_check(texts, project):
    """얽힌 의존: 파일 맨 위 불러오기로 서로를 부르는 고리(둘 이상의 파일이 돌고 돎)를 찾는다. 이름이 겹치는 파일이 여럿이면 어느 것인지 몰라 잇지 않는다."""
    by_stem = {}
    for rel in texts:
        by_stem.setdefault(os.path.splitext(os.path.basename(rel))[0], []).append(rel)
    graph = {rel: set() for rel in texts}
    for rel, text in texts.items():
        if rel.endswith(".py"):
            for name in _py_imports(text):
                tail = name.split(".")[-1]
                hits = [f for f in by_stem.get(tail, []) if f.endswith(".py") and ("/" + f).endswith("/" + name.replace(".", "/") + ".py")]
                if not hits and len(by_stem.get(tail, [])) == 1 and by_stem[tail][0].endswith(".py"):
                    hits = by_stem[tail]
                graph[rel].update(h for h in hits if h != rel)
        else:
            base = os.path.dirname(rel)
            for m in JS_IMPORT.finditer(text):
                target = os.path.normpath(os.path.join(base, m.group(1))).replace(os.sep, "/")
                graph[rel].update(f for f in texts if f != rel and (f == target or os.path.splitext(f)[0] in (target, target + "/index")))
    out = []
    for comp in _cycles(graph):
        files = sorted(comp)
        out.append({"file": files[0], "kind": "의존", "size": len(files), "files": files})
    return out


def _cycles(graph):
    """Tarjan 방법으로 서로 돌고 도는 묶음(크기 2 이상)을 찾는다(고리를 끊는 재귀 없이 · 큰 폴더에서도 깊이 걱정이 없게)."""
    index, low, on, stack, found, counter = {}, {}, set(), [], [], [0]
    for root in graph:
        if root in index:
            continue
        work = [(root, iter(sorted(graph[root])))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on.add(root)
        while work:
            node, it = work[-1]
            advanced = False
            for nxt in it:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(sorted(graph[nxt]))))
                    advanced = True
                    break
                if nxt in on:
                    low[node] = min(low[node], index[nxt])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    x = stack.pop()
                    on.discard(x)
                    comp.append(x)
                    if x == node:
                        break
                if len(comp) > 1:
                    found.append(comp)
    return found


# 점검 종류 표: (이름, 함수). 뭉개짐을 찾는 새 방법은 이 표에 줄 하나로 더한다(요구 H07-101).
CHECKS = (("줄 수", size_check), ("같은 코드 반복", dup_check), ("얽힌 의존", dep_check))


def scan(project):
    """찾은 곳 목록: {"file", "kind"(파일 · 함수 · 중복 · 의존), "size", "name"(함수일 때), "files"(중복 · 의존일 때 관련 파일들)}."""
    texts = {}
    for path in code_files(project):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                texts[os.path.relpath(path, project).replace(os.sep, "/")] = f.read()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("structure_check:scan", _err, project)
            continue  # 못 읽는 파일 하나는 이번 점검에서 뺀다 · 나머지 파일의 점검은 그대로 한다
    found = []
    for _, check in CHECKS:
        found += check(texts, project)
    return sorted(found, key=lambda x: -x["size"])


def rows(project):
    out = []
    try:
        with open(os.path.join(project, LOG), encoding="utf-8") as f:
            for raw in f:
                try:
                    out.append(json.loads(raw))
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("structure_check:rows", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 점검 기록은 없는 것으로 본다(점검을 더 자주 하게 되는 쪽)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("structure_check:rows", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다(점검을 더 자주 하게 되는 쪽)
    return out


def append(project, row):
    with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": datetime.datetime.now().isoformat(timespec="seconds"), **row}, ensure_ascii=False) + "\n")


def last_check(project):
    return next((r for r in reversed(rows(project)) if "findings" in r), None)


def is_due(project, now=None):
    last = last_check(project)
    if last is None:
        return True
    try:
        gap = (now or datetime.datetime.now()) - datetime.datetime.fromisoformat(str(last["at"]))
    except (KeyError, ValueError) as _err:  # 글 · 숫자 · 시각 바꾸기가 안 맞으면 정상 갈림길(고장 아님)
        import error_log  # 잘못 적힌 설정이나 깨진 값은 기본값으로 넘어가되 오류기록에 남긴다(REQ-H07-71)
        error_log.note_broken("structure_check:is_due", _err, project)
        return True  # 마지막 점검 시각을 읽지 못하면 점검할 때가 된 것으로 본다(True · 더 점검하는 쪽)
    return gap >= datetime.timedelta(days=period_days(project))


def pending(project):
    """마지막 점검이 찾은 것이 있는데 그 뒤로 사용자께 알렸다는 기록(told)이 없으면 그 점검 줄."""
    last = last_check(project)
    if last is None or not last["findings"]:
        return None
    later = rows(project)
    after = later[later.index(last) + 1:]
    return None if any(r.get("told") for r in after) else last


def _names(item):
    """이 찾은 곳을 사용자께 알릴 때 답에 보여야 할 파일 이름들(경로 뺀 이름)."""
    files = [item.get("file")] + list(item.get("files") or [])
    return [os.path.basename(str(f)) for f in files if f and len(os.path.basename(str(f))) >= 3]


def unmentioned(last, text):
    """K4(REQ-H07-102): 알림에 보인 찾은 곳(SHOW_MAX 개) 가운데 text(사용자께 간 답) 에 파일 이름이 하나도 보이지 않는 곳의 목록."""
    return [i for i in last["findings"][:SHOW_MAX] if not any(n in (text or "") for n in _names(i))]


def recent_answers(project, count=5):
    """사용자께 간 최근 AI 답들(앞답기록.jsonl 의 끝 count 줄 · 말씀 바로 앞의 답이라 사용자가 본 글이다)."""
    out = []
    try:
        with open(os.path.join(project, "앞답기록.jsonl"), encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    row = json.loads(raw)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("structure_check:recent_answers", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 앞 답은 점검 글감에서 뺀다
                if isinstance(row, dict) and isinstance(row.get("앞 답"), str):
                    out.append(row["앞 답"])
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("structure_check:recent_answers", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 앞 답만 돌려준다
    return out[-count:]


def claimed(project):
    """알렸다고 적었는데(told_claim) 아직 답에서 확인하지 못한 점검 줄(없으면 None)."""
    last = pending(project)
    if last is None:
        return None
    later = rows(project)
    return last if any(r.get("told_claim") for r in later[later.index(last) + 1:]) else None


def hook_reasons(answer, project, active, dry=False):
    """K4(REQ-H07-102 ·  통제 요구): 사용자께 알렸다고 적은 구조 점검 결과가 사용자께 가는 이 답(또는 최근 답)에 정말 보이는지 대조한다.
    보이면 알림을 마친 것으로 기록하고(dry 가 아닐 때), 이 답이 첫 답이고 보이지 않으면 되돌릴 까닭을 돌려준다(되돌려 다시 쓴 답은 되돌리지 않는다)."""
    last = claimed(project)
    if last is None:
        return []
    text = (answer or "") + "\n" + "\n".join(recent_answers(project))
    if not unmentioned(last, text):
        if not dry:
            append(project, {"told": True, "확인": "답에 파일 이름이 보임"})
        return []
    if active:
        return []
    return ["구조를 다듬을 곳을 사용자께 알렸다고 남겼는데, 사용자께 가는 답에 그 내용이 보이지 않습니다(" + " · ".join(i.get("file") or " · ".join(i.get("files") or [])[:60] for i in unmentioned(last, text)[:3])
            + "). 사용자께 쉬운 말로 어디가 왜 길어졌거나 얽혔는지, 나누면 무엇이 쉬워지는지를 파일 이름과 함께 알리고, 이번에 다듬을지 정하시게 하십시오. 이 답에 그 내용을 쓰면 알림을 마친 것으로 기록합니다."]


def describe(item):
    if item["kind"] == "중복":
        where = " · ".join(item["files"][:4]) + (f" 외 {len(item['files']) - 4}개" if len(item["files"]) > 4 else "")
        return (f"- {where}: 같은 코드가 {item['size']}줄가량 되풀이됩니다({item['file']} {item.get('line', '')}줄 부근부터 · 한 곳을 고치면 다른 곳을 빠뜨리기 쉽습니다 · 한 곳으로 모으면 고칠 곳이 줄어듭니다)")
    if item["kind"] == "의존":
        return f"- {' → '.join(item['files'])} 가 서로를 불러 고리가 됩니다({item['size']}개 파일 · 하나를 고치면 다른 것이 깨지기 쉽습니다 · 공통 부분을 따로 빼면 풀립니다)"
    if item["kind"] == "파일":
        return f"- {item['file']}: 한 파일이 {item['size']}줄입니다({FILE_LINES}줄을 넘으면 한 파일이 너무 많은 일을 맡기 쉽습니다)"
    return f"- {item['file']} 의 함수 {item['name']}: {item['size']}줄입니다({FUNC_LINES}줄을 넘으면 읽고 고치기 어려워집니다)"


def run_check(project):
    found = scan(project)
    append(project, {"findings": found})
    return found


def notice(project):
    """세션 시작 훅이 부른다: 때가 되었으면 점검하고, 사용자께 아직 알리지 않은 찾은 것이 있으면 알림 글(없으면 빈 글)."""
    if is_due(project):
        run_check(project)
    last = pending(project)
    if last is None:
        return ""
    items = last["findings"]
    lines = [describe(i) for i in items[:SHOW_MAX]] + ([f"- 그 밖에 {len(items) - SHOW_MAX}곳"] if len(items) > SHOW_MAX else [])
    return ("구조 다듬기 알림(" + str(period_days(project)) + "일마다 찾습니다): 구조가 뭉개지기 전에 다듬을 곳을 찾았습니다.\n" + "\n".join(lines) +
            "\n사용자께 쉬운 말로 알립니다(어디가 왜 길어졌는지 · 나누면 무엇이 쉬워지는지). 이번에 다듬을지는 사용자가 정하고, 다듬기로 하면 작업 계획의 「다듬기」 단계 작업으로 세웁니다. "
            "알린 뒤에는 `python <프레임워크 폴더>/core/structure_check.py told` 를 불러 알렸다고 남깁니다(사용자께 가는 답에 위 파일 이름이 보여야 알린 것으로 인정하고, 그 전에는 세션마다 다시 알립니다).")


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    top = argparse.ArgumentParser(prog="structure_check.py")
    top.add_argument("cmd", choices=("check", "told", "status"))
    top.add_argument("--project", default=os.path.dirname(FRAMEWORK))
    a = top.parse_args(argv)
    if a.cmd == "check":
        found = run_check(a.project)
        print("구조를 다듬을 곳을 찾지 못했습니다." if not found else "구조를 다듬을 곳:\n" + "\n".join(describe(i) for i in found[:SHOW_MAX]))
        return 0
    if a.cmd == "told":
        last = pending(a.project)
        if last is None:
            print("알리지 않은 점검 결과가 없습니다.")
            return 0
        if not unmentioned(last, "\n".join(recent_answers(a.project))):  # K4(REQ-H07-102): 사용자가 본 앞 답에 찾은 곳이 이미 보이면 알린 것으로 적는다
            append(a.project, {"told": True, "확인": "앞 답에 파일 이름이 보임"})
            print("사용자께 알렸다고 남겼습니다. 다음 점검 때까지 다시 알리지 않습니다.")
            return 0
        append(a.project, {"told_claim": True})  # K4: 알렸다는 말만으로는 알린 것으로 치지 않는다 — 사용자께 가는 답에 찾은 곳이 보이는지 답을 끝낼 때(answer_hook) 대조한다
        print("알렸다는 말씀은 적었지만 사용자께 간 답에서 찾은 곳(" + " · ".join(i.get("file") or " · ".join(i.get("files") or [])[:60] for i in unmentioned(last, "")[:3])
              + ")의 이름을 아직 찾지 못했습니다. 이 답에 쉬운 말로 알려 쓰십시오 — 답을 끝낼 때 확인해 알림을 마친 것으로 기록합니다(알리지 않고 끝내면 되돌려지고 다음 세션에 다시 알립니다).")
        return 0
    last = last_check(a.project)
    print("아직 점검한 적이 없습니다." if last is None else f"마지막 점검: {last['at']} · 찾은 곳 {len(last['findings'])}곳 · 주기 {period_days(a.project)}일 · 때가 됨: {'예' if is_due(a.project) else '아니오'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
