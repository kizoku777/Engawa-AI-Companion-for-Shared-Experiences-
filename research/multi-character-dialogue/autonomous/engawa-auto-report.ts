import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";

const { workflow, step, title, tags, store, every, Tick } = T3;
const WORKFLOW = "engawa-auto-report";
const REPO = "C:/Users/junca/.t3/worktrees/engawa-dev/engawa-multi-character-dialogue";
const RD = REPO + "/research/multi-character-dialogue";
const LIVE = RD + "/LIVE_STATUS.json";
const HEART = RD + "/RESEARCH_HEARTBEAT.json";
const PROG = RD + "/AUTO_PROGRESS.md";
const FAIL = RD + "/logs/report_failures.jsonl";
const COLAB = "/home/sou/.local/bin/colab";

function readJson(p, fb) { try { return JSON.parse(readFileSync(p, "utf8")); } catch { return fb; } }
function writeJson(p, v) { mkdirSync(dirname(p), { recursive: true }); writeFileSync(p, JSON.stringify(v, null, 2) + "\n", "utf8"); }
function jstNow() { return new Date(Date.now() + 9 * 3600 * 1000).toISOString().replace("Z", "+09:00"); }
function run(cmd, args, timeout = 20000) {
  try { const out = execFileSync(cmd, args, { encoding: "utf8", timeout, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] }); return { ok: true, out: String(out || "").trim() }; }
  catch (e) { return { ok: false, out: String(e?.stdout || "").trim(), err: String(e?.stderr || e?.message || e).slice(0, 500) }; }
}
function wsl(cmd, timeout = 15000) { return run("wsl", ["-d", "Ubuntu", "--", "bash", "-lc", cmd], timeout); }
function parseColab() {
  const r = wsl(`timeout 10 ${COLAB} --auth adc usage 2>&1`, 18000);
  const text = (r.out || "") + "\n" + (r.err || "");
  let balance = null, rate = null, active = null;
  for (const line of text.split("\n")) {
    if (line.includes("Current balance")) { const n = parseFloat(line.split(":")[1]); if (Number.isFinite(n)) balance = n; }
    if (line.includes("Usage rate")) { const n = parseFloat(line.split(":")[1]); if (Number.isFinite(n)) rate = n; }
    if (line.includes("Active assignments")) { const n = parseInt(line.split(":")[1], 10); if (Number.isFinite(n)) active = n; }
  }
  return { balance, rate, active, ok: balance !== null };
}
function logFailure(payload) {
  try { mkdirSync(dirname(FAIL), { recursive: true }); appendFileSync(FAIL, JSON.stringify({ ts: jstNow(), payload }) + "\n", "utf8"); } catch {}
}
function safeStep(name, fn) {
  return step(name, { returns: Schema.Any }, Effect.sync(() => { try { return fn(); } catch (e) { logFailure({ step: name, error: String(e?.message || e).slice(0, 300) }); return { ok: false, error: String(e?.message || e).slice(0, 300) }; } }));
}

