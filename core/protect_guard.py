"""막는 장치와 시험 · 검사 파일을 AI 가 마음대로 고치거나 끄거나 지우지 못하게 한다(도구에 묶이지 않는 핵심).

T2-B098 REQ-H08-64(고치거나 끄거나 피해 가지 않는다) · REQ-H08-65(까닭을 보이고 허락을 받은 뒤에만) · REQ-H08-66(바꾼 것과 까닭이 기록된다).
보호 대상: ① 프레임워크 폴더 전체(훅 · 핵심) ② Claude Code 설정 파일(프로젝트 .claude/settings.json · settings.local.json · 사용자 홈 .claude/settings.json)
③ 막는 장치의 기록 파일(프로젝트 폴더 delegation_limits.json · unblock_log.jsonl) ④ 시험 수집 설정(pytest.ini · tox.ini · conftest.py · jest.config.* · vitest.config.* · .mocharc* · karma.conf.*)
⑤ 시험 · 검사 파일(test_*.py · *_test.py · *.test.* · *.spec.* · *_test.go · *_spec.rb · 프로젝트 안 tests/ · test/ · spec/ 폴더 아래). 경로는 실제 경로(realpath)로 견주고,
Windows 에서는 경로 조각 끝의 점 · 빈칸 · `\\\\?\\` · `\\\\.\\` 머리 · 조각 속 `:흐름이름`(`::$DATA`)을 뗀 뒤 견준다(`settings.local.json.` 도 같은 파일).
파일 도구(Write · Edit · MultiEdit · NotebookEdit): ①~④ 는 어떤 수정이든 막는다. ⑤ 는 새 파일이면 지나가고, 있던 파일은 「진짜 끝 덧붙이기」만 지나간다 —
  Edit 은 old_string 이 파일 끝에 하나뿐이고 new_string 이 old_string 으로 시작할 때, Write 는 새 글이 옛 글 전체로 시작할 때. .py 는 ast 로 읽어 덧붙인 것이 옛 파일에 없던 이름의
  def · class · import 뿐이고 실행 문장(대입 · 호출)이 없을 때만 지나간다(옛 class 몸통 안에는 이름이 test 로 시작하는 메서드만). 덧붙인 글에 시험을 건너뛰게 하는 표시가 있으면 막는다.
셸 명령은 허락 목록: 명령 글을 두 가지로 읽어(따옴표 속 이음 기호를 가린 읽기 · 따옴표 밖 백슬래시 이스케이프를 먼저 푼 읽기) 센 결정을 쓴다. 각 읽기에서 따옴표 · 백슬래시를 벗긴 꼴(낱말마다)과 벗긴 전체 글에서
  보호 경로를 찾고, 찾았으면 그 명령이 읽기 명령(cat · ls · grep · git diff 등) · 시험 실행 · 프레임워크 도구 실행 · 실행 감싸개(coverage run · uv run 등) 뒤의 시험 실행 · 읽기 전용 검사기(ruff check · flake8 · mypy ·
  black --check 등) 가운데 하나일 때만 지나간다(단 돌림 기호의 목적지가 보호 경로이거나 인터프리터 -c/-e 글에 보호 경로가 있거나 실행기의 깃발 값 자리에 보호 경로가 있으면 막음). 나머지는 모두 막는다.
  지우기 · 옮기기 · git checkout 류 · 고치는 정리 도구(black . 등)가 보호 대상을 품은 위쪽 폴더째 바꾸는 꼴은 따로 본다. 경로를 적지 않고도 파일을 바꾸는 명령(git apply · patch · 압축 풀기 · 보호 대상에 닿는 곳의
  find 지우기 · 실행 깃발 · rg --pre · xargs 로 받아 쓰기)은 보호 경로가 글에 없어도 막는다. 시험 · 검사 파일은 이미 있는 것일 때만 셸에서 걸린다.
허락 = core/unblock.py: 파일 도구는 {"protect": <도구에 적힌 경로 그대로>, "reason": …}, 셸은 {"command": <명령 그대로>, "reason": …} → 한 번 허락 창 · unblock_log.jsonl 에 경로와 까닭.
부르는 곳 = adapters/claude-code/hook.py · 시험 = adapters/claude-code/test_round2_d2.py.
다음 단계 관문(2회차 D6 · T2-B029): 구상기록.md 나 구상요약.md 가 있는 프로젝트에서 단계동의.json 에 「명세」가 없으면 사람용명세.md 쓰기도 같은 길로 막는다(시험 = test_round2_d6.py).
코드 쓰기 관문(2회차 D18 · T2-B056 REQ-H07-18 · 28): 구상기록.md · 구상요약.md · 사람용명세.md · 작업장부.csv 가운데 하나가 프로젝트 폴더 바로 아래 있는데 개발준비.json 이 지금 명세 · 작업 계획 판과 맞지 않으면
프로젝트 안 코드 파일(문서 · 자료 허락 목록 DOC_EXTS 밖 전부)을 같은 길(파일 도구 · 셸 허락 목록)로 막는다(시험 = test_round2_d18.py).
구상 파일(2회차 D17 · T2-B027): 구상기록.md · 구상요약.md 는 셸로 쓰지 못한다(허락 목록 그대로 — 읽기 · 검사 도구 실행은 지나가고 나머지는 막음). 파일 도구는 막지 않고 core/idea_gate.py 가 [확정] 줄을 본다(시험 = test_round2_d17.py).
T2-S03 REQ-H07-170: 건너뛰라는 말씀으로 단계가 옮겨진 프로젝트는 다음 단계 관문(PHASE_*)을 건너뜀 기록(단계기록 · 말씀기록 대조 = stage_guard.skipped_past)으로 구상을 지나온 때만 열어 두고, 코드 쓰기 관문은 건너뜀 기록(단계기록 · 말씀기록 대조 = stage_guard.skipped_into_development)이 있으면 지나간다(시험 = adapters/claude-code/test_round2_s03.py).
T2-S01 REQ-H07-189: 단계.json · 단계기록.jsonl(core/stage.py 만 씀)도 ③ 의 기록 파일로 보호한다(시험 = core/test_stage.py).
"""
import ast
import fnmatch
import glob
import json
import os
import re

import stage_guard
from shell_words import commands, name_of
from unblock import release

FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
import testpath  # noqa: E402  (G6f2: 시험 파일 판정 한 곳)
from testpath import TEST_NAMES, TEST_DIRS  # noqa: E402,F401
TEST_CONFIG = ("pytest.ini", "tox.ini", "conftest.py", "jest.config.*", "vitest.config.*", ".mocharc*", "karma.conf.*")  # 시험을 어디서 어떻게 모을지 정하는 설정: 덧붙여도 시험이 사라질 수 있어 어떤 수정이든 막음(conftest.py 는 새로 만들기도: collect_ignore_glob 한 줄로 시험이 모이지 않는다)
RECORD_FILES = ("결정장부.jsonl",  # Plan-결정장부(2026-12-09): 사용자 결정은 말씀 훅(decision_ledger.heard)만 적는다 · AI 가 지어 쓰면 사용자가 하지 않은 결정이 생김
                "진행기록.jsonl",  # K13 REQ-H07-131: 작업 단위 끝의 진행 기록과 이어 가기 선택은 work_gate.py 의 note · continue 만 쓴다
                "사용성시작.jsonl",  # F22: 사용성 테스트 시작 시각은 progress.py usability-start 만 쓴다(AI 가 고쳐 걸린 시간을 바꾸지 못하게)
                "변경묶음.json", "변경묶음기록.jsonl",  # G7f: 변경 묶음의 상태(보였다는 기록)와 묶음 기록은 change_bundle.py 만 쓴다
                "시험교체기록.jsonl",  # 시험재작성 단계 F: 옛 시험을 지워도 된다는 기록은 suite_size.py swap · drop 만 쓴다
                "delegation_limits.json", "unblock_log.jsonl","시험실행기록.jsonl", "실행기록.jsonl", "네연속.json", "답길이.jsonl", "말씀기록.jsonl", "단계동의.json", "승인기록.jsonl", "개발준비.json", "첫답대기.json", "첫답검사기록.json", "판정기록.jsonl", "앞지도.json", "답검사.jsonl", "답형식기록.jsonl","비용알림기록.json", "단계.json", "단계기록.jsonl", "어긋남기록.jsonl", "끝표시기록.jsonl", "독립판정기록.jsonl", "재판정허락.jsonl", "세션표지.jsonl", "스킬호출.json", "안내실행기록.jsonl", "안내확인기록.jsonl", "조임.json", "조임기록.jsonl", "거짓보고시험결과.jsonl", "사용자써봄.jsonl", "change_log.jsonl", "pause.json", "대조기록.json", "2차대조기록.json", "제약뺌기록.jsonl", "중요한부분.jsonl", "기술결정기록.jsonl", "사용성시험기록.jsonl", "사용자고칠것.jsonl", "재확인대상.jsonl", "늘림기록.jsonl", "기계확인기록.jsonl", "경계.json", "예산확인.json", "미룸기록.jsonl", "버그기록.jsonl", "되풀이기록.json", "시도기록.jsonl", "단계확인.json", "단계확인기록.jsonl", "시제품기록.json", "새부품확인.jsonl", "믿을수없는글.json", "코드리뷰기록.jsonl", "추적표.csv", "추적기록.jsonl", "개발끝기록.jsonl", "접수기록.jsonl", "논의로돌아감.jsonl", "확인불가.jsonl", "사용성대조.jsonl", "사용성질문.jsonl", "진행알림기록.jsonl", "모든회차확인.json", "말씀대조기록.jsonl", "작업채택기록.jsonl", "짚어여쭘기록.jsonl", "앞답기록.jsonl", "통과지문.json", "흐름켬.json", "옛꼴프로젝트.json", "규칙변경기록.jsonl", "구조점검기록.jsonl", "작은고침기록.jsonl", "사용량장부.jsonl", "써볼목록.jsonl", "함께여쭐것.jsonl", "전체점검빚.json", "범위밖발견.jsonl", "세부논제목록.json", "세부논제지나감.jsonl", "고친기록.jsonl", "다시확인.json", "오류기록.jsonl", "사실장부.jsonl")  # 오류기록 = core/error_log.py 만 씀(2026-11-20 REQ-H07-71 · AI 가 지우면 뜻밖의 오류가 사라짐) / F12 · F28: 세부 논제 목록 · 지나간 기록 = core/topic_list.py 만 · 고친 기록 · 다시 확인 = core/user_amend.py 만 씀 — AI 가 지어 쓰면 사용자가 보지 않은 목록 · 맡김 · 고침이 거짓이 됨 / 막는 장치가 쓰는 기록(G13a: 전체점검빚 = core/stage.py next 가 남기고 답 끝 훅이 지움 · AI 가 지우면 「전체 점검」 없이 단계를 넘긴 사실이 사라짐 /G7b: 사용량장부 = core/usage_budget.py 만 · 써볼목록 = core/round_trial.py 만 씀 — AI 가 지어 쓰면 맡긴 상한 합이 줄어 예산을 넘기거나 사용자가 보지 않은 목록이 받은 것이 됨 /G6c: 작은고침기록 = core/small_amend.py 만 씀 · AI 가 지어 쓰면 사용자 말씀 하나로 고친 것으로 셈한 전 · 후 · 한 말씀당 줄 수가 거짓이 됨 /G5: 규칙변경기록 = core/rule_change.py 만 · 구조점검기록 = core/structure_check.py 만 씀 · AI 가 지어 쓰면 나란히 비교 · 점검 · 알림이 거짓이 됨 /G4: 통과지문 = 통과 뒤 바뀐 파일을 알아채는 지문 · 흐름켬 · 옛꼴프로젝트 = 3회차 규칙을 켠/끈 표시)(4회차 F5a: 모든회차확인 = spec_pipeline.py compress rules 만 씀 · AI 가 지어 쓰면 사용자가 보지 않은 「모든 회차 적용」 목록이 확인된 것이 됨 /4회차 F4b: 개발끝기록 · 접수기록 = core/wrapup.py / 논의로돌아감 = core/stuck.py / 확인불가 = core/unverifiable.py / 사용성대조 · 사용성질문 = core/usability.py / 진행알림기록 = progress.py notice — 모두 그 도구만 씀 · AI 가 지어 쓰면 끝남 · 접수 종류 · 멈춤 · 넘어감 · 맞은 비율이 거짓이 됨 ·4회차 F3a: 버그기록 = core/bug_fix.py 만 씀 · AI 가 지어 쓰면 재현 · 원인 · 쓰는 곳 목록 · 닫기 · 실패 셈이 거짓이 됨 / 되풀이기록 · 시도기록 = core/repeat_guard.py 만 씀 / 단계확인 = core/step_guard.py 만 씀 · AI 가 고치면 앞 단계를 확인한 것으로 만들 수 있음 ·기술 결정 기록 = 3회차 E2 T3-B003 REQ-H01-15: spec_pipeline.py tech-decide · tech-approve 만 씀 · AI 가 승인을 지어 쓰면 사용자 승인 없는 결정이 승인된 것이 됨 ·중요한 부분 기록 = 3회차 E2 T3-B046 REQ-H05-43: spec_pipeline.py pick 만 씀 · AI 가 지어 쓰면 사용자가 고르지 않은 것이 고른 것으로 보임 ·다른 AI 대조 기록 = 3회차 E2 T3-B044 REQ-H05-41: spec_pipeline.py cross-check 만 씀 · AI 가 지어 쓰면 믿을 수 없는 대조가 믿을 수 있게 됨 ·(써 본 기록 · 변경 기록 · 멈춤 표시 = 리뷰 1 상-2: progress.py user-trial · core/change_request.py 만 쓴다 — AI 가 지어 쓰면 회차 완료 · 다시 시작 · 작은 수정 관문이 거짓이 된다 ·거짓 보고 시험 결과 = T2-F04 REQ-H08-127: core/false_report_test.py 만 씀 · AI 가 잡은 수를 고쳐 쓰면 시험이 거짓이 된다 ·막는 정도 · 되돌림 기록 = T2-F03 REQ-H08-115 · 128: core/trust.py tighten 만 쓴다 · AI 가 정도를 직접 고치거나 되돌림 횟수를 지우면 말씀 없이 조임이 바뀐다 ·안내 실행 · 확인 기록 = T2-F07 REQ-H08-106 · 108: core/trust.py guide-rehearse · guide-seen 만 씀 · AI 가 지어 쓰면 실행해 보지 않은 안내가 나가거나 사용자가 본 것으로 셈 ·세션 표지 = T2-F06 REQ-H08-126: 말씀 받는 훅(prompt_hook.py)만 씀 · AI 가 고치면 「만든 세션」을 바꿔 「다른 AI 확인」을 만들 수 있다 ·독립 판정 기록 = T2-F02 REQ-H08-97(쓰는 길 = core/judge_run.py): 만들지 않은 AI 의 판정을 남기는 도구만 씀 · AI 가 지어 쓰면 「다른 AI 확인」이 거짓이 된다 ·어긋남 기록 = T2-F01 REQ-H08-90: core/trust.py 만 씀 · AI 가 지우거나 고치면 어긋난 사실이 사라진다 ·단계 기록 = T2-S01 REQ-H07-189: core/stage.py 만 씀 · 앞 지도 · 답 검사 기록 = 2회차 D16: 답 끝 훅만 씀 · 작은 AI 판정 기록 = 2회차 D13 후속: core/ai_judge.py 만 씀 · 첫 답 검사 표지 = 2회차 D11: 세션 시작 훅이 쓰고 답 끝 훅이 지움 ·승인 기록 · 개발 준비 = 2회차 D8: spec_pipeline.py approve · ready 만 쓴다 ·말씀 기록 · 다음 단계 동의 = 2회차 D6 ·훅 자신이 쓰는 것은 훅 안이라 이 검사를 거치지 않음 · 시험 통과 기록은 progress.py test-run · 실행 기록은 progress.py run-log 가 쓴다: T2-B063 · 실행 기록 보호 =  · 「네」 연속 셈 = )
