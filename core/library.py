"""Desktop-only Google reader and local PDF processing."""
import base64
import hashlib
from html.parser import HTMLParser
import io
import zipfile
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from . import pdf

TOKEN = "https://oauth2.googleapis.com/token"
SCOPES = {"gmail":["gmail.readonly"],"drive":["drive.readonly"],
          "classroom":["classroom.courses.readonly","classroom.coursework.me.readonly",
                       "classroom.courseworkmaterials.readonly","classroom.announcements.readonly"]}
MAX = 32*1024*1024


def ident(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,300}',value):
        raise ValueError("Invalid Google item ID.")
    return value


def pack(name, raw):
    if len(raw)>MAX:
        raise ValueError("Use a file up to 32 MB.")
    return dict(name=re.sub(r'[/\\\x00-\x1f]', '_', name)[:240], data=base64.b64encode(raw).decode())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def request(url, *, form=None, token=None, binary=False):
    req=urllib.request.Request(url, data=urllib.parse.urlencode(form).encode() if form else None)
    if token:
        req.add_header('Authorization','Bearer '+token)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=35) as response:
            raw=response.read(MAX+1)
        if len(raw)>MAX:
            raise ValueError("Google response exceeds 32 MB.")
        return raw if binary else json.loads(raw)
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code==403:
            raise ValueError("Access denied. Check the enabled Google APIs, granted permissions and account policy.") from None
        raise ValueError(f"Google returned HTTP {exc.code}. Check permissions or reconnect.") from None
    except OSError:
        raise ValueError("Could not reach Google. Check the network and try again.") from None


def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip('=')


def decode(text):
    return base64.urlsafe_b64decode(text+'='*(-len(text)%4))


class MailText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.ignore=False

    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','head'):
            self.ignore=True
        if tag in ('br','div','p','li','tr'):
            self.parts.append('\n')

    def handle_endtag(self,tag):
        if tag in ('style','script','head'):
            self.ignore=False

    def handle_data(self,data):
        if not self.ignore:
            self.parts.append(data)


def mail_parts(part, attachments):
    body=part.get('body',{})
    if part.get('filename'):
        if body.get('attachmentId'):
            attachments.append(dict(title=part['filename'],id=body['attachmentId']))
        return ''
    mime=part.get('mimeType')
    if mime in ('text/plain','text/html'):
        text=decode(body.get('data','')).decode('utf8','replace')
        if mime=='text/plain':
            return text
        parser=MailText()
        parser.feed(text)
        return ''.join(parser.parts).strip()
    parts=[mail_parts(child,attachments) for child in part.get('parts',[])]
    return next(filter(None,parts),'') if mime=='multipart/alternative' else '\n'.join(filter(None,parts))


