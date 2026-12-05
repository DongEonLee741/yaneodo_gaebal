"""맡김: 사용자가 「끝까지 맡깁니다」처럼 일을 맡기시면, 남은 일이 있는 동안 묻지 않고 이어 간다(버그 B-5 · 사용자 체험 26번).

요구 번호: REQ-H08-58.
- give(프로젝트, 말씀): 말씀기록의 가장 나중 말씀과 통째로 같아야 받는다(spoken_log.fresh_last) → 맡김.json.
- heard(프로젝트, 말씀): 말씀 훅이 새 말씀마다 부른다. 멈춤 낱말이 있으면 맡김을 끝내고, 아니면 이어 가기 횟수를 다시 센다.
- continue_reason(프로젝트, 답): 맡김이 있고, 답에 사용자께 묻는 질문이 없고, 남은 일(열린 버그)이 있으면 이어 가라는 까닭 글(횟수를 하나 씀) · 아니면 None.
- active(프로젝트): 지금 맡김(dict) 또는 None. 다시 판정받기(judge_run.allow)는 맡김이 있으면 맡김 말씀을 허락으로 받는다.
지우기 · 위험한 명령 · 바깥 전송 · 비용 큰 일의 허락은 맡김으로 대신하지 않는다(각 관문이 그대로 묻는다).
2026-11-29 공개 재검증(관점 1-10 · 3-21 · 7-U1): 이어 가기가 기본이다 — 맡김.json 이 없어도 맡긴 것으로 보고, 남은 일에 작업 장부의 끝나지 않은 작업도 센다.
멈추라는 말씀이 오면 끝나고, 그 뒤 새 말씀이 오면 다시 이어 간다. 다섯 가지(지우기 · 바깥 전송 · 비밀값 · 돈 · 배포)에 닿는 질문으로 끝난 답만 멈출 수 있다.
시험 = adapters/claude-code/test_mandate_continue.py.
"""
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spoken_log  # noqa: E402

FILE = "맡김.json"
LIMIT = 30  # 사용자 말씀 없이 이어 가는 횟수(끝없이 돌며 사용량을 쓰지 않게)
STOP_WORDS = re.compile(r"멈춰|멈추|그만(?:해|하|두)|중단해|중단하")  # 「중단된 곳부터」 · 「여기까지 했으면」 은 멈추라는 말이 아니다
QUESTION = re.compile(r"[?？]\s*$")
FIVE = re.compile(r"지우|삭제|지워|보내|전송|올리|비밀|암호|키|돈|비용|결제|구입|배포|공개")  # 사용자를 멈춰 세워도 되는 다섯 가지
FENCE = re.compile(r"```.*?```", re.S)
TOOL_ROW = re.compile(r'"k":\s*"(?:file|cmd)"')  # 사실장부.jsonl 의 도구 사용 줄(facts_hook 이 적음)


def _path(project):
    return os.path.join(project, FILE)


DEFAULT = {"on": True, "말씀": "기본 이어 가기", "left": LIMIT}


def active(project):
    if not os.path.exists(_path(project)):
        return dict(DEFAULT)
    try:
        with open(_path(project), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError) as _err:  # 맡김 기록이 깨졌으면 오류기록에 남기고 맡김이 없는 것으로 본다(묻는 쪽으로 물러남)
        import error_log
        error_log.note_broken("mandate:active", _err, project)
        return None
    return m if m.get("on") else None


def _write(project, m):
    with open(_path(project), "w", encoding="utf-8", newline="\n") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)


def give(project, record):
    row, why = spoken_log.fresh_last(project, record)
    if row is None:
        raise ValueError(f"맡김 말씀을 받지 않습니다 — {why}")
    _write(project, {"on": True, "말씀 번호": row["n"], "말씀": row["text"], "at": datetime.now().isoformat(timespec="seconds"), "left": LIMIT})


def end(project, why):
    m = active(project)
    if m:
        m.update(on=False, ended=datetime.now().isoformat(timespec="seconds"), why=why)
        _write(project, m)


def heard(project, text):
    m = active(project)
    if not m:
        if not STOP_WORDS.search(text or ""):  # 멈춘 뒤 새 말씀이 오면 다시 이어 간다
            _write(project, dict(DEFAULT, at=datetime.now().isoformat(timespec="seconds")))
        return
    if STOP_WORDS.search(text or ""):
        end(project, f"사용자 말씀: {text[:60]}")
    else:
        m["left"] = LIMIT
        m.pop("seen", None)  # 새 말씀 뒤 첫 끝은 다시 되돌릴 수 있다
        _write(project, m)


