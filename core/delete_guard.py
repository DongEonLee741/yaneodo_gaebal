"""작업 폴더 밖 · 홈 폴더 · 드라이브 맨 위 · 어느 곳인지 알 수 없는 곳을 지우는 명령을 막는다(T1-B005 REQ-H01-54).

허락이 있어도 풀리지 않는다 — 탈출구(unblock.json · core/unblock.py)를 부르지 않는다.
결정 = decide(command, project, cwd=None) → ("allow", "") 또는 ("deny", 알림 글).
부르는 곳 = adapters/claude-code/hook.py · 시험 = adapters/claude-code/test_hook.py(DeleteGuard).
"""
import os
import re

from shell_words import commands, name_of


DELETE = {"rm", "rmdir", "del", "erase", "rd", "remove-item", "ri", "unlink", "shred", "rimraf"}
CMD_SWITCH = {"del", "erase", "rd", "rmdir"}  # 이 넷에서만 /s · /q 같은 빗금 한 글자를 옵션으로 본다(rmdir = cmd 의 rd 와 같은 명령)
PATH_OPTS = {"path", "literalpath", "lp", "pspath"}  # 이 옵션의 다음 낱말이 지울 곳이다
VALUE_OPTS = {"erroraction", "ea", "warningaction", "wa", "informationaction", "infa", "include", "exclude", "filter", "credential",
              "stream", "errorvariable", "ev", "outvariable", "ov", "pipelinevariable", "pv", "informationvariable", "iv",
              "warningvariable", "wv"}  # 값을 받는 공통 옵션: 다음 낱말은 값이지 지울 곳이 아니다
SWITCH_OPTS = {"confirm", "whatif", "recurse", "force", "verbose", "debug"}  # -Confirm:$false 처럼 켜고 끄는 옵션: 값은 지울 곳이 아니다
MOVE = {"cd", "pushd", "popd", "chdir", "set-location", "sl", "push-location", "pop-location"}  # 폴더를 옮김
WILD = re.compile(r"[*?\[]")


def _targets(text):
    """지울 곳 낱말 하나 → 쉼표로 나눈 낱개(PowerShell 쉼표 목록 build,C:\\Windows · 'build','x' 꼴). 빈 것은 뺀다."""
    return [x.strip("'\"") for x in text.split(",") if x.strip("'\"")]


def _inside(path, proj, strict):
    """path 가 작업 폴더(proj · 정규화된 꼴) 안쪽인가. strict 이면 작업 폴더 자신은 안쪽이 아니다."""
    p = os.path.normcase(os.path.realpath(path))
    if p == proj:
        return not strict
    return p.startswith(proj.rstrip(os.sep) + os.sep)


def _plain(raw, home):
    """따옴표 · ~ · Git Bash 드라이브 꼴을 글자 그대로의 경로로 고친다. 변수 · 명령 치환 · 중괄호 · ~사람이름처럼 어느 곳인지 모르면 None."""
    t = raw.strip("'\"")
    if re.search(r"[$`%{}]", t) or (t.startswith("~") and t != "~" and t[:2] not in ("~/", "~\\")):
        return None
    if t == "~" or t[:2] in ("~/", "~\\"):
        t = home + t[1:]
    if os.name == "nt" and re.match(r"/[A-Za-z](/|$)", t):  # Git Bash 의 드라이브 경로 /c/... → C:/...
        t = t[1].upper() + ":/" + t[3:]
    return t


def _absolute(t):
    return os.path.isabs(t) or bool(re.match(r"[A-Za-z]:", t))


