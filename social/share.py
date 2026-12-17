"""Opt-in social delivery. Never automatically repeat an ambiguous delivery."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit, urlencode, quote
from urllib.request import build_opener, HTTPRedirectHandler, Request

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Unexpected redirect')

def api(url, token, body=None, method=None, version=None):
    headers={'Authorization':'Bearer '+token}
    if version:
        headers.update({'Linkedin-Version':version,'X-Restli-Protocol-Version':'2.0.0'})
    if isinstance(body,dict):
        body=json.dumps(body).encode()
        headers['Content-Type']='application/json'
    elif isinstance(body,bytes):
        headers['Content-Type']=('application/pdf' if method=='PUT' else 'application/x-www-form-urlencoded')
    req=Request(url,data=body,headers=headers,method=method)
    with build_opener(NoRedirect()).open(req, timeout=60) as response:
        payload=response.read()
        if response.headers.get('x-restli-id'):
            return {'id':response.headers['x-restli-id']}
        if method=='PUT' or not payload:
            return {}
        return json.loads(payload)

def instagram(folder,urls):
    token=os.environ['IG_ACCESS_TOKEN']
    root='https://graph.instagram.com/v27.0/'
    account=api(root+'me?fields=user_id,username',token)
    if str(account['user_id']) != os.environ['IG_USER_ID']:
        raise ValueError('Instagram account mismatch')
    dest=root+str(account['user_id'])+'/'
    def post(path,**values):
        return api(dest+path,token,urlencode(values).encode())['id']
    def wait(item):
        for _ in range(12):
            state=api(root+str(item)+'?fields=status_code',token)['status_code']
            if state=='FINISHED':
                return
            if state in ('ERROR','EXPIRED'):
                raise ValueError('Media unavailable')
            time.sleep(5)
        raise TimeoutError()
    alt=json.loads((folder/'alt.json').read_text())
    children=[post('media',image_url=url,is_carousel_item='true',alt_text=text[:900])
              for url,text in zip(urls,alt)]
    for item in children:
        wait(item)
    parent=post('media',media_type='CAROUSEL',children=','.join(map(str,children)),
                caption=(folder/'instagram.txt').read_text())
    wait(parent)
    return post('media_publish',creation_id=parent)

def linkedin(folder,headline):
    owner=os.environ['LI_AUTHOR']
    if not re.fullmatch(r'urn:li:(person|organization):[a-zA-Z0-9_-]+',owner):
        raise ValueError('Invalid author')
    token=os.environ['LI_ACCESS_TOKEN']
    version=os.getenv('LI_VERSION') or '202609'
    root='https://api.linkedin.com/rest/'
    upload=api(root+'documents?action=initializeUpload',token,
               {'initializeUploadRequest':{'owner':owner}},version=version)['value']
    target=urlsplit(upload['uploadUrl'])
    if target.scheme!='https' or target.netloc not in ('www.linkedin.com','api.linkedin.com'):
        raise ValueError('Unexpected LinkedIn upload destination')
    api(upload['uploadUrl'],token,(folder/'LinkedIn.pdf').read_bytes(),method='PUT')
    urn=upload['document']
    for _ in range(12):
        state=api(root+'documents/'+quote(urn,safe=''),token,version=version)['status']
        if state=='AVAILABLE':
            break
        if state not in ('WAITING_UPLOAD','PROCESSING'):
            raise ValueError('Document unavailable')
        time.sleep(5)
    else:
        raise TimeoutError()
    text=(folder/'linkedin.txt').read_text()
    text=re.sub(r'([\\|{}@\[\]()<>#*_~])', r'\\\1',text)
    return api(root+'posts',token,{'author':owner,'commentary':text,'visibility':'PUBLIC',
        'distribution':{'feedDistribution':'MAIN_FEED','targetEntities':[],'thirdPartyDistributionChannels':[]},
        'content':{'media':{'id':urn,'title':headline[:100]}},
        'lifecycleState':'PUBLISHED','isReshareDisabledByAuthor':False},version=version)['id']

# This separate public branch contains only the latest set of posting markers
# and JPEG assets in its working tree. Older revisions remain in Git history.
REF='refs/heads/fg-social-media'
def git(*args,data=None):
    return subprocess.check_output(['git',*args],input=data).decode().strip()

def read_ledger():
    current=git('ls-remote','--heads','origin',REF)
    parent=current.split()[0] if current else ''
    ledger={}
    if parent:
        git('fetch','-q','--depth=1','origin',REF)
        if git('rev-parse','FETCH_HEAD')!=parent:
            raise RuntimeError('Conflicting publication')
        ledger=json.loads(git('show',parent+':ledger.json'))
    if not isinstance(ledger,dict):
        raise ValueError('Malformed social ledger')
    return parent,ledger

def record_batch(keys,network,status,folder=None,profile=None):
    # A briefing is one post. Claim the slot and every source in one fast-forward.
    parent,ledger=read_ledger()
    names=[network+'-'+key for key in keys]
    if status=='reserved' and any(item in ledger for item in names):
        print('Already reserved or published:',names[0])
        return None
    if status!='reserved' and any(ledger.get(item)!='reserved' for item in names):
        raise RuntimeError('Missing reservation')
    for item in names:
        ledger[item]=status
    if profile and status.startswith('sent '):
        ledger.setdefault('_profiles', {})[network] = profile
    entries=[]
    def add(name,data):
        blob=git('hash-object','-w','--stdin',data=data)
        entries.append('100644 blob '+blob+'\t'+name+'\n')
    add('ledger.json',json.dumps(ledger,sort_keys=True,indent=2).encode())
    if folder is not None and network=='instagram' and status=='reserved':
        for i in range(1,4):
            add(str(i)+'.jpg',(folder/f'Instagram-{i}.jpg').read_bytes())
    tree=git('mktree',data=''.join(entries).encode())
    args=['-p',parent] if parent else []
    rev=git('-c','user.name=FG News','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
            'commit-tree',tree,*args,'-m','Social delivery '+names[0])
    git('push','origin',rev+':'+REF)
    return rev

def record(key,network,status,folder):
    return record_batch([key],network,status,folder)

def main():
    mode=os.getenv('FG_SOCIAL_MODE')
    action=os.getenv('ACTION')
    if not ((action=='publish' and mode in ('review','live')) or (action=='new' and mode=='live')):
        raise SystemExit('Publishing is off')
    if os.getenv('GITHUB_REF')!='refs/heads/main':
        raise SystemExit('Use main')
    selected=os.environ['FG_CHANNELS']
    if selected not in ('instagram','linkedin','both'):
        raise SystemExit('Select instagram, linkedin or both')
    failures=0
    for path in sorted(Path('drafts').glob('*/brief.json')):
        folder=path.parent
        story=json.loads(path.read_text())
        key=hashlib.sha256(story['url'].rstrip('/').encode()).hexdigest()[:24]
        if key!=folder.name:
            raise ValueError('Unexpected story folder')
        for network in ('instagram','linkedin'):
            if selected not in (network,'both'):
                continue
            required=('IG_USER_ID','IG_ACCESS_TOKEN') if network=='instagram' else ('LI_ACCESS_TOKEN','LI_AUTHOR')
            if not all(os.getenv(k) for k in required):
                raise SystemExit('Missing configuration for '+network)
            try:
                rev=record(key,network,'reserved',folder)
                if rev is None:
                    continue
                if network=='instagram':
                    base='https://raw.githubusercontent.com/'+os.environ['GITHUB_REPOSITORY']+'/'+rev+'/'
                    post=instagram(folder,[base+str(i)+'.jpg' for i in range(1,4)])
                else:
                    post=linkedin(folder,story['headline'])
                record(key,network,'published '+str(post),folder)
                print('Confirmed',network,key)
            except Exception as exc:
                failures+=1
                print('::warning::Check account and ledger before retrying',network,key,type(exc).__name__,getattr(exc,'code',''))
    if failures:
        raise SystemExit('At least one delivery is unconfirmed. Verify before retrying.')

if __name__=='__main__':
    main()
