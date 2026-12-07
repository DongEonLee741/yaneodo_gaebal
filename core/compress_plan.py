"""4회차 F2b — 요구 압축 · 배정 규칙 · 기반 단계 · 예산 확인과 미룸(T4-B072 · B081 · B082 · 시험 = adapters/claude-code/test_round4_f2b.py).

spec_pipeline.py 의 checklist · ready 와 새 명령(compress · budget · defer)이 부르는 검사 모음. 표 · 기록을 읽기만 하고(미룸 한 줄을 더하는 add_deferral 만 쓴다) 파이썬 표준 라이브러리와 같은 폴더의
ledger_io · spoken_log · work_plan 만 쓴다(spec_pipeline 을 부르지 않는다 — 돌고 도는 import 를 피한다).

요구압축.json 꼴: {"문장": {요구 번호: 요구 문장}, "묶음": [{"이름", "요구": [번호...], "기준", "까닭", "배정 까닭", "먼저 할 요구"(같은 회차에서 나뉜 묶음만 · 순서가 상관없으면 「없음 — 까닭」)}], "모든 회차 적용": [{"요구": [번호...], "까닭"}]}
- compress init 이 「문장」 칸에 기계용 명세의 요구 문장을 코드로 옮겨 적는다(AI 가 손으로 옮기지 않는다). 압축 뒤에 지금 명세의 문장과 글자까지 같은지 코드가 대조한다(REQ-H07-162).
- 코드가 세는 것: 묶음에 들지 않은 요구 · 두 곳에 든 요구 · 열두 개를 넘은 묶음(REQ-H07-161 · 159). 세 수가 모두 0 이어야 한다.
- 「모든 회차 적용」 요구는 작업으로 세지 않는다(REQ-H07-111): 작업 배정에 올라 있으면 문제, 어느 작업에도 없어도 문제로 세지 않는다.
예산: 구현차례.json 의 들일 시간(세션 수 · 선택 칸 세션당 요구 수) × 세션당 요구 수가 이번에 할 수 있는 요구 수다. 미룬 요구는 미룸기록.jsonl 에 사용자 말씀과 함께 한 줄씩 남고 계획(작업장부)에도 그대로 남는다.
"""
import json
import os
import re
import sys
from datetime import datetime

import work_plan

COMPRESS_FILE = "요구압축.json"
BUDGET_FILE = "예산확인.json"
DEFER_FILE = "미룸기록.jsonl"
BUNDLE_MAX = 12  # 묶음 하나에 드는 요구의 상한(사람용 명세 「묶음 크기의 상한」)
ALL_ROUNDS = "모든 회차 적용"
KINDS = ("이번에 꼭", "나중", "이번엔 안 함")
DEFAULT_PER_SESSION = 20  # shortcut: 한 세션에 끝낼 수 있는 요구 수의 기본 짐작(4회차 위임 한 번이 요구 약 20 줄이었다) — 구현차례.json 의 들일 시간에 「세션당 요구 수」를 적으면 그 값을 쓴다, 고칠 때 = 실제 회차 보고의 요구 수가 쌓여 짐작과 크게 다를 때
# shortcut: 준비 · 설정 · 문서 · 기록 갱신만 하는 작업을 목적 글의 낱말로만 가린다(낱말을 빼고 남는 글이 없으면 그런 작업 · 「공지 저장 준비」처럼 다른 일이 섞인 글은 놓침), 고칠 때 = 놓침이 실제로 나올 때(다른 AI 대조 몫)
PREP_WORDS = ("README", "readme", "준비", "설정", "세팅", "문서화", "문서", "기록", "갱신", "정리", "작성", "환경", "구성", "초기화", "초기", "설치", "파일", "하기", "만들기", "및", "와", "과", "을", "를", "의", "용")
SUPPORT_WORDS = re.compile(r"공통|공용|생성기|기반|틀|프레임")  # 알림용(REQ-H07-154): 여러 기능이 함께 쓸 것 같은 낱말이 든 작업이 기반 단계 밖에 있으면 알린다


def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as _err:  # 읽지 못하거나 꼴이 깨진 파일은 None 이다 · 부르는 쪽(load · budget_problems 등)이 「읽지 못했습니다」 · 「기록이 없습니다」 로 알리거나 빈 집합으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("compress_plan:_read_json", _err)
        return None
    return data if isinstance(data, dict) else None


