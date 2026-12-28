"""Reverse image search: which pages show a picture from the chat, and what looks like it.

The picture goes to Bing, whose upload page needs no account or key. Its results are drawn by scripts, so a
fresh Chromium with no cookies reads them, and can reach nothing but Bing. The tool loop always asks the
user first, because this sends one of their pictures out.
"""
import asyncio
import base64
import json
import re
from urllib.parse import parse_qs, urljoin, urlsplit

from .chromium import executable
from . import browser, workspace

UPLOAD = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload&FORM=SBIHMP&sbisrc=ImgDropper"
PAGES, SIMILAR = 10, 6
_PICTURE = r"(?:image|picture|photo|pic|screenshot)"
WANTED = re.compile(
    r"(?i)\breverse[- ]?(?:" + _PICTURE + r"[- ]?)?(?:search|look ?up)\b|\b(?:google lens|tineye)\b"
    r"|\b(?:search|google|look up)\s+(?:(?:the web|online|bing|google)\s+)?(?:(?:for|by|with|using)\s+)?(?:(?:this|that|the|my)\s+)" + _PICTURE + r"\b"
    r"|\bfind\s+(?:me\s+)?(?:the\s+)?(?:original|source|origin)s?\s+(?:of|for)\s+(?:this|that|the|my)\s+" + _PICTURE + r"\b"
    r"|\bwhere\s+(?:is|was|did|does)\s+(?:this|that|the)\s+" + _PICTURE + r"\s+(?:come\s+)?from\b")


def pictures(store, cid):
    """Every picture the user sent in a chat, oldest first."""
    rows = store._rows("SELECT media.images FROM media JOIN messages ON messages.id=media.message_id "
                       "WHERE messages.chat_id=? AND messages.role='user' ORDER BY messages.created_at, messages.seq", (cid,))
    return [image for row in rows for image in json.loads(row["images"])]


def pick(images, arg):
    """The number of the picture a request means; the newest when it doesn't say."""
    found = re.search(r"\d+", arg or "")
    number = int(found[0]) if found else len(images)
    if not 1 <= number <= len(images):
        raise ValueError(f"there is no picture {number}; this chat has {len(images)}")
    return number


def target(href):
    """The page behind one of Bing's own links, or None."""
    try:
        parsed = urlsplit(href)
        if parsed.hostname and parsed.hostname.endswith("bing.com") and parsed.path == "/ck/a":
            code = parse_qs(parsed.query).get("u", [""])[0]
            if not code.startswith("a1"):
                return None
            href = base64.urlsafe_b64decode(code[2:] + "=" * (-len(code[2:]) % 4)).decode("utf8")
            parsed = urlsplit(href)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or re.search(r"(?:^|\.)bing\.com$", parsed.hostname):
            return None
    except ValueError:  # also bad base64 and bad UTF-8
        return None
    return href


def _on_bing(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    return parsed.scheme == "https" and (host == "bing.com" or host.endswith((".bing.com", ".bing.net")))


def _listed(cards, limit):
    out, seen = [], set()
    for card in cards:
        url = target(card.get("href") or "")
        if url and url not in seen and len(out) < limit:
            seen.add(url)
            out.append((" ".join((card.get("title") or urlsplit(url).hostname).split())[:200], url,
                        " ".join((card.get("facts") or "").replace("·", " · ").split())[:120]))
    return out


def report(number, guess, pages, similar):
    if not pages and not similar:
        return (f"Reverse image search of picture {number} (from Bing): no matches found. "
                "The picture may be private, new or cropped. Say so; don't guess where it is from.")
    lines = [f"Reverse image search of picture {number} (from Bing)."]
    if guess:
        lines.append(f"Bing's guess at the subject, which can be wrong: {guess}")
    for title, items in (("Pages that show this picture", pages), ("Pages with pictures that only look similar", similar)):
        if items:
            lines += ["", title + ":"]
            for i, (name, url, facts) in enumerate(items, 1):
                lines += [f"{i}. {name}", f"   {url}"] + ([f"   {facts}"] if facts else [])
    lines += ["", "Any dates are Bing's for the page and don't say when the picture was made. Open a page with the web tool before relying on it."]
    return "\n".join(lines)


async def _look(image):
    from playwright.async_api import async_playwright, TimeoutError as Late
    async with async_playwright() as engine:
        chrome = await engine.chromium.launch(executable_path=executable(), chromium_sandbox=True,
                                              args=["--disable-gpu", "--disable-background-networking"])
        try:
            context = await chrome.new_context(user_agent=workspace.AGENT, locale="en-US", service_workers="block",
                                               accept_downloads=False, viewport={"width": 1280, "height": 1000})

            async def gate(route):
                ask = route.request
                if _on_bing(ask.url) and ask.resource_type not in ("image", "media", "font"):
                    await route.continue_()
                else:
                    await route.abort()

            await context.route("**/*", gate)
            await context.route_web_socket("**/*", lambda ws: ws.close())
            sent = await context.request.post(UPLOAD, multipart=dict(cbir="sbi", imageBin=image), max_redirects=0, timeout=20000)
            where = urljoin(UPLOAD, sent.headers.get("location", ""))
            if sent.status not in (301, 302, 303) or "bcid" not in where or not _on_bing(where):
                raise ValueError(f"Bing didn't accept the picture (HTTP {sent.status}). Try again later")
            page = await context.new_page()
            await page.goto(where, wait_until="domcontentloaded", timeout=15000)
            head = (await page.title()) + " " + (await page.locator("body").inner_text())[:600]
            if workspace.BOT_PAGE.search(head) or workspace.BOT_URL.search(page.url):
                raise ValueError("Bing asked for a check that a person is searching, so there are no results. The user can search at bing.com/visualsearch")
            base = page.url
            guess = " ".join(parse_qs(urlsplit(base).query).get("q", [""])[0].split())[:200]

            async def tab(number, wait, script):
                view = await context.new_page()
                await view.goto(f"{base}&vsa={number}", wait_until="domcontentloaded", timeout=15000)
                try:
                    await view.wait_for_selector(wait, timeout=6000, state="attached")
                except Late:
                    return []  # this picture has none
                return await view.evaluate(script)

            pages, similar = await asyncio.gather(
                tab(3, ".vs-erlink", """() => [...document.querySelectorAll('.vs-erlink')].slice(0, 30).map(a => ({href: a.href,
                    title: a.querySelector('.vs-et')?.textContent, facts: a.querySelector('.vs-eod')?.textContent}))"""),
                tab(2, ".iacf_dm", """() => [...document.querySelectorAll('.iacf_dm')].slice(0, 30).map(a => ({href: a.href,
                    title: a.parentElement.querySelector('.iacf_tt')?.textContent}))"""))
            return guess, _listed(pages, PAGES), _listed(similar, SIMILAR)
        finally:
            await chrome.close()


def find(image, number=1, cancel=None):
    """What Bing knows about one JPEG, given as base64."""
    return report(number, *browser.run(lambda: _look(image), cancel, 45, "Bing couldn't be read. Try again later."))
