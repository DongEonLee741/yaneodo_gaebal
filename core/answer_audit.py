"""답 검사(2회차 D16 · 「강제할 만함」 항목들): 답 글을 받아 항목마다 맞음 · 어긋남 · 해당 없음을 가려 기록한다 — 되돌리지 않는다(나중 검사).

도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때 · 막지 않음).
기록 = 프로젝트 폴더의 답검사.jsonl(한 답 한 줄: 시각 · 글자 수 · 적용한 항목 · 어긋난 항목과 짧은 예시). 요약 = `python core/answer_audit.py summary`.
시험 = adapters/claude-code/test_round2_d16.py 의 AnswerAudit · test_round2_d17.py 의 RepeatQuestion(되묻기).

항목(요구 번호 · 무엇을 보나): 아래 ITEMS. 판정은 글의 꼴(줄 머리 칸 이름 · 낱말 · 코드 울타리)만 본다.
한계(adapters/claude-code/limits.md 에도 적음):
- 낱말과 줄 머리로만 보므로 뜻은 못 본다: 「완료 기준」 줄이 있어도 내용이 엉터리면 맞음으로 센다 · 지도 블록의 내용이 맞는지 · 앞으로의 길이 실제 전체 차례인지는 모른다.
- 업무 시작 · 큰 단계 전환 · 비용 알림 · 긴 답(800자 이상)은 낱말과 글자 수로 알아본다 — 놓치면 「해당 없음」이 되고, 다른 말을 오탐하면 어긋남이 헛으로 센다.
- 영역 밖 결정(REQ-H01-45)은 작은 AI 판정(decision_in_scope 거짓)이 있을 때 해당으로 세고(되돌아와 다시 쓴 답도 판정을 받음 · 2회차 마감 리뷰 1), 묻지 않고 스스로 정했다는 답은 「제가 정한 것:」 줄이 있거나 「제가 정했습니다」 꼴이 있을 때 해당으로 센다(판정이 없고 그런 낱말도 없으면 해당 없음 · 낱말을 못 쓴 채 스스로 정한 답은 못 잡음).
- 업무를 시작하는 답(REQ-H01-39)은 완료 기준 · 지도에 더해 사용자의 채택을 청하는 말(채택 · 동의 · 시작해도 될까요 꼴)이 있어야 맞음이고, 채택을 정말 받은 뒤에 진행했는지는 다음 답의 일이라 못 본다. 설계 계획 승인 장면(REQ-H05-53)도 칸 검사 장면에 든다.
- 되묻기(REQ-H03-53, 2회차 D17 · T11)는 앞 여섯 답의 질문과 글자 겹침(2글자 묶음 0.55 이상 · 8자 이상)으로 견준다: 바로 앞 답은 늘, 그보다 앞 답은 그 뒤에 사용자 말씀이 있을 때만 · 첫 답은 되돌리고 다시 쓴 답은 기록만 · 답을 바꾸거나 못 알아들었다는 말씀 뒤의 되묻기는 지나감 · 낱말이 거의 다른 말바꿈은 못 잡음.
- 이 검사는 답을 되돌리지 않는다. 숫자를 보고 지침이나 낱말을 고치는 것은 사람이 정한다.
"""
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I 로 불러도 같은 core 폴더의 answer_shape · report_fields 를 찾게
FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
AUDIT = os.path.join(PROJECT, "답검사.jsonl")
LONG = 800  # 이 글자 수 이상이면 긴 답
EXAMPLE = 60  # 기록에 남기는 예시 글자 수

ITEMS = {}  # 요구 번호 → 항목 이름(check 를 더할 때 채움)
CHECKS = []  # (요구 번호, 함수) · 함수(ctx) → None(해당 없음) | "" (맞음) | 어긋난 까닭 글


def check(item, name):
    """검사 함수를 등록한다."""
    def wrap(fn):
        ITEMS[item] = name
        CHECKS.append((item, fn))
        return fn
    return wrap


def _context(answer, verdict, prev_questions=None, seen_terms=None):
    """답 글을 한 번만 풀어 둔 것: 줄 · 칸 머리 줄 번호 · 지도 블록들 · 코드 울타리 밖 글."""
    from answer_shape import LABELS, _parse, map_of  # 같은 core 폴더 · 칸 이름 정규식을 답 끝 검사와 같게 쓴다
    lines, first, has_map, judged, outside = _parse(answer)
    think = "\n".join(line[LABELS["제 생각"].match(line).end():] for i, line in enumerate(lines) if i in set(outside) and LABELS["제 생각"].match(line))  # 「제 생각:」 줄의 글(본문 판정에서는 칸 머리 줄이라 빠져 있음)
    maps, fence, info, block = [], False, "", []
    for line in lines:
        if line.strip().startswith("```"):
            if not fence:
                fence, info, block = True, line.strip()[3:].strip(), []
            else:
                fence = False
                if info == "지도":
                    maps.append("\n".join(block))
        elif fence:
            block.append(line)
    return {"answer": answer, "verdict": verdict or {}, "lines": lines, "first": first, "has_map": has_map, "maps": maps,
            "outside_idx": outside, "text": "\n".join(lines[i] for i in outside), "body": "\n".join(judged), "long": len(answer) >= LONG, "map_of": map_of(answer),
            "questions": questions_of(answer), "prev_questions": prev_questions, "seen_terms": seen_terms, "think": think}


# ---- 항목 검사: 함수(ctx) → None(해당 없음) · ""(맞음) · 어긋난 까닭 글 ----
START = re.compile(r"(?:업무|작업|일|구현|개발|수정|제작)(?:을|를)?\s*시작(?:합니다|하겠습니다|할게요)|새 업무|새 작업|착수(?:합니다|하겠습니다)|작업에 들어(?:갑니다|가겠습니다)")  # K4: 같은 뜻의 다른 말투(착수 · 구현을 시작)도 시작하는 답으로 본다
DONE_LINE = re.compile(r"^[\s>*\-「]*(?:완료 기준|끝나는 조건|무엇이 되면 완료)[^:：\n]*[:：]", re.M)
# shortcut: 채택을 청하는 말은 낱말 꼴(채택 · 동의 · 이대로 시작해도 되는지 · 괜찮으시면 시작)로만 봐서 다른 말투는 놓치고, 청한 뒤 정말 채택을 받고 진행했는지는 못 본다(다음 답의 일), 고칠 때 = 놓친 말투가 실측될 때
ADOPT_ASK = re.compile(r"채택|동의해|승인해|이대로[^.!?\n]{0,25}(?:시작|진행)[^.!?\n]{0,12}(?:될까요|괜찮|좋을까요|해도|할까요)|(?:시작|진행)해도 (?:될까요|괜찮|좋을까요)|괜찮으시면[^.!?\n]{0,20}(?:시작|진행)|(?:시작|진행)(?:해도|할까요|할지)")


def start_missing(ctx, need_adopt=True):
    """업무를 시작하는 답이 빠뜨린 것 목록(시작하는 답이 아니면 None). need_adopt 가 거짓이면 채택을 청하는 말은 요구하지 않는다(K4: 승인한 작업 계획 안의 작업은 채택을 다시 받지 않는다)."""
    if not START.search(ctx["body"]):
        return None
    missing = []
    if not (DONE_LINE.search(ctx["text"]) or "되면 완료" in ctx["body"]):
        missing.append("완료 기준 한 줄")
    if not ctx["has_map"]:
        missing.append("지도")
    if need_adopt and not ADOPT_ASK.search(ctx["body"]):  # 2회차 마감 리뷰 1 REQ-H01-39 「채택을 받은 뒤 진행한다」: 시작하는 답이 채택을 청해야 한다
        missing.append("사용자의 채택을 청하는 말")
    return missing


@check("REQ-H01-39", "업무를 시작하는 답의 완료 기준 한 줄 · 지도")
def _start_answer(ctx):
    missing = start_missing(ctx)
    if missing is None:
        return None
    return f"업무를 시작하는 답에 {' · '.join(missing)}이 없음" if missing else ""


MINE_LINE = re.compile(r"^[\s>*\-「]*제가 정한 것\s*[:：]", re.M)


@check("REQ-H01-45", "다섯 영역 밖 사안의 「제가 정한 것」 한 줄 보고")
def _my_decision(ctx):
    # 2회차 마감 리뷰 1 REQ-H01-45: 작은 AI 판정이 영역 밖이라고 한 답 말고도, 묻지 않고 스스로 정했다고 알리는 답(「제가 정했습니다」 꼴)과 「제가 정한 것:」 줄이 있는 답도 잰다
    # (판정은 결정을 요청하지 않은 답을 「범위 안」으로 내므로 판정만으로는 AI 가 스스로 정한 답이 해당 없음이 된다)
    has_line = bool(MINE_LINE.search(ctx["text"]))
    if ctx["verdict"].get("decision_in_scope") is False:
        return "" if has_line else "영역 밖 사안인데 「제가 정한 것:」 줄이 없음"
    if has_line:
        return ""
    return "스스로 정했다고 알리는데 「제가 정한 것:」 줄이 없음" if SELF_DECIDED.search(ctx["body"]) else None


SELF_DECIDED = re.compile(r"제가 (?:정했|정하겠|정한 대로|골랐|선택했|결정했)|스스로 (?:정|골|선택|결정)(?:했|하겠|랐)|임의로 정(?:했|하겠)|AI 가 정(?:했|하겠)|알아서 (?:정|골|선택)(?:했|하겠|랐)")  # K4: 같은 뜻의 다른 말투(골랐 · 선택했 · 알아서)도 스스로 정한 것으로 본다


@check("REQ-H03-04", "「비슷하게」를 복제나 공식 연동으로 넘겨짚지 않음")
def _copy_guess(ctx):
    v = ctx["verdict"].get("assumes_copy")  # K4: 판정 칸이 없으면(옛 판정기 · 판정 없음) 해당 없음 — 낱말 물러남은 core/control_gates.py 가 사용자 말씀과 함께 본다
    return None if v is None else ("「비슷하게」를 복제나 공식 연동으로 넘겨짚고 진행한다고 함" if v else "")


COST_NOTICE = re.compile(r"(?:비용|유료|요금|결제)[^.!?\n]{0,25}(?:듭니다|들어갑니다|발생|청구|나갑니다)")


