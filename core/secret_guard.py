"""비밀값이 저장소나 바깥으로 나가려 하면 그 길목(git commit · git push)에서 기계가 막는다(T1-B112 REQ-S3-05).

기대값의 출처 = 요구 문장(REQ-S3-05) · 비밀값 꼴 · 비밀값 이름의 파일.
부르는 곳 = adapters/claude-code/hook.py · 시험 = adapters/claude-code/test_hook.py 의 SecretGuard.
"""


import fnmatch
import glob
import itertools
import json
import os
import re
import subprocess

import error_log  # 불러올 때 올려 둔다: 시험이 경로를 되돌린 뒤 오류가 나는 가지에서는 새로 불러오지 못한다
from shell_words import commands, name_of
from unblock import release

# 비밀값 꼴 · 이름 = 값 꼴 · 자리표시자(값에 들어 있으면 실제 비밀값이 아닌 것으로 봄)
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
KEY_SHAPE = re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36,}"
                       r"|\bAIza[0-9A-Za-z_-]{35}|\bxox[baprs]-[A-Za-z0-9-]{10,}")
NAME_VALUE = re.compile(r"""(api[_-]?key|secret|password|passwd|token|private[_-]?key)["']?\s*[:=]\s*["']([^"'\s]{8,})["']""", re.I)
PLACEHOLDER = ("your", "example", "xxxx", "placeholder", "dummy", "changeme", "<")
SECRET_NAME = re.compile(r"^\.env(\..+)?$|\.pem$|\.key$|^id_(rsa|dsa|ecdsa|ed25519)$|-adminsdk-.*\.json$|\.p12$|\.pfx$|^credentials\.json$"
                         r"|^\.npmrc$|^\.netrc$|^\.pypirc$|^secrets\.(?:ya?ml|json)$|\.tfstate$|^kubeconfig$")  # 2026-11-29 관점 5-7
EXAMPLE_SUFFIX = (".example", ".sample", ".template")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")


GIT_READS = ("diff", "show", "status", "rev-parse", "ls-files", "log", "cat-file", "merge-base", "rev-list", "for-each-ref", "symbolic-ref", "ls-tree", "check-ignore")
_MEMO = None  # 훅의 판정 한 번 동안만 켠다(memo_reads) · 꺼져 있으면 None


def memo_reads(on):
    """훅의 판정 한 번 동안 같은 git 읽기를 다시 띄우지 않게 켜고 끈다(2026-11-18 잰 것: 커밋 명령 하나의 판정이 git 을 50번 띄웠고 32번이 같은 읽기였다).
    훅은 읽기만 하므로 판정 동안 답이 바뀌지 않는다. 도구(progress.py 등)는 사이에 저장소를 바꾸므로 켜지 않는다. 켤 때마다 새로 비운다."""
    global _MEMO
    _MEMO = {} if on else None


def _git(folder, *args):
    """git 을 부른다 → (성공 여부, 글). 글은 바이트를 UTF-8 로 풀고 못 읽는 글자는 바꾼다(한글 경로는 따옴표 없이 받는다)."""
    read = bool(args) and args[0] in GIT_READS
    key = (folder, args)
    if _MEMO is not None:
        if read and key in _MEMO:
            return _MEMO[key]
        if not read:
            _MEMO.clear()  # 저장소를 바꿀 수 있는 명령이 끼면 앞에서 읽은 답을 믿지 않는다
    p = subprocess.run(["git", "-C", folder, "-c", "core.quotepath=off", *args], capture_output=True, timeout=20)
    got = p.returncode == 0, p.stdout.decode("utf-8", "replace")
    if _MEMO is not None and read:
        _MEMO[key] = got
    return got


def _added(diff):
    """diff 글 → (경로, 줄 번호, 더해진 줄 글)을 줄마다 낸다(지운 줄은 세지 않는다)."""
    path, num, in_hunk = None, 0, False
    for line in diff.splitlines():
        if line.startswith("diff "):
            path, in_hunk = None, False
        elif not in_hunk and line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("@@"):
            m = HUNK.match(line)
            num, in_hunk = (int(m.group(1)) if m else 0), True
        elif in_hunk and line.startswith("+"):
            yield path, num, line[1:]
            num += 1
        elif in_hunk and line.startswith(" "):
            num += 1


def _secret_kind(line):
    """더해진 한 줄이 비밀값 꼴이면 그 꼴 이름을, 아니면 None(값 자체는 돌려주지 않는다)."""
    if PRIVATE_KEY.search(line):
        return "개인 키"
    if KEY_SHAPE.search(line):
        return "키 꼴"
    if any(not any(p in m.group(2).lower() for p in PLACEHOLDER) for m in NAME_VALUE.finditer(line)):
        return "이름 = 값"
    return None


MASK = "〔비밀값 가림〕"
PROSE_VALUE = re.compile(r"""(비밀번호|비번|패스워드|암호|토큰|시크릿|비밀\s*키|api\s*키|api[_ -]?key|password|passwd)(\s*(?:은|는|이|가|:|=)?\s*)["']?((?=[^\s"'가-힣]*[\d!@#$%^&*_+=-])[^\s"'가-힣]{6,})""", re.I)  # 한국어 말투의 「비밀번호는 qwer1234 인데」(따옴표 · 등호 없는 꼴) — 값은 한글이 아닌 낱말 6자 이상이고 숫자나 기호가 하나 있어야 한다(「password manager」 같은 말은 그대로)


PROSE_UNIT = re.compile(r"(?:개|명|번|회|원|자|바이트|분|초|시|일|달|년|줄|건|장|배|씩|까지|부터|이상|이하|미만|초과|단위|퍼센트)")  # 숫자 바로 뒤에 붙은 한글 단위(「토큰 100000개」)
PROSE_DATE = re.compile(r"(?:(?:19|20)\d{2}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}:\d{2}(?::\d{2})?)")  # 날짜 · 시각 꼴(「암호 2026-11-03 부터」)


def _prose_sub(m):
    """한국어 말투 꼴에서 값 자리에 걸린 글이 정말 비밀값인지 가려 가린 글이나 그대로의 글을 돌려준다(리뷰 2 상-4: 정상 말씀이 말씀기록에서 영구히 지워지지 않게).
    비밀값이 아닌 것: 자리표시자 · 낱말에 곧바로 이어진 식별자(password_reset.py · api_key_limit · api-key-limit) · 숫자 바로 뒤 한글 단위(토큰 100000개) · 날짜 · 시각 꼴."""
    sep, value = m.group(2), m.group(3)
    if any(p in value.lower() for p in PLACEHOLDER):
        return m.group(0)
    if not sep and value[0] in "_-.":
        return m.group(0)
    if PROSE_DATE.fullmatch(value) or (value.replace(",", "").isdigit() and PROSE_UNIT.match(m.string[m.end(3):m.end(3) + 4])):
        return m.group(0)
    return m.group(0).replace(value, MASK)


def redact(text):
    """고치기 2회째 중-7: 글 속 비밀값을 〔비밀값 가림〕 으로 바꾼 글을 돌려준다(비밀값이 없으면 같은 글 · 여러 번 불러도 같은 결과). 기록 파일(말씀기록 · 변경분석 · change_log · 단계기록)에 들어가기 전에 쓴다.
    판별은 저장 막기(_secret_kind)와 같은 꼴(개인 키 · 키 꼴 · 이름 = 값 · 자리표시자 제외)에 한국어 말투 꼴을 더한 것이다.
    shortcut: 「서버 암호」 · 「접속 열쇠」 처럼 목록에 없는 낱말이나 낱말과 값 사이에 다른 말이 낀 꼴은 못 가린다(limits.md), 고칠 때 = 가리지 못한 말투로 비밀값이 기록에 남은 일이 실제로 나올 때 낱말을 더한다. 숫자 바로 뒤에 붙은 한글이 단위 목록 밖이면(「토큰 100000이라서」) 비밀번호로 읽어 가린다."""
    if not isinstance(text, str) or not text:
        return text
    text = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", MASK, text, flags=re.S)
    text = KEY_SHAPE.sub(MASK, text)
    text = re.sub(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)[^\s@/]+(@)", lambda m: m.group(1) + MASK + m.group(2), text)  # 2026-11-29 관점 5-9: 주소 속 「사용자:비밀번호@」
    text = re.sub(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}", MASK, text)  # 2026-11-29 관점 5-9: JWT 꼴 토큰
    text = NAME_VALUE.sub(lambda m: m.group(0) if any(p in m.group(2).lower() for p in PLACEHOLDER) else m.group(0).replace(m.group(2), MASK), text)
    return PROSE_VALUE.sub(_prose_sub, text)


# G13a REQ-S3-05: 명령에 비밀값을 글자 그대로 적어 바깥으로 보내는 길(헤더 · 주소의 열쇠값)은 실행 직전 허락 창으로 보낸다.
# shortcut: 값이 비밀값인지를 꼴(키 꼴 · 이름 = 값 · Authorization 헤더 · 주소의 열쇠 이름)로만 본다 — 형식으로 안 드러나는 값(짧은 암호 · 변수에 담아 쓰는 값 · 스크립트 안의 전송)은 못 본다, 고칠 때 = 그 길로 비밀값이 실제로 나갔을 때 그 꼴을 아래에 더한다
OUTBOUND = {"curl", "wget", "http", "https", "xh", "nc", "ncat", "netcat", "telnet", "ftp", "sftp", "scp", "invoke-restmethod", "irm", "invoke-webrequest", "iwr"}
AUTH_HEADER = re.compile(r"""authorization['"]?\s*[:=]\s*['"]?(?:bearer|basic|token)?\s*([^\s'"$`]{8,})""", re.I)
QUERY_SECRET = re.compile(r"""[?&;](?:api[_-]?key|apikey|key|token|access[_-]?token|secret|password|passwd|auth)=([^&\s'"$`]{8,})""", re.I)


