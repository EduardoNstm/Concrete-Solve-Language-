# Minilang Toolchain — ConcreteSolve (.csol)

**Student:** Eduardo Monte  
**Project:** Capstone Final — Language Toolchain Prototype  
**Language Created:** ConcreteSolve (`.csol`)  
**Repository Directory:** `capstone-final/`

---

## 1. Language Design, Inspiration & Syntax (ConcreteSolve)

**ConcreteSolve** (`.csol`) is an educational imperative language built around a civil-engineering and construction-site analogy—playing on **concrete** as a building material and **concrete syntax** in compiler engineering. Every keyword models a stage of construction management:

| Concept | **ConcreteSolve** Keyword | Equivalent | Construction Analogy |
|---|---|---|---|
| Entry unit | `construction <name> { ... }` | `main() { ... }` | Defines the main construction project |
| Variable declaration | `wall <ident> = <expr>;` | `int32 <ident> = <expr>;` | Builds a named wall holding a signed integer |
| Reassignment | `rework <ident> = <expr>;` | `<ident> = <expr>;` | Modifying an already built wall is *rework* |
| Conditional | `check (<cond>) { ... }` | `if (<cond>) { ... }` | On-site structural inspection |
| Fallback branch | `improvise { ... }` | `else { ... }` | Workaround (*gambiarra*) if inspection fails |
| Iterative loop | `meeting (<cond>) { ... }` | `while (<cond>) { ... }` | Site meeting that repeats while unresolved |
| Console output | `report <expr>;` / `report "text";` | `print(...)` | Emits an `i32` or string status report |
| Line comment | `# ...` | `// ...` | Blueprint annotation |

### Supported Grammar, Operators & Explicit Restrictions

- **Operators & Precedence:** Parentheses `(expr)` and primaries (`integer`, `identifier`) bind tightest, followed by `*`, then `+` and `-` (left-associative), and finally single relational comparisons (`>`, `<`, `==`) inside `check (...)` or `meeting (...)`.
- **Data & Execution Model:** Signed 32-bit two's-complement integer arithmetic (`i32`) across all backends (`-2,147,483,648` to `2,147,483,647`), ensuring identical behavior across Python, C11, and WebAssembly. In addition, `report "..."` accepts UTF-8 string literals (up to `4096` bytes, cleanly escaped across C11, Python, and WebAssembly Linear Memory).
- **Explicit Restrictions:** Single flat variable scope per `construction` block; `wall` declarations hold `i32` values only and cannot be duplicated or nested inside `check`, `improvise`, or `meeting`; division (`/`), modulo (`%`), unary `-`, floats, string variables/concatenation, `>=`/`<=`/`!=`, and `else if` are excluded and rejected with line/column diagnostics.

### Authorial Reference Program (examples/bridge_pier.csol)

```text
# Bridge pier structural material simulation
construction bridge_pier {
    wall spans = 4;
    wall beams_per_span = 2 + 1 * 3;
    wall total_beams = spans * beams_per_span;
    wall reserve = total_beams + 0;

    meeting (reserve > 0) {
        check (reserve == 10) {
            report 999;
        } improvise {
            report reserve;
        }
        rework reserve = reserve - 5;
    }
}
```

---

## 2. Internal Representation (OOP AST)

The frontend (`lexer.py`, `parser.py`, `semantic.py`) lowers `.csol` blueprints into an **immutable Object-Oriented Abstract Syntax Tree** defined in `src/concretesolve/ast_nodes.py`. Every node inherits from `ASTNode`, stores `line`/`column` metadata, and implements `accept(visitor: ASTVisitor)` (including `StringLiteral` for text output in `ReportPrint`). Because all downstream components share this single AST contract, the interpreter, optimizer, transpilers, and WebAssembly generator operate independently over the same verified structure:

