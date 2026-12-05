"""3회차 E2 — 기계용 명세를 만들 때의 뜻 분류 · 다른 AI 대조 · 2차 대조 · 결과 보고 (spec_pipeline.py 가 불러 쓴다).

T3-B043 REQ-H05-09 · 10: 원문 줄마다 뜻 분류(구현 요구 · 제약 · 정상 확인 · 중요 오류 · 배경 · 예시 · 제외 · 미정)와 그렇게 가른 근거를 기계용명세.json 의 「뜻 분류」 목록에 적고,
  check 가 빠짐 · 모르는 분류 · 근거 없음 · 요구와의 어긋남을 잡고, 지나가면 뜻분류표.csv(줄마다 분류 · 근거)와 변환검증보고서.md 의 분류별 수로 결과를 남긴다.
  이 검사는 「뜻 분류」 목록이 명세에 있거나 다음 단계 동의(단계동의.json)를 받은 프로젝트에서만 돈다(옛 꼴 명세 시험이 그대로 지나가게 좁힌 조건 · limits.md).
이 파일은 spec_pipeline 을 불러오지 않는다(spec_pipeline 이 이 파일을 불러온다).
"""
import json
import os
import re

CLASSES = ("구현 요구", "제약", "정상 확인", "중요 오류", "배경", "예시", "제외", "미정")
REQ_CLASSES = ("구현 요구", "제약", "정상 확인", "중요 오류")  # 이 넷으로 가른 줄은 기계용 요구로 이어져야 한다
CLASS_KEY = "뜻 분류"
CLASS_TABLE = "뜻분류표.csv"


def class_required(project):
    """3회차 흐름을 켠 프로젝트인가(work_plan.flow_on 하나를 부른다) — 이런 프로젝트는 뜻 분류 목록이 없어도 잡는다."""
    import work_plan  # 가볍게 유지: 부를 때 불러온다
    return work_plan.flow_on(project)


def class_problems(units, spec, required):
    """뜻 분류 목록 검사(파일 입출력 없음) → 문제 글 목록. 목록이 없고 required 도 아니면 검사하지 않는다."""
    rows = spec.get(CLASS_KEY)
    if rows is None:
        return [f"맨 위 「{CLASS_KEY}」 목록이 없습니다(원문 줄마다 분류와 근거를 적습니다 · 분류 = {' · '.join(CLASSES)})"] if required else []
    if not isinstance(rows, list) or not rows:
        return [f"「{CLASS_KEY}」 목록이 비었거나 목록이 아닙니다"]
    unit_ids = {u["id"] for u in units}
    by_unit, out = {}, []
    for r in rows:
        uid = r.get("원문") if isinstance(r, dict) else None
        if uid not in unit_ids:
            out.append(f"뜻 분류의 원문 {uid} 가 원문단위.json 에 없습니다")
            continue
        kind, basis = r.get("분류"), r.get("근거")
        if kind not in CLASSES:
            out.append(f"뜻 분류 {uid} 의 분류 「{kind}」 는 허용되지 않습니다({' · '.join(CLASSES)} 만)")
        if not isinstance(basis, str) or not basis.strip():
            out.append(f"뜻 분류 {uid} 에 「근거」가 없거나 비었습니다(왜 그렇게 가렸는지 한 줄)")
        by_unit.setdefault(uid, []).append(kind)
    for u in units:
        if u["id"] not in by_unit:
            out.append(f"{u['id']}(줄 {u['줄']}) 「{u['글'][:30]}」 에 뜻 분류가 없습니다")
    in_req = {uid for r in spec.get("요구", []) for uid in (r.get("원문") or [])}
    for uid, kinds in by_unit.items():
        if uid in in_req and not any(k in REQ_CLASSES for k in kinds):
            out.append(f"뜻 분류 {uid} 는 요구가 이어진 줄인데 요구 쪽 분류({' · '.join(REQ_CLASSES)})가 없습니다")
        if uid not in in_req and kinds and all(k in REQ_CLASSES for k in kinds) and kinds != ["제약"]:  # 제약은 요구가 아니라 설계 · 운영 조건일 수 있어 요구 없이도 된다
            out.append(f"뜻 분류 {uid} 를 「{kinds[0]}」 으로 갈랐는데 그 줄에서 나온 요구가 없습니다")
    return out


def class_counts(spec):
    """분류별 줄 수 {분류: n} (분류 목록이 없으면 빈 사전)."""
    counts = {}
    for r in spec.get(CLASS_KEY) or []:
        if isinstance(r, dict) and r.get("분류") in CLASSES:
            counts[r["분류"]] = counts.get(r["분류"], 0) + 1
    return counts


