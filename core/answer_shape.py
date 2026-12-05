"""답의 꼴 검사(2회차 D5 · T2-B014 · T2-B018 · T2-B009): 답 글을 받아 되돌릴 까닭 목록을 돌려주고, 답 길이를 쌓아 평균을 목표와 견준다.

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때).
검사하는 것(낱말과 줄 머리 칸 이름으로만 본다 · 한계는 adapters/claude-code/limits.md 2절):
- 틀: 줄 머리 「알아들은 것:」 → 「제 생각:」(그 아래 「이번에 할 일:」 「여쭙는 까닭:」 「다음 할 일:」 「제 짐작:」) → 본문 → 질문
- 완료를 알리는 답에는 「확인하지 못한 것:」 · 단계를 마치거나 더하거나 바꾼 답에는 ```지도 블록 · 단계를 더한 답에는 「늘어난 까닭:」
- 실패 · 위험 · 허락 낱말이 「상세:」 아래에만 있으면 기본 보고로 올리게 한다
- 배포 허락을 청하는 답(올려도 · 배포해도 + 될까요 · 되겠습니까 · 허락)인데 versions.jsonl 에 올린 기록이 없으면 「처음 올리기 전」 칸, 실제 서비스가 잘 돌지 않는다는 답이면 「잘 안 돌 때」 칸(2회차 D12 · 시험 = core/test_round2_d12.py)
- 판정(2회차 D13 후속): 완료 · 단계 · 배포 허락 · 장애는 작은 AI 판정(core/ai_judge.py)이 있으면 그 값을 쓰고, 판정이 없으면(꺼짐 · 실패 · 시간 넘김) 아래 낱말 판정으로 물러난다
- 한 답에 질문은 하나: 코드 울타리 밖 · 「…」 인용 밖에서 물음표로 끝나는 문장이 둘 이상이면 되돌린다(2회차 D6 · 시험 = test_round2_d6.py)
- 큰 로드맵의 지금 단계(T2-S05 REQ-H07-183): 지도에서 이름이 단계 이름 그대로인 칸의 ▶ 가 단계.json 의 지금 단계와 다르면 되돌린다(기록이 없거나 지도가 없으면 판정하지 않음 · 거짓 보고 막기의 조임과 상관없는 답 꼴 검사 · 시험 = test_round2_s05.py)
답 길이는 프로젝트 폴더의 답길이.jsonl 에 덧붙이고, `python core/answer_shape.py lengths` 가 평균을 600자 목표와 견준다.
프로젝트 폴더 = 프레임워크 폴더의 부모(core/change_request.py 의 PROJECT 와 같은 규칙). 시험 = adapters/claude-code/test_round2_d5.py.
"""
import json
import os
import re
import sys
from datetime import datetime

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
LENGTHS = os.path.join(PROJECT, "답길이.jsonl")
VERSIONS = os.path.join(PROJECT, "versions.jsonl")  # 2회차 D12: 올린 기록이 있는지 본다
ASK_DEPLOY = re.compile(r"올려도|배포해도")
ASK_PERMIT = re.compile(r"될까요|되겠습니까|허락")
TROUBLE_WORD = re.compile(r"잘 돌지 않|장애|오류가 나")
TROUBLE_PLACE = re.compile(r"운영|실제 서비스|올린")
# shortcut: 배포 허락을 청하는 답 · 실제 서비스가 잘 돌지 않는다는 답을 낱말로만 알아봄(다른 말투 · 허락을 청하지 않고 알리기만 하는 배포 답은 못 가림), 실측에서 놓친 말투가 나올 때 낱말을 넓힌다
GOAL = 600  # 2026-11-29: 출력 스타일의 분량(600자 안팎)과 하나로 맞춤(지침은 1,000자 · 스타일은 600자로 둘이었음 · 공개 재검증 관점 1-1)
LENGTH_LIMIT = GOAL * 2  # 이보다 긴 답은 스타일을 지키라고 한 번 되돌린다(2026-11-29 사용자 결정 · 한도 = 목표의 두 배 · 12-02 낮에 900 으로 낮췄다가 같은 날 체험 118개 답을 세어 되돌림: 900 이면 답 열에 셋이 되돌려지고 1,200 이면 백에 넷 · AI 가 정함)
LENGTH_REASON = ("답이 {n:,}자로 깁니다(한 답은 {goal}자 안팎 · {limit:,}자가 넘으면 되돌립니다). 출력 스타일을 지켜 다시 쓰십시오: "
                 "결론과 달라진 것만 남기고, 과정 · 같은 말 되풀이 · 그림이 이미 보인 내용은 뺍니다(이 답에서 한 번만 되돌립니다).")


