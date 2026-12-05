"""G1 — 스킬 원본(core/skills/<이름>/SKILL.md)을 도구마다 스킬 폴더로 복사한다. 세 연결층이 함께 쓴다.

Claude Code = .claude/skills/ · Codex = .agents/skills/ · Antigravity = .agent/skills/ (위치는 각 도구의 스킬 문서 · 계획 Plan-지시파일스킬.md).
복사본의 머리 칸(--- … ---) 바로 뒤에 표지(MARK)를 붙인다. 표지가 있는 파일은 프레임워크가 만든 것이라 새로 만들고, 표지가 없는 같은 이름 파일은 사용자 파일이라 아무것도 쓰지 않고 멈춘다(CLAUDE.md 와 같은 규칙).
시험 = 구현/adapters/claude-code/test_final_g1.py · 구현/test_install.py.
"""
import os

MARK = "<!-- 프레임워크가 원본(core/skills/{name}/SKILL.md)에서 만든 파일입니다. 직접 고치지 말고 원본을 고친 뒤 설치 명령을 다시 실행하십시오. -->"


def sources(framework):
    """(이름, 원본 글) 목록 · 스킬 폴더가 없는 프레임워크(시험용 가짜 포함)는 빈 목록."""
    root = os.path.join(framework, "core", "skills")
    out = []
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            path = os.path.join(root, name, "SKILL.md")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    out.append((name, f.read()))
    return out


def with_mark(name, text):
    lines = text.split("\n")
    ends = [i for i, line in enumerate(lines) if line.strip() == "---"]
    at = ends[1] + 1 if len(ends) >= 2 else 0
    return "\n".join(lines[:at] + [MARK.format(name=name)] + lines[at:])


def conflicts(framework, project, rel):
    """같은 이름인데 프레임워크가 만든 것이 아닌 파일의 경로들."""
    found = []
    for name, _ in sources(framework):
        target = os.path.join(project, rel, name, "SKILL.md")
        if os.path.exists(target):
            with open(target, encoding="utf-8", errors="replace") as f:
                head = f.read(2000)
            if MARK.format(name=name) not in head:
                found.append(target)
    return found


def write(framework, project, rel):
    """스킬 복사본을 쓴다(충돌 검사는 부른 쪽이 먼저) → 쓴 경로들."""
    made = []
    for name, text in sources(framework):
        target = os.path.join(project, rel, name, "SKILL.md")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(with_mark(name, text))
        made.append(target)
    return made
