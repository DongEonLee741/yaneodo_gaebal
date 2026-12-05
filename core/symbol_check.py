"""기호와 용어 검사(4회차 F1 T4-B019): 답과 사용자가 여는 문서의 기본 계층에서 기호 대신 이름을 쓰고, 정한 용어를 지키는지 본다.

REQ-H02-36 ~ 40 · 49. 도구에 묶이지 않는다(파이썬 표준 라이브러리만). 부르는 곳 = adapters/claude-code/answer_hook.py(답을 끝낼 때: 되돌림 · 첫 답만).
- 기본 계층 = 답에서 「상세:」 줄 앞, 문서에서 「상세」 제목 앞. 거슬러 찾기용 기호(REQ-… · T4-B019 · r1 · ⓐ 같은 번호 · 기호)는 상세 계층에만 둔다. 기본 계층에서는 이름 옆에 붙여 쓴다(「이름(기호)」 · 「기호(이름)」).
- 결정 번호(D-n)는 같은 일을 하는 core/decision_cite.py 가 따로 본다(이 파일의 bare_marks 를 부름).
- 대화에서는 기계용 명세의 요구를 「기계용 요구 사항」이라 부르고 처음 나올 때 뜻을 한 번 풀어 말한다(용어소개.json 에 풀어 말한 용어를 남김). 문서 이름 「기계용 요구」는 문서에서 그대로 둔다(문서에 「기계용 요구 사항」이 있으면 바꿔 쓴 것).
- 로드맵의 칸은 「단계」, 한 단계 안의 칸은 「세부 단계」 — 쓰지 않는 말 「걸음」(core/instructions.md 용어 표).
문서는 판(내용 지문)마다 한 번만 되돌린다(기호검사기록.json). 시험 = adapters/claude-code/test_round4_f1.py.
"""
import hashlib
import json
import os
import re

import judge_found_forms
from answer_shape import LABELS, _parse

FRAMEWORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(FRAMEWORK)
INTRO = "용어소개.json"
DOC_LOG = "기호검사기록.json"
USER_DOCS = ("사람용명세.md", "설계계획.md", "구상요약.md", "사용자확인안내.md")  # 사용자가 여는 문서(기계나 AI 혼자 하는 작업물은 기호를 써도 된다)
TERM = "기계용 요구 사항"
DOC_NAME = "기계용 요구"
# 결정이 아닌 번호 · 기호(결정 번호 D-n 은 decision_cite.py)
MARK = re.compile(r"(?<![\w-])(?:REQ-[A-Z0-9]+(?:-[A-Z0-9]+)*|T\d-[A-Z]\d+[a-z]?|T-\d+|TF-[A-Z]\d+|[A-Z]\d{2}-\d{2,}|r\d{1,2}(?!\w)|[ⓐ-ⓩ①-⑳])")
CIRCLED = set("①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳")
KNOWN_VERSIONED = re.compile(r"(?:react|vue|next|nuxt|node|python|angular|svelte|java|php|ruby|go|rust|android|ios|ubuntu|windows|macos|chrome|firefox|django|rails|laravel|spring)\s+$", re.I)  # 알려진 판 이름 옆의 r18
CAPITAL_VERSIONED = re.compile(r"[A-Z][A-Za-z.+-]*\s+$")  # 대문자로 시작하는 이름 + 두 자리 이상 숫자(Foo r18)는 판 번호로 본다(Codex r5 처럼 한 자리는 회차 번호일 수 있어 잡는다)
DECISION = re.compile(r"(?<![\w-])D-\d{1,4}(?!\d)")
NAMED_BEFORE = re.compile(r"[가-힣A-Za-z0-9]\s*[（(]\s*$")
NAMED_AFTER = re.compile(r"\s*[（(][^)）\n]*[가-힣]")
QUOTE = re.compile(r"「[^「」]*」")
INLINE = re.compile(r"`[^`\n]*`")
FENCE = re.compile(r"```.*?```", re.S)
STEP_WORD = re.compile(r"(?:로드맵|지도|세부)[^\n.!?]{0,15}걸음|걸음[^\n.!?]{0,6}(?:단계|칸)|\d\s*번째\s*걸음|\d+\s*걸음\s*(?:→|:|✓|▶|☐)"
                       r"|(?:로드맵|지도)[^\n.!?]{0,15}?(?:첫째|둘째|셋째|넷째|다섯째|여섯째|일곱째|여덟째|아홉째|열째|마지막|\d+\s*번째)\s*칸"  # K6 REQ-H02-49: 로드맵의 칸을 「칸」으로 부른 말투
                       r"|단계[^\n.!?]{0,6}(?:안|속|아래)[^\n.!?]{0,12}(?:작은|하위|서브)\s*단계|(?:첫째|둘째|셋째|넷째|다섯째|\d+\s*번째)\s*(?:작은|하위|서브)\s*단계|소단계|하위단계|서브\s*단계")  # 한 단계 안의 칸을 「작은 단계」 · 「하위 단계」로 부른 말투
