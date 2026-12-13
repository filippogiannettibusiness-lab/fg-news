"""BLS headline CPI. Feed discovers; the dated official archive supplies facts."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from html import unescape
import re
import xml.etree.ElementTree as ET

FEED = 'https://www.bls.gov/feed/cpi.rss'
RIGHTS = 'https://www.bls.gov/opub/copyright-information.htm'
ARCHIVE = 'https://www.bls.gov/news.release/archives/cpi_'
ATOM = '{http://www.w3.org/2005/Atom}'
NUMBER = r'(?:0|[1-9][0-9]?)\.[0-9]'
CPI = re.compile(rf'The Consumer Price Index for All Urban Consumers \(CPI-U\) (increased|decreased) ({NUMBER}) percent on a seasonally adjusted basis in ([A-Za-z]+).*?Over the last 12 months, the all items index (increased|decreased) ({NUMBER}) percent before seasonal adjustment\.',re.I)


def source(day):
    return ARCHIVE + day.strftime('%m%d%Y') + '.htm'


def ingest(now, fetch):
    raw = fetch(FEED,'application/rss+xml, application/atom+xml, application/xml, text/xml',262144)
    if re.search(br'<!DOCTYPE|<!ENTITY',raw,re.I):
        raise ValueError('Unsafe CPI XML')
    tree = ET.fromstring(raw)
    entries = tree.findall(ATOM+'entry')
    if tree.findtext(ATOM+'id') != 'bls.gov:feed:cpi' or not 1 <= len(entries) <= 80:
        raise ValueError('Unexpected BLS feed')
    out = {}
    for item in entries:
        stamp = datetime.fromisoformat(item.findtext(ATOM+'published',''))
        if stamp.tzinfo is None:
            raise ValueError('Missing BLS publication timezone')
        if not timedelta(0) <= now-stamp <= timedelta(hours=72):
            continue
        url = source(stamp.date())
        if [link.get('href') for link in item.findall(ATOM+'link')] != [url]:
            raise ValueError('Unexpected CPI archive URL')
        page = fetch(url,'text/html',1600000).decode()
        blocks = re.findall(r'<pre\b[^>]*>(.*?)</pre>',page,re.I|re.S)
        if not blocks:
            raise ValueError('Missing CPI release text')
        text = ' '.join(unescape(re.sub(r'<[^>]*>',' ',blocks[0])).split())
        period = (stamp.date().replace(day=1)-timedelta(days=1)).replace(day=1)
        header = f'{period:%Y} M{period.month:02d} Results'
        if header not in page or not (re.search(rf'\b{stamp:%B}\s+{stamp.day},\s+{stamp.year}\b',text) and re.search(r'CONSUMER PRICE INDEX\s*[–—-]+\s*'+period.strftime('%B %Y'),text,re.I)):
            raise ValueError('BLS archive date or CPI period mismatch')
        matches = CPI.findall(text)
        if len(matches)!=1 or matches[0][2].lower()!=period.strftime('%B').lower():
            raise ValueError('Unverified headline CPI comparisons')
        md,mv,_,yd,yv = matches[0]
        record = {'day':str(stamp.date()),'period':period.strftime('%Y-%m'),
                  'monthly':('-' if md.lower()=='decreased' else '')+mv,
                  'annual':('-' if yd.lower()=='decreased' else '')+yv}
        key = 'BLS/'+record['period']
        describe(key,record)
        if key in out and out[key]!=record:
            raise ValueError('Conflicting CPI records')
        out[key]=record
    return out


def describe(key,record):
    if set(record)!={'day','period','monthly','annual'}:
        raise ValueError('Invalid BLS record')
    day=date.fromisoformat(record['day'])
    period=(day.replace(day=1)-timedelta(days=1)).replace(day=1)
    if key!='BLS/'+period.strftime('%Y-%m') or record['period']!=period.strftime('%Y-%m'):
        raise ValueError('Invalid BLS period')
    for name in ('monthly','annual'):
        if not re.fullmatch('-?'+NUMBER,record[name]):
            raise ValueError('Invalid CPI number')
    m,y=(Decimal(record[k]) for k in ('monthly','annual'))
    def move(n):
        return 'held steady' if not n else f'{"rose" if n>0 else "fell"} {abs(n)}%'
    title=f'US consumer prices {move(m)} in {period:%B}'
    copy=f'The US consumer price index for urban consumers {move(m)} from the previous month after seasonal adjustment. Over the year to {period:%B %Y}, the index {move(y)} before seasonal adjustment.'
    return 'markets','US Bureau of Labor Statistics',title,copy,source(day),RIGHTS,'Headline CPI-U data from the US Bureau of Labor Statistics'
