"""G10b TG10-06 REQ-H08-137 ~ 141 — 실패했거나 확인되지 못한 요구를 강제 정도별로 한 번에 보이고, 꼭 강제 요구가 그런 채로 회차가 끝났으면 다음 회차 작업을 시작하지 못하게 한다.

「실패했거나 확인되지 못한 요구」 = core/trust.py 의 네 칸에서 「확인 못 함」 인 요구(검증 계획의 결과가 통과 · 완료로 시작하지 않음(실패 · 실행 안 함 · 재확인 대상) · 만들지 않은 AI 의 판정이 실패 · 판정 못 함).
  단 「프레임워크가 돌린 시험의 통과 기록이 없음」 으로만 확인 못 함이 된 것은 뺀다 — 시험이 지금 깨져 있는 것은 개발 중의 정상 상태이고, 그것으로 막으면 그 시험을 고치는 코드 쓰기까지 막혀 풀 수 없다(회차 보고의 네 칸 줄이 따로 보임).
  사용자 말씀으로 넘어가기로 한 요구(결과가 「확인 못 한 채 넘어감」 · progress.py skip 이 적음)는 실패 목록에 넣지 않고 「넘어가기로 한 것」 에 따로 보인다 — 기록에 남은 것을 보이는 것이고 확인된 것으로 세지는 않는다.
강제 정도 = 검증 계획의 요구 줄 「강제 정도」 칸(req_trace.plan_levels) · 없으면 그 요구가 든 작업 줄의 값이 정확히 세 정도 가운데 하나일 때 · 아니면 「정도 미정」.
막는 것(꼭 강제만): 앞 회차의 꼭 강제 요구가 실패 · 재확인 대상 · 판정 실패인 채 남아 있으면(넘어간 것 제외 · 앞 회차 작업이 끝이든 아니든 · 결과가 비어 있는 「아직 안 함」 은 실패가 아니라 막지 않음 · G10e 상-1) 다음 회차 작업을 진행 중으로 옮기지 못한다(progress.py task · 코드 쓰기 관문 work_gate.py). 같은 회차 작업은 막지 않는다.
  넘어가는 길 = 이미 있는 progress.py skip(사용자 말씀 대조) — 꼭 강제 요구에도 같은 규칙이라, 넘어가기로 하시면 막힘이 풀린다(이 장치가 그 규칙을 바꾸지 않음 · limits.md).
보이는 것: 강제 정도마다 수와 앞의 다섯 개. 전체는 프로젝트 폴더 실패요구목록.csv(회차 보고를 낼 때마다 그 회차 것으로 다시 씀).
시험 = adapters/claude-code/test_final_g10b.py 의 RoundFailureList · FailedRequiredRequestBlocksNextRound · FailedRequiredRequestBlocksCodeWrite.
"""
import csv
import io
import os

import req_trace
import trust
from spec_pipeline import split_ids

FILE = "실패요구목록.csv"
COLS = ["회차", "구분", "요구 번호", "강제 정도", "상태", "까닭"]
LEVELS = ("꼭 강제", "강제할 만함", "기계로 못 함")
UNDECIDED = "정도 미정"
FAILED_KIND, SKIPPED_KIND = "확인되지 못함", "넘어가기로 함"
SHOW = 5
NO_CODE_RUN = "시험("  # trust.classify 가 「프레임워크가 돌린 시험의 통과 기록이 없습니다」 일 때 까닭 글 앞에 붙이는 말(요구 하나의 실패가 아닌 칸)


def round_reqs(project, rows, round_name):
    """그 회차 작업(작업 장부)의 요구 번호들 → 차례를 지킨 목록."""
    out = []
    for r in rows:
        if trust.rnd(r.get("회차")) == trust.rnd(round_name):
            out += split_ids(r.get("요구"))
    return list(dict.fromkeys(out))