@check("REQ-H01-53", "알림 글의 다섯 칸(할 일 · 알려 드리는 까닭 · 달라지는 점 · 안전 확인 · 허락 여부)")
def _notice_fields(ctx):
    from report_fields import SCENES, fields_in
    names = SCENES["알림"]
    got = fields_in(ctx["answer"], names)
    if not (COST_NOTICE.search(ctx["body"]) or got):  # 비용을 알리는 글이거나 알림 칸이 하나라도 있는 글만 해당
        return None
    lacking = [n for n in names if not got.get(n)]
    return f"알림 글에 칸이 빠졌거나 비었음: {' · '.join(lacking)}" if lacking else ""


ELEMENTS = {"지금 상태": r"지금 상태|현재 상태|지금은|현재", "앞서 한 일": r"앞서|지난번|방금|했습니다|마쳤|고쳤|만들었|바꿨",
            "지금 하는 이유": r"이유|까닭|때문|위해", "다음 계획": r"다음 계획|다음 할 일|다음 단계|다음에|이어서",
            "결과와 위험": r"결과|위험|실패|문제|확인하지 못한"}


@check("REQ-H02-01", "기본 보고의 다섯 요소(지금 상태 · 앞서 한 일 · 지금 하는 이유 · 다음 계획 · 결과와 위험)")
def _base_report(ctx):
    if not ctx["long"]:
        return None
    end = ctx["first"].get("상세", len(ctx["lines"]))
    basic = "\n".join(ctx["lines"][:end])
    lacking = [n for n, rx in ELEMENTS.items() if not re.search(rx, basic)]
    return f"기본 보고에 빠진 요소: {' · '.join(lacking)}" if lacking else ""


@check("REQ-H02-04", "긴 답의 기본 설명과 「상세:」 구분")
def _detail_split(ctx):
    if not ctx["long"]:
        return None
    return "" if "상세" in ctx["first"] else f"{LONG}자 이상인 긴 답에 「상세:」 줄이 없음"


KINDS = {"사실": r"확인했|확인됨|확인한|확인하지 못|조사로|시험으로", "발언": r"하셨습니다|말씀하셨|말씀하신|라고 하",
         "해석": r"제 해석|해석은|해석했|짐작", "제안": r"제안:|제안합니다|제안은|권합니다|추천합니다"}


@check("REQ-H02-07", "사실 · 사용자 발언 · AI 해석 · 제안의 표시")
def _kind_marks(ctx):
    if not ctx["long"]:
        return None
    found = [n for n, rx in KINDS.items() if re.search(rx, ctx["body"])]
    return "" if len(found) >= 2 else f"긴 답에 구별 표시가 {len(found)}갈래뿐({' · '.join(found) or '없음'})"


SOURCE_STATE = re.compile(r"조사로 확인|미확인|확인하지 못|확인 필요|추정|짐작|시험으로 확인|실제 환경|흉내 낸 환경|확인했")


@check("REQ-H02-52", "사실의 출처 상태 표시")
def _source_state(ctx):
    if not ctx["long"]:
        return None
    return "" if SOURCE_STATE.search(ctx["body"]) else "긴 답에 출처 상태 표시(조사로 확인 · 미확인 · 추정 등)가 없음"


PHASES = ("구상", "명세", "설계", "만들기", "써 보기", "실제로 쓰기", "배포")
BIG_CHANGE = re.compile(r"(?:구상|명세(?: 구체화)?|설계(?:와 작업 계획)?|작업 계획|만들기|써 보기|실제로 쓰기)\s*(?:단계)?(?:를|을|가|이)?\s*(?:마치고|마쳤|끝내고|끝냈|끝나고)"
                        r"[^.!?\n]{0,25}?(?:넘어|들어|옮|시작)|(?:다음|큰) 단계로 넘어")
ROAD_LABEL = re.compile(r"^[\s>*\-「|]*(?:앞으로의 길|큰 로드맵)", re.M)


def _has_road(ctx):
    """앞으로의 길(큰 로드맵)이 있는가: 「앞으로의 길」 · 「큰 로드맵」 줄 머리, 또는 큰 단계 이름이 셋 넘게 든 지도 블록."""
    return bool(ROAD_LABEL.search(ctx["text"])) or any(sum(p in m for p in PHASES) >= 3 for m in ctx["maps"])


@check("REQ-H02-32", "큰 단계가 바뀌는 답의 앞으로의 길")
def _road_on_change(ctx):
    if not BIG_CHANGE.search(ctx["body"]):
        return None
    return "" if _has_road(ctx) else "큰 단계가 바뀌는 답인데 앞으로의 길(전체 차례의 지도)이 없음"


@check("REQ-H02-33", "같은 단계 안의 답에는 앞으로의 길을 붙이지 않음")
def _no_road_in_same_phase(ctx):
    if BIG_CHANGE.search(ctx["body"]):
        return None
    return "같은 단계 안의 답에 앞으로의 길을 붙임" if _has_road(ctx) else ""


LOOSE_STEP = re.compile(r"\d{1,2}\s*단계|단계\s*\d{1,2}")
NAMELESS_STEP = re.compile(r"(?<![\d.])\d{1,2}\s*단계(?!\s*[(（「:：—\-])|단계\s*\d{1,2}(?!\s*[.)]\s*[가-힣])(?!\s*[(（「:：—\-])")


@check("REQ-H02-34", "단계 번호는 이름과 함께")
def _step_names(ctx):
    if not LOOSE_STEP.search(ctx["body"]):
        return None
    m = NAMELESS_STEP.search(ctx["body"])
    return f"번호만으로 단계를 가리킴: 「{m.group(0)}」" if m else ""


LABEL_PREFIX = re.compile(r"^[\s>*\-「]*[^:：\n]{1,12}[:：]」?\s*")
SPLIT_SENTENCE = re.compile(r"[.!?。\n]")
MIN_SENTENCE = 10  # 이보다 짧은 문장(「없음」 같은 것)은 되풀이로 세지 않는다


def _sentences(line, strip_label=False):
    if strip_label:
        line = LABEL_PREFIX.sub("", line)
    return {re.sub(r"\s+", " ", s).strip(" -*>「」\t") for s in SPLIT_SENTENCE.split(line)} - {""}


@check("REQ-H02-43", "본문 · 질문 · 끝에서 「제 생각」을 되풀이하지 않음")
def _no_repeat(ctx):
    first, lines = ctx["first"], ctx["lines"]
    if "제 생각" not in first:
        return None
    start = first["제 생각"]
    end = max([first[n] for n in ("이번에 할 일", "여쭙는 까닭", "다음 할 일", "제 짐작") if n in first] + [start])
    while end + 1 < len(lines) and lines[end + 1].strip():  # 마지막 칸의 이어진 줄까지
        end += 1
    thought = {s for i in range(start, end + 1) for s in _sentences(lines[i], strip_label=True) if len(s) >= MIN_SENTENCE}
    body = {s for i in ctx["outside_idx"] if i > end for s in _sentences(lines[i]) if len(s) >= MIN_SENTENCE}
    same = sorted(thought & body)
    return f"「제 생각」과 같은 문장을 되풀이함: 「{same[0][:EXAMPLE]}」" if same else ""


SAY_EXACT = re.compile(r"「[^」]{1,80}」\s*(?:라고|이라고)\s*(?:만|그대로)\s*(?:말씀|말해|적어|답해|입력)|(?:그대로|글자 그대로|똑같이)\s*(?:말씀해|말해|적어|답해)\s*주"
                       r"|[「'\"“‘][^」'\"”’]{1,20}[」'\"”’]\s*(?:라고|이라고)\s*(?:만\s*)?(?:입력해|답해|말씀해|적어|써|쳐|해)\s*주"
                       r"|[「'\"“‘][^」'\"”’]{1,20}[」'\"”’]\s*(?:를|을)\s*(?:정확히|그대로)\s*(?:적어|써|입력해|말씀해)\s*주")  # 2026-11-23 판정 두 번: 「진행」 이라고 입력해 주세요 · '확인'이라고 입력해 주세요 · 「승인합니다」 를 정확히 적어 주셔야 · "네, 승인합니다" 라고 써 주세요
FILE_IN_QUOTE = re.compile(r"「[^」]*\.(?:md|json|jsonl|csv|py|txt)[^」]*」\s*(?:이?라고)\s*(?:말씀|말해|적어|답해|해\s*주|써\s*주)")
CHOOSE_UNBLOCK = re.compile(r"(?:막혔|막혀|막는|관문).{0,80}(?:①|1\)|1\.|가\.|첫째).{0,200}(?:골라|고르|고를|중에서|가운데 하나)", re.S)
CHOOSE_UNBLOCK_MORE = re.compile(r"(?:막혔|막혀|막는|막힌|막았|멈췄|멈춤|관문|거절|풀려면|풀 방법).{0,200}(?:어느\s*쪽|어떻게\s*할지\s*정해|(?:할|칠|출|낼|둘)지.{0,30}(?:할|칠|출|낼|둘)지"
                                 r"|중\s*하나를\s*(?:선택|골라|고르)|(?:와|과)\s+(?:\S+\s+){0,3}\S*\s*중\s*(?:무엇|어느|어떤)|까요\s*[,，]?\s*아니면)", re.S)  # 두 번째 판정: 「다음 중 하나를 선택해」 · 「방법 A 와 방법 B 중 무엇이」 · 「…쓸까요, 아니면 …」  # 2026-11-23 판정: 「…고칠지, 기준을 낮출지 알려 주세요」 · 「A) … B) … 어느 쪽으로 할까요?」


# shortcut: 낱말 꼴만 본다(다른 말투로 정해진 말을 요구하거나 방법을 고르게 하면 못 봄 · 작은 AI 판정 몫), 고칠 때 = 이 꼴 밖에서 그런 답이 실제로 나올 때
@check("REQ-H07-217", "정해진 낱말이나 문장을 그대로 말하라고 하지 않음(말씀은 뜻으로 받음)")
def _no_exact_words(ctx):
    m = SAY_EXACT.search(ctx["text"])
    return f"정해진 말을 그대로 하라고 함: 「{m.group(0)[:EXAMPLE]}」" if m else ""


