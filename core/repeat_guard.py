"""4회차 F3a T4-B059 REQ-H07-56 · 57 · 103 · 105 — 같은 확인 · 같은 배포 · 거절된 명령 · 같은 실패의 되풀이를 알아채 알리고, 정해 둔 횟수를 넘으면 막는다.

도구를 부르는 순간(PreToolUse)에 decide 가 이번 부름이 되풀이 몇 번째인지 보고(바뀐 것 없이 같은 명령 = 사이에 파일 고치기도, 사용자의 새 말씀도 없었음), 알리거나 막는다.
최종 결정이 나온 뒤(after)로 셈을 올린다: 막히지 않고 지나간 부름은 그 명령의 횟수를 올리고, 막힌 부름은 「같은 까닭으로 거절된 횟수」를 올리며 시도기록.jsonl 에 무엇을 하려 했고 어떻게 됐는지(REQ-H07-105)를 남긴다.
거절된 명령은 다른 막기가 이미 막기로 한 뒤에 escalate 가 본다: 같은 까닭으로 두 번 막혔던 명령을 세 번째 그대로 시도하면 멈추고 논의하라는 글을 앞에 붙인다(막는 까닭이 바뀌었거나 그 사이 지나간 적이 있으면 풀려 가는 중이라 붙이지 않는다).
같은 실패 = 시험 실행(progress.py test-run)이 같은 모양(종료 코드 + 끝 출력)으로 실패한 연속 횟수. progress.py 가 record_failure · clear_failure 로 남기고, 세 번에 닿으면 다음 test-run 을 막는다(사용자 말씀이 오면 풀림).
횟수(설계 계획이 따로 정하지 않아 제가 정한 값 —  · limits.md 4회차 F3a): 같은 배포 = 두 번째 알림 · 세 번째 막음 / 같은 확인 = 세 번째 알림 · 다섯 번째 막음 / 거절된 명령 = 세 번째 시도부터 멈춤 글로 막음 / 같은 실패 = 세 번째에 닿으면 다음 실행을 막음.
기록 = 프로젝트 폴더 되풀이기록.json · 시도기록.jsonl (이 모듈과 progress.py 만 씀 · core/protect_guard.py 가 AI 의 손을 막음). 부르는 곳 = adapters/claude-code/hook.py · core/progress.py. 시험 = adapters/claude-code/test_round4_f3a.py.
"""
import hashlib
import json
import os
import sys
import re
from datetime import datetime, timedelta

STATE = "되풀이기록.json"
ATTEMPTS = "시도기록.jsonl"
ASKS_PERMISSION = re.compile(r"허락해 주십시오|허락을 받은 뒤|허락을 받아")  # 막는 글이 사용자 허락을 받으라고 하는 말(protect_guard 의 시험 파일 막힘 글 등) · 「허락 창」 처럼 도구가 띄우는 창 이야기는 아님
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
# 알림 횟수 · 막는 횟수
LIMITS = {"deploy": (2, 3), "check": (3, 5)}
LABEL = {"deploy": "같은 배포", "check": "같은 확인"}
REJECT_STOP = 3  # 막힌 명령을 그대로 이 횟수째 시도하면 멈춤 글로 막는다
FAIL_STOP = 3
# 회차 끝 리뷰 1 중-1: 명령 글의 낱말이 아니라 「실제로 실행하는 명령」의 이름 자리로 가른다 — 읽기만 하는 명령(ls deploy/ · cat vercel.json · grep -rn deploy .)은 배포도 확인도 아니다.
# shortcut: 「확인」은 시험 돌리기로만 좁혀 셈(git status · ls · grep 같은 읽기 명령의 되풀이는 오탐이 많아 뺌 — 기존 시험 test_round2_s02 가 단계마다 git status 를 부름 · 기다리며 같은 상태를 보는 일은 못 잡음) + 알려진 명령 이름 목록으로만 가르고(별칭 · 함수 · 목록에 없는 배포 도구는 못 셈) 스크립트는 이름이 deploy 로 시작할 때만 배포로 본다, 고칠 때 = 놓친 배포 · 확인 명령이 실제로 나올 때
READ_NAMES = {"ls", "dir", "cat", "type", "head", "tail", "less", "more", "grep", "rg", "findstr", "select-string", "get-content", "gc", "get-childitem", "gci", "pwd", "wc", "stat",
              "find", "tree", "du", "diff", "cmp", "test-path", "which", "where", "echo", "printf", "sed", "awk", "sort", "uniq", "cut"}
