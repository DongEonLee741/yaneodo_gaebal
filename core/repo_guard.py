"""작업 공간(가지)과 저장 길목의 규칙을 실행 전에 기계가 지킨다(도구에 묶이지 않는 핵심).

T2-B063 REQ-H07-74 ~ 82. 프로젝트가 git 저장소가 아니면 아무것도 막지 않는다. git 이 실패하면 확인할 수 없다고 막는다(secret_guard 와 같음).
- 74 작업 장부(작업장부.csv)가 있는 프로젝트의 기본 판(main · master · project.json 의 default_branch)과 분리된 HEAD 에서는 파일 도구로 프로젝트 파일을 고치지 못하고,
  판을 옮기는 명령(commit · rebase · reset · cherry-pick · pull · revert · am · update-ref · branch -f · push . x:<기본>)도 막는다(실행 기록이 있는 merge 만 지나감 · unblock.json · project.json 은 뺌).
- 한 줄에 판정하는 git 명령(아래 add · commit · merge · push · 판을 옮기는 명령 · 작업 공간 열기)이 있으면 그 줄은 그 git 명령 하나뿐이어야 한다(D3 리뷰 1차 원칙 ①).
  git 별칭(`-c alias.이름=값`)은 막고, 설정한 별칭은 `git config --get alias.이름` 으로 풀어 판정한다(풀 수 없으면 막음 · 위험 명령 막기도 같은 풀린 글을 본다).
  저장 · 합치기 줄의 인자(메시지 값 포함)에 명령 치환(`$( )` · 백틱)이 있으면 섞임으로 막고, 메시지 값이 `"$(cat <<'끝말' … 끝말 )"` 꼴이면 그 heredoc 글을 메시지로 읽는다(D3 리뷰 2차 원칙 ⑥).
  백슬래시를 벗긴 글에서만 git 이 보이면 그 글로 판정한다(원칙 ⑩).
- 75 작업 공간을 여는 명령(git switch -c · checkout -b · branch <새 이름> · worktree add)은 지금 판(HEAD 트리)과 같은 지문의 시험 통과 기록이 가장 최근일 때만 지나간다(작업 장부가 있고 시험 통과 기록이 한 번도 없는 프로젝트의 첫 작업 공간은 기록 없이도 지나간다).
- 77 · 80 · 78 · 79 git commit 은 올린 내용(git write-tree)과 같은 지문의 시험 통과 기록이 가장 최근이고, 올린 변경에 디버그 코드가 없고,
  메시지가 `<작업 번호> <요구 번호> — <한 줄>` 꼴일 때만 지나간다. git add -A · . · --all 과 git commit -a 는 막는다.
- 76 기본 판(분리된 HEAD 포함)에서 git merge <가지> 는 그 가지 끝 저장의 해시와 같은 실행 기록(progress.py run-log 가 그때의 HEAD 해시를 남김)이 있을 때만 지나간다
  (대상이 없는 git merge 는 `@{u}` 로 풀어 판정하고 풀 수 없으면 막음 · rebase 중 분리된 HEAD 는 `.git/rebase-merge/head-name` 의 가지로 판정하고 `git rebase --continue|--abort|--skip` 은 지나감).
- 81 git push 는 내보낼 저장(받을 곳 뒤 낱말이 가리키는 원본 저장마다)의 트리 지문과 같은 시험 통과 기록이 있어야 한다(`--all` · `--mirror` 는 막음 · 허락 · 안전 확인은 danger_guard 의 기본 목록이 받는다 · 82).
시험 통과 기록 = progress.py test-run 이 프로젝트 폴더의 시험실행기록.jsonl 에 남긴 줄(작업 트리와 올린 내용이 같을 때만 「올린 내용」 · 추적 파일에 바뀐 것이 없을 때만 「지금 판」 지문을 채우고,
돌린 명령이 올려 둔 내용의 project.json(`git show :project.json` · 없으면 HEAD · 없으면 작업 트리)의 test_command 와 같을 때만 인정하고,
`git ls-files -v` 에 assume-unchanged · skip-worktree 표지가 있으면 두 지문 칸을 비운다). 이 모듈이 지문 읽기와 기록 읽기를 함께 쓴다.
탈출구 = 프로젝트 폴더 unblock.json {"command": "<막힌 명령 그대로>", "reason": "<말씀 · 날짜>"} (셸 명령만 · 한 번 허락 창).
부르는 곳 = adapters/claude-code/hook.py · core/progress.py · 시험 = adapters/claude-code/test_round2_d3.py.
T2-S02 REQ-H07-74 · 165: 74 의 「작업 장부가 있는 프로젝트」를 「작업 장부가 있거나 지금 단계가 개발 이후인 프로젝트」로 넓혔다(core/stage_guard.py · 시험 = adapters/claude-code/test_round2_s02.py).
"""
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys

from secret_guard import _added, _git
import stage_guard
from shell_words import commands, is_text_only
from unblock import release

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW_NAME = os.path.basename(FRAMEWORK)
TEST_RUN = "시험실행기록.jsonl"
RUN_LOG = "실행기록.jsonl"
LEDGER = "작업장부.csv"
DEFAULT_BRANCHES = ("main", "master")  # project.json 의 default_branch 가 있으면 더해서 본다
KEEP_FILES = ("unblock.json", "project.json", "변경분석.md")  # 74: 허락 기록 파일은 기본 판에서도 고칠 수 있다 · 변경분석.md = 변경 요청으로 멈춘 뒤 다시 시작에 필요한 분석 문서(2회차 D13 상-1 · 기본 판에서 멈추면 쓸 곳이 없어 막다른 길이었음)
import testpath  # noqa: E402  (G6f2: 시험 파일 판정 한 곳)
from testpath import TEST_NAMES, TEST_DIRS  # noqa: E402,F401
DOC_EXT = (".md", ".markdown", ".txt", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".log")  # 코드가 아닌 문서 · 자료 파일은 디버그 검사에서 뺀다
DEBUG_ALWAYS = (("breakpoint(", re.compile(r"\bbreakpoint\s*\(")), ("pdb.set_trace", re.compile(r"\bpdb\.set_trace\b")),
                ("import pdb", re.compile(r"\bimport\s+pdb\b")), ("console.log(", re.compile(r"\bconsole\.log\s*\(")),
                ("debugger;", re.compile(r"\bdebugger\s*;")))
MESSAGE = re.compile(r"^\S+ \S+ — \S")  # `<작업 번호> <요구 번호> — <한 줄>`
SUBST = re.compile(r"\$\(|`")  # 명령 치환(작은따옴표 밖에서만 센다)
# 저장 메시지 값이 `"$(cat <<'끝말' … 끝말 )"` 꼴(안이 cat 과 따옴표 친 heredoc 뿐)이면 그 heredoc 글을 메시지로 읽는다
HEREDOC_MSG = re.compile(r"""(?P<head>(?:^|\s)(?:-[A-Za-z]*m|--message)(?:\s+|=))"\$\(\s*cat\s+<<-?\s*'(?P<tag>\w+)'[ \t]*\r?\n(?P<body>.*?)\r?\n[ \t]*(?P=tag)[ \t]*\r?\n\s*\)\"""", re.S)
# 이 줄이 git commit · merge 로 시작하는가(그럴 때만 메시지 값 속 글을 가려 읽는다 · 다른 명령의 -m 값은 가리지 않는다)
LEAD_GIT = re.compile(r"""^\s*(?:[A-Za-z_]\w*=\S*\s+)*git\s+(?:-\S+\s+(?:"[^"]*"\s+|'[^']*'\s+|[^-\s]\S*\s+)?)*(?:commit|merge)\b""")  # -C "공백 든 경로" 같은 따옴표 값도 한 낱말로(2회차 마감 2회째: 공백 경로의 git -C 가 메시지를 가려 읽지 못해 잘못 막힘)
# 저장 메시지 값(-m · --message): 따옴표 속 괄호 · 이음 기호에 명령 나누기가 깨지지 않게 값만 MSG 로 바꿔 읽는다
MSG_OPT = re.compile(r"""(?P<head>(?:^|\s)(?:-[A-Za-z]*m|--message)(?:\s+|=))(?P<val>"(?:[^"\\]|\\.)*"|'[^']*'|[^\s"']+)""")
GLOBAL_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
COMMIT_VALUE_SHORT = "mFCct"
COMMIT_VALUE_LONG = {"--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author", "--date", "--cleanup",
                     "--fixup", "--squash", "--trailer", "--pathspec-from-file"}
MERGE_VALUE_OPTS = {"-m", "-F", "-s", "-X", "-S", "--message", "--file", "--strategy", "--strategy-option"}
BRANCH_NOT_CREATING = {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-l", "--list", "-a", "--all", "-r", "--remotes", "-v", "-vv",
                       "--verbose", "--show-current", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--unset-upstream",
                       "--set-upstream-to", "-u", "--edit-description", "-h", "--help"}
MOVERS = ("commit", "rebase", "reset", "cherry-pick", "pull", "revert", "am", "update-ref")  # 기본 판의 끝을 옮기는 하위 명령
JUDGED_SUBS = ("add", "merge", "push") + MOVERS  # 한 줄에 하나만 부르게 하는 하위 명령(작업 공간 열기 · branch -f 도 더해 본다)
# git 이 아는 하위 명령(이 이름 밖은 별칭이거나 git 밖 프로그램이라 풀어 보고 못 풀면 막는다)
KNOWN_GIT = frozenset("""add am annotate apply archive bisect blame branch bundle cat-file check-attr check-ignore check-ref-format checkout
checkout-index cherry cherry-pick citool clean clone column commit commit-graph commit-tree config count-objects credential describe diff diff-files
diff-index diff-tree difftool fast-export fast-import fetch fetch-pack filter-branch fmt-merge-msg for-each-ref for-each-repo format-patch fsck gc
get-tar-commit-id grep gui hash-object help hook index-pack init interpret-trailers lfs log ls-files ls-remote ls-tree mailinfo mailsplit maintenance
merge merge-base merge-file merge-index merge-tree mergetool mktag mktree mv name-rev notes pack-objects pack-refs patch-id prune prune-packed pull
push range-diff read-tree rebase receive-pack reflog remote repack replace request-pull rerere reset restore rev-list rev-parse revert rm scalar
send-email shortlog show show-branch show-index show-ref sparse-checkout stash status stripspace submodule switch symbolic-ref tag unpack-file
stage unpack-objects update-index update-ref update-server-info upload-pack var verify-commit verify-pack verify-tag version whatchanged worktree
write-tree""".split())
PUSH_VALUE_OPTS = {"--repo", "-o", "--push-option", "--receive-pack", "--exec"}
FORCE_FLAGS = {"-f", "--force"}
GIT_FAIL = "작업 공간과 저장 규칙을 확인하는 git 명령이 실패해서 확인할 수 없습니다."


# ── 지문 · 기록 읽기 (progress.py 도 쓴다) ─────────────────────────────────────────────

def tree_prints(project):
    """(성공 여부, 올린 내용 지문 = git write-tree, 지금 판 지문 = HEAD^{tree} · 저장이 아직 없으면 빈 글)."""
    ok, written = _git(project, "write-tree")
    if not ok:
        return False, "", ""
    if not _git(project, "rev-parse", "--verify", "-q", "HEAD")[0]:
        return True, written.strip(), ""
    ok, head = _git(project, "rev-parse", "HEAD^{tree}")
    return ok, written.strip(), head.strip()


def read_jsonl(project, name):
    path = os.path.join(project, name)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("repo_guard:read_jsonl", _err, project)
                continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
            if isinstance(obj, dict):
                out.append(obj)
    return out


CODE_SUFFIXES = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".java", ".c", ".cc", ".cpp", ".h", ".go", ".rs", ".rb", ".php", ".sh", ".bat", ".ps1", ".cs", ".kt", ".swift", ".html", ".css")


