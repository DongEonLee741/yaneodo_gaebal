"""사람용 명세 승인 때의 작은 AI 판정(K4): 낱말 목록으로 못 가리는 요구 다섯을 명세를 확정하는 순간에만 작은 AI 가 읽고 어긴 곳을 고른다.

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = core/spec_confirm.py human_problems(→ idea_scope.approval_problems ← spec_pipeline.py approve 기계용명세 · stage.py next 사람용 명세 단계).
답마다 부르지 않는다. 승인 미리 보기(dry)도 부르지 않는다.
요구 다섯 = REQ-H04-04(전문 용어 풀이) · 09(모호한 기준에 「확인 필요」) · 10(모호한 완료 기준) · 31(직접 해 볼 수 있는 확인 기준) · 40(기본 계층에 번호 대신 이름).
- 〔확인 필요〕 가 붙은 기능 · 줄 · 근거 표시(〔말씀 N〕)는 코드가 빼고 보낸다(아직 정하지 않은 것을 어겼다고 지적하지 않게 · 실측에서 잘못 지적이 모두 그 한 종류였음).
- 큰 명세는 기능 단위로 나눠 6,000자 안의 묶음으로 보낸다(ai_judge 는 글이 길면 앞뒤만 보므로). 처음 승인 뒤에는 바뀐 기능만 보낸다: 통과한 기능의 지문(내용 해시)을 명세판정기록.json 에 남겨 견준다.
- 어긴 곳이 있으면 승인을 거절하고(기능 이름 · 문장 · 어느 요구인지를 쉬운 말로) 고치는 법을 돌려준다. 고쳐도 같은 지적이 되풀이되면 그 줄 앞에 「확인 필요:」 를 붙여 비어 있음을 드러내면 판정에서 빠지고 사용자 확인 목록에 보인다.
- 판정을 못 했을 때(켜 두고 시간 넘김 · 답이 JSON 이 아님 · 명령 실패): 허락과 관련된 판정이 아니므로 사용자께 여쭙지 않고 승인을 막지 않으며 기록과 숫자로만 둔다
  (판정기록.jsonl 의 실패 줄 → core/control_counts.py 회차 보고 · 명세판정기록.json 의 「판정 못 함」 → 「확정 전에 확인하실 것」 의 한 줄). 판정을 꺼 둔 설치는 아무 일도 하지 않는다.
K14(REQ-H05-34): 아래쪽 dup_* 는 기계용 명세 승인 때 같은 방식으로 뜻이 같은 요구 쌍을 찾는다(ai_judge 종류 dup · 시험 = test_final_k14.py).
시험 = adapters/claude-code/test_final_k4.py. 한계 = 제작 기록.
shortcut: 판정자가 짚은 문장이 정말 요구를 어겼는지는 사람이 본다(같은 문장이 되풀이되면 「확인 필요」 로 드러냄), 큰 명세에서 기능을 가로지르는 어김(기능 사이 모순)은 보지 않는다, 고칠 때 = 놓침 · 잘못 지적이 실측될 때.
"""
import hashlib
import json
import os
import re

import idea_scope
import spec_confirm

RECORD = "명세판정기록.json"
CHUNK_CHARS = 6000
MARK = re.compile(r"\s*〔\s*(?:말씀\s*[\d,\s]+|AI 해석|출처\s*[:：][^〕]*)\s*〕")
SKIP_STATES = idea_scope.EXEMPT_STATES  # 아직 정하지 않은 기능(확인 필요 · 미결정·보류 · 제외)은 보내지 않는다 — 다른 검사와 같은 목록(2026-11-15 실제 모델 측정: 보류 기능의 기준을 잘못 지적함)

