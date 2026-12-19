import json
import unittest
from unittest.mock import patch
from core import learn, providers


class LiveDraftTests(unittest.TestCase):
    def test_live_map(self):
        snapshots = []
        profile = dict(kind="openai", model="demo", _preview=lambda *args: snapshots.append(args))
        topic = dict(name='Sets "A" {x}', prerequisites=['Logic'], evidence='Sheet 1',
                     cards=[dict(front='term', back='hidden')])
        payload = dict(topics=[topic])
        def tokens(*args):
            yield 'thinking', 'private'
            for c in json.dumps(payload)[:-2]:
                yield 'text', c
            self.assertEqual(snapshots[-1][0][0]['links'], ['Logic'])
            yield 'text', ']}'
        with patch.object(providers, '_bounded', tokens):
            result = learn.generate(profile, 'map', learn.obj(topics=learn.array(learn.TOPIC)), '')
        self.assertEqual(result, payload)
        self.assertEqual(snapshots[-1][1]['cards'], 1)
        self.assertNotIn('hidden', str(snapshots))
        self.assertNotIn('private', str(snapshots))

    def test_retry(self):
        snapshots = []
        draft = learn.DraftPreview(lambda *args: snapshots.append(args))
        draft('{"problems":[{"question":"Q","solution":"secret"}]}')
        self.assertNotIn('secret', str(snapshots))
        self.assertEqual(snapshots[-1][1]['problems'], 1)
        draft(None)
        self.assertEqual(snapshots[-1][1]['problems'], 0)