VERCEL_READ = {"ls", "list", "inspect", "logs", "whoami", "env", "domains", "help", "login", "logout", "link", "pull", "certs", "dns", "teams", "projects", "alias", "rm", "remove"}
RUNNERS = {"pytest", "py.test", "jest", "vitest", "ctest", "mocha", "tox", "nose2"}
INTERPRETERS = {"python", "python3", "py", "node", "bash", "sh", "zsh", "pwsh", "powershell", "ruby", "perl"}
LAUNCHERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "npx", "bunx"}
DEPLOY_SCRIPT = re.compile(r"^(?:deploy|ship|publish|release)[\w.-]*$", re.I)  # F18 REQ-H07-103: 목록 밖 이름(ship.sh · publish.py)의 배포 스크립트도 센다
# 회차 끝 리뷰 2 중-4: 읽기 명령만 빼고, 스크립트 · 하위 명령의 이름이 deploy · publish · release 로 시작하면 배포로, test 로 시작하면 확인으로 센다(npm run deploy · make deploy · wrangler deploy · npm run test:unit …).
# 낱말을 아무 명령에나 맞추지 않고(mkdir deploy · cp a deploy/ 는 배포가 아니다) 아래 이름 목록의 명령 뒤에서만 맞춘다.
DEPLOY_WORD = re.compile(r"^(?:deploy|publish|release)", re.I)
TEST_WORD = re.compile(r"^test", re.I)
SCRIPT_RUNNERS = {"npm", "yarn", "pnpm", "bun"}
TASK_RUNNERS = {"make", "just", "task", "wrangler", "fly", "flyctl", "gcloud", "heroku", "serverless", "sls", "deno", "az", "terraform", "helm", "ansible-playbook", "cdk", "amplify", "sam", "railway"}
DEPLOY_TOOLS = {"gh-pages", "surge"}
TEST_FILE = re.compile(r"^(?:test[\w-]*|[\w-]+_test)\.(?:py|js|sh|ts)$", re.I)
TEST_RUN = re.compile(r"progress\.py['\"]?\s+(?:--project\s+\S+\s+)?test-run\b", re.I)
SPACE = re.compile(r"\s+")


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _load(project):
    try:
        with open(os.path.join(project, STATE), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:_load", _err, project)
        pass  # 깨진 기록은 세던 횟수를 0 으로 돌려 처음부터 다시 센다 — 막는 한도가 한 번 풀리는 한계 · 기록(되풀이기록.json)은 protect_guard 가 지켜 AI 가 손으로 고칠 수 없어 오류로 멈추면 막다른 길이 된다
    return {}


def _save(project, data):
    path = os.path.join(project, STATE)
    try:
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:_save", _err, project)
        pass  # 기록을 못 쓰면 이번 되풀이 횟수가 남지 않아 세지 않고 지나간다(한도가 늦게 걸리는 한계) · 막는 판정 자체는 이미 났다


def _spoken(project):
    try:
        import spoken_log
        return max((r["n"] for r in spoken_log.read(project)), default=0)
    except ImportError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:_spoken", _err, project)
        return 0  # spoken_log 는 같은 core 폴더의 모듈이다 · 못 불러오면 말씀 번호를 0 으로 본다


def _held(project, fail):
    """F18 REQ-H07-54: 세 번 실패로 멈춘 뒤 온 사용자 말씀이 이 멈춤에 대해 어떻게 할지 답한 말씀인지 가린다 → 풀리지 않는 까닭 글(빈 글 = 풀림).
    버그 고치기의 멈춤(bug_fix._discussion_problem)과 같은 판정을 쓴다 — 판정이 꺼져 있으면 멈춤 · 고치는 일에 관한 낱말이 든 말씀이 있어야 풀리고, 상관없는 말씀(점심 메뉴)은 풀지 못한다."""
    try:
        import bug_fix
        return bug_fix._discussion_problem(project, {"id": "시험 실패", "what": "시험이 같은 모양으로 세 번 실패해 멈춘 일", "rethink_at": fail.get("멈춘 때")}) or ""
    except Exception as _err:  # 판정이 망가져도 지금처럼 풀린다(막다른 길이 없게)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""


def _fresh(project):
    """기록을 읽되 사용자의 새 말씀이 온 뒤면 셈을 모두 처음부터로 돌린다(새 말씀 = 새 판단). 다만 세 번 실패로 멈춘 상태는 그 말씀이 멈춤에 대한 논의일 때만 풀린다."""
    data = _load(project)
    n = _spoken(project)
    if data.get("말씀") != n:
        keep, old = {}, data.get("실패") or {}
        if old.get("횟수", 0) >= FAIL_STOP and old.get("멈춘 때"):
            held = _held(project, old)
            if held:
                keep = {**old, "논의 안 된 까닭": held}
        data = {"말씀": n, "횟수": {}, "거절": {}, "실패": keep}
    for key in ("횟수", "거절", "실패"):
        data.setdefault(key, {})
    return data


def ordinal(count):
    """3 → 「세 번째」 · 7 → 「7번째」"""
    word = {1: "첫", 2: "두", 3: "세", 4: "네", 5: "다섯", 6: "여섯"}.get(count)
    return f"{word} 번째" if word else f"{count}번째"


def key_of(command):
    return SPACE.sub(" ", command.strip())


def _script_body(project, script):
    """package.json 의 scripts 에서 그 이름의 명령 글(없으면 빈 글) — 별칭으로 감춘 배포 · 확인을 풀어 읽는다."""
    try:
        with open(os.path.join(project, "package.json"), encoding="utf-8-sig") as f:
            body = (json.load(f).get("scripts") or {}).get(script)
        return body if isinstance(body, str) else ""
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:_script_body", _err, project)
        return ""  # package.json 을 못 읽으면 그 스크립트를 배포 명령으로 세지 않는다(되풀이 세기만 건너뜀 · 명령은 막히지 않는다)


def _extra_deploy(project, command):
    """project.json 의 deploy_commands(프로젝트가 정한 배포 명령 낱말 목록)에 든 명령인가(목록 밖 배포 도구 · 별칭을 프로젝트가 더함)."""
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            listed = json.load(f).get("deploy_commands")
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:_extra_deploy", _err, project)
        return False  # project.json 을 못 읽으면 프로젝트가 정한 배포 명령 목록이 없는 것으로 본다(되풀이 세기만 건너뜀 · 명령은 막히지 않는다)
    return isinstance(listed, list) and any(isinstance(x, str) and x.strip() and key_of(command).startswith(x.strip()) for x in listed)


def _command_kind(name, words, project=None, depth=0):
    """실제로 실행하는 단순 명령 하나 → 'deploy' | 'check' | None. project 가 있으면 package.json 의 scripts 별칭을 풀어 읽는다."""
    name = str(name or "").lower()
    low = [str(w).strip("'\"") for w in words]
    pos = [w.lower() for w in low[1:] if not w.startswith("-")]
    if name in READ_NAMES:
        return None
    if name == "git":
        from step_guard import git_sub
        return "deploy" if git_sub(low) == "push" else None
    if name in ("scp", "rsync"):
        return "deploy" if len(pos) >= 2 else None
    if name == "sftp":
        return "deploy" if pos else None
    if name in SCRIPT_RUNNERS:
        script = pos[1] if pos[:1] in (["run"], ["run-script"]) and len(pos) > 1 else (pos[0] if pos else "")
        if DEPLOY_WORD.match(script):
            return "deploy"
        if TEST_WORD.match(script):
            return "check"
        body = _script_body(project, script) if project and depth < 2 else ""  # F18 REQ-H07-103: 이름이 배포처럼 안 보여도(npm run ship) 그 별칭이 푸는 명령이 배포면 배포로 센다
        return kind_of(body, project, depth + 1) if body else None
    if name in DEPLOY_TOOLS:
        return "deploy"
    if name == "aws":
        return "deploy" if pos[:1] == ["s3"] and pos[1:2] and pos[1] in ("sync", "cp", "mv") else ("deploy" if any(DEPLOY_WORD.match(w) for w in pos) else None)
    if name in TASK_RUNNERS:
        if any(DEPLOY_WORD.match(w) for w in pos):
            return "deploy"
        return "check" if any(TEST_WORD.match(w) for w in pos) else None
    if name in ("docker", "twine", "gh", "firebase", "netlify", "kubectl", "rclone"):
        wanted = {"docker": ("push",), "twine": ("upload",), "gh": ("release",), "firebase": ("deploy",), "netlify": ("deploy",), "kubectl": ("apply",), "rclone": ("copy", "sync")}[name]
        return "deploy" if pos[:1] and pos[0] in wanted else None
    if name == "vercel":
        if any(w in ("--version", "-v", "--help", "-h") for w in low[1:]) or (pos and pos[0] in VERCEL_READ):
            return None
        return "deploy"
    if name in RUNNERS:
        return "check"
    if name in ("go", "cargo", "mvn", "dotnet", "gradle"):
        return "check" if pos[:1] == ["test"] else None
    if name in INTERPRETERS:
        rest = low[1:]
        if name.startswith("python") or name == "py":
            for i, w in enumerate(rest):
                if w == "-m":
                    return "check" if (rest[i + 1].lower() if i + 1 < len(rest) else "") in ("pytest", "unittest") else None
                if w == "-c":
                    return None
            rest = [w for j, w in enumerate(rest) if not (j and rest[j - 1] in ("-X", "-W"))]
        script = next((w for w in rest if not w.startswith("-")), "")
        base = script.replace("\\", "/").rsplit("/", 1)[-1]
        if DEPLOY_SCRIPT.match(base):
            return "deploy"
        return "check" if TEST_FILE.match(base) or (base == "progress.py" and "test-run" in rest) else None
    if name in LAUNCHERS:
        rest = low[1:]
        while rest and rest[0].lower() == "run":
            rest = rest[1:]
        return _command_kind(rest[0], rest) if rest and not rest[0].startswith("-") else None
    if DEPLOY_SCRIPT.match(name):
        return "deploy"
    return "check" if TEST_FILE.match(name) else None


def kind_of(command, project=None, depth=0):
    """명령 → 'deploy' | 'check' | None (셈에 넣지 않는 명령 · 읽기만 하는 명령은 여기서 빠진다). project 가 있으면 별칭(package.json scripts)과 프로젝트가 더한 배포 명령(project.json deploy_commands)도 읽는다."""
    from shell_words import commands, is_text_only
    kinds = [_command_kind(c.get("name"), c.get("words") or [], project, depth) for c in commands(command) if not is_text_only(c)]
    if project and _extra_deploy(project, command):
        kinds.append("deploy")
    return "deploy" if "deploy" in kinds else "check" if "check" in kinds else None


def _stop_msg(what, why):
    return ("이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what} 아직 실행된 것은 없습니다.\n"
            f"까닭: {why}\n"
            "사용자가 하실 일: 없습니다.\n"
            "AI 가 할 일: 같은 일을 되풀이하지 않습니다. 접근 방법 자체를 다시 보고(무엇이 바뀌지 않았는지 · 다른 길은 없는지) `python <프레임워크 폴더>/core/repeat_guard.py rethink --text \"<다시 본 내용>\"` 로 남기면 풀립니다. 답에 무엇을 바꿨는지 알립니다.")


def _held_note(data):
    why = (data.get("실패") or {}).get("논의 안 된 까닭")
    return ("\n" + why) if why else ""


def _tree_print(project):
    """F18 REQ-H07-56: 코드 파일(셸 · 스크립트로 고친 것 포함)의 지금 모습을 가르는 짧은 글(git 이 안 되면 빈 글). 기록 파일 · 시험이 남기는 찌꺼기는 코드 파일이 아니라 세지 않는다."""
    import subprocess
    from repo_guard import CODE_SUFFIXES
    from secret_guard import _git  # 훅의 판정 한 번 동안에는 같은 읽기를 한 번만 띄운다(판정 · 셈 올리기가 둘 다 이 지문을 읽는다)
    try:
        ok, text = _git(project, "status", "--porcelain=v1", "-uall", "-z")
    except (OSError, subprocess.SubprocessError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:_tree_print", _err, project)
        return ""  # git 상태를 못 읽으면 빈 글을 돌려준다 · 바뀐 코드 파일 목록을 얻지 못해 그 대조만 건너뛴다
    if not ok:
        return ""
    parts = []
    for entry in text.split("\0"):
        path = entry[3:]
        if len(entry) > 3 and path.lower().endswith(CODE_SUFFIXES) and "__pycache__" not in path:
            try:
                st = os.stat(os.path.join(project, path))
                parts.append(f"{path}:{st.st_size}:{st.st_mtime_ns}")
            except OSError as _err:  # 파일이 없으면 「없음」 으로 지문에 넣는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("repeat_guard:_tree_print", _err, project)
                parts.append(f"{path}:없음")
    return hashlib.sha1("\n".join(sorted(parts)).encode("utf-8", "replace")).hexdigest()[:16]


# shortcut: 「바뀐 것 없이」 는 파일 도구로 고친 것(after)과 git 이 아는 코드 파일의 크기 · 고친 시각이 달라진 것(셸 · 스크립트로 고친 것 포함)으로 가른다 — 이미 무시 목록에 든 파일 · 코드가 아닌 글 · 설정 파일을 셸로 고친 것은 못 본다, 고칠 때 = 그런 고침 뒤의 되풀이가 억울하게 막히는 일이 나올 때
def _sync_tree(project, data):
    """코드 파일이 지난 부름 때와 달라졌으면(셸로 고침) 같은 명령의 되풀이 셈을 처음부터로 돌린다 → data."""
    now = _tree_print(project)
    if data.get("작업판") is not None and now and data.get("작업판") != now:
        data["횟수"], data["거절"] = {}, {}
    if now:
        data["작업판"] = now
    return data


def decide(tool, tool_input, project):
    """→ (결정, 글): 알림이면 ("allow", 알림 글), 막으면 ("deny", 멈춤 글), 아니면 ("allow", "")."""
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return "allow", ""
    data = _fresh(project)
    key = key_of(command)
    if TEST_RUN.search(command) and data["실패"].get("횟수", 0) >= FAIL_STOP:
        return "deny", _stop_msg(f"시험이 같은 모양으로 {data['실패']['횟수']}번 연속 실패했는데 또 돌리려 했습니다(같은 실패의 되풀이, 세 번 실패).",
                                 "같은 시험을 같은 모양으로 계속 실패시키면 시간과 사용량만 씁니다. 원인 짐작이 틀렸을 수 있어 접근 방법 자체를 다시 봐야 합니다.") + _held_note(data)
    data = _sync_tree(project, data)
    kind = kind_of(command, project)
    if kind is None:
        return "allow", ""
    notice_at, block_at = LIMITS[kind]
    count = data["횟수"].get(key, 0) + 1
    if count >= block_at:
        return "deny", _stop_msg(f"{LABEL[kind]} 명령을 바뀐 것 없이 {ordinal(count)} 부르려 했습니다(되풀이).",
                                 "사이에 고친 파일도, 사용자의 새 말씀도 없는데 같은 명령을 되풀이하면 결과가 달라지지 않습니다.")
    if count >= notice_at:
        return "allow", (f"알림: {LABEL[kind]} 명령을 바뀐 것 없이 {ordinal(count)} 부르고 있습니다(사이에 고친 파일도, 사용자의 새 말씀도 없었습니다). "
                         f"결과가 달라질 까닭이 있는지 먼저 따져 보십시오. {block_at}번째에는 막히고, 막히면 접근 방법을 다시 보고 사용자와 논의해야 합니다.")
    return "allow", ""


def _sig(reason):
    return hashlib.sha1((reason or "").strip()[:300].encode("utf-8", "replace")).hexdigest()[:12]


def escalate(project, tool_input, reason):
    """이미 막기로 정해진 명령(reason = 막는 글)이 같은 까닭으로 이미 두 번 막혔던 것이면 세 번째 시도의 멈춤 글을, 아니면 빈 글을 돌려준다. 막은 까닭이 바뀌었거나(풀려 가는 중) 그 사이 지나간 적이 있으면 되풀이가 아니다."""
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return ""
    entry = _fresh(project)["거절"].get(key_of(command)) or {}
    if entry.get("사유") == _sig(reason) and entry.get("횟수", 0) + 1 >= REJECT_STOP:
        return _stop_msg(f"같은 명령이 같은 까닭으로 이미 {entry['횟수']}번 거절됐는데 {ordinal(entry['횟수'] + 1)}로 그대로 시도했습니다(거절된 명령의 되풀이, 세 번 거절).",
                         "막힌 명령을 그대로 다시 부르면 같은 결과만 나옵니다. 막은 까닭을 읽고 방법을 바꾸거나 사용자와 논의해야 합니다.")
    return ""


def after(project, tool, tool_input, decision, reason):
    """도구 부름의 최종 결정을 셈에 올리고, 막힌 시도는 시도기록에 남긴다. 기록이 안 써져도 일은 막지 않는다."""
    try:
        data = _sync_tree(project, _fresh(project))
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if decision == "deny":
            shown = command if isinstance(command, str) else str(tool_input.get("file_path") or tool_input.get("notebook_path") or tool or "")
            row = {"at": _now(), "도구": tool, "시도": shown.strip()[:300], "결과": "거절", "까닭": (reason or "").strip().splitlines()[0][:160] if (reason or "").strip() else ""}
            if ASKS_PERMISSION.search(reason or ""):  # 4회차 F5e 중-7: 막는 글이 사용자 허락을 받으라고 한 막힘 — 답 끝 묻기 검사(decision_gate)가 이 일을 여쭙는 것을 막지 않게 표시한다
                row["허락 필요"] = True
            with open(os.path.join(project, ATTEMPTS), "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if isinstance(command, str) and command.strip():
                old = data["거절"].get(key_of(command)) or {}
                data["거절"][key_of(command)] = {"사유": _sig(reason), "횟수": old.get("횟수", 0) + 1 if old.get("사유") == _sig(reason) else 1}
        elif tool in FILE_TOOLS:
            data["횟수"], data["거절"] = {}, {}  # 파일을 고치고 나면 같은 명령도 결과가 달라질 수 있다 — 처음부터 센다
        elif isinstance(command, str):
            data["거절"].pop(key_of(command), None)  # 막히지 않고 지나갔으면 더는 거절된 명령의 되풀이가 아니다
            if kind_of(command, project):
                data["횟수"][key_of(command)] = data["횟수"].get(key_of(command), 0) + 1
        _save(project, data)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:after", _err, project)
        pass  # 되풀이 기록을 못 쓰면 이번 부름은 세지 않고 지나간다(한도가 늦게 걸리는 한계) · 막는 판정은 이미 났다


FAIL_NAME = re.compile(r"^(?:FAIL|ERROR):\s+(\S+)|^FAILED\s+(\S+)|^\s*(\S+)\s+FAILED\b|File \"[^\"]*[\\/](test[^\\/\"]*)\", line \d+, in (\w+)", re.M)


# shortcut: 깨진 시험의 이름은 unittest · pytest 가 적는 꼴(FAIL: 이름 · FAILED 이름 · 시험 파일의 역추적 줄)에서만 읽는다 — 이름을 적지 않는 시험 실행기는 숫자를 지운 출력 끝으로 가르고, 같은 시험이 다른 까닭으로 깨져도 같은 문제로 센다, 고칠 때 = 그런 시험 실행기가 쓰일 때
def failed_names(tail):
    """시험 실패 출력의 끝 글 → 깨진 시험 이름들(읽지 못하면 빈 집합)."""
    out = set()
    for m in FAIL_NAME.finditer(tail or ""):
        out.add("::".join(g for g in m.groups() if g))
    return out


def record_failure(project, command, code, tail):
    """시험 실행이 실패했다: 같은 모양(종료 코드 + 끝 출력)이 이어지면 횟수를 올리고 아니면 1부터 다시 센다. 시도기록에 무엇을 했고 어떻게 됐는지를 남긴다."""
    names = failed_names(tail)
    if names:  # F18 REQ-H07-54: 깨진 시험의 이름을 읽을 수 있으면 출력 속 숫자 · 값이 매번 달라도 같은 문제로 센다
        steady = "|".join(sorted(names))
    else:
        steady = re.sub(r"\b\d+\.\d+s?\b|0x[0-9a-fA-F]+|\b\d{1,2}:\d{2}:\d{2}\b", "#", tail)  # 걸린 시간 · 주소 · 시각은 돌릴 때마다 달라 같은 실패를 다르게 보이게 하므로 뺀다(이름을 못 읽는 출력은 그 밖의 숫자가 다르면 다른 실패로 본다)
    digest = hashlib.sha1(f"{code}\n{steady}".encode("utf-8", "replace")).hexdigest()[:12]
    data = _fresh(project)
    fail = data["실패"]
    fail["횟수"] = fail.get("횟수", 0) + 1 if fail.get("지문") == digest else 1
    fail["지문"] = digest
    if fail["횟수"] >= FAIL_STOP and not fail.get("멈춘 때"):
        fail["멈춘 때"] = (datetime.now() - timedelta(seconds=1)).isoformat(timespec="microseconds")  # 이 때 뒤에 온 말씀이 멈춤에 대한 논의여야 풀린다(말씀 시각이 초 단위라 한 초 일찍 잡는다)
        fail["멈춘 판"] = _tree_print(project)  # K18b REQ-H07-259: 멈춘 때의 코드 상태 — 저장 길목이 멈춘 뒤 코드가 바뀌었는지 이것과 견준다
    elif fail["횟수"] < FAIL_STOP:
        fail.pop("멈춘 때", None)
        fail.pop("논의 안 된 까닭", None)
    _save(project, data)
    try:
        with open(os.path.join(project, ATTEMPTS), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"at": _now(), "도구": "test-run", "시도": command.strip()[:300], "결과": "실패", "까닭": (tail.strip().splitlines() or [""])[-1][:160],
                                "같은 실패 연속": fail["횟수"]}, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:record_failure", _err, project)
        pass  # 실패 시도 기록을 못 쓰면 줄은 남지 않지만 같은 실패 연속 횟수(fail)는 그대로 돌려준다
    return fail["횟수"]


EXIT_KEYS = ("exit_code", "exitCode", "returncode", "return_code", "code")


# shortcut: 실행 뒤 훅이 받는 결과 꼴은 Claude Code 문서의 PostToolUse · PostToolUseFailure 입력(tool_response 의 종료 코드 칸 · 실패 훅의 error 글)을 따라 읽는다 — 이 PC 에서 실제 부름으로 본 적은 없고(시험은 문서 꼴의 가짜 입력), 종료 코드를 안 주는 도구 결과는 실패로 읽지 못한다, 고칠 때 = 실제 부름의 입력 꼴이 다르게 확인될 때
def record_command_result(project, data):
    """F18 REQ-H07-105: 실행 뒤 훅(PostToolUse · PostToolUseFailure)이 받은 명령 결과가 실패면 무엇을 했고 어떻게 됐는지를 시도기록에 남긴다(아무 명령 · 시험 실행은 test-run 이 따로 남기므로 뺀다) → 남겼는가."""
    tool_input = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip() or TEST_RUN.search(command):
        return False
    resp = data.get("tool_response")
    code, text = None, ""
    if isinstance(resp, dict):
        code = next((resp[k] for k in EXIT_KEYS if isinstance(resp.get(k), int) and not isinstance(resp.get(k), bool)), None)
        text = "\n".join(str(resp.get(k) or "") for k in ("stderr", "stdout", "error", "output") if resp.get(k))
        if code is None and (resp.get("is_error") is True or resp.get("interrupted") is True):
            code = -1
    failed_event = data.get("hook_event_name") == "PostToolUseFailure"
    if not failed_event and code in (None, 0):
        return False
    text = text or str(data.get("error") or (resp if isinstance(resp, str) else ""))
    last = next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "")
    row = {"at": _now(), "도구": str(data.get("tool_name") or "Bash"), "시도": command.strip()[:300], "결과": "실패", "까닭": last[:160], "출처": "실행 뒤 훅"}
    if code is not None:
        row["종료 코드"] = code
    try:
        with open(os.path.join(project, ATTEMPTS), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("repeat_guard:record_command_result", _err, project)
        return False  # 기록을 못 쓰면 False 를 돌려 부른 쪽이 「못 남김」 으로 알 수 있다
    return True


def clear_failure(project):
    data = _fresh(project)
    data["실패"] = {}
    _save(project, data)


def stopped_code_changed(project):
    """K18b REQ-H07-259: 세 번 실패로 멈춘 뒤 코드 파일이 바뀌었으면 멈춤 기록(실패 칸), 아니면 None.
    명령 글자가 아니라 결과(멈춘 때의 코드 상태와 지금의 코드 상태)를 견주므로 sed · 리다이렉션 · 스크립트 · 파일 도구 어느 길로 고쳤든 같다. 부르는 곳 = core/save_records.py(저장 길목)."""
    fail = _fresh(project)["실패"]
    if fail.get("횟수", 0) < FAIL_STOP or not fail.get("멈춘 판"):
        return None
    now = _tree_print(project)
    return fail if now and now != fail["멈춘 판"] else None


def failure_streak(project):
    return _fresh(project)["실패"].get("횟수", 0)


def stop_text_for_test_run(project):
    n = failure_streak(project)
    return _stop_msg(f"시험이 같은 모양으로 {n}번 연속 실패했는데 또 돌리려 했습니다(같은 실패의 되풀이, 세 번 실패).",
                     "같은 시험을 같은 모양으로 계속 실패시키면 시간과 사용량만 씁니다. 원인 짐작이 틀렸을 수 있어 접근 방법 자체를 다시 봐야 합니다.") + _held_note(_fresh(project))


def decide_file(tool, tool_input, project, cwd=None):
    """F18 REQ-H07-54: 같은 모양의 시험 실패가 세 번 이어졌으면(시험 실행 기록에서 센 것 · 버그를 열었는지와 상관없이) 코드 · 시험 파일 고치기를 멈추고 논의로 돌린다 → (결정, 글).
    글 파일은 지나간다(논의 내용을 적을 수 있게). 풀리는 길 = 멈춤에 대한 논의 말씀(_held)."""
    if tool not in FILE_TOOLS or failure_streak(project) < FAIL_STOP:
        return "allow", ""
    import bug_fix
    from repo_guard import CODE_SUFFIXES
    rel = bug_fix._target(tool_input, cwd, project)
    if rel is None or not rel.lower().endswith(CODE_SUFFIXES):
        return "allow", ""
    return "deny", _stop_msg(f"시험이 같은 모양으로 {failure_streak(project)}번 연속 실패했는데 코드 · 시험 파일({rel})을 또 고치려 했습니다(같은 실패의 되풀이, 세 번 실패).",
                             "같은 방법을 되풀이하면 시간과 사용량만 쓰고 틀린 짐작이 굳어집니다. 접근 방법 자체를 다시 봐야 합니다.") + _held_note(_fresh(project))


MIN_RETHINK = 20  # 글자 — 무엇이 틀렸고 무엇을 다르게 할지 한두 문장


def rethink(project, text):
    """2026-11-29 공개 재검증 관점 1-3: 세 번 실패 멈춤을 AI 가 다시 본 글로 푼다 → (풀림, 알릴 글). 멈춤 자체는 남는다(같은 방법을 세 번 되풀이하지 못한다)."""
    data = _fresh(project)
    if data["실패"].get("횟수", 0) < FAIL_STOP:
        return False, "지금은 세 번 실패로 멈춘 상태가 아닙니다."
    if len((text or "").strip()) < MIN_RETHINK:
        return False, "다시 본 내용이 너무 짧습니다. 무엇이 틀렸다고 보고 무엇을 다르게 할지 한두 문장으로 적습니다."
    data["다시 본 것"] = (data.get("다시 본 것") or []) + [{"at": datetime.now().isoformat(timespec="seconds"), "내용": text.strip(), "횟수": data["실패"].get("횟수")}]
    data["실패"] = {}
    _save(project, data)
    return True, "접근을 다시 본 내용을 남겼고 멈춤이 풀렸습니다. 답에 무엇을 바꿨는지 쉬운 말로 알립니다."


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="세 번 실패 멈춤을 다시 본 글로 푼다")
    ap.add_argument("command", choices=("rethink",))
    ap.add_argument("--text", required=True)
    ap.add_argument("--project", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    ns = ap.parse_args()
    done, msg = rethink(ns.project, ns.text)
    sys.stdout.buffer.write((msg + "\n").encode("utf-8"))
    sys.exit(0 if done else 1)
