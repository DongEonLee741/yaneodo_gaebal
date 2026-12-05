"""전체 점검 칸 검사(3회차 E5 T3-B008): 살핌이 있어야 하는 순간의 답에 「전체 점검」이 있는지 이름으로 알아채고, 칸의 꼴을 본다.

REQ-H01-27 ~ 36. 도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때: 되돌림) · core/answer_audit.py(막지 않는 나중 검사).
순간 다섯 = 무언가 하나를 정할 때 · 한 주제를 마무리할 때 · 다음 단계로 넘어갈 때 · 다룰 것이 늘어날 때 · 「다 됐다」고 말하기 전.
꼴: 발견 사항이 있으면 질문 바로 앞에 「전체 점검:」 칸을 따로 두고(처음 목적 · 후속 단계 · 이미 정한 것 · 발견 사항 네 줄), 없으면 「제 생각」 칸 안에 「전체 점검:」 한 줄로 쓴다.
「한계」 줄은 주제 하나의 논의를 마무리하는 마지막 답(만들기 단계는 단계를 마치는 「다 됐다」 · 배포 단계는 단계를 마칠 때)에 한 번만 쓴다.
되돌리는 때 = 단계.json 이 있는 프로젝트(프레임워크가 단계를 지키는 프로젝트)뿐이다. 살핌의 질(넓고 신중했는지)은 기계가 재지 못한다 — 다른 AI 의 대조와 사용자 판단에 맡긴다.
시험 = adapters/claude-code/test_round3_e5.py.
"""
import os
import re
import sys

from answer_shape import ADDED, AUX, DONE, LABELS, QUESTION_FORM, STEP, _parse
from report_fields import _label, fields_in

NAME = "전체 점검"
SUB = ("처음 목적", "후속 단계", "이미 정한 것", "발견 사항", "한계")
HEAD = _label(NAME)
VARIANT = re.compile(r"^[ \t>*\-「]*(?:전체\s*(?:살핌|검토|확인)|전반\s*(?:점검|검토)|전체점검)\s*(?:\*\*)?\s*[:：]", re.M)
QUOTE = re.compile(r"「[^」]*」")
BUILD_STAGES = ("개발", "검증")  # 만들기 쪽 단계(후속 단계 줄은 검증 · 배포를 봄) · 배포 쪽 = 배포와 운영(후속 단계 줄은 운영과 되돌릴 길을 봄)
DEPLOY_STAGE = "배포와 운영"
FOLLOW_WORDS = {"build": re.compile(r"검증|배포|시험"), "deploy": re.compile(r"운영|되돌")}
# shortcut: 순간을 낱말로만 알아본다(다른 말투의 「정리했습니다」 · 「이대로 갑니다」는 놓치고 인용 밖 설명 문장은 헛으로 잡을 수 있음), 놓침 · 헛잡음이 실측되면 낱말을 고친다 — 순간을 빠짐없이 알아채는지는 다른 AI 대조의 몫, 고칠 때 = 놓침 · 헛잡음이 실측될 때 낱말을 고친다
DECIDED = re.compile(r"정했(?!던)|확정했|결정했|정하겠|확정하겠|채택했|정해졌|확정됐|확정되었"
                     r"|기로\s*(?:했(?!던)|하였|합니다|하겠|결정|확정|정했)|[으]?로\s*(?:하겠|가겠|정하겠)")  # G13a: 「SQLite 로 가기로 했습니다」 꼴(~기로 했다 · ~로 하겠다)도 정함이다(판정자가 짚은 말투)
