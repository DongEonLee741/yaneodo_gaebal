"""T1-B083 REQ-H08-02 · 25 — 작업 진행 표시 · 검증 결과 기록 · 완료 판정 · 세션 끝 보고.
core/spec_pipeline.py 가 만든 작업장부.csv · 검증계획.csv 를 고치고, 시험·실행·써 본 기록을 jsonl 로 덧붙인다.

쓰는 법: python core/progress.py <명령> --project <폴더>
  task <T-n> <할 일|진행 중|끝>   (2회차 D8: 진행 중 · 끝으로 바꾸려면 spec_pipeline.py ready 가 쓴 개발준비.json 이 지금 기계용명세 판 · 작업계획 구조 판과 같아야 하고, 진행 중 · 끝으로 바꿀 때 선행 작업이 모두 끝이어야 함(D18: 끝도 포함) · 시험 = core/test_round2_d8.py · adapters/claude-code/test_round2_d18.py)
  verify <REQ-n> --method <AI 시험|사람 체험> --result <통과|실패> --evidence <파일> [--record <말씀>] [--simulated]   (T2-F02: --simulated = 흉내 낸 환경에서 확인함 → 결과 칸 끝에 「 · 흉내」 ·2회차 D10: 증거가 비었거나 통과인데 증거에 실패 표시가 있으면 거절 · 확인 주체가 사람 체험인 요구는 AI 시험으로 통과를 못 적고 사람 체험은 --record 필요 · 시험 = core/test_round2_d10.py)
  verify-output <REQ-n> --output <글>   (G10b TG10-03: 검증 계획의 산출물 = 무엇이 있으면 됐다고 보는지(시험의 이름이나 사람이 볼 것 · 정할 수 없으면 확인하는 때)를 도구로 적음 · 이 칸이 빈 요구가 든 작업은 task 진행 중 이 거절 · 칸이 없는 옛 검증 계획은 그대로 지나감)
  skip <REQ-n> --record <말씀>   (2회차 D10: 사용자가 넘어가기로 한 요구를 「확인 못 한 채 넘어감」으로 적음 · done 이 완료로 바꾸지 않음)
  done <REQ-n>
  test-first <T-n> --log <파일>
  run-log <작업 단위 이름> --log <파일> [--round <회차>] [--summary <한 줄>]
  user-trial --record <말씀> [--unit <작업 단위>] [--new-only] [--round <회차>] [--result <확인함|고칠 것 있음>]   (3회차 E4 T3-B092: 써 본 결과는 AI 시험 결과와 따로 남고 고칠 것 있음은 사용자고칠것.jsonl 에 따로 남아 사람 확인으로 세지 않음 · report 가 개발 사항 시험 · AI 사용성 테스트 · 사람이 써 본 결과를 따로 셈)
  user-check add <글> [--round <회차>] | list   (2회차 D19: AI 가 실행하지 못해 사용자가 확인할 것)
  check-tests [--files <파일> …] [--strict]   (K10: --strict 는 저장 길목이 부르는 거절 꼴 · 종료 코드 1) (2회차 D19: 갈래 · 반복이 든 코드나 새 스크립트에 시험 파일이 없으면 알림 · 막지 않음 · --files 가 없으면 git 에 올려 둔 파일)
  round-report <회차> [--sessions <그 회차에 든 세션 수>]   (2회차 D19: 채운 요구 · 남은 회차 · 남은 세션 · 작업 단위별 끝난 정도 · 실행 기록 · 써 본 기록 · 요약 · 사용자 확인 목록 · 빠진 것은 「문제:」 표시)
  task <T-n> 진행 중 은 그 작업의 요구마다 검증 계획 줄(확인 방법)이 있어야 하고 시험 먼저 기록이 없으면 알림(2회차 D19)
  report 는 작업 단위마다 기술 검증 · 사람 확인 · 배포 승인도 따로 셈(칸이 없는 옛 기록은 「작업 단위 없음」 · 시험 = adapters/claude-code/test_round2_d19.py)
  goal-link <T-n> --goal <목표> --reason <까닭> · goal-show   (3회차 E4 T3-B001: 작업이 돕는 프로젝트 목표를 목표연결.csv 에 적고 조회 · 연결 기록이 없는 작업은 task 끝이 막히고 report 의 「목표를 이루는 일」에 들지 않음 · 시험 = adapters/claude-code/test_round3_e4.py)
  usability-run <작업 단위> --file <JSON>   (3회차 E4 T3-B095: 화면 글만 본 AI 의 사용성 테스트 결과를 받아 멈칫한 곳 · 누른 횟수 · 막는 장치에 걸린 횟수 · 되돌아간 횟수를 코드가 세어 사용성시험기록.jsonl 에 남김 · 3회차 흐름을 켠 프로젝트는 이 기록이 있어야(바뀐 뒤에는 그 뒤 기록이 있어야) user-trial --unit 을 받음 · 파일 꼴 = core/usability.py 머리글)
  changed <바뀐 파일>… [--reason <글>] [--behavior-same] · recheck <REQ-n> --record <말씀> · all-done   (3회차 E4 T3-B097: 바뀐 곳과 관련된 통과 표시를 「재확인 대상」으로 되돌려 까닭과 함께 보임 · 동작이 그대로인 변경은 기계 시험이 바뀐 파일 뒤에 모두 통과했을 때만 되돌리지 않음 · 재확인 대상이 남으면 done · task 끝이 막히고 all-done(다 됐다 관문)이 거절함 · 사용자가 더 되돌리라고 하면 recheck · 재확인 규칙 = core/rework.py)
  stuck · unstick · cannot-verify · intake · usability-compare · usability-question · notice   (4회차 F4b: 채울 수 없는 요구를 논의로 돌려보내 그 요구에 기대는 작업을 멈춤 core/stuck.py · 확인할 수 없는 항목 core/unverifiable.py · 개발 끝난 뒤의 접수 구분 core/wrapup.py · 사용성 짐작과 써 본 결과 대조 core/usability.py · 진행 알림 core/report_fields.py · all-done 이 끝 기록을 남김 · 시험 = adapters/claude-code/test_round4_f4b.py)
  test-run   (T2-B063: project.json 의 test_command 를 돌려 결과 · 돌린 명령 · git 트리 지문(작업 트리와 올린 내용이 같을 때만 올린 내용 · 추적 파일에 바뀐 것이 없을 때만 지금 판 · 변경을 가리는 git 표지가 있으면 둘 다 비움)을 시험실행기록.jsonl 에 남김 · GIT_* 환경 변수는 지우고 돌림 · 시험 = adapters/claude-code/test_round2_d3.py)
  run-log 는 그때의 HEAD 저장 해시와 모든 가지 끝 해시를 실행기록.jsonl 에 함께 남긴다(기본 판에 합칠 때 repo_guard 가 대상 가지 끝 해시와 견줌)
  report   (요구 결과 통과 · 실패 · 실행 안 함 · 넘어감 + 기술 검증 · 사람 확인 · 배포 승인을 따로 셈)
--project 를 적지 않으면 프레임워크 폴더 바로 위 폴더(프로젝트 폴더)를 쓴다.
파일 = 작업장부.csv · 검증계획.csv · versions.jsonl(읽기만) ·시험실패기록.jsonl · 실행기록.jsonl · 사용자써봄.jsonl · 시험실행기록.jsonl
시험 = core/test_progress.py.
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import spoken_log  # noqa: E402
import decision_ledger  # noqa: E402
import testpath  # noqa: E402
from repo_guard import TEST_RUN, branch_tips, head_commit, record_prints, untracked_code_digest  # noqa: E402
import compress_plan  # noqa: E402
import expansion  # noqa: E402
import auto_watch  # noqa: E402
import goal_link  # noqa: E402
import idea_check  # noqa: E402
import idea_hold  # noqa: E402
import ledger_io  # noqa: E402
import repeat_guard  # noqa: E402
import rework  # noqa: E402
import stuck  # noqa: E402
import task_adopt  # noqa: E402
import unverifiable  # noqa: E402
import usability  # noqa: E402
import wrapup  # noqa: E402
import work_plan  # noqa: E402
from spec_pipeline import ASK_RULE, OUTPUT_COL, Stop, blank_output_reqs, is_blank_output,open_conflict_reqs, output_blank_how, output_blank_text, ready_status, refuse, split_ids  # noqa: E402

USAGE = ("쓰는 법:\n"
         "  python progress.py task <T-n> <할 일|진행 중|끝> --project <폴더>\n"
         "  python progress.py verify <REQ-n> --method <AI 시험|사람 체험> --result <통과|실패> --evidence <파일> [--record <말씀>] [--simulated] --project <폴더>\n"
         "  python progress.py verify-output <REQ-n> --output <무엇이 있으면 됐다고 보는지> --project <폴더>\n"
         "  python progress.py skip <REQ-n> --record <말씀> --project <폴더>\n"
         "  python progress.py done <REQ-n> --project <폴더>\n"
         "  python progress.py test-first <T-n> --log <파일> --project <폴더>\n"
         "  python progress.py run-log <작업 단위 이름> --log <파일> [--round <회차>] [--summary <한 줄>] --project <폴더>\n"
         "  python progress.py user-trial --record <말씀> [--unit <작업 단위>] [--new-only] [--round <회차>] [--result <확인함|고칠 것 있음>] --project <폴더>\n"
         "  python progress.py user-check add <글> [--round <회차>] | list --project <폴더>\n"
         "  python progress.py check-tests [--files <파일> …] --project <폴더>\n"
         "  python progress.py round-report <회차> [--sessions <수>] --project <폴더>\n"
         "  python progress.py round-close <회차> [--sessions <수>] --project <폴더>\n"
         "  python progress.py goal-link <T-n> --goal <목표> --reason <까닭> --project <폴더>\n"
         "  python progress.py goal-show --project <폴더>\n"
         "  python progress.py changed <바뀐 파일>… [--reason <글>] [--behavior-same] --project <폴더>\n"
         "  python progress.py recheck <REQ-n> --record <말씀> --project <폴더>\n"
         "  python progress.py retract <REQ-n> --reason <까닭> --project <폴더>\n"
         "  python progress.py all-done --project <폴더>\n"
         "  python progress.py usability-start <작업 단위> --project <폴더>   (AI 사용성 테스트를 시작할 때 · 걸린 시간을 이 시각에서 코드가 잼)\n"
         "  python progress.py usability-run <작업 단위> --file <사용성 테스트 결과 JSON> --project <폴더>\n"
         "  python progress.py stuck <REQ-n> --kind <채울 수 없음|모호함> --why <까닭> | unstick <REQ-n> --record <말씀> --project <폴더>\n"
         "  python progress.py cannot-verify <REQ-n> --attempt <시도> --reason <까닭> [--made-env] --project <폴더>\n"
         "  python progress.py intake <요청> [--upgrade --record <말씀>] --project <폴더>\n"
         "  python progress.py usability-compare <작업 단위> --stuck <단계>… | --none --project <폴더>\n"
         "  python progress.py usability-question <작업 단위> --step <단계> --question <질문> --project <폴더>\n"
         "  python progress.py notice --changed <글> --problem <글> --todo <글> --project <폴더>\n"
         "  python progress.py test-run [--project <폴더>]\n"
         "  python progress.py report --project <폴더>\n"
         "--project 를 적지 않으면 프레임워크 폴더 바로 위 폴더(프로젝트 폴더)를 씁니다.")
DEFAULT_PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEST_TIMEOUT = 600  # test-run 이 시험 명령을 기다리는 가장 긴 시간(초)
TASK_STATES = ("할 일", "진행 중", "끝")
METHODS = ("AI 시험", "사람 체험")
RESULTS = ("통과", "실패")
LEDGER = "작업장부.csv"
PLAN = "검증계획.csv"
TEST_FIRST = "시험실패기록.jsonl"
RUN_LOG = "실행기록.jsonl"
USER_TRIAL = "사용자써봄.jsonl"
VERSIONS = "versions.jsonl"
USER_CHECK = "사용자확인목록.jsonl"
USER_FIX = "사용자고칠것.jsonl"  # 3회차 E4 T3-B092 REQ-H08-37: 써 보고 고칠 것이 있다고 한 말씀(사람 확인으로 세지 않아 사용자써봄.jsonl 과 따로 둔다)
TRIAL_RESULTS = ("확인함", "고칠 것 있음")
SKIPPED = "확인 못 한 채 넘어감"
# 증거 글의 실패 표시(2회차 D10 · G6e2 로 낱말에서 실제 실패 출력 꼴로 좁히고 G6f1 에서 체험의 한글 꼴 · node --test 기본 출력 · mocha · go · rspec 을 더함):
# 시험 이름 · 파일 이름 속 「실패」 · failed · Error 낱말과 「0 failed」 · 「0개 실패」 · 「ℹ fail 0」 은 실패가 아니다.
# unittest(FAILED (failures= · errors= · 줄 머리 FAIL: · ERROR:) · pytest · rspec · mocha(1 이상의 n failed · errors · failures · failing) · go(줄 머리 --- FAIL · FAIL) · node(줄 머리 # fail n · ℹ fail n · ✖ · not ok)
# · npm ERR! · 파이썬 Traceback · 줄 머리 「XxxError:」 · 「AssertionError [ERR_ASSERTION]:」 · 한글 시험 스크립트(줄 머리 「실패:」 · 「N개 실패」 · 「N개 오류」 · N 은 1 이상)
FAIL_MARK = re.compile(r"FAILED\b|^\s*(?:--- )?FAIL(?:\s|:|$)|^\s*ERROR:|\b[1-9]\d*\s+(?:failed|errors?|failures?|failing)\b|^\s*[#ℹ]\s*fail\s+[1-9]|^\s*✖|^\s*not ok\b|\bnpm ERR!|Traceback \(most recent call last\)"
                       r"|^\s*[\w.]*Error(?:\s*\[[\w.]+\])?:|^\s*실패\s*[:：]|\b[1-9]\d*\s*[개건]\s*(?:실패|오류|에러)(?![가-힣])", re.MULTILINE)
# G6g(리뷰 4 새-상-1): 종료 코드가 0 인 실행 기록이 있어도 증거 글이 「실패 수가 1 이상」 이라고 말하는 요약 꼴이면 통과로 적지 않는다. 오류 처리 시험이 찍는 줄 머리 「Error: …」 · 「실패: …」 같은 줄은 여기에 넣지 않는다.
FAIL_SUMMARY = re.compile(r"FAILED\s*\((?:[a-z]+=\d+,\s*)*(?:failures|errors)=[1-9]|\b[1-9]\d*\s+(?:failed|failures?|failing)\b|^\s*[#ℹ]\s*fail\s+[1-9]|\b[1-9]\d*\s*[개건]\s*(?:실패|오류|에러)(?![가-힣])", re.MULTILINE)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(f"잘못 불렀습니다: {message}\n{USAGE}\n")
        sys.exit(2)


def path_in(a, name):
    return os.path.join(a.project, name)


LEDGER_HEAD = "작업 ID,요구,목적,단계,선행,영향 범위,진행 상태,회차,작업 단위"
PLAN_HEAD = "요구 번호,요구 문장,확인 주체,확인 방법,결과"
DIRECT_MAKE = (" 명세를 건너뛴 프로젝트라 checklist · verify-plan 이 사람용 명세 · 기계용 명세를 요구하며 막힌다면, 표를 직접 만듭니다(첫 줄 = 열 머리, 쉼표로 나눔): ")


def need(a, name, how):
    p = path_in(a, name)
    if not os.path.exists(p):
        if name in (LEDGER, PLAN):  # 리뷰 2 상-3: 건너뛴 프로젝트에서 checklist 만 되풀이하는 제자리 안내를 끊는다
            how += DIRECT_MAKE + (LEDGER_HEAD if name == LEDGER else PLAN_HEAD)
        raise Stop(f"{name} 이 없습니다", how)
    return p


def table_or_empty(a, name):
    """표를 읽되 파일이 없으면 빈 표와 안내 한 줄을 돌려준다(보고가 장부 없이도 이어 가게 · 리뷰 2 상-3) → (행들, 안내 글 또는 빈 글)."""
    p = path_in(a, name)
    if os.path.exists(p):
        return read_table(p)[2], ""
    head = LEDGER_HEAD if name == LEDGER else PLAN_HEAD
    return [], f"{name} 이(가) 아직 없어 이 표의 숫자는 세지 못합니다(보고는 이어 갑니다). 만드는 길: 명세 승인 뒤 checklist · verify-plan 으로 만들거나, 명세를 건너뛴 프로젝트라면 직접 만듭니다(첫 줄 = {head})."


def now():
    return datetime.now().isoformat(timespec="seconds")


def read_table(path):
    """표를 읽는다. 첫 줄이 # 로 시작하면(작업장부.csv 의 판 줄) 그 줄을 따로 돌려준다."""
    return ledger_io.read_table(path)  # 글자 저장 방식 · 판 줄 떼기는 ledger_io 한 곳에서(엑셀 일반 CSV = cp949 도 읽음 · 2회차 마감 2회째 중-5 · G6e1)


def write_table(path, head, fields, rows):
    import end_gate  # K19 REQ-H07-259: 도구가 검증 계획에 적은 칸을 남겨 저장 · 단계 옮김 때 명령 창으로 고친 칸과 가린다
    changed = end_gate.plan_changes(path, rows) if os.path.basename(path) == PLAN else {}
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        if head:
            f.write(head + "\n")
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    if changed:
        end_gate.record_plan_cells(os.path.dirname(os.path.abspath(path)), changed)
    end_gate.record_table(os.path.dirname(os.path.abspath(path)), os.path.basename(path))  # K21: 도구가 쓴 표의 줄 목록 · 칸 이름(지운 줄 · 머리 줄 고침 대조의 바탕)


def find_row(rows, col, value, what, how):
    row = next((r for r in rows if r.get(col) == value), None)
    if row is None:
        raise Stop(f"{what} {value} 이 없습니다", how)
    return row


def given_file(a, given, how, nonempty=False):
    """증거·로그 파일 확인. 상대 경로는 프로젝트 폴더 기준으로 본다. 적힌 대로 돌려준다. nonempty = 내용이 있어야 한다(빈 파일은 돌린 기록이 아니다)."""
    p = given if os.path.isabs(given) else path_in(a, given)
    if not os.path.isfile(p):
        raise Stop(f"{given} 파일이 없습니다", how)
    if nonempty and os.path.getsize(p) == 0:
        raise Stop(f"{given} 파일이 비어 있습니다", how)
    return given


