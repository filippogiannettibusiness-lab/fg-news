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
  const host = new Map([
    ['Council of the EU', 'www.consilium.europa.eu'],
    ['Federal Reserve', 'www.federalreserve.gov'],
    ['Istat', 'www.istat.it'], ['ECB', 'www.ecb.europa.eu']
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
      return link.protocol === 'https:' && !link.username && !link.password &&
        host.get(row.source) === link.host && ['Europe', 'Markets', 'Italy'].includes(row.desk) &&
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
  const saved = feature && [...$('#headlines').children, ...$('#continued').children];
  function render(rows) {
    if (!desk || !Array.isArray(rows)) return;
    const data = rows.filter(r => safe(r) && (desk === 'All' || r.desk === desk));
    const key = JSON.stringify(data);
    if (key === currentStories || !data.length) return;
    currentStories = key;
    if (!feature) {
      $('#wire').hidden = false;
      $('#wire .story-grid').replaceChildren(...data.map(card));
      return;
    }
    const lead = data.find(r => r.summary && Date.parse(r.at) > Date.parse(initial.querySelector('time').dateTime));
    const older = saved.slice();
    feature.replaceChildren(...initial.cloneNode(true).children);
    if (lead) {
      const prev = el('article', 'story');
      const title = el('h2');
      title.append(initial.querySelector('h1 a').cloneNode(true));
      prev.append(initial.querySelector('.kicker').cloneNode(true), title);
      older.unshift(prev);
      if (lead.desk !== 'Europe') {
        feature.querySelector('img').src = 'world.svg';
        feature.querySelector('img').alt = 'Illustration of the globe';
      }
      feature.querySelector('.kicker').replaceWith(stamp(lead));
      feature.querySelector('h1').replaceChildren(link(lead, lead.title));
      feature.querySelector('.summary').textContent = lead.summary;
      feature.querySelector('.credit').replaceChildren(el('span', '', 'Automated brief'),
        link(lead, lead.source + ' ↗'));
    }
    const list = data.filter(row => row !== lead).map(card);
    // Mix in the dated archive by publication time and keep every original link.
    const all = [...list, ...older].sort((a, b) =>
      Date.parse(b.querySelector('time').dateTime) - Date.parse(a.querySelector('time').dateTime));
    $('#headlines').replaceChildren(...all.slice(0, 4));
    $('#continued').replaceChildren(...all.slice(4));
  }

  async function load(url) {
    const response = await fetch(url, {cache: 'no-cache', referrerPolicy: 'no-referrer',
                                      credentials: 'omit', signal: AbortSignal.timeout(10000)});
    if (!response.ok) throw new Error('Edition unavailable');
    const data = await response.json();
    if (data.version !== 1) return;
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
