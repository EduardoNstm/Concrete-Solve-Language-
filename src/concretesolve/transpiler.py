"""Multi-target AST transpilers from ConcreteSolve to C11 and Python 3."""

from __future__ import annotations

import json

from .ast_nodes import (
    ASTVisitor,
    BinaryOp,
    CheckIf,
    CompareOp,
    ConstructionProgram,
    MeetingLoop,
    NumberLiteral,
    ReportPrint,
    ReworkAssignment,
    Statement,
    StringLiteral,
    WallDeclaration,
    WallRef,
)
from .errors import CodeGenError
from .interpreter import format_expression
from .semantic import validate

TRANSPILER_LIMITATIONS: tuple[str, ...] = (
    "Single flat scope inside one construction function (no helper functions or nested scopes).",
    "Signed 32-bit integer arithmetic only (no division, modulo, floats, or strings).",
    "Generated C uses idiomatic int32_t operators (compile with -fwrapv if relying on signed wraparound).",
    "Empty control-flow bodies emit '{}' in C and 'pass' in Python.",
)


class _BaseTranspiler(ASTVisitor):
    """Shared visitor logic for expression rendering and indented code emission."""

    def __init__(self) -> None:
        self._lines: list[str] = []
        self._indent = 0
        self._last_declared: str | None = None

    def _emit(self, line: str = "") -> None:
        if not line:
            self._lines.append("")
            return
        self._lines.append(f"{'    ' * self._indent}{line}")

    def _emit_block(self, statements: tuple[Statement, ...]) -> None:
        for stmt in statements:
            stmt.accept(self)

    def _expr(self, node: object) -> str:
        return node.accept(self)  # type: ignore[attr-defined]

    def visit_binary_op(self, node: BinaryOp) -> str:
        return format_expression(node)

    def visit_compare_op(self, node: CompareOp) -> str:
        return format_expression(node)

    def visit_number_literal(self, node: NumberLiteral) -> str:
        return str(node.value)

    def visit_string_literal(self, node: StringLiteral) -> str:
        return json.dumps(node.value, ensure_ascii=False)

    def visit_wall_ref(self, node: WallRef) -> str:
        return node.name


class CTranspiler(_BaseTranspiler):
    """Emits readable, warning-free C11 code from a ConcreteSolve AST."""

    def transpile(self, program: ConstructionProgram) -> str:
        declared = validate(program)
        self._lines = []
        self._indent = 0
        self._last_declared = declared[-1] if declared else None
        program.accept(self)
        return "\n".join(self._lines) + "\n"

    def visit_construction_program(self, node: ConstructionProgram) -> None:
        self._emit("#include <stdint.h>")
        self._emit("#include <stdio.h>")
        self._emit()
        self._emit(f"static int32_t {node.name}(void) {{")
        self._indent += 1
        self._emit_block(node.body)
        ret_expr = self._last_declared if self._last_declared else "0"
        self._emit(f"return {ret_expr};")
        self._indent -= 1
        self._emit("}")
        self._emit()
        self._emit("int main(void) {")
        self._indent += 1
        self._emit(f"(void){node.name}();")
        self._emit("return 0;")
        self._indent -= 1
        self._emit("}")

    def visit_wall_declaration(self, node: WallDeclaration) -> None:
        self._emit(f"int32_t {node.name} = {self._expr(node.initializer)};")

    def visit_rework_assignment(self, node: ReworkAssignment) -> None:
        self._emit(f"{node.name} = {self._expr(node.value)};")

    def visit_report_print(self, node: ReportPrint) -> None:
        if isinstance(node.expression, StringLiteral):
            escaped = (
                node.expression.value.replace("\\", "\\\\")
                .replace('"', '\\"')
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t")
            )
            self._emit(f'printf("%s\\n", "{escaped}");')
        else:
            self._emit(f'printf("%d\\n", {self._expr(node.expression)});')

    def visit_check_if(self, node: CheckIf) -> None:
        self._emit(f"if ({self._expr(node.condition)}) {{")
        self._indent += 1
        self._emit_block(node.then_body)
        self._indent -= 1
        if node.improvise_body:
            self._emit("} else {")
            self._indent += 1
            self._emit_block(node.improvise_body)
            self._indent -= 1
        self._emit("}")

    def visit_meeting_loop(self, node: MeetingLoop) -> None:
        self._emit(f"while ({self._expr(node.condition)}) {{")
        self._indent += 1
        self._emit_block(node.body)
        self._indent -= 1
        self._emit("}")


class PythonTranspiler(_BaseTranspiler):
    """Emits clean PEP 8 Python 3 code from a ConcreteSolve AST."""

    def transpile(self, program: ConstructionProgram) -> str:
        declared = validate(program)
        self._lines = []
        self._indent = 0
        self._last_declared = declared[-1] if declared else None
        program.accept(self)
        return "\n".join(self._lines) + "\n"

    def _emit_python_block(self, statements: tuple[Statement, ...]) -> None:
        if not statements:
            self._emit("pass")
            return
        self._emit_block(statements)

    def visit_construction_program(self, node: ConstructionProgram) -> None:
        self._emit(f"def {node.name}() -> int:")
        self._indent += 1
        self._emit_block(node.body)
        ret_expr = self._last_declared if self._last_declared else "0"
        self._emit(f"return {ret_expr}")
        self._indent -= 1
        self._emit()
        self._emit()
        self._emit('if __name__ == "__main__":')
        self._indent += 1
        self._emit(f"{node.name}()")
        self._indent -= 1

    def visit_wall_declaration(self, node: WallDeclaration) -> None:
        self._emit(f"{node.name} = {self._expr(node.initializer)}")

    def visit_rework_assignment(self, node: ReworkAssignment) -> None:
        self._emit(f"{node.name} = {self._expr(node.value)}")

    def visit_report_print(self, node: ReportPrint) -> None:
        self._emit(f"print({self._expr(node.expression)})")

    def visit_check_if(self, node: CheckIf) -> None:
        self._emit(f"if {self._expr(node.condition)}:")
        self._indent += 1
        self._emit_python_block(node.then_body)
        self._indent -= 1
        if node.improvise_body:
            self._emit("else:")
            self._indent += 1
            self._emit_python_block(node.improvise_body)
            self._indent -= 1

    def visit_meeting_loop(self, node: MeetingLoop) -> None:
        self._emit(f"while {self._expr(node.condition)}:")
        self._indent += 1
        self._emit_python_block(node.body)
        self._indent -= 1


_TRANSPILERS = {
    "c": CTranspiler,
    "python": PythonTranspiler,
}


def transpile(program: ConstructionProgram, target: str) -> str:
    """Transpile a ConcreteSolve AST to the requested target language ('c' or 'python')."""
    normalized = target.strip().lower()
    transpiler_cls = _TRANSPILERS.get(normalized)
    if transpiler_cls is None:
        raise CodeGenError(
            f"Unsupported transpiler target {target!r}; expected one of: c, python"
        )
    return transpiler_cls().transpile(program)

