"""Build the public FG News data file. This process has no publishing credentials."""
import argparse
import gzip
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from importlib import import_module
import json
from pathlib import Path
import re
import time
import zlib
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

evidence = import_module("evidence-check")
UTC = timezone.utc
XML = "application/rss+xml, application/atom+xml, application/xml, text/xml"
RATES = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"
CURRENCIES = ("USD", "GBP", "JPY", "CHF", "CAD", "AUD", "CNY", "SEK")
# Fixed network endpoints. Never follow links supplied in syndicated content.
FEEDS = {
    "Council of the EU": ("Europe", evidence.COUNCIL, ("/en/press/", "/en/meetings/")),
    "Federal Reserve": ("Markets", evidence.FED, ("/newsevents/",)),
    "ECB": ("Markets", "https://www.ecb.europa.eu/rss/press.html", ("/press/",)),
    "Istat": ("Italy", "https://www.istat.it/en/feed/", ("/en/press-release/",)),
    "UN News": ("Global", "https://news.un.org/feed/subscribe/en/news/all/rss.xml", ("/en/story/", "/feed/view/en/story/")),
    "WTO": ("Global", "https://www.wto.org/library/rss/latest_news_e.xml", ("/english/news_e/",)),
    "MIT News": ("AI", "https://news.mit.edu/topic/mitartificial-intelligence2-rss.xml", ("/20",)),
    "Google DeepMind": ("AI", "https://deepmind.google/blog/rss.xml", ("/blog/", "/discover/blog/")),
    "OpenAI": ("AI", "https://openai.com/news/rss.xml", ("/index/", "/news/", "/research/")),
    "BIS": ("Markets", "https://www.bis.org/doclist/cbspeeches.rss", ("/review/", "/speeches/")),
    "US SEC": ("Markets", "https://www.sec.gov/news/pressreleases.rss", ("/newsroom/press-releases/", "/news/press-release/")),
    "Fed speeches": ("Markets", "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml", ("/newsevents/",)),
    "Bank of England": ("Markets", "https://www.bankofengland.co.uk/rss/news", ("/news/", "/markets/")),
    # Headline links only. The news desks also operate outside office hours.
    "France 24 Europe": ("Europe", "https://www.france24.com/en/europe/rss", ("/en/europe/",)),
    "France 24": ("Global", "https://www.france24.com/en/rss",
                  ("/en/africa/", "/en/americas/", "/en/asia-pacific/", "/en/middle-east/", "/en/live-news/")),
    "DW": ("Global", "https://rss.dw.com/xml/rss-en-world", ("/en/",)),
    "DW Business": ("Markets", "https://rss.dw.com/xml/rss-en-bus", ("/en/",)),
    "Al Jazeera": ("Global", "https://www.aljazeera.com/xml/rss/all.xml", ("/news/",)),
}
ARTICLE_HOSTS = {"DW": "www.dw.com", "DW Business": "www.dw.com"}
NEWS_DESKS = frozenset({"France 24 Europe", "France 24", "DW", "DW Business", "Al Jazeera"})
OFF_TOPIC = re.compile(r"\b(?:live|watch|podcast|football|soccer|world cup|champions league|"
                       r"premier league|tennis|cricket|boxing|nba|nfl|highlights|sports?)\b", re.I)
LINK_ONLY = frozenset(FEEDS) - {"Council of the EU", "Federal Reserve", "ECB", "Istat"}
MAX_BYTES = 4_000_000


def download(url):
    for attempt in range(3):
        try:
            return evidence.get(url, XML + (", text/html" if url == FEEDS["ECB"][1] else ""), MAX_BYTES)
        except OSError as exc:
            if attempt == 2 or (isinstance(exc, HTTPError) and exc.code not in
                                (408, 429, 500, 502, 503, 504)):
                raise
            time.sleep(2 ** attempt)


