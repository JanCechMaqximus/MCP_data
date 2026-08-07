@echo off
REM ============================================================
REM  Instalace Gita MCP serveru na novem pocitaci (Windows)
REM  Staci spustit dvojklikem nebo prikazem: setup.bat
REM ============================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   INSTALACE GITA MCP SERVERU
echo ============================================================
echo.

REM --- Najdi Python (nejdriv launcher "py", pak "python") ---
set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
    where python >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [CHYBA] Python nebyl nalezen.
    echo Nainstaluj Python 3.10+ z https://www.python.org/downloads/
    echo Pri instalaci zaskrtni "Add Python to PATH". Pak spust setup.bat znovu.
    echo.
    pause
    exit /b 1
)
echo [OK] Nalezen Python: %PY%
echo.

REM --- Instalace knihoven ---
echo Instaluji potrebne knihovny...
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [CHYBA] Instalace knihoven selhala. Zkontroluj pripojeni k internetu.
    pause
    exit /b 1
)
echo [OK] Knihovny nainstalovany.
echo.

REM --- Zalozeni .env ze sablony ---
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [OK] Vytvoren soubor .env ze sablony.
    echo      >>> Ted otevri .env a dopln HESLA (a pripadne udaje k databazim). <<<
) else (
    echo [OK] Soubor .env uz existuje - nechavam beze zmeny.
)
echo.

REM --- Vypis konfigurace pro Claude Desktop ---
%PY% vypis_config.py

echo.
echo ============================================================
echo   HOTOVO. Dalsi kroky najdes v README.md
echo ============================================================
pause
