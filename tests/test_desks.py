import unittest
from datetime import datetime, timezone
from urllib.parse import urlsplit
import refresh as r

NOW = datetime(2026, 12, 16, 22, tzinfo=timezone.utc)

class Desks(unittest.TestCase):
    def test_primary_sources(self):
        for source in r.LINK_ONLY:
            desk, feed, prefixes = r.FEEDS[source]
            with self.subTest(source=source):
                host = r.ARTICLE_HOSTS.get(source, urlsplit(feed).netloc)
                path = "/feed/view/en/story/2026/12/123" if source == "UN News" else prefixes[0]+"2026/news"
                data = f"""<rss><channel><item><title>Press release by {source}</title>
                <link>https://{host}{path}?utm_source=test</link><pubDate>Wed, 16 Dec 2026 12:00:00 GMT</pubDate>
                <description>Only the attributed headline should appear on the site.</description>
                </item></channel></rss>"""
                item, = r.feed_items(data.encode(), source, NOW)
                self.assertEqual(item['desk'], desk)
                self.assertEqual(item['url'], 'https://' + host + path.removeprefix('/feed/view'))
                self.assertEqual(r.summarise(item)['summary'], '')
                with self.assertRaises(ValueError):
                    r.canonical(source, 'https://other.invalid' + path)

    def test_weekend_headlines(self):
        raw = b"""<rss><channel><item><title>Europe agrees on trade measures</title>
        <link>https://www.dw.com/en/trade/a-123?maca=tracking</link>
        <pubDate>Wed, 16 Dec 2026 12:00:00 GMT</pubDate>
        <description>Article text</description></item></channel></rss>"""
        row, = r.feed_items(raw, 'DW', NOW)
        self.assertEqual(row['url'], 'https://www.dw.com/en/trade/a-123')
        self.assertEqual(row['body'], '')
        self.assertEqual(r.feed_items(raw.replace(b'Europe', b'Live: Europe'), 'DW', NOW), [])
        for bad in ['https://rss.dw.com/en/a', 'https://www.dw.com.invalid/en/a',
                    'https://www.dw.com/de/a', 'http://www.dw.com/en/a']:
            with self.assertRaises(ValueError):
                r.canonical('DW', bad)

    def test_quiet_desks_survive_busy_feed(self):
        rows = [dict(title=f'Event number {i}', desk='Europe' if i < 120 else 'AI',
                     source='Council of the EU' if i < 120 else 'MIT News', summary='',
                     url=f'https://news.mit.edu/2026/{i}', at='2026-12-15T12:00:00+00:00') for i in range(126)]
        def only_un(url):
            if url != r.FEEDS['UN News'][1]:
                raise TimeoutError()
            return b"""<rss><channel><item><title>New global story</title>
            <link>https://news.un.org/en/story/2026/12/123</link>
            <pubDate>Wed, 16 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>"""
        stories = r.build({'stories':rows}, NOW, only_un, set())['stories']
        self.assertEqual(len(stories),100)
        self.assertEqual(stories[0]['desk'],'Global')
        self.assertEqual(sum(row['desk']=='AI' for row in stories),6)

    def test_compressed_feeds(self):
        import gzip
        self.assertEqual(r.document(gzip.compress(b'<rss/>')).tag, 'rss')
        for raw in [gzip.compress(b'<!DOCTYPE rss><rss/>'), gzip.compress(b'x'*(r.MAX_BYTES+1)), b'\x1f\x8b!']:
            with self.assertRaises(ValueError):
                r.document(raw)
