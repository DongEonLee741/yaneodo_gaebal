"""G6h1 상-1 — 위험한 명령의 허락 기록과 안전 확인 기록을 남기는 프레임워크 도구 한 곳(어느 단계에서든 부른다).

왜 따로 있나: 되돌리기(versions.py restore) · 운영 기록(versions.py deployed) 같은 위험 명령은 project.json 의 danger_commands 에 허락(allowed)과 안전 확인(safety)이 있어야 풀린다.
그런데 배포와 운영 단계는 project.json 을 파일 도구로 고칠 수 없어(다른 칸이 바뀌면 안 되므로) 검증 단계로 돌아가야 했다. 이 도구는 그 두 칸만, 이 도구만 쓴다. 다른 칸은 건드리지 않는다.
허락은 약해지지 않는다(G6i: 작은 AI 가 말씀 뜻을 가른다 · 판정을 못 받으면 적지 않는다): 허락은 사용자 말씀에서 나와야 한다 — 말씀기록의 실제 말씀(번호 또는 통째 원문)이고 가장 나중 말씀이어야 한다(core/spoken_log.py fresh_last · 비용 목록 승인과 같은 대조).
말씀이 없거나 지어 낸 글이면 아무것도 적지 않는다. 안전 확인은 AI 가 한 일이라 말씀이 아니라 확인한 내용(10자 이상)을 적는다 · 허락이 안전 확인을 대신하지 않는다.

쓰는 법(--project <폴더> 는 생략하면 이 프레임워크가 든 프로젝트):
  python framework/core/danger_allow.py allow --command versions.py+restore --saying <말씀 번호>
  python framework/core/danger_allow.py allow --command versions.py+restore --record "<말씀 원문 통째>"
  python framework/core/danger_allow.py safety --command versions.py+restore --note "<무엇을 어떻게 확인했나>"
  python framework/core/danger_allow.py status
  python framework/core/danger_allow.py revoke --command git+push   (한 번 준 허락 · 안전 확인을 지운다)
명령 이름은 막는 글에 적힌 위험 명령 이름이다. 빈칸 대신 `+` 로 이어 쓴다(그냥 빈칸으로 쓰면 이 도구를 부르는 명령 자신이 위험 명령으로 읽혀 막힌다).
시험 = adapters/claude-code/test_final_g6h1.py 의 DangerAllow.
# shortcut: 말씀이 막힘 뒤에 나왔는지는 못 본다(막힘 시각 기록이 없어 가장 나중 말씀인지와 작은 AI 의 뜻 판정(앞 AI 답 포함)으로 갈음) · 안전 확인의 내용이 맞는지도 못 본다, 고칠 때 = 작은 AI 판정으로 뜻을 가를 때.
"""
import argparse
import json
import os
import sys
from datetime import date

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_NOTE = 10


def refuse(why, how):
    sys.stderr.write(f"하지 않았습니다: {why}\n할 일: {how}\n")
    return 1


def _words(command):
    from cost_guard import _norm
    return [_norm(w) for w in command.replace("+", " ").split()]


def _listed(project):
    """위험 목록(기본 + 이 프로젝트)의 명령 낱말 튜플 → 원문 목록."""
    import danger_guard
    raw, _costs = danger_guard._read(os.path.join(project, "project.json"))
    return {tuple(m[0]) for m in danger_guard._table(raw)}


def _pick(project, saying, record):
    """→ (말씀 한 줄 또는 None, 안 되는 까닭). 말씀기록의 실제 말씀이고 가장 나중 말씀이어야 한다."""
    import spoken_log
    if saying is not None:
        row = next((r for r in spoken_log.read(project) if r["n"] == saying), None)
        if row is None:
            return None, f"말씀 {saying} 번이 말씀기록에 없습니다(AI 가 지어 적지 않습니다)"
        record = row["text"]
    else:
        record = record or ""
    return spoken_log.fresh_last(project, record, last=True)


def _load(project):
    import cost_guard
    return cost_guard._load(project)


