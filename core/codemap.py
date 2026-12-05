"""코드베이스 지도(2회차 T2-B061 REQ-H07-66 · 마감 리뷰 1 로 파이썬 밖까지 넓힘): 프로젝트 안 코드 파일의 상대 경로와 맨 위 이름 목록을 만든다.

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/session_start.py(세션 시작) · core/progress.py(`task <T-n> 진행 중` — 코드 작업을 시작할 때).
시험 = adapters/claude-code/test_round2_close2.py 의 CodebaseMap · core/test_round2_d10.py 의 CodebaseMap.
"""
import ast
import os
import re

SKIP_DIRS = {"__pycache__", "node_modules", "venv", "site-packages"}  # 숨은 폴더(.으로 시작)와 프레임워크 폴더도 건너뛴다
MAP_FILES = 40  # 지도에 싣는 파일 수 상한
MAP_NAMES = 8  # 파일마다 싣는 이름 수 상한
MAP_SCAN = 500  # 훑는 코드 파일 수 상한(큰 폴더가 세션 시작을 느리게 하지 않게)
EXTS = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".htm", ".css")

JS_DECL = re.compile(r"^(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\*?\s+([A-Za-z_$][\w$]*)|class\s+([A-Za-z_$][\w$]*)|"
                     r"(?:interface|type|enum)\s+([A-Za-z_$][\w$]*)|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>)", re.M)
HTML_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
HTML_ID = re.compile(r"""\bid\s*=\s*["']([^"']+)["']""", re.I)
CSS_SELECTOR = re.compile(r"^([.#][\w-]+(?:\s*,\s*[.#][\w-]+)*)\s*\{", re.M)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as _err:  # 파일을 못 읽으면 None(읽지 못함)을 돌려준다 · top_names 가 그 파일의 이름 목록을 못 만들어 지도에서 이름이 빠진다(지도는 읽기 편의용이라 막지 않는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("codemap:_read", _err)
        return None


# shortcut: 파이썬은 맨 위 def · class 이름, js · ts 는 줄 머리에서 시작하는 function · class · interface · type · enum · 화살표 함수 상수 이름, html 은 제목과 id, css 는 줄 머리 선택자(클래스 · id)만 싣고 · 안쪽 메서드 · 인자 · 하는 일 설명과 줄 머리가 아닌 선언(들여쓴 선언 · 한 줄에 여럿)은 싣지 않는다 · 파일 40개 · 이름 파일마다 8개 · 훑기 500개를 넘으면 줄임, 고칠 때 = 지도가 비어 아쉬운 언어가 실제로 나올 때
def top_names(path):
    """코드 파일 맨 위 이름들. 읽거나 해석하지 못하면 None."""
    ext = os.path.splitext(path)[1].lower()
    text = _read(path)
    if text is None:
        return None
    if ext == ".py":
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError) as _err:  # 파이썬 문법으로 해석되지 않는 파일은 오류기록에 남기고 None(해석하지 못함)을 돌려준다 · 지도에서 그 파일의 이름이 빠진다(위 shortcut 의 한계)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
            error_log.note_broken("codemap:top_names", _err)
            return None
        return [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    if ext in (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"):
        return [next(g for g in m.groups() if g) for m in JS_DECL.finditer(text)]
    if ext in (".html", ".htm"):
        title = HTML_TITLE.search(text)
        names = [re.sub(r"\s+", " ", title.group(1)).strip()] if title and title.group(1).strip() else []
        return names + list(dict.fromkeys(HTML_ID.findall(text)))
    if ext == ".css":
        return list(dict.fromkeys(s.strip() for m in CSS_SELECTOR.finditer(text) for s in m.group(1).split(",")))
    return None


def build(project, framework):
    """프로젝트의 코드 파일 지도: 파일 상대 경로와 맨 위 이름 줄들. 코드 파일이 없으면 None."""
    skip = os.path.normcase(os.path.realpath(framework))
    found = []
    for root, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS and os.path.normcase(os.path.realpath(os.path.join(root, d))) != skip)
        found += [os.path.join(root, f) for f in sorted(files) if f.lower().endswith(EXTS)]
        if len(found) >= MAP_SCAN:
            break
    if not found:
        return None
    lines = []
    for path in found[:MAP_FILES]:
        names = top_names(path)
        rel = os.path.relpath(path, project).replace(os.sep, "/")
        if not names:
            lines.append(rel)
        else:
            more = f" … 외 {len(names) - MAP_NAMES}개" if len(names) > MAP_NAMES else ""
            lines.append(f"{rel}: " + ", ".join(names[:MAP_NAMES]) + more)
    if len(found) > MAP_FILES:
        lines.append(f"… 외 {len(found) - MAP_FILES}개" + ("이상" if len(found) >= MAP_SCAN else "") + " 파일")
    return lines


HEADER = "코드베이스 지도(이미 있는 함수 · 클래스 — 새로 만들기 전에 여기서 먼저 찾아 씁니다):"