def document(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized input")
    if raw.startswith(b"\x1f\x8b"):
        # Some publishers send gzip despite an identity request. Bound both sizes.
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_BYTES + 1)
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError("Invalid gzip feed") from exc
    if len(raw) > MAX_BYTES or re.search(br"<!\s*(DOCTYPE|ENTITY)", raw.replace(b"\0", b""), re.I):
        raise ValueError("Invalid XML")
    root = ET.fromstring(raw)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1].lower()
    return root


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, name, attrs):
        if name in {"style", "script", "iframe", "noscript"}:
            self.skip += 1
        if name in {"p", "br", "li", "div"}:
            self.parts.append(" ")

    def handle_endtag(self, name):
        if name in {"style", "script", "iframe", "noscript"}:
            self.skip = max(0, self.skip - 1)
        if name in {"p", "li", "div"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def field(item, *names):
    for name in names:
        node = item.find(name)
        if node is not None:
            parser = PlainText()
            parser.feed(" ".join(node.itertext()))
            parser.close()
            value = " ".join("".join(parser.parts).split())
            if value:
                return value
    return ""


def timestamp(value):
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        dt = parsedate_to_datetime(value)
    if dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt.astimezone(UTC)


def canonical(source, href):
    _, feed, paths = FEEDS[source]
    if not href or re.search(r'[\s\\<>"\x00-\x1f]', href):
        raise ValueError("Missing or invalid URL")
    u = urlsplit(urljoin(feed, href))
    if source == "ECB" and u.netloc == "www.ecb.europa.eu":
        u = u._replace(path="/" + u.path.lstrip("/"))
    expected = ARTICLE_HOSTS.get(source, urlsplit(feed).netloc)
    if (u.scheme != "https" or u.netloc != expected or
            not u.path.startswith(paths) or ".." in u.path or len(href) > 1024):
        raise ValueError("Unexpected publisher or path")
    if source == "UN News":
        u = u._replace(path=u.path.removeprefix("/feed/view"))
    # These publishers identify releases by path, not tracking parameters.
    return urlunsplit(("https", u.netloc, u.path, "", ""))


def identifier(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def feed_items(raw, source, now):
    root = document(raw)
    if root.tag not in ("rss", "feed", "rdf"):
        raise ValueError("Not a news feed")
    entries = [e for e in root.iter() if e.tag in ("item", "entry")]
    if not 1 <= len(entries) <= 3500:
        raise ValueError("Unexpected number of announcements")
    valid, recent = 0, []
    for item in entries:
        try:
            at = timestamp(field(item, "pubdate", "published", "date", "updated"))
            href = next((a.get("href") for a in item.findall("link")
                         if a.get("href") and a.get("rel", "alternate") == "alternate"), "")
            url = canonical(source, href or field(item, "link", "guid"))
            title = field(item, "title")
            if not 10 <= len(title) <= 240 or re.search("[<>]", title):
                continue
            valid += 1
            if not timedelta(0) <= now - at <= timedelta(hours=72):
                continue
            if source in NEWS_DESKS and (OFF_TOPIC.search(title) or
                                         re.search(r"/(?:video|sport|liveblog)/", url)):
                continue
            body = "" if source in LINK_ONLY else field(item, "description", "summary", "encoded", "content")[:3000]
            recent.append({"source": source, "desk": FEEDS[source][0], "url": url,
                           "at": at.isoformat(), "title": title, "body": body})
        except (ValueError, TypeError, IndexError, OverflowError):
            continue
    if not valid:
        first = entries[0]
        u = urlsplit(field(first, "link"))
        raise ValueError(f"No valid entries. Example {u.scheme} {u.netloc} {u.path[:45]} "
                         f"date {field(first, 'pubdate')[:40]}")
    return recent


# Match a complete institutional action, keeping modals, negatives, quantities and
# objects intact. Unknown constructions go into the links list without a byline.
ACTIONS = (
    ("has established", "established"), ("establishes", "established"),
    ("provisionally close", "provisionally closed"),
    ("has adopted", "adopted"), ("adopts", "adopted"), ("approves", "approved"),
    ("has agreed on", "agreed on"), ("agrees on", "agreed on"),
    ("extends", "extended"), ("renews", "renewed"), ("appoints", "appointed"),
    ("imposes", "imposed"), ("sets out", "set out"), ("proposes", "proposed"),
    ("publishes", "published"), ("releases", "released"), ("announces", "announced"),
    ("issues", "issued"), ("opens", "opened"), ("launches", "launched"),
    ("reaches agreement on", "reached agreement on"),
    ("reach provisional agreement on", "reached provisional agreement on"),
    ("reaches provisional agreement on", "reached provisional agreement on"),
    ("has decided to", "decided to"), ("decides to", "decided to"),
)
ACTOR = (r"(?:The )?(?:Council(?: of the European Union| of the EU)?(?: and (?:the )?"
         r"(?:European )?Parliament)?|EU(?: and [A-Z][a-z]+)?|European Council|Federal Reserve(?: Board)?|ECB|"
         r"European Central Bank|Governing Council|Istat)")
SENSITIVE = re.compile(r"[<>!]|\b(?:allegedly|alleges?|accused|unconfirmed|historic|"
                       r"groundbreaking|unprecedented|landmark|shocking|breaking|click here|"
                       r"ignore previous|yesterday|tomorrow)\b", re.I)


def council_brief(title, sentence):
    """Edit recognised events using explicit roles, objects and qualifications."""
    subject = re.fullmatch(r"The EU and ([A-Z][\w-]+) provisionally closed accession "
                           r"negotiations on (.+)\.", sentence)
    if subject and "provisionally" in title.lower():
        country, topics = subject.groups()
        chapters = re.findall(r"\(chapter (\d+)\)", topics)
        if len(chapters) == 2:
            subjects = re.sub(r" \(chapter \d+\)", "", topics).replace(", and ", " and ")
            return (f"{country} and EU provisionally close two chapters in membership talks",
                    f"The Council said negotiations on {subjects} had provisionally closed. "
                    f"These are chapters {chapters[0]} and {chapters[1]} of {country}’s EU accession talks.")

    conclusions = re.fullmatch(r"The Council (?:has )?approved (?:today )?conclusions on "
                               r"the implementation of (the .{6,90})\.", sentence)
    if conclusions and "reaffirms importance of" in title and conclusions[1].endswith("strategy"):
        topic = conclusions[1]
        return (f"EU Council approves conclusions on {topic.removeprefix('the EU ')}",
                f"The Council reiterated its support for {topic}. Its conclusions cover how the strategy is being put into practice.")

    initiative = re.fullmatch(r"The Council has established a European Union Security and Defence "
                              r"Initiative in support of (.{2,40}) \(([^)]+)\) in (.{2,62}) to "
                              r"strengthen their security and defence capacities, helping them build "
                              r"their capacities to address (.{3,100})\.", sentence)
    if initiative:
        area, name, countries, goals = initiative.groups()
        return (f"EU sets up security initiative in {countries}",
                f"The Council said the programme for {area}, known as {name}, "
                f"aims to help {countries} respond to {goals}.")

    sanctions = re.fullmatch(r"The Council imposed restrictive measures on (.{5,80}) "
                            r"responsible for (.{5,150})\.", sentence)
    if sanctions and " and " in sanctions[1]:
        targets, reason = sanctions.groups()
        reason = re.sub(r"recent significant cyber-attacks carried out against", "cyberattacks on", reason)
        return (f"EU imposes sanctions on {targets}",
                f"The Council attributed {reason} to those targeted by the sanctions.")
    return None


def summarise(item):
    row = {k: v for k, v in item.items() if k != "body"}
    title, body = row["title"], item["body"]
    # Preserve the source's headline only as a labelled link when evidence is thin.
    link = {**row, "summary": ""}
    if SENSITIVE.search(title + " " + body) or len(body.split()) < 10:
        return link
    body = re.sub(r"\s+", " ", body).strip()
    sentence = re.split(r"(?<=[.?])\s+(?=[A-Z])", body, 1)[0]
    if (not sentence.endswith(".") or not 10 <= len(sentence.split()) <= 45 or
            sentence.endswith(("...", "U.S.", "e.g.", "Mr.", "Ms.", "Dr.")) or
            identifier(title) == identifier(sentence)):
        return link
    sentence = re.sub(r"^Today,? ", "", sentence, flags=re.I)
    sentence = re.sub(r"^(The Council|The ECB|The Federal Reserve Board) today ", r"\1 ",
                      sentence, flags=re.I)
    if row["source"] == "Council of the EU":
        edited = council_brief(title, sentence)
        if edited:
            return {**row, "title": edited[0], "summary": edited[1]}
    # No implicit speaker changes, additions or speculative causal explanations.
    for original, past in ACTIONS:
        verb = rf"(?:{original}|{past})"
        match = re.fullmatch(rf"({ACTOR}) {verb} (?:today )?(.+)\.", sentence, re.I)
        if match:
            actor, obj = match.groups()
            actor = re.sub(r"^The ", "the ", actor, flags=re.I)
            if not actor.startswith("the ") and actor not in ("Istat",):
                actor = "the " + actor
            if actor.casefold() in ("the council", "the federal reserve board", "the ecb",
                                     "the federal reserve", "istat"):
                speaker = {"the council": "The EU Council", "the ecb": "The ECB",
                           "the federal reserve board": "The Federal Reserve Board",
                           "the federal reserve": "The Federal Reserve", "istat": "Istat"}
                row["summary"] = f"{speaker[actor.casefold()]} said it {past} {obj}."
            else:
                row["summary"] = f'According to {row["source"]}, {actor} {past} {obj}.'
            break
    else:
        if row["source"] != "Istat" or not re.match(r"In (?:\w+ \d{4}|the (?:first|second|third|fourth) quarter)", sentence):
            return link
        row["summary"] = "Istat reported that " + sentence[0].lower() + sentence[1:]
    if len(row["summary"].split()) > 36 or identifier(row["summary"]).endswith(identifier(title)):
        return link
    if row["source"] == "Council of the EU":
        # Drop a redundant desk label, retaining all qualifications in the subject.
        row["title"] = re.sub(r"^[^:]{2,36}: (?=(?:EU|Council) )", "", title)
        row["title"] = re.sub(r"^Council ", "EU Council ", row["title"])
    return row


def reference_rates(raw, now):
    days = {}
    for group in document(raw).iter("cube"):
        if "time" not in group.attrib:
            continue
        day = date.fromisoformat(group.attrib["time"])
        if day > now.date() or day in days:
            raise ValueError("Inconsistent ECB publication date")
        values = {}
        for node in group.findall("cube"):
            code = node.get("currency")
            if code not in CURRENCIES:
                continue
            value = Decimal(node.attrib["rate"])
            if code in values or not value.is_finite() or not 0 < value < 10000:
                raise ValueError("Invalid currency rate")
            values[code] = value
        days[day] = values
    if len(days) < 2:
        raise ValueError("Need two ECB observations")
    day, prior = sorted(days, reverse=True)[:2]
    quotes = []
    for code in CURRENCIES:
        latest, base = days[day][code], days[prior][code]
        change = (latest / base - 1) * 100
        quotes.append({"code": code, "rate": str(latest), "pct": f"{change:+.2f}"})
    return {"day": day.isoformat(), "previous": prior.isoformat(),
            "checked": now.isoformat(), "quotes": quotes}


def archive_sources():
    paths = [*Path(".").glob("edition-*.html"), *Path(".").glob("brief-*.html")]
    links = set()
    for path in paths:
        for url in re.findall(r'href="(https://[^"]+)"', path.read_text(encoding="utf-8")):
            links.add(url.split("?")[0].split("#")[0].rstrip("/"))
    return links


def build(previous, now, fetch=download, archive=None):
    if archive is None:
        archive = archive_sources()
    rows = {r["url"].rstrip("/"): r for r in previous.get("stories", [])
            if r["url"].rstrip("/") not in archive}
    fx = previous.get("fx")
    feeds_ok = 0
    endpoints = {key: feed for key, (_, feed, _) in FEEDS.items()} | {"ECB rates": RATES}
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {key: pool.submit(fetch, url) for key, url in endpoints.items()}
        for name, job in jobs.items():
            try:
                raw = job.result()
                if name == "ECB rates":
                    rates = reference_rates(raw, now)
                    if fx and rates["day"] < fx["day"]:
                        raise ValueError("Regressing market data")
                    if not fx or any(rates[k] != fx[k] for k in ("day", "quotes", "previous")):
                        fx = rates
                    print(f'ECB observation {fx["day"]}')
                    continue
                items = feed_items(raw, name, now)
                feeds_ok += 1
                added = 0
                for item in items:
                    key = item["url"].rstrip("/")
                    if key in archive or key in rows:
                        continue
                    rows[key] = summarise(item)
                    added += 1
                newest = max((i['at'] for i in items), default="none")
                print(f"{name}: {len(items)} recent, {added} new, latest {newest}")
            except (OSError, ValueError, ET.ParseError, LookupError, TypeError,
                    InvalidOperation, OverflowError) as exc:
                reason = re.sub(r"[^a-zA-Z0-9 ,./()-]", "", str(exc))[:160]
                print(f"::warning::{name} unavailable ({type(exc).__name__} {reason}), keeping prior data")
    if not feeds_ok and fx == previous.get("fx"):
        raise RuntimeError("No usable update. The previous edition remains available.")
    seen, candidates = set(), []
    for row in sorted(rows.values(), key=lambda r: r["at"], reverse=True):
        # Repeated labels (e.g. monetary policy decisions) recur on later dates.
        key = (row["at"][:10], identifier(row["title"]), identifier(row["summary"]))
        if key in seen:
            continue
        seen.add(key)
        candidates.append(row)
    # Reserve room for quieter desks, then fill remaining slots by time.
    keep = set()
    for desk in {cfg[0] for cfg in FEEDS.values()}:
        group = [r for r in candidates if r["desk"] == desk]
        keep.update(r["url"] for r in group[:6])
        if not any(now - timestamp(r["at"]) <= timedelta(hours=72) for r in group):
            print(f"::warning::No recent releases for {desk} in the last 72 hours")
    for row in candidates:
        if len(keep) >= 100:
            break
        keep.add(row["url"])
    stories = [r for r in candidates if r["url"] in keep]
    latest = max((timestamp(row['at']) for row in stories), default=None)
    if not latest or now - latest >= timedelta(hours=12):
        print("::warning::No fresh headlines in the past 12 hours. Check publisher feed health.")
    print("DESKS " + " ".join(f"{desk}={sum(s['desk'] == desk for s in stories)}"
                             for desk in sorted({cfg[0] for cfg in FEEDS.values()})))
    print(f"{len(stories)} releases, {sum(bool(r['summary']) for r in stories)} automated summaries")
    return {"version": 1, "fx": fx, "stories": stories}


def main(path):
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if previous and (previous.get("version") != 1 or not isinstance(previous.get("stories"), list)):
        raise ValueError("Refusing to overwrite an unrecognised data file")
    data = build(previous, datetime.now(UTC))
    if previous == data or (not data["stories"] and not data["fx"]):
        return
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    main(cli.parse_args().output)
