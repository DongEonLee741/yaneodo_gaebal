"""대화 흐름 검사(G2 · 도구에 묶이지 않음 · 파이썬 표준 라이브러리만).

부르는 곳 = adapters/claude-code/answer_hook.py 의 pending_reasons(답 끝 훅과 화면 훅이 같이 씀). 시험 = adapters/claude-code/test_final_g2.py.
- 알아들은 것: 「알아들은 것:」 줄이 바로 앞 사용자 말씀을 그대로(또는 오타만 고쳐) 옮긴 글이면 되돌린다(체험 2026-11-08: 36번 중 33번이 옮겨 적기였다).
"""
import difflib
import json
import os
import re

import spoken_log

ECHO_RATIO = 0.8  # 닮은 정도 문턱 — 체험의 실제 짝에서 옮겨 적은 것은 0.87 이상, 말씀을 정리한 것은 0.70 이하였다(제작 기록 3절)
ECHO_RATIO_SHORT = 0.86  # G6a 하-1: 짧은 말씀(글자와 숫자 SHORT_SAID 자 미만)은 끝말만 다른 정상 풀어 쓰기(「승인합니다」 ← 「승인하셨습니다」 0.83)가 문턱을 넘으므로 문턱을 올린다 — 옮겨 적은 것은 0.87 이상
SHORT_SAID = 30
ECHO_QUOTE_EXTRA = 12  # 말씀을 통째로 담고 덧붙인 글자가 이만큼 이하이면(「…」라고 하셨습니다 꼴) 옮긴 것으로 본다
ECHO_QUOTE_MIN = 4  # 그 포함 검사는 말씀이 이 글자 수 이상일 때만(「네」 한 글자는 포함 검사에 걸리지 않게)
COMPARE_CAP = 1500  # 너무 긴 글은 앞부분만 견준다(견주는 시간을 묶음)
ECHO_RUN_MIN = 22  # G7e2: 일부 베끼기 검사에서 한 덩어리로 치는 연달아 겹친 글자 구간의 최소 길이 — 체험 원자료의 정상 답이 하나도 걸리지 않는 가장 작은 값(제작 기록 21 이하에서는 정상 답 하나가 걸림)


def _squeeze(text):
    """공백과 문장 부호를 뺀 글(글자와 숫자만)."""
    return re.sub(r"[\W_]+", "", text or "")


def understood_text(answer):
    """답의 「알아들은 것:」 줄 머리부터 「제 생각:」 줄 머리 앞까지의 글(표시 뒤 글) — 없으면 빈 글."""
    from answer_shape import LABELS
    out, inside = [], False
    for line in (answer or "").splitlines():
        m = LABELS["알아들은 것"].match(line)
        if m and not inside:
            inside = True
            out.append(line[m.end():])
        elif inside:
            if LABELS["제 생각"].match(line):
                break
            out.append(line)
    return "\n".join(out).strip()


# shortcut: 두 글을 글자 수준으로만 견줌(같은 뜻을 다른 낱말로 옮겨 적은 것은 못 가리고, 정리했는지 · 앞 질문을 풀어 썼는지는 보지 않음), 놓침이 실제로 나오면 문턱을 올리거나 작은 AI 판정을 붙인다
def is_echo(line, said):
    """「알아들은 것」 줄이 사용자 말씀을 옮겨 적은 것인가: 글자만 남긴 두 글의 닮은 정도가 문턱 이상이거나, 말씀을 통째로 담고 덧붙인 글이 짧다."""
    a, b = _squeeze(line)[:COMPARE_CAP], _squeeze(said)[:COMPARE_CAP]
    if not a or not b:
        return False
    if difflib.SequenceMatcher(None, a, b).ratio() >= (ECHO_RATIO_SHORT if len(b) < SHORT_SAID else ECHO_RATIO):
        return True
    if len(b) >= ECHO_QUOTE_MIN and b in a and len(a) - len(b) <= ECHO_QUOTE_EXTRA:
        return True
    if len(b) < SHORT_SAID:  # 짧은 말씀(「네」 · 「승인합니다」)은 일부 베끼기 검사 밖 — 겹칠 글이 짧아 정상 풀어 쓰기와 가르지 못한다
        return False
    blocks = difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()  # G7e2: 말씀 일부를 그대로 옮기고 앞뒤에 글을 붙인 줄 — 연달아 겹친 구간(ECHO_RUN_MIN 자 이상)의 합이 말씀의 절반을 넘으면 따라 쓴 것
    return sum(blk.size for blk in blocks if blk.size >= ECHO_RUN_MIN) * 2 > len(b)


