"""늘림 관문(3회차 E5 T3-B016 REQ-H02-10 ~ 12 · 25): AI 가 정할 거리 · 쟁점 · 산출물을 늘리려 할 때 이유와 단계 표를 보이고, 사용자가 정하기 전에는 늘어난 것을 진행하지 않는다.

쓰는 법:
    python <프레임워크 폴더 이름>/core/expansion.py propose --item <늘릴 것> --reason <이유> [--task T-n]... [--project <폴더>]
    python <프레임워크 폴더 이름>/core/expansion.py decide <번호> --accept|--reject --record "<사용자 말씀 원문>" [--project <폴더>]
    python <프레임워크 폴더 이름>/core/expansion.py status [--project <폴더>]
기록 = 프로젝트 폴더의 늘림기록.jsonl(이 도구와 답 끝 훅만 씀 · AI 가 손으로 고치지 못함 — core/protect_guard.py). 줄마다 번호 · 항목 · 이유 · 작업 · 상태(대기 → 채택 | 거절) · 알림(답에 이유와 단계 표를 보였는지) · 말씀 번호.
흐름: propose → 같은 턴의 답에 「늘리는 이유:」 줄과 늘린 뒤의 처음부터 끝까지의 단계 표(```지도)를 보인다(없으면 답 끝 훅이 되돌림 · 보이면 알림 표시) → 사용자 말씀(제안 뒤의 것)으로 decide.
늘림에 딸린 작업(--task)은 채택 전에는 progress.py task 로 시작하지 못한다(progress.py 가 blocked_reason 을 부름). 시험 = adapters/claude-code/test_round3_e5.py.
"""
import argparse
import json
import os
import sys
from datetime import datetime

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I 로 불러도 같은 core 폴더를 찾게
PROJECT = os.path.dirname(FRAMEWORK)
FILE = "늘림기록.jsonl"
LABEL = "늘리는 이유"
PLACE_LABELS = ("들어갈 자리", "바뀌는 차례")  # K11 REQ-H02-25: 늘린 것이 전체 단계 가운데 어디에 들어가는지 · 단계와 순서가 어떻게 바뀌는지를 적는 칸(답 검사가 기록)
CALL = f"python {os.path.basename(FRAMEWORK)}/core/expansion.py"


