"""승인 이어가기(G7a · REQ-H07-221 · 222 · 도구에 묶이지 않는다 · 시험 = adapters/claude-code/test_final_g7a.py).

문제(4회차 상-1 · 중-1 · 새-중-4): 승인한 문서 파일이 승인 뒤에 한 글자라도 바뀌면 판이 달라져 같은 승인을 다시 받았다. 작업 범위 칸 하나 · 장부를 승인 말씀 뒤에 만듦 · 쉬운 말로 미리 보인 큰 고침이 모두 그랬다.
새 규칙(사람용 명세 1.15): 기능 · 화면에 보이는 글 · 비용 · 다섯 결정 영역에 해당하는 내용이 바뀔 때만 다시 승인받는다. 그 밖의 고침(작업이 쓰는 파일 범위 · 차례 · 표기)은 AI 가 고치고 「제가 정한 것」으로 알리며 앞의 승인은 이어진다.
어느 쪽인지는 만들지 않은 AI(작은 AI 판정 · core/word_match.py verify_change → core/ai_judge.py 「carry」)가 가르고, 판정을 받지 못하면 다시 승인받는다.

두 길이 이 모듈을 부른다.
① `spec_pipeline.py carry <설계계획|작업계획>` — 이미 승인한 문서가 승인 뒤에 바뀌었을 때. 승인본 사본과 달라진 곳만 판정에 넘기고, 그 밖의 고침이면 승인.json 의 판을 지금 판으로 옮긴다.
② `spec_pipeline.py approve` — 승인 말씀 뒤에 파일이 만들어지거나 고쳐졌을 때(사용자가 보지 못한 내용). 앞 AI 답과 함께 판정에 넘기고, 그 밖의 고침이면 첫 승인으로 받는다.
판정은 이 두 관문에서만 부른다(답마다 부르지 않는다). 이어졌다는 사실은 승인기록.jsonl(「이어짐」)과 작은고침기록.jsonl(「이어진 고침 반영」)에 남고, 알림 글이 「제가 정한 것」으로 고친 곳을 그대로 보인다.
하지 않는 것: 기계용 명세 · 사람용 명세(요구 문장이 곧 기능이다 — 작은 어긋남은 `amend`, 그 밖에는 다시 승인) · 작업이 더해지거나 빠진 장부 · 작업 장부의 「요구」 칸 · 「강제 정도」 칸이 바뀐 장부(G7d 새-중-5: 판정이 요구 문장을 볼 수 없어 판정을 부르지 않고 다시 승인) · 배포와 운영 단계(G7d 새-하-2: 작은 수정 길 `stage.py small`).
견주는 바탕(G7d 새-하-1): 늘 사용자 말씀으로 승인한 판(승인.json 의 「승인한 판」 · 없으면 「판」)이다. 이어 둔 판이 바탕이 아니라서 나눠 부르거나 되풀이해도 판정은 처음 승인본과의 전체 차이를 본다.
"""
import difflib
import json
import os
import shutil
from datetime import datetime

import small_amend
import spoken_log
import word_match

LABELS = ("설계계획", "작업계획")
MAX_LINES = 40  # 판정에 넘기는 바뀐 줄(작업 칸) 수 상한(넘으면 판정을 부르지 않고 다시 승인)
MAX_CHARS = 2800  # 판정에 넘기는 글자 수 상한(word_match.verify_change 가 3000자에서 자른다 — 잘린 채로 맞음이 나오지 않게 그 안에서 거른다)
LOG = "승인기록.jsonl"
GUARDED_COLS = ("요구", "강제 정도")  # 이 칸이 바뀐 작업 장부는 판정 없이 다시 승인(G7d 새-중-5)
REAPPROVE = "사용자께 무엇이 어떻게 바뀌는지 쉬운 말로 보이고 받은 말씀을 그대로 `spec_pipeline.py approve {label} --record <말씀>` 의 --record 에 적어 다시 승인받습니다(AI 가 말씀을 지어 적지 않습니다)."


class Refused(Exception):
    def __init__(self, why, how):
        super().__init__(why)
        self.why, self.how = why, how


