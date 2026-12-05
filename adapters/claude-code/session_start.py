"""T1-B105 REQ-H10-02 · T1-B106 REQ-H10-13 · REQ-H10-18 — 새 세션(SessionStart)에서 기록의 다섯 가지를 AI 에게 넘긴다:
확정 의도 · 결정 · 진행 · 검증 · 위험. 기록이 하나도 없으면 「이어받을 기록 없음」만 낸다(지어내지 않게).
어떤 오류가 나도 죽지 않고 글로 알린다(죽으면 알림이 사라진다).
프레임워크 폴더 = 이 파일의 세 단계 위(hook.py 와 같은 규칙) · 프로젝트 폴더 = 그 위.
시험 = 같은 폴더 test_session_start.py.
2회차 D11(T2-B105 · T2-B106): 이어받을 기록이 있는데 결정기록.md 에 사용자 결정 줄이 없으면 「다 이어받았다고 하지 말고 기록을 기다리자고 권하라」를 넘기고,
이어받을 기록이 있으면 첫답대기.json 을 남긴다(없으면 지운다) — 첫 답 검사는 answer_hook.py. 시험 = test_round2_d11.py.
2회차 D13: 입력의 source 가 compact(압축 뒤)이면 표지를 만들지도 지우지도 않고(하-1), 사용자 결정이 없는 기록이면 표지에 「결정 없음」을 적는다(중-3). 시험 = test_round2_d13.py.
2회차 D13 체험 결함: 사용자 결정은 결정기록.md 말고 구상기록.md 의 [확정] 줄(〔말씀 N〕)과 승인 기록에도 있다 — 하나라도 있으면 「결정 없음」을 내지 않는다. 시험 = test_round2_d13d.py.
"""
import datetime
import json
import os
import re
import shutil
import sys

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.dirname(FRAMEWORK)
NAME = os.path.basename(FRAMEWORK)

SUMMARY = "구상요약.md"
DECISIONS = "결정기록.md"
CONFLICTS = "부딪힘.json"
VERSIONS = "versions.jsonl"
EMPTY = "이어받을 기록 없음 · 처음 시작하는 프로젝트이면 처음 구상 차례로 시작합니다(지어내지 마십시오)."
SHAPE = ("새 대화의 첫 답: 표 둘(첫 칸이 「큰 로드맵」인 표 · 첫 칸이 「지금 업무」인 표 · 단계마다 ✓ ▶ ☐)과 "
         "칸 일곱(**처음 목적** · **정한 것** · **진행** · **검증** · **위험** · **확인하신 명세** · **남은 일**)을 씁니다. "
         f"검사 = python {NAME}/core/idea_check.py resume <파일>")


def _note(err):
    """뜻밖의 오류를 실행 중 오류기록에 남긴다(REQ-H07-71): 부품이 고장 난 것과 「알릴 것 없음」 이 구별되게. 기록 도구를 못 부르면 표준 오류에 한 줄을 남긴다."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        import error_log
        error_log.note("session_start", err, PROJECT)
    except Exception as e:  # 기록 도구가 깨져도 세션은 열려야 한다 · 표준 오류에 남긴다
        print(f"session_start: 오류를 기록하지 못했습니다({type(e).__name__}) · 원래 오류 {type(err).__name__}: {err}", file=sys.stderr)


def p(name):
    return os.path.join(PROJECT, name)


def section_intent():
    """구상요약.md 의 「## 확정」 칸 아래 줄들(다음 ## 전까지). 파일이 없으면 None."""
    path = p(SUMMARY)
    if not os.path.exists(path):
        return None
    lines, inside = [], False
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            s = raw.strip()
            if s.startswith("## "):
                inside = s[3:].strip() == "확정"
            elif s.startswith("# "):
                inside = False
            elif inside and s:
                lines.append(s)
    return lines or ["없음"]


def section_decisions():
    """결정기록.md 의 마지막 다섯 줄(- 로 시작하는 줄). 파일이 없으면 None."""
    path = p(DECISIONS)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        items = [raw.strip() for raw in f if raw.strip().startswith("- ")]
    return items[-5:] or ["없음"]


