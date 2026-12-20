// Capture real public web pages with the installed Edge browser via playwright-core.
// Saves screenshots to a temp directory (outside repo) and DOM-derived evidence to data/real_screens_raw.json.
const { chromium } = require('C:/Users/junca/AppData/Local/Temp/opencode/pw/node_modules/playwright-core');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const ROOT = path.resolve(__dirname, '..');
const TEMP_SHOTS = 'C:/Users/junca/AppData/Local/Temp/opencode/sweb2_shots';
const OUT = path.join(ROOT, 'data', 'real_screens_raw.json');
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';
const LOCALES = {
  ja: { locale: 'ja-JP', accept: 'ja-JP,ja;q=0.9,en;q=0.5' },
  en: { locale: 'en-US', accept: 'en-US,en;q=0.9' },
  'zh-Hant': { locale: 'zh-TW', accept: 'zh-TW,zh;q=0.9,en;q=0.5' },
  'zh-Hans': { locale: 'zh-CN', accept: 'zh-CN,zh;q=0.9,en;q=0.5' },
};

function loadCandidates() {
  const a = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'url_candidates.json'), 'utf8'));
  const b = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'youtube_urls.json'), 'utf8'));
  const all = [...b, ...a];
  const seen = new Set();
  const out = [];
  for (const c of all) {
    if (seen.has(c.url)) continue;
    seen.add(c.url);
    out.push({ ...c, screen_id: 's' + String(out.length + 1).padStart(4, '0') + '_' + c.category + '_' + c.lang.replace('-', '') });
  }
  return out;
}

const EXTRACT_FN = () => {
  const W = window.innerWidth, H = window.innerHeight;
  const inView = r => r && r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < H && r.right > 0 && r.left < W;
  const chunks = [];
  const skipTags = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG']);
  const isVisible = el => {
    let cur = el;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      const cs = getComputedStyle(cur);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity || '1') < 0.05) return false;
      cur = cur.parentElement;
    }
    return true;
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node; let nChunks = 0;
  const range = document.createRange();
  while ((node = walker.nextNode()) && nChunks < 1600) {
    const raw = node.nodeValue || '';
    if (!raw.trim()) continue;
    const el = node.parentElement;
    if (!el || skipTags.has(el.tagName) || !isVisible(el)) continue;
    const elRect = el.getBoundingClientRect();
    if (!inView(elRect)) continue;
    const text = raw.replace(/[ \t\r\n]+/g, ' ');
    const re = /[A-Za-z0-9_@#][A-Za-z0-9_@#.,'’\-]*|[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]|[^\s]/g;
    let m;
    while ((m = re.exec(text)) && nChunks < 1600) {
      try {
        range.setStart(node, Math.min(m.index, raw.length));
        range.setEnd(node, Math.min(m.index + m[0].length, raw.length));
      } catch (e) { continue; }
      const rects = range.getClientRects();
      let used = false;
      for (const r of rects) {
        if (inView(r) && r.width > 0.5 && r.height > 2) {
          chunks.push({ t: m[0], x: r.left, y: r.top, w: r.width, h: r.height });
          nChunks++; used = true; break;
        }
      }
    }
  }
  // group chunks into rendered lines by vertical proximity
  chunks.sort((a, b) => (a.y - b.y) || (a.x - b.x));
  const lines = [];
  for (const ch of chunks) {
    let placed = false;
    for (let i = lines.length - 1; i >= Math.max(0, lines.length - 8); i--) {
      const L = lines[i];
      if (Math.abs(ch.y - L.y) <= Math.max(2.5, 0.45 * Math.min(ch.h, L.h))) {
        L.items.push(ch); placed = true; break;
      }
    }
    if (!placed) lines.push({ y: ch.y, h: ch.h, items: [ch] });
  }
  const outLines = [];
  for (const L of lines) {
    L.items.sort((a, b) => a.x - b.x);
    let txt = '';
    let prev = null;
    for (const it of L.items) {
      if (prev && /[A-Za-z0-9]/.test(prev.t.slice(-1)) && /[A-Za-z0-9]/.test(it.t[0])) txt += ' ';
      txt += it.t; prev = it;
    }
    txt = txt.trim();
    if (!txt) continue;
    const x0 = Math.min(...L.items.map(i => i.x)), y0 = Math.min(...L.items.map(i => i.y));
    const x1 = Math.max(...L.items.map(i => i.x + i.w)), y1 = Math.max(...L.items.map(i => i.y + i.h));
    if (txt.length <= 500) outLines.push({ text: txt, bbox: [Math.round(x0), Math.round(y0), Math.round(x1 - x0), Math.round(y1 - y0)] });
  }
  // AX-like visible element blocks (browser DOM/accessibility proxy, not Android AccessibilityService)
  const axNodes = [];
  const els = document.querySelectorAll('h1,h2,h3,h4,p,li,blockquote,figcaption,pre,td,th,a,button,label,span');
  for (const el of els) {
    if (axNodes.length >= 220) break;
    if (!isVisible(el)) continue;
    const r = el.getBoundingClientRect();
    if (!inView(r) || r.width < 2 || r.height < 2) continue;
    const ownText = (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
    if (!ownText || ownText.length > 800) continue;
    // prefer leaf-ish nodes
    const blockKids = el.querySelectorAll('p,div,li,h1,h2,h3,section,article').length;
    if (blockKids > 0) continue;
    const tag = el.tagName.toLowerCase();
    axNodes.push({
      i: axNodes.length, tag, role: el.getAttribute('role') || tag,
      cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 100) : '',
      text: ownText, bounds: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
      clickable: tag === 'a' || tag === 'button' || el.getAttribute('role') === 'button' || el.onclick != null,
      heading: /^h[1-4]$/.test(tag) || el.getAttribute('role') === 'heading',
      href: tag === 'a' ? (el.href || '') : '',
    });
  }
  const imgs = [...document.images].filter(im => {
    const r = im.getBoundingClientRect(); return inView(r) && r.width >= 20 && r.height >= 20;
  }).slice(0, 30).map(im => {
    const r = im.getBoundingClientRect();
    return { alt: (im.alt || '').slice(0, 300), src: (im.currentSrc || im.src || '').slice(0, 300),
             bounds: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)] };
  });
  const regions = {};
  for (const [name, sel] of [['header', 'header'], ['nav', 'nav'], ['main', 'main,article'], ['aside', 'aside'], ['footer', 'footer'], ['video', 'video,iframe']]) {
    regions[name] = [...document.querySelectorAll(sel)].slice(0, 4).map(el => {
      const r = el.getBoundingClientRect();
      return { bounds: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
               text: (el.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 500) };
    });
  }
  const meta = {};
  for (const sel of ['meta[property="og:title"]', 'meta[property="og:description"]', 'meta[name="description"]', 'meta[name="author"]', 'meta[property="og:site_name"]']) {
    const el = document.querySelector(sel); if (el) meta[sel] = (el.content || '').slice(0, 500);
  }
  return {
    page_title: document.title, lang_attr: document.documentElement.lang || '', url: location.href,
    viewport: { w: W, h: H, scrollY: window.scrollY, scrollHeight: document.documentElement.scrollHeight },
    lines: outLines, text: outLines.map(l => l.text).join('\n').slice(0, 12000),
    headings: [...document.querySelectorAll('h1,h2,h3')].slice(0, 12).map(e => (e.innerText || '').trim().slice(0, 200)).filter(Boolean),
    ax_nodes: axNodes, images: imgs, regions: regions, meta: meta,
    anchors: [...document.querySelectorAll('a')].filter(a => { const r = a.getBoundingClientRect(); return inView(r) && (a.innerText || '').trim(); }).slice(0, 40).map(a => ({ text: (a.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 160), href: (a.href || '').slice(0, 300) })),
  };
};

