"""Codex 연결층: 지시 파일 AGENTS.md 를 만든다(공통 = adapters/agents_md.py · TF-B110 REQ-S0-02).

shortcut: 지시 파일만 만들고 훅(막는 장치)은 아직 걸지 않는다, Codex 훅은 폴더 신뢰 뒤에만 돌아(F3 cx_run2) 연결층 훅을 만드는 회차에서 신뢰 안내와 함께 건다
부르는 곳 = install.py · 시험 = 구현/test_install_agents.py.
"""
import os
import runpy

_common = runpy.run_path(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agents_md.py"))["build"]
SKILLS_REL = os.path.join('.agents', 'skills')  # 이 도구의 스킬 폴더


def build(framework, project):
    return _common(framework, project, SKILLS_REL)