def section_progress():
    """작업장부.csv 의 진행 상태별 수. 파일이 없으면 None."""
    sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
    from progress import LEDGER, read_table  # 세는 법은 progress.py 의 report 와 같다
    path = p(LEDGER)
    if not os.path.exists(path):
        return None
    _, _, rows = read_table(path)
    states = [r.get("진행 상태") for r in rows]
    return [f"작업 {len(rows)}개 중 끝 {states.count('끝')}개 (할 일 {states.count('할 일')} · 진행 중 {states.count('진행 중')})"]


def section_version():
    """versions.jsonl 의 마지막 저장(save) 판의 이름과 날짜. 기록이 없거나 저장이 없으면 「저장된 버전 없음」(T1-C9 A10)."""
    path = p(VERSIONS)
    saves = []
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    rec = json.loads(raw)
                except ValueError as _err:  # 깨진 줄은 건너뛴다(세션은 열려야 한다 · 깨짐 알림은 versions.py 가 맡는다)
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("session_start:section_version", _err)
                    continue
                if isinstance(rec, dict) and rec.get("event") == "save":
                    saves.append(rec)
    if not saves:
        return ["저장된 버전 없음"]
    last = saves[-1]
    return [f"{last.get('name', '')} · {str(last.get('at', ''))[:10]}"]


def section_approved():
    """승인.json 의 승인된 판: 대상 · 판 · 날짜(2회차 D20 REQ-H10-03). 승인이 없으면 「없음」 · 읽지 못하면 그 사실만(세션은 열려야 한다)."""
    path = p("승인.json")
    if not os.path.exists(path):
        return ["없음"]
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        lines = [f"{k} · 판 {v.get('판', '')} · {str(v.get('at', ''))[:10]}" for k, v in data.items() if isinstance(v, dict)]
    except (OSError, ValueError, AttributeError) as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("session_start:section_approved", _err)
        return ["승인.json 을 읽지 못했습니다(파일이 깨졌는지 확인)"]
    return lines or ["없음"]


def section_verify():
    """검증계획.csv 의 완료 수 / 전체. 파일이 없으면 None."""
    sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
    from progress import PLAN
    import trust  # T2-F01 REQ-H08-94: 완료 수는 trust 가 센다(확인 주체까지 간 요구)
    path = p(PLAN)
    if not os.path.exists(path):
        return None
    counted = trust.count(PROJECT)["요구"]
    return [f"요구: 완료 {counted['완료']} / {counted['전체']}"]


def section_risk():
    """풀리지 않은 부딪힘과 멈춤 표시. 부딪힘.json 과 멈춤 표시가 둘 다 없으면 None."""
    sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
    from change_request import paused
    path = p(CONFLICTS)
    held = paused()
    if not os.path.exists(path) and held is None:
        return None
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            found = json.load(f)["부딪힘"]
        lines += [f"부딪힘 {c['id']} · 요구 {c['요구']} — {c['내용']}" for c in found if c.get("풂") is None]
    if held is not None:
        lines.append(f"멈춤: {held.get('reason', '')} — {held.get('excerpt', '')}")
    return lines or ["없음"]


def section_map():
    """프로젝트의 코드 파일 지도(REQ-H07-66 · 마감 리뷰 1 로 파이썬 밖까지): 파일 상대 경로와 맨 위 이름. 코드 파일이 없으면 None. 만드는 일은 core/codemap.py 가 한다(task 진행 중도 같은 지도를 보인다)."""
    sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
    from codemap import build
    return build(PROJECT, FRAMEWORK)


NO_USER_DECISION = ("주의: 기록에 사용자가 말한 결정이 없습니다. 다 이어받았다고 하지 말고, 기록이 비어 있다는 사실만 알린 뒤 할 수 있는 일을 이어 갑니다"
                    "(기다리자고 권하지 않습니다 · 2026-11-29 관점 3-13).")
# 2회차 마감 리뷰 2 중-3: 말씀 기록에 말씀이 있으면 기록은 넘어와 있는 것이다(어제 구상을 시작해 아직 [탐색] 만 있는 평범한 다음 날) — 기다리라고 하지 않고 「아직 정한 것이 없다」로 알린다
NO_DECISION_YET = ("주의: 기록에 사용자가 정한 결정은 아직 없습니다(말씀은 기록돼 있고 아직 탐색 단계이거나 채택된 것이 없습니다). 기록이 안 넘어온 것이 아니니 기다리자고 하지 말고, "
                   "다 이어받았다고도 하지 말고, 사용자께 「아직 정한 것이 없다」고 쉬운 말로 알린 뒤 구상을 이어 갑니다.")
