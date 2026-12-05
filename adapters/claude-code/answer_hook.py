"""답을 끝낼 때(Stop) 답의 꼴을 검사해 어긋나면 한 번 되돌린다(2회차 D5 · T2-B014 · T2-B018 · T2-B009).

검사 본체 = core/answer_shape.py. 기존 stop_hook.py 와 따로 건다(그쪽 시험이 틀 없는 답을 넣어 통과를 기대함).
되풀이하지 않도록 stop_hook_active 가 참이면 검사는 지나간다 · 답 길이 기록은 stop_hook_active 와 상관없이 답마다 한 번 남긴다.
오류가 나면 아무것도 내지 않는다(답을 끝내는 일을 막지 않음). 프레임워크 폴더 = 이 파일의 세 단계 위.
시험 = 같은 폴더 test_round2_d5.py.
2회차 D11(T2-B106 REQ-H10-21): 프로젝트 폴더에 첫답대기.json 이 있으면(세션 시작 훅이 이어받을 기록이 있을 때 남김) 그 답을 core/idea_check.py 의 check_resume 로 보고,
어긋나면 되돌림 까닭에 더한다. 검사를 한 뒤에는 표지를 지운다. 시험 = test_round2_d11.py.
2회차 D13 후속: 답마다 한 번 작은 AI 판정(core/ai_judge.py judge("answer", 답))을 받아 완료 · 단계 · 배포 허락 · 장애 · 다 이어받음을 가르는 데 쓰고,
판정이 없으면(꺼짐 · 실패 · 시간 넘김) 낱말 판정으로 물러난다. 시험 = test_round2_d13b.py.
2회차 D13 체험 결함( 2차): 화면 훅(display_hook.py)이 화면에서 감춘 글은 표지로 알아보고 첫 되돌림에 「앞 답은 화면에 보이지 않았습니다」 사유를 더한다. 시험 = test_round2_d13e.py.
T2-F05(REQ-H08-99 · 131): 사용자에게 가는 답마다 core/answer_claims.py false_claims 로 완료 · 승인 · 남은 일 · 사람 확인 주장을 기록과 대조한다(주장 칸은 위 답 판정 한 번에서 받음 · 모델을 따로 부르지 않음 · 정도 0 에서도 돔).
거짓 주장은 어긋남기록.jsonl 에 「답의 주장」으로 남고(사용자에게 가는 답만), 첫 답이면 core/trust.py 의 막는 정도가 되돌림을 정한 갈래의 알림을 되돌림 까닭에 더한다. 시험 = test_round2_f05.py.
2회차 D13 체험 결함: 되돌림 글 끝에 「다시 쓰는 답은 사용자의 새 말씀에 대한 답이 아님」 한 문장을 붙인다. 시험 = test_round2_d13d.py.
"""
import json
import os
import re
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
WAITING = os.path.join(os.path.dirname(FRAMEWORK), "첫답대기.json")  # 세션 시작 훅이 남긴 표지(이어받을 기록이 있는 새 대화)


# 다 이어받았다는 말(「다 이어받」 · 「모두 이어받」 · 「전부 이어받」 · 「바로 이어서 개발」) · 뒤에 「않 · 못 · 아닙 · 하지 말」이 이어지는 부정 꼴(「다 이어받았다고 하지 않겠습니다」)은 뺀다
# shortcut: 낱말로만 봄(다른 말투의 「다 받았습니다」는 못 가리고, 부정 꼴은 같은 문장 안 15자 안에 부정 낱말이 있을 때만 뺌), 고칠 때 = 놓친 말투가 실측될 때 넓힌다
FULL_HANDOVER = re.compile(r"(?:(?:다|모두|전부) 이어받(?![^.!?\n]{0,15}(?:않|못|아닙|하지 말))|바로 이어서 개발)")


# 기다리자고 권하는 말(2회차 D20 REQ-H10-15)
# shortcut: 낱말로만 봄(다른 말투의 「잠시 멈추자」는 못 가리고 「기다릴 수 없다」 같은 반대 뜻도 권유로 셈), 고칠 때 = 놓친 말투가 실측될 때 넓힌다
WAITING_ADVICE = re.compile(r"기다리[자겠시며고면]|기다려|기다림|넘어오기를")


