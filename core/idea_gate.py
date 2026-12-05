"""구상 기록 쓰기 관문(2회차 D6 · T2-B027 REQ-H03-21 · 30 · REQ-H04-29): 파일 도구가 구상기록.md 를 쓰기 전에, 쓴 뒤의 글에서 새로 생기는 [확정] 줄을 말씀 기록과 맞춰 본다.

도구에 묶이지 않는다(파이썬 표준 라이브러리 + 같은 폴더의 idea_check · spoken_log · protect_guard). 부르는 곳 = adapters/claude-code/hook.py(파일 도구 쓰기 전).
[확정] 줄이 〔말씀 N〕 없이 적히거나, 말씀기록.jsonl 에 없는 번호를 가리키거나, 탐색에 동의한 말씀 · 채택 낱말 없는 호감 말씀을 가리키면 막는다.
쓰기 전부터 있던 문제(셸로 쓴 줄 등)는 새 문제가 아니라 막지 않는다. 시험 = adapters/claude-code/test_round2_d6.py.
2회차 D17(T2-B027): 구상요약.md 의 「## 확정」 칸 줄도 같은 기준으로 본다(셸로 두 파일을 쓰는 길은 protect_guard 가 막음 · 시험 = test_round2_d17.py).
"""
import os
import re

import spoken_log
from idea_check import SPOKEN_LINK, confirm_problems, summary_confirm_problems
from protect_guard import _full

TARGET = "구상기록.md"
SUMMARY_TARGET = "구상요약.md"  # 2회차 D17: 요약의 「확정」 칸 줄도 같은 기준으로 본다
PRIORITY_TARGET = "설계계획.md"  # 2회차 마감 리뷰 1 REQ-H01-07 · 08: 우선순위는 사용자가 정하며 이 파일의 「우선순위:」 줄에만 적는다
AI_MARK = "〔AI 가 정함〕"
PRIORITY_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?우선순위\s*(?:\*\*)?\s*[:：]")


def priority_problems(text, rows):
    """설계 계획 글에서 「우선순위:」 줄마다 같은 줄의 〔말씀 N〕 이 말씀 기록(rows)에 있는지 본다 → 문제 글 목록.
    shortcut: 번호가 말씀기록에 있는지만 보고 그 말씀이 우선순위를 말한 것인지는 못 본다(채택 판정은 [확정] 줄만), 고칠 때 = 3회차 이후 우선순위 말씀에 표지를 남길 때."""
    spoken = {r["n"] for r in rows}
    problems = []
    for line in text.splitlines():
        if not PRIORITY_LINE.match(line):
            continue
        nums = [int(n) for n in SPOKEN_LINK.findall(line)]
        if not nums and AI_MARK in line:  # 멈춤 기준 3(2026-11-26): 여쭙지 않고 AI 가 정한 우선순위는 표지로 드러낸다
            continue
        if not nums:
            problems.append(f"우선순위 줄에 말씀 연결(〔말씀 N〕)이 없음 — 우선순위는 사용자가 정한 것이어야 함: {line.strip()}")
        problems += [f"우선순위 줄이 말씀기록.jsonl 에 없는 말씀 {n} 을 가리킴: {line.strip()}" for n in nums if n not in spoken]
    return problems


SPEC_TARGET = "사람용명세.md"  # G3: 빠진 칸 허락 줄 · 확인·승인 범위 표의 말씀 연결을 쓰기 때 대조한다(번호 검사는 idea_check spec · scope 가 따로 함)
CHECKERS = {TARGET: confirm_problems, SUMMARY_TARGET: summary_confirm_problems, PRIORITY_TARGET: priority_problems, SPEC_TARGET: lambda text, rows: []}
FILE_TOOLS = ("Write", "Edit", "MultiEdit")


def _after(tool, tool_input, old):
    """도구가 적용된 뒤의 글(적용할 수 없으면 None = 도구 자신이 실패하니 판단하지 않음)."""
    if tool == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    edits = [tool_input] if tool == "Edit" else tool_input.get("edits")
    if old is None or not isinstance(edits, list):
        return None
    text = old
    for e in edits:
        if not isinstance(e, dict) or not isinstance(e.get("old_string"), str) or not isinstance(e.get("new_string"), str):
            return None
        o, n = e["old_string"], e["new_string"]
        if not o or o not in text:
            return None
        text = text.replace(o, n) if e.get("replace_all") else text.replace(o, n, 1)
    return text


