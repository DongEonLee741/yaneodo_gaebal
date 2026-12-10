"""사용자가 써 보는 일을 회차 끝으로 모은다(G7b · REQ-H07-207 · 208 · 도구에 묶이지 않는다 · 시험 = adapters/claude-code/test_final_g7b.py).

문제: 작업 단위가 끝날 때마다 사용자에게 써 보시게 하고 말씀을 받았다(user-trial --unit). 개발 단계에서 사용자의 개입이 너무 잦았다.
새 규칙: 작업 단위마다의 AI 사용성 테스트(usability-run)는 그대로 하고, 사용자가 써 보는 일은 회차를 마칠 때 한 번으로 모은다.
  ① list — AI 가 그 회차의 작업 단위 가운데 써 보실 것을 목록 하나로 보인다(작업단위설명.csv 의 「써 보는 방법」 포함 · 써볼목록.jsonl 에 남김).
  ② batch — 사용자가 하신 말씀 하나(목록을 보인 뒤의 가장 나중 말씀)를 받아, 목록의 작업 단위마다 그 말씀에 이어진 써 본 기록을 사용자써봄.jsonl 에 남긴다
     (말씀 번호 · 목록 번호 · 일괄 표시). 정해진 문장은 요구하지 않고, 써 봤다는 말씀인지는 말씀 대조(core/word_match.py 의 tried)를 다시 쓴다.
     G7d: 작업 단위마다 그 말씀이 「확인함」 · 「고칠 것 있음」 · 「말하지 않음」 인지 같은 대조(tried_ok · tried_fix)로 한 번에 가른다 — 말하지 않은 단위는 기록하지 않고 남았다고 알린다 · 결과를 AI 가 고르는 인자는 없다 · 판정을 받지 못하면 받지 않는다.
     G7e1: 이 판정은 judge_units 한 함수이고 옛 길 progress.py user-trial --unit 도 같은 함수를 지난다(한 기록을 쓰는 두 길이 같은 뜻 검사를 받는다). 판정이 켜지지 않은 설치와 이번 한 번만 실패한 경우는 no_judge_text 가 가려 안내한다.
  제외: AI 사용성 테스트가 아직 없는 작업 단위(먼저 usability-run) · 위험 예외 작업(보안 · 돈 · 데이터 · 되돌리기 어려운 일 — 그 작업에서 지금처럼 user-trial --unit 으로 사용자 확인을 따로 받는다).
  python round_trial.py list --round <회차> [--project <폴더>] · python round_trial.py batch --round <회차> --record "<사용자 말씀>" [--project <폴더>]
"""
import argparse
import json
import os
import sys
from datetime import datetime

LIST = "써볼목록.jsonl"


