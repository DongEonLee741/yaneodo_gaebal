"""4회차 F3b T4-B078 REQ-H07-139 · 140 · 141 — 요구마다 정한 강제 정도(꼭 강제 · 강제할 만함 · 기계로 못 함)에 맞는 장치가 처음 들어간 회차에 갖춰졌는가.

강제 정도는 작업장부.csv 의 「강제 정도」 칸(작업배정.csv 에서 옮겨 온 값)에 있다. 장치의 증거는 프로젝트 폴더 강제장치표.csv(칸: 작업 ID · 장치 · 시험 · 지침 · 나중 검사 · 올릴 회차)에 적는다.
- 꼭 강제: 장치(막는 훅 · 스크립트 파일)와 그 장치의 시험 파일이 둘 다 실제로 있고, 시험 파일이 그 장치를 부르는 글이 있어야 한다(139 · K10).
- 강제할 만함: 지침 파일(그 작업 ID 가 적힌 글)과 나중 검사(있는 검사 파일 이름 · K10)가 있고, 기계로 올릴 회차가 적혀 있어야 한다(140). 처음 들어간 회차 대조 = 끝으로 옮길 때(그 회차 안)이고, 앞 회차에 안 끝난 작업이 있으면 다음 회차 작업이 시작되지 않는 기존 관문이 이어 준다.
- 기계로 못 함: 지침 파일에 그 작업 ID 가 적혀 있어야 한다(141).
- 미정: 보지 않는다(작업 계획 검사가 따로 알린다).
확인하는 순간 = progress.py task <작업> 끝(진행 도구가 부름 · 장치 없이 끝으로 못 옮김) · `python enforcement.py check` 는 모든 작업을 한꺼번에 보인다(문제가 있으면 종료 코드 1).
shortcut: 파일이 있는지와 지침에 작업 번호가 적혔는지만 본다(장치가 정말 그 요구를 막는지 · 시험이 그 장치를 도는지는 못 봄 — 「막는 것이 맞는지」는 다른 AI 시험 몫), 고칠 때 = 시험 실행 기록과 장치 파일을 잇는 길이 생길 때
시험 = adapters/claude-code/test_round4_f3b.py 의 B078Enforcement.
"""
import argparse
import os
import re
import sys

import ledger_io
import relock

TABLE = "강제장치표.csv"
FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _csv(path):
    if not os.path.isfile(path):
        return []
    return ledger_io.read_rows(path)  # 작업장부.csv 의 첫 「#」 판 줄을 거른다(G6e2: 전에는 그 줄이 칸 이름이 돼 「강제 정도」 칸을 한 번도 못 읽었다)


def _exists(project, rel):
    rel = (rel or "").strip()
    return bool(rel) and any(os.path.isfile(os.path.join(base, rel)) for base in (project, os.path.dirname(FRAMEWORK)))


def _mentions(project, rel, *needles):
    rel = (rel or "").strip()
    for base in (project, os.path.dirname(FRAMEWORK)):
        path = os.path.join(base, rel)
        if rel and os.path.isfile(path):
            try:
                text = ledger_io.read_text(path)
            except (OSError, UnicodeError) as _err:  # 못 읽는 지침 파일은 그 요구가 적혀 있지 않은 것(거짓)으로 본다 · 「지침에 없음」 쪽으로 판정되는 엄격한 쪽이다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("enforcement:_mentions", _err, project)
                return False
            return any(relock.has_id(text, n) for n in needles)  # G6f1: 낱말 경계로 찾는다(T-1 이 T-10 에 맞지 않게 · 리뷰 3 새-하-5)
    return False


WHEN_WORDS = ("프레임워크 시험", "단계가 넘어갈 때", "사용자 체험", "넘어감")  # control_levels.TIMES 와 같은 값(그 모듈을 불러오면 서로 물려 여기에 되풀이해 적는다)
WHEN_PHRASE = re.compile("확인하는 때|확인 시점|" + "|".join(map(re.escape, WHEN_WORDS)))


def _continuation(lines, i):
    """바로 다음 줄이 들여쓴 이어 쓴 줄이면 그 글(새 목록 줄은 다른 항목이라 이어 쓴 줄이 아니다)."""
    nxt = lines[i + 1] if i + 1 < len(lines) else ""
    return nxt if nxt[:1] in (" ", "\t") and not nxt.lstrip().startswith(("-", "*")) else ""


