"""3회차 E4 T3-B092 · B095 REQ-H08-37 · 40 · 47 ~ 54 · 59 · 60 · 87 — 시험 두 갈래의 기록과 AI 사용성 테스트.

시험은 둘이다: 「주어진 개발 사항이 되는가」(verify · test-run → 검증계획.csv) 와 「실제로 써 보면 어떤가」(AI 가 먼저 한 usability-run → 사용성시험기록.jsonl, 그다음 사람이 써 본 user-trial → 사용자써봄.jsonl).
세 기록은 서로를 대신하지 않는다: 개발 사항 시험을 통과해도 사용성 기록이 없으면 그 작업 단위는 비어 있고, AI 의 사용성 기록이 있어도 사람이 써 본 기록이 없으면 비어 있다.
usability-run 이 받는 JSON 파일(--file) = {"장면", "본 것": "화면 글만", "화면 글": <화면 글 파일>, "끝까지 했는지": true|false, "걸린 시간(초)": 수(선택 · F22 REQ-H08-53: 기록 시각으로 잴 수 있으면 코드가 잰 값을 쓰고 이 값은 어긋남만 비교함),
  "단계": [{"단계": 이름, "답": {네 질문: 예|아니오|확실하지 않음}, "누른 횟수": 수(기본 1), "막힘": 수, "되돌아감": 수}]}.
멈칫한 곳 · 누른 횟수 · 막는 장치에 걸린 횟수 · 되돌아간 횟수는 단계 기록에서 코드가 센다(AI 가 합계를 적지 않는다).
F22 REQ-H08-53: 걸린 시간도 AI 가 적지 않는다 — 시험 세션의 호출 기록(프로그램이 남김)의 처음 · 끝 시각 차이, 없으면 usability-start 가 남긴 시작 시각에서 usability-run 시각까지를 코드가 계산한다. 둘 다 없을 때만 AI 가 적은 값을 「AI 가 적음」 으로 받는다.
  G12d REQ-H08-51: 선택 칸 "시험 세션"(테스트한 AI 의 세션 번호)이 있으면 그 세션의 호출 기록(프로그램이 남김)에서 코드 · 명세 파일을 연 흔적을 찾아 있으면 받지 않고, 코드를 만든 쪽 세션이면 받지 않는다. 번호가 없거나 기록을 못 찾으면 받되 「호출 흔적: 찾지 못함」 으로 남긴다.
한계: 호출 기록을 대조하지 못한 경우(번호 없음 · 기록 못 찾음)에는 사용성 테스트를 한 AI 가 정말 코드와 명세를 보지 않았는지 알 수 없다 — 「본 것」 표시와 화면 글 파일이 코드 · 명세 파일이 아닌지만 본다.
"""
import glob
import json
import os
import re
from datetime import datetime

import rework
import spoken_log

FILE = "사용성시험기록.jsonl"
QUESTIONS = ("무엇을 해야 할지", "누를 곳", "하려는 일과 맞는지", "제대로 됐는지")
ANSWERS = ("예", "아니오", "확실하지 않음")
SCREEN_ONLY = "화면 글만"
CODE_EXTS = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".cs", ".rb", ".php", ".sh", ".ps1")
SPEC_FILES = ("사람용명세.md", "기계용명세.json", "설계계획.md", "작업배정.csv", "작업장부.csv", "검증계획.csv", "체크리스트.csv", "구상기록.md", "구상요약.md")
HUMAN_FINAL = "사용성의 최종 판정은 사람입니다 — 이 AI 사용성 테스트는 사람이 써 보시는 일을 대신하지 않습니다."
ANNOY_NOTE = "귀찮음 같은 느낌은 AI 의 사용성 테스트로 직접 잴 수 없습니다. 아래는 세션 길이 · 대화 시간 · 한 주제의 대화 길이 · 작업 진행 속도로 근사한 값이며 근사일 뿐입니다."


def read(project):
    return rework.read(project, FILE)


def append(project, row):
    with open(os.path.join(project, FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**row, "at": rework.stamp()}, ensure_ascii=False) + "\n")


def units_done(project):
    """AI 사용성 테스트 기록이 있는 작업 단위 이름 집합."""
    return {r.get("작업 단위") for r in read(project)}


