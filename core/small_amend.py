"""작은 고침(G6c · 도구에 묶이지 않는다): 승인된 문서(사람용명세.md · 기계용명세.json · 설계계획.md)의 작은 어긋남을 사용자 말씀 하나로 코드가 고친다.

문제: 승인된 문서는 잠겨 있어(protect_guard.BASELINE_FILES) 작은 어긋남 하나에도 명세 둘과 대조를 처음부터 다시 하고 같은 승인을 여러 번 받았다. 잠금을 그냥 풀면 AI 가 승인된 문서를 몰래 고친다.
그래서 AI 는 파일을 고치지 않는다. 사용자께 전과 후를 쉬운 말로 보이고 한 번 여쭌 뒤 `spec_pipeline.py amend --file --old --new --record` 를 부르면 이 모듈이 확인하고 고친다.
확인(차례대로 · 하나라도 걸리면 파일을 건드리지 않는다): ① 그 파일이 승인돼 있고 승인 뒤 그대로다 ② --old 가 파일에 정확히 한 번 있다 ③ 작은 고침이다(세 줄 이하 · 줄 수가 같다 · 제목 줄 · 말씀 표시 · 표 줄이 아니다 · 바뀐 글이 크지 않다)
④ 기계용명세.json 은 JSON 이 깨지지 않고 요구 번호가 그대로이며 승인 안 된 목표치가 새로 생기지 않는다 ⑤ --record 가 말씀기록의 가장 나중 말씀과 통째로 같다(core/spoken_log.py fresh_last)
⑥ 새 글에 더해진 수치가 그 말씀이나 그 말씀 바로 앞 AI 답(사용자께 보인 안내)에 있다 ⑦ 한 번의 말씀으로 고치는 줄 수 합계가 상한 안이다 ⑧ 그 말씀이 이 고침을 허락한 말씀인지 작은 AI 가 가른다(core/word_match.py · 못 가르면 ⑤ 로 물러나 알림).
고치면: 승인.json 의 판을 그 판으로 바꾸고(승인 유지) · 개발준비.json 이 그 판을 가리켰으면 따라 옮기고 · 승인기록.jsonl 과 작은고침기록.jsonl 에 전 · 후 · 말씀을 남기고 · 사람용명세면 원문단위.json 의 바뀐 줄 글을 갈아 끼우고 ·
다른 AI 대조 기록(대조기록.json · 2차대조기록.json)에 「다시 대조할 줄」 을 남기고(core/spec_review.py note_changed · cross-check --changed 가 그 줄만 다시 대조) · 다시 옮길 요구만 알린다.
작은 고침이 아닌 것(내용이 크게 바뀜 · 기능 추가와 삭제 · 줄 더하기와 빼기)은 받지 않고 평소의 변경 요청과 재승인으로 안내한다(낱말과 줄 수로만 가름 · 한계 = limits.md 「1차 완성 G6c」).
시험 = adapters/claude-code/test_final_g6c.py.
"""
import hashlib
import json
import os
import re
import shutil
from datetime import datetime

import spoken_log

