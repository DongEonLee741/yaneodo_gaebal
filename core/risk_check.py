"""4회차 F2a T4-B033 · T4-B111 — 구상 때 짚는 위험 목록과 보안 수준(위험짚기.md)의 검사.

위험짚기.md = 구상 때 AI 가 쓰는 상세 계층 기록(모든 항목이 있다). 기본 계층(사용자에게 가는 답)에는 해당하는 것만 보인다.
꼴(`## ` 칸 다섯):
- `## 위험 짚기` 표 `| 목록 | 항목 | 해당 | 까닭 |` — 중요한 공통 위험 여섯(개인정보 · 권한 · 데이터 손실 · 되돌리기 어려운 조치 · 핵심 기능 오류 · 거짓 완료) ·
  중요한 부담 여섯(개인정보 수집 · 지속 비용 · 외부 의존 · 운영 업무 · 새 사용자 집단 · 사용 경험 변화) 항목마다 한 줄(REQ-H03-61 · 62 · S3-01).
- `## 보안 수준` 줄 넷: 막는 것 · 하지 않는 것 · 생길 수 있는 일 · 목록 밖 위험(정해 둔 목록에 없는 위험은 이 방법으로 잡히지 않는다는 알림 · REQ-H03-63 · 64).
- `## 두 질문` 줄 둘: 무엇을 넣나 · 망가지거나 남에게 보이면 — 사용자가 답했거나 맡긴 말씀(〔말씀 N〕)을 가리킨다(REQ-H03-59).
- `## 짚은 때의 조건` 줄 셋: 쓰는 사람 · 넣는 자료 · 공개 범위. 이것이 바뀌면 `idea_check.py recheck` 가 `## 지금 조건` 으로 남기고, 다시 짚은 뒤 `## 다시 짚음 N`(달라진 점 · 알린 말씀)을 적는다(REQ-S3-03).
부르는 곳: core/stage.py(구상 · 사람용 명세를 떠날 때 · REQ-H04-13 은 사람용 명세의 「중요한 오류·예외」 칸과 따로 봄) · core/tech_decision.py(개발 준비 관문이 지금 조건 어긋남을 봄) ·
adapters/claude-code/answer_hook.py(보안 수준을 보이는 답을 끝낼 때) · core/idea_check.py(`risks` · `recheck`).
시험 = adapters/claude-code/test_round4_f2a.py. 한계 = adapters/claude-code/limits.md 「4회차 F2a」.
"""
import hashlib
import json
import os
import re
from datetime import datetime

import spoken_log

FILE = "위험짚기.md"
RISKS = ("개인정보", "권한", "데이터 손실", "되돌리기 어려운 조치", "핵심 기능 오류", "거짓 완료")  # 사람용 명세 3절의 「중요한 공통 위험」
BURDENS = ("개인정보 수집", "지속 비용", "외부 의존", "운영 업무", "새 사용자 집단", "사용 경험 변화")  # 사람용 명세 2절의 「중요한 부담」
LIST_NAMES = {"공통 위험": "중요한 공통 위험", "부담": "중요한 부담"}
HITS = ("해당", "해당 없음")
LEVEL_LABELS = ("막는 것", "하지 않는 것", "생길 수 있는 일")
OUTSIDE = "목록 밖 위험"
QUESTIONS = ("무엇을 넣나", "망가지거나 남에게 보이면")
CONDITIONS = ("쓰는 사람", "넣는 자료", "공개 범위")
NOW_SECTION, KEPT_SECTION = "지금 조건", "짚은 때의 조건"
REDO_LABELS = ("두 질문", "두 목록", "막음과 안 함")  # 「## 다시 짚음 N」 에 적는, 바뀐 뒤 다시 한 세 가지(REQ-S3-03)
REDO_WHAT = {"두 질문": "두 질문(무엇을 넣나 · 망가지거나 남에게 보이면)", "두 목록": "두 목록(중요한 공통 위험 · 중요한 부담) 짚기", "막음과 안 함": "막는 것과 하지 않는 것 보이기"}
SPOKEN = re.compile(r"〔\s*말씀\s*(\d+)\s*〕")
CODE = re.compile(r"\bREQ-|\bD-\d|\bT\d+-B|\bv\d+\.\d+")
# shortcut: 규모를 까닭으로 공통 위험을 치우는지는 낱말로만 봄(목록 밖의 말투는 놓침), 고칠 때 = 놓친 말투가 실제로 나올 때
SIZE_WORDS = re.compile(r"작은 프로그램|소규모|규모가 작|규모가 크지|작아서|가벼운 프로그램|가벼워서|민감하지 않|중요하지 않|사소")


