"""〔말씀 N〕 대조(G3): 문서가 「사용자가 이 말씀으로 이 항목을 정했다」고 적은 줄이 정말 그 항목을 정한 말씀을 가리키는지 작은 AI 가 가른다.

도구에 묶이지 않는다(파이썬 표준 라이브러리 + 같은 폴더의 ai_judge · spoken_log). 번호가 말씀기록에 있기만 하면 지나가던 구멍(다른 이야기를 한 말씀 · 「네」 를 다른 항목에 붙임)을 메운다.
- 주장(Claim) = (종류, 말씀 번호, 항목). 종류: adopt(확정 줄) · priority(우선순위 줄) · waiver(빠진 칸 허락) · scope_all(문서 전체 승인) · scope_feature(기능 하나 확인) · skip(넘어감) · ack(남은 지적 보고에 대한 반응) · advance(단계를 옮기자는 말씀 · G6a).
- verify(project, 주장들) → 결과들. 말씀 원문과 그 말씀 바로 앞 AI 답(앞답기록.jsonl)을 함께 보고, 줄이 여럿이면 한 번에 부르며, 같은 (종류 · 항목 · 말씀 · 앞 답)은 다시 부르지 않는다(말씀대조기록.jsonl 이 캐시).
- 판정을 못 하면(꺼짐 · 시간 초과 · 답이 깨짐) status 는 「unknown」 이고, 부르는 쪽은 지금의 번호 검사로 돌아가되 말씀대조기록.jsonl 에 「확인하지 못함」 을 남긴다.
  사용자 통제와 직접 닿는 종류(USER_CONTROL)는 그 사실을 사용자에게도 알린다.
- 부르는 때는 쓰기 관문(core/idea_gate.py)과 단계 전환(core/stage.py) · 넘어감(core/progress.py skip) · 남은 지적 뒤 넘어가기(core/code_review.py closed)뿐이다. 답마다 부르지 않는다.
시험 = adapters/claude-code/test_final_g3.py.
"""
import hashlib
import json
import os
import re
import sys
import time
from collections import namedtuple
from datetime import datetime

import spoken_log

LOG_NAME = "말씀대조기록.jsonl"
BUDGET = 30  # 초: 한 번의 대조(verify)가 판정을 기다리는 시간의 합 상한(G6a 하-6: 줄이 많아 묶음이 여럿이어도 훅이 오래 멈추지 않게 · 한 번 부르는 최대 25초라 예산을 넘긴 뒤의 묶음은 부르지 않고 확인하지 못함으로 마친다 · 환경 변수 FRAMEWORK_MATCH_BUDGET 으로 바꿈)
BATCH = 6  # 한 번 부를 때 묶는 줄 수 상한(넘으면 나눠 부름)
BEFORE_SEND = 3000  # 줄마다 대조 AI 에 보내는 앞 AI 답의 끝 글자 수(spoken_log.BEFORE_KEEP 와 같다 · G6a 중-2: 앞 답 전체 = 질문과 추천안 묶음 전체가 가야 앞쪽 항목을 알아본다)
Claim = namedtuple("Claim", "kind n item")

