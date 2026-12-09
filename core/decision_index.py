"""결정 기록 · 결정 색인 확정 지점 확인(H4 · 도구에 묶이지 않는다 · 파이썬 표준 라이브러리만).

결정 기록(결정기록.md)을 쓰는 순간에는 막지 않는다. 저장할 때와 단계를 넘어갈 때 core/result_compare.py 의 대조 항목 표(F08_ITEMS)가 이 파일의 함수를 불러 기록의 줄을 대조한다.
- 기록 줄의 꼴(여덟 칸 · 정해 둔 값 · 날짜 꼴 · 계기 · 바뀌는 것) = core/record_fields.py 가 맡고, 이 파일은 그 검사를 쉬운 말 문제 글로 옮기고 말씀 번호 · 옛 줄 보존을 더한다.
- 결정 색인 = 결정색인.md. 기록에서 만들며(build · 읽기만 하고 글을 낸다) 기록에 없는 칸은 「기록에 없음」, AI 가 채운 칸은 〈AI〉 표시를 단다.
쓰는 법: python decision_index.py build --project <폴더> [--fill 번호:칸=값 ...] | check --project <폴더>   (종료 0 통과 · 1 문제 · 2 쓰는 법이 틀림)
시험 = adapters/claude-code/test_final_h4.py. 한계 = 아래 shortcut 줄과 제작 기록.
"""
import argparse
import os
import re
import sys

import record_fields
import spoken_log

RECORD = "결정기록.md"
INDEX = "결정색인.md"
SPOKEN = re.compile(r"말씀\s*(\d+)")
HOW = ("그 줄 끝의 〔…〕 안에 빠진 칸을 `칸 이름: 값` 으로 채웁니다(모르는 값은 지어 적지 말고 「없음」 이라고 적거나 사용자께 여쭙니다). "
       "이미 저장한 옛 결정 줄은 고치지 않고, 바뀐 것은 새 줄을 더해 적습니다(옛 줄의 상태 변화는 결정 색인에 적힙니다).")


def _read(project, name):
    path = os.path.join(project, name)
    if not os.path.exists(path):
        return None  # 파일이 없으면 None(아직 적지 않음)이다 · 부르는 쪽이 「없습니다」 로 알리거나 대조를 건너뛴다
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read().replace("\r\n", "\n")
    except OSError as e:  # 있는데 못 읽는 것을 「없음」 으로 보면 단계 · 저장 대조가 말없이 건너뛰어진다
        raise OSError(f"{name} 이 있는데 읽지 못했습니다({e}). 읽을 수 있을 때까지(동기화 · 파일 잠김 확인) 멈춥니다") from e


def cells(line):
    """기록 줄 → (줄 머리 글, {칸: 값}). 칸 묶음이 없으면 칸은 빈 사전."""
    m = record_fields.BOX.search(line)
    if not m:
        return line[2:].strip(), {}
    got = {}
    for part in m.group(1).split("|"):
        k, sep, v = part.partition(":")
        if sep:
            got[k.strip()] = v.strip()
    return line[:m.start()][2:].strip(), got


def _where(i, line):
    body = cells(line)[0]
    return f"{i}번째 결정 줄(「{body[:24]}{'…' if len(body) > 24 else ''}」)"


# shortcut: 「바뀌는 것」 은 새 줄(적은 날이 2026-11-15 이후)의 칸이 비어 있지 않은지로만 · 「계기」 는 칸이 비어 있지 않은지로만 보고(「없음」 도 채운 것으로 셈) 적은 사정이 맞는지는 사람이 본다 — 적은 날을 옛 날짜로 적으면 칸 없이 지나간다(적은 날이 실제 날짜인지는 못 봄), 「사용자 원문」 줄은 확인한 범위의 말씀 번호가 말씀기록에 있는지만 본다(그 말씀이 정말 그 결정인지는 못 봄), 고칠 때 = 사정을 대충 적은 줄이 실제로 나올 때
def record_problems(project, text, before=None):
    """결정 기록 글 → 쉬운 말 문제 글 목록. 기록 줄(「- 」 로 시작)이 하나도 없으면 빈 목록(결정을 아직 적지 않은 기록은 막지 않는다). before = 이미 저장한 앞 판 글(옛 줄 보존 대조)."""
    lines = record_fields.record_lines(text or "")
    if not lines:
        return []
    heard = {r["n"] for r in spoken_log.read(project)} if os.path.exists(os.path.join(project, spoken_log.LOG_NAME)) else None
    out = []
    old_lines = set(record_fields.record_lines(before)) if before is not None else set()
    for i, line in enumerate(lines, 1):
        body, got = cells(line)
        out += [f"{_where(i, line)}: {p}" for p in record_fields.line_problems(line, False)]
        if line not in old_lines and got.get("적은 날", "") >= record_fields.CHANGE_FROM and not got.get(record_fields.CHANGE):  # K10 REQ-H02-65: 새 줄은 계기와 함께 「바뀌는 것」 칸도 있어야 한다
            out.append(f"{_where(i, line)}: 「{record_fields.CHANGE}」 칸이 없거나 비어 있음 — 계기(무엇이 있어서 정했는지)와 함께 그래서 무엇이 바뀌는지를 그 줄 끝의 〔…〕 안에 `{record_fields.CHANGE}: …` 으로 적습니다")
        if not body:
            out.append(f"{_where(i, line)}: 그래서 무엇이 바뀌는지(줄 머리의 결정 글)가 비어 있음")
        if got.get("누가") == "사용자 원문" and heard is not None:
            nums = [int(n) for n in SPOKEN.findall(got.get("확인한 범위", ""))]
            if not nums:
                out.append(f"{_where(i, line)}: 사용자 원문이라고 했는데 「확인한 범위」 에 말씀 번호(예: 말씀 3)가 없음")
            else:
                out += [f"{_where(i, line)}: 말씀 {n} 이 말씀기록에 없음(번호는 지어 쓰지 않습니다)" for n in nums if n not in heard]
    if before is not None:
        kept = set(lines)
        out += [f"이미 저장한 옛 결정 줄이 고쳐졌거나 사라졌습니다: 「{l[:50]}」" for l in record_fields.record_lines(before) if l not in kept]
    return out


