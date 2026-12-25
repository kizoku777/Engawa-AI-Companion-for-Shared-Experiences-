#!/usr/bin/env node
/**
 * Batch HTML/CSS -> 640x360 PNG renderer using local Headless Microsoft Edge via CDP.
 * Reads a JSONL manifest of jobs: { id, html, out_png, scroll_y }
 * Uses Node's built-in WebSocket (v22+ / v26) — zero npm dependencies.
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";

const args = process.argv.slice(2);
const jobsPath = args[0];
if (!jobsPath || !fs.existsSync(jobsPath)) {
  console.error("Usage: node render_jp_edge.mjs <jobs.jsonl>");
  process.exit(1);
}

const EDGE_PATHS = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
];
const edgeBin = EDGE_PATHS.find((p) => fs.existsSync(p));
if (!edgeBin) {
  console.error("No Edge/Chrome binary found");
  process.exit(2);
}

const jobs = fs
  .readFileSync(jobsPath, "utf8")
  .split(/\r?\n/)
  .filter(Boolean)
  .map((l) => JSON.parse(l));

const tmpProfile = fs.mkdtempSync(path.join(os.tmpdir(), "engawa-edge-cdp-"));
const port = 19222 + Math.floor(Math.random() * 1000);

const edge = spawn(
  edgeBin,
  [
    "--headless=new",
    "--disable-gpu",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-extensions",
    "--disable-background-networking",
    "--mute-audio",
    "--hide-scrollbars",
    "--window-size=640,360",
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${tmpProfile}`,
    "about:blank",
  ],
  { stdio: ["ignore", "pipe", "pipe"] }
);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForWsUrl() {
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const list = await res.json();
        const page = list.find((t) => t.type === "page") || list[0];
        if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
      }
    } catch {}
    await sleep(150);
  }
  throw new Error("Timed out waiting for Edge CDP endpoint");
}

function createCdpClient(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let nextId = 1;
    const pending = new Map();
    const waiters = [];
    ws.addEventListener("open", () => {
      resolve({
        send(method, params = {}) {
          return new Promise((res, rej) => {
            const id = nextId++;
            pending.set(id, { res, rej });
            ws.send(JSON.stringify({ id, method, params }));
          });
        },
        waitEvent(name, timeoutMs = 4000) {
          return new Promise((res) => {
            const timer = setTimeout(() => res(null), timeoutMs);
            waiters.push({ name, res: (ev) => { clearTimeout(timer); res(ev); } });
          });
        },
        close() {
          try { ws.close(); } catch {}
        },
      });
    });
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(String(ev.data));
      if (msg.id && pending.has(msg.id)) {
        const { res, rej } = pending.get(msg.id);
        pending.delete(msg.id);
        if (msg.error) rej(new Error(JSON.stringify(msg.error)));
        else res(msg.result);
      } else if (msg.method) {
        for (let i = waiters.length - 1; i >= 0; i--) {
          if (waiters[i].name === msg.method) {
            const w = waiters.splice(i, 1)[0];
            w.res(msg.params);
          }
        }
      }
    });
    ws.addEventListener("error", (err) => reject(err));
  });
}

let cdp;
const t0 = Date.now();
try {
  const wsUrl = await waitForWsUrl();
  cdp = await createCdpClient(wsUrl);
  await cdp.send("Page.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 640,
    height: 360,
    deviceScaleFactor: 1,
    mobile: false,
  });

  // Get main frame id
  const tree = await cdp.send("Page.getFrameTree");
  const frameId = tree.frameTree.frame.id;

  let done = 0;
  let lastHtmlKey = null;
  for (const job of jobs) {
    if (job.html_key !== lastHtmlKey || !job.html_key) {
      await cdp.send("Page.setDocumentContent", { frameId, html: job.html });
      await cdp.send("Runtime.evaluate", {
        expression: `new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))`,
        awaitPromise: true,
      });
      lastHtmlKey = job.html_key || null;
    }
    if (typeof job.scroll_y === "number") {
      await cdp.send("Runtime.evaluate", {
        expression: `window.scrollTo(0, ${job.scroll_y}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))`,
        awaitPromise: true,
      });
    }
    const { data } = await cdp.send("Page.captureScreenshot", {
      format: "png",
      fromSurface: true,
    });
    fs.mkdirSync(path.dirname(job.out_png), { recursive: true });
    fs.writeFileSync(job.out_png, Buffer.from(data, "base64"));
    done++;
    if (done % 100 === 0 || done === jobs.length) {
      console.log(`RENDERED ${done}/${jobs.length} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);
    }
  }
} finally {
  if (cdp) cdp.close();
  try { edge.kill("SIGKILL"); } catch {}
  await sleep(300);
  try { fs.rmSync(tmpProfile, { recursive: true, force: true }); } catch {}
}