MEANING = {
    "tried": "사용자가 앞 AI 답의 목록에 보인 것들을 실제로 써 봤다고 말했다(써 봤다는 말이 없는 질문 · 다음 일 이야기 · 호감만 있는 말 · 아직 못 했다는 말은 아니다. 글 대신 써 본 화면 사진을 보냈고 사진에서 읽은 것에 목록의 것을 써 본 화면이 있으면 써 봤다고 말한 것으로 본다)",
    "tried_ok": "사용자가 앞 AI 답의 목록에서 이 작업 단위를 써 봤고 문제가 없다고 말했다(목록 전체를 두고 한 「다 써 봤고 괜찮아요」 는 이 단위에도 해당한다. 이 단위에 문제가 있다는 말 · 이 단위를 말하지 않은 말 · 아직 안 써 봤다는 말은 아니다. 글 대신 사진을 보냈으면 사진에서 읽은 것에 이 단위가 제대로 돈 화면이 있을 때만 해당한다)",
    "tried_fix": "사용자가 앞 AI 답의 목록에서 이 작업 단위에 고칠 것이 있다고 말했다(안 된다 · 이상하다 · 눌러도 아무 일도 없다 같은 말. 이 단위를 말하지 않았거나 문제가 없다는 말이면 아니다. 글 대신 사진을 보냈으면 사진에서 읽은 것에 이 단위의 오류 · 잘못된 화면이 있을 때만 해당한다)",
    "adopt": "사용자가 이 항목을 하기로 정했다(채택했다)",
    "entrust": "사용자가 이 주제를 AI 에게 맡겼다(「알아서」 · 「추천대로」 · 「정해 주세요」 · 「나머지는 맡길게요」 같은 맡기는 말이 이 주제를 포함한다. 「논의 권장만 논의합니다」 · 「기능만 같이 정해요」 처럼 다른 주제만 고른 말은 고르지 않은 이 주제를 맡긴 것이다. 나중에 정하겠다 · 생각해 보겠다처럼 미룬 말 · 이 주제를 빼고 맡긴 말 · 다른 주제만 말한 말은 아니다)",
    "priority": "사용자가 이 우선순위(무엇을 먼저 지킬지)를 정했다",
    "waiver": "사용자가 이 칸을 비워 두거나 빼도 된다고 허락했다",
    "scope_all": "앞 AI 답이 사람용 명세 문서 전체(보인 기능 목록 전체)의 승인을 물었고, 이 말씀이 일부 · 망설임 · 거절 · 다른 질문이 아니라 그 전체를 승인했다. 승인 뒤에 붙은 질문(「승인합니다. 다음은 뭐 하나요?」)은 승인이다. 「승인 못 합니다」 · 「1번이랑 2번 승인합니다」 · 「나눗셈은 빼고 승인합니다」 · 기능 하나나 목록의 일부만 확정한 말씀은 전체 승인이 아니다",
    "scope_feature": "사용자가 이 기능 하나를 확인했다(문서 전체 승인이 아니다)",
    "skip": "사용자가 이 항목을 확인하지 못한 채 넘어가기로 정했다",
    "ack": "사용자가 이 보고를 받고 그대로 넘어가도 좋다거나 어떻게 하라고 답했다",
    "leave": "사용자가 이 남은 지적을 더 고치지 않고 그대로 두라고 답했다(고쳐 달라는 말 · 다시 알아보라는 말 · 이 지적을 말하지 않은 말 · 질문 · 보류는 아니다. 보고 전체를 두고 한 「그대로 두고 다음으로 가요」 는 이 지적에도 해당한다)",
    "advance": "사용자가 이 단계의 결과를 받아들이고 다음 단계로 넘어가도 좋다고 말했다(기능 이름이나 요청 글에 승인이라는 낱말이 든 것은 아니다). 「이어서 설계까지 해 주세요」 · 「계속 진행해 주세요」 처럼 다음 단계(들)로 이어 가라는 말도 넘어가도 좋다는 뜻이고, 앞 AI 질문이 없어도 된다. 앞 AI 답이 「맞으면(확인해 주시면) 다음 단계로 넘어간다」 고 알리며 확인을 구했으면, 그에 대한 「네」 같은 짧은 긍정도 넘어가도 좋다는 뜻이다. 단 질문 · 보류 · 고치라는 말 · 일부만 하라는 말은 아니다",
    "amend": "사용자가 승인된 문서의 이 작은 고침(앞 AI 답에 보인 전과 후)을 해도 좋다고 말했다(다른 이야기에 대한 대답이나 호감만 있는 말은 아니다)",
    "danger": "사용자가 이 위험한 명령을 실행해도 좋다고 허락했다(거절 · 하지 말라는 말 · 다른 이야기 · 질문만 있는 말은 허락이 아니다. 앞 AI 답이 이 명령을 여쭈었으면 그에 대한 허락이다)",
    "shown": "앞 AI 답이 아래의 바뀌는 줄(전 → 후)을 사용자가 알 수 있게 쉬운 말로 보였고(글자가 그대로가 아니어도 된다), 이 말씀이 그 고침을 해도 좋다고 허락했다(보이지 않은 변경이거나 거절 · 보류 · 다른 이야기에 대한 대답이면 아니다)",
    "follow": "사용자가 설계 계획을 승인하면서, 앞 AI 답에 보인 이 작업 장부의 고침(항목에 적힌 전과 후)을 알고 받아들였다(고침이 말이나 답에 나오지 않았거나, 다른 것을 승인한다는 뜻의 말이면 아니다)",
    "budget": "사용자가 이 사용량 예산(토큰 수)을 정했거나 늘리기로 했다(앞 AI 답이 이 예산을 여쭈었으면 그에 대한 허락이다. 사용량과 상관없는 말 · 질문 · 보류 · 거절 · 호감만 있는 말 · 다른 숫자를 말한 것은 아니다)",
    "deploy": "사용자가 검증을 마친 프로그램을 실제 서비스(운영)에 올려도 좋다고 허락했다(다음 단계로 넘어가자는 말 · 질문 · 보류 · 거절 · 다른 이야기는 올리기 허락이 아니다. 앞 AI 답이 올려도 되는지 여쭈었으면 그에 대한 허락이다)",
    "delegate": "사용자가 AI 에게 이 일(다른 AI 에게 맡겨 사용량이 드는 위임)을 맡겨도 좋다고 허락했다(허락 칸이 가리킨 말씀이 이 일을 하라거나 해도 좋다고 한 것이어야 한다. 사용량 이야기가 아닌 말 · 질문 · 보류 · 거절 · 다른 일에 대한 허락은 아니다. 앞 AI 답이 이 일의 예상 사용량을 알리고 여쭈었으면 그에 대한 허락이다)",
    "confirm_list": "사용자가 앞 AI 답이 쉬운 말로 보인 요구 목록을 모든 회차에서 지킬 규칙으로 두어도 좋다고 확인했다(목록을 말하지 않은 말 · 일부만 확인한 말 · 질문 · 보류 · 거절은 아니다)",
    "discuss": "사용자가 AI 가 알린 이 멈춤(같은 문제로 세 번 실패해 고치기가 멈춤)에 대해 어떻게 할지 답하거나 논의했다(멈춤과 상관없는 다른 이야기 · 호감만 있는 말은 아니다. 앞 AI 답이 멈춤을 알리고 여쭈었으면 그에 대한 답이다)",
}
WHAT = {  # 막는 글에서 「항목을 ○○한 말씀으로 보이지 않습니다」 의 ○○
    "tried": "목록의 것들을 써 봤다고 한",
    "tried_ok": "이 작업 단위를 써 보고 문제없다고 한", "tried_fix": "이 작업 단위에 고칠 것이 있다고 한",
    "adopt": "하기로 정한", "entrust": "AI 에게 맡긴", "priority": "우선순위로 정한", "waiver": "비워도 된다고 허락한", "scope_all": "문서 전체를 승인한",
    "scope_feature": "확인한", "skip": "확인 못 한 채 넘어가기로 정한", "ack": "받아들이거나 방향을 준", "leave": "남은 지적을 그대로 두라고 한", "advance": "다음 단계로 넘어가기로 정한",
    "amend": "고쳐도 된다고 허락한",
    "follow": "이 작업 장부 고침을 알고 받아들인",
    "danger": "실행해도 된다고 허락한", "shown": "보인 고침을 허락한", "deploy": "실제 서비스에 올려도 된다고 허락한",
    "budget": "이 사용량 예산을 정한 / 늘리기로 한",
    "delegate": "이 위임을 허락한", "confirm_list": "이 요구 목록을 모든 회차 규칙으로 확인한", "discuss": "이 멈춤에 대해 논의하거나 방향을 준",
}
HOW = {  # AI 가 할 일(막다른 길이 없게: 진짜 말씀을 가리키거나, 여쭙고 새 말씀을 받거나, 그 줄을 정한 것으로 적지 않는다)
    "tried": "써 보셨다는 말씀이 아닙니다. 사용자께 목록의 것들을 써 보시게 하고, 써 보신 뒤 하신 말씀(어땠는지)을 받아 한 글자도 빼지 말고 --record 에 적어 다시 부릅니다. 다른 이야기만 하셨다면 목록을 다시 보이고 써 보셨는지 여쭙니다.",
    "tried_ok": "이 작업 단위를 써 보셨다는 말씀이 아닙니다. 사용자께 이 단위를 써 보셨는지 여쭙니다.",
    "tried_fix": "이 작업 단위에 고칠 것이 있다고 하신 말씀이 아닙니다.",
    "adopt": "그 항목을 정하신 말씀이 이미 있으면 그 말씀의 번호로 고칩니다. 없으면 사용자께 쉬운 말로 여쭙고, 새로 받은 말씀의 번호를 붙입니다. 정하신 것이 아니면 [확정] 이 아니라 [탐색] 이나 [미정] 으로 적습니다.",
    "priority": "우선순위를 정하신 말씀이 이미 있으면 그 번호로 고칩니다. 없으면 무엇을 먼저 지킬지 사용자께 쉬운 말로 여쭙고, 새로 받은 말씀의 번호를 붙입니다. 사용자가 정하지 않은 우선순위를 적지 않습니다.",
    "waiver": "그 칸을 비워도 된다고 하신 말씀이 이미 있으면 그 번호로 고칩니다. 없으면 칸을 채우거나, 사용자께 비워도 되는지 여쭙고 새로 받은 말씀의 번호를 붙입니다.",
    "scope_all": "문서 전체를 승인하신 말씀이 아닙니다. 전체 승인 줄은 사용자께 사람용 명세 전체를 보이고 승인을 받은 뒤, 그 새 말씀의 번호와 원문으로 적습니다(기능 하나의 확인은 「기능: 이름」 줄로 따로 적습니다).",
    "scope_feature": "그 기능을 확인하신 말씀의 번호로 고칩니다. 없으면 사용자께 그 기능을 쉬운 말로 보이고 확인을 받은 뒤 새 말씀의 번호와 원문으로 적습니다. 사용자가 「알아서 정해 주세요」 처럼 맡기신 말씀이면 확인이 아니니, 맡기신 것이면 그 줄의 상태를 맡김으로 적으십시오(전체 승인은 맡김으로 대신하지 못합니다).",
    "skip": "넘어가기로 하신 말씀이 아닙니다. 사용자께 이 항목을 확인하지 못한 채 넘어가도 되는지 쉬운 말로 여쭙고, 가장 나중에 받은 말씀을 그대로 --record 에 적어 다시 부릅니다.",
    "ack": "남은 지적 보고에 대한 답이 아닙니다. 보고 글을 사용자께 쉬운 말로 다시 전하고 어떻게 할지 여쭌 뒤, 그 답 말씀을 받아 다시 부릅니다.",
    "leave": "남은 지적을 그대로 두라고 하신 말씀이 아닙니다. 보고 글을 사용자께 쉬운 말로 다시 전하고 더 고칠지 그대로 둘지 여쭌 뒤, 그 답 말씀을 받아 다시 부릅니다.",
    "advance": "다음 단계로 넘어가자는 말씀이 아닙니다. 사용자께 이 단계의 결과를 쉬운 말로 보이고 「다음 단계로 넘어가도 될까요?」 하고 여쭌 뒤, 가장 나중에 받은 말씀을 그대로 --record 에 적어 다시 부릅니다(AI 가 지어 적지 않습니다).",
    "amend": "고치라는 말씀이 아닙니다. 사용자께 고칠 줄의 전과 후를 쉬운 말로 보이고 「이렇게 고쳐도 될까요?」 하고 한 번 여쭌 뒤, 가장 나중에 받은 말씀을 그대로 --record 에 적어 다시 부릅니다(AI 가 지어 적지 않습니다).",
    "danger": "허락하신 말씀이 아닙니다. 사용자께 이 명령을 실행해도 되는지 쉬운 말로 여쭙고, 허락하신 말씀이 가장 나중 말씀이 된 뒤 그 번호로 다시 부릅니다. 허락이 아니면 적지 않습니다.",
    "shown": "보인 고침이 아닙니다. 사용자께 바뀌는 줄의 전과 후를 쉬운 말로 보이고 다시 승인받습니다.",
    "follow": "작업 장부의 고침을 사용자께 쉬운 말로 보이고(전과 후) 작업 계획을 따로 승인받습니다(`approve 작업계획 --record <말씀>`).",
    "budget": "이 예산을 정하신 말씀이 아닙니다. 사용자께 쉬운 말로 「이번에 AI 가 쓸 수 있는 사용량을 ○○ 토큰까지로 해도 될까요?」 하고 여쭙고, 허락하신 말씀을 그대로 --record 에 적어 다시 부릅니다(AI 가 지어 적지 않습니다). 예산을 정하지 않으셔도 일은 할 수 있습니다 — 그때는 AI 에게 일을 맡길 때마다 「허락:」 줄을 받습니다.",
    "delegate": "이 위임을 허락하신 말씀이 아닙니다. 사용자께 이 일을 맡겨도 되는지, 예상 사용량과 함께 쉬운 말로 여쭙고, 허락하신 말씀의 번호를 「허락: 〔말씀 N〕 …」 로 위임 글에 적어 다시 부릅니다(AI 가 지어 적지 않습니다).",
    "confirm_list": "이 목록을 확인하신 말씀이 아닙니다. 사용자께 모든 회차에서 지킬 요구 목록을 쉬운 말로 보이고 그대로 둘지 여쭌 뒤, 가장 나중에 받은 말씀을 그대로 --record 에 적어 다시 부릅니다(AI 가 지어 적지 않습니다).",
    "discuss": "멈춤에 대한 답이 아닙니다. 사용자께 무엇이 세 번 실패했고 어떻게 하면 좋을지 쉬운 말로 알리고 답을 받습니다. 답을 받은 뒤 다시 부릅니다.",
    "deploy": "올리기 허락이 아닙니다. 사용자께 검증을 마친 프로그램을 실제 서비스에 올려도 되는지 쉬운 말로 여쭙고, 허락하신 말씀을 그대로 --record 에 적어 다시 부릅니다(그 말씀이 단계를 넘어가는 동의를 겸합니다 · AI 가 지어 적지 않습니다).",
}
USER_CONTROL = ("priority", "scope_all", "skip", "ack", "advance", "amend", "deploy", "budget")  # 사용자 통제와 직접 닿는 종류: 확인하지 못했으면 그 사실을 사용자에게도 보인다

