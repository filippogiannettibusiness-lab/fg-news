from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import refresh as r

NOW = datetime(2026, 12, 15, 14, tzinfo=timezone.utc)
EU = "Council of the EU"
URL = "https://www.consilium.europa.eu/en/press/press-releases/2026/12/14/test/"
BODY = "The Council has adopted a regulation on digital forms for companies in the EU."
ITEM = f"""<item><title>Digital paperwork rules approved by EU ministers</title>
<link>{URL}?utm_source=test</link><pubDate>Mon, 14 Dec 2026 14:30:00 +0100</pubDate>
<description><![CDATA[<p>{BODY}</p><script>doSomething()</script>]]></description></item>"""


def rss(items=ITEM):
    return f"<rss><channel>{items}</channel></rss>".encode()


def rates():
    days = "".join(
        f'<Cube time="2026-12-{day}">' +
        "".join(f'<Cube currency="{code}" rate="{value}"/>' for code in r.CURRENCIES) +
        "</Cube>" for day, value in [(14, "1.25"), (15, "1.20")])
    return f'<Envelope xmlns="urn:ecb"><Cube>{days}</Cube></Envelope>'.encode()


def fixtures(url):
    if url == r.RATES:
        return rates()
    if url == r.evidence.COUNCIL:
        return rss(ITEM * 2)
    raise TimeoutError()


class News(unittest.TestCase):
    def test_rss(self):
        row, = r.feed_items(rss(), EU, NOW)
        self.assertEqual(row["at"], "2026-12-14T13:30:00+00:00")
        self.assertEqual(row["body"], BODY)
        self.assertEqual(row["url"], URL)
        brief = r.summarise(row)
        self.assertIn("The EU Council said it adopted", brief["summary"])
        self.assertNotIn("body", brief)

    def test_atom(self):
        atom = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>An official announcement</title><link rel="self" href="/api"/>
          <link rel="alternate" href="{URL}#test"/><updated>2026-12-14T13:30:00Z</updated>
          <summary>{BODY}</summary></entry></feed>"""
        row, = r.feed_items(atom.encode(), EU, NOW)
        self.assertEqual(row["url"], URL)
        self.assertEqual(row["body"], BODY)

    def test_no_invented_summary(self):
        row, = r.feed_items(rss(), EU, NOW)
        for text in ("", "Read more", row["title"], BODY.replace("has adopted", "might adopt"),
                     BODY.replace("has adopted", "has not adopted"), "Historic news! " + BODY):
            self.assertEqual(r.summarise({**row, "body": text})["summary"], "")

    def test_proposal_remains_proposal(self):
        text = BODY.replace("has adopted", "proposes").replace("companies", "25 companies")
        row, = r.feed_items(rss(ITEM.replace(BODY, text)), EU, NOW)
        brief = r.summarise(row)["summary"]
        self.assertIn("proposed", brief)
        self.assertIn("25 companies", brief)

    def test_real_world_tenses(self):
        for verb in ("adopted today", "approved today", "has established"):
            row, = r.feed_items(rss(ITEM.replace("has adopted", verb)), EU, NOW)
            self.assertIn("said it", r.summarise(row)["summary"])
        example = "The EU and Albania provisionally closed two chapters of accession negotiations."
        row, = r.feed_items(rss(ITEM.replace(BODY, example)), EU, NOW)
        self.assertIn("provisionally closed", r.summarise(row)["summary"])

    def test_accession_chapters_are_provisional(self):
        title = "EU and Example provisionally close negotiations on transport and farming"
        line = ("The EU and Example provisionally closed accession negotiations "
                "on transport (chapter 4) and farming (chapter 5).")
        result = r.council_brief(title, line)
        self.assertIn("provisionally", result[0])
        self.assertIn("chapters 4 and 5", result[1])
        self.assertIsNone(r.council_brief(title, line.replace("provisionally", "never")))

    def test_attribution_for_contested_claims(self):
        line = "The Council imposed restrictive measures on two individuals and one entity responsible for alleged interference."
        brief = r.council_brief("Council announcement", line)
        self.assertIn("Council attributed", brief[1])
        self.assertIn("two individuals and one entity", brief[0])

    def test_bad_rows_do_not_kill_source(self):
        bad = "".join(ITEM.replace("2026 14:30:00 +0100", value) for value in
                      ("2028 14:30:00 +0100", "2024 14:30:00 +0100", "oops", "2026 14:30:00"))
        bad += ITEM.replace(URL, "https://other.invalid/")
        self.assertEqual(len(r.feed_items(rss(bad + ITEM), EU, NOW)), 1)

    def test_reject_unsafe_inputs(self):
        for raw in (b"<html/>", b"<!DOCTYPE rss><rss/>", b"x"*(r.MAX_BYTES+1)):
            with self.assertRaises(ValueError):
                r.document(raw) if raw.startswith(b"x") else r.feed_items(raw, EU, NOW)
        for url in ("javascript:alert(0)", "http://www.consilium.europa.eu/en/press/foo",
                    "https://www.consilium.europa.eu@evil.invalid/en/press/foo", ""):
            with self.assertRaises(ValueError):
                r.canonical(EU, url)

    def test_partial_outage_and_repeat(self):
        data = r.build({}, NOW, fixtures, set())
        self.assertEqual(len(data["stories"]), 1)
        self.assertEqual(r.build(data, NOW, fixtures, set()), data)
        self.assertFalse(r.build(data, NOW, fixtures, {URL.rstrip("/")})["stories"])

    def test_do_not_erase_edition(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "edition.json"
            path.write_text('{"version":1,"stories":[],"fx":null}')
            old = path.read_bytes()
            with patch.object(r.evidence, "get", side_effect=ValueError("offline")):
                with self.assertRaises(RuntimeError):
                    r.main(path)
            self.assertEqual(path.read_bytes(), old)

    def test_currency_changes(self):
        data = r.reference_rates(rates(), NOW)
        self.assertEqual(data["day"], "2026-12-15")
        self.assertEqual(data["previous"], "2026-12-14")
        self.assertEqual(data["quotes"][0]["pct"], "-4.00")
        for value in (b"0", b"NaN", b"-3"):
            with self.assertRaises(ValueError):
                r.reference_rates(rates().replace(b"1.20", value), NOW)

    def test_no_regression(self):
        data = r.build({}, NOW, fixtures, set())
        def stale(url):
            return rates().replace(b"12-15", b"12-12") if url == r.RATES else fixtures(url)
        self.assertEqual(data, r.build(data, NOW, stale, set()))

    @patch.object(r.time, "sleep")
    @patch.object(r.evidence, "get", side_effect=[TimeoutError(), b"ok"])
    def test_retry(self, get, sleep):
        self.assertEqual(r.download(r.RATES), b"ok")
        sleep.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