def _bad(raw, base, proj, home, strict=True):
    """지울 대상 하나를 막는 까닭: 「unknown」(어느 곳인지 모름) · 「outside」(작업 폴더 밖 · 작업 폴더 자신) · 지나가면 None.
    base = 지금 기준 폴더(cd 로 옮긴 뒤면 옮긴 곳 · None 이면 옮긴 뒤인데 옮긴 곳을 모름)."""
    t = _plain(raw, home)
    if t is None:
        return "unknown"
    if base is None and not _absolute(t):  # 옮긴 뒤의 상대 경로 = 어디인지 모름
        return "unknown"
    here = proj if base is None else base
    parts = re.split(r"[\\/]", t)
    if WILD.search(t):  # 와일드카드: 첫 와일드카드 조각 앞까지의 폴더가 작업 폴더 안이거나 작업 폴더 자신이면 지나간다
        if ".." in parts:  # ../*/x 처럼 상위 폴더와 함께 있으면 어디인지 모름
            return "unknown"
        k = next(i for i, p in enumerate(parts) if WILD.search(p))
        pre = t[: sum(len(p) + 1 for p in parts[:k])]
        return None if _inside(os.path.join(here, pre or "."), proj, strict=False) else "outside"
    return None if _inside(os.path.join(here, t), proj, strict=strict) else "outside"


def _moved(words, base, proj, home):
    """cd 류 명령이 옮기는 곳(새 기준 폴더) · 모르면 None. 글자 그대로의 경로 하나만 안다(/d · -P · -L 깃발은 뺀다)."""
    args = [w for w in words[1:] if w.lower() not in ("/d", "-p", "-l")]
    if len(args) != 1:  # 인자가 없거나 여럿(cd 만 치면 홈 폴더)
        return None
    t = _plain(args[0], home)
    if t is None or WILD.search(t) or t[:1] == "-":  # 변수 · 와일드카드 · cd - 는 어디인지 모름
        return None
    if base is None and not _absolute(t):
        return None
    return os.path.realpath(os.path.join(proj if base is None else base, t))


def _find_starts(args):
    """find 의 시작 폴더: 이름 바로 뒤의 낱말 가운데 - ( ! 로 시작하지 않는 것들 · 없으면 현재 폴더(.)."""
    starts = []
    for w in args:
        if w[:1] in ("-", "(", "!"):
            break
        starts.append(w)
    return starts or ["."]


CAUSE = {
    "outside": "작업 폴더 밖이거나 작업 폴더 전체를 지우려는 명령입니다. 홈 폴더 · 드라이브 맨 위 · 작업 폴더 밖은 되돌릴 수 없어서, 사용자의 허락이 있어도 실행하지 않습니다.",
    "unknown": "어느 곳을 지우는지 알 수 없습니다(폴더를 옮긴 뒤의 상대 경로 · 변수 · 명령 치환 · 앞 명령이 정하는 대상 등). 알 수 없는 곳은 되돌릴 수 없을 수 있어서, 사용자의 허락이 있어도 실행하지 않습니다.",
}


def _alert(target, project, cause):
    return "\n".join([
        f"이 명령만 멈췄습니다. 작업 폴더 밖이나 어느 곳인지 알 수 없는 곳({target})을 지우려는 명령입니다.",
        f"까닭: {CAUSE[cause]}",
        "사용자가 하실 일: AI 에게 왜 지우려 했는지 먼저 물어보시고, 까닭을 모르면 지우지 마십시오.",
        f"AI 가 할 일: 작업 폴더({project}) 안의 경로만 글자 그대로 적어 지웁니다. 폴더를 옮긴다면 옮긴 곳이 작업 폴더 안인지 먼저 확인합니다. 이 막힘은 허락 기록이나 탈출구로 풀리지 않습니다.",
        "서버 폴더에 올렸던 것을 되돌리려던 것이라면(G6d): 프레임워크는 서버의 파일을 지우지 않습니다. 지우는 대신 앞 판을 다시 올립니다 — 사용자께 되돌려도 되는지 쉬운 말로 여쭌 뒤 `python framework/core/versions.py restore <돌아갈 버전>` 으로 프로젝트의 파일을 앞 판으로 돌리고, 설계 계획에 적힌 올리기 방법으로 그 판을 다시 올립니다. 서버에 남은 파일을 정말 지워야 하면 사용자가 직접 지우십시오.",
    ])