WAITING = "첫답대기.json"  # 이어받을 기록이 있는 새 대화의 첫 답 검사 표지(answer_hook.py 가 한 번 보고 지운다)


def has_spoken():
    """말씀 기록(말씀기록.jsonl)에 사용자 말씀이 한 줄이라도 있는가(읽지 못하면 없음으로 본다)."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from spoken_log import read
        return bool(read(PROJECT))
    except Exception as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        _note(_err)
        return False


def has_user_decision():
    """사용자 결정이 기록에 있는가: ① 결정기록.md 에 「누가: 사용자…」 칸이 든 줄 ② 구상기록.md 의 〔말씀 N〕 이 붙은 [확정] 줄
    ③ 승인.json · 승인기록.jsonl 이 있음(protect_guard.py 와 같이 파일이 있으면 승인한 것으로 봄) — 하나라도 있으면 참."""
    try:
        with open(p(DECISIONS), encoding="utf-8", errors="replace") as f:
            if any(raw.lstrip().startswith("- ") and re.search(r"누가:\s*사용자", raw) for raw in f):
                return True
    except OSError as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("session_start:has_user_decision", _err)
        pass
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from idea_check import RECORD_ITEM, SPOKEN_LINK  # [확정] 줄의 꼴은 구상 검사와 같은 정규식
        with open(p("구상기록.md"), encoding="utf-8", errors="replace") as f:
            for raw in f:
                m = RECORD_ITEM.match(raw)
                if m and m.group(1).strip() == "확정" and SPOKEN_LINK.search(m.group(2)):
                    return True
    except (OSError, ImportError) as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("session_start:has_user_decision", _err)
        pass
    return any(os.path.exists(p(name)) for name in ("승인.json", "승인기록.jsonl"))


def mark_first_answer(has_records, no_decision=False, spoken=False):
    """이어받을 기록이 있으면 첫답대기.json 을 쓰고 없으면 지운다. 사용자 결정이 없는 기록이면 표지에 그 사실(결정 없음)을 적고, 말씀 기록에 말씀이 있으면 「말씀 있음」도 적는다
    (답 끝 훅이 다 이어받았다는 첫 답을 되돌림 · D13 중-3 · 말씀이 없을 때만 기다리자는 권유도 강제 · 마감 리뷰 2 중-3). 못 써도 세션은 열려야 한다."""
    try:
        if has_records:
            mark = {"at": datetime.datetime.now().isoformat(timespec="seconds")}
            if no_decision:
                mark["결정 없음"] = True
                if spoken:
                    mark["말씀 있음"] = True
            with open(p(WAITING), "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(mark, ensure_ascii=False) + "\n")
        elif os.path.exists(p(WAITING)):
            os.remove(p(WAITING))
    except OSError as _err:  # 표지 · 기록 파일을 못 쓰거나 못 지워도 훅은 계속한다(다음 차례에 다시 본다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("session_start:mark_first_answer", _err)
        pass


def length_line():
    """쌓인 답 길이의 평균과 목표의 비교 한 줄(없으면 빈 글 · 못 읽어도 세션은 열린다)."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from answer_shape import length_line as line
        return line()
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        _note(_err)
        return ""


