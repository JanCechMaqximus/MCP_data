@echo off
REM ============================================================
REM  Prepocet CELE historie cache Gity (pomale).
REM  Jen pri prvnim naplneni nebo po zmene vypoctu v gita_cache.py.
REM  Staci dvojklik. Musis byt na VPN.
REM ============================================================
cd /d "%~dp0"

set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
    where python >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [CHYBA] Python nenalezen. Spust nejdriv setup.bat.
    pause
    exit /b 1
)

%PY% naplnit_cache.py --vse
pause
