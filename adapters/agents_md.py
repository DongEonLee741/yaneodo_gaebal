"""Codex · Antigravity 연결층이 함께 쓰는 것: 핵심의 지시 원본(core/instructions.md)으로 프로젝트의 AGENTS.md 를 만든다(설계 계획 상세-1 · 상세-2).

TF-B110 REQ-S0-02 · REQ-S0-04. 두 도구 모두 지시 파일로 AGENTS.md 를 읽는다(설계 기록 F1 §6.2).
첫 줄이 표지(MARK)인 AGENTS.md 는 프레임워크가 만든 것이라 새로 만들고, 사용자가 쓴 AGENTS.md 는 까닭과 함께 멈춘다(승인-2).
부르는 곳 = adapters/codex/build.py · adapters/antigravity/build.py · 시험 = 구현/test_install_agents.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skills_install  # noqa: E402

MARK = "<!-- 프레임워크가 원본(core/instructions.md)에서 만든 파일입니다. 직접 고치지 말고 원본을 고친 뒤 설치 명령을 다시 실행하십시오. -->"


NO_HOOK_NOTE = ("\n\n## 이 도구에서 스킬을 부르는 법\n\n"
                "이 도구에는 스킬을 불렀는지 보고 알려 주는 훅이 아직 없습니다. 그래서 단계가 바뀔 때마다, 그리고 말씀을 받고 일을 시작할 때마다 스스로 지금 단계(단계.json)의 스킬을 먼저 부릅니다. "
                "스킬은 이 프로젝트의 스킬 폴더에 `<이름>/SKILL.md` 로 있으며, 부르는 도구가 없으면 그 파일을 읽습니다. 대화가 압축되었거나 새 대화이면 다시 부릅니다.\n")


def build(framework, project, skills_rel=None):
    with open(os.path.join(framework, "core", "instructions.md"), encoding="utf-8") as f:
        source = f.read()
    target = os.path.join(project, "AGENTS.md")
    clash = skills_install.conflicts(framework, project, skills_rel) if skills_rel else []
    for p in clash:
        print(f"{p} 이(가) 이미 있고 프레임워크가 만든 파일이 아니어서 덮어쓰지 않았습니다. 그 파일의 내용을 다른 곳에 옮겨 두거나 이름을 바꾼 뒤 설치 명령을 다시 실행해 주십시오.", file=sys.stderr)
    if clash:
        return 1
    if os.path.exists(target):
        with open(target, encoding="utf-8", errors="replace") as f:  # 사용자 파일은 어떤 인코딩일지 모른다
            first = f.readline().rstrip("\r\n")
        if first != MARK:
            print(f"{target} 이(가) 이미 있고 프레임워크가 만든 파일이 아니어서 덮어쓰지 않았습니다. "
                  "그 파일의 내용을 다른 곳에 옮겨 두거나 이름을 바꾼 뒤 설치 명령을 다시 실행해 주십시오.", file=sys.stderr)
            return 1
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(MARK + "\n" + source + (NO_HOOK_NOTE if skills_rel and skills_install.sources(framework) else ""))
    made = skills_install.write(framework, project, skills_rel) if skills_rel else []
    print(f"만듦: {target}" + (f"\n만듦: 스킬 {len(made)}개({skills_rel})" if made else ""))
    return 0