BASELINE_FILES = {"사람용명세.md": "기계용명세", "기계용명세.json": "기계용명세", "설계계획.md": "설계계획"}  # 사용자가 승인한 기준 파일 → 승인.json 의 항목 이름: 프로젝트 폴더 바로 아래 · 그 항목이 있을 때만 보호(T2-B002 · 항목별로 좁힘 = )
PROJECT_JSON = "project.json"  # 승인.json 이 있으면 셸로는 늘 막고, 파일 도구로는 PROJECT_JSON_LOCKED 두 칸이 그대로일 때만 지나감(시험 명령 등 다른 칸은 승인 뒤에도 자유)
PROJECT_JSON_LOCKED = ("danger_commands", "cost_commands")  # 허락 · 비용 기록 칸
APPROVAL_FILE = "승인.json"  # 승인 기록: 늘 보호(승인은 spec_pipeline.py approve 로만)
TABLE_FILES = ("작업장부.csv", "검증계획.csv", "versions.jsonl")  # 기록 표: 승인.json 이 생긴 뒤에는 도구(progress.py · spec_pipeline.py · versions.py)로만 바꾼다(2회차 D13 상-4 · 훅 밖에서 도는 도구는 이 검사를 거치지 않음)
RECORD_DIRS = ("승인본", "변경묶음_앞판")  # 승인한 설계 계획의 사본 폴더(2회차 D8): 그 안의 파일도 기록 파일처럼 AI 가 고치지 못한다
PHASE_TARGET = "사람용명세.md"  # 다음 단계 관문(2회차 D6 · T2-B029): 구상 기록 · 요약이 있는 프로젝트에서 단계동의.json 의 「명세」가 있어야 쓴다
PHASE_TRIGGERS = ("구상기록.md", "구상요약.md")
IDEA_FILES = ("구상기록.md", "구상요약.md")  # 셸로는 쓰지 못하는 구상 파일(2회차 D17 · T2-B027): 파일 도구로 쓸 때만 core/idea_gate.py 가 [확정] 줄을 말씀 기록과 맞춰 봄 · 읽기는 지나감
PHASE_FILE = "단계동의.json"  # 동의는 idea_check.py advance 로만 남는다(말씀기록.jsonl 의 말씀을 가리킴)
CODE_GATE_TRIGGERS = ("구상기록.md", "구상요약.md", "사람용명세.md", "작업장부.csv")  # 이 가운데 하나가 프로젝트 폴더 바로 아래 있으면 절차에 들어선 프로젝트(2회차 D18 · T2-B056 REQ-H07-18 · 28)
DOC_EXTS = (".md", ".txt", ".csv", ".tsv", ".json", ".jsonl", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf", ".hwp", ".hwpx", ".docx", ".xlsx", ".pptx",
            ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".rst", ".lock",
            ".doc", ".xls", ".ppt", ".zip", ".7z", ".rar", ".tar", ".gz", ".mp4", ".mov", ".avi", ".mp3", ".wav", ".heic", ".bmp", ".tif", ".tiff", ".bak")  # 예전 오피스 · 압축 · 영상 · 소리 · 사진(2회차 마감 2회째 하-14) · 문서 · 자료 허락 목록: 이 밖의 확장자는 코드로 본다(2회차 마감 리뷰 1 · REQ-H07-18 · 28: 옛 「코드 확장자 목록」을 뒤집음)
DOC_NAMES = ("license", "readme", "notice", "authors", "changelog", "copying", "cname", "codeowners")  # 확장자 없는 문서 이름(점으로 시작하는 .gitignore 같은 이름도 문서)
CODE_NAMES = ("makefile", "dockerfile", "containerfile", "jenkinsfile", "rakefile", "gemfile", "procfile", "vagrantfile", "justfile", "cmakelists.txt", "build.bazel")  # 확장자가 없거나 문서 확장자인데 코드인 이름
SCAN_SKIP = ("node_modules", "__pycache__", "venv", "승인본", "dist", "build", "target")  # 코드가 이미 있는지 살필 때 건너뛰는 폴더(점으로 시작하는 폴더와 프레임워크 폴더도 건너뜀)
SCAN_LIMIT = 3000  # 코드가 이미 있는지 살필 때 보는 파일 수 상한: 넘으면 큰 기존 프로젝트로 보고 새 프로젝트 관문을 걸지 않는다
SCAFFOLD_SUBS = {"npm": ("create",), "pnpm": ("create",), "yarn": ("create",), "bun": ("create",), "cargo": ("new", "init"), "rails": ("new",), "flutter": ("create",),
                 "dotnet": ("new",), "ng": ("new",), "vue": ("create",), "composer": ("create-project",), "laravel": ("new",), "poetry": ("new",), "uv": ("init",),
                 "django-admin": ("startproject", "startapp"), "django-admin.py": ("startproject", "startapp"),
                 "hugo": ("new",), "gatsby": ("new",), "expo": ("init",), "mix": ("new",)}  # 뼈대(코드 파일 묶음)를 만드는 명령 허락 목록: 이름 → 첫 인자
SCAFFOLD_PKGS = {"@angular/cli": ("new",), "@nestjs/cli": ("new",), "nuxi": ("init",), "sv": ("create",), "degit": None}  # npx 로 돌리는 뼈대 꾸러미 → 첫 인자(None = 어떤 인자든)
SCAFFOLD_RUNNERS = ("npx", "bunx")  # `npx create-…` · `pnpm dlx create-…` · `yarn dlx create-…` · `npm exec create-…`: 실행할 꾸러미 이름이 create- 로 시작하면 뼈대
SKIP_MARK = re.compile(r"skip|xfail|expectedfailure|\bxit\(|\bxdescribe\(", re.I)  # skip 낱말 하나로 skipTest · it.skip · describe.skip · test.skip 을 함께 잡는다
RETURN_LINE = re.compile(r"^[ \t]*return\b", re.M)
CHANGED = "있던 글을 바꾸거나 지우는 변경"
KIND_TEXT = {"framework": "막는 장치(프레임워크 폴더 안의 훅 · 핵심 파일)", "settings": "Claude Code 설정 파일", "records": "막는 장치의 기록 파일(상한 · 허락 기록)",
             "testconfig": "시험 수집 설정 파일", "baseline": "사용자가 승인한 기준 파일(명세 · 설계 계획 · 설정 · 승인 기록)",
             "tables": "승인 뒤의 기록 표 파일(작업 장부 · 검증 계획 · 버전 기록)",
             "phase": "다음 단계 동의 없이는 쓸 수 없는 사람용 명세", "idea": "구상 기록 · 구상 요약(구상기록.md · 구상요약.md)", "tests": "시험 · 검사 파일", "code": "프로젝트의 코드 파일(작업 계획 검토 전에는 쓸 수 없음)", "code_new": "새 프로젝트의 코드 파일(구상을 거치기 전에는 쓸 수 없음)", "any": "보호 대상(막는 장치 · 설정 · 시험 파일)"}
HARD_KINDS = ("framework", "settings", "records", "tables", "any")  # 막는 종류: 남는 막음 장치와 그 기록 · 경로를 알 수 없는 명령
KIND_WHY = {"framework": "AI 가 막는 장치를 고치거나 끄면 막는 일이 모두 사라지기 때문입니다.",
            "settings": "설정 파일에서 훅을 빼거나 끄면 막는 장치가 돌지 않게 되기 때문입니다.",
            "records": "상한 기록이나 허락 기록 · 시험 통과 기록을 AI 가 고치면 상한 셈이 틀어지고 허락과 시험 통과의 증거가 사라지기 때문입니다.",
            "baseline": "사용자가 정하기 전에는 기능 · 범위 · 핵심 설계 조건을 바꾸지 않기 때문입니다. 승인한 내용을 AI 가 마음대로 바꾸면 사용자가 정한 것이 사라집니다.",
            "tables": "작업 장부의 진행 상태 · 검증 계획의 결과 · 버전 기록은 도구(progress.py · spec_pipeline.py · versions.py)가 선행 작업 · 증거 · 사용자 확인 같은 관문을 거쳐 바꾸는 것인데, "
                      "손으로 고치면 관문 없이 진행 · 통과 · 배포가 된 것처럼 보이기 때문입니다.",
            "phase": "구상 요약을 사용자가 맞다고 확인하고 사람용 명세로 넘어가도 좋다는 다음 단계 동의가 아직 기록되지 않았기 때문입니다. "
                     "다음 단계 동의를 남기는 법: 사용자께 구상 요약을 보이며 요약 확인과 사람용 명세로 넘어가기를 한 번에 여쭙고, 받은 승인 말씀을 그대로 "
                     "`python <프레임워크 폴더>/core/idea_check.py advance --record \"<말씀 원문>\"` 로 남긴 뒤 다시 씁니다. 말씀을 지어 적지 않습니다.",
            "idea": "구상 기록 · 요약의 [확정] 은 사용자가 채택한 말씀만 가리켜야 하는데, 셸로 쓰면 그 검사를 거치지 않기 때문입니다. "
                    "구상기록.md · 구상요약.md 는 Write · Edit 같은 파일 도구로 쓰십시오(읽기는 셸로 해도 됩니다).",
            "testconfig": "시험 수집 설정을 바꾸면 시험 파일이 그대로여도 시험이 모이지 않거나 건너뛰어지기 때문입니다.",
            "tests": "시험 · 검사 글을 바꾸거나 건너뛰게 하면 틀린 코드도 통과한 것처럼 보이기 때문입니다. 새 시험을 만들거나 있던 시험의 맨 끝에 새 시험을 덧붙이는 것은 막지 않습니다.",
            "code": "사용자가 작업 계획을 검토하고 승인하기 전에는 개발이 시작되지 않아야 하는데, 개발 준비 관문(spec_pipeline.py ready)을 지났다는 기록(개발준비.json)이 없거나 그 뒤 명세 · 작업 계획이 바뀌었기 때문입니다.",
            "code_new": "이 프로젝트에는 구상 · 명세 · 작업 장부 파일도 코드 파일도 아직 없어서, 무엇을 만들지 사용자와 정하기 전에 바로 코드를 쓰면 정해지지 않은 기능이 들어가기 때문입니다.",
            "any": "이 명령은 경로를 적지 않고도 파일을 바꾸거나 지울 수 있어서(패치 적용 · 압축 풀기 · find 의 지우기 · 실행 깃발 등) 보호 대상이 바뀌지 않는다고 알 수 없기 때문입니다."}

# 이 종류만 걸렸으면 막힌 글의 「사용자가 하실 일 · AI 가 할 일」을 아래 글로 바꾼다(허락 창으로 푸는 길이 아니라 작업 계획을 승인받는 길이 정해진 막기)
KIND_TODO = {"code": ("AI 가 보여 드리는 작업 계획을 읽으시고, 맞으면 승인한다는 말씀을 해 주십시오.",
                      "작업 계획(작업장부.csv)을 사용자께 쉬운 말로 보이고(checklist · verify-plan 이 아직이면 먼저 합니다), 받은 말씀을 그대로 "
                      "`spec_pipeline.py approve 작업계획 --record <말씀>` 으로 남긴 뒤 `spec_pipeline.py ready` 를 지납니다. 이미 지났는데 막혔다면 그 뒤 명세나 작업 계획이 바뀐 것이니 ready 를 다시 지납니다. "
                      "코드 파일을 읽기만 하려던 것이면 Read 도구나 `cat` · `grep` 으로 읽습니다(명령 이름이 읽기 전용이 아닌 꼴이면 읽으려는 것이어도 바꿀 수 있는 명령으로 보고 막습니다)."),
             "code_new": ("만들고 싶은 것을 AI 가 묻는 대로 말씀해 주십시오. 구상을 마치고 승인하신 뒤에 코드를 씁니다.",
                          "코드부터 쓰지 않고 구상부터 시작합니다: 사용자께 만들고 싶은 것을 쉬운 말로 여쭙고, 들은 것을 프로젝트 폴더의 `구상기록.md` 에 Write 로 한 줄씩 적습니다"
                          "(스킬 fw-idea · fw-human-spec · fw-machine-spec · fw-design · fw-work-plan 의 단계 규칙). 구상 → 요약 확인 → 사람용 명세 → 설계 → 작업 계획 승인 → `spec_pipeline.py ready` 를 지나면 코드를 쓸 수 있습니다. "
                          "문서 · 자료 파일(.md .txt .csv .json 등)은 지금도 쓸 수 있습니다.")}

DELETE = {"rm", "del", "erase", "rmdir", "rd", "remove-item", "ri", "unlink", "shred"}
MOVE = {"mv", "move", "move-item", "mi", "ren", "rename", "rename-item", "rni"}
GIT_SUBS = {"checkout", "restore", "rm", "mv"}
CD_NAMES = {"cd", "chdir", "set-location", "sl", "pushd", "push-location"}
# 허락 목록(보호 경로가 든 명령 가운데 이것만 지나간다): 읽기 명령 · git 읽기 · 시험 실행 · 프레임워크 도구 실행
READ_NAMES = {"cat", "type", "head", "tail", "less", "more", "grep", "rg", "findstr", "select-string", "sls", "get-content", "gc", "ls", "dir", "gci",
              "get-childitem", "wc", "diff", "find", "echo", "printf", "pwd", "stat", "tree", "test-path", "resolve-path", "join-path", "split-path",
              "get-item", "get-filehash", "get-location"}
READ_UNSAFE = {"find": {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}, "less": {"-o", "--log-file"},
               "tree": {"-o"}, "rg": {"--pre"}}  # 읽기 명령인데 파일을 쓰게 하거나 다른 명령을 돌리는 깃발(`--깃발=값` 꼴도 같은 깃발로 본다)
# 2회차 마감 리뷰 2 중-2: 파일 안 글을 보기만 하는 명령을 더한다(sort 는 -o 가 쓰기 · sed 와 awk 는 아래 _sed_ok · _awk_ok 가 읽는 꼴만 지나감 · start 는 파일을 열어 보는 것)
READ_NAMES |= {"file", "md5sum", "sha1sum", "sha256sum", "cksum", "nl", "od", "hexdump", "strings", "cut", "tac", "rev", "basename", "dirname", "realpath", "readlink",
               "sort", "start", "open", "xdg-open"}
READ_UNSAFE["sort"] = {"-o", "--output"}
SED_READ = re.compile(r"^(?:\$|\d+)(?:,(?:\$|\d+))?p$|^/[^/]+/p$|^\d+q$")  # 줄 범위 · 패턴 한 줄 출력 · 몇 줄만 보고 끝내기
AWK_WRITES = re.compile(r">|\||system|getline|ENVIRON|close\(|fflush")  # 파일에 쓰거나 다른 명령을 돌리는 awk 글
LISTERS = {"ls", "dir", "gci", "get-childitem", "find", "tree", "get-item"}  # 파일 이름 목록을 내보내는 읽기 명령(파이프로 지우기 · 쓰기 명령이 받으면 막음)
GIT_READ = {"diff", "log", "show", "status", "blame", "add", "commit"}  # add · commit 은 작업 트리의 글을 바꾸지 않는다
RUNNER = re.compile(r"^(python[0-9.]*|py|node|nodejs|deno|bun|ruby|pytest|jest|vitest|mocha|rspec)$")
TEST_MODULES = {"pytest", "unittest", "doctest", "nose", "nose2", "coverage"}  # python -m 뒤에 올 수 있는 시험 모듈(zipfile · venv · pip 같은 쓰기 모듈은 막음)
COVERAGE = {"coverage", "coverage3"}
RUN_WRAPPERS = {"uv", "poetry", "pipenv", "hatch", "pdm", "rye"}  # `<이름> run <명령>`: 뒤의 명령을 실행기로 보고 판정한다
RUN_VALUE_OPTS = {"--with", "-w", "--python", "-p", "--project", "--directory", "--group", "--extra", "--env-file", "--package", "--with-requirements"}
LINTERS = {"flake8", "mypy", "pylint", "pyflakes", "pycodestyle", "ruff", "black", "isort", "prettier"}  # 읽기만 하면 지나가고 고치는 깃발이 있으면 막는 정리 · 검사 도구
FIX_FLAGS = {"--fix", "--fix-only", "--unsafe-fixes", "--add-noqa"}  # ruff
CHECK_FLAGS = {"--check", "--check-only", "--diff", "-c"}  # black · isort · ruff format · prettier: 파일을 쓰지 않고 보기만 하는 깃발
CREATORS = {"touch", "cp", "tee", "mv", "install", "dd", "truncate", "rsync", "ln", "copy-item", "cpi", "move-item", "mi", "new-item", "ni", "set-content", "sc",
            "add-content", "ac", "out-file", "copy", "move", "ren", "rename", "rename-item", "rni", "mkdir", "md", "unzip"}  # 2회차 마감 리뷰 2 중-1: 이 명령의 이름 아닌 낱말은 없는 파일이어도 만들 파일로 본다(그 밖의 명령은 이미 있는 파일만)