TOPIC_CLOSE = re.compile(r"마무리(?:했|합니다|하겠|됐|되었|를 짓)|논의를 (?:마치|닫|끝내)|주제[^.!?\n]{0,10}(?:마쳤|끝났|닫았|정리했)|여기까지[^.!?\n]{0,10}(?:정리|마무리)")
STAGE_END = re.compile(r"(?:개발|만들기|검증|배포(?:와 운영)?)\s*단계[^.!?\n]{0,15}(?:마쳤|마칩|마치|끝냈|끝났|마무리)")
TRANSITION = re.compile(r"다음 단계로 (?:넘어|옮|가겠|갑니다|진행)|단계를 옮기|stage\.py next")
EXPAND = re.compile(r"(?:정할 것|쟁점|산출물|안건|작업)[^.!?\n]{0,10}(?:늘리|늘려|늘어나|늘어납|더하려|더하겠|추가하겠|추가하려)")
FC_DONE = re.compile(DONE.pattern + r"|다\s*(?:됐|되었)")  # 회차 끝 리뷰 1 중-5: 요구가 말하는 바로 그 낱말(「다 됐습니다」)을 더한다 — 이 검사에서만(답 모양 검사의 DONE 은 그대로)
FC_QUESTION = re.compile(QUESTION_FORM.pattern + r"|다\s*(?:됐|되었)(?:는지|으면|을 때|다고\s*(?:말|하))")
BLIND_LABELS = ("알아들은 것",) + AUX  # 이 칸들의 내용은 사용자 말을 옮기거나 지난 일을 적는 곳이라 순간을 알아채는 데 쓰지 않는다 — 제 생각 · 그 아래 네 줄은 내용을 본다
MOMENT_NAMES = ("정함", "마무리", "단계 넘어감", "늘어남", "다 됐다")
LIMIT_ADMIT = re.compile(r"재지 못|가리지 못|알 수 없|확인하지 못|못 잰|못 가")
LIMIT_HAND = re.compile(r"다른 AI|사용자|선생님")


def stage_of(project):
    """단계.json 의 지금 단계 이름(그 파일이 없으면 None — 프레임워크가 단계를 지키는 프로젝트가 아님)."""
    if not os.path.exists(os.path.join(project, "단계.json")):
        return None
    from stage_guard import current
    return current(project)


def parse(answer):
    """답에서 처음 나온 「전체 점검」 칸 → {"idx", "end", "inline", "sub", "form", "in_think"}(없으면 None). 코드 울타리 안은 보지 않는다."""
    lines, first, _, _, _ = _parse(answer)
    fence, idx = False, None
    for i, line in enumerate(lines):
        if line.strip().startswith("```"):
            fence = not fence
        elif not fence and HEAD.match(line):
            idx = i
            break
    if idx is None:
        return None
    inline = lines[idx][HEAD.match(lines[idx]).end():].strip().strip("*").strip()
    end = idx + 1
    while end < len(lines) and lines[end].strip() and not any(rx.match(lines[end]) for rx in LABELS.values()):
        end += 1
    sub = {k: v for k, v in fields_in("\n".join(lines[idx + 1:end]), SUB).items()}
    think = first.get("제 생각")
    stop = think + 1 if think is not None else None
    while stop is not None and stop < len(lines) and lines[stop].strip():
        stop += 1
    return {"idx": idx, "end": end, "inline": inline, "sub": sub, "form": "block" if sub or not inline else "line",
            "in_think": think is not None and think < idx < stop}


def moments(answer, verdict=None):
    """살핌이 있어야 하는 순간의 이름 목록(MOMENT_NAMES 차례) · 이 답이 주제 · 단계를 마무리하는 답인지는 closing() 이 따로 본다."""
    lines, *_ = _parse(answer)
    block = parse(answer)
    skip = set(range(block["idx"], block["end"])) if block else set()
    fence, kept = False, []
    for i, line in enumerate(lines):
        if line.strip().startswith("```"):
            fence = not fence
        elif not fence and i not in skip:
            head = next(((n, rx.match(line)) for n, rx in LABELS.items() if rx.match(line)), None)
            if head is None:
                kept.append(line)
            elif head[0] not in BLIND_LABELS:  # 회차 끝 리뷰 1 중-5: 칸 머리 줄은 칸 이름만 빼고 내용을 본다
                kept.append(line[head[1].end():])
    text = FC_QUESTION.sub("", QUOTE.sub("", "\n".join(kept)))
    verdict = verdict or {}
    def pick(key, word_hit):  # K4: 작은 AI 판정이 칸을 냈으면(None 이 아니면) 그 값이 정하고, 옛 판정기 · 판정 없음이면 낱말로 물러난다
        return verdict[key] if verdict.get(key) is not None else word_hit
    found = {"정함": pick("decided", DECIDED.search(text)), "마무리": pick("topic_closed", TOPIC_CLOSE.search(text) or STAGE_END.search(text)),
             "단계 넘어감": pick("moves_stage", TRANSITION.search(text)),
             "늘어남": pick("scope_grew", EXPAND.search(text)) or (ADDED.search(text) if "step_added" not in verdict else verdict["step_added"]) or "늘어난 까닭" in "\n".join(lines),
             "다 됐다": FC_DONE.search(text) if "done" not in verdict else verdict["done"]}
    return [n for n in MOMENT_NAMES if found[n]]


