@echo off
rem Installs the tkinter-app-kit skill for Claude Code (plain cmd, no PowerShell needed).
rem
rem   install.cmd                    to the user's skills folder  (%USERPROFILE%\.claude\skills)
rem   install.cmd D:\work\my-app     to that project's skills     (D:\work\my-app\.claude\skills)
rem   install.cmd /uninstall         removes it from the user's skills folder
rem
rem An installation that is already there is kept beside the new one as tkinter-app-kit.bak-<number>.
rem Nothing outside the target skills folder is touched; nothing is downloaded.
setlocal EnableExtensions

set "NAME=tkinter-app-kit"
set "SOURCE=%~dp0"
if "%SOURCE:~-1%"=="\" set "SOURCE=%SOURCE:~0,-1%"

if not exist "%SOURCE%\SKILL.md" (
    echo SKILL.md is not beside this script: run install.cmd from inside the %NAME% folder.
    exit /b 1
)

set "SKILLS=%USERPROFILE%\.claude\skills"
set "UNINSTALL="
if /i "%~1"=="/uninstall" set "UNINSTALL=1"
if /i "%~1"=="-uninstall" set "UNINSTALL=1"
if not defined UNINSTALL if not "%~1"=="" (
    if not exist "%~f1\" (
        echo The project folder does not exist: %~f1
        exit /b 1
    )
    set "SKILLS=%~f1\.claude\skills"
)
set "TARGET=%SKILLS%\%NAME%"

if defined UNINSTALL (
    if exist "%TARGET%\" (
        rmdir /s /q "%TARGET%"
        echo Removed %TARGET%
    ) else (
        echo Nothing to remove: %TARGET% does not exist.
    )
    exit /b 0
)

if /i "%SOURCE%"=="%TARGET%" (
    echo The source and the target are the same folder: %TARGET%
    exit /b 1
)

if not exist "%SKILLS%\" mkdir "%SKILLS%"

if exist "%TARGET%\" (
    call :backup
    if errorlevel 1 exit /b 1
)

rem /E every folder, /XD and /XF what is not part of an installed skill, the rest keeps the output short.
robocopy "%SOURCE%" "%TARGET%" /E /XD __pycache__ evals .git /XF install.cmd install.ps1 *.pyc /NFL /NDL /NJH /NP >nul
rem robocopy: 0 to 7 are success, 8 and above are failures.
if errorlevel 8 (
    echo The copy failed: robocopy returned %errorlevel%.
    exit /b 1
)

if not exist "%TARGET%\SKILL.md" (
    echo The copy did not arrive: %TARGET% has no SKILL.md.
    exit /b 1
)
echo Installed to %TARGET%
echo Start a new Claude Code session; the skill is listed as %NAME%.
exit /b 0

:backup
rem The first free number: the date's layout depends on the machine's language, a number does not.
set /a N=1
:nextbackup
set "BACKUP=%TARGET%.bak-%N%"
if exist "%BACKUP%\" (
    set /a N+=1
    goto nextbackup
)
move "%TARGET%" "%BACKUP%" >nul
if errorlevel 1 (
    echo The installation that is there could not be moved aside: %TARGET%
    exit /b 1
)
echo The installation that was there is kept as %BACKUP%
exit /b 0
