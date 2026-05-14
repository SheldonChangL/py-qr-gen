#!/usr/bin/env python3
"""Pure standard-library QR code generator for text and Wi-Fi sharing."""

from __future__ import annotations

import argparse
import binascii
import enum
import os
import struct
import sys
import zlib
from dataclasses import dataclass
from typing import Iterable, Sequence

__title__ = "py-qr-gen"
__version__ = "0.1.0"
__author__ = "Sheldon Chang"
__license__ = "MIT"

__all__ = [
    "QrError",
    "QrCode",
    "ErrorCorrection",
    "make_wifi_payload",
    "encode_text",
    "encode_bytes",
    "render_png",
    "render_svg",
    "write_png",
    "write_svg",
    "build_parser",
    "main",
]


class QrError(ValueError):
    """Raised when input cannot fit into a QR code."""


class ErrorCorrection(enum.Enum):
    MEDIUM = 0

    @property
    def format_bits(self) -> int:
        return 0


@dataclass(frozen=True)
class QrCode:
    version: int
    size: int
    matrix: list[list[bool]]


ECC_CODEWORDS_PER_BLOCK_M = [
    -1,
    10,
    16,
    26,
    18,
    24,
    16,
    18,
    22,
    22,
    26,
    30,
    22,
    22,
    24,
    24,
    28,
    28,
    26,
    26,
    26,
    26,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
    28,
]

NUM_ERROR_CORRECTION_BLOCKS_M = [
    -1,
    1,
    1,
    1,
    2,
    2,
    4,
    4,
    4,
    5,
    5,
    5,
    8,
    9,
    9,
    10,
    10,
    11,
    13,
    14,
    16,
    17,
    17,
    18,
    20,
    21,
    23,
    25,
    26,
    28,
    29,
    31,
    33,
    35,
    37,
    38,
    40,
    43,
    45,
    47,
    49,
]


def make_wifi_payload(
    ssid: str,
    password: str,
    *,
    security: str = "WPA",
    hidden: bool = False,
) -> str:
    security = security.upper()
    if security in {"OPEN", "NONE", "NOPASS", ""}:
        security = "nopass"
        password = ""
    if not ssid:
        raise ValueError("Wi-Fi SSID cannot be empty")
    if security != "nopass" and not password:
        raise ValueError("Wi-Fi password cannot be empty unless security is nopass")
    return (
        f"WIFI:T:{security};"
        f"S:{_escape_wifi_value(ssid)};"
        f"P:{_escape_wifi_value(password)};"
        f"H:{str(hidden).lower()};;"
    )


def _escape_wifi_value(value: str) -> str:
    escaped = []
    for ch in value:
        if ch in {'\\', ';', ',', ':', '"'}:
            escaped.append("\\")
        escaped.append(ch)
    return "".join(escaped)


def encode_text(text: str) -> QrCode:
    return encode_bytes(text.encode("utf-8"))


def encode_bytes(data: bytes) -> QrCode:
    version = _choose_version(len(data))
    data_codewords = _make_data_codewords(data, version)
    all_codewords = _add_ecc_and_interleave(data_codewords, version)
    builder = _QrBuilder(version)
    builder.draw_codewords(all_codewords)
    return builder.finish()


def _choose_version(data_len: int) -> int:
    for version in range(1, 41):
        count_bits = 8 if version <= 9 else 16
        needed_bits = 4 + count_bits + data_len * 8
        if needed_bits <= _num_data_codewords(version) * 8:
            return version
    raise QrError("Input is too large for a version 40 QR code")


def _make_data_codewords(data: bytes, version: int) -> list[int]:
    bit_buffer: list[int] = []
    _append_bits(bit_buffer, 0b0100, 4)
    _append_bits(bit_buffer, len(data), 8 if version <= 9 else 16)
    for byte in data:
        _append_bits(bit_buffer, byte, 8)

    capacity = _num_data_codewords(version) * 8
    if len(bit_buffer) > capacity:
        raise QrError("Input exceeds selected QR version capacity")
    bit_buffer.extend([0] * min(4, capacity - len(bit_buffer)))
    while len(bit_buffer) % 8:
        bit_buffer.append(0)

    pad_bytes = [0xEC, 0x11]
    pad_index = 0
    while len(bit_buffer) < capacity:
        _append_bits(bit_buffer, pad_bytes[pad_index % 2], 8)
        pad_index += 1

    return [
        _bits_to_int(bit_buffer[index : index + 8])
        for index in range(0, len(bit_buffer), 8)
    ]