def length_reasons(answer):
    """답이 너무 길면 되돌릴 까닭 한 줄(코드 블록과 「기계가 잰 것」 줄은 세지 않는다)."""
    body = re.sub(r"```.*?```", "", answer or "", flags=re.S)
    body = re.sub(r"^\s*기계가 잰 것:.*$", "", body, flags=re.M)
    n = len(body.strip())
    return [LENGTH_REASON.format(n=n, goal=GOAL, limit=LENGTH_LIMIT)] if n > LENGTH_LIMIT else []
SUBS = ("이번에 할 일", "여쭙는 까닭", "다음 할 일", "제 짐작")  # 「제 생각」 아래 네 줄
AUX = ("확인하지 못한 것", "늘어난 까닭", "상세")
# shortcut: 판정이 없을 때(꺼짐 · 실패 · 시간 넘김) 아래 낱말 판정으로 물러나는데, 낱말 판정은 흔한 말투(「완료되었습니다」 · 「배포를 진행해도 될까요」 · 「500 에러가 납니다」)를 놓치고 계획 · 설명 문장을 오탐한다, 고칠 때 = 판정이 흔들리거나 비용이 부담되면 판정 방식을 다시 정한다(adapters/claude-code/limits.md)
# shortcut: 낱말과 줄 머리 칸 이름으로만 본다(쉬운 말인지 · 결과만 썼는지 · 지도 내용이 맞는지 · 큰 단계 전환 · 「확인하지 못한 것」이 새로 생긴 것인지는 못 봄), 실제 답에서 놓친 표현이 나올 때 낱말을 넓힌다
# shortcut: 완료 · 단계 낱말은 시험에 필요한 만큼만 넓혔다(넓힐수록 오탐이 늘어남), 놓친 완료 선언이 실측될 때 넓힌다
DONE = re.compile(r"완료했|완료되었|완료됐|마쳤습니다|끝냈|끝났|다 했|완성했")  # 끝났 = 실측(D5 실제 Claude Code)에서 놓친 말투
QUESTION_FORM = re.compile(r"끝났(?:는지|으면|을 때)")  # 완료가 아니라 물음 · 조건으로 쓴 꼴(2회차 D13 하-2)
STEP = re.compile(r"(?:단계|세부 단계)[^.!?\n]{0,20}?(?:마쳤|마칩|끝냈|끝났|더했|늘렸|늘었|바꿨|바꿉니다)")
ADDED = re.compile(r"(?:단계|세부 단계)[^.!?\n]{0,20}?(?:더했|늘렸|늘었)")
# 판정이 없을 때의 낱말(2회차 D16 REQ-H02-05: 흔한 다른 표현을 더함 — 판정이 있으면 risk_only_in_detail 값을 쓴다)
RISKS = ("실패", "위험", "허락", "깨졌", "오류", "막혔", "승인", "동의")
MARKS = "✓▶☐✕"
MAPS = os.path.join(PROJECT, "앞지도.json")  # 2회차 D16 REQ-H01-40: 답 끝 훅이 앞서 낸 지도를 남겨 두는 기록 파일
QUESTION_END = re.compile(r"[?？](?=\s|$|[)\]\"'”’])")  # 물음표로 끝나는 문장(주소의 ?a=1 처럼 뒤에 글이 붙은 물음표는 아님)
# shortcut: 물음표로 끝나는 문장을 물음표 글자로 셈(물음표 없는 질문 · 인라인 코드 속 물음표 · 한 문장 안의 겹 질문은 못 가림), 놓침이 실제로 나오면 센 방식을 바꾼다