def last_at(project, unit):
    return max((r.get("at") or "" for r in read(project) if r.get("작업 단위") == unit), default="")


START_FILE = "사용성시작.jsonl"
SEC_FROM_START, SEC_FROM_SESSION, SEC_WRITTEN = "시작 기록", "세션 기록", "AI 가 적음"


def start(project, unit):
    """usability-start: 이 작업 단위의 AI 사용성 테스트를 시작한 시각을 프로그램이 남긴다(걸린 시간을 이 시각에서 잼 · F22 REQ-H08-53)."""
    with open(os.path.join(project, START_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"작업 단위": unit, "at": rework.stamp()}, ensure_ascii=False) + "\n")


def _session_span(sid):
    """시험 세션의 호출 기록(프로그램이 남김)에서 처음 · 끝 시각 차이(초) · 시각이 둘 미만이면 None. 찾는 곳은 code_review.session_calls 와 같다."""
    root = os.environ.get("FRAMEWORK_CLAUDE_PROJECTS") or os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
    found = next(iter(glob.glob(os.path.join(root, "*", f"{sid}.jsonl"))), None) if sid else None
    if not found:
        return None
    times = []
    try:
        with open(found, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    stamp = json.loads(line).get("timestamp")
                    t = datetime.fromisoformat(str(stamp).replace("Z", "+00:00")) if stamp else None
                except (ValueError, AttributeError) as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("usability:_session_span", _err)
                    continue  # 깨진 줄이나 시각이 없는 줄 하나는 건너뛴다 · 걸린 시간 계산에서 그 줄만 빠진다
                if t:
                    times.append(t)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("usability:_session_span", _err)
        return None  # 기록을 못 읽으면 걸린 시간을 알 수 없다(None) · 사용성 알림에서 시간 항목만 빠진다
    return round((max(times) - min(times)).total_seconds(), 1) if len(times) >= 2 else None


def measured_seconds(project, unit, sid):
    """→ (초, 출처) 또는 None. 호출 기록이 있으면 그 시각, 없으면 이 단위의 마지막 AI 사용성 기록 뒤에 남긴 가장 늦은 시작 시각에서 지금까지."""
    span = _session_span(sid)
    if span is not None:
        return span, SEC_FROM_SESSION
    mark = rework._dt(last_at(project, unit))
    starts = [t for t in (rework._dt(r.get("at")) for r in rework.read(project, START_FILE) if r.get("작업 단위") == unit) if t and (not mark or t > mark)]
    if starts:
        return round((datetime.now() - max(starts)).total_seconds(), 1), SEC_FROM_START
    return None


def _scene_words(project):
    try:
        with open(os.path.join(project, "구상요약.md"), encoding="utf-8") as f:
            m = re.search(r"^##\s*사용 장면\s*\n(.*?)(?=^##\s|\Z)", f.read(), re.S | re.M)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("usability:_scene_words", _err, project)
        return None  # 구상요약.md 를 못 읽으면 사용 장면 낱말이 없다(None) · 장면 대조만 건너뛴다
    return set(re.findall(r"[가-힣]{2,}", m.group(1))) if m else None


# shortcut: 사용성 테스트를 한 AI 가 코드 · 명세를 안 봤다는 것은 「본 것」 표시와 화면 글 파일 이름·꼴로만 봄 · 걸린 시간과 단계 값은 AI 가 적은 대로 받고 합계만 코드가 셈, 고칠 때 = 거짓 표시가 실제로 나올 때(4회차 이후)
def build(project, unit, data):
    """→ (기록 또는 None, 거절 까닭 목록, 알림 목록). 센 값은 단계 기록에서 코드가 만든다."""
    if not isinstance(data, dict):
        return None, ["사용성 테스트 파일은 JSON 사전이어야 합니다"], []
    problems, notes = [], []
    scene = str(data.get("장면") or "").strip()
    if not scene:
        problems.append("장면이 비어 있습니다(사용자가 실제로 할 일을 구상 때 들은 말 그대로 적습니다)")
    if data.get("본 것") != SCREEN_ONLY:
        problems.append(f"「본 것」이 「{SCREEN_ONLY}」 이 아닙니다 — 코드와 명세를 본 AI 는 사용성 테스트를 하지 못합니다(화면 글만 받은 새 AI 가 해야 합니다)")
    screen = str(data.get("화면 글") or "").strip()
    name = os.path.basename(screen)
    if not screen:
        problems.append("「화면 글」 파일(AI 가 본 화면 글)이 없습니다")
    elif name in SPEC_FILES or name.lower().endswith(CODE_EXTS):
        problems.append(f"「화면 글」 파일 {name} 은 코드나 명세 파일입니다 — 화면에 보이는 글만 담은 파일이어야 합니다")
    elif not os.path.isfile(screen if os.path.isabs(screen) else os.path.join(project, screen)):
        problems.append(f"「화면 글」 파일 {screen} 을 찾지 못했습니다")
    trace, sid = {"찾음": False}, str(data.get("시험 세션") or "").strip()  # G12d REQ-H08-51: 「화면 글만」 이라는 자기 표시만 믿지 않고 시험 세션의 호출 기록(프로그램이 남김)을 대조한다
    if sid:
        import code_review
        if sid == code_review.last_maker(project) or sid in code_review.session_marks(project):
            problems.append("「시험 세션」 이 코드를 만든 쪽 세션(세션표지)과 같습니다 — 코드를 본 세션은 사용성 테스트를 하지 못합니다(화면 글만 받은 새 세션이 해야 합니다)")
        else:
            got = code_review.session_calls(sid)
            if got is not None:
                trace = {"찾음": True, "도구 호출": got[0]}
                opened = sorted({t for t in re.findall(r"[\w가-힣.\-]+", got[1]) if t.lower().endswith(CODE_EXTS) or t in SPEC_FILES})
                if opened:
                    problems.append(f"그 시험 세션의 호출 기록(프로그램이 남긴 것)에 코드나 명세 파일을 연 흔적이 있습니다: {' · '.join(opened[:6])} — 「화면 글만」 이라고 적었어도 받지 않습니다(화면 글만 받은 새 세션이 다시 해야 합니다)")
    steps = data.get("단계")
    if not isinstance(steps, list) or not steps:
        problems.append("조작 단계(「단계」)가 없습니다")
        steps = []
    stalls, clicks, blocked, back = [], 0, 0, 0
    for i, s in enumerate(steps, 1):
        answers = (s or {}).get("답") if isinstance(s, dict) else None
        label = f"{i}번째 단계" + (f"({s.get('단계')})" if isinstance(s, dict) and s.get("단계") else "")
        asked = QUESTIONS + tuple(extra_questions(project, unit, str(s.get("단계") or "")) if isinstance(s, dict) else ())  # 4회차 F4b T4-B096 REQ-H08-56: 놓친 막힘으로 고친 그 단계의 질문까지 묻는다
        lacking = [q for q in asked if not isinstance(answers, dict) or answers.get(q) not in ANSWERS]
        if lacking:
            problems.append(f"{label}에 네 질문의 답이 모자랍니다: {' · '.join(lacking)}(예 · 아니오 · 확실하지 않음 가운데 하나)")
            continue
        if any(answers[q] != "예" for q in asked):  # 모르거나 확실하지 않으면 멈칫한 곳
            stalls.append(str(s.get("단계") or f"{i}번째 단계"))
        for key in ("누른 횟수", "막힘", "되돌아감"):
            v = s.get(key, 1 if key == "누른 횟수" else 0)
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                problems.append(f"{label}의 「{key}」 는 0 이상의 정수여야 합니다")
        clicks += s.get("누른 횟수", 1) if isinstance(s.get("누른 횟수", 1), int) else 0
        blocked += s.get("막힘", 0) if isinstance(s.get("막힘"), int) else 0
        back += s.get("되돌아감", 0) if isinstance(s.get("되돌아감"), int) else 0
    written = data.get("걸린 시간(초)")
    written_ok = not isinstance(written, bool) and isinstance(written, (int, float)) and written >= 0
    measured = measured_seconds(project, unit, sid)  # F22 REQ-H08-53: 걸린 시간은 기록 시각에서 코드가 잰다
    if measured:
        secs, source = measured
    elif written_ok:
        secs, source = written, SEC_WRITTEN
    else:
        secs, source = None, ""
        problems.append(f"걸린 시간을 잴 기록이 없고 「걸린 시간(초)」 도 없거나 숫자가 아닙니다 — 시험을 시작할 때 `progress.py usability-start {unit}` 로 시작 시각을 남긴 뒤 이 명령을 부르면 코드가 잽니다(또는 「시험 세션」 칸에 세션 번호를 적습니다)")
    if not isinstance(data.get("끝까지 했는지"), bool):
        problems.append("「끝까지 했는지」 가 없습니다(true 또는 false)")
    if problems:
        return None, problems, []
    if not trace["찾음"]:
        notes.append("시험 세션의 호출 기록을 찾지 못했거나 시험 세션 번호가 없어 「화면 글만 봤다」 는 말을 실제 호출과 대조하지 못했습니다(기록에는 「호출 흔적: 찾지 못함」 으로 남깁니다 · 시험 세션 칸에 그 AI 의 세션 번호를 적으면 대조합니다)")
    if source == SEC_WRITTEN:
        notes.append("걸린 시간을 잴 기록(usability-start 의 시작 시각 · 시험 세션의 호출 기록)이 없어 AI 가 적은 값을 받았습니다(기록에는 「AI 가 적음」 으로 남깁니다)")
    elif written_ok and abs(written - secs) > max(30, 0.3 * secs):
        notes.append(f"AI 가 적은 걸린 시간 {written}초는 기록에서 잰 {secs}초와 많이 달라 잰 값을 씁니다")
    words = _scene_words(project)
    if words is None:
        notes.append("구상요약.md 에 「사용 장면」 글이 없어 장면이 구상 때 들은 말 그대로인지 대조하지 못했습니다(사람이 봅니다)")
    elif not words & set(re.findall(r"[가-힣]{2,}", scene)):
        notes.append("장면의 낱말이 구상 때 들은 사용 장면과 겹치지 않습니다 — 일상 용어 그대로인지 확인하십시오")
    record = {"작업 단위": unit, "장면": scene, "본 것": SCREEN_ONLY, "화면 글": screen, "끝까지 했는지": data["끝까지 했는지"], "누른 횟수": clicks,
              "걸린 시간(초)": secs, "걸린 시간 출처": source, "멈칫한 곳": stalls, "막는 장치에 걸린 횟수": blocked, "되돌아간 횟수": back, "판정자": "AI", "시험 세션": sid, "호출 흔적": trace,
              "단계 이름": [str(s.get("단계") or f"{i}번째 단계") for i, s in enumerate(steps, 1)]}  # 4회차 F4b T4-B096: 사용자가 써 본 결과와 단계마다 견주려고 단계 이름을 남긴다
    if written_ok and source != SEC_WRITTEN:
        record["AI 가 적은 값"] = written
    return record, [], notes


def result_lines(record):
    """usability-run 이 사람 말로 보이는 글."""
    r = record
    out = [f"AI 사용성 테스트 결과 — 「{r['작업 단위']}」(장면: {r['장면']})",
           f"  끝까지 했는지 {'예' if r['끝까지 했는지'] else '아니오'} · 누른 횟수 {r['누른 횟수']} · 걸린 시간 {r['걸린 시간(초)']}초 · 멈칫한 곳 {len(r['멈칫한 곳'])}"
           + (f"({' · '.join(r['멈칫한 곳'])})" if r["멈칫한 곳"] else "") + f" · 막는 장치에 걸린 횟수 {r['막는 장치에 걸린 횟수']} · 되돌아간 횟수 {r['되돌아간 횟수']}"]
    if r["막는 장치에 걸린 횟수"]:
        out.append(f"  막는 장치(보안 장치 포함)가 쓰는 일을 {r['막는 장치에 걸린 횟수']}번 방해했습니다 — 그 사실을 사용자께 보이고 줄일 길을 먼저 찾습니다.")
    out += [HUMAN_FINAL, ANNOY_NOTE]
    return out


# shortcut: 귀찮음의 근사는 말씀기록 시각만 씀(30분 넘게 쉰 틈은 30분으로 침 · 한 주제 = 마지막 사용성 테스트 뒤) · 근사가 느낌을 잘 따라가는지는 못 잼, 고칠 때 = 사용자가 근사가 어긋난다고 할 때
def approx_lines(project, tasks):
    """귀찮음의 근사(세션 길이 · 대화 시간 · 한 주제의 대화 길이 · 작업 진행 속도) 글 목록 · 말씀기록이 없으면 못 잼."""
    spoken = spoken_log.read(project)
    times = [t for t in (rework._dt(r.get("at")) for r in spoken) if t]
    if len(times) < 2:
        return ["귀찮음의 근사: 말씀기록에 두 번 이상의 말씀이 없어 재지 못했습니다(근사임)"]
    span = (times[-1] - times[0]).total_seconds() / 60
    active = sum(min((b - a).total_seconds(), 1800) for a, b in zip(times, times[1:])) / 60  # 30분 넘게 쉰 틈은 대화 시간에서 뺀다
    since = max((r.get("at") or "" for r in read(project)), default="")
    topic = sum(1 for r in spoken if (r.get("at") or "") > since) if since else len(spoken)  # 한 주제 = 마지막 사용성 테스트 뒤에 쌓인 말씀
    done = sum(1 for t in tasks if (t.get("진행 상태") or "").strip() == "끝")
    speed = f"{done / (span / 60):.1f}개/시간" if span > 0 else "재지 못함"
    return [ANNOY_NOTE, f"  세션 길이 약 {span:.0f}분 · 대화 시간 약 {active:.0f}분 · 한 주제(마지막 사용성 테스트 뒤)의 대화 길이 말씀 {topic}번 · 작업 진행 속도 {speed}"]


# ---- 4회차 F4b T4-B096 REQ-H08-55 ~ 58: AI 의 짐작과 사용자가 써 본 결과를 견준다 -----------------------------------------------------------------
COMPARE_FILE = "사용성대조.jsonl"
QUESTION_FILE = "사용성질문.jsonl"
LOW_RATIO = 0.7  # 정하지 않은 기준(REQ-H08-57)을 임시로 7할로 둔다 · project.json 의 「사용성_참고기준」(0 ~ 1)으로 바꾼다
REFERENCE_ONLY = "AI 판정은 참고로만"


def extra_questions(project, unit, step):
    """놓친 막힘으로 고쳐 더한 그 단계의 질문 글 목록(사용성질문.jsonl)."""
    return [str(r.get("질문")) for r in rework.read(project, QUESTION_FILE) if r.get("작업 단위") == unit and r.get("단계") == step and r.get("질문")]


def add_question(project, unit, step, question):
    with open(os.path.join(project, QUESTION_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"작업 단위": unit, "단계": step, "질문": question, "at": rework.stamp()}, ensure_ascii=False) + "\n")