ECHO_REASON = ("「알아들은 것:」 줄이 사용자의 마지막 말씀을 거의 그대로 옮겨 적은 글입니다. 이 줄은 말씀을 따라 쓰는 곳이 아니라, 무엇을 어떻게 하려는 말씀으로 "
               "이해했는지를 AI 말로 풀어 쓰는 곳입니다. 「네」 같은 짧은 동의는 앞 질문이 무엇이었고 무엇에 동의하신 것인지를 풀어 쓰십시오. "
               "(예: 말씀이 「닉네임만 주는 걸로 합시다」이면 「점수 대신 닉네임만 보이게 하자는 뜻으로 알아들었습니다」.)")


def echo_reasons(answer, project):
    """첫 답의 「알아들은 것」이 마지막 사용자 말씀을 옮긴 글이면 되돌릴 까닭 목록, 아니면 빈 목록(말씀 기록이 없으면 맞춰 볼 것이 없어 지나감)."""
    line = understood_text(answer)
    if not line:
        return []
    said = spoken_log.read(project)
    if not said:
        return []
    return [ECHO_REASON] if is_echo(line, said[-1]["text"]) else []


def _questions(answer):
    """코드 울타리 밖 · 「…」 인용 밖에서 물음표로 끝나는 문장들(한 줄 안에서는 마지막 마침표 뒤 문장만)."""
    from answer_shape import _parse
    lines, _first, _has_map, _judged, outside = _parse(answer)
    quote = re.compile(r"「[^」]*」")
    out = []
    for i in outside:
        for chunk in re.findall(r"[^?？\n]*[?？]", quote.sub("", lines[i])):
            out.append(re.split(r"(?<=[.!。])\s+", chunk.strip())[-1])
    return out


YES_STREAK = 3  # 「네」만 이만큼 이어진 뒤에도 내용 질문을 하나씩 하면 되돌린다(체험 말씀 17 ~ 22 는 여섯 번 이어졌다 · 「네」 셈의 점검 알림은 네 번째)
APPROVAL_Q = re.compile(r"승인|넘어가|넘어갈|다음 단계|진행해도|시작해도|이대로|동의하시|맞습니까|맞나요")  # 문서 승인 · 넘어가기를 묻는 질문은 내용 질문이 아니다(묶지 않는다)
BATCH_REASON = ("사용자께서 「네」만 이어서 대답하셨는데 내용 질문을 또 하나씩 하고 있습니다. 같은 종류의 남은 세부 사항을 모두 묶어 각각 추천안을 붙여 한 번에 보이고, "
                "「고칠 것만 말씀해 주세요」로 한 번만 여쭈십시오. 질문은 답 맨 끝에 그 한 줄만 둡니다. "
                "기능의 사실과 뜻이 달라지는 큰 쟁점이면 그 질문만 그대로 하나씩 여쭈어도 됩니다(이 지적은 한 번만 합니다).")


# shortcut: 「네」 몇 번인지와 질문이 승인 · 넘어가기 질문이 아닌지만 낱말로 봄(질문이 정말 같은 종류의 세부 사항인지, 큰 쟁점인지는 못 봄 — 큰 쟁점은 되돌린 뒤 그대로 다시 여쭈면 지나감), 오탐이 실제로 나오면 문턱이나 낱말을 고친다
def batch_reasons(answer, project):
    """사용자 말씀이 짧은 동의로 YES_STREAK 번 이어졌는데 답이 승인 · 넘어가기가 아닌 질문을 하고 「고칠 것만」으로 묶지도 않았으면 되돌릴 까닭 목록."""
    from decision_gate import bare_yes
    streak = 0
    for row in reversed(spoken_log.read(project)):
        if not bare_yes(row["text"]):
            break
        streak += 1
    if streak < YES_STREAK or "고칠 것만" in (answer or ""):
        return []
    asked = [q for q in _questions(answer) if not APPROVAL_Q.search(q)]
    return [BATCH_REASON] if asked else []


APPROVE_SAY = re.compile(r"승인|넘어갑|넘어가세요|넘어가죠|진행하세요|진행해 ?주|진행합니다|확정합니다|동의합니다")
NOT_APPROVE_SAY = re.compile(r"않|말고|말아|못|아직|안 |취소|보류|아니|[?？]")
PROCEED_Q = re.compile(r"넘어가도|넘어갈까|넘어가시겠|넘어갈지|진행해도|진행할까|진행하시겠|시작해도|시작할까|시작하시겠|이어서\s*(?:진행|할|시작)|이어\s*가도|이어가도|다음 단계로\s*(?:가도|갈까|갈지)")
PROCEED_REASON = ("사용자께서 방금 승인하셨습니다. 승인 말씀 하나로 넘어가기까지 받은 것이니 다시 넘어가도 되는지 묻지 않고, 기록을 남긴 뒤 다음 단계 일을 이어 가십시오. "
                  "(새로 정할 내용이 있으면 그 내용만 여쭙습니다.)")
