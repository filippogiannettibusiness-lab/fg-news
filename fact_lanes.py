"""Conservative source adapters. Titles and descriptions locate stories; HTML verifies facts."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from email.utils import parsedate_to_datetime
from fractions import Fraction
from html.parser import HTMLParser
import re
import xml.etree.ElementTree as ET

XML = 'application/rss+xml, application/xml, text/xml'
FED = 'https://www.federalreserve.gov/feeds/press_monetary.xml'
ISTAT = 'https://www.istat.it/en/feed/'
FED_POLICY = 'https://www.federalreserve.gov/disclaimer.htm'
ECB = 'https://www.ecb.europa.eu/rss/press.html'
ECB_POLICY = 'https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html#copyright'
ECB_URL = r'https://www[.]ecb[.]europa[.]eu/press/pr/date/([0-9]{4})/html/ecb[.]mp([0-9]{6})~[a-f0-9]{10}[.]en[.]html'
ISTAT_POLICY = 'https://www.istat.it/en/legal-notice/'
MONTH = 'january february march april may june july august september october november december'.split()
FED_URL = r'https://www[.]federalreserve[.]gov/newsevents/pressreleases/monetary([0-9]{8})[a-z][.]htm'
ITALY_URL = r'https://www[.]istat[.]it/en/press-release/industrial-production-([a-z]+)-([0-9]{4})/'

class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = None
        self.paragraphs = []
    def handle_starttag(self, tag, attrs):
        if tag == 'p':
            self.active = []
        if tag == 'br' and self.active is not None:
            self.active.append(' ')
    def handle_endtag(self, tag):
        if tag == 'p' and self.active is not None:
            self.paragraphs.append(' '.join(''.join(self.active).split()))
            self.active = None
    def handle_data(self, value):
        if self.active is not None: self.active.append(value)

def paragraphs(raw):
    parser = Paragraphs()
    parser.feed(raw.decode('utf-8-sig',errors='strict'))
    return parser.paragraphs

def pool(url,fetch,now):
    xml = fetch(url,XML,262144)
    if re.search(br'<!DOCTYPE|<!ENTITY',xml,re.I): raise ValueError('Unsafe RSS')
    root = ET.fromstring(xml)
    rows = root.findall('./channel/item')
    if root.tag != 'rss' or not 1 <= len(rows) <= 80: raise ValueError('Unexpected RSS layout')
    for item in rows:
        try:
            stamp = parsedate_to_datetime(item.findtext('pubDate',''))
            if stamp.tzinfo is None or not timedelta(0) <= now-stamp <= timedelta(days=14):
                continue
        except ValueError:
            continue
        yield item.findtext('title','').strip(),item.findtext('link','').strip(),stamp.date()

def fed_rates(paras):
    match = [m for p in paras if (m:=re.search(
        r'\bto (?:raise |lower |maintain )?the target range for the federal funds rate (?:by (?:[0-9]+(?:/[0-9]+)?|one-half|one-quarter) percentage points? to|at) ([0-9]+(?:[.-][0-9]+(?:/[0-9]+)?)?) to ([0-9]+(?:[.-][0-9]+(?:/[0-9]+)?)?) percent\b',
        p, re.I))]
    if len(match) != 1: return None
    def normal(s):
        if '/' not in s: return Decimal(s)
        a,b=s.split('-')
        f=Fraction(b)
        return Decimal(a)+Decimal(f.numerator)/Decimal(f.denominator)
    low,high=map(normal,match[0].groups())
    if not (Decimal(0) <= low < high <= Decimal(30) and high-low==Decimal('.25')): return None
    return str(low),str(high)

def ecb_rates(paras):
    wording = r'the interest rates on the deposit facility, the main refinancing operations and the marginal lending facility (?:will remain unchanged at|will be decreased to|will be increased to|will be) ([0-9.]+)%, ([0-9.]+)% and ([0-9.]+)% respectively\b'
    matches = [m for p in paras if (m:=re.search(wording,p,re.I))]
    if len(matches) != 1: return None
    rates=matches[0].groups()
    return rates if valid_ecb(rates) else None

def valid_ecb(rates):
    if not all(re.fullmatch(r'[0-9]{1,2}[.][0-9]{1,2}',r) for r in rates):return False
    a,b,c=map(Decimal,rates)
    return 0<=a<b<c<=30 and b-a<=2 and c-b<=2

def italy_industry(paras,month,year):
    line = re.compile(r'In '+month+' '+str(year)+r' the seasonally adjusted industrial production index (increased|decreased) by ([0-9]+(?:[.][0-9]+)?)% compared with the previous month[.]',re.I)
    annual = re.compile(r'The calendar[ -]adjusted industrial production index (increased|decreased) by ([0-9]+(?:[.][0-9]+)?)% compared with '+month+' '+str(year-1)+r'\b',re.I)
    matches=[(a,b) for p in paras if (a:=line.search(p)) and (b:=annual.search(p))]
    if len(matches)!=1: return None
    return tuple(('-' if m[1].lower()=='decreased' else '')+ m[2] for m in matches[0])

def ingest(family,now,fetch):
    out={}
    for title,url,day in pool({'Fed':FED,'Istat':ISTAT,'ECB':ECB}[family],fetch,now):
        if family=='Fed':
            m=re.fullmatch(FED_URL,url)
            if not m or title!='Federal Reserve issues FOMC statement' or day.strftime('%Y%m%d')!=m[1]:
                continue
            evidence=fed_rates(paragraphs(fetch(url,'text/html',400000)))
            if evidence:
                key='Fed/'+day.isoformat()
                out[key]={'day':str(day),'url':url,'low':evidence[0],'high':evidence[1]}
        elif family=='ECB':
            m=re.fullmatch(ECB_URL,url)
            if not m or title.lower()!='monetary policy decisions' or (day.strftime('%Y'),day.strftime('%y%m%d'))!=m.groups():
                continue
            evidence=ecb_rates(paragraphs(fetch(url,'text/html',400000)))
            if evidence:
                key='ECB/'+day.isoformat()
                out[key]={'day':str(day),'url':url,'rates':list(evidence)}
        else:
            m=re.fullmatch(ITALY_URL,url)
            if not m or m[1] not in MONTH or not re.fullmatch('Industrial production\\s*[–-]\\s*'+m[1]+r'\s+'+m[2],title,re.I):
                continue
            month,year=m[1].title(),int(m[2])
            period=date(year, MONTH.index(m[1])+1,1)
            if not timedelta(days=20) <= day-period <= timedelta(days=100): continue
            evidence=italy_industry(paragraphs(fetch(url,'text/html',400000)),month,year)
            if evidence:
                key='Istat/'+period.isoformat()[:7]
                out[key]={'day':str(day),'url':url,'monthly':evidence[0],'annual':evidence[1]}
    return out

def describe(key,record):
    day=date.fromisoformat(record['day'])
    url=record['url']
    if key.startswith('Fed/'):
        m=re.fullmatch(FED_URL,url)
        if set(record)!={'day','url','low','high'} or not m or day.strftime('%Y%m%d')!=m[1] or key!='Fed/'+day.isoformat():
            raise ValueError('Malformed Fed record')
        lo,hi=record['low'],record['high']
        if not all(re.fullmatch(r'[0-9]{1,2}(?:[.][0-9]{1,2})?',x) for x in (lo,hi)) or not Decimal(0)<=Decimal(lo)<Decimal(hi)<=Decimal(30) or Decimal(hi)-Decimal(lo)!=Decimal('.25'):
            raise ValueError('Conflicting Fed target range')
        rate=f'{Decimal(lo):.2f}–{Decimal(hi):.2f}%'
        return ('markets','Federal Reserve',f'Fed sets target rate range at {rate}',f'The Federal Open Market Committee announced a {rate} target range for the federal funds rate on {day:%d %B %Y}. The range applies to overnight interbank lending; it is not the rate banks quote directly to consumers.',url,FED_POLICY,'Public-domain Federal Reserve announcement')
    if key.startswith('ECB/'):
        m=re.fullmatch(ECB_URL,url)
        rates=record['rates']
        if (set(record)!={'day','url','rates'} or not m or (day.strftime('%Y'),day.strftime('%y%m%d'))!=m.groups()
            or key!='ECB/'+day.isoformat() or not isinstance(rates,list) or len(rates)!=3 or not valid_ecb(rates)):
            raise ValueError('Malformed ECB record')
        a,b,c=(f'{Decimal(x):.2f}%' for x in rates)
        return ('markets','European Central Bank',f'ECB announces a {a} deposit facility rate',f'On {day:%d %B %Y}, the European Central Bank announced a deposit facility rate of {a}, a main refinancing operations rate of {b}, and a marginal lending facility rate of {c}. These are three separate policy rates, not returns offered to retail depositors.',url,ECB_POLICY,'Adapted from the ECB monetary policy decision')
    m=re.fullmatch(ITALY_URL,url)
    if not m or m[1] not in MONTH or set(record)!={'day','url','monthly','annual'}:
        raise ValueError('Malformed Istat record')
    period=date(int(m[2]),MONTH.index(m[1])+1,1)
    if key!='Istat/'+period.isoformat()[:7] or not timedelta(days=20)<=day-period<=timedelta(days=100):
        raise ValueError('Conflicting Istat dates')
    def format_change(n):
        if not re.fullmatch(r'-?[0-9]{1,2}(?:[.][0-9]{1,2})?',n) or not abs(Decimal(n))<=50:
            raise ValueError('Unexpected Istat rate')
        return ('fell' if n.startswith('-') else 'rose')+' '+n.lstrip('-')+'%'
    monthly,annual=map(format_change,(record['monthly'],record['annual']))
    return ('italy','Istat',f'Italy’s industrial output {monthly} in {period:%B}',f'Istat estimates that Italian industrial production {monthly} from the previous month on a seasonally adjusted basis. The calendar-adjusted measure {annual} against {period:%B} a year earlier. The two comparisons use different adjustments and should not be read as the same measure.',url,ISTAT_POLICY,'Adapted from Istat under CC BY 4.0')