def _literal_secret(text):
    """명령 글에 비밀값이 글자 그대로 적혀 있으면 그 꼴 이름(값은 돌려주지 않는다), 아니면 None. 환경 변수 참조($이름)와 자리표시자는 비밀값이 아니다."""
    if PRIVATE_KEY.search(text) or KEY_SHAPE.search(text):
        return "키 꼴"
    for rx, kind in ((NAME_VALUE, "이름 = 값"), (AUTH_HEADER, "Authorization 헤더"), (QUERY_SECRET, "주소의 열쇠값")):
        for m in rx.finditer(text):
            value = m.group(2) if rx is NAME_VALUE else m.group(1)
            if not any(p in value.lower() for p in PLACEHOLDER):
                return kind
    return None


# REQ-S3-05(K3): 비밀값을 담은 환경 변수(`$AWS_SECRET_ACCESS_KEY` · `$env:API_KEY` · `printenv NAME`)를 본문 · 주소 · 파이프로 바깥에 보내는 길도 허락 창으로 보낸다.
# 헤더(-H · --header)와 -u · --user 에 실은 값은 인증하려고 싣는 정상 길이라 지나간다(위 허락 창 글이 시키는 고치는 길이 이것이다).
# shortcut: 변수 이름에 SECRET · PASSWORD · TOKEN · API_KEY · ACCESS_KEY · PRIVATE_KEY · CREDENTIAL 이 든 것만 비밀값으로 보고(이름이 달라도 비밀값인 변수 · 셸 변수에 한 번 옮겨 담은 값 · 스크립트 안에서 읽어 보내는 값은 못 봄), 헤더에 실어 엉뚱한 서버로 보내는 길도 못 가린다 · `;` · `&&` · 줄바꿈으로 나눈 한 덩어리(파이프는 한 덩어리) 안에서만 본다, 고칠 때 = 그 길로 비밀값이 실제로 나갔을 때 이름이나 꼴을 더한다
SECRET_VAR = r"[A-Za-z0-9_]*(?:SECRET|PASSW(?:OR)?D|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY|CREDENTIAL)[A-Za-z0-9_]*"
ENV_REF = re.compile(rf"(?i)\$\{{?(?:env:)?{SECRET_VAR}\}}?|%{SECRET_VAR}%|\bprintenv\s+{SECRET_VAR}\b")
AUTH_PART = re.compile(r"""(?i)(?:^|\s)(?:-H|--header|-u|--user|--oauth2-bearer)(?:\s+|=)(?:"[^"]*"|'[^']*'|\S+)|-Headers\s+@\{[^}]*\}""")


def _expanded_text(text):
    """셸이 펼치는 글만 남긴다: 홑따옴표 안은 변수가 펼쳐지지 않는 글자 그대로라 뺀다(겹따옴표 안 · 따옴표 밖 · 겹따옴표 속 홑따옴표 글자는 남김)."""
    out, quote, i = [], "", 0
    while i < len(text):
        ch = text[i]
        if quote == "'":
            quote = "" if ch == "'" else quote
        elif ch == "\\" and i + 1 < len(text):
            out.append(text[i:i + 2])
            i += 1
        elif quote == "" and ch in "'\"":
            quote = ch
        elif quote == '"' and ch == '"':
            quote = ""
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _secret_env_leak(command):
    """바깥으로 보내는 명령이 든 덩어리 가운데 헤더 · -u 밖에서 비밀값 환경 변수를 싣고 있는 것이 있는가."""
    for chunk in re.split(r"&&|\|\||;|\n", command):
        if any(c["name"] in OUTBOUND for c in commands(chunk)) and ENV_REF.search(_expanded_text(AUTH_PART.sub(" ", chunk))):
            return True
    return False


def decide_outbound(command):
    """바깥으로 보내는 명령(curl · wget · Invoke-RestMethod 따위)에 비밀값이 글자 그대로 적혀 있으면 ("ask", 글), 아니면 ("allow", "")."""
    if not any(c["name"] in OUTBOUND for c in commands(command)):
        return "allow", ""
    kind = _literal_secret(command)
    if kind is None and _secret_env_leak(command):
        return "ask", ("무슨 일: 바깥으로 보내는 명령이 비밀값을 담은 환경 변수의 값을 싣고 있습니다. 값 자체는 여기에 보이지 않습니다. 아직 실행되지 않았습니다.\n"
                       "까닭: 비밀값(비밀번호 · 열쇠)이 본문 · 주소에 실려 바깥으로 나가면 상대 서버 기록에 남고 다른 사람이 쓸 수 있으며, 한 번 나가면 되돌리기 어렵습니다.\n"
                       "사용자가 하실 일: 보내려는 곳이 맞고 이 값을 보내도 되면 허락해 주십시오. 잘 모르시겠으면 거절해 주십시오. 거절하셔도 다른 일은 계속하실 수 있습니다.\n"
                       "AI 가 할 일: 거절되면 비밀값을 본문 · 주소에 싣지 않는 길로 바꿉니다(로그인이 필요한 요청이면 Authorization 헤더에 싣는 정상 길을 씁니다).")
    if kind is None:
        return "allow", ""
    return "ask", ("무슨 일: 바깥으로 보내는 명령에 비밀값으로 보이는 글이 그대로 적혀 있습니다(" + kind + "). 비밀값 자체는 여기에 다시 보이지 않습니다. 아직 실행되지 않았습니다.\n"
                   "까닭: 비밀값(비밀번호 · 열쇠)이 명령에 적혀 바깥으로 나가면 기록에 남고 다른 사람이 쓸 수 있으며, 한 번 나가면 되돌리기 어렵습니다.\n"
                   "사용자가 하실 일: 보내려는 곳이 맞고 이 값을 보내도 되면 허락해 주십시오. 잘 모르시겠으면 거절해 주십시오. 거절하셔도 다른 일은 계속하실 수 있습니다.\n"
                   "AI 가 할 일: 거절되면 값을 명령에 적지 말고 환경 변수나 파일에서 읽도록 바꿉니다(예: 헤더에 $변수 이름을 씀).")


FETCH_FIELDS = {"WebFetch": ("url",), "WebSearch": ("query",)}  # 바깥으로 글이 나가는 도구와 그 칸 · 브라우저 주소 이동(mcp__서버__navigate)은 url 칸
# F09 REQ-S3-05: 셸 명령이 아닌 바깥 읽기 도구의 주소 · 검색어에 글자 그대로 적은 비밀값도 같은 꼴로 본다(주소에 실린 키는 바깥 서버 기록에 남는다)
# shortcut: 위 도구 셋의 주소 · 검색어 칸만 본다(다른 MCP 도구의 본문 · 값은 못 봄), 고칠 때 = 그 길로 비밀값이 나갔을 때 도구 이름을 더한다
def decide_fetch(tool, tool_input):
    """WebFetch · WebSearch · 브라우저 navigate 의 주소 · 검색어에 비밀값이 글자 그대로 있으면 ("ask", 글), 아니면 ("allow", "")."""
    short = str(tool or "").split("__")[-1]
    fields = FETCH_FIELDS.get(tool) or (("url",) if short == "navigate" else ())
    text = " ".join(str(tool_input.get(f) or "") for f in fields) if isinstance(tool_input, dict) else ""
    kind = _literal_secret(text) if text.strip() else None
    if kind is None:
        return "allow", ""
    return "ask", ("할 일: 바깥 서버로 가는 주소 · 검색어를 실행합니다.\n"
                   f"허락이 필요한 까닭: 주소 · 검색어에 비밀값으로 보이는 글이 그대로 적혀 있습니다({kind}). 비밀값 자체는 여기에 다시 보이지 않습니다. 바깥으로 나간 비밀값은 상대 서버 기록에 남고 되돌리기 어렵습니다.\n"
                   "달라지는 점: 허락하면 이 값이 바깥 서버로 전달됩니다.\n"
                   "안전 확인: 값이 맞는 곳으로 가는지는 확인하지 못했습니다.\n"
                   "허락 여부: 보내려는 곳이 맞고 이 값을 보내도 되면 허락해 주십시오. 잘 모르시겠으면 거절해 주십시오(거절하면 AI 가 값을 환경 변수나 파일에서 읽도록 바꿉니다).")


