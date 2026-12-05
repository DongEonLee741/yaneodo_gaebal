"""그림 규칙 검사(4회차 F1 T4-B020): 정해 둔 순간의 답에 그림이 있는지, 자리를 알려 주는 그림이 알맞은 자리에 있는지, 그림과 칸 이름이 겹쳐 사라지지 않는지 본다.

REQ-H02-53 ~ 62. 도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때: 되돌림 · 첫 답만).
- 그림 = 코드 울타리 블록 가운데 정보 문자열이 「지도」 · 「그림」 · 「mermaid」 인 것, 또는 상자 선 · 화살표(→ 둘 이상)가 든 것. 길과 위치를 알려 주는 그림 = ```지도 블록(✓ ▶ ☐ 표시).
- 정해 둔 순간(공통2_그림순간_후보표의 ○ 가운데 기계가 알아볼 수 있는 것): 큰 단계가 바뀔 때(→ 앞으로의 길 = ```지도) · 처음 올리기 전의 배포 허락(→ 올릴 버전과 돌아갈 곳) · 실제 서비스가 잘 안 돌 때(→ 버전 시간선). 그 밖의 정해 둔 순간과 목록에 없는 새 순간은 AI 가 그림 종류 일곱에 맞는지 본다 — 지침(core/instructions.md)이다.
- 자리를 알려 주는 그림(```지도)은 「제 생각」 바로 아래(본문 맨 앞)에 두고, 그 앞에는 읽는 데 꼭 필요한 한 문장까지만 둔다.
- 지도 그림을 낸 답에는 「지금 위치:」 칸을 따로 두지 않는다(그림이 보여 준 내용을 글로 다시 쓰지 않음). 고정된 칸은 없애지 않으며, 칸의 내용을 그림이 보여 준다고 쓴 칸은 칸 이름이 그림 안에 레이블로 있어야 한다.
그림이 보여 준 내용을 글로 다시 썼는지 · 겹쳐 쓴 것이 예외에 해당하는지 · 그림이 담지 못한 내용이 빠졌는지 · 내용 그림이 알맞은 자리인지 · 표나 글을 기본으로 쓸 순간인지는 뜻 판단이라 여기서 되돌리지 않는다(limits.md). 글자 꼴로 볼 수 있는 만큼만 나중 검사(core/answer_audit.py 의 REQ-H02-58 · 61 · 62)가 기록으로 남긴다.
시험 = adapters/claude-code/test_round4_f1.py.
"""
import re

from answer_shape import AUX, LABELS, SUBS, _parse

QUOTE = re.compile(r"「[^」]*」")
FENCE_INFO = ("지도", "그림", "mermaid")
BOXES = re.compile(r"[┌┐└┘├┤┬┴│─]")
POSITION_LABEL = re.compile(r"^[\s>*\-「]*지금 위치\s*(?:\*\*)?\s*[:：]」?", re.M)
PIC_REF = re.compile(r"그림")
ASK_DEPLOY = re.compile(r"올려도|배포해도")
ASK_PERMIT = re.compile(r"될까요|되겠습니까|허락")
TROUBLE_WORD = re.compile(r"잘 돌지 않|장애|오류가 나")
TROUBLE_PLACE = re.compile(r"운영|실제 서비스|올린")
# shortcut: 그림을 쓸 순간을 큰 단계 전환 · 배포 허락 · 서비스 장애 셋만, 낱말(또는 작은 AI 판정)로 알아봄(후보표의 나머지 ○ 순간 — 계획 전체 · 영향 범위 · 되돌리기 — 은 못 알아봄), 실측에서 놓친 순간이 나오면 더한다
# shortcut: 그림인지를 울타리 정보 문자열(지도 · 그림 · mermaid)과 상자 선 · 화살표로만 봄(표를 그림으로 쓴 답은 그림으로 세지 않음 · 표만 있는 첫 답 검사는 idea_check 가 따로 봄), 고칠 때 = 놓친 꼴이 실측될 때 그 꼴을 더해 넓힌다
# shortcut: 「제 생각」 바로 아래를 줄 위치로만 봄(그림 앞 한 문장은 한 줄에 마침표 하나 이하로 셈), 고칠 때 = 실측에서 어긋난 답이 나올 때 센 방식을 바꾼다


def fences(answer):
    """코드 울타리 블록 → [(시작 줄, 끝 줄, 정보 문자열, 안쪽 글)]."""
    out, start, info, body = [], None, "", []
    for i, line in enumerate((answer or "").splitlines()):
        if line.strip().startswith("```"):
            if start is None:
                start, info, body = i, line.strip()[3:].strip(), []
            else:
                out.append((start, i, info, "\n".join(body)))
                start = None
        elif start is not None:
            body.append(line)
    return out


def pictures(answer):
    """그림으로 센 울타리 블록들."""
    return [f for f in fences(answer) if f[2] in FENCE_INFO or BOXES.search(f[3]) or f[3].count("→") >= 2]


def maps(answer):
    return [f for f in fences(answer) if f[2] == "지도" and any(m in f[3] for m in "✓▶☐✕")]


def moment_of(answer, verdict=None):
    """그림이 있어야 하는 순간 이름 목록(없으면 빈 목록)."""
    from full_check import moments
    judged = _parse(answer)[3]
    text = QUOTE.sub("", "\n".join(judged))
    found = []
    if "단계 넘어감" in moments(answer, verdict):
        found.append("단계 넘어감")
    asks = (ASK_DEPLOY.search(text) and ASK_PERMIT.search(text)) if verdict is None else verdict.get("asks_deploy")
    if asks:
        found.append("배포 허락")
    trouble = (TROUBLE_WORD.search(text) and TROUBLE_PLACE.search(text)) if verdict is None else verdict.get("incident")
    if trouble:
        found.append("서비스 장애")
    return found


