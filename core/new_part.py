"""4회차 F3b T4-B114 REQ-S3-09 · 10 — 새 부품(라이브러리 · 패키지)을 더하는 명령 앞에서 그 부품이 실제로 있는지와 알려진 위험이 있는지 확인하고 한 줄로 알린다.

알아보는 명령: pip · pip3 · python -m pip · uv pip · uv add · poetry add · npm install/i/add · yarn add · pnpm add/install · cargo add (이름이 적힌 부품만 — 파일 · 폴더 · 주소 ·
`-r 파일` · 이름 없는 `npm install` 은 새 부품이 아니라 지나간다). 결과 → ("allow" | "ask" | "deny", 글).
- 등록부(PyPI · npm)에 없음 → 막는다(AI 가 이름을 잘못 지었거나 지어낸 것일 수 있고, 비슷한 이름의 나쁜 꾸러미를 받을 위험이 있다).
- 알려진 위험이 있음 → 허락 창. 등록부에 닿지 못해 확인하지 못함 → 허락 창(확인하지 못한 것을 지나보내지 않고, 막다른 길도 만들지 않는다).
- 있고 위험 없음 → 지나가며 한 줄 알림(AI 가 사용자께 그대로 전한다). 확인 결과는 프로젝트 폴더 새부품확인.jsonl 에 남고, 같은 부품은 다시 알리지 않는다.
시험은 바깥에 닿지 않는다: 환경 변수 FRAMEWORK_PART_REGISTRY 가 가리키는 JSON(`{"pypi": {이름: {"vulns": [...]}}, "npm": {...}, "offline": 참}`)을 등록부 대신 읽는다.
shortcut: 명령 글의 낱말로만 부품을 알아봐서 별칭 · 변수 · 요구 파일(-r) 속 이름 · 이미 깔린 것의 자동 갱신은 못 보고, npm 알려진 위험은 가장 새 판 기준으로만 묻고 판 범위를 가리지 않으며 명령 깃발이 PyPI · npm 밖 저장소(`--index-url` · `--registry`)를 가리키면 확인하지 못함(허락 창)으로 돌리지만 설정 파일(.npmrc · pip.conf)로 정한 저장소는 못 보고, 등록부에 없는 부품은 탈출구(unblock.json)로만 허락 창에 오른다, 고칠 때 = 요구 파일 · 설정 파일 저장소로 새는 일이 나올 때
시험 = adapters/claude-code/test_round4_f3b.py 의 B114NewPart(가짜 등록부) · 실제 등록부 호출은 이 PC 에서 시험하지 못했다(limits.md).
"""
import json
import os
import re
import sys
from datetime import datetime

RECORD = "새부품확인.jsonl"
TIMEOUT = 6
VALUE_FLAGS = {"-r", "--requirement", "-c", "--constraint", "-e", "--editable", "-i", "--index-url", "--extra-index-url", "-f", "--find-links", "-t", "--target",
               "--prefix", "--root", "--python", "-p", "--platform", "--cache-dir", "--registry", "--cwd", "--prefix-path", "--features", "-F"}
NPM_ADD = {"install", "i", "add"}
SPEC_SPLIT = re.compile(r"(\[.*\])?(?:(==|>=|<=|~=|!=|===|<|>|=).*)?$")


def _spec(word, eco):
    """낱말 → (이름, 판) 또는 None(부품 이름이 아닌 것: 경로 · 주소 · 현재 폴더)."""
    w = word.strip("'\"")
    if not w or w.startswith(("-", ".", "/", "~", "file:", "git+", "git:", "http", "github:", "link:", "workspace:")) or "://" in w or "\\" in w or re.match(r"^[A-Za-z]:", w):
        return None
    if eco == "npm":
        scope = w.startswith("@")
        base, _, version = w[1:].partition("@") if scope else w.partition("@")
        name = ("@" + base) if scope else base
        if not re.fullmatch(r"(@[\w.-]+/)?[\w.-]+", name):
            return None
        return name.lower(), version
    name = re.split(r"[=<>~!;\[ @]", w, maxsplit=1)[0]
    version = re.search(r"===?\s*([\w.]+)", w)
    return (name.lower().replace("_", "-"), version.group(1) if version else "") if re.fullmatch(r"[A-Za-z0-9][\w.-]*", name) else None