def load(project):
    """요구압축.json → (내용, 오류 글). 파일이 없으면 (None, 안내)."""
    path = os.path.join(project, COMPRESS_FILE)
    if not os.path.exists(path):
        return None, f"{COMPRESS_FILE} 이 없습니다(체크리스트보다 앞서 요구 압축의 결과가 있어야 합니다 · `spec_pipeline.py compress init` 으로 틀을 만든 뒤 묶음 · 까닭을 적습니다)"
    data = _read_json(path)
    if data is None:
        return None, f"{COMPRESS_FILE} 을 읽지 못했습니다(JSON 꼴이 깨졌거나 맨 바깥이 칸 묶음이 아닙니다)"
    return data, ""


def init_file(project, reqs):
    """요구압축.json 의 틀을 만든다(이미 있으면 덮지 않는다) → 오류 글 또는 ''. reqs = 기계용 명세의 요구 목록."""
    path = os.path.join(project, COMPRESS_FILE)
    if os.path.exists(path):
        return f"{COMPRESS_FILE} 이 이미 있어 덮지 않았습니다(묶음을 고치려면 그 파일을 고칩니다 · 요구 문장 칸은 고치지 않습니다)"
    doc = {"문장": {r.get("id"): r.get("문장") for r in reqs}, "묶음": [], ALL_ROUNDS: []}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ""


def _ids(value):
    if isinstance(value, str):
        return work_plan.ids_of(value)
    return [str(x).strip() for x in value if str(x).strip()] if isinstance(value, list) else []


def bundles(data):
    return [b for b in data.get("묶음") or [] if isinstance(b, dict)]


def all_round_ids(project):
    """「모든 회차 적용」 요구 번호 집합(파일이 없거나 깨졌으면 빈 집합)."""
    data = _read_json(os.path.join(project, COMPRESS_FILE))
    if not data:
        return set()
    return {i for e in data.get(ALL_ROUNDS) or [] if isinstance(e, dict) for i in _ids(e.get("요구"))}


CONFIRM_FILE = "모든회차확인.json"  # 「모든 회차 적용」 요구 목록을 사용자께 보여 받은 말씀의 기록(compress rules 만 쓴다 · AI 가 파일 도구 · 셸로 고치지 못함: core/protect_guard.py)


