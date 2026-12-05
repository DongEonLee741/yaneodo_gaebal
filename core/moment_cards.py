"""순간 쪽지: 말씀이 온 그 순간에 필요한 규칙만 짧게 넣는다.

늘 읽히는 지침(core/instructions.md)에 모든 규칙을 두면 규칙 수가 많아 지켜지지 않는다(2026-11-21 잰 값: 문장 375개).
특정한 순간에만 필요한 규칙은 쪽지 표(core/moment_cards.json)에 두고, 말씀 훅이 그 순간에 MAX 장까지 넣는다.
낱말로 고르므로 놓치거나 잘못 고를 수 있다. 쪽지는 알림이지 막는 장치가 아니다.

    python core/moment_cards.py "<말씀>" [단계] [말씀 번호]    뽑힌 쪽지 이름을 보인다
"""
import json
import os
import re
import sys

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "moment_cards.json")
MAX = 3  # 한 말씀에 넣는 쪽지 수 · 많아지면 다시 지켜지지 않는다
HEAD = ("지금 지킬 것(이 말씀의 상황에 맞춰 고른 규칙입니다. 이번 답에서 그대로 합니다. "
        "사용자가 이번 말씀에서 직접 청한 일을 이번 답에서 먼저 합니다. 논의 주제 표처럼 차례에 따라 보일 것은 이번 답에 넣지 말고 다음 답으로 미룹니다): ")


def table(path=TABLE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["쪽지"]


def pick(text, stage, number=0, cards=None):
    """말씀 · 단계 · 말씀 번호에 맞는 쪽지를 표의 차례대로 MAX 장까지."""
    out = []
    for card in table() if cards is None else cards:
        if card.get("단계") and stage not in card["단계"]:
            continue
        if card.get("빼는 낱말") and re.search(card["빼는 낱말"], text or ""):  # 이 낱말이 있는 말씀에는 넣지 않는다(단계를 건너뛰자는 말씀에 큰 그림 쪽지 등)
            continue
        first = card.get("처음 말씀")
        hit = bool(first) and 0 < number <= first and (number == 1 or not out)  # 첫 말씀 뒤에는 그 말씀의 상황 쪽지가 먼저다
        if not hit and card.get("낱말"):
            hit = re.search(card["낱말"], text or "") is not None
        if hit:
            out.append(card)
    return out[:MAX]


def note(text, stage, number=0):
    """말씀 훅이 덧붙일 한 덩이 글(뽑힌 쪽지가 없으면 빈 글)."""
    cards = pick(text, stage, number)
    if not cards:
        return ""
    return HEAD + " ".join(f"〔{card['이름']}〕 {card['글']}" for card in cards)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    words = sys.argv[1] if len(sys.argv) > 1 else ""
    stage = sys.argv[2] if len(sys.argv) > 2 else "구상"
    number = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    print(" / ".join(card["이름"] for card in pick(words, stage, number)) or "없음")