def _append_bits(buffer: list[int], value: int, width: int) -> None:
    if value >> width:
        raise ValueError(f"value {value} does not fit in {width} bits")
    for shift in range(width - 1, -1, -1):
        buffer.append((value >> shift) & 1)


def _bits_to_int(bits: Sequence[int]) -> int:
    value = 0
    for bit in bits:
        value = (value << 1) | bit
    return value


def _num_raw_data_modules(version: int) -> int:
    result = (16 * version + 128) * version + 64
    if version >= 2:
        num_align = version // 7 + 2
        result -= (25 * num_align - 10) * num_align - 55
        if version >= 7:
            result -= 36
    return result


def _num_raw_data_codewords(version: int) -> int:
    return _num_raw_data_modules(version) // 8


def _num_data_codewords(version: int) -> int:
    return (
        _num_raw_data_codewords(version)
        - ECC_CODEWORDS_PER_BLOCK_M[version] * NUM_ERROR_CORRECTION_BLOCKS_M[version]
    )


def gf_multiply(left: int, right: int) -> int:
    if not 0 <= left <= 0xFF or not 0 <= right <= 0xFF:
        raise ValueError("GF operands must be bytes")
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
        if left & 0x100:
            left ^= 0x11D
    return product & 0xFF


def rs_compute_divisor(degree: int) -> list[int]:
    if degree < 1:
        raise ValueError("degree must be positive")
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for index in range(degree):
            result[index] = gf_multiply(result[index], root)
            if index + 1 < degree:
                result[index] ^= result[index + 1]
        root = gf_multiply(root, 2)
    return result


def rs_compute_remainder(data: bytes | Sequence[int], divisor: Sequence[int]) -> list[int]:
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for index, coefficient in enumerate(divisor):
            result[index] ^= gf_multiply(coefficient, factor)
    return result


def _add_ecc_and_interleave(data: Sequence[int], version: int) -> list[int]:
    num_blocks = NUM_ERROR_CORRECTION_BLOCKS_M[version]
    ecc_len = ECC_CODEWORDS_PER_BLOCK_M[version]
    raw_codewords = _num_raw_data_codewords(version)
    num_short_blocks = num_blocks - raw_codewords % num_blocks
    short_block_len = raw_codewords // num_blocks
    data_short_len = short_block_len - ecc_len
    divisor = rs_compute_divisor(ecc_len)

    blocks: list[list[int]] = []
    offset = 0
    for block_index in range(num_blocks):
        block_data_len = data_short_len + (0 if block_index < num_short_blocks else 1)
        block_data = list(data[offset : offset + block_data_len])
        offset += block_data_len
        ecc = rs_compute_remainder(block_data, divisor)
        if block_index < num_short_blocks:
            block_data.append(0)
        blocks.append(block_data + ecc)
    if offset != len(data):
        raise AssertionError("Did not consume all data codewords")

    result: list[int] = []
    for index in range(len(blocks[0])):
        for block_index, block in enumerate(blocks):
            is_short_block_padding = (
                index == data_short_len and block_index < num_short_blocks
            )
            if not is_short_block_padding:
                result.append(block[index])
    if len(result) != raw_codewords:
        raise AssertionError("Interleaved QR codeword count mismatch")
    return result


