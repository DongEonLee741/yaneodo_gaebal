"""셸 명령을 「명령 이름이 오는 자리」 기준으로 나눈다(C1 리뷰 2차 상-A · 상-B · 중-C · 중-E · 하-G 의 공통 바탕 · 지우기 막기와 저장 막기가 함께 쓴다).

명령 = commands(text) → 단순 명령마다 {"name": 이름, "words": 이름부터 끝까지의 낱말, "fed": 앞 명령이 파이프로 넘겨주는지, "unknown": 어떤 명령인지 알 수 없는지, "sep": 바로 앞 이음 기호, "in": 따옴표 속 글에서 나온 명령이면 바깥 명령의 이름, "feeder": xargs 같은 감싸는 명령이 앞 명령의 목록을 인자로 받는지, "wrapped_by": 괄호 · 명령 치환 속 명령이면 그 바로 앞 조각의 명령}.
이름 자리 = 이름=값 · 셸 낱말 · 감싸는 명령(sudo · env · xargs 등)을 건너뛴 첫 낱말. 이름 자리가 아닌 낱말은 명령이 아니다(echo rm 의 rm · npm install rimraf 의 rimraf).
부르는 곳 = core/delete_guard.py · core/secret_guard.py.
# shortcut: 셸 문법 전체를 해석하지 않음(별칭 · 함수 · 셸 변수로 바꾼 이름 · here-doc · 다른 언어 안의 명령은 모름) · 따옴표 안의 이음 기호도 갈라 보고 · 돌림 기호 `>` 뒤는 첫 낱말만 목적지로 보고, 같은 명령 조각에서 이름이 아직 안 나왔으면 그 뒤 낱말부터가 명령, 나왔으면 앞 명령의 인자로 봄(번호 꼴 `2>&1` 은 없애고 `2>` 는 번호만 뗌 · `<` 가 이름 앞에 오는 꼴 `<in rm -rf ~` 은 아직 못 봄) · 괄호 · 명령 치환 속 명령은 바로 앞 조각의 명령에만 연결함, 까닭 = 셸 문법 전체를 파이썬으로 다시 만드는 것은 범위를 넘고 모르는 꼴은 막는 쪽으로 틀리게 두었다, 다시 볼 조건 = 입력 돌림 `<` 앞 명령 · 별칭 · 함수로 지우기나 읽기를 피해 간 일이 실제로 나올 때
"""
import re
import shlex

SPLIT = re.compile(r"(&&|\|\||;|&|\||\n|\(|\)|<|>|`|\$\()")  # 이음 기호 · 짝이 있는 긴 꼴을 먼저
SHELL_WORDS = {"if", "then", "do", "else", "elif", "while", "until", "!", "{", "}", "time"}
WRAPPERS = {"sudo", "doas", "env", "nohup", "exec", "nice", "timeout", "command", "xargs", "foreach-object", "%", "npx"}
FEEDERS = {"xargs", "foreach-object", "%"}  # 건너뛰면 앞 명령이 넘겨주는 것을 받는 명령이 된다
VALUE_OPTS = {"sudo": {"-u", "-g"}, "doas": {"-u", "-g"}, "env": {"-u"}, "nice": {"-n"},
              "timeout": {"-s", "-k", "--signal", "--kill-after"},
              "xargs": {"-I", "-n", "-L", "-P", "-d", "-s", "-E"}}  # 값을 받는 옵션: 다음 낱말도 건너뛴다
SHELLS = {"cmd", "powershell", "pwsh", "bash", "sh", "zsh"}
RUN_FLAGS = {"/c", "/k", "-c", "-command"}  # 이 깃발 뒤의 낱말들이 새 명령이다
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
QUOTES = ("'", '"')
WRAP_SEPS = ("(", "$(", "`")  # 결과를 앞 명령의 인자로 넘기는 괄호 · 명령 치환