STOP_REASON = ("사용자께서 방금 승인하셨는데 이번 턴에 한 일이 없고 이어 갈 일도 묻지 않은 채 끝났습니다. 승인 뒤에는 멈추지 말고 기록(단계 옮기기 등)을 남긴 뒤 "
               "다음 단계 일을 바로 시작하십시오. 다음 일에 사용자께 정하실 것이 있으면 그것만 여쭙습니다.")


AFFIRM_SAY = re.compile(r"넘어가(?:요|죠|자)|이대로|진행해|해 ?주세요|좋아요|좋습니다|그렇게|그래요|합시다|해요")  # 질문에 대한 대답으로 쓰이는 말(앞 질문이 승인 · 넘어가기를 물었을 때만 승인으로 본다)
CHANGE_SAY = re.compile(r"그런데|하지만|근데|다만|대신|빼 ?주|바꿔|고쳐|추가|넣어|필요해|기능|화면|버튼")  # 대답이 아니라 새 요청 · 고쳐 달라는 말
ANSWER_MAX = 40  # 글자와 숫자만 센 길이가 이보다 길면 질문에 대한 짧은 대답이 아니라 새 말씀이다


def asked_to_proceed(before):
    """바로 앞 AI 답이 승인 · 넘어가기를 물었는가(코드 울타리 · 인용 밖에서 물음표로 끝나는 문장 가운데 승인 · 넘어가기 낱말이 있음)."""
    return any(APPROVAL_Q.search(q) or PROCEED_Q.search(q) for q in _questions(before or ""))


# shortcut: 대답인지를 길이(ANSWER_MAX)와 요청 낱말(CHANGE_SAY)로만 가름(긴 승인 말씀 · 「화면」 이 든 짧은 승인은 놓침 — 놓치면 승인 뒤 되돌림이 안 걸릴 뿐 막지는 않음), 오탐 · 놓침이 실제로 나오면 낱말을 고친다
def approval_saying(text, before=None):
    """말씀이 승인한다는 뜻의 말씀인가. before(말씀 바로 앞 AI 답)를 주면: 앞 답이 승인 · 넘어가기를 물었고(asked_to_proceed) 말씀이 그에 대한 짧은 긍정 대답일 때만 참 — 앞 답을 모르면(빈 글) 넘겨 짚지 않고 거짓.
    before 를 안 주면(None) 옛 꼴: 승인 · 넘어감 낱말이 있고 부정 · 물음 · 보류가 없으면 참. 「네」 하나도 앞 질문이 승인 · 넘어가기였으면 승인이다(G6a 중-1 · 하-2)."""
    text = text or ""
    if NOT_APPROVE_SAY.search(text):
        return False
    if before is None:
        return bool(APPROVE_SAY.search(text))
    from decision_gate import bare_yes
    if len(_squeeze(text)) > ANSWER_MAX or CHANGE_SAY.search(text) or not (APPROVE_SAY.search(text) or AFFIRM_SAY.search(text) or bare_yes(text)):
        return False
    return asked_to_proceed(before)


# shortcut: 승인 말씀인지와 넘어가도 되는지 묻는 질문인지를 낱말로 봄(질문이 새 내용을 묻는 것인지, 도구를 안 부른 턴이 정말 멈춘 것인지는 못 봄 — 질문이 있으면 멈춘 것으로 세지 않음), 기록(transcript)을 못 읽으면 지나감, 고칠 때 = 오탐이 실제로 나올 때 낱말을 고친다
def after_approval_reasons(answer, project, transcript_path=None):
    """3회차 흐름을 켠 프로젝트에서 마지막 말씀이 승인인데 (1) 넘어가도 되는지 다시 묻거나 (2) 도구도 질문도 없이 멈추면 되돌릴 까닭 목록."""
    try:
        from work_plan import flow_on
        if not flow_on(project):
            return []
    except Exception as _err:  # 흐름을 켰는지 못 읽으면 이 검사를 건너뛴다(빈 목록) · 답 끝 훅은 되돌림을 요청하는 보조 검사라 읽기 실패가 사용자 일을 막지 않는다 · 건너뛴 답은 승인 뒤 되묻기 검사 없이 지나간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []
    said = spoken_log.read(project)
    if not said or not approval_saying(said[-1]["text"], spoken_log.before_of(project, said[-1]["n"])):  # 앞 AI 질문을 모르면 승인으로 넘겨 짚지 않는다
        return []
    asked = _questions(answer)
    if any(PROCEED_Q.search(q) and not re.search(r"승인|확인|동의", q) for q in asked):
        return [PROCEED_REASON]
    if asked:
        return []
    try:
        from answer_claims import turn_tools
        from stage_guard import STAGES, current
        if current(project) == STAGES[-1]:
            return []  # 마지막 단계에서는 이어 갈 다음 단계가 없다
        if turn_tools(transcript_path) == []:  # 기록을 읽었고 이번 턴에 부른 도구가 없다(읽지 못하면 None)
            return [STOP_REASON]
    except Exception as _err:  # 기록 · 단계 모듈을 못 읽으면 멈춤 검사를 건너뛴다(빈 목록) · 보조 검사라 막지 않는다(앞의 같은 까닭)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    return []


