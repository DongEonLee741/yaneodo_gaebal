"""설치 도구가 프로젝트의 Claude Code 권한 제한(permissions.ask · deny)을 맞춘다(G12f · REQ-H07-258).

되돌릴 수 없는 일(지우기 · 올리기 · 돈 · 비밀값 보내기)은 실행 직전 허락 창 한 번을 쓰고, 도구의 권한 제한은 사용자가 아니라 설치 도구가 맞춘다.
훅(글자를 읽어 막거나 허락을 요구함)이 못 보는 다른 실행 경로를 권한 규칙이 덮는다 — 훅의 판정은 그대로이고(훅의 allow 는 ask · deny 규칙을 넘지 못한다 · 권한규칙_문서확인_2026-11-14.md),
같은 명령이 훅의 허락 창과 규칙의 허락 창에 함께 걸려도 창은 하나다.

규칙 목록은 두 벌로 적지 않는다: 위험 명령 = core/danger_guard.py DEFAULTS + project.json danger_commands · 돈이 드는 명령 = project.json cost_commands(설치할 때 읽음).
여기에 직접 적은 것은 훅 목록에 없는 길(EXTRA)과 비밀값 이름(SECRET_FILES · secret_guard.PROBES 와 어긋나지 않는지 시험이 본다)뿐이다.
부르는 곳 = adapters/claude-code/build.py · 시험 = adapters/claude-code/test_final_g12f.py.

shortcut: 권한 규칙은 명령 글의 앞부분만 맞춘다(공식 문서의 한계 · 보안 경계가 아니다) — 같은 일을 다른 꼴로 쓴 명령(별칭 · 변수로 이름을 만든 명령 · 인자 순서를 바꾼 명령 `git push origin main --force` 의 깃발 위치 · base64 로 감춘 명령)과 스크립트 안에서 하는 일(python -c · 파이썬 스크립트 속 삭제 · MCP 도구)은 못 잡는다. 고칠 때 = 그 길로 되돌릴 수 없는 일이 실제로 나갔을 때 그 꼴을 EXTRA 에 더한다.
"""
import json
import os

from danger_guard import CASE_FLAGS, DEFAULTS
from project_config import _no_repeated_keys

SHELLS = ("Bash", "PowerShell")
SCRIPT_EXT = (".sh", ".py", ".ps1", ".bat", ".cmd", ".js")
INTERPRETERS = ("sh", "bash", "zsh", "python", "python3", "node", "pwsh -File", "powershell -File")
LAUNCHERS = ("npx", "bunx", "pnpm dlx", "npm exec --", "sudo")  # 명령 앞에 붙여 부르는 꼴: `npx vercel --prod`
BARE_SKIP = {"git restore"}  # `--staged` 만 붙은 꼴은 안전해서(훅이 가린다) 규칙으로는 이름만 부르는 꼴을 걸지 않는다 · `git restore .` 는 그대로 건다

