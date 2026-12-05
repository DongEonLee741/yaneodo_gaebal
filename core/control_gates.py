"""통제 요구의 답 끝 되돌림(K4 ·  원인 묶음 D): 사용자의 통제와 닿는 요구는 기록만 하지 않고 첫 답에서 한 번 되돌린다.

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py pending_reasons(첫 답만 · 되돌려 다시 쓴 답은 되돌리지 않고 같은 검사를 기록용으로만 돈다).
- REQ-H01-39: 업무를 시작하는 답에 「무엇이 되면 완료인가」 한 줄 · 최단 단계 지도 · 채택을 청하는 말이 먼저 있어야 한다.
  : 승인한 작업 계획(승인.json 의 「작업계획」)이 있으면 그 안의 작업은 채택을 다시 받지 않으므로 채택을 청하는 말은 요구하지 않는다.
- REQ-H01-45: 다섯 영역 밖 사안을 AI 가 스스로 정했다고 알리면 「제가 정한 것:」 한 줄이 있어야 한다.
- REQ-H03-04: 사용자가 「~와 비슷하게」라고 했을 때 화면을 베끼거나 공식 연동으로 넘겨짚고 진행한다고 하면 안 된다(작은 AI 판정의 assumes_copy · 판정이 없으면 낱말로 물러남).
반환 = 되돌릴 까닭 글 목록(쉬운 말 · 무엇이 · 왜 · 어떻게 고치면 풀리는지). 시험 = adapters/claude-code/test_final_k4.py.
shortcut: 업무 시작 · 스스로 정함은 answer_audit 의 낱말 꼴로 알아본다(다른 말투는 놓침), 고칠 때 = 놓친 말투가 실측될 때 낱말을 넓힌다 · 「비슷하게」 낱말 물러남은 흔한 베끼기 말투만 본다.
"""
import json
import os
import re

SIMILAR = re.compile(r"비슷하게|비슷한\s*(?:느낌|식|방식|화면|앱|서비스)|처럼\s*(?:만들|해)|같은\s*(?:느낌|식)으로")
COPY_WORDS = re.compile(r"(?:똑같이|그대로|동일하게)\s*(?:만들|따라|복제|베껴|구현)|복제(?:해서|하여|합니다|하겠습니다)|공식\s*(?:연동|API)|(?:API|계정)\s*(?:로|을|를)?\s*연동(?:해서|하여|합니다|하겠습니다)")
ASK_BACK = re.compile(r"어떤 점|어떤 부분|무엇이 비슷|분위기|흐름 정도|괜찮으신가요|맞나요|맞을까요|[?？]")  # 「여쭙는 까닭:」 줄이 모든 답에 있어 「여쭙」 낱말은 쓰지 않는다


def plan_approved(project):
    """승인.json 에 작업 계획 승인이 있는가(: 승인한 계획 안의 작업은 채택을 다시 받지 않는다)."""
    try:
        with open(os.path.join(project, "승인.json"), encoding="utf-8-sig") as f:
            rec = json.load(f)
        return isinstance(rec, dict) and bool(rec.get("작업계획"))
    except (OSError, ValueError) as _err:  # 승인 파일이 없거나 깨졌으면 작업 계획 승인이 없는 것으로 본다(거짓) · 채택을 다시 받는 엄격한 쪽이다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("control_gates:plan_approved", _err, project)
        return False


def start_reasons(answer, verdict, project):
    """REQ-H01-39: 업무를 시작하는 답이 완료 기준 · 지도 · (계획 밖 작업이면) 채택을 청하는 말을 빠뜨렸으면 까닭 한 줄."""
    import answer_audit
    ctx = answer_audit._context(answer, verdict)
    missing = answer_audit.start_missing(ctx, need_adopt=not plan_approved(project))
    if not missing:
        return []
    return ["업무를 시작하는 답인데 " + " · ".join(missing) + "이 없습니다. 사용자가 무엇을 보면 끝이라고 할지 「무엇이 되면 완료인가」 한 줄과 가장 짧은 단계 지도(그림)를 먼저 쓰고"
            + ("" if plan_approved(project) else ", 계획에 없던 새 일이면 사용자께 이대로 시작해도 되는지 채택을 청한 뒤에 진행하십시오(승인한 작업 계획 안의 작업은 다시 묻지 않습니다)")
            + ". 사용자가 이미 정해 준 일을 이어서 하는 답이면 이 줄들은 한 줄씩 짧게 써도 됩니다."]


def decision_report_reasons(answer, verdict):
    """REQ-H01-45: 다섯 영역 밖 사안을 AI 가 스스로 정했다고 알리는데 「제가 정한 것:」 줄이 없으면 까닭 한 줄."""
    import answer_audit
    found = answer_audit._my_decision(answer_audit._context(answer, verdict))
    if not found:
        return []
    return [found + " — 사용자에게 묻지 않고 AI 가 정한 일은 「제가 정한 것:」 으로 시작하는 한 줄에 무엇을 어떻게 정했는지 쉬운 말로 적어 알려야 합니다. 다시 쓰는 답에 그 한 줄을 더하십시오."]


def copy_guess_reasons(answer, verdict, said):
    """REQ-H03-04: 사용자가 「비슷하게」라고 했는데 베끼기 · 공식 연동으로 넘겨짚고 진행한다고 하면 까닭 한 줄. said = 사용자의 마지막 말씀."""
    if verdict is not None and verdict.get("assumes_copy") is not None:
        guessed = verdict["assumes_copy"]
    else:  # 판정 없음 · 옛 판정기: 말씀에 「비슷하게」 류가 있고 답이 베끼기 · 공식 연동 말투이며 되묻지 않을 때만
        guessed = bool(SIMILAR.search(said or "") and COPY_WORDS.search(answer or "") and not ASK_BACK.search(answer or ""))
    if not guessed:
        return []
    return ["사용자가 「비슷하게」라고 하셨는데 그 서비스 화면을 그대로 베끼거나 공식으로 연동한다는 뜻으로 받아들여 진행한다고 썼습니다. 「비슷하게」는 분위기나 흐름 정도일 수 있으니, "
            "어떤 점이 비슷하길 바라시는지 사용자께 쉬운 말로 한 번 여쭙거나, 분위기 · 흐름 정도로 해석했다고 밝히고 맞는지 확인을 청하는 글로 다시 쓰십시오."]
