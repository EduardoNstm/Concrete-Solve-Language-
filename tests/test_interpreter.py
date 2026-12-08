"""Unit tests for the ConcreteSolve OOP AST interpreter and execution trace."""

from __future__ import annotations

from pathlib import Path
import unittest

from concretesolve.errors import InterpreterError
from concretesolve.interpreter import interpret
from concretesolve.parser import parse

ROOT = Path(__file__).resolve().parents[1]


class InterpreterTests(unittest.TestCase):
    def test_executes_bridge_pier_reference_with_step_trace(self):
        source = (ROOT / "examples" / "bridge_pier.csol").read_text(encoding="utf-8")
        result = interpret(parse(source))

        self.assertEqual(result.program_name, "bridge_pier")
        self.assertEqual(result.outputs, (20, 15, 999, 5))
        self.assertEqual(
            result.final_state,
            {"spans": 4, "beams_per_span": 5, "total_beams": 20, "reserve": 0},
        )
        self.assertEqual(result.return_value, 0)

        formatted = result.format_trace()
        self.assertIn("Step  1 | wall spans = 4", formatted)
        self.assertIn("State: {spans: 4, beams_per_span: 5}", formatted)
        self.assertIn("meeting (reserve > 0) -> true", formatted)
        self.assertIn("Output: 20", formatted)
        self.assertIn("Output: 999", formatted)
        self.assertIn("meeting (reserve > 0) -> false", formatted)

    def test_evaluates_parentheses_and_operator_precedence(self):
        program = parse(
            "construction calc {\n"
            "    wall a = 2 + 3 * 4;\n"
            "    wall b = (2 + 3) * 4;\n"
            "    wall c = 20 - 5 - 3;\n"
            "    report a; report b; report c;\n"
            "}\n"
        )
        result = interpret(program)
        self.assertEqual(result.outputs, (14, 20, 12))
        self.assertEqual(result.return_value, 12)

    def test_executes_check_then_and_improvise_branches(self):
        program = parse(
            "construction branch_test {\n"
            "    wall x = 3;\n"
            "    check (x < 5) { report 100; } improvise { report 200; }\n"
            "    check (x == 9) { report 300; } improvise { report 400; }\n"
            "    check (x > 10) { report 500; }\n"
            "}\n"
        )
        result = interpret(program)
        self.assertEqual(result.outputs, (100, 400))

    def test_wraps_signed_32_bit_overflow(self):
        program = parse(
            "construction wrap {\n"
            "    wall big = 2147483647;\n"
            "    wall wrapped = big + 1;\n"
            "    report wrapped;\n"
            "}\n"
        )
        result = interpret(program)
        self.assertEqual(result.outputs, (-2147483648,))
        self.assertEqual(result.return_value, -2147483648)

    def test_empty_construction_returns_zero(self):
        result = interpret(parse("construction empty {}"))
        self.assertEqual(result.outputs, ())
        self.assertEqual(result.return_value, 0)
        self.assertEqual(result.format_trace(), "(empty execution trace)")

    def test_aborts_infinite_meeting_loop(self):
        program = parse(
            "construction forever {\n"
            "    wall x = 1;\n"
            "    meeting (x > 0) { rework x = x + 1; }\n"
            "}\n"
        )
        with self.assertRaises(InterpreterError) as ctx:
            interpret(program, max_steps=25)
        self.assertIn("exceeding 25 steps", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