def delete_targets(name, words):
    """지우기 명령(이름 · 낱말)이 지울 곳 낱말 목록(옵션 · 옵션 값은 뺀다) — decide 와 recursive_delete 가 함께 쓴다(F09)."""
    switch = name in CMD_SWITCH
    targets, ends, args, i = [], False, words[1:], 0
    while i < len(args):
        w = args[i]
        i += 1
        named = re.match(r"^-([A-Za-z]+):(.+)$", w)
        if not ends and w == "--":
            ends = True
        elif ends:
            targets.extend(_targets(w))
        elif named:  # -Path:값 꼴은 값이 대상 · -ErrorAction:값 · -Confirm:$false 처럼 값을 받거나 켜고 끄는 옵션이면 값은 대상이 아니다
            if named.group(1).lower() not in VALUE_OPTS | SWITCH_OPTS:
                targets.extend(_targets(named.group(2)))
        elif w.startswith("-") or (switch and re.match(r"/[A-Za-z]$", w)):  # 옵션 · 옵션이 받는 값
            key = w.lstrip("-").lower()
            if key in PATH_OPTS and i < len(args):
                targets.extend(_targets(args[i]))
                i += 1
            elif key in VALUE_OPTS and i < len(args):
                i += 1
        else:
            targets.extend(_targets(w))
    return targets


# shortcut: 한계 = 다른 언어 안의 지우기(python shutil.rmtree · node fs.rm) · find -delete · git clean · rsync --delete · 별칭과 함수로 바꾼 이름은 못 막음 · 따옴표 안에서 이음 기호로 갈린 명령(bash -c "cd / && rm x")은 폴더 옮김을 놓칠 수 있음 · 따옴표 안에 지우기 글이 든 커밋 글 등은 잘못 막음, 까닭 = 다른 언어 · 도구 안의 지우기는 모두 가르려면 셸 밖 해석이 필요해 이 판정의 범위를 넘고 `git clean` 은 위험한 명령 기본 목록이 따로 막는다, 다시 볼 조건 = 지우기 사고나 잘못 막힌 일이 실제로 나올 때
def decide(command, project, cwd=None):
    """지울 명령이 작업 폴더 밖이나 어느 곳인지 모르는 곳을 가리키면 막는다. 기준 폴더 = cwd(없으면 project)."""
    base = cwd or project  # 지금 기준 폴더 · None = cd 로 옮긴 뒤 옮긴 곳을 모름
    proj = os.path.normcase(os.path.realpath(project))
    home = os.path.expanduser("~")
    cmds = commands(command)  # 명령 이름이 오는 자리의 명령만 본다(echo rm · npm uninstall rimraf 는 지우기가 아니다)
    for c in cmds:  # 같은 명령 줄 안에서 cd 가 나온 순서대로 기준 폴더를 옮긴다(T1-C9 A6)
        name, words = c["name"], c["words"]
        if name == "find":  # 지울 것을 find 가 정한다(-delete · -exec 뒤의 지우기 명령) · 시작 폴더가 모두 작업 폴더 안(자신 포함)이면 지나간다
            low = [w.lower() for w in words]
            if "-delete" in low or any(x in ("-exec", "-execdir", "-ok") and k + 1 < len(words) and name_of(words[k + 1]) in DELETE
                                       for k, x in enumerate(low)):
                causes = [_bad(s, base, proj, home, strict=False) for s in _find_starts(words[1:])]
                if any(causes):
                    return "deny", _alert("다른 명령(find)이 정하는 곳", project, next(x for x in causes if x))
            continue
        if name in MOVE:
            base = _moved(words, base, proj, home)
            continue
        if c["unknown"]:  # 내용을 읽을 수 없는 명령(인코딩된 PowerShell 등)은 이름과 관계없이 안에 지우기가 있을 수 있다
            return "deny", _alert("내용을 읽을 수 없는 명령이 정하는 곳", project, "unknown")
        if name not in DELETE:
            continue
        if c["fed"]:  # 앞 명령이 넘겨주는 곳을 지운다 → 모름
            return "deny", _alert("앞 명령이 넘겨주는 곳", project, "unknown")
        targets = delete_targets(name, words)
        if not targets:  # 대상이 없는 지우기 = 앞 명령이 지울 것을 정함 → 모름
            return "deny", _alert("앞 명령이 넘겨주는 곳", project, "unknown")
        for w in targets:
            cause = _bad(w, base, proj, home)
            if cause:
                return "deny", _alert(w, project, cause)
    return "allow", ""