def untracked_code_digest(project):
    """추적하지 않은(무시하지도 않은) 코드 파일(이름 · 내용)의 지문(없으면 빈 글). 큰 파일은 앞 1MB 만 본다.
    저장 막기가 견주는 「올린 내용」 지문과 따로 test-run 기록의 「새 코드 파일」 칸에 적는다(trust.fingerprint_of 가 판정의 낡음을 가릴 때만 합쳐 본다 · 리뷰 2 하-3)."""
    ok, others = _git(project, "ls-files", "--others", "--exclude-standard")
    names = others.splitlines() if ok else []
    h, any_file = hashlib.sha256(), False
    for name in sorted(n for n in names if n.lower().endswith(CODE_SUFFIXES)):
        try:
            with open(os.path.join(project, name), "rb") as f:
                body = f.read(1_000_000)
        except FileNotFoundError:  # K12b2: git 이 센 뒤에 지워진 파일만 건너뛴다 · 권한 오류 같은 다른 읽기 실패는 올려서 지문이 말없이 달라지지 않게 한다
            continue
        any_file = True
        h.update(name.encode("utf-8") + b"\0" + body + b"\0")
    return h.hexdigest() if any_file else ""


def record_prints(project):
    """test-run 이 기록에 남길 지문 → (성공 여부, 올린 내용, 지금 판, 비운 까닭 목록).
    올린 내용 = 작업 트리와 올린 내용이 같을 때만(git diff --quiet) · 지금 판 = 추적 파일에 바뀐 것이 없을 때만(git status --porcelain -uno 가 빔) · 아니면 그 칸을 비우고 까닭을 적는다.
    shortcut: git 이 실패했는지 다른지 가리지 못해 실패도 「다름」으로 보고 칸을 비운다(안전한 쪽) · 추적하지 않는 파일은 시험 결과에 영향을 줄 수 있어도 보지 않는다, 고칠 때 = 그 파일 때문에 낡은 통과 기록이 인정된 일이 실제로 나올 때."""
    ok, written, head = tree_prints(project)
    if not ok:
        return False, "", "", []
    notes = []
    if not _git(project, "diff", "--quiet")[0]:
        written = ""
        notes.append("작업 트리가 올린 내용과 달라서 「올린 내용」 칸을 비웠습니다(올리지 않은 변경이 있음).")
    ok, status = _git(project, "status", "--porcelain", "-uno")
    if not ok or status.strip():
        head = ""
        notes.append("추적하는 파일에 바뀐 것이 있어서 「지금 판」 칸을 비웠습니다(저장하지 않은 변경이 있음).")
    ok, listing = _git(project, "ls-files", "-v")  # 소문자 표지 = assume-unchanged · S = skip-worktree: git 이 작업 트리 변경을 못 보게 가린 파일
    hidden = [line[2:] for line in listing.splitlines() if line[:1].islower() or line[:1] == "S"]
    if not ok or hidden:
        written = head = ""
        notes.append("git 이 변경을 보지 않게 가린 파일(assume-unchanged · skip-worktree)이 있어서 두 지문 칸을 비웠습니다" +
                     (": " + " · ".join(hidden[:3]) if hidden else "(표지를 읽지 못함)") + ".")
    return True, written, head, notes


def head_commit(project):
    """지금 HEAD 저장의 해시 · 저장이 없거나 git 이 실패하면 빈 글(run-log 가 남긴다)."""
    ok, text = _git(project, "rev-parse", "--verify", "-q", "HEAD^{commit}")
    return text.strip() if ok else ""


def branch_tips(project):
    """지금 모든 가지(refs/heads)의 끝 저장 해시 목록(run-log 가 HEAD 해시와 함께 남긴다 · 기본 판에서 작업 공간의 실행 기록을 남기는 흐름을 받는다)."""
    ok, text = _git(project, "for-each-ref", "--format=%(objectname)", "refs/heads")
    return [t for t in text.split() if t] if ok else []


def _project_json(project):
    """저장된(HEAD) project.json → dict · HEAD 에 없으면 작업 트리 것 · 못 읽으면 빈 dict(AI 가 저장하지 않고 바꾼 설정을 믿지 않으려는 것)."""
    ok, text = _git(project, "show", "HEAD:./project.json")
    if not ok:
        try:
            with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
                text = f.read()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("repo_guard:_project_json", _err, project)
            return {}  # 저장된(HEAD) 판도 작업 트리 파일도 못 읽으면 빈 dict 로 본다 — 함수 설명대로 AI 가 저장하지 않고 바꾼 설정을 믿지 않으려는 것(설정이 없는 쪽 = 더 막는 쪽)
    try:
        data = json.loads(text.lstrip("﻿"))
    except ValueError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repo_guard:_project_json", _err, project)
        return {}  # project.json 글이 JSON 이 아니면 빈 dict 로 본다 — 설정이 없는 것이라 시험 명령 · 비용 목록을 믿지 않는 쪽(더 막는 쪽)
    return data if isinstance(data, dict) else {}


def _defaults(project):
    """기본 판 이름들 = main · master · project.json 의 default_branch."""
    extra = _project_json(project).get("default_branch")
    return set(DEFAULT_BRANCHES) | ({extra.strip()} if isinstance(extra, str) and extra.strip() else set())


def _command_of(text):
    try:
        data = json.loads(text.lstrip("﻿"))
    except ValueError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repo_guard:_command_of", _err)
        return ""  # test_command 를 읽을 수 없으면 빈 글이다 — 시험 명령이 없는 것으로 본다
    value = data.get("test_command") if isinstance(data, dict) else None
    return value.strip() if isinstance(value, str) else ""


def expected_test_command(project):
    """시험 통과 기록을 인정하는 기준 명령 = 올려 둔 내용의 project.json(`git show :project.json`) → 없으면 HEAD → 없으면 작업 트리의 test_command · 어디에도 없으면 빈 글
    (올려 둔 내용이 기준이라 test_command 를 바르게 바꾼 저장도 지나가고, 저장하지 않은 바꿈은 올리기 전에는 인정하지 않는다)."""
    for spec in (":./project.json", "HEAD:./project.json"):
        ok, text = _git(project, "show", spec)
        if ok:
            return _command_of(text)
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            return _command_of(f.read())
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repo_guard:expected_test_command", _err, project)
        return ""  # project.json 을 못 읽으면 시험 명령이 없는 것으로 본다(더 막는 쪽 · 시험 기록을 인정하지 않음)


DISCOVERY = re.compile(r"\bdiscover\b|\bpytest\b|py\.test|\bunittest\b|\bnpm\s+(?:run\s+)?test\b|\bjest\b|\bvitest\b|\bmocha\b|\bgo\s+test\b|\bcargo\s+test\b|\bctest\b", re.I)


def _test_files_in(command, project):
    """시험 명령 글 속 낱말 가운데 저장소에 저장된(git 이 아는) 시험 파일의 경로 목록(슬래시 꼴)과, 폴더 이름 낱말 목록."""
    files, dirs = [], []
    for tok in re.split(r"[\s\"'&|;()<>]+", command or ""):
        t = os.path.normpath(tok.replace("\\", "/")).replace("\\", "/") if tok else ""
        if not t or t == "." or t.startswith(("..", "-")) or os.path.isabs(t):
            continue
        full = os.path.join(project, t)
        if os.path.isdir(full):
            dirs.append(t.rstrip("/") + "/")
        elif os.path.isfile(full) and _is_test_file(t, project) and _git(project, "ls-files", "--error-unmatch", "--", t)[0]:
            files.append(t)
    return files, dirs


PYTEST_VALUE_OPTS = {"-k", "-m", "-p", "-c", "-n", "--rootdir", "--deselect", "--ignore", "--maxfail", "--tb"}


def _listed(project, ref):
    """저장소에 저장된(ref 가 None 이면 올려 둔 · 아니면 그 저장의) 파일 경로 목록(슬래시 꼴)."""
    ok, text = _git(project, "ls-files") if ref is None else _git(project, "ls-tree", "-r", "--name-only", ref)
    return [x.strip().replace("\\", "/") for x in text.splitlines() if x.strip()] if ok else []


def _under(path, folder):
    folder = os.path.normpath(folder or ".").replace("\\", "/").strip("/")
    return folder in ("", ".") or path == folder or path.startswith(folder + "/")


def _discovered(command, listed):
    """F5g 중-3: 시험을 찾아 도는 꼴(unittest discover · python -m unittest · pytest)이 덮는 저장된 시험 파일 → (파일 목록, 셀 수 있었는가). 셀 수 없는 꼴(npm test · jest · go test …)이면 ([], False).
    unittest = 시작 폴더(-s · 기본 .) 아래 이름 무늬(-p · 기본 test*.py) · pytest = 적은 폴더(없으면 .) 아래 test_*.py · *_test.py. 이름을 적은 파일은 _test_files_in 이 따로 센다."""
    words = [w.strip("\"'") for w in re.split(r"\s+", command or "") if w]
    low = [w.lower() for w in words]
    if "unittest" in low:
        rest = words[low.index("unittest") + 1:]
        if rest and rest[0] == "discover":
            rest = rest[1:]
        elif rest and not rest[0].startswith("-"):
            return [], True  # 모듈 이름을 적은 꼴 — 이름으로 센다(찾아 돌지 않음)
        start, pattern, i = ".", "test*.py", 0
        while i < len(rest):
            if rest[i] in ("-s", "--start-directory") and i + 1 < len(rest):
                start, i = rest[i + 1], i + 1
            elif rest[i] in ("-p", "--pattern") and i + 1 < len(rest):
                pattern, i = rest[i + 1], i + 1
            elif rest[i] in ("-t", "--top-level-directory") and i + 1 < len(rest):
                i += 1
            i += 1
        return [f for f in listed if f.endswith(".py") and _under(f, start) and fnmatch.fnmatch(f.rsplit("/", 1)[-1], pattern)], True
    for name in ("pytest", "py.test"):
        if name in low:
            rest, args, i = words[low.index(name) + 1:], [], 0
            while i < len(rest):
                if rest[i] in PYTEST_VALUE_OPTS:
                    i += 1
                elif not rest[i].startswith("-"):
                    args.append(rest[i].split("::")[0])
                i += 1
            roots = [a for a in args if not a.endswith(".py")] or ([] if args else ["."])
            return [f for f in listed if f.endswith(".py") and any(_under(f, r) for r in roots) and (fnmatch.fnmatch(f.rsplit("/", 1)[-1], "test_*.py") or fnmatch.fnmatch(f.rsplit("/", 1)[-1], "*_test.py"))], True
    return [], False


UNKNOWN_COVER = "(앞 시험 명령이 찾아 돌던 시험 전부 — 어떤 파일인지 셀 수 없는 명령 꼴입니다)"


