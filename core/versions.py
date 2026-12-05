"""T1-B107 REQ-H10-05 · REQ-H10-06 · T1-B108 REQ-H10-07 · REQ-H10-09 — 만든 결과물을 버전으로 나눠 기록하고, 올린 버전마다 명세 판 · 코드 판을 남기며,
잘 돌던 버전으로 되돌린다.

쓰는 법: python core/versions.py save <이름> --spec <명세 판> · deployed <이름> --where <곳> --allowed <허락 기록> · restore <이름> · list · trace <이름>
기록 파일 = 프로젝트 폴더의 versions.jsonl(한 줄에 JSON 하나) · 버전 이름표 = git 태그 ver/<이름>.
deployed 는 기록만 하고 실제 배포는 하지 않는다. 실제 배포 명령은 위험한 명령 목록(core/danger_guard.py)이 허락을 받는다.
시험 = core/test_versions.py.
2회차 D12(T2-B107 · T2-B108): 올린 기록(deployed)에 「돌아갈 버전」(그 버전 앞에 저장한 마지막 다른 버전)과 「되돌려도 남는 것」(무시 목록의 파일 · 기록 파일 가운데 실제로 있는 것)을 함께 남기고 list 가 보인다.
새 명령 trace <이름> = 그 버전의 저장 기록 · 올린 기록과 프로젝트의 검증계획.csv 요구별 결과 · 승인기록.jsonl 을 보여 운영 상태에서 요구 · 검증으로 거슬러 찾게 한다(읽기만 함).
AI 가 부르는 restore 는 core/danger_guard.py 의 기본 목록이 허락 · 안전 확인 기록 없이는 막는다(직접 부르는 명령줄은 그대로). 시험 = core/test_round2_d12.py.
T2-S01 REQ-H07-164: 단계.json · 단계기록.jsonl 도 기록 파일이라 되돌리기가 지우거나 덮지 않는다(시험 = core/test_stage.py).
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
from datetime import datetime

import ledger_io

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
RECORDS = os.path.join(PROJECT, "versions.jsonl")
# 프레임워크 기록 파일(프로젝트 폴더 바로 아래): 되돌리기가 지우거나 덮지 않는다(R1 상-2 · 부딪힘 · 변경 기록 · 승인 · 시험 · 실행 · 결정 기록)
RECORD_FILES = ("versions.jsonl", "부딪힘.json", "change_log.jsonl", "pause.json", "승인.json", "시험실패기록.jsonl",
                "실행기록.jsonl", "사용자써봄.jsonl", "사용자고칠것.jsonl", "사용성시험기록.jsonl", "재확인대상.jsonl", "목표연결.csv", "사용자확인목록.jsonl", "결정기록.md", "작업장부.csv", "검증계획.csv",
                "unblock_log.jsonl", "unblock.json", "구상기록.md", "구상요약.md", "사람용명세.md", "기계용명세.json",
                "원문단위.json", "설계계획.md", "작업배정.csv", "원문추적표.csv", "변환검증보고서.md", "project.json", "네연속.json", "답길이.jsonl", "말씀기록.jsonl", "단계동의.json", "단계.json", "단계기록.jsonl",
                "승인기록.jsonl", "개발준비.json", "체크리스트.csv", "변경분석.md", "첫답대기.json", "첫답검사기록.json", "판정기록.jsonl", "앞지도.json", "답검사.jsonl", "비용알림기록.json",
                "시험실행기록.jsonl", "delegation_limits.json", "버그기록.jsonl", "되풀이기록.json", "시도기록.jsonl", "단계확인.json", "스킬호출.json", "통과지문.json", "흐름켬.json", "옛꼴프로젝트.json", "작은고침기록.jsonl")  # 시험 통과 기록(progress.py test-run) · 위임 한도 기록(limit_guard.py) = D13 실측 막다른 길 ④ · 진행 기록 · 탈출구 · 명세 · 설정도 되돌리지 않는다(R1 상-2 · R2 상-A · 승인 기록 · 개발 준비 · 체크리스트 = 2회차 D8 · 변경 분석 · 첫 답 대기 표지 = 2회차 D11)
try:  # G6h1 상-2: 막는 장치가 쓰는 기록 목록(protect_guard.RECORD_FILES · 추적표 · 추적기록 · 코드리뷰기록 …)도 합친다 — 프레임워크가 스스로 쓴 파일이 「저장하지 않은 변경」으로 저장을 막아 검토 → 저장 → 검토 맴돌기를 만들었다
    import protect_guard
    RECORD_FILES = tuple(dict.fromkeys(RECORD_FILES + tuple(protect_guard.RECORD_FILES)))
except ImportError as _err:  # 도구만 따로 복사해 쓰는 곳에서는 이 파일의 목록만 쓴다
    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
    error_log.note_broken("versions:module", _err)
    pass
RECORD_DIRS = ("승인본", "증거", "변경묶음_앞판")  # G7f: 변경 묶음의 앞 판 사본 · 승인한 설계 계획의 사본 폴더(2회차 D8) · 작업 증거 폴더 증거/: 되돌리기가 지우거나 덮지 않고, 저장하지 않은 변경으로 세지 않는다
NAME = re.compile(r"^[A-Za-z0-9._-]+$")
USAGE = ("쓰는 법:\n"
         "  python versions.py save <이름> --spec <명세 판>\n"
         "  python versions.py deployed <이름> --where <곳> --allowed <허락 기록> [--unit <작업 단위>]\n"
         "  python versions.py restore <이름>\n"
         "  python versions.py list\n"
         "  python versions.py trace <이름>")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(f"잘못 불렀습니다: {message}\n{USAGE}\n")
        sys.exit(2)


def git(*args):
    p = subprocess.run(["git", "-c", "core.quotepath=off", "-C", PROJECT, *args], capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


class RecordBroken(Exception):
    def __init__(self, line_no):
        super().__init__(line_no)
        self.line_no = line_no


def read_records():
    if not os.path.exists(RECORDS):
        return []
    out = []
    with open(RECORDS, encoding="utf-8") as f:
        for no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                raise RecordBroken(no)
    return out


def names(paths):
    """거절 글에 넣는 파일 이름: 다섯 개까지 · 나머지는 개수로."""
    return ", ".join(paths[:5]) + (f" 외 {len(paths) - 5}개" if len(paths) > 5 else "")


def add_record(rec):
    with open(RECORDS, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    import end_gate  # T3 REQ-H07-259: 도구가 적은 줄의 지문을 남겨 저장 · 단계 옮김 때 명령 창으로 고친 버전 기록과 가린다
    end_gate.record_version_line(os.path.dirname(RECORDS))


def refuse(why, how):
    sys.stderr.write(f"하지 않았습니다: {why}\n할 일: {how}\n")
    return 1


def unsaved_changes():
    """프로젝트 폴더 안의 저장하지 않은 파일 이름(기록 파일 제외). git status 가 실패하면 None."""
    code, out, _ = git("status", "--porcelain", "-z", "--", ".")
    if code != 0:
        return None
    prefix = git("rev-parse", "--show-prefix")[1].rstrip("\n")  # 저장소 맨 위 기준 경로
    keep = {prefix + name for name in RECORD_FILES}  # 저장하지 않은 기록 파일 때문에 거절하지 않는다(메인 대화 확인)
    entries = out.split("\0")
    paths, i = [], 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        if "R" in e[:2] or "C" in e[:2]:  # 이름 바꾼 파일은 다음 칸에 원래 이름이 온다
            i += 1
        if e[:2] == "??" and _installer_leftover(e[3:][len(prefix):] if e[3:].startswith(prefix) else e[3:]):
            continue  # 설치가 만든 지침 · 설정과 실행 흔적은 아직 git 에 없어도 저장하지 않은 작업이 아니다(2회차 마감 2회째 · 전체 과정 말 18: 첫 버전 저장이 막힘)
        if e[3:] not in keep and not any(e[3:].startswith(prefix + d + "/") for d in RECORD_DIRS):
            paths.append(e[3:])
    return paths


INSTALLER_NAMES = ("CLAUDE.md", ".gitignore", ".claude")  # 설치(install.py)가 프로젝트 폴더 바로 아래에 만드는 것


def _installer_leftover(rel):
    """git 에 올라가지 않은 새 파일 이름(프로젝트 폴더 기준)이 설치가 만든 것이거나 파이썬 실행 흔적(__pycache__ · .pyc)인가.
    shortcut: 아직 git 에 없는 것만 본다(이미 올라간 CLAUDE.md 를 고친 것은 저장하지 않은 변경으로 센다) · 이름이 같은 사용자의 CLAUDE.md 를 처음 만든 것도 지나간다, 고칠 때 = 사용자 파일과 설치 파일을 가릴 일이 실측될 때."""
    parts = rel.rstrip("/").split("/")
    return parts[0] in INSTALLER_NAMES or "__pycache__" in parts or rel.endswith(".pyc")


def cmd_save(a):
    if git("rev-parse", "--is-inside-work-tree")[0] != 0:
        return refuse("이 폴더는 git 저장소가 아닙니다", "git 저장소 안에서 다시 실행하십시오")
    if not NAME.match(a.name):
        return refuse(f"버전 이름 「{a.name}」에 쓸 수 없는 글자가 있습니다", "영문 · 숫자 · . _ - 만 써서 다시 부르십시오")
    if not a.spec.strip():
        return refuse("명세 판이 비어 있습니다", "--spec 에 명세 판 이름을 적어 다시 부르십시오")
    dirty = unsaved_changes()
    if dirty is None:
        return refuse("저장 상태를 읽지 못했습니다(git status 가 오류를 냈습니다)", "git 저장소 상태를 확인한 뒤 다시 부르십시오")
    if dirty:
        return refuse(f"저장하지 않은 변경이 있습니다: {names(dirty)}", "변경을 먼저 git 으로 저장(커밋)한 뒤 다시 부르십시오")
    if git("rev-parse", "-q", "--verify", f"refs/tags/ver/{a.name}")[0] == 0:
        return refuse(f"「{a.name}」 버전이 이미 있습니다", "다른 이름으로 다시 부르십시오")
    _, head, _ = git("rev-parse", "HEAD")
    head = head.strip()
    code, _, err = git("tag", f"ver/{a.name}", head)
    if code != 0:  # 이름표 없이 기록만 남기지 않는다
        return refuse("버전 이름표(git 태그)를 붙이지 못했습니다", err.strip())
    add_record({"event": "save", "name": a.name, "at": datetime.now().isoformat(timespec="seconds"), "code": head, "spec": a.spec})
    print(f"버전 「{a.name}」을 저장했습니다(명세 판 {a.spec} · 코드 {head[:7]}).")
    return 0


def previous_version(recs, name):
    """그 버전보다 앞에 저장한 마지막 다른 버전의 이름 · 없으면 「없음」(돌아갈 버전 · REQ-H10-08)."""
    before = []
    for r in recs:
        if r["event"] != "save":
            continue
        if r["name"] == name:
            break
        before.append(r["name"])
    return before[-1] if before else "없음"


def surviving_files():
    """되돌려도 남는 것(REQ-H10-12): 무시 목록(.gitignore)에 걸린 파일과 기록 파일 가운데 실제로 있는 것 · 프레임워크 폴더와 숨은 폴더는 뺀다 · 이름 목록."""
    found = {n for n in (*RECORD_FILES, *RECORD_DIRS) if os.path.exists(os.path.join(PROJECT, n))}
    code, out, _ = git("status", "--ignored", "--porcelain", "-z", "--", ".")
    if code == 0:
        prefix = git("rev-parse", "--show-prefix")[1].rstrip("\n")
        for e in out.split("\0"):
            if e.startswith("!! "):
                rel = e[3:][len(prefix):] if e[3:].startswith(prefix) else e[3:]
                top = rel.split("/")[0]
                if top and top != os.path.basename(FRAMEWORK) and not top.startswith("."):
                    found.add(rel.rstrip("/"))
    return sorted(found)


def cmd_deployed(a):
    if not a.where.strip() or not a.allowed.strip():
        return refuse("올린 곳 또는 허락 기록이 비어 있습니다", "--where 와 --allowed 에 적어 다시 부르십시오. 먼저 사용자께 쉬운 말로 여쭙고, 받은 허락 말씀을 그대로 --allowed 에 적습니다. AI 가 말씀을 지어 적지 않습니다.")
    recs = read_records()
    saves = [r for r in recs if r["event"] == "save" and r["name"] == a.name]
    if not saves:
        return refuse(f"「{a.name}」은(는) 저장한 적이 없는 버전입니다", "먼저 save 로 저장한 버전만 올린 기록을 남길 수 있습니다")
    saved = saves[-1]
    add_record({"event": "deployed", "name": a.name, "at": datetime.now().isoformat(timespec="seconds"), "where": a.where,
                "code": saved["code"], "spec": saved["spec"], "allowed": a.allowed,
                "돌아갈 버전": previous_version(recs, a.name), "되돌려도 남는 것": surviving_files(),
                **({"작업 단위": a.unit.strip()} if a.unit.strip() else {})})  # 2회차 D19 REQ-H08-06: 배포 승인도 작업 단위마다 따로 센다
    print(f"「{a.name}」을 {a.where}에 올린 기록을 남겼습니다. (실제 배포는 하지 않았습니다)")
    return 0


# shortcut: 기록 파일을 프로젝트 폴더 바로 아래에 둠 · 가벼운 태그 · restore 는 프로젝트 폴더 안의 추적 파일을 되돌림(프레임워크 폴더가 추적 중이면 그것도) · 태그 이름은 저장소 하나에 하나(같은 저장소의 다른 프로젝트와 이름이 겹치면 save 가 거절) · 실제 운영 서버의 버전은 바꾸지 않음(기록만), 고칠 때 = 이 도구가 실제 운영 서버에 올리는 일까지 맡게 할 때(3회차 이후)
def cmd_restore(a):
    if git("rev-parse", "--is-inside-work-tree")[0] != 0:
        return refuse("이 폴더는 git 저장소가 아닙니다", "git 저장소 안에서 다시 실행하십시오")
    tag = f"ver/{a.name}"
    if git("rev-parse", "-q", "--verify", f"refs/tags/{tag}")[0] != 0:
        return refuse(f"「{a.name}」 버전이 없습니다", "list 로 있는 버전 이름을 확인해 다시 부르십시오")
    dirty = unsaved_changes()
    if dirty is None:
        return refuse("저장 상태를 읽지 못했습니다(git status 가 오류를 냈습니다)", "git 저장소 상태를 확인한 뒤 다시 부르십시오")
    if dirty:
        return refuse(f"저장하지 않은 변경이 있습니다: {names(dirty)}", "그 변경을 잃지 않게 먼저 git 으로 저장(커밋)한 뒤 다시 부르십시오")
    # 무시 목록에 든 파일(자료 · .env 등)이 버전 때의 옛 내용으로 덮이면 거절한다 · 기록 파일은 뺀다
    # 경로가 같은 파일만이 아니라, 이름이 파일 ↔ 폴더로 바뀐 경우(data → data/x.db · logs/a.txt → logs)도 잃는 자료로 본다(C2 리뷰 2차 상)
    c1, tagged, _ = git("ls-tree", "-r", "--name-only", "-z", tag, ".")
    c2, tracked, _ = git("ls-files", "-z", "--", ".")
    c3, ignored, _ = git("ls-files", "-o", "-i", "--exclude-standard", "--directory", "-z", "--", ".")
    if c1 or c2 or c3:  # 검사하지 못했으면 지나가지 않는다(C2 리뷰 2차 하-2)
        return refuse("무시 목록에 든 파일이 덮이는지 검사하지 못했습니다(git 이 오류를 냈습니다)", "git 저장소 상태를 확인한 뒤 다시 부르십시오")
    touched = {f for f in (tagged + "\0" + tracked).split("\0") if f}  # 되돌리기가 쓰거나 지울 수 있는 파일
    folders = {"/".join(f.split("/")[:i]) for f in touched for i in range(1, f.count("/") + 1)}
    # 대소문자를 가리지 않는 저장소(core.ignorecase=true)에서는 이름을 소문자로 바꿔 견준다(Data.db 와 data.db 는 같은 파일)
    icase = git("config", "--get", "core.ignorecase")[1].strip().lower() == "true"

    def fold(p):
        return p.lower() if icase else p
    touched, folders = {fold(f) for f in touched}, {fold(f) for f in folders}

    def overlaps(path):
        parts = fold(path.rstrip("/")).split("/")
        return "/".join(parts) in touched | folders or any("/".join(parts[:i]) in touched for i in range(1, len(parts)))
    lost = [p for p in ignored.split("\0") if p and p.rstrip("/") not in RECORD_FILES and overlaps(p)]
    if lost:
        return refuse(f"되돌리면 무시 목록에 든 이 파일이 옛 내용으로 덮입니다: {names(lost)}", "그 파일을 다른 곳에 옮겨 둔 뒤 다시 부르십시오")
    # 기록 파일은 되돌리지도 저장하지도 않는다: 버전 뒤에 저장됐으면 「버전 뒤에 더한 파일」로 지워져 버전 기록이 사라진다(메인 대화 확인)
    spec = [".", *(f":(exclude){n}" for n in (*RECORD_FILES, *RECORD_DIRS)), ":(exclude,glob)**/.gitignore"]  # 프로젝트 폴더 안만(cwd 기준) · 기록 파일 · .gitignore 는 지금 판을 지킨다
    code, _, err = git("restore", f"--source={tag}", "--staged", "--worktree", "--", *spec)
    if code != 0:
        return refuse("되돌리지 못했습니다(git 이 오류를 냈습니다)", err.strip())
    # restore --staged 가 이미 올렸다 · 프로젝트 폴더 안의 것만 저장한다(기록 파일 versions.jsonl 이 함께 저장되지 않게)
    if git("diff", "--cached", "--quiet", "--", *spec)[0] != 0:
        code, _, err = git("commit", "-q", "-m", f"되돌림: {tag}", "--", *spec)
        if code != 0:  # 파일은 되돌렸지만 저장하지 못함 → 기록하지 않고 알린다
            return refuse("파일은 되돌렸지만 git 저장(커밋)을 하지 못했습니다",
                          f"git status 로 상태를 보고 문제를 고친 뒤 git commit 으로 저장하십시오({err.strip()})")
    _, head, _ = git("rev-parse", "HEAD")
    add_record({"event": "restore", "name": a.name, "at": datetime.now().isoformat(timespec="seconds"), "code": head.strip()})
    print(f"「{a.name}」 버전으로 되돌렸습니다. 되돌린 내용은 새 저장 하나로 남겼습니다. "
          "무시 목록에 든 파일과 프로젝트 폴더 밖은 건드리지 않았습니다. .gitignore 는 지금 판을 그대로 두었습니다.")
    return 0


def cmd_list(a):
    recs = read_records()
    saves = [r for r in recs if r["event"] == "save"]
    if not saves:
        print("아직 기록한 버전이 없습니다.")
        return 0
    for s in saves:
        print(f"{s['name']} · 명세 판 {s['spec']} · 코드 {s['code'][:7]} · {s['at']}")
        for d in recs:
            if d["event"] == "deployed" and d["name"] == s["name"]:
                print(f"    올림: {d['where']} ({d['at']})")
                if "돌아갈 버전" in d:  # 2회차 D12 이전의 올린 기록에는 없다
                    print(f"    돌아갈 버전: {d['돌아갈 버전']}")
                    print(f"    되돌려도 남는 것: {', '.join(d.get('되돌려도 남는 것', [])) or '없음'}")
    return 0


def _json_file(name):
    try:
        with open(os.path.join(PROJECT, name), encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("versions:_json_file", _err)
        return {}  # 못 읽으면 빈 사전이다 · 부른 쪽은 설정이 없을 때와 같게 다룬다


# shortcut: 요구 → 원문 단위 → 작업 번호는 프로젝트의 지금 기계용명세.json · 원문단위.json · 작업장부.csv 로 이음(그 버전을 저장할 때의 사본이 아님 · 작업장부의 「요구」 칸에 요구 번호가 든 작업만 이음), 버전별 사본을 남길 때 = 운영 중 장애 실측 뒤
def print_links():
    """승인된 판(승인.json)과 검증계획의 요구마다 이어진 원문 단위 · 작업 번호를 보인다(2회차 D20 REQ-H10-01)."""
    approved = [f"{k}(판 {v.get('판', '')} · {str(v.get('at', ''))[:10]})" for k, v in _json_file("승인.json").items() if isinstance(v, dict)]
    print("승인된 판: " + (" · ".join(approved) if approved else "없음"))
    plan = os.path.join(PROJECT, "검증계획.csv")
    if not os.path.exists(plan):
        return
    reqs = {r.get("id"): r for r in _json_file("기계용명세.json").get("요구") or [] if isinstance(r, dict)}
    units = {u.get("id"): u for u in _json_file("원문단위.json").get("단위") or [] if isinstance(u, dict)}
    tasks = {}
    ledger = os.path.join(PROJECT, "작업장부.csv")
    if os.path.exists(ledger):
        for row in ledger_io.read_rows(ledger):
            for rid in re.split(r"[,\s]+", row.get("요구") or ""):
                if rid:
                    tasks.setdefault(rid, []).append(f"{row.get('작업 ID', '')}({row.get('진행 상태', '')})")
    print("요구 → 원문 단위 → 작업:")
    with open(plan, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rid = row.get("요구 번호", "")
            src = [f"{uid}(" + (f"줄 {units[uid].get('줄')}: {units[uid].get('글')}" if uid in units else "원문단위.json 에 없음") + ")"
                   for uid in (reqs.get(rid) or {}).get("원문") or []]
            print(f"  {rid} · 원문 {' / '.join(src) or '없음'} · 작업 {' / '.join(tasks.get(rid, [])) or '없음'}")


COMMON = {"있다", "없다", "한다", "된다", "하면", "되면", "경우", "때문", "에서", "으로", "에게", "그리고", "하지", "않는다", "않고", "합니다", "됩니다", "입니다", "이다", "수가", "것이"}


def _read_csv(project, name):
    path = os.path.join(project, name)
    try:
        return [r for r in ledger_io.read_rows(path) if (r.get("요구 번호") or "").strip()]  # 표 읽기는 ledger_io 한 곳으로(g6e1 전수 대조)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("versions:_read_csv", _err, project)
        return []  # 표를 못 읽으면 빈 목록이다 · 부른 쪽은 표가 없을 때와 같게 다룬다


# shortcut: 문제 글의 낱말(두 글자 이상 · 흔한 어미는 뺌)이 요구 문장에 글자로 있는지와 추적표에 적힌 바뀐 파일 이름이 문제 글에 나오는지로만 고른다(뜻이 이어진 요구라도 낱말이 다르면 놓침 — 그때는 요구 목록을 trace 가 그대로 보이니 사람이 고름 · 작은 AI 판정은 부르지 않음), 고칠 때 = 놓친 관련 요구가 실제로 나올 때
def related_requirements(project, problem, limit=5):
    """REQ-H10-04: 운영에서 생긴 문제 글에서 관련 요구 후보를 고른다 → [(점수, 요구 번호, 요구 문장, 결과, 바뀐 파일, 시험)] 점수가 높은 순. 검증계획.csv 의 요구 문장 · 추적표.csv 의 바뀐 파일 · 시험을 쓴다."""
    words = {w for w in re.findall(r"[가-힣A-Za-z0-9_.\-/]{2,}", problem or "") if w not in COMMON}
    trace = {(r.get("요구 번호") or "").strip(): r for r in _read_csv(project, "추적표.csv")}
    found = []
    for r in _read_csv(project, "검증계획.csv"):
        rid = (r.get("요구 번호") or "").strip()
        sentence = r.get("요구 문장") or ""
        t = trace.get(rid, {})
        files = (t.get("바뀐 파일") or "").split()
        score = sum(1 for w in words if w in sentence) + sum(2 for f in files if f and (f in problem or os.path.basename(f) in problem))
        if score:
            found.append((score, rid, sentence, r.get("결과", "") or "결과 없음", t.get("바뀐 파일", ""), t.get("시험", "")))
    return sorted(found, key=lambda x: (-x[0], x[1]))[:limit]


def print_related(project, problem):
    rows = related_requirements(project, problem)
    print(f"문제 「{problem[:60]}」 와 관련된 요구 후보:" if rows else f"문제 「{problem[:60]}」 에서 낱말이 겹치는 요구를 찾지 못했습니다 — 위 요구별 결과 목록에서 직접 고르거나 문제를 더 구체적인 말(화면 이름 · 파일 이름 · 기능 이름)로 다시 적어 --about 에 넣습니다.")
    for score, rid, sentence, result, files, tests in rows:
        print(f"  {rid} · {sentence} → 결과: {result}" + (f" · 바뀐 파일: {files}" if files else "") + (f" · 시험: {tests}" if tests else "") + f" (겹친 정도 {score})")


# shortcut: 검증계획.csv 와 승인기록.jsonl 은 프로젝트의 지금 파일을 그대로 보임(그 버전을 저장할 때의 사본이 아님), 버전별 검증 사본을 남길 때 = 운영 중 장애 실측 뒤
def cmd_trace(a):
    recs = read_records()
    saves = [r for r in recs if r["event"] == "save" and r["name"] == a.name]
    if not saves:
        return refuse(f"「{a.name}」은(는) 저장한 적이 없는 버전입니다", "list 로 있는 버전 이름을 확인해 다시 부르십시오")
    s = saves[-1]
    print(f"버전 「{a.name}」 저장 기록: 명세 판 {s['spec']} · 코드 판 {s['code']} · {s['at']}")
    deployed = [r for r in recs if r["event"] == "deployed" and r["name"] == a.name]
    for d in deployed:
        print(f"올린 기록: {d['where']} ({d['at']}) · 허락: {d['allowed']}")
    if not deployed:
        print("올린 기록: 없음")
    plan = os.path.join(PROJECT, "검증계획.csv")
    if os.path.exists(plan):
        print("검증계획.csv 요구별 결과:")
        with open(plan, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                print(f"  {row.get('요구 번호', '')} · {row.get('요구 문장', '')} → {row.get('결과', '') or '결과 없음'}")
    else:
        print("검증계획.csv: 없음")
    print_links()
    log = os.path.join(PROJECT, "승인기록.jsonl")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            lines = [ln.strip() for ln in f if ln.strip()]
        print(f"승인기록.jsonl: {len(lines)}건" + ("".join(f"\n  {ln}" for ln in lines[-10:])))
    else:
        print("승인기록.jsonl: 없음")
    if getattr(a, "about", ""):
        print_related(PROJECT, a.about)
    return 0


def main(argv=None):
    p = Parser(prog="versions.py")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("save")
    s.add_argument("name")
    s.add_argument("--spec", required=True)
    d = sub.add_parser("deployed")
    d.add_argument("name")
    d.add_argument("--where", required=True)
    d.add_argument("--allowed", required=True)
    d.add_argument("--unit", default="")
    r = sub.add_parser("restore")
    r.add_argument("name")
    sub.add_parser("list")
    t = sub.add_parser("trace")
    t.add_argument("name")
    t.add_argument("--about", default="", help="운영 중 생긴 문제를 한두 문장으로 — 관련 요구 후보를 골라 보인다")
    a = p.parse_args(argv)
    if a.cmd is None:
        sys.stderr.write(USAGE + "\n")
        return 2
    try:
        return {"save": cmd_save, "deployed": cmd_deployed, "restore": cmd_restore, "list": cmd_list, "trace": cmd_trace}[a.cmd](a)
    except RecordBroken as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return refuse(f"기록 파일 versions.jsonl 의 {e.line_no}번째 줄이 깨졌습니다", "그 줄을 고치거나 지운 뒤 다시 부르십시오")
    except ledger_io.LedgerEncodingError as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return refuse(str(e), "저장 방식을 바꾼 뒤 같은 명령을 다시 부르십시오")


if __name__ == "__main__":
    sys.exit(main())
