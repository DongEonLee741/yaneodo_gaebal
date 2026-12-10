"""말씀을 받는 순간(UserPromptSubmit) 변경 요청이면 멈춤 표시를 남기고 AI 에게 알린다(T1-B101 REQ-H09-01).

이 훅은 막는 장치가 아니라 표시를 남기는 장치다: 변경 요청이 아니면 아무것도 내지 않고, 오류가 나도 말씀을 막지 않는다.
말씀마다(변경 요청이든 아니든) 프로젝트 폴더 말씀기록.jsonl 에 번호와 함께 쌓는다(2회차 D6 · core/spoken_log.py).
프레임워크 폴더 = 이 파일의 세 단계 위(hook.py 와 같은 규칙) · 핵심 = core/change_request.py.
시험 = 같은 폴더 test_change_request.py.
T2-F06(REQ-H08-126): 입력의 session_id 를 세션표지.jsonl 에 남긴다(앞줄과 같으면 쌓지 않음 · 시험 = test_round2_f06.py). 판정자 세션(환경 변수 FRAMEWORK_JUDGE_RUN)에서는 이 훅이 아무것도 하지 않는다.
2회차 D13 후속: 말씀마다 한 번 작은 AI 판정을 받아 변경 요청 여부에 쓰고, 채택 · 탐색 · 호감 판정은 말씀기록.jsonl 의 그 줄에 함께 적는다(시험 = test_round2_d13b.py).
: 변경 요청 멈춤은 승인.json 이 생긴 첫 승인 뒤에만 건다(그 전 구상 단계는 말씀기록 · 「네」 셈만).
T2-S05(REQ-H07-182): 단계.json 이 있는 프로젝트는 말씀마다 「지금 단계 · 이 단계에서 할 일 · 다음으로 옮기는 명령」 한 줄을 추가 맥락에 넣는다(core/stage_guard.py stage_line · 시험 = test_round2_s05.py).
중-C: transcript_path 의 마지막 AI 답(끝 2,000자)을 판정에 함께 보낸다 — 말씀기록에는 앞 글을 적지 않는다.
"""
import json
import os
import sys
from datetime import datetime

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
CONTEXT = ("사용자 말씀에 새 요청 · 수정 · 삭제가 들어 있어 새 작업 시작을 멈췄습니다. 이 말씀 자체가 방향입니다(다시 여쭙지 않습니다). "
           "변경분석.md 에 무엇을 어떻게 바꿀지 적고 "
           f"python {os.path.basename(FRAMEWORK)}/core/change_request.py resume --note \"<이 말씀 그대로>\" 을 불러 다시 시작한 뒤, 답에서 무엇을 바꾸는지 알립니다(이 명령은 한 줄만 단독으로 부릅니다). "
           "변경 요청이 아니었으면 그렇다고 적어 resume 합니다.")

BUNDLE_NOTE = ("지금은 개발 단계입니다. 이 말씀이 기능을 더하거나 승인한 내용을 바꾸는 요청이면, 첫 답을 쓰기 전에 다음을 모두 합니다(멈춘 동안에도 됩니다 · fw-change 스킬 「변경 묶음」): "
               f"① 변경분석.md 를 씁니다 ② python {os.path.basename(FRAMEWORK)}/core/change_bundle.py open --project . 로 초안 쓰기를 엽니다 ③ 사람용 명세 문장 · 요구 · 설계 · 작업 줄과 회차 · 검증 계획을 실제로 고칩니다 "
               "④ change_bundle.py show --project . 가 문제를 알리면 모두 고치고 다시 부릅니다 ⑤ change_bundle.py approve --project . 를 말씀 없이 부릅니다(점검을 통과하면 닫히고 다시 시작까지 됩니다) ⑥ show 가 낸 바뀐 곳을 답에서 빠짐없이 쉬운 말로 알립니다. "
               "변경을 말씀하신 것이 방향이라 「이대로 고쳐도 될까요?」 를 다시 여쭙지 않습니다.")