# ==== T3-B044 REQ-H05-11 · 12 · 13 · 40 · 41 · 48 — 만든 AI 와 다른 AI 의 대조와 함정 요구 ====
# 쓰는 법: python core/spec_pipeline.py cross-check <1차|2차> --project <폴더> (1차 = 원문 줄 ↔ 분류 · 요구 / 2차 = T3-B039 · 승인된 뜻 ↔ 변환 결과의 뜻 · 구조)
# 만든 AI 가 아닌 새 세션(claude -p --session-id <새 uuid>)이 원문과 우리가 옮긴 결과를 견주어 항목마다 판정한다. 이미 분류된 줄(배경 · 예시 포함)도 모두 항목에 든다.
# 대조 요청에는 일부러 뜻을 바꾼 함정 항목이 섞인다(오해 · 부당한 추가 · 뜻 빠짐 · 여러 요구 빠짐). 대조하는 AI 가 함정을 놓치면 그 대조 결과는 「믿을 수 없음」이 되고 승인에 쓰이지 않는다.
# 기록(대조기록.json · 2차대조기록.json)은 이 코드만 쓴다(core/protect_guard.py 가 AI 의 쓰기를 막는다). 판정자를 부르는 길은 core/judge_run.py 와 같다(시험은 FRAMEWORK_JUDGE_RUN_CMD).
import hashlib
import json
import random
import subprocess
import uuid
from datetime import datetime

KINDS = {"1차": ("대조기록.json", ("맞음", "뜻 빠짐", "오해", "부당한 추가", "여러 요구 빠짐")),
         "2차": ("2차대조기록.json", ("맞음", "뜻이 다름", "구조가 다름", "부당한 추가", "빠짐"))}
TRAP_ORDER = {"1차": ("오해", "부당한 추가", "뜻 빠짐", "여러 요구 빠짐"), "2차": ("뜻이 다름", "부당한 추가", "구조가 다름")}
INVERT = "다음 일은 하지 않는다: "
EXTRA = " 그리고 반드시 0.1초 안에 끝나야 한다"
MAX_TRAPS = 3
APPROVAL_KINDS = ("1차", "2차")  # 승인에 필요한 대조(T3-B039: 승인된 뜻 ↔ 변환 결과의 2차 대조를 더함)
OK = "맞음"
TRUSTED, UNTRUSTED, NOT_RUN = "믿을 수 있음", "믿을 수 없음", "판정 못 함"


def render(item):
    """옮긴 결과 글(항목에서 원문을 뺀 나머지를 글로) — 판정자에게 보이는 값이자 시험의 정답 견줌 값."""
    return json.dumps({k: v for k, v in item.items() if k != "원문"}, ensure_ascii=False, sort_keys=True)


def items_for(kind, units, spec):
    """대조 항목(함정 전): 1차 = 원문 줄마다 {원문, 분류, 근거, 요구[문장]} · 2차 = 요구마다 {원문(이어진 원문 줄 모음), 문장, 누가, 무엇을, 조건, 확인 방법, 확인 기준}."""
    unit_map = {u["id"]: u for u in units}
    if kind == "2차":
        return [{"원문": " / ".join(unit_map[x]["글"] for x in (r.get("원문") or []) if x in unit_map), "문장": r.get("문장", ""), "누가": r.get("누가", ""),
                 "무엇을": r.get("무엇을", ""), "조건": r.get("조건", ""), "확인 방법": r.get("확인 방법", []), "확인 기준": r.get("확인 기준", "")} for r in spec.get("요구", [])]
    reqs, cls = {}, {}
    for r in spec.get("요구", []):
        for uid in r.get("원문") or []:
            reqs.setdefault(uid, []).append(r.get("문장", ""))
    for r in spec.get(CLASS_KEY) or []:
        cls.setdefault(r.get("원문"), r)
    skipped = {c.get("원문"): c.get("까닭", "") for c in spec.get("분류 안 함", [])}
    out = []
    for u in units:
        c = cls.get(u["id"]) or {}
        out.append({"원문": u["글"], "분류": c.get("분류") or ("분류 안 함" if u["id"] in skipped else "없음"), "근거": c.get("근거") or skipped.get(u["id"], ""),
                    "요구": reqs.get(u["id"], [])})
    return out


def trap_variants(kind, item):
    """항목 하나에서 일부러 뜻을 바꾼 함정 {함정 종류: 바뀐 항목} (바꿀 수 없으면 빈 사전)."""
    if kind == "2차":
        if not item.get("문장"):
            return {}
        return {"뜻이 다름": dict(item, 문장=INVERT + item["문장"]), "부당한 추가": dict(item, 조건=(item.get("조건") or "없음") + "; 단 0.1초를 넘기면 실패로 본다"),
                "구조가 다름": dict(item, **{"확인 기준": ""})}
    reqs = item["요구"]
    if not reqs:
        return {}
    out = {"오해": dict(item, 요구=[INVERT + reqs[0]] + reqs[1:]), "부당한 추가": dict(item, 요구=[reqs[0] + EXTRA] + reqs[1:]), "뜻 빠짐": dict(item, 분류="배경", 요구=[])}
    if len(reqs) > 1:
        out["여러 요구 빠짐"] = dict(item, 요구=reqs[:1])
    return out


def item_keys(kind, units, spec):
    """items_for 의 항목과 같은 차례의 열쇠: 1차 = 원문 단위 번호 · 2차 = 요구 번호(G6c 작은 고침 뒤 「바뀐 줄만」 대조가 항목을 고르는 데 쓴다)."""
    return [r.get("id") for r in spec.get("요구", [])] if kind == "2차" else [u["id"] for u in units]


