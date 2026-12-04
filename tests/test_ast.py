"""Unit tests verifying Part 0 OOP AST contracts and tree formatting."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import unittest

from concretesolve.ast_nodes import (
    ASTNode,
    BinaryOp,
    CheckIf,
    CompareOp,
    ConstructionProgram,
    MeetingLoop,
    NumberLiteral,
    ReportPrint,
    ReworkAssignment,
    WallDeclaration,
    WallRef,
    format_ast,
)
from concretesolve.errors import (
    CodeGenError,
    ConcreteSolveError,
    InterpreterError,
    LexError,
    ParseError,
    SemanticError,
)


class Part0AstContractTests(unittest.TestCase):
    def test_nodes_inherit_base_and_preserve_location_metadata(self):
        literal = NumberLiteral(4, line=3, column=18)
        ref = WallRef("spans", line=4, column=10)
        self.assertIsInstance(literal, ASTNode)
        self.assertEqual((literal.line, literal.column), (3, 18))
        self.assertEqual((ref.line, ref.column), (4, 10))

    def test_nodes_are_immutable_and_hashable(self):
        node_a = BinaryOp("+", NumberLiteral(2), NumberLiteral(3))
        node_b = BinaryOp("+", NumberLiteral(2), NumberLiteral(3))
        self.assertEqual(node_a, node_b)
        self.assertEqual(hash(node_a), hash(node_b))
        with self.assertRaises(FrozenInstanceError):
            node_a.operator = "-"  # type: ignore[misc]

    def test_format_ast_renders_hierarchical_program(self):
        program = ConstructionProgram(
            name="bridge_pier",
            body=(
                WallDeclaration("spans", NumberLiteral(4)),
                MeetingLoop(
                    condition=CompareOp(">", WallRef("spans"), NumberLiteral(0)),
                    body=(
                        CheckIf(
                            condition=CompareOp("==", WallRef("spans"), NumberLiteral(2)),
                            then_body=(ReportPrint(NumberLiteral(999)),),
                            improvise_body=(ReportPrint(WallRef("spans")),),
                        ),
                        ReworkAssignment(
                            "spans",
                            BinaryOp("-", WallRef("spans"), NumberLiteral(1)),
                        ),
                    ),
                ),
            ),
        )
        rendered = format_ast(program)
        self.assertIn("ConstructionProgram(", rendered)
        self.assertIn("name='bridge_pier'", rendered)
        self.assertIn("WallDeclaration(name='spans', initializer=NumberLiteral(4))", rendered)
        self.assertIn("MeetingLoop(", rendered)
        self.assertIn("CheckIf(", rendered)
        self.assertIn("improvise_body=[", rendered)
        self.assertIn("ReworkAssignment(", rendered)

    def test_error_hierarchy_formats_location(self):
        for err_cls in (LexError, ParseError, SemanticError, InterpreterError, CodeGenError):
            err = err_cls("Unexpected token", line=5, column=12)
            self.assertIsInstance(err, ConcreteSolveError)
            self.assertIn("at line 5, column 12", str(err))


if __name__ == "__main__":
    unittest.main()

