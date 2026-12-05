"""상황별 보고 칸 검사(나중 검사 · 막지 않음 · 도구에 묶이지 않는 핵심).

TF-B015 REQ-H02-13 ~ 21 · 23 · 26. 칸 이름 = 명세 1.10판 요구 문장 그대로(지시 원본 instructions.md 의 「보고 칸」 절과 같음).
쓰는 법: python report_fields.py <장면> [--omit <사용자가 빼기로 한 칸>]... < 보고 글  → 종료 코드 0 통과 · 1 문제 · 2 모르는 장면.
시험 = 같은 폴더 test_report_fields.py.
"""
import argparse
import re
import sys

SCENES = {
    "명세 확인": ["기대하는 행동", "결과", "정상 확인 기준", "중요한 오류", "미결정", "제외"],
    "작업 시작": ["처음 목적과의 연결", "이번 범위", "끝나는 조건"],
    "진행 중": ["달라진 점", "생각지 못한 문제", "사용자가 하실 일"],
    "검증 실패": ["찾은 문제", "원인", "달라지는 점", "다시 검증한 상태"],
    "변경 요청": ["멈춘 작업", "영향 범위", "고를 수 있는 결과", "남는 위험"],
    "작업 단위 끝": ["완료 상태", "만든 것", "만든 방법", "동작 방식", "써 보는 방법", "확인한 것", "확인하지 못한 것"],
    "배포 · 되돌리기": ["올린 곳", "허락이 필요한 까닭", "허락 여부", "돌아갈 버전", "되돌려도 남는 것"],
    # 2회차 D12 T2-B094 REQ-H08-43 ~ 46 (기존 「배포 · 되돌리기」 장면은 그대로 둔다)
    "처음 올리기 전": ["할 일", "허락이 필요한 까닭", "달라지는 점", "확인한 것", "확인하지 못한 것", "안전 확인", "돌아갈 버전", "되돌려도 남는 것", "허락 여부"],
    "올린 뒤 결과": ["올린 곳", "올린 버전", "올린 뒤 확인", "확인하지 못한 것", "돌아갈 버전", "되돌려도 남는 것", "확인 요청"],
    "올린 뒤 고침": ["옛 문장", "새 문장", "달라지는 점", "고치는 순서"],
    "잘 안 돌 때": ["찾은 문제", "달라진 점", "원인", "돌아갈 버전", "되돌리는 순서", "되돌려도 남는 것", "확인 요청", "안전 확인", "허락 여부"],
    "위험 · 비용 허락": ["할 일", "허락이 필요한 까닭", "달라지는 점", "안전 확인", "허락 여부"],
    "알림": ["할 일", "알려 드리는 까닭", "달라지는 점", "안전 확인", "허락 여부"],
    "끊긴 대화": ["마지막 기록", "바뀐 것", "검증하지 않은 작업", "돌아갈 상태", "이어서 할 일", "모르는 것"],  # 2회차 D11 REQ-H10-19
    "최신 아닌 기록": ["읽은 기록", "원인", "기다리는 동안", "다시 읽기", "기다리지 않으시려면"],  # 2회차 D11 REQ-H10-20
    "설계 계획 승인": ["마친 것", "보류한 것", "넘길 것"],  # 2회차 D18 REQ-H05-53
    # 3회차 E2 T3-B046 REQ-H05-42 ~ 52: 기계용 명세를 나눈 결과의 기본 계층(사용자보고.md 와 같은 칸) · 두 명세가 어긋났을 때의 글
    "기계용 명세 결과": ["형식 검사", "뜻 확인", "찾은 문제", "확인이 필요한 곳", "사용자가 고른 중요한 부분", "중요한 부분 후보", "전체 결과"],
    "명세 어긋남": ["지금 정해진 것", "바꾸자는 것", "까닭", "달라지는 점", "상태"],
    # 3회차 E3 T3-B055 REQ-H07-37 ~ 39: 작업 계획을 사용자께 보이는 세 글
    "작업 계획 전체": ["이 순서로 정한 까닭", "동시에 해도 되는 일", "생략 사항 확인", "회차 수", "회차마다 써 볼 것", "예산"],
    "작업 단위 설명": ["만들 것", "만드는 방법", "동작 방식", "써 보는 방법", "이 작업 단위만 쓸 때"],
    "작업 계획 승인": ["바꾼 차례", "마친 것", "보류한 것", "넘길 것"],
    # 3회차 E5 T3-B103 · B104 REQ-H09-15 · 18 ~ 20: 상관없는 작업을 다시 시작할 때(5-3) · 이미 만든 것을 고칠 때(5-6) · 빼거나 되돌릴 때(5-7)
    "상관없는 작업 다시 시작": ["다시 시작한 작업", "상관없다고 본 까닭", "멈춘 작업"],
    "이미 만든 것 고침": ["옛 문장", "새 문장"],
    "빼거나 되돌림": ["돌아갈 버전", "되돌리는 순서", "되돌려도 남는 것", "확인 요청", "안전 확인"],
}
FIRST_IDEA = ["AI 의 현재 이해", "확인된 사례", "기능", "활용 가능성", "중요한 제약"]  # 「없음」인 칸은 답에서 빠짐(REQ-H03-67)
ENVIRONMENTS = ("실제 환경", "흉내 낸 환경")  # REQ-H02-26