def _sections(text):
    """글 → {`## ` 칸 이름: 비지 않은 줄 목록}."""
    out, cur = {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, [])
        elif re.match(r"^#\s", line):
            cur = None
        elif cur is not None and line.strip():
            out[cur].append(line.strip())
    return out


def _labeled(lines, label):
    """칸의 줄 가운데 `- label: 값` 의 값(없으면 None)."""
    for line in lines:
        m = re.match(r"^[-*]?\s*" + re.escape(label) + r"\s*[:：]\s*(.*)$", line)
        if m:
            return m.group(1).strip()
    return None


def table(text):
    """위험 짚기 표 → {항목 이름: (목록 이름, 해당, 까닭)} (머리 줄 · 구분 줄은 뺌)."""
    rows = {}
    for line in _sections(text).get("위험 짚기", []):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4 or cells[0] == "목록" or set(cells[0]) <= set("-: "):
            continue
        rows.setdefault(cells[1], (cells[0], cells[2], cells[3]))
    return rows


def applicable(text):
    """기록에서 「해당」인 항목 이름 목록 · 「해당 없음」인 항목 이름 목록."""
    rows = table(text)
    return [n for n, (_, h, _) in rows.items() if h == "해당"], [n for n, (_, h, _) in rows.items() if h == "해당 없음"]


def _norm(value):
    return re.sub(r"\s+", " ", value or "").strip()


def _word_problem(line, label, heard):
    """두 질문 줄 · 다시 짚음의 알린 말씀 줄이 사용자가 한 말씀을 가리키는지 본 문제 글(없으면 None). heard = 말씀기록의 번호 집합(비어 있으면 번호가 있는 꼴인지만 봄)."""
    nums = [int(n) for n in SPOKEN.findall(line or "")]
    if not nums:
        return f"「{label}」 줄에 사용자가 답하셨거나 맡기신 말씀(〔말씀 N〕)이 없음 — 사용자께 쉬운 말로 여쭙고 받은 말씀의 번호를 붙임"
    missing = [n for n in nums if heard and n not in heard]
    return f"「{label}」 줄이 말씀기록.jsonl 에 없는 말씀 {missing[0]} 을 가리킴" if missing else None