```text
ConstructionProgram(
    name='bridge_pier',
    body=[
        WallDeclaration(name='spans', initializer=NumberLiteral(4)),
        WallDeclaration(name='beams_per_span', initializer=BinaryOp('+', NumberLiteral(2), BinaryOp('*', NumberLiteral(1), NumberLiteral(3)))),
        WallDeclaration(name='total_beams', initializer=BinaryOp('*', WallRef('spans'), WallRef('beams_per_span'))),
        WallDeclaration(name='reserve', initializer=BinaryOp('+', WallRef('total_beams'), NumberLiteral(0))),
        MeetingLoop(
            condition=CompareOp('>', WallRef('reserve'), NumberLiteral(0)),
            body=[
                CheckIf(
                    condition=CompareOp('==', WallRef('reserve'), NumberLiteral(10)),
                    then_body=[
                        ReportPrint(expression=NumberLiteral(999))
                    ],
                    improvise_body=[
                        ReportPrint(expression=WallRef('reserve'))
                    ]
                ),
                ReworkAssignment(name='reserve', value=BinaryOp('-', WallRef('reserve'), NumberLiteral(5)))
            ]
        )
    ]
)
```

---

## 3. OOP Interpreter & Step-by-Step Execution Trace

The `Interpreter` class (`src/concretesolve/interpreter.py`) implements `ASTVisitor` over the validated AST. It wraps all arithmetic with `to_i32()`, guards against infinite `meeting` loops via `max_steps`, records `TraceStep` snapshots, and formats a live execution table:

**Interpreter Loop Visitor (`src/concretesolve/interpreter.py`):**

```python
class Interpreter(ASTVisitor):
    def visit_meeting_loop(self, node: MeetingLoop) -> None:
        cond_text = format_expression(node.condition)
        while True:
            result = bool(node.condition.accept(self))
            self._record_step(f"meeting ({cond_text}) -> {str(result).lower()}", node=node)
            if not result:
                break
            self._exec_block(node.body)
```

### Full Execution Trace (examples/bridge_pier.csol)

Executing `PYTHONPATH=src python3 -m concretesolve run examples/bridge_pier.csol --no-opt --trace` outputs `20`, `15`, `999`, `5` (final return value `0`) across 24 steps:

| Step | Statement / Condition | Variable State | Output |
|---|---|---|---|
| 1 | `wall spans = 4` | `{spans: 4}` | — |
| 2 | `wall beams_per_span = 2 + 1 * 3` | `{spans: 4, beams_per_span: 5}` | — |
| 3 | `wall total_beams = spans * beams_per_span` | `{spans: 4, beams_per_span: 5, total_beams: 20}` | — |
| 4 | `wall reserve = total_beams + 0` | `{..., total_beams: 20, reserve: 20}` | — |
| 5 | `meeting (reserve > 0) -> true` | `{..., reserve: 20}` | — |
| 6–7 | `check (reserve == 10) -> false` → `improvise` | `{..., reserve: 20}` | — |
| 8 | `report reserve` | `{..., reserve: 20}` | `20` |
| 9 | `rework reserve = reserve - 5` | `{..., reserve: 15}` | — |
| 10–12 | `meeting -> true`, `check -> false` → `improvise` | `{..., reserve: 15}` | — |
| 13 | `report reserve` | `{..., reserve: 15}` | `15` |
| 14 | `rework reserve = reserve - 5` | `{..., reserve: 10}` | — |
| 15–16 | `meeting (reserve > 0) -> true`, `check -> true` | `{..., reserve: 10}` | — |
| 17 | `report 999` | `{..., reserve: 10}` | `999` |
| 18 | `rework reserve = reserve - 5` | `{..., reserve: 5}` | — |
| 19–21 | `meeting -> true`, `check -> false` → `improvise` | `{..., reserve: 5}` | — |
| 22 | `report reserve` | `{..., reserve: 5}` | `5` |
| 23 | `rework reserve = reserve - 5` | `{..., reserve: 0}` | — |
| 24 | `meeting (reserve > 0) -> false` (loop ends) | `{spans: 4, beams_per_span: 5, total_beams: 20, reserve: 0}` | — |

