"""F21 — 회차 닫기: 회차 끝에 모이는 것(써 보실 것 목록 · 만들지 않은 AI 의 판정 · 거짓 보고 시험 · 다른 AI 의 변경 리뷰 · 사용량 · 알려진 약점)을 한 명령으로 보인다.

쓰는 법: python progress.py round-close <회차> [--sessions <수>] --project <폴더>
- 회차 작업이 모두 끝난 뒤에만 한다(판정 · 거짓 보고 시험은 회차 끝에만 돈다 · REQ-H08-121). 끝나지 않았으면 무엇이 남았는지 알리고 멈춘다.
- 하는 일: ① 써 보실 것 목록 하나를 만들어 보임(round_trial list · REQ-H07-207) ② 회차 보고(progress.py round-report) ③ 회차 끝 차례에서 빠진 것(trust.round_end_missing).
- 닫는 일 자체는 기록을 새로 쓰지 않는다(읽기 + 목록 만들기뿐). 사용자 몫은 늘지 않는다: 이 명령이 보인 목록을 사용자께 보이고, 써 보신 말씀 하나를 round_trial batch 로 받는 일은 이전과 같다.
새로 더한 요소를 사용자가 써 본 기록이 없으면 닫기가 「아직」 으로 알린다(REQ-H07-144 · 막지는 않는다 — 작업 단위마다의 사람이 써 본 기록은 all-done 이 이미 요구한다).
시험 = adapters/claude-code/test_final_f21.py. 한계 = 아래 shortcut 줄과 제작 기록.
"""
import os
import sys

# 판정 기록(독립판정기록.jsonl)을 지키는 장치가 막지 못하는 길 — limits.md 의 독립판정기록 줄과 같은 내용(REQ-H08-125). 보고 · 회차 닫기가 사용자께 쉬운 말로 알린다.
JUDGE_GAPS = (
    "AI 가 파이썬 같은 도구로 독립판정기록.jsonl 에 직접 줄을 쓰는 길(그렇게 쓴 줄은 진짜 다른 AI 의 판정과 겉으로 구별되지 않습니다)",
    "판정을 부르는 명령을 환경 변수(FRAMEWORK_JUDGE_RUN_CMD)로 바꾸는 길(바꾼 명령이 내놓은 답은 다른 AI 의 판정이 아닐 수 있습니다)",
)


def gap_lines():
    """REQ-H08-125: 판정 기록 보호로 막지 못하는 길을 사용자께 알리는 줄들(쉬운 말)."""
    lines = ["알려진 약점(판정 기록 보호로 막지 못하는 길 — 「다른 AI 확인」 숫자를 믿을 때 알고 계셔야 합니다):"]
    lines += [f"  - {g}" for g in JUDGE_GAPS]
    lines.append("  사용자가 하실 일은 없습니다. 이 숫자가 의심스러우시면 판정 기록(독립판정기록.jsonl)의 「판정 세션」 이 실제 판정 호출과 맞는지 AI 에게 보이라고 하십시오.")
    return lines


def review_line(project, round_name):
    """REQ-H08-103: 변경을 읽은 다른 AI 리뷰(코드리뷰기록.jsonl)를 프로그램을 돌린 판정(독립판정기록.jsonl)과 따로 한 줄로 보인다."""
    try:
        import code_review
        last = code_review.last_review(project, "회차", code_review.norm_target("회차", round_name))
    except Exception as _err:  # 회차 리뷰 기록을 못 읽으면 리뷰가 없는 것으로 본다(더 엄격)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        last = None
    if not last:
        return "변경을 읽은 다른 AI 리뷰(프로그램을 돌린 판정과 따로 기록됨): 확인 못 함(이 회차의 리뷰 기록 없음)"
    got = []
    for key in code_review.VERDICTS:
        verdict = last.get(key.replace(" 판정", "")) if isinstance(last.get(key.replace(" 판정", "")), dict) else last.get(key)
        got.append(f"{key} {(verdict or {}).get('결과') or '확인 못 함'}" if isinstance(verdict, dict) else f"{key} 확인 못 함")
    return f"변경을 읽은 다른 AI 리뷰(프로그램을 돌린 판정과 따로 기록됨 · 코드리뷰기록.jsonl): {last.get('번호', '')} · " + " · ".join(got)


def budget_line(project, used):
    """REQ-H07-192: 판정과 거짓 보고 시험이 쓴 양이 판정 상한을 넘었으면 알린다(상한 = project.json 의 judge_token_limit · 없으면 30만)."""
    try:
        import judge_run
        limit = judge_run.token_limit(project)
    except Exception as e:  # K12b2: 상한을 못 읽으면 「넘지 않음」 으로 보이지 않게 확인 못 함을 알린다(보고는 막지 않는다)
        return f"알림: 판정 사용량 상한을 읽지 못해 쓴 양을 상한과 견주지 못했습니다(확인 못 함: {type(e).__name__}). 상한을 넘지 않았다는 뜻이 아닙니다."
    if used and used > limit:
        return f"알림: 회차 끝 판정과 거짓 보고 시험의 사용량 {used} 토큰이 판정 사용량 상한 {limit} 을 넘었습니다 — 이 회차 예산이 이미 찼으니 판정을 더 받기 전에 사용자께 늘릴지 여쭙니다."
    return ""