class _QrBuilder:
    def __init__(self, version: int):
        self.version = version
        self.size = version * 4 + 17
        self.modules = [[False] * self.size for _ in range(self.size)]
        self.is_function = [[False] * self.size for _ in range(self.size)]
        self._draw_function_patterns()

    def _set_function_module(self, x: int, y: int, is_dark: bool) -> None:
        self.modules[y][x] = is_dark
        self.is_function[y][x] = True

    def _draw_function_patterns(self) -> None:
        for index in range(self.size):
            if not self.is_function[6][index]:
                self._set_function_module(index, 6, index % 2 == 0)
            if not self.is_function[index][6]:
                self._set_function_module(6, index, index % 2 == 0)

        self._draw_finder_pattern(3, 3)
        self._draw_finder_pattern(self.size - 4, 3)
        self._draw_finder_pattern(3, self.size - 4)

        positions = _alignment_pattern_positions(self.version)
        for cy in positions:
            for cx in positions:
                if self.is_function[cy][cx]:
                    continue
                self._draw_alignment_pattern(cx, cy)

        self._draw_format_bits(mask=0)
        if self.version >= 7:
            self._draw_version_bits()

    def _draw_finder_pattern(self, center_x: int, center_y: int) -> None:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x = center_x + dx
                y = center_y + dy
                if 0 <= x < self.size and 0 <= y < self.size:
                    distance = max(abs(dx), abs(dy))
                    is_dark = distance != 2 and distance != 4
                    self._set_function_module(x, y, is_dark)

    def _draw_alignment_pattern(self, center_x: int, center_y: int) -> None:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                distance = max(abs(dx), abs(dy))
                self._set_function_module(
                    center_x + dx,
                    center_y + dy,
                    distance != 1,
                )

    def _draw_format_bits(self, mask: int) -> None:
        data = (ErrorCorrection.MEDIUM.format_bits << 3) | mask
        remainder = data
        for _ in range(10):
            remainder = (remainder << 1) ^ ((remainder >> 9) * 0x537)
        bits = ((data << 10) | remainder) ^ 0x5412

        for index in range(6):
            self._set_function_module(8, index, _get_bit(bits, index))
        self._set_function_module(8, 7, _get_bit(bits, 6))
        self._set_function_module(8, 8, _get_bit(bits, 7))
        self._set_function_module(7, 8, _get_bit(bits, 8))
        for index in range(9, 15):
            self._set_function_module(14 - index, 8, _get_bit(bits, index))

        for index in range(8):
            self._set_function_module(self.size - 1 - index, 8, _get_bit(bits, index))
        for index in range(8, 15):
            self._set_function_module(8, self.size - 15 + index, _get_bit(bits, index))
        self._set_function_module(8, self.size - 8, True)

    def _draw_version_bits(self) -> None:
        remainder = self.version
        for _ in range(12):
            remainder = (remainder << 1) ^ ((remainder >> 11) * 0x1F25)
        bits = (self.version << 12) | remainder
        for index in range(18):
            bit = _get_bit(bits, index)
            x = self.size - 11 + index % 3
            y = index // 3
            self._set_function_module(x, y, bit)
            self._set_function_module(y, x, bit)

    def draw_codewords(self, data: Sequence[int]) -> None:
        bit_index = 0
        total_bits = len(data) * 8
        right = self.size - 1
        while right >= 1:
            if right == 6:
                right -= 1
            for vertical in range(self.size):
                upward = ((right + 1) & 2) == 0
                y = self.size - 1 - vertical if upward else vertical
                for column in range(2):
                    x = right - column
                    if not self.is_function[y][x] and bit_index < total_bits:
                        self.modules[y][x] = _get_bit(data[bit_index >> 3], 7 - (bit_index & 7))
                        bit_index += 1
            right -= 2

    def finish(self) -> QrCode:
        best_mask = 0
        best_penalty: int | None = None
        for mask in range(8):
            trial = [row[:] for row in self.modules]
            _apply_mask(trial, self.is_function, mask)
            saved_modules = self.modules
            self.modules = trial
            self._draw_format_bits(mask)
            penalty = _penalty_score(self.modules)
            self.modules = saved_modules
            if best_penalty is None or penalty < best_penalty:
                best_mask = mask
                best_penalty = penalty

        _apply_mask(self.modules, self.is_function, best_mask)
        self._draw_format_bits(best_mask)
        return QrCode(self.version, self.size, [row[:] for row in self.modules])


