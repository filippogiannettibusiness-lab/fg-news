"""Buffer's personal API. Keep discovery read-only and never retry createPost."""
from base64 import b64encode
import json
import re
import time
from urllib.request import Request, build_opener

from social.share import NoRedirect

API = 'https://api.buffer.com'
UPLOAD = 'https://uploads.buffer.com/uploads'
ORGS = 'query Organizations { account { organizations { id } } }'
CHANNELS = """
query Destinations($input: ChannelsInput!) {
  channels(input: $input) {
    id organizationId service serviceId type name displayName externalLink allowedActions
    isDisconnected isLocked isQueuePaused
  }
}"""
CREATE = """
mutation Publish($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id status } }
    ... on MutationError { message }
  }
}"""
STATUS = 'query Receipt($input: PostInput!) { post(input: $input) { id status } }'
PENDING = {'scheduled', 'sending'}


class SetupError(Exception):
    """Only raise with a fixed message safe for the public Actions log."""


def match(channel, expected_id):
    if expected_id:
        return channel['id'] == expected_id
    for field in ('name', 'displayName'):
        name = (channel.get(field) or '').strip().lower()
        if re.sub(r'[@ ._-]', '', name) in ('fgnews', 'fgnewsit'):
            return True
    return False


def choose(channels, targets):
    """Never use positional matches, personal profiles or mixed organizations."""
    result = {}
    for service, override in targets.items():
        valid_types = {'page'} if service == 'linkedin' else {'business', 'account'}
        matches = [c for c in channels if c['service'] == service and
                   c['type'] in valid_types and match(c, override)]
        if len(matches) != 1:
            raise SetupError(f'{service} · serve un solo canale professionale FG News. '
                             f'Controlla il nome o imposta FG_BUFFER_{service.upper()}_ID.')
        c = matches[0]
        if c['isDisconnected'] or c['isLocked'] or c['isQueuePaused']:
            raise SetupError(f'{service} · riconnetti o riattiva il canale in Buffer.')
        if 'scheduleUpdates' not in c['allowedActions']:
            raise SetupError(f'{service} · manca il permesso di pubblicare su Buffer.')
        result[service] = c
    if len({c['organizationId'] for c in result.values()}) != 1:
        raise SetupError('Collega i due canali alla stessa organizzazione Buffer.')
    return result


class Buffer:
    def __init__(self, token):
        if not token.strip():
            raise SetupError('Manca FG_BUFFER_LIVE_KEY nei repository secrets.')
        self._token = token.strip()

    def request(self, url, data, headers):
        # Both endpoints are constants, never derived from news, upload or channel data.
        if url not in (API, UPLOAD):
            raise ValueError('Unknown destination')
        req = Request(url, data, headers | {'Authorization': 'Bearer ' + self._token})
        with build_opener(NoRedirect()).open(req, timeout=60) as response:
            if response.status != (201 if url == UPLOAD else 200):
                raise ValueError('Unexpected HTTP status')
            return json.load(response)

    def graphql(self, query, payload=None):
        data = {'query': query}
        if payload is not None:
            data['variables'] = {'input': payload}
        result = self.request(API, json.dumps(data).encode(), {'Content-Type': 'application/json'})
        if result.get('errors') or not result.get('data'):
            raise SetupError('Buffer ha rifiutato la richiesta. Controlla chiave, permessi e limiti.')
        return result['data']

    def destinations(self, targets):
        orgs = self.graphql(ORGS)['account']['organizations']
        channels = []
        for org in orgs:
            discovered = self.graphql(CHANNELS, {'organizationId': org['id']})['channels']
            channels.extend(c for c in discovered if c['organizationId'] == org['id'])
        return choose(channels, targets)

    def upload(self, path, org, kind):
        def enc(value):
            return b64encode(value.encode()).decode('ascii')
        raw = path.read_bytes()
        asset = self.request(UPLOAD, raw, {
            'Content-Type': 'application/offset+octet-stream',
            'Tus-Resumable': '1.0.0',
            'Upload-Length': str(len(raw)),
            'Upload-Metadata': f'filename {enc(path.name)},organizationId {enc(org)}',
        })
        if asset['status'] != 'ready' or asset['type'] != kind or not asset['id']:
            raise SetupError('Media non pronto su Buffer. Nessuna richiesta di pubblicazione.')
        return asset['id']

    def prepare(self, channel, folder, title):
        """Upload before taking the durable lock. No public post is created here."""
        service, org = channel['service'], channel['organizationId']
        payload = {'channelId': channel['id'], 'mode': 'shareNow', 'schedulingType': 'automatic',
                   'text': (folder / f'{service}.txt').read_text(), 'assets': [],
                   'saveToDraft': False, 'needsApproval': False}
        if service == 'instagram':
            alt = json.loads((folder / 'alt.json').read_text())
            if not isinstance(alt, list) or not 1 <= len(alt) <= 3:
                raise ValueError('Unexpected carousel length')
            for pos, text in enumerate(alt, 1):
                asset = self.upload(folder / f'Instagram-{pos}.jpg', org, 'image')
                payload['assets'].append({'image': {'id': asset, 'metadata': {'altText': text}}})
            payload['metadata'] = {'instagram': {'type': 'post', 'shouldShareToFeed': True}}
        elif service == 'linkedin':
            asset = self.upload(folder / 'LinkedIn.pdf', org, 'document')
            payload['assets'].append({'document': {'id': asset, 'title': title}})
        else:
            raise ValueError('Unsupported service')
        return payload

    def send(self, payload):
        result = self.graphql(CREATE, payload)['createPost']
        if result['__typename'] != 'PostActionSuccess':
            raise SetupError('Buffer non ha accettato il post. Verifica la coda e il registro.')
        post = result['post']
        post_id = post['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', post_id):
            raise ValueError('Malformed receipt')
        # A multi-photo post can still be processing after a minute. Poll the
        # original receipt only. Never submit the post again on a late response.
        for delay in (4, 8, 15, 30, 45, 60):
            if post['status'] not in PENDING:
                break
            time.sleep(delay)
            post = self.graphql(STATUS, {'id': post_id})['post']
            if post['id'] != post_id:
                raise ValueError('Mismatched receipt')
        if post['status'] not in PENDING | {'sent', 'error', 'draft', 'needs_approval'}:
            raise ValueError('Unexpected Buffer status')
        return post_id, post['status']
