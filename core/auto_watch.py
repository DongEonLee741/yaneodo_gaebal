"""G4 REQ-H08-62 · H09-25 · H08-63 — 사실을 프레임워크가 직접 읽는다: 통과 뒤에 바뀐 파일 · 지금 저장 판에 맞는 전체 시험.

AI 가 `changed` 를 부르지 않아도 통과 표시 뒤에 그 요구와 이어진 파일(작업 장부의 영향 범위)이 바뀌었으면 재확인 대상으로 되돌릴 수 있게 파일 지문을 남기고 견준다.
- 통과지문.json = {요구: {파일: 지문}}. progress.py verify 가 통과를 적을 때 남긴다(AI 가 못 고침: core/protect_guard.py 의 기록 파일).
- 견주기(changed) = 통과 줄이 있는 요구의 지문과 지금 파일을 견줘 다른 파일 목록을 돌려준다. 되돌리는 쪽(progress.py auto_sync)이 재확인대상.jsonl 에 「자동」 으로 남긴다.
- 지금 판의 지문(version_print) = 기록 파일을 뺀 프로젝트 파일 내용의 지문. test-run 이 돌린 뒤의 지문을 시험 실행 기록에 남기고(버전지문), 끝맺음 때 지금 지문과 맞는지 본다(full_run_problem).
shortcut: 관련은 영향 범위 칸에 적힌 파일 · 폴더로만 본다(적지 않은 의존은 놓침 — rework.related 와 같은 한계), 지문은 파일 내용 해시라 시험이 돌 때마다 새 파일을 만드는 시험은 늘 낡음으로 보임, 고칠 때 = 실제로 놓치거나 헛으로 잡힌 일이 나올 때.
시험 = adapters/claude-code/test_final_g4.py.
"""
import hashlib
import json
import os
import subprocess
from datetime import datetime

import work_plan

FILE = "통과지문.json"
SKIP_DIRS = {".git", "node_modules", "__pycache__", "증거", "승인본"}
MAX_FILES = 5000
# G6a 중-4: 프레임워크 도구가 프로젝트 폴더에 스스로 쓰는 기록 · 안내 · 표(진행 · 연결 · 용어 · 결정 목록). 시험을 돌린 뒤 이 파일들이 생기거나 바뀌어도 시험 결과가 달라지지 않으므로 지문에서 뺀다.
# shortcut: 이름 목록이라 새 도구가 새 기록 파일을 만들면 이 목록에 더해야 한다(test_final_g6a 가 알려진 이름만 확인함), 고칠 때 = 새 기록 파일을 더하는 작업에서
TOOL_WRITTEN = ("목표연결.csv", "사용자확인목록.jsonl", "사용자확인안내.md", "기호검사기록.json", "용어소개.json", "주제표보임.json", "기술결정목록.md", "강제장치표.csv",
                "말씀대조기록.jsonl", "짚어여쭘기록.jsonl", "앞답기록.jsonl",
                # 2026-12-10: 맡김.json 은 말씀마다 다시 쓰여 대화 한 번에 시험 판이 낡은 것이 됨 · 나머지는 절차 도구가 쓰는 명세 · 계획 · 기록 파일
                "맡김.json", "구현차례.json", "명세판정기록.json", "실패요구목록.csv", "조각확인.jsonl", "뜻분류표.csv", "요구압축.json", "원문단위.json",
                "원문추적표.csv", "작업단위설명.csv", "작업배정.csv", "체크리스트.csv")
DOC_DIRS = ("memory", "핸드오프")  # 세션 기록 폴더: 시험 판 지문(version_print)에서만 뺀다 — 요구 재확인 감시는 문서도 산출물일 수 있어 그대로 본다


def _fw_dir():
    return os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _records():
    """버전 지문에서 뺄 기록 · 표 파일(프레임워크가 스스로 바꾸는 것)."""
    from protect_guard import APPROVAL_FILE, RECORD_FILES, TABLE_FILES
    return {os.path.normcase(n) for n in (*RECORD_FILES, *TABLE_FILES, APPROVAL_FILE, FILE, *TOOL_WRITTEN, "부딪힘.json", "버그기록.jsonl", "시험실패기록.jsonl", "접수기록.jsonl")}