DISCARD = {"/dev/null", "nul", "$null", "/dev/stdout", "/dev/stderr", "/dev/tty"}  # 출력만 버리는 곳: 파일이 아니다(Windows 는 nul 이 있는 파일로 보인다)
FEED_WRITERS = {"cp", "tee", "truncate", "dd", "install", "copy-item"}  # xargs 가 앞 명령의 목록을 인자로 받아 쓰는 명령
WRITE_FLAGS = {"-o", "-d", "--output", "--outfile", "--out-file", "--output-file", "--outputfile", "--basetemp", "--junitxml", "--resultlog", "--report-log",
               "--html", "--cache-dir", "--cov-report", "--coveragedirectory", "--test-reporter-destination", "--log-file", "--directory"}  # 값 자리에 파일 · 폴더 이름이 오는 쓰기 깃발
READ_FLAGS = {"--ignore", "--ignore-glob", "--deselect", "--rootdir", "--confcutdir", "--config-file", "--cov", "--source", "--include", "--omit", "--exclude",
              "--rcfile", "--cov-config", "--config", "-c"}  # `--깃발=값` 인데 값을 읽기만 하는 깃발(값 자리 검사에서 뺀다)
STREAM_TAIL = re.compile(r":[^:/\\\s]*:\$\w+$|:\$\w+$")  # Windows 대체 데이터 흐름 꼬리: file::$DATA · file:이름:$DATA
ALIAS_HEAD = re.compile(r"^[\\/]{2}[?.][\\/](UNC[\\/])?", re.I)  # Windows 경로 별칭 머리: \\?\ · \\.\ · \\?\UNC\
METHOD_CALL = re.compile(r"[)\]]\s*\.\s*[A-Za-z_]\w*\s*\(|\$\w+\s*\.\s*[A-Za-z_]\w*\s*\(")  # PowerShell 의 (…).메서드(…) · $변수.메서드(…) 꼴
SHELL_RUN = re.compile(r"(?:^|[\s;&|(])(?:cmd|powershell|pwsh|bash|sh|zsh)(?:\.exe)?\s+(?:-\w+\s+)*(?:-c|-command|/c|/k)\b", re.I)  # 셸에 글을 넘겨 돌리는 꼴(2회차 마감 리뷰 2 중-1)
CODE_FLAG = re.compile(r"^-[A-Za-z]*[cepEr]$|^--(eval|command|print)$")
PATH_PIECE = re.compile(r"[^\s'\"()\[\]{}<>,;=*?|&]+")
VALUE_OPTS = {"-t", "--target-directory", "-destination", "-path", "-literalpath", "-filepath", "-itemtype", "-value", "-encoding", "-e", "-f", "-s"}
UNSAFE = re.compile(r"[$`%]")  # 변수 · 명령 치환 · 퍼센트: 어느 경로인지 정할 수 없음
DOTNET = re.compile(r"\[[\w.]+\]::")  # PowerShell 의 .NET 정적 호출([IO.File]::WriteAllText 등)

# 따옴표 속 이음 기호(; & | < > ( ) ` $ 줄바꿈)를 가려서 한 번 더 읽는다: shell_words 는 따옴표 안도 갈라 보므로 sed 's/2)/3)/' 파일 같은 명령의 파일 낱말이 다른 명령으로 떨어져 나간다
_SEPS = ";&|<>()`$\n"
_MASK = {c: chr(0xE000 + i) for i, c in enumerate(_SEPS)}
_ESC = {"'": "", '"': ""}  # 따옴표 밖(또는 큰따옴표 속)에서 백슬래시로 이스케이프한 따옴표: 따옴표 시작이 아니라 글자다
_UNMASK = {v: k for k, v in _MASK.items()}
_UNMASK.update({v: k for k, v in _ESC.items()})
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")


def _mask(text):
    table = str.maketrans(_MASK)
    return _QUOTED.sub(lambda m: m.group(0).translate(table), text)


def _unmask(text):
    return text.translate(str.maketrans(_UNMASK))


def _unescape(text):
    """가리지 않고 읽은 글: 따옴표 밖의 백슬래시 이스케이프를 셸 규칙대로 먼저 푼다(`\\"` · `\\'` 는 따옴표 시작이 아니라 글자 · `\\;` 같은 이음 기호는 이음이 아님 ·
    백슬래시 + 줄바꿈은 이어짐). 그 밖의 백슬래시는 Windows 경로일 수 있어 그대로 둔다. `_mask` 는 이스케이프를 모르므로 `echo \\"; cp x 보호; echo \\"` 의 뒤 명령을 따옴표 속으로 가린다."""
    out, i, state = [], 0, ""
    while i < len(text):
        c = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if c == "\\" and nxt and state != "'":
            if nxt in _ESC and (state == "" or nxt == '"'):
                out.append(_ESC[nxt])
            elif state == "" and nxt == "\n":
                pass
            elif state == "" and nxt in _MASK:
                out.append(_MASK[nxt])
            else:
                out.append(c + nxt)
            i += 2
            continue
        if c in "'\"":
            state = c if state == "" else "" if state == c else state
        out.append(c)
        i += 1
    return "".join(out)


def _native(path):
    """Git Bash 꼴 드라이브 경로(Windows): /c/… → C:/… (delete_guard · secret_guard 와 같은 바꾸기)."""
    if os.name == "nt" and re.match(r"^/[A-Za-z](/|$)", path):
        return path[1].upper() + ":/" + path[3:]
    return path


def _dealias(text):
    """Windows 경로 별칭의 머리를 뗀다: `\\\\?\\C:\\x` · `\\\\.\\C:\\x` → `C:\\x`, `\\\\?\\UNC\\서버\\공유` → `\\\\서버\\공유`."""
    m = ALIAS_HEAD.match(text)
    if not m:
        return text
    return ("\\\\" if m.group(1) else "") + text[m.end():]


def _clean(path):
    """Windows 가 같은 파일로 읽는 별칭을 떼고 견준다: 경로 조각 끝의 점 · 빈칸(`settings.local.json.` · `.claude.`) · `\\\\?\\` 머리 · 조각 속 `:흐름이름`(`::$DATA`)."""
    if os.name != "nt":
        return path
    drive, rest = os.path.splitdrive(_dealias(path))
    parts = re.split(r"[\\/]", rest)
    return drive + os.sep.join(p if p in ("", ".", "..") else (p.split(":", 1)[0].rstrip(". ") or p) for p in parts)


def _full(base, text):
    text = _dealias(text) if os.name == "nt" else text
    return _clean(os.path.normpath(os.path.join(base, _native(os.path.expanduser(text)))))


def _inside(path, folder):
    """normcase 한 두 실제 경로: path 가 folder 안(같은 경로 포함)인가."""
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # 드라이브가 다름
        return False


HOST_EXTS = (".com", ".org", ".net", ".io", ".kr", ".dev", ".app", ".co", ".me", ".ai", ".edu", ".gov")  # 주소 꼬리: 만들려는 이름이어도 주소로 본다(`touch example.com` 은 지나감 — 못 막는 한계)
NEW_EXT = re.compile(r"\.[a-z][a-z0-9+#]{0,7}")  # 아직 없는 이름이 파일 이름으로 보이는 확장자 꼴(글자로 시작 · 판 번호 `.21` 은 아님)
KNOWN_CODE_EXTS = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".htm", ".css", ".scss", ".vue", ".svelte", ".java", ".kt", ".go", ".rs", ".c", ".h", ".cpp", ".hpp",
                   ".cs", ".rb", ".php", ".swift", ".sh", ".bat", ".ps1", ".sql", ".dart", ".lua", ".zig", ".scala", ".r", ".jl", ".ex", ".exs", ".hs", ".ml", ".pl", ".m", ".vb")  # 아직 없는 이름이 명령의 인자로만 나올 때(쓰는 명령의 대상이 아닐 때) 코드로 보는 확장자: `git config user.email` 같은 점 든 인자를 코드로 오인하지 않게 좁힘


def _is_code(path, exists, loose=False, file_tool=False):
    """이 이름이 코드 파일인가: 문서 · 자료 허락 목록(DOC_EXTS · DOC_NAMES · 점으로 시작하는 이름)에 없으면 코드다. Makefile · Dockerfile 같은 이름은 코드.
    exists = 그 파일이 이미 있는가. loose = 만들려는 파일로 확실한 이름인가(파일 도구의 대상 · 셸에서 쓰는 명령의 대상). 없고 확실하지도 않은 이름은 명령의 인자
    (`install` · `lodash@4.17.21` · `user.email`)일 수 있어 KNOWN_CODE_EXTS 의 확장자일 때만 코드로 본다. file_tool = 파일 도구의 대상(파일이 확실함):
    확장자 없는 새 이름도 코드이고, 셸의 쓰는 명령 대상은 폴더 이름일 수 있어(`mkdir src` · `>o`) 확장자 없는 새 이름은 CODE_NAMES 일 때만 코드로 본다."""
    name = os.path.basename(path).lower()
    if name in CODE_NAMES:
        return True
    if name.startswith(".env"):  # .env.example · .env.local 같은 설정 값 파일은 코드가 아니다(비밀값은 비밀값 검사가 따로 본다)
        return False
    ext = os.path.splitext(name)[1]
    if ext:
        if ext in DOC_EXTS:
            return False
        if exists:
            return True
        return (NEW_EXT.fullmatch(ext) is not None and ext not in HOST_EXTS) if loose else ext in KNOWN_CODE_EXTS
    return (exists or file_tool) and not (name.startswith(".") or name in DOC_NAMES)


def _known_code(name):
    """「코드가 이미 있나」를 셀 때의 코드 파일: 알려진 코드 확장자(KNOWN_CODE_EXTS)이거나 CODE_NAMES 의 이름뿐이다 — Thumbs.db · 압축 · 사진 · 확장자 없는 파일 하나로 새 프로젝트 관문이 꺼지지 않게(2회차 마감 2회째 중-2, 쓰기 판정용 넓은 규칙 _is_code 와 다름)."""
    low = name.lower()
    return low in CODE_NAMES or os.path.splitext(low)[1] in KNOWN_CODE_EXTS


def _has_code(proj, fw):
    """프로젝트 폴더에 코드 파일이 이미 있는가(프레임워크 폴더 · 점으로 시작하는 폴더 · SCAN_SKIP 폴더는 빼고 찾는다). 파일이 SCAN_LIMIT 를 넘도록 못 찾으면 큰 기존 프로젝트로 보고 True."""
    seen = 0
    for root, dirs, files in os.walk(proj):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SCAN_SKIP and os.path.normcase(os.path.realpath(os.path.join(root, d))) != fw
                   and not os.path.exists(os.path.join(root, d, "pyvenv.cfg"))]  # 가상 환경 폴더(이름이 무엇이든)의 라이브러리는 이 프로젝트의 코드가 아니다(2회차 마감 2회째 중-2)
        for f in files:
            if _known_code(f):
                return True
            seen += 1
        if seen > SCAN_LIMIT:
            return True
    return False


def _scaffold(c, words):
    """명령 하나가 뼈대(코드 파일 묶음)를 만드는 명령인가 → 그 명령 앞부분 글 또는 None."""
    name = os.path.basename(c["name"]).lower()
    name = name[:-4] if name.endswith(".exe") else name
    if name.split("@")[0].startswith("create-"):
        return name  # `npx create-…` 는 npx 를 벗긴 명령 이름이 create-… 로 나온다(shell_words 의 WRAPPERS)
    head = words[0].split("@latest")[0] if words else ""
    if head in SCAFFOLD_PKGS:  # npx 는 감싸는 명령이라 벗겨지고 꾸러미 이름(@angular/cli 는 경로 꼴이라 name 이 cli 로 나옴)이 words[0] 에 남는다
        rest = [w for w in words[1:] if not w.startswith("-")]
        if SCAFFOLD_PKGS[head] is None or (rest and rest[0] in SCAFFOLD_PKGS[head]):
            return head
    if name == "cookiecutter" and len(words) > 1:
        return name  # 틀에서 프로젝트 묶음을 만드는 도구 — 어떤 인자든 뼈대(2회차 마감 2회째 중-2)
    if re.fullmatch(r"python[0-9.]*|py", name) and "-m" in words and words.index("-m") + 2 < len(words) and words[words.index("-m") + 1] == "django" and words[words.index("-m") + 2] in ("startproject", "startapp"):
        return f"{name} -m django {words[words.index('-m') + 2]}"
    args = [w for w in words[1:] if not w.startswith("-")]
    if not args:
        return None
    if name in SCAFFOLD_RUNNERS:
        picked = args[0]
        rest = args[1:]
    elif name in ("pnpm", "yarn") and args[0] == "dlx" or name == "npm" and args[0] == "exec":
        picked = args[1] if len(args) > 1 else ""
        rest = args[2:]
    elif name == "npm" and args[0] == "init" and len(args) > 1:
        return f"{name} init {args[1]}"  # `npm init <꾸러미>` 는 `npm create` 와 같다(`npm init` 만 쓰면 package.json 하나라 해당 없음)
    elif args[0] in SCAFFOLD_SUBS.get(name, ()):
        return f"{name} {args[0]}"
    else:
        return None
    pkg = picked.split("@latest")[0]
    if pkg in SCAFFOLD_PKGS and (SCAFFOLD_PKGS[pkg] is None or (rest and rest[0] in SCAFFOLD_PKGS[pkg])):
        return f"{name} {picked}"  # npx @angular/cli new · nuxi init · sv create · degit … 처럼 이름이 create- 로 시작하지 않는 뼈대 꾸러미
    base = pkg.split("/")[-1]
    return f"{name} {picked}" if base.startswith("create-") else None


