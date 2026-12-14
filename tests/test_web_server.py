"""Unit and HTTP integration tests for the interactive online compiler server."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import threading
import unittest
import urllib.error
import urllib.request

from concretesolve.web_server import MAX_REQUEST_BYTES, compile_bundle, create_server

ROOT = Path(__file__).resolve().parents[1]


class WebServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(directory=ROOT / "web", host="127.0.0.1", port=0, quiet=True)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _post_json(self, path: str, body: bytes) -> tuple[int, dict[str, object]]:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_static_index_served_over_http(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
        self.assertIn("ConcreteSolve", html)
        self.assertIn("Compile &amp; Run", html)

    def test_compile_endpoint_builds_custom_program_and_toggles_optimization(self):
        source = (
            "construction custom_wall {\n"
            "    wall a = 2 + 3 * 4;\n"
            "    wall b = a + 0;\n"
            "    report b;\n"
            "}\n"
        )
        status_opt, data_opt = self._post_json(
            "/api/compile",
            json.dumps({"source": source, "optimize": True}).encode("utf-8"),
        )
        self.assertEqual(status_opt, 200)
        self.assertTrue(data_opt["ok"])
        self.assertEqual(data_opt["programName"], "custom_wall")
        self.assertEqual(data_opt["outputs"], [14])
        self.assertEqual(data_opt["returnValue"], 14)
        self.assertIn("i32.const 14", data_opt["wat"])
        self.assertIn("int32_t a = 14;", data_opt["cCode"])
        self.assertIn("a = 14", data_opt["pyCode"])
        self.assertIn("ConstructionProgram(", data_opt["ast"])
        self.assertIn("Step 1", data_opt["trace"])

        wasm_bytes = base64.b64decode(data_opt["wasmBase64"])
        self.assertTrue(wasm_bytes.startswith(b"\x00asm\x01\x00\x00\x00"))
        self.assertEqual(len(wasm_bytes), data_opt["wasmBytes"])

        status_raw, data_raw = self._post_json(
            "/api/compile",
            json.dumps({"source": source, "optimize": False}).encode("utf-8"),
        )
        self.assertEqual(status_raw, 200)
        self.assertEqual(data_raw["outputs"], [14])
        self.assertIn("2 + 3 * 4", data_raw["cCode"])

    def test_user_errors_and_infinite_loops_return_clean_422_without_crash(self):
        error_cases = [
            ("LexError", "construction bad { wall x = 4 / 2; }"),
            ("ParseError", "construction bad { wall x = 1; check (x >= 0) { report x; } }"),
            ("SemanticError", "construction bad { rework missing = 1; }"),
            ("InterpreterError", "construction loop { wall x = 1; meeting (x > 0) { rework x = x + 1; } }"),
        ]
        for expected_type, bad_src in error_cases:
            with self.subTest(error_type=expected_type):
                status, data = self._post_json(
                    "/api/compile",
                    json.dumps({"source": bad_src}).encode("utf-8"),
                )
                self.assertEqual(status, 422)
                self.assertFalse(data["ok"])
                self.assertEqual(data["errorType"], expected_type)
                self.assertIn(expected_type, data["formatted"])

        # Deep expression nesting must not crash with unhandled RecursionError
        deep_expr = "(" * 600 + "1" + ")" * 600
        status_rec, data_rec = compile_bundle(f"construction deep {{ wall x = {deep_expr}; }}")
        self.assertEqual(status_rec, 422)
        self.assertFalse(data_rec["ok"])
        self.assertEqual(data_rec["errorType"], "RecursionLimit")

        # Server must stay alive and healthy immediately after handling errors
        ok_status, ok_data = self._post_json(
            "/api/compile",
            json.dumps({"source": "construction ok { wall x = 7; report x; }"}).encode("utf-8"),
        )
        self.assertEqual(ok_status, 200)
        self.assertEqual(ok_data["outputs"], [7])

    def test_malformed_requests_and_oversized_payload_guards(self):
        status_bad_json, bad_json = self._post_json("/api/compile", b"{not json")
        self.assertEqual(status_bad_json, 400)
        self.assertEqual(bad_json["errorType"], "BadRequest")

        status_missing, missing_src = self._post_json("/api/compile", b'{"optimize": true}')
        self.assertEqual(status_missing, 400)
        self.assertEqual(missing_src["errorType"], "BadRequest")

        status_404, not_found = self._post_json("/api/nope", b"{}")
        self.assertEqual(status_404, 404)
        self.assertEqual(not_found["errorType"], "NotFound")

        oversized = "x" * (MAX_REQUEST_BYTES + 10)
        status_big, big_payload = compile_bundle(oversized)
        self.assertEqual(status_big, 413)
        self.assertEqual(big_payload["errorType"], "PayloadTooLarge")


if __name__ == "__main__":
    unittest.main()

