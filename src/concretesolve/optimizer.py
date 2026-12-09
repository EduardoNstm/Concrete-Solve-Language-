"""OOP AST optimization pass (Constant Folding, Algebraic Identities, Dead Branch Elimination)."""

from __future__ import annotations

from dataclasses import dataclass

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
from .interpreter import format_expression, to_i32
from .semantic import MAX_INT32, validate


@dataclass(frozen=True)
class OptimizationResult:
    """Result of running the AST optimization pass."""

    original: ConstructionProgram
    optimized: ConstructionProgram
    changes: tuple[str, ...]

    def format_report(self) -> str:
        """Render a clear before/after comparison and transformation log."""
        lines = [
            "=== BEFORE OPTIMIZATION ===",
            pretty_print_source(self.original).rstrip(),
            "",
            "=== APPLIED OPTIMIZATIONS ===",
        ]
        if self.changes:
            for index, change in enumerate(self.changes, start=1):
                lines.append(f"{index}. {change}")
        else:
            lines.append("(no algebraic or constant optimizations applicable)")
        lines.extend(
            [
                "",
                "=== AFTER OPTIMIZATION ===",
                pretty_print_source(self.optimized).rstrip(),
            ]
        )
        return "\n".join(lines)


def _format_statements(statements: tuple[Statement, ...], indent: int) -> list[str]:
    pad = "    " * indent
    lines: list[str] = []
    for stmt in statements:
        if isinstance(stmt, WallDeclaration):
            lines.append(f"{pad}wall {stmt.name} = {format_expression(stmt.initializer)};")
        elif isinstance(stmt, ReworkAssignment):
            lines.append(f"{pad}rework {stmt.name} = {format_expression(stmt.value)};")
        elif isinstance(stmt, ReportPrint):
            lines.append(f"{pad}report {format_expression(stmt.expression)};")
        elif isinstance(stmt, CheckIf):
            lines.append(f"{pad}check ({format_expression(stmt.condition)}) {{")
            lines.extend(_format_statements(stmt.then_body, indent + 1))
            if stmt.improvise_body:
                lines.append(f"{pad}}} improvise {{")
                lines.extend(_format_statements(stmt.improvise_body, indent + 1))
            lines.append(f"{pad}}}")
        elif isinstance(stmt, MeetingLoop):
            lines.append(f"{pad}meeting ({format_expression(stmt.condition)}) {{")
            lines.extend(_format_statements(stmt.body, indent + 1))
            lines.append(f"{pad}}}")
    return lines


def pretty_print_source(program: ConstructionProgram) -> str:
    """Render an AST back to clean, formatted ConcreteSolve source code."""
    lines = [f"construction {program.name} {{"]
    lines.extend(_format_statements(program.body, indent=1))
    lines.append("}")
    return "\n".join(lines) + "\n"


def _eval_binary(operator: str, left: int, right: int) -> int:
    if operator == "+":
        return to_i32(left + right)
    if operator == "-":
        return to_i32(left - right)
    if operator == "*":
        return to_i32(left * right)
    raise ValueError(f"Unsupported binary operator: {operator}")


def _eval_compare(operator: str, left: int, right: int) -> bool:
    if operator == ">":
        return left > right
    if operator == "<":
        return left < right
    if operator == "==":
        return left == right
    raise ValueError(f"Unsupported comparison operator: {operator}")


