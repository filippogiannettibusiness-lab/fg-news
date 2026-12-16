"""Optional local ID lookup. Never print or store tokens."""
from getpass import getpass
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

class SameService(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Redirect')

def main():
    which=input('Scrivi ig per Instagram o li per il profilo LinkedIn: ').strip()
    if which not in ('ig','li'):
        raise SystemExit('Scegli ig oppure li.')
    url=('https://graph.instagram.com/v27.0/me?fields=user_id,username'
         if which=='ig' else 'https://api.linkedin.com/v2/userinfo')
    token=getpass('Incolla il token. Rimane nascosto, poi premi Invio: ').strip()
    req=Request(url,headers={'Authorization':'Bearer '+token})
    try:
        with build_opener(SameService()).open(req,timeout=20) as res:
            data=json.load(res)
        if which=='ig':
            print('Instagram @'+data['username'], 'IG_USER_ID =', data['user_id'])
        else:
            print('LI_AUTHOR = urn:li:person:'+data['sub'])
    except (HTTPError,URLError,KeyError,ValueError,TimeoutError):
        raise SystemExit('Controlla token, scadenza, permessi e connessione.')

if __name__=='__main__':
    main()
