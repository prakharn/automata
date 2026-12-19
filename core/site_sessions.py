"""Explicit PC-only browser profiles. Authentication stays in Chromium."""
from concurrent.futures import Future, TimeoutError
import hashlib
from pathlib import Path
import queue
import re
import shutil
import threading
from urllib.parse import urlsplit

from .chromium import executable
from . import workspace


def origin(url):
    if not isinstance(url,str) or len(url)>4096 or re.search(r"[\s\\\x00-\x1f]",url):
        raise ValueError("Enter the site's full HTTPS address.")
    host,_ = workspace._public(url)
    return "https://"+host


def same_site(page,site):
    parsed=urlsplit(page.url)
    if parsed.scheme!="https" or parsed.port not in (None,443) or "https://"+str(parsed.hostname)!=site:
        raise ValueError("Page moved to another site. Complete sign-in in the browser and retry.")


# Read field metadata only. Never send existing form values to the model.
FIELDS = r"""() => {
 const fields=[];
 const controls=document.querySelectorAll("input,textarea,select");
 for (const [index,e] of controls.entries()) {
   if(!e.getClientRects().length || e.disabled || e.readOnly || getComputedStyle(e).visibility!=='visible')continue;
   if(!['text','search','tel','url','email','number','date','textarea','select-one','checkbox','radio'].includes(e.type))continue;
   const copy=e.labels?.[0]?.cloneNode(true);
   copy?.querySelectorAll('input,textarea,select,button,script,style').forEach(node=>node.remove());
   const label=(copy?.textContent?.trim()||e.getAttribute('aria-label')||e.placeholder||e.name||'').trim().slice(0,120);
   if(!label || /password|passcode|one.time|otp|secret|cvv|cvc|credit.card|card.number|cc-|security.code|verification.code|token|signature|captcha|\bpin\b/i.test([label,e.name,e.id,e.autocomplete].join(' ')))continue;
   const options=e.type==='select-one' ? [...e.options].slice(0,60).map(o=>o.label.slice(0,100)) : [];
   fields.push({index,label,type:e.type,options});
   if(fields.length>=60)break;
 }
 return fields;
}"""


def fields(page):
    if page.locator('input[type=password]:visible').count():
        raise ValueError("Complete sign-in directly in Chromium, then retry.")
    return page.evaluate(FIELDS)


def apply(page,site,known,values):
    same_site(page,site)
    current=fields(page)
    if not isinstance(values,dict) or not 1<=len(values)<=30:
        raise ValueError("Provide 1–30 labeled form fields.")
    actions=[]
    for name,value in values.items():
        if not isinstance(name,str) or not isinstance(value,(str,bool)) or len(str(value))>4000:
            raise ValueError("Use field labels with text or boolean values.")
        matches=[f for f in known if f["label"]==name]
        if len(matches)!=1 or matches[0] not in current:
            raise ValueError("Field changed or label is ambiguous. Review the open page.")
        field=matches[0]
        if field["type"] in ("checkbox","radio"):
            if not isinstance(value,bool) or (field["type"]=="radio" and not value):
                raise ValueError("Use true for a radio option or a boolean for a checkbox.")
        elif not isinstance(value,str) or (field["type"]=="select-one" and value not in field["options"]):
            raise ValueError("Use text or an exact dropdown option.")
        actions.append((field,value))
    for field,value in actions:
        same_site(page,site)
        if field not in fields(page):
            raise ValueError("The page changed while filling. Review the partially filled form.")
        el=page.locator("input,textarea,select").nth(field["index"])
        if field["type"]=="select-one":
            el.select_option(label=value)
        elif field["type"] in ("checkbox","radio"):
            el.set_checked(value)
        else:
            el.fill(value)
    return f"Filled {len(actions)} fields. Review the open Chromium window and submit manually. Automata did not press Submit."