def _when_written(project, rel, needles):
    """K5 REQ-H07-141: 지침 파일에서 이 작업 · 요구가 적힌 줄(또는 바로 다음 줄)에 확인하는 때가 적혀 있는가 — 「확인하는 때」 글이나 허용된 때 낱말 하나면 받는다(언제가 맞는지는 사람 몫).
    shortcut: 적힌 때가 그 요구에 맞는 때인지는 보지 않는다, 고칠 때 = 검증계획.csv 의 확인하는 때 칸과 지침 줄을 대조하는 길이 생길 때"""
    rel = (rel or "").strip()
    for base in (project, os.path.dirname(FRAMEWORK)):
        path = os.path.join(base, rel)
        if rel and os.path.isfile(path):
            try:
                lines = ledger_io.read_text(path).splitlines()
            except (OSError, UnicodeError) as _err:  # 못 읽는 지침 파일은 확인하는 때가 적혀 있지 않은 것(거짓)으로 본다 · 엄격한 쪽이다
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("enforcement:_when_written", _err, project)
                return False
            for i, line in enumerate(lines):
                if any(relock.has_id(line, n) for n in needles) and WHEN_PHRASE.search(line + " " + _continuation(lines, i)):
                    return True
            return False
    return False


def _in_framework(project, rel):
    """G6f2(리뷰 3 새-중-6): 이 칸의 파일이 프레임워크 도구 폴더 안의 파일인가 — 프레임워크 파일은 이 프로젝트의 요구를 막는 장치가 아니다."""
    rel = (rel or "").strip().replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if rel.lower() == "framework" or rel.lower().startswith("framework/"):
        return True
    full, fw = os.path.normcase(os.path.realpath(os.path.join(project, rel))), os.path.normcase(os.path.realpath(FRAMEWORK))
    if os.path.normcase(os.path.realpath(project)) == fw:  # T9: 프레임워크 저장소 자신이 프로젝트이면 그 안의 파일이 곧 이 프로젝트가 만든 장치다(이 규칙은 다른 프로젝트가 도구의 파일로 표만 채우는 길을 닫는 것)
        return False
    return full == fw or full.startswith(fw + os.sep)


def _same_file(project, a, b):
    pa, pb = (os.path.normcase(os.path.realpath(os.path.join(project, x.strip()))) for x in (a, b))
    return pa == pb


def start_notice(project, tid):
    """G6f2(리뷰 3 새-하-6): 작업을 「진행 중」 으로 옮길 때 미리 알리는 글(막지 않음) — 강제 정도가 정해진 작업은 끝으로 옮길 때 강제장치표.csv 가 갖춰져 있어야 한다. 알릴 것이 없으면 빈 글."""
    row = next((r for r in declared(_csv(os.path.join(project, "작업장부.csv"))) if (r.get("작업 ID") or "").strip() == tid), None)
    if row is None:
        return ""
    found = problems(project, tid)
    if not found:
        return ""
    return (f"알림: 작업 {tid} 은 강제 정도({row['강제 정도'].strip()})가 정해져 있어, 끝으로 옮길 때 프로젝트 폴더의 강제장치표.csv 에 장치 · 시험 · 지침 칸이 사실대로 채워져 있어야 합니다"
            f"(지금 모자란 곳 {len(found)} 곳). 지금 막지는 않습니다 — 일하면서 채워 두면 끝에서 멈추지 않습니다. 장치와 시험은 프로젝트가 만든 파일이어야 하고 프레임워크 폴더 안의 파일은 받지 않습니다.")


def declared(rows):
    return [r for r in rows if (r.get("강제 정도") or "").strip() in ("꼭 강제", "강제할 만함", "기계로 못 함")]


