import bls_lane
"""Compile a gated, allowlisted public artifact from verified institutional facts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta,timezone
from html import escape
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile

from evidence import COUNCIL,FED,get,publication_records,rss
import fact_lanes

BASE=set(""".nojekyll OFL.txt README.md about.html brief-council-digital-paperwork.html brief-fed-december-rate.html brief-istat-third-quarter-employment.html brief-italy-conversion-bill.html corrections.html dm-sans.ttf edition.css europe.html evidence-check.py index.html italy.html market-clock.js market-snapshot.json markets.html methods.html privacy.html reader.css""".split())
VARS=('FG_AUTONOMOUS_RELEASE','FG_IMPRINT_CLEARED','FG_HOST_PRIVACY_CLEARED','FG_RIGHTS_CLEARED','FG_FREE_RUNNER_VERIFIED')

def allow_release(env,event):
    return event=='schedule' and all(env.get(key)=='yes' for key in VARS) and env.get('FG_RELEASE_STOP')!='yes'

def headline(key):
    return 'EU Official Journal posts a public-holiday notice' if key.startswith('C/') else 'EU journal publishes Norway agricultural trade measure'

def article(key,record):
    if key.startswith('BLS/'):
        return bls_lane.describe(key,record)
    if key.startswith(('Fed/','Istat/','ECB/')):
        return fact_lanes.describe(key,record)
    if set(record)!={'day','eli','year'}:
        raise ValueError('Invalid public record fields')
    day=date.fromisoformat(record['day'])
    year=record['year']
    if type(year) is not int or year not in (day.year,day.year+1):
        raise ValueError('Invalid reference period')
    if key.startswith('C/'):
        m=re.fullmatch(r'C/([0-9]{4})/([0-9]{1,6})',key)
        if not m:raise ValueError('Unexpected notice identifier')
        path=f'C/{m[1]}/{int(m[2])}/oj'
        body=f'The EU Official Journal published a European Commission notice listing public holidays for {year} on {day:%d %B %Y}.'
    else:
        m=re.fullmatch(r'3([0-9]{4})R([0-9]{4,6})',key)
        if not m:raise ValueError('Unexpected regulation identifier')
        number=f'{m[1]}/{int(m[2])}'
        path=f'reg_impl/{number}/oj'
        body=f'The EU Official Journal published Commission Implementing Regulation (EU) {number} on {day:%d %B %Y}. Its title concerns duty-free access in {year} for certain processed agricultural goods from Norway.'
    if int(m[1])!=day.year or record['eli']!='http://data.europa.eu/eli/'+path:
        raise ValueError('Conflicting publication date and identifier')
    return ('europe','Official Journal',headline(key),body,'https://eur-lex.europa.eu/eli/'+path+'/eng','https://eur-lex.europa.eu/content/legal-notice/legal-notice.html?locale=en','Publication metadata from the Publications Office of the European Union')

def load(path):
    if not path.exists(): return {}
    if path.is_symlink() or path.stat().st_size>32768:raise ValueError('Invalid rolling release catalog')
    catalog=json.loads(path.read_text())
    if not isinstance(catalog,dict) or len(catalog)>120:raise ValueError('Out-of-bounds catalog')
    for key,record in catalog.items():article(key,record)
    return catalog

def merge(catalog,candidates,today):
    new={}
    for key,record in candidates.items():
        if key in catalog and catalog[key]!=record:raise ValueError('Conflicting record for a previously released item')
        if key not in catalog:new[key]=record
    cutoff=today-timedelta(days=120)
    kept={k:v for k,v in {**catalog,**new}.items() if date.fromisoformat(v['day'])>=cutoff}
    if len(kept)>120:raise ValueError('Release catalog limit exceeded')
    return kept,new

def route(key):
    return 'brief-'+('fed' if key.startswith('Fed/') else 'istat' if key.startswith('Istat/') else 'ecb' if key.startswith('ECB/') else 'wire' if key.startswith('Wire/') else 'bls' if key.startswith('BLS/') else 'oj')+'-'+hashlib.sha256(key.encode()).hexdigest()[:16]+'.html'

def pair_page(shell,title,body):
    shell=re.sub(r'<title>.*?</title>',lambda _:f'<title>{escape(title)} · FG News</title>',shell,count=1)
    rendered,count=re.subn(r'<main\b[^>]*>.*?</main>',lambda _:f'<main class="shell" id="main" tabindex="-1">{body}</main>',shell,count=1,flags=re.S)
    if count!=1:raise ValueError('Missing main element in startup')
    return rendered

