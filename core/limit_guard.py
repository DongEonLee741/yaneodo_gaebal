"""맡긴 일의 상한(시간 · 도구 호출 횟수)을 하위 에이전트의 도구 호출마다 재고, 넘으면 멈추고 보고하게 한다(도구에 묶이지 않는 핵심).

T2-B065 REQ-H07-86(일하는 도중 시간이나 사용량이 상한을 넘으면 그 일은 멈추고 사용자에게 알려진다).
흐름: 메인 대화에서 위임이 지나갈 때 위임 글의 「시간 상한: N분」 · 「사용량 상한: … 도구 호출 N번」(read_limits 가 「약 30분」 · 「1시간」 · 「30 minutes」 · 「도구 호출 3회」 · 「도구 호출 상한: 3번」 · 「3 tool calls」도 읽음 — 위임 관문도 같은 함수)을 remember 가 기록에 쌓고,
기록된 하위 에이전트에게 메인이 보낸 SendMessage 의 새 상한은 renew 가 그 에이전트에 다시 붙이며(시작 시각 · 횟수를 새로 셈) 기다리는 상한에는 쌓지 않고,
하위 에이전트 안의 도구 호출(훅 입력에 agent_id)마다 check 가 그 agent_id 의 첫 호출에서 가장 오래 기다린 상한을 붙이고 시작 시각을 적은 뒤 횟수를 센다.
도구 호출 수가 상한을 넘거나(상한 3이면 네 번째에서) 지난 시간이 시간 상한 이상이면(0분 = 바로) 막고 「멈추고 보고하라」고 알린다. 상한 정보가 없는 하위 에이전트는 세지 않는다.
기록 파일 = 프로젝트 폴더 delegation_limits.json(unblock_log.jsonl · change_log.jsonl 과 같은 자리).
부르는 곳 = adapters/claude-code/hook.py · 시험 = adapters/claude-code/test_round2_d2.py.
"""
import json
import os
import re
import time

FILE = "delegation_limits.json"
LIMIT_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*(시간 상한|사용량 상한|도구[ \t]*호출[ \t]*상한)[ \t]*:([^\n]*)", re.M)
TIME = re.compile(r"(\d+(?:\.\d+)?)[ \t]*(분|시간|minutes?(?![A-Za-z])|mins?(?![A-Za-z])|hours?(?![A-Za-z])|hrs?(?![A-Za-z]))", re.I)  # 「약 30분」 · 「30 분」 · 「1시간」 · 「30 minutes」
CALLS_IN_USAGE = re.compile(r"도구[ \t]*호출[ \t]*(?:약[ \t]*)?(\d+)[ \t]*(?:번|회)|(\d+)[ \t]*tool[ \t-]*calls?", re.I)  # 「도구 호출 3번」 · 「도구호출 3회」 · 「3 tool calls」
CALLS_UNIT = re.compile(r"(\d+)[ \t]*(?:번|회|times?\b|(?:tool[ \t-]*)?calls?\b)", re.I)  # 「도구 호출 상한: 2026-10-31 기준 3번」 줄의 값: 단위(번 · 회 · tool calls) 바로 앞 숫자
CALLS_LINE = re.compile(r"^[ \t]*(?:약[ \t]*)?(\d+)", re.I)  # 단위가 없는 줄(「도구 호출 상한: 3」)은 줄 머리 숫자
TOKENS = re.compile(r"(\d[\d,]*(?:\.\d+)?)[ \t]*(만|천|억|k|m)?[ \t]*(?:토큰|tokens?)", re.I)  # 「2만 토큰」 · 「1.5만 토큰」 · 「20,000 tokens」 · 「50k tokens」 · 「3000토큰」
TOKEN_UNIT = {"만": 1e4, "천": 1e3, "억": 1e8, "k": 1e3, "m": 1e6}
TOKEN_WORD = re.compile(r"토큰|tokens?", re.I)
CALLS_WORD = re.compile(r"도구[ \t]*호출|tool[ \t-]*calls?", re.I)
PENDING_SECONDS = 3600  # 띄우지 않은 채 남은 상한은 한 시간 뒤 버린다(허락 창에서 거절된 위임 글이 엉뚱한 하위 에이전트에 붙지 않게)
AGENT_SECONDS = 86400


