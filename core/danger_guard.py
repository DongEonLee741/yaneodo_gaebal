"""위험한 명령을 실행 전에 막거나 허락 창을 띄운다(T1-B004 REQ-H01-12 · cost_guard 와 같은 허락 흐름 · 기본 목록이 있어 설치하면 바로 켜짐).

목록 = 기본 목록(DEFAULTS) + 프로젝트 폴더 project.json 의 danger_commands: [{"command": "python 배포.py", "what": "학교 서버 배포", "allowed": "<허락 기록>"}]
프로젝트 항목의 낱말이 기본 항목과 같으면 기본 항목을 대신한다(what 을 적지 않았으면 기본 항목의 무엇을 씀).
비용 목록(cost_commands)에 맞은 명령 조각은 비켜 준다(비용 쪽 허락 흐름이 이미 허락을 받는다). 2회차 D16: 그 조각에 위험 명령이 이어 붙어 있으면(`vercel deploy && git push --force`) 이어 붙은 조각은 위험 판정을 따른다. 시험 = adapters/claude-code/test_round2_d16.py.
탈출구 = 프로젝트 폴더 unblock.json: {"command": "<막힌 명령 그대로>", "reason": "<사용자 말씀 · 날짜>"} → core/unblock.py 의 release. 탈출구는 허락 기록(allowed)만 대신하고, 맞은 항목마다 안전 확인 기록(safety)이 있어야 다섯 칸 허락 창으로 간다(D1 리뷰 상-3).
결정 = decide(command, project) → ("allow" | "deny" | "ask", 알림 글).
부르는 곳 = adapters/claude-code/hook.py · 시험 = adapters/claude-code/test_hook.py 의 DangerGuard.
2회차 D12(T2-B108 REQ-H10-10 · 11): 기본 목록에 `versions.py restore`(되돌리기)를 더했다 — AI 가 먼저 되돌리지 못하고 허락 · 안전 확인 기록이 있어야 허락 창까지 간다. 시험 = core/test_round2_d12.py.
"""
import json
import os
import re

from cost_guard import _commands, _contains, _entry, _named, _norm
from project_config import _no_repeated_keys
from repo_guard import alias_texts
from shell_words import commands as shell_commands, is_text_only
from unblock import release

