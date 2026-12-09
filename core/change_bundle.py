"""개발 중 내용 변경의 묶음 승인(G7f · 도구에 묶이지 않는다 · 시험 = adapters/claude-code/test_final_g7f.py).

문제(장면 1 실제 모델 확인): 개발 중에 기능을 더해 달라는 말씀을 받고 승인을 한 번 받은 뒤, AI 가 한 번 푸는 장치(unblock.json)로 승인한 문서 다섯을 고쳤다 — 허락 창 8번 · 승인 기록은 옛 판 · 개발 준비 관문이 닫힘.
새 순서(사람용 명세 1.16): ① open — 승인한 문서들의 지금 판을 따로 두고 초안 쓰기를 연다(연 동안 훅이 이 문서들의 편집을 허락 창 없이 지나보낸다 · 변경 요청으로 멈춘 동안에도)
② AI 가 문서를 고친다(사람용 명세 문장 · 요구 · 설계 · 작업 줄과 회차) ③ show — 바뀐 곳을 한 번에 내고, 개발 준비 관문이 걸 문제를 승인받기 전에 모두 알린다
④ 사용자가 한 번 승인하면 approve --record "<말씀>" — 보인 판 그대로일 때만 그 말씀 하나로 고친 문서들의 승인(spec_pipeline.py approve)을 함께 기록하고 개발 준비를 다시 연다. 멈춰 있었으면 다시 시작까지 한다.
받지 않으면 discard — 따로 둔 판으로 되돌린다.
보이지 않은 것은 승인에 들지 않는다: 보인 뒤에 파일이 바뀌었으면 받지 않는다 · 말씀은 보인 뒤의 가장 나중 말씀이어야 한다 · 사람용 명세의 확인·승인 범위 표 줄(승인 표시)은 AI 가 초안에 쓰지 못한다.
shortcut: show 가 낸 글을 AI 가 사용자께 실제로 전했는지는 보지 못한다(파일 판이 같은지만 봄), 고칠 때 = 앞 답 글과 바뀐 줄을 견주는 판정을 붙일 때.
python change_bundle.py open|show|discard --project <폴더> · python change_bundle.py approve --record "<사용자 말씀>" --project <폴더>
"""
import argparse
import contextlib
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = "변경묶음.json"
COPIES = "변경묶음_앞판"
LOG = "변경묶음기록.jsonl"
FILES = ("사람용명세.md", "기계용명세.json", "설계계획.md", "작업장부.csv", "검증계획.csv")  # 묶음을 연 동안 초안으로 고칠 수 있는 승인 문서 · 기록 표(승인.json · project.json 은 들지 않는다)
SIDE = ("원문단위.json", "대조기록.json", "2차대조기록.json")  # 묶음을 연 동안 도구가 다시 쓰는 파일(G8b) — AI 가 고치는 문서는 아니지만 받지 않으면(discard) 함께 되돌린다
PLAN_SIDE = ("작업배정.csv", "작업단위설명.csv", "구현차례.json", "요구압축.json")  # 가-8: 개발 준비 관문이 보는 계획 곁 파일 — 묶음을 연 동안 AI 가 고치고, 받지 않으면 함께 되돌린다
# shortcut: 계획 곁 파일은 보인 판(보임)의 해시에 넣지 않는다(승인 문서가 아님 · 보인 뒤에 고치면 승인 뒤 관문이 다시 알림), 고칠 때 = 장면에서 보인 뒤 곁 파일을 고쳐 한 번 더 여쭙는 일이 나올 때
BUDGET = "예산확인.json"  # show 가 다시 쓰는 예산 확인 기록(받지 않으면 되돌림)
SYNCED = "원문단위_맞춘판.json"  # 기계용 명세의 원문 번호를 마지막으로 맞춘 원문 단위(앞 판 사본 폴더 안)
MAX_LINES = 60  # show 가 파일마다 내는 바뀐 줄 수 상한(넘으면 줄 수만 알림)
CALL = "python <프레임워크 폴더>/core/change_bundle.py"
HOW = (f"개발 중에 승인한 내용을 바꿀 때의 순서: `{CALL} open --project .` 로 초안 쓰기를 열고 → 문서(사람용 명세 문장 · 요구 · 설계 · 작업 줄과 회차)를 고치고 → `{CALL} show --project .` 가 낸 바뀐 곳을 사용자께 쉬운 말로 한 번에 보이고 "
       f"→ 받은 말씀 그대로 `{CALL} approve --record \"<말씀>\" --project .` 를 부릅니다(승인 한 번으로 고친 문서들의 승인이 함께 기록됩니다 · 허락 창이 뜨지 않습니다).")


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError as _err:  # 파일을 못 읽으면 빈 지문이다 · 열 때 적어 둔 지문과 달라 바뀐 것으로 세므로(_changed) 못 읽는 파일이 바뀌지 않은 것으로 지나가지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_bundle:_sha", _err)
        return ""