# G7c REQ-H07-218 · 219: 개발 단계에서 승인한 작업 계획이 끝나지 않았으면 절차 허락을 묻지 않고, 앞 차례가 끊겼으면 어디까지 했는지를 첫머리에 쓴다.
PROC_REASON = ("승인하신 작업 계획이 아직 끝나지 않았는데 「계속해도 될까요 · 맡겨도 될까요 · 넘어가도 될까요」 처럼 절차 허락을 묻고 답을 끝냈습니다. "
               "먼저 이 질문이 사용자께서만 정하실 일(써 보기 · 올리기 허락 · 돈 · 개인정보 · 바깥 전송 같은 위험한 일의 허락 · 승인한 내용을 바꿀 때의 승인)인지 보십시오. "
               "정말 그런 일이면 그 질문 하나와 「여쭙는 까닭:」 줄에 그 몫을 적어 다시 쓰십시오. 그렇지 않고 절차 허락일 뿐이면 승인하신 작업 계획이 이미 계속하라는 뜻이므로 "
               "묻지 말고 다음 작업을 바로 이어 가며, 방금 한 일과 다음에 할 일은 보고에 적으십시오.")
RESUME_SAID = re.compile(r"까지\s*(?:했|해\s*[뒀둔두]|끝|마쳤|만들|고쳤|진행|완료|와\s*있)|지난\s*(?:답|차례|턴)|끊(?:겼|긴|어졌)|중간에\s*(?:멈|끊)")
RESUME_REASON = ("앞 차례가 도구 호출만 하다 답 없이 끊겼는데 이 답의 첫머리에 어디까지 했는지가 없습니다. 첫 두세 줄 안에 「지난 차례에서 어디까지 했고, 이번에 무엇부터 잇는지」를 쉬운 말로 먼저 쓰십시오"
                 "(어디까지 했는지가 첫머리에 있어야 사용자께서 재촉하지 않고도 진행을 아십니다).")


def _plan_unfinished(project):
    """개발 단계이고 작업 계획 승인이 있으며 장부에 끝나지 않은 작업이 있는가."""
    try:
        import usage_budget
        import scope_guard
        if not usage_budget.in_development(project) or usage_budget.PLAN not in usage_budget._approvals(project):
            return False
        return any((r.get("진행 상태") or "").strip() != "끝" for r in scope_guard.rows(project))
    except Exception as _err:  # 작업 계획 상태를 못 읽으면 끝나지 않은 계획이 없는 것으로 본다(거짓) · 절차 허락 되돌림 검사를 건너뛰며 보조 검사라 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return False


def _reason_line(answer):
    """답의 「여쭙는 까닭:」 줄 글(없으면 빈 글) — 판정에 맥락으로만 건넨다."""
    m = re.search(r"여쭙는\s*까닭\s*[:：]\**\s*(.*)", answer or "")
    return m.group(1).strip() if m else ""


# shortcut: 절차 허락인지 사용자 몫 질문인지를 작은 AI 판정(ask)으로만 가른다 — 판정이 꺼졌거나 받지 못하면 두 단계 모두 「여쭙는 까닭」 없는 질문을 되돌린다(아래 _proc_words · 문서 단계는 문서 승인 넷을 묻는 질문을 뺌), 판정이 절차 허락이라 했는데 실은 사용자 몫이면 되돌린 뒤 「여쭙는 까닭」 을 적어 다시 쓰면 지나간다(다시 쓴 답은 보지 않음), 고칠 때 = 사용자 몫 질문이 절차 허락으로 잘못 판정돼 지나간 일이 실측될 때 판정 지시문을 다듬는다
DOC_PROC_REASON = ("문서 단계에서 사용자께 허락을 구하는 절차는 구상 요약 확인과 사람용 명세 승인뿐인데(2026-11-25 바뀜 · 예전 = 문서 승인 넷), 「시작해도 될까요 · 넘어가도 될까요 · 저장을 먼저 해도 될까요」 처럼 "
                   "절차 허락만 묻고 답을 끝냈습니다. 구상 요약과 사람용 명세는 문서를 보이며 승인과 다음 단계로 넘어가기를 한 번에 여쭙고, 기계용 명세 · 설계 계획 · 작업 계획은 승인을 여쭙지 말고 내용 점검으로 확정해 알리며, 그 밖의 절차는 묻지 말고 바로 해 나가며 한 일은 보고에 적으십시오"
                   "(내용을 고르는 질문 · 돈 · 개인정보 · 되돌리기 어려운 일이면 그 질문 하나와 「여쭙는 까닭:」 줄에 그 몫을 적어 다시 씁니다).")
