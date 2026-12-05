"""프로젝트 설정(project.json)에 고른 도구가 하나 적혀 있는지 검사한다.

T-U00-001 REQ-H08-14 · T-U00-002 REQ-S0-03.
꼴: {"tool": "claude-code" | "codex" | "antigravity"}
쓰는 법: python core/project_config.py <project.json 경로>  → 통과면 종료 코드 0, 아니면 1 과 까닭, 경로를 빠뜨리면 2.
시험 = 같은 폴더 test_project_config.py.
"""
import json
import sys

TOOLS = ("claude-code", "codex", "antigravity")


def _no_repeated_keys(pairs):
    keys = [k for k, _ in pairs]
    repeated = sorted({k for k in keys if keys.count(k) > 1})
    if repeated:
        raise ValueError(f"같은 칸이 두 번 적힘: {', '.join(repeated)}")
    return dict(pairs)


def problems(path):
    try:
        with open(path, encoding="utf-8-sig") as f:  # -sig: PowerShell 5.1 이 붙이는 머리표(BOM)도 읽는다
            data = json.load(f, object_pairs_hook=_no_repeated_keys)
    except (OSError, ValueError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return [f"설정을 읽지 못함: {path} ({e})"]
    tool = data.get("tool") if isinstance(data, dict) else None
    if not isinstance(tool, str):
        return [f"tool 칸에 도구 이름 하나를 적어야 함(지금 = {tool!r}) · 고를 수 있는 것: {', '.join(TOOLS)}"]
    if tool not in TOOLS:
        return [f"모르는 도구: {tool} · 고를 수 있는 것: {', '.join(TOOLS)}"]
    return []


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")  # 훅이 -X utf8 없이 불러도 알림이 UTF-8 이다(F2 §4 규칙 ①)
    if len(sys.argv) != 2:
        print("쓰는 법: python core/project_config.py <project.json 경로>", file=sys.stderr)
        sys.exit(2)
    found = problems(sys.argv[1])
    for p in found:
        print(p, file=sys.stderr)
    sys.exit(1 if found else 0)
