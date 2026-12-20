# FG News

Independent international affairs. This repository serves the English edition on GitHub Pages.

## How updates work

The front page shows a lead, four headlines and six more stories. Load more adds six at a time. Search works in the browser across the current edition and the dated archive, including stories outside the visible page.

- The dated HTML editions and their anchors stay available even when scripts or a network request fail. Shared styles and artwork live in this repository.
- The **FG News evidence check** keeps its existing read-only role. The separate **Refresh FG News** workflow checks the sources below every two hours at minute 37 UTC. The schedule starts on the default branch. The first release creates the public `fg-news-data` branch with just `edition.json`. Further releases are fast-forwards to that branch. No new Pages build is necessary for routine data updates.
- The home page and relevant desks load a reviewed snapshot from this branch first, then check the [rolling edition](https://raw.githubusercontent.com/filippogiannettibusiness-lab/fg-news/fg-news-data/edition.json) on GitHub when the page becomes visible and every ten minutes. Before the first release the rolling URL may return 404. The bundled snapshot is then used. All five desks retain their dated archive below the latest releases.
- The rolling edition holds up to 100 items, reserving six places per desk when available and filling the rest in date order. The importer looks back 72 hours and checks source, date, headline and canonical URL. It skips source links already covered by archived articles. A failed source does not clear other entries. The timestamp on each brief is the publisher's date converted to Rome time. A new release at an existing URL does not silently replace the archived account.
- Short English summaries are rule-based. A recognised action can generate an attributed brief, with qualifiers such as “provisionally” retained. Other records appear as labelled links to their source. There are no model keys, paid API calls or external text processors. This process cannot independently verify a publisher’s claims.
- The scrolling currency strip shows the [ECB’s daily reference rates](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml) against the euro and changes since the prior observation. An older snapshot is flagged after four days. Reduced motion starts the strip paused. The reader can toggle the separate TradingView frame for shares and Cboe indices. Quotes may be delayed. The choice lasts for the browser tab.

## Sources

- Global — UN News, the World Trade Organization, France 24, DW and Al Jazeera.
- AI — MIT News (AI topic), Google DeepMind and OpenAI.
- Markets — ECB, Federal Reserve releases and speeches, Bank of England, US SEC, DW Business and central bank speeches distributed by the BIS.
- Europe — Council of the EU and France 24 Europe.
- Italy — Istat.

Newsroom feeds supply attributed headline links only. The latest eligible headline can lead the home page even without an automated summary. The update log lists the newest release for each source, warns after 12 hours without a fresh headline and flags desks without a release in 72 hours. Wire sections open with six stories.

## Operations

Use **Actions → Refresh FG News → Run workflow** on `main`. Leave **publish** unchecked for a preview, or select it to release a checked update. Each changed build attaches its public data for one day. Pull requests also run the browser checks and attach preview images. Only the publish job on `main` has write access. It needs permission to create and update `fg-news-data`. The built-in GitHub Actions token is sufficient if repository policies allow that branch. The workflow never pushes to `main`.

Set the repository Actions variable `FG_RELEASE_STOP` to `yes` to stop further automatic publication. Existing data remains visible. To correct a rolling item, edit its record in the data branch, keeping its URL, and add a dated note to the brief explaining the change and linking to the supporting source. Update the bundled snapshot too if it contains the same item. Older revisions remain in Git.

## Instagram and LinkedIn

The [social briefing](social/ATTIVAZIONE.md) selects up to three unused stories from the past 24 hours for each morning and evening edition. With Buffer, a single eligible story is enough to publish. The [workflow](https://github.com/filippogiannettibusiness-lab/fg-news/actions/workflows/briefing.yml) supports credential-free previews and read-only channel checks. Adding the dedicated live secret opts into scheduled public delivery through Buffer. The [single-story tools](social/README.md) remain available separately.

## Local checks

Use Python 3.11 or newer. The collector uses the standard library.

```sh
python3 -m unittest discover -s tests -v -b
python3 refresh.py /tmp/fg-news-preview.json
python3 -m http.server 8765 --bind 127.0.0.1
```

Open [the local edition](http://127.0.0.1:8765/). The collector command writes a separate preview and does not publish it. To test the layout against a specific snapshot, serve a working copy with that snapshot named `edition.json` and block the rolling URL in the browser. The browser test in `tests/browser.cjs` does this for the bundled edition and uses Chrome with Playwright Core as configured in the workflow.