def _jload(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError) as _err:  # 읽지 못하거나 꼴이 틀린 기록은 None(없음)으로 돌려준다 · 승인 기록이 그러면 eligible 이 거짓이 되어 변경 묶음을 열지 못하고, 묶음 상태 파일이 그러면 show 가 「열린 변경 묶음이 없습니다」 로 멈춘다(막는 쪽)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_bundle:_jload", _err)
        return None


def _jwrite(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")


def is_open(project):
    return os.path.exists(os.path.join(project, STATE))


def eligible(project):
    """묶음으로 고치는 프로젝트인가: 작업 계획까지 승인했고(개발에 들어섬) 단계 표시가 있으면 개발 단계다. 문서 단계 · 검증 뒤 단계는 지금까지의 길 그대로."""
    rec = _jload(os.path.join(project, "승인.json"))
    if not rec or "작업계획" not in rec:
        return False
    stage_path = os.path.join(project, "단계.json")
    if not os.path.exists(stage_path):
        return True  # 단계 표시가 아직 없는 프로젝트는 승인 기록만으로 개발 단계로 본다
    stage = _jload(stage_path)
    return stage is not None and stage.get("단계") == "개발"  # 있는데 깨진 단계 표시를 개발 단계로 풀지 않는다(막는 쪽)


def draft_file(project, path):
    """이 경로가 묶음으로 고치는 문서인가(프로젝트 폴더 바로 아래의 FILES · 계획 곁 파일 PLAN_SIDE)."""
    nc, real = os.path.normcase, os.path.realpath
    return os.path.dirname(nc(real(path))) == nc(real(project)) and os.path.basename(real(path)) in FILES + PLAN_SIDE


def _latest_word(project):
    import spoken_log
    return max((r["n"] for r in spoken_log.read(project)), default=0)


def _refuse(why, how):
    sys.stderr.write(f"하지 않았습니다: {why}\n할 일: {how}\n")
    return 1


def _lines(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            return f.read().replace("\r\n", "\n").split("\n")
    except OSError as _err:  # 파일을 못 읽으면 빈 줄 목록이다 · 사람용 명세 표 대조(_table_rows)에서 옛 판과 새 판이 달라 보여 거절되는 쪽이다(바뀐 것을 놓치지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_bundle:_lines", _err)
        return []


def _changed(project, state):
    return [n for n in FILES if _sha(os.path.join(project, n)) != (state.get("파일") or {}).get(n, "")]


def cmd_open(project):
    if is_open(project):
        print("변경 묶음이 이미 열려 있습니다. 문서를 고친 뒤 show 로 바뀐 곳을 내십시오.")
        return 0
    if not eligible(project):
        return _refuse("이 프로젝트는 지금 변경 묶음으로 고치는 단계가 아닙니다(작업 계획을 승인한 뒤의 개발 단계에서만 씁니다)",
                       "문서 단계에서는 그 단계의 승인 순서를 그대로 따르고, 검증 뒤 단계에서는 `stage.py small` 이나 변경 요청으로 갑니다")
    os.makedirs(os.path.join(project, COPIES), exist_ok=True)
    kept = {}
    for n in FILES:
        src = os.path.join(project, n)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(project, COPIES, n))
            kept[n] = _sha(src)
    side = []
    for n in SIDE + PLAN_SIDE + (BUDGET,):
        src = os.path.join(project, n)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(project, COPIES, n))
            side.append(n)
    import spec_review
    _jwrite(os.path.join(project, STATE), {"연 때": datetime.now().isoformat(timespec="seconds"), "말씀 번호": _latest_word(project), "파일": kept, "곁": side, "대조 판": spec_review.versions(project)})
    print("변경 묶음을 열었습니다. 지금부터 " + " · ".join(kept) + " 를 허락 창 없이 초안으로 고칠 수 있습니다(승인 기록과 코드는 그대로 잠겨 있습니다).")
    print("AI 가 할 일: 더하거나 바꾸는 기능을 사람용 명세 문장 · 요구 · 설계 · 작업 줄과 회차까지 모두 고친 뒤 show 를 부릅니다. 사람용 명세의 확인·승인 범위 표에는 줄을 쓰지 않습니다(승인 표시는 승인 도구가 적습니다). 받지 않으시면 discard 로 되돌립니다.")
    return 0


def _table_rows(project, lines):
    import idea_scope
    return [json.dumps(r, ensure_ascii=False, sort_keys=True) for r in (idea_scope.parse("\n".join(lines)) or [])]


def sync_compress_sentences(project):
    """묶음을 연 동안 요구압축.json 의 문장 칸을 지금 기계용 명세에서 코드로 옮겨 적는다(AI 가 손으로 옮기지 않는다 · 받지 않으면 discard 가 앞 판으로 되돌린다)."""
    path, spec = os.path.join(project, "요구압축.json"), _jload(os.path.join(project, "기계용명세.json"))
    data = _jload(path)
    if not is_open(project) or data is None or spec is None:
        return
    data["문장"] = {r.get("id"): r.get("문장") for r in spec.get("요구") or [] if isinstance(r, dict)}
    _jwrite(path, data)


