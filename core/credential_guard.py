"""결제 정보와 비밀번호는 AI 가 넣지 않고 사용자가 직접 넣는다(3회차 E5 T3-B011 REQ-H01-48 · 49 · 50 · 회차 끝 리뷰 1 상-3 · 하-2).

도구를 부르는 순간(adapters/claude-code/hook.py)에 본다. 막는 것:
- 입력 도구(form_input · computer 의 type 과 key 동작 · browser_type · browser_input · browser_fill_form 의 칸 목록 · 묶음 도구 browser_batch 안의 입력)로 값을 넣는데, 값이 카드 번호 꼴(13 ~ 19 자리 · 자릿수 검사와 카드사 머리 숫자 통과 ·
  공백 · 줄표 · 점으로 끊어도 봄 · 숫자 자료형도 글로 바꿔 봄 · 한 번 부름 안에서 1 ~ 4 자리씩 쪼갠 값은 어느 조각에서 시작하든 앞에서부터 이어 보아 앞부분이 카드 번호 꼴이면 봄)이거나, 칸 이름(요소)이 비밀번호 · 결제 칸이라고 알리거나, 요약이 비밀번호 · 카드 번호를 직접 말할 때(키 동작은 값이 카드 번호 꼴일 때만 봄).
- 스크립트 실행 도구(javascript_tool · browser_evaluate 류)의 코드가 카드 번호 꼴(끊김 없는 숫자 또는 네 자리씩 묶인 꼴)을 싣고 있을 때(쓰는 동작이 없어도), 또는 비밀번호 · 카드 칸에 값을 쓰는 동작(.value = · fill · type · 속성 설정자 호출 .set.call)이 있을 때.
- 셸 명령(Bash · PowerShell)에 카드 번호 꼴(끊김 없는 13 ~ 19 자리 또는 네 자리씩 묶인 꼴만 · 공백 · 점으로 이은 숫자 목록과 주소는 아님)이 실려 있거나(결제 낱말이 없어도), 글자 그대로의 비밀번호(낱말 경계로 정확히 password= · passwd= · passcode= · pass= 와 값, --password 값, sshpass -p 값, curl -u 이름:값, 주소의 이름:값@)가 실려 있을 때. pwd= · $변수= · 환경 변수($이름) · 변수 · 함수 호출 · 속성 읽기 값(password=args.password · getpass.getpass())과 검색 명령 토막(grep · git log · git grep)의 글은 지나가고, 표준입력으로 받는 꼴도 지나간다.
막는 글은 값을 되풀이하지 않고 막은 까닭을 한 줄로 밝히며, 사용자가 직접 넣게 하고 가입 방법을 순서대로 안내하게 한다. 사용자가 직접 하는 가입에는 따로 허락을 받는 단계를 두지 않고 「가입해 주시겠습니까?」 안내로 갈음한다(REQ-H01-50).
잘못 막기를 늘리지 않으려고 낱말만으로 막지 않는다 — 값의 꼴(카드 번호 · 글자 그대로의 비밀번호)이나 값을 쓰는 동작과 함께 볼 때만 막는다. 요약 글은 AI 가 쓰므로 가장 좁은 낱말(비밀번호 · 카드 번호)만 본다.
시험 = adapters/claude-code/test_round3_e5.py 의 CredentialB011 · adapters/claude-code/test_round3_flow.py 의 CredentialRoutes.
"""
import re

