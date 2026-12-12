CC = gcc
FLEX = flex
BISON = bison
CFLAGS = -std=gnu99
LDLIBS = -lfl

.PHONY: all build test clean

all: build

# syntax.tab.c includes lex.yy.c, so generate the scanner before running Bison.
build:
	$(FLEX) -o lex.yy.c lexical.l
	$(BISON) -d -o syntax.tab.c syntax.y
	$(CC) $(CFLAGS) syntax.tab.c Tree.c semantic.c intercode.c main.c -o parser $(LDLIBS)

# Generate representative IR outputs. Run them separately in the IR simulator.
test: build
	mkdir -p ../result
	for source in ../Test/*.cmm; do \
		name=$$(basename "$$source" .cmm); \
		./parser "$$source" "../result/$$name.ir"; \
	done

clean:
	rm -f parser parser.exe