def _save(project, data):
    import cost_guard
    cost_guard._save(project, data)


def _entry_of(items, words):
    from cost_guard import _norm
    return next((e for e in items if isinstance(e, dict) and isinstance(e.get("command"), str) and [_norm(w) for w in e["command"].split()] == words), None)


def _check_command(project, command):
    words = _words(command or "")
    if not words:
        return None, refuse("위험 명령 이름(--command)이 비어 있습니다", "막는 글에 적힌 위험 명령 이름을 `+` 로 이어 적습니다(예: versions.py+restore)")
    if tuple(words) not in _listed(project):
        return None, refuse(f"「{' '.join(words)}」 은(는) 위험 명령 목록에 없는 이름입니다", "막는 글에 적힌 위험 명령 이름을 그대로 적습니다. 목록에 없는 명령은 허락 기록이 필요하지 않습니다")
    return words, 0


def cmd_allow(a):
    words, bad = _check_command(a.project, a.command)
    if words is None:
        return bad
    row, why = _pick(a.project, a.saying, a.record)
    if row is None:
        return refuse(why, "사용자께 이 명령을 실행해도 되는지 쉬운 말로 여쭙고, 그 대답이 가장 나중 말씀이 된 뒤 그 말씀 번호(--saying)나 원문 통째(--record)를 적습니다. 말씀이 없으면 적지 않고 기다립니다")
    import spoken_log
    import word_match
    # G6i 새-중-1: 말씀이 가장 나중 말씀인 것만으로는 허락이 아니다(거절 · 관계없는 말씀도 가장 나중일 수 있다) — 작은 AI 가 「이 명령을 실행해도 된다는 허락인가」 를 가른다. 맞음일 때만 적는다.
    try:
        verdict = word_match.verify(a.project, [word_match.Claim("danger", row["n"], f"위험 명령 「{' '.join(words)}」 을(를) 실행한다")])[0]
    except Exception as _err:  # 판정을 못 받으면 바로 아래에서 허락 기록을 적지 않고 거절한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    if verdict is None or verdict.status == "unknown":
        return refuse("작은 AI 판정을 받지 못해 이 말씀이 실행해도 된다는 허락인지 확인하지 못했습니다(그래서 허락 기록을 적지 않았습니다)",
                      f"같은 말씀 번호로 같은 명령을 잠시 뒤 다시 부릅니다(python {os.path.basename(FRAMEWORK)}/core/danger_allow.py allow --command {_plus(words)} --saying {row['n']}). 계속 안 되면 사용자께 상황을 알리고 허락을 한 번 더 말씀해 달라고 합니다")
    if verdict.status == "no":
        return refuse("그 말씀은 이 명령을 실행해도 된다는 허락으로 보이지 않습니다(거절이거나 다른 이야기입니다) — " + verdict.message, word_match.HOW["danger"])
    data = _load(a.project)
    items = data.setdefault("danger_commands", [])
    entry = _entry_of(items, words)
    if entry is None:
        entry = {"command": " ".join(words)}
        items.append(entry)
    entry["allowed"] = f"{date.today().isoformat()} 사용자 말씀(말씀 {row['n']}): {spoken_log.redact(row['text']).strip()}"
    _save(a.project, data)
    have_safety = bool(str(entry.get("safety") or "").strip())
    print(f"허락 기록을 남겼습니다: 「{' '.join(words)}」 — 말씀 {row['n']}.\n" +
          ("안전 확인 기록도 이미 있습니다. 다시 실행하면 실행 바로 전에 한 번 더 여쭙습니다." if have_safety else
           "허락만으로는 실행되지 않습니다. 이제 안전 확인을 따로 합니다(백업이 있는지 · 대상이 맞는지 · 잃는 것이 없는지) → "
           f"python {os.path.basename(FRAMEWORK)}/core/danger_allow.py safety --command {_plus(words)} --note \"<확인한 내용>\""))
    return 0