CARD = re.compile(r"(?<![\d])(?:\d[ .\-]?){12,18}\d(?![\d])")
CRED_WORDS = re.compile(r"비밀\s*번호|패스워드|암호(?!화)|password|passwd|passcode|card\s*(?:number|no)|카드\s*번호|cvc|cvv|보안\s*코드|유효\s*기간|expir|결제|계좌|account\s*number|\bpin\b|payment|billing", re.I)
SUMMARY_WORDS = re.compile(r"비밀\s*번호|패스워드|\bpassword\b|\bpasswd\b|passcode|카드\s*번호|card\s*number|\bcvc\b|\bcvv\b|보안\s*코드", re.I)
ELEMENT_KEYS = ("name", "element", "label", "selector", "placeholder", "id", "field", "type", "aria_label", "title", "description", "ref")  # 칸 자신을 가리키는 글
SUMMARY_KEYS = ("action_summary", "summary", "reason", "intent")  # AI 가 쓰는 요약
VALUE_KEYS = ("text", "value", "values", "input", "key")
LIST_KEYS = ("fields", "elements", "inputs")  # Playwright 꼴 browser_fill_form 의 칸 목록
SCRIPT_KEYS = ("text", "script", "code", "expression", "function", "source")
# 도구 이름: 마지막 마디(mcp__서버__이름 의 이름)를 낱말 경계로 본다 — 이름에 type 이 들었다고 입력 도구로 보지 않는다(set_content_type 등)
TYPING_NAME = re.compile(r"(?:^|_|-)(?:form_input|fill_form|fill|type|type_text|input|input_text|send_keys|press_key|set_value|press_sequentially|insert_text)$", re.I)
NOT_TYPING = re.compile(r"(?:content|mime|file|node|data|media|input|field|element|event|schema)_type$", re.I)
SCRIPT_NAME = re.compile(r"(?:^|_|-)(?:javascript(?:_tool)?|evaluate(?:_script)?|execute_script|execute_javascript|run_code|run_script|eval)$", re.I)
DOM_WRITE = re.compile(r"\.value\s*=(?!=)|setAttribute\(\s*['\"]value|\.fill\(|\.type\(|sendKeys|execCommand\(\s*['\"]insertText|keyboard\.(?:type|insertText)|\.pressSequentially\(|\.set\.call\(")
CRED_TARGET = re.compile(r"type\s*=\s*['\"]?password|password|passwd|cardnumber|card-number|card_number|cc-number|cc-csc|ccnum|cvc|cvv|security-?code|expir", re.I)
PLACEHOLDER = r"(?!\*+(?:\s|$|[\"'])|x{3,}(?:\s|$|[\"'])|your|<|\{|\$|%|\()"  # 자리표시자 · 변수 · 가림 표시는 비밀번호가 아니다
# 칸 이름은 낱말 경계로 정확히 password= · passwd= · passcode= · pass= 일 때만(pwd= 는 현재 폴더 변수 · $변수= · 점이 앞에 붙은 속성은 아님 · E6c 리뷰 2 중-2). 값이 변수 · 함수 호출 · 속성 읽기면 글자 그대로의 값이 아니라서 _shell_problem 이 뺀다
PASS_KEY = re.compile(r"(?i)(?<![\w$.\-])(?:--)?pass(?:word|wd|code)?=(?!\s)" + PLACEHOLDER + r"[^\s\"'&]{4,}")
SHELL_SECRETS = (PASS_KEY,
                 re.compile(r"(?i)--pass(?:word|wd)\s+(?!-)" + PLACEHOLDER + r"[^\s\"'&]{4,}"),
                 re.compile(r"(?i)\bsshpass\s+-p\s*" + PLACEHOLDER + r"[^\s\"'&]{4,}"),
                 # K17 REQ-H01-48: 환경 변수 이름이 붙은 비밀번호(DB_PASSWORD=값) · 깃발 뒤에 띄어 쓴 값(docker login -p 값 · sqlcmd -P 값) · htpasswd -b 이름 값
                 # 이름은 대문자만(셸 환경 변수의 관례) · 값에 괄호가 들면 코드의 대입(password=getpass.getpass())이라 보지 않는다(흐름 시험 E6c 리뷰 2 중-2 의 음성 대조)
                 re.compile(r"(?<![$.\-])\b[A-Z0-9_]*(?:PASSWORD|PASSWD|PASSCODE)\b=(?!\s)" + PLACEHOLDER + r"(?![^\s\"'&]*\()[^\s\"'&]{4,}"),
                 re.compile(r"(?i)\bdocker\s+login\b[^|;&\n]*\s-p\s+" + PLACEHOLDER + r"[^\s\"'&]{4,}"),
                 re.compile(r"\bsqlcmd\b[^|;&\n]*\s-P\s+" + PLACEHOLDER + r"[^\s\"'&]{4,}"),
                 re.compile(r"(?i)\bhtpasswd\b[^|;&\n]*\s-b\w*\s+\S+\s+" + PLACEHOLDER + r"[^\s\"'&]{4,}"),
                 re.compile(r"(?i)\b(?:curl|wget|http|https|xh)\b[^|;&\n]*?\s(?:-u|--user)\s+[^\s:\"']+:" + PLACEHOLDER + r"[^\s\"'&]{3,}"),
                 re.compile(r"://[^/\s:@\"']+:" + PLACEHOLDER + r"[^/\s@\"']{4,}@"))
