"""Unit tests for AST optimization passes and semantic preservation."""

from __future__ import annotations

from pathlib import Path
import unittest

from concretesolve.ast_nodes import NumberLiteral, WallDeclaration, WallRef
from concretesolve.interpreter import interpret
from concretesolve.optimizer import optimize, pretty_print_source
from concretesolve.parser import parse
from concretesolve.semantic import validate

ROOT = Path(__file__).resolve().parents[1]


class OptimizerTests(unittest.TestCase):
    def test_optimizes_bridge_pier_and_preserves_semantics(self):
        source = (ROOT / "examples" / "bridge_pier.csol").read_text(encoding="utf-8")
        original = parse(source)
        opt_result = optimize(original)

        # beams_per_span = 2 + 1 * 3 -> 5 ; reserve = total_beams + 0 -> total_beams
        beams_decl = opt_result.optimized.body[1]
        reserve_decl = opt_result.optimized.body[3]
        assert isinstance(beams_decl, WallDeclaration)
        assert isinstance(reserve_decl, WallDeclaration)
        self.assertIsInstance(beams_decl.initializer, NumberLiteral)
        assert isinstance(beams_decl.initializer, NumberLiteral)
        self.assertEqual(beams_decl.initializer.value, 5)
        self.assertIsInstance(reserve_decl.initializer, WallRef)
        assert isinstance(reserve_decl.initializer, WallRef)
        self.assertEqual(reserve_decl.initializer.name, "total_beams")

        self.assertGreaterEqual(len(opt_result.changes), 3)
        report_text = opt_result.format_report()
        self.assertIn("BEFORE OPTIMIZATION", report_text)
        self.assertIn("AFTER OPTIMIZATION", report_text)
        self.assertIn("wall beams_per_span = 5;", report_text)
        self.assertIn("wall reserve = total_beams;", report_text)

        # Re-parsed pretty source must stay valid and semantically identical
        reparsed = parse(pretty_print_source(opt_result.optimized))
        validate(reparsed)

        raw_exec = interpret(original)
        opt_exec = interpret(opt_result.optimized)
        reparsed_exec = interpret(reparsed)
        self.assertEqual(raw_exec.outputs, opt_exec.outputs)
        self.assertEqual(raw_exec.final_state, opt_exec.final_state)
        self.assertEqual(raw_exec.return_value, opt_exec.return_value)
        self.assertEqual(raw_exec.outputs, reparsed_exec.outputs)

    def test_algebraic_identities_and_zero_annihilation_preserve_semantics(self):
        source = (
            "construction alg {\n"
            "    wall a = 7;\n"
            "    wall b = (a + 0) * 1;\n"
            "    wall c = (0 + a) - 0;\n"
            "    wall d = 1 * b;\n"
            "    wall e = d * 0;\n"
            "    wall f = 0 * (a + b + c);\n"
            "    report b; report c; report d; report e; report f;\n"
            "}\n"
        )
        original = parse(source)
        opt_result = optimize(original)
        pretty = pretty_print_source(opt_result.optimized)
        self.assertIn("wall e = 0;", pretty)
        self.assertIn("wall f = 0;", pretty)

        raw_exec = interpret(original)
        opt_exec = interpret(opt_result.optimized)
        self.assertEqual(raw_exec.outputs, (7, 7, 7, 0, 0))
        self.assertEqual(raw_exec.outputs, opt_exec.outputs)
        self.assertEqual(raw_exec.final_state, opt_exec.final_state)

    def test_eliminates_constant_check_and_dead_meeting_branches(self):
        source = (
            "construction branches {\n"
            "    wall x = 10;\n"
            "    check (3 * 2 > 4) { report x; } improvise { report 999; }\n"
            "    check (2 == 5) { report 888; } improvise { rework x = x + 5; }\n"
            "    meeting (1 > 9) { report 777; }\n"
            "    report x;\n"
            "}\n"
        )
        original = parse(source)
        opt_result = optimize(original)
        pretty = pretty_print_source(opt_result.optimized)
        self.assertNotIn("999", pretty)
        self.assertNotIn("888", pretty)
        self.assertNotIn("777", pretty)
        self.assertNotIn("meeting", pretty)

        raw_exec = interpret(original)
        opt_exec = interpret(opt_result.optimized)
        self.assertEqual(raw_exec.outputs, (10, 15))
        self.assertEqual(raw_exec.outputs, opt_exec.outputs)
        self.assertEqual(raw_exec.final_state, opt_exec.final_state)

    def test_negative_constant_subtraction_stays_valid_concretesolve_syntax(self):
        source = "construction neg { wall x = 2 - 5; report x; }"
        original = parse(source)
        opt_result = optimize(original)
        pretty = pretty_print_source(opt_result.optimized)
        # Must remain re-parseable without invalid unary literal syntax
        reparsed = parse(pretty)
        self.assertEqual(interpret(original).outputs, (-3,))
        self.assertEqual(interpret(reparsed).outputs, (-3,))


if __name__ == "__main__":
    unittest.main()