# 폴더를 옮기는 낱말 · 값을 받는 옵션(저장 메시지 · 파일 등의 다음 낱말은 경로가 아니다) · 경로를 붙인 저장을 만드는 옵션
MOVE_WORDS = {"cd", "pushd", "chdir", "set-location", "sl", "push-location"}
POP_WORDS = {"popd", "pop-location"}  # 돌아갈 폴더를 따라가지 않는다 → 어느 폴더인지 모름
VALUE_OPTS = {"-m", "-F", "-C", "-c", "-t", "--message", "--file", "--author", "--date", "--cleanup", "--template", "--fixup", "--squash"}
PATH_OPTS = {"-i", "-o", "--include", "--only"}
UNSAFE_PATH = re.compile(r"[$`%]")  # 변수 · 명령 치환 · 퍼센트 = 어느 폴더인지 정할 수 없음
GIT_FAIL = "저장 · 내보내기 전에 비밀값을 검사하는 git 명령이 실패해서 확인할 수 없습니다."
UNKNOWN_REPO = "저장 · 내보내기를 어느 저장소에서 하는지 정할 수 없습니다(폴더 글에 변수 · 치환 글이 있거나, 폴더를 찾을 수 없거나, 저장소 위치를 옮기는 옵션이 있습니다)."


def _native(path):
    """Git Bash 꼴 드라이브 경로(Windows): /c · /c/… → C: · C:/… 로 바꾼다(delete_guard 와 같은 바꾸기). 나머지는 그대로."""
    if os.name == "nt" and re.match(r"^/[A-Za-z](/|$)", path):
        return path[1].upper() + ":/" + path[3:]
    return path


def _move_target(args):
    """cd 류 명령의 폴더 낱말: 옵션(/d · - 로 시작)을 건너뛴 첫 낱말, -Path · -LiteralPath 의 다음 낱말. 없으면 None."""
    k = 0
    while k < len(args):
        if args[k].lower() in ("-path", "-literalpath"):
            return args[k + 1] if k + 1 < len(args) else None
        if args[k][:1] == "-" or args[k].lower() == "/d":  # /c/… 는 옵션이 아니라 Git Bash 의 드라이브 경로다
            k += 1
            continue
        return args[k]
    return None


def _paths(args):
    """git commit 낱말 가운데 옵션과 옵션 값을 뺀 것 = 저장할 파일 경로(commit 뒤의 파일 · --)."""
    out, skip = [], False
    for w in args:
        if skip:
            skip = False
        elif w in VALUE_OPTS:
            skip = True
        elif not w.startswith("-"):
            out.append(w)
    return out


def _is_repo(folder):
    return _git(folder, "rev-parse", "--is-inside-work-tree")[0]


LARGE_FILE = 1_000_000  # 이보다 크면 통째로 읽지 않고 앞뒤 일부만 본다
LARGE_PART = 500_000  # 큰 파일에서 앞 · 뒤로 보는 바이트 수


def _scan(folder, path, found):
    """git 이 아직 모르는 새 파일 · 무시 목록에서 억지로 올린 파일의 내용을 한 줄씩 본다. 1MB 넘는 파일은 앞 · 뒤 50만 바이트만 본다(2회차 D16 REQ-S3-04)."""
    full = os.path.join(folder, path)
    if not os.path.isfile(full):
        return
    if os.path.getsize(full) <= LARGE_FILE:
        with open(full, encoding="utf-8", errors="replace") as f:
            for num, line in enumerate(f, 1):
                kind = _secret_kind(line)
                if kind:
                    found.append(f"{path} {num}번째 줄({kind})")
        return
    # shortcut: 1MB 넘는 파일은 앞 · 뒤 50만 바이트만 보고 가운데에만 든 비밀값은 못 봄(줄 번호도 못 댐), 가운데까지 봐야 하는 일이 실측되면 읽는 크기를 늘리거나 조각으로 나눠 훑는다
    with open(full, "rb") as f:
        head = f.read(LARGE_PART)
        f.seek(-LARGE_PART, os.SEEK_END)
        tail = f.read()
    for label, chunk in (("앞부분", head), ("뒷부분", tail)):
        for line in chunk.decode("utf-8", errors="replace").splitlines():
            kind = _secret_kind(line)
            if kind:
                found.append(f"{path} 1MB 넘는 파일의 {label}({kind})")
                break


def _stop(what):
    """검사를 끝내지 못해 막는 글: 무슨 일 → 까닭 → 사용자 몫 → AI 몫(같은 차례)."""
    return ("이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
            f"무슨 일: {what} 아직 실행된 것은 없습니다.\n"
            "까닭: 확인하지 못한 채 지나가면 비밀값이 저장소 밖으로 나갈 수 있어서, 확인될 때까지 막습니다.\n"
            "사용자가 하실 일: 하실 일이 없습니다. AI 가 저장소 상태(잠금 · 깨진 색인 등)를 직접 확인해 고칩니다(고치지 못하면 그때 알려 드립니다).\n"
            "AI 가 할 일: git status 로 원인을 찾아 고친 뒤 다시 실행합니다. 폴더 글에는 변수나 명령 치환을 쓰지 않습니다.")


# shortcut: 꼴 목록 밖의 비밀값 · 따옴표 없는 이름=값 · 그림이나 압축 파일 속 비밀값 · git 이 아닌 길(curl 로 보내기 · 다른 저장 도구)은 못 막음 · 다른 곳에 이미 내보낸 저장은 보지 않음 · cd · git -C 로 옮긴 폴더는 글 그대로 따라감(변수 · 치환 글은 막음) · git 이 없거나 20초 안에 끝나지 않으면 오류로 막힘, 까닭 = 저장 길목 막기는 git 이 아는 길만 보고(다른 전송 길은 위험한 명령 목록이 맡음) 꼴 목록을 넓히면 오탐이 늘어난다, 다시 볼 조건 = 목록 밖 비밀값 꼴이 실제로 새거나 git 오류로 잘못 막힌 일이 나올 때
def decide(command, project, cwd=None):
    folder = cwd or project  # 지금 폴더: cd · pushd 가 옮기고, git -C 는 그 한 번만 고른다 · None = 어느 폴더인지 모름
    jobs = []  # (저장소 폴더, 하위 명령, 낱말): 올리기(add) · 저장(commit) · 내보내기(push) 조각마다
    for c in commands(command):
        name, args = c["name"], c["words"][1:]
        if name in POP_WORDS:
            folder = None
        elif name in MOVE_WORDS:
            target = _move_target(args)
            if target is None or UNSAFE_PATH.search(target) or folder is None:
                folder = None
            else:
                folder = os.path.normpath(os.path.join(folder, _native(os.path.expanduser(target))))
        elif name == "git":
            gfolder, k = folder, 0
            while k < len(args) and args[k].startswith("-"):
                opt = args[k]
                k += 1
                if opt in ("--git-dir", "--work-tree"):  # 저장소 위치를 따로 정하는 옵션 → 어느 저장소인지 모름
                    gfolder, k = None, k + 1
                elif opt.startswith(("--git-dir=", "--work-tree=")):
                    gfolder = None
                elif opt == "-C" and k < len(args):
                    value, k = args[k], k + 1
                    gfolder = None if gfolder is None or UNSAFE_PATH.search(value) else os.path.normpath(os.path.join(gfolder, _native(value)))
                elif opt == "-c" and k < len(args):
                    k += 1
            if k < len(args) and args[k].lower() in ("add", "commit", "push"):
                jobs.append((gfolder, args[k].lower(), args[k + 1:]))
    adding = any(sub == "add" for _, sub, _ in jobs)  # 같은 명령의 add: 훅이 도는 때에는 아직 올라간 것이 없다
    found, names = [], []
    for gfolder, sub, args in jobs:
        if gfolder is None or not os.path.isdir(gfolder):  # 폴더를 따라가지 못했거나 없는 폴더 → 어느 저장소인지 모름
            return "deny", _stop(UNKNOWN_REPO)
        if not _is_repo(gfolder):
            continue  # 저장소가 아니면 막을 길목이 없다
        if sub == "add":  # 무시 목록을 넘어 억지로 올리는 파일(add -f)은 무시 목록에서 빼지 않고 본다
            if any(x in ("-f", "--force") for x in args):
                for p in [x for x in args if not x.startswith("-")]:
                    if os.path.isfile(os.path.join(gfolder, p)):
                        cands = [p]
                    else:
                        ok, text = _git(gfolder, "ls-files", "--others", "--ignored", "--exclude-standard", "--", p)
                        if not ok:
                            return "deny", _stop(GIT_FAIL)
                        cands = text.splitlines()
                    for c in cands:
                        names.append(c)
                        _scan(gfolder, c, found)
            continue
        if sub == "commit":
            views = [["diff", "--cached", "--no-color", "-U0"]]
            listings = [["diff", "--cached", "--name-only", "--diff-filter=AM"]]
            # -a · -i · -o · 경로를 붙인 저장은 아직 올리지 않은 고친 파일도 저장하므로 작업 트리도 본다. 같은 명령에 add 가 있으면 올릴 것을 모두 본다
            if adding or _paths(args) or any(x == "--all" or x in PATH_OPTS or (x.startswith("-") and not x.startswith("--") and "a" in x) for x in args):
                views.append(["diff", "--no-color", "-U0"])
                listings.append(["diff", "--name-only", "--diff-filter=AM"])
        else:  # push: 지금 가지뿐 아니라 내보내지 않은 모든 로컬 가지의 저장을 본다
            if not _git(gfolder, "rev-parse", "--verify", "HEAD")[0]:
                continue  # 저장이 하나도 없으면 내보낼 것도 없다
            views = [["log", "-p", "--no-color", "-U0", "--format=", "--branches", "--not", "--remotes"]]
            listings = [["log", "--name-only", "--format=", "--diff-filter=AM", "--branches", "--not", "--remotes"]]
        outs = []
        for v in views + listings:
            ok, text = _git(gfolder, *v)
            if not ok:
                return "deny", _stop(GIT_FAIL)
            outs.append(text)
        for path, num, line in _added("\n".join(outs[:len(views)])):
            kind = _secret_kind(line)
            if kind:
                found.append(f"{path} {num}번째 줄({kind})")
        names.extend(n for text in outs[len(views):] for n in text.splitlines() if n)
        if sub == "commit" and adding:  # 새 파일(아직 git 이 모르는 파일 · .gitignore 에 든 것은 빼고)은 diff 에 없으므로 내용을 직접 읽는다
            ok, text = _git(gfolder, "ls-files", "--others", "--exclude-standard")
            if not ok:
                return "deny", _stop(GIT_FAIL)
            for path in text.splitlines():
                names.append(path)
                _scan(gfolder, path, found)
    for path in dict.fromkeys(names):
        name = path.rsplit("/", 1)[-1].lower()
        if SECRET_NAME.search(name) and not name.endswith(EXAMPLE_SUFFIX):
            found.append(f"{path}(비밀값을 담는 이름의 파일)")
    found = list(dict.fromkeys(found))
    if not found:
        return "allow", ""
    shown = " · ".join(f"「{x}」" for x in found[:5]) + (f" 외 {len(found) - 5}곳" if len(found) > 5 else "")
    what = f"무슨 일: 저장(커밋)하거나 내보내려(push) 하는 변경에 비밀값으로 보이는 것이 있습니다: {shown}. 비밀값 자체는 여기에 보이지 않습니다."
    released, note = release(project, "command", command, "비밀값")
    if released:
        return "ask", (f"탈출구로 이 명령을 한 번 풉니다. {what}\n"
                       f"까닭: {note}(unblock_log.jsonl 에 남겼습니다). 올릴 변경에 실제 비밀값이 있으면 거절해 주십시오.")
    return "deny", ("이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n" + what + "\n"
                    "까닭: 비밀값(비밀번호 · 열쇠)이 저장소에 들어가거나 바깥으로 나가면 다른 사람이 쓸 수 있고, 한 번 나가면 되돌리기 어렵습니다.\n"
                    + (f"{note}\n" if note else "") +
                    "사용자가 하실 일: 비밀값이 맞으면 AI 에게 그 값을 저장소에서 빼 달라고 말씀해 주십시오. "
                    "비밀값이 아닌데 잘못 막혔다면 그렇다고 말씀해 주십시오. 원하지 않으시면 아무 말씀도 하지 않으셔도 됩니다.\n"
                    "AI 가 할 일: 비밀값이면 그 값을 환경 변수나 .gitignore 에 든 파일로 옮기고 올릴 변경에서 뺀 뒤 다시 실행합니다. "
                    "이미 저장된 비밀값이면 그 저장을 고치고, 값이 바깥에 나갔을 수 있으면 사용자께 그 열쇠를 바꾸시라고 알립니다. "
                    "잘못 막힌 것이면 그 말씀을 날짜와 함께 프로젝트 폴더의 unblock.json 에 "
                    '{"command": "<이 명령 그대로>", "reason": "<말씀>"} 꼴로 적은 뒤 다시 실행합니다. '
                    "그러면 이 명령만 실행 바로 전에 한 번 더 여쭙고, 까닭이 unblock_log.jsonl 에 남습니다.")