class Optimizer(ASTVisitor):
    """AST -> AST transformation pass preserving ConcreteSolve i32 semantics."""

    def __init__(self, fold_branches: bool = True) -> None:
        self.fold_branches = fold_branches
        self._changes: list[str] = []

    def run(self, program: ConstructionProgram) -> OptimizationResult:
        """Validate, transform, and return original/optimized ASTs with change log."""
        validate(program)
        self._changes = []
        optimized = program.accept(self)
        return OptimizationResult(
            original=program,
            optimized=optimized,
            changes=tuple(self._changes),
        )

    def _transform_block(self, statements: tuple[Statement, ...]) -> tuple[Statement, ...]:
        result: list[Statement] = []
        for stmt in statements:
            transformed = stmt.accept(self)
            if isinstance(transformed, tuple):
                result.extend(transformed)
            else:
                result.append(transformed)
        return tuple(result)

    def visit_construction_program(self, node: ConstructionProgram) -> ConstructionProgram:
        return ConstructionProgram(
            name=node.name,
            body=self._transform_block(node.body),
            line=node.line,
            column=node.column,
        )

    def visit_wall_declaration(self, node: WallDeclaration) -> WallDeclaration:
        return WallDeclaration(
            name=node.name,
            initializer=node.initializer.accept(self),
            line=node.line,
            column=node.column,
        )

    def visit_rework_assignment(self, node: ReworkAssignment) -> ReworkAssignment:
        return ReworkAssignment(
            name=node.name,
            value=node.value.accept(self),
            line=node.line,
            column=node.column,
        )

    def visit_report_print(self, node: ReportPrint) -> ReportPrint:
        return ReportPrint(
            expression=node.expression.accept(self),
            line=node.line,
            column=node.column,
        )

    def visit_check_if(self, node: CheckIf) -> CheckIf | tuple[Statement, ...]:
        condition = node.condition.accept(self)
        then_body = self._transform_block(node.then_body)
        improvise_body = self._transform_block(node.improvise_body)

        if (
            self.fold_branches
            and isinstance(condition.left, NumberLiteral)
            and isinstance(condition.right, NumberLiteral)
        ):
            cond_value = _eval_compare(
                condition.operator,
                condition.left.value,
                condition.right.value,
            )
            cond_text = format_expression(condition)
            if cond_value:
                self._changes.append(
                    f"Eliminated always-true check ({cond_text}): kept 'check' branch only"
                )
                return then_body
            self._changes.append(
                f"Eliminated always-false check ({cond_text}): kept 'improvise' branch only"
                if improvise_body
                else f"Removed dead check ({cond_text}) with no 'improvise' branch"
            )
            return improvise_body

        return CheckIf(
            condition=condition,
            then_body=then_body,
            improvise_body=improvise_body,
            line=node.line,
            column=node.column,
        )

    def visit_meeting_loop(self, node: MeetingLoop) -> MeetingLoop | tuple[Statement, ...]:
        condition = node.condition.accept(self)
        body = self._transform_block(node.body)
        if (
            self.fold_branches
            and isinstance(condition.left, NumberLiteral)
            and isinstance(condition.right, NumberLiteral)
            and not _eval_compare(
                condition.operator,
                condition.left.value,
                condition.right.value,
            )
        ):
            self._changes.append(
                f"Removed dead loop meeting ({format_expression(condition)}) that never executes"
            )
            return ()
        return MeetingLoop(
            condition=condition,
            body=body,
            line=node.line,
            column=node.column,
        )

    def visit_compare_op(self, node: CompareOp) -> CompareOp:
        return CompareOp(
            operator=node.operator,
            left=node.left.accept(self),
            right=node.right.accept(self),
            line=node.line,
            column=node.column,
        )

    def visit_binary_op(self, node: BinaryOp) -> Expression:
        left: Expression = node.left.accept(self)
        right: Expression = node.right.accept(self)
        rebuilt = BinaryOp(node.operator, left, right, line=node.line, column=node.column)
        before_text = format_expression(rebuilt)

        # Constant folding when result stays within ConcreteSolve's nonnegative literal grammar
        if isinstance(left, NumberLiteral) and isinstance(right, NumberLiteral):
            folded = _eval_binary(node.operator, left.value, right.value)
            if 0 <= folded <= MAX_INT32:
                self._changes.append(f"Constant folding: {before_text} -> {folded}")
                return NumberLiteral(folded, line=node.line, column=node.column)

        # Algebraic identities (pure expressions have no side effects)
        if node.operator == "+":
            if isinstance(right, NumberLiteral) and right.value == 0:
                self._changes.append(
                    f"Algebraic identity: {before_text} -> {format_expression(left)}"
                )
                return left
            if isinstance(left, NumberLiteral) and left.value == 0:
                self._changes.append(
                    f"Algebraic identity: {before_text} -> {format_expression(right)}"
                )
                return right
        elif node.operator == "-":
            if isinstance(right, NumberLiteral) and right.value == 0:
                self._changes.append(
                    f"Algebraic identity: {before_text} -> {format_expression(left)}"
                )
                return left
        elif node.operator == "*":
            if isinstance(right, NumberLiteral) and right.value == 1:
                self._changes.append(
                    f"Algebraic identity: {before_text} -> {format_expression(left)}"
                )
                return left
            if isinstance(left, NumberLiteral) and left.value == 1:
                self._changes.append(
                    f"Algebraic identity: {before_text} -> {format_expression(right)}"
                )
                return right
            if (isinstance(right, NumberLiteral) and right.value == 0) or (
                isinstance(left, NumberLiteral) and left.value == 0
            ):
                self._changes.append(f"Algebraic zero annihilation: {before_text} -> 0")
                return NumberLiteral(0, line=node.line, column=node.column)

        return rebuilt

    def visit_number_literal(self, node: NumberLiteral) -> NumberLiteral:
        return node

    def visit_string_literal(self, node: StringLiteral) -> StringLiteral:
        return node

    def visit_wall_ref(self, node: WallRef) -> WallRef:
        return node


def optimize(program: ConstructionProgram, fold_branches: bool = True) -> OptimizationResult:
    """Convenience function to optimize a ConcreteSolve AST."""
    return Optimizer(fold_branches=fold_branches).run(program)

