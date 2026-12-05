"""시험이 회차마다 쌓여 느려지지 않게 하는 세 규칙(시험재작성 단계 F · 사용자 승인 2026-11-17).

① 새 시험 파일의 이름에 회차를 적지 못한다(기능 이름으로 짓는다) — protect_guard.decide_file 이 name_problem 을 부른다.
② 있던 시험을 지우거나 확인하는 줄을 빼려면 교체 기록이 먼저 있어야 한다 — `suite_size.py swap`(새 시험이 일부러 깨뜨린 코드에서 실패한 출력)
   또는 `suite_size.py drop`(대신할 시험 없이 지우는 까닭 + 사용자 말씀). protect_guard 가 removal_problem 을 부른다(사용자 허락은 지금처럼 따로 받는다).
③ 회차 보고에 시험 분량과 전체 실행 시간을 보이고(report_lines), 한도를 넘으면 다음 회차 작업을 시작하지 못한다(round_start_problem · progress.py task).
   시간은 progress.py test-run 이 통과 줄에 「걸린 초」 로 남긴다. 한도 = project.json 의 "test_seconds_limit"(없으면 600초).
이름을 test_ 로 시작하지 않았다(시험 파일로 오해되지 않게). 시험 = adapters/claude-code/test_suite_size.py.
shortcut: 한도 칸은 잠그지 않아 AI 가 project.json 의 한도를 올려 지나갈 수 있다(회차 보고에 한도가 그대로 보인다), 고칠 때 = 그런 일이 실제로 나올 때.
shortcut: 깨뜨린 코드에서 실패한 출력이 정말 그 실행의 출력인지는 실패 표시와 새 시험 파일 이름이 들어 있는지까지만 본다, 고칠 때 = 지어 쓴 출력이 실제로 나올 때.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

import rework
import spoken_log
import testpath
import trust
import wrapup

SWAPS = "시험교체기록.jsonl"
DEFAULT_LIMIT = 600
ROUND_NAME = re.compile(r"(?:round|sprint|phase|iteration|iter|week|회차|차수)[_\-. ]?\d+|\d+[_\-. ]?(?:회차|차수)|(?:^|[_\-.])r\d+(?=[_\-.]|$)", re.I)
FAIL_MARK = re.compile(r"FAILED|^FAIL\b|^ERROR\b|AssertionError|Traceback|not ok|실패", re.M)


def name_problem(full):
    """새로 만드는 시험 파일의 이름에 회차가 있으면 (무슨 일, AI 가 할 일), 아니면 None."""
    base = os.path.basename(full)
    m = ROUND_NAME.search(os.path.splitext(base)[0])
    if not m or os.path.exists(full):
        return None
    return (f"새 시험 파일의 이름({base})에 회차를 가리키는 말(「{m.group(0)}」)이 있습니다",
            "시험 파일은 회차가 아니라 기능 이름으로 짓습니다(예: test_login.py). 같은 기능의 시험 파일이 이미 있으면 새 파일을 만들지 말고 그 파일 끝에 덧붙입니다. "
            "회차마다 새 시험 파일을 만들면 같은 기능의 시험이 여러 파일에 겹쳐 쌓입니다.")


def _key(project, path):
    full = path if os.path.isabs(path) else os.path.join(project, path)
    return os.path.normcase(os.path.realpath(full))


def recorded(project, full):
    """이 시험 파일을 지우거나 줄여도 된다는 기록이 있는가(교체 기록은 새 시험 파일이 지금도 있어야 한다)."""
    want = _key(project, full)
    for r in rework.read(project, SWAPS):
        if _key(project, str(r.get("옛 시험") or "")) != want:
            continue
        if r.get("종류") == "버림" or os.path.isfile(os.path.join(project, str(r.get("새 시험") or ""))):
            return True
    return False


def swapped(project, full):
    """이 시험 파일에 교체 기록(새 시험이 지금도 있음)이 있는가 — 버림 기록은 세지 않는다(2026-11-25 사용자 「네, 바꿉니다」: 교체 기록이 있으면 허락 창 없이 고친다)."""
    want = _key(project, full)
    return any(r.get("종류") == "교체" and _key(project, str(r.get("옛 시험") or "")) == want and os.path.isfile(os.path.join(project, str(r.get("새 시험") or "")))
               for r in rework.read(project, SWAPS))


REMOVAL_TEXT = ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                "무슨 일: 있던 시험({names})을 지우거나, 시험이 확인하는 줄을 빼려 합니다.\n"
                "까닭: 시험을 바꿀 때는 새 시험이 일부러 깨뜨린 코드에서 실패한 기록이 먼저 있어야 옛 시험을 지울 수 있습니다. 기록 없이 지우면 그 시험이 잡던 고장을 아무도 잡지 못하게 됩니다.\n"
                "사용자가 하실 일: 없습니다. 대신할 시험 없이 지우는 경우에만 AI 가 까닭을 쉬운 말로 여쭙습니다.\n"
                "AI 가 할 일: ① 대신할 새 시험을 새 파일이나 다른 시험 파일 끝에 먼저 씁니다. ② 본 코드를 일부러 깨뜨려 새 시험을 돌리고, 실패한 출력을 파일로 둡니다(깨뜨린 코드는 바로 되돌립니다). "
                "③ `python <프레임워크 폴더>/core/suite_size.py swap --old <옛 시험 파일> --new <새 시험 파일> --log <실패 출력 파일> --project <프로젝트 폴더>` 로 남긴 뒤 다시 합니다. "
                "대신할 시험이 필요 없는 시험(겹친 시험 · 한 번 쓰고 끝난 회차 점검)이면 사용자께 무엇을 왜 지우는지 쉬운 말로 여쭙고, 받은 말씀 그대로 "
                "`suite_size.py drop --old <옛 시험 파일> --reason <까닭> --record \"<말씀>\" --project <프로젝트 폴더>` 로 남깁니다.")


def removal_problem(project, paths):
    """지우거나 확인 줄을 빼려는 시험 파일들 가운데 기록이 없는 것이 있으면 막는 글, 없으면 None."""
    bare = [p for p in paths if os.path.isfile(p) and not recorded(project, p)]
    if not bare:
        return None
    names = " · ".join(os.path.basename(p) for p in bare[:3]) + (f" 외 {len(bare) - 3}개" if len(bare) > 3 else "")
    return REMOVAL_TEXT.format(names=names)


def limit(project):
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            value = json.load(f).get("test_seconds_limit")
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("suite_size:limit", _err, project)
        value = None  # project.json 이 없거나 읽지 못하면 기본 한도를 쓴다
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else DEFAULT_LIMIT


def test_files(project):
    """프로젝트의 시험 파일 수(git 이 아는 파일 · git 저장소가 아니면 폴더를 걸어서 셈)."""
    try:
        out = subprocess.run(["git", "-C", project, "-c", "core.quotepath=off", "ls-files"], capture_output=True, timeout=30)
        names = out.stdout.decode("utf-8", "replace").splitlines() if out.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("suite_size:test_files", _err, project)
        names = None  # git 을 부르지 못하면 폴더를 걸어서 센다
    if names is None:
        names = [os.path.relpath(os.path.join(root, f), project) for root, dirs, files in os.walk(project) for f in files if ".git" not in root.split(os.sep)]
    fw = _rel(project, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) + "/"  # 프로젝트 안에 설치된 프레임워크 폴더의 시험은 이 프로젝트의 시험이 아니다
    names = [n for n in names if not (n.replace("\\", "/") + "/").startswith(fw)]
    return sum(1 for n in names if testpath.is_test_name(os.path.basename(n)) or testpath.in_test_dir(n.replace("\\", "/").split("/")[:-1]))


def last_timed(project):
    """전체를 돌려 통과한 마지막 시험 실행 가운데 걸린 시간이 적힌 줄(없으면 None)."""
    for r in reversed(rework.read(project, rework.CODE_RUNS)):
        if r.get("통과") is True and r.get("범위") == "전체" and isinstance(r.get("걸린 초"), (int, float)):
            return r
    return None


def over(project):
    """→ (걸린 초, 한도) 전체 시험 실행이 한도를 넘었을 때만. 아니면 None."""
    run = last_timed(project)
    return (run["걸린 초"], limit(project)) if run and run["걸린 초"] > limit(project) else None


def report_lines(project):
    """회차 보고에 넣을 줄: 시험 분량 · 전체 실행 시간 · 한도를 넘었으면 「문제:」 줄."""
    n, run, cap = test_files(project), last_timed(project), limit(project)
    if run is None:
        return [f"시험 분량: 시험 파일 {n}개 · 전체 실행 시간은 잰 기록이 아직 없습니다(test-run 이 통과하면 남습니다 · 한도 {cap:g}초)"]
    lines = [f"시험 분량: 시험 파일 {n}개 · 전체 실행 {run['걸린 초']:g}초(한도 {cap:g}초)"]
    if run["걸린 초"] > cap:
        lines.append(f"문제: 전체 시험 실행이 한도를 넘었습니다({run['걸린 초']:g}초 > {cap:g}초). 다음 회차 작업을 시작하기 전에 겹친 시험과 한 번 쓰고 끝난 회차 점검 시험을 줄이십시오"
                     "(지울 때는 suite_size.py swap 또는 drop 기록이 먼저 있어야 합니다).")
    return lines


def round_start_problem(project, rows, row):
    """다음 회차 작업을 시작하려 할 때 전체 시험 실행이 한도를 넘어 있으면 (이유, 하실 일). 첫 회차 · 이미 시작한 회차 · 숫자가 아닌 회차는 보지 않는다."""
    mine = trust.rnd(row.get("회차"))
    if not mine.isdigit() or not any(trust.rnd(x.get("회차")).isdigit() and int(trust.rnd(x.get("회차"))) < int(mine) for x in rows):
        return None
    if any(trust.rnd(x.get("회차")) == mine and (x.get("진행 상태") or "").strip() in ("진행 중", "끝") for x in rows):
        return None  # 이 회차는 이미 시작했다: 회차 도중에는 막지 않는다
    got = over(project)
    if not got:
        return None
    return (f"전체 시험 실행이 한도를 넘어({got[0]:g}초 > {got[1]:g}초) 다음 회차({mine}회차) 작업을 시작하지 않습니다",
            "겹친 시험과 한 번 쓰고 끝난 회차 점검 시험을 줄인 뒤(지울 때는 suite_size.py swap 또는 drop 기록이 먼저 있어야 합니다) progress.py test-run 을 다시 돌려 한도 안에 들면 다시 부르십시오. "
            "줄일 수 없으면 사용자께 지금 걸리는 시간과 까닭을 쉬운 말로 알리고 한도(project.json 의 test_seconds_limit)를 어떻게 할지 여쭙습니다")


def _rel(project, path):
    return os.path.relpath(path if os.path.isabs(path) else os.path.join(project, path), project).replace("\\", "/")


def _is_test(project, path):
    full = path if os.path.isabs(path) else os.path.join(project, path)
    return os.path.isfile(full) and (testpath.is_test_name(os.path.basename(full), os.path.dirname(full))
                                     or testpath.in_test_dir(_rel(project, full).split("/")[:-1], project))


def swap(project, old, new, log):
    """→ 오류 글('' 이면 남김)."""
    if not _is_test(project, old):
        return f"옛 시험 「{old}」 이(가) 프로젝트 안의 시험 파일이 아닙니다(경로를 확인합니다)"
    if not _is_test(project, new):
        return f"새 시험 「{new}」 이(가) 프로젝트 안의 시험 파일이 아닙니다(새 시험을 먼저 씁니다)"
    if _key(project, old) == _key(project, new):
        return "옛 시험과 새 시험이 같은 파일입니다(새 시험은 다른 파일에 먼저 씁니다)"
    try:
        with open(log if os.path.isabs(log) else os.path.join(project, log), "rb") as f:
            raw = f.read()
    except OSError as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("suite_size:swap", _err, project)
        return f"실패 출력 파일 「{log}」 을(를) 읽지 못했습니다(깨뜨린 코드에서 새 시험을 돌린 출력을 파일로 둡니다)"
    text = raw.decode("utf-8", "replace")
    if not FAIL_MARK.search(text):
        return "실패 출력 파일에 실패 표시가 없습니다(새 시험이 깨뜨린 코드에서 실제로 실패한 출력이어야 합니다 · 통과한 출력은 새 시험이 그 고장을 잡지 못한다는 뜻입니다)"
    stem = os.path.splitext(os.path.basename(new))[0]
    if stem not in text:
        return f"실패 출력 파일에 새 시험 파일 이름({stem})이 없습니다(새 시험을 돌린 출력이어야 합니다)"
    wrapup.append(project, SWAPS, {"종류": "교체", "옛 시험": _rel(project, old), "새 시험": _rel(project, new), "실패 출력": _rel(project, log),
                                   "실패 출력 지문": hashlib.sha256(raw).hexdigest()[:12]})
    return ""


def drop(project, old, reason, record):
    """→ 오류 글('' 이면 남김). 대신할 시험 없이 지우는 것은 사용자의 마지막 말씀이 있어야 한다."""
    if not _is_test(project, old):
        return f"옛 시험 「{old}」 이(가) 프로젝트 안의 시험 파일이 아닙니다(경로를 확인합니다)"
    if not (reason or "").strip():
        return "지우는 까닭(--reason)이 비어 있습니다"
    row, why = spoken_log.fresh_last(project, record)
    if row is None:
        return f"--record 에 적은 말씀을 받지 않습니다 — {why}. 사용자께 무엇을 왜 지우는지 쉬운 말로 여쭙고 그 뒤 가장 나중에 하신 말씀을 그대로 적습니다"
    wrapup.append(project, SWAPS, {"종류": "버림", "옛 시험": _rel(project, old), "까닭": reason.strip(), "말씀": record})
    return ""


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="suite_size.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    s_ = sub.add_parser("swap", parents=[common])
    s_.add_argument("--old", required=True)
    s_.add_argument("--new", required=True)
    s_.add_argument("--log", required=True)
    d_ = sub.add_parser("drop", parents=[common])
    d_.add_argument("--old", required=True)
    d_.add_argument("--reason", default="")
    d_.add_argument("--record", default="")
    sub.add_parser("report", parents=[common])
    a = p.parse_args(argv)
    if a.cmd == "report":
        print("\n".join(report_lines(a.project)))
        return 0
    err = swap(a.project, a.old, a.new, a.log) if a.cmd == "swap" else drop(a.project, a.old, a.reason, a.record)
    if err:
        sys.stderr.write(f"하지 않았습니다: {err}\n")
        return 1
    print(f"「{a.old}」 의 {'교체' if a.cmd == 'swap' else '버림'} 기록을 남겼습니다. 이제 그 시험 파일을 지우거나 확인하는 줄을 뺄 수 있습니다(허락 창 없이 고칠 수 있고, 답에서 고친 시험과 까닭을 사용자께 알립니다).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
