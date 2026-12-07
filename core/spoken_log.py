"""말씀 기록(2회차 D6 · T2-B027 · T2-B029 · T2-B035): 사용자 말씀을 프로젝트 폴더 말씀기록.jsonl 에 번호와 함께 쌓고, 번호나 원문 조각으로 찾는다.

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 쓰는 곳 = adapters/claude-code/prompt_hook.py(말씀을 받는 순간 덧붙임) ·
core/idea_check.py(〔말씀 N〕 이 실제 말씀을 가리키는지 · 다음 단계 동의) · core/idea_gate.py(구상 기록 쓰기 막기).
한 줄 = {"n": 1부터 하나씩, "at": 시각, "text": 말씀 그대로, "판정": 작은 AI 판정이 있을 때만}. 이 기록은 막는 장치의 기록이라 AI 가 파일 도구 · 셸로 고치지 못한다(core/protect_guard.py).
시험 = adapters/claude-code/test_round2_d6.py.
"""
import json
import os
import re
from datetime import datetime

LOG_NAME = "말씀기록.jsonl"
BEFORE_KEEP = 3000  # 앞 답은 끝 이만큼만 남긴다(G6a 중-2: 예전 600자는 묶음 질문 앞쪽 항목을 잘랐다 · 질문과 추천안은 답 끝에 있다 · 한글 1자 ≈ 1.4 토큰이라 한 줄 최대 약 4,200 토큰)
BEFORE_NAME = "앞답기록.jsonl"  # G3: 말씀 바로 앞 AI 답(〔말씀 N〕 대조용 · 말씀기록과 같은 번호 · 말씀기록.jsonl 에는 AI 글을 쌓지 않는다)


