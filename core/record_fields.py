"""기록 여섯 칸과 결정 색인 검사(나중 검사 · 막지 않음 · 도구에 묶이지 않는 핵심).

TF-B023 REQ-H02-68 ~ 73. 칸과 정해 둔 값 = 명세 1.10판 원문 단위 H02-527 · H02-528.
꼴: 「- 」로 시작하는 기록 줄 끝에 〔누가: … | 적은 쪽: … | 확인한 범위: … | 정한 날: … | 적은 날: … | 계기: … | 분류: … | 상태: …〕.
글의 뜻은 읽지 않고 이 꼴만 읽는다(시제품 3차가 정규식으로 뜻을 읽다 리뷰 세 번 반려됨).
쓰는 법: python record_fields.py records <파일> [--before <앞 판>] | index <파일> → 종료 코드 0 통과 · 1 문제 · 2 쓰는 법이 틀림.
시험 = 같은 폴더 test_record_fields.py.
"""
import argparse
import re
import sys

FIELDS = ["누가", "적은 쪽", "확인한 범위", "정한 날", "적은 날", "계기", "분류", "상태"]
WHO = {"사용자 원문", "사용자 확인", "AI 판단", "자료에서 읽음"}
WRITER = {"사용자", "AI"}  # 「그 줄을 적은 쪽」 [AI 해석 · 값 둘]
STATUS = re.compile(r"유효|바뀜\(\S[^)]*\)|취소|실행 전|결정 전")  # 「바뀜과 바꾼 결정」 = 바뀜(바꾼 결정)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
CHANGE = "바뀌는 것"  # K10 REQ-H02-65: 계기(무엇이 있어서 정했는지)와 짝인 「그래서 무엇이 바뀌는지」 칸 — 기록 줄의 아홉 번째 칸(여덟 칸 FIELDS 에는 넣지 않는다: 옛 줄과 색인이 그대로 읽히게)
CHANGE_FROM = "2026-11-15"  # 이 날 이후에 적은 새 결정 줄부터 CHANGE 칸을 요구한다(옛 줄 · 옛 색인은 그대로 둔다)
NOT_FOUND = "기록에 없음"
AI_MARK = "〈AI〉"
BOX = re.compile(r"〔([^〔〕]*)〕[ \t]*$")


def record_lines(text):
    return [l for l in text.splitlines() if l.startswith("- ")]


def line_problems(line, index):
    m = BOX.search(line)
    if not m:
        return ["칸 묶음 〔…〕이 줄 끝에 없음"]
    got = {}
    for part in m.group(1).split("|"):
        k, sep, v = part.partition(":")
        if sep:
            got[k.strip()] = v.strip()
    out = []
    missing = [f for f in FIELDS if f not in got]
    if missing:
        out.append("빠진 칸 = " + " · ".join(missing))
    for f, v in got.items():
        if f not in FIELDS:
            continue
        if index and v == NOT_FOUND:
            continue
        if index and v.startswith(AI_MARK):
            v = v[len(AI_MARK):].strip()
        if not v:
            out.append(f"「{f}」이 비어 있음" + ("(사용자가 확인한 범위가 없으면 「없음」)" if f == "확인한 범위" else ""))
        elif f == "누가" and v not in WHO:
            out.append(f"「누가」 값 「{v}」은 정해 둔 값이 아님(" + " · ".join(sorted(WHO)) + ")")
        elif f == "적은 쪽" and v not in WRITER:
            out.append(f"「적은 쪽」 값 「{v}」은 정해 둔 값이 아님(사용자 · AI)")
        elif f == "상태" and not STATUS.fullmatch(v):
            out.append(f"「상태」 값 「{v}」은 정해 둔 값이 아님(유효 · 바뀜(바꾼 결정) · 취소 · 실행 전 · 결정 전)")
        elif f in ("정한 날", "적은 날") and not DATE.fullmatch(v):
            out.append(f"「{f}」 값 「{v}」이 날짜 꼴(YYYY-MM-DD)이 아님")
    return out


def check(text, index=False, before=None):
    lines = record_lines(text)
    if not lines:
        return ["기록 줄(「- 」로 시작)이 하나도 없음"]
    out = [f"{i}번째 기록 줄: {p}" for i, l in enumerate(lines, 1) for p in line_problems(l, index)]
    if before is not None:
        kept = set(lines)
        out += [f"앞 판의 기록 줄이 고쳐졌거나 사라짐: {l[:60]}" for l in record_lines(before) if l not in kept]
    return out


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["records", "index"])
    ap.add_argument("path")
    ap.add_argument("--before")
    try:
        args = ap.parse_args(argv)
    except SystemExit:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return 2, "쓰는 법: python record_fields.py records <파일> [--before <앞 판>] | index <파일>"
    try:
        with open(args.path, encoding="utf-8-sig") as f:
            text = f.read()
        before = None
        if args.before:
            with open(args.before, encoding="utf-8-sig") as f:
                before = f.read()
    except (OSError, UnicodeDecodeError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return 2, f"파일을 읽지 못했습니다({e})."
    found = check(text, index=args.mode == "index", before=before)
    if found:
        return 1, f"기록 칸 검사({args.path}): 문제 {len(found)}\n" + "\n".join(found)
    return 0, f"기록 칸 검사({args.path}): 통과(기록 줄 {len(record_lines(text))})"


if __name__ == "__main__":
    code, msg = main(sys.argv[1:])
    sys.stdout.buffer.write((msg + "\n").encode("utf-8"))  # 콘솔 인코딩과 상관없이 UTF-8 로
    sys.exit(code)
