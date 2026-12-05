"""4회차 F3b T4-B062 REQ-H07-71 · 72 · 73 — 오류를 조용히 삼키는 코드 · 속이 빈 구현 · 지름길 표시(꼴과 목록).

- 71(강제할 만함): 파이썬 파일을 쓰거나 고칠 때(훅 연결 = adapters/claude-code/hook.py) 아래를 찾아 막지 않고 알린다.
  ① 오류를 받고 아무 설명 없이 넘기거나(pass · continue) 빈 값 · 참 같은 값을 돌려주는 것(설명 = 같은 줄이나 다음 줄의 `#` 글) ② 본문이 pass · ... · NotImplementedError 뿐인 함수.
  「그럴듯하게 꾸민 대체 결과」 가운데 ①의 한 꼴(오류 가지에서 꾸민 값을 돌려줌)만 기계가 본다. 나머지는 지침과 작은 AI 판정 몫이다.
- 72(꼴): 지름길 표시 = `shortcut: <한계>, <언제 고칠지>`. 한계 뒤에 쉼표나 줄표로 이은 「고칠 때」 칸이 있는지 본다(뜻이 맞는지는 못 봄).
- 73(목록): `python code_honesty.py shortcuts --root <폴더>` 가 폴더 안 .py 파일의 지름길 표시를 모두 모아 보인다(빚 목록).
  `python code_honesty.py check <파일…>` 은 71 · 72 에 걸리는 것이 있으면 종료 코드 1.
F19: 파이썬 밖 언어(.js · .ts · .html · .sh · .go · .java …)도 같은 기술(언어 규칙 표 LANG_RULES 한 줄 = 규칙 하나)로 본다. 지름길 표시는 `//` · `/* */` · `<!-- -->` · `#` 주석 꼴을 모두 읽고,
  목록(shortcuts)과 check 는 CODE_EXTS 의 파일을 모은다. 오류를 삼키는 꼴 · 속이 빈 구현은 언어마다 표의 줄로 더한다(규칙이 늘면 줄만 늘어난다).
시험 = adapters/claude-code/test_round4_f3b.py · test_final_f19.py.
"""
import argparse
import ast
import os
import re
import sys

FRAMEWORK = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SKIP_DIRS = {".git", "node_modules", "__pycache__", "증거", "승인본"}
# 한 줄짜리 · 다음 줄 설명이 없는 오류 삼킴: `except …:` 다음에 pass · continue · 값만 돌려주기 · 설명(#)은 같은 줄에도 다음 줄에도 없음
SWALLOW = re.compile(r"^[ \t]*except\b[^\n#]*:[ \t]*(?:\n[ \t]*)?(?:pass|continue|\.\.\.|return(?:[ \t]+(?:True|False|None|\"[^\"\n]*\"|'[^'\n]*'|\[\]|\{\}|\(\)|-?\d+))?)[ \t]*(?:\n|$)", re.M)
MARK = re.compile(r"shortcut" r":[ \t]*(.*)")  # 지름길 표시의 머리 글(이 줄이 스스로 표시로 잡히지 않게 둘로 나눠 적음)
CLOSER = re.compile(r"\s*(?:\*/|-->)\s*$")  # `/* … */` · `<!-- … -->` 로 감싼 지름길 표시의 닫는 글
try:  # 코드 파일 확장자는 protect_guard 한 곳이 정본이다(막는 쪽과 다른 목록을 따로 두지 않는다)
    from protect_guard import KNOWN_CODE_EXTS as CODE_EXTS
except ImportError as _err:  # 같은 목록을 못 불러오면 여기 적은 사본을 쓴다
    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
    error_log.note_broken("code_honesty:module", _err)
    CODE_EXTS = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".htm", ".css", ".java", ".go", ".rs", ".c", ".cpp", ".cs", ".rb", ".php", ".sh", ".ps1")
