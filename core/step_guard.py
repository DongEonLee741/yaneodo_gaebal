"""4회차 F3a T4-B057 REQ-H07-43 — 옮기기 · 지우기 · 올리기가 이어질 때는 앞 단계 결과를 실제로 본 기록이 있은 뒤에 다음 단계를 한다.

두 길을 막는다.
- 한 줄 안: 옮기기 뒤에 지우기 · 올리기, 지우기 뒤에 올리기, 올리기 뒤에 지우기 · 올리기가 한 줄에 이어 붙으면(`cp a b && rm a` · `rm x; git push`) 앞 단계 결과를 볼 틈이 없어 막는다.
  (옮기기 뒤 옮기기 · 지우기 뒤 지우기는 이어도 되는 평범한 일이라 막지 않는다. 종료 코드가 성공이라는 것(`&&`)은 「결과를 실제로 본」 것이 아니다.)
- 부름 사이: 옮기기 · 지우기 · 올리기를 한 명령이 지나간 뒤, 위 짝이 되는 다음 단계는 그 사이에 읽기 도구(Read · Grep · Glob) 또는 읽기만 하는 명령(ls · cat · git status …)이 한 번 있어야 지나간다.
  기록 = 프로젝트 폴더 단계확인.json(이 모듈만 씀 · core/protect_guard.py 가 AI 의 손을 막음). 막혀서 실행되지 않은 부름은 앞 단계로 세지 않는다(after 가 최종 결정을 본다).
  G13b REQ-H07-43: 읽기는 앞 단계가 다룬 파일 · 폴더(옮기거나 지운 이름)를 가리켜야 확인으로 센다 — 상관없는 파일 읽기 · 아무것도 가리키지 않는 맨 ls 는 결과를 본 것이 아니다(git 읽기 명령은 늘 센다).
  파이썬 · 노드 한 줄 코드(`python -c "os.remove('a')"`)로 지우기 · 옮기기를 하는 길도 같은 단계로 센다.
부르는 곳 = adapters/claude-code/hook.py (decide → 판정 · after → 기록). 시험 = adapters/claude-code/test_round4_f3a.py.
"""
import json
import os
import re
import time

STATE = "단계확인.json"
EXPIRE = 6 * 3600  # 이만큼 지난 앞 단계는 잊는다(오래전 일에 새 일이 발목 잡히지 않게)
MOVE = {"mv", "move", "move-item", "mi", "cp", "copy", "copy-item", "cpi", "robocopy", "xcopy", "rename", "ren", "rename-item", "rni"}
DELETE = {"rm", "del", "erase", "rmdir", "rd", "remove-item", "ri", "unlink", "shred"}
UPLOAD = {"scp", "rsync", "sftp"}
GIT_KIND = {"mv": "옮기기", "rm": "지우기", "clean": "지우기", "push": "올리기"}
UPLOAD_PAIRS = {"npm": "publish", "twine": "upload", "docker": "push", "gh": "release", "firebase": "deploy"}
GATED = {"지우기": ("옮기기", "올리기"), "올리기": ("옮기기", "지우기", "올리기")}  # 다음 단계 → 앞에 있으면 확인이 필요한 단계들
READ_NAMES = {"ls", "dir", "cat", "type", "head", "tail", "less", "more", "grep", "rg", "findstr", "select-string", "get-content", "gc", "get-childitem", "gci", "pwd", "wc",
              "stat", "find", "tree", "du", "diff", "cmp", "test-path", "test"}
READ_GIT = {"status", "log", "diff", "show", "ls-files", "branch", "rev-parse", "remote"}
READ_TOOLS = ("Read", "Grep", "Glob")
GIT_VALUE_FLAGS = {"-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"}  # 값을 따로 받는 git 깃발(-C 는 대소문자를 가려 아래에서 따로 봄) — 값을 하위 명령으로 읽지 않는다(회차 끝 리뷰 1 중-2)
SAY = {"옮기기": "옮기기(복사 · 이동)", "지우기": "지우기", "올리기": "올리기(내보내기 · 배포)"}


def git_sub(words):
    """git 낱말(이름 포함) → 하위 명령(소문자). `git -C <폴더> push` · `git -c 키=값 push` 처럼 값을 받는 깃발이 앞에 와도 하위 명령을 찾는다. 없으면 빈 글."""
    i = 1
    while i < len(words):
        w = str(words[i]).strip("'\"")
        if w == "-C" or w.lower() in GIT_VALUE_FLAGS:
            i += 2
        elif w.startswith("-"):
            i += 1
        else:
            return w.lower()
    return ""


def _find_deletes(words):
    """find 가 찾은 것을 지우는가: -delete · -exec(-execdir) rm|del|unlink…"""
    low = [str(w).strip("'\"").lower() for w in words]
    if "-delete" in low:
        return True
    return any(w in ("-exec", "-execdir", "-ok", "-okdir") and i + 1 < len(low) and low[i + 1].replace("\\", "/").rsplit("/", 1)[-1] in DELETE for i, w in enumerate(low))