BARE_TERM = re.compile(r"기계용\s*요구(?!\s*사항)")
EXPLAINED = re.compile(r"기계용\s*요구\s*사항\s*(?:[（(]([^)）\n]{4,})[)）]|(?:은|는)\s([^.\n]{4,})|(?:이란|란)\s[^.\n]{4,}|[—–]\s*([^—–\n]{2,}))")
DEFINING = re.compile(r"뜻|의미|말합니다|말해요|말한다|말하는|가리키|부르는|이르는|나눈|나눠|쪼갠|쪼개|할 수 있|(?:하는|한|할|위한)\s*(?:요구|항목|조건|것|일)|확인하는|검사하는|확인할|검사할")  # K6 REQ-H02-40: 괄호 · 「은/는」 · 줄표 뒤가 정말 뜻을 푸는 말인지 본다(「다 맞습니다」 · 「서른네 개」는 풀이가 아니다)
# shortcut: 번호 · 기호를 정해 둔 꼴(REQ-… · T4-B019 · r1 · ⓐ · D-n)로만 알아봄(AI 가 새로 지은 다른 꼴의 기호는 못 가리고, 「이름 옆」은 괄호로 붙은 것만 인정), 놓친 꼴이 실측되면 꼴을 더한다 — 뜻이 정해져 있는지(REQ-H02-39)는 core/instructions.md 지침과 사람의 몫이다
# shortcut: 「기계용 요구 사항」의 뜻을 풀어 말했는지를 괄호 · 「은/는 …」 · 줄표 꼴로만 알아봄(다른 풀이 말투는 놓치고 풀이가 맞는 말인지는 못 봄), 고칠 때 = 놓친 말투가 실측될 때 꼴을 넓힌다
# shortcut: 쓰지 않는 말은 「걸음」 · 로드맵의 「n째 칸」 · 「작은 · 하위 · 서브 단계」 꼴만 봄(순서 낱말 없이 쓴 「로드맵의 칸」 · 「스텝」 · 「과정」 · 「페이즈」 같은 다른 이름은 놓침 · 용어 표의 다른 줄은 말투가 너무 다양해 이 검사에 넣지 않음), 실측에서 놓친 말투가 나오면 꼴을 더한다


def clean(text):
    """코드 울타리 · 인라인 코드 · 「…」 인용을 뺀 글(인용 · 규칙 원문 속 기호는 세지 않는다)."""
    t = INLINE.sub("", FENCE.sub("", text or ""))
    prev = None
    while prev != t:
        prev, t = t, QUOTE.sub("", t)
    return t


def base_of_answer(answer):
    """답의 기본 계층(「상세:」 줄 앞)."""
    lines, first, *_ = _parse(answer or "")
    return "\n".join(lines[:first["상세"]]) if "상세" in first else "\n".join(lines)


def base_of_doc(text):
    """문서의 기본 계층(「상세」로 시작하는 제목 줄 앞)."""
    out = []
    for line in (text or "").splitlines():
        if re.match(r"^#+\s*상세", line) or LABELS["상세"].match(line):
            break
        out.append(line)
    return "\n".join(out)


