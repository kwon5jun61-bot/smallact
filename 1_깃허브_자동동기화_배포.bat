@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=C:\Program Files\Git\cmd;%PATH%"
echo ================================================================
echo   경인기독교신문 (smallact.kr) GitHub 자동 동기화 · 배포
echo   저장소: https://github.com/kwon5jun61-bot/smallact (main)
echo ================================================================
echo.
echo 최초 1회 실행 시 브라우저에 GitHub 로그인 창이 열립니다.
echo kwon5jun61-bot 계정으로 로그인·승인하시면 이후부터 자동 배포됩니다.
echo.
python git_auto_sync.py --interactive
echo.
pause