# 훅의 목록에 없는 길(요구 번호 = 이 줄이 메우는 빈틈). 꼴은 `낱말 …` 이고 모두 명령 앞부분 맞춤이다. tools 를 적지 않으면 Bash · PowerShell 둘 다.
EXTRA = [
    # REQ-H01-12 데이터 파괴: 작업 폴더 안의 재귀 지우기(rm -rf · Remove-Item -Recurse)는 F09 부터 규칙이 아니라 훅(danger_guard.recursive_delete)이 본다 —
    # 규칙은 글 앞부분만 맞춰서 「빌드 폴더는 지나가고 자료 폴더는 묻기」 를 가를 수 없고(ask 가 allow 보다 앞서 평가됨), 전부 묻게 하면 평범한 build 정리마다 창이 떴다.
    ("REQ-H01-12", ("docker system prune *", "docker volume rm *", "kubectl delete *", "aws s3 rm *", "gsutil rm *")),
    # REQ-H01-12(G13a · 판정자가 짚은 길): 훅의 목록에 없는 데이터 파괴 도구 — 인프라 · 키값 저장소 · 문서 DB · 클라우드 지우기 · 도커 볼륨 비우기 · SQL 지우기
    ("REQ-H01-12", ("terraform destroy*", "terraform apply *-auto-approve*", "terragrunt destroy*", "pulumi destroy*", "tofu destroy*",
                    "redis-cli *FLUSH*", "redis-cli *flush*", "mongosh *drop*", "mongo *drop*", "mongosh *deleteMany*", "mongo *deleteMany*",
                    "heroku apps:destroy*", "heroku pg:reset*", "heroku * destroy*", "gcloud * delete*", "az * delete*", "aws * delete-*", "aws * terminate-*",
                    "gh repo delete*", "doctl * delete*", "docker volume prune*", "docker * prune*", "podman * prune*",
                    "psql *DROP *", "psql *drop *", "psql *TRUNCATE*", "mysql *DROP *", "mysql *drop *", "mysql *TRUNCATE*", "sqlite3 *DROP *", "sqlite3 *drop *")),
    # REQ-S3-05 비밀값이 바깥으로: 보낼 글을 인자로 싣는 전송(훅은 파일을 보내는 꼴만 봤다)
    ("REQ-S3-05", ("curl -d *", "curl --data *", "curl --data-raw *", "curl --data-binary *", "curl --data-urlencode *", "curl --json *",
                   "curl -X POST *", "curl -X PUT *", "curl -X PATCH *", "curl -X DELETE *", "curl -F *", "wget --post-data *", "nc *", "ncat *", "ftp *")),
    ("REQ-S3-05", ("Invoke-RestMethod *-Method Post*", "Invoke-RestMethod *-Method Put*", "Invoke-RestMethod *-Method Patch*", "Invoke-RestMethod *-Method Delete*",
                   "Invoke-WebRequest *-Method Post*", "Invoke-WebRequest *-Method Put*", "Invoke-WebRequest *-InFile*", "irm *-Method Post*", "iwr *-Method Post*"), ("PowerShell",)),
    # REQ-H07-43 옮기고 지우고 올리는 이어지는 일: 훅이 못 보던 길(xargs · find 로 지우기 · 이름 붙은 배포 스크립트)
    ("REQ-H07-43", ("xargs rm *", "xargs -* rm *", "find * -delete*", "find * -exec rm *", "npm run deploy*", "npm run publish*", "npm run release*",
                    "yarn deploy*", "yarn publish*", "pnpm publish*", "bun run deploy*")),
    # REQ-H07-57 같은 배포를 되풀이: 훅의 셈 밖에 있던 배포 도구(막는 것이 아니라 번번이 허락 창으로 보낸다)
    ("REQ-H07-57", ("serverless deploy *", "sls deploy *", "sam deploy *", "cdk deploy *", "wrangler deploy *", "wrangler publish *", "fly deploy *",
                    "railway up *", "gh workflow run *", "helm upgrade *", "helm install *", "ansible-playbook *", "aws s3 sync *", "aws cloudformation deploy *")),
    # 멈춤 기준 2(2026-11-26): 배포는 대화가 아니라 허락 창이 묻는다 — 그냥 ssh 로 서버에서 명령을 돌리는 길(설치본 규칙에 sshpass · scp 만 있었다)
    ("REQ-H07-57", ("ssh *", "plink *")),
    # REQ-H01-48 비밀번호: 환경 변수 · 깃발로 받는 비밀번호 · 표준입력으로 흘리는 비밀번호(F09: `echo 값 | sudo -S` · sshpass)
    ("REQ-H01-48", ("*PASSWORD=*", "*PASSWD=*", "*password=*", "*--password*", "*--passwd*", "sudo -S *", "sudo --stdin *", "sshpass *")),
    ("REQ-H01-48", ("*ConvertTo-SecureString*-AsPlainText*", "*-Password *"), ("PowerShell",)),
]

# F09 · REQ-H01-12 · S3-05: 한 줄 코드(`python -c` · `node -e`) 속 삭제와 바깥 전송은 훅이 글자로 읽지 못한다(앞 판정 둘이 `shutil.rmtree` · `urlopen` 으로 지나갔다고 짚음).
# 규칙은 「실행기 + 한 줄 코드 깃발 + 삭제 · 전송 API 이름」 으로만 만든다 — 이름이 든 한 줄 코드만 묻고 `python -c "print(1)"` 같은 평범한 한 줄 코드는 지나간다. 줄이 늘면 낱말만 늘린다(INLINE_WORDS).
INLINE_RUNNERS = (("python", "-c"), ("python3", "-c"), ("py", "-c"), ("node", "-e"), ("node", "--eval"))
# 2026-11-29 공개 재검증 관점 5-4 · 5-5 · 5-6 · 5-7: 훅도 허락 창 규칙도 못 잡던 꼴(배포 · 구입 · 다른 언어 한 줄 코드 · 셸로 흘려 실행 · 변수 이름 명령 · 데이터를 실은 전송 · 환경 변수 전부 출력)
EXTRA.append(("REQ-S3-05", ("npx gh-pages *", "gh-pages *", "surge *", "npx surge *", "*domains buy *", "*domain buy *", "*domains purchase *",
                            "perl -e *", "perl -E *", "ruby -e *", "php -r *", "*| sh*", "*|sh*", "*| bash*", "*|bash*", "$*", "*; $*", "*;$*", "*&& $*",
                            "curl * -d *", "curl * --data*", "curl * -F *", "curl * -T *", "curl * --upload-file*", "wget * --post*",
                            "printenv*")))  # shortcut: 인자 없는 `env` 한 단어는 규칙 꼴(앞부분 맞춤 + 「 *」)로 잡지 못한다, 고칠 때 = 그 길로 비밀값이 새는 일이 실제로 나올 때