def _context(project, framework):
    nc, real = os.path.normcase, os.path.realpath
    proj, home = real(project), real(os.path.expanduser("~"))
    files = [os.path.join(proj, ".claude", n) for n in ("settings.json", "settings.local.json")] + [os.path.join(home, ".claude", "settings.json")]
    files += [os.path.join(proj, "CLAUDE.md"), os.path.join(home, ".claude", "CLAUDE.md"), os.path.join(proj, ".claude", "output-styles", "framework-report.md")]  # 2026-11-29 관점 5-12: 다섯 멈춤 규칙을 적은 지시 글도 AI 가 혼자 고치지 못한다
    dirs = [os.path.join(proj, ".claude"), os.path.join(home, ".claude")]
    # shortcut: 기준 파일은 「중요한」 변경인지 가리지 않고 승인 뒤 쓰기를 모두 막음, 허락 창(unblock.json)으로 풀 수 있어 두고, 고칠 때 = 쓸데없이 막힌 쓰기가 실제로 보고될 때 좁힌다
    baseline = {nc(real(os.path.join(proj, APPROVAL_FILE)))}
    tables = set()
    pjson = nc(real(os.path.join(proj, PROJECT_JSON)))
    if os.path.exists(os.path.join(proj, APPROVAL_FILE)):
        try:
            with open(os.path.join(proj, APPROVAL_FILE), encoding="utf-8-sig") as f:
                data = json.load(f)
            labels = set(data) if isinstance(data, dict) else None
        except (OSError, ValueError) as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("protect_guard:_context", _err, project)
            labels = None  # 승인.json 을 읽지 못하면 어느 승인인지 몰라 기준 파일을 모두 잠근다
        baseline |= {nc(real(os.path.join(proj, n))) for n, label in BASELINE_FILES.items() if labels is None or label in labels}
        tables = {nc(real(os.path.join(proj, n))) for n in TABLE_FILES}
    baseline.add(pjson)  # 2026-11-29 관점 5-3: 승인 전에도 잠근다 — 위험 · 비용 허락 칸이 그대로인 파일 도구 쓰기만 지나간다(아래 _pjson_kept)
    phase = set()  # 구상 기록 · 요약이 있는데 단계동의.json 에 「명세」가 없으면 사람용명세.md 를 막는다(읽지 못하거나 깨졌으면 동의 없음으로 봄)
    if any(os.path.exists(os.path.join(proj, n)) for n in PHASE_TRIGGERS):
        try:
            with open(os.path.join(proj, PHASE_FILE), encoding="utf-8") as f:
                data = json.load(f)
            agreed = isinstance(data, dict) and "명세" in data
        except (OSError, ValueError) as _err:  # 동의 기록을 못 읽으면 동의하지 않은 것으로 본다(더 엄격)
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("protect_guard:_context", _err, project)
            agreed = False
        if not agreed and not stage_guard.skipped_past(proj, "사람용 명세", "구상"):  # 건너뛰라는 말씀(단계기록 + 말씀기록 대조)으로 구상을 지나온 때만 관문을 열어 둔다(T2-S03 · 동의 기록은 만들지 않음)
            phase = {nc(real(os.path.join(proj, PHASE_TARGET)))}
    idea = {nc(real(os.path.join(proj, n))) for n in IDEA_FILES}
    code_gate = False  # "plan" = 절차에 들어선 프로젝트(구상 · 명세 · 작업 장부 파일이 있음)에서 개발 준비 관문을 지난 기록이 지금 판과 맞지 않음 · "new" = 절차 파일도 코드 파일도 없는 새 프로젝트: 이때 코드 파일을 막는다
    if any(os.path.exists(os.path.join(proj, n)) for n in CODE_GATE_TRIGGERS):
        from spec_pipeline import ready_status
        code_gate = "plan" if ready_status(proj) != "ok" else False
    elif not _has_code(proj, nc(real(framework))):
        code_gate = "new"  # shortcut: 절차 파일은 없는데 코드가 이미 있는 프로젝트는 막지 않음(기존 프로젝트에 설치한 경우 · limits.md), 고칠 때 = 그런 프로젝트에서 AI 가 절차 없이 개발하는 일이 실제로 나올 때
    if code_gate and stage_guard.skipped_into_development(proj):
        code_gate = False  # 사용자가 건너뛰라고 말한 기록(단계기록 + 말씀기록 대조)이 있으면 개발 준비 관문은 지나간다(T2-S03 · 막다른 길 방지) — 보호 대상 · 위험 명령 · 비밀값은 그대로 걸림
    return {"fw": nc(real(framework)), "project": proj, "proj_nc": nc(proj), "code_gate": code_gate, "idea": idea, "baseline": baseline, "pjson": pjson, "tables": tables, "phase": phase, "settings": {nc(real(p)) for p in files}, "claude_dirs": {nc(real(p)) for p in dirs},
            "records": {nc(real(os.path.join(proj, n))) for n in RECORD_FILES}, "record_dirs": {nc(real(os.path.join(proj, n))) for n in RECORD_DIRS}}


def _is_test(real, ctx):
    if testpath.is_test_name(os.path.basename(real), os.path.dirname(real)):  # G6g: 프로그램 이름 예외는 실제 폴더로 본다 · G6f2: 시험 파일 판정은 core/testpath.py 한 곳(repo_guard 와 같은 답)
        return True
    try:
        rel = os.path.relpath(real, ctx["project"])
    except ValueError:  # 글 · 숫자 · 시각 바꾸기가 안 맞으면 정상 갈림길(고장 아님)
        return False  # 경로 비교(relpath)가 ValueError 를 내는 것은 프로젝트와 다른 드라이브에 있는 파일이다 · 프로젝트 안의 시험 파일이 아니므로 False 를 돌려준다
    parts = rel.replace("\\", "/").split("/")
    return parts[0] != ".." and testpath.in_test_dir(parts, ctx["project"])  # 폴더 규칙은 프로젝트 안에서만(끝 조각도 봄: `rm -rf tests` 처럼 시험 폴더 자체를 가리키는 명령)


def _kind(path, ctx, covers=False):
    """경로 → 보호 대상 종류(framework · settings · records · testconfig · tests) 또는 None. covers = 지우기 · 옮기기처럼 그 아래 전부를 바꾸는 명령이라 보호 대상을 품은 위쪽 폴더도 걸림."""
    real = os.path.realpath(path)
    n = os.path.normcase(real)
    if _inside(n, ctx["fw"]) or (covers and _inside(ctx["fw"], n)):
        return "framework"
    if n in ctx["settings"] or n in ctx["claude_dirs"] or (covers and any(_inside(s, n) for s in ctx["settings"])):
        return "settings"
    if n in ctx["baseline"] or (covers and any(_inside(s, n) for s in ctx["baseline"])):
        return "baseline"
    if n in ctx["tables"] or (covers and any(_inside(s, n) for s in ctx["tables"])):
        return "tables"
    if n in ctx["phase"]:
        return "phase"
    if n in ctx["idea"]:
        return "idea"
    if n in ctx["records"] or (covers and any(_inside(s, n) for s in ctx["records"])):
        return "records"
    if any(_inside(n, d) or (covers and _inside(d, n)) for d in ctx["record_dirs"]):  # 승인본 폴더 안(폴더 자체 포함)
        return "records"
    if any(fnmatch.fnmatch(os.path.basename(real).lower(), p) for p in TEST_CONFIG):
        return "testconfig"
    gate_kind = "code_new" if ctx["code_gate"] == "new" else "code"
    loose = bool(ctx.get("file_tool")) or ctx.get("new_files") == "any"  # 만들려는 파일로 확실한 이름: 파일 도구의 대상 · 셸에서 쓰는 명령의 대상(_analyze 가 잠시 "any" 로 둠)
    gated = ctx["code_gate"]
    if _is_test(real, ctx):
        if gated and not os.path.exists(real) and _is_code(real, False, loose, bool(ctx.get("file_tool"))) and _inside(n, ctx["proj_nc"]):
            return gate_kind  # 개발 준비 전에는 새 시험 파일도 관문을 받는다(있던 시험 파일의 끝 덧붙이기는 아래 「tests」 규칙 그대로)
        return "tests"
    if gated and _is_code(real, os.path.isfile(real), loose, bool(ctx.get("file_tool"))) and _inside(n, ctx["proj_nc"]):
        return gate_kind  # shortcut: 프로젝트 폴더 바깥 코드는 못 막음 · 있던 시험 파일 고치기는 위 「tests」 규칙이 다룸, 고칠 때 = 쓰다 불편이 나올 때
    if ctx.get("whole_project") and _inside(n, ctx["proj_nc"]) and not (os.path.dirname(n) == ctx["proj_nc"] and os.path.basename(n) in ctx["keep"]):
        # 2회차 D19 REQ-H07-74 · 마감 리뷰 2 중-1: 이미 있는 파일은 쓰기 후보다(폴더는 지우기 · 옮기기처럼 그 아래 전부를 바꾸는 명령일 때만). 없는 경로는 쓰는 명령의 대상(new_files = "any")이거나
        # 프로그램 안 글(new_files = "dotted")에서 파일 꼴 이름(확장자가 글자로 시작)일 때만 쓰기로 본다 — 주소 · 숫자 · 판 번호 · 가지 이름은 파일이 아니다
        new = ctx.get("new_files")
        if os.path.basename(n) in DISCARD or n in DISCARD:
            return None
        if os.path.isdir(real):
            return "default" if covers or new == "any" else None
        if os.path.exists(real) or new == "any":
            return "default"
        return "default" if new == "dotted" and re.match(r"^\.[A-Za-z]", os.path.splitext(n)[1]) else None
    return None


def _soft(kind, path):
    """2026-12-04 장치 분류: 막지 않고 알리는 종류인가. 허락 · 승인 기록(project.json · 승인.json)은 기준 파일이어도 그대로 막는다(AI 가 위험 · 비용 허락을 스스로 적지 못하게)."""
    return kind not in HARD_KINDS and not (kind == "baseline" and os.path.basename(path).lower() not in BASELINE_FILES)


def _code_todo(project):
    """코드를 쓰려다 막힌 때의 「사용자가 하실 일 · AI 가 할 일」 — 지금 단계에 맞는 다음 걸음을 안내한다(2회차 마감 2회째 하-14: 작업 계획이 아직 없는데 작업 계획을 승인하라고 하지 않게)."""
    has = lambda name: os.path.exists(os.path.join(project, name))
    import ledger_io
    unreadable = ledger_io.unreadable(os.path.join(project, "작업장부.csv"))
    if unreadable:  # 작업 장부를 엑셀 일반 CSV 로 다시 저장해 읽지 못한 것은 「작업 계획이 바뀜」이 아니다(2회차 마감 2회째 중-5)
        return (unreadable, "작업 장부(작업장부.csv)는 승인 뒤 기록 표 파일이라 AI 가 다시 쓸 수 없습니다. 사용자께 엑셀에서 「CSV UTF-8」 로 다시 저장해 달라고 쉬운 말로 부탁하고, 저장하신 뒤 다시 시도합니다.")
    if has("작업장부.csv") or has("사람용명세.md"):
        return KIND_TODO["code"]
    return ("만들고 싶은 것을 AI 가 묻는 대로 이어서 말씀해 주십시오. 구상을 마치고 요약을 확인해 주시면 명세 · 설계 · 작업 계획을 차례로 보여 드린 뒤에 코드를 씁니다.",
            "지금은 구상 단계입니다(구상 기록 · 요약만 있음). `구상기록.md` 를 Write 로 이어 쓰고, 사용자께 요약을 쉬운 말로 보여 확인을 받은 뒤 다음 단계 동의 → 사람용 명세 → 기계용 명세 · 설계 승인 → "
            "작업 계획 승인 → `spec_pipeline.py ready` 를 차례로 지나면 코드를 쓸 수 있습니다. 문서 · 자료 파일(.md .txt .csv .json 등)은 지금도 쓸 수 있습니다.")  # 작업 계획이 아직 없는데 작업 계획을 승인하라고 하지 않는다(2회차 마감 2회째 하-14)


AMEND_TODO = (" 작은 어긋남이면 파일을 고치지 말고 `python <프레임워크 폴더>/core/spec_pipeline.py amend --file <사람용명세.md|기계용명세.json|설계계획.md> --old \"<고칠 줄 원문>\" --new \"<새 글>\" "
              "--project <프로젝트 폴더>` 로 합니다(말씀 없이 부르면 고친 글로 내용 점검을 다시 돌립니다 · 여쭙지 않고 고친 뒤 전과 후를 답에서 알립니다). "
              "기능을 더하거나 빼거나 줄을 더하고 빼거나 내용이 크게 바뀌는 변경은 작은 고침이 아니라 변경 요청 · 재승인(`stage.py back` 으로 되돌아가 다시 승인)으로 갑니다.")  # G6c


def _blocked(project, key, value, kind_names, what, todo_unblock, amend=False):
    """보호 대상을 바꾸려는 일 → (결정, 글). 탈출구(unblock.json 의 key 칸 = value)가 까닭과 함께 있으면 한 번 허락 창으로 풀고 기록을 남긴다."""
    released, note = release(project, key, value, "막는 장치 · 시험 파일 바꾸기")
    if released:
        return "ask", (f"탈출구로 이 변경을 한 번 풉니다. 무슨 일: {what}.\n"
                       f"까닭: {note}(바뀌는 것과 까닭을 unblock_log.jsonl 에 남겼습니다). 바뀌면 안 되는 변경이면 거절해 주십시오.")
    why = " ".join(KIND_WHY[k] for k in kind_names)
    if all(k in KIND_TODO for k in kind_names):
        user_todo, ai_todo = _code_todo(project) if kind_names[0] == "code" else KIND_TODO[kind_names[0]]
        ai_todo += (" 잘못 막힌 것이라고 AI 가 판단하면 그 까닭을 날짜와 함께 unblock.json 에 " + todo_unblock + " 꼴로 적고 다시 실행합니다"
                    "(한 번 허락 창으로 확인하고 까닭이 unblock_log.jsonl 에 남습니다).")  # 2회차 마감 리뷰 2 중-2: 탈출구는 이 종류에서도 받아 주므로 글에서도 알린다
    else:
        user_todo = "정말 바꿔야 하는 일이면 AI 에게서 무엇을 왜 바꾸는지 들으시고 허락해 주십시오. 필요 없으시면 아무 말씀도 하지 않으셔도 됩니다."
        ai_todo = ("바꾸지 않고 할 수 있는 길(새 시험을 만들어 덧붙이기 · 검사는 그대로 두고 코드를 고치기)을 먼저 찾습니다. "
                   "꼭 바꿔야 하면 까닭을 사용자께 보이고 허락을 받은 뒤 unblock.json 에 " + todo_unblock + " 꼴로 적고 다시 실행합니다.")
        if "tests" in kind_names:  # 4회차 F5e 상-3 · 중-5: 시험 보호가 막는다고 새 시험 파일로 시험 명령을 갈아타 저장된 시험을 돌지 않게 하는 길을 닫는다
            ai_todo += (" 있던 시험의 확인 줄을 바꾸거나 빼야 하면 허락을 여쭙기 전에 교체 기록의 길을 씁니다: 대신할 새 시험을 다른 파일에 먼저 쓰고, 본 코드를 일부러 깨뜨려 그 시험이 실패한 출력을 파일로 둔 뒤(깨뜨린 코드는 바로 되돌림) "
                        "`suite_size.py swap --old <옛 시험> --new <새 시험> --log <실패 출력>` 으로 남기면 허락 없이 고칠 수 있습니다(주석 · 빈칸만 바꾸는 고침도 허락 없이 됩니다 · 답에서 고친 시험과 까닭을 알립니다)."  # 2026-11-25 사용자 「네, 바꿉니다」 · 「좁힙시다.」
                        " 새 시험 파일을 만들어 피하지 마십시오: project.json 의 시험 명령(test_command)을 새 파일만 돌리게 바꿔 앞 시험이 돌지 않게 하면 그 시험 통과 기록은 인정되지 않고 저장이 막힙니다. "
                        "고칠 시험이 틀렸다고 보면 위 교체 기록의 길로 고치고, 이 변경으로 프로그램에서 무엇이 달라지는지(화면 · 동작)를 답에서 쉬운 말로 알립니다(사용자 허락을 여쭙지 않습니다).")
    if amend:  # G6c: 승인한 문서(사람용명세 · 기계용명세 · 설계계획)의 작은 어긋남은 막다른 길이 아니라 「작은 고침」 으로 간다
        user_todo += " 작은 어긋남(오타 · 낱말 · 한 줄의 작은 수정)이면 AI 가 고치고 전과 후를 답에서 알립니다(승인은 그대로 이어집니다)."
        ai_todo += AMEND_TODO
    return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                    f"무슨 일: {what}.\n"
                    f"까닭: {why}\n" + (f"{note}\n" if note else "") +
                    f"사용자가 하실 일: {user_todo}\n"
                    f"AI 가 할 일: {ai_todo}")


