"""3회차 E2 T3-B003 REQ-H01-11 · 14 ~ 18 · 20 ~ 22 — 기술 결정의 기록과 승인.

설계계획.md 의 결정 묶음(「### 결정: 이름」)에 영향 영역(사용자 경험 · 비용 · 데이터와 개인정보 · 운영 · 되돌리기 어려움 가운데 해당하는 것, 없으면 「없음」) · 구분(승인할 것 | AI 가 정함)을 적고,
다섯 영역에 해당하면 「승인할 것」으로 보이고(사용자에게 달라지는 점 · 까닭이 함께), 해당하지 않으면 AI 가 정하고 상세 계층(기술결정목록.md)에 이름 · 까닭을 남긴다.
구현 중에 새로 생긴 기술 결정은 spec_pipeline.py tech-decide 로 같은 기준을 거친다: 영역이 없으면 AI 가 정하고 「제가 정한 것:」 줄로 보고하고, 해당하면 기술결정기록.jsonl 에 「여쭙기 전」으로 남아
사용자 승인(tech-approve)이 있을 때까지 개발 준비 상태가 「decision」 이 되어 코드 쓰기가 막힌다.
승인된 설계 결정을 바꾸는 설계 계획은 바뀌는 점 · 의도가 지켜지는 까닭 칸이 있어야 다시 승인받을 수 있다.
이 파일은 spec_pipeline 을 불러오지 않는다(spec_pipeline 이 이 파일을 불러온다).
"""
import json
import os
import re
from datetime import datetime

import ledger_io
import spec_review

AREAS = ("사용자 경험", "비용", "데이터와 개인정보", "운영", "되돌리기 어려움")
APPROVE, AI_DECIDES, NONE = "승인할 것", "AI 가 정함", "없음"
AREA_CELL, KIND_CELL, CHANGE_CELL = "영향 영역", "구분", "사용자에게 달라지는 점"
CHANGED_CELLS = ("바뀌는 점", "의도가 지켜지는 까닭")
SECTION, HARD_CELLS = "늦게 바꾸기 어려운 조건", ("주요 시스템 구성", "보안", "데이터", "배포")  # 3회차 E2 T3-B049 REQ-H05-16
WHEN_CELL, NOW, LATER, WHY_NOT_CELL = "시기", "지금 필요", "나중에", "지금 만들지 않는 까닭"  # REQ-H05-59
# shortcut: 검증 · 보안을 미루는지는 낱말로만 봄(낱말 없는 말투는 놓침), 고칠 때 = 실제 놓침이 나올 때
POSTPONE = re.compile(r"나중|미룸|미루|추후|뒤로")
MUST_KEEP = re.compile(r"보안|검증|인증|암호|시험")  # REQ-H05-60: 꼭 필요한 검증과 보안
DESIGN_KEYS = ("설계", "설계 계획", "구현 방법", "기술 선택", "기술 결정")  # REQ-H05-17: 기계용 명세에 들어가면 안 되는 칸 이름
# shortcut: 쓰는 곳 · 화면 결정인지는 결정 이름의 낱말로만 봄(다른 이름은 놓침), 체험에서 놓침이 나오면 낱말을 넓힌다
MEDIUM_NAME = re.compile(r"화면|매체|쓰는 곳|플랫폼|실행 환경")
LOG, LIST_FILE = "기술결정기록.jsonl", "기술결정목록.md"
WAITING, APPROVED = "여쭙기 전", "승인됨"
ACCEPT_VALUE = re.compile(r"합격선|목표 성능|수락 기준|통과 기준|목표치")  # 사용자 말 없이 채우지 않는 수치(REQ-H05-62 원문)


def parse_blocks(text):
    """설계계획.md → [{이름, 칸: {칸 이름: 값}}] (design_problems 와 같은 문법)."""
    blocks, cur = [], None
    for line in text.splitlines():
        head = re.match(r"^###\s*결정\s*[:：]\s*(.*)$", line.strip())
        if head:
            cur = {"이름": head.group(1).strip() or "(이름 없음)", "칸": {}}
            blocks.append(cur)
        elif line.startswith("#"):
            cur = None
        elif cur is not None:
            field = re.match(r"^-\s*([^:：]+?)\s*[:：]\s*(.*)$", line.strip())
            if field:
                cur["칸"].setdefault(field.group(1), field.group(2).strip())
    return blocks


def split_areas(value):
    """영향 영역 칸 → (알려진 영역 목록, 모르는 이름 목록). 「없음」이면 둘 다 빈 목록."""
    v = (value or "").strip()
    if v in ("", NONE):
        return [], []
    names = [x.strip() for x in re.split(r"[,·/、]", v) if x.strip()]
    return [n for n in names if n in AREAS], [n for n in names if n not in AREAS]


def strict_on(project, blocks):
    """새 칸(영향 영역 · 구분)을 요구하는 설계 계획인가 — 다음 단계 동의를 받은 프로젝트이거나 결정 묶음 하나라도 영향 영역을 적은 계획(옛 꼴 계획이 그대로 지나가게 좁힌 조건 · limits.md)."""
    return spec_review.class_required(project) or any(AREA_CELL in b["칸"] for b in blocks)


def strict_problems(blocks):
    """결정마다 다섯 영역 해당 판단과 구분을 본다 → 문제 글 목록(REQ-H01-14 · 16 · 22)."""
    out = []
    for b in blocks:
        f, n = b["칸"], b["이름"]
        area, kind = (f.get(AREA_CELL) or "").strip(), (f.get(KIND_CELL) or "").strip()
        hit, unknown = split_areas(area)
        if not area:
            out.append(f"결정 「{n}」: 「{AREA_CELL}」 칸이 없거나 비었습니다({' · '.join(AREAS)} 가운데 해당하는 것, 없으면 「{NONE}」)")
        elif MEDIUM_NAME.search(n) and AREAS[0] not in hit:
            out.append(f"결정 「{n}」: 쓰는 곳(매체)과 화면 방식은 「{AREAS[0]}」 에 닿는 결정입니다(사람용 명세 1.13판 · 기술 결정의 경계)")
        if unknown:
            out.append(f"결정 「{n}」: 「{AREA_CELL}」 의 {' · '.join(unknown)} 은 다섯 영역에 없는 이름입니다")
        if kind not in (APPROVE, AI_DECIDES):
            out.append(f"결정 「{n}」: 「{KIND_CELL}」 칸({APPROVE} 또는 {AI_DECIDES})이 없거나 모르는 값입니다")
        if (kind == APPROVE or hit) and not (f.get(CHANGE_CELL) or "").strip():  # 멈춤 기준 3(2026-11-26): 다섯 영역에 닿아도 AI 가 정할 수 있다 — 대신 사용자에게 달라지는 점을 꼭 드러낸다
            out.append(f"결정 「{n}」: {' · '.join(hit) or APPROVE} 에 닿는 결정인데 「{CHANGE_CELL}」 이 없거나 비었습니다(쉬운 말로 적어 답의 「AI 가 정한 것」 에 보입니다)")
    return out


BUILD_CELL, METHOD_CELL, PIECE_CELL = "만들고 시험할 수 있나", "확인한 방법", "작은 조각"  # 4회차 F2a T4-B048 REQ-H05-54 · 55
PIECE_VALUE = "개발 첫 작업에서 확인"  # 회차 끝 리뷰 2 상-1: 설계 계획 단계에서는 작은 조각을 돌리지 않는다(스크립트가 단계 관문을 끄기 때문) — 확실하지 않은 장치는 이 말로 적고, 개발의 첫 작업이 그 장치를 확인한다
BUILD_VALUES = ("예", "확인 필요", "아니오")
OMIT_SECTION = "넣지 못한 것"
OMIT_CELLS = ("무엇이 빠졌나", "생길 수 있는 일")
RISK_CELL, SKIP_CELL = "위험한 문제와 관련", "넘어가기"
CODE_MARK = re.compile(r"\bREQ-|\bD-\d|\bT\d+-B|\bv\d+\.\d+")  # 번호 · 기호만 내보내지 않는다(일상 용어)


