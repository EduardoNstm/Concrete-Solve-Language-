"""Local HTTP server and safe in-memory compile API for the ConcreteSolve online playground."""

from __future__ import annotations

import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any

from .ast_nodes import format_ast
from .errors import ConcreteSolveError
from .interpreter import interpret
from .optimizer import optimize
from .parser import parse
from .semantic import validate
from .transpiler import transpile
from .wasm_codegen import generate_wasm

MAX_REQUEST_BYTES = 65_536
MAX_INTERPRETER_STEPS = 5_000


def compile_bundle(
    source: str,
    *,
    use_optimizer: bool = True,
    max_steps: int = MAX_INTERPRETER_STEPS,
) -> tuple[int, dict[str, Any]]:
    """Run the full ConcreteSolve toolchain safely in memory and return (http_status, payload)."""
    if not isinstance(source, str):
        return 400, {
            "ok": False,
            "errorType": "BadRequest",
            "message": "Field 'source' must be a string.",
            "line": None,
            "column": None,
            "formatted": "BadRequest: Field 'source' must be a string.",
        }

    if len(source.encode("utf-8")) > MAX_REQUEST_BYTES:
        return 413, {
            "ok": False,
            "errorType": "PayloadTooLarge",
            "message": f"Source exceeds {MAX_REQUEST_BYTES} byte limit.",
            "line": None,
            "column": None,
            "formatted": f"PayloadTooLarge: Source exceeds {MAX_REQUEST_BYTES} byte limit.",
        }

    try:
        raw_ast = parse(source)
        validate(raw_ast)
        opt_result = optimize(raw_ast)
        active_ast = opt_result.optimized if use_optimizer else raw_ast

        exec_result = interpret(active_ast, max_steps=max_steps)
        c_code = transpile(active_ast, "c")
        py_code = transpile(active_ast, "python")
        wasm_artifacts = generate_wasm(active_ast)

        return 200, {
            "ok": True,
            "programName": active_ast.name,
            "optimized": use_optimizer,
            "changesCount": len(opt_result.changes),
            "changes": list(opt_result.changes),
            "outputs": list(exec_result.outputs),
            "returnValue": exec_result.return_value,
            "stepsCount": len(exec_result.trace),
            "trace": exec_result.format_trace(),
            "optDiff": opt_result.format_report(),
            "cCode": c_code,
            "pyCode": py_code,
            "ast": format_ast(active_ast),
            "wat": wasm_artifacts.wat,
            "wasmBase64": base64.b64encode(wasm_artifacts.wasm).decode("ascii"),
            "wasmBytes": len(wasm_artifacts.wasm),
        }
    except ConcreteSolveError as error:
        return 422, {
            "ok": False,
            "errorType": type(error).__name__,
            "message": error.message,
            "line": error.line,
            "column": error.column,
            "formatted": f"{type(error).__name__}: {error}",
        }
    except RecursionError:
        return 422, {
            "ok": False,
            "errorType": "RecursionLimit",
            "message": "Expression nesting exceeds parser recursion depth limit.",
            "line": None,
            "column": None,
            "formatted": "RecursionLimit: Expression nesting exceeds parser recursion depth limit.",
        }


class ConcreteSolveHTTPHandler(SimpleHTTPRequestHandler):
    """Serves static web bundle files and handles POST /api/compile safely."""

    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".wasm": "application/wasm",
        ".wat": "text/plain; charset=utf-8",
        ".csol": "text/plain; charset=utf-8",
    }

    def __init__(self, *args: Any, quiet: bool = False, **kwargs: Any) -> None:
        self._quiet = quiet
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        if not self._quiet:
            super().log_message(format, *args)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        if self.path != "/api/compile":
            self._send_json(
                404,
                {
                    "ok": False,
                    "errorType": "NotFound",
                    "message": f"Unknown API endpoint: {self.path}",
                    "line": None,
                    "column": None,
                    "formatted": f"NotFound: Unknown API endpoint: {self.path}",
                },
            )
            return

        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            self._send_json(
                400,
                {
                    "ok": False,
                    "errorType": "BadRequest",
                    "message": "Missing Content-Length header.",
                    "line": None,
                    "column": None,
                    "formatted": "BadRequest: Missing Content-Length header.",
                },
            )
            return

        try:
            content_length = int(raw_len)
        except ValueError:
            self._send_json(
                400,
                {
                    "ok": False,
                    "errorType": "BadRequest",
                    "message": "Invalid Content-Length header.",
                    "line": None,
                    "column": None,
                    "formatted": "BadRequest: Invalid Content-Length header.",
                },
            )
            return

        if content_length < 0 or content_length > MAX_REQUEST_BYTES + 4096:
            self._send_json(
                413,
                {
                    "ok": False,
                    "errorType": "PayloadTooLarge",
                    "message": f"Request body exceeds {MAX_REQUEST_BYTES} byte limit.",
                    "line": None,
                    "column": None,
                    "formatted": f"PayloadTooLarge: Request body exceeds {MAX_REQUEST_BYTES} byte limit.",
                },
            )
            return

        body = self.rfile.read(content_length)
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            self._send_json(
                400,
                {
                    "ok": False,
                    "errorType": "BadRequest",
                    "message": f"Malformed JSON request: {error}",
                    "line": None,
                    "column": None,
                    "formatted": f"BadRequest: Malformed JSON request: {error}",
                },
            )
            return

        if not isinstance(data, dict) or "source" not in data:
            self._send_json(
                400,
                {
                    "ok": False,
                    "errorType": "BadRequest",
                    "message": "JSON object must include 'source'.",
                    "line": None,
                    "column": None,
                    "formatted": "BadRequest: JSON object must include 'source'.",
                },
            )
            return

        use_optimizer = bool(data.get("optimize", True))
        status, payload = compile_bundle(data["source"], use_optimizer=use_optimizer)
        self._send_json(status, payload)


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(
    directory: Path,
    host: str = "127.0.0.1",
    port: int = 8080,
    quiet: bool = False,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer bound to host:port serving directory."""
    handler = partial(
        ConcreteSolveHTTPHandler,
        directory=str(directory.resolve()),
        quiet=quiet,
    )
    return _ReusableThreadingHTTPServer((host, port), handler)


def serve_playground(directory: Path, host: str = "0.0.0.0", port: int = 8080) -> int:
    """Start the interactive ConcreteSolve web server until interrupted."""
    server = create_server(directory=directory, host=host, port=port, quiet=False)
    print(f"Serving ConcreteSolve Online Compiler at http://localhost:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ConcreteSolve server.")
    finally:
        server.shutdown()
        server.server_close()
    return 0

