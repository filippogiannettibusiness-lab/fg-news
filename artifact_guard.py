"""Validate a Pages tar without extracting it, and verify the served edition."""
import hashlib
import json
import re
import sys
import tarfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

BASE = 'https://filippogiannettibusiness-lab.github.io/fg-news/'
NAME = re.compile(r'[a-z0-9][a-z0-9._-]{0,100}\.(?:html|css|js|woff2|json|svg|png|webp)')
NEW = re.compile(r'brief-(oj|fed|istat|ecb|wire|bls)-[a-f0-9]{16}\.html')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def inventory(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8_000_000:
        raise ValueError('Required exact edition tar is missing or oversized')
    entries = {}
    with tarfile.open(path, 'r:') as edition:
        for member in edition:
            name = member.name.removeprefix('./')
            if (len(entries) >= 160 or not (NAME.fullmatch(name) or name in ['.nojekyll', 'OFL.txt', 'README.md', 'about.html', 'brief-council-digital-paperwork.html', 'brief-fed-december-rate.html', 'brief-istat-third-quarter-employment.html', 'brief-italy-conversion-bill.html', 'corrections.html', 'dm-sans.ttf', 'edition.css', 'europe.html', 'evidence-check.py', 'index.html', 'italy.html', 'market-clock.js', 'market-snapshot.json', 'markets.html', 'methods.html', 'privacy.html', 'reader.css']) or name in entries
                or not member.isreg() or not (0 < member.size <= 1_000_000 or name == '.nojekyll' and member.size == 0)):
                raise ValueError('Unexpected tar member')
            entries[name] = edition.extractfile(member).read()
    if not {'index.html', 'europe.html', 'italy.html', 'markets.html'} <= entries.keys():
        raise ValueError('Missing core pages')
    return entries


def candidate(edition, rendered, run):
    files = inventory(edition)
    if set(files) != {p.name for p in rendered.iterdir()} or any(
        (rendered/name).is_symlink() or (rendered/name).read_bytes() != data
        for name, data in files.items()
    ):
        raise ValueError('Candidate tar differs from locally built pages')
    proof = json.loads(files['release-proof.json'])
    routes = proof['new_routes']
    if (proof['event'] != 'schedule' or proof['run_id'] != run or
        not re.fullmatch(r'[0-9]{1,20}', run) or not isinstance(routes, list) or
        not 1 <= len(routes) <= 120 or len(set(routes)) != len(routes)):
        raise ValueError('Wrong candidate event or run')
    for route in routes:
        if not NEW.fullmatch(route) or route not in files:
            raise ValueError('Invalid candidate route')
        kind=NEW.fullmatch(route)[1]
        section,link={
            'oj':('europe',r'https://eur-lex[.]europa[.]eu/eli/[^"<>]+"[^>]*>Official Journal record</a>'),
            'fed':('markets',r'https://www[.]federalreserve[.]gov/newsevents/pressreleases/monetary[0-9]{8}[a-z][.]htm"[^>]*>Official release</a>'),
            'ecb':('markets',r'https://www[.]ecb[.]europa[.]eu/press/pr/date/[0-9]{4}/html/ecb[.]mp[0-9]{6}~[a-f0-9]{10}[.]en[.]html"[^>]*>Official release</a>'),
            'wire':('global',r'https://www[.]whitehouse[.]gov/briefings-statements/[0-9]{4}/[0-9]{2}/congressional-bill-h-r-[0-9]{1,5}-signed-into-law/"[^>]*>Official release</a>'),
            'bls':('markets',r'https://www[.]bls[.]gov/news[.]release/archives/cpi_[0-9]{8}[.]htm"[^>]*>Official release</a>'),
            'istat':('italy',r'https://www[.]istat[.]it/en/press-release/industrial-production-[a-z]+-[0-9]{4}/"[^>]*>Official release</a>'),
        }[kind]
        html = files[route].decode()
        if kind=='wire' and not all(re.search(pattern,html) for pattern in (
            r'href="https://agency[.]news/e/[a-z0-9-]+"[^>]*>Discovery: agency[.]news</a>',
            r'href="https://www[.]govinfo[.]gov/content/pkg/BILLS-[a-zA-Z0-9/-]+[.]html"[^>]*>Congressional amendment',
            r'href="https://creativecommons[.]org/licenses/by/4[.]0/"',
        )):
            raise ValueError('Missing licensed discovery or second source')
        if (not re.search(r'<time datetime="[0-9]{4}-[0-9]{2}-[0-9]{2}"', html)
            or not re.search('href="'+link, html)
            or any(f'href="{route}"'.encode() not in files[page] for page in ('index.html',section+'.html'))):
            raise ValueError('Missing article date, authorized evidence or section link')
    return files


def get(base, name):
    with build_opener(NoRedirect()).open(f'{base}{name}?fgcheck={time.time_ns()}', timeout=8) as response:
        return response.read(1_000_001)


def served(edition, superseded=None, base=BASE):
    files = inventory(edition)
    for name, expected in sorted(files.items()):
        if name == '.nojekyll':
            continue
        if hashlib.sha256(get(base, name)).digest() != hashlib.sha256(expected).digest():
            raise ValueError(f'Public edition byte mismatch at {name}')
    absent = set(inventory(superseded)) - files.keys() if superseded else set()
    if 'release-proof.json' not in files:
        absent.add('release-proof.json')
    for name in sorted(absent):
        try:
            get(base, name)
        except HTTPError as error:
            if error.code == 404:
                continue
            raise
        raise ValueError(f'Superseded route still served at {name}')


def main(args):
    command, tar, *extra = args
    edition = Path(tar)
    if command == 'candidate':
        candidate(edition, Path(extra[0]), extra[1])
    elif command in ('served', 'restored'):
        superseded = Path(extra[0]) if extra else None
        for attempt in range(4):
            try:
                served(edition, superseded)
                break
            except (OSError, ValueError):
                if attempt == 3 or command == 'served' and not extra:
                    raise
                time.sleep(10)
    else:
        raise ValueError('Unknown edition check')
    print(command, hashlib.sha256(edition.read_bytes()).hexdigest(), 'verified')


if __name__ == '__main__':
    main(sys.argv[1:])