def _gate_lines(project):
    """개발 준비 관문이 지금 초안에 걸 문제 전체(작업 장부 · 설계 결정 점검 · 구현 차례 · 요구 압축과 예산) — 승인받기 전에 한 번에 알린다.
    가-8(장면 1 일곱째 · Sonnet 실측): 작업 장부 쪽 줄만 보던 때에는 승인 뒤에야 나머지가 드러나 AI 가 한 번 더 여쭸다."""
    import spec_pipeline as sp
    import work_plan
    a = argparse.Namespace(project=project, check=True)
    buf, err = io.StringIO(), io.StringIO()
    try:
        if work_plan.flow_on(project):  # 예산 확인 기록은 작업 장부 판에 묶여 있어 초안을 고치면 낡는다 — 도구가 다시 확인한다(넘으면 관문이 알린다)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), contextlib.suppress(sp.Stop):
                sp.cmd_budget(a)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = sp.cmd_ready(a)
    except sp.Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return [f"{e.why} — {e.how}"]
    except Exception as _err:  # 미리 보기가 망가져도 보이기는 막지 않는다(승인 뒤 같은 검사가 다시 돈다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []
    if rc == 0:
        return []
    why = [ln.strip()[len("하지 않았습니다: "):] for ln in err.getvalue().splitlines() if ln.startswith("하지 않았습니다: ")]
    return why + [ln.strip() for ln in buf.getvalue().splitlines() if ln.strip().startswith("- ")]


def _targets(sp, changed):
    """바뀐 문서 → 다시 승인할 대상(기계용 명세 → 설계 계획 → 작업 계획 차례)."""
    return [t for t, names in (("기계용명세", ("사람용명세.md", "기계용명세.json")), ("설계계획", ("설계계획.md",)), (sp.PLAN_TARGET, ("작업장부.csv",))) if any(n in changed for n in names)]


def _approval_problems(project, changed):
    """승인 명령이 걸 검사를 미리 모두 돌린다(아무것도 기록하지 않음) → 문제 글 목록 — 승인받은 뒤에야 문제가 드러나 한 번 더 여쭙는 일을 막는다(장면 1 넷째 실측). 원문 단위 다시 나누기는 _sync_spec 이 먼저 한다."""
    import spec_pipeline as sp
    found = []
    for target in _targets(sp, changed):
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = sp.cmd_approve(argparse.Namespace(project=project, target=target, record="", budget="", bundle=True, dry=True))
        except sp.Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
            found.append(f"「{target}」: {e.why} — {e.how}")
            continue
        if rc != 0:
            lines = [ln.strip() for ln in buf.getvalue().splitlines() if ln.strip()]
            found.append(f"「{target}」 의 검사가 통과하지 않았습니다: " + " / ".join(lines[:12]))
    return found


def _unit_map(old_units, new_units):
    """글이 같은 줄을 차례대로 짝지은 {옛 번호: 새 번호} — 같은 글이 여러 번 나와도(칸 제목 · 「없음」) 줄의 차례로 짝짓는다."""
    sm = difflib.SequenceMatcher(None, [u.get("글") for u in old_units], [u.get("글") for u in new_units], autojunk=False)
    return {old_units[a + k]["id"]: new_units[b + k]["id"] for a, b, n in sm.get_matching_blocks() for k in range(n)}


# shortcut: 글이 같은 줄이 둘 이상이면 옛 번호와 새 번호를 하나로 확정하지 못하는데도 줄의 차례로 짝지어 요구 · 분류 · 의무를 옮긴다(기존 동작 · 칸 제목 · 「없음」 이 많아 짝짓지 않으면 옮길 것이 너무 많아짐), · 대신 차례로 짝지은 줄을 알리고 바뀐 곳으로 다시 대조한다(F24 REQ-H07-245) — 짝짓기가 틀렸는지는 못 보고 다른 AI 대조와 사용자가 봄, 고칠 때 = 잘못 짝지어진 일이 실제로 나올 때
def _ambiguous(old_units, new_units, mapping):
    """글이 같은 줄이 옛 판이나 새 판에 둘 이상인데 번호가 짝지어진 새 줄들 → (새 줄 번호 집합, 알림 줄 또는 빈 글). 글이 한 번만 나오는 줄은 짝짓기가 분명해 넣지 않는다."""
    def count(units):
        seen = {}
        for u in units:
            seen[u.get("글")] = seen.get(u.get("글"), 0) + 1
        return seen
    old_n, new_n = count(old_units), count(new_units)
    text_of = {u["id"]: u.get("글") for u in new_units}
    ids = {b for b in mapping.values() if old_n.get(text_of.get(b), 0) > 1 or new_n.get(text_of.get(b), 0) > 1}
    if not ids:
        return set(), ""
    shown = " / ".join(sorted({f"「{text_of[b]}」" for b in ids})[:5])
    return ids, (f"알림: 글이 같은 줄이 둘 이상이라 옛 번호와 새 번호를 하나로 확정하지 못한 줄 {len(ids)}개({shown})는 줄의 차례로 짝지었을 뿐입니다 — 이 줄은 바뀐 곳으로 다시 대조합니다. "
                 "짝짓기가 틀렸다면 그 줄을 가리키는 요구 · 분류 · 의무의 원문 번호를 기계용 명세에 직접 적어 고칩니다(AI 가 번호를 적습니다).")