def problems(text, rows=()):
    """위험짚기.md 글의 문제 글 목록. rows = 말씀기록(spoken_log.read) — 있으면 말씀 번호가 실제 말씀인지도 본다."""
    heard = {r["n"] for r in rows}
    sec = _sections(text)
    out = []
    seen = table(text)
    for list_key, names in (("공통 위험", RISKS), ("부담", BURDENS)):
        for name in names:
            row = seen.get(name)
            if row is None or row[0] != LIST_NAMES[list_key]:
                out.append(f"「{name}」({LIST_NAMES[list_key]})이 「위험 짚기」 표에 없음 — 항목마다 해당하는지와 까닭을 한 줄씩 적음")
                continue
            _, hit, why = row
            if hit not in HITS:
                out.append(f"「{name}」의 「해당」 칸이 「{' · '.join(HITS)}」 가운데 하나가 아님: {hit or '(빈칸)'}")
            if not why:
                out.append(f"「{name}」의 까닭이 비어 있음 — 해당하든 아니든 한 줄로 까닭을 적음")
            elif list_key == "공통 위험" and hit == "해당 없음" and SIZE_WORDS.search(why):
                out.append(f"「{name}」을 규모나 중요도가 작다는 까닭으로 「해당 없음」 처리함 — 중요한 공통 위험은 프로그램 규모와 상관없이 검토하므로, 이 프로그램에서 그 일이 왜 일어나지 않는지를 적음: {why}")
    level = sec.get("보안 수준")
    for label in LEVEL_LABELS + (OUTSIDE,):
        value = _labeled(level or [], label)
        if not value:
            out.append(f"「보안 수준」 칸에 「{label}」 줄이 없거나 비어 있음" + (" — 정해 둔 두 목록에 없는 위험은 이 방법으로 잡히지 않는다는 것을 적음" if label == OUTSIDE else ""))
        elif label == OUTSIDE and "잡히지" not in value:
            out.append("「목록 밖 위험」 줄에 「목록에 없는 위험은 이 방법으로 잡히지 않는다」는 알림이 없음")
    asked = sec.get("두 질문")
    for label in QUESTIONS:
        why = _word_problem(_labeled(asked or [], label) or "", label, heard)
        if why:
            out.append(why)
    kept = sec.get(KEPT_SECTION)
    for label in CONDITIONS:
        if not _labeled(kept or [], label):
            out.append(f"「{KEPT_SECTION}」 칸에 「{label}」 줄이 없거나 비어 있음 — 쓰는 사람 · 넣는 자료 · 공개 범위가 바뀌었을 때 알아채는 바탕")
    out += stale_problems(text)
    for name, lines in sec.items():
        if not re.match(r"^다시 짚음\s*\d+$", name):
            continue
        if not _labeled(lines, "달라진 점"):
            out.append(f"「{name}」에 「달라진 점」이 비어 있음 — 무엇이 어떻게 달라졌는지 쉬운 말로 적음")
        for label in REDO_LABELS:  # REQ-S3-03: 바뀐 뒤 구상 때의 세 가지를 실제로 다시 했는지 줄마다 적는다(달라진 점과 알린 말씀만으로는 다시 하지 않아도 지나갔다)
            if not _labeled(lines, label):
                out.append(f"「{name}」에 「{label}」 줄이 없거나 비어 있음 — 바뀐 뒤 {REDO_WHAT[label]}를 다시 했다면 어떻게 다시 했고 무엇이 달라졌는지(달라진 것이 없으면 「달라진 것 없음 — 까닭」)를 쉬운 말로 적음")
        why = _word_problem(_labeled(lines, "알린 말씀") or "", f"{name}」의 「알린 말씀", heard)
        if why:
            out.append(why)
    return out


def changed_names(text):
    """`## 지금 조건` 이 있으면 짚은 때의 조건과 달라진 조건 이름 목록(없으면 빈 목록)."""
    sec = _sections(text)
    if NOW_SECTION not in sec:
        return []
    return [c for c in CONDITIONS if _norm(_labeled(sec[NOW_SECTION], c)) != _norm(_labeled(sec.get(KEPT_SECTION, []), c))]


def stale_problems(text):
    """쓰는 사람 · 넣는 자료 · 공개 범위가 바뀐 것으로 남았는데 아직 다시 짚지 않은 문제 글 목록(REQ-S3-03)."""
    names = changed_names(text)
    if not names:
        return []
    return [f"{' · '.join(names)} 이(가) 구상 때와 달라졌는데 아직 다시 짚지 않았음 — 「무엇을 넣나 · 망가지거나 남에게 보이면」 두 질문 · 두 목록 짚기 · 막는 것과 하지 않는 것 보이기를 다시 하고, "
            f"「{KEPT_SECTION}」 을 새 값으로 바꾸고 「{NOW_SECTION}」 칸을 지운 뒤, 「## 다시 짚음 N」 에 달라진 점 · 사용자께 알린 말씀(〔말씀 N〕) · 다시 한 {' · '.join(REDO_LABELS)} 줄을 적음"]


def file_problems(project):
    """프로젝트 폴더의 위험짚기.md 문제 글 목록(파일이 없으면 만들라는 글 하나)."""
    try:
        with open(os.path.join(project, FILE), encoding="utf-8-sig", errors="replace") as f:
            text = f.read().replace("\r\n", "\n")
    except OSError as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("risk_check:file_problems", _err, project)
        return [f"{FILE} 이 없습니다 — 구상 때 중요한 공통 위험 여섯 · 중요한 부담 여섯 항목마다 해당하는지와 까닭을 한 줄씩 적고, 보안 수준(막는 것 · 하지 않는 것 · 생길 수 있는 일)과 "
                "두 질문(무엇을 넣나 · 망가지거나 남에게 보이면)의 말씀 · 짚은 때의 조건을 남겨야 합니다(프로그램 규모와 상관없이 필요합니다)"]
    return problems(text, spoken_log.read(project))