![Interpreter execution and step-by-step state trace](evidences/02-interpreter-trace.png)

---

## 4. Simple AST Optimization (AST → AST)

Before lowering to target languages or WebAssembly, `Optimizer(ASTVisitor)` (`src/concretesolve/optimizer.py`) transforms the AST using three classic passes: **constant folding** (only folding nonnegative results valid under source literal grammar), **algebraic identity simplification** (`+ 0`, `- 0`, `* 1`, `* 0`), and **constant branch elimination** (`check`/`meeting` with literal comparisons).

| Stage | beams_per_span | reserve | Applied Rules |
|---|---|---|---|
| **Before optimization** | `wall beams_per_span = 2 + 1 * 3;` | `wall reserve = total_beams + 0;` | Original blueprint AST |
| **After optimization** | `wall beams_per_span = 5;` | `wall reserve = total_beams;` | 1. `1 * 3 -> 3`; 2. `2 + 3 -> 5`; 3. `total_beams + 0 -> total_beams` |

**Why semantics are strictly preserved:** expressions in ConcreteSolve are pure (no side effects or function calls), compile-time evaluation reuses exact 32-bit `to_i32()` semantics, and removing `+ 0` is an additive identity over `int32`. Automated unit tests (`test_optimizer.py`) execute both the raw and optimized ASTs to assert identical `outputs`, `final_state`, and `return_value`.

![Before and after AST optimization output](evidences/03-optimization-diff.png)

---

## 5. Multi-Target Transpiler (C11 and Python 3)

`src/concretesolve/transpiler.py` implements `_BaseTranspiler(ASTVisitor)` with two concrete backends—`CTranspiler` (`--target c`) and `PythonTranspiler` (`--target python`)—converting `construction` into a function, `wall`/`rework` into variables, `check`/`improvise` into `if`/`else`, `meeting` into `while`, and `report` into `printf("%d\n", ...)` / `printf("%s\n", ...)` in C11 or `print(...)` in Python 3.

**Generated C11 (`dist/bridge_pier.c`):**

```c
#include <stdint.h>
#include <stdio.h>

static int32_t bridge_pier(void) {
    int32_t spans = 4;
    int32_t beams_per_span = 5;
    int32_t total_beams = spans * beams_per_span;
    int32_t reserve = total_beams;
    while (reserve > 0) {
        if (reserve == 10) {
            printf("%d\n", 999);
        } else {
            printf("%d\n", reserve);
        }
        reserve = reserve - 5;
    }
    return reserve;
}
```

**Interpreter Loop Visitor (`src/concretesolve/interpreter.py`):**

```python
def bridge_pier() -> int:
    spans = 4
    beams_per_span = 5
    total_beams = spans * beams_per_span
    reserve = total_beams
    while reserve > 0:
        if reserve == 10:
            print(999)
        else:
            print(reserve)
        reserve = reserve - 5
    return reserve
```

**Explicit transpiler limitations:** flat single-function scope only, signed 32-bit integer arithmetic (`-fwrapv` recommended in C if intentional wraparound is exercised), empty blocks emit `{}` in C and `pass` in Python, and strings are supported as literals inside `report "..."` without dynamic string concatenation or string variables.

![C11 and Python 3 transpilation, GCC compilation, and CLI error check](evidences/04-transpiler-c-python.png)

---

## 6. WebAssembly Generation (.wat & .wasm), Linear Memory & Online Playground