# G10c TG10-07 REQ-H07-260 · 261: 허락과 관련된 종류 = 위의 사용자 통제 종류 + 위험 명령 허락 · 빈 칸 허락 · 남은 지적 그대로 두기 · 보인 고침 허락 · 따라온 승인.
# 판정을 못 받았을 때 이 종류는 항목을 짚어 사용자께 한 번 여쭙게 하고, 그 밖은 기록(말씀대조기록.jsonl)과 보고의 숫자로만 둔다(control_counts.py).
# shortcut: 이 목록은 종류 이름으로 정한 것이라 새 종류가 생기면 여기에 더해야 한다, 고칠 때 = 새 종류를 만들 때(시험 JudgeUnknownIsSplitByPermission 이 목록을 지킨다)
PERMISSION_KINDS = USER_CONTROL + ("danger", "waiver", "leave", "shown", "follow", "delegate", "confirm_list", "discuss")  # G12e: 위임 허락 · 모든 회차 목록 확인 · 멈춤 논의가 더해졌다


def notice_if_unknown(result):
    """판정을 받지 못한(unknown) 결과이면 그 항목을 짚어 사용자께 한 번 여쭙게 하는 알림 글, 아니면 빈 글 — 판정을 못 받고도 조용히 지나가던 곳이 부른다(G10c)."""
    if result is not None and getattr(result, "status", "") == "unknown":
        return unchecked_text([result])
    return ""