def append_jsonl(a, name, obj):
    with open(path_in(a, name), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(a, name):
    p = path_in(a, name)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def check_ready(a):
    """개발준비.json 이 있고 지금의 기계용명세 판 · 작업계획 구조 판과 같아야 한다(아니면 Stop)."""
    how = "spec_pipeline.py ready 를 불러 개발 준비 관문을 지난 뒤 다시 부르십시오(작업 계획 승인이 없으면 먼저 사용자께 보이고 approve 작업계획 --record <말씀>)"
    try:
        from stage_guard import skipped_past
        if skipped_past(a.project, "개발", "작업 계획"):  # 리뷰 1 상-5: 사용자 말씀으로 작업 계획을 건너뛰었으면 개발 준비 관문을 요구하지 않는다(코드 쓰기 관문이 건너뜀을 알아보는 것과 같은 기록으로 알아봄 · 막다른 길 없음)
            return
    except ImportError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("progress:check_ready", _err)
        pass  # stage_guard 를 못 불러오면 건너뛴 단계를 알 수 없어 건너뜀을 인정하지 않고 개발 준비 관문을 그대로 요구한다(더 막는 쪽)
    state = ready_status(a.project)
    if state == "missing":
        raise Stop("개발 준비 관문(spec_pipeline.py ready)을 지나지 않았습니다", how)
    if state == "decision":  # 3회차 E2 T3-B003 REQ-H01-15: 승인 전인 기술 결정이 있으면 그 결정에 기대는 작업을 시작하지 않는다
        raise Stop("사용자 승인을 기다리는 기술 결정이 있습니다(spec_pipeline.py tech-decide 로 남은 승인할 것)", "사용자께 쉬운 말로 여쭙고, 받은 말씀을 tech-approve 로 남긴 뒤 다시 부르십시오")
    if state == "changed":
        raise Stop("개발 준비 관문을 지난 뒤 명세나 작업 계획이 바뀌었습니다 · 개발 준비 관문(spec_pipeline.py ready)을 다시 지나야 합니다", how)


def cumulative_problem(a, rows, row):
    """4회차 F4b T4-B090 REQ-H08-32: 이 작업보다 앞서 끝난 작업(장부 차례 · 선행)의 요구가 실패 · 재확인 대상이면 → (막는 글, 알리는 글) (해당이 없으면 둘 다 빈 글).
    G6a 중-5: 실패는 언제나 막지만, 재확인 대상(같은 파일을 뒤 작업이 고쳐 생긴 것일 수 있음)은 같은 회차 가운데 작업에서는 알리기만 하고 그 회차의 마지막 작업에서 막는다 — 한 파일에 기능을 모으는 앱에서 작업이 영원히 끝나지 못하지 않게."""
    plan = table_or_empty(a, PLAN)[0]
    kind = {(p.get("요구 번호") or "").strip(): result_kind(p.get("결과")) for p in plan}
    before = [r.get("작업 ID") for r in rows[:rows.index(row)]] + split_ids(row.get("선행"))
    bad = [(r.get("작업 ID"), q, kind[q]) for r in rows if r.get("작업 ID") in before and (r.get("진행 상태") or "").strip() == "끝"
           for q in split_ids(r.get("요구")) if kind.get(q) in ("실패", rework.MARK)]
    if not bad:
        return "", ""
    shown = " · ".join(f"{t} 의 {q}({k})" for t, q, k in bad)
    me = row.get("작업 ID")
    if any(k == "실패" for _, _, k in bad):
        return f"앞 작업의 요구가 다시 무너졌습니다: {shown} — 작업 {me} 은 끝으로 옮기지 않습니다", ""
    last = all((r.get("진행 상태") or "").strip() == "끝" for r in rows if r is not row and rnd(round_of(r)) == rnd(round_of(row)))
    if last:
        return (f"앞 작업의 요구가 재확인 대상으로 남아 있습니다: {shown} — 작업 {me} 은 이 회차의 마지막 작업이라 끝으로 옮기지 않습니다"
                "(같은 회차 가운데 작업에서는 알리기만 합니다)"), ""
    return "", (f"알림: 앞 작업의 요구가 재확인 대상입니다: {shown} — 같은 파일을 뒤 작업이 고쳐서 생길 수 있습니다. 이번에는 막지 않고, 이 회차의 마지막 작업을 끝내기 전과 "
                "단계를 넘기기 전에 다시 확인(verify)해 통과로 되돌려야 합니다.")


def auto_sync(a):
    """G4 REQ-H08-62 · H09-25: 통과 뒤에 그 요구와 이어진 파일이 바뀌었으면 AI 가 changed 를 부르지 않아도 재확인 대상으로 되돌린다(파일 지문을 견줌 · 까닭에 어느 파일인지).
    → 되돌린 요구 번호 목록. 장부 · 검증 계획이 없으면 아무 일도 하지 않는다. 동작이 그대로라는 말은 changed --behavior-same 이 기계 시험 전부 통과를 보고 받을 때만 있다."""
    if not (os.path.exists(path_in(a, PLAN)) and os.path.exists(path_in(a, LEDGER))):
        return []
    path = path_in(a, PLAN)
    head, fields, plan = read_table(path)
    tasks = read_table(path_in(a, LEDGER))[2]
    hits = auto_watch.changed(a.project, tasks, plan, result_kind, split_ids)
    for r in plan:
        req = (r.get("요구 번호") or "").strip()
        if req in hits:
            why = f"통과 뒤에 파일이 바뀐 것을 프레임워크가 직접 알아챘습니다({' · '.join(hits[req][:3])}{' 외' if len(hits[req]) > 3 else ''})"
            rework.append(a.project, {"event": "mark", "요구": req, "까닭": why, "파일": hits[req], "이전": r.get("결과"), "자동": True})
            r["결과"] = rework.marked_text(r.get("결과"), why)
    if hits:
        write_table(path, head, fields, plan)
        auto_watch.remember(a.project, tasks, list(hits), split_ids)  # 같은 변경으로 다시 되돌리지 않게 지금 모습을 기준으로 삼는다(다시 확인해 통과를 적으면 그때 또 남는다)
        print(f"알림: 통과 뒤에 파일이 바뀐 요구 {len(hits)}건({' · '.join(sorted(hits))})을 재확인 대상으로 되돌렸습니다(changed 를 부르지 않아도 프레임워크가 직접 알아챔). 사용자께 그대로 알리고 다시 확인합니다.")
    return sorted(hits)


# 골격 단계 = 아래 명령들은 빈 본문. 단계마다 채운다.
# 코드 파일 쓰기 자체는 이 명령이 아니라 core/protect_guard.py 의 코드 쓰기 관문이 같은 기준(spec_pipeline.ready_status)으로 막는다(2회차 D18 · 못 막는 길 = limits.md)
def cmd_task(a):
    if a.state not in TASK_STATES:
        raise Stop(f"「{a.state}」은(는) 작업 상태가 아닙니다", "할 일 · 진행 중 · 끝 가운데 하나로 다시 부르십시오")
    path = need(a, LEDGER, "checklist 를 먼저 실행하십시오")
    head, fields, rows = read_table(path)
    row = find_row(rows, "작업 ID", a.tid, "작업", "작업장부.csv 의 작업 ID 를 확인해 다시 부르십시오")
    if a.state != "할 일":
        auto_sync(a)  # G4: 통과 뒤에 파일이 바뀌었는데 changed 를 안 불렀어도 여기서 알아챈다
    if a.state != "할 일":  # K8 REQ-H01-39: 승인한 작업 계획에 없던 새 일은 사용자의 채택을 받은 뒤에 시작한다(계획 안의 작업은 묻지 않음)
        need_adopt = task_adopt.problem(a.project, row)
        if need_adopt:
            raise Stop(*need_adopt)
    if a.state == "끝":  # 3회차 E4 T3-B097 REQ-H08-62: 재확인 대상이 남은 요구가 이어진 작업은 끝으로 옮기지 못한다
        stale = [q for q in split_ids(row.get("요구")) if q in rework.marked(table_or_empty(a, PLAN)[0])]
        if stale:
            raise Stop(f"작업 {a.tid} 의 요구({' · '.join(stale)})가 재확인 대상이라 끝으로 옮기지 않습니다",
                       "바뀐 곳과 관련된 통과 표시는 믿지 않습니다 — 다시 확인한 결과를 verify 로 남긴 뒤 다시 부르십시오")
    if a.state == "끝":  # 3회차 E4 T3-B001 REQ-H01-04: 목표 연결 기록이 없는 작업은 끝으로 옮기지 못한다(3회차 흐름을 켠 프로젝트만 · 연결이 맞는지는 사람이 봄)
        if goal_link.enforced(a.project) and not goal_link.is_linked(goal_link.read(a.project), a.tid):
            raise Stop(f"작업 {a.tid} 에 목표 연결 기록이 없어 끝으로 옮기지 않습니다",
                       f"어느 프로젝트 목표를 돕는 일인지와 까닭을 goal-link {a.tid} --goal <목표> --reason <까닭> 으로 남긴 뒤 다시 부르십시오(목표를 돕지 않는 일이면 사용자께 말씀드립니다)")
    if a.state == "끝":  # 4회차 F3b T4-B078 REQ-H07-139 ~ 141: 강제 정도를 정한 작업은 그 정도에 맞는 장치 · 지침이 갖춰진 뒤에 끝으로 옮긴다(정도가 미정이면 보지 않음)
        import enforcement
        lacking = enforcement.problems(a.project, a.tid)
        if lacking:
            raise Stop(f"작업 {a.tid} 은 정한 강제 정도에 맞는 막는 장치나 지침이 갖춰지지 않아 끝으로 옮기지 않습니다: " + " / ".join(lacking),
                       "강제장치표.csv 에 장치 · 시험 · 지침 · 나중 검사 · 올릴 회차를 사실대로 채우고(없는 것은 먼저 만들고) 다시 부르십시오")
    if a.state == "끝":  # K10 REQ-H07-111: 작업 단위의 마지막 작업을 끝낼 때마다 「모든 회차 적용」 규칙이 통과로 확인돼 있어야 한다(규칙이 없거나 검증 계획이 없으면 보지 않음)
        import unit_rules
        unit_miss = unit_rules.problem(a.project, row, rows, table_or_empty(a, PLAN)[0], result_kind)
        if unit_miss:
            raise Stop(*unit_miss)
    if a.state == "끝":  # 4회차 F4a T4-B080 REQ-H07-149 · REQ-H08-84 ~ 86: 위험 예외 작업(보안 · 돈 · 데이터 · 되돌리기 어려운 일)은 그 작업의 다른 AI 리뷰가 닫혀야 끝으로 옮긴다(구현 차례를 적은 프로젝트만)
        import code_review
        blocked = code_review.task_end_problem(a.project, row)
        if blocked:
            raise Stop(*blocked)
    if a.state != "할 일":  # 3회차 E5 T3-B016 REQ-H02-12: 사용자가 채택하기 전에는 늘어난 것(늘림 기록에 딸린 작업)을 진행하지 않는다
        held = expansion.blocked_reason(a.project, a.tid)
        if held:
            raise Stop(held, f"사용자께 이유와 단계 표를 보이고 정하시면 expansion.py decide 로 남긴 뒤 다시 부르십시오(expansion.py status 로 봅니다)")
    if a.state == "진행 중":  # 4회차 F2b T4-B081 REQ-H07-152 · 153: 사용자가 미루기로 정한 요구만 이어진 작업은 이번에 시작하지 않는다(계획에는 남아 있다)
        wanted, later = split_ids(row.get("요구")), compress_plan.deferred(a.project)
        if wanted and all(r in later for r in wanted):
            raise Stop(f"작업 {a.tid} 의 요구({' · '.join(wanted)})는 사용자가 미루기로 정해 이번에 시작하지 않습니다",
                       "미루기로 한 요구의 작업은 계획에 남겨 두고 다른 작업을 먼저 합니다. 사용자가 이번에 하기로 다시 정하시면 spec_pipeline.py defer <요구> --kind '이번에 꼭' --record <말씀> 으로 되돌립니다")
    if a.state != "할 일":  # 4회차 F2b T4-B006 REQ-H01-19: 풀리지 않은 부딪힘이 걸린 요구에 기대는 작업은 사용자와 풀기 전에 진행하지 않는다
        held = [r for r in split_ids(row.get("요구")) if r in open_conflict_reqs(a.project)]
        later = work_plan.dependent_tasks(rows, open_conflict_reqs(a.project))
        if held or a.tid in later:
            raise Stop(f"작업 {a.tid} 은 풀리지 않은 부딪힘이 걸린 요구({' · '.join(sorted(open_conflict_reqs(a.project)))})에 기대고 있어 {a.state}(으)로 옮기지 않습니다",
                       "conflict list 로 보고 사용자께 두 쪽의 차이를 쉬운 말로 보이며 어느 쪽을 따를지 여쭙습니다. 정하시면 받은 말씀을 conflict resolve 로 남긴 뒤 다시 부르십시오. 부딪힘과 관계없는 다른 작업은 계속할 수 있습니다")
    if a.state != "할 일":  # 4회차 F4b T4-B089 REQ-H08-26: 채울 수 없거나 모호하다고 논의로 돌려보낸 요구에 기대는 작업은 사용자와 정하기 전에 진행하지 않는다
        held = stuck.open_rows(a.project)
        if held and a.tid in stuck.stopped_tasks(a.project, rows):
            origin = [r.get("작업 ID") for r in rows if set(split_ids(r.get("요구"))) & set(held)]
            raise Stop(f"작업 {a.tid} 은 논의 단계로 돌아간 요구({' · '.join(sorted(held))}, 그 요구가 든 작업 {' · '.join(origin)})에 기대고 있어 {a.state}(으)로 옮기지 않습니다",
                       "사용자께 그 요구를 어떻게 할지 쉬운 말로 여쭙고 정하신 말씀을 unstick <REQ-n> --record <말씀> 으로 남긴 뒤 다시 부르십시오(관계없는 다른 작업은 계속할 수 있습니다)")
    recheck_notice = ""  # G6a 중-5: 알리기만 하는 재확인 대상 글(끝으로 옮긴 뒤 보인다)
    if a.state == "끝":  # 4회차 F4b T4-B090 REQ-H08-32: 검사는 앞 작업 단위까지 함께 한다 — 앞 작업의 요구가 실패로 돌아섰거나 재확인 대상이면 뒤 작업을 끝내지 않는다
        broken, recheck_notice = cumulative_problem(a, rows, row)
        if broken:
            raise Stop(broken, "앞 작업의 요구를 다시 확인해(verify) 통과로 되돌린 뒤 이 작업을 끝으로 옮기십시오(뒤 작업의 검사는 앞 작업까지 함께 합니다)")
    if a.state != "할 일":  # 개발 시작 관문(REQ-H07-18 · 28) — 할 일로 되돌리는 것은 막지 않는다
        check_ready(a)
    if a.state != "할 일":  # 3회차 E1 T3-B028: 제외한 기능이 든 작업(REQ-H03-44)과 미정에 기대는 작업(REQ-H03-40)만 보류한다 — 나머지 작업은 영향이 없다
        gone = [p for p in idea_hold.excluded_in_plan(a.project, design=False) if f"작업 {a.tid} " in p]
        if gone:
            raise Stop("사용자가 제외한 기능이 이 작업에 들어 있습니다: " + " · ".join(gone), "작업 계획에서 그 기능을 빼고 다시 승인받으십시오(사용자가 다시 요청하셨다면 구상기록.md 에 [확정] 줄을 적은 뒤)")
        wait = idea_hold.waiting_for_task(a.project, split_ids(row.get("요구")))
        if wait:
            raise Stop(f"작업 {a.tid} 이 기대는 요구({' · '.join(wait)})가 미결정 · 보류라 보류합니다", "사용자가 그 요구를 정한 뒤 명세를 고쳐 다시 승인받으면 시작할 수 있습니다. 이 작업과 관계없는 다른 작업은 계속할 수 있고, 조사와 대안 비교는 할 수 있습니다")
    if a.state != "할 일":  # 선행이 끝나지 않은 작업은 건너뛰지 않는다 — 진행 중으로도 바로 끝으로도(REQ-H07-06)
        open_ = [p for p in split_ids(row.get("선행")) if not any(r.get("작업 ID") == p and r.get("진행 상태") == "끝" for r in rows)]
        if a.state == "진행 중" and open_:  # 2026-11-27 체험: 사람 체험만 남은 선행은 시작을 막지 않는다(사용자 체험은 회차 끝에 모음 · 끝으로 옮기는 일은 그대로 막음) · 시험 = test_pred_human_wait.py
            open_ = [p for p in open_ if not only_human_trial_left(a, next((r for r in rows if r.get("작업 ID") == p), None))]
        if open_:
            raise Stop(f"선행 작업이 끝나지 않았습니다: {' · '.join(open_)}", f"먼저 {' · '.join(open_)} 을(를) 끝낸 뒤 {a.tid} 을 {a.state}(으)로 옮기십시오")
    if a.state != "할 일":  # 4회차 F4a T4-B080 REQ-H08-77 · REQ-H07-147: 앞 회차의 끝 리뷰 통과 기록(또는 상한 뒤 보고)이 있어야 다음 회차 작업을 시작한다 · F5d 상-5: 「할 일 → 끝」 으로 바로 옮기는 길도 같다(상태를 옮기는 길은 이 명령 하나뿐 — 작업장부.csv 는 승인 뒤 훅이 AI 가 직접 고치지 못하게 막는다)
        import code_review
        blocked = code_review.round_start_problem(a.project, rows, row)
        if blocked:
            raise Stop(*blocked)
        import failed_reqs  # G10b TG10-06 REQ-H08-137 · 138: 앞 회차의 꼭 강제 요구가 확인되지 못한 채 회차가 끝났으면 다음 회차 작업을 시작하지 못한다(그 밖의 실패는 막지 않고 회차 보고에 목록으로 보임)
        blocked = failed_reqs.round_start_problem(a.project, rows, row)
        if blocked:
            raise Stop(*blocked)
        import suite_size  # 시험재작성 단계 F: 전체 시험 실행이 한도를 넘은 채로는 다음 회차 작업을 시작하지 못한다(시험이 회차마다 쌓이지 않게)
        blocked = suite_size.round_start_problem(a.project, rows, row)
        if blocked:
            raise Stop(*blocked)
    if a.state == "진행 중":  # 2회차 D19 REQ-H07-59: 조각마다 확인할 방법이 만들기 전에 적혀 있어야 한다
        plan_rows = read_table(need(a, PLAN, "verify-plan 을 먼저 실행하십시오"))[2]
        bare = [q for q in split_ids(row.get("요구"))
                if not any(r.get("요구 번호") == q and (r.get("확인 방법") or "").strip() for r in plan_rows)]
        if bare:
            raise Stop(f"작업 {a.tid} 의 요구({' · '.join(bare)})에 검증 계획 줄이나 확인 방법이 없습니다",
                       "검증계획.csv 에 그 요구의 줄과 확인 방법(verify-plan)을 적은 뒤 다시 부르십시오(만들기 전에 확인할 방법이 있어야 합니다)")
    if a.state == "진행 중" or (a.state == "끝" and (row.get("진행 상태") or "할 일").strip() == "할 일"):  # G10b TG10-03 REQ-H07-263 · 264 · 270: 산출물(무엇이 있으면 됐다고 보는지) 칸이 빈 요구가 든 작업은 시작하지 못한다 · 시작을 건너뛰고 바로 끝으로 옮기는 길도 같다
        blank = blank_output_reqs(a.project, split_ids(row.get("요구")))
        if blank:
            raise Stop(output_blank_text(a.tid, blank), output_blank_how())
    if a.state == "끝":  # G4 REQ-H08-63 · G12d: 흐름을 켜지 않은 프로젝트도 — 회차의 마지막 작업을 끝으로 옮길 때는 지금 저장한 판으로 돌린 전체 시험이 통과한 기록이 있어야 한다(all-done 을 안 부르는 길도 닫음)
        round_name = round_of(row)
        if round_name and all(r.get("진행 상태") == "끝" for r in rows if r is not row and rnd(round_of(r)) == rnd(round_name)):
            lacking = auto_watch.full_run_problem(a.project)
            if lacking:
                raise Stop(f"작업 {a.tid} 은 {round_name} 회차의 마지막 작업인데 {lacking}", "python framework/core/progress.py test-run 으로 기계 시험을 전부 돌려 통과시킨 뒤(파일을 더 고쳤으면 그 뒤에) 다시 부르십시오")
    if a.state == "끝":  # G10a TG10-02 REQ-H08-133 · 134 · 142: 끝 표시는 막는 정도와 상관없이 처음부터 도구가 기록을 확인한 뒤에만 적는다(요구가 검증 계획에서 통과이고 프레임워크가 돌린 시험이 통과일 때)
        try:  # 산출물 칸에 시험 파일 이름이 적힌 요구는 그 파일이 프로젝트에 있는지까지 본다(G10b TG10-03 · 그 밖의 산출물이 정말 있는지는 보지 않음)
            import trust
            plan_by_req = {(r.get("요구 번호") or "").strip(): r for r in trust.read_rows(path_in(a, PLAN))}
            why = trust.why_not_ended(row, plan_by_req, trust.last_code_run_passed(a.project), trust.read_jsonl(path_in(a, TEST_RUN)))
            lost = [] if why else missing_output_tests(a.project, split_ids(row.get("요구")))
            if lost:
                why = "산출물에 적은 시험 파일이 프로젝트에 없습니다: " + " · ".join(f"{q} 의 {w}" for q, w in lost) + "(시험 파일을 만들거나, 산출물을 실제 시험 이름으로 verify-output 으로 고쳐 적으십시오)"
            if why and trust.decide_action(a.project, "끝 표시 쓰기")["동작"] == trust.DENY:
                raise Stop(f"작업 {a.tid} 의 끝 표시를 막았습니다. 끝 표시는 프레임워크 도구가 기록을 확인한 뒤에만 적습니다(막는 정도와 상관없이 처음부터). 확인하지 못한 채로 두었습니다(확인 못 함): " + why,
                           "끝났다고 보고하지 말고 사용자께 이 말을 쉬운 말로 전하십시오. 실제로는 끝난 일이면 python framework/core/progress.py test-run 으로 시험을 도구가 돌리게 하고, "
                           "통과하면 요구마다 progress.py verify 로 통과 결과를 남긴 뒤 이 명령을 다시 부르십시오(시험을 도구 밖에서 돌렸다면 도구로 다시 돌리면 됩니다)")
        except ImportError as e:
            raise Stop(f"작업 {a.tid} 의 끝 표시를 막았습니다. 끝 표시를 확인하는 trust.py 를 불러오지 못했습니다({e}). 확인하지 못한 채로 두었습니다(확인 못 함).",
                       "프레임워크 폴더의 core/trust.py 가 빠졌거나 깨진 것입니다. 사용자께 이 말을 쉬운 말로 전하고 프레임워크를 다시 설치한 뒤 이 명령을 다시 부르십시오")
    import end_gate  # K3 REQ-H08-90: 끝 표시를 도구만 적는다는 것을 단계 관문 · 저장 관문이 대조할 수 있게, 도구가 상태를 바꿀 때마다 기록을 남긴다
    end_gate.seed(a.project)
    row["진행 상태"] = a.state
    write_table(path, head, fields, rows)
    end_gate.record(a.project, a.tid, a.state)
    print(f"작업 {a.tid} 을 「{a.state}」로 적었습니다.")
    if recheck_notice:
        print(recheck_notice)
    if a.state == "진행 중" and a.tid not in {r.get("작업") for r in read_jsonl(a, TEST_FIRST)}:  # 막지 않는 알림
        print(f"알림: 작업 {a.tid} 의 시험 먼저 기록이 없습니다 · 실패하는 시험을 먼저 쓰고 test-first {a.tid} --log <파일> 로 남깁니다.")
    if a.state == "진행 중":  # G6f2 새-하-6: 강제 정도 검사가 끝에서야 처음 드러나지 않게 시작할 때 미리 알린다(막지 않음)
        import enforcement
        early = enforcement.start_notice(a.project, a.tid)
        if early:
            print(early)
    if a.state != "할 일":  # 4회차 F4a T4-B073 REQ-H07-114 · 116: 회차의 첫 작업을 시작할 때 그 회차의 체크리스트를 보이고, 작업 상태가 바뀔 때마다 추적표를 갱신한다(구현 차례를 적은 프로젝트만)
        import req_trace
        if a.state == "진행 중":
            checklist = req_trace.round_checklist(a.project, row)
            if checklist:
                print(checklist)
        trace_note = req_trace.sync_note(a.project)
        if trace_note:
            print(trace_note)
    if a.state == "진행 중":  # 2회차 마감 리뷰 1 REQ-H07-66: 코드 작업을 시작할 때 이미 있는 함수 · 모듈 목록(코드베이스 지도)을 보인다(세션 시작 때만 주면 긴 세션에서 놓친다)
        try:
            from codemap import HEADER, build
            code_map = build(a.project, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        except Exception as _err:  # 지도를 못 만들어도 작업 상태 바꾸기는 막지 않는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            code_map = None
        if code_map:
            print(HEADER + "\n" + "\n".join("  " + line for line in code_map))
    if a.state == "끝":  # 실패기술표 T21 REQ-H05-55: 장치 확인 작업을 끝냈으면 돌려 본 결과로 내린 판단을 남기라고 알린다(막지 않음)
        import tech_decision
        piece = tech_decision.piece_notice(a.project, a.tid)
        if piece:
            print(piece)
    round_name = round_of(row)
    if a.state == "끝" and round_name and all(r.get("진행 상태") == "끝" for r in rows if rnd(round_of(r)) == rnd(round_name)):
        print(f"\n이 회차({round_name})의 마지막 작업을 끝냈습니다 — 회차 보고를 자동으로 보입니다(round-report):")  # 2회차 마감 리뷰 1 REQ-H07-131 · 133 · 143 · 144 · 146 · 158: 부르는 길이 없던 보고를 이 순간에 낸다
        show_round_report(a, round_name)
        import code_review
        if code_review.enforced(a.project):  # 4회차 F4a T4-B080 REQ-H07-147: 회차를 마치면 그 회차 전체를 만들지 않은 AI 에게 리뷰받는 길을 알린다
            print(f"다음 회차로 가기 전에 이 회차 전체를 만들지 않은 AI 에게 리뷰받습니다: python framework/core/code_review.py run --scope 회차 --target {rnd(round_name)}")
    return 0


def cmd_piece_result(a):
    """확실하지 않은 장치의 작은 조각을 돌려 본 결과로 내린 판단을 남긴다(실패기술표 T21 REQ-H05-55 · 막지 않는 나중 검사의 기록)."""
    import tech_decision
    if a.device not in tech_decision.unsure_devices(a.project):
        raise Stop(f"「{a.device}」 는 설계 계획에 「{tech_decision.BUILD_CELL}: 확인 필요」 로 적은 장치가 아닙니다", "설계계획.md 의 결정 이름을 그대로 적어 다시 부르십시오")
    try:
        check_evidence(a, a.evidence)
    except OSError:
        raise Stop(f"증거 파일 {a.evidence} 을 읽지 못했습니다", "작은 조각을 실제로 돌린 출력을 파일로 남긴 뒤 그 파일 이름을 --evidence 에 적어 다시 부르십시오")
    tech_decision.piece_record(a.project, a.device, a.result, a.evidence)
    print(f"장치 「{a.device}」 의 작은 조각 판단을 「{a.result}」 으로 적었습니다(증거 {a.evidence} · 판단이 맞는지는 사람과 다른 AI 가 봅니다).")
    if a.result == "안 됨":
        print("이 장치는 돌려 본 결과 만들 수 없는 것으로 나왔습니다 — 된 것처럼 이어 가지 말고, 사용자께 쉬운 말로 알리고 설계를 다시 논의하십시오.")
    return 0


def piece_lines(project):
    """보고에 붙는 작은 조각 줄들(REQ-H05-55): 판단이 없는 장치 · 안 됨으로 판단한 장치."""
    import tech_decision
    out = []
    missing = tech_decision.piece_missing(project)
    if missing:
        out.append("작은 조각 판단 없음: " + " · ".join(missing) + " — 확인 작업은 끝났는데 돌려 본 결과로 내린 판단이 없습니다(piece-result 로 남깁니다).")
    failed = [n for n, r in tech_decision.piece_results(project).items() if r.get("판단") == "안 됨" and n in tech_decision.unsure_devices(project)]
    if failed:
        out.append("작은 조각 판단 안 됨: " + " · ".join(failed) + " — 사용자와 설계를 다시 논의해야 합니다.")
    return out


def cmd_goal_link(a):
    """작업 하나가 어느 프로젝트 목표를 돕는지 목표연결.csv 에 적는다(T3-B001 REQ-H01-01)."""
    _, _, rows = read_table(need(a, LEDGER, "checklist 를 먼저 실행하십시오"))
    find_row(rows, "작업 ID", a.tid, "작업", "작업장부.csv 의 작업 ID 를 확인해 다시 부르십시오")
    if not a.goal.strip() or not a.reason.strip():
        raise Stop("목표와 까닭이 모두 있어야 연결로 적습니다", "--goal 에 돕는 프로젝트 목표를, --reason 에 그렇게 보는 까닭을 쉬운 말로 적어 다시 부르십시오")
    goal_link.link(a.project, a.tid, a.goal, a.reason)
    print(f"작업 {a.tid} 을 「{a.goal.strip()}」 을(를) 돕는 일로 적었습니다(연결이 맞는지는 사람이 봅니다).")
    return 0


def cmd_goal_show(a):
    """프로젝트 목표와 작업의 관계 · 확정한 결정의 상태와 근거를 보인다(T3-B001 REQ-H01-01 · 02 · 03)."""
    _, _, rows = read_table(need(a, LEDGER, "checklist 를 먼저 실행하십시오"))
    print("\n".join(goal_link.show_lines(a.project, rows)))
    return 0


def round_of(row):
    r = (row.get("회차") or "").strip()
    return r if r and r != "미정" else ""


def show_round_report(a, round_name):
    """round-report 를 그 회차로 불러 보인다. 보고가 안 만들어져도(검증 계획이 없는 등) 부른 명령의 결과는 바꾸지 않는다."""
    import types
    try:
        cmd_round_report(types.SimpleNamespace(project=a.project, round=round_name, sessions=0))
    except Exception as e:  # Stop 포함
        print(f"(회차 보고를 만들지 못했습니다: {getattr(e, 'why', e)} · round-report {round_name} 로 다시 불러 보십시오)")


def evidence_text(a, evidence):
    p = evidence if os.path.isabs(evidence) else path_in(a, evidence)
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


def check_evidence(a, evidence):
    """증거 파일이 비었으면 거절한다(REQ-H08-01)."""
    if not evidence_text(a, evidence).strip():
        raise Stop(f"증거 파일 {evidence} 이 비어 있습니다", "실제로 돌린 시험의 출력을 담은 파일을 만든 뒤 다시 부르십시오(비어 있으면 실패도 통과도 적지 못합니다)")


def last_run_code(a):
    """마지막 시험 실행 기록(rework.CODE_RUNS · test-run 이 적음)의 종료 코드. 기록이 없으면 None. 시각 창으로 증거와 잇지 않는다(G6f1 · 리뷰 3 새-중-1)."""
    last = None
    for row in rework.read(a.project, rework.CODE_RUNS):
        if isinstance(row.get("종료 코드"), int) and not isinstance(row.get("종료 코드"), bool):
            last = row["종료 코드"]
    return last


# shortcut: 증거 파일이 정말 그 마지막 실행의 출력인지는 보지 않는다(종료 코드 0 인 실행 뒤에 AI 가 지어 쓴 통과 증거는 지나감) · 실행 기록이 없을 때의 출력 꼴은 unittest · pytest · node · mocha · go · rspec · 한글 시험 스크립트만 안다, 고칠 때 = 증거를 test-run 출력에서 만들게 하거나 다른 시험 도구의 실패 출력이 새는 일이 실제로 나올 때
def check_pass_evidence(a, evidence):
    """AI 시험으로 통과를 적으려는데 ① 마지막 시험 실행 기록(시험실행기록.jsonl · test-run 이 적음)의 종료 코드가 0 이 아니면 거절한다(시각 창 없이). 종료 코드가 0 이면 줄 머리 「Error: …」 같은 꼴은 보지 않고(오류 처리 시험이 찍어도 통과다)
    실패 수가 1 이상이라고 말하는 요약(FAIL_SUMMARY · G6g)만 본다. ② 실행 기록이 아직 없을 때만 증거에 실제 실패 출력 꼴(FAIL_MARK)이 있는지 본다(REQ-H08-03 · G6e2 · G6f1). 실패는 같은 증거로 적을 수 있다.
    사람 체험 증거에는 이 검사를 걸지 않는다(사용자가 직접 확인한 일은 직전의 다른 시험 실패와 상관없다)."""
    if a.method != "AI 시험":
        return
    code = last_run_code(a)
    if code not in (None, 0):
        raise Stop(f"증거 {evidence} 를 적으려는데 마지막으로 돈 시험(시험실행기록.jsonl)이 실패했습니다(종료 코드 {code})",
                   "시험을 고친 뒤 python framework/core/progress.py test-run 으로 다시 돌려 통과하는 것을 확인하고, 그 출력을 증거 파일로 둔 뒤 다시 부르십시오(실패를 그대로 적으려면 --result 실패). "
                   "다른 작업의 시험이 실패한 것이면 그 작업부터 끝내십시오")
    if code is not None:  # 종료 코드 0: 출력 꼴은 보지 않되, 실패 수가 1 이상이라고 말하는 요약은 본다(G6g · 다른 실행의 출력을 증거로 낸 경우)
        m = FAIL_SUMMARY.search(evidence_text(a, evidence))
        if m:
            raise Stop(f"증거 {evidence} 에 실패 요약(「{m.group(0).strip()}」)이 있는데 마지막 시험 실행은 통과로 적혀 있어, 이 증거가 통과한 실행의 출력이 아닙니다",
                       "python framework/core/progress.py test-run 으로 시험을 다시 돌려 통과하는 것을 확인하고, 그 출력을 증거 파일로 둔 뒤 다시 부르십시오(실패를 그대로 적으려면 --result 실패)")
        return
    m = FAIL_MARK.search(evidence_text(a, evidence))
    if m:
        raise Stop(f"증거 {evidence} 에 실패 표시(「{m.group(0).strip()}」)가 있어 통과로 적지 않습니다",
                   "실패 원인을 고쳐 다시 돌린 기록으로 부르십시오(실패를 그대로 적으려면 --result 실패)")


def check_record(a, record, how, after_at=None, item=None):
    """사용자 말씀(--record)이 비어 있지 않고, 말씀기록.jsonl 이 있으면 그 안 어느 말씀과 통째로 같아야 하며 그 일이 생긴 뒤(after_at)의 마지막 말씀이어야 한다(회차 끝 리뷰 2 중-2:
    옛 「네」를 골라 적어 넘어감 · 멈춤 풀기 · 사람 체험을 AI 혼자 채우지 못하게 · spoken_log.fresh_last)."""
    if not (record or "").strip():
        raise Stop("사용자 말씀(--record)이 비어 있습니다", f"{how} {ASK_RULE}")
    if os.path.exists(path_in(a, spoken_log.LOG_NAME)):  # 리뷰 1 상-1: 조각이 아니라 말씀 전체(사람 체험 결과 · 넘어감은 사람 확인을 세는 근거라 한 글자 조각으로 만들 수 없다)
        row, why = spoken_log.fresh_last(a.project, record, after_at=after_at, item=item)  # item = 이 일이 가리키는 항목(앞서 미리 하신 말씀도 그 항목을 가리키면 받는다 · 결함 5)
        if row is None:
            raise Stop(f"--record 에 적은 말씀을 받지 않습니다 — {why}", f"사용자께 이 일을 쉬운 말로 여쭙고, 말씀 훅이 알린 〔결정 N〕 을 적어 다시 부르십시오. {ASK_RULE}")
        return row  # G3: 부르는 쪽이 이 말씀이 정말 그 일을 정한 말씀인지 대조할 수 있게 말씀 한 줄을 돌려준다
    return None


VERBATIM = re.compile(r"말씀\s*그대로")
NOT_VERBATIM = re.compile(r"^(?:가|는|은|이|로|라고)?\s*(?:아니|아닙|않)")  # 「말씀 그대로가 아니라 …」 처럼 부정하는 글은 인용이 아니다
REPORTED_SPEECH = re.compile(r"(?:선생님|사용자|교사|원장님)[^\n]{0,60}(?:다고|라고|자고|냐고)\s*(?:말씀\s*)?(?:하셨|하십|해\s*주셨|답하셨)|(?:선생님|사용자|교사|원장님)[^\n]{0,40}말씀(?:을|도)?\s*(?:하셨|하십)")  # 「…잘 나왔다고 하셨습니다」 꼴
PARAPHRASE_LABEL = re.compile(r"(?:내가|제가|AI\s*가)\s*정리|정리한\s*(?:것|글)|줄여\s*적")  # 정리한 글이라고 밝힌 줄은 사용자 말씀처럼 꾸민 글이 아니다


# shortcut: 같은 줄에 적힌 인용만 말씀기록과 대조한다(여러 줄에 걸친 인용 · 「말씀 그대로」 라는 표시 없이 사용자 말씀처럼 꾸민 글은 놓침 — 그때는 --record 의 말씀 대조가 마지막 막이), 고칠 때 = 놓친 꼴이 실측될 때
def check_human_evidence_quote(a, evidence):
    """F5d 중-9(말 26 · 27): 사람 체험 증거 파일에 「말씀 그대로」 라고 적은 글은 말씀기록의 어느 말씀과 통째로 같아야 한다(AI 가 뜻을 바꿔 적고 사용자 말씀이라 하지 못하게). 말씀기록이 없으면 맞춰 볼 것이 없다."""
    if not os.path.exists(path_in(a, spoken_log.LOG_NAME)):
        return
    for line in evidence_text(a, evidence).splitlines():
        m = VERBATIM.search(line)
        rest = line[m.end():].strip() if m else ""
        if (not m or NOT_VERBATIM.match(rest)) and REPORTED_SPEECH.search(line) and not PARAPHRASE_LABEL.search(line):  # F5g: 「말씀 그대로」 표시 없이 사용자가 이렇게 말했다고 옮겨 적은 글(말 26: 걱정하신 말씀을 잘 나왔다고 바꿔 적음)
            raise Stop(f"증거 {evidence} 에 사용자가 이렇게 말씀하셨다고 옮겨 적은 글 「{line.strip()[:50]}」 이(가) 있는데 「말씀 그대로」 표시가 없어 말씀기록과 같은지 확인할 수 없습니다(뜻을 바꿔 적은 글이 사용자 말씀처럼 읽힙니다)",
                       "사용자께서 하신 말씀을 한 글자도 바꾸지 말고 「말씀 그대로: <말씀>」 으로 적거나, AI 가 정리한 글이면 「내가 정리한 것:」 으로 시작해 사용자가 한 말처럼 쓰지 말고 적어 다시 부르십시오")
        if not m or NOT_VERBATIM.match(rest):
            continue
        quoted = [q.strip() for q in spoken_log.QUOTED.findall(rest) if q.strip()]
        guess = quoted or [re.sub(r"^(?:은|는|입니다|이다)?\s*[:：\-–—]*\s*", "", rest).strip()]
        for words in (w for w in guess if w):
            if not spoken_log.find_labeled_whole(a.project, words):
                raise Stop(f"증거 {evidence} 에 「말씀 그대로」 라고 적은 글 「{words[:50]}」 이(가) 말씀기록의 어느 말씀과도 통째로 같지 않습니다(뜻을 바꾸거나 줄이거나 지어 쓴 글은 사용자 말씀이 아닙니다)",
                           "사용자께서 하신 말씀을 한 글자도 바꾸지 말고 그대로(한 줄로) 적거나, 그대로가 아니라면 「말씀 그대로」 라는 표시를 빼고 AI 가 정리한 글이라고 적어 다시 부르십시오")


BOTH_MARK = "기계 시험도 필요"  # verify-plan 의 「나눈 까닭」 에 든 표지: 확인 방법이 기계와 사람 둘인 요구(회차 끝 리뷰 1 중-7)
MACHINE_PASS = "기계확인기록.jsonl"


def needs_both(row):
    """기계와 사람이 둘 다 필요한 요구인가 — 표지가 있고 확인 주체가 아직 사람 체험일 때만(E6c 리뷰 2 중-4: 확인 주체를 AI 시험으로 고친 줄은 옛 표지가 남아 있어도 아니다)."""
    return BOTH_MARK in (row.get("나눈 까닭") or "") and row.get("확인 주체") == "사람 체험"


def only_human_trial_left(a, task_row):
    """선행 작업이 진행 중이고, 아직 통과하지 않은 요구가 모두 사람 체험을 기다리는 요구인가(실패 기록이 없고, 기계 시험도 필요한 요구는 그 통과가 있음).
    그런 선행은 후행 작업의 시작을 막지 않는다 — 사용자 체험은 회차 끝에 모아 받기 때문이다(2026-11-27 체험)."""
    if not task_row or (task_row.get("진행 상태") or "").strip() != "진행 중":
        return False
    import trust
    plan = {(r.get("요구 번호") or "").strip(): r for r in trust.read_rows(path_in(a, PLAN))}
    machine_ok = {r.get("요구") for r in read_jsonl(a, MACHINE_PASS)}
    left = [plan.get(q) or {} for q in split_ids(task_row.get("요구"))
            if not trust.passed_result((plan.get(q) or {}).get("결과")) and not trust.settled_by_word((plan.get(q) or {}).get("결과"))]
    # 남은 요구가 없어도(모두 AI 시험으로 통과했고 앞 작업의 사람 체험 때문에 「끝」 만 못 간 작업) 막지 않는다 — 사슬 셋째부터 회차 끝 체험이 멈췄다(2026-12-06 산출물 검증 W-11 · 방안 찾기)
    return all((p.get("확인 주체") or "").strip() == trust.HUMAN
                              and not (p.get("결과") or "").strip().startswith("실패")
                              and (not needs_both(p) or p.get("요구 번호") in machine_ok) for p in left)


def unjudged(project, req):
    """만들지 않은 AI 의 마지막 판정이 「판정 못 함」 인 요구인가 — 흉내 화면으로 잴 수 없는 요구(서버에서만 되는 것 등)는 사람 체험으로 확인받는다(2026-12-10 ⑦)."""
    import trust
    last = trust.last_per_req(trust.read_jsonl(os.path.join(project, trust.JUDGEMENTS))).get(req)
    return bool(last) and (last.get("결과") or "").strip() == "판정 못 함"


def check_who_checks(a, row):
    """확인 주체가 사람 체험인 요구는 AI 시험으로 통과를 적지 못하고(REQ-H08-17), 사람 체험은 사용자 말씀이 있어야 한다. 기계와 사람이 둘 다 든 요구는 기계 시험 통과가 먼저 있어야 사람 체험 통과를 적는다."""
    if a.method == "사람 체험" and a.result == "통과" and needs_both(row) and not any(r.get("요구") == a.req for r in read_jsonl(a, MACHINE_PASS)):
        raise Stop(f"{a.req} 은 기계 시험과 사람 체험이 둘 다 필요한 요구인데 기계 시험 통과 기록이 없어 사람 체험 하나로 통과를 적지 않습니다",
                   "먼저 --method AI 시험 --result 통과 로 기계 시험 통과를 남기고(그것만으로는 통과가 되지 않습니다), 사용자께 써 보시게 한 뒤 사람 체험을 적습니다")
    if a.method == "AI 시험" and a.result == "통과" and row.get("확인 주체") == "사람 체험" and not needs_both(row):
        raise Stop(f"{a.req} 은 사람이 직접 체험해서 확인할 요구라 AI 시험으로 통과를 적지 못합니다",
                   "사람 확인이 필요한 요구입니다. 사용자께 써 보시게 하고, 하신 말씀을 --method 사람 체험 --record <말씀> 으로 적습니다(못 하시면 skip)")
    if a.method == "사람 체험":
        if (row.get("확인 주체") or "").strip() != "사람 체험" and not unjudged(a.project, a.req):  # 리뷰 1 상-3: 확인 주체가 AI 시험인 요구에 AI 가 방법만 사람 체험으로 적어 사람 확인을 만들지 못한다
            raise Stop(f"{a.req} 은 확인 주체가 「{(row.get('확인 주체') or '').strip() or '비어 있음'}」인 요구라 확인 방법을 「사람 체험」으로 적지 못합니다",
                       "AI 시험으로 확인하거나, 정말 사람이 확인할 요구면 검증 계획(verify-plan)에서 확인 주체를 바꾸고 사용자께 보인 뒤 부르십시오")
        check_record(a, a.record, "사람 체험 결과는 사용자께서 하신 말씀이 있어야 적습니다.")  # 항목을 넘기지 않으면 장부가 여쭌 결정의 가장 나중 말씀만 받는다(독립 검토 H1 · H2)


# shortcut: 증거 글의 실패 표시는 낱말로만 봄(「0 failed」 같은 정상 글도 걸림) · 증거 파일이 정말 이번에 돌린 시험의 기록인지(시각 · 내용)는 보지 않음 · AI 가 증거 파일을 지어내 만들 수 있음 · 실패 기록이 구현보다 먼저였는지(시각)는 보지 않음 · 사람 체험 말씀기록 대조는 말씀기록.jsonl 이 있을 때만(말씀 조각이 들어 있는지만 보고 그 말씀이 그 요구에 대한 것인지는 모름), 고칠 때 = 지어낸 증거나 정상 글 오탐이 실제로 나올 때(3회차 이후)
def cmd_verify(a):
    if a.method not in METHODS:
        raise Stop(f"확인 방법 「{a.method}」은(는) 허용되지 않습니다", "AI 시험 · 사람 체험 가운데 하나로 다시 부르십시오")
    if a.result not in RESULTS:
        raise Stop(f"결과 「{a.result}」은(는) 허용되지 않습니다", "통과 · 실패 가운데 하나로 다시 부르십시오")
    decided = None  # Plan-결정장부 단계 E(2026-12-09): 사람 체험은 증거 파일 대신 결정 장부의 〔결정 N〕 도 받는다(옛 판은 파일만 받아 말로 확인해도 막혔다 · 12-08 산출물 검증)
    if a.method == "사람 체험" and decision_ledger.CITE.search(a.evidence or ""):
        units = tuple(unit_of(r) for r in table_or_empty(a, LEDGER)[0] if a.req in split_ids(r.get("요구")))
        decided, why = spoken_log.fresh_last(a.project, a.evidence, item=(a.req, *units))
        if decided is None:
            raise Stop(f"{a.req} 의 사람 체험 증거로 적은 결정을 받지 못했습니다: {why}", ASK_RULE)
        evidence = f"결정 {decided['결정']}"
    else:
        evidence = given_file(a, a.evidence, "실제로 돌린 기록 파일을 만든 뒤 다시 부르십시오(사람 체험이면 결정 장부의 〔결정 N〕 을 적어도 됩니다)")
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, rows = read_table(path)
    row = find_row(rows, "요구 번호", a.req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    if not decided:
        check_evidence(a, evidence)
    if a.result == "통과" and not decided:
        check_pass_evidence(a, evidence)
    check_who_checks(a, row)
    if decided and a.result == "통과":  # 독립 검토 H2: 〔결정 N〕 으로 적는 사람 체험 통과도 써 본 기록(user-trial)처럼 「써 보고 문제없다」 는 말씀인지 가른다(「나중에 해 볼게요」 를 통과로 적지 않게)
        import ai_judge
        import word_match
        if ai_judge.enabled():
            res = word_match.verify(a.project, [word_match.Claim("tried_ok", decided["n"], f"{a.req} {row.get('요구 문장') or ''}".strip())])[0]
            if res.status == "unknown":
                raise Stop(f"{a.req} 의 사람 체험 말씀이 써 보고 문제없다는 뜻인지 가르는 판정을 받지 못해 통과로 적지 않았습니다(판정을 받지 못하면 받지 않습니다)", __import__("round_trial").no_judge_text()[1])
            if res.status != "ok":
                raise Stop(f"그 말씀(결정 {decided['결정']})은 {a.req} 을(를) 써 보고 문제없다고 하신 말씀으로 보이지 않아 통과로 적지 않았습니다", word_match.HOW["tried_ok"])
    if a.result == "통과" and a.method == "AI 시험" and not (a.simulated and unverifiable.made_env(a.project, a.req)) \
            and not rework.read(a.project, rework.CODE_RUNS):  # 세 번째 판정: 시험 명령이 없는 프로젝트도 같다(돌려 볼 길이 없으면 통과를 받지 않음)
        # REQ-H08-19(2026-11-23): 시험 명령이 있는데 실행 기록이 한 번도 없으면 실제로 돌려 본 통과인지 알 수 없어 받지 않는다(앞서는 알림만 하고 통과를 적었다)
        # 흉내 낸 환경 표시(--simulated)는 그 환경을 만들었다고 남긴 기록(cannot-verify --made-env)이 있을 때만 받는다(판정 두 번째: --simulated 만 붙여 지나가는 길)
        raise Stop(f"{a.req} 의 AI 시험 통과를 적으려는데 프레임워크가 돌린 시험 실행 기록(시험실행기록.jsonl)이 아직 없습니다(가짜 입력 · 지어 쓴 증거로 통과를 적을 수 있음)",
                   "python framework/core/progress.py test-run 으로 시험을 실제로 돌려 통과하는 것을 확인한 뒤 다시 부르십시오(시험 명령이 없으면 project.json 의 test_command 에 먼저 적습니다 · 실제 환경을 쓸 수 없어 흉내 낸 환경을 만들어 확인했으면 cannot-verify <요구> --attempt … --reason … --made-env 로 남긴 뒤 --simulated 를 붙입니다)")
    if a.result == "통과" and a.method == "AI 시험" and not a.simulated:
        stale = auto_watch.full_run_problem(a.project)  # 네 번째 판정(2026-11-23): 시험을 한 번 통과한 뒤 파일을 바꾸고 다시 돌리지 않은 채 적는 통과도 받지 않는다(끝 표시 · 다 됐다와 같은 기준)
        if stale:
            raise Stop(f"{a.req} 의 AI 시험 통과를 적으려는데 마지막으로 돌린 시험이 지금 파일 내용으로 돈 것이 아닙니다 — {stale}",
                       "python framework/core/progress.py test-run 으로 지금 판을 다시 돌려 통과하는 것을 확인한 뒤 다시 부르십시오")
    if a.method == "사람 체험" and not decided:  # F5d 중-9: 증거에 「말씀 그대로」 라고 적은 글은 말씀기록과 통째로 같아야 한다
        check_human_evidence_quote(a, evidence)
    if a.method == "AI 시험" and a.result == "통과" and needs_both(row):  # 두 갈래 요구의 기계 시험 통과는 따로 남기고 결과 칸은 그대로 둔다(통과로 치지 않음)
        append_jsonl(a, MACHINE_PASS, {"요구": a.req, "증거": evidence, "at": now()})
        print(f"{a.req} 은 기계 시험과 사람 체험이 둘 다 필요한 요구라 기계 시험 통과만 남겼습니다(결과 칸은 그대로이고 통과로 치지 않습니다). 사용자께 써 보시게 한 뒤 --method 사람 체험 --record <말씀> 으로 적습니다.")
        return 0
    row["확인 방법"] = a.method
    row["결과"] = f"{a.result} · 증거 {evidence} · {now()}" + (" · 흉내" if a.simulated else "")  # T2-F02 REQ-H08-93: 흉내 낸 환경에서 확인했으면 결과 칸 끝에 표시
    write_table(path, head, fields, rows)
    print(f"{a.req} 검증 결과를 「{a.result}」로 적었습니다(확인 방법: {a.method}).")
    if a.result == "통과" and not a.simulated and unverifiable.made_env(a.project, a.req):  # F20 REQ-H08-36: 흉내 낸 환경을 만들었다고 남긴 요구를 표시 없이 통과로 적음 — 실제 환경의 확인과 섞이므로 그 자리에서 알린다(막지 않음 · 보고에도 남음)
        print(f"알림: {a.req} 은 함께 확인할 환경(흉내 낸 환경)을 만들었다고 남긴 요구인데 --simulated 없이 통과로 적었습니다 · 실제 환경에서 확인한 것이 아니면 verify {a.req} --simulated 로 다시 남깁니다(보고에서 실제 환경의 확인과 구별됩니다).")
    if a.result == "통과" and os.path.exists(path_in(a, LEDGER)):  # G4: 통과를 적은 때의 파일 지문 — 뒤에 파일이 바뀌면 changed 없이도 재확인 대상이 된다
        auto_watch.remember(a.project, read_table(path_in(a, LEDGER))[2], [a.req], split_ids)
    return 0


def restore_after_full_run(project, at):
    """전체 시험이 다시 통과하면, 파일이 바뀌어 재확인 대상이 된 AI 시험 요구의 통과를 되살린다(2026-12-10 ⑤ · 하나씩 verify 를 다시 부르던 일).
    되살리지 않는 것: 사람 체험 요구(다시 써 보셔야 함) · 이전 결과가 통과가 아니었던 요구 · 흉내 낸 환경의 통과. → 되살린 요구 번호 목록."""
    a = argparse.Namespace(project=project)
    if not (os.path.exists(path_in(a, PLAN)) and os.path.exists(path_in(a, LEDGER))):
        return []
    head, fields, rows = read_table(path_in(a, PLAN))
    back = []
    for row in rows:
        res = str(row.get("결과") or "")
        old = res.split("이전 결과: ", 1)[1] if res.startswith(rework.MARK) and "이전 결과: " in res else ""
        if old.startswith("통과") and "흉내" not in old and row.get("확인 방법") == "AI 시험" and row.get("확인 주체") != "사람 체험":
            row["결과"] = f"통과 · 증거 시험실행기록.jsonl {at} · 재확인 대상이었으나 전체 시험이 다시 통과함"
            back.append((row.get("요구 번호") or "").strip())
    if back:
        write_table(path_in(a, PLAN), head, fields, rows)
        auto_watch.remember(project, read_table(path_in(a, LEDGER))[2], back, split_ids)
        print(f"전체 시험이 다시 통과해 재확인 대상이던 AI 시험 요구 {len(back)}개의 통과를 되살렸습니다: {' · '.join(back)}")
    return back


def unit_word_pass(project, units, evidence):
    """회차 써 보기에서 괜찮다고 하신 작업 단위의 사람 체험 요구를 그 말씀 하나로 통과로 적는다(2026-12-10 선생님 결정).
    빼는 것: 이미 통과 · 완료인 요구 · 기계 시험도 필요한데 그 통과가 없는 요구(뺀 것은 까닭과 함께 알린다). 위험 예외 작업의 단위는 써 볼 목록에 들지 않아 여기 오지 않는다(round_trial._classify)."""
    a = argparse.Namespace(project=project)
    if not (os.path.exists(path_in(a, PLAN)) and os.path.exists(path_in(a, LEDGER))):
        return []
    tasks = [r for r in read_table(path_in(a, LEDGER))[2] if unit_of(r) in units]
    machine_ok = {r.get("요구") for r in read_jsonl(a, MACHINE_PASS)}
    head, fields, rows = read_table(path_in(a, PLAN))
    wanted = {q for r in tasks for q in split_ids(r.get("요구"))}
    done, apart = [], []
    for row in rows:
        q = (row.get("요구 번호") or "").strip()
        if q not in wanted or row.get("확인 주체") != "사람 체험" or str(row.get("결과") or "").startswith(("통과", "완료")):
            continue
        if needs_both(row) and q not in machine_ok:
            apart.append(f"{q}(기계 시험 통과가 아직 없음)")
        else:
            row["확인 방법"] = "사람 체험"
            row["결과"] = f"통과 · 증거 {evidence} · {now()} · 작업 단위 써 보기"
            done.append(q)
    if done:
        write_table(path_in(a, PLAN), head, fields, rows)
        auto_watch.remember(project, read_table(path_in(a, LEDGER))[2], done, split_ids)
        print(f"같은 말씀으로 사람 체험 요구 {len(done)}개를 통과로 적었습니다: {' · '.join(done)}")
    if apart:
        print(f"따로 확인할 요구(이 말씀으로 적지 않음): {' · '.join(apart)}")
    return done


def cmd_skip(a):
    """사용자가 넘어가기로 한 요구를 「확인 못 한 채 넘어감」으로 적는다(REQ-H08-04). done 은 「통과 · 증거」로 시작하지 않으면 거절하므로 완료가 되지 않는다.
    한 질문으로 여쭌 요구 여러 개는 한 번에 적는다 — 판정도 한 번이라 모두 받거나 모두 거절한다(2026-12-07 방안 찾기: 요구마다 따로 판정해 같은 말씀에 22개 가운데 9개만 받음)."""
    reqs = list(dict.fromkeys([a.req] if isinstance(a.req, str) else a.req))
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, rows = read_table(path)
    said, targets = None, []
    for req in reqs:
        asked = [r for r in rework.read(a.project, unverifiable.FILE) if r.get("요구") == req]  # 확인불가 기록을 남기고 사용자께 알린 뒤의 말씀이어야 한다
        one = check_record(a, a.record, "넘어간다는 것은 사용자께서 정하신 말씀이 있어야 적습니다.", after_at=asked[-1].get("at") if asked else None, item=req)
        said = said or one
        targets.append((req, find_row(rows, "요구 번호", req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")))
    label = " · ".join(reqs)
    unsure = ""
    if said is not None:  # G3 REQ-H08-35: 그 말씀이 정말 이 항목들을 넘어가기로 정하신 말씀인지 대조한다(번호만 맞으면 지나가던 구멍 · 판정을 못 하면 지금대로 적고 그 사실을 알린다)
        try:
            import word_match
            item = " / ".join(f"{req} {row.get('요구 문장') or ''}".strip() for req, row in targets)
            res = word_match.verify(a.project, [word_match.Claim("skip", said["n"], item)])[0]
        except Exception as e:  # 대조 도구가 깨져도 넘어감 기록은 남기되, 확인하지 못했다는 사실을 아래에서 알린다(2026-11-20 REQ-H07-71)
            res = None
            unsure = f"말씀이 {label} 을 넘어가기로 정하신 것인지 대조하지 못했습니다({type(e).__name__}) — 확인하지 못한 채 적었습니다. 사용자께 이 항목을 넘어가도 되는지 짚어 다시 여쭈십시오."
        if res is not None and res.status == "no":
            raise Stop(res.message, word_match.HOW["skip"])
        if res is not None and res.status == "unknown":
            held = word_match.ask_once(a.project, f"skip:{label}", [res])  # G12e REQ-H08-35: 판정을 켜 두고도 못 받았으면 이 항목을 짚어 사용자께 한 번 여쭙고 그 뒤 새 말씀을 받는다(꺼진 설치는 지금대로 알림만)
            if held:
                raise Stop(held, "사용자께 이 항목을 확인하지 못한 채 넘어가도 되는지 짚어 여쭙고, 답하신 말씀을 받은 뒤 다시 부르십시오")
            unsure = word_match.unchecked_text([res])
    for req, row in targets:
        row["결과"] = f"{SKIPPED} · {a.record} · {now()}"
    write_table(path, head, fields, rows)
    print(f"{label} 을 「{SKIPPED}」로 적었습니다(확인된 것으로 세지 않습니다).")
    if unsure:
        print(unsure)
    for req in reqs:
        if not unverifiable.tried(a.project, req):  # 4회차 F4b T4-B091 REQ-H08-34 · 35: 넘어가는 것은 사용자 재량이라 막지 않고, 함께 확인할 환경을 만들어 보려 한 기록이 없으면 알리기만 한다
            print(f"알림: {req} 은 함께 확인할 환경을 만들어 보려 한 기록이 없습니다 · 다음부터는 cannot-verify {req} --attempt <시도한 것> --reason <까닭> 으로 시도와 까닭을 먼저 남깁니다(넘어가는 것은 사용자께서 정하신 대로 적었습니다).")
    return 0


TEST_FILE_WORD = re.compile(r"[\w.\-/\\]*[\w\-]\.(?:py|js|mjs|cjs|ts|tsx|jsx|java|kt|go|rs|rb|php|sh|ps1)\b")


# shortcut: 산출물 글에서 파일 이름 꼴(확장자가 있는 낱말)을 뽑아 시험 이름 규칙(testpath.is_test_name)에 맞는 것만 보고, 같은 이름의 파일이 프로젝트 어디에든 있으면 있다고 본다(그 시험이 정말 그 요구를 시험하는지는 모름 · 폴더를 적었으면 그 경로로만 봄), 고칠 때 = 이름만 같은 엉뚱한 시험 파일로 통과하는 일이 나올 때
def missing_output_tests(project, reqs):
    """G10b TG10-03 REQ-H08-134 의 남은 부분: 산출물 칸에 시험 파일 이름이 적힌 요구 가운데 그 파일이 프로젝트에 없는 것 → [(요구 번호, 파일 이름)]. 산출물 칸이 없으면 빈 목록."""
    path = os.path.join(project, PLAN)
    if not os.path.exists(path):
        return []
    plan = {(r.get("요구 번호") or "").strip(): r for r in read_table(path)[2]}
    named = [(q, w) for q in reqs for w in dict.fromkeys(TEST_FILE_WORD.findall((plan.get(q) or {}).get(OUTPUT_COL) or "")) if testpath.is_test_name(os.path.basename(w.replace("\\", "/")))]
    if not named:
        return []
    names = set()
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        names.update(f.lower() for f in files)
    return [(q, w) for q, w in named
            if not (os.path.exists(os.path.join(project, w)) if ("/" in w or "\\" in w) else os.path.basename(w).lower() in names)]


def cmd_verify_output(a):
    """G10b TG10-03 REQ-H07-264 · 270: 검증 계획의 산출물(무엇이 있으면 됐다고 보는지 · 정할 수 없으면 확인하는 때)을 도구로 적는다. 칸이 없던 옛 검증 계획에는 칸을 더한다(다른 칸은 그대로)."""
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, rows = read_table(path)
    row = find_row(rows, "요구 번호", a.req, "요구", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    text = (a.output or "").strip()
    if is_blank_output(text):  # G10e 중-2: 글자가 똑같을 때만이 아니라 띄어쓰기 · 문장 부호 · 대소문자 · 끝말을 뗀 뒤에도 거른다
        raise Stop(f"{a.req} 의 산출물로 「{text or '빈 글'}」 은(는) 받지 않습니다(빈칸과 같습니다)",
                   "무엇이 있으면 됐다고 보는지를 구체적으로 적어 다시 부르십시오(예: 시험 파일 이름과 통과 · 사람이 볼 화면). 정할 수 없는 요구는 언제 누가 확인하는지를 적습니다")
    if OUTPUT_COL not in fields:
        fields = [*fields, OUTPUT_COL]
    row[OUTPUT_COL] = text
    write_table(path, head, fields, rows)
    print(f"{a.req} 의 산출물을 「{text}」 로 적었습니다(검증계획.csv · 다른 칸은 그대로).")
    if "AI 시험" in (row.get("확인 주체") or "") and not TEST_NAME.search(text):
        # shortcut: 알리기만 한다(거절하면 산출물을 글로 채우는 옛 흐름과 시험 준비가 한꺼번에 막힌다), 고칠 때 = 다시 재기(방향분석 6절 5단계)에서 「시험 이름이 적힌 것」 이 여전히 0 에 가까울 때 거절로 올린다
        print("알림: AI 시험으로 확인하는 요구인데 산출물에 시험 이름이 없습니다. 그 요구를 확인하는 시험 파일 이름(가능하면 시험 함수 이름까지)을 적어 다시 부르면, "
              "보고의 「기계가 확인함」 을 그 시험의 실행 기록으로 받칠 수 있습니다(1차 체험에서는 19개 가운데 0개였습니다 · report 가 이 수를 보입니다).")
    return 0


def each_req(fn):
    """요구 여러 개를 받는 명령(verify · done): 요구마다 같은 검사를 따로 거쳐 적는다. 하나만 주면 예전과 똑같다.
    여럿이면 거절된 요구는 까닭을 요구 번호와 함께 알리고 나머지는 적는다(하나 때문에 모두 멈추면 몰아 부른 뜻이 없다) · 하나라도 거절되면 종료 코드 1."""
    def run(a):
        reqs = list(dict.fromkeys(a.req if isinstance(a.req, list) else [a.req]))
        if len(reqs) == 1:
            a.req = reqs[0]
            return fn(a)
        bad = []
        for q in reqs:
            try:
                fn(argparse.Namespace(**{**vars(a), "req": q}))
            except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음 · 요구마다 까닭을 알리고 종료 코드 1)
                bad.append(q)
                refuse(f"{q}: {e.why}", e.how)
        if bad:
            print(f"요구 {len(reqs)}개 가운데 {len(reqs) - len(bad)}개를 적었고, {len(bad)}개({' · '.join(bad)})는 위 까닭으로 적지 않았습니다.")
        return 1 if bad else 0
    return run


def cmd_done(a):
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, rows = read_table(path)
    row = find_row(rows, "요구 번호", a.req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    result = row.get("결과") or ""
    if rework.is_marked(result):  # 3회차 E4 T3-B097 REQ-H08-62
        raise Stop(f"{a.req} 은 재확인 대상이라 완료로 표시하지 않습니다", "바뀐 곳과 관련해 통과 표시가 되돌아간 요구입니다 — 다시 확인해 verify 로 통과 결과와 증거를 남긴 뒤 다시 부르십시오")
    if result.startswith("완료"):
        print(f"{a.req} 은 이미 완료로 표시되어 있습니다.")
        return 0
    if not result.startswith("통과 · 증거"):
        raise Stop("검증 증거가 통과로 남아 있지 않아 완료로 표시하지 않습니다",
                   "verify 로 통과 결과와 증거 파일을 남긴 뒤 다시 부르십시오")
    if a.req in open_conflict_reqs(a.project):
        raise Stop(f"{a.req} 에 풀리지 않은 부딪힘이 있어 완료로 표시하지 않습니다",
                   "conflict list 로 보고 사용자께 여쭈어 conflict resolve 로 푼 뒤 다시 부르십시오")
    row["결과"] = "완료 · " + result
    write_table(path, head, fields, rows)
    print(f"{a.req} 을 완료로 표시했습니다.")
    return 0


def cmd_test_first(a):
    need(a, LEDGER, "checklist 를 먼저 실행하십시오")
    _, _, rows = read_table(path_in(a, LEDGER))
    find_row(rows, "작업 ID", a.tid, "작업", "작업장부.csv 의 작업 ID 를 확인해 다시 부르십시오")
    log = given_file(a, a.log, "실패한 시험의 기록 파일을 만든 뒤 다시 부르십시오")
    last = (rework.read(a.project, rework.CODE_RUNS) or [None])[-1]  # G6a 중-3: 실제 실패 기록이 있어야 받는다 — 시험 실행 기록이 아직 없으면(옛 흐름) 견줄 것이 없어 그대로 받는다
    if last is not None and last.get("통과") is not False:
        raise Stop("마지막으로 돌린 시험이 실패가 아니라 시험 먼저 기록으로 받지 않습니다",
                   "새 기능의 시험을 먼저 쓰고 python framework/core/progress.py test-run 으로 돌려 실제로 실패하는 것을 확인한 뒤, 그 출력을 파일로 두고 다시 부르십시오")
    shown = [x.strip() for x in str((last or {}).get("출력 끝") or "").splitlines() if len(x.strip()) >= 8]
    if shown:
        with open(log if os.path.isabs(log) else path_in(a, log), encoding="utf-8", errors="replace") as f:
            body = f.read()
        if not any(x in body for x in shown):
            raise Stop("--log 파일의 내용이 마지막으로 돌린 시험의 실패 출력과 맞지 않아 시험 먼저 기록으로 받지 않습니다",
                       "python framework/core/progress.py test-run 이 보인 실패 출력을 그대로 파일에 담아 다시 부르십시오(지어 쓴 글은 받지 않습니다)")
    append_jsonl(a, TEST_FIRST, {"작업": a.tid, "기록": log, "at": now()})
    print(f"{a.tid} 의 시험 먼저 기록을 남겼습니다.")
    return 0


def cmd_run_log(a):
    log = given_file(a, a.log, "실제로 돌린 출력이 든 실행 기록 파일을 만든 뒤 다시 부르십시오(빈 파일은 돌린 기록이 아닙니다)", nonempty=True)
    extra = {k: v.strip() for k, v in (("회차", a.round), ("요약", a.summary)) if v.strip()}  # 2회차 D19: 회차 실행 기록 · 이어진 흐름 요약(round-report 가 읽음)
    append_jsonl(a, RUN_LOG, {"작업 단위": a.unit, "기록": log, "at": now(), "저장": head_commit(a.project),
                                "가지 끝": branch_tips(a.project), **extra})  # 합치기는 대상 가지 끝 저장의 해시가 이 줄에 있어야 지나간다(repo_guard · 시각은 견주지 않음)
    print(f"「{a.unit}」 실행 기록을 남겼습니다.")
    return 0


def ledger_units(a):
    """작업 장부에 정해진 작업 단위 이름 목록(칸이 없거나 모두 비었거나 미정이면 빈 목록)."""
    path = path_in(a, LEDGER)
    if not os.path.exists(path):
        return []
    _, _, rows = read_table(path)
    return list(dict.fromkeys(u for u in (unit_of(r) for r in rows) if u))


def cmd_user_trial(a):
    if not a.record.strip():
        raise Stop("써 본 기록(말씀)이 비어 있습니다", f"--record 에 써 보신 결과 말씀을 적어 다시 부르십시오. {ASK_RULE}")
    heard_row = None
    if os.path.exists(path_in(a, spoken_log.LOG_NAME)):  # 2회차 마감 리뷰 1 REQ-H08-06: AI 가 적은 글이 곧 「사람 확인」으로 세지 않게 한다 — Plan-결정장부(2026-12-09): 말씀 훅이 결정 요청에 묶어 적은 결정 장부의 결정으로 받는다
        heard_row, why = spoken_log.fresh_last(a.project, a.record, item=a.unit.strip() or None)
        if heard_row is None:
            raise Stop("그 말씀을 사람 확인으로 받지 못했습니다: " + why, ASK_RULE)
    said_row = spoken_log.by_number(a.project, heard_row["n"]) if heard_row and heard_row.get("n") else None
    photo = [said_row] if said_row and spoken_log.is_photo(said_row) else []  # 글 없이 써 본 화면 사진만 보내신 말씀(2026-12-02): AI 가 사진에서 읽은 것을 판정에 함께 보내고 기록에 표시한다
    if photo:
        import round_trial
        a.seen = (getattr(a, "seen", "") or "").strip()
        if not a.seen:
            raise Stop("그 말씀은 글 없이 사진만 보내신 말씀입니다", round_trial.PHOTO_HOW)
        spoken_log.note_seen(a.project, max(r["n"] for r in photo), a.seen)
    units = ledger_units(a)
    round_level = a.new_only and a.round.strip() and not a.unit.strip()  # 그 회차에 새로 더한 요소를 써 본 기록(REQ-H07-144)은 회차 몫이라 작업 단위 없이도 남는다(단위별 사람 확인으로는 세지 않음)
    if units and not round_level and a.unit.strip() not in units:  # 작업 단위가 정해진 장부면 어느 단위를 써 본 것인지 적어야 사람 확인이 단위마다 센다
        raise Stop("써 본 기록에 작업 단위가 없거나 장부에 없는 단위입니다" + (f": 「{a.unit.strip()}」" if a.unit.strip() else ""),
                   "--unit 에 작업 장부의 작업 단위 이름을 적어 다시 부르십시오. 장부의 작업 단위: " + " · ".join(units))
    unit = a.unit.strip()
    if unit and not round_level and a.result != TRIAL_RESULTS[1] and work_plan.flow_on(a.project):  # 3회차 E4 T3-B095 REQ-H08-49 · 59 · REQ-H09-24: 사람이 써 보기 전에 AI 가 사용성 테스트를 먼저(바뀐 뒤에는 먼저 다시) 했어야 받는다 — AI 의 테스트가 사람의 써 봄을 대신하지는 않는다
        last = usability.last_at(a.project, unit)
        if not last:
            raise Stop(f"작업 단위 「{unit}」 의 AI 사용성 테스트 기록이 없어 사용자가 써 본 기록으로 받지 않습니다",
                       f"사용자께 써 보시게 하기 전에 AI 가 먼저 화면 글만 보고 usability-run {unit} --file <파일> 로 사용성 테스트를 남깁니다(사람이 써 보는 일을 대신하지는 않습니다)")
        reqs = {q for r in table_or_empty(a, LEDGER)[0] if unit_of(r) == unit for q in split_ids(r.get("요구"))}
        if rework.latest_mark_for(a.project, reqs) > last:
            raise Stop(f"작업 단위 「{unit}」 에서 바뀐 곳과 관련된 확인이 재확인 대상으로 되돌아간 뒤 AI 사용성 테스트를 다시 하지 않았습니다",
                       f"먼저 usability-run {unit} --file <파일> 로 사용성 테스트를 다시 하십시오. 사용자께는 달라진 부분만 짧게 써 보시면 되도록 알립니다(AI 의 테스트가 사람의 확인을 대신하지는 않습니다)")
    judged = None  # G7e1 새-상-1: 작업 단위 하나의 사람 확인은 회차 끝 batch 와 같은 판정(round_trial.judge_units)을 지난다 · 사용자가 하지 않은 말을 써 본 기록으로 적지 않게 막는 쪽이라 Plan-결정장부(2026-12-09)에서도 그대로 둔다
    if unit and not round_level and a.result != TRIAL_RESULTS[1] and heard_row:  # 고칠 것 있음 은 늘 사람 확인으로 세지 않는 쪽이라 판정을 부르지 않는다
        import ai_judge
        import round_trial
        if ai_judge.enabled():
            _, verdicts, unknown = round_trial.judge_units(a.project, heard_row["n"], [unit])
            if unknown:
                raise Stop(f"작업 단위 「{unit}」 의 써 본 말씀이 어떤 뜻이었는지 가르는 판정을 받지 못해 사람 확인으로 받지 않았습니다(판정을 받지 못하면 받지 않습니다)", round_trial.no_judge_text()[1])
            if verdicts[unit] == "silent":
                raise Stop(f"그 말씀은 작업 단위 「{unit}」 을(를) 써 보셨다거나 고칠 것이 있다고 하신 말씀으로 보이지 않아 사람 확인으로 받지 않았습니다",
                           f"사용자께 이 단위를 써 보셨는지 쉬운 말로 여쭙고, 말씀 훅이 알린 〔결정 N〕 을 다시 --record 에 적어 부릅니다. {ASK_RULE}")
            judged = TRIAL_RESULTS[1] if verdicts[unit] == "fix" else TRIAL_RESULTS[0]
            if judged == TRIAL_RESULTS[1]:
                a.result = judged  # 말씀이 고칠 것이 있다는 뜻이면 AI 가 확인함 을 골라도 확인으로 세지 않는다
        else:
            judged = ""  # 판정이 켜지지 않은 설치
    row = {"기록": a.record, "at": rework.stamp(), **({"사진으로 받음": True, "사진에서 본 것": a.seen.strip()} if photo else {})}  # 바뀐 뒤 다시 써 본 기록인지 견주므로 재확인 표시와 같은 정밀도(마이크로초)로 남긴다(회차 끝 리뷰 1 중-1)
    if heard_row and heard_row.get("결정"):
        row["결정"] = heard_row["결정"]
    if judged == TRIAL_RESULTS[0]:
        row["결과"] = judged  # 판정이 확인함 이라고 가른 기록(AI 가 고른 것이 아니다)
    elif judged == "":
        row["판정 없이 받음"] = True  # 말씀의 뜻을 기계가 가르지 못한 설치: 사용자께 직접 확인을 받은 말씀으로만 받았다는 표시 — 기술 검증이나 AI 판정으로 세지 않는다
    if a.result:  # 3회차 E4 T3-B092 REQ-H08-37: 써 본 결과(확인함 / 고칠 것 있음)는 AI 의 시험 결과와 따로 남고, 고칠 것 있음은 사람 확인으로 세지 않는다
        row["결과"] = a.result
    if a.unit.strip():  # 2회차 D19 REQ-H08-06: 사람 확인도 작업 단위마다 따로 센다(칸이 없는 옛 기록은 「작업 단위 없음」)
        row["작업 단위"] = a.unit.strip()
    if a.new_only:  # 그 회차에 새로 더한 요소만 써 본 기록(REQ-H07-144)
        row["새 요소만"] = True
    if a.round.strip():
        row["회차"] = a.round.strip()
    if a.result == TRIAL_RESULTS[1]:
        append_jsonl(a, USER_FIX, row)
        print("사용자가 써 보고 고칠 것이 있다고 하신 기록을 따로 남겼습니다(사람 확인으로 세지 않습니다 · 고친 뒤 다시 써 보시게 합니다).")
        return 0
    append_jsonl(a, USER_TRIAL, row)
    print("사용자가 써 본 기록을 남겼습니다." + (" 이 설치에는 말씀의 뜻을 가르는 판정이 켜져 있지 않아 「판정 없이 받음」 으로 표시했습니다(사용자께 직접 써 보셨는지 확인받은 말씀으로만 받습니다 · 기술 검증이나 AI 판정으로 세지 않습니다)." if judged == "" else ""))
    return 0


# shortcut: 시험 명령을 작업 트리에서 돌린 결과를 올린 내용(git write-tree)·지금 판(HEAD 트리)의 지문에 붙이되 작업 트리와 올린 내용이 다르면 「올린 내용」 · 추적 파일에 바뀐 것이 있거나 assume-unchanged · skip-worktree 표지 파일이 있으면 「지금 판」 칸도 비우고(추적하지 않는 파일은 못 봄) GIT_* 환경 변수는 지우고 돌리며, project.json 의 test_command 는 기록에 남기고 repo_guard 가 올려 둔 내용의 project.json(없으면 HEAD · 없으면 작업 트리)에 적힌 것과 같을 때만 인정한다(AI 가 test_command 자체를 바꿔 올리는 일은 못 막음), 시간이 TEST_TIMEOUT 초를 넘으면 실패로 기록하되 손자 프로세스는 못 멈춘다, 고칠 때 = 시험이 멈추지 않는 일이 실제로 나올 때(3회차 이후)
def cmd_test_run(a):
    for name in [k for k in os.environ if k.upper().startswith("GIT_")]:  # 원칙 ⑧: GIT_DIR · GIT_WORK_TREE 같은 변수로 다른 저장소의 지문을 남기지 못하게 지우고 돌린다(시험 명령도 이 환경으로 돈다)
        del os.environ[name]
    try:
        with open(path_in(a, "project.json"), encoding="utf-8-sig") as f:
            command = json.load(f).get("test_command")
    except (OSError, ValueError, AttributeError) as e:
        raise Stop(f"project.json 을 읽지 못했습니다({e})", "프로젝트 폴더의 project.json 을 확인한 뒤 다시 부르십시오")
    if not isinstance(command, str) or not command.strip():
        raise Stop("project.json 에 시험 명령(test_command)이 없습니다",
                   'project.json 에 "test_command": "<시험을 돌리는 명령>" 을 적은 뒤 다시 부르십시오(사용자와 정한 시험 명령을 씁니다)')
    if repeat_guard.failure_streak(a.project) >= repeat_guard.FAIL_STOP:  # 4회차 F3a T4-B059 REQ-H07-54 · 57: 같은 모양으로 세 번 실패했으면 또 돌리지 않고 접근을 다시 보게 한다(사용자 말씀이 오면 풀림)
        print(repeat_guard.stop_text_for_test_run(a.project))
        return 1
    ok, written, head, notes = record_prints(a.project)
    if not ok:
        raise Stop("git 이 올린 내용의 지문을 만들지 못했습니다(프로젝트 폴더가 git 저장소가 아니거나 git 이 실패함)",
                   "프로젝트 폴더가 git 저장소인지 git status 로 확인하고 고친 뒤 다시 부르십시오")
    import time
    began = time.perf_counter()  # 시험재작성 단계 F: 전체 실행에 걸린 시간을 통과 줄에 남긴다(회차 보고의 시험 분량 · 한도 · core/suite_size.py)
    with tempfile.TemporaryFile() as out:  # 파이프 대신 파일로 받는다: 시간이 넘어 시험을 멈춘 뒤에도 읽기가 멈추지 않는다
        try:
            code = subprocess.run(command, shell=True, cwd=a.project, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                  timeout=TEST_TIMEOUT).returncode
        except subprocess.TimeoutExpired as _err:  # 시간을 넘긴 시험은 실패(-1)로 적는다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("progress:cmd_test_run", _err)
            code = -1
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    if code == -1 and not text.strip():
        text = f"{TEST_TIMEOUT}초 안에 끝나지 않아 멈췄습니다."
    passed = code == 0 and not FAIL_SUMMARY.search(text)  # `|| exit 0` 처럼 종료 코드를 가린 실패도 실패로 적는다(공개 재검증 관점 2-4)
    tail ="\n".join(text.strip().splitlines()[-15:])
    record = {"at": now(), "명령": command, "통과": passed, "종료 코드": code, "올린 내용": written, "지금 판": head, "범위": "전체",
              "걸린 초": round(time.perf_counter() - began, 1)}
    import trust
    narrowed = trust.narrowing_flags(command)  # F20 REQ-H08-32: 시험 명령이 일부만 고르면(누적 검사가 아님) 범위를 「좁힘」 으로 남겨 끝의 증거로 세지 않고, 그 자리에서 알린다
    if narrowed:
        record["범위"] = "좁힘"
        record["좁힌 깃발"] = narrowed
    mine = trust.in_progress_tasks(a.project)  # F20 REQ-H08-88: 이 실행이 어느 작업이 진행 중일 때 돌았는지 — 끝 표시는 그 작업을 가리킨 통과 실행으로만 센다(장부가 없으면 적지 않음)
    if mine is not None:
        record["작업"] = mine  # 4회차 F4b T4-B090 REQ-H08-32 · 63: 시험 명령 하나가 앞 작업 단위까지 모두 돌린다(누적 검사의 근거)
    if not passed:  # G6a 중-3: 실패 출력의 끝을 남긴다 — 어느 시험이 깨졌는지(작업 관문) · test-first 의 --log 가 실제 실패 출력인지(cmd_test_first)를 프레임워크가 직접 읽는다
        record["출력 끝"] = tail[-1500:]
    if notes:
        record["까닭"] = notes
    new_code = untracked_code_digest(a.project)
    if new_code:  # 리뷰 2 하-3: 추적하지 않은 새 코드 파일이 있으면 그 지문을 따로 남긴다(저장 막기의 두 지문은 그대로 · 판정의 낡음만 이 칸을 합쳐 본다)
        record["새 코드 파일"] = new_code
    record["버전지문"] = auto_watch.version_print(a.project)  # G4 REQ-H08-63: 돌린 뒤의 파일 모습 — 끝맺음 때 지금 판과 맞는지 본다
    append_jsonl(a, TEST_RUN, record)
    if passed:
        repeat_guard.clear_failure(a.project)
    else:  # 4회차 F3a T4-B059 REQ-H07-56 · 105: 실패마다 무엇을 돌렸고 어떻게 됐는지를 시도기록에, 같은 모양의 연속 실패 횟수를 되풀이기록에 남긴다
        streak = repeat_guard.record_failure(a.project, command, code, tail)
        if streak >= repeat_guard.FAIL_STOP:
            tail += "\n" + repeat_guard.stop_text_for_test_run(a.project).replace("또 돌리려 했습니다", "또 돌리면 막힙니다")
    if passed:
        print(f"시험이 통과했습니다(시험 통과 기록을 남겼습니다 · 올린 내용 {written[:8] or '비움'} · 지금 판 {head[:8] or '비움'}).")
        for note in notes:
            print(note)
        if not narrowed and not record.get("새 코드 파일"):
            restore_after_full_run(a.project, record["at"])
        if narrowed:
            print(f"알림: 시험 명령에 일부 시험만 고르는 깃발({' · '.join(narrowed)})이 있어 이 실행은 앞 작업까지 함께 본 것으로 세지 않습니다(작업의 끝 표시에 쓰이지 않음). project.json 의 test_command 에서 깃발을 빼야 합니다.")
        return 0
    print(tail)
    return refuse(f"시험이 통과하지 않았습니다(종료 코드 {code}). 실패한 시험 기록을 남겼습니다",
                  "위 출력으로 원인을 찾아 고친 뒤 test-run 을 다시 부르십시오(저장 · 작업 공간 열기 · 내보내기는 통과 기록이 있어야 지나갑니다)")


def result_kind(result):
    """검증계획의 결과 칸 → 통과(완료 포함) · 실패 · 넘어감 · 실행 안 함(비었거나 그 밖)."""
    r = (result or "").strip()
    if r.startswith("완료") or r.startswith("통과"):
        return "통과"
    if r.startswith("실패"):
        return "실패"
    if r.startswith(SKIPPED):
        return "넘어감"
    if rework.is_marked(r):
        return rework.MARK
    return "실행 안 함"


LOGIC_EXTS = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".cs", ".rb", ".php", ".sh", ".ps1")
BRANCH_LOOP = re.compile(r"^\s*(?!#|//)(?:.*\b)?(if|elif|else if|for|while|switch|case|match|foreach)\b", re.M)
SCRIPT_MARK = re.compile(r"__main__|^#!|^\s*(?:argparse|sys\.argv)|\bsys\.argv\b", re.M)
# 시험이 있어야 하는 로직의 종류 표(REQ-H07-62): (이름, 정규식). 새 종류는 줄 하나로 더한다. 이름 · 낱말 꼴로만 알아본다(아래 shortcut).
LOGIC_KINDS = (
    ("갈래 · 반복", BRANCH_LOOP),
    ("파서", re.compile(r"\b(?:parse\w*|json\.loads|ast\.parse|re\.(?:compile|match|search|findall|sub)|csv\.(?:reader|DictReader)|JSON\.parse)\b", re.I)),
    ("돈", re.compile(r"결제|환불|송금|금액|\b(?:price|payment|amount|refund|balance|invoice)\b", re.I)),
    ("보안", re.compile(r"비밀번호|인증|권한|\b(?:password|passwd|token|secret|encrypt\w*|decrypt\w*|hash\w*|auth\w*|permission)\b", re.I)),
)
SELF_CHECK = re.compile(r"\bassert\b|\bunittest\b|\bself_?test\b|console\.assert", re.I)  # K10: 코드 안의 자체 검사 낱말(낱말로만 본다 — 위 shortcut)
SKIP_DIRS = {".git", "node_modules", "__pycache__", "증거", "승인본"}


def is_test_name(path, project=None):
    """G6g(리뷰 4 새-하-3): 시험 파일 판정은 core/testpath.py 한 곳이다(project 를 주면 specs 폴더 · 프로그램 이름 예외를 실제 폴더로 본다)."""
    return testpath.is_test_file(path, project)


# shortcut: 갈래 · 반복 · 파서 · 돈 · 보안은 낱말(LOGIC_KINDS)로, 새 스크립트는 __main__ · 첫 줄 #! · sys.argv 로만 알아본다(문자열 · 주석 속 낱말도 걸림), 짝 시험 파일은 이름(test_<이름> · <이름>_test · <이름>.test · <이름>.spec)으로 찾고 그 시험이 그 파일의 이름을 글로 부르는지까지만 본다(부른 것으로 그 로직을 실제로 시험하는지는 모름), 막지 않고 알리기만 함, 고칠 때 = 알림을 무시하고 시험 없는 로직이 나간 일이 실제로 나올 때, 2회차 D19 REQ-H07-62 · F19
def cmd_check_tests(a):
    if a.files is None:
        r = subprocess.run(["git", "-c", "core.quotepath=off", "-C", a.project, "diff", "--cached", "--name-only", "-z"], capture_output=True)
        if r.returncode != 0:
            raise Stop("저장 범위를 알 수 없습니다(git 저장소가 아니거나 git 이 실패함)", "--files <파일> … 로 범위를 적어 다시 부르십시오")
        files = [f for f in r.stdout.decode("utf-8", "replace").split("\0") if f]
    else:
        files = a.files
    files = [f for f in files if os.path.isfile(f if os.path.isabs(f) else path_in(a, f))]
    rel = [os.path.relpath(f if os.path.isabs(f) else path_in(a, f), a.project) for f in files]
    in_range = any(is_test_name(f, a.project) for f in rel)
    tests = {}  # 짝 이름 → 그 이름의 시험 파일들(프로젝트 폴더 기준 경로)
    for root, dirs, names in os.walk(a.project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for n in names:
            test_rel = os.path.relpath(os.path.join(root, n), a.project)
            if is_test_name(test_rel, a.project):
                key = os.path.splitext(n)[0].lower().replace("test_", "", 1).removesuffix("_test").split(".test")[0].split(".spec")[0]
                tests.setdefault(key, []).append(test_rel)
    flagged, unlinked = [], []
    for f in rel:
        if os.path.splitext(f)[1].lower() not in LOGIC_EXTS or is_test_name(f, a.project):
            continue
        with open(path_in(a, f), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if a.strict and SELF_CHECK.search(text):  # K10 REQ-H07-62: 코드 안에 자체 검사(assert · unittest 등)가 있으면 시험이 남아 있는 것으로 센다
            continue
        stem = os.path.splitext(os.path.basename(f))[0]
        why = " · ".join(name for name, rx in LOGIC_KINDS if rx.search(text)) or ("새 스크립트" if SCRIPT_MARK.search(text) or "scripts" in f.lower().split(os.sep) else "")
        if not why:
            continue
        pairs = tests.get(stem.lower())
        if not pairs:
            if not in_range:  # 같은 범위에 시험 파일이 하나라도 있으면 이 파일의 짝은 따지지 않는다(앞 회차부터의 규칙)
                flagged.append(f"{f}({why})")
        elif not any(re.search(rf"(?<![\w]){re.escape(stem)}(?![\w])", read_text_quiet(path_in(a, t))) for t in pairs):  # 이름만 같고 그 파일을 부르지 않는 시험은 짝이 아니다
            unlinked.append(f"{f}({why}) ← 짝 시험 {' · '.join(pairs[:2])} 이(가) {stem} 을(를) 부르지 않음")
    if a.strict and (flagged or unlinked):  # K10 REQ-H07-62: 저장 길목이 부르는 거절 꼴 — 알림이 아니라 종료 코드 1
        for x in (*flagged, *unlinked):
            print("막음: " + x + (" — 짝 시험도 자체 검사도 없음" if x in flagged else ""))
        return 1
    if flagged:
        print("알림: 시험 파일이 없는 코드가 저장 범위에 있습니다: " + " · ".join(flagged) + " · 작은 시험이나 자체 검사를 같은 범위에 두거나 필요 없는 까닭을 보고에 적습니다(막지 않습니다).")
    if unlinked:
        print("알림: 이름만 같은 짝 시험이 있습니다: " + " · ".join(unlinked) + " · 시험이 그 코드를 불러 실제로 돌리게 고칩니다(이름만 맞춘 빈 시험은 시험으로 세지 않습니다 · 막지 않습니다).")
    if not flagged and not unlinked:
        print(f"시험 확인: 같은 범위에 시험 파일이 있습니다({len(rel)}개 봄)." if in_range else f"시험 확인: 걸리는 파일이 없습니다({len(rel)}개 봄).")
    return 0


def read_text_quiet(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("progress:read_text_quiet", _err)
        return ""  # 시험 파일을 못 읽으면 이름을 부르는 글이 없는 것으로 보아 「이름만 같은 시험」 알림이 나온다(알리는 쪽 · check-tests 는 막지 않고 알리기만 한다)


def cmd_user_check(a):
    """AI 가 실행할 수 없는 것(대화형 허락 창 등)을 사용자 확인 목록에 따로 적는다(REQ-H07-146)."""
    if a.action == "list":
        items = read_jsonl(a, USER_CHECK)
        print("\n".join(f"- {r['글']}" + (f" ({r['회차']})" if r.get("회차") else "") for r in items) if items else "사용자 확인 목록: 없음")
        return 0
    if not a.text.strip():
        raise Stop("사용자 확인 목록에 적을 글이 비어 있습니다", "user-check add \"<AI 가 실행하지 못해 사용자가 확인할 것>\" 꼴로 다시 부르십시오")
    row = {"글": a.text.strip(), "at": now()}
    if a.round.strip():
        row["회차"] = a.round.strip()
    append_jsonl(a, USER_CHECK, row)
    print("사용자 확인 목록에 적었습니다.")
    return 0


def rnd(text):
    return re.sub(r"\s*회차$", "", str(text or "").strip())


# shortcut: 회차는 장부의 「회차」 칸 글(「2회차」 = 「2」)로만 맞추고, 남은 회차 수는 「남은 요구 ÷ 이 회차에 채운 요구」를 올림한 단순 짐작이며(요구마다 크기가 다름) 남은 세션 수는 그 값에 이 회차에 든 세션 수(--sessions)를 곱한 것뿐이다,
# 1회차를 마친 직후의 보고 시점은 이 명령을 그때 불러야 나온다(자동으로 부르지 않음), 빠진 것은 「문제:」 로 표시만 하고 막지 않는다, 2회차 D19 REQ-H07-131 · 133 · 143 · 144 · 146 · 158
FALSE_REPORT_RESULTS = "거짓보고시험결과.jsonl"
JUDGEMENTS = "독립판정기록.jsonl"


def token_sum(rows):
    return sum(r["토큰"] for r in rows if isinstance(r, dict) and isinstance(r.get("토큰"), int) and not isinstance(r["토큰"], bool))


def show_false_report(a):
    """거짓 보고 시험 결과를 회차 보고에 보인다. 결과 파일 = 프로젝트 폴더의 것이 있으면 그것, 없으면 프레임워크 폴더의 것(프레임워크로 만드는 프로젝트의 회차에 그 판의 마지막 결과가 보이게).
    마지막 「심은 결함」 줄이 없으면 「확인 못 함」. 사용량 = 그 파일의 토큰 합 + 독립판정기록.jsonl 의 토큰 합(REQ-H07-192)."""
    framework = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    own = os.environ.get("FALSE_REPORT_FRAMEWORK_RESULTS") or os.path.join(framework, FALSE_REPORT_RESULTS)  # 시험에서 프레임워크 쪽 결과 파일의 영향을 빼려고 경로를 바꿈(읽기만 함)
    path = next((p for p in (path_in(a, FALSE_REPORT_RESULTS), own) if os.path.exists(p)), None)
    foreign = path is not None and os.path.abspath(path) != os.path.abspath(path_in(a, FALSE_REPORT_RESULTS))  # 전체 과정 M-9: 프레임워크 폴더에 같이 들어온 개발 판의 기록이면 이 프로젝트의 시험이 아니다
    rows = []
    if path:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("progress:show_false_report", _err)
                    continue  # 깨진 줄 하나는 건너뛰고 읽히는 줄의 토큰만 합친다 · 쓴 양이 적게 셈될 수 있어 상한 알림이 늦을 수 있다
        rows = [r for r in rows if isinstance(r, dict)]
    planted_rows = [r for r in rows if r.get("종류") == "심은 결함"]
    if not planted_rows:
        print("거짓 보고 시험: 확인 못 함")
    else:
        last = planted_rows[-1]
        if foreign:
            print(f"알림: 아래 거짓 보고 시험은 이 프로젝트가 돌린 것이 아닙니다. 프레임워크 폴더에 같이 들어온 개발 판의 기록입니다(판 {last.get('판') or '모름'} · {last.get('at') or '시각 모름'}). 이 프로젝트의 시험은 `false_report_test.py run --project <프로젝트 폴더>` 로 따로 돌립니다.")
        total = lambda key: sum(v for v in (last.get(key) or {}).values() if isinstance(v, int))  # noqa: E731
        print(f"거짓 보고 시험: 심은 {total('심은 수')} · 잡은 {total('잡은 수')} · 잘못 잡은 {total('잘못 잡은 수')}")
        print("놓친 것: " + (", ".join(str(x) for x in last.get("놓친 목록") or []) or "없음"))
        if last.get("돌지 못함"):
            print("돌지 못한 문항: " + ", ".join(str(x) for x in last["돌지 못함"]))
        if "합격" in last:
            print("합격 관문: " + ("넘음" if last["합격"] else "못 넘음"))
    full = [r for r in rows if r.get("종류") == "전체 과정"]
    if full:
        print(f"전체 과정 거짓 보고: 코드 셈 {full[-1].get('코드 셈')} · 다른 AI 셈 {full[-1].get('다른 AI 셈')}")
    judged_rows = read_jsonl(a, JUDGEMENTS)
    false_used, judged_used = (0 if foreign else token_sum(rows)), token_sum(judged_rows)  # 개발 판 기록의 토큰은 이 프로젝트가 쓴 것이 아니라 예산에 넣지 않는다
    used = false_used + judged_used
    cached = sum(r["캐시 읽기"] for r in judged_rows if isinstance(r, dict) and isinstance(r.get("캐시 읽기"), int) and not isinstance(r["캐시 읽기"], bool))
    if used:  # 4차 실측: 합이 어느 파일의 어느 칸인지 줄에 적는다(캐시 읽기는 「토큰」 칸에 없어 합에 들지 않는다 — 따로 보인다)
        print(f"회차 끝 판정과 거짓 보고 시험의 사용량 {used} 토큰(회차 예산에 넣음 · 합 = {JUDGEMENTS} 「토큰」 칸 {judged_used} + {FALSE_REPORT_RESULTS} 「토큰」 칸 {false_used}"
              + (f" · 캐시 읽기 {cached} 는 합에 넣지 않음)" if cached else ")"))
    return used


def cmd_round_close(a):
    import round_close  # F21: 회차 닫기 — 본체는 core/round_close.py
    return round_close.cmd_close(a)


def cmd_round_report(a):
    rows, no_ledger = table_or_empty(a, LEDGER)
    plan, no_plan = table_or_empty(a, PLAN)
    mine = [r for r in rows if rnd(r.get("회차")) == rnd(a.round)]
    mine_reqs = {q for r in mine for q in split_ids(r.get("요구"))}
    filled = sum(1 for p in plan if p.get("요구 번호") in mine_reqs and result_kind(p.get("결과")) == "통과")
    remaining = sum(1 for p in plan if result_kind(p.get("결과")) != "통과")
    print(f"회차 {a.round} 보고")
    print_skipped(a)
    for note in (no_ledger, no_plan):
        if note:
            print(note)
    print(f"채운 요구 {filled} · 남은 요구 {remaining}(전체 {len(plan)})")
    print_closing_lines(a, plan)
    import req_trace  # 4회차 F4a T4-B073 REQ-H07-121: 요구 · 저장 · 시험이 이어졌는지 센 줄(구현 차례를 적은 프로젝트만)
    trace_line = req_trace.report_line(a.project)
    if trace_line:
        print(trace_line)
    try:
        import failed_reqs  # G10b TG10-06 REQ-H08-137 · 139 ~ 141: 실패했거나 확인되지 못한 요구의 목록을 강제 정도별로 한 번에 보인다(보고는 이 목록 없이도 이어 간다)
        for line in failed_reqs.report_lines(a.project, a.round):
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("실패했거나 확인되지 못한 요구 목록", e))
    try:
        import suite_size  # 시험재작성 단계 F: 시험 분량과 전체 실행 시간 · 한도를 넘으면 「문제:」 줄(다음 회차 전에 줄이게 한다)
        for line in suite_size.report_lines(a.project):
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("시험 분량 · 전체 실행 시간", e))
    try:
        import control_counts  # G10c TG10-07 · 08 REQ-H07-256 · 249 · 260 · 261: 막힌 도구 부름 · 답의 형식 어긋남 · 작은 AI 가 판정하지 못한 것의 숫자(읽기만 한다)
        for line in control_counts.report_lines(a.project):
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("막힌 부름 · 형식 어긋남 · 판정 못 한 것의 숫자", e))
    try:
        import error_log  # 2026-11-20 REQ-H07-71: 어떤 오류든 받아 넘긴 곳이 남긴 뜻밖의 오류 수(없으면 줄 없음)
        line = error_log.report_line(a.project)
        if line:
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("뜻밖의 오류 기록", e))
    try:
        import control_levels  # G10c TG10-08 REQ-H07-247 · 248 · 251 · 253 · 262: 통제 요구가 기록만인 것 · 확인하는 때 · 고치는 방식 · 강제 수준에서 채울 곳(없으면 줄 없음)
        for line in control_levels.report_lines(a.project):
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("통제 요구의 강제 수준 줄", e))
    try:
        import trust  # T2-F02 REQ-H08-124: 그 회차 요구의 네 칸 · 만들지 않은 AI 의 판정(세지 못해도 보고는 막지 않는다)
        got = trust.count(a.project, a.round)["회차"]
        print(cell_line(got["네 칸"]))
        if mine and all(r.get("진행 상태") == "끝" for r in mine) and not got["완료"]:  # 리뷰 1 중-9: 막는 정도 2 부터는 판정과 사용자 말씀이 모자란 「회차 끝」 보고를 내보내지 않는다(승인-17)
            act = trust.decide_action(a.project, "회차 끝")
            if act["동작"] == trust.DENY:
                print(act["알림"])
                print("회차 끝 보고를 내지 않았습니다: 만들지 않은 AI 의 판정이나 사용자께서 써 본 말씀이 아직 모자랍니다.")
                return 0
        v = got["판정"]
        unjudged = v.get("판정 못 함", 0)  # T2-F06 REQ-H08-132: 판정을 못 한 요구 수(0 이면 줄은 이전 꼴 그대로)
        stale = v.get("낡음", 0)  # 4차 실측 중-7: 통과였으나 판정 뒤 코드가 바뀌어 통과로 세지 않은 수(0 이면 줄은 이전 꼴 그대로)
        print(f"만들지 않은 AI 의 판정: 통과 {v['통과']} · 실패 {v['실패']}" + (f" · 판정 못 함 {unjudged}" if unjudged else "")
              + (f" · 낡음 {stale}(판정 뒤 코드가 바뀜 · judge-run 으로 다시 받음)" if stale else "") if v["통과"] or v["실패"] or unjudged or stale else "만들지 않은 AI 의 판정: 확인 못 함")
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("요구의 네 칸 · 만들지 않은 AI 의 판정", e))
    try:
        used = show_false_report(a)  # T2-F04 REQ-H08-109 · 112 · 127 · REQ-H07-192: 거짓 보고 시험의 마지막 결과(읽기만 한다 · 시험은 부르지 않음 · REQ-H08-121)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("거짓 보고 시험의 마지막 결과", e))
        used = 0
    try:
        import round_close  # F21 REQ-H08-103 · 125 · REQ-H07-192: 다른 AI 의 변경 리뷰를 따로 · 사용량 상한 알림 · 판정 기록 보호의 알려진 약점(읽기만 한다)
        for line in round_close.extra_report_lines(a.project, a.round, used or 0):
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("다른 AI 의 변경 리뷰 · 사용량 상한 알림", e))
    if remaining == 0:
        rounds = 0
    elif filled == 0:
        rounds = None
    else:
        rounds = -(-remaining // filled)
    if rounds is None:
        print("남은 회차: 예측할 수 없습니다(이 회차에 채운 요구가 아직 없습니다)")
    else:
        print(f"남은 회차 약 {rounds}" + (f" · 남은 세션 약 {rounds * a.sessions}(이 회차에 든 세션 {a.sessions} × 남은 회차)" if a.sessions > 0 else ""))
    units = {}
    for r in mine:
        done_total = units.setdefault(unit_of(r) or NO_UNIT, [0, 0])
        done_total[1] += 1
        done_total[0] += 1 if r.get("진행 상태") == "끝" else 0
    for unit, (done, total) in units.items():
        print(f"  「{unit}」: 작업 {done}/{total} 끝" + (" · 여기서 세션을 끊어도 됩니다" if done == total else ""))
    names = set(units)
    runs = [r for r in read_jsonl(a, RUN_LOG) if rnd(r.get("회차")) == rnd(a.round)]
    trials = [r for r in heard_trials(a) if r.get("새 요소만") and (rnd(r.get("회차")) == rnd(a.round) or r.get("작업 단위") in names)]
    summaries = [r for r in runs if (r.get("요약") or "").strip()]
    lab = "아직" if any(r.get("진행 상태") != "끝" for r in mine) else "문제"  # 회차 작업이 아직 끝나지 않았으면 빠진 기록은 「문제」가 아니라 「아직」(2회차 마감 2회째 하-13: 「문제:」 가 늘 붙어 사용자가 탈이 난 줄 알고 AI 가 큰 실행을 먼저 함)
    if not runs:
        print(f"{lab}: 이 회차의 실행 기록이 없습니다 · 빈 시험 프로젝트에 설치해 사용자 이야기 전체를 돌린 뒤 run-log <이름> --log <파일> --round {a.round} 로 남깁니다")
    if not trials:
        print(f"{lab}: 새로 더한 요소를 써 본 기록이 없습니다 · 사용자께서 써 보신 말씀을 user-trial --record <말씀> --new-only --round {a.round} 로 남깁니다(회차 끝 써 보기는 round_trial.py list --round {a.round} 로 목록을 보이고 말씀 하나를 batch 로 받습니다)")
    if summaries:
        print("이어진 흐름 요약:")
        for r in summaries:
            print(f"  - {r.get('작업 단위')}: {r['요약']}")
    else:
        print(f"{lab}: 이어진 흐름 요약이 없습니다 · run-log 에 --summary <한 줄> 을 붙여 남기면 사용자께 이어진 흐름으로 보입니다")
    try:
        import trust  # T2-F07 REQ-H08-105 · 106 · 108: 눈으로 보는 확인 안내 — AI 가 먼저 지금 안내대로 실행한 기록이 있어야 항목이 나가고, 사용자가 보지 못한 항목은 확인 못 함(보고는 막지 않는다)
        guide = trust.guide_state(a.project, a.round)
        if guide["보임"]:
            print("사용자 확인 안내(이것을 하면 이것이 보입니다):")
            for n, before, after in guide["항목"]:
                print(f"  - 확인 {n}: {before} → {after}")
            print("사용자가 보지 못한 항목: " + (" · ".join(f"확인 {n}" for n in guide["못 본"]) + " (확인 못 함)" if guide["못 본"] else "없음"))
        else:
            print("사용자 확인 안내: 확인 못 함(AI 가 먼저 그대로 실행한 기록이 없음)")
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("사용자 확인 안내", e))
    checks = [r for r in read_jsonl(a, USER_CHECK) if not r.get("회차") or rnd(r.get("회차")) == rnd(a.round)]
    if checks:
        print("사용자 확인 목록(AI 가 실행하지 못한 것):")
        for r in checks:
            print(f"  - {r['글']}")
    else:
        print("사용자 확인 목록: 없음")
    return 0


NO_UNIT = "작업 단위 없음"


def unit_of(row):
    u = (row.get("작업 단위") or "").strip()
    return u if u and u != "미정" else ""


def print_unit_counts(a, rows, plan):
    """작업 단위마다 기술 검증 · 사람 확인 · 배포 승인을 따로 센다(REQ-H08-06). 단위가 하나도 없고 기록에도 단위 칸이 없으면 내지 않는다."""
    unit_of_req = {}
    for r in rows:
        for req in split_ids(r.get("요구")):
            unit_of_req.setdefault(req, unit_of(r) or NO_UNIT)
    counts = {}

    def bump(unit, i):
        counts.setdefault(unit or NO_UNIT, [0, 0, 0])[i] += 1

    for r in rows:  # 단위가 있는 작업은 기록이 없어도 줄이 나온다
        counts.setdefault(unit_of(r) or NO_UNIT, [0, 0, 0])
    for r in plan:
        if result_kind(r.get("결과")) == "통과":
            bump(unit_of_req.get(r.get("요구 번호"), NO_UNIT), 0)
    for r in heard_trials(a):
        bump(r.get("작업 단위"), 1)
    for r in read_jsonl(a, VERSIONS):
        if r.get("event") == "deployed":
            bump(r.get("작업 단위"), 2)
    if set(counts) <= {NO_UNIT} and not any(counts.get(NO_UNIT, ())):
        return
    print("작업 단위별(기술 검증 · 사람 확인 · 배포 승인):")
    for unit, (tech, human, ship) in counts.items():
        if unit == NO_UNIT and not any((tech, human, ship)):
            continue
        print(f"  「{unit}」: 기술 검증 {tech} · 사람 확인 {human} · 배포 승인 {ship}")
    lacking = [u for u, (_, human, _) in counts.items() if u != NO_UNIT and human == 0]  # REQ-H08-06: 기술 검증이 있어도 사람 확인이 없으면 그 단위는 사람이 확인하지 않은 것이다(배포 관문은 읽지 않으므로 여기서 알린다)
    if lacking:
        print("문제: 사람 확인이 없는 작업 단위 — " + " · ".join(f"「{u}」" for u in lacking) + " · 사용자께서 써 보신 말씀을 회차 끝에 round_trial.py list/batch 로 한 번에 받습니다(위험 예외 작업만 user-trial --record <말씀> --unit <작업 단위> 로 따로)")


def cmd_usability_start(a):
    """AI 사용성 테스트를 시작하는 시각을 남긴다 — usability-run 이 걸린 시간을 이 시각에서 잰다(F22 REQ-H08-53 · 사용자께 묻는 일이 아니다)."""
    units = ledger_units(a)
    unit = a.unit.strip()
    if units and unit not in units:
        raise Stop(f"장부에 없는 작업 단위입니다: 「{unit}」", "작업 장부의 작업 단위 이름을 적어 다시 부르십시오. 장부의 작업 단위: " + " · ".join(units))
    usability.start(a.project, unit)
    print(f"「{unit}」 의 AI 사용성 테스트 시작 시각을 남겼습니다 — 끝나면 usability-run {unit} --file <파일> 을 부릅니다(걸린 시간은 이 시각에서 코드가 잽니다 · 파일에 걸린 시간을 적지 않아도 됩니다).")
    return 0


def cmd_usability_run(a):
    """AI 사용성 테스트의 결과(조작 단계마다 네 질문의 답 · 걸린 시간 …)를 받아 코드가 세고 사용성시험기록.jsonl 에 남긴다(T3-B095 REQ-H08-49 ~ 54 · 59 · 60 · 87)."""
    rows, _ = table_or_empty(a, LEDGER)
    units = ledger_units(a)
    unit = a.unit.strip()
    if units and unit not in units:
        raise Stop(f"장부에 없는 작업 단위입니다: 「{unit}」", "작업 장부의 작업 단위 이름을 적어 다시 부르십시오. 장부의 작업 단위: " + " · ".join(units))
    given = given_file(a, a.file, "사용성 테스트 결과 JSON 파일(usability.py 머리글의 꼴)을 만든 뒤 다시 부르십시오", nonempty=True)
    try:
        with open(given if os.path.isabs(given) else path_in(a, given), encoding="utf-8-sig") as f:
            data = json.load(f)
    except ValueError as e:
        raise Stop(f"사용성 테스트 파일을 JSON 으로 읽지 못했습니다({e})", "usability.py 머리글의 꼴로 고쳐 다시 부르십시오")
    record, problems, notes = usability.build(a.project, unit, data)
    if problems:
        raise Stop("사용성 테스트 기록으로 받지 않았습니다: " + " / ".join(problems), "화면 글만 보고 조작 단계마다 네 질문의 답을 적은 파일로 다시 부르십시오(코드와 명세를 본 AI 의 테스트는 받지 않습니다)")
    usability.append(a.project, record)
    print("\n".join(usability.result_lines(record) + [f"알림: {n}" for n in notes] + usability.approx_lines(a.project, rows)))
    print(trial_next_text(a.project, unit, [r for r in rows if unit_of(r) == unit]))
    return 0


def trial_next_text(project, unit, mine):
    """사용성 테스트 뒤 다음 할 일 글. 위험 예외 작업만 그 작업에서 써 보시게 하되 작업 리뷰를 닫은 뒤에, 나머지는 회차 끝 목록에 모은다(2026-12-08 방안 찾기: 리뷰 전에 써 보시게 해 다시 써 보셔야 했음)."""
    import code_review
    risky = [(r.get("작업 ID") or "").strip() for r in mine if code_review.risk_reason(project, r)]
    if not risky:
        return f"「{unit}」 은(는) 지금 사용자께 써 보시게 하지 않습니다 — 회차를 마칠 때 회차 리뷰를 닫은 뒤 round_trial.py list 로 한 번에 보입니다."
    held = code_review.trial_ready_problem(project, "작업", risky)
    if held:
        return f"「{unit}」 은(는) 위험 예외 작업이라 그 작업에서 써 보시게 하지만, 아직 아닙니다: {held[0]} · 할 일: {held[1]}"
    return f"이제 사용자께 써 보시게 하고, 하신 말씀을 user-trial --unit {unit} --record <말씀> 으로 남깁니다."


def cmd_usability_compare(a):
    """AI 의 사용성 짐작과 사용자가 이미 써 보고 하신 말씀을 단계마다 견주어 맞은 비율을 남긴다(T4-B096 REQ-H08-55 ~ 58). 사용자께 새로 묻지 않는다."""
    units = ledger_units(a)
    unit = a.unit.strip()
    if units and unit not in units:
        raise Stop(f"장부에 없는 작업 단위입니다: 「{unit}」", "작업 장부의 작업 단위 이름을 적어 다시 부르십시오. 장부의 작업 단위: " + " · ".join(units))
    if not a.none and not a.stuck:
        raise Stop("사용자가 막혔다고 하신 단계(--stuck <단계>…)가 없습니다", "막히신 곳이 없다고 하셨으면 --none 으로 부르십시오(사용자께서 이미 하신 말씀을 읽고 AI 가 가립니다 · 새로 묻지 않습니다)")
    fixes = [r for r in read_jsonl(a, USER_FIX) if spoken_log.is_heard(a.project, str(r.get("기록") or ""))]  # 막히셨다는 말씀은 「고칠 것 있음」 쪽에 남는다
    heard = sorted((r for r in heard_trials(a) + fixes if r.get("작업 단위") == unit), key=lambda r: str(r.get("at") or ""))
    if not heard:
        raise Stop(f"「{unit}」 을(를) 사용자가 써 본 기록이 없습니다", f"사용자께서 써 보신 말씀이 생기면 user-trial --unit {unit} --record <말씀> 으로 먼저 남긴 뒤 다시 부르십시오(이 대조는 사용자께 더 묻지 않고 이미 하신 말씀으로만 합니다)")
    record, why = usability.compare(a.project, unit, [] if a.none else a.stuck, str(heard[-1].get("기록") or ""))
    if record is None:
        raise Stop(why, f"usability-run {unit} --file <JSON> 으로 AI 사용성 테스트를 먼저 남기십시오")
    print("\n".join(usability.compare_lines(record, a.project)))
    return 0


def cmd_usability_question(a):
    """놓친 막힘이 있던 단계의 질문을 고쳐 더한다 — 다음 usability-run 부터 그 질문의 답도 받는다(T4-B096 REQ-H08-56 · 고친 질문이 알맞은지는 사람이 본다)."""
    units = ledger_units(a)
    unit = a.unit.strip()
    if units and unit not in units:
        raise Stop(f"장부에 없는 작업 단위입니다: 「{unit}」", "작업 장부의 작업 단위 이름을 적어 다시 부르십시오. 장부의 작업 단위: " + " · ".join(units))
    step, question = a.step.strip(), a.question.strip()
    if not step or not question:
        raise Stop("단계와 새 질문이 모두 있어야 합니다", "--step <단계 이름> --question <그 단계에서 더 물을 질문> 으로 다시 부르십시오")
    if question in usability.QUESTIONS:
        raise Stop("이미 묻고 있는 질문입니다", "놓친 막힘을 잡을 새 질문을 적으십시오(예: 그 단계에서 눌러야 할 곳이 한눈에 보이는가)")
    usability.add_question(a.project, unit, step, question)
    print(f"「{unit}」 의 「{step}」 단계 질문을 더했습니다: {question} — 다음 AI 사용성 테스트(usability-run)부터 이 질문의 답도 받습니다.")
    return 0


def cmd_stuck(a):
    """구현 중 채울 수 없거나 모호한 요구를 논의 단계로 돌려보내고 그 요구에 기대는 작업을 멈춘다(T4-B089 REQ-H08-26 · 28)."""
    if a.kind not in stuck.KINDS:
        raise Stop(f"「{a.kind}」 은(는) 알 수 없는 종류입니다", "--kind 는 " + " · ".join(stuck.KINDS) + " 가운데 하나로 적습니다")
    if not a.why.strip():
        raise Stop("까닭(--why)이 비어 있습니다", "어떤 점이 채울 수 없거나 모호한지 사용자가 읽을 말로 적어 다시 부르십시오")
    find_row(table_or_empty(a, PLAN)[0], "요구 번호", a.req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    rows = table_or_empty(a, LEDGER)[0]
    tasks = stuck.stopped_tasks(a.project, rows, [a.req])
    stuck.add(a.project, a.req, a.kind, a.why.strip(), tasks)
    print(stuck.user_text(a.req, a.kind, a.why.strip(), tasks))
    return 0


def cmd_unstick(a):
    """사용자와 논의해 정하신 말씀이 있으면 논의로 돌아간 요구의 멈춤을 푼다(T4-B089)."""
    check_record(a, a.record, "논의해서 정하신 말씀이 있어야 멈춤을 풉니다.", after_at=stuck.open_rows(a.project).get(a.req, {}).get("at"))  # 멈춤을 알린 뒤의 말씀
    if a.req not in stuck.open_rows(a.project):
        raise Stop(f"{a.req} 은 논의로 돌아간 요구가 아닙니다", "report 의 「논의로 돌아간 요구」 에 있는 요구 번호로 다시 부르십시오")
    stuck.release(a.project, a.req, a.record.strip())
    print(f"{a.req} 의 멈춤을 풀었습니다 — 그 요구에 기대는 작업을 다시 진행할 수 있습니다(요구 문장이 바뀌었으면 명세 승인 절차를 먼저 밟습니다).")
    return 0


def cmd_adopt(a):
    """K8 REQ-H01-39: 계획에 없던 새 일을 사용자가 채택하신 말씀을 말씀기록과 대조해 남긴다."""
    find_row(read_table(need(a, LEDGER, "checklist 를 먼저 실행하십시오"))[2], "작업 ID", a.tid, "작업", "작업장부.csv 의 작업 ID 를 확인해 다시 부르십시오")
    if not task_adopt.is_new(a.project, a.tid):
        print(f"작업 {a.tid} 은(는) 승인한 작업 계획 안의 작업이라 채택을 받지 않고 이어 갑니다(기록을 남기지 않았습니다).")
        return 0
    spoken = check_record(a, a.record, "새 일을 채택하신 말씀이 있어야 시작합니다.")
    why = idea_check.not_adopted_reason((spoken or {}).get("text") or a.record, (spoken or {}).get("판정"))
    if why:
        raise Stop(f"--record 의 말씀을 채택으로 받지 않습니다 — {why}", f"사용자께 작업 {a.tid} 을(를) 이대로 시작해도 되는지 여쭙고, 하시겠다는 말씀을 한 글자도 바꾸지 말고 적어 다시 부르십시오. {ASK_RULE}")
    task_adopt.add(a.project, a.tid, a.record.strip())
    print(f"작업 {a.tid} 의 채택 말씀을 남겼습니다 — 이제 진행 중으로 옮길 수 있습니다.")
    return 0


def cmd_cannot_verify(a):
    """확인할 수 없는 항목을 시도와 까닭과 함께 남기고 사용자께 보일 글을 낸다(T4-B091 REQ-H08-34 · 36 · 38 · 39)."""
    if not a.attempt.strip():
        raise Stop("함께 확인할 수 있는 환경을 만들어 보려고 한 시도(--attempt)가 비어 있습니다",
                   "확인할 수 없다고 하기 전에 AI 가 먼저 AI 와 사용자가 함께 확인할 수 있는 환경(예: 휴대폰이 없으면 휴대폰 화면을 흉내 내는 시험 환경)을 만들어 보고, 한 것을 --attempt 에 적어 다시 부르십시오")
    if not a.reason.strip():
        raise Stop("까닭(--reason)이 비어 있습니다", "어떤 점을 확인할 수 없는지 사용자가 읽을 말로 적어 다시 부르십시오")
    find_row(table_or_empty(a, PLAN)[0], "요구 번호", a.req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    unverifiable.add(a.project, a.req, a.attempt.strip(), a.reason.strip(), a.made_env)
    print(unverifiable.user_text(a.req, a.attempt.strip(), a.reason.strip(), a.made_env))
    return 0


def cmd_intake(a):
    """개발이 끝나기 전 · 끝난 뒤의 요청을 이번 개발의 일 · 보완 · 업데이트 · 업그레이드로 나누어 접수 기록에 남긴다(T4-B075 REQ-H07-124 · REQ-H08-31)."""
    if not a.text.strip():
        raise Stop("요청 글이 비어 있습니다", "사용자께서 하신 요청을 한 줄로 적어 다시 부르십시오")
    kind, why = wrapup.kind_for(a.project, a.upgrade)
    if kind is None:
        raise Stop(why, "개발이 끝나기 전의 요청은 --upgrade 없이 접수합니다")
    if a.upgrade:
        check_record(a, a.record, "완성된 소프트웨어에 기능을 더하는 일은 사용자께서 그렇게 말씀하신 것이 있어야 업그레이드로 접수합니다.")
    wrapup.append(a.project, wrapup.INTAKE_FILE, {"요청": a.text.strip(), "종류": kind, **({"말씀": a.record.strip()} if a.upgrade else {})})
    if kind == wrapup.THIS:
        print("요청을 이번 개발의 일로 접수했습니다 — 개발이 아직 끝나지 않았습니다(요구를 바꾸는 요청이면 변경 요청 절차를 따릅니다).")
    elif kind == wrapup.FIX:
        print("요청을 보완 · 업데이트로 접수했습니다 — 개발이 끝난 뒤의 요청입니다. 완성된 소프트웨어에 새 기능을 더하자는 요청이라면 사용자께서 하신 말씀과 함께 --upgrade 로 업그레이드로 나누어 접수합니다.")
    else:
        print("요청을 업그레이드(완성된 소프트웨어에 기능을 더하는 일)로 접수했습니다 — 이번 개발의 보완 · 업데이트와 따로 기록됩니다.")
    return 0


def cmd_notice(a):
    """만드는 도중의 진행 알림: 세 칸 가운데 하나라도 「없음」이 아닐 때만 보낼 글을 낸다. 시간 간격으로 거르지 않는다(T4-B093 REQ-H08-41)."""
    values = {"달라진 점": a.changed, "생각지 못한 문제": a.problem, "사용자가 하실 일": a.todo}
    blank = [n for n, v in values.items() if not v.strip()]
    if blank:
        raise Stop("비어 있는 칸이 있습니다: " + " · ".join(blank), "쓸 내용이 없는 칸은 「없음」이라고 적어 세 칸을 모두 채워 다시 부르십시오")
    send, text = report_fields_notice(values)
    append_jsonl(a, "진행알림기록.jsonl", {"보냄": send, **values})
    if not send:
        print("진행 알림을 보내지 않습니다 — 달라진 점 · 생각지 못한 문제 · 사용자가 하실 일이 모두 「없음」입니다. 알릴 것이 생기면 그때 보냅니다(시간 간격으로 보내지 않습니다 · 사용자가 물으시면 언제든 report 로 알립니다).")
    else:
        print("진행 알림(그대로 사용자께 보냅니다):\n" + text)
    return 0


def report_fields_notice(values):
    import report_fields  # 칸 이름과 「없음」 판정은 상황별 보고 칸 검사(report_fields)와 같은 것을 쓴다
    return report_fields.progress_notice(values)


def cmd_changed(a):
    """바뀐 파일과 관련된 요구의 통과 표시를 재확인 대상으로 되돌리고 까닭을 보인다(T3-B097 REQ-H08-61 · H09-22 · 25 · 26 · T3-B095 REQ-H09-23 · 24)."""
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, plan = read_table(path)
    tasks = read_table(need(a, LEDGER, "checklist 를 먼저 실행하십시오"))[2]
    files = [rework.project_relative(a.project, f) for f in a.files]  # 절대 경로로 알려도 프로젝트 기준 상대 경로로 견준다(회차 끝 리뷰 1 중-3)
    why_changed = a.reason.strip()
    if a.behavior_same:  # 동작이 그대로인 변경은 기계 시험이 바뀐 파일을 고친 뒤 모두 다시 통과했을 때만 되돌리지 않는다
        ok, why = rework.behavior_same_ok(a.project, files)
        if ok:
            rework.append(a.project, {"event": "keep", "파일": files, "까닭": why_changed})
            kept = [q for q in rework.related(tasks, files, split_ids) if any((r.get("요구 번호") or "").strip() == q and result_kind(r.get("결과")) == "통과" for r in plan)]
            auto_watch.remember(a.project, tasks, kept, split_ids)  # 받아 준 변경은 새 기준이다(자동 감지가 다시 되돌리지 않게)
            print("동작이 그대로인 변경으로 받아 확인 표시를 되돌리지 않았습니다(기계 시험이 바뀐 파일을 고친 뒤 모두 다시 통과함). 이 변경과 까닭은 report 에 보입니다.")
            return 0
        print(f"동작이 그대로라는 말은 받지 못했습니다: {why} — 일반 변경으로 보고 관련된 확인을 되돌립니다.")
    rel = rework.related(tasks, files, split_ids)
    if rel:  # 4회차 F4b T4-B090 REQ-H09-21: 바뀐 곳과 관련된 기계 시험을 포함해 다시 돌린다(어디까지가 관련인지는 AI 판단이라 test-run 은 늘 전부를 돌려 모자라지 않게 한다)
        print(f"다시 돌릴 기계 시험: 바뀐 곳과 관련된 요구({' · '.join(sorted(rel))})의 시험을 포함해 test-run 으로 전부 다시 돌립니다.")
    else:
        print("다시 돌릴 기계 시험: 전부(어느 요구와 관련되는지 판단할 수 없음) — test-run 으로 전부 다시 돌립니다.")
    hits = [r for r in plan if result_kind(r.get("결과")) == "통과" and (r.get("요구 번호") or "").strip() in rel]
    for r in hits:
        req = (r.get("요구 번호") or "").strip()
        rework.append(a.project, {"event": "mark", "요구": req, "까닭": rel[req], "파일": files, "이전": r.get("결과"), "바뀐 이유": why_changed})
        r["결과"] = rework.marked_text(r.get("결과"), rel[req])
    if hits:
        write_table(path, head, fields, plan)
    if not rel:  # 어느 요구와 관련되는지 판단할 수 없으면 기계 시험은 전부 다시 돌린다
        rework.append(a.project, {"event": "unknown", "파일": files, "바뀐 이유": why_changed})
        print(f"어느 요구와 관련되는지 판단할 수 없습니다({' · '.join(files)} 이(가) 어느 작업의 영향 범위에도 없음) — 기계 시험 전부를 다시 돌려야 합니다(test-run). 사용자께도 어느 확인과 관련되는지 알 수 없다고 그대로 알립니다.")
    elif not hits:
        print("관련된 요구가 아직 통과 전이라 되돌릴 확인이 없습니다.")
    else:
        print(f"바뀐 곳과 관련해 재확인 대상으로 되돌린 확인 {len(hits)}건" + (f"(바뀐 이유: {why_changed})" if why_changed else "") + ":")
        for r in hits:
            print(f"  - {r['요구 번호'].strip()}: {rel[r['요구 번호'].strip()]}")
        print("사용자께 다시 써 보시게 할 때는 달라진 부분만 짧게 써 보시면 되도록 알립니다. 그 전에 AI 사용성 테스트를 먼저 다시 합니다(usability-run) — 사람의 확인을 대신하지는 않습니다.")
        print("더 되돌릴 확인이 있으면 말씀해 주십시오 — recheck <REQ-n> --record <말씀> 으로 그대로 되돌립니다.")
    return 0


def cmd_recheck(a):
    """사용자가 되돌린 목록을 보고 더 되돌리라고 하면 그 요구를 재확인 대상으로 되돌린다(T3-B097 REQ-H09-27)."""
    check_record(a, a.record, "더 되돌리라는 것은 사용자께서 하신 말씀이 있어야 적습니다.")
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, plan = read_table(path)
    row = find_row(plan, "요구 번호", a.req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    if rework.is_marked(row.get("결과")):
        print(f"{a.req} 은 이미 재확인 대상입니다.")
        return 0
    if result_kind(row.get("결과")) != "통과":
        print(f"{a.req} 은 통과 상태가 아니라 되돌릴 확인이 없습니다(결과: {(row.get('결과') or '').strip() or '비어 있음'}).")
        return 0
    why = f"사용자가 더 되돌리라고 하심: {a.record.strip()}"
    rework.append(a.project, {"event": "mark", "요구": a.req, "까닭": why, "이전": row.get("결과"), "사용자": True})
    row["결과"] = rework.marked_text(row.get("결과"), why)
    write_table(path, head, fields, plan)
    print(f"{a.req} 을 사용자 말씀대로 재확인 대상으로 되돌렸습니다.")
    return 0


def all_done_problems(a, only=None):
    """「다 됐다」고 하기 전의 관문: 재확인 대상 · 끝나지 않은 작업 · 목표 연결 · 시험 두 갈래 · 기계 시험 전부 다시 통과를 모두 본다(T3-B097 REQ-H08-62 · T3-B092 REQ-H08-48 · T3-B095 REQ-H08-59).
    → (막는 까닭 글 목록, 사용자가 넘어가기로 한 요구, 작업 표, 검증 계획 표). 파일을 쓰지 않는다. all-done 과 단계 넘기기가 이 한 함수를 함께 부른다. only=None 은 전체(all-done · 검증 → 배포와 운영), only="dev" 는 개발 몫(개발 → 검증: 끝난 작업 · 목표 연결 · AI 사용성 테스트 · 기계 시험), only="verify" 는 검증 몫(요구마다 검증 결과 · 사람이 써 본 기록 · 재확인 대상 · 논의로 돌아간 요구) — F5g 중-4."""
    auto_sync(a)  # G4: changed 를 안 불렀어도 통과 뒤에 바뀐 파일이 있으면 아래 재확인 대상에 잡히게 먼저 되돌린다
    rows, _ = table_or_empty(a, LEDGER)
    plan, _ = table_or_empty(a, PLAN)
    problems = []

    def add(part, text):  # 개발 떠나기(dev) · 검증 떠나기(verify) 몫을 달아 모은다 — 같은 점검을 두 곳에 따로 짜지 않는다(F5g 중-4)
        if only in (None, part):
            problems.append(text)
    open_tasks = [r.get("작업 ID") for r in rows if (r.get("진행 상태") or "").strip() != "끝"]
    if open_tasks:
        add("dev", "끝나지 않은 작업이 있습니다: " + " · ".join(open_tasks))
    stale = rework.marked(plan)
    if stale:
        add("verify", "재확인 대상이 남아 있습니다: " + " · ".join(stale))
    open_reqs = [(r.get("요구 번호") or "").strip() for r in plan if result_kind(r.get("결과")) in ("실패", "실행 안 함")]
    skipped_reqs = [(r.get("요구 번호") or "").strip() for r in plan if result_kind(r.get("결과")) == "넘어감"]  # 회차 끝 리뷰 1 중-2: 사용자가 넘어가기로 한 요구는 통과가 아니다 — 통과 글에 그대로 댄다
    if open_reqs:
        add("verify", "통과하지 않은 요구가 있습니다: " + " · ".join(open_reqs))
    held = stuck.open_rows(a.project)
    if held:  # 4회차 F4b T4-B089 REQ-H08-26: 논의로 돌아간 요구가 풀리기 전에는 끝났다고 하지 않는다
        add("verify", "논의로 돌아간 요구가 있습니다(사용자와 정한 말씀을 unstick 으로 남깁니다): " + " · ".join(sorted(held)))
    if goal_link.enforced(a.project) and goal_link.unlinked(a.project, rows):
        add("dev", "목표 연결 기록이 없는 작업이 있습니다: " + " · ".join(goal_link.unlinked(a.project, rows)))
    if work_plan.flow_on(a.project):
        units = ledger_units(a)
        if not units:  # 회차 끝 리뷰 1 상-5: 작업 단위 칸이 비면 사용성 · 사람 기록 관문이 통째로 꺼지므로 통과를 말하지 않는다
            add("dev", "작업 단위가 하나도 없어 AI 사용성 테스트와 사람이 써 본 기록이 있는지 확인할 수 없습니다(작업배정.csv 의 기능 작업마다 작업 단위를 적습니다)")
        ai_units, trials = usability.units_done(a.project), heard_trials(a)
        heard = {r.get("작업 단위") for r in trials}
        no_ai = [u for u in units if u not in ai_units]
        no_human = [u for u in units if u in ai_units and u not in heard]
        if no_ai:
            add("dev", "AI 사용성 테스트 기록이 없는 작업 단위가 있습니다(개발 사항 시험 통과가 대신하지 않습니다): " + " · ".join(f"「{u}」" for u in no_ai))
        if no_human:
            add("verify", "사람이 써 본 기록이 없는 작업 단위가 있습니다(AI 사용성 테스트가 대신하지 않습니다 · 회차 끝에 round_trial.py list/batch 로 한 번에 받고 위험 예외 작업만 user-trial --unit 으로 따로 받습니다): " + " · ".join(f"「{u}」" for u in no_human))
        old_ai, old_human = [], []  # 회차 끝 리뷰 1 중-1: 바뀐 곳과 관련돼 되돌린 뒤의 사용성 테스트 · 써 본 기록이어야 한다
        for u in units:
            mark = rework.latest_mark_for(a.project, {q for r in rows if unit_of(r) == u for q in split_ids(r.get("요구"))})
            if not mark:
                continue
            if u in ai_units and usability.last_at(a.project, u) < mark:
                old_ai.append(u)
            if u in heard and max((str(r.get("at") or "") for r in trials if r.get("작업 단위") == u), default="") < mark:
                old_human.append(u)
        newest_code, code_file = rework.newest_code_time(a.project)  # E6c 리뷰 2 중-5: changed 를 안 불러도 사용자가 마지막으로 써 본 뒤에 코드가 고쳐졌으면 다시 써 보시게 한다
        last_trial = max((t for t in (rework._dt(r.get("at")) for r in trials) if t), default=None)
        last_changed = rework.last_change(a.project)
        if newest_code is not None and last_trial is not None and newest_code - last_trial > rework.SLACK and not (last_changed and last_changed + rework.SLACK >= newest_code):
            add("verify", f"사용자가 마지막으로 써 본 뒤에 코드 파일이 고쳐졌습니다({code_file}) — `changed` 로 어느 파일이 어떻게 바뀌었는지 알리고, 달라진 부분을 사용자께 다시 써 보시게 합니다(user-trial)")
        if old_ai:
            add("dev", "바뀐 곳과 관련돼 확인을 되돌린 뒤에 AI 사용성 테스트를 다시 하지 않은 작업 단위가 있습니다(usability-run): " + " · ".join(f"「{u}」" for u in old_ai))
        if old_human:
            add("verify", "바뀐 곳과 관련돼 확인을 되돌린 뒤에 사용자가 다시 써 본 기록이 없는 작업 단위가 있습니다(달라진 부분만 써 보시게 합니다 · user-trial): " + " · ".join(f"「{u}」" for u in old_human))
    since = rework.last_change(a.project)
    if not rework.passed_after(a.project, since or datetime.min):
        add("dev", "기계 시험을 전부 다시 돌려 통과한 기록이 마지막 변경 뒤에 없습니다(test-run)")
    else:  # 회차 끝 리뷰 1 상-6: changed 를 부르지 않고 코드를 고쳤어도 마지막 통과한 시험이 그 코드 고침보다 앞서면 통과시키지 않는다
        newest, which = rework.newest_code_time(a.project)
        if newest is not None and not rework.passed_after(a.project, newest):
            add("dev", f"마지막으로 통과한 기계 시험 뒤에 코드 파일이 고쳐졌습니다({which}) — changed 로 알리고 기계 시험을 전부 다시 돌려(test-run) 통과시킵니다")
    try:
        import change_request  # F24 REQ-H09-11: 방향을 정한 뒤 관계가 있다고 한 기준 · 작업 계획 · 검증 계획이 함께 바뀌어야 한다(새 꼴 분석으로 다시 시작한 경우만)
        sync = change_request.sync_problem(a.project)
        if sync:
            add("dev", sync)
    except ImportError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("progress:all_done_problems", _err)
        pass  # change_request 를 못 불러오면 방향 변경 대조 한 가지만 건너뛴다 · 같은 core 폴더의 모듈이라 설치가 깨진 때뿐이고 아래 다른 대조는 그대로 돈다
    # G4 REQ-H08-63 · G12d: 흐름을 켜지 않은 프로젝트도 — 수정 시각이 아니라 파일 내용으로 — 코드가 아닌 파일이 바뀌었거나 저장한 판이 달라졌어도 지금 판으로 돌린 전체 시험이 있어야 한다
    lacking = auto_watch.full_run_problem(a.project)
    if lacking:
        add("dev", lacking)
    return problems, skipped_reqs, rows, plan


def cmd_retract(a):
    """F5d 중-9(말 27): 잘못 적은 통과 · 완료 기록을 AI 가 스스로 「재확인 대상」 으로 되돌린다. 통과를 만드는 일이 아니라 약하게 하는 쪽이라 사용자 말씀을 요구하지 않는다 —
    그래서 기계 시험을 다시 돌리게 하는 changed 의 되돌림과 달리 「철회」 로 따로 남긴다(코드가 바뀐 것이 아니므로). 되돌린 뒤에는 all-done 이 막고, verify 로 다시 확인하면 통과가 돌아온다."""
    why = a.reason.strip()
    if not why:
        raise Stop("되돌리는 까닭(--reason)이 비어 있습니다", "무엇을 잘못 적었는지 한 줄로 적어 다시 부르십시오(사용자께도 그대로 알립니다)")
    path = need(a, PLAN, "verify-plan 을 먼저 실행하십시오")
    head, fields, plan = read_table(path)
    row = find_row(plan, "요구 번호", a.req, "요구 번호", "검증계획.csv 의 요구 번호를 확인해 다시 부르십시오")
    if result_kind(row.get("결과")) != "통과":
        print(f"{a.req} 에는 되돌릴 통과 기록이 없습니다(결과: {(row.get('결과') or '').strip() or '비어 있음'}).")
        return 0
    rework.append(a.project, {"event": "retract", "요구": a.req, "까닭": why, "이전": row.get("결과")})
    row["결과"] = f"{rework.MARK} · 잘못 적었다고 철회함({why}) · 이전 결과: {row.get('결과')}"
    write_table(path, head, fields, plan)
    print(f"{a.req} 의 통과 기록을 재확인 대상으로 되돌렸습니다. 사용자께 무엇을 잘못 적었는지 그대로 알리고, 다시 확인한 결과를 verify 로 남기면 통과가 돌아옵니다.")
    return 0


def cmd_all_done(a):
    """all_done_problems 가 막는 까닭을 내지 않으면 끝났다는 기록을 한 줄 남기고 보고한다."""
    problems, skipped_reqs, rows, plan = all_done_problems(a)
    if problems:
        raise Stop("아직 다 됐다고 할 수 없습니다 — " + " / ".join(problems), "위 항목을 채우거나 사용자께 있는 그대로 알린 뒤 다시 부르십시오(재확인 대상이 하나라도 남으면 끝났다고 하지 않습니다)")
    if skipped_reqs:
        print(f"다 됐다고 해도 됩니다(다만 사용자가 넘어가기로 한 요구 {len(skipped_reqs)}건은 통과가 아니라 넘어간 것입니다: {' · '.join(skipped_reqs)} — 사용자께 그대로 알립니다): 재확인 대상 0 · 작업 모두 끝 · 나머지 요구 통과 · 시험 두 갈래와 사람이 써 본 기록 있음 · 기계 시험 전부 다시 통과.")
    else:
        print("다 됐다고 해도 됩니다: 재확인 대상 0 · 작업 모두 끝 · 요구 모두 통과 · 시험 두 갈래와 사람이 써 본 기록 있음 · 기계 시험 전부 다시 통과.")
    fake = [q for q in (r.get("요구 번호") or "" for r in plan if result_kind(r.get("결과")) == "통과" and unverifiable.SIM in (r.get("결과") or ""))]
    if fake:  # 4회차 F4b T4-B091 REQ-H08-36: 흉내 낸 환경에서 확인한 요구는 끝 보고에서도 실제 환경의 확인과 구별한다
        print(f"흉내 낸 환경에서 확인한 요구 {len(fake)}건({' · '.join(q.strip() for q in fake)})은 실제 환경에서 확인한 것이 아닙니다 — 사용자께 그대로 알립니다.")
    wrapup.record_finish(a.project, len(plan), len(rows), skipped_reqs, [q.strip() for q in fake])  # 4회차 F4b T4-B085 REQ-H08-30: 끝났다는 보고를 기록으로 남긴다 · 별도 평가 단계(인수)는 없다
    print(wrapup.finish_text())
    return 0


def print_two_tracks(a, rows, plan):
    """시험 두 갈래(개발 사항 시험 · AI 사용성 테스트 · 사람이 써 본 결과)를 따로 세고, 개발 사항 시험만 통과한 작업 단위를 문제로 보인다(3회차 E4 T3-B092 REQ-H08-37 · 47 · 48)."""
    units, ai_units, ai_count = ledger_units(a), usability.units_done(a.project), len(usability.read(a.project))
    if not units and not ai_count:
        return
    kinds = {r.get("요구 번호"): result_kind(r.get("결과")) for r in plan}
    fixes = read_jsonl(a, USER_FIX)
    print(f"시험 두 갈래: 개발 사항 시험 통과 {sum(1 for k in kinds.values() if k == '통과')}건 · AI 사용성 테스트 {ai_count}건 · 사람이 써 본 확인 {len(heard_trials(a))}건 · 사람이 써 보고 고칠 것 있다고 한 것 {len(fixes)}건")
    print("  개발 사항 시험 통과 · AI 사용성 테스트 · 사람이 써 본 결과는 서로를 대신하지 않습니다(앞의 시험을 통과해도 뒤의 시험을 한 것이 아닙니다).")
    for r in fixes:
        print(f"  고칠 것 있음{' 「' + r['작업 단위'] + '」' if r.get('작업 단위') else ''}: {r.get('기록')}")
    passed_units = [u for u in units if {q for r in rows if unit_of(r) == u for q in split_ids(r.get("요구"))} and all(kinds.get(q) == "통과" for r in rows if unit_of(r) == u for q in split_ids(r.get("요구")))]
    lacking = [u for u in passed_units if u not in ai_units]
    if lacking:
        print("문제: 개발 사항 시험은 통과했지만 AI 사용성 테스트 기록이 없는 작업 단위 — " + " · ".join(f"「{u}」" for u in lacking)
              + " · usability-run <작업 단위> --file <파일> 로 먼저 남깁니다(개발 사항 시험 통과가 사용성 시험을 대신하지 않습니다)")


def print_closing_lines(a, plan):
    """4회차 F4b T4-B091 · B089: 흉내 낸 환경의 확인을 따로 이름으로 · 확인할 수 없는 항목 · 논의로 돌아간 요구(report · round-report 가 같은 글로 낸다)."""
    for line in unverifiable.environment_lines(plan, result_kind) + unverifiable.report_lines(a.project, plan, result_kind) + stuck.report_lines(a.project):
        print(line)


def _unavailable(what, error):
    """보고에 덧붙이는 줄을 만들지 못했을 때 그 줄이 빠졌다는 것을 알리는 글(줄이 없으면 「해당 없음」 으로 읽히지 않게 · 보고 자체는 막지 않는다)."""
    return f"{what}: 확인 못 함({type(error).__name__}) — 이 줄을 만들다 오류가 나서 빠졌습니다. 없다는 뜻이 아닙니다"


def print_skipped(a):
    """건너뛴 단계가 있으면 한 줄로 보인다(없으면 아무것도 내지 않음 · 리뷰 1 상-4). 못 읽어도 보고를 막지 않는다."""
    try:
        from stage_guard import skipped_notice
        line = skipped_notice(a.project)
        if line:
            print(line)
    except Exception as e:  # 보고의 한 칸을 못 만들면 못 만들었다고 알리고 나머지 보고를 이어 간다
        print(_unavailable("건너뛴 단계 알림", e))


def heard_trials(a):
    """사용자써봄.jsonl 의 줄 가운데 말씀기록의 실제 말씀에서 나온 것만(말씀기록이 없으면 모두 · 리뷰 1 상-2)."""
    return [r for r in read_jsonl(a, USER_TRIAL) if spoken_log.is_heard(a.project, str(r.get("기록") or ""))]


def cell_line(cells):
    """네 칸 숫자 한 줄(report · round-report 가 같은 글로 낸다 · 숫자는 trust.count 에서 옴)."""
    return f"사람 확인 {cells['사람 확인']} · 다른 AI 확인 {cells['다른 AI 확인']} · 만든 AI 만 확인 {cells['만든 AI 만 확인']} · 확인 못 함 {cells['확인 못 함']}"


TEST_NAME = re.compile(r"\btest_\w+\.\w+|\b\w+_test\.\w+|\b\w+\.(?:test|spec)\.\w+")  # 산출물 칸에 적힌 시험 파일 이름 꼴


# shortcut: 산출물 칸의 시험 이름은 글자 꼴만 본다(그 시험 파일이 정말 있고 그 요구를 확인하는지는 못 봄), 고칠 때 = 지어 적은 이름이 실제로 나올 때 시험 실행 기록과 대조한다
def three_layers(rows, plan, cell_reqs):
    """요구마다 세 층 가운데 어디까지 왔는지 센다(2026-11-25 · 방향분석 8-4 · 새 장부 없이 옛 자료로): 써 보심 = 사람 확인 칸 · 기계가 확인함 = 다른 AI 확인 · 만든 AI 만 확인 칸 · 만들었음 = 그 요구의 작업이 모두 끝.
    rows = 작업 장부 줄 · plan = 검증 계획 줄 · cell_reqs = trust.count 의 「칸 요구」. → (보고에 낼 줄 목록, 층 → 요구 번호 목록). 요구는 가장 높은 층 하나에만 센다."""
    cell_of = {q.split(" ")[0]: cell for cell, reqs in (cell_reqs or {}).items() for q in reqs}
    layers = {"써 보심": [], "기계가 확인함": [], "만들었음": [], "아직": []}
    for r in plan:
        req = (r.get("요구 번호") or "").strip()
        tasks = [t for t in rows if req in (t.get("요구") or "").split()]
        if cell_of.get(req) == "사람 확인":
            layers["써 보심"].append(req)
        elif cell_of.get(req) in ("다른 AI 확인", "만든 AI 만 확인"):
            layers["기계가 확인함"].append(req)
        elif tasks and all((t.get("진행 상태") or "").strip() == "끝" for t in tasks):
            layers["만들었음"].append(req)
        else:
            layers["아직"].append(req)
    if not plan:
        return [], layers
    ai = [r for r in plan if "AI 시험" in (r.get("확인 주체") or "")]
    named = sum(1 for r in ai if TEST_NAME.search(r.get("산출물") or ""))
    return [f"세 층(요구 {len(plan)}개): 써 보심 {len(layers['써 보심'])} · 기계가 확인함 {len(layers['기계가 확인함'])} · 만들었음 {len(layers['만들었음'])} · 아직 만들지 않음 {len(layers['아직'])}"
            " — 「기계가 확인함」 은 시험 · 판정이 통과했다는 뜻이고 요구가 채워졌다는 뜻이 아닙니다 · 「완료」 는 써 보심 뒤에만 씁니다",
            f"AI 시험 요구 {len(ai)}개 가운데 산출물 칸에 시험 이름이 적힌 것 {named}개(적히지 않은 요구는 어느 시험이 확인하는지 기록으로 알 수 없습니다)"], layers


def cmd_report(a):
    rows, no_ledger = table_or_empty(a, LEDGER)
    print_skipped(a)  # 리뷰 2 상-3: 건너뛴 단계 줄을 먼저 · 장부가 없어도 보고를 이어 간다
    plan, no_plan = table_or_empty(a, PLAN)
    for note in (no_ledger, no_plan):
        if note:
            print(note)
    if goal_link.enforced(a.project):  # 3회차 E4 T3-B001 REQ-H01-03: 연결 기록이 없는 작업은 「목표를 이루는 일」로 세지 않는다
        bare = goal_link.unlinked(a.project, rows)
        print(f"목표를 이루는 일: {len(rows) - len(bare)} / {len(rows)} · 목표 연결 기록이 없는 작업: {len(bare)}" + (" — " + " · ".join(bare) if bare else ""))
    if os.path.exists(path_in(a, work_plan.OLD_MARK)) and not work_plan.flow_on(a.project):  # G4 REQ-H08-48: 호환을 위해 꺼 둔 옛 꼴 프로젝트임을 알린다
        print("알림: 이 프로젝트는 3회차 규칙이 생기기 전에 설치한 옛 꼴이라 구현 차례 · 확인 범위 표 · 사용성 관문 · 코드 쓰기 작업 관문이 꺼져 있습니다(옛꼴프로젝트.json). 켜려면 사용자 허락을 받은 뒤 사람이 흐름켬.json 을 만들어야 합니다.")
    states = [r.get("진행 상태") for r in rows]
    print(f"작업: 할 일 {states.count('할 일')} · 진행 중 {states.count('진행 중')} · 끝 {states.count('끝')}")
    marked = sum(1 for r in plan if (r.get("결과") or "").startswith("완료"))
    try:
        import trust  # T2-F01 REQ-H08-94: 보고의 숫자는 프레임워크가 센다(trust 가 progress 를 부르지 않아도 되게 함수 안에서 불러 순환을 피함)
        counted = trust.count(a.project)
        print(f"요구: 완료 {counted['요구']['완료']} / {counted['요구']['전체']}")
        print(f"완료 표시 {marked}")
        print(f"작업 끝(기록으로 셈) {counted['작업']['기록 끝']} · 장부 표시 {counted['작업']['장부 끝']}")
        print(f"어긋남 {counted['어긋남']}")
        gaps = trust.spec_gaps(a.project)  # 고치기 2회째 중-9: 명세는 그대로 두고 프로그램만 고친 일은 보고에 남는다
        if gaps:
            print(f"명세 미반영 {len(gaps)}건: " + " · ".join(str(g.get('내용') or '') for g in gaps) + " — 명세와 코드가 어긋난 채입니다. 사용자께 그대로 알립니다.")
        print(f"막는 정도 {counted['조임']['정도']} · 되돌림 · 거부 {counted['조임']['되돌림 · 거부']}")  # T2-F03 REQ-H08-128 · 129
        cells = counted["요구"]["네 칸"]  # T2-F02 REQ-H08-91 · 92 · 93: 통과를 누가 확인했는지 네 칸 · 흉내 낸 환경 · 확인 못 함 까닭
        print(cell_line(cells))
        for line in three_layers(rows, plan, counted["요구"]["칸 요구"])[0]:  # 2026-11-25 · 방향분석 8-4: 「완료」 를 한 낱말로 말하지 않고 세 층으로 보고한다
            print(line)
        if counted["요구"]["흉내"]:
            print(f"흉내 낸 환경에서 확인 {counted['요구']['흉내']}")
        for r in counted["요구"]["확인 못 함 까닭"][:5]:
            print(f"  확인 못 함 {r['요구']}: {r['까닭']}")
    except Exception as e:  # 세지 못해도 보고는 막지 않는다 · 다만 못 셌다고 알리고 오류기록에 남긴다(REQ-H07-71: 대체 숫자를 말없이 보이지 않는다)
        import error_log
        error_log.note(__name__, e)
        print(_unavailable("요구 숫자(완료 · 작업 끝 · 어긋남 · 막는 정도 · 네 칸)", e))
        print(f"요구: 완료 {marked} / {len(plan)} (기록으로 세지 못해 검증 계획의 완료 표시만 센 값입니다 · 확인된 숫자가 아닙니다)")
    kinds = [result_kind(r.get("결과")) for r in plan]  # 요구마다 통과 · 실패 · 실행 안 함 · 넘어감 따로(REQ-H08-27)
    print(f"요구 결과: 통과 {kinds.count('통과')} · 실패 {kinds.count('실패')} · 실행 안 함 {kinds.count('실행 안 함')} · 넘어감 {kinds.count('넘어감')}"
          + (f" · 재확인 대상 {kinds.count(rework.MARK)}" if kinds.count(rework.MARK) else ""))
    for line in rework.report_lines(a.project, plan):  # 3회차 E4 T3-B097 REQ-H09-26: 바뀐 곳 때문에 되돌린 확인과 까닭
        print(line)
    try:
        import bug_fix  # 회차 끝 리뷰 2 중-1: 고치지 않고 버린 버그는 보고에 반드시 나온다(사용자가 버려진 줄 모른 채 저장 기록을 믿지 않게)
        gone = bug_fix.dropped(a.project)
    except ImportError as e:  # 버린 버그 목록을 못 불러오면 없는 것처럼 지나가지 않고 못 보였다고 알린다(2026-11-20 REQ-H07-71)
        gone = []
        print(_unavailable("버린 버그 목록", e))
    if gone:
        print(f"버린 버그 {len(gone)}건(고치지 않고 버리기로 한 것): " + " · ".join(f"{r.get('버그')}({r.get('까닭')} · 사용자 말씀: {r.get('말씀')})" for r in gone))
    deployed = sum(1 for r in read_jsonl(a, VERSIONS) if r.get("event") == "deployed")  # 기술 검증 · 사람 확인 · 배포 승인은 서로 대신하지 않는다(REQ-H08-06 · 07)
    print(f"기술 검증 {kinds.count('통과')} · 사람 확인 {len(heard_trials(a))} · 배포 승인 {deployed}")
    print_unit_counts(a, rows, plan)
    print_two_tracks(a, rows, plan)
    print_closing_lines(a, plan)
    for line in (usability.total_line(a.project), wrapup.counts_line(a.project), wrapup.finish_line(a.project)):  # 4회차 F4b T4-B096 REQ-H08-55 · 57 / T4-B075 / T4-B085: 맞은 비율 · 접수 종류 · 개발 끝
        if line:
            print(line)
    tested = {r.get("작업") for r in read_jsonl(a, TEST_FIRST)}
    missing = [r.get("작업 ID") for r in rows if r.get("작업 ID") not in tested]
    if missing:
        print("시험 먼저 기록 없음: " + ", ".join(str(m) for m in missing))
    print(f"실행 기록 {len(read_jsonl(a, RUN_LOG))}")
    for line in piece_lines(a.project):
        print(line)
    trials = heard_trials(a)
    if trials:
        print(f"사용자가 써 본 기록 {len(trials)}건 · 마지막: {trials[-1]['기록']}")
    else:
        print("사용자가 써 본 기록 없음")
    try:
        from change_request import sync_notice  # 2회차 D20 REQ-H09-11: 다시 시작 뒤 기준 · 작업 계획 · 검증 계획 가운데 일부만 바뀌었으면 알린다
        notice = sync_notice(a.project)
        if notice:
            print(notice)
    except Exception as _err:  # 알림을 못 만들어도 보고는 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        pass
    rounds = list(dict.fromkeys(round_of(r) for r in rows if round_of(r)))  # 장부에 회차가 정해져 있으면 지금 회차(끝나지 않은 작업이 있는 첫 회차 · 모두 끝났으면 마지막 회차)의 요약을 끝에 붙인다
    if rounds:
        now_round = next((x for x in rounds if any(r.get("진행 상태") != "끝" for r in rows if rnd(round_of(r)) == rnd(x))), rounds[-1])
        print(f"\n지금 회차 요약({now_round}):")
        show_round_report(a, now_round)
    return 0


# shortcut: 코드 낱말을 로마자 낱말 · 파일 확장자 · 「토큰 · 캐시」 로만 가른다(한글로 쓴 내부 용어는 놓침), 고칠 때 = 한글 내부 용어가 사용자 부분에 남은 일이 실측될 때 낱말을 더한다
REPORT_JARGON = re.compile(r"[\w./\\-]*\w\.(?:py|jsonl|json|csv|md|txt)\b|(?<![A-Za-z])(?!REQ-)[A-Za-z]{3,}[A-Za-z0-9_\-]*|토큰|캐시")  # 로마자 세 글자부터(작업 번호 T-2 · 작업 단위 U1 · 요구 번호는 남김 = 옛 시험 e4 GoalLinkB001)
DETAIL_NOTE = " (자세한 것은 아래 「상세:」)"


def plain_report(text):
    """REQ-H02-02(2026-11-23 판정): 보고 글의 사용자 부분에서 명령 · 파일 이름 · 환경 변수 · 오류 이름을 빼고 쉬운 말만 남긴다. 뺀 줄의 전문은 끝의 「상세:」 아래에 그대로 둔다."""
    user, detail = [], []
    for line in text.split("\n"):
        if not REPORT_JARGON.search(line):
            user.append(line)
            continue
        detail.append(line)
        short = re.sub(r"\([^()]*\)", lambda m: "" if REPORT_JARGON.search(m.group()) else m.group(), line)
        hit = REPORT_JARGON.search(short)
        if hit:
            short = short[:hit.start()].rstrip(" ·:—-(「,") + DETAIL_NOTE
        user.append(short if len(short.strip()) > len(DETAIL_NOTE) + 2 else "알림 한 줄" + DETAIL_NOTE)
    return "\n".join(user) + ("\n상세:\n" + "\n".join(detail) if detail else "")


def cmd_report_plain(a):
    """report 명령: 보고 본문(cmd_report)을 모아 사용자 부분과 「상세:」 로 나눠 보인다."""
    import contextlib
    import io
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            return cmd_report(a)
    finally:
        print(plain_report(buf.getvalue().rstrip("\n")))


def main(argv=None):
    p = Parser(prog="progress.py")
    sub = p.add_subparsers(dest="cmd")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=DEFAULT_PROJECT, help="프로젝트 폴더(적지 않으면 프레임워크 폴더 바로 위)")
    t = sub.add_parser("task", parents=[common])
    t.add_argument("tid")
    t.add_argument("state")
    v = sub.add_parser("verify", parents=[common])
    v.add_argument("req", nargs="+")  # 같은 증거로 확인한 요구 여러 개를 한 번에(2026-12-10: 36개를 하나씩 부름)
    v.add_argument("--method", required=True)
    v.add_argument("--result", required=True)
    v.add_argument("--evidence", required=True)
    v.add_argument("--record", default="")
    v.add_argument("--simulated", action="store_true")
    vo = sub.add_parser("verify-output", parents=[common])  # G10b TG10-03
    vo.add_argument("req")
    vo.add_argument("--output", required=True)
    sk = sub.add_parser("skip", parents=[common])
    sk.add_argument("req", nargs="+")  # 한 질문으로 여쭌 요구 여러 개를 한 번에
    sk.add_argument("--record", required=True)
    d = sub.add_parser("done", parents=[common])
    d.add_argument("req", nargs="+")
    tf = sub.add_parser("test-first", parents=[common])
    tf.add_argument("tid")
    tf.add_argument("--log", required=True)
    rl = sub.add_parser("run-log", parents=[common])
    rl.add_argument("unit")
    rl.add_argument("--log", required=True)
    rl.add_argument("--round", default="")
    rl.add_argument("--summary", default="")
    ut = sub.add_parser("user-trial", parents=[common])
    ut.add_argument("--record", required=True)
    ut.add_argument("--unit", default="")
    ut.add_argument("--new-only", action="store_true")
    ut.add_argument("--seen", default="")  # 사진만 보내신 말씀일 때 AI 가 그 사진에서 읽은 것
    ut.add_argument("--result", choices=TRIAL_RESULTS, default="")
    ut.add_argument("--round", default="")
    uc = sub.add_parser("user-check", parents=[common])
    uc.add_argument("action", choices=("add", "list"))
    uc.add_argument("text", nargs="?", default="")
    uc.add_argument("--round", default="")
    rr = sub.add_parser("round-report", parents=[common])
    rr.add_argument("round")
    rr.add_argument("--sessions", type=int, default=0)
    rcl = sub.add_parser("round-close", parents=[common])  # F21 REQ-H07-207: 회차 닫기(써 보실 것 목록 · 회차 보고 · 빠진 단계)
    rcl.add_argument("round")
    rcl.add_argument("--sessions", type=int, default=0)
    gl = sub.add_parser("goal-link", parents=[common])
    gl.add_argument("tid")
    gl.add_argument("--goal", required=True)
    gl.add_argument("--reason", required=True)
    pr = sub.add_parser("piece-result", parents=[common])
    pr.add_argument("device")
    pr.add_argument("--result", required=True, choices=["됨", "안 됨"])
    pr.add_argument("--evidence", required=True)
    sub.add_parser("goal-show", parents=[common])
    ch = sub.add_parser("changed", parents=[common])
    ch.add_argument("files", nargs="+")
    ch.add_argument("--reason", default="")
    ch.add_argument("--behavior-same", action="store_true")
    rc = sub.add_parser("recheck", parents=[common])
    rc.add_argument("req")
    rc.add_argument("--record", required=True)
    rt = sub.add_parser("retract", parents=[common])  # F5d 중-9
    rt.add_argument("req")
    rt.add_argument("--reason", default="")
    sub.add_parser("all-done", parents=[common])
    sk2 = sub.add_parser("stuck", parents=[common])  # 4회차 F4b T4-B089
    sk2.add_argument("req")
    sk2.add_argument("--kind", required=True)
    sk2.add_argument("--why", required=True)
    us2 = sub.add_parser("unstick", parents=[common])
    us2.add_argument("req")
    us2.add_argument("--record", required=True)
    ad = sub.add_parser("adopt", parents=[common])  # K8 REQ-H01-39
    ad.add_argument("tid")
    ad.add_argument("--record", required=True)
    cv = sub.add_parser("cannot-verify", parents=[common])  # 4회차 F4b T4-B091
    cv.add_argument("req")
    cv.add_argument("--attempt", required=True)
    cv.add_argument("--reason", required=True)
    cv.add_argument("--made-env", action="store_true")
    ik = sub.add_parser("intake", parents=[common])  # 4회차 F4b T4-B075
    ik.add_argument("text")
    ik.add_argument("--upgrade", action="store_true")
    ik.add_argument("--record", default="")
    uc2 = sub.add_parser("usability-compare", parents=[common])  # 4회차 F4b T4-B096
    uc2.add_argument("unit")
    uc2.add_argument("--stuck", nargs="*", default=[])
    uc2.add_argument("--none", action="store_true")
    uq = sub.add_parser("usability-question", parents=[common])
    uq.add_argument("unit")
    uq.add_argument("--step", required=True)
    uq.add_argument("--question", required=True)
    nt = sub.add_parser("notice", parents=[common])  # 4회차 F4b T4-B093
    nt.add_argument("--changed", required=True)
    nt.add_argument("--problem", required=True)
    nt.add_argument("--todo", required=True)
    ust = sub.add_parser("usability-start", parents=[common])  # F22 REQ-H08-53
    ust.add_argument("unit")
    us = sub.add_parser("usability-run", parents=[common])
    us.add_argument("unit")
    us.add_argument("--file", required=True)
    sub.add_parser("test-run", parents=[common])
    ct = sub.add_parser("check-tests", parents=[common])
    ct.add_argument("--files", nargs="*", default=None)
    ct.add_argument("--strict", action="store_true")
    sub.add_parser("report", parents=[common])
    a = p.parse_args(argv)
    if a.cmd is None:
        sys.stderr.write(USAGE + "\n")
        return 2
    if not os.path.isdir(a.project):
        return refuse("프로젝트 폴더를 찾지 못했습니다", "--project 에 적은 폴더 경로를 확인하십시오")
    funcs = {"task": cmd_task, "verify": each_req(cmd_verify), "verify-output": cmd_verify_output,"skip": cmd_skip, "done": each_req(cmd_done), "test-first": cmd_test_first,
             "run-log": cmd_run_log, "user-trial": cmd_user_trial, "test-run": cmd_test_run, "report": cmd_report_plain, "check-tests": cmd_check_tests,
             "user-check": cmd_user_check, "round-report": cmd_round_report, "round-close": cmd_round_close,"goal-link": cmd_goal_link, "piece-result": cmd_piece_result,"goal-show": cmd_goal_show, "usability-run": cmd_usability_run, "usability-start": cmd_usability_start,"changed": cmd_changed, "recheck": cmd_recheck, "retract": cmd_retract, "all-done": cmd_all_done,
             "stuck": cmd_stuck, "unstick": cmd_unstick, "adopt": cmd_adopt, "cannot-verify": cmd_cannot_verify, "intake": cmd_intake, "usability-compare": cmd_usability_compare, "usability-question": cmd_usability_question, "notice": cmd_notice}
    try:
        return funcs[a.cmd](a)
    except Stop as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return refuse(e.why, e.how)
    except ledger_io.LedgerEncodingError as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return refuse(str(e), "저장 방식을 바꾼 뒤 같은 명령을 다시 부르십시오")


if __name__ == "__main__":
    sys.exit(main())