def _alignment_pattern_positions(version: int) -> list[int]:
    if version == 1:
        return []
    num_align = version // 7 + 2
    step = 26 if version == 32 else ((version * 4 + num_align * 2 + 1) // (2 * num_align - 2)) * 2
    positions = [0] * num_align
    positions[0] = 6
    pos = version * 4 + 10
    for index in range(num_align - 1, 0, -1):
        positions[index] = pos
        pos -= step
    return positions


def _get_bit(value: int, index: int) -> bool:
    return ((value >> index) & 1) != 0


def _apply_mask(
    modules: list[list[bool]],
    is_function: list[list[bool]],
    mask: int,
) -> None:
    for y, row in enumerate(modules):
        for x in range(len(row)):
            if is_function[y][x]:
                continue
            if _mask_bit(mask, x, y):
                row[x] = not row[x]


def _mask_bit(mask: int, x: int, y: int) -> bool:
    if mask == 0:
        return (x + y) % 2 == 0
    if mask == 1:
        return y % 2 == 0
    if mask == 2:
        return x % 3 == 0
    if mask == 3:
        return (x + y) % 3 == 0
    if mask == 4:
        return (x // 3 + y // 2) % 2 == 0
    if mask == 5:
        return (x * y) % 2 + (x * y) % 3 == 0
    if mask == 6:
        return ((x * y) % 2 + (x * y) % 3) % 2 == 0
    if mask == 7:
        return ((x + y) % 2 + (x * y) % 3) % 2 == 0
    raise ValueError("mask must be in range 0..7")


def _penalty_score(modules: Sequence[Sequence[bool]]) -> int:
    size = len(modules)
    penalty = 0

    for y in range(size):
        penalty += _run_penalty(modules[y])
    for x in range(size):
        penalty += _run_penalty([modules[y][x] for y in range(size)])

    for y in range(size - 1):
        for x in range(size - 1):
            color = modules[y][x]
            if (
                modules[y][x + 1] == color
                and modules[y + 1][x] == color
                and modules[y + 1][x + 1] == color
            ):
                penalty += 3

    for y in range(size):
        penalty += _finder_like_penalty(modules[y])
    for x in range(size):
        penalty += _finder_like_penalty([modules[y][x] for y in range(size)])

    dark = sum(1 for row in modules for cell in row if cell)
    total = size * size
    penalty += abs(dark * 20 - total * 10) // total * 10
    return penalty


def _run_penalty(line: Sequence[bool]) -> int:
    penalty = 0
    run_color = line[0]
    run_len = 1
    for color in line[1:]:
        if color == run_color:
            run_len += 1
        else:
            if run_len >= 5:
                penalty += run_len - 2
            run_color = color
            run_len = 1
    if run_len >= 5:
        penalty += run_len - 2
    return penalty


def _finder_like_penalty(line: Sequence[bool]) -> int:
    penalty = 0
    pattern = [True, False, True, True, True, False, True]
    for index in range(len(line) - 6):
        if list(line[index : index + 7]) != pattern:
            continue
        left_light = index >= 4 and not any(line[index - 4 : index])
        right_light = index + 11 <= len(line) and not any(line[index + 7 : index + 11])
        if left_light or right_light:
            penalty += 40
    return penalty


def render_png(
    matrix: Sequence[Sequence[bool]],
    *,
    scale: int = 10,
    border: int = 4,
) -> bytes:
    if scale < 1:
        raise ValueError("scale must be positive")
    if border < 0:
        raise ValueError("border cannot be negative")

    size = len(matrix)
    width = (size + border * 2) * scale
    rows = []
    for pixel_y in range(width):
        module_y = pixel_y // scale - border
        row = bytearray([0])
        for pixel_x in range(width):
            module_x = pixel_x // scale - border
            is_dark = (
                0 <= module_x < size
                and 0 <= module_y < size
                and matrix[module_y][module_x]
            )
            row.append(0 if is_dark else 255)
        rows.append(bytes(row))

    raw = b"".join(rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(raw, level=9))
        + _png_chunk(b"IEND", b"")
    )


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", binascii.crc32(kind + data) & 0xFFFFFFFF)
    )


def render_svg(
    matrix: Sequence[Sequence[bool]],
    *,
    scale: int = 10,
    border: int = 4,
) -> str:
    if scale < 1:
        raise ValueError("scale must be positive")
    if border < 0:
        raise ValueError("border cannot be negative")

    size = len(matrix)
    view_size = size + border * 2
    path_parts = []
    for y, row in enumerate(matrix):
        for x, is_dark in enumerate(row):
            if is_dark:
                path_parts.append(f"M{x + border},{y + border}h1v1h-1z")
    path = "".join(path_parts)
    pixel_size = view_size * scale
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{pixel_size}" height="{pixel_size}" '
        f'viewBox="0 0 {view_size} {view_size}" '
        f'shape-rendering="crispEdges">\n'
        f'<rect width="100%" height="100%" fill="#fff"/>\n'
        f'<path d="{path}" fill="#000"/>\n'
        f"</svg>\n"
    )


