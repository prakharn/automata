"""Generate the README's animated SVGs: python docs/readme/make_art.py

GitHub shows SVG images with their CSS animations (no scripts). Fonts are the app's own, embedded.
Everything holds still for readers who ask for reduced motion. record_banner.py makes the banner.
"""
import base64
from pathlib import Path

HERE = Path(__file__).parent
STATIC = HERE.parent.parent / "static"
PAPER, INK, MUTED = "#161714", "#e8e5d9", "#a3a197"
JP = "'Noto Sans JP','Hiragino Sans','Yu Gothic','Meiryo',sans-serif"


def font(name, family, weight=400):
    data = base64.b64encode((STATIC / name).read_bytes()).decode()
    return f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{data}) format('woff2');font-weight:{weight}}}"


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
    (HERE / "divider.svg").write_text(divider())
    (HERE / "footer.svg").write_text(footer())
    for name in ("divider.svg", "footer.svg"):
        print(name, (HERE / name).stat().st_size // 1024, "KB")
