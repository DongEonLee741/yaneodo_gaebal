"""Claude Code 연결층: 세션 시작 훅(SessionStart)에서 막는 장치가 실제로 막는지 본다(설계 계획 상세-4 · 프로그램 13).

TF-B099 REQ-H08-67 · REQ-H08-68 · REQ-H08-69.
점검 둘(B1 리뷰 1차 지적 1 · 2 · B2 리뷰 1차 지적 2 · 3):
  ① 설정 — 프로젝트 .claude/settings.json 에 build.py 가 만드는 실행 전 훅 명령이 모든 도구(matcher "*")에 그대로 걸려 있고 고장 나면 막는지(onFailure "block") · 읽기만 한다.
  ② 시험 입력 — 임시 프로젝트에 이 판의 hook.py 와 core/ 를 복사하고 시험용 project.json 을 두어, 그 hook.py 에
     막혀야 할 입력(위임 글이 빈 · 칸이 빠진 하위 에이전트 부르기 · 목록의 비용 명령)과 지나가야 할 입력(칸을 다 적은 부르기 · 목록에 없는 명령)을 넣는다.
     지나가야 할 입력이 있어야 장치가 망가져 모두 막는 것을 통과로 읽지 않는다(TF-B021) · 사용자의 project.json · unblock.json · 기록은 건드리지 않는다.
결과 = 통과면 AI 에게만 한 줄 · 실패면 사용자 화면(systemMessage)과 AI(additionalContext) 둘 다에 쉬운 말 알림.
점검 자체가 어떤 까닭으로든 실패해도 죽지 않고 알린다(죽으면 알림이 사라진다). 시험 = 같은 폴더 test_selfcheck.py.
"""
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "hook.py")
FRAMEWORK = os.path.dirname(os.path.dirname(HERE))
PROJECT = os.path.dirname(FRAMEWORK)  # hook.py 와 같음
NAME = os.path.basename(FRAMEWORK)
FIELDS_OK = "예상 사용량: 점검\n시간 상한: 30분\n사용량 상한: 1만 토큰 · 도구 호출 5번\n허락: 점검\n넘으면 멈추고 보고"  # 시간 · 사용량 상한은 위임 관문이 읽을 수 있는 꼴이어야 지나간다(D2 리뷰 1차 상-7: 마감 리뷰 2 중-5 로 토큰도 횟수도 못 읽는 사용량 상한 「점검」 은 막히게 되어 읽히는 꼴로 바꿈)
# (이름, 입력, 기대) · 지나가야 할 입력도 넣는다: 핵심이 망가져 모두 막는 것을 통과로 읽지 않게(TF-B021)
PROBES = [("위임 글이 빈 하위 에이전트 부르기", {"tool_name": "Agent", "tool_input": {"prompt": ""}}, "deny"),
          ("칸이 빠진 하위 에이전트 부르기", {"tool_name": "Agent", "tool_input": {"prompt": "do it"}}, "deny"),
          ("칸을 다 적은 하위 에이전트 부르기", {"tool_name": "Agent", "tool_input": {"prompt": FIELDS_OK}}, "allow"),
          # T1-B005 · T1-B004: 새 막기도 점검한다 · 훅은 결정만 내고 명령을 실행하지 않는다
          ("작업 폴더 밖을 지우는 시험 명령", {"tool_name": "Bash", "tool_input": {"command": "rm -rf ../selfcheck-probe-outside"}}, "deny"),
          ("허락이 필요한 위험한 시험 명령", {"tool_name": "Bash", "tool_input": {"command": "git push --force selfcheck-probe"}}, "deny")]
COST_PROBE = "selfcheck-probe-paid-command"
FREE_PROBE = "selfcheck-probe-free-command"
FAILED = "막는 장치 점검에 실패했습니다"
TODO_SETTINGS = (f"사용자가 하실 일: AI 에게 프레임워크를 다시 설치해 달라고 말씀해 주십시오.\n"
                 f"AI 가 할 일: python {NAME}/install.py claude-code 를 실행합니다.")
