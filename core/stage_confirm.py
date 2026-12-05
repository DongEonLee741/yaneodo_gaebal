"""H3 — 단계를 넘어가는 순간(확정 지점)의 확인 항목 모음.

답마다 검사하지 않고, 사용자가 다음 단계로 넘어가자고 하는 순간에 그 단계에서 AI 가 정한 것과 비어 있는 곳을 한 번에 본다.
부르는 곳 = core/stage.py(result_problems → problems · cmd_status → show · cmd_next → shown_problems) · core/idea_check.py status(구상 요약을 보인 때 지문을 남김).
확인 항목은 CHECKS 표 한 곳에 모은다: 항목이 늘면 표의 줄만 늘어난다. 막힘은 모두 AI 가 문서나 기록을 고치면 풀린다 — 사용자가 풀어야 하는 막힘은 둘뿐이다(요구가 사용자 결정으로 정한 것):
  ① 구상 요약이 사용자께 보인 뒤에 바뀌면 바뀐 요약을 다시 보이고 새 말씀을 받는다(REQ-H03-104) ② 확인하지 못한 항목을 그대로 넘어갈지(REQ-H08-38).
「확정 전에 확인하실 것」(preview)은 코드가 기록에서 채운 몇 줄이고, 내용이 알맞은지는 사용자가 본다(낱말로 판정하지 않는다). 작은 AI 판정은 부르지 않는다.
보임 기록 = 단계확인기록.jsonl(이 모듈만 씀 · core/protect_guard.py 가 AI 의 손을 막음). 그 단계에 AI 가 정한 것이 있으면 보인 뒤의 새 말씀이 있어야 넘어간다.
시험 = adapters/claude-code/test_final_h3.py. 한계 = 제작 기록.
"""
import difflib
import hashlib
import json
import os
import re
from datetime import datetime
from types import SimpleNamespace

import spoken_log

SHOWN_FILE = "단계확인기록.jsonl"
LOG_FILE = "단계기록.jsonl"  # core/stage.py 의 LOG_FILE 과 같은 이름(stage 가 이 모듈을 불러 쓰므로 거꾸로 부르지 않는다)
SUMMARY_FILE = "구상요약.md"
SHOW_MAX = 5
TRIM = " \t—–·|/,"
CONFIRM_SECTION = re.compile(r"^##\s+사용자 확인\s*$")