JS_LIKE = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".htm", ".vue", ".svelte")
BRACE_CATCH = JS_LIKE + (".java", ".kt", ".cs", ".php", ".scala", ".dart", ".swift")
# 언어 규칙 표: (규칙 이름, 확장자들, 정규식, 알림 글). 설명 글(주석)이 중괄호 안에 있으면 비지 않은 것이라 걸리지 않는다.
# shortcut: 줄 안의 꼴만 보고 문자열 · 주석 속 같은 글도 걸리며 파이썬 밖 언어의 꾸민 대체 결과는 빈 값을 돌려주는 가지만 잡는다, 고칠 때 = 그 언어의 구문 분석기를 쓸 수 있을 때
LANG_RULES = (
    ("삼킨 오류", BRACE_CATCH, re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}"),
     "오류를 받고(catch) 안을 비워 둡니다. 일이 멈추지 않아야 하는 자리라면 까닭을 주석으로 적고, 아니면 오류를 올리거나 알립니다"),
    ("삼킨 오류", JS_LIKE, re.compile(r"\.catch\(\s*(?:\(\s*[\w,\s]*\)|\w+)?\s*=>\s*(?:\{\s*\}|null|undefined|\[\]|false|true)\s*\)"),
     "약속(Promise)의 오류를 받고 아무것도 하지 않거나 빈 값을 돌려줍니다. 까닭을 주석으로 적거나 오류를 알립니다"),
    ("꾸민 대체 결과", BRACE_CATCH, re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*return\b[^;{}\n]{0,30};?\s*\}"),
     "오류가 나면 빈 값이나 참 같은 값을 돌려주어 일이 된 것처럼 보이게 합니다. 오류를 알리거나 까닭을 주석으로 적습니다"),
    ("속 빈 구현", JS_LIKE + (".java", ".kt", ".cs", ".php"), re.compile(r"\bfunction\s+(\w+)\s*\([^)]*\)\s*\{\s*\}"),
     "본문이 빈 함수입니다. 만들지 못한 것이면 비워 두지 말고 오류를 올리고 shortcut 표시나 작업 목록에 남깁니다"),
    ("속 빈 구현", JS_LIKE, re.compile(r"\bfunction\s+(\w+)\s*\([^)]*\)\s*\{\s*throw\s+new\s+Error\(\s*[\"'`](?:not implemented|todo|미구현)[^)]*\)\s*;?\s*\}", re.I),
     "본문이 「구현 안 됨」 오류뿐인 함수입니다. 만든 척하지 않게 shortcut 표시나 작업 목록에 남깁니다"),
    ("삼킨 오류", (".sh", ".bash"), re.compile(r"\|\|\s*true\b"),
     "실패해도 `|| true` 로 지나갑니다. 실패를 알아야 하는 명령이면 지우고, 아니면 까닭을 주석으로 적습니다"),
    ("삼킨 오류", (".go",), re.compile(r"\b_\s*=\s*err\b|\bif\s+err\s*!=\s*nil\s*\{\s*\}"),
     "오류(err)를 받고 버립니다. 처리하거나 까닭을 주석으로 적습니다"),
    ("삼킨 오류", (".rb",), re.compile(r"\brescue\b[^\n#]*\n\s*(?:nil|end)\b"),
     "오류를 받고(rescue) 아무것도 하지 않습니다. 까닭을 주석으로 적거나 오류를 알립니다"),
)
# 「언제 고칠지」 낱말: 고칠 · 다시 볼 · 언제 · 때 · 회차 · U09 같은 계획 번호 · 나올 · 생길
WHEN = re.compile(r"고칠|고친|다시 ?(?:본|볼|봄|봅)|언제|때|회차|[A-Z]\d{2}|나오면|나올|생길|이후|까지|조건")
SEP = re.compile(r"[,，—]|(?: · )")


def swallowed(text):
    """조용히 삼키는 오류 가지의 (줄 번호, 글) 목록. 설명 글(#)이 있으면 삼킨 것이 아니다."""
    out = []
    for m in SWALLOW.finditer(text):
        shown = m.group(0).strip("\n")
        if "#" in shown:
            continue
        out.append((text.count("\n", 0, m.start()) + 1, " ".join(shown.split())))
    return out


