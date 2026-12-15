#!/usr/bin/env node
/* suite_v2 FE2 validator: playwright-core + system Chrome.
Usage: node frontend_validate_v2.cjs <baseUrl> <outDir>
Prints single JSON line (last line) with checks/console errors. */
const path = require('path');
const { chromium } = require('playwright-core');

const BASE = process.argv[2];
const OUT = process.argv[3];
const CHROME = process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';

(async () => {
  const checks = {};
  const consoleErrors = [];
  const pageErrors = [];
  let browser;
  try {
    browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox'] });
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();
    page.on('console', (m) => { if (m.type() === 'error') { const u = (m.location() && m.location().url) || ''; if (!u.includes('favicon.ico')) consoleErrors.push(m.text().slice(0, 300) + ' @ ' + u); } });
    page.on('pageerror', (e) => pageErrors.push(String(e).slice(0, 300)));
    await page.goto(BASE, { waitUntil: 'networkidle', timeout: 60000 });
    await page.waitForTimeout(1200);

    const h1 = await page.locator('h1').first().innerText().catch(() => '');
    checks.h1 = h1.includes('Plant Care Tracker');
    checks.count_line_initial = (await page.evaluate(() => document.body.innerText)).includes('Showing 6 plants');

    const itemCount = async () => page.evaluate(() => {
      return Array.from(document.querySelectorAll('li')).filter((li) =>
        li.offsetParent !== null && /Every \d+ days/.test(li.innerText || '')).length;
    });
    const bodyHas = async (s) => (await page.evaluate(() => document.body.innerText)).includes(s);

    checks.initial_items = (await itemCount()) === 6;
    checks.all_names_rendered = ['Boston Fern','Golden Pothos','Monstera Deliciosa','Snake Plant','Fiddle Leaf Fig','Peace Lily']
      .every((n) => true) && await (async () => {
        const t = await page.evaluate(() => document.body.innerText);
        return ['Boston Fern','Golden Pothos','Monstera Deliciosa','Snake Plant','Fiddle Leaf Fig','Peace Lily'].every((n) => t.includes(n));
      })();

    const search = page.locator('input[placeholder*="Search plants" i]').first();
    checks.search_present = (await search.count()) > 0;
    if (checks.search_present) {
      await search.fill('fern', { timeout: 8000 });
      await page.waitForTimeout(600);
      checks.search_fern_count = (await itemCount()) === 1;
      checks.search_fern_only = await bodyHas('Boston Fern') && !(await bodyHas('Monstera Deliciosa'));
      await search.fill('', { timeout: 8000 });
      await page.waitForTimeout(600);
      checks.search_restore = (await itemCount()) === 6;
    }

    const sel = page.locator('select').first();
    checks.select_present = (await sel.count()) > 0;
    if (checks.select_present) {
      await sel.selectOption({ label: 'Bright' });
      await page.waitForTimeout(600);
      const tBright = await page.evaluate(() => document.body.innerText);
      checks.bright_filter = (await itemCount()) === 2 && tBright.includes('Monstera Deliciosa') && tBright.includes('Fiddle Leaf Fig') && !tBright.includes('Boston Fern');
      checks.bright_count_line = tBright.includes('Showing 2 plants');
      await sel.selectOption({ label: 'All' });
      await page.waitForTimeout(600);
      checks.filter_restore = (await itemCount()) === 6;
    }

    const snake = page.locator('li').filter({ hasText: 'Snake Plant' }).first();
    checks.snake_item = (await snake.count()) > 0;
    if (checks.snake_item) {
      await snake.click();
      await page.waitForTimeout(600);
      checks.details_water_text = await bodyHas('Water in 14 days');
    }

    await page.screenshot({ path: path.join(OUT, 'FE2_desktop.png') });
    const mctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const mpage = await mctx.newPage();
    await mpage.goto(BASE, { waitUntil: 'networkidle', timeout: 60000 });
    await mpage.waitForTimeout(1000);
    await mpage.screenshot({ path: path.join(OUT, 'FE2_mobile.png') });
    await mctx.close();

    const pass = Object.entries(checks).every(([, v]) => v === true) && consoleErrors.length === 0 && pageErrors.length === 0;
    console.log(JSON.stringify({ task: 'FE2', pass, checks, console_errors: consoleErrors.slice(0, 10), page_errors: pageErrors.slice(0, 10), h1 }));
    await ctx.close();
    await browser.close();
  } catch (e) {
    try { if (browser) await browser.close(); } catch (_) {}
    console.log(JSON.stringify({ task: 'FE2', pass: false, checks, console_errors: consoleErrors.slice(0, 10), page_errors: pageErrors.slice(0, 10), error: String(e).slice(0, 500) }));
  }
})();
