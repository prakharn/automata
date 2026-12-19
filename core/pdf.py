"""Markdown to PDF with the standard library alone, in Automata's own look.

Clanker's pdf tool and "Export chat → PDF" both use this. It lays out headings, paragraphs,
lists, quotes, code blocks, tables, rules and page breaks on A4, with page numbers and
clickable links, on the app's bone paper and grid. The app's own fonts are embedded
(Cormorant for titles, Space Grotesk for text, IBM Plex Mono for code and labels), cut down
to the glyphs each file uses. They cover Western European text: other characters are
simplified where possible ("ł" becomes "l") and otherwise shown as "?"; render() reports how many.
The fonts in core/fonts are TrueType copies of the woff2 files in static/.
"""
from __future__ import annotations

import datetime as dt
import re
import struct
import unicodedata
import zlib
from pathlib import Path

PAGE_W, PAGE_H = 595.28, 841.89  # A4 in points
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 64, 66, 78
WIDTH = PAGE_W - 2 * MARGIN_X
BODY, LEADING = 10, 1.56
GRID = 24  # the background grid, as the app's 32px squares


def _hex(code: str) -> tuple[float, float, float]:
    return tuple(int(code[i:i + 2], 16) / 255 for i in (1, 3, 5))


class Palette:
    """Page colours from the light theme (static/theme.js): warm ink and the rust second accent, on the
    app's bone paper and grid, or on plain white paper for printing."""
    def __init__(self, paper: tuple[float, float, float], grid: bool):
        self.PAPER, self.INK, self.ACCENT, self.grid = paper, _hex("#302f2a"), _hex("#844634"), grid

        def mix(t):  # ink over paper at strength t, as the app's color-mix(in srgb, var(--ink) t, var(--paper))
            return tuple(p + (i - p) * t for p, i in zip(paper, self.INK))
        self.MUTED, self.HAIR, self.RULE, self.LIFT = mix(.71), mix(.24), mix(.12), mix(.065)
        self.SURFACE, self.LINES, self.QUOTE_INK = mix(.03), mix(.045), mix(.84)


PALETTES = {"bone": Palette(_hex("#e4e1d5"), True), "white": Palette((1.0, 1.0, 1.0), False)}

# Style → (face, size factor, slant, synthetic bold). Space Grotesk has no italic: it is slanted, as browsers do.
STYLES = {"R": ("sans", 1, 0, False), "B": ("sansb", 1, 0, False), "I": ("sans", 1, .19, False),
          "BI": ("sansb", 1, .19, False), "M": ("mono", 1, 0, False), "MB": ("mono", 1, 0, True),
          "C": ("mono", .88, 0, False), "CB": ("mono", .88, 0, True), "S": ("serif", 1, 0, False)}
FACES = {"sans": ("space-grotesk-400.ttf", "SpaceGrotesk-Regular", 32),
         "sansb": ("space-grotesk-600.ttf", "SpaceGrotesk-SemiBold", 32),
         "mono": ("ibm-plex-mono-400.ttf", "IBMPlexMono-Regular", 33),
         "serif": ("cormorant-500.ttf", "CormorantGaramond-Medium", 34)}  # file, PostScript name, PDF flags
FONT_DIR = Path(__file__).with_name("fonts")

_SIMPLER = {"−": "-", "‐": "-", "‑": "-", "‒": "-", "―": "—", "→": "->", "←": "<-", "↔": "<->", "⇒": "=>",
            "≤": "<=", "≥": ">=", "≠": "!=", "≈": "~", "∞": "inf", "✓": "v", "✔": "v", "✗": "x", "✘": "x",
            "★": "*", "☆": "*", "▪": "•", "◦": "•", "●": "•", "○": "o", "■": "•", "□": "[ ]", "☐": "[ ]",
            "☑": "[x]", "☒": "[x]", "√": "sqrt", "π": "pi", "∑": "sum", "Δ": "Delta", "μ": "µ", "′": "'",
            "″": '"', "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "ı": "i", "Ħ": "H", "ħ": "h", "‰": "%o",
            "ƒ": "f", "†": "+", "‡": "++", " ": " ", " ": " ", " ": " ", " ": " ",
            "​": "", "﻿": "", "\t": "    "}
_GREEK = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma "
          "tau upsilon phi chi psi omega").split()
_SIMPLER.update({chr(0x3B1 + i): name for i, name in enumerate(_GREEK[:17])})
_SIMPLER.update({chr(0x3C3 + i): name for i, name in enumerate(_GREEK[17:])})
_SIMPLER.update({chr(0x391 + i): name.title() for i, name in enumerate(_GREEK[:17])})
_SIMPLER.update({chr(0x3A3 + i): name.title() for i, name in enumerate(_GREEK[17:])})
_SIMPLER.update({"ς": "sigma", "ϕ": "phi", "ϵ": "epsilon", "ϑ": "theta", "μ": "µ", "π": "pi", "Δ": "Delta",
                 "∑": "sum"})
_SCRIPT = re.compile(r"[⁰¹²³⁴-⁹⁺⁻⁼⁽⁾ⁱⁿ]+|[₀-₉₊₋₌₍₎ₐₑₒₓₙ]+")


