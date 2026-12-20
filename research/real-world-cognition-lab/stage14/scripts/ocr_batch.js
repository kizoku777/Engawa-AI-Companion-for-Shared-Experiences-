#!/usr/bin/env node
/* Stage 13 social/web: batch OCR with tesseract.js (WASM, CPU only; no API).
 * Usage: node ocr_batch.js <jobs.json> <out_dir> [max_side]
 * jobs.json: [{"id": "...", "path": "...", "langs": "jpn+eng"}]
 * Writes <out_dir>/<id>.json with lines + words + bboxes; resumes by skipping existing outputs.
 * Tesseract.js is resolved from NODE_PATH (default %TEMP%/opencode/sweb_node/node_modules).
 */
const fs = require('fs');
const path = require('path');
const T = require('tesseract.js');

function loadJobs(file) {
  let j = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (typeof j === 'string') j = JSON.parse(fs.readFileSync(j, 'utf8'));
  return j;
}

(async () => {
  const jobsFile = process.argv[2];
  const outDir = process.argv[3];
  const jobs = loadJobs(jobsFile);
  fs.mkdirSync(outDir, { recursive: true });
  const byLang = {};
  for (const j of jobs) {
    if (!j.path || !fs.existsSync(j.path)) continue;
    const out = path.join(outDir, j.id + '.json');
    if (fs.existsSync(out)) continue;
    (byLang[j.langs || 'eng'] = byLang[j.langs || 'eng'] || []).push(j);
  }
  const langKeys = Object.keys(byLang);
  console.log('[ocr] pending', jobs.length, 'groups', langKeys.map(k => k + ':' + byLang[k].length).join(', '));
  const t0 = Date.now();
  let done = 0;
  const cacheDir = process.env.SWEB_TESSDATA || path.join(require('os').tmpdir(), 'opencode', 'sweb_node', 'tessdata');
  fs.mkdirSync(cacheDir, { recursive: true });
  for (const langs of langKeys) {
    const worker = await T.createWorker(langs, 1, { cachePath: cacheDir, logger: () => {}, errorHandler: () => {} });
    for (const j of byLang[langs]) {
      const t = Date.now();
      try {
        const { data } = await worker.recognize(j.path);
        const lines = (data.lines || []).map(l => ({ text: l.text, conf: l.confidence, bbox: l.bbox }));
        const words = (data.words || []).map(w => ({ text: w.text, conf: w.confidence, bbox: w.bbox }));
        const rec = { id: j.id, langs, path: j.path, ms: Date.now() - t, text: data.text || '', lines, words,
                      image_size: data.imageSize || null };
        fs.writeFileSync(path.join(outDir, j.id + '.json'), JSON.stringify(rec));
        done++;
        console.log('[ocr]', j.id, 'lines', lines.length, 'words', words.length, (Date.now() - t) + 'ms', 'done', done);
      } catch (e) {
        fs.writeFileSync(path.join(outDir, j.id + '.json'), JSON.stringify({ id: j.id, error: String(e) }));
        console.log('[ocr] FAIL', j.id, String(e).slice(0, 120));
      }
    }
    await worker.terminate();
  }
  console.log('[ocr] ALL_DONE', done, 'elapsed_s', ((Date.now() - t0) / 1000).toFixed(1));
})();