DOC_STAGES = ("구상", "사람용 명세", "기계용 명세", "설계 계획", "작업 계획")


def _doc_stage(project):
    """지금 단계가 문서 단계(구상 ~ 작업 계획)인가(단계 기록을 못 읽으면 거짓 · 보조 검사라 막지 않는다)."""
    try:
        from stage_guard import current
        return current(project) in DOC_STAGES
    except Exception as _err:  # 단계를 못 읽으면 문서 단계가 아닌 것으로 본다(거짓) · 이 검사를 건너뛸 뿐 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return False


def procedure_ask_reasons(answer, project):
    """REQ-H07-218: 승인한 작업 계획이 끝나지 않은 개발 단계에서, 사용자 몫 넷이 아닌 절차 허락 질문을 하고 끝난 답이면 되돌릴 까닭 목록(질문이 있을 때만 판정을 부른다).
    REQ-H07-193 · 194(2026-11-19): 문서 단계(구상 ~ 작업 계획)에서도 문서 승인 넷이 아닌 절차 허락 질문이면 되돌린다(판정 종류 doc_ask)."""
    if _plan_unfinished(project):
        kind, reason = "ask", PROC_REASON
    elif _doc_stage(project):
        kind, reason = "doc_ask", DOC_PROC_REASON
    else:
        return []
    questions = _questions(answer)
    # REQ-H07-194(2026-11-23 jb5 판정): 넘어가기를 「따로 여쭙겠다」 고 미루는 답은 물음표가 없어도 되돌린다(요약 확인과 넘어가기는 한 번에 여쭙는 것이 규칙)
    if SPLIT_LATER.search(answer):
        return [reason]
    # 개발 단계: 물음표 문장만 떼어 넘기면 「오케이?」 처럼 앞 문장 없이는 뜻을 모르고, 물음표 없는 허락 청하기(「…해도 될지 여쭙니다」)는 판정에 안 넘어갔다(다섯째 판정 · 2026-11-22)
    # → 묻거나 청하는 줄을 줄째로 판정에 넘긴다(판정이 내용 질문인지 절차 허락인지 가름)
    lines = _ask_lines(answer) if kind == "ask" else []
    if not questions and not lines:
        return []
    # REQ-H07-194 · 200(2026-11-22 판정 결과): 같은 승인을 다시 받으려는 질문과 첫 저장 허락 질문은 판정과 상관없이 절차 허락이다(작은 AI 가 「한 번 더 승인」 을 사용자 몫으로 잘못 가른 일이 실측됨)
    if any(REAPPROVE.search(q) for q in list(questions) + _ask_lines(answer)):
        return [reason]
    # REQ-H07-194(2026-11-23 jb3 판정): 요약이 맞는지와 넘어가도 되는지를 두 질문으로 따로 물으면 판정과 상관없이 되돌린다(한 번에 여쭙는 것이 규칙)
    if any(CONFIRM_Q.search(q) for q in questions) and any(PROCEED_Q.search(q) and not CONFIRM_Q.search(q) for q in questions):
        return [reason]
    verdict = None
    try:
        import word_match
        verdict = word_match.verify_ask(project, lines or questions, _reason_line(answer), kind)
    except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    if verdict is None and kind == "ask":
        verdict = _proc_words(questions, lines, _reason_line(answer))
    elif verdict is None:
        # 문서 단계에서 판정을 받지 못하면 흔한 절차 허락 꼴(PROC_WORDS)만 되돌린다(2026-11-23 · Claude 판단 · 사용자 사후 확인 대상) — 문서 단계는 내용 질문이 많아
        # 까닭 없는 질문을 모두 되돌리면 「공지 올리기부터 만들까요?」 같은 내용 질문까지 막힌다(옛 시험 FullCheckB008 실측) · 문서 승인 · 채택(이대로) · 요약 확인 질문은 뺀다
        verdict = (not _reason_line(answer) or _reason_line(answer).startswith("없음")) and any(
            PROC_WORDS.search(q) and not DOC_APPROVAL_Q.search(q) and not DOC_OWN_Q.search(q) for q in questions)
    return [reason] if verdict else []