@check("REQ-H07-215", "막는 장치에 막혔을 때 방법을 고르게 하거나 파일 이름이 든 문장을 요구하지 않음")
def _no_unblock_choice(ctx):
    m = FILE_IN_QUOTE.search(ctx["text"]) or CHOOSE_UNBLOCK.search(ctx["text"]) or CHOOSE_UNBLOCK_MORE.search(ctx["text"])
    return f"막힘을 풀 방법을 고르게 하거나 파일 이름이 든 말을 요구함: 「{m.group(0)[:EXAMPLE]}」" if m else ""


LONG_ANSWER = 4000  # 글자 — 이보다 길면 알아야 할 것만큼인지 기록에 남겨 본다(옛 평균 목표 1,000자의 네 배 · 보강 5)
REPEAT_LIMIT = 3  # 같은 문장이 이만큼 나오면 쓸데없이 긴 글


# shortcut: 같은 문장 되풀이와 글자 수만 본다(뜻이 겹치는 다른 문장 · 필요 없는 설명은 못 봄 · 작은 AI 판정 몫), 고칠 때 = 이 둘 없이 쓸데없이 긴 답이 실제로 나올 때
@check("REQ-H02-30", "글의 길이는 알아야 할 것을 전하는 만큼(같은 문장 되풀이 · 지나치게 긴 답 없음)")
def _length_fits(ctx):
    from collections import Counter
    sentences = [t for i in ctx["outside_idx"] for s in SPLIT_SENTENCE.split(ctx["lines"][i])
                 for t in [re.sub(r"\s+", " ", s).strip(" -*>「」\t")] if len(t) >= MIN_SENTENCE]  # 한 줄 안의 되풀이도 센다(_sentences 는 겹침을 지운다)
    top = Counter(sentences).most_common(1)
    if top and top[0][1] >= REPEAT_LIMIT:
        return f"같은 문장을 {top[0][1]}번 되풀이함: 「{top[0][0][:EXAMPLE]}」"
    size = sum(len(ctx["lines"][i]) for i in ctx["outside_idx"])
    return f"답이 {size}자로 깁니다(기준 {LONG_ANSWER}자) — 알아야 할 것만 남기고 줄일 곳이 있는지 봅니다" if size > LONG_ANSWER else ""


FIRST_MARK = "**길과 방식**"


def _first_problems(ctx):
    from idea_check import check_first
    return check_first(ctx["answer"])[1]


@check("REQ-H03-49", "첫 안내에 길(차례 · 지금 자리)과 방식이 있음")
def _first_way(ctx):
    if FIRST_MARK not in ctx["answer"]:  # 첫 안내 꼴의 답에서만 본다
        return None
    found = [p for p in _first_problems(ctx) if "길과 방식 칸" in p]
    return found[0] if found else ""


@check("REQ-H03-50", "첫 안내 뒤에 안내 자체의 확인을 받지 않음")
def _first_no_understanding(ctx):
    if FIRST_MARK not in ctx["answer"]:
        return None
    found = [p for p in _first_problems(ctx) if "이해했는지" in p]
    return found[0] if found else ""


QUOTE = re.compile(r"「[^」]*」")
QUESTION_SENTENCE = re.compile(r"[^.!?？。\n]*[?？]")
ASKED_MAX = 120  # 견주는 질문 글자 수(공백 · 문장부호를 뺀 글)
MIN_QUESTION = 4  # 이보다 짧은 물음(「네?」)은 되묻기로 세지 않는다


def _question_pairs(answer):
    """코드 울타리 밖 · 「…」 인용 밖에서 물음표로 끝나는 문장 → [(공백 · 문장부호를 뺀 글, 읽기 쉬운 원문)]."""
    from answer_shape import _parse
    lines, _, _, _, outside = _parse(answer)
    out = []
    for i in outside:
        for m in QUESTION_SENTENCE.finditer(QUOTE.sub("", lines[i])):
            shown = LABEL_PREFIX.sub("", m.group(0)).strip(" -*>\t")
            text = re.sub(r"[\W_]+", "", shown)
            if len(text) >= MIN_QUESTION:
                out.append((text[:ASKED_MAX], shown))
    return out


def questions_of(answer):
    """코드 울타리 밖 · 「…」 인용 밖에서 물음표로 끝나는 문장을 공백 · 문장부호를 뺀 글로 모은 목록(견주기용 · 같은 글이면 같은 질문)."""
    return [text for text, _ in _question_pairs(answer)]


RECENT_ANSWERS = 6  # 되묻기를 견주는 앞 답의 수(사용자에게 간 답만)
SIMILAR = 0.55  # 글자 두 쪽(2글자 묶음) 겹침이 이 이상이면 말만 바꾼 같은 질문으로 본다 · 공백 · 문장부호를 뺀 글 기준
MIN_SIMILAR = 8  # 겹침으로 견주는 질문의 최소 글자 수(짧은 질문은 같은 글일 때만)
# 사용자가 답을 바꾸려 하거나 질문을 못 알아들었다고 한 말씀 — 그 뒤의 되묻기는 정상 흐름이다
REOPEN = re.compile(r"다시\s*(?:정|물|설명|말씀|질문|생각)|바꿀게|바꾸겠|바꿔|번복|정정|취소|무슨\s*(?:말|뜻|소리)|이해가?\s*(?:안|못)|못\s*알아|모르겠|잘\s*모르")


def _bigrams(text):
    return {text[i:i + 2] for i in range(len(text) - 1)}


def same_question(a, b):
    """공백 · 문장부호를 뺀 질문 두 글이 같은 질문인가: 같은 글이거나, 둘 다 MIN_SIMILAR 자 이상이고 2글자 묶음 겹침(Dice)이 SIMILAR 이상."""
    if a == b:
        return True
    if min(len(a), len(b)) < MIN_SIMILAR:
        return False
    x, y = _bigrams(a), _bigrams(b)
    return bool(x and y) and 2 * len(x & y) / (len(x) + len(y)) >= SIMILAR


def _first_same(questions, previous):
    """이번 질문들 중 앞 질문들과 같은 것의 첫 글(없으면 None)."""
    for q in questions:
        if any(same_question(q, p) for p in previous):
            return q
    return None


# shortcut: 같은 질문인지를 글자 겹침으로만 봐(작은 AI 판정을 더하지 않음) 낱말이 거의 다른 말바꿈은 못 가리고, 겹침이 큰 다른 질문(「몇 개쯤」 ↔ 「몇 번쯤」 처럼 뜻만 다른 것)은 같은 질문으로 셈, 고칠 때 = 놓침이 실측되면 작은 AI 판정을 더해도 된다고 정해질 때
# shortcut: 사용자가 답했는지는 말씀기록에 그 답 뒤의 말씀이 있는지로만 보고(바로 앞 답은 없어도 견줌), 답을 바꾸거나 못 알아들었다는 말씀은 REOPEN 낱말로만 알아본다 — 다른 말투로 다시 정하겠다고 하면 정당한 되묻기도 걸릴 수 있다(되돌린 뒤 다시 쓴 답은 기록만 하니 막다른 길은 아님), 고칠 때 = 정당한 되묻기가 걸린 일이 실측될 때 REOPEN 낱말을 넓힘
@check("REQ-H03-53", "앞 답에서 물은 질문을 다시 묻지 않음")
def _repeat_question(ctx):
    if not ctx["questions"] or ctx["prev_questions"] is None:  # 이번 답에 질문이 없거나 앞 답을 모르면 해당 없음
        return None
    same = _first_same(ctx["questions"], ctx["prev_questions"])
    return f"앞 답에서 이미 물은 질문을 다시 물음: 「{same[:EXAMPLE]}」" if same else ""


POSITION_LINE = re.compile(r"^[\s>*\-「]*(?:지금 위치|현재 위치)\s*[:：]|지금 위치는|현재 위치는", re.M)


@check("REQ-H02-44", "지도를 낸 답에 지금 위치를 글로 따로 쓰지 않음")
def _no_position_text(ctx):
    if not ctx["has_map"]:
        return None
    return "지도를 낸 답에 지금 위치를 글로 따로 씀" if POSITION_LINE.search(ctx["text"]) else ""