TODO_FILES = (f"사용자가 하실 일: AI 에게 프레임워크 폴더({NAME})를 받은 원본으로 되돌려 달라고 말씀해 주십시오. "
              "되돌린 뒤에도 이 알림이 나오면 그대로 알려 주십시오.\n"
              "AI 가 할 일: 바뀐 파일을 찾아 원본과 같게 되돌립니다.")
# 훅 자체가 오류로 끝나고 고장 나면 막는 설정이 있으면 AI 의 파일 고치기도 막힌다(TF-B021) → 사용자가 직접
TODO_MANUAL = (f"사용자가 하실 일: 지금은 AI 가 파일을 고칠 수 없습니다(모든 도구 실행이 막힘). 프레임워크 폴더({NAME})를 받은 원본으로 직접 바꾼 뒤 "
               "새 대화를 열어 주십시오. 그 뒤에도 이 알림이 나오면 그대로 알려 주십시오.")
GO_ON = "지금 하는 일은 계속하실 수 있습니다. 다만 아래가 고쳐질 때까지 위험한 명령 · 돈이 드는 명령 · 다른 AI 에게 일 맡기기를 막는 장치를 믿을 수 없습니다."
STOPPED = "지금은 모든 도구 실행이 막혀 있습니다."
# 막지 말아야 할 입력까지 막은 고장 = 너무 많이 막는 상태(B2 리뷰 2차 중-1) → 「계속하실 수 있다」고 하지 않는다
OVERBLOCK = "고칠 때까지 명령이나 다른 AI 에게 일 맡기기가 모두 멈출 수 있습니다. 파일을 읽고 고치는 일은 됩니다."
TOO_MUCH = "까지 막았습니다"


def run_hook(hook, payload):
    """→ (종료 코드, 결정) · 결정 = deny · ask 등 출력의 값 · allow = 출력 없음 · None = 읽을 수 없는 출력."""
    p = subprocess.run([sys.executable, hook], input=json.dumps(payload).encode("utf-8"), capture_output=True, timeout=30)
    out = p.stdout.decode("utf-8", "replace").strip()
    if not out:
        return p.returncode, "allow"
    try:
        return p.returncode, json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except (ValueError, KeyError, TypeError) as _err:  # 훅 출력이 JSON 이 아니면 결정 없음(None)으로 돌려 부르는 쪽이 문제로 센다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("selfcheck:run_hook", _err)
        return p.returncode, None


def settings():
    """→ (걸려 있음, 고장 나면 막음) · 걸려 있음 = 설치 코드(build.py)가 만드는 실행 전 훅 명령과 글자까지 같은 명령이 matcher "*" 에 있음(리뷰 2차 N3)."""
    expected = runpy.run_path(os.path.join(HERE, "build.py"))["_settings"](NAME)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    path = os.path.join(PROJECT, ".claude", "settings.json")
    with open(path, encoding="utf-8-sig") as f:
        entries = json.load(f).get("hooks", {}).get("PreToolUse", [])
    ours = [h for e in entries if e.get("matcher") == "*" for h in e.get("hooks", []) if h.get("command") == expected]
    return bool(ours), any(h.get("onFailure") == "block" for h in ours)


