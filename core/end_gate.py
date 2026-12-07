"""작업 장부의 끝 표시는 프레임워크 도구만 적는다 — 명령 창으로 고친 끝을 단계를 넘기기 전 · 저장하기 전에 도구의 기록과 대조해 거절한다(K3 REQ-H08-90).

고치는 순간에 글자를 읽어 막는 장치(파일 도구 쪽 끝 표시 막기)는 넓히지 않는다. 도구(progress.py task)가 작업 상태를 바꿀 때마다 끝표시기록.jsonl 에 한 줄을 남기고,
이 파일은 장부의 끝 표시가 그 기록의 가장 나중 상태와 맞는지 단계 관문(stage.py next)과 저장 관문(repo_guard 의 git commit)에서 본다.
기록 파일이 아직 없어도 대조한다(REQ-H08-90 「끝 표시는 프레임워크 도구만 적는다」 에 조건이 없음 · 2026-11-16  으로 「기록 없는 옛 프로젝트는 막지 않음」 · 「처음 부를 때 그때까지의 끝을 이어받음」 예외를 없앰) — 도구가 적지 않은 끝은 기록이 없으므로 모두 어긋남이다.
시험 = adapters/claude-code/test_final_k3.py 의 EndMarkOnlyByToolIsCheckedAtGates.
K19(REQ-H07-259): 같은 방식을 진행 상태 전체(할 일 · 진행 중)와 검증 계획의 결과 칸으로 넓힌다 — 이 두 표를 명령 창으로 고치는 명령은 명령 글자로 막지 않고(되돌릴 수 있는 일),
저장 · 단계 옮김 때 「마지막으로 저장한 값(git HEAD) 과 다른 칸은 도구가 적은 기록과 같아야 한다」 로 거절한다(cell_gaps). 검증 계획의 칸은 도구가 쓸 때(progress.write_table · spec_pipeline) 바뀐 칸만 이 기록에 남긴다(record_plan_cells).
시험 = adapters/claude-code/test_final_k19.py.
T3(REQ-H07-259): 같은 방식을 버전 기록(versions.jsonl · version_gaps)과 개발 준비 전에 바뀐 코드 파일(code_gap_problems)로 넓힌다 — 명령 창으로 고치는 명령은 글자로 막지 않고 저장 · 단계 옮김 때 결과를 대조해 거절한다. 시험 = adapters/claude-code/test_final_t3.py.
# shortcut: 프로젝트 폴더 바로 아래의 작업장부.csv 만 본다(하위 폴더 장부는 못 봄) · 기록 파일을 명령 창으로 같이 고치는 길은 못 막는다(다른 도구 쓰는 기록 파일과 같은 한계 · protect_guard 가 파일 도구 쓰기만 막음), 고칠 때 = 그 길로 거짓 끝이 실제로 나왔을 때
"""
import hashlib
import json
import os
import subprocess
from datetime import datetime

LOG = "끝표시기록.jsonl"
LEDGER = "작업장부.csv"
PLAN = "검증계획.csv"
VERSIONS = "versions.jsonl"


def _ledger_states(project):
    """작업장부.csv → {작업 ID: 진행 상태} · 없거나 못 읽으면 빈 사전."""
    import trust
    path = os.path.join(project, LEDGER)
    if not os.path.exists(path):
        return {}
    try:
        return {(r.get("작업 ID") or "").strip(): (r.get("진행 상태") or "").strip() for r in trust.read_rows(path)}
    except (OSError, UnicodeError) as e:  # 있는데 못 읽는 장부를 빈 사전으로 보면 「끝인데 기록 없음」 을 하나도 못 찾아 관문이 말없이 꺼진다
        raise OSError(f"{LEDGER} 이 있는데 읽지 못했습니다({type(e).__name__}). 읽을 수 있을 때까지 멈춥니다") from e


def _log_rows(project):
    path = os.path.join(project, LOG)
    if not os.path.exists(path):
        return None
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("end_gate:_log_rows", _err, project)
                    continue
                if isinstance(r, dict):
                    rows.append(r)
    except OSError as e:  # 있는데 못 읽는 기록을 「기록 없음(None)」 으로 보면 unrecorded · cell_gaps 가 빈 목록을 돌려 관문이 말없이 꺼진다
        raise OSError(f"{LOG} 이 있는데 읽지 못했습니다({e}). 읽을 수 있을 때까지 멈춥니다") from e
    return rows