def _sync_spec(project, changed):
    """G8b( 문장 4 · 5): 사람용 명세가 바뀌었으면 원문 단위를 다시 나누고, 기계용 명세의 원문 번호를 다시 맞추고(글이 같은 줄의 요구 · 분류 · 의무를 그대로 옮김),
    새 줄에서 나온 요구의 뜻 분류 · 의무와 새 제목 줄의 분류를 초안으로 적는다 → (알림 줄, 거절 (까닭, 할 일) 또는 None, 새 줄 번호 집합)."""
    import spec_pipeline as sp
    import spec_review
    notes, units_path, spec_path = [], os.path.join(project, SIDE[0]), os.path.join(project, "기계용명세.json")
    if "사람용명세.md" in changed:
        err = io.StringIO()
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = sp.cmd_split(argparse.Namespace(project=project))
        except sp.Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
            return notes, (f"원문 단위를 다시 나누지 못했습니다: {e.why}", e.how), set()
        if rc != 0:
            return notes, ("사람용명세.md 의 꼴이 맞지 않아 원문 단위를 다시 나누지 못했습니다: " + " / ".join(ln.strip() for ln in err.getvalue().splitlines() if ln.strip()),
                           "사람용명세.md 의 그 줄들을 고친 뒤 show 를 다시 부릅니다(기능 제목은 `### 기능: 이름 〔상태〕` 꼴)"), set()
    opened, new_doc = _jload(os.path.join(project, COPIES, SIDE[0])) or {}, _jload(units_path) or {}
    synced_path = os.path.join(project, COPIES, SYNCED)
    synced = _jload(synced_path) or opened
    try:
        with open(spec_path, encoding="utf-8-sig") as f:
            raw = f.read()
        spec = json.loads(raw)
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("change_bundle:_sync_spec", _err, project)
        return notes, None, set()  # 깨진 기계용 명세는 뒤의 검사가 알린다
    if not isinstance(spec, dict) or not new_doc.get("단위"):
        return notes, None, set()
    new_units = new_doc["단위"]
    fresh = [u for u in new_units if u["id"] not in set(_unit_map(opened.get("단위") or [], new_units).values())] if opened.get("단위") else []
    before = json.dumps(spec, ensure_ascii=False, sort_keys=True)
    ambiguous = set()
    if synced.get("판") and spec.get("원문판") == synced.get("판") and new_doc.get("판") != synced.get("판"):
        mapping = _unit_map(synced.get("단위") or [], new_units)
        ambiguous, ambiguous_note = _ambiguous(synced.get("단위") or [], new_units, mapping)  # F24 REQ-H07-245
        if ambiguous_note:
            notes.append(ambiguous_note)
        moved = sum(1 for a, b in mapping.items() if a != b)

        def gone(uid):  # 요구 · 의무가 가리키던 줄이 사라졌으면 표시를 남겨 검사가 알리게 한다(번호가 다른 줄과 겹치지 않게)
            return mapping.get(uid, f"지워진 줄({uid})")
        for r in spec.get("요구") or []:
            if isinstance(r, dict) and isinstance(r.get("원문"), list):
                r["원문"] = [gone(x) for x in r["원문"]]
        for d in spec.get("의무") or []:
            if isinstance(d, dict) and isinstance(d.get("원문"), str):
                d["원문"] = gone(d["원문"])
        for key in ("분류 안 함", spec_review.CLASS_KEY):  # 사라진 줄의 분류는 함께 지운다
            if isinstance(spec.get(key), list):
                spec[key] = [dict(r, 원문=mapping[r["원문"]]) if isinstance(r, dict) and r.get("원문") in mapping else r for r in spec[key]
                             if not (isinstance(r, dict) and isinstance(r.get("원문"), str) and r["원문"] not in mapping)]
        spec["원문판"] = new_doc.get("판")
        notes.append(f"원문 번호를 다시 맞췄습니다: 번호가 바뀐 줄 {moved}개의 요구 · 분류 · 의무를 새 번호로 옮겼습니다(기계용명세.json · 손으로 옮기지 않습니다).")
    in_req = {}
    for r in spec.get("요구") or []:
        for uid in (r.get("원문") or []) if isinstance(r, dict) else []:
            in_req.setdefault(uid, []).append(r)
    use_class = spec_review.CLASS_KEY in spec or spec_review.class_required(project)
    classed = {r.get("원문") for r in spec.get(spec_review.CLASS_KEY) or [] if isinstance(r, dict)}
    skipped = {c.get("원문") for c in spec.get("분류 안 함") or [] if isinstance(c, dict)}
    duties = spec.get("의무") if isinstance(spec.get("의무"), list) else None
    drafted, left = 0, []
    for u in fresh:
        uid = u["id"]
        if uid in in_req:
            if use_class and uid not in classed:
                spec.setdefault(spec_review.CLASS_KEY, []).append({"원문": uid, "분류": "구현 요구", "근거": f"변경 묶음에서 더한 요구 {' · '.join(str(r.get('id')) for r in in_req[uid])} 의 원문 줄(도구 초안)"})
                drafted += 1
            for r in in_req[uid]:
                if duties is not None and not any(d.get("원문") == uid and r.get("id") in (d.get("요구") or []) for d in duties if isinstance(d, dict)):
                    n = max([int(m.group(1)) for d in duties if isinstance(d, dict) for m in [re.fullmatch(r"O-(\d+)", str(d.get("id")))] if m] or [len(duties)]) + 1
                    duties.append({"id": f"O-{n}", "원문": uid, "글": str(r.get("문장") or ""), "요구": [r.get("id")]})
                    drafted += 1
        elif str(u.get("글") or "").lstrip().startswith("#"):
            if uid not in skipped:
                spec.setdefault("분류 안 함", []).append({"원문": uid, "까닭": "제목 줄(도구 초안)"})
                drafted += 1
            if use_class and uid not in classed:
                spec.setdefault(spec_review.CLASS_KEY, []).append({"원문": uid, "분류": "배경", "근거": "제목 줄이라 요구가 아님(도구 초안)"})
        elif uid not in skipped:
            left.append(u)
    if json.dumps(spec, ensure_ascii=False, sort_keys=True) != before:
        with open(spec_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(spec, ensure_ascii=False, indent=2 if "\n " in raw else None) + "\n")
    if drafted:
        notes.append(f"새 줄의 뜻 분류 · 의무 · 제목 줄 분류 {drafted}개를 초안으로 적었습니다(기계용명세.json · 「도구 초안」 표시 · 바뀐 곳의 다른 AI 대조가 함께 봅니다).")
    if left:
        notes.append("새 원문 줄 가운데 AI 가 적을 줄(요구에도 「분류 안 함」 에도 아직 없음): " + " / ".join(f"{u['id']} 「{u['글']}」" for u in left)
                     + " — 이 줄에서 나온 요구를 기계용 명세 「요구」 에 적거나(원문에 이 번호 · 뜻 분류와 의무는 show 가 초안을 적습니다), 요구가 아니면 「분류 안 함」 과 뜻 분류에 까닭을 적습니다.")
    if new_doc.get("판"):
        _jwrite(synced_path, new_doc)
    return notes, None, {u["id"] for u in fresh} | ambiguous


