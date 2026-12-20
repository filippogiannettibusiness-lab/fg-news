from contextlib import chdir
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from refresh import UTC
from social import briefing, buffer, share, profiles
from social import run_briefing as runner

NOW = datetime(2026, 12, 17, 15, 15, tzinfo=UTC)
ENV = {'GITHUB_REPOSITORY': runner.REPO, 'GITHUB_REF': 'refs/heads/main',
       'GITHUB_EVENT_NAME': 'schedule'}
TARGETS = dict.fromkeys(('instagram', 'linkedin'), '')


def stories():
    return [{'source': source, 'url': url, 'desk': desk, 'title': title,
             'at': (NOW - timedelta(minutes=i)).isoformat(), 'summary': ''}
            for i, (source, url, desk, title) in enumerate([
                ('OpenAI', 'https://openai.com/index/one/', 'AI', 'First research report'),
                ('MIT News', 'https://news.mit.edu/2026/test', 'AI', 'Second research report'),
                ('Council of the EU', 'https://www.consilium.europa.eu/en/press/test/',
                 'Europe', 'New conclusions from the Council'),
                ('ECB', 'https://www.ecb.europa.eu/press/test', 'Markets', 'Monetary policy statement'),
                ('UN News', 'https://news.un.org/en/story/2026/12/test', 'Global', 'A report from the UN'),
            ])]


def channel(service, **values):
    return {'id': 'id-' + service, 'organizationId': 'one', 'name': '@fg.news',
            'type': 'page' if service == 'linkedin' else 'business', 'service': service,
            'displayName': 'FG News', 'isDisconnected': False, 'isLocked': False,
            'isQueuePaused': False, 'allowedActions': ['scheduleUpdates']} | values


class Edition(unittest.TestCase):
    def test_selection(self):
        rows = stories()
        self.assertEqual(briefing.select(rows, NOW), [rows[0], rows[2], rows[3]])
        self.assertEqual(briefing.select(rows, NOW + timedelta(hours=25)), [])
        self.assertEqual(briefing.select(rows, NOW - timedelta(minutes=5)), [])
        self.assertEqual(briefing.select(rows[:2], NOW), [])
        self.assertEqual(briefing.select(rows[:3], NOW), [rows[0], rows[2], rows[1]])
        seen = {briefing.identity(rows[0]['url'].rstrip('/'))}
        self.assertEqual(briefing.select(rows, NOW, seen), [rows[1], rows[2], rows[3]])

    def test_quiet_days_on_buffer(self):
        rows = stories()[:2]
        seen = {briefing.identity(rows[1]['url'])}
        self.assertEqual(briefing.select(rows, NOW, seen, allow_short=True), rows[:1])
        self.assertEqual(briefing.select(rows, NOW + timedelta(hours=25), allow_short=True), [])
        self.assertEqual(briefing.select(rows * 2, NOW, allow_short=True), rows)
        for n in (1, 2):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                title = briefing.compose(rows[:n], folder, NOW.astimezone(briefing.ROME))
                self.assertEqual(len(list(folder.glob('Instagram-*.jpg'))), n)
                self.assertEqual(len(json.loads((folder / 'alt.json').read_text())), n)
                self.assertIn(rows[0]['url'], (folder / 'linkedin.txt').read_text())
                client = buffer.Buffer('test')
                with patch.object(client, 'upload', return_value='asset'):
                    ig = client.prepare(channel('instagram'), folder, title)
                    self.assertEqual(len(ig['assets']), n)
                    li = client.prepare(channel('linkedin'), folder, title)
                    self.assertEqual(len(li['assets']), 1)

    def test_briefing_photos(self):
        from social.newsroom import CREDITS, PHOTOS, select_photo, copy_for
        used = set()
        for row in briefing.select(stories(), NOW):
            self.assertIn(select_photo(row, used), CREDITS)
            self.assertEqual(copy_for(row)[0], row['title'])
        for key in CREDITS:
            self.assertEqual((PHOTOS / (key + '.jpg')).read_bytes()[:2], bytes([255, 216]))

    def test_select_consequential_stories(self):
        sample = stories()
        sample[0]['title'] = 'Media advisory for the winter meeting'
        sample[3]['title'] = 'Wage growth in Europe reaches 3%'
        result = briefing.select(sample, NOW)
        self.assertEqual(result[0], sample[3])
        self.assertNotIn(sample[0], result)
        self.assertNotIn(sample[3], briefing.select(sample, NOW, {briefing.identity(sample[3]['url'])}))

    def test_invalid_metadata_and_duplicates(self):
        rows = stories()
        for bad in [{'url': 'https://example.net/'}, {'desk': 'Global'}, {'source': 'Unknown'},
                    {'at': 'yesterday'}, {'summary': 'Unconfirmed announcement'},
                    {'title': 'Click here for a new report'}, {'title': 'Breaking @spam'},
                    {'title': 'a' * 144}, {'title': 'See https://example.net'}]:
            self.assertFalse(briefing.suitable(rows[0] | bad, NOW))
        self.assertEqual(briefing.select([rows[0], rows[0], rows[3]], NOW), [])
        self.assertEqual(briefing.select([rows[0], rows[1] | {'title': rows[0]['title']}, rows[3]], NOW), [])

    def test_render_and_upload_contract(self):
        rows = briefing.select(stories(), NOW)
        rows[1]['summary'] = 'The Council published its conclusions after the meeting.'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'edition'
            title = briefing.compose(rows, folder, NOW.astimezone(briefing.ROME))
            self.assertIn('Evening briefing', title)
            self.assertIn(rows[1]['summary'], (folder / 'instagram.txt').read_text())
            self.assertNotIn('https://', (folder / 'instagram.txt').read_text())
            for row in rows:
                self.assertIn(row['url'], (folder / 'linkedin.txt').read_text())
                self.assertIn(row['title'], (folder / 'instagram.txt').read_text())
                self.assertIn(row['source'], (folder / 'instagram.txt').read_text())
            self.assertEqual(len(list(folder.glob('*.jpg'))), 3)
            self.assertTrue((folder / 'LinkedIn.pdf').read_bytes().startswith(b'%PDF'))
            client = buffer.Buffer('test')
            with patch.object(client, 'request', side_effect=[
                    {'id': str(i), 'type': 'image' if i < 4 else 'document', 'status': 'ready'}
                    for i in range(1, 5)]) as request:
                ig = client.prepare(channel('instagram'), folder, title)
                li = client.prepare(channel('linkedin'), folder, title)
                self.assertEqual([x['image']['id'] for x in ig['assets']], ['1', '2', '3'])
                self.assertEqual(ig['metadata']['instagram']['type'], 'post')
                self.assertIn('First research report', ig['assets'][0]['image']['metadata']['altText'])
                self.assertEqual(li['assets'], [{'document': {'id': '4', 'title': title}}])
                self.assertEqual(li['mode'], 'shareNow')
                for call in request.call_args_list:
                    endpoint, data, headers = call.args
                    self.assertEqual(endpoint, 'https://uploads.buffer.com/uploads')
                    self.assertEqual(headers['Upload-Length'], str(len(data)))
                    self.assertIn('organizationId b25l', headers['Upload-Metadata'])
                    self.assertEqual(headers['Tus-Resumable'], '1.0.0')