def _append(project, rows):
    try:
        with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), **r}, ensure_ascii=False) + "\n")
    except OSError as e:  # 상태 기록을 못 쓰면 나중 대조가 「도구 밖에서 고쳤다」 로 잘못 잡으므로 숨기지 않고 멈춘다
        raise OSError(f"{LOG} 에 적지 못했습니다({e}). 쓸 수 있을 때까지(동기화 · 파일 잠김 확인) 멈춥니다") from e


def seed(project):
    """도구를 처음 부를 때: 기록 파일이 없으면 「시작」 한 줄로 만든다(이미 있으면 아무것도 안 함). 그때까지 장부에 있던 끝은 이어받지 않는다(도구가 적은 끝이 아니다)."""
    if _log_rows(project) is not None:
        return
    _append(project, [{"작업": "", "상태": "시작"}])


def record(project, tid, state):
    """progress.py task 가 장부에 상태를 적은 뒤 부른다 — 그 작업의 가장 나중 상태를 남긴다."""
    seed(project)
    _append(project, [{"작업": tid, "상태": state}])


def unrecorded(project):
    """장부에서 끝인데 도구가 마지막으로 남긴 상태가 끝이 아닌(또는 기록에 없는) 작업 ID 목록 · 기록 파일이 없으면 장부의 끝이 모두 어긋남."""
    rows = _log_rows(project) or []
    last = {}
    for r in rows:
        last[r.get("작업")] = r.get("상태")
    return [t for t, s in _ledger_states(project).items() if t and s == "끝" and last.get(t) != "끝"]


