"""Semantic validator for ConcreteSolve programs."""

from __future__ import annotations

from .ast_nodes import (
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
from .errors import SemanticError

MAX_INT32 = (1 << 31) - 1
MAX_STRING_BYTES = 4096


def _validate_expression(expr: Expression, declared: set[str]) -> None:
    if isinstance(expr, NumberLiteral):
        if expr.value > MAX_INT32:
            raise SemanticError(
                f"Integer literal {expr.value} exceeds signed 32-bit maximum ({MAX_INT32})",
                expr.line,
                expr.column,
            )
    elif isinstance(expr, WallRef):
        if expr.name not in declared:
            raise SemanticError(
                f"Undeclared variable {expr.name!r}",
                expr.line,
                expr.column,
            )
    elif isinstance(expr, BinaryOp):
        _validate_expression(expr.left, declared)
        _validate_expression(expr.right, declared)


def _validate_condition(condition: CompareOp, declared: set[str]) -> None:
    _validate_expression(condition.left, declared)
    _validate_expression(condition.right, declared)


def _validate_statements(
    statements: tuple[Statement, ...],
    declared: set[str],
    allow_declarations: bool,
) -> None:
    for stmt in statements:
        if isinstance(stmt, WallDeclaration):
            if not allow_declarations:
                raise SemanticError(
                    f"Nested 'wall' declaration for {stmt.name!r} is not allowed inside control blocks",
                    stmt.line,
                    stmt.column,
                )
            if stmt.name in declared:
                raise SemanticError(
                    f"Duplicate 'wall' declaration for {stmt.name!r}",
                    stmt.line,
                    stmt.column,
                )
            _validate_expression(stmt.initializer, declared)
            declared.add(stmt.name)
        elif isinstance(stmt, ReworkAssignment):
            if stmt.name not in declared:
                raise SemanticError(
                    f"Cannot rework undeclared variable {stmt.name!r}",
                    stmt.line,
                    stmt.column,
                )
            _validate_expression(stmt.value, declared)
        elif isinstance(stmt, ReportPrint):
            if isinstance(stmt.expression, StringLiteral):
                if len(stmt.expression.value.encode("utf-8")) > MAX_STRING_BYTES:
                    raise SemanticError(
                        f"String literal exceeds {MAX_STRING_BYTES}-byte limit",
                        stmt.expression.line,
                        stmt.expression.column,
                    )
            else:
                _validate_expression(stmt.expression, declared)
        elif isinstance(stmt, CheckIf):
            _validate_condition(stmt.condition, declared)
            _validate_statements(stmt.then_body, declared, allow_declarations=False)
            _validate_statements(stmt.improvise_body, declared, allow_declarations=False)
        elif isinstance(stmt, MeetingLoop):
            _validate_condition(stmt.condition, declared)
            _validate_statements(stmt.body, declared, allow_declarations=False)


def validate(program: ConstructionProgram) -> list[str]:
    """Validate semantic rules and return declared variable names in order."""
    declared: set[str] = set()
    declared_order: list[str] = []
    for stmt in program.body:
        if isinstance(stmt, WallDeclaration):
            if stmt.name in declared:
                raise SemanticError(
                    f"Duplicate 'wall' declaration for {stmt.name!r}",
                    stmt.line,
                    stmt.column,
                )
            _validate_expression(stmt.initializer, declared)
            declared.add(stmt.name)
            declared_order.append(stmt.name)
        else:
            _validate_statements((stmt,), declared, allow_declarations=False)
    return declared_order