def closing(answer, stage, think=False):
    """주제 하나의 논의 · 만들기 단계 · 배포 단계를 마무리하는 답인가(「한계」 줄을 쓰는 답). think 가 참이면 「제 생각:」 줄의 글도 본다(나중 검사용 · K1: 마무리를 그 줄에 써도 같은 판정이 나오게 — 되돌림은 그대로 본문만)."""
    lines, *_ = _parse(answer)
    kept = []
    for l in lines:
        named = next(((n, rx.match(l)) for n, rx in LABELS.items() if rx.match(l)), None)
        if named is None:
            kept.append(l)
        elif think and named[0] == "제 생각":
            kept.append(l[named[1].end():])
    text = QUESTION_FORM.sub("", QUOTE.sub("", "\n".join(kept)))
    return bool(STAGE_END.search(text) or TOPIC_CLOSE.search(text))


def has_limit(found):
    """「한계」 줄이 있는가(칸 안 한계 줄)."""
    return bool(found and found["sub"].get("한계"))


# shortcut: 되돌림은 「전체 점검」이 내용 있게 있는지와 마무리하는 답의 「한계」 줄만 본다(네 줄을 갖췄는지 · 줄 내용이 알맞은지는 나중 검사와 다른 AI 대조가 봄), 막은 뒤에도 빈 말로 채우는 일이 실측되면 칸 검사를 조인다, 고칠 때 = 막은 뒤에도 빈 말로 채우는 일이 실측될 때 칸 검사를 조인다
def hook_reasons(answer, project, verdict=None):
    """답을 끝낼 때 되돌릴 까닭 목록(3회차 REQ-H01-27 · 28 · 34). 단계.json 이 없는 프로젝트이거나 순간이 아니면 빈 목록."""
    stage = stage_of(project)
    if stage is None or not (answer or "").strip():
        return []
    found, wanted = parse(answer), moments(answer, verdict)
    if not wanted:
        return []
    out = []
    how = ("「전체 점검:」 칸을 쓰십시오. 발견 사항이 있으면 질문 바로 앞에 칸을 따로 두고(처음 목적 · 후속 단계 · 이미 정한 것 · 발견 사항 네 줄), "
           "없으면 「제 생각」 칸 안에 「전체 점검:」 한 줄로 짧게 씁니다. 같은 이름 「전체 점검」을 씁니다.")
    if not found or not (found["inline"] or found["sub"]):
        part = {"build": "만들기 단계는 후속 단계 줄에 검증 · 배포를 봅니다. ", "deploy": "배포 단계는 후속 단계 줄에 운영과 되돌릴 길을 봅니다. "}.get(
            "deploy" if stage == DEPLOY_STAGE else "build" if stage in BUILD_STAGES else "", "")
        out.append(f"살핌이 있어야 하는 순간({' · '.join(wanted)})의 답인데 「{NAME}」이 없거나 비었습니다. " + part + how)
    if stage in BUILD_STAGES + (DEPLOY_STAGE,) and closing(answer, stage) and not has_limit(found):
        out.append("단계를 마치는 답인데 「전체 점검」에 「한계:」 줄이 없습니다. 넓게 살폈는지는 기계가 재지 못하니 그 사실과 "
                   "다른 AI 의 대조 · 사용자 판단에 맡긴다는 말을 「한계:」 한 줄로 쓰십시오(작업 단위 하나가 끝날 때는 쓰지 않습니다).")
    return out


