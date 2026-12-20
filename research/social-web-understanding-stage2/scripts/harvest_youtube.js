// Harvest public YouTube watch URLs using the system Edge via playwright-core (no login).
const { chromium } = require('C:/Users/junca/AppData/Local/Temp/opencode/pw/node_modules/playwright-core');
const fs = require('fs');
const path = require('path');

const OUT = path.resolve(__dirname, '..', 'data', 'youtube_urls.json');
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';
const LANGS = [
  { lang: 'ja', locale: 'ja-JP', hl: 'ja', queries: ['科学 解説', '料理 レシピ'] },
  { lang: 'en', locale: 'en-US', hl: 'en', queries: ['science explained', 'cooking recipe'] },
  { lang: 'zh-Hant', locale: 'zh-TW', hl: 'zh-TW', queries: ['科學 解說', '料理 教學'] },
  { lang: 'zh-Hans', locale: 'zh-CN', hl: 'zh-CN', queries: ['科学 讲解', '美食 教程'] },
];
(async () => {
  const browser = await chromium.launch({ executablePath: EDGE, headless: true, args: ['--disable-gpu', '--hide-scrollbars'] });
  const out = [];
  const seenGlobal = new Set();
  for (const L of LANGS) {
    const ctx = await browser.newContext({ viewport: { width: 412, height: 915 }, locale: L.locale, userAgent: UA });
    const ids = [];
    for (const q of L.queries) {
      const page = await ctx.newPage();
      try {
        await page.goto('https://m.youtube.com/results?search_query=' + encodeURIComponent(q) + '&hl=' + L.hl, { waitUntil: 'domcontentloaded', timeout: 45000 });
        await page.waitForTimeout(3500);
        const hrefs = await page.$$eval('a[href*="watch?v="]', els => [...new Set(els.map(e => e.getAttribute('href')))]);
        for (const h of hrefs) {
          const m = String(h).match(/[?&]v=([A-Za-z0-9_-]{11})/);
          if (m && !ids.includes(m[1]) && !seenGlobal.has(m[1])) { ids.push(m[1]); seenGlobal.add(m[1]); }
        }
      } catch (e) { console.error('search fail', L.lang, q, String(e).slice(0, 120)); }
      await page.close();
    }
    console.log(L.lang, 'ids', ids.length, ids.slice(0, 5));
    for (const id of ids.slice(0, 16)) {
      out.push({
        category: 'youtube', lang: L.lang,
        url: `https://m.youtube.com/watch?v=${id}&hl=${L.hl}`,
        source: 'YouTube public watch page (mobile web, no login)',
        license_note: 'YouTube Terms / creator content; screenshot not committed; derived fixture only',
        storage: 'derived_only', harvested_at: new Date().toISOString(),
        meta: { video_id: id, hl: L.hl },
      });
    }
    await ctx.close();
  }
  await browser.close();
  fs.writeFileSync(OUT, JSON.stringify(out, null, 1));
  console.log('wrote', out.length, OUT);
})().catch(e => { console.error(e); process.exit(1); });