def _load(project):
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return {"pending": [], "agents": {}}  # 위임 상한 기록이 아직 없다
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("pending"), list) and isinstance(data.get("agents"), dict):
            return data
    except (OSError, ValueError, AttributeError) as e:
        raise ValueError(f"{FILE}(위임 상한 기록)이 깨졌거나 읽을 수 없습니다({type(e).__name__}). 이대로 새로 만들면 세던 횟수가 0 으로 돌아가 상한이 말없이 풀리므로 멈춥니다. 사용자께 알려 이 파일을 지워도 되는지 여쭙니다") from e
    raise ValueError(f"{FILE}(위임 상한 기록)의 꼴이 틀립니다. 이대로 새로 만들면 세던 횟수가 0 으로 돌아가 상한이 말없이 풀리므로 멈춥니다. 사용자께 알려 이 파일을 지워도 되는지 여쭙니다")


# shortcut: 기록 파일은 파일 도구 · 셸로 고치지 못하게 core/protect_guard.py 가 지키지만(그 길 밖에서 고치면 셈이 틀어짐), 여러 위임을 나란히 띄우면 상한이 엇갈려 붙을 수 있으며(먼저 기다린 상한이 먼저 붙음), 나란히 도는 도구 호출이 동시에 기록을 쓰면 횟수가 덜 세어질 수 있고, 기록을 쓰지 못하면 세지 않고 지나간다. 첫 도구 호출 전의 하위 에이전트에게는 새 상한을 이어 붙일 수 없다(기록돼 있지 않음 → 기다리는 상한에 쌓지 않으므로 상한 없이 돎). · 토큰 사용량은 훅 입력에 칸이 없지만 하위 에이전트 기록(transcript)을 읽어 잰다(2회차 D19): 위임 글의 사용량 상한 값에 「토큰」 낱말이 있을 때만 상한으로 읽고, 달러 · 퍼센트로 적은 값은 재지 못한다. 이어 가기 SendMessage 의 새 상한(renew)은 `to` 가 기록된 agent_id 와 같은 글자일 때만 붙는다: 이름으로 보내면 붙지 않고 · (`to` 와 agent_id 가 같은 값인지는 확인하지 못했다) 상한이 없는 채로 이어 간다. 위임 글에 도구 호출 상한이 없으면 횟수는 세지 않는다, 고칠 때 = 이름으로 보낸 이어 가기나 상한 없는 위임이 실제로 새는 일이 나올 때(3회차 이후)
def _save(project, data):
    path = os.path.join(project, FILE)
    try:
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except OSError as _err:  # 기록을 쓰지 못하면 세지 않고 지나간다(위 shortcut 에 적은 한계)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("limit_guard:_save", _err, project)
        pass


def read_limits(text):
    """위임 글에서 상한을 읽는다 → {"minutes": 분 또는 None, "calls": 횟수 또는 None, "calls_mentioned": 도구 호출 상한을 말한 줄이 있는지}.
    위임 관문(delegation_guard)과 상한 재기(remember · renew)가 같은 읽기를 쓴다. 줄 머리의 「시간 상한:」 · 「사용량 상한:」 · 「도구 호출 상한:」 줄만 본다."""
    minutes = calls = tokens = None
    mentioned = tokens_mentioned = False
    unreadable_usage = False  # 「사용량 상한」 줄인데 토큰도 도구 호출 횟수도 낱말조차 없고 읽히는 것도 없음(「30만」 · 「5달러」): 재지 못하는데 지나가면 사용자는 그 숫자에서 멈출 줄 안다
    for label, value in LIMIT_LINE.findall(text):
        if label == "시간 상한" and minutes is None:
            m = TIME.search(value)
            if m:
                unit = m.group(2).lower()
                minutes = float(m.group(1)) * (60 if unit == "시간" or unit.startswith(("hour", "hr")) else 1)
        elif label == "사용량 상한":
            mentioned = mentioned or bool(CALLS_WORD.search(value))
            tokens_mentioned = tokens_mentioned or bool(TOKEN_WORD.search(value))
            t = TOKENS.search(value)
            if t and tokens is None:
                tokens = int(float(t.group(1).replace(",", "")) * TOKEN_UNIT.get((t.group(2) or "").lower(), 1))
            m = CALLS_IN_USAGE.search(value)
            if m and calls is None:
                calls = int(m.group(1) or m.group(2))
            if not TOKEN_WORD.search(value) and not CALLS_WORD.search(value) and not t and not m:
                unreadable_usage = True
        elif label != "시간 상한":  # 도구 호출 상한 줄
            mentioned = True
            m = CALLS_UNIT.search(value) or CALLS_LINE.search(value)
            if m and calls is None:
                calls = int(m.group(1))
    return {"minutes": minutes, "calls": calls, "calls_mentioned": mentioned, "tokens": tokens, "tokens_mentioned": tokens_mentioned, "usage_unreadable": unreadable_usage}