# 비밀값 파일 읽기 막기(T2-B112 REQ-S3-04 · 06): 막는 것 = 내용이 AI 에게 나오거나, 비밀값 이름이 아닌 곳으로 옮겨 가는 읽기(D1 리뷰 1차 상-2 · 중-2 · 중-3 · 하-4)
# 이름만 쓰고 내용을 내보내지 않는 명령: 출력 · 찾기 · 존재 확인 · 만들기 · 지우기(지우기 막기가 따로 봄) · 권한 바꾸기 · 파일에 덧붙이기/쓰기
NAME_ONLY = {"echo", "printf", "ls", "dir", "test", "test-path", "mkdir",
             "rm", "del", "erase", "rmdir", "rd", "remove-item", "ri",
             "touch", "new-item", "ni",
             "chmod", "chown", "chgrp", "icacls", "attrib", "takeown",
             "add-content", "ac", "set-content", "sc", "out-file"}
COPY_MOVE = {"cp", "copy", "mv", "move", "ren", "rename", "copy-item", "cpi", "move-item", "mi", "rename-item", "rni"}
# 내용을 출력하는 읽기: 이 명령의 파일 낱말에는 이름뿐 아니라 내용 검사(비밀값 꼴)도 건다. 스크립트를 실행하는 명령(python · node · pytest · bash 등)은 여기에 없다
READERS = {"cat", "type", "more", "less", "head", "tail", "get-content", "gc", "sed", "awk", "gawk", "grep", "egrep", "fgrep", "rg",
           "findstr", "select-string", "sls", "strings", "xxd", "od", "base64", "nl", "tac"}
SAFE_GIT = {"status", "check-ignore", "ls-files", "rm"}
SAVE_GIT = {"add", "commit", "push"}  # 저장 막기(decide)가 본다 → 읽기 판정에서는 빼되 -F 의 파일(메시지로 저장됨)만 본다
GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree"}
PATCH_LONG = ("--patch", "--cc", "--unified", "--word-diff", "--color-words")  # git log 가 파일 내용을 보이게 하는 긴 깃발의 앞부분(`--unified=<n>` 포함)
PATCH_SHORT = "pucUL"  # 짧은 깃발 글자: -p · -u · -c · -U<n> · -L<범위>:<파일>
LINK_TYPES = {"hardlink", "symboliclink", "junction"}  # New-Item 이 다른 파일을 가리키는 이름을 만드는 종류(이름을 바꿔 읽는 길)
DOCKER_VALUE_OPTS = {"--env-file", "--file", "-f", "--project-name", "-p", "--profile", "--project-directory", "--context", "-c", "-H", "--host",
                     "--config", "--log-level", "-l", "--parallel", "--ansi", "--progress"}  # 하위 명령 앞에서 값을 받는 옵션
DOCKER_ENV_OK = {"up", "down", "build", "start", "stop", "restart", "pull", "ps"}  # --env-file 을 컨테이너 환경으로만 넘기고 값을 보이지 않는 하위 명령
KEY_OPT_COMMANDS = {"ssh", "scp", "sftp"}  # -i <열쇠 파일> 은 열쇠를 쓰는 것이지 읽어 보이는 것이 아니다
OWN_ARGS = NAME_ONLY | COPY_MOVE | KEY_OPT_COMMANDS | {"git", "docker", "docker-compose"}  # 낱말을 아래에서 직접 가르는 바깥 명령
WORD_SPLIT = re.compile(r"""[\s'"`(),;=<>|&$]+""")  # 낱말을 따옴표 · 괄호 · 쉼표 같은 기호로 다시 쪼갠 조각마다 이름을 본다
WILD = re.compile(r"[*?\[]")  # 와일드카드가 든 낱말은 그 폴더의 실제 파일과 맞춰 본다
SCAN_CAP = 200  # 와일드카드가 맞춘 파일 가운데 내용을 들여다보는 최대 개수(이름은 모두 본다)
WALK_CAP = 20000  # 폴더를 훑어 비밀값 이름의 파일을 찾을 때 보는 파일 최대 개수
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
PROBES = (".env", ".env.local", "a.pem", "a.key", "id_rsa", "a-adminsdk-b.json", "a.p12", "a.pfx", "credentials.json")  # 훑기가 한도에 걸렸을 때 glob 글자가 맞을 수 있는 비밀값 이름
# 폴더를 통째로 훑는 읽기(grep -r · rg · findstr /s · 재귀 목록을 읽는 명령으로 넘기기)의 옵션: 값을 받는 옵션은 다음 낱말이 경로가 아니다
GREP_VALUE_OPTS = {"-e", "-f", "-m", "-A", "-B", "-C", "-d", "-D", "--include", "--exclude", "--exclude-dir", "--exclude-from", "--file", "--regexp",
                   "--max-count", "--context", "--after-context", "--before-context", "--directories", "--devices", "--label"}
RG_VALUE_OPTS = {"-e", "--regexp", "-f", "--file", "-g", "--glob", "--iglob", "-t", "--type", "-T", "--type-not", "-m", "--max-count", "-A", "-B", "-C",
                 "--context", "--after-context", "--before-context", "-j", "--threads", "-d", "--max-depth", "-M", "--max-columns", "-E", "--encoding",
                 "--sort", "--sortr", "-r", "--replace", "--pre", "--type-add", "--ignore-file", "--color", "--colors"}
LISTERS = {"get-childitem", "gci", "dir", "ls"}  # 목록을 내는 명령(그 결과를 읽는 명령이 뒤에서 받으면 그 폴더를 읽는 것 · 재귀 깃발이 있으면 아래 전체)
# 파이프로 받은 글을 읽는 명령(파이프로 받은 낱말을 파일로 열거나 글로 보임): grep 류는 받은 글을 거르기만 하므로 xargs 가 목록을 넘길 때만 읽는 것으로 본다
FILTERS = {"grep", "egrep", "fgrep", "rg", "findstr"}
RUNNERS = {"bash", "sh", "zsh", "dash", "ksh", "pwsh", "powershell", "cmd", "iex", "invoke-expression", "eval",
           "python", "python3", "py", "node", "perl", "ruby"}  # 파이프로 받은 글을 명령으로 실행하는 셸 · 실행기