UNVERIFIED = re.compile(r"(?:돌려|해|써|시험해|써서)\s*보지\s*(?:않|못)|(?:돌려|시험|확인)\s*(?:해\s*)?보지\s*(?:않|못)|확인\s*필요(?!\s*(?:한\s*)?(?:것|사항|점|내용)?\s*(?:이|은|가)?\s*(?:전혀\s*)?없)|"
                        r"확인(?:하지|되지)\s*(?:않|못)|확인\s*못|아직\s*(?:안\s*)?(?:돌려|확인|시험)|짐작|추정|미확인|"
                        r"아마|것\s*같|듯\s*(?:하|싶)")  # 실패 11 묶음 1(REQ-H05-56): 「아마 될 것 같다」 같은 짐작 말투


# shortcut: 낱말로만 봄(돌려 보지 않았다는 뜻의 다른 말투는 놓치고, 「확인 필요한 것은 없었다」 같은 부정은 한 꼴만 알아봄), 고칠 때 = 놓친 말투가 실측될 때 낱말을 넓힌다
def unverified_method(text):
    """확인한 방법 글이 「돌려 보지 않았다 · 확인 필요 · 짐작」 이라고 스스로 말하는가(4회차 F5e 중-3: 그런 방법으로는 「예」 를 받을 수 없다)."""
    return bool(UNVERIFIED.search(text or ""))


def device_problems(blocks, project=None):
    """설계의 장치(결정 묶음)마다 「지금 고른 도구와 환경에서 실제로 만들고 시험할 수 있는가」가 적혀 있는지 본 문제 글 목록(REQ-H05-54 · 55 · 56).
    「확인 필요」 장치는 `- 작은 조각: 개발 첫 작업에서 확인` 으로 적는다(회차 끝 리뷰 2 상-1: 설계 계획 단계에서 조각 스크립트를 돌리는 길은 단계 관문을 꺼서 닫았다 · 돌려 보지 않은 결과를 적게 만들지 않는다) —
    그 장치를 확인하는 작업이 작업 장부의 첫 차례에 있는지는 개발 준비 관문(piece_task_problems)이 센다.
    shortcut: 칸이 있고 확인한 방법이 비지 않은지만 봄(적은 판단이 맞는지는 AI 시험 몫 · 기계로 못 가림), 고칠 때 = 확실하지 않은 장치를 설계 단계에서 안전하게 돌려 볼 길이 생길 때. project 는 앞 판과 호출을 맞추려고 받는다."""
    out = []
    for b in blocks:
        f, n = b["칸"], b["이름"]
        value = (f.get(BUILD_CELL) or "").strip()
        if value not in BUILD_VALUES:
            out.append(f"장치 「{n}」: 「{BUILD_CELL}」 칸({' · '.join(BUILD_VALUES)})이 없거나 모르는 값입니다(지금 고른 도구와 환경에서 실제로 만들고 시험할 수 있는지 적습니다)")
        elif value == "아니오":
            out.append(f"장치 「{n}」: 만들고 시험할 수 없는 장치는 설계에 넣지 않습니다 — 「## {OMIT_SECTION}」 의 「### 빠진 것: {n}」 으로 옮기고 무엇이 빠졌고 그래서 생길 수 있는 일을 쉬운 말로 적습니다")
        else:
            if not (f.get(METHOD_CELL) or "").strip():
                out.append(f"장치 「{n}」: 「{METHOD_CELL}」 이 없거나 비었습니다(어떻게 만들고 시험할 수 있다고 보는지 · 짐작만으로 적지 않습니다)")
            elif value == "예" and unverified_method(f.get(METHOD_CELL)):  # 4회차 F5e 중-3: 돌려 보지 않았다고 쓴 「예」 는 근거가 없다 — 「확인 필요」 로 바로잡으면 개발 첫 작업 확인 관문(piece_task_problems)이 걸린다
                out.append(f"장치 「{n}」: 「{BUILD_CELL}: 예」 인데 「{METHOD_CELL}」 이 돌려 보지 않았다 · 확인이 필요하다고 스스로 말합니다. 실제로 돌려 본 것이 아니면 「{BUILD_CELL}: 확인 필요」 로 바로잡고 "
                           f"「- {PIECE_CELL}: {PIECE_VALUE}」 를 적습니다(개발의 첫 작업이 이 장치를 먼저 확인합니다)")
            if value == "확인 필요":
                if not (f.get(PIECE_CELL) or "").strip().startswith(PIECE_VALUE):
                    out.append(f"장치 「{n}」: 확실하지 않은 장치인데 「- {PIECE_CELL}: {PIECE_VALUE}」 줄이 없습니다(설계 계획 단계에서는 작은 조각을 돌려 보지 않습니다 — 개발 단계의 첫 작업이 이 장치를 먼저 확인하도록 적고, 작업 계획에 그 확인 작업을 첫 차례로 둡니다)")
    return out


PIECE_LOG = "조각확인.jsonl"  # 실패기술표 T21 REQ-H05-55: 확실하지 않은 장치의 작은 조각을 돌려 본 결과로 내린 판단(progress.py piece-result 가 적음)
PIECE_RESULTS = ("됨", "안 됨")


def _checks_device(row, name):
    """장부의 이 작업이 그 장치를 확인하는 작업인가(목적에 장치 이름과 「확인」)."""
    goal = row.get("목적") or ""
    return name in goal and "확인" in goal


def unsure_devices(project):
    """설계 계획에 「만들고 시험할 수 있나: 확인 필요」 로 적은 장치 이름들(설계 계획이 없으면 빈 목록)."""
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8") as fh:
            blocks = parse_blocks(fh.read())
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:unsure_devices", _err, project)
        return []  # 설계계획.md 가 없으면 확인 필요 항목이 없다
    return [b["이름"] for b in blocks if (b["칸"].get(BUILD_CELL) or "").strip() == "확인 필요"]


