"""3회차 E4 T3-B097 REQ-H08-61 · 62 · H09-22 · 25 ~ 27 (+ T3-B095 REQ-H09-23 · 24) — 재확인 대상.

무언가 바뀌면(progress.py changed) 바뀐 곳과 관련된 요구의 통과 표시가 검증계획.csv 에서 「재확인 대상」으로 되돌아가고, 관련된다고 본 까닭을 보인다.
관련 = 그 요구에 이어진 작업의 영향 범위가 바뀐 파일과 겹침(work_plan.scopes_overlap). 어느 요구와도 겹치지 않으면 관련을 판단할 수 없는 것이라 기계 시험 전부를 다시 돌려야 한다.
동작이 그대로인 변경(--behavior-same)은 기계 시험이 바뀐 파일보다 나중에 모두 통과했을 때만 되돌리지 않는다(시험실행기록.jsonl 의 마지막 줄).
재확인 대상이 하나라도 남으면 요구를 완료로 적지 않고, 작업을 끝으로 적지 않고, 다 됐다고 하지 않는다(progress.py all-done).
되돌린 것과 까닭은 재확인대상.jsonl 에 남고 report 에 바뀐 곳만 보인다. 사용자가 더 되돌리라고 하면 progress.py recheck.
"""
import json
import os
import re
import subprocess
from datetime import datetime, timedelta

import work_plan

FILE = "재확인대상.jsonl"
MARK = "재확인 대상"
CODE_RUNS = "시험실행기록.jsonl"
SLACK = timedelta(seconds=2)  # 시험 기록의 시각은 초까지만 적혀 파일 시각보다 최대 1초 이르게 보인다


def stamp():
    return datetime.now().isoformat(timespec="microseconds")