def plan_changes(path, new_rows):
    """검증 계획을 쓰기 전에 부른다: 파일의 지금 값과 달라질 칸 → {(요구 번호, 칸 이름): 새 값}. 그대로인 칸은 빼서 명령 창으로 고친 칸이 도구 기록에 섞이지 않게 한다."""
    import ledger_io
    try:
        old = ledger_io.read_rows(path) if os.path.exists(path) else []
    except (OSError, UnicodeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:plan_changes", _err)
        old = []  # shortcut: 옛 파일을 못 읽으면 지금 쓰는 칸 모두를 도구가 적은 것으로 남긴다, 고칠 때 = 글자 저장 방식이 깨진 표에서 거짓 값이 섞이는 일이 실측될 때
    before = {(r.get("요구 번호") or "").strip(): r for r in old}
    out = {}
    for row in new_rows:
        req = (row.get("요구 번호") or "").strip()
        for col, value in row.items():
            if not req or col is None or col == "요구 번호":
                continue
            value = (value or "").strip()
            if value != ((before.get(req) or {}).get(col) or "").strip():
                out[(req, col)] = value
    return out


def record_plan_cells(project, changed):
    """도구(progress.write_table · spec_pipeline)가 검증 계획에 쓴 칸을 도구가 적은 값으로 남긴다(plan_changes 의 결과)."""
    if not changed:
        return
    seed(project)
    _append(project, [{"요구": req, "칸": col, "값": value} for (req, col), value in changed.items()])


def _plan_cells(rows):
    return {((r.get("요구 번호") or "").strip(), col): (value or "").strip() for r in rows for col, value in r.items() if col not in (None, "요구 번호")}


def _head_rows(project, name):
    """git 의 마지막 저장(HEAD)에 있는 표의 줄 · git 이 아니거나 저장이 없거나 못 읽으면 None(그때는 도구 기록과만 견준다)."""
    import ledger_io
    try:
        r = subprocess.run(["git", "show", f"HEAD:./{name}"], cwd=project, capture_output=True, timeout=30)
        if r.returncode != 0:
            return None
        return ledger_io.rows_of_text(r.stdout.decode("utf-8"))
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:_head_rows", _err, project)
        return None  # 저장본을 읽지 못하면 이 대조를 하지 않는다 — 도구 기록과 견주는 쪽은 그대로 돈다


def _now_rows(project, name):
    import ledger_io
    path = os.path.join(project, name)
    if not os.path.exists(path):
        return []
    try:
        return ledger_io.read_rows(path)
    except (OSError, UnicodeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:_now_rows", _err, project)
        return []  # 못 읽는 표는 다른 길(ledger_io 의 쉬운 안내)이 알린다


def _gaps(cur, head, last, default, skip=()):
    """칸 값이 도구가 적은 것인지 가린다 → [(키, 지금 값, 되돌릴 값)]. 어긋남 = 마지막 저장(HEAD)과 다른데 도구의 마지막 기록과도 다른 칸.
    저장이 없으면(head 없음) 도구가 적은 적 있는 칸만 본다. 도구가 건드린 적 없는 칸의 기본값(처음 만든 값) · skip 의 값은 보지 않는다."""
    out = []
    for key, value in cur.items():
        if not key or value in skip or (value == default and key not in last):
            continue  # 처음 만든 값(도구가 한 번도 안 건드린 칸)은 볼 것이 없다 — 도구가 적은 적 있는 칸을 처음 값으로 되돌린 것은 아래에서 가린다
        if head is not None and head.get(key) == value:
            continue  # 마지막 저장 뒤로 바뀌지 않은 칸(가지를 옮기거나 합친 뒤의 값 포함)
        if key in last:
            if last[key] != value:
                out.append((key, value, last[key]))
        elif head is not None:
            out.append((key, value, head.get(key) or default))
    return out


def cell_gaps(project):
    """K19: 도구 밖에서 고친 것으로 보이는 진행 상태(끝은 unrecorded 가 맡음) · 검증 계획의 칸 → ([(작업, 지금 값, 되돌릴 값)], [((요구, 칸), 지금 값, 되돌릴 값)]). 기록 파일이 없으면 도구 기록이 빈 것으로 보고 마지막 저장과 견준다."""
    rows = _log_rows(project) or []
    state_last, plan_last = {}, {}
    for r in rows:
        if r.get("작업") is not None and r.get("상태") is not None:
            state_last[r["작업"]] = r["상태"]
        if r.get("요구") is not None and r.get("칸") is not None:
            plan_last[(r["요구"], r["칸"])] = r.get("값") or ""
    head_ledger, head_plan = _head_rows(project, LEDGER), _head_rows(project, PLAN)
    states = _gaps({(r.get("작업 ID") or "").strip(): (r.get("진행 상태") or "").strip() for r in _now_rows(project, LEDGER)},
                   None if head_ledger is None else {(r.get("작업 ID") or "").strip(): (r.get("진행 상태") or "").strip() for r in head_ledger}, state_last, "할 일", skip=("끝",))
    cells = _gaps(_plan_cells(_now_rows(project, PLAN)), None if head_plan is None else _plan_cells(head_plan), plan_last, "")
    return states, cells


KEY_COLS = {LEDGER: "작업 ID", PLAN: "요구 번호"}
BUNDLE_STATE = "변경묶음.json"  # change_bundle.STATE 와 같은 이름(열려 있는 동안 표는 초안이라 줄을 고칠 수 있다)


def _parse_table(text):
    """표 글 → (칸 이름 목록, 줄 목록) · 첫 「#」 판 줄은 뺀다."""
    import ledger_io
    return ledger_io.table_of_text(text)


def _head_table(project, name):
    """git 의 마지막 저장(HEAD)에 있는 표 → (칸 이름 목록, 줄 목록) · 저장이 없거나 못 읽으면 None."""
    try:
        r = subprocess.run(["git", "show", f"HEAD:./{name}"], cwd=project, capture_output=True, timeout=30)
        if r.returncode != 0:
            return None
        return _parse_table(r.stdout.decode("utf-8"))
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:_head_table", _err, project)
        return None  # 저장본을 읽지 못하면 이 대조는 도구 기록과만 견준다


def _now_table(project, name):
    """지금 표 → (칸 이름 목록, 줄 목록) · 파일이 없으면 ([], []) · 글자 저장 방식을 못 읽으면 None(그 안내는 ledger_io 가 한다)."""
    import ledger_io
    path = os.path.join(project, name)
    if not os.path.exists(path):
        return [], []
    try:
        _, fields, rows = ledger_io.read_table(path)
    except (OSError, UnicodeError) as _err:  # 읽지 못한 표는 None 으로 돌려 부르는 쪽이 이 대조를 건너뛴다(글자 저장 방식 안내는 ledger_io 가 따로 막는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:_now_table", _err, project)
        return None
    return list(fields or []), rows


def _keys(name, rows):
    col = KEY_COLS[name]
    return {(r.get(col) or "").strip() for r in rows} - {""}


def _expected(project, name, log_rows):
    """표가 있어야 하는 줄 키와 칸 이름 → (키 집합 | None, 칸 이름 목록 | None). 마지막 저장(HEAD)에서 시작해 도구 기록의 표 모습(줄 · 제거)을 차례로 겹친다. 둘 다 없으면 (None, None)."""
    head = _head_table(project, name)
    keys, fields = (_keys(name, head[1]), head[0]) if head else (None, None)
    for r in log_rows or []:
        if r.get("표") != name:
            continue
        keys = (keys or set()) | set(r.get("줄") or [])
        keys -= set(r.get("제거") or [])
        fields = r.get("머리") or fields
    return keys, fields


def record_table(project, name, reset=False):
    """도구가 작업 장부 · 검증 계획을 쓴 뒤 부른다: 그 표의 줄 목록과 칸 이름을 도구 기록에 남긴다. 도구는 줄을 지우지 않으므로 기록은 줄을 더하기만 하고(지워진 줄이 도구 기록으로 둔갑하지 않게),
    reset=True(변경 묶음의 승인 · 버림처럼 사용자가 지우는 일을 허락한 길)일 때만 지금 표에 없는 줄을 「제거」 로 적어 기대에서 뺀다."""
    if name not in KEY_COLS:
        return
    now = _now_table(project, name)
    if now is None:
        return
    fields, rows = now
    seed(project)
    keys, old_fields = _expected(project, name, _log_rows(project))
    cur = _keys(name, rows)
    entry = {"표": name, "줄": sorted(cur)}
    if reset:
        entry["제거"] = sorted((keys or set()) - cur)
        entry["머리"] = fields
    else:
        # 도구가 칸을 더하거나 순서를 정해 쓴 것은 새 머리 줄로 받지만, 있어야 할 칸이 빠진 채 쓴 것(도구 밖에서 머리 줄을 지운 표를 읽은 도구)은 있어야 할 칸을 그대로 남긴다
        entry["머리"] = fields if not old_fields or set(old_fields) <= set(fields) else list(old_fields) + [c for c in fields if c not in old_fields]
    _append(project, [entry])


def record_tables(project, reset=False):
    for name in KEY_COLS:
        record_table(project, name, reset)


def structure_gaps(project):
    """K21: 지워진 줄 · 바뀐 머리 줄 → {표 이름: {"지움": [키 ...], "머리": (있어야 할 칸, 지금 칸) | None}}. 승인 전(승인.json 없음) · 변경 묶음이 열려 있는 동안 · 도구 기록도 저장도 없는 표는 보지 않는다."""
    if not os.path.exists(os.path.join(project, "승인.json")) or os.path.exists(os.path.join(project, BUNDLE_STATE)):
        return {}
    try:  # 결함 13(2026-12-07): 작업 계획을 승인하기 전의 표는 초안이다(승인 전에 뺀 작업은 도구 밖에서 지운 줄이 아니다)
        with open(os.path.join(project, "승인.json"), encoding="utf-8-sig") as f:
            if "작업계획" not in (json.load(f) or {}):
                return {}
    except (OSError, ValueError, TypeError) as _err:  # 승인 기록을 못 읽으면 지금처럼 대조한다(안전한 쪽)
        import error_log
        error_log.note_broken("end_gate:structure_gaps", _err, project)
    log_rows = _log_rows(project)
    out = {}
    for name in KEY_COLS:
        keys, fields = _expected(project, name, log_rows)
        now = _now_table(project, name)
        if now is None or (keys is None and fields is None):
            continue
        cur_fields, rows = now
        lost = sorted((keys or set()) - _keys(name, rows))
        changed = (fields, cur_fields) if fields and cur_fields != fields else None
        if lost or changed:
            out[name] = {"지움": lost, "머리": changed}
    return out


PLAN_TOOLS = {"결과": "progress.py verify --method <확인 방법> --result 통과 --evidence <증거 파일> (넘어가기로 한 것은 progress.py skip)", "확인 주체": "spec_pipeline.py verify-plan-edit <요구 번호> --subject <AI 시험|사람 체험> --why <까닭>",
              "산출물": "progress.py verify-output"}


def _version_lines(path):
    """versions.jsonl 의 빈 줄 아닌 줄 목록 · 없으면 빈 목록."""
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            return [ln.strip() for ln in f.read().splitlines() if ln.strip()]
    except OSError as _err:  # 버전 기록이 아직 없거나 못 읽으면 빈 목록 — 대조할 줄이 없다는 뜻이고 저장 · 단계 옮김을 막지 않는다(version_gaps 는 도구 기록이 있을 때만 의미)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:_version_lines", _err)
        return []


def _line_key(line):
    return hashlib.sha1(line.strip().encode("utf-8")).hexdigest()[:16]


def record_version_line(project):
    """T3 REQ-H07-259: versions.py 가 버전 기록에 줄을 더한 뒤 부른다 — 도구가 방금 적은 줄(마지막 줄)의 지문을 도구 기록에 남긴다. 그 전에 있던 줄은 이어받지 않는다(마지막 저장에 든 줄은 version_gaps 가 저장본으로 받음)."""
    seed(project)
    keys = [_line_key(ln) for ln in _version_lines(os.path.join(project, VERSIONS))]
    _append(project, [{"버전줄": k} for k in keys[-1:]])


def _head_version_keys(project):
    """git 의 마지막 저장(HEAD)에 든 버전 기록 줄의 지문 · 저장이 없거나 못 읽으면 빈 집합(그때는 도구 기록과만 견준다)."""
    try:
        r = subprocess.run(["git", "show", f"HEAD:./{VERSIONS}"], cwd=project, capture_output=True, timeout=30)
        if r.returncode != 0:
            return set()
        return {_line_key(ln) for ln in r.stdout.decode("utf-8", "replace").splitlines() if ln.strip()}
    except (OSError, subprocess.SubprocessError) as _err:  # 함수 설명에 적은 대로 못 읽으면 빈 값을 돌려주고 부르는 쪽이 그 뜻으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:_head_version_keys", _err, project)
        return set()


def version_gaps(project):
    """T3: 버전 기록(versions.jsonl)이 도구 밖에서 고쳐진 것으로 보이는가 → (도구가 적지 않은 줄 목록, 사라진 줄 수). 기준 = 마지막 저장(HEAD)의 줄과 도구 기록(버전줄 지문)의 줄.
    도구 기록에 버전 줄 지문이 없어도 본다(그때는 마지막 저장의 줄만 도구 밖이 아닌 것으로 받는다)."""
    rows = _log_rows(project) or []
    expected = {r["버전줄"] for r in rows if "버전줄" in r} | _head_version_keys(project)
    now = _version_lines(os.path.join(project, VERSIONS))
    foreign = [ln for ln in now if _line_key(ln) not in expected]
    return foreign, len(expected - {_line_key(ln) for ln in now})


def code_changes(project, staged=False):
    """T3: 마지막 저장(HEAD) 뒤로 바뀐 코드 파일 이름(프로젝트 폴더 기준) 목록. staged=True 면 올려 둔(git add 한) 것만. git 이 아니거나 못 읽으면 빈 목록.
    프레임워크 폴더 · 점으로 시작하는 폴더 · SCAN_SKIP 폴더는 보지 않는다(protect_guard 가 코드를 가르는 기준과 같다)."""
    import protect_guard
    git = ["git", "-c", "core.quotepath=off"]
    try:
        top = subprocess.run(git + ["rev-parse", "--show-toplevel"], cwd=project, capture_output=True, timeout=30)
        if top.returncode != 0:
            return []
        top = top.stdout.decode("utf-8", "replace").strip()
        if staged:
            r = subprocess.run(git + ["diff", "--cached", "--name-only", "-z"], cwd=project, capture_output=True, timeout=30)
            names = r.stdout.decode("utf-8", "replace").split("\0") if r.returncode == 0 else []
        else:
            r = subprocess.run(git + ["status", "--porcelain", "-z", "-uall"], cwd=project, capture_output=True, timeout=30)
            names, skip_next = [], False
            for tok in (r.stdout.decode("utf-8", "replace").split("\0") if r.returncode == 0 else []):
                if skip_next:  # 이름을 바꾼 줄은 옛 이름이 한 칸 더 온다
                    skip_next = False
                elif len(tok) > 3:
                    names.append(tok[3:])
                    skip_next = tok[0] in "RC" or tok[1] in "RC"
    except (OSError, subprocess.SubprocessError) as _err:  # git 이 없거나 못 부르면 바뀐 코드를 알 수 없다 — 빈 목록 = 거절하지 않음(한계 = T3_한계조각.md: git 이 아닌 프로젝트는 이 대조가 보지 않는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("end_gate:code_changes", _err, project)
        return []
    framework = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    real_project = os.path.realpath(project)
    out = []
    for name in names:
        full = os.path.realpath(os.path.join(top, name))
        n = os.path.normcase(full)
        if not protect_guard._inside(n, os.path.normcase(real_project)) or protect_guard._inside(n, framework):
            continue
        parts = os.path.relpath(full, real_project).replace("\\", "/").split("/")
        if any(p.startswith(".") or p.lower() in protect_guard.SCAN_SKIP for p in parts[:-1]):
            continue
        if protect_guard._is_code(full, os.path.isfile(full), True, False):
            out.append("/".join(parts))
    return sorted(set(out))


def code_gap_problems(project, staged=False):
    """T3 REQ-H07-259: 개발 준비 관문(spec_pipeline.py ready)을 지나기 전인데 코드 파일이 바뀌었으면 → [(무슨 일, 까닭, AI 가 할 일)]. 명령 창으로 코드를 고치는 명령은 글자로 막지 않고 이 결과 대조가 저장 · 단계 옮김 때 거절한다.
    절차 파일(구상 · 명세 · 작업 장부)이 있는 프로젝트에서만 본다 — 코드도 절차 파일도 없는 새 프로젝트의 첫 코드는 기준이 남지 않아 대조하지 못한다."""
    import protect_guard
    framework = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if protect_guard._context(project, framework)["code_gate"] != "plan":
        return []
    changed = code_changes(project, staged)
    if not changed:
        return []
    names = " · ".join(changed[:5]) + (f" 외 {len(changed) - 5}곳" if len(changed) > 5 else "")
    return [(f"개발 준비를 지나기 전인데 코드 파일이 {'저장하려고 올려 둔 것에 들어 있습니다' if staged else '바뀌어 있습니다'}: {names}.",
             protect_guard.KIND_WHY["code"],
             "그 코드 파일의 변경을 되돌립니다(새로 만든 파일은 지우고, 고친 파일은 저장판으로 되돌리고, 올려 둔 것은 `git restore --staged <파일>` 로 내리고, 저장이 아직 하나도 없으면 `git rm -q --cached <파일>` 로 내립니다). 코드를 정말 쓰려는 것이면 먼저: " + protect_guard._code_todo(project)[1])]


def gap_problems(project):
    """cell_gaps → [(무슨 일, 까닭, AI 가 할 일)] — 저장 관문 · 단계 관문이 같이 쓴다."""
    states, cells = cell_gaps(project)
    out = []
    if states:
        names = " · ".join(f"{t}(지금 「{v}」 · 도구 기록 「{b}」)" for t, v, b in states[:5]) + (f" 외 {len(states) - 5}곳" if len(states) > 5 else "")
        out.append((f"작업 장부의 진행 상태가 프레임워크 도구가 적은 기록과 다릅니다: {names}.",
                    "진행 상태는 도구(progress.py task)가 선행 작업 · 시험 · 증거 관문을 거쳐 바꾸는 것인데, 명령 창 같은 도구 밖에서 고치면 관문을 거치지 않은 일이 진행된 것으로 기록에 남기 때문입니다.",
                    f"장부에서 그 작업 줄의 진행 상태를 도구 기록의 값으로 되돌립니다. 정말 옮겨야 하는 일이면 되돌린 뒤 python framework/core/progress.py task {states[0][0]} <진행 중 또는 끝> 으로 도구가 관문을 확인해 적게 합니다."))
    if cells:
        names = " · ".join(f"{q} 의 「{c}」 칸(지금 「{v[:30]}」)" for (q, c), v, b in cells[:5]) + (f" 외 {len(cells) - 5}곳" if len(cells) > 5 else "")
        col = cells[0][0][1]
        tool = PLAN_TOOLS.get(col, "그 칸을 쓰는 프레임워크 도구(검증 계획을 만들고 고치는 spec_pipeline.py · progress.py)")
        out.append((f"검증 계획의 칸이 프레임워크 도구가 적은 기록과 다릅니다: {names}.",
                    "검증 계획의 결과 · 확인 방법 · 확인 주체 같은 칸은 도구가 실제로 돌린 증거 · 사용자 말씀을 확인한 뒤에만 적는 것인데, 명령 창 같은 도구 밖에서 적으면 확인하지 않은 일이 확인된 것으로 기록에 남기 때문입니다.",
                    f"검증 계획에서 그 요구 줄의 그 칸을 도구 기록의 값(없었으면 빈 칸)으로 되돌립니다. 정말 바꿔야 하는 일이면 되돌린 뒤 {col} 칸을 쓰는 도구({tool})로 도구가 확인해 적게 합니다."))
    for name, found in structure_gaps(project).items():
        if found["지움"]:
            names = " · ".join(found["지움"][:8]) + (f" 외 {len(found['지움']) - 8}곳" if len(found["지움"]) > 8 else "")
            what = "작업" if name == LEDGER else "요구"
            out.append((f"{name} 에서 지워진 줄이 있습니다 — 지워진 줄({what}): {names}.",
                        "표의 줄은 도구가 더하는 것이고 도구는 줄을 지우지 않는데, 명령 창 같은 도구 밖에서 줄을 지우거나 표를 비우면 그 일에 걸린 확인 · 증거 기록이 함께 사라지기 때문입니다.",
                        f"마지막 저장판의 글을 읽어(`git show HEAD:{name}`) 지워진 줄을 표의 원래 자리에 그대로 다시 적습니다. 저장판에도 없는 줄(도구가 방금 만든 줄)은 만든 도구로 다시 만듭니다"
                        f"({'spec_pipeline.py checklist' if name == LEDGER else 'spec_pipeline.py verify-plan'}). 사용자가 일부러 지우기로 한 일이면 변경 묶음(change_bundle.py open)으로 고칩니다."))
        if found["머리"]:
            want, now = found["머리"]
            out.append((f"{name} 의 머리 줄(칸 이름)이 바뀌었습니다 — 있어야 할 칸: {' · '.join(want)} / 지금 칸: {' · '.join(now) or '(비어 있음)'}.",
                        "칸 이름은 도구가 표를 읽고 쓰는 약속이라, 도구 밖에서 바꾸면 도구가 칸을 못 찾아 확인 기록이 엉뚱한 곳에 적히기 때문입니다.",
                        f"표의 첫 줄(머리 줄)을 있어야 할 칸 이름으로 되돌립니다(`git show HEAD:{name}` 로 저장판의 머리 줄을 볼 수 있습니다). 칸을 더해야 하는 일이면 그 칸을 만드는 도구로 더합니다."))
    foreign, lost = version_gaps(project)
    if foreign or lost:
        what = (f"도구가 적지 않은 줄 {len(foreign)}개(첫 줄: {foreign[0][:50]})" if foreign else "") + (" · " if foreign and lost else "") + (f"도구가 적은 줄 {lost}개가 사라짐" if lost else "")
        out.append((f"버전 기록(versions.jsonl)이 프레임워크 도구가 적은 기록과 다릅니다: {what}.",
                    "버전 기록은 저장 · 올림 · 되돌림을 도구(versions.py)가 남기는 것인데, 명령 창 같은 도구 밖에서 줄을 더하거나 지우면 하지 않은 일(올리기 · 저장)을 한 것으로 기록에 남기 때문입니다.",
                    "도구가 적지 않은 줄은 지웁니다. 사라진 줄은 저장판(`git show HEAD:versions.jsonl`)이 있으면 거기서 되살리고, 없으면 사용자께 알립니다. 정말 남겨야 하는 기록이면 versions.py(save · deployed 등)로 도구가 적게 합니다."))
    return out


def stage_problems(project):
    """단계를 넘기기 전에 풀어야 할 것 → 쉬운 말 글 목록(없으면 빈 목록)."""
    lost = unrecorded(project)
    out = [text(lost)] if lost else []
    return out + [f"{what} {why} 풀려면: {todo}" for what, why, todo in gap_problems(project) + code_gap_problems(project)]


def text(lost):
    names = " · ".join(lost)
    return (f"작업 장부에 끝으로 적혀 있는 작업({names})이 프레임워크 도구가 적은 기록과 다릅니다. 끝 표시는 도구만 적는데, 명령 창 같은 도구 밖에서 장부가 고쳐진 것으로 보입니다. "
            f"풀려면: 실제로 끝난 일이면 장부를 그 작업의 이전 상태(할 일 · 진행 중)로 되돌린 뒤 python framework/core/progress.py task {lost[0]} 끝 으로 도구가 기록을 확인해 다시 적게 하고, "
            "끝나지 않은 일이면 이전 상태로만 되돌립니다. 그렇게 하기 전에는 이 단계를 넘기거나 저장하지 않습니다.")