REAPPROVE = re.compile(r"(?:다시|한 ?번 더|또)\s*(?:\S+\s*){0,2}승인(?:해|하|을|받)|같은 승인|승인을 다시|재승인|한 ?번 더\s*(?:\S+\s*){0,2}확인(?:받|을 받)|(?:저장|커밋)(?:\([^)]*\))?\s*(?:을|를)?\s*해도|저장해도\s*(?:괜찮|될)|(?:처음으로|처음|첫)\s*저장(?:해도|할까|을 해도|하겠습니다\.?\s*괜찮)|첫\s*(?:커밋|저장)[^?？]*(?:해도|할까)")
SPLIT_LATER = re.compile(r"(?:넘어갈지|넘어가도\s*될지|다음\s*단계)[^.\n]{0,30}따로\s*(?:여쭙|여쭈|묻|확인)"
                         r"|맞(?:습니까|나요|는지)\s*[?？].{0,60}(?:넘어가도\s*될지|넘어갈지)")  # 두 번째 판정: 「요약이 맞습니까? 그리고 맞다면 다음 단계로 넘어가도 될지도 알려 주세요」
CONFIRM_Q = re.compile(r"맞습니까|맞나요|맞는지|맞으신가요|맞을까요")
DOC_OWN_Q = re.compile(r"이대로|요약|다음\s*단계")  # 문서 단계의 사용자 몫 질문(업무 채택 「이대로 시작해도 될까요?」 · 요약 확인과 넘어가기를 한 번에 · 단계 끝의 넘어가기 = 옛 시험 g2 AfterApproval)
DOC_APPROVAL_Q = re.compile(r"(?:사람용\s*명세|기계용\s*명세|설계\s*계획|작업\s*계획)\S*\s*(?:\S+\s*){0,3}승인")
ASK_LINE = re.compile(r"[?？]|여쭙니다|여쭤\s*봅|주시면|알려\s*주|말씀해\s*주|허락")


def _ask_lines(answer):
    """코드 울타리 밖에서 묻거나 허락을 청하는 줄(줄째 · 「…」 인용과 「여쭙는 까닭:」 · 「결정 요청:」 칸 줄은 뺌)."""
    from answer_shape import _parse
    lines, _first, _has_map, _judged, outside = _parse(answer)
    quote = re.compile(r"「[^」]*」")
    out, before = [], ""
    for i in outside:
        text = quote.sub("", lines[i]).strip()
        if text and not re.match(r"^[-*\s]*(?:여쭙는\s*까닭|결정\s*요청|관련\s*결정)\s*[:：]", text) and ASK_LINE.search(text):
            # 짧은 줄(「오케이?」 · 「괜찮으시죠?」)은 앞 줄 없이는 무엇을 묻는지 모른다 — 바로 앞 줄을 붙여 넘긴다(여섯째 판정 · 2026-11-22)
            out.append(f"{before} {text}".strip() if len(text) < SHORT_ASK and before else text)
        if text:
            before = text
    return list(dict.fromkeys(out))


SHORT_ASK = 15  # 글자 수 — 이보다 짧은 묻는 줄은 앞 줄과 함께 판정에 넘긴다


# REQ-H07-199(2026-11-22 〔말씀 291 · 292〕): 판정이 꺼졌거나 받지 못하면 흔한 꼴의 절차 허락(다음 작업 · 이어 가기 · 계속 진행 · 넘어가기 · 시작하기를 해도 되는지)만 낱말로 되돌린다.
# shortcut: 「여쭙는 까닭:」 에 몫을 적은 답은 낱말로 되돌리지 않는다(사용자 몫 질문을 잘못 되돌리지 않게) · 꼴 밖의 말투는 판정이 없으면 놓친다, 고칠 때 = 판정 없이 놓친 말투가 실측될 때 꼴을 더한다
PROC_VERB = r"(?:다음\s*(?:작업|것|거|단계)|작업\S*\s*(?:바로\s*)?(?:해|할)|이어서|이어\s*(?:가|갈)|계속|진행|넘어가|넘어갈|들어가|들어갈|시작|착수)"  # 2026-11-22 셋째 · 넷째 판정이 짚은 말투
PROC_WORDS = re.compile(PROC_VERB + r"[^?？]*(?:까요|습니까|될까요|드릴까요|괜찮으(?:시죠|세요|신가요)|괜찮죠|오케이|좋죠|되죠)\s*[?？]?$")
PROC_OK_ONLY = re.compile(r"^(?:그래도\s*|이대로\s*)?(?:괜찮(?:을까요|겠습니까|으시죠|으세요|으신가요)|될까요|되겠습니까)\s*[?？]$")  # 앞 문장에 할 일을 쓰고 「괜찮으시죠?」 만 묻는 꼴
PROC_TELL = re.compile(PROC_VERB + r"[^.?？]*?(?:지|여부)\S*\s*(?:말지\s*)?(?:말씀해|알려|여쭙)|허락(?:해)?\s*주시면|주시면\s*(?:바로\s*)?(?:진행|시작|넘어|이어|착수)")  # 「…진행할지 말씀해 주세요」 · 「…될지 여쭙니다」 · 「…착수 여부를 말씀해 주시면 진행하겠습니다」 · 「허락해 주시면 …」


