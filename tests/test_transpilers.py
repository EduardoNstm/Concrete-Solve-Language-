"""Integration and unit tests for C and Python transpilers."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from concretesolve.errors import CodeGenError
from concretesolve.interpreter import interpret
from concretesolve.optimizer import optimize
from concretesolve.parser import parse
from concretesolve.transpiler import TRANSPILER_LIMITATIONS, transpile

ROOT = Path(__file__).resolve().parents[1]


class TranspilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("gcc") is None:
            raise unittest.SkipTest("GCC is required for C transpiler integration tests.")

    def _compile_and_run_c(self, c_code: str, folder: Path) -> str:
        c_path = folder / "program.c"
        bin_path = folder / "program"
        c_path.write_text(c_code, encoding="utf-8")
        compiled = subprocess.run(
            ["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-o", str(bin_path), str(c_path)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(compiled.returncode, 0, f"GCC failed:\n{compiled.stderr}\nCode:\n{c_code}")
        executed = subprocess.run([str(bin_path)], text=True, capture_output=True, check=False)
        self.assertEqual(executed.returncode, 0, executed.stderr)
        return executed.stdout

    def _run_python(self, py_code: str, folder: Path) -> str:
        py_path = folder / "program.py"
        py_path.write_text(py_code, encoding="utf-8")
        executed = subprocess.run(
            [sys.executable, str(py_path)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(executed.returncode, 0, f"Python failed:\n{executed.stderr}\nCode:\n{py_code}")
        return executed.stdout

    def test_bridge_pier_parity_across_interpreter_c_and_python(self):
        source = (ROOT / "examples" / "bridge_pier.csol").read_text(encoding="utf-8")
        raw_ast = parse(source)
        opt_ast = optimize(raw_ast).optimized

        expected_lines = [str(v) for v in interpret(raw_ast).outputs]
        expected_stdout = "\n".join(expected_lines) + "\n"

        c_raw = transpile(raw_ast, "c")
        c_opt = transpile(opt_ast, "c")
        py_raw = transpile(raw_ast, "python")
        py_opt = transpile(opt_ast, "python")

        self.assertIn("2 + 1 * 3", c_raw)
        self.assertIn("int32_t beams_per_span = 5;", c_opt)
        self.assertIn("2 + 1 * 3", py_raw)
        self.assertIn("beams_per_span = 5", py_opt)

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(self._compile_and_run_c(c_raw, folder), expected_stdout)
            self.assertEqual(self._compile_and_run_c(c_opt, folder), expected_stdout)
            self.assertEqual(self._run_python(py_raw, folder), expected_stdout)
            self.assertEqual(self._run_python(py_opt, folder), expected_stdout)

    def test_handles_empty_blocks_parentheses_and_all_comparators(self):
        source = (
            "construction edge {\n"
            "    wall a = (2 + 3) * 4;\n"
            "    wall b = 10;\n"
            "    check (a < b) {} improvise { report a - b; }\n"
            "    check (b > 5) { report b; }\n"
            "    meeting (b == 10) { rework b = b - 1; report b; }\n"
            "}\n"
        )
        ast = parse(source)
        expected_stdout = "\n".join(str(v) for v in interpret(ast).outputs) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(self._compile_and_run_c(transpile(ast, "c"), folder), expected_stdout)
            self.assertEqual(self._run_python(transpile(ast, "python"), folder), expected_stdout)

    def test_empty_construction_compiles_without_warnings_and_passes_python(self):
        ast = parse("construction empty {}")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(self._compile_and_run_c(transpile(ast, "c"), folder), "")
            self.assertEqual(self._run_python(transpile(ast, "python"), folder), "")

    def test_rejects_unknown_target_and_documents_limitations(self):
        ast = parse("construction p { wall x = 1; }")
        with self.assertRaises(CodeGenError):
            transpile(ast, "rust")
        self.assertGreaterEqual(len(TRANSPILER_LIMITATIONS), 3)

    def test_hello_world_string_outputs_match_across_interpreter_c_and_python(self):
        source = (
            'construction hello_construction {\n'
            '    wall coffee_cups = 1 + 2 * 1;\n'
            '    wall bricks = (4 + 1) * 2;\n'
            '    wall score = 100;\n'
            '    report "Hello World! Welcome to ConcreteSolve!";\n'
            '    meeting (coffee_cups > 0) {\n'
            '        check (coffee_cups == 2) {\n'
            '            report "Coffee break jackpot! (+50 score)";\n'
            '            rework score = score + 50;\n'
            '        } improvise {\n'
            '            check (bricks < 8) { report "404: Running low on bricks!"; }\n'
            '            improvise { report bricks; }\n'
            '        }\n'
            '        rework bricks = bricks - 2;\n'
            '        rework coffee_cups = coffee_cups - 1;\n'
            '    }\n'
            '    report "Final site score:";\n'
            '    report score;\n'
            '}\n'
        )
        ast = optimize(parse(source)).optimized
        expected_stdout = "\n".join(str(v) for v in interpret(ast).outputs) + "\n"
        self.assertIn("Hello World! Welcome to ConcreteSolve!", expected_stdout)

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(self._compile_and_run_c(transpile(ast, "c"), folder), expected_stdout)
            self.assertEqual(self._run_python(transpile(ast, "python"), folder), expected_stdout)


if __name__ == "__main__":
    unittest.main()