def problems(project, tid=None):
    """→ 문제 글 목록(없으면 빈 목록). tid 가 있으면 그 작업만."""
    ledger = _csv(os.path.join(project, "작업장부.csv"))
    table = {(r.get("작업 ID") or "").strip(): r for r in _csv(os.path.join(project, TABLE))}
    out = []
    for r in declared(ledger):
        t = (r.get("작업 ID") or "").strip()
        if tid and t != tid:
            continue
        level, row = r["강제 정도"].strip(), table.get(t, {})
        need = [t, *((r.get("요구") or "").split())]
        where = f"작업 {t}({level})"
        if level == "꼭 강제":
            for cell, label in (("장치", "막는 장치(훅 · 스크립트)"), ("시험", "그 장치의 시험")):
                if not (row.get(cell) or "").strip():
                    out.append(f"{where}: {label} 칸이 강제장치표.csv 에 비어 있거나 줄이 없습니다 — 꼭 강제 요구는 처음 들어가는 회차에 기계 장치와 그 시험이 있어야 합니다")
                elif not _exists(project, row.get(cell)):
                    out.append(f"{where}: {label} 파일 「{row[cell].strip()}」 이 없습니다")
                elif _in_framework(project, row.get(cell)):  # G6f2: 프레임워크 파일을 장치나 시험으로 적어 표만 채우는 길을 닫는다
                    out.append(f"{where}: {label} 칸의 파일 「{row[cell].strip()}」 은 프레임워크 도구 폴더 안의 파일입니다 — 이 프로젝트가 요구를 막으려고 만든 장치 · 시험 파일을 적어야 합니다")
            dev, tst = (row.get("장치") or "").strip(), (row.get("시험") or "").strip()
            if dev and tst and _same_file(project, dev, tst):
                out.append(f"{where}: 장치 칸과 시험 칸이 같은 파일 「{dev}」 입니다 — 막는 장치와 그 장치를 돌려 보는 시험은 서로 다른 파일이어야 합니다")
            elif dev and tst:
                out += _link_problems(project, where, dev, tst)
        else:
            if not _mentions(project, row.get("지침"), *need):
                out.append(f"{where}: 지침 파일(강제장치표.csv 의 지침 칸)이 없거나 그 파일에 이 작업({t})이 적혀 있지 않습니다 — 프로젝트 폴더에 지침 파일(예: 지침.md)을 두고 거기에 이 요구를 한 줄 적은 뒤 지침 칸에 그 파일 이름을 적습니다(이 도구 폴더 안의 파일은 고치지 않습니다)"
                           + (" · 기계로 못 함 요구는 그 줄에 「확인하는 때: 사용자 체험」 처럼 언제 확인하는지도 함께 적습니다" if level == "기계로 못 함" else ""))
            elif level == "기계로 못 함" and not _when_written(project, row.get("지침"), need):  # K5 REQ-H07-141: 지침에 확인하는 때가 함께 적혀 있어야 한다
                out.append(f"{where}: 지침 파일의 이 작업({t}) 줄에 확인하는 때가 적혀 있지 않습니다 — 그 줄(또는 바로 다음 줄)에 「확인하는 때: 사용자 체험」 처럼 언제 확인하는지를 함께 적습니다({' · '.join(WHEN_WORDS)} 가운데 하나를 쓰면 됩니다)")
            if level == "강제할 만함":
                for cell in ("나중 검사", "올릴 회차"):
                    if not (row.get(cell) or "").strip():
                        out.append(f"{where}: 「{cell}」 칸이 비어 있습니다 — 강제할 만함 요구는 나중 검사를 두고 기계로 올릴 회차를 계획에 적어야 합니다")
                out += _later_problems(project, where, row, r)
    return out


LATER_FILE = re.compile(r"[\w.\-/]+\.(?:py|js|mjs|ts|sh|ps1|csv|json|md)\b")


def _later_problems(project, where, row, task_row):
    """F23 REQ-H07-140: 나중 검사가 실제로 있는지 · 올릴 회차가 계획 차례에 있는지 — 낱말로 가려낼 수 있는 어긋남만 막는다(칸이 채워졌어도).
    ① 나중 검사 칸에는 있는 파일 이름(확장자가 있는 낱말)이 적혀 있어야 한다(K10: 말로만 적은 검사는 받지 않는다).
    ② 올릴 회차 칸에는 회차 번호가 있어야 하고 그 작업의 회차보다 앞이 아니어야 한다(이미 지난 회차에 올린다고 적을 수 없다)."""
    out = []
    later = (row.get("나중 검사") or "").strip()
    if later and not LATER_FILE.search(later):  # K10 REQ-H07-140: 파일 없이 말로만 적은 나중 검사는 받지 않는다(전에는 받았다)
        out.append(f"{where}: 나중 검사 칸 「{later}」 에 검사 파일 이름이 없습니다 — 말로만 적은 나중 검사는 받지 않습니다. 나중에 돌릴 검사를 파일로 만들어(예: checks/later_check.py) 그 파일 이름을 적습니다")
    for name in dict.fromkeys(LATER_FILE.findall(later)):
        if not _exists(project, name):
            out.append(f"{where}: 나중 검사 칸의 파일 「{name}」 이 없습니다 — 있는 검사 파일 이름을 적거나, 파일 이름 없이 무엇으로 보는지만 적습니다")
    when = (row.get("올릴 회차") or "").strip()
    if when:
        nums = re.findall(r"\d+", when)
        mine = re.findall(r"\d+", str(task_row.get("회차") or ""))
        if not nums:
            out.append(f"{where}: 올릴 회차 「{when}」 에 회차 번호가 없습니다 — 「5회차」 처럼 계획 차례에 있는 회차를 적습니다")
        elif mine and int(nums[0]) < int(mine[0]):
            out.append(f"{where}: 올릴 회차 「{when}」 가 이 작업의 회차({mine[0]})보다 앞입니다 — 이미 지난 회차에 올린다고 적을 수 없습니다")
    return out


