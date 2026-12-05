"""비용이 드는 명령을 알아보고 막을지 · 물을지 · 지나보낼지 정한다(도구에 묶이지 않는 핵심).

T-U01-001 REQ-H01-09 · T-U01-002 REQ-H01-51 · T-U01-005 REQ-H02-63 · T-U01-006 REQ-H02-64.
목록 = 프로젝트 폴더 project.json 의 cost_commands: [{"command": "vercel deploy", "what": "Vercel 유료 배포", "allowed": "<허락 기록>"}]
탈출구 = 프로젝트 폴더 unblock.json: {"command": "<막힌 명령 그대로>", "reason": "<사용자 말씀 · 날짜>"} → 그 명령만 한 번 허락 창으로 넘기고 unblock_log.jsonl 에 덧붙인 뒤 지운다(core/unblock.py).
결정 = decide(command, project) → ("allow" | "deny" | "ask", 알림 글).
부르는 곳 = adapters/<도구>/hook.py · 시험 = adapters/claude-code/test_hook.py.
4회차 F3b T4-B012 REQ-H01-58 ~ 60: 목록은 프로젝트마다(기본 목록 없음) · 항목마다 AI 의 제안(propose)과 사용자 승인(approve · 말씀기록의 실제 말씀)이 있고 ·
목록에 없어 막지 못하는 유료 명령은 따로 적어(unlisted) 보고(report) · 세션 시작 알림에 보인다. 이 목록 도구를 부르는 명령은 목록의 명령 낱말이 들어 있어도 비용 명령으로 막지 않는다.
  python cost_guard.py propose --entry "<명령>" --what "<무엇>" --reason "<까닭>" · approve --entry "<명령>" --approval "<사용자 말씀>" · unlisted --what "<막지 못하는 유료 명령>" · report
"""
import argparse
import json
import os
import re
import sys

from project_config import _no_repeated_keys
from unblock import release

SEEN = "비용알림기록.json"  # 처음 비용 앞의 알림을 이미 보인 비용 명령(프로젝트 폴더 · 막는 장치 기록)


# shortcut: 셸 문법을 해석하지 않고 이음 기호 · 빈칸으로 나눈다 — 명령 이름을 별칭 · 변수로 바꾸면 못 알아보고(Cursor 사례) 낱말이 차례대로 든 다른 명령(커밋 · 찾기 글)은 막고(U01-3 탈출구로 풂) 폴더를 알 수 없게 이름만 부르거나(cd 뒤) 경로가 평범한 경로 글자로만 되지 않으면(.. · ./ · // · 변수 · 따옴표 · 와일드카드 등) 같은 이름의 항목 가운데 허락 기록이 없는 쪽으로 보고 막으며 경로 없이 적은 목록 명령은 어느 폴더의 같은 이름도 막고, 목록의 앞 낱말(bash)을 빼거나 바꿔 부른 명령(./x.sh 바로 실행 · sh x.sh)과 파일 이름 자체에 변수 · 와일드카드를 쓴 명령과 경로 속 명령 치환($(pwd) · 백틱 · 괄호에서 명령이 갈림)은 못 막는다, U09(세 도구 연결층)에서 탈출구 기록과 함께 셸 문법 해석을 다시 본다
def _norm(word):
    w = word.strip("'\"").lower()
    w = re.sub(r"^(\./)+(?!/)", "", w.replace("\\", "/"))  # 경로는 남기고 꼴만 맞춤: infra\prod\x.sh · ./infra/prod/x.sh → infra/prod/x.sh(.// 는 남겨 _same 이 모르는 폴더로 봄)
    w = re.sub(r"(?<=.)@[^@/\\]*$", "", w)  # vercel@latest → vercel
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", w)


