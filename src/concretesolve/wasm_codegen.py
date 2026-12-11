"""WebAssembly Text (.wat) and binary (.wasm) generator for ConcreteSolve."""

from __future__ import annotations

from dataclasses import dataclass

from .ast_nodes import (
    ASTVisitor,
    BinaryOp,
    CheckIf,
    CompareOp,
    ConstructionProgram,
    MeetingLoop,
    NumberLiteral,
    ReportPrint,
    ReworkAssignment,
    Statement,
    StringLiteral,
    WallDeclaration,
    WallRef,
)
from .errors import CodeGenError
from .interpreter import format_expression
from .semantic import validate

WASM_MAGIC_VERSION = b"\x00asm\x01\x00\x00\x00"

# WebAssembly MVP opcodes used by ConcreteSolve
OP_BLOCK = 0x02
OP_LOOP = 0x03
OP_IF = 0x04
OP_ELSE = 0x05
OP_END = 0x0B
OP_BR = 0x0C
OP_BR_IF = 0x0D
OP_CALL = 0x10
OP_LOCAL_GET = 0x20
OP_LOCAL_SET = 0x21
OP_I32_CONST = 0x41
OP_I32_EQZ = 0x45
OP_I32_EQ = 0x46
OP_I32_LT_S = 0x48
OP_I32_GT_S = 0x4A
OP_I32_ADD = 0x6A
OP_I32_SUB = 0x6B
OP_I32_MUL = 0x6C

BLOCK_VOID = 0x40
VALTYPE_I32 = 0x7F


def encode_uleb128(value: int) -> bytes:
    """Encode a non-negative integer in unsigned LEB128."""
    if value < 0:
        raise ValueError(f"Unsigned LEB128 requires value >= 0, got {value}")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value != 0:
            byte |= 0x80
        out.append(byte)
        if value == 0:
            break
    return bytes(out)


def encode_sleb128(value: int) -> bytes:
    """Encode a signed integer in signed LEB128."""
    out = bytearray()
    more = True
    while more:
        byte = value & 0x7F
        value >>= 7
        if (value == 0 and (byte & 0x40) == 0) or (
            value == -1 and (byte & 0x40) != 0
        ):
            more = False
        else:
            byte |= 0x80
        out.append(byte)
    return bytes(out)


def _encode_name(name: str) -> bytes:
    raw = name.encode("utf-8")
    return encode_uleb128(len(raw)) + raw


def _encode_section(section_id: int, payload: bytes) -> bytes:
    return bytes([section_id]) + encode_uleb128(len(payload)) + payload


@dataclass(frozen=True)
class WasmArtifacts:
    """Generated WebAssembly Text and binary representations."""

    wat: str
    wasm: bytes


def _format_wat_bytes(payload: bytes) -> str:
    """Format arbitrary UTF-8 bytes into a valid WAT data-segment string literal."""
    parts: list[str] = []
    for byte in payload:
        if 0x20 <= byte <= 0x7E and byte not in {0x22, 0x5C}:
            parts.append(chr(byte))
        else:
            parts.append(f"\\{byte:02x}")
    return "".join(parts)


