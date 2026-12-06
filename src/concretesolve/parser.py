"""LL(1) recursive-descent parser for the ConcreteSolve (.csol) language."""

from __future__ import annotations

from .ast_nodes import (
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
)
from .errors import ParseError
from .lexer import Token, tokenize


class Parser:
    """Builds an immutable OOP AST from a ConcreteSolve token stream."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.position = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.position]

    def _take(self, kind: str) -> Token:
        token = self.current
        if token.kind != kind:
            found = token.value or "end of file"
            raise ParseError(
                f"Expected {kind}, found {found!r}",
                token.line,
                token.column,
            )
        self.position += 1
        return token

    def parse(self) -> ConstructionProgram:
        """Parse a full `construction <name> { ... }` program."""
        header = self._take("CONSTRUCTION")
        name = self._take("IDENT").value
        body = self._block()
        self._take("EOF")
        return ConstructionProgram(name=name, body=body, line=header.line, column=header.column)

    def _block(self) -> tuple[Statement, ...]:
        self._take("LBRACE")
        statements: list[Statement] = []
        while self.current.kind != "RBRACE":
            if self.current.kind == "EOF":
                token = self.current
                raise ParseError("Unclosed '{' block", token.line, token.column)
            statements.append(self._statement())
        self._take("RBRACE")
        return tuple(statements)

    def _statement(self) -> Statement:
        token = self.current
        if token.kind == "WALL":
            return self._wall_declaration()
        if token.kind == "REWORK":
            return self._rework_assignment()
        if token.kind == "CHECK":
            return self._check_if()
        if token.kind == "MEETING":
            return self._meeting_loop()
        if token.kind == "REPORT":
            return self._report_print()
        found = token.value or "end of file"
        raise ParseError(
            f"Expected a statement (wall, rework, check, meeting, report), found {found!r}",
            token.line,
            token.column,
        )

    def _wall_declaration(self) -> WallDeclaration:
        kw = self._take("WALL")
        name = self._take("IDENT").value
        self._take("ASSIGN")
        initializer = self._expression()
        self._take("SEMICOLON")
        return WallDeclaration(name=name, initializer=initializer, line=kw.line, column=kw.column)

    def _rework_assignment(self) -> ReworkAssignment:
        kw = self._take("REWORK")
        name = self._take("IDENT").value
        self._take("ASSIGN")
        value = self._expression()
        self._take("SEMICOLON")
        return ReworkAssignment(name=name, value=value, line=kw.line, column=kw.column)

    def _check_if(self) -> CheckIf:
        kw = self._take("CHECK")
        self._take("LPAREN")
        condition = self._condition()
        self._take("RPAREN")
        then_body = self._block()
        improvise_body: tuple[Statement, ...] = ()
        if self.current.kind == "IMPROVISE":
            self._take("IMPROVISE")
            improvise_body = self._block()
        return CheckIf(
            condition=condition,
            then_body=then_body,
            improvise_body=improvise_body,
            line=kw.line,
            column=kw.column,
        )

    def _meeting_loop(self) -> MeetingLoop:
        kw = self._take("MEETING")
        self._take("LPAREN")
        condition = self._condition()
        self._take("RPAREN")
        body = self._block()
        return MeetingLoop(condition=condition, body=body, line=kw.line, column=kw.column)

    def _report_print(self) -> ReportPrint:
        kw = self._take("REPORT")
        if self.current.kind == "STRING":
            str_tok = self._take("STRING")
            expression: Expression | StringLiteral = StringLiteral(
                str_tok.value, line=str_tok.line, column=str_tok.column
            )
        else:
            expression = self._expression()
        self._take("SEMICOLON")
        return ReportPrint(expression=expression, line=kw.line, column=kw.column)

    def _condition(self) -> CompareOp:
        left = self._expression()
        token = self.current
        if token.kind not in {"GT", "LT", "EQEQ"}:
            found = token.value or "end of file"
            raise ParseError(
                f"Expected comparator ('>', '<', '=='), found {found!r}",
                token.line,
                token.column,
            )
        self.position += 1
        right = self._expression()
        return CompareOp(
            operator=token.value,
            left=left,
            right=right,
            line=token.line,
            column=token.column,
        )

    def _expression(self) -> Expression:
        return self._additive()

    def _additive(self) -> Expression:
        expr = self._multiplicative()
        while self.current.kind in {"PLUS", "MINUS"}:
            op = self.current
            self.position += 1
            right = self._multiplicative()
            expr = BinaryOp(op.value, expr, right, line=op.line, column=op.column)
        return expr

    def _multiplicative(self) -> Expression:
        expr = self._primary()
        while self.current.kind == "STAR":
            op = self.current
            self.position += 1
            right = self._primary()
            expr = BinaryOp("*", expr, right, line=op.line, column=op.column)
        return expr

    def _primary(self) -> Expression:
        token = self.current
        if token.kind == "INTEGER":
            self.position += 1
            return NumberLiteral(int(token.value), line=token.line, column=token.column)
        if token.kind == "IDENT":
            self.position += 1
            return WallRef(token.value, line=token.line, column=token.column)
        if token.kind == "LPAREN":
            self._take("LPAREN")
            inner = self._expression()
            self._take("RPAREN")
            return inner
        found = token.value or "end of file"
        raise ParseError(
            f"Expected integer literal, identifier, or '(', found {found!r}",
            token.line,
            token.column,
        )


def parse(source: str) -> ConstructionProgram:
    """Lex and parse ConcreteSolve source code into a ConstructionProgram AST."""
    return Parser(tokenize(source)).parse()