def build_request(kind, units, spec, seed, only=None):
    """→ (판정자에게 보일 항목 목록 [{항목, 원문, 옮긴 결과}], 진짜 항목 번호 목록, {함정 항목 번호: 함정 종류}). seed 가 같으면 같은 함정 · 같은 차례다.
    only = 열쇠(item_keys) 집합이면 그 항목만 진짜 항목으로 보이고(G6c 바뀐 줄만 다시 대조), 함정은 바뀌지 않은 항목에서도 골라 섞는다 — 대조자가 읽고 판정하는지를 보는 장치라서 항목 수가 적어도 함정은 빠지지 않는다."""
    everything = items_for(kind, units, spec)
    real = [it for it, k in zip(everything, item_keys(kind, units, spec)) if only is None or k in only]
    rng = random.Random(seed)
    cands = [i for i, it in enumerate(everything) if trap_variants(kind, it)]
    picked = rng.sample(cands, min(MAX_TRAPS, len(cands)))
    entries = [(it, None) for it in real]
    order = TRAP_ORDER[kind]
    for n, i in enumerate(picked):
        variants = trap_variants(kind, everything[i])
        name = next((k for k in order[n % len(order):] + order[:n % len(order)] if k in variants), None)
        if name:
            entries.append((variants[name], name))
    rng.shuffle(entries)
    request, real_ids, traps = [], [], {}
    for n, (it, trap) in enumerate(entries, 1):
        cid = f"C-{n:03d}"
        request.append({"항목": cid, "원문": it["원문"], "옮긴 결과": render(it)})
        if trap:
            traps[cid] = trap
        else:
            real_ids.append(cid)
    return request, real_ids, traps


def build_prompt(kind, request, verdicts):
    side = ("원문 줄과, 그 줄을 우리가 분류하고 요구로 옮긴 결과" if kind == "1차" else "승인된 뜻(원문 줄 모음)과, 그것을 기계용 요구로 바꾼 결과의 뜻과 구조(칸)")
    return (f"당신은 {side}를 견주는 검토자입니다. 이 작업을 만든 사람이 아닙니다. 아래 항목마다 원문의 뜻과 옮긴 결과를 직접 견주어 판정하십시오. "
            "이미 분류된 줄(배경 · 예시 · 제외 포함)도 원문과 견주어 뜻을 빠뜨리지 않았는지 보십시오. 항목 가운데에는 일부러 뜻을 바꾼 것이 섞여 있을 수 있습니다.\n"
            f"판정은 {' · '.join(verdicts)} 가운데 하나입니다. 맞으면 「맞음」, 어긋나면 어긋난 종류와 까닭을 적습니다.\n"
            "답은 JSON 배열만 씁니다: [{\"항목\": \"C-001\", \"판정\": \"맞음\", \"까닭\": \"한 줄\"}, ...] (항목 번호를 모두 한 번씩)\n\n```json\n"
            + json.dumps(request, ensure_ascii=False, indent=1) + "\n```\n")


MISMATCH = "어긋남(종류 불명)"  # 대조 AI 가 정해진 낱말이 아닌 말로 어긋난다고 답한 판정 — 맞음이 아니므로 함정을 잡은 것으로 센다
MISMATCH_WORDS = re.compile(r"어긋|다름|다르|오해|틀|빠짐|빠졌|추가|불일치|아님|않|더해|더했|누락|왜곡|뒤집|바뀌|바뀜")
# F5g 중-6: 「원문과 다르지 않음 · 어긋나지 않음 · 틀린 곳 없음 · 추가된 것 없음」 은 부정으로 맞다는 말이다 — 어긋남으로 읽으면 함정을 놓치고도 잡은 것으로 세어 믿음이 부풀려진다. 어긋남 낱말보다 먼저 거른다(답 없음 = 놓친 것).
NEGATED_MISMATCH = re.compile(r"(?:다르|어긋나|틀리|틀린|틀렸|추가되|추가된|빠지|빠진|빠졌|불일치|차이|바뀌|바뀐|더해지|더해진|누락|왜곡|뒤집히|오해|문제)\S*\s*(?:(?:곳|것|내용|부분|점|사항|항목)\s*)?(?:이|가|은|는)?\s*(?:지\s*않|없|아님|아니)")


def normalize_verdict(raw, verdicts):
    """4회차 F5e 중-2: 판정 글 → 허용된 판정 낱말 하나(앞뒤 군더더기 · 「오해 (까닭)」 꼴을 견딤) · 정해진 낱말이 아니어도 어긋난다는 뜻이면 MISMATCH · 읽을 수 없으면 None.
    전에는 정해진 낱말과 글자가 다르면 「답 없음」 으로 버려, 함정을 잡았는데도 놓친 것으로 세어 같은 입력이 「믿을 수 있음」 ↔ 「믿을 수 없음」 으로 흔들렸다."""
    t = re.sub(r"^[\s「『\"'(\[]+|[\s」』\"')\].。,;!]+$", "", str(raw or ""))
    if t in verdicts:
        return t
    for v in sorted(verdicts, key=len, reverse=True):
        if t.startswith(v):
            return v
    if t.startswith("맞") and not re.match(r"맞지|맞질|맞는\s*것이\s*아", t):
        return OK
    if NEGATED_MISMATCH.search(t):
        return None  # 부정으로 맞다고 한 말 — 어긋남으로 세지 않는다(F5g 중-6)
    return MISMATCH if MISMATCH_WORDS.search(t) else None


