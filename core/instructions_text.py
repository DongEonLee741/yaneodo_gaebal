"""G1 — 지시 원본이 전역 지시(core/instructions.md)와 스킬 원본(core/skills/*/SKILL.md)으로 나뉘었다.
지시 문장을 글자로 찾는 시험은 이 함수들로 둘을 이어 읽는다(문장이 어느 쪽에 있든 같은 시험이 같은 뜻으로 돈다).
시험 = adapters/claude-code/test_final_g1.py.
"""
import os

REFERENCE = os.path.join("..", "dev", "rules_reference.md")  # 줄이기 전 지침 원문(늘 읽히지 않고 필요할 때 읽는 곳)

# 예전에 한 절이던 곳이 스킬로 나뉘어 절 머리가 사라졌다 → 그 절의 내용이 지금 들어 있는 스킬들(절 단위로 찾던 시험이 범위를 잃지 않게)
SECTION_SKILLS = {
    "## 처음 구상과 사람용 명세": ("fw-idea", "fw-idea-talk", "fw-idea-risk", "fw-human-spec"),
    "## 회차 끝": ("fw-verify",),
}


def read_all(core_dir, only=None, with_global=True):
    """전역 지시 + 스킬 원본(이름 차례)을 줄바꿈으로 이은 글. core_dir = 프레임워크의 core 폴더. only = 이 스킬들만(None 이면 전부)."""
    parts = []
    if with_global:
        for name in ("instructions.md", REFERENCE):  # 2026-11-22 지침 줄이기: 늘 읽히는 글에서 빠진 규칙은 원문 그대로 참고 파일에 있다(지우지 않음)
            path = os.path.join(core_dir, name)
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    parts.append(f.read())
    skills = os.path.join(core_dir, "skills")
    if os.path.isdir(skills):
        for name in sorted(os.listdir(skills)):
            path = os.path.join(skills, name, "SKILL.md")
            if os.path.isfile(path) and (only is None or name in only):
                with open(path, encoding="utf-8") as f:
                    parts.append(f.read())
    return "\n".join(parts)


def read_section(core_dir, title):
    """옛 절 하나(title = 「## …」 머리)의 글. 스킬로 나뉜 절은 그 스킬들의 글(절을 이은 전역 쪽 글을 더함) · 그 밖의 절은 전체."""
    only = SECTION_SKILLS.get(title)
    if only is None:
        return read_all(core_dir)
    text = read_all(core_dir, only=only, with_global=False)
    if title == "## 처음 구상과 사람용 명세":  # 이 절의 전역에 남은 줄은 「구상과 명세 단계에서 늘 지킬 것」 절로 옮겼다
        whole = read_all(core_dir, only=())  # 그 절은 줄인 지침이 아니라 참고 원문에 있다(2026-11-22)
        head = "## 구상과 명세 단계에서 늘 지킬 것"
        start = whole.index(head)
        end = whole.find("\n## ", start + 5)
        text += "\n" + whole[start:end if end > 0 else len(whole)]
    return text
