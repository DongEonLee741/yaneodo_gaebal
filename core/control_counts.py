"""G10c TG10-07 REQ-H07-256 · 260 · 261 · TG10-08 REQ-H07-249 — 회차 보고에 숫자로 보이는 통제 기록 셋. 읽기만 하고 아무것도 쓰지 않는다.

1. 막힌 도구 부름 횟수: repeat_guard 가 시도기록.jsonl 에 적는 「거절」 줄의 수(저장 · 작업 범위 · 시험 · 위험 명령 따위 실행 직전 대조에서 어긋난 것).
2. 답의 형식 어긋남 횟수: answer_audit 가 답검사.jsonl 에 적는 「어긋남」 칸의 수(막지 않는 나중 검사 · 형식 요구는 기록만으로 끝이라 숫자로 보인다).
3. 작은 AI 가 판정하지 못한 것: 말씀대조기록.jsonl 의 「확인하지 못함」(허락과 관련된 종류는 항목을 짚어 사용자께 한 번 여쭙게 하고, 그 밖은 숫자만)
   + 판정기록.jsonl 의 답 · 말씀 판정 실패(낱말 판정으로 물러난 것 · 그 밖으로 셈).
부르는 곳 = core/progress.py cmd_round_report. 시험 = adapters/claude-code/test_final_g10c.py.
shortcut: 「막힌 도구 부름」 은 모든 막힘을 센다(작업 범위 · 시험 · 요구 연결 대조만 따로 가르지 않는다), 고칠 때 = 막힘 기록에 막은 장치 이름 칸이 생길 때.
"""
import json
import os

SHOW = 3  # 허락과 관련된 판정 못 함은 이 개수까지 항목을 짚어 보인다


def _rows(project, name):
    out = []
    try:
        with open(os.path.join(project, name), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄로 센다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("control_counts:_rows", _err, project)
                    continue
                if isinstance(row, dict):
                    out.append(row)
    except OSError as _err:  # 기록 파일이 없으면 센 것이 없는 빈 목록이다 · 요약이 0 개로 나온다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("control_counts:_rows", _err, project)
        pass
    return out


def rejected(project):
    """→ (막힌 도구 부름 수, 그 가운데 사용자 허락을 받으라고 한 막힘 수)."""
    rows = [r for r in _rows(project, "시도기록.jsonl") if r.get("결과") == "거절"]
    return len(rows), sum(1 for r in rows if r.get("허락 필요"))


def form_misses(project):
    """→ (검사한 답 수, 형식 어긋남 수 = 어긋난 항목의 합)."""
    rows = _rows(project, "답검사.jsonl")
    return sum(1 for r in rows if not r.get("되돌림")), sum(len(r.get("어긋남") or {}) for r in rows)  # 되돌린 첫 답의 줄(K1)은 사용자에게 가지 않은 답이라 답 수에서 빼고 어긋남은 센다


def judge_unknown(project):
    """→ (허락과 관련된 판정 못 함 줄 목록, 그 밖의 판정 못 함 수)."""
    import word_match
    perm, other = [], 0
    for r in _rows(project, "말씀대조기록.jsonl"):
        if r.get("결과") != "확인하지 못함":
            continue
        if r.get("종류") in word_match.PERMISSION_KINDS:
            perm.append(r)
        else:
            other += 1
    other += sum(1 for r in _rows(project, "판정기록.jsonl") if r.get("실패") and r.get("kind") in ("answer", "utterance", "spec"))  # K4: 사람용 명세 승인의 작은 AI 판정 실패도 그 밖으로 센다
    return perm, other


def report_lines(project):
    lines = []
    total, ask = rejected(project)
    lines.append(f"막힌 도구 부름 {total}번" + (f"(그 가운데 사용자 허락을 받으라고 한 것 {ask})" if ask else "") + " — 실행 직전 대조에서 어긋나 AI 가 되돌린 횟수입니다.")
    answers, misses = form_misses(project)
    lines.append(f"답의 형식 어긋남 {misses}건(검사한 답 {answers}개 · 막지 않는 나중 검사의 기록)")
    perm, other = judge_unknown(project)
    if not perm and not other:
        lines.append("작은 AI 가 판정하지 못한 것: 없음")
        return lines
    lines.append(f"작은 AI 가 판정하지 못한 것: 허락과 관련된 것 {len(perm)}건 · 그 밖 {other}건(그 밖은 기록만 남겼습니다)")
    for r in perm[-SHOW:]:
        lines.append(f"  - 〔말씀 {r.get('말씀')}〕 {r.get('항목') or ''}: 정하신 대로 맞는지 사용자께 이 항목을 짚어 한 번 여쭙니다.")
    return lines
