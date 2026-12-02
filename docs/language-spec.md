# ConcreteSolve (`.csol`) Language Specification

## 1. Inspiration & Construction Analogy

**ConcreteSolve** (`.csol`) is an educational imperative mini-language designed around civil engineering and construction-site management—connecting **concrete** as a building material with **concrete syntax** in compiler engineering:

- `construction <name> { ... }`: defines the main structure (program entry point).
- `wall <ident> = <expr>;`: raises a named wall storing a signed 32-bit integer variable.
- `rework <ident> = <expr>;`: modifies an existing wall (*rework* on an already built variable).
- `check (<cond>) { ... }`: performs a conditional structural inspection (`if`).
- `improvise { ... }`: optional fallback branch (`else`) when an inspection fails.
- `meeting (<cond>) { ... }`: repeats a block while the condition holds (`while` loop).
- `report <expr | "text">;`: emits an integer or UTF-8 string literal progress report to standard output (`print`).
- `# ...`: single-line blueprint comment ignored by the lexer.

Separating `wall` (declaration) from `rework` (reassignment) makes every statement begin with an explicit keyword, simplifying LL(1) parsing and enforcing clean compile-time distinction between declaring and mutating variables.

---

## 2. Grammar (EBNF)

```ebnf
program         = "construction", identifier, "{", { statement }, "}" ;

statement       = wall_decl
                | rework_stmt
                | check_stmt
                | meeting_stmt
                | report_stmt ;

wall_decl       = "wall", identifier, "=", expression, ";" ;
rework_stmt     = "rework", identifier, "=", expression, ";" ;
check_stmt      = "check", "(", condition, ")", "{", { statement }, "}",
                  [ "improvise", "{", { statement }, "}" ] ;
meeting_stmt    = "meeting", "(", condition, ")", "{", { statement }, "}" ;
report_stmt     = "report", ( expression | string_literal ), ";" ;

condition       = expression, comparator, expression ;
comparator      = ">" | "<" | "==" ;

expression      = additive ;
additive        = multiplicative, { ("+" | "-"), multiplicative } ;
multiplicative  = primary, { "*", primary } ;
primary         = integer | identifier | "(", expression, ")" ;

identifier      = ascii_letter_or_underscore, { ascii_letter_or_underscore | digit } ;
integer         = digit, { digit } ;
```

Whitespace (` `, `\t`, `\r`, `\n`) and `#` single-line comments are ignored outside tokens. Reserved keywords (`construction`, `wall`, `rework`, `check`, `improvise`, `meeting`, `report`) cannot be used as variable or construction identifiers.

---

## 3. Precedence & Associativity

Expression evaluation follows standard mathematical hierarchy encoded directly into the recursive-descent parser:

1. **Highest:** Parentheses `(expression)` and primaries (`integer`, `identifier`).
2. **Multiplication:** `*` (left-associative).
3. **Addition / Subtraction:** `+`, `-` (left-associative, e.g., `10 - 3 - 2` parses as `(10 - 3) - 2`).
4. **Lowest (conditions only):** `>`, `<`, `==` comparing two full arithmetic expressions inside `check (...)` or `meeting (...)`.

---

## 4. Semantic Rules & Execution Model

1. **Program Entry:** Every `.csol` file defines a single `construction <name> { ... }` block.
2. **Flat Variable Scope:** All `wall` variables live in a single flat scope at the top level of the `construction` body and map directly to `int32` variables in C/Python and `i32` locals in WebAssembly.
3. **Declaration Before Use:**
   - Every variable must be declared once via `wall <name> = <expr>;` before being referenced in expressions or modified via `rework`.
   - Self-reference during initialization (e.g., `wall x = x + 1;`) is rejected.
   - Duplicate `wall` declarations are rejected.
   - `wall` declarations are forbidden inside `check`, `improvise`, or `meeting` blocks so variable lifetime and WebAssembly local slot layout remain unambiguous.
4. **32-Bit Signed Integer Semantics:**
   - Decimal source literals must lie in `0` to `2147483647` (`2^31 - 1`).
   - Runtime arithmetic (`+`, `-`, `*`) uses 32-bit signed two's-complement semantics (`-2147483648` to `2147483647`), ensuring identical behavior across the Python interpreter, generated C (`int32_t`), Python transpiler, and WebAssembly (`i32`).
5. **Return Value:** The `construction` block returns the value of the last declared (or last declared slot) variable, or `0` if no `wall` variables were declared.

---

## 5. Explicit Restrictions

The following features are intentionally outside **ConcreteSolve** v1 and are rejected cleanly during lexical, syntax, or semantic analysis:

- Division (`/`), modulo (`%`), and unary minus (`-x`); negative numbers are produced via subtraction (e.g., `0 - 5`).
- Floating-point numbers, booleans, string variables/concatenation, arrays, or user-defined helper functions (`report "..."` supports string literals only).
- Other comparison operators (`>=`, `<=`, `!=`) and logical operators (`&&`, `||`, `!`).
- Chained `else if` syntax (use `improvise { check (...) { ... } }` if nesting is needed).
- Variable declarations inside nested control-flow blocks.

