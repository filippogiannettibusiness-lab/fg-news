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
      assert.equal(await page.locator('h1').count(), 1);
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
      const brief = page.locator('details').first();
      await brief.locator('summary').click();
      assert(await brief.locator('p').isVisible());
      assert.equal(page.frames().length, 1);
      if (width === 1440) {
        await brief.locator('summary').click();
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
      assert.deepEqual(errors, []);
      await page.close();
      console.log('Front page OK at', width);
    }
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
