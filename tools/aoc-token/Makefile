GLYPH_DIR ?= /home/travers/projects/glyph
GLYPHC    ?= $(GLYPH_DIR)/compiler/build/glyphc
STD_DIR   ?= $(GLYPH_DIR)/compiler/std
RT_DIR    ?= $(GLYPH_DIR)/compiler/runtime
CIMPORT   ?= $(GLYPH_DIR)/compiler/tools/cimport.py
CLANG     ?= /home/travers/.local/opt/brew/bin/clang

BUILD_DIR := build

.PHONY: all release asan cimport test clean

all: release

cimport: c/browser_shim.h
	@cd c && python3 -I "$(CIMPORT)" --v2 --name browser_shim browser_shim.h -o browser_shim.cimport.gir

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/aoc_token.c: src/main.glyph src/crypto.glyph c/browser_shim.cimport.gir | $(BUILD_DIR)
	"$(GLYPHC)" --main main --std "$(STD_DIR)" -o $@ src/main.glyph

$(BUILD_DIR)/browser_shim.o: c/browser_shim.c c/browser_shim.h | $(BUILD_DIR)
	gcc -std=c99 -O2 -Wall -Wextra -Werror -Ic -c c/browser_shim.c -o $@

release: $(BUILD_DIR)/aoc-token

$(BUILD_DIR)/aoc-token: $(BUILD_DIR)/aoc_token.c $(BUILD_DIR)/browser_shim.o
	gcc -std=c99 -O2 -ffp-contract=off -I"$(RT_DIR)" -Ic \
		$(BUILD_DIR)/aoc_token.c $(BUILD_DIR)/browser_shim.o "$(GLYPH_DIR)/compiler/build/libglyph_rt.a" \
		-lsqlite3 -ldl -o $@

$(BUILD_DIR)/browser_shim_asan.o: c/browser_shim.c c/browser_shim.h | $(BUILD_DIR)
	"$(CLANG)" -std=c99 -O1 -g -Wall -Wextra -Werror \
		-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer \
		-Ic -c c/browser_shim.c -o $@

asan: $(BUILD_DIR)/aoc-token-asan

$(BUILD_DIR)/aoc-token-asan: $(BUILD_DIR)/aoc_token.c $(BUILD_DIR)/browser_shim_asan.o
	"$(CLANG)" -std=c99 -O1 -g -ffp-contract=off \
		-fsanitize=address,undefined,leak -fno-sanitize-recover=all -fno-omit-frame-pointer \
		-I"$(RT_DIR)" -Ic \
		$(BUILD_DIR)/aoc_token.c $(BUILD_DIR)/browser_shim_asan.o "$(RT_DIR)/glyph_rt.c" \
		-lsqlite3 -ldl -o $@

test: release asan
	$(BUILD_DIR)/aoc-token --self-test
	$(BUILD_DIR)/aoc-token-asan --self-test

clean:
	rm -rf $(BUILD_DIR)