PATTERN_FIRST = {"sed", "awk", "gawk", "select-string", "sls", "grep", "egrep", "fgrep", "rg", "findstr"}  # 첫 낱말이 파일이 아니라 찾을 글 · 스크립트인 명령
OWN_VALUE_OPTS = {"head": {"-n", "-c"}, "tail": {"-n", "-c"}, "sed": {"-e", "-f"}, "awk": {"-f", "-F", "-v"}, "gawk": {"-f", "-F", "-v"},
                  "get-content": {"-tail", "-totalcount", "-head", "-first", "-last", "-skip", "-encoding", "-delimiter", "-readcount"},
                  "select-string": {"-pattern", "-encoding", "-context"}}
OWN_VALUE_OPTS["gc"], OWN_VALUE_OPTS["sls"] = OWN_VALUE_OPTS["get-content"], OWN_VALUE_OPTS["select-string"]
PATTERN_OPTS = {"-e", "-f", "-pattern", "-regexp"}  # 찾을 글 · 스크립트를 옵션으로 받으면 첫 낱말도 파일이다
# git 의 저장 메시지(-m · --message)는 경로가 아니라 글이다 → 낱말 검사에서 뺀다. 값에 $ · 백틱이 있으면 셸이 실행할 수 있으므로 빼지 않는다
GIT_SEGMENT = re.compile(r"""\bgit\b(?:[^;&|\n"']|"[^"]*"|'[^']*')*""")
MESSAGE_OPT = re.compile(r"""(\s(?:-[A-Za-z]*m|--message)(?:\s+|=))("[^"$`]*"|'[^']*'|[^\s"'$`]+)""")
MESSAGE_SUBS = re.compile(r"\b(?:commit|tag|merge)\b")


def _without_messages(command):
    """git commit · tag · merge 의 저장 메시지 값을 지운 명령 글(읽기 판정용)."""
    def strip(m):
        seg = m.group(0)
        return MESSAGE_OPT.sub(r"\1MSG", seg) if MESSAGE_SUBS.search(seg) else seg
    return GIT_SEGMENT.sub(strip, command)


def _secret_name(path):
    """경로(또는 낱말)의 파일 이름이 비밀값을 담는 이름인가(예시 파일은 뺌)."""
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return bool(SECRET_NAME.search(name)) and not name.endswith(EXAMPLE_SUFFIX)


def _full(base, text):
    """가리키는 글 → 실제 경로(base 기준 · ~ 와 Git Bash 드라이브 경로를 풂)."""
    return os.path.normpath(os.path.join(base, _native(os.path.expanduser(text))))


def _verdict(found, project, key, value, what, narrow=False):
    """찾은 것 → (결정, 글). 탈출구(unblock.json 의 key 칸 = value)가 까닭과 함께 있으면 한 번 허락 창으로 푼다.
    narrow(폴더 · glob 으로 찾는 도구): 허락보다 먼저, 비밀값 파일을 뺀 범위로 다시 찾으면 허락 없이 된다고 알린다. 탈출구에 적을 값은 도구에 적힌 값 그대로 보인다."""
    if not found:
        return "allow", ""
    shown = " · ".join(f"「{x}」" for x in found[:5]) + (f" 외 {len(found) - 5}곳" if len(found) > 5 else "")
    thing = f"무슨 일: {what}에 비밀값으로 보이는 것이 있습니다: {shown}. 비밀값 자체는 여기에 보이지 않습니다."
    released, note = release(project, key, value, "비밀값 읽기")
    if released:
        return "ask", (f"탈출구로 이 것을 한 번 풉니다. {thing}\n"
                       f"까닭: {note}(unblock_log.jsonl 에 남겼습니다). 비밀값이 드러날 것 같으면 거절해 주십시오.")
    if key == "read":  # 탈출구에 적을 값은 도구에 적힌 값 그대로(JSON 글자로)
        unblock = '{"read": ' + json.dumps(value, ensure_ascii=False) + ', "reason": "<말씀 · 날짜>"}'
    else:
        unblock = '{"command": "<이 명령 그대로>", "reason": "<말씀 · 날짜>"}'
    if narrow:
        todo = ("사용자가 하실 일: 지금은 하실 일이 없습니다. AI 가 비밀값 파일을 뺀 범위로 다시 찾으면 허락 없이 됩니다. "
                "비밀값 파일 안까지 꼭 찾아야 하면 무엇을 확인하려는지와 함께 허락해 주십시오.\n"
                "AI 가 할 일: 먼저 허락 없이 되는 길로 다시 찾습니다. Grep 의 glob 칸(예: \"*.py\") · type 칸 · path 칸을 비밀값 파일이 없는 곳으로 좁힙니다. "
                "그래도 비밀값 파일 안을 꼭 찾아야 하면 사용자께 까닭을 말씀드려 허락을 받은 뒤 unblock.json 에 "
                f"{unblock} 꼴로 적고 다시 실행합니다.")
    else:
        todo = ("사용자가 하실 일: 이 파일을 꼭 읽어야 하면 무엇을 확인하려는지와 함께 허락해 주십시오. 필요 없으시면 아무 말씀도 하지 않으셔도 됩니다.\n"
                "AI 가 할 일: 비밀값 파일을 읽지 않습니다. 꼭 필요하면 사용자께 까닭을 말씀드려 허락을 받은 뒤 unblock.json 에 "
                f"{unblock} 꼴로 적고 다시 실행합니다.")
    return "deny", (("이 읽기만" if key == "read" else "이 명령만") + " 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n" + thing + "\n"
                    "까닭: 비밀값이 대화 기록에 들어가면 다른 사람이 쓸 수 있고, 한 번 들어가면 되돌리기 어렵습니다.\n"
                    + (f"{note}\n" if note else "") + todo)


def _targets(base, text):
    """낱말 → 가리키는 실제 경로 목록. 와일드카드(* ? [)가 있으면 그 폴더의 실제 파일 가운데 맞는 것(폴더 쪽 ** 도 풂)."""
    full = _full(base, text)
    if not WILD.search(text):
        return [full]
    text = _native(os.path.expanduser(text)).replace("\\", "/")
    head, sep, pattern = text.rpartition("/")
    if not sep:
        head = "."
    folders = glob.iglob(os.path.join(glob.escape(base), head), recursive=True) if WILD.search(head) else [os.path.join(base, head or "/")]
    out = []
    for folder in itertools.islice(folders, 100):
        try:
            out.extend(os.path.join(folder, n) for n in os.listdir(folder) if fnmatch.fnmatch(n, pattern))
        except OSError as _err:
            error_log.note_broken("secret_guard:_targets", _err)
            continue  # 폴더가 아니거나 열 수 없음
    return out


def _check_path(full, found, content=True):
    """실제 경로 하나: 이름이 비밀값 꼴이거나, 바로가기가 가리키는 실제 파일의 이름이 비밀값 꼴이면 found 에 더한다. content 가 참이면 내용에 비밀값 꼴이 있는 것도 더한다
    (내용 검사는 내용을 AI 에게 출력하는 읽기에만 건다 · 스크립트를 실행하는 명령의 인자에는 걸지 않는다)."""
    # shortcut: 네트워크 경로(`//host/…` · `\\server\…`)는 이름만 보고 실제 위치 · 내용은 보지 않는다 — 실제 위치를 풀면 윈도가 네트워크에서 그 컴퓨터를 찾느라 한 번에 2.7초씩 멈췄다(2026-11-22 실측 · 훅 시간 제한의 원인), 고칠 때 = 네트워크 공유의 비밀값 파일을 바로가기로 읽는 일이 실제로 나올 때
    if full.startswith(("//", "\\\\")):
        if _secret_name(full):
            found.append(f"{os.path.basename(full)}(비밀값을 담는 이름의 파일)")
        return
    try:
        real = os.path.realpath(full)
    except OSError as _err:
        error_log.note_broken("secret_guard:_check_path", _err)
        real = full  # `s3://b/a.txt` · `//host/a.txt` 같은 낱말은 Windows 에서 네트워크 경로로 읽혀 실제 경로를 풀다 오류가 난다(WinError 64 등): 바로가기를 따라가지 못하니 적힌 이름으로만 본다(훅 전체가 고장으로 막히지 않게 · 2026-11-18 실측)
    if _secret_name(full):
        found.append(f"{os.path.basename(full)}(비밀값을 담는 이름의 파일)")
    elif _secret_name(real):
        found.append(f"{os.path.basename(full)}(비밀값을 담는 이름의 파일을 가리키는 바로가기)")
    elif content:
        _scan(os.path.dirname(full), os.path.basename(full), found)


def _expand_braces(text):
    """glob 글의 {a,b} 를 풀어 갈래마다 한 글로(중첩 포함)."""
    m = re.search(r"\{([^{}]*)\}", text)
    if not m:
        return [text]
    return [x for alt in m.group(1).split(",") for x in _expand_braces(text[:m.start()] + alt + text[m.end():])]


