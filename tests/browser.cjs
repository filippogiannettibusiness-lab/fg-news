// Temporary screenshots are attached only to review builds.
const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const data = JSON.parse(await fs.readFile('edition.json', 'utf8'));
    for (const width of [1440, 900, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 1100 },
        reducedMotion: width === 320 ? 'reduce' : 'no-preference' });
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.route('https://raw.githubusercontent.com/**', r => r.abort());
      await page.goto('http://127.0.0.1:8765/index.html');
      await page.locator('.quotes').first().waitFor({timeout: 5000});
      assert.equal(await page.locator('h1:visible').count(), 1);
      assert.equal(await page.locator('#headlines article').count(), 4);
      assert.equal(await page.locator('.quotes').first().locator('.quote').count(), data.fx.quotes.length);
      assert.equal(await page.evaluate(() => document.body.scrollWidth), width);
      const movement = () => page.locator('.belt').evaluate(node => getComputedStyle(node).transform);
      const start = await movement();
      await page.waitForTimeout(300);
      assert.equal(start === await movement(), width === 320);
      await page.screenshot({path: 'screens/' + width + '.png'});
      if (width !== 320) {
        await page.locator('#pause').click();
        assert.equal(await movement(), 'none');
        await page.locator('#pause').click();
      }
      assert.equal(page.frames().length, 1);
      if (width === 1440) {
        await page.locator('#stocks').click();
        await page.locator('#embed iframe').waitFor();
        try {
          const widget = page.frameLocator('#embed iframe');
          await widget.getByText('Apple', {exact: false}).first().waitFor({state: 'attached', timeout: 12000});
          await page.waitForTimeout(4000);
          const marketText = await widget.locator('body').innerText();
          console.log('Quote labels present', ['Cboe Italy 40', 'Cboe Germany 40', 'Cboe France 40', 'Apple', 'Microsoft',
            'Nvidia', 'Amazon', 'Alphabet'].filter(name => marketText.includes(name)).length);
          console.log('Market data received', /[0-9]+[.][0-9]+/.test(marketText));
          console.log('TradingView embedded frames:', page.frames().length);
        } catch { console.warn('::warning::TradingView could not load in CI. Check the market links.'); }
        console.log('Market frame origin', page.frames()[1]?.url().split('#')[0]);
        await page.screenshot({path: 'screens/stocks.png'});
        await page.locator('#stocks').click();
        assert.equal(await page.locator('#embed iframe').count(), 0);
      }
      assert.equal(await page.locator('a[href="methods.html"],a[href="corrections.html"]').count(), 0);
      assert.equal(await page.locator('#continued article').count(), 6);
      await page.locator('#load-more').click();
      assert.equal(await page.locator('#continued article').count(), 12);
      await page.locator('.open-search').click();
      await page.locator('#query').fill('baric');
      assert(await page.locator('#matches a[href$="#serbia-baric"]').isVisible());
      assert(await page.locator('.front').isHidden());
      assert.equal(await page.locator('h1:visible').count(), 1);
      assert.equal(await page.locator('h1:visible').innerText(), 'Search results');
      await page.locator('#query').fill('Radio Moldova');
      await page.locator('#matches a[href$="#europe-transnistria"]').waitFor({timeout: 5000});
      await page.locator('#query').fill('Europe');
      assert.equal(await page.locator('#matches article').count(), 6);
      if (width === 390 || width === 1440) await page.screenshot({path: 'screens/search-' + width + '.png'});
      await page.locator('#load-more').click();
      assert.equal(await page.locator('#matches article').count(), 12);
      await page.locator('#query').fill('fgnews-no-matches-2026');
      assert.match(await page.locator('#result-count').innerText(), /No results/);
      assert(await page.locator('.pager').isHidden());
      assert.equal(await page.evaluate(() => document.body.scrollWidth), width);
      await page.locator('#query').press('Escape');
      assert.equal(await page.locator('#continued article').count(), 12);
      await page.locator('#show-fewer').click();
      assert.equal(await page.locator('#continued article').count(), 6);
      for (let i = 0; i < 25 && await page.locator('#load-more').isVisible(); i++) {
        await page.locator('#load-more').click();
      }
      const brief = page.locator('details').first();
      await brief.locator('summary').click();
      assert(await brief.locator('p').isVisible());
      const links = await page.locator('main article h1 a,main article h2 a').evaluateAll(nodes => nodes.map(a => a.href));
      assert.equal(links.length, new Set(links).size);
      assert.equal(links.length, 27 + data.stories.length);
      assert(await page.locator('#load-more').isHidden());
      const recent = {source: 'DW', desk: 'Global', title: 'Weekend policy update',
                      url: 'https://www.dw.com/en/policy/a-123', summary: '',
                      at: new Date(Date.now() - 60000).toISOString()};
      await page.route('https://raw.githubusercontent.com/**', r => r.fulfill({
        json: {...data, stories: [recent, ...data.stories]}
      }));
      await page.reload();
      await page.locator('#feature h1').filter({hasText: recent.title}).waitFor({timeout: 5000});
      assert.equal(await page.locator('#feature .summary').count(), 0);
      assert.equal(await page.locator('#feature .credit a').getAttribute('href'), recent.url);
      assert.equal(await page.locator('#headlines h2 a[href="' + recent.url + '"]').count(), 0);
      await page.goto('http://127.0.0.1:8765/italy.html');
      await page.locator('.open-search').click();
      await page.locator('#query').waitFor({timeout: 5000});
      assert(await page.locator('#query').evaluate(node => document.activeElement === node));
      if (width === 390) {
        const sample = data.stories[0];
        const stories = Array.from({length: 100}, (_, i) => ({
          ...sample, url: sample.url + '?story=' + i, title: 'Archived release ' + i,
          at: new Date(Date.now() - 60000 * (i + 1)).toISOString()
        }));
        await page.route('https://raw.githubusercontent.com/**', r => r.fulfill({ json: {version: 1, stories} }));
        await page.reload();
        await page.locator('#progress').filter({hasText: '11 of 127'}).waitFor({timeout: 5000});
        await page.locator('#query').fill('Archived release 99');
        assert.equal(await page.locator('#matches article').count(), 1);
        assert.equal(await page.locator('#matches h2').innerText(), 'Archived release 99');
      }
      if (width === 390) {
        for (const [desk, source, origin] of [
          ['Global', 'UN News', 'https://news.un.org/en/story/'],
          ['Markets', 'US SEC', 'https://www.sec.gov/newsroom/press-releases/'],
          ['AI', 'MIT News', 'https://news.mit.edu/2026/']
        ]) {
          const stories = Array.from({length: 9}, (_, i) => ({
            source, desk, url: origin + i, title: desk + ' update ' + i,
            at: new Date(Date.now() - 60000 * (i + 1)).toISOString(), summary: ''
          }));
          stories.push({...stories[0], url: 'https://other.invalid/news'});
          await page.route('https://raw.githubusercontent.com/**', r => r.fulfill({ json: {version: 1, stories} }));
          await page.goto('http://127.0.0.1:8765/' + desk.toLowerCase() + '.html');
          await page.locator('#wire .pager').getByText('6 of 9 stories').waitFor({timeout: 5000});
          await page.getByText('Load more').click();
          assert.equal(await page.locator('#wire article').count(), 9);
          assert.equal(await page.locator('#wire h2 a').first().getAttribute('href'), origin + '0');
          await page.getByText('Show fewer').click();
          assert.equal(await page.locator('#wire article').count(), 6);
          assert.equal(await page.evaluate(() => document.body.scrollWidth), width);
        }
      }
      // Only verified public page links may appear. No profile requests on load.
      assert.equal(await page.locator('footer nav a[href^="https:"]').count(), 0);
      const profiles = {instagram: 'https://www.instagram.com/fg_news_test/',
                        linkedin: 'https://www.linkedin.com/company/fg-news-test/'};
      await page.route('https://raw.githubusercontent.com/**',
                       r => r.fulfill({ json: {...data, profiles} }));
      await page.goto('http://127.0.0.1:8765/about.html');
      for (const [name, url] of Object.entries(profiles)) {
        const link = page.locator('footer .social-' + name);
        await link.waitFor({timeout: 5000});
        assert.equal(await link.getAttribute('href'), url);
        assert.equal(await link.getAttribute('rel'), 'me noopener noreferrer');
      }
      assert.equal(await page.evaluate(() => document.body.scrollWidth), width);
      await page.route('https://raw.githubusercontent.com/**', r => r.fulfill({
        json: {...data, profiles: {instagram: 'https://www.instagram.com.invalid/x/',
                                   linkedin: 'https://www.linkedin.com/in/personal/'}}
      }));
      await Promise.all([page.waitForResponse('https://raw.githubusercontent.com/**'), page.reload()]);
      await page.waitForLoadState('networkidle');
      assert.equal(await page.locator('footer nav a[href^="https:"]').count(), 0);
      assert.deepEqual(errors, []);
      await page.close();
      console.log('Front page OK at', width);
    }
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