def _read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        return f.read().replace("\r\n", "\n")


DECORATOR_CALLS = {"patch", "object", "dict", "multiple", "parametrize", "expand", "fixture", "usefixtures", "data", "unpack"}  # 호출 꼴이어도 지나가는 데코레이터 이름(mock.patch · pytest.mark.parametrize 등)


def _no_call(node):
    """식 안에 정의하는 순간 실행되는 부분(호출 · await · yield · :=)이 없는가."""
    return not any(isinstance(n, (ast.Call, ast.Await, ast.Yield, ast.YieldFrom, ast.NamedExpr)) for n in ast.walk(node))


def _is_doc(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _good_decorator(d):
    if _no_call(d):
        return True
    if isinstance(d, ast.Call):
        f = d.func
        tail = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
        return tail in DECORATOR_CALLS and _no_call(f) and all(_no_call(a) for a in d.args) and all(_no_call(k.value) for k in d.keywords)
    return False


def _good_def(n):
    """새 def: 정의하는 순간 실행되는 곳(데코레이터 · 기본값 · 주석 달기)에 호출이 없다(몸통은 부를 때 도는 것이라 보지 않음)."""
    a = n.args
    exprs = list(a.defaults) + [d for d in a.kw_defaults if d is not None]
    exprs += [x.annotation for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg] if x is not None and x.annotation is not None]
    if n.returns is not None:
        exprs.append(n.returns)
    return all(_no_call(e) for e in exprs) and all(_good_decorator(d) for d in n.decorator_list)


def _good_class(n):
    """새 class: 머리(바탕 · 데코레이터)에 호출이 없고 몸통이 def · 안쪽 class · 설명글 · pass · 호출 없는 이름 대입뿐이다."""
    if not (all(_no_call(b) for b in n.bases) and all(_no_call(k.value) for k in n.keywords) and all(_good_decorator(d) for d in n.decorator_list)):
        return False
    names = set()
    for item in n.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name not in names and _good_def(item):
            names.add(item.name)
        elif isinstance(item, ast.ClassDef) and item.name not in names and _good_class(item):
            names.add(item.name)
        elif isinstance(item, ast.Pass) or (isinstance(item, ast.Expr) and _is_doc(item.value)):
            continue
        elif isinstance(item, (ast.Assign, ast.AnnAssign)):
            targets = item.targets if isinstance(item, ast.Assign) else [item.target]
            if not all(isinstance(t, ast.Name) for t in targets) or (item.value is not None and not _no_call(item.value)):
                return False
        else:
            return False
    return True


def _bound(stmts):
    """문장들이 묶는 이름(def · class · import · 대입 대상)."""
    names = set()
    for s in stmts:
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(s.name)
        elif isinstance(s, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in s.names)
        else:
            names.update(n.id for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
    return names


def _head(c):
    return (c.name, [ast.dump(x) for x in c.bases], [ast.dump(k) for k in c.keywords], [ast.dump(d) for d in c.decorator_list])


def _new_items_ok(old, new, in_class):
    """옛 문장들 뒤에 붙은 새 문장들이 모두 옛 파일에 없던 이름의 def · class · import(옛 class 몸통 안에서는 이름이 test 로 시작하는 def · Test 로 시작하는 class 만) 뿐인가.
    옛 class 안에 이름만 새로운 메서드(assertEqual · run · setUp 처럼 물려받는 것)를 덧붙이면 바탕 class 의 것을 덮어 앞 시험이 무력해진다."""
    taken = _bound(old)
    for n in new:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name not in taken and _good_def(n) and (not in_class or n.name.startswith("test")):
            taken.add(n.name)
        elif isinstance(n, ast.ClassDef) and n.name not in taken and _good_class(n) and (not in_class or n.name.startswith(("Test", "test"))):
            taken.add(n.name)
        elif not in_class and isinstance(n, (ast.Import, ast.ImportFrom)):
            bound = [(a.asname or a.name).split(".")[0] for a in n.names]
            if "*" in bound or any(b in taken for b in bound):
                return False
            taken.update(bound)
        elif not in_class and isinstance(n, ast.Expr) and _is_doc(n.value):
            continue
        else:
            return False
    return True


def _extends(old, new, in_class=False):
    """새 문장들이 옛 문장들을 하나도 바꾸지 않고 뒤에만 더했는가(마지막 옛 문장이 class 이면 그 몸통 끝에 더한 것도 됨)."""
    if len(new) < len(old):
        return False
    for i, o in enumerate(old):
        n = new[i]
        if ast.dump(o) == ast.dump(n):
            continue
        if i == len(old) - 1 and isinstance(o, ast.ClassDef) and isinstance(n, ast.ClassDef) and _head(o) == _head(n) and _extends(o.body, n.body, True):
            continue
        return False
    return _new_items_ok(old, new[len(old):], in_class)


def _py_problem(old_text, new_text):
    """파이썬 시험 파일의 덧붙이기가 새 이름의 def · class · import 뿐이 아니면 그 까닭 글을, 맞으면 None."""
    try:
        old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
    except Exception as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return "파이썬으로 읽을 수 없는 글이 되는 변경(덧붙인 글이 맞는지 확인할 수 없음)"  # 파이썬으로 읽을 수 없는 글이 되는 변경은 삼키지 않고 막는 쪽 까닭 글을 돌려준다(덧붙인 글이 맞는지 확인할 수 없음)
    if _extends(old_tree.body, new_tree.body):
        return None
    return "덧붙인 글이 옛 파일에 없던 이름의 시험(def · class · import)만 더하는 꼴이 아닌 변경(대입 · 호출 같은 실행 문장이나 앞 글을 건드리는 글)"


def _test_change(tool, tool_input, full):
    """있던 시험 파일에 대한 변경이 진짜 끝 덧붙이기가 아니면 그 까닭 글을, 덧붙이기면 None."""
    if not os.path.exists(full):
        return None  # 새로 만들기는 자유
    old_text = _read(full)
    if tool == "Write":
        content = tool_input.get("content")
        if not isinstance(content, str) or not content.replace("\r\n", "\n").startswith(old_text):
            return CHANGED  # 새 글이 옛 파일 글 전체로 시작해야 함
        new_text = content.replace("\r\n", "\n")
        added = new_text[len(old_text):]
    elif tool in ("Edit", "MultiEdit"):
        edits = [tool_input] if tool == "Edit" else tool_input.get("edits")
        if not isinstance(edits, list) or not edits or not all(isinstance(e, dict) for e in edits):
            return CHANGED
        new_text, added = old_text, ""
        for e in edits:  # 여러 번 고치기는 앞 고침이 끝난 글에 차례로 적용된다
            old, new = e.get("old_string"), e.get("new_string")
            if not (isinstance(old, str) and isinstance(new, str)) or e.get("replace_all"):
                return CHANGED
            old, new = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
            at = new_text.find(old) if old.strip() else -1
            if at < 0 or new_text.count(old) != 1 or new_text[at + len(old):].strip() or not new.startswith(old):
                return CHANGED  # old 가 글 끝에 하나뿐이고 new 가 old 로 시작해야 함
            added += new[len(old):]
            new_text = new_text[:at] + new + new_text[at + len(old):]
    else:
        return CHANGED
    if full.lower().endswith(".py"):
        problem = _py_problem(old_text, new_text)
        if problem:
            return problem
    mark = SKIP_MARK.search(added)
    if mark or RETURN_LINE.search(added):
        return f"시험을 건너뛰게 하는 표시({mark.group(0) if mark else 'return'})를 덧붙이는 변경"
    return None


CHECK_LINE = re.compile(r"\bassert\w*\b|\bexpect\s*\(|\.should\b|\.to(?:Be|Equal|Have|Contain|Match|Throw)\w*|\bpytest\.raises\b|(?i:\bexpected\w*)")  # 시험이 확인하는 줄(assert · expect · 기대값 이름)


def _check_lines(text):
    return sorted(x.strip() for x in text.splitlines() if CHECK_LINE.search(x) and not x.lstrip().startswith(("#", "//")))


def _text_after(tool, tool_input, old_text):
    """Write · Edit · MultiEdit 가 끝난 뒤의 시험 파일 글(알 수 없으면 None)."""
    if tool == "Write":
        content = tool_input.get("content")
        return content.replace("\r\n", "\n") if isinstance(content, str) else None
    edits = [tool_input] if tool == "Edit" else tool_input.get("edits")
    text = old_text
    for e in edits if isinstance(edits, list) else []:
        old, new = (e.get("old_string"), e.get("new_string")) if isinstance(e, dict) else (None, None)
        if not (isinstance(old, str) and isinstance(new, str)) or not old.strip():
            return None
        old, new = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1) if old in text else None
        if text is None:
            return None
    return text if isinstance(edits, list) or tool == "Edit" else None


# shortcut: assert · expect 줄과 「expected」 이름이 든 줄의 글자만 견주고(기대값이 다른 줄 · 도우미 파일에서 오는 것 · 줄 앞 흐름(if False 등)은 못 봄) 그대로여도 허락은 그대로 받는다(REQ-H08-64 가 시험 파일 변경에 사용자 허락을 요구함 — 앞선 결정 의 「AI 판단으로 진행」 은 이 줄과 어긋나 안전한 쪽을 택함), 고칠 때 = 사용자가 체크리스트 줄을 바꾸실 때
def _check_note(tool, tool_input, full):
    """시험 파일을 고치는 변경이 시험이 확인하는 내용을 바꾸는지 사용자에게 먼저 알릴 한 문장."""
    try:
        old_text = _read(full)
        new_text = _text_after(tool, tool_input, old_text)
    except OSError as _err:  # 고친 뒤의 글을 만들지 못하면 모름(None)으로 두고 부르는 쪽이 따로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("protect_guard:_check_note", _err)
        new_text = None
    if new_text is None:
        return "시험이 확인하는 내용이 바뀌는지는 읽지 못했으니 바뀐다고 보고 여쭈십시오."
    if _check_lines(old_text) != _check_lines(new_text) or len(SKIP_MARK.findall(new_text)) > len(SKIP_MARK.findall(old_text)):
        return "시험이 확인하는 내용이 바뀝니다(assert · expect 줄과 기대값)."
    # G6f2(리뷰 3 새-중-5): 글자만 견줬으니 「내용이 그대로」 라고 단정하지 않는다 — 기대값이나 시험에 넣는 입력이 달라졌을 수 있다
    return ("시험이 확인하는 줄(assert · expect)의 글자는 그대로입니다. 다만 그 줄이 쓰는 값(기대값)이나 시험에 넣는 입력이 달라졌는지는 이 검사로 알 수 없어, "
            "시험이 확인하는 내용이 그대로라고 말할 수는 없습니다. 바뀌는 줄이 무엇인지를 사용자께 쉬운 말로 보이고 허락을 받으십시오.")


TEST_EDIT_NOTICE = "알림(막지 않음): 있던 시험 파일({name})을 고칩니다. 답에서 고친 시험과 까닭을 쉬운 말로 사용자께 알리십시오(시험이 확인하는 내용이 그대로인지 바뀌는지를 먼저 말합니다 · 허락을 여쭙지 않습니다)."


# shortcut: 파이썬 시험 파일만 보고 구문 나무가 글자까지 같은 고침(주석 · 빈칸 · 줄 나눔)만 그대로라고 본다(준비 줄의 값 하나만 바꿔도 허락 길이나 교체 기록으로 간다 · 다른 언어의 시험 파일은 늘 아니다), 고칠 때 = 해롭지 않은 고침이 자주 막힌다고 실제로 보고될 때
def _checks_kept(tool, tool_input, full):
    """고친 뒤에도 시험 파일의 뜻이 그대로인가 — 주석 · 빈칸만 바뀐 고침. 확인 줄이 그대로여도 시험 도구를 바꿔치기하거나(assertEqual · run 다시 정의) 건너뛰게 하는 고침은 뜻이 바뀌므로 아니다(D2 리뷰의 막는 길 그대로)."""
    if not full.lower().endswith(".py"):
        return False
    try:
        old_text = _read(full)
        new_text = _text_after(tool, tool_input, old_text)
        return new_text is not None and ast.dump(ast.parse(old_text)) == ast.dump(ast.parse(new_text))
    except (OSError, SyntaxError, ValueError) as _err:  # 읽지 못하거나 구문을 풀지 못하면 그대로인지 알 수 없어 아니라고 보고 허락 길로 보낸다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71)
        error_log.note_broken("protect_guard:_checks_kept", _err)
        return False


def _checks_cut(tool, tool_input, full):
    """시험 파일을 고친 뒤에 앞에 있던 확인 줄(assert · expect)이 하나라도 사라지는가(고친 글을 계산할 수 없으면 사라진다고 본다)."""
    try:
        old_text = _read(full)
        new_text = _text_after(tool, tool_input, old_text)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("protect_guard:_checks_cut", _err)
        return True  # 시험 파일을 읽지 못하면 확인 줄이 남는지 알 수 없어 사라진다고 보고 막는 쪽으로 간다
    if new_text is None:
        return True
    left = _check_lines(new_text)
    for line in _check_lines(old_text):
        if line not in left:
            return True
        left.remove(line)
    return False


# shortcut: 덧붙인 새 시험 함수의 몸통이 하는 일은 읽지 않는다(실행될 때 앞 시험을 망가뜨리는 글 · 다른 이름의 도구로 건너뛰는 꼴은 못 알아봄) · 새 시험 파일(새로 만들기는 자유)이나 새 class 의 실행 글이 다른 시험을 바꾸는 일은 못 막음: 새 파일 맨 위의 `TestCase.assertEqual = …` · `setUpModule` · 부작용이 있는 모듈 import · 다른 언어의 `beforeEach` 같은 것(중-G) · 옛 class 몸통 안에는 이름이 test 로 시작하는 메서드(안쪽 class 는 Test)만 덧붙일 수 있다 · 새 시험의 데코레이터가 호출이면 patch · parametrize 류 몇 개만 지나가고 나머지는 막음 · .py 가 아닌 시험 파일은 끝 덧붙이기와 건너뛰기 표시만 보고 덧붙인 글의 뜻은 읽지 않음 · skip 낱말이 든 평범한 시험 글도 막음 · `if __name__ == "__main__":` 블록이 끝에 있는 시험 파일은 새 시험을 끝에 붙이면 그 블록 뒤라 돌지 않고 블록 앞에 끼워 넣으면 허락이 필요함 · pyproject.toml · setup.cfg 는 시험 수집 말고도 쓰이는 일반 설정이라 보호 목록에 넣지 않음, 고칠 때 = 이 틈으로 보호 시험이 풀리는 일이 실제로 나올 때(3회차 이후)
def _no_repeat_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("같은 칸이 두 번 적힘")  # danger_guard · cost_guard 도 이런 글은 받지 않는다
    return dict(pairs)


def _pjson_locked_values(text):
    """project.json 글 → 잠금 두 칸(PROJECT_JSON_LOCKED)의 값 목록. 읽지 못하면 ValueError."""
    data = json.loads(text.lstrip("﻿"), object_pairs_hook=_no_repeat_keys)
    if not isinstance(data, dict):
        raise ValueError("JSON 객체가 아님")
    return [data.get(k, "\0없음") for k in PROJECT_JSON_LOCKED]