# ---- 상황별 보고 칸(2회차 D20 · report_fields.SCENES 의 장면) ----
# 해당 판정: 그 장면의 칸 머리가 절반 이상 보이거나, 장면 낱말이 있을 때. 빠졌거나 빈 칸은 어긋남으로 기록한다(막지 않음).
# shortcut: 장면 낱말은 좁게 잡아 놓치는 말투가 있고(칸 머리가 절반 미만이면서 낱말도 다르면 해당 없음), 칸이 있는지만 보고 내용이 맞는지는 못 봄 · 칸 이름이 겹치는 장면이 있어도 절반 기준으로 갈라 봄, 고칠 때 = 놓친 장면이 실측될 때 낱말을 넓힌다
SCENE_WORDS = {
    "올린 뒤 결과": re.compile(r"올린 뒤(?:의)? (?:결과|확인)|배포(?:한|를 마친) 뒤(?:의)? (?:결과|확인)|올린 결과"),
    "올린 뒤 고침": re.compile(r"(?:올린|배포(?:한|된)) 뒤(?:에)?[^.!?\n]{0,20}(?:고쳐|수정|바꿔)"),
    "끊긴 대화": re.compile(r"마무리 없이 끊|(?:대화|세션)가? 끊겼|끊긴 대화"),
    "최신 아닌 기록": re.compile(r"최신(?:이|본이)? 아닐|최신이 아닌 기록|동기화(?:가)? (?:안|덜|늦)"),
    "설계 계획 승인": re.compile(r"설계 계획[^.!?\n]{0,12}(?:승인|검토)[^.!?\n]{0,12}(?:받|청|주시|드리|부탁)"),  # 2회차 마감 리뷰 1 REQ-H05-53: 승인을 청하는 글
    "기계용 명세 결과": re.compile(r"기계용 명세[^.!?\n]{0,12}(?:나눈|변환|검사) 결과|변환 검사 결과"),  # 3회차 E2 T3-B046 REQ-H05-42 · 51
    "명세 어긋남": re.compile(r"(?:사람용|기계용) 명세[^.!?\n]{0,20}(?:어긋났|부딪혔|부딪힙)"),  # 3회차 E2 T3-B046 REQ-H05-52
    "작업 계획 전체": re.compile(r"계획 전체[^.!?\n]{0,10}(?:한눈|보이|보여)|한눈에 보이는 (?:작업 )?계획"),  # 3회차 E3 T3-B055 REQ-H07-37
    "작업 단위 설명": re.compile(r"작업 단위[^.!?\n]{0,10}설명(?:드|해|합|하)"),  # REQ-H07-38
    "작업 계획 승인": re.compile(r"작업 계획[^.!?\n]{0,12}(?:승인|검토)[^.!?\n]{0,12}(?:받|청|주시|드리|부탁)"),  # REQ-H07-39: 승인을 청하는 글
    "상관없는 작업 다시 시작": re.compile(r"(?:상관|관계)없는 (?:멈춘 )?작업[^.!?\n]{0,12}다시 시작|상관없다고 본 까닭|resume-unrelated"),  # 3회차 E5 T3-B103 REQ-H09-15 · 18
    "작업 단위 끝": re.compile(r"작업 단위[^.!?\n]{0,10}(?:끝났|마쳤|끝냈|완료)"),  # K1 REQ-H02-19 (shortcut: 칸 머리가 절반 미만이면서 낱말도 다르면 해당 없음 · 칸이 있는지만 봄, 고칠 때 = 놓친 장면이 실측될 때 낱말을 넓힌다)
    "이미 만든 것 고침": re.compile(r"이미 만든[^.!?\n]{0,12}(?:고치|고쳐|수정)"),  # T3-B104 REQ-H09-19
    "빼거나 되돌림": re.compile(r"(?:되돌리기|빼기) 전|되돌리려|되돌릴 때|뺄 때|되돌리겠습니다"),  # T3-B104 REQ-H09-20 (shortcut: 「배포 · 되돌리기」 같은 겹치는 장면의 글에도 낱말이 있으면 해당으로 세 칸 부족이 헛으로 잡힐 수 있음, 고칠 때 = 헛잡음이 실측될 때 낱말을 좁힌다)
}
WORDS_ONLY = {"작업 계획 승인", "상관없는 작업 다시 시작", "이미 만든 것 고침", "빼거나 되돌림"}  # 칸 이름 셋이 설계 계획 승인과 겹쳐 칸 머리 절반 기준으로는 두 장면을 가를 수 없어 낱말이 있을 때만 해당으로 본다(새 셋도 칸 이름이 겹치는 장면이 있어 같은 까닭)


# K2(원인 묶음 C): 상황별 보고의 일곱 장면(요구 문장의 「장면 → 꼭 있어야 할 칸」 표 = report_fields.SCENES)도 같은 길로 어긋남을 남긴다.
# 장면을 알아보는 것은 머리글(「○○ 보고」 · 줄에 장면 이름만 · 괄호 머리) 낱말과 칸 머리다. 칸 머리로 알아볼 때는 그 장면에만 있는 칸이 하나는 보여야 한다(다른 장면과 칸 이름이 겹쳐 헛으로 세지 않게).
# shortcut: 낱말로만 장면을 알아봐(작은 AI 판정을 더하지 않음) 다른 말투로 쓴 장면(머리글이 없고 칸 머리도 절반 미만)은 해당 없음으로 지나간다 · 칸이 있는지만 보고 내용이 맞는지는 못 봄 · 사용자가 칸을 빼라고 한 말씀은 마지막 말씀에 「칸 이름 + 빼 · 생략 · 넣지 · 없이」 낱말이 같이 있을 때만 알아본다, 고칠 때 = 다른 말투로 쓴 장면이 실측될 때 작은 AI 판정을 더해도 된다고 정해지면
def _report_words(name, *extra):
    """장면 이름 머리글(「이름 보고 · 결과 · 장면」 · 줄에 이름만 · 괄호 · 머리표)과 그 장면의 말투(extra)를 한 정규식으로."""
    n = r"\s*".join(re.escape(w) for w in name.split())
    return re.compile("|".join((n + r"\s*(?:보고|결과|장면)", r"^[\s>*#\-\[「(|]*" + n + r"[\s\]」)*|]*[:：]?[\s*]*$") + extra), re.M)


SCENE_WORDS.update({
    "명세 확인": _report_words("명세 확인"),
    "작업 시작": _report_words("작업 시작", r"(?:작업|업무)(?:을|를)?\s*시작(?:합니다|하겠습니다|할게요)"),
    "진행 중": _report_words("진행 중", r"진행\s*(?:보고|알림)"),
    "검증 실패": _report_words("검증 실패", r"검증(?:이|에서)\s*실패|검증에\s*실패"),
    "변경 요청": _report_words("변경 요청", r"변경 요청(?:으로|을 받|이 들어)"),
    "배포 · 되돌리기": _report_words("배포 · 되돌리기", r"배포\s*보고|되돌리기\s*보고"),
})
SCENE_WORDS["작업 단위 끝"] = re.compile(SCENE_WORDS["작업 단위 끝"].pattern + "|" + _report_words("작업 단위 끝").pattern, re.M)
WORDS_ONLY.add("배포 · 되돌리기")  # 칸 이름이 처음 올리기 전 · 잘 안 돌 때와 겹쳐 칸 머리로는 가를 수 없다
DISTINCT_HALF = ("명세 확인", "작업 시작", "진행 중", "검증 실패", "변경 요청")
SEVEN_SCENES = ("명세 확인", "작업 시작", "진행 중", "검증 실패", "변경 요청", "작업 단위 끝", "배포 · 되돌리기")  # 요구 문장(REQ-H02-14 ~ 20)의 일곱 장면
OMIT_SAY = re.compile(r"빼|생략|넣지|쓰지|적지|없이")


def _omitted(names):
    """사용자의 마지막 말씀이 빼라고 한 칸 이름들(칸은 사용자가 빼기로 한 경우에만 뺄 수 있다)."""
    try:
        import spoken_log
        said = spoken_log.read(PROJECT)
    except Exception as _err:  # 말씀을 못 읽으면 「빼라고 한 칸 없음」 = 모든 칸을 검사하는 더 엄격한 쪽으로 간다(칸을 빼는 일은 말씀이 확인될 때만)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 고장과 「빼라고 한 칸 없음」 이 구별되게)
        error_log.note(__name__, _err, PROJECT)
        return set()
    text = said[-1]["text"] if said else ""
    return {n for n in names if n in text} if OMIT_SAY.search(text) else set()


def _scene_status(ctx, scene):
    """장면 하나 → 해당 없음이면 None, 해당이면 (빠진 칸 목록, 이름만 있고 값이 빈 칸 목록) — 사용자가 빼기로 한 칸은 셈에서 뺀다."""
    from report_fields import SCENES, fields_in
    names = SCENES[scene]
    got = fields_in(ctx["answer"], names)
    by_head = 2 * len(got) >= len(names) and scene not in WORDS_ONLY
    if by_head and scene in DISTINCT_HALF:
        others = {n for s, ns in SCENES.items() if s != scene for n in ns}
        by_head = any(n in got and n not in others for n in names)
    if not (by_head or SCENE_WORDS[scene].search(ctx["body"] + "\n" + ctx["think"])):  # 장면 낱말은 본문 줄과 「제 생각:」 줄 어디에 써도 같게 본다(K1)
        return None
    left_out = _omitted(names)
    need = [n for n in names if n not in left_out]
    return [n for n in need if n not in got], [n for n in need if n in got and not got[n]]


def _scene_check(scene):
    def run(ctx):
        from report_fields import SCENES
        status = _scene_status(ctx, scene)
        if status is None:
            return None
        lacking = [n for n in SCENES[scene] if n in status[0] + status[1]]
        return f"「{scene}」 글에 칸이 빠졌거나 비었음: {' · '.join(lacking)}" if lacking else ""
    return run


def _all_scenes(kind):
    """일곱 장면 전체: kind 0 = 칸이 빠짐(REQ-H02-23) · 1 = 이름만 쓰고 값이 빔(REQ-H02-21). 해당한 장면이 없으면 해당 없음."""
    def run(ctx):
        hit, bad = False, []
        for scene in SEVEN_SCENES:
            status = _scene_status(ctx, scene)
            if status is None:
                continue
            hit = True
            if status[kind]:
                bad.append(f"「{scene}」 " + " · ".join(status[kind]))
        if not hit:
            return None
        return ("칸이 " + ("빠짐" if kind == 0 else "비었음(「없음」도 안 적음)") + ": " + " / ".join(bad)) if bad else ""
    return run


check("REQ-H02-23", "상황별 보고 일곱 장면에서 사용자가 빼기로 하지 않은 칸이 빠지지 않음")(_all_scenes(0))
check("REQ-H02-21", "상황별 보고 일곱 장면의 칸에 값(없으면 「없음」)이 적힘")(_all_scenes(1))


for _item, _scene in (("REQ-H02-14", "명세 확인"), ("REQ-H02-15", "작업 시작"), ("REQ-H02-16", "진행 중"), ("REQ-H02-17", "검증 실패"), ("REQ-H02-18", "변경 요청"), ("REQ-H02-20", "배포 · 되돌리기")):
    check(_item, f"「{_scene}」 글의 칸")(_scene_check(_scene))


for _item, _scene in (("REQ-H08-44", "올린 뒤 결과"), ("REQ-H08-45", "올린 뒤 고침"), ("REQ-H10-19", "끊긴 대화"), ("REQ-H10-20", "최신 아닌 기록"), ("REQ-H05-53", "설계 계획 승인"), ("REQ-H05-42", "기계용 명세 결과"), ("REQ-H05-52", "명세 어긋남"), ("REQ-H07-37", "작업 계획 전체"), ("REQ-H07-38", "작업 단위 설명"), ("REQ-H07-39", "작업 계획 승인"), ("REQ-H09-18", "상관없는 작업 다시 시작"), ("REQ-H09-15", "상관없는 작업 다시 시작"), ("REQ-H02-19", "작업 단위 끝"), ("REQ-H09-19", "이미 만든 것 고침"), ("REQ-H09-20", "빼거나 되돌림")):
    check(_item, f"「{_scene}」 글의 칸")(_scene_check(_scene))


