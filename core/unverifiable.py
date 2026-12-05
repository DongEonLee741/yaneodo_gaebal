"""4회차 F4b T4-B091 REQ-H08-34 ~ 39 — 확인할 수 없는 항목: 먼저 함께 확인할 환경을 만들어 보고, 못 만들면 항목과 까닭을 사용자께 보이고, 흉내 낸 환경의 확인은 구별해 알린다.

progress.py cannot-verify <REQ-n> --attempt <환경을 만들려고 한 것> --reason <까닭> [--made-env] 이 확인불가.jsonl 에 덧붙인다(AI 가 손으로 못 씀).
--attempt 가 비면 받지 않는다(AI 가 먼저 시도해야 한다 · 34). --made-env 면 그 환경에서 확인한 결과는 verify --simulated 로 남기라고 안내하고(36),
못 만들었으면 항목과 까닭을 사용자께 그대로 전할 글로 낸다(38). 넘어갈지는 사용자가 정하며(skip --record <말씀>) 다른 절차는 두지 않는다(35).
report · round-report · all-done 은 흉내 낸 환경에서 확인한 요구를 실제 환경의 것과 따로 이름으로 보인다(36).
시도가 충분했는지(34) · 환경을 「최대한」 갖췄는지(39)는 기계가 못 가린다 — core/instructions.md 의 지침과 사용자 판단에 맡긴다. 시험 = adapters/claude-code/test_round4_f4b.py.
"""
import rework
import wrapup

FILE = "확인불가.jsonl"
SIM = "· 흉내"


def add(project, req, attempt, reason, made_env):
    wrapup.append(project, FILE, {"요구": req, "시도": attempt, "까닭": reason, "환경 만듦": bool(made_env)})


def tried(project, req):
    return any(r.get("요구") == req for r in rework.read(project, FILE))


def user_text(req, attempt, reason, made_env):
    if made_env:
        return (f"요구 {req}: 함께 확인할 수 있는 환경을 만들었습니다({attempt}). 그 환경에서 확인한 결과는 verify {req} --simulated 로 남깁니다 — "
                f"보고에서 「흉내 낸 환경에서 확인함」으로 실제 환경의 확인과 구별되어 나옵니다. 실제 환경에서 못 본 점({reason})은 사용자께 그대로 알립니다.")
    return (f"요구 {req} 은(는) 지금 확인할 수 없습니다 — 까닭: {reason}\n"
            f"함께 확인할 환경을 만들어 보려 했지만 되지 않았습니다(시도: {attempt}).\n"
            f"지금 사용자께 묻지 말고 `round_trial.py later --kind 넘어감 --text \"{req}: {reason}\"` 로 모아 두고 하던 일을 이어 갑니다 — 회차를 마칠 때 써 볼 목록과 함께 답의 「확인하지 못한 것」 에 보입니다(G7c · 멈춤 기준 2026-11-26: 넘어갈지 여쭙고 기다리지 않습니다). "
            f"사용자가 넘어가자고 하시면 skip {req} --record <말씀> 으로 남기며, 그 항목은 「확인 못 한 채 넘어감」으로 남고 확인된 것으로 세지 않습니다.")


def open_items(project, plan, result_kind):
    """확인할 수 없다고 남긴 요구 가운데 아직 통과도 넘어감도 아닌 것 → [(요구, 시도, 까닭)]."""
    last = {}
    for r in rework.read(project, FILE):
        last[r.get("요구")] = r
    done = {(p.get("요구 번호") or "").strip() for p in plan if result_kind(p.get("결과")) in ("통과", "넘어감")}
    return [(req, r.get("시도"), r.get("까닭")) for req, r in last.items() if req not in done and not r.get("환경 만듦")]


def environment_lines(plan, result_kind):
    """흉내 낸 환경에서 확인한 요구와 실제 환경에서 확인한 요구를 따로 이름으로 보이는 줄(흉내가 하나도 없으면 빈 목록)."""
    passed = [((p.get("요구 번호") or "").strip(), p.get("결과") or "") for p in plan if result_kind(p.get("결과")) == "통과"]
    fake = [q for q, res in passed if SIM in res]
    if not fake:
        return []
    real = [q for q, res in passed if SIM not in res]
    return ["흉내 낸 환경에서 확인함: " + " · ".join(fake) + " (실제 환경에서 확인한 것이 아닙니다)", "실제 환경에서 확인함: " + (" · ".join(real) if real else "없음")]


def made_env(project, req):
    """그 요구에 흉내 낸(함께 확인할) 환경을 만들었다고 남긴 기록이 있는가."""
    return any(r.get("요구") == req and r.get("환경 만듦") for r in rework.read(project, FILE))


def missing_marks(project, plan, result_kind):
    """F20 REQ-H08-36: 함께 확인할 환경을 만들었다고 남긴 요구(cannot-verify --made-env)가 통과인데 결과 칸에 「 · 흉내」 표시가 없는 것 → 요구 번호 목록.
    그 환경은 실제가 아니라 흉내이므로 표시가 빠지면 실제 환경의 확인과 섞인다 — 보고에서 가려내 알린다(표시를 붙이려면 verify --simulated 로 다시 남김)."""
    made = {r.get("요구") for r in rework.read(project, FILE) if r.get("환경 만듦")}
    return [(p.get("요구 번호") or "").strip() for p in plan
            if (p.get("요구 번호") or "").strip() in made and result_kind(p.get("결과")) == "통과" and SIM not in (p.get("결과") or "")]


def report_lines(project, plan, result_kind):
    items = open_items(project, plan, result_kind)
    lost = missing_marks(project, plan, result_kind)
    head = [f"흉내 낸 환경에서 확인했다고 남긴 요구인데 흉내 표시가 없는 것 {len(lost)}건: " + " · ".join(lost)
            + " — 실제 환경의 확인과 섞여 보입니다. 실제 환경에서 확인한 것이 아니면 verify <요구> --simulated 로 다시 남깁니다."] if lost else []
    if not items:
        return head
    out = head + [f"확인할 수 없는 항목(아직 정하지 않음) {len(items)}건 — 사용자께 그대로 보이고 넘어갈지 정해 달라고 합니다:"]
    out += [f"  - {req}: {reason} (함께 확인할 환경을 만들어 본 것: {attempt})" for req, attempt, reason in items]
    return out