def check_risks(text, project=None):
    """idea_check.py risks <파일> 의 검사(info, 문제)."""
    return ["위험짚기.md 의 위험 목록 · 보안 수준 · 두 질문 · 짚은 때의 조건을 봄"], problems(text, spoken_log.read(project) if project else ())


STEP_FILE = "단계동의.json"  # 구상을 마칠 때의 동의 기록(core/idea_check.py advance 가 씀 · AI 의 손은 core/protect_guard.py 가 막음) — 여기에 구상 요약 쓰임 칸의 지문을 함께 남긴다
SUMMARY_FILE = "구상요약.md"
SCALE_CELLS = ("핵심 사용 대상", "사용 장면", "어떻게 만들지")  # 쓰는 사람 · 쓰임 · 쓰는 곳과 자료를 두는 곳을 말하는 구상 요약의 칸 — 이 칸이 바뀌면 규모나 쓰임이 바뀌었을 수 있다
SPOKEN_MARK = re.compile(r"〔[^〕]*〕")
FW_NAME = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _cell_prints(project):
    """구상 요약의 쓰임 칸마다 글의 지문 {칸 이름: 짧은 지문}. 말씀 번호 표시(〔…〕) · 공백은 지문에 넣지 않는다(번호만 바뀌어도 달라진 것으로 보지 않음).
    구상 요약이 없으면(구상을 건너뛴 프로젝트) 빈 칸의 지문이다 — 나중에 구상 요약에 쓰임 칸이 생기면 달라진 것으로 알아챈다."""
    try:
        with open(os.path.join(project, SUMMARY_FILE), encoding="utf-8-sig", errors="replace") as f:
            sections = _sections(f.read().replace("\r\n", "\n"))
    except OSError as _err:  # 구상 요약이 없으면 칸이 모두 빈 것으로 본다(위 docstring)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("risk_check:_cell_prints", _err, project)
        sections = {}
    return {c: hashlib.sha1(_norm(SPOKEN_MARK.sub("", " ".join(sections.get(c, [])))).encode("utf-8")).hexdigest()[:12] for c in SCALE_CELLS}