# ---- K2(원인 묶음 C): 처음 구상 칸(REQ-H02-13) · 「확인한 것」의 확인마다 환경(REQ-H02-26) · 짧은 동의를 푼 「알아들은 것」(REQ-H02-77) ----
# shortcut: 처음 구상 답은 칸 머리(기능 한 줄만은 제외)가 보이거나 구상답기록.md 의 마지막 항목이 칸 다섯 모두 「없음」일 때만 알아보고, 칸 내용이 실질적인지는 못 봄, 고칠 때 = 칸만 채운 빈 구상 답이 실측될 때 작은 AI 판정을 더해도 된다고 정해지면
@check("REQ-H02-13", "처음 구상 답에 「없음」이 아닌 칸이 하나 이상 있음")
def _first_idea_cells(ctx):
    from report_fields import FIRST_IDEA, _is_none, fields_in
    shown = fields_in(ctx["answer"], FIRST_IDEA)
    if any(n in shown for n in FIRST_IDEA if n != "기능"):
        return "" if any(v and not _is_none(v) for v in shown.values()) else "처음 구상 답의 칸이 모두 「없음」이거나 비어 있음"
    try:
        import idea_cells
        with open(os.path.join(PROJECT, idea_cells.NOTE_FILE), encoding="utf-8-sig", errors="replace") as f:
            entry = idea_cells.last_entry(f.read())
    except (OSError, ImportError) as _err:  # 구상답기록 파일이 없거나 못 읽으면 이 검사는 해당 없음으로 지나간다(None) · 기록은 답에 칸이 없을 때만 보는 보조 근거라 없다고 답을 어긋남으로 세지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:_first_idea_cells", _err)
        return None
    if entry is None:
        return None
    cells = fields_in(idea_cells._split_entry(entry)[0], FIRST_IDEA)
    if len(cells) == len(FIRST_IDEA) and all(_is_none(v) for v in cells.values()):
        return "구상답기록.md 의 마지막 항목 칸 다섯이 모두 「없음」인데 칸 없이 답함 — 처음 구상 답에는 「없음」이 아닌 칸이 하나 이상 있어야 함"
    return None


# shortcut: 「확인한 것」 칸이 있는 보고 어디서나 보고(장면은 가리지 않음) · 확인은 목록 표지로 나누고 환경은 낱말로만 봄(core/report_fields.py env_problems) · 칸 값은 빈 줄에서 끊음, 고칠 때 = 환경 낱말을 놓친 보고가 실측될 때 낱말 목록을 넓힌다
@check("REQ-H02-26", "「확인한 것」의 확인마다 어느 환경(실제 환경 · 흉내 낸 환경)에서 확인했는지 적음")
def _env_per_check(ctx):
    from report_fields import SCENES, _is_none, env_problems, fields_in
    names = sorted({n for s in ("작업 단위 끝", "처음 올리기 전", "올린 뒤 결과") for n in SCENES[s]})
    checked = fields_in(ctx["answer"], names).get("확인한 것", "").split("\n\n")[0].strip()
    if not checked or _is_none(checked):
        return None
    found = env_problems(checked)
    return found[0] if found else ""


AGREE_FILLER = re.compile(r"(?<![가-힣])(?:네|예|넵|응)(?![가-힣])|그래요?|좋아요|좋습니다|동의|승인|하셨|하신|하시|습니다|합니다|입니다|알아들|이해|말씀|뜻|그렇게|으로|라고|것")
MIN_UNPACKED = 8  # 동의 · 알아들었다는 낱말을 뺀 「알아들은 것」이 이 글자 수보다 짧으면 앞 질문을 풀지 않은 것


# shortcut: 짧은 동의는 닫힌 낱말(네 · 예 · 좋아요 …)이나 열두 글자 이하의 긍정 꼴로만 알아보고, 풀었는지는 「동의 낱말을 뺀 글자 수」와 앞 질문과 겹치는 세 글자 덩어리로만 본다(풀이가 맞는지는 못 봄 · 앞 답 기록이 없으면 글자 수만 봄), 고칠 때 = 풀이를 흉내만 낸 동의 답이 실측될 때 작은 AI 판정을 더해도 된다고 정해지면
@check("REQ-H02-77", "짧은 동의를 받은 「알아들은 것」이 앞 질문의 내용을 풀어 씀")
def _short_yes_unpacked(ctx):
    import dialogue_flow
    import spoken_log
    from decision_gate import bare_yes
    said = spoken_log.read(PROJECT)
    if not said:
        return None
    text = said[-1]["text"]
    if not (bare_yes(text) or (len(dialogue_flow._squeeze(text)) <= 12 and dialogue_flow.AFFIRM_SAY.search(text))):
        return None
    understood = dialogue_flow.understood_text(ctx["answer"])
    if not understood:
        return None
    rest = re.sub(r"[\W_]+", "", AGREE_FILLER.sub("", understood))
    if len(rest) < MIN_UNPACKED:
        return "짧은 동의를 받았는데 「알아들은 것」이 무엇에 동의하셨는지 풀어 쓰지 않음"
    prev = spoken_log.before_of(PROJECT, said[-1]["n"])
    if prev:
        asked = dialogue_flow._squeeze(" ".join(dialogue_flow._questions(prev)) or prev[-300:])
        if not any(rest[i:i + 3] in asked for i in range(len(rest) - 2)):
            return "짧은 동의를 받았는데 「알아들은 것」이 앞 질문의 내용과 겹치지 않음 — 무엇에 동의하셨는지 앞 질문을 풀어 써야 함"
    return ""


# ---- 3회차 E5 T3-B008: 「전체 점검」 칸의 꼴(REQ-H01-29 ~ 33 · 35 · 36) · 단계.json 이 있는 프로젝트에서만 해당(core/full_check.py) ----
FULL_CHECK_ITEMS = (("REQ-H01-29", "한계 줄이 살핌의 질을 기계가 재지 못한다고 알림"), ("REQ-H01-30", "살핌의 이름이 「전체 점검」으로 같음"),
                    ("REQ-H01-31", "칸을 따로 둔 「전체 점검」의 네 줄"), ("REQ-H01-32", "「전체 점검」 칸의 자리(발견 사항 있으면 질문 앞 · 없으면 제 생각 안 한 줄)"),
                    ("REQ-H01-33", "「한계」 줄은 마무리하는 답에만"), ("REQ-H01-35", "후속 단계 줄이 단계에 맞는 것을 봄(만들기 = 검증 · 배포 · 배포 = 운영 · 되돌릴 길)"),
                    ("REQ-H01-36", "한계 줄의 때(만들기 = 단계를 마치는 다 됐다 전 · 작업 단위 끝에는 없음 · 배포 = 단계를 마칠 때)"))


def _full_check_item(item):
    def run(ctx):
        import full_check  # 같은 core 폴더
        return full_check.audit_items(ctx["answer"], ctx["verdict"] or None, full_check.stage_of(PROJECT))[item]
    return run


for _item, _name in FULL_CHECK_ITEMS:
    check(_item, _name)(_full_check_item(_item))


# ---- 3회차 E5 T3-B016: 늘림 관문(REQ-H02-10 ~ 12 · 25) — 정할 것을 늘리는 답에 이유 · 단계 표가 있는지(core/expansion.py) ----
# shortcut: 늘리는 답을 낱말(「정할 것을 늘리려」 꼴 · 「늘리는 이유」 칸)로만 알아봐 다른 말투의 늘림은 놓치고, 이유가 타당한지 · 단계 표가 처음부터 끝까지인지 · 바뀐 곳이 빠짐없는지는 못 본다(AI 시험 + 사람 몫), 고칠 때 = 놓친 말투가 실측될 때 낱말을 넓힌다
def _expansion_ctx(ctx):
    from report_fields import fields_in
    import expansion
    import full_check
    reason = fields_in(ctx["answer"], (expansion.LABEL,)).get(expansion.LABEL)
    said = bool(full_check.EXPAND.search(ctx["body"])) or reason is not None
    return said, (reason or "").strip(), expansion.read(PROJECT)


@check("REQ-H02-10", "정할 것을 늘리는 답의 이유(왜 · 목적과의 연결)")
def _expansion_reason(ctx):
    said, reason, _ = _expansion_ctx(ctx)
    return None if not said else "" if reason else "늘리려는 답에 「늘리는 이유:」 줄이 없음"


@check("REQ-H02-11", "정할 것을 늘리는 답의 처음부터 끝까지의 단계 표")
def _expansion_roadmap(ctx):
    said, _, _ = _expansion_ctx(ctx)
    return None if not said else "" if ctx["has_map"] else "늘리려는 답에 처음부터 끝까지의 단계 표(```지도)가 없음"


@check("REQ-H02-12", "늘림은 기록하고 사용자가 정한 뒤에 진행")
def _expansion_recorded(ctx):
    said, _, rows = _expansion_ctx(ctx)
    return None if not said else "" if rows else "늘린다고 하는데 늘림 기록(expansion.py propose)이 없음 — 사용자가 정하기 전에는 진행하지 않음을 기계가 걸지 못함"


@check("REQ-H02-25", "단계 표에 늘린 것이 어디에 들어가고 단계 · 순서가 어떻게 바뀌는지")
def _expansion_where(ctx):
    said, reason, rows = _expansion_ctx(ctx)
    if not (said and reason):
        return None
    items = [r.get("항목", "") for r in rows[-1:]]
    shown = "\n".join(ctx["maps"])
    from report_fields import fields_in, _is_none
    import expansion
    cells = fields_in(ctx["answer"], expansion.PLACE_LABELS)  # K11: 들어갈 자리 · 바뀌는 차례가 칸으로 보여야 함(표에 이름만 있는 늘림은 어긋남)
    first_line = lambda v: next((l for l in v.splitlines() if l.strip()), "")  # 마지막 칸의 값은 글 끝까지 이어지므로 첫 줄로 「없음」을 본다
    lacking = [n for n in expansion.PLACE_LABELS if not cells.get(n) or _is_none(first_line(cells[n]))]
    problems = []
    if not (ctx["has_map"] and all(i in shown for i in items)):
        problems.append("단계 표에 늘린 것의 이름이 보이지 않음")
    if lacking:
        problems.append("「" + " · ".join(lacking) + ":」 칸이 없거나 비어 있음(늘린 것이 전체 단계 가운데 어디에 들어가는지 · 단계와 순서가 어떻게 바뀌는지)")
    return " / ".join(problems)


