"""Ephemeral Chromium renderer. Only the existing pinned HTTPS reader talks to sites."""
import asyncio
import threading
from urllib.parse import urljoin, urlsplit

from .chromium import executable
from . import workspace

_slots = threading.BoundedSemaphore(2)


def resource(url):
    for _ in range(workspace.MAX_REDIRECTS + 1):
        host, address = workspace._public(url)
        status, headers, body, cut = workspace._hop(url, host, address)
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            url = urljoin(url, headers["location"])
            continue
        if status < 200 or status >= 300:
            raise ValueError(workspace._refusal(status, headers, host))
        if cut:
            raise ValueError("Browser resource exceeds the page size limit.")
        return url, status, {k:v for k,v in headers.items() if k in (
            "content-type", "access-control-allow-origin", "content-security-policy",
            "x-content-type-options", "cross-origin-resource-policy")}, body
    raise ValueError("Too many browser redirects.")


async def _render(req, cancel):
    from playwright.async_api import async_playwright, Error
    initial = await asyncio.to_thread(resource, req["arg"])
    url, _, headers, _ = initial
    if "application/pdf" in headers.get("content-type","") or initial[3].startswith(b"%PDF"):
        raise ValueError("Use the web reader for PDF files.")
    slots = asyncio.Semaphore(6)
    remaining, allowance = 64, 20_000_000
    async with async_playwright() as engine:
        binary = executable()
        browser = await engine.chromium.launch(executable_path=binary, chromium_sandbox=True,
            args=["--disable-gpu","--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND",
                  "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
        try:
            context = await browser.new_context(service_workers="block", accept_downloads=False,
                                                offline=True, viewport={"width":1280,"height":900})
            page = await context.new_page()
            page.set_default_timeout(3500)
            first = True

            async def intercept(route):
                nonlocal first, remaining, allowance
                r = route.request
                try:
                    if (r.method!="GET" or r.resource_type not in ("document","script","stylesheet","xhr","fetch")
                            or r.frame != page.main_frame or remaining<=0 or allowance<=0):
                        return await route.abort()
                    remaining -= 1
                    if first and r.is_navigation_request():
                        first = False
                        response = initial
                    else:
                        async with slots:
                            if allowance<=0 or (cancel and cancel.is_set()):
                                return await route.abort()
                            response = await asyncio.to_thread(resource,r.url)
                    target, status, fields, body = response
                    allowance -= len(body)
                    if allowance < 0 or urlsplit(target).netloc != urlsplit(r.url).netloc:
                        return await route.abort()
                    await route.fulfill(status=status,headers=fields,body=body)
                except (OSError,ValueError,Error):
                    if not page.is_closed():
                        await route.abort()

            await context.route("**/*",intercept)
            await context.route_web_socket("**/*",lambda ws: ws.close())
            await page.goto(url,wait_until="domcontentloaded",timeout=15000)
            await page.wait_for_timeout(700)
            if len((await page.locator("body").inner_text()).strip()) < 100:
                await page.wait_for_timeout(1000)
            if req.get("click"):
                button = page.get_by_role("button",name=req["click"],exact=True)
                if not await button.count():
                    button = page.get_by_role("tab",name=req["click"],exact=True)
                if await button.count()!=1:
                    raise ValueError("No unique button or tab with that exact label.")
                await button.click()
                await page.wait_for_timeout(500)
            for _ in range(2):
                await page.mouse.wheel(0,800)
                await page.wait_for_timeout(250)
            await asyncio.to_thread(workspace._public,page.url)
            title = (await page.title()).strip()[:250]
            text = await page.locator("body").inner_text()
            if workspace.BOT_PAGE.search(title) or workspace.BOT_PAGE.search(text[:600]):
                raise ValueError("This page requires a browser verification check.")
            if not text.strip():
                raise ValueError("No visible page text after rendering.")
            controls = await page.locator('button:visible,[role=tab]:visible,[role=button]:visible').evaluate_all(
                """els => els.slice(0,24).map(e=>(e.ariaLabel||e.innerText||'').trim().slice(0,70)).filter(Boolean)""")
            links = await page.locator('a[href]:visible').evaluate_all(
                """els => els.filter(e=>e.protocol==='https:' && e.innerText.trim()).slice(0,24)
                .map(e=>e.innerText.trim().slice(0,90)+' — '+e.href.slice(0,400))""")
            if links:
                text += "\n\nLinks\n"+"\n".join(links)
            body, notes = workspace.excerpt(text[:500000],page.url,req.get("part"),req.get("find"),tool="browser")
            if controls:
                notes.append("Buttons and tabs: "+" | ".join(controls))
            return "\n".join([page.url,title,"(Rendered with Chromium)",*notes,"",body])
        finally:
            await browser.close()


async def _bounded(job,cancel,seconds):
    task = asyncio.create_task(job())
    try:
        for _ in range(seconds*4):
            if cancel and cancel.is_set():
                raise ValueError("Browser stopped.")
            if (await asyncio.wait([task],timeout=.25))[0]:
                return task.result()
        raise ValueError(f"Browser timed out after {seconds} seconds.")
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)


def read(req,cancel=None):
    return run(lambda: _render(req,cancel), cancel, 30,
               "Chromium could not render this page. Check the browser installation or try the web reader.")


def run(job,cancel,seconds,trouble):
    """Finish one browser job (a function giving a coroutine), within the time limit and the shared slots."""
    if not _slots.acquire(timeout=3):
        raise ValueError("Browser busy. Retry shortly.")
    try:
        from playwright.async_api import Error
        try:
            return asyncio.run(_bounded(job,cancel,seconds))
        except Error as exc:
            raise ValueError(trouble) from exc
    except ImportError:
        raise ValueError("Install Playwright and Chromium on the Automata PC to use the browser.") from None
    finally:
        _slots.release()
