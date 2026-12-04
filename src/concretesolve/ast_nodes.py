"""Immutable OOP Abstract Syntax Tree (AST) nodes for ConcreteSolve."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, Union


class ASTVisitor(Protocol):
    """Visitor interface implemented by AST consumers (interpreter, optimizer, codegen)."""

    def visit_construction_program(self, node: ConstructionProgram) -> Any: ...
    def visit_wall_declaration(self, node: WallDeclaration) -> Any: ...
    def visit_rework_assignment(self, node: ReworkAssignment) -> Any: ...
    def visit_check_if(self, node: CheckIf) -> Any: ...
    def visit_meeting_loop(self, node: MeetingLoop) -> Any: ...
    def visit_report_print(self, node: ReportPrint) -> Any: ...
    def visit_binary_op(self, node: BinaryOp) -> Any: ...
    def visit_compare_op(self, node: CompareOp) -> Any: ...
    def visit_number_literal(self, node: NumberLiteral) -> Any: ...
    def visit_string_literal(self, node: StringLiteral) -> Any: ...
    def visit_wall_ref(self, node: WallRef) -> Any: ...


class ASTNode:
    """Common OOP base class providing visitor dispatch across all AST nodes."""

    line: int
    column: int

    def accept(self, visitor: ASTVisitor) -> Any:
        """Dispatch this node to the matching visitor method."""
        raise NotImplementedError


@dataclass(frozen=True)
class NumberLiteral(ASTNode):
    """Integer constant literal."""

    value: int
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_number_literal(self)


@dataclass(frozen=True)
class StringLiteral(ASTNode):
    """String constant literal allowed inside `report` statements."""

    value: str
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_string_literal(self)


@dataclass(frozen=True)
class WallRef(ASTNode):
    """Reference to a declared integer variable (`wall`)."""

    name: str
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_wall_ref(self)


@dataclass(frozen=True)
class BinaryOp(ASTNode):
    """Arithmetic binary expression (`+`, `-`, `*`)."""

    operator: str
    left: Expression
    right: Expression
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_binary_op(self)


@dataclass(frozen=True)
class CompareOp(ASTNode):
    """Relational comparison (`>`, `<`, `==`)."""

    operator: str
    left: Expression
    right: Expression
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_compare_op(self)


Expression = Union[NumberLiteral, WallRef, BinaryOp]


@dataclass(frozen=True)
class WallDeclaration(ASTNode):
    """Variable declaration (`wall <ident> = <expr>;`)."""

    name: str
    initializer: Expression
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_wall_declaration(self)


@dataclass(frozen=True)
class ReworkAssignment(ASTNode):
    """Variable reassignment (`rework <ident> = <expr>;`)."""

    name: str
    value: Expression
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_rework_assignment(self)


@dataclass(frozen=True)
class ReportPrint(ASTNode):
    """Console output statement (`report <expr | string>;`)."""

    expression: Expression | StringLiteral
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_report_print(self)


@dataclass(frozen=True)
class CheckIf(ASTNode):
    """Conditional branch (`check (<cond>) { ... }` with optional `improvise { ... }`)."""

    condition: CompareOp
    then_body: tuple[Statement, ...]
    improvise_body: tuple[Statement, ...] = ()
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_check_if(self)


@dataclass(frozen=True)
class MeetingLoop(ASTNode):
    """Iterative loop (`meeting (<cond>) { ... }`)."""

    condition: CompareOp
    body: tuple[Statement, ...]
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_meeting_loop(self)


Statement = Union[
    WallDeclaration,
    ReworkAssignment,
    CheckIf,
    MeetingLoop,
    ReportPrint,
]


@dataclass(frozen=True)
class ConstructionProgram(ASTNode):
    """Root AST node representing a `construction <name> { ... }` program."""

    name: str
    body: tuple[Statement, ...]
    line: int = 1
    column: int = 1

    def accept(self, visitor: ASTVisitor) -> Any:
        return visitor.visit_construction_program(self)


def _format_inline_expr(node: ASTNode) -> str:
    """Format compact expression nodes onto one readable line."""
    if isinstance(node, NumberLiteral):
        return f"NumberLiteral({node.value})"
    if isinstance(node, StringLiteral):
        return f"StringLiteral({node.value!r})"
    if isinstance(node, WallRef):
        return f"WallRef({node.name!r})"
    if isinstance(node, BinaryOp):
        left = _format_inline_expr(node.left)
        right = _format_inline_expr(node.right)
        return f"BinaryOp({node.operator!r}, {left}, {right})"
    if isinstance(node, CompareOp):
        left = _format_inline_expr(node.left)
        right = _format_inline_expr(node.right)
        return f"CompareOp({node.operator!r}, {left}, {right})"
    return repr(node)


def _format_statement_list(statements: tuple[Statement, ...], indent: int) -> list[str]:
    pad = "    " * indent
    if not statements:
        return ["[]"]
    lines = ["["]
    for index, stmt in enumerate(statements):
        suffix = "," if index < len(statements) - 1 else ""
        formatted = format_ast(stmt, indent + 1)
        lines.append(f"{pad}    {formatted}{suffix}")
    lines.append(f"{pad}]")
    return lines


def format_ast(node: ASTNode, indent: int = 0) -> str:
    """Render an AST node hierarchy as clean, indented pseudo-AST text."""
    pad = "    " * indent
    if isinstance(node, ConstructionProgram):
        body_str = "\n".join(_format_statement_list(node.body, indent + 1))
        return (
            f"ConstructionProgram(\n"
            f"{pad}    name={node.name!r},\n"
            f"{pad}    body={body_str}\n"
            f"{pad})"
        )
    if isinstance(node, WallDeclaration):
        return f"WallDeclaration(name={node.name!r}, initializer={_format_inline_expr(node.initializer)})"
    if isinstance(node, ReworkAssignment):
        return f"ReworkAssignment(name={node.name!r}, value={_format_inline_expr(node.value)})"
    if isinstance(node, ReportPrint):
        return f"ReportPrint(expression={_format_inline_expr(node.expression)})"
    if isinstance(node, MeetingLoop):
        body_str = "\n".join(_format_statement_list(node.body, indent + 1))
        return (
            f"MeetingLoop(\n"
            f"{pad}    condition={_format_inline_expr(node.condition)},\n"
            f"{pad}    body={body_str}\n"
            f"{pad})"
        )
    if isinstance(node, CheckIf):
        then_str = "\n".join(_format_statement_list(node.then_body, indent + 1))
        else_str = "\n".join(_format_statement_list(node.improvise_body, indent + 1))
        return (
            f"CheckIf(\n"
            f"{pad}    condition={_format_inline_expr(node.condition)},\n"
            f"{pad}    then_body={then_str},\n"
            f"{pad}    improvise_body={else_str}\n"
            f"{pad})"
        )
    return _format_inline_expr(node)