ASK_LOG = "짚어여쭘기록.jsonl"


def _ask_rows(project, token):
    rows = []
    try:
        with open(os.path.join(project, ASK_LOG), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("word_match:_ask_rows", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 되묻기 기록은 없는 것으로 본다
                if isinstance(row, dict) and row.get("열쇠") == token:
                    rows.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("word_match:_ask_rows", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다
    return rows


def ask_state(project, token):
    """짚어 여쭌 일(ask_once)의 지금 상태: 「none」 = 아직 안 여쭘 · 「waiting」 = 여쭙고 새 말씀을 기다림 · 「answered」 = 여쭌 뒤 새 말씀이 옴. 판정을 부르지 않고 기록만 읽는다(훅이 자주 부르는 곳이 판정을 되풀이하지 않게)."""
    rows = _ask_rows(project, token)
    if not rows:
        return "none"
    return "answered" if spoken_log.latest_n(project) > int(rows[-1].get("말씀 기준") or 0) else "waiting"


def ask_once(project, token, results):
    """G12e: 허락과 관련된 판정을 작은 AI 가 못 했을 때(켜져 있는데 답을 못 받음) 사용자께 그 항목을 짚어 한 번 여쭙게 하는 막는 글 → 빈 글이면 지나가도 된다.
    results = word_match.verify 가 돌려준 Result 목록(판정을 못 한 것만 본다). token = 같은 일을 가리키는 이름(같은 일이면 같은 값).
    첫 부름은 막고 짚어여쭘기록.jsonl 에 그때의 마지막 말씀 번호를 남긴다 · 그 뒤 사용자의 새 말씀이 오면(= 짚어 여쭙고 답을 받았으면) 지나간다.
    판정이 꺼진 설치는 막지 않는다(지금대로 번호 검사 · 막다른 길을 만들지 않는다) · 허락과 관련 없는 종류는 부르는 쪽이 기록과 숫자로만 둔다.
    shortcut: 새 말씀이 짚어 여쭌 항목에 대한 답인지는 보지 않는다(번호가 뒤인 말씀 하나면 지나감 · AI 가 지어 적지 못하게 말씀기록에 있어야 하는 것은 부르는 쪽 검사가 한다), 고칠 때 = 판정이 안 되는 날 아무 말씀으로 지나간 일이 나올 때."""
    unknown = [r for r in results or [] if getattr(r, "status", "") == "unknown" and r.claim.kind in PERMISSION_KINDS]
    if not unknown or os.environ.get("FRAMEWORK_ANSWER_REWRITE", "").strip().lower() == "narrow":  # 멈춤 기준 1(2026-11-26): 설치본은 판정을 못 받았다고 한 번 더 여쭙지 않는다 — 부르는 쪽이 「확인하지 못함」 을 알리고 기록한다
        return ""
    try:
        from ai_judge import enabled
        if not enabled():
            return ""
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""  # 판정 장치를 켜 있는지 알 수 없으면 되묻기 글을 만들지 않는다(빈 글) · 되돌리지 않고 지나가는 쪽이다
    latest = spoken_log.latest_n(project)
    rows = _ask_rows(project, token)
    if rows and latest > int(rows[-1].get("말씀 기준") or 0):
        return ""
    if not rows:
        try:
            with open(os.path.join(project, ASK_LOG), "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "열쇠": token, "말씀 기준": latest,
                                    "항목": [_one_line(r.claim.item, 80) for r in unknown[:3]]}, ensure_ascii=False) + "\n")
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("word_match:ask_once", _err, project)
            pass  # 되묻기 기록을 못 쓰면 줄이 남지 않는다 · 되묻기 글은 그대로 돌려준다
    return ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            "무슨 일: 작은 AI 가 아래 항목이 정하신 말씀인지 가리지 못했습니다(판정을 받지 못했습니다) — "
            + " · ".join(f"〔말씀 {r.claim.n}〕 {_one_line(r.claim.item, 50)}" for r in unknown[:3]) + ".\n"
            "까닭: 허락과 관련된 일은 확인하지 못한 채 지나가면 사용자가 정하지 않은 일이 정한 것처럼 남기 때문입니다.\n"
            "사용자가 하실 일: AI 가 이 항목을 짚어 여쭐 때 정하신 대로 답해 주십시오(한 번만 여쭙니다).\n"
            "AI 가 할 일: 사용자께 위 항목을 쉬운 말로 짚어 한 번 여쭙고, 답하신 새 말씀이 말씀기록에 쌓인 뒤 같은 명령을 다시 부릅니다. 답을 지어 적지 않습니다.")


TEXT_MEANING = {  # G12e: 말씀이 아니라 문서 글만 견주는 판정(말씀 번호가 없다 · 허락과 관련 없는 판정이라 못 하면 기록과 숫자로만 둔다)
    "important": "이 글의 줄이 사용자가 알아야 할 중요한 위험 · 모순 · 결정 요청이다(위험이나 결정 요청이 아닌 설명 · 사례 · 출처 목록은 아니다)",
    "same_feature": "이 작업 계획의 글이 사용자가 제외한 이 기능을 다른 말로 풀어 쓴 것이다(이름만 다른 같은 기능이면 참 · 닿기만 하는 다른 기능이거나 제외한 기능을 하지 않는다는 말이면 거짓)",
    "unapproved": "이 확정 요구의 문장 · 조건 · 확인 기준에 원문 줄에는 없는 목표치나 조건(수치가 아니어도 · 「빠르게」 가 「1초 안에」 가 된 것 · 없던 제약)이 더해졌다(원문을 쉬운 말로 풀거나 줄인 것이면 거짓)",
}


def verify_text(project, kind, item, shown=""):
    """G12e: 문서 글(item)이 TEXT_MEANING[kind] 에 드는지 작은 AI 가 가른다 → Result(ok = 든다 · no · unknown). 말씀 번호가 없다 · 같은 물음은 말씀대조기록.jsonl 이 캐시한다.
    judge 가 꺼짐 · 시간 초과 · 깨짐이면 unknown 이고 부르는 쪽이 지금의 낱말 검사로 물러난다(말씀대조기록.jsonl 에 「확인하지 못함」 이 남아 보고의 숫자가 된다)."""
    return verify_texts(project, kind, [item], shown)[0]