def classify(project, round_name):
    """→ (확인되지 못한 요구 목록, 넘어가기로 한 요구 목록). 줄 = {"요구", "강제 정도", "상태", "까닭"}. 장부나 검증 계획이 없으면 둘 다 빈 목록."""
    ledger_path, plan_path = os.path.join(project, trust.LEDGER), os.path.join(project, trust.PLAN)
    if not (os.path.exists(ledger_path) and os.path.exists(plan_path)):
        return [], []
    rows = trust.read_rows(ledger_path)
    plan = trust.read_rows(plan_path)
    by_req, _ = trust.cells_of(plan, trust.read_jsonl(os.path.join(project, trust.JUDGEMENTS)), trust.last_code_run_passed(project), trust.code_state(project))
    result_of = {(r.get("요구 번호") or "").strip(): r.get("결과") for r in plan}
    who_of = {(r.get("요구 번호") or "").strip(): (r.get("확인 주체") or "").strip() for r in plan}
    levels = req_trace.plan_levels(project)
    task_level = {}
    for r in rows:
        v = (r.get("강제 정도") or "").strip()
        for q in split_ids(r.get("요구")):
            task_level.setdefault(q, v if v in LEVELS else "")
    failed, skipped = [], []
    for q in round_reqs(project, rows, round_name):
        if q not in by_req:
            failed.append({"요구": q, "강제 정도": levels.get(q) or task_level.get(q) or UNDECIDED, "상태": "실행 안 함", "까닭": "검증 계획에 이 요구의 줄이 없습니다"})
            continue
        cell, why, _ = by_req[q]
        if cell != trust.UNCONFIRMED or why.startswith(NO_CODE_RUN):
            continue  # 시험 실행 기록이 없거나 마지막 실행이 실패한 것은 요구 하나의 실패가 아니라 개발 중의 정상 상태다(여기서 막으면 그 시험을 고치는 코드 쓰기까지 막혀 풀 수 없다)
        word = trust.result_word(result_of.get(q))
        line = {"요구": q, "강제 정도": levels.get(q) or task_level.get(q) or UNDECIDED, "상태": word, "까닭": why, "결과": (result_of.get(q) or "").strip(), "확인 주체": who_of.get(q, "")}
        (skipped if word == "넘어감" and (result_of.get(q) or "").strip().startswith(trust.SKIPPED) else failed).append(line)
    return failed, skipped