# ------------------------------------------------------------------ fonts
class _Face:
    """A TrueType font: its metrics, character map and glyphs, and subsets of it."""
    def __init__(self, key: str):
        file, self.name, self.flags = FACES[key]
        self.raw = (FONT_DIR / file).read_bytes()
        self.tables = {}
        for i in range(struct.unpack_from(">H", self.raw, 4)[0]):
            tag, _, offset, length = struct.unpack_from(">4sIII", self.raw, 12 + 16 * i)
            self.tables[tag.decode("latin-1")] = (offset, length)
        head, hhea, os2 = self.table("head"), self.table("hhea"), self.table("OS/2")
        self.upm = struct.unpack_from(">H", head, 18)[0]
        self.bbox = struct.unpack_from(">4h", head, 36)
        self.long_loca = struct.unpack_from(">h", head, 50)[0] == 1
        self.ascent, self.descent = struct.unpack_from(">hh", hhea, 4)
        version = struct.unpack_from(">H", os2, 0)[0]
        self.cap = struct.unpack_from(">h", os2, 88)[0] if version >= 2 else self.ascent * .7
        self.count = struct.unpack_from(">H", self.table("maxp"), 4)[0]
        metrics, hmtx = struct.unpack_from(">H", hhea, 34)[0], self.table("hmtx")
        advances = [struct.unpack_from(">H", hmtx, 4 * i)[0] for i in range(metrics)]
        self.advance = [a * 1000 / self.upm for a in advances + advances[-1:] * (self.count - metrics)]
        self.cmap = self._cmap()

    def table(self, tag: str) -> bytes:
        offset, length = self.tables[tag]
        return self.raw[offset:offset + length]

    def _cmap(self) -> dict[int, int]:
        data, best = self.table("cmap"), None
        for i in range(struct.unpack_from(">H", data, 2)[0]):
            platform, encoding, offset = struct.unpack_from(">HHI", data, 4 + 8 * i)
            fmt = struct.unpack_from(">H", data, offset)[0]
            if fmt == 12 and platform in (0, 3):
                best = (12, offset)
            elif fmt == 4 and (platform, encoding) in ((3, 1), (0, 3)) and not best:
                best = (4, offset)
        out = {}
        if best and best[0] == 12:
            for g in range(struct.unpack_from(">I", data, best[1] + 12)[0]):
                start, end, glyph = struct.unpack_from(">III", data, best[1] + 16 + 12 * g)
                out.update((c, glyph + c - start) for c in range(start, end + 1))
        elif best:
            at = best[1]
            segs = struct.unpack_from(">H", data, at + 6)[0] // 2
            ends = struct.unpack_from(f">{segs}H", data, at + 14)
            starts = struct.unpack_from(f">{segs}H", data, at + 16 + 2 * segs)
            deltas = struct.unpack_from(f">{segs}h", data, at + 16 + 4 * segs)
            ranges_at = at + 16 + 6 * segs
            ranges = struct.unpack_from(f">{segs}H", data, ranges_at)
            for s, (start, end, delta, rng) in enumerate(zip(starts, ends, deltas, ranges)):
                for c in range(start, min(end, 0xFFFE) + 1):
                    if rng:
                        glyph = struct.unpack_from(">H", data, ranges_at + 2 * s + rng + 2 * (c - start))[0]
                        glyph = (glyph + delta) & 0xFFFF if glyph else 0
                    else:
                        glyph = (c + delta) & 0xFFFF
                    if glyph:
                        out[c] = glyph
        return out

    def has(self, ch: str) -> bool:
        return ord(ch) in self.cmap

    def width(self, text: str) -> float:
        """Advance of text in thousandths of the font size."""
        return sum(self.advance[self.cmap.get(ord(c), 0)] for c in text)

    def _glyphs(self) -> list[bytes]:
        loca, glyf, n = self.table("loca"), self.table("glyf"), self.count + 1
        offsets = struct.unpack_from(f">{n}I", loca) if self.long_loca else \
            [o * 2 for o in struct.unpack_from(f">{n}H", loca)]
        return [glyf[offsets[i]:offsets[i + 1]] for i in range(self.count)]

    def subset(self, used: set[int]) -> bytes:
        """The font with every glyph it doesn't need emptied, so glyph ids stay as they are."""
        glyphs, keep, todo = self._glyphs(), set(), [0, *used]
        while todo:  # a composite glyph needs its parts
            g = todo.pop()
            if g in keep or g >= self.count:
                continue
            keep.add(g)
            data = glyphs[g]
            if len(data) >= 10 and struct.unpack_from(">h", data)[0] < 0:
                at = 10
                while True:
                    flags, part = struct.unpack_from(">HH", data, at)
                    todo.append(part)
                    at += 4 + (4 if flags & 1 else 2) + (8 if flags & 0x80 else 4 if flags & 0x40 else 2 if flags & 8 else 0)
                    if not flags & 0x20:
                        break
        glyf, offsets = bytearray(), [0]
        for g, data in enumerate(glyphs):
            if g in keep:
                glyf += data + b"\0" * (-len(data) % 4)
            offsets.append(len(glyf))
        head = bytearray(self.table("head"))
        struct.pack_into(">I", head, 8, 0)
        struct.pack_into(">h", head, 50, 1)  # long offsets in loca
        tables = {"head": bytes(head), "glyf": bytes(glyf), "loca": struct.pack(f">{len(offsets)}I", *offsets)}
        for tag in ("cmap", "hhea", "hmtx", "maxp", "OS/2", "post", "name", "cvt ", "fpgm", "prep"):
            if tag in self.tables:
                tables[tag] = self.table(tag)
        tags = sorted(tables)
        shift = max(k for k in range(16) if 2 ** k <= len(tags))
        out = bytearray(struct.pack(">IHHHH", 0x10000, len(tags), 16 << shift, shift, 16 * len(tags) - (16 << shift)))
        body, offset = bytearray(), 12 + 16 * len(tags)
        for tag in tags:
            data = tables[tag]
            padded = data + b"\0" * (-len(data) % 4)
            out += struct.pack(">4sIII", tag.encode("latin-1"), _checksum(padded), offset + len(body), len(data))
            body += padded
        return bytes(out + body)


def _checksum(data: bytes) -> int:
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


_LOADED: dict[str, _Face] = {}


def face(key: str) -> _Face:
    if key not in _LOADED:
        _LOADED[key] = _Face(key)
    return _LOADED[key]