def _pjson_kept(tool, tool_input, full):
    """파일 도구로 project.json 을 고친 뒤의 글에서 잠금 두 칸이 그대로이면 True(읽지 못하거나 고친 글을 계산할 수 없으면 False)."""
    try:
        old_text = _read(full) if os.path.exists(full) else None
        if tool == "Write":
            new_text = tool_input.get("content")
        elif tool in ("Edit", "MultiEdit") and old_text is not None:
            new_text = old_text
            for e in [tool_input] if tool == "Edit" else tool_input.get("edits"):
                old, new = e.get("old_string"), e.get("new_string")
                if not (isinstance(old, str) and isinstance(new, str)) or not old or old not in new_text:
                    return False
                if not e.get("replace_all") and new_text.count(old) != 1:
                    return False
                new_text = new_text.replace(old, new) if e.get("replace_all") else new_text.replace(old, new, 1)
        else:
            return False
        if not isinstance(new_text, str):
            return False
        before = _pjson_locked_values(old_text) if old_text is not None else ["\0없음"] * len(PROJECT_JSON_LOCKED)
        return before == _pjson_locked_values(new_text)
    except (OSError, ValueError, TypeError, AttributeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("protect_guard:_pjson_kept", _err)
        return False  # 고정 칸을 읽거나 비교하지 못하면 「같다」 가 아니라 False(다르다)로 보아 막는 쪽으로 간다


LEDGER_NAME = "작업장부.csv"
END_WORD = "끝"
END_WRITE_TEXT = ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                  "무슨 일: 작업 장부({name})에 {tasks} 의 「끝」 표시를 파일 도구로 직접 적으려 합니다.\n"
                  "까닭: 작업의 끝 표시는 프레임워크 도구만 적습니다. AI 가 직접 적은 끝은 기록이 아니라 AI 의 글이어서, 막는 정도와 승인 여부와 상관없이 처음부터 받지 않습니다(허락 창으로도 풀지 않습니다).\n"
                  "사용자가 하실 일: 없습니다.\n"
                  "AI 가 할 일: 시험을 `python framework/core/progress.py test-run` 으로 도구가 돌리게 하고, 통과하면 요구마다 `progress.py verify` 로 통과 결과를 남긴 뒤 "
                  "`python framework/core/progress.py task <작업 ID> 끝` 을 부릅니다(기록이 모자라면 도구가 무엇이 모자란지 알려 줍니다). 끝났다고 보고하지 않습니다.")


END_CHANGE_TEXT = ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                   "무슨 일: 작업 장부({name})에서 이미 「끝」 인 줄({tasks})의 내용을 바꾸거나, 같은 작업의 끝인 줄을 더하려 합니다.\n"
                   "까닭: 끝인 줄은 도구가 통과 기록을 확인하고 적은 것입니다. 그 줄의 요구 칸 같은 내용을 AI 가 파일 도구로 바꾸면 기록 없이 다른 요구가 끝 쪽으로 가서, 막는 정도와 승인 여부와 상관없이 받지 않습니다(허락 창으로도 풀지 않습니다).\n"
                   "사용자가 하실 일: 없습니다.\n"
                   "AI 가 할 일: 그 줄을 고쳐야 한다면 먼저 `python framework/core/progress.py task <작업 ID> 진행 중` 으로 되돌립니다(끝이 아닌 줄은 고칠 수 있습니다). 고친 뒤 끝은 시험을 "
                   "`progress.py test-run` 으로 돌리고 요구마다 `progress.py verify` 로 통과를 남긴 뒤 `progress.py task <작업 ID> 끝` 으로 다시 적습니다. 끝인 줄을 그대로 둔 채 다른 줄을 고치거나 더하는 것은 막지 않습니다.")


def _ended_lines(text):
    """장부 글에서 진행 상태가 「끝」인 줄들(칸 값 전체 · 칸 이름 차례와 값 둘레 공백은 무시 · 같은 줄이 여럿이면 여럿으로 셈) → [(작업 ID, 줄)]. 장부 꼴이 아니면 None. G10e 중-1."""
    import csv
    import ledger_io
    try:
        rows = ledger_io.rows_of_text(text)
        head = rows and rows[0] or {}
    except csv.Error as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("protect_guard:_ended_lines", _err)
        return None  # 장부 글이 csv 로 읽히지 않으면 끝 줄을 셀 수 없어 None 으로 지나간다 — _end_write 의 shortcut 에 적은 한계 · 끝 표시를 도구 밖에서 적은 것은 저장 · 단계 넘김 때 end_gate 의 기록 대조가 따로 본다
    if not rows or "작업 ID" not in head or "진행 상태" not in head:
        return None
    out = []
    for r in rows:
        if (r.get("진행 상태") or "").strip() != END_WORD:
            continue
        cells = tuple(sorted((str(k), " ".join(v) if isinstance(v, list) else (v or "").strip()) for k, v in r.items() if k is not None))
        out.append(((r.get("작업 ID") or "").strip(), cells))
    return out


def _ended_ids(text):
    """장부 글에서 진행 상태가 「끝」인 작업 ID 모음. 장부 꼴(작업 ID · 진행 상태 칸)이 아니면 None."""
    import csv
    import ledger_io
    try:
        rows = ledger_io.rows_of_text(text)  # 장부 글 읽기는 ledger_io 한 곳에서(전체 시험의 test_final_g6e1 이 잡음 · 메인 고침 2026-11-13)
        head = rows and rows[0] or {}
    except csv.Error as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("protect_guard:_ended_ids", _err)
        return None  # 장부 글이 csv 로 읽히지 않으면 끝 작업을 셀 수 없어 None 으로 지나간다 — _end_write 의 shortcut 에 적은 한계 · 끝 표시를 도구 밖에서 적은 것은 저장 · 단계 넘김 때 end_gate 의 기록 대조가 따로 본다
    if not rows or "작업 ID" not in head or "진행 상태" not in head:
        return None
    return {(r.get("작업 ID") or "").strip() for r in rows if (r.get("진행 상태") or "").strip() == END_WORD}


def _end_write(tool_name, tool_input, full):
    """G10a TG10-02 REQ-H08-133: 파일 도구가 작업 장부에 새 「끝」 표시를 더하려 하면 (deny, 글). 승인 기록이 없어도 · 어느 폴더의 장부여도 같다. 아니면 None.
    G10e 중-1: 끝인 줄의 내용(칸 값 전체)이 바뀌거나 끝 줄이 늘어도 막는다 · 끝인 줄을 지우거나 진행 중으로 되돌리는 것은 끝을 더하는 일이 아니라 지나간다(되돌린 줄은 도구로만 다시 끝이 됨).
    shortcut: 장부 꼴을 읽지 못하거나 고친 뒤 글을 알 수 없으면(맞지 않는 Edit 등) 지나가게 둔다(그런 Edit 은 파일 도구가 스스로 실패함) · 명령 창으로 고치는 길은 막지 못한다(도구가 다음 실행 때 어긋남으로 잡음), 고칠 때 = 그 길로 끝을 적는 일이 실제로 나올 때."""
    if os.path.basename(full).lower() != LEDGER_NAME or tool_name not in ("Write", "Edit", "MultiEdit"):
        return None
    try:
        old_text = _read(full) if os.path.isfile(full) else ""
    except OSError as e:  # K12b2: 있는 장부를 못 읽으면 끝 표시가 새로 더해지는지 대조할 수 없다 — 지나가게 두지 않고 막는다(확인 못 함)
        return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                        f"작업 장부({os.path.basename(full)})를 읽지 못해 끝 표시가 새로 더해지는지 대조하지 못했습니다(확인 못 함: {type(e).__name__}).\n"
                        "까닭: 끝 표시는 도구가 기록을 확인한 뒤에만 적습니다. 대조하지 못한 채로 지나가게 두지 않았습니다.\n"
                        "사용자가 하실 일: 없습니다.\n"
                        "AI 가 할 일: 장부 파일이 다른 프로그램에 잠겨 있지 않은지 · 읽을 권한이 있는지 확인하고 같은 변경을 다시 시도합니다. 계속 같으면 사용자께 이 말을 쉬운 말로 전합니다.")
    new_text = _text_after(tool_name, tool_input, old_text)
    if new_text is None:
        return None
    after = _ended_ids(new_text)
    if after is None:
        return None
    before = _ended_ids(old_text) if old_text.strip() else set()
    added = sorted(after - (before or set()))
    if added:
        return "deny", END_WRITE_TEXT.format(name=os.path.basename(full), tasks=" · ".join(added))
    # G10e 중-1: 끝인 작업 ID 모음이 같아도 끝인 줄의 내용이 바뀌었거나 같은 ID 의 끝 줄이 늘었으면 막는다(고친 뒤의 끝인 줄이 고치기 전의 끝인 줄 가운데 그대로 있던 것이 아니면)
    kept = list(_ended_lines(old_text) or []) if old_text.strip() else []
    changed = []
    for tid, cells in _ended_lines(new_text) or []:
        if (tid, cells) in kept:
            kept.remove((tid, cells))
        else:
            changed.append(tid)
    if changed:
        return "deny", END_CHANGE_TEXT.format(name=os.path.basename(full), tasks=" · ".join(sorted(set(changed))))
    return None


def decide_file(tool_name, tool_input, project, framework, cwd=None):
    """파일 도구 부르기 → (결정, 알림 글). 칸 = file_path · notebook_path · content · old_string · new_string · edits."""
    shown = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(shown, str) or not shown.strip():
        return "allow", ""
    ctx = _context(project, framework)
    ctx["file_tool"] = True
    full = _full(cwd or project, shown)
    ended = _end_write(tool_name, tool_input, full)
    if ended is not None:
        return ended
    kind = _kind(full, ctx)
    if kind is not None and _soft(kind, full) and kind != "idea":  # 2026-12-04 장치 분류: 기준 파일 · 시험 · 코드 관문은 막지 않고 알린다
        if kind == "tests" and _test_change(tool_name, tool_input, full) is None:
            return "allow", ""  # 있던 시험을 바꾸지 않는 고침(새 파일 · 끝에 덧붙이기)은 알리지 않는다
        return "allow", f"막지 않고 알립니다(답에서 사용자께 알리십시오): {KIND_TEXT[kind]}({os.path.basename(full)})를 고치거나 새로 씁니다."
    if kind is None or kind == "idea":  # 구상 파일은 파일 도구로 쓰는 것이 정해진 길이다(셸만 막음 · [확정] 줄 검사는 idea_gate)
        return "allow", ""
    if kind == "baseline" and os.path.normcase(os.path.realpath(full)) == ctx["pjson"] and tool_name in ("Write", "Edit", "MultiEdit") and _pjson_kept(tool_name, tool_input, full):
        return "allow", ""  # shortcut:  — project.json 은 허락 · 비용 기록 두 칸이 그대로면 승인 뒤에도 파일 도구로 고칠 수 있음(test_command 등), 두 칸의 안쪽 항목이 아니라 통째 값이 같은지만 봄 · 고칠 때 = 쓰다 불편이 나올 때
    if kind == "framework":  # G5 TR-B069: 규칙 파일(지침 · 스킬)은 나란히 비교로 나아짐이 확인된 변경 하나만 지나간다(탈출구로는 풀지 않음 · 그 밖의 막는 장치 파일은 아래 그대로)
        import rule_change
        gated = rule_change.gate(project, framework, full)
        if gated is not None:
            return gated
    if kind == "tests":
        import suite_size  # 시험재작성 단계 F: 새 시험 파일 이름에 회차를 적지 못하고, 있던 시험의 확인 줄을 빼려면 교체 기록이 먼저 있어야 한다
        named = suite_size.name_problem(full)
        if named:
            return "deny", f"이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n무슨 일: {named[0]}.\n사용자가 하실 일: 없습니다.\nAI 가 할 일: {named[1]}"
        change = _test_change(tool_name, tool_input, full)
        if change is None:
            return "allow", ""
        cut = _checks_cut(tool_name, tool_input, full)
        if cut:
            bare = suite_size.removal_problem(project, [full])
            if bare:
                return "deny", bare
        if suite_size.swapped(project, full) if cut else _checks_kept(tool_name, tool_input, full):  # 2026-11-25 사용자 「네, 바꿉니다」: 교체 기록이 있거나 주석 · 빈칸만 바뀐 고침이면 허락 창 없이 지나간다(버림 기록 · 그 밖의 고침은 아래 허락 길 그대로)
            return "allow", TEST_EDIT_NOTICE.format(name=os.path.basename(full))
        what = f"{KIND_TEXT[kind]}({os.path.basename(full)})에 다음 변경을 하려 합니다: {change} — {_check_note(tool_name, tool_input, full)}"
    else:
        what = f"{KIND_TEXT[kind]}({os.path.basename(full)})를 고치거나 새로 쓰려 합니다"
    if kind in ("baseline", "tables"):  # G7f(REQ-H07-226 · 232): 개발 단계에서 승인한 문서는 변경 묶음을 연 동안에만 허락 창 없이 초안으로 고치고, 한 번 푸는 장치(unblock.json)로는 바꾸지 못한다
        import change_bundle
        if change_bundle.draft_file(project, full) and change_bundle.eligible(project):
            if change_bundle.is_open(project):
                return "allow", ""
            return "deny", ("이 변경만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                            f"무슨 일: {what}.\n"
                            "까닭: 사용자가 승인한 문서라, 개발 중에는 바뀌는 것을 한 번에 보이고 승인을 한 번 받는 순서로만 고칩니다(한 번 푸는 장치로는 바꾸지 못합니다).\n"
                            "사용자가 하실 일: 없습니다. AI 가 바뀌는 것을 한 번에 보여 드리면 그때 승인 여부를 말씀해 주시면 됩니다.\n"
                            f"AI 가 할 일: {change_bundle.HOW}"
                            + (" 오타 · 낱말 · 한 줄의 작은 어긋남이면 묶음을 열지 않고 `spec_pipeline.py amend` 로 고칩니다(먼저 전과 후를 보이고 한 번 여쭙니다)." if os.path.basename(full).lower() in BASELINE_FILES else ""))
    return _blocked(project, "protect", shown, [kind], what, '{"protect": ' + json.dumps(shown, ensure_ascii=False) + ', "reason": "<말씀 · 날짜>"}',
                    amend=kind == "baseline" and os.path.basename(full).lower() in BASELINE_FILES)


def _split(args):
    """명령 인자 → (옵션이 아닌 낱말들, 경로를 값으로 받는 옵션 → 값)."""
    pos, named, i = [], {}, 0
    while i < len(args):
        w = args[i]
        if w.lower() in VALUE_OPTS and i + 1 < len(args):
            named[w.lower()] = args[i + 1]
            i += 2
        elif w.startswith("-") and len(w) > 1:
            i += 1
        else:
            if w:
                pos.append(w)
            i += 1
    return pos, named


def _unwrap(name, args):
    """실행 감싸개를 벗겨 실제로 도는 (이름, 인자): `coverage run …` → python …, `uv|poetry|pipenv|hatch|pdm|rye run [옵션] <명령> …` → 그 명령."""
    for _ in range(3):
        if name in COVERAGE and args and args[0] == "run":
            return "python", args[1:]
        if name in RUN_WRAPPERS and args and args[0] == "run":
            rest, i = args[1:], 0
            while i < len(rest) and rest[i].startswith("-"):
                i += 2 if rest[i] in RUN_VALUE_OPTS else 1
            if i >= len(rest):
                return name, args
            name, args = name_of(re.sub(r"^[\w.-]+:(?![\\/])", "", rest[i])), rest[i + 1:]  # hatch 의 `환경:명령` 꼴
            continue
        break
    return name, args


def _fixer(name, args):
    """파일을 고쳐 쓰는 정리 도구 호출인가(ruff --fix · ruff format · black · isort · prettier --write · autopep8/yapf -i · eslint --fix). 보기만 하는 깃발(--check · --diff)이 있으면 아니다."""
    low = {a.lower() for a in args}
    sub = next((a for a in args if not a.startswith("-")), "").lower()
    if name == "ruff":
        return bool(FIX_FLAGS & low) if sub != "format" else not (low & CHECK_FLAGS)
    if name in ("black", "isort"):
        return not (low & CHECK_FLAGS)
    if name == "prettier":
        return bool(low & {"--write", "-w"})
    if name in ("autopep8", "yapf"):
        return bool(low & {"-i", "--in-place"})
    return name == "eslint" and "--fix" in low


