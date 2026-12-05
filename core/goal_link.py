"""3회차 E4 T3-B001 REQ-H01-01 ~ 04 — 목표 연결 기록과 조회.

목표연결.csv(작업 ID · 목표 · 까닭)에 작업마다 어느 프로젝트 목표를 돕는 일인지 적고(progress.py goal-link), 조회한다(progress.py goal-show).
연결 기록이 없는 작업은 「목표를 이루는 일」로 세지 않고, 그 작업의 끝 표시는 막는다(progress.py task <T-n> 끝).
막는 때 = 구현 차례(구현차례.json)나 다음 단계 동의가 있는 프로젝트이거나 목표연결.csv 가 이미 있는 프로젝트(옛 프로젝트의 흐름은 건드리지 않는다 · work_plan.flow_on).
연결이 맞는지(실제로 목표를 돕는지)는 사람이 본다 — 이 파일은 기록이 있는지만 센다.
"""
import csv
import io
import os
import re

import ledger_io
import tech_decision
import work_plan

FILE = "목표연결.csv"
COLS = ("작업 ID", "목표", "까닭")
GOAL_SECTION = re.compile(r"^##\s*사용자 목표\s*\n(.*?)(?=^##\s|\Z)", re.S | re.M)


def read(project):
    """{작업 ID: 줄} (파일이 없으면 빈 사전)."""
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return {}
    rows = csv.DictReader(io.StringIO(ledger_io.read_text(path), newline=""))
    return {(r.get("작업 ID") or "").strip(): r for r in rows if (r.get("작업 ID") or "").strip()}


# shortcut: 끝 표시 막기는 3회차 흐름을 켠 프로젝트(구현차례.json · 단계동의.json · 목표연결.csv)에서만 걸림 · 연결이 맞는지는 보지 않음, 고칠 때 = 옛 프로젝트에도 걸어야 할 때
def enforced(project):
    """끝 표시를 막고 보고에 보이는 프로젝트인가."""
    return work_plan.flow_on(project) or os.path.exists(os.path.join(project, FILE))


def project_goal(project):
    """구상요약.md 의 「사용자 목표」 글(없으면 빈 글)."""
    try:
        with open(os.path.join(project, "구상요약.md"), encoding="utf-8") as f:
            m = GOAL_SECTION.search(f.read())
    except OSError as _err:  # 구상요약.md 가 없거나 못 읽으면 목적 글이 없는 것(빈 글)이다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("goal_link:project_goal", _err, project)
        return ""
    return m.group(1).strip() if m else ""


def link(project, tid, goal, reason):
    """작업 하나의 연결을 적는다(이미 있으면 바꾼다)."""
    rows = read(project)
    rows[tid] = {"작업 ID": tid, "목표": goal.strip(), "까닭": reason.strip()}
    with open(os.path.join(project, FILE), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows.values())


def is_linked(links, tid):
    row = links.get(tid)
    return bool(row and (row.get("목표") or "").strip() and (row.get("까닭") or "").strip())


def unlinked(project, tasks):
    """연결 기록(목표와 까닭이 모두 든 줄)이 없는 작업 ID 목록."""
    links = read(project)
    return [t.get("작업 ID") for t in tasks if not is_linked(links, (t.get("작업 ID") or "").strip())]


def decision_table(project):
    """설계 계획의 결정 묶음과 구현 중 기술 결정을 [{이름, 상태, 근거}] 로(REQ-H01-02: 후속 작업이 이전에 확정된 결정의 상태와 근거를 본다)."""
    rows = []
    try:
        with open(os.path.join(project, "설계계획.md"), encoding="utf-8") as f:
            rows += [{"이름": b["이름"], "상태": b["칸"].get(tech_decision.KIND_CELL, ""), "근거": b["칸"].get("까닭", "")} for b in tech_decision.parse_blocks(f.read())]
    except OSError as _err:  # 설계계획.md 가 없으면 설계 계획 쪽 결정 묶음이 없는 것으로 보고 아래 줄에서 구현 중 기술 결정만 모은다
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("goal_link:decision_table", _err, project)
        pass
    rows += [{"이름": e["이름"], "상태": e.get("상태", ""), "근거": e.get("까닭", "")} for e in tech_decision.log_entries(project)]
    return rows


def show_lines(project, tasks):
    """goal-show 가 보이는 글 목록: 프로젝트 목표 · 작업마다 연결 · 연결 없는 작업 수 · 결정마다 상태와 근거."""
    links = read(project)
    goal = project_goal(project)
    out = ["프로젝트 목표: " + (goal.replace("\n", " ") if goal else "구상요약.md 에 「사용자 목표」 글이 없습니다")]
    for t in tasks:
        tid = (t.get("작업 ID") or "").strip()
        if is_linked(links, tid):
            out.append(f"  {tid}: 목표를 이루는 일 — {links[tid]['목표']} (까닭: {links[tid]['까닭']})")
        else:
            out.append(f"  {tid}: 목표 연결 기록 없음 — 「목표를 이루는 일」로 세지 않고 끝 표시도 막습니다")
    bare = unlinked(project, tasks)
    out.append(f"목표를 이루는 일: {len(tasks) - len(bare)} / {len(tasks)} · 목표 연결 기록이 없는 작업: {len(bare)}")
    decisions = decision_table(project)
    out.append("확정한 결정(상태와 근거): " + ("없음" if not decisions else ""))
    for d in decisions:
        out.append(f"  - {d['이름']}: 상태 {d['상태'] or '(비어 있음)'} · 근거 {d['근거'] or '(비어 있음)'}")
    empty = [d["이름"] for d in decisions if not d["상태"].strip() or not d["근거"].strip()]
    out.append(f"상태나 근거 칸이 빈 결정: {len(empty)}" + (" — " + " · ".join(empty) if empty else ""))
    out.append("연결이 실제로 목표를 돕는지, 근거가 충분한지는 기록으로 알 수 없어 사람이 봅니다.")
    return out