def _proc_words(questions, lines, reason_line):
    """판정을 받지 못할 때: 「여쭙는 까닭:」 에 몫을 적지 않은 채 묻거나 청하면 말투와 상관없이 되돌린다(사용자 결정 「모두 되돌림으로 갑시다.」 · 2026-11-22).
    까닭: 결정을 여쭐 때는 「여쭙는 까닭」 에 그 몫을 적으므로 까닭 없는 질문은 대부분 절차 허락이고, 말투 목록은 판정이 다섯 번 모두 새 말투를 찾을 만큼 끝이 없었다.
    내용을 묻는 질문은 되돌림 글(PROC_REASON)이 시키는 대로 「여쭙는 까닭:」 줄을 적어 다시 쓰면 지나간다."""
    if reason_line and not reason_line.startswith("없음"):
        return False
    return bool(list(questions) + list(lines))


# shortcut: 앞 차례가 끊겼는지를 기록(transcript)의 마지막 assistant 줄에 글(text)이 없는지로만 봄(사용자가 끼어들어 멈춘 차례도 끊긴 것으로 셈 · 줄 꼴이 바뀌면 어긋남), 첫머리 = 첫 세 줄의 RESUME_SAID 낱말, 고칠 때 = 기록 줄 꼴이 바뀌어 어긋나는 일이 실측될 때 기록을 읽는 꼴을 고친다
def resume_reasons(answer, project, transcript_path):
    """REQ-H07-219: 개발 단계에서 앞 차례가 답 없이 끊겼는데 이 답 첫머리에 어디까지 했는지가 없으면 되돌릴 까닭 목록(기록을 못 읽으면 지나감)."""
    try:
        import json
        import usage_budget
        from answer_claims import TAIL_BYTES, _prompt_text
        if not usage_budget.in_development(project) or not isinstance(transcript_path, str) or not transcript_path:
            return []
        with open(transcript_path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("dialogue_flow:resume_reasons", _err, project)
                continue
            if isinstance(row, dict):
                rows.append(row)
        last_user = max((i for i, r in enumerate(rows) if _prompt_text(r) is not None), default=None)
        if last_user is None:
            return []
        before = next((r for r in reversed(rows[:last_user]) if r.get("type") == "assistant"), None)
        if before is None:
            return []
        content = (before.get("message") or {}).get("content")
        spoke = bool(isinstance(content, str) and content.strip()) or (isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip() for b in content))
        if spoke:
            return []
    except Exception as _err:  # 기록을 못 읽으면 끊김 검사를 건너뛴다(빈 목록) · 위 설명대로 기록을 못 읽으면 지나간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []
    head = "\n".join([ln for ln in (answer or "").splitlines() if ln.strip()][:3])
    return [] if RESUME_SAID.search(head) else [RESUME_REASON]


DRAFT_FIRST_REASON = ("개발 단계에서 받은 변경 요청인데, 바뀌는 것을 실제로 보이기 전에 사용자께 여쭙고 답을 끝냈습니다. 이렇게 하면 승인을 두 번(고쳐도 되는지 · 고친 것이 맞는지) 받게 됩니다. "
                      "여쭙기 전에 `python <프레임워크 폴더>/core/change_bundle.py open --project .` 로 초안 쓰기를 열고(멈춘 동안에도 됩니다), 사람용 명세 문장 · 요구 · 설계 · 작업 줄과 회차 · 검증 계획을 고친 뒤 "
                      "`change_bundle.py show --project .` 가 낸 바뀐 곳을 이 답에서 빠짐없이 쉬운 말로 보이고 「이대로 고쳐도 될까요?」 를 한 번만 여쭈십시오(받지 않으시면 discard 로 되돌립니다). "
                      "무엇을 원하시는지 몰라 초안을 쓸 수 없을 때만 그 내용을 여쭙고, 변경 요청이 아니었으면 그렇다고 적어 resume 합니다.")


# shortcut: 변경 요청으로 멈춘 뒤의 답인지를 pause.json 이 있는지로만, 보였는지를 변경묶음.json 의 「보임」 시각이 멈춘 시각 뒤인지로만 본다(보인 글을 답에 실제로 옮겼는지 · 질문이 내용을 묻는 것인지는 못 가림 — 다시 쓴 답은 보지 않아 한 번만 되돌린다), 고칠 때 = 내용 질문이 자주 되돌려질 때 작은 AI 판정으로 가른다
def draft_first_reasons(answer, project):
    """G7f(REQ-H07-224): 개발 단계에서 변경 요청으로 멈춘 동안, 바뀐 곳을 보인 기록(change_bundle show) 없이 질문으로 끝나는 답이면 되돌릴 까닭 목록."""
    try:
        import change_bundle
        if not change_bundle.eligible(project) or not _questions(answer):
            return []
        with open(os.path.join(project, "pause.json"), encoding="utf-8") as f:
            held = json.load(f)
        shown = ((change_bundle._jload(os.path.join(project, change_bundle.STATE)) or {}).get("보임") or {}).get("at") or ""
        return [] if shown and shown >= str(held.get("at") or "") else [DRAFT_FIRST_REASON]
    except Exception as _err:  # 멈춰 있지 않거나(파일 없음) 읽지 못하면 되돌리지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