def _read(project, name):
    rows = []
    try:
        with open(os.path.join(project, name), encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("round_trial:_read", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 써 본 기록은 없는 것으로 본다(더 알리는 쪽)
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("round_trial:_read", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다(써 본 기록이 적게 보인다 · 「써 본 기록 없음」 알림이 더 나오는 쪽)
    return rows


def _append(project, name, row):
    with open(os.path.join(project, name), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _classify(project, rnd):
    """→ (써 보실 단위 목록, AI 사용성 테스트가 먼저인 단위 목록, 위험 예외 단위 목록). 단위 이름은 작업 장부의 그 회차 줄에서 차례대로."""
    import argparse as _ap
    import code_review
    import progress
    import usability
    ns = _ap.Namespace(project=project)
    rows, _ = progress.table_or_empty(ns, progress.LEDGER)
    units = {}
    for r in rows:
        u = progress.unit_of(r)
        if u and progress.rnd(r.get("회차")) == progress.rnd(rnd):
            units.setdefault(u, []).append(r)
    ai_done = usability.units_done(project)
    heard = progress.heard_trials(ns)
    ready, ai_first, risky = [], [], []
    for u, mine in units.items():
        try:
            danger = any(code_review.risk_reason(project, r) for r in mine)
        except Exception as _err:  # 위험을 가리지 못하면 사용자 확인을 미루지 않는 쪽(따로 받는 쪽)으로 둔다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            danger = True
        if danger:
            risky.append(u)
        elif u not in ai_done:
            ai_first.append(u)
        else:
            last_ai = usability.last_at(project, u)
            if not any(h.get("작업 단위") == u and str(h.get("at") or "") > last_ai for h in heard):  # AI 테스트 뒤에 사용자가 이미 써 본 단위는 다시 목록에 올리지 않는다
                ready.append(u)
    return ready, ai_first, risky


def _how(project):
    import work_plan
    try:
        return {(r.get("작업 단위") or "").strip(): (r.get("써 보는 방법") or "").strip() for r in (work_plan.unit_table(project) or [])}
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return {}  # 작업 단위 표를 못 읽으면 써 보는 방법을 모르는 것으로 본다(빈 사전) · 방법 안내만 빠진다


def cmd_list(project, rnd):
    import spoken_log
    ready, ai_first, risky = _classify(project, rnd)
    if ready:
        import code_review
        held = code_review.trial_ready_problem(project, "회차", [rnd])
        if held:
            return _refuse(*held)
    if not ready:
        print(f"회차 {rnd}: 지금 사용자께서 써 보실 작업 단위가 없습니다(이미 써 보셨거나, 아래의 먼저 할 일이 남았거나, 이 회차에 작업 단위가 없습니다).")
    else:
        how = _how(project)
        print(f"회차 {rnd} 를 마칩니다. 사용자께서 써 보실 것 — 이 목록 하나를 그대로 보이고, 다 써 보신 뒤의 말씀 하나만 받습니다:")
        for i, u in enumerate(ready, 1):
            print(f"  {i}. 「{u}」: {how.get(u) or '(써 보는 방법을 작업단위설명.csv 에 적지 않았습니다)'}")
        n = len(_read(project, LIST)) + 1
        _append(project, LIST, {"목록 번호": n, "회차": str(rnd), "작업 단위": ready, "말씀 번호": spoken_log.latest_n(project), "at": datetime.now().isoformat(timespec="seconds")})
        print(f"이 목록을 보인 답 끝에 아래 결정 요청 줄을 그대로 넣습니다(작업 단위 이름이 들어 있어야 말씀이 그 단위들의 결정으로 장부에 적힙니다):\n"
              f"결정 요청: 회차 {rnd} 의 써 보실 것(" + " · ".join(f"「{u}」" for u in ready) + ")을 써 보셨는지(어땠는지)\n말씀을 받으면 말씀 훅이 결정 장부에 적은 번호로 `python <프레임워크 폴더>/core/round_trial.py batch --round {rnd} --record \"〔결정 N〕\" --project .` 를 부릅니다 — 작업 단위마다 그 말씀에 이어진 기록이 남습니다. 글 대신 써 본 화면 사진을 보내셔도 됩니다(그때는 말씀 훅이 알려 주는 표시 글을 --record 에, 사진에서 읽은 것을 --seen 에 적습니다).")
    if ai_first:
        print("먼저 할 일: " + " · ".join(f"「{u}」" for u in ai_first) + " 은(는) AI 사용성 테스트가 없어 목록에 넣지 않았습니다(`progress.py usability-run <작업 단위> --file <파일>` 을 먼저 합니다).")
    if risky:
        print("따로 받을 것: " + " · ".join(f"「{u}」" for u in risky) + " 은(는) 위험 예외 작업(보안 · 돈 · 데이터 · 되돌리기 어려운 일)이라 미루지 않고 그 작업에서 사용자 확인을 받습니다(`progress.py user-trial --unit <작업 단위> --record <말씀>`).")
    later = open_later(project)  # G7c REQ-H07-213: 그때그때 묻지 않고 모아 둔 다른 결정은 써 볼 목록과 함께 한 번에 보인다
    if later:
        print("함께 여쭐 것(그때그때 묻지 않고 모아 둔 것) — 써 볼 목록과 같은 답에 이대로 보이고 말씀 하나로 받습니다:")
        for r in later:
            print(f"  [{r['번호']}] ({r.get('종류')}) {r.get('내용')}")
        print("말씀을 받으면 넘어감은 그 항목의 skip --record, 시제품은 prototype.py mark --approval 에 그 말씀을 적어 처리하고, 처리한 줄은 `round_trial.py later --done <번호>` 로 남깁니다.")
    return 0


def _refuse(why, how):
    sys.stderr.write(f"하지 않았습니다: {why}.\n할 일: {how}\n")
    return 1


def judge_units(project, n, units, lead_item=""):
    """G7e1 새-상-1: 말씀 n 이 작업 단위마다 무엇이었는지(확인함 · 고칠 것 있음 · 말하지 않음)를 묶음 판정 한 번에 가른다 — 회차 끝 batch 와 옛 길 progress.py user-trial --unit 이 같이 부른다(판정 코드를 복사하지 않는다).
    lead_item 이 있으면 그 말씀이 써 봤다는 말인지(tried)도 같은 판정에 앞세운다. → (lead 결과 또는 None, {작업 단위: "ok" | "fix" | "silent"}, 판정을 받지 못한 줄이 있는가)."""
    import word_match
    claims = [word_match.Claim("tried", n, lead_item)] if lead_item else []
    for u in units:
        claims += [word_match.Claim("tried_ok", n, f"작업 단위 「{u}」"), word_match.Claim("tried_fix", n, f"작업 단위 「{u}」")]
    results = word_match.verify(project, claims)
    lead = results[0] if lead_item else None
    rest = results[1:] if lead_item else results
    verdicts = {}
    for i, u in enumerate(units):
        ok, bad = rest[2 * i].status == "ok", rest[2 * i + 1].status == "ok"
        verdicts[u] = "fix" if bad else ("ok" if ok else "silent")  # 고칠 것이 있다는 말이 있으면 확인으로 세지 않는다(둘 다 참이어도 고칠 것 쪽)
    return lead, verdicts, any(r.status == "unknown" for r in results)


def no_judge_text():
    """판정을 받지 못했을 때의 안내(G7e1 새-중-1): 판정이 켜지지 않은 설치(끝내 안 돔)와 이번 한 번만 실패한 경우를 가른다. → (켜지지 않았는가, 쉬운 말 안내)."""
    import ai_judge
    if ai_judge.enabled():
        return False, "이번 한 번 판정이 돌지 않았습니다. 잠시 뒤 같은 명령을 다시 부릅니다(판정이 돌면 받아집니다)."
    return True, ("이 설치에는 말씀의 뜻을 가르는 판정이 켜져 있지 않아 판정을 받지 못했습니다. 이 경우에는 사용자께 쉬운 말로 직접 써 보셨는지 여쭙고, 하신 말씀을 그대로 "
                  "`python <프레임워크 폴더>/core/progress.py user-trial --unit <작업 단위> --record \"<말씀>\" --round <회차> --new-only --project .` 로 남깁니다 — 「판정 없이 받음」 표시와 함께 받으며 "
                  "기술 검증이나 AI 판정으로 세지 않습니다(고칠 것이 있다고 하신 단위는 --result \"고칠 것 있음\" 을 붙입니다).")


PHOTO_HOW = "사진에 실제로 보이는 것(어느 화면이 어떻게 나왔는지 · 오류가 보이면 오류도)을 --seen 에 적어 다시 부릅니다(사진에 없는 것은 적지 않습니다 · 사용자께 글로 다시 보내 달라고 하지 않습니다)"


def cmd_batch(project, rnd, record, seen=""):
    import progress
    import rework
    import spoken_log
    import word_match
    lists = [r for r in _read(project, LIST) if str(r.get("회차")) == str(rnd)]
    if not lists:
        return _refuse(f"회차 {rnd} 의 써 보실 것 목록을 아직 보이지 않았습니다", f"먼저 `round_trial.py list --round {rnd}` 로 목록을 만들어 사용자께 보인 뒤, 사용자의 말씀을 받아 다시 부릅니다")
    shown = lists[-1]
    taken = [r for name in (progress.USER_TRIAL, progress.USER_FIX) for r in _read(project, name) if r.get("목록 번호") == shown.get("목록 번호")]
    if taken:
        return _refuse("이 목록의 써 본 말씀은 이미 받았습니다", "고친 뒤 다시 써 보시게 할 때는 `round_trial.py list` 로 새 목록을 만듭니다")
    after = shown.get("말씀 번호")  # 2026-12-10: 목록을 만들기 직전에 하신 「써 봤습니다」 도 받는다(목록이 그 말씀 뒤에 만들어져 거절됨)
    row, why = spoken_log.fresh_last(project, record, after_n=after - 1 if isinstance(after, int) else after)
    if row is None:
        return _refuse(why, f"목록을 보인 답 끝에 「결정 요청: 회차 {rnd} 의 써 보실 것을 써 보셨는지(어땠는지)」 줄을 넣고, 받은 〔결정 N〕 을 --record 에 적습니다(AI 가 말씀을 지어 적지 않습니다)")
    if any(r.get("말씀 번호") == row["n"] for name in (progress.USER_TRIAL, progress.USER_FIX) for r in _read(project, name)):
        return _refuse("그 말씀은 앞 목록의 써 본 말씀으로 이미 받았습니다", "고친 뒤 다시 써 보시게 하고, 새로 하신 말씀을 받습니다")
    photo = spoken_log.is_photo(row)  # 글 없이 써 본 화면 사진만 보내신 말씀: AI 가 사진에서 읽은 것을 판정에 함께 보내고 기록에 표시한다
    if photo:
        if not seen.strip():
            return _refuse("그 말씀은 글 없이 사진만 보내신 말씀입니다", PHOTO_HOW)
        spoken_log.note_seen(project, row["n"], seen)
    units = list(shown.get("작업 단위") or [])
    # G7d 새-상-3 · 새-중-2: 말씀 하나가 작업 단위마다 무엇이었는지(확인함 · 고칠 것 있음 · 말하지 않음)를 묶음 판정 한 번에 가른다 · 결과를 AI 가 고르는 인자는 없다 · 판정을 받지 못하면 받지 않는다(G7e1: 옛 길 user-trial --unit 도 같은 judge_units 를 지난다)
    lead, verdicts, unknown = judge_units(project, row["n"], units, f"회차 {rnd} 의 작업 단위 {' · '.join(units)}")
    # Plan-결정장부(2026-12-09): 이 판정은 사용자가 하지 않은 말을 써 본 기록으로 적지 않게 막는 쪽이라 그대로 둔다(써 봤다는 말이 아님 · 판정 못 함 · 말하지 않은 단위 = 남기지 않음).
    if lead.status == "no":
        return _refuse(word_match._message(word_match.Claim("tried", row["n"], f"회차 {rnd} 의 작업 단위 {' · '.join(units)}"), record), word_match.HOW["tried"])
    if unknown:
        off, how = no_judge_text()
        return _refuse("써 보신 말씀이 작업 단위마다 어떤 뜻이었는지 가르는 판정을 받지 못해 아무것도 남기지 않았습니다(판정을 받지 못하면 받지 않습니다 · 말씀대조기록.jsonl 에 남겼습니다)", how)
    import usability
    fine, fix, silent, skipped = [], [], [], []
    for u in units:
        bad = verdicts[u] == "fix"
        if bad:  # 고칠 것이 있다는 말이 있으면 확인으로 세지 않는다(둘 다 참이어도 고칠 것 쪽)
            kept = fix
        elif verdicts[u] == "ok":
            kept = fine
        else:
            silent.append(u)  # 말씀이 이 단위를 말하지 않았거나 써 봤다고 하지 않았다 — 기록하지 않는다
            continue
        if u not in usability.units_done(project):
            skipped.append(u)
            continue
        entry = {"기록": record, "at": rework.stamp(), "작업 단위": u, "새 요소만": True, "회차": str(rnd), "일괄": True, "말씀 번호": row["n"], "목록 번호": shown.get("목록 번호"), "결과": progress.TRIAL_RESULTS[1] if bad else progress.TRIAL_RESULTS[0],
                 **({"결정": row["결정"]} if row.get("결정") else {})}
        if photo:
            entry.update({"사진으로 받음": True, "사진에서 본 것": seen.strip()})
        _append(project, progress.USER_FIX if bad else progress.USER_TRIAL, entry)
        kept.append(u)
    if fine:  # 2026-12-10 사용자 결정: 괜찮다고 하신 단위의 사람 체험 요구는 이 말씀 하나로 확인한다(요구마다 다시 여쭙지 않음)
        progress.unit_word_pass(project, fine, f"결정 {row['결정']}" if row.get("결정") else f"말씀 {row['n']}")
    if photo and (fine or fix):
        print("사진으로 받은 기록입니다(사용자의 글이 아니라 AI 가 사진에서 읽은 것으로 갈랐습니다 — 답에 무엇을 읽었는지 한 줄로 알립니다).")
    if fine:
        print(f"말씀 하나로 작업 단위 {len(fine)}개의 사용자가 써 본 기록을 남겼습니다: " + " · ".join(f"「{u}」" for u in fine))
    if fix:
        print("사용자가 고칠 것이 있다고 하신 작업 단위(사람 확인으로 세지 않습니다 · 고친 뒤 다시 써 보시게 합니다): " + " · ".join(f"「{u}」" for u in fix))
    if silent:
        print("말씀에 없어 기록하지 않은 작업 단위(아직 남았습니다 · 사용자께 이 단위를 써 보셨는지 여쭙고, 하신 말씀을 새 목록으로 받습니다): " + " · ".join(f"「{u}」" for u in silent))
    if skipped:
        print("남기지 못한 작업 단위(AI 사용성 테스트 기록이 없음): " + " · ".join(f"「{u}」" for u in skipped))
    return 0


KINDS = ("넘어감", "시제품")  # G7c REQ-H07-213: 명세가 사용자 몫으로 둔 다른 결정 둘 — 확인할 수 없는 항목을 넘어갈지 · 반려된 도구 코드를 시제품으로 둘지
LATER = "함께여쭐것.jsonl"


def open_later(project):
    """아직 여쭙지 않았거나 처리하지 않은 「함께 여쭐 것」 줄들."""
    rows = _read(project, LATER)
    done = {r.get("처리") for r in rows if "처리" in r}
    return [r for r in rows if "번호" in r and r["번호"] not in done]


def cmd_later(project, rnd, kind, text, done):
    """그때그때 묻지 않고 회차 끝 목록 아래 「함께 여쭐 것」 에 모아 둔다(--done <번호> 는 말씀을 받아 처리한 줄)."""
    if done is not None:
        if not any(r["번호"] == done for r in open_later(project)):
            return _refuse(f"처리할 「함께 여쭐 것」 {done} 번이 없습니다", "`round_trial.py list` 에 보인 번호로 다시 부릅니다")
        _append(project, LATER, {"처리": done, "at": datetime.now().isoformat(timespec="seconds")})
        print(f"「함께 여쭐 것」 {done} 번을 처리한 것으로 남겼습니다.")
        return 0
    text = (text or "").strip()
    if kind not in KINDS or not text:
        return _refuse("종류는 " + " · ".join(KINDS) + " 가운데 하나이고 내용(항목과 까닭)이 있어야 합니다", "이 두 가지만 모읍니다 — 올리기 허락 · 돈 · 개인정보 · 바깥 전송 · 되돌리기 어려운 일은 모으지 않고 그 자리에서 여쭙습니다")
    if any(r.get("종류") == kind and r.get("내용") == text for r in open_later(project)):
        print("이미 모아 둔 것입니다(같은 내용을 다시 모으지 않았습니다).")
        return 0
    n = max((r["번호"] for r in _read(project, LATER) if "번호" in r), default=0) + 1
    _append(project, LATER, {"번호": n, "회차": str(rnd or ""), "종류": kind, "내용": text, "at": datetime.now().isoformat(timespec="seconds")})
    print(f"「함께 여쭐 것」 {n} 번으로 모았습니다. 지금 사용자께 묻지 말고 하던 일을 이어 갑니다 — 회차를 마칠 때 `round_trial.py list` 의 써 볼 목록 아래에 함께 보입니다.")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="round_trial.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    b = sub.add_parser("batch")
    b.add_argument("--record", required=True)
    b.add_argument("--seen", default="")  # 사진만 보내신 말씀일 때 AI 가 그 사진에서 읽은 것
    lt =sub.add_parser("later")
    lt.add_argument("--kind", default="")
    lt.add_argument("--text", default="")
    lt.add_argument("--done", type=int, default=None)
    for p in sub.choices.values():
        p.add_argument("--round", required=p.prog.endswith(("list", "batch")))
        p.add_argument("--project", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        return cmd_list(a.project, a.round)
    if a.cmd == "later":
        return cmd_later(a.project, a.round, a.kind, a.text, a.done)
    return cmd_batch(a.project, a.round, a.record, a.seen)


if __name__ == "__main__":
    sys.exit(main())
