"""시험 도우미(G10a · 시험 변경 허락 ): 끝 표시는 막는 정도와 상관없이 처음부터 검증 계획의 통과 결과와 도구가 돌린 시험의 통과 기록이 있을 때만 적힌다.
끝으로 옮기는 일이 본뜻이 아닌 시험은 이 함수로 그 기록을 먼저 남긴다(결과 칸이 빈 줄만 통과로 채우고 · 이미 적힌 결과는 건드리지 않는다).
"""
import csv
import io
import json
import os

PASSED = "통과 · 증거 e.txt · 2026-11-01T10:00:00"


def end_ready(project):
    # [메인 고침 2026-11-12] 이 함수는 통과 기록을 지어 넣는다. 시험이 만든 임시 폴더에서만 돌고, 실제 프로젝트에서는 멈춘다(설치본에 함께 들어가므로 기록을 지어내는 길이 되지 않게).
    import tempfile
    real, tmp = os.path.realpath(project), os.path.realpath(tempfile.gettempdir())
    if os.path.commonpath([real, tmp]) != tmp:
        raise RuntimeError("end_ready 는 시험용 임시 폴더에서만 씁니다: " + real)
    path = os.path.join(project, "검증계획.csv")
    ledger = os.path.join(project, "작업장부.csv")
    if os.path.exists(ledger):  # 장부의 요구가 검증 계획에 줄로 없으면 통과 줄을 더한다(검증 계획 파일이 아예 없는 시험 프로젝트도 있다)
        import re
        with open(ledger, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        want = []
        for r in csv.DictReader(io.StringIO(text.partition("\n")[2] if text.startswith("#") else text)):
            want += [x for x in re.split(r"[,\s]+", r.get("요구") or "") if x]
        have = set()
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig", newline="") as f:
                have = {(r.get("요구 번호") or "").strip() for r in csv.DictReader(f)}
        missing = [q for q in dict.fromkeys(want) if q not in have]
        if missing:
            new = not os.path.exists(path)
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                if new:
                    f.write("요구 번호,결과\n")
                    for q in missing:
                        f.write(f"{q},{PASSED}\n")
                else:
                    with open(path, encoding="utf-8-sig", newline="") as g:
                        ncols = len(next(csv.reader(g)))
                    cols = list(csv.reader(io.StringIO(open(path, encoding="utf-8-sig").read().splitlines()[0])))[0]
                    for q in missing:
                        row = [""] * ncols
                        row[cols.index("요구 번호")] = q
                        if "결과" in cols:
                            row[cols.index("결과")] = PASSED
                        if "산출물" in cols:  # 산출물이 빈 요구는 작업을 시작 · 끝내지 못한다 · 이 도우미가 더하는 줄은 끝으로 옮기려는 준비라 시험용 산출물을 둔다
                            row[cols.index("산출물")] = "시험이 통과한다(시험용 계획)"
                        csv.writer(f, lineterminator="\n").writerow(row)
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        head, _, body = text.partition("\n") if text.startswith("#") else ("", "", text)
        rows = list(csv.reader(io.StringIO(body)))
        if rows and "결과" in rows[0]:
            col = rows[0].index("결과")
            for r in rows[1:]:
                if len(r) > col and not r[col].strip():
                    r[col] = PASSED
            buf = io.StringIO()
            csv.writer(buf, lineterminator="\n").writerows(rows)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write((head + "\n" if head else "") + buf.getvalue())
    runs = os.path.join(project, "시험실행기록.jsonl")
    last = None
    if os.path.exists(runs):
        with open(runs, encoding="utf-8", errors="replace") as f:
            lines = [x for x in f.read().splitlines() if x.strip()]
        try:
            last = json.loads(lines[-1]) if lines else None
        except ValueError as _err:  # 깨진 마지막 줄은 없는 것으로 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("end_ready:end_ready", _err, project)
            last = None
    # 2026-11-17: 끝 표시는 「그 작업을 가리킨 통과 실행」 이 있어야 적힌다(trust.run_covers) — 장부의 작업 번호를 통과 줄의 「작업」 칸에 적는다
    tasks = []
    if os.path.exists(ledger):
        with open(ledger, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        tasks = [(r.get("작업 ID") or "").strip() for r in csv.DictReader(io.StringIO(text.partition("\n")[2] if text.startswith("#") else text))]
        tasks = [t for t in tasks if t]
    # 장부에 이미 「끝」 으로 적어 둔 작업은 도구가 남긴 끝 표시 기록이 있어야 끝으로 센다 — 기록이 없는 끝 작업에 한 줄씩 남긴다
    if os.path.exists(ledger):
        with open(ledger, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        ended = [(r.get("작업 ID") or "").strip() for r in csv.DictReader(io.StringIO(text.partition("\n")[2] if text.startswith("#") else text))
                 if (r.get("진행 상태") or "").strip() == "끝"]
        marks_path = os.path.join(project, "끝표시기록.jsonl")
        have_marks = set()
        if os.path.exists(marks_path):
            with open(marks_path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        m = json.loads(line)
                    except ValueError as _err:  # 깨진 줄은 끝 표시로 세지 않는다
                        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                        error_log.note_broken("end_ready:end_ready", _err, project)
                        continue
                    if isinstance(m, dict) and m.get("상태") == "끝":
                        have_marks.add(m.get("작업"))
        missing_marks = [t for t in ended if t and t not in have_marks]
        if missing_marks:
            with open(marks_path, "a", encoding="utf-8", newline="\n") as f:
                for t in missing_marks:
                    f.write(json.dumps({"작업": t, "상태": "끝"}, ensure_ascii=False) + "\n")
    passed = isinstance(last, dict) and last.get("통과") is True
    covered = passed and (not tasks or (isinstance(last.get("작업"), list) and set(tasks) <= set(last["작업"])))
    if not covered:  # 이미 그 작업들을 가리킨 통과 기록으로 끝나 있으면 그대로 둔다(진짜 시험 실행 기록을 덮지 않음)
        # 마지막 줄이 도구(test-run)가 남긴 통과 줄이면 그 줄의 칸(파일 지문 등)을 그대로 두고 작업 번호만 보탠 줄을 덧붙인다 — 마지막 줄의 지문이 사라지면 「지금 판과 맞는지 알 수 없음」 으로 막힌다
        rec = dict(last) if passed else {"통과": True}
        rec["작업"] = sorted(set(rec.get("작업") or []) | set(tasks)) if isinstance(rec.get("작업") or [], list) else tasks
        with open(runs, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
