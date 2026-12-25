"""Generate the README's animated SVGs: python docs/readme/make_art.py

GitHub shows SVG images with their CSS and SMIL animations (no scripts), so the banner
replays the app's title: katakana scramble, the word landing, the block slamming onto
the "a" and blinking, beside the turning core. Fonts are the app's own, embedded.
Everything holds still for readers who ask for reduced motion.
"""
import base64
import random
from pathlib import Path

HERE = Path(__file__).parent
STATIC = HERE.parent.parent / "static"
PAPER, INK, MUTED, HAIR = "#161714", "#e8e5d9", "#a3a197", "#e8e5d93d"
GLYPHS = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワンガギグゲゴザジズデドバビブベボパピプペポ自動人形機械心夢怪盗仮面反逆"
JP = "'Noto Sans JP','Hiragino Sans','Yu Gothic','Meiryo',sans-serif"
LOOP = 9.0  # seconds


def font(name, family, weight=400):
    data = base64.b64encode((STATIC / name).read_bytes()).decode()
    return f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{data}) format('woff2');font-weight:{weight}}}"


def pct(t):
    return f"{max(0.0, min(100.0, t / LOOP * 100)):.3f}%"


def window(name, on, off, fade=0.0):
    """Keyframes: hidden, visible from `on` to `off` seconds, hidden again."""
    eps = 0.01
    return (f"@keyframes {name}{{0%,{pct(on - eps)}{{opacity:0}}{pct(on + fade)},{pct(off)}{{opacity:1}}"
            f"{pct(off + max(eps, fade))},100%{{opacity:0}}}}")


