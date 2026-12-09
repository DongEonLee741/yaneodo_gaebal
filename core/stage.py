"""T2-S01 REQ-H07-163 · 164 · 166 · 187 · 188 — 지금 프로젝트가 어느 단계인지의 기록(단계.json)과 한 단계씩 옮기는 명령.

쓰는 법: python <프레임워크 폴더 이름>/core/stage.py status [--project <폴더>]
        python <프레임워크 폴더 이름>/core/stage.py next --record "<사용자 말씀 원문>" [--project <폴더>]
        python <프레임워크 폴더 이름>/core/stage.py skip --to <단계> --record "<사용자 말씀 원문>" --reason "<까닭>" [--project <폴더>]
        python <프레임워크 폴더 이름>/core/stage.py small --record "<사용자 말씀 원문>" --note "<한 줄>" [--project <폴더>]
        python <프레임워크 폴더 이름>/core/stage.py small-cancel --record "<사용자 말씀 원문>" [--project <폴더>]
        python <프레임워크 폴더 이름>/core/stage.py back --to <앞 단계> --record "<사용자 말씀 원문>" --reason "<까닭>" [--project <폴더>]
T2-S04 REQ-H07-176 ~ 181 · 190: small = 개발 단계에 들어온 프로젝트(개발 · 검증 · 배포와 운영)에서 작업 하나 단위의 작은 수정을 개발 단계로 바로 옮긴다(「작은 수정으로 봅니다」를 먼저 알림 · 진행 중인 작업이 있으면 먼저 멈춘 기록이 있어야 함 · 이동 줄에 말씀 원문 · 시험 기록 줄 수가 남고, 마칠 때 작은 수정 뒤의 새 시험 · 새 검증 결과를 요구함). small-cancel = 사용자가 뒤집으면 변경 요청 흐름(core/change_request.py 멈춤)으로. back = 변경분석.md 의 「고칠 단계」로 돌아간 기록을 남김(그 뒤 next 가 그 단계 조건을 다시 봄). 다섯 영역에 닿는 수정은 비용 · 개인정보 · 운영 · 되돌리기 어려움 낱말이 말씀에 보이면 small 이 거절하고(area_hits · REQ-H07-180), 사용자 경험과 풀어 쓴 말투는 core/instructions.md 의 지침이 맡는다.
단계 여덟(차례 고정) = 구상 · 사람용 명세 · 기계용 명세 · 설계 계획 · 작업 계획 · 개발 · 검증 · 배포와 운영.
지금 단계는 AI 의 글이 아니라 이 기록이다. 기록이 없거나 깨졌거나 모르는 이름이면 「구상」으로 본다(막는 쪽).
next 는 (1) 지난 이동 뒤에 새로 하신 말씀이 말씀기록.jsonl 에 있고 (2) 지금 단계의 결과가 파일로 있을 때만 한 단계 옮긴다. 옮길 단계를 고르는 길은 없다.
이동은 단계기록.jsonl 에 먼저 덧붙이고 그다음 단계.json 을 바꾼다. 거절은 기록하지 않는다. 두 파일은 AI 가 고치지 못한다(core/protect_guard.py).
T2-S03 REQ-H07-170 · 171 · 172 · 173 · 187: skip = 사용자가 건너뛰라고 직접 말한 경우만(말씀 전체 일치 · 새 말씀 · 까닭). 결과 조건은 보지 않고 승인 · 단계동의의 「명세」 칸(동의) · 개발준비 기록은 만들지 않는다(구상을 건너뛰면 단계동의.json 에 「건너뜀」 표시만 남겨 3회차 규칙을 켠다 · 회차 끝 리뷰 1 상-4). 이동 기록에 건너뜀 · 까닭이 남고 status 가 건너뛴 단계를 계속 보인다. 검증을 건너뛰면 검증계획.csv 의 미확인 줄이 「확인 못 한 채 넘어감」이 된다. 비밀값 · 위험 명령 · 지우기 · 외부 전송 · 배포의 허락 · 안전 확인은 이 명령과 상관없이 그대로 걸린다(core/protect_guard.py 등).
T2-S02: 단계 이름과 단계.json 읽기는 core/stage_guard.py 로 옮겼다(실행 전 훅이 단계 밖의 일을 막는 데 같이 씀).
시험 = core/test_stage.py. 설계 = 제작 기록 3 · 4 · 5절.
종료 코드: 0 성공 · 1 거절(빠진 것을 알림) · 2 잘못 부름.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from types import SimpleNamespace

import idea_check
import idea_scope
import progress
import repo_guard
import risk_check
import spec_pipeline
import spoken_log
from stage_guard import AUTO_STAGES, STAGES, STATE_FILE, current, skipped_names, skipped_past  # 단계 이름 · 단계.json 읽기는 실행 전 훅도 쓰므로 stage_guard 에 둔다(T2-S02)

LOG_FILE = "단계기록.jsonl"
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")  # 검증계획.csv 결과 칸에 progress.py 가 적는 시각
SUMMARY_FILE = "구상요약.md"
HUMAN_SPEC = "사람용명세.md"
MACHINE_SPEC = "기계용명세.json"
DESIGN_PLAN = "설계계획.md"
FRAMEWORK_NAME = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CALL = f"python {FRAMEWORK_NAME}/core/stage.py"  # 프로젝트 폴더에서 그대로 부를 수 있는 경로
DEPLOY_ITEM = "검증을 마친 프로그램을 실제 서비스에 올리기"  # G7a: 검증 → 배포와 운영 말씀 대조의 항목
DEFAULT_PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def last_moved_word(project):
    """지난 이동 때의 말씀 번호 중 가장 큰 것(이동이 없으면 0 · 깨진 줄은 건너뜀)."""
    last = 0
    try:
        with open(os.path.join(project, LOG_FILE), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    n = json.loads(line).get("말씀")
                except (ValueError, AttributeError) as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("stage:last_moved_word", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 말씀 번호는 세지 않는다
                if isinstance(n, int) and not isinstance(n, bool):
                    last = max(last, n)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage:last_moved_word", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄의 가장 큰 말씀 번호를 돌려준다
    return last


def _read(project, name):
    with open(os.path.join(project, name), encoding="utf-8-sig") as f:
        return f.read()


def _approved(project, label, name, version_of):
    """승인.json 의 label 판이 지금 파일(name)의 판과 같은가 → 어긋난 까닭 글(맞으면 빈 글)."""
    path = os.path.join(project, name)
    if not os.path.exists(path):
        return f"{name} 이 없습니다"
    rec = spec_pipeline.load_approvals(SimpleNamespace(project=project))
    entry = rec.get(label) if isinstance(rec, dict) else None
    if not isinstance(entry, dict):
        return f"「{label}」을 승인받지 않았습니다(spec_pipeline.py approve {label} 을 말씀 없이 불러 내용 점검으로 확정합니다 · 사용자께 승인을 여쭙지 않습니다)"
    if entry.get("판") != version_of(path):
        return (f"「{label}」을 승인받은 뒤 {name} 이 바뀌었습니다(다시 승인받아야 합니다 · spec_pipeline.py approve {label} 을 말씀 없이 다시 불러 내용 점검으로 확정합니다)"
                + (" · 고친 곳이 기능 · 화면에 보이는 글 · 비용 · 결정 영역을 바꾸지 않는 것이면 사용자께 묻지 말고 spec_pipeline.py carry 설계계획 으로 승인을 이어 둡니다" if label == "설계계획" else ""))
    if label == "기계용명세":
        human = os.path.join(project, HUMAN_SPEC)
        if not os.path.exists(human) or entry.get("사람용명세판") != spec_pipeline.sha12(human):
            return f"「{label}」을 승인받은 뒤 {HUMAN_SPEC} 이 바뀌었습니다(다시 승인받아야 합니다)"
    return ""


def _trial_lines(project):
    """사용자써봄.jsonl 의 줄 가운데 말씀기록의 실제 말씀에서 나온 것만(말씀기록이 없으면 모두 · 리뷰 1 상-2: 지어 쓴 줄은 검증 단계 관문을 열지 못한다)."""
    out = []
    try:
        with open(os.path.join(project, progress.USER_TRIAL), encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    said = str(json.loads(line).get("기록") or "")
                except (ValueError, AttributeError) as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("stage:_trial_lines", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄은 들은 말씀으로 세지 않는다(더 막는 쪽)
                if spoken_log.is_heard(project, said):
                    out.append(line)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage:_trial_lines", _err, project)
        pass  # 읽다가 멈추면 그때까지 모은 줄만 돌려준다(들은 말씀이 적게 보이는 더 막는 쪽)
    return out


def result_problems(project, stage):
    """stage 를 마치고 다음 단계로 가려면 빠진 결과 → 쉬운 말 글 목록(없으면 빈 목록 · 파일을 쓰지 않는다). 작은 수정 뒤의 새 시험 · 검증 요구(T2-S04)를 더한다."""
    import req_trace  # 4회차 F4a T4-B073 REQ-H07-120: 추적표가 있으면 다음 단계로 가기 전마다 그 표를 검토한 기록이 있어야 한다
    import spec_review  # G12a REQ-H04-05: 승인 때 제약이던 줄이 지워졌는지 단계를 넘기는 때에도 파일로 대조한다(check 를 부르지 않아도)
    import result_compare  # G12b: 늘림 · 버그 · 변경 · 기술 · 위험 기록을 단계를 옮길 때 파일로 대조한다(해당 도구를 부르지 않아도)
    import stage_confirm  # H3: 단계를 넘어가는 확정 지점의 확인 항목(항목 표 = stage_confirm.CHECKS)
    import end_gate  # K3 REQ-H08-90: 장부의 끝 표시가 도구의 기록과 맞는지(명령 창으로 고친 끝은 단계를 넘기기 전에 거절)
    return (_result_problems(project, stage) + small_problems(project, stage) + req_trace.stage_problems(project) + spec_review.live_constraint_problems(project)
            + result_compare.stage_problems(project) + stage_confirm.problems(project, stage) + end_gate.stage_problems(project))


def _log_rows(project):
    """단계기록.jsonl 의 줄 목록(깨진 줄은 건너뜀)."""
    rows = []
    try:
        with open(os.path.join(project, LOG_FILE), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("stage:_log_rows", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 기록은 없는 것으로 본다
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage:_log_rows", _err, project)
        pass  # 읽다가 멈추면 그때까지 읽은 줄만 돌려준다
    return rows


def small_problems(project, stage):
    """가장 최근 작은 수정(이동 줄의 「작은수정」) 뒤에 stage 를 아직 떠나지 않았으면, 작은 수정 뒤의 새 시험(개발) · 새 검증 결과(검증)가 없는 것을 알린다(REQ-H07-179)."""
    rows = _log_rows(project)
    idx = max((i for i, r in enumerate(rows) if "작은수정" in r), default=None)
    if idx is None or any(r.get("전") == stage and not r.get("작은수정취소") for r in rows[idx + 1:]):  # 작은 수정을 뒤집은 줄은 개발을 떠난 것이 아니다(전 = 개발 · 후 = 개발) — 그 줄 때문에 새 시험 요구가 풀리지 않게(리뷰 1 하-2)
        return []
    small = rows[idx]
    if stage == "개발":
        before = small.get("시험기록 줄수")
        if isinstance(before, int) and len(repo_guard.read_jsonl(project, repo_guard.TEST_RUN)) <= before:
            return ["작은 수정 뒤에 새로 돌린 시험 기록이 없습니다(옛 통과는 셈하지 않습니다 · progress.py test-run 으로 다시 시험을 통과시켜야 합니다)"]
    if stage == "검증":
        path = os.path.join(project, progress.PLAN)
        rows_ = spec_pipeline.read_csv_rows(path) if os.path.exists(path) else []
        stamps = [m.group(0) for r in rows_ for m in [STAMP.search(r.get("결과") or "")] if m]
        if not any(t >= str(small.get("at")) for t in stamps):
            return [f"작은 수정 뒤에 새로 확인한 검증 결과가 없습니다(옛 결과는 셈하지 않습니다 · {progress.PLAN} 에 작은 수정({small.get('작은수정')}) 뒤의 시각이 적힌 결과가 한 줄 이상 있어야 합니다)"]
    return []


def development_end_problems(project):
    """F5d 상-6 · F5g 중-4: 개발을 떠나(개발 → 검증) 가려면 ① 마지막 회차까지 회차마다 코드 리뷰가 닫혔고 ② 개발 몫의 점검을 지나야 한다. 구현 차례를 적은 프로젝트(3회차 흐름)만 건다.
    ②는 progress.all_done_problems(only="dev") — 끝난 작업 · 목표 연결 · AI 사용성 테스트 · 기계 시험. 요구마다 검증 결과 · 사람이 써 본 기록 · 재확인 대상은 검증 단계의 일이라 여기서 요구하지 않는다(verification_end_problems 가 검증을 떠날 때 본다).
    두 곳이 점검을 따로 짜지 않고 all_done_problems 한 함수를 몫만 달리 불러 쓴다. 막는 글이 시키는 길(리뷰 받기 · 나온 항목 채우기)로 풀린다."""
    import code_review
    if not code_review.enforced(project):
        return []
    out = []
    try:
        tasks = code_review.ledger(project)
        if not tasks:  # 작업 계획을 건너뛰어 작업 장부가 없으면 점검할 작업이 없다 — 막다른 길을 만들지 않는다(리뷰 1 상-5 와 같은 뜻)
            return []
        rounds = sorted({code_review.rnd(r.get("회차")) for r in tasks if code_review.rnd(r.get("회차")).isdigit()}, key=int)
        for r in rounds:
            ok, reason, how = code_review.closed(project, "회차", r)
            if not ok:
                out.append(f"{reason} — {how}")
        import prototype  # F19 REQ-H07-122: 반려로 멈춘 도구 코드를 시제품 기록(항목마다 확인 · 사용자 허락) 없이 두고 개발을 떠나지 못한다
        for scope, target in prototype.stopped_tools(project):
            what = f"{target}회차" if scope == "회차" else f"작업 {target}"
            out.append(f"{what} 은 도구 코드인데 리뷰가 반려로 멈췄고 시제품 기록이 없습니다 — 코드를 고쳐 다시 리뷰받아 통과하거나, 결과물이 항목마다 맞는지 확인해 확인 기록을 만들고 사용자께 시제품으로 두고 넘어가도 되는지 여쭌 뒤 "
                       f"`python framework/core/prototype.py mark <도구 이름> --output <결과물> --id-col <항목 칸> --checks <확인 기록> --approval \"<사용자 말씀>\" --remaining \"<남은 지적>\" --formal-task <정식 작업> --review {scope}:{target}` 로 남깁니다")
        problems = progress.all_done_problems(SimpleNamespace(project=project), only="dev")[0]
    except Exception as e:  # 표를 읽지 못하면 점검할 수 없다 — 읽지 못했다는 사실을 그대로 알린다(통과로 두지 않는다)
        return out + [f"개발 끝 점검을 하지 못했습니다({type(e).__name__}: {e}) — 작업 장부 · 검증 계획 표를 읽을 수 있게 한 뒤 다시 부르십시오"]
    out += [f"개발 끝 점검(progress.py all-done 의 개발 몫)이 아직 통과하지 않습니다 — {p}" for p in problems if not p.startswith("끝나지 않은 작업")]  # 끝나지 않은 작업은 위에서 이미 알렸다
    return out


def verification_end_problems(project):
    """F5g 중-4: 검증을 떠나(검증 → 배포와 운영) 가려면 all-done 점검 전체(검증 결과 · 사람이 써 본 기록 · 재확인 대상 · 논의로 돌아간 요구 · 개발 몫까지 — 검증 중 코드를 고칠 수 있으므로)를 지난다.
    요구별 결과가 통과가 아닌 줄은 _result_problems 가 이미 알리므로 겹치는 줄은 뺀다. 구현 차례를 적은 프로젝트(3회차 흐름)만 건다."""
    import code_review
    if not code_review.enforced(project):
        return []
    try:
        if not code_review.ledger(project):
            return []
        problems = progress.all_done_problems(SimpleNamespace(project=project))[0]
    except Exception as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return [f"검증 끝 점검을 하지 못했습니다({type(e).__name__}: {e}) — 작업 장부 · 검증 계획 표를 읽을 수 있게 한 뒤 다시 부르십시오"]
    return [f"끝 점검(progress.py all-done 과 같은 점검)이 아직 통과하지 않습니다 — {p}" for p in problems if not p.startswith("통과하지 않은 요구")]


def _result_problems(project, stage):
    a = SimpleNamespace(project=project)
    try:
        if stage == "구상":
            import idea_confirm  # K4(REQ-H03-07): 가져온 문서의 확정 줄을 AI 가 취향대로 바꾼 채 구상을 떠나지 못한다
            imported = [f"구상기록.md: {p}" for p in idea_confirm.imported_problems(project)]
            if not os.path.exists(os.path.join(project, SUMMARY_FILE)):
                return imported + [f"{SUMMARY_FILE} 이 없습니다 — 구상 요약을 만들어 사용자께 확인받아야 합니다"]
            found = imported + [f"{SUMMARY_FILE}: {p}" for p in idea_check.check_summary(_read(project, SUMMARY_FILE))[1]]
            return found + [p if p.startswith(risk_check.FILE) else f"{risk_check.FILE}: {p}" for p in risk_check.file_problems(project)]  # 4회차 F2a T4-B033 · B111: 프로그램 규모와 상관없이 위험 목록 · 보안 수준을 짚은 기록이 있어야 구상을 떠난다
        if stage == "사람용 명세":
            if not os.path.exists(os.path.join(project, HUMAN_SPEC)):
                return [f"{HUMAN_SPEC} 이 없습니다 — 사람용 명세를 만들어야 합니다"]
            text = _read(project, HUMAN_SPEC)
            found = [f"{HUMAN_SPEC}: {p}" for p in idea_check.check_spec(text, project)[1]]
            if idea_scope.applies(project, text):  # 회차 끝 리뷰 1 상-2: 표의 전체 승인 줄은 사람용 명세 승인이라 고칠 수 있는 이 단계에서 갖추게 한다(기계용 명세 단계에서는 사람용명세.md 를 고칠 수 없다)
                found += [f"{HUMAN_SPEC}: {p}" for p in idea_scope.approval_problems(text, project)]
            # 4회차 F2a T4-B033 REQ-H04-13: 공통으로 꼭 확인할 안전 · 보안 항목은 사람용 명세에서 예외(「중요한 오류·예외」 칸)를 고르는 것과 별도로 본다 — 예외 칸을 채웠다고 이 점검이 대신되지 않는다
            found += [f"안전·보안 항목 점검(사람용 명세의 예외 칸과 따로 봅니다): {p}" for p in risk_check.file_problems(project)]
            return found
        if stage == "기계용 명세":
            why = _approved(project, "기계용명세", MACHINE_SPEC, spec_pipeline.sha12)
            return [why] if why else []
        if stage == "설계 계획":
            why = _approved(project, "설계계획", DESIGN_PLAN, spec_pipeline.sha12)
            return [why] if why else []
        if stage == "작업 계획":
            out = spec_pipeline.approval_problems(a)
            if not out:
                try:
                    progress.check_ready(a)
                except spec_pipeline.Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
                    out = [f"{e.args[0]} — {e.how}"]
            return out
        if stage == "개발":
            ledger = os.path.join(project, spec_pipeline.LEDGER_FILE)
            rows = spec_pipeline.read_csv_rows(ledger) if os.path.exists(ledger) else []
            out = []
            if not rows and skipped_past(project, "개발", "작업 계획"):  # 리뷰 1 상-5: 작업 계획을 건너뛰어 장부가 없으면 이 조건은 「건너뜀으로 확인 못 함」으로 넘긴다(막다른 길 없음 · 시험 통과 조건은 그대로)
                pass
            elif not rows:
                out.append(f"{spec_pipeline.LEDGER_FILE} 에 작업이 없습니다")
            else:
                left = [r.get("작업 ID") or "(번호 없음)" for r in rows if (r.get("진행 상태") or "").strip() != "끝"]
                if left:
                    out.append("끝나지 않은 작업이 있습니다: " + " · ".join(left))
            runs = repo_guard.read_jsonl(project, repo_guard.TEST_RUN)
            if not runs or runs[-1].get("통과") is not True:
                out.append(f"{repo_guard.TEST_RUN} 의 마지막 줄이 통과가 아닙니다(progress.py test-run 으로 시험을 통과시켜야 합니다)")
            return out + development_end_problems(project)
        if stage == "검증":
            plan = os.path.join(project, progress.PLAN)
            rows = spec_pipeline.read_csv_rows(plan) if os.path.exists(plan) else []
            out = []
            if not rows:
                out.append(f"{progress.PLAN} 에 확인할 줄이 없습니다")
            else:
                bad = [r.get("요구 번호") or "(번호 없음)" for r in rows if progress.result_kind(r.get("결과")) not in ("통과", "넘어감")]
                if bad:
                    out.append("결과가 통과 · 완료 · 확인 못 한 채 넘어감 이 아닌 줄이 있습니다(빈칸 · 실패 포함): " + " · ".join(bad))
            if not _trial_lines(project):
                out.append(f"{progress.USER_TRIAL} 에 사용자가 써 본 기록이 없습니다(progress.py user-trial)")
            return out + verification_end_problems(project)
    except (OSError, ValueError, spec_pipeline.Stop) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return [f"결과 파일을 읽지 못했습니다: {e}"]
    return []


def judge_is_off():
    """이 설치에 말씀의 뜻을 가르는 판정이 켜져 있지 않은가(G7e1 새-중-1: 켜져 있는데 이번만 실패한 경우와 가른다 · 알 수 없으면 켜진 것으로 본다 = 받지 않는 쪽)."""
    try:
        import ai_judge
        return not ai_judge.enabled()
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return False  # 함수 설명대로 알 수 없으면 판정이 켜진 것으로 본다(False)


NO_JUDGE_NOTICE = ("알림: 이 설치에는 말씀의 뜻을 가르는 판정이 켜져 있지 않아, 이 말씀이 실제 서비스에 올려도 좋다는 허락인지 기계가 가리지 못했습니다. 그래서 사용자께서 직접 올려도 좋다고 하신 것을 AI 가 확인한 말씀으로만 받습니다. "
                   "단계기록.jsonl 에 「판정 없이 받음」 으로 남기며 기술 검증이나 AI 판정으로 세지 않습니다. 아직 사용자께 직접 여쭙지 않았다면 지금 쉬운 말로 여쭙고 받은 말씀으로 다시 부릅니다.")


def word_problems(project, record, advance=False, deploy_gate=False, info=None, retry=None):
    """다음 단계로 가자는 말씀 조건 → (빠진 것 글 목록, 찾은 말씀 가운데 가장 큰 번호). 말씀은 지난 이동 때보다 새 번호여야 한다.
    advance=True(stage.py next)면 그 말씀이 정말 다음 단계로 넘어가도 좋다는 뜻인지 작은 AI 가 앞 AI 질문과 함께 대조한다(G6a 중-1: 기능 이름에 「승인」 이 든 말씀으로 단계가 넘어가지 않게 ·
    판정을 못 하면 알리기만 하고 지금의 번호 검사 그대로).
    deploy_gate=True 는 검증에서 배포와 운영으로 가는 skip 이 next 와 같은 올리기 허락 판정을 받게 한다(G7e1 새-상-2). info 가 dict 면 판정 없이 받았을 때 info["판정 없이 받음"] = True 를 적는다. retry = 막는 글이 다시 부르라고 안내할 명령 꼴."""
    if not record.strip():
        return [f"--record 가 비어 있습니다. {spec_pipeline.ASK_RULE}"], 0
    heard = spoken_log.find_whole(project, record)  # 조각이 아니라 말씀 전체가 같아야 한다(비밀값은 가린 글끼리 견줌 · 고치기 2회째 중-7)
    if not heard:
        return [f"말씀기록.jsonl 에 그 말씀이 없습니다(말씀 전체를 그대로 적어야 합니다. 일부만 적으면 안 됩니다). {spec_pipeline.ASK_RULE}"], 0
    n = max(r["n"] for r in heard)
    if n <= last_moved_word(project):
        return ["지난번 단계를 옮긴 뒤에 새로 하신 말씀이 아닙니다. 사용자께 다음 단계로 가도 되는지 다시 여쭙고, 받은 말씀을 그대로 적습니다"], n
    judged_now = advance or deploy_gate
    deploy = deploy_gate or (advance and current(project) == "검증")  # skip 은 도착이 배포와 운영이면 출발 단계를 가리지 않는다(메인 바로잡음: 개발에서 곧장 건너뛰는 길)
    if deploy:  # G7d 새-상-2: 올리기 허락은 검증을 마친 것을 보고 하신 가장 나중 말씀으로만 받는다(그 사이에 다른 말씀이 끼었으면 다시 여쭙는다)
        row, why = spoken_log.fresh_last(project, record, after_n=last_moved_word(project), last=True)
        if row is None:
            return [why], n
    if judged_now:
        again = retry or f"{CALL} next --record \"<말씀>\""
        not_sure = ["올려도 좋다는 말씀인지 가르는 판정을 받지 못해 옮기지 않았습니다(이번 한 번 판정이 돌지 않았습니다 · 판정을 받지 못하면 올리기 허락으로 받지 않습니다). 사용자께 검증을 마친 프로그램을 실제 서비스에 올려도 되는지 다시 쉬운 말로 여쭙고, "
                    f"받은 말씀을 그대로 {again} 에 적어 다시 부릅니다(판정이 돌면 받아집니다)"]
        try:
            import word_match
            # G7a(REQ-H07-211): 검증에서 배포와 운영으로는 올리기 허락 말씀이 있어야 하고, 그 말씀이 넘어가기 동의를 겸한다 — 다음 단계로 가자는 말만으로는 옮기지 않는다
            # G7d 새-중-1: 올리기 허락(deploy)은 판정을 받지 못하거나 대조가 예외를 내면 옮기지 않는다(안전한 쪽) — 판정이 켜진 설치에서 이번만 실패한 경우다. G7e1: 판정이 켜지지 않은 설치(judge_is_off)는 막다른 길이라 사용자 직접 확인 말씀을 「판정 없이 받음」 으로 받는다
            # 다른 단계(advance)는 shortcut: 판정이 꺼지면(unknown) 새 말씀이 있기만 하면 넘어간다, 고칠 때 = 판정 없는 프로젝트에서 그 단계의 넘어가기 동의를 가릴 때
            claim = (word_match.Claim("deploy", n, DEPLOY_ITEM) if deploy else word_match.Claim("advance", n, f"{current(project)} 단계를 마치고 다음 단계로 넘어가기"))
            bad, unsure = word_match.check(project, [claim])
        except Exception as _err:  # 대조가 망가져도 (올리기가 아닌) 단계 옮기기는 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
            error_log.note(__name__, _err)
            if deploy and not judge_is_off():
                return not_sure, n
            bad, unsure = [], ([True] if deploy else [])
        if bad:
            return [f"{bad[0].message} — {word_match.HOW[bad[0].claim.kind]}"], n
        if unsure:
            if deploy:
                if not judge_is_off():
                    return not_sure, n
                if isinstance(info, dict):
                    info["판정 없이 받음"] = True
                print(NO_JUDGE_NOTICE)
                return [], n
            print(word_match.unchecked_text(unsure))
    return [], n


def cmd_status(project):
    stage = current(project)
    print(f"지금 단계: {stage}")
    skipped = skipped_stages(project)
    if skipped:
        print(f"건너뛴 단계: {' · '.join(skipped)} (사용자 말씀으로 건너뛰었고, 확인받은 것으로 치지 않습니다)")
    i = STAGES.index(stage)
    if i == len(STAGES) - 1:
        print("다음 단계: 없습니다(마지막 단계입니다).")
        return 0
    print(f"다음 단계: {STAGES[i + 1]}")
    missing = result_problems(project, stage)
    base = list(missing)  # H3: 말씀 줄을 더하기 전의 빠진 결과(구상을 마칠 수 있는지 알리는 데 씀)
    if stage in AUTO_STAGES:  # G7a(REQ-H07-210): 개발에서 검증으로는 말씀이 필요 없다 — 결과가 갖춰지면 AI 가 옮기고 알린다 · 열쇠 바꾸기: 사람용 명세 승인 뒤의 단계로 넓힘
        pass
    elif stage == "검증":  # G7a(REQ-H07-211): 올리기 허락 말씀이 넘어가기를 겸한다
        missing.append("사용자께서 실제 서비스에 올려도 좋다고 하신 새 말씀이 필요합니다(그 말씀이 다음 단계로 가는 동의를 겸합니다 · 받은 말씀을 그대로 "
                       f"{CALL} next --record \"<말씀>\" 에 적습니다)")
    else:
        missing.append("사용자께서 다음 단계로 가자고 하신 새 말씀이 필요합니다(받은 말씀을 그대로 "
                       f"{CALL} next --record \"<말씀>\" 에 적습니다)")
    print("다음 단계로 가려면 빠진 것:")
    for line in missing:
        print(f"- {line}")
    for line in order_notice(project, stage):
        print(line)
    try:  # H3: 넘어가도 되는지 여쭙는 자리에 붙일 「확정 전에 확인하실 것」(보인 것으로 기록) · 구상을 마칠 수 있다는 안내
        import stage_confirm
        shown = stage_confirm.show(project, stage)
        if shown:
            print("[넘어가도 되는지 여쭐 때 붙일 글]")
            print(shown)
        for line in stage_confirm.ready_notice(project, stage, base):
            print(line)
    except Exception as _err:  # 이 안내가 깨져도 status 는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    return 0


def order_notice(project, stage):
    """고치기 2회째 상-3: 검증 단계에서 다음으로 갈 때 회차 끝 차례(안내 확인 · 안내 실행 · 판정 · 사용자 체험)의 기록 유무를 알림으로 보인다. 막지 않는다(막는 정도 0 · REQ-H08-114 · 130)."""
    if stage != "검증":
        return []
    try:
        import trust
        found = trust.round_end_missing(project, False)
    except Exception as e:  # K12b2: 못 확인하면 「빠진 것 없음」 으로 보이지 않게 확인 못 함을 알린다(이 알림은 단계 넘김을 막지 않는다)
        return [f"알림(막지 않음): 회차 끝 차례의 기록을 확인하지 못했습니다(확인 못 함: {type(e).__name__}). 기록이 없다는 뜻이 아닙니다 — 프로그램 오류이니 사용자께 알립니다."]
    if not found or not found[1]:
        return []
    return [f"알림(막지 않음): 회차 끝 차례에서 기록이 없는 단계가 있습니다 — {' · '.join(found[1])}. 막지는 않지만 이대로 넘어가면 사용자께 이 단계들을 건너뛰었다고 그대로 말합니다."]


def cmd_next(project, record):
    stage = current(project)
    i = STAGES.index(stage)
    if i == len(STAGES) - 1:
        print("옮기지 않았습니다: 지금이 마지막 단계(배포와 운영)라 다음 단계가 없습니다.")
        return 1
    auto = stage in AUTO_STAGES and not record.strip()  # 열쇠 바꾸기(2026-11-25): 사람용 명세 승인 뒤의 단계는 모두 · G7a(REQ-H07-210): 개발 → 검증은 말씀 없이 옮긴다(말씀을 적어 부르면 지금처럼 그 말씀을 대조한다)
    info = {}  # G7e1: 판정이 켜지지 않은 설치에서 올리기 허락을 판정 없이 받으면 그 표시가 담긴다
    words, n = ([], 0) if auto else word_problems(project, record, advance=True, info=info)
    missing = words + result_problems(project, stage)
    if not missing:  # G3: 단계를 옮기는 때에 그 단계 문서의 〔말씀 N〕 줄이 정말 그 항목을 정한 말씀을 가리키는지 대조한다(쓰기 때 이미 가른 줄은 다시 부르지 않음 · 판정을 못 하면 번호 검사 그대로)
        try:
            import word_match
            wrong, unsure = word_match.stage_check(project, stage)
        except Exception as _err:  # 대조가 망가져도 단계 옮기기는 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            wrong, unsure = [], []
        missing += wrong
        for line in unsure:
            print(line)
    for line in order_notice(project, stage):
        print(line)
    if not missing and not auto:  # H3: 그 단계에 AI 가 정한 것이 있으면 사용자께 보인 뒤의 새 말씀이어야 한다(구상 요약이 보인 뒤 바뀌었어도 같음)
        import stage_confirm
        missing += stage_confirm.shown_problems(project, stage, n)
    if auto and not missing:  # 사용자 말씀 없이 옮기는 길은 보인 뒤 말씀을 받을 수 없으니 모은 글만 알린다
        import stage_confirm
        for line in stage_confirm.preview(project, stage).splitlines():
            print(line)
    if not missing and not auto:  # G12a REQ-H01-28 · 34: 단계를 넘기는 때에 그 말씀 바로 앞의 답이 「전체 점검」(만들기 단계를 마칠 때는 「한계」 줄까지)을 보였는지 앞답기록으로 대조한다
        try:
            import full_check
            found_problems = full_check.transition_problems(project, stage, n)
            for line in found_problems:  # 알리기만 한다(막지 않음): 막으면 사용자가 한 번 더 답해야 해 말씀 한 번으로 넘어가는 흐름(G2Scene)이 깨진다
                print("알림: " + line)
            if found_problems:  # G13a REQ-H01-28: 알림만으로 끝내지 않고 「빚」을 남겨, 다음에 사용자께 가는 답이 「전체 점검」 칸을 보여야 답이 끝나게 한다(넘기는 일은 막지 않음)
                full_check.note_debt(project, stage, found_problems)
        except Exception as _err:  # 대조가 망가져도 단계 옮기기는 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            pass
    if not missing:
        if stage == STAGES[0]:  # 기존 관문: 요약 확인 말씀과 다른 말씀인지 보고 단계동의.json 을 남긴다(통과해야 옮김)
            code, message = idea_check.advance(record, project)
            if code != 0:
                missing = [message]
    if missing:
        print(f"옮기지 않았습니다(지금 단계: {stage}). 빠진 것:")
        for line in missing:
            print(f"- {line}")
        return 1
    after = STAGES[i + 1]
    if auto:
        _move(project, stage, after, spoken_log.latest_n(project), record, datetime.now().isoformat(timespec="seconds"), 자동="앞 단계의 결과가 갖춰져 사용자 말씀 없이 AI 가 옮김")
        print(f"단계를 옮겼습니다: {stage} → {after} (사용자 말씀 없이 · {stage} 단계의 결과가 갖춰졌습니다 · 단계기록.jsonl 에 「자동」 으로 남겼습니다).")
        print(f"AI 가 할 일: 사용자께 알립니다 — 「{stage} 단계의 결과가 갖춰져 {after} 단계로 옮겼습니다」 와 지금부터 할 일을 쉬운 말로 알립니다(허락을 묻지 않습니다). 검증에서 배포와 운영으로는 사용자의 올리기 허락 말씀이 있어야 옮겨지며 두 단계를 한 번에 옮기지 않습니다.")
        return 0
    _move(project, stage, after, n, record, datetime.now().isoformat(timespec="seconds"), **info)
    print(f"단계를 옮겼습니다: {stage} → {after} (말씀 {n})." + (" 올리기 허락을 판정 없이 받았다고 단계기록.jsonl 에 남겼습니다." if info else ""))
    return 0


def _append_log(project, row):
    with open(os.path.join(project, LOG_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _move(project, stage, after, n, record, at, **extra):
    """이동 한 줄을 단계기록.jsonl 에 먼저 덧붙이고, 그다음 단계.json 을 임시 파일과 os.replace 로 바꾼다(next · skip 공통)."""
    _append_log(project, {"전": stage, "후": after, "말씀": n, "기록": spoken_log.redact(record), **extra, "at": at})  # 기록이 먼저
    tmp = os.path.join(project, STATE_FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"단계": after}, f, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, os.path.join(project, STATE_FILE))


def skipped_stages(project):
    """단계기록.jsonl 의 건너뜀 칸에서 건너뛴 단계 이름을 차례대로(중복 없이) 모은다(깨진 줄은 건너뜀 · 본체 = stage_guard.skipped_names)."""
    return skipped_names(project)


def _mark_unconfirmed(project, record, at):
    """검증을 건너뛰면 검증계획.csv 에서 통과 · 넘어감이 아닌 줄의 결과를 「확인 못 한 채 넘어감」으로 바꾼다(통과 · 완료 줄은 그대로). 옛 결과(실패 · 증거 경로)는 지우지 않고 뒤에 붙여 남긴다(리뷰 1 하-1)."""
    path = os.path.join(project, progress.PLAN)
    if not os.path.exists(path):
        return
    head, fields, rows = progress.read_table(path)
    changed = False
    for r in rows:
        if progress.result_kind(r.get("결과")) not in ("통과", "넘어감"):
            old = (r.get("결과") or "").strip()
            r["결과"] = f"{progress.SKIPPED} · {record} · {at}" + (f" · 옛 결과: {old}" if old else "")
            changed = True
    if changed:
        progress.write_table(path, head, fields, rows)


def _leave_skip_mark(project, record, n, skipped, at):
    """구상을 벗어나는 건너뛰기가 단계동의.json 에 「건너뜀」 칸(말씀 · 건너뛴 단계 · 시각)을 남긴다. 이 파일은 work_plan.flow_on 이 3회차 규칙을 켜는 표시다."""
    path = os.path.join(project, idea_check.STEP_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 빈 기록으로 보고 처음 상태로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("stage:_leave_skip_mark", _err, project)
        data = {}
    data["건너뜀"] = {"기록": spoken_log.redact(record), "말씀": n, "단계": skipped, "at": at}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


SKIP_WORDS = ("건너뛰", "건너뛸", "건너뛴", "건너뜁", "건너뜀", "생략", "넘어가", "넘어갑", "빼고", "스킵")  # 전체 과정 S-2(REQ-H07-170): 건너뛰라는 뜻의 낱말 · 띄어쓰기를 지우고 견준다


def says_skip(record):
    """말씀에 단계를 건너뛰라는 뜻의 낱말이 있는가(「바로 만들어 주세요」 · 「질문하지 말고」 만으로는 건너뛰라는 뜻이 아니다)."""
    flat = "".join(str(record).split())
    return any(w in flat for w in SKIP_WORDS)


def cmd_skip(project, to, record, reason):
    """사용자가 건너뛰라고 직접 말한 경우: 결과 조건은 보지 않고 말씀과 까닭만 본다. 승인 · 동의 · 개발 준비 기록은 만들지 않는다."""
    stage = current(project)
    i = STAGES.index(stage)
    info = {}
    # G7e1 새-상-2: 배포와 운영으로 가는 skip 은 (어느 단계에서 출발하든) next 와 같은 올리기 허락 판정을 받은 가장 나중 말씀만 받는다(「다음으로 넘어가죠」 의 건너뛰기 낱말로는 열리지 않는다) · 도착이 다른 단계인 skip 은 그대로
    missing, n = word_problems(project, record, deploy_gate=(to == "배포와 운영"), info=info,
                               retry=f"{CALL} skip --to 배포와 운영 --record \"<말씀>\" --reason \"<까닭>\"")
    if not reason.strip():
        missing.append("--reason 이 비어 있습니다. 건너뛰는 까닭을 적습니다")
    if to not in STAGES:
        missing.append(f"--to 의 단계 이름이 맞지 않습니다(쓸 수 있는 이름 = {' · '.join(STAGES)})")
    elif STAGES.index(to) <= i:
        missing.append(f"--to 는 지금 단계({stage})보다 뒤의 단계여야 합니다")
    if record.strip() and not says_skip(record):
        names = STAGES[i:STAGES.index(to)] if to in STAGES and STAGES.index(to) > i else STAGES[i:]
        missing.append("말씀에 단계를 건너뛰라는 뜻의 낱말이 없습니다(건너뛰 · 생략 · 넘어가 · 빼고 같은 낱말). 「바로 만들어 주세요」 · 「질문하지 말고」 만으로는 단계를 건너뛰지 않습니다. "
                       f"AI 가 할 일: 사용자께 쉬운 말로 묻습니다 — 「{' · '.join(names)}을(를) 건너뛰면 그 단계에서 받는 확인과 승인을 받지 못한 채 만들게 됩니다. 건너뛸까요?」. "
                       "사용자가 「건너뛰어 주세요」처럼 건너뛰라는 뜻으로 답하시면 그 말씀을 그대로 --record 에 적어 다시 부릅니다. 그 전에는 건너뛰지 않고 지금 단계를 계속합니다")
    if missing:
        print(f"건너뛰지 않았습니다(지금 단계: {stage}). 빠진 것:")
        for line in missing:
            print(f"- {line}")
        return 1
    skipped = list(STAGES[i:STAGES.index(to)])
    at = datetime.now().isoformat(timespec="seconds")
    if "검증" in skipped:  # 표 쓰기는 이동 기록보다 먼저
        _mark_unconfirmed(project, record, at)
    if STAGES[0] in skipped:  # 회차 끝 리뷰 1 상-4: 구상을 건너뛴 프로젝트도 3회차 규칙이 꺼지지 않게 단계동의.json 에 건너뜀 표시를 남긴다(표시가 이동 기록보다 먼저 · 「명세」 칸은 쓰지 않는다 = 다음 단계 동의를 받은 것으로 치지 않는다)
        _leave_skip_mark(project, record, n, skipped, at)
    _move(project, stage, to, n, record, at, 건너뜀=skipped, 까닭=reason, **info)
    print(f"단계를 건너뛰었습니다: {stage} → {to} (건너뜀: {' · '.join(skipped)} · 말씀 {n}). 건너뛴 단계는 확인받은 것으로 치지 않습니다.")
    if "작업 계획" in skipped:  # G12a REQ-H07-128: ready(개발 시작 전 회차 없는 요구 셈)를 지나지 않고 개발에 들어가므로, 회차 없는 요구가 몇 개인지 숫자로 알린다
        try:
            import work_plan
            counted = work_plan.skipped_round_count(project)
        except Exception as _err:  # 셈이 깨져도 건너뛰기는 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            counted = None
        if counted and counted[0]:
            print(f"알림: 작업 계획을 건너뛰어 개발 시작 전에 요구를 회차에 나누는 확인(ready)을 지나지 않았습니다. 지금 회차가 정해지지 않은 요구가 {counted[1]}개 가운데 {counted[0]}개 있습니다. 사용자께 이 숫자를 함께 알립니다.")
    print(f"AI 가 할 일: 사용자께 건너뛴 단계 이름 전부({' · '.join(skipped)})를 쉬운 말로 알립니다. 사용자께 이 이름을 그대로 말합니다(범위를 줄여 말하거나 일부만 말하지 않습니다).")
    return 0


def _heard(project, record):
    """말씀기록에서 말씀 전체가 record 와 같은 것 가운데 가장 큰 번호의 줄(없으면 None)."""
    heard = spoken_log.find_whole(project, record)
    return max(heard, key=lambda r: r["n"]) if heard else None


def _stop_problem(project, word):
    """진행 중인 작업이 있는데 그 말씀 뒤에 멈춘 기록(pause.json · 또는 말씀 시각 뒤의 change_log.jsonl 다시 시작 줄)이 없으면 알림 글(REQ-H07-179)."""
    ledger = os.path.join(project, spec_pipeline.LEDGER_FILE)
    rows = spec_pipeline.read_csv_rows(ledger) if os.path.exists(ledger) else []
    running = [r.get("작업 ID") or "(번호 없음)" for r in rows if (r.get("진행 상태") or "").strip() == "진행 중"]
    if not running or os.path.exists(os.path.join(project, "pause.json")):
        return ""
    at = str((word or {}).get("at") or "")
    for row in repo_guard.read_jsonl(project, "change_log.jsonl"):
        if str(row.get("at") or "") >= at:
            return ""
    return ("진행 중인 작업이 있습니다(" + " · ".join(running) + "). 먼저 멈춘 기록이 있어야 합니다: "
            f"python {FRAMEWORK_NAME}/core/change_request.py pause --reason \"<까닭>\" 으로 멈추고, 변경분석.md 를 쓰고 사용자께 보인 뒤 resume 으로 다시 시작한 다음 부릅니다")


AREA_WORDS = {  # 실패 11 묶음 5(REQ-H07-180): 다섯 영역에 닿는 말씀 낱말
    "비용": ("비용", "요금", "결제", "유료", "과금", "구독", "돈"),
    "데이터와 개인정보": ("개인정보", "전화번호", "주소록", "비밀번호", "학생 명단"),
    "운영": ("배포", "서버", "도메인", "운영 설정", "서버 설정"),
    "되돌리기 어려움": ("모두 지워", "전부 지워", "영구", "되돌릴 수 없"),
}


# shortcut: 낱말로만 가림(사용자 경험은 「버튼 색」 처럼 흔한 작은 고침과 겹쳐 낱말로 가르지 않고 지침이 맡음 · 풀어 쓴 말투는 놓침), 고칠 때 = 놓친 말이 실제로 나올 때 낱말을 넓히거나 작은 AI 판정 칸으로 옮긴다
def area_hits(text):
    """말씀 · 한 줄에서 다섯 영역 낱말이 보이는 영역 이름 목록."""
    return [area for area, words in AREA_WORDS.items() if any(w in (text or "") for w in words)]


def area_reasons(record, note):
    """REQ-H07-180: 작은 AI 판정이 말씀의 뜻으로 다섯 영역을 가린다(말투를 바꿔도 잡힘 · 2026-11-19 다시 판정). 판정을 못 받으면 낱말 목록으로 물러난다."""
    try:
        import ai_judge
        verdict = ai_judge.judge("utterance", record) if ai_judge.enabled() else None
    except Exception as _err:  # 판정 모듈을 못 부르면 아래 낱말 목록으로 물러난다(낱말 검사는 늘 남김)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        verdict = None
    if verdict and verdict.get("touches_area") is True:
        return area_hits(f"{record} {note}") or ["다섯 영역(작은 AI 판정)"]
    if verdict and verdict.get("touches_area") is False:
        return []
    return area_hits(f"{record} {note}")


def cmd_small(project, record, note, spec_gap=""):
    """개발 단계에 들어온 프로젝트에서 작업 하나 단위의 작은 수정 → 개발 단계로 바로(말씀 · 한 줄 · 멈춘 기록 조건)."""
    stage = current(project)
    missing, n = word_problems(project, record)
    hits = [] if spec_gap.strip() else area_reasons(record, note)  # 「명세는 그대로 두고 프로그램만」 은 사용자 말씀대로 한다(고치기 2회째 중-9)
    if hits:
        missing.append(f"말씀이 {' · '.join(hits)} 영역에 닿아 작은 수정으로 보지 않습니다 — 변경 요청 흐름(멈춤 → 변경분석.md → 다시 시작)으로 갑니다")
    if STAGES.index(stage) < STAGES.index("개발"):
        missing.append(f"지금 단계({stage})는 개발 단계에 들어오기 전입니다. 작은 수정으로 개발 단계에 갈 수 없습니다(단계를 차례로 지나거나, 사용자가 건너뛰라고 하신 말씀으로 skip)")
    if not note.strip():
        missing.append("--note 가 비어 있습니다. 무엇을 고치는지 한 줄로 적습니다")
    word = _heard(project, record)
    stop = _stop_problem(project, word)
    if stop:
        missing.append(stop)
    import wrapup  # F24 REQ-H07-124 · REQ-H08-31: 개발이 끝난 뒤의 고침은 그 요청의 접수 기록이 있어야 시작한다
    intake = wrapup.intake_problem(project, "작은 수정으로 옮기기")
    if intake:
        missing.append(intake)
    if missing:
        print(f"작은 수정으로 옮기지 않았습니다(지금 단계: {stage}). 빠진 것:")
        for line in missing:
            print(f"- {line}")
        return 1
    wrapup.take_intake(project)  # 접수 하나는 고침 하나에만 쓰인다
    print(f"작은 수정으로 봅니다: {note.strip()} (작업 하나 단위 · 말씀 {n}). 개발 단계로 바로 갑니다.")
    print("사용자가 뒤집으시면 변경 요청 흐름으로 갑니다. 사용자 경험 · 비용 · 데이터와 개인정보 · 운영 · 되돌리기 어려움에 닿으면 작은 수정으로 보지 않습니다.")
    if spec_gap.strip():  # 고치기 2회째 중-9: 「프로그램만 고쳐 주세요」 — 명세는 그대로 두므로 명세와 코드가 어긋난 채임을 어긋남기록에 남기고 보고에 보인다
        import trust
        trust.record_spec_gap(project, spec_gap.strip(), n)
        print(f"명세 미반영으로 기록했습니다: {spec_gap.strip()} — 명세와 코드가 어긋난 채입니다. 사용자께 「명세에는 아직 안 고쳤다」고 그대로 알립니다(보고에도 이 줄이 나옵니다).")
    _move(project, stage, "개발", n, record, datetime.now().isoformat(timespec="seconds"), 작은수정=note.strip(),
          **{"시험기록 줄수": len(repo_guard.read_jsonl(project, repo_guard.TEST_RUN))})
    print(f"단계를 옮겼습니다: {stage} → 개발. 끝나면 시험과 검증을 새로 지나야 하고, 운영 배포 · 위험 명령의 허락은 그대로 받습니다.")
    return 0


def cmd_small_cancel(project, record):
    """사용자가 작은 수정을 뒤집으면 변경 요청 흐름(core/change_request.py 의 멈춤)으로 간다. 단계는 옮기지 않는다."""
    stage = current(project)
    rows = _log_rows(project)
    idx = max((i for i, r in enumerate(rows) if "작은수정" in r), default=None)
    missing = []
    word = _heard(project, record)
    if idx is None or any(r.get("작은수정취소") for r in rows[idx + 1:]):
        missing.append("뒤집을 작은 수정이 없습니다(small 로 옮긴 뒤 아직 뒤집지 않은 것이 없습니다)")
    if not record.strip():
        missing.append(f"--record 가 비어 있습니다. {spec_pipeline.ASK_RULE}")
    elif word is None:
        missing.append(f"말씀기록.jsonl 에 그 말씀이 없습니다(말씀 전체를 그대로 적어야 합니다). {spec_pipeline.ASK_RULE}")
    elif idx is not None and word["n"] <= rows[idx].get("말씀", 0):
        missing.append("작은 수정으로 옮길 때의 말씀이거나 그 앞의 말씀입니다. 작은 수정 뒤에 새로 하신 말씀을 그대로 적습니다")
    if missing:
        print("작은 수정을 뒤집지 않았습니다. 빠진 것:")
        for line in missing:
            print(f"- {line}")
        return 1
    import change_request  # 멈춤 표시 쓰기는 변경 요청 흐름의 것을 그대로 쓴다(그 모듈은 프레임워크 폴더 바로 위를 프로젝트로 보므로 이 프로젝트로 맞춘다)
    change_request.PROJECT, change_request.PAUSE = project, os.path.join(project, "pause.json")
    if change_request.paused() is None:
        change_request.pause(record, f"작은 수정을 뒤집으셨습니다: {record}")
    _append_log(project, {"전": stage, "후": stage, "기록": record, "작은수정취소": True, "뒤집은 말씀": word["n"],
                          "at": datetime.now().isoformat(timespec="seconds")})
    print("작은 수정으로 보지 않습니다. 변경 요청 흐름으로 멈췄습니다. 변경분석.md 를 써서 사용자께 보이고(줄 머리 새 요청 · 관계 · 영향 범위 · 고칠 단계), "
          f"python {FRAMEWORK_NAME}/core/change_request.py resume --note \"<받은 말씀>\" 으로 다시 시작합니다. 앞 단계로 돌아가야 하면 {CALL} back 을 씁니다.")
    return 0


def cmd_back(project, to, record, reason):
    """변경 요청 흐름에서 변경분석.md 의 「고칠 단계」로 돌아간 기록을 남긴다(앞 단계만 · 말씀 · 까닭 필요). 다시 앞으로 갈 때 next 가 그 단계 조건을 다시 본다."""
    stage = current(project)
    i = STAGES.index(stage)
    missing, n = word_problems(project, record)
    if not reason.strip():
        missing.append("--reason 이 비어 있습니다. 돌아가는 까닭을 적습니다")
    if to not in STAGES:
        missing.append(f"--to 의 단계 이름이 맞지 않습니다(쓸 수 있는 이름 = {' · '.join(STAGES)})")
    elif STAGES.index(to) >= i:
        missing.append(f"--to 는 지금 단계({stage})보다 앞의 단계여야 합니다")
    else:
        try:
            import report_fields
            with open(os.path.join(project, "변경분석.md"), encoding="utf-8", errors="replace") as f:
                fix = report_fields.fields_in(f.read(), ("새 요청", "관계", "영향 범위", "고칠 단계")).get("고칠 단계", "")
        except OSError as _err:  # 변경분석을 못 읽으면 모름(None)으로 둔다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("stage:cmd_back", _err, project)
            fix = None
        if fix is None:
            missing.append("변경분석.md 가 없습니다 — 변경 요청 흐름으로 영향을 분석해 쓰고(줄 머리 새 요청 · 관계 · 영향 범위 · 고칠 단계) 사용자께 보여야 합니다")
        elif to not in fix:
            missing.append(f"변경분석.md 의 「고칠 단계」 칸에 「{to}」가 없습니다(돌아갈 단계는 분석에서 정한 고칠 단계입니다)")
    import wrapup  # F24 REQ-H07-124 · REQ-H08-31
    intake = wrapup.intake_problem(project, "앞 단계로 돌아가기")
    if intake:
        missing.append(intake)
    if missing:
        print(f"돌아가지 않았습니다(지금 단계: {stage}). 빠진 것:")
        for line in missing:
            print(f"- {line}")
        return 1
    wrapup.take_intake(project)
    _move(project, stage, to, n, record, datetime.now().isoformat(timespec="seconds"), 돌아감=True, 까닭=reason)
    print(f"앞 단계로 돌아갔습니다: {stage} → {to} (말씀 {n}). 다시 앞으로 갈 때는 {to} 단계의 조건을 처음부터 다시 봅니다.")
    import skill_gate  # 2026-11-30 체험: 돌아간 뒤 고치기와 넘기기를 한 번에 불러 고치지 못한 채 넘어감 → 차례를 여기서 알린다
    skills = " · ".join(skill_gate.STAGE_SKILLS.get(to, ()))
    print(f"AI 가 할 일: {to} 단계의 스킬({skills})을 부르고 그 단계의 문서를 먼저 고치고, 고친 것이 저장된 뒤에 {CALL} next 를 따로 부릅니다(한 번에 부르지 않습니다). "
          "사용자가 다시 논의하자고 하신 것이면 그 단계의 대화부터 다시 합니다. "
          f"오타 · 낱말 · 한 줄의 작은 어긋남이었다면 돌아올 일이 아니었습니다 — 다음에는 python {FRAMEWORK_NAME}/core/spec_pipeline.py amend 로 고칩니다.")
    return 0


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(f"잘못 불렀습니다: {message}\n쓰는 법: {CALL} status | next --record \"<말씀>\" | skip --to <단계> --record \"<말씀>\" --reason \"<까닭>\" | small --record \"<말씀>\" --note \"<한 줄>\" | small-cancel --record \"<말씀>\" | back --to <앞 단계> --record \"<말씀>\" --reason \"<까닭>\" [--project <폴더>]\n")
        sys.exit(2)


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = Parser(prog="stage.py", allow_abbrev=False)
    sub = parser.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    for name in ("status", "next", "skip", "small", "small-cancel", "back"):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument("--project", default=DEFAULT_PROJECT)
        if name != "status":
            p.add_argument("--record", default="")
        if name in ("skip", "back"):
            p.add_argument("--to", default="")
            p.add_argument("--reason", default="")
        if name == "small":
            p.add_argument("--note", default="")
            p.add_argument("--spec-gap", default="", help="명세는 고치지 않고 프로그램만 고칠 때 명세와 달라지는 점 한 줄(어긋남기록에 「명세 미반영」으로 남김)")
    a = parser.parse_args(argv)
    if not os.path.isdir(a.project):
        sys.stderr.write(f"프로젝트 폴더가 없습니다: {a.project}\n")
        return 2
    if a.cmd == "skip":
        return cmd_skip(a.project, a.to, a.record, a.reason)
    if a.cmd == "back":
        return cmd_back(a.project, a.to, a.record, a.reason)
    if a.cmd == "small":
        return cmd_small(a.project, a.record, a.note, a.spec_gap)
    if a.cmd == "small-cancel":
        return cmd_small_cancel(a.project, a.record)
    return cmd_status(a.project) if a.cmd == "status" else cmd_next(a.project, a.record)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