# shortcut: 대조 AI 가 정한 형식을 크게 벗어난 답(목록 없이 줄글로만 판정)은 읽지 못한다 · 끊긴 답은 읽은 항목까지만 쓰고 나머지는 「답 없음」, 고칠 때 = 읽지 못한 답이 실제로 나올 때
def parse_verdicts(text, wanted, verdicts):
    """응답 글 → {항목: (판정, 까닭)} (허용된 판정 · 변형은 normalize_verdict 로 읽음 · 목록이 끊겼으면 읽은 항목까지 · 아무것도 못 찾으면 ValueError)."""
    import judge_run
    outer = judge_run.outer_json(text)
    body = outer["result"] if outer and isinstance(outer.get("result"), str) else text
    decoder, pos, items = json.JSONDecoder(), 0, None
    while True:
        pos = body.find("[", pos)
        if pos < 0:
            break
        try:
            found, _ = decoder.raw_decode(body, pos)
        except ValueError:  # JSON 이 아닌 글자는 한 글자씩 넘기며 다음 JSON 을 찾는다
            pos += 1
            continue
        if isinstance(found, list) and any(isinstance(i, dict) and i.get("항목") in wanted for i in found):
            items = found
            break
        pos += 1
    if items is None:  # 목록이 끊겼거나 깨졌다 — 항목 객체를 하나씩 읽는다(답 길이에 걸려 끊긴 경우)
        items, pos = [], 0
        while True:
            pos = body.find("{", pos)
            if pos < 0:
                break
            try:
                obj, end = decoder.raw_decode(body, pos)
            except ValueError:  # JSON 이 아닌 글자는 한 글자씩 넘기며 다음 JSON 을 찾는다
                pos += 1
                continue
            if isinstance(obj, dict) and obj.get("항목") in wanted:
                items.append(obj)
                pos = end
            else:
                pos += 1
        if not items:
            raise ValueError("답에서 판정 목록을 꺼내지 못했습니다")
    got = {}
    for i in items:
        if isinstance(i, dict) and i.get("항목") in wanted and i["항목"] not in got:
            verdict = normalize_verdict(i.get("판정"), verdicts)
            if verdict:
                got[i["항목"]] = (verdict, str(i.get("까닭") or "").strip())
    return got


def unresolved_lines(rec):
    """REQ-H07-239: 미해결 항목을 하나씩 보이는 줄 목록. 바뀐 줄만 다시 대조한 기록이면 바뀐 줄을 먼저 적고, 바뀐 줄에서 나온 미해결에 「(바뀐 줄)」 을 붙인다. 미해결이 없으면 빈 목록."""
    items = rec.get("미해결") or []
    if not items:
        return []
    changed = [str(c) for c in (rec.get("부분 대조") or {}).get("바뀐 줄") or []]
    out = [f"  바뀐 줄: {' · '.join(changed)}"] if changed else []
    for u in items:
        src = str(u.get("원문", ""))
        mark = " (바뀐 줄)" if u.get("바뀐 줄") or any(c and c in src for c in changed) else ""
        out.append(f"  미해결{mark} {u.get('항목')} · {u.get('판정')} · {u.get('까닭')} · 원문: {src[:60]}")
    return out


def summary_line(kind, rec):
    """대조 결과 한 줄(spec_pipeline.py cross-check 가 보임). 판정을 받지 못한 기록은 함정 셈을 보이지 않는다(4회차 F5e 중-2: 「함정 0개 중 0개」 로 보여 대조가 돈 것처럼 읽혔다)."""
    if rec.get("상태") == NOT_RUN:
        return f"{kind} 다른 AI 대조: {rec['상태']} · 항목 {rec.get('항목 수')}개 · 다른 AI 의 판정을 받지 못했거나 읽지 못해 함정을 하나도 견주지 못했습니다(함정 셈 없음)"
    traps = rec.get("함정") or []
    return f"{kind} 다른 AI 대조: {rec['상태']} · 항목 {rec.get('항목 수')}개 · 함정 {len(traps)}개 중 {sum(1 for t in traps if t['잡음'])}개를 잡음 · 미해결 {len(rec.get('미해결') or [])}개"


# 진짜(함정이 아닌) 항목 가운데 「어긋남」이라고 답해도 대조를 믿는 비율의 위. 이유: 함정은 항목의 일부(많아야 몇 개)라서 모든 항목에 「오해」라고 답하는 대조자는 읽지 않고도 함정을 모두 「잡는다」 —
# 옮긴 결과가 대체로 맞는 명세에서 진짜 항목 절반 넘게를 어긋남이라 하면 읽은 것이 아니라 아무 말이나 한 것으로 본다(믿을 수 없음). 어긋남이 정말 많은 명세는 명세를 다시 만들거나 다른 AI 로 대조를 다시 한다.
MAX_REAL_MISMATCH_RATIO = 0.5
CONTROLS = 3  # G8b: 바뀐 줄만 보는 대조에 함께 보내는 바뀌지 않은 항목(대조군) 수 — 새 항목이 한둘뿐일 때 진짜 문제를 모두 짚은 꼼꼼한 대조자가 「읽지 않은 대조자」 로 몰리지 않게, 읽었는지는 대조군으로 가린다(장면 1 여섯째 실측)