def _label(name):
    # 줄 머리의 칸 이름 + 쌍점: 「- **이름** [표시]:」 꼴까지 받는다 · 줄 머리에 묶어 「고를 수 있는 결과:」가 「결과:」로 읽히지 않게
    return re.compile(r"^[ \t]*(?:[-*][ \t]*)?(?:\*\*)?" + re.escape(name) + r"(?:\*\*)?[ \t]*(?:\[[^\]\n]*\])?[ \t]*[:：]", re.M)


def fields_in(text, names):
    """→ {칸 이름: 값} · 값 = 그 칸의 쌍점 뒤부터 다음 칸 머리 앞까지(여러 줄 가능)."""
    found = sorted((m.start(), m.end(), n) for n in names for m in [_label(n).search(text)] if m)
    return {n: text[end:(found[i + 1][0] if i + 1 < len(found) else len(text))].strip().strip("*").strip()
            for i, (_, end, n) in enumerate(found)}


def _is_none(v):
    """값 맨 앞의 목록 표지(- · *)를 떼고 「없음」인지 본다."""
    return re.sub(r"^[-*][ \t]+", "", v).strip() == "없음"


ITEM_MARK = re.compile(r"^[ \t]*(?:[-*·•]|\d{1,2}[.)])[ \t]+")
NEGATED_REAL = re.compile(r"실제 환경(?:은|는|을|를|에서|에서는)?[ \t]*(?:아직|못|안[ \t]|않|보지|확인하지|확인 못)")  # 「실제 환경을 아직 못 봄」 — 낱말은 있어도 그 환경에서 확인한 것이 아님


def _check_items(value):
    """「확인한 것」의 값을 확인 하나씩 나눈다: 목록 표지(- · * · 번호)로 시작하는 줄이 새 확인이고, 표지 없는 줄은 앞 확인의 이어짐 · 표지가 하나도 없으면 값 전체가 하나."""
    items = []
    for line in value.splitlines():
        if not line.strip():
            continue
        if ITEM_MARK.match(line) or not items:
            items.append(line)
        else:
            items[-1] += "\n" + line
    return items if any(ITEM_MARK.match(i) for i in items) else ([value.strip()] if value.strip() else [])


# shortcut: 확인 하나를 목록 표지로만 나누고(표지 없이 줄만 바꿔 쓴 확인들은 하나로 봄), 환경은 낱말(실제 환경 · 흉내 낸 환경)이 있는지와 「실제 환경」 바로 뒤의 부정 낱말로만 가른다(환경이 맞게 적혔는지는 못 봄), 고칠 때 = 놓친 말투가 실측될 때 넓힌다
def env_problems(checked):
    """「확인한 것」 값 → 어느 환경에서 확인했는지 빠진 확인 · 부정으로만 쓴 확인의 문제 글 목록(값이 없거나 「없음」이면 빈 목록)."""
    if not checked or _is_none(checked):
        return []
    bad = []
    for item in _check_items(checked):
        stated = "흉내 낸 환경" in item or ("실제 환경" in item and not NEGATED_REAL.search(item))
        if not stated:
            bad.append(re.sub(r"\s+", " ", ITEM_MARK.sub("", item, count=1)).strip()[:30])
    if not bad:
        return []
    return ["「확인한 것」의 확인마다 어느 환경에서 확인했는지(" + " · ".join(ENVIRONMENTS) + ")를 적어야 함 — 환경이 없거나 못 봤다는 글뿐인 확인 = " + " / ".join(bad)]