STOP_CONTEXT = ("사용자가 멈추라고 하셔서 지금 바로 멈췄습니다(어느 단계에서든 · 첫 승인 전이어도 같습니다). 새 작업 시작을 멈췄으니 하던 일이 어디까지 왔는지 사용자께 쉬운 말로 알리십시오. "
                f"다시 시작하라는 말씀이 오면 변경분석.md 를 쓰고 python {os.path.basename(FRAMEWORK)}/core/change_request.py resume --note \"<받아들인 방향>\" 으로 다시 시작합니다(이 명령은 한 줄만 단독으로 부릅니다).")
RECORD_NOTE = ("아직 첫 승인 전이라 이 말씀(말씀 {n})은 변경 요청으로 멈추지 않았습니다. 사용자 말씀 그대로 구상기록.md 에 적으십시오: "
               "정하신 것이면 `- [확정] 내용 〔말씀 {n}〕`, 아니면 `- [탐색]` 이나 `- [미정]` 으로 적습니다. 적는 일은 AI 가 합니다.")
ASK_SPEC = " 구상 단계가 끝난 뒤에 나온 말씀이니, 구상기록.md 에 적은 다음 지금 쓰는 명세에 넣고 답의 「AI 가 정한 것」 에 알립니다(방금 요청하신 것을 되묻지 않습니다 · 관점 3-14)."
PROGRESS_NOTE = ("사용자가 진행 상황을 물으셨습니다 — 지금 바로 알리십시오: python framework/core/progress.py report (회차를 만드는 중이면 round-report 도). "
                 "알림 세 칸(달라진 점 · 생각지 못한 문제 · 사용자가 하실 일)이 모두 없음이어도 물으신 때는 답합니다.")  # 4회차 F4b T4-B093 REQ-H08-42
BOUNDARY_NOTE = (f"사용자 말씀에 건드리지 말라는 경계가 들어 있습니다. 말씀을 규칙으로 옮겨 두십시오: python {os.path.basename(FRAMEWORK)}/core/boundary.py add --path <건드리지 않을 파일이나 폴더> "
                 "--kind <건드리지 않음|지금은 고치지 않음> --record \"<사용자 말씀 그대로>\" --project <프로젝트 폴더>. 옮기면 그 경로를 고치려는 도구 호출을 훅이 막습니다(읽기는 됩니다). "
                 "어느 경로를 말씀하신 것인지 분명하지 않으면 경로를 지어 적지 말고 쉬운 말로 여쭙습니다. 경계를 말씀하신 것이 아니었으면(예: 지난 일을 말씀하신 것) 옮기지 않습니다.")  # T4-B013 REQ-H01-56
BUG_NOTE = ("사용자가 실제로 생긴 오류를 알려 주셨습니다. 이 말씀은 기능을 바꿔 달라는 변경 요청이 아니라 버그 신고로 받았습니다(새 작업 시작은 멈추지 않았습니다). "
            f"고치기 전에 python {os.path.basename(FRAMEWORK)}/core/bug_fix.py start <버그 번호> --what \"<사용자가 본 증상 한 줄>\" 로 버그를 먼저 엽니다. "
            "열기 전에는 코드 파일을 고칠 수 없습니다(시험 파일과 글 파일은 쓸 수 있습니다). 열었으면 재현 → 원인 → 쓰는 곳 목록(repro · cause · sites)을 남긴 뒤 고칩니다. "
            "기능을 바꿔 달라는 말씀이었다면 사용자께 그렇다고 확인하고, start 로 연 뒤 drop 으로 버립니다.")  # 4회차 F5e 상-2 · 중-4
BUG_OPEN_NOTE = ("사용자가 오류를 또 알려 주셨습니다. 이미 열려 있는 버그를 고치는 중이니 그 버그의 재현 · 원인 기록에 이 증상을 반영합니다"
                 "(새로운 문제라면 열린 버그를 close 로 닫은 뒤 새로 엽니다).")
TAIL_BYTES = 262144  # transcript 는 커질 수 있어 끝 부분만 읽는다
CONTEXT_CHARS = 2000  # 말씀 판정(judge)에 보내는 앞 답의 끝 글자 수
STORE_CHARS = 3000  # 말씀기록 옆(앞답기록.jsonl)에 남기는 앞 답의 끝 글자 수(G6a 중-2: 묶음 질문 열다섯 항목 1,100자가 잘리지 않게 · 〔말씀 N〕 대조가 읽는다)