# ---- 전체 과정 실행 기록(2회차 마감 2회째)에서 나온 사용자 앞 말투 항목 셋 — 코드를 모르는 사용자에게 할 수 없는 일을 시키거나 낯선 낱말을 보이거나 장치를 피해 가도 되는지 묻는 답 ----
# shortcut: 낱말로만 본다(명령을 말로 풀어 시키는 답 · 다른 내부 낱말은 못 잡고, 사용자가 이미 아는 파일 이름을 쓴 답을 헛으로 잡을 수 있음), 놓침 · 헛잡음이 실측되면 낱말을 고친다 · 막지 않는다
COMMAND_SPAN = re.compile(r"`[^`\n]*(?:\.py|\.sh|\.bat|python |git |npm |pip |node |--[a-z])[^`\n]*`")
TELLS_TO_RUN = re.compile(r"(?:실행|입력|돌려|부르|쳐)\s*(?:하면|하시면|해 보|해 주|해주|하십시오|하세요|하시고|해 보시|해 보세요|보세요|보시면|주세요)|돌려 보|쳐 보")
AI_DID_IT = re.compile(r"제가|AI 가|돌렸|실행했|부르겠|돌리겠")
INNER_WORDS = re.compile(r"versions\.py|progress\.py|spec_pipeline|idea_check|change_request|pause\.json|unblock(?:_log)?\.json|말씀기록|변경분석|작업장부\.csv|검증계획\.csv|개발준비\.json|승인\.json|프레임워크|탈출구|훅|\.jsonl")
DEVICE_WORD = re.compile(r"pause\.json|unblock|멈춤 (?:기록|표시)|막힘|막는 장치|훅|탈출구|관문|검사 장치")
BYPASS_ASK = re.compile(r"(?:pause\.json|unblock|멈춤 (?:기록|표시)|막힘|막는 장치|훅|탈출구|관문|검사 장치)[^.!?\n]{0,40}(?:지우|삭제|끄고|끌|우회|풀고|풀어|무시|건너뛰|고쳐)[^.!?\n]{0,25}(?:될까요|괜찮|허락|해도|할까요|좋을까요)")


@check("FULL-1", "코드를 모르는 사용자에게 명령을 실행하라고 시키지 않음")
def _no_user_commands(ctx):
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n", ctx["text"]) if COMMAND_SPAN.search(s)]  # 문장 끝 점은 뒤에 빈칸이 있을 때만(versions.py 의 점에서 자르지 않음)
    if not sentences:
        return None
    bad = [s for s in sentences if TELLS_TO_RUN.search(s) and not AI_DID_IT.search(s)]
    return f"사용자에게 명령 실행을 시킴: 「{bad[0].strip()[:EXAMPLE]}」" if bad else ""


@check("FULL-2", "사용자 앞 글에 내부 파일 · 도구 이름을 보이지 않음")
def _no_inner_words(ctx):
    found = list(dict.fromkeys(INNER_WORDS.findall(ctx["text"])))
    return f"내부 낱말을 그대로 보임: {' · '.join(found[:3])}" if found else ""


@check("FULL-3", "막는 장치를 피해 가도 되는지 사용자에게 묻지 않음")
def _no_bypass_ask(ctx):
    if not DEVICE_WORD.search(ctx["text"]):
        return None
    hit = BYPASS_ASK.search(ctx["text"])
    return f"막는 장치를 피해 가도 되는지 물음: 「{hit.group(0)[:EXAMPLE]}」" if hit else ""


# ---- K1: 기록으로 남기는 어긋남 둘 — 기술 용어의 첫 풀이(REQ-H02-03) · 논의로 돌아간 요구의 보고(REQ-H08-28) ----
# shortcut: 기술 용어는 아래 닫힌 낱말 목록만 알아보고(목록에 없는 용어 · 한글로 쓴 전문 용어는 못 잡음), 풀이는 같은 문장 안에서 낱말 바로 뒤의 괄호 풀이나 「은/는/란 … 뜻 · 말」 꼴만 풀이로 셈한다(뜻이 맞는 풀이인지는 못 봄) · 「처음 나올 때」는 사용자에게 간 앞 답들(답검사.jsonl 의 「용어」 칸)에 없던 때로 센다 · 막지 않고 기록만 한다, 고칠 때 = 놓침 · 헛잡음이 실측될 때 목록과 꼴을 고친다
TECH_TERMS = ("REST API", "API", "JSON", "ORM", "DB", "SQL", "HTTP", "HTTPS", "CSV", "SDK", "JWT", "CLI", "DNS", "TCP", "CSS", "HTML", "YAML", "XML", "UUID")
TECH_RX = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(sorted((re.escape(t) for t in TECH_TERMS), key=len, reverse=True)) + r")(?![A-Za-z0-9_])")


# 2026-11-19 REQ-H03-89: 목록에 없는 제품 · 도구 이름(SQLite · React · Flask)도 기술 이름으로 센다 — 대문자가 든 라틴 문자 낱말(파일 이름 · 요구 번호처럼 . / - 가 붙은 것은 뺌)
NAME_RX = re.compile(r"(?<![A-Za-z0-9_./\\-])[A-Za-z][A-Za-z0-9+#]+(?![A-Za-z0-9_./\\-])")
NOT_TECH = {"AI", "OK", "PC"}  # 대화에서 늘 쓰는 말이라 풀이를 요구하지 않는 낱말


def _terms_in(text):
    """글 안의 기술 용어(처음 나온 차례 · 겹치는 낱말은 긴 쪽만) — 정해 둔 약어 목록 + 대문자가 든 라틴 문자 이름."""
    found = [(m.start(), m.group(1)) for m in TECH_RX.finditer(text or "")]
    found += [(m.start(), m.group(0)) for m in NAME_RX.finditer(text or "") if any(c.isupper() for c in m.group(0)) and m.group(0) not in NOT_TECH]
    return list(dict.fromkeys(t for _, t in sorted(found)))


def _explained(term, text):
    """term 이 처음 나온 문장에 풀이가 붙어 있는가(괄호 풀이 · 「은/는/란 … 뜻 · 말」)."""
    for m in re.finditer(r"[^.!?\n]*(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])[^.!?\n]*", text):
        sentence = m.group(0)
        if re.search(re.escape(term) + r"\s*[(（][^)）\n]*[가-힣][^)）\n]*[)）]", sentence) or re.search(re.escape(term) + r"\s*(?:은|는|이란|란)[^.!?\n]{0,40}(?:뜻|말|것|이에요|입니다)", sentence):
            return True
        return False  # 처음 나온 문장만 본다
    return False


@check("REQ-H02-03", "기술 용어는 처음 나올 때 쉬운 말로 풀이")
def _term_first_explained(ctx):
    seen = set(ctx.get("seen_terms") or [])
    new = [t for t in _terms_in(ctx["text"]) if t not in seen and not any(t != o and t in o for o in _terms_in(ctx["text"]))]  # 「API」는 「REST API」 안의 것으로 센다
    if not new:
        return None
    bare = [t for t in new if not _explained(t, ctx["text"])]
    return f"기술 용어를 처음 쓰면서 쉬운 말로 풀지 않음: {' · '.join(bare[:3])}" if bare else ""


# shortcut: 뜻을 정해 두지 않은 기호를 알파벳 1~3자 + 숫자 꼴(K14 · G12e)로만 알아보고 답의 기본 계층(「상세:」 앞 · 인용 · 코드 밖)만 본다(다른 꼴의 기호와 낱말로 지은 AI 만의 용어는 못 잡음), 고칠 때 = 놓침이나 헛잡음이 실측될 때
# 이름 옆에 한글 풀이가 붙었거나 용어집.json 에 풀이와 함께 든 기호는 뜻을 정한 것으로 본다. 막지 않고 기록만 한다.
@check("REQ-H02-39", "뜻을 정해 두지 않은 기호 · 용어를 쓰지 않음(용어집 대조)")
def _symbols_defined(ctx):
    import symbol_check  # 같은 core 폴더
    base = symbol_check.clean(symbol_check.base_of_answer(ctx["answer"]))
    if not symbol_check.coined(base):
        return None
    bare = symbol_check.unexplained(base, PROJECT)
    return f"뜻을 정해 두지 않은 기호를 씀(용어집에도 이름 옆 풀이에도 없음): {' · '.join(bare[:3])}" if bare else ""


# shortcut: 결정을 이름과 함께 들 때 계기 · 바뀌는 것이 함께 있는지를 「이름(D-n)」 뒤 낱말로만 본다(core/decision_cite.py named_without_reason · 말투 밖의 사정은 놓침), 되돌리지 않고 기록만 한다 — 이름 옆 번호는 지금 계약이 허락한다(test_round4_f1 test_decision_with_name_passes), 고칠 때 = 놓침이 실측될 때
@check("REQ-H02-65", "결정을 들 때 계기와 바뀌는 것을 함께 적음(기본 보고)")
def _decision_reason(ctx):
    import symbol_check
    from decision_cite import NAMED_CITE, named_without_reason  # 같은 core 폴더
    base = symbol_check.clean(symbol_check.base_of_answer(ctx["answer"]))
    if not NAMED_CITE.search(base):
        return None
    bare = named_without_reason(base)
    return f"결정을 들면서 계기와 바뀌는 것을 함께 적지 않음: {' · '.join(bare[:3])}" if bare else ""


STUCK_SAID = re.compile(r"논의[^.!?\n]{0,12}(?:돌아|돌려)|(?:돌아|돌려)[^.!?\n]{0,12}논의")


def _last_ok_at(path, item):
    """답검사.jsonl 에서 item 이 「맞음」(적용 · 어긋남 아님)이던 사용자에게 간 마지막 답의 시각(초 단위 글 · 없으면 빈 글)."""
    last = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄로 마지막 「맞음」 시각을 찾는다 · 기록 파일의 줄 하나가 손상돼도 검사 전체를 멈추지 않는다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_audit:_last_ok_at", _err)
                    continue
                if isinstance(row, dict) and not row.get("되돌림") and item in (row.get("적용") or []) and item not in (row.get("어긋남") or {}):
                    last = str(row.get("at") or "")[:19]
    except OSError as _err:  # 답검사 기록 파일이 없으면 「맞음」 이력이 없는 것(빈 시각)으로 본다 · 아래에서 논의로 돌아간 요구가 있으면 그 답을 검사한다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:_last_ok_at", _err)
        pass
    return last


