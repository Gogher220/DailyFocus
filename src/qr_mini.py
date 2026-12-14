"""Zero-dependency ISO/IEC 18004 QR Code (Version 1..4, Level L, Byte Mode) renderer for PySide6."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

# Version -> (size, total_data_codewords, ec_codewords, alignment_centers)
_VERSIONS: dict[int, tuple[int, int, int, list[int]]] = {
    1: (21, 19, 7, []),
    2: (25, 34, 10, [6, 18]),
    3: (29, 55, 15, [6, 22]),
    4: (33, 80, 20, [6, 26]),
}

_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = [1]
    for i in range(ec_len):
        nxt = [0] * (len(gen) + 1)
        factor = _EXP[i]
        for j, g in enumerate(gen):
            nxt[j] ^= g
            nxt[j + 1] ^= _gf_mul(g, factor)
        gen = nxt

    rem = [0] * ec_len
    for byte in data:
        lead = byte ^ rem[0]
        rem = rem[1:] + [0]
        for j in range(ec_len):
            rem[j] ^= _gf_mul(gen[j + 1], lead)
    return rem


def _format_bits_level_l(mask: int) -> int:
    # Level L = 0b01
    data = (0b01 << 3) | (mask & 0b111)
    rem = data << 10
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= 0x537 << (i - 10)
    return ((data << 10) | rem) ^ 0x5412


def encode_qr_matrix(text: str) -> list[list[bool]]:
    payload = text.encode("utf-8")
    ver = 4
    for v, (_, cap, _, _) in _VERSIONS.items():
        if len(payload) + 2 <= cap:
            ver = v
            break
    size, data_cw, ec_cw, aligns = _VERSIONS[ver]
    if len(payload) + 2 > data_cw:
        payload = payload[: data_cw - 2]

    bits: list[int] = []

    def _push(val: int, count: int) -> None:
        for shift in range(count - 1, -1, -1):
            bits.append((val >> shift) & 1)

    _push(0b0100, 4)  # Byte mode
    _push(len(payload), 8)
    for b in payload:
        _push(b, 8)
    max_bits = data_cw * 8
    _push(0, min(4, max_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords: list[int] = []
    for i in range(0, len(bits), 8):
        val = 0
        for bit in bits[i : i + 8]:
            val = (val << 1) | bit
        codewords.append(val)

    pads = [0xEC, 0x11]
    p_idx = 0
    while len(codewords) < data_cw:
        codewords.append(pads[p_idx % 2])
        p_idx += 1

    full_cw = codewords + _rs_encode(codewords, ec_cw)
    stream: list[int] = []
    for cw in full_cw:
        for shift in range(7, -1, -1):
            stream.append((cw >> shift) & 1)

    grid: list[list[int]] = [[0] * size for _ in range(size)]
    reserved: list[list[bool]] = [[False] * size for _ in range(size)]

    def _set_fn(r: int, c: int, dark: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = 1 if dark else 0
            reserved[r][c] = True

    def _finder(tr: int, tc: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = tr + dr, tc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_ring = dr in (0, 6) or dc in (0, 6)
                    in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                    _set_fn(r, c, in_outer and (on_ring or in_core))

    _finder(0, 0)
    _finder(0, size - 7)
    _finder(size - 7, 0)

    for i in range(8, size - 8):
        _set_fn(6, i, i % 2 == 0)
        _set_fn(i, 6, i % 2 == 0)

    if aligns:
        for ar in aligns:
            for ac in aligns:
                if (ar == 6 and ac == 6) or (ar == 6 and ac == aligns[-1]) or (ar == aligns[-1] and ac == 6):
                    continue
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        dark = max(abs(dr), abs(dc)) in (0, 2)
                        _set_fn(ar + dr, ac + dc, dark)

    # Reserve format info modules & dark module
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True
    _set_fn(size - 8, 8, True)

    # Zig-zag data placement
    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    bit = stream[bit_idx] if bit_idx < len(stream) else 0
                    bit_idx += 1
                    # Mask 0: (r + c) % 2 == 0
                    if (r + c) % 2 == 0:
                        bit ^= 1
                    grid[r][c] = bit
        upward = not upward
        col -= 2

    # Write format bits for Level L, Mask 0
    fmt = _format_bits_level_l(0)
    for i in range(15):
        bit = ((fmt >> i) & 1) == 1
        # Top-left
        if i < 6:
            _set_fn(i, 8, bit)
        elif i < 8:
            _set_fn(i + 1, 8, bit)
        elif i == 8:
            _set_fn(8, 7, bit)
        else:
            _set_fn(8, 14 - i, bit)
        # Other two corners
        if i < 8:
            _set_fn(8, size - 1 - i, bit)
        else:
            _set_fn(size - 15 + i, 8, bit)

    return [[cell == 1 for cell in row] for row in grid]


def render_qr_pixmap(text: str, pixel_size: int = 168) -> QPixmap:
    matrix = encode_qr_matrix(text)
    quiet = 3
    total = len(matrix) + quiet * 2
    scale = max(3, pixel_size // total)
    canvas = total * scale

    img = QImage(canvas, canvas, QImage.Format.Format_ARGB32)
    img.fill(QColor("#FFFFFF"))
    painter = QPainter(img)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#14171F"))

    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                painter.drawRect((c + quiet) * scale, (r + quiet) * scale, scale, scale)
    painter.end()
    return QPixmap.fromImage(img)