def _link_problems(project, where, dev, tst):
    """K10 REQ-H07-139: 꼭 강제 작업의 시험 파일이 막는 장치 파일을 실제로 부르는지(장치 파일 이름이 시험 글에 나오는지) — 없으면 끝으로 옮기지 못한다(전에는 알림만).
    shortcut: 장치가 어떻게 돌아야 하는지는 이름만으로 알 수 없어 낱말로만 본다(이름을 주석에만 적은 자리표시 시험은 못 알아챔 — 시험이 장치를 돌려 막는지는 다른 AI 시험 몫), 고칠 때 = 시험 실행 기록과 장치 파일을 잇는 길이 생길 때"""
    if not (_exists(project, dev) and _exists(project, tst)):
        return []  # 파일이 없는 것은 위의 문제가 이미 말한다
    stem = os.path.splitext(os.path.basename(dev.replace("\\", "/")))[0]
    for base in (project, os.path.dirname(FRAMEWORK)):
        path = os.path.join(base, tst.strip())
        if os.path.isfile(path):
            try:
                body = ledger_io.read_text(path)
            except (OSError, UnicodeError) as _err:  # 못 읽은 파일은 빈 글로 보아 지침 줄이 없는 것으로 센다(더 엄격)
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("enforcement:_link_problems", _err, project)
                body = ""
            if stem and stem not in body:
                return [f"{where}: 시험 파일 「{tst.strip()}」 에 막는 장치 파일 「{dev.strip()}」 를 부르는 글(「{stem}」)이 없습니다 — 시험이 그 장치를 실제로 불러 돌려야 합니다(이름만 맞춘 자리표시 시험은 시험으로 세지 않습니다). 시험 파일이 장치를 부르게 고친 뒤 다시 부르십시오"]
            return []
    return []


def mapping(project):
    """F23 REQ-H07-91: 강제 정도가 정해진 작업마다 지침 줄 · 장치 · 시험 · 나중 검사 · 올릴 회차를 한 줄로 잇는 대응표 → [{"작업", "정도", "지침 줄", "장치", "시험", "나중 검사", "올릴 회차", "빈 칸": [...]}].
    빈 칸 = 그 정도에서 있어야 하는데 없는 것(꼭 강제: 장치 · 시험 / 강제할 만함: 지침 줄 · 나중 검사 · 올릴 회차 / 기계로 못 함: 지침 줄)."""
    table = {(r.get("작업 ID") or "").strip(): r for r in _csv(os.path.join(project, TABLE))}
    out = []
    for r in declared(_csv(os.path.join(project, "작업장부.csv"))):
        t, level = (r.get("작업 ID") or "").strip(), r["강제 정도"].strip()
        row = table.get(t, {})
        line = ""
        guide = (row.get("지침") or "").strip()
        for base in (project, os.path.dirname(FRAMEWORK)):
            path = os.path.join(base, guide)
            if guide and os.path.isfile(path):
                try:
                    text = ledger_io.read_text(path)
                except (OSError, UnicodeError) as _err:  # 못 읽은 파일은 빈 글로 보아 지침 줄이 없는 것으로 센다(더 엄격)
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("enforcement:mapping", _err, project)
                    text = ""
                line = next((x.strip() for x in text.splitlines() if relock.has_id(x, t)), "")
                break
        cells = {"지침 줄": line, "장치": (row.get("장치") or "").strip(), "시험": (row.get("시험") or "").strip(), "나중 검사": (row.get("나중 검사") or "").strip(), "올릴 회차": (row.get("올릴 회차") or "").strip()}
        need = {"꼭 강제": ("장치", "시험"), "강제할 만함": ("지침 줄", "나중 검사", "올릴 회차"), "기계로 못 함": ("지침 줄",)}[level]
        out.append({"작업": t, "정도": level, **cells, "빈 칸": [c for c in need if not cells[c]]})
    return out


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="enforcement.py")
    ap.add_argument("cmd", choices=("check", "map"))
    ap.add_argument("--project", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "map":  # F23 REQ-H07-91
        rows = mapping(a.project)
        print(f"지침 줄과 검사 장치의 대응표 — 강제 정도가 정해진 작업 {len(rows)} 개")
        for x in rows:
            print(f"- {x['작업']}({x['정도']}) 지침 「{x['지침 줄'] or '없음'}」 · 장치 {x['장치'] or '없음'} · 시험 {x['시험'] or '없음'} · 나중 검사 {x['나중 검사'] or '없음'} · 올릴 회차 {x['올릴 회차'] or '없음'}" + (f"  ← 빈 칸: {' · '.join(x['빈 칸'])}" if x["빈 칸"] else ""))
        print(f"빈 줄 {sum(1 for x in rows if x['빈 칸'])} 개(위 「← 빈 칸」 이 붙은 줄 · 강제장치표.csv 를 채우거나 지침 파일에 그 작업을 적으면 사라집니다)")
        return 0
    found = problems(a.project)
    n = len(declared(_csv(os.path.join(a.project, "작업장부.csv"))))
    print(f"강제 정도가 정해진 작업 {n} 개 · 장치가 갖춰지지 않은 것 {len(found)}")
    for line in found:
        print("- " + line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
