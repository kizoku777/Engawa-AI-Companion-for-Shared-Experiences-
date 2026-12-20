// Phase 3: Real Headless Edge CDP frame capture for Animation V2 across all 4 demos + loop boundary.
// Captures real RGBA PNG frames (transparent background) + full per-frame telemetry for Phase 3 & Phase 4 analysis.
import { launchBrowser, EDGE_CANDIDATES } from '../../../character-animation-engine/tools/cdp_client.mjs';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const stage4Dir = resolve(import.meta.dirname, '..');
const wtRoot = resolve(stage4Dir, '..', '..');
const runnerPath = join(wtRoot, 'character-animation-engine', 'demos', 'phase2', 'runner.html');
const outFramesRoot = join(stage4Dir, '.cache', 'v2_real_frames');
mkdirSync(outFramesRoot, { recursive: true });

const fps = 12; // 12 fps across 150s total = ~1,800 real Edge Canvas frames (includes loop wrap!)
const demos = ['game_coplay', 'anime_coview', 'study_focus', 'humor_inside_joke'];

function saveDataUrl(dataUrl, path) {
  const comma = dataUrl.indexOf(',');
  writeFileSync(path, Buffer.from(dataUrl.slice(comma + 1), 'base64'));
}

const exe = EDGE_CANDIDATES.find(p => existsSync(p));
if (!exe) throw new Error('No Edge/Chrome executable found');
const browser = await launchBrowser({ executable: exe, port: 19610 + (process.pid % 200) });

try {
  await browser.client.navigate(pathToFileURL(runnerPath).href, 'window.Phase2Demo && window.Phase2Demo.ready === true');
  const scenarios = await browser.client.evaluate('Phase2Demo.scenarioList()');
  const summary = { browser: browser.version.Browser, fps, capturedAt: new Date().toISOString(), demos: [] };

  for (const demoId of demos) {
    const sc = scenarios.find(s => s.id === demoId);
    if (!sc) throw new Error('Missing scenario: ' + demoId);
    const dir = join(outFramesRoot, demoId);
    mkdirSync(dir, { recursive: true });

    await browser.client.evaluate(`Phase2Demo.init('v2', ${JSON.stringify(demoId)}, {})`);
    // Capture full duration + 4 frames past loop boundary to audit loop continuity!
    const totalFrames = Math.floor(sc.duration * fps) + 4;
    const telemetry = [];
    const batch = 8;
    let idx = 0;
    const t0 = Date.now();
    while (idx < totalFrames) {
      const n = Math.min(batch, totalFrames - idx);
      const res = await browser.client.evaluate(`(() => {
        const out = [];
        for (let k = 0; k < ${n}; k++) {
          const url = Phase2Demo.renderBatch(1, ${fps}, 'transparent')[0];
          const tel = Phase2Demo.currentTelemetry();
          out.push({ url, tel });
        }
        return out;
      })()`);
      for (const item of res) {
        saveDataUrl(item.url, join(dir, `f_${String(idx).padStart(4, '0')}.png`));
        telemetry.push({ frame: idx, ...item.tel });
        idx++;
      }
    }
    writeFileSync(join(dir, 'telemetry.json'), JSON.stringify({ demoId, duration: sc.duration, fps, frames: telemetry }, null, 2));
    const ms = Date.now() - t0;
    summary.demos.push({ demoId, duration: sc.duration, frames: totalFrames, elapsedMs: ms });
    console.log(`Captured real V2 Edge frames: ${demoId} (${totalFrames} RGBA PNGs in ${ms}ms)`);
  }

  writeFileSync(join(outFramesRoot, 'capture_summary.json'), JSON.stringify(summary, null, 2));
} finally {
  await browser.close();
}
