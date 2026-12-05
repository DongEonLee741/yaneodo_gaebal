"""3회차 E2 T3-B046 REQ-H05-42 · 43 · 44 · 49 · 50 · 51 · 52 — 기계용 명세 결과를 사용자에게 보이는 글(기본 계층)과 상세 계층, 중요한 부분 고르기, 두 명세가 어긋났을 때의 칸.

기본 계층 = 사용자보고.md (check 가 매번 다시 씀): 형식 검사 · 뜻 확인 · 찾은 문제 · 확인이 필요한 곳 · 사용자가 고른 중요한 부분 · 중요한 부분 후보 · 전체 결과 칸.
  확인이 필요한 곳에는 코드가 잡은 것 · 두 AI 가 엇갈린 것 · 판단이 남는 것만 오르고(갈래마다 CAP 줄까지, 넘치면 「외 n건」과 상세 보고서 이름), 무작위로 뽑은 줄이나 원문 전체는 싣지 않는다.
상세 계층 = 변환검증보고서.md · 원문추적표.csv · 뜻분류표.csv · 대조기록.json 들(전체 결과 칸이 이름을 알린다).
중요한 부분은 빈칸으로 묻지 않고 후보(처음 목적과 관련된 곳 · 꼭 막아야 할 일 · AI 가 해석해 옮긴 곳)를 먼저 보이며, 사용자가 고른 것은 spec_pipeline.py pick 이 말씀과 함께 중요한부분.jsonl 에 남긴다.
이 파일은 spec_pipeline 을 불러오지 않는다(spec_pipeline 이 이 파일을 불러온다).
"""
import json
import os
import re
from datetime import datetime

import spec_review

REPORT = "사용자보고.md"
PICKS = "중요한부분.jsonl"
CAP = 15
CODE, AI_SPLIT, LEFT = "코드가 잡은 것", "두 AI 가 엇갈린 것", "판단이 남는 것"
DETAIL = "변환검증보고서.md"
NONE = "없음"
NOT_WRITTEN = "적지 않음"
CONFLICT_CELLS = ("지금 정해진 것", "바꾸자는 것", "까닭", "달라지는 점")
CONFLICT_ARGS = {"지금 정해진 것": "now", "바꾸자는 것": "propose", "까닭": "why", "달라지는 점": "change"}