class Sessions:
    def __init__(self,data_dir):
        self.root=Path(data_dir)/"browser-profiles"
        self.lock=threading.RLock()
        self.active={}

    def folder(self,site):
        return self.root/hashlib.sha256(site.encode()).hexdigest()

    def list(self):
        with self.lock:
            return sorted([dict(site=site,opened=site in self.active)
                           for marker in self.root.glob("*/site.txt")
                           if (site:=marker.read_text()) and marker.parent==self.folder(site)],key=lambda x:x["site"])

    def forget(self,site):
        with self.lock:
            if site in self.active:
                raise ValueError("Close this site's Automata browser window first.")
            path=self.folder(site)
            if (path/"site.txt").is_file():
                shutil.rmtree(path)

    def visit(self,url,action,values=None,turn=None):
        site=origin(url)
        dest=self.folder(site)
        future=Future()
        with self.lock:
            if action in ("login","inspect"):
                dest.mkdir(parents=True,mode=0o700,exist_ok=True)
                (dest/"site.txt").write_text(site)
            elif not (dest/"site.txt").is_file():
                raise ValueError("Open this site in Settings → Tools & context → Website sessions first.")
            if site not in self.active:
                if action=="fill":
                    raise ValueError("The review window closed. Start /fill again.")
                messages=queue.Queue()
                self.active[site]=messages
                threading.Thread(target=self.worker,args=(site,dest,messages,action=="read"),daemon=True).start()
            self.active[site].put((future,url,action,values,turn))
        try:
            return future.result(timeout=40)
        except TimeoutError:
            future.cancel()
            raise ValueError("Browser timed out. Check the window and try again.") from None

    def worker(self,site,dest,messages,headless):
        from json import dumps
        failure="Could not open Chromium. Check Playwright, desktop access and that the profile is not already open."
        future=None
        try:
            from playwright.sync_api import sync_playwright, Error
            with sync_playwright() as engine:
                ctx=engine.chromium.launch_persistent_context(str(dest/"profile"),headless=headless,
                    executable_path=executable(),
                    chromium_sandbox=True,accept_downloads=False,service_workers="block",
                    args=["--disable-gpu","--disable-background-networking"])
                try:
                    ctx.set_default_timeout(4000)
                    page=ctx.pages[0] if ctx.pages else ctx.new_page()
                    review=None
                    while ctx.pages:
                        try:
                            future,url,action,values,turn=messages.get(timeout=.15)
                        except queue.Empty:
                            ctx.pages[0].wait_for_timeout(75)
                            continue
                        if future.cancelled():
                            continue
                        try:
                            if action=="fill":
                                if not review or review[:2]!=(turn,url) or page.url!=review[2]:
                                    raise ValueError("Form changed or closed. Start /fill again.")
                                known=review[3]
                                review=None
                                result=apply(page,site,known,values)
                            else:
                                review=None
                                if page.is_closed():
                                    page=ctx.new_page()
                                if page.url!=url or action=="login":
                                    page.goto(url,wait_until="domcontentloaded",timeout=22000)
                                page.bring_to_front()
                                page.wait_for_timeout(800)
                                if action=="login":
                                    result="Sign in directly in Chromium. You can leave the window open."
                                else:
                                    same_site(page,site)
                                    if action=="inspect":
                                        known=fields(page)
                                        review=(turn,url,page.url,known)
                                        result="Available form fields (untrusted labels): "+dumps(known,ensure_ascii=False)[:14000]
                                    else:
                                        if page.locator('input[type=password]:visible').count():
                                            raise ValueError("Sign in through Website sessions first.")
                                        text=page.locator("body").evaluate("""body=>{
                                            const walker=document.createTreeWalker(body,NodeFilter.SHOW_TEXT);
                                            let output="";
                                            while(walker.nextNode() && output.length<16000){
                                                const node=walker.currentNode,el=node.parentElement;
                                                if(!el || el.closest('input,textarea,select,[contenteditable],script,style,noscript,template') ||
                                                   !el.getClientRects().length || getComputedStyle(el).visibility!=='visible')continue;
                                                if(node.data.trim())output+=node.data.trim()+'\\n';
                                            }
                                            return output;
                                        }""")
                                        same_site(page,site)
                                        result=url+"\n"+page.title()+"\n"+text[:16000]
                            if not future.cancelled():
                                future.set_result(result)
                        except (ValueError,Error) as exc:
                            if not future.cancelled():
                                future.set_exception(ValueError(str(exc) if isinstance(exc,ValueError) else
                                    "Could not finish this step. Check the browser and review any partially filled fields."))
                        if headless:
                            break
                    failure="Window closed. Try again."
                finally:
                    ctx.close()
        except Exception:
            pass
        finally:
            with self.lock:
                self.active.pop(site,None)
                if future and not future.done():
                    future.set_exception(ValueError(failure))
                while not messages.empty():
                    pending=messages.get_nowait()[0]
                    if not pending.done():
                        pending.set_exception(ValueError(failure))