def low_ratio(project):
    try:
        with open(os.path.join(project, "project.json"), encoding="utf-8-sig") as f:
            value = json.load(f).get("사용성_참고기준")
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1:
            return float(value)
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("usability:low_ratio", _err, project)
        pass  # project.json 을 못 읽으면 기본 기준(LOW_RATIO)을 쓴다
    return LOW_RATIO


def compare(project, unit, stuck, words):
    """→ (기록 또는 None, 거절 까닭). 그 단위의 가장 최근 AI 사용성 기록의 멈칫한 곳과 사용자가 막혔다고 한 단계(stuck)를 단계마다 견주어 맞은 수를 센다.
    words = 사용자가 써 본 말씀(이미 남아 있는 기록 · 새로 묻지 않는다)."""
    mine = [r for r in read(project) if r.get("작업 단위") == unit]
    if not mine:
        return None, f"「{unit}」 의 AI 사용성 테스트 기록이 없습니다 — usability-run 으로 먼저 남깁니다"
    ai = mine[-1]
    predicted, actual = set(ai.get("멈칫한 곳") or []), {str(x).strip() for x in stuck if str(x).strip()}
    steps = list(ai.get("단계 이름") or sorted(predicted))
    steps += [x for x in sorted(actual) if x not in steps]  # AI 가 단계로 세지 않은 곳에서 막혔다고 하신 것도 틀린 짐작으로 센다
    match = sum(1 for s in steps if (s in predicted) == (s in actual))
    record = {"작업 단위": unit, "맞음": match, "전체": len(steps), "비율": round(match / len(steps), 3) if steps else 0.0,
              "놓친 막힘": [s for s in steps if s in actual and s not in predicted], "잘못 짚음": [s for s in steps if s in predicted and s not in actual],
              "사용자 말씀": words, "말씀에 없는 단계": [s for s in sorted(actual) if s not in words],  # 회차 끝 리뷰 2 중-6: --stuck 은 AI 가 적으므로 사용자 말씀 글에 이름이 없는 단계는 따로 보인다
              "말씀에 나온 막힘 아닌 단계": [s for s in steps if s not in actual and s in words]}  # F22 REQ-H08-55: 반대쪽도 기록과 대조한다 — 말씀에 이름이 나왔는데 막힘으로 세지 않은 단계(막힘이 아니라 잘 됐다는 말씀일 수도 있어 알리기만 한다)
    before = [r for r in rework.read(project, COMPARE_FILE) if r.get("작업 단위") == unit and r.get("사용자 말씀") == words]
    if before:  # 같은 써 본 말씀에 대한 대조를 다시 부르면 바꿔 쓴다 — 앞 값을 남기고, 맞은 비율은 마지막 대조 하나로만 센다(되풀이로 비율을 올릴 수 없게)
        record["바꿈"] = True
        record["앞 값"] = {k: before[-1].get(k) for k in ("맞음", "전체", "비율")}
    with open(os.path.join(project, COMPARE_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**record, "at": rework.stamp()}, ensure_ascii=False) + "\n")
    return record, ""


