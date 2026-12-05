"""이 프레임워크의 규칙을 바꾸는 일을 한 번에 하나, 나란히 돌려 본 뒤 나아진 것만 반영하게 한다(5회차 G5 TR-B069).

REQ-H07-96(규칙을 바꿀 때는 지금 규칙과 같은 과제로 나란히 돌려 본 기록이 있다) · REQ-H07-97(나아진 것이 확인된 변경만 반영된다) · REQ-H07-98(한 번에 하나씩 바꾼다).
규칙 파일 = 프레임워크의 core/instructions.md 와 core/skills/<이름>/SKILL.md. 이 파일들을 파일 도구로 고치려 하면 core/protect_guard.py 가 gate() 를 불러
열린 규칙 변경이 있고 비교에서 「나아짐」이 확인된 그 파일만 지나가게 한다. 기록 = 프로젝트 폴더의 규칙변경기록.jsonl(이 도구만 씀 · 한 줄에 사건 하나).
차례: start(무엇을 왜 · 같은 과제) → run-ok(나란히 돌려도 된다는 사용자 말씀 · 돌리면 사용량이 크다) → compare(두 결과 · 나아졌는지 · 나아졌다면 사용자 말씀)
→ 규칙 파일 고침(관문이 그 파일만 허락) → apply(바뀐 것이 그 파일 하나뿐인지 지문으로 확인하고 닫은 뒤 설치기를 다시 돌려 설치된 CLAUDE.md · 스킬에 닿게 함 · G6d) · 아니면 cancel. 열린 변경은 늘 하나뿐이다(REQ-H07-98).
판단이 남는 것: 과제가 알맞은지 · 무엇을 나아진 것으로 볼지는 사용자 몫이다(기계는 사용자 말씀이 그 뒤에 있었는지까지만 본다). 한 변경이 「규칙 하나」인지(한 파일 안에서 여러 규칙을 바꾸는지)는 보지 못한다.
shortcut: 나란히 돌리는 일 자체는 AI 가 하고, 나아졌다는 비교(--better yes)는 run-log 로 남은 실행 기록과 결과 글이 맞을 때만 받는다(K3) — 기록 파일의 내용이 정말 돌려서 나온 출력인지는 못 봄(AI 가 지어 쓴 파일을 run-log 로 남기는 길), 고칠 때 = 실행 기록을 프레임워크가 직접 남기게 할 때.
shortcut: 셸로 규칙 파일을 고치는 길(unblock.json 허락)은 이 관문 밖이다(apply 가 바뀐 파일 수는 센다), 고칠 때 = 셸 쓰기도 gate 를 거치게 할 때.
시험 = adapters/claude-code/test_final_g5.py.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import subprocess
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
import spoken_log  # noqa: E402

LOG = "규칙변경기록.jsonl"
GLOBAL_RULE = "core/instructions.md"
VERDICTS = {"yes": "나아짐", "no": "나아지지 않음", "same": "차이 없음"}
UNCHECKED = ("알림: 두 결과가 실제 실행에서 나온 것인지는 대조하지 못했습니다(실행 기록을 붙이지 않은 비교). 같은 과제를 두 규칙으로 돌린 출력을 파일로 두고 "
             "`progress.py run-log` 로 남긴 뒤 compare 에 --current-log · --new-log 로 붙이면 코드가 결과 글이 그 실행에서 나왔는지 대조합니다.")
COST = ("나란히 돌리면 같은 과제를 지금 규칙과 새 규칙으로 두 번 돌리므로 사용량이 두 배 가까이 듭니다. 사용자께 쉬운 말로 이 사실을 알리고, 돌려 보라고 하신 말씀을 "
        "하신 그대로 `rule_change.py run-ok --record \"<말씀>\"` 에 적은 뒤에만 돌립니다(그 전에는 compare 를 받지 않습니다).")


def rule_files(framework=FRAMEWORK):
    """규칙 파일 목록(프레임워크 폴더 기준 상대 경로 · 슬래시)."""
    found = []
    if os.path.isfile(os.path.join(framework, *GLOBAL_RULE.split("/"))):
        found.append(GLOBAL_RULE)
    for path in sorted(glob.glob(os.path.join(framework, "core", "skills", "*", "SKILL.md"))):
        found.append(os.path.relpath(path, framework).replace(os.sep, "/"))
    return found


def rule_rel(framework, path):
    """파일 경로가 규칙 파일이면 상대 경로, 아니면 None(실제 경로로 견주고 윈도에서는 대소문자를 가리지 않는다)."""
    fw = os.path.normcase(os.path.realpath(framework))
    real = os.path.normcase(os.path.realpath(path))
    for rel in rule_files(framework):
        if real == os.path.normcase(os.path.join(fw, *rel.split("/"))):
            return rel
    return None


def digest(framework=FRAMEWORK):
    out = {}
    for rel in rule_files(framework):
        with open(os.path.join(framework, *rel.split("/")), "rb") as f:
            out[rel] = hashlib.sha1(f.read().replace(b"\r\n", b"\n")).hexdigest()
    return out


def events(project):
    rows = []
    try:
        with open(os.path.join(project, LOG), encoding="utf-8") as f:
            for raw in f:
                try:
                    rows.append(json.loads(raw))
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("rule_change:events", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("rule_change:events", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다
    return rows


def append(project, row):
    row = {"at": datetime.datetime.now().isoformat(timespec="seconds"), **row}
    with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def current(project):
    """열린 규칙 변경 하나 → {"n", "file", "what", "task", "snapshot", "after_n", "상태", ...} 또는 None. 상태: 열림 · 실행 허락 · 나아짐 확인 · 나아지지 않음 · 차이 없음."""
    state = None
    for e in events(project):
        kind = e.get("event")
        if kind == "start":
            state = {**e, "상태": "열림"}
        elif state is None or e.get("n") != state.get("n"):
            continue
        elif kind in ("apply", "cancel"):
            state = None
        elif kind == "run-ok":
            state.update({"상태": "실행 허락", "run_said": e.get("said_n")})
        elif kind == "compare":
            state.update({"상태": {"yes": "나아짐 확인", "no": "나아지지 않음", "same": "차이 없음"}[e["better"]], "current_result": e["current"], "new_result": e["new"], "실행 기록 대조": bool(e.get("실행 기록 대조"))})
    return state


# G12c(REQ-H07-96): 파일 도구가 아닌 길(명령 창 · 스크립트)로 규칙 파일이 바뀐 것도 저장 · 단계 옮김 때 기준 지문과 대조해 잡는다(core/result_compare.py rule_save · rule_stage).
def baseline_of(project):
    """마지막으로 적어 둔 규칙 파일 지문(기준 · 반영 · 받아들임 가운데 가장 나중) → ({파일: 지문}, 그때의 시각) 또는 (None, "")."""
    base, at = None, ""
    for e in events(project):
        if e.get("event") in ("baseline", "apply", "adopt") and isinstance(e.get("지문"), dict):
            base, at = e["지문"], str(e.get("at") or "")
    return base, at


def keep_baseline(project):
    """기준 지문이 아직 없으면 지금 규칙 파일의 지문을 기준으로 적는다(세션을 열 때 · 규칙 변경을 열 때 부른다)."""
    if baseline_of(project)[0] is None and os.path.isdir(project):
        append(project, {"event": "baseline", "지문": digest()})


# shortcut: 기준은 처음 세션을 열었거나 처음 규칙 변경을 열었을 때의 지문이라 그 전에 바뀐 규칙 파일은 기준이 되어 버리고, 프레임워크를 새 판으로 바꾼 것과 몰래 고친 것은 지문만으로 가리지 못한다(받아들이는 말씀 adopt 로 사용자가 정한다), 고칠 때 = 기준 전의 변경이 실제로 나올 때
def changed_rules(project):
    """기준 지문과 지금 지문이 다른 규칙 파일(나아짐이 확인되어 고치는 중인 그 파일은 뺀다) → [상대 경로]."""
    base, _ = baseline_of(project)
    if base is None:
        return []
    now = digest()
    changed = [r for r in sorted(set(now) | set(base)) if now.get(r) != base.get(r)]
    ch = current(project)
    return [r for r in changed if not (ch is not None and ch["상태"] == "나아짐 확인" and ch["file"] == r)]


def gate(project, framework, path):
    """파일 도구가 규칙 파일을 고치려 할 때(protect_guard 가 부름) → (결정, 글) 또는 None(규칙 파일이 아님)."""
    rel = rule_rel(framework, path)
    if rel is None:
        return None
    ch = current(project)
    if ch is not None and ch["상태"] == "나아짐 확인" and ch["file"] == rel:
        return "allow", ""
    head = (f"이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n무슨 일: 프레임워크의 규칙 파일({rel})을 고치려 합니다.\n"
            "까닭: 규칙은 지금 규칙과 같은 과제로 나란히 돌려 보고 나아진 것이 확인될 때만, 한 번에 하나씩 바꾸기 때문입니다.\n")
    if ch is None:
        return "deny", (head + "사용자가 하실 일: AI 가 같은 과제를 두 규칙으로 나란히 돌려 보자고 하면, 사용량이 두 배 가까이 든다는 점을 보시고 돌릴지 말씀해 주십시오.\n"
                        f"AI 가 할 일: `python <프레임워크 폴더>/core/rule_change.py start --file {rel} --what \"<무엇을 어떻게 바꾸는지>\" --task \"<같은 과제>\"` 로 변경을 열고, "
                        "사용자 말씀(run-ok) → 두 결과와 판정(compare) 뒤에 이 파일을 고칩니다.")
    if ch["file"] != rel:
        return "deny", (head + f"지금 열린 규칙 변경은 {ch['file']} 하나뿐입니다(한 번에 하나씩). 그 변경을 apply 로 닫거나 cancel 로 접은 뒤에 이 파일의 변경을 엽니다.")
    todo = {"열림": "사용자께 사용량을 알리고 나란히 돌려도 되는지 말씀을 받아 `run-ok --record` 로 적습니다.",
            "실행 허락": "같은 과제를 두 규칙으로 돌려 `compare --current --new --better` 로 두 결과를 적습니다.",
            "나아지지 않음": "새 규칙이 나아지지 않았으니 반영하지 않습니다. `cancel` 로 접습니다.",
            "차이 없음": "차이가 없으니 반영하지 않습니다. `cancel` 로 접습니다."}[ch["상태"]]
    return "deny", head + f"지금 단계: {ch['상태']}.\nAI 가 할 일: {todo}"


def fail(text):
    print(text, file=sys.stderr)
    return 1


def need_open(project):
    ch = current(project)
    return ch, ("열린 규칙 변경이 없습니다. 먼저 start 로 변경을 엽니다." if ch is None else "")


def cmd_start(a):
    ch = current(a.project)
    if ch is not None:
        return fail(f"규칙은 한 번에 하나씩만 바꿉니다. 열린 변경({ch['file']} · {ch['what']})을 apply 로 닫거나 cancel 로 접은 뒤에 새로 엽니다.")
    if a.file not in rule_files():
        return fail(f"{a.file} 은 규칙 파일이 아닙니다. 규칙 파일 = {', '.join(rule_files())}")
    if not a.what.strip() or not a.task.strip():
        return fail("무엇을 바꾸는지(--what)와 비교할 같은 과제(--task)를 한 줄씩 적습니다.")
    keep_baseline(a.project)  # G12c: 이 변경을 열기 전의 규칙 파일 지문을 기준으로 남긴다(처음이면)
    append(a.project, {"event": "start", "n": len([e for e in events(a.project) if e.get("event") == "start"]) + 1, "file": a.file, "what": a.what.strip(),
                       "task": a.task.strip(), "snapshot": digest(), "after_n": spoken_log.latest_n(a.project)})
    print(f"규칙 변경을 열었습니다: {a.file} · {a.what.strip()}\n{COST}")
    return 0


def cmd_run_ok(a):
    ch, why = need_open(a.project)
    if ch is None:
        return fail(why)
    heard, why = spoken_log.fresh_last(a.project, a.record, after_n=ch.get("after_n"))
    if heard is None:
        return fail(why)
    append(a.project, {"event": "run-ok", "n": ch["n"], "said_n": heard["n"]})
    print("나란히 돌려도 된다는 말씀을 받았습니다. 같은 과제를 지금 규칙과 새 규칙으로 돌린 뒤 compare 로 두 결과를 적습니다.")
    return 0


def _logged_at(project, path):
    """그 파일이 progress.py run-log 로 남은 시각(가장 나중 줄 · 없으면 None). 상대 경로는 프로젝트 폴더 기준."""
    want = os.path.normcase(os.path.realpath(path))
    found = None
    try:
        with open(os.path.join(project, "실행기록.jsonl"), encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    row = json.loads(raw)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("rule_change:_logged_at", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 실행 기록은 없는 것으로 본다(더 막는 쪽 — 실행 기록이 없으면 대조하지 못했다고 알린다)
                shown = row.get("기록") if isinstance(row, dict) else None
                if isinstance(shown, str) and shown.strip():
                    full = shown if os.path.isabs(shown) else os.path.join(project, shown)
                    if os.path.normcase(os.path.realpath(full)) == want:
                        found = str(row.get("at") or "")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("rule_change:_logged_at", _err, project)
        pass  # 실행기록.jsonl 을 못 읽으면 실행 시각을 찾지 못해 빈 글이다 · 대조하지 못했다고 알리는 쪽이다
    return found


# shortcut: 두 결과가 실제 실행에서 나왔는지는 「run-log 로 남은 파일이고 run-ok 뒤에 남았고 결과 글이 그 파일 안에 있고 두 파일이 다르다」 까지만 본다(파일 내용이 돌려서 나온 출력인지는 못 봄), 실행 기록을 붙이지 않은 비교도 받는다(그때는 대조하지 못했다고 알리고 기록에 표시) — 기존 흐름(결과 글만 적는 비교)을 깨지 않으려고, 고칠 때 = 기록 없는 비교를 받아 나아진 줄 안 일이 실제로 나올 때.
def run_log_problem(project, ch, a):
    """REQ-H07-97: 두 실행 기록(--current-log · --new-log)이 있으면 나아짐이 실제 실행에서 나왔는지 대조한다 → (대조함, 거절 까닭 또는 빈 글). 둘 다 없으면 (False, "")."""
    cur_log, new_log = (a.current_log or "").strip(), (a.new_log or "").strip()
    if not cur_log and not new_log:
        return False, ""
    if not cur_log or not new_log:
        return False, "--current-log 와 --new-log 는 함께 적습니다(지금 규칙으로 돌린 실행 기록과 새 규칙으로 돌린 실행 기록)"
    texts = []
    for name, path, shown in (("지금 규칙", cur_log, a.current), ("새 규칙", new_log, a.new)):
        full = path if os.path.isabs(path) else os.path.join(a.project, path)
        try:
            with open(full, encoding="utf-8", errors="replace") as f:
                body = f.read()
        except OSError as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("rule_change:run_log_problem", _err, project)
            return False, f"{name}의 실행 기록 파일({path})을 읽지 못했습니다"
        at = _logged_at(a.project, full)
        if not body.strip() or at is None:
            return False, f"{name}의 실행 기록({path})이 비었거나 `progress.py run-log` 로 남지 않았습니다(돌린 출력을 파일로 두고 run-log 로 남깁니다)"
        ran = next((e for e in events(a.project) if e.get("event") == "run-ok" and e.get("n") == ch["n"]), None)
        if ran and at < str(ran.get("at") or ""):
            return False, f"{name}의 실행 기록({path})이 나란히 돌려도 된다는 말씀(run-ok)보다 앞에 남은 것이라 이번 비교의 실행이 아닙니다"
        if " ".join(shown.split()) not in " ".join(body.split()):
            return False, f"{name}의 결과 글이 그 실행 기록({path}) 안에 없습니다(결과는 실행 기록에서 옮겨 적습니다)"
        texts.append(body)
    if texts[0] == texts[1]:
        return False, "두 실행 기록의 내용이 같습니다(같은 글이면 나란히 돌린 기록이 아닙니다)"
    return True, ""


def cmd_compare(a):
    ch, why = need_open(a.project)
    if ch is None:
        return fail(why)
    if ch["상태"] == "열림":
        return fail("사용량이 두 배 가까이 드는 일이라 사용자가 정하신 뒤에 돌립니다. `run-ok --record \"<말씀>\"` 부터 적습니다.")
    if a.better not in VERDICTS:
        return fail("--better 는 yes(나아짐) · no(나아지지 않음) · same(차이 없음) 가운데 하나입니다.")
    if not a.current.strip() or not a.new.strip() or a.current.strip() == a.new.strip():
        return fail("지금 규칙의 결과와 새 규칙의 결과를 서로 다른 글로 적습니다(같은 글이면 나란히 돌린 기록이 아닙니다).")
    if a.better == "yes":
        if not a.record:
            return fail("나아졌는지는 사용자가 정하십니다. 두 결과를 쉬운 말로 보여 드리고, 나아졌다고 하신 말씀을 하신 그대로 --record 에 적습니다.")
        heard, why = spoken_log.fresh_last(a.project, a.record, after_n=ch.get("run_said"))
        if heard is None:
            return fail(why)
    checked, why = run_log_problem(a.project, ch, a)  # F21 REQ-H07-97
    if why:
        return fail(why)
    if a.better == "yes" and not checked:  # K3 REQ-H07-97: AI 가 적은 결과 글에 사용자 말씀을 붙인 것만으로는 「나아짐」 을 받지 않는다 — 도구가 남긴 실행 기록과 대조될 때만(대조할 기록이 없으면 받지 않는다)
        return fail("나아졌다는 비교는 AI 가 적은 결과 글만으로는 받지 않습니다 — 같은 과제를 지금 규칙과 새 규칙으로 실제로 돌린 실행 기록과 대조해야 합니다. "
                    "두 번 돌린 출력을 각각 파일로 두고 `progress.py run-log` 로 남긴 뒤(나란히 돌려도 된다는 말씀 run-ok 보다 뒤에), compare 에 --current-log <지금 규칙의 기록 파일> --new-log <새 규칙의 기록 파일> 을 붙여 다시 부릅니다"
                    "(결과 글은 그 기록에서 옮겨 적습니다). 아직 돌리지 않았다면 돌린 뒤에 합니다.")
    append(a.project, {"event": "compare", "n": ch["n"], "current": a.current.strip(), "new": a.new.strip(), "better": a.better, "실행 기록 대조": checked})
    if a.better == "yes":
        print(f"나아진 것이 확인되었습니다. 이제 {ch['file']} 하나만 고칠 수 있습니다. 고친 뒤 apply 로 닫습니다.")
        print(UNCHECKED if not checked else "두 결과가 `progress.py run-log` 로 남은 실행 기록에서 나온 것임을 대조했습니다.")
    else:
        print(f"결과: {VERDICTS[a.better]}. 반영하지 않습니다. cancel 로 접습니다.")
    return 0


def reinstall(project):
    """G6d 리뷰 2 중-15: Claude Code 가 읽는 것은 설치된 CLAUDE.md 와 .claude/skills 라서 규칙 원본을 고친 뒤 다시 설치해야 닿는다 → (닿았는가, 사용자에게 보일 글).
    shortcut: 설치기(install.py)를 그대로 다시 돌린다(다른 도구 연결층은 부르지 않는다), 고칠 때 = 연결층이 여럿으로 늘 때."""
    installer = os.path.join(FRAMEWORK, "install.py")
    if os.path.normcase(os.path.realpath(os.path.dirname(FRAMEWORK))) != os.path.normcase(os.path.realpath(project)) or not os.path.isfile(installer):
        return False, "프레임워크 폴더 바로 위가 이 프로젝트가 아니거나 설치기(install.py)가 없어서 직접 다시 설치하지 못했습니다. `python <프레임워크 폴더>/install.py claude-code` 를 불러 다시 설치하십시오."
    try:
        run = subprocess.run([sys.executable, installer, "claude-code"], cwd=project, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return False, f"다시 설치하지 못했습니다({e}). `python <프레임워크 폴더>/install.py claude-code` 를 불러 다시 설치하십시오."
    if run.returncode != 0:
        return False, "다시 설치가 멈췄습니다: " + run.stderr.decode("utf-8", errors="replace").strip()[:300] + " — 까닭을 고친 뒤 `python <프레임워크 폴더>/install.py claude-code` 를 다시 부르십시오."
    return True, "설치된 CLAUDE.md · 스킬에도 다시 설치해 반영했습니다(Claude Code 를 새로 열어야 읽습니다)."


def cmd_apply(a):
    ch, why = need_open(a.project)
    if ch is None:
        return fail(why)
    if ch["상태"] != "나아짐 확인":
        return fail(f"나아진 것이 확인되지 않아 반영으로 적지 않습니다(지금 단계: {ch['상태']}).")
    now = digest()
    before = ch.get("snapshot", {})
    changed = [r for r in sorted(set(now) | set(before)) if now.get(r) != before.get(r)]
    if ch["file"] not in changed:
        return fail(f"{ch['file']} 이 바뀌지 않았습니다. 바뀐 것이 있어야 반영으로 적습니다.")
    others = [r for r in changed if r != ch["file"]]
    if others:
        return fail("규칙은 한 번에 하나만 바꿉니다. 다른 규칙 파일도 바뀌어 있습니다: " + ", ".join(others) + ". 이것들은 되돌리고 따로 변경을 엽니다.")
    append(a.project, {"event": "apply", "n": ch["n"], "file": ch["file"], "지문": now, "실행 기록 대조": bool(ch.get("실행 기록 대조"))})
    if not ch.get("실행 기록 대조"):
        print(UNCHECKED)  # F21 REQ-H07-97: 반영은 하되 나아짐이 실제 실행에서 나온 것인지 대조하지 못했다는 사실을 사용자께 알린다
    done, note = reinstall(a.project)
    if not done:
        print(f"규칙 파일은 바뀌었고 변경 기록은 닫았지만, 설치된 곳(CLAUDE.md · .claude/skills)에는 아직 닿지 않았습니다 — {note}", file=sys.stderr)
        print(f"{ch['file']} · {ch['what']}. 다음 규칙 변경은 처음부터 엽니다.")
        return 0
    print(f"반영했습니다: {ch['file']} · {ch['what']}. {note} 다음 규칙 변경은 처음부터 엽니다.")
    return 0


def cmd_adopt(a):
    """파일 도구 밖에서 바뀐 규칙 파일을 사용자가 괜찮다고 하셨을 때(프레임워크를 새 판으로 바꾼 일 포함) 지금 지문을 기준으로 받아들인다."""
    changed = changed_rules(a.project)
    if not changed:
        return fail("기준과 다른 규칙 파일이 없습니다. 받아들일 것이 없습니다.")
    heard, why = spoken_log.fresh_last(a.project, a.record, after_at=baseline_of(a.project)[1] or None)
    if heard is None:
        return fail(why)
    append(a.project, {"event": "adopt", "files": changed, "said_n": heard["n"], "지문": digest()})
    print("사용자가 괜찮다고 하신 말씀을 받아, 바뀐 규칙 파일(" + ", ".join(changed) + ")의 지금 모습을 기준으로 적었습니다.")
    return 0


def cmd_cancel(a):
    ch, why = need_open(a.project)
    if ch is None:
        return fail(why)
    append(a.project, {"event": "cancel", "n": ch["n"], "why": a.why.strip()})
    print("규칙 변경을 접었습니다. 규칙 파일은 고칠 수 없는 상태로 돌아갑니다.")
    return 0


def cmd_status(a):
    ch = current(a.project)
    if ch is None:
        print("열린 규칙 변경이 없습니다.")
    else:
        print(f"열린 규칙 변경: {ch['file']} · {ch['what']}\n비교할 과제: {ch['task']}\n지금 단계: {ch['상태']}")
        if ch["상태"] == "나아짐 확인" and not ch.get("실행 기록 대조"):
            print(UNCHECKED)
    return 0


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    top = argparse.ArgumentParser(prog="rule_change.py")
    sub = top.add_subparsers(dest="cmd", required=True)
    for name, fn, opts in (("start", cmd_start, ("file", "what", "task")), ("run-ok", cmd_run_ok, ("record",)), ("compare", cmd_compare, ("current", "new", "better", "record", "current-log", "new-log")),
                           ("apply", cmd_apply, ()), ("adopt", cmd_adopt, ("record",)), ("cancel", cmd_cancel, ("why",)), ("status", cmd_status, ())):
        s = sub.add_parser(name)
        s.add_argument("--project", default=os.path.dirname(FRAMEWORK))
        for o in opts:
            s.add_argument("--" + o, default=None if o == "record" else "")
        s.set_defaults(fn=fn)
    a = top.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