def _tree_secret_files(root, alts, probe=True):
    """root 아래에서 alts(glob 글 목록) 가운데 하나에 맞는 비밀값 이름의 파일. 훑기가 파일 수 한도에 걸리면, probe 일 때는 glob 글자가 비밀값 이름에 맞을 수 있는지로 보고
    probe 가 아니면(필터 없는 폴더 훑기) 한도 밖은 보지 않고 지나간다."""
    found, seen = [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            seen += 1
            if seen > WALK_CAP:
                break
            if not _secret_name(fn):
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), root).replace("\\", "/")
            for alt in alts:
                alt = re.sub(r"^(\./|\*\*/)+", "", alt)
                if fnmatch.fnmatch(rel if "/" in alt else fn, alt):
                    found.append(f"{rel}(비밀값을 담는 이름의 파일)")
                    break
        if seen > WALK_CAP:
            if probe:
                for alt in alts:
                    last = alt.replace("\\", "/").rsplit("/", 1)[-1]
                    if any(fnmatch.fnmatch(p, last) for p in PROBES):
                        found.append(f"{alt}(비밀값 이름에 맞을 수 있는 glob)")
            break
    return found


def _glob_secret_files(root, glob_text):
    """Grep 의 glob 칸 → root 아래에서 그 glob 에 맞는 비밀값 이름의 파일."""
    return _tree_secret_files(root, [a for g in glob_text.split() for a in _expand_braces(g) if a and not a.startswith("!")])


def _folder_secret_files(root, patterns=None):
    """폴더를 통째로 훑는 읽기가 root 아래에서 읽게 되는 비밀값 이름의 파일. patterns(글 목록)가 있으면 그 glob 에 맞는 것만(제외 글 `!…` 만 있으면 필터 없음으로 봄)."""
    positive = [p for p in (patterns or []) if p and not p.startswith("!")]
    if positive:
        return _glob_secret_files(root, " ".join(positive))
    return _tree_secret_files(root, ["*"], probe=False)


# shortcut: Grep 의 glob 칸은 아래 폴더를 2만 파일까지만 훑고 넘으면 glob 글자가 비밀값 이름에 맞을 수 있으면 막음(*.json 같은 넓은 glob 이 잘못 막힘) · glob 없이 폴더를 통째로 찾을 때는 이름 꼴의 파일만 보고(내용은 보지 않음) 2만 파일을 넘으면 그 밖은 보지 않음 · Grep 의 type 칸은 「그 확장자로 끝나는 이름」만 거른다(ripgrep 의 type 표를 따르지 않음) · 프로그램이 실행 중에 만든 파일 이름은 못 봄 · 이름 목록 밖(.npmrc · .netrc · secrets.json · .aws/credentials)은 못 봄, 까닭 = 폴더 훑기는 이름만 봐야 빠르고 이름 목록은 설정 파일이 아니라 꼴로 정한 것이다, 다시 볼 조건 = 목록 밖 비밀 파일을 AI 가 읽은 일이 실제로 나올 때
def decide_read(path, project, cwd=None):
    """읽기 도구(Read · Grep)가 가리키는 경로 → (결정, 글). 비밀값 이름의 파일(바로가기가 가리키는 실제 파일 포함)이거나 내용에 비밀값 꼴이 있으면 막는다."""
    if not isinstance(path, str) or not path.strip():
        return "allow", ""
    found = []
    _check_path(_full(cwd or project, path), found)
    return _verdict(found, project, "read", path, "파일 읽기")


def decide_grep(path, glob_text, project, cwd=None, type_text=None):
    """Grep 도구 → (결정, 글). path 는 파일 읽기와 같이 보고, 찾는 곳(path · 없으면 지금 폴더)이 폴더이면 그 아래에서 비밀값 이름의 파일을 본다 —
    glob 칸이 있으면 glob 에 맞는 것만, 없으면 모두(type 칸이 있으면 그 확장자의 이름만)."""
    decision, reason = decide_read(path, project, cwd)
    if decision != "allow":
        return decision, reason
    root = _full(cwd or project, path) if isinstance(path, str) and path.strip() else (cwd or project)
    if not os.path.isdir(root):
        return "allow", ""
    if isinstance(glob_text, str) and glob_text.strip():
        return _verdict(list(dict.fromkeys(_glob_secret_files(root, glob_text))), project, "read", glob_text, "파일 찾기", narrow=True)
    if isinstance(type_text, str) and type_text.strip():
        found = _tree_secret_files(root, ["*." + type_text.strip().lstrip(".")], probe=False)
    else:
        found = _folder_secret_files(root)
    shown = path if isinstance(path, str) and path.strip() else root  # 탈출구 값 = 도구에 적힌 값(path 칸이 비면 찾은 폴더)
    return _verdict(list(dict.fromkeys(found)), project, "read", shown, "폴더 통째로 찾기", narrow=True)


def _option_values(words, names, fold=False):
    """words 에서 names 옵션의 값 목록(`-g X` · `--glob X` · `--glob=X` 꼴). fold 면 옵션 이름의 대소문자를 가리지 않는다(PowerShell)."""
    out = []
    for k, w in enumerate(words):
        key = w.lower() if fold else w
        if key in names and k + 1 < len(words):
            out.append(words[k + 1])
        elif "=" in key and key.split("=", 1)[0] in names:
            out.append(w.split("=", 1)[1])
    return out


def _positional(words, value_opts, fold=False):
    """옵션과 옵션 값을 뺀 낱말(앞에서부터). fold 면 옵션 이름의 대소문자를 가리지 않는다(PowerShell)."""
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
        elif w.startswith("-") and len(w) > 1:
            skip = (w.lower() if fold else w) in value_opts
        else:
            out.append(w)
    return out


def _dirs(base, texts):
    """경로 글 목록 → 실제로 폴더인 것(와일드카드는 맞은 것 가운데)."""
    return [full for t in texts for full in _targets(base, t) if os.path.isdir(full)]


def _downstream(cmds, idx, names):
    """idx 번째 명령의 출력을 파이프로 받는 뒤의 명령들 가운데 names 에 드는 것이 있는가."""
    j = idx + 1
    while j < len(cmds) and cmds[j]["fed"]:
        if cmds[j]["name"] in names:
            return True
        j += 1
    return False


def _tree_reads(c, cmds, idx, base, has_xargs=False):
    """이 명령이 폴더를 통째로 읽는가 → [(훑을 폴더, 이름 필터 글 목록)]. grep -r · rg · findstr /s · find 의 목록을 뒤의 읽는 명령이 받는 꼴(Get-ChildItem 의 목록은 _fed_reads 가 본다)."""
    name, words = c["name"], c["words"][1:]
    if name in ("grep", "egrep", "fgrep"):
        recursive = any(w in ("--recursive", "--dereference-recursive") or (w.startswith("-") and not w.startswith("--") and ("r" in w[1:] or "R" in w[1:]))
                        for w in words)
        if not recursive:
            return []
        pos = _positional(words, GREP_VALUE_OPTS)
        paths = pos if _option_values(words, {"-e", "-f", "--regexp", "--file"}) else pos[1:]
        return [(d, _option_values(words, {"--include"})) for d in (_dirs(base, paths) if paths else [base])]
    if name == "rg":
        if "--files" in words:
            return []
        pos = _positional(words, RG_VALUE_OPTS)
        paths = pos if _option_values(words, {"-e", "-f", "--regexp", "--file"}) else pos[1:]
        globs = _option_values(words, {"-g", "--glob", "--iglob"}) + [w[2:] for w in words if w.startswith("-g") and len(w) > 2 and not w.startswith("--")]
        return [(d, globs) for d in (_dirs(base, paths) if paths else [base])]
    if name == "findstr":
        switches = [w.lower() for w in words if re.match(r"^/[A-Za-z](:.*)?$", w)]
        if "/s" not in switches:
            return []
        pos = [w for w in words if not re.match(r"^/[A-Za-z](:.*)?$", w)]
        specs = pos if any(s.startswith(("/c:", "/g:")) for s in switches) else pos[1:]
        out = []
        for spec in specs:
            full = _full(base, spec)
            if WILD.search(os.path.basename(spec.replace("\\", "/"))):
                out.append((os.path.dirname(full), [os.path.basename(full)]))
            elif os.path.isdir(full):
                out.append((full, []))
        return out
    if name == "find":
        starts = list(itertools.takewhile(lambda w: not w.startswith(("-", "!", "(")), words))
        roots, filters = _dirs(base, starts or ["."]), _option_values(words, {"-name", "-iname"})
        low = [w.lower() for w in words]
        reads = any(x in ("-exec", "-execdir", "-ok") and k + 1 < len(words) and name_of(words[k + 1]) in READERS for k, x in enumerate(low))
        reads = reads or (has_xargs and _downstream(cmds, idx, READERS))  # find 의 이름 목록을 xargs 가 읽는 명령에 넘김
        return [(r, filters) for r in roots] if reads else []
    return []


def _own_files(c):
    """파이프로 받는 읽기 명령이 자기 파일 인자를 갖는가(옵션과 옵션 값을 뺀 낱말 · 찾을 글을 받는 명령은 첫 낱말도 뺌)."""
    name, words = c["name"], c["words"][1:]
    fold = name in ("get-content", "gc", "select-string", "sls")
    pos = [w for w in _positional(words, OWN_VALUE_OPTS.get(name, set()), fold=fold)
           if "{}" not in w and "$_" not in w and "%_" not in w and w not in ("{", "}")]  # xargs 의 {} · ForEach-Object 의 $_ 는 앞 명령이 넘겨주는 낱말이다
    if name in PATTERN_FIRST and not any(w.lower() in PATTERN_OPTS for w in words):
        pos = pos[1:]
    return bool(pos)