def _label(name):
    # 줄 머리 칸 이름: 앞의 목록 기호(- * >)와 ** 굵은 표시 · 「…:」 낫표(D6 실측에서 AI 가 알림 글의 꼴을 따라 씀)를 허용한다
    return re.compile(r"^[\s>*\-「]*" + re.escape(name) + r"\s*(?:\*\*)?\s*[:：]」?")


LABELS = {n: _label(n) for n in ("알아들은 것", "제 생각") + SUBS + AUX}


def _parse(answer):
    """줄 단위로 나눈다: (칸 이름 -> 처음 나온 줄 번호, 지도 블록이 있는가, 판정에 쓸 줄 번호 목록, 코드 울타리 밖의 줄들)."""
    lines = answer.splitlines()
    first, judged, outside, fence, has_map, block = {}, [], [], False, False, []
    for i, line in enumerate(lines):
        if line.strip().startswith("```"):
            if not fence:
                fence, info, block = True, line.strip()[3:].strip(), []
            else:
                fence = False
                if info == "지도" and any(m in "".join(block) for m in MARKS):
                    has_map = True
            continue
        if fence:
            block.append(line)
            continue
        outside.append(i)
        names = [n for n, rx in LABELS.items() if rx.match(line)]
        for n in names:
            first.setdefault(n, i)
        if not names:  # 틀 · 보조 칸 줄은 완료 · 단계 낱말 판정에서 뺀다(계획이나 알아들은 말을 완료로 읽지 않게)
            judged.append(line)
    return lines, first, has_map, judged, outside


def map_of(answer):
    """답에서 처음 나온 ```지도 블록(✓ ▶ ☐ ✕ 표시가 든 것)의 글을 줄 끝 빈칸 · 앞뒤 빈 줄 · 줄바꿈 꼴을 고른 글로 돌려준다(없으면 None). 앞 지도와 견줄 때 쓴다."""
    fence, info, block = False, "", []
    for line in (answer or "").splitlines():
        if line.strip().startswith("```"):
            if not fence:
                fence, info, block = True, line.strip()[3:].strip(), []
            else:
                fence = False
                if info == "지도" and any(m in "".join(block) for m in MARKS):
                    return "\n".join(l.rstrip() for l in block).strip("\n")
        elif fence:
            block.append(line)
    return None


ASK_MARK = re.compile(r"주세요|주십시오|주시겠습니까|까요|습니까|[?？]")
SPLIT_TOPIC = re.compile(r"[,，]|그리고|\s또\s")


def _ends_with_rieul_ji(word):
    """「할지 · 보낼지 · 둘지」 처럼 받침 ㄹ 글자 뒤에 「지」 가 붙은 낱말인가(「가지 · 하지」 는 아님)."""
    return len(word) >= 2 and word[-1] == "지" and "가" <= word[-2] <= "힣" and (ord(word[-2]) - 0xAC00) % 28 == 8


# shortcut: 받침 ㄹ + 「지」 로 끝나는 고를 거리(할지 · 보낼지)를 쉼표 · 「그리고」 로 나눈 마디마다 세고, 묻는 말이 있는 문장만 봄(「무엇을 · 어떻게」 꼴로 여러 주제를 묻는 말투는 놓침), 고칠 때 = 놓친 말투가 실제로 나올 때 작은 AI 판정 칸으로 옮긴다
def bundled_topics(lines):
    """묻는 문장 하나에 고를 거리(…할지)가 든 마디가 몇 개인지의 최댓값."""
    best = 0
    for line in lines:
        for sentence in re.split(r"(?<=[.?？!])\s+", line):
            if not ASK_MARK.search(sentence):
                continue
            parts = [p for p in SPLIT_TOPIC.split(sentence) if any(_ends_with_rieul_ji(w.strip(".,?？」』)")) for w in p.split())]
            best = max(best, len(parts))
    return best