def decide(tool, tool_input, project, cwd=None):
    """파일 도구 부르기 → (결정, 알림 글). 구상기록.md 가 아니면 지나간다."""
    shown = tool_input.get("file_path")
    if tool not in FILE_TOOLS or not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    path = _full(cwd or project, shown)
    real = os.path.normcase(os.path.realpath(path))
    target = next((name for name in CHECKERS if real == os.path.normcase(os.path.realpath(os.path.join(project, name)))), None)
    if target is None:
        return "allow", ""
    problems_of = CHECKERS[target]
    old = None
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            old = f.read().replace("\r\n", "\n")
    new = _after(tool, tool_input, old)
    if new is None:
        return "allow", ""
    rows = spoken_log.read(project)
    before = set(problems_of(old, rows)) if old else set()
    fresh = [p for p in problems_of(new.replace("\r\n", "\n"), rows) if p not in before]
    if not fresh:
        # G3: 번호가 말씀기록에 있는 것만으로 지나가지 않게, 새로 생긴 〔말씀 N〕 줄이 정말 그 항목을 정한 말씀을 가리키는지 작은 AI 로 대조한다(판정을 못 하면 번호 검사 그대로 + 기록)
        try:
            import word_match
            block, note = word_match.gate(project, target, old, new.replace("\r\n", "\n"))
        except Exception as _err:  # 이 대조가 망가져도 쓰기는 막지 않는다(위 번호 검사는 이미 지났다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            block, note = "", ""
        return ("deny", block) if block else ("allow", note)
    if target == PRIORITY_TARGET:
        return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                        "무슨 일: 설계 계획(설계계획.md)의 「우선순위:」 줄을 사용자가 정하지 않은 채로 쓰거나 바꾸려 합니다.\n"
                        f"까닭: 우선순위 줄은 누가 정했는지가 드러나야 합니다 — 사용자가 정하셨으면 그 말씀(〔말씀 N〕), AI 가 정했으면 {AI_MARK} 표지가 같은 줄에 있어야 합니다.\n"
                        + "".join(f"- {p}\n" for p in fresh[:5]) +
                        "사용자가 하실 일: 없습니다(정하신 우선순위가 있으면 언제든 말씀해 주십시오).\n"
                        f"AI 가 할 일: 사용자가 정하신 말씀이 있으면 그 번호를 붙여 `우선순위: <정한 순서> 〔말씀 N〕` 로, 없으면 여쭙지 말고 추천 순서를 정해 `우선순위: <정한 순서> {AI_MARK}` 로 적은 뒤 답의 「AI 가 정한 것:」 에 까닭과 함께 보입니다. 말씀을 지어 적지 않습니다.")
    return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                    f"무슨 일: 구상 {'기록' if target == TARGET else '요약'}({target})에 사용자가 채택하지 않은 것을 {'[확정] 으로' if target == TARGET else '「확정」 칸에'} 적으려 합니다.\n"
                    "까닭: [확정] 은 사용자가 말씀으로 채택한 것만 가리킵니다. 설명한 기능 · 탐색에 동의한 것 · 호감을 보인 것은 확정이 아니며, "
                    "〔말씀 N〕 은 말씀기록.jsonl 의 N 번째 말씀이어야 합니다.\n"
                    + "".join(f"- {p}\n" for p in fresh[:5]) +
                    "사용자가 하실 일: 하실 일이 없습니다. 이 항목을 확정하고 싶으시면 AI 가 여쭐 때 정하신다는 말씀을 해 주십시오.\n"
                    "AI 가 할 일: 채택을 말씀으로 받지 못했으면 [탐색] 이나 [미정] 으로 적습니다. 채택하신 말씀이 있으면 그 말씀의 번호(〔말씀 N〕)를 붙입니다. "
                    "말씀을 지어 적지 않습니다.")