def project_files(project):
    """프로젝트 안의 파일(프로젝트 기준 상대 경로 · 슬래시) 목록. git 이 있으면 추적 파일 + 무시되지 않은 새 파일, 아니면 폴더를 훑는다. 프레임워크 폴더 · 점으로 시작하는 폴더 · 기록 파일은 뺀다."""
    names = None
    try:
        r = subprocess.run(["git", "ls-files", "-z", "-c", "-o", "--exclude-standard"], cwd=project, capture_output=True, timeout=60)
        if r.returncode == 0:
            names = [x.decode("utf-8", errors="replace") for x in r.stdout.split(b"\0") if x]
    except (OSError, subprocess.SubprocessError) as _err:  # git 목록을 못 받으면 모름(None)으로 두고 부르는 쪽이 따로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("auto_watch:project_files", _err, project)
        names = None
    root = os.path.normcase(os.path.realpath(project))
    fw = _fw_dir()
    if names is None:
        names = []
        for dirpath, dirs, files in os.walk(project):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) != fw]
            names += [os.path.relpath(os.path.join(dirpath, n), project).replace("\\", "/") for n in files]
    skip = _records()
    out = []
    for n in names:
        parts = n.replace("\\", "/").split("/")
        if any(p in SKIP_DIRS or p.startswith(".") for p in parts[:-1]) or (len(parts) == 1 and os.path.normcase(parts[0]) in skip):
            continue
        full = os.path.normcase(os.path.realpath(os.path.join(project, n)))
        if full == fw or full.startswith(fw + os.sep) or not full.startswith(root + os.sep):
            continue
        out.append("/".join(parts))
        if len(out) >= MAX_FILES:
            break
    return sorted(set(out))


