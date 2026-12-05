"""4회차 F3b T4-B064 REQ-H07-83 · 84 — 작업마다 고쳐도 되는 범위(작업장부.csv 의 「영향 범위」 칸)가 있고, 범위 밖 파일을 고치면 알린다.

- 84(강제할 만함): 가지 이름이 `작업/<작업 ID>` 이고 그 작업이 장부에 있을 때, 파일 도구로 범위 밖 파일을 고치려 하면 막지 않고 알린다(훅 연결 = adapters/claude-code/hook.py).
  범위가 비었거나 「미정」 · 「없음」 이면 「정해져 있지 않다」고 알린다. 저장 때의 같은 알림은 core/repo_guard.py(2회차 REQ-H07-79)가 한다 — 이쪽은 고치는 순간이다.
- 83: `python scope_guard.py status --project <폴더>` 가 범위가 정해지지 않은 작업을 모두 보이고, 있으면 종료 코드 1.
shortcut: 가지 이름이 작업 ID 일 때만 지금 작업을 알고(가지 하나에 작업 여럿 · 이름이 다른 가지는 못 알아봄), 범위 칸은 파일 · 폴더 · 와일드카드로만 읽는다(풀어 쓴 문장은 못 읽음), 고칠 때 = 지금 작업을 기록하는 길이 생길 때
시험 = adapters/claude-code/test_round4_f3b.py 의 B064Scope.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from datetime import datetime

import ledger_io
import work_plan

LEDGER = "작업장부.csv"
FOUND = "범위밖발견.jsonl"  # F08 REQ-H07-70: 맡은 일 밖에서 발견한 문제의 기록(found 명령만 쓴다 · 보호 기록 파일)


def rows(project):
    path = os.path.join(project, LEDGER)
    if not os.path.isfile(path):
        return []
    return ledger_io.read_rows(path)


def current_task(project):
    """지금 가지가 `작업/<ID>` 이면 ID, 아니면 빈 글."""
    try:
        r = subprocess.run(["git", "-C", project, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("scope_guard:current_task", _err, project)
        return ""  # git 가지 이름을 못 얻으면 작업 번호가 없는 것으로 본다 · 이 관문은 어차피 막지 않고 알리기만 한다(decide_file 은 allow)
    m = re.match(r"작업/(.+)$", r.stdout.decode("utf-8", errors="replace").strip()) if r.returncode == 0 else None
    return m.group(1) if m else ""


def _inside(rel, entry):
    rel, entry = rel.lower(), entry.lower()
    return fnmatch.fnmatch(rel, entry) or rel == entry or rel.startswith(entry.rstrip("/") + "/") or ("/" not in entry and fnmatch.fnmatch(rel.rsplit("/", 1)[-1], entry))


def decide_file(tool_input, project, cwd=None):
    """파일 도구 입력 → ("allow", 알림 글). 범위 안 · 모르는 작업 · 프로젝트 밖 · 기록 파일이면 빈 글."""
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    tid = current_task(project)
    row = next((r for r in rows(project) if r.get("작업 ID") == tid), None) if tid else None
    if row is None:
        return "allow", ""
    nc, real = os.path.normcase, os.path.realpath
    root = nc(real(project))
    full = nc(real(os.path.join(cwd if isinstance(cwd, str) and cwd else project, os.path.expanduser(shown))))
    if not full.startswith(root + os.sep):
        return "allow", ""
    rel = full[len(root) + 1:].replace(os.sep, "/")
    from protect_guard import APPROVAL_FILE, RECORD_DIRS, RECORD_FILES, TABLE_FILES
    if rel in {nc(n) for n in (*RECORD_FILES, *TABLE_FILES, APPROVAL_FILE)} or any(rel.startswith(nc(d) + "/") for d in RECORD_DIRS):
        return "allow", ""  # 프레임워크가 쓰는 기록 파일은 작업이 바꾼 파일이 아니다
    entries = [e.replace("\\", "/").lstrip("./") for e in work_plan.scope_tokens(row.get("영향 범위"))]
    if entries and any(_inside(rel, d) for d in work_plan.TEST_DIRS):  # G6j 상-1: 시험 폴더는 어느 작업이든 범위 안이다(범위가 정해진 작업만 · 옛 장부에 시험 폴더 항목이 없어도)
        return "allow", ""
    if not entries:
        return "allow", (f"알림: 작업 {tid} 의 고쳐도 되는 범위(작업장부.csv 의 영향 범위 칸)가 정해져 있지 않아 이 파일({rel})이 범위 안인지 확인하지 못했습니다. "
                         "막지는 않았습니다. 범위를 정해야 범위 밖을 고쳤을 때 알려 드릴 수 있으니, AI 가 이 작업에 필요한 파일 · 폴더를 정해 장부에 적고 끝 보고에 「제가 정한 것」 으로 알립니다(사용자께 묻지 않습니다 · 이미 승인한 작업 계획이면 spec_pipeline.py carry 작업계획 으로 승인을 이어 둡니다).")
    if any(_inside(rel, e) for e in entries):
        return "allow", ""
    return "allow", (f"알림: 작업 {tid} 의 범위 밖 파일({rel})을 고치려 합니다(막지는 않았습니다). 이 작업은 {' · '.join(entries[:5])} 만 고치기로 정해 두었습니다. "
                     "이 파일도 이 작업에 필요한 것이면 영향 범위에 더해 적고, 아니면 다른 작업으로 나눕니다.")


def status(project):
    """→ 범위가 정해지지 않은 작업 ID 목록(진행 상태 포함)."""
    return [(r.get("작업 ID") or "?", r.get("진행 상태") or "") for r in rows(project) if not work_plan.scope_tokens(r.get("영향 범위"))]


def found(project, task, file, what):
    """맡은 일과 상관없는 문제를 고치지 않고 적어 둔다(기록 한 줄) → 적은 줄."""
    rec = {"at": datetime.now().isoformat(timespec="seconds"), "작업": task, "파일": (file or "").replace("\\", "/"), "문제": what.strip(), "상태": "사용자께 알릴 것"}
    with open(os.path.join(project, FOUND), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def found_list(project):
    try:
        with open(os.path.join(project, FOUND), encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("scope_guard:found_list", _err, project)
        return []  # 읽기 전용 목록이다 · 못 읽으면 빈 목록으로 보일 뿐 파일은 건드리지 않는다


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="scope_guard.py")
    ap.add_argument("cmd", choices=("status", "found", "found-list"))
    ap.add_argument("--project", default=".")
    ap.add_argument("--task", default="")
    ap.add_argument("--file", default="")
    ap.add_argument("--what", default="")
    a = ap.parse_args(argv)
    if a.cmd == "found":
        if not a.what.strip():
            print("무슨 문제인지 --what 에 한 줄로 적어 주십시오.")
            return 1
        rec = found(a.project, a.task, a.file, a.what)
        print(f"맡은 일 밖의 문제를 고치지 않고 적어 두었습니다({rec['파일'] or '파일 없음'}: {rec['문제']}). 사용자께 쉬운 말로 알립니다 — 고치는 일은 사용자가 정하신 뒤 따로 합니다.")
        return 0
    if a.cmd == "found-list":
        seen = found_list(a.project)
        print("\n".join(f"- {r.get('작업') or '?'} · {r.get('파일') or '-'} · {r.get('문제')}" for r in seen) if seen else "적어 둔 문제가 없습니다.")
        return 0
    missing = status(a.project)
    if not missing:
        print("모든 작업에 고쳐도 되는 범위(영향 범위)가 정해져 있습니다.")
        return 0
    print(f"고쳐도 되는 범위가 정해지지 않은 작업 {len(missing)} 개:")
    for tid, state in missing:
        print(f"- {tid} ({state})")
    print("할 일: AI 가 작업마다 필요한 파일 · 폴더를 정해 작업장부.csv 의 영향 범위 칸에 적고 끝 보고에 「제가 정한 것」 으로 알립니다(사용자께 묻지 않습니다 · 승인 뒤 장부는 spec_pipeline.py 로).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