class Accounts(unittest.TestCase):
    def test_only_the_intended_pages(self):
        ig, li = channel('instagram'), channel('linkedin')
        self.assertEqual(buffer.choose([ig, li, channel('linkedin', type='profile')], TARGETS),
                         {'instagram': ig, 'linkedin': li})
        for channels in ([ig], [ig, li, ig], [ig, li | {'type': 'profile'}],
                         [ig | {'type': 'profile'}, li], [ig, li | {'organizationId': 'two'}],
                         [ig, li | {'isLocked': True}], [ig | {'isDisconnected': True}, li],
                         [ig, li | {'isQueuePaused': True}], [ig, li | {'allowedActions': []}],
                         [ig, li | {'name': 'other', 'displayName': 'Other'}]):
            with self.assertRaises(buffer.SetupError):
                buffer.choose(channels, TARGETS)
        self.assertEqual(buffer.choose([ig], {'instagram': ig['id']}), {'instagram': ig})

    def test_check_is_read_only(self):
        env = ENV | {'GITHUB_EVENT_NAME': 'workflow_dispatch', 'FG_BUFFER_LIVE_KEY': 'key'}
        with patch.dict(os.environ, env, clear=True), patch.object(buffer.Buffer, 'request', side_effect=[
            {'data': {'account': {'organizations': [{'id': 'one'}]}}},
            {'data': {'channels': [channel(n) for n in TARGETS]}}
        ]) as request, patch.object(share, 'record_batch') as ledger:
            runner.main('check')
            self.assertEqual(request.call_count, 2)
            for call in request.call_args_list:
                self.assertEqual(call.args[0], buffer.API)
                self.assertIn('query ', json.loads(call.args[1])['query'])
            ledger.assert_not_called()

    def test_guards(self):
        runner.guard('publish', ENV)
        for changes in [{'GITHUB_REF': 'refs/heads/other'}, {'GITHUB_EVENT_NAME': 'pull_request'},
                        {'GITHUB_EVENT_NAME': 'push'}, {'GITHUB_REPOSITORY': 'someone/fork'},
                        {'FG_RELEASE_STOP': 'yes'}, {'FG_SOCIAL_MODE': 'draft'},
                        {'FG_SOCIAL_MODE': 'review'}, {'FG_SOCIAL_MODE': 'off'}]:
            with self.assertRaises(buffer.SetupError):
                runner.guard('publish', ENV | changes)
        with patch.dict(os.environ, ENV, clear=True), patch.object(buffer.Buffer, 'request') as request:
            with self.assertRaises(buffer.SetupError):
                runner.main('publish')
            request.assert_not_called()

    def test_delayed_receipt_never_reposts(self):
        client = buffer.Buffer('test')
        pending = {'id': 'post-1', 'status': 'sending'}
        result = {'createPost': {'__typename': 'PostActionSuccess', 'post': pending}}
        responses = [result] + [{'post': pending}] * 5 + [{'post': pending | {'status': 'sent'}}]
        with patch.object(client, 'graphql', side_effect=responses) as gql, \
                patch.object(buffer.time, 'sleep') as sleep:
            self.assertEqual(client.send({'channelId': 'ig'}), ('post-1', 'sent'))
            self.assertGreater(sum(c.args[0] for c in sleep.call_args_list), 60)
            self.assertEqual([c.args[0] for c in gql.call_args_list], [buffer.CREATE] + [buffer.STATUS] * 6)
            self.assertTrue(all(c.args[1] == {'id': 'post-1'} for c in gql.call_args_list[1:]))

    def test_status_and_no_blind_retry(self):
        client = buffer.Buffer('test')
        result = {'createPost': {'__typename': 'PostActionSuccess', 'post': {'id': '123', 'status': 'sending'}}}
        with patch.object(client, 'graphql', side_effect=[result, {'post': {'id': '123', 'status': 'sent'}}]) as gql, \
                patch.object(buffer.time, 'sleep'):
            self.assertEqual(client.send({'channelId': 'ch'}), ('123', 'sent'))
            self.assertEqual([c.args[0] for c in gql.call_args_list], [buffer.CREATE, buffer.STATUS])
        with patch.object(client, 'graphql', side_effect=TimeoutError) as gql:
            with self.assertRaises(TimeoutError):
                client.send({})
            self.assertEqual(gql.call_count, 1)
        with patch.object(client, 'request', return_value={'errors': [{'message': 'private'}]}):
            with self.assertRaises(buffer.SetupError) as error:
                client.graphql(buffer.ORGS)
            self.assertNotIn('private', str(error.exception))

    def test_no_secret_redirect(self):
        with self.assertRaises(ValueError):
            buffer.Buffer('test').request('https://unrelated.invalid/', b'', {})
        with self.assertRaises(ValueError):
            share.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://unrelated.invalid/')