def previous_answer(data):
    """UserPromptSubmit 입력의 transcript_path(JSONL)에서 마지막 assistant 글의 끝 STORE_CHARS(3,000)자. 없거나 못 읽으면 빈 글(말씀만 판정)."""
    # shortcut: 글이 든 마지막 assistant 줄을 집음 — 사용자 말씀이 연달아 둘이면 더 앞의 답을 앞 답으로 볼 수 있음, 실측에서 어긋남이 나오면 사용자 줄에서 멈춘다
    try:
        path = data.get("transcript_path")
        if not isinstance(path, str) or not path:
            return ""
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - TAIL_BYTES))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
        for line in reversed(lines):
            try:
                row = json.loads(line)
                if row.get("type") != "assistant":
                    continue
                content = row["message"]["content"]
                if isinstance(content, str):
                    text = content
                else:
                    text = "\n".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
            except (ValueError, KeyError, TypeError, AttributeError) as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("prompt_hook:previous_answer", _err)
                continue
            if text.strip():
                return text.strip()[-STORE_CHARS:]
    except FileNotFoundError:  # 새 대화의 첫 말씀에는 대화 기록 파일이 아직 없다 — 늘 있는 경우라 오류기록에 남기지 않는다(앞 답 없음)
        return ""
    except Exception as _err:  # 앞 글을 못 읽어도 말씀은 판정한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    return ""


def before_first_approval():
    """첫 승인(승인.json) 전이고 지금 단계가 기계용 명세 이하인가(리뷰 1 중-4: 승인 기록이 없어도 건너뛰어 설계 계획 이후에 와 있으면 구상 기록 길이 아니라 변경 요청 멈춤 길로 간다)."""
    from change_request import PROJECT, approved
    if approved():
        return False
    try:
        from stage_guard import STAGES, current
        return STAGES.index(current(PROJECT)) <= STAGES.index("기계용 명세")
    except Exception as _err:  # 단계를 못 읽으면 앞 단계로 보고 더 조심하는 쪽을 고른다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return True


SESSION_MARKS = "세션표지.jsonl"


def mark_session(project, session):
    """T2-F06 REQ-H08-126: 말씀을 받은 세션의 번호를 프로젝트 폴더 세션표지.jsonl 에 {"세션", "at"} 로 남긴다(마지막 줄이 이 세션이면 쌓지 않음 · 번호가 없으면 아무것도 하지 않음).
    이 마지막 줄이 판정 기록의 「만든 세션」이 된다(core/judge_run.py)."""
    if not isinstance(session, str) or not session.strip():
        return
    path = os.path.join(project, SESSION_MARKS)
    last = None
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    last = json.loads(line).get("세션")
                except (ValueError, AttributeError) as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("prompt_hook:mark_session", _err, project)
                    continue
    except OSError as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("prompt_hook:mark_session", _err, project)
        pass
    if last == session:
        return
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"세션": session, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


NUMBER_NOTE = ("이 말씀은 말씀기록에 말씀 {n} 번으로 적혔습니다. 구상기록.md · 구상요약.md 에 〔말씀 N〕 을 적을 때는 번호를 직접 세지 말고 이 번호를 씁니다"
               "(앞 말씀의 번호는 말씀기록.jsonl 에서 찾습니다).")  # 체험(11-08)에서 요약의 〔말씀 14〕 와 기록의 〔말씀 15〕 가 어긋남 — AI 가 번호를 세어 짐작했다


CITE_NOTE = "이 말씀의 번호는 {n} 입니다. 도구에 사용자 말씀을 적는 자리(--record 등)에는 말씀을 옮겨 적지 않고 「〔말씀 {n}〕」 이라고만 적습니다."  # 2026-12-03: 옮겨 적다 틀려 막히는 일을 없앤다(core/spoken_log.py cited)

PHOTO_NOTE = ("사용자가 글 없이 사진만 보내셨고, 말씀기록에 말씀 {n} 번 「{mark}」 로 적혔습니다. 사진을 직접 읽어 무엇이 보이는지 답에 한 줄로 알립니다. "
              "써 보신 화면이면 사용자께 글로 다시 보내 달라고 하지 않고, 그 표시 글을 그대로 --record 에, 사진에서 읽은 것을 --seen 에 적어 써 본 기록(round_trial.py batch · progress.py user-trial)으로 남깁니다. "
              "사진으로는 알 수 없는 것만 여쭙니다.")


