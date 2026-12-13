"""Read four official endpoints and report aggregate results. No writes or publishing."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

COUNCIL='https://www.consilium.europa.eu/en/rss/pressreleases.ashx'
FED='https://www.federalreserve.gov/feeds/press_all.xml'
CELLAR='https://publications.europa.eu/webapi/rdf/sparql'
XSD='http://www.w3.org/2001/XMLSchema#'
AUTH='http://publications.europa.eu/resource/authority/'
TRADE=r'COMMISSION IMPLEMENTING REGULATION [(]EU[)] ([0-9]{4}/[0-9]+|…/[.][.][.]) on the granting of unlimited duty-free access to the Union for ([0-9]{4}) to certain goods originating in Norway resulting from the processing of agricultural products covered by Regulation [(]EU[)] No 510/2014 of the European Parliament and of the Council'

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Redirect refused')

def get(url,accept,limit):
    with build_opener(NoRedirect()).open(Request(url,headers={
        'Accept':accept,'User-Agent':'FG News read-only institutional evidence check'}),timeout=20) as response:
        if response.status!=200 or response.headers.get_content_type() not in accept.split(', '):
            raise ValueError('Unexpected response type or status')
        data=response.read(limit+1)
    if not data or len(data)>limit:raise ValueError('Empty or oversized response')
    return data

def rss(url,host,now,fetch):
    raw=fetch(url,'application/rss+xml, application/xml, text/xml',262144)
    if re.search(br'<!DOCTYPE|<!ENTITY',raw,re.I):raise ValueError('Unsafe XML constructs')
    root=ET.fromstring(raw)
    if root.tag!='rss':raise ValueError('Expected RSS document')
    channel=root.find('channel')
    if channel is None or not (channel.findtext('title') or '').strip():
        raise ValueError('RSS channel missing')
    rows=channel.findall('item')
    if not 1<=len(rows)<=80:raise ValueError('RSS item count outside bounds')
    recent=set()
    for row in rows:
        url=(row.findtext('link') or '').strip()
        target=urlsplit(url)
        if target.scheme!='https' or target.netloc!=host:raise ValueError('RSS item outside official host')
        title=(row.findtext('title') or '').strip()
        value=row.findtext('pubDate')
        stamp=parsedate_to_datetime(value) if value else datetime.fromisoformat(row.findtext('{http://www.w3.org/2005/Atom}updated') or '')
        if not title or stamp.tzinfo is None:raise ValueError('Missing announcement title or timezone')
        if timedelta(0)<=now-stamp<=timedelta(hours=48):recent.add(url)
    return len(recent)

def query(today,trade):
    series='L' if trade else 'C'
    selector=('FILTER(CONTAINS(STR(?eli), "/reg_impl/") && CONTAINS(STR(?title), "goods originating in Norway"))'
              if trade else f'?work c:work_has_resource-type <{AUTH}resource-type/NOTICE> . FILTER(REGEX(STR(?title), "^Public holidays [0-9]{{4}}$"))')
    sparql=f"""PREFIX c: <http://publications.europa.eu/ontology/cdm#>
SELECT DISTINCT ?id ?eli ?published ?title WHERE {{
 ?work a c:official-journal-act ;
       c:official-journal-act_part_of_collection_document <{AUTH}document-collection/OJ-{series}> ;
       c:work_created_by_agent <{AUTH}corporate-body/COM> ;
       c:official-journal-act_date_publication ?published ;
       c:resource_legal_id_celex ?id ; c:resource_legal_eli ?eli ; c:work_title ?title .
 FILTER(STR(?published) >= "{today-timedelta(days=3)}" && STR(?published) <= "{today}")
 FILTER(LANG(?title) = "en")
 {selector}
}} ORDER BY ?published ?id ?eli ?title LIMIT 21"""
    return CELLAR+'?'+urlencode({'query':sparql})

def publication_records(today,trade,fetch):
    raw=fetch(query(today,trade),'application/sparql-results+json',131072)
    result=json.loads(raw)
    fields={'id','eli','published','title'}
    rows=result['results']['bindings']
    if set(result['head']['vars'])!=fields or not isinstance(rows,list) or len(rows)>20:
        raise ValueError('Unexpected CELLAR metadata fields')
    identities={}
    for row in rows:
        if set(row)!=fields:raise ValueError('Incomplete publication metadata')
        pub=row['published']
        title=row['title']
        identifier=row['id']['value']
        eli=row['eli']
        day=date.fromisoformat(pub['value'])
        if pub.get('datatype')!=XSD+'date' or eli.get('datatype')!=XSD+'anyURI' or title.get('xml:lang')!='en' or not timedelta(0)<=today-day<=timedelta(days=3):
            raise ValueError('Unverified publication date, language or ELI')
        if trade:
            match=re.fullmatch(r'3([0-9]{4})R([0-9]{4,6})',identifier)
            rule=re.fullmatch(TRADE,title['value'],re.I)
            if not match or not rule:raise ValueError('Outside confirmed trade publication class')
            number=f'{match[1]}/{int(match[2])}'
            if rule[1] not in ('…/...',number) or int(rule[2]) not in (day.year,day.year+1):
                raise ValueError('Trade title and identifier mismatch')
            path=f'reg_impl/{number}/oj'
        else:
            match=re.fullmatch(r'C/([0-9]{4})/([0-9]{1,6})',identifier)
            rule=re.fullmatch(r'Public holidays ([0-9]{4})',title['value'])
            if not match or not rule or int(rule[1]) not in (day.year,day.year+1):
                raise ValueError('Outside confirmed holiday publication class')
            path=f'C/{match[1]}/{int(match[2])}/oj'
        if int(match[1])!=day.year or eli['value']!='http://data.europa.eu/eli/'+path:
            raise ValueError('Official identifier conflicts with publication record')
        fact=(day,eli['value'],title['value'])
        if identifier in identities and identities[identifier]!=fact:
            raise ValueError('Conflicting records for a publication')
        identities[identifier]=fact
    return identities

def publications(today,trade,fetch):
    return len(publication_records(today,trade,fetch))

def run(now,fetch=get,emit=print):
    checks=(
        ('Council announcements','discovered',lambda:rss(COUNCIL,'www.consilium.europa.eu',now,fetch)),
        ('Federal Reserve announcements','discovered',lambda:rss(FED,'www.federalreserve.gov',now,fetch)),
        ('Official Journal holiday notices','eligible',lambda:publications(now.date(),False,fetch)),
        ('Official Journal trade publications','eligible',lambda:publications(now.date(),True,fetch)),
    )
    def checked(spec):
        label,kind,action=spec
        try:return {'source':label,'status':'ok',kind:action()}
        except (OSError,ValueError,ET.ParseError,KeyError,TypeError,AttributeError,OverflowError) as error:
            return {'source':label,'status':'held','failure_class':type(error).__name__}
    with ThreadPoolExecutor(max_workers=4) as workers:
        results=list(workers.map(checked,checks))
    for result in results:emit(json.dumps(result,sort_keys=True))
    held=sum(row['status']=='held' for row in results)
    emit(json.dumps({'outcome':'held' if held else 'ok','held_sources':held,
                     'checks':len(results),'publication':'disabled'}))
    return 2 if held else 0

if __name__=='__main__':raise SystemExit(run(datetime.now(timezone.utc)))
