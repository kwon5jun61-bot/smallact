# -*- coding: utf-8 -*-
"""
경인기독교신문(smallact.kr) GitHub 자동 동기화·배포 스크립트
- origin(https://github.com/kwon5jun61-bot/smallact.git) main 브랜치와 동기화합니다.
- data/.desk_auth.json 은 .gitignore 에 의해 절대 업로드되지 않습니다.

사용법:
  python git_auto_sync.py                # 비대화형 자동 동기화 (publish_article.py / kicn_server.py 호출용)
  python git_auto_sync.py --interactive  # 최초 1회 GitHub 로그인 포함 수동/배치 실행용
  python git_auto_sync.py -m "커밋 메시지"
"""
from __future__ import annotations

import argparse
import datetime
import os
import shutil
import subprocess
import sys
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
KST = datetime.timezone(datetime.timedelta(hours=9))


def find_git() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files\Git\bin\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def _run_git(git: str, args: list[str], interactive: bool = False, stream: bool = False) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    git_dir = str(Path(git).parent)
    cur_path = env.get("PATH", "")
    if git_dir.lower() not in cur_path.lower():
        env["PATH"] = git_dir + os.pathsep + cur_path
    if interactive:
        env.pop("GIT_TERMINAL_PROMPT", None)
        env["GCM_INTERACTIVE"] = "always"
    else:
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GCM_INTERACTIVE"] = "never"
    if stream and interactive:
        return subprocess.run(
            [git, *args],
            cwd=str(WEB_DIR),
            env=env,
        )
    return subprocess.run(
        [git, *args],
        cwd=str(WEB_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def sync_to_github(commit_msg: str | None = None, interactive: bool = False) -> tuple[bool, str]:
    git = find_git()
    if not git:
        return False, "Git이 설치되어 있지 않습니다. (C:\\Program Files\\Git\\cmd\\git.exe 확인 필요)"
    if not (WEB_DIR / ".git").exists():
        return False, "이 폴더에 .git 저장소가 연결되어 있지 않습니다."

    # 1) 안전장치: 비밀번호 파일(.desk_auth.json) 추적 방지
    check_secret = _run_git(git, ["ls-files", "data/.desk_auth.json"], interactive=interactive)
    if check_secret.stdout.strip():
        return False, "보안 중단: data/.desk_auth.json 파일이 Git 추적 대상에 포함되어 있습니다."

    # 2) 변경 사항 스테이징 및 커밋
    add_res = _run_git(git, ["add", "-A"], interactive=interactive)
    if add_res.returncode != 0:
        return False, f"git add 실패: {add_res.stderr.strip()}"

    diff_res = _run_git(git, ["diff", "--cached", "--quiet"], interactive=interactive)
    committed = False
    if diff_res.returncode != 0:
        now_kst = datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
        msg = commit_msg or f"자동 동기화: 홈페이지 기사·날짜·피드 갱신 ({now_kst})"
        c_res = _run_git(git, ["commit", "-m", msg], interactive=interactive)
        if c_res.returncode != 0:
            return False, f"git commit 실패: {(c_res.stderr or c_res.stdout).strip()}"
        committed = True

    # 3) 원격 최신 커밋 pull --rebase --autostash
    pull_res = _run_git(git, ["pull", "--rebase", "--autostash", "origin", "main"], interactive=interactive, stream=interactive)
    if pull_res.returncode != 0:
        detail = ((pull_res.stderr or "") + (pull_res.stdout or "")).strip()
        if "could not read Username" in detail or "Authentication failed" in detail or "403" in detail or "terminal prompts disabled" in detail:
            return False, "GitHub 로그인 인증이 필요합니다. 1_깃허브_자동동기화_배포.bat 파일을 더블클릭해 1회 로그인해 주세요."
        return False, f"git pull 실패: {detail}" if detail else "git pull 실패 (위 창 메시지를 확인해 주세요.)"

    # 4) push origin main
    push_res = _run_git(git, ["push", "origin", "main"], interactive=interactive, stream=interactive)
    if push_res.returncode != 0:
        detail = ((push_res.stderr or "") + (push_res.stdout or "")).strip()
        if "could not read Username" in detail or "Authentication failed" in detail or "403" in detail or "terminal prompts disabled" in detail:
            return False, "GitHub 로그인 인증이 필요합니다. 1_깃허브_자동동기화_배포.bat 파일을 더블클릭해 1회 로그인해 주세요."
        return False, f"git push 실패: {detail}" if detail else "git push 실패 (위 창 메시지를 확인해 주세요.)"

    state = "커밋 후 푸시 완료" if committed else "원격과 최신 상태 동기화 완료"
    return True, f"✅ GitHub(kwon5jun61-bot/smallact) {state} — 1~2분 내 smallact.kr에 자동 반영됩니다."


def main() -> int:
    parser = argparse.ArgumentParser(description="smallact.kr GitHub 자동 동기화")
    parser.add_argument("--interactive", action="store_true", help="브라우저 로그인 창 허용")
    parser.add_argument("-m", "--message", default=None, help="커밋 메시지")
    args = parser.parse_args()

    ok, msg = sync_to_github(commit_msg=args.message, interactive=args.interactive)
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