def context():
    parts = []
    for head, fn in (("확정 의도", section_intent), ("결정", section_decisions), ("진행", section_progress),
                     ("검증", section_verify), ("위험", section_risk)):
        try:
            lines = fn()
        except Exception as e:  # 리뷰 1 하-3: 한 칸의 기록이 깨져도 그 칸만 건너뛰고 나머지 이어받기 글은 낸다
            lines = [f"(이 칸의 기록을 읽지 못해 건너뜁니다: {type(e).__name__})"]
        if lines is not None:
            parts.append(head + ":\n" + "\n".join("  " + line for line in lines))
    code_map = section_map()
    map_part = "코드베이스 지도(이미 있는 함수 · 클래스 — 새로 만들기 전에 여기서 먼저 찾아 씁니다):\n" + "\n".join("  " + line for line in code_map) if code_map else ""
    length = length_line()  # 2회차 D16 REQ-H02-48: 평균 답 길이와 600자 목표의 비교를 사용자에게 보인다
    if not parts:
        return EMPTY + ("\n\n" + map_part if map_part else "") + ("\n\n" + length if length else "")
    parts.append("저장된 버전:\n" + "\n".join("  " + line for line in section_version()))
    parts.append("승인된 판:\n" + "\n".join("  " + line for line in section_approved()))
    if map_part:
        parts.append(map_part)
    if length:
        parts.append(length)
    if not has_user_decision():
        parts.append(NO_DECISION_YET if has_spoken() else NO_USER_DECISION)
    return "\n\n".join(parts) + "\n\n" + SHAPE


def cost_notice():
    """4회차 F3b T4-B012 REQ-H01-60: 막지 못하는 비용 명령과 승인이 덜 된 목록 항목을 사용자에게 보인다(core/cost_guard.py notice_text)."""
    try:
        from cost_guard import notice_text
        return notice_text(PROJECT)
    except Exception as _err:  # 이 알림이 망가져도 세션 시작은 막지 않는다
        _note(_err)
        return ""


def structure_notice():
    """5회차 G5 TR-B070 REQ-H07-101 · 102: 구조를 다듬을 곳을 주기적으로 찾아(때가 되면 점검을 돌려 기록) 찾은 것이 있으면 사용자께 알리라는 글(core/structure_check.py). 못 읽어도 세션은 열린다."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from structure_check import notice
        text = notice(PROJECT)
        return "\n\n" + text if text else ""
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        _note(_err)
        return ""


def gaps_notice():
    """T2-S05 REQ-H07-185: 단계를 막지 못하는 길을 쉬운 말로 알리는 글(core/stage_guard.py GAPS_NOTICE · 설치 때와 같은 글). 못 읽어도 세션은 열린다."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from stage_guard import GAPS_NOTICE
        return "\n\n" + "\n".join(GAPS_NOTICE)
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        _note(_err)
        return ""


def git_notice():
    """git 이 이 PC 에 없으면 알림(2회차 마감 2회째 중-4): 없으면 개발 준비 관문이 모든 승인을 받은 뒤에야 막히고 안내대로 할 수도 없다. 있으면 빈 글."""
    if shutil.which("git"):
        return ""
    return ("\n\ngit 알림: git 이 설치되어 있지 않습니다. 코드를 만들기 전에 저장·합치기 관문이 git 을 써서, 설치되기 전에는 구상·명세·작업 계획까지만 갈 수 있고 코드는 쓰지 못합니다. "
            "(AI 에게: 다른 일을 하기 전에 사용자께 쉬운 말로 알리고 설치를 도우십시오 — Windows 는 `winget install --id Git.Git -e`, 설치 뒤에는 Claude Code 를 닫았다 다시 열어야 합니다.)")


START_INFO = {}  # 표준 입력은 한 번만 읽을 수 있어 source 와 함께 session_id 도 담아 둔다