def verify_texts(project, kind, items, shown=""):
    """verify_text 의 여러 글 판: 캐시에 없는 글만 한 번에(BATCH 개씩) 물어 Result 목록(같은 차례)을 돌려준다."""
    results = [None] * len(items)
    cache = _cache(project)
    todo = []
    for i, item in enumerate(items):
        claim = Claim(kind, None, item)
        key = _key(claim, TEXT_MEANING[kind], shown)
        if key in cache:
            results[i] = Result(claim, "ok" if cache[key] == "맞음" else "no", "", "")
        else:
            todo.append((i, claim, key))
    for start in range(0, len(todo), BATCH):
        part = todo[start:start + BATCH]
        payload = "\n".join(f"[줄 {j}]\n주장: {TEXT_MEANING[kind]}\n항목: {_one_line(c.item, 1500)}\n앞 AI 답: {_one_line(shown[-BEFORE_SEND:], BEFORE_SEND) or '없음'}\n" for j, (_, c, _) in enumerate(part, 1))
        try:
            from ai_judge import judge
            got = judge("match", payload)
            verdicts = {int(k): v for k, v in got["results"].items() if isinstance(v, bool)} if isinstance(got, dict) and isinstance(got.get("results"), dict) else {}
        except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            verdicts = {}
        for j, (i, claim, key) in enumerate(part, 1):
            if j not in verdicts:
                results[i] = Result(claim, "unknown", "", "")
                _log(project, claim, key, "확인하지 못함", "판정을 받지 못해 낱말 검사로 물러났습니다")
            else:
                results[i] = Result(claim, "ok" if verdicts[j] else "no", "", "")
                _log(project, claim, key, "맞음" if verdicts[j] else "아님")
    return results


class Result:
    def __init__(self, claim, status, message="", said=""):
        self.claim, self.status, self.message, self.said = claim, status, message, said  # status = ok · no · unknown

    def __repr__(self):
        return f"Result({self.claim.kind}, {self.claim.n}, {self.status})"


def _one_line(text, limit):
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


def _key(claim, said, before):
    return hashlib.sha1("\n".join([claim.kind, MEANING.get(claim.kind, ""), claim.item, said, before]).encode("utf-8", "replace")).hexdigest()[:20]  # G6g: 물음 글이 바뀌면 옛 물음으로 가른 결과를 쓰지 않는다


