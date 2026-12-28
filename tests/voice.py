"""End-to-end Chromium microphone test with synthetic input and a fake model."""
import tempfile
import wave
import io
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
from core import voice,providers
from core.server import App


def generate(*args,**kwargs):
    yield 'text','Here is a story. '
    time.sleep(.5)
    yield 'text','Once a fox went home.'


def check():
    providers.stream_chat=generate
    voices=Path.home()/'automata/.data/voices'
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        (Path(tmp)/'voices').symlink_to(voices)
        audio=voice.synthesize(tmp,'ryan','Tell me a short story.',.9)
        mic=Path(tmp)/'mic.wav'
        with wave.open(io.BytesIO(audio)) as src,wave.open(str(mic),'wb') as out:
            out.setparams(src.getparams())
            gap=b'\0\0'*src.getframerate()
            out.writeframes(gap+src.readframes(src.getnframes())+gap*25)
        app=App(tmp,0)
        profile=app.store.save_profile(dict(name="Voice test",kind="openai",model="mock",base_url="http://localhost:8091/v1"))
        app.store.set_setting("auto_summary",False)
        cid=app.store.create_chat("Example",profile_id=profile["id"])["id"]
        app.start()
        try:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",chromium_sandbox=True,args=[
                '--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream',
                '--use-file-for-fake-audio-capture='+str(mic)+'%noloop','--mute-audio'])
            page=browser.new_page()
            page.set_default_timeout(13000)
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("response",lambda r:print(r.url.split('/')[-1],r.status) if 'speak' in r.url or 'transcribe' in r.url else None)
            page.goto(f"http://localhost:{app.port}/#/chat/{cid}/transcript")
            page.click('[data-voice=chat]')
            def phase(s):
                page.locator('#voice-strip').get_by_text(s,exact=True).wait_for()
            phase('Listening')
            phase('Speaking')
            phase('Listening')
            page.click('[data-voice=mute]')
            phase('Muted')
            page.click('[data-voice=end]')
            page.click('[data-voice=read]')
            phase('Speaking')
            page.click('[data-voice=pause]')
            phase('Paused')
            page.click('[data-voice=pause]')
            phase('Speaking')
            page.click('[data-voice=end]')
            page.click('[data-voice=chat]')
            phase('Speaking')
            page.click('[data-voice=interrupt]')
            phase('Listening')
            page.click('[data-voice=end]')
            page.click('#settingsbtn')
            page.click('[data-id=voice]')
            page.select_option('[data-speech=name]',index=0)  # the best one installed
            page.click('[data-voice=preview]')
            phase('Speaking')
            page.click('[data-voice=end]')
            assert not errors,errors
            print('Voice passed',app.store.messages(cid)[0]['content'])
            browser.close()
        except Exception:
            print(errors,page.locator('body').inner_text()[-500:])
            raise
        finally:
            app.shutdown()

if __name__=='__main__':
    check()