def start_source():
    """훅 입력(표준 입력 JSON)의 source(startup · resume · clear · compact) · 읽지 못하면 빈 글. session_id 는 START_INFO 에 담아 둔다."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return ""
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        if not isinstance(data, dict):
            return ""
        START_INFO["session"] = str(data.get("session_id") or "")
        return str(data.get("source") or "")
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("session_start:start_source", _err)
        return ""


RESUME_GAP_MINUTES = 30  # 같은 대화의 이어짐(claude -p --continue)으로 보는 간격


def same_conversation_again(source, session):
    """고치기 2회째 중-10: 첫 답 검사가 이미 끝난 같은 세션(같은 session_id)이 곧바로 다시 열린 이어짐인가. 이어서 열기(resume)일 때만 · 검사 기록(첫답검사기록.json · 답 끝 훅이 적음)이
    있고 session_id 가 같고 RESUME_GAP_MINUTES 안일 때만 참이다 — 기록이 없거나 오래 지났거나 다른 세션이면 진짜 이어받기라 첫 답 검사가 필요하다.
    shortcut: 간격 30분은 짐작이다(한 대화가 30분 넘게 쉬었다 이어지면 첫 답 검사가 한 번 더 걸린다 · limits.md), 고칠 때 = 쉬었다 이어진 대화에서 첫 답 검사가 쓸데없이 걸리는 일이 실제로 나올 때."""
    if source != "resume" or not session:
        return False
    try:
        with open(p("첫답검사기록.json"), encoding="utf-8") as f:
            mark = json.load(f)
        gap = datetime.datetime.now() - datetime.datetime.fromisoformat(str(mark["at"]))
        return mark.get("session") == session and datetime.timedelta(0) <= gap <= datetime.timedelta(minutes=RESUME_GAP_MINUTES)
    except (OSError, ValueError, KeyError, TypeError) as _err:  # 기록을 못 읽으면 없는 것으로 본다 · 훅은 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("session_start:same_conversation_again", _err)
        return False


def skipped_line():
    """리뷰 1 상-4: 건너뛴 단계가 있으면 한 줄(없으면 빈 글 · 못 읽어도 세션은 열린다)."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from stage_guard import skipped_notice
        line = skipped_notice(PROJECT)
        return "\n\n" + line if line else ""
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        _note(_err)
        return ""


CONTEXT_LIMIT = 9500  # Claude Code 가 훅의 추가 문맥을 10,000자까지만 받는다(공식 문서) · 알림 글을 앞에 둔 뒤 넘치면 뒤를 자른다


def skill_part(source, session):
    """: 압축 뒤에는 불러 둔 스킬 기록을 비우고 다시 부르라고 알리고, 새 대화에는 이 단계의 스킬을 알린다(말씀 훅이 안 도는 `claude -p` 에서도 닿게). 못 읽어도 세션은 열린다."""
    try:
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        from skill_gate import notice, reset
        if source == "compact":
            reset(PROJECT)
        said = notice(PROJECT, session)
        if not said:
            return ""
        return ("대화가 압축되어 앞서 부른 스킬의 내용이 흐려졌을 수 있습니다. " if source == "compact" else "") + said + "\n\n"
    except Exception as _err:  # 검사 하나가 깨져도 훅 전체가 멈추면 사용자의 일이 막힌다 · 이 검사만 건너뜀
        _note(_err)
        return ""


def main():
    if os.environ.get("FRAMEWORK_JUDGE_RUN"):  # 리뷰 1 중-3: 판정자 세션에는 이어받기 글도 첫 답 검사 표지도 만들지 않는다
        return
    try:  # G12c REQ-H07-96: 세션을 열 때의 규칙 파일 지문을 기준으로 남긴다(처음 한 번 · 이후 파일 도구 밖에서 바뀐 규칙 파일을 저장 · 단계 옮김 때 대조하는 기준)
        sys.path.insert(0, os.path.join(FRAMEWORK, "core"))
        import rule_change
        rule_change.keep_baseline(PROJECT)
    except Exception as _err:  # 기준을 못 남겨도 세션은 열려야 한다
        _note(_err)
        pass
    try:
        source = start_source()
        text = context() + skipped_line()
        if source != "compact" and not same_conversation_again(source, START_INFO.get("session", "")):  # 압축 뒤는 새 대화가 아니라 같은 대화의 이어짐이라 첫 답 검사 표지를 만들지 않는다(D13 하-1)
            mark_first_answer(not text.startswith(EMPTY), not has_user_decision(), has_spoken())
        text += git_notice() + gaps_notice() + cost_notice() + structure_notice()
        text = skill_part(source, START_INFO.get("session", "")) + text  # G1: 스킬 알림은 맨 앞에 둔다(길이 상한에 잘리지 않게)
        if len(text) > CONTEXT_LIMIT:
            text = text[:CONTEXT_LIMIT] + "\n…(길어서 여기까지만 넘깁니다)"
    except Exception as e:  # 기록을 읽다 깨져도 세션은 열려야 한다
        text = f"이어받기 기록을 읽다가 오류가 났습니다: {e}"
    sys.stdout.reconfigure(encoding="utf-8")  # 글을 \u 꼴로 바꾸지 않고 그대로 낸다(시험 · 사람이 출력을 그대로 읽을 수 있게)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