def problems(scene, text, omit=()):
    if scene == "처음 구상":
        got = fields_in(text, FIRST_IDEA)
        return [] if any(v and not _is_none(v) for v in got.values()) else ["「없음」이 아닌 칸이 하나도 없음(" + " · ".join(FIRST_IDEA) + " 가운데 하나 이상)"]
    names = [n for n in SCENES[scene] if n not in omit]
    got = fields_in(text, names)
    out = []
    missing = [n for n in names if n not in got]
    if missing:
        out.append("빠진 칸 = " + " · ".join(missing))
    empty = [n for n, v in got.items() if not v]
    if empty:
        out.append("비어 있는 칸(쓸 내용이 없으면 「없음」이라고 적음) = " + " · ".join(empty))
    out += env_problems(got.get("확인한 것"))
    return out


# ---- 4회차 F4b T4-B093 REQ-H08-41 · 42: 만드는 도중의 진행 알림 ----------------------------------------------------------------------------------
PROGRESS = SCENES["진행 중"]
ASKS_PROGRESS = re.compile(r"어디까지(?!\s*나)\s*(?:했|됐|되었|왔|진행|갔|가)|진행\s*(?:상황|사항)|얼마나\s*(?:됐|되었|남았)"
                           r"|(?:다\s*(?:됐|되었|끝났|했)|어떻게\s*(?:돼|되)\s*(?:가|고)|(?:돼|되)\s*가고?\s*있|되고\s*있)[가-힣]{0,4}\s*[?？]"
                           r"|(?:다\s*(?:됐|되었|끝났|했)|되고\s*있)(?:나요|니|는지|습니까)")  # 회차 끝 리뷰 1 중-6(F5b): 「다 됐어?」 · 「어떻게 되고 있어요?」 같은 말투도(묻는 끝맺음이나 물음표가 있을 때만 · 「다 됐으면 …」 · 「다 됐어요.」는 아님)


def progress_notice(values):
    """values = {칸 이름: 글} 세 칸 → (보낼지, 글). 세 칸 가운데 하나라도 「없음」이 아닐 때만 보낸다 · 시간 간격으로는 거르지 않는다."""
    if all(_is_none(str(values.get(n, "")).strip()) for n in PROGRESS):
        return False, ""
    return True, "\n".join(f"{n}: {str(values.get(n, '')).strip()}" for n in PROGRESS)


def empty_progress_notice(text):
    """답에 진행 알림의 세 칸이 모두 있고 모두 「없음」(그 줄의 값이 없음)이면 True — 알릴 것이 없는 알림은 보내지 않는다."""
    got = fields_in(text, PROGRESS)
    if len(got) < len(PROGRESS):
        return False
    return all(_is_none((got[n].splitlines() or [""])[0].strip()) for n in PROGRESS)


def asks_progress(text):
    """사용자가 진행 상황을 물으셨는가(낱말로만 봄 · 다른 말투의 물음은 놓침)."""
    return bool(ASKS_PROGRESS.search(text or ""))


def main(argv, text):
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("--omit", action="append", default=[])
    args = ap.parse_args(argv)
    if args.scene != "처음 구상" and args.scene not in SCENES:
        return 2, f"모르는 장면입니다: {args.scene} · 쓸 수 있는 장면 = 처음 구상 · " + " · ".join(SCENES)
    found = problems(args.scene, text, set(args.omit))
    if found:
        return 1, f"보고 칸 검사(장면: {args.scene}): " + " / ".join(found)
    return 0, f"보고 칸 검사(장면: {args.scene}): 통과"


if __name__ == "__main__":
    code, msg = main(sys.argv[1:], sys.stdin.buffer.read().decode("utf-8"))
    sys.stdout.buffer.write((msg + "\n").encode("utf-8"))  # 콘솔 인코딩과 상관없이 UTF-8 로
    sys.exit(code)