def _commands(text):
    """이음 기호(; & | 괄호 꺾쇠 백틱 줄바꿈)로 나눈 단순 명령마다 낱말 목록."""
    text = re.sub(r"[\\`^]\r?\n", " ", text)  # 줄 잇기(Bash \ · PowerShell 백틱 · cmd ^)는 먼저 한 줄로 붙인다
    return [[_norm(w) for w in part.split()] for part in re.split(r"[;&|()<>`\n]+", text)]


def _contains(words, part):
    """part 의 낱말이 words 안에 이 차례로 있는가(사이에 옵션이 끼어도 됨) · 한쪽 경로가 다른 쪽 경로의 뒷부분이면 같은 낱말로 본다."""
    rest = iter(words)
    return bool(part) and all(any(_same(w, p) for w in rest) for p in part)


PLAIN = re.compile(r"/?[\w.:~-]+(/[\w.:~-]+)*")  # 평범한 경로 글자(낱자 · 숫자 · . _ : ~ - 와 빗금 · 빈 조각 없음)
DOTS = re.compile(r"(^|/)(\.{1,2}|~[-+]\d*|~\d+)(/|$)")  # . · .. · ~- · ~+ · ~-숫자 · ~+숫자 · ~숫자 조각 = 셸이 바꾸는 폴더(U01-4 리뷰 1차 지적 6)


def _same(w, p):
    # 폴더를 안다고 보는 것은 평범한 경로 글자로만 되고 . · .. 조각이 없을 때뿐 → 나머지(변수 · 따옴표 · 와일드카드 · // 등)는
    # 어느 폴더인지 모른다고 보고 이름만 부를 때처럼 끝 이름으로 견준다(허락 목록 방식 · U01-3 리뷰 세 번이 꼴을 하나씩 더 찾음)
    w, p = (x if PLAIN.fullmatch(x) and not DOTS.search(x) else x.rsplit("/", 1)[-1] for x in (w, p))
    return w == p or w.endswith("/" + p) or p.endswith("/" + w)


def _entry(e):
    """목록 항목 하나 → (낱말, 무엇, 허락 기록) · 잘못 적었으면 ValueError(조용히 넘기지 않음)."""
    words = [_norm(w) for w in e["command"].split()]
    allowed = e.get("allowed", "")
    if not words or not isinstance(allowed, str):
        raise ValueError(f"cost_commands 항목을 잘못 적음: {e}")
    return words, e.get("what", ""), allowed


def _named(entries):
    return " · ".join(f"「{' '.join(part)}」({what})" for part, what, _ in entries)


def _first_time(project, names):
    """이 비용 명령들 가운데 처음 나온 것이 있는가 · 있으면 기록해 다음부터는 허락 칸으로 간다(REQ-H01-53). 기록을 못 쓰면 처음으로 본다."""
    path = os.path.join(project, SEEN)
    try:
        with open(path, encoding="utf-8") as f:
            seen = json.load(f)
        seen = seen if isinstance(seen, list) else []
    except (OSError, ValueError) as _err:  # 기록을 못 읽으면 없는 것으로 보고 더 엄격한 쪽(다시 확인 · 다시 알림)으로 간다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("cost_guard:_first_time", _err, project)
        seen = []
    new = [n for n in names if n not in seen]
    if new:
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(seen + new, f, ensure_ascii=False)
        except OSError as _err:  # 기록을 못 써도 이번에는 처음으로 센다(True) · 기록이 안 남아 같은 비용 명령이 올 때마다 처음으로 세어 허락 칸을 요구하는 엄격한 쪽이다
            import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
            error_log.note_broken("cost_guard:_first_time", _err, project)
            pass
    return bool(new)


OWN_CLI = re.compile(r"""^\s*(?:python3?|py)(?:\.exe)?\s+(?:-I\s+)?["']?[^\s"']*core/cost_guard\.py["']?\s+(?:propose|approve|unlisted|report)\b""", re.I)
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")


