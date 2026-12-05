"""작업 단위를 끝낼 때마다 「모든 회차 적용」 규칙을 확인하는 길(K10 REQ-H07-111).

「모든 회차 적용」 요구(요구압축.json)는 작업으로 세지 않고 모든 작업 단위에 적용되는 규칙이다(core/compress_plan.py · core/spec_confirm.py 가 목록을 정한다).
이 파일은 그 규칙을 실제로 확인하게 만드는 쪽이다: 작업 장부에서 한 작업 단위의 마지막 작업을 끝으로 옮길 때, 규칙마다 검증 계획의 결과가 도구로 남은 통과(또는 사용자가 넘어가기로 한 것)여야 한다.
통과 뒤에 파일이 바뀌어 재확인 대상이 된 규칙은 통과가 아니라서, 단위를 끝낼 때마다 다시 확인하게 된다(규칙을 다시 돌려야 하는 까닭이 생길 때마다 이 길이 다시 막는다).
progress.py task <작업> 끝 이 부른다(종료 코드 1 · 막는 글이 할 일을 말한다). 시험 = adapters/claude-code/test_final_k10.py.
shortcut: 규칙이 실제로 돌았는지는 검증 계획 결과 칸(verify 로 남긴 통과)으로만 본다(그 확인이 규칙을 정말 시험하는지는 다른 AI 시험 몫) · 작업 단위 칸이 비어 있는 작업은 그 작업 하나를 한 단위로 본다, 고칠 때 = 규칙을 돌린 기록(시험 실행 기록)과 규칙을 잇는 길이 생길 때
"""
import compress_plan


def problem(project, row, rows, plan_rows, kind):
    """row 를 끝으로 옮기려 할 때 → (막는 글, 할 일) 또는 None. rows = 작업 장부 행들 · plan_rows = 검증 계획 행들 · kind = 결과 칸 → 통과 · 실패 · 넘어감 … 로 가르는 함수."""
    rules = compress_plan.all_round_ids(project)
    if not rules or not plan_rows:
        return None
    unit = (row.get("작업 단위") or "").strip()
    tid = (row.get("작업 ID") or "").strip()
    if unit and any((r.get("작업 단위") or "").strip() == unit and (r.get("작업 ID") or "").strip() != tid and (r.get("진행 상태") or "").strip() != "끝" for r in rows):
        return None  # 이 작업 단위에 아직 끝나지 않은 작업이 있다 — 단위를 끝내는 마지막 작업에서 본다
    by_id = {(r.get("요구 번호") or "").strip(): r for r in plan_rows}
    lacking = [i for i in sorted(rules) if i in by_id and kind(by_id[i].get("결과")) not in ("통과", "넘어감")]
    if not lacking:
        return None
    where = f"작업 단위 「{unit}」" if unit else f"작업 {tid}"
    return (f"{where} 을(를) 끝내려 하는데 모든 회차에 적용되는 규칙({' · '.join(lacking)})이 아직 통과로 확인되지 않아 작업 {tid} 을(를) 끝으로 옮기지 않습니다",
            f"각 규칙을 지금 상태에서 확인하고 verify <요구 번호> --method <확인 방법> --result 통과 --evidence <증거 파일> 로 결과를 남긴 뒤 다시 부르십시오"
            f"(확인에서 실패하면 그 규칙을 어긴 곳을 먼저 고칩니다. 이미 통과였던 규칙이 재확인 대상이 됐다면 바뀐 뒤에 다시 확인해야 합니다)")
