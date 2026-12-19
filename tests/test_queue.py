import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from core import providers, server


class Queue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = server.App(tmp.name,0)
        store = self.app.store
        self.addCleanup(store.db.close)
        p = store.save_profile(dict(kind='openai',name='Test',model='demo',base_url='http://localhost:8080/v1'))
        self.cid = store.create_chat(profile_id=p['id'])['id']
        store.set_setting('auto_summary',False)
        store.set_setting('answer_quality','fast')
        self.started = threading.Event()
        def provider(profile, system, history, cancel, options):
            text = history[-1]['content']
            if text == 'first':
                yield 'thinking', 'wait'
                self.started.set()
                cancel.wait(4)
            else:
                yield 'text', 'reply '+text
        mock = patch.object(providers,'stream_chat',side_effect=provider)
        mock.start()
        self.addCleanup(mock.stop)
        self.gen = self.app.begin_reply(self.cid,'first',local=True)
        self.assertTrue(self.started.wait(3))

    def add(self, text, interrupt=False):
        args = dict(content=text,local=True,files=[],images=[],use_lab=False,use_swarm=None)
        self.app.enqueue(self.cid,args,interrupt)

    def wait(self):
        deadline = time.monotonic()+4
        while time.monotonic()<deadline:
            with self.app.lock:
                gen = self.app.generations.get(self.cid)
            if not gen:
                return
            gen.thread.join(.1)
        self.fail('Timed out waiting for generation')

    def test_interrupt_during_thinking(self):
        self.add('second')
        self.add('third')
        self.assertFalse(self.app.queued(self.cid, False))
        self.add('urgent', True)
        self.wait()
        msgs=self.app.store.messages(self.cid)
        self.assertEqual(msgs[1]['status'],'stopped')
        self.assertEqual([m['content'] for m in msgs[::2]],['first','urgent','second','third'])
        self.assertFalse(self.app.queued(self.cid,True))

    def test_stop_holds_queue_and_route_change_blocks_delivery(self):
        self.add('second')
        self.gen.cancel.set()
        self.wait()
        self.assertEqual(len(self.app.store.messages(self.cid)),2)
        self.app.store.update_chat(self.cid, model='other')
        with self.app.lock:
            self.app.advance(self.cid)
        self.assertIn('Model changed',self.app.queued(self.cid,True)[0]['error'])
