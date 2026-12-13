"""Build dated official reading links while preserving the published starter."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import escape
from importlib import import_module
from pathlib import Path
import argparse
import json
import shutil
from urllib.parse import urlsplit

release = import_module("release-edition")
from evidence import get, publication_records
import bls_lane
import fact_lanes

HOSTS = {
    "europe": {"eur-lex.europa.eu"},
    "italy": {"www.istat.it"},
    "markets": {"www.bls.gov", "www.ecb.europa.eu", "www.federalreserve.gov"},
}


def collect(now, fetch=get):
    with ThreadPoolExecutor(max_workers=6) as workers:
        journals = [workers.submit(publication_records, now.date(), trade, fetch)
                    for trade in (False, True)]
        desks = [workers.submit(fact_lanes.ingest, agency, now, fetch)
                 for agency in ("Fed", "ECB", "Istat")]
        bls = workers.submit(bls_lane.ingest, now, fetch)
        records = {}
        for journal in journals:
            for key, (day, eli, title) in journal.result().items():
                year = release.re.search(r"([0-9]{4})(?= to certain goods|$)", title)
                if year is None or key in records:
                    raise ValueError("Unexpected Official Journal record")
                records[key] = {"day": str(day), "eli": eli, "year": int(year[1])}
        for desk in (*desks, bls):
            for key, record in desk.result().items():
                if key in records:
                    raise ValueError("Conflicting source identity")
                records[key] = record
    return records


def render(startup, output, records):
    by_section = {section: [] for section in HOSTS}
    seen = set()
    for key, record in sorted(records.items(), key=lambda item: (item[1]["day"], item[0]), reverse=True):
        if key.startswith("Wire/"):
            raise ValueError("Third-party discovery is outside curator scope")
        section, publisher, _, _, source, _, _ = release.article(key, record)
        target = urlsplit(source)
        if target.scheme != "https" or target.netloc not in HOSTS[section] or target.query or target.fragment:
            raise ValueError("Unexpected official link")
        if source in seen:
            raise ValueError("Duplicate canonical link")
        seen.add(source)
        source_type = (
            "EU Official Journal notice" if key.startswith("C/") else
            "EU Official Journal regulation" if section == "europe" else
            "Industrial production data" if section == "italy" else
            "Consumer price data" if key.startswith("BLS/") else
            "Monetary policy decision"
        )
        day = record["day"]
        by_section[section].append(
            f'<article class="story"><p class="kicker">{escape(publisher)} · '
            f'<time datetime="{day}">{day}</time></p>'
            f'<p><a href="{escape(source, quote=True)}">{source_type} · {escape(publisher)}</a></p></article>'
        )
    for name in release.BASE:
        file = startup / name
        if file.is_symlink() or not file.is_file():
            raise ValueError("Unexpected release asset")
        if name == "index.html" or name in {section + ".html" for section in HOSTS}:
            page = file.read_text(encoding="utf-8")
            if page.count("</main>") != 1 or "official-reading-links" in page:
                raise ValueError("Unexpected starter markup")
    output.mkdir()
    for name in sorted(release.BASE):
        file = startup / name
        section = file.stem
        cards = ([card for group in by_section.values() for card in group]
                 if name == "index.html" else by_section.get(section, []))
        if cards:
            page = file.read_text(encoding="utf-8")
            block = ('<section class="desk" id="official-reading-links"><h2>Official reading links</h2>'
                     '<p>Automatically selected institutional publications. Dates are supplied by the source.</p>'
                     '<div class="story-grid">' + "".join(cards) + "</div></section>")
            (output / name).write_text(page.replace("</main>", block + "</main>"), encoding="utf-8")
        else:
            shutil.copyfile(file, output / name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("startup", type=Path)
    parser.add_argument("prior_catalog", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("candidate_catalog", type=Path)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    old = release.load(args.prior_catalog)
    catalog, added = release.merge(old, collect(now), now.date())
    if catalog == old:
        print("No changes. Last known good edition retained.")
        return
    render(args.startup, args.output, catalog)
    with args.candidate_catalog.open("x", encoding="utf-8") as file:
        json.dump(catalog, file, sort_keys=True)
        file.write("\n")
    check = args.output / "index.html"
    if catalog and "official-reading-links" not in check.read_text(encoding="utf-8"):
        raise ValueError("Expected linked index")
    print(f"Candidate contains {len(added)} new official reading links.")


if __name__ == "__main__":
    main()