def stale_show_reasons(project):
    """G7f: 변경 묶음에서 바뀐 곳을 보인 뒤에 문서가 또 바뀌었으면 되돌릴 까닭 목록 — 이대로 승인을 여쭈면 그 말씀이 받아지지 않아 한 번 더 여쭙게 된다(장면 1 셋째 실측). 다시 쓰는 답에서도 본다: show 를 다시 부르면 풀린다."""
    try:
        import change_bundle
        shown = (change_bundle._jload(os.path.join(project, change_bundle.STATE)) or {}).get("보임")
        if not shown or {n: change_bundle._sha(os.path.join(project, n)) for n in change_bundle.FILES} == shown.get("파일"):
            return []
    except Exception as _err:  # 변경 묶음 상태를 못 읽으면 이 알림을 건너뛴다(빈 목록) · 문서가 바뀐 뒤의 승인 말씀은 change_bundle 의 승인 단계가 다시 대조해 받지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []
    return ["바뀐 곳을 보인 뒤에 문서가 또 바뀌었습니다. 이대로 여쭈면 승인 말씀이 받아지지 않아 사용자께 한 번 더 여쭙게 됩니다. `python <프레임워크 폴더>/core/change_bundle.py show --project .` 를 다시 부르고, "
            "그 결과(지금 판의 바뀐 곳)로 답을 고쳐 쓰십시오. 그 뒤에는 승인 말씀을 받을 때까지 이 문서들을 고치지 않습니다."]


FOLLOW_REASON = ("사용자께서 앞 질문에 답하신 뒤, 그 결정에 딸린 후속 결정 하나를 또 따로 여쭙고 답을 끝냈습니다. 후속 결정은 하나씩 꺼내 묻지 않습니다 — "
                 "이어서 정해야 할 것들을 추천안과 함께 한 목록으로 모아 보이고 「고칠 것만 말씀해 주세요」 로 한 번에 여쭙거나, AI 가 정해도 되는 것이면 정하고 「제가 정한 것」 으로 알립니다.")


# shortcut: 후속 결정을 하나씩 꺼내 묻는지는 답 판정(작은 AI)의 follow_up_single 칸으로만 가린다 — 판정이 꺼졌거나 받지 못하면 되돌리지 않는다(낱말로 큰 쟁점 하나를 묻는 답까지 잘못 되돌리지 않게 · 그때는 나중 검사와 지침만 남음), 고칠 때 = 잘못 되돌림이나 놓침이 실측될 때 지시문을 다듬는다
_UNSET = object()


def followup_reasons(answer, verdict=_UNSET):
    """REQ-H03-114(2026-11-19): 답을 받은 뒤 후속 결정을 하나씩 꺼내 여쭙는 답이면 되돌릴 까닭 목록(판정을 받지 못하면 빈 목록).
    verdict = 답 끝 훅이 이미 받은 답 판정(None 이어도 그대로 쓴다 — 판정을 두 번 부르지 않게). 주지 않으면 여기서 판정을 부른다."""
    if verdict is _UNSET:
        try:
            import ai_judge
            verdict = ai_judge.judge("answer", answer, ai_judge.answer_context()) if ai_judge.enabled() else None
        except Exception as _err:  # 판정을 못 부르면 되돌리지 않는다(위 shortcut)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            verdict = None
    return [FOLLOW_REASON] if isinstance(verdict, dict) and verdict.get("follow_up_single") is True else []


def hook_reasons(answer, project, active, transcript_path=None, verdict=_UNSET):
    """답 끝 검사에 더할 되돌림 까닭(되돌려 다시 쓰는 답은 보지 않음 — 앞 답의 정리 줄을 유지하는 것은 지나가고, 큰 쟁점을 그대로 하나만 여쭙는 것도 지나간다)."""
    if active:
        return stale_show_reasons(project)
    return (echo_reasons(answer, project) + batch_reasons(answer, project) + after_approval_reasons(answer, project, transcript_path)
            + procedure_ask_reasons(answer, project) + followup_reasons(answer, verdict) + resume_reasons(answer, project, transcript_path) + draft_first_reasons(answer, project) + stale_show_reasons(project))