CHECK = (  # (요구 번호, 판정자에게 주는 문장) — 요구 문장 + 어긴 꼴(실측 trial.py 의 CHECK 그대로)
    ("REQ-H04-04", "핵심 행동과 결과를 전문 용어 없이 설명하거나 풀어 쓴다(API · DB · POST 같은 개발 용어를 풀이 없이 쓰면 어김)"),
    ("REQ-H04-09", "정상 기준이 모호하면 그 칸에 「확인 필요」 를 붙여 비어 있음을 드러낸다(「잘」 · 「만족스럽게」 처럼 사람마다 판단이 갈리는 기준에 표시가 없으면 어김)"),
    ("REQ-H04-10", "모호한 표현을 그대로 완료 기준으로 쓰지 않는다(〔확정〕 기능의 기준이 무엇이 보이면 끝인지 알 수 없으면 어김)"),
    ("REQ-H04-31", "확인 기준마다 사용자가 직접 해 보고 결과를 볼 수 있는 문장이다(내부 동작만 말하는 기준은 어김)"),
    ("REQ-H04-40", "기본 계층(설명 · 기준 · 오류 · 조건 칸)에는 결정 번호 · 요구 번호 같은 번호 · 기호 대신 이름이 있다"),
    ("REQ-H04-32", "〔확정〕 기능마다 정상 · 경계 · 오류 가운데 해당하는 상황이 빠져 있지 않다(그 기능에 있을 법한 경계 상황 — 빈 입력 · 가장 많은 개수 · 마감 시각 같은 한계 — 이나 오류 상황이 빠지면 어김 · 해당 없다는 까닭이 적혀 있으면 지킴)"),
)
PLAIN = {  # 요구 번호 → (쉬운 말 까닭, 고치는 법)
    "REQ-H04-04": ("전문 용어(개발에서 쓰는 말)를 풀이 없이 썼습니다", "사용자가 아는 쉬운 말로 풀어 쓰거나, 처음 나올 때 한 줄 풀이를 붙입니다"),
    "REQ-H04-09": ("사람마다 판단이 갈리는 기준인데 「확인 필요」 표시가 없습니다", "무엇이 보이면 되는지 구체적인 말로 고치거나, 정해지지 않았으면 줄 앞에 「확인 필요:」 를 붙입니다"),
    "REQ-H04-10": ("무엇이 보이면 끝인지 알 수 없는 말을 완료 기준으로 썼습니다", "사용자가 보게 되는 결과를 구체적으로 적도록 고칩니다"),
    "REQ-H04-31": ("사용자가 직접 해 보고 결과를 볼 수 없는 내부 동작만 말하는 기준입니다", "사용자가 무엇을 하면 무엇이 보이는지로 고칩니다"),
    "REQ-H04-40": ("기본 설명 · 기준 · 오류 · 조건 칸에 결정 번호 · 요구 번호 같은 번호가 있습니다", "번호 대신 이름(무엇에 관한 결정 · 요구인지)으로 고칩니다"),
    "REQ-H04-32": ("이 기능에 있을 법한 경계 상황(빈 입력 · 가장 많은 개수 · 마감 같은 한계)이나 오류 상황이 빠져 있습니다", "그 상황에서 사용자에게 무엇이 보이는지 한 줄씩 더하거나, 해당이 없으면 까닭을 적습니다"),
}
ESCAPE = "고쳐도 같은 지적이 되풀이되면 그 줄 앞에 「확인 필요:」 를 붙여 비어 있음을 드러내십시오(판정에서 빠지고 사용자 확인 목록에 보입니다)."


def _body(feature):
    """기능 하나 → 보낼 글(〔확인 필요〕 줄 · 근거 표시를 뺀 꼴). 남는 줄이 없으면 빈 글."""
    parts = []
    for sec, lines in feature["칸"].items():
        if sec == spec_confirm.DETAIL_SECTION:  # K14 REQ-H04-39: 번호 · 대응표를 두는 상세 묶음은 기본 계층이 아니므로 보내지 않는다(번호를 어겼다고 잘못 지적하지 않게)
            continue
        kept =[MARK.sub("", ln) for ln in lines if "확인 필요" not in ln]
        if kept:
            parts.append(f"#### {sec}\n" + "\n".join(kept))
    return f"### 기능: {feature['이름']} 〔{feature['상태'] or ''}〕\n" + "\n".join(parts) if parts else ""


def features(text):
    """사람용 명세 → [(이름, 보낼 글, 지문)] — 확인 필요 · 제외 기능과 남는 내용이 없는 기능은 뺀다."""
    out = []
    for f in spec_confirm.human_features(text):
        if any(s in (f["상태"] or "") for s in SKIP_STATES):
            continue
        body = _body(f)
        if body:
            out.append((f["이름"], body, hashlib.sha1(body.encode("utf-8")).hexdigest()[:16]))
    return out


