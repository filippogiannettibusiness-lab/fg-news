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
NETWORKS = ('instagram', 'linkedin')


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
    slot = 'briefing-' + issue.strftime('%Y%m%d') + ('-am' if issue.hour < 12 else '-pm')
    plans = {}
    for network in channels:
        prefix = network + '-'
        if prefix + slot in ledger:
            note(f'{network} · fascia già registrata. Nessun reinvio.')
            continue
        seen = {key[len(prefix):] for key in ledger if key.startswith(prefix)}
        chosen = select(rows, now, seen)
        if not chosen:
            note(f'{network} · meno di tre notizie nuove nelle ultime 24 ore. Nessun invio.')
            continue
        keys = (slot, *(identity(r['url']) for r in chosen))
        plans.setdefault(keys, (chosen, []))[1].append(network)

    failures = []
    for keys, (chosen, networks) in plans.items():
        dest = folder / '-'.join(networks)
        title = compose(chosen, dest, issue)
        for network in networks:
            try:
                deliver(network, keys, dest, title, provider, channels[network])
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
        chosen = select(rows, now)
        if not chosen:
            note('Anteprima non disponibile. Meno di tre notizie idonee nelle ultime 24 ore.')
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
