"""뜻밖의 오류 기록(REQ-H07-71 · 2026-11-20 사용자 「네, 그렇게」 · 부딪힘 C-1 의 결정).

어떤 오류든 받아 넘기는 곳(except Exception)이 아무것도 남기지 않으면 오류가 조용히 사라진다. 그런 곳은 note() 를 불러
프로젝트 폴더의 오류기록.jsonl 에 한 줄을 남기고, 진행 보고(progress.py report)가 report_line() 으로 그 수를 보인다.
좁은 오류를 받는 곳은 note_broken() 을 부른다: 파일이 없는 경우(FileNotFoundError)는 기록하지 않고, 깨졌거나 읽을 수 없는 경우는 남긴다.
"""
import json
import os
import sys
import traceback
from datetime import datetime

FILE = "오류기록.jsonl"


def _argv_project(argv=None):
    """도구를 부를 때 적은 --project 값(없으면 None) · 「--project 폴더」 와 「--project=폴더」 둘 다 읽는다."""
    argv = sys.argv if argv is None else argv
    for i, arg in enumerate(argv):
        if arg == "--project" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--project="):
            return arg.split("=", 1)[1]
    return None


def _project(project=None):
    """오류기록을 둘 폴더: 부르는 쪽이 준 폴더 → 도구에 --project 로 알린 폴더 → 훅의 프로젝트 폴더 → 실행한 폴더(2026-11-22 REQ-H07-71: --project 로 알린 프로젝트에 남긴다)."""
    return project or _argv_project() or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def note(where, exc, project=None):
    """오류 한 건을 기록에 남긴다. 기록을 못 남겨도 부르는 쪽을 멈추지 않는다(이 함수는 오류를 올리지 않는다)."""
    try:
        frames = traceback.extract_tb(exc.__traceback__) if getattr(exc, "__traceback__", None) else []
        last = frames[-1] if frames else None
        row = {"at": datetime.now().isoformat(timespec="seconds"), "곳": str(where),
               "오류": f"{type(exc).__name__}: {str(exc)[:200]}",
               "줄": f"{os.path.basename(last.filename)}:{last.lineno}" if last else ""}
        with open(os.path.join(_project(project), FILE), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception as e:  # 기록 자체가 깨져도 부르는 쪽(대개 훅)을 멈추면 안 된다 · 기록이 기록을 부르면 끝이 없으니 표준 오류에 한 줄을 남긴다
        try:
            print(f"error_log: 오류기록에 남기지 못했습니다({type(e).__name__}) · 곳 {where} · 원래 오류 {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        except (OSError, ValueError):  # 표준 오류마저 닫혔으면 더 남길 곳이 없다
            pass


def note_broken(where, exc, project=None):
    """좁은 오류(OSError · ValueError 등)를 받아 기본값으로 넘어가는 곳이 부른다. 파일이 없는 것(FileNotFoundError)은 늘 있는 일이라 남기지 않고,
    파일이 있는데 깨졌거나 읽을 수 없는 것은 고장이므로 note() 로 오류기록에 남긴다(돌려줄 값과 판정은 부르는 쪽이 그대로 정한다)."""
    if not isinstance(exc, FileNotFoundError):
        note(where, exc, project)


def rows(project=None):
    try:
        with open(os.path.join(_project(project), FILE), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:  # 기록이 없으면 뜻밖의 오류가 없었던 것
        return []
    except (OSError, ValueError) as e:  # 기록을 못 읽으면 못 읽었다는 한 줄로 돌려 보고에 보인다
        return [{"곳": "error_log", "오류": f"오류기록을 읽지 못함({type(e).__name__})", "줄": ""}]


def report_line(project=None):
    """진행 보고의 한 줄. 기록이 없으면 빈 글."""
    got = rows(project)
    if not got:
        return ""
    last = got[-1]
    return f"뜻밖의 오류 기록 {len(got)}건({FILE} · 마지막: {last.get('곳')} {last.get('줄')} {last.get('오류')})"
