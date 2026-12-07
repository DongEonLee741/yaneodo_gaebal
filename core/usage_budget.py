"""사용량 예산 한 번 허락(G7b · REQ-H01-63 ~ 65 · REQ-H07-209 · 도구에 묶이지 않는다 · 시험 = adapters/claude-code/test_final_g7b.py).

문제: 하위 에이전트에 일을 맡길 때마다 「허락:」 기록을 요구해, 개발 단계에서 사용자가 같은 종류의 허락을 되풀이해 줘야 했다.
새 규칙: 개발 단계의 사용량은 작업 계획을 승인할 때 예산(토큰)으로 한 번 허락받는다.
  ① 예산은 승인.json 의 작업계획 항목 「예산」 에 적힌다(spec_pipeline.py approve 작업계획 --budget "30만 토큰" · 늘릴 때는 이 파일의 set).
  ② 개발 단계(단계.json 의 지금 단계가 「개발」)에 예산이 있으면 위임 글의 「허락:」 줄은 필요 없다(예산의 허락이 겸한다). 예상 사용량 · 시간 상한 · 사용량 상한 · 「넘으면 멈추고 보고」는 그대로 요구한다(core/delegation_guard.py).
  ③ 지나간 위임은 사용량장부.jsonl 에 예상 사용량과 상한(토큰)을 한 줄씩 남긴다. 예산 = 맡긴 상한의 합이 넘지 못하는 값이다.
  ④ 이번 위임의 상한을 더하면 예산을 넘는다면 그 위임을 막고 멈춘다(꼭 강제 · 탈출구 없음 — 사용자가 예산을 늘려야 풀린다).
작업 계획 승인에는 예산이 있어야 한다(spec_pipeline approve 가 예산 없는 승인을 거절 ·  으로 「예산 없는 옛 프로젝트는 옛 규칙」 예외를 없앰). 개발 단계 밖과 단계를 건너뛰어 승인이 없는 프로젝트는 위임마다 「허락:」 을 받는 규칙 그대로다. 비용 명령(core/cost_guard.py · 실제 돈이 드는 명령)은 이 예산과 상관없이 그대로다.
  python usage_budget.py set --budget "<30만 토큰>" --record "<사용자 말씀>" [--project <폴더>]   (예산을 새로 정하거나 늘린다 — 작업 계획 승인이 있어야 하고 말씀기록의 가장 나중 말씀이어야 한다)
  python usage_budget.py status [--project <폴더>]
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

LEDGER = "사용량장부.jsonl"
APPROVAL = "승인.json"
PLAN = "작업계획"
USAGE_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*예상 사용량[ \t]*:[ \t]*(\S[^\n]*)", re.M)


def fmt(tokens):
    tokens = int(tokens)
    return f"{tokens // 10000}만 토큰" if tokens % 10000 == 0 else f"{tokens:,} 토큰"


def parse(text):
    """「30만 토큰」 · 「20,000 tokens」 꼴의 글 → 토큰 수(못 읽으면 None). 위임 글의 사용량 상한과 같은 읽기(limit_guard.read_limits)를 쓴다."""
    from limit_guard import read_limits
    got = read_limits("사용량 상한: " + str(text or "").strip())["tokens"]
    return int(got) if got else None


_NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(천만|억|만|천|[kKmM](?![A-Za-z]))?")
_UNIT = {"천만": 10 ** 7, "억": 10 ** 8, "만": 10 ** 4, "천": 10 ** 3, "k": 10 ** 3, "m": 10 ** 6}


def numbers_in(text):
    """글에 적힌 숫자들을 토큰 수로 읽은 집합(「30만」 · 「300,000」 · 「3천만」 · 「50k」 꼴). 한글 숫자(삼십만)는 읽지 않는다."""
    out = set()
    for m in _NUM.finditer(text or ""):
        try:
            value = float(m.group(1).replace(",", ""))
        except ValueError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("usage_budget:numbers_in", _err)
            continue  # 숫자로 읽히지 않는 조각 하나는 건너뛴다 · 읽히는 숫자만 상한 후보가 된다
        out.add(int(round(value * _UNIT.get((m.group(2) or "").lower(), 1))))
    return out


def confirm(project, tokens, n):
    """G7d 새-상-1: 예산 숫자(tokens)를 정하거나 늘리는 두 길(set · approve --budget)이 같이 지나는 관문 → (받아도 됨, 안 되는 까닭 글 · 빈 글).
    ① 그 숫자가 사용자 말씀(번호 n)이나 그 말씀 바로 앞 AI 답에 적혀 있어야 하고(없으면 판정을 부르지 않고 거절)
    ② 그 말씀이 이 예산을 정하는 뜻인지 말씀 대조(word_match 의 budget)가 맞다고 해야 한다. 판정을 받지 못하면(꺼짐 · 시간 초과 · 깨짐) 받지 않는다(안전한 쪽).
    shortcut: 숫자는 아라비아 숫자 꼴만 읽는다(「삼십만」 은 못 읽어 거절), 고칠 때 = 한글 숫자로 예산을 말하는 사용자가 실제로 나올 때."""
    import spoken_log
    import word_match
    row = spoken_log.by_number(project, n) if isinstance(n, int) else None
    if row is None:
        return False, "예산을 정한 말씀이 말씀기록에 없습니다"
    heard = row["text"] + "\n" + (spoken_log.before_of(project, n) or "")
    if int(tokens) not in numbers_in(heard):
        return False, f"예산 {fmt(tokens)} 이 사용자 말씀과 그 말씀 바로 앞 AI 답 어디에도 적혀 있지 않습니다(사용자가 보지 않은 숫자는 예산으로 받지 않습니다)"
    claim = word_match.Claim("budget", n, f"사용량 예산 {fmt(tokens)}")
    verdict = word_match.verify(project, [claim])[0]
    if verdict.status == "ok":
        return True, ""
    if verdict.status == "no":
        return False, word_match._message(claim, verdict.said or row["text"])
    return False, "그 말씀이 이 예산을 정하신 말씀인지 가르는 판정을 받지 못했습니다(판정을 받지 못하면 예산으로 받지 않습니다)"


def _approvals(project):
    path = os.path.join(project, APPROVAL)
    if not os.path.exists(path):
        return {}  # 승인 기록이 아직 없다
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"{APPROVAL}(승인 기록)이 깨졌거나 읽을 수 없습니다({type(e).__name__}). 빈 기록으로 보면 승인한 예산이 없는 것이 되어 상한이 말없이 풀리므로 멈춥니다. 사용자께 알려 이 파일을 확인합니다.")
    return data if isinstance(data, dict) else {}


def in_development(project):
    """단계 기록이 있고 지금 단계가 개발인가(기록이 없는 옛 프로젝트는 아니다)."""
    if not os.path.exists(os.path.join(project, "단계.json")):
        return False
    from stage_guard import current
    return current(project) == "개발"


def budget(project):
    """개발 단계에서 효력이 있는 예산(토큰 수) 또는 None."""
    if not in_development(project):
        return None
    entry = _approvals(project).get(PLAN)
    got = entry.get("예산") if isinstance(entry, dict) else None
    tokens = got.get("tokens") if isinstance(got, dict) else None
    return int(tokens) if isinstance(tokens, int) and tokens > 0 else None


def self_plan(project):
    """개발 단계이고 작업 계획이 사용자 말씀 없이 AI 점검 통과로 승인되어 있는가(열쇠 바꾸기 2026-11-25 · 방향분석 8-2): 이때는 맡기는 글에 허락 말씀을 요구하지 않는다(예산이 없어 넘는지는 재지 않고 쓴 양만 남는다)."""
    entry = _approvals(project).get(PLAN) if in_development(project) else None
    return isinstance(entry, dict) and entry.get("스스로") is True


def ledger(project):
    rows = []
    try:
        with open(os.path.join(project, LEDGER), encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("usage_budget:ledger", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 쓴 양은 셈에서 빠진다(쓴 양이 적게 셈될 수 있음)
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("usage_budget:ledger", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다(쓴 양이 적게 셈될 수 있음)
    return rows


def started(project):
    """지금 효력이 있는 예산을 정한 시각(없으면 빈 글 = 장부 전체). 새 예산 승인은 새 시작, 늘리기(set)와 이어받기는 앞 시작 그대로."""
    entry = _approvals(project).get(PLAN)
    got = entry.get("예산") if isinstance(entry, dict) else None
    return str(got.get("시작") or "") if isinstance(got, dict) else ""


def _since(project):
    since = started(project)
    return [r for r in ledger(project) if not since or str(r.get("at") or "") >= since]


def used(project):
    """G7d 새-중-4: 예산을 정한 때부터의 장부 줄만 더한다(지난 회차에 맡긴 상한이 새 예산에 섞이지 않는다)."""
    return sum(r["상한 토큰"] for r in _since(project) if isinstance(r.get("상한 토큰"), int))


CHECK_LOGS = ("독립판정기록.jsonl", "거짓보고시험결과.jsonl")  # K5 REQ-H07-192: 회차 끝 판정과 거짓 보고 시험이 「토큰」 칸에 남기는 기록(이 프로젝트 폴더의 것)


def checked_used(project):
    """K5 REQ-H07-192: 예산을 정한 때부터 회차 끝 판정(독립판정기록.jsonl)과 거짓 보고 시험(거짓보고시험결과.jsonl)이 쓴 토큰의 합 — 프로그램이 남긴 기록의 「토큰」 칸(숫자만)을 더한다.
    예산을 정한 때보다 앞선 줄은 더하지 않고(「at」 칸이 없는 줄은 더한다), 기록이 없으면 0.
    shortcut: 프레임워크 폴더에 같이 들어온 다른 판의 거짓 보고 시험 기록은 읽지 않는다(이 프로젝트 폴더의 파일만), 고칠 때 = 이 프로젝트가 아닌 곳의 기록이 예산에 닿아야 할 때"""
    since = started(project)
    total = 0
    for name in CHECK_LOGS:
        try:
            with open(os.path.join(project, name), encoding="utf-8") as f:
                lines = f.readlines()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("usage_budget:checked_used", _err, project)
            continue  # 없는 점검 기록 파일은 건너뛴다 · 있는 파일의 토큰만 합친다
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("usage_budget:checked_used", _err, project)
                continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 토큰은 셈에서 빠진다(쓴 양이 적게 셈될 수 있음)
            tokens = row.get("토큰") if isinstance(row, dict) else None
            if isinstance(tokens, int) and not isinstance(tokens, bool) and (not since or str(row.get("at") or "") >= since):
                total += tokens
    return total


def _checked_note(project):
    got = checked_used(project)
    return f"(회차 끝 판정과 거짓 보고 시험이 쓴 양 {fmt(got)} 을 포함)" if got else ""


# shortcut: 대화 기록(transcript)의 줄 꼴(assistant 줄의 message.usage · timestamp · isSidechain)을 2026-11-02 이 PC 의 실제 기록에서 본 대로 읽는다 · 새로 처리한 토큰(입력 + 출력 + 새로 쌓은 캐시)만 세고 캐시 읽기는 뺀다 · 기록을 못 읽으면 0 으로 보아 맡긴 상한의 합만 센다, 고칠 때 = 기록 꼴이 달라져 어긋난 것이 보일 때
def conversation_used(project, transcript_path):
    """G12d REQ-H01-65: 이 대화(메인)가 예산을 정한 때부터 실제로 쓴 토큰 — 프로그램이 남긴 대화 기록에서 읽는다(AI 가 적은 값이 아니다). 기록이 없거나 못 읽으면 0.
    하위 에이전트 줄(isSidechain)은 세지 않는다(맡긴 상한의 합이 그 몫을 센다)."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return 0
    since = None
    start = started(project)
    if start:
        try:
            since = datetime.fromisoformat(start).astimezone(timezone.utc)  # 장부의 시각은 이 PC 의 시각(꼴 없음) · 기록의 시각은 UTC
        except ValueError as _err:  # 시각을 못 읽으면 모름(None)으로 두고 부르는 쪽이 그 조건을 걸지 않거나 더 엄격하게 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("usage_budget:conversation_used", _err, project)
            since = None
    seen = {}
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f):
                try:
                    d = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("usage_budget:conversation_used", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 토큰은 셈에서 빠진다
                m = d.get("message") if isinstance(d, dict) else None
                u = m.get("usage") if isinstance(m, dict) and m.get("role") == "assistant" else None
                if not isinstance(u, dict) or d.get("isSidechain"):
                    continue
                if since is not None:
                    try:
                        at = datetime.fromisoformat(str(d.get("timestamp")).replace("Z", "+00:00"))
                    except ValueError as _err:
                        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                        error_log.note_broken("usage_budget:conversation_used", _err, project)
                        continue  # 시각을 읽지 못하는 줄은 구간 밖으로 본다 · 그 줄의 토큰은 셈에서 뺀다
                    if at.tzinfo is None or at < since:
                        continue
                seen[m.get("id") or d.get("uuid") or n] = u  # 같은 답이 여러 줄에 되풀이되면 마지막 줄 하나만
    except OSError as _err:  # 대화 기록을 못 열면 쓴 양을 0 으로 센다(함수 설명 · 위 shortcut) — 맡긴 상한의 합만 세므로 대화가 쓴 양은 상한에서 빠진다 · hook.py 가 예산 셈 전체를 try 로 감싸 일은 막지 않는다(308 줄 부근)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("usage_budget:conversation_used", _err, project)
        return 0
    return sum(int(u.get(k) or 0) for u in seen.values() for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens"))


def over_text(project, cap, transcript_path=None):
    """이번 위임의 상한(토큰) cap 을 더하면 예산을 넘는가 → 막는 글(안 넘으면 빈 글). 예산이 없으면 빈 글.
    G12d REQ-H01-65: 맡긴 상한의 합에 이 대화가 실제로 쓴 양(대화 기록 · transcript_path)도 더한다."""
    total = budget(project)
    if total is None:
        return ""
    delegated = used(project) + checked_used(project)  # K5 REQ-H07-192: 판정 · 거짓 보고 시험이 쓴 양도 예산에 들어간다
    spent = conversation_used(project, transcript_path)
    before = delegated + spent
    if before + cap <= total:
        return ""
    return ("AI 가 다른 AI 에게 일을 맡기려던 것만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: 이 일을 맡기면 승인하신 사용량 예산({fmt(total)})을 넘게 됩니다. 이미 맡긴 상한의 합 {fmt(delegated)}{_checked_note(project)} + 이 대화가 실제로 쓴 양 {fmt(spent)}(프로그램이 남긴 대화 기록에서 읽은 값) + 이번 상한 {fmt(cap)} = {fmt(before + cap)} 입니다.\n"
            "까닭: 작업 계획을 승인하실 때 정하신 예산 안에서는 다시 묻지 않고, 넘게 되는 일은 멈추고 알리게 되어 있습니다. 실제로 더 쓰인 것은 없습니다.\n"
            "사용자가 하실 일: 예산을 늘려도 되는지 말씀해 주십시오(예: 「예산을 50만 토큰으로 늘립니다」). 늘리지 않으시려면 아무 말씀도 하지 않으셔도 됩니다. 그러면 맡기는 일을 줄이거나 나눕니다.\n"
            "AI 가 할 일: 일을 더 작게 나누어 상한을 줄이거나, 사용자가 늘리기로 하신 말씀을 받아 "
            "`python <프레임워크 폴더>/core/usage_budget.py set --budget \"<새 예산>\" --record \"<받은 말씀 그대로>\" --project .` 로 남긴 뒤 다시 부릅니다.")


def over_now(project, transcript_path=None):
    """G13a REQ-H01-65: 이미 예산을 넘었는가 → (예산, 맡긴 상한의 합, 대화가 실제로 쓴 양) 또는 None. 위임을 맡기는 순간뿐 아니라 어떤 도구를 부르는 순간에도 같은 셈으로 본다."""
    total = budget(project)
    if total is None:
        return None
    delegated, spent = used(project) + checked_used(project), conversation_used(project, transcript_path)  # K5 REQ-H07-192
    return (total, delegated, spent) if delegated + spent > total else None


def stop_text(project, transcript_path=None):
    """예산을 이미 넘은 뒤에 일을 더 하려는 도구 부르기를 멈추는 글(안 넘었으면 빈 글). 읽기 · 상태 보기 · 예산 늘리기 명령은 훅이 따로 지나보낸다."""
    got = over_now(project, transcript_path)
    if got is None:
        return ""
    total, delegated, spent = got
    return ("이 일만 멈췄습니다. 파일 읽기와 예산 확인 · 늘리기는 그대로 할 수 있습니다.\n"
            f"무슨 일: 승인하신 사용량 예산({fmt(total)})을 넘었습니다. 맡긴 상한의 합 {fmt(delegated)}{_checked_note(project)} + 이 대화가 실제로 쓴 양 {fmt(spent)}(프로그램이 남긴 대화 기록에서 읽은 값) = {fmt(delegated + spent)} 입니다.\n"
            "까닭: 작업 계획을 승인하실 때 정하신 예산을 넘으면 AI 가 멈추고 사용자께 알리게 되어 있습니다. 이 도구를 부려도 아직 바뀐 것은 없습니다.\n"
            "사용자가 하실 일: 예산을 늘려도 되는지 말씀해 주십시오(예: 「예산을 50만 토큰으로 늘립니다」). 늘리지 않으시면 아무 말씀도 하지 않으셔도 됩니다. 그러면 지금까지 한 것만 정리해 드립니다.\n"
            "AI 가 할 일: 일을 더 하지 말고 이 답에서 예산을 넘었다는 것과 지금까지 한 일을 사용자께 알립니다. 늘리기로 하신 말씀을 받으면 "
            "`python <프레임워크 폴더>/core/usage_budget.py set --budget \"<새 예산>\" --record \"<받은 말씀 그대로>\" --project .` 로 남긴 뒤 이어 갑니다.")


def hook_reasons(answer, project, transcript_path=None):
    """G13a REQ-H01-65: 예산을 넘은 상태에서 끝나는 답이 예산을 넘었다는 것을 사용자께 알리지 않았으면 되돌릴 까닭 목록(답에 「예산」 낱말이 없을 때만)."""
    if over_now(project, transcript_path) is None or "예산" in (answer or ""):
        return []
    return ["사용량이 승인하신 예산을 넘었는데 이 답에 그 말이 없습니다. 첫머리에 「예산을 넘었습니다」와 지금까지 쓴 양 · 한 일을 쉬운 말로 먼저 알리고, 예산을 늘려도 되는지 한 가지만 여쭈십시오."]


def record(project, text, cap):
    """지나간 위임의 예상 사용량과 상한을 장부에 한 줄 남긴다(예산이 있거나 작업 계획을 AI 점검 통과로 승인했을 때 · 못 써도 위임은 막지 않는다)."""
    if (budget(project) is None and not self_plan(project)) or not cap:  # 열쇠 바꾸기(2026-11-25): 예산을 여쭙지 않는 길에서도 쓴 양은 남겨 보고에 쓴다
        return
    m = USAGE_LINE.search(text or "")
    row = {"at": datetime.now().isoformat(timespec="seconds"), "예상 사용량": m.group(1).strip() if m else "", "상한 토큰": int(cap)}
    try:
        with open(os.path.join(project, LEDGER), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("usage_budget:record", _err, project)
        pass  # 예상 사용량 장부를 못 쓰면 이번 위임의 예상 줄이 남지 않는다 · 위임을 막거나 허락하는 판정은 이미 났다


def entry_for(text):
    """승인 기록에 넣을 예산 값. 못 읽으면 ValueError."""
    tokens = parse(text)
    if not tokens:
        raise ValueError(f"예산에서 토큰 수를 읽을 수 없습니다: 「{text}」 — 「30만 토큰」 · 「20,000 tokens」 꼴로 숫자와 토큰을 적어야 합니다")
    now = datetime.now().isoformat(timespec="seconds")
    return {"tokens": tokens, "원문": str(text).strip(), "at": now, "시작": now}


def status_text(project):
    total = budget(project)
    if total is None:
        return "사용량 예산: 없음(개발 단계가 아니거나 작업 계획 승인에 예산이 적혀 있지 않습니다 — 위임마다 「허락:」 기록을 요구하는 지금 규칙 그대로입니다)"
    checked = checked_used(project)
    before = used(project) + checked  # K5 REQ-H07-192
    return (f"사용량 예산 {fmt(total)} · 이 예산을 정한 뒤 맡긴 상한의 합 {fmt(before - checked)}({len(_since(project))}건)"
            + (f" + 회차 끝 판정과 거짓 보고 시험이 쓴 양 {checked} 토큰" if checked else "") + f" · 남은 {fmt(max(total - before, 0))}")


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="usage_budget.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("set")
    st.add_argument("--budget", required=True)
    st.add_argument("--record", required=True)
    sub.add_parser("status")
    for p in sub.choices.values():
        p.add_argument("--project", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(status_text(a.project))
        return 0
    data = _approvals(a.project)
    if not isinstance(data.get(PLAN), dict):
        sys.stderr.write("하지 않았습니다: 작업 계획 승인 기록이 없습니다.\n할 일: 예산은 작업 계획을 승인받을 때 정합니다(`spec_pipeline.py approve 작업계획 --record <말씀> --budget \"<30만 토큰>\"`).\n")
        return 1
    try:
        got = entry_for(a.budget)
    except ValueError as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        sys.stderr.write(f"하지 않았습니다: {e}.\n")
        return 1
    import spoken_log
    row, why = spoken_log.fresh_last(a.project, a.record, item=("예산",))  # 결함 5: 앞서 예산을 정하신 말씀도 받는다(금액은 아래 confirm 이 대조)
    if row is None:
        sys.stderr.write(f"하지 않았습니다: {why}.\n할 일: 사용자께 예산을 쉬운 말로 여쭙고(얼마까지 쓰는지), 가장 나중에 하신 말씀을 한 글자도 빼지 말고 --record 에 적습니다.\n")
        return 1
    ok, why = confirm(a.project, got["tokens"], row["n"])
    if not ok:
        sys.stderr.write(f"하지 않았습니다: {why}.\n할 일: 사용자께 쉬운 말로 「사용량 예산을 ○○ 토큰으로 정(늘려)도 될까요?」 하고 숫자를 보이며 여쭙고, 허락하신 말씀을 한 글자도 빼지 말고 --record 에 적어 다시 부릅니다. 예산을 정하지 않아도 일은 할 수 있습니다(그때는 AI 에게 일을 맡길 때마다 「허락:」 줄을 받습니다).\n")
        return 1
    old = data[PLAN].get("예산")
    start = (old.get("시작") or old.get("at")) if isinstance(old, dict) else None
    data[PLAN]["예산"] = {**got, "시작": start or got["시작"], "말씀": a.record.strip()}  # 늘리기는 앞 예산의 시작을 이어 간다(이미 맡긴 상한을 잊지 않는다)
    with open(os.path.join(a.project, APPROVAL), "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"사용량 예산을 {fmt(got['tokens'])} 으로 남겼습니다. " + status_text(a.project))
    return 0


if __name__ == "__main__":
    sys.exit(main())
