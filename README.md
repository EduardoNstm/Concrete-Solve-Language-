# Minilang Toolchain — ConcreteSolve (`.csol`)

**ConcreteSolve** is a compact educational language and complete language toolchain built for the Capstone Final project. Inspired by civil engineering and construction-site management, it connects **concrete** as a structural material with **concrete syntax** across every stage of a language pipeline: **OOP AST**, **step-by-step Interpreter**, **AST Optimizer**, **Multi-Target Transpiler (C11 & Python 3)**, **WebAssembly (`.wat` + `.wasm`) running in the browser**, and **single-command build automation (`Makefile`)**.

---

## Project Layout

```text
Concrete-Solve-Language-/
├── Makefile                    # Single-command automation (`make build`)
├── README.md                   # Evaluator guide and quickstart
├── report.md                   # Condensed final technical report (12 deliverables)
├── docs/
│   └── language-spec.md        # ConcreteSolve grammar, precedence, and restrictions
├── examples/
│   ├── bridge_pier.csol        # Authorial reference program
│   ├── hello_world.csol        # Minimal example program
│   └── live_demo.csol          # Additional preset blueprint
├── src/concretesolve/
│   ├── __init__.py
│   ├── __main__.py             # Enables `python3 -m concretesolve ...`
│   ├── errors.py               # Structured diagnostic exceptions with line/column
│   ├── ast_nodes.py            # Immutable OOP AST classes + ASTVisitor + format_ast()
│   ├── lexer.py                # Lexical analyzer supporting `#` comments & UTF-8 strings
│   ├── parser.py               # LL(1) recursive-descent parser
│   ├── semantic.py             # Flat-scope, declaration-before-use, i32 & string checks
│   ├── interpreter.py          # OOP AST interpreter with execution trace table
│   ├── optimizer.py            # Constant folding, algebraic identities, dead-branch removal
│   ├── transpiler.py           # Dual-target transpiler emitting C11 and Python 3
│   ├── wasm_codegen.py         # Commented WAT + pure-Python .wasm + Linear Memory strings
│   ├── web_server.py           # HTTP server & safe in-memory `/api/compile` playground API
│   └── cli.py                  # Unified CLI (`ast`, `run`, `optimize`, `transpile`, `wasm`, `serve`)
├── tests/                      # 45 unit & end-to-end integration tests
├── web/                        # Online WebAssembly compiler UI (`index.html`, `app.js`, `styles.css`)
└── evidences/                  # Terminal & browser execution screenshots
```

---

## Quickstart

Use this repository to study how a source program becomes tokens, an AST, optimized code, and executable output. See the [language specification](docs/language-spec.md) and [technical report](report.md).

Install Python 3.10 or later, GNU Make, GCC with C11 support, and Node.js. From the repository root, run the tests and generate the build artifacts:

```bash
make build
```

What `make build` executes automatically into `dist/`:

1. **`make test`** — runs all **45** unit and end-to-end integration tests (`Python`, `GCC`, `Node.js` WASM parity, and web API guards).
2. **`make interpret`** — runs `examples/bridge_pier.csol` on the OOP interpreter with `--trace`, saving `dist/trace.txt`.
3. **`make optimize`** — prints and saves `dist/optimization_diff.txt` (before/after optimization pass).
4. **`make transpile`** — emits `dist/bridge_pier.c` (compiled cleanly with `gcc -std=c11 -Wall -Wextra -Werror`) and `dist/bridge_pier.py`, running both binaries.
5. **`make wasm`** — emits `dist/bridge_pier.wat` and `dist/bridge_pier.wasm` (`118` bytes), bundles web assets in `dist/web/`, and verifies execution via `node`.

To run and inspect the live WebAssembly module in a browser:

```bash
make serve-web
# Open http://localhost:8080 in your browser
```

---

## CLI Usage

```bash
PYTHONPATH=src python3 -m concretesolve ast examples/bridge_pier.csol
PYTHONPATH=src python3 -m concretesolve run examples/bridge_pier.csol --no-opt --trace
PYTHONPATH=src python3 -m concretesolve optimize examples/bridge_pier.csol
PYTHONPATH=src python3 -m concretesolve transpile examples/bridge_pier.csol --target c -o dist/bridge_pier.c
PYTHONPATH=src python3 -m concretesolve transpile examples/bridge_pier.csol --target python -o dist/bridge_pier.py
PYTHONPATH=src python3 -m concretesolve wasm examples/bridge_pier.csol --wat dist/bridge_pier.wat --wasm dist/bridge_pier.wasm
```

All stages enforce identical signed 32-bit integer semantics (`i32`), outputting `[20, 15, 999, 5]` and return value `0` on `examples/bridge_pier.csol`.