def confirm_all_rounds(project, record):
    """지금 「모든 회차 적용」 요구 목록을 사용자 말씀(record)과 함께 확인 기록으로 남긴다 → 오류 글('' 이면 남김). 말씀은 말씀기록의 말씀과 통째로 같아야 한다."""
    ids = sorted(all_round_ids(project))
    if not ids:
        return f"「{ALL_ROUNDS}」 에 든 요구가 없어 확인받을 목록이 없습니다"
    if not (record or "").strip():  # 열쇠 바꾸기(2026-11-25 · 방향분석 8-2): 말씀 없이 부르면 AI 가 정한 목록으로 남기고, 답에서 목록을 사용자께 알린다
        with open(os.path.join(project, CONFIRM_FILE), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"요구": ids, "말씀": "", "스스로": True, "at": datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False, indent=2)
            f.write("\n")
        return ""
    if not os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        return "사용자 말씀(--record)을 대조할 말씀기록이 없습니다(말씀을 적어 부르면 말씀기록과 대조합니다 · AI 가 지어 적지 않습니다)"
    import spoken_log
    try:  # 목록을 사용자께 보이려면 목록 파일이 먼저 있어야 한다 — 그 파일을 마지막으로 고친 뒤에 하신 말씀만 받는다(회차 끝 리뷰 2 중-2)
        listed = datetime.fromtimestamp(os.path.getmtime(os.path.join(project, COMPRESS_FILE))).isoformat(timespec="seconds")
    except OSError as _err:  # 시각을 못 읽으면 모름(None)으로 두고 부르는 쪽이 그 조건을 걸지 않거나 더 엄격하게 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("compress_plan:confirm_all_rounds", _err, project)
        listed = None
    last, why = spoken_log.fresh_last(project, record, after_at=listed)
    if last is None:
        return f"{why}(이 요구들을 모든 회차 규칙으로 둘지는 목록을 쉬운 말로 보인 뒤 사용자가 하신 마지막 말씀으로 정합니다)"
    heard = [last]
    import word_match  # G12e REQ-H07-161: 마지막 말씀 하나가 이 목록을 모든 회차 규칙으로 둔다고 확인한 말씀인지 작은 AI 가 가른다
    try:
        result = word_match.verify(project, [word_match.Claim("confirm_list", last["n"], f"「{ALL_ROUNDS}」 요구 목록 {' · '.join(ids[:12])}")])[0]
    except Exception as _err:  # 판정이 망가져도 지금의 말씀 대조 결과를 따른다(막다른 길이 없게)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        result = None
    if result is not None and result.status == "no":
        return result.message + " — " + word_match.HOW["confirm_list"]
    if result is not None and result.status == "unknown":
        held = word_match.ask_once(project, "confirm_list:" + ",".join(ids[:12]), [result])
        if held:
            return held
    with open(os.path.join(project, CONFIRM_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"요구": ids, "말씀": record.strip(), "말씀 번호": heard[-1]["n"], "at": datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ""


def confirm_problems(project, ids):
    """「모든 회차 적용」 요구 목록(ids)이 상한 안이고 사용자께 확인받은 목록과 같은지 본 문제 글 목록(회차 끝 리뷰 1 중-7).
    shortcut: 확인 말씀이 그 목록을 가리키는지는 못 본다(말씀기록에 있는 사용자의 실제 말씀인지까지만 봄 · 짧은 말씀 하나로 지나갈 수 있음), 고칠 때 = 그런 확인이 실제로 나올 때."""
    ids = sorted(set(ids))
    if not ids:
        return []
    out = []
    if len(ids) > BUNDLE_MAX:
        out.append(f"「{ALL_ROUNDS}」 에 든 요구가 {len(ids)}개로 열두 개를 넘었습니다(묶음 하나와 같은 상한이 걸립니다 · 모든 회차에서 지킬 행동 규율만 두고 나머지는 묶음에 넣습니다)")
    try:
        with open(os.path.join(project, CONFIRM_FILE), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 없는 것으로 보고 더 엄격한 쪽(다시 확인 · 다시 알림)으로 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("compress_plan:confirm_problems", _err, project)
        rec = None
    cmd = "`spec_pipeline.py compress rules`"  # 열쇠 바꾸기(2026-11-25): 말씀 없이 불러 AI 가 남기고 답에서 목록을 알린다
    if not isinstance(rec, dict):
        out.append(f"「{ALL_ROUNDS}」 요구 {len(ids)}개({' · '.join(ids[:12])})를 확인해 남긴 기록이 없습니다(이 요구들은 체크리스트 · 회차 검사에서 빠집니다 · 목록을 다시 확인한 뒤 {cmd} 로 남기고, 답에서 목록을 쉬운 말로 사용자께 알립니다 · 승인을 여쭙지 않습니다)")
    elif rec.get("요구") != ids:
        out.append(f"「{ALL_ROUNDS}」 요구 목록이 확인 기록을 남긴 뒤에 바뀌었습니다({cmd} 로 다시 남기고 바뀐 목록을 답에서 알립니다)")
    elif not rec.get("스스로"):
        import spoken_log
        if not spoken_log.find_labeled_whole(project, str(rec.get("말씀") or "")):
            out.append(f"「{ALL_ROUNDS}」 확인 기록의 말씀이 말씀기록에 통째로 없습니다(다시 확인받습니다)")
    return out


def counts(data, req_ids):
    """코드가 세는 셋(REQ-H07-161): (묶음에 들지 않은 요구, 두 곳에 든 요구, 열두 개를 넘은 묶음 이름, 모르는 번호)."""
    seen = {}
    over = []
    for i, b in enumerate(bundles(data), 1):
        mine = _ids(b.get("요구"))
        if len(mine) > BUNDLE_MAX:
            over.append(f"{b.get('이름') or f'{i}번'}({len(mine)}개)")
        for rid in dict.fromkeys(mine):
            seen[rid] = seen.get(rid, 0) + 1
    for e in data.get(ALL_ROUNDS) or []:
        for rid in dict.fromkeys(_ids(e.get("요구")) if isinstance(e, dict) else []):
            seen[rid] = seen.get(rid, 0) + 1
    unknown = sorted(set(seen) - set(req_ids))
    missing = [r for r in req_ids if r not in seen]
    double = [r for r in req_ids if seen.get(r, 0) > 1]
    return missing, double, over, unknown


def problems(project, reqs):
    """압축 결과 전체 검사(체크리스트가 만들기 전에 부름) → 문제 글 목록. reqs = 기계용 명세의 요구 목록."""
    data, err = load(project)
    if data is None:
        return [err]
    ids = [r.get("id") for r in reqs]
    out = []
    missing, double, over, unknown = counts(data, ids)
    if missing:
        out.append(f"묶음에 들지 않은 요구 {len(missing)}개: {' · '.join(missing)} (모든 요구는 어느 묶음에 들거나 「{ALL_ROUNDS}」에 듭니다)")
    if double:
        out.append(f"두 곳에 든 요구 {len(double)}개: {' · '.join(double)} (한 요구는 한 묶음에만 듭니다 · 여러 회차에 걸치면 회차는 작업 배정에서 요구마다 붙입니다)")
    if over:
        out.append(f"열두 개를 넘은 묶음 {len(over)}개: {' · '.join(over)} (묶음 하나에 드는 요구는 {BUNDLE_MAX}개까지입니다 · 나누어 묶습니다)")
    if unknown:
        out.append(f"기계용 명세에 없는 요구 번호: {' · '.join(unknown)}")
    for i, b in enumerate(bundles(data), 1):
        name = str(b.get("이름") or "").strip() or f"{i}번 묶음"
        if not _ids(b.get("요구")):
            out.append(f"묶음 「{name}」 에 든 요구 번호가 없습니다")
        for cell in ("이름", "기준", "까닭", "배정 까닭"):
            if not str(b.get(cell) or "").strip():
                out.append(f"묶음 「{name}」 의 「{cell}」 이 비었습니다" + {"기준": "(어떤 묶는 기준으로 모았는지)", "까닭": "(왜 이 요구들을 묶었는지)",
                                                                      "배정 까닭": "(회차 · 작업 단위 · 강제 정도를 그렇게 붙인 까닭)"}.get(cell, ""))
    for e in data.get(ALL_ROUNDS) or []:
        if not isinstance(e, dict) or not _ids(e.get("요구")) or not str(e.get("까닭") or "").strip():
            out.append(f"「{ALL_ROUNDS}」 항목에는 요구 번호와 까닭이 있어야 합니다")
    out += confirm_problems(project, all_round_ids(project))  # 중-7: 「모든 회차 적용」 은 상한과 사용자 확인이 있어야 한다
    before = data.get("문장") if isinstance(data.get("문장"), dict) else {}
    changed = [r.get("id") for r in reqs if before.get(r.get("id")) != r.get("문장")]
    if changed or set(before) - set(ids):
        out.append(f"요구 문장이 압축 전과 글자까지 같지 않습니다: {' · '.join(changed + sorted(set(before) - set(ids)))} (요구 문장은 바꾸지 않습니다 · 문장을 바꿀 일이면 명세를 다시 승인받고 요구압축.json 을 새로 만듭니다)")
    # 변경 묶음을 연 동안은 승인 사본과 견주지 않는다: 묶음에서 문장을 바꾸면 지금 명세와 승인 사본이 함께 맞을 수 없다(2026-12-07 손글씨 풀이 막다른 길) · show 가 문장 칸을 코드로 옮겨 적고 approve 가 새 승인 사본을 남긴다
    kept = None if os.path.exists(os.path.join(project, "변경묶음.json")) else approved_sentences(project)  # REQ-H07-162: 요구압축.json 의 문장 칸과 지금 기계용 명세를 둘 다 손으로 맞춰 고쳐도, 사용자가 승인한 판의 사본과는 어긋난다
    if kept is not None:
        moved = [rid for rid, text in before.items() if rid in kept and kept[rid] != text]
        if moved:
            out.append(f"요구압축.json 의 문장 칸이 사용자가 승인한 기계용 명세와 글자까지 같지 않습니다: {' · '.join(moved)} (문장 칸을 손으로 고치지 않습니다 · 문장을 바꿀 일이면 명세를 다시 승인받고 요구압축.json 을 지운 뒤 `compress init` 으로 새로 만듭니다)")
    return out


# shortcut: 승인한 판의 사본이 있을 때만 견줌(승인 전의 명세는 견줄 사본이 없어 지금 명세와의 대조뿐 · 승인 기록 자체를 손으로 고치는 일은 core/protect_guard.py 가 막음), 고칠 때 = 사본 없이 승인된 명세가 실제로 나올 때
def approved_sentences(project):
    """사용자가 승인한 기계용 명세 사본의 {요구 번호: 문장}(승인이나 사본이 없으면 None)."""
    rec = _read_json(os.path.join(project, "승인.json")) or {}
    ver = (rec.get("기계용명세") or {}).get("판")
    if not ver:
        return None
    # 사본 경로는 spec_pipeline.kept_copy_path 한 곳에서만 계산한다(서로 불러오므로 함수 안에서 부름 · 도구로 돌고 있으면 이미 올라온 그 모듈을 쓴다 — 출력을 돌려 잡는 중에 다시 불러오면 모듈 머리의 글자 설정이 깨진다)
    mod = sys.modules.get("spec_pipeline") or next((m for m in (sys.modules.get("__main__"),) if hasattr(m, "kept_copy_path")), None)
    if mod is None:
        try:
            import spec_pipeline as mod
        except (ImportError, AttributeError) as _err:  # spec_pipeline 을 못 부르면 승인한 판의 사본 경로를 알 수 없어 None 이다 · 승인 전과 같이 견줄 사본이 없는 것으로 다룬다(위 shortcut)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("compress_plan:approved_sentences", _err, project)
            return None
    path = mod.kept_copy_path(project, "기계용명세", ver)
    data = _read_json(path) if path and os.path.exists(path) else None
    if not data:
        return None
    return {r.get("id"): r.get("문장") for r in data.get("요구") or [] if isinstance(r, dict)}


def _core(purpose):
    text = purpose or ""
    for w in PREP_WORDS:
        text = text.replace(w, "")
    return re.sub(r"[\s·,./()\-_]+", "", text)


def task_lines(tasks, req_ids, exempt):
    """배정 규칙의 문제 글 목록(checklist 가 부름): 모든 회차 적용 요구가 작업에 올라 있음 · 준비 · 문서만 하는 작업(REQ-H07-136) · 기반 단계 작업의 받치는 요구(REQ-H07-155)."""
    out = []
    for t in tasks:
        tid = t.get("작업 ID")
        held = [r for r in work_plan.ids_of(t.get("요구")) if r in exempt]
        if held:
            out.append(f"「{ALL_ROUNDS}」 요구 {' · '.join(held)} 가 작업 {tid} 에 올라 있습니다(그런 요구는 작업으로 세지 않고 모든 작업 단위에 걸리는 규칙으로 둡니다)")
        if (t.get("목적") or "").strip() and _core(t.get("목적")) == "":
            out.append(f"작업 {tid} 「{t.get('목적')}」 은(는) 준비 · 설정 · 문서 · 기록 갱신만 하는 작업으로 보입니다(그런 일은 따로 작업을 만들지 않고 그것이 필요한 작업에 합칩니다)")
    for t in tasks:  # REQ-H07-136: 작업 이름의 낱말이 아니라 장부의 영향 범위(무엇을 고치는가)로 본다 — 문서 · 설정 파일만 고치는 작업은 따로 두지 않는다
        if only_docs_or_config(t.get("영향 범위")):
            out.append(f"작업 {t.get('작업 ID')} 는 영향 범위({_scope_text(t)})가 문서 · 설정 파일뿐이라 준비 · 설정 · 문서 · 기록 갱신만 하는 작업으로 보입니다(그 일은 그것이 필요한 작업의 영향 범위에 합치고 이 작업은 없앱니다)")
    base = [t for t in tasks if (t.get("단계") or "").strip() == "기반"]
    for t in base:
        mine = [r for r in work_plan.ids_of(t.get("요구")) if r in req_ids]
        if not mine:
            out.append(f"기반 단계 작업 {t.get('작업 ID')} 에 받치는 요구 번호가 없습니다(기반이 받치는 요구와 잇습니다)")
        elif not any((o.get("단계") or "").strip() not in ("기반", "준비") and set(mine) & set(work_plan.ids_of(o.get("요구"))) for o in tasks if o is not t):
            out.append(f"기반 단계 작업 {t.get('작업 ID')} 가 받치는 요구({' · '.join(mine)})를 맡는 기능 작업이 없습니다(기반은 요구를 채우는 작업을 받쳐야 합니다 · 그 요구를 기능 단계 작업에도 잇습니다)")
    return out


DOC_EXT = (".md", ".txt", ".rst", ".docx", ".hwpx", ".toml", ".ini", ".cfg", ".yml", ".yaml", ".env")
DOC_NAMES = ("readme", "docs", "memory", "핸드오프", "문서", "license", "changelog")


def _scope_text(task):
    return " · ".join(sorted(work_plan.scope_tokens(work_plan.without_test_folder(task.get("영향 범위")))))[:60]


# shortcut: 영향 범위 칸이 적힌 경로(조각)가 모두 문서 · 설정 파일 이름꼴일 때만 가림(영향 범위를 「미정」 으로 둔 작업 · 코드와 문서를 함께 적은 작업은 지나감), 고칠 때 = 놓친 문서 작업이 실제로 나올 때
def only_docs_or_config(scope):
    """영향 범위 칸의 경로가 모두 문서 · 설정 파일이거나 그런 폴더 안이면 True(시험 폴더 항목은 뺌 · 범위가 비었거나 미정이면 False)."""
    tokens = work_plan.scope_tokens(work_plan.without_test_folder(scope))
    return bool(tokens) and all(t.endswith(DOC_EXT) or t.split("/")[0] in DOC_NAMES or t.rsplit("/", 1)[-1].split(".")[0] in DOC_NAMES for t in tokens)


# shortcut: 같은 경로 조각이 기능 단계 작업 둘 이상의 영향 범위에 있고 기반 · 준비 단계 작업의 영향 범위에는 없으면 「함께 쓰는 곳」 으로 알림(경로가 달라도 같은 기술을 쓰는 작업은 못 가림 · 알림만 하고 거절하지 않음), 고칠 때 = 놓친 공통 기반이 실제로 나올 때
def shared_without_base(tasks):
    """REQ-H07-154: 기능 단계 작업 둘 이상이 함께 고치는데 기반 단계 작업이 맡지 않은 곳 → [(경로 조각, 작업 ID 목록)]."""
    base_tokens = set()
    for t in tasks:
        if (t.get("단계") or "").strip() in ("기반", "준비"):
            base_tokens |= work_plan.scope_tokens(work_plan.without_test_folder(t.get("영향 범위")))
    seen = {}
    for t in tasks:
        if (t.get("단계") or "").strip() != "기능":
            continue
        for tok in work_plan.scope_tokens(work_plan.without_test_folder(t.get("영향 범위"))):
            seen.setdefault(tok, []).append(t.get("작업 ID"))
    return [(tok, ids) for tok, ids in seen.items() if len(ids) >= 2 and not any(tok == b or tok.startswith(b + "/") or b.startswith(tok + "/") for b in base_tokens)]


def support_notice(tasks):
    """알림만(REQ-H07-154): 공통 · 생성기 같은 낱말이 든 작업이 기반 단계 밖에 있는 작업 ID 목록."""
    return [t.get("작업 ID") for t in tasks if (t.get("단계") or "").strip() not in ("기반", "준비") and SUPPORT_WORDS.search(t.get("목적") or "")]


# ---- 예산 확인과 미룸 ---------------------------------------------------------------------------------------------------------------------------------------------------

def capacity(project):
    """(세션 수, 세션당 요구 수, 이번에 할 수 있는 요구 수, 세션당 수를 기본 짐작으로 썼는가). 구현차례.json 이 없거나 세션 수를 못 읽으면 (None, ..)."""
    data = _read_json(os.path.join(project, work_plan.ROUND_FILE)) or {}
    time = data.get("들일 시간")
    sessions = time.get("세션 수") if isinstance(time, dict) else time
    per = time.get("세션당 요구 수") if isinstance(time, dict) else None
    if not (isinstance(sessions, int) and not isinstance(sessions, bool) and sessions >= 1):
        return None, DEFAULT_PER_SESSION, None, True
    used_default = not (isinstance(per, int) and not isinstance(per, bool) and per >= 1)
    per = DEFAULT_PER_SESSION if used_default else per
    return sessions, per, sessions * per, used_default


def deferral_lines(project):
    """미룸기록.jsonl 의 줄(깨진 줄은 건너뜀)."""
    path = os.path.join(project, DEFER_FILE)
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다(위 설명)
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("compress_plan:deferral_lines", _err, project)
                    continue
                if isinstance(row, dict) and row.get("요구") and row.get("구분") in KINDS:
                    out.append(row)
    except OSError as _err:  # 미룸기록 파일이 없으면 미룬 요구가 없는 것이다 · 있는데 못 읽으면(예산 확인 때 미룬 요구가 있었다면) 줄 수가 달라져 budget_problems 가 다시 확인하라고 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("compress_plan:deferral_lines", _err, project)
        pass
    return out


def deferred(project):
    """지금 미뤄 둔 요구 {번호: 구분} — 요구마다 마지막 줄만 본다(「이번에 꼭」으로 되돌린 요구는 뺀다)."""
    latest = {}
    for row in deferral_lines(project):
        latest[row["요구"]] = row["구분"]
    return {k: v for k, v in latest.items() if v != KINDS[0]}


def add_deferral(project, req, kind, record):
    with open(os.path.join(project, DEFER_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"요구": req, "구분": kind, "말씀": record, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def needed(project, req_ids):
    """이번에 할 요구 번호 — 모든 회차 적용과 미룬 요구를 뺀 나머지."""
    skip = all_round_ids(project) | set(deferred(project))
    return [r for r in req_ids if r not in skip]


def budget_problems(project, req_ids, tasks, version):
    """ready 가 부르는 예산 문제 글 목록(REQ-H07-151 ~ 153): 확인 기록이 없거나 낡음 · 예산을 넘음 · 미룬 요구가 계획에서 빠짐 · 미룸에 사용자 말씀 없음."""
    out = []
    rec = _read_json(os.path.join(project, BUDGET_FILE))
    now = deferral_lines(project)
    if rec is None:
        out.append(f"예산 확인 기록({BUDGET_FILE})이 없습니다(체크리스트를 만든 뒤 `spec_pipeline.py budget` 으로 들일 시간을 넘는지 확인합니다)")
    elif rec.get("판") != version or rec.get("미룸 줄 수") != len(now):
        out.append("예산 확인 뒤에 작업 계획이나 미룬 요구가 바뀌었습니다(`spec_pipeline.py budget` 을 다시 부릅니다)")
    sessions, per, cap, _ = capacity(project)
    mine = needed(project, req_ids)
    if cap is None:
        out.append("구현차례.json 에서 들일 시간(세션 수)을 읽지 못해 예산을 셀 수 없습니다")
    elif len(mine) > cap:
        out.append(f"이번에 할 요구 {len(mine)}개가 예산({sessions}세션 × {per}개 = {cap}개)을 넘습니다(AI 가 「이번에 꼭 · 나중 · 이번엔 안 함」 나누기를 제안하고, 사용자가 정하시면 `defer` 로 남깁니다 · 들일 시간을 늘리는 것도 사용자 몫입니다)")
    in_plan = {r for t in tasks for r in work_plan.ids_of(t.get("요구"))}
    gone = sorted(set(deferred(project)) - in_plan - all_round_ids(project))
    if gone:
        out.append(f"미룬 요구 {' · '.join(gone)} 이(가) 계획(작업장부)에 없습니다(미룬 요구도 계획에 남깁니다)")
    if os.path.exists(os.path.join(project, "말씀기록.jsonl")):
        import spoken_log
        bad = sorted({r["요구"] for r in now if not spoken_log.find_whole(project, str(r.get("말씀") or ""))})
        if bad:
            out.append(f"미룸 기록의 말씀이 말씀기록에 통째로 없습니다: {' · '.join(bad)} (요구를 미루는 것은 사용자가 정합니다)")
    return out


def split_proposal(project, req_ids, tasks):
    """예산을 넘을 때 보일 나누기 후보(코드가 회차 차례로 채운 시작점 · 제안은 AI 가 다듬고 정하는 것은 사용자): (이번에 꼭 후보, 나중 후보)."""
    _, _, cap, _ = capacity(project)
    cap = cap or 0
    order = {}
    for t in tasks:
        key = work_plan.round_key(t.get("회차"))
        n = int(key) if key.isdigit() else 10 ** 6
        for r in work_plan.ids_of(t.get("요구")):
            order[r] = min(order.get(r, n), n)
    mine = sorted(needed(project, req_ids), key=lambda r: (order.get(r, 10 ** 6), req_ids.index(r)))
    return mine[:cap], mine[cap:]