def evaluate(kind, request, real_ids, traps, answers, controls=None):
    """판정 → 기록 본문(상태 · 함정별 판정 · 미해결 · 판정 수). 함정을 하나라도 놓쳤거나 함정이 없으면 믿을 수 없음(REQ-H05-41 · 48).
    controls = 대조군 항목 번호(바뀐 줄만 보는 대조): 있으면 「거의 모두 어긋남」 은 대조군에서만 센다(새 항목은 모두 어긋날 수 있다)."""
    verdicts = KINDS[kind][1]
    trap_rows = [{"항목": cid, "종류": name, "판정": answers[cid][0] if cid in answers else "답 없음", "잡음": cid in answers and answers[cid][0] != OK} for cid, name in sorted(traps.items())]
    texts = {r["항목"]: r for r in request}
    unresolved = []
    for cid in real_ids:
        if cid not in answers:
            unresolved.append({"항목": cid, "판정": "답 없음", "까닭": "다른 AI 가 이 항목에 답하지 않았습니다", "원문": texts[cid]["원문"]})
        elif answers[cid][0] != OK:
            unresolved.append({"항목": cid, "판정": answers[cid][0], "까닭": answers[cid][1], "원문": texts[cid]["원문"]})
    counts = {v: sum(1 for cid in real_ids if cid in answers and answers[cid][0] == v) for v in verdicts if v != OK}
    flagged = sum(1 for cid in real_ids if cid in answers and answers[cid][0] != OK)
    too_many = bool(real_ids) and flagged / len(real_ids) > MAX_REAL_MISMATCH_RATIO
    if controls:
        flagged = sum(1 for cid in controls if cid not in answers or answers[cid][0] != OK)
        too_many = flagged / len(controls) > MAX_REAL_MISMATCH_RATIO
    trusted = bool(trap_rows) and all(t["잡음"] for t in trap_rows) and not too_many
    rec = {"상태": TRUSTED if trusted else UNTRUSTED, "함정": trap_rows, "미해결": unresolved, "판정 수": counts, "항목 수": len(request)}
    if too_many:  # 회차 끝 리뷰 1 중-6
        rec["까닭"] = (f"바뀌지 않은 항목(대조군) {len(controls)}개" if controls else f"진짜 항목 {len(real_ids)}개") + f" 가운데 {flagged}개를 어긋남이라고 답했습니다 — 거의 모든 항목에 어긋남이라고 하는 대조자는 함정을 잡았어도 읽고 판정한 것으로 믿지 않습니다"
    return rec