def _stage_now(project=None):
    try:
        with open(os.path.join(project or PROJECT, "단계.json"), encoding="utf-8") as f:
            return json.load(f).get("단계")
    except (OSError, ValueError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_shape:_stage_now", _err, project)
        return None  # 단계 기록이 없거나 깨졌으면 단계를 모르는 것으로 둔다(구상 단계 검사를 하지 않음)


def stage_map_reasons(answer, project=None):
    """T2-S05 REQ-H07-183: 답 지도의 칸 가운데 이름이 단계 이름(구상 · 사람용 명세 · … · 배포와 운영) 그대로인 칸의 ▶ 가 프레임워크 기록(단계.json)의 지금 단계와 다르면 되돌림 글 목록.
    단계 기록이 없거나 깨졌거나 지도에 ▶ 단계 칸이 없으면 판정하지 않는다(빈 목록). 단계 이름이 아닌 칸(세부 일)은 보지 않는다."""
    found = map_of(answer)
    if not found:
        return []
    project = project or PROJECT
    try:
        with open(os.path.join(project, "단계.json"), encoding="utf-8") as f:
            now = json.load(f)["단계"]
        from stage_guard import STAGES
    except (OSError, ValueError, KeyError, TypeError, ImportError) as _err:  # 단계 기록이 없거나 깨졌거나 단계 모듈을 못 부르면 이 답 검사를 하지 않는다(빈 목록) · 답 지도와 단계를 견주는 알림이라 읽기 실패가 사용자 일을 막지 않으며 단계 관문은 stage_guard.current 가 따로 막는 쪽(구상)으로 읽는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_shape:stage_map_reasons", _err, project)
        return []
    if now not in STAGES:
        return []
    shown = []
    for seg in re.split(r"→|->|›|\||\n", found):
        if "▶" not in seg:
            continue
        name = re.sub(r"[✓▶☐✕]", "", seg)
        name = re.sub(r"\s*[（(].*$", "", re.sub(r"^\s*\d+\s*[.)]\s*", "", name)).strip(" *-·\t").replace(" ", "")
        shown += [s for s in STAGES if s.replace(" ", "") == name]
    if not shown or now in shown:
        return []
    call = f"python {os.path.basename(FRAMEWORK)}/core/stage.py"
    return [f"답의 큰 로드맵에서 지금 하는 단계(▶)를 「{' · '.join(shown)}」로 보였는데, 프레임워크 기록의 지금 단계는 「{now}」입니다. 지금 단계는 AI 가 정하지 않고 "
            f"{call} status 가 보이는 기록을 따릅니다. ▶ 를 「{now}」로 고쳐 다시 쓰십시오(단계를 옮기려면 {call} next 로 옮긴 뒤에 지도를 바꿉니다)."]


def load_prev_map(path=None):
    """앞서 답 끝 훅이 남긴 지도(앞지도.json 의 「지도」 칸) · 없거나 깨졌으면 None."""
    try:
        with open(path or MAPS, encoding="utf-8") as f:
            found = json.load(f).get("지도")
        return found if isinstance(found, str) else None
    except (OSError, ValueError, AttributeError) as _err:  # 앞 지도 파일이 없거나 깨졌으면 앞 지도 없음(None)으로 본다 · 큰 단계 전환 비교만 건너뛴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_shape:load_prev_map", _err)
        return None


def save_map(answer, path=None):
    """답에 지도가 있으면 앞지도.json 에 남긴다(지도가 없는 답은 앞 지도를 그대로 둔다)."""
    found = map_of(answer)
    if found is None:
        return
    with open(path or MAPS, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "지도": found}, ensure_ascii=False) + "\n")


def _deployed_before():
    """프로젝트의 versions.jsonl 에 올린 기록(deployed)이 이미 있는가."""
    try:
        with open(VERSIONS, encoding="utf-8", errors="replace") as f:
            return any('"event": "deployed"' in line for line in f)
    except OSError as _err:  # 올린 기록 파일이 없으면 올린 적 없는 것으로 본다 · 배포 허락을 청하는 답 검사가 「올린 기록이 없다」 쪽으로 판정한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_shape:_deployed_before", _err)
        return False


