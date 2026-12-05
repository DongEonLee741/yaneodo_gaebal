"""프레임워크를 프로젝트에 설치한다: 고른 도구의 연결층이 핵심을 읽어 그 도구의 파일을 만든다(설계 계획 승인-2 · 상세-1).

T-U01-004 REQ-H02-51 · TP-B086 REQ-H08-13(설치가 끝나면 그 도구의 limits.md 자리를 알림).
쓰는 법: python <프레임워크 폴더>/install.py <도구>  (도구 = core/project_config.py 의 TOOLS)
프로젝트 폴더 = 프레임워크 폴더의 바로 위 폴더. 성공이면 종료 코드 0, 멈추면 1 과 까닭, 도구를 빠뜨리면 2.
시험 = 같은 폴더 test_install.py.
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "core"))
from project_config import TOOLS  # noqa: E402

SPEC_JUDGE_NOTICE = ("알림: 명세를 승인할 때마다 다른 AI 가 사람용 명세를 한 번 읽어 어려운 말 · 모호한 기준 · 번호만 있는 설명을 짚고, 어긴 곳이 있으면 승인을 멈춥니다(기본으로 켜져 있습니다. 승인은 드문 일이라 사용량이 적습니다).\n"
                     "끄고 싶으면 프로젝트 폴더의 project.json 에 \"judge_spec\": false 를 한 줄 적습니다(다른 점검은 그대로입니다). 다시 켜려면 그 줄을 지우거나 true 로 바꿉니다.\n"
                     "알림: 답과 말씀을 판정할 때도 작은 AI(claude 명령)를 부르므로 사용량이 듭니다. 보내는 글의 비밀값은 가립니다. "
                     "끄려면 .claude/settings.json 의 env 에서 FRAMEWORK_JUDGE 를 off 로 바꿉니다(그러면 낱말 검사로 물러납니다).")


def main(args):
    if len(args) != 1:
        print(f"쓰는 법: python install.py <도구> · 고를 수 있는 것: {', '.join(TOOLS)}", file=sys.stderr)
        return 2
    tool = args[0]
    if tool not in TOOLS:  # 이름을 경로에 넣기 전에 거른다: 「..」 같은 이름이 연결층 폴더 밖을 부르지 못하게
        print(f"모르는 도구: {tool} · 고를 수 있는 것: {', '.join(TOOLS)}", file=sys.stderr)
        return 1
    build = os.path.join(HERE, "adapters", tool, "build.py")
    if not os.path.isfile(build):
        print(f"{tool} 연결층이 아직 없어서 설치하지 않았습니다(찾은 자리: {build}).", file=sys.stderr)
        return 1
    code = runpy.run_path(build)["build"](HERE, os.path.dirname(HERE))
    limits = os.path.join(HERE, "adapters", tool, "limits.md")
    if code == 0:
        print("설치가 끝났습니다.")
        from stage_guard import GAPS_NOTICE  # T2-S05 REQ-H07-185: 단계를 막지 못하는 길을 쉬운 말로 알린다
        print("\n".join(GAPS_NOTICE))
        if os.path.isfile(limits):  # TP-B086 REQ-H08-13 — 고른 도구에서 막을 수 있는 것 · 못 막는 것을 사용자에게 보인다
            print("다음에 할 일: 아래 파일을 열어 읽어 보십시오. 이 프레임워크가 지금 막아 주는 것과 아직 막지 못하는 것이 적혀 있습니다.")
            print(limits)
        if tool == "claude-code":  # T7: 명세 승인 때 다른 AI 가 읽는 점검이 기본으로 켜졌음을 알리고 끄는 법을 쉬운 말로 적는다
            print(SPEC_JUDGE_NOTICE)
        print("이 폴더에서 Claude Code 를 새로 열어야 장치가 돕니다.")  # T1-C9 A13 · 이미 연 세션에는 새 장치가 아직 걸리지 않는다
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")  # 기본 설정으로 불러도 알림이 UTF-8 이다(F2 §4 규칙 ①)
    sys.exit(main(sys.argv[1:]))