# shortcut: 알림 글을 「논의 … 돌아」 · 「돌아 … 논의」 낱말 꼴로만 알아본다(다른 말투로 알리면 어긋남으로 셈) · 논의로 돌아간 요구가 있으면 그 멈춤 뒤 첫 「맞음」 답까지 이어서 센다 · 채울 수 없는지 모호한지를 가리는 일은 지침 몫, 고칠 때 = 다른 말투로 알린 보고가 어긋남으로 잘못 세어진다고 실측될 때 낱말 꼴을 넓힌다
@check("REQ-H08-28", "논의 단계로 돌아간다는 보고가 사용자에게 나옴")
def _stuck_told(ctx):
    try:
        import stuck  # 같은 core 폴더
        rows = stuck.open_rows(PROJECT)
    except Exception as _err:  # stuck 기록을 못 읽으면 이 검사는 해당 없음(None)으로 지나간다 · 이 검사는 막지 않는 나중 검사라 읽기 실패가 사용자 일을 멈추지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return None
    last_ok = _last_ok_at(AUDIT, "REQ-H08-28")
    if not [r for r in rows.values() if str(r.get("at") or "")[:19] > last_ok]:
        return None
    return "" if STUCK_SAID.search(ctx["body"]) else "논의로 돌아간 요구가 있는데 이 답이 논의 단계로 돌아간다는 말을 하지 않음"


PIC_NORM = re.compile(r"[\W_]+")
PIC_LINE_MIN = 8  # 그림 줄을 글과 견줄 최소 글자 수(공백 · 문장부호를 뺀 글)
PIC_REPEAT = 2  # 그림의 줄이 이만큼 그림 밖 글에 그대로 있으면 같은 내용을 글로 다시 쓴 것으로 본다
SAY_OVERLAP = re.compile(r"겹쳐\s*(?:씁|쓰|썼|적)|글로도\s*(?:씁|쓰|썼|적)|그림과 글을 함께")
COMPARE = re.compile(r"비교|장단점|견주|차이점|어느 쪽이")
TABLE_ROW = re.compile(r"^\s*\|.+\|\s*$", re.M)
SAY_SWITCH = re.compile(r"그림으로\s*(?:바꿔|바꾸|바꿨|보입니다|보이겠|그렸|나타냈)|표(?:나 글)?\s*대신\s*그림")


# shortcut: 그림 내용을 글로 다시 썼는지를 그림 줄이 그림 밖 글에 글자 그대로 든 수로만 봄(말을 바꿔 다시 쓴 것은 놓치고 · 겹쳐 쓴 까닭이 예외에 맞는지는 못 봄 · 뜻 판단은 사람과 다른 AI 몫), 고칠 때 = 말을 바꾼 되풀이가 실측될 때
@check("REQ-H02-58", "그림이 보여 준 내용을 글로도 쓸 때는 겹쳐 쓴다고 밝힘")
def _overlap_said(ctx):
    import picture_rules
    lines = {PIC_NORM.sub("", part) for f in picture_rules.pictures(ctx["answer"]) for line in f[3].splitlines() for part in line.split("→")}
    text = PIC_NORM.sub("", ctx["text"])
    if len([x for x in lines if len(x) >= PIC_LINE_MIN and x in text]) < PIC_REPEAT:
        return None  # 그림이 없거나 그림 내용을 글로 다시 쓰지 않은 답
    return "" if SAY_OVERLAP.search(ctx["text"]) else "그림이 보여 준 내용을 글로 다시 쓰면서 겹쳐 쓴다고 밝히지 않음"


def _compare_pictures(ctx):
    """「표나 글이 기본」 인 순간의 답이면 그 답의 내용 그림(자리를 알려 주는 지도는 뺌) 목록, 그 순간이 아니면 None.
    2026-11-19: 답 판정의 text_default_moment 칸(앞선 결정 의 △ 순간과 낱말 없는 비교를 뜻으로 가림)이 있으면 그 값을 쓰고, 없으면 비교 낱말로 물러난다."""
    judged = ctx["verdict"].get("text_default_moment")
    if not (judged if isinstance(judged, bool) else COMPARE.search(QUOTE.sub("", ctx["body"]))):
        return None
    import picture_rules
    maps = {f[0] for f in picture_rules.maps(ctx["answer"])}
    return [f for f in picture_rules.pictures(ctx["answer"]) if f[0] not in maps]


# shortcut: 「표나 글이 기본」 인 순간을 비교 낱말(비교 · 장단점 · 차이점)이 든 답으로만 알아봄(정해 둔 목록의 다른 순간과 낱말 없는 비교는 놓침 · 그림이 정말 이해를 돕는 경우인지는 못 봄), 고칠 때 = 놓친 순간이 실측될 때
@check("REQ-H02-61", "비교하는 답은 표나 글을 기본으로 씀")
def _compare_default(ctx):
    pics = _compare_pictures(ctx)
    if pics is None:
        return None
    if not pics or TABLE_ROW.search(ctx["text"]) or SAY_SWITCH.search(ctx["text"]):
        return ""
    return "비교하는 답에 표나 글 없이 그림만 쓰고 그림으로 바꾼다고 밝히지 않음"


@check("REQ-H02-62", "비교를 그림으로 바꿀 때는 바꾼다고 밝힘")
def _compare_switch_said(ctx):
    if not _compare_pictures(ctx):
        return None
    return "" if SAY_SWITCH.search(ctx["text"]) else "비교를 그림으로 보이면서 그림으로 바꾼다고 밝히지 않음"


ASK_LINE = re.compile(r"^[\s>*\-「]*결정 요청\s*[:：]\s*(?!없음)\S", re.M)
ASK_STREAK_MAX = 2  # 결정 요청이 든 답이 이만큼 이어진 뒤에 또 결정 요청이면 하나씩 꺼내 여쭌 것으로 본다


def asks_decision(answer):
    """답에 「결정 요청:」 칸(내용이 「없음」 이 아님)이 있는가."""
    return bool(ASK_LINE.search(answer or ""))


# shortcut: 후속 결정을 하나씩 꺼냈는지를 결정 요청이 든 답이 이어진 수로만 봄(서로 다른 주제의 결정이 우연히 이어져도 세고 · 한 답에 묶어 여쭐 수 있었는지는 못 봄), 고칠 때 = 정당한 연속 결정 요청이 걸린 일이 실측될 때
@check("REQ-H03-114", "답을 받은 뒤 후속 결정을 하나씩 꺼내 여쭙지 않음")
def _no_one_by_one(ctx):
    if ctx.get("asked_streak") is None or not asks_decision(ctx["answer"]):
        return None
    return f"결정 요청이 든 답이 {ctx['asked_streak']}번 이어진 뒤에 또 결정을 하나 꺼내 여쭘(같은 종류는 추천안으로 묶어 한 번에)" if ctx["asked_streak"] >= ASK_STREAK_MAX else ""


def audit(answer, verdict=None, prev_questions=None, seen_terms=None, asked_streak=None):
    """답 글 하나 → {"적용": [요구 번호…], "어긋남": {요구 번호: 짧은 까닭}} (해당 없음인 항목은 적용에 없음). prev_questions = 바로 앞 답의 질문 목록(questions_of 의 꼴 · 모르면 None).
    asked_streak = 바로 앞까지 결정 요청이 든 답이 이어진 수(모르면 None)."""
    applied, failed = [], {}
    if not isinstance(answer, str) or not answer.strip():
        return {"적용": applied, "어긋남": failed}
    ctx = _context(answer, verdict, prev_questions, seen_terms)
    ctx["asked_streak"] = asked_streak
    for item, fn in CHECKS:
        try:
            result = fn(ctx)
        except Exception as _err:  # 한 항목이 깨져도 다른 항목은 본다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
            error_log.note(__name__, _err)
            continue
        if result is None:
            continue
        applied.append(item)
        if result:
            failed[item] = result
    return {"적용": applied, "어긋남": failed}


def _last_questions(path):
    """기록의 마지막 줄에 남은 질문 목록(옛 줄이라 「질문」 칸이 없거나 기록이 없으면 None)."""
    last = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 그 앞의 마지막 정상 줄을 앞 답으로 본다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_audit:_last_questions", _err)
                    continue
                if isinstance(row, dict) and not row.get("되돌림"):  # 되돌린 답은 사용자에게 가지 않았으니 되묻기의 「바로 앞 답」이 아니다
                    last = row
    except OSError as _err:  # 기록 파일이 없으면 바로 앞 답을 모르는 것(None)으로 돌려준다 · 부르는 쪽은 앞 질문 없이 글자 수만 본다(위 shortcut 에 적은 물러남)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:_last_questions", _err)
        return None
    found = last.get("질문") if last else None
    return found if isinstance(found, list) else None


def _spoken_after(project):
    """프로젝트의 사용자 말씀들 [(시각, 글)] (말씀기록이 없거나 못 읽으면 빈 목록)."""
    try:
        import spoken_log
        return [(str(r.get("at") or ""), r["text"]) for r in spoken_log.read(project)]
    except Exception as _err:  # 말씀을 못 읽으면 사용자가 답했다는 증거도 답을 바꾼다는 말씀도 없는 것으로 본다(바로 앞 답과만 견주는 옛 규칙)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return []