# shortcut: 시험 명령 글의 낱말로만 시험 파일을 알아본다(명령이 파일을 만들어 부르거나 환경 변수로 시험을 고르면 못 봄) · 찾아 돌기는 unittest discover · pytest 만 셈(옵션 -k · -m · --ignore 로 좁히는 것은 못 봄) · 셀 수 없는 앞 명령(npm test · jest 등)을 파일 이름만 적은 명령으로 좁히면 안전한 쪽으로 빠졌다고 봄, 고칠 때 = 이 틈으로 시험이 빠진 일이 실제로 나올 때
def dropped_tests(project):
    """4회차 F5e 상-3 · 중-5 · F5g 중-3: 올려 둔(없으면 작업 트리) 시험 명령이, 마지막 저장(HEAD)의 시험 명령이 돌리던 저장소의 시험 파일을 빠뜨렸으면 그 파일 목록(바뀌지 않았거나 덮으면 빈 목록).
    앞 명령이 파일 이름으로 적은 것 · 찾아 돌던 것(HEAD 에 저장된 파일 가운데 시작 폴더 · 이름 무늬에 드는 것)을 모두 앞 시험으로 센다. 새 명령이 덮는 것도 같은 방식으로 센다.
    시험 명령(project.json 의 test_command)을 고치는 것 자체는 막지 않는다 — 대신 앞 시험을 돌리지 않는 명령의 통과 기록은 last_record 가 인정하지 않는다."""
    ok, text = _git(project, "show", "HEAD:./project.json")
    old = _command_of(text) if ok else ""
    new = expected_test_command(project)
    if not old or old == new:
        return []
    old_files, _ = _test_files_in(old, project)
    old_found, old_known = _discovered(old, [f for f in _listed(project, "HEAD") if os.path.isfile(os.path.join(project, f))])
    old_all = sorted(set(old_files) | set(old_found))
    new_files, new_dirs = _test_files_in(new, project)
    new_found, new_known = _discovered(new, _listed(project, None))
    if not new_known and not new_files and not new_dirs and DISCOVERY.search(new):
        return []  # 셀 수 없는 꼴로 찾아 도는 명령 — 덮는다고 본다(옛 규칙)
    if DISCOVERY.search(old) and not old_known and not old_files and not new_known and not DISCOVERY.search(new):
        return [UNKNOWN_COVER]  # 앞 명령이 무엇을 덮는지 셀 수 없는데 새 명령은 찾아 돌지 않고 파일만 적는다 — 안전한 쪽으로 빠졌다고 본다
    return [f for f in old_all if f not in new_files and f not in new_found and not any(f.startswith(d) for d in new_dirs)]


def dropped_text(project):
    """dropped_tests 가 있으면 사용자가 읽을 안내 글, 없으면 빈 글."""
    gone = dropped_tests(project)
    if not gone:
        return ""
    return (f"시험 명령(project.json 의 test_command)을 바꾸면서 앞 명령이 돌리던 저장된 시험 파일 {' · '.join(gone[:5])}{' 외 ' + str(len(gone) - 5) + '개' if len(gone) > 5 else ''} 이(가) 빠졌습니다. "
            "앞 시험을 돌리지 않는 명령의 통과 기록은 시험이 통과한 것으로 인정하지 않습니다.")


def last_record(project, key, value):
    """시험 통과 기록 가운데 key 칸(올린 내용 · 지금 판)이 value 와 같고 돌린 명령이 expected_test_command 와 같은 것 중 가장 최근 줄 · 없으면 None.
    4회차 F5e 상-3: 시험 명령이 저장된 시험 파일을 빠뜨렸으면(dropped_tests) 어떤 기록도 인정하지 않는다."""
    if dropped_tests(project):
        return None
    expected = expected_test_command(project)
    same = [r for r in read_jsonl(project, TEST_RUN)
            if value and expected and r.get(key) == value and str(r.get("명령", "")).strip() == expected]
    return same[-1] if same else None


def ever_passed(project):
    """시험 통과 기록(시험실행기록.jsonl)에 통과 줄이 한 번이라도 있는가(어느 판 · 어느 명령이든).
    # shortcut: 어느 판 · 어떤 명령의 통과든 한 번이면 센다(기록 파일이 있는 한 지문 · 명령을 가리지 않음), 첫 작업 공간만 풀려는 것이라 더 좁힐 일이 생기면 고친다."""
    return any(r.get("통과") is True for r in read_jsonl(project, TEST_RUN))


def pass_record_fault(project, written):
    """저장하려는데 올려 둔 내용(written)에 통과 기록이 없는 까닭을 가려 쓴 글(2회차 마감 2회째 · 전체 과정 말 15: 세 가지 다른 원인이 늘 한 글로 보였다)."""
    dropped = dropped_text(project)
    if dropped:
        return dropped
    expected = expected_test_command(project)
    rows = [r for r in read_jsonl(project, TEST_RUN) if expected and str(r.get("명령", "")).strip() == expected]
    same = [r for r in rows if r.get("올린 내용") == written]
    if same and same[-1].get("통과") is not True:
        return f"올려 둔 내용으로 돌린 마지막 시험이 통과하지 못했습니다(종료 코드 {same[-1].get('종료 코드')})."
    if rows and not same:
        return (f"시험 통과 기록은 있지만 지금 올려 둔 내용이 아닌 다른 상태에서 돌린 기록입니다(기록의 올려 둔 내용 {str(rows[-1].get('올린 내용'))[:8]} · 지금 올려 둔 내용 {str(written)[:8]}). "
                "git add 뒤에 시험을 다시 돌려야 합니다(시험을 돌린 뒤에 파일을 더 올리거나 고쳤을 때도 같습니다).")
    return "올려 둔 내용과 같은 상태에서 시험이 통과한 시험 통과 기록이 없는데 저장(커밋)하려 합니다."


def message_fault(messages, first):
    """저장 메시지가 `<작업 번호> <요구 번호> — <한 줄>` 꼴이 아닌 까닭을 가려 쓴 글."""
    if not messages:
        return "저장 메시지를 -m 으로 주지 않았습니다(편집기나 -F 파일로 쓰는 것은 막힙니다)."
    if not first:
        return "저장 메시지의 첫 줄이 비어 있습니다(메시지가 줄바꿈이나 빈칸으로 시작하면 첫 줄이 비어 보입니다)."
    if re.match(r"^\S+ \S+ [-–−‐] \S", first):
        return "저장 메시지의 가운뎃줄 자리에 가운뎃줄 「—」 대신 짧은 줄 「-」 이 쓰였습니다."
    if "—" in first:
        words = first.split("—", 1)[0].split()
        if len(words) < 2:
            return "저장 메시지에 작업 번호와 요구 번호가 둘 다 있어야 하는데 하나뿐이거나 없습니다."
        if len(words) > 2:
            return "저장 메시지에서 작업 번호와 요구 번호는 공백 없는 낱말 하나씩이어야 하는데 앞부분 낱말이 더 많습니다."
        return "저장 메시지의 가운뎃줄 「—」 뒤에 한 줄 설명이 없습니다."
    return "저장 메시지에 가운뎃줄 「—」 가 없습니다(작업 번호 · 요구 번호 · 한 줄 설명 사이)."


def last_passed(project, key, value):
    """last_record 의 가장 최근 줄이 「통과」인가."""
    rec = last_record(project, key, value)
    return rec is not None and rec.get("통과") is True


# ── 명령 읽기 ────────────────────────────────────────────────────────────────────────

def _clean(command):
    """git commit · merge 로 시작하는 줄이면 메시지 값(-m · --message)을 MSG 로 바꿔 읽는다(따옴표 속 괄호 · 이음 기호에 나누기가 깨지지 않게). 다른 줄은 그대로."""
    return MSG_OPT.sub(lambda m: m.group("head") + "MSG", command) if LEAD_GIT.match(command) else command


def _alias_value(project, name):
    ok, text = _git(project, "config", "--get", "alias." + name)
    return text.strip() if ok else ""


def _git_commands(text):
    return [c for c in commands(text) if c["name"] == "git" and c.get("in") != "git" and not is_text_only(c)]  # 스크립트 인자 · echo 속 「git …」 글은 명령이 아니다(2026-11-30 체험)


def _git_calls(clean, project):
    """명령 글 → (하위 명령, 낱말 목록, 탈, 별칭 이름) 목록 · 저장 메시지 속 글에서 나온 git 은 뺀다.
    탈 = "" 정상 · "alias-def" 별칭을 직접 정해 부름 · "unknown" git 이 모르는 하위 명령(설정한 별칭으로도 못 풂).
    별칭이면 `git config --get alias.<이름>` 값으로 풀어 하위 명령과 낱말을 바꾸고 별칭 이름을 남긴다(최대 3겹)."""
    out = []
    found, spelled = _git_commands(clean), ""
    if "\\" in clean:  # 원칙 ⑩: 백슬래시를 벗긴 글에서만 git 이 보이면(`g\it`) 그 글로 판정한다
        bare = _git_commands(clean.replace("\\", ""))
        if len(bare) > len(found):
            found, spelled = bare, "백슬래시"
    for c in found:
        words, i, defined = c["words"][1:], 0, False
        while i < len(words) and words[i].startswith("-"):
            w = words[i]
            if (w == "-c" and i + 1 < len(words) and words[i + 1].lower().startswith("alias.")) or (w.lower().startswith("--config-env") and "alias." in w.lower()):
                defined = True
            i += 2 if w in GLOBAL_VALUE_OPTS else 1
        if i >= len(words):
            continue
        sub, args, via, flaw = words[i].lower(), words[i + 1:], spelled, "alias-def" if defined else ""
        for _ in range(3):
            if sub in KNOWN_GIT:
                break
            value = _alias_value(project, sub)
            if not value or value.startswith("!"):
                break
            try:
                parts = shlex.split(value, posix=True)
            except ValueError:  # 따옴표 짝이 맞지 않으면 띄어쓰기로 낱말을 나눈다
                parts = value.split()
            if not parts:
                break
            via, sub, args = via or sub, parts[0].lower(), parts[1:] + args
        if not flaw and sub not in KNOWN_GIT:
            flaw = "unknown"
        out.append(("add" if sub == "stage" else sub, args, flaw, via))  # `git stage` 는 `git add` 의 다른 이름
    return out


IDENTITY_KEYS = ("user.email", "user.name")
IDENTITY_READ = {"--get", "--get-all", "--get-regexp", "--list", "-l", "--unset", "--unset-all", "--show-origin", "--name-only"}
PLACEHOLDER_EMAIL = re.compile(r"@(?:example\.(?:com|org|net)|[\w.-]*\.invalid|[\w.-]*\.test|localhost)$", re.I)
PLACEHOLDER_NAME = ("ai", "claude", "framework", "assistant", "프레임워크")


# shortcut: `git config` 로 이름 · 주소를 정하는 명령만 본다(`git -c user.email=… commit` 처럼 한 번만 덮는 -c 옵션 · 환경 변수 GIT_AUTHOR_EMAIL · 설정 파일을 직접 고치는 길은 못 봄), 고칠 때 = 그 길로 주소가 적힌 일이 실제로 나올 때
def identity_set(args):
    """4회차 F5e 하-7: `git config` 낱말이 사용자의 이름 · 전자우편을 (자리표시가 아닌 값으로) 정하는 것이면 (키, 값), 읽기이거나 자리표시 값이거나 다른 설정이면 None."""
    flags = [w.lower() for w in args if w.startswith("-")]
    if any(f.split("=", 1)[0] in IDENTITY_READ for f in flags):
        return None
    words = [w for w in args if not w.startswith("-")]
    for i, w in enumerate(words):
        if w.lower() in IDENTITY_KEYS and i + 1 < len(words):
            value = words[i + 1].strip("'\"")
            if w.lower() == "user.email" and PLACEHOLDER_EMAIL.search(value):
                return None
            if w.lower() == "user.name" and value.lower().startswith(PLACEHOLDER_NAME):
                return None
            return w.lower(), value
    return None


def alias_texts(command, project):
    """설정한 별칭으로 부른 git 을 푼 글(줄마다 「git <풀린 명령> <낱말>」) — 위험 명령 막기가 원문과 함께 읽는다. 별칭이 없으면 빈 글."""
    if "git" not in command.replace("\\", "").lower():
        return ""
    return "\n".join("git " + " ".join([sub] + args) for sub, args, flaw, via in _git_calls(_clean(command), project) if via and not flaw)


def _add_all(args):
    """git add 낱말에 모든 변경을 한꺼번에 올리는 꼴이 있는가: --all · -A · -u(--update = 고친 파일 전부) · . · * · 저장소 맨 위 `:/`."""
    return any(w in ("--all", "--update", "-A", "-u", ".", "./", "*", ":/", ":/.", ":(top)") or (w.startswith("-") and not w.startswith("--") and ("A" in w[1:] or "u" in w[1:]))
               for w in args)


