"""Unified command-line interface for the ConcreteSolve toolchain."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .ast_nodes import ConstructionProgram, format_ast
from .errors import ConcreteSolveError
from .interpreter import interpret
from .optimizer import optimize
from .parser import parse
from .semantic import validate
from .transpiler import transpile
from .wasm_codegen import generate_wasm
from .web_server import serve_playground


def _load_validated_ast(source_path: Path, apply_opt: bool) -> ConstructionProgram:
    source = source_path.read_text(encoding="utf-8")
    program = parse(source)
    validate(program)
    if apply_opt:
        return optimize(program).optimized
    return program


def _write_text_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_bytes_file(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="concretesolve",
        description="ConcreteSolve (.csol) educational language toolchain CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ast_cmd = subparsers.add_parser("ast", help="Print hierarchical OOP AST.")
    ast_cmd.add_argument("source", type=Path, help="Path to .csol blueprint source file.")
    ast_cmd.add_argument("--no-opt", action="store_true", help="Print unoptimized AST.")

    run_cmd = subparsers.add_parser("run", help="Execute program using the OOP interpreter.")
    run_cmd.add_argument("source", type=Path, help="Path to .csol blueprint source file.")
    run_cmd.add_argument("--trace", action="store_true", help="Print step-by-step execution trace.")
    run_cmd.add_argument("--no-opt", action="store_true", help="Execute unoptimized AST.")
    run_cmd.add_argument(
        "--max-steps",
        type=int,
        default=10_000,
        help="Maximum execution steps before aborting loop (default: 10000).",
    )

    opt_cmd = subparsers.add_parser("optimize", help="Display before/after AST optimization report.")
    opt_cmd.add_argument("source", type=Path, help="Path to .csol blueprint source file.")

    trans_cmd = subparsers.add_parser("transpile", help="Transpile ConcreteSolve to C or Python.")
    trans_cmd.add_argument("source", type=Path, help="Path to .csol blueprint source file.")
    trans_cmd.add_argument(
        "--target",
        required=True,
        choices=("c", "python"),
        help="Target output language.",
    )
    trans_cmd.add_argument("-o", "--output", type=Path, help="Write transpiled output to file.")
    trans_cmd.add_argument("--no-opt", action="store_true", help="Transpile unoptimized AST.")

    wasm_cmd = subparsers.add_parser("wasm", help="Generate WebAssembly Text (.wat) and binary (.wasm).")
    wasm_cmd.add_argument("source", type=Path, help="Path to .csol blueprint source file.")
    wasm_cmd.add_argument("--wat", type=Path, help="Output path for .wat text file.")
    wasm_cmd.add_argument("--wasm", type=Path, help="Output path for .wasm binary file.")
    wasm_cmd.add_argument("--no-opt", action="store_true", help="Lower unoptimized AST.")

    serve_cmd = subparsers.add_parser("serve", help="Run the interactive web compiler server.")
    serve_cmd.add_argument("--dir", type=Path, default=Path("dist/web"), help="Static web bundle directory.")
    serve_cmd.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0).")
    serve_cmd.add_argument("--port", type=int, default=8080, help="TCP port (default: 8080).")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    apply_opt = not getattr(args, "no_opt", False)

    try:
        if args.command == "ast":
            program = _load_validated_ast(args.source, apply_opt=apply_opt)
            print(format_ast(program))
            return 0

        if args.command == "run":
            program = _load_validated_ast(args.source, apply_opt=apply_opt)
            result = interpret(program, max_steps=args.max_steps)
            for value in result.outputs:
                print(value)
            if args.trace:
                print("\n--- Execution Trace ---")
                print(result.format_trace())
                print(f"Final Return Value ({result.program_name}): {result.return_value}")
            return 0

        if args.command == "optimize":
            source = args.source.read_text(encoding="utf-8")
            program = parse(source)
            report = optimize(program)
            print(report.format_report())
            return 0

        if args.command == "transpile":
            program = _load_validated_ast(args.source, apply_opt=apply_opt)
            output_code = transpile(program, args.target)
            if args.output is not None:
                _write_text_file(args.output, output_code)
                print(f"Transpiled ({args.target}) -> {args.output}")
            else:
                print(output_code, end="")
            return 0

        if args.command == "wasm":
            program = _load_validated_ast(args.source, apply_opt=apply_opt)
            artifacts = generate_wasm(program)
            wrote_any = False
            if args.wat is not None:
                _write_text_file(args.wat, artifacts.wat)
                print(f"Generated WAT -> {args.wat}")
                wrote_any = True
            if args.wasm is not None:
                _write_bytes_file(args.wasm, artifacts.wasm)
                print(f"Generated WASM ({len(artifacts.wasm)} bytes) -> {args.wasm}")
                wrote_any = True
            if not wrote_any:
                print(artifacts.wat, end="")
            return 0

        if args.command == "serve":
            return serve_playground(directory=args.dir, host=args.host, port=args.port)

    except OSError as error:
        print(f"I/O Error: {error}", file=sys.stderr)
        return 2
    except ConcreteSolveError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

