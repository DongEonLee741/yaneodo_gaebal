"""F28 — 사용자가 고치는 명령. REQ-H01-46 · REQ-H03-34 · 69 · 85 · REQ-H04-21 · REQ-H05-21.

사용자가 구상 요약 · 추천안 · 맡긴 주제 · 사람용 명세의 AI 해석 · 「제가 정한 것」 · 설계 계획의 한 줄을 고치라고 말씀하시면, AI 는 파일을 직접 고치지 않고 이 명령 하나로 고친다.
이 명령은 사용자 말씀을 말씀기록과 맞춰 보고(core/spoken_log.py fresh_last) · 줄을 고치고 · 고치기 전과 후를 `고친기록.jsonl` 에 따로 남기고 · 그 줄의 승인 상태를 `다시확인.json` 에 「다시 확인」 으로 돌려 놓는다.
구상 요약 쪽의 다시 확인은 사용자가 고친 뒤의 요약을 보고 새로 승인하시는 말씀(구상 요약 동의 때 받는 그 한 번)으로 풀린다 — 새 질문을 만들지 않는다: core/idea_confirm.py 구상-11 이 확정 지점에서 보고, 동의가 받아지면 core/idea_check.py advance 가 `settle` 로 닫는다.
승인된 문서(사람용명세.md · 기계용명세.json · 설계계획.md 가 승인.json 에 있을 때)는 이 명령이 고치지 않는다 — 승인 뒤의 작은 고침은 `spec_pipeline.py amend` · 큰 변경은 변경 요청으로 간다(core/small_amend.py). 승인 전에는 막지 않는다(REQ-H05-21).
쓰는 법: python core/user_amend.py edit --project <폴더> --target <구상요약|추천안|AI해석|설계계획> --find <고칠 줄에 든 글> --new <새 줄 전체> --record <사용자 말씀 원문>
        python core/user_amend.py decided --project <폴더> --topic <주제> --item <번호 또는 세부 논제> --new <사용자가 정하신 내용> --record <말씀>   (AI 가 정한 세부 논제를 뒤집음)
        python core/user_amend.py decided --project <폴더> --topic 기술결정 --item <결정 이름> --new <사용자가 정하신 값> --record <말씀>   (tech-decide 로 AI 가 정한 기술 결정을 뒤집음 · K5)
        python core/user_amend.py to-talk --project <폴더> --topic <주제> --record <말씀>   (맡긴 주제를 논의 주제로 옮김)
        python core/user_amend.py list --project <폴더>   (제가 정한 것 · 다시 확인할 줄을 보임)
시험 = adapters/claude-code/test_final_f28.py. 한계 = 제작 기록.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

import spoken_log

LOG = "고친기록.jsonl"
PENDING = "다시확인.json"
LINK = re.compile(r"〔\s*말씀\s*\d+\s*〕")
TARGETS = {"구상요약": "구상요약.md", "추천안": "구상요약.md", "AI해석": "사람용명세.md", "설계계획": "설계계획.md"}
APPROVAL_ITEM = {"사람용명세.md": "기계용명세", "설계계획.md": "설계계획"}  # 승인.json 의 어느 항목이 이 파일을 잠그는가(core/protect_guard.py BASELINE_FILES 와 같다)
RECOMMEND_SECTIONS = ("미정", "어떻게 만들지")


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _fail(msg):
    print(msg)
    return 1


def _append(project, row):
    with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _pending_all(project):
    try:
        with open(os.path.join(project, PENDING), encoding="utf-8") as f:
            rows = json.load(f)["줄"]
        return [r for r in rows if isinstance(r, dict)]
    except (OSError, ValueError, KeyError, TypeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("user_amend:_pending_all", _err, project)
        return []  # 대기 기록을 못 읽으면 빈 목록이다 · 이어서 처리할 줄이 없는 것으로 보인다(더 이어 가지 않는 쪽)


def _save_pending(project, rows):
    with open(os.path.join(project, PENDING), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"줄": rows}, f, ensure_ascii=False, indent=2)
        f.write("\n")


def pending(project):
    """아직 다시 확인받지 않은 고친 줄 목록."""
    return [r for r in _pending_all(project) if r.get("상태") == "다시 확인"]


def _mark(project, target, file, before, after, word):
    rows = _pending_all(project)
    rows.append({"id": max([r.get("id", 0) for r in rows], default=0) + 1, "대상": target, "파일": file, "전": before, "후": after, "말씀": word, "상태": "다시 확인", "at": _now()})
    _save_pending(project, rows)


def settle(project, n):
    """구상 요약 동의 말씀 n 이 받아졌을 때, 그 말씀보다 앞서 고친 줄(구상 요약 쪽)의 다시 확인을 닫는다 → 닫은 수. 사람용 명세 · 설계 계획 줄은 그 문서를 승인할 때 새 판으로 확인되므로 여기서 닫지 않는다."""
    rows, closed = _pending_all(project), 0
    for r in rows:
        if r.get("상태") == "다시 확인" and r.get("파일") == "구상요약.md" and (r.get("말씀") is None or r["말씀"] < n):
            r.update({"상태": "확인됨", "확인한 말씀": n, "확인한 때": _now()})
            closed += 1
    if closed:
        _save_pending(project, rows)
    return closed


def problems(project, latest_n):
    """확정 지점의 확인(구상-11): 고치신 말씀이 가장 나중 말씀이면 — 고친 뒤 요약을 보이고 새로 승인 말씀을 받지 않았다 — 다시 확인이 안 된 것이다."""
    return [f"사용자께서 고치신 구상 요약의 줄 「{r.get('후', '')[:40]}」 이 아직 다시 확인받지 않았음 — 고친 뒤의 구상 요약을 사용자께 보이고(확정 전에 확인하실 것에 이 줄이 나옴) 승인 말씀을 새로 받은 뒤 받은 말씀 그대로 이 명령을 다시 부릅니다(요약 승인과 같은 한 번의 질문입니다)"
            for r in pending(project) if r.get("파일") == "구상요약.md" and isinstance(r.get("말씀"), int) and r["말씀"] >= latest_n]


def summary_line(project):
    rows = [r for r in pending(project)]
    if not rows:
        return ""
    return f"7. 고치라고 하셔서 제가 고친 줄 {len(rows)}개(다시 확인): " + " · ".join(f"{r.get('대상')} 「{str(r.get('후', ''))[:30]}」" for r in rows[:5]) + (f" 외 {len(rows) - 5}개" if len(rows) > 5 else "") + " — 맞게 고쳤는지 봐 주세요."


def _word(project, record):
    """→ (말씀 번호 또는 None, 안 되는 까닭 또는 None). 말씀기록이 있으면 가장 나중 사용자 말씀과 통째로 같아야 하고, 없으면(말씀을 쌓지 않는 환경) 번호 없이 받는다."""
    if not spoken_log.read(project):
        return None, None
    last, why = spoken_log.fresh_last(project, record)
    return (last["n"], None) if last else (None, why)


def _read_lines(path):
    with open(path, encoding="utf-8", newline="") as f:
        raw = f.read()
    bom = raw.startswith("﻿")
    return (raw[1:] if bom else raw).splitlines(keepends=True), bom


def _write_lines(path, lines, bom):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(("﻿" if bom else "") + "".join(lines))


def _sections_of(lines):
    cur, out = None, []
    for line in lines:
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
        out.append(cur)
    return out


def _approved(project, file):
    item = APPROVAL_ITEM.get(file)
    if not item:
        return False
    try:
        with open(os.path.join(project, "승인.json"), encoding="utf-8") as f:
            return item in json.load(f)
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("user_amend:_approved", _err, project)
        return False  # 승인 기록을 못 읽으면 승인되지 않은 것(False)으로 본다(더 막는 쪽)


def cmd_edit(a):
    file = TARGETS[a.target]
    path = os.path.join(a.project, file)
    if not os.path.exists(path):
        return _fail(f"{file} 가 프로젝트 폴더에 없습니다 — 고칠 문서가 아직 없습니다.")
    if _approved(a.project, file):
        return _fail(f"{file} 는 이미 승인된 문서라 이 명령으로 고치지 않습니다 — 오타 · 낱말 · 한 줄의 작은 어긋남이면 사용자께 전과 후를 보이고 `spec_pipeline.py amend` 로, "
                     "내용이 크게 바뀌면 사용자께 무엇이 바뀌는지 알리고 변경 요청과 재승인으로 갑니다.")
    if not a.new.strip() or "\n" in a.new.strip():
        return _fail("--new 는 새 줄 전체(한 줄)여야 합니다.")
    word, why = _word(a.project, a.record)
    if why:
        return _fail("고치지 않았습니다: " + why)
    lines, bom = _read_lines(path)
    secs = _sections_of(lines)
    hits = [i for i, line in enumerate(lines) if a.find in line.rstrip("\r\n") and not line.startswith("#") and secs[i] != "사용자 확인"]
    if a.target == "AI해석":
        hits = [i for i in hits if "AI 해석" in lines[i]]
    if a.target == "추천안":
        hits = [i for i in hits if secs[i] in RECOMMEND_SECTIONS]
    if len(hits) != 1:
        return _fail(f"고치지 않았습니다: 「{a.find}」 이 들어 있는 {'고칠 수 있는 ' if a.target != '구상요약' else ''}줄이 {len(hits)}개입니다 — 정확히 한 줄만 맞도록 더 긴 글을 `--find` 에 적습니다"
                     + ("(AI 해석 줄만 고칠 수 있습니다)" if a.target == "AI해석" else "(추천안은 구상 요약의 「미정」 · 「어떻게 만들지」 칸 줄만 고칠 수 있습니다)" if a.target == "추천안" else "(「사용자 확인」 칸은 이 명령으로 고치지 않습니다)"))
    i = hits[0]
    before = lines[i].rstrip("\r\n")
    ending = lines[i][len(before):] or "\n"
    new = a.new.strip()
    if LINK.search(before) and not LINK.search(new) and word is not None:
        new += f" 〔말씀 {word}〕"  # 사용자 말씀을 따르는 줄이었으면 고치신 말씀을 가리킨다(구상 요약이 확인받은 뒤 바뀐 줄을 알아보는 기존 검사와 맞물림)
    lines[i] = new + ending
    _write_lines(path, lines, bom)
    _append(a.project, {"at": _now(), "명령": "edit", "대상": a.target, "파일": file, "줄": i + 1, "전": before, "후": new, "말씀": word, "말씀 원문": a.record})
    _mark(a.project, a.target, file, before, new, word)
    print(f"{file} {i + 1}번째 줄을 고쳤습니다(전 · 후는 {LOG} 에 남았고 이 줄은 「다시 확인」 상태입니다).\n  전: {before}\n  후: {new}")
    print("고친 뒤의 모습을 사용자께 쉬운 말로 보이고, 구상 요약이면 요약 승인을 한 번에 여쭙니다(새 질문을 더하지 않습니다)." if file == "구상요약.md" else f"{file} 는 아직 승인 전이라 승인받을 때 새 판으로 확인됩니다.")
    return 0


def _list_decided(project):
    """사용자께 보일 「제가 정한 것」 목록 → [(꼬리표, 글)]: 구상 요약 「어떻게 만들지」 의 `AI 가 정한 것:` 줄과 세부 논제 목록에서 AI 가 정한 줄."""
    import topic_list
    out = []
    try:
        lines, _ = _read_lines(os.path.join(project, "구상요약.md"))
        secs = _sections_of(lines)
        out += [("구상요약", ln.strip()) for ln, sec in zip(lines, secs) if sec == "어떻게 만들지" and re.match(r"^[-*]?\s*AI 가 정한 것\s*[:：]", ln)]
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("user_amend:_list_decided", _err, project)
        pass  # 구상요약.md 를 못 읽으면 그 문서의 「AI 가 정한 것」 줄을 모으지 않는다(문서가 없을 때와 같다)
    topics, err = topic_list.load(project)
    if not err:
        out += [("세부논제", f"{name} / {item.get('논제')} = {item.get('정한내용')}") for name, topic in topics.items() for item in topic["줄"] if item.get("제가정한것") is True and item.get("상태") == "정함"]
    import tech_decision  # K5 REQ-H01-46: 구현 중 tech-decide 로 AI 가 정한 기술 결정도 사용자가 뒤집을 목록에 든다
    out += [("기술결정", f"{e['이름']} = {e.get('값') or '(값 없음)'} (까닭: {e.get('까닭', '')})") for e in tech_decision.ai_decided(project)]
    return out


def _decided_tech(a):
    """K5 REQ-H01-46: `decided --topic 기술결정 --item <결정 이름>` — AI 가 tech-decide 로 정한 기술 결정을 사용자 말씀대로 뒤집는다."""
    import tech_decision
    if not a.new.strip():
        return _fail("사용자께서 정하신 내용(--new)이 비어 있습니다.")
    word, why = _word(a.project, a.record)
    if why:
        return _fail("뒤집지 않았습니다: " + why)
    before, why = tech_decision.reverse(a.project, a.item, a.new.strip(), word)
    if why:
        return _fail("뒤집지 않았습니다: " + why)
    _append(a.project, {"at": _now(), "명령": "decided", "대상": "기술결정", "파일": tech_decision.LOG, "논제": a.item, "전": before, "후": a.new.strip(), "말씀": word, "말씀 원문": a.record})
    print(f"기술 결정 「{a.item}」 을 사용자께서 정하신 내용으로 뒤집었습니다(전: {before} → 후: {a.new.strip()} · {LOG} 에 남음 · 이제 AI 가 다른 값으로 바꾸지 못합니다).")
    return 0


def cmd_decided(a):
    import topic_list
    if a.topic == "기술결정":
        return _decided_tech(a)
    topics, err = topic_list.load(a.project)
    if err:
        return _fail("세부논제목록.json 을 읽지 못했습니다(" + err + ") — 구상 요약의 「AI 가 정한 것」 줄이면 `user_amend.py edit --target 구상요약` 으로 고칩니다.")
    topic = topics.get(a.topic)
    item = topic_list._find(topic, a.item) if topic else None
    if item is None:
        return _fail(f"주제 「{a.topic}」 에 「{a.item}」 줄이 없습니다 — `user_amend.py list` 로 제가 정한 것을 봅니다.")
    if item.get("제가정한것") is not True:
        return _fail("이 줄은 AI 가 정한 것이 아닙니다(사용자께서 정하셨거나 아직 미정) — 다른 내용으로 바꾸시는 것이면 `topic_list.py answer` 로 새 말씀을 적습니다.")
    if not a.new.strip():
        return _fail("사용자께서 정하신 내용(--new)이 비어 있습니다.")
    word, why = _word(a.project, a.record)
    if why:
        return _fail("뒤집지 않았습니다: " + why)
    before = str(item.get("정한내용"))
    item.update({"제가정한것": False, "상태": "정함", "정한내용": a.new.strip(), "정한이": "사용자(뒤집음)", "말씀": word, "at": _now()})
    topic_list._save(a.project, topics)
    _append(a.project, {"at": _now(), "명령": "decided", "대상": "제가정한것", "파일": topic_list.FILE, "주제": a.topic, "논제": item.get("논제"), "전": before, "후": a.new.strip(), "말씀": word, "말씀 원문": a.record})
    print(f"「{item.get('논제')}」 를 사용자께서 정하신 내용으로 뒤집었습니다(전: {before} → 후: {a.new.strip()} · {LOG} 에 남음).")
    return 0


def cmd_to_talk(a):
    import idea_confirm
    import topic_list
    path = os.path.join(a.project, "구상요약.md")
    if not os.path.exists(path):
        return _fail("구상요약.md 가 없습니다 — 논의 주제 표가 아직 없습니다.")
    word, why = _word(a.project, a.record)
    if why:
        return _fail("옮기지 않았습니다: " + why)
    lines, bom = _read_lines(path)
    secs = _sections_of(lines)
    rows = [i for i, line in enumerate(lines) if secs[i] == "논의 주제" and line.startswith("|") and line.strip("|\r\n").split("|")[0].strip() == a.topic]
    if len(rows) != 1:
        return _fail(f"구상 요약 「논의 주제」 표에 「{a.topic}」 줄이 {len(rows)}개입니다 — 주제 이름을 표와 같게 적습니다.")
    i = rows[0]
    before = lines[i].rstrip("\r\n")
    cells = [c.strip() for c in before.strip().strip("|").split("|")]
    if len(cells) < 3 or cells[2] != "맡김":
        return _fail(f"주제 「{a.topic}」 의 결과가 「{cells[2] if len(cells) > 2 else '?'}」 이라 옮길 것이 없습니다 — 맡긴 주제만 논의 주제로 옮깁니다.")
    cells[2] = "미정"
    after = "| " + " | ".join(cells) + " |"
    lines[i] = after + (lines[i][len(before):] or "\n")
    _write_lines(path, lines, bom)
    reset = []
    topics, err = topic_list.load(a.project)
    if not err and a.topic in topics:
        for item in topics[a.topic]["줄"]:
            if item.get("상태") == "맡김":
                reset.append(f"{item.get('논제')}(맡겼던 내용: {item.get('정한내용')})")
                item.update({"상태": "미정", "정한내용": "", "정한이": "", "말씀": word, "at": _now()})
        if reset:
            topic_list._save(a.project, topics)
    _append(a.project, {"at": _now(), "명령": "to-talk", "대상": "맡김", "파일": "구상요약.md", "줄": i + 1, "전": before, "후": after, "다시 묻는 세부 논제": reset, "말씀": word, "말씀 원문": a.record})
    _mark(a.project, "맡김", "구상요약.md", before, after, word)
    print(f"주제 「{a.topic}」 를 맡김에서 논의할 주제(미정)로 옮겼습니다.\n  전: {before}\n  후: {after}" + (f"\n  다시 여쭐 세부 논제: {' · '.join(reset)}" if reset else "")
          + "\n이 주제는 논의를 시작하며 세부 논제 목록을 `topic_list.py add` 로 적습니다.")
    return 0


def cmd_list(a):
    decided = _list_decided(a.project)
    print("[제가 정한 것 — 바꾸고 싶으신 것을 말씀해 주세요]")
    for n, (tag, text) in enumerate(decided, 1):
        print(f"  {n}. ({tag}) {text}")
    if not decided:
        print("  없음")
    print("[고치신 뒤 다시 확인할 줄]")
    rows = pending(a.project)
    for r in rows:
        print(f"  - ({r.get('대상')}) {r.get('후')}")
    if not rows:
        print("  없음")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="user_amend.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("edit")
    e.add_argument("--target", required=True, choices=sorted(TARGETS))
    e.add_argument("--find", required=True)
    e.add_argument("--new", required=True)
    d = sub.add_parser("decided")
    d.add_argument("--topic", required=True)
    d.add_argument("--item", required=True)
    d.add_argument("--new", required=True)
    t = sub.add_parser("to-talk")
    t.add_argument("--topic", required=True)
    sub.add_parser("list")
    for sp in sub.choices.values():
        sp.add_argument("--project", default=".")
        if sp.prog.split()[-1] != "list":
            sp.add_argument("--record", default="")
    a = p.parse_args(argv)
    if not os.path.isdir(a.project):
        return _fail(f"프로젝트 폴더가 없습니다: {a.project}")
    return {"edit": cmd_edit, "decided": cmd_decided, "to-talk": cmd_to_talk, "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