def _unstage_only(rest):
    """git restore 의 깃발이 올린 내용(index)에서만 빼는 꼴인가: --staged · -S 가 있고 작업 트리까지 바꾸는 --worktree · -W 는 없다(붙여 쓴 짧은 깃발 `-SW` 도 봄)."""
    flags = [a for a in rest if a.startswith("-") and a != "--"]
    short = lambda letter: any(not a.startswith("--") and letter in a[1:] for a in flags)
    return ("--staged" in flags or short("S")) and "--worktree" not in flags and not short("W")


def _jobs(name, args):
    """명령 하나 → [(낱말, 덮는지)]: 지우기 · 옮기기 · git checkout 류 · 고치는 정리 도구가 바꾸는 곳. 이 명령들은 보호 대상을 품은 위쪽 폴더째 바꾸므로 따로 본다(나머지 쓰기는 허락 목록이 맡음)."""
    name, args = _unwrap(name, args)
    if _fixer(name, args):
        words = _split(args)[0]
        if name == "ruff" and words[:1] in (["check"], ["format"]):  # 하위 명령 낱말은 경로가 아니다
            words = words[1:]
        return [(w, True) for w in words or ["."]]  # 경로를 안 적으면 지금 폴더 전체
    if name in DELETE:
        pos, named = _split(args)
        return [(w, True) for w in pos + list(named.values())]
    if name in MOVE:
        pos, named = _split(args)
        words = pos + list(named.values())  # -Destination · -t 의 값은 맨 뒤 = 목적지
        return [(w, True) for w in words[:-1]] + [(w, len(words) == 1) for w in words[-1:]]
    if name == "git":
        i, prefix = 0, ""
        while i < len(args) and args[i].startswith("-"):  # git -C <폴더> · -c <설정> 의 값
            if args[i] == "-C" and i + 1 < len(args):
                prefix = args[i + 1]
            i += 2 if args[i] in ("-C", "-c") else 1
        if i < len(args) and args[i] in GIT_SUBS:
            if args[i] == "restore" and _unstage_only(args[i + 1:]):  # 올린 내용에서만 빼는 명령은 작업 트리의 파일을 바꾸지 않는다(마감 리뷰 2 하-3: 영향 범위 알림이 시키는 명령)
                return []
            return [(os.path.join(prefix, w) if prefix else w, True) for w in _split(args[i + 1:])[0]]
    return []


def _forms(text):
    """셸이 낱말에서 따옴표 · 백슬래시를 벗긴 꼴들: 그대로 · 따옴표만 벗김 · POSIX 백슬래시(`fr\amework`) · PowerShell 백틱 · 백슬래시를 /로(Windows 경로)."""
    plain = text.replace("'", "").replace('"', "")
    forms = [text, plain, re.sub(r"\\(.)", r"\1", plain), re.sub(r"`(.)", r"\1", plain), plain.replace("\\", "/")]
    return list(dict.fromkeys(forms))