function detectLang(text, hint) {
  if (!text) return hint || 'en';
  const kana = (text.match(/[\u3040-\u30ff]/g) || []).length;
  const han = (text.match(/[\u4e00-\u9fff]/g) || []).length;
  const latin = (text.match(/[A-Za-z]/g) || []).length;
  if (kana >= 3 && kana > han * 0.08) return 'ja';
  if (han >= 4 && han > latin) {
    // heuristic: presence of common simplified-only chars vs traditional-only chars
    const simp = '这个们图书馆学习国电开发实现时间国际区台湾网说汉语车东华见长门问间闻';
    const trad = '這個們圖書館學習國電開發實現時間國際區臺灣網說漢語車東華見長門問間聞';
    let s = 0, t = 0; for (const ch of text) { if (simp.includes(ch)) s++; if (trad.includes(ch)) t++; }
    if (s > t + 1) return 'zh-Hans';
    if (t > s + 1) return 'zh-Hant';
    if (s >= 1) return 'zh-Hans';
    if (t >= 1) return 'zh-Hant';
    return hint && hint.startsWith('zh') ? hint : 'zh-Hans';
  }
  return latin > 10 ? 'en' : (hint || 'en');
}

async function processOne(browser, cand, idx, total) {
  const L = LOCALES[cand.lang] || LOCALES.en;
  const context = await browser.newContext({
    viewport: { width: 412, height: 915 }, locale: L.locale, userAgent: UA,
    extraHTTPHeaders: { 'Accept-Language': L.accept },
    ignoreHTTPSErrors: true,
  });
  const page = await context.newPage();
  await page.route('**/*', route => {
    const rt = route.request().resourceType();
    if (rt === 'media' || rt === 'font') return route.abort();
    return route.continue();
  });
  const rec = {
    screen_id: cand.screen_id, category: cand.category, lang_hint: cand.lang, lang_detected: null,
    url: cand.url, requested_source: cand.source, license_note: cand.license_note, storage: cand.storage,
    meta_candidate: cand.meta || {}, captured_at: new Date().toISOString(), valid: false, error: null,
    screenshot_temp: null, screenshot_sha256: null, final_url: null, http_status: null,
  };
  try {
    const resp = await page.goto(cand.url, { waitUntil: 'domcontentloaded', timeout: 50000 });
    rec.http_status = resp ? resp.status() : null;
    const waitMs = cand.category === 'youtube' ? 4200 : (cand.category === 'x_sns' ? 3200 : 2600);
    await page.waitForTimeout(waitMs);
    if (cand.category === 'youtube') {
      // wait a little more for title metadata render; dismiss nothing automatically (real page)
      await page.waitForTimeout(800);
    }
    const data = await page.evaluate(EXTRACT_FN);
    const shotPath = path.join(TEMP_SHOTS, cand.screen_id + '.jpg');
    await page.screenshot({ path: shotPath, type: 'jpeg', quality: 80, animations: 'disabled', timeout: 20000 });
    const buf = fs.readFileSync(shotPath);
    rec.screenshot_temp = shotPath.replace(/\\/g, '/');
    rec.screenshot_sha256 = crypto.createHash('sha256').update(buf).digest('hex');
    rec.screenshot_bytes = buf.length;
    rec.final_url = data.url; rec.page_title = (data.page_title || '').slice(0, 400);
    rec.lang_attr = data.lang_attr; rec.viewport = data.viewport;
    rec.dom = {
      lines: data.lines.slice(0, 180), text: data.text, headings: data.headings,
      ax_nodes: data.ax_nodes, images: data.images, regions: data.regions, meta: data.meta, anchors: data.anchors,
    };
    const dt = detectLang(data.text, cand.lang);
    rec.lang_detected = dt;
    // validity heuristics per category
    const txt = (data.text || '').trim();
    let ok = rec.http_status && rec.http_status < 400 && txt.length >= 90 && data.lines.length >= 3;
    const low = (data.page_title + ' ' + txt).toLowerCase();
    if (cand.category === 'x_sns') {
      if ((cand.meta || {}).subtype === 'x_embed') {
        ok = ok && !/this (tweet|post) is unavailable|nothing to see here|something went wrong/.test(low) && (txt.includes('@') || txt.length > 140);
        // require actual embedded post card
        ok = ok && (data.ax_nodes.some(n => n.tag === 'article') || data.regions.main.length > 0 || txt.length > 160);
      } else {
        ok = ok && !/not found|page not found|404/.test(low.slice(0, 200));
      }
    }
    if (cand.category === 'youtube') ok = ok && /youtube/i.test(data.page_title || '') && txt.length >= 120;
    if (/just a moment|checking your browser|enable javascript|captcha|access denied|403 forbidden|attention required/i.test(low.slice(0, 300))) ok = false;
    rec.valid = !!ok;
    rec.dom_text_len = txt.length;
    rec.n_lines = data.lines.length;
    rec.n_ax = data.ax_nodes.length;
  } catch (e) {
    rec.error = String(e).slice(0, 300);
    rec.valid = false;
    try { if (!fs.existsSync(rec.screenshot_temp || '')) await page.screenshot({ path: path.join(TEMP_SHOTS, cand.screen_id + '_err.jpg'), type: 'jpeg', quality: 60, timeout: 8000 }).catch(() => {}); } catch (_) {}
  } finally {
    await context.close().catch(() => {});
  }
  if (idx % 10 === 0) console.log('progress', idx, '/', total, cand.category, cand.lang, rec.valid, rec.lang_detected, rec.error ? rec.error.slice(0, 60) : '');
  return rec;
}

(async () => {
  fs.mkdirSync(TEMP_SHOTS, { recursive: true });
  const cands = loadCandidates();
  console.log('candidates', cands.length);
  const browser = await chromium.launch({ executablePath: EDGE, headless: true, args: ['--disable-gpu', '--hide-scrollbars', '--disable-dev-shm-usage'] });
  const results = new Array(cands.length);
  let next = 0;
  const WORKERS = 4;
  async function worker() {
    while (true) {
      const i = next++;
      if (i >= cands.length) break;
      results[i] = await processOne(browser, cands[i], i, cands.length);
      if (i % 20 === 0) fs.writeFileSync(OUT, JSON.stringify(results.filter(Boolean), null, 1));
    }
  }
  await Promise.all(Array.from({ length: WORKERS }, () => worker()));
  await browser.close();
  fs.writeFileSync(OUT, JSON.stringify(results.filter(Boolean), null, 1));
  const valid = results.filter(r => r && r.valid);
  const cnt = {};
  for (const r of valid) { const k = r.category + ':' + r.lang_hint; cnt[k] = (cnt[k] || 0) + 1; }
  console.log('DONE valid', valid.length, '/', cands.length, cnt);
})().catch(e => { console.error(e); process.exit(1); });
