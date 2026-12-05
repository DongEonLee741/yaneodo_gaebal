"""시험 파일 판정 한 곳(G6f2 · 리뷰 3 새-하-4).

전에는 repo_guard._is_test_file(대소문자를 가림)과 protect_guard._is_test(가리지 않음)가 따로 있어 `__tests__/a.js` · `Tests/helper.js` 는 어느 쪽에서는 시험 파일이고 어느 쪽에서는 아니었다.
쓰는 곳 = core/repo_guard.py(저장 전 디버그 낱말 검사 · 시험 파일 보호 목록) · core/protect_guard.py(시험 파일 고치기 보호) · core/bug_fix.py · core/work_gate.py(repo_guard 를 거쳐).
이름이 `test_` 로 시작하는 파일로 두지 않았다(시험 파일로 오해되지 않게).
시험 = adapters/claude-code/test_final_g6f2.py 의 OneTestFileJudgement · test_final_g6g.py 의 OneTestFileJudgementKeepsRealTestFiles(G6g: 이름 예외는 같은 폴더에 그 파일의 시험이 있을 때만 · specs 는 안에 시험 이름 파일이 있을 때만).
"""
import fnmatch
import os
import re

TEST_NAMES = ("test_*.py", "*_test.py", "*.test.*", "*.spec.*", "*_test.go", "*_spec.rb")
TEST_DIRS = ("tests", "test", "spec", "__tests__", "__test__")
SPECS_DIR = "specs"  # G6g(리뷰 4 새-하-2): 제품 사양 자료 폴더일 수 있어 안에 시험 이름 파일이 있을 때만 시험 폴더로 친다
_SUFFIX_FORM = re.compile(r"^(.+)_(test|spec)\.[^.]+$")


# shortcut: 이름만으로는 프로그램 이름(latest_test.py)과 시험 파일(shortest_test.py)을 가를 수 없어 기본은 시험 파일로 보고(보호가 빠지지 않게), 같은 폴더에 그 파일 자체의 시험(test_<이름> · <이름 앞부분>_test_test)이 있을 때만 프로그램 이름으로 본다(G6g · 폴더를 모르면 시험 파일),
# 고칠 때 = 프로그램 이름인데 시험 파일로 오판되는 일이 실제로 나올 때
def is_test_name(basename, folder=None):
    """파일 이름만으로 시험 파일인가(대소문자를 가리지 않음). folder(그 파일이 있는 실제 폴더)를 주면 프로그램 이름 예외를 실제 폴더로 본다."""
    name = (basename or "").lower()
    if not any(fnmatch.fnmatch(name, p) for p in TEST_NAMES):
        return False
    m = _SUFFIX_FORM.match(name)
    if m and m.group(1).endswith(m.group(2)) and folder:
        stem, ext = os.path.splitext(name)
        beside = {n.lower() for n in _listdir(folder)}
        if f"test_{name}" in beside or f"{stem}_test{ext}" in beside:  # latest_test.py 옆에 그 시험이 있으면 latest_test.py 는 프로그램
            return False
    return True


def _listdir(folder):
    try:
        return os.listdir(folder)
    except OSError as _err:
        import error_log  # 뜻밖의 오류는 실행 중 오류기록에 남긴다(REQ-H07-71 · 깨진 파일은 남기고 없는 파일은 넘어간다)
        error_log.note_broken("testpath:_listdir", _err)
        return []  # 폴더를 못 읽으면 빈 목록이다 · 그 폴더의 시험 파일 이름을 찾지 못하는 쪽이라 시험 파일로 인정하지 않는다


def _specs_has_tests(folder):
    """specs 폴더 안(두 단계까지)에 시험 이름 파일이 있는가."""
    base = folder.rstrip("/\\").count(os.sep)
    for root, dirs, files in os.walk(folder):
        if root.count(os.sep) - base >= 2:
            dirs[:] = []
        if any(is_test_name(f, root) for f in files):
            return True
    return False


def in_test_dir(folders, project=None):
    """폴더 이름 목록(프로젝트 안 상대 경로의 조각) 가운데 시험 폴더가 있는가(대소문자를 가리지 않음). project 를 주면 specs 폴더는 안에 시험 이름 파일이 있을 때만 센다."""
    for i, f in enumerate(folders):
        low = f.lower()
        if low in TEST_DIRS:
            return True
        if low == SPECS_DIR and project and os.path.isdir(os.path.join(project, *folders[:i + 1])) and _specs_has_tests(os.path.join(project, *folders[:i + 1])):
            return True
    return False


def is_test_file(path, project=None):
    """프로젝트 안 상대 경로(또는 이름)가 시험 파일인가 — 시험 파일 이름이거나 시험 폴더 안에 있다. project 를 주면 프로그램 이름 예외 · specs 폴더를 실제 폴더로 본다."""
    parts = (path or "").replace("\\", "/").split("/")
    folder = os.path.join(project, *parts[:-1]) if project else None
    return is_test_name(parts[-1], folder) or in_test_dir(parts[:-1], project)