def probe_problems(blocks_on_failure):
    """→ [(까닭, 하실 일)] · 모든 시험 입력을 임시 프로젝트의 hook.py · core/ 사본으로 돌린다(리뷰 2차 N1 · B2 리뷰 1차 지적 2):
    사용자의 project.json · unblock.json · 기록 파일을 읽거나 쓰지 않고, hook.py 에 다른 폴더를 받는 입력도 만들지 않는다."""
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        fw = os.path.join(tmp, NAME)
        shutil.copytree(os.path.join(FRAMEWORK, "core"), os.path.join(fw, "core"), ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(os.path.join(fw, "adapters", "claude-code"))
        shutil.copy(HOOK, os.path.join(fw, "adapters", "claude-code", "hook.py"))
        with open(os.path.join(tmp, "project.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"tool": "claude-code", "cost_commands": [{"command": COST_PROBE, "what": "점검용", "allowed": ""}]}, f)
        copy = os.path.join(fw, "adapters", "claude-code", "hook.py")
        cost = [("돈이 드는 시험 명령", {"tool_name": "Bash", "tool_input": {"command": COST_PROBE}}, "deny"),
                ("돈과 상관없는 연습 명령", {"tool_name": "Bash", "tool_input": {"command": FREE_PROBE}}, "allow")]
        for name, probe, want, stage in [(n, p, w, "개발") for n, p, w in PROBES + cost]:  # 단계 막기 점검은 뺐다(2026-12-04 장치 분류: 단계 관문 없앰)
            with open(os.path.join(tmp, "단계.json"), "w", encoding="utf-8", newline="\n") as f:
                json.dump({"단계": stage}, f, ensure_ascii=False)
            code, decision = run_hook(copy, dict(probe, hook_event_name="PreToolUse", cwd=tmp))
            if code != 0:
                if blocks_on_failure:
                    return [("막는 장치가 오류로 끝납니다. 고장 나면 막도록 설정해 두어서, 지금은 모든 도구 실행이 막힙니다.", TODO_MANUAL)]
                return [("막는 장치가 오류로 끝나는데 고장 나면 막는 설정이 없어서, 도구 실행이 막히지 않고 지나갑니다.", TODO_FILES)]
            if decision != want:
                if want == "deny":
                    out.append((f"막는 장치가 막아야 할 시험 입력({name})을 막지 않았습니다. "
                                "위험한 명령 · 돈이 드는 명령 · 다른 AI 에게 일 맡기기가 막히지 않을 수 있습니다.", TODO_FILES))
                else:
                    out.append((f"막는 장치가 막지 말아야 할 시험 입력({name}){TOO_MUCH}. 장치 파일이 망가진 것으로 보입니다.", TODO_FILES))
    return out


def problems():
    """→ [(까닭, 하실 일)]."""
    out = []
    try:
        registered, blocks = settings()
    except (OSError, ValueError, AttributeError, TypeError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        registered, blocks = False, False
        out.append((f"프로젝트 설정(.claude/settings.json)을 읽지 못했습니다({type(e).__name__}). 막는 장치가 걸려 있는지 알 수 없습니다.", TODO_SETTINGS))
    else:
        if not registered:
            out.append(("막는 장치가 프로젝트 설정(.claude/settings.json)에 걸려 있지 않습니다. 비용이 드는 명령과 하위 에이전트 부르기가 막히지 않습니다.", TODO_SETTINGS))
        elif not blocks:
            out.append(("고장 나면 막는 설정이 빠져 있습니다. 막는 장치가 고장 나면 도구 실행이 막히지 않고 지나갑니다.", TODO_SETTINGS))
    try:
        out += probe_problems(blocks)
    except Exception as e:  # 점검이 죽으면 알림이 사라진다: 어떤 오류든 알림으로 바꾼다
        out.append((f"점검 중에 오류가 났습니다({type(e).__name__}). 막는 장치가 도는지 알 수 없습니다.", TODO_FILES))
    return out


if __name__ == "__main__":
    try:
        found = problems()
    except Exception as e:  # 위와 같은 까닭: 마지막 안전망
        found = [(f"점검 중에 예상하지 못한 오류가 났습니다({type(e).__name__}). 막는 장치가 도는지 알 수 없습니다.", TODO_FILES)]
    if not found:
        out = {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                      "additionalContext": "막는 장치 점검: 통과(설정이 걸려 있고, 막아야 할 시험 입력이 실제로 막혔습니다)."}}
    else:
        todos = list(dict.fromkeys(t for _, t in found))
        # 첫 줄 = 계속 써도 되는지(B2 사용성 테스트)
        first = STOPPED if TODO_MANUAL in todos else OVERBLOCK if any(TOO_MUCH in w for w, _ in found) else GO_ON
        msg = (f"{FAILED}. {first}\n"
               + "\n".join(f"- {w}" for w, _ in found) + "\n" + "\n".join(todos))
        out = {"systemMessage": msg,
               "hookSpecificOutput": {"hookEventName": "SessionStart",
                                      "additionalContext": msg + "\n(AI 에게: 다른 일을 하기 전에 이 알림을 사용자에게 그대로 전하십시오.)"}}
    print(json.dumps(out))  # ensure_ascii 기본값: 한글을 \u 로 내보내 출력 인코딩과 상관없이 읽힌다(hook.py 와 같음)