# F09 REQ-H01-48: 이음 기호 하나로 갈리지 않는 두 꼴 — `mysql -pS3cretPw`(깃발에 붙여 쓴 값 · `-p` 만 있는 꼴은 묻는 꼴이라 지나감 · `--port` · `-P` 는 아님)와 `echo 값 | sudo -S`(표준입력으로 흘림)
PIPE_SECRETS = (re.compile(r"(?i:\bmysql(?:dump|admin|import)?\b)[^|;&\n]*\s-p" + PLACEHOLDER + r"[^\s\"'&\-][^\s\"'&]{2,}"),
                re.compile(r"(?i:\b(?:echo|printf)\b)\s+(?:-\w+\s+)*(?:'%s\\n'\s+|\"%s\\n\"\s+)?['\"]?" + PLACEHOLDER + r"[^\s|;&'\"]{3,}['\"]?\s*\|\s*(?:sudo|su)\b[^|;&\n]*\s(?:-S\b|--stdin\b)"))
SEARCH_ONLY = re.compile(r"^\s*(?:git\s+(?:log|grep)\b|(?:git\s+)?(?:grep|rg|egrep|fgrep|findstr|ack|ag|select-string)\b)", re.I)
SEGMENTS = re.compile(r"\|\||&&|[|;\n]")  # 명령 한 줄을 이음 기호로 나눈 토막(검색 토막만 비밀번호 낱말 검사에서 뺀다)
# 셸의 카드 번호는 끊김 없는 13 ~ 19 자리이거나 네 자리씩 묶인 꼴만 본다(공백 · 점으로 이은 숫자 목록 · 주소를 카드 번호로 읽지 않는다 · E6c 리뷰 2 중-2)
CARD_SHELL = re.compile(r"(?<![\w.\-])(?:\d{13,19}|\d{4}(?:[ -]\d{4}){2,3}(?:[ -]\d{1,3})?|\d{4}[ -]\d{6}[ -]\d{4,5})(?![\w.\-])")
SPECIAL = re.compile(r"[!@#$%^&*()+=?~\[\]{}<>|;:,]")  # 비밀번호에 흔한 기호(_ - . 은 이름 · 날짜 · 버전에도 흔해 뺀다)
NOT_SECRET_SHAPE = re.compile(r"(?i)^(?:[a-z][a-z0-9+.\-]*://\S*|www\.\S*|[^@\s]+@[^@\s]+\.[a-z]{2,}|\d{4}-\d{2}-\d{2}(?:[t ]\S*)?|[0-9a-f\-]{16,})$")  # 주소 · 메일 · 날짜 · 해시 · 식별자
ASK_NOTICE = ("할 일: AI 가 입력 칸에 비밀번호 꼴의 값을 넣으려 합니다.\n"
              "허락이 필요한 까닭: 칸의 이름은 알 수 없지만 넣는 값이 비밀번호처럼 생겼습니다(공백 없이 8자 이상에 대소문자 · 숫자 · 기호가 섞임). 결제 정보와 비밀번호는 AI 가 넣지 않고 사용자가 직접 넣습니다.\n"
              "달라지는 점: 허락하면 이 값이 화면의 칸에 실제로 입력됩니다(대화 · 기록에는 값을 적지 않습니다).\n"
              "안전 확인: 이 값이 어느 칸에 들어가는지는 확인하지 못했습니다.\n"
              "허락 여부: 비밀번호이거나 결제 정보면 허락하지 말고 사용자가 직접 넣어 주십시오. 비밀번호가 아닌 평범한 값이면 허락을 눌러 주십시오.")
NOTICE = ("결제 정보와 비밀번호는 AI 가 넣지 않고 사용자가 직접 넣습니다. 이 입력만 멈췄습니다(아직 입력된 것은 없습니다).\n"
          "AI 가 할 일: 이 입력을 하지 말고, 가입 방법을 순서대로 쉬운 말로 안내하십시오(어느 주소로 가서 무엇을 누르고 어느 칸에 무엇을 넣는지 한 걸음씩). "
          "사용자가 직접 가입하므로 따로 허락을 받는 단계는 두지 않고 「가입해 주시겠습니까?」 라는 안내로 갈음합니다. "
          "카드 번호 · 비밀번호 값은 대화 · 기록 · 명령에 적지 않습니다. 사용자가 직접 넣었다고 알려 주시면 그다음부터 이어서 합니다.")


def notice(why):
    """막는 글: 첫 줄 뒤에 무엇 때문에 막았는지 한 줄을 넣는다(E6c 리뷰 2 중-2). 값은 되풀이하지 않는다."""
    return NOTICE.replace("\n", f"\n막은 까닭: {why}\n", 1)