def digest(project, rel):
    """파일 내용 지문(없으면 None)."""
    try:
        with open(os.path.join(project, rel), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError as _err:  # 파일을 못 읽으면 지문 없음(None)으로 돌려준다 · 부르는 쪽이 그 파일을 바뀐 것으로 보고 다시 확인한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("auto_watch:digest", _err, project)
        return None


def req_files(tasks, req, files, split_ids):
    """요구에 이어진 작업의 영향 범위에 드는 파일."""
    scopes = [t.get("영향 범위") or "" for t in tasks if req in split_ids(t.get("요구"))]
    return [f for f in files if any(work_plan.scopes_overlap(s, f) for s in scopes)]


_BROKEN = (f"{FILE}(통과한 요구의 파일 지문 기록)이 깨졌거나 읽을 수 없습니다. 이대로 지문을 새로 만들면 통과 뒤에 바뀐 파일을 놓치게 되므로 멈춥니다. "
           f"사용자께 알려 {FILE} 을 지워도 되는지 여쭙니다(지우면 지금 파일 모습이 새 기준이 되고, 그 전에 바뀐 파일은 다시 확인되지 않습니다)")


def _load(project):
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return {}  # 지문 기록이 아직 없으면(처음 감시를 시작할 때) 빈 기록이다
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(_BROKEN) from e
    if not isinstance(data, dict):
        raise ValueError(_BROKEN)
    return data


def _save(project, data):
    path = os.path.join(project, FILE)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(path + ".tmp", path)


def remember(project, tasks, reqs, split_ids):
    """요구마다 지금 파일 지문을 남긴다(통과를 적을 때 · 동작 그대로를 받을 때 · 처음 보는 통과 줄의 기준)."""
    reqs = list(reqs)
    if not reqs:
        return
    data = _load(project)
    files = project_files(project)
    for req in reqs:
        data[req] = {f: digest(project, f) for f in req_files(tasks, req, files, split_ids)}
    _save(project, data)


def changed(project, tasks, plan, passed_kind, split_ids):
    """→ {요구: [바뀐 파일]}: 통과 줄인데 남긴 지문과 지금 파일이 다른 요구. 지문이 없는 통과 줄은 지금 모습을 기준으로 남기고(바뀐 것으로 치지 않음) 비어 있는 채로 둔다."""
    data = _load(project)
    files = project_files(project)
    out, fresh, grown = {}, [], False
    for r in plan:
        req = (r.get("요구 번호") or "").strip()
        if not req or passed_kind(r.get("결과")) != "통과":
            continue
        if req not in data:
            fresh.append(req)
            continue
        now = {f: digest(project, f) for f in req_files(tasks, req, files, split_ids)}
        # shortcut: 통과 뒤 새로 생긴 파일은 바뀜으로 세지 않고 기준에만 더한다(2026-12-07 손글씨 풀이: 「tests/」 범위에 새 시험 파일이 생겨 앞 요구가 풀림) · 이미 있던 파일을 고치지 않고 새 파일만으로 동작이 바뀌는 구조(파일을 훑어 부르는 플러그인)는 놓침, 고칠 때 = 그런 프로젝트가 실제로 나올 때
        for f in set(now) - set(data[req]):
            data[req][f], grown = now[f], True
        hit = sorted(f for f in set(now) | set(data[req]) if now.get(f) != data[req].get(f))
        if hit:
            out[req] = hit
    if grown:
        _save(project, data)
    if fresh:
        remember(project, tasks, fresh, split_ids)
    return out


def version_print(project):
    """지금 판의 지문: 기록 파일을 뺀 프로젝트 파일 이름과 내용을 모두 합친 해시(저장 여부와 상관없이 지금 파일의 모습)."""
    h = hashlib.sha1()
    for f in project_files(project):
        if f.split("/")[0] in DOC_DIRS or ("/" not in f and f.lower().endswith(".md")):  # 맨 위 문서 · 세션 기록은 시험 결과를 바꾸지 않는다
            continue
        h.update(f.encode("utf-8"))
        h.update((digest(project, f) or "-").encode("ascii"))
    return h.hexdigest()


def full_run_problem(project):
    """끝맺음 때: 지금 판으로 돌린 전체 시험이 통과한 기록이 있는가 → 없으면 까닭 글, 있으면 빈 글.
    G12d REQ-H08-63: git 저장소가 아니어도 · 파일 모습(버전지문)이 없는 옛 시험 기록이어도 건너뛰지 않는다(파일 내용 지문은 git 이 없어도 잰다)."""
    import rework
    runs = rework.read(project, rework.CODE_RUNS)
    if not runs:
        if not os.path.exists(os.path.join(project, ".git")):  # test-run 은 git 이 있어야 돌아서, git 이 없는 폴더에 「test-run 을 하라」 고 하면 막다른 길이다 — 이 경우만 기록이 없어도 지나가고 옛 검사가 맡는다
            return ""
        return "기계 시험을 지금 저장한 판으로 전부 돌린 기록이 없습니다(test-run)"
    last = runs[-1]
    if "버전지문" not in last:
        # shortcut: 파일 모습 없는 옛 시험 기록은 흐름을 켠 git 프로젝트에서만 거절하고 그 밖(흐름을 켜지 않은 옛 꼴 · git 아님)은 옛 검사(수정 시각)로 물러남 — test-run 은 git 이 있어야 돌고 늘 모습을 남기니 그 밖의 옛 기록은 손으로 쓴 시험 바탕에 많아 한꺼번에 막지 않음, 고칠 때 = 옛 꼴 프로젝트를 더 쓰지 않을 때
        if not (work_plan.flow_on(project) and os.path.exists(os.path.join(project, ".git"))):
            return ""
        return "마지막 기계 시험 기록에 그때의 파일 모습이 남아 있지 않아(옛 판이 남긴 기록) 지금 저장한 판과 맞는지 알 수 없습니다(test-run 을 다시 돌립니다)"
    if last.get("통과") is not True:
        return "마지막으로 돌린 기계 시험이 통과하지 못했습니다(test-run 을 고쳐 다시 통과시킵니다)"
    if last.get("버전지문") != version_print(project):
        return ("기계 시험을 돌린 뒤에 파일이 바뀌어 지금 저장한 판으로 돌린 전체 시험 기록이 없습니다" + _changed_note(project, last.get("at")) + "(test-run 을 다시 돌립니다)")
    return ""


def _changed_note(project, at):
    """시험을 돌린 시각(at) 뒤에 고친 파일 이름(수정 시각으로 찾음) 한 마디 — 「바뀌어」 만으로는 어느 파일인지 몰라 사용자와 AI 가 코드가 바뀐 줄 안다(G6a 중-4).
    shortcut: 수정 시각으로만 찾아 이름이 달라졌거나 지워진 파일 · 시각이 어긋난 복사는 못 찾는다(그때는 못 찾았다고 적음), 고칠 때 = 시험 때의 파일별 지문을 남길 일이 생길 때."""
    try:
        since = datetime.fromisoformat(str(at))
    except ValueError as _err:  # 시각 글이 읽히지 않으면 어느 파일인지 찾지 못한 것(빈 글)으로 돌려준다 · 파일 목록은 참고 글일 뿐 확인 요구 자체는 그대로 남는다
        if at:  # 값이 아예 없는 것은 늘 있는 일이라 남기지 않고, 값이 있는데 읽히지 않는 것만 오류기록에 남긴다(REQ-H07-71)
            import error_log
            error_log.note_broken("auto_watch:_changed_note", _err, project)
        return ""
    hit = []
    for f in project_files(project):
        try:
            if datetime.fromtimestamp(os.path.getmtime(os.path.join(project, f))) >= since:
                hit.append(f)
        except OSError as _err:  # 수정 시각을 못 읽는 파일은 바뀐 목록에서 뺀다 · 지워졌거나 접근이 안 되는 파일이며 목록이 비면 아래에서 「찾지 못했습니다」 로 알린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("auto_watch:_changed_note", _err, project)
            continue
    if not hit:
        return "(어느 파일인지는 수정 시각으로 찾지 못했습니다 — 이름이 바뀌었거나 지운 파일일 수 있습니다)"
    return f"(바뀐 것으로 보이는 파일: {' · '.join(hit[:5])}{f' 외 {len(hit) - 5}개' if len(hit) > 5 else ''})"