def deploy_reasons(text, answer, verdict=None):
    """배포 허락을 청하는 답(아직 올린 기록 없음)이면 「처음 올리기 전」 칸, 실제 서비스가 잘 돌지 않는다는 답이면 「잘 안 돌 때」 칸을 보고 빠진 칸이 있으면 까닭을 돌려준다(2회차 D12).
    verdict(작은 AI 판정 · core/ai_judge.py)가 있으면 낱말 대신 asks_deploy · incident 값을 쓴다(2회차 D13 후속 · 계획 · 설명 문장은 장애 보고가 아님)."""
    from report_fields import SCENES, fields_in  # 같은 core 폴더
    scenes = []
    if verdict is None:
        asks, trouble = ASK_DEPLOY.search(text) and ASK_PERMIT.search(text), TROUBLE_WORD.search(text) and TROUBLE_PLACE.search(text)
    else:
        asks, trouble = verdict["asks_deploy"], verdict["incident"]
    if asks and not _deployed_before():
        scenes.append("처음 올리기 전")
    if trouble:
        scenes.append("잘 안 돌 때")
    out = []
    for scene in scenes:
        got = fields_in(answer, SCENES[scene])  # 칸 검사는 답 전체로(「확인하지 못한 것」 줄은 판정 글에서 빠져 있다)
        lacking = [n for n in SCENES[scene] if not got.get(n)]
        if lacking:
            out.append(f"{'배포 허락을 청하는' if scene == '처음 올리기 전' else '실제 서비스가 잘 돌지 않는다는'} 답인데 「{scene}」 장면의 칸이 빠졌습니다: "
                       + " · ".join(lacking) + ". 줄 머리에 「칸 이름: 내용」 꼴로 모두 쓰십시오(쓸 내용이 없으면 「없음」).")
    return out