`src/concretesolve/wasm_codegen.py` lowers the ConcreteSolve AST directly into both human-readable **`.wat`** and valid WebAssembly MVP binary **`.wasm`** (Type, Import, Function, optional Memory, Export, Code, and optional Data sections with ULEB128/SLEB128 encoding, requiring zero external `emcc`/`wat2wasm` installation). For pure integer blueprints like `bridge_pier.csol`, it emits a compact **118-byte** module importing only `(import "env" "report" (func $report (param i32)))`. When a program includes string literals via `report "..."` (such as `hello_construction` in the `"New Blueprint"` preset / `../hello_world.csol`), `wasm_codegen.py` automatically adds **WebAssembly Linear Memory** (`(memory (export "memory") 1)`), packs UTF-8 text into a `(data (i32.const 0) "...")` segment, imports `env.report_str(i32, i32)`, and pushes `(ptr, byte_len)` onto the stack (`330` bytes total). Control-flow `check`/`improvise` lowers to structured `(if (then ...) (else ...))`, and `meeting` lowers to `(block $break_0 (loop $continue_0 ...))` with `br_if $break_0` (depth `1`) and `br $continue_0` (depth `0`):

```wat
(module
  (import "env" "report" (func $report (param i32)))
  (func $bridge_pier (export "run") (result i32)
    (local $spans i32)
    (local $beams_per_span i32)
    (local $total_beams i32)
    (local $reserve i32)
    i32.const 4
    local.set $spans
    i32.const 5
    local.set $beams_per_span
    local.get $spans
    local.get $beams_per_span
    i32.mul
    local.set $total_beams
    local.get $total_beams
    local.set $reserve
    (block $break_0
      (loop $continue_0
        local.get $reserve
        i32.const 0
        i32.gt_s
        i32.eqz
        br_if $break_0
        local.get $reserve
        i32.const 10
        i32.eq
        (if
          (then i32.const 999 call $report)
          (else local.get $reserve call $report)
        )
        local.get $reserve
        i32.const 5
        i32.sub
        local.set $reserve
        br $continue_0
      )
    )
    local.get $reserve
  )
)
```

![Generated WAT inspection and Node.js WebAssembly verification](evidences/05-wat-and-node-wasm.png)

### Interactive Source Editor & Error-Safe Online Compiler (web_server.py + web/)

When launched via `make serve-web` (or `python3 -m concretesolve serve --dir dist/web --port 8080`), `src/concretesolve/web_server.py` serves an interactive online compiler instead of a static page (`web/index.html`, `web/app.js`, `web/styles.css`):

- **Live Source Editor (`.csol`):** Supports typing or pasting custom blueprints with `Tab` indentation, `Ctrl + Enter` compilation shortcut, preset loaders (`Bridge Pier`, `Live Demo`, `New Blueprint` / `hello_construction`), an `Optimize AST` toggle, and **Compile & Run** / **Re-run WASM** controls.
- **In-Memory Multi-Target Compile API (`POST /api/compile`):** Calls `compile_bundle()` in memory to parse, validate, optimize, interpret, transpile (C11 & Python 3), and compile `.wat` / `.wasm` in one request without touching temporary disk files.
- **Browser Runtime & 6-Tab Inspector:** Executes the compiled `.wasm` binary directly via `WebAssembly.instantiate`, decoding numeric `env.report(i32)` and UTF-8 Linear Memory `env.report_str(ptr, len)` via `TextDecoder`, while displaying `WAT`, `Trace`, `Opt Diff`, `C11`, `Python 3`, and `OOP AST`.
- **Hardened User-Error Protection:** Enforces a **64 KB** payload limit (`MAX_REQUEST_BYTES = 65_536`), a **5,000-step** interpreter loop pre-check (`MAX_INTERPRETER_STEPS = 5_000`), and structured HTTP `400`/`413`/`422` JSON diagnostics rendered in an alert banner (`LexError`, `ParseError`, `SemanticError`, `RuntimeLimitError`) so malformed code or infinite loops never crash the server or erase user edits.

![ConcreteSolve Online Playground compiling and executing hello_construction in Firefox via WebAssembly Linear Memory](evidences/06-browser-wasm.png)

---

## 7. Build Automation (Makefile) & Test Verification

The entire workflow is automated by `Makefile` into reproducible distribution artifacts inside `dist/`:

