"""Print chat Markdown with a disposable offline Chromium process."""
import json
import re
import base64
import logging
from pathlib import Path
import subprocess
import sys
import threading

STATIC = Path(__file__).resolve().parent.parent / "static"
_slots = threading.BoundedSemaphore(2)


def render(title, messages, paper, url, csp):
    # Keep the lightweight legacy renderer available on machines without a browser.
    from .chromium import executable
    browser = executable()
    if not browser:
        return None
    payload = dict(title=title, messages=messages, paper=paper, url=url, csp=csp, browser=browser)
    with _slots:
        try:
            result = subprocess.run([sys.executable, "-B", __file__], timeout=45,
                                    input=json.dumps(payload).encode(), capture_output=True, check=True)
            if result.stdout.startswith(b"%PDF"):
                return result.stdout
        except (OSError, subprocess.SubprocessError) as exc:
            logging.warning("Browser PDF unavailable (%s), using text layout", type(exc).__name__)
    return None


def interactive_html(title, messages, paper, csp, url=""):
    assets = ("markdown-it.min.js", "katex.min.js", "highlight.min.js", "markdown.js", "print.js")
    def read(name):
        return (STATIC / name).read_text(encoding="utf8")

    payload = json.dumps(dict(title=title, messages=messages, paper=paper, url=url,
                              sandbox=read("sandbox.html"))).replace("<", r"\u003c")
    scripts = [re.sub(r"</script", r"<\\/script", read(name), flags=re.I) for name in assets]
    scripts.append("buildReport(" + payload + ")")
    css = read("print.css")
    if paper == "white":
        css = css.replace("#f6f4ec", "#fff")
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="{csp}; frame-src about:">'
            f'<style>{css}</style><body><main></main>'
            + "".join("<script>" + source + "</script>" for source in scripts) + "</body>")


def print_chat(data):
    from playwright.sync_api import sync_playwright
    browser_path = data.pop("browser")
    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=browser_path, chromium_sandbox=True)
        page = browser.new_page(viewport={"width": 650, "height": 940}, device_scale_factor=1)
        page.context.route("**/*", lambda route: route.abort())
        page.context.route_web_socket("**/*", lambda ws: ws.close())
        page.set_default_timeout(4000)
        document = interactive_html(**data)
        page.route("https://automata.invalid/", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=document))
        page.goto("https://automata.invalid/")
        page.wait_for_selector("main > h1")
        frames = page.locator("iframe").all()
        if frames:
            page.wait_for_timeout(650)
        for frame in reversed(frames):
            try:
                frame.wait_for(state="visible")
                if not frame.get_attribute("data-ready"):
                    raise ValueError("No preview")
                image = frame.content_frame.locator("body").screenshot(timeout=2500)
                frame.evaluate("""(f, src) => {
                    const img = new Image();
                    img.src = src;
                    f.replaceWith(img);
                    return img.decode();
                }""", "data:image/png;base64," + base64.b64encode(image).decode())
            except Exception:
                frame.evaluate("f => f.replaceWith('Preview unavailable. Open the live demo below.')")
        page.evaluate("fitReport()")
        result = page.pdf(format="A4", print_background=True, prefer_css_page_size=True)
        browser.close()
        return result


if __name__ == "__main__":
    sys.stdout.buffer.write(print_chat(json.load(sys.stdin)))
