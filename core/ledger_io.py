"""표 파일(작업 장부 · 검증 계획 · 작업 배정표) 읽기를 한 곳에서 한다(2회차 마감 2회째 중-5 · 전체 과정이 아닌 2차 리뷰).

엑셀에서 「CSV UTF-8」이 아닌 일반 CSV 로 다시 저장하면 한글 윈도의 글자 저장 방식(cp949)으로 저장된다. 읽는 곳마다 각자 UTF-8 로만 읽으면 코드 관문은 「작업 계획이 바뀐 것」이라고 거짓말을 하고
ready · task · report 는 트레이스백이 나온다. 이 모듈이 UTF-8 → cp949 차례로 풀어 읽고(내용이 같으면 판 지문도 같다), 어느 쪽으로도 못 풀면 모두 같은 쉬운 글의 LedgerEncodingError 를 낸다.
도구에 묶이지 않는다(파이썬 표준 라이브러리만). 시험 = adapters/claude-code/test_round2_close3.py 의 LedgerEncoding.
"""
import csv
import io
import os


class LedgerEncodingError(UnicodeError):
    """표 파일의 글자 저장 방식을 읽지 못함 — 글이 사용자에게 그대로 간다."""


def easy_text(path):
    return (f"표 파일 「{os.path.basename(path)}」 의 글자 저장 방식을 읽지 못했습니다. 엑셀에서 「다른 이름으로 저장」 → 「CSV UTF-8(쉼표로 분리)」 로 다시 저장해 주십시오"
            "(승인 뒤의 표 파일은 AI 가 고칠 수 없어 사용자가 다시 저장해야 합니다).")


def read_text(path):
    """표 파일을 글로 읽는다: UTF-8(머리표 있어도 됨) → 안 되면 cp949(엑셀 일반 CSV). 둘 다 안 되면 LedgerEncodingError."""
    with open(path, "rb") as f:
        raw = f.read()
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError as _err:  # 이 글자 방식으로 안 읽히면 다음 방식(cp949)을 시도한다 · 모두 안 되면 아래에서 LedgerEncodingError 를 올린다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("ledger_io:read_text", _err)
            continue
    raise LedgerEncodingError(easy_text(path))


def split_head(text):
    """표 글의 맨 앞 「#」 줄(작업장부.csv 의 판 줄)을 떼어 (머리 줄 · 나머지 글)로 돌려준다. 머리 줄이 없으면 ("", 글 그대로)."""
    if text.startswith("#"):
        head, _, rest = text.partition("\n")
        return head.rstrip("\r"), rest
    return "", text


def read_table(path):
    """표 파일을 읽어 (머리 줄 · 칸 이름 목록 · 줄 목록)을 돌려준다. 첫 줄이 「#」 이면 판 줄로 보고 칸 이름에 넣지 않는다 — 장부를 읽는 곳은 모두 이 함수(또는 read_rows)를 쓴다(G6e1).
    글자 저장 방식은 read_text 한 곳에서(못 읽으면 LedgerEncodingError)."""
    head, rest = split_head(read_text(path))
    reader = csv.DictReader(io.StringIO(rest, newline=""))
    rows = list(reader)
    return head, reader.fieldnames, rows


def table_of_text(text):
    """표 글 → (칸 이름 목록, 줄 목록). 첫 「#」 판 줄은 뺀다(K21 의 저장판 대조가 칸 이름까지 씀 · 장부를 손으로 읽는 곳을 여기 한 곳으로)."""
    reader = csv.DictReader(io.StringIO(split_head(text.lstrip("﻿"))[1], newline=""))
    rows = list(reader)
    return list(reader.fieldnames or []), rows


def rows_of_text(text):
    """표 글(파일이 아니라 글 · 예: 파일 도구가 쓰려는 새 내용)의 줄 목록. 첫 「#」 판 줄은 뺀다(G10a 의 끝 표시 쓰기 막기가 씀)."""
    return table_of_text(text)[1]


def read_rows(path):
    """표 파일의 줄 목록(첫 「#」 판 줄은 뺌)."""
    return read_table(path)[2]


def unreadable(path):
    """파일이 있는데 글자 저장 방식을 못 읽으면 쉬운 글, 아니면(없음 · 읽힘) None."""
    try:
        read_text(path)
    except LedgerEncodingError as e:  # 글자 방식 오류를 글로 돌려주어 부르는 쪽이 알린다
        return str(e)
    except OSError as _err:  # 파일이 없거나 못 여는 것은 글자 방식 문제가 아니라 None 이다(함수 설명대로)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("ledger_io:unreadable", _err)
        return None
    return None