def read(project):
    """쌓인 말씀 [{"n", "at", "text"}, …] (깨진 줄은 건너뜀 · 파일이 없으면 빈 목록)."""
    rows = []
    try:
        with open(os.path.join(project, LOG_NAME), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("spoken_log:read", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 말씀은 없는 것으로 본다(말씀이 있어야 풀리는 관문은 더 막는 쪽)
                if isinstance(row, dict) and isinstance(row.get("n"), int) and isinstance(row.get("text"), str):
                    rows.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spoken_log:read", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 말씀만 돌려준다(말씀이 있어야 풀리는 관문은 더 막는 쪽)
    return rows


def redact(text):
    """고치기 2회째 중-7: 글 속 비밀값을 가린 글(core/secret_guard.py 의 redact · 비밀값이 없으면 같은 글). 기록에는 가린 글이 들어가고, 견줄 때는 양쪽을 같이 가려 견준다."""
    try:
        from secret_guard import redact as _redact
    except ImportError as _err:  # 가리개(secret_guard)는 같은 폴더 모듈이라 못 불러오는 것은 설치가 깨진 때뿐 · 그때는 글을 그대로 둔다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spoken_log:redact", _err)
        return text
    return _redact(text)


ITEM_ID = re.compile(r"[A-Z]{1,5}(?:-[A-Z]*\d+)+")  # 요구 · 작업 번호 꼴(REQ-28 · REQ-H08-35 · W-05 · T-3)


# shortcut: 잘리는 앞부분에서 번호가 든 줄만 BEFORE_KEEP 자까지 더 남긴다(번호 없이 「셋째 항목」 처럼 가리킨 줄은 잘림), 고칠 때 = 번호 없는 묶음 질문의 앞쪽 항목이 또 못 받힐 때
def _keep_before(before):
    """앞 답의 끝 BEFORE_KEEP 자 + 그 앞에서 잘리는 부분 가운데 요구 · 작업 번호가 든 줄(결함 6 · 방안 찾기 12-06: 열두 요구를 한 번에 여쭌 질문의 앞쪽 항목이 잘려 넘어감 말씀이 네 요구에만 받힘)."""
    if len(before) <= BEFORE_KEEP:
        return before
    head = "\n".join(ln for ln in before[:-BEFORE_KEEP].splitlines() if ITEM_ID.search(ln))[-BEFORE_KEEP:]
    return (head + "\n…\n" if head else "") + before[-BEFORE_KEEP:]


def append(project, text, judged=None, before=""):
    """말씀 한 줄을 덧붙이고 그 번호를 돌려준다(빈 말씀은 쌓지 않고 0). judged = 작은 AI 판정(core/ai_judge.py · 채택 · 탐색 · 호감 · 변경 요청)이 있으면 그 줄의 「판정」 칸에 함께 적는다(2회차 D13 후속).
    before = 이 말씀 바로 앞 AI 답(G3: 「네」 가 무엇에 한 대답인지 〔말씀 N〕 대조에 쓰려고 끝 BEFORE_KEEP(3000)자를 앞답기록.jsonl 에 남긴다 · 비밀값은 가림)."""
    if not isinstance(text, str) or not text.strip():
        return 0
    n = max((r["n"] for r in read(project)), default=0) + 1
    row = {"n": n, "at": datetime.now().isoformat(timespec="seconds"), "text": redact(text)}
    if isinstance(judged, dict):
        row["판정"] = judged
    with open(os.path.join(project, LOG_NAME), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    if isinstance(before, str) and before.strip():  # 말씀기록에는 사용자 말씀만 쌓고(AI 글이 섞이지 않게), 앞 답은 따로 둔 기록에 번호로 잇는다
        try:
            with open(os.path.join(project, BEFORE_NAME), "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"n": n, "앞 답": redact(_keep_before(before.strip()))}, ensure_ascii=False) + "\n")
        except OSError as _err:  # 못 써도 말씀은 쌓였다(대조가 앞 답 없이 말씀만 본다)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("spoken_log:append", _err, project)
            pass
    return n


# ── 글 없이 사진만 보낸 말씀(2026-12-02 사용자 체험: 써 본 화면 사진만 보내면 말씀기록에 줄이 없어 써 본 기록으로 받지 못했다) ──────────────
PHOTO_ONLY = "〔글 없이 사진만 보내심〕"  # 말씀 훅이 그런 말씀을 이 글로 쌓는다(번호 · 차례는 다른 말씀과 같다)
SEEN_NAME = "사진읽음.jsonl"  # AI 가 그 사진에서 읽은 것(말씀기록에는 AI 글을 쌓지 않으므로 번호로 잇는다)
IMAGE_MARK = re.compile(r"\[Image[^\]]*\]")  # 도구가 사진 자리에 넣는 표시([Image #1] · [Image: source: 경로])


def is_photo_only(text):
    """말씀 훅이 받은 글이 비었거나 사진 자리 표시뿐인가(글 없이 사진만 보낸 말씀)."""
    return isinstance(text, str) and not IMAGE_MARK.sub("", text).strip()


def is_photo(row):
    return isinstance(row, dict) and str(row.get("text") or "").strip() == PHOTO_ONLY


def note_seen(project, n, seen):
    """n 번 말씀(사진만 온 말씀)에서 AI 가 읽은 것을 남긴다."""
    with open(os.path.join(project, SEEN_NAME), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"n": n, "본 것": redact(seen.strip()), "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def trial_said(project, row):
    """써 본 말씀인지 가르는 판정에 보낼 글: 사진만 온 말씀이면 AI 가 그 사진에서 읽은 것(가장 나중 것)을 덧붙인다 · 그 밖의 말씀은 그대로.
    shortcut: 사진을 읽은 글은 일하는 AI 가 적은 것이라 사진과 다르게 적어도 기계가 잡지 못한다(써 본 기록에 「사진으로 받음」 과 읽은 글을 남겨 사용자가 볼 수 있게만 한다), 고칠 때 = 읽은 글이 사진과 달랐던 일이 실제로 나오면 판정 AI 에게 사진 파일을 직접 보인다."""
    if not is_photo(row):
        return row["text"]
    seen = ""
    try:
        with open(os.path.join(project, SEEN_NAME), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("spoken_log:trial_said", _err, project)
                    continue  # 깨진 줄은 읽은 글이 없는 것으로 본다(판정이 더 막는 쪽)
                if isinstance(r, dict) and r.get("n") == row["n"] and isinstance(r.get("본 것"), str):
                    seen = r["본 것"]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spoken_log:trial_said", _err, project)
        pass  # 읽은 글이 없으면 표시만 보낸다(판정이 써 봤다고 보지 않는다)
    return f"{PHOTO_ONLY} 사용자가 글 대신 써 본 화면을 사진으로 보냈다. AI 가 그 사진에서 읽은 것: {seen}" if seen else row["text"]


def before_of(project, n):
    """n 번 말씀 바로 앞의 AI 답(앞답기록.jsonl · 없으면 빈 글)."""
    found = ""
    try:
        with open(os.path.join(project, BEFORE_NAME), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("spoken_log:before_of", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 말씀의 앞 답은 없는 것으로 본다
                if isinstance(row, dict) and row.get("n") == n and isinstance(row.get("앞 답"), str):
                    found = row["앞 답"]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spoken_log:before_of", _err, project)
        pass  # 못 읽으면 앞 답을 찾지 못한 것으로 본다(found 가 비어 있음)
    return found


def by_number(project, n):
    """번호로 말씀 하나 찾기(없으면 None)."""
    return next((r for r in read(project) if r["n"] == n), None)


def find_text(project, fragment):
    """원문 조각이 들어 있는 말씀들(번호 차례)."""
    if not isinstance(fragment, str) or not fragment.strip():
        return []
    return [r for r in read(project) if fragment.strip() in r["text"]]


def _lines(text):
    """줄바꿈 표기(\\r\\n · \\r)를 \\n 으로 맞추고 양쪽 끝 공백을 뗀 글(리뷰 2 하-1: 표기가 달라도 같은 말씀)."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


CITE = re.compile(r"〔?\s*말씀\s*(\d+)\s*〕?")


def cited(project, record):
    """record 가 말씀 번호뿐(〔말씀 N〕 · 말씀 N)이면 그 번호의 말씀 글, 아니면 record 그대로(2026-12-03: AI 가 말씀을 글자 그대로 옮기다 틀려 막히는 일을 없앤다 · 아래 네 대조가 모두 이것을 먼저 부른다).
    shortcut: 번호만 적은 기록 파일에는 말씀 글이 아니라 번호가 남는다(글은 말씀기록.jsonl 의 그 번호), 고칠 때 = 기록에 글이 함께 있어야 하는 보고가 생길 때."""
    m = CITE.fullmatch(record.strip()) if isinstance(record, str) else None
    row = by_number(project, int(m.group(1))) if m else None
    return row["text"] if row else record


def find_whole(project, record):
    """말씀 전체가 record 와 같은 말씀들(번호 차례). 조각이 아니라 통째로 같아야 한다(양쪽 끝 공백만 무시) — 한 글자 조각으로 막는 장치를 움직이는 길을 막는다(리뷰 1 상-1)."""
    if not isinstance(record, str) or not record.strip():
        return []
    record = cited(project, record)
    wanted = _lines(redact(record))
    return [r for r in read(project) if _lines(redact(r["text"])) == wanted]


def is_heard(project, record):
    """말씀기록.jsonl 이 있으면 record(써 본 기록에 적은 글)가 실제 말씀에서 나온 것인가(find_record 와 같은 기준) · 기록 파일이 없으면 맞춰 볼 것이 없어 참(리뷰 1 상-2)."""
    if not os.path.exists(os.path.join(project, LOG_NAME)):
        return True
    return bool(find_record(project, record))


DATE_HEAD = re.compile(r"^\s*\d{4}\s*[-./]\s*\d{1,2}\s*[-./]\s*\d{1,2}\.?\s*")  # 앞에 붙은 날짜(2026-11-02 · 2026.11.02)
LABEL_HEAD = re.compile(r"^\s*(사용자|선생님)(?:\s*(?:말씀|확인|승인))?\s*[:：]?\s*")  # 앞에 붙은 말한 사람 표시
QUOTED = re.compile(r"[「『\"“‘'](.+?)[」』\"”’']")


def _squeeze(text):
    return re.sub(r"\s+", "", text)


def find_labeled_whole(project, record):
    """record 가 말씀기록의 말씀 하나와 통째로 같은가 → 맞는 말씀들(회차 끝 리뷰 1 중-9: 3회차 새 관문의 승인 말씀). 날짜 · 말한 사람 표시를 앞에 붙이거나 말씀 통째를 따옴표로 감싼 꼴은 되고,
    말씀의 한 조각은 되지 않는다(조각 「승인합니다」 가 어느 말씀에나 들어 있어 승인이 되는 길을 막는다 · find_record 와 달리 포함이 아니라 같음). 띄어쓰기는 가리지 않는다."""
    if not isinstance(record, str) or not record.strip():
        return []
    record = redact(cited(project, record))
    stripped = LABEL_HEAD.sub("", DATE_HEAD.sub("", record), count=1)
    cands = {_squeeze(p) for p in (record, stripped, *QUOTED.findall(stripped))}
    cands = {w for w in cands if w and not LABEL_HEAD.fullmatch(w) and not DATE_HEAD.fullmatch(w)}
    return [r for r in read(project) if _squeeze(r["text"]) in cands]


def find_record(project, record):
    """승인 · 써 본 기록에 적은 글(record)이 말씀기록의 실제 말씀에서 나온 것인가 → 맞는 말씀들. record 는 말씀 통째 · 조각 · 날짜와 「사용자」 표시를 붙인 꼴 · 따옴표로 감싼 꼴 중 무엇이든 되고,
    띄어쓰기는 가리지 않는다. 날짜 · 표시만 같고 말씀이 다르면 맞지 않는다(2회차 마감 리뷰 1 · REQ-H06-04 · H08-06).
    shortcut: 말씀의 일부 조각이면 무엇이든 맞다고 봐서(두 글자 이상) 지어 적은 글에 실제 말씀의 짧은 낱말이 우연히 들어 있어도 지나갈 수 있고, 말씀이 그 승인 대상을 가리키는지는 못 본다. 고칠 때 = 3회차 이후 승인 말씀에 표지를 남기는 방식으로 바꿀 때."""
    if not isinstance(record, str) or not record.strip():
        return []
    record = redact(cited(project, record))  # 말씀기록에는 가린 글이 들어 있으므로 비밀값이 든 원문도 같이 가려서 견준다
    pieces = [record]
    stripped = LABEL_HEAD.sub("", DATE_HEAD.sub("", record), count=1)
    pieces.append(stripped)
    quoted = QUOTED.findall(stripped)
    pieces.extend(quoted)
    cands = [_squeeze(p) for p in dict.fromkeys(pieces) if not DATE_HEAD.fullmatch(p.strip())]
    cands = [w for w in cands if w and not LABEL_HEAD.fullmatch(w)]
    wanted = [w for w in cands if len(w) >= 2]
    single = [w for w in cands if len(w) == 1]  # 한 글자(「네」 · 「응」 · 「예」)는 말씀 통째와 같을 때만 맞다 — 더 긴 말씀의 한 글자 조각은 우연히 들어 있을 뿐이다(2회차 마감 2회째 상-2)
    return [r for r in read(project) if any(w in _squeeze(r["text"]) for w in wanted) or any(w == _squeeze(r["text"]) for w in single)]


# ── 회차 끝 리뷰 2 (4회차 F5b): 「사용자가 정한다」 관문이 받는 말씀은 때와 순서를 본다 ─────────────────────────────────────


def _when(text):
    try:
        return datetime.fromisoformat(str(text)).replace(microsecond=0, tzinfo=None)
    except ValueError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("spoken_log:_when", _err)
        return None  # 시각을 읽지 못하면 None 을 돌려 부른 쪽이 시각 없음으로 다룬다


def latest_n(project):
    """지금까지 쌓인 말씀의 가장 큰 번호(없으면 0)."""
    return max((r["n"] for r in read(project)), default=0)


RANGE = re.compile(r"([A-Za-z]+)-(\d+)\s*[~～]\s*(?:[A-Za-z]+-)?(\d+)")


def names_item(text, item):
    """말씀 글이 그 항목(번호 하나 · 낱말 여럿 가운데 하나)을 가리키는가. 「W-04~W-06」 같은 범위는 그 안의 번호(W-05)도 가리킨다."""
    words = (item,) if isinstance(item, str) else tuple(item or ())
    flat = _squeeze(text or "")
    for w in words:
        if not w:
            continue
        if re.search(r"(?<![A-Za-z0-9-])" + re.escape(_squeeze(w)) + r"(?![0-9])", flat):
            return True
        m = re.fullmatch(r"([A-Za-z]+)-(\d+)", w.strip())
        if m and any(a == m.group(1) and int(lo) <= int(m.group(2)) <= int(hi) for a, lo, hi in RANGE.findall(text or "")):
            return True
    return False


def fresh_last(project, record, after_n=None, after_at=None, item=None):
    """→ (말씀 한 줄 또는 None, 안 되는 까닭 글). 「사용자가 이 일을 정했다」로 받으려면 record 가 ① 말씀기록의 말씀과 통째로 같고(날짜 · 말한 사람 표시 · 따옴표는 됨 · 조각은 안 됨)
    ② 그 관문이 생긴 뒤에 나왔고(after_n = 이 번호보다 뒤의 말씀 · after_at = 이 시각보다 늦거나 같은 말씀 · 둘 다 주면 둘 다) ③ 말씀기록의 마지막 말씀이어야 한다(그 사이에 다른 말씀이 끼었으면 다시 여쭙는다).
    옛 말씀(「네」 · 「좋아요」)을 골라 적어 AI 혼자 지나가는 길을 막는다(회차 끝 리뷰 2 상-2 · 중-2).
    shortcut: 말씀이 그 일을 허락하는 뜻인지는 못 본다(사용자의 말씀 하나가 마지막으로 와 있는지까지만 봄), 고칠 때 = 작은 AI 판정으로 뜻을 가를 때."""
    if not isinstance(record, str) or not record.strip():
        return None, "사용자 말씀(--record)이 비어 있습니다"
    rows = read(project)
    if not rows:
        return None, "말씀기록에 사용자 말씀이 없습니다(AI 가 지어 적지 않습니다 · 사용자께 여쭙습니다)"
    heard = find_labeled_whole(project, record)
    if not heard:
        return None, "--record 에 적은 말씀이 말씀기록의 어느 말씀과도 통째로 같지 않습니다(사용자께서 하신 말씀을 한 글자도 빼지 말고 그대로 적습니다) · 옮겨 적는 대신 「〔말씀 N〕」 처럼 그 말씀의 번호만 적어도 됩니다"
    last = max(rows, key=lambda r: r["n"])
    if last["n"] not in {r["n"] for r in heard} and item:  # 결함 5(2026-12-07 사용자 「넓힙니다」): 앞서 미리 하신 말씀도 이 항목을 가리키면 받는다(항목을 안 가리키는 옛 「네」는 그대로 막힘)
        named = [r for r in heard if names_item(r.get("text"), item)]
        if named:
            last = max(named, key=lambda r: r["n"])
    if last["n"] not in {r["n"] for r in heard}:
        return None, "그 말씀 뒤에 사용자께서 다른 말씀을 하셨습니다 — 가장 나중에 하신 말씀이 아니라서 받지 않습니다(이 일을 다시 여쭙고, 새로 받은 말씀을 그대로 적습니다)"
    if isinstance(after_n, int) and last["n"] <= after_n:
        return None, "그 말씀은 이 일을 여쭙기 전에 하신 말씀입니다(옛 말씀으로는 정해지지 않습니다 · 이 일을 사용자께 쉬운 말로 여쭙고, 그 뒤에 받은 말씀을 적습니다)"
    if after_at is not None:
        start, said = _when(after_at), _when(last.get("at"))
        if start is not None and (said is None or said < start):
            return None, "그 말씀은 이 일이 생기기 전에 하신 말씀입니다(옛 말씀으로는 정해지지 않습니다 · 이 일을 사용자께 쉬운 말로 여쭙고, 그 뒤에 받은 말씀을 적습니다)"
    return last, ""
