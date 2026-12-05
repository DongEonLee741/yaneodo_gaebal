"""G10c TG10-08 REQ-H07-247 · 248 · 251 · 253 · 262 + F23 REQ-H07-250 — 검증 계획(검증계획.csv)의 요구 줄에 적는 세 칸을 읽고 값이 맞는지 보고, 도구로 고친다.

- 확인하는 때: 기계로 못 함 요구마다 TIMES 가운데 하나(H07-251).
- 고치는 방식: 꼭 강제 요구마다 FIXES 가운데 하나(H07-262).
- 강제 수준: 강제 대상으로 바뀐 요구가 가진 수준 LEVELS 가운데 하나(H07-253). 기계로 못 함에서 바뀐 요구는 「옛 값」 에 「강제 정도: 기계로 못 함」 이 남고 수준이 적혀 있어야 한다.
- 끝의 기준(H07-247 · 248): 통제와 관련된 요구(꼭 강제)가 수준 「기록만」 이면 막는 장치가 없어 끝으로 세지 않는다(core/trust.py 가 why_not_ended · completed 에서 is_weak 로 본다). 형식 요구(강제할 만함)는 기록만이어도 끝이다.
- 올림(H07-250): 형식 요구의 수준을 기록만에서 막는 쪽(막음 · 문서 승인 때 막음)으로 올리는 일은 사용자 말씀이 있을 때만 한다 — set 이 말씀기록의 말씀 통째로를 대조하고 「고친 까닭」 에 말씀 번호를 남기며, check 가 올린 줄의 말씀을 다시 대조한다.
칸이 아예 없는 옛 검증 계획은 문제로 세지 않는다. 값이 맞는 때 · 방식인지(판단이 남는 것)는 사람 몫이고 여기서는 허용된 값인지와 비었는지만 본다.

쓰는 법(프로젝트 폴더에서):
  python core/control_levels.py check [--project <폴더>]                    문제 · 기록만인 통제 요구를 보이고 문제가 있으면 종료 코드 1
  python core/control_levels.py set --req <REQ-n> [--level <수준>] [--time <때>] [--fix <방식>] [--device <장치 파일>] [--to <강제 정도>] [--record <말씀>] [--why <까닭>]
    수준을 막음 · 문서 승인 때 막음 · 도구 추가 로 올리는 데는 이 프로젝트가 만든 장치 파일(--device)이 실제로 있어야 하고(프레임워크 폴더 안의 파일은 안 됨), 형식 요구를 기록만에서 막는 쪽으로 올리는 데는 사용자 말씀(--record)이 더 있어야 한다.
    --to 로 기계로 못 함 요구를 강제 대상으로 바꾸면 수준(--level)이 함께 있어야 하고 옛 값에 바뀐 사실이 남는다. 검증 계획의 다른 칸은 그대로 둔다.
shortcut: 알리기만 하고 끝 셈은 trust.py 가 바꾼다 · 장치 파일이 정말 그 요구를 막는지는 못 본다(있는지만), 고칠 때 = 장치 파일이 그 요구 번호를 부르는지 대조하는 길이 생길 때
부르는 곳 = core/progress.py cmd_round_report(control_counts 곁) · core/trust.py. 시험 = adapters/claude-code/test_final_g10c.py · test_final_f23.py.
"""
import argparse
import csv
import os
import re
import sys
from datetime import datetime

import ledger_io

PLAN = "검증계획.csv"
TIMES = ("프레임워크 시험", "단계가 넘어갈 때", "사용자 체험", "넘어감")
FIXES = ("결과 대조", "말씀의 뜻을 작은 AI 가 대조", "허락 창과 권한 제한", "실행 기록을 대조", "검사 코드를 보강")
LEVELS = ("막음", "문서 승인 때 막음", "기록만", "항목 추가", "시험만 추가", "도구 추가")
COLS = {"확인하는 때": TIMES, "고치는 방식": FIXES, "강제 수준": LEVELS}
DEGREES = ("꼭 강제", "강제할 만함", "기계로 못 함")
NEEDS_DEVICE = ("막음", "문서 승인 때 막음", "도구 추가")  # 기계가 막거나 하는 수준 — 그 장치 파일이 있어야 적는다
BLOCKING = ("막음", "문서 승인 때 막음")  # 기록에서 막는 쪽으로 올린 것(H07-250)
OLD_MACHINE = "강제 정도: 기계로 못 함"  # 「옛 값」 칸에 남기는 글(H07-253)
OLD_RECORD = "강제 수준: 기록만"  # 「옛 값」 칸에 남기는 글(H07-250)
WORD_MARK = "사용자 말씀 "  # 「고친 까닭」 칸의 말씀 표지 — 뒤에 번호 · 「…」 말씀 통째로