def total_line(project):
    """맞은 비율 한 줄(대조 기록이 없으면 빈 글). 낮으면 「AI 판정은 참고로만」을 붙인다."""
    latest = {}
    for r in rework.read(project, COMPARE_FILE):
        latest[(r.get("작업 단위"), r.get("사용자 말씀"))] = r  # 같은 써 본 말씀의 대조는 마지막 하나만
    rows = list(latest.values())
    if not rows:
        return ""
    ok, all_ = sum(int(r.get("맞음") or 0) for r in rows), sum(int(r.get("전체") or 0) for r in rows)
    ratio = ok / all_ if all_ else 0.0
    line = f"AI 사용성 짐작이 맞은 비율: {ratio * 100:.0f}%(대조 {len(rows)}건 · {all_}단계 가운데 {ok}단계 맞음)"
    if ratio < low_ratio(project):
        line += f" — 맞은 비율이 낮아 {REFERENCE_ONLY} 보십시오(사용성의 최종 판정은 사람입니다)"
    return line


def compare_lines(record, project):
    out = [f"AI 사용성 짐작과 사용자가 써 본 결과를 견주었습니다 — 「{record['작업 단위']}」: {record['전체']}단계 가운데 {record['맞음']}/{record['전체']} 맞음"]
    if record["놓친 막힘"]:
        out.append("놓친 막힘: " + " · ".join(record["놓친 막힘"]) + " — 사용자는 막혔는데 AI 는 막히지 않을 것이라 봤습니다. 그 단계에서 묻는 질문을 고칩니다: "
                   f"usability-question {record['작업 단위']} --step <단계> --question <새 질문> (다음 AI 사용성 테스트부터 그 질문의 답도 받습니다)")
    if record["잘못 짚음"]:
        out.append("잘못 짚음: " + " · ".join(record["잘못 짚음"]) + " — AI 는 막힐 것이라 봤지만 사용자는 막히지 않았습니다.")
    if record.get("말씀에 없는 단계"):
        out.append("말씀에 없는 단계: " + " · ".join(record["말씀에 없는 단계"]) + " — 사용자 말씀 글에는 이 단계 이름이 없습니다(AI 가 적은 막힘일 수 있어 맞은 비율을 믿기 전에 사용자 말씀을 다시 읽습니다).")
    if record.get("말씀에 나온 막힘 아닌 단계"):
        out.append("말씀에 이름이 나온 단계: " + " · ".join(record["말씀에 나온 막힘 아닌 단계"]) + " — 막힘으로 세지 않았습니다. 막히셨다는 말씀이면 --stuck <단계> 로 다시 대조합니다(잘 됐다는 말씀이면 그대로 둡니다).")
    if record.get("바꿈"):
        out.append(f"같은 써 본 말씀에 대한 대조를 바꿔 썼습니다(앞 값: {record['앞 값'].get('맞음')}/{record['앞 값'].get('전체')} 맞음) — 맞은 비율은 마지막 대조 하나로만 셉니다.")
    out.append(total_line(project))
    out.append("이 대조 때문에 사용자께 더 부탁드리지 않습니다 — 이미 해 주신 말씀으로만 견주었습니다.")
    return out