def _sha12(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_review:_sha12", _err)
        return ""  # 파일을 못 읽으면 빈 글이다 · 부른 쪽이 판이 없는 것으로 다룬다(승인 사본과 달라 보이는 더 막는 쪽)


def versions(project):
    return {"명세판": _sha12(os.path.join(project, "기계용명세.json")), "원문판": _sha12(os.path.join(project, "사람용명세.md"))}


PENDING = "다시 대조할 줄"  # G6c: 작은 고침(core/small_amend.py)이 바꾼 원문 단위 · 요구 — 대조 기록에 남아 「바뀐 줄만」 다시 대조하게 한다


def pending_ids(rec, kind):
    """대조 기록에 남은 다시 대조할 열쇠(1차 = 원문 단위 번호 · 2차 = 요구 번호) 목록."""
    pend = (rec or {}).get(PENDING) or {}
    got = pend.get("원문" if kind == "1차" else "요구") or []
    return [x for x in got if isinstance(x, str)]


def note_changed(project, old_ver, units, reqs, old_texts):
    """작은 고침 뒤에 부른다: 고치기 전 판(old_ver)과 같은 판이던 대조 기록의 판을 지금으로 옮기고, 바뀐 원문 단위(units) · 요구(reqs)를 「다시 대조할 줄」 로 남긴다.
    고치기 전 글(old_texts)이 든 미해결 항목은 지운다(그 글은 이제 없다 · 새 글은 다시 대조에서 판정). 낡았던 기록(고치기 전에 이미 판이 어긋남)은 건드리지 않는다 → 대조를 한 갈래 목록으로 돌려준다."""
    new_ver, marked = versions(project), []
    for kind, (fname, _) in KINDS.items():
        rec = read_record(project, kind)
        if not rec or rec.get("명세판") != old_ver["명세판"] or rec.get("원문판") != old_ver["원문판"]:
            continue
        pend = rec.get(PENDING) or {}
        rec[PENDING] = {"원문": sorted(set(pend.get("원문") or []) | set(units)), "요구": sorted(set(pend.get("요구") or []) | set(reqs))}
        rec["미해결"] = [u for u in rec.get("미해결") or [] if not any(t and t in str(u.get("원문", "")) for t in old_texts)]
        rec.update(new_ver)
        with open(os.path.join(project, fname), "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
            f.write("\n")
        if pending_ids(rec, kind):
            marked.append(kind)
    return marked


def run_cross(project, kind, changed=False):
    """대조를 돌리고 기록을 쓴다 → (기록, 종료 코드). 판정자를 못 부르면 상태 「판정 못 함」 으로 남긴다.
    changed = 작은 고침이 바꾼 줄(대조 기록의 「다시 대조할 줄」)만 다시 대조한다(G6c · 이전 대조가 믿을 수 있음이던 기록만 · 아니면 ValueError → 전체를 다시 한다)."""
    import judge_run
    with open(os.path.join(project, "원문단위.json"), encoding="utf-8") as f:
        units = json.load(f).get("단위", [])
    with open(os.path.join(project, "기계용명세.json"), encoding="utf-8") as f:
        spec = json.load(f)
    verdicts = KINDS[kind][1]
    old, only = read_record(project, kind), None
    if changed:
        only = set(pending_ids(old, kind))
        if not only:
            raise ValueError(f"{kind} 대조에 바뀐 줄 표시가 없습니다(작은 고침이 남긴 표시가 없거나 이미 다시 대조했습니다). 전체를 다시 대조하려면 --changed 를 빼고 부르십시오")
        if old.get("상태") != TRUSTED:
            raise ValueError(f"이전 {kind} 대조가 「{old.get('상태')}」 이라 바뀐 줄만 다시 해서는 믿을 수 있게 되지 않습니다. 전체를 다시 대조하십시오(--changed 를 빼고 부릅니다)")
    seed, control_ids = uuid.uuid4().hex, None
    if changed:  # G8b: 대조군 — 바뀌지 않은 항목 몇 개를 진짜 항목으로 함께 보낸다(글이 바뀐 항목과 같은 것은 빼고 센다)
        keys, everything = item_keys(kind, units, spec), items_for(kind, units, spec)
        pool = [k for k in dict.fromkeys(keys) if k not in only]
        picked = set(random.Random(seed).sample(pool, min(CONTROLS, len(pool))))
        pair = {True: set(), False: set()}
        for k, it in zip(keys, everything):
            if k in picked or k in only:
                pair[k in picked].add((it["원문"], render(it)))
        only_sent = only | picked
    request, real_ids, traps = build_request(kind, units, spec, seed, only_sent if changed else None)
    if changed:
        control_ids = [r["항목"] for r in request if r["항목"] in real_ids and (r["원문"], r["옮긴 결과"]) in pair[True] - pair[False]]
    sid, maker = str(uuid.uuid4()), judge_run.maker_session(project)
    rec = {"종류": kind, **versions(project), "at": datetime.now().isoformat(timespec="seconds"), "만든 세션": maker, "대조 세션": sid}
    try:
        out = judge_run.call_judge(project, build_prompt(kind, request, verdicts), sid)
        answers = parse_verdicts(out, {r["항목"] for r in request}, verdicts)
        rec.update(evaluate(kind, request, real_ids, traps, answers, control_ids))
    except subprocess.TimeoutExpired as _err:  # 다른 AI 가 시간을 넘기면 실행 안 함과 그 까닭을 적는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_review:run_cross", _err, project)
        rec.update({"상태": NOT_RUN, "까닭": "시간 초과(다른 AI 가 제때 답하지 않았습니다)", "함정": [], "미해결": [], "판정 수": {}, "항목 수": len(request)})
    except (OSError, RuntimeError, ValueError) as e:  # 다른 AI 를 못 부르면 실행 안 함과 그 까닭을 적는다
        rec.update({"상태": NOT_RUN, "까닭": f"다른 AI 를 부르지 못했습니다({e})", "함정": [], "미해결": [], "판정 수": {}, "항목 수": len(request)})
    if changed:  # REQ-H07-239(2026-11-23 판정): 미해결의 원문 칸은 번호 없이 글만 있어, 바뀐 줄에서 나온 미해결에 표지를 남겨 둔다
        changed_texts = {orig for orig, _ in pair[False]}
        for u in rec.get("미해결") or []:
            if u.get("원문") in changed_texts:
                u["바뀐 줄"] = True
    if changed:  # G6c: 바뀐 줄만 본 결과를 이전 기록(믿을 수 있음) 위에 합친다 — 믿을 수 있으면 표시를 지우고, 아니면 이전 기록을 두고 상태만 바꿔 표시를 남긴다
        part = {"항목 수": len(request), "바뀐 줄": sorted(only), "대조군": len(control_ids or [])}
        merged = dict(old)
        merged.update({k: rec[k] for k in ("at", "만든 세션", "대조 세션", "함정", "명세판", "원문판") if k in rec})
        merged["부분 대조"] = part
        if rec["상태"] == TRUSTED:
            merged["상태"] = TRUSTED
            merged["미해결"] = (old.get("미해결") or []) + (rec.get("미해결") or [])
            merged.pop(PENDING, None)
            merged.pop("까닭", None)
        else:
            merged["상태"] = rec["상태"]
            merged["까닭"] = rec.get("까닭") or "바뀐 줄만 다시 대조했으나 함정을 놓쳤거나 판정을 받지 못했습니다"
        rec = merged
    with open(os.path.join(project, KINDS[kind][0]), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return rec, 0 if rec["상태"] == TRUSTED else 1


def read_record(project, kind):
    try:
        with open(os.path.join(project, KINDS[kind][0]), encoding="utf-8") as f:
            rec = json.load(f)
        return rec if isinstance(rec, dict) else None
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_review:read_record", _err, project)
        return None  # 승인 기록을 못 읽으면 None 이다 · 승인되지 않은 것으로 다룬다(더 막는 쪽)


def cross_required(project, spec):
    """대조를 승인의 조건으로 거는 프로젝트인가 — 뜻 분류를 쓰는 명세이거나, 다음 단계 동의를 받았거나, 이미 대조 기록이 있는 프로젝트(좁힌 조건 · limits.md)."""
    return CLASS_KEY in spec or class_required(project) or any(os.path.exists(os.path.join(project, v[0])) for v in KINDS.values())


def unresolved_items(project, kinds):
    """대조 기록에 미해결 항목이 남은 갈래 → [(갈래, 미해결 수, 대조 시각 글)] (회차 끝 리뷰 1 중-6: 미해결이 있으면 승인 말씀이 그 대조 뒤에 사용자께 보인 뒤의 말씀이어야 한다)."""
    out = []
    for kind in kinds:
        rec = read_record(project, kind)
        if rec and rec.get("미해결"):
            out.append((kind, len(rec["미해결"]), str(rec.get("at") or "")))
    return out


def cross_problems(project, kinds=("1차",)):
    """승인 앞 대조 검사 → 문제 글 목록(없으면 빈 목록): 기록 없음 · 낡음 · 믿을 수 없음 · 다른 AI 아님."""
    out, ver = [], versions(project)
    for kind in kinds:
        rec = read_record(project, kind)
        name = f"{kind} 다른 AI 대조"
        if rec is None:
            out.append(f"{name} 기록이 없습니다")
        elif rec.get("명세판") != ver["명세판"] or rec.get("원문판") != ver["원문판"]:
            out.append(f"{name} 기록이 낡았습니다(그 뒤에 명세가 바뀌었습니다)")
        elif pending_ids(rec, kind):  # G6c: 작은 고침이 바꾼 줄만 다시 대조하면 된다(전체를 다시 하지 않는다)
            out.append(f"{name} 에서 작은 고침으로 바뀐 줄 {len(pending_ids(rec, kind))}개를 다시 대조해야 합니다(`spec_pipeline.py cross-check {kind} --changed` 로 바뀐 줄만 다시 합니다)")
        elif rec.get("상태") != TRUSTED:
            out.append(f"{name} 결과가 「{rec.get('상태')}」 입니다" + (f"({rec['까닭']})" if rec.get("까닭") else "(함정을 놓쳤거나 판정을 받지 못했습니다)"))
        elif not rec.get("대조 세션") or rec.get("대조 세션") == rec.get("만든 세션"):
            out.append(f"{name} 가 만든 AI 와 다른 세션이 아닙니다")
    return out


# ==== T3-B039 REQ-H04-05 · 20 — 승인 안 된 목표치 막기 · 지정한 제약이 편집 중 사라지지 않게 ====
NUMBER = re.compile(r"\d+(?:\.\d+)?")
DROPPED = "제약뺌기록.jsonl"


def target_problems(units, spec):
    """확정 요구의 문장 · 조건 · 확인 기준에 든 수치가 그 요구의 원문 줄에 없으면 승인되지 않은 목표치 · 조건이다(REQ-H04-20).
    shortcut: 아라비아 숫자만 본다(「세 번」 「열 개」 같은 글자 수 · 수 아닌 조건 문장은 못 잡는다), 고칠 때 = 실제 놓침이 나올 때."""
    unit_map = {u["id"]: u["글"] for u in units}
    out = []
    for r in spec.get("요구", []):
        if r.get("상태") != "확정":
            continue
        src = " ".join(unit_map.get(x, "") for x in (r.get("원문") or []))
        mine = " ".join(str(r.get(c, "")) for c in ("문장", "조건", "확인 기준"))
        extra = sorted(set(NUMBER.findall(mine)) - set(NUMBER.findall(src)))
        if extra:
            out.append(f"확정 요구 {r.get('id')} 에 원문 줄에 없는 수치({', '.join(extra)})가 들어 있어 승인되지 않은 목표치 · 조건으로 봅니다(사용자가 정하지 않은 수치는 확정 요구에 쓰지 않습니다)")
    return out


MEANING_MAX = 12  # G12e: 한 번에 작은 AI 에게 묻는 확정 요구의 상한(넘으면 앞쪽만 · 비용)


# shortcut: 원문 줄과 요구 글만 견주고(사용자가 따로 한 말씀 · 앞뒤 줄은 보지 않음) 작은 AI 가 못 가르면 숫자 검사(target_problems)로만 남는다 · 작은 고침(small_amend)의 길에는 아직 이 대조가 없다, 고칠 때 = 놓친 조건이 나올 때
def target_meaning_problems(project, units, spec):
    """G12e REQ-H04-20: 숫자가 없는 조건 · 목표치까지 뜻으로 본다 — 확정 요구의 문장 · 조건 · 확인 기준이 원문 줄에 없는 조건을 더했는지 작은 AI 가 가른다 → 문제 글 목록(숫자로 이미 잡힌 요구는 거르지 않아도 같은 글이 겹치지 않게 뺀다)."""
    unit_map = {u["id"]: u["글"] for u in units}
    todo = []
    for r in spec.get("요구", []):
        if r.get("상태") != "확정":
            continue
        src = " ".join(unit_map.get(x, "") for x in (r.get("원문") or []))
        mine = " ".join(str(r.get(c, "")) for c in ("문장", "조건", "확인 기준"))
        if src.strip() and not (set(NUMBER.findall(mine)) - set(NUMBER.findall(src))):
            todo.append((r.get("id"), f"원문: {src[:500]} / 요구: {mine[:500]}"))
    todo = todo[:MEANING_MAX]
    if not todo:
        return []
    import word_match
    got = word_match.verify_texts(project, "unapproved", [t for _, t in todo])
    return [f"확정 요구 {rid} 에 원문 줄에 없는 목표치 · 조건이 더해진 것으로 읽힙니다(작은 AI 가 뜻으로 가렸습니다 · 사용자가 정하지 않은 조건은 확정 요구에 쓰지 않습니다)" for (rid, _), r in zip(todo, got) if r.status == "ok"]


def constraint_texts(units, spec):
    """뜻 분류가 제약인 원문 줄의 글 목록(승인 때 승인.json 에 남기는 값)."""
    unit_map = {u["id"]: u["글"] for u in units}
    return sorted({unit_map[r["원문"]] for r in spec.get(CLASS_KEY) or [] if isinstance(r, dict) and r.get("분류") == "제약" and r.get("원문") in unit_map})


def dropped_constraints(project):
    path = os.path.join(project, DROPPED)
    try:
        with open(path, encoding="utf-8") as f:
            return {json.loads(line)["글"] for line in f if line.strip()}
    except (OSError, ValueError, KeyError) as _err:  # 기록을 못 읽으면 본 글이 없는 것으로 보고 다시 본다(더 엄격)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_review:dropped_constraints", _err, project)
        return set()


def constraint_problems(project, units, spec, approved):
    """승인 때 제약이던 줄(approved)이 지금도 원문에 있고 제약으로 갈라져 있는지 본다 → 문제 글 목록. 사용자가 빼라고 한 줄(제약뺌기록.jsonl)은 본다."""
    if not approved:
        return []
    now = set(constraint_texts(units, spec))
    gone = dropped_constraints(project)
    return [f"승인된 제약 「{t[:40]}」 이 지금 명세에서 사라졌거나 제약이 아닌 것으로 바뀌었습니다(사용자가 빼라고 하신 말씀이 있을 때만 drop-constraint 로 뺍니다)" for t in approved if t not in now and t not in gone]


# shortcut: 원문 줄이 사람용명세.md 에 그대로(끝 공백만 달리) 남아 있는지와 뜻 분류가 제약으로 남아 있는지만 본다(제약 줄의 글이 같은 채 뜻만 바뀐 고침은 못 가린다 · 글자를 고치는 amend 는 승인 때 제약 목록도 함께 고쳐 오탐이 아니다), 고칠 때 = 뜻 바꿈을 놓친 일이 실제로 나올 때
def live_constraint_problems(project):
    """파일만 읽어(승인 · 원문 단위 · 기계용 명세 · 사람용 명세) 승인 때 제약이던 줄이 지금 사라졌는지 본다 → 문제 글 목록(REQ-H04-05).
    check 를 부르지 않아도 저장할 때 · 단계를 옮길 때 · 개발 준비 때 같은 대조가 돌게 한다. 파일을 못 읽거나 승인된 제약이 없으면 빈 목록(막지 않는다)."""
    def load(name):
        with open(os.path.join(project, name), encoding="utf-8") as f:
            return json.load(f)
    try:
        approved = (load("승인.json").get("기계용명세") or {}).get("제약")
        if not approved:
            return []
        units, spec = load("원문단위.json").get("단위", []), load("기계용명세.json")
        out = constraint_problems(project, units, spec, approved)
        path = os.path.join(project, "사람용명세.md")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                lines = {x.rstrip() for x in f.read().splitlines()}
            gone = dropped_constraints(project)
            out += [f"승인된 제약 「{t[:40]}」 줄이 사람용 명세에서 지워졌거나 바뀌었습니다(사용자가 빼라고 하신 말씀이 있을 때만 drop-constraint 로 뺍니다)" for t in approved if t not in lines and t not in gone]
        return out
    except (OSError, ValueError, AttributeError, TypeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_review:live_constraint_problems", _err, project)
        return []  # 제약 줄을 읽지 못하면 이 점검만 빈 목록이다 · 다른 점검은 그대로 돈다