def _rows(project):
    path = os.path.join(project, PLAN)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            lines = [r for r in csv.reader(f) if r and not (r[0].startswith("#"))]
    except OSError as _err:  # 검증 계획을 못 읽으면 빈 표로 보고 부르는 쪽이 「없음」 으로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("control_levels:_rows", _err, project)
        return [], []
    if not lines:
        return [], []
    head = [c.strip() for c in lines[0]]
    return head, [dict(zip(head, r)) for r in lines[1:]]


CONTROL_WORDS = re.compile(r"승인|허락")  # K5 REQ-H07-247: 사용자의 통제를 다루는 요구 문장에 나오는 낱말
CONTROL_COL = "통제 관련"  # 검증계획.csv 에 더할 수 있는 칸 — 예 · 아니요(비면 요구 문장의 낱말로 가림)


def is_control(row):
    """K5 REQ-H07-247: 사용자의 통제와 관련된 요구(승인 · 허락)인가. 「통제 관련」 칸에 예 · 아니요가 있으면 그대로 따르고, 비어 있으면 요구 문장에 승인 · 허락 낱말이 있는지로 가린다 —
    「허락 여부 칸이 있다」 처럼 보고 형식의 칸 이름으로 나오는 경우(문장에 「칸」)는 통제 요구로 세지 않는다.
    shortcut: 낱말로만 가린다(「통제」 를 다른 낱말로 말한 요구는 놓치고 · 칸 이름 말고 다른 꼴의 형식 요구는 통제로 잘못 셀 수 있음), 고칠 때 = 요구마다 「통제 관련」 칸을 사람이 정해 두면 그 칸이 앞선다(이미 그렇게 읽음)"""
    value = (row.get(CONTROL_COL) or "").strip()
    if value in ("예", "아니요"):
        return value == "예"
    sentence = row.get("요구 문장") or ""
    return bool(CONTROL_WORDS.search(sentence)) and "칸" not in sentence


def is_weak(row):
    """통제와 관련된 요구가 수준 「기록만」 인가 — 막는 장치가 없어 끝으로 세지 않는다(trust.py 가 부른다).
    꼭 강제 요구는 모두, 강제할 만함 요구는 사용자의 통제와 관련된 것(is_control)만 해당한다(K5 REQ-H07-247). 통제와 관련 없는 형식 요구(강제할 만함)는 기록만이어도 끝이다."""
    if (row.get("강제 수준") or "").strip() != "기록만":
        return False
    degree = (row.get("강제 정도") or "").strip()
    return degree == "꼭 강제" or (degree == "강제할 만함" and is_control(row))


def raised_by_word(project, row):
    """형식 요구(강제할 만함)를 기록만에서 막는 쪽으로 올린 줄인가 → (올렸나, 말씀이 맞나). 옛 값에 「강제 수준: 기록만」 이 남고 지금 수준이 막는 쪽이면 올린 것이고, 고친 까닭의 「사용자 말씀 n: …」 가 말씀기록과 통째로 같아야 맞다."""
    import spoken_log
    if (row.get("강제 정도") or "").strip() != "강제할 만함" or OLD_RECORD not in (row.get("옛 값") or "") or (row.get("강제 수준") or "").strip() not in BLOCKING:
        return False, True
    why = row.get("고친 까닭") or ""
    at = why.rfind(WORD_MARK)
    if at < 0:
        return True, False
    rest = why[at + len(WORD_MARK):]
    num, _, said = rest.partition(":")
    said = said.split(" / ")[0].strip()
    return True, bool(said) and any(str(r.get("n")) == num.strip() for r in spoken_log.find_whole(project, said))