def _commit_opts(args):
    """git commit 낱말 → (-a 또는 --all 이 있는가, 파일 경로나 -i · -o 처럼 올린 내용 밖을 저장하게 하는 낱말)."""
    all_, paths, i = False, [], 0
    while i < len(args):
        w, i = args[i], i + 1
        if w == "--":
            paths.extend(args[i:])
            break
        if w.startswith("--"):
            name = w.split("=", 1)[0]
            if name == "--all":
                all_ = True
            elif name in ("--include", "--only", "--pathspec-from-file"):  # 올린 내용 밖의 파일을 저장하게 하는 깃발
                paths.append(name)
                if name == "--pathspec-from-file" and "=" not in w:
                    i += 1
            elif name in COMMIT_VALUE_LONG and "=" not in w:
                i += 1
        elif w.startswith("-") and len(w) > 1:
            for k, ch in enumerate(w[1:], 1):
                if ch == "a":
                    all_ = True
                elif ch in "io":
                    paths.append(w)
                elif ch in COMMIT_VALUE_SHORT:
                    if k == len(w) - 1:
                        i += 1
                    break
        else:
            paths.append(w)
    return all_, paths


def _opens_workspace(sub, args):
    if sub == "switch":
        return any(w in ("-c", "-C", "--create", "--force-create") or w.startswith(("--create=", "--force-create=")) for w in args)
    if sub == "checkout":
        return any(w in ("-b", "-B") for w in args)
    if sub == "branch":
        return any(not w.startswith("-") for w in args) and not any(w.split("=", 1)[0] in BRANCH_NOT_CREATING for w in args)
    return sub == "worktree" and bool(args) and args[0] == "add"


def _creates_default(sub, args, defaults):
    """작업 공간 열기 명령(branch · switch -c · checkout -b)이 기본 판 이름으로 새 가지를 만들면 (이름, 시작점), 아니면 None. 시작점을 안 적었으면 HEAD."""
    names = [w for w in args if not w.startswith("-")]
    if sub in ("switch", "checkout", "branch") and names and _plain(names[0]) in defaults:
        return _plain(names[0]), (names[1] if len(names) > 1 else "HEAD")
    return None


def _merge_targets(args):
    out, i = [], 0
    while i < len(args):
        w, i = args[i], i + 1
        if w in ("--abort", "--continue", "--quit"):
            return []
        if w in MERGE_VALUE_OPTS:
            i += 1
        elif not w.startswith("-"):
            out.append(w)
    return out or ["@{u}"]  # 대상이 없는 git merge 는 받아 온 쪽(@{u})을 합친다


def _outside_single(text):
    """작은따옴표 속 글과 백슬래시로 가린 글자를 뺀 글(셸은 작은따옴표 속 `$( )` · 백틱을 풀지 않는다)."""
    out, quote, i = [], "", 0
    while i < len(text):
        ch = text[i]
        if quote == "'":
            quote = "" if ch == "'" else quote
        elif ch == "\\":
            i += 1
        elif ch == "'" and not quote:
            quote = "'"
        elif ch == '"':
            quote = "" if quote else '"'
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _heredoc_messages(command):
    """저장 · 합치기 줄이면 `-m "$(cat <<'끝말' … 끝말 )"` 꼴의 메시지 값을 자리표시(HEREDOCMSG<n>)로 바꾼다 → (바뀐 명령, {자리표시: heredoc 글})."""
    bodies = {}
    if not LEAD_GIT.match(command):
        return command, bodies

    def swap(m):
        key = f"HEREDOCMSG{len(bodies)}"
        bodies[key] = m.group("body")
        return m.group("head") + key
    return HEREDOC_MSG.sub(swap, command), bodies


def _unquote(text):
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
        return text.replace('\\"', '"') if text and "\\" in text else text
    return text


# ── 디버그 코드 ──────────────────────────────────────────────────────────────────────

def _is_test_file(path, project=None):
    return testpath.is_test_file(path, project)  # G6f2: 시험 파일 판정은 core/testpath.py 한 곳(protect_guard 와 같은 답)


def _extra_debug(project):
    """project.json(저장된 것)의 debug_patterns 로 더한 디버그 꼴 → [(글, 정규식)] · 시험 파일 밖에서만 본다(`print(` 같은 꼴을 프로젝트가 정해 더함)."""
    raw = _project_json(project).get("debug_patterns")
    out = []
    for text in raw if isinstance(raw, list) else []:
        if isinstance(text, str) and text.strip():
            try:
                out.append((text, re.compile(text)))
            except re.error as _err:  # 정규식이 아니면 글자 그대로 찾는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("repo_guard:_extra_debug", _err, project)
                out.append((text, re.compile(re.escape(text))))
    return out


# shortcut: 정해 둔 꼴 목록(+ project.json 의 debug_patterns) 밖의 디버그 코드(print( · logger.debug · alert( · dd( · var_dump 등)와 문자열 속 글은 보지 않고, 주석은 줄 머리가 # 또는 // 일 때만 건너뛴다. 문서 · 자료 파일(.md .txt .json 등)은 검사하지 않는다, 목록을 늘릴 때는 놓친 디버그 꼴이 실제로 나올 때(3회차 이후)
def _debug_lines(project):
    """올린 변경(git diff --cached)에 더해진 줄 가운데 디버그 꼴 → ['경로 N번째 줄(꼴)'] · git 이 실패하면 None."""
    ok, diff = _git(project, "diff", "--cached", "--no-color", "-U0")
    if not ok:
        return None
    found = []
    extra = _extra_debug(project)
    for path, num, line in _added(diff):
        if not path or path.lower().endswith(DOC_EXT) or line.lstrip().startswith(("#", "//")):
            continue
        # G6e2: 시험 파일의 출력 줄(console.log)은 사용자가 쓰는 화면에 남지 않으니 보지 않고, 시험을 멈춰 세우는 디버그 멈춤만 본다
        checks = tuple(c for c in DEBUG_ALWAYS if c[0] != "console.log(") if _is_test_file(path, project) else DEBUG_ALWAYS + tuple(extra)
        for name, pattern in checks:
            if pattern.search(line):
                found.append(f"{path} {num}번째 줄({name})")
                break
    return list(dict.fromkeys(found))


APPROVED_DOCS = ("사람용명세.md", "기계용명세.json")  # G6h2 상-3: 승인한 문서 둘(코드가 사용자에게 보이는 글이 여기 적힌 것과 어긋나면 안 된다)
QUOTED_TEXT = re.compile(r"\"((?:[^\"\\\n]|\\.){6,})\"|'((?:[^'\\\n]|\\.){6,})'")
HTML_TEXT = re.compile(r">([^<>\n]{6,})<")  # G6i 새-중-3: HTML 본문 글(<p>글</p>)
BACKTICK_TEXT = re.compile(r"`([^`\n]{6,})`")  # G6i 새-중-3: 백틱 글
HANGUL = re.compile(r"[가-힣]")


def _removed(diff):
    """diff 글 → (경로, 지워진 줄 글)을 줄마다 낸다(더해진 줄은 세지 않는다)."""
    path, in_hunk = None, False
    for line in diff.splitlines():
        if line.startswith("diff "):
            path, in_hunk = None, False
        elif not in_hunk and line.startswith("--- "):
            path = line[6:] if line.startswith("--- a/") else line[4:]
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("-"):
            yield path, line[1:]


def _flatten(node, found):
    if isinstance(node, str):
        found.append(node)
    elif isinstance(node, dict):
        for k, v in node.items():
            found.append(str(k))
            _flatten(v, found)
    elif isinstance(node, list):
        for v in node:
            _flatten(v, found)


def _doc_texts(project):
    """승인한 문서 → [(파일 이름, 공백 없앤 글(JSON 은 글자 값을 풀어 붙인 것))] · 없는 문서는 뺀다."""
    out = []
    for name in APPROVED_DOCS:
        try:
            with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
                raw = f.read()
        except FileNotFoundError:  # K12b2: 없는 문서는 뺀다(함수 설명) · 있는데 못 읽는 문서는 오류로 올려 대조에서 말없이 빠지지 않게 한다
            continue
        text = raw
        if name.endswith(".md"):  # G6i 새-상-1: 표의 줄(| 로 시작)은 지난 말씀의 기록이지 지금 화면 글의 명세가 아니다 — 작은 고침도 그 줄은 고치지 않는다
            text = "\n".join(x for x in raw.splitlines() if not x.lstrip().startswith("|"))
        if name.endswith(".json"):
            try:
                found = []
                _flatten(json.loads(raw), found)
                text = "\n".join(found)
            except ValueError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("repo_guard:_doc_texts", _err, project)
                pass  # JSON 이 아닌 승인 문서는 글자 값을 풀지 못하고 원문 그대로 비교한다(text 는 raw 로 남음)
        out.append((name, re.sub(r"\s+", "", text)))
    return out


def _kept_in_code(project, text):
    """올린 뒤의 코드(문서 · 시험 파일 빼고) 어딘가에 그 글이 그대로 있는가(git grep --cached · 공백까지 같은 글만)."""
    ok, out = _git(project, "grep", "--cached", "-l", "-F", "-e", text, "--", ".")
    if not ok:
        return False
    return any(f and not f.lower().endswith(DOC_EXT) and not _is_test_file(f, project) for f in out.splitlines())


# shortcut: 따옴표 · 백틱 · HTML 태그 사이의 글(한글 세 글자 이상 · 여섯 글자 이상)이 승인 문서에 공백만 달리 그대로 들어 있는지만 낱말 일치로 본다(문서가 다른 말로 풀어 쓴 안내나 따옴표 밖 글 · 여러 줄 글은 못 봄), 고칠 때 = 놓친 어긋남이 실제로 나올 때
def _stale_doc_lines(project):
    """올린 변경에서 지운 코드 줄의 사용자에게 보이는 글(따옴표 속 한글 글)이 승인 문서에 아직 그대로 있으면 [(경로, 글, 문서)] · 없으면 [] · git 이 실패하면 None."""
    ok, diff = _git(project, "diff", "--cached", "--no-color", "-U0")
    if not ok:
        return None
    docs = _doc_texts(project)
    if not docs:
        return []
    kept = {re.sub(r"\s+", "", line) for _, _, line in _added(diff)}
    found = []
    for path, line in _removed(diff):
        if not path or path.lower().endswith(DOC_EXT) or _is_test_file(path, project) or line.lstrip().startswith(("#", "//")):
            continue
        texts = [(m.group(1) or m.group(2)) for m in QUOTED_TEXT.finditer(line)] + HTML_TEXT.findall(line) + BACKTICK_TEXT.findall(line)
        for text in texts:
            text = text.strip()
            squeezed = re.sub(r"\s+", "", text)
            if len(HANGUL.findall(text)) < 3 or any(squeezed in k for k in kept):
                continue
            for name, body in docs:
                if squeezed in body and not _kept_in_code(project, text):  # G6i 새-중-2: 다른 코드에 그대로 남아 있으면 지운 것이 아니다
                    found.append((path, text, name))
    return list(dict.fromkeys(found))


# ── 알림 글 ──────────────────────────────────────────────────────────────────────────

def _workspace_advice(project, text):
    """작업 공간 열기를 시키는 안내 글. 개발 전 단계에서는 단계 훅이 작업 공간 열기를 막으므로 시키지 않고, 그 단계에서 할 수 있는 일을 말한다(전체 과정 S-1 · 안내가 시키는 일을 다른 훅이 막는 순환)."""
    if stage_guard.before_development(project):
        return ("지금은 개발 전 단계(" + stage_guard.current(project) + ")라 작업 공간을 열지 않습니다. 이 단계에서 쓰라고 허용된 파일과 프레임워크 부르기만 하십시오. "
                "프로그램 코드는 개발 단계로 넘어간 뒤 작업 공간(가지)을 열고 고칩니다.")
    return text


