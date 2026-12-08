"""OOP Visitor-based AST interpreter with step-by-step execution trace."""

from __future__ import annotations

from dataclasses import dataclass
import json

from .ast_nodes import (
    ASTVisitor,
    BinaryOp,
    CheckIf,
    CompareOp,
    ConstructionProgram,
    Expression,
    MeetingLoop,
    NumberLiteral,
    ReportPrint,
    ReworkAssignment,
    Statement,
    StringLiteral,
    WallDeclaration,
    WallRef,
)
from .errors import InterpreterError
from .semantic import validate


def to_i32(value: int) -> int:
    """Wrap arbitrary Python integer to signed 32-bit two's-complement range."""
    masked = value & 0xFFFFFFFF
    return masked - 0x100000000 if (masked & 0x80000000) else masked


def format_expression(expr: Expression | CompareOp | StringLiteral) -> str:
    """Render an expression, comparison, or string literal back to ConcreteSolve text."""
    if isinstance(expr, NumberLiteral):
        return str(expr.value)
    if isinstance(expr, StringLiteral):
        return json.dumps(expr.value, ensure_ascii=False)
    if isinstance(expr, WallRef):
        return expr.name
    if isinstance(expr, (BinaryOp, CompareOp)):
        left = format_expression(expr.left)
        right = format_expression(expr.right)
        if isinstance(expr, BinaryOp) and isinstance(expr.left, BinaryOp) and expr.operator == "*" and expr.left.operator in {"+", "-"}:
            left = f"({left})"
        if isinstance(expr, BinaryOp) and isinstance(expr.right, BinaryOp) and (
            (expr.operator == "*" and expr.right.operator in {"+", "-"})
            or (expr.operator == "-" and expr.right.operator in {"+", "-"})
        ):
            right = f"({right})"
        return f"{left} {expr.operator} {right}"
    raise InterpreterError(f"Unsupported expression node: {type(expr).__name__}")


@dataclass(frozen=True)
class TraceStep:
    """Single recorded step in a ConcreteSolve execution trace."""

    step: int
    action: str
    state: dict[str, int]
    output: int | str | None = None


@dataclass(frozen=True)
class ExecutionResult:
    """Complete result produced by interpreting a ConcreteSolve program."""

    program_name: str
    outputs: tuple[int | str, ...]
    final_state: dict[str, int]
    return_value: int
    trace: tuple[TraceStep, ...]

    def format_trace(self) -> str:
        """Render the execution trace as a clean aligned table/list."""
        if not self.trace:
            return "(empty execution trace)"
        action_width = max(len(item.action) for item in self.trace)
        step_width = len(str(self.trace[-1].step))
        lines: list[str] = []
        for entry in self.trace:
            state_items = ", ".join(f"{k}: {v}" for k, v in entry.state.items())
            state_str = f"{{{state_items}}}"
            line = (
                f"Step {entry.step:>{step_width}} | "
                f"{entry.action:<{action_width}} | "
                f"State: {state_str}"
            )
            if entry.output is not None:
                formatted_out = (
                    json.dumps(entry.output, ensure_ascii=False)
                    if isinstance(entry.output, str)
                    else str(entry.output)
                )
                line += f" | Output: {formatted_out}"
            lines.append(line)
        return "\n".join(lines)