class _Text:
    """Text a style's font can show, counting what had to be replaced."""
    def __init__(self):
        self.lost = 0

    def __call__(self, s: str, font: str = "R") -> str:
        f, out = face(STYLES[font][0]), []

        def script(m):  # superscripts and subscripts the font lacks are written x^16, x_2
            run = m.group()
            if all(f.has(c) for c in run):
                return run
            return ("^" if run[0] in "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ" else "_") + unicodedata.normalize("NFKC", run)
        for ch in _SCRIPT.sub(script, s):
            if not f.has(ch):
                ch = _SIMPLER.get(ch, ch)
                if not all(f.has(c) for c in ch):
                    plain = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
                    if plain and all(f.has(c) for c in plain):
                        ch = plain
                    else:
                        ch = "?"
                        self.lost += 1
            out.append(ch)
        return "".join(out)


def width(text: str, font: str, size: float, track: float = 0) -> float:
    """Width in points of text (already cleaned for font), with track points after each character."""
    name, scale = STYLES[font][:2]
    return face(name).width(text) * size * scale / 1000 + track * len(text)


# ------------------------------------------------------------------ inline Markdown
_INLINE = re.compile(
    r"(?P<code>`+)(?P<code_text>.+?)(?P=code)"
    r"|\*\*(?P<b1>.+?)\*\*|__(?P<b2>.+?)__"
    r"|(?<![\w*])\*(?!\s)(?P<i1>.+?)(?<![\s*])\*(?!\*)|(?<![\w_])_(?!\s)(?P<i2>.+?)(?<!\s)_(?!\w)"
    r"|~~(?P<strike>.+?)~~"
    r"|!\[(?P<alt>[^\]]*)\]\([^)]*\)"
    r"|\[(?P<label>[^\]]+)\]\((?P<url>[^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|<(?P<auto>https?://[^>\s]+)>"
    r"|\\(?P<escaped>[\\`*_{}\[\]()#+\-.!|>~])")


def inline(text: str, font: str = "R", link: str | None = None) -> list[tuple[str, str, str | None]]:
    """Runs of (text, font, link) from one paragraph of inline Markdown."""
    runs, at = [], 0
    fixed = font in ("S", "M")  # titles and labels keep their one face
    bold, italic = font in ("B", "BI"), font in ("I", "BI")
    for m in _INLINE.finditer(text):
        if m.start() > at:
            runs.append((text[at:m.start()], font, link))
        at = m.end()
        if m.group("code") is not None:
            code = m.group("code_text").strip() or m.group("code_text")
            runs.append((code, font if fixed else "CB" if bold else "C", link))
        elif m.group("b1") is not None or m.group("b2") is not None:
            runs += inline(m.group("b1") or m.group("b2"), font if fixed else "BI" if italic else "B", link)
        elif m.group("i1") is not None or m.group("i2") is not None:
            runs += inline(m.group("i1") or m.group("i2"), font if fixed else "BI" if bold else "I", link)
        elif m.group("strike") is not None:
            runs += inline(m.group("strike"), font, link)
        elif m.group("alt") is not None:
            runs.append((f"[image: {m.group('alt')}]" if m.group("alt") else "[image]", font if fixed else "I", link))
        elif m.group("label") is not None:
            url = m.group("url")
            runs += inline(m.group("label"), font, url if re.match(r"(?i)https?://|mailto:", url) else link)
        elif m.group("auto") is not None:
            runs.append((m.group("auto"), font, m.group("auto")))
        else:
            runs.append((m.group("escaped"), font, link))
    if at < len(text):
        runs.append((text[at:], font, link))
    return [r for r in runs if r[0]]