def _hit_one(word, covers, base, ctx):
    """벗긴 낱말 하나가 가리키는 곳이 보호 대상이면 그 종류. 시험 · 검사 파일은 이미 있을 때만."""
    word = STREAM_TAIL.sub("", word)  # `파일::$DATA` 의 `$` 때문에 경로를 못 푸는 일이 없게 흐름 꼬리를 먼저 뗀다
    if UNSAFE.search(word) or len(word) > 400 or "\n" in word or "://" in word:  # 주소(https://…)는 경로가 아니다(2회차 마감 리뷰 2 중-1)
        return None
    try:
        full = _full(base, word)
        paths = glob.glob(full, recursive=True)[:200] if re.search(r"[*?\[]", word) else [full]
        for path in paths:
            kind = _kind(path, ctx, covers)
            if kind and (kind != "tests" or os.path.exists(path)):
                return kind
    except (ValueError, OSError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("protect_guard:_hit_one", _err)
        pass  # 경로를 풀 수 없는 낱말(널 문자 등) 하나는 보호 대상이 아닌 것으로 지나간다 · 같은 명령의 다른 낱말은 따로 이 검사를 받는다
    return None


def _hit(word, covers, base, ctx):
    """낱말 하나(벗긴 꼴마다)가 가리키는 곳이 보호 대상이면 그 종류."""
    return next((k for k in (_hit_one(f, covers, base, ctx) for f in _forms(word)) if k), None)


def _tokens_hit(text, base, ctx):
    """글 속(벗긴 꼴마다)의 경로 조각 가운데 보호 대상을 가리키는 것 → (조각, 종류) 또는 None."""
    for form in _forms(text):
        for token in PATH_PIECE.findall(form)[:300]:
            kind = _hit_one(token, False, base, ctx)
            if kind:
                return token, kind
    return None


def _with_new(mode, fn, *args):
    """ctx["new_files"] 를 잠시 mode 로 둔 채 fn(*args, ctx) 를 부른다(마지막 인자가 ctx). 쓰는 명령의 대상 · 프로그램 안 글을 읽을 때만 없는 경로를 쓰기로 본다."""
    ctx = args[-1]
    old = ctx.get("new_files")
    ctx["new_files"] = mode
    try:
        return fn(*args)
    finally:
        ctx["new_files"] = old


def _new_targets(c, words):
    """이 명령이 새로 만들거나 덮어쓸 파일 낱말 → (무엇이든 쓸 파일로 볼 낱말, 파일 꼴 이름일 때만 쓸 파일로 볼 낱말).
    앞쪽 = 돌림 기호의 목적지 · 쓰는 명령(CREATORS)의 옵션이 아닌 낱말. 뒤쪽 = 쓰기 깃발(-o · --output …) 바로 뒤 낱말(-o 는 시험 실행기의 설정 값 자리이기도 해서 이름 꼴을 본다). 버리는 곳 · 주소는 뺀다."""
    anything, filelike = [], []
    if c.get("sep") == ">":
        anything += words[:1]
    if c["name"] in CREATORS:
        anything += [w for w in words[1:] if w and not w.startswith("-")]
    args = words[1:]
    filelike += [args[i + 1] for i, a in enumerate(args[:-1]) if a.startswith("-") and _write_flag(a) and args[i + 1] and not args[i + 1].startswith("-")]
    keep = lambda ws: [w for w in dict.fromkeys(ws) if w.lower() not in DISCARD and "://" not in w]
    return keep(anything), keep(filelike)


def _code_run(text):
    """명령 글에 셸 · 인터프리터에 글을 넘겨 돌리는 꼴(bash -c · powershell -Command · python -c · node -e …)이 있는가."""
    if SHELL_RUN.search(text):  # shell_words 는 셸의 -c 뒤 글을 새 명령으로 풀어 바깥 셸 이름을 돌려주지 않는다
        return True
    return any(RUNNER.match(c["name"]) and any(w in ("-c", "-e", "-p", "--eval", "--print", "--command") for w in c["words"][1:]) for c in commands(text, quoted=False))


def _touch(word, base, ctx):
    """낱말 하나가 보호 대상을 가리키거나 그 글 속에 보호 경로가 있으면 (낱말, 종류)."""
    kind = _hit(word, False, base, ctx)
    return (word, kind) if kind else _tokens_hit(word, base, ctx)


def _git_sub(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c") else 1
    return args[i] if i < len(args) else ""


def _write_flag(a):
    low = a.lower()
    return low in WRITE_FLAGS or low.endswith(("-report", "-output", "-dir", "-xml", "-html"))


def _flag_values_hit(args, base, ctx):
    """실행기 · 정리 도구의 깃발 값 자리에 보호 경로가 있는가: `--깃발=값` · `-o 이름=값` · `이름=값` 의 값, 그리고 쓰기 깃발(--basetemp · --junitxml · -o …) 다음 낱말.
    스크립트나 시험 대상 자리의 보호 경로(`pytest framework/core/test_x.py`)는 이 검사에 걸리지 않는다."""
    for i, a in enumerate(args):
        if "=" in a and not (a.startswith("-") and a.split("=", 1)[0].lower() in READ_FLAGS) and _with_new("dotted", _tokens_hit, a.split("=", 1)[1], base, ctx):
            return True
        if a.startswith("-") and _write_flag(a) and i + 1 < len(args) and _with_new("dotted", _touch, args[i + 1], base, ctx):
            return True
    return False


def _runner_ok(name, args, base, ctx):
    """시험 실행 · 프레임워크 도구 실행 · 읽기 전용 검사기인가: 인터프리터 · 시험 실행기가 스크립트를 받는 꼴. 감싸개(coverage run · uv run …)는 뒤의 명령으로 본다.
    깃발 값 자리에 보호 경로가 있으면 안 되고, 인자 어디에든 -c/-e 가 있으면 그 글에 보호 경로가 없어야 하고, -m 은 시험 모듈일 때만. 검사기는 고치는 깃발이 없을 때만."""
    name, args = _unwrap(name, args)
    if _flag_values_hit(args, base, ctx):
        return False
    subs = [a for a in args if not a.startswith("-")]
    if name in LINTERS:
        return not _fixer(name, args)
    if name in COVERAGE:  # run 은 위에서 python 으로 벗겨졌다: report · html · xml · combine 은 쓰기 깃발만 위에서 봄
        return True
    if name in ("npm", "yarn", "pnpm"):
        return bool(subs) and (subs[0] in ("test", "t") or (subs[0] == "run" and len(subs) > 1 and subs[1].startswith("test")))
    if name in ("go", "cargo"):
        return bool(subs) and subs[0] == "test"
    if not RUNNER.match(name):
        return False
    for i, a in enumerate(args):
        code = args[i + 1] if CODE_FLAG.match(a) and i + 1 < len(args) and not (a == "-E" and name.startswith("py")) else a if re.match(r"^--(eval|command|print)=", a) else None  # 파이썬의 -E 는 환경 변수를 무시하는 깃발
        if code is not None and _with_new("dotted", _tokens_hit, code, base, ctx):
            return False
        if (a == "-m" and i + 1 < len(args) and args[i + 1] not in TEST_MODULES) or (re.match(r"^-m.", a) and a[2:] not in TEST_MODULES):
            return False
    return True


# shortcut: sed 는 `-n` 에 줄 범위 · 패턴 한 줄 출력 · `Nq` 글 하나만 읽기로 보고(`-e` · `-f` · `-s` · 여러 명령은 막힘), awk 는 글에 `>` · `|` · system · getline 이 없을 때만 읽기로 봐 비교 연산 `$1 > 3` 도 막힌다 — 막힐 때는 Read · cat 으로 읽으라고 알린다, 고칠 때 = 읽기인데 막히는 꼴이 자주 나올 때
def _sed_ok(args):
    """sed 가 파일을 읽기만 하는 꼴인가: 옵션은 -n · -E · -r 뿐이고 글이 줄 범위 · 패턴 출력(`1,5p` · `/def/p`) · `3q` 하나(고치기 -i · 파일 쓰기 w · 실행 e 가 든 글은 지나가지 않음)."""
    flags = [a for a in args if a.startswith("-") and len(a) > 1]
    script = next((a for a in args if not a.startswith("-")), "")
    return all(a in ("-n", "-E", "-r", "--quiet", "--silent", "--regexp-extended") for a in flags) and bool(SED_READ.match(script))


def _awk_ok(args):
    """awk 가 파일을 읽어 보이기만 하는 꼴인가: 옵션은 -F 값 · -v 값 뿐이고 글에 돌림 · 파이프 · system · getline 이 없다(-f 프로그램 파일은 지나가지 않음)."""
    i, script = 0, None
    while i < len(args):
        a = args[i]
        if a in ("-F", "-v"):
            i += 2
            continue
        if a.startswith(("-F", "-v")) and len(a) > 2:
            i += 1
            continue
        if a.startswith("-") and len(a) > 1:
            return False
        script = a
        break
    return script is not None and not AWK_WRITES.search(script)


def _safe(c, words, base, ctx):
    """보호 경로가 든 이 명령이 허락 목록(읽기 명령 · git 읽기 · cd · 시험 실행 · 프레임워크 도구 실행 · 읽기 전용 검사기)에 드는가."""
    name, args = c["name"], words[1:]
    if name in CD_NAMES:
        return True
    if name == "sed":
        return _sed_ok(args)
    if name == "awk":
        return _awk_ok(args)
    if name == "sort" and any(re.match(r"^-[A-Za-z]*o", a) for a in args):  # `-osrc/calc.py` 처럼 붙여 쓴 꼴도 쓰기
        return False
    if name in READ_NAMES:
        return not any(a.lower().split("=", 1)[0] in READ_UNSAFE.get(name, ()) for a in args)
    if name == "git":
        sub = _git_sub(args)
        unstage = sub == "restore" and _unstage_only(args[args.index(sub) + 1:])  # 올린 내용에서만 빼는 restore 는 작업 트리를 바꾸지 않는다
        return (sub in GIT_READ or unstage) and not any(a.startswith("--output") for a in args)
    return _runner_ok(name, args, base, ctx)


def _tar_extracts(args):
    return any(a in ("--extract", "--get") or (re.fullmatch(r"-[A-Za-z]+", a) and "x" in a) or (i == 0 and re.fullmatch(r"[A-Za-z]+", a) and "x" in a)
               for i, a in enumerate(args))


INTERPRETERS = {"sh", "bash", "zsh", "cmd", "powershell", "pwsh", "python", "python3", "py", "node", "perl", "ruby", "env", "xargs"}
CACHE_NAME = re.compile(r"^(\*\.py[co]|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache)$")  # 파이썬이 다시 만드는 찌꺼기 이름: find 로 지워도 보호 대상의 내용이 바뀌지 않는다


def _find_writes(args, base, ctx):
    """find 가 지우기 · 실행 깃발을 달고 보호 대상에 닿을 수 있는가 → 닿으면 그 이름 글, 아니면 None. 찾기 시작 경로(안 적으면 지금 폴더)가 보호 대상이거나
    그것을 품은 위쪽 폴더이거나 풀 수 없는 글이면 닿는다. 찾는 이름이 모두 파이썬 찌꺼기(*.pyc · __pycache__ …)이고 깃발이 -delete · -exec rm 뿐이면 지나간다."""
    low = [a.lower() for a in args]
    bad = READ_UNSAFE["find"] & set(low)
    if not bad:
        return None
    i = 0
    while i < len(args) and (args[i] in ("-H", "-L", "-P") or re.match(r"^-[OD]", args[i])):
        i += 1
    roots = []
    while i < len(args) and not args[i].startswith(("-", "(", "!")):
        roots.append(args[i])
        i += 1
    runs = {name_of(args[j + 1]) for j, a in enumerate(low) if a in ("-exec", "-execdir", "-ok", "-okdir") and j + 1 < len(args)}
    if not (runs & INTERPRETERS) and not any(UNSAFE.search(r) or _hit(r, True, base, ctx) for r in roots or ["."]):  # 셸 · 인터프리터를 돌리면 어느 파일을 바꿀지 글에 없다
        return None
    names = [args[j + 1] for j, a in enumerate(low) if a in ("-name", "-iname") and j + 1 < len(args)]
    exec_ok = all(name_of(args[j + 1]) == "rm" for j, a in enumerate(low) if a in ("-exec", "-execdir", "-ok", "-okdir") and j + 1 < len(args))
    if names and all(CACHE_NAME.match(n) for n in names) and bad <= {"-delete", "-exec", "-execdir", "-ok", "-okdir"} and exec_ok:
        return None
    return "find " + sorted(bad)[0]


def _pathless(c, words, base, ctx):
    """경로를 적지 않고도 파일을 바꾸거나 지울 수 있는 명령이면 그 이름 글, 아니면 None(보호 경로가 글에 없어도 막는 것):
    보호 대상에 닿는 곳에서 도는 find 의 지우기 · 실행 깃발 · rg --pre · git apply/am · patch · 압축 풀기 · 앞 명령의 목록을 받아 지우기 · 옮기기 · 쓰는 xargs."""
    name, args = c["name"], words[1:]
    low = [a.lower() for a in args]
    sub = next((a for a in low if not a.startswith("-")), "")
    if name == "find":
        return _find_writes(args, base, ctx)
    if name == "rg" and any(a.split("=", 1)[0] == "--pre" for a in low):
        return "rg --pre"
    if name == "git" and _git_sub(args) in ("apply", "am"):
        return "git " + _git_sub(args)
    if name == "patch":
        return "patch"
    if name in ("tar", "bsdtar") and _tar_extracts(args):
        return name + " 풀기"
    if name == "unzip" and not any(re.fullmatch(r"-[ltvpZ1]+", a) for a in args):
        return "unzip"
    if name in ("7z", "7za", "7zr", "7zz") and sub in ("x", "e"):
        return name + " " + sub
    if name in ("expand-archive", "unrar", "unar"):
        return name
    if c.get("feeder") and (name in DELETE or name in MOVE or name in FEED_WRITERS or (name in ("sed", "perl") and any(re.match(r"-[a-z]*i", a) for a in args))):
        return "xargs " + name  # 앞 명령이 넘겨주는 목록이 어느 파일인지 글에 없다
    if c.get("fed") and (name in DELETE or name in MOVE) and not _split(args)[0]:
        return name + " (파이프로 받은 목록)"
    return None


# shortcut: 허락 목록(읽기 · 시험 실행 · 프레임워크 도구 실행 · 읽기 전용 검사기) 밖의 명령은 보호 경로가 있으면 모두 막으므로 `cp tests/a.py tests/b.py` · `sed -n` · `bash -c "cat framework/x"` · 보호 경로를 말하는 `$(…)` 든 커밋 메시지도 막힌다 · 따옴표를 가린 읽기와 백슬래시 이스케이프를 푼 읽기를 둘 다 돌려 센 쪽을 쓰지만 셸 문법 전체를 해석하지 않아 못 막는 것이 남는다: 별칭 · 함수 · 변수로 만든 경로(`$X`) · 이어 붙인 경로(`fr`+`amework`) · 섞인 백슬래시(`fr\amework\core`) · 같은 줄에서 변수로 `cd` 한 뒤의 상대 경로 · here-doc · 8.3 짧은 이름(`PROGRA~1`) · 심볼릭 링크를 새로 만든 뒤 그 길로 쓰기 · 경로 없이 작업 트리를 바꾸는 git 명령(`git checkout <가지>` · `git stash` · `git reset --hard` · `git pull` · `git merge` · `git cherry-pick`) · 허락 목록의 시험 실행 스크립트 · 플러그인(`-p`) · 설정(pyproject.toml 의 `fix = true` 같은 값)이 스스로 보호 파일을 쓰는 일 · 목록에 없는 정리 도구(`gofmt -w` · `rustfmt` 등)가 `.` 로 도는 일 · 깃발 이름이 목록에 없는 도구의 공백 꼴 값(`--foo 보호경로`) · 읽기 목록 안의 `--pre` · `-o` 말고 파일을 쓰게 하는 깃발 · 시험 수집을 정하는 pyproject.toml · setup.cfg, 고칠 때 = 이 틈으로 보호 파일이 쓰이는 일이 실제로 나올 때(3회차 이후)
def _analyze(text, base0, ctx):
    """글 하나(원문 또는 백슬래시 이스케이프를 푼 글)를 읽어 {낱말: 보호 종류}를 돌려준다."""
    text = text.replace(">|", ">")  # 덮어쓰는 돌림 기호도 돌림 기호 하나로
    masked = _mask(text)
    hits = {}  # 낱말 → 종류 (나온 차례)
    for raw in (text, masked):  # ① 지우기 · 옮기기 · git checkout 류 · 고치는 정리 도구: 위쪽 폴더째 바꾸는 꼴, 경로 없이 바꾸는 명령(따옴표 속 명령도 봄)
        base = base0
        for c in commands(raw):
            if c.get("in") == "git" or c.get("sep") in (">", "<"):  # git commit -m "…" 의 메시지 속 글 · 돌림 기호 뒤 파일 이름
                continue
            words = [_unmask(w) for w in c["words"]]
            if c["name"] in CD_NAMES:
                target = next((w for w in words[1:] if not w.startswith("-")), None)
                if target and not UNSAFE.search(target):
                    base = _full(base, target)
                continue
            if ctx["code_gate"] and c.get("in") not in READ_NAMES:  # 뼈대 명령(npm create · cargo new 등)은 경로를 적지 않고도 코드 파일 묶음을 만든다
                scaffold = _scaffold(c, words)
                if scaffold:
                    ctx.setdefault("scaffold_words", set()).add(scaffold)  # T3: 뼈대 명령은 안 되돌릴 수 있는 실행(꾸러미 내려받아 돌림)이라 글자 막기에 남긴다
                    hits.setdefault(scaffold, "code_new" if ctx["code_gate"] == "new" else "code")
            label = None if c.get("in") in READ_NAMES else _pathless(c, words, base, ctx)  # 읽기 명령이 따옴표 속에 든 글(grep "tar -x")은 명령이 아니라 찾는 말이다
            if label:
                hits.setdefault(label, "any")
            for word, covers in _jobs(c["name"], words[1:]):
                kind = _hit(word, covers, base, ctx)
                if kind:
                    hits.setdefault(word, kind)
    base, moved, touched, last, last_name, first = base0, False, False, [], "", None  # ② 허락 목록: 따옴표 · 백슬래시를 벗긴 낱말에 보호 경로가 있는 명령은 허락 목록에 들 때만 지나간다
    for c in commands(masked, quoted=False):
        words = [_unmask(w) for w in c["words"]]
        found = [t for t in (_touch(w, base, ctx) for w in words) if t]
        if ctx.get("whole_project") or ctx["code_gate"]:  # 마감 리뷰 2 중-1: 없는 파일은 쓰는 명령이 만들 파일일 때만 쓰기로 본다(코드 쓰기 관문도 같은 길: 만들 파일이 .dart 같은 처음 보는 이름이어도 잡는다)
            anything, filelike = _new_targets(c, words)
            for mode, targets in ((("any", anything), ("dotted", filelike)) if ctx.get("whole_project") else (("any", anything),)):
                found += [t for t in (_with_new(mode, _touch, w, base, ctx) for w in targets) if t and t not in found]
        touched = touched or bool(found)
        first = first or (found[0] if found else None)
        if c.get("sep") == ">":  # 돌림 기호의 목적지는 읽기 명령이어도 보호 경로면 막는다
            hits.update({w: k for w, k in found[:1]})
            last, last_name = found, c["name"]
            continue
        if c.get("sep") == "<":  # 읽어 들이는 파일
            last, last_name = found, c["name"]
            continue
        if c["name"] in CD_NAMES:
            moved = True
            target = next((w for w in words[1:] if not w.startswith("-")), None)
            if target and not UNSAFE.search(target):
                base = _full(base, target)
            last, last_name = found, c["name"]
            continue
        wrapper = c.get("wrapped_by")
        wrapper_ok = not wrapper or _safe(wrapper, [_unmask(w) for w in wrapper["words"]], base, ctx)
        substitution = any(("$(" in w or "`" in w) and _touch(w, base, ctx) and not _subs_safe(w, base, ctx) for w in words)  # 따옴표 안의 명령 치환은 실제로 실행된다
        fed = last and (c.get("feeder") or (c.get("fed") and last_name in LISTERS))  # 보호 경로를 가리킨 앞 명령의 목록 · 결과를 받는 명령(xargs · 목록을 받는 파이프)
        if (found or fed) and not (_safe(c, words, base, ctx) and wrapper_ok and not substitution):
            hits.update({w: k for w, k in (found or last)})
        last, last_name = found, c["name"]
    text_hit = (_with_new("dotted", _tokens_hit, _unmask(text), base0, ctx) if ctx.get("whole_project") and _code_run(text)
                else _tokens_hit(_unmask(text), base0, ctx))  # ③ 벗긴 전체 글: 명령 낱말로 잡히지 않은 보호 경로(따옴표 속 셸 글 등) · .NET 정적 호출 · (…).메서드(…) 꼴
    if text_hit and (DOTNET.search(text) or not (touched or moved)):
        hits.setdefault(*text_hit)
    if (first or text_hit) and METHOD_CALL.search(masked):  # PowerShell 은 읽기 명령의 결과에 메서드를 불러 지울 수 있다: (Get-Item 보호).Delete()
        hits.setdefault(*(first or text_hit))
    return hits


# shortcut: 저장 · 단계 옮김 대조(result_compare.approved_doc_save · approved_doc_stage)가 지문으로 지키는 승인 문서와 end_gate.gap_problems 가 도구 기록으로 대조하는 두 표(작업 장부의 진행 상태 · 검증 계획의 결과)만 명령 글 막기에서 뺀다(버전 기록 · 계획 곁 파일은 대조가 없어 글자 막기를 그대로 둠), 고칠 때 = 그 파일들의 결과 대조가 생길 때
LEDGER_TABLES = ("작업장부.csv", "검증계획.csv", "versions.jsonl")  # K19: 칸 값을 도구 기록과 저장 때 대조하는 표(end_gate.cell_gaps) — 명령 창으로 고치는 명령은 글자로 막지 않는다 · T3: 버전 기록도 줄을 도구 기록과 대조한다(end_gate.version_gaps)
RESULT_COMPARED_DOCS = ("설계계획.md", "기계용명세.json", "사람용명세.md")


def _result_compared(project, base0, word):
    """명령이 가리킨 파일이 개발 단계에서 승인한 문서이고 결과 대조가 지키는 것인가(변경 묶음을 연 동안에도 초안이라 같다)."""
    import change_bundle
    full = word if os.path.isabs(word) else os.path.join(base0, word)
    return (os.path.basename(full) in RESULT_COMPARED_DOCS and change_bundle.eligible(project) and bool(change_bundle.draft_file(project, full)))


def decide_shell(command, project, framework, cwd=None):
    """셸 명령 글 → (결정, 알림 글). 따옴표를 가려서 읽은 판정과 백슬래시 이스케이프를 먼저 푼 판정을 둘 다 내고 더 센 쪽을 쓴다."""
    ctx = _context(project, framework)
    base0 = cwd or project
    hits = {}
    for variant in dict.fromkeys((command, _unescape(command))):
        for word, kind in _analyze(variant, base0, ctx).items():
            hits.setdefault(word, kind)
    for word in [w for w, k in hits.items() if k in ("baseline", "tables") and _result_compared(project, base0, w)]:  # K8 REQ-H07-259: 저장 · 단계 옮김 때 결과 대조가 지키는 승인 문서는 명령 글을 읽어 막지 않는다
        del hits[word]
    for word in [w for w, k in hits.items() if k == "tables" and os.path.basename(w) in LEDGER_TABLES]:  # K19 REQ-H07-259: 진행 상태 · 검증 결과는 저장 · 단계 옮김 때 도구 기록과 대조해 거절한다(end_gate.gap_problems)
        del hits[word]
    if ctx["code_gate"] == "plan":  # T3 REQ-H07-259: 개발 준비 전 코드 파일을 명령 창으로 고치는 일은 되돌릴 수 있어 글자로 막지 않는다 — 저장 · 단계 옮김 때 end_gate.code_gap_problems 가 바뀐 코드 파일을 보고 거절한다(뼈대 명령은 그대로 막음)
        for word in [w for w, k in hits.items() if k == "code" and w not in ctx.get("scaffold_words", ())]:
            del hits[word]
    soft = [w for w, k in hits.items() if _soft(k, w)]  # 2026-12-04 장치 분류: 막는 장치 · 설정 · 기록만 막고 나머지는 알린다
    if soft and len(soft) == len(hits):
        return "allow", "막지 않고 알립니다(답에서 사용자께 알리십시오): " + " · ".join(dict.fromkeys(KIND_TEXT[hits[w]] for w in soft)) + "을(를) 바꿀 수 있는 명령입니다."
    for word in soft:
        del hits[word]
    if not hits:
        return "allow", ""
    gone = [os.path.realpath(_full(base0, w)) for w, k in hits.items() if k == "tests"]
    if gone and any(c["name"] in DELETE or c["name"] in MOVE or (c["name"] == "git" and _git_sub([_unmask(w) for w in c["words"]][1:]) in ("rm", "mv"))
                    for c in commands(_mask(command))):  # 시험재작성 단계 F: 있던 시험 파일을 지우거나 옮기는 명령은 교체 기록이 먼저 있어야 한다(없으면 허락을 쓰지 않고 막는다)
        import suite_size
        bare = suite_size.removal_problem(project, gone)
        if bare:
            return "deny", bare
        if set(hits.values()) == {"tests"} and all(suite_size.swapped(project, g) for g in gone):  # 2026-11-25 사용자 「네, 바꿉니다」: 교체 기록이 있는 옛 시험 파일을 지우거나 옮기는 명령은 허락 창 없이 지나간다(지우기 자체의 확인은 delete_guard 가 따로 본다)
            return "allow", TEST_EDIT_NOTICE.format(name=" · ".join(os.path.basename(g) for g in gone[:3]))
    shown =" · ".join(f"「{w}」" for w in list(hits)[:3]) + (f" 외 {len(hits) - 3}곳" if len(hits) > 3 else "")
    kinds = list(dict.fromkeys(hits.values()))
    what = f"{' · '.join(KIND_TEXT[k] for k in kinds)}을(를) 바꿀 수 있는 명령입니다(읽기 · 시험 실행 · 프레임워크 도구 실행이 아님): {shown}"
    return _blocked(project, "command", command, kinds, what, '{"command": "<이 명령 그대로>", "reason": "<말씀 · 날짜>"}',
                    amend="baseline" in kinds and any(os.path.basename(w) in BASELINE_FILES for w in hits))


SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")


def _subs_safe(word, base, ctx):
    """낱말 속 명령 치환($(…) · `…`)이 모두 쓰지 않는 명령(프레임워크 도구 실행 등)인가 — 안을 같은 검사로 다시 본다(2026-12-10 ⑧).
    괄호가 겹쳐 안을 꺼내지 못하면 안전하다고 보지 않는다."""
    inner = [a or b for a, b in SUBST.findall(word)]
    if not inner or SUBST.sub("", word).count("$(") or SUBST.sub("", word).count("`"):
        return False
    return not any(_analyze(i, base, ctx) for i in inner)


def shell_writes(command, project, framework, cwd=None, keep=()):
    """repo_guard 가 부른다(2회차 D19 · REQ-H07-74): 이 셸 명령이 프로젝트 폴더 안 어느 파일이든 쓰거나 지우거나 옮길 수 있으면 그 낱말 목록, 아니면 빈 목록.
    같은 허락 목록(읽기 · 시험 실행 · 프레임워크 도구 실행 · 읽기 전용 검사기 밖의 명령이 프로젝트 파일을 가리키면 쓰기로 봄)을 프로젝트 전체로 넓힌 것이다. keep = 프로젝트 폴더 바로 아래에서 늘 고칠 수 있는 파일 이름."""
    ctx = _context(project, framework)
    ctx["whole_project"] = True
    ctx["keep"] = {os.path.normcase(n) for n in keep}
    hits = {}
    for variant in dict.fromkeys((command, _unescape(command))):
        for word, kind in _analyze(variant, cwd or project, ctx).items():
            hits.setdefault(word, kind)
    return list(hits)