OPENERS = {"start", "open", "xdg-open"}  # 파일을 기본 프로그램으로 여는 명령 — 열 것이 화면으로 보는 파일 하나가 아니면 다른 프로그램을 돌리는 감싸는 명령이다(2회차 마감 2회째 상-1)
VIEW_EXTS = (".html", ".htm", ".md", ".txt", ".csv", ".tsv", ".json", ".jsonl", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".pdf", ".log",
             ".docx", ".xlsx", ".pptx", ".hwp", ".hwpx")  # 화면으로 보는 파일 꼴(프로그램 파일 · 스크립트는 열면 돌아가므로 뺀다)
OPENER_FLAG = re.compile(r"^(?:-[A-Za-z-]+|/[A-Za-z]{1,6})$")  # start /b /wait /min · open -a -R · xdg-open 에는 없음


def viewable(token):
    """열 것이 화면으로 보는 파일(VIEW_EXTS)이거나 웹 주소인가."""
    w = token.strip("'\"").lower()
    return w.startswith(("http://", "https://")) or w.endswith(VIEW_EXTS)


def opener_target(words):
    """start · open · xdg-open 의 낱말(이름 포함) → (열 것으로 보이는 낱말들, 깃발을 건너뛴 자리). 깃발 · 빈 제목("")은 열 것이 아니다. open -a 의 앱 이름은 열 것에 든다(둘이 되어 보는 꼴이 아님)."""
    rest, i = words[1:], 0
    while i < len(rest) and (OPENER_FLAG.match(rest[i].strip("'\"")) or not rest[i].strip("'\"")):
        i += 1
    return [w for w in rest[i:] if w.strip("'\"")], 1 + i


def name_of(token):
    """낱말 → 명령 이름 꼴: 바깥 따옴표 · 경로 앞부분 · 끝의 .exe .cmd .bat .ps1 을 떼고 소문자로."""
    w = token.strip("'\"").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", w)


FD_DUP = re.compile(r"(?:(?<![\w$.\-/'\"])\d+)?>&(?:\d+|-)")  # 2>&1 · >&2 · 2>&- : 목적지가 번호라 파일 이름도 명령도 아니다
AMP_REDIR = re.compile(r"&>>?|>&")  # &> · &>> · >&파일 : 돌림 기호 하나와 같다
FD_PREFIX = re.compile(r"(?<![\w$.\-/'\"])\d+(?=>)")  # 2>파일 의 앞 번호 : 낱말이 아니다


def _redirects(text):
    """번호가 붙은 돌림 기호를 `>` 하나로 고른다(2>&1 은 없앰 · 2>/dev/null 은 번호만 뗌 · &> 는 >)."""
    return FD_PREFIX.sub("", AMP_REDIR.sub(">", FD_DUP.sub(" ", text)))


def _pieces(text):
    """이음 기호로 나눈 조각마다 (글, 앞 기호가 파이프 하나인지, 바로 앞 기호, 앞 조각과 이 조각 사이 기호 전부)."""
    parts = SPLIT.split(text)  # 짝수 번째 = 조각, 홀수 번째 = 기호
    out, fed, sep, gap = [], False, "", []
    for i, part in enumerate(parts):
        if i % 2:
            fed = part == "|"  # 「||」는 파이프가 아니다
            sep = part
            gap.append(part)
        else:
            if part.strip():
                out.append((part, fed, sep, gap))
                gap = []
            fed = False
            if part.strip():
                sep = ""
    return out


def _skip_wrapper(words, i, low):
    """감싸는 명령 하나를 건너뛴 자리: 옵션(값을 받는 옵션이면 값 하나까지) · timeout 의 시간 낱말."""
    i += 1
    opts = VALUE_OPTS.get(low, set())
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in opts else 1
    if low == "timeout" and i < len(words):  # timeout 의 시간 낱말
        i += 1
    return i


def _encoded(word):
    """글로 감춘 명령을 여는 깃발인가: -EncodedCommand 의 앞부분(-e · -enc · -encoded …)이나 -ec(R1 중-6) → 알 수 없음."""
    low = word.lower()
    if len(low) < 2 or low[0] not in "-/":  # PowerShell 은 - 와 / 를 둘 다 깃발로 받는다(R2 중-D)
        return False
    return "encodedcommand".startswith(low[1:]) or low[1:] == "ec"


