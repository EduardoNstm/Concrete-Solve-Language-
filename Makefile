PYTHON ?= python3
GCC ?= gcc
NODE ?= node
SRC_FILE ?= examples/bridge_pier.csol
DIST_DIR := dist
WEB_DIST := $(DIST_DIR)/web

.PHONY: all clean test interpret optimize transpile wasm build serve-web

all: build

clean:
	rm -rf $(DIST_DIR) build

test:
	@echo "==> [1/5] Running ConcreteSolve unit & integration test suite"
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

interpret:
	@echo "==> [2/5] Running OOP Interpreter with step-by-step execution trace"
	@mkdir -p $(DIST_DIR)
	PYTHONPATH=src $(PYTHON) -m concretesolve run $(SRC_FILE) --no-opt --trace | tee $(DIST_DIR)/trace.txt

optimize:
	@echo "==> [3/5] Running AST Optimization Pass (before vs. after)"
	@mkdir -p $(DIST_DIR)
	PYTHONPATH=src $(PYTHON) -m concretesolve optimize $(SRC_FILE) | tee $(DIST_DIR)/optimization_diff.txt

transpile:
	@echo "==> [4/5] Transpiling to C11 and Python 3"
	@mkdir -p $(DIST_DIR)
	PYTHONPATH=src $(PYTHON) -m concretesolve transpile $(SRC_FILE) --target c -o $(DIST_DIR)/bridge_pier.c
	$(GCC) -std=c11 -Wall -Wextra -Werror -o $(DIST_DIR)/bridge_pier $(DIST_DIR)/bridge_pier.c
	@echo "--- C Binary Output ---"
	./$(DIST_DIR)/bridge_pier
	PYTHONPATH=src $(PYTHON) -m concretesolve transpile $(SRC_FILE) --target python -o $(DIST_DIR)/bridge_pier.py
	@echo "--- Python Output ---"
	$(PYTHON) $(DIST_DIR)/bridge_pier.py

wasm:
	@echo "==> [5/5] Generating WebAssembly (.wat + .wasm) and preparing web bundle"
	@mkdir -p $(WEB_DIST)
	PYTHONPATH=src $(PYTHON) -m concretesolve wasm $(SRC_FILE) --wat $(DIST_DIR)/bridge_pier.wat --wasm $(DIST_DIR)/bridge_pier.wasm
	cp web/index.html web/app.js web/styles.css $(DIST_DIR)/bridge_pier.wat $(DIST_DIR)/bridge_pier.wasm $(WEB_DIST)/
	cp $(SRC_FILE) $(WEB_DIST)/bridge_pier.csol
	@echo "--- Node.js WebAssembly Verification ---"
	@$(NODE) -e 'const fs=require("fs"); (async()=>{const b=fs.readFileSync("$(DIST_DIR)/bridge_pier.wasm"); const out=[]; const {instance}=await WebAssembly.instantiate(b,{env:{report:(v)=>out.push(v)}}); const ret=instance.exports.run(); console.log("WASM outputs:", JSON.stringify(out), "| return:", ret);})();'

build: clean test interpret optimize transpile wasm
	@echo ""
	@echo "==> Build complete! Distribution artifacts in $(DIST_DIR)/:"
	@ls -lh $(DIST_DIR) $(WEB_DIST)

serve-web:
	@if [ ! -f "$(WEB_DIST)/bridge_pier.wasm" ]; then $(MAKE) wasm; fi
	@echo "Serving ConcreteSolve Online Compiler at http://localhost:8080"
	PYTHONPATH=src $(PYTHON) -m concretesolve serve --dir $(WEB_DIST) --port 8080

