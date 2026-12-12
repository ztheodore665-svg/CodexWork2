@echo off
setlocal
cd /d "%~dp0"

if not exist ..\result mkdir ..\result

for %%F in (..\Test\*.cmm) do (
    parser.exe "%%F" "..\result\%%~nF.ir"
    if errorlevel 1 exit /b 1
)

echo Generated IR files in ..\result