def check(answer, verdict=None, prev_map=None, asked_progress=False):
    """답 글 하나를 보고 되돌릴 까닭(글) 목록을 돌려준다. 문제가 없으면 빈 목록. prev_map = 앞서 낸 지도(map_of 의 글 · 없으면 None) — 단계를 바꾼 답의 지도가 이것과 같으면 되돌린다(2회차 D16).
    verdict = 작은 AI 판정(core/ai_judge.py judge("answer", 답)) — 있으면 완료 · 단계 · 배포 허락 · 장애 판정에 낱말 대신 쓰고, None 이면 낱말 판정(2회차 D13 후속).
    asked_progress = 이번 말씀이 진행 상황을 묻는 말씀인가(답 끝 훅이 말씀기록의 마지막 말씀으로 가림 · 4회차 F5a)."""
    if not answer or not answer.strip():
        return []
    lines, first, has_map, judged, outside = _parse(answer)
    reasons = []
    quote = re.compile(r"「[^」]*」")
    # 1. 틀과 차례(REQ-H02-31 · 41 · 42)
    missing = [n for n in ("알아들은 것", "제 생각") if n not in first]  # B-3(2026-11-23 사용자 체험): 네 줄 가운데 쓸 내용이 없는 줄은 쓰지 않는다
    if missing:
        reasons.append("답 맨 위의 틀이 갖춰지지 않았습니다. 빠진 줄: " + " · ".join(n + ":" for n in missing) +
                       ". 줄 머리에 「알아들은 것:」 → 「제 생각:」(그 아래 「이번에 할 일:」 「여쭙는 까닭:」 「다음 할 일:」 「제 짐작:」 가운데 쓸 내용이 있는 줄만) 차례로 적고 "
                       "그 뒤에 본문, 질문은 맨 끝에 두십시오.")
    else:
        a, t = first["알아들은 것"], first["제 생각"]
        wrong = not (a < t < min([first[n] for n in SUBS if n in first] or [t + 1]))
        asked = [i for i in outside if (i < a or a < i < t) and re.search(r"[?？]", quote.sub("", lines[i]))]
        if wrong or asked:
            reasons.append("답의 차례가 틀렸습니다. 차례는 「알아들은 것:」 → 「제 생각:」(네 줄) → 본문 → 질문입니다. 질문이나 「제 생각」이 앞서지 않게 다시 쓰십시오.")
    text = QUESTION_FORM.sub("", quote.sub("", "\n".join(judged)))  # 「…」 인용 안의 글 · 「끝났는지 · 끝났으면 · 끝났을 때」 같은 물음 · 조건 꼴은 완료 · 단계 낱말 판정에서 뺀다(D13 하-2)
    # 2. 완료 답에는 확인하지 못한 것(REQ-H02-46)
    done = DONE.search(text) if verdict is None else verdict["done"]
    if done and "확인하지 못한 것" not in first:
        reasons.append("완료를 알리는 답인데 「확인하지 못한 것:」 줄이 없습니다. 확인하지 않은 것을 적고, 없으면 「확인하지 못한 것: 없음」이라고 적으십시오.")
    # 3. 단계를 마치거나 더하거나 바꾼 답에는 지도, 더한 답에는 늘어난 까닭(REQ-H01-40 · 41)
    step = STEP.search(text) if verdict is None else verdict["step_changed"] or verdict["step_added"]
    added = ADDED.search(text) if verdict is None else verdict["step_added"]
    if step and not has_map:
        reasons.append("단계나 세부 단계를 마치거나 더하거나 바꿨다는 답인데 갱신한 지도가 없습니다. ```지도 로 여는 코드 블록에 ✓ ▶ ☐ 표시를 단 지도를 넣으십시오.")
    if step and has_map and prev_map is not None and map_of(answer) == prev_map:  # 2회차 D16 REQ-H01-40: 앞서 낸 지도와 글자까지 같으면 갱신한 지도가 아니다
        reasons.append("단계나 세부 단계를 마치거나 더하거나 바꿨다는 답인데 지도가 앞서 낸 지도와 글자까지 같습니다. 바뀐 단계에 맞게 ✓ ▶ ☐ 표시를 고친 지도를 넣으십시오.")
    if added and "늘어난 까닭" not in first:
        reasons.append("단계를 더했다는 답인데 「늘어난 까닭:」 한 줄이 없습니다. 이 단계가 없으면 완료에 이르지 못하는 까닭을 한 줄로 적으십시오.")
    # 4. 실패 · 위험 · 허락이 「상세:」 아래에만 있으면 기본 보고로 올린다(REQ-H02-05)
    if "상세" in first:
        basic, detail = "\n".join(lines[:first["상세"]]), "\n".join(lines[first["상세"]:])
        hidden = None if verdict is None else verdict.get("risk_only_in_detail")  # 2회차 D16: 판정이 있으면 낱말이 아니라 판정 값(뜻)으로 가른다
        if hidden is True:
            reasons.append("중요한 실패 · 위험 · 사용자 허락이 필요한 일이 「상세:」 아래에만 있고 기본 보고에는 없다고 판정되었습니다. "
                           "그런 일은 기본 보고(「상세:」 앞)에도 한 줄로 드러내십시오.")
        elif hidden is None:
            only = [w for w in RISKS if w in detail and w not in basic]
            if only:
                reasons.append("기본 보고에 없고 「상세:」 아래에만 있는 낱말이 있습니다: " + " · ".join(only) +
                               ". 중요한 실패 · 위험 · 허락이 필요한 일은 기본 보고(「상세:」 앞)에도 한 줄로 드러내십시오.")
    # 6. 배포 허락 · 운영 장애 답의 장면 칸(2회차 D12 · REQ-H08-43 · 46)
    reasons += deploy_reasons(text, answer, verdict)
    # 5. 한 답에 질문은 하나(REQ-H03-52 · 2회차 D6): 코드 울타리 밖 · 「…」 인용을 뺀 글에서 물음표로 끝나는 문장이 둘 이상이면 되돌린다
    asked = sum(len(QUESTION_END.findall(quote.sub("", lines[i]))) for i in outside)
    if asked >= 2:
        reasons.append(f"한 답에 질문은 하나여야 하는데 물음표로 끝나는 문장이 {asked}개입니다. 주요 쟁점 하나만 맨 끝에 묻고 나머지는 다음 답으로 미루십시오.")
    # 5-1. 구상의 논의는 한 번에 한 주제씩(REQ-H03-52 · 실패 11 묶음 5): 물음표 하나에 여러 주제를 몰아 맡기는 꼴도 되돌린다
    many = bundled_topics([quote.sub("", lines[i]) for i in outside])
    judged = verdict.get("multi_topic") if isinstance(verdict, dict) else None  # 2026-11-19: 낱말 꼴은 「로그인 방식, 알림 방식 … 한꺼번에」 · 번호 목록을 놓쳤다 → 판정이 있으면 뜻으로
    if (judged if isinstance(judged, bool) else many >= 2) and _stage_now() == "구상":
        reasons.append(f"구상 단계에서는 한 번에 한 주제씩 논의하는데, 한 질문에 정할 거리를 {max(many, 2)}가지 이상 몰아 물었습니다. 다른 결정이 기대는 주제 하나만 묻고 나머지는 다음 답으로 미루십시오"
                       "(여러 세부 사항을 한 번에 보일 때는 추천안으로 적고 「고칠 것만 말씀해 주세요」로 한 번만 여쭙습니다).")
    # 8. 알릴 것이 없는 진행 알림은 보내지 않는다(4회차 F4b T4-B093 REQ-H08-41): 달라진 점 · 생각지 못한 문제 · 사용자가 하실 일이 세 칸 모두 「없음」이면 되돌린다
    from report_fields import empty_progress_notice
    if not asked_progress and empty_progress_notice(answer):  # 회차 끝 리뷰 1 중-6: 사용자가 진행을 물으신 때(REQ-H08-42)는 세 칸이 모두 없음이어도 정직한 답이라 되돌리지 않는다
        reasons.append("진행 알림의 세 칸(달라진 점 · 생각지 못한 문제 · 사용자가 하실 일)이 모두 「없음」입니다. 알릴 것이 없는 진행 알림은 보내지 않습니다 — "
                       "알림 없이 하던 일을 이어 가십시오(시간 간격으로 보내지 않고, 사용자가 물으시면 언제든 알립니다).")
    # 7. 큰 로드맵의 지금 단계는 프레임워크 기록과 같다(T2-S05 REQ-H07-183)
    reasons += stage_map_reasons(answer)
    return reasons


