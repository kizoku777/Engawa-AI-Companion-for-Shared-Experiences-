#!/usr/bin/env python3
"""Drive Anime2.5DRig (MIT, local copy) in headless Edge via Playwright to record 8 motion prototypes.

Uses the real app + real auto-rig + real WebGL renderer/physics and its built-in PNG/WebM recorder.
Outputs transparent WebM (VP9 alpha) clips, decoded RGBA PNG frames, stills, contact sheets, metadata JSON.
"""
from __future__ import annotations
import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

VENV_FFMPEG = Path(r"C:\Users\junca\AppData\Roaming\Python\Python315\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

# driver expressions: t seconds -> slider id values (input range ids)
VARIANT_DIR = r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\psd_variants"
VARIANTS = {
    "01_idle": "itako_blink", "02_blink": "itako_blink", "03_breathing": "itako_blink", "04_head_tilt": "itako_blink",
    "05_joy": "itako_joy", "06_surprise": "itako_surprise", "07_tsukkomi": "itako_tsukkomi", "08_laugh": "itako_laugh",
}

CLIPS = {
    "01_idle": {
        "label": "待機 (natural idle: auto idle + blink + hair physics)",
        "auto": {"idle": True, "blink": True, "rand": False, "talk": False, "phys": True},
        "driver": None,
        "note": "Anime2.5DRig built-in auto idle motion, auto blink, hair/accessory physics; no manual parameter forcing.",
    },
    "02_blink": {
        "label": "瞬き (natural blink crossfade with subtle idle)",
        "auto": {"idle": True, "blink": False, "rand": False, "talk": False, "phys": True},
        "driver": "const e=u=>{u=Math.max(0,Math.min(1,u));return u*u*(3-2*u)};"
                  "const c=Math.max(0,Math.min(1, e((t-1.05)/0.10)*(1-e((t-1.40)/0.22))));"
                  "return {pEyeL:1-c, pEyeR:1-c, pAngleY:0.02*Math.sin(2*Math.PI*t/3.2)};",
        "note": "Eye open sliders driven 1->0->1 with smoothstep; app crossfades to generic eye_close layer while idle/hair physics run.",
    },
    "03_breathing": {
        "label": "呼吸 (slow breathing: chest/body/head micro motion + natural blink)",
        "auto": {"idle": False, "blink": True, "rand": False, "talk": False, "phys": True},
        "driver": "const w=2*Math.PI/3.0; const s=Math.sin(w*t); const s2=Math.sin(w*t-0.6);"
                  "return {pAngleY:0.035*s, pAngleX:0.012*Math.sin(w*t/2), pBody:0.045*s,"
                  " pBust:2.5+1.3*s, pBustY:1.0+0.8*s, pBangC:0.08*s2, pBangL:0.04*s2, pBangR:0.04*s2,"
                  " pArmY:0.03*s, pFhAmp:2.0+0.4*s};",
        "note": "Slow 3s breathing sine on body/chest/head/front-hair sliders; auto blink and physics enabled.",
    },
    "04_head_tilt": {
        "label": "首傾げ (gentle head tilt to viewer right then return)",
        "auto": {"idle": False, "blink": False, "rand": False, "talk": False, "phys": True},
        "driver": "const e=u=>{u=Math.max(0,Math.min(1,u));return u*u*(3-2*u)};"
                  "const k=e((t-0.20)/0.65)*(1-e((t-1.65)/0.75));"
                  "return {pAngleZ:0.62*k, pAngleY:0.04*k, pBody:0.07*k, pBangL:0.10*k, pBangR:-0.08*k, pFhAmp:2.0};",
        "note": "angleZ 0->0.62 sine-like hold->return 0; small body follow and front-hair block offset; hair physics runs.",
    },
    "05_joy": {
        "label": "喜び (joy: happy closed-eye smile, small bouncing sway)",
        "auto": {"idle": False, "blink": False, "rand": False, "talk": False, "phys": True},
        "driver": "const e=u=>{u=Math.max(0,Math.min(1,u));return u*u*(3-2*u)};"
                  "const k=e((t-0.08)/0.35)*(1-e((t-2.55)/0.38));"
                  "const b=Math.sin(2*Math.PI*t/0.75); const s=Math.sin(2*Math.PI*t/1.5);"
                  "return {pEyeL:1-0.93*k, pEyeR:1-0.93*k, pBrow:0.50*k, pMouthForm:0.90*k,"
                  " pMouthOpen:1.0*k, pBody:k*0.10*b, pAngleY:k*0.045*b,"
                  " pAngleZ:k*0.10*s, pBust:2.5+k*1.0*b, pIrisScale:1.0};",
        "note": "Smooth 0.35s expression blend (not frame flip) to happy closed eyes + smile; gentle 0.75s bounce + 1.5s sway; ends blending back.",
    },
    "06_surprise": {
        "label": "驚き (surprise: eyes wide, brows up, small gasp + upward jolt, settle)",
        "auto": {"idle": False, "blink": False, "rand": False, "talk": False, "phys": True},
        "driver": "const e=u=>{u=Math.max(0,Math.min(1,u));return u*u*(3-2*u)};"
                  "const k=e((t-0.65)/0.12)*(1-e((t-2.35)/0.45)); const j=e((t-0.62)/0.08)*(1-e((t-0.86)/0.25));"
                  "const w=Math.sin(2*Math.PI*(t-0.9)/0.42)*Math.max(0,1-(t-0.9)/1.1);"
                  "return {pBrow:1.0*k, pMouthOpen:1.0*k, pMouthForm:-0.10*k, pIrisScale:1.0-0.30*k,"
                  " pEyeL:1.0, pEyeR:1.0, pAngleY:-0.10*j+0.02*w*k, pBody:-0.12*j+0.015*w*k,"
                  " pBust:2.5+1.5*j, pBangC:-0.12*j, pFhAmp:2.0+0.8*j};",
        "note": "Smooth surprise expression with 0.12s attack and settle; quick vertical jolt (angleY/body/bust) + damped wobble; returns to neutral.",
    },
    "07_tsukkomi": {
        "label": "呆れ (silent tsukkomi / deadpan: half-lidded jito stare + slight head shake)",
        "auto": {"idle": False, "blink": False, "rand": False, "talk": False, "phys": True},
        "driver": "const e=u=>{u=Math.max(0,Math.min(1,u));return u*u*(3-2*u)};"
                  "const k=e((t-0.18)/0.35)*(1-e((t-2.45)/0.42));"
                  "const shake=Math.sin(2*Math.PI*t/0.85);"
                  "return {pEyeL:1-0.60*k, pEyeR:1-0.60*k, pBrow:-0.60*k, pMouthForm:-0.42*k,"
                  " pBrowAngSym:-0.35*k, pAngleZ:0.09*k*shake, pAngleY:0.02*k*Math.sin(2*Math.PI*t/1.7),"
                  " pBody:-0.05*k, pMouthOpen:0, pIrisScale:1.0};",
        "note": "Smooth blend to jito-like half-lidded eyes, lowered brows, flat mouth + gentle 0.85s head shake; returns to neutral.",
    },
    "08_laugh": {
        "label": "笑い (laugh: happy closed eyes + rhythmic open-mouth laugh + shoulder bounce)",
        "auto": {"idle": False, "blink": False, "rand": False, "talk": False, "phys": True},
        "driver": "const e=u=>{u=Math.max(0,Math.min(1,u));return u*u*(3-2*u)};"
                  "const k=e((t-0.08)/0.35)*(1-e((t-2.55)/0.38));"
                  "const p=Math.max(0,Math.sin(2*Math.PI*t/0.48)); const s=Math.sin(2*Math.PI*t/0.96);"
                  "return {pEyeL:1-0.95*k, pEyeR:1-0.95*k, pBrow:0.55*k, pMouthForm:0.85*k,"
                  " pMouthOpen:1.0*k, pMouthForm:k*(0.85+0.10*p), pMouthScale:1.0, pBody:k*0.16*s, pAngleY:k*0.06*s, pAngleZ:k*0.07*Math.sin(2*Math.PI*t/1.9),"
                  " pBust:2.5+k*1.4*s, pBangC:0.08*k*s};",
        "note": "Smooth blend to happy closed eyes + wide smile; mouthOpen oscillates 0.30-0.85 at 0.48s period with body/bust bounce; ends blending back.",
    },
}


def decode_webm_to_frames(webm: Path, frames_dir: Path):
    if frames_dir.exists():
        for p in frames_dir.glob("*.png"):
            p.unlink()
    frames_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(VENV_FFMPEG), "-y", "-loglevel", "error", "-c:v", "libvpx-vp9", "-i", str(webm),
           "-fps_mode", "passthrough", str(frames_dir / "f_%03d.png")]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed: {r.stderr[-500:]}")
    return sorted(frames_dir.glob("f_*.png"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools-dir", default=r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\tools\Anime2.5DRig")
    ap.add_argument("--psd", default=r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\seethrough_hf\itako_seethrough_fixed.psd")
    ap.add_argument("--variants-dir", default=r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\psd_variants")
    ap.add_argument("--out", default=r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\anime25d\clips")
    ap.add_argument("--only", default="")
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--seconds", type=int, default=3)
    args = ap.parse_args()
    tools = Path(args.tools_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    psd_path = str(Path(args.psd).resolve())
    ids = [args.only] if args.only else list(CLIPS.keys())
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(args.port), "--bind", "127.0.0.1"],
                           cwd=str(tools), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    meta = {"app": "Anime2.5DRig", "license": "MIT", "psd": Path(psd_path).name, "clips": []}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--ignore-gpu-blocklist"])
            ctx = browser.new_context(viewport={"width": 1500, "height": 950}, accept_downloads=True)
            page = ctx.new_page()
            page.goto(f"http://127.0.0.1:{args.port}/", wait_until="load", timeout=60000)
            # export prefs (idempotent; survives model reload)
            page.evaluate("""()=>{
              function set(id,v){const el=document.getElementById(id); el.value=String(v); el.dispatchEvent(new Event('change',{bubbles:true}));}
              const fmt=document.getElementById('prefRecFormat');
              const opts=[...fmt.options].map(o=>o.value);
              const vp9=opts.find(v=>v.includes('vp9'))||opts[0];
              set('prefRecFormat',vp9); set('prefRecFps','60'); set('prefExportBg','transparent');
              window.__setRecSeconds=function(s){set('prefRecSeconds',String(s));};
              window.__startClip = function(spec){
                if(window.__clipRAF){cancelAnimationFrame(window.__clipRAF); window.__clipRAF=null;}
                const start=performance.now();
                const f=new Function('t', spec.driver);
                function loop(){
                  const t=(performance.now()-start)/1000;
                  if(t>spec.duration+0.35){window.__clipRAF=null; return;}
                  const vals=f(t);
                  for(const id in vals){
                    const el=document.getElementById(id);
                    if(!el) continue;
                    el.value=String(vals[id]);
                    el.dispatchEvent(new Event('input',{bubbles:true}));
                  }
                  window.__clipRAF=requestAnimationFrame(loop);
                }
                window.__clipRAF=requestAnimationFrame(loop);
              };
            }""")
            # toggle helper
            toggle_ids = {"idle": "tgIdle", "blink": "tgBlink", "rand": "tgRand", "talk": "tgTalk", "phys": "tgPhys"}
            for cid in ids:
                spec = CLIPS[cid]
                cdir = out / cid; cdir.mkdir(parents=True, exist_ok=True)
                vpsd = str(Path(args.variants_dir) / f"{VARIANTS[cid]}.psd")
                page.set_input_files("#fileInput", vpsd)
                page.wait_for_function("window.Anime25D && window.Anime25D.state().layers>2", timeout=60000)
                page.wait_for_timeout(1100)
                diag = page.locator("#diagnostics").inner_text()
                riginfo = page.locator("#rigInfo").inner_text()
                meta.setdefault("diag", {})[cid] = {"rig_info": riginfo, "diagnostics": diag, "psd_variant": Path(vpsd).name}
                print("LOADED", cid, Path(vpsd).name, riginfo.replace("\n", " | ")[:120], flush=True)
                page.locator("#btnReset").click()
                page.wait_for_timeout(150)
                for key, want in spec["auto"].items():
                    el = page.locator("#" + toggle_ids[key])
                    on = "on" in (el.get_attribute("class") or "")
                    if on != want:
                        el.click()
                page.evaluate("(s)=>window.__setRecSeconds(s)", args.seconds)
                page.wait_for_timeout(250)
                webm = cdir / f"{cid}.webm"
                with page.expect_download(timeout=(args.seconds + 12) * 1000) as dl:
                    page.locator("#btnRecord").click()
                    if spec["driver"]:
                        page.evaluate("(spec)=>window.__startClip(spec)", {"driver": spec["driver"], "duration": args.seconds})
                dl.value.save_as(str(webm))
                time.sleep(0.4)
                frames = decode_webm_to_frames(webm, cdir / "frames")
                st = page.evaluate("window.Anime25D.state()")
                entry = {"id": cid, "label": spec["label"], "note": spec["note"], "webm": f"{cid}.webm",
                         "webm_bytes": webm.stat().st_size, "frames": len(frames), "seconds": args.seconds,
                         "fps_effective": round(len(frames) / args.seconds, 1), "auto": spec["auto"],
                         "driver_expr": spec["driver"], "state_after": {k: st.get(k) for k in ("params", "activePreset", "layers", "background")}}
                meta["clips"].append(entry)
                print("CLIP_DONE", cid, "frames", len(frames), "effective_fps", entry["fps_effective"], "webm_MB", round(webm.stat().st_size / 1e6, 2), flush=True)
                (out / "anime25d_clips_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            ctx.close(); browser.close()
    finally:
        srv.terminate()
    print("ALL_CLIPS_DONE", len(meta["clips"]), flush=True)


if __name__ == "__main__":
    main()
