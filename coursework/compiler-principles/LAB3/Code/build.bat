@echo off
setlocal
cd /d "%~dp0"

flex -o lex.yy.c lexical.l
if errorlevel 1 exit /b %errorlevel%

bison -d -o syntax.tab.c syntax.y
if errorlevel 1 exit /b %errorlevel%

gcc -std=gnu99 syntax.tab.c Tree.c semantic.c intercode.c main.c -o parser.exe -lfl
if errorlevel 1 exit /b %errorlevel%

echo Built parser.exe