def problems(project):
    """→ 문제 글 목록(요구 번호와 칸 이름이 든다). 세 칸이 하나도 없는 옛 검증 계획은 빈 목록."""
    head, rows = _rows(project)
    if not any(c in head for c in COLS):
        return []
    out = []
    for r in rows:
        req, level = (r.get("요구 번호") or "").strip(), (r.get("강제 정도") or "").strip()
        for col, allowed in COLS.items():
            if col not in head:
                continue
            value = (r.get(col) or "").strip()
            if value and value not in allowed:
                out.append(f"{req}: {col} 「{value}」 은 허용된 값이 아닙니다({' · '.join(allowed)} 가운데 하나)")
        if "확인하는 때" in head and level == "기계로 못 함" and not (r.get("확인하는 때") or "").strip():
            out.append(f"{req}: 기계로 못 함 요구인데 확인하는 때가 적혀 있지 않습니다")
        if "고치는 방식" in head and level == "꼭 강제" and not (r.get("고치는 방식") or "").strip():
            out.append(f"{req}: 꼭 강제 요구인데 채워지지 않았을 때 고치는 방식이 적혀 있지 않습니다")
        if "강제 수준" in head and OLD_MACHINE in (r.get("옛 값") or "") and level in ("꼭 강제", "강제할 만함") and not (r.get("강제 수준") or "").strip():  # H07-253
            out.append(f"{req}: 기계로 못 함에서 강제 대상으로 바뀐 요구인데 강제 수준이 적혀 있지 않습니다")
        raised, heard = raised_by_word(project, r)
        if raised and not heard:  # H07-250
            out.append(f"{req}: 형식 요구를 기록만에서 막는 쪽({(r.get('강제 수준') or '').strip()})으로 올렸는데 사용자 말씀이 말씀기록에 없습니다 — 올리는 일은 사용자 말씀이 있을 때만 합니다")
    return out


def weak_ends(project):
    """통제와 관련된 요구(꼭 강제)인데 강제 수준이 「기록만」 인 요구 번호 목록."""
    head, rows = _rows(project)
    return [(r.get("요구 번호") or "").strip() for r in rows if is_weak(r)]


def report_lines(project):
    out = []
    weak = weak_ends(project)
    if weak:
        out.append(f"통제와 관련된 요구가 기록만 있어 끝으로 세지 않습니다 {len(weak)}개: " + " · ".join(weak[:5]) + (f" 외 {len(weak) - 5}개" if len(weak) > 5 else "")
                   + " — 어겼을 때 되돌리거나 막는 장치를 더하고 control_levels.py set <요구> --level 막음 --device <장치 파일> 로 수준을 올려 적으면 끝으로 셉니다.")
    bad = problems(project)
    if bad:
        out.append(f"검증 계획의 확인하는 때 · 고치는 방식 · 강제 수준에서 채워야 할 곳 {len(bad)}개: " + " / ".join(bad[:3]) + (f" 외 {len(bad) - 3}개" if len(bad) > 3 else "")
                   + " — control_levels.py set --req <요구> --time/--fix/--level 로 채웁니다.")
    return out


def _refuse(why, how):
    sys.stderr.write(f"하지 않았습니다: {why}\n할 일: {how}\n")
    return 1


def _device_ok(project, device):
    """이 프로젝트가 만든 장치 파일이 실제로 있는가(프레임워크 폴더 안의 파일은 이 프로젝트의 장치가 아니다 · enforcement 와 같은 기준)."""
    import enforcement
    return enforcement._exists(project, device) and not enforcement._in_framework(project, device)


def _source_lists(source, req):
    """근거 파일(첫 칸이 요구 번호인 csv)에 그 요구의 줄이 있는가."""
    try:
        with open(source, encoding="utf-8-sig", newline="") as f:
            return any(row and row[0].strip() == req for row in csv.reader(f))
    except FileNotFoundError:  # 근거 파일이 없으면 근거가 없는 것 · 부르는 쪽이 「근거 파일에 줄이 없습니다」 로 거절하고 알린다
        return False


def _write_plan(path, head, fields, rows):
    fields = list(fields)
    for col in ("확인하는 때", "고치는 방식", "강제 수준", "고친 표시", "옛 값", "고친 까닭", "강제 정도"):
        if col not in fields:
            fields.append(col)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        if head:
            f.write(head + "\n")
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    import end_gate  # K21: 칸을 더한 검증 계획의 칸 이름을 도구 기록에 남긴다(머리 줄 고침 대조)
    end_gate.record_table(os.path.dirname(os.path.abspath(path)), os.path.basename(path))