def banner():
    rng = random.Random(7)
    size, x0, base = 176, 78, 318
    scale = size / 200
    # Measured in Chromium with static/cormorant-500.woff2 at 200px: (left, width) per letter.
    measured = [(0, 141.2), (141.19, 99.42), (240.59, 67.61), (308.19, 96.42), (404.59, 153.61),
                (558.19, 84.02), (642.19, 67.63), (709.8, 84.02)]
    word, tag = "Automata", 5
    css, parts = [], []
    land = [0.62 + 0.11 * i for i in range(len(word))]
    out = LOOP - 0.55
    for i, (ch, (left, width)) in enumerate(zip(word, measured)):
        x = x0 + left * scale
        cx = x + width * scale / 2
        css.append(f"@keyframes l{i}{{0%,{pct(land[i] - 0.01)}{{opacity:0;transform:translateY(-14px)}}"
                   f"{pct(land[i] + 0.16)},{pct(out)}{{opacity:1;transform:none}}100%{{opacity:0;transform:none}}}}"
                   f".l{i}{{animation:l{i} {LOOP}s linear infinite}}")
        fill = "var(--onblock)" if i == tag else INK
        parts.append(f'<text class="title l{i}" x="{x:.1f}" y="{base}" fill="{fill}">{ch}</text>')
        frames, t = 4 + i // 2, 0.12
        step = (land[i] - t) / frames
        for k in range(frames):
            g, r = rng.choice(GLYPHS), rng.uniform(-14, 14)
            on, off = t + k * step, t + (k + 1) * step
            css.append(window(f"g{i}_{k}", on, off) + f".g{i}_{k}{{opacity:0;animation:g{i}_{k} {LOOP}s linear infinite}}")
            parts.append(f'<text class="glyph g{i}_{k}" x="{cx:.1f}" y="{base - size * .24:.1f}" '
                         f'transform="rotate({r:.0f} {cx:.1f} {base - size * .38:.1f})">{g}</text>')
    left, width = measured[tag]
    bx, bw = x0 + left * scale - 3, width * scale + 2
    top, bottom = base - size * .62, base + size * .2
    slam = land[tag] + 0.04
    blink = []
    t = slam + 1.0
    while t < out - 0.2:
        blink.append((t, t + 0.55))
        t += 1.1
    frames = [f"0%,{pct(slam - .01)}{{transform:scaleY(0)}}", f"{pct(slam + .16)}{{transform:scaleY(1.16)}}",
              f"{pct(slam + .34)}{{transform:scaleY(1)}}", f"{pct(out)}{{transform:scaleY(1);opacity:1}}",
              "100%{transform:scaleY(1);opacity:0}"]
    css.append("@keyframes slam{" + "".join(frames) + "}")
    # Blink: the block goes, and the letter turns back to ink, for half of each beat.
    off_frames = "".join(f"{pct(a)},{pct(b - .01)}{{opacity:0}}{pct(b)}{{opacity:1}}" for a, b in blink)
    css.append(f"@keyframes blink{{0%,{pct(slam + .9)}{{opacity:1}}{off_frames}100%{{opacity:1}}}}")
    css.append(f".block{{transform-box:fill-box;transform-origin:50% 100%;animation:slam {LOOP}s linear infinite}}"
               f".blinker{{animation:blink {LOOP}s steps(1,end) infinite}}")
    css.append(f"@keyframes tint{{0%,{pct(slam + .9)}{{fill:var(--onblock)}}" +
               "".join(f"{pct(a)},{pct(b - .01)}{{fill:{INK}}}{pct(b)}{{fill:var(--onblock)}}" for a, b in blink) +
               f"100%{{fill:var(--onblock)}}}}.l{tag}{{animation:l{tag} {LOOP}s linear infinite,tint {LOOP}s steps(1,end) infinite}}")
    block = (f'<g class="blinker"><rect class="block" x="{bx:.1f}" y="{top:.1f}" width="{bw:.1f}" '
             f'height="{bottom - top:.1f}" fill="{INK}"/></g>')
    # The letters go on top of the block, so the "a" shows through in paper colour.
    title = block + "".join(p for p in parts if "glyph" in p) + "".join(p for p in parts if "title" in p)
    rule_y = base + 44
    stamp = (f'<g class="mono" font-size="13" letter-spacing="2.2" fill="{MUTED}">'
             f'<rect class="beat" x="{x0}" y="102" width="8" height="8" fill="{INK}" transform="rotate(45 {x0 + 4} 106)"/>'
             f'<text x="{x0 + 22}" y="111">LOCAL-FIRST AI WORKSPACE</text>'
             f'<line x1="{x0 + 250}" y1="106.5" x2="{x0 + 300}" y2="106.5" stroke="{HAIR}"/>'
             f'<text x="{x0 + 314}" y="111">自動人形 · RUNS ON YOUR PC</text></g>')
    tagline = (f'<text class="sans" x="{x0}" y="{rule_y + 44}" font-size="21" fill="{INK}">'
               f'Trace a decision. Test a fix. Follow a citation.</text>'
               f'<text class="sans" x="{x0}" y="{rule_y + 72}" font-size="21" fill="{INK}">'
               f'Build a course from a <tspan font-weight="600">syllabus</tspan>.</text>')
    rule = (f'<line x1="{x0}" y1="{rule_y}" x2="{x0 + 704}" y2="{rule_y}" stroke="{HAIR}"/>'
            f'<rect x="{x0 - 4}" y="{rule_y - 4}" width="8" height="8" fill="{INK}" transform="rotate(45 {x0} {rule_y})"/>'
            f'<rect x="{x0 + 700}" y="{rule_y - 4}" width="8" height="8" fill="{INK}" transform="rotate(45 {x0 + 704} {rule_y})"/>'
            f'<rect class="scan" x="{x0}" y="{rule_y - 1}" width="90" height="2" fill="url(#scan)"/>')
    css.append(f"@keyframes scan{{0%{{transform:translateX(0)}}100%{{transform:translateX(614px)}}}}"
               f".scan{{animation:scan 3.2s cubic-bezier(.6,0,.4,1) infinite alternate}}"
               f"@keyframes beat{{0%,100%{{opacity:.35}}50%{{opacity:1}}}}.beat{{animation:beat 3.5s ease-in-out infinite}}")
    core = orb(1040, 222, 112)
    defs = (f'<linearGradient id="scan"><stop offset="0" stop-color="{INK}" stop-opacity="0"/>'
            f'<stop offset=".5" stop-color="{INK}"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></linearGradient>'
            f'<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">'
            f'<path d="M32 0H0V32" fill="none" stroke="{INK}" stroke-opacity=".045"/></pattern>'
            f'<radialGradient id="vignette" cx="38%" cy="45%" r="75%"><stop offset="0" stop-color="{PAPER}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="#000" stop-opacity=".55"/></radialGradient>'
            f'<clipPath id="card"><rect width="1280" height="480" rx="18"/></clipPath>' + core[0])
    style = ("<style>" + font("cormorant-500.woff2", "Cormorant", 500) + font("ibm-plex-mono-400.woff2", "Plex")
             + font("space-grotesk-400.woff2", "Grotesk") + font("space-grotesk-600.woff2", "Grotesk", 600)
             + f"svg{{--onblock:{PAPER}}}.title{{font:500 {size}px Cormorant,Georgia,serif}}"
             + f".glyph{{font:700 {size * .5:.0f}px {JP};fill:{INK};text-anchor:middle}}"
             + ".mono{font-family:Plex,ui-monospace,monospace}.sans{font-family:Grotesk,system-ui,sans-serif}"
             + "".join(css) + core[1]
             + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>")
    watermark = (f'<text x="1248" y="58" font-size="15" fill="{INK}" fill-opacity=".2" class="mono" '
                 f'text-anchor="end" letter-spacing="3">AUTOMATA // v1</text>'
                 f'<text x="1252" y="448" font-size="12" fill="{INK}" fill-opacity=".22" class="mono" text-anchor="end" '
                 f'letter-spacing="2">FIG. 01 — THE CORE</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 480" width="1280" height="480" '
            f'role="img" aria-label="Automata: a local-first AI workspace">{style}<defs>{defs}</defs>'
            f'<g clip-path="url(#card)"><rect width="1280" height="480" fill="{PAPER}"/>'
            f'<rect width="1280" height="480" fill="url(#grid)"/><rect width="1280" height="480" fill="url(#vignette)"/>'
            f'{stamp}{title}{rule}{tagline}{core[2]}{watermark}'
            f'<rect x=".5" y=".5" width="1279" height="479" rx="17.5" fill="none" stroke="{HAIR}"/></g></svg>')


def orb(cx, cy, r):
    """The chat core as the app draws it: a turning globe of tiles, orbit rings, loose shards, one ember mark."""
    import math
    rng = random.Random(3)
    EMBER = "#ff7751"
    defs = (f'<radialGradient id="ball" cx="38%" cy="32%" r="75%"><stop offset="0" stop-color="#5d5c56"/>'
            f'<stop offset=".55" stop-color="#2a2a26"/><stop offset="1" stop-color="#121210"/></radialGradient>'
            f'<radialGradient id="shadow"><stop offset="0" stop-color="#000" stop-opacity=".55"/>'
            f'<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
            f'<clipPath id="globe"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>')
    spin = 14  # seconds per turn
    # Meridians: ellipses whose width follows |sin| as the globe turns.
    meridians = ""
    for k in range(9):
        phase = k / 9
        vals = ";".join(f"{abs(math.sin(math.pi * (phase + i / 24))) * r:.1f}" for i in range(25))
        bright = ";".join(f"{.12 + .4 * max(0, math.cos(math.pi * (phase + i / 24))):.2f}" for i in range(25))
        meridians += (f'<ellipse cx="{cx}" cy="{cy}" rx="{r}" ry="{r}" fill="none" stroke="{INK}" stroke-width="1.1">'
                      f'<animate attributeName="rx" dur="{spin}s" repeatCount="indefinite" values="{vals}"/>'
                      f'<animate attributeName="stroke-opacity" dur="{spin}s" repeatCount="indefinite" values="{bright}"/></ellipse>')
    parallels = "".join(
        f'<ellipse cx="{cx}" cy="{cy + r * math.sin(a):.1f}" rx="{r * math.cos(a):.1f}" ry="{r * math.cos(a) * .16:.1f}" '
        f'fill="none" stroke="{INK}" stroke-opacity=".22"/>' for a in [math.radians(d) for d in (-60, -40, -20, 0, 20, 40, 60)])
    # Tiles drifting across the face, lit when they pass the front.
    tiles = ""
    for k in range(64):
        lat = rng.uniform(-1.15, 1.15)
        y = cy + r * math.sin(lat)
        w = r * math.cos(lat)
        size = rng.uniform(14, 26)
        begin = -rng.uniform(0, spin)
        path = f"M{cx - w:.1f},{y:.1f} L{cx + w:.1f},{y:.1f}"
        shade = rng.choice(["#4a4943", "#3a3934", "#5a5952", "#2e2e2a"])
        tiles += (f'<rect x="{-size / 2:.1f}" y="{-size * .38:.1f}" width="{size:.1f}" height="{size * .76:.1f}" fill="{shade}" '
                  f'stroke="#000" stroke-opacity=".5"><animateMotion dur="{spin}s" begin="{begin:.2f}s" repeatCount="indefinite" '
                  f'path="{path}" keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines=".42 0 .58 1"/>'
                  f'<animate attributeName="opacity" dur="{spin}s" begin="{begin:.2f}s" repeatCount="indefinite" '
                  f'values="0;1;1;0" keyTimes="0;.2;.8;1"/></rect>')
    # Shards breaking off the right edge and drifting out.
    shards = ""
    for k in range(16):
        a = rng.uniform(-1.1, 1.0)
        x0, y0 = cx + r * math.cos(a) * .92, cy + r * math.sin(a) * .92
        dist = rng.uniform(26, 70)
        x1, y1 = x0 + dist * math.cos(a), y0 + dist * math.sin(a) - 8
        size = rng.uniform(5, 13)
        dur, begin = rng.uniform(3.5, 6), -rng.uniform(0, 6)
        rot = rng.uniform(-40, 40)
        shards += (f'<g><animateTransform attributeName="transform" type="translate" dur="{dur:.2f}s" begin="{begin:.2f}s" '
                   f'repeatCount="indefinite" values="{x0:.1f} {y0:.1f};{x1:.1f} {y1:.1f}"/>'
                   f'<animate attributeName="opacity" dur="{dur:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite" '
                   f'values="0;.9;0"/><rect x="{-size / 2:.1f}" y="{-size / 3:.1f}" width="{size:.1f}" height="{size * .66:.1f}" '
                   f'fill="#55544d" transform="rotate({rot:.0f})"/></g>')
    dust = "".join(
        f'<circle cx="{cx + rng.uniform(-1.6, 1.6) * r:.0f}" cy="{cy + rng.uniform(-1.25, 1.25) * r:.0f}" r="{rng.choice([1, 1, 1.4, 2])}" '
        f'fill="{INK}"><animate attributeName="opacity" dur="{rng.uniform(2, 5):.1f}s" begin="-{rng.uniform(0, 4):.1f}s" '
        f'repeatCount="indefinite" values=".1;.7;.1"/></circle>' for _ in range(34))
    orbit1 = f"M{cx - r * 1.45:.0f},{cy} a{r * 1.45:.0f},{r * .42:.0f} 0 1,0 {r * 2.9:.0f},0 a{r * 1.45:.0f},{r * .42:.0f} 0 1,0 -{r * 2.9:.0f},0"
    orbit2 = f"M{cx - r * 1.3:.0f},{cy} a{r * 1.3:.0f},{r * .5:.0f} 0 1,1 {r * 2.6:.0f},0 a{r * 1.3:.0f},{r * .5:.0f} 0 1,1 -{r * 2.6:.0f},0"
    rings = (f'<g transform="rotate(-18 {cx} {cy})"><path d="{orbit1}" fill="none" stroke="{INK}" stroke-opacity=".28"/>'
             f'<rect x="-4" y="-4" width="8" height="8" fill="{EMBER}"><animateMotion dur="9s" repeatCount="indefinite" path="{orbit1}"/></rect></g>'
             f'<g transform="rotate(38 {cx} {cy})"><path d="{orbit2}" fill="none" stroke="{INK}" stroke-opacity=".2"/>'
             f'<rect x="-3" y="-3" width="6" height="6" fill="{INK}"><animateMotion dur="13s" repeatCount="indefinite" path="{orbit2}"/></rect></g>')
    css = ".bob{animation:bob 6s ease-in-out infinite}@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}"
    body = (f'<ellipse cx="{cx}" cy="{cy + r * 1.42:.0f}" rx="{r * .95:.0f}" ry="{r * .13:.0f}" fill="url(#shadow)"/>'
            f'{dust}<g class="bob">{rings}<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#ball)"/>'
            f'<g clip-path="url(#globe)">{tiles}{parallels}{meridians}</g>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{INK}" stroke-opacity=".35"/>{shards}</g>'
            f'<g class="mono" font-size="12" letter-spacing="2.4" fill="{MUTED}">'
            f'<rect class="beat" x="{cx - 64}" y="{cy + r + 62}" width="7" height="7" fill="{EMBER}" '
            f'transform="rotate(45 {cx - 60.5} {cy + r + 65.5})"/>'
            f'<text x="{cx - 48}" y="{cy + r + 70}">AUTOMATA · LISTENING</text></g>')
    return defs, css, body


def divider():
    css = ("@keyframes run{0%{transform:translateX(0)}100%{transform:translateX(1180px)}}"
           ".run{animation:run 6s cubic-bezier(.65,0,.35,1) infinite alternate}"
           "@keyframes fade{0%,100%{opacity:.25}50%{opacity:.7}}.t{animation:fade 6s ease-in-out infinite}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    ticks = "".join(f'<line x1="{x}" y1="20" x2="{x}" y2="{26 if x % 160 else 30}" stroke="{INK}" stroke-opacity=".3"/>'
                    for x in range(40, 1241, 40))
    marks = "".join(f'<text class="t" x="{x}" y="14" font-size="10" fill="{INK}" text-anchor="middle" '
                    f'style="animation-delay:{i * .35:.2f}s;font-family:{JP}">{g}</text>'
                    for i, (x, g) in enumerate(zip(range(200, 1201, 200), "自動人形機械")))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 40" width="1280" height="40" role="presentation">'
            f'<style>{css}</style><line x1="40" y1="20.5" x2="1240" y2="20.5" stroke="{INK}" stroke-opacity=".28"/>'
            f'{ticks}{marks}<g class="run"><rect x="36" y="16" width="9" height="9" fill="{INK}" '
            f'transform="rotate(45 40.5 20.5)"/></g></svg>')