def build_index(text, fills=None, ledger=None):
    """결정 기록 글 → 결정 색인 글(읽기만 한다). 칸은 기록에서 그대로 옮기고, 기록에 없는 칸은 「기록에 없음」(fills = {줄 번호: {칸: 값}} 이 있으면 AI 가 채운 값으로 〈AI〉 표시를 단다)."""
    fills = fills or {}
    out = ["# 결정 색인", "", "결정기록.md 에서 만든 읽기용 색인입니다. 칸은 기록에서 그대로 옮겼고, 기록에 없는 칸은 「기록에 없음」, AI 가 채운 칸은 〈AI〉 표시가 붙습니다.", ""]
    for i, line in enumerate(record_fields.record_lines(text or ""), 1):
        body, got = cells(line)
        cols = []
        for f in record_fields.FIELDS:
            if got.get(f):
                cols.append(f"{f}: {got[f]}")
            elif f in fills.get(i, {}):
                cols.append(f"{f}: {record_fields.AI_MARK}{fills[i][f]}")
            else:
                cols.append(f"{f}: {record_fields.NOT_FOUND}")
        out.append(f"- {body} 〔{' | '.join(cols)}〕")
    if ledger:  # Plan-결정장부: 말씀 훅이 적은 사용자 결정(결정마다 가장 나중 줄 · 표 줄이라 위 기록 줄 대조에 섞이지 않는다)
        out += ["", "## 결정 장부(결정장부.jsonl · 말씀 훅이 적음)", "", "| 결정 | 상태 | 요청 | 말씀 | 날짜 |", "|---|---|---|---|---|"]
        cell = lambda v: " ".join(str(v).replace("|", "/").split())[:120]
        out += [f"| {r['결정']} | {r.get('상태', '')} | {cell(r.get('요청', ''))} | {r.get('말씀', '')}: {cell(r.get('원문', ''))} | {r.get('정한 날', '')} |" for r in ledger]
    return "\n".join(out) + "\n"


# shortcut: 색인은 줄 머리 글로 기록 줄과 짝지으므로 같은 글의 결정이 둘이면 앞의 것과 짝지어진다, 상태 칸은 옛 줄을 고치지 않는 대신 색인에서 바뀔 수 있어 견주지 않는다, 고칠 때 = 같은 글의 결정이 실제로 나올 때
def index_problems(project, record_text, index_text, strict=True):
    """결정 색인 → 쉬운 말 문제 글 목록. 기록에 결정 줄이 있는데 색인이 없거나(index_text 가 None), 색인 칸이 기록과 다르거나, 기록에 없는 칸을 AI 가 채웠는데 표시가 없으면 문제."""
    lines = record_fields.record_lines(record_text or "")
    if not lines:
        return []
    mk = "`python framework/core/decision_index.py build --project .` 로 색인 글을 만들어 결정색인.md 로 저장합니다(AI 가 채운 칸은 --fill 로 표시가 붙습니다)"
    if index_text is None:
        return [] if not strict else [f"결정 기록에 결정 줄이 {len(lines)}개 있는데 결정 색인(결정색인.md)이 없습니다. {mk}"]
    out = [f"결정 색인 {p}" for p in record_fields.check(index_text, index=True) if not p.startswith("기록 줄(")]
    by_body = {}
    for line in record_fields.record_lines(index_text):
        by_body.setdefault(cells(line)[0], []).append(cells(line)[1])
    for i, line in enumerate(lines, 1):
        body, got = cells(line)
        match = by_body.get(body)
        if not match:
            if strict:  # 저장할 때는 색인이 기록을 못 따라온 것을 거절하지 않는다(결정을 더할 때마다 색인을 다시 만들게 하지 않는다 · 단계를 넘어갈 때만 빠진 줄을 본다)
                out.append(f"{_where(i, line)}: 결정 색인에 없습니다. {mk}")
            continue
        for f in record_fields.FIELDS:
            v = match[0].get(f, "")
            if got.get(f):
                if f != "상태" and v != got[f]:
                    out.append(f"{_where(i, line)}: 색인의 「{f}」 이 기록과 다릅니다(기록 「{got[f]}」 · 색인 「{v}」) — 색인은 기록의 칸을 그대로 옮깁니다")
            elif v != record_fields.NOT_FOUND and not v.startswith(record_fields.AI_MARK):
                out.append(f"{_where(i, line)}: 기록에 없는 「{f}」 칸을 AI 가 채웠는데 〈AI〉 표시가 없습니다(기록에서 찾지 못한 칸은 「기록에 없음」 이라고 적습니다)")
    return out


