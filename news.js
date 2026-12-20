/* Static editions still work without this enhancement. The data branch contains JSON only. */
(() => {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const publishers = new Map([
    ["Council of the EU", ["www.consilium.europa.eu", "Europe"]],
    ["Federal Reserve", ["www.federalreserve.gov", "Markets"]],
    ["ECB", ["www.ecb.europa.eu", "Markets"]],
    ["Istat", ["www.istat.it", "Italy"]],
    ["UN News", ["news.un.org", "Global"]],
    ["France 24 Europe", ["www.france24.com", "Europe"]],
    ["France 24", ["www.france24.com", "Global"]],
    ["DW", ["www.dw.com", "Global"]],
    ["DW Business", ["www.dw.com", "Markets"]],
    ["Al Jazeera", ["www.aljazeera.com", "Global"]],
    ["WTO", ["www.wto.org", "Global"]],
    ["MIT News", ["news.mit.edu", "AI"]],
    ["Google DeepMind", ["deepmind.google", "AI"]],
    ["OpenAI", ["openai.com", "AI"]],
    ["BIS", ["www.bis.org", "Markets"]],
    ["US SEC", ["www.sec.gov", "Markets"]],
    ["Fed speeches", ["www.federalreserve.gov", "Markets"]],
    ["Bank of England", ["www.bankofengland.co.uk", "Markets"]]
  ]);
  const clock = new Intl.DateTimeFormat('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit',
    minute: '2-digit', timeZone: 'Europe/Rome', timeZoneName: 'short'
  });
  const date = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  const remote = 'https://raw.githubusercontent.com/filippogiannettibusiness-lab/fg-news/fg-news-data/edition.json';
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const pause = $('#pause');
  const scroller = $('.scroll');
  const stockButton = $('#stocks');
  let fx, currentStories = '';

  function stop(paused) {
    scroller.classList.toggle('stopped', paused);
    pause.textContent = paused ? '▶' : 'Ⅱ';
    pause.title = paused ? 'Resume rates' : 'Pause rates';
    pause.setAttribute('aria-label', pause.title);
    if (!paused) scroller.scrollLeft = 0;
  }
  stop(reduce.matches);
  reduce.addEventListener('change', () => stop(reduce.matches));
  pause.onclick = () => stop(!scroller.classList.contains('stopped'));
  scroller.onblur = () => { if (!scroller.classList.contains('stopped')) scroller.scrollLeft = 0; };

  function showDate() {
    if (!fx) return;
    const label = $('#fx-date');
    const stale = Date.now() - Date.parse(fx.day) > 4 * 86400000;
    label.textContent = (stale ? 'Old · ' : '') + date.format(new Date(fx.day));
    label.classList.toggle('stale', stale);
    label.parentNode.title = 'ECB · ' + fx.day + ' vs ' + fx.previous + ' · Retrieved ' + clock.format(new Date(fx.checked));
  }

  function showRates(next) {
    if (!next || !Number.isFinite(Date.parse(next.day)) || !Number.isFinite(Date.parse(next.checked)) ||
        (fx && fx.checked >= next.checked) || !Array.isArray(next.quotes)) return;
    const list = el('div', 'quotes');
    for (const q of next.quotes) {
      if (!/^[A-Z]{3}$/.test(q.code) || !/^\d+(\.\d+)?$/.test(q.rate) ||
          !/^[+-]\d+\.\d{2}$/.test(q.pct) || Number(q.rate) <= 0) return;
      const item = el('span', 'quote');
      const sign = Number(q.pct) > 0 ? 'gain' : Number(q.pct) < 0 ? 'loss' : '';
      item.append(el('strong', '', 'EUR/' + q.code), el('span', '', q.rate),
                  el('small', sign, q.pct + '%'));
      list.append(item);
    }
    if (list.childElementCount < 3) return;
    const copy = list.cloneNode(true);
    copy.setAttribute('aria-hidden', 'true');
    $('.belt').replaceChildren(list, copy);
    fx = next;
    showDate();
    pause.hidden = false;
  }

  // Third-party code runs on the provider's origin, never in the FG News document.
  const ticker = {
    symbols: [
      ['CBOEEU:BIT40P', 'Cboe Italy 40'], ['CBOEEU:BDE40P', 'Cboe Germany 40'],
      ['CBOEEU:BFR40P', 'Cboe France 40'], ['NASDAQ:AAPL', 'Apple'], ['NASDAQ:MSFT', 'Microsoft'],
      ['NASDAQ:NVDA', 'Nvidia'], ['NASDAQ:AMZN', 'Amazon'], ['NASDAQ:GOOGL', 'Alphabet']
    ].map(([proName, title]) => ({proName, title})),
    showSymbolLogo: true, colorTheme: 'light', isTransparent: true,
    displayMode: 'compact', locale: 'en', width: '100%', height: 46
  };
  const panel = $('#stock-panel');
  function stocks(open) {
    stockButton.setAttribute('aria-expanded', String(open));
    $('#stocks span').textContent = open ? '−' : '+';
    panel.hidden = !open;
    $('#embed').replaceChildren();
    if (open) {
      const frame = el('iframe');
      frame.title = 'Stock and index quotes from TradingView';
      frame.setAttribute('sandbox', 'allow-same-origin allow-scripts allow-popups allow-popups-to-escape-sandbox');
      frame.referrerPolicy = 'no-referrer';
      frame.src = 'https://www.tradingview-widget.com/embed-widget/ticker-tape/?locale=en#' +
        encodeURIComponent(JSON.stringify(ticker));
      $('#embed').append(frame);
    }
    try { sessionStorage.setItem('fg-stocks', open ? 'on' : 'off'); } catch {}
  }
  stockButton.hidden = false;
  stockButton.onclick = () => stocks(panel.hidden);
  try { if (sessionStorage.getItem('fg-stocks') === 'on' && !reduce.matches) stocks(true); } catch {}

  function safe(row) {
    try {
      const link = new URL(row.url);
      const source = publishers.get(row.source);
      return link.protocol === 'https:' && !link.username && !link.password &&
        source && source[0] === link.host && source[1] === row.desk &&
        typeof row.summary === 'string' && typeof row.title === 'string' &&
        row.title.length > 0 && row.title.length <= 240 && row.summary.length <= 900 &&
        Date.parse(row.at) <= Date.now() + 300000;
    } catch { return false; }
  }

  function stamp(row) {
    const node = el('p', 'kicker', row.desk + ' ');
    const when = el('time', '', clock.format(new Date(row.at)));
    when.dateTime = row.at;
    node.append(when);
    return node;
  }
  function link(row, text, cls) {
    const a = el('a', cls, text);
    a.href = row.url;
    a.rel = 'external noreferrer';
    return a;
  }
  function card(row) {
    const article = el('article', 'story');
    const h = el('h2');
    h.append(link(row, row.title));
    article.append(stamp(row), h);
    if (row.summary) {
      const box = el('details');
      box.append(el('summary', '', 'Automated brief'), el('p', '', row.summary),
                 link(row, row.source + ' ↗', 'original'));
      article.append(box);
    } else {
      article.append(link(row, row.source + ' · Source link ↗', 'original'));
    }
    return article;
  }

  const desk = $('#main').dataset.desk;
  const feature = $('#feature');
  const initial = feature && feature.cloneNode(true);
  const saved = feature && [...document.querySelectorAll('.home .story')];
  const pageSize = 6;
  const searchLink = $('.open-search');
  const query = $('#query');
  const more = $('#load-more');
  const fewer = $('#show-fewer');
  const archiveText = new Map();
  let articles = [], searchItems = [], homeLimit = pageSize, searchLimit = pageSize;
  let indexing;

  function asCard(hero) {
    const item = el('article', 'story');
    const heading = el('h2');
    heading.append(hero.querySelector('h1 a').cloneNode(true));
    item.append(hero.querySelector('.kicker').cloneNode(true), heading);
    return item;
  }

  function byDate(a, b) {
    return Date.parse(b.querySelector('time').dateTime) - Date.parse(a.querySelector('time').dateTime);
  }

  function normalise(text) {
    return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
      .replace(/['’]/g, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  }

  // Fetch each local edition once, only when someone uses search. Headlines
  // and current briefs remain searchable even if an archive page is offline.
  async function indexArchive() {
    const pages = new Map();
    for (const story of [initial, ...saved]) {
      const url = new URL(story.querySelector('a').href);
      if (url.origin !== location.origin) continue;
      const anchor = url.hash.slice(1);
      url.hash = '';
      if (!pages.has(url.href)) pages.set(url.href, []);
      pages.get(url.href).push(anchor);
    }
    await Promise.allSettled([...pages].map(async ([url, anchors]) => {
      const response = await fetch(url, {signal: AbortSignal.timeout(7000)});
      if (!response.ok) return;
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      for (const anchor of anchors) {
        const node = anchor ? doc.getElementById(anchor) : doc.querySelector('main');
        if (node) archiveText.set(url + (anchor ? '#' + anchor : ''), normalise(node.textContent));
      }
    }));
    if (query.value.trim()) draw();
  }

  function draw() {
    const term = query.value.trim();
    const searching = Boolean(term);
    const words = normalise(term).split(' ');
    let items = articles.slice(4);
    if (searching) {
      items = searchItems.filter(({node, text}) => {
        const corpus = text + ' ' + (archiveText.get(node.querySelector('a').href) || '');
        return words[0] && words.every(word => corpus.includes(word));
      }).map(item => item.node);
      $('#result-count').textContent = items.length
        ? items.length + (items.length === 1 ? ' result' : ' results') + ' for “' + term + '”'
        : 'No results for “' + term + '”. Try another keyword or source.';
    }
    if (!searching) $('#matches').replaceChildren();
    $('.front').hidden = searching;
    $('#more').hidden = searching;
    $('.results').hidden = !searching;
    const target = searching ? $('#matches') : $('#continued');
    const limit = searching ? searchLimit : homeLimit;
    const visible = Math.min(limit, items.length);
    target.replaceChildren(...items.slice(0, visible));
    $('.pager').hidden = items.length <= pageSize;
    more.hidden = visible === items.length;
    fewer.hidden = visible <= pageSize;
    for (const button of [more, fewer]) button.setAttribute('aria-controls', target.id);
    const offset = searching ? 0 : 5;
    $('#progress').textContent = (visible + offset) + ' of ' + (items.length + offset) + ' stories';
  }

  function enableReader() {
    const form = $('#search');
    const open = () => {
      form.hidden = false;
      searchLink.setAttribute('aria-expanded', 'true');
      query.focus();
    };
    const close = () => {
      query.value = '';
      searchLimit = pageSize;
      draw();
      form.hidden = true;
      searchLink.setAttribute('aria-expanded', 'false');
      if (['#search', '#query'].includes(location.hash)) history.replaceState(null, '', location.pathname + location.search);
      searchLink.focus();
    };
    searchLink.onclick = event => {
      event.preventDefault();
      if (form.hidden) open();
      else close();
    };
    $('#close-search').onclick = close;
    form.onsubmit = event => {
      event.preventDefault();
      if (query.value.trim()) $('#matches a')?.focus();
    };
    form.onkeydown = event => {
      if (event.key === 'Escape') { event.preventDefault(); close(); }
    };
    query.oninput = () => {
      searchLimit = pageSize;
      if (query.value.trim()) indexing ??= indexArchive();
      draw();
    };
    more.onclick = () => {
      const searching = Boolean(query.value.trim());
      const target = searching ? $('#matches') : $('#continued');
      const firstNew = target.childElementCount;
      if (searching) searchLimit += pageSize;
      else homeLimit += pageSize;
      draw();
      target.children[firstNew]?.querySelector('a').focus({preventScroll: true});
    };
    fewer.onclick = () => {
      if (query.value.trim()) searchLimit = pageSize;
      else homeLimit = pageSize;
      draw();
      more.focus();
      more.scrollIntoView({block: 'center'});
    };
    if (location.hash === '#search') {
      // The browser can move focus to a fragment after deferred scripts run.
      // Let the input own the fragment so it keeps keyboard focus.
      history.replaceState(null, '', '#query');
      open();
    } else if (location.hash === '#query') open();
    window.addEventListener('hashchange', () => { if (['#search', '#query'].includes(location.hash)) open(); });
  }

  let wireLimit = pageSize;
  function showDesk(data) {
    const section = $('#wire');
    if (!section || !data.length) return;
    section.hidden = false;
    const grid = section.querySelector('.story-grid');
    grid.id = 'desk-stories';
    const controls = el('div', 'pager');
    const status = el('span');
    status.setAttribute('role', 'status');
    const next = el('button', '', 'Load more');
    const less = el('button', '', 'Show fewer');
    for (const button of [next, less]) {
      button.type = 'button';
      button.setAttribute('aria-controls', grid.id);
    }
    const display = () => {
      const shown = Math.min(wireLimit, data.length);
      grid.replaceChildren(...data.slice(0, shown).map(card));
      status.textContent = shown + ' of ' + data.length + ' stories';
      controls.hidden = data.length <= pageSize;
      next.hidden = shown === data.length;
      less.hidden = shown <= pageSize;
    };
    next.onclick = () => {
      const start = wireLimit;
      wireLimit += pageSize;
      display();
      grid.children[start]?.querySelector('a').focus({preventScroll: true});
    };
    less.onclick = () => {
      wireLimit = pageSize;
      display();
      next.focus();
    };
    controls.append(status, next, less);
    section.querySelector('.pager')?.remove();
    section.append(controls);
    display();
  }

  function render(rows) {
    if (!desk || !Array.isArray(rows)) return;
    const data = rows.filter(r => safe(r) && (desk === 'All' || r.desk === desk));
    const key = JSON.stringify(data);
    if (key === currentStories || (!data.length && currentStories)) return;
    currentStories = key;
    if (!feature) {
      showDesk(data);
      return;
    }
    if (!query) return;
    const lead = data.find(r => Date.parse(r.at) > Date.parse(initial.querySelector('time').dateTime));
    const older = saved.slice();
    feature.replaceChildren(...initial.cloneNode(true).children);
    if (lead) {
      older.unshift(asCard(initial));
      if (lead.desk !== 'Europe') {
        feature.querySelector('img').src = 'world.svg';
        feature.querySelector('img').alt = 'Illustration of the globe';
      }
      feature.querySelector('.kicker').replaceWith(stamp(lead));
      feature.querySelector('h1').replaceChildren(link(lead, lead.title));
      const summary = feature.querySelector('.summary');
      if (lead.summary) summary.textContent = lead.summary;
      else summary.remove();
      feature.querySelector('.credit').replaceChildren(el('span', '', lead.summary ? 'Automated brief' : 'Read the original'),
        link(lead, lead.source + ' ↗'));
    }
    const list = data.filter(row => row !== lead).map(card);
    articles = [...list, ...older].sort(byDate);
    const leadCard = lead ? card(lead) : asCard(initial);
    searchItems = [leadCard, ...articles].sort(byDate).map(story => ({
      node: story.cloneNode(true),
      text: normalise(story.textContent + ' ' + (story === leadCard ? (feature.querySelector('.summary')?.textContent || '') : ''))
    }));
    $('#headlines').replaceChildren(...articles.slice(0, 4));
    draw();
  }

  if (searchLink) searchLink.hidden = false;
  if (feature && query) {
    document.querySelectorAll('.home .desk:not(#more)').forEach(section => section.remove());
    render([]);
    enableReader();
  }

  // Read only links confirmed by the publisher. No embeds, pixels or social API calls.
  function showProfiles(profiles) {
    const nav = $('footer nav');
    if (!nav) return;
    const services = [
      ['instagram', 'Instagram', /^https:\/\/www\.instagram\.com\/[a-zA-Z0-9_][a-zA-Z0-9_.]{0,29}\/$/],
      ['linkedin', 'LinkedIn', /^https:\/\/www\.linkedin\.com\/company\/[a-zA-Z0-9_-]{1,120}\/$/]
    ];
    for (const [service, label, pattern] of services) {
      const current = nav.querySelector('.social-' + service);
      const url = profiles?.[service];
      if (typeof url !== 'string' || !pattern.test(url)) {
        current?.remove();
        continue;
      }
      if (current?.href === url) continue;
      const link = el('a', 'social-' + service, label);
      link.href = url;
      link.rel = 'me noopener noreferrer';
      link.target = '_blank';
      if (current) current.replaceWith(link);
      else nav.append(link);
    }
  }

  async function load(url) {
    const response = await fetch(url, {cache: 'no-cache', referrerPolicy: 'no-referrer',
                                      credentials: 'omit', signal: AbortSignal.timeout(10000)});
    if (!response.ok) throw new Error('Edition unavailable');
    const data = await response.json();
    if (data.version !== 1) return;
    showProfiles(data.profiles);
    showRates(data.fx);
    render(data.stories);
  }
  async function update() {
    showDate();
    if (document.hidden) return;
    try {
      await load(remote);
    } catch {
      if (!fx) $('.loading').textContent = 'Rates unavailable · See ECB';
    }
  }
  load('edition.json').catch(() => {}).finally(update);
  setInterval(update, 10 * 60 * 1000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) update(); });
})();