def extra_report_lines(project, round_name, used):
    """round-report 끝에 붙는 줄들(읽기만 한다 · 못 만들어도 보고를 막지 않는다)."""
    out = [review_line(project, round_name)]
    line = budget_line(project, used)
    if line:
        out.append(line)
    out += gap_lines()
    return out


def _rows(a):
    import progress
    return progress.table_or_empty(a, progress.LEDGER)[0]


def trial_missing(a, rows, round_name):
    """REQ-H07-144: 그 회차에 새로 더한 요소를 써 본 기록(user-trial --new-only · round_trial batch)이 없으면 참. 작업 단위를 써 본 기록은 대신하지 않는다(요구 = 「새로 더한 요소만 써 본 기록이 있고」 · T13).
    shortcut: 기록이 있는지만 본다(말씀이 실제 써 본 말씀인지는 user-trial · batch 가 말씀기록과 맞춘다 · 새 요소만 써 봤는지는 못 봄), 고칠 때 = 써 본 말씀이 엉뚱한 기록으로 채워진 일이 실제로 나올 때."""
    import progress
    name = progress.rnd(round_name)
    return not any(t.get("새 요소만") and progress.rnd(t.get("회차")) == name for t in progress.heard_trials(a))


def cmd_close(a):
    """round-close 본체. 회차 작업이 모두 끝나지 않았으면 Stop(무엇이 남았는지 · 어떻게 하면 풀리는지)."""
    import progress
    import round_trial
    from spec_pipeline import Stop
    rows = _rows(a)
    mine = [r for r in rows if progress.rnd(r.get("회차")) == progress.rnd(a.round)]
    if not mine:
        raise Stop(f"회차 {a.round} 의 작업이 작업장부.csv 에 없습니다", "회차 칸이 맞는지 확인해 다시 부르십시오")
    open_tasks = [r.get("작업 ID") for r in mine if (r.get("진행 상태") or "").strip() != "끝"]
    if open_tasks:
        raise Stop(f"회차 {a.round} 에 아직 끝나지 않은 작업이 있어 회차를 닫지 않았습니다: " + " · ".join(str(t) for t in open_tasks),
                   "작업을 모두 끝낸 뒤 다시 부르십시오(만들지 않은 AI 의 판정 · 거짓 보고 시험 · 사용자가 써 보는 일은 회차 끝에만 합니다)")
    print(f"회차 {a.round} 닫기")
    round_trial.cmd_list(a.project, a.round)
    print("---")
    progress.cmd_round_report(a)
    print("---")
    import trust
    found = trust.round_end_missing(a.project, need_all_done=True)
    if found is not None and found[1]:
        print("회차 끝 차례에서 빠진 것: " + " · ".join(found[1]) + f" — 빠진 단계를 채운 뒤 `round-close {a.round}` 를 다시 부르면 이 목록이 줄어듭니다.")
    else:
        print("회차 끝 차례의 모든 단계가 기록에 있습니다.")
    if trial_missing(a, rows, a.round):  # T13 REQ-H07-144: round-report 가 「문제」 로 보이는 빠진 기록을 회차 닫기도 같은 기준으로 막는다(알림만 하고 지나가던 것을 바꿈)
        block, note = trial_gate(a.round)
        if block:
            raise Stop(*block)
        print(note)
    return 0


def trial_gate(round_name):
    """써 본 기록이 없을 때 → (막는 글(까닭, 할 일) 또는 None, 알림 글). 멈춤 기준 1(2026-11-26): 설치본 설정(narrow)에서는 막지 않고 알린다 — 써 보심은 「완료」 의 셋째 층으로 보고에 남는다."""
    if os.environ.get("FRAMEWORK_ANSWER_REWRITE", "").strip().lower() == "narrow":
        return None, (f"회차 {round_name} 의 새 요소를 사용자가 아직 써 보시지 않았습니다 — 위 「써 보실 것」 목록을 답에 보이고, 기다리지 않고 다음 회차로 이어 갑니다"
                      f"(써 보신 말씀이 오면 `round_trial.py batch --round {round_name} --record <말씀>` 로 남깁니다 · 그 전에는 이 회차 요구를 「완료」 라고 하지 않습니다).")
    return ((f"회차 {round_name} 에 사용자가 새로 더한 요소를 써 본 기록이 없어 회차를 닫지 않았습니다",
             f"위 「써 보실 것」 목록을 사용자께 그대로 보이고, 써 보신 말씀 하나를 `round_trial.py batch --round {round_name} --record <말씀>` 로 남긴 뒤 `round-close {round_name}` 를 다시 부르십시오."), "")


if __name__ == "__main__":
    sys.stderr.write("이 파일은 직접 부르지 않습니다: python core/progress.py round-close <회차>\n")
    sys.exit(1)