def read(project, name=FILE):
    path = os.path.join(project, name)
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("rework:read", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
                if isinstance(row, dict):
                    out.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("rework:read", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다(기록이 적게 보인다)
    return out


def append(project, row):
    with open(os.path.join(project, FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": stamp()}, ensure_ascii=False) + "\n")


def is_marked(result):
    return (result or "").strip().startswith(MARK)


def marked(plan_rows):
    """재확인 대상으로 남은 요구 번호 목록."""
    return [(r.get("요구 번호") or "").strip() for r in plan_rows if is_marked(r.get("결과"))]


def marked_text(old, why):
    return f"{MARK} · 바뀐 곳과 관련됨({why}) · 이전 결과: {old}"


# shortcut: 관련은 영향 범위 칸에 적힌 파일이 바뀐 파일과 겹치는지로만 봄(칸에 안 적힌 의존은 놓침) · 사람 확인 요구와 기계 시험 요구를 가리지 않음, 고칠 때 = 놓친 의존이 실제로 나올 때(4회차 이후)
def related(tasks, files, split_ids):
    """→ {요구 번호: 까닭 글}: 이어진 작업의 영향 범위가 바뀐 파일과 겹치는 요구."""
    out = {}
    for t in tasks:
        scope = t.get("영향 범위") or ""
        hit = [f for f in files if work_plan.scopes_overlap(scope, f)]
        if not hit:
            continue
        for req in split_ids(t.get("요구")):
            out.setdefault(req,f"작업 {t.get('작업 ID')} 의 영향 범위({scope.strip()})가 바뀐 {' · '.join(hit)} 와 겹침")
    return out


def _dt(text):
    try:
        return datetime.fromisoformat(str(text))
    except ValueError as _err:  # 글 · 숫자 · 시각 바꾸기가 안 맞으면 정상 갈림길(고장 아님)
        if text:  # 값이 아예 없는 것은 늘 있는 일이라 남기지 않고, 값이 있는데 읽히지 않는 것만 오류기록에 남긴다(REQ-H07-71)
            import error_log
            error_log.note_broken("rework:_dt", _err)
        return None  # 시각 글을 읽지 못하면 None 을 돌려 부른 쪽이 시각 없음으로 다룬다


def last_run(project):
    runs = read(project, CODE_RUNS)
    return runs[-1] if runs else None


def passed_after(project, moment):
    """시험실행기록.jsonl 의 마지막 줄이 통과이고 moment(datetime) 이후에 돌았는가."""
    run = last_run(project)
    when = _dt((run or {}).get("at"))
    return bool(run and run.get("통과") is True and when and when + SLACK >= moment)


# shortcut: 「동작이 그대로」는 AI 의 말을 받되 마지막 시험 통과 시각이 바뀐 파일의 고친 시각보다 늦은지만 봄(시험이 바뀐 파일을 실제로 돌렸는지는 못 봄), 고칠 때 = 시험 지문 대조가 필요해질 때(4회차 이후)
def behavior_same_ok(project, files):
    """동작이 그대로라는 말을 받아도 되는가 → (참/거짓, 까닭). 기계 시험의 마지막 결과가 통과이고 바뀐 파일의 마지막 고친 시각 이후여야 한다."""
    newest = None
    for f in files:
        p = f if os.path.isabs(f) else os.path.join(project, f)
        try:
            when = datetime.fromtimestamp(os.path.getmtime(p))
        except OSError as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("rework:behavior_same_ok", _err, project)
            return False, f"바뀐 파일 {f} 을 찾지 못해 시험이 그 뒤에 돌았는지 알 수 없습니다"
        newest = when if newest is None or when > newest else newest
    if newest is None:
        return False, "바뀐 파일이 없습니다"
    if not passed_after(project, newest):
        return False, "기계 시험(test-run)이 바뀐 파일을 고친 뒤에 모두 다시 통과한 기록이 없습니다"
    return True, ""


SKIP_DIRS = {".git", "node_modules", "__pycache__", "증거", "승인본"}


def _tracked_code(project):
    """F5d 하-12: git 이 추적하는 파일들의 프로젝트 기준 상대 경로 집합(저장소가 아니거나 git 이 없으면 None = 복사본을 가리지 않음)."""
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files", "-z"], cwd=project, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("rework:_tracked_code", _err, project)
        return None  # git 이 없으면 None 을 돌려 복사본을 가리지 않는다(함수 설명)
    if p.returncode != 0:
        return None
    return {x.decode("utf-8", errors="replace") for x in p.stdout.split(b"\0") if x}


def _is_copy_of_tracked(project, path, tracked):
    """F5d 하-12: 추적되지 않는 코드 파일이 추적되는 같은 이름 파일과 내용이 똑같은 복사본인가(배포용 복사본은 코드를 고친 것이 아니다 · 내용이 다르거나 짝이 없으면 아니다).
    쉽게 되돌릴 쪽 — 똑같은 것만 빼고 나머지는 지금처럼 센다."""
    if tracked is None:
        return False
    rel = os.path.relpath(path, project).replace("\\", "/")
    if rel in tracked:
        return False
    try:
        with open(path, "rb") as f:
            mine = f.read()
        for other in (t for t in tracked if t.rsplit("/", 1)[-1] == os.path.basename(path)):
            with open(os.path.join(project, other), "rb") as f:
                if f.read() == mine:
                    return True
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("rework:_is_copy_of_tracked", _err, project)
        return False  # 파일을 못 읽으면 복사본이 아닌 것으로 본다(False) — 복사본으로 빼는 일이 없어져 더 세는 쪽이다
    return False


def newest_code_time(project):
    """프로젝트 안의 코드 파일(repo_guard.CODE_SUFFIXES)이 가장 나중에 고쳐진 시각과 그 파일(없으면 (None, "")). 프레임워크 폴더와 점으로 시작하는 폴더는 보지 않는다(회차 끝 리뷰 1 상-6).
    shortcut: 파일 고친 시각(mtime)으로만 봄 — 시각이 조작되거나 복사로 보존된 파일 · 코드가 아닌 설정 파일의 변경은 놓침, 고칠 때 = 시험 기록의 판 지문으로 견줄 일이 생길 때(4회차 이후)."""
    from repo_guard import CODE_SUFFIXES
    fw = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    tracked = _tracked_code(project)
    newest, which = None, ""
    for dirpath, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) != fw]
        for n in names:
            if not n.lower().endswith(CODE_SUFFIXES):
                continue
            if _is_copy_of_tracked(project, os.path.join(dirpath, n), tracked):
                continue
            try:
                when = datetime.fromtimestamp(os.path.getmtime(os.path.join(dirpath, n)))
            except OSError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("rework:newest_code_time", _err, project)
                continue  # 수정 시각을 못 읽는 파일 하나는 가장 새 시각 계산에서 뺀다
            if newest is None or when > newest:
                newest, which = when, os.path.relpath(os.path.join(dirpath, n), project).replace("\\", "/")
    return newest, which


def project_relative(project, path):
    """프로젝트 안의 파일을 가리키는 절대 경로(드라이브 꼴 · Git Bash 꼴 /c/…)를 프로젝트 기준 상대 경로로 바꾼다. 프로젝트 밖이거나 상대 경로면 슬래시로만 맞춘다(회차 끝 리뷰 1 중-3)."""
    text = path.replace("\\", "/")
    m = re.match(r"^/([A-Za-z])/(.*)$", text)
    if m:
        text = f"{m.group(1).upper()}:/{m.group(2)}"
    if not (os.path.isabs(text) or re.match(r"^[A-Za-z]:/", text)):
        return text
    try:
        rel = os.path.relpath(text, project).replace("\\", "/")
    except ValueError as _err:  # 다른 드라이브라 상대 경로가 없으면 받은 경로를 그대로 쓴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("rework:project_relative", _err, project)
        return text
    return text if rel.startswith("..") else rel


def last_change(project):
    """가장 나중에 일어난 되돌림 · 모름 · 동작 그대로 기록의 시각(없으면 None)."""
    times = [_dt(r.get("at")) for r in read(project) if r.get("event") in ("mark", "unknown")]
    times = [t for t in times if t]
    return max(times) if times else None


def mark_events(project):
    return [r for r in read(project) if r.get("event") == "mark"]


def latest_mark_for(project, reqs):
    """주어진 요구들 가운데 가장 나중에 재확인 대상으로 되돌린 시각 글(없으면 빈 글)."""
    wanted = set(reqs)
    return max((r.get("at") or "" for r in mark_events(project) if r.get("요구") in wanted), default="")


def report_lines(project, plan_rows):
    """report 에 바뀐 곳만 보이는 글: 되돌린 확인과 까닭 · 되돌리지 않은 동작 그대로 변경."""
    events = read(project)
    if not events:
        return []
    out = []
    pending = set(marked(plan_rows))
    reverted = [r for r in events if r.get("event") == "mark"]
    if reverted:
        out.append(f"바뀐 곳과 관련해 재확인 대상으로 되돌린 확인(아직 남은 것 {len(pending)}):")
        for r in reverted:
            out.append(f"  - {r.get('요구')}: {r.get('까닭')}" + (" · 아직 재확인 전" if r.get("요구") in pending else " · 다시 확인함"))
    for r in events:
        if r.get("event") == "keep":
            out.append(f"되돌리지 않은 변경(동작이 그대로 · 기계 시험이 모두 다시 통과함): {' · '.join(r.get('파일') or [])} — {r.get('까닭') or '까닭 없음'}")
        if r.get("event") == "unknown":
            out.append(f"어느 요구와 관련되는지 판단할 수 없던 변경: {' · '.join(r.get('파일') or [])} — 기계 시험 전부를 다시 돌려야 합니다")
    if reverted:
        out.append("더 되돌릴 확인이 있으면 말씀해 주십시오(recheck) — 말씀하신 대로 되돌립니다.")
    return out