def footer():
    css = (font("ibm-plex-mono-400.woff2", "Plex") + ".mono{font-family:Plex,ui-monospace,monospace}"
           "@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}.cursor{animation:blink 1.1s steps(1,end) infinite}"
           "@keyframes type{0%{width:0}60%,100%{width:430px}}.typed{animation:type 4.5s steps(29,end) infinite}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 120" width="1280" height="120" '
            f'role="img" aria-label="End of transmission"><style>{css}</style>'
            f'<defs><clipPath id="r"><rect class="typed" x="420" y="40" width="430" height="40"/></clipPath></defs>'
            f'<rect width="1280" height="120" rx="16" fill="{PAPER}"/>'
            f'<text class="mono" x="640" y="38" font-size="11" letter-spacing="3" fill="{MUTED}" text-anchor="middle">'
            f'NIGHT SHIFT · 自動人形</text>'
            f'<g clip-path="url(#r)"><text class="mono" x="425" y="70" font-size="20" letter-spacing="1.5" '
            f'fill="{INK}">END OF TRANSMISSION</text></g>'
            f'<rect class="cursor" x="820" y="52" width="13" height="24" fill="{INK}"/></svg>')


if __name__ == "__main__":
    (HERE / "banner.svg").write_text(banner())
    (HERE / "divider.svg").write_text(divider())
    (HERE / "footer.svg").write_text(footer())
    for name in ("banner.svg", "divider.svg", "footer.svg"):
        print(name, (HERE / name).stat().st_size // 1024, "KB")