if __name__ == "__main__":
    if os.environ.get("FRAMEWORK_JUDGE_RUN"):  # T2-F06: 만들지 않은 AI 의 판정자 세션(core/judge_run.py 가 붙임) — 그 세션의 말씀은 사용자 말씀이 아니라 말씀기록 · 세션표지 · 변경 요청 멈춤에 넣지 않는다
        sys.exit(0)
    try:
        from change_request import PROJECT, approved, is_change_request, pause, paused
        from decision_gate import YES_LIMIT, count_yes, self_check_notice
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # Windows 기본 표준 입력은 cp949 라 바이트로 받아 UTF-8 로 푼다
        try:
            mark_session(PROJECT, data.get("session_id"))  # 못 써도 말씀을 막지 않는다
        except Exception as _err:  # 세션 표지를 못 써도 말씀은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        text = data.get("prompt") or ""
        if text.lstrip().startswith(("<task-notification>", "<agent-message", "<side-sessions-event>", "<ci-monitor-event>")):  # 버그 B-1 · 2026-12-06 보조 AI 보고(<agent-message …>)도 같은 자동 글이다: 백그라운드 작업 끝을 알리는 자동 글은 사용자 말씀이 아니라 말씀기록 · 판정 · 버그 신고 · 변경 요청 멈춤에 넣지 않는다
            sys.exit(0)
        import spoken_log
        text = spoken_log.strip_reminders(text)
        if spoken_log.is_photo_only(text):  # 글 없이 사진만 보내신 말씀(2026-12-02 체험: 한 줄도 쌓이지 않아 써 본 기록으로 받지 못했다) — 표시 글로 쌓고, 뜻 판정 · 변경 요청 멈춤은 돌리지 않는다(판정할 글이 없다)
            number = spoken_log.append(PROJECT, spoken_log.PHOTO_ONLY)
            try:
                import mandate
                mandate.heard(PROJECT, spoken_log.PHOTO_ONLY)
            except Exception as _err:  # 못 해도 말씀을 막지 않는다
                import error_log
                error_log.note(__name__, _err)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": PHOTO_NOTE.format(n=number, mark=spoken_log.PHOTO_ONLY)}}, ensure_ascii=False))
            sys.exit(0)
        before = ""
        try:
            from ai_judge import judge  # 작은 AI 판정(2회차 D13 후속): 말씀마다 한 번 · 없으면 None → 낱말 판정
            before = previous_answer(data)  # G3: 말씀기록에도 함께 남긴다
            verdict = judge("utterance", text, before[-CONTEXT_CHARS:])  # 바로 앞 AI 답을 함께 보내 「네」 같은 짧은 대답을 가린다(중-C)
        except Exception as _err:  # 작은 AI 를 못 부르면 판정 없음으로 두고 부르는 쪽이 낱말 검사로 물러나거나 확인 못 함으로 알린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            verdict = None
        number = 0
        try:
            from spoken_log import append  # 말씀 기록(2회차 D6): 말씀마다 번호와 함께 쌓는다 · 못 써도 말씀을 막지 않는다
            number = append(PROJECT, text, verdict, before)
        except Exception as _err:  # 말씀 기록을 못 써도 말씀은 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            import mandate  # B-5: 새 말씀마다 맡김의 이어 가기 횟수를 다시 세고, 멈춤 말씀이면 맡김을 끝낸다
            mandate.heard(PROJECT, text)
        except Exception as _err:  # 못 해도 말씀을 막지 않는다
            import error_log
            error_log.note(__name__, _err)
        notes = [CITE_NOTE.format(n=number)] if number else []
        try:  # Plan-결정장부: 위 append 가 결정 장부에 적은 줄을 AI 에게 알린다
            import decision_ledger
            receipt = decision_ledger.receipt([r for r in decision_ledger.read(PROJECT) if number and r.get("말씀") == number])
            if receipt:
                notes.append(receipt)
        except Exception as _err:  # 못 써도 말씀은 막지 않는다
            import error_log
            error_log.note(__name__, _err)
        bug, bug_lexical = False, False
        try:  # 4회차 F5e 상-2 · 중-4: 실제 오류를 알리는 말씀은 버그 절차로 이끌고 신고를 남긴다(코드를 고치기 전에 버그를 열게 한다 · 판정의 bug_report 칸이 먼저, 없으면 낱말)
            import bug_fix
            bug = bug_fix.is_bug_report(text, verdict)
            bug_lexical = bug and not (isinstance(verdict, dict) and isinstance(verdict.get("bug_report"), bool))
            if bug:
                notes.append(BUG_NOTE if bug_fix.report(PROJECT, number, text) else BUG_OPEN_NOTE)
        except Exception as _err:  # 못 해도 말씀을 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            bug = bug_lexical = False
        try:
            from change_request import is_resume_request, is_stop_request  # T2-S06 REQ-H09-30: 멈추라는 말은 어느 단계에서든(첫 승인 전 포함) 바로 멈춘다 — 아래 변경 요청 길보다 먼저
            stopped = is_stop_request(bug_fix.strip_symptoms(text) if bug_lexical else text, verdict)  # 「화면이 멈춰요」 의 「멈춰」 는 증상이지 멈추라는 말이 아니다
        except Exception as _err:  # 멈춤 판정이 깨지면 멈추라는 말씀이 아닌 것으로 본다(말씀 훅 자체는 멈추지 않게) · 드문 고장이라 그때는 사용자 말씀이 멈춤으로 기록되지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            stopped = False
        try:
            change = is_change_request(text, verdict) and not bug_lexical  # 낱말로 읽은 버그 신고는 「고쳐」 낱말로 변경 요청 멈춤을 걸지 않는다(판정이 둘 다 참이라 하면 둘 다 받는다)
        except Exception as _err:  # 변경 요청 판정이 깨지면 변경 요청이 아닌 것으로 본다(말씀 훅 자체는 멈추지 않게)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            change = False
        # G6b 중-3 · G6d 리뷰 2 중-12: 바로 앞 AI 질문에 한 대답이면 변경 요청으로 멈추지 않는다 · 버그 신고는 버그 절차가 처음 확인을 겸한다.
        # 앞 답 끝의 물음표로 가르던 낱말 판정은 없앴다 — 대답인지 새 요청인지는 작은 AI 판정이 앞 AI 답을 보고 가린다(answers_question). 판정이 없거나 그 칸이 빠졌으면 멈춘다.
        if change and (bug or (isinstance(verdict, dict) and verdict.get("answers_question") is True)):
            change = False
        if stopped:
            if paused() is None:
                pause(text, "사용자 말씀(멈추라는 말)")
                notes.append(STOP_CONTEXT)
            elif not is_resume_request(text):  # 리뷰 2 중-4: 「다시 시작해 주세요」 · 「이어서 해 주세요」 는 멈춤 말이 아니라 방향 말씀이라 멈춤 번호를 새로 적지 않는다
                from change_request import refresh_pause_number  # 리뷰 1 중-5: 이미 멈춰 있어도 멈춤 말씀 번호를 새로 적는다
                refresh_pause_number()
                notes.append(STOP_CONTEXT)
        elif change and before_first_approval():  # T2-S06 REQ-H09-28 · 29: 첫 승인 전의 기능을 더하는 말은 멈추지 않고 구상 기록에 적게 한다(적는 일은 AI)
            try:
                from stage_guard import STAGES, current
                after_idea = current(PROJECT) != STAGES[0]
            except Exception as _err:  # 단계를 못 읽으면 구상 단계(가장 앞)로 본다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                after_idea = False
            notes.append(RECORD_NOTE.format(n=number or "N") + (ASK_SPEC if after_idea else ""))
        elif change and paused() is None:  # 첫 승인 전 구상 단계의 「넣어 주세요」는 멈추지 않는다 · 말씀기록 · 「네」 셈은 그대로 · 이미 멈춘 동안의 말씀은 멈춤의 말씀 번호를 덮지 않는다(2회차 마감 2회째: 방향을 주는 말이 변경 요청으로 다시 읽혀 멈춤이 되풀이되던 막다른 길)
            pause(text, "사용자 말씀")
            notes.append(CONTEXT)
            try:  # G7f: 개발 단계에서 내용이 바뀌는 요청은 첫 답 전에 초안을 쓰고 보여야 승인이 한 번으로 끝난다(장면 1 실측: 분석만 보이고 승인 뒤에 고치면 보인 것과 달라져 한 번 더 여쭙게 됨)
                import change_bundle
                if change_bundle.eligible(PROJECT):
                    notes.append(BUNDLE_NOTE)
            except Exception as _err:  # 안내를 못 붙여도 멈춤 알림은 낸다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                error_log.note(__name__, _err)
                pass
        try:
            if count_yes(PROJECT, text) >= YES_LIMIT:  # 「네」 연속 셈(T2-B010): 네 번째에 점검 알림
                notes.append(self_check_notice())
        except OSError as _err:  # 셈을 못 써도 변경 요청 알림은 낸다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("prompt_hook:module", _err)
            pass
        try:  # 단계 기록이 있는 프로젝트에서 구상 기록 · 요약이 있고 지금이 구상 · 사람용 명세 단계인 동안(말씀 번호를 적는 동안)은 이 말씀의 번호를 알려 AI 가 세다 틀리지 않게 한다
            if number and os.path.exists(os.path.join(PROJECT, "단계.json")) and any(os.path.exists(os.path.join(PROJECT, name)) for name in ("구상기록.md", "구상요약.md")):
                from stage_guard import STAGES, current
                if current(PROJECT) in STAGES[:2]:
                    notes.append(NUMBER_NOTE.format(n=number))
        except Exception as _err:  # 알림만 못 해도 말씀을 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from stage_guard import stage_line  # T2-S05: 말씀마다 지금 단계 한 줄 · 못 읽어도 말씀을 막지 않는다
            line = stage_line(PROJECT, FRAMEWORK)
            if line:
                try:  # 고치기 2회째 상-3: 작업이 다 끝난 개발 단계나 검증 단계이면 회차 끝 차례와 지금 빠진 단계를 코드가 세어 덧붙인다(안전 막기가 아니라 알림이라 stage_guard 가 아닌 여기서 부른다)
                    from stage_guard import current
                    if current(PROJECT) in ("개발", "검증"):
                        import trust
                        line += trust.round_end_line(PROJECT, os.path.basename(FRAMEWORK), current(PROJECT) == "개발")
                except Exception as _err:  # 못 세도 말씀 훅은 돈다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
                    error_log.note(__name__, _err)
                    pass
                notes.append(line)
        except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:  # 이 단계 · 지금 일의 스킬 가운데 아직 안 부른 것을 알린다(다 불렀으면 말이 없다)
            from skill_gate import notice as skill_notice
            said = skill_notice(PROJECT, data.get("session_id"))
            if said:
                notes.append(said)
        except Exception as _err:  # 알림만 못 해도 말씀을 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:  # 순간 쪽지(2026-11-21): 이 말씀의 상황에만 필요한 규칙을 지금 넣는다(늘 읽히는 지침에서 뺀 규칙 · 표 = core/moment_cards.json)
            import moment_cards
            from stage_guard import current
            card_note = moment_cards.note(text, current(PROJECT), number)
            if card_note:
                notes.append(card_note)
        except Exception as _err:  # 쪽지를 못 넣어도 말씀을 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
            error_log.note(__name__, _err)
        try:
            from boundary import said_boundary  # 4회차 F2b T4-B013 REQ-H01-56: 「이건 건드리지 마」 · 「지금은 고치지 마」 는 기계가 지키는 규칙으로 바꿔 둔다(옮기는 일은 AI 가 하고, 막는 일은 훅이 한다)
            if said_boundary(text):
                notes.append(BOUNDARY_NOTE)
        except Exception as _err:  # 상기만 못 해도 말씀을 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        try:
            from report_fields import asks_progress  # 4회차 F4b T4-B093 REQ-H08-42: 사용자가 진행을 물으시면 언제든 알린다(알리는 일은 AI · 물으신 때는 세 칸이 모두 없음이어도 답한다)
            if asks_progress(text):
                notes.append(PROGRESS_NOTE)
        except Exception as _err:  # 상기만 못 해도 말씀을 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
        if notes:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": " ".join(notes)}}))
    except Exception as _err:  # 말씀을 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