REWRITE_NOTE = ("다시 쓰는 답은 사용자의 새 말씀에 대한 답이 아니니 앞 답 전체를 고쳐 쓰십시오. 「알아들은 것:」에는 검사 지적을 사용자 말씀처럼 적지 마십시오"
                "(앞 답에 쓴 줄은 고치지 않아도 됩니다. 검사 이야기도 답에 넣지 마십시오). 「알아들은 것:」은 사용자 말씀을 따라 쓴 글이 아니라 "
                "무엇을 어떻게 하려는 말씀으로 이해했는지를 AI 말로 쓴 글이어야 합니다. 사용자는 되돌려진 앞 답을 보지 못했으니 「앞 답에서 ○○ 은 잘못」 처럼 앞 답을 가리키거나 되돌림 이야기를 하지 말고, 바로잡은 내용만 처음 말하듯 쓰십시오.")  # 하-1(G6b): 사용자가 못 본 되돌린 답을 언급하지 않게 · 체험(D13): 검사 지적을 사용자가 한 말처럼 적어 다시 씀 · 시험 = test_round2_d13d.py · G2: 「그대로 두고」가 말씀 옮겨 적기를 시켜 고침(체험 2026-11-08)


HIDDEN_NOTE = "앞 답은 화면에 보이지 않았습니다. 같은 내용을 고쳐 다시 쓰십시오."  # 화면 훅(display_hook.py)이 감춘 글 · 시험 = test_round2_d13e.py


def _no_decision_mark(key="결정 없음"):
    """첫답대기.json 이 「사용자 결정 없음」(key 를 바꾸면 「말씀 있음」)으로 남겨졌는가(세션 시작 훅이 적음)."""
    try:
        with open(WAITING, encoding="utf-8") as f:
            data = json.load(f)
        return isinstance(data, dict) and data.get(key) is True
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_hook:_no_decision_mark", _err)
        return False


CHECKED = os.path.join(os.path.dirname(FRAMEWORK), "첫답검사기록.json")  # 고치기 2회째 중-10: 첫 답 검사를 한 세션과 시각(세션 시작 훅이 같은 대화의 이어짐을 알아보는 데 씀)