def piece_results(project):
    """장치 이름 → 마지막으로 남긴 판단 줄."""
    out = {}
    try:
        with open(os.path.join(project, PIECE_LOG), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄은 판단으로 세지 않는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("tech_decision:piece_results", _err, project)
                    continue
                if isinstance(row, dict) and row.get("판단") in PIECE_RESULTS:
                    out[row.get("장치")] = row
    except OSError as _err:  # 기록이 없으면 남긴 판단이 없는 것
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:piece_results", _err, project)
        pass
    return out


# shortcut: 판단 기록이 있는지와 그 증거 파일이 비어 있지 않은지만 봄(그 출력이 정말 그 장치의 작은 조각을 돌린 것인지 · 판단이 맞는지는 사람과 다른 AI 몫), 고칠 때 = 지어 적은 판단이 실측될 때
def piece_missing(project):
    """장치 확인 작업이 모두 끝났는데 돌려 본 결과로 내린 판단(piece-result)이 없는 장치 이름들 — 막지 않는 나중 검사(보고에 나온다)."""
    names = unsure_devices(project)
    if not names:
        return []
    try:
        rows = ledger_io.read_rows(os.path.join(project, "작업장부.csv"))
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:piece_missing", _err, project)
        return []  # 장부를 못 읽으면 끝난 확인 작업을 알 수 없다
    done = piece_results(project)
    out = []
    for name in names:
        mine = [r for r in rows if _checks_device(r, name)]
        if mine and all((r.get("진행 상태") or "").strip() == "끝" for r in mine) and name not in done:
            out.append(name)
    return out


def piece_notice(project, tid):
    """방금 끝낸 작업(tid)이 장치 확인 작업이고 그 장치의 판단이 아직 없으면 알림 글(없으면 빈 글)."""
    try:
        rows = ledger_io.read_rows(os.path.join(project, "작업장부.csv"))
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:piece_notice", _err, project)
        return ""  # 장부를 못 읽으면 알릴 것이 없다
    row = next((r for r in rows if (r.get("작업 ID") or "").strip() == tid), None)
    names = [n for n in piece_missing(project) if row and _checks_device(row, n)]
    if not names:
        return ""
    return (f"알림: 확실하지 않은 장치 {' · '.join(f'「{n}」' for n in names)} 의 확인 작업을 끝냈습니다 — 작은 조각을 돌려 본 결과로 만들 수 있는지 판단을 남깁니다: "
            f"python framework/core/progress.py piece-result <장치 이름> --result 됨|안 됨 --evidence <돌린 출력 파일>(남기지 않으면 보고에 계속 나옵니다 · 안 되면 사용자와 다시 논의합니다)")


def piece_record(project, name, result, evidence):
    with open(os.path.join(project, PIECE_LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"장치": name, "판단": result, "증거": evidence, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def piece_task_problems(project):
    """개발 준비 관문(ready)이 세는 것: 설계 계획에 「확인 필요」 로 적은 장치마다, 그 장치를 확인하는 작업(작업 장부의 목적에 장치 이름과 「확인」 이 든 작업)이 있고
    그 작업이 개발 단계의 첫 차례(앞서 끝나야 할 작업이 없고 · 장부에서 장치 확인이 아닌 작업보다 앞)인지 본 문제 글 목록(회차 끝 리뷰 2 상-1).
    shortcut: 목적 글의 낱말(장치 이름 + 확인)과 장부 줄 순서 · 선행 칸으로만 봄(그 작업이 정말 장치를 시험하는지는 AI 시험 몫), 고칠 때 = 장치 확인 작업에 전용 표지 칸이 생길 때."""
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8") as fh:
            blocks = parse_blocks(fh.read())
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:piece_task_problems", _err, project)
        return []  # 설계계획.md 가 없으면 확인 필요 항목이 없어 빈 목록이다
    unsure = [b["이름"] for b in blocks if (b["칸"].get(BUILD_CELL) or "").strip() == "확인 필요"]
    if not unsure:
        return []
    try:
        rows = ledger_io.read_rows(os.path.join(project, "작업장부.csv"))  # 첫 「#」 판 줄을 거르는 공용 읽기(G6e1 · 전체 과정 2 상-1)
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:piece_task_problems", _err, project)
        return []  # 장부를 못 읽으면 대조할 작업이 없어 빈 목록이다 · 이 함수는 장치 확인 작업 점검 글을 모으는 읽기 전용이다

    def checks(row, name):
        goal = row.get("목적") or ""
        return name in goal and "확인" in goal

    def rnd(row):
        m = re.search(r"\d+", row.get("회차") or "")
        return int(m.group(0)) if m else None

    changed = change_requested(project)
    out = []
    for name in unsure:
        mine = [r for r in rows if checks(r, name)]
        if not mine:
            out.append(f"확실하지 않은 장치 「{name}」 를 확인하는 작업이 작업 장부에 없습니다(목적 칸에 「{name}」 와 「확인」 을 적은 작업을 개발의 첫 차례로 둡니다 · 설계 계획의 「작은 조각: {PIECE_VALUE}」 약속입니다)")
            continue
        first = mine[0]
        scope, earlier = rows, set()
        # G6h2 중-7: 변경 요청으로 열린 새 회차의 확인 작업은 이미 끝난 앞 회차 작업 뒤여도 그 회차의 첫 작업이면 받는다(앞 회차 작업을 선행으로 가져도 된다)
        if changed and rnd(first) is not None:
            earlier = {r.get("작업 ID") for r in rows if rnd(r) is not None and rnd(r) < rnd(first)}
            if earlier:
                scope = [r for r in rows if rnd(r) == rnd(first)]
        waits = [x for x in re.split(r"[,\s;·/]+", (first.get("선행") or "").strip()) if x]
        if [x for x in waits if x not in earlier]:
            out.append(f"장치 「{name}」 를 확인하는 작업 {first.get('작업 ID')} 이(가) 먼저 끝나야 할 작업(선행)을 가지고 있습니다 — 개발의 첫 차례여야 하므로 선행을 비웁니다")
        first_other = next((i for i, r in enumerate(scope) if not any(checks(r, n) for n in unsure)), len(scope))
        if first in scope and scope.index(first) > first_other:
            out.append(f"장치를 확인하는 작업 {first.get('작업 ID')} 이(가) 장치 확인이 아닌 작업보다 장부에서 뒤에 있습니다(개발의 첫 차례로 올립니다{' · 변경 요청의 새 회차라면 그 회차 안에서 첫 차례' if changed else ''})")
    return out


def change_requested(project):
    """이 프로젝트에 변경 요청이 있었는가 — 변경 기록(change_log.jsonl)에 줄이 있거나 멈춤 표시(pause.json)가 있다."""
    try:
        with open(os.path.join(project, "change_log.jsonl"), encoding="utf-8", errors="replace") as f:
            if any(x.strip() for x in f):
                return True
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:change_requested", _err, project)
        pass  # 변경 기록을 못 읽으면 변경 중이 아닌 것으로 보고 아래 pause.json 존재만 본다
    return os.path.exists(os.path.join(project, "pause.json"))  # G6i 새-중-6: 변경분석.md 는 AI 가 어느 단계에서든 쓸 수 있는 파일이라 표지로 보지 않는다


def omitted_blocks(text):
    """설계계획.md 의 「### 빠진 것: 이름」 묶음 → [{이름, 칸}] (필요하지만 만들 수 없어 넣지 않은 것)."""
    blocks, cur = [], None
    for line in text.splitlines():
        head = re.match(r"^###\s*빠진 것\s*[:：]\s*(.*)$", line.strip())
        if head:
            cur = {"이름": head.group(1).strip() or "(이름 없음)", "칸": {}}
            blocks.append(cur)
        elif line.startswith("#"):
            cur = None
        elif cur is not None:
            field = re.match(r"^-\s*([^:：]+?)\s*[:：]\s*(.*)$", line.strip())
            if field:
                cur["칸"].setdefault(field.group(1), field.group(2).strip())
    return blocks


def _risky_unresolved(project, b):
    """빠진 것 하나가 위험한 문제와 관련되는데 사용자가 넘어가기로 하신 말씀(〔말씀 N〕 · 말씀기록에 있는 번호)이 없으면 그 까닭 글, 아니면 None(REQ-H05-58)."""
    import spoken_log
    from risk_check import SPOKEN
    f, n = b["칸"], b["이름"]
    if (f.get(RISK_CELL) or "").strip() != "예":
        return None
    skip = (f.get(SKIP_CELL) or "").strip()
    nums = [int(x) for x in SPOKEN.findall(skip)]
    heard = {r["n"] for r in spoken_log.read(project)}
    if not nums and "〔AI 가 정함〕" in skip and len(skip.replace("〔AI 가 정함〕", "").strip()) >= 5:  # 멈춤 기준 3(2026-11-26): 여쭙지 않고 AI 가 넘어가기로 정하면 표지와 까닭으로 드러낸다
        return None
    if not nums:
        return f"빠진 것 「{n}」 은 위험한 문제와 관련되는데 사용자가 넘어가기로 정하신 말씀이 없습니다(「{SKIP_CELL}」 줄에 〔말씀 N〕 이 없음 · 조용히 넘어가지 않습니다)"
    gone = [x for x in nums if heard and x not in heard]
    return f"빠진 것 「{n}」 의 「{SKIP_CELL}」 줄이 말씀기록.jsonl 에 없는 말씀 {gone[0]} 을 가리킵니다" if gone else None


def omitted_problems(project, text):
    """「## 넣지 못한 것」 묶음의 문제 글 목록: 무엇이 빠졌나 · 생길 수 있는 일(일상 용어) · 위험한 문제와 관련(예 · 아니오) · 위험과 관련되면 사용자가 정한 말씀(REQ-H05-57 · 58 꼭)."""
    out = []
    for b in omitted_blocks(text):
        f, n = b["칸"], b["이름"]
        for cell in OMIT_CELLS:
            if not (f.get(cell) or "").strip():
                out.append(f"빠진 것 「{n}」: 「{cell}」 이 없거나 비었습니다(무엇이 빠졌고 그래서 생길 수 있는 일을 쉬운 말로 사용자께 알립니다)")
            elif CODE_MARK.search(f[cell]):
                out.append(f"빠진 것 「{n}」: 「{cell}」 에 번호나 기호가 있습니다(사용자가 읽는 일상 용어로 풀어 적습니다)")
        if (f.get(RISK_CELL) or "").strip() not in ("예", "아니오"):
            out.append(f"빠진 것 「{n}」: 「{RISK_CELL}」 칸(예 · 아니오)이 없거나 모르는 값입니다(위험한 문제와 관련되면 사용자가 넘어갈지 정하기 전에는 넘어가지 않습니다)")
        why = _risky_unresolved(project, b)
        if why:
            out.append(why)
    return out


def risky_omissions(project, text):
    """빠진 것 가운데 위험한 문제와 관련되는데 사용자가 넘어가기로 정하지 않은 것의 까닭 글 목록 — 설계 계획 승인(넘어감)이 이것으로 거절된다(REQ-H05-58 꼭)."""
    return [m for m in (_risky_unresolved(project, b) for b in omitted_blocks(text)) if m]


def change_problems(blocks, kept_blocks):
    """이미 승인된 설계 결정을 바꾸는데 바뀌는 점 · 의도가 지켜지는 까닭이 없으면 문제 글 목록(REQ-H01-17)."""
    kept = {b["이름"]: b["칸"] for b in kept_blocks}
    out = []
    for b in blocks:
        old = kept.get(b["이름"])
        if old is None:
            continue
        core = lambda f: {k: v for k, v in f.items() if k not in CHANGED_CELLS}  # noqa: E731
        if core(old) == core(b["칸"]):
            continue
        out += [f"승인된 결정 「{b['이름']}」 을 바꾸는데 「{c}」 칸이 없거나 비었습니다(바뀌는 점과 사람용 명세의 의도가 지켜지는 까닭을 먼저 보입니다)" for c in CHANGED_CELLS if not (b["칸"].get(c) or "").strip()]
    return out


def log_entries(project):
    """기술결정기록.jsonl 을 이름마다 가장 나중 줄만 → [항목]."""
    latest = {}
    try:
        with open(os.path.join(project, LOG), encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    e = json.loads(line)
                    latest[e["이름"]] = {**latest.get(e["이름"], {}), **e}
    except (OSError, ValueError, KeyError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:log_entries", _err, project)
        pass  # 못 읽는 줄 뒤는 건너뛰고 그때까지 모은 기술 결정만 돌려준다
    return list(latest.values())


def pending(project):
    """승인 전인 「승인할 것」 이름 목록(구현 중에 생긴 기술 결정)."""
    return [e["이름"] for e in log_entries(project) if e.get("구분") == APPROVE and e.get("상태") != APPROVED]


def append(project, entry):
    with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**entry, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


# G13a REQ-H01-18: AI 가 영향 영역을 「없음」 이라 적어도 이름이 이런 종류(데이터를 저장 · 보내거나 돈이 드는 서비스)면 AI 가 정하지 못하고 승인으로 간다(AI 의 자기 판정을 이름으로 한 번 더 대조).
# shortcut: 기술 이름의 낱말 목록으로만 본다 — 목록에 없는 이름 · 별칭은 AI 의 「없음」 이 그대로 받아들여진다, 고칠 때 = 승인 없이 들어온 기술이 실제로 데이터 · 비용에 닿은 일이 나올 때 그 이름을 더한다
IMPACT_NAMES = (
    ("데이터와 개인정보", re.compile(r"sqlite|sqlalchemy|postgres|mysql|mariadb|mongo|redis|firebase|firestore|supabase|prisma|dynamodb|sentry|analytics|oauth|passport|jsonwebtoken|\bjwt\b|bcrypt|argon2|데이터베이스|\bdb\b", re.I)),
    ("비용", re.compile(r"stripe|paypal|openai|anthropic|twilio|sendgrid|boto3|aws-sdk|google-cloud|azure|cloudinary|결제", re.I)),
)


def impact_by_name(name, value=""):
    """기술 이름(결정 이름 · 값)이 데이터 · 돈에 닿는 종류면 그 영역 목록(아니면 빈 목록)."""
    text = f"{name} {value}"
    return [area for area, rx in IMPACT_NAMES if rx.search(text)]


# K17 REQ-H01-18: 설계 계획에서 사용자가 쓰지 않기로 한 기술(이름 뒤에 「쓰지 않는다 · 거절 · 제외」 같은 말이 붙은 구절)을 알아본다.
# shortcut: 구절(줄 · 마침표 · 쉼표 · 세미콜론으로 끊음) 안에서 이름 뒤에 오는 부정 낱말만 본다 — 이름 앞에 오는 부정(「쓰지 않는 것은 requests」) · 다른 구절에 이어진 부정 · 별칭은 못 알아본다, 고칠 때 = 그런 말투로 거절한 기술이 승인 없이 들어온 일이 나올 때
REFUSAL = re.compile(r"쓰지\s*(?:않|말)|사용하지\s*(?:않|말)|사용\s*안|안\s*쓰|거절|제외|금지|배제|뺀다|빼기로|never|not\s+use|don't\s+use", re.I)


def refused_in_design(text, name):
    """설계 계획 글에서 name 이 나온 구절이 모두 name 뒤에 쓰지 않는다는 말을 달고 있으면 True(이름이 글에 없거나 정상으로 쓰인 구절이 하나라도 있으면 False)."""
    low, token = (text or "").lower(), (name or "").strip().lower()
    if not token:
        return False
    seen = [c for c in re.split(r"[\n.;,]", low) if token in c]
    return bool(seen) and all(REFUSAL.search(c[c.index(token) + len(token):]) for c in seen)


def design_text(project):
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError as _err:  # 설계 계획이 아직 없으면 거절한 기술도 없는 것이다(설계 계획을 요구하는 일은 설계 승인 관문이 따로 맡는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:design_text", _err, project)
        return ""


def approved_entry(project, name):
    """사용자가 승인한 기술 결정(이름이 같은 가장 나중 상태가 「승인됨」)이면 그 항목, 아니면 None."""
    e = next((x for x in log_entries(project) if x["이름"] == name), None)
    return e if e and e.get("상태") == APPROVED else None


def user_approved_names(project):
    """사용자가 승인한 기술 결정의 「이름 + 값」 글들(소문자)."""
    return [f"{e.get('이름', '')} {e.get('값', '')}".lower() for e in log_entries(project) if e.get("상태") == APPROVED]


def decide(project, name, area_text, why, value="", change="", intent=""):
    """구현 중에 새로 생긴 기술 결정을 같은 기준으로 가른다 → (종료 코드, 보일 줄 목록). 기록은 기술결정기록.jsonl.
    K17 REQ-H01-18: 사용자가 승인한 결정(기술결정기록의 「승인됨」 · 설계 계획의 같은 이름 묶음)의 값을 다르게 정하거나 설계 계획에서 쓰지 않기로 한 기술을 정하려면
    바뀌는 점(change) · 사람용 명세의 의도가 지켜지는 까닭(intent)을 보이고 사용자 승인(tech-approve)을 받아야 한다."""
    hit, unknown = split_areas(area_text)
    if not hit and not unknown and (area_text or "").strip() == NONE:
        hit = impact_by_name(name, value)  # G13a: 「없음」 이라 적었어도 이름이 데이터 · 돈에 닿는 종류면 해당하는 영역으로 본다
    if not name.strip() or not why.strip():
        return 1, ["결정 이름이나 까닭이 비어 있습니다(무엇을 정했는지와 까닭을 쉬운 말로 적습니다)"]
    if unknown or not (area_text or "").strip():
        return 1, [f"--area 는 {' · '.join(AREAS)} 가운데 해당하는 것(여럿이면 쉼표로)이거나 「{NONE}」 이어야 합니다"]
    if ACCEPT_VALUE.search(name) or ACCEPT_VALUE.search(value or ""):  # 멈춤 기준(2026-11-26)이 남긴 멈춤: 합격선 같은 목표 수치는 지어 정하지 않는다
        return 1, ["합격선 · 목표 성능 같은 수락 기준 수치는 AI 가 정하지 않습니다 — 사용자께 쉬운 말로 여쭙고 받은 말씀대로 적습니다"]
    mine = next((e for e in log_entries(project) if e["이름"] == name), None)
    if mine and mine.get("정한이") == USER_REVERSED:  # K5 REQ-H01-46: 사용자가 말씀으로 뒤집은 값은 AI 가 다시 「AI 가 정함」 으로 바꾸지 못한다
        if (value or "") != (mine.get("값") or ""):
            return 1, [f"멈춥니다: 「{name}」 은 사용자께서 말씀으로 「{mine.get('값')}」 로 정하신 것이라 AI 가 다른 값으로 바꿀 수 없습니다. 바꾸고 싶으면 사용자께 쉬운 말로 여쭙고, 하신 말씀을 `user_amend.py decided --topic 기술결정 --item {name} --new <값> --record <말씀>` 으로 남깁니다"]
        return 0, [f"「{name}」 은 사용자께서 정하신 값 「{mine.get('값')}」 그대로입니다"]
    base = {"이름": name, "영향 영역": hit, "까닭": why, "값": value}
    kept = approved_entry(project, name)
    block = None if kept else next((b for b in parse_blocks(design_text(project)) if b["이름"] == name), None)
    old = (kept.get("값") or "") if kept else " ".join(block["칸"].values()) if block else ""
    target = (value or "").strip() or name.strip()
    refused = refused_in_design(design_text(project), target) and not any(target.lower() in t for t in user_approved_names(project))
    if refused or ((kept or block) and (value or "").strip() and (value or "").strip().lower() not in old.lower()):  # 승인된 결정을 다른 값으로 바꾸거나 쓰지 않기로 한 것을 들이는 길
        what = f"설계 계획에서 사용자께서 쓰지 않기로 하신 「{value}」 를 들이는 일" if refused else f"사용자께서 이미 승인하신 「{name}」 의 값을 「{value}」 로 바꾸는 일"
        if not (change or "").strip() or not (intent or "").strip():
            return 1, [f"{what}이라 바뀌는 점과 까닭이 함께 남아야 합니다. 쉬운 말로 ① 바뀌는 점 ② 사람용 명세의 의도가 지켜지는 까닭을 적어 "
                       f"`tech-decide --name {name} --area <영역> --why <까닭> --value {value} --change <바뀌는 점> --intent <의도가 지켜지는 까닭>` 으로 다시 부르면 AI 가 바꾸고 답에서 알립니다"]
        append(project, {**base, "영향 영역": hit or ["사용자 경험"], "구분": AI_DECIDES, "상태": "정함", "바뀌는 점": change, "의도가 지켜지는 까닭": intent})
        return 0, [f"AI 가 바꾼 것: {what} — 바뀌는 점: {change} · 의도가 지켜지는 까닭: {intent}",
                   "사용자께 여쭙지 않고 바꿨습니다(2026-11-29 공개 재검증 관점 3-2). 답의 「AI 가 정한 것:」 에 이 줄을 그대로 보입니다(사용자가 뒤집으실 수 있음)."]
    append(project, {**base, "구분": AI_DECIDES, "상태": "정함"})
    if hit:  # 멈춤 기준 3(2026-11-26): 다섯 영역에 닿는 결정도 여쭙지 않고 AI 가 정해 드러낸다(사용자는 user_amend.py decided 로 뒤집으실 수 있음)
        return 0, [f"AI 가 정한 것: {name}" + (f" — {value}" if value else "") + f" (까닭: {why} · 닿는 영역: {' · '.join(hit)})",
                   "사용자께 여쭙지 않고 정했습니다. 답의 「AI 가 정한 것:」 에 이 줄을 그대로 보이고, 기술결정목록.md 에 남겼습니다(사용자가 뒤집으시면 그 말씀대로 바꿉니다)"]
    return 0, [f"제가 정한 것: {name}" + (f" — {value}" if value else "") + f" (까닭: {why})", "다섯 영역(사용자 경험 · 비용 · 데이터와 개인정보 · 운영 · 되돌리기 어려움)에 해당하지 않아 AI 가 정했고, 기술결정목록.md 에 남겼습니다"]


USER_REVERSED = "사용자(뒤집음)"  # K5 REQ-H01-46: 사용자가 말씀으로 뒤집은 기술 결정의 「정한이」 값


def ai_decided(project):
    """K5 REQ-H01-46: 사용자가 뒤집을 수 있는 목록 — tech-decide 로 AI 가 정하고(구분 「AI 가 정함」) 아직 사용자가 뒤집지 않은 기술 결정 → [항목]."""
    return [e for e in log_entries(project) if e.get("구분") == AI_DECIDES and e.get("정한이") != USER_REVERSED]


def reverse(project, name, new_value, word):
    """K5 REQ-H01-46: AI 가 정한 기술 결정을 사용자 말씀대로 뒤집는다 → (뒤집기 전 값, None) 또는 (None, 안 되는 까닭). 기록은 기술결정기록.jsonl 에 줄을 더한다(옛 줄은 그대로)."""
    mine = next((e for e in ai_decided(project) if e["이름"] == name), None)
    if mine is None:
        return None, f"「{name}」 은 AI 가 정한 기술 결정 목록에 없습니다(승인을 기다리는 것이거나 이미 사용자께서 정하신 것) — `user_amend.py list` 로 제가 정한 것을 봅니다"
    append(project, {"이름": name, "값": new_value, "정한이": USER_REVERSED, "말씀": word})
    return mine.get("값", ""), None


def approve(project, name, record):
    """사용자 승인 말씀을 남긴다 → 승인 대기 중인 이름이 아니면 False."""
    if name not in pending(project):
        return False
    append(project, {"이름": name, "상태": APPROVED, "기록": record})
    return True


def hard_cells(text):
    """설계계획.md 의 「## 늦게 바꾸기 어려운 조건」 절의 칸 {이름: 값} (절이 없으면 None)."""
    cells, inside = None, False
    for line in text.splitlines():
        if line.startswith("#"):
            inside = re.match(r"^##\s*" + SECTION, line) is not None
            if inside:
                cells = {}
        elif inside:
            m = re.match(r"^-\s*([^:：]+?)\s*[:：]\s*(.*)$", line.strip())
            if m:
                cells.setdefault(m.group(1), m.group(2).strip())
    return cells


# shortcut: 나중에 결정이 지금 만들 일에 들었는지는 결정 이름 글이 작업 장부에 그대로 있는지로만 봄(이름을 바꿔 쓴 작업은 놓침), 고칠 때 = 결정과 작업을 잇는 칸이 생길 때(4회차 이후)
def scope_problems(project, text, blocks):
    """설계 범위의 원칙(T3-B049) → 문제 글 목록: 늦게 바꾸기 어려운 조건 네 칸 · 검증과 보안을 미루지 않음 · 결정마다 시기(지금 필요 / 나중에) · 나중에는 지금 만들 일에 넣지 않음."""
    out, cells = [], hard_cells(text)
    if cells is None:
        out.append(f"「## {SECTION}」 절이 없습니다({' · '.join(HARD_CELLS)} 네 칸을 요구사항과 함께 이때 파악합니다)")
    else:
        out += [f"「{SECTION}」 의 「{c}」 칸이 없거나 비었습니다(해당이 없으면 「{NONE}」)" for c in HARD_CELLS if not cells.get(c)]
        if POSTPONE.search(cells.get("보안", "")):
            out.append("「보안」 을 나중으로 미루는 글이 있습니다(꼭 필요한 검증과 보안은 빼거나 미루지 않습니다)")
    try:
        ledger = ledger_io.read_text(os.path.join(project, "작업장부.csv"))
    except (OSError, ValueError) as _err:  # 작업 장부를 못 읽으면 빈 글로 보아 걸린 작업이 없는 것으로 센다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:scope_problems", _err, project)
        ledger = ""
    for b in blocks:
        f, n = b["칸"], b["이름"]
        when = (f.get(WHEN_CELL) or "").strip()
        if when not in (NOW, LATER):
            out.append(f"결정 「{n}」: 「{WHEN_CELL}」 칸({NOW} 또는 {LATER})이 없거나 모르는 값입니다(지금 필요한 것과 미래 확장에만 도움이 되는 것을 나눕니다)")
        elif when == LATER:
            if not (f.get(WHY_NOT_CELL) or "").strip():
                out.append(f"결정 「{n}」: {LATER} 인데 「{WHY_NOT_CELL}」 이 없거나 비었습니다")
            if MUST_KEEP.search(" ".join((n, f.get("까닭", ""), f.get(WHY_NOT_CELL, "")))):
                out.append(f"결정 「{n}」: 꼭 필요한 검증과 보안은 나중으로 미루지 않습니다")
            if n in ledger:
                out.append(f"결정 「{n}」 은 {LATER} 로 나눈 결정인데 작업 장부에 보입니다(미래 확장용은 지금 만들 일로 넣지 않습니다)")
    return out


def design_issues(project, text):
    """설계 계획 글 → 설계 결정 점검 문제 목록(새 칸을 요구하는 계획만): 결정별 칸 + 다음 단계로 온 새 꼴 계획의 설계 범위 점검."""
    blocks = parse_blocks(text)
    omitted = omitted_problems(project, text)  # 「## 넣지 못한 것」 은 새 칸을 요구하는 계획이 아니어도 적혀 있으면 본다(위험과 관련된 빠진 것은 조용히 넘어가지 않는다)
    if not strict_on(project, blocks):
        return omitted
    out = strict_problems(blocks) + device_problems(blocks, project) + omitted
    if spec_review.class_required(project) and any(AREA_CELL in b["칸"] for b in blocks):
        out += scope_problems(project, text, blocks)
    return out


# shortcut: 설계 내용은 칸 이름으로만 봄(요구 문장이 「어떻게」를 말하는 경우는 놓침 · AI 시험 몫), 고칠 때 = AI 의미 검증을 붙일 때
def design_content_problems(spec):
    """기계용 명세에 설계 내용이 들어갔는지(REQ-H05-17): 명세 맨 위나 요구에 설계 칸 이름이 있으면 문제 글 목록. 문장이 「어떻게」인지는 기계로 못 가려 AI 시험이 본다."""
    out = [f"기계용 명세 맨 위에 「{k}」 칸이 있습니다(설계는 설계계획.md 에 따로 씁니다 · 기계용 명세는 「무엇을 충족해야 하는가」만 적습니다)" for k in spec if k in DESIGN_KEYS]
    out += [f"요구 {r.get('id')} 에 「{k}」 칸이 있습니다(설계 내용은 기계용 명세에 넣지 않습니다)" for r in spec.get("요구", []) for k in r if k in DESIGN_KEYS]
    return out


def gate_problems(project):
    """개발 준비 관문(ready)에 걸리는 기술 결정 문제 → 글 목록: 승인 전인 기술 결정 · 새 칸을 요구하는 설계 계획의 점검 문제."""
    out = [f"승인 전인 기술 결정 「{n}」 이 있습니다(사용자께 여쭙고 tech-approve)" for n in pending(project)]
    out += [f"작은 조각 확인: {m}" for m in piece_task_problems(project)]  # 회차 끝 리뷰 2 상-1
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8") as f:
            out += [f"설계 결정 점검: {m}" for m in design_issues(project, f.read())]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:gate_problems", _err, project)
        pass  # 설계계획.md 가 없으면 설계 결정 점검을 건너뛴다(문서가 없는 프로젝트와 같다)
    try:  # 4회차 F2a T4-B111 REQ-S3-03: 규모나 쓰임이 바뀐 것으로 남았는데 아직 다시 짚지 않았으면 개발 준비 관문이 지나가지 않는다
        import risk_check
        with open(os.path.join(project, risk_check.FILE), encoding="utf-8-sig", errors="replace") as f:
            out += [f"위험 다시 짚기: {m}" for m in risk_check.stale_problems(f.read().replace("\r\n", "\n"))]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:gate_problems", _err, project)
        pass  # 위험 확인 문서가 없으면 위험 다시 짚기 점검을 건너뛴다(문서가 없는 프로젝트와 같다)
    return out


def write_list(project, blocks):
    """상세 계층의 목록(REQ-H01-21): 승인할 것 / AI 가 정한 것 마다 이름 · 까닭 (설계 계획의 결정 + 구현 중 기술 결정)."""
    rows = [{"이름": b["이름"], "구분": b["칸"].get(KIND_CELL, ""), "영역": b["칸"].get(AREA_CELL, ""), "까닭": b["칸"].get("까닭", ""), "값": b["칸"].get("값", ""), "출처": "설계 계획"}  # F07 REQ-H05-62: 영역 밖 기술 값을 결정 묶음에 적었으면 상세 목록에도 남는다
            for b in blocks if b["칸"].get(KIND_CELL) in (APPROVE, AI_DECIDES)]
    rows += [{"이름": e["이름"], "구분": e.get("구분", ""), "영역": " · ".join(e.get("영향 영역") or []) or NONE, "까닭": e.get("까닭", ""), "값": e.get("값", ""),
              "출처": "구현 중" + (f"({e.get('상태')})" if e.get("구분") == APPROVE else "")} for e in log_entries(project) if e.get("구분")]
    lines = ["# 기술 결정 목록 (상세 계층)", ""]
    for kind in (APPROVE, AI_DECIDES):
        mine = [r for r in rows if r["구분"] == kind]
        lines += [f"## {kind} ({len(mine)}건)"] + [f"- {r['이름']} — 영향 영역: {r['영역']} · 까닭: {r['까닭']}" + (f" · 값: {r['값']}" if r["값"] else "") + f" · 출처: {r['출처']}" for r in mine]
        lines += ["" if mine else "- 없음", ""]
    with open(os.path.join(project, LIST_FILE), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return rows


# ==== F07 확정 지점 확인 ===
# 설계 계획을 승인하는 순간에 결정 묶음을 한 번 대조한다. 위의 점검(design_issues)은 개발 준비 관문(ready)에서야 돌아 승인한 뒤에 거절이 나오던 것을,
# 같은 문서를 승인 전에 먼저 보이는 표다. 항목 꼴 = (이름, 요구 번호들, 함수(project, text) → 문제 글 목록) — spec_confirm.DESIGN_ITEMS 와 같다.
# 막는 글은 AI 가 설계계획.md 를 고치면 풀리는 것만 적는다(사용자가 풀어야 하는 막힘은 만들지 않는다).
TYPE_CELL, MEDIUM_TYPES = "종류", ("쓰는 곳", "매체", "화면 방식", "화면")
ACCEPT_FIX = "사용자가 말하지 않은 합격선 · 목표 성능은 지어 적지 않고, 사용자께 쉬운 말로 여쭙고 받은 말씀을 그대로 적습니다"


def _strict_blocks(project, text):
    """새 칸(영향 영역 · 구분)을 쓰는 설계 계획의 결정 묶음(옛 꼴 계획은 빈 목록)."""
    blocks = parse_blocks(text)
    return blocks if strict_on(project, blocks) else []


def area_problems(project, text):
    """기술-1(REQ-H01-14 · 16 · 22 · 61): 결정마다 영향 영역 판단 · 구분이 적혀 있고, 다섯 영역에 닿으면 「승인할 것」 · 달라지는 점이 있다 — strict_problems 를 승인 때 돌린다."""
    return strict_problems(_strict_blocks(project, text))


def reason_problems(project, text):
    """기술-2(REQ-H01-22 · H05-23): 승인할 것의 까닭(AI 가 추천하는 까닭)이 비지 않았다. 영역이 「없음」 인 AI 결정의 까닭은 spec_confirm 의 설계-1 이 본다."""
    return [f"결정 「{b['이름']}」 은 승인할 것인데 「까닭」 이 비었습니다 — 사용자께 무엇을 왜 추천하는지 쉬운 말로 한 줄 적습니다(승인을 여쭙는 글에 그대로 보입니다)"
            for b in _strict_blocks(project, text) if (b["칸"].get(KIND_CELL) or "").strip() == APPROVE and not (b["칸"].get("까닭") or "").strip()]


def type_problems(project, text):
    """기술-3(REQ-H01-61): 「종류」 칸이 쓰는 곳 · 화면 방식인 결정은 이름이 달라도 사용자 경험 영역에 닿는 결정으로 본다(이름 낱말 검사의 빈틈을 종류 칸으로 메움)."""
    out = []
    for b in _strict_blocks(project, text):
        if (b["칸"].get(TYPE_CELL) or "").strip() in MEDIUM_TYPES and AREAS[0] not in split_areas(b["칸"].get(AREA_CELL))[0]:
            out.append(f"결정 「{b['이름']}」 은 종류가 「{b['칸'][TYPE_CELL]}」 이라 쓰는 곳 · 화면 방식에 관한 결정입니다 — 「{AREA_CELL}」 에 「{AREAS[0]}」 을 넣고 「{KIND_CELL}」 을 「{APPROVE}」 으로 고칩니다(사용자가 정하시는 결정입니다)")
    return out


def accept_value_problems(project, text):
    """기술-4(REQ-H05-62): 영역 밖이라 AI 가 정하는 결정의 값에 합격선 · 목표 성능 같은 수락 기준 수치가 들어 있지 않다(그것은 사용자 말씀으로만)."""
    return [f"결정 「{b['이름']}」 은 AI 가 정하는 결정인데 이름이나 값에 수락 기준 수치(합격선 · 목표 성능)가 보입니다 — {ACCEPT_FIX}"
            for b in _strict_blocks(project, text)
            if (b["칸"].get(KIND_CELL) or "").strip() == AI_DECIDES and (ACCEPT_VALUE.search(b["이름"]) or ACCEPT_VALUE.search(b["칸"].get("값", "")))]


def _hit_risk_names(project):
    try:
        import risk_check
        with open(os.path.join(project, risk_check.FILE), encoding="utf-8-sig", errors="replace") as f:
            text = f.read().replace("\r\n", "\n")
        return [n for n, (kind, hit, _) in risk_check.table(text).items() if hit == "해당"]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:_hit_risk_names", _err, project)
        return []  # 위험 확인 문서가 없으면 해당 항목이 없어 빈 목록이다


# shortcut: 빠진 것이 위험짚기의 「해당」 위험과 관련되는지는 위험 이름 글자가 빠진 것의 이름 · 내용에 있는지로만 본다(다른 말로 풀어 쓴 같은 위험은 놓침 · 「## 넣지 못한 것」 을 아예 적지 않는 길은 spec_confirm 설계-2 가 위험마다 장치 줄을 요구해 좁힘), 고칠 때 = 놓친 말투가 실제로 나올 때
def omitted_risk_problems(project, text):
    """기술-5(REQ-H05-58): 위험짚기에서 「해당」 으로 정한 위험과 이름 · 내용이 겹치는 「빠진 것」 이 「위험한 문제와 관련: 아니오」 로 적혀 있지 않다(위험과 닿는 빠진 것은 사용자가 넘어갈지 정하기 전에는 넘어가지 않는다)."""
    risks = _hit_risk_names(project)
    out = []
    for b in omitted_blocks(text):
        f = b["칸"]
        body = " ".join([b["이름"]] + [f.get(c) or "" for c in OMIT_CELLS])
        hit = [r for r in risks if r in body]
        if hit and (f.get(RISK_CELL) or "").strip() != "예":
            out.append(f"빠진 것 「{b['이름']}」 은 위험짚기에서 「해당」 으로 정한 위험({' · '.join(hit)})과 관련되는데 「{RISK_CELL}」 이 「예」 가 아닙니다 — 「예」 로 고치고, 사용자께 무엇이 빠졌고 그래서 생길 수 있는 일을 쉬운 말로 알려 "
                       f"넘어갈지 정하시게 한 뒤 그 말씀을 「{SKIP_CELL}」 줄에 〔말씀 N〕 으로 붙입니다(관련이 없다고 보면 위험짚기.md 를 고치고 사용자께 알립니다)")
    return out


def device_confirm_problems(project, text):
    """기술-6(REQ-H05-55 · 56): 결정(장치)마다 만들고 시험할 수 있는지가 적혀 있고, 만들 수 없는 장치는 설계에 넣지 않았다 — device_problems 를 승인 때 돌린다."""
    return device_problems(_strict_blocks(project, text), project)


def loose_tech_problems(project, text):
    """기술-7(REQ-H05-23 · 2026-11-19 다시 판정): 제목에 「기술」 이 든 절에 「### 결정:」 꼴이 아닌 줄로 기술을 적으면 추천과 까닭 없이 승인 검사를 지나갔다 → 그 줄을 결정 칸으로 옮기게 한다."""
    loose, in_tech, in_block = [], False, False
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^###\s*결정\s*[:：]", s):
            in_block = True
        elif s.startswith("#"):
            in_tech, in_block = "기술" in s, False
        elif in_tech and not in_block and re.match(r"^[-*]\s*\S", s):
            loose.append(s.lstrip("-* ")[:30])
    if not loose:
        return []
    return [f"기술을 적은 절에 결정 칸 꼴이 아닌 줄이 있습니다({' · '.join(loose[:3])}) — 기술마다 「### 결정: <이름>」 꼴로 값 · AI 가 추천하는 까닭 · 영향 영역 · 구분을 적습니다(추천과 까닭 없이 기술만 적으면 사용자가 판단하지 못합니다)"]


MEDIUM_WORDS = re.compile(r"앱|웹|모바일|태블릿|화면|PC\s*프로그램|매체|쓰는\s*곳|브라우저")
MEDIUM_TOPICS = ("쓰는 곳", "화면과 사용 흐름")


def _open_medium_topics(project):
    """구상 요약의 논의 주제 표에서 쓰는 곳 · 화면 주제가 논의되지도 맡겨지지도 않은 것(미정 · 표에 없음) → 주제 이름 목록 · 구상 요약이 없거나 표가 없으면 빈 목록(알 수 없음)."""
    try:
        with open(os.path.join(project, "구상요약.md"), encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:_open_medium_topics", _err, project)
        return []  # 구상 요약이 없으면 구상에서 무엇을 논의했는지 알 수 없어 이 검사를 하지 않는다
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) >= 3:
            rows[cells[0]] = cells[2]
    if not rows:
        return []
    return [t for t in MEDIUM_TOPICS if rows.get(t, "") not in ("논의함", "맡김", "해당 없음")]


def medium_problems(project, text):
    """기술-8(REQ-H01-62 · 2026-11-19 판정): 구상에서 논의하지도 맡기지도 않은 쓰는 곳 · 화면 방식은 설계 계획에서 사용자께 여쭙는 결정(구분 「승인할 것」)으로 둔다.
    그런 결정이 하나도 없거나, 쓰는 곳 · 화면을 정하는 결정(종류 칸 · 이름 · 값의 낱말)을 AI 혼자 정했으면 승인을 받지 않는다."""
    topics = _open_medium_topics(project)
    if not topics:
        return []
    medium = [b for b in parse_blocks(text)
              if (b["칸"].get(TYPE_CELL) or "").strip() in MEDIUM_TYPES or MEDIUM_WORDS.search(b["이름"] + " " + (b["칸"].get("값") or ""))]
    if medium:  # 멈춤 기준 3(2026-11-26): 여쭙지 않고 AI 가 정해도 된다 — 결정 묶음으로 적혀 있으면(사용자에게 달라지는 점은 strict_problems 가 봄) 드러난 것이다
        return []
    return [f"구상에서 논의하지 않은 {' · '.join(topics)} 을(를) 정한 결정이 설계 계획에 없습니다 — 「### 결정:」 꼴로 쓰는 곳(웹 · 앱 · 태블릿 같은 것)이나 화면 방식을 적고 「{AREA_CELL}」 에 「{AREAS[0]}」 · 「{CHANGE_CELL}」 을 채워 답의 「AI 가 정한 것」 에 보입니다"]


# shortcut: 쉬운 말인지를 세 글자 이상 로마자 낱말이 있는지로만 본다(한글로 쓴 어려운 말 · 「세션 스토리지」 같은 음차는 놓침), 고칠 때 = 한글 음차 전문어가 그대로 지나간 일이 실측될 때 낱말 목록을 더한다
PLAIN_JARGON = re.compile(r"[A-Za-z][A-Za-z0-9_.\-]{2,}")


def plain_problems(project, text):
    """기술-9(REQ-H01-16 · 2026-11-23 판정): 승인할 것의 「사용자에게 달라지는 점」 · 「까닭」 은 사용자께 그대로 보이는 글이라 영어 기술 낱말 없이 쉬운 말로 쓴다."""
    out = []
    for b in _strict_blocks(project, text):
        if (b["칸"].get(KIND_CELL) or "").strip() != APPROVE:
            continue
        words = [w for c in (CHANGE_CELL, "까닭") for w in PLAIN_JARGON.findall(b["칸"].get(c) or "")]
        if words:
            out.append(f"결정 「{b['이름']}」 의 「{CHANGE_CELL}」 · 「까닭」 에 영어 기술 낱말({' · '.join(dict.fromkeys(words))})이 있습니다 — 사용자께 그대로 보이는 글이니 "
                       "무엇이 달라지는지를 쉬운 말로 고쳐 씁니다(「학생은 처음 한 번만 이름을 넣고, 그 뒤로는 이 태블릿이 기억합니다」 처럼)")
    return out


CONFIRM_ITEMS = (
    ("기술-1", ("REQ-H01-14", "REQ-H01-16", "REQ-H01-22", "REQ-H01-61"), area_problems),
    ("기술-2", ("REQ-H01-22", "REQ-H05-23"), reason_problems),
    ("기술-3", ("REQ-H01-61",), type_problems),
    ("기술-4", ("REQ-H05-62",), accept_value_problems),
    ("기술-5", ("REQ-H05-58",), omitted_risk_problems),
    ("기술-6", ("REQ-H05-55", "REQ-H05-56"), device_confirm_problems),
    ("기술-7", ("REQ-H05-23",), loose_tech_problems),
    ("기술-8", ("REQ-H01-62",), medium_problems),
    ("기술-9", ("REQ-H01-16",), plain_problems),
)


def confirm_problems(project, text):
    """설계 계획 승인 때 돌리는 기술 결정 확인 항목 → [(항목 이름, 문제 글)]."""
    return [(name, msg) for name, _, fn in CONFIRM_ITEMS for msg in fn(project, text)]


def _cut(text, n=40):
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text if len(text) <= n else text[:n] + "…"


def confirm_notes(project, text):
    """「확정 전에 확인하실 것」 에 더하는 기술 결정 줄(REQ-H01-11 · H05-23 · H01-62): AI 가 정한 것과 까닭 · 승인하실 것에 대한 AI 의 추천과 까닭 · 쓰는 곳 · 화면 방식 결정. 새 칸을 쓰는 계획만."""
    blocks = _strict_blocks(project, text)
    if not blocks:
        return []
    decided = [f"{b['이름']}" + (f" = {_cut(b['칸'].get('값'), 20)}" if b["칸"].get("값") else "") + f"(까닭: {_cut(b['칸'].get('까닭')) or '적지 않음'})" for b in blocks if (b["칸"].get(KIND_CELL) or "").strip() == AI_DECIDES]
    asked = [f"{b['이름']} → 사용자에게 달라지는 점: {_cut(b['칸'].get(CHANGE_CELL)) or '적지 않음'} · 추천 까닭: {_cut(b['칸'].get('까닭')) or '적지 않음'}" for b in blocks if (b["칸"].get(KIND_CELL) or "").strip() == APPROVE]
    medium = [b["이름"] for b in blocks if MEDIUM_NAME.search(b["이름"]) or (b["칸"].get(TYPE_CELL) or "").strip() in MEDIUM_TYPES]

    def short(xs, limit=5):
        return "없음" if not xs else " · ".join(xs[:limit]) + (f" 외 {len(xs) - limit}개" if len(xs) > limit else "")
    return [f"AI 가 정한 것 {len(decided)}개(영향 영역에 해당하지 않아 제가 정하고 기술결정목록.md 에 남깁니다): {short(decided)}",
            f"승인하실 결정 {len(asked)}개와 제 추천: {short(asked)}",
            f"쓰는 곳 · 화면 방식 결정 {len(medium)}개(구상에서 이야기하지 않으셨다면 지금 정해 주세요): {short(medium)}"]


# shortcut: 승인할 것 결정이 작업 단위 설명표의 어느 칸에든 이름 글자로 나오는지만 본다(어느 작업 단위에 속하는지 · 이름을 바꿔 쓴 경우는 못 잡음 · 쓰는 기술 칸에 적힌 기술은 work_plan.unit_lines 가 따로 봄), 고칠 때 = 놓침이 실제로 나올 때
def unit_surface_problems(blocks, unit_rows):
    """REQ-H07-17: 설계 계획의 「승인할 것」 결정마다 작업 단위 설명표(작업단위설명.csv)의 어딘가에 드러나 있다 → 문제 글 목록. 표가 없으면(unit_rows is None) 이 점검은 하지 않는다(표 자체는 unit_lines 가 요구)."""
    if unit_rows is None:
        return []
    pool = " ".join((v or "") for r in unit_rows for v in r.values())
    return [f"승인할 것 결정 「{b['이름']}」 이(가) 작업 단위 설명표 어디에도 보이지 않습니다 — 그 결정을 쓰는 작업 단위의 「쓰는 기술」 이나 「승인할 것」 칸에 이름을 적어 사용자가 어느 작업에서 이 결정이 쓰이는지 알게 합니다"
            for b in blocks if (b["칸"].get(KIND_CELL) or "").strip() == APPROVE and re.sub(r"\s+", "", b["이름"]) not in re.sub(r"\s+", "", pool)]


def unit_surface(project):
    """unit_surface_problems 를 지금 프로젝트에서 부른다(작업 계획 승인 · 개발 준비가 부를 한 줄)."""
    import work_plan
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8-sig", errors="replace") as f:
            blocks = _strict_blocks(project, f.read().replace("\r\n", "\n"))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("tech_decision:unit_surface", _err, project)
        return []  # 설계계획.md 가 없으면 점검할 블록이 없어 빈 목록이다
    return unit_surface_problems(blocks, work_plan.unit_table(project))