def _requirement_names(project, path, depth=0):
    """F09 REQ-S3-09: `-r 파일` 이 가리키는 요구 파일(프로젝트 안)의 이름들 [(이름, 판)] — 못 읽는 파일 · 프로젝트 밖은 빈 목록(한계), `-r 다른파일` 은 두 겹까지 따라간다."""
    if not project or depth > 2:
        return []
    full = os.path.realpath(os.path.join(project, path.strip("'\"").replace("\\", "/")))
    root = os.path.realpath(project)
    if not (full == root or full.startswith(root + os.sep)):
        return []
    try:
        with open(full, encoding="utf-8-sig", errors="replace") as f:
            lines = f.read(300_000).splitlines()
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("new_part:_requirement_names", _err, project)
        return []  # 요구 파일(-r)을 못 읽으면 그 안의 이름만 건너뛴다 · 명령 줄에 직접 적은 부품 이름은 그대로 확인한다(위 shortcut 의 한계)
    names = []
    for line in lines:
        line = line.split(" #", 1)[0].split("#", 1)[0].strip() if line.lstrip().startswith("#") or " #" in line else line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(?:-r|--requirement)\s*=?\s*(\S+)", line)
        if m:
            names += _requirement_names(project, m.group(1), depth + 1)
        elif not line.startswith("-"):
            got = _spec(line.split(";", 1)[0].split()[0], "pypi")
            if got:
                names.append(got)
    return names


def parts(command, project=None):
    """명령 글 → [(등록부, 이름, 판)] — 따옴표 속 글(echo · git commit -m …)에서 나온 명령은 뺀다. project 를 주면 `-r 요구파일` 속 이름도 더한다."""
    from shell_words import commands, is_text_only
    out = []
    for c in commands(command):
        if is_text_only(c):
            continue
        w = [str(x) for x in c.get("words") or []]
        name, rest = c.get("name"), w[1:]
        eco = None
        if name in ("pip", "pip3") and rest[:1] == ["install"]:
            eco, args = "pypi", rest[1:]
        elif name in ("python", "python3", "py") and rest[:3] in (["-m", "pip", "install"],):
            eco, args = "pypi", rest[3:]
        elif name == "uv" and rest[:2] == ["pip", "install"]:
            eco, args = "pypi", rest[2:]
        elif name in ("uv", "poetry") and rest[:1] == ["add"]:
            eco, args = "pypi", rest[1:]
        elif name in ("npm", "pnpm") and rest[:1] and rest[0] in NPM_ADD:
            eco, args = "npm", rest[1:]
        elif name == "yarn" and rest[:1] == ["add"]:
            eco, args = "npm", rest[1:]
        elif name == "cargo" and rest[:1] == ["add"]:
            eco, args = "crates", rest[1:]
        if not eco:
            continue
        skip, skip_is_req = False, False
        for x in args:
            if skip:
                skip = False
                if skip_is_req and eco == "pypi":
                    out += [(eco, *g) for g in _requirement_names(project, x)]
            elif x in VALUE_FLAGS:
                skip, skip_is_req = True, x in ("-r", "--requirement")
            elif x.startswith("--requirement=") and eco == "pypi":
                out += [(eco, *g) for g in _requirement_names(project, x.split("=", 1)[1])]
            elif x.startswith("-"):
                continue
            else:
                got = _spec(x, "npm" if eco == "crates" else eco)
                if got:
                    out.append((eco, *got))
    return list(dict.fromkeys(out))


DEFAULT_HOSTS = ("pypi.org", "files.pythonhosted.org", "registry.npmjs.org", "registry.yarnpkg.com")
INDEX_FLAG = re.compile(r"(?:^|\s)(?:--index-url|--registry|-i)(?:\s+|=)(\S+)")  # 기본 등록부를 **대신하는** 깃발
EXTRA_FLAG = re.compile(r"(?:^|\s)(?:--extra-index-url|--find-links|-f)(?:\s+|=)(\S+)")  # 기본 등록부를 **함께** 쓰는 깃발(회차 끝 리뷰 2 중-5: 기본 등록부도 그대로 묻는다)