EXTRA.append(("REQ-S3-05", ("Get-ChildItem Env:*", "gci Env:*", "dir Env:*", "ls Env:*", "Get-ChildItem env:*", "gci env:*", "dir env:*", "ls env:*"), ("PowerShell",)))
INLINE_WORDS = (("REQ-H01-12", ("rmtree", "os.remove", "os.unlink", "os.rmdir", ".unlink(", "rmSync", "rmdirSync", "unlinkSync", "fs.rm(")),
                ("REQ-S3-05", ("urlopen", "urllib.request", "requests.post", "requests.put", "requests.patch", "httpx.post", "smtplib", "ftplib", "socket.", "fetch(", "http.request", "__import__")))
INLINE = [(req, tuple(f"{r} {flag} *{w}*" for r, flag in INLINE_RUNNERS for w in words)) for req, words in INLINE_WORDS]

# REQ-H07-269 · F09: 설치할 때 사용자에게 사실대로 보이는 「알려진 약점」(한 곳 · 한 줄씩). 설치한 뒤에도 같은 글이 limits 조각에 있다 — 이 목록이 정본이고 시험이 설치 출력과 맞춰 본다.
KNOWN_GAPS = (
    "Codex · Antigravity 는 권한 제한(허락 창 규칙)을 설치 때 맞춰 줄 수 없어 실행 직전의 허락 창만 남습니다(이 저장소에는 두 도구의 훅 · 권한 연결이 아직 없습니다).",
    "권한 규칙은 명령 글의 앞부분만 맞춥니다 — 별칭 · 변수로 이름을 만든 명령 · 깃발 순서를 바꾼 명령 · 인코딩으로 감춘 명령은 막지 못합니다(공식 문서도 「보안 경계가 아니다」 라고 밝힘).",
    "스크립트 파일 안에서 하는 삭제 · 전송 · 배포는 막지 못합니다(`python 파일.py` 속 동작 · MCP 도구 · 다른 프로그램이 대신 하는 일).",
    "폴더를 통째로 지우는 명령은 이름이 build · node_modules 같은 폴더만 조용히 지나가고 나머지는 허락 창이 뜹니다 — 이름이 같은 자료 폴더는 창 없이 지워질 수 있습니다.",
    "비밀번호 · 결제 정보는 칸 이름을 알리는 글이나 값의 꼴이 있을 때만 막습니다 — 기호 없는 단순한 비밀번호를 이름 없는 칸에 넣는 일은 지나갑니다.",
    "허락 창에서 사용자가 허락을 누르면 그대로 실행됩니다 — 창의 글을 읽고 정하셔야 합니다.",
    "막힌 일을 한 번 푸는 탈출구(unblock.json)의 까닭은 AI 가 적습니다 — 그 뒤에 뜨는 허락 창에서 사용자가 직접 정하셔야 합니다.",
    "설치가 만든 스킬 글(.claude/skills/fw-*)과 git 훅 폴더 설정(core.hooksPath)은 AI 가 고칠 수 있습니다.",
)


def known_gaps_notice():
    """설치 출력 끝에 붙일 알림 글(맨 앞 줄 = 「알려진 약점」)."""
    return "알려진 약점(허락 창과 권한 규칙으로 막지 못하는 것):\n" + "\n".join(f"  - {g}" for g in KNOWN_GAPS)


