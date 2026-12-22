import { execFileSync } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

const { workflow, step, agent, ask, sleep, title, tags, stop, within, invoke, store, start } = T3;

const WORKFLOW = "engawa-autonomous-research-v2";
const LEGACY_WORKFLOW = "engawa-autonomous-research";
const REPO_DEFAULT = "C:/Users/junca/.t3/worktrees/engawa-dev/engawa-multi-character-dialogue";
const T3_HOME = "C:/Users/junca/.t3";
const LOG_DIR = join(T3_HOME, "workflows");
const CLEANUP_LOG = join(LOG_DIR, "engawa-autonomous-research.cleanup.jsonl");
const MOCK_FLAG_DIR = join(LOG_DIR, "engawa-autonomous-research-mock");
const PROJECT_ID = "dfbd57b1-2059-4514-89a6-caa2b1d16905";
const COLAB_CLI = "/home/sou/.local/bin/colab";
const ROLE_MODELS = {
  director: { instanceId: "opencode", model: "opencode-go/deepseek-v4.1-flash" },
  researcher: { instanceId: "opencode", model: "opencode-go/deepseek-v4.1-flash" },
  evaluator: { instanceId: "antigravity", model: "gemini-4-neon" },
  evaluatorFallback: { instanceId: "opencode", model: "opencode-go/deepseek-v4.1-flash" }
};
const MODEL_POLICY = {
  primary: ROLE_MODELS.researcher,
  independentEvaluator: ROLE_MODELS.evaluator,
  evaluatorFallback: ROLE_MODELS.evaluatorFallback,
  fallbackToOtherModels: false,
  fallbackOnlyForEvaluatorWhenAntigravityUnavailable: true,
  extraBillingAllowed: false,
  paidExternalApiAllowed: false,
  colabGpuAllowedWithoutApproval: true,
  note: "v2: no silent model fallback; evaluator prefers available Antigravity Neon (gemini-4-neon) and explicitly records fallback if unavailable. No paid API."
};
const BUDGET_POLICY = { gpuCapCu: 80, reserveMinCu: 30, tokenCap: 1000000000, paidApiUsd: 0, noAdditionalCuPurchase: true };

const InputSchema = Schema.Struct({
  mode: Schema.String,
  scenario: Schema.optional(Schema.String),
  runKey: Schema.optional(Schema.String),
  maxCycles: Schema.optional(Schema.Number),
  maxHours: Schema.optional(Schema.Number),
  goalIds: Schema.optional(Schema.Array(Schema.String)),
  repoDir: Schema.optional(Schema.String),
  allowGpu: Schema.optional(Schema.Boolean),
  gpuRetries: Schema.optional(Schema.Number),
  gpuBackoff: Schema.optional(Schema.String),
  verifyColab: Schema.optional(Schema.Boolean),
  model: Schema.optional(Schema.String),
  autoContinue: Schema.optional(Schema.Boolean)
});
const AnySchema = Schema.Any;
const ScoreSchema = Schema.Struct({ score: Schema.Number, passed: Schema.Boolean, reason: Schema.String });
const TriageSchema = Schema.Struct({
  selectedGoal: Schema.String, rationale: Schema.String, experiments: Schema.Array(Schema.String), evidence: Schema.Array(Schema.String),
  stopRecommended: Schema.Boolean, stopReason: Schema.String, model: Schema.String
});
const EvalSchema = Schema.Struct({
  verdict: Schema.String, passed: Schema.Boolean, achieved: Schema.Boolean, goalId: Schema.String,
  metricsSummary: Schema.String, findings: Schema.Array(Schema.String), nextRecommendation: Schema.String, model: Schema.String
});
const ResearchSchema = Schema.Struct({
  goalId: Schema.String, summary: Schema.String, method: Schema.String, experimentsRun: Schema.Array(Schema.String),
  filesChanged: Schema.Array(Schema.String), tests: Schema.Array(Schema.String), evidence: Schema.Array(Schema.String),
  resultMetrics: Schema.String, achievedClaim: Schema.Boolean, gpuUsed: Schema.Boolean, gpuSession: Schema.String,
  unresolved: Schema.Array(Schema.String), nextIdea: Schema.String, model: Schema.String
});