def remember(project, text):
    """메인 대화에서 지나간 위임 글의 상한을 기다리는 상한으로 쌓는다(상한이 하나도 없으면 쌓지 않음)."""
    lim = read_limits(text)
    if lim["minutes"] is None and lim["calls"] is None and lim["tokens"] is None:
        return
    data = _load(project)
    now = time.time()
    data["pending"] = [p for p in data["pending"] if now - p.get("at", 0) < PENDING_SECONDS]
    data["pending"].append({"at": now, "minutes": lim["minutes"], "calls": lim["calls"], "tokens": lim["tokens"]})
    _save(project, data)


def is_known(project, agent_id):
    """이 id 의 하위 에이전트에 이미 상한이 붙어 기록돼 있는가."""
    return agent_id in _load(project)["agents"]


# shortcut: 기준값은 새 상한 글을 보낸 순간의 사용량이라(기록을 못 읽으면 다음 호출의 사용량) 그 사이 쓴 양은 새 상한에서 빠지고, 이름으로 보낸 이어 가기(`to` 가 agent_id 와 다름)는 여전히 붙지 않는다, 고칠 때 = 이 틈으로 사용량이 새는 일이 나올 때
def renew(project, agent_id, text, transcript_path=None, session_id=None):
    """이미 기록된 하위 에이전트에게 보낸 새 상한 글: 그 에이전트에 새 상한을 붙이고 시작 시각과 횟수를 다시 센다(기다리는 상한에는 쌓지 않음).
    토큰은 새 상한을 받은 뒤 쓴 양만 잰다(2회차 마감 리뷰 2 중-4): 지금까지 쓴 양을 기준값(tokens_base)으로 적고, 기록을 읽을 수 없으면 그 에이전트의 다음 호출에서 그때까지 쓴 양을 기준으로 삼는다(rebase)."""
    lim = read_limits(text)
    if lim["minutes"] is None and lim["calls"] is None and lim["tokens"] is None:
        return
    data = _load(project)
    if agent_id in data["agents"]:
        rec = {"started": time.time(), "minutes": lim["minutes"], "calls": lim["calls"], "tokens": lim["tokens"], "count": 0}
        if lim["tokens"] is not None:
            base = used_tokens(transcript_path, session_id, agent_id)
            rec["tokens_base"] = base or 0
            if base is None:
                rec["rebase"] = True
        data["agents"][agent_id] = rec
        _save(project, data)