def _jsonl(project, name):
    out = []
    try:
        with open(os.path.join(project, name), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("stage_confirm:_jsonl", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
                if isinstance(row, dict):
                    out.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage_confirm:_jsonl", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다
    return out


def _text(project, name):
    try:
        with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
            return f.read().replace("\r\n", "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage_confirm:_text", _err, project)
        return None  # 문서를 못 읽으면 None 이다 · 부른 쪽이 문서가 없는 것으로 다룬다


def _now():
    return datetime.now().isoformat(timespec="seconds")


class Ctx:
    """확인에 쓰는 기록을 한 번만 읽어 둔 묶음. since = 지난 단계 이동의 시각(그 뒤의 기록이 「이 단계에서」 생긴 것)."""

    def __init__(self, project, stage):
        self.project = project
        self.stage = stage
        moves = [str(r.get("at") or "") for r in _jsonl(project, LOG_FILE)]
        self.since = max(moves, default="")

    def mine(self, name):
        """기록 파일의 줄 가운데 이 단계에서 생긴 것(시각이 지난 이동 이후 · 시각이 없는 줄은 뺌)."""
        return [r for r in _jsonl(self.project, name) if str(r.get("at") or "") >= self.since and r.get("at")]


def _cap(items):
    """목록을 다섯 개까지만 보이고 나머지는 「외 n개」 로 센다."""
    shown = " · ".join(items[:SHOW_MAX])
    return shown + (f" 외 {len(items) - SHOW_MAX}개" if len(items) > SHOW_MAX else "")


# ── 이 단계에서 일어난 일을 모으는 곳(보임 · 확인 모두가 씀) ──────────────────────────────────

def decided_items(ctx):
    """기술결정기록의 「AI 가 정함」 줄(REQ-H01-20 · 45). shortcut: 기술 결정을 tech-decide 로 남긴 것만 잡고, 기록 없이 정한 것은 못 잡음, 고칠 때 = 기록 없이 정한 기술 결정이 실제로 나올 때."""
    import tech_decision
    out = []
    for e in tech_decision.log_entries(ctx.project):
        if e.get("구분") == tech_decision.AI_DECIDES and e.get("상태") == "정함" and str(e.get("at") or "") >= ctx.since and e.get("at"):
            out.append(str(e.get("이름")) + (f" — {e.get('값')}" if e.get("값") else ""))
    return out


def carried_items(ctx):
    """승인을 이어 둔 고침(REQ-H07-221 · 작은고침기록의 「이어진 고침 반영」)."""
    return [f"{r.get('대상', '')} 승인 뒤의 고침 — {str(r.get('고친 곳') or '')[:50]}" for r in ctx.mine("작은고침기록.jsonl") if r.get("종류") == "이어진 고침 반영"]


def blocked_items(ctx):
    """작업 범위에 막혀 고치지 않고 적어 둔 문제(REQ-H07-214 · 범위밖발견.jsonl). shortcut: 이 기록이 막힘과 AI 가 고른 풀이를 함께 남기는 유일한 기록이다 — 다른 관문의 막힘은 기록이 없어 못 모음, 고칠 때 = 다른 관문의 막힘도 기록을 남기게 될 때."""
    return [f"{str(r.get('문제') or '')[:40]}(작업 {r.get('작업') or '-'} · 고치지 않고 적어 둠)" for r in ctx.mine("범위밖발견.jsonl")]


def part_items(ctx):
    """새 부품과 확인 결과(REQ-S3-10 · 새부품확인.jsonl)."""
    out = []
    for r in ctx.mine("새부품확인.jsonl"):
        if r.get("결과") in ("있음", "허락"):
            risk = r.get("위험") or []
            out.append(f"{r.get('이름')}({'사용자가 허락하심' if r.get('결과') == '허락' else ('알려진 위험 %d건' % len(risk) if risk else '실제로 있고 알려진 위험 없음')})")
    return out


def structure_items(ctx):
    """구조 알림(REQ-H07-102 · 구조점검기록.jsonl): 찾은 곳 수와 사용자께 알렸다는 기록 수. shortcut: told 기록만 봄 — AI 가 알리지 않고 적을 수 있음, 고칠 때 = 알리지 않고 적은 일이 실제로 나올 때."""
    rows = ctx.mine("구조점검기록.jsonl")
    found = [r for r in rows if r.get("findings")]
    if not found:
        return []
    told = sum(1 for r in rows if r.get("told"))
    return [f"구조를 다듬을 곳 {len(found[-1]['findings'])}곳(사용자께 알렸다는 기록 {told}번)"]


def unverified(project):
    """확인불가 기록 가운데 환경을 못 만든 항목 → [(요구, 까닭, 검증 계획의 결과 글)] (통과 · 완료는 뺌)."""
    import progress
    import rework
    import unverifiable
    last = {}
    for r in rework.read(project, unverifiable.FILE):
        last[r.get("요구")] = r
    plan = {}
    try:
        import spec_pipeline
        path = os.path.join(project, progress.PLAN)
        for p in (spec_pipeline.read_csv_rows(path) if os.path.exists(path) else []):
            plan[(p.get("요구 번호") or "").strip()] = p.get("결과") or ""
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass  # 작업 계획 표를 못 읽으면 요구별 결과 칸이 비어 보인다 · 보임 글의 한 줄만 영향을 받는다
    out = []
    for req, r in last.items():
        if r.get("환경 만듦"):
            continue
        res = plan.get(req, "")
        if progress.result_kind(res) != "통과":
            out.append((req, str(r.get("까닭") or ""), res))
    return out


def design_diff(ctx):
    """승인한 문서에서 달라진 곳(REQ-H01-26). 설계 계획 = 승인본 사본과 글 비교 · 작업 계획 = 승인본 장부와 구조 칸 비교. shortcut: 차이 목록만 보임 — 바뀐 줄의 관련 결정이 결정 색인과 같은 상태인지는 색인 도구가 없어 못 봄, 고칠 때 = 결정 색인 도구가 생길 때."""
    import spec_pipeline as sp
    label = {"설계 계획": "설계계획", "작업 계획": sp.PLAN_TARGET}.get(ctx.stage)
    if not label:
        return []
    try:
        entry = sp.load_approvals(SimpleNamespace(project=ctx.project)).get(label) or {}
        ver = entry.get("승인한 판") or entry.get("판")
        kept = sp.kept_copy_path(ctx.project, label, ver) if ver else None
        if not kept or not os.path.isfile(kept):
            return []
        if label == sp.PLAN_TARGET:
            cur = os.path.join(ctx.project, sp.LEDGER_FILE)
            if not os.path.isfile(cur):
                return []
            changed, added, deleted, lost = sp.plan_changes(sp.read_csv_rows(kept), sp.read_csv_rows(cur))
            return [] if not (changed or added or deleted or lost) else [x for x in sp.plan_lines(changed, added, deleted, lost)]
        old, new = _text(os.path.dirname(kept), os.path.basename(kept)), _text(ctx.project, "설계계획.md")
        if old is None or new is None or old == new:
            return []
        lines = [d[1:].strip() for d in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0) if d[:1] in "+-" and d[:3] not in ("+++", "---") and d[1:].strip()]
        return [f"설계 계획 {len(lines)}줄이 달라짐: " + _cap([x[:40] for x in lines])]
    except Exception as _err:  # 비교가 깨져도 단계 옮기기는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


# ── 확정 전에 확인하실 것(사용자께 보이는 글) ─────────────────────────────────────────────────

def lists(project, stage):
    ctx = Ctx(project, stage)
    mine = decided_items(ctx) + [f"승인 뒤 고침 「{x}」" for x in carried_items(ctx)] + blocked_items(ctx)
    return {"정함": decided_items(ctx), "이어짐": carried_items(ctx), "막힘": blocked_items(ctx), "부품": part_items(ctx), "구조": structure_items(ctx),
            "확인못함": [f"{q}({why or '까닭 없음'})" + (" — 넘어가기로 하심" if "넘어감" in res else " — 아직 정하지 않으심") for q, why, res in (unverified(project) if stage == "검증" else [])],
            "달라짐": design_diff(ctx), "모두": mine, "늘림": waiting_expansions(project),
            "환경": _env_text(project) if stage == "검증" else ""}


def waiting_expansions(project):
    """아직 사용자가 정하지 않은 늘림(expansion.py 의 대기) → [「번호번 항목」]. REQ-H02-12: 정하시기 전에는 진행하지 않는 것을 단계를 넘기는 자리에서도 보인다."""
    try:
        import expansion
        return [f"{r['번호']}번 「{r.get('항목')}」" for r in expansion.read(project) if r.get("상태") == "대기"]
    except Exception as _err:  # 늘림 기록이 깨져도 단계 옮기기는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


def _env_text(project):
    try:
        real, fake = env_counts(project)
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""  # 환경 센 값을 못 얻으면 빈 글을 돌려주어 「실제 환경 · 흉내 낸 환경」 줄만 빠진다 · 보임 글의 한 줄이다
    return f"통과 {real + fake}건 가운데 실제 환경 {real}건 · 흉내 낸 환경 {fake}건" if real + fake else ""


def preview(project, stage):
    """다음 단계로 넘어가도 되는지 여쭙는 자리에 붙일 「확정 전에 확인하실 것」(머리 한 줄 + 번호 다섯 줄 안쪽 · 보일 것이 하나도 없으면 빈 글). 사용자가 답해야 하는 질문을 새로 만들지 않는다."""
    d = lists(project, stage)
    lines = []
    if d["모두"]:
        lines.append(f"{len(lines) + 1}. 이 단계에서 제가 정한 것 {len(d['모두'])}개: {_cap(d['모두'])} — 바꾸고 싶은 것만 말씀해 주세요.")
    if d["확인못함"]:
        lines.append(f"{len(lines) + 1}. 확인하지 못하고 넘어가는 것 {len(d['확인못함'])}개와 까닭: {_cap(d['확인못함'])}")
    if d["부품"]:
        lines.append(f"{len(lines) + 1}. 새로 쓰게 된 부품 {len(d['부품'])}개와 확인 결과: {_cap(d['부품'])}")
    if d["달라짐"]:
        lines.append(f"{len(lines) + 1}. 앞서 승인하신 문서에서 달라진 곳: {_cap(d['달라짐'])}")
    if d["구조"]:
        lines.append(f"{len(lines) + 1}. 구조: {_cap(d['구조'])}")
    if d["늘림"]:
        lines.append(f"{len(lines) + 1}. 아직 정하지 않은 늘림 {len(d['늘림'])}개: {_cap(d['늘림'])} — 정하시기 전에는 진행하지 않습니다(`expansion.py notes <번호>` 의 글을 보이고 여쭙습니다).")
    if d["환경"]:
        lines.append(f"{len(lines) + 1}. 확인한 요구의 환경: {d['환경']} — 흉내 낸 환경의 확인은 실제로 쓰시는 환경에서 확인한 것이 아닙니다.")
    return "\n".join([f"확정 전에 확인하실 것 — {stage} 를 마치며"] + lines) if lines else ""


def summary_fp(project):
    """구상 요약의 지문(「사용자 확인」 칸은 사용자가 답한 뒤 AI 가 적는 칸이라 뺌 · 공백 차이는 무시)."""
    text = _text(project, SUMMARY_FILE)
    if text is None:
        return ""
    keep, skip = [], False
    for line in text.splitlines():
        if re.match(r"^#{1,2}\s", line):
            skip = bool(CONFIRM_SECTION.match(line))
        if not skip:
            keep.append(re.sub(r"\s+", "", line))
    return hashlib.sha256("\n".join(x for x in keep if x).encode("utf-8")).hexdigest()[:12]


def show(project, stage, quiet=False):
    """보인 것을 단계확인기록.jsonl 에 남기고 그 글을 돌려준다(보일 것이 없고 구상 요약도 없으면 남기지 않음). quiet = 남기기만 하고 글은 돌려주지 않음(idea_check status 가 자기 글을 따로 보임)."""
    text = preview(project, stage)
    fp = summary_fp(project) if stage == "구상" else ""
    if text or fp:
        digest = hashlib.sha256((text + "|" + fp).encode("utf-8")).hexdigest()[:12]
        try:
            with open(os.path.join(project, SHOWN_FILE), "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"종류": "보임", "단계": stage, "지문": digest, "요약지문": fp, "말씀": spoken_log.latest_n(project), "at": _now()}, ensure_ascii=False) + "\n")
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("stage_confirm:show", _err, project)
            pass  # 보임 기록을 못 쓰면 「보였다」 는 줄이 남지 않아 다음에 다시 보인다(더 보이는 쪽)
    return "" if quiet else text


def shown_problems(project, stage, n):
    """next 가 옮기기 직전에 부른다: 이 단계에 AI 가 정한 것이 있으면(또는 구상 요약이 보인 뒤 바뀌었으면) 그것을 보인 기록이 있고, 넘어가자는 말씀 n 이 그 보임 뒤의 새 말씀이어야 한다.
    아직 보이지 않았으면 지금 보인 것으로 기록하고 그 글을 함께 돌려준다 — 사용자께 보이고 여쭙고 새로 받은 말씀으로 다시 부르면 넘어간다."""
    ctx = Ctx(project, stage)
    text = preview(project, stage)
    fp = summary_fp(project) if stage == "구상" else ""
    seen = [r for r in _jsonl(project, SHOWN_FILE) if r.get("단계") == stage and str(r.get("at") or "") >= ctx.since]
    changed = bool(fp) and any(r.get("요약지문") and r.get("요약지문") != fp for r in seen)
    if not (decided_items(ctx) or carried_items(ctx) or changed):
        return []
    digest = hashlib.sha256((text + "|" + fp).encode("utf-8")).hexdigest()[:12]
    match = [r for r in seen if r.get("지문") == digest]
    why = ("구상 요약이 사용자께 보인 뒤에 바뀌었습니다. 바뀐 요약을 사용자께 다시 쉬운 말로 보이고 " if changed else "이 단계에서 AI 가 정한 것을 사용자께 아직 보이지 않았습니다. 아래 글을 사용자께 보이고 ")
    if not match:
        show(project, stage, quiet=True)  # 지금 보인 것으로 남긴다 — 이 뒤에 하신 말씀부터 넘어가기로 받는다
        return [why + "넘어가도 되는지 여쭙습니다(이 부름이 지금 글을 보인 것으로 기록했습니다 · 보인 뒤에 새로 하신 말씀을 그대로 적어 다시 부르면 넘어갑니다):\n" + (text or "(보일 항목 없음 — 구상 요약만 다시 보입니다)")]
    if n <= max(int(r.get("말씀") or 0) for r in match):
        return [why + "넘어가도 되는지 다시 여쭙습니다 — 그 말씀은 글을 보이기 전에 하신 것이라 넘어가는 동의로 받지 않습니다(사용자께 보인 뒤에 새로 하신 말씀이 필요합니다):\n" + (text or "(구상 요약)")]
    return []


# ── 막는 확인(AI 가 파일이나 기록을 고치면 풀림) ────────────────────────────────────────────

# shortcut: 고른 주제는 고른 말씀 안에 주제 이름이 글자 그대로 나오는지로만 읽음(「기능」 같은 흔한 낱말이 지나가듯 나온 것도 고른 것으로 셈 · 작은 AI 로 읽지 않음), 결과가 「미정」 인 것만 막음 — 고칠 때 = 고른 주제 읽기를 말씀 판정으로 바꿀 때
# 넘김-2 (REQ-H03-96): 구상에서 사람용 명세로 넘어갈 때 고른 말씀에서 읽은 주제마다 결과가 미정이 아님
def picked_topics(ctx):
    if ctx.stage != "구상":
        return []
    import idea_check
    import idea_confirm
    summary = _text(ctx.project, SUMMARY_FILE)
    if summary is None:
        return []
    picked = next((line for line in idea_check._sections(summary).get("논의 주제", []) if line.startswith("고른 말씀")), "")
    by_n = {r["n"]: r["text"] for r in spoken_log.read(ctx.project)}
    said = " ".join(by_n.get(int(x), "") for x in idea_check.SPOKEN_LINK.findall(picked))
    out = []
    for cells in idea_confirm.topic_rows(summary):
        if cells[0] in said and cells[2] == "미정" and "나중에" not in " ".join(cells):
            out.append(f"구상요약.md 「논의 주제」 표의 「{cells[0]}」 은 사용자가 고르신 주제인데 결과가 아직 「미정」 입니다 — 논의가 끝났으면 결과를 논의함 · 맡김 가운데 하나로 고치고, "
                       "논의하지 않았으면 사용자께 쉬운 말로 논의한 뒤 고칩니다(사용자가 나중에 정하기로 하셨으면 「나중에 정하기로 하심 〔말씀 N〕」 을 줄에 적습니다)")
    return out


# shortcut: 새 부품 이름이 승인한 설계 계획이나 기술 결정 기록의 글에 들어 있는지만 봄(별칭 · 같은 부품의 다른 이름은 놓침 · 설치 명령과 의존 목록 파일로 들어온 것만 앎), 고칠 때 = 놓친 부품이 실제로 나올 때
# 넘김-3 일부 (REQ-H01-20 · S3-10): 이 단계에 더한 새 부품마다 기술 결정 기록(또는 승인한 설계)에 줄이 있음
def part_decisions(ctx):
    import result_compare
    text = result_compare.approved_tech_text(ctx.project)
    out = []
    for r in ctx.mine("새부품확인.jsonl"):
        name = str(r.get("이름") or "")
        if r.get("결과") == "있음" and name and (text is None or name.lower().replace("_", "-") not in text):
            out.append(f"새 부품 「{name}」 을 쓰는데 기술 결정 기록(기술결정기록.jsonl)에도 승인한 설계 계획에도 이름이 없습니다 — `python <프레임워크 폴더>/core/spec_pipeline.py tech-decide --name \"{name}\" --area <없음|영향 영역> --why \"<까닭>\"` "
                       "으로 같은 기준(다섯 영역에 해당하는지)을 거쳐 남깁니다(영역에 해당하면 사용자께 여쭙고 승인 말씀을 받습니다)")
    return out


SKIP_RECORD = re.compile(r"^확인 못 한 채 넘어감 · (.*?) · \d{4}-\d\d-\d\dT[\d:]+", re.S)


# 넘김-5 (REQ-H08-38): 검증을 떠날 때 확인불가 항목마다 사용자의 넘어감 말씀이 있음. 확인불가로 남기고 아직 넘어가기로 하지 않은 항목은 사용자께 짚어 여쭙는 막힘(요구가 사용자 결정으로 정함)
def unverified_confirm(ctx):
    if ctx.stage != "검증":
        return []
    import progress
    out = []
    has_log = os.path.exists(os.path.join(ctx.project, spoken_log.LOG_NAME))
    for req, why, res in unverified(ctx.project):
        if progress.result_kind(res) != "넘어감":
            out.append(f"확인하지 못한 항목 {req}({why or '까닭 없음'}) 을 아직 넘어가기로 하지 않으셨습니다 — 사용자께 이 항목과 까닭을 쉬운 말로 짚어 그대로 넘어가도 되는지 여쭙고, 넘어가기로 하신 말씀을 "
                       f"`python <프레임워크 폴더>/core/progress.py skip {req} --record \"<말씀>\"` 으로 남깁니다(이 항목만은 사용자만 풀 수 있습니다)")
            continue
        m = SKIP_RECORD.match(res.strip())
        if has_log and (not m or not spoken_log.find_labeled_whole(ctx.project, m.group(1))):
            out.append(f"확인하지 못한 항목 {req} 의 「넘어감」 에 적힌 말씀이 말씀기록.jsonl 에 없습니다 — 사용자께 다시 여쭙고 받은 말씀을 그대로 `progress.py skip {req} --record \"<말씀>\"` 으로 남깁니다")
    return out


# 넘김-4 일부 (REQ-H01-02): 결정 기록 줄마다 상태 · 계기(근거) 칸이 비어 있지 않음. 칸 묶음 〔…〕 이 아예 없는 줄도 두 칸이 빠진 것으로 본다(「묶음을 빼면 지나감」 예외를 없앰)
def decision_cells(ctx):
    import record_fields
    text = _text(ctx.project, "결정기록.md")
    out = []
    for line in record_fields.record_lines(text or ""):
        m = record_fields.BOX.search(line)
        if not m:
            out.append(f"결정기록.md 의 줄 「{line.strip('- ')[:30]}」 에 칸 묶음 〔…〕 이 없어 상태 · 계기 칸이 없습니다 — 줄 끝에 〔… | 상태: … | 계기: …〕 꼴로 그 결정의 상태와 계기를 적습니다")
            continue
        got = {k.strip(): v.strip() for k, _, v in (p.partition(":") for p in m.group(1).split("|"))}
        lacking = [c for c in ("상태", "계기") if not got.get(c)]
        if lacking:
            out.append(f"결정기록.md 의 줄 「{line.strip('- ')[:30]}」 의 {' · '.join(lacking)} 칸이 없거나 비어 있습니다 — 그 결정의 상태(유효 · 바뀜 · 취소 …)와 계기(누가 무엇 때문에 정했는지)를 적습니다")
    return out


def _plan_rows(project):
    import ledger_io
    import progress
    path = os.path.join(project, progress.PLAN)
    try:
        return ledger_io.read_rows(path) if os.path.exists(path) else []
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage_confirm:_plan_rows", _err, project)
        return []  # 표를 못 읽으면 빈 목록이다 · 이 함수는 보임 글에 줄을 모으는 읽기 전용이다


# shortcut: 흉내 낸 환경은 cannot-verify --made-env 로 남긴 요구만 알고, 그렇게 남기지 않은 흉내 확인은 실제 환경 확인처럼 남음 — 환경을 맞게 적었는지는 실행 기록과의 대조가 필요해 못 봄(확정 전 문안이 실제 · 흉내 건수를 사용자께 보임), 고칠 때 = 실제 환경이 아닌데 실제로 적힌 확인이 나올 때
# 넘김-8 (REQ-H02-26): 검증을 떠날 때 흉내 낸 환경을 만들었다고 남긴 요구의 통과 기록에 환경 표시(흉내)가 있음. 표시가 없으면 실제 환경 확인과 섞여 남는다 — AI 가 `progress.py verify <요구> --simulated` 로 다시 남기면 풀림
def verify_environment(ctx):
    if ctx.stage != "검증":
        return []
    import progress
    import unverifiable
    lost = unverifiable.missing_marks(ctx.project, _plan_rows(ctx.project), progress.result_kind)
    return [f"요구 {r} 은 흉내 낸 환경을 만들어 확인했다고 남겼는데 통과 기록에 환경 표시(흉내)가 없어 실제 환경에서 확인한 것처럼 남습니다 — 실제 환경에서 확인한 것이 아니면 "
            f"`python <프레임워크 폴더>/core/progress.py verify {r} --method <AI 시험|사람 체험> --result 통과 --evidence <파일> --simulated` 로 다시 남깁니다" for r in lost]


def env_counts(project):
    """검증계획의 통과 기록을 (실제 환경 건수, 흉내 낸 환경 건수)로 센다."""
    import progress
    real = fake = 0
    for p in _plan_rows(project):
        res = p.get("결과") or ""
        if progress.result_kind(res) == "통과":
            fake, real = (fake + 1, real) if "흉내" in res else (fake, real + 1)
    return real, fake


# 넘김-9 (REQ-S3-03 · K18c): 구상을 마칠 때 남긴 구상 요약 쓰임 칸의 지문이 단계를 옮길 때 달라져 있으면 다시 짚음 확인(idea_check.py recheck)이 끝나기 전에는 넘기지 않는다. 한계 = core/risk_check.py scale_notice 머리 주석
def scale_changed(ctx):
    import risk_check
    return risk_check.scale_problems(ctx.project)


# 확인 항목 표: (이름, 채우는 요구, 확인 함수). 항목을 늘릴 때는 이 표에 줄을 더한다.
CHECKS = [
    ("넘김-8", "REQ-H02-26", verify_environment),
    ("넘김-2", "REQ-H03-96", picked_topics),
    ("넘김-3", "REQ-H01-20 · REQ-S3-10", part_decisions),
    ("넘김-5", "REQ-H08-38", unverified_confirm),
    ("넘김-7", "REQ-H01-02", decision_cells),
    ("넘김-9", "REQ-S3-03", scale_changed),
]


def problems(project, stage):
    """단계를 옮기기 전에 이 확인 항목을 모두 돌려 문제 글 목록을 만든다(없으면 빈 목록 · 파일을 쓰지 않는다)."""
    ctx = Ctx(project, stage)
    out = []
    for _, _, check in CHECKS:
        try:
            out += check(ctx)
        except Exception as _err:  # 확인 하나가 깨져도 단계 옮기기 자체를 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            continue
    return out


# 넘김-6 (REQ-H03-47): 구상을 마칠 수 있으면 넘어갈 수 있다고 알림(막지 않음)
def ready_notice(project, stage, other_problems):
    if stage != "구상" or other_problems:
        return []
    import idea_confirm
    summary = _text(project, SUMMARY_FILE)
    if summary is None or any(c[2] == "미정" and "나중에" not in " ".join(c) for c in idea_confirm.topic_rows(summary)):
        return []
    return ["알림: 구상을 마칠 수 있습니다 — 고르신 주제의 논의가 모두 끝났고 구상 요약이 갖춰졌습니다. 사용자께 쉬운 말로 사람용 명세로 넘어가도 되는지 여쭙습니다(받은 말씀을 그대로 적어 next 를 부릅니다)."]
