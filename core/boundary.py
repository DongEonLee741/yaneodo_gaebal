"""4회차 F2b T4-B013 REQ-H01-56 — 사용자가 말로 정한 경계(「이건 건드리지 마」 · 「지금은 고치지 마」)를 기계가 지키는 규칙으로 바꿔 두고, 그 경로를 고치는 도구 호출을 막는다.

쓰는 법: python core/boundary.py <add|list|release|reset> ... --project <폴더>
  add --path <경로> --kind <건드리지 않음|지금은 고치지 않음> --record <사용자 말씀>   (경로는 프로젝트 폴더 기준 상대 경로 또는 절대 경로 · 폴더면 그 아래 전부)
  list
  release <경계 번호 K-n> --record <사용자 말씀>   (사용자가 풀어도 된다고 말씀하신 때만)
  reset --record <사용자 말씀>   (경계.json 이 깨졌을 때만 · 사용자가 다시 정하겠다고 말씀하신 때만 · 깨진 파일은 따로 보관)
기록 = 프로젝트 폴더의 경계.json(막는 장치의 기록 파일이라 AI 가 파일 도구 · 셸로 고치지 못한다 · 이 도구만 쓴다). 말씀기록.jsonl 이 있으면 --record 가 그 기록의 말씀과 통째로 같아야 한다.
막는 것: 파일 도구(Write · Edit …)와 셸 명령(protect_guard.shell_writes 가 쓰기로 읽는 것)이 경계 안의 경로를 고치거나 지우거나 옮기는 일. 읽기는 막지 않는다. 탈출구(unblock.json)는 없다 — 풀 수 있는 사람은 사용자뿐이다.
부르는 곳 = adapters/claude-code/hook.py · 말씀을 알아듣고 상기시키는 곳 = adapters/claude-code/prompt_hook.py · 시험 = adapters/claude-code/test_round4_f2b.py.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

BOUNDARY_FILE = "경계.json"
KINDS = ("건드리지 않음", "지금은 고치지 않음")
# 사용자가 경계를 말하는 낱말(상기용 · 알림만): 「고치지 마」 「건드리지 마세요」 「손대지 말고」. 「고치지 않아도 돼요」 같은 말은 잡지 않는다.
SAID = re.compile(r"(건드리지|손대지|손 대지|수정하지|고치지|바꾸지|지우지|삭제하지)\s*(마\b|마세요|마라|말아|말고|말기)")


def said_boundary(text):
    """사용자 말씀에 경계를 정하는 말이 있는가(낱말로만 봄 · shortcut: 다른 말투는 놓침, 고칠 때 = 놓침이 실제로 나올 때)."""
    return bool(SAID.search(text or ""))


FW_NAME = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 막는 글이 시키는 명령은 설치본(프로젝트 폴더 안의 프레임워크 폴더)에서 실제로 있는 경로여야 한다(회차 끝 리뷰 1 하-2)
CALL = f"python {FW_NAME}/core/boundary.py"


def broken(project):
    """경계.json 이 있는데 읽지 못하거나 꼴이 틀렸는가(회차 끝 리뷰 1 하-3: 깨진 기록이 모든 경계를 말없이 끄지 않게 · 파일이 아예 없는 것은 깨진 것이 아니다)."""
    path = os.path.join(project, BOUNDARY_FILE)
    if not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as _err:  # 경계 파일이 읽히지 않으면 깨진 것(True)으로 돌려준다 · 호출한 decide_file 이 쓰기를 막아 경계가 말없이 꺼지지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("boundary:broken", _err, project)
        return True
    return not (isinstance(data, dict) and isinstance(data.get("규칙"), list))


def _broken_reason():
    return ("이 변경만 멈췄습니다. 읽는 일과 다른 일은 계속하실 수 있습니다.\n"
            "무슨 일: 사용자가 말로 정하신 경계를 적어 둔 파일(경계.json)이 깨져서 어느 경로가 경계인지 알 수 없습니다. 아직 바뀐 것은 없습니다.\n"
            "까닭: 읽을 수 없는 기록을 없는 것으로 치면 사용자가 정하신 경계가 모두 말없이 꺼집니다. 그래서 고칠 때까지 쓰기를 막습니다.\n"
            "사용자가 하실 일: 경계를 다시 정해도 된다고 말씀해 주십시오(예: 「경계를 처음부터 다시 정하겠습니다」). 그 뒤에 지키고 싶은 곳을 다시 말씀해 주십시오.\n"
            f"AI 가 할 일: 사용자 말씀을 받으면 `{CALL} reset --record \"<말씀 그대로>\" --project <프로젝트 폴더>` 로 깨진 파일을 따로 보관하고 새로 시작합니다. 사용자가 경계로 정하셨던 곳은 다시 여쭈어 `add` 로 남깁니다. 말씀 없이 다시 시작하지 않습니다.")


def load(project):
    """경계 규칙 목록(파일이 없거나 깨졌으면 빈 목록 — 깨졌는지는 broken 이 따로 알리고 판정이 막는다)."""
    try:
        with open(os.path.join(project, BOUNDARY_FILE), encoding="utf-8-sig") as f:
            data = json.load(f)
        rules = data.get("규칙") if isinstance(data, dict) else None
    except (OSError, ValueError) as _err:  # 경계 파일이 없거나 깨졌으면 빈 목록이다 · 깨진 것은 broken() 이 따로 알리고 decide_file 이 쓰기를 막으므로 경계가 말없이 꺼지지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("boundary:load", _err, project)
        return []
    return [r for r in rules or [] if isinstance(r, dict) and r.get("경로")]


def active(project):
    return [r for r in load(project) if r.get("풂") is None]


def _norm(project, path):
    return os.path.normcase(os.path.realpath(os.path.normpath(os.path.join(project, os.path.expanduser(path)))))


def inside(project, path, rule):
    """경로가 규칙의 경로(파일이면 그 파일, 폴더면 그 아래 전부) 안인가."""
    n, r = _norm(project, path), _norm(project, rule.get("경로"))
    return n == r or n.startswith(r.rstrip(os.sep) + os.sep)


def _save(project, rules):
    with open(os.path.join(project, BOUNDARY_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"규칙": rules}, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _heard(project, record, strict=False):
    """record 가 말씀기록의 말씀과 통째로 같은가. strict(경계를 푸는 일)이면 말씀기록 파일이 없을 때도 지나가지 않는다 — AI 혼자 경계를 풀 수 없게(회차 끝 리뷰 1 4회차 같은 갈래 전수)."""
    if not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return not strict
    import spoken_log
    return bool(spoken_log.find_whole(project, record))


def add(project, path, kind, record):
    """→ (번호, 오류 글)."""
    if kind not in KINDS:
        return None, f"종류 「{kind}」 는 허용되지 않습니다({' · '.join(KINDS)} 가운데 하나)"
    if not (path or "").strip():
        return None, "경로가 비어 있습니다(어느 파일이나 폴더를 건드리지 않을지 적습니다)"
    if not (record or "").strip():
        return None, "사용자 말씀(--record)이 비어 있습니다(경계는 사용자가 말로 정합니다 · AI 가 지어 적지 않습니다)"
    if not _heard(project, record):
        return None, "--record 에 적은 말씀이 말씀기록(말씀기록.jsonl)의 어느 말씀과도 통째로 같지 않습니다(사용자께서 하신 말씀을 한 글자도 빼지 말고 그대로 적습니다)"
    rules = load(project)
    rid = f"K-{len(rules) + 1}"
    rules.append({"id": rid, "경로": path.strip(), "종류": kind, "말씀": record, "at": datetime.now().isoformat(timespec="seconds"), "풂": None})
    _save(project, rules)
    return rid, ""


def release(project, rid, record):
    """→ 오류 글('' 이면 풀림)."""
    rules = load(project)
    rule = next((r for r in rules if r.get("id") == rid), None)
    if rule is None:
        return f"경계 {rid} 가 없습니다(list 로 번호를 확인합니다)"
    if rule.get("풂") is not None:
        return f"경계 {rid} 는 이미 풀렸습니다"
    if not (record or "").strip() or not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return "풀어도 된다는 사용자 말씀(--record)이 없습니다(경계를 푸는 것은 사용자가 정합니다)"
    import spoken_log
    heard, why = spoken_log.fresh_last(project, record, after_at=rule.get("at"), last=True)  # 경계를 정한 뒤 하신 마지막 말씀만 받는다(회차 끝 리뷰 2 중-2 · 사용자가 정한 보호를 푸는 일이라 결정 장부에서도 위험 명령처럼 가장 나중 말씀만)
    if heard is None:
        return f"풀어도 된다는 사용자 말씀이 아닙니다 — {why}(경계를 푸는 것은 사용자가 정합니다)"
    rule["풂"] = {"기록": record, "at": datetime.now().isoformat(timespec="seconds")}
    _save(project, rules)
    return ""


def reset(project, record):
    """→ 오류 글('' 이면 새로 시작함). 경계 기록이 깨졌을 때만, 사용자가 다시 정하겠다고 한 말씀(말씀기록과 통째로 같음)이 있을 때만: 깨진 파일은 경계.json.깨진사본 으로 따로 두고 빈 규칙으로 시작한다."""
    if not broken(project):
        return "경계 기록이 깨지지 않았습니다(list 로 지금 경계를 확인합니다 · 푸는 것은 release)"
    if not (record or "").strip() or not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return "다시 정해도 된다는 사용자 말씀(--record)이 없습니다(깨진 기록을 새로 시작하는 것은 사용자가 정합니다)"
    import spoken_log
    try:  # 경계 기록이 깨진 때(파일을 마지막으로 바꾼 때) 뒤의 마지막 말씀만 받는다(회차 끝 리뷰 2 중-2: 옛 「좋아요」로 경계를 모두 지우지 못하게)
        broke = datetime.fromtimestamp(os.path.getmtime(os.path.join(project, BOUNDARY_FILE))).isoformat(timespec="seconds")
    except OSError as _err:  # 시각을 못 읽으면 모름(None)으로 두고 부르는 쪽이 그 조건을 걸지 않거나 더 엄격하게 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("boundary:reset", _err, project)
        broke = None
    heard, why = spoken_log.fresh_last(project, record, after_at=broke, last=True)  # 경계를 모두 지우는 일이라 가장 나중 말씀만(결정 장부 · 다섯 가지 「지우기」)
    if heard is None:
        return why
    src = os.path.join(project, BOUNDARY_FILE)
    os.replace(src, src + ".깨진사본")
    _save(project, [])
    return ""


def _reason(rule):
    when = "지금은 고치지 않기로 하신" if rule.get("종류") == KINDS[1] else "건드리지 않기로 하신"
    return ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: 사용자가 {when} 「{rule.get('경로')}」 을(를) 고치거나 지우거나 옮기려 합니다(경계 {rule.get('id')}).\n"
            f"사용자 말씀: {rule.get('말씀')}\n"
            "까닭: 사용자가 말로 정하신 경계는 기계가 지키는 규칙으로 바꿔 두었습니다. AI 가 마음대로 풀지 못합니다.\n"
            "사용자가 하실 일: 고쳐도 된다고 생각하시면 그렇게 말씀해 주십시오. 그대로 두시려면 아무 말씀도 하지 않으셔도 됩니다.\n"
            f"AI 가 할 일: 그 경로는 건드리지 않고 할 수 있는 다른 길을 먼저 찾습니다. 꼭 고쳐야 하면 무엇을 왜 고치려는지 쉬운 말로 사용자께 여쭙고, 풀어도 된다는 말씀을 받으면 "
            f"`{CALL} release {rule.get('id')} --record <받은 말씀 그대로> --project <프로젝트 폴더>` 로 푼 뒤에 고칩니다.")


def _first_hit(project, paths):
    rules = active(project)
    for p in paths:
        for rule in rules:
            if inside(project, p, rule):
                return rule
    return None


def decide_file(tool_input, project, cwd=None):
    """파일 도구 부르기 → (결정, 알림 글). 칸 = file_path · notebook_path."""
    if broken(project):
        return "deny", _broken_reason()
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip() or not active(project):
        return "allow", ""
    rule = _first_hit(project, [os.path.join(cwd or project, shown)])
    return ("deny", _reason(rule)) if rule else ("allow", "")


def _cd_bases(command, start):
    """명령 안의 cd · pushd · Set-Location 을 차례로 따라가며 상대 경로를 풀 수 있는 기준 폴더들과, 위치를 알 수 없는 cd(변수 · 대시 · 목적지 없음)가 있었는지(회차 끝 리뷰 1 중-8)."""
    import protect_guard
    from shell_words import commands
    bases, unknown, cur = [start], False, start
    for c in commands(command):
        if c.get("name") not in protect_guard.CD_NAMES:
            continue
        target = next((w.strip("'\"") for w in c.get("words", [])[1:] if not w.startswith("-")), None)
        if not target or protect_guard.UNSAFE.search(target) or target.startswith("~"):
            unknown = True
            continue
        cur = protect_guard._full(cur, target)
        bases.append(cur)
    return bases, unknown


ENV_CHDIR = re.compile(r"(?:^|[;&|(\s])env\s+(?:-\S+\s+|\w+=\S+\s+)*?(?:-C\s*|--chdir[=\s])(\S+)\s+([^;&|\n]*)")


def _delete_targets(command):
    """protect_guard.shell_writes 가 낱말로 내지 않는 지우기 · 옮기기 대상 → [(폴더 덧붙임 또는 "", 경로)] (회차 끝 리뷰 2 중-3):
    ① `find <시작 경로…> -delete` · `-exec rm` 의 시작 경로 ② `env -C <폴더> <지우기·옮기기 명령> …` 의 대상은 그 폴더 안(find 도 같다 · shell_words 는 env 의 -C 값을 명령 이름으로 읽어 글을 직접 본다).
    shortcut: 시작 경로가 경계의 윗폴더(예: `find . -delete`)면 경계 안을 지우는지 알 수 없어 지나간다(`-prune` 으로 경계를 빼는 정상 정리가 막다른 길이 되지 않게), 고칠 때 = 그런 우회가 실제로 나올 때."""
    from shell_words import commands, is_text_only
    from step_guard import DELETE, MOVE, _find_deletes

    def targets(where, words):
        name = words[0].lower() if words else ""
        if name == "find" and _find_deletes(words):
            starts = []
            for w in words[1:]:
                if w.startswith("-") or w in ("(", "!"):
                    break
                starts.append(w)
            return [(where, s) for s in (starts or ["."])]
        if where and (name in DELETE or name in MOVE):
            return [(where, w) for w in words[1:] if not w.startswith("-")]
        return []

    out = []
    for c in commands(command):
        if not is_text_only(c):
            out += targets("", [str(w).strip("'\"") for w in c.get("words") or []] if str(c.get("name") or "").lower() == "find" else [])
    for m in ENV_CHDIR.finditer(command):
        out += targets(m.group(1).strip("'\""), [w.strip("'\"") for w in m.group(2).split()])
    return out


def decide_shell(command, project, framework, cwd=None):
    """셸 명령 글 → (결정, 알림 글). protect_guard 가 「프로젝트 파일을 쓰거나 지우거나 옮길 수 있다」고 읽은 낱말 가운데 경계 안의 경로가 있으면 막는다.
    명령 앞의 cd 로 폴더를 옮긴 뒤 상대 경로로 고치는 길도 막는다: 낱말을 처음 폴더와 cd 로 옮겨 간 폴더들 모두에서 풀어 보고, 위치를 알 수 없는 cd 가 있으면 막는 쪽으로 본다.
    shortcut: 기준 폴더마다 풀어 하나라도 경계에 걸리면 막아서, cd 로 다른 곳에 간 뒤 경계와 같은 이름의 상대 경로를 쓰는 드문 명령은 잘못 막을 수 있다, 고칠 때 = 그런 잘못 막힘이 실제로 나올 때."""
    if broken(project):
        import protect_guard
        return ("deny", _broken_reason()) if protect_guard.shell_writes(command, project, framework, cwd) else ("allow", "")
    if not active(project):
        return "allow", ""
    import protect_guard
    words = protect_guard.shell_writes(command, project, framework, cwd)
    extra = _delete_targets(command)  # 회차 끝 리뷰 2 중-3: find -delete · -exec rm · env -C 도 경계 안을 지우는 길이다
    if not words and not extra:
        return "allow", ""
    bases, unknown = _cd_bases(command, cwd or project)
    rule = _first_hit(project, [protect_guard._full(b, w) for b in bases for w in words or ()]
                      + [protect_guard._full(protect_guard._full(b, where) if where else b, w) for b in bases for where, w in extra])
    if rule:
        return "deny", _reason(rule)
    if unknown:
        first = active(project)[0]
        return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                        f"무슨 일: 명령이 어느 폴더로 옮겨 간 뒤 파일을 고치려 하는데, 옮겨 가는 곳을 미리 알 수 없어 사용자가 정하신 경계(예: 「{first.get('경로')}」, 경계 {first.get('id')})를 지킬 수 있는지 알 수 없습니다. 아직 바뀐 것은 없습니다.\n"
                        "까닭: 어디를 고치는지 모르는 채 지나가면 경계가 말없이 꺼집니다.\n사용자가 하실 일: 하실 일이 없습니다.\n"
                        "AI 가 할 일: 변수나 `cd -` 대신 글자 그대로 쓴 경로로 한 번에 하나씩 고치도록 명령을 다시 씁니다(예: `cd src && ...` 대신 `src/파일` 로 바로 씁니다).")
    return "allow", ""


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="boundary.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", required=True)
    a_ = sub.add_parser("add", parents=[common])
    a_.add_argument("--path", required=True)
    a_.add_argument("--kind", required=True)
    a_.add_argument("--record", default="")
    sub.add_parser("list", parents=[common])
    r_ = sub.add_parser("release", parents=[common])
    r_.add_argument("rid")
    r_.add_argument("--record", default="")
    z_ = sub.add_parser("reset", parents=[common])
    z_.add_argument("--record", default="")
    a = p.parse_args(argv)
    if a.cmd == "reset":
        err = reset(a.project, a.record)
        if err:
            sys.stderr.write(f"하지 않았습니다: {err}\n")
            return 1
        print("깨진 경계 기록을 경계.json.깨진사본 으로 따로 두고 새로 시작했습니다. 지키고 싶은 곳을 사용자께 다시 여쭈어 add 로 남기십시오.")
        return 0
    if a.cmd == "add":
        rid, err = add(a.project, a.path, a.kind, a.record)
        if err:
            sys.stderr.write(f"하지 않았습니다: {err}\n")
            return 1
        print(f"경계 {rid} 를 남겼습니다. 이제 「{a.path}」 을(를) 고치거나 지우거나 옮기는 도구 호출은 막힙니다(읽기는 됩니다). 사용자께 이 규칙을 쉬운 말로 알리십시오.")
        return 0
    if a.cmd == "release":
        err = release(a.project, a.rid, a.record)
        if err:
            sys.stderr.write(f"하지 않았습니다: {err}\n")
            return 1
        print(f"경계 {a.rid} 를 풀었습니다.")
        return 0
    rules = load(a.project)
    print(f"지키고 있는 경계 {len([r for r in rules if r.get('풂') is None])}개:")
    for r in rules:
        print(f"  {r['id']} · {r['경로']} · {r.get('종류')} · " + ("지킴" if r.get("풂") is None else "풀림") + f" · 말씀: {r.get('말씀')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