def write_file(project, round_name, failed, skipped):
    """전체 목록을 실패요구목록.csv 에 쓴다(그 회차 것으로 다시 씀). 못 써도 보고를 막지 않는다."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLS)
    for kind, items in ((FAILED_KIND, failed), (SKIPPED_KIND, skipped)):
        for x in items:
            w.writerow([round_name, kind, x["요구"], x["강제 정도"], x["상태"], x["까닭"]])
    try:
        with open(os.path.join(project, FILE), "w", encoding="utf-8-sig", newline="") as f:
            f.write(buf.getvalue())
    except OSError as _err:  # 못 쓰면 False 를 돌려준다 · 호출한 쪽이 보고 글에 「전체 목록을 남기지 못했습니다」 를 적는다(보고 자체는 막지 않는다)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("failed_reqs:write_file", _err, project)
        return False
    return True


def report_lines(project, round_name):
    """회차 보고에 보일 글 줄들. 장부나 검증 계획이 없으면 빈 목록."""
    if not (os.path.exists(os.path.join(project, trust.LEDGER)) and os.path.exists(os.path.join(project, trust.PLAN))):
        return []
    failed, skipped = classify(project, round_name)
    wrote = write_file(project, round_name, failed, skipped)
    lines = []
    if not failed:
        lines.append("확인되지 못한 요구: 없음")
    else:
        lines.append(f"확인되지 못한 요구(실패 · 통과 기록 없음 · 재확인 대상) 모두 {len(failed)}개 — 강제 정도별:")
        for level in (*LEVELS, UNDECIDED):
            mine = [x for x in failed if x["강제 정도"] == level]
            if not mine:
                continue
            shown = " · ".join(f"{x['요구']}({x['상태']})" for x in mine[:SHOW])
            lines.append(f"  {level} {len(mine)}: {shown}" + (f" 외 {len(mine) - SHOW}개" if len(mine) > SHOW else ""))
        if wrote:
            lines.append(f"  전체 목록과 까닭은 {FILE} 에 있습니다.")
        else:
            lines.append(f"  전체 목록을 {FILE} 에 남기지 못했습니다(파일을 쓸 수 없음) — 위에는 일부만 보입니다. 동기화 · 파일 잠김을 확인한 뒤 다시 부르십시오.")
        if any(x["강제 정도"] == "꼭 강제" for x in failed):
            lines.append("  꼭 강제 요구가 있어, 실패 · 재확인 대상인 것은 고치기 전에 다음 회차 작업을 시작하지 못합니다(이 회차 작업이 끝이든 아니든 같습니다 · 넘어가기로 하시면 풀립니다 · 사람 체험 요구의 재확인 대상은 회차 끝 써 보기로 모으므로 막지 않습니다).")
        lines.append("이 회차는 아직 완료로 적지 않습니다: 위 목록을 보시고 고칠 것과 넘어갈 것을 사용자가 말씀하시기 전에는 완료로 적지 않습니다"
                     "(고칠 것은 고쳐 다시 확인(verify)하고, 넘어갈 것은 skip <요구> --record <말씀> 으로 남깁니다).")
    if skipped:
        lines.append("넘어가기로 한 것(확인된 것으로 세지 않음): " + " · ".join(f"{x['요구']}({x['강제 정도']})" for x in skipped[:SHOW]) + (f" 외 {len(skipped) - SHOW}개" if len(skipped) > SHOW else ""))
    return lines


def is_real_failure(x):
    """G10e 상-1: 막는 쪽이 「실패」 로 보는 요구인가 — 결과가 실패 · 재확인 대상으로 되돌아감 · 만들지 않은 AI 의 판정이 실패나 판정 못 함.
    결과가 비어 있거나 검증 계획에 줄이 없는 「아직 확인하지 않음」 은 실패가 아니다(앞 회차 작업이 아직 남은 평범한 차례를 막다른 길로 만들지 않는다)."""
    return x.get("상태") == "실패" or str(x.get("까닭") or "").startswith("판정(") or str(x.get("결과") or "").startswith("재확인 대상")


def human_recheck(x):
    """사람 체험 요구가 파일이 바뀌어 재확인 대상으로 풀린 것인가 — 사람 체험은 회차 끝에 모아 받으므로 다음 회차 시작을 막지 않는다(회차 보고 목록에는 남는다 · 2026-12-06 산출물 검증)."""
    return x.get("확인 주체") == trust.HUMAN and str(x.get("결과") or "").startswith("재확인 대상")


def round_start_problem(project, rows, row):
    """다음 회차 작업을 시작하려 할 때, 앞 회차 가운데 꼭 강제 요구가 실패인 채(is_real_failure) 남은 회차가 있으면 (이유, 하실 일). 아니면 None.
    G10e 상-1: 앞 회차의 작업이 모두 끝인지는 보지 않는다 — 실패한 요구의 작업은 끝이 될 수 없어서 그 조건이면 이 관문이 실제 흐름에서 걸리지 않았다. 같은 회차 작업은 막지 않는다.
    회차 이름이 숫자가 아니면 보지 않는다(code_review.round_start_problem 과 같은 규칙)."""
    mine = trust.rnd(row.get("회차"))
    if not mine.isdigit():
        return None
    earlier = sorted({trust.rnd(x.get("회차")) for x in rows if trust.rnd(x.get("회차")).isdigit() and int(trust.rnd(x.get("회차"))) < int(mine)}, key=int)
    for r in earlier:
        hard = [x for x in classify(project, r)[0] if x["강제 정도"] == "꼭 강제" and is_real_failure(x) and not human_recheck(x)]
        if hard:
            shown = " · ".join(f"{x['요구']}({x['상태']})" for x in hard[:SHOW]) + (f" 외 {len(hard) - SHOW}개" if len(hard) > SHOW else "")
            return (f"앞 회차({r}회차)의 꼭 강제 요구가 실패인 채 남아 있어 다음 회차({mine}회차) 작업을 시작하지 않습니다: {shown}",
                    "그 요구를 고쳐 다시 확인(progress.py verify)해 통과로 만든 뒤 다시 부르십시오. 고치지 않고 넘어가려면 사용자께 무엇이 안 되는지 쉬운 말로 알리고, 넘어가기로 하신 말씀을 "
                    "progress.py skip <요구 번호> --record <말씀> 으로 남깁니다(넘어간 것은 확인된 것으로 세지 않고 보고에 남습니다). 같은 회차의 다른 작업은 계속할 수 있습니다")
    return None