workflow(
  WORKFLOW,
  {
    version: 1,
    payload: Schema.Struct({ scheduledAt: Schema.optional(Schema.String), force: Schema.optional(Schema.Boolean) }),
    triggers: [every("1 minute")],
    concurrency: 1
  },
  Effect.fn(function* (payload) {
    yield* title("Engawa auto report heartbeat/progress");
    yield* tags(["engawa", "report", "heartbeat"]);
    const now = yield* safeStep("now", () => ({ ms: Date.now(), jst: jstNow() }));
    const gpu = yield* safeStep("gpu-usage", () => parseColab());
    yield* safeStep("heartbeat", () => {
      const live = readJson(LIVE, {});
      const prev = readJson(HEART, {});
      live.updated_jst = now.jst;
      live.autoReport = { updated_jst: now.jst, source: "engawa-auto-report workflow", gpuProbe: gpu };
      if (gpu.ok) {
        live.gpu = Object.assign({}, live.gpu || {}, { balance_cu: gpu.balance, rate_cu_per_hr: gpu.rate, active_assignments: gpu.active });
        writeJson(LIVE, live);
      }
      const heart = Object.assign({}, prev, {
        schema: "engawa-research-heartbeat-v1", updated_jst: now.jst, last_heartbeat_jst: now.jst,
        heartbeat_count: Number(prev.heartbeat_count || 0) + 1, runId: live.runId || prev.runId || "45f1ac9e5be23fdff60b12888d0d2f30",
        run_status: live.run_status || prev.run_status || "UNKNOWN", current_cycle: live.current_cycle ?? prev.current_cycle ?? null,
        current_experiment: live.current_experiment || prev.current_experiment || "UNKNOWN",
        gpu_probe: gpu, unknown_fields: gpu.ok ? [] : ["gpu.balance_cu(UNKNOWN)"]
      });
      writeJson(HEART, heart);
      return { ok: true, heartbeat_count: heart.heartbeat_count, gpu };
    });

    const lastProgKey = "engawa-auto-report/last-progress-ms";
    const lastIssueKey = "engawa-auto-report/last-issue-ms";
    const progDue = yield* step("progress-check", { returns: Schema.Boolean }, Effect.gen(function* () {
      const e = store.entry(lastProgKey, Schema.Number); const o = yield* e.get;
      const last = Option.isSome(o) ? Number(o.value) : 0;
      return payload.force === true || (now.ms - last >= 30 * 60 * 1000);
    }));
    if (progDue) {
      yield* safeStep("progress-write", () => {
        const live = readJson(LIVE, {});
        const heart = readJson(HEART, {});
        const body = `# AUTO_PROGRESS — 自動進捗（30分ごと）\n\n- 更新JST: ${now.jst}\n- runId: ${live.runId || "UNKNOWN"}\n- run_status: ${live.run_status || heart.run_status || "UNKNOWN"}\n- cycle: ${live.current_cycle ?? heart.current_cycle ?? "UNKNOWN"}\n- 研究内容: ${live.current_experiment || "UNKNOWN"}\n- 担当モデル: ${JSON.stringify(live.model_roles || "UNKNOWN")}\n- GPU: ${JSON.stringify(gpu)}\n- 予算: ${JSON.stringify(live.gpu || {})}\n- トークン: ${JSON.stringify(live.tokens || {})}\n- 完了: ${JSON.stringify(live.completed_experiments || [])}\n- 失敗: ${JSON.stringify(live.failed_experiments || [])}\n- 次の実験: ${live.next_experiment || "UNKNOWN"}\n- 障害: ${live.stop_reason || "none"}\n- 注: 実測不能項目はUNKNOWN。自動生成（engawa-auto-report）。\n`;
        writeFileSync(PROG, body, "utf8");
        const add = run("git", ["-C", REPO, "add", "--", "research/multi-character-dialogue/AUTO_PROGRESS.md"]);
        const diff = run("git", ["-C", REPO, "diff", "--cached", "--quiet", "--", "research/multi-character-dialogue/AUTO_PROGRESS.md"]);
        let commit = { ok: true, skipped: "no-change" };
        if (!diff.ok) {
          commit = run("git", ["-C", REPO, "-c", "user.name=Engawa Auto", "-c", "user.email=engawa-auto@users.noreply.github.com", "commit", "-m", `Auto progress ${now.jst}`, "--", "research/multi-character-dialogue/AUTO_PROGRESS.md"], 30000);
          if (commit.ok) commit.push = run("git", ["-C", REPO, "push", "origin", "research/multi-character-dialogue"], 30000);
        }
        return { ok: add.ok && commit.ok, commit };
      });
      yield* step("progress-store", { returns: Schema.Any }, Effect.gen(function* () {
        const e = store.entry(lastProgKey, Schema.Number); yield* e.set(now.ms); return { stored: now.ms };
      }));
    }

    const issueDue = yield* step("issue-check", { returns: Schema.Boolean }, Effect.gen(function* () {
      const e = store.entry(lastIssueKey, Schema.Number); const o = yield* e.get;
      const last = Option.isSome(o) ? Number(o.value) : 0;
      return payload.force === true || (now.ms - last >= 2 * 60 * 60 * 1000);
    }));
    if (issueDue) {
      yield* safeStep("issue-post", () => {
        const live = readJson(LIVE, {});
        const summary = `## 自動進捗レポート（${now.jst}）\n\n- runId: ${live.runId || "UNKNOWN"} / cycle: ${live.current_cycle ?? "UNKNOWN"} / status: ${live.run_status || "UNKNOWN"}\n- 研究内容: ${live.current_experiment || "UNKNOWN"}\n- GPU: balance=${gpu.balance ?? "UNKNOWN"} CU, rate=${gpu.rate ?? "UNKNOWN"}/hr, active=${gpu.active ?? "UNKNOWN"}\n- 台帳GPU: used=${live.gpu?.used_cu ?? "UNKNOWN"} CU, remaining=${live.gpu?.remaining_cu ?? "UNKNOWN"} CU\n- tokens measured: ${live.tokens?.measured_total ?? live.tokens?.total_measured_tokens ?? "UNKNOWN"} / cap ${live.tokens?.cap ?? "UNKNOWN"}\n- 完了: ${(live.completed_experiments || []).slice(-5).join(" | ") || "UNKNOWN"}\n- 失敗: ${(live.failed_experiments || []).slice(-3).join(" | ") || "none"}\n- 次の実験: ${live.next_experiment || "UNKNOWN"}\n- 注: 実測不能項目はUNKNOWN。自動投稿（engawa-auto-report）。`;
        const tmp = join(RD, "logs", "auto_issue_body.md"); mkdirSync(dirname(tmp), { recursive: true }); writeFileSync(tmp, summary, "utf8");
        const r = run("gh", ["issue", "comment", "31", "--body-file", tmp], 30000);
        if (!r.ok) throw new Error("gh issue comment failed: " + String(r.err || "").slice(0, 200));
        return { ok: true };
      });
      yield* step("issue-store", { returns: Schema.Any }, Effect.gen(function* () {
        const e = store.entry(lastIssueKey, Schema.Number); yield* e.set(now.ms); return { stored: now.ms };
      }));
    }
    return { workflow: WORKFLOW, at: now.jst, gpu, progress: progDue, issue: issueDue };
  })
);