def _in_list(text, m):
    """동그라미 숫자 m 이 목록의 한 항목인가: 같은 단락(빈 줄 사이)에 바로 앞 번호나 바로 뒤 번호가 함께 있다."""
    a = text.rfind("\n\n", 0, m.start())
    b = text.find("\n\n", m.end())
    para = text[a + 2 if a >= 0 else 0: b if b >= 0 else len(text)]
    i = ord(m.group(0))
    return any(chr(i + d) in para for d in (-1, 1) if chr(i + d) in CIRCLED)


def bare_marks(text, pattern=MARK):
    """text(clean 한 글)에서 이름 옆에 붙지 않은 번호 · 기호 목록."""
    out = []
    for m in pattern.finditer(text):
        if NAMED_BEFORE.search(text[:m.start()]) or NAMED_AFTER.match(text[m.end():]):
            continue
        g = m.group(0)
        if g in CIRCLED and _in_list(text, m):  # 회차 끝 리뷰 2 하-1: 같은 단락에 이웃한 번호(앞뒤 하나)가 함께 있어야 목록이다 — 번호 하나만 쓴 ③ · 건너뛴 ⑤ 는 잡는다
            continue
        if re.fullmatch(r"r\d{1,2}", g):
            before = text[:m.start()]
            if KNOWN_VERSIONED.search(before) or (len(g) >= 3 and CAPITAL_VERSIONED.search(before)):  # 「React r18」 처럼 판 이름 옆에 붙은 r18 은 판 번호다
                continue
        out.append(g)
    return list(dict.fromkeys(out))


GLOSSARY = "용어집.json"  # 사람용 명세 승인 때 함께 확정하는 용어 칸(core/spec_confirm.py GLOSSARY 와 같은 이름 · 이 파일은 spec_confirm 을 가져오지 않는다)
COINED = re.compile(r"(?<![\w-])[A-Z]{1,3}\d{1,3}[a-z]?(?![\w-])")  # 묶음 · 항목 이름처럼 AI 가 붙인 짧은 기호 꼴(K14 · G12e · KF2)
COMMON_SYMBOLS = frozenset("A3 A4 A5 B4 B5 B6 MP3 MP4 H2O CO2 HTTP2 HTTP3 H264 H265 UTF8 PS4 PS5 P2P B2B B2C O2O IPV4 IPV6".split())  # 누구나 아는 흔한 꼴
# shortcut: 「뜻을 정해 두지 않은 기호」 를 알파벳 1~3자 + 숫자 꼴(K14 · G12e)로만 알아본다(다른 꼴로 지은 기호 · 낱말로 지은 AI 만의 용어는 못 잡고, 흔한 꼴은 목록 COMMON_SYMBOLS 만 뺀다 · 이름 옆의 괄호 풀이는 한글이 든 괄호만 인정), 놓침 · 헛잡음이 실측되면 꼴과 목록을 고친다 — REQ-H02-39


def glossary_names(project):
    """프로젝트 폴더의 용어집.json 에 든 용어의 정한 이름과 대화용 이름(풀이가 있는 것만 · 없거나 깨졌으면 빈 집합)."""
    try:
        with open(os.path.join(project, GLOSSARY), encoding="utf-8-sig") as f:
            data = json.load(f)
        return {n for t in data.get("용어") or [] if isinstance(t, dict) and t.get("이름") and t.get("풀이") for n in [t["이름"], *(t.get("대화용 이름") or [])] if isinstance(n, str)}
    except (OSError, ValueError, AttributeError) as _err:  # 용어집을 못 읽으면 풀이한 용어가 없는 것으로 보고 더 엄격하게 짚는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("symbol_check:glossary_names", _err, project)
        return set()


def coined(text):
    """clean 한 글 안의 뜻을 정해 두었는지 따져 볼 기호 꼴(흔한 꼴은 뺌 · 처음 나온 차례)."""
    return list(dict.fromkeys(m.group(0) for m in COINED.finditer(text or "") if m.group(0) not in COMMON_SYMBOLS))


def unexplained(text, project):
    """clean 한 글 안에서 이름(뜻) 옆에 붙지 않았고 용어집에도 없는 기호 꼴(REQ-H02-39 · AI 혼자만 아는 기호). 한 곳이라도 이름 옆에 뜻을 붙여 썼으면 뜻을 정한 것으로 본다."""
    known = glossary_names(project)
    named = set()
    for m in COINED.finditer(text or ""):
        if NAMED_BEFORE.search(text[:m.start()]) or NAMED_AFTER.match(text[m.end():]):
            named.add(m.group(0))
    return [t for t in coined(text) if t not in known and t not in named]