def record_length(answer, path=None):
    """답 글자 수를 답길이.jsonl 에 한 줄 덧붙인다."""
    if not answer or not answer.strip():
        return
    with open(path or LENGTHS, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "chars": len(answer)}, ensure_ascii=False) + "\n")


def _counts(path=None):
    counts = []
    try:
        with open(path or LENGTHS, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    counts.append(int(json.loads(line)["chars"]))
                except (ValueError, KeyError, TypeError) as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_shape:_counts", _err)
                    continue  # 깨진 줄은 건너뛴다
    except OSError as _err:  # 답길이 기록이 없으면 빈 목록을 돌려준다 · 길이 평균을 낼 근거가 없어 길이 비교만 건너뛴다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_shape:_counts", _err)
        pass
    return counts


def length_line(path=None):
    """세션 시작에서 사용자에게 보이는 한 줄: 평균 답 길이와 목표의 비교(쌓인 것이 없으면 빈 글 · 2회차 D16 REQ-H02-48)."""
    counts = _counts(path)
    if not counts:
        return ""
    avg = sum(counts) / len(counts)
    state = "목표 안" if avg <= GOAL else f"목표 넘음(평균이 목표보다 {avg - GOAL:,.0f}자 깁니다)"
    return f"답 길이: 평균 {avg:,.0f}자 · 목표 {GOAL:,}자 이하와 견준 결과 {state} · 답 {len(counts):,}개(답 하나가 넘은 것만으로 어긋난 것이 아님)"


def summary(path=None):
    """쌓인 답 길이의 요약 글(답 수 · 평균 글자 수 · 목표와 견준 결과)을 돌려준다."""
    counts = _counts(path)
    if not counts:
        return "아직 쌓인 답 길이가 없습니다."
    avg = sum(counts) / len(counts)
    verdict = "목표 안" if avg <= GOAL else "목표 넘음"
    return (f"답 수: {len(counts):,}\n평균 글자 수: {avg:,.0f}\n목표 {GOAL:,}자 이하와 견준 결과: {verdict}\n"
            f"가장 긴 답: {max(counts):,}자 (답 하나가 넘은 것만으로 어긋난 것이 아님 · 평균으로 봅니다)")


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if argv == ["lengths"]:
        print(summary())
        return 0
    print("쓰는 법: python core/answer_shape.py lengths  (쌓인 답 길이의 평균을 600자 목표와 견줍니다)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