def _takes_stream(c):
    """이 명령이 파이프(또는 괄호 속)로 받은 글을 읽거나 실행하는가: 셸 · 실행기, 받은 낱말을 파일로 여는 읽기 명령(자기 파일 인자가 없을 때만)."""
    name = c["name"]
    if name in RUNNERS:
        return not any(not w.startswith("-") or w.lower() in ("-c", "-e", "-m", "-command") for w in c["words"][1:])
    if name in READERS and (c.get("feeder") or name not in FILTERS):
        return not _own_files(c)
    return False


def _fed_reader(cmds, idx):
    """idx 번째 명령의 출력(파이프 뒤) 또는 결과(괄호 · 명령 치환 속)를 받아 읽거나 실행하는 명령 → 그 명령(없으면 None)."""
    j = idx + 1
    while j < len(cmds) and (cmds[j]["fed"] or "in" in cmds[j]):  # 따옴표 속 글에서 나온 명령은 파이프 사슬을 끊지 않는다
        if "in" not in cmds[j] and _takes_stream(cmds[j]):
            return cmds[j]
        j += 1
    outer = cmds[idx].get("wrapped_by")
    return outer if outer is not None and _takes_stream(outer) else None


def _listed_secret_files(c, base):
    """인자 없는 목록 명령이 내는 이름 가운데 비밀값 이름의 파일: 폴더 인자가 있으면 그 폴더, 없으면 지금 폴더, 재귀 깃발이 있으면 아래 전체(`git ls-files` 는 git 이 아는 파일)."""
    name, words = c["name"], c["words"][1:]
    if name == "git":
        ok, text = _git(base, "ls-files", "--", *[w for w in words if not w.startswith("-") and w.lower() != "ls-files"]) if _git_sub(c["words"]) == "ls-files" else (False, "")
        return [f"{n}(비밀값을 담는 이름의 파일)" for n in text.splitlines() if ok and _secret_name(n)]
    recursive = any(w == "-R" or w.lower() in ("-r", "/s") or (len(w) >= 3 and "-recurse".startswith(w.lower())) for w in words)
    operands = _option_values(words, {"-path", "-literalpath"}, fold=True) or _positional(words, {"-filter", "-include", "-exclude", "-depth", "-attributes"}, fold=True)
    filters = [x for v in _option_values(words, {"-include", "-filter"}, fold=True) for x in v.split(",")]
    out = []
    for root in (_dirs(base, operands) if operands else [base]):
        if recursive:
            out.extend(_folder_secret_files(root, filters))
        else:
            try:
                names = os.listdir(root)
            except (FileNotFoundError, NotADirectoryError):  # 이미 있음 · 없음은 정상 갈림길(고장 아님)
                continue  # 폴더가 없거나 폴더가 아니면 찾을 파일이 없다(FileNotFoundError · NotADirectoryError 만 건너뛴다)
            out.extend(f"{n}(비밀값을 담는 이름의 파일)" for n in names if _secret_name(n) and (not filters or any(fnmatch.fnmatch(n, f) for f in filters)))
    return out


def _fed_reads(cmds, idx, base, found):
    """파이프 · 괄호로 넘긴 글과 목록은 뒤 명령이 읽거나 실행하는 대상으로 본다: 앞 명령의 낱말(따옴표 속 글 포함)을 읽기 대상으로 보고, 목록 명령이면 그 폴더도 본다."""
    reader = _fed_reader(cmds, idx)
    if reader is None:
        return
    c = cmds[idx]
    _scan_words(c["words"][1:], base, found, reader["name"] in READERS)
    if c["name"] in LISTERS or (c["name"] == "git" and _git_sub(c["words"]) == "ls-files"):
        found.extend(_listed_secret_files(c, base))


def _shows_patch(words):
    """git log 낱말 가운데 파일 내용(패치)을 보이게 하는 깃발이 있는가(-p · --patch · -u · -U<n> · --unified[=<n>] · -L · -c · --cc · --word-diff …)."""
    return any(w.startswith(PATCH_LONG) or (w.startswith("-") and not w.startswith("--") and any(ch in PATCH_SHORT for ch in w[1:])) for w in words)


def _docker_sub(name, words):
    """docker · docker compose · docker-compose 낱말 목록 → 하위 명령(값을 받는 옵션의 값은 건너뜀)."""
    skip, compose = False, name == "docker-compose"
    for w in words[1:]:
        if skip:
            skip = False
        elif w.startswith("-"):
            skip = w in DOCKER_VALUE_OPTS
        elif name == "docker" and not compose and w.lower() == "compose":
            compose = True
        else:
            return w.lower()
    return ""


def _candidate_check(cand, base, found, content):
    """낱말 조각 하나 → 이름이 비밀값 꼴이면 그대로, 아니면 가리키는 실제 파일들을 본다."""
    if _secret_name(cand):
        found.append(f"{cand}(비밀값을 담는 이름의 파일)")
        return
    for k, full in enumerate(_targets(base, cand)):
        if k < SCAN_CAP:
            _check_path(full, found, content)
        elif _secret_name(full):  # 앞 200개 밖의 맞은 파일도 이름은 본다
            found.append(f"{os.path.basename(full)}(비밀값을 담는 이름의 파일)")


def _scan_words(words, base, found, content):
    for word in words:
        # 따옴표 · 백슬래시로 쪼갠 이름(`.e''nv` · 백슬래시를 낀 `.e` `\nv`)은 그것을 지운 글도 함께 본다(2회차 D16 REQ-S3-04)
        joined = re.sub(r"""['"`]""", "", word)
        for variant in dict.fromkeys((word, joined, joined.replace(chr(92), ""))):
            _scan_word(variant, base, found, content)


def _scan_word(word, base, found, content):
    for piece in WORD_SPLIT.split(word):
        if not piece:
            continue
        cands = [piece]
        colon = piece.find(":")
        if colon > 1 or (colon == 1 and not piece[0].isalpha()):  # git 의 「판:경로」 꼴(HEAD:.env · -L1,5:.env 의 5:.env) → 쌍점 뒤도 경로다(C: 같은 드라이브 글자는 뺌)
            cands.append(piece.rsplit(":", 1)[1])
        at = piece.rfind("@")
        if 0 <= at < len(piece) - 1:  # curl 의 파일 보내기 꼴(`-F 이름=@파일` · `-d @파일` · `-d@파일` · `이름@파일`) → `@` 뒤도 경로다(2회차 마감 리뷰 2 하-9)
            cands.append(piece[at + 1:])
        for cand in cands:
            _candidate_check(cand, base, found, content)


# 변수가 든 파일 이름(2회차 D16 REQ-S3-04): 읽기 명령의 파일 자리에 변수가 있으면 어떤 파일인지 알 수 없어 막는다. 같은 명령 안에서 글자 그대로 정한 변수(`F=README.md; cat $F`)만 값으로 바꿔 본다.
VAR_REF = re.compile(r"\$\{[A-Za-z_]\w*\}|\$[A-Za-z_]\w*|%[A-Za-z_]\w*%")
VAR_ASSIGN = re.compile(r"""(?:^|[;&|\n(])\s*(?:export\s+|set\s+)?([A-Za-z_]\w*)=("[^"$`]*"|'[^']*'|[^\s;&|"'`$]+)""")


def _assignments(command):
    return {m.group(1): m.group(2).strip("'\"") for m in VAR_ASSIGN.finditer(command)}


def _fill_vars(word, values):
    """word 안의 변수를 글자 그대로 정한 값으로 바꾼다(모르는 변수는 그대로 둠)."""
    return VAR_REF.sub(lambda m: values.get(m.group(0).strip("${}%"), m.group(0)), word)


def _reader_files(c):
    """읽기 명령의 파일 자리 낱말(옵션 · 옵션 값 · 찾을 글을 뺌)."""
    name, words = c["name"], c["words"][1:]
    fold = name in ("get-content", "gc", "select-string", "sls")
    pos = _positional(words, OWN_VALUE_OPTS.get(name, set()), fold=fold)
    if name in PATTERN_FIRST and not any(w.lower() in PATTERN_OPTS for w in words):
        pos = pos[1:]
    return pos


def _variable_names(c, values):
    """읽기 명령의 파일 자리에 끝내 풀리지 않는 변수가 든 낱말 → (값으로 바꾼 낱말 목록, 풀리지 않은 낱말 목록)."""
    filled, unresolved = [], []
    for w in _reader_files(c):
        v = _fill_vars(w, values)
        filled.append(v)
        if VAR_REF.search(v):
            unresolved.append(w)
    return filled, unresolved