def luhn(digits):
    """자릿수 검사(카드 번호 꼴인가)."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def issuer_like(digits):
    """카드사 머리 숫자 꼴인가(3 · 4 · 5 · 6 으로 시작하거나 2221 ~ 2720) — 자릿수 검사만으로는 긴 일반 숫자도 10% 걸리므로 함께 본다."""
    return digits[0] in "3456" or "2221" <= digits[:4] <= "2720"


def has_card_number(text, strict=False):
    """글에 자릿수 검사와 카드사 머리 숫자를 통과하는 13 ~ 19 자리 숫자(공백 · 줄표 · 점으로 끊어도 됨)가 있는가. strict 면 끊김 없는 숫자나 네 자리씩 묶인 꼴만 본다(셸 · 스크립트 코드용)."""
    for m in (CARD_SHELL if strict else CARD).finditer(text or ""):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and issuer_like(digits) and luhn(digits):
            return True
    return False


def _text(value):
    """도구가 넘긴 값을 무엇이든 글로 바꾼다(숫자 자료형 · 목록 · 칸 묶음 포함) — 숫자 값이라고 지나가지 않게."""
    if isinstance(value, str):
        return value
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        return " ".join(_text(v) for v in value)
    if isinstance(value, dict):
        return " ".join(_text(v) for v in value.values())
    return str(value)


def _short(name):
    return str(name or "").split("__")[-1]


def _is_typing(name, fields):
    short = _short(name)
    if short.lower() == "computer":
        return fields.get("action") in ("type", "key")  # key 동작의 글도 값으로 본다(숫자를 한 글자씩 보내는 길 · E6c 리뷰 2 중-3)
    return bool(TYPING_NAME.search(short)) and not NOT_TYPING.search(short)


def _calls(tool, tool_input):
    """(도구 이름, 입력 칸 사전)을 낸다 — 묶음 도구(actions 목록)는 안의 입력마다."""
    if not isinstance(tool_input, dict):
        return
    if isinstance(tool_input.get("actions"), list):
        for item in tool_input["actions"]:
            if isinstance(item, dict):
                yield from _calls(str(item.get("name") or ""), item.get("input"))
    else:
        yield tool or "", tool_input


def _items(fields):
    """한 번 부름의 입력 하나하나(칸 목록이 있으면 칸마다, 없으면 부름 자신)."""
    listed = [it for k in LIST_KEYS if isinstance(fields.get(k), list) for it in fields[k] if isinstance(it, dict)]
    return [{**{k: v for k, v in fields.items() if k not in LIST_KEYS}, **it} for it in listed] or [fields]


def _pieces_card(pieces):
    """쪼갠 숫자 조각을 앞에서부터 이어 보며 어느 앞부분이든 카드 번호 꼴이면 참(유효기간 · 보안 코드가 뒤에 붙어 19 자리를 넘어도 본다 · E6c 리뷰 2 중-3)."""
    for start in range(len(pieces)):
        joined = ""
        for piece in pieces[start:]:
            joined += piece
            if len(joined) > 19:
                break
            if len(joined) >= 13 and has_card_number(joined):
                return True
    return False


def _password_shaped(fields):
    """입력하는 값(키 동작 제외)이 비밀번호 꼴인가: 공백 없이 8 ~ 64 자 · 기호가 있고 대문자 · 소문자 · 숫자 가운데 둘 이상 · 주소 · 메일 · 날짜 · 해시 · 경로가 아님."""
    if fields.get("action") == "key":
        return False
    value = " ".join(_text(fields.get(k)) for k in ("text", "value") if fields.get(k) is not None).strip()
    if re.fullmatch(r"(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9]{8,64}", value) and not NOT_SECRET_SHAPE.match(value):  # K17 REQ-H01-48: 기호 없이 글자 · 숫자만 섞인 값(sunshine2024)도 비밀번호 꼴이다 — 허락 창은 평범한 값이면 풀 수 있다
        return True
    if not 8 <= len(value) <= 64 or re.search(r"[\s/\\]", value) or NOT_SECRET_SHAPE.match(value) or not SPECIAL.search(value):
        return False
    return sum(bool(re.search(p, value)) for p in ("[a-z]", "[A-Z]", r"\d")) >= 2


def _typed_problem(fields, pieces):
    """값을 넣는 입력 하나가 막을 것인가(막는 까닭 글 또는 빈 글). pieces = 이 부름 안에서 1 ~ 4 자리씩 쪼갠 숫자 값을 모으는 목록."""
    value = " ".join(_text(fields.get(k)) for k in VALUE_KEYS if fields.get(k) is not None).strip()
    if not value:
        return ""
    if has_card_number(value):
        return "입력하려는 값이 카드 번호 꼴입니다"
    if re.fullmatch(r"\d{1,4}", value):
        pieces.append(value)
    if fields.get("action") == "key":
        return ""  # 키 동작은 값이 카드 번호 꼴일 때만 본다(Enter 같은 키를 요약 낱말 때문에 막지 않는다)
    element = " ".join(_text(fields.get(k)) for k in ELEMENT_KEYS)
    summary = " ".join(_text(fields.get(k)) for k in SUMMARY_KEYS)
    return "비밀번호 · 결제 칸이라고 알리는 입력입니다" if (CRED_WORDS.search(element) or SUMMARY_WORDS.search(summary)) else ""


def _script_problem(fields):
    code = " ".join(_text(fields.get(k)) for k in SCRIPT_KEYS)
    if has_card_number(code, strict=True):  # 쓰기 동작이 없어도(fetch 본문 · 속성 설정자 호출) 카드 번호 꼴을 싣고 있으면 막는다
        return "스크립트 코드에 카드 번호 꼴의 숫자가 있습니다"
    return "스크립트가 비밀번호 · 결제 칸에 값을 쓰려 합니다" if DOM_WRITE.search(code) and CRED_TARGET.search(code) else ""


def _literal_pass(rx, segment):
    """토막 안에 글자 그대로의 값이 붙은 비밀번호 칸 대입이 있는가(변수 · 함수 호출 · 속성 읽기 값은 아님)."""
    for m in rx.finditer(segment):
        if rx is PASS_KEY:
            value = m.group(0).split("=", 1)[1].rstrip("),;]}")
            if "(" in value or re.fullmatch(r"[A-Za-z_]+(?:\.[A-Za-z_]+)+", value):
                continue
        return True
    return False


def _shell_problem(command):
    """셸 명령이 막을 것인가(막는 까닭 글 또는 빈 글)."""
    if has_card_number(command, strict=True):
        return "명령에 카드 번호 꼴의 숫자가 있습니다"
    if not SEARCH_ONLY.match(command) and any(rx.search(command) for rx in PIPE_SECRETS):
        return "명령에 글자 그대로의 비밀번호(깃발에 붙여 쓴 -p값 · echo 값 | sudo -S 같은 꼴)가 있습니다"
    for segment in SEGMENTS.split(command):
        if not SEARCH_ONLY.match(segment) and any(_literal_pass(rx, segment) for rx in SHELL_SECRETS):
            return "명령에 글자 그대로의 비밀번호(password=값 · --password 값 · -u 이름:값 같은 꼴)가 있습니다"
    return ""


# shortcut: 입력 도구 이름 · 칸 이름 · 값의 꼴 · 코드의 동작으로 알아본다(알리는 글 없이 비밀번호 칸에 평범한 값을 넣는 입력 · 호출을 나눠 따로 넣는 쪼갠 카드 번호(한 번 부름 안의 조각만 이어 봄) · 따옴표로 감싼 password="값" · 글자만으로 된 점 이은 비밀번호(abc.def)는 속성 읽기로 보고 지나감 · 이름이 아주 다른 새 입력 도구 · 계좌 번호 · 보안 코드처럼 값만 있는 입력 · 화면 글을 보고 누르는 클릭 뒤의 입력 · 파일에 적어 두고 읽게 하는 셸은 못 가림), 고칠 때 = 놓친 길이 실측될 때 꼴을 넓힌다(한계는 limits.md 에도 적는다)
def decide(tool, tool_input):
    """→ ("deny", 막는 글) 또는 ("allow", ""). 값은 글에 되풀이하지 않는다."""
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if isinstance(command, str):
        why = _shell_problem(command)
        return ("deny", notice(why)) if why else ("allow", "")
    pieces = []
    shaped = False
    for name, fields in _calls(tool, tool_input):
        if SCRIPT_NAME.search(_short(name)):
            why = _script_problem(fields)
            if why:
                return "deny", notice(why)
            continue
        if _is_typing(name, fields) or any(isinstance(fields.get(k), list) for k in LIST_KEYS):
            for item in _items(fields):
                why = _typed_problem(item, pieces)
                if why:
                    return "deny", notice(why)
                shaped = shaped or _password_shaped(item)
    if len(pieces) >= 3 and _pieces_card(pieces):
        return "deny", notice("여러 칸에 나눠 넣은 숫자를 이으면 카드 번호 꼴입니다")
    if shaped:  # G13b REQ-H01-48: 칸을 알리는 글이 없어도 값이 비밀번호 꼴이면 막지 않고 실행 직전 허락 창으로(평범한 값이면 풀 수 있게)
        return "ask", ASK_NOTICE
    return "allow", ""