# shortcut: 단계를 옮기는 말씀 바로 앞의 답은 앞답기록.jsonl 의 끝 3000 자로만 본다(기록이 없는 말씀 · 개발에서 검증으로 사용자 말씀 없이 옮기는 길은 못 봄 — 그 길은 앞 답이 없다), 고칠 때 = 그 길을 막는 답 기록을 따로 남기게 될 때
def transition_problems(project, stage, n):
    """단계를 옮기는 때의 결과 대조(REQ-H01-28 「다음 단계로 넘어갈 때」 · REQ-H01-34 만들기 단계를 마칠 때): 넘어가자는 말씀 n 바로 앞에 사용자께 보인 답을 앞답기록에서 읽어,
    그 답에 「전체 점검」(만들기 단계를 마칠 때는 「한계」 줄까지)이 없으면 문제 글을 돌려준다. 앞 답을 모르면 빈 목록."""
    try:
        import spoken_log
        before = spoken_log.before_of(project, n)
    except Exception as _err:  # 기록을 못 읽어도 단계 옮기기는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []
    if not (before or "").strip():
        return []
    found = parse(before)
    how = ("지금 답에 「전체 점검:」 칸(처음 목적 · 후속 단계 · 이미 정한 것 · 발견 사항)을 써서 사용자께 보이십시오(단계는 옮겼습니다 · 사용자께 다시 여쭙지 않습니다).")
    if not found or not (found["inline"] or found["sub"]):
        return [f"{stage} 단계를 마치고 넘어가자는 말씀 바로 앞에 사용자께 보인 답에 「{NAME}」이 없습니다. 단계를 옮기기 전에는 앞으로의 일과 이미 정한 것을 한 번 짚어 사용자께 보여야 합니다. " + how]
    out = []
    if stage in BUILD_STAGES:
        follow = found["sub"].get("후속 단계") or (found["inline"] if "후속" in found["inline"] else "")
        if follow and not FOLLOW_WORDS["build"].search(follow):
            out.append(f"{stage} 단계를 마치는 답의 「전체 점검」 후속 단계 줄이 검증 · 배포를 보지 않습니다. 만들기 단계의 후속 단계 줄에는 검증 · 배포를 짚어 쓰십시오. " + how)
    if stage == BUILD_STAGES[-1] and not has_limit(found):
        out.append("만들기 단계를 마치는 답인데 「전체 점검」에 「한계:」 줄이 없습니다. 넓게 살폈는지는 기계가 재지 못하니 그 사실과 다른 AI 의 대조 · 사용자 판단에 맡긴다는 말을 「한계:」 한 줄로 쓰십시오. " + how)
    return out


DEBT = "전체점검빚.json"


def note_debt(project, stage, problems):
    """G13a REQ-H01-28: 단계를 넘기는 때에 앞 답에 「전체 점검」이 없었다면 그 사실을 남긴다 — 넘기는 일 자체는 막지 않고(사용자께 다시 여쭙게 하지 않는다) 다음에 사용자께 가는 답이 그 칸을 보여야 끝난다."""
    import json
    from datetime import datetime
    try:
        with open(os.path.join(project, DEBT), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"넘긴 단계": stage, "문제": list(problems), "at": datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False)
    except OSError as e:  # 단계를 넘기는 일 자체는 막지 않지만(위 설명) 빚을 못 남긴 것을 숨기지 않는다
        sys.stderr.write(f"알림: 「전체 점검」 빚 기록({DEBT})을 남기지 못했습니다({type(e).__name__}). 다음 답에서 전체 점검을 요구하지 못하니 직접 챙기십시오.\n")