def _partial_cross(project, state, fresh_ids):
    """G8b( 문장 1 · 2 · 3): 열 때 믿을 수 있던 다른 AI 대조 위에, 새로 더하거나 고친 원문 줄 · 요구만 다시 대조한다 → (알림 줄, 거절 (까닭, 할 일) 또는 None).
    앞선 대조가 없거나 믿을 수 없으면 바뀐 곳만 대조하지 않는다(전체를 다시). 실패한 대조는 기록을 되돌려 다시 부를 수 있게 한다(한 번의 실패가 전체 대조로 번지지 않게)."""
    import spec_review
    spec, base = _jload(os.path.join(project, "기계용명세.json")), state.get("대조 판")
    if spec is None or not base or not spec_review.cross_required(project, spec):
        return [], None
    now = spec_review.versions(project)
    recs = {k: spec_review.read_record(project, k) or {} for k in spec_review.APPROVAL_KINDS}
    todo = [k for k, r in recs.items() if (r.get("명세판"), r.get("원문판")) != (now["명세판"], now["원문판"])]
    if now == base or not todo:
        return [], None
    for kind in todo:
        rec = recs[kind]
        if rec.get("상태") != spec_review.TRUSTED or spec_review.pending_ids(rec, kind) or (rec.get("명세판"), rec.get("원문판")) != (base.get("명세판"), base.get("원문판")):
            return [], (f"앞선 {kind} 다른 AI 대조가 없거나 「믿을 수 있음」 이 아니거나 묶음을 연 뒤의 판과 달라, 바뀐 곳만 대조해서는 승인할 수 없습니다",
                        "전체를 다시 대조합니다: `spec_pipeline.py cross-check 1차 --project .` · `spec_pipeline.py cross-check 2차 --project .` 를 부른 뒤 show 를 다시 부릅니다")
    old_spec = _jload(os.path.join(project, COPIES, "기계용명세.json")) or {}
    old_units, new_units = (_jload(os.path.join(project, COPIES, SIDE[0])) or {}).get("단위") or [], (_jload(os.path.join(project, SIDE[0])) or {}).get("단위") or []
    mapping = _unit_map(old_units, new_units)
    was = {mapping.get(k): i for k, i in zip(spec_review.item_keys("1차", old_units, old_spec), spec_review.items_for("1차", old_units, old_spec))}
    units = sorted({k for k, i in zip(spec_review.item_keys("1차", new_units, spec), spec_review.items_for("1차", new_units, spec)) if was.get(k) != i} | set(fresh_ids))
    was = dict(zip(spec_review.item_keys("2차", old_units, old_spec), spec_review.items_for("2차", old_units, old_spec)))
    reqs = sorted(k for k, i in zip(spec_review.item_keys("2차", new_units, spec), spec_review.items_for("2차", new_units, spec)) if was.get(k) != i)
    kept = {}
    for kind in todo:
        with open(os.path.join(project, spec_review.KINDS[kind][0]), encoding="utf-8") as f:
            kept[kind] = f.read()
    text_of = {u["id"]: str(u.get("글") or "") for u in new_units}
    again = [text_of[k] for k in units if len(text_of.get(k, "")) >= 6]  # shortcut: 짧은 글(「없음」 따위)은 다른 줄의 미해결까지 지울 수 있어 건너뛴다, 고칠 때 = 미해결에 원문 번호를 함께 남길 때
    again += [" / ".join(text_of[x] for x in (r.get("원문") or []) if x in text_of) for r in spec.get("요구") or [] if r.get("id") in reqs]
    spec_review.note_changed(project, base, units, reqs, again)  # 다시 대조하는 줄의 옛 미해결은 지운다(고친 뒤에도 고치기 전의 미해결이 쌓이지 않게 · 장면 1 여섯째 실측)
    notes = []
    for kind in todo:
        pend = spec_review.pending_ids(spec_review.read_record(project, kind), kind)
        if not pend:
            continue
        unresolved = len(recs[kind].get("미해결") or [])
        rec, rc = spec_review.run_cross(project, kind, True)
        if rc != 0:
            for k, text in kept.items():
                with open(os.path.join(project, spec_review.KINDS[k][0]), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            return notes, (f"바뀐 곳의 {kind} 다른 AI 대조가 「{rec.get('상태')}」 입니다" + (f"({rec['까닭']})" if rec.get("까닭") else "") + " — 믿을 수 없는 대조로는 바뀐 곳을 보이지 않습니다",
                           "show 를 다시 부르면 바뀐 곳을 다시 대조합니다(대조 기록은 묶음을 열 때의 것으로 되돌렸습니다). 거듭 실패하면 사용자께 그 사실을 알립니다")
        notes.append(f"{kind} 다른 AI 대조: 바뀐 곳 {len(pend)}개만 다시 대조해 「믿을 수 있음」 입니다(바뀌지 않은 곳은 앞선 대조를 그대로 씁니다).")
        new_open = (rec.get("미해결") or [])[unresolved:]
        if new_open:
            notes.append(f"{kind} 대조의 미해결 {len(new_open)}개 — 바뀐 곳과 함께 사용자께 쉬운 말로 보입니다: " + " / ".join(json.dumps(u, ensure_ascii=False) for u in new_open[:5]))
    state["대조 판"] = now
    _jwrite(os.path.join(project, STATE), state)
    return notes, None


def cmd_show(project):
    state = _jload(os.path.join(project, STATE))
    if state is None:
        return _refuse("열린 변경 묶음이 없습니다", HOW)
    changed = _changed(project, state)
    if not changed:
        return _refuse("문서에 바뀐 곳이 없습니다", "더하거나 바꾸는 내용을 문서에 고친 뒤 다시 부릅니다. 바꿀 것이 없으면 discard 로 묶음을 닫습니다")
    old_h, new_h = _lines(os.path.join(project, COPIES, "사람용명세.md")), _lines(os.path.join(project, "사람용명세.md"))
    if "사람용명세.md" in changed and _table_rows(project, old_h) != _table_rows(project, new_h):
        return _refuse("사람용 명세의 확인·승인 범위 표가 초안에서 바뀌었습니다 — 승인 표시는 승인 도구만 적습니다(사용자께 보이지 않은 문장에 승인 표시가 붙지 않게)",
                       "표에 더하거나 고친 줄을 앞 판 그대로 되돌린 뒤 show 를 다시 부릅니다")
    if {"사람용명세.md", "기계용명세.json"} & set(changed):
        import spec_pipeline as sp
        notes, stop, fresh_ids = _sync_spec(project, changed)
        for ln in notes:
            print(ln)
        if stop:
            return _refuse(*stop)
        checked = 1
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), contextlib.suppress(sp.Stop):
            checked = sp.cmd_check(argparse.Namespace(project=project))
        if checked == 0:  # 변환 검사가 맞은 뒤에만 다른 AI 를 부른다(틀린 초안에 대조를 쓰지 않는다 · 검사 글은 아래 미리 보기가 낸다)
            notes, stop = _partial_cross(project, state, fresh_ids)
            for ln in notes:
                print(ln)
            if stop:
                return _refuse(*stop)
        changed = _changed(project, state)  # 도구 초안으로 기계용 명세가 바뀌었을 수 있다
    found = _approval_problems(project, changed)
    if found:
        return _refuse("초안이 승인 때의 검사를 통과하지 못합니다(사용자께 여쭙기 전에 고칩니다 · 지금 고치면 승인을 한 번만 받습니다): " + " // ".join(found),
                       "위 문제를 모두 고친 뒤 show 를 다시 부릅니다(원문 단위 나누기 · 옛 줄의 원문 번호 맞추기 · 새 요구의 뜻 분류와 의무 초안 · 바뀐 곳의 다른 AI 대조는 show 가 합니다 — AI 는 새 요구와, 요구가 아닌 새 줄의 「분류 안 함」 · 뜻 분류만 적습니다). 사용자께는 고친 뒤의 판을 한 번만 보입니다")
    if "기계용명세.json" in changed:
        sync_compress_sentences(project)
    gate = _gate_lines(project)
    if gate:
        return _refuse("초안이 승인 뒤의 개발 준비 관문을 지나지 못합니다(승인받기 전에 고칩니다 · 지금 고치면 승인을 한 번만 받습니다): " + " / ".join(gate[:12]),
                       "이 문제를 모두 고친 뒤 show 를 다시 부릅니다(묶음을 연 동안 " + " · ".join(PLAN_SIDE) + " 도 고칠 수 있고, 예산 확인은 show 가 다시 합니다). "
                       "사용자께는 고친 뒤의 판을 한 번만 보입니다(`spec_pipeline.py ready --check` 로 전체를 볼 수 있습니다)")
    print("바뀐 곳(앞 판 → 지금 초안). 사용자께 이 내용을 쉬운 말로 한 번에 보이고 승인을 한 번 여쭙니다:")
    for n in changed:
        diff = [ln for ln in difflib.unified_diff(_lines(os.path.join(project, COPIES, n)), _lines(os.path.join(project, n)), lineterm="", n=0)
                if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
        print(f"\n[{n}] 바뀐 줄 {len(diff)}")
        for ln in diff[:MAX_LINES]:
            print(("더함: " if ln[0] == "+" else "뺌: ") + ln[1:])
        if len(diff) > MAX_LINES:
            print(f"(나머지 {len(diff) - MAX_LINES} 줄은 파일에서 봅니다)")
    state["보임"] = {"at": datetime.now().isoformat(timespec="seconds"), "말씀 번호": _latest_word(project), "파일": {n: _sha(os.path.join(project, n)) for n in FILES}, "바뀐 문서": changed}
    _jwrite(os.path.join(project, STATE), state)
    print(f"\nAI 가 할 일: 변경을 말씀하신 것이 방향이라 승인을 여쭙지 않습니다. `{CALL} approve --project .` 를 말씀 없이 불러 점검으로 닫고, 바꾼 내용을 답에서 쉬운 말로 알립니다(「제가 정한 것」). 보인 뒤에 문서를 또 고치면 show 부터 다시 합니다.")
    return 0


def _restore(project, state):
    for n in [*(state.get("파일") or {}), *(state.get("곁") or [])]:
        src = os.path.join(project, COPIES, n)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(project, n))