def _resolve(words, fed):
    """조각 하나 → 명령 목록(0 또는 1개). 이름 자리를 찾을 때까지 건너뛴다."""
    i, feeder = 0, False
    while i < len(words):
        if ASSIGN.match(words[i]):  # 변수 대입: 값이 따옴표로 열렸는데 그 낱말 안에서 닫히지 않으면(FOO="a b" 가 FOO= · "a b" 로 갈림) 닫는 낱말까지 값이다
            value, i = words[i].split("=", 1)[1], i + 1
            if value == "" and i < len(words) and words[i][:1] in QUOTES:
                value, i = words[i], i + 1
            if value[:1] in QUOTES:
                q = value[0]
                while not (len(value) >= 2 and value.endswith(q)) and i < len(words):
                    value, i = words[i], i + 1
            continue
        low = name_of(words[i])
        if low in SHELL_WORDS:
            i += 1
            continue
        if low in OPENERS:  # 열 것이 화면으로 보는 파일 하나(또는 주소 · 폴더)가 아니면 start 는 뒤의 프로그램을 돌리는 감싸는 명령이다: 안쪽 명령을 이름 자리로 본다
            targets, skip = opener_target(words[i:])
            if targets and not (len(targets) == 1 and (viewable(targets[0]) or targets[0].strip("'\"") in (".", "./", "..", "../"))):
                i += skip
                continue
        next_is_v = words[i + 1 : i + 2] in (["-v"], ["-V"])  # command -v 는 감싸는 명령이 아니라 이름이 command 인 명령
        if low in WRAPPERS and not (low == "command" and next_is_v):
            fed = fed or low in FEEDERS
            feeder = feeder or low in FEEDERS
            i = _skip_wrapper(words, i, low)
            continue
        if low in SHELLS:
            rest = words[i + 1 :]
            k = next((k for k, w in enumerate(rest) if w.lower() in RUN_FLAGS), None)
            if k is not None:  # 그 깃발 뒤의 낱말들을 새 명령으로 보고 처음부터 다시 본다
                words, i = rest[k + 1 :], 0
                if not words or words[0][:1] in QUOTES:  # 따옴표 안 글은 commands 가 따로 본다
                    return []
                continue
            if low in ("powershell", "pwsh") and any(_encoded(w) for w in rest):  # 인코딩 명령은 PowerShell 만(bash -e = 오류 나면 멈춤)
                return [{"name": low, "words": [w.strip("'\"") for w in words[i:]], "fed": fed, "feeder": feeder, "unknown": True}]
        return [{"name": low, "words": [w.strip("'\"") for w in words[i:]], "fed": fed, "feeder": feeder, "unknown": False}]
    return []