def _outside_default(pattern, command):
    from urllib.parse import urlparse
    for m in pattern.finditer(command):
        value = m.group(1).strip("'\"")
        if "://" in value and (urlparse(value).hostname or "").lower() not in DEFAULT_HOSTS:
            return True
    return False


def custom_index(command):
    """명령이 기본 저장소(PyPI · npm) 밖을 가리키는 저장소 깃발 가운데 기본 등록부를 **대신하는** 것(--index-url · --registry · -i)을 쓰는가 — 그러면 기본 등록부에서 부품을 찾을 수 없어 확인하지 못함으로 다룬다(회차 끝 리뷰 1 중-5). 값에 주소(://)가 있을 때만 본다."""
    return _outside_default(INDEX_FLAG, command)


def extra_index(command):
    """기본 등록부를 함께 쓰는 깃발(--extra-index-url · --find-links · -f)로 다른 저장소를 더했는가(회차 끝 리뷰 2 중-5: 기본 등록부는 그대로 물어보고, 거기에 없으면 사실대로 알린다)."""
    return _outside_default(EXTRA_FLAG, command)


def _fake(path, eco, name):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("offline"):
        return "unknown", []
    entry = (data.get(eco) or {}).get(name)
    return ("ok", list(entry.get("vulns") or [])) if entry is not None else ("missing", [])


def _get(url, body=None):
    import urllib.request  # 등록부에 물을 때만 불러온다(훅은 명령마다 새로 뜨는데 이 불러오기만 0.13초 넘게 걸렸다)
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "framework-part-check"})  # crates.io 는 이름 있는 User-Agent 를 요구한다(프로젝트 정보는 싣지 않음)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # 바깥 등록부 조회(이름만 보냄 · 프로젝트 내용은 보내지 않는다)
        return json.loads(r.read().decode("utf-8"))


# shortcut: 등록부(PyPI · npm)에 이름과 판만 물어 있는지 · 알려진 위험을 보며 닿지 못하면 「확인 못 함」으로 돌려 허락 창을 띄운다(crates 는 확인하지 않고 확인 못 함), 고칠 때 = 등록부 조회가 느리거나 막힌 곳에서 쓸 때
def lookup(eco, name, version=""):
    """→ ("ok" | "missing" | "unknown", 위험 글 목록)."""
    fake = os.environ.get("FRAMEWORK_PART_REGISTRY")
    try:
        if fake:
            return _fake(fake, eco, name)
        import urllib.error  # 등록부에 물을 때만 불러온다(_get 과 같은 까닭)
        if eco == "pypi":
            try:
                data = _get(f"https://pypi.org/pypi/{name}/{version}/json" if version else f"https://pypi.org/pypi/{name}/json")
            except urllib.error.HTTPError as e:  # 404 는 없는 부품 · 다른 오류는 모름으로 돌려 부르는 쪽이 허락 창을 띄운다
                return ("missing", []) if e.code == 404 else ("unknown", [])
            return "ok", [f"{v.get('id', '?')}: {str(v.get('summary') or v.get('details') or '')[:80]}" for v in data.get("vulnerabilities") or []]
        if eco == "npm":
            try:
                data = _get("https://registry.npmjs.org/" + name.replace("/", "%2f"))
            except urllib.error.HTTPError as e:  # 404 는 없는 부품 · 다른 오류는 모름으로 돌려 부르는 쪽이 허락 창을 띄운다
                return ("missing", []) if e.code == 404 else ("unknown", [])
            ver = version or (data.get("dist-tags") or {}).get("latest") or ""
            adv = _get("https://registry.npmjs.org/-/npm/v1/security/advisories/bulk", {name: [ver]}) if ver else {}
            return "ok", [f"{a.get('id', '?')}: {str(a.get('title') or '')[:80]}" for a in (adv.get(name) or [])]
        if eco == "crates":  # F09: 있는지만 확인한다(crates.io 는 알려진 위험 목록을 같은 곳에서 주지 않는다 · 알림 글이 그 사실을 밝힌다)
            try:
                _get("https://crates.io/api/v1/crates/" + name)
            except urllib.error.HTTPError as e:  # 404 는 없는 부품 · 다른 오류는 모름으로 돌려 부르는 쪽이 허락 창을 띄운다
                return ("missing", []) if e.code == 404 else ("unknown", [])
            return "ok", []
    except Exception as _err:  # 등록부에 닿지 못함 · 응답이 이상함 · 시험용 파일이 깨짐: 확인하지 못했다고 돌려 사람이 정하게 한다(지나보내지 않음)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return "unknown", []
    return "unknown", []


