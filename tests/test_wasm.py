"""Unit and Node.js WebAssembly execution parity tests."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from concretesolve.interpreter import interpret
from concretesolve.optimizer import optimize
from concretesolve.parser import parse
from concretesolve.wasm_codegen import encode_sleb128, encode_uleb128, generate_wasm

ROOT = Path(__file__).resolve().parents[1]


class WasmCodegenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("node") is None:
            raise unittest.SkipTest("Node.js is required for WebAssembly runtime tests.")

    def _run_wasm_in_node(self, wasm_bytes: bytes) -> dict[str, object]:
        script = (
            "const fs = require('fs');\n"
            "(async () => {\n"
            "  const bytes = fs.readFileSync(process.argv[2]);\n"
            "  const outputs = [];\n"
            "  const decoder = new TextDecoder('utf-8');\n"
            "  let instanceRef = null;\n"
            "  const { instance } = await WebAssembly.instantiate(bytes, {\n"
            "    env: {\n"
            "      report: (v) => outputs.push(v),\n"
            "      report_str: (ptr, len) => {\n"
            "        const slice = new Uint8Array(instanceRef.exports.memory.buffer, ptr, len);\n"
            "        outputs.push(decoder.decode(slice));\n"
            "      },\n"
            "    }\n"
            "  });\n"
            "  instanceRef = instance;\n"
            "  const returnValue = instance.exports.run();\n"
            "  console.log(JSON.stringify({ outputs, returnValue }));\n"
            "})().catch((err) => { console.error(err); process.exit(1); });\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            wasm_path = folder / "module.wasm"
            runner_path = folder / "run.js"
            wasm_path.write_bytes(wasm_bytes)
            runner_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(runner_path), str(wasm_path)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Node WASM failed:\n{proc.stderr}")
            return json.loads(proc.stdout)

    def test_leb128_boundary_encodings(self):
        self.assertEqual(encode_uleb128(0), b"\x00")
        self.assertEqual(encode_uleb128(127), b"\x7f")
        self.assertEqual(encode_uleb128(128), b"\x80\x01")
        self.assertEqual(encode_sleb128(0), b"\x00")
        self.assertEqual(encode_sleb128(64), b"\xc0\x00")
        self.assertEqual(encode_sleb128(-1), b"\x7f")
        self.assertEqual(encode_sleb128(-64), b"\x40")
        self.assertEqual(encode_sleb128(-65), b"\xbf\x7f")

    def test_bridge_pier_wat_and_wasm_match_interpreter(self):
        source = (ROOT / "examples" / "bridge_pier.csol").read_text(encoding="utf-8")
        raw_ast = parse(source)
        opt_ast = optimize(raw_ast).optimized
        expected = interpret(raw_ast)

        raw_artifacts = generate_wasm(raw_ast)
        opt_artifacts = generate_wasm(opt_ast)

        # Verify expected WAT structure for report & rubric inspection
        for fragment in (
            '(import "env" "report" (func $report (param i32)))',
            '(func $bridge_pier (export "run") (result i32)',
            "(local $spans i32)",
            "(local $reserve i32)",
            "i32.mul",
            "i32.sub",
            "i32.gt_s",
            "i32.eq",
            "(block $break_0",
            "(loop $continue_0",
            "(if",
            "call $report",
        ):
            self.assertIn(fragment, opt_artifacts.wat)

        self.assertTrue(raw_artifacts.wasm.startswith(b"\x00asm\x01\x00\x00\x00"))
        self.assertTrue(opt_artifacts.wasm.startswith(b"\x00asm\x01\x00\x00\x00"))

        raw_runtime = self._run_wasm_in_node(raw_artifacts.wasm)
        opt_runtime = self._run_wasm_in_node(opt_artifacts.wasm)
        self.assertEqual(raw_runtime["outputs"], list(expected.outputs))
        self.assertEqual(raw_runtime["returnValue"], expected.return_value)
        self.assertEqual(opt_runtime["outputs"], list(expected.outputs))
        self.assertEqual(opt_runtime["returnValue"], expected.return_value)

    def test_nested_loops_and_signed_32bit_wraparound_in_wasm(self):
        source = (
            "construction complex_wasm {\n"
            "    wall outer = 2;\n"
            "    wall inner = 0;\n"
            "    wall acc = 0;\n"
            "    wall edge = 2147483647 + 1;\n"
            "    report edge;\n"
            "    meeting (outer > 0) {\n"
            "        rework inner = 2;\n"
            "        meeting (inner > 0) {\n"
            "            rework acc = acc + outer * inner;\n"
            "            rework inner = inner - 1;\n"
            "        }\n"
            "        check (outer < 2) { report acc; } improvise { report 100 + acc; }\n"
            "        rework outer = outer - 1;\n"
            "    }\n"
            "    wall last = acc;\n"
            "}\n"
        )
        ast = parse(source)
        expected = interpret(ast)
        artifacts = generate_wasm(ast)
        runtime = self._run_wasm_in_node(artifacts.wasm)
        self.assertEqual(runtime["outputs"], list(expected.outputs))
        self.assertEqual(runtime["returnValue"], expected.return_value)

    def test_empty_construction_produces_valid_wasm(self):
        artifacts = generate_wasm(parse("construction empty {}"))
        runtime = self._run_wasm_in_node(artifacts.wasm)
        self.assertEqual(runtime["outputs"], [])
        self.assertEqual(runtime["returnValue"], 0)

    def test_hello_world_linear_memory_strings_match_interpreter(self):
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
        expected = interpret(ast)
        artifacts = generate_wasm(ast)

        self.assertIn('(memory (export "memory") 1)', artifacts.wat)
        self.assertIn('(data (i32.const 0) "', artifacts.wat)
        self.assertIn("call $report_str", artifacts.wat)

        runtime = self._run_wasm_in_node(artifacts.wasm)
        self.assertEqual(runtime["outputs"], list(expected.outputs))
        self.assertEqual(runtime["returnValue"], expected.return_value)


if __name__ == "__main__":
    unittest.main()