# shortcut: 이름이 core/cost_guard.py 로 끝나는 스크립트의 부르기를 글자로만 알아본다(다른 폴더에 같은 이름의 파일을 두고 부르는 길은 못 막고 스크립트 속 동작은 못 본다), 고칠 때 = 그 길로 비용이 새는 일이 나올 때
def _own_cli(command):
    """따옴표 속 글을 지운 나머지에 셸 기호가 없는 목록 도구 부르기인가(진짜 비용 명령이 이어 붙으면 아니다)."""
    text = command.replace("\\", "/")
    if not OWN_CLI.match(text):
        return False
    outside = QUOTED.sub(lambda m: m.group(0) if m.group(0)[0] == '"' and any(c in m.group(0) for c in "$`") else "", text)
    return not any(c in outside for c in ";&|<>`$()\n\r")


# G13b REQ-H01-09: 프로젝트 목록에 없어도 새 서버 · 클러스터 · 데이터베이스를 만들어 쓴 만큼 요금이 붙는 것으로 널리 알려진 클라우드 명령은 실행 직전 허락 창으로 보낸다(막지 않고 사용자가 정한다).
# 권한 규칙(core/permission_rules.py)도 이 목록 하나에서 만든다 — 두 벌로 적지 않는다. 낱말이 차례대로 든 명령(사이에 옵션이 끼어도 됨)에 맞는다.
# shortcut: 이름을 아는 클라우드 도구의 만들기 명령만 알아본다(목록에 없는 제공자 · 스크립트 안의 호출 · SDK 호출 · 별칭은 못 잡는다 — 목록 밖은 프로젝트 목록(cost_commands)과 「막지 못하는 비용 명령」 기록으로 메운다), 고칠 때 = 이 목록에 없는 명령으로 요금이 나간 일이 나올 때
BUILTIN_COST = [
    ("aws ec2 run-instances", "AWS 가상 서버 만들기"), ("aws ec2 request-spot-instances", "AWS 임시 서버 요청"), ("aws rds create-db-instance", "AWS 데이터베이스 만들기"),
    ("aws rds create-db-cluster", "AWS 데이터베이스 묶음 만들기"), ("aws eks create-cluster", "AWS 쿠버네티스 만들기"), ("aws sagemaker create-training-job", "AWS AI 학습 작업"),
    ("aws sagemaker create-endpoint", "AWS AI 서비스 열기"), ("aws redshift create-cluster", "AWS 데이터 창고 만들기"), ("aws elasticache create-cache-cluster", "AWS 캐시 서버 만들기"),
    ("aws cloudformation create-stack", "AWS 묶음 만들기"), ("aws ecs create-service", "AWS 컨테이너 서비스 만들기"),
    ("gcloud compute instances create", "구글 가상 서버 만들기"), ("gcloud container clusters create", "구글 쿠버네티스 만들기"), ("gcloud sql instances create", "구글 데이터베이스 만들기"),
    ("gcloud run deploy", "구글 서비스 배포"), ("gcloud functions deploy", "구글 함수 배포"), ("gcloud ai custom-jobs create", "구글 AI 학습 작업"),
    ("az vm create", "애저 가상 서버 만들기"), ("az aks create", "애저 쿠버네티스 만들기"), ("az sql server create", "애저 데이터베이스 만들기"),
    ("az webapp create", "애저 웹 서비스 만들기"), ("az containerapp create", "애저 컨테이너 서비스 만들기"),
    ("doctl compute droplet create", "디지털오션 서버 만들기"), ("doctl kubernetes cluster create", "디지털오션 쿠버네티스 만들기"), ("doctl databases create", "디지털오션 데이터베이스 만들기"),
    ("heroku ps:scale", "헤로쿠 서버 수 늘리기"), ("heroku addons:create", "헤로쿠 유료 부가 서비스"), ("fly scale", "fly 서버 수 늘리기"), ("eksctl create cluster", "AWS 쿠버네티스 만들기"),
    ("pulumi up", "인프라 실제 만들기"), ("gh codespace create", "깃허브 개발 서버 만들기"),
]


