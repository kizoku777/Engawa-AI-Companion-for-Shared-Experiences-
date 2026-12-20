// Phase 6, 7, 8, 9: Real Headless Edge CDP Capture for Stage 4 Methods A–G, all 4 demos, 18 emotion/humor stills, and perf benchmarks.
import { launchBrowser, EDGE_CANDIDATES } from '../../../character-animation-engine/tools/cdp_client.mjs';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const stage4Dir = resolve(import.meta.dirname, '..');
const runnerPath = join(stage4Dir, 'IMPROVED_RENDERER', 'stage4_runner.html');
const s4FramesRoot = join(stage4Dir, '.cache', 'stage4_real_frames');
const abRoot = join(stage4Dir, '.cache', 'ablation_frames');
const emoRoot = join(stage4Dir, '.cache', 'emotion_humor_stills');
mkdirSync(s4FramesRoot, { recursive: true });
mkdirSync(abRoot, { recursive: true });
mkdirSync(emoRoot, { recursive: true });

function saveDataUrl(dataUrl, path) {
  const comma = dataUrl.indexOf(',');
  writeFileSync(path, Buffer.from(dataUrl.slice(comma + 1), 'base64'));
}

const exe = EDGE_CANDIDATES.find(p => existsSync(p));
if (!exe) throw new Error('No Edge/Chrome executable found');
const browser = await launchBrowser({ executable: exe, port: 19660 + (process.pid % 200) });