LOG_NAME = "작은고침기록.jsonl"
APPROVAL_LOG = "승인기록.jsonl"
FILES = {"사람용명세.md": ("기계용명세", "사람용명세판"), "기계용명세.json": ("기계용명세", "판"), "설계계획.md": ("설계계획", "판")}  # 파일 → (승인.json 항목, 그 항목에서 이 파일의 판을 담는 칸)
READY_KEYS = {"기계용명세.json": "기계용명세 판", "설계계획.md": "설계계획 판"}  # 개발준비.json 이 담는 판
MAX_LINES = 3  # 한 번에 고치는 줄 수 상한
MAX_LINES_PER_WORD = 6  # 한 번의 말씀으로 고치는 줄 수 합계 상한(큰 변경을 말씀 하나로 쪼개 넣는 길을 막음)
SHORT_MAX_LINES_PER_WORD = 2  # G6f2(리뷰 3 새-중-4): 짧은 줄 예외로 지나간 고침이 한 번의 말씀으로 고칠 수 있는 줄 수 합계(뜻이 뒤집히는 한 줄씩을 말씀 하나로 여럿 고치는 길을 좁힘)
SAME_KIND_MAX_LINES = 30  # G6j(전체 과정 4 중-3): 같은 전 · 후 글(바뀐 낱말이 같은 고침)을 여러 곳에 바꾸는 일이 한 번의 말씀으로 고칠 수 있는 줄 수 합계(첫 한 곳만 위 합계에 들고 나머지는 이 합계에 든다)
KIND_MAX_CHARS = 30  # 같은 종류로 세는 바뀐 글의 길이 상한(긴 글을 통째로 바꾸는 고침은 종류로 세지 않고 줄 수로 센다)
MAX_CHANGED_CHARS = 200
MAX_CHANGED_RATIO = 0.5
NO_JUDGE_CHARS = 2  # G6g(리뷰 4 새-중-4 · 5): 작은 AI 판정이 맞음이 아닐 때 받는 바뀐 글자 수 상한(오타 수준)
SHORT_CHANGED_CHARS = 40  # G6e1(전체 과정 2 중-5 · 메인이 정한 값): 바뀐 글자가 이 수 이하이면 글자 비율은 보지 않는다(짧은 줄은 조금만 고쳐도 비율이 커서 작은 고침이 거절됐다). 뜻이 크게 바뀌는지는 전 · 후를 보이고 받는 말씀(fresh_last · word_match)이 지킨다
NUMBER = re.compile(r"\d+(?:\.\d+)?")
MARKS = re.compile(r"〔[^〕]*〕")
ODD_BREAKS = re.compile("[\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]")
NORMAL_WAY = ("내용이 크게 바뀌는 변경 · 기능을 더하거나 빼는 변경 · 줄을 더하거나 빼는 변경은 작은 고침이 아니라 변경 요청과 재승인으로 갑니다: "
              "사용자께 무엇이 어떻게 바뀌는지 쉬운 말로 알리고, `stage.py back` 으로 그 단계로 돌아가 고친 뒤 다시 승인받습니다")
ASK_WAY = "고칠 줄의 전과 후를 사용자께 쉬운 말로 보이고 「이렇게 고쳐도 될까요?」 하고 한 번 여쭌 뒤, 가장 나중에 받은 말씀을 그대로 --record 에 적어 다시 부릅니다. AI 가 말씀을 지어 적지 않습니다"


class Refused(Exception):
    """작은 고침으로 받지 않는다(why = 무엇이 · 왜 · how = 무엇을 하면 되는지)."""

    def __init__(self, why, how):
        super().__init__(why)
        self.why, self.how = why, how


def sha12(data):
    return hashlib.sha256(data).hexdigest()[:12]


