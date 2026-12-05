"""화면에 답을 보이는 순간(MessageDisplay) 답 끝 검사가 되돌릴 첫 답을 감춘다(2회차 D13 체험 결함 · 시험 = test_round2_d13e.py).

화면 표시만 바뀐다 — 대화 기록과 AI 가 보는 글은 그대로다(Claude Code 공식 문서 hooks · MessageDisplay).
대화 화면에서는 완성된 줄 묶음마다 한 번씩 불리고(delta = 새로 완성된 줄만) `claude -p` 에서는 메시지마다 한 번(final 참 · delta 가 전체)이다.
- 이 턴에서 아직 감춘 적이 없으면: final 이 아닌 묶음은 delta 를 임시 폴더에 쌓고 빈 글을 낸다. final 에서 모은 전체 글을 보고,
  「알아들은 것:」 · 「제 생각:」 줄 머리가 하나도 없는 글(도구 앞의 짧은 말)은 최종 답으로 보지 않아 그대로 낸다(감추지 않고 「한 번」도 쓰지 않는다).
  줄 머리가 있으면 낱말 형식 검사를 하고, 통과하지 못하면 감춤 한 줄, 통과하면 전체 글을 한 번에 낸다.
- 감춘 턴의 이후 메시지는 검사 없이 원문 그대로 둔다(아무것도 내지 않음). 답 끝 검사(answer_hook.py)는 한 번만 되돌리므로, 다시 쓴 답까지 감추면 그 답이 사라진다.
- 감출 때 표지(세션 id + 글 해시)를 남기고, 답 끝 검사는 그 글을 다른 검사 결과와 상관없이 반드시 한 번 되돌린다(consume_hidden). 표지를 못 남기면 감추지 않는다.
- 답 끝 검사가 되돌려 다시 쓰는 중에는(표지 bounced · set_bounced) 감추지 않는다: 다시 쓴 답을 감추면 Stop 이 더 되돌리지 않아 답이 사라진다(`claude -p` 실측).
- 오류가 나면 원문이 보이게 한다: 묶음은 아무것도 내지 않고, final 은 모은 글(못 읽으면 그 delta)을 낸다. 검사 예외도 같다.
검사 = 답 끝 훅 둘의 pending_reasons 를 미리 부른다(would_bounce · 2026-11-08 체험 첫 답: 낱말 검사만 보던 화면 훅이 답 끝 검사의 지도 자리 규칙을 몰라 두 번 보임). 규칙은 답 끝 훅에만 있다.
작은 AI 판정을 기다리므로 설치본의 훅 제한 시간을 늘렸다(build.py) · 판정이 흔들려 미리 보기는 통과하고 답 끝에서 되돌리면 두 번 보일 수 있다(같은 글의 판정은 저장값을 쓰므로 5분 안에는 같다).
임시 폴더 = 시스템 임시 폴더 아래 framework-display-<프레임워크 경로 해시>. 프레임워크 폴더 = 이 파일의 세 단계 위.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import time

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
HIDDEN = "(답을 고쳐 다시 씁니다)\n"


def state_dir():
    return os.path.join(tempfile.gettempdir(), "framework-display-" + hashlib.sha1(FRAMEWORK.encode("utf-8")).hexdigest()[:10])


def _file(kind, ident):
    return os.path.join(state_dir(), kind + "-" + hashlib.sha1(ident.encode("utf-8")).hexdigest()[:16])


def _hidden_path(session_id, text):
    """감춘 글의 표지 파일 경로. 세션 id 와 글(앞뒤 공백 뺀 것)의 해시 — Stop 훅(answer_hook.py)이 last_assistant_message 와 session_id 로 같은 경로를 만든다."""
    sid = session_id if isinstance(session_id, str) else ""
    return _file("hidden", sid + "\0" + text.strip())


def mark_hidden(session_id, text, turn):
    """글을 감췄다는 표지 둘을 남긴다: 글 표지(Stop 이 반드시 되돌리게) · 턴 표지(이 턴에는 더 감추지 않음). 쓰지 못하면 예외."""
    os.makedirs(state_dir(), exist_ok=True)
    with open(_hidden_path(session_id, text), "w", encoding="utf-8", newline="\n") as f:
        f.write("1")
    try:
        with open(_file("turn", turn), "x", encoding="utf-8", newline="\n") as f:
            f.write("1")
    except FileExistsError:  # 이번 차례 표지가 이미 있으면 그대로 둔다
        pass


def consume_hidden(session_id, text):
    """Stop 훅이 부른다: 이 글이 화면에서 감춘 글이면 표지를 지우고 참. 오류는 거짓."""
    try:
        path = _hidden_path(session_id, text)
        if os.path.exists(path):
            os.remove(path)
            return True
    except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("display_hook:consume_hidden", _err)
        pass
    return False


def _bounced_path(session_id):
    return _file("bounced", session_id if isinstance(session_id, str) else "")


def set_bounced(session_id, bounced):
    """Stop 훅(answer_hook.py)이 부른다: 이번에 답을 되돌렸으면 표지를 남기고(참), 다시 쓴 답을 마친 Stop 이거나 되돌릴 것이 없으면 지운다(거짓).
    표지가 있는 동안 화면 훅은 감추지 않는다 — 되돌려 다시 쓰는 중인 답을 감추면 Stop 이 한 번만 되돌리므로 그 답이 사라진다( 2차 실측: 틀 없는 첫 말을 되돌린 뒤 다시 쓴 답이 감춰짐)."""
    try:
        if bounced:
            os.makedirs(state_dir(), exist_ok=True)
            with open(_bounced_path(session_id), "w", encoding="utf-8", newline="\n") as f:
                f.write("1")
        elif os.path.exists(_bounced_path(session_id)):
            os.remove(_bounced_path(session_id))
    except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("display_hook:set_bounced", _err)
        pass


def _bounced(session_id, max_age=3600):
    """되돌려 다시 쓰는 중인가(표지가 한 시간 안에 남은 것). 마치는 Stop 이 오지 않은 낡은 표지는 무시한다."""
    try:
        return time.time() - os.path.getmtime(_bounced_path(session_id)) < max_age
    except OSError as _err:  # 표지를 못 읽으면 다시 쓰는 중이 아닌 것으로 본다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("display_hook:_bounced", _err)
        return False


def would_bounce(text, data):
    """답 끝 훅 둘(answer_hook · stop_hook)과 같은 규칙으로 미리 본다. 작은 AI 판정은 같은 글이면 한 번만 부르므로 답 끝 검사가 그 값을 그대로 쓴다."""
    import answer_hook
    import stop_hook
    verdict, prev_map, _, asked = answer_hook.context(text)
    return answer_hook.pending_reasons(text, data, verdict, prev_map, asked, dry=True) + stop_hook.pending_reasons(text)


def _collected(message):
    """쌓아 둔 묶음 [(index, delta)] — 깨진 줄은 건너뛴다. 파일이 없으면 빈 목록."""
    parts = []
    try:
        with open(_file("msg", message), encoding="utf-8") as f:
            for line in f:
                try:
                    item = json.loads(line)
                    parts.append((item["i"], item["d"]))
                except (ValueError, KeyError, TypeError) as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("display_hook:_collected", _err)
                    continue
    except OSError as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("display_hook:_collected", _err)
        pass
    return parts


def _sweep(older_than=86400):
    """하루 넘은 표지 · 임시 파일을 치운다(턴 표지는 final 뒤에도 남아야 같은 턴의 다음 메시지를 알아본다)."""
    now = time.time()
    for name in os.listdir(state_dir()):
        path = os.path.join(state_dir(), name)
        try:
            if now - os.path.getmtime(path) > older_than:
                os.remove(path)
        except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("display_hook:_sweep", _err)
            pass


def run(data):
    """화면에 낼 글을 돌려준다. None = 아무것도 내지 않음(원문이 그대로 보임). 오류는 그대로 올려 main 이 원문 쪽으로 돌린다."""
    turn, message, index, final, delta = data["turn_id"], data["message_id"], data["index"], data["final"], data["delta"]
    if not (isinstance(turn, str) and turn and isinstance(message, str) and message and isinstance(delta, str)
            and isinstance(index, int) and not isinstance(index, bool) and index >= 0 and isinstance(final, bool)):
        raise ValueError("MessageDisplay 입력 꼴이 다름")
    if os.path.exists(_file("turn", turn)):
        return None  # 이 턴에서 이미 한 번 감췄다: 이후 메시지는 검사하지 않고 원문 그대로(다시 쓴 답까지 감추면 사라진다)
    if _bounced(data.get("session_id")):
        return None  # 답 끝 훅이 되돌려 다시 쓰는 중인 답: 감추지 않는다
    if not final:
        os.makedirs(state_dir(), exist_ok=True)
        with open(_file("msg", message), "a", encoding="utf-8", newline="\n") as f:  # 저장에 실패하면 예외 → 원문이 그대로 보임
            f.write(json.dumps({"i": index, "d": delta}, ensure_ascii=False) + "\n")
        return ""
    parts = _collected(message)
    text = "".join(d for _, d in parts) + delta
    try:
        os.remove(_file("msg", message))
        _sweep()
    except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("display_hook:run", _err)
        pass
    if not parts and index:
        return None  # 앞 묶음이 하나도 저장되지 않았다(모두 원문으로 이미 보임): 이 delta 도 원문 그대로
    if [i for i, _ in parts] != list(range(index)):
        return text  # 중간 묶음이 저장되지 않았다(그 묶음은 원문으로 이미 보임): 일부만 보고 감추지 않는다
    try:
        from answer_shape import _parse
        if not {"알아들은 것", "제 생각"} & set(_parse(text)[1]):
            return text  # 틀 줄 머리가 없는 글(도구 앞의 짧은 말)은 최종 답으로 보지 않는다: 감추지 않고 「한 번」도 쓰지 않는다
        if not would_bounce(text, data):
            return text
        mark_hidden(data.get("session_id"), text, turn)  # 표지를 못 남기면 아래 except 로 가 원문을 보인다(Stop 이 되돌릴 수 없는 글은 감추지 않음)
    except Exception as _err:  # 검사가 깨지거나 표지를 못 쓰면 원문
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return text
    return HIDDEN


def fallback(data):
    """run 이 오류로 끝났을 때: final 이면 이미 감춘 묶음을 모아 delta 와 함께 낸다(없으면 None = delta 원문)."""
    if not (isinstance(data, dict) and data.get("final") is True and isinstance(data.get("message_id"), str)):
        return None
    parts = _collected(data["message_id"])
    delta = data.get("delta")
    if not parts:
        return None
    return "".join(d for _, d in parts) + (delta if isinstance(delta, str) else "")


def main():
    if os.environ.get("FRAMEWORK_JUDGE_RUN"):  # 리뷰 1 중-3: 판정자 세션의 글은 감추지 않고 그대로 둔다
        return
    data = None
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # 표준 입력은 바이트로 받아 UTF-8 로 푼다
        out = run(data)
    except Exception as _first:  # 어떤 오류든 원문이 보이게 한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
        error_log.note(__name__, _first)
        try:
            out = fallback(data)
        except Exception as _err:  # 대신 보일 글을 못 만들면 감추지 않고 그대로 둔다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            out = None
    if out is not None:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "MessageDisplay", "displayContent": out}}))  # ensure_ascii 기본값: 출력 인코딩과 상관없이 읽힌다


if __name__ == "__main__":
    main()