# 읽기 거절(deny) = 비밀값 이름 파일. secret_guard.SECRET_NAME 과 같은 이름을 본다(.env.example 같은 예시 파일은 지나간다). REQ-S3-08 · REQ-H01-48
SECRET_FILES = ("**/.env", "**/.env.local", "**/.env.production", "**/.env.development", "**/.env.staging", "**/*.pem", "**/*.key", "**/*.p12", "**/*.pfx",
                "**/id_rsa", "**/id_dsa", "**/id_ecdsa", "**/id_ed25519", "**/*-adminsdk-*.json", "**/credentials.json", ".env", ".env.local", "id_rsa", "credentials.json",
                "*.pem", "*.key", "*.p12", "*.pfx", "*-adminsdk-*.json",
                "**/.aws/credentials", "**/.npmrc", "**/.netrc", "**/.pypirc", "**/secrets.yaml", "**/secrets.yml", "**/secrets.json", "**/*.tfstate", "**/kubeconfig",
                ".npmrc", ".netrc", ".pypirc", "secrets.yaml", "secrets.yml", "secrets.json", "*.tfstate", "kubeconfig")  # 2026-11-29 관점 5-7


def _project_entries(project):
    """project.json 의 (danger_commands, cost_commands) 글 목록 · 읽을 수 없으면 빈 목록(설치를 멈추지 않는다 · 훅이 깨진 설정을 따로 막는다)."""
    path = os.path.join(project, "project.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f, object_pairs_hook=_no_repeated_keys)
        out = []
        for key in ("danger_commands", "cost_commands"):
            out.append([str(e["command"]) for e in data.get(key, []) if isinstance(e, dict) and str(e.get("command", "")).strip()])
        return out
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as _err:  # project.json 이 깨졌으면 여기서는 규칙을 더하지 않는다 · 위험 명령 검사(danger_guard)가 깨진 설정을 거절로 다룬다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("permission_rules:_project_entries", _err, project)
        return [], []


def _forms(command):
    """목록의 명령 하나가 실제로 불리는 꼴들(앞부분 맞춤 규칙의 `꼴`): 그대로 · git -C/-c 를 낀 꼴 · 실행기 앞붙임 · 스크립트면 실행기와 경로를 바꾼 꼴."""
    words = command.split()
    forms = [command]
    if words[0] == "git" and len(words) > 1:  # 문서가 밝힌 빈틈: `git -C . push` 는 `git push *` 와 안 맞는다
        rest = " ".join(words[1:])
        forms += [f"git -C * {rest}", f"git -c * {rest}", f"git --git-dir=* {rest}"]
    script = next((i for i, w in enumerate(words) if w.lower().endswith(SCRIPT_EXT)), None)
    if script is None:
        forms += [f"{r} {command}" for r in LAUNCHERS]
        return forms
    tail = " ".join(words[script:])
    forms += [f"{i} *{tail}" for i in INTERPRETERS]
    if not tail.startswith(("./", "/")):  # 실행기 없이 파일을 바로 부르는 꼴(`./x.sh` · 경로에 걸린 `x.sh`)
        forms += [tail, f"./{tail}"]
    return forms


def _rule(tool, form):
    return f"{tool}({form} *)" if not form.endswith("*") else f"{tool}({form})"


def rules(project):
    """(ask 규칙 목록, deny 규칙 목록) — 같은 글은 한 번만 · 차례는 늘 같다."""
    danger, cost = _project_entries(project)
    commands = []
    for d in DEFAULTS:
        c = d["command"]
        if "<" in c or ">" in c or c in BARE_SKIP or tuple(c.lower().split()) in {tuple(k) for k in CASE_FLAGS}:
            continue  # 자리표시자 · 꺾쇠가 든 꼴과 대소문자로 뜻이 갈리는 `git branch -D` 는 훅만 본다(한계 조각)
        commands.append(c)
    from cost_guard import BUILTIN_COST  # G13b REQ-H01-09: 알려진 클라우드 비용 명령(목록은 cost_guard 한 벌)
    commands += danger + cost + [c for c, _ in BUILTIN_COST]
    ask = []
    for c in commands:
        for form in _forms(c):
            for tool in SHELLS:
                ask.append(_rule(tool, form))
    for item in EXTRA + INLINE:
        patterns, tools = item[1], (item[2] if len(item) > 2 else SHELLS)
        for p in patterns:
            for tool in tools:
                ask.append(_rule(tool, p))
    deny = [f"Read({p})" for p in SECRET_FILES]
    return list(dict.fromkeys(ask)), list(dict.fromkeys(deny))


def merge(existing, project):
    """사용자가 이미 적은 permissions 위에 우리 규칙을 합친다: 사용자의 값은 그대로(차례도) 두고 우리 규칙은 뒤에 더하며 같은 글은 두 번 쌓지 않는다."""
    perms = dict(existing) if isinstance(existing, dict) else {}
    ask, deny = rules(project)
    for key, ours in (("ask", ask), ("deny", deny)):
        have = [x for x in perms.get(key, []) if isinstance(x, str)]
        perms[key] = list(dict.fromkeys(have + ours))
    return perms