INLINE_CODE = re.compile(r"(?i)\b(?:python3?|py|node|nodejs)(?:\.exe)?\s+(?:-[\w-]+\s+)*(?:-c|-e|--eval)\b")  # 한 줄 코드를 실행하는 부름
INLINE_DELETE = re.compile(r"os\.(?:remove|unlink|rmdir|removedirs)\b|shutil\.rmtree|\.unlink\(|\brmtree\(|fs\.(?:unlink|rm|rmdir)(?:Sync)?\b|rimraf")
INLINE_MOVE = re.compile(r"shutil\.(?:move|copy2?|copyfile|copytree)\b|os\.(?:rename|replace)\b|fs\.(?:rename|copyFile|cp)(?:Sync)?\b")
CALL_STRINGS = re.compile(r"""(?:\(|,)\s*[rfb]?(['"])([^'"\n]+?)\1""")  # 함수 부름의 글자 인자(os.remove('a.txt') · shutil.move('a', 'b'))


def _inline_steps(command):
    """한 줄 코드로 지우기 · 옮기기를 하는 부름 → [(종류, 글, 다룬 이름들)] — 셸 낱말로는 보이지 않는 길."""
    m = INLINE_CODE.search(command)
    if not m:
        return []
    code = command[m.end():]
    kind = "지우기" if INLINE_DELETE.search(code) else "옮기기" if INLINE_MOVE.search(code) else None
    if not kind:
        return []
    return [(kind, "한 줄 코드: " + " ".join(code.split())[:80], [s for _, s in CALL_STRINGS.findall(code)][:8])]


def _steps(command):
    """명령 글 → [(종류, 단순 명령 글, 다룬 이름들)] — 따옴표 속 글(echo · git commit -m …)은 명령이 아니라 글이라 뺀다. 다룬 이름이 없으면 빈 목록(git 은 읽기 명령이 늘 확인)."""
    from shell_words import commands, is_text_only
    out = []
    for c in commands(command):
        if is_text_only(c):
            continue
        name = str(c.get("name") or "").lower()
        words = [str(w).strip("'\"") for w in c.get("words") or []]
        rest = [w for w in words[1:] if not w.startswith("-")]
        kind = "옮기기" if name in MOVE else "지우기" if name in DELETE else "올리기" if name in UPLOAD else None
        if name == "git":
            kind = GIT_KIND.get(git_sub(words))
        elif name == "find" and _find_deletes(words):
            kind = "지우기"
        elif UPLOAD_PAIRS.get(name) and rest and rest[0].lower() == UPLOAD_PAIRS[name]:
            kind = "올리기"
        if kind:
            subword = 1 if UPLOAD_PAIRS.get(name) else 0  # npm publish <폴더> 의 publish 는 이름이 아니다
            out.append((kind, " ".join(words), [] if name in ("git", "find") else rest[subword:][:8]))
    return out + _inline_steps(command)


def _read_only(command):
    from shell_words import commands, is_text_only
    cmds = [c for c in commands(command) if not is_text_only(c)]
    if not cmds:
        return False
    for c in cmds:
        name = str(c.get("name") or "").lower()
        words = [str(w).strip("'\"") for w in c.get("words") or []]
        if name == "git":
            if git_sub(words) not in READ_GIT:
                return False
        elif name not in READ_NAMES or (name == "find" and _find_deletes(words)):
            return False
    return True


