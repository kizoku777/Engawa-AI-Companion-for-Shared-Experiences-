// Phase 6: Compare all 7 methods (A..G) on 53x53 (2,809) directed transitions + expression amplitude preservation!
import { writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const stage4Dir = resolve(import.meta.dirname, '..');
const wtRoot = resolve(stage4Dir, '..', '..');
const V2 = require(join(wtRoot, 'character-animation-engine', 'engine.js'));
globalThis.EngawaEngine = V2;
const S4 = require(join(stage4Dir, 'IMPROVED_RENDERER', 'engine_stage4.js'));

const ids53 = [...new Set(V2.ACTIONS_53.map(a => a.id).filter(id => id !== 'sad_extra'))];
const methods = Object.keys(S4.METHOD_PRESETS);

function poseOf(eng, isA) {
  if (isA) {
    const v = eng.v2;
    const s = v.styleSprings.map(sp => sp.v);
    return [v.bodySwayX.v, v.bodyBobY.v, v.bodyTilt.v, v.headTurnX.v, v.headNodY.v, v.earMood.v * 6.5, v.hairSway.v, v.gazeOffsetX.v, v.gazeOffsetY.v, s[0] * 10, s[2], s[3], s[7], s[9]];
  }
  const s = eng.sStyle.map(sp => sp.v);
  return [eng.sSway.v, eng.sBob.v, eng.sTilt.v, eng.sTurn.v, eng.sNod.v, 0.5 * (eng.sEarL.v + eng.sEarR.v) * 6.5, eng.sHair.v, eng.sGazeX.v, eng.sGazeY.v, s[0] * 10, s[2], s[3], s[7], s[9]];
}

function evalMethodOnTransitions(method, pairs, fps = 60) {
  const dt = 1 / fps;
  const isA = method === 'A_v2_baseline';
  const jerks = [], accs = [], peakAmps = [];
  let highJerk = 0;

  for (const [a, b] of pairs) {
    const eng = new S4.Stage4AnimationEngine({}, { method, blinkSeed: 42 });
    eng.v2.autoBlink = false;
    eng.triggerAction53(a, 1, true);
    const poses = [];
    for (let i = 0; i < 24; i++) { eng.update(dt); poses.push(poseOf(eng, isA)); }
    const sw = poses.length;
    eng.triggerAction53(b, 2, true);
    for (let i = 0; i < 36; i++) { eng.update(dt); poses.push(poseOf(eng, isA)); }

    let maxA = 0, maxJ = 0, maxAmp = 0;
    let pv = null, pa = null;
    for (let i = 1; i < poses.length; i++) {
      const amp = Math.hypot(poses[i][0], poses[i][1], poses[i][2], poses[i][3], poses[i][4]);
      if (amp > maxAmp) maxAmp = amp;
      if (i >= sw - 2 && i < sw + 18) {
        const v = poses[i].map((x, k) => (x - poses[i - 1][k]) / dt);
        if (pv) {
          const acc = v.map((x, k) => (x - pv[k]) / dt);
          const an = Math.hypot(...acc);
          if (an > maxA) maxA = an;
          if (pa) {
            const j = acc.map((x, k) => (x - pa[k]) / dt);
            const jn = Math.hypot(...j);
            if (jn > maxJ) maxJ = jn;
          }
          pa = acc;
        }
        pv = v;
      }
    }
    jerks.push(maxJ);
    accs.push(maxA);
    peakAmps.push(maxAmp);
    if (maxJ > 45000) highJerk++;
  }
  jerks.sort((a, b) => a - b);
  accs.sort((a, b) => a - b);
  const meanAmp = peakAmps.reduce((a, b) => a + b, 0) / peakAmps.length;
  return {
    method,
    pairs: pairs.length,
    medianJerk60: Math.round(jerks[Math.floor(jerks.length / 2)]),
    p95Jerk60: Math.round(jerks[Math.floor(jerks.length * 0.95)]),
    medianAcc60: Math.round(accs[Math.floor(accs.length / 2)]),
    p95Acc60: Math.round(accs[Math.floor(accs.length * 0.95)]),
    highJerkCount: highJerk,
    meanMotionAmplitude: +meanAmp.toFixed(2),
  };
}

// Build full 2,809 pairs for A and G, and 265 representative stratified pairs for B..F ablations
const allPairs = [];
for (const a of ids53) for (const b of ids53) allPairs.push([a, b]);
const samplePairs = allPairs.filter((_, idx) => idx % 10 === 0);

const results = [];
for (const m of methods) {
  const useAll = (m === 'A_v2_baseline' || m === 'G_stage4_integrated');
  const res = evalMethodOnTransitions(m, useAll ? allPairs : samplePairs, 60);
  results.push(res);
  console.log(`${m.padEnd(22)} (n=${String(res.pairs).padStart(4)}): medJerk=${String(res.medianJerk60).padStart(6)} p95Jerk=${String(res.p95Jerk60).padStart(6)} highJerk=${String(res.highJerkCount).padStart(4)} meanAmp=${res.meanMotionAmplitude}`);
}

writeFileSync(join(stage4Dir, '.cache', 'phase6_transition_ablation.json'), JSON.stringify(results, null, 2));
