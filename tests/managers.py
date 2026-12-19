"""Run on a temporary profile with Chromium and Playwright installed."""
import tempfile
from playwright.sync_api import sync_playwright
from core.server import App


def check(page,url):
    errors=[]
    page.on("pageerror",lambda error: errors.append(str(error)))
    page.set_default_timeout(5000)
    page.goto(url)
    page.click("#settingsbtn")
    page.click('[data-id=skills]')
    page.click('[data-manage=import]')
    page.set_input_files('#manager-import',dict(name="SKILL.md",mimeType="text/plain",
                        buffer=b"---\nname: proof\ndescription: Proofs\n---\nWrite a proof."))
    page.check('#extension-form [name=enabled]')
    page.click('#extension-form .hot')
    page.get_by_text('@proof',exact=True).wait_for()
    page.click('[data-id=addons]')
    page.uncheck('[data-builtin=hold]')
    assert not page.locator('[data-hold=toggle]').is_visible()
    page.click('[data-manage=new]')
    page.fill('#extension-form [name=name]','improve')
    page.fill('#extension-form [name=body]','Improve {{draft}}')
    page.click('#extension-form .hot')
    page.get_by_text('improve',exact=True).wait_for()
    page.click('[data-id=memory]')
    page.fill('#memory-value','My sample fact')
    page.click('#memory-save')
    page.click('[data-flag=muted]')
    page.get_by_text('Unmute',exact=True).wait_for()
    page.fill('#memory-search','other')
    assert not page.locator('.memory-entry').is_visible()
    page.click("dialog [data-act=close]")
    page.fill('#composer','text')
    page.click('[data-manage=tools]')
    page.locator('dialog [data-tool-index]').filter(has_text='improve').click()
    assert page.input_value('#composer')=='Improve text'
    page.click('[data-manage=tools]')
    page.locator('dialog [data-tool-index]').filter(has_text='@proof').click()
    assert page.input_value('#composer')=='@proof Improve text'
    assert not errors,errors


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        app=App(tmp,0)
        profile=app.store.save_profile(dict(name="Test",kind="openai",model="mock",base_url="http://localhost:8091/v1"))
        cid=app.store.create_chat("Example",profile_id=profile["id"])["id"]
        app.start()
        try:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",chromium_sandbox=True)
            check(browser.new_page(),f"http://localhost:{app.port}/#/chat/{cid}/transcript")
            print("Managers passed")
            browser.close()
        finally:
            app.shutdown()