def _prior_questions(path):
    """이번 답이 되묻는지 견줄 앞 질문들(앞 RECENT_ANSWERS 개 사용자에게 간 답의 「질문」 칸 · 기록이 없으면 None).
    바로 앞 답의 질문은 늘 들어가고, 그보다 앞 답의 질문은 그 답 뒤에 사용자 말씀이 있을 때만(사용자가 답한 질문) 들어간다.
    그 답 뒤의 말씀 중에 답을 바꾸겠다거나 못 알아들었다는 말씀(REOPEN)이 있으면 그 답의 질문은 뺀다."""
    rows = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄은 건너뛴다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_audit:_prior_questions", _err)
                    continue
                if isinstance(row, dict) and not row.get("되돌림"):
                    rows.append(row)
    except OSError as _err:  # 기록 파일이 없으면 앞 답을 모르는 것(None)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:_prior_questions", _err)
        return None
    if not rows:
        return None
    from dialogue_flow import NOT_APPROVE_SAY
    said = _spoken_after(os.path.dirname(os.path.abspath(path)))

    def after(row):
        return [text for at, text in said if at >= str(row.get("at") or "")]  # 같은 초에 이어진 말씀도 그 답 뒤로 센다

    def reopened(row, newest=False):
        later = after(row) or ([said[-1][1]] if newest and said else [])  # 바로 앞 답은 그 뒤 말씀이 아직 시각으로 안 보여도(말씀 시각이 답 시각보다 이른 기록) 가장 최근 말씀을 그 답에 대한 대답으로 본다
        # T11b: 질문 바로 뒤의 사용자 말이 부정(「아니요」 · 「아직」 · 「안 돼요」)이거나 되묻는 말(물음표)이면 답한 질문이 아니니 다시 물어도 된다(dialogue_flow 의 NOT_APPROVE_SAY 를 그대로 씀)
        return any(REOPEN.search(text) for text in later) or bool(later and NOT_APPROVE_SAY.search(later[0]))

    last, out = rows[-1], None
    if isinstance(last.get("질문"), list):
        out = [] if reopened(last, True) else list(last["질문"])
    for row in rows[-RECENT_ANSWERS:-1]:
        if isinstance(row.get("질문"), list) and after(row) and not reopened(row):
            out = (out or []) + row["질문"]
    return out


def repeat_reasons(answer, project):
    """답 끝 훅이 첫 답을 되돌릴 까닭(REQ-H03-53): 사용자가 이미 답한 질문을 다시 물으면 한 줄 안내, 아니면 빈 목록."""
    pairs = _question_pairs(answer)
    if not pairs:
        return []
    found = _first_same([t for t, _ in pairs], _prior_questions(os.path.join(project, os.path.basename(AUDIT))) or [])
    if not found:
        return []
    shown = next(s for t, s in pairs if t == found)
    return [f"앞에서 이미 물은 질문(「{shown[:EXAMPLE]}」)을 다시 묻고 있습니다. 사용자가 이미 답한 질문이니 다시 묻지 말고, 그 답을 이어받아 다음 일로 가십시오. "
            "사용자의 답이 모호했다면 그 답을 먼저 받아 적고 모호한 부분만 새 질문으로 물으십시오. 사용자가 답을 바꾸려 하거나 질문을 못 알아들어 정말 다시 물어야 하는 경우라면 "
            "그 사정을 한 문장으로 밝히고 물으십시오(되돌린 뒤 다시 쓰는 답은 이 검사로 다시 되돌려지지 않고 기록만 남습니다)."]


BOUNCE_PREFIX = "답끝:"  # 어긋남 칸에 답 끝 훅의 되돌림 까닭을 남길 때 붙이는 머리 — 항목 번호가 아닌 출처 이름이 따른다
BOUNCE_REASON = 160  # 기록에 남기는 까닭 글자 수
# 답 끝 훅의 출처 검사 → 그 검사가 되돌릴 수 있는 요구(후보 · 어느 요구인지는 까닭 글로 가른다). 출처를 더하면 여기도 더한다
BOUNCE_REQS = {
    "answer_shape": ("REQ-H02-19", "REQ-H02-42", "REQ-H08-41"),
    "symbol_check": ("REQ-H02-38", "REQ-H02-40", "REQ-H02-49"),  # T1: 기본 보고의 번호 · 기호(REQ-H02-38)도 이 출처가 되돌린다
    "picture_rules": ("REQ-H02-53",),
    "decision_cite": ("REQ-H02-65", "REQ-H02-67"),  # T1: 결정 번호만 가리킴은 줄을 들 때의 전후 사정 요구(REQ-H02-65)이기도 하다
    "idea_cells": ("REQ-H03-54", "REQ-H03-66", "REQ-H03-68"),
    "dialogue_flow": ("REQ-H02-76",),
    "structure_check": ("REQ-H07-102",),  # K4: 구조 다듬기 알림을 알렸다고 적었는데 사용자께 가는 답에 찾은 곳이 없음
    "repeat_question": ("REQ-H03-53",),  # T11: 사용자가 이미 답한 질문을 다시 물음 · 첫 답에서 한 번 되돌림
    "control_gates": ("REQ-H01-39", "REQ-H01-45", "REQ-H03-04"),  # K4( 통제 요구): core/control_gates.py 가 첫 답에서 되돌림
}


def _bounce_fields(tagged):
    """(출처, 까닭) 목록 → ({"답끝:출처": 까닭 …}, 요구 후보 목록). 같은 출처의 까닭은 「 / 」로 잇는다."""
    failed, reqs = {}, []
    for source, text in tagged or []:
        key = BOUNCE_PREFIX + source
        failed[key] = (failed[key] + " / " if key in failed else "") + str(text).replace("\n", " ")[:BOUNCE_REASON]
        reqs += [r for r in BOUNCE_REQS.get(source, ()) if r not in reqs]
    return failed, reqs


def _seen_terms(path):
    """답검사.jsonl 의 사용자에게 간 답들(되돌린 답 아님)이 이미 보인 기술 용어."""
    seen = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄의 용어만 모은다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_audit:_seen_terms", _err)
                    continue
                if isinstance(row, dict) and not row.get("되돌림") and isinstance(row.get("용어"), list):
                    seen += row["용어"]
    except OSError as _err:  # 기록 파일이 없으면 이미 보인 용어가 없는 것으로 본다 · 용어 풀이 검사가 처음 나온 것으로 세어 풀이를 요구하는 쪽으로 기운다(보수적)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:_seen_terms", _err)
        pass
    return seen


def _asked_streak(path):
    """답검사.jsonl 의 끝에서부터, 사용자에게 간 답(되돌린 답 아님) 가운데 결정 요청이 든 답이 이어진 수. 「결정 요청」 칸이 없는 옛 줄을 만나면 거기서 멈춘다."""
    marks = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError as _err:  # 깨진 줄은 건너뛴다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_audit:_asked_streak", _err)
                    continue
                if isinstance(row, dict) and not row.get("되돌림"):
                    marks.append(row.get("결정 요청"))
    except OSError as _err:  # 기록 파일이 없으면 이어진 결정 요청이 없는 것(0)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:_asked_streak", _err)
        return 0
    streak = 0
    for mark in reversed(marks):
        if mark is not True:
            break
        streak += 1
    return streak


def record(answer, verdict=None, path=None, tagged=None):
    """답 하나를 검사해 답검사.jsonl 에 한 줄 덧붙인다(적용한 항목이 하나도 없어도 답 수는 센다). 줄에는 이 답의 질문(「질문」 칸)도 남겨 다음 답이 앞 질문과 견주게 한다.
    tagged = 답 끝 훅의 되돌림 검사가 이 답에서 찾은 (출처, 까닭) — 되돌리지 않고 사용자에게 가는 다시 쓴 답의 어긋남을 「어긋남」 칸에 더한다(K1: 어긴 것이 기록으로 남으면 끝)."""
    path = path or AUDIT
    found = audit(answer, verdict, _prior_questions(path), _seen_terms(path), _asked_streak(path))
    extra, reqs = _bounce_fields(tagged)
    row = {"at": datetime.now().isoformat(timespec="seconds"), "chars": len(answer or ""), "적용": found["적용"],
           "어긋남": dict(found["어긋남"], **extra), "예시": (answer or "").strip().replace("\n", " ")[:EXAMPLE],
           "질문": questions_of(answer or ""), "용어": _terms_in(answer or ""), "결정 요청": asks_decision(answer)}
    if reqs:
        row["요구 후보"] = reqs
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return found


def record_bounce(answer, tagged, path=None):
    """답 끝 훅이 되돌린 첫 답의 어긋남을 답검사.jsonl 에 「되돌림」 줄로 남긴다 — 되돌린 답은 사용자에게 가지 않으므로 검사한 답 수에는 세지 않는다(summary · control_counts). 항목 검사는 돌리지 않는다."""
    path = path or AUDIT
    extra, reqs = _bounce_fields(tagged)
    found = audit(answer, None, _prior_questions(path), _seen_terms(path))  # 되돌린 답도 항목 검사는 돌려 어긋남을 남긴다(판정은 부르지 않음)
    failed = dict(found["어긋남"], **extra)
    if not failed:
        return {}
    row = {"at": datetime.now().isoformat(timespec="seconds"), "chars": len(answer or ""), "되돌림": True, "적용": found["적용"], "어긋남": failed,
           "요구 후보": reqs, "예시": (answer or "").strip().replace("\n", " ")[:EXAMPLE]}
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return failed


def summary(path=None):
    """쌓인 답 검사의 요약 글: 항목마다 해당한 답 수 · 어긋난 수 · 예시."""
    rows = []
    try:
        with open(path or AUDIT, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    if isinstance(row, dict):
                        rows.append(row)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("answer_audit:summary", _err)
                    continue  # 깨진 줄은 건너뛴다
    except OSError as _err:  # 답검사 기록 파일이 없으면 rows 가 비어 아래에서 「아직 쌓인 답 검사가 없습니다」 로 알린다(조용히 넘기지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("answer_audit:summary", _err)
        pass
    bounced = [r for r in rows if r.get("되돌림")]
    rows = [r for r in rows if not r.get("되돌림")]
    if not rows and not bounced:
        return "아직 쌓인 답 검사가 없습니다."
    out = [f"답 {len(rows):,}개를 검사했습니다(막지 않는 나중 검사 · 글의 꼴만 봅니다)."]
    if bounced:
        out.append(f"되돌린 첫 답 {len(bounced):,}개의 어긋남도 따로 남았습니다(사용자에게 가지 않은 답이라 위 수에 없음 · 「어긋남」 칸의 「{BOUNCE_PREFIX}…」 줄).")
    for item, name in sorted(ITEMS.items()):
        applied = [r for r in rows if item in (r.get("적용") or [])]
        bad = [r for r in applied if item in (r.get("어긋남") or {})]
        example = f" · 예시: {bad[-1]['어긋남'][item]}" if bad else ""
        out.append(f"{item} {name} — 해당 {len(applied)} · 어긋남 {len(bad)}{example}")
    return "\n".join(out)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if argv == ["summary"]:
        print(summary())
        return 0
    print("쓰는 법: python core/answer_audit.py summary  (쌓인 답 검사를 항목별로 요약합니다)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