def cmd_safety(a):
    words, bad = _check_command(a.project, a.command)
    if words is None:
        return bad
    note = (a.note or "").strip()
    if len(note) < MIN_NOTE:
        return refuse(f"안전 확인한 내용(--note)이 너무 짧거나 없습니다({MIN_NOTE}자 이상)", "무엇을 어떻게 확인했는지(백업 · 대상 · 잃는 것)를 한두 문장으로 적습니다. 확인이 안 됐으면 적지 말고 사용자께 알립니다")
    data = _load(a.project)
    items = data.setdefault("danger_commands", [])
    entry = _entry_of(items, words)
    if entry is None:
        entry = {"command": " ".join(words)}
        items.append(entry)
    entry["safety"] = f"{date.today().isoformat()} AI 확인: {note}"
    _save(a.project, data)
    have_allowed = bool(str(entry.get("allowed") or "").strip())
    print(f"안전 확인 기록을 남겼습니다: 「{' '.join(words)}」.\n" +
          ("두 기록(허락 · 안전 확인)이 갖춰졌습니다. 명령을 다시 실행하면 실행 바로 전에 한 번 더 여쭙습니다." if have_allowed else
           "허락 기록이 아직 없습니다. 사용자께 여쭙고 말씀을 받은 뒤 allow 로 남깁니다."))
    return 0


def _plus(words):
    import danger_guard
    return danger_guard._plus(words)


def cmd_revoke(a):
    """한 번 준 허락과 안전 확인을 지운다(허락을 거두는 일이라 말씀이 없어도 한다 · 2026-11-24 Codex 전용화: 지우는 명령이 없었다)."""
    words = _words(a.command or "")
    if not words:
        return refuse("위험 명령 이름(--command)이 비어 있습니다", "status 로 기록을 보고 지울 명령 이름을 `+` 로 이어 적습니다(예: git+push)")
    data = _load(a.project)
    items = data.get("danger_commands", [])
    entry = _entry_of(items, words)
    if entry is None:
        return refuse(f"「{' '.join(words)}」 의 기록이 없습니다", "status 로 남은 기록을 봅니다")
    entry.pop("allowed", None)
    entry.pop("safety", None)
    if set(entry) <= {"command"}:
        items.remove(entry)
    _save(a.project, data)
    print(f"「{' '.join(words)}」 의 허락 · 안전 확인 기록을 지웠습니다. 다시 실행하려면 허락부터 다시 받습니다.")
    return 0


def cmd_status(a):
    data = _load(a.project)
    items = [e for e in data.get("danger_commands", []) if isinstance(e, dict)]
    print(f"위험 명령 기록 {len(items)} 개(기본 목록은 기록이 없어도 늘 걸려 있습니다)")
    for e in items:
        print(f"- {e.get('command')} · 허락 {'있음' if str(e.get('allowed') or '').strip() else '없음'} · 안전 확인 {'있음' if str(e.get('safety') or '').strip() else '없음'}")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="danger_allow.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    al = sub.add_parser("allow")
    al.add_argument("--command", default="")
    al.add_argument("--saying", type=int, default=None)
    al.add_argument("--record", default="")
    sf = sub.add_parser("safety")
    sf.add_argument("--command", default="")
    sf.add_argument("--note", default="")
    sub.add_parser("status")
    rv = sub.add_parser("revoke")
    rv.add_argument("--command", default="")
    for q in sub.choices.values():
        q.add_argument("--project", default=os.path.dirname(FRAMEWORK))
    a = p.parse_args(argv)
    try:
        return {"allow": cmd_allow, "safety": cmd_safety, "status": cmd_status, "revoke": cmd_revoke}[a.cmd](a)
    except (OSError, ValueError, KeyError, TypeError) as e:  # project.json 이 깨진 경우 등 — 적지 않고 알린다
        return refuse(f"project.json 을 읽거나 쓰지 못했습니다({e})", "파일이 깨졌는지 확인하고 사용자께 알립니다")


if __name__ == "__main__":
    sys.exit(main())
