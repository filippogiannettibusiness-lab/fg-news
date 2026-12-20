"""Preview, check, or release one English edition for each FG News channel."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError

from refresh import UTC
from social import share
from social.briefing import ROME, compose, select
from social.buffer import Buffer, SetupError
from social.prepare import identity
from social.profiles import public_url

REPO = 'filippogiannettibusiness-lab/fg-news'
# Submit the company PDF before waiting for a slow Instagram carousel.
NETWORKS = ('linkedin', 'instagram')


def note(text):
    print(text)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
            print(text + '\n', file=summary)


def describe(exc):
    if isinstance(exc, SetupError):
        return str(exc)
    if isinstance(exc, HTTPError):
        return f'HTTP {exc.code} · controlla permessi, credenziali e limiti.'
    return type(exc).__name__


def destinations():
    setting = os.getenv('FG_CHANNELS') or 'both'
    if setting not in (*NETWORKS, 'both'):
        raise SetupError('FG_CHANNELS deve essere instagram, linkedin oppure both.')
    return {n: os.getenv(f'FG_BUFFER_{n.upper()}_ID', '').strip()
            for n in NETWORKS if setting in ('both', n)}


def guard(action, env):
    if env.get('GITHUB_REPOSITORY') != REPO or env.get('GITHUB_REF') != 'refs/heads/main':
        raise SetupError('Usa il ramo main di FG News.')
    event = env.get('GITHUB_EVENT_NAME')
    if event != 'workflow_dispatch' and not (event == 'schedule' and action == 'publish'):
        raise SetupError('Evento non autorizzato.')
    if action == 'publish' and (env.get('FG_RELEASE_STOP', '').lower() == 'yes' or
                               env.get('FG_SOCIAL_MODE', '').lower() not in ('', 'live')):
        raise SetupError('Invio in pausa. Controlla FG_RELEASE_STOP e FG_SOCIAL_MODE.')


def direct_check(networks):
    channels = {}
    if 'instagram' in networks:
        if not (os.getenv('IG_ACCESS_TOKEN') and os.getenv('IG_USER_ID', '').isdigit()):
            raise SetupError('Servono IG_USER_ID e IG_ACCESS_TOKEN.')
        account = share.api('https://graph.instagram.com/v27.0/me?fields=user_id,username',
                            os.environ['IG_ACCESS_TOKEN'])
        if str(account['user_id']) != os.environ['IG_USER_ID']:
            raise SetupError('ID e account Instagram diversi.')
        channels['instagram'] = {'name': account.get('username')}
    if 'linkedin' in networks:
        if not (os.getenv('LI_ACCESS_TOKEN') and
                re.fullmatch(r'urn:li:organization:\d+', os.getenv('LI_AUTHOR', ''))):
            raise SetupError('Servono LI_ACCESS_TOKEN e la URN della pagina in LI_AUTHOR.')
        channels['linkedin'] = {'serviceId': os.environ['LI_AUTHOR'].split(':')[-1]}
        note('LinkedIn diretto · configurazione locale presente. Autorizzazione verificabile al primo invio.')
    return channels


def deliver(network, keys, folder, title, provider, channel):
    # Uploading assets is reversible from the publishing perspective. A post is not.
    payload = provider.prepare(channel, folder, title) if provider else None
    rev = share.record_batch(keys, network, 'reserved', None if provider else folder)
    if not rev:
        return
    if provider:
        post, status = provider.send(payload)
    elif network == 'instagram':
        base = f'https://raw.githubusercontent.com/{REPO}/{rev}/'
        post = share.instagram(folder, [f'{base}{i}.jpg' for i in range(1, 4)])
        status = 'sent'
    else:
        post, status = share.linkedin(folder, title), 'sent'
    if not re.fullmatch(r'[A-Za-z0-9:_-]{1,160}', str(post)):
        raise ValueError('Malformed receipt')
    share.record_batch(keys, network, f'{status} {post}', profile=public_url(network, channel))
    if status != 'sent':
        raise SetupError(f'Stato Buffer {status}. Controlla il post prima di riprovare.')
    note(f'**{network}** · invio confermato.')


def release(rows, now, provider, channels, folder):
    _, ledger = share.read_ledger()
    issue = now.astimezone(ROME)
    # A delayed morning run can recover at midday without consuming the evening slot.
    slot = 'briefing-' + issue.strftime('%Y%m%d') + ('-am' if issue.hour < 16 else '-pm')
    # One edition per slot. Never reselect different stories for a missing
    # channel if its peer already claimed this slot on an earlier run.
    if any(f'{network}-{slot}' in ledger for network in channels):
        note('Fascia già registrata. Nessun reinvio.')
        return
    seen = {key.split('-', 1)[1] for key in ledger
            if '-' in key and key.split('-', 1)[0] in channels}
    # The optional direct publishing adapter still needs three carousel images.
    chosen = select(rows, now, seen, allow_short=provider is not None)
    if not chosen:
        note('::warning::Nessuna edizione idonea nelle ultime 24 ore. Invio saltato.')
        return
    note(f'Notizie nuove selezionate nelle ultime 24 ore · {len(chosen)}.')
    keys = (slot, *(identity(r['url']) for r in chosen))
    dest = folder / '-'.join(channels)
    title = compose(chosen, dest, issue)
    failures = []
    for network, channel in channels.items():
        try:
            deliver(network, keys, dest, title, provider, channel)
        except Exception as exc:
            note(f'**{network}** · {describe(exc)}')
            failures.append(network)
    if failures:
        raise SetupError('Invio non confermato. Controlla i canali e ledger.json su fg-social-media.')


def main(action):
    token = os.environ.pop('FG_BUFFER_LIVE_KEY', '').strip()
    folder = Path('briefings')
    if action not in ('preview', 'check', 'publish'):
        raise SetupError('Azione sconosciuta.')
    if action != 'preview':
        guard(action, os.environ)
        targets = destinations()
        if os.getenv('FG_BRIEFING_DIRECT') == 'yes':
            if token:
                raise SetupError('Scegli un solo metodo tra Buffer e invio diretto.')
            provider = None
            channels = direct_check(targets)
        else:
            provider = Buffer(token)
            channels = provider.destinations(targets)
            note('Buffer · canali FG News identificati e abilitati per ' + ', '.join(channels) + '.')
        if action == 'check':
            note('Controllo completato senza caricare file o inviare post. La scrittura resta da provare.')
            return

    now = datetime.now(UTC)
    edition = json.loads(Path('rolling.json').read_text())
    if edition['version'] != 1 or not isinstance(edition['stories'], list):
        raise SetupError('Formato edizione non riconosciuto.')
    rows = edition['stories']
    if action == 'preview':
        chosen = select(rows, now, allow_short=os.getenv('FG_BRIEFING_DIRECT') != 'yes')
        if not chosen:
            note('Anteprima non disponibile. Nessuna edizione idonea nelle ultime 24 ore.')
            return
        compose(chosen, folder / 'preview', now.astimezone(ROME))
        note('Anteprima pronta negli artifact. Nessun invio, nessuna modifica al registro.')
        return
    release(rows, now, provider, channels, folder)


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        # Remote exception strings can contain credentials, usernames or signed URLs.
        note('Errore · ' + describe(exc))
        sys.exit(1)
