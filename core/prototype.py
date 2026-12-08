"""4회차 F3b T4-B074 REQ-H07-122 · 123 — 도구 코드를 시제품으로 두고 넘어가는 길.

프레임워크가 쓰는 도구 코드(명세를 나누고 체크리스트를 만드는 코드 같은 것)가 리뷰에서 거듭 반려되어 멈췄어도, 그 코드가 낸 결과물이 항목마다 맞다고 확인되고 사용자가 허락하면
코드는 시제품으로 두고 결과물로 다음 단계로 넘어갈 수 있다. 그 허락을 기록으로 남기는 길은 이 도구 하나다(기록 = 프로젝트 폴더 시제품기록.json · AI 가 직접 쓰지 못함 · core/protect_guard.py).

  python prototype.py mark <도구 이름> --output <결과물 csv> --id-col <항목 칸 이름> --checks <확인 기록 csv> --approval "<사용자 말씀>" --remaining "<남은 지적>" --formal-task <정식 작업 ID> [--review 작업:<작업 ID>|회차:<번호>]
  python prototype.py status

- 확인 기록 csv = 칸 「항목 · 확인한 방법 · 결과」. 결과물의 항목마다 한 줄이 있고 확인한 방법이 적혀 있고 결과가 「맞음」이어야 한다(122).
- 허락 = 말씀기록.jsonl 의 실제 말씀에서 나온 글이어야 한다(core/spoken_log.py fresh_last · 통째로 같고 결과물 · 확인 기록이 만들어진 뒤의 마지막 말씀 · AI 가 지어 쓴 허락 · 옛 말씀은 못 쓴다).
- 남은 지적은 비워 둘 수 없고, 정식으로 만드는 작업(작업장부.csv 의 작업 ID)이 이어져 있어야 한다(123). status 는 그 작업이 끝났는지 · 결과물이 확인 뒤에 바뀌었는지 보인다.
shortcut: 「항목마다 맞다」는 기록의 한 줄 한 줄이 있는지만 보고 확인한 방법이 충분한지 · 결과가 실제로 맞는지는 못 본다(AI 시험 · 다른 AI 몫), 고칠 때 = 확인 기록을 기계가 다시 돌려 볼 수 있게 만들 때
단계 옮김 대조(F19 REQ-H07-122): 도구 코드의 리뷰가 반려로 멈췄는데(상한 뒤 남은 지적을 기록함 · code_review.py leftover) 시제품 기록(mark)도 없이 개발을 떠날 수는 없다 — stopped_tools 가 그런 도구를 찾고
  core/stage.py 의 개발 끝 점검(development_end_problems)이 부른다. 도구 코드인지는 그 작업(회차)의 목적 · 요구 문장에 TOOL_WORDS 가 든 것으로 안다.
  시험 = adapters/claude-code/test_round4_f3b.py 의 B074Prototype · test_final_f19.py 의 StoppedToolNeedsPrototype.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import sys
from datetime import datetime

import ledger_io
import spoken_log

RECORD = "시제품기록.json"
OK_WORDS = ("맞음", "맞다", "통과")
# shortcut: 도구 코드는 작업 목적 · 요구 문장에 이 낱말이 든 것으로만 안다(낱말 밖의 도구는 놓침 · 일반 코드를 도구로 잘못 볼 수도 있어 그때는 mark 를 부르거나 코드를 고쳐 다시 리뷰받는다), 고칠 때 = 도구 코드를 장부에 표시하는 칸이 생길 때
TOOL_WORDS = ("도구", "스크립트", "생성기", "변환기", "자동 생성", "체크리스트를 만드는", "명세를 나누")


class Refuse(Exception):
    def __init__(self, why, how):
        super().__init__(why)
        self.why, self.how = why, how


APPROVAL_HOW = ("지금 사용자께 묻지 말고 `round_trial.py later --kind 시제품 --text \"<도구 이름>: 반려된 코드를 시제품으로 둘지\"` 로 모아 두고 하던 일을 이어 갑니다 — 회차를 마칠 때 써 볼 목록과 함께 "
                "「이 결과물은 항목마다 맞게 확인했고 코드는 시제품으로 둡니다」 를 한 번에 여쭙고, 그 뒤 가장 나중에 하신 말씀을 한 글자도 빼지 말고 --approval 에 적어 다시 부릅니다(G7c)")


def _table(path):
    if not os.path.isfile(path):
        raise Refuse(f"{os.path.basename(path)} 파일을 찾지 못했습니다", "경로를 확인해 다시 부릅니다")
    return ledger_io.read_rows(path)  # 작업장부.csv 의 첫 「#」 판 줄을 뗀다(2026-12-08 산출물 검증: 판 줄을 표 머리로 읽어 W-14 를 못 찾음)


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def load(project):
    path = os.path.join(project, RECORD)
    if not os.path.exists(path):
        return []  # 시제품 기록이 아직 없다
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"{RECORD}(시제품 허락 기록)이 깨졌거나 읽을 수 없습니다({type(e).__name__}). 이대로 mark 가 새로 쓰면 그동안의 허락 기록이 말없이 사라지므로 멈춥니다. 사용자께 알려 이 파일을 확인합니다.")
    if not isinstance(data, list):
        raise ValueError(f"{RECORD}(시제품 허락 기록)의 꼴이 틀립니다(목록이어야 합니다). 이대로 새로 쓰면 그동안의 기록이 사라지므로 멈춥니다.")
    return data


def _is_tool(project, scope, target):
    import code_review
    ids = set(code_review.task_ids(project, scope, target))
    sentences = code_review.plan_sentences(project)
    text = " ".join(" ".join([(r.get("목적") or "")] + [sentences.get(q, "") for q in (r.get("요구") or "").replace(",", " ").split()])
                    for r in code_review.ledger(project) if (r.get("작업 ID") or "").strip() in ids)
    return any(w in text for w in TOOL_WORDS)


def stopped_tools(project):
    """리뷰가 반려로 멈췄는데(상한 뒤 남은 지적을 기록함) 시제품 기록이 없는 도구 코드 → [(범위, 대상)]. 이미 통과한 리뷰 · 아직 고치는 중인 리뷰(closed 가 따로 막음)는 아니다."""
    import code_review
    rows = code_review.read(project)
    done = load(project)
    out = []
    for scope, target in sorted({(r.get("범위"), r.get("대상")) for r in rows if r.get("event") == "review"}):
        last = code_review.last_review(project, scope, target)
        if not last or last.get("통과"):
            continue
        if not any(r.get("event") == "leftover" and r.get("범위") == scope and r.get("대상") == target and r.get("리뷰") == last["번호"] for r in rows):
            continue
        if not _is_tool(project, scope, target):
            continue
        names = {f"{scope}:{target}", str(target), *code_review.task_ids(project, scope, target)}
        if any(it.get("리뷰 대상") == f"{scope}:{target}" or it.get("도구") in names for it in done):
            continue
        out.append((scope, target))
    return out


def unchecked_items(ids, checked):
    """확인 기록이 없거나 · 확인한 방법이 비었거나 · 방법이 돌려 보지 않았다고 스스로 말하거나 · 결과가 맞음이 아닌 항목 번호 목록(4회차 F5e 중-3: 근거 없는 「맞음」 을 받지 않는다)."""
    from tech_decision import unverified_method
    return [i for i in ids if i not in checked or not (checked[i].get("확인한 방법") or "").strip() or unverified_method(checked[i].get("확인한 방법"))
            or (checked[i].get("결과") or "").strip() not in OK_WORDS]


def mark(a):
    out_path = os.path.join(a.project, a.output)
    rows = _table(out_path)
    if a.id_col not in (rows[0] if rows else {}):
        raise Refuse(f"결과물에 「{a.id_col}」 칸이 없습니다", "항목 번호가 든 칸의 이름을 --id-col 에 적습니다")
    ids = [(r.get(a.id_col) or "").strip() for r in rows if (r.get(a.id_col) or "").strip()]
    checked = {(r.get("항목") or "").strip(): r for r in _table(os.path.join(a.project, a.checks))}
    bad = unchecked_items(ids, checked)
    if bad:
        raise Refuse(f"결과물 항목 {len(ids)} 개 가운데 확인 기록이 없거나 확인한 방법이 비었거나(또는 돌려 보지 않았다고 쓴 것이거나) 맞다고 하지 않은 것이 {len(bad)} 개 있습니다: {' · '.join(bad[:8])}",
                     "그 항목을 하나씩 원문과 견줘 확인 기록(항목 · 확인한 방법 · 결과 맞음)에 적고, 틀린 것은 결과물을 고친 뒤 다시 부릅니다")
    made = max(os.path.getmtime(out_path), os.path.getmtime(os.path.join(a.project, a.checks)))  # 결과물과 확인 기록이 만들어진 뒤에 하신 마지막 말씀이어야 한다(회차 끝 리뷰 2 중-2: 말씀 조각 · 옛 말씀으로 시제품 허락을 만들지 못하게)
    heard, why = spoken_log.fresh_last(a.project, a.approval, after_at=datetime.fromtimestamp(made).isoformat(timespec="seconds"))
    if heard is None:
        raise Refuse(f"허락으로 적은 글을 받지 않습니다 — {why}",
                     APPROVAL_HOW)
    if not (a.remaining or "").strip():
        raise Refuse("남은 지적이 비어 있습니다", "리뷰가 남긴 지적을 모두 적습니다(남은 것이 정말 없으면 시제품으로 둘 까닭도 없습니다)")
    if not any((r.get("작업 ID") or "").strip() == a.formal_task for r in _tasks(a.project)):
        raise Refuse(f"정식으로 만드는 작업 「{a.formal_task}」 가 작업장부.csv 에 없습니다", "그 도구를 정식으로 만드는 작업을 장부에 더한 뒤 그 작업 번호를 --formal-task 에 적습니다")
    items = load(a.project)
    items.append({"도구": a.tool, "결과물": a.output, "결과물 지문": _sha(out_path), "항목 수": len(ids), "확인 기록": a.checks, "허락": a.approval.strip(),
                  "남은 지적": a.remaining.strip(), "정식 작업": a.formal_task, "리뷰 대상": (a.review or "").strip(), "날짜": datetime.now().isoformat(timespec="seconds")})
    with open(os.path.join(a.project, RECORD), "w", encoding="utf-8", newline="\n") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print(f"시제품으로 기록했습니다: {a.tool} — 결과물 항목 {len(ids)} 개 모두 확인 · 남은 지적은 정식 작업 {a.formal_task} 로 넘깁니다.")
    return 0


def _tasks(project):
    path = os.path.join(project, "작업장부.csv")
    return _table(path) if os.path.isfile(path) else []


def status(a):
    items, tasks, bad = load(a.project), _tasks(a.project), 0
    print(f"시제품으로 둔 도구 {len(items)} 개")
    for it in items:
        task = next((r for r in tasks if (r.get("작업 ID") or "").strip() == it["정식 작업"]), None)
        out_path = os.path.join(a.project, it["결과물"])
        lines = [f"- {it['도구']}: 남은 지적 = {it['남은 지적']} · 정식 작업 = {it['정식 작업']}"]
        if task is None:
            bad += 1
            lines.append("  정식으로 만드는 작업이 장부에서 사라졌습니다(남은 지적이 이어지지 않았습니다)")
        elif (task.get("진행 상태") or "").strip() == "끝":
            lines.append("  정식으로 만들어졌습니다(작업 끝)")
        else:
            lines.append(f"  아직 시제품입니다(정식 작업 상태 = {task.get('진행 상태') or '모름'})")
        if not os.path.isfile(out_path) or _sha(out_path) != it["결과물 지문"]:
            lines.append("  결과물이 확인한 뒤에 바뀌었습니다: 확인 기록이 낡았으니 항목마다 다시 확인해야 합니다")
        print("\n".join(lines))
    return 1 if bad else 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="prototype.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mark")
    m.add_argument("tool")
    for flag in ("--output", "--id-col", "--checks", "--approval", "--remaining", "--formal-task"):
        m.add_argument(flag, required=True)
    m.add_argument("--review", default="")  # 반려로 멈춘 리뷰의 범위:대상(예: 작업:T-7 · 회차:2) — 단계 옮김 대조가 이 도구를 시제품으로 둔 것으로 센다
    for p in (m, sub.add_parser("status")):
        p.add_argument("--project", default=".")
    a = ap.parse_args(argv)
    try:
        return mark(a) if a.cmd == "mark" else status(a)
    except Refuse as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        sys.stderr.write(f"하지 않았습니다: {e.why}\n할 일: {e.how}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