def _jload(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("small_amend:_jload", _err)
        return None  # 못 읽으면 None 이다 · 부르는 쪽은 파일이 없을 때와 같게 다룬다(승인 · 명세가 없는 것으로 보는 쪽)


def _jwrite(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _append(project, name, row):
    with open(os.path.join(project, name), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _rows(project):
    path = os.path.join(project, LOG_NAME)
    if not os.path.exists(path):
        return []  # 작은 고침 기록이 아직 없다
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [r for r in (json.loads(x) for x in f if x.strip()) if isinstance(r, dict)]
    except (OSError, ValueError) as e:
        raise ValueError(f"{LOG_NAME}(작은 고침 기록)이 깨졌거나 읽을 수 없습니다({type(e).__name__}). 빈 기록으로 보면 이어진 고침의 반복을 세지 못해 한도가 말없이 풀리므로 멈춥니다. 사용자께 알려 이 파일을 확인합니다.")


def _kind(old, new):
    """고침의 종류 = 앞뒤에 같은 글을 빼고 남은 바뀐 부분 (전, 후). 바뀐 부분이 짧을 때만 종류로 센다(아니면 None)."""
    p = 0
    while p < min(len(old), len(new)) and old[p] == new[p]:
        p += 1
    s = 0
    while s < min(len(old), len(new)) - p and old[-1 - s] == new[-1 - s]:
        s += 1
    a, b = old[p:len(old) - s], new[p:len(new) - s]
    return (a, b) if a and b and len(a) <= KIND_MAX_CHARS and len(b) <= KIND_MAX_CHARS else None


def _used_lines(rows, old, new):
    """G6j: 이 말씀으로 이미 고친 줄 수를 (위 합계에 드는 줄 수, 같은 종류로 센 줄 수, 이번 고침이 같은 종류의 되풀이인가) 로 센다."""
    seen, base, same = set(), 0, 0
    for r in rows:
        k, n = _kind(str(r.get("전") or ""), str(r.get("후") or "")), int(r.get("줄 수") or 0)
        if k is None or k not in seen:
            base += n
            if k is not None:
                seen.add(k)
        else:
            same += n
    mine = _kind(old, new)
    return base, same, mine is not None and mine in seen


def _short(text, n=160):
    one = re.sub(r"\s+", " ", text).strip()
    return one if len(one) <= n else one[:n] + "…"


def _middle(a, b):
    """두 글에서 앞뒤로 같은 부분을 떼고 남은 가운데 두 조각(바뀐 곳만)."""
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    j = 0
    while j < min(len(a), len(b)) - i and a[len(a) - 1 - j] == b[len(b) - 1 - j]:
        j += 1
    return a[i:len(a) - j], b[i:len(b) - j]


def _check_size(block_old, block_new, short_ok=True):
    """크기 검사. 짧은 줄 예외(SHORT_CHANGED_CHARS)를 썼으면 True, 아니면 False 를 돌려준다(G6f2: short_ok=False 이면 예외 없이 비율 검사)."""
    mo, mn = _middle(block_old, block_new)
    changed = max(len(mo), len(mn))
    biggest = max(len(block_old), len(block_new), 1)
    over = changed > MAX_CHANGED_RATIO * biggest
    if changed > MAX_CHANGED_CHARS or (over and (changed > SHORT_CHANGED_CHARS or not short_ok)):
        raise Refused(f"고치는 내용이 크게 바뀝니다(바뀐 글 약 {changed}자 · 그 줄의 {changed * 100 // biggest}%)",
                      "작은 어긋남(오타 · 낱말 · 숫자 아닌 작은 수정)만 작은 고침으로 받습니다. " + NORMAL_WAY)
    return over


# shortcut: 오타 수준은 바뀐 글자 수(앞뒤로 같은 부분을 뗀 가운데)로만 봄 — 두 글자 안에서 뜻이 뒤집히는 고침(있다 → 없다)은 판정 없이 지나감, 고칠 때 = 그런 고침이 실측될 때
def _check_typo(block_old, block_new):
    """작은 AI 판정이 맞음이 아닐 때(꺼짐 · 시간 초과 · 답이 깨짐) 받는 고침의 상한: 바뀐 글자 NO_JUDGE_CHARS 개 이하. 넘으면 판정을 받지 못했다는 사실대로 거절하고 다시 불러 보게 한다."""
    mo, mn = _middle(block_old, block_new)
    changed = max(len(mo), len(mn))
    if changed > NO_JUDGE_CHARS:
        raise Refused(f"작은 AI 판정을 받지 못해 이 고침이 사용자 말씀이 허락한 고침인지 확인하지 못했습니다(판정 없이는 바뀐 글자 {NO_JUDGE_CHARS}개 이하의 오타만 받습니다 · 이번에 바뀐 글 약 {changed}자)",
                      "먼저 같은 명령을 한 번 더 불러 판정을 다시 받아 보십시오(판정이 잠깐 실패한 것일 수 있습니다). 그래도 안 되면 " + NORMAL_WAY)


def _structure(name, norm, new_norm, project, old_sha):
    """파일 종류별 구조 검사 → (바뀐 요구 번호 목록, 바뀐 원문 단위 번호 목록, 고치기 전 줄 글들). 거절하면 Refused."""
    import idea_check
    import spec_review
    ol, nl = norm.splitlines(), new_norm.splitlines()
    doc = _jload(os.path.join(project, "원문단위.json"))
    if name == "설계계획.md":
        return [], [], []
    if name == "사람용명세.md":
        if not isinstance(doc, dict) or doc.get("판") != old_sha:
            raise Refused("원문단위.json 이 없거나 지금 사람용 명세의 판과 맞지 않습니다", "`spec_pipeline.py split` 을 먼저 부르십시오")
        _, before = idea_check.check_spec(norm, project)
        _, after = idea_check.check_spec(new_norm, project)
        fresh = [p for p in after if p not in before]
        if fresh:
            raise Refused("고친 글이 사람용 명세의 꼴 규칙에 걸립니다: " + " / ".join(fresh[:3]), "규칙에 맞게 다시 고쳐 사용자께 보이고 새 말씀을 받아 부릅니다")
        changed = [i for i, (a, b) in enumerate(zip(ol, nl)) if a != b]
        units = [u["id"] for u in doc.get("단위", []) if u.get("줄") in {i + 1 for i in changed}]
        spec = _jload(os.path.join(project, "기계용명세.json")) or {}
        reqs = [r.get("id") for r in spec.get("요구", []) if set(r.get("원문") or []) & set(units)]
        return [x for x in reqs if x], units, [ol[i].strip() for i in changed]
    # 기계용명세.json
    try:
        old_spec, new_spec = json.loads(norm), json.loads(new_norm)
    except ValueError:
        raise Refused("고친 기계용명세.json 이 JSON 꼴로 읽히지 않습니다(따옴표 · 쉼표 · 괄호가 깨졌습니다)", "깨지지 않게 --new 를 다시 적어 사용자께 보이고 새 말씀을 받아 부릅니다")
    if not isinstance(old_spec, dict) or not isinstance(new_spec, dict):
        raise Refused("기계용명세.json 의 가장 바깥이 목록이 아닌 사전이 아닙니다", "고친 글을 다시 보십시오")
    old_by = {r.get("id"): r for r in old_spec.get("요구", []) if isinstance(r, dict)}
    new_by = {r.get("id"): r for r in new_spec.get("요구", []) if isinstance(r, dict)}
    if [r.get("id") for r in old_spec.get("요구", [])] != [r.get("id") for r in new_spec.get("요구", [])] or set(old_spec) != set(new_spec):
        raise Refused("요구 번호나 가장 바깥 칸이 바뀝니다(요구를 더하거나 빼거나 번호를 바꾸는 일은 작은 고침이 아닙니다)", NORMAL_WAY)
    if not isinstance(doc, dict):
        raise Refused("원문단위.json 이 없습니다", "`spec_pipeline.py split` 을 먼저 부르십시오")
    units = doc.get("단위", [])
    fresh = [p for p in spec_review.target_problems(units, new_spec) if p not in spec_review.target_problems(units, old_spec)]
    if fresh:
        raise Refused(fresh[0], "사용자가 정하지 않은 수치는 확정 요구에 쓰지 않습니다. 원문(사람용 명세)에 그 수치가 있어야 하니 그것은 변경 요청입니다. " + NORMAL_WAY)
    reqs = [i for i in new_by if old_by.get(i) != new_by[i]]
    touched = {u for i in reqs for u in (new_by[i].get("원문") or []) + (old_by[i].get("원문") or [])}
    return reqs, sorted(touched), []


def note_recommended(project, label, name, sha, record):
    """「추천대로 승인」 말씀 뒤에 고친 문서를 승인으로 기록했다는 사실을 남긴다(G6c · 작은고침기록.jsonl · 승인 판과 말씀 원문)."""
    _append(project, LOG_NAME, {"종류": "추천 반영", "대상": label, "파일": name, "후 판": sha, "말씀": record.strip(), "at": datetime.now().isoformat(timespec="seconds")})


def note_shown(project, label, name, sha, record, lines):
    """승인 말씀 바로 앞 답에 보인 전 · 후 줄만 고쳐진 문서를 승인으로 기록했다는 사실을 남긴다(G6h2 중-3 · 작은고침기록.jsonl · 전 · 후 줄과 말씀 원문)."""
    gone, came = lines
    _append(project, LOG_NAME, {"종류": "보인 고침 반영", "대상": label, "파일": name, "후 판": sha, "전": gone, "후": came, "말씀": record.strip(), "at": datetime.now().isoformat(timespec="seconds")})


def note_carried(project, label, name, sha, item, record=""):
    """그 밖의 고침이라 승인이 이어졌다(또는 승인 말씀 뒤의 파일을 첫 승인으로 받았다)는 사실을 남긴다(G7a · 작은고침기록.jsonl · 판정에 넘긴 달라진 곳과 말씀 원문)."""
    _append(project, LOG_NAME, {"종류": "이어진 고침 반영", "대상": label, "파일": name, "후 판": sha, "고친 곳": item[:600], "말씀": (record or "").strip(), "at": datetime.now().isoformat(timespec="seconds")})


SELF_RECORD = "AI 점검 통과(사용자 말씀 없는 작은 고침 · 고친 뒤 내용 점검을 다시 통과함)"


def apply(project, name, old, new, record, check=None):
    """작은 고침 하나 → 알릴 글 줄 목록. 받지 않으면 Refused(파일은 그대로).
    열쇠 바꾸기(2026-11-25 · 방향분석 8-2): 말씀(record)이 비면 AI 가 점검 통과로 승인한 문서(기계용 명세 · 설계 계획)만 고치고, 고친 글로 내용 점검 check()(걸리면 그 까닭 글 · 통과면 빈 글)를 돌려 걸리면 되돌린다.
    shortcut: 말씀 없는 길의 내용 점검은 승인 기록을 고치기 전에 돌아 기계용 명세의 제약 줄을 고치는 고침은 거절된다, 고칠 때 = 그런 고침이 실제로 필요할 때."""
    wordless = not (record or "").strip()
    import spec_review
    import word_match
    old_n, new_n = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
    if not old_n.strip():
        raise Refused("고칠 줄(--old)이 비어 있습니다", "고칠 줄의 원문을 그대로 적습니다")
    if old_n == new_n:
        raise Refused("고치기 전과 뒤(--old · --new)가 같아 바꿀 것이 없습니다", "고칠 내용이 없으면 부르지 않습니다")
    if ODD_BREAKS.search(old_n + new_n):
        raise Refused("줄 나눔이 특이한 글자가 들어 있어 줄 수를 믿을 수 없습니다", NORMAL_WAY)
    label, key = FILES[name]
    path = os.path.join(project, name)
    approvals = _jload(os.path.join(project, "승인.json"))
    entry = approvals.get(label) if isinstance(approvals, dict) else None
    if (not isinstance(entry, dict) or not entry.get(key)) and name == "사람용명세.md":  # 2026-11-26: 사람용 명세는 단계를 떠날 때 승인받았지만 기계용 명세 확정 전에는 판이 승인.json 에 없다 — 다시 여쭙는 길로 보내지 않는다
        raise Refused("사람용명세.md 의 판은 기계용 명세를 확정할 때 함께 기록됩니다(아직 기록 전)",
                      "사람용 명세를 고칠 일이면 사용자께 여쭙지 말고, 기계용 명세를 지금 글 그대로 점검으로 확정한 뒤(spec_pipeline.py approve 기계용명세) 이 명령을 말씀 없이 다시 부릅니다. 고친 전 · 후는 답에 보입니다")
    if not isinstance(entry, dict) or not entry.get(key):
        raise Refused(f"{name} 은 아직 승인받지 않아 잠겨 있지 않습니다(승인 전)", f"작은 고침은 승인받은 파일에만 씁니다. 승인 전 파일은 그냥 고치고 사용자께 보인 뒤 승인받습니다(spec_pipeline.py approve {label} --record <말씀>)")
    if wordless and not entry.get("스스로"):  # 2026-11-26 사용자 「한번 허가 받으면 다음에는 허가 받지 않아도」: 사람용 명세도 기계용 명세를 점검으로 확정한 뒤에는 말씀 없이 작은 고침(전 · 후는 답에 보임)
        raise Refused(f"{name} 은 사용자 말씀으로 승인된 문서라 말씀 없이 고치지 않습니다", ASK_WAY)
    if not os.path.exists(path):
        raise Refused(f"{name} 이 없습니다", "파일을 확인하십시오")
    with open(path, "rb") as f:
        data = f.read()
    old_sha = sha12(data)
    if entry.get(key) != old_sha:
        raise Refused(f"{name} 이 승인 뒤에 이미 바뀌어 있어(사용자가 보지 못한 변경이 섞였을 수 있습니다) 작은 고침으로 받지 않습니다", "평소의 길로 갑니다: 사용자께 바뀐 것을 쉬운 말로 알리고 다시 승인받습니다. " + NORMAL_WAY)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(f"{name} 을 글로 읽지 못했습니다", "파일의 저장 방식을 확인하십시오")
    crlf = "\r\n" in text
    norm = text.replace("\r\n", "\n")
    hits = norm.count(old_n)
    if hits == 0:
        raise Refused(f"{name} 에서 --old 의 글을 찾지 못했습니다", "고칠 줄을 파일에서 그대로(띄어쓰기까지) 복사해 --old 에 적습니다")
    if hits > 1:
        raise Refused(f"{name} 에 --old 의 글이 두 곳 이상 있어 어느 줄인지 알 수 없습니다", "앞뒤 글을 조금 더 붙여 한 곳만 가리키게 --old 를 적습니다")
    pos = norm.index(old_n)
    new_norm = norm[:pos] + new_n + norm[pos + len(old_n):]
    first, span = norm.count("\n", 0, pos), old_n.count("\n") + 1
    if span > MAX_LINES:
        raise Refused(f"고치는 줄이 {span}줄이라 작은 고침(최대 {MAX_LINES}줄)이 아닙니다", NORMAL_WAY)
    if len(norm.splitlines()) != len(new_norm.splitlines()) or new_n.count("\n") + 1 != span:
        raise Refused("고치면 줄 수가 달라집니다(줄을 더하거나 빼는 일 = 기능이나 내용을 더하고 빼는 일일 수 있습니다)", NORMAL_WAY)
    block_old, block_new = "\n".join(norm.split("\n")[first:first + span]), "\n".join(new_norm.split("\n")[first:first + span])
    if name != "기계용명세.json":
        lines = (block_old + "\n" + block_new).split("\n")
        if any(x.lstrip().startswith("#") for x in lines):
            raise Refused("제목 줄(# 로 시작하는 줄)은 작은 고침으로 바꾸지 않습니다(기능 이름 · 상태 · 결정 묶음이 바뀌는 일입니다)", NORMAL_WAY)
        if any(x.lstrip().startswith("|") for x in lines):
            raise Refused("표 줄(확인·승인 범위 표 같은 | 로 시작하는 줄)은 작은 고침으로 바꾸지 않습니다(사용자가 확인한 범위의 기록입니다)", NORMAL_WAY)
    if MARKS.findall(block_old) != MARKS.findall(block_new):
        raise Refused("〔…〕 표시(말씀 번호 · 상태 · 구현 방식)가 바뀝니다 — 사용자가 정한 것을 가리키는 표시라 작은 고침으로 바꾸지 않습니다", NORMAL_WAY)
    short_used = _check_size(block_old, block_new)  # G6f2: 짧은 줄 예외로 지나갔는가(그러면 아래에서 작은 AI 판정이 받아야 하고 한 말씀당 줄 수도 더 낮다)
    reqs, units, old_texts = _structure(name, norm, new_norm, project, old_sha)
    if wordless:
        if name == "사람용명세.md":  # 사용자가 말한 적 없는 수치를 말씀 없이 사람용 명세에 넣지 않는다(말씀이 있는 길의 ⑥ 과 같은 뜻)
            said_all = " ".join(r["text"] for r in spoken_log.read(project))
            extra = sorted(set(NUMBER.findall(block_new)) - set(NUMBER.findall(block_old)) - set(NUMBER.findall(said_all)))
            if extra:
                raise Refused(f"새 글에 더해진 수치({', '.join(extra)})를 사용자께서 말씀하신 적이 없습니다 — 사용자가 정하지 않은 수치는 사람용 명세에 넣지 않습니다", "수치 없이 고치거나, 정할 수치면 추천과 함께 사용자께 여쭙습니다(돈 · 사용자 경험에 닿는 큰 결정)")
        if name in word_match.EXTRACTORS:
            block, _ = word_match.gate(project, name, norm, new_norm)
            if block:
                raise Refused("새 글이 가리키는 말씀이 그 내용을 정하신 말씀으로 보이지 않습니다", block)
        body = (new_norm.replace("\n", "\r\n") if crlf else new_norm).encode("utf-8")
        old_ver = spec_review.versions(project)
        with open(path, "wb") as f:
            f.write(body)
        try:
            bad = check() if check else ""
        except BaseException:
            with open(path, "wb") as f:
                f.write(data)
            raise
        if bad:
            with open(path, "wb") as f:
                f.write(data)
            raise Refused(f"고친 글이 내용 점검에 걸려 되돌렸습니다: {bad}", "점검이 짚은 곳에 맞게 고칠 글을 다시 정해 부릅니다(문서 고침은 AI 가 하고, 사용자가 풀어야 할 것은 없습니다). " + NORMAL_WAY)
        return _record(project, name, entry, approvals, (old_n, new_n, old_sha, sha12(body), {"n": 0}, span, SELF_RECORD), (reqs, units, old_texts, old_ver), None)
    said, why = spoken_log.fresh_last(project, record or "")
    if said is None:
        raise Refused(f"사용자 말씀으로 받을 수 없습니다 — {why}", ASK_WAY)
    shown = said["text"] + "\n" + spoken_log.before_of(project, said["n"])
    extra = sorted(set(NUMBER.findall(block_new)) - set(NUMBER.findall(block_old)) - set(NUMBER.findall(shown)))
    if extra:
        raise Refused(f"새 글에 더해진 수치({', '.join(extra)})가 사용자 말씀에도 사용자께 보인 안내에도 없습니다 — 사용자가 정하지 않은 수치는 문서에 넣지 않습니다",
                      "그 수치를 사용자께 보이고(전과 후에 적어) 새 말씀을 받아 다시 부릅니다. 수치를 새로 정하는 일이면 변경 요청입니다. " + NORMAL_WAY)
    if name in word_match.EXTRACTORS:
        block, _ = word_match.gate(project, name, norm, new_norm)
        if block:
            raise Refused("새 글이 가리키는 말씀이 그 내용을 정하신 말씀으로 보이지 않습니다", block)
    used, same_used, repeat = _used_lines([r for r in _rows(project) if r.get("말씀 번호") == said["n"]], old_n, new_n)
    cap = SHORT_MAX_LINES_PER_WORD if short_used else MAX_LINES_PER_WORD
    if repeat and not short_used:  # G6j 중-3: 이 말씀으로 이미 한 고침과 바뀐 글이 같으면 줄 수가 아니라 종류 하나로 센다(그래도 같은 종류의 합계 상한은 있다)
        if same_used + span > SAME_KIND_MAX_LINES:
            raise Refused(f"한 번의 말씀으로 같은 글을 바꿀 수 있는 줄 수(합계 {SAME_KIND_MAX_LINES}줄)를 넘습니다(이미 {same_used}줄 바꿨습니다)", "나머지는 사용자께 전과 후를 다시 보이고 새 말씀을 받습니다. 큰 변경이면 " + NORMAL_WAY)
    elif used + span > cap:
        raise Refused(f"한 번의 말씀으로 고칠 수 있는 줄 수(합계 {cap}줄{' · 짧은 줄을 통째로 바꾸는 고침은 더 적게' if short_used else ''})를 넘습니다(이미 {used}줄 고쳤습니다)", "더 고칠 것이 있으면 사용자께 전과 후를 다시 보이고 새 말씀을 받습니다. 큰 변경이면 " + NORMAL_WAY)
    item = f"{name} 의 「{_short(old_n, 60)}」 을(를) 「{_short(new_n, 60)}」 로 고치기"
    try:
        result = word_match.verify(project, [word_match.Claim("amend", said["n"], item)])[0]
    except Exception as _err:  # 대조가 망가져도 지금의 번호 · 때 검사(fresh_last)를 따른다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        result = None
    if result is not None and result.status == "no":
        raise Refused(result.message, word_match.HOW["amend"])
    if result is None or result.status != "ok":  # G6g(리뷰 4 새-중-4 · 5): 판정 결과가 맞음이 아니면 크기와 상관없이 오타 수준(바뀐 글자 몇 개)만 받는다
        _check_typo(block_old, block_new)
    old_ver = spec_review.versions(project)
    out = new_norm.replace("\n", "\r\n") if crlf else new_norm
    body = out.encode("utf-8")
    with open(path, "wb") as f:
        f.write(body)
    new_sha = sha12(body)
    return _record(project, name, entry, approvals, (old_n, new_n, old_sha, new_sha, said, span, record), (reqs, units, old_texts, old_ver), result)


def _record(project, name, entry, approvals, did, found, result):
    """고친 뒤의 기록 갱신과 알림 글(파일은 이미 고쳐졌다)."""
    import spec_review
    old_n, new_n, old_sha, new_sha, said, span, record = did
    reqs, units, old_texts, old_ver = found
    label, key = FILES[name]
    now = datetime.now().isoformat(timespec="seconds")
    entry[key] = new_sha
    entry["작은 고침 수"] = int(entry.get("작은 고침 수") or 0) + 1
    if name == "사람용명세.md":  # 2026-11-19 REQ-H04-01: 설계 계획 · 작업 계획 승인에도 사람용명세판을 적으므로 승인된 작은 고침은 그 판도 함께 잇는다
        for other in approvals.values():
            if isinstance(other, dict) and other is not entry and other.get("사람용명세판") == old_sha:
                other["사람용명세판"] = new_sha
    doc = _jload(os.path.join(project, "원문단위.json"))
    if name == "사람용명세.md" and isinstance(doc, dict):  # 원문 단위의 글과 판을 새 글로(번호 · 줄은 그대로: 줄 수가 같다)
        with open(os.path.join(project, name), encoding="utf-8", newline="") as f:
            lines = f.read().replace("\r\n", "\n").splitlines()
        for u in doc.get("단위", []):
            if u.get("id") in units and isinstance(u.get("줄"), int) and 0 < u["줄"] <= len(lines):
                u["글"] = lines[u["줄"] - 1].rstrip()
        doc["판"] = new_sha
        _jwrite(os.path.join(project, "원문단위.json"), doc)
    spec = _jload(os.path.join(project, "기계용명세.json"))
    if "제약" in entry and isinstance(doc, dict) and isinstance(spec, dict):  # 제약 줄의 글이 바뀌었으면 승인 때의 제약 목록도 지금 글로(그대로 두면 다음 check 가 「제약이 사라졌다」 로 막는다)
        entry["제약"] = spec_review.constraint_texts(doc.get("단위", []), spec)
    _jwrite(os.path.join(project, "승인.json"), approvals)
    ready = _jload(os.path.join(project, "개발준비.json"))
    if isinstance(ready, dict) and name in READY_KEYS and ready.get(READY_KEYS[name]) == old_sha:  # 개발 준비를 지난 프로젝트가 작은 고침 때문에 코드 쓰기 관문이 다시 닫히지 않게
        ready[READY_KEYS[name]] = new_sha
        _jwrite(os.path.join(project, "개발준비.json"), ready)
    if name == "설계계획.md":
        import spec_pipeline  # G7d 새-하-3: 승인본 사본 경로는 spec_pipeline.kept_copy_path 한 곳(가져오기 순환을 피하려고 여기서 부른다)
        kept = spec_pipeline.kept_copy_path(project, "설계계획", new_sha)
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copyfile(os.path.join(project, name), kept)
    elif name == "기계용명세.json":  # G6h2 중-3: 다음 승인에서 바뀐 줄을 가리는 바탕 사본도 새 판으로 맞춘다
        import spec_pipeline
        kept = spec_pipeline.kept_copy_path(project, "기계용명세", new_sha)
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copyfile(os.path.join(project, name), kept)
    marked = spec_review.note_changed(project, old_ver, units, reqs, old_texts)
    change = {"파일": name, "전": old_n, "후": new_n, "말씀 번호": said["n"], "말씀": record.strip(), "전 판": old_sha, "후 판": new_sha}
    _append(project, APPROVAL_LOG, {"대상": label, "판": entry["판"], "기록": record, "at": now, "작은 고침": change})
    _append(project, LOG_NAME, dict(change, at=now, **{"줄 수": span, "다시 옮길 요구": reqs, "다시 대조할 줄": {"원문": units, "요구": reqs}}))
    who = f"말씀 {said['n']}" if said["n"] else "말씀 없이 · AI 점검 통과"
    lines = [f"「{name}」 의 작은 고침을 했습니다({who}) · 승인은 그대로 이어집니다(판 {old_sha} → {new_sha}).",
             f"전: {_short(old_n)}", f"후: {_short(new_n)}",
             f"승인기록.jsonl 과 {LOG_NAME} 에 전 · 후 · 말씀을 남겼습니다."]
    if name == "사람용명세.md":
        lines.append("다시 옮길 요구: " + (" · ".join(reqs) if reqs else "없음(고친 줄에서 나온 요구가 없습니다)")
                     + " — 고친 줄에서 나온 요구만 봅니다. 기계용명세.json 에서 그 요구의 문장과 칸이 새 글과 맞는지 보고, 안 맞으면 사용자께 전과 후를 보인 뒤 `amend --file 기계용명세.json` 으로 고칩니다. "
                     "다른 요구는 다시 옮기지 않아도 됩니다. `check` 를 다시 부르면 원문추적표.csv 가 새 글로 바뀝니다.")
        if not said["n"]:
            lines.append("승인을 다시 여쭙지 않습니다 — 위 전 · 후를 이번 답에 쉬운 말로 보이고, 이어서 일합니다.")
    elif name == "기계용명세.json":
        lines.append("바뀐 요구: " + (" · ".join(reqs) if reqs else "없음") + " — `checklist` · `verify-plan` 을 다시 부르면 체크리스트.csv · 검증계획.csv 의 그 요구 문장이 새 글로 바뀝니다. 개발 준비(개발준비.json)와 작업 계획 승인은 그대로입니다.")
    else:
        lines.append("설계 결정의 「관련 요구」 · 「까닭」 이 새 글과 맞는지 `design-check` 로 봅니다. 승인본 폴더에 이 판의 사본을 남겼습니다.")
    if marked:
        lines.append("다른 AI 대조: 바뀐 줄만 다시 대조합니다 → " + " · ".join(f"`cross-check {k} --changed`" for k in marked) + " (전체를 다시 하지 않습니다)")
    if said["n"] and (result is None or result.status == "unknown"):
        lines.append("알림: 그 말씀이 이 고침을 허락한 말씀인지 확인하지 못했습니다(작은 AI 판정을 받지 못해 말씀 번호와 때만 봤습니다). 사용자께 이 고침이 맞는지 한 번 더 보이고 확인받으십시오.")
    lines.append(f"끝 보고에 「작은 고침: {name} {span}줄({who})」 을 그대로 적으십시오." + ("" if said["n"] else " 답에서 고친 전과 후를 쉬운 말로 사용자께 알립니다(허락을 여쭙지 않습니다)."))
    return lines