def _known(project):
    seen = set()
    try:
        with open(os.path.join(project, RECORD), encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("new_part:_known", _err, project)
                    continue  # 깨진 줄 하나는 건너뛰고 나머지 줄의 「이미 알린 부품」 기록을 읽는다 · 건너뛴 줄의 부품은 다시 확인해 알린다
                if isinstance(r, dict) and r.get("결과") == "있음":
                    seen.add((r.get("등록부"), r.get("이름")))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("new_part:_known", _err, project)
        pass  # 확인 기록 파일을 못 읽으면 「이미 알린 부품」 이 없다고 보고 같은 부품을 다시 확인해 알린다(더 알리는 쪽)
    return seen


def _allowed(project):
    """사용자가 등록부에 없는데도 허락한 부품 {(등록부, 이름)}(허락 창을 거쳐 기록된 것) — 파일 도구 쪽 등록부 대조가 다시 막지 않게 한다."""
    seen = set()
    try:
        with open(os.path.join(project, RECORD), encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError as _err:
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("new_part:_allowed", _err, project)
                    continue  # 깨진 줄 하나는 건너뛴다 · 그 줄의 허락은 없는 것으로 보아 같은 부품에 허락 창을 다시 띄운다(더 막는 쪽)
                if isinstance(r, dict) and r.get("결과") == "허락":
                    seen.add((r.get("등록부"), r.get("이름")))
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("new_part:_allowed", _err, project)
        pass  # 확인 기록 파일을 못 읽으면 허락받은 부품이 없다고 보고 허락 창을 다시 띄운다(더 막는 쪽)
    return seen


def _record(project, eco, name, version, result, vulns):
    try:
        with open(os.path.join(project, RECORD), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"등록부": eco, "이름": name, "판": version, "결과": result, "위험": vulns, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("new_part:_record", _err, project)
        pass  # 확인 기록을 못 쓰면 이번 결과가 남지 않아 다음에 같은 부품을 다시 확인한다 · 이번 판정(decide 의 결과)은 이미 났다


LABEL = {"pypi": "PyPI", "npm": "npm", "crates": "crates.io"}


def decide(command, project):
    found = parts(command, project)
    if not found:
        return "allow", ""
    known = _known(project)
    notes, missing, risky, unknown = [], [], [], []
    missing_parts = []  # G12c: 사용자가 허락한 등록부 밖 부품은 저장 때의 결과 대조(result_compare.part_save)가 막다른 길로 다시 막지 않게 확인 기록에 남긴다
    other_index = custom_index(command)
    extra = extra_index(command) and not other_index
    only_extra = []
    for eco, name, version in found:
        if (eco, name) in known and not version:
            continue
        state, vulns = ("unknown", []) if other_index else lookup(eco, name, version)
        if state == "missing" and extra:  # 붙인 저장소의 부품일 수 있다 — 기본 등록부에 없다고 사실대로 알리고 허락 창에 올린다(막다른 길도 아니고, 닿지 못했다고 거짓으로 알리지도 않는다)
            only_extra.append(f"「{name}」({LABEL[eco]})")
        elif state == "missing":
            missing.append(f"「{name}」({LABEL[eco]})")
            missing_parts.append((eco, name, version))
        elif state == "unknown":
            unknown.append(f"「{name}」({LABEL[eco]})")
        elif vulns:
            risky.append(f"「{name}」({LABEL[eco]}): " + " / ".join(vulns[:3]))
            _record(project, eco, name, version, "있음", vulns)
        else:
            notes.append(f"새 부품 확인: {name}({LABEL[eco]}) — 실제로 있음 · " + ("알려진 위험은 확인하지 못함(있는지만 확인)" if eco == "crates" else "알려진 위험 없음"))
            _record(project, eco, name, version, "있음", [])
    if only_extra and not missing:
        return "ask", ("할 일: 기본 등록부에 없는 이름의 부품을 붙인 저장소에서 설치합니다.\n기본 등록부에 없는 이름: " + " · ".join(only_extra) + "\n"
                       "허락이 필요한 까닭: 기본 등록부(PyPI · npm)에는 실제로 없는 이름입니다(기본 등록부에는 닿았고 찾아봤습니다). 붙인 저장소의 부품일 수도 있지만, AI 가 이름을 잘못 적었거나 비슷한 이름으로 올려 둔 나쁜 꾸러미일 수도 있습니다.\n"
                       "허락 여부: 붙인 저장소가 믿을 수 있는 곳이고 이름이 맞다고 아시면 허락을 눌러 주십시오. 잘 모르겠으면 거절하고 AI 에게 이름을 다시 확인하게 해 주십시오.")
    if missing:  # 차례 = 무슨 일 → 까닭 → 사용자 몫 → AI 몫
        from unblock import release  # 회차 끝 리뷰 1 중-5: 등록부에 없지만 꼭 필요하다고 사용자가 말한 부품(회사 안 꾸러미 · 막 올린 꾸러미)은 탈출구(unblock.json)로 이 명령만 허락 창에 올린다 — 막다른 길이 되지 않게
        released, note = release(project, "command", command, " · ".join(missing))
        if released:
            for eco, name, version in missing_parts:
                _record(project, eco, name, version, "허락", ["등록부에 없음 · 사용자 말씀으로 허락"])
            return "ask", ("할 일: 등록부에서 찾지 못한 부품을 설치합니다.\n등록부에서 찾지 못한 부품: " + " · ".join(missing) + f"\n허락이 필요한 까닭: 기계가 실제로 있는 부품인지 확인하지 못했는데 사용자가 꼭 필요하다고 하셨습니다({note}).\n"
                           "허락 여부: 이름이 맞고 믿을 수 있는 곳의 부품이라고 아시면 허락을 눌러 주십시오. 잘 모르겠으면 거절하고 AI 에게 다른 방법을 물어봐 주십시오.")
        return "deny", ("이 설치 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                        f"무슨 일: 등록부에서 찾지 못한 부품을 더하려 합니다: {' · '.join(missing)}. 아직 설치된 것은 없습니다.\n"
                        "까닭: AI 가 이름을 잘못 적었거나 없는 이름을 지어냈을 수 있고, 비슷한 이름으로 올려 둔 나쁜 꾸러미를 받게 될 위험이 있습니다.\n"
                        "사용자가 하실 일: 하실 일이 없습니다. 그 부품이 꼭 필요하다고 아시면 알려 주십시오(회사 안 꾸러미나 막 올린 꾸러미처럼 등록부에 없는 것일 수 있습니다).\n"
                        "AI 가 할 일: 이름 철자와 실제 이름을 확인해 고쳐 다시 부릅니다(이름을 지어내지 않습니다). 확인할 수 없으면 사용자께 어떤 기능이 필요한지 여쭙습니다. "
                        "사용자가 그 부품이 꼭 필요하다고 말씀하셨다면, 그 말씀을 날짜와 함께 프로젝트 폴더의 unblock.json 에 "
                        '{"command": "<이 명령 그대로>", "reason": "<말씀>"} 꼴로 적은 뒤 다시 실행합니다. 그러면 이 명령만 한 번 허락 창으로 넘어가 사용자가 눌러 정하시고, 까닭이 unblock_log.jsonl 에 남습니다.')
    if risky or unknown:
        text = []
        if risky:
            text.append("알려진 위험이 있는 부품: " + " · ".join(risky))
        if unknown:
            text.append("등록부에 닿지 못해 확인하지 못한 부품: " + " · ".join(unknown))
        return "ask", ("할 일: 새 부품을 설치합니다.\n" + "\n".join(text) + "\n허락이 필요한 까닭: 새 부품이 실제로 있고 알려진 위험이 없는지 기계가 확인하는데, 위 부품은 그렇다고 확인하지 못했습니다.\n"
                       "허락 여부: 위험을 알고도 설치해야 하면 허락을 눌러 주십시오. 잘 모르겠으면 거절하고 AI 에게 다른 부품이나 고친 판이 있는지 물어봐 주십시오.")
    if notes:
        return "allow", "\n".join(notes) + "\n이 줄을 사용자께 한 줄로 그대로 전해 주십시오."
    return "allow", ""


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    print(json.dumps(parts(" ".join(sys.argv[1:])), ensure_ascii=False))
