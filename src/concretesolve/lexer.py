"""Lexical analyzer for the ConcreteSolve (.csol) language."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import LexError


@dataclass(frozen=True)
class Token:
    """Single lexical token with 1-based source coordinates."""

    kind: str
    value: str
    line: int
    column: int


KEYWORDS: dict[str, str] = {
    "construction": "CONSTRUCTION",
    "wall": "WALL",
    "rework": "REWORK",
    "check": "CHECK",
    "improvise": "IMPROVISE",
    "meeting": "MEETING",
    "report": "REPORT",
}

SINGLE_CHAR_TOKENS: dict[str, str] = {
    "+": "PLUS",
    "-": "MINUS",
    "*": "STAR",
    ">": "GT",
    "<": "LT",
    "=": "ASSIGN",
    "(": "LPAREN",
    ")": "RPAREN",
    "{": "LBRACE",
    "}": "RBRACE",
    ";": "SEMICOLON",
}


def tokenize(source: str) -> list[Token]:
    """Scan source text into a stream of Tokens ending with EOF."""
    tokens: list[Token] = []
    index = 0
    length = len(source)
    line = 1
    column = 1

    while index < length:
        char = source[index]

        if char in " \t\r\n":
            if char == "\n":
                line += 1
                column = 1
            else:
                column += 1
            index += 1
            continue

        if char == "#":
            while index < length and source[index] != "\n":
                index += 1
                column += 1
            continue

        start_line, start_column = line, column

        if char.isascii() and (char.isalpha() or char == "_"):
            end = index + 1
            while end < length:
                current = source[end]
                if not (current.isascii() and (current.isalnum() or current == "_")):
                    break
                end += 1
            lexeme = source[index:end]
            tokens.append(
                Token(KEYWORDS.get(lexeme, "IDENT"), lexeme, start_line, start_column)
            )
            column += end - index
            index = end
            continue

        if char.isascii() and char.isdigit():
            end = index + 1
            while end < length and source[end].isascii() and source[end].isdigit():
                end += 1
            lexeme = source[index:end]
            tokens.append(Token("INTEGER", lexeme, start_line, start_column))
            column += end - index
            index = end
            continue

        if char == "=" and index + 1 < length and source[index + 1] == "=":
            tokens.append(Token("EQEQ", "==", start_line, start_column))
            index += 2
            column += 2
            continue

        if char == '"':
            index += 1
            column += 1
            chars: list[str] = []
            escapes = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"'}
            closed = False
            while index < length:
                current = source[index]
                if current == '"':
                    index += 1
                    column += 1
                    closed = True
                    break
                if current == "\n":
                    break
                if current == "\\":
                    index += 1
                    column += 1
                    if index >= length or source[index] not in escapes:
                        bad = source[index] if index < length else "EOF"
                        raise LexError(
                            f"Unsupported escape sequence '\\{bad}' in string",
                            start_line,
                            column,
                        )
                    chars.append(escapes[source[index]])
                    index += 1
                    column += 1
                    continue
                chars.append(current)
                index += 1
                column += 1
            if not closed:
                raise LexError("Unterminated string literal", start_line, start_column)
            tokens.append(Token("STRING", "".join(chars), start_line, start_column))
            continue

        kind = SINGLE_CHAR_TOKENS.get(char)
        if kind is not None:
            tokens.append(Token(kind, char, start_line, start_column))
            index += 1
            column += 1
            continue

        raise LexError(f"Invalid character {char!r}", start_line, start_column)

    tokens.append(Token("EOF", "", line, column))
    return tokens