- **Evaluator single commands:** `make build` (full pipeline verification) and `make serve-web` (launches the Online Playground on `http://localhost:8080`).
- **Pipeline executed by `make build`:** `clean` → `test` (**45/45** unit & integration tests across AST, frontend, interpreter, optimizer, GCC C11, Python 3, Node.js WASM with Linear Memory, CLI, and `web_server.py` API guards) → `interpret` (`dist/trace.txt`) → `optimize` (`dist/optimization_diff.txt`) → `transpile` (`dist/bridge_pier.c`, compiled binary `dist/bridge_pier`, `dist/bridge_pier.py`) → `wasm` (`dist/bridge_pier.wat`, `dist/bridge_pier.wasm`, and self-contained `dist/web/`).

![Full test suite (45 tests OK) and dist/ artifact layout](evidences/01-build-and-tests.png)

---

## 8. Technical Reflection & Course Concept Connections

1. **Which stage was hardest: interpreting, transpiling, or compiling to WebAssembly?**  
   Compiling to **WebAssembly** was the most demanding stage. Interpreting and transpiling to C or Python could lean directly on host control flow (`if`, `while`) and expression trees, whereas WebAssembly requires flattening every expression into post-order stack operations, lowering `meeting` loops into structured `(block $break (loop $continue ...))` frames with exact relative branch depths (`br_if 1` vs. `br 0`), encoding MVP binary sections with ULEB128/SLEB128 varints, and laying out **Linear Memory** `(data ...)` segments so `(ptr, len)` string slices decode cleanly in JavaScript (`TextDecoder`) and Node.js.

2. **Advantages and disadvantages of each approach:**  
   - **Interpreter:** Best observability (24-step variable trace and safe loop step caps) and rapid iteration, at the cost of AST traversal overhead on every loop iteration.  
   - **Transpiler (C11 / Python 3):** Reuses mature compilers (`gcc -Wall -Wextra -Werror`) and readable target debugging, though subtle semantic mismatches (like C signed overflow vs. Python arbitrary precision) must be handled deliberately.  
   - **WebAssembly (.wat / .wasm):** Compact portable binary (**118 bytes** arithmetic-only; **330 bytes** with UTF-8 Linear Memory strings) with sandboxed near-native execution in browsers and Node.js, traded for lower-level stack and memory encoding complexity.

3. **Which part most resembles Babel conceptually?**  
   The **Parser → OOP AST (`ASTVisitor`) → Optimizer → Transpiler** pipeline mirrors Babel directly. Just as Babel parses source code into an AST, runs visitor plugins (`AST -> AST`) to desugar or optimize syntax, and emits code through `@babel/generator`, ConcreteSolve visits immutable `ASTNode` subclasses to fold constants in `Optimizer` before emitting C11 or Python 3.

4. **What is the role of build tools or bundlers in this workflow?**  
   Without automation, testing, optimizing, compiling C with GCC, encoding `.wasm`, and copying web assets into `dist/web/` would require brittle manual commands. `Makefile` encapsulates the dependency graph behind `make build`, fulfilling the same orchestration role as frontend bundlers (Vite/Webpack) that coordinate Babel transforms, `.wasm` loading, and distribution packaging.

5. **Paradigms (OOP, Imperative vs. Functional) & Future Improvements:**  
   ConcreteSolve itself is **imperative** (`rework` mutates `wall` state inside `meeting` loops), while its **compiler architecture is OOP** (`ASTNode` classes + `ASTVisitor` polymorphism). In a pure **functional** language like Haskell, mutable `rework` inside `meeting` would disappear in favor of immutable bindings and tail-recursive state transitions (`step reserve | reserve <= 0 = reserve | otherwise = step (reserve - 5)`), which functional compilers optimize back into loop jumps without mutating stack slots. With the core toolchain, UTF-8 string `report`, and interactive browser playground now delivered, natural future improvements include user-defined parameterized `construction` functions, division with explicit zero-division traps, mutable string variables/concatenation, and compiling `.csol` to `.wasm` purely client-side inside WebAssembly without needing the local Python compile server.