def _builtin_ask(command):
    """프로젝트 목록에 없는 알려진 클라우드 비용 명령이 있으면 ("ask", 허락 창 글), 없으면 None. 따옴표 속 글(커밋 글 · echo · 검색)은 명령이 아니라 지나간다."""
    from shell_words import commands, is_text_only
    from delegation_guard import QUOTED_TEXT
    hits = []
    for c in commands(command):
        if is_text_only(c) or c.get("in") in QUOTED_TEXT:
            continue
        words = [_norm(w) for w in c.get("words") or []]
        hits += [(cmd, what) for cmd, what in BUILTIN_COST if _contains(words, [_norm(w) for w in cmd.split()]) and (cmd, what) not in hits]
    if not hits:
        return None
    return "ask", (f"할 일: 돈이 드는 클라우드 명령을 실행합니다: {' · '.join(f'{c}({w})' for c, w in hits)}\n"
                   "허락이 필요한 까닭: 이 프로젝트의 비용 명령 목록에는 없지만, 새 서버 · 클러스터 · 서비스를 만들어 쓴 만큼 요금이 붙는 명령으로 널리 알려져 있습니다. 사용자가 정하지 않은 비용은 진행하지 않습니다.\n"
                   "달라지는 점: 실행하면 비용이 드는 작업이 실제로 일어납니다(큰 서버를 고르면 하루에도 큰 금액이 나올 수 있습니다).\n"
                   "안전 확인: 비용 명령이라 따로 확인한 것은 없습니다.\n"
                   "허락 여부: 얼마가 들어도 괜찮고 지금 실행해도 되면 허락을 눌러 주십시오. 잘 모르겠으면 거절하고 AI 에게 예상 비용을 먼저 알려 달라고 말씀해 주십시오.")


def _record_gaps(project, entries, matched):
    """F09 REQ-H01-59: 맞은 목록 항목 가운데 AI 의 제안이나 사용자 승인 기록이 없는 것(손으로 적은 항목) → 「「명령」 에 … 이 없습니다」 글 목록(없으면 빈 목록).
    승인은 말씀기록에 있는 말씀이어야 한다(audit 와 같은 기준). T2: 기록이 없는 항목은 알림만 하던 것을 바꿔, 기록을 남길 때까지 목록에서 쓰이지 않는다(decide 가 막음)."""
    import spoken_log
    raw = {tuple(_entry(e)[0]): e for e in entries if isinstance(e, dict)}
    gaps = []
    for m in matched:
        e = raw.get(tuple(m[0])) or {}
        lacks = []
        if not str(e.get("proposed") or "").strip():
            lacks.append("AI 의 제안 기록")
        if not str(e.get("approved") or "").strip() or not spoken_log.find_record(project, str(e["approved"])):
            lacks.append("사용자 승인 기록")
        if lacks:
            gaps.append(f"「{' '.join(m[0])}」 에 {' · '.join(lacks)}이 없습니다")
    return gaps