def hollow(text):
    """본문이 pass · ... · NotImplementedError 뿐인 함수의 (줄 번호, 이름) 목록. 추상 메서드 · 프로토콜 틀은 뺀다."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as _err:  # 조각(고치기 일부)은 구문 틀이 안 맞을 수 있다: 이 검사는 완결된 글에서만
        # 검사하지 못한 것이 「찾은 것 없음」 으로 보이지 않게 표준 오류로 알린다(REQ-H07-71 · 판정 2026-11-21) · 고치기 조각마다 오류기록이 쌓이지 않게 오류기록에는 남기지 않는다
        print(f"code_honesty: 파이썬 문법으로 읽히지 않아({type(_err).__name__} · {getattr(_err, 'lineno', '?')}번째 줄) 본문 없는 함수를 검사하지 못했습니다", file=sys.stderr)
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if any("abstract" in ast.dump(d) or "overload" in ast.dump(d) for d in node.decorator_list):
            continue
        body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str))]
        empty = all(isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
                    or (isinstance(s, ast.Raise) and "NotImplementedError" in ast.dump(s)) for s in body)
        if empty:
            out.append((node.lineno, node.name))
    return out


def marks(text):
    """지름길 표시 목록 [{줄, 한계, 고칠 때, 꼴이 맞음}]. 줄 하나에서 지름길 표시 머리 뒤의 글을 한계 · 고칠 때로 나눈다(마지막 쉼표 · 줄표 기준)."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        m = MARK.search(line)
        if not m:
            continue
        body = CLOSER.sub("", m.group(1).strip()).strip().rstrip('"\'')
        parts = [p for p in re.split(r"[,，—]", body) if p.strip()]
        limit = ", ".join(parts[:-1]).strip() if len(parts) > 1 else body
        when = parts[-1].strip() if len(parts) > 1 else ""
        ok = len(parts) > 1 and bool(WHEN.search(when)) or bool(re.search(r"고칠 때\s*[=:]", body))
        out.append({"줄": n, "한계": limit or body, "고칠 때": when, "꼴이 맞음": ok})
    return out


def findings(text, path=""):
    """쓰거나 고친 글에서 찾은 것 → 알림 글 목록(없으면 빈 목록)."""
    return [why for _, _, why in issues(text, path)]


def is_python(path):
    return not path or path.lower().endswith(".py")


def issues(text, path=""):
    """쓰거나 고친 글에서 찾은 것 → [(줄 번호, 규칙 이름, 알림 글)] (없으면 빈 목록). path 의 확장자로 언어를 고른다(비우면 파이썬)."""
    out = []
    if is_python(path):
        for n, shown in swallowed(text):
            out.append((n, "삼킨 오류", f"{n}번째 줄 부근 「{shown[:60]}」: 오류를 받고 아무 설명 없이 넘기거나 꾸민 값을 돌려줍니다(오류를 조용히 삼키는 코드). "
                        "오류가 나도 일이 멈추지 않아야 하는 자리라면 까닭을 같은 줄이나 다음 줄에 `#` 글로 적고, 아니면 오류를 올리거나 알립니다"))
        for n, name in hollow(text):
            out.append((n, "속 빈 구현", f"{n}번째 줄의 함수 「{name}」: 본문이 비어 있습니다(속이 빈 구현). 만들지 못한 것이면 비워 두지 말고 만든 척하지 않게 오류를 올리고 shortcut 표시나 작업 목록에 남깁니다"))
    else:
        ext = os.path.splitext(path.lower())[1]
        for rule, exts, rx, why in LANG_RULES:
            if ext in exts:
                for m in rx.finditer(text):
                    n = text.count("\n", 0, m.start()) + 1
                    out.append((n, rule, f"{n}번째 줄 부근 「{' '.join(m.group(0).split())[:60]}」({rule}): {why}"))
    for m in marks(text):
        if not m["꼴이 맞음"]:
            out.append((m["줄"], "지름길 표시", f"{m['줄']}번째 줄의 지름길 표시: 한계는 있는데 고칠 때가 없습니다. `shortcut: <한계>, <언제 고칠지>` 꼴로 고칠 때(예: 「…이 나올 때」 · 「3회차에」)를 적습니다"))
    return sorted(out)