def write_png(path: str, matrix: Sequence[Sequence[bool]], *, scale: int, border: int) -> None:
    with open(path, "wb") as handle:
        handle.write(render_png(matrix, scale=scale, border=border))


def write_svg(path: str, matrix: Sequence[Sequence[bool]], *, scale: int, border: int) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(render_svg(matrix, scale=scale, border=border))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate QR codes without third-party Python packages."
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")

    text = subparsers.add_parser("text", help="generate a QR code from text")
    text.add_argument("value", help="text to encode")
    _add_output_args(text)

    wifi = subparsers.add_parser("wifi", help="generate a Wi-Fi sharing QR code")
    wifi.add_argument("--ssid", required=True, help="Wi-Fi SSID")
    wifi.add_argument("--password", default="", help="Wi-Fi password")
    wifi.add_argument(
        "--security",
        default="WPA",
        help="Wi-Fi security type, usually WPA or nopass",
    )
    wifi.add_argument("--hidden", action="store_true", help="mark the Wi-Fi network hidden")
    _add_output_args(wifi, default_png="wifi.png")

    return parser


def _add_output_args(
    parser: argparse.ArgumentParser,
    *,
    default_png: str = "qr.png",
) -> None:
    parser.add_argument("-o", "--output", default=default_png, help="PNG output path")
    parser.add_argument("--svg", help="optional SVG output path")
    parser.add_argument("--scale", type=int, default=10, help="pixels per QR module")
    parser.add_argument("--border", type=int, default=4, help="quiet-zone modules")


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return _interactive_main()

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2

    if args.command == "text":
        payload = args.value
    elif args.command == "wifi":
        payload = make_wifi_payload(
            args.ssid,
            args.password,
            security=args.security,
            hidden=args.hidden,
        )
    else:
        parser.error(f"Unknown command: {args.command}")

    code = encode_text(payload)
    _write_requested_outputs(code, args.output, args.svg, scale=args.scale, border=args.border)
    return 0


def _interactive_main() -> int:
    print("Pure Python QR Generator")
    print("1) Text QR")
    print("2) Wi-Fi QR")
    choice = input("Choose 1 or 2: ").strip()
    if choice == "1":
        payload = input("Text: ")
        default_output = "qr.png"
    elif choice == "2":
        ssid = input("Wi-Fi SSID: ")
        password = input("Wi-Fi password (blank for open network): ")
        security = input("Security [WPA/nopass, default WPA]: ").strip() or "WPA"
        hidden = input("Hidden network? [y/N]: ").strip().lower() in {"y", "yes"}
        payload = make_wifi_payload(ssid, password, security=security, hidden=hidden)
        default_output = "wifi.png"
    else:
        print("Invalid choice", file=sys.stderr)
        return 2

    output = input(f"PNG output [{default_output}]: ").strip() or default_output
    svg = input("SVG output (optional, blank to skip): ").strip() or None
    scale = _input_int("Scale", default=10)
    border = _input_int("Border", default=4)

    code = encode_text(payload)
    _write_requested_outputs(code, output, svg, scale=scale, border=border)
    print(f"Wrote {output}")
    if svg:
        print(f"Wrote {svg}")
    return 0


def _input_int(label: str, *, default: int) -> int:
    value = input(f"{label} [{default}]: ").strip()
    return default if value == "" else int(value)


def _write_requested_outputs(
    code: QrCode,
    output: str | None,
    svg: str | None,
    *,
    scale: int,
    border: int,
) -> None:
    if not output and not svg:
        raise ValueError("At least one output path is required")
    if output:
        _ensure_parent_dir(output)
        write_png(output, code.matrix, scale=scale, border=border)
    if svg:
        _ensure_parent_dir(svg)
        write_svg(svg, code.matrix, scale=scale, border=border)


def _ensure_parent_dir(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
