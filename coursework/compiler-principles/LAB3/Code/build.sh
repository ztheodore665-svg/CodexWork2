#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
flex -o lex.yy.c lexical.l
bison -d -o syntax.tab.c syntax.y
gcc -std=gnu99 syntax.tab.c Tree.c semantic.c intercode.c main.c -o parser -lfl
