"""F12 — 한 주제의 세부 논제 목록을 기록하는 도구. REQ-H03-100 · 102 · 103 · 112 · 115 · 116 · 117 · 118 · 120 · 121.

AI 는 주제 논의를 시작할 때 세부 논제 목록을 이 도구로 적고(`add`), 사용자의 답이나 맡김을 `answer` 로 적는다. 사용자께 새로 묻는 질문은 만들지 않는다 — 기록만 한다.
답마다 검사하지 않는다: 사용자가 구상 요약에 동의해 다음 단계로 넘어가는 순간 core/idea_confirm.py 의 확인 항목 구상-5(`idea_confirm.list_check`)가 이 파일을 읽어 `problems` 로 확인한다.
기록 파일 = 프로젝트 폴더 `세부논제목록.json`(이 도구만 씀 · core/protect_guard.py RECORD_FILES) · 읽지 못해 지나갔다는 기록 = `세부논제지나감.jsonl`.
쓰는 법: python core/topic_list.py add --project <폴더> --topic <주제> --item <세부 논제> --recommend <추천안> --discuss <권장|없음> [--ai-decided] [--impl] [--kind 기능고르기 --cases <사례와 장단점>] [--late --reason <까닭>]
        python core/topic_list.py answer --project <폴더> --topic <주제> --item <번호 또는 세부 논제> --status <정함|맡김|미정> [--decided <정한 내용>] [--record <사용자 말씀 원문>]
        python core/topic_list.py show --project <폴더> [--topic <주제>]
시험 = adapters/claude-code/test_final_f12.py. 한계 = 제작 기록.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

import spoken_log
import work_plan

FILE ="세부논제목록.json"
SKIP_LOG = "세부논제지나감.jsonl"
KINDS = ("일반", "기능고르기")
DISCUSS = ("권장", "없음")
STATES = ("미정", "정함", "맡김")


def _now():
    return datetime.now().isoformat(timespec="seconds")


def load(project):
    """→ (목록 {주제: {"줄": [...]}}, 읽기 실패 까닭 또는 None). 파일이 없으면 ({}, "없음"), 꼴이 깨졌으면 ({}, "깨짐")."""
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return {}, "없음"
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        topics = data["주제"]
        if not isinstance(topics, dict) or not all(isinstance(t, dict) and isinstance(t.get("줄"), list) and all(isinstance(i, dict) for i in t["줄"]) for t in topics.values()):
            raise ValueError("주제 꼴")
        return topics, None
    except (OSError, ValueError, KeyError, TypeError) as _err:  # 주제 목록이 깨졌으면 빈 목록과 「깨짐」 을 돌려 부르는 쪽이 알린다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("topic_list:load", _err, project)
        return {}, "깨짐"


def _save(project, topics):
    with open(os.path.join(project, FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"주제": topics}, f, ensure_ascii=False, indent=2)
        f.write("\n")


def note_skip(project, reason):
    """목록을 읽지 못해(파일 없음 · 꼴이 깨짐) 확인하지 않고 지나갔다는 것을 기록한다(REQ-H03-121). 같은 까닭이 바로 앞에 있으면 또 적지 않는다."""
    path = os.path.join(project, SKIP_LOG)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            last = [x for x in f.read().splitlines() if x.strip()][-1:]
        if last and json.loads(last[0]).get("까닭") == reason:
            return
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("topic_list:note_skip", _err, project)
        pass  # 마지막 줄을 못 읽거나 깨졌으면 같은 까닭의 중복 검사를 건너뛰고 아래에서 새 줄을 덧붙인다
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": _now(), "까닭": reason, "뜻": "세부 논제 목록을 읽지 못해 확인하지 않고 지나감"}, ensure_ascii=False) + "\n")


def item_problems(item):
    """줄 하나의 빈 칸 · 어긋난 칸 → 문제 글 목록(없으면 빈 목록). 칸에 든 글이 알맞은지는 보지 않는다 — 비지 않았는지 · 정해진 값인지만 본다."""
    name = f"세부 논제 「{str(item.get('논제', '')).strip() or '(이름 없음)'}」"
    out = []
    if not str(item.get("논제", "")).strip():
        out.append("세부 논제 줄에 논제 이름이 없음")
    kind = item.get("종류")
    if kind not in KINDS:
        out.append(f"{name} 의 줄 종류가 「{kind}」 — {' · '.join(KINDS)} 가운데 하나로 적음")
    elif kind == "일반" and not str(item.get("추천", "")).strip():
        out.append(f"{name} 에 추천안이 없음 — 줄마다 AI 의 추천안을 적음(사용자가 처음부터 판단해야 하지 않도록)")
    elif kind == "기능고르기":
        if not str(item.get("사례장단점", "")).strip():
            out.append(f"{name} 은 기능을 고르는 줄인데 사례와 장단점이 없음 — 사례와 장단점만 적음")
        if str(item.get("추천", "")).strip():
            out.append(f"{name} 은 기능을 고르는 줄인데 추천이 적혀 있음 — 넣을 기능의 추천은 사용자가 요청할 때만 보이므로 추천 칸을 비움")
    if not isinstance(item.get("제가정한것"), bool):
        out.append(f"{name} 에 「제가 정한 것」 표시가 없음 — 사용자가 정할 영역이 아니라 AI 가 정한 줄이면 `--ai-decided` 로 적음")
    if item.get("논의권장") not in DISCUSS:
        out.append(f"{name} 에 「논의 권장」 표시가 없음 — 주제와 같은 기준으로 권장 또는 없음을 적음")
    state, decided = item.get("상태"), str(item.get("정한내용", "")).strip()
    if state not in STATES:
        out.append(f"{name} 의 상태가 「{state}」 — {' · '.join(STATES)} 가운데 하나")
    elif state in ("정함", "맡김") and not decided:
        out.append(f"{name} 이 {state} 인데 정한 내용이 없음 — AI 가 정한 내용을 적어 사용자께 알림(`topic_list.py answer --decided`)")
    elif state == "미정" and decided:
        out.append(f"{name} 은 답을 받지 못한 미정인데 정한 내용이 적혀 있음 — 답이 없는 줄을 맡긴 것으로 처리하지 않음")
    if item.get("뒤에더함"):
        if not str(item.get("까닭", "")).strip():
            out.append(f"{name} 은 목록을 보인 뒤에 더한 줄인데 새로 생긴 까닭이 없음 — `add --late --reason` 으로 까닭을 적음")
        if not item.get("남은목록보임"):
            out.append(f"{name} 을 더한 뒤 남은 세부 논제를 다시 한 번에 보이지 않았음 — `add --late` 가 알려 주는 남은 목록을 사용자께 한 번에 보임")
    return out


# shortcut: 논의가 시작된 때를 「그 줄의 답으로 적은 사용자 말씀의 번호」로만 봄(답을 도구로 적지 않은 논의 · 답이 적히기 전의 논의는 순서를 못 가림 · 뒤에 더한 줄은 따로 보지 않음), 고칠 때 = 주제별 첫 논의 기록이 따로 남게 될 때
def late_list_problems(project, name, topic):
    """REQ-H03-100: 주제 「name」 의 세부 논제 목록이 그 줄의 답(사용자 말씀)보다 먼저 만들어졌는지 말씀 번호로 대조한다 → 문제 글 목록.
    줄을 더한 때의 말씀 수(`더한때말씀`)가 그 줄의 답 말씀 번호 이상이면 답을 받은 뒤에 만든 목록이다. 순서 표시가 없는 옛 꼴 줄은 막지 않고 지나가며 기록한다(REQ-H03-121)."""
    late, unmarked = [], False
    for item in topic["줄"]:
        said = item.get("말씀")
        if item.get("뒤에더함") or item.get("가져옴") or not isinstance(said, int) or isinstance(said, bool):  # 가져옴 = 가져온 문서에서 이미 정한 줄(이 대화에서 목록을 먼저 보일 논의가 없었다)
            continue
        mark = item.get("더한때말씀")
        if not isinstance(mark, int) or isinstance(mark, bool):
            unmarked = True
        elif said <= mark:
            late.append(f"「{str(item.get('논제', '')).strip()}」(답 말씀 {said} · 목록을 만든 때 말씀 {mark}개)")
    if unmarked:
        note_skip(project, "순서 표시 없음")
    if not late:
        return []
    return [f"주제 「{name}」 의 세부 논제 목록이 사용자 답을 받은 뒤에 만들어졌습니다: {' · '.join(late[:5])} — 논의를 시작할 때 목록을 먼저 보이지 않은 채 논의가 끝난 것입니다. "
            f"무엇을 하면 되나: 사용자께 이 주제의 세부 논제 목록을 쉬운 말로 지금 보이고 정한 것이 맞는지 다시 확인받은 뒤, 받은 새 말씀을 그대로 "
            f"`python core/topic_list.py answer --topic {name} --item <번호> --status <정함|맡김> --decided <정한 내용> --record <새 말씀 원문>` 으로 줄마다 다시 적고 같은 동의를 다시 여쭙니다. "
            f"단, 가져온 문서(이름이 「가져온」 으로 시작하는 파일)에서 이미 정한 줄이면 다시 여쭙지 않고, 그 문서를 이어 가자고 하신 말씀으로 같은 명령 끝에 `--imported <그 파일 이름>` 을 붙여 적습니다"]


def problems(project, picked, undecided_lines):
    """확정 지점의 확인(구상-5). picked = 구상 요약 「논의 주제」 표에서 [(주제 이름, 결과)] · undecided_lines = 구상 요약 「미정」 칸의 줄 목록.
    목록 파일이 깨졌거나, 목록 도구가 생기기 전에 시작한 옛 꼴 프로젝트(흐름 표시가 없음)에 파일이 없으면 되돌리지 않고 지나가며 기록한다(REQ-H03-121).
    흐름이 켜진 프로젝트(새 설치)에서 논의한 주제가 있는데 목록 파일이 아예 없으면 거절한다(REQ-H03-100 ·  통제 요구 — 목록을 먼저 보이지 않은 채 논의가 끝난 것). → 문제 글 목록."""
    topics, err = load(project)
    if err:
        discussed = [name for name, result in picked if result == "논의함"]
        if discussed and err == "없음" and os.path.exists(os.path.join(project, work_plan.FLOW_MARK)):  # 새 설치가 남기는 표시만 본다(단계동의.json 은 이 확인을 한 번 지난 프로젝트에도 생겨 옛 꼴을 가르지 못한다)
            return [f"논의한 주제 {len(discussed)}개({' · '.join(discussed[:5])})의 세부 논제 목록 기록이 아예 없습니다 — 주제 논의를 시작할 때 AI 가 세부 논제의 목록을 먼저 보이고 도구로 남겨야 합니다. "
                    "`python core/topic_list.py add --project <폴더> --topic <주제> --item <세부 논제> --recommend <추천안> --discuss <권장|없음>` 로 논의한 주제마다 세부 논제를 줄마다 적고, 이미 받은 답은 `topic_list.py answer` 로 적은 뒤 다시 동의를 여쭙니다"]
        if discussed:
            note_skip(project, err)
        return []
    out = []
    for name, result in picked:
        if result == "논의함" and not topics.get(name, {}).get("줄"):
            out.append(f"고른 주제 「{name}」 의 세부 논제 목록 기록이 없음 — 논의를 시작할 때 `python core/topic_list.py add` 로 이 주제의 세부 논제를 줄마다 추천안과 함께 적음")
        elif result == "논의함":
            out += late_list_problems(project, name, topics[name])
    for name, topic in topics.items():
        for item in topic["줄"]:
            out += [f"세부 논제 목록 「{name}」 — {p}" for p in item_problems(item)]
            if item.get("상태") == "미정" and not any(str(item.get("논제", "")).strip() in line for line in undecided_lines):
                out.append(f"세부 논제 목록 「{name}」 의 「{item.get('논제')}」 은 답을 받지 못했음 — 맡긴 것으로 두지 않고, 구상 요약 「미정」 칸에 「{item.get('논제')} — 추천안: …」 으로 적어 요약 확인 때 한 번에 여쭙니다"
                           "(사용자가 나중에 정하겠다고 하셨으면 「— 나중에 정하기로 하심 〔말씀 N〕」). 이미 답을 받았으면 `topic_list.py answer` 로 적음")
    return out


def summary_line(project):
    """확정 전에 보이는 글에 붙일 한 줄(목록이 있을 때만): 논의 권장 · 기능 고르기 줄 수와 이름."""
    topics, err = load(project)
    items = [i for t in topics.values() for i in t["줄"]] if not err else []
    if not items:
        return ""
    rec = [str(i.get("논제")) for i in items if i.get("논의권장") == "권장"]
    pick = [str(i.get("논제")) for i in items if i.get("종류") == "기능고르기"]
    return (f"6. 세부 논제 목록 {len(items)}줄: 논의 권장 {len(rec)}줄({' · '.join(rec[:5]) or '없음'}) · 기능 고르기 {len(pick)}줄({' · '.join(pick[:5]) or '없음'} — 사례와 장단점만 적었고 넣을 기능의 추천은 요청하실 때 보입니다)")


def impl_decisions(project):
    """REQ-H03-91: 구현 방식 줄(`add --impl`)로 적고 정해진(정함 · 맡김) 줄의 (주제, 논제, 정한 내용) 목록. 사용자가 뒤에 고친 줄은 고친 값이 들어 있다(user_amend 가 정한 내용을 바꿈)."""
    topics, err = load(project)
    if err:
        return []
    return [(n, str(i.get("논제", "")).strip(), str(i.get("정한내용", "")).strip()) for n, t in topics.items() for i in t["줄"]
            if i.get("구현방식") is True and i.get("상태") in ("정함", "맡김") and str(i.get("정한내용", "")).strip()]


def ai_decided(project):
    """목록에서 AI 가 정한 줄(제가 정한 것)의 글 목록."""
    topics, err = load(project)
    return [f"{n}: {i.get('논제')}={i.get('정한내용')}" for n, t in topics.items() for i in t["줄"] if i.get("제가정한것") is True and i.get("상태") == "정함"] if not err else []


def unanswered(project):
    topics, err = load(project)
    return [f"{i.get('논제')}(추천 {i.get('추천') or '-'})" for t in topics.values() for i in t["줄"] if i.get("상태") == "미정"] if not err else []


def _find(topic, key):
    lines = topic["줄"]
    if str(key).isdigit() and 1 <= int(key) <= len(lines):
        return lines[int(key) - 1]
    return next((i for i in lines if str(i.get("논제", "")).strip() == str(key).strip()), None)


def _fail(msg):
    print(msg)
    return 1


def cmd_add(a):
    topics, err = load(a.project)
    if err == "깨짐":
        return _fail("세부논제목록.json 의 꼴이 깨져 더하지 않았습니다 — 파일을 지우거나 고치지 말고 사용자께 알려 주세요(이 파일은 이 도구만 씁니다).")
    topic = topics.setdefault(a.topic, {"줄": []})
    old = _find(topic, a.item)
    item = dict(old) if old else {"상태": "미정", "정한내용": ""}
    if "더한때말씀" not in item:  # REQ-H03-100: 이 줄을 목록에 더한 순간까지 쌓인 사용자 말씀 수 — 그 줄의 답이 이 번호보다 뒤여야 「목록을 먼저 보인 것」(말씀 기록은 쌓기만 하므로 순서가 남는다)
        item["더한때말씀"] = max((r["n"] for r in spoken_log.read(a.project)), default=0)
    item.update({"논제": a.item.strip(), "종류": a.kind, "추천": (a.recommend or "").strip(), "사례장단점": (a.cases or "").strip(), "제가정한것": bool(a.ai_decided), "논의권장": a.discuss, "구현방식": bool(a.impl)})
    if a.ai_decided:
        item.update({"상태": "정함", "정한내용": (a.decided or item["추천"]).strip(), "정한이": "AI"})
    if a.late:
        if not topic["줄"]:
            return _fail(f"주제 「{a.topic}」 에 처음 목록이 없어 「뒤에 더한 줄」 로 적을 수 없습니다 — `--late` 없이 처음 목록으로 적습니다.")
        item.update({"뒤에더함": True, "까닭": (a.reason or "").strip(), "남은목록보임": True})
    bad = item_problems(item)
    if bad:
        return _fail("적지 않았습니다 — " + " / ".join(bad))
    if old is None:
        topic["줄"].append(item)
    else:
        topic["줄"][topic["줄"].index(old)] = item
    _save(a.project, topics)
    print(f"세부 논제 「{item['논제']}」 를 주제 「{a.topic}」 목록에 적었습니다.")
    if a.late:
        left = [f"{i.get('논제')}(추천 {i.get('추천') or '-'})" for i in topic["줄"] if i.get("상태") == "미정" and i.get("논제") != item["논제"]]
        print(f"새로 생긴 세부 논제와 까닭을 사용자께 밝히고, 남은 세부 논제를 한 번에 다시 보입니다: {' · '.join(left) if left else '남은 것 없음'}")
    return 0


# shortcut: 정한 내용의 두 글자 이상 낱말 가운데 절반 이상이 가져온 파일에 있으면 그 파일에서 온 것으로 봄(뜻까지는 못 가림), 고칠 때 = 가져온 문서에 없는 내용이 이 길로 지나간 일이 실측될 때
def _imported_problem(project, name, decided):
    """--imported 로 적을 수 있는가 → 거절 까닭(되면 빈 글). 파일 이름이 「가져온」 으로 시작하고 프로젝트에 있으며, 정한 내용이 그 파일에서 온 것이어야 한다."""
    path = os.path.join(project, name)
    if not os.path.basename(name).startswith("가져온") or not os.path.isfile(path):
        return f"가져온 문서 「{name}」 이 프로젝트에 없습니다 — 이름이 「가져온」 으로 시작하는 파일만 씁니다. 가져온 문서에서 정한 줄이 아니면 `--imported` 없이 사용자께 여쭤 받은 말씀으로 적습니다."
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        doc = re.sub(r"\s+", "", f.read())
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", decided)]
    found = [w for w in words if w in doc]
    if not words or len(found) * 2 < len(words):
        return f"정한 내용이 「{name}」 에서 온 것으로 보이지 않습니다(낱말 {len(words)}개 가운데 {len(found)}개만 있음) — 가져온 문서에 없는 내용은 사용자께 여쭤 받은 말씀으로 적습니다."
    return ""


def cmd_answer(a):
    topics, err = load(a.project)
    if err:
        return _fail("세부논제목록.json 을 읽지 못했습니다(" + err + ") — `topic_list.py add` 로 먼저 목록을 적습니다.")
    topic = topics.get(a.topic)
    item = _find(topic, a.item) if topic else None
    if item is None:
        return _fail(f"주제 「{a.topic}」 에 「{a.item}」 줄이 없습니다 — `topic_list.py show` 로 목록을 봅니다.")
    if item.get("제가정한것") is True:
        return _fail("이 줄은 AI 가 정한 것입니다 — 사용자께서 바꾸시는 것이면 `python core/user_amend.py decided` 로 뒤집습니다(전 · 후가 기록됩니다).")
    decided = (a.decided or "").strip()
    word_n = None
    if a.status in ("정함", "맡김"):
        if not decided:
            return _fail("정한 내용이 비어 있습니다 — AI 가 정한 내용(맡기신 경우) 또는 사용자가 고르신 내용을 `--decided` 로 적습니다.")
        if spoken_log.read(a.project):
            heard = spoken_log.find_whole(a.project, a.record or "")
            if not heard:
                return _fail("받은 사용자 말씀을 한 글자도 빼지 말고 그대로 `--record` 에 적어야 합니다(말씀기록.jsonl 에 그 말씀이 통째로 없습니다). AI 가 말씀을 지어 적지 않습니다.")
            word_n = max(r["n"] for r in heard)
    elif decided:
        return _fail("답을 받지 못한 미정에는 정한 내용을 적지 않습니다 — 답이 없는 줄을 맡긴 것으로 처리하지 않습니다.")
    if a.imported:
        why = _imported_problem(a.project, a.imported, decided)
        if why:
            return _fail(why)
        item["가져옴"] = a.imported
    item.update({"상태": a.status, "정한내용": decided, "정한이": "사용자" if a.status == "정함" else ("AI(맡김)" if a.status == "맡김" else ""), "말씀": word_n, "at": _now()})
    _save(a.project, topics)
    print(f"「{item['논제']}」 를 {a.status} 로 적었습니다." + (" 맡기신 내용은 정한 내용으로 사용자께 알려 주세요." if a.status == "맡김" else ""))
    return 0


def cmd_show(a):
    topics, err = load(a.project)
    if err:
        print(f"세부 논제 목록이 없습니다({err}).")
        return 0
    for name, topic in topics.items():
        if a.topic and name != a.topic:
            continue
        print(f"[{name}]")
        for n, i in enumerate(topic["줄"], 1):
            mark = " · ".join(x for x in (("제가 정한 것" if i.get("제가정한것") else ""), ("논의 권장" if i.get("논의권장") == "권장" else ""), ("기능 고르기" if i.get("종류") == "기능고르기" else ""), ("뒤에 더함: " + str(i.get("까닭")) if i.get("뒤에더함") else "")) if x)
            print(f"  {n}. {i.get('논제')} | 추천: {i.get('추천') or '(사례와 장단점: ' + str(i.get('사례장단점')) + ')'} | {i.get('상태')}{' · ' + str(i.get('정한내용')) if i.get('정한내용') else ''}{' | ' + mark if mark else ''}")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="topic_list.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    add.add_argument("--project", default=".")
    add.add_argument("--topic", required=True)
    add.add_argument("--item", required=True)
    add.add_argument("--recommend", default="")
    add.add_argument("--kind", default="일반", choices=KINDS)
    add.add_argument("--cases", default="")
    add.add_argument("--discuss", default=None)
    add.add_argument("--ai-decided", action="store_true")
    add.add_argument("--impl", action="store_true")  # REQ-H03-91: 이 세부 논제가 구현 방식(서버 · 저장 방식 · 쓰는 도구)을 정하는 줄 — 정해지면 사람용 명세 「프로젝트 제약」 에 남아야 한다
    add.add_argument("--decided", default="")
    add.add_argument("--late", action="store_true")
    add.add_argument("--reason", default="")
    ans = sub.add_parser("answer")
    ans.add_argument("--project", default=".")
    ans.add_argument("--topic", required=True)
    ans.add_argument("--item", required=True)
    ans.add_argument("--status", required=True, choices=STATES)
    ans.add_argument("--decided", default="")
    ans.add_argument("--record", default="")
    ans.add_argument("--imported", default="")  # 가져온 문서에서 이미 정한 줄(파일 이름) — 늦은 목록 검사(REQ-H03-100)에서 뺀다
    show = sub.add_parser("show")
    show.add_argument("--project", default=".")
    show.add_argument("--topic", default="")
    a = p.parse_args(argv)
    if not os.path.isdir(a.project):
        return _fail(f"프로젝트 폴더가 없습니다: {a.project}")
    return {"add": cmd_add, "answer": cmd_answer, "show": cmd_show}[a.cmd](a)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