class WasmCodeGenerator(ASTVisitor):
    """Lowers a validated ConcreteSolve AST to .wat and MVP .wasm binary."""

    def __init__(self) -> None:
        self._locals: dict[str, int] = {}
        self._local_names: list[str] = []
        self._strings: dict[str, tuple[int, int]] = {}
        self._string_data = bytearray()
        self._wat_lines: list[str] = []
        self._wat_indent = 0
        self._code = bytearray()
        self._loop_counter = 0

    def _collect_strings(self, statements: tuple[Statement, ...]) -> None:
        for stmt in statements:
            if isinstance(stmt, ReportPrint) and isinstance(stmt.expression, StringLiteral):
                text = stmt.expression.value
                if text not in self._strings:
                    encoded = text.encode("utf-8")
                    offset = len(self._string_data)
                    self._strings[text] = (offset, len(encoded))
                    self._string_data.extend(encoded)
            elif isinstance(stmt, CheckIf):
                self._collect_strings(stmt.then_body)
                self._collect_strings(stmt.improvise_body)
            elif isinstance(stmt, MeetingLoop):
                self._collect_strings(stmt.body)

    def generate(self, program: ConstructionProgram) -> WasmArtifacts:
        """Validate AST and emit both commented WAT and executable WASM bytes."""
        declared_order = validate(program)
        self._local_names = declared_order
        self._locals = {name: idx for idx, name in enumerate(declared_order)}
        self._strings = {}
        self._string_data = bytearray()
        self._collect_strings(program.body)
        self._wat_lines = []
        self._wat_indent = 0
        self._code = bytearray()
        self._loop_counter = 0

        program.accept(self)

        wat_text = "\n".join(self._wat_lines) + "\n"
        wasm_bytes = self._assemble_module(bytes(self._code), len(self._local_names))
        return WasmArtifacts(wat=wat_text, wasm=wasm_bytes)

    def _emit_wat(self, line: str) -> None:
        self._wat_lines.append(f"{'  ' * self._wat_indent}{line}")

    def _assemble_module(self, body_code: bytes, local_count: int) -> bytes:
        has_strings = bool(self._strings)

        if has_strings:
            # Type 0: (param i32) -> (), Type 1: (param i32 i32) -> (), Type 2: () -> (i32)
            type_payload = (
                encode_uleb128(3)
                + bytes([0x60, 0x01, VALTYPE_I32, 0x00])
                + bytes([0x60, 0x02, VALTYPE_I32, VALTYPE_I32, 0x00])
                + bytes([0x60, 0x00, 0x01, VALTYPE_I32])
            )
            import_payload = (
                encode_uleb128(2)
                + _encode_name("env")
                + _encode_name("report")
                + bytes([0x00])
                + encode_uleb128(0)
                + _encode_name("env")
                + _encode_name("report_str")
                + bytes([0x00])
                + encode_uleb128(1)
            )
            run_type_idx = 2
            run_func_idx = 2
        else:
            type_payload = (
                encode_uleb128(2)
                + bytes([0x60, 0x01, VALTYPE_I32, 0x00])
                + bytes([0x60, 0x00, 0x01, VALTYPE_I32])
            )
            import_payload = (
                encode_uleb128(1)
                + _encode_name("env")
                + _encode_name("report")
                + bytes([0x00])
                + encode_uleb128(0)
            )
            run_type_idx = 1
            run_func_idx = 1

        func_payload = encode_uleb128(1) + encode_uleb128(run_type_idx)

        if has_strings:
            memory_payload = encode_uleb128(1) + bytes([0x00]) + encode_uleb128(1)
            export_payload = (
                encode_uleb128(2)
                + _encode_name("run")
                + bytes([0x00])
                + encode_uleb128(run_func_idx)
                + _encode_name("memory")
                + bytes([0x02])
                + encode_uleb128(0)
            )
        else:
            memory_payload = b""
            export_payload = (
                encode_uleb128(1)
                + _encode_name("run")
                + bytes([0x00])
                + encode_uleb128(run_func_idx)
            )

        if local_count > 0:
            locals_header = encode_uleb128(1) + encode_uleb128(local_count) + bytes([VALTYPE_I32])
        else:
            locals_header = encode_uleb128(0)

        func_body = locals_header + body_code + bytes([OP_END])
        code_payload = encode_uleb128(1) + encode_uleb128(len(func_body)) + func_body

        sections = [
            WASM_MAGIC_VERSION,
            _encode_section(1, type_payload),
            _encode_section(2, import_payload),
            _encode_section(3, func_payload),
        ]
        if has_strings:
            sections.append(_encode_section(5, memory_payload))
        sections.append(_encode_section(7, export_payload))
        sections.append(_encode_section(10, code_payload))
        if has_strings:
            data_bytes = bytes(self._string_data)
            data_payload = (
                encode_uleb128(1)
                + encode_uleb128(0)
                + bytes([OP_I32_CONST])
                + encode_sleb128(0)
                + bytes([OP_END])
                + encode_uleb128(len(data_bytes))
                + data_bytes
            )
            sections.append(_encode_section(11, data_payload))
        return b"".join(sections)

    def _emit_statements(self, statements: tuple[Statement, ...]) -> None:
        for stmt in statements:
            stmt.accept(self)

    def visit_construction_program(self, node: ConstructionProgram) -> None:
        self._emit_wat("(module")
        self._wat_indent += 1
        self._emit_wat('(import "env" "report" (func $report (param i32)))')
        if self._strings:
            self._emit_wat('(import "env" "report_str" (func $report_str (param i32 i32)))')
            self._emit_wat('(memory (export "memory") 1)')
            self._emit_wat(f'(data (i32.const 0) "{_format_wat_bytes(bytes(self._string_data))}")')
        self._emit_wat(f'(func ${node.name} (export "run") (result i32)')
        self._wat_indent += 1

        for name in self._local_names:
            self._emit_wat(f"(local ${name} i32)")

        self._emit_statements(node.body)

        if self._local_names:
            last_name = self._local_names[-1]
            last_idx = self._locals[last_name]
            self._emit_wat(f";; return final state of {last_name}")
            self._emit_wat(f"local.get ${last_name}")
            self._code.extend([OP_LOCAL_GET])
            self._code.extend(encode_uleb128(last_idx))
        else:
            self._emit_wat("i32.const 0")
            self._code.extend([OP_I32_CONST])
            self._code.extend(encode_sleb128(0))

        self._wat_indent -= 1
        self._emit_wat(")")
        self._wat_indent -= 1
        self._emit_wat(")")

    def visit_wall_declaration(self, node: WallDeclaration) -> None:
        self._emit_wat(f";; wall {node.name} = {format_expression(node.initializer)}")
        node.initializer.accept(self)
        idx = self._locals[node.name]
        self._emit_wat(f"local.set ${node.name}")
        self._code.append(OP_LOCAL_SET)
        self._code.extend(encode_uleb128(idx))

    def visit_rework_assignment(self, node: ReworkAssignment) -> None:
        self._emit_wat(f";; rework {node.name} = {format_expression(node.value)}")
        node.value.accept(self)
        idx = self._locals[node.name]
        self._emit_wat(f"local.set ${node.name}")
        self._code.append(OP_LOCAL_SET)
        self._code.extend(encode_uleb128(idx))

    def visit_report_print(self, node: ReportPrint) -> None:
        self._emit_wat(f";; report {format_expression(node.expression)}")
        if isinstance(node.expression, StringLiteral):
            node.expression.accept(self)
            self._emit_wat("call $report_str")
            self._code.append(OP_CALL)
            self._code.extend(encode_uleb128(1))
            return
        node.expression.accept(self)
        self._emit_wat("call $report")
        self._code.append(OP_CALL)
        self._code.extend(encode_uleb128(0))

    def visit_check_if(self, node: CheckIf) -> None:
        self._emit_wat(f";; check ({format_expression(node.condition)})")
        node.condition.accept(self)
        self._emit_wat("(if")
        self._wat_indent += 1
        self._code.extend([OP_IF, BLOCK_VOID])

        self._emit_wat("(then")
        self._wat_indent += 1
        self._emit_statements(node.then_body)
        self._wat_indent -= 1
        self._emit_wat(")")

        if node.improvise_body:
            self._emit_wat("(else")
            self._wat_indent += 1
            self._code.append(OP_ELSE)
            self._emit_statements(node.improvise_body)
            self._wat_indent -= 1
            self._emit_wat(")")

        self._code.append(OP_END)
        self._wat_indent -= 1
        self._emit_wat(")")

    def visit_meeting_loop(self, node: MeetingLoop) -> None:
        label_id = self._loop_counter
        self._loop_counter += 1
        break_label = f"$break_{label_id}"
        continue_label = f"$continue_{label_id}"

        self._emit_wat(f";; meeting ({format_expression(node.condition)})")
        self._emit_wat(f"(block {break_label}")
        self._wat_indent += 1
        self._code.extend([OP_BLOCK, BLOCK_VOID])

        self._emit_wat(f"(loop {continue_label}")
        self._wat_indent += 1
        self._code.extend([OP_LOOP, BLOCK_VOID])

        node.condition.accept(self)
        self._emit_wat("i32.eqz")
        self._emit_wat(f"br_if {break_label}")
        self._code.append(OP_I32_EQZ)
        self._code.append(OP_BR_IF)
        self._code.extend(encode_uleb128(1))

        self._emit_statements(node.body)

        self._emit_wat(f"br {continue_label}")
        self._code.append(OP_BR)
        self._code.extend(encode_uleb128(0))

        self._code.append(OP_END)  # end loop
        self._wat_indent -= 1
        self._emit_wat(")")

        self._code.append(OP_END)  # end block
        self._wat_indent -= 1
        self._emit_wat(")")

    def visit_binary_op(self, node: BinaryOp) -> None:
        node.left.accept(self)
        node.right.accept(self)
        mapping = {
            "+": ("i32.add", OP_I32_ADD),
            "-": ("i32.sub", OP_I32_SUB),
            "*": ("i32.mul", OP_I32_MUL),
        }
        entry = mapping.get(node.operator)
        if entry is None:
            raise CodeGenError(
                f"Unsupported WASM binary operator {node.operator!r}",
                node.line,
                node.column,
            )
        wat_op, bin_op = entry
        self._emit_wat(wat_op)
        self._code.append(bin_op)

    def visit_compare_op(self, node: CompareOp) -> None:
        node.left.accept(self)
        node.right.accept(self)
        mapping = {
            ">": ("i32.gt_s", OP_I32_GT_S),
            "<": ("i32.lt_s", OP_I32_LT_S),
            "==": ("i32.eq", OP_I32_EQ),
        }
        entry = mapping.get(node.operator)
        if entry is None:
            raise CodeGenError(
                f"Unsupported WASM comparison operator {node.operator!r}",
                node.line,
                node.column,
            )
        wat_op, bin_op = entry
        self._emit_wat(wat_op)
        self._code.append(bin_op)

    def visit_number_literal(self, node: NumberLiteral) -> None:
        self._emit_wat(f"i32.const {node.value}")
        self._code.append(OP_I32_CONST)
        self._code.extend(encode_sleb128(node.value))

    def visit_string_literal(self, node: StringLiteral) -> None:
        offset, byte_len = self._strings[node.value]
        self._emit_wat(f"i32.const {offset}")
        self._code.append(OP_I32_CONST)
        self._code.extend(encode_sleb128(offset))
        self._emit_wat(f"i32.const {byte_len}")
        self._code.append(OP_I32_CONST)
        self._code.extend(encode_sleb128(byte_len))

    def visit_wall_ref(self, node: WallRef) -> None:
        idx = self._locals.get(node.name)
        if idx is None:
            raise CodeGenError(
                f"Undeclared WASM local {node.name!r}",
                node.line,
                node.column,
            )
        self._emit_wat(f"local.get ${node.name}")
        self._code.append(OP_LOCAL_GET)
        self._code.extend(encode_uleb128(idx))


def generate_wasm(program: ConstructionProgram) -> WasmArtifacts:
    """Lower a ConcreteSolve AST to WebAssembly Text (.wat) and binary (.wasm)."""
    return WasmCodeGenerator().generate(program)