try {
  await browser.client.navigate(pathToFileURL(runnerPath).href, 'window.Stage4Runner && window.Stage4Runner.ready === true');
  const scenarios = await browser.client.evaluate('Stage4Runner.scenarios');
  const methods = await browser.client.evaluate('Stage4Runner.methods');

  // 1. Phase 6: Capture all 7 methods (A..G) on humor_inside_joke (first 12s @ 10fps = 120 real Edge frames each)
  const abStats = [];
  for (const m of methods) {
    const d = join(abRoot, m);
    mkdirSync(d, { recursive: true });
    await browser.client.evaluate(`Stage4Runner.init(${JSON.stringify(m)}, 'humor_inside_joke')`);
    const nFrames = 120;
    const telList = [];
    for (let i = 0; i < nFrames; i += 8) {
      const batch = Math.min(8, nFrames - i);
      const res = await browser.client.evaluate(`Stage4Runner.stepAndCapture(${batch}, 10, 'transparent')`);
      for (let k = 0; k < res.length; k++) {
        saveDataUrl(res[k].url, join(d, `f_${String(i + k).padStart(4, '0')}.png`));
        telList.push({ frame: i + k, ...res[k].tel });
      }
    }
    writeFileSync(join(d, 'telemetry.json'), JSON.stringify({ method: m, fps: 10, frames: telList }, null, 2));
    const bench = await browser.client.evaluate(`Stage4Runner.benchmark(${JSON.stringify(m)}, 'humor_inside_joke', 300, 60)`);
    abStats.push(bench);
    console.log(`Ablation ${m}: render p50=${bench.total.p50}ms p95=${bench.total.p95}ms meshInv=${bench.mesh.inversions} J=[${bench.mesh.minAreaRatio.toFixed(3)},${bench.mesh.maxAreaRatio.toFixed(3)}]`);
  }
  writeFileSync(join(stage4Dir, '.cache', 'edge_ablation_bench.json'), JSON.stringify({ browser: browser.version.Browser, results: abStats }, null, 2));

  // 2. Phase 6 & 9: Capture full Stage 4 G_stage4_integrated on ALL 4 demos @ 12fps (exact match to V2 frames!)
  const fps = 12;
  for (const sc of scenarios) {
    const d = join(s4FramesRoot, sc.id);
    mkdirSync(d, { recursive: true });
    await browser.client.evaluate(`Stage4Runner.init('G_stage4_integrated', ${JSON.stringify(sc.id)})`);
    const totalFrames = Math.floor(sc.duration * fps) + 4;
    const telList = [];
    const t0 = Date.now();
    for (let i = 0; i < totalFrames; i += 8) {
      const batch = Math.min(8, totalFrames - i);
      const res = await browser.client.evaluate(`Stage4Runner.stepAndCapture(${batch}, ${fps}, 'transparent')`);
      for (let k = 0; k < res.length; k++) {
        saveDataUrl(res[k].url, join(d, `f_${String(i + k).padStart(4, '0')}.png`));
        telList.push({ frame: i + k, ...res[k].tel });
      }
    }
    writeFileSync(join(d, 'telemetry.json'), JSON.stringify({ demoId: sc.id, duration: sc.duration, fps, frames: telList }, null, 2));
    console.log(`Stage 4 G captured ${sc.id}: ${totalFrames} RGBA frames in ${Date.now() - t0}ms`);
  }

  // 3. Phase 7: Capture all 18 Emotion & Nonverbal Humor Stills (V2 vs Stage 4 G)
  const targets18 = [
    { id: '01_small_joy', label: '小さな喜び', sub: '「あ、うまくいきましたね！」', emotionSpec: 'joy_small', steps: 25 },
    { id: '02_big_joy', label: '大喜び', sub: '「やったー！大勝利です！」', emotionSpec: 'comeback_victory', steps: 32 },
    { id: '03_anger', label: '怒り', sub: '「むっ、それはずるいです！」', emotionSpec: 'anger', steps: 26 },
    { id: '04_sadness', label: '悲しみ', sub: '「うぅ…惜しかったですね…」', emotionSpec: 'unexpected_defeat', steps: 35 },
    { id: '05_tension', label: '緊張', sub: '「…きますよ、集中して！」', emotionSpec: 'tension', steps: 30 },
    { id: '06_surprise', label: '驚き', sub: '「えっ！？今の見ました！？」', emotionSpec: 'surprise', steps: 14 },
    { id: '07_relief', label: '安堵', sub: '「ふぅ…助かりましたね」', emotionSpec: 'relief', steps: 34 },
    { id: '08_suspicion', label: '疑い', sub: '「…本当ですかぁ？」', emotionSpec: 'suspicion', steps: 32 },
    { id: '09_curiosity', label: '好奇心', sub: '「おっ、あれ何でしょう？」', emotionSpec: 'curiosity', steps: 32 },
    { id: '10_exasperated', label: '呆れ', sub: '「もう、また突っ込んで…」', emotionSpec: 'exasperated', steps: 28 },
    { id: '11_shyness', label: '照れ', sub: '「そ、そんな褒められても…」', emotionSpec: 'shyness', steps: 32 },
    { id: '12_confusion', label: '困惑', sub: '「うーん、どうなってるんだろ？」', emotionSpec: 'confusion', steps: 30 },
    { id: '13_moved', label: '感動', sub: '「……いいお話でしたね」', emotionSpec: 'moved', steps: 45 },
    { id: '14_smug', label: '得意げ', sub: '「ほら、言った通りでしょ？」', routine: 'smug_pride', steps: 36 },
    { id: '15_mischievous', label: 'いたずらっぽさ', sub: '「ふふっ、内緒ですよ？」', emotionSpec: 'mischievous_smile', steps: 34 },
    { id: '16_pre_joke_pause', label: '冗談直前の間', sub: '「……（じーっ）」', routine: 'side_glance_pause', steps: 38 },
    { id: '17_silent_tsukkomi', label: '無言のツッコミ', sub: '「（無言の横目ツッコミ）」', routine: 'silent_tsukkomi', steps: 36 },
    { id: '18_awkward_miss', label: '予想が外れた気まずさ', sub: '「あ、あれ…？外れちゃった…」', emotionSpec: 'prediction_miss', steps: 32 },
  ];

  const emoManifest = [];
  for (const t of targets18) {
    const v2r = await browser.client.evaluate(`Stage4Runner.setEmotionPose('idle', 1.0, ${JSON.stringify({ ...t, method: 'A_v2_baseline', bg: 'color' })})`);
    const s4r = await browser.client.evaluate(`Stage4Runner.setEmotionPose('idle', 1.0, ${JSON.stringify({ ...t, method: 'G_stage4_integrated', bg: 'color' })})`);
    saveDataUrl(v2r.url, join(emoRoot, `${t.id}_v2.png`));
    saveDataUrl(s4r.url, join(emoRoot, `${t.id}_s4.png`));
    emoManifest.push({ ...t, v2Tel: v2r.tel, s4Tel: s4r.tel });
  }
  writeFileSync(join(emoRoot, 'manifest.json'), JSON.stringify(emoManifest, null, 2));
  console.log(`Captured all 18 Emotion/Humor A/B stills (36 real Edge PNGs)`);

  // 4. Phase 8: Real Edge performance comparison (V2 vs Stage 4 G across 4 demos @ 60fps & 30fps)
  const perfComp = [];
  for (const m of ['A_v2_baseline', 'G_stage4_integrated']) {
    for (const sc of scenarios) {
      const b60 = await browser.client.evaluate(`Stage4Runner.benchmark(${JSON.stringify(m)}, ${JSON.stringify(sc.id)}, 600, 60)`);
      const b30 = await browser.client.evaluate(`Stage4Runner.benchmark(${JSON.stringify(m)}, ${JSON.stringify(sc.id)}, 300, 30)`);
      perfComp.push({ method: m, scenario: sc.id, fps60: b60, fps30: b30 });
    }
  }
  writeFileSync(join(stage4Dir, '.cache', 'phase8_edge_perf.json'), JSON.stringify({ browser: browser.version.Browser, runs: perfComp }, null, 2));
  console.log('Phase 8 Edge perf benchmark complete.');
} finally {
  await browser.close();
}