def _mark_reason(found, where):
    return (f"{where}에 이름 없이 번호나 기호만 쓴 곳이 있습니다: " + " · ".join(f"「{x}」" for x in found[:5]) +
            ". 사용자는 이런 기호가 무엇을 가리키는지 모릅니다. 기본 보고에서는 이름으로 쓰고 번호는 이름 옆에 붙이십시오"
            "(예: 「결정권 결정(D-93)」). 거슬러 찾기용 기호는 「상세:」 아래에만 둡니다.")


def _intros(project):
    try:
        with open(os.path.join(project, INTRO), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("symbol_check:_intros", _err, project)
        return {}  # 소개 기록을 못 읽으면 빈 기록이다 · 기호를 아직 풀어 말하지 않은 것으로 보아 알림이 다시 나온다(더 알리는 쪽)


def hook_reasons(answer, project, active=False):
    """답을 끝낼 때 되돌릴 까닭 목록(REQ-H02-36 ~ 40 · 49). active(되돌려 다시 쓴 답)면 빈 목록이되, 풀어 말한 용어는 남긴다."""
    if not (answer or "").strip():
        return []
    out = []
    plain = clean(base_of_answer(answer))
    whole = clean(answer)
    found = bare_marks(plain)
    if found:
        out.append(_mark_reason(found, "이 답의 기본 보고"))
    mapped = "\n".join(re.findall(r"```지도\n(.*?)```", answer, re.S))
    if STEP_WORD.search(whole) or judge_found_forms.matches("REQ-H02-49", whole) or re.search(r"걸음", mapped):  # K18a REQ-H02-49: 판정자가 찾은 스텝 · 국면 · 하위 항목
        out.append("로드맵의 칸은 「단계」, 한 단계 안의 칸은 「세부 단계」라고 부릅니다. 「걸음」 · 로드맵의 「칸」 · 「작은 단계」 · 「하위 단계」처럼 다르게 부른 곳을 정한 용어(로드맵의 칸 = 단계, 단계 안의 칸 = 세부 단계)로 고치십시오.")
    if BARE_TERM.search(whole):
        out.append(f"대화에서는 기계용 명세의 요구를 「{TERM}」이라고 부릅니다. 「{DOC_NAME}」은 문서 이름이라 문서에서만 그대로 두고, 대화에서는 「{TERM}」으로 고쳐 쓰십시오"
                   "(문서 이름을 그대로 말할 때는 「」나 `` 로 감쌉니다).")
    other_name = judge_found_forms.found_spans("REQ-H02-40", whole)  # K18a REQ-H02-40: 판정자가 찾은 다른 이름(꼴 목록 = core/judge_found_forms.py)
    if other_name:
        out.append("대화에서는 기계용 명세의 요구를 다른 이름이 아니라 「" + TERM + "」이라고 부릅니다. 다르게 부른 곳이 있습니다: " + " · ".join(f"「{x}」" for x in other_name[:5]) +
                   f". 모두 「{TERM}」으로 고쳐 쓰십시오.")
    if TERM in whole and TERM not in _intros(project):
        if any(m.lastindex is None or DEFINING.search(m.group(m.lastindex)) for m in EXPLAINED.finditer(whole)):  # 「이란 · 란」 꼴은 정의 문형이라 그대로 풀이로 본다(lastindex 없음)
            try:
                data = _intros(project)
                data[TERM] = "풀어 말함"
                with open(os.path.join(project, INTRO), "w", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(data, ensure_ascii=False) + "\n")
            except OSError as _err:
                import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                error_log.note_broken("symbol_check:hook_reasons", _err, project)
                pass  # 소개 기록을 못 쓰면 「풀어 말함」 이 남지 않아 다음 답에서 알림이 다시 나온다(더 알리는 쪽)
        elif not active:
            out.append(f"「{TERM}」이 이 대화에서 처음 나오는데 뜻을 풀어 말하지 않았습니다. 사용자는 이 말을 처음 듣습니다. "
                       f"처음 쓰는 곳에 「{TERM}(기계가 검사할 수 있게 작게 나눈 요구)」처럼 뜻을 한 번 풀어 쓰십시오.")
    return [] if active else out


def doc_problems(text, project=None):
    """사용자가 여는 문서 하나의 문제 글 목록(기본 계층의 기호 · 결정 인용의 전후 사정 · 뜻 없는 기호 · 바뀐 문서 이름 · 쓰지 않는 말)."""
    out = []
    base = clean(base_of_doc(text))
    from decision_cite import DECISION as DEC, named_without_reason, reason_text  # 같은 core 폴더 · 결정 번호도 기호다
    found = bare_marks(base) + [x for x in bare_marks(base, DEC) if x not in bare_marks(base)]
    if found:
        out.append(_mark_reason(found, "문서의 기본 계층"))
    no_reason = named_without_reason(base)  # T1 REQ-H02-65: 이름과 함께 든 결정에도 계기 · 바뀌는 것이 함께 있어야 한다
    if no_reason:
        out.append(reason_text(no_reason, "문서의 기본 계층"))
    if project is not None:  # T1 REQ-H02-39: 뜻을 정해 두지 않은 기호 꼴(K18b · G12e)도 이용자가 여는 문서에서는 알린다(용어집 · 이름 옆 풀이가 있으면 지나감)
        bare_coined = unexplained(base, project)
        if bare_coined:
            out.append("문서의 기본 계층에 뜻을 정해 두지 않은 기호가 있습니다: " + " · ".join(f"「{x}」" for x in bare_coined[:5]) +
                       ". 사용자는 이 기호가 무엇인지 모릅니다. 처음 쓰는 곳에 「K18b(저장 때 대조하는 묶음)」 처럼 이름 옆에 뜻을 붙이거나 용어집에 풀이와 함께 올리고, 그럴 수 없으면 「상세」 아래로 옮기십시오.")
    if TERM in clean(text):
        out.append(f"문서에는 이름 「{DOC_NAME}」을 그대로 둡니다. 「{TERM}」은 대화에서 부르는 말이라 문서에서는 「{DOC_NAME}」으로 되돌리십시오.")
    if STEP_WORD.search(clean(text)) or judge_found_forms.matches("REQ-H02-49", clean(text)):
        out.append("문서에서도 로드맵의 칸은 「단계」, 한 단계 안의 칸은 「세부 단계」입니다. 「걸음」 · 「작은 단계」 · 「하위 단계」처럼 다르게 부른 곳을 고치십시오.")
    return out


def doc_reasons(project, active=False, dry=False):
    """프로젝트 폴더의 사용자 문서(USER_DOCS)를 보고, 아직 알리지 않은 판의 문제를 돌려준다(판마다 한 번 · 알렸다는 표시는 되돌릴 때만 남김)."""
    if active:
        return []
    log_path = os.path.join(project, DOC_LOG)
    try:
        with open(log_path, encoding="utf-8") as f:
            seen = json.load(f)
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 없는 것으로 보고 더 엄격한 쪽(다시 확인 · 다시 알림)으로 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("symbol_check:doc_reasons", _err, project)
        seen = {}
    out, changed = [], False
    for name in USER_DOCS:
        try:
            with open(os.path.join(project, name), encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("symbol_check:doc_reasons", _err, project)
            continue  # 못 읽는 문서 하나는 이번 점검에서 뺀다 · 나머지 문서는 그대로 점검한다
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        if seen.get(name) == sha:
            continue
        problems = doc_problems(text, project)
        if problems:
            out += [f"문서 {name}: {p}" for p in problems]
            seen[name] = sha
            changed = True
    if changed and not dry:  # dry = 화면 훅의 미리 보기: 판마다 한 번인 알림 표시는 실제 답 끝 검사가 남긴다
        try:
            with open(log_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(seen, ensure_ascii=False) + "\n")
        except OSError as _err:
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("symbol_check:doc_reasons", _err, project)
            pass  # 문서 판 기록을 못 쓰면 다음 점검에서 같은 판이 새 판으로 다시 보인다(더 알리는 쪽)
    return out
