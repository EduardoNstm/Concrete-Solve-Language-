"""Unit tests for the unified ConcreteSolve CLI."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
BRIDGE_PIER = ROOT / "examples" / "bridge_pier.csol"


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = os.environ.copy()
        existing = cls.env.get("PYTHONPATH")
        cls.env["PYTHONPATH"] = str(SRC_DIR) if not existing else f"{SRC_DIR}{os.pathsep}{existing}"

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "concretesolve", *args],
            cwd=ROOT,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_ast_and_optimize_subcommands(self):
        ast_proc = self._run_cli("ast", str(BRIDGE_PIER))
        self.assertEqual(ast_proc.returncode, 0, ast_proc.stderr)
        self.assertIn("ConstructionProgram(", ast_proc.stdout)

        opt_proc = self._run_cli("optimize", str(BRIDGE_PIER))
        self.assertEqual(opt_proc.returncode, 0, opt_proc.stderr)
        self.assertIn("=== BEFORE OPTIMIZATION ===", opt_proc.stdout)
        self.assertIn("Constant folding: 2 + 3 -> 5", opt_proc.stdout)
        self.assertIn("=== AFTER OPTIMIZATION ===", opt_proc.stdout)

    def test_run_subcommand_outputs_and_trace(self):
        proc = self._run_cli("run", str(BRIDGE_PIER), "--no-opt", "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("20\n15\n999\n5\n", proc.stdout)
        self.assertIn("--- Execution Trace ---", proc.stdout)
        self.assertIn("Step  1 | wall spans = 4", proc.stdout)
        self.assertIn("Final Return Value (bridge_pier): 0", proc.stdout)

    def test_transpile_and_wasm_file_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            c_out = folder / "out.c"
            py_out = folder / "out.py"
            wat_out = folder / "out.wat"
            wasm_out = folder / "out.wasm"

            c_proc = self._run_cli("transpile", str(BRIDGE_PIER), "--target", "c", "-o", str(c_out))
            self.assertEqual(c_proc.returncode, 0, c_proc.stderr)
            self.assertIn("int32_t beams_per_span = 5;", c_out.read_text(encoding="utf-8"))

            py_proc = self._run_cli("transpile", str(BRIDGE_PIER), "--target", "python", "-o", str(py_out))
            self.assertEqual(py_proc.returncode, 0, py_proc.stderr)
            self.assertIn("beams_per_span = 5", py_out.read_text(encoding="utf-8"))

            wasm_proc = self._run_cli(
                "wasm", str(BRIDGE_PIER), "--wat", str(wat_out), "--wasm", str(wasm_out)
            )
            self.assertEqual(wasm_proc.returncode, 0, wasm_proc.stderr)
            self.assertIn("(module", wat_out.read_text(encoding="utf-8"))
            self.assertTrue(wasm_out.read_bytes().startswith(b"\x00asm\x01\x00\x00\x00"))

    def test_invalid_source_and_missing_file_return_nonzero_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bad_src = folder / "bad.csol"
            bad_out = folder / "should_not_exist.c"
            bad_src.write_text("construction bad { wall x = 4 / 2; }", encoding="utf-8")

            err_proc = self._run_cli("transpile", str(bad_src), "--target", "c", "-o", str(bad_out))
            self.assertEqual(err_proc.returncode, 1)
            self.assertIn("Error: Invalid character '/'", err_proc.stderr)
            self.assertFalse(bad_out.exists())

            missing_proc = self._run_cli("run", str(folder / "missing.csol"))
            self.assertEqual(missing_proc.returncode, 2)
            self.assertIn("I/O Error:", missing_proc.stderr)


if __name__ == "__main__":
    unittest.main()

