import base64, tempfile, unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from core import library as lib

class Library(unittest.TestCase):
    def test_google_connection(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(lib,'request') as req:
            g=lib.Google(folder)
            result=g.run(dict(action='start',services=['gmail'],client={'installed':dict(client_id='demo.apps.googleusercontent.com',client_secret='test')}),8785)
            q=parse_qs(urlsplit(result['url']).query)
            self.assertNotIn('client_secret',q)
            self.assertEqual(q['code_challenge_method'],['S256'])
            with self.assertRaises(ValueError):
                g.callback(dict(state='bad',code='wrong'))
            req.assert_not_called()
            req.return_value=dict(access_token='access',refresh_token='refresh',expires_in=3600,scope=q['scope'][0])
            g.callback(dict(state=q['state'][0],code='test'))
            self.assertEqual(g.path.stat().st_mode & 0o777,0o600)
            self.assertEqual(lib.Google(folder).run(dict(action='status'),8785)['services'],['gmail'])
            with self.assertRaises(ValueError):
                g.run(dict(service='drive',action='list'),8785)
            g.run(dict(action='disconnect'),8785)
            self.assertFalse(g.path.exists())

    @patch.object(lib,'request')
    def test_google_read(self,req):
        req.return_value=dict(payload=dict(mimeType='text/plain',body=dict(data='SGVsbG8='), headers=[dict(name='Subject',value='Subject')]))
        self.assertEqual(lib.browse('gmail','read',dict(id='m'),'t')['text'],'Hello')
        req.return_value=dict(courseWork=[dict(id='work',title='Homework',materials=[dict(driveFile=dict(driveFile=dict(id='doc',title='Notes')))])])
        self.assertEqual(lib.browse('classroom','list',dict(course='c',kind='courseWork'),'t')['rows'][0]['materials'][0]['id'],'doc')
        req.side_effect=[dict(name='Notes',mimeType='application/vnd.google-apps.document'),b'%PDF-']
        self.assertEqual(lib.browse('drive','read',dict(id='doc'),'t')['name'],'Notes.pdf')
        self.assertIn('/export?',req.call_args.args[0])

    def test_pdf(self):
        make=lambda s:lib.pdf_job(dict(op='create',text=s))
        a,b=make('first'),make('second')
        joined=lib.pdf_job(dict(op='compress',files=[a,b]))
        text=lib.pdf_job(dict(op='text',files=[dict(joined,pages='2-1')]))
        raw=base64.b64decode(text['data'])
        self.assertLess(raw.index(b'second'),raw.index(b'first'))
        split=lib.pdf_job(dict(op='split',files=[joined]))
        with lib.zipfile.ZipFile(lib.io.BytesIO(base64.b64decode(split['data']))) as z:
            self.assertEqual(len(z.namelist()),2)
        png=lib.pdf_job(dict(op='image',files=[dict(joined,pages='1')],angle=90))
        self.assertTrue(base64.b64decode(png['data']).startswith(b'\x89PNG'))
        with self.assertRaises(ValueError):
            lib.pdf_job(dict(op='merge',files=[dict(joined,pages='3')]))