# 기본 목록: 설치하면 project.json 없이도 켜져 있다(갈래 = 되돌리기 어려운 변경 · 데이터 파괴 · 운영 배포 · 바깥 전송)
DEFAULTS = [  # loss = 실행하면 무엇이 사라지거나 바뀌는지와 되돌릴 수 있는지(T1-C9 A7 · 막힘 글의 「실행하면」 줄)
    {"command": "git push --force", "what": "되돌리기 어려운 변경(강제로 올리기)",
     "loss": "올라간 기록이 덮어써져 사라집니다. 되돌리기 어렵습니다."},
    {"command": "git push -f", "what": "되돌리기 어려운 변경(강제로 올리기)",
     "loss": "올라간 기록이 덮어써져 사라집니다. 되돌리기 어렵습니다."},
    {"command": "git push --force-with-lease", "what": "되돌리기 어려운 변경(강제로 올리기)",
     "loss": "올라간 기록이 덮어써져 사라질 수 있습니다. 되돌리기 어렵습니다."},
    {"command": "git push", "what": "바깥 전송(저장 기록을 바깥 저장소로 내보냄)",  # T2-B063 REQ-H07-81 · 82
     "loss": "저장한 기록이 바깥 저장소로 나갑니다. 한 번 나간 기록은 되돌리기 어렵습니다."},
    {"command": "gh pr create", "what": "바깥 전송(저장 기록을 바깥 저장소의 풀 리퀘스트로 내보냄)",  # 2회차 마감 리뷰 1 REQ-H07-81: git push 와 같은 허락 · 안전 확인
     "loss": "작업 공간(가지)이 바깥 저장소로 나가 풀 리퀘스트가 열립니다. 한 번 나간 기록은 되돌리기 어렵습니다."},
    {"command": "gh pr merge", "what": "바깥 전송(바깥 저장소의 풀 리퀘스트를 기본 판에 합침)",  # 2026-12-05: 저장 길목이 알림으로 바뀌어 여기서 막는다
     "loss": "바깥 저장소의 기본 판이 바뀝니다. 한 번 합친 기록은 되돌리기 어렵습니다."},
    {"command": "git branch -D", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git checkout -- .", "what": "되돌리기 어려운 변경(작업 내용 버리기)",
     "loss": "저장하지 않은 변경이 모두 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git restore .", "what": "되돌리기 어려운 변경(작업 내용 버리기)",
     "loss": "저장하지 않은 변경이 모두 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git checkout --", "what": "되돌리기 어려운 변경(작업 내용 버리기)",  # D3 리뷰 1차 상-8: 경로를 적은 다른 표기
     "loss": "그 파일의 저장하지 않은 변경이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git checkout -f", "what": "되돌리기 어려운 변경(작업 내용 버리기)",
     "loss": "저장하지 않은 변경이 버려집니다. 되돌릴 수 없습니다."},
    {"command": "git switch --discard-changes", "what": "되돌리기 어려운 변경(작업 내용 버리기)",
     "loss": "저장하지 않은 변경이 버려집니다. 되돌릴 수 없습니다."},
    {"command": "git switch -f", "what": "되돌리기 어려운 변경(작업 내용 버리기)",
     "loss": "저장하지 않은 변경이 버려집니다. 되돌릴 수 없습니다."},
    {"command": "git restore", "what": "되돌리기 어려운 변경(작업 내용 버리기)",  # `--staged` 만 붙은 꼴은 decide 가 뺀다
     "loss": "그 파일의 저장하지 않은 변경이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git reflog expire", "what": "되돌리기 어려운 변경(되살릴 기록 지우기)",
     "loss": "지운 저장을 되살릴 기록(reflog)이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git gc --prune", "what": "되돌리기 어려운 변경(되살릴 수 있는 저장 정리)",
     "loss": "어느 가지에도 없는 저장이 완전히 지워집니다. 되돌릴 수 없습니다."},
    {"command": "git prune", "what": "되돌리기 어려운 변경(되살릴 수 있는 저장 정리)",  # D3 리뷰 2차 상-D
     "loss": "어느 가지에도 없는 저장이 완전히 지워집니다. 되돌릴 수 없습니다."},
    {"command": "git checkout <저장 이름> <경로>", "what": "되돌리기 어려운 변경(파일을 저장된 모습으로 덮어쓰기)",  # 낱말 두 개 이상이 저장 이름 + 경로일 때 decide 가 맞춘다(가지 하나만 적은 전환은 아님)
     "loss": "그 파일의 저장하지 않은 변경이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git branch -d -f", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",  # 깃발을 나눠 쓴 꼴 · `--delete --force` 도 decide 가 이 꼴로 읽는다
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git branch -f -d", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git update-ref -d", "what": "되돌리기 어려운 변경(가지 · 기록 이름 지우기)",
     "loss": "그 이름(가지)이 목록에서 사라집니다. reflog 로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git worktree remove --force", "what": "되돌리기 어려운 변경(작업 공간 폴더 강제로 지우기)",
     "loss": "작업 공간 폴더와 그 안의 저장하지 않은 변경이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git worktree remove -f", "what": "되돌리기 어려운 변경(작업 공간 폴더 강제로 지우기)",
     "loss": "작업 공간 폴더와 그 안의 저장하지 않은 변경이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git branch --delete --force", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git branch --force --delete", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git branch -Df", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git branch -fD", "what": "되돌리기 어려운 변경(작업 공간 강제로 지우기)",
     "loss": "합치지 않은 작업 공간(가지)이 목록에서 사라집니다. 기록(reflog)으로 되살릴 수는 있지만 쉽지 않습니다."},
    {"command": "git revert", "what": "되돌리기(옛 저장의 변경을 거꾸로 적용한 새 저장 만들기)",  # 2회차 D13 상-5 REQ-H10-10 · 11
     "loss": "그 저장이 바꾼 파일이 이전 모습으로 돌아가고 되돌린 내용이 새 저장 하나로 남습니다. 새 저장을 다시 되돌릴 수는 있습니다."},
    {"command": "git show <저장>:<경로> > 파일", "what": "되돌리기(저장해 둔 파일 내용으로 지금 파일을 덮어쓰기)",  # `git show` · `git cat-file` 의 출력을 파일로 보내는 돌림 · decide 가 SHOW_REDIRECT 로 맞춘다
     "loss": "그 파일의 지금 내용이 저장해 둔 내용으로 바뀝니다. 저장하지 않은 변경이 있었다면 사라집니다."},
    {"command": "git stash drop", "what": "되돌리기 어려운 변경(보관해 둔 변경 지우기)",
     "loss": "보관해 둔 변경이 사라집니다. 되돌리기 어렵습니다."},
    {"command": "git stash clear", "what": "되돌리기 어려운 변경(보관해 둔 변경 모두 지우기)",
     "loss": "보관해 둔 변경이 모두 사라집니다. 되돌리기 어렵습니다."},
    {"command": "git reset --hard", "what": "되돌리기 어려운 변경(작업 내용 버리기)",
     "loss": "저장하지 않은 변경이 사라집니다. 되돌릴 수 없습니다."},
    {"command": "git clean", "what": "되돌리기 어려운 변경(지금 파일 지우기)",
     "loss": "git 이 추적하지 않는 파일이 지워집니다. 되돌릴 수 없습니다."},
    {"command": "drop table", "what": "데이터 파괴(표 지우기)",
     "loss": "표와 그 안의 자료가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "drop database", "what": "데이터 파괴(데이터베이스 지우기)",
     "loss": "데이터베이스 전체와 자료가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "truncate table", "what": "데이터 파괴(표 내용 비우기)",
     "loss": "표 안의 자료가 모두 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "mkfs", "what": "데이터 파괴(저장 장치 새로 만들기)",
     "loss": "저장 장치 안의 자료가 모두 사라집니다. 되돌릴 수 없습니다."},
    {"command": "format-volume", "what": "데이터 파괴(드라이브 포맷)",
     "loss": "드라이브 안의 자료가 모두 사라집니다. 되돌릴 수 없습니다."},
    {"command": "diskpart", "what": "데이터 파괴(디스크 구획 바꾸기)",
     "loss": "디스크 구획이 바뀌어 자료가 사라질 수 있습니다. 되돌리기 어렵습니다."},
    {"command": "vercel --prod", "what": "운영 배포(실제 서비스에 올림)",
     "loss": "실제 서비스 화면이 바뀝니다. 이전 판으로 돌리려면 따로 다시 올려야 합니다."},
    {"command": "firebase deploy", "what": "운영 배포(실제 서비스에 올림)",
     "loss": "실제 서비스가 바뀝니다. 이전 판으로 돌리려면 따로 다시 올려야 합니다."},
    {"command": "netlify deploy --prod", "what": "운영 배포(실제 서비스에 올림)",
     "loss": "실제 서비스가 바뀝니다. 이전 판으로 돌리려면 따로 다시 올려야 합니다."},
    {"command": "npm publish", "what": "운영 배포(공개 패키지로 올림)",
     "loss": "누구나 받을 수 있는 공개 패키지가 올라갑니다. 올린 판은 되돌리기 어렵습니다."},
    {"command": "docker push", "what": "운영 배포(이미지를 바깥 저장소에 올림)",
     "loss": "이미지가 바깥 저장소에 올라갑니다. 되돌리려면 저장소에서 따로 지워야 합니다."},
    {"command": "terraform apply", "what": "운영 배포(실제 인프라 바꾸기)",
     "loss": "실제 인프라가 바뀝니다. 되돌리기 어렵습니다."},
    {"command": "versions.py deployed", "what": "운영 배포(운영 중인 버전 바꾸기 기록)",
     "loss": "운영 버전 기록에 「올렸다」가 남습니다. 실제 서버는 바뀌지 않습니다."},
    {"command": "versions.py restore", "what": "되돌리기(지금 판의 파일을 옛 판으로 바꿈)",  # 2회차 D12 T2-B108 REQ-H10-10 · 11
     "loss": "저장하지 않은 변경이 있으면 되돌리기가 거절되지만, 지금 판의 파일이 옛 판의 모습으로 바뀝니다. 되돌린 내용은 새 저장 하나로 남습니다."},
    {"command": "vercel rollback", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",  # 2회차 마감 리뷰 1 REQ-H10-10 · 11: 장애 때 AI 가 가장 먼저 부르는 명령
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "kubectl rollout undo", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "firebase hosting:rollback", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "heroku rollback", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "heroku releases:rollback", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "netlify rollback", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "helm rollback", "what": "되돌리기(운영 중인 서비스를 이전 판으로 돌림)",
     "loss": "실제 서비스가 이전 판으로 바뀝니다. 그 사이에 올린 변경은 서비스에서 빠집니다."},
    {"command": "kubectl apply", "what": "운영 배포(실제 인프라 바꾸기)",
     "loss": "실제 인프라가 바뀝니다. 되돌리기 어렵습니다."},
    {"command": "gh release create", "what": "운영 배포(공개 배포판 만들기)",
     "loss": "누구나 받을 수 있는 공개 배포판이 만들어집니다. 되돌리기 어렵습니다."},
    {"command": "scp", "what": "바깥 전송(파일을 다른 컴퓨터로 보냄)",
     "loss": "파일이 다른 컴퓨터로 나갑니다. 보낸 파일은 되돌릴 수 없습니다."},
    {"command": "sftp", "what": "바깥 전송(파일을 다른 컴퓨터로 보냄)",
     "loss": "파일이 다른 컴퓨터로 나갑니다. 보낸 파일은 되돌릴 수 없습니다."},
    {"command": "curl -T", "what": "바깥 전송(파일을 올림)",
     "loss": "파일이 바깥 서버로 나갑니다. 보낸 파일은 되돌릴 수 없습니다."},
    {"command": "curl --upload-file", "what": "바깥 전송(파일을 올림)",
     "loss": "파일이 바깥 서버로 나갑니다. 보낸 파일은 되돌릴 수 없습니다."},
    {"command": "curl --form", "what": "바깥 전송(양식으로 파일을 올림)",
     "loss": "파일이 바깥 서버로 나갑니다. 보낸 파일은 되돌릴 수 없습니다."},
    {"command": "wget --post-file", "what": "바깥 전송(파일을 올림)",
     "loss": "파일이 바깥 서버로 나갑니다. 보낸 파일은 되돌릴 수 없습니다."},
    # REQ-H01-12(K3): 데이터를 지우는 명령의 같은 갈래 — 클라우드 · 원격 저장소 지우기와 데이터베이스 명령줄 도구의 삭제(`db-delete` 는 아래 _db_wipe 가 맞추는 이름)
    {"command": "aws s3 rm", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 저장소 버전 기록이나 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "aws s3 rb", "what": "데이터 파괴(클라우드 저장소 통째로 지우기)", "loss": "저장소와 안의 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "aws s3api delete-object", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 저장소 버전 기록이나 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "aws s3api delete-objects", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 저장소 버전 기록이나 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "aws s3api delete-bucket", "what": "데이터 파괴(클라우드 저장소 통째로 지우기)", "loss": "저장소가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "gsutil rm", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 저장소 버전 기록이나 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "gsutil rb", "what": "데이터 파괴(클라우드 저장소 통째로 지우기)", "loss": "저장소가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "gcloud storage rm", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 저장소 버전 기록이나 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "gcloud storage buckets delete", "what": "데이터 파괴(클라우드 저장소 통째로 지우기)", "loss": "저장소가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "az storage blob delete", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "az storage blob delete-batch", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "az storage container delete", "what": "데이터 파괴(클라우드 저장소 통째로 지우기)", "loss": "저장소가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "rclone delete", "what": "데이터 파괴(원격 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "rclone deletefile", "what": "데이터 파괴(원격 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "rclone purge", "what": "데이터 파괴(원격 저장소 통째로 지우기)", "loss": "저장소 안의 모든 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "mc rm", "what": "데이터 파괴(오브젝트 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "s3cmd del", "what": "데이터 파괴(클라우드 저장소 파일 지우기)", "loss": "지운 파일이 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "db-delete", "what": "데이터 파괴(데이터베이스 명령줄 도구로 행 · 표 · 자료 지우기)", "loss": "지운 행 · 표 · 자료가 사라집니다. 백업이 없으면 되돌릴 수 없습니다."},
    {"command": "gh gist create", "what": "바깥 전송(공개 메모 만들기)",
     "loss": "메모가 공개 저장소에 올라갑니다. 지워도 이미 본 사람이 있을 수 있습니다."},
    # REQ-H07-257: 돈이 나가는 명령과 비밀값을 바깥 서비스로 보내는 명령도 안전 확인 기록 → 허락 창 한 번(`pay-api` 는 아래 _pay_api 가 맞추는 이름)
    {"command": "stripe charges create", "what": "돈 나감(결제 만들기)", "loss": "카드 결제가 일어나 돈이 나갑니다. 환불은 따로 해야 하고 수수료는 돌아오지 않습니다."},
    {"command": "stripe payment_intents create", "what": "돈 나감(결제 만들기)", "loss": "결제가 만들어져 돈이 나갈 수 있습니다. 환불은 따로 해야 합니다."},
    {"command": "stripe payment_intents confirm", "what": "돈 나감(결제 확정)", "loss": "결제가 확정되어 돈이 나갑니다. 환불은 따로 해야 합니다."},
    {"command": "stripe transfers create", "what": "돈 나감(송금)", "loss": "다른 계정으로 돈이 보내집니다. 되돌리기 어렵습니다."},
    {"command": "stripe payouts create", "what": "돈 나감(출금)", "loss": "잔액이 은행 계좌로 나갑니다. 되돌리기 어렵습니다."},
    {"command": "stripe refunds create", "what": "돈 나감(환불)", "loss": "환불로 돈이 돌려보내집니다. 되돌리기 어렵습니다."},
    {"command": "pay-api", "what": "돈 나감(결제 서비스 주소로 요청 보내기)", "loss": "결제 · 송금이 일어나 돈이 나갈 수 있습니다. 되돌리기 어렵습니다."},
    {"command": "gh secret set", "what": "비밀값 보내기(바깥 저장소에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "vercel env add", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "netlify env:set", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "heroku config:set", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "fly secrets set", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "flyctl secrets set", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "firebase functions:secrets:set", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "gcloud secrets versions add", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    {"command": "aws secretsmanager put-secret-value", "what": "비밀값 보내기(바깥 서비스에 비밀값 등록)", "loss": "비밀값이 바깥 서비스로 나갑니다. 지워도 이미 쓰였을 수 있어 키를 새로 바꿔야 합니다."},
    # REQ-H07-257: 자료 폴더를 통째로 지우거나 자료 파일(.db · .csv 등)을 지우는 명령(`folder-delete` 는 아래 recursive_delete · data_file_delete 가 맞추는 이름)도 안전 확인 기록 → 허락 창 한 번
    {"command": "folder-delete", "what": "데이터 파괴(자료 폴더 · 자료 파일 지우기)",
     "loss": "지운 폴더 · 파일 안의 자료가 사라집니다. 휴지통으로 가지 않아 되돌릴 수 없습니다(git 에 저장해 둔 파일만 되살릴 수 있습니다)."},
    # REQ-H07-257: 바깥 저장소 · 다른 컴퓨터로 올리기(`rsync-remote` 는 아래 _rsync_remote 가 맞추는 이름)
    {"command": "aws s3 cp", "what": "바깥 전송(클라우드 저장소로 올리기)", "loss": "파일이 바깥 저장소로 나갑니다. 공개 저장소면 누구나 볼 수 있고, 같은 이름의 파일은 덮어씁니다."},
    {"command": "aws s3 sync", "what": "바깥 전송(클라우드 저장소로 맞추어 올리기)", "loss": "파일이 바깥 저장소로 나가고 같은 이름의 파일은 덮어씁니다."},
    {"command": "aws s3 mv", "what": "바깥 전송(클라우드 저장소로 옮기기)", "loss": "파일이 바깥 저장소로 나가고 원래 자리의 파일은 사라집니다."},
    {"command": "gsutil cp", "what": "바깥 전송(클라우드 저장소로 올리기)", "loss": "파일이 바깥 저장소로 나가고 같은 이름의 파일은 덮어씁니다."},
    {"command": "gsutil rsync", "what": "바깥 전송(클라우드 저장소로 맞추어 올리기)", "loss": "파일이 바깥 저장소로 나가고 같은 이름의 파일은 덮어씁니다."},
    {"command": "az storage blob upload", "what": "바깥 전송(클라우드 저장소로 올리기)", "loss": "파일이 바깥 저장소로 나가고 같은 이름의 파일은 덮어씁니다."},
    {"command": "az storage blob upload-batch", "what": "바깥 전송(클라우드 저장소로 올리기)", "loss": "파일이 바깥 저장소로 나가고 같은 이름의 파일은 덮어씁니다."},
    {"command": "rclone copy", "what": "바깥 전송(원격 저장소로 올리기)", "loss": "파일이 원격 저장소로 나가고 같은 이름의 파일은 덮어씁니다."},
    {"command": "rclone sync", "what": "바깥 전송(원격 저장소로 맞추어 올리기)", "loss": "파일이 원격 저장소로 나가고, 원격에만 있던 파일은 지워집니다."},
    {"command": "rclone move", "what": "바깥 전송(원격 저장소로 옮기기)", "loss": "파일이 원격 저장소로 나가고 원래 자리의 파일은 사라집니다."},
    {"command": "twine upload", "what": "운영 배포(공개 패키지로 올림)", "loss": "패키지가 공개됩니다. 같은 판 번호로는 다시 올릴 수 없어 되돌리기 어렵습니다."},
    {"command": "rsync-remote", "what": "바깥 전송(파일을 다른 컴퓨터로 보냄)", "loss": "파일이 다른 컴퓨터로 나가고 그쪽의 같은 이름 파일은 덮어씁니다."},
]
LOSS = {tuple(_entry(d)[0]): d["loss"] for d in DEFAULTS}
NO_LOSS = "목록에 실행 결과 설명이 없습니다. AI 가 명령을 읽고 무엇이 바뀌는지 확인해 알려 드립니다."


# 낱말 비교는 소문자로 하므로 -D 와 -d 가 같아진다: 합쳐진 가지만 지우는 안전한 -d 는 지나가게 원문에 대문자 깃발이 있을 때만 맞은 것으로 본다(C1 리뷰 1차 중-13 · T2-B063)
# shortcut: 강제로 지우는 꼴은 다른 깃발과 붙인 꼴(-Dr)을 못 알아보고, `git restore` 는 `--staged` 만 붙은 꼴만 안전하게 보고 줄임 `-S` 는 가리지 못하며, `git prune` 은 낱말 순서로 맞춰 `git remote prune` · `git worktree prune` 도 막는다(오탐 · limits ⑧ ⑩ ⑫), 까닭 = 합쳐 쓴 깃발 · 줄임 깃발 · 낱말 순서 맞추기는 글자마다 뜻이 달라 고치면 다른 명령을 놓칠 위험이 더 크고 여기서는 막는 쪽으로 틀린다(오탐은 탈출구로 풂), 다시 볼 조건 = `git branch -Dr` · `git restore -S` · `git remote prune` 이 실제로 막히거나 놓친 일이 나올 때
CASE_FLAGS = {("git", "branch", "-d"): "-D"}


def _case_matches(command, words):
    flag = CASE_FLAGS.get(tuple(words))
    return flag is None or re.search(rf"(?<![\w-]){flag}(?![\w-])", command) is not None


LONG_FLAGS = {"--force": "-f", "--delete": "-d"}  # D3 리뷰 2차 원칙 ⑨: 긴 깃발은 짧은 깃발로 바꿔 비교한다(`git checkout --force` = `-f`)
CHECKOUT_PATH = tuple(_entry({"command": "git checkout <저장 이름> <경로>"})[0])
NEW_BRANCH_FLAGS = {"-b", "--orphan"}  # 새 가지를 만드는 깃발(낱말이 둘 이상이어도 파일을 덮어쓰지 않음 · 낱말은 소문자로 읽힘)


def _fnorm(words):
    return [LONG_FLAGS.get(w, w) for w in words]


CURL_FORM = tuple(_entry({"command": "curl --form"})[0])  # 파일을 보내는 짧은 꼴(-F · -d @파일 …)도 이 항목의 허락 기록을 쓴다(2회차 마감 리뷰 2 하-9)
CURL_VALUE_SHORT = set("HXouAemxbcDwrtyYzCEKMPQTjUVWZ")  # 값을 받는 curl 짧은 깃발(붙여 쓴 묶음 `-sd` · `-sF` 을 읽다가 여기서 멈춘다)
CURL_DATA_LONG = {"--data", "--data-binary", "--data-ascii", "--data-urlencode", "--json"}  # 값이 `@파일` 이면 파일 내용을 보낸다(--data-raw 는 `@` 가 글자 그대로)
SHOW_REDIRECT = tuple(_entry({"command": "git show <저장>:<경로> > 파일"})[0])
REDIRECT = re.compile(r"(?<![0-9&>])>>?\s*(?P<target>[^\s>&|;]+)")  # 파일로 보내는 돌림(`2>&1` 은 바로 앞이 숫자라 · `>&2` 는 뒤가 & 라 아님)
DISCARD = {"/dev/null", "nul", "$null"}  # 출력을 버리는 곳


# shortcut: 낱말을 shlex 로 나눠 curl 낱말 뒤만 보며 변수 · 명령 치환으로 만든 깃발과 설정 파일(-K · .curlrc)로 적은 깃발은 못 본다, 고칠 때 = 이 틈으로 파일이 나가는 일이 실제로 나올 때
def _curl_sends_file(text):
    """curl 이 파일을 보내는 꼴인가: `-F`(양식 · 붙여 쓴 `-sF` 포함) · `-d @파일` · `-d@파일` · `--data(-binary|-ascii|-urlencode)` · `--json` 의 값이 `@파일`(urlencode 는 `이름@파일` 도)."""
    import shlex
    for part in re.split(r"[;&|\n]+", text):
        try:
            words = shlex.split(part)
        except ValueError:  # 따옴표 짝이 맞지 않으면 띄어쓰기로 낱말을 나눈다
            words = part.split()
        i = next((k for k, w in enumerate(words) if re.sub(r"\.exe$", "", w.replace("\\", "/").rsplit("/", 1)[-1].lower()) == "curl"), None)
        if i is None:
            continue
        args = words[i + 1:]
        for j, a in enumerate(args):
            nxt = args[j + 1] if j + 1 < len(args) else ""
            if a.startswith("--"):
                name, _, value = a.partition("=")
                if name == "--form":
                    return True
                if name in CURL_DATA_LONG:
                    value = value or nxt
                    if value.startswith("@") or (name == "--data-urlencode" and "@" in value):
                        return True
            elif a.startswith("-") and len(a) > 1:
                for k, ch in enumerate(a[1:]):
                    if ch == "F":
                        return True
                    if ch == "d":
                        value = a[k + 2:] or nxt  # `-d@파일` 은 붙여 쓴 값 · `-d @파일` 은 다음 낱말
                        if value.startswith("@"):
                            return True
                        break
                    if ch in CURL_VALUE_SHORT:
                        break
    return False


# shortcut: `git show`/`git cat-file` 이 한 줄에 돌림 기호 `>` 로 파일에 쓰는 꼴만 봄(`git show ... | tee 파일` · `git archive` · `python -c` 로 쓰기 · `git checkout-index` 는 못 봄), 실제로 나오면 목록에 더한다
def _show_to_file(text):
    """`git show <저장>:<경로>` · `git cat-file` 의 출력을 파일로 보내는 돌림이 있는 명령인가(낱말에 `저장:경로` 꼴이 있는 git show, 아니면 git cat-file)."""
    for part in re.split(r"[;&|\n]+", text):
        words = part.replace(">", " > ").split()
        i = next((k for k, w in enumerate(words) if w.rsplit("/", 1)[-1].lower() == "git"), None)
        if i is None:
            continue
        k = i + 1
        while k < len(words) and words[k].startswith("-"):  # git 앞 깃발(`-C 폴더` · `-c 이름=값` 은 값 하나를 더 건너뜀)
            k += 2 if words[k] in ("-C", "-c") else 1
        sub = words[k].lower() if k < len(words) else ""
        spans =[m for m in REDIRECT.finditer(part) if m.group("target").strip("'\"").lower() not in DISCARD]
        if spans and (sub == "cat-file" or (sub == "show" and any(":" in w and not w.startswith("-") for w in words[k + 1:] if w != ">"))):
            return True
    return False


# REQ-H01-12(K3): 데이터베이스 명령줄 도구가 행 · 표를 지우는 글은 도구마다 꼴이 달라(`-e` · `-c` · `-Q` · `--eval` · 파이프로 넘긴 글) 낱말 순서 맞추기로는 못 잡는다 — 도구 이름이 명령 자리에 있고 그 명령(파이프로 받으면 앞 명령의 글도)이 지우는 글을 싣는지 본다.
# shortcut: `drop table|database` 는 위 기본 항목이 따로 잡고 여기는 DELETE FROM · TRUNCATE · deleteMany · .drop() · FLUSHALL · FLUSHDB 만 본다 · `mysql < 파일.sql` 처럼 지우는 글이 파일 속에 있으면 못 보고 `aws s3 sync --delete` · `aws s3 mv` 도 못 본다, 까닭 = 파일 속 글과 옵션 뜻까지 읽으려면 도구마다 문법을 다시 만들어야 하고 여기서는 평범한 명령을 안 막는 쪽을 골랐다, 고칠 때 = 그 길로 자료가 지워진 일이 나올 때
DB_TOOLS = {"mysql", "mariadb", "psql", "sqlite3", "sqlite", "sqlcmd", "osql", "usql", "isql", "mongosh", "mongo", "redis-cli", "cqlsh", "clickhouse-client", "duckdb"}
DB_WIPE = re.compile(r"(?i)\bdelete\s+from\b|\btruncate\b|\bdeletemany\b|\bdeleteone\b|\.drop\b|\bdropdatabase\b|\bflushall\b|\bflushdb\b|\bdrop\s+schema\b")
DB_DELETE = tuple(_entry({"command": "db-delete"})[0])
# REQ-H07-257: 결제 서비스 주소로 보내는 요청(curl · wget · http 로 결제 · 송금 API 를 부름)은 돈이 나가는 명령으로 본다
# shortcut: 아래 주소 목록에 있는 결제 서비스만 보고 요청 방식(POST 등)은 가리지 않는다(조회도 막힘 · 목록 밖 결제 서비스는 못 봄), 고칠 때 = 목록 밖 결제 서비스로 돈이 나간 일이나 조회가 자꾸 막히는 일이 나올 때
PAY_HOSTS = re.compile(r"(?i)\b(?:api\.stripe\.com|api\.tosspayments\.com|api\.iamport\.kr|api\.portone\.io|api(?:-m)?\.paypal\.com|api\.paddle\.com|api\.lemonsqueezy\.com)\b")
HTTP_TOOLS = {"curl", "wget", "http", "https", "xh", "invoke-webrequest", "invoke-restmethod", "iwr", "irm"}
PAY_API = tuple(_entry({"command": "pay-api"})[0])
FOLDER_DELETE = tuple(_entry({"command": "folder-delete"})[0])
RSYNC_REMOTE = tuple(_entry({"command": "rsync-remote"})[0])
# shortcut: `호스트:경로` 꼴 낱말이 있는 rsync 만 본다(받아 오기도 막힘 · ssh 설정 이름만 쓴 꼴도 맞음), 고칠 때 = 받아 오기가 자꾸 막히는 일이 나올 때
REMOTE_ARG = re.compile(r"^(?:[\w.-]+@)?[\w.-]{2,}:(?!//)")  # user@host:경로 · host:경로(한 글자 드라이브 C: 는 아님)


def _rsync_remote(text):
    for c in shell_commands(text):
        if c["name"] == "rsync" and not is_text_only(c) and any(REMOTE_ARG.match(w) for w in c["words"][1:] if not w.startswith("-")):
            return True
    return False
UPLOADS = ("aws s3 cp", "aws s3 sync", "aws s3 mv", "gsutil cp", "gsutil rsync", "az storage blob upload", "az storage blob upload-batch",
           "rclone copy", "rclone sync", "rclone move", "twine upload")  # REQ-H07-257 2026-11-22 에 더한 올리기 항목
MONEY_SECRET = {tuple(_entry(d)[0]) for d in DEFAULTS if (d["what"].startswith(("돈 나감", "비밀값 보내기")) and d["command"] != "pay-api") or d["command"] in UPLOADS}


def _pay_api(text):
    """웹 요청 도구가 결제 서비스 주소를 부르는 명령인가(따옴표 속 글에서 나온 가짜 명령은 뺀다)."""
    for c in shell_commands(text):
        if "in" in c or c["name"] not in HTTP_TOOLS or is_text_only(c):
            continue
        if PAY_HOSTS.search(" ".join(c["words"])):
            return True
    return False


def _db_wipe(text):
    """데이터베이스 명령줄 도구를 부르는 명령이 지우는 글(DB_WIPE)을 함께 싣고 있는가."""
    cmds = [c for c in shell_commands(text) if "in" not in c]  # 따옴표 속 글에서 나온 가짜 명령은 뺀다
    for i, c in enumerate(cmds):
        if c["name"] not in DB_TOOLS or is_text_only(c):
            continue
        body = " ".join(c["words"])
        if c["fed"] and i:
            body = " ".join(cmds[i - 1]["words"]) + " " + body
        if DB_WIPE.search(body):
            return True
    return False


def _checkout_path(commands):
    """`git checkout <저장 이름> <경로>` 꼴(깃발이 아닌 낱말이 둘 이상 · `--` 없음 · 새 가지 만들기 아님)이 든 명령이 있는가."""
    for words in commands:
        if not words or words[0].rsplit("/", 1)[-1] != "git":
            continue
        i = 1
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in ("-c", "-C") else 1
        rest = words[i + 1:]
        if words[i:i + 1] == ["checkout"] and "--" not in rest and not NEW_BRANCH_FLAGS & set(rest) \
                and len([w for w in rest if not w.startswith("-")]) >= 2:
            return True
    return False


def _split_eq(words):
    """`--깃발=값` 낱말을 `--깃발` 과 `값` 둘로 나눈다(목록 항목은 깃발만 적으므로 `git gc --prune=now` 도 맞게)."""
    out = []
    for w in words:
        if w.startswith("--") and "=" in w:
            head, value = w.split("=", 1)
            if value.lower() in ("false", "0", "no", "off"):
                continue  # `--prod=false` 는 깃발을 끈 것이라 그 깃발이 없는 명령으로 읽는다(2회차 마감 리뷰 1: 비용 명령에도 위험 판정을 하게 되며 드러난 오탐)
            out += [head, value] if value else [head]
        else:
            out.append(w)
    return out


def _staged_only(commands):
    """`git restore` 가 든 명령이 모두 올린 것만 내리는 꼴(--staged 가 있고 --worktree · -w 가 없음)인가."""
    seen = False
    for words in commands:
        if _contains(words, ["git", "restore"]):
            seen = True
            opts = [w for w in words if w.startswith("-")]
            if "--staged" not in opts or "--worktree" in opts or any(not o.startswith("--") and "w" in o for o in opts):
                return False
    return seen


def _loss(words):
    return LOSS.get(tuple(words), NO_LOSS)


# 설정 파일을 못 읽으면 cost_guard 와 같은 차례로 모든 명령을 막는다(무슨 일 → 까닭 → 사용자 몫 → AI 몫)
BROKEN = ("고칠 때까지 모든 명령이 멈춥니다. 파일을 읽고 고치는 일은 그대로 할 수 있습니다.\n"
          "까닭: 이 프로젝트의 설정 파일이 깨져서, 명령이 위험한 명령인지 확인할 수 없습니다.\n"
          "사용자가 하실 일: AI 에게 프로젝트 설정 파일을 고쳐 달라고 말씀해 주십시오.\n"
          "AI 가 할 일: {path} 를 읽지 못했습니다({err}). project.json 을 고친 뒤 다시 실행합니다.")


def _read(path):
    """project.json → (danger_commands 원본, cost_commands 원본) · 파일이 없으면 빈 목록."""
    if not os.path.exists(path):
        return [], []
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f, object_pairs_hook=_no_repeated_keys)
    return data.get("danger_commands", []), data.get("cost_commands", [])


def _danger_entry(d):
    try:
        words, what, allowed = _entry(d)
    except ValueError:  # 잘못 적은 칸이 cost_commands 가 아니라 danger_commands 임을 알린다
        raise ValueError(f"danger_commands 항목을 잘못 적음: {d}")
    safety = d.get("safety", "")
    if not isinstance(safety, str):  # 안전 확인 칸은 글이어야 한다(REQ-H01-13)
        raise ValueError(f"danger_commands 항목의 safety 칸을 잘못 적음: {d}")
    return words, what, allowed.strip(), safety.strip()  # 앞뒤 빈칸을 뗀 뒤 비었는지 본다(빈칸뿐인 기록은 기록이 아님 · D1 리뷰 하-1)


def _table(danger_raw):
    """기본 목록 + 프로젝트 목록 → (낱말, 무엇, 허락 기록, 안전 확인 기록). 낱말이 같으면 프로젝트 쪽이 기본을 대신하되 무엇을 안 적었으면 기본의 무엇을 쓴다."""
    table = {}
    for words, what, allowed in [_entry(d) for d in DEFAULTS]:
        table[tuple(words)] = (words, what, allowed, "")
    for words, what, allowed, safety in [_danger_entry(d) for d in danger_raw]:
        table[tuple(words)] = (words, what or table.get(tuple(words), (words, ""))[1], allowed, safety)
    return list(table.values())


def _from(matched, m, field):
    """m 보다 긴 맞은 항목 가운데 field 칸(2 = 허락 기록 · 3 = 안전 확인 기록)이 찬 것의 글 · 없으면 빈 글."""
    return next((p[field] for p in matched if p[field] and _contains(_fnorm(p[0]), _fnorm(m[0]))), "")


FW_NAME = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 안내 글의 프레임워크 폴더 이름


def _plus(words):
    """허락 기록 도구에 줄 명령 이름: 낱말을 `+` 로 잇는다(빈칸으로 쓰면 도구를 부르는 명령 자신이 위험 명령으로 읽혀 막힌다)."""
    return "+".join(words) + ("+" if len(words) == 1 else "")  # 한 낱말(scp)이면 끝에 + 를 붙인다 — 붙이지 않으면 도구를 부르는 명령 글에 그 낱말이 그대로 남아 또 막힌다(2026-12-07 손글씨 풀이)


def _window(matched, found, released=None):
    """허락 창 글 = 다섯 칸(REQ-H01-52): 할 일 · 허락이 필요한 까닭 · 달라지는 점 · 안전 확인 · 허락 여부.
    released = 탈출구로 푼 까닭(있으면 허락 여부 칸이 허락 기록 대신 탈출구 까닭을 말한다 · 안전 확인 칸은 그대로 안전 확인 기록)."""
    names = " · ".join(" ".join(m[0]) for m in matched)
    losses = " ".join(_loss(m[0]) for m in matched)
    safeties = " / ".join(f"{' '.join(m[0])}: {m[3]}" for m in matched)
    records = " / ".join(f"{' '.join(m[0])}: {m[2]}" for m in matched if m[2])
    if released is None:
        permit = f"허락 기록 — {records}. 지금 실행해도 되면 허락을 눌러 주십시오."
    else:  # 탈출구는 허락 기록을 대신할 뿐이다 · 이 명령 안에 진짜 위험 명령이 이어 붙어 있을 수 있으니 창에서 한 번 더 거른다
        permit = (f"탈출구로 이 명령을 한 번 풉니다 — 사용자 말씀: {released}(unblock_log.jsonl 에 남겼습니다)."
                  + (f" 허락 기록 — {records}." if records else "")
                  + " 이 명령 안에 실제로 위험한 명령이 들어 있으면 거절해 주십시오. 지금 실행해도 되면 허락을 눌러 주십시오.")
    return (f"할 일: 위험 명령을 실행합니다: {names}\n"
            f"허락이 필요한 까닭: {found}\n"
            f"달라지는 점: {losses}\n"
            f"안전 확인: 안전 확인 기록 — {safeties}\n"
            f"허락 여부: {permit}")


# F09(REQ-H01-12 · H07-257): 작업 폴더 안의 재귀 지우기(`rm -rf 자료폴더` · `Remove-Item … -Recurse`)는 낱말 목록에 넣을 수 없어(폴더 이름이 제각각) 지나갔다.
# 그래서 위험 낱말 목록과 별개로 「재귀로 지우는 명령인가 + 지울 곳이 다시 만들 수 있는 폴더뿐인가」 를 본다 — 빌드 폴더만 지우는 평범한 명령은 창이 뜨지 않는다.
# shortcut: 폴더 이름이 REGENERABLE 에 있는지만 본다(이름이 같은 사용자 자료 폴더 `build` 는 지나감) · 변수 · 와일드카드 · 명령 치환이 든 대상은 알 수 없어 창으로 보냄 · 다른 언어 안의 지우기(python -c shutil.rmtree)는 못 봄(권한 규칙 INLINE 이 일부 덮음), 고칠 때 = 이름 때문에 사용자 자료가 창 없이 지워지거나 평범한 정리에 창이 자주 뜨는 일이 실제로 나올 때
REGENERABLE = {"build", "dist", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache", ".next", ".nuxt", ".parcel-cache", ".turbo",
               "coverage", "htmlcov", "target", "venv", ".venv", ".tox", "tmp", "temp", ".gradle"}
RECURSIVE_NAMES = {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri", "rimraf"}


def _is_recursive(name, words):
    flags = [w for w in words[1:] if w.startswith(("-", "/"))]
    if name == "rimraf":
        return True
    if name in ("remove-item", "ri"):
        return any(len(f) >= 2 and f.lower().startswith("-r") and "-recurse".startswith(f.lower().split(":", 1)[0]) for f in flags)
    if name in ("rmdir", "rd", "del", "erase"):
        return any(f.lower() == "/s" for f in flags)
    return any(f == "--recursive" or (re.fullmatch(r"-[A-Za-z]+", f) and re.search(r"[rR]", f)) for f in flags)  # rm -r · -R · -rf · --recursive


def _regenerable(target, project=None):
    """지울 곳이 다시 만들 수 있는 폴더(이름이 REGENERABLE) 자신이거나 그 안쪽인가. 앞 조각의 와일드카드(`*/__pycache__`)는 허용하고 변수 · 홈 · 상위(..) · 프로젝트 밖은 아니다.
    프로젝트 안을 가리키는 절대 경로는 프로젝트 기준으로 바꿔 본다(project 를 줬을 때)."""
    t = target.strip("'\"").replace("\\", "/").rstrip("/")
    if project and (t.startswith("/") or re.match(r"^[A-Za-z]:", t)):
        root = os.path.realpath(project).replace("\\", "/").rstrip("/").lower()
        full = os.path.realpath(t).replace("\\", "/")
        if not full.lower().startswith(root + "/"):
            return False
        t = full[len(root) + 1:]
    if not t or re.search(r"[$`%{}~]", t) or t.startswith("/") or re.match(r"^[A-Za-z]:", t) or ".." in t.split("/"):
        return False
    if project and not re.search(r"[*?\[]", t):  # 바로가기(링크)를 지나 다른 폴더를 가리킬 수 있으니 실제 위치로 바꿔 본다
        root = os.path.realpath(project).replace("\\", "/").rstrip("/")
        full = os.path.realpath(os.path.join(project, t)).replace("\\", "/")
        if not full.lower().startswith(root.lower() + "/"):
            return False
        t = full[len(root) + 1:]
    return any(p.lower() in REGENERABLE or p.lower().endswith(".egg-info") for p in t.split("/"))


def recursive_delete(command, project=None):
    """재귀로 지우는 명령 가운데 지울 곳에 다시 만들 수 있는 폴더가 아닌 것이 든 것들의 [(이름, 지울 곳 목록)] · 없으면 빈 목록.
    REQ-H07-257(2026-11-22): 재귀가 아니어도 자료 파일(DATA_EXT)을 지우는 명령도 담는다(다시 만들 수 있는 폴더 안은 뺌)."""
    from delete_guard import delete_targets
    out = []
    for c in shell_commands(command):
        if c["name"] not in RECURSIVE_NAMES or is_text_only(c):
            continue
        targets = delete_targets(c["name"], c["words"])
        if not _is_recursive(c["name"], c["words"]):
            from versions import RECORD_FILES  # 프레임워크 자신의 기록 파일은 뺀다: 명령 창으로 고치거나 지우는 일은 글자로 막지 않고 저장 · 단계 옮김 때 대조한다
            data = [t for t in targets if t.strip("'\"").lower().endswith(DATA_EXT) and not _regenerable(t, project)
                    and os.path.basename(t.strip("'\"").replace("\\", "/")) not in RECORD_FILES]
            if data:
                out.append((c["name"], data))
            continue
        if not targets or any(not _regenerable(t, project) for t in targets):
            out.append((c["name"], targets or ["(앞 명령이 넘겨주는 곳)"]))
    return out


# shortcut: 자료 파일은 확장자로만 가린다(확장자 없는 자료 · 이름을 바꾼 자료는 못 봄 · 평범한 파일 하나 지우기는 지나감), 고칠 때 = 목록 밖 자료 파일이 창 없이 지워진 일이 나올 때
DATA_EXT = (".db", ".sqlite", ".sqlite3", ".csv", ".tsv", ".xlsx", ".xls", ".jsonl", ".parquet", ".sql", ".dump", ".bak", ".hwpx", ".hwp", ".accdb", ".mdb")


def decide(command, project):
    path = os.path.join(project, "project.json")
    try:
        danger_raw, cost_raw = _read(path)
        listed = _table(danger_raw)
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:  # 오류를 사용자께 보일 글로 바꿔 돌려준다(삼키지 않음)
        return "deny", BROKEN.format(path=path, err=e)
    try:
        costs = [_entry(e) for e in cost_raw]
    except (ValueError, AttributeError, KeyError, TypeError) as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("danger_guard:decide", _err, project)
        return "allow", ""  # 비용 목록이 잘못 적혔으면 cost_guard 가 모든 명령을 막는다(여기서는 비켜 준다)
    # 설정한 별칭으로 부른 git 은 풀린 글(git <풀린 명령> …)도 함께 읽는다(D3 리뷰 1차 원칙 ③ · repo_guard 가 풂)
    resolved = alias_texts(command, project)
    full = command + "\n" + resolved if resolved else command
    commands = [_fnorm(_split_eq(words)) for words in _commands(full)]
    # 2회차 D16(REQ-H01-13): 비용 목록에 맞은 명령 조각만 비켜 주고(비용 쪽 허락 흐름이 받음), 이어 붙은 나머지 조각은 위험 판정(허락 + 안전 확인)을 따른다.
    # 2회차 마감 리뷰 1: 비용 목록에 든 조각이어도 위험 목록에도 있으면(firebase deploy 같은 운영 배포) 비켜 주지 않고 위험 판정(허락 + 안전 확인)을 함께 받는다
    commands = [words for words in commands if not any(_contains(words, m[0]) for m in costs) or any(_contains(words, _fnorm(m[0])) for m in listed)]
    if not commands:
        return "allow", ""
    path_checkout = _checkout_path(commands)
    show_to_file = _show_to_file(full)
    curl_file = _curl_sends_file(full)
    db_wipe = _db_wipe(full)
    pay_api = _pay_api(full)
    rsync_remote = _rsync_remote(full)
    found_delete = recursive_delete(command, project)  # F09 · REQ-H07-257: 위험 낱말 목록에 없는 재귀 지우기(자료 폴더 통째로)도 기록 둘 → 실행 직전 허락 창 한 번
    matched = [m for m in listed if (any(_contains(words, _fnorm(m[0])) for words in commands) or (path_checkout and tuple(m[0]) == CHECKOUT_PATH)
                                     or (show_to_file and tuple(m[0]) == SHOW_REDIRECT) or (curl_file and tuple(m[0]) == CURL_FORM) or (db_wipe and tuple(m[0]) == DB_DELETE)
                                     or (pay_api and tuple(m[0]) == PAY_API) or (found_delete and tuple(m[0]) == FOLDER_DELETE)
                                     or (rsync_remote and tuple(m[0]) == RSYNC_REMOTE))
               and _case_matches(full, m[0])]
    if any(m[0][:1] == ["gh"] for m in matched) and not any(c["name"] == "gh" and not is_text_only(c) for c in shell_commands(command)):
        matched = [m for m in matched if m[0][:1] != ["gh"]]  # 2회차 마감 2회째 중-3: 따옴표 속 「gh pr create」 글자(grep · echo · 저장 메시지)는 gh 명령이 아니다 — 진짜 gh 가 없으면 gh 항목은 맞지 않는다
    if not resolved:  # 결함 15(11-24 Codex 전용화): 위험 낱말이 글만 다루는 명령(echo · grep · 저장 메시지 · 스크립트 인자)의 따옴표 속에만 있으면 맞지 않는다 — 셸 · eval · python -c 속 글은 is_text_only 가 실제 명령으로 보므로 그대로 맞는다
        parts = shell_commands(command)
        # 코드 속 글(python -c 의 os.system('git push'))은 「git push」 한 낱말로 쪼개지므로 공백으로 다시 나눠 견준다
        live = [_fnorm(_split_eq([_norm(w) for w in (" ".join(map(str, c["words"])).split() if ("in" in c or "wrapped_by" in c) else c["words"])])) for c in parts if not is_text_only(c)]  # _commands 와 같은 정규화(소문자 · 따옴표)
        special = {CHECKOUT_PATH, SHOW_REDIRECT, CURL_FORM, DB_DELETE, PAY_API, FOLDER_DELETE, RSYNC_REMOTE}  # 낱말이 아니라 따로 찾는 항목
        matched = [m for m in matched if tuple(m[0]) in special or any(_contains(w, _fnorm(m[0])) for w in live)]
    real = {c["name"] for c in shell_commands(command) if "in" not in c and not is_text_only(c)}
    matched = [m for m in matched if tuple(m[0]) not in MONEY_SECRET or m[0][0] in real]  # REQ-H07-257 돈 · 비밀값 항목도 글 속 낱말(저장 메시지 · 찾기 글)이 아니라 그 도구를 실제로 부를 때만
    if _staged_only(commands):  # `git restore --staged x` 는 올린 것만 내릴 뿐 파일 내용을 버리지 않는다
        matched = [m for m in matched if m[0][:2] != ["git", "restore"]]
    if not matched:
        return "allow", ""
    # 허락 기록 · 안전 확인 기록이 없는 맞은 항목은, 그 안에 든 더 긴 맞은 항목의 기록을 물려받는다(git push --force origin main 기록이 git push --force 를 덮음)
    matched = [(m[0], m[1], m[2] or _from(matched, m, 2), m[3] or _from(matched, m, 3)) for m in matched]
    # 허락 기록 또는 안전 확인 기록이 없는 항목이 하나라도 맞으면 막는다(이름만 부른 명령이 같은 이름의 항목 여럿에 맞을 수 있다)
    denied = [m for m in matched if not (m[2] and m[3])]
    lacks_safety = [m for m in matched if not m[3]]  # 안전 확인 기록이 없는 항목: 탈출구로도 풀리지 않는다(탈출구는 허락 기록을 대신할 뿐 · REQ-H01-13 · D1 리뷰 상-3)
    # 맞은 항목을 모두 알린다: 하나만 말하면 이름이 안 나온 위험 명령이 창 한 번으로 실행된다
    found = f"명령 글 안에 실행 전에 사용자 허락이 필요한 명령 {_named([m[:3] for m in matched])}의 낱말이 들어 있습니다."
    if found_delete and any(tuple(m[0]) == FOLDER_DELETE for m in matched):
        found += f" 지울 자료: 「{' · '.join(t for _, ts in found_delete for t in ts)}」(다시 만들 수 있는 build · node_modules 같은 폴더는 묻지 않고 지나갑니다)."
    if not denied:
        return "ask", _window(matched, found)
    released, note = (False, "") if lacks_safety else release(project, "command", command, " · ".join(" ".join(m[0]) for m in matched))
    if released:
        # 지나보내지 않고 다섯 칸 허락 창: 푼 명령 글에 진짜 위험 명령이 이어 붙어 있을 수 있다
        return "ask", _window(matched, found, released=note)
    # 차례 = 무슨 일(첫 줄 · 계속해도 되는지) → 까닭 → 사용자 몫(말하기) → AI 몫(적는 꼴 · 꼴 밖은 탈출구)
    losses = "".join(f"실행하면({' '.join(m[0])}): {_loss(m[0])}\n" for m in denied)
    lacks_permit = [m for m in denied if not m[2]]  # 허락 기록이 없는 항목
    if lacks_permit:
        mine = ("실행해도 되면 그렇게 말씀해 주십시오. 원하지 않으시면 아무 말씀도 하지 않으셔도 됩니다(그대로 멈춰 있습니다). "
                "명령 글에 낱말만 들어 있어 잘못 막힌 것인지는 AI 가 가립니다.")
        # 허락과 안전 확인은 다른 차례다(REQ-H01-13): 말씀을 받으면 allowed 만 적고, 안전 확인은 그다음에 AI 가 따로 한 뒤 safety 를 적는다
        steps = ["1단계(사용자 말씀을 받은 뒤): ①이면 그 말씀이 말씀기록에 남은 뒤 "
                 f"`python {FW_NAME}/core/danger_allow.py allow --command {_plus(lacks_permit[0][0])} --saying <사용자 말씀 번호>` 로 허락을 남깁니다"
                 f"(막힌 항목 {_named([m[:3] for m in lacks_permit])}; 말씀 번호를 모르면 --saying 대신 --record \"<말씀 원문 통째>\"). "
                 "project.json 을 직접 고치지 않습니다(배포와 운영 단계에서는 고칠 수도 없습니다). 도구는 말씀기록에 있는 가장 나중 말씀만 받으므로 말씀을 지어 적을 수 없고, 사용자께 여쭙고 대답을 받은 뒤에 부릅니다. 여기에 안전 확인은 함께 적지 않습니다. "
                 "명령 글에 낱말만 들어 있어 잘못 막힌 것이면(커밋 글 · 찾기 글 등) 사용자께 묻지 않고, 허락 기록 대신 프로젝트 폴더의 unblock.json 에 "
                 '{"command": "<이 명령 그대로>", "reason": "<AI 가 본 까닭>"} 꼴로 적어 다시 부릅니다(허락 창이 한 번 뜹니다). 탈출구는 허락 기록을 대신할 뿐이어서 다음 단계의 안전 확인 기록은 그래도 필요합니다.']
    else:
        mine = "허락은 이미 받으셨습니다. 따로 하실 일은 없습니다. 원하지 않으시면 아무 말씀도 하지 않으셔도 됩니다."
        steps = []
    if lacks_safety:
        steps.append(("2단계(허락과 별도로, AI 가 따로): " if lacks_permit else "") +
                     "안전 확인을 먼저 합니다: 백업이 있는지 · 올릴 대상이 맞는지 · 잃는 것이 없는지를 확인하고, 그 결과를 "
                     f"`python {FW_NAME}/core/danger_allow.py safety --command {_plus(lacks_safety[0][0])} --note \"<확인한 내용>\"` 로 적습니다(항목 {_named([m[:3] for m in lacks_safety])}). "
                     "확인이 안 되면 적지 않고 실행하지 않고 사용자께 알립니다.")
    steps.append("두 기록(허락 · 안전 확인)이 갖춰지면 다시 실행합니다. 실행 바로 전에 한 번 더 여쭙고, 이 명령만 멈춰 있는 동안 다른 일은 계속할 수 있습니다.")
    return "deny", (f"이 명령만 멈췄습니다. 다른 일은 계속하실 수 있습니다.\n무슨 일: {found}\n{losses}"
                    "까닭: 데이터 파괴 · 민감정보 바깥 전송 · 운영 배포 · 되돌리기 어려운 변경은 실행 전에 사용자의 분명한 허락과 AI 의 기술 안전 확인을 따로 받게 되어 있습니다(허락이 안전 확인을 대신하지 않습니다). 아직 실행된 것은 없습니다.\n"
                    + (f"{note}\n" if note else "") +
                    f"사용자가 하실 일: {mine}\n"
                    "AI 가 할 일: " + " ".join(steps))
