"""답을 끝낼 때(Stop) 「멈췄다」고 썼는데 멈춤 표시가 없으면 한 번 되돌린다(T1-B101 REQ-H09-03).

멈춘 것이 실제로 확인되기 전에는 멈췄다고 보고하지 못하게 한다. 되풀이하지 않도록 stop_hook_active 가 참이면 지나간다.
오류가 나면 아무것도 내지 않는다(답을 끝내는 일을 막지 않음).
프레임워크 폴더 = 이 파일의 세 단계 위(hook.py 와 같은 규칙) · 핵심 = core/change_request.py.
시험 = 같은 폴더 test_change_request.py.
2회차 D13 후속: 결정 요청은 작은 AI 판정(core/ai_judge.py)이 있으면 그 값으로 가르고 없으면 낱말로 가린다. 시험 = test_round2_d13b.py.
"""
import json
import os
import re
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
# 작업을 멈췄다는 보고만 잡는다(R1 중-2 · R2 중-B): 작업 · 하던 일 · 진행 같은 낱말과 함께일 때만 · 「지금 · 현재 · 이제 멈춰 있」은 AI 자신의 상태라 잡는다
STOP_CLAIM = re.compile(r"(작업|하던 일|진행)(을|를|은|는|이|가)?\s*(멈췄|멈추었|중단했|중지했|멈춰 두었)|새 작업 시작을 멈|(작업|새 작업)(은|이)?\s*멈춰 있|(지금|현재|이제)(은|는)?\s*멈춰 있")


def claims_stop(answer):
    """멈췄다는 보고가 하나라도 있는가: 문장(. ! ? 줄바꿈으로 나눔) 단위로 보고 「멈춰 있지 않」이 든 문장은 뺀다."""
    return any(STOP_CLAIM.search(s) and "멈춰 있지 않" not in s for s in re.split(r"[.!?\n]", answer))

def pending_reasons(answer):
    """되돌릴 까닭 목록(화면 훅도 이 함수로 미리 본다 · 판정은 같은 글이면 모델을 한 번만 부른다)."""
    from change_request import paused
    from decision_gate import reason_problem
    reasons = []
    if claims_stop(answer) and paused() is None:
        name = os.path.basename(FRAMEWORK)
        reasons.append("멈췄다고 썼지만 멈춤 표시가 없어 실제로는 멈춰 있지 않습니다. "
                       f"정말 멈추려면 python {name}/core/change_request.py pause --reason \"<까닭>\" 을 부른 뒤 다시 쓰고, "
                       "멈춘 것이 아니면 그 문장을 고쳐 다시 쓰십시오.")
    if os.environ.get("FRAMEWORK_ANSWER_REWRITE", "").strip().lower() == "narrow":  # 멈춤 기준(2026-11-26): 「여쭙는 까닭」 줄로 답을 되돌리지 않는다(질문마다 허락의 까닭을 달게 해 허락 질문을 늘렸다 · 되돌림갈래표.csv)
        return reasons
    try:
        from ai_judge import answer_context, judge  # 작은 AI 판정(2회차 D13 후속): 없으면 None → 낱말 판정 · 같은 답을 answer_hook.py 도 판정하지만 모델은 한 번만 부른다(K4: 맥락 칸도 같은 값)
        verdict = judge("answer", answer, answer_context())
    except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    problem = reason_problem(answer, verdict)  # 결정 요청 거르기(T2-B010): 영역이 없으면 한 번 되돌린다
    if problem:
        reasons.append(problem)
    return reasons


if __name__ == "__main__":
    if os.environ.get("FRAMEWORK_JUDGE_RUN"):  # 리뷰 1 중-3: 만들지 않은 AI 의 판정자 세션(core/judge_run.py 가 붙임)의 글은 만든 AI 의 답이 아니다 — 틀 검사 · 기록에 넣지 않고 바로 끝낸다
        sys.exit(0)
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # 표준 입력은 바이트로 받아 UTF-8 로 푼다
        answer = data.get("last_assistant_message") or ""
        reasons = [] if data.get("stop_hook_active") else pending_reasons(answer)
        if reasons:
            print(json.dumps({"decision": "block", "reason": " ".join(reasons)}))  # ensure_ascii 기본값: 출력 인코딩과 상관없이 읽힌다
    except Exception as _err:  # 답을 끝내는 일을 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
