"""ConcreteSolve educational language toolchain package."""

from .ast_nodes import (
    ASTNode,
    ASTVisitor,
    BinaryOp,
    CheckIf,
    CompareOp,
    ConstructionProgram,
    Expression,
    MeetingLoop,
    NumberLiteral,
    ReportPrint,
    ReworkAssignment,
    Statement,
    StringLiteral,
    WallDeclaration,
    WallRef,
    format_ast,
)
from .errors import (
    CodeGenError,
    ConcreteSolveError,
    InterpreterError,
    LexError,
    ParseError,
    SemanticError,
)
from .interpreter import ExecutionResult, Interpreter, TraceStep, interpret, to_i32
from .lexer import Token, tokenize
from .optimizer import OptimizationResult, Optimizer, optimize, pretty_print_source
from .parser import Parser, parse
from .semantic import MAX_INT32, validate
from .transpiler import (
    TRANSPILER_LIMITATIONS,
    CTranspiler,
    PythonTranspiler,
    transpile,
)
from .wasm_codegen import WasmArtifacts, WasmCodeGenerator, generate_wasm
from .web_server import compile_bundle, create_server, serve_playground

__all__ = [
    "ASTNode",
    "ASTVisitor",
    "BinaryOp",
    "CTranspiler",
    "CheckIf",
    "CodeGenError",
    "CompareOp",
    "ConcreteSolveError",
    "ConstructionProgram",
    "ExecutionResult",
    "Expression",
    "Interpreter",
    "InterpreterError",
    "LexError",
    "MAX_INT32",
    "MeetingLoop",
    "NumberLiteral",
    "OptimizationResult",
    "Optimizer",
    "ParseError",
    "Parser",
    "PythonTranspiler",
    "ReportPrint",
    "ReworkAssignment",
    "SemanticError",
    "Statement",
    "StringLiteral",
    "TRANSPILER_LIMITATIONS",
    "Token",
    "TraceStep",
    "WallDeclaration",
    "WallRef",
    "WasmArtifacts",
    "WasmCodeGenerator",
    "compile_bundle",
    "create_server",
    "format_ast",
    "generate_wasm",
    "interpret",
    "optimize",
    "parse",
    "pretty_print_source",
    "serve_playground",
    "to_i32",
    "tokenize",
    "transpile",
    "validate",
]