def think_end(lines, first):
    """「제 생각」 칸(네 줄과 그 이어지는 줄)이 끝난 다음 줄 번호. 칸이 없으면 None."""
    if "제 생각" not in first:
        return None
    i = max([first["제 생각"]] + [first[n] for n in SUBS if n in first]) + 1
    while i < len(lines) and lines[i].strip() and not lines[i].strip().startswith("```") and not any(rx.match(lines[i]) for rx in LABELS.values()):
        i += 1
    return i


def position_reasons(answer):
    """REQ-H02-55: ```지도 그림이 「제 생각」 바로 아래(그 앞에는 한 문장까지)에 있는가."""
    found = maps(answer)
    if not found:
        return []
    lines, first, *_ = _parse(answer)
    end = think_end(lines, first)
    if end is None:
        return []  # 틀이 없으면 틀 검사가 먼저 되돌린다
    j = end
    while j < len(lines) and not lines[j].strip():
        j += 1
    ok = j == found[0][0]
    if not ok and j < len(lines) and not lines[j].strip().startswith("```") and not any(rx.match(lines[j]) for rx in LABELS.values()):
        k = j + 1
        while k < len(lines) and not lines[k].strip():
            k += 1
        ok = k == found[0][0] and len(re.findall(r"[.!?。]", lines[j])) <= 1
    if ok:
        return []
    return ["길과 위치를 알려 주는 그림(```지도)이 「제 생각」 바로 아래에 있지 않습니다. 이 그림은 본문 맨 앞, 곧 「제 생각」 칸 바로 아래에 두고, "
            "그림 앞에는 그림을 읽는 데 꼭 필요한 한 문장까지만 쓰십시오."]


NOTE_FILE = "답형식기록.jsonl"


def note_position(answer, project):
    """G6b 중-5: 지도 그림이 「제 생각」 바로 아래에 있지 않으면 되돌리지 않고 답형식기록.jsonl 에 한 줄 남긴다(나중에 모아 보는 용 · 못 써도 답을 막지 않는다). → 남긴 글 수."""
    import json
    import os
    from datetime import datetime
    found = position_reasons(answer)
    if not found or not project:
        return 0
    try:
        with open(os.path.join(project, NOTE_FILE), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "종류": "지도 자리", "글": found[0][:80]}, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("picture_rules:note_position", _err, project)
        return 0  # 지도 자리 기록 파일을 못 쓰면 남긴 수 0 을 돌려준다 · 그림 자리 판정(found)은 이미 났고 못 남기는 것은 이 기록뿐이다
    return len(found)


def hook_reasons(answer, project=None, verdict=None, active=False):
    """답을 끝낼 때 되돌릴 까닭 목록(REQ-H02-53 · 55 · 57 · 59). active(되돌려 다시 쓴 답)면 빈 목록."""
    if active or not (answer or "").strip():
        return []
    out = []
    pics, maps_found = pictures(answer), maps(answer)
    for name in moment_of(answer, verdict):
        if name == "단계 넘어감" and not maps_found:
            out.append("큰 단계가 바뀌는 답인데 앞으로의 길을 보이는 그림이 없습니다. 「제 생각」 바로 아래에 ```지도 로 여는 코드 블록으로 전체 차례와 지금 자리(✓ ▶ ☐)를 그려 보이십시오.")
        elif name == "배포 허락" and not pics:
            out.append("배포 허락을 청하는 답인데 그림이 없습니다. 올릴 버전과 돌아갈 곳을 그림(```그림 으로 여는 코드 블록)으로 보이십시오.")
        elif name == "서비스 장애" and not pics:
            out.append("실제 서비스가 잘 돌지 않는다는 답인데 그림이 없습니다. 언제부터 무엇이 고장인지를 버전 시간선 그림(```그림 으로 여는 코드 블록)으로 보이십시오.")
    # G6b 중-5: 지도 그림의 자리(REQ-H02-55)는 답이 틀린 것이 아니라 모양 규칙이라 다시 쓰게 하지 않는다 — 어긋남은 note_position 이 기록만 한다(전체 과정 40 말에서 지도 위치 되돌림이 24 번이었다)
    lines, first, _, judged, _ = _parse(answer)
    if maps_found and POSITION_LABEL.search("\n".join(lines[i] for i in range(len(lines)) if not any(f[0] <= i <= f[1] for f in fences(answer)))):
        out.append("지도 그림을 낸 답에는 「지금 위치:」 칸을 따로 두지 않습니다. 그림이 보여 준 내용은 글로 다시 쓰지 않으니, 그림이 담지 못한 것(단계가 늘어난 까닭 등)만 첫 줄에 한 문장으로 쓰십시오.")
    pic_text = "\n".join(p[3] for p in pics)
    for name in ("알아들은 것", "제 생각") + SUBS + AUX:
        if name in first and name != "상세":
            m = LABELS[name].match(lines[first[name]])
            if m and PIC_REF.search(lines[first[name]][m.end():]) and name not in pic_text:
                out.append(f"「{name}:」 칸이 그림에 보인다고 하는데 그림 안에 「{name}」이라는 칸 이름이 없습니다. 고정된 칸은 그림이 있어도 없애지 않고, 그림이 칸의 내용을 보여 주면 칸 이름을 그림 안의 레이블로 남깁니다.")
    return out
