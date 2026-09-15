# Mario Kart Wii custom track build.
#
#   make env       what is installed and what is missing
#   make check     validate the KMP source without building
#   make kmp       compile src/kmp/course.kmp.txt to build/course/course.kmp
#   make szs       full build to dist/<TRACK_NAME>.szs
#   make test      run the kmpc test suite
#   make decode KMP=course.kmp   import a binary KMP as editable text
#   make schema    print the KMP section and field reference
#   make clean     remove build/ and dist/

PYTHON ?= python3
KMPC   := $(PYTHON) tools/kmpc.py
KMP_SRC := src/kmp/course.kmp.txt
STAGE   := build/course

TRACK_NAME := $(shell . ./track.conf && printf '%s' "$$TRACK_NAME")

.PHONY: all env check kmp szs test decode schema clean help

all: szs

help:
	@sed -n '3,10p' Makefile | sed 's/^# \?//'

env:
	@tools/check-env.sh || true

check:
	@$(KMPC) check $(KMP_SRC)

kmp: $(STAGE)/course.kmp

$(STAGE)/course.kmp: $(KMP_SRC) tools/kmpc.py
	@mkdir -p $(STAGE)
	@$(KMPC) encode $(KMP_SRC) -o $@

szs: check
	@tools/build.sh

test:
	@$(PYTHON) -m unittest discover -s tests

# Round-trip a KMP made in a GUI editor back into reviewable text.
decode:
	@test -n "$(KMP)" || { echo "usage: make decode KMP=path/to/course.kmp" >&2; exit 1; }
	@$(KMPC) decode $(KMP) -o $(KMP_SRC)
	@echo "$(KMP_SRC) updated - diff it before committing"

schema:
	@$(KMPC) schema

clean:
	rm -rf build dist