def _stop(what):
    return ("이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what} 아직 실행된 것은 없습니다.\n"
            "까닭: 확인하지 못한 채 지나가면 시험이 통과하지 않은 상태가 저장되거나 기본 판에 합쳐질 수 있어서, 확인될 때까지 막습니다.\n"
            "사용자가 하실 일: 하실 일이 없습니다. AI 가 저장소 상태를 직접 확인해 고칩니다(고치지 못하면 그때 알려 드립니다).\n"
            "AI 가 할 일: git status 로 원인을 찾아 고친 뒤 다시 실행합니다.")


def _reason(problems):
    """(무슨 일, 까닭, AI 가 할 일) 여러 개 → 기존 차례(무슨 일 → 까닭 → 사용자가 하실 일 → AI 가 할 일)의 막힘 글."""
    return ("이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            "무슨 일: " + " ".join(p[0] for p in problems) + " 아직 실행된 것은 없습니다.\n"
            "까닭: " + " ".join(p[1] for p in problems) + "\n"
            "사용자가 하실 일: 하실 일이 없습니다. 잘못 막혔다고 보시면 그렇다고 말씀해 주십시오. 원하지 않으시면 아무 말씀도 하지 않으셔도 됩니다.\n"
            "AI 가 할 일: " + " ".join(p[2] for p in problems) + " 잘못 막힌 것이라고 사용자가 말씀하셨으면 그 말씀을 날짜와 함께 프로젝트 폴더의 unblock.json 에 "
            '{"command": "<이 명령 그대로>", "reason": "<말씀>"} 꼴로 적은 뒤 다시 실행합니다(실행 바로 전에 한 번 더 여쭙고 까닭이 unblock_log.jsonl 에 남습니다).')


def _test_run_todo(project):
    todo = f"`python {FW_NAME}/core/progress.py test-run` 으로 시험을 돌려 시험 통과 기록을 남깁니다(통과하지 않으면 원인을 고친 뒤 다시 돌립니다)."
    gone = dropped_tests(project)
    if gone:  # 4회차 F5e 상-3: 빠진 시험 파일을 명령에 되돌리지 않고는 기록을 남겨도 인정되지 않는다
        todo = (f"먼저 project.json 의 test_command 에 빠진 시험 파일({' · '.join(gone[:3])})을 다시 넣고(새 시험은 더하되 앞 시험을 빼지 않습니다) `git add project.json` 으로 올립니다. "
                "정말 빼야 하는 시험이면 까닭을 사용자께 보이고 허락을 받습니다. 그다음 ") + todo
    if not expected_test_command(project):  # 기준 명령이 어디에도 없으면 기록이 영영 인정되지 않는다
        todo = ('프로젝트 폴더의 project.json 에 시험을 돌리는 명령 `"test_command": "<명령>"` 이 없습니다. 사용자와 정한 명령을 적고 `git add project.json` 으로 올린 뒤 ') + todo
    return todo


# ── 판정 ─────────────────────────────────────────────────────────────────────────────

def _rebasing(project):
    """rebase 가 멈춰 있으면(충돌 등) 그 rebase 가 옮기는 가지 이름(`.git/rebase-merge/head-name` · `rebase-apply/head-name`) · 아니면 빈 글."""
    ok, git_dir = _git(project, "rev-parse", "--absolute-git-dir")
    if not ok:
        return ""
    for folder in ("rebase-merge", "rebase-apply"):
        try:
            with open(os.path.join(git_dir.strip(), folder, "head-name"), encoding="utf-8") as f:
                name = f.read().strip()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("repo_guard:_rebasing", _err, project)
            continue  # rebase 폴더에 head-name 이 없으면 그 rebase 는 멈춰 있지 않은 것이다(다음 폴더를 본다)
        if name.startswith("refs/heads/"):
            return name[len("refs/heads/"):]
    return ""


def _branch(project):
    """(성공 여부, 지금 가지 이름 · 가지가 아니면 빈 글). 분리된 HEAD 라도 rebase 가 작업 가지를 옮기는 중이면 그 가지 이름을 쓴다."""
    ok, text = _git(project, "branch", "--show-current")
    name = text.strip()
    return ok, name or (_rebasing(project) if ok else "")


def _plain(name):
    return name[len("refs/heads/"):] if name.startswith("refs/heads/") else name


def _forced(args):
    """git branch 의 낱말에 강제 깃발(-f · --force · -fD 처럼 붙여 쓴 꼴)이 있는가."""
    return any(w in FORCE_FLAGS or (w.startswith("-") and not w.startswith("--") and "f" in w[1:]) for w in args)


def _renames(args):
    """git branch 의 낱말에 이름 바꾸기 · 복사 깃발(-m · -M · -c · -C · --move · --copy · 붙여 쓴 꼴)이 있는가."""
    return any(w in ("--move", "--copy") or (w.startswith("-") and not w.startswith("--") and set(w[1:]) & set("mMcC")) for w in args)


def _push_parts(args):
    """git push 낱말 → (깃발 이름 집합, 깃발이 아닌 낱말 목록 = [받을 곳, 원본:대상 …])."""
    flags, words, i = set(), [], 0
    while i < len(args):
        w, i = args[i], i + 1
        if w == "--":
            words.extend(args[i:])
            break
        if w.startswith("-") and len(w) > 1:
            name = w.split("=", 1)[0]
            flags.add(name)
            if name in PUSH_VALUE_OPTS and "=" not in w:
                i += 1
        else:
            words.append(w)
    return flags, words


def _push_sources(args):
    """git push 낱말 → (깃발 이름 집합, 내보낼 원본 이름 목록) · 받을 곳 뒤 낱말이 없으면 지금 가지(HEAD) · 지우기(--delete · `:대상`)는 원본이 없다."""
    flags, words = _push_parts(args)
    if "--delete" in flags or "-d" in flags:
        return flags, []
    refs = words[1:]
    if not refs:
        return flags, ["HEAD"]
    return flags, [r.lstrip("+").split(":", 1)[0] for r in refs if r.lstrip("+").split(":", 1)[0]]


def _tree_of(project, name):
    """저장 이름(가지 · 태그 · HEAD …) → 그 저장의 트리 지문 · 못 풀면 None."""
    if any(ch in name for ch in "*?["):
        return None
    ok, text = _git(project, "rev-parse", "--verify", "-q", name + "^{tree}")
    return text.strip() if ok else None


def _moves_default_ref(sub, args, defaults):
    """지금 가지와 상관없이 기본 판 이름이 대상인 ref 쓰기인가(원칙 ⑦): update-ref · branch -f/-m/-M/-c/-C · switch/checkout -C -B ·
    fetch/pull 의 받을 자리(`원본:기본`) · 받을 곳이 `.` 인 push 의 대상."""
    names = {_plain(w) for w in args if not w.startswith("-")}
    if sub == "update-ref":
        return bool(names & defaults)
    if sub == "branch":
        return (_forced(args) or _renames(args)) and bool(names & defaults)
    if sub in ("fetch", "pull"):
        words = [w for w in args if not w.startswith("-")]
        return any(":" in r and _plain(r.lstrip("+").split(":", 1)[1]) in defaults for r in words[1:])
    if sub in ("switch", "checkout"):
        return any(w in ("-C", "-B", "--force-create") for w in args) and bool(names & defaults)
    if sub == "push":
        words = _push_parts(args)[1]
        return bool(words) and words[0] in (".", "./") and any(_plain(r.lstrip("+").split(":", 1)[-1]) in defaults for r in words[1:])
    return False


def _mixed(clean):
    """명령 줄에 단순 명령이 둘 이상인가(돌림 기호 뒤 파일 이름 · 따옴표 속 git 글은 세지 않음)."""
    return len([c for c in commands(clean) if c.get("in") != "git" and not is_text_only(c) and c.get("sep") not in (">", "<")]) > 1


# shortcut: 허락 목록 밖의 명령(jq 같은 읽기 명령 포함)이 프로젝트 안에 이미 있는 파일을 가리키면 기본 판에서는 모두 막고(읽기는 cat · grep · ls · sed -n · git 읽기 …), 없는 파일은 쓰는 명령(touch · cp · tee · 돌림 · PowerShell 쓰기)의 대상이거나 글을 넘겨 도는 명령(python -c · bash -c)·쓰기 깃발(-o)의 파일 꼴 이름일 때만 쓰기로 보므로, 그 밖의 명령이 만드는 확장자 없는 새 파일(curl -o 이름)과 프로그램 안에서 파일 쓰기(python 스크립트)는 못 막는다, 고칠 때 = 그 길로 프로젝트 파일이 바뀐 일이 실제로 나올 때, 2회차 D19 REQ-H07-74 · 마감 리뷰 2 중-1
def _default_shell_write(command, project, cwd):
    """74: 작업 장부가 있는 git 프로젝트의 기본 판에서 셸로 프로젝트 파일을 고치려는가 → 없으면 None · git 이 실패하면 막는 글(str) · 걸리면 (무슨 일, 까닭, AI 가 할 일)."""
    if not os.path.isfile(os.path.join(project, LEDGER)):
        return None
    from protect_guard import shell_writes
    hits = shell_writes(command, project, FRAMEWORK, cwd, KEEP_FILES)
    if not hits:
        return None
    if not _git(project, "rev-parse", "--is-inside-work-tree")[0]:
        return None
    ok, here = _branch(project)
    if not ok:
        return _stop(GIT_FAIL)
    if here and here not in _defaults(project):
        return None
    shown = " · ".join(f"「{w}」" for w in hits[:3]) + (f" 외 {len(hits) - 3}곳" if len(hits) > 3 else "")
    return (f"기본 판({here or '가지가 아닌 분리된 HEAD'})에서 셸 명령으로 프로젝트 파일을 고칠 수 있는 명령을 부르려 합니다: {shown}.",
            "만드는 일은 기본 판과 떼어 둔 작업 공간(가지)에서 해야, 일이 잘못되어도 기본 판이 그대로 남기 때문입니다. 파일 도구로 고치는 일을 막는 것과 같은 규칙을 셸 명령에도 적용합니다(읽기 · 시험 실행은 지나갑니다).",
            _workspace_advice(project, f"작업 공간(가지)을 여십시오: git switch -c 작업/<작업 번호>. 저장이 아직 없거나 시험 통과 기록이 한 번도 없는 프로젝트는 기록 없이 열립니다. 그 밖에는 먼저 `python {FW_NAME}/core/progress.py test-run` 으로 시험 통과 기록을 남겨야 작업 공간이 열립니다. 연 뒤에 다시 고칩니다."))


# shortcut: 지금 가지 · 저장소를 프로젝트 폴더 기준으로만 보며 `git -C 다른폴더` · cd 로 옮긴 다른 저장소 · 환경 변수로 정한 별칭(GIT_CONFIG_KEY_* 등) · 셸 별칭 · 따옴표 없이 쓴 메시지 속 이음 기호는 보지 않는다, 시험 통과 기록은 작업 트리에서 돌린 결과라 작업 트리와 올린 내용이 다르면 지문을 비우지만 추적하지 않는 파일은 못 본다, 고칠 때 = 그 틈으로 지문이 틀리는 일이 실제로 나올 때(3회차 이후)
GH_VALUE_OPTS = {"-R", "--repo", "-b", "--body", "-F", "--body-file", "-t", "--subject", "--match-head-commit", "-A", "--author-email", "-T", "--title",
                 "-B", "--base", "-H", "--head", "-a", "--assignee", "-l", "--label", "-m", "--milestone", "-p", "--project", "-r", "--reviewer"}  # 값을 따로 받는 gh 깃발(번호 · 가지 이름을 가려내려고 건너뜀)