def _cache(project):
    """말씀대조기록.jsonl 에서 이미 가른 줄 {키: 맞음 · 아님}(확인하지 못함은 담지 않아 다음에 다시 시도한다)."""
    found = {}
    try:
        with open(os.path.join(project, LOG_NAME), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("word_match:_cache", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 판정 결과는 없는 것으로 본다(다시 판정받는 쪽)
                if isinstance(row, dict) and row.get("결과") in ("맞음", "아님") and isinstance(row.get("키"), str):
                    found[row["키"]] = row["결과"]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("word_match:_cache", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 판정 결과만 돌려준다(없는 것은 다시 판정받는 쪽)
    return found


def _log(project, claim, key, outcome, why=""):
    row = {"at": datetime.now().isoformat(timespec="seconds"), "종류": claim.kind, "말씀": claim.n, "항목": _one_line(claim.item, 80), "키": key, "결과": outcome}
    if why:
        row["까닭"] = why
    try:
        with open(os.path.join(project, LOG_NAME), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as _err:  # 기록을 못 써도 판정은 돌려준다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("word_match:_log", _err, project)
        pass


def _message(claim, said, before=None):
    msg = f"〔말씀 {claim.n}〕 「{_one_line(said, 60)}」 은(는) 「{_one_line(claim.item, 60)}」 을(를) {WHAT[claim.kind]} 말씀으로 보이지 않습니다"
    ids = spoken_log.ITEM_ID.findall(claim.item or "")
    if before is not None and ids and not spoken_log.names_item(before, ids):  # 2026-12-08 산출물 검증: 번호 없이 묶어 여쭌 것이 거절 까닭인데 글이 말하지 않았음
        msg += f" — 앞 답이 이 항목의 번호({' · '.join(ids)})를 짚지 않았습니다. 번호를 적어 다시 여쭙니다"
    return msg


SECOND_LOOK = ("advance", "skip")  # shortcut: 넘어가기 · 넘어감 기록(skip · 2026-12-08 다섯 자녀에서 거절 뒤 다시 여쭤 받은 125건 가운데 102건)만 「아님」 을 한 번 더 묻는다(2026-12-02 체험: 같은 「네」 가 20번에 1번 아님 · 한 번의 흔들림이 사용자를 세움), 다른 종류에서 같은 일이 실측되면 더한다(올리기 허락 deploy 는 엄격한 쪽이라 넣지 않는다)


def _payload(batch, again=False):
    out = ["(같은 줄을 한 번 더 확인하는 물음입니다)\n"] if again else []  # 판정 AI 는 같은 글을 5분 동안 다시 부르지 않는다(ai_judge 캐시) → 글을 달리한다
    for i, (claim, said, before) in enumerate(batch, 1):
        out.append(f"[줄 {i}]\n주장: {MEANING[claim.kind]}\n항목: {_one_line(claim.item, {'shown': 1200, 'skip': 3000}.get(claim.kind, 200))}\n말씀: {_one_line(said, 500)}\n앞 AI 답: {_one_line(_focus(before, claim.item), BEFORE_SEND * 2) or '없음'}\n")
    return "\n".join(out)


def _focus(before, item):
    """앞 답의 끝 BEFORE_SEND 자 + 그 앞부분에서 이 항목의 번호(범위 포함)를 가리킨 줄(결함 6: 여러 요구를 한 번에 여쭌 질문의 앞쪽 항목이 잘리지 않게)."""
    tail = (before or "")[-BEFORE_SEND:]
    ids = spoken_log.ITEM_ID.findall(item or "")
    if not ids:
        return tail
    head = [ln for ln in (before or "")[:-BEFORE_SEND].splitlines() if spoken_log.names_item(ln, ids)]
    return ("\n".join(head)[-BEFORE_SEND:] + "\n…\n" + tail) if head else tail


def _ask(batch, again=False):
    """묶은 줄들을 작은 AI 에게 한 번에 → {줄 번호(1부터): 참 · 거짓} 또는 None(판정 못 함)."""
    try:
        from ai_judge import judge
        got = judge("match", _payload(batch, again))
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return None  # 작은 AI 판정이 오류로 끝나면 None(판정 못 함)을 돌려준다 · 부른 쪽이 「확인하지 못함」 으로 기록하고 되돌리지 않는다
    if not isinstance(got, dict) or not isinstance(got.get("results"), dict):
        return None
    try:
        return {int(k): v for k, v in got["results"].items() if isinstance(v, bool)}
    except (TypeError, ValueError) as _err:  # 글 · 숫자 · 시각 바꾸기가 안 맞으면 정상 갈림길(고장 아님)
        import error_log  # 잘못 적힌 설정이나 깨진 값은 기본값으로 넘어가되 오류기록에 남긴다(REQ-H07-71)
        error_log.note_broken("word_match:_ask", _err)
        return None  # 판정 결과의 줄 번호가 숫자가 아니면 None(판정 못 함)을 돌려준다


# Plan-결정장부 단계 D(2026-12-09 사용자 결정 · 장치분류 셈.md 말씀 판정 16번 가운데 오판 11번): 판정은 막지 않고 보이기만 한다.
# 막는 채로 두는 것 = 다섯 가지에 닿는 허락(위험 명령 · 배포 · 사용량 예산). 체험 말씀의 뜻 가르기(tried*)는 막는 판정이 아니라 부르는 쪽이 갈래를 고르는 데 쓰므로 그대로 돌려준다.
STILL_BLOCKS = ("danger", "deploy", "budget", "tried", "tried_ok", "tried_fix")


NOTICES = []  # 가장 최근 verify 가 알림으로 돌린 판정 글 — 쓰기 관문 · 단계 점검이 알림 글에 실어 AI 에게 보인다(표준 오류만으로는 훅에서 보이지 않음)


def verify(project, claims):
    """주장들을 말씀 원문 · 앞 AI 답과 대조한다 → Result 목록(같은 차례). STILL_BLOCKS 밖의 종류는 「아님」 · 「판정 못 함」 을 「맞음」 으로 돌려주고, 판정이 본 것은 알림으로 남긴다(표준 오류 · 말씀대조기록 · NOTICES)."""
    out = []
    del NOTICES[:]
    for r in _judge(project, claims):
        missing = r is not None and spoken_log.by_number(project, r.claim.n) is None  # 말씀기록에 없는 번호는 뜻 판정이 아니라 사실 확인이라 그대로 막는다(AI 가 말씀을 지어 적은 것)
        if r is not None and r.status == "no" and not missing:  # 사용자 결정 은 여쭌 것보다 적게 답한 말씀에 대한 결정 — 아무것도 여쭙지 않은 때의 말씀이 「아님」 이면 그대로 막는다(독립 검토 H3)
            import decision_ledger
            missing = any(d.get("말씀") == r.claim.n and d.get("요청") == decision_ledger.FIRST for d in decision_ledger.current(project).values())
        if r is not None and r.status in ("no", "unknown") and r.claim.kind not in STILL_BLOCKS and not missing:
            seen = r.message or f"〔말씀 {r.claim.n}〕 의 뜻을 판정하지 못했습니다"
            NOTICES.append(f"알림(막지 않음): 작은 AI 판정 — {seen}. 사용자께 「이렇게 알아들었습니다」 로 보이고, 틀렸다고 하시면 그 말씀대로 고칩니다.")
            sys.stderr.write(NOTICES[-1] + "\n")
            _log(project, r.claim, "", "알림만", seen)
            r = Result(r.claim, "ok", "", r.said)
        out.append(r)
    return out


def _judge(project, claims):
    """주장들을 말씀 원문 · 앞 AI 답과 대조한다 → Result 목록(같은 차례). 없는 번호는 모델을 부르지 않고 no."""
    results = [None] * len(claims)
    todo = []
    cache = _cache(project)
    for i, claim in enumerate(claims):
        row = spoken_log.by_number(project, claim.n) if isinstance(claim.n, int) else None
        if row is None:
            results[i] = Result(claim, "no", f"〔말씀 {claim.n}〕 은 말씀기록.jsonl 에 없는 말씀입니다", "")
            continue
        said, before = row["text"], spoken_log.before_of(project, claim.n)
        if claim.kind.startswith("tried"):  # 사진만 온 말씀은 AI 가 사진에서 읽은 것을 함께 보낸다(써 본 기록 판정에만 · 승인 같은 다른 판정에는 섞지 않는다)
            said = spoken_log.trial_said(project, row)
        key = _key(claim, said, before)
        if key in cache:
            ok = cache[key] == "맞음"
            results[i] = Result(claim, "ok" if ok else "no", "" if ok else _message(claim, said, before), said)
        else:
            todo.append((i, claim, said, before, key))
    began = time.monotonic()
    try:
        budget = float(os.environ.get("FRAMEWORK_MATCH_BUDGET") or BUDGET)
    except ValueError as _err:  # 설정 값이 숫자가 아니면 기본값을 쓴다
        import error_log  # 잘못 적힌 설정이나 깨진 값은 기본값으로 넘어가되 오류기록에 남긴다(REQ-H07-71)
        error_log.note_broken("word_match:verify", _err)
        budget = BUDGET
    for start in range(0, len(todo), BATCH):
        part = todo[start:start + BATCH]
        answer = None if time.monotonic() - began >= budget else _ask([(c, s, b) for _, c, s, b, _ in part])  # 예산을 다 썼으면 부르지 않는다(확인하지 못함 = 지금의 번호 검사로)
        for j, (i, claim, said, before, key) in enumerate(part, 1):
            if answer is None or j not in answer:
                results[i] = Result(claim, "unknown", "", said)
                _log(project, claim, key, "확인하지 못함", "판정을 받지 못해 번호 검사만 했습니다")
            else:
                ok = answer[j]
                if not ok and claim.kind in SECOND_LOOK:
                    ok = bool((_ask([(claim, said, before)], again=True) or {}).get(1))
                results[i] = Result(claim, "ok" if ok else "no", "" if ok else _message(claim, said, before), said)
                _log(project, claim, key, "맞음" if ok else "아님")
    return results


CARRY_MEANING = "사용자가 이미 승인한 문서의 이 고침이 기능 · 화면에 보이는 글 · 비용 · 다섯 결정 영역에 닿지 않는 그 밖의 고침(파일 범위 · 차례 · 표기)이다"


def verify_change(project, item, shown=""):
    """G7a(REQ-H07-221 · 222): 승인한 문서의 고침(달라진 줄만 적은 item)이 「그 밖의 고침」 인지 만들지 않은 작은 AI 가 가른다 → Result(ok = 승인이 이어져도 됨 · no · unknown).
    shown = 앞 AI 답(있으면 맥락). 판정이 꺼짐 · 시간 초과 · 답이 깨지면 unknown 이고, 부르는 쪽이 다시 승인받는 쪽(안전한 쪽)으로 둔다. 같은 물음은 말씀대조기록.jsonl 이 캐시한다. 말씀 번호가 없다."""
    claim = Claim("carry", None, item)
    key = _key(claim, CARRY_MEANING, shown)
    cached = _cache(project).get(key)
    if cached:
        return Result(claim, "ok" if cached == "맞음" else "no", "", "")
    payload = f"[줄 1]\n주장: {CARRY_MEANING}\n항목: {_one_line(item, 3000)}\n앞 AI 답: {_one_line(shown[-BEFORE_SEND:], BEFORE_SEND) or '없음'}\n"
    try:
        from ai_judge import judge
        got = judge("carry", payload)
        verdict = got["results"].get(1) if isinstance(got, dict) and isinstance(got.get("results"), dict) else None
    except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    if not isinstance(verdict, bool):
        _log(project, claim, key, "확인하지 못함", "판정을 받지 못해 다시 승인받는 쪽으로 뒀습니다")
        return Result(claim, "unknown", "", "")
    _log(project, claim, key, "맞음" if verdict else "아님")
    return Result(claim, "ok" if verdict else "no", "", "")


def verify_ask(project, questions, reason="", kind="ask"):
    """G7e2(REQ-H07-218 · 새-중-2): 답의 질문들(questions) 가운데 「승인한 계획대로 진행해도 되는지」 만 묻는 절차 허락이 있는지 작은 AI 가 가른다 → True(있음) · False(모두 사용자 몫) · None(판정을 받지 못함 · 켜지 않음).
    reason = 답에 적힌 「여쭙는 까닭」 (AI 가 쓴 것이라 맥락일 뿐). 질문이 없으면 부르지 않는다. 같은 글은 ai_judge 가 한 번만 부른다."""
    qs = [q for q in (questions or []) if isinstance(q, str) and q.strip()][:6]
    if not qs:
        return None
    payload = "\n".join(f"[줄 {i}]\n질문: {_one_line(q, 300)}\n여쭙는 까닭(AI 가 적음): {_one_line(reason, 200) or '없음'}\n" for i, q in enumerate(qs, 1))
    claim = Claim(kind, None, qs[0])  # kind = ask(개발 단계 · 승인한 작업 계획 안) · doc_ask(문서 단계 · REQ-H07-193)
    try:
        from ai_judge import judge
        got = judge(kind, payload)
        verdicts = got["results"] if isinstance(got, dict) and isinstance(got.get("results"), dict) else None
    except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdicts = None
    if not verdicts or not any(isinstance(v, bool) for v in verdicts.values()):
        try:
            from ai_judge import enabled
            if enabled():  # 판정이 아예 꺼진 설치는 답마다 기록을 쌓지 않는다(켜졌는데 받지 못한 때만 남김)
                _log(project, claim, _key(claim, reason, "|".join(qs)), "확인하지 못함", "판정을 받지 못해 되돌리지 않았습니다")
        except Exception as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass  # 판정이 켜졌는지 알 수 없으면 「확인하지 못함」 기록만 건너뛴다 · 아래 return None(판정 못 함)은 그대로다
        return None
    return any(v is True for v in verdicts.values())


# ── 문서에서 주장 뽑기 ───────────────────────────────────────────────────────


def _numbers(body):
    import idea_check
    return sorted({int(n) for n in idea_check.SPOKEN_LINK.findall(body)})


def record_claims(text):
    """구상기록.md 의 [확정] 줄."""
    import idea_check
    out = []
    for line in text.splitlines():
        m = idea_check.RECORD_ITEM.match(line)
        if m and m.group(1).strip() == "확정":
            item = idea_check.LINK.sub("", m.group(2)).strip()
            out += [Claim("adopt", n, item) for n in _numbers(m.group(2))]
    return out


def summary_claims(text):
    """구상요약.md 의 「확정」 칸 줄."""
    import idea_check
    out = []
    for line in idea_check._section_text(text, "확정").splitlines():
        body = re.sub(r"^[-*]\s+", "", line.strip())
        if body and body != "없음":
            item = idea_check.LINK.sub("", body).strip()
            out += [Claim("adopt", n, item) for n in _numbers(body)]
    return out


def priority_claims(text):
    """설계계획.md 의 「우선순위:」 줄."""
    import idea_check
    from idea_gate import PRIORITY_LINE
    out = []
    for line in text.splitlines():
        if PRIORITY_LINE.match(line):
            item = idea_check.LINK.sub("", line).strip()
            out += [Claim("priority", n, item) for n in _numbers(line)]
    return out


def _shown_in_answer(project, n, feature):
    """그 말씀(번호 n) 바로 앞 AI 답에 기능 이름이 있는가(공백을 뺀 글 포함)."""
    try:
        before = spoken_log.before_of(project, n) or ""
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return False  # 앞 답을 못 읽으면 기능 이름을 보이지 않은 것(False)으로 본다
    return bool(feature) and re.sub(r"\s+", "", feature) in re.sub(r"\s+", "", before)


def spec_claims(text, project=None):
    """사람용명세.md 의 빠진 칸 허락 줄 · 확인·승인 범위 표의 줄."""
    import idea_check
    import idea_scope
    out, feature = [], ""
    for line in text.splitlines():
        fm = re.match(r"^###\s*기능\s*[:：]\s*(.*?)\s*$", line)
        if fm:
            feature = re.sub(r"\s*〔[^〔〕]*〕\s*$", "", fm.group(1)).strip()
        elif re.match(r"^#{1,3}\s", line):
            feature = ""
        wm = idea_check.WAIVER.match(line)
        if wm and feature:
            out.append(Claim("waiver", int(wm.group(2)), f"기능 「{feature}」 의 「{wm.group(1).strip()}」 칸을 비워 두거나 빼도 된다"))
    rows = idea_scope.parse(text) or []
    whole = set()  # G6h2 중-1: 「전체 승인」 줄이 가리키는 말씀 — 같은 말씀으로 채운 기능 줄은 전체 승인 판정(scope_all)이 대신 가른다(맞음이면 기능 줄도 채워진 것 · 호출도 늘지 않는다)
    for r in rows:
        m = idea_scope.WORD_CELL.search(r.get("말씀", ""))
        if m and r.get("범위", "") == "전체" and r.get("상태", "") == "승인":
            whole.add(int(m.group(1)))
    for r in rows:
        m = idea_scope.WORD_CELL.search(r.get("말씀", ""))
        status, scope = r.get("상태", ""), r.get("범위", "")
        if not m or status not in ("확인함", "승인"):
            continue
        if scope == "전체" and status == "승인":
            out.append(Claim("scope_all", int(m.group(1)), "사람용 명세 전체"))
        elif scope.startswith("기능"):
            name = re.sub(r"^기능\s*[:：]\s*", "", scope).strip()
            # G6i 새-중-5: 전체 승인이 채우는 것은 그 말씀의 앞 AI 답에 보인 기능뿐이다(project 를 모르면 지금처럼 같은 말씀이면 채움) · 앞 답에 없던 기능은 따로 확인한다
            if int(m.group(1)) in whole and (project is None or _shown_in_answer(project, int(m.group(1)), name)):
                continue
            out.append(Claim("scope_feature", int(m.group(1)), "기능 「" + name + "」"))
    return out


EXTRACTORS = {"구상기록.md": record_claims, "구상요약.md": summary_claims, "설계계획.md": priority_claims, "사람용명세.md": spec_claims}


def new_claims(target, old, new, project=None):
    """target 문서의 쓰기 뒤 글(new)에서 쓰기 전(old)에는 없던 주장."""
    raw = EXTRACTORS[target]
    pull = (lambda t: raw(t, project)) if raw is spec_claims else raw
    before = set(pull(old)) if old else set()
    seen, out = set(), []
    for c in pull(new):
        if c not in before and c not in seen:
            seen.add(c)
            out.append(c)
    return out


# ── 부르는 곳이 쓰는 묶음 함수 ────────────────────────────────────────────────


def block_text(bad):
    """막을 때 보이는 글(코드를 모르는 사용자와 AI 가 읽고 바로 고칠 수 있게)."""
    hows = list(dict.fromkeys(HOW[r.claim.kind] for r in bad))
    return ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            "무슨 일: 문서의 아래 줄이 「사용자가 정하셨다」고 가리킨 말씀이 그 내용을 정하신 말씀으로 보이지 않습니다(작은 AI 가 말씀 원문과 바로 앞 AI 질문을 견주어 봤습니다).\n"
            + "".join(f"- {r.message}\n" for r in bad[:5]) +
            "까닭: 정하신 것만 확정으로 적는다는 약속 때문입니다. 번호가 말씀기록에 있어도 다른 이야기를 한 말씀이면 정하신 것이 아닙니다.\n"
            "사용자가 하실 일: 하실 일이 없습니다. AI 가 여쭐 때 정하신 대로 답해 주십시오.\n"
            "AI 가 할 일: " + " / ".join(hows) + " 말씀을 지어 적지 않습니다.")


def unchecked_text(unknown):
    return ("알림: 아래 줄이 가리키는 말씀이 그 내용을 정하신 말씀인지 확인하지 못했습니다(작은 AI 판정을 받지 못해 말씀 번호가 말씀기록에 있는지만 봤습니다) — "
            + " · ".join(f"〔말씀 {r.claim.n}〕 {_one_line(r.claim.item, 40)}" for r in unknown[:5])
            + ". 사용자께 이 내용이 정하신 대로 맞는지 한 번 더 보이고 확인받으십시오.")


def check(project, claims):
    """→ (아님 결과 목록, 확인하지 못한 사용자 통제 결과 목록)."""
    if not claims:
        return [], []
    results = verify(project, claims)
    return [r for r in results if r.status == "no"], [r for r in results if r.status == "unknown" and r.claim.kind in USER_CONTROL + ("waiver",)]  # G12e REQ-H04-27: 빈 칸 허락의 판정 못 함도 사용자께 알리고(아래 gate · stage_check 가 켜 둔 판정이면 한 번 여쭘)


def gate(project, target, old, new):
    """쓰기 관문: target 문서에 새로 생기는 주장을 대조 → (막는 글 또는 "", 알림 글 또는 "")."""
    if target not in EXTRACTORS or not os.path.exists(os.path.join(project, spoken_log.LOG_NAME)):
        return "", ""
    bad, unknown = check(project, new_claims(target, old, new, project))
    if unknown and not bad:  # G12e REQ-H04-27: 빈 칸 허락의 판정을 켜 두고도 못 받았으면 그 칸을 짚어 사용자께 한 번 여쭙고 새 말씀을 받는다(꺼진 설치는 알림만)
        held = ask_once(project, f"waiver:{target}:" + "|".join(sorted(r.claim.item for r in unknown if r.claim.kind == "waiver")), [r for r in unknown if r.claim.kind == "waiver"])
        if held:
            return held, ""
    notes = ([unchecked_text(unknown)] if unknown and not bad else []) + ([] if bad else list(NOTICES))
    return (block_text(bad) if bad else ""), "\n".join(notes)


STAGE_FILES = {"구상": ("구상요약.md", "구상기록.md"), "사람용 명세": ("사람용명세.md",), "설계 계획": ("설계계획.md",)}


def stage_check(project, stage):
    """단계 전환: 그 단계의 문서에 적힌 주장을 모두 대조(쓰기 관문에서 이미 가른 줄은 캐시) → (문제 글 목록, 알림 글 목록)."""
    if not os.path.exists(os.path.join(project, spoken_log.LOG_NAME)):
        return [], []
    claims = []
    for name in STAGE_FILES.get(stage, ()):
        try:
            with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
                text = f.read().replace("\r\n", "\n")
                claims += EXTRACTORS[name](text, project) if name == "사람용명세.md" else EXTRACTORS[name](text)
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("word_match:stage_check", _err, project)
            continue  # 못 읽는 문서 하나는 이번 대조에서 뺀다 · 나머지 문서는 그대로 대조한다
    have = {r["n"] for r in spoken_log.read(project)}
    # shortcut: 말씀기록에 없는 번호는 여기서 다루지 않는다(쓰기 관문 idea_gate 의 번호 검사가 하는 일이고, 단계 옮기기는 지금까지 번호 존재를 보지 않았다), 고칠 때 = 단계 옮기기 검사에도 번호 존재를 넣을 때
    bad, unknown = check(project, [c for c in dict.fromkeys(claims) if c.n in have])
    problems = [f"{r.message} — {HOW[r.claim.kind]}" for r in bad]
    waivers = [r for r in unknown if r.claim.kind == "waiver"]
    held = ask_once(project, f"waiver:{stage}:" + "|".join(sorted(r.claim.item for r in waivers)), waivers) if waivers and not bad else ""  # G12e REQ-H04-27
    if held:
        problems.append(held)
    return problems, ([unchecked_text(unknown)] if unknown else []) + list(NOTICES)
