"""Shared diagnostic exception hierarchy for the ConcreteSolve toolchain."""

from __future__ import annotations


class ConcreteSolveError(Exception):
    """Base error raised by any stage of the ConcreteSolve compiler/runtime."""

    def __init__(
        self,
        message: str,
        line: int | None = None,
        column: int | None = None,
    ) -> None:
        self.message = message
        self.line = line
        self.column = column
        location = (
            f" at line {line}, column {column}"
            if line is not None and column is not None
            else ""
        )
        super().__init__(f"{message}{location}")


class LexError(ConcreteSolveError):
    """Raised during lexical analysis when encountering invalid input characters."""


class ParseError(ConcreteSolveError):
    """Raised during recursive-descent parsing on unexpected token sequences."""


class SemanticError(ConcreteSolveError):
    """Raised when a syntactically valid program breaks language semantic rules."""


class InterpreterError(ConcreteSolveError):
    """Raised during AST interpretation (e.g. step limit exceeded)."""


class CodeGenError(ConcreteSolveError):
    """Raised when an AST cannot be lowered to a target representation."""