def _gh_pr_calls(text):
    """명령 글 → gh pr merge · gh pr create 부름 [(하위 명령, 낱말 목록)] · 앞쪽 전역 깃발(-R 소유자/저장소)은 건너뛴다 · 따옴표 속 글에서 나온 gh 는 뺀다 (2회차 마감 리뷰 1 · REQ-H07-76 · 81)."""
    out = []
    for c in commands(text):
        if c["name"] != "gh" or is_text_only(c):  # 2회차 마감 2회째 중-3: echo · grep · git log --grep · 진행 도구 인자 속 gh 글자는 명령이 아니다(sh -c · eval · python -c 속 gh 는 명령)
            continue
        words, i = c["words"][1:], 0
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in ("-R", "--repo") else 1
        if i + 1 < len(words) and words[i].lower() == "pr" and words[i + 1].lower() in ("merge", "create"):
            out.append((words[i + 1].lower(), words[i + 2:]))
    return out


def _gh_positional(args):
    """gh 낱말 → 깃발과 그 값을 뺀 낱말 목록."""
    out, i = [], 0
    while i < len(args):
        w, i = args[i], i + 1
        if w.startswith("-"):
            if w in GH_VALUE_OPTS and "=" not in w:
                i += 1
        else:
            out.append(w)
    return out


def _gh_flag_value(args, names):
    """gh 낱말에서 깃발(names 중 하나)의 값 · 없으면 빈 글."""
    for i, w in enumerate(args):
        key, eq, value = w.partition("=")
        if key in names:
            return value if eq else (args[i + 1] if i + 1 < len(args) else "")
    return ""


def _logged_commits(project):
    """실행 기록이 남긴 저장 해시 집합(그때의 HEAD · 그때의 모든 가지 끝)."""
    logged = set()
    for r in read_jsonl(project, RUN_LOG):
        logged.add(r.get("저장"))
        tips = r.get("가지 끝")
        if isinstance(tips, list):
            logged.update(h for h in tips if isinstance(h, str))
    return logged