class Interpreter(ASTVisitor):
    """Executes a validated ConstructionProgram AST while recording state traces."""

    def __init__(self, max_steps: int = 10_000) -> None:
        if max_steps <= 0:
            raise ValueError("max_steps must be positive.")
        self.max_steps = max_steps
        self._env: dict[str, int] = {}
        self._outputs: list[int | str] = []
        self._trace: list[TraceStep] = []
        self._step_counter = 0
        self._last_declared: str | None = None

    def run(self, program: ConstructionProgram) -> ExecutionResult:
        """Validate and execute the AST, returning outputs, state, return code, and trace."""
        declared_order = validate(program)
        self._env = {}
        self._outputs = []
        self._trace = []
        self._step_counter = 0
        self._last_declared = declared_order[-1] if declared_order else None

        program.accept(self)

        return_value = self._env[self._last_declared] if self._last_declared else 0
        return ExecutionResult(
            program_name=program.name,
            outputs=tuple(self._outputs),
            final_state=dict(self._env),
            return_value=return_value,
            trace=tuple(self._trace),
        )

    def _record_step(
        self,
        action: str,
        output: int | str | None = None,
        node: object | None = None,
    ) -> None:
        self._step_counter += 1
        if self._step_counter > self.max_steps:
            line = getattr(node, "line", None)
            column = getattr(node, "column", None)
            raise InterpreterError(
                f"Execution aborted after exceeding {self.max_steps} steps (possible infinite loop)",
                line=line,
                column=column,
            )
        self._trace.append(
            TraceStep(
                step=self._step_counter,
                action=action,
                state=dict(self._env),
                output=output,
            )
        )

    def _exec_block(self, statements: tuple[Statement, ...]) -> None:
        for stmt in statements:
            stmt.accept(self)

    def visit_construction_program(self, node: ConstructionProgram) -> None:
        self._exec_block(node.body)

    def visit_wall_declaration(self, node: WallDeclaration) -> None:
        value = to_i32(node.initializer.accept(self))
        self._env[node.name] = value
        self._record_step(
            f"wall {node.name} = {format_expression(node.initializer)}",
            node=node,
        )

    def visit_rework_assignment(self, node: ReworkAssignment) -> None:
        value = to_i32(node.value.accept(self))
        self._env[node.name] = value
        self._record_step(
            f"rework {node.name} = {format_expression(node.value)}",
            node=node,
        )

    def visit_report_print(self, node: ReportPrint) -> None:
        if isinstance(node.expression, StringLiteral):
            value: int | str = node.expression.accept(self)
        else:
            value = to_i32(node.expression.accept(self))
        self._outputs.append(value)
        self._record_step(
            f"report {format_expression(node.expression)}",
            output=value,
            node=node,
        )

    def visit_check_if(self, node: CheckIf) -> None:
        result = bool(node.condition.accept(self))
        cond_text = format_expression(node.condition)
        self._record_step(f"check ({cond_text}) -> {str(result).lower()}", node=node)
        if result:
            self._exec_block(node.then_body)
        elif node.improvise_body:
            self._record_step("improvise branch entered", node=node)
            self._exec_block(node.improvise_body)

    def visit_meeting_loop(self, node: MeetingLoop) -> None:
        cond_text = format_expression(node.condition)
        while True:
            result = bool(node.condition.accept(self))
            self._record_step(f"meeting ({cond_text}) -> {str(result).lower()}", node=node)
            if not result:
                break
            self._exec_block(node.body)

    def visit_binary_op(self, node: BinaryOp) -> int:
        left = node.left.accept(self)
        right = node.right.accept(self)
        if node.operator == "+":
            return to_i32(left + right)
        if node.operator == "-":
            return to_i32(left - right)
        if node.operator == "*":
            return to_i32(left * right)
        raise InterpreterError(f"Unsupported binary operator {node.operator!r}", node.line, node.column)

    def visit_compare_op(self, node: CompareOp) -> bool:
        left = node.left.accept(self)
        right = node.right.accept(self)
        if node.operator == ">":
            return left > right
        if node.operator == "<":
            return left < right
        if node.operator == "==":
            return left == right
        raise InterpreterError(f"Unsupported comparison operator {node.operator!r}", node.line, node.column)

    def visit_number_literal(self, node: NumberLiteral) -> int:
        return to_i32(node.value)

    def visit_string_literal(self, node: StringLiteral) -> str:
        return node.value

    def visit_wall_ref(self, node: WallRef) -> int:
        if node.name not in self._env:
            raise InterpreterError(f"Runtime reference to undeclared variable {node.name!r}", node.line, node.column)
        return self._env[node.name]


def interpret(program: ConstructionProgram, max_steps: int = 10_000) -> ExecutionResult:
    """Convenience function to interpret a ConcreteSolve AST."""
    return Interpreter(max_steps=max_steps).run(program)

