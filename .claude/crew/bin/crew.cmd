@echo off
rem crew launcher (portable): finds agent-crew via %AGENT_CREW_SKILL%, else %USERPROFILE%\.claude\skills\agent-crew
set "S=%AGENT_CREW_SKILL%"
if "%S%"=="" set "S=%USERPROFILE%\.claude\skills\agent-crew"
if not exist "%S%\scripts\crew.py" (echo agent-crew not found at %S% 1>&2 & exit /b 2)
py -3 "%S%\scripts\crew.py" %*