def was_cmd(a, path, row):
    """--was 기계로 못 함 --source <근거 파일> --why <까닭>: 이미 강제 대상(꼭 강제 · 강제할 만함)이고 수준이 적힌 줄에, 바뀌기 전 값을 옛 값에 남긴다.
    근거 파일에 그 요구의 줄이 있어야 하고(지어 적지 않게), 이미 남아 있으면 다시 적지 않는다."""
    if a.was != "기계로 못 함":
        return _refuse(f"--was 「{a.was}」 은 받지 않습니다", "--was 기계로 못 함 만 받습니다(강제 대상으로 바뀌기 전 값)")
    degree, level = (row.get("강제 정도") or "").strip(), (row.get("강제 수준") or "").strip()
    if degree not in ("꼭 강제", "강제할 만함") or not level:
        return _refuse(f"{a.req} 은 강제 대상이 아니거나 강제 수준이 비어 있습니다(강제 정도 「{degree}」 · 강제 수준 「{level}」)",
                       "기계로 못 함 요구를 바꾸는 것이면 --to 와 --level 로 바꾸십시오(그때 옛 값이 함께 남습니다)")
    if not a.source or not _source_lists(a.source, a.req):
        return _refuse(f"근거 파일(--source)에 {a.req} 의 줄이 없습니다", "바뀌기 전에 기계로 못 함이었다는 것이 적힌 파일(첫 칸이 요구 번호)을 --source 로 적어 다시 부르십시오")
    if not (a.why or "").strip():
        return _refuse("까닭(--why)이 비어 있습니다", "강제할 방법이 생긴 까닭을 한 줄로 적어 다시 부르십시오")
    if OLD_MACHINE in (row.get("옛 값") or ""):
        print(f"{a.req} 의 옛 값에 이미 「{OLD_MACHINE}」 이 있어 그대로 두었습니다.")
        return 0
    head, fields, rows = ledger_io.read_table(path)
    target = next(r for r in rows if (r.get("요구 번호") or "").strip() == a.req)
    target["옛 값"] = " → ".join(x for x in ((target.get("옛 값") or "").strip(), f"{OLD_MACHINE}(근거: {os.path.basename(a.source)})") if x)
    target["고친 까닭"] = " / ".join(x for x in ((target.get("고친 까닭") or "").strip(), a.why.strip()) if x)
    target["고친 표시"] = f"고침 · {datetime.now().isoformat(timespec='seconds')}"
    _write_plan(path, head, fields, rows)
    print(f"{a.req} 의 옛 값에 바뀌기 전 값을 남겼습니다(강제 정도 · 강제 수준은 그대로).")
    return 0