def read_record(project):
    try:
        with open(os.path.join(project, RECORD), encoding="utf-8") as f:
            rec = json.load(f)
        return rec if isinstance(rec, dict) else {}
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_judge:read_record", _err, project)
        return {}  # 판정 기록을 못 읽으면 빈 기록이다 · 판정을 받지 않은 것으로 보아 다시 받게 한다(더 막는 쪽)


def _write_record(project, rec):
    try:
        with open(os.path.join(project, RECORD), "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_judge:_write_record", _err, project)
        pass  # 판정 기록을 못 쓰면 이번 판정이 남지 않아 다음에 다시 받는다(더 막는 쪽)


def _chunks(todo):
    out, cur, size = [], [], 0
    for item in todo:
        if cur and size + len(item[1]) > CHUNK_CHARS:
            out.append(cur)
            cur, size = [], 0
        cur.append(item)
        size += len(item[1])
    return out + [cur] if cur else out


def _prompt_text(chunk):
    table = "\n".join(f"- {i}: {t}" for i, t in CHECK)
    return f"[점검표]\n{table}\n\n[사람용 명세]\n" + "\n\n".join(b for _, b, _ in chunk)


def _owner(chunk, quote):
    """판정자가 인용한 문장이 든 기능의 이름(못 찾으면 묶음의 이름들)."""
    probe = re.sub(r"\s+", "", quote)[:18]
    if probe:
        for name, body, _ in chunk:
            if probe in re.sub(r"\s+", "", body):
                return name
    return " · ".join(n for n, _, _ in chunk)


def judge(project, text):
    """명세를 판정한다 → {"problems": [(기능 이름, 요구 번호, 인용 문장)], "sent": 보낸 기능 수, "unchanged": 건너뛴 기능 수, "failed": 판정을 못 한 묶음 수}. 판정이 꺼져 있으면 None."""
    import ai_judge
    if not ai_judge.spec_enabled():  # T7: 명세 승인 때의 판정은 설치가 기본으로 켜고 이용자가 끌 수 있다
        return None
    feats = features(text)
    rec = read_record(project)
    passed = dict(rec.get("통과한 기능") or {})
    todo = [f for f in feats if f[2] not in passed]
    problems, failed = [], 0
    for chunk in _chunks(todo):
        verdict = ai_judge.judge("spec", _prompt_text(chunk))
        if verdict is None:
            failed += 1
            continue
        bad = [v for v in verdict["violated"] if v["id"] in PLAIN]
        names = set()
        for v in bad:
            name = _owner(chunk, v["quote"])
            problems.append((name, v["id"], v["quote"]))
            names.update(n for n, _, _ in chunk if n == name or name.count(" · "))
        for name, _, fp in chunk:
            if name not in names:
                passed[fp] = name
    rec["통과한 기능"] = passed
    rec["판정 못 함"] = int(rec.get("판정 못 함") or 0) + failed
    _write_record(project, rec)
    return {"problems": problems, "sent": len(todo), "unchanged": len(feats) - len(todo), "failed": failed}


def problems(project, text):
    """승인 때 거절할 문제 글 목록(spec_confirm.human_problems 가 이어 붙임). 판정이 꺼져 있거나 못 했거나 어긴 곳이 없으면 빈 목록."""
    found = judge(project, text)
    if not found:
        return []
    out = []
    for name, req, quote in found["problems"]:
        why, how = PLAIN[req]
        out.append(f"기능 「{name}」 의 「{quote.strip()[:60]}」 — {why}({req}). {how}. {ESCAPE}")
    return out


def note(project):
    """「확정 전에 확인하실 것」 에 보일 한 줄(판정을 못 한 적이 있을 때만 · 없으면 빈 글)."""
    n = int(read_record(project).get("판정 못 함") or 0)
    return f"작은 AI 가 명세 점검을 하지 못한 적이 {n}번 있습니다(기록만 남겼고 승인은 막지 않았습니다)." if n else ""