# ------------------------------------------------------------------ blocks
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+#.-]*)")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
_BREAK = re.compile(r"^\s*(\\newpage|\\pagebreak|<!--\s*page\s*break\s*-->|---\s*page\s*break\s*---)\s*$", re.I)
_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,3}[.)])\s+(\[[ xX]\]\s+)?(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def blocks(markdown: str) -> list[tuple]:
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out, para, i = [], [], 0

    def flush():
        if para:
            out.append(("p", " ".join(s.strip() for s in para)))
            para.clear()
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            flush()
            i += 1
            continue
        if fence := _FENCE.match(line):
            flush()
            mark, body = fence.group(1), []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(mark):
                body.append(lines[i])
                i += 1
            out.append(("code", body, fence.group(2)))
            i += 1
            continue
        if _BREAK.match(line):
            flush()
            out.append(("break",))
        elif heading := _HEADING.match(line):
            flush()
            out.append(("h", len(heading.group(1)), heading.group(2)))
        elif _RULE.match(line):
            flush()
            out.append(("hr",))
        elif "|" in line and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [_cells(line)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            out.append(("table", rows))
            continue
        elif line.lstrip().startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(("quote", blocks("\n".join(quote))))
            continue
        elif _ITEM.match(line):
            flush()
            items = []
            while i < len(lines):
                m = _ITEM.match(lines[i])
                if m:
                    level = min(len(m.group(1).expandtabs(4)) // 2, 3)
                    marker = m.group(2)
                    if m.group(3):
                        marker = "[x]" if "x" in m.group(3).lower() else "[ ]"
                    items.append([level, marker, m.group(4)])
                elif lines[i].strip() and lines[i].startswith((" ", "\t")) and items:
                    items[-1][2] += " " + lines[i].strip()  # a wrapped item continues
                else:
                    break
                i += 1
            out.append(("list", items))
            continue
        else:
            para.append(line)
        i += 1
    flush()
    return out


# ------------------------------------------------------------------ layout
# Headings: (style, size, space above, below, uppercase). Documents set them in Cormorant like the
# app's titles; chat messages in semibold Grotesk like the chat view.
DOC_HEADINGS = {1: ("S", 25, 16, 9, False), 2: ("S", 19, 15, 6, False), 3: ("B", 12, 11, 5, False),
                4: ("M", 7.6, 10, 5, True)}
CHAT_HEADINGS = {1: ("B", 14, 12, 5, False), 2: ("B", 12.4, 11, 5, False), 3: ("B", 11, 9, 4, False),
                 4: ("M", 7.6, 9, 4, True)}


class _Layout:
    def __init__(self, title: str, clean: _Text, chat: bool = False, paper: str = "bone"):
        self.title, self.clean, self.k = title, clean, PALETTES[paper]
        self.headings = CHAT_HEADINGS if chat else DOC_HEADINGS
        self.pages: list[list[str]] = []
        self.links: list[list[tuple]] = []
        self.used: dict[str, dict[int, str]] = {}  # face → glyph id → the character it shows
        self.y = 0.0
        self.new_page()

    def new_page(self):
        self.pages.append([])
        self.links.append([])
        self.y = PAGE_H - MARGIN_TOP
        if not self.k.grid:  # white paper: nothing to draw
            return
        self.rect(0, 0, PAGE_W, PAGE_H, self.k.PAPER)
        grid = [f"{x:.2f} 0 m {x:.2f} {PAGE_H:.2f} l" for x in _steps(PAGE_W)]
        grid += [f"0 {y:.2f} m {PAGE_W:.2f} {y:.2f} l" for y in _steps(PAGE_H)]
        self.colour(self.k.LINES, stroke=True)
        self.ops.append("0.4 w " + " ".join(grid) + " S")

    @property
    def ops(self):
        return self.pages[-1]

    @property
    def fresh(self) -> bool:
        return self.y >= PAGE_H - MARGIN_TOP - 1

    def room(self, needed: float):
        if self.y - needed < MARGIN_BOTTOM and not self.fresh:
            self.new_page()

    # Drawing
    def colour(self, rgb, stroke=False):
        self.ops.append(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} {'RG' if stroke else 'rg'}")

    def rect(self, x, y, w, h, rgb):
        self.colour(rgb)
        self.ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")

    def frame(self, x, y, w, h, rgb, thickness=.6):
        self.colour(rgb, stroke=True)
        self.ops.append(f"{thickness} w {x:.2f} {y:.2f} {w:.2f} {h:.2f} re S")

    def rounded(self, x, y, w, h, r, fill, stroke=None, thickness=.6):
        k, right, top = r * .5523, x + w, y + h
        path = (f"{x + r:.2f} {y:.2f} m {right - r:.2f} {y:.2f} l "
                f"{right - r + k:.2f} {y:.2f} {right:.2f} {y + r - k:.2f} {right:.2f} {y + r:.2f} c "
                f"{right:.2f} {top - r:.2f} l {right:.2f} {top - r + k:.2f} {right - r + k:.2f} {top:.2f} "
                f"{right - r:.2f} {top:.2f} c {x + r:.2f} {top:.2f} l {x + r - k:.2f} {top:.2f} {x:.2f} "
                f"{top - r + k:.2f} {x:.2f} {top - r:.2f} c {x:.2f} {y + r:.2f} l {x:.2f} {y + r - k:.2f} "
                f"{x + r - k:.2f} {y:.2f} {x + r:.2f} {y:.2f} c h")
        self.colour(fill)
        if stroke:
            self.colour(stroke, stroke=True)
            self.ops.append(f"{thickness} w {path} B")
        else:
            self.ops.append(f"{path} f")

    def line(self, x1, y1, x2, y2, rgb, thickness=0.6):
        self.colour(rgb, stroke=True)
        self.ops.append(f"{thickness} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def diamond(self, cx, cy, r, rgb, hollow=False):
        path = f"{cx:.2f} {cy + r:.2f} m {cx + r:.2f} {cy:.2f} l {cx:.2f} {cy - r:.2f} l {cx - r:.2f} {cy:.2f} l h"
        self.colour(rgb, stroke=hollow)
        self.ops.append(f"0.7 w {path} S" if hollow else f"{path} f")

    def hairline(self, y, x1=MARGIN_X, x2=MARGIN_X + WIDTH):
        """The app's .hairline: two rules with a diamond at each end."""
        self.line(x1 + 3, y + 2, x2 - 3, y + 2, self.k.HAIR, .5)
        self.line(x1 + 3, y - 2, x2 - 3, y - 2, self.k.HAIR, .5)
        self.diamond(x1 + 1.5, y, 3.2, self.k.INK)
        self.diamond(x2 - 1.5, y, 3.2, self.k.INK)

    def text(self, x, y, s, font, size, rgb=None, track=0.0):
        """Draw s (already cleaned for font) with track points after each character."""
        if not s:
            return
        key, scale, slant, bold = STYLES[font]
        rgb = rgb or self.k.INK
        used, f, glyphs = self.used.setdefault(key, {}), face(key), []
        for ch in s:
            g = f.cmap.get(ord(ch), 0)
            used.setdefault(g, ch)
            glyphs.append(f"{g:04X}")
        self.colour(rgb)
        if bold:
            self.colour(rgb, stroke=True)
        state = (f" {track:.3f} Tc" if track else "") + (f" 2 Tr {size * .022:.3f} w" if bold else "")
        self.ops.append(f"q BT /{key} {size * scale:.2f} Tf{state} 1 0 {slant} 1 {x:.2f} {y:.2f} Tm "
                        f"<{''.join(glyphs)}> Tj ET Q")

    def label(self, x, y, s, size=7, rgb=None, track=.06):
        """Small uppercase mono, as the app's .micro and .stamp labels. Returns its width."""
        s = self.clean(s.upper(), "M")
        self.text(x, y, s, "M", size, rgb, track * size)
        return width(s, "M", size, track * size)

    # Words, wrapped greedily; a word wider than the line is split by characters.
    def wrap(self, runs, size, width_, track=0.0):
        pieces = []
        for text, font, link in runs:
            for token in re.findall(r"\S+|\s+", self.clean(text, font)):
                pieces.append((" " if token.isspace() else token, font, link))
        lines, current, used = [], [], 0.0

        def push():
            while current and current[-1][0] == " ":
                current.pop()
            lines.append(list(current))
        width_ += .01  # a word exactly as wide as the line still fits
        for token, font, link in pieces:
            w = width(token, font, size, track)
            if token == " ":
                if current and current[-1][0] != " ":
                    current.append((token, font, link, w))
                    used += w
                continue
            if used + w > width_ and current:
                push()
                current, used = [], 0.0
            while w > width_:  # one very long word or URL
                cut = len(token)
                while cut > 1 and width(token[:cut], font, size, track) > width_:
                    cut -= 1
                lines.append([(token[:cut], font, link, width(token[:cut], font, size, track))])
                token = token[cut:]
                w = width(token, font, size, track)
            current.append((token, font, link, w))
            used += w
        if current:
            push()
        return lines or [[]]

    def draw_line(self, parts, x, y, size, rgb=None, track=0.0):
        start, at = None, x  # inline code sits on a tinted chip, one per stretch of code
        for token, font, _, w in parts + [("", "R", None, 0)]:
            code = font in ("C", "CB")
            if code and start is None:
                start = at
            elif not code and start is not None:
                self.rounded(start - 2, y - size * .26, at - start + 4, size * 1.1, 1.6, self.k.LIFT)
                start = None
            at += w
        for token, font, link, w in parts:
            self.text(x, y, token, font, size, rgb, track)
            if link and token.strip():
                self.line(x, y - 1.8, x + w, y - 1.8, self.k.ACCENT, .6)
                self.links[-1].append((x, y - 3, x + w, y + size * .85, link))
            x += w

    def paragraph(self, runs, size=BODY, x=MARGIN_X, width_=WIDTH, rgb=None, after=7.5):
        lead = size * LEADING
        for parts in self.wrap(runs, size, width_):
            self.room(lead)
            self.y -= lead
            self.draw_line(parts, x, self.y + (lead - size) * .5, size, rgb)
        self.y -= after

    def title_block(self, text, meta):
        """The opening heading, set large in Cormorant like the app's home title, with a stamp under it."""
        size = 36
        lines = self.wrap(inline(text, "S"), size, WIDTH, -size * .018)
        if len(lines) > 2:
            size = 27
            lines = self.wrap(inline(text, "S"), size, WIDTH, -size * .018)
        self.y -= 4
        for parts in lines:
            self.room(size * 1.04)
            self.y -= size * 1.04
            self.draw_line(parts, MARGIN_X - size * .03, self.y + size * .1, size, track=-size * .018)
        self.y -= 16
        x = MARGIN_X
        self.line(x, self.y + 2.5, x + 20, self.y + 2.5, self.k.HAIR, .6)
        self.diamond(x + 30, self.y + 2.5, 3, self.k.ACCENT)
        self.label(x + 41, self.y, "  ·  ".join(meta), 7, self.k.MUTED)
        self.y -= 17
        self.hairline(self.y)
        self.y -= 26

    def heading(self, level, text):
        font, size, above, below, upper = self.headings.get(level, self.headings[4])
        lead = size * (1.12 if font == "S" else 1.25)
        track = size * (-.012 if font == "S" else .08 if upper else -.01)
        lines = self.wrap(inline(text.upper() if upper else text, font), size, WIDTH, track)
        # Keep a heading with at least two lines of what follows.
        self.room(above + len(lines) * lead + BODY * LEADING * 2)
        if not self.fresh:
            self.y -= above
        for parts in lines:
            self.y -= lead
            self.draw_line(parts, MARGIN_X, self.y + size * .14, size, self.k.MUTED if upper else self.k.INK, track)
        if level == 1 and font == "S":
            self.y -= 6
            self.line(MARGIN_X, self.y, MARGIN_X + WIDTH, self.y, self.k.HAIR, .5)
            self.diamond(MARGIN_X + 1.5, self.y, 2.4, self.k.ACCENT)
            self.y -= 4
        self.y -= below

    def speaker(self, who, status, when, first, hollow=None):
        """A message's or section's head, as the app's shelf headings: a square, the name, a rule and the time."""
        self.room(30 + BODY * LEADING * 2)
        if not first and not self.fresh:
            self.y -= 18
        self.y -= 12
        x, y = MARGIN_X, self.y
        self.rect(x + 2, y - 2, 7, 7, self.k.HAIR)  # the hard offset shadow
        if who == "You" if hollow is None else hollow:
            self.rect(x, y, 7, 7, self.k.PAPER)
            self.frame(x + .35, y + .35, 6.3, 6.3, self.k.INK, .7)
        else:
            self.rect(x, y, 7, 7, self.k.INK)
        x += 16
        x += self.label(x, y + .6, who, 8, self.k.INK)
        if status:
            x += 6 + self.label(x + 6, y + .6, status, 8, self.k.ACCENT)
        right = MARGIN_X + WIDTH
        if when:
            stamp = self.clean(when.upper(), "M")
            right -= width(stamp, "M", 6.8, .4)
            self.text(right, y + 1.2, stamp, "M", 6.8, self.k.MUTED, .4)
            right -= 10
        if right > x + 20:
            self.line(x + 10, y + 3.5, right, y + 3.5, self.k.HAIR, .5)
        self.y -= 14

    def verdict(self, number, idea, label, reason, yours):
        """One Research Lab approach: a keep/drop chip beside the idea and the reason given for it."""
        self.room(BODY * LEADING * 2 + 8)
        self.y -= 3
        chip = self.clean(f"{number:02d} {label}".upper(), "M")
        x, top, indent = MARGIN_X, self.y, 54
        if label == "Keep":
            self.rect(x + 1.5, top - 13.5, 44, 12, self.k.HAIR)
            self.rect(x, top - 12, 44, 12, self.k.INK)
        else:
            self.rect(x, top - 12, 44, 12, self.k.PAPER)
            self.frame(x + .3, top - 11.7, 43.4, 11.4, self.k.HAIR, .6)
        self.text(x + 22 - width(chip, "M", 6.4, .45) / 2, top - 8.2, chip, "M", 6.4,
                  self.k.PAPER if label == "Keep" else self.k.MUTED if label == "Drop" else self.k.INK, .45)
        runs = ([("Your approach · ", "B", None)] if yours else []) + inline(idea)
        self.y -= 1.5
        self.paragraph(runs, x=x + indent, width_=WIDTH - indent, rgb=self.k.INK if label != "Drop" else self.k.QUOTE_INK, after=1)
        if reason:
            self.paragraph(inline(reason), size=9, x=x + indent, width_=WIDTH - indent, rgb=self.k.MUTED, after=1)
        self.y = min(self.y, top - 16) - 6
        self.line(x + indent, self.y + 2, MARGIN_X + WIDTH, self.y + 2, self.k.RULE, .5)
        self.y -= 4

    def bullet_list(self, items, x=MARGIN_X, width_=WIDTH):
        counters = {}
        for level, marker, text in items:
            indent, label = 17 * level, None
            if marker[0].isdigit():
                counters[level] = counters.get(level, int(re.match(r"\d+", marker).group()) - 1) + 1
                label = f"{counters[level]}."
            else:
                for deeper in [k for k in counters if k > level]:
                    counters.pop(deeper)
            lead = BODY * LEADING
            lines = self.wrap(inline(text), BODY, width_ - indent - 17)
            for n, parts in enumerate(lines):
                self.room(lead)
                self.y -= lead
                base = self.y + (lead - BODY) * .5
                mx, my = x + indent + 4, base + BODY * .33
                if n == 0 and label:
                    self.text(x + indent, base, label, "B", BODY * .94, self.k.ACCENT)
                elif n == 0 and marker.startswith("["):  # a task: a box, filled and ticked when done
                    self.rect(mx - 2.2, my - 5.2, 7.4, 7.4, self.k.HAIR)
                    self.rect(mx - 3.4, my - 3.9, 7.4, 7.4, self.k.INK if marker == "[x]" else self.k.PAPER)
                    if marker == "[x]":
                        self.colour(self.k.PAPER, stroke=True)
                        self.ops.append(f"1 w {mx - 1.8:.2f} {my - .3:.2f} m {mx - .3:.2f} {my - 2:.2f} l "
                                        f"{mx + 2.4:.2f} {my + 1.9:.2f} l S")
                    else:
                        self.frame(mx - 3.05, my - 3.55, 6.7, 6.7, self.k.INK, .7)
                elif n == 0 and level == 0:
                    self.diamond(mx, my, 2.5, self.k.ACCENT)
                elif n == 0 and level == 1:
                    self.diamond(mx, my, 2.3, self.k.ACCENT, hollow=True)
                elif n == 0:
                    self.line(mx - 2.5, my, mx + 2.5, my, self.k.ACCENT, .8)
                self.draw_line(parts, x + indent + 17, base, BODY)
            self.y -= 2.5
        self.y -= 6

    def code(self, body, lang="", x=MARGIN_X, width_=WIDTH):
        size, pad, top = 8.2, 10, 7
        lead = size * 1.62
        per_line = max(20, int((width_ - 2 * pad) / width("0", "M", size)))
        lines = []
        for raw in body or [""]:
            raw = self.clean(raw.rstrip(), "M")
            lines += [raw[i:i + per_line] for i in range(0, len(raw), per_line)] or [""]
        tag = self.clean(lang.upper(), "M")[:24] if lang else ""
        self.y -= 3
        while lines:
            fit = max(1, int((self.y - MARGIN_BOTTOM - 2 * top) // lead))
            if fit < 2 and len(lines) > 1:
                self.new_page()
                continue
            chunk, lines = lines[:fit], lines[fit:]
            height = len(chunk) * lead + 2 * top
            self.rounded(x + 1.5, self.y - height - 1.5, width_, height, 3, self.k.HAIR)  # offset shadow
            self.rounded(x, self.y - height, width_, height, 3, self.k.LIFT, self.k.HAIR, .6)
            if tag:
                self.text(x + width_ - pad - width(tag, "M", 6.2, .5), self.y - 11, tag, "M", 6.2, self.k.MUTED, .5)
            y = self.y - top
            for line in chunk:
                y -= lead
                self.text(x + pad, y + (lead - size) * .5 + .5, line, "M", size)
            self.y -= height
            if lines:
                self.new_page()
        self.y -= 11

    def quote(self, inner):
        top, page = self.y, len(self.pages)
        for block in inner:
            if block[0] == "p":
                self.paragraph(inline(block[1]), x=MARGIN_X + 14, width_=WIDTH - 14, rgb=self.k.QUOTE_INK, after=4)
            else:
                self.render([block])
        if len(self.pages) == page:
            self.rect(MARGIN_X + 1, self.y + 4, 1.6, top - self.y - 4, self.k.ACCENT)
        self.y -= 6

    def table(self, rows):
        columns = max(len(r) for r in rows)
        rows = [r + [""] * (columns - len(r)) for r in rows]
        size, pad = 8.8, 6
        natural = [max(width(self.clean(re.sub(r"[*_`]", "", r[c]), "B" if i == 0 else "R"),
                             "B" if i == 0 else "R", size) for i, r in enumerate(rows)) + 2 * pad for c in range(columns)]
        least = [min(n, 46) for n in natural]
        spare = WIDTH - sum(least)
        if spare < 0:
            widths = [WIDTH / columns] * columns
        else:
            extra = [n - m for n, m in zip(natural, least)]
            share = sum(extra) or 1
            widths = [m + min(e, spare * e / share) for m, e in zip(least, extra)]
        total, lead = sum(widths), size * 1.42
        self.y -= 3
        segment = self.y  # the frame goes round each page's part of the table
        for index, row in enumerate(rows):
            font = "B" if index == 0 else "R"
            wrapped = [self.wrap(inline(cell, font), size, w - 2 * pad) for cell, w in zip(row, widths)]
            height = max(len(w) for w in wrapped) * lead + 2 * pad - 2
            if self.y - height < MARGIN_BOTTOM:
                if segment > self.y:
                    self.frame(MARGIN_X, self.y, total, segment - self.y, self.k.HAIR)
                self.new_page()
                segment = self.y
            if index == 0:
                self.rect(MARGIN_X, self.y - height, total, height, self.k.LIFT)
            elif index % 2 == 0:
                self.rect(MARGIN_X, self.y - height, total, height, self.k.SURFACE)
            if index > 1 and self.y < segment:
                self.line(MARGIN_X, self.y, MARGIN_X + total, self.y, self.k.RULE, .5)
            x = MARGIN_X
            for cell, w in zip(wrapped, widths):
                y = self.y - pad + 1
                for parts in cell:
                    y -= lead
                    self.draw_line(parts, x + pad, y + (lead - size) * .5, size)
                x += w
            self.y -= height
            if index == 0:
                self.line(MARGIN_X, self.y, MARGIN_X + total, self.y, self.k.HAIR, .6)
        self.frame(MARGIN_X, self.y, total, segment - self.y, self.k.HAIR)
        self.y -= 12

    def render(self, parsed):
        for block in parsed:
            kind = block[0]
            if kind == "p":
                self.paragraph(inline(block[1]))
            elif kind == "title":
                self.title_block(block[1], block[2])
            elif kind == "speaker":
                self.speaker(*block[1:])
            elif kind == "verdict":
                self.verdict(*block[1:])
            elif kind == "note":  # a line in muted italics
                self.paragraph(inline(block[1], "I"), rgb=self.k.MUTED)
            elif kind == "h":
                self.heading(block[1], block[2])
            elif kind == "list":
                self.bullet_list(block[1])
            elif kind == "code":
                self.code(block[1], block[2] if len(block) > 2 else "")
            elif kind == "quote":
                self.quote(block[1])
            elif kind == "table":
                self.table(block[1])
            elif kind == "hr":
                self.room(24)
                self.y -= 12
                middle = MARGIN_X + WIDTH / 2
                self.line(MARGIN_X, self.y, middle - 9, self.y, self.k.HAIR, .5)
                self.line(middle + 9, self.y, MARGIN_X + WIDTH, self.y, self.k.HAIR, .5)
                self.diamond(middle, self.y, 2.6, self.k.ACCENT, hollow=True)
                self.y -= 12
            elif kind == "break" and not self.fresh:
                self.new_page()

    def footers(self):
        total, size, track = len(self.pages), 6.8, .45
        for n, ops in enumerate(self.pages, 1):
            y = MARGIN_BOTTOM - 44
            self.pages, keep = [ops], self.pages  # draw onto this page
            self.line(MARGIN_X, y + 13, MARGIN_X + WIDTH, y + 13, self.k.HAIR, .5)
            self.diamond(MARGIN_X + 2.5, y + 2.4, 2.5, self.k.INK)
            x = MARGIN_X + 11 + self.label(MARGIN_X + 11, y, "Automata", size, self.k.INK, track / size)
            page = f"{n} / {total}"
            right = MARGIN_X + WIDTH - width(page, "M", size)
            self.text(right, y, page, "M", size, self.k.MUTED)
            title = self.clean(self.title.upper(), "M")
            while width(title, "M", size, track) > right - x - 40 and len(title) > 4:
                title = title[:-4].rstrip() + "…"
            self.line(x + 5, y + 2.4, x + 9, y + 2.4, self.k.HAIR, .6)
            self.text(x + 14, y, title, "M", size, self.k.MUTED, track)
            self.pages = keep


def _steps(length: float) -> list[float]:
    """Where grid lines cross a page, centred on it."""
    start = (length / 2) % GRID
    return [start + GRID * i for i in range(int((length - start) // GRID) + 1)]


def _to_unicode(used: dict[int, str]) -> bytes:
    pairs = sorted(used.items())
    out = ["/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
           "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
           "/CMapName /Adobe-Identity-UCS def /CMapType 2 def",
           "1 begincodespacerange <0000> <FFFF> endcodespacerange"]
    for i in range(0, len(pairs), 100):
        chunk = pairs[i:i + 100]
        out.append(f"{len(chunk)} beginbfchar")
        out += [f"<{g:04X}> <{ch.encode('utf-16-be').hex().upper()}>" for g, ch in chunk]
        out.append("endbfchar")
    out.append("endcmap CMapName currentdict /CMap defineresource pop end end")
    return "\n".join(out).encode()


def _build(layout: _Layout, title: str, when: dt.datetime | None) -> tuple[bytes, int]:
    objects: list[bytes] = []

    def add(body: bytes | str) -> int:
        objects.append(body.encode("latin-1") if isinstance(body, str) else body)
        return len(objects)

    def stream(data: bytes, extra: str = "") -> int:
        packed = zlib.compress(data, 9)
        return add(f"<< /Length {len(packed)} /Filter /FlateDecode{extra} >>\nstream\n".encode() + packed + b"\nendstream")
    catalog, pages_id = add(""), add("")
    fonts = []
    for key, used in sorted(layout.used.items()):
        f = face(key)
        program = f.subset(set(used))
        crc = zlib.crc32(repr((key, sorted(used))).encode())
        name = "".join(chr(65 + (crc >> (5 * i)) % 26) for i in range(6)) + "+" + f.name  # a subset's name
        scale = 1000 / f.upm
        file_id = stream(program, f" /Length1 {len(program)}")
        descriptor = add(f"<< /Type /FontDescriptor /FontName /{name} /Flags {f.flags} "
                         f"/FontBBox [{' '.join(str(round(v * scale)) for v in f.bbox)}] /ItalicAngle 0 "
                         f"/Ascent {round(f.ascent * scale)} /Descent {round(f.descent * scale)} "
                         f"/CapHeight {round(f.cap * scale)} /StemV 80 /FontFile2 {file_id} 0 R >>")
        widths = " ".join(f"{g} [{round(f.advance[g])}]" for g in sorted(used))
        cid = add(f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{name} "
                  f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                  f"/FontDescriptor {descriptor} 0 R /DW 1000 /W [{widths}] /CIDToGIDMap /Identity >>")
        unicode = stream(_to_unicode(used))
        ref = add(f"<< /Type /Font /Subtype /Type0 /BaseFont /{name} /Encoding /Identity-H "
                  f"/DescendantFonts [{cid} 0 R] /ToUnicode {unicode} 0 R >>")
        fonts.append(f"/{key} {ref} 0 R")
    resources = f"<< /Font << {' '.join(fonts)} >> >>"
    kids = []
    for ops, links in zip(layout.pages, layout.links):
        content = stream("\n".join(ops).encode("latin-1"))
        annots = []
        for x1, y1, x2, y2, url in links:
            target = url.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            annots.append(add(f"<< /Type /Annot /Subtype /Link /Rect [{x1:.2f} {y1:.2f} {x2:.2f} {y2:.2f}] /Border [0 0 0] "
                              f"/A << /S /URI /URI ({target}) >> >>"))
        extra = f" /Annots [{' '.join(f'{a} 0 R' for a in annots)}]" if annots else ""
        kids.append(add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                        f"/Resources {resources} /Contents {content} 0 R{extra} >>"))
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    stamp = (when or dt.datetime.now()).strftime("D:%Y%m%d%H%M%S")
    name = "FEFF" + title.encode("utf-16-be").hex().upper()  # metadata is Unicode
    info = add(f"<< /Title <{name}> /Producer (Automata) /Creator (Automata) /CreationDate ({stamp}) >>")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out), len(kids)


def _finish(parsed, title, when, chat=False, paper="bone") -> tuple[bytes, int, int]:
    clean = _Text()
    layout = _Layout(title, clean, chat, paper)
    layout.render(parsed)
    if layout.fresh and len(layout.pages) > 1:  # a trailing page break
        layout.pages.pop()
        layout.links.pop()
    layout.footers()
    data, pages = _build(layout, title, when)
    return data, pages, clean.lost


def _day(when: dt.datetime) -> str:
    return f"{when.day} {when.strftime('%b %Y')}"


def render(markdown: str, title: str = "", when: dt.datetime | None = None, paper: str = "bone") -> tuple[bytes, int, int]:
    """(pdf bytes, page count, characters that couldn't be shown) for a Markdown document.
    paper is "bone" (the app's paper and grid) or "white" (for printing)."""
    parsed = blocks(markdown)
    if not title:
        first = next((b for b in parsed if b[0] == "h"), None)
        title = re.sub(r"[*_`#]", "", first[2]) if first else "Document"
    if parsed and parsed[0][0] == "h" and parsed[0][1] == 1:  # an opening heading is the document's title
        parsed[0] = ("title", parsed[0][2], ["Automata", "Document", _day(when or dt.datetime.now())])
    return _finish(parsed, title, when, paper=paper)


def transcript(title: str, messages: list[dict], when: dt.datetime | None = None, paper: str = "bone") -> tuple[bytes, int, int]:
    """A chat as a PDF. Each message has who ("You" or "Clanker"), status ("" when fine), time and content."""
    count = f"{len(messages)} message{'s' if len(messages) != 1 else ''}"
    parsed = [("title", title, ["Automata", "Transcript", _day(when or dt.datetime.now()), count])]
    for n, m in enumerate(messages):
        parsed.append(("speaker", m["who"], m.get("status") or "", m.get("time") or "", n == 0))
        parsed += blocks(m.get("content") or "")
    return _finish(parsed, title, when, chat=True, paper=paper)


def lab_report(title: str, items: list[dict], when: dt.datetime | None = None, paper: str = "bone") -> tuple[bytes, int, int]:
    """A Research Lab chat as a report. Items are messages, as for transcript(), or runs: dicts with
    kind "run", problem, time, status, rounds (each: candidates, keep and reasons once decided, own),
    recommendation (Markdown, "" until there is one) and working (the run's log in Markdown)."""
    runs = [i for i in items if i.get("kind") == "run"]
    approaches = max((len(r["rounds"][0]["candidates"]) for r in runs if r["rounds"]), default=0)
    meta = ["Automata", "Research Lab", _day(when or dt.datetime.now())]
    meta.append(f"{len(runs)} runs" if len(runs) > 1 else f"{approaches} approaches" if approaches else "")
    parsed, first = [("title", title, [m for m in meta if m])], True
    for n, item in enumerate(items, 1):
        if item.get("kind") != "run":
            parsed.append(("speaker", item["who"], item.get("status") or "", item.get("time") or "", first))
            parsed += blocks(item.get("content") or "")
            first = False
            continue
        number = f" {runs.index(item) + 1}" if len(runs) > 1 else ""
        parsed.append(("speaker", "Problem" + number, "", item.get("time") or "", first, True))
        parsed += blocks(item.get("problem") or "")
        first = False
        state = {"streaming": "running", "stopped": "paused", "error": "stopped"}.get(item.get("status"), "")
        parsed.append(("speaker", "Recommendation", state, "", False, False))
        if item.get("recommendation"):
            parsed += blocks(item["recommendation"])
        else:
            parsed.append(("note", f"This run is {state or 'unfinished'} and has no recommendation yet. "
                                   "The working notes hold everything finished so far."))
        if item["rounds"]:
            parsed.append(("speaker", "Approaches", "", f"{len(item['rounds'])} round"
                           + ("s" if len(item["rounds"]) != 1 else ""), False, False))
            for r, round_ in enumerate(item["rounds"], 1):
                keep, ideas = round_.get("keep"), round_["candidates"]
                summary = f"{len(keep)} kept, {len(ideas) - len(keep)} dropped" if keep else "in review"
                parsed.append(("h", 3, f"Round {r} · {summary}"))
                for i, idea in enumerate(ideas, 1):
                    reasons = round_.get("reasons") or []
                    label = ("Keep" if i in keep else "Drop") if keep else "Open"
                    parsed.append(("verdict", i, idea, label, reasons[i - 1] if i <= len(reasons) else "",
                                   i <= round_.get("own", 0)))
        if item.get("working"):
            parsed.append(("speaker", "Working notes", "", "", False, False))
            parsed += blocks(item["working"])
    return _finish(parsed, title, when, paper=paper)