def set_cmd(a):
    path = os.path.join(a.project, PLAN)
    if not os.path.exists(path):
        return _refuse("검증계획.csv 가 없습니다", "검증 계획을 먼저 만든 뒤 다시 부르십시오")
    head, fields, rows = ledger_io.read_table(path)
    row = next((r for r in rows if (r.get("요구 번호") or "").strip() == a.req), None)
    if row is None:
        return _refuse(f"검증 계획에 요구 {a.req} 줄이 없습니다", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    for value, allowed, label in ((a.level, LEVELS, "강제 수준"), (a.time, TIMES, "확인하는 때"), (a.fix, FIXES, "고치는 방식"), (a.to, DEGREES, "강제 정도")):
        if value is not None and value not in allowed:
            return _refuse(f"{label} 「{value}」 은 허용된 값이 아닙니다", f"{' · '.join(allowed)} 가운데 하나로 다시 부르십시오")
    if a.was is not None:  # 2026-11-22 REQ-H07-253: 칸이 생기기 전에 이미 강제 대상으로 바뀐 줄에 옛 값만 근거 파일과 함께 남긴다(정도 · 수준은 바꾸지 않는다)
        return was_cmd(a, path, row)
    if not any(v is not None for v in (a.level, a.time, a.fix, a.to)):
        return _refuse("고칠 칸이 없습니다", "--level · --time · --fix · --to 가운데 하나 이상을 적어 다시 부르십시오")
    degree = a.to or (row.get("강제 정도") or "").strip()
    old_level = (row.get("강제 수준") or "").strip()
    notes = []
    if a.to and a.to != (row.get("강제 정도") or "").strip():
        if (row.get("강제 정도") or "").strip() == "기계로 못 함" and a.to in ("꼭 강제", "강제할 만함"):
            if not a.level:
                return _refuse("기계로 못 함 요구를 강제 대상으로 바꾸는데 강제 수준이 없습니다", "--level 로 수준(막음 · 문서 승인 때 막음 · 기록만 · 항목 추가 · 시험만 추가 · 도구 추가)을 함께 적어 다시 부르십시오")
            if not (a.why or "").strip():
                return _refuse("강제 대상으로 바꾸는 까닭(--why)이 비어 있습니다", "강제할 방법이 생긴 까닭을 한 줄로 적어 다시 부르십시오")
            notes.append(OLD_MACHINE)
        row["강제 정도"] = a.to
    if a.level:
        if a.level in NEEDS_DEVICE and not (a.device and _device_ok(a.project, a.device)):
            return _refuse(f"수준 「{a.level}」 은 어겼을 때 막거나 하는 장치가 있다는 뜻인데 이 프로젝트가 만든 장치 파일(--device)을 찾지 못했습니다",
                           "장치(훅 · 스크립트) 파일을 먼저 만들고 그 경로를 --device 로 적어 다시 부르십시오(프레임워크 폴더 안의 파일은 이 프로젝트의 장치가 아닙니다). 장치를 아직 못 만들면 수준을 그대로 둡니다")
        if degree == "강제할 만함" and old_level == "기록만" and a.level in BLOCKING:  # H07-250: 형식 요구를 기록에서 막는 장치로 올리는 일은 사용자 말씀이 있을 때만
            import spoken_log
            found = spoken_log.find_whole(a.project, a.record or "")
            if not found:
                return _refuse("형식 요구를 기록만에서 막는 쪽으로 올리는 일은 사용자께서 하신 말씀이 있어야 합니다(--record 가 없거나 말씀기록의 어느 말씀과도 통째로 같지 않습니다)",
                               "사용자께 이 요구를 막는 장치로 올려도 되는지 쉬운 말로 여쭙고, 하신 말씀을 한 글자도 빼지 말고 통째로 --record 에 적어 다시 부르십시오(AI 가 정해 올리지 않습니다)")
            notes.append(OLD_RECORD)
            row["고친 까닭"] = " / ".join(x for x in ((row.get("고친 까닭") or "").strip(), f"{WORD_MARK}{found[-1]['n']}: {a.record.strip()}") if x)
        elif old_level and old_level != a.level and not notes:
            notes.append(f"강제 수준: {old_level}")
        row["강제 수준"] = a.level
    if a.time:
        row["확인하는 때"] = a.time
    if a.fix:
        row["고치는 방식"] = a.fix
    if (a.why or "").strip():
        row["고친 까닭"] = " / ".join(x for x in ((row.get("고친 까닭") or "").strip(), a.why.strip()) if x)
    if notes:
        row["옛 값"] = " → ".join(x for x in ((row.get("옛 값") or "").strip(), *notes) if x)
        row["고친 표시"] = f"고침 · {datetime.now().isoformat(timespec='seconds')}"
    fields = list(fields)
    for col in ("확인하는 때", "고치는 방식", "강제 수준", "고친 표시", "옛 값", "고친 까닭", "강제 정도"):
        if col not in fields:
            fields.append(col)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        if head:
            f.write(head + "\n")
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    import end_gate  # K21: 칸을 더한 검증 계획의 칸 이름을 도구 기록에 남긴다(머리 줄 고침 대조)
    end_gate.record_table(os.path.dirname(os.path.abspath(path)), os.path.basename(path))
    print(f"{a.req} 의 칸을 고쳤습니다(검증계획.csv · 다른 칸은 그대로).")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):  # 다른 코드가 main 을 부르며 출력을 글 버퍼로 바꿔 둔 때에는 그대로 쓴다
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="control_levels.py")
    ap.add_argument("cmd", choices=("check", "set"))
    ap.add_argument("--project", default=".")
    ap.add_argument("--req")
    ap.add_argument("--level")
    ap.add_argument("--time")
    ap.add_argument("--fix")
    ap.add_argument("--device")
    ap.add_argument("--to")
    ap.add_argument("--record")
    ap.add_argument("--why")
    ap.add_argument("--was")
    ap.add_argument("--source")
    a = ap.parse_args(argv)
    if a.cmd == "set":
        if not a.req:
            return _refuse("요구 번호(--req)가 없습니다", "--req REQ-n 을 적어 다시 부르십시오")
        return set_cmd(a)
    lines = report_lines(a.project)
    for line in lines or ["강제 수준 · 확인하는 때 · 고치는 방식: 문제 없음"]:
        print(line)
    return 1 if problems(a.project) else 0


if __name__ == "__main__":
    sys.exit(main())