class Google:
    def __init__(self,folder):
        self.path=Path(folder)/'google-local.json'
        self.lock=threading.RLock()
        self.pending=None
        self.account=json.loads(self.path.read_text()) if self.path.is_file() else {}

    def store(self,account):
        with tempfile.NamedTemporaryFile('w',dir=self.path.parent,delete=False) as f:
            json.dump(account,f)
        os.replace(f.name,self.path)
        self.account=account

    def start(self,data,port):
        client=data.get('client',{})
        cfg=client.get('installed',{}) if isinstance(client,dict) else {}
        if not isinstance(cfg,dict) or not str(cfg.get('client_id','')).endswith('.apps.googleusercontent.com') or not cfg.get('client_secret'):
            raise ValueError("Choose a Google Desktop app OAuth client JSON file.")
        services=[s for s in SCOPES if s in data.get('services',[])]
        if not services:
            raise ValueError("Select at least one service.")
        scope=' '.join('https://www.googleapis.com/auth/'+v for s in services for v in SCOPES[s])
        verifier=secrets.token_urlsafe(48)
        state=secrets.token_urlsafe(32)
        redirect=f'http://127.0.0.1:{port}/google/callback'
        self.pending=(state,time.monotonic()+600,services,dict(client_id=cfg['client_id'],
                      client_secret=cfg['client_secret'],redirect_uri=redirect,code_verifier=verifier))
        query=dict(client_id=cfg['client_id'],redirect_uri=redirect,response_type='code',
                   state=state,scope=scope,code_challenge=b64(hashlib.sha256(verifier.encode()).digest()),
                   code_challenge_method='S256',access_type='offline',prompt='consent')
        return dict(url='https://accounts.google.com/o/oauth2/v2/auth?'+urllib.parse.urlencode(query))

    def callback(self,q):
        with self.lock:
            if not self.pending or not secrets.compare_digest(q.get('state','').encode(),self.pending[0].encode()):
                raise ValueError('Invalid connection request.')
            _,deadline,services,args=self.pending
            self.pending=None
            if time.monotonic()>deadline or not q.get('code'):
                raise ValueError('Cancelled or expired.')
            result=request(TOKEN,form=dict(args,grant_type='authorization_code',code=q['code']))
            granted=set(result.get('scope','').split())
            services=[s for s in services if all('https://www.googleapis.com/auth/'+scope in granted for scope in SCOPES[s])]
            if not services or not result.get('refresh_token'):
                raise ValueError("Missing permissions.")
            self.store(dict(client_id=args['client_id'],client_secret=args['client_secret'],
                            refresh_token=result['refresh_token'],token=result['access_token'],
                            expires=time.time()+result['expires_in'],services=services))

    def run(self,data,port):
        action=data.get('action')
        with self.lock:
            if action=='start':
                return self.start(data,port)
            if action=='disconnect':
                self.pending=None
                self.path.unlink(missing_ok=True)
                self.account={}
            a=self.account
            if action in ('status','disconnect'):
                return dict(services=a.get('services',[]),pending=bool(self.pending and self.pending[1]>time.monotonic()))
            service=data.get('service')
            if service not in a.get('services',[]):
                raise ValueError("Connect this service first.")
            if time.time()+90>=a['expires']:
                result=request(TOKEN,form=dict(client_id=a['client_id'],client_secret=a['client_secret'],
                               refresh_token=a['refresh_token'],grant_type='refresh_token'))
                self.store(dict(a,token=result['access_token'],expires=time.time()+result['expires_in']))
            token=self.account['token']
        return browse(service,action,data,token)


def browse(service,action,d,token):
    roots={'gmail':'https://gmail.googleapis.com/gmail/v1/users/me/messages',
           'drive':'https://www.googleapis.com/drive/v3/files',
           'classroom':'https://classroom.googleapis.com/v1/courses'}
    def get(path='',binary=False,**query):
        return request(roots[service]+path+'?'+urllib.parse.urlencode(query,doseq=True),token=token,binary=binary)
    query=str(d.get('q',''))[:500]
    page=str(d.get('page',''))[:4000]
    nxt=dict(pageToken=page) if page else {}
    if service=='gmail':
        def mail(mid,full=False):
            m=get('/'+ident(mid),format='full' if full else 'metadata',**({} if full else dict(metadataHeaders=['Subject','From','Date'])))
            payload=m.get('payload',{})
            h={r['name'].lower():r['value'] for r in payload.get('headers',[])}
            attachments=[]
            body=(mail_parts(payload,attachments) or m.get('snippet','')) if full else ''
            return dict(id=mid,title=h.get('subject','No subject'),detail=h.get('from','')+' · '+h.get('date',''),
                        text=body,attachments=attachments)
        if action=='attachment':
            obj=get('/'+ident(d.get('message'))+'/attachments/'+ident(d.get('id')))
            return pack(str(d.get('name') or 'attachment'),decode(obj['data']))
        if action=='read':
            return mail(d.get('id'),True)
        data=get(q=query,maxResults=8,**nxt)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(4) as pool:
            rows=list(pool.map(mail,[m['id'] for m in data.get('messages',[])]))
    elif service=='drive':
        if action=='read':
            path='/'+ident(d.get('id'))
            info=get(path,fields='name,mimeType,size',supportsAllDrives='true')
            if int(info.get('size',0))>MAX:
                raise ValueError('File exceeds 32 MB.')
            if info['mimeType'].startswith('application/vnd.google-apps.'):
                return pack(info['name']+'.pdf',get(path+'/export',True,mimeType='application/pdf'))
            return pack(info['name'],get(path,True,alt='media',supportsAllDrives='true'))
        q="trashed = false and mimeType != 'application/vnd.google-apps.folder'"
        if query:
            q+=" and name contains '"+query.replace('\\','\\\\').replace("'","\\'")+"'"
        data=get(q=q,fields='nextPageToken,files(id,name,mimeType)',pageSize=25,orderBy='modifiedTime desc',**nxt)
        rows=[dict(id=f['id'],title=f['name'],detail=f['mimeType']) for f in data.get('files',[])]
    else:
        kind=d.get('kind','courses')
        if kind not in ('courses','courseWork','courseWorkMaterials','announcements'):
            raise ValueError('Unknown Classroom section.')
        path='' if kind=='courses' else '/'+ident(d.get('course'))+'/'+kind
        data=get(path,pageSize=30,**nxt)
        rows=[]
        for item in data.get(kind,[]):
            materials=[]
            for m in item.get('materials',[]):
                f=m.get('driveFile',{}).get('driveFile',{})
                if f.get('id'):
                    materials.append(dict(id=f['id'],title=f.get('title','Drive attachment')))
            due=item.get('dueDate',{})
            rows.append(dict(id=item['id'],title=item.get('name') or item.get('title') or item.get('text','')[:100],
                             detail=(f"Due {due['day']}/{due['month']}/{due['year']}" if due else item.get('section','')),
                             text=item.get('description') or item.get('text',''),url=item.get('alternateLink',''),materials=materials))
    return dict(rows=rows,next=data.get('nextPageToken',''))