class Profiles(unittest.TestCase):
    def test_only_canonical_account_urls(self):
        ig, li = 'instagram', 'linkedin'
        self.assertEqual(profiles.public_url(ig, {'name': '@fg.news'}),
                         'https://www.instagram.com/fg.news/')
        self.assertEqual(profiles.public_url(li, {'serviceId': '123'}),
                         'https://www.linkedin.com/company/123/')
        for wrong in ['https://www.linkedin.com/in/personal/', 'https://www.linkedin.com.invalid/company/fg/',
                      'https://linkedin.com@other.invalid/company/fg/', 'https://invalid/company/fg/',
                      'javascript:alert(1)', 'http://www.linkedin.com/company/fg/']:
            self.assertIsNone(profiles.public_url(li, {'externalLink': wrong}))
        self.assertIsNone(profiles.public_url(ig, {'externalLink': 'https://www.instagram.com/p/123/'}))

    def test_expose_links_only(self):
        ledger = {'_profiles': {'linkedin': 'https://linkedin.com/company/fg-news/?ref=tracking',
                                'instagram': 'https://other.invalid/'}, 'key': 'private'}
        with tempfile.TemporaryDirectory() as tmp, patch.object(profiles, 'read_ledger', return_value=('', ledger)):
            path = Path(tmp) / 'edition.json'
            path.write_text('{"stories":[]}')
            profiles.attach(path)
            self.assertEqual(json.loads(path.read_text()), {
                'stories': [], 'profiles': {'linkedin': 'https://www.linkedin.com/company/fg-news/'}})