def decide(command, project):
    path = os.path.join(project, "project.json")
    if not os.path.exists(path):
        return _builtin_ask(command) or ("allow", "")
    try:
        with open(path, encoding="utf-8-sig") as f:
            entries = json.load(f, object_pairs_hook=_no_repeated_keys).get("cost_commands", [])
        listed = [_entry(e) for e in entries]
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:
        # 차례 = 무슨 일 → 까닭 → 사용자 몫 → AI 몫 · 오류 글 · 경로는 AI 몫 줄에만(B2 리뷰 2차 하-1)
        return "deny", ("고칠 때까지 모든 명령이 멈춥니다. 파일을 읽고 고치는 일은 그대로 할 수 있습니다.\n"
                        "까닭: 이 프로젝트의 설정 파일이 깨져서, 명령이 돈이 드는 명령인지 확인할 수 없습니다.\n"
                        "사용자가 하실 일: AI 에게 프로젝트 설정 파일을 고쳐 달라고 말씀해 주십시오.\n"
                        f"AI 가 할 일: {path} 를 읽지 못했습니다({e}). project.json 을 고친 뒤 다시 실행합니다.")
    if _own_cli(command):  # 목록 도구를 부르는 명령(승인 때 목록의 명령 글을 인자로 담는다)은 비용 명령이 아니다
        return "allow", ""
    commands = _commands(command)
    matched = [m for m in listed if any(_contains(words, m[0]) for words in commands)]
    if not matched:
        return _builtin_ask(command) or ("allow", "")
    # 이름만 부르면(cd 뒤) 같은 이름의 항목 여럿에 맞는다 → 허락 기록이 없는 항목이 하나라도 맞으면 막는다
    denied = [m for m in matched if not m[2]]
    # 맞은 항목과 허락 기록을 모두 알린다: 하나만 말하면 이름이 안 나온 비용 명령이 창 한 번으로 실행된다(U01-3 리뷰 2차 새 지적 2)
    found = f"명령 글 안에 비용이 드는 명령 {_named(matched)}의 낱말이 들어 있습니다."
    records = "".join(f"허락 기록({' '.join(m[0])}): {m[2]}\n" for m in matched if m[2])
    gaps = _record_gaps(project, entries, matched) if not denied else []
    if gaps:  # T2 REQ-H01-59: 제안 · 승인 기록이 없는 항목은 기록을 남기기 전까지 쓰이지 않는다(허락 창으로 넘기지 않음)
        return "deny", (f"이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n무슨 일: {found}\n"
                        "까닭: 비용 명령 목록의 이 항목은 기록이 덜 갖춰졌습니다(손으로 적은 항목): " + " / ".join(gaps) + ". 실제로 돈이 나간 것은 아닙니다.\n"  # 빠진 기록만 말한다(gaps 가 항목마다 무엇이 없는지 적음)
                        "사용자가 하실 일: AI 가 이 명령이 왜 돈이 드는지와 예상 비용을 쉬운 말로 여쭈면, 괜찮은지 말씀해 주십시오.\n"
                        "AI 가 할 일: `python <프레임워크 폴더>/core/cost_guard.py propose` 로 제안을 남기고 사용자께 여쭌 뒤, 받은 말씀을 `cost_guard.py approve` 로 남긴 다음 다시 실행합니다.")
    if not denied:  # 허락 창 글 = 다섯 칸(REQ-H01-52 · 처음 나온 비용 명령이면 REQ-H01-53 알림 칸) · 비용 명령은 따로 확인하는 안전 기록이 없다
        names = " · ".join(" ".join(m[0]) for m in matched)
        permits = " / ".join(f"{' '.join(m[0])}: {m[2]}" for m in matched)
        why = "알려 드리는 까닭" if _first_time(project, [" ".join(m[0]) for m in matched]) else "허락이 필요한 까닭"
        return "ask", (f"할 일: 돈이 드는 명령을 실행합니다: {names}\n"
                       f"{why}: {found}\n"
                       "달라지는 점: 실행하면 비용이 드는 작업이 실제로 일어납니다.\n"
                       "안전 확인: 비용 명령이라 따로 확인한 것은 없습니다.\n"
                       f"허락 여부: 허락 기록 — {permits}. 지금 실행해도 되면 허락을 눌러 주십시오.")
    released, note = release(project, "command", command, " · ".join(" ".join(m[0]) for m in matched))
    if released:
        # 지나보내지 않고 허락 창: 푼 명령 글에 진짜 비용 명령이 이어 붙어 있을 수 있다(U01-3 리뷰 1차 지적 2 · REQ-H01-51)
        return "ask", (f"탈출구로 이 명령을 한 번 풉니다. {found}\n까닭: {note}(unblock_log.jsonl 에 남겼습니다).\n{records}"
                       "이 명령 안에 실제로 돈이 드는 명령이 들어 있으면 거절해 주십시오.")
    # 차례 = 무슨 일(첫 줄 · 계속해도 되는지) → 까닭 → 사용자 몫(말하기) → AI 몫(파일 이름 · 꼴) (B2 사용성 테스트)
    return "deny", (f"이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n무슨 일: {found}\n"
                    "까닭: 사용자가 이 비용을 허락하신 기록이 없습니다. 실제로 돈이 나간 것은 아닙니다.\n"
                    + (f"{note}\n" if note else "") +
                    "사용자가 하실 일: 돈이 들어도 괜찮으면 그렇게 말씀해 주십시오. 원하지 않으시면 아무 말씀도 하지 않으셔도 됩니다(그대로 멈춰 있습니다). "
                    "명령 글에 낱말만 들어 있어 잘못 막힌 것인지는 AI 가 가립니다.\n"
                    "AI 가 할 일: ①이면 그 말씀을 날짜와 함께 project.json 의 cost_commands 에서 "
                    f"{_named(denied)} 항목의 allowed 칸에 적은 뒤 다시 실행합니다. "
                    "명령 글에 낱말만 들어 있어 잘못 막힌 것이면(커밋 글 · 찾기 글 등) 사용자께 묻지 않고, 허락 기록 대신 프로젝트 폴더의 unblock.json 에 "
                    '{"command": "<이 명령 그대로>", "reason": "<AI 가 본 까닭>"} 꼴로 적은 뒤 다시 실행합니다. '
                    "그러면 이 명령만 실행 바로 전에 한 번 더 여쭙고, 까닭이 unblock_log.jsonl 에 남습니다.")