def pdf_job(d):
    op=d.get('op')
    if op=='create':
        text=d.get('text','')
        if not isinstance(text,str) or not 0<len(text.strip())<=100000:
            raise ValueError('Enter up to 100,000 characters.')
        raw,_,lost=pdf.render(text,title='Document')
        return dict(pack('document.pdf',raw),notice=f'{lost} unsupported characters.' if lost else '')
    files=d.get('files')
    if not isinstance(files,list) or not 1<=len(files)<=20:
        raise ValueError('Select 1–20 PDF files.')
    with tempfile.TemporaryDirectory() as folder:
        def run(*args):
            try:
                p=subprocess.run(args,cwd=folder,capture_output=True,timeout=60)
            except (OSError,subprocess.TimeoutExpired):
                raise ValueError('Install qpdf and Poppler, or try a smaller file.') from None
            if p.returncode:
                raise ValueError('Could not process the PDF. Check page numbers and use unlocked files.')
            return p.stdout
        pages=[]
        total=0
        for i,f in enumerate(files):
            raw=base64.b64decode(f['data'],validate=True)
            if not raw.startswith(b'%PDF-'):
                raise ValueError('Select a PDF file.')
            name=f'{i}.pdf'
            (Path(folder)/name).write_bytes(raw)
            count=int(run('qpdf','--show-npages',name))
            selection=f.get('pages','').replace(' ','') or '1-z'
            if len(selection)>500 or not re.fullmatch(r'(?:[1-9]\d{0,5}|z)(?:[-,](?:[1-9]\d{0,5}|z))*',selection):
                raise ValueError('Use page ranges such as 1-3,5 or 4-1.')
            if any(int(n)>count for n in re.findall(r'\d+',selection)):
                raise ValueError(f'File {i+1} has only {count} pages.')
            for segment in selection.split(','):
                bounds=segment.replace('z',str(count)).split('-')
                if len(bounds)>2:
                    raise ValueError('Use comma-separated page ranges.')
                total+=abs(int(bounds[-1])-int(bounds[0]))+1
            if total>3000 or (op=='split' and total>100):
                raise ValueError('Choose up to 100 pages for splitting or 3,000 for other operations.')
            pages.extend([name,selection])
        angle=d.get('angle',0)
        if angle not in (0,90,180,270):
            raise ValueError('Invalid rotation.')
        opts=[f'--rotate=+{angle}'] if angle else []
        if op=='compress':
            opts+=['--recompress-flate','--compression-level=9','--object-streams=generate']
        run('qpdf','--warning-exit-0','--empty',*opts,'--pages',*pages,'--','result.pdf')
        if op=='split':
            run('qpdf','--split-pages','result.pdf','page-%d.pdf')
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as archive:
                for page in sorted(Path(folder).glob('page-*.pdf')):
                    archive.write(page,page.name)
                    if buf.tell()>MAX:
                        raise ValueError('Split output exceeds 32 MB. Select fewer pages.')
            return pack('pages.zip',buf.getvalue())
        if op=='text':
            return pack('pages.txt',run('pdftotext','-layout','result.pdf','-'))
        if op=='image':
            run('pdftoppm','-singlefile','-scale-to','1800','-png','result.pdf','page')
            return pack('page.png',(Path(folder)/'page.png').read_bytes())
        return pack('result.pdf',(Path(folder)/'result.pdf').read_bytes())