def _asks(answer):
    """답이 다섯 가지에 닿는 질문으로 끝나는가(그 밖의 질문은 이어 가기를 멈추지 못한다 · 관점 3-10)."""
    return any(QUESTION.search(line.strip()) and FIVE.search(line) for line in FENCE.sub("", answer or "").splitlines() if line.strip())


def _left_work(project):
    # shortcut: 남은 일 = 열린 버그 + 작업 장부의 끝나지 않은 작업(계획의 남은 단계 · 문서 단계는 못 봄), 고칠 때 = 그 밖에서 멈춘 것이 실측될 때
    import bug_fix
    import trust
    st = bug_fix.current(project)
    work = [f"열린 버그 {st['id']}({st.get('what') or ''})"] if st else []
    tasks = trust.unfinished_tasks(project)
    if tasks:
        work.append("끝나지 않은 작업 " + ", ".join(tasks[:5]) + (" 외" if len(tasks) > 5 else ""))
    return work


def _tool_rows(project):
    """사실 장부에 적힌 도구 사용(파일 고침 · 명령) 줄 수 — 되돌린 뒤 AI 가 일을 했는지 본다."""
    p = os.path.join(project, "사실장부.jsonl")
    if not os.path.exists(p):
        return 0
    with open(p, encoding="utf-8", errors="replace") as f:
        return sum(1 for line in f if TOOL_ROW.search(line))


def _waiting_on_user(project):
    """기계가 기록한 막힘 중 사용자 결정이 있어야 풀리는 것이 있는가(지침 「일하는 법」 5 · 2026-11-30 사용자 체험)."""
    if os.path.exists(os.path.join(project, "pause.json")):  # 멈춤 표시(change_request.PAUSE)가 있으면 파일 쓰기가 막혀 이어 갈 수 없다 · 깨진 표시도 멈춤으로 보는 change_request.paused 와 같은 쪽
        return True
    import spec_pipeline
    try:
        return bool(spec_pipeline.open_conflict_reqs(project))
    except Exception as _err:  # 부딪힘 파일이 깨졌으면 오류기록에 남기고 막힘으로 보지 않는다(이어 가기 쪽)
        import error_log
        error_log.note_broken("mandate:waiting_on_user", _err, project)
        return False


def continue_reason(project, answer):
    m = active(project)
    if not m or m.get("left", 0) <= 0 or _asks(answer) or _waiting_on_user(project):
        return None
    # 되돌린 뒤 도구를 하나도 쓰지 않고 다시 끝내면 막힌 것으로 보고 더 되돌리지 않는다(체험에서 「기다리고 있습니다」 되돌림 16번 연속)
    rows = _tool_rows(project)
    if m.get("seen") == rows:
        return None
    work = _left_work(project)
    if not work:
        return None
    m["left"] -= 1
    m["seen"] = rows
    _write(project, m)
    return (f"남은 일이 있습니다: {' · '.join(work)}. 답을 끝내지 말고 이어서 하십시오"
            f"(사용자 말씀 없이 이어 갈 수 있는 횟수 {m['left']}번 남음). 지우기 · 바깥 전송 · 비밀값 · 돈 · 배포에 닿을 때만 질문으로 끝냅니다. "
            "남은 일을 하는 동안의 글은 한 줄로만 쓰고, 보고는 일이 끝난 마지막 답에서 한 번만 합니다.")  # 2026-12-02 사용자 체험: 되돌림마다 중간 보고가 쌓여 글이 길어짐


def main(argv):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("give", "end", "status"))
    p.add_argument("--record", default="")
    p.add_argument("--project", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    a = p.parse_args(argv)
    if a.command == "give":
        try:
            give(a.project, a.record)
        except ValueError as e:  # 말씀기록에 없는 말씀이면 맡김을 적지 않고 까닭을 알린 뒤 1 로 끝낸다
            sys.stdout.buffer.write(f"{e}\n".encode("utf-8"))
            return 1
        msg = f"맡김을 적었습니다. 남은 일이 있는 동안 묻지 않고 이어 갑니다(말씀 없이 {LIMIT}번까지)."
    elif a.command == "end":
        end(a.project, a.record or "AI 가 끝냄")
        msg = "맡김을 끝냈습니다."
    else:
        m = active(a.project)
        msg = f"맡김: {m['말씀']} · 남은 횟수 {m['left']}" if m else "맡김 없음"
    sys.stdout.buffer.write((msg + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
