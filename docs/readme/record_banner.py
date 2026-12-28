"""Record the README's banner from the app's own home screen: the title scrambling in, beside the core.

    python automata.py --no-browser --port 8796 --data /tmp/automata-demo
    python docs/readme/record_banner.py http://localhost:8796/

Needs Chromium, Playwright, NumPy and Pillow. The page runs on a clock this script moves, so every
frame is exact however long it takes to draw. Title and core are recorded apart: the title starts over
with each loop, while the core turns on and its end fades into its beginning. The paper's faint grid is
left out, because compression breaks it into stray lines.
"""
import io
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
SIZE = (1280, 480)
STEP = 50       # milliseconds between frames
FRAMES = 180    # one loop
FADE = 6        # frames in which the core's end becomes its beginning
QUALITY = 62

SETUP = """
let seed = 11;
Math.random = () => ((seed = Math.imul(seed, 1103515245) + 12345 >>> 0) / 4294967296);
delete window.Worker;  // the core then draws in the page, on the page's clock
"""
# CSS animations don't follow the page's clock, so they are held at the time they should show.
HOLD = """now => { for (const a of document.getAnimations()) {
  if (a.began === undefined) { a.began = now; a.pause(); }
  a.currentTime = now - a.began;
} }"""


def record(browser, url, hide, count):
    page = browser.new_page(viewport=dict(width=SIZE[0], height=1000), color_scheme="dark")
    page.clock.install(time=0)
    page.add_init_script(SETUP)
    page.goto(url)
    page.add_style_tag(content=f"{hide},{hide} *{{visibility:hidden!important}} .stamp,.core-caption,.top,.desk{{display:none!important}}"
                               f"html,body,.home,.vista{{background-image:none!important}} body:before,body:after{{display:none!important}}"
                               f".vista{{height:{SIZE[1]}px!important}}")
    page.wait_for_selector("h1.tagword", state="attached")
    page.evaluate("document.fonts.ready")
    page.evaluate("Automata.mount.title = null; Automata.mount()")
    page.clock.pause_at(60_000)
    page.evaluate("scrollTo(0, 0); Automata.mount.title = null; Automata.mount()")
    box = page.locator(".vista").bounding_box()
    clip = dict(x=0, y=box["y"], width=SIZE[0], height=SIZE[1])
    shots = []
    for i in range(count):
        page.clock.run_for(STEP)
        page.evaluate(HOLD, i * STEP)
        shots.append(np.asarray(Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("RGB"), dtype=np.int16))
    page.close()
    return shots


def main(url, out):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        paper = record(browser, url, ".horizon", 1)[0]
        titles = record(browser, url, ".sculpture", FRAMES)
        cores = record(browser, url, ".title-plane", FRAMES + FADE)
        browser.close()
    corners = Image.new("L", SIZE, 0)
    ImageDraw.Draw(corners).rounded_rectangle((0, 0, SIZE[0] - 1, SIZE[1] - 1), 18, fill=255)
    frames = []
    for i in range(FRAMES):
        core, left = cores[i + FADE].astype(float), FRAMES - i
        if left <= FADE:
            part = 1 - left / (FADE + 1)
            core = core * (1 - part) + cores[FADE - left] * part
        picture = Image.fromarray(np.clip(titles[i] + core - paper, 0, 255).astype(np.uint8))
        picture.putalpha(corners)
        frames.append(picture)
    frames[0].save(out / "banner.webp", save_all=True, append_images=frames[1:], duration=STEP, loop=0,
                   quality=QUALITY, method=4, minimize_size=False)
    frames[FRAMES // 2].save(out / "banner-still.webp", quality=88)
    return frames


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else HERE)