# shortcut: 훅 입력의 transcript_path(메인 기록)에서 하위 에이전트 기록 경로(<세션 id>/subagents/agent-<agent_id>.jsonl)를 짐작해 읽는다 — 이 PC 의 기록 폴더 구조(2026-11-02 실측)를 따른 것이고 Claude Code 문서에 약속된 경로는 아님, 호출마다 기록 전체를 다시 읽고(긴 기록이면 느림), 이어서 도는 하위 에이전트의 이전 사용량은 같은 기록이라 합쳐 세며, 세는 것은 새로 처리한 토큰(입력 + 출력 + 새로 쌓은 캐시)뿐이고 캐시에서 다시 읽은 토큰은 뺀다. · 경로 · 기록 꼴이 맞지 않으면 재지 못하고 지나간다(시간 · 도구 호출 상한은 그대로), 고칠 때 = 실제 훅 입력에서 경로가 어긋난 것이 보일 때
def used_tokens(transcript_path, session_id, agent_id):
    """하위 에이전트 기록에서 지금까지 새로 처리한 토큰 수. 읽을 수 없으면 None."""
    if not isinstance(transcript_path, str) or not transcript_path or not isinstance(agent_id, str) or not agent_id:
        return None
    sid = session_id if isinstance(session_id, str) and session_id else os.path.splitext(os.path.basename(transcript_path))[0]
    path = os.path.join(os.path.dirname(transcript_path), sid, "subagents", f"agent-{agent_id}.jsonl")
    if os.name == "nt" and len(path) >= 240 and not path.startswith("\\\\?\\"):
        path = "\\\\?\\" + os.path.abspath(path)  # 긴 경로(260자 넘음)는 이 머리가 있어야 열린다(실측: 기록 폴더 이름이 길면 열리지 않았음)
    seen = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f):
                try:
                    d = json.loads(line)
                except ValueError as _err:  # 깨진 줄 하나는 건너뛰고 나머지 줄의 토큰을 센다
                    import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
                    error_log.note_broken("limit_guard:used_tokens", _err)
                    continue
                m = d.get("message") if isinstance(d, dict) else None
                u = m.get("usage") if isinstance(m, dict) and m.get("role") == "assistant" else None
                if isinstance(u, dict):
                    seen[m.get("id") or d.get("uuid") or n] = u  # 같은 응답이 여러 줄에 되풀이되면 마지막 줄 하나만
    except OSError as _err:  # 기록을 못 읽으면 None(재지 못함)을 돌려준다 · 시간 · 도구 호출 상한은 그대로 걸린다(함수 설명)
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("limit_guard:used_tokens", _err)
        return None
    return sum(int(u.get(k) or 0) for u in seen.values() for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens"))


def _spent_tokens(agent, transcript_path, session_id, agent_id):
    """새 상한을 받은 뒤 쓴 토큰(기준값 tokens_base 를 뺀 양) · 새 상한을 받을 때 기준값을 못 쟀으면(rebase) 이번 호출의 사용량이 기준값이 된다."""
    used = used_tokens(transcript_path, session_id, agent_id) or 0
    if agent.pop("rebase", False):
        agent["tokens_base"] = used
    return max(0, used - agent.get("tokens_base", 0))


def check(project, agent_id, transcript_path=None, session_id=None):
    """하위 에이전트의 도구 호출 하나 → (결정, 알림 글). 상한이 없거나 안 넘었으면 센 뒤 ("allow", "")."""
    data = _load(project)
    now = time.time()
    data["agents"] = {k: v for k, v in data["agents"].items() if now - v.get("started", 0) < AGENT_SECONDS}
    data["pending"] = [p for p in data["pending"] if now - p.get("at", 0) < PENDING_SECONDS]
    agent = data["agents"].get(agent_id)
    if agent is None:  # 이 하위 에이전트의 첫 도구 호출: 가장 오래 기다린 상한을 붙인다(없으면 상한 없이 등록해 뒤의 위임 글이 중간에 붙지 않게)
        limit = data["pending"].pop(0) if data["pending"] else {}
        agent = data["agents"][agent_id] = {"started": now, "minutes": limit.get("minutes"), "calls": limit.get("calls"), "tokens": limit.get("tokens"), "count": 0}
    over = None
    if agent["minutes"] is not None and now - agent["started"] >= agent["minutes"] * 60:
        over = f"시간 상한({agent['minutes']:g}분)"
    elif agent["calls"] is not None and agent["count"] >= agent["calls"]:
        over = f"도구 호출 상한({agent['calls']}번)"
    elif agent.get("tokens") is not None and _spent_tokens(agent, transcript_path, session_id, agent_id) >= agent["tokens"]:
        over = f"토큰 사용량 상한({agent['tokens']:,}토큰)"
    else:
        agent["count"] += 1
    _save(project, data)
    if over is None:
        return "allow", ""
    return "deny", (f"이 하위 에이전트의 일을 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n"
                    f"무슨 일: 맡길 때 정한 {over}을 넘었습니다.\n"
                    "까닭: 맡기는 글에 적은 상한을 넘으면 일을 멈추고 보고하기로 했기 때문입니다. 사용량이 사용자 몰래 늘어나지 않게 하려는 것입니다.\n"
                    "사용자가 하실 일: AI 가 보고하는 지금까지의 결과를 보시고, 더 이어서 할지 말씀해 주십시오. 이어서 하려면 새 상한과 허락이 필요합니다.\n"
                    "AI 가 할 일: 상한을 넘었으니 일을 멈추고 메인 대화에 지금까지 한 것을 보고합니다. 다른 도구를 더 부르지 않습니다.")
