#!/usr/bin/env python3
"""Build standalone offline Stage 4 runner HTML embedding Stage 2 27 WebP pack + V2 engine + Stage 4 engine."""
import json
import pathlib
import re

STAGE4_DIR = pathlib.Path(__file__).resolve().parent.parent
WT_ROOT = STAGE4_DIR.parent.parent
STAGE2_HTML = WT_ROOT / "research" / "character-visual-consistency-lab" / "stage2" / "Engawa-Stage2.html"
V2_ENGINE = WT_ROOT / "character-animation-engine" / "engine.js"
S4_ENGINE = STAGE4_DIR / "IMPROVED_RENDERER" / "engine_stage4.js"
OUT_HTML = STAGE4_DIR / "IMPROVED_RENDERER" / "stage4_runner.html"


def main():
    s2 = STAGE2_HTML.read_text(encoding="utf-8")
    pairs = dict(re.findall(r'"?([a-z_]+)"?\s*:\s*"(data:image/webp;base64,[A-Za-z0-9+/=]+)"', s2))
    assert len(pairs) >= 27, f"Expected 27 WebP assets, got {len(pairs)}"

    html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>Engawa Stage 4 Runner (V2 vs Stage 4 Methods A-G)</title>
<style>
  body {{ margin:0; background:#14131d; color:#f2eef8; font-family:sans-serif; display:flex; gap:16px; padding:16px; }}
  canvas {{ background:transparent; border:1px solid #333; border-radius:10px; }}
</style>
</head>
<body>
  <canvas id="c" width="640" height="640"></canvas>
<script>
const PACK = {json.dumps(pairs, ensure_ascii=False)};
</script>
<script>
{V2_ENGINE.read_text(encoding="utf-8")}
</script>
<script>
{S4_ENGINE.read_text(encoding="utf-8")}
</script>
<script>
(async () => {{
  const art = {{}};
  await Promise.all(Object.keys(PACK).map(async k => {{
    const im = new Image(); im.src = PACK[k]; await im.decode(); art[k] = im;
  }}));
  const cv = document.getElementById('c');
  const ctx = cv.getContext('2d');
  let engine = null;
  let mode = 'stage4';

  function renderFrame(bgMode) {{
    ctx.clearRect(0, 0, cv.width, cv.height);
    if (bgMode === 'color') {{
      const g = ctx.createRadialGradient(320, 220, 40, 320, 320, 420);
      g.addColorStop(0, '#2a2640'); g.addColorStop(1, '#161422');
      ctx.fillStyle = g; ctx.fillRect(0, 0, cv.width, cv.height);
      const tmp = document.createElement('canvas'); tmp.width = 640; tmp.height = 640;
      engine.render(tmp.getContext('2d'), 640, 640);
      ctx.drawImage(tmp, 0, 0);
    }} else {{
      engine.render(ctx, 640, 640);
    }}
    return cv.toDataURL('image/png');
  }}

  window.Stage4Runner = {{
    ready: true,
    methods: Object.keys(window.EngawaStage4.METHOD_PRESETS),
    scenarios: window.EngawaEngine.DEMO_SCENARIOS.map(s => ({{ id: s.id, title: s.title, duration: s.duration }})),
    init(method, scenarioId) {{
      engine = new window.EngawaStage4.Stage4AnimationEngine(art, {{ method: method || 'G_stage4_integrated', blinkSeed: 0x51ed270b }});
      if (scenarioId) engine.startScenario(scenarioId);
      return true;
    }},
    setEmotionPose(emotion, power, extra = {{}}) {{
      engine = new window.EngawaStage4.Stage4AnimationEngine(art, {{ method: extra.method || 'G_stage4_integrated', blinkSeed: 0x51ed270b }});
      engine.v2.autoBlink = false;
      if (extra.routine) {{
        engine.playHumorRoutine(extra.routine, extra.amplitude || 1.0, 1);
      }} else if (extra.emotionSpec) {{
        engine.triggerEmotion(extra.emotionSpec, power || 1.0, 1.0);
      }} else {{
        engine.setEmotion(emotion, power == null ? 1.0 : power);
      }}
      if (extra.talk) engine.setTalkLevel(extra.talk);
      if (extra.gaze) engine.setLookTarget(extra.gaze[0], extra.gaze[1], extra.turn || 0, extra.nod || 0);
      const steps = extra.steps || 30;
      for (let i = 0; i < steps; i++) engine.update(1 / 60);
      return {{ url: renderFrame(extra.bg || 'color'), tel: engine.getTelemetry() }};
    }},
    stepAndCapture(n, fps, bgMode = 'transparent') {{
      const dt = 1 / fps;
      const out = [];
      for (let i = 0; i < n; i++) {{
        engine.update(dt);
        out.push({{ url: renderFrame(bgMode), tel: engine.getTelemetry() }});
      }}
      return out;
    }},
    benchmark(method, scenarioId, frames, fps = 60) {{
      engine = new window.EngawaStage4.Stage4AnimationEngine(art, {{ method, blinkSeed: 0x51ed270b }});
      engine.startScenario(scenarioId);
      const dt = 1 / fps;
      // Warmup
      for (let i = 0; i < 60; i++) {{ engine.update(dt); engine.render(ctx, 640, 640); }}
      const times = [];
      const uTimes = [];
      const rTimes = [];
      for (let i = 0; i < frames; i++) {{
        const t0 = performance.now();
        engine.update(dt);
        const t1 = performance.now();
        engine.render(ctx, 640, 640);
        const t2 = performance.now();
        uTimes.push(t1 - t0); rTimes.push(t2 - t1); times.push(t2 - t0);
      }}
      const stats = arr => {{
        const s = arr.slice().sort((a, b) => a - b);
        const mean = s.reduce((a, b) => a + b, 0) / s.length;
        return {{
          mean: +mean.toFixed(4),
          p50: +s[Math.floor(s.length * 0.5)].toFixed(4),
          p95: +s[Math.floor(s.length * 0.95)].toFixed(4),
          p99: +s[Math.floor(s.length * 0.99)].toFixed(4),
          max: +s[s.length - 1].toFixed(4),
          over16ms: s.filter(x => x > 16.67).length
        }};
      }};
      return {{ method, scenarioId, frames, total: stats(times), update: stats(uTimes), render: stats(rTimes), mesh: engine.meshStats }};
    }}
  }};
}})();
</script>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Built {OUT_HTML.name}: {len(pairs)} WebP embedded, {OUT_HTML.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