def read(project):
    """늘림기록.jsonl 의 줄들(깨진 줄은 건너뜀 · 파일이 없으면 빈 목록)."""
    rows = []
    if not os.path.exists(os.path.join(project, FILE)):
        return rows  # 늘림 기록이 아직 없으면 빈 목록이다
    try:
        with open(os.path.join(project, FILE), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄을 읽는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("expansion:read", _err, project)
                    continue
                if isinstance(row, dict) and isinstance(row.get("번호"), int):
                    rows.append(row)
    except OSError as e:  # 읽은 줄에 새 줄을 더해 통째로 다시 쓰는 기록이라, 못 읽은 것을 빈 목록으로 보면 propose 가 기존 늘림 기록을 지운다
        raise OSError(f"{FILE} 이 있는데 읽지 못했습니다({e}). 읽을 수 있을 때까지(동기화 · 파일 잠김 확인) 멈춥니다") from e
    return rows


def _save(project, rows):
    with open(os.path.join(project, FILE), "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _last_word(project):
    import spoken_log
    return max((r["n"] for r in spoken_log.read(project)), default=0)


NEEDED = ("예", "아니오")  # 「이 단계가 없으면 완료에 이르지 못하는가」 의 답
HOLD = "보류"  # 없어도 완료에 이르는 늘림은 사용자께 정하시게 하지 않고 보류 목록에 둔다(REQ-H01-42)


def needed_required(project):
    """3회차 흐름을 켠 프로젝트는 늘림을 적을 때 「이 단계가 없으면 완료에 이르지 못하는가」 를 함께 적어야 한다(옛 꼴 프로젝트는 묻지 않는다)."""
    import work_plan
    return work_plan.flow_on(project)


def propose(project, item, reason, tasks=(), needed=None):
    """늘림 하나를 대기로 적는다(필수 여부가 「아니오」 면 보류 목록으로). 항목이나 이유가 비면 None."""
    if not item.strip() or not reason.strip():
        return None
    rows = read(project)
    row = {"번호": max((r["번호"] for r in rows), default=0) + 1, "항목": item.strip(), "이유": reason.strip(), "작업": list(tasks), "상태": HOLD if needed == "아니오" else "대기", "알림": False,
           "말씀 번호": _last_word(project), "at": datetime.now().isoformat(timespec="seconds")}
    if needed in NEEDED:
        row["필수 여부"] = needed
    _save(project, rows + [row])
    return row


def notes(project, number):
    """늘림 하나를 정하시기 전에 사용자께 보일 「확정 전에 확인하실 것」(REQ-H02-10 · 11 · 25 · H01-42): 이유 · 필수 여부 · 단계 표를 보였는지와 표에 그 항목이 있는지 · 아직 정하지 않은 늘림. 읽기만 한다."""
    rows = read(project)
    row = next((r for r in rows if r["번호"] == number), None)
    if row is None:
        return []
    waiting = [r for r in rows if r.get("상태") == "대기" and r["번호"] != number]
    shown = "보였습니다" if row.get("알림") else "아직 보이지 않았습니다(이 답에 ```지도 블록으로 늘린 뒤의 처음부터 끝까지 단계 표를 함께 보입니다)"
    in_map = row.get("표에 항목")
    where = "" if in_map is None else (" · 보인 표에 이 항목 이름이 있습니다" if in_map else " · 보인 표에 이 항목 이름이 없습니다 — 늘린 것이 전체 단계 가운데 어디에 들어가는지 표에 적어 다시 보입니다")
    return [f"확정 전에 확인하실 것 — 늘림 {number}번 「{row['항목']}」",
            f"1. 늘리는 이유(왜 · 프로그램 목적과의 연결): {row.get('이유')}",
            f"2. 이 단계가 없으면 완료에 이르지 못하는가: {row.get('필수 여부') or '적지 않았습니다'}" + (" — 없어도 완료에 이르므로 보류 목록에 둡니다" if row.get("상태") == HOLD else ""),
            f"3. 늘린 뒤의 처음부터 끝까지 단계 표: {shown}{where}" + (" · 답에 「들어갈 자리:」 와 「바뀌는 차례:」 도 적어 어디에 들어가고 순서가 어떻게 바뀌는지 보입니다"),
            f"4. 사용자가 정하시기 전에는 진행하지 않는 것: 딸린 작업 {len(row.get('작업') or [])}개" + (f" · 아직 정하지 않은 다른 늘림 {len(waiting)}개" if waiting else "")]


def hook_reasons(answer, project, active=False):
    """답 끝 훅이 부른다: 알리지 않은 늘림(대기 · 알림 거짓)이 있으면 이 답에 「늘리는 이유:」 줄과 단계 표(지도)가 있는지 본다.
    둘 다 있으면 알림 표시를 하고(다시 쓴 답이어도) 빈 목록, 모자라면 active 가 아닐 때만 되돌릴 까닭을 돌려준다."""
    rows = read(project)
    waiting = [r for r in rows if r.get("상태") == "대기" and not r.get("알림")]
    if not waiting:
        return []
    from answer_shape import map_of
    from report_fields import fields_in
    missing = []
    if not fields_in(answer or "", (LABEL,)).get(LABEL):
        missing.append(f"「{LABEL}:」 줄(왜 늘리는지 · 프로그램 목적과의 연결)")
    if not map_of(answer or ""):
        missing.append("늘린 뒤의 처음부터 끝까지의 단계 표(```지도 블록 · 늘린 것이 어디에 들어가고 단계 · 순서가 어떻게 바뀌는지)")
    try:  # G12a REQ-H01-28: 「다룰 것이 늘어날 때」는 이유와 단계 표 안에 「전체 점검」이 함께 있어야 한다(단계.json 이 있는 프로젝트만 · 늘림을 기록한 상태로 알아채 낱말에 기대지 않음)
        import full_check
        if full_check.stage_of(project) is not None:
            found = full_check.parse(answer or "")
            if not found or not (found["inline"] or found["sub"]):
                missing.append("「전체 점검:」 칸(처음 목적 · 후속 단계 · 이미 정한 것 · 발견 사항 · 늘리는 것이 이것들과 맞는지)")
    except Exception as _err:  # 대조가 깨져도 답을 끝내는 일은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    if missing:
        names = " · ".join(f"{r['번호']}번 「{r['항목']}」" for r in waiting)
        return [] if active else [f"정할 것을 늘리는 일({names})을 기록했는데 이 답에 {' 와 '.join(missing)} 가 없습니다. 늘릴지는 사용자가 이유와 단계 표를 보고 정하니, 같은 답에 보이고 질문으로 여쭈십시오."]
    shown_map = (map_of(answer or "") or "").replace(" ", "")
    for r in rows:
        if r in waiting:
            r["알림"] = True
            r["표에 항목"] = r["항목"].replace(" ", "") in shown_map  # REQ-H02-25: 보인 단계 표에 늘린 항목 이름이 있는지(되돌리지 않고 기록 · 확정 전 문안이 사용자께 알림)
    _save(project, rows)
    return []


def decide(project, number, accept, record):
    """사용자 말씀으로 늘림을 채택 · 거절한다 → (성공 여부, 글)."""
    import spoken_log
    rows = read(project)
    row = next((r for r in rows if r["번호"] == number), None)
    if row is None:
        return False, f"{number}번 늘림 기록이 없습니다({CALL} status 로 봅니다)."
    if row.get("상태") == HOLD:
        return False, f"{number}번 늘림은 없어도 완료에 이르는 것이라 보류 목록에 두었습니다. 사용자가 늘리자고 하시면 {CALL} propose 로 이유와 단계 표를 보이고 새로 정합니다(보류한 것을 진행하지는 않습니다)."
    if row.get("상태") != "대기":
        return False, f"{number}번 늘림은 이미 {row.get('상태')} 로 정해졌습니다."
    if not row.get("알림"):
        return False, f"{number}번 늘림의 이유와 단계 표를 아직 사용자께 보이지 않았습니다. 답에 「{LABEL}:」 줄과 단계 표(```지도)를 보이고 여쭌 뒤에 부르십시오."
    heard = spoken_log.find_whole(project, record or "")
    if not heard:
        return False, "말씀기록.jsonl 에 그 말씀이 없습니다(말씀 전체를 그대로 적어야 합니다). 사용자께 이유와 단계 표를 보이고 받은 말씀을 그대로 적습니다. AI 가 말씀을 지어 적지 않습니다."
    if max(r["n"] for r in heard) <= row.get("말씀 번호", 0):
        return False, "그 말씀은 늘림을 제안하기 전에 하신 말씀입니다. 이유와 단계 표를 보이고 새로 받은 말씀을 그대로 적습니다."
    row["상태"] = "채택" if accept else "거절"
    row["결정 말씀"] = spoken_log.redact(record)
    _save(project, rows)
    return True, f"{number}번 「{row['항목']}」 늘림을 {row['상태']}했습니다." + ("" if accept else " 딸린 작업은 진행하지 않습니다.")


def blocked_reason(project, tid):
    """작업 tid 가 사용자가 채택하지 않은 늘림에 딸려 있으면 막는 글(아니면 빈 글)."""
    for r in read(project):
        if tid in (r.get("작업") or []) and r.get("상태") != "채택":
            if r.get("상태") == "거절":
                return f"작업 {tid} 은 사용자가 거절한 늘림({r['번호']}번 「{r['항목']}」)에 딸려 있어 진행하지 않습니다"
            return f"작업 {tid} 은 늘어난 것({r['번호']}번 「{r['항목']}」)에 딸려 있어 사용자가 정하기 전에는 진행하지 않습니다"
    return ""


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="expansion.py")
    sub = ap.add_subparsers(dest="cmd")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=PROJECT)
    p = sub.add_parser("propose", parents=[common])
    p.add_argument("--item", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--task", action="append", default=[])
    p.add_argument("--needed", choices=NEEDED, help="이 단계가 없으면 완료에 이르지 못하는가(예 · 아니오 — 아니오면 보류 목록에 둠)")
    n = sub.add_parser("notes", parents=[common])
    n.add_argument("number", type=int)
    d = sub.add_parser("decide", parents=[common])
    d.add_argument("number", type=int)
    mode = d.add_mutually_exclusive_group(required=True)
    mode.add_argument("--accept", action="store_true")
    mode.add_argument("--reject", action="store_true")
    d.add_argument("--record", required=True)
    sub.add_parser("status", parents=[common])
    a = ap.parse_args(argv)
    if a.cmd == "propose":
        if needed_required(a.project) and not a.needed:
            print("「이 단계가 없으면 완료에 이르지 못하는가」(--needed 예|아니오)를 함께 적어 다시 부르십시오. 이 늘림이 없으면 처음 목적에 이르지 못하면 예, 없어도 이르면 아니오(보류 목록에 두고 사용자께 정하시게 하지 않습니다). "
                  "사용자께 여쭙지 않고 AI 가 따져 적습니다.", file=sys.stderr)
            return 1
        row = propose(a.project, a.item, a.reason, a.task, a.needed)
        if row is None:
            print("늘릴 것이나 이유가 비어 있어 기록하지 않았습니다. 왜 늘리는지(프로그램 목적과의 연결)를 한 줄로 적어 다시 부르십시오.", file=sys.stderr)
            return 1
        if row["상태"] == HOLD:
            print(f"{row['번호']}번 늘림은 없어도 완료에 이르는 것이라 보류 목록에 두었습니다(사용자께 정하시게 하지 않고 진행하지 않습니다 · 이유: {row['이유']}). 끝 보고에 보류한 것으로 한 줄 적습니다.")
            return 0
        print(f"{row['번호']}번 늘림을 기록했습니다(대기). 이 답에 「{LABEL}:」 줄과 늘린 뒤의 처음부터 끝까지의 단계 표(```지도)를 함께 보이고, 사용자가 정하기 전에는 늘어난 것을 진행하지 않습니다. "
              f"사용자가 정하시면 {CALL} decide {row['번호']} --accept|--reject --record \"<말씀 그대로>\" 로 남깁니다.")
        return 0
    if a.cmd == "decide":
        ok, text = decide(a.project, a.number, a.accept, a.record)
        print(text, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1
    if a.cmd == "notes":
        lines = notes(a.project, a.number)
        if not lines:
            print(f"{a.number}번 늘림 기록이 없습니다({CALL} status 로 봅니다).", file=sys.stderr)
            return 1
        print("\n".join(lines))
        return 0
    if a.cmd == "status":
        rows = read(a.project)
        print("\n".join(f"{r['번호']}번 「{r['항목']}」 — {r.get('상태')}" + ("" if r.get("알림") else "(아직 사용자께 보이지 않음)") + (f" · 작업 {' · '.join(r['작업'])}" if r.get("작업") else "") for r in rows) or "늘림 기록이 없습니다.")
        return 0
    ap.print_usage(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