# ---- 4회차 F3b T4-B012 REQ-H01-58 ~ 60: 목록의 제안 · 승인 기록과 막지 못하는 것 ----
def _load(project):
    path = os.path.join(project, "project.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f, object_pairs_hook=_no_repeated_keys)
    return data if isinstance(data, dict) else {}


def _save(project, data):
    with open(os.path.join(project, "project.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _today():
    from datetime import date
    return date.today().isoformat()


def audit(project):
    """목록 항목 가운데 AI 의 제안이나 사용자 승인 기록이 없거나 그 승인이 말씀기록에 없는 것의 문제 글 목록."""
    import spoken_log
    out = []
    for e in _load(project).get("cost_commands", []):
        name = e.get("command", "?")
        if not str(e.get("proposed") or "").strip():
            out.append(f"「{name}」: AI 가 목록에 넣자고 제안한 기록이 없습니다(propose)")
        if not str(e.get("approved") or "").strip():
            out.append(f"「{name}」: 사용자가 목록에 넣기를 승인한 기록이 없습니다(approve)")
        elif not spoken_log.find_record(project, str(e["approved"])):
            out.append(f"「{name}」: 적힌 승인이 말씀기록에 있는 사용자 말씀이 아닙니다")
    return out


def notice_text(project):
    """세션 시작에 사용자에게 보이는 글 — 막지 못하는 것과 승인이 빠진 항목(없으면 빈 글)."""
    try:
        data = _load(project)
        gaps = audit(project)
    except Exception as _err:  # 알림 글을 못 만들어도 세션 시작은 막지 않는다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 부딪힘 C-1 결정)
        error_log.note(__name__, _err)
        return ""
    unlisted = data.get("cost_unlisted") or []
    if not gaps and not unlisted:
        return ""
    lines = ["비용 명령 목록(이 프로젝트의 것 · 알려진 클라우드 만들기 명령은 목록에 없어도 실행 직전에 허락을 여쭙니다):"]
    lines += [f"  - 승인이 덜 된 항목: {g}" for g in gaps]
    if unlisted:
        lines.append("  막지 못하는 비용 명령(목록에 없어 훅이 막지 못합니다 · 사용자가 직접 지켜봐야 합니다):")
        lines += [f"    · {u.get('what', '?')}" for u in unlisted if isinstance(u, dict)]
    return "\n\n" + "\n".join(lines)


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="cost_guard.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("propose")
    pr.add_argument("--entry", required=True)
    pr.add_argument("--what", required=True)
    pr.add_argument("--reason", required=True)
    ap_ = sub.add_parser("approve")
    ap_.add_argument("--entry", required=True)
    ap_.add_argument("--approval", required=True)
    un = sub.add_parser("unlisted")
    un.add_argument("--what", required=True)
    sub.add_parser("report")
    for p in sub.choices.values():
        p.add_argument("--project", default=".")
    a = ap.parse_args(argv)
    data = _load(a.project)
    items = data.setdefault("cost_commands", [])
    found = next((e for e in items if e.get("command") == getattr(a, "entry", None)), None)
    if a.cmd == "propose":
        note = f"{_today()} AI 제안: {a.reason.strip()}"
        import spoken_log
        if found:
            found["proposed"] = note
            found["proposed_n"] = spoken_log.latest_n(a.project)  # 회차 끝 리뷰 2 중-2(같은 갈래): 승인은 이 제안 뒤의 말씀이어야 한다
        else:
            items.append({"command": a.entry.strip(), "what": a.what.strip(), "allowed": "", "proposed": note, "proposed_n": spoken_log.latest_n(a.project)})
        _save(a.project, data)
        print(f"목록에 넣자고 제안했습니다: 「{a.entry}」 — 사용자께 승인을 여쭙고, 승인하시면 approve 로 말씀을 남깁니다(승인은 실행 허락이 아닙니다).")
        return 0
    if a.cmd == "approve":
        import spoken_log
        if not found or not str(found.get("proposed") or "").strip():
            sys.stderr.write(f"하지 않았습니다: 「{a.entry}」 에 대한 AI 의 제안 기록이 없습니다.\n할 일: propose 로 제안을 먼저 남기고 사용자께 보인 뒤 승인을 받습니다.\n")
            return 1
        row, why = spoken_log.fresh_last(a.project, a.approval, after_n=found.get("proposed_n"))  # 통째로 · 제안 뒤 · 마지막 말씀(조각으로는 받지 않는다)
        if row is None:
            sys.stderr.write(f"하지 않았습니다: {why}.\n할 일: 사용자께 이 명령을 비용 목록에 넣어도 되는지 쉬운 말로 여쭙고, 그 뒤 가장 나중에 하신 말씀을 한 글자도 빼지 말고 --approval 에 적습니다.\n")
            return 1
        found["approved"] = a.approval.strip()
        _save(a.project, data)
        print(f"목록에 넣는 것을 승인한 기록을 남겼습니다: 「{a.entry}」. 실제로 실행하려면 따로 allowed 칸(돈이 들어도 괜찮다는 말씀)이 필요합니다.")
        return 0
    if a.cmd == "unlisted":
        data.setdefault("cost_unlisted", []).append({"what": a.what.strip(), "at": _today()})
        _save(a.project, data)
        print("막지 못하는 비용 명령으로 적었습니다. 세션을 시작할 때마다 사용자께 보입니다.")
        return 0
    gaps = audit(a.project)
    print(f"비용 명령 목록 {len(items)} 개(이 프로젝트의 목록 외에 알려진 클라우드 만들기 명령 몇 가지는 훅이 허락 창으로 보냅니다)")
    for e in items:
        print(f"- {e.get('command')} ({e.get('what', '')}) · 제안 {'있음' if e.get('proposed') else '없음'} · 승인 {'있음' if e.get('approved') else '없음'} · 실행 허락 {'있음' if e.get('allowed') else '없음'}")
    for g in gaps:
        print("문제: " + g)
    print("막지 못하는 것: 목록에 없는 유료 명령은 막지 못합니다." + ("" if data.get("cost_unlisted") else " (따로 적어 둔 것: 없음)"))
    for u in data.get("cost_unlisted") or []:
        print(f"  · {u.get('what')}")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main())