def commands(text, depth=0, quoted=True):
    """글 → 단순 명령 목록. 따옴표로 시작하는 낱말(이름 자리 뺌) 속의 명령도 깊이 3까지 본다(bash -c "rm -rf /").
    quoted=False 면 따옴표 속 글은 명령으로 보지 않는다(다시 시작 말씀 「change_request.py resume --note "…"」 판정용 · R1 중-4)."""
    out, prev, cur = [], None, None  # prev = 바로 앞 조각의 명령 · cur = 지금 단순 명령에서 이름 낱말이 이미 나온 명령(아직 없으면 None)
    stack = []  # 괄호 · 명령 치환 · 백틱에 들어가기 전의 cur(닫으면 바깥 명령으로 돌아온다)
    for piece, fed, sep, gap in _pieces(_redirects(text)):
        boundary = ""  # 이 조각 앞의 돌림 기호가 아닌 마지막 이음 기호
        for s in gap:
            if s in ("(", "$("):
                stack.append(("(", cur))
                cur = None
            elif s == "`":
                if stack and stack[-1][0] == "`":
                    cur = stack.pop()[1]
                else:
                    stack.append(("`", cur))
                    cur = None
            elif s == ")":
                cur = stack.pop()[1] if stack and stack[-1][0] == "(" else None
            elif s != ">":  # 돌림 기호 `>` 만 명령을 끊지 않는다
                cur = None
            if s != ">":
                boundary = s
        try:
            words = shlex.split(piece, posix=False)
        except ValueError:  # 따옴표 짝이 맞지 않으면 띄어쓰기로 낱말을 나눈다
            words = piece.split()
        rest = []
        if sep == ">" and words:  # 돌림 기호 바로 뒤 낱말 하나만 목적지이고, 그 뒤 낱말은 앞 명령의 인자다(`cat >out.txt .env` · `cat 2>/dev/null .env`)
            words, rest = words[:1], words[1:]
        # 단 같은 명령 조각에서 이름이 아직 안 나왔으면(`>out.txt rm -rf ~` · `echo a; >o rm -rf ~`) 목적지 하나 뒤의 낱말이 명령 이름 자리다
        started = _resolve(rest, boundary == "|") if rest and cur is None else []
        inner = []
        if quoted and depth < 3:
            for w in words[1:] + (rest[1:] if started else rest):
                if w[:1] in QUOTES:
                    inner.extend(commands(w.strip("'\""), depth + 1))
        resolved = _resolve(words, fed)
        for c in inner:
            owner = cur if rest and cur else (started[0] if started else (resolved[0] if resolved else None))
            c.setdefault("in", owner["name"] if owner else "")  # 따옴표 속 글에서 나온 명령이면 그것을 낱말로 가진 바깥 명령의 이름(바로 위 한 겹)
            c.setdefault("in_words", owner["words"] if owner else [])  # 바깥 명령의 낱말 전체(따옴표 속 글이 실행되는 글인지 보려고: python -c · node -e)
        out.extend(inner)
        if rest and cur:
            cur["words"].extend(w.strip("'\"") for w in rest)
        for c in resolved:
            c["sep"] = sep  # 바로 앞 이음 기호: ">" = 이 조각은 내보내는 곳(파일 이름), "<" = 읽어 들이는 파일
            if sep in WRAP_SEPS and prev:
                c["wrapped_by"] = prev  # 괄호 · 명령 치환 속 명령의 결과는 바로 앞 조각의 명령이 인자로 받는다(`Get-Content (Get-ChildItem)`)
            out.append(c)
        for c in started:
            c["sep"] = boundary  # 돌림 기호 앞에 있던 이음 기호(`;` · `&&` · `(`)가 이 명령 바로 앞 기호다
            if boundary in WRAP_SEPS and prev:
                c["wrapped_by"] = prev
            out.append(c)
        if started:
            cur = started[0]
        elif sep != ">":
            cur = resolved[0] if resolved else None
        prev = (started or resolved or [None])[0]
    return out


# 따옴표 속 글을 그냥 글로 읽는 바깥 명령(찾기 · 보이기 · git · gh · 진행 도구의 인자) — 그 속의 「gh pr merge」 는 명령이 아니라 글이다(2회차 마감 2회째 중-3)
# shortcut: 이름 목록으로만 가른다(목록 밖 바깥 명령 속 글은 명령으로 읽어 막는 쪽 · ssh/docker 처럼 글을 다른 곳에서 실행하는 명령은 목록에 없음), 고칠 때 = 글을 명령으로 오인한 일이 실측될 때
TEXT_OUTERS = {"echo", "printf", "grep", "egrep", "fgrep", "rg", "git", "gh", "cat", "type", "head", "tail", "less", "more", "wc", "sed", "awk", "findstr", "select-string", "sls",
               "write-output", "write-host", "ls", "dir", "diff", "tee"}
INTERPRETERS = re.compile(r"^(?:python[0-9.]*|py|node|nodejs|deno|bun|ruby|perl|php)$")
CODE_FLAGS = {"-c", "-e", "-r", "-p", "--eval", "--print", "-command", "--command"}


def is_text_only(c):
    """commands() 의 명령 하나가 따옴표 속 글에서 나왔고, 그 바깥 명령이 글을 실행하지 않는가(echo · grep · git commit -m · python 스크립트의 인자 …). 셸 · eval · python -c 속 글은 실제 명령이다."""
    outer = c.get("in")
    if not outer:
        return False
    if outer in TEXT_OUTERS:
        return True
    return bool(INTERPRETERS.match(outer)) and not any(str(w).lower() in CODE_FLAGS for w in c.get("in_words", []))