def _jload(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 None 으로 돌려준다 · 부르는 쪽이 기록 없음으로 처리해 승인을 이어가지 않고 다시 승인받는 쪽이다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("approval_carry:_jload", _err)
        return None


def _read_lines(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n").splitlines()


def _text_item(sp, old_lines, new_lines):
    """글 문서: 달라진 줄만 → (item 글, 바뀐 줄 수). 바뀐 곳이 없으면 ("", 0)."""
    gone, came = [], []
    for line in difflib.unified_diff(old_lines, new_lines, n=0, lineterm=""):
        if line.startswith(("---", "+++", "@@")):
            continue
        (gone if line.startswith("-") else came).append(line[1:])
    gone, came = [sp._line_value(x) for x in gone if x.strip()], [sp._line_value(x) for x in came if x.strip()]
    if not gone and not came:
        return "", 0
    return "전(지워진 줄): " + (" / ".join(gone) or "없음") + " → 후(더해진 줄): " + (" / ".join(came) or "없음"), len(gone) + len(came)


def _row_text(sp, row):
    return " · ".join(f"{c} 「{(row.get(c) or '').strip()}」" for c in sp.STRUCT_COLS if c != "작업 ID")


def _plan_item(sp, old_rows, new_rows, label):
    """작업 장부: 구조 칸(진행 상태 뺀 칸)이 바뀐 곳만 → (item 글, 바뀐 칸 수). 작업이 더해지거나 빠졌거나 번호가 겹치거나 「요구」 · 「강제 정도」 칸이 바뀌었으면 Refused(범위가 달라진 것 · 판정을 부르지 않고 다시 승인)."""
    old, new = {r.get("작업 ID"): r for r in old_rows}, {r.get("작업 ID"): r for r in new_rows}
    if len(old) != len(old_rows) or len(new) != len(new_rows) or set(old) != set(new):
        raise Refused("작업이 더해지거나 빠졌거나 번호가 겹쳐 있습니다(범위가 달라지는 고침입니다)", REAPPROVE.format(label=label))
    parts = []
    for tid, row in new.items():
        for col in sp.STRUCT_COLS:
            a, b = (old[tid].get(col) or "").strip(), (row.get(col) or "").strip()
            if a != b:
                if col in GUARDED_COLS:  # G7d 새-중-5: 판정에 요구 번호만 넘어가서는 무슨 요구가 옮겨졌는지 알 수 없고, 강제 정도는 값 한 낱말이라 표기처럼 보인다 — 판정 없이 다시 승인
                    raise Refused(f"작업 {tid} 의 「{col}」 칸이 바뀌었습니다(어떤 요구를 어느 작업이 맡는지 · 얼마나 강하게 지키는지가 달라지는 고침이라 판정에 맡기지 않습니다)", REAPPROVE.format(label=label))
                parts.append(f"작업 {tid} 의 「{col}」: 「{a}」 → 「{b}」")
    if [r.get("작업 ID") for r in old_rows] != [r.get("작업 ID") for r in new_rows]:
        parts.append("작업 차례: " + " → ".join(r.get("작업 ID") or "" for r in new_rows) + " (전: " + " → ".join(r.get("작업 ID") or "" for r in old_rows) + ")")
    return " ; ".join(parts), len(parts)


def _whole_item(sp, path, label):
    """승인본 사본이 없는 첫 승인: 문서 전체 줄을 판정에 넘긴다 → (item 글, 줄 수)."""
    if label == sp.PLAN_TARGET:
        rows = sp.read_csv_rows(path)
        parts = [f"작업 {r.get('작업 ID')}: {_row_text(sp, r)}" for r in rows]
        return "새로 만든 작업 장부 — " + " ; ".join(parts), len(parts)
    lines = [x.strip() for x in _read_lines(path) if x.strip()]
    return "새로 만든 문서의 줄: " + " / ".join(lines), len(lines)


def _judge(project, item, count, label, shown=""):
    """상한을 넘으면 Refused · 판정이 맞음이 아니면 Refused · 맞음이면 조용히 돌아간다."""
    if not item or count <= 0:
        raise Refused("바뀐 곳을 가리지 못했습니다", REAPPROVE.format(label=label))
    if count > MAX_LINES or len(item) > MAX_CHARS:
        raise Refused(f"바뀐 곳이 너무 많아({count}곳 · {len(item)}자) 승인이 이어지는지 가릴 수 없습니다", REAPPROVE.format(label=label))
    try:
        result = word_match.verify_change(project, item, shown)
    except Exception as _err:  # 판정이 망가지면 다시 승인(안전한 쪽)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        result = None
    if result is None or result.status == "unknown":
        raise Refused("만들지 않은 AI 의 판정을 받지 못해 승인이 이어지는지 가릴 수 없습니다(안전한 쪽으로 다시 승인받습니다)", REAPPROVE.format(label=label))
    if result.status == "no":
        raise Refused("고친 곳이 기능 · 화면에 보이는 글 · 비용 · 결정 영역에 닿는 것으로 판정되었습니다(그 밖의 고침이 아닙니다)", REAPPROVE.format(label=label))


def _copy_kept(sp, project, label, ver, path):
    kept = sp.kept_copy_path(project, label, ver)
    if not os.path.exists(kept):
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copyfile(path, kept)


def _file_and_version(sp, project, label):
    plan = label == sp.PLAN_TARGET
    name = sp.LEDGER_FILE if plan else sp.TARGETS[label]
    path = os.path.join(project, name)
    if not os.path.exists(path):
        raise Refused(f"{name} 이 없습니다", "파일을 확인하십시오")
    return name, path, (sp.plan_version(path) if plan else sp.sha12(path))


def _in_operation(project):
    """G7d 새-하-2: 배포와 운영 단계인가 — 운영 중인 프로그램의 고침은 작은 수정(stage.py small) 길로 가고, 승인 이어가기는 거기서 쓰지 않는다."""
    try:
        from stage_guard import current
        return current(project) == "배포와 운영"
    except Exception as _err:  # 단계 기록을 못 읽으면 stage_guard.current 가 이미 막는 쪽(구상)으로 읽고 이 예외는 그 밖의 오류 때만이다 · 운영 단계가 아닌 것으로 보면 승인 이어가기 길이 열리지만 그 길도 아래 _judge 가 판정을 못 받으면 Refused 로 다시 승인을 받게 한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return False


def carry(project, label, sp):
    """① 승인한 문서가 승인 뒤에 바뀌었을 때 → 알릴 글 줄 목록. 이어갈 수 없으면 Refused(승인과 파일은 그대로)."""
    if _in_operation(project):
        raise Refused("지금은 배포와 운영 단계라 승인을 이어 두지 않습니다(운영 중인 프로그램의 고침은 기록 없이 승인된 채로 남으면 안 됩니다)",
                      "고칠 것이 작은 수정이면 `python <프레임워크 폴더>/core/stage.py small --record \"<사용자 말씀>\" --note \"<무엇을 고치는지 한 줄>\" --project .` 로 작은 수정 길을 지납니다. 기능 · 화면 글 · 비용에 닿으면 사용자께 보이고 다시 승인받습니다")
    if label not in LABELS:
        raise Refused(f"「{label}」 은 승인을 이어 두는 대상이 아닙니다(설계 계획 · 작업 계획만)", "기계용 명세의 작은 어긋남은 `amend`, 그 밖의 고침은 사용자께 보이고 다시 승인받습니다")
    rec = _jload(os.path.join(project, "승인.json"))
    entry = rec.get(label) if isinstance(rec, dict) else None
    if not isinstance(entry, dict) or not entry.get("판"):
        raise Refused(f"「{label}」 은 아직 승인받지 않아 이어갈 승인이 없습니다", REAPPROVE.format(label=label))
    name, path, now = _file_and_version(sp, project, label)
    if entry["판"] == now:
        return [f"바뀐 곳이 없습니다 — 「{label}」 승인은 지금 {name} 그대로입니다(판 {now})."]
    old_path = sp.kept_copy_path(project, label, entry.get("승인한 판") or entry["판"])  # G7d 새-하-1: 견주는 바탕은 늘 사용자 말씀으로 승인한 판(이어 둔 판이 아니다)
    if not os.path.exists(old_path):
        raise Refused("승인했을 때의 사본이 없어 무엇이 바뀌었는지 견줄 수 없습니다", REAPPROVE.format(label=label))
    if label == sp.PLAN_TARGET:
        item, count = _plan_item(sp, sp.read_csv_rows(old_path), sp.read_csv_rows(path), label)
    else:
        item, count = _text_item(sp, _read_lines(old_path), _read_lines(path))
    _judge(project, item, count, label)
    return _record(sp, project, label, name, path, entry, rec, now, item, "")


def _record(sp, project, label, name, path, entry, rec, now, item, said):
    """이어가기로 정한 뒤의 기록 갱신과 알림 글(① 에서는 승인.json 의 판을 옮기고 · ② 에서는 approve 가 승인을 기록한다 — said 가 있으면 ②)."""
    at = datetime.now().isoformat(timespec="seconds")
    old_ver = entry.get("판")
    if not said:
        entry["승인한 판"] = entry.get("승인한 판") or old_ver  # G7d 새-하-1: 사용자 말씀으로 승인한 판은 처음 그대로 두고 그 위에 쌓인 판만 옮긴다(견주는 바탕)
        entry["판"] = now
        entry["이어진 고침 수"] = int(entry.get("이어진 고침 수") or 0) + 1
        with open(os.path.join(project, "승인.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
            f.write("\n")
        with open(os.path.join(project, LOG), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"대상": label, "판": now, "기록": entry.get("기록"), "at": at, "이어짐": True, "고친 곳": item[:600]}, ensure_ascii=False) + "\n")
        _copy_kept(sp, project, label, now, path)
    small_amend.note_carried(project, label, name, now, item, said)
    lines = [f"「{label}」 승인이 이어졌습니다(판 {old_ver or '없음'} → {now}" + (f" · 사용자 말씀으로 승인한 판 {entry.get('승인한 판')} 에서 이어진 고침 {entry.get('이어진 고침 수')}번째" if entry.get("승인한 판") else "") + "). 만들지 않은 AI 의 판정이 고친 곳을 기능 · 화면에 보이는 글 · 비용 · 다섯 결정 영역에 닿지 않는 그 밖의 고침으로 보았습니다.",
             f"제가 정한 것: {name} 에서 달라진 곳 — {item[:600]}",
             f"AI 가 할 일: 끝 보고에 위 고친 곳을 그대로 적고 「제가 정한 것」 으로 사용자께 알립니다(사용자께 다시 승인을 묻지 않습니다 · {small_amend.LOG_NAME} 에 「이어진 고침 반영」 으로 남겼습니다)."]
    if label == sp.PLAN_TARGET:
        lines.append("작업 장부가 바뀌었으니 `spec_pipeline.py ready` 를 다시 부르면 개발 준비 관문을 지납니다(사용자 승인은 필요 없습니다).")
    return lines


def unseen_items(project, label, record, path, sp):
    """② approve: 승인 말씀 뒤에 만들어지거나 고쳐진 파일이 그 밖의 고침뿐이면 (item, 알릴 글 줄 목록), 아니면 None(= 지금처럼 보지 못한 내용으로 거절 · 판정을 못 받아도 None)."""
    if label not in LABELS or _in_operation(project):
        return None
    heard = spoken_log.find_record(project, record)
    if not heard:
        return None
    rec = _jload(os.path.join(project, "승인.json"))
    prev = rec.get(label) if isinstance(rec, dict) else None
    shown = spoken_log.before_of(project, max(r["n"] for r in heard)) or ""
    try:
        old_path = sp.kept_copy_path(project, label, prev.get("승인한 판") or prev["판"]) if isinstance(prev, dict) and prev.get("판") else None
        if old_path and os.path.exists(old_path):
            item, count = _plan_item(sp, sp.read_csv_rows(old_path), sp.read_csv_rows(path), label) if label == sp.PLAN_TARGET else _text_item(sp, _read_lines(old_path), _read_lines(path))
        else:
            item, count = _whole_item(sp, path, label)
        _judge(project, item, count, label, shown)
    except (Refused, OSError) as _err:  # 승인 이어가기를 거절당했거나 파일을 못 읽으면 이어가지 않는다(None) · 호출한 쪽이 이 승인을 첫 승인으로 기록하지 않고 사용자께 다시 승인받는 쪽(안전한 쪽)으로 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("approval_carry:unseen_items", _err, project)
        return None
    return item, [f"제가 정한 것: 승인 말씀 뒤에 {os.path.basename(path)} 이 만들어지거나 고쳐졌지만, 만들지 않은 AI 가 그 내용을 앞 AI 답에 보인 것의 옮김이거나 기능 · 화면에 보이는 글 · 비용 · 결정 영역에 닿지 않는 그 밖의 고침으로 판정해 첫 승인으로 기록했습니다({small_amend.LOG_NAME} 에 「이어진 고침 반영」 으로 남겼습니다). 끝 보고에 고친 곳을 그대로 적으십시오: {item[:600]}"]