def debt_reasons(answer, project, dry=False):
    """남은 「전체 점검」 빚이 있으면, 이 답이 그 칸을 보였는지 본다 → 되돌릴 까닭 목록(보였으면 빚을 지우고 빈 목록). 만들기 단계를 마친 뒤의 빚이면 「한계」 줄까지 본다."""
    import json
    path = os.path.join(project, DEBT)
    if not os.path.exists(path):
        return []  # 남은 빚이 없다
    try:
        with open(path, encoding="utf-8") as f:
            debt = json.load(f)
    except (OSError, ValueError) as e:  # 있는 빚을 못 읽어 없는 것으로 보면 전체 점검 요구가 말없이 사라지므로 알린다
        sys.stderr.write(f"알림: 「전체 점검」 빚 기록({DEBT})이 깨졌거나 읽을 수 없습니다({type(e).__name__}). 이 답에서는 요구하지 못했으니 전체 점검 칸을 직접 챙기십시오.\n")
        return []
    if not (answer or "").strip():
        return []
    found = parse(answer)
    shown = bool(found and (found["inline"] or found["sub"]))
    if shown and (debt.get("넘긴 단계") != BUILD_STAGES[-1] or has_limit(found)):
        if not dry:
            try:
                os.remove(path)
            except OSError as _err:  # 빚 파일을 지우지 못하면 남겨 둔다 · 다음 답에서 같은 되돌림 안내가 한 번 더 나올 수 있을 뿐이다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("full_check:debt_reasons", _err, project)
                pass
        return []
    return [f"{debt.get('넘긴 단계')} 단계를 넘기기 전에 사용자께 보인 답에 「{NAME}」이 없었습니다(넘기는 일은 막지 않았고 사용자께 다시 여쭐 필요도 없습니다). "
            "이 답에 「전체 점검:」 칸(처음 목적 · 후속 단계 · 이미 정한 것 · 발견 사항" + (" · 한계" if debt.get("넘긴 단계") == BUILD_STAGES[-1] else "") + ")을 써서 앞으로의 일과 이미 정한 것을 한 번 짚어 보이십시오. 칸을 보이면 이 일은 풀립니다."]


FINDING_WORD = re.compile(r"발견\s*사항\s*(?:은|는|이|가|을|를|:|：)?\s*(.*)")
NO_FINDING = re.compile(r"없|못|않|아님")
QUESTION_SENT = re.compile(r"[^.!?？。\n]*[?？]")
SUB_LINE = re.compile(r"^[\s>*\-·]*(?:" + "|".join(SUB) + r")")


# shortcut: 한 줄 「전체 점검」에 발견 사항이 있는지는 「발견 사항」이라는 낱말 뒤의 글이 「없 · 못 · 않 · 아님」으로 시작하지 않는지로만 봄(낱말 없이 「지도가 낡은 것을 찾았음」만 쓴 줄은 못 가림 · 발견이 진짜 문제인지는 사람 판단), 놓침이 실측되면 꼴을 더한다, 고칠 때 = 놓침이 실측될 때 꼴을 더한다
def _line_has_finding(inline):
    m = FINDING_WORD.search(inline or "")
    rest = (m.group(1) if m else "").strip(" *-.·")
    return bool(rest) and not NO_FINDING.search(rest[:12])


def _questions(lines, rng, skip=()):
    """lines 중 rng 번호에서(skip 줄 · 칸 머리 줄 · 코드 울타리 · 「…」 인용 제외) 물음으로 끝나는 문장이 있는 줄 번호 목록."""
    out, fence = [], False
    for i in rng:
        line = lines[i]
        if line.strip().startswith("```"):
            fence = not fence
        elif not fence and i not in skip and not any(rx.match(line) for rx in LABELS.values()):
            if any(len(re.sub(r"[\W_]+", "", m.group(0))) >= 4 for m in QUESTION_SENT.finditer(QUOTE.sub("", line))):
                out.append(i)
    return out


def _asked_only_before(answer, found):
    """질문이 모두 「전체 점검」 칸보다 앞에 있나(칸 뒤에 질문이 하나도 없음) — 「제 생각」 칸 안의 물음표는 본문 질문이 아니다."""
    lines, first, *_ = _parse(answer)
    box, j = set(), first.get("제 생각")
    while j is not None and j < len(lines) and lines[j].strip():
        box.add(j)
        j += 1
    before = _questions(lines, range(0, found["idx"]), box)
    inside = [i for i in range(found["idx"] + 1, found["end"]) if not SUB_LINE.match(lines[i])]  # 칸에 이어 붙은 줄(질문이 칸 바로 다음 줄에 붙은 꼴)
    after = _questions(lines, list(inside) + list(range(found["end"], len(lines))))
    return bool(before) and not after