def _git_text(project, ref):
    from secret_guard import _git
    ok, text = _git(project, "show", ref)
    return text.replace("\r\n", "\n") if ok else None


def stage_problems(project):
    """단계를 넘어갈 때: 작업 폴더의 결정 기록 · 색인을 마지막 저장본과 견준 문제 글 목록(결정 기록이 없으면 빈 목록)."""
    text = _read(project, RECORD)
    if text is None:
        return []
    return record_problems(project, text, _git_text(project, "HEAD:./" + RECORD))


def stage_index_problems(project):
    text = _read(project, RECORD)
    return [] if text is None else index_problems(project, text, _read(project, INDEX))


def save_problems(project, staged):
    """저장할 때: 올려 둔 결정 기록 · 색인을 앞 저장본과 견준 문제 글 목록. staged = 올려 둔 파일 이름들."""
    if RECORD not in staged:
        return []
    text = _git_text(project, ":" + RECORD)
    return [] if text is None else record_problems(project, text, _git_text(project, "HEAD:" + RECORD))


def save_index_problems(project, staged):
    if RECORD not in staged and INDEX not in staged:
        return []
    text = _git_text(project, ":" + RECORD) if RECORD in staged else _read(project, RECORD)
    if text is None:
        return []
    index = _git_text(project, ":" + INDEX) if INDEX in staged else None
    return [] if index is None else index_problems(project, text, index, strict=False)


def _fills(items):
    out = {}
    for it in items or []:
        m = re.fullmatch(r"(\d+):([^=]+)=(.+)", it.strip())
        if not m or m.group(2).strip() not in record_fields.FIELDS:
            raise ValueError(f"--fill 「{it}」 은 `번호:칸=값` 꼴이어야 하고 칸은 {' · '.join(record_fields.FIELDS)} 가운데 하나여야 합니다")
        out.setdefault(int(m.group(1)), {})[m.group(2).strip()] = m.group(3).strip()
    return out


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["build", "check"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--fill", action="append")
    try:
        a = ap.parse_args(argv)
        fills = _fills(a.fill)
    except SystemExit:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return 2, "쓰는 법: python decision_index.py build --project <폴더> [--fill 번호:칸=값 ...] | check --project <폴더>"
    except ValueError as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return 2, str(e)
    text = _read(a.project, RECORD)
    if text is None:
        return 2, f"{RECORD} 가 없습니다(결정을 아직 적지 않았습니다)."
    if a.mode == "build":
        lines = record_fields.record_lines(text)
        bad = [n for n in fills if n < 1 or n > len(lines)]
        if bad:
            return 2, f"--fill 의 줄 번호 {' · '.join(map(str, bad))} 이(가) 결정 줄(1 ~ {len(lines)}) 밖입니다."
        gave = [(n, c) for n, d in fills.items() for c in d if cells(lines[n - 1])[1].get(c)]
        if gave:
            return 2, "기록에 이미 있는 칸은 AI 가 바꾸지 않습니다: " + " · ".join(f"{n}번 {c}" for n, c in gave)
        import decision_ledger
        decision_ledger.sync(a.project)
        return 0, build_index(text, fills, list(decision_ledger.current(a.project).values())).rstrip("\n")
    found = record_problems(a.project, text, _git_text(a.project, "HEAD:./" + RECORD)) + index_problems(a.project, text, _read(a.project, INDEX))
    if found:
        return 1, f"결정 기록 · 색인 확인: 문제 {len(found)}\n" + "\n".join("- " + f for f in found) + "\n할 일: " + HOW
    return 0, "결정 기록 · 색인 확인: 통과"


if __name__ == "__main__":
    code, msg = main(sys.argv[1:])
    sys.stdout.buffer.write((msg + "\n").encode("utf-8"))  # 콘솔 인코딩과 상관없이 UTF-8 로
    sys.exit(code)