def _copy_move(args, base, found):
    """복사 · 옮기기: 목적지가 비밀값 이름이면 비밀값이 비밀값 이름 안에 머무는 것이라 지나간다. 아니면 원본이 비밀값 파일(또는 비밀값 꼴이 든 파일)일 때 막는다."""
    src, dest, positional, k = [], None, [], 0
    while k < len(args):
        low = args[k].lower()
        if low in ("-path", "-literalpath") and k + 1 < len(args):
            src.append(args[k + 1])
            k += 1
        elif low in ("-destination", "-newname", "-t", "--target-directory") and k + 1 < len(args):
            dest = args[k + 1]
            k += 1
        elif low.startswith("--target-directory="):
            dest = args[k].split("=", 1)[1]
        elif not args[k].startswith("-") or len(args[k]) == 1:
            positional.append(args[k])
        k += 1
    if dest is None and src and positional:  # copy-item -Path 원본 목적지
        dest, positional = positional[0], positional[1:]
    elif dest is None and len(positional) >= 2:  # cp 원본… 목적지
        dest, positional = positional[-1], positional[:-1]
    src += positional
    if dest is not None and _secret_name(dest):
        return
    for s in src:
        _candidate_check(s, base, found, True)


def _git_sub(words):
    """git 낱말 목록 → 하위 명령(-C · -c 같은 값을 받는 옵션의 값은 건너뜀)."""
    skip = False
    for w in words[1:]:
        if skip:
            skip = False
        elif w in GIT_VALUE_OPTS:
            skip = True
        elif not w.startswith("-"):
            return w.lower()
    return ""


def _without_values(words, opts):
    """words 에서 opts 옵션(과 그 값 · `--opt=값` 꼴)을 뺀 목록."""
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
        elif w in opts:
            skip = True
        elif "=" in w and w.split("=", 1)[0] in opts:
            continue
        else:
            out.append(w)
    return out


# shortcut: 셸 문법 밖의 읽기(별칭 · 함수 · 변수로 바꾼 명령)와 1MB 넘는 파일의 가운데 부분(앞 · 뒤 50만 바이트는 봄)은 못 봄 · 낱말을 쪼개 본 것이라 이름에 없는 꼴은 못 잡음(따옴표 · 백슬래시로 쪼갠 이름과 읽기 명령의 파일 자리에 든 변수는 D16 에서 막게 됨 · 파일 자리가 아닌 곳의 변수 · 프로그램이 스스로 여는 .env · base64 로 감춘 명령은 못 봄) · 이름 목록 밖(.npmrc · .netrc · secrets.json · .aws/credentials)은 못 봄 · 상대 경로는 훅이 받은 작업 폴더 기준이라 같은 줄에서 cd 로 옮긴 뒤의 이름은 따라가지 않음 · 와일드카드는 그 폴더의 실제 파일과 맞춘 것만 봄(맞춘 파일 200개 넘으면 내용은 앞 200개만, bash 에서 * 가 안 맞추는 점 파일도 맞춰 봄) · 내용 검사는 내용을 출력하는 읽기 명령(READERS)과 복사의 원본에만 걸어, 그 밖의 명령이 비밀값 꼴이 든 평범한 이름의 파일을 읽어도 못 막음(list 밖 읽기 프로그램 · python -c) · 폴더를 통째로 훑는 읽기는 grep -r · rg · findstr /s · find 의 목록을 읽는 명령으로 넘기기만 알아보고 그 밖의 꼴(for 반복 · while read · 변수에 담아 넘기기)은 못 봄, 폴더 훑기는 비밀값 이름 꼴만 보며 2만 파일을 넘으면 그 밖은 보지 않음 · 파이프 · 괄호로 넘긴 글과 목록(_fed_reads)은 뒤 명령이 읽기 명령(grep 류는 xargs 가 넘길 때만) · 셸 · 실행기이고 자기 파일 인자가 없을 때만 앞 명령의 낱말을 읽기 대상으로 봄(`ls | head` 처럼 이름만 보이는 것도 비밀값 이름 파일이 폴더에 있으면 막음 · xargs -I 의 사용자 정한 자리표시자는 못 봄 · 두 단계 넘게 거친 목록은 못 봄) · 따옴표 속 명령 건너뛰기는 바깥 명령이 쓰기 대상 · 파일 이름만 받는 명령일 때만이고, echo · printf 는 명령 꼴(낱말 둘 이상)이면 건너뛰지 않아 `echo "add .env"` 같은 글도 막음 · 돌림 기호 `>` 는 바로 뒤 낱말 하나만 목적지로 빼고 나머지는 앞 명령의 인자로 봄 · docker 의 --env-file 예외는 up · down · build · start · stop · restart · pull · ps 뿐 · git log 는 패치 깃발(-p · -u · -U · -L · -c · --cc · --patch · --unified · --word-diff)이 없을 때만 예외 · git -F 의 값은 경로라 메시지로 빼지 않음 · 메시지 값에 $ · 백틱이 있으면 빼지 않음, 까닭 = 읽기 명령의 목록과 낱말 가르기만으로 셸 전체를 따라갈 수 없고 모르는 꼴을 모두 막으면 평범한 명령이 잘못 막힌다, 다시 볼 조건 = 목록 밖 읽기 길로 비밀값이 읽힌 일이나 평범한 명령이 잘못 막힌 일이 실제로 나올 때
QUOTE_JOIN = re.compile(r"""(?<=\S)['"]|['"](?=\S)""")  # 다른 글자에 붙은 따옴표(이름을 쪼개 쓴 `'.e'nv` · `.e""nv`)


def decide_shell_read(command, project, cwd=None):
    """셸 명령(Bash · PowerShell)이 비밀값 파일을 읽거나 가리키는지 → (결정, 글). 이름만 쓰는 명령은 지나가고, 나머지는 낱말마다 이름을 보며 내용을 출력하는 읽기는 내용도 본다.
    2회차 D16: 글자에 붙은 따옴표를 지운 글도 한 번 더 본다(`cat '.e'nv` 처럼 따옴표로 시작하는 낱말은 셸 낱말 가르기에서 둘로 갈라져 이름을 못 이음)."""
    base = cwd or project
    found = []
    for text in dict.fromkeys((command, QUOTE_JOIN.sub("", command))):
        found.extend(_shell_read_found(text, base, variables=text == command))  # 따옴표를 지운 글은 낱말 경계가 달라져 변수 검사는 원문에서만
    return _verdict(list(dict.fromkeys(found)), project, "command", command, "명령 실행")


def _shell_read_found(command, base, variables=True):
    found = []
    cmds = commands(_without_messages(command))
    values = _assignments(command)
    for idx, c in enumerate(cmds):
        name, words, sep = c["name"], c["words"], c.get("sep", "")
        if sep == ">":  # 돌림 기호 바로 뒤 낱말(내보내는 곳 파일 이름)이라 쓰기의 대상일 뿐이다 · 그 뒤 낱말은 shell_words 가 앞 명령의 인자로 옮겨 둠
            continue
        outer = c.get("in")
        # 따옴표 속 낱말(Add-Content .gitignore '.env')은 바깥 명령이 아래에서 직접 보고 실행하지 않으므로 명령처럼 한 번 더 보지 않는다.
        # 출력 명령(echo · printf)의 따옴표 속 글은 파이프로 셸에 갈 수 있어 명령 꼴(낱말 둘 이상)이면 건너뛰지 않는다
        if outer in OWN_ARGS and not (outer in ("echo", "printf") and len(words) > 1):
            continue
        _fed_reads(cmds, idx, base, found)  # 이 명령의 글 · 목록을 파이프 · 괄호로 받는 읽기 · 실행 명령이 있으면 이 명령의 낱말을 읽기 대상으로 본다
        for root, patterns in _tree_reads(c, cmds, idx, base, "xargs" in command.lower()):  # 폴더를 통째로 읽는 꼴
            found.extend(_folder_secret_files(root, patterns))
        if name in NAME_ONLY and not (name in ("new-item", "ni") and any(w.lower().rsplit(":", 1)[-1] in LINK_TYPES for w in words[1:])):
            continue  # 만들기도 하드링크 · 바로가기 · 정션이면 다른 파일을 가리키는 이름이 생기므로 낱말을 검사한다
        if name in COPY_MOVE:
            _copy_move(words[1:], base, found)
            continue
        if name == "git":
            sub = _git_sub(words)
            if sub in SAFE_GIT or (sub == "log" and not _shows_patch(words)):
                continue
            if sub in SAVE_GIT:  # 올리기 · 저장 · 내보내기는 저장 막기가 본다 · -F 의 파일은 메시지로 저장되므로 읽기로 본다
                for value in _option_values(words, {"-F", "--file"}):
                    _candidate_check(value, base, found, True)
                continue
        if name in KEY_OPT_COMMANDS:
            words = _without_values(words, {"-i"})
        elif name in ("docker", "docker-compose") and _docker_sub(name, words) in DOCKER_ENV_OK:
            words = _without_values(words, {"--env-file"})  # 환경 파일을 컨테이너에 넘기기만 하고 값을 보이지 않는 하위 명령만(run · exec · config · inspect 와 그 밖은 검사)
        if name in READERS and variables:  # 읽기 명령의 파일 자리에 변수가 있으면(`cat ".e$X"` · `for f in …; do cat "$f"; done`) 값으로 바꿔 보고, 풀리지 않으면 막는다
            _, unresolved = _variable_names(c, values)
            found.extend(f"{w}(읽을 파일 이름에 변수가 들어 있어 어떤 파일인지 알 수 없음 · 파일 이름을 글자 그대로 적어 다시 실행)" for w in unresolved)
            if values:
                words = [_fill_vars(w, values) for w in words]
        _scan_words(words, base, found, name in READERS or sep == "<")
    return found