def decide_file(tool, tool_input):
    """파일 도구 입력 → ("allow", 알림 글) (막지 않음 · 강제할 만함). 코드 파일(CODE_EXTS)이 아니면 지나간다."""
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str) or not path.lower().endswith(tuple(CODE_EXTS)):
        return "allow", ""
    chunks = [tool_input.get(k) for k in ("content", "new_string", "new_str")]
    chunks += [e.get("new_string") for e in (tool_input.get("edits") or []) if isinstance(e, dict)]
    found = []
    for text in chunks:
        if isinstance(text, str):
            found += findings(text, path)
    if not found:
        return "allow", ""
    return "allow", ("알림: 방금 쓴 코드에서 정직하지 못할 수 있는 것을 찾았습니다(막지는 않았습니다).\n- " + "\n- ".join(found[:5]) +
                     "\n확인한 뒤 고치거나, 그대로 두려면 까닭을 코드에 적습니다. 낱말 꼴만 본 것이라 놓친 곳이 있을 수 있습니다.")


def _code_files(root):
    """폴더 안 코드 파일(CODE_EXTS · .py 만이 아니라 .js · .html 같은 다른 확장자도) — 요구 H07-73 목록이 파이썬 프로젝트에서만 참이 되지 않게."""
    if os.path.isfile(root):
        yield root
        return
    inside = os.path.normcase(os.path.realpath(root)).startswith(FRAMEWORK + os.sep) or os.path.normcase(os.path.realpath(root)) == FRAMEWORK
    for dirpath, dirs, names in os.walk(root):
        # 프로젝트 안에 설치된 프레임워크 폴더는 이 프로젝트의 빚이 아니라서 빼고 센다(프레임워크 폴더에서 직접 부르면 센다)
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and (inside or os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) != FRAMEWORK)]
        for n in sorted(names):
            if n.lower().endswith(tuple(CODE_EXTS)):
                yield os.path.join(dirpath, n)


def _read(path):
    """파일 글. 읽지 못하면 OSError · UnicodeError 를 올린다(읽지 못한 파일이 「지적 없음」 으로 지나가지 않게 부르는 쪽이 알린다)."""
    for enc in ("utf-8-sig", "cp949"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except UnicodeError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("code_honesty:_read", _err)
            continue  # 이 글자 방식으로 안 읽히면 다음 방식(cp949)으로 읽어 본다
    raise UnicodeError(f"{path} 을 읽을 수 있는 글자 방식(utf-8 · cp949)이 없습니다")


def main(argv=None):
    for s in (sys.stdout, sys.stderr):  # 설치한 꼴에서는 출력 글자 방식이 기본값(cp949)이라 UTF-8 로 맞춘다
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="code_honesty.py")
    ap.add_argument("cmd", choices=("shortcuts", "check"))
    ap.add_argument("files", nargs="*")
    ap.add_argument("--root")
    ap.add_argument("--project")
    a = ap.parse_args(argv)
    if a.cmd == "shortcuts":
        root = a.root or a.project or "."
        rows, unread = [], []
        for f in _code_files(root):
            try:
                rows += [(f, m) for m in marks(_read(f))]
            except (OSError, UnicodeError) as e:  # 못 읽은 파일은 따로 모아 알린다
                unread.append(f"{f}({type(e).__name__})")
        print(f"지름길 {len(rows)} 개({root})")
        if unread:
            print(f"읽지 못해 세지 못한 파일 {len(unread)}개: {' · '.join(unread[:5])}")
        for f, m in rows:
            print(f"- {os.path.relpath(f, root) if os.path.isdir(root) else f}:{m['줄']} 한계 = {m['한계'][:90]} / 고칠 때 = {m['고칠 때'][:60] or '(없음)'}")
        lacking = sum(1 for _, m in rows if not m["꼴이 맞음"])
        print(f"고칠 때가 없는 것 {lacking}")
        return 0
    bad = 0
    for target in a.files:
        for f in _code_files(target):
            try:
                text = _read(f)
            except (OSError, UnicodeError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
                bad += 1
                print(f"{f}: 읽지 못해 검사하지 못했습니다({type(e).__name__}) — 검사하지 않은 파일을 깨끗하다고 세지 않습니다")
                continue
            for line in findings(text, f):
                bad += 1
                print(f"{f}: {line}")
    print(f"찾은 것 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