def audit_items(answer, verdict=None, stage=None):
    """막지 않는 나중 검사: {요구 번호: None(해당 없음) | ""(맞음) | 어긋난 까닭} · stage 가 None 이면 단계를 지키는 프로젝트가 아니라 모두 해당 없음."""
    items = {k: None for k in ("REQ-H01-29", "REQ-H01-30", "REQ-H01-31", "REQ-H01-32", "REQ-H01-33", "REQ-H01-35", "REQ-H01-36")}
    if stage is None or not (answer or "").strip():
        return items
    found, wanted = parse(answer), moments(answer, verdict)
    shut = closing(answer, stage, think=True)
    if not found and wanted and VARIANT.search(answer):
        items["REQ-H01-30"] = "살핌을 「전체 점검」이 아닌 다른 이름으로 썼음"
    elif found:
        items["REQ-H01-30"] = ""
    if not found:
        return items
    if found["form"] == "block":
        missing = [n for n in SUB[:4] if not found["sub"].get(n)]
        items["REQ-H01-31"] = f"「전체 점검」에 빠졌거나 빈 줄: {' · '.join(missing)}" if missing else ""
    none_found = ((found["sub"].get("발견 사항") or "").strip().splitlines() or [""])[0].strip().strip("-* ") in ("없음", "")  # 첫 줄만 본다: 바로 다음 줄에 붙은 질문이 값에 딸려 와 「없음」이 아닌 것으로 읽히지 않게(K1)
    lines = answer.splitlines()
    after = [l for l in lines[found["end"]:] if l.strip() and not l.strip().startswith("```")]
    if found["form"] == "block":
        items["REQ-H01-32"] = ("발견 사항이 없는데 칸을 따로 뒀음 — 「제 생각」 칸 안에 한 줄로 쓴다" if none_found else
                              "「전체 점검」 칸이 질문 바로 앞에 있지 않음" if len(after) > 1 else
                              "발견 사항이 있는데 「전체 점검」 칸이 질문보다 뒤에 있음 — 질문 바로 앞에 둔다" if _asked_only_before(answer, found) else "")
    else:
        items["REQ-H01-32"] = ("한 줄 「전체 점검」이 「제 생각」 칸 안에 있지 않음" if not found["in_think"] else
                              "발견 사항이 있는데 「전체 점검」을 「제 생각」 칸 안의 한 줄로만 씀 — 질문 바로 앞에 칸을 따로 둔다" if _line_has_finding(found["inline"]) else "")
    limit = has_limit(found)
    if limit or shut:
        items["REQ-H01-33"] = "" if limit == shut else ("마무리하는 답이 아닌데 「한계」 줄을 썼음" if limit else "마무리하는 답인데 「한계」 줄이 없음")
    if stage in BUILD_STAGES + (DEPLOY_STAGE,):
        unit_end = bool(re.search(r"작업 단위[^.!?\n]{0,30}(?:끝|마쳤|완료)", answer))  # 「작업 단위 하나(로그인 화면)가 끝났습니다」처럼 이름이 끼어도 잡도록 12 → 30자(K1)
        items["REQ-H01-36"] = ("작업 단위 하나가 끝나는 답에 「한계」 줄을 썼음" if limit and unit_end and not shut else
                              "단계를 마치는 답인데 「한계」 줄이 없음" if shut and not limit else "")
        follow = found["sub"].get("후속 단계") or (found["inline"] if "후속" in found["inline"] else "")
        if follow:
            rx = FOLLOW_WORDS["deploy" if stage == DEPLOY_STAGE else "build"]
            items["REQ-H01-35"] = "" if rx.search(follow) else ("후속 단계 줄이 운영과 되돌릴 길을 보지 않음" if stage == DEPLOY_STAGE else "후속 단계 줄이 검증 · 배포를 보지 않음")
    if limit:
        text = found["sub"]["한계"]
        items["REQ-H01-29"] = "" if LIMIT_ADMIT.search(text) and LIMIT_HAND.search(text) else "「한계」 줄에 살핌의 질을 기계가 재지 못한다는 말과 다른 AI · 사용자 판단에 맡긴다는 말이 없음"
    return items