class Ledger(unittest.TestCase):
    def test_short_midday_retry_preserves_evening_and_deduplication(self):
        noon = NOW.replace(hour=12)
        rows = [r | {'at': noon.isoformat()} for r in stories()[:2]]
        ledger = {}
        with patch.object(share, 'read_ledger', return_value=('', ledger)), \
                patch.object(runner, 'compose', return_value='Title'), \
                patch.object(runner, 'deliver') as deliver:
            runner.release(rows[:1], noon, Mock(), TARGETS, Path('out'))
            self.assertEqual(deliver.call_count, 2)
            keys = deliver.call_args.args[1]
            self.assertEqual(keys[0], 'briefing-20261217-am')
            self.assertEqual(len(keys), 2)
            ledger.update({'linkedin-' + k: 'sent abc' for k in keys})
            runner.release(rows, noon, Mock(), TARGETS, Path('out'))
            runner.release(rows[:1], NOW, Mock(), TARGETS, Path('out'))
            self.assertEqual(deliver.call_count, 2)
            runner.release(rows, NOW, Mock(), TARGETS, Path('out'))
            self.assertEqual(deliver.call_count, 4)
            self.assertEqual(deliver.call_args.args[1], ('briefing-20261217-pm', briefing.identity(rows[1]['url'])))

    def test_one_edition_even_when_histories_differ(self):
        rows = stories()
        old = briefing.identity(rows[0]['url'])
        ledger = {'linkedin-' + old: 'sent previous'}
        with patch.object(share, 'read_ledger', return_value=('', ledger)), \
                patch.object(runner, 'compose', return_value='Title') as compose, \
                patch.object(runner, 'deliver') as deliver:
            runner.release(rows, NOW, Mock(), TARGETS, Path('out'))
            compose.assert_called_once()
            self.assertEqual(deliver.call_count, 2)
            first, second = deliver.call_args_list
            self.assertEqual(first.args[1:4], second.args[1:4])
            self.assertNotIn(old, first.args[1])
            ledger['linkedin-' + first.args[1][0]] = 'sent linked'
            runner.release(rows, NOW, Mock(), TARGETS, Path('out'))
            self.assertEqual(deliver.call_count, 2)

    @patch.dict(os.environ, {}, clear=True)
    def test_real_git_partial_delivery_and_rerun(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), patch.object(runner, 'compose', return_value='Title'):
            share.git('init', '--bare', '-q', 'remote.git')
            share.git('init', '-q', 'checkout')
            with chdir('checkout'):
                share.git('remote', 'add', 'origin', str(Path(tmp) / 'remote.git'))
                client = Mock()
                client.send.side_effect = [TimeoutError(), ('id-li', 'sent')]
                channels = {'instagram': channel('instagram'), 'linkedin': channel('linkedin', serviceId='123')}
                args = (stories(), NOW, client, channels, Path('out'))
                with self.assertRaises(runner.SetupError):
                    runner.release(*args)
                self.assertEqual(client.send.call_count, 2)
                rev, ledger = share.read_ledger()
                self.assertEqual(ledger['_profiles'], {'linkedin': 'https://www.linkedin.com/company/123/'})
                self.assertEqual(len(ledger), 9)
                self.assertEqual({v for k, v in ledger.items() if k != '_profiles'}, {'reserved', 'sent id-li'})
                self.assertEqual(share.git('ls-tree', '--name-only', rev), 'ledger.json')
                runner.release(*args)
                self.assertEqual(client.send.call_count, 2)
                self.assertEqual(share.read_ledger()[0], rev)
                key = briefing.identity(stories()[0]['url'])
                self.assertIsNone(share.record(key, 'instagram', 'reserved', Path('out')))

    @patch.dict(os.environ, {}, clear=True)
    def test_upload_error_does_not_reserve_or_block_other_network(self):
        client = Mock()
        client.prepare.side_effect = [OSError(), {'text': 'ok'}]
        client.send.return_value = ('ok', 'sent')
        with patch.object(share, 'read_ledger', return_value=('', {})), \
                patch.object(share, 'record_batch', return_value='commit') as save, \
                patch.object(runner, 'compose', return_value='Title'):
            with self.assertRaises(runner.SetupError):
                runner.release(stories(), NOW, client, TARGETS, Path('out'))
            self.assertEqual(client.send.call_count, 1)
            self.assertEqual([c.args[1] for c in save.call_args_list], ['linkedin', 'linkedin'])
