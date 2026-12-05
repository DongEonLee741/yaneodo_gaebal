"""시험 도우미(2026-11-17 사용자 「네, 고치세요」): 예외 30 · 33 · 35번을 없앤 뒤의 시험 준비.
- risk_baseline: 구상을 지난 프로젝트는 위험 짚기 기준(단계동의.json 의 조건지문)이 있어야 단계 옮김 · 저장 · 승인이 된다. 위험 짚기가 본뜻이 아닌 시험은 이 함수로 기준을 먼저 남긴다.
- budget_ready: 작업 계획 승인에는 사용량 예산이 있어야 한다. 예산이 본뜻이 아닌 시험은 승인을 부를 때 이 함수가 준 인자 · 환경을 더한다(예산 말씀 · 가짜 판정기).
- DESIGN_TAIL: 설계계획.md 에는 「## 가정」 · 「## 제약」 절이 있어야 승인된다. 절이 본뜻이 아닌 시험의 설계 계획 끝에 붙인다.
end_ready 처럼 시험이 만든 임시 폴더에서만 돈다(설치본에 함께 들어가도 실제 프로젝트에 기록을 지어 넣는 길이 되지 않게).
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "core"))

DESIGN_TAIL = ("\n## 가정\n- 없음(시험용 계획이라 기대는 가정이 없음)\n\n## 제약\n- 없음(시험용 계획이라 지킬 제약이 없음)\n"
               # REQ-H03-92(2026-11-19): 설계 계획은 구상 요약의 「어떻게 만들지」 를 이어받아 적는다 — 흐름 시험의 구상 요약(test_final_g2 의 공지 앱)을 그대로 옮김
               "\n## 구상에서 이어받은 것\n- 쓰는 곳: 학급 웹 페이지입니다.\n- 화면의 모습: 공지 목록 한 쪽입니다.\n- 자료를 두는 곳: 서버의 파일입니다.\n"
               "- 비용과 관리 부담: 지금 쓰는 서버라 추가 비용이 없습니다.\n- 보안 수준: 학생의 글쓰기를 막음(학생의 글쓰기를 막고, 공개 공지만 다룹니다).\n"  # 흐름 시험의 구상 요약 두 꼴(d6 · g2)을 모두 옮김
               "- AI 가 정한 것: 저장 형식은 파일 하나로 정했습니다. 공지 수가 적기 때문입니다.\n")


def _temp_only(project):
    real, tmp = os.path.realpath(project), os.path.realpath(tempfile.gettempdir())
    if os.path.commonpath([real, tmp]) != tmp:
        raise RuntimeError("risk_ready 는 시험용 임시 폴더에서만 씁니다: " + real)


def _merge(path, key, value):
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    data[key] = value(data.get(key))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def risk_baseline(project):
    """지금 구상 요약 쓰임 칸의 지문을 기준으로 남긴다(구상 요약을 쓴 뒤에 부른다 · 나중에 그 칸을 고치면 규모가 바뀐 것으로 잡힌다)."""
    _temp_only(project)
    import risk_check
    _merge(os.path.join(project, risk_check.STEP_FILE), "조건지문", lambda _: {"칸": risk_check._cell_prints(project), "at": "2026-11-17T00:00:00"})


FAKE_JUDGE = r'''import json, re, sys
text = sys.stdin.buffer.read().decode("utf-8")
ids = re.findall(r"\[줄 (\d+)\]", text)
if not ids or "사용량 예산" not in text:
    sys.exit(3)  # 예산 말씀 대조 말고는 판정하지 않는다(판정을 받지 못한 것과 같음 · 다른 관문의 판정을 대신 통과시키지 않게)
print(json.dumps({"results": [{"id": int(i), "match": True} for i in ids]}, ensure_ascii=False))
'''
BUDGET_ASK = "이번 개발에서 AI 가 쓸 사용량을 30만 토큰까지로 해도 될까요?"


def budget_ready(project, record):
    """작업 계획 승인에 예산을 붙이는 준비 → (더할 인자, 더할 환경, 되돌리기). 승인 말씀(record)이 마지막 말씀이 되게 쌓고, 그 앞 AI 답에 예산 숫자를 두며, 말씀 대조는 모두 맞다고 하는 가짜 판정기를 쓴다.
    되돌리기 = 승인을 부른 뒤에 불러 말씀기록 · 앞답기록을 부르기 전으로 돌린다(말씀기록이 생기면 뒤의 다른 승인도 말씀 대조를 받게 되어 시험이 보려던 것이 달라지므로)."""
    _temp_only(project)
    import spoken_log
    kept = {}
    for name in (spoken_log.LOG_NAME, spoken_log.BEFORE_NAME):
        path = os.path.join(project, name)
        kept[path] = open(path, "rb").read() if os.path.exists(path) else None

    def undo():
        for path, data in kept.items():
            if data is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, "wb") as f:
                    f.write(data)
    rows = [r for r in spoken_log.read(project) if r["text"] == record]
    if rows:  # 그 말씀이 이미 있으면 말씀의 차례 · 때를 바꾸지 않고 바로 앞 AI 답에만 예산 숫자를 둔다(말씀이 마지막인지 · 파일보다 뒤인지 보는 관문이 그대로 보게)
        with open(os.path.join(project, spoken_log.BEFORE_NAME), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"n": rows[-1]["n"], "앞 답": BUDGET_ASK}, ensure_ascii=False) + "\n")
    else:
        spoken_log.append(project, record, before=BUDGET_ASK)
    judge = os.path.join(os.path.dirname(project), "risk_ready_judge.py")
    with open(judge, "w", encoding="utf-8", newline="\n") as f:
        f.write(FAKE_JUDGE)
    return ["--budget", "30만 토큰"], {"FRAMEWORK_JUDGE_CMD": json.dumps([sys.executable, judge])}, undo


OUTPUT = "시험이 통과한다(시험용 계획)"


def output_ready(project):
    """(예외 34번): 작업을 시작하려면 그 요구의 산출물이 검증 계획에 적혀 있어야 한다. 손으로 쓴 장부만 둔 시험 프로젝트에 빠진 것(검증 계획 파일 · 산출물 칸 · 요구 줄)만 채운다.
    칸이 있는데 비워 둔 줄은 건드리지 않는다(빈 산출물을 막는지 보는 시험이 그대로 막히게)."""
    _temp_only(project)
    import csv
    import io
    import re
    ledger, plan = os.path.join(project, "작업장부.csv"), os.path.join(project, "검증계획.csv")
    if not os.path.exists(ledger):
        return

    def table(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        head, _, body = text.partition("\n") if text.startswith("#") else ("", "", text)
        return head, list(csv.reader(io.StringIO(body)))
    rows = table(ledger)[1]
    if not rows or "요구" not in rows[0]:
        return
    want = list(dict.fromkeys(x for r in rows[1:] if len(r) > rows[0].index("요구") for x in re.split(r"[,\s]+", r[rows[0].index("요구")]) if x))
    head, plan_rows = table(plan) if os.path.exists(plan) else ("", [["요구 번호", "결과", "산출물"]])
    if not plan_rows or "요구 번호" not in plan_rows[0]:
        return
    cols = plan_rows[0]
    if "산출물" not in cols:
        cols.append("산출물")
        for r in plan_rows[1:]:
            r.extend([""] * (len(cols) - 1 - len(r)) + [OUTPUT])
    have = {r[cols.index("요구 번호")].strip() for r in plan_rows[1:] if r}
    for q in want:
        if q not in have:
            row = [""] * len(cols)
            row[cols.index("요구 번호")], row[cols.index("산출물")] = q, OUTPUT
            plan_rows.append(row)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(plan_rows)
    new = (head + "\n" if head else "") + buf.getvalue()
    old = open(plan, encoding="utf-8-sig", newline="").read() if os.path.exists(plan) else None
    if new != old:
        with open(plan, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)


def ready_call(project, args, env):
    """도구 부르기 공용(예외 30 · 34번을 없앤 뒤): 작업을 시작하거나 끝내는 부르기 앞에 빠진 산출물을 채우고, 예산 없는 작업 계획 승인에 예산 준비를 붙인다 → (인자, 환경, 되돌리기)."""
    args = tuple(args)
    if any(a == "task" and c in ("진행 중", "끝") for a, c in zip(args, args[2:])):
        output_ready(project)
    return plan_budget(project, args, env)


def plan_budget(project, args, env):
    """도구 부르기 공용: 작업 계획 승인을 예산 없이 부르면 예산 준비를 붙인다 → (인자, 환경, 되돌리기). 그 밖의 부르기는 그대로 돌려준다."""
    args = tuple(args)
    if "--budget" in args or "--record" not in args or not any(a == "approve" and b == "작업계획" for a, b in zip(args, args[1:])):
        return args, env, lambda: None
    more, extra, undo = budget_ready(project, args[args.index("--record") + 1])
    return (*args, *more), {**env, **extra}, undo


if __name__ == "__main__":  # 양성 대조: 임시 폴더 밖이면 멈춘다 · 음성 대조: 임시 폴더에서는 기준과 예산이 남는다
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "p")
        os.makedirs(p)
        risk_baseline(p)
        with open(os.path.join(p, "단계동의.json"), encoding="utf-8") as f:
            assert isinstance(json.load(f)["조건지문"]["칸"], dict)
        args, env, undo = budget_ready(p, "네 승인합니다")
        import spoken_log
        assert args == ["--budget", "30만 토큰"] and spoken_log.read(p)[-1]["text"] == "네 승인합니다" and "30만" in spoken_log.before_of(p, 1)
        undo()
        assert plan_budget(p, ("checklist",), {})[0] == ("checklist",)  # 승인이 아닌 부르기는 그대로
        a2, e2, undo2 = plan_budget(p, ("approve", "작업계획", "--record", "네"), {})
        assert a2[-2:] == ("--budget", "30만 토큰") and "FRAMEWORK_JUDGE_CMD" in e2
        undo2()
        with open(os.path.join(p, "작업장부.csv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("작업 ID,요구\nT-1,REQ-1 REQ-2\n")
        with open(os.path.join(p, "검증계획.csv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("요구 번호,결과,산출물\nREQ-1,,\n")
        ready_call(p, ("task", "T-1", "진행 중"), {})
        with open(os.path.join(p, "검증계획.csv"), encoding="utf-8") as f:
            assert f.read() == "요구 번호,결과,산출물\nREQ-1,,\nREQ-2,," + OUTPUT + "\n"  # 비워 둔 줄은 그대로 · 없는 줄만 더함
        assert spoken_log.read(p) == [] and not os.path.exists(os.path.join(p, spoken_log.BEFORE_NAME))
    try:
        risk_baseline(os.path.expanduser("~"))  # 사용자 폴더는 임시 폴더 밖이다(이 파일 자리는 작업 공간에 따라 임시 폴더 안일 수 있어 쓰지 않음)
        raise SystemExit("임시 폴더 밖에서 멈추지 않았습니다")
    except RuntimeError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("risk_ready:module", _err)
        pass  # 기대한 멈춤(양성 대조)
    print("ok")
