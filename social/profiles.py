"""Only validated public account links may cross from the delivery log to the reader."""
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from social.share import read_ledger


def public_url(service, channel):
    if not isinstance(channel, dict):
        return None
    raw = channel.get('externalLink') or ''
    if not isinstance(raw, str) or re.search(r'[\s\\]', raw):
        return None
    try:
        url = urlsplit(raw)
    except ValueError:
        return None
    if raw and (url.scheme != 'https' or url.netloc not in
                (service + '.com', 'www.' + service + '.com')):
        return None
    if service == 'instagram':
        handle = url.path.strip('/') if raw else str(channel.get('name') or '').lstrip('@')
        if (re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.]{0,29}', handle)
                and handle.lower() not in ('accounts', 'explore', 'reels', 'direct', 'p', 'stories')):
            return 'https://www.instagram.com/' + handle + '/'
    if service == 'linkedin':
        path = url.path if raw else '/company/' + str(channel.get('serviceId') or '')
        if re.fullmatch(r'/company/[a-zA-Z0-9_-]{1,120}/?', path) and (
                raw or str(channel.get('serviceId', '')).isdigit()):
            return 'https://www.linkedin.com' + path.rstrip('/') + '/'
    return None


def attach(path):
    if not path.exists():
        return
    try:
        _, ledger = read_ledger()
        profiles = ledger.get('_profiles', {})
        links = {}
        for service in ('instagram', 'linkedin'):
            link = public_url(service, {'externalLink': profiles.get(service)})
            if link:
                links[service] = link
    except Exception:
        print('::warning::Social links unavailable. Continuing with the news edition.')
        return
    if links:
        edition = json.loads(path.read_text())
        edition['profiles'] = links
        temp = path.with_suffix('.profiles.tmp')
        temp.write_text(json.dumps(edition, ensure_ascii=False, indent=2) + '\n')
        temp.replace(path)


if __name__ == '__main__':
    attach(Path(sys.argv[1]))