# ---- K14(REQ-H05-34): 기계용 명세 승인 때 뜻이 같은 요구 쌍 찾기 — 위 사람용 명세 판정과 같은 방식(승인 때만 · 나눠 보냄 · 못 하면 기록과 숫자로만) ----
# shortcut: 요구를 차례대로 6,000 자씩 잘라 묶음마다 보내므로 서로 다른 묶음에 걸친 같은 뜻의 쌍은 못 찾고(멀리 떨어진 요구끼리), 같은 쌍은 두 번째 지적부터 거절하지 않고 사용자 확인 문안에 보이는 것으로 둔다(고치지 못하는 막다른 길을 만들지 않으려고) — 고칠 때 = 놓침이 실측될 때
DUP_REQ = "REQ-H05-34"
DUP_TOLD = "중복 알린 쌍"  # {쌍 키: 거절한 횟수} — 한 번 거절한 쌍이 되풀이되면 거절하지 않는다
DUP_KEPT = "그대로 둔 쌍"  # {쌍 키: 글} — 이번에 되풀이되어 거절하지 않고 둔 쌍(사용자 확인 문안에 보임)
DUP_FAILED = "중복 판정 못 함"


def _dup_items(project):
    """기계용명세.json → [(요구 번호, 문장)] — 확정이 아닌 요구(확인 필요 · 미결정·보류 · 제외)와 문장이 빈 요구는 뺀다(파일이 없거나 꼴이 다르면 빈 목록)."""
    try:
        with open(os.path.join(project, "기계용명세.json"), encoding="utf-8-sig") as f:
            spec = json.load(f)
    except (OSError, ValueError) as _err:  # 기계용 명세를 못 읽으면 중복 판정만 건너뛴다(승인 명령은 spec_pipeline.load_spec 에서 같은 파일을 읽다가 먼저 멈춘다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_judge:_dup_items", _err, project)
        return []
    rows = spec.get("요구") if isinstance(spec, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and str(r.get("id") or "").strip() and str(r.get("문장") or "").strip() and not any(s in str(r.get("상태") or "") for s in SKIP_STATES):
            out.append((str(r["id"]).strip(), re.sub(r"\s+", " ", str(r["문장"])).strip()))
    return out


def _dup_chunks(items):
    """(번호, 문장) 목록을 글자 수 CHUNK_CHARS 안의 묶음으로 나눈다(한 요구가 그보다 길어도 혼자 한 묶음)."""
    out, cur, size = [], [], 0
    for item in items:
        n = len(item[0]) + len(item[1]) + 3
        if cur and size + n > CHUNK_CHARS:
            out.append(cur)
            cur, size = [], 0
        cur.append(item)
        size += n
    return out + [cur] if cur else out


def dup_judge(project):
    """기계용 명세의 확정 요구에서 뜻이 같은 쌍을 작은 AI 가 고르게 한다 → {"pairs": [(번호, 번호)], "failed": 판정을 못 한 묶음 수}. 판정이 꺼져 있으면 None."""
    import ai_judge
    if not ai_judge.spec_enabled():  # T7: 같은 뜻 요구 찾기도 명세 승인 때의 판정이라 같은 켜기 규칙을 따른다
        return None
    items = _dup_items(project)
    if len(items) < 2:
        return {"pairs": [], "failed": 0}
    ids, pairs, failed = {i for i, _ in items}, [], 0
    for chunk in _dup_chunks(items):
        verdict = ai_judge.judge("dup", "\n".join(f"{i}: {s}" for i, s in chunk))
        if verdict is None:
            failed += 1
            continue
        for a, b in verdict["pairs"]:
            pair = tuple(sorted((a, b)))
            if a != b and a in ids and b in ids and pair not in pairs:  # 판정이 지어낸 번호 · 같은 요구끼리의 쌍은 버린다
                pairs.append(pair)
    if failed:
        rec = read_record(project)
        rec[DUP_FAILED] = int(rec.get(DUP_FAILED) or 0) + failed
        _write_record(project, rec)
    return {"pairs": pairs, "failed": failed}


DUP_LAST = "중복 마지막 판정"  # 결함 9: {"지문": 요구 문장들의 지문, "쌍": [...]}
AMBIG_CLEAR = "모호 아님"  # 결함 9: {요구 번호: 판정에서 문제없던 문장} — 문장이 그대로면 다시 판정하지 않는다


def _items_print(items):
    return hashlib.sha256(json.dumps(items, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def dup_problems(project):
    """승인 때 거절할 같은 뜻 요구 쌍의 문제 글 목록. 판정이 꺼져 있거나 못 했거나 쌍이 없으면 빈 목록. 같은 쌍이 두 번째로 지적되면 거절하지 않고 「그대로 둔 쌍」 으로 기록해 확인 문안에 보인다."""
    import ai_judge
    items = _dup_items(project)
    last = read_record(project).get(DUP_LAST)
    if ai_judge.spec_enabled() and isinstance(last, dict) and last.get("지문") == _items_print(items):  # 결함 9: 문장이 그대로면 다시 부르지 않는다(판정 흔들림이 매번 새 쌍을 만들지 않게)
        found = {"pairs": [tuple(p) for p in last.get("쌍") or []], "failed": 0}
    else:
        found = dup_judge(project)
        if found and not found["failed"]:
            rec = read_record(project)
            rec[DUP_LAST] = {"지문": _items_print(items), "쌍": [list(p) for p in found["pairs"]]}
            _write_record(project, rec)
    if not found:
        return []
    said = dict(items)
    rec = read_record(project)
    told, kept, out = dict(rec.get(DUP_TOLD) or {}), {}, []
    for a, b in found["pairs"]:
        key = f"{a} · {b}"
        if told.get(key):
            kept[key] = f"{a}(「{said[a][:30]}」) · {b}(「{said[b][:30]}」)"
            continue
        told[key] = 1
        out.append(f"요구 「{a}」(「{said[a][:60]}」)와 「{b}」(「{said[b][:60]}」)가 같은 뜻으로 보입니다({DUP_REQ}). 같은 뜻의 요구가 두 번 들어 있으면 하나로 합칩니다 — "
                   f"남길 요구에 원문 줄(「원문」 칸)을 모두 잇고 다른 요구를 지웁니다. 정말 다른 뜻이면 두 문장이 무엇이 다른지 드러나게 고칩니다. 같은 쌍이 다시 지적되면 두 번째부터는 거절하지 않고 사용자 확인 목록에 보입니다.")
    rec[DUP_TOLD], rec[DUP_KEPT] = told, kept
    _write_record(project, rec)
    return out


# ---- 2026-11-19 REQ-H05-29: 기계용 명세 승인 때 두 가지 이상으로 읽히는 요구 찾기 — 같은 뜻 쌍 찾기(dup)와 같은 방식(승인 때만 · 나눠 보냄 · 못 하면 기록과 숫자로만 · 두 번째 지적은 거절하지 않고 확인 문안으로) ----
AMBIG_REQ = "REQ-H05-29"
AMBIG_FAILED, AMBIG_SEEN, AMBIG_KEPT = "모호 판정 못 함", "모호 지적", "그대로 둔 모호 요구"
AMBIG_REWRITES = 3  # 고쳐 쓴 문장이 이만큼째 지적되면 거절하지 않고 확인 목록으로(되풀이 막기)


def ambig_problems(project):
    """승인 때 거절할 「두 가지 이상으로 읽히는 요구」 의 문제 글 목록. 판정이 꺼져 있거나 못 했거나 없으면 빈 목록."""
    import ai_judge
    if not ai_judge.spec_enabled():
        return []
    items = _dup_items(project)
    clear = dict(read_record(project).get(AMBIG_CLEAR) or {})
    ids, found, failed = {i for i, _ in items}, [], 0
    for chunk in _dup_chunks([(i, s) for i, s in items if clear.get(i) != s]):  # 결함 9: 문제없다고 판정된 뒤 그대로인 문장은 다시 보내지 않는다
        verdict = ai_judge.judge("ambig", "\n".join(f"{i}: {s}" for i, s in chunk))
        if verdict is None:
            failed += 1
            continue
        got = [(v["id"], v["why"]) for v in verdict["ambiguous"] if v["id"] in ids]  # 판정이 지어낸 번호는 버린다
        found += got
        clear.update({i: s for i, s in chunk if i not in {g for g, _ in got}})
    rec = read_record(project)
    rec[AMBIG_CLEAR] = clear
    said, out = dict(items), []
    hist, kept = dict(rec.get(AMBIG_SEEN) or {}), dict(rec.get(AMBIG_KEPT) or {})
    for rid, why in found:  # 2026-11-19 다시 판정: 고치지 않은 같은 문장은 몇 번을 불러도 거절한다 · 풀리는 길 = 고쳐 쓰기 · 상태를 「확인 필요」 로(그 요구는 판정에서 빠지고 사용자께 보임)
        prev = hist.get(rid) if isinstance(hist.get(rid), dict) else None
        count = prev["셈"] if prev and prev.get("글") == said[rid] else (prev["셈"] + 1 if prev else 1)
        hist[rid] = {"글": said[rid], "셈": count}
        if count >= AMBIG_REWRITES:  # 2026-11-20 다시 판정: 세 번째 지적도 거절하되(모호한 〔확정〕 요구가 승인된 명세에 남지 않게) 되풀이를 끝내는 길을 「확인 필요」 하나로 못박는다
            kept[rid] = f"{rid}(「{said[rid][:40]}」 · {why[:40]})"
            out.append(f"요구 「{rid}」(「{said[rid][:60]}」)는 고쳐 써도 {count}번째 두 가지로 읽힌다고 지적됐습니다({AMBIG_REQ}) — {why[:80]}. 더 고쳐 쓰지 말고 그 요구의 「상태」 를 「확인 필요」 로 바꿔 "
                       "사용자께 무엇이 정해지지 않았는지 쉬운 말로 보입니다(그러면 이 점검에서 빠지고 확인 목록에 남습니다).")
            continue
        out.append(f"요구 「{rid}」(「{said[rid][:60]}」)가 두 가지 이상으로 읽힙니다({AMBIG_REQ}) — {why[:80]}. 누가 · 무엇을 · 어떤 조건에서 · 얼마나를 정해 한 가지로만 읽히게 고칩니다. "
                   "사용자가 정하지 않은 수 · 조건이라 AI 가 정할 수 없으면 지어 쓰지 말고 그 요구의 「상태」 를 「확인 필요」 로 두어 사용자께 드러냅니다(그러면 이 점검에서 빠집니다).")
    rec[AMBIG_FAILED] = int(rec.get(AMBIG_FAILED) or 0) + failed
    rec[AMBIG_SEEN], rec[AMBIG_KEPT] = hist, kept
    _write_record(project, rec)
    return out


def ambig_notes(project):
    """기계용 명세의 「확정 전에 확인하실 것」 에 보일 줄(고쳐 써도 모호하다고 지적돼 그대로 둔 요구 · 판정을 못 한 적 — 없으면 빈 목록)."""
    rec = read_record(project)
    kept, n = rec.get(AMBIG_KEPT) or {}, int(rec.get(AMBIG_FAILED) or 0)
    lines = [f"고쳐 써도 두 가지로 읽힌다고 지적돼 그대로 둔 요구 {len(kept)}개: " + " · ".join(list(kept.values())[:5]) + " — 뜻이 하나로 정해지게 말씀해 주시면 고칩니다."] if kept else []
    return lines + ([f"모호한 요구를 찾는 작은 AI 점검을 하지 못한 적이 {n}번 있습니다(기록만 남겼고 승인은 막지 않았습니다)."] if n else [])


def dup_notes(project):
    """기계용 명세의 「확정 전에 확인하실 것」 에 보일 줄들(그대로 둔 쌍 · 판정을 못 한 적 — 없으면 빈 목록)."""
    rec = read_record(project)
    kept, n = rec.get(DUP_KEPT) or {}, int(rec.get(DUP_FAILED) or 0)
    lines = [f"같은 뜻으로 본 쌍 가운데 그대로 둔 것 {len(kept)}개: " + " · ".join(list(kept.values())[:5]) + " — 정말 같은 뜻이면 하나로 합치도록 말씀해 주세요."] if kept else []
    return lines + ([f"같은 뜻 요구를 찾는 작은 AI 점검을 하지 못한 적이 {n}번 있습니다(기록만 남겼고 승인은 막지 않았습니다)."] if n else [])