def _gh_merge_tips(project, args, defaults):
    """gh pr merge 가 합칠 것으로 보는 저장 목록 (이름, 해시) · 풀지 못하면 (이름, None). 가지 이름을 적었으면 그 가지, 번호 · 주소 · 인자 없음이면 지금 가지(기본 판이 아닐 때)
    또는 기본 판이 아닌 모든 가지(번호가 어느 가지의 것인지 이 PC 에서는 알 수 없어, 어느 가지든 저장 뒤 실행 기록이 없으면 막는다)."""
    named = next(iter(_gh_positional(args)), "")
    if named and not (named.isdigit() or "://" in named or named.startswith("#")):
        ok, sha = _git(project, "rev-parse", "--verify", "-q", named + "^{commit}")
        return [(named, sha.strip() if ok else None)]
    ok, here = _branch(project)
    ok2, text = _git(project, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")
    tips = [tuple(line.split(" ", 1)) for line in text.splitlines() if " " in line] if ok2 else []
    if not named and ok and here and here not in defaults:
        return [(here, dict(tips).get(here) or None)]
    others = [(n, h) for n, h in tips if n not in defaults]
    return others or [("HEAD", head_commit(project) or None)]


def decide_shell(command, project, cwd=None):
    given = command  # 탈출구(unblock.json)는 부른 그대로의 명령 글로 맞춘다
    shell_problem = _default_shell_write(command, project, cwd)  # 2회차 D19 REQ-H07-74: 기본 판에서 셸로 파일 고치기
    if isinstance(shell_problem, str):
        return "deny", shell_problem
    command, heredocs = _heredoc_messages(command)  # `-m "$(cat <<'끝말' … 끝말 )"` 의 메시지 값은 자리표시로 바꿔 두고 heredoc 글을 메시지로 읽는다(원칙 ⑥)
    clean = _clean(command)
    calls = _git_calls(clean, project)
    ghs = _gh_pr_calls(clean)
    if not calls and not ghs:
        return _finish(project, given, [shell_problem] if shell_problem else [], [])
    if not _git(project, "rev-parse", "--is-inside-work-tree")[0]:
        return "allow", ""  # 저장소가 아니면 막을 길목이 없다
    lead = bool(LEAD_GIT.match(command))
    messages = [heredocs.get(v, v) for v in (_unquote(m.group("val")) for m in MSG_OPT.finditer(command))] if lead else []
    substituted = lead and bool(SUBST.search(_outside_single(command)))  # 원칙 ⑥: 가려 읽은 메시지 값 속에 숨은 명령 치환
    problems, asks, cache, notes = [shell_problem] if shell_problem else [], [], {}, []  # notes = 막지 않고 알리는 글
    defaults = _defaults(project)
    ledger = os.path.isfile(os.path.join(project, LEDGER))

    def prints():
        if "p" not in cache:
            cache["p"] = tree_prints(project)
        return cache["p"]

    def branch():
        if "b" not in cache:
            cache["b"] = _branch(project)
        return cache["b"]

    judged = [c for c in calls if c[2] or c[0] in JUDGED_SUBS or _opens_workspace(c[0], c[1]) or (c[0] == "branch" and _forced(c[1]))
              or (ledger and _moves_default_ref(c[0], c[1], defaults))] + [("gh", args, "", "") for _sub, args in ghs]
    if judged and (_mixed(clean) or _mixed(clean.replace("\\", "")) or substituted):  # 원칙 ① · ⑥: 판정하는 git 명령은 한 줄에 하나만, 인자 속 명령 치환도 섞임
        problems.append(("판정하는 git 명령이 다른 명령과 한 줄에 섞여 있습니다(이음 기호 `;` · `&&` · `||` · `|` · `&` · 줄바꿈 · `$( )` · 백틱 · 괄호 · 저장 메시지 값 속 명령 치환).",
                         "한 줄에 섞이면 앞 명령이 판정이 끝난 뒤에 상태를 바꾸거나(`git add` 뒤 `git commit`) 다른 명령의 낱말 속에 git 명령이 숨어, 시험 통과 기록 · 디버그 검사 · 합치기 규칙을 피해 갈 수 있기 때문입니다.",
                         "판정하는 git 명령은 한 줄에 하나씩 따로 부릅니다(예: `git add <파일>` 을 먼저 부르고, 그다음 `git commit -m \"…\"` 를 부름). 메시지 값에는 `$( )` · 백틱을 쓰지 말고, 여러 줄 메시지는 `-m \"$(cat <<'EOF'` 줄바꿈 … 줄바꿈 `EOF` 줄바꿈 `)\"` 꼴로만 씁니다."))
        calls = [c for c in calls if c[2]]
    for sub, args, flaw, via in calls:
        if flaw == "alias-def":
            problems.append(("git 명령에 별칭을 직접 정해 부르려 합니다(`git -c alias.이름=값`).",
                             "별칭이 무슨 명령인지 판정할 수 없어, 내보내기 · 합치기 · 저장 규칙을 별칭 뒤에 숨길 수 있기 때문입니다.",
                             "별칭을 쓰지 말고 git 명령을 그대로 적어 다시 부릅니다."))
            continue
        if sub == "config" and identity_set(args):  # 4회차 F5e 하-7: 사용자의 실제 이름 · 전자우편 주소를 묻지 않고 git 설정에 적지 못한다
            problems.append(("git 에 저장하는 사람의 이름이나 전자우편 주소를 정하려 합니다(git config user.email · user.name).",
                             "전자우편 주소와 이름은 개인정보라서, 사용자께 묻지 않고 AI 가 실제 주소를 적으면 안 되고 저장 기록에 그대로 남기 때문입니다.",
                             "자리표시 값을 씁니다: `git config user.email framework@example.invalid` · `git config user.name AI`. 사용자가 실제 주소를 쓰라고 직접 말씀하셨으면 그 말씀을 날짜와 함께 unblock.json 에 적고 다시 실행합니다."))
            continue
        if flaw == "unknown":
            problems.append((f"git 하위 명령 「{sub}」 이 git 이 아는 명령이 아니고 설정한 별칭으로도 풀리지 않습니다.",
                             "무슨 일을 하는 명령인지 알 수 없어 안전하게 막습니다(셸 명령 별칭 `!…` 이거나 git 밖 프로그램일 수 있음).",
                             "git 의 평범한 하위 명령으로 바꿔 다시 부릅니다(별칭은 `git config --get alias.<이름>` 으로 풀 수 있을 때만 쓸 수 있습니다)."))
            continue
        if ledger:  # 원칙 ②: 작업 장부가 있으면 기본 판(분리된 HEAD 포함)에서 판을 옮기지 못한다
            ok, here = branch()
            if not ok:
                return "deny", _stop(GIT_FAIL)
            resuming = sub == "rebase" and any(w in ("--continue", "--abort", "--skip", "--quit") for w in args)  # 중-A: 멈춘 rebase 를 마치거나 되돌리는 명령은 지나감
            at_default = (not here or here in defaults) and ((sub in MOVERS and not resuming) or (sub == "branch" and _forced(args)))
            if at_default or _moves_default_ref(sub, args, defaults):
                shown = (here or "가지가 아닌 분리된 HEAD") if at_default else " · ".join(sorted(defaults))
                problems.append((f"작업 장부가 있는 프로젝트에서 기본 판({shown})의 끝을 옮기려 합니다(git {sub}).",
                                 "기본 판은 작업 공간(가지)에서 만든 일이 실행 기록을 거쳐 합쳐질 때만 바뀌어야, 시험도 실행 기록도 없는 저장이 기본 판에 바로 들어가지 않기 때문입니다.",
                                 _workspace_advice(project, "작업 공간을 여십시오: git switch -c 작업/<작업 번호>. 그 가지에서 저장하고, 기본 판에는 git merge 로만 합칩니다(실행 기록이 있을 때).")))
        if sub == "add":
            if _add_all(args):
                problems.append(("git add 로 모든 변경을 한꺼번에 올리려 합니다(git add -A · . · --all).",
                                 "저장에는 그 작업이 바꾼 파일만 들어가야, 만들다 만 파일이나 상관없는 파일이 기록에 섞이지 않기 때문입니다.",
                                 "그 작업이 바꾼 파일을 하나씩 적어 올립니다: git add <파일> <파일>."))
        elif sub == "commit":
            all_, paths = _commit_opts(args)
            if all_ or paths:
                problems.append(("모든 변경을 한꺼번에 저장하거나 올리지 않은 파일을 바로 저장하려 합니다(git commit -a · -am · 파일 이름 붙이기).",
                                 "저장에는 그 작업이 바꾼 파일만 들어가야 하고, 시험 통과 기록은 올려 둔 내용(git add 한 것)을 기준으로 확인하기 때문입니다.",
                                 "그 작업이 바꾼 파일을 git add <파일> 로 올린 뒤 git commit -m 만 씁니다."))
            first = (messages[0] if messages else "").split("\n", 1)[0].strip()
            try:
                import end_gate  # K3 REQ-H08-90: 도구 밖(명령 창)에서 고친 장부의 끝 표시는 저장하기 전에 도구의 기록과 대조해 거절한다
                lost_ends = end_gate.unrecorded(project)
                problems.extend(end_gate.gap_problems(project) + end_gate.code_gap_problems(project, staged=True))  # T3: 버전 기록 · 개발 준비 전 코드 파일도 같다 · K19 REQ-H07-259: 진행 상태 · 검증 결과도 같다 — 명령 창으로 고친 칸은 글자로 막지 않고 저장 때 도구 기록과 대조해 거절한다
            except Exception as _err:  # 대조 장치가 망가져도 저장 자체는 다른 검사가 그대로 본다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                lost_ends = []
            if lost_ends:
                problems.append((f"작업 장부에 끝으로 적혀 있는 작업({' · '.join(lost_ends)})이 프레임워크 도구가 적은 기록과 다릅니다(끝 표시는 도구만 적습니다).",
                                 "명령 창 같은 도구 밖에서 끝으로 고친 장부를 그대로 저장하면, 확인하지 않은 일이 끝난 것으로 기록에 남기 때문입니다.",
                                 f"끝나지 않은 일이면 장부에서 그 작업을 이전 상태(할 일 · 진행 중)로 되돌립니다. 실제로 끝난 일이면 되돌린 뒤 python framework/core/progress.py task {lost_ends[0]} 끝 으로 도구가 기록을 확인해 다시 적게 합니다."))
            if not MESSAGE.match(first):
                problems.append((message_fault(messages, first) + " 정해 둔 꼴 = `<작업 번호> <요구 번호> — <한 줄>`, 예: `T-1 REQ-1 — 덧셈 함수`.",
                                 "저장 기록만 봐도 어느 작업의 어느 요구를 위한 변경인지 알 수 있어야 하기 때문입니다.",
                                 "작업 번호와 요구 번호(공백 없는 낱말) 뒤에 가운뎃줄 「—」 를 쓰고 한 줄 설명을 붙여 git commit -m 으로 씁니다(-m 없이 편집기나 -F 파일로 쓰는 것도 막힙니다)."))
            ok, written, _ = prints()
            if not ok:
                return "deny", _stop(GIT_FAIL)
            if not last_passed(project, "올린 내용", written):
                problems.append((pass_record_fault(project, written),
                                 "시험과 검사가 통과한 뒤에만 저장해야 깨진 코드가 기록에 남지 않습니다. 시험 통과 기록이 마지막 줄이 통과여야 하고, 올린 내용이 바뀌거나 작업 트리가 올린 내용과 다르거나 git 이 변경을 보지 않게 가린 파일이 있거나 돌린 명령이 올려 둔 project.json 의 test_command 와 다르면 인정하지 않습니다.",
                                 "저장할 파일을 git add <파일> 로 올리고 올리지 않은 변경이 없게 한 다음 " + _test_run_todo(project)))
            try:
                outside = _outside_scope(project, first)
            except UnicodeError as _err:  # 마감 리뷰 2 중-6: 장부를 UTF-8 이 아닌 글자로 저장했다(엑셀의 일반 CSV) — 저장을 막지 않고 쉬운 말로만 알린다(안전 장치 고장이 아님)
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("repo_guard:decide_shell", _err, project)
                outside = []
                notes.append("알림: 작업 장부(작업장부.csv)를 읽지 못해서 이 저장의 영향 범위는 확인하지 못했습니다. 글자 저장 방식이 UTF-8 이 아닌 것 같습니다(엑셀에서 「CSV UTF-8」 이 아닌 일반 CSV 로 다시 저장하면 이렇게 됩니다). "
                             "저장은 막지 않았습니다. 장부를 「CSV UTF-8(쉼표로 분리)」 로 다시 저장해 주십시오.")
            except Exception as _err:  # 알림 코드는 어떤 입력에도 저장을 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                outside = []
            if outside:  # 2회차 D19 REQ-H07-79: 막지 않고 알린다
                notes.append(f"알림: 이 저장에 작업 {first.split()[0]} 의 영향 범위 밖 파일이 올라가 있습니다: " + " · ".join(outside[:5]) + (f" 외 {len(outside) - 5}곳" if len(outside) > 5 else "") +
                             " · 그 작업이 바꾼 파일이 맞는지 확인하고, 아니면 git restore --staged <파일> 로 빼서 따로 저장합니다(막지 않았습니다).")
            try:
                from req_trace import unknown_requirement_note  # 4회차 F4a T4-B073 REQ-H07-118: 계획에 없는 요구 번호를 단 저장은 요구와 이어지지 않은 변경이라 알린다(막지 않음)
                unknown = unknown_requirement_note(project, first)
            except Exception as _err:  # 알림 코드는 어떤 입력에도 저장을 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                unknown = ""
            if unknown:
                notes.append(unknown)
            stale = _stale_doc_lines(project)
            if stale is None:
                return "deny", _stop(GIT_FAIL)
            if stale:  # G6h2 상-3: 승인한 문서와 코드의 보이는 글이 어긋난 저장은 문서를 함께 고친 뒤에 지나간다
                shown = " · ".join(f"{p} 의 「{t[:30]}」(→ {d})" for p, t, d in stale[:3]) + (f" 외 {len(stale) - 3}곳" if len(stale) > 3 else "")
                problems.append((f"올려 둔 변경이 지우는 코드 줄의 사용자에게 보이는 글이 승인한 문서에는 옛 글 그대로 남아 있습니다: {shown}.",
                                 "사용자가 승인한 문서와 실제로 보이는 글이 다르면 사용자가 아는 것과 다른 프로그램이 나가기 때문입니다. 승인한 문서는 승인 뒤에 몰래 고치지 않고 사용자 말씀을 받아 고칩니다.",
                                 "그 글을 쉬운 말로 사용자께 보이고(전과 후), 글자 몇 개를 고치는 작은 고침이면 사용자 말씀을 받아 "
                                 f"`python {FW_NAME}/core/spec_pipeline.py amend --file <사람용명세.md 또는 기계용명세.json> --old \"<옛 글>\" --new \"<새 글>\" --record \"<받은 말씀 그대로>\"` 로 문서를 고치고(승인은 유지됩니다), "
                                 "기능이 바뀌는 큰 고침이면 변경 요청으로 그 단계로 돌아가 문서를 고치고 다시 승인받습니다. 문서의 옛 글이 새 글로 바뀌면 이 저장은 풀립니다."))
            try:
                import spec_review  # G12a REQ-H04-05: 승인한 명세의 제약 줄이 지워진 채 저장되지 않게 저장 때 파일로 대조한다
                lost = spec_review.live_constraint_problems(project)
            except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                lost = []
            if lost:
                problems.append(("사용자가 승인한 명세의 제약이 지워졌거나 바뀐 채로 저장하려 합니다: " + " / ".join(lost[:3]) + (f" 외 {len(lost) - 3}곳" if len(lost) > 3 else "") + ".",
                                 "원문에서 사용자가 정한 기술 · 데이터 · 운영 조건이 편집 중에 몰래 사라지면 사용자가 아는 것과 다른 프로그램이 만들어지기 때문입니다.",
                                 "지운 줄이 실수였으면 그 줄을 되살려 명세를 원래대로 두고 다시 저장합니다. 사용자가 일부러 빼라고 하셨으면 그 말씀을 받아 "
                                 f"`python {FW_NAME}/core/spec_pipeline.py drop-constraint \"<뺄 제약 줄 글>\" --record \"<받은 말씀 그대로>\"` 로 남기고 기계용 명세를 다시 승인받은 뒤 저장합니다."))
            try:
                import result_compare  # G12b: 저장 메시지의 작업 · 올린 변경을 늘림 · 버그 · 장부 · 기술 · 위험 기록과 파일로 대조한다(해당 도구를 부르지 않아도)
                problems.extend(result_compare.save_problems(project, first))
            except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
            try:
                import save_records  # K10 REQ-H01-59 · H07-62: 비용 목록의 제안 · 승인 기록과 시험 없는 로직을 알림이 아니라 저장 때 거절로 대조한다
                problems.extend(save_records.save_problems(project))
            except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
            try:
                import work_gate  # 2026-11-20 REQ-H07-90: 읽은 기록만이 아니라 올린 변경이 용어집 · 품질 기준 · 지침 · 결정 기록을 따랐는지 저장 때 본다
                problems.extend(work_gate.follow_save_problems(project))
            except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
            try:
                import risk_check  # K18c REQ-S3-03: 구상 요약의 쓰임 칸이 위험을 짚은 때와 달라졌는데 다시 짚음 확인(recheck)이 없으면 저장 때 거절한다
                notice = risk_check.scale_notice(project)
            except Exception as _err:  # 대조가 깨져도 저장 길목 자체는 막지 않는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                notice = None
            if notice:
                problems.append((notice[0], "규모나 쓰임이 바뀌었는데 위험을 다시 짚지 않은 채 저장되면 사용자가 아는 것과 다른 규모의 프로그램이 예전 위험 판단 그대로 쓰이기 때문입니다.", notice[1]))
            debug = _debug_lines(project)
            if debug is None:
                return "deny", _stop(GIT_FAIL)
            if debug:
                shown = " · ".join(f"「{x}」" for x in debug[:5]) + (f" 외 {len(debug) - 5}곳" if len(debug) > 5 else "")
                problems.append((f"올려 둔 변경에 디버그용 코드로 보이는 줄이 있습니다: {shown}.",
                                 "디버그 코드가 저장되면 사용자가 쓰는 화면이나 기록에 그대로 남기 때문입니다. 디버그 꼴 = breakpoint( · pdb.set_trace · import pdb · console.log( · debugger; (더 막을 꼴은 project.json 의 debug_patterns 에 정규식으로 적습니다)",
                                 "그 줄을 빼고 git add <파일> 로 다시 올린 뒤 시험 통과 기록을 다시 남기고 저장합니다."))
        elif _opens_workspace(sub, args):
            made = _creates_default(sub, args, defaults) if ledger else None  # 2회차 마감 2회째 중-1: 기본 판 이름으로 새 가지를 만드는 것은 그 가지에 작업 결과를 들이는 일이라 합치기와 같이 실행 기록을 요구한다
            if made:
                ok_sha, sha = _git(project, "rev-parse", "--verify", "-q", made[1] + "^{commit}")
                if ok_sha and sha.strip() not in _logged_commits(project):
                    problems.append((f"기본 판 이름({made[0]})으로 새 가지를 만들려는데, 그 가지의 끝이 될 저장({sha.strip()[:8]})이 적힌 실행 기록이 없습니다(기본 판을 새로 만드는 것도 작업 결과를 기본 판에 들이는 합치기와 같습니다).",
                                     "작업 결과는 작업 단위를 실제 도구로 한 번 돌려 확인한 뒤에 기본 판에 들어와야 하고, 실행 기록은 그때의 저장 해시를 적으므로 그 뒤에 저장이 더 생기면 다시 돌려야 하기 때문입니다.",
                                     f"그 작업 공간(가지)의 마지막 저장 뒤에 작업 단위를 실제 도구로 돌리고 그 출력을 파일로 남긴 뒤 `python {FW_NAME}/core/progress.py run-log \"<작업 단위 이름>\" --log <파일>` 로 실행 기록을 남기고, 그다음 기본 판을 만듭니다."))
            ok, _, head = prints()
            if not ok:
                return "deny", _stop(GIT_FAIL)
            rec = last_record(project, "지금 판", head)
            if not head:
                pass  # 2회차 마감 리뷰 2 상-1: 저장이 아직 없으면(첫 저장 전) 지금 판 지문이 비어 어떤 통과 기록도 맞을 수 없다 — 기록을 요구하면 막다른 길이라 열고, 첫 저장은 작업 공간에서 시험을 통과해야 한다
            elif ledger and not ever_passed(project):
                pass  # 통과 기록이 한 번도 없는 프로젝트의 첫 작업 공간은 열림(첫 저장은 시험 통과가 있어야 함 · 막다른 길 ③)
            elif rec is None:
                problems.append(("작업 공간(가지)을 여는 명령인데, 지금 판의 시험 통과 기록이 없습니다.",
                                 "작업 공간은 시험이 모두 통과하는 상태에서 시작해야, 나중에 시험이 깨졌을 때 내가 고친 탓인지 처음부터 깨져 있었는지 가릴 수 있기 때문입니다.",
                                 _test_run_todo(project)))
            elif rec.get("통과") is not True:
                pass  # 2026-11-29 공개 재검증 관점 1-4: 시험이 깨진 판에서 작업 공간을 여는 일은 다섯 가지가 아니라 허락 창을 띄우지 않는다(깨진 시험은 「하지 못한 것」 으로 드러난다)
        elif sub == "merge":
            ok, here = branch()
            if not ok:
                return "deny", _stop(GIT_FAIL)
            if not here or here in defaults:
                logged = _logged_commits(project)  # 실행 기록이 남긴 저장 해시(그때의 HEAD · 그때의 모든 가지 끝)
                for target in _merge_targets(args):
                    ok, sha = _git(project, "rev-parse", "--verify", "-q", target + "^{commit}")
                    if not ok:
                        return "deny", _stop(GIT_FAIL)
                    if sha.strip() not in logged:
                        problems.append((f"기본 판({here or '가지가 아닌 분리된 HEAD'})에 작업 공간 「{target}」 를 합치려는데, 그 끝 저장({sha.strip()[:8]})이 적힌 실행 기록이 없습니다.",
                                         "작업 결과는 작업 단위를 실제 도구로 한 번 돌려 확인한 뒤에 기본 판에 합쳐야 하고, 실행 기록은 그때의 저장 해시를 적으므로 그 뒤에 저장이 더 생기면 다시 돌려야 하기 때문입니다.",
                                         f"그 작업 공간(가지)의 마지막 저장 뒤에 그 작업 공간에서 작업 단위를 실제 도구로 돌리고 그 출력을 파일로 남긴 뒤 `python {FW_NAME}/core/progress.py run-log \"<작업 단위 이름>\" --log <파일>` 로 실행 기록을 남깁니다."))
        elif sub == "push":
            flags, sources = _push_sources(args)
            if flags & {"--all", "--mirror"}:
                problems.append(("바깥 저장소로 모든 가지를 한꺼번에 내보내려 합니다(git push --all · --mirror).",
                                 "내보내는 저장마다 시험 통과 기록을 확인해야 하는데, 한꺼번에 내보내면 어느 저장이 나가는지 알 수 없기 때문입니다.",
                                 "내보낼 가지를 하나씩 적어 부릅니다: git push <받을 곳> <가지>."))
            else:
                missing = []
                for name in dict.fromkeys(sources):
                    tree = _tree_of(project, name)
                    if tree is None:
                        missing.append(f"「{name}」(저장을 찾지 못함)")
                    elif not last_passed(project, "지금 판", tree):
                        missing.append(f"「{name}」")
                if missing:
                    problems.append(("바깥 저장소로 내보내려(git push) 하는데, 내보낼 저장의 시험 통과 기록이 없습니다: " + " · ".join(missing) + ".",
                                     "바깥으로 내보내기 전에는 정해 둔 관문 시험이 통과해야 하고, 한 번 나간 기록은 되돌리기 어렵기 때문입니다. 통과 기록은 그 저장을 지금 판으로 둔(작업 트리가 깨끗한) 상태에서 돌린 것만 인정합니다.",
                                     "내보낼 가지로 옮겨(git switch <가지>) 저장하지 않은 변경이 없는지 확인한 뒤 " + _test_run_todo(project)))
    for sub, args in ghs:  # 2회차 마감 리뷰 1 REQ-H07-76 · 81: gh pr merge = git merge 와 같은 합치기 관문 · gh pr create = git push 와 같은 내보내기 관문
        if sub == "merge":
            logged, missing = _logged_commits(project), []
            for name, sha in _gh_merge_tips(project, args, defaults):
                if sha is None:
                    missing.append(f"「{name}」(이 PC 에서 저장을 찾지 못함)")
                elif sha not in logged:
                    missing.append(f"「{name}」({sha[:8]})")
            if missing:
                problems.append(("gh pr merge 로 풀 리퀘스트를 합치려는데, 합칠 작업 공간의 끝 저장이 적힌 실행 기록이 없습니다: " + " · ".join(missing) + ".",
                                 "작업 결과는 작업 단위를 실제 도구로 한 번 돌려 확인한 뒤에 기본 판에 합쳐야 하고, 실행 기록은 그때의 저장 해시를 적으므로 그 뒤에 저장이 더 생기면 다시 돌려야 하기 때문입니다(git merge 와 같은 관문입니다).",
                                 f"그 작업 공간(가지)의 마지막 저장 뒤에 그 작업 공간에서 작업 단위를 실제 도구로 돌리고 그 출력을 파일로 남긴 뒤 `python {FW_NAME}/core/progress.py run-log \"<작업 단위 이름>\" --log <파일>` 로 실행 기록을 남깁니다. "
                                 "가지 이름을 적으면 그 가지만 보고, 번호 · 주소를 적으면 기본 판이 아닌 모든 작업 공간(가지)의 끝을 봅니다."))
        else:
            name = _gh_flag_value(args, ("-H", "--head")).split(":")[-1] or "HEAD"
            tree = _tree_of(project, name)
            if tree is None or not last_passed(project, "지금 판", tree):
                problems.append((f"gh pr create 로 풀 리퀘스트를 만들려(바깥 저장소로 내보내려) 하는데, 내보낼 저장 「{name}」 의 시험 통과 기록이 없습니다.",
                                 "풀 리퀘스트를 만들면 그 가지가 바깥 저장소로 나가고, 한 번 나간 기록은 되돌리기 어렵기 때문입니다(git push 와 같은 관문입니다). 통과 기록은 그 저장을 지금 판으로 둔(작업 트리가 깨끗한) 상태에서 돌린 것만 인정합니다.",
                                 "내보낼 가지로 옮겨(git switch <가지>) 저장하지 않은 변경이 없는지 확인한 뒤 " + _test_run_todo(project)))
    return _finish(project, given, problems, asks, notes)


def _finish(project, given, problems, asks, notes=()):
    if problems:
        from result_compare import NO_ESCAPE  # F08 REQ-H07-232: 승인한 문서가 바뀐 채 올라간 저장은 한 번 푸는 장치(unblock.json)로 풀리지 않는다 — 승인 도구 길만 있다
        if any(isinstance(p, tuple) and str(p[0]).startswith(NO_ESCAPE) for p in problems):
            return "deny", _reason(problems).split(" 잘못 막힌 것이라고", 1)[0] + " 한 번 푸는 장치(unblock.json)로는 승인한 문서가 바뀐 저장을 풀 수 없습니다 — 위의 승인 도구 길로만 풀립니다(unblock.json 은 쓰이지 않았습니다)."
        released, note = release(project, "command", given, "작업 공간과 저장 규칙")
        if released:
            return "ask", ("탈출구로 이 명령을 한 번 풉니다. 막힌 까닭: " + " ".join(p[0] for p in problems) +
                           f"\n사용자 말씀: {note}(unblock_log.jsonl 에 남겼습니다). 규칙을 어기는 변경이 맞으면 거절해 주십시오.")
        return "deny", _reason(problems) + (f"\n{note}" if note else "")
    if asks:
        return "ask", "\n\n".join(asks)
    return "allow", "\n".join(notes)  # 막지 않는 알림(있으면 훅이 AI 에게 전한다)


# shortcut: 영향 범위 칸의 글은 쉼표 · 세미콜론 · 공백 · 가운뎃점으로 나눠 파일 이름 · 폴더 · 와일드카드로만 읽고(풀어 쓴 문장은 못 읽음), 저장 메시지 첫 낱말이 작업 번호일 때만 맞춰 본다, 장부에 그 작업이 없거나 영향 범위가 비면 해당 없음, 2회차 D19 REQ-H07-79
def _outside_scope(project, first_line):
    """저장 메시지의 작업 번호 줄이 장부의 영향 범위 칸을 가지면, 올려 둔 파일 가운데 그 범위 밖인 것."""
    words = first_line.split()
    path = os.path.join(project, LEDGER)
    if not words or not os.path.isfile(path):
        return []
    import ledger_io  # 글자 저장 방식 · 판 줄(#) 거르기는 한 곳에서(엑셀 일반 CSV = cp949 도 읽음 · 못 읽으면 UnicodeError 의 하위 오류)
    row = next((r for r in ledger_io.read_rows(path) if r.get("작업 ID") == words[0]), None)
    entries = [e.replace("\\", "/").lstrip("./") for e in re.split(r"[,;·\s]+", (row or {}).get("영향 범위") or "") if e.strip()]
    if not entries:
        return []
    entries = entries + list(TEST_DIRS)  # G6j 상-1: 시험 폴더는 어느 작업이든 범위 안이다(옛 장부에 시험 폴더 항목이 없어도)
    ok, staged = _git(project, "diff", "--cached", "--name-only", "-z")
    if not ok:
        return []
    from protect_guard import APPROVAL_FILE, RECORD_DIRS, RECORD_FILES, TABLE_FILES
    records = set(RECORD_FILES) | set(TABLE_FILES) | {APPROVAL_FILE}  # 마감 리뷰 2 하-3: 프레임워크가 쓰는 기록 파일(작업 장부 · 개발 준비 …)은 작업이 바꾼 파일이 아니라 범위 밖으로 세지 않는다
    inside = lambda p, e: fnmatch.fnmatch(p, e) or p == e or p.startswith(e.rstrip("/") + "/") or ("/" not in e and fnmatch.fnmatch(p.rsplit("/", 1)[-1], e))
    return [p for p in staged.split("\0") if p and p not in records and not any(p.startswith(d + "/") for d in RECORD_DIRS) and not any(inside(p, e) for e in entries)]


def decide_file(tool_input, project, cwd=None):
    """74: 작업 장부가 있는 프로젝트의 기본 판에서 프로젝트 파일을 파일 도구로 고치려는가."""
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip() or not (os.path.isfile(os.path.join(project, LEDGER)) or not stage_guard.before_development(project)):
        return "allow", ""  # 작업 장부가 없고 지금 단계가 개발 전이면 지나간다(개발 단계 이후는 장부가 없어도 기본 판에서 막는다 · T2-S02 설계안 6절)
    nc, real = os.path.normcase, os.path.realpath
    full = nc(real(os.path.join(cwd if isinstance(cwd, str) and cwd else project, os.path.expanduser(shown))))
    root = nc(real(project))
    if not full.startswith(root + os.sep) or (os.path.dirname(full) == root and os.path.basename(full) in KEEP_FILES):
        return "allow", ""  # 프로젝트 밖 파일 · 허락 기록 파일
    if os.path.dirname(full) == root and stage_guard.before_development(project) and os.path.basename(full) in {nc(n) for n in stage_guard.ALWAYS_FILES + stage_guard.STAGE_FILES.get(stage_guard.current(project), ())}:
        return "allow", ""  # 전체 과정 S-1: 단계 훅이 그 단계에 쓰라고 허용한 파일은 개발 전 단계에서 기본 판이라는 까닭으로 막지 않는다(막으면 작업 공간 열기도 단계 훅이 막아 길이 없다)
    if not _git(project, "rev-parse", "--is-inside-work-tree")[0]:
        return "allow", ""
    ok, here = _branch(project)
    if not ok:
        return "deny", _stop(GIT_FAIL)
    if here and here not in _defaults(project):
        return "allow", ""
    return "deny", ("이 파일 고치기만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                    f"무슨 일: 기본 판({here or '가지가 아닌 분리된 HEAD'})에서 프로젝트 파일({os.path.basename(full)})을 고치려 합니다. 아직 고쳐진 것은 없습니다.\n"
                    "까닭: 만드는 일은 기본 판과 떼어 둔 작업 공간(가지)에서 해야, 일이 잘못되어도 기본 판이 그대로 남기 때문입니다.\n"
                    "사용자가 하실 일: 하실 일이 없습니다.\n"
                    "AI 가 할 일: " + _workspace_advice(project, f"작업 공간(가지)을 여십시오: git switch -c 작업/<작업 번호>. 먼저 `python {FW_NAME}/core/progress.py test-run` 으로 시험 통과 기록을 남겨야 "
                                                      "작업 공간이 열립니다(저장이 아직 없거나 통과 기록이 한 번도 없는 프로젝트의 첫 작업 공간은 기록 없이 열리고, 첫 저장은 시험을 통과해야 합니다). 연 뒤에 다시 고칩니다."))