def read_picks(project):
    try:
        with open(os.path.join(project, PICKS), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_report:read_picks", _err, project)
        return []  # 고른 기록을 못 읽으면 빈 목록이다 · 이 함수는 보고서 글에 줄을 모으는 읽기 전용이다


def target_text(units, spec, target):
    """고를 수 있는 대상(원문 줄 번호 U-n 또는 요구 번호 REQ-n)의 글, 없는 번호면 None."""
    for u in units:
        if u["id"] == target:
            return u["글"]
    for r in spec.get("요구", []):
        if r.get("id") == target:
            return r.get("문장", "")
    return None


def add_pick(project, target, text, record):
    with open(os.path.join(project, PICKS), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"대상": target, "글": text, "기록": record, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def conflict_line(c):
    return f"{c['id']}({c['요구']}) {c['내용']}"


def conflict_lines(c):
    """두 명세가 어긋났을 때의 글(REQ-H05-52): 지금 정해진 것 · 바꾸자는 것 · 까닭 · 달라지는 점 · 상태. 안 적은 칸은 「적지 않음」으로 드러낸다."""
    out = [f"  {c['id']} · {c['요구']} · {c['내용']}"]
    if c.get("종류"):
        out.append(f"    갈래: {c['종류']}")
    out += [f"    {name}: {(c.get(name) or '').strip() or NOT_WRITTEN}" for name in CONFLICT_CELLS]
    out.append("    상태: " + ("풀리지 않음" if c.get("풂") is None else f"풀림(말씀: {c['풂']['기록']})"))
    return out


def flagged(project, spec, bad, open_conflicts):
    """확인이 필요한 곳 → [(갈래, 글)]: 코드가 잡은 것 · 두 AI 가 엇갈린 것 · 판단이 남는 것."""
    out = [(CODE, re.sub(r"^-\s*", "", m)) for m in bad] + [(CODE, f"부딪힘 {conflict_line(c)}") for c in open_conflicts]
    for kind in spec_review.KINDS:
        rec = spec_review.read_record(project, kind)
        if not rec:
            continue
        if rec.get("상태") != spec_review.TRUSTED:
            out.append((CODE, f"{kind} 다른 AI 대조가 「{rec.get('상태')}」 입니다(" + ("판정을 받지 못했습니다 — " + str(rec.get("까닭") or "다른 AI 의 답을 읽지 못했습니다") if rec.get("상태") == spec_review.NOT_RUN else "함정을 놓쳤거나 판정을 받지 못했습니다") + ")"))
        for m in rec.get("미해결") or []:
            out.append((AI_SPLIT, f"{kind} 대조 {m.get('판정')}: 「{str(m.get('원문'))[:50]}」" + (f" — {m['까닭']}" if m.get("까닭") else "")))
    for r in spec.get("요구", []):
        left, state = str(r.get("판단이 남는 것") or "").strip(), r.get("상태")
        if state != "제외" and left and left != NONE:
            out.append((LEFT, f"{r.get('id')}: {left}"))
        elif state in ("확인 필요", "미결정·보류"):
            out.append((LEFT, f"{r.get('id')}: 상태가 「{state}」 입니다"))
    return out


def meaning_check(project):
    """뜻 확인 칸: 다른 AI 대조(1차 · 2차)가 어떻게 되었는지."""
    parts = []
    for kind in spec_review.KINDS:
        rec = spec_review.read_record(project, kind)
        parts.append(f"{kind} 다른 AI 대조 " + (f"{rec.get('상태')}(미해결 {len(rec.get('미해결') or [])}건)" if rec else "아직 안 함"))
    return " · ".join(parts)


def goal_words(project):
    """구상요약.md 의 「사용자 목표」 글에서 두 글자 이상 낱말(없으면 빈 집합)."""
    try:
        with open(os.path.join(project, "구상요약.md"), encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as _err:  # 구상요약을 못 읽으면 항목이 없는 것으로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spec_report:goal_words", _err, project)
        return set()
    m = re.search(r"^##\s*사용자 목표\s*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    return set(re.findall(r"[가-힣A-Za-z0-9]{2,}", re.sub(r"〔[^〕]*〕", "", m.group(1)))) if m else set()


# shortcut: 처음 목적 후보는 구상요약.md 의 사용자 목표 낱말이 요구 문장에 있는지로만 가림(뜻이 같아도 낱말이 다르면 놓침), 고칠 때 = 후보가 사용자에게 맞지 않았다는 말씀이 나올 때
def candidates(project, units, spec, picked):
    """중요한 부분 후보(AI 가 먼저 말함 · REQ-H05-50) → {갈래: [글]}. 이미 고른 대상은 뺀다."""
    unit_map = {u["id"]: u["글"] for u in units}
    words = goal_words(project)
    reqs = [r for r in spec.get("요구", []) if r.get("id") not in picked]
    must = [f"{r['원문']}: {unit_map.get(r['원문'], '')}" for r in spec.get(spec_review.CLASS_KEY) or []
            if isinstance(r, dict) and r.get("분류") in ("중요 오류", "제약") and r.get("원문") not in picked]
    return {"처음 목적과 관련된 곳": [f"{r.get('id')}: {r.get('문장')}" for r in reqs if words and any(w in str(r.get("문장", "")) for w in words)],
            "꼭 막아야 할 일": must,
            "AI 가 해석해 옮긴 곳": [f"{r.get('id')}: {r.get('문장')}" for r in reqs if r.get("기준 출처") == "결정 문장에서 직접"]}


def capped(items, detail=DETAIL):
    """상한(CAP)까지만 보이고 나머지는 「외 n건」 한 줄로 상세 보고서를 가리킨다."""
    lines = list(items[:CAP])
    if len(items) > CAP:
        lines.append(f"- 외 {len(items) - CAP}건은 {detail} 에 있습니다")
    return lines


def render(project, units, spec, bad, open_conflicts, ok, detail_files):
    """사용자에게 보이는 기본 계층 글(사용자보고.md 의 본문)."""
    found = flagged(project, spec, bad, open_conflicts)
    picks = read_picks(project)
    picked = {p["대상"] for p in picks}
    lines = ["# 기계용 명세 결과 (기본 보고)", "",
             "형식 검사: " + ("통과" if ok else f"문제 {len(bad)}건"),
             f"뜻 확인: {meaning_check(project)} (요구 한 줄이 한 뜻인지는 사람 · AI 가 봅니다)",
             "찾은 문제: " + (NONE if not found else f"{len(found)}건(아래 「확인이 필요한 곳」)"),
             "확인이 필요한 곳:"]
    shown = []
    for cat in (CODE, AI_SPLIT, LEFT):
        items = [f"- [{cat}] {m}" for c, m in found if c == cat]
        shown += capped(items)
    lines += shown or [NONE]
    lines.append("사용자가 고른 중요한 부분:")
    lines += [f"- {p['대상']} 「{p['글']}」 〔말씀: {p['기록']}〕" for p in picks] or [NONE + " (아직 고르지 않으셨습니다)"]
    lines.append("중요한 부분 후보: AI 가 먼저 말씀드립니다 · 고르시거나 더해 주십시오")
    for label, items in candidates(project, units, spec, picked).items():
        lines.append(f"- {label}: " + (" / ".join(items[:CAP]) + (f" 외 {len(items) - CAP}건" if len(items) > CAP else "") if items else NONE))
    lines.append("전체 결과: " + " · ".join(detail_files) + " (상세 계층 — 위 칸에 없는 것까지 모두 있습니다)")
    return "\n".join(lines) + "\n"