def _step_record(project):
    try:
        with open(os.path.join(project, STEP_FILE), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as _err:  # 단계 동의 기록이 없거나 깨졌으면 기준 지문이 없다(None) — 기준이 없는 프로젝트는 baseline_missing 이 막는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("risk_check:_step_record", _err, project)
        return None
    return data if isinstance(data, dict) else None


def scale_stamp(project):
    """구상을 마칠 때(다음 단계 동의) · 기준을 처음 남길 때(recheck) 남길 지문 {"칸": …, "at": …}. 위험짚기.md 가 없으면 None(위험을 짚지 않았으므로 기준을 남기지 않음)."""
    prints = _cell_prints(project)
    if not os.path.exists(os.path.join(project, FILE)):
        return None
    return {"칸": prints, "at": datetime.now().isoformat(timespec="seconds")}


def scale_changed(project):
    """동의 때 남긴 지문과 달라진 구상 요약 쓰임 칸 이름 목록. 지문이 없거나 읽지 못하면(옛 꼴 · 기준 없음) 빈 목록."""
    kept = (_step_record(project) or {}).get("조건지문")
    now = _cell_prints(project)
    if not isinstance(kept, dict) or not isinstance(kept.get("칸"), dict) or now is None:
        return []
    return [c for c in SCALE_CELLS if kept["칸"].get(c) != now[c]]


def refresh_scale(project):
    """지금 구상 요약 쓰임 칸의 지문을 새 기준으로 남긴다(다시 짚음 확인이 끝난 뒤에만 부름). 동의 기록이나 이전 지문이 없으면 하지 않고 False."""
    data = _step_record(project)
    stamp = scale_stamp(project)
    if data is None or "조건지문" not in data or stamp is None:
        return False
    data["조건지문"] = stamp
    with open(os.path.join(project, STEP_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return True


# shortcut: 규모나 쓰임이 바뀌었는지를 구상 요약의 세 칸(핵심 사용 대상 · 사용 장면 · 어떻게 만들지) 글이 바뀌었는지로만 알아챔(칸을 안 고치고 말로만 규모가 달라진 경우는 놓침 · 칸 글이 달라졌어도 같은 뜻인 경우는 recheck 한 번으로 풀림 · 지금 조건 세 값은 사용자께 확인해 AI 가 적음), 고칠 때 = 놓침이 실제로 나오거나 조건을 따로 적는 칸이 생길 때
def baseline_missing(project):
    """(예외제거 35번): 구상을 지난(지금 단계가 구상이 아닌) 프로젝트에 위험 짚기 기준(동의 때 남는 조건지문)이 없는가.
    단계.json 이 없는 폴더는 단계를 쓰지 않는 곳이라 보지 않는다."""
    from stage_guard import STATE_FILE
    if not os.path.exists(os.path.join(project, STATE_FILE)) or _stage_is_idea(project):
        return False
    kept = (_step_record(project) or {}).get("조건지문")
    return not (isinstance(kept, dict) and isinstance(kept.get("칸"), dict))


def _make_baseline(project):
    """위험 짚기를 한 번 마친 뒤(recheck 세 값 · 위험짚기.md 갖춤) 단계동의.json 에 기준을 처음 남긴다(파일이 없으면 만든다)."""
    stamp = scale_stamp(project)
    if stamp is None:
        return False
    data = _step_record(project) or {}
    data["조건지문"] = stamp
    with open(os.path.join(project, STEP_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return True


def scale_notice(project):
    """REQ-S3-03: 단계를 옮길 때 · 저장할 때 · 문서를 승인할 때 부른다. 위험 짚기 기준이 없거나, 구상 요약의 쓰임 칸이 위험을 짚은 때와 달라졌으면 (무슨 일, 할 일) 글, 아니면 None."""
    call = f"python {FW_NAME}/core/idea_check.py recheck --project <폴더> --users <쓰는 사람> --data <넣는 자료> --exposure <공개 범위>"
    if baseline_missing(project):
        return ("위험 짚기 기준이 없습니다 — 구상을 마칠 때 남는 기준이 없어(구상을 건너뛰었거나 기준 기록이 없어짐) 프로그램의 규모나 쓰임이 바뀌었는지 비교할 수 없습니다. "
                "기준이 생기기 전에는 단계를 옮기거나 저장하거나 문서를 승인하지 못합니다.",
                f"{FILE} 에 위험 목록 · 보안 수준 · 두 질문 · 짚은 때의 조건을 구상 때처럼 갖춘 뒤, 사용자께 지금 쓰는 사람 · 넣는 자료 · 공개 범위 세 가지를 확인해 `{call}` 를 부르면 기준이 생겨 풀립니다.")
    names = scale_changed(project)
    if not names:
        return None
    return (f"프로그램의 규모나 쓰임이 바뀌었을 수 있습니다 — 위험을 짚은 때(구상을 마칠 때)와 구상 요약의 {' · '.join(f'「{n}」' for n in names)} 칸이 달라졌습니다. "
            "규모나 쓰임이 바뀌면 구상 때의 두 질문 · 두 목록 짚기 · 막는 것과 하지 않는 것 보이기를 다시 해야 하므로, 이 확인이 끝나기 전에는 단계를 옮기거나 저장하거나 문서를 승인하지 못합니다.",
            f"사용자께 달라진 점을 쉬운 말로 알리고, 지금 쓰는 사람 · 넣는 자료 · 공개 범위 세 가지를 확인해 `{call}` 를 부릅니다. 구상 때와 같으면 바로 풀리고, "
            "달라졌으면 그 명령이 알려 주는 대로 다시 짚은 뒤 같은 명령을 한 번 더 부르면 풀립니다.")


def scale_problems(project):
    """scale_notice 를 문제 글 목록(없으면 빈 목록)으로."""
    notice = scale_notice(project)
    return [f"{notice[0]} 무엇을 하면 되나: {notice[1]}"] if notice else []


def recheck(project, users=None, data=None, exposure=None):
    """지금 쓰는 사람 · 넣는 자료 · 공개 범위(알려 준 것만)를 짚은 때의 조건과 견준다 → (종료 코드, 글). 달라졌으면 `## 지금 조건` 으로 남겨 다시 짚기 전에는 개발 준비 관문이 막게 한다."""
    path = os.path.join(project, FILE)
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read().replace("\r\n", "\n")
    except OSError as _err:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("risk_check:recheck", _err, project)
        return 1, f"{FILE} 이 없어 견줄 수 없습니다 — 구상 때 위험 목록과 짚은 때의 조건을 먼저 남겨야 합니다."
    kept = _sections(text).get(KEPT_SECTION, [])
    now = {c: v for c, v in zip(CONDITIONS, (users, data, exposure)) if v is not None}
    diff = [c for c, v in now.items() if _norm(v) != _norm(_labeled(kept, c))]
    if not diff:
        missing = baseline_missing(project)  # 기준이 없는 프로젝트는 같은 확인으로 기준을 처음 남긴다
        if missing or scale_changed(project):  # K18c REQ-S3-03: 구상 요약의 쓰임 칸이 바뀐 것을 알아챈 뒤의 확인 — 세 값을 모두 받아 같다고 확인되고 다시 짚음 기록이 갖춰졌을 때만 새 기준을 남긴다
            if len(now) < len(CONDITIONS):
                return 1, (("위험 짚기 기준이 없어" if missing else "구상 요약의 쓰임 칸이 바뀌어") + " 쓰는 사람 · 넣는 자료 · 공개 범위 세 값을 모두 확인해야 합니다 — 사용자께 세 가지를 확인해 "
                           "`--users` · `--data` · `--exposure` 를 모두 적어 다시 부릅니다(하나라도 빠지면 막힘이 풀리지 않습니다).")
            left = file_problems(project)
            if left:
                return 1, ("위험 짚기 기록" if missing else "다시 짚음 기록") + "이 아직 갖춰지지 않았습니다 — " + " / ".join(left[:5])
            if missing:
                _make_baseline(project)
                return 0, "위험 짚기 기준을 남겼습니다 — 쓰는 사람 · 넣는 자료 · 공개 범위와 구상 요약의 쓰임 칸을 지금 값으로 기준 삼아, 앞으로 달라지면 다시 짚음을 요구합니다."
            refresh_scale(project)
            return 0, "달라진 것이 없습니다 — 구상 요약의 쓰임 칸이 바뀐 것을 확인했고 쓰는 사람 · 넣는 자료 · 공개 범위가 구상 때와 같아 다시 짚지 않아도 됩니다(새 기준을 남겼습니다)."
        return 0, "달라진 것이 없습니다 — 쓰는 사람 · 넣는 자료 · 공개 범위가 구상 때와 같아 다시 짚지 않아도 됩니다."
    full = {c: now.get(c, _labeled(kept, c) or "") for c in CONDITIONS}
    body = re.sub(r"\n## " + NOW_SECTION + r"\n(?:(?!## ).*\n?)*", "\n", text).rstrip("\n")
    body += f"\n\n## {NOW_SECTION}\n" + "".join(f"- {c}: {full[c]}\n" for c in CONDITIONS)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    lines = [f"- {c}: 구상 때 「{_labeled(kept, c)}」 → 지금 「{now[c]}」" for c in diff]
    return 1, ("프로그램의 규모나 쓰임이 달라졌습니다. 다시 짚음이 필요합니다.\n" + "\n".join(lines) +
               f"\n무엇을 하면 되나: 사용자께 달라진 점을 쉬운 말로 알리고 「무엇을 넣나 · 망가지거나 남에게 보이면」 두 질문과 두 목록 짚기, 막는 것 · 하지 않는 것 · 생길 수 있는 일을 다시 한 뒤, "
               f"{FILE} 의 「{KEPT_SECTION}」 을 새 값으로 바꾸고 「{NOW_SECTION}」 칸을 지우고 「## 다시 짚음 N」(달라진 점 · 알린 말씀 · 다시 한 {' · '.join(REDO_LABELS)} 줄)을 적습니다. 그 전에는 개발 준비 관문이 지나가지 않습니다. 다시 짚은 뒤에는 같은 recheck 를 한 번 더 부르면 구상 요약 쓰임 칸의 새 기준이 남아 단계 옮김 · 저장 · 승인의 막힘이 풀립니다.")


def _stage_is_idea(project):
    from stage_guard import STAGES, STATE_FILE, current
    return os.path.exists(os.path.join(project, STATE_FILE)) and current(project) == STAGES[0]


GRADE_WORDS = re.compile(r"가벼움|보통|무거움")
CHOOSE = re.compile(r"고르|골라|선택|정해 주|정해주|할지|어느 쪽|어떤 걸로")
NEGATION = re.compile(r"않|없|아닙니다|하지 마|필요는|필요가")


def grade_choice(answer):
    """답에서 보안 수준의 기술 등급(가벼움 · 보통 · 무거움)을 고르게 하는 문장(부정문은 뺌) 목록(REQ-H03-58)."""
    found = []
    for s in re.split(r"(?<=[.!?？])\s+|\n", answer):
        if "보안" in answer and len(set(GRADE_WORDS.findall(s))) >= 2 and CHOOSE.search(s) and not NEGATION.search(s):
            found.append(s.strip())
    return found


# shortcut: 보안 수준을 보이는 답인지는 「보안 수준」 낱말과 세 모양 낱말(또는 구상 단계의 「어떻게 만들지」)로만 봄(다른 낱말로 보안을 설명한 답은 놓침 · 기록과 답의 항목은 이름이 답에 있는지로만 맞춰 뜻은 못 봄), 놓침이 실제로 나오면 낱말을 넓히거나 작은 AI 판정을 붙인다
def hook_reasons(answer, project, active=False):
    """답을 끝낼 때 되돌릴 까닭 글 목록(REQ-H03-58 · 62 · 63 · 64). 단계.json 이 있는 프로젝트의 답만 보고, 되돌려 다시 쓴 답은 다시 되돌리지 않는다."""
    from stage_guard import STATE_FILE
    if active or "보안 수준" not in answer or not os.path.exists(os.path.join(project, STATE_FILE)):
        return []
    reasons = []
    picked = grade_choice(answer)
    if picked:
        reasons.append("보안 수준의 기술 등급(가벼움 · 보통 · 무거움)을 사용자께 고르게 하고 있습니다. 보안 수준은 AI 가 정해서 「막는 것 · 하지 않는 것 · 생길 수 있는 일」로 보이고, "
                       "사용자는 기술이 아니라 생길 수 있는 일을 보고 괜찮은지만 판단합니다. 등급을 고르는 질문을 빼고 다시 쓰십시오: " + picked[0])
    shaped = any(label in answer for label in LEVEL_LABELS)
    if not (shaped or _stage_is_idea(project) and "어떻게 만들지" in answer):
        return reasons
    found = file_problems(project)
    if found:
        reasons.append(f"보안 수준을 보이기 전에 {FILE} 을 갖춰야 합니다: " + " / ".join(found[:5]))
        return reasons
    try:
        with open(os.path.join(project, FILE), encoding="utf-8-sig", errors="replace") as f:
            text = f.read().replace("\r\n", "\n")
    except OSError as _err:  # 위험 목록 파일이 없으면 여기서 더할 까닭이 없다(파일이 없다는 것은 위 검사가 따로 알린다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("risk_check:hook_reasons", _err, project)
        return reasons
    hit, no_hit = applicable(text)
    lacking = [label for label in LEVEL_LABELS if label not in answer]
    left_out = [n for n in hit if n not in answer]
    listed = sorted({n for n in no_hit for line in answer.splitlines() if n in line and "해당 없음" in line})
    notice = "목록" in answer and "잡히지" in answer
    todo = []
    if lacking:
        todo.append("보안 수준은 「막는 것 · 하지 않는 것 · 생길 수 있는 일」 모양으로 보입니다 — 빠진 모양: " + " · ".join(lacking))
    if left_out:
        todo.append("기록에서 「해당」인 위험 · 부담을 기본 보고(답)에서 말합니다 — 빠진 항목: " + " · ".join(left_out))
    if listed:
        todo.append("「해당 없음」인 항목은 기본 보고(답)에 늘어놓지 않고 기록에만 둡니다 — 답에 있는 항목: " + " · ".join(listed))
    if not notice:
        todo.append("정해 둔 목록(중요한 공통 위험 · 중요한 부담)에 없는 위험은 이 방법으로 잡히지 않는다는 것을 한 줄로 알립니다")
    if todo:
        reasons.append("보안 수준을 보이는 답이 기록(" + FILE + ")과 맞지 않습니다: " + " / ".join(todo) + " 고쳐 다시 씁니다.")
    return reasons