def _close(project):
    import end_gate  # K21: 변경 묶음을 닫는 일(승인 · 버림)은 사용자가 허락한 길이라 지금 표의 모습을 도구 기록으로 삼는다(그 사이 지운 줄은 「제거」 로 남음)
    end_gate.record_tables(project, reset=True)
    with contextlib.suppress(OSError):
        os.remove(os.path.join(project, STATE))
    shutil.rmtree(os.path.join(project, COPIES), ignore_errors=True)


def cmd_discard(project):
    state = _jload(os.path.join(project, STATE))
    if state is None:
        return _refuse("열린 변경 묶음이 없습니다", "되돌릴 것이 없습니다")
    _restore(project, state)
    _close(project)
    print("변경 묶음을 닫고 문서를 열기 전 판으로 되돌렸습니다. 승인 기록은 그대로입니다.")
    return 0


def cmd_approve(project, record):
    import spec_pipeline as sp
    import spoken_log
    state = _jload(os.path.join(project, STATE))
    if state is None:
        return _refuse("열린 변경 묶음이 없습니다", HOW)
    shown = state.get("보임")
    if not shown:
        return _refuse("바뀐 곳을 아직 보이지 않았습니다(show 를 부르지 않음)", f"`{CALL} show --project .` 로 바뀐 곳을 내어 사용자께 쉬운 말로 보인 뒤, 그다음에 받은 말씀으로 다시 부릅니다")
    now = {n: _sha(os.path.join(project, n)) for n in FILES}
    if now != shown.get("파일"):
        moved = [n for n in FILES if now[n] != (shown.get("파일") or {}).get(n)]
        return _refuse("보인 뒤에 문서가 또 바뀌었습니다(" + " · ".join(moved) + ") — 사용자께 보이지 않은 내용은 승인에 들어가지 않습니다",
                       "show 를 다시 불러 지금 판을 사용자께 보이고, 그 뒤에 받은 말씀으로 다시 부릅니다")
    changed = shown.get("바뀐 문서") or []
    by_self = not record.strip()
    if by_self:  # 2026-11-29 공개 재검증 관점 1-14 · 3-4: 변경을 말씀하신 것이 방향이다 — 사람용 명세가 바뀐 묶음도 점검 통과로 닫고 바뀐 곳을 답에서 알린다
        row = {"n": None}
    else:
        row, why = spoken_log.fresh_last(project, record, after_n=shown.get("말씀 번호") or 0)
        if row is None:
            return _refuse(why, "바뀐 곳을 보이며 「결정 요청:」 줄로 여쭙고, 말씀 훅이 알린 〔결정 N〕 을 --record 에 적습니다(AI 가 말씀을 지어 적지 않습니다)")
    targets = _targets(sp, changed)
    done = []
    for target in targets:
        try:
            with contextlib.redirect_stdout(io.StringIO()):  # 문서마다의 알림 글은 모아서 한 번에 낸다
                rc = sp.cmd_approve(argparse.Namespace(project=project, target=target, record=record, budget="", bundle=True))
        except sp.Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
            return _refuse(f"「{target}」 을 승인으로 기록하지 못했습니다: {e.why}" + (f" (앞서 기록한 것: {' · '.join(done)})" if done else ""),
                           e.how + f" 고친 뒤 show 부터 다시 합니다(이미 기록한 문서는 다시 묻지 않습니다).")
        if rc != 0:
            return _refuse(f"「{target}」 의 검사가 통과하지 않아 승인으로 기록하지 못했습니다", "`spec_pipeline.py check` 로 문제를 보고 고친 뒤 show 부터 다시 합니다")
        done.append(target)
    with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:  # 어느 문서를 고쳤는지가 변경 기록에 남는다(고친 문장 H07-593)
        f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "말씀": row["n"], "기록": record or sp.SELF_RECORD, "고친 문서": changed, "승인": done, "스스로": by_self}, ensure_ascii=False) + "\n")
    _close(project)
    who = "사용자 말씀 없이 점검을 통과시켜" if by_self else f"말씀 {row['n']} 하나로"
    print(f"{who} 고친 문서의 승인을 함께 기록했습니다: {' · '.join(done) if done else '(승인 판이 걸린 문서는 바뀌지 않음)'} — 고친 문서 {' · '.join(changed)}. 변경 묶음을 닫았습니다.")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            ready = sp.cmd_ready(argparse.Namespace(project=project, check=False))
    except sp.Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        ready, _ = 1, buf.write(f"{e.why} — {e.how}\n")
    if ready == 0:
        print("개발 준비 관문을 다시 지났습니다. 더한 작업은 작업 계획의 차례대로 개발합니다(작업 계획에 없는 일은 개발하지 않습니다).")
    else:
        print("알림: 문서 승인은 기록했지만 개발 준비 관문에 남은 것이 있습니다(승인한 내용이 아닌 곁 파일 · 표의 문제는 AI 가 고치고 「제가 정한 것」 으로 알립니다 · 승인한 문서를 다시 고쳐야 하면 `spec_pipeline.py carry` 나 새 묶음으로 갑니다):")
        print(buf.getvalue().strip())
    if os.path.exists(os.path.join(project, "pause.json")):  # 변경 요청으로 멈춰 있었으면 같은 말씀으로 다시 시작한다(명령을 한 번 덜 부르게)
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "change_request.py"), "resume", "--note", record or sp.SELF_RECORD], capture_output=True)
        print((r.stdout.decode("utf-8", errors="replace") + r.stderr.decode("utf-8", errors="replace")).strip())
    print("AI 가 할 일: 사용자께 무엇을 고쳤는지와 다음에 할 작업을 보고하고, 묻지 않고 작업 계획대로 개발을 이어 갑니다.")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="change_bundle.py")
    sub = p.add_subparsers(dest="cmd")
    for name in ("open", "show", "discard", "approve"):
        s = sub.add_parser(name)
        s.add_argument("--project", required=True)
        if name == "approve":
            s.add_argument("--record", default="")  # 비우면 말씀 없이 점검으로 닫는 길(2026-11-29: 사람용 명세가 바뀐 묶음도)
    a = p.parse_args(argv)
    if a.cmd is None or not os.path.isdir(a.project):
        sys.stderr.write(__doc__.strip().splitlines()[-1] + "\n")
        return 2
    if a.cmd == "approve":
        return cmd_approve(a.project, a.record)
    return {"open": cmd_open, "show": cmd_show, "discard": cmd_discard}[a.cmd](a.project)


if __name__ == "__main__":
    sys.exit(main())
