"""QR codes as SVG, for the pairing link in Settings → Phone access. Byte mode, error correction M."""

# Per version from 1: error correction codewords in each block, and the number of blocks.
_ECC = (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26)
_BLOCKS = (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16)

_EXP, _LOG = [1] * 512, [0] * 256
for _i in range(1, 512):
    _EXP[_i] = _EXP[_i - 1] << 1 ^ (0x11d if _EXP[_i - 1] & 0x80 else 0)
for _i in range(255):
    _LOG[_EXP[_i]] = _i


def _mul(a, b):
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


def _ecc(data, count):
    """Reed-Solomon remainder of one block."""
    divisor, root = [0] * (count - 1) + [1], 1
    for _ in range(count):
        divisor = [_mul(a, root) ^ b for a, b in zip(divisor, divisor[1:] + [0])]
        root = _mul(root, 2)
    rest = [0] * count
    for byte in data:
        lead = byte ^ rest[0]
        rest = [r ^ _mul(d, lead) for r, d in zip(rest[1:] + [0], divisor)]
    return rest


def _alignment(version):
    if version == 1:
        return []
    count, last = version // 7 + 2, version * 4 + 10
    step = (version * 4 + count * 2 + 1) // (count * 2 - 2) * 2
    return [6] + [last - i * step for i in range(count - 1)][::-1]


def _raw_codewords(version):
    bits = (16 * version + 128) * version + 64
    if version >= 2:
        n = version // 7 + 2
        bits -= (25 * n - 10) * n - 55
        if version >= 7:
            bits -= 36
    return bits // 8


def _codewords(data, version):
    ecc, blocks, raw = _ECC[version - 1], _BLOCKS[version - 1], _raw_codewords(version)
    capacity = raw - ecc * blocks
    size = 8 if version < 10 else 16
    bits = "0100" + format(len(data), f"0{size}b") + "".join(format(b, "08b") for b in data)
    if len(bits) > capacity * 8:
        return None
    bits += "0" * min(4, capacity * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(capacity - len(words))]
    short, longer = capacity // blocks, capacity % blocks
    parts, at = [], 0
    for i in range(blocks):
        length = short + (i >= blocks - longer)
        parts.append(words[at:at + length])
        at += length
    checks = [_ecc(part, ecc) for part in parts]
    out = [part[i] for i in range(short + 1) for part in parts if i < len(part)]
    return out + [check[i] for i in range(ecc) for check in checks]


_MASKS = (
    lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3,
    lambda x, y: (x // 3 + y // 2) % 2, lambda x, y: x * y % 2 + x * y % 3,
    lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def _penalty(grid):
    size, score = len(grid), 0
    for lines in (grid, list(zip(*grid))):
        for line in lines:
            text = "".join("1" if cell else "0" for cell in line)
            run = 1
            for a, b in zip(text, text[1:] + "x"):
                if a == b:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run = 1
            for pattern in ("10111010000", "00001011101"):
                score += 40 * sum(text.startswith(pattern, i) for i in range(size - 10))
    for y in range(size - 1):
        for x in range(size - 1):
            score += 3 * (grid[y][x] == grid[y][x + 1] == grid[y + 1][x] == grid[y + 1][x + 1])
    dark = sum(map(sum, grid)) * 100 / size ** 2
    return score + int(abs(dark - 50) // 5) * 10


def matrix(text):
    """Rows of True for each dark square."""
    data = text.encode("utf-8")
    version, words = next(((v, w) for v in range(1, 21) if (w := _codewords(data, v))), (0, None))
    if not words:
        raise ValueError("Too much text for a QR code.")
    size = version * 4 + 17
    grid = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        grid[y][x], fixed[y][x] = bool(dark), True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for y in range(max(0, cy - 4), min(size, cy + 5)):
            for x in range(max(0, cx - 4), min(size, cx + 5)):
                put(x, y, max(abs(x - cx), abs(y - cy)) not in (2, 4))
    spots = _alignment(version)
    for cy in spots:
        for cx in spots:
            if (cx, cy) not in ((6, 6), (6, size - 7), (size - 7, 6)):
                for y in range(-2, 3):
                    for x in range(-2, 3):
                        put(cx + x, cy + y, max(abs(x), abs(y)) != 1)
    if version >= 7:
        rest = version
        for _ in range(12):
            rest = rest << 1 ^ (rest >> 11) * 0x1f25
        for i in range(18):
            dark = (version << 12 | rest) >> i & 1
            put(size - 11 + i % 3, i // 3, dark)
            put(i // 3, size - 11 + i % 3, dark)

    def form(mask):  # level M is 00, so the data is the mask alone
        rest = mask
        for _ in range(10):
            rest = rest << 1 ^ (rest >> 9) * 0x537
        bits = (mask << 10 | rest) ^ 0x5412
        bit = [bits >> i & 1 for i in range(15)]
        for i in range(6):
            put(8, i, bit[i])
        put(8, 7, bit[6]), put(8, 8, bit[7]), put(7, 8, bit[8])
        for i in range(9, 15):
            put(14 - i, 8, bit[i])
        for i in range(8):
            put(size - 1 - i, 8, bit[i])
        for i in range(8, 15):
            put(8, size - 15 + i, bit[i])
        put(8, size - 8, True)

    form(0)
    stream = [word >> i & 1 for word in words for i in range(7, -1, -1)]
    at, up = 0, True
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for step in range(size):
            y = size - 1 - step if up else step
            for x in (right, right - 1):
                if not fixed[y][x]:
                    grid[y][x] = bool(at < len(stream) and stream[at])
                    at += 1
        up = not up
        right -= 2
    plain, best = grid, None
    for mask, rule in enumerate(_MASKS):
        grid = [[cell != (not fixed[y][x] and rule(x, y) == 0) for x, cell in enumerate(row)]
                for y, row in enumerate(plain)]
        form(mask)
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = score, grid
    return best[1]


def svg(text):
    """Dark squares on white with the quiet margin scanners need, whatever the app's theme."""
    rows = matrix(text)
    size = len(rows) + 8
    path = "".join(f"M{x + 4} {y + 4}h1v1h-1z" for y, row in enumerate(rows) for x, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
            f'<path fill="#fff" d="M0 0h{size}v{size}H0z"/><path d="{path}"/></svg>')