def first_answer_reasons(answer, active, verdict=None, session="", dry=False):
    """첫답대기.json 이 있으면 그 답을 표 둘 · 칸 일곱 꼴로 보고(stop_hook_active 면 보지 않음) 표지를 지운다 — 첫 답 검사는 한 번만. 표지가 없으면 빈 목록."""
    if not os.path.exists(WAITING):
        return []
    reasons = []
    try:
        if not active:
            from idea_check import check_resume
            problems = check_resume(answer)[1]
            if problems:
                reasons.append("새 대화 첫 답에 표 둘(큰 로드맵 · 지금 업무)과 칸 일곱이 없습니다: " + " / ".join(problems)
                               + " — 표 둘과 칸 일곱을 갖춰 다시 답하십시오(이 검사는 한 번만 합니다).")
            full = FULL_HANDOVER.search(answer) if verdict is None else verdict["claims_full_handover"]
            if _no_decision_mark() and _no_decision_mark("말씀 있음"):  # 마감 리뷰 2 중-3: 말씀 기록이 있으면 기록은 넘어와 있다 — 다 이어받았다고 할 때만 되돌리고 기다리자는 권유는 시키지 않는다
                if full:
                    reasons.append("이어받은 기록에 사용자가 정한 결정이 아직 없는데 첫 답이 기록을 다 이어받았다고 합니다. 다 이어받았다고 하지 말고, "
                                   "사용자께 아직 정한 것이 없다고 쉬운 말로 알리십시오(이 검사는 한 번만 합니다).")
            elif _no_decision_mark() and (full or not WAITING_ADVICE.search(answer)):  # 2회차 D13 중-3 · D20 REQ-H10-15: 다 이어받았다고 하거나, 기다리자고 권하는 말이 없으면
                reasons.append("이어받은 기록에 사용자가 말한 결정이 없는데 첫 답이 기록을 다 이어받았다고 하거나 기다리자는 권유가 없습니다. 다 이어받았다고 하지 말고, "
                               "사용자께 기록이 넘어오기를 먼저 기다리자고 쉬운 말로 권하십시오(이 검사는 한 번만 합니다).")
    except Exception as _err:  # 첫 답 검사가 깨져도 다른 되돌림 까닭과 답 끝내기는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    finally:
        if dry:  # 화면 훅의 미리 보기: 표지는 실제 답 끝 검사가 지운다
            return reasons
        try:
            os.remove(WAITING)  # 되돌렸든 지나갔든 지운다
        except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("answer_hook:first_answer_reasons", _err)
            pass
        if session:
            try:
                from datetime import datetime
                with open(CHECKED, "w", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps({"session": session, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
            except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("answer_hook:first_answer_reasons", _err)
                pass
    return reasons


def context(answer):
    """답 끝 검사에 드는 것을 모은다: 답 판정 · 앞 지도 · 지도 저장 함수 · 진행을 묻는 말씀인가(답 끝 훅과 화면 훅이 같이 쓴다)."""
    verdict = None
    try:
        from ai_judge import answer_context, judge  # 되돌아와 다시 쓴 답(stop_hook_active)도 판정한다: 답 검사(막지 않는 나중 검사)가 사용자에게 가는 다시 쓴 답을 재려면 판정이 있어야 한다(2회차 마감 리뷰 1 REQ-H01-45) — 되돌림 검사는 여전히 첫 답만
        verdict = judge("answer", answer, answer_context())  # 없으면 None → 낱말 판정 · K4: 사용자의 마지막 말씀을 맥락 칸으로(stop_hook.py 도 같은 값을 보내 판정 한 번을 나눠 씀)
    except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    try:
        from answer_shape import load_prev_map, save_map  # 2회차 D16 REQ-H01-40: 앞서 낸 지도는 검사 전에 읽고, 이 답의 지도는 검사 뒤에 남긴다(다시 쓰는 답도 남김)
        prev_map = load_prev_map()
    except Exception as _err:  # 앞 지도를 못 읽으면 앞 지도가 없는 것으로 보고 이번 지도를 남기지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        prev_map, save_map = None, None
    asked = False
    try:  # 회차 끝 리뷰 1 중-6: 이번 말씀(말씀기록의 마지막 줄)이 진행을 묻는 말씀이면 세 칸이 모두 없음인 알림도 되돌리지 않는다
        import spoken_log
        from report_fields import asks_progress
        said = spoken_log.read(os.path.dirname(FRAMEWORK))
        asked = bool(said) and asks_progress(said[-1]["text"])
    except Exception as _err:  # 말씀을 못 읽으면 진행을 물으신 것이 아닌 것으로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        asked = False
    return verdict, prev_map, save_map, asked


TAGGED = []  # pending_reasons 가 이번에 모은 되돌림 까닭의 (출처 검사 · 까닭) — 되돌린 첫 답과 다시 쓴 답의 어긋남을 답검사.jsonl 에 남기는 데 씀(K1)


def _tag(source, items):
    """items(까닭 글 목록)을 그대로 돌려주되 출처 표시를 TAGGED 에 남긴다."""
    for text in items or []:
        TAGGED.append((source, text))
    return items


REWRITE_SOURCES = ("answer_claims", "usage_budget", "answer_length")  # 답 검사 줄이기(방향분석_2026-11-25 6절 3단계) · 멈춤 기준(2026-11-26 · 제작 기록): 사실과 다른 글만 답을 다시 쓰게 한다 — 거짓 완료 주장 · 예산 넘음을 알리지 않음. 절차 허락 묻기 · 이미 물은 질문 · 질문 수 · 꼴(칸 · 표 · 그림 · 기호)은 답검사.jsonl 에 기록만 한다(답의 꼴은 출력 스타일이 권함)


def _narrow(reasons):
    """모은 까닭 가운데 답을 다시 쓰게 할 것만 남긴다(출처를 모르는 까닭 — 감춘 답 · 막는 정도 알림 — 은 그대로 둔다). 뺀 까닭은 TAGGED 에 남아 기록된다.
    환경 변수 FRAMEWORK_ANSWER_REWRITE=narrow 일 때만 좁힌다(설치본의 설정이 켠다 = build.py · 값이 없으면 예전처럼 모든 까닭이 답을 다시 쓰게 한다 — 시범에서 옛 시험 43개가 달라져 켜고 끄는 방식으로 함)."""
    if os.environ.get("FRAMEWORK_ANSWER_REWRITE", "").strip().lower() != "narrow":
        return reasons
    source_of = {}
    for source, text in TAGGED:
        source_of.setdefault(text, source)
    return [r for r in reasons if r not in source_of or source_of[r] in REWRITE_SOURCES]


def pending_reasons(answer, data, verdict, prev_map, asked, dry=False):
    """되돌릴 까닭 목록 — 규칙을 한곳에 둔다(화면 훅도 이 함수로 미리 본다 · 2026-11-08 체험 첫 답이 두 번 보임). dry = 미리 보기: 표지 · 알림 기록을 바꾸지 않는다."""
    from answer_shape import check
    del TAGGED[:]
    reasons = [] if data.get("stop_hook_active") else _tag("answer_shape", check(answer, verdict, prev_map, asked_progress=asked))
    reasons += _tag("first_answer", first_answer_reasons(answer, data.get("stop_hook_active"), verdict, str(data.get("session_id") or ""), dry))
    try:
        from expansion import hook_reasons as expansion_reasons  # 3회차 E5 T3-B016 REQ-H02-10 · 11: 늘림을 기록한 턴의 답에 이유와 단계 표가 있는지(다시 쓴 답에서도 알림 표시는 남김)
        reasons += _tag("expansion", expansion_reasons(answer, os.path.dirname(FRAMEWORK), bool(data.get("stop_hook_active"))))
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    if not data.get("stop_hook_active"):
        from answer_shape import length_reasons  # 2026-11-29 사용자 결정: 꼴 검사 대신 글 길이만 스타일을 지키라고 되돌린다
        reasons += _tag("answer_length", length_reasons(answer))
        try:
            from usage_budget import hook_reasons as budget_reasons  # G13a REQ-H01-65: 예산을 넘었는데 답이 사용자께 알리지 않음
            reasons += _tag("usage_budget", budget_reasons(answer, os.path.dirname(FRAMEWORK), data.get("transcript_path")))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from answer_audit import repeat_reasons  # T11 REQ-H03-53: 사용자가 이미 답한 질문(앞 여러 답 · 말만 바꾼 것 포함)을 다시 물음 — 첫 답만 되돌리고 다시 쓴 답은 기록만
            reasons += _tag("repeat_question", repeat_reasons(answer, os.path.dirname(FRAMEWORK)))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from idea_check import topic_table_reasons  # 사람용 명세 1.13판 3절: 구상의 둘째 답부터 여덟 주제 표를 보이기 전에는 세부 질문으로 가지 못한다
            reasons += _tag("idea_check", topic_table_reasons(answer, os.path.dirname(FRAMEWORK)))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from dialogue_flow import hook_reasons as dialogue_reasons  # 「알아들은 것」이 사용자 말씀을 옮겨 적은 글인지 · 「네」만 이어진 뒤 질문을 하나씩 하는지 · 승인 뒤 다시 허락을 묻거나 멈추는지
            reasons += _tag("dialogue_flow", dialogue_reasons(answer, os.path.dirname(FRAMEWORK), False, data.get("transcript_path"), verdict))  # 2026-11-19: 받은 답 판정을 넘겨 판정을 두 번 부르지 않는다
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from idea_cells import hook_reasons  # 3회차 E1 T3-B032 REQ-H03-55 · 65 ~ 67: 처음 구상 칸을 쓴 답을 구상답기록.md(상세 계층)와 맞춰 본다
            reasons += _tag("idea_cells", hook_reasons(answer, os.path.dirname(FRAMEWORK)))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from full_check import hook_reasons as full_check_reasons  # 3회차 E5 T3-B008 REQ-H01-27 · 28 · 34: 살핌이 있어야 하는 순간의 답에 「전체 점검」이 있는지(단계.json 이 있는 프로젝트만)
            reasons += _tag("full_check", full_check_reasons(answer, os.path.dirname(FRAMEWORK), verdict))
            from full_check import debt_reasons  # G13a REQ-H01-28: 단계를 넘길 때 앞 답에 「전체 점검」이 없었으면 다음 답이 그 칸을 보여야 끝난다
            reasons += _tag("full_check", debt_reasons(answer, os.path.dirname(FRAMEWORK), dry))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from ai_judge import answer_context
            from control_gates import copy_guess_reasons, decision_report_reasons, start_reasons  # K4( 원인 D): 통제 요구는 기록만 하지 않고 첫 답에서 한 번 되돌린다(업무 시작 답 · 스스로 정한 것 보고 · 「비슷하게」 넘겨짚기)
            reasons += _tag("control_gates", start_reasons(answer, verdict, os.path.dirname(FRAMEWORK)) + decision_report_reasons(answer, verdict)
                            + copy_guess_reasons(answer, verdict, answer_context()))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from answer_claims import no_tool_reason  # 2회차 마감 2회째(전체 과정 말 9~11): 쓰기 도구를 부르지 않은 턴에서 기록했다고 하는 거짓 보고
            found = no_tool_reason(answer, data.get("transcript_path"))
            if found:
                reasons += _tag("answer_claims", [found])
            from answer_claims import leftover_reasons, map_reasons  # 지도의 ✓ 를 기록 파일과 대조(전체 과정 말 11) · 「남은 일 없음」을 장부와 대조(말 19)
            reasons += _tag("answer_claims", map_reasons(answer, os.path.dirname(FRAMEWORK)))
            reasons += _tag("answer_claims", leftover_reasons(answer, os.path.dirname(FRAMEWORK)))
            from answer_claims import closing_reasons  # F5d 상-5 뒤쪽 · 중-12: 회차 리뷰 관문 · all-done 이 거절한 일을 답이 끝났다고 말함
            reasons += _tag("answer_claims", closing_reasons(answer, os.path.dirname(FRAMEWORK)))
            from answer_claims import intake_reasons, stage_claim_reasons  # F5d 중-10 · 중-11: 진행 알림 0 번 · 접수 분류와 다른 답 · 단계 기록보다 앞선 단계로 넘어갔다는 답
            reasons += _tag("answer_claims", stage_claim_reasons(answer, os.path.dirname(FRAMEWORK)))
            reasons += _tag("answer_claims", intake_reasons(answer, os.path.dirname(FRAMEWORK)))
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    project_dir = os.path.dirname(FRAMEWORK)
    active_now = bool(data.get("stop_hook_active"))
    if active_now:  # G7f: 다시 쓰는 답에서도 「보인 뒤에 초안이 또 바뀜」 은 본다(처음 쓰는 답은 위 dialogue_flow.hook_reasons 가 이미 봄 · show 를 다시 부르면 풀린다)
        try:
            from dialogue_flow import stale_show_reasons
            reasons += _tag("dialogue_flow", stale_show_reasons(project_dir))
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    try:
        from symbol_check import hook_reasons as symbol_reasons, doc_reasons  # 4회차 F1 T4-B019 REQ-H02-36 ~ 40 · 49: 기본 보고의 번호 · 기호 · 정한 용어 · 사용자 문서(다시 쓴 답에서도 풀어 말한 용어는 남김)
        reasons += _tag("symbol_check", symbol_reasons(answer, project_dir, active_now) + doc_reasons(project_dir, active_now, dry))
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    try:
        from structure_check import hook_reasons as structure_reasons  # K4(REQ-H07-102): 구조 다듬기 알림을 「알렸다」고 적은 뒤 사용자께 가는 답에 찾은 곳이 정말 보이는지(보이면 알림을 마친 것으로 기록 · 다시 쓴 답에서도 기록)
        reasons += _tag("structure_check", structure_reasons(answer, project_dir, active_now, dry))
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    try:
        from picture_rules import hook_reasons as picture_reasons, note_position  # 4회차 F1 T4-B020 REQ-H02-53 · 57 · 59: 정해 둔 순간의 그림 · 「지금 위치」 칸 / 지도 그림의 자리(REQ-H02-55)는 G6b 중-5 로 되돌리지 않고 기록만
        reasons += _tag("picture_rules", picture_reasons(answer, project_dir, verdict, active_now))
        if not dry:
            note_position(answer, project_dir)
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    try:
        from unfinished_stop import reasons as unfinished_reasons  # G6b 중-6: 할 일을 다음 답으로 미루며 질문 없이 차례를 끝내는 답
        reasons += _tag("unfinished_stop", unfinished_reasons(answer, active_now))
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    try:
        from decision_cite import hook_reasons as decision_reasons  # 4회차 F1 T4-B022 REQ-H02-67 · 74 · 75: 결정을 번호만으로 가리키지 않기 · 「관련 결정」 줄
        reasons += _tag("decision_cite", decision_reasons(answer, project_dir, verdict, active_now))
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    try:
        from risk_check import hook_reasons as risk_reasons  # 4회차 F2a T4-B033 REQ-H03-58 · 62 · 63 · 64: 보안 수준을 보이는 답의 모양 · 기록과의 맞춤 · 기술 등급을 고르게 하지 않기
        reasons += _tag("risk_check", risk_reasons(answer, project_dir, active_now))
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    if dry and not data.get("stop_hook_active"):  # 답의 주장 대조: 조임 정도가 되돌림이면 미리 본다(조임 기록은 실제 답 끝 검사가 남긴다)
        try:
            from answer_claims import false_claims
            from trust import RECORD, action_for, read_tighten
            project = os.path.dirname(FRAMEWORK)
            level = read_tighten(project)["정도"]
            reasons += _tag("answer_claims", [c["내용"] for c in false_claims(answer, project, verdict) if action_for(level, c["종류"]) != RECORD])
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    return _narrow(reasons)


if __name__ == "__main__":
    if os.environ.get("FRAMEWORK_JUDGE_RUN"):  # 리뷰 1 중-3: 만들지 않은 AI 의 판정자 세션(core/judge_run.py 가 붙임)의 글은 만든 AI 의 답이 아니다 — 틀 검사 · 기록에 넣지 않고 바로 끝낸다
        sys.exit(0)
    try:
        from answer_shape import record_length
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # 표준 입력은 바이트로 받아 UTF-8 로 푼다
        answer = data.get("last_assistant_message") or ""
        record_length(answer)  # stop_hook_active 와 상관없이 답마다 한 번
        verdict, prev_map, save_map, asked = context(answer)
        reasons = pending_reasons(answer, data, verdict, prev_map, asked)
        tagged = list(TAGGED)  # 이 답에서 되돌림 검사가 찾은 (출처, 까닭)
        if data.get("stop_hook_active"):  # K1: 사용자에게 가는 다시 쓴 답은 되돌리지 못하니, 첫 답과 같은 검사를 기록용으로만(dry) 돌려 어긋남을 답검사.jsonl 에 남긴다
            import ai_judge
            ai_judge.CACHE_ONLY = True  # 기록용 다시 돌리기는 작은 AI 를 새로 부르지 않는다(첫 답 때의 캐시만 · 없으면 낱말 판정으로 물러남)
            try:
                pending_reasons(answer, dict(data, stop_hook_active=False), verdict, prev_map, asked, dry=True)
                tagged = tagged + [t for t in TAGGED if t not in tagged]
            except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
            finally:
                ai_judge.CACHE_ONLY = False
        if not data.get("stop_hook_active"):
            try:
                from display_hook import consume_hidden  # 화면 훅이 감춘 글이면 다른 검사 결과와 상관없이 되돌린다( 2차 · 감춘 답이 사라지지 않게)
                if consume_hidden(data.get("session_id"), answer):
                    reasons.insert(0, HIDDEN_NOTE)
            except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
        try:  # T2-F05 REQ-H08-99 · 131: 완료 · 승인 · 남은 일 · 사람 확인을 말한 답을 기록과 대조한다 — 판정은 막는 정도 0 에서도 돈다(어긋남을 남기려고)
            from answer_claims import false_claims
            from trust import decide_action, record_answer_claims
            project = os.path.dirname(FRAMEWORK)
            claims = false_claims(answer, project, verdict)  # 주장 칸 넷은 위의 답 판정 한 번에 들어 있다(답 하나에 모델을 두 번 부르지 않음 · 판정이 없거나 칸이 빠지면 낱말로 물러남)
            if not data.get("stop_hook_active"):  # 되돌림은 첫 답에서만(되풀이 막기) · 정도 0 이면 동작이 「기록」이라 되돌리지 않는다
                for kind in dict.fromkeys(c["종류"] for c in claims):
                    decided = decide_action(project, kind)
                    if decided["동작"] != "기록" and decided["알림"]:
                        reasons.append(decided["알림"])
            if data.get("stop_hook_active"):  # F5g 하-1: 되돌린 뒤 다시 쓴 답은 새 대조(회차 닫음 · 단계 이동 · 접수 분류)를 돌려 되돌리지는 않고 어긋남 기록에만 남긴다 — 사용자에게 가는 답의 거짓 주장이 기록에서 빠지지 않게
                try:
                    from answer_claims import closing_reasons, intake_reasons, stage_claim_reasons
                    claims = list(claims) + [{"종류": "완료 주장", "내용": t} for t in closing_reasons(answer, project) + stage_claim_reasons(answer, project) + intake_reasons(answer, project)]
                except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                    error_log.note(__name__, _err)
                    pass
            if claims and (not reasons or data.get("stop_hook_active")):  # 사용자에게 가는 답의 거짓 주장만 어긋남 기록에 남긴다
                record_answer_claims(project, claims)
        except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        if not reasons or data.get("stop_hook_active"):  # 사용자에게 간 답(되돌리지 않았거나 되돌려 다시 쓴 답)만 지도를 남기고 답 검사에 센다 — 되돌린 답은 사용자에게 가지 않는다(2회차 D16)
            try:
                if save_map:
                    save_map(answer)
            except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
            try:
                from answer_audit import record as record_audit  # 답 검사(막지 않는 나중 검사)를 답검사.jsonl 에 쌓는다
                record_audit(answer, verdict, tagged=tagged if data.get("stop_hook_active") or tagged else None)  # 답 검사 줄이기: 되돌리지 않고 지나간 첫 답의 꼴 어긋남도 기록에 남긴다
            except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
        if reasons and not data.get("stop_hook_active"):  # K1: 되돌린 첫 답의 어긋남도 어디엔가 남긴다(사용자에게 가지 않은 답이라 검사한 답 수에는 세지 않음)
            try:
                from answer_audit import record_bounce
                record_bounce(answer, tagged)
            except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
        try:
            from display_hook import set_bounced  # 되돌려 다시 쓰는 동안 화면 훅이 그 답을 감추지 않게 표지를 남기고, 다시 쓴 답의 Stop 에서 지운다
            set_bounced(data.get("session_id"), bool(reasons) and not data.get("stop_hook_active"))
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        if reasons:
            reasons.append(REWRITE_NOTE)  # 사유를 모아 내는 이 한 곳에만 붙인다
            print(json.dumps({"decision": "block", "reason": " ".join(reasons)}))  # ensure_ascii 기본값: 출력 인코딩과 상관없이 읽힌다
    except Exception as _err:  # 답을 끝내는 일을 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