function readJsonSafe(path, fallback) { try { return JSON.parse(readFileSync(path, "utf8")); } catch { return fallback; } }
function writeJson(path, value) { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, JSON.stringify(value, null, 2) + "\n", "utf8"); }
function runCmd(cmd, args, timeoutMs = 120000) {
  try {
    const stdout = execFileSync(cmd, args, { encoding: "utf8", timeout: timeoutMs, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    return { ok: true, out: String(stdout || ""), err: "" };
  } catch (e) { return { ok: false, out: String(e?.stdout || ""), err: String(e?.stderr || e?.message || e).slice(0, 800) }; }
}
function wslBash(command, timeoutMs = 130000) { return runCmd("wsl", ["-d", "Ubuntu", "--", "bash", "-lc", command], timeoutMs); }
function parseColabUsage() {
  const r = wslBash(`timeout 25 ${COLAB_CLI} --auth adc usage 2>&1`, 40000);
  const text = String((r.out || "") + "\n" + (r.err || ""));
  let balance = NaN; let rate = null; let active = null;
  for (const line of text.split("\n")) {
    if (line.includes("Current balance")) { const n = parseFloat(line.split(":")[1]); if (Number.isFinite(n)) balance = n; }
    if (line.includes("Usage rate")) { const n = parseFloat(line.split(":")[1]); if (Number.isFinite(n)) rate = n; }
    if (line.includes("Active assignments")) { const n = parseInt(line.split(":")[1], 10); if (Number.isFinite(n)) active = n; }
  }
  if (!Number.isFinite(balance)) return { ok: false, error: text.slice(0, 300) };
  return { ok: true, balance_cu: balance, rate_cu_per_hr: rate, active_assignments: active, raw: text.trim().slice(0, 300) };
}
function colabStop(session) {
  const safe = String(session || "").replace(/[^A-Za-z0-9_.-]/g, "");
  if (!safe) return { ok: false, error: "empty session name" };
  const r = wslBash(`timeout 60 ${COLAB_CLI} --auth adc stop -s ${safe} 2>&1`, 80000);
  return { ok: r.ok, session: safe, out: (r.out + " " + r.err).trim().slice(0, 300) };
}
function provisionGpu(sessionName) {
  const errors = [];
  for (const gpu of ["L4", "A100", "T4"]) {
    const r = wslBash(`timeout 100 ${COLAB_CLI} --auth adc new -s ${sessionName} --gpu ${gpu} 2>&1`, 130000);
    const text = (r.out + " " + r.err);
    if (/Session READY|Session .*READY/i.test(text) && !/not found|Error:/i.test(text)) return { ok: true, session: sessionName, gpu, out: text.trim().slice(0, 200) };
    errors.push(`${gpu}:${text.trim().slice(0, 120)}`);
  }
  return { ok: false, session: sessionName, error: errors.join(" | ").slice(0, 500) };
}
function cleanupLog(payload, end, sessionStopped) {
  try {
    mkdirSync(LOG_DIR, { recursive: true });
    appendFileSync(CLEANUP_LOG, JSON.stringify({ ts: new Date().toISOString(), workflow: WORKFLOW, id: end.id, outcome: end.outcome, reason: end.reason || "", scenario: payload.scenario || payload.mode || "", runKey: payload.runKey || "", sessionStopped }) + "\n", "utf8");
    const key = String(payload.runKey || "").replace(/[^A-Za-z0-9_.-]/g, "_");
    if (key) { const flag = join(MOCK_FLAG_DIR, key + ".flag"); if (existsSync(flag)) unlinkSync(flag); }
  } catch {}
}
function loadLedgers(repoDir) {
  const rd = join(repoDir, "research/multi-character-dialogue");
  const goals = readJsonSafe(join(rd, "GOAL_REGISTRY.json"), { goals: [] });
  const state = readJsonSafe(join(rd, "RESEARCH_STATE.json"), {});
  const gpu = readJsonSafe(join(rd, "GPU_RESOURCE_LEDGER.json"), {});
  const tokens = readJsonSafe(join(rd, "TOKEN_USAGE_LEDGER.json"), {});
  const experiments = readJsonSafe(join(rd, "EXPERIMENT_LEDGER.json"), { experiments: [] });
  const remainingCu = Number(gpu?.usage?.remaining_cu ?? NaN);
  const balanceCu = Number(gpu?.current_balance?.balance_cu ?? NaN);
  const usedCu = Number(gpu?.usage?.total_used_cu ?? NaN);
  const tokenUsed = Number(tokens?.usage?.total_measured_tokens ?? NaN);
  const tokenCap = Number(tokens?.budget?.research_token_cap ?? BUDGET_POLICY.tokenCap);
  const missing = [];
  if (!Array.isArray(goals.goals)) missing.push("GOAL_REGISTRY.goals");
  if (!Number.isFinite(remainingCu)) missing.push("gpu.usage.remaining_cu");
  if (!Number.isFinite(balanceCu)) missing.push("gpu.current_balance.balance_cu");
  if (!Number.isFinite(tokenUsed)) missing.push("tokens.usage.total_measured_tokens");
  return { rd, goals, state, gpu, tokens, experiments, budget: { remainingCu, balanceCu, usedCu, tokenUsed, tokenCap, reserveMinCu: 30, gpuCapCu: 80 }, missing };
}
function eligibleGoals(goals, goalIds) {
  const arr = Array.isArray(goals?.goals) ? goals.goals : [];
  const allow = Array.isArray(goalIds) && goalIds.length ? new Set(goalIds) : null;
  return arr.filter((g) => g && !["ACHIEVED", "VERIFIED", "BLOCKED"].includes(String(g.status || "NOT_STARTED")) && (!allow || allow.has(g.id)));
}
function updateGoalLedgers(repoDir, cycleInfo) {
  const ld = loadLedgers(repoDir);
  const now = new Date().toISOString();
  // GPU/token fields are updated by caller's actual measured delta in cycleInfo.ledgerUpdate
  if (cycleInfo.gpuLedgerUpdate) {
    const g = ld.gpu || {};
    g.updated = now;
    g.usage = g.usage || {};
    const spend = Number(cycleInfo.gpuLedgerUpdate.spend_cu || 0);
    g.usage.total_used_cu = Number(cycleInfo.gpuLedgerUpdate.total_used_cu ?? (Number(g.usage.total_used_cu || 0) + spend));
    g.usage.remaining_cu = Number(cycleInfo.gpuLedgerUpdate.remaining_cu ?? Math.max(0, 80 - g.usage.total_used_cu));
    g.current_balance = Object.assign({}, g.current_balance || {}, cycleInfo.gpuLedgerUpdate.balance || {});
    writeJson(join(ld.rd, "GPU_RESOURCE_LEDGER.json"), g);
  }
  if (cycleInfo.tokenLedgerUpdate) {
    const t = ld.tokens || {};
    t.updated = now; t.usage = t.usage || {};
    t.usage.total_measured_tokens = Number(cycleInfo.tokenLedgerUpdate.total_measured_tokens ?? t.usage.total_measured_tokens);
    t.usage.remaining_measured_tokens = Math.max(0, Number(t.budget?.research_token_cap || 1000000000) - Number(t.usage.total_measured_tokens || 0));
    t.stage_a4 = Object.assign({}, t.stage_a4 || {}, cycleInfo.tokenLedgerUpdate.stage_a4 || {});
    writeJson(join(ld.rd, "TOKEN_USAGE_LEDGER.json"), t);
  }
  const goalsDoc = ld.goals;
  const goal = (goalsDoc.goals || []).find((x) => x.id === cycleInfo.goalId);
  if (goal) {
    if (cycleInfo.eval.achieved === true && cycleInfo.eval.passed === true && cycleInfo.research.result?.achievedClaim === true) goal.status = "ACHIEVED";
    else if (cycleInfo.eval.passed === true && !["ACHIEVED"].includes(goal.status)) goal.status = "IMPLEMENTED";
    else if (cycleInfo.eval.passed === false && ["NOT_STARTED", "IMPLEMENTED"].includes(goal.status)) goal.status = "RESEARCHING";
    goal.current_measurement = String(cycleInfo.eval.metricsSummary || cycleInfo.research.result?.resultMetrics || goal.current_measurement || "").slice(0, 1200);
    if (cycleInfo.eval.findings?.length) goal.unresolved_problems = cycleInfo.eval.findings.slice(0, 10);
    if (cycleInfo.eval.nextRecommendation) goal.next_experiment = String(cycleInfo.eval.nextRecommendation).slice(0, 800);
    goalsDoc.updated = now;
    writeJson(join(ld.rd, "GOAL_REGISTRY.json"), goalsDoc);
  }
  const exp = ld.experiments || { experiments: [] };
  if (!Array.isArray(exp.experiments)) exp.experiments = [];
  exp.updated = now;
  exp.experiments.push({ id: `cycle-${cycleInfo.runId}-${cycleInfo.cycle}`, date: now, goal_ids: [cycleInfo.goalId],
    title: `Workflow v2 autonomous cycle ${cycleInfo.cycle}`, setup: cycleInfo.method || "workflow v2 research cycle",
    result: cycleInfo.eval.metricsSummary || cycleInfo.eval.verdict, verdict: cycleInfo.eval.passed ? "PASSED_INDEPENDENT_EVAL" : "FAILED_INDEPENDENT_EVAL",
    evidence: cycleInfo.research.evidence || cycleInfo.eval.findings || [], gpu_cu: Number(cycleInfo.gpuUsedCu || 0), tokens: Number(cycleInfo.tokensUsed || 0),
    model: cycleInfo.research.model, evaluator_model: cycleInfo.eval.model, cycle: cycleInfo.cycle });
  writeJson(join(ld.rd, "EXPERIMENT_LEDGER.json"), exp);
  const st = ld.state || {};
  st.updated = now; st.status = "workflow_v2_research_cycle_active";
  st.workflow = Object.assign({}, st.workflow || {}, { v2: true, file: "~/.t3/workflows/engawa-autonomous-research.ts", lastRun: cycleInfo.runId, lastCycle: cycleInfo.cycle });
  st.next_priority = [cycleInfo.eval.nextRecommendation || cycleInfo.research.nextIdea || "continue unmet goals"].filter(Boolean);
  writeJson(join(ld.rd, "RESEARCH_STATE.json"), st);
  return { goalStatus: goal ? goal.status : null };
}

const mockChild = workflow("engawa-autonomous-research-mock-child", { version: 1, payload: InputSchema, returns: ScoreSchema }, Effect.fn(function* (payload) {
  const scenario = payload.scenario || "normal";
  return yield* step("mock-child-score", { returns: ScoreSchema }, Effect.sync(() => {
    if (scenario === "eval-fail" || scenario === "eval-fail-hard") return { score: 2, passed: false, reason: "mock evaluation below threshold" };
    if (scenario === "budget-stop" || scenario === "token-budget-stop") return { score: 0, passed: false, reason: "mock budget exhausted" };
    return { score: 4, passed: true, reason: "mock evaluation passed" };
  }));
}));

let researchWorkflowDef;
researchWorkflowDef = workflow(
  LEGACY_WORKFLOW,
  {
    version: 4,
    payload: InputSchema,
    concurrency: 1,
    resumeAfter: ["5 minutes", "20 minutes", "80 minutes"],
    asks: { owner: "Owner decision required?" },
    onEnd: (payload, end) => Effect.gen(function* () {
      let sessionStopped = null;
      try {
        const entry = store.entry("engawa-research/gpu/session/" + end.id, Schema.String);
        const opt = yield* entry.get;
        if (Option.isSome(opt)) {
          sessionStopped = yield* Effect.sync(() => colabStop(String(opt.value)));
          if (sessionStopped && sessionStopped.ok === true) yield* entry.delete;
        }
      } catch {}
      let autoNext = null;
      try {
        if (payload.autoContinue !== false && end.outcome === "stopped" && String(end.reason || "").startsWith("AUTO_CONTINUE:")) {
          const nextKey = String(payload.runKey || end.id) + "-cont-" + Date.now();
          const nextPayload = Object.assign({}, payload, { runKey: nextKey, autoContinue: true });
          const started = yield* start(researchWorkflowDef, nextPayload, { key: nextKey });
          autoNext = { key: nextKey, started };
        }
      } catch (e) { autoNext = { error: String(e && e.message ? e.message : e) }; }
      yield* Effect.sync(() => cleanupLog(payload, end, { sessionStopped, autoNext }));
    })
  },
  Effect.fn(function* (payload, run) {
    const mode = String(payload.mode || "validate");
    const repoDir = String(payload.repoDir || REPO_DEFAULT);
    const repoProject = repoDir.replace(/\\/g, "/");
    yield* title(`Engawa autonomous research v2: ${mode}${payload.scenario ? " / " + payload.scenario : ""}`);
    yield* tags(["engawa", "research", "v2", mode]);

    const policy = yield* step("policy", { returns: AnySchema }, Effect.sync(() => ({ workflow: WORKFLOW, version: 4, mode, modelPolicy: MODEL_POLICY, budgetPolicy: BUDGET_POLICY, roleModels: ROLE_MODELS, repo: repoDir })));

    if (mode === "validate") {
      const ld = yield* step("validate-load-ledgers", { returns: AnySchema }, Effect.sync(() => loadLedgers(repoDir)));
      return { ...policy, registered: true, ledgersReadable: ld.missing.length === 0, missingLedgerPaths: ld.missing, budgetSnapshot: ld.budget, goalCount: (ld.goals.goals || []).length, note: "validate mode: no agent/GPU/paid API; ledger JSON read only" };
    }

    if (mode === "mock-test") {
      const scenario = String(payload.scenario || "normal");
      const runKey = String(payload.runKey || (scenario + "-" + run.id)).replace(/[^A-Za-z0-9_.-]/g, "_");
      const parallel = yield* within("engawa-research-mock-pool", { limit: 1 }, Effect.all([
        step("mock-role-dialogue", { returns: AnySchema }, Effect.sync(() => ({ role: "dialogue_researcher", ok: true }))),
        step("mock-role-runtime", { returns: AnySchema }, Effect.sync(() => ({ role: "runtime_engineer", ok: true })))
      ], { concurrency: 2 }));
      const stored = yield* step("mock-store-write", { returns: AnySchema }, Effect.gen(function* () {
        const entry = store.entry("engawa-autonomous-research/mock/" + runKey, Schema.Number);
        const prevOpt = yield* entry.get;
        const prev = Option.isSome(prevOpt) ? Number(prevOpt.value) : 0;
        yield* entry.set(prev + 1);
        return { key: "engawa-autonomous-research/mock/" + runKey, previous: prev, value: prev + 1 };
      }));
      if (scenario === "budget-stop") {
        const b = yield* step("mock-budget-check", { returns: AnySchema }, Effect.sync(() => ({ exhausted: true, reason: "mock GPU CU cap reached (80 CU)" })));
        if (b.exhausted) return yield* stop("budget_exhausted: mock GPU CU cap reached (80 CU)");
      }
      if (scenario === "token-budget-stop") {
        const t = yield* step("mock-token-budget-check", { returns: AnySchema }, Effect.sync(() => ({ exhausted: true, reason: "mock token cap reached" })));
        if (t.exhausted) return yield* stop("token_budget_exhausted: mock research token cap reached");
      }
      if (scenario === "resume") {
        const flag = join(MOCK_FLAG_DIR, runKey + ".flag"); mkdirSync(MOCK_FLAG_DIR, { recursive: true });
        const resumed = yield* step("mock-resume-step", { returns: Schema.String }, Effect.sync(() => {
          if (!existsSync(flag)) { writeFileSync(flag, "first-attempt-paused\n", "utf8"); throw new Error("mock transient failure: run should pause and resume"); }
          return "resumed-ok";
        }));
        return { workflow: WORKFLOW, version: 2, mode, scenario, runKey, outcome: "completed", resumed, stored, cleanupLog: CLEANUP_LOG };
      }
      const child = yield* invoke("mock-child", mockChild, { mode: "mock-test", scenario, runKey });
      const first = child.outcome === "completed" ? child.value : { score: 0, passed: false, reason: "child " + child.outcome };
      let attempt = 1; let score = first; let retried = false;
      while (!score.passed && attempt < 2 && scenario !== "eval-fail-hard") {
        retried = true; attempt += 1;
        score = yield* step("mock-retry-eval-" + attempt, { returns: ScoreSchema }, Effect.sync(() => ({ score: 4, passed: true, reason: "mock retry evaluation passed" })));
      }
      if (!score.passed) {
        if (scenario === "eval-fail-hard") {
          yield* step("mock-failure-record", { returns: AnySchema }, Effect.sync(() => ({ recorded: true, score: score.score })));
          return yield* stop("evaluation_failed_after_retries: mock hard failure");
        }
        if (scenario === "eval-fail") return { workflow: WORKFLOW, version: 2, mode, scenario, runKey, outcome: "completed", evaluationFailedRecorded: true, retried, cleanupLog: CLEANUP_LOG };
        return yield* stop("evaluation_failed: " + score.reason);
      }
      return { workflow: WORKFLOW, version: 2, mode, scenario, runKey, outcome: "completed", score, retried, attempts: attempt, stored, parallel: parallel.map((x) => x.role), cleanupLog: CLEANUP_LOG };
    }

    if (mode === "approval-check") {
      const answer = yield* ask("owner-approval", { kind: "owner", title: "Engawa v2 owner approval?", choices: ["proceed", "hold"], timeout: "1 second" });
      if (Option.isNone(answer) || answer.value.choice !== "proceed") return yield* stop("owner approval not granted (or timed out)");
      return { workflow: WORKFLOW, version: 2, mode, approved: true };
    }

    const ld0 = yield* step("load-ledgers", { returns: AnySchema }, Effect.sync(() => loadLedgers(repoDir)));
    if (ld0.missing.length) return yield* stop("ledger_schema_error: missing " + ld0.missing.join(","));
    if (ld0.budget.balanceCu < BUDGET_POLICY.reserveMinCu) return yield* stop(`reserve_breached: balance ${ld0.budget.balanceCu} < 30`);
    if (ld0.budget.tokenUsed >= ld0.budget.tokenCap) return yield* stop(`token_budget_exhausted: ${ld0.budget.tokenUsed}/${ld0.budget.tokenCap}`);
    if (ld0.budget.remainingCu <= 0.5) return yield* stop(`gpu_budget_exhausted: remaining ${ld0.budget.remainingCu}`);

    if (mode === "readonly-triage") {
      const eligible = eligibleGoals(ld0.goals, payload.goalIds);
      if (!eligible.length) return yield* stop("no_eligible_goals");
      // Readonly mode: one triage agent, no store writes, no GPU/ledger updates, early return.
      const tri = yield* agent("readonly-triage", {
        project: PROJECT_ID, workspace: { type: "root" }, model: ROLE_MODELS.director, runtimeMode: "full-access", interactionMode: "plan",
        title: "Engawa v2 readonly triage", timeout: "15 minutes", returns: TriageSchema,
        brief: `READONLY. Do not edit/commit/push/run tests/GPU/paid API. Read ${repoDir}/research/multi-character-dialogue/GOAL_REGISTRY.json, RESEARCH_STATE.json, EXPERIMENT_LEDGER.json and select next experiment from eligible goals: ${JSON.stringify(eligible.map((g) => ({ id: g.id, title: g.title, status: g.status, next_experiment: g.next_experiment })))}. Honor stopRecommended if no autonomous work remains. Return JSON Schema only. State model.`
      });
      return { workflow: WORKFLOW, version: 2, mode, readOnly: true, budgetSnapshot: ld0.budget, triage: tri.value, sideEffects: { ledgersWritten: false, gpuStarted: false, agentsLaunched: 1 } };
    }

    if (mode === "agent-smoke") {
      // GPU-free production validation: one real agent, no file edits, no GPU, strict schema.
      const smoke = yield* agent.try("agent-smoke-real", {
        project: PROJECT_ID, workspace: { type: "root" }, model: ROLE_MODELS.researcher, runtimeMode: "full-access", interactionMode: "plan",
        title: "Engawa v2 GPU-free real agent smoke", timeout: "6 minutes", returns: Schema.Struct({ ok: Schema.Boolean, summary: Schema.String, model: Schema.String }),
        brief: "GPU/API off. Do not edit files, do not commit, do not start Colab, do not call paid API. Read research/multi-character-dialogue/GOAL_REGISTRY.json and return JSON with ok=true, a 1-sentence summary of current next priority, and your model id."
      });
      if (smoke.outcome === "failed") return yield* stop("agent_smoke_failed: " + smoke.reason);
      return { workflow: WORKFLOW, version: 2, mode, realAgent: true, gpuUsed: false, agent: smoke.value, threadId: smoke.thread?.threadId || "", pass: smoke.value.ok === true };
    }

    if (mode !== "research-cycle") return yield* stop("unsupported mode: validate|mock-test|approval-check|readonly-triage|agent-smoke|research-cycle");

    // ---------------- Production research loop v2 ----------------
    const allowGpu = payload.allowGpu === true;
    const maxCycles = Math.max(1, Math.floor(Number(payload.maxCycles ?? 100000)));
    const maxHours = Math.max(0.05, Number(payload.maxHours ?? 1000));
    const runKeyRaw = String(payload.runKey || ("run-" + run.id));
    const runKey = runKeyRaw.replace(/[^A-Za-z0-9_.-]/g, "_");
    const startMs = yield* step("start-ms", { returns: Schema.Number }, Effect.sync(() => Date.now()));
    const deadlineMs = startMs + maxHours * 3600000;
    const goalIds = Array.isArray(payload.goalIds) ? payload.goalIds : [];
    const gpuRetries = Math.max(0, Math.min(5, Math.floor(Number(payload.gpuRetries ?? 1))));
    const gpuBackoff = String(payload.gpuBackoff || "2 minutes");
    const results = [];
    let gpuSession = null; let gpuType = null; let gpuAvailable = false;
    let stopReason = null;
    const shortId = String(run.id).replace(/[^A-Za-z0-9]/g, "").slice(0, 8);
    const sessionName = `engawa-a4-${shortId}`;
    if (allowGpu) {
      const actual0 = yield* step("colab-verify-start", { returns: AnySchema }, Effect.sync(() => parseColabUsage()));
      if (!actual0.ok) return yield* stop("cannot_verify_colab_usage: " + actual0.error);
      if (actual0.balance_cu < BUDGET_POLICY.reserveMinCu) return yield* stop(`colab_reserve_breached: ${actual0.balance_cu} < 30`);
      let prov = null;
      for (let attempt = 0; attempt <= gpuRetries; attempt++) {
        prov = yield* step(`gpu-provision-${attempt}`, { returns: AnySchema }, Effect.sync(() => provisionGpu(sessionName)));
        if (prov.ok) break;
        if (attempt < gpuRetries) yield* sleep(`gpu-backoff-${attempt}`, gpuBackoff);
      }
      if (prov.ok) {
        gpuSession = prov.session; gpuType = prov.gpu; gpuAvailable = true;
        yield* step("store-gpu-session", { returns: AnySchema }, Effect.gen(function* () {
          const entry = store.entry("engawa-research/gpu/session/" + run.id, Schema.String);
          yield* entry.set(String(prov.session));
          return { stored: prov.session };
        }));
      } else {
        results.push({ phase: "gpu_provision", status: "UNAVAILABLE_CPU_FALLBACK", error: prov.error });
      }
    }

    for (let cycle = 1; cycle <= maxCycles; cycle++) {
      const nowMs = yield* step(`now-${cycle}`, { returns: Schema.Number }, Effect.sync(() => Date.now()));
      if (nowMs >= deadlineMs) { stopReason = "checkpointed_time_limit"; break; }
      const ld = yield* step(`load-ledgers-c${cycle}`, { returns: AnySchema }, Effect.sync(() => loadLedgers(repoDir)));
      if (ld.missing.length) return yield* stop("ledger_schema_error: " + ld.missing.join(","));
      const eligible = eligibleGoals(ld.goals, goalIds);
      if (!eligible.length) { stopReason = "no_eligible_goals_for_filter"; break; }
      // checkpoint duplicate prevention (resume-safe)
      const checkpointKey = `engawa-research/checkpoint/${runKey}/${cycle}`;
      const prevCheckpoint = yield* step(`checkpoint-${cycle}`, { returns: Schema.String }, Effect.gen(function* () {
        const entry = store.entry(checkpointKey, Schema.String);
        const opt = yield* entry.get;
        return Option.isSome(opt) ? String(opt.value) : "";
      }));
      if (prevCheckpoint) { results.push({ cycle, outcome: "skipped_already_done", checkpoint: JSON.parse(prevCheckpoint) }); continue; }

      // per-cycle GPU retry (do not end research on temporary GPU unavailability; CPU work continues)
      if (allowGpu && !gpuAvailable) {
        let prov2 = null;
        for (let attempt = 0; attempt <= Math.min(1, gpuRetries); attempt++) {
          prov2 = yield* step(`gpu-retry-${cycle}-${attempt}`, { returns: AnySchema }, Effect.sync(() => provisionGpu(sessionName)));
          if (prov2.ok) break;
          if (attempt < Math.min(1, gpuRetries)) yield* sleep(`gpu-retry-backoff-${cycle}-${attempt}`, gpuBackoff);
        }
        if (prov2 && prov2.ok) {
          gpuSession = prov2.session; gpuType = prov2.gpu; gpuAvailable = true;
          yield* step("store-gpu-session-" + cycle, { returns: AnySchema }, Effect.gen(function* () {
            const entry = store.entry("engawa-research/gpu/session/" + run.id, Schema.String);
            yield* entry.set(String(prov2.session));
            return { stored: prov2.session };
          }));
          results.push({ cycle, phase: "gpu_retry", status: "ACQUIRED", gpu: gpuType });
        } else {
          results.push({ cycle, phase: "gpu_retry", status: "UNAVAILABLE_CPU_CONTINUE", error: prov2 ? prov2.error : "unknown" });
        }
      }
      // per-cycle triage re-run
      const tri = yield* agent("triage-" + cycle, {
        project: PROJECT_ID, workspace: { type: "root" }, model: ROLE_MODELS.director, runtimeMode: "full-access", interactionMode: "plan",
        title: `Engawa v2 triage cycle ${cycle}`, timeout: "15 minutes", returns: TriageSchema,
        brief: `Read latest ledgers in ${repoDir}/research/multi-character-dialogue/ (GOAL_REGISTRY, RESEARCH_STATE, EXPERIMENT_LEDGER, GPU_RESOURCE_LEDGER, TOKEN_USAGE_LEDGER). Eligible goals: ${JSON.stringify(eligible.map((g) => ({ id: g.id, title: g.title, status: g.status, next_experiment: g.next_experiment, unresolved: g.unresolved_problems })))}. Recent experiments: ${JSON.stringify((ld.experiments.experiments || []).slice(-6).map((e) => ({ id: e.id, goal_ids: e.goal_ids, verdict: e.verdict, result: String(e.result || "").slice(0, 200) })))}. Choose ONE goal and an alternative approach if prior attempts failed. Return JSON schema. Do not edit files or use GPU. State your model.`
      });
      if (tri.value.stopRecommended) return yield* stop("triage_stop: " + (tri.value.stopReason || "stopRecommended"));
      let selectedGoal = tri.value.selectedGoal;
      if (!eligible.some((g) => g.id === selectedGoal)) selectedGoal = eligible[0].id;
      const goalObj = eligible.find((g) => g.id === selectedGoal);

      // budget reservations (store-backed; prevents concurrent/retry double spending)
      const reserve = yield* step(`reserve-${cycle}`, { returns: AnySchema }, Effect.gen(function* () {
        const gpuEntry = store.entry("engawa-research/gpu/reserved_cu", Schema.Number);
        const tokEntry = store.entry("engawa-research/token_reserved", Schema.Number);
        const gOpt = yield* gpuEntry.get; const tOpt = yield* tokEntry.get;
        const gRes = Option.isSome(gOpt) ? Number(gOpt.value) : 0;
        const tRes = Option.isSome(tOpt) ? Number(tOpt.value) : 0;
        const gpuNeed = (allowGpu && gpuAvailable) ? 3.0 : 0.0;
        const tokenNeed = 250000;
        if (ld.budget.remainingCu - gRes < gpuNeed + 0.5) return { ok: false, reason: `gpu_reservation_rejected remaining=${ld.budget.remainingCu} reserved=${gRes} need=${gpuNeed}` };
        if (ld.budget.tokenUsed + tRes + tokenNeed > ld.budget.tokenCap) return { ok: false, reason: `token_reservation_rejected used=${ld.budget.tokenUsed} reserved=${tRes} need=${tokenNeed} cap=${ld.budget.tokenCap}` };
        yield* gpuEntry.set(gRes + gpuNeed);
        yield* tokEntry.set(tRes + tokenNeed);
        return { ok: true, gpuReserved: gRes + gpuNeed, tokenReserved: tRes + tokenNeed, gpuNeed, tokenNeed };
      }));
      if (!reserve.ok) return yield* stop("budget_stop: " + reserve.reason);

      const actualBefore = (allowGpu && gpuAvailable) ? yield* step(`colab-before-${cycle}`, { returns: AnySchema }, Effect.sync(() => parseColabUsage())) : null;
      if (actualBefore && (!actualBefore.ok || actualBefore.balance_cu < BUDGET_POLICY.reserveMinCu)) {
        yield* step(`release-reserve-pre-${cycle}`, { returns: AnySchema }, Effect.gen(function* () {
          const ge = store.entry("engawa-research/gpu/reserved_cu", Schema.Number); const te = store.entry("engawa-research/token_reserved", Schema.Number);
          const go = yield* ge.get; const to = yield* te.get;
          if (Option.isSome(go)) yield* ge.set(Math.max(0, Number(go.value) - reserve.gpuNeed));
          if (Option.isSome(to)) yield* te.set(Math.max(0, Number(to.value) - reserve.tokenNeed));
          return { released: true };
        }));
        return yield* stop("colab_verification_failed_or_reserve_breached");
      }

      const timeBeforeResearch = yield* step(`now-pre-research-${cycle}`, { returns: Schema.Number }, Effect.sync(() => Date.now()));
      if (timeBeforeResearch >= deadlineMs) { stopReason = "checkpointed_time_limit"; break; }
      // research execution inside GPU shared pool (even CPU fallback uses same lock/pool)
      const gpuForThis = allowGpu && gpuAvailable;
      const researchRun = yield* within("engawa-research-gpu", { limit: 1 }, agent.try("research-" + cycle, {
        project: PROJECT_ID,
        workspace: { type: "worktree", baseRef: "origin/research/multi-character-dialogue", startFromOrigin: true },
        model: ROLE_MODELS.researcher, runtimeMode: "full-access", interactionMode: "default",
        title: `Engawa v2 research C${cycle} ${selectedGoal}`, timeout: gpuForThis ? "60 minutes" : "15 minutes", returns: ResearchSchema,
        brief: `Goal ${selectedGoal}: ${goalObj.title || ""}\nTriage rationale: ${tri.value.rationale}\nExperiments: ${JSON.stringify(tri.value.experiments)}\nEvidence: ${JSON.stringify(tri.value.evidence)}\nBudget policy: ${JSON.stringify(BUDGET_POLICY)}\nCurrent Colab session: ${gpuForThis ? gpuSession + " (" + gpuType + ")" : "NONE (CPU-only, do NOT start GPU, do NOT call Colab)"}\nGPU rules: ${gpuForThis ? "Use only the provided Colab session. T4 must use float16 compute, never bfloat16; start with small pilot batch 1-2 and tune max_new_tokens/batch/model size. Check actual usage before heavy work; stop before remaining research CU <0.5 or balance <30 CU; never stop other sessions." : "GPU disabled for this cycle; do CPU-only work (prompt/schema design, log analysis, local evaluation, JVM tests, OSS audit, non-blocking code)."}\nRules: no paid API, no main merge, no release, no Irodori TTS, work only in your worktree, commit/push your work branch, do not modify canonical ledgers (workflow updates them). If prior attempts failed, choose a genuinely different approach. Return ResearchSchema JSON with honest metrics; achievedClaim only with strong verifiable evidence. State your model.`
      }));
      let researchResult = researchRun.outcome === "done" ? researchRun.value : null;
      let researchError = researchRun.outcome === "failed" ? researchRun.reason : null;
      if (researchRun.outcome === "failed") {
        // fallback inside the same GPU pool
        const fb = yield* within("engawa-research-gpu", { limit: 1 }, agent.try("research-fallback-" + cycle, {
          project: PROJECT_ID, workspace: { type: "worktree", baseRef: "origin/research/multi-character-dialogue", startFromOrigin: true },
          model: ROLE_MODELS.researcher, runtimeMode: "full-access", interactionMode: "default",
          title: `Engawa v2 fallback C${cycle} ${selectedGoal}`, timeout: "20 minutes", returns: ResearchSchema,
          brief: `Primary research agent failed (${researchError}). Retry a smaller CPU-only scope for goal ${selectedGoal}; no GPU/paid API; record failure reason and alternative method. State model.`
        }));
        if (fb.outcome === "failed") {
          researchError += " | fallback: " + fb.reason;
        } else researchResult = fb.value;
      }
      const timeBeforeEval = yield* step(`now-pre-eval-${cycle}`, { returns: Schema.Number }, Effect.sync(() => Date.now()));
      if (timeBeforeEval >= deadlineMs) { stopReason = "checkpointed_time_limit"; break; }
      // independent evaluation agent (production path): prefer Antigravity Neon, explicit fallback only if unavailable
      let evaluatorModelUsed = null; let evalOutcome = null;
      const evalBrief = `Independently evaluate the research cycle result for goal ${selectedGoal}.\nResearch result: ${JSON.stringify(researchResult).slice(0, 6000)}\nResearch error: ${researchError || "none"}\nGoal record: ${JSON.stringify(goalObj)}\nRules: read-only (no edits/commits/GPU/paid API); verify evidence exists, separate claims from verified facts; achieved=true ONLY if all achievement criteria are genuinely verified (human/device blocked items must be achieved=false). Return EvalSchema JSON. State your model.`;
      const evalTry = yield* agent.try("independent-eval-" + cycle, {
        project: PROJECT_ID, workspace: { type: "root" }, model: ROLE_MODELS.evaluator, runtimeMode: "full-access", interactionMode: "plan",
        title: `Engawa v2 independent eval C${cycle}`, timeout: "8 minutes", returns: EvalSchema, brief: evalBrief
      });
      if (evalTry.outcome === "done") { evalOutcome = evalTry.value; evaluatorModelUsed = evalTry.value.model || "antigravity/gemini-4-neon"; }
      else {
        const evalFb = yield* agent.try("independent-eval-fallback-" + cycle, {
          project: PROJECT_ID, workspace: { type: "root" }, model: ROLE_MODELS.evaluatorFallback, runtimeMode: "full-access", interactionMode: "plan",
          title: `Engenga v2 independent eval fallback C${cycle}`, timeout: "10 minutes", returns: EvalSchema,
          brief: evalBrief + `\nNote: Antigravity evaluator unavailable (${evalTry.reason}); this is an explicit fallback evaluator; record fallback in findings.`
        });
        if (evalFb.outcome === "done") { evalOutcome = evalFb.value; evaluatorModelUsed = evalFb.value.model || "opencode-go/deepseek-v4.1-flash(fallback)"; }
        else {
          evalOutcome = { verdict: "UNVALIDATED", passed: false, achieved: false, goalId: selectedGoal,
            metricsSummary: "Independent evaluation unavailable (primary: " + String(evalTry.reason || "").slice(0, 160) + " | fallback: " + String(evalFb.reason || "").slice(0, 160) + "); saved as UNVALIDATED and continuing other research.",
            findings: ["independent evaluation unavailable; result not verified"], nextRecommendation: "retry alternative evaluation or continue other goals; do not mark achieved", model: "none(unvalidated)" };
          evaluatorModelUsed = "none(unvalidated)";
        }
      }

      // actual Colab consumption/balance & reservation release
      let gpuSpend = 0; let balanceUpdate = null;
      if (gpuForThis) {
        const actualAfter = yield* step(`colab-after-${cycle}`, { returns: AnySchema }, Effect.sync(() => parseColabUsage()));
        if (actualAfter.ok) {
          gpuSpend = Math.max(0, Number((actualBefore.balance_cu - actualAfter.balance_cu).toFixed(3)));
          balanceUpdate = { balance_cu: actualAfter.balance_cu, rate_cu_per_hr: actualAfter.rate_cu_per_hr, active_assignments: actualAfter.active_assignments, verified_at_jst: new Date().toISOString() };
        } else {
          gpuSpend = Math.max(0, Number(reserve.gpuNeed || 0));
          gpuAvailable = false;
          balanceUpdate = { verified_at_jst: new Date().toISOString(), verificationError: actualAfter.error, note: "GPU usage verification failed; conservative reserved spend recorded; GPU disabled until verified" };
        }
      }
      const ledgerUpdate = yield* step(`update-ledgers-${cycle}`, { returns: AnySchema }, Effect.sync(() => {
        // release reservations atomically via store not possible in sync; do in separate step below
        const prevGpu = readJsonSafe(join(repoDir, "research/multi-character-dialogue/GPU_RESOURCE_LEDGER.json"), {});
        const prevUsed = Number(prevGpu?.usage?.total_used_cu ?? ld.budget.usedCu ?? 0);
        const newUsed = Number((prevUsed + gpuSpend).toFixed(2));
        const gpuUpdate = { spend_cu: gpuSpend, total_used_cu: newUsed, remaining_cu: Math.max(0, Number((80 - newUsed).toFixed(2))), balance: balanceUpdate || { balance_cu: ld.budget.balanceCu, verified_at_jst: new Date().toISOString() } };
        const tokenUpdate = { total_measured_tokens: Number(ld.budget.tokenUsed), stage_a4: Object.assign({}, readJsonSafe(join(repoDir, "research/multi-character-dialogue/TOKEN_USAGE_LEDGER.json"), {}).stage_a4 || {}, { lastCycle: cycle, note: "Agent-reported token counts not instrumented; reservations used for cap safety; do not fabricate exact tokens." }) };
        const goalRes = updateGoalLedgers(repoDir, { runId: run.id, cycle, goalId: selectedGoal, research: { result: researchResult, evidence: researchResult?.evidence || [], model: researchResult?.model || "", nextIdea: researchResult?.nextIdea || "" }, eval: evalOutcome, method: researchResult?.method || "", gpuUsedCu: gpuSpend, tokensUsed: 0, gpuLedgerUpdate: gpuUpdate, tokenLedgerUpdate: tokenUpdate });
        // append cu log if dir exists
        try {
          const cuLog = join(repoDir, "research/multi-character-dialogue/stage_a4/logs/cu_usage_log.jsonl");
          mkdirSync(dirname(cuLog), { recursive: true });
          appendFileSync(cuLog, JSON.stringify({ time_jst: new Date().toISOString(), balance_cu: balanceUpdate ? balanceUpdate.balance_cu : ld.budget.balanceCu, rate_cu_per_hr: balanceUpdate ? balanceUpdate.rate_cu_per_hr : 0, active: balanceUpdate ? balanceUpdate.active_assignments : 0, note: `workflow v2 cycle ${cycle} goal ${selectedGoal} spend ${gpuSpend} CU` }) + "\n", "utf8");
        } catch {}
        return goalRes;
      }));
      yield* step(`release-reserve-${cycle}`, { returns: AnySchema }, Effect.gen(function* () {
        const ge = store.entry("engawa-research/gpu/reserved_cu", Schema.Number); const te = store.entry("engawa-research/token_reserved", Schema.Number);
        const go = yield* ge.get; const to = yield* te.get;
        if (Option.isSome(go)) yield* ge.set(Math.max(0, Number(go.value) - reserve.gpuNeed));
        // Token consumption of T3 agents is not instrumented here: retain reservation conservatively per instruction.
        return { releasedGpu: true, tokenReleased: false, tokenReservationRetained: reserve.tokenNeed };
      }));
      const cycleResult = {
        cycle, goalId: selectedGoal, research: researchResult, researchError, eval: evalOutcome, evaluatorModelUsed,
        gpuUsedCu: gpuSpend, gpuSession: gpuForThis ? gpuSession : null, ledgerUpdate, evalPassed: !!evalOutcome?.passed,
        nextRecommendation: evalOutcome?.nextRecommendation || ""
      };
      results.push(cycleResult);
      yield* step(`checkpoint-save-${cycle}`, { returns: AnySchema }, Effect.gen(function* () {
        const entry = store.entry(checkpointKey, Schema.String);
        yield* entry.set(JSON.stringify(cycleResult));
        return { saved: checkpointKey };
      }));
      if (evalOutcome?.passed && evalOutcome?.achieved && researchResult?.achievedClaim) {
        // continue loop: other goals may still be unmet
      }
    }

    if (!stopReason) {
      const finalNow = yield* step("final-now", { returns: Schema.Number }, Effect.sync(() => Date.now()));
      stopReason = finalNow >= deadlineMs ? "checkpointed_time_limit" : "max_cycles_reached";
    }
    if ((stopReason === "checkpointed_time_limit" || stopReason === "max_cycles_reached") && payload.autoContinue !== false) {
      return yield* stop("AUTO_CONTINUE:" + stopReason + ":" + run.id);
    }
    return { workflow: WORKFLOW, version: 3, mode, outcome: stopReason, runId: run.id, runKey, gpuSessionUsed: gpuSession, gpuType, results, reminder: "LEDGER_UPDATED_BY_WORKFLOW; GPU session stopped by onEnd if created; autoContinue via next run when safety limit reached" };
  })
);