def _load(project):
    try:
        with open(os.path.join(project, STATE), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("step_guard:_load", _err, project)
        pass  # 깨진 기록은 앞 단계가 없는 것으로 본다 — 그 사이의 앞 단계 확인 검사는 한 번 걸리지 않는 한계 · 기록(단계확인.json)은 protect_guard 가 지켜 AI 가 손으로 고칠 수 없고 6시간 뒤 잊는 임시 표지라 오류로 멈추면 막다른 길이 된다
    return {}


def _save(project, data):
    path = os.path.join(project, STATE)
    try:
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("step_guard:_save", _err, project)
        pass  # 기록을 못 쓰면 이번 앞 단계가 남지 않아 다음 단계의 확인 검사가 한 번 걸리지 않는 한계다 · 훅이 after 를 try 로 감싸 일은 막지 않는다(hook.py 503 줄 부근)


def _msg(what, why, ai):
    return ("이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what} 아직 실행된 것은 없습니다.\n"
            f"까닭: {why}\n"
            "사용자가 하실 일: 하실 일이 없습니다.\n"
            f"AI 가 할 일: {ai}")


def decide(command, project):
    """셸 명령 글 → (결정, 글)."""
    steps = _steps(command)
    for i, (later, text, _names) in enumerate(steps):
        if later not in GATED:
            continue
        early = next(((k, t) for k, t, _n in steps[:i] if k in GATED[later]), None)
        if early:
            return "deny", _msg(f"한 줄에 앞 단계({SAY[early[0]]}: {early[1]})와 다음 단계({SAY[later]}: {text})가 이어 붙어 있습니다. 앞 단계 결과를 보기 전에 다음 단계가 시작됩니다.",
                                "앞 단계가 정말 성공했는지 결과를 본 뒤에 다음 단계를 해야 합니다. 옮기기가 실패했는데 지우기가 이어지면 원본만 사라지고, 올리기가 덜 된 채 지우기가 이어지면 되돌릴 수 없습니다.",
                                "앞 단계만 따로 부르고, 결과를 파일 읽기 · ls 같은 읽기로 확인한 뒤에 다음 단계를 따로 부릅니다.")
    data = _load(project)
    pending = data.get("앞 단계")
    first = next(((k, t) for k, t, _n in steps if k in GATED), None)
    if first and pending and not pending.get("확인") and time.time() - pending.get("at", 0) < EXPIRE and pending.get("종류") in GATED[first[0]]:
        names = [n for n in pending.get("이름") or [] if isinstance(n, str)][:4]
        where = f"앞 단계가 다룬 {' · '.join(names)} 을(를) 가리켜 " if names else ""
        return "deny", _msg(f"앞 단계({SAY[pending['종류']]}: {pending.get('명령')})의 결과를 본 기록이 없는데 다음 단계({SAY[first[0]]}: {first[1]})를 시작하려 했습니다.",
                            "앞 단계가 정말 성공했는지 결과를 실제로 본 뒤에 다음 단계를 해야 하기 때문입니다. 앞 단계와 상관없는 파일을 읽거나 아무것도 가리키지 않는 ls 는 결과를 본 것으로 세지 않습니다.",
                            f"{where}파일 읽기 · ls <이름> · git status 같은 읽기로 먼저 확인합니다(확인한 결과가 틀렸으면 다음 단계로 가지 않고 고칩니다). 그다음 이 명령을 다시 부릅니다.")
    return "allow", ""


def _norm_path(text):
    return str(text).strip("'\"").replace("\\", "/").lower().rstrip("/")


GLOB = re.compile(r"[*?\[]")


def _touches(name, seen):
    """앞 단계가 다룬 이름(name)을 읽은 글(seen: 읽은 경로 · 명령 인자)이 가리키는가: 파일 이름이 들어 있거나 · 그 폴더 이름이 들어 있거나 · 읽은 곳이 그 위 폴더(. 포함)다."""
    t, x = _norm_path(name), _norm_path(seen)
    if not t or not x:
        return False
    base, parent = t.rsplit("/", 1)[-1].rsplit(":", 1)[-1], (t.rsplit("/", 1)[0] if "/" in t else "")
    folder = parent.rsplit("/", 1)[-1]
    if base and not GLOB.search(base) and base in x:
        return True
    if folder and not GLOB.search(folder) and folder in x:
        return True
    return (x == "." and "/" not in t) or (len(x) > 1 and t.startswith(x + "/"))


def _usable(name):
    t = _norm_path(name)
    base = t.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    return bool(t) and not (GLOB.search(base) and ("/" not in t or GLOB.search(t.rsplit("/", 1)[0])))


def _confirms(pending, texts, git_read=False):
    """읽은 글들이 앞 단계의 결과를 본 것인가. 다룬 이름을 알 수 없으면(이름이 없거나 모두 와일드카드) 읽기 한 번이면 되고, git 읽기 명령은 늘 센다."""
    names = [n for n in pending.get("이름") or [] if isinstance(n, str) and _usable(n)]
    return git_read or not names or any(_touches(n, s) for n in names for s in texts)


def after(project, tool, tool_input, decision):
    """최종 결정이 막힘이 아닐 때만 기록한다: 읽기면 앞 단계를 확인한 것으로, 옮기기 · 지우기 · 올리기가 지나갔으면 새 앞 단계로 적는다."""
    if decision == "deny":
        return
    try:
        data = _load(project)
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if tool in READ_TOOLS:
            if data.get("앞 단계") and _confirms(data["앞 단계"], [str(v) for v in tool_input.values() if isinstance(v, str)]):
                data["앞 단계"]["확인"] = True
                _save(project, data)
            return
        if not isinstance(command, str):
            return
        steps = _steps(command)
        if steps:
            kind, text, names = steps[-1]
            _save(project, {"앞 단계": {"종류": kind, "명령": text[:200], "at": time.time(), "확인": False, "이름": names}})
        elif data.get("앞 단계") and _read_only(command):
            from shell_words import commands, is_text_only
            words, git_read = [], False
            for c in commands(command):
                if is_text_only(c):
                    continue
                git_read = git_read or str(c.get("name") or "").lower() == "git"
                words += [str(w).strip("'\"") for w in (c.get("words") or [])[1:] if not str(w).startswith("-")]
            if _confirms(data["앞 단계"], words, git_read):
                data["앞 단계"]["확인"] = True
                _save(project, data)
    except Exception as _err:  # 기록 실패는 일을 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
