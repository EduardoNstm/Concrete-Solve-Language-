"""Unit tests for ConcreteSolve lexer, recursive-descent parser, and semantic validator."""

from __future__ import annotations

from pathlib import Path
import unittest

from concretesolve.ast_nodes import (
    BinaryOp,
    CheckIf,
    MeetingLoop,
    NumberLiteral,
    ReportPrint,
    ReworkAssignment,
    WallDeclaration,
    format_ast,
)
from concretesolve.errors import LexError, ParseError, SemanticError
from concretesolve.lexer import tokenize
from concretesolve.parser import parse
from concretesolve.semantic import validate

ROOT = Path(__file__).resolve().parents[1]


class FrontendTests(unittest.TestCase):
    def test_tokenizes_keywords_operators_comments_and_whitespace(self):
        source = (
            "# Blueprint header\n"
            "construction demo {\n"
            "    wall a = 1 + 2 * (3 - 1);\n"
            "    check (a == 5) { report a; }\n"
            "}\n"
        )
        tokens = tokenize(source)
        kinds = [token.kind for token in tokens]
        self.assertEqual(
            kinds,
            [
                "CONSTRUCTION", "IDENT", "LBRACE",
                "WALL", "IDENT", "ASSIGN", "INTEGER", "PLUS", "INTEGER", "STAR",
                "LPAREN", "INTEGER", "MINUS", "INTEGER", "RPAREN", "SEMICOLON",
                "CHECK", "LPAREN", "IDENT", "EQEQ", "INTEGER", "RPAREN",
                "LBRACE", "REPORT", "IDENT", "SEMICOLON", "RBRACE",
                "RBRACE", "EOF",
            ],
        )

    def test_tracks_line_and_column_after_comments(self):
        tokens = tokenize("# comment\nconstruction demo {\n    wall x = 7;\n}")
        wall_token = next(token for token in tokens if token.kind == "WALL")
        self.assertEqual((wall_token.line, wall_token.column), (3, 5))

    def test_rejects_unsupported_character_and_non_ascii_identifier(self):
        with self.assertRaises(LexError) as ctx:
            tokenize("construction bad { wall x = 4 / 2; }")
        self.assertIn("line 1", str(ctx.exception))

        with self.assertRaises(LexError):
            tokenize("construction bad { wall ação = 1; }")

    def test_parses_bridge_pier_reference_program(self):
        source = (ROOT / "examples" / "bridge_pier.csol").read_text(encoding="utf-8")
        program = parse(source)
        declared = validate(program)
        self.assertEqual(program.name, "bridge_pier")
        self.assertEqual(declared, ["spans", "beams_per_span", "total_beams", "reserve"])
        self.assertIsInstance(program.body[0], WallDeclaration)
        self.assertIsInstance(program.body[-1], MeetingLoop)
        loop = program.body[-1]
        assert isinstance(loop, MeetingLoop)
        self.assertIsInstance(loop.body[0], CheckIf)
        self.assertIsInstance(loop.body[1], ReworkAssignment)
        self.assertIn("ConstructionProgram(", format_ast(program))

    def test_multiplication_precedence_and_parentheses(self):
        program = parse("construction p { wall x = 2 + 1 * 3; wall y = (2 + 1) * 3; }")
        validate(program)
        first = program.body[0]
        second = program.body[1]
        assert isinstance(first, WallDeclaration) and isinstance(second, WallDeclaration)

        self.assertIsInstance(first.initializer, BinaryOp)
        assert isinstance(first.initializer, BinaryOp)
        self.assertEqual(first.initializer.operator, "+")
        self.assertIsInstance(first.initializer.right, BinaryOp)
        self.assertEqual(first.initializer.right.operator, "*")

        self.assertIsInstance(second.initializer, BinaryOp)
        assert isinstance(second.initializer, BinaryOp)
        self.assertEqual(second.initializer.operator, "*")
        self.assertIsInstance(second.initializer.left, BinaryOp)
        self.assertEqual(second.initializer.left.operator, "+")

    def test_left_associativity_for_subtraction(self):
        program = parse("construction p { wall x = 10 - 3 - 2; }")
        decl = program.body[0]
        assert isinstance(decl, WallDeclaration)
        expr = decl.initializer
        assert isinstance(expr, BinaryOp)
        self.assertEqual(expr.operator, "-")
        self.assertIsInstance(expr.left, BinaryOp)
        self.assertEqual(expr.right, NumberLiteral(2, line=1, column=36))

    def test_parses_check_with_and_without_improvise_and_all_comparators(self):
        source = (
            "construction p {\n"
            "    wall a = 1;\n"
            "    check (a < 2) { report a; }\n"
            "    check (a > 0) { rework a = 2; } improvise { rework a = 3; }\n"
            "    check (a == 2) { report 10; }\n"
            "}\n"
        )
        program = parse(source)
        validate(program)
        first_check = program.body[1]
        second_check = program.body[2]
        assert isinstance(first_check, CheckIf) and isinstance(second_check, CheckIf)
        self.assertEqual(first_check.improvise_body, ())
        self.assertEqual(len(second_check.improvise_body), 1)

    def test_rejects_syntax_errors_with_location(self):
        invalid_programs = [
            "wall x = 1;",
            "construction p { wall x = 1 }",
            "construction p { wall x = 1; check (x >= 0) { report x; } }",
            "construction p { wall x = (1 + 2; }",
            "construction p { meeting (1 > 0) { report 1; ",
        ]
        for bad in invalid_programs:
            with self.subTest(source=bad):
                with self.assertRaises(ParseError):
                    parse(bad)

    def test_rejects_duplicate_wall_declaration(self):
        program = parse("construction p { wall x = 1; wall x = 2; }")
        with self.assertRaises(SemanticError) as ctx:
            validate(program)
        self.assertIn("Duplicate 'wall'", str(ctx.exception))

    def test_rejects_undeclared_variable_in_rework_or_initializer(self):
        with self.assertRaises(SemanticError) as ctx1:
            validate(parse("construction p { wall x = x + 1; }"))
        self.assertIn("Undeclared", str(ctx1.exception))

        with self.assertRaises(SemanticError) as ctx2:
            validate(parse("construction p { wall x = 1; rework y = 2; }"))
        self.assertIn("Cannot rework undeclared", str(ctx2.exception))

    def test_rejects_wall_inside_control_flow_blocks(self):
        blocks = [
            "construction p { wall x = 1; check (x > 0) { wall y = 2; } }",
            "construction p { wall x = 1; check (x > 0) { report 1; } improvise { wall y = 2; } }",
            "construction p { wall x = 1; meeting (x > 0) { wall y = 2; } }",
        ]
        for bad in blocks:
            with self.subTest(source=bad):
                with self.assertRaises(SemanticError) as ctx:
                    validate(parse(bad))
                self.assertIn("not allowed inside control blocks", str(ctx.exception))

    def test_rejects_integer_literal_above_signed_32bit_max(self):
        program = parse("construction p { wall big = 2147483648; }")
        with self.assertRaises(SemanticError) as ctx:
            validate(program)
        self.assertIn("32-bit maximum", str(ctx.exception))

    def test_parses_string_report_and_rejects_unterminated_or_wall_strings(self):
        program = parse('construction hi { report "Hello World!"; }')
        validate(program)
        with self.assertRaises(LexError):
            parse('construction bad { report "unclosed; }')
        with self.assertRaises(ParseError):
            parse('construction bad { wall msg = "nope"; }')


if __name__ == "__main__":
    unittest.main()
