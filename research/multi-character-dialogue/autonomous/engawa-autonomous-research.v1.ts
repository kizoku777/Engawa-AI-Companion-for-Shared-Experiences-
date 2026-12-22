import { appendFileSync, existsSync, mkdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

const { workflow, step, agent, ask, title, tags, stop, within, store, invoke } = T3;

const WORKFLOW = "engawa-autonomous-research";
const REPO = "C:/Users/junca/.t3/worktrees/engawa-dev/engawa-multi-character-dialogue";
const T3_HOME = "C:/Users/junca/.t3";
const LOG_DIR = join(T3_HOME, "workflows");
const CLEANUP_LOG = join(LOG_DIR, "engawa-autonomous-research.cleanup.jsonl");
const MOCK_FLAG_DIR = join(LOG_DIR, "engawa-autonomous-research-mock");
const PROJECT_ID = "dfbd57b1-2059-4514-89a6-caa2b1d16905";

const MODEL_POLICY = {
  providerInstanceId: "opencode",
  instanceId: "opencode",
  model: "opencode-go/deepseek-v4.1-flash",
  fallbackToOtherModels: false,
  extraBillingAllowed: false,
  paidEngawaApiAllowed: false,
  colabGpuAllowedWithoutApproval: true,
  note: "A3/A4 autonomous research uses opencode-go/deepseek-v4.1-flash only. No paid Engawa/external API. Colab GPU only via approved budget; stop if CU cannot be verified."
};

const BUDGET_POLICY = {
  gpuCapTotalCu: 80,
  reserveMinCu: 30,
  tokenCapTotal: 1000000000,
  stageA2Cu: 7.89,
  stageA2Tokens: 3414744,
  stageA3Cu: 4.21,
  stageA3MeasuredTokens: 560405,
  intermediateReviewAtCu: [20, 40, 60, 70],
  note: "Stage A2 + A3 carried into the 80 CU budget. Paid API budget is separate; 1B token cap is not a paid API allowance."
};

const STATES = ["NOT_STARTED", "RESEARCHING", "IMPLEMENTED", "VERIFIED", "FAILED", "BLOCKED", "ACHIEVED"];

function readJsonSafe(path, fallback) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return fallback;
  }
}

function readTextSafe(path) {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return "";
  }
}

function ensureDir(path) {
  try { mkdirSync(path, { recursive: true }); } catch {}
}

function mockCleanup(payload, end) {
  try {
    ensureDir(LOG_DIR);
    appendFileSync(CLEANUP_LOG, JSON.stringify({
      ts: new Date().toISOString(),
      workflow: WORKFLOW,
      id: end.id,
      outcome: end.outcome,
      reason: end.reason || "",
      scenario: payload.scenario || payload.mode || "",
      runKey: payload.runKey || ""
    }) + "\n", "utf8");
    const key = String(payload.runKey || "").replace(/[^A-Za-z0-9_.-]/g, "_");
    if (key) {
      const flag = join(MOCK_FLAG_DIR, key + ".flag");
      if (existsSync(flag)) unlinkSync(flag);
    }
  } catch {}
}

const InputSchema = Schema.Struct({
  mode: Schema.String,
  scenario: Schema.optional(Schema.String),
  runKey: Schema.optional(Schema.String),
  maxCycles: Schema.optional(Schema.Number),
  maxHours: Schema.optional(Schema.Number),
  goalIds: Schema.optional(Schema.Array(Schema.String)),
  repoDir: Schema.optional(Schema.String),
  model: Schema.optional(Schema.String)
});

const PolicyResultSchema = Schema.Struct({
  workflow: Schema.String,
  modelPolicy: Schema.Any,
  budgetPolicy: Schema.Any,
  repo: Schema.String,
  registered: Schema.Boolean
});

const MockStepSchema = Schema.Struct({
  role: Schema.String,
  ok: Schema.Boolean,
  note: Schema.String
});

const ScoreSchema = Schema.Struct({
  score: Schema.Number,
  passed: Schema.Boolean,
  reason: Schema.String
});

const GoalProblemSchema = Schema.Struct({
  goalId: Schema.String,
  title: Schema.String,
  status: Schema.String,
  current: Schema.String,
  nextExperiment: Schema.String
});

const triageSchema = Schema.Struct({
  selectedGoal: Schema.String,
  rationale: Schema.String,
  experiments: Schema.Array(Schema.String),
  evidence: Schema.Array(Schema.String),
  stopRecommended: Schema.Boolean,
  stopReason: Schema.String,
  model: Schema.String
});

const mockChildWorkflow = workflow(
  "engawa-autonomous-research-mock-child",
  { version: 1, payload: InputSchema, returns: ScoreSchema },
  Effect.fn(function* (payload) {
    const scenario = payload.scenario || "normal";
    const score = yield* step("mock-child-score", { returns: ScoreSchema }, Effect.sync(() => {
      if (scenario === "eval-fail" || scenario === "eval-fail-hard") return { score: 2.0, passed: false, reason: "mock evaluation below threshold" };
      if (scenario === "budget-stop") return { score: 0, passed: false, reason: "mock budget exhausted" };
      return { score: 4.0, passed: true, reason: "mock evaluation passed" };
    }));
    return score;
  })
);

workflow(
  WORKFLOW,
  {
    version: 1,
    payload: InputSchema,
    concurrency: 1,
    resumeAfter: [],
    onEnd: (payload, end) => Effect.sync(() => mockCleanup(payload, end))
  },
  Effect.fn(function* (payload, run) {
    const mode = String(payload.mode || "validate");
    const repoDir = String(payload.repoDir || REPO);
    yield* title(`Engawa autonomous research: ${mode}${payload.scenario ? " / " + payload.scenario : ""}`);
    yield* tags(["engawa", "research", mode]);
    yield* step("policy", { returns: PolicyResultSchema }, Effect.sync(() => ({
      workflow: WORKFLOW,
      modelPolicy: MODEL_POLICY,
      budgetPolicy: BUDGET_POLICY,
      repo: repoDir,
      registered: true
    })));

    if (mode === "validate") {
      const goals = readJsonSafe(join(repoDir, "research/multi-character-dialogue/GOAL_REGISTRY.json"), { goals: [] });
      return {
        workflow: WORKFLOW,
        version: 1,
        mode,
        registered: true,
        modelPolicy: MODEL_POLICY,
        budgetPolicy: BUDGET_POLICY,
        goalCount: Array.isArray(goals.goals) ? goals.goals.length : 0,
        note: "validate mode: no agent or GPU launched"
      };
    }

    if (mode === "mock-test") {
      const scenario = String(payload.scenario || "normal");
      const runKey = String(payload.runKey || (scenario + "-" + run.id)).replace(/[^A-Za-z0-9_.-]/g, "_");
      // exercise within + Effect.all + step without agents/GPU/paid API
      const parallel = yield* within(
        "engawa-research-mock-pool",
        { limit: 1 },
        Effect.all(
          [
            step("mock-role-dialogue", { returns: MockStepSchema }, Effect.sync(() => ({ role: "dialogue_researcher", ok: true, note: "mock only" }))),
            step("mock-role-runtime", { returns: MockStepSchema }, Effect.sync(() => ({ role: "runtime_engineer", ok: true, note: "mock only" })))
          ],
          { concurrency: 2 }
        )
      );
      // exercise durable store inside step
      const stored = yield* step("mock-store-write", { returns: Schema.Struct({ key: Schema.String, previous: Schema.Number, value: Schema.Number }) }, Effect.gen(function* () {
        const entry = store.entry("engawa-autonomous-research/mock/" + runKey, Schema.Number);
        const prevOpt = yield* entry.get;
        const prev = Option.isSome(prevOpt) ? Number(prevOpt.value) : 0;
        const next = prev + 1;
        yield* entry.set(next);
        return { key: "engawa-autonomous-research/mock/" + runKey, previous: prev, value: next };
      }));

      if (scenario === "budget-stop") {
        const budget = yield* step("mock-budget-check", { returns: Schema.Struct({ usedCu: Schema.Number, cap: Schema.Number, exhausted: Schema.Boolean }) }, Effect.sync(() => ({
          usedCu: BUDGET_POLICY.gpuCapTotalCu,
          cap: BUDGET_POLICY.gpuCapTotalCu,
          exhausted: true
        })));
        if (budget.exhausted) return yield* stop("budget_exhausted: mock GPU CU cap reached (80 CU)");
      }

      if (scenario === "resume") {
        const flag = join(MOCK_FLAG_DIR, runKey + ".flag");
        ensureDir(MOCK_FLAG_DIR);
        const resumed = yield* step("mock-resume-step", { returns: Schema.String }, Effect.sync(() => {
          if (!existsSync(flag)) {
            writeFileSync(flag, "first-attempt-paused\n", "utf8");
            throw new Error("mock transient failure: run should pause and resume");
          }
          return "resumed-ok";
        }));
        return {
          workflow: WORKFLOW,
          mode,
          scenario,
          runKey,
          outcome: "completed",
          resumed,
          stored,
          parallel: parallel.map((x) => x.role),
          cleanupLog: CLEANUP_LOG
        };
      }

      const child = yield* invoke("mock-child", mockChildWorkflow, { mode: "mock-test", scenario, runKey });
      const first = child.outcome === "completed" ? child.value : { score: 0, passed: false, reason: "child " + child.outcome };
      let attempt = 1;
      let score = first;
      let retried = false;
      while (!score.passed && attempt < 2 && scenario !== "eval-fail-hard") {
        retried = true;
        attempt += 1;
        const retryScore = yield* step("mock-retry-eval-" + attempt, { returns: ScoreSchema }, Effect.sync(() => ({ score: 4.0, passed: true, reason: "mock retry evaluation passed" })));
        score = retryScore;
      }
      if (!score.passed) {
        if (scenario === "eval-fail-hard" || scenario === "eval-fail") {
          const failed = yield* step("mock-failure-record", { returns: Schema.Struct({ recorded: Schema.Boolean, score: Schema.Number }) }, Effect.sync(() => ({ recorded: true, score: score.score })));
          if (scenario === "eval-fail-hard") return yield* stop("evaluation_failed_after_retries: mock hard failure");
          return { workflow: WORKFLOW, mode, scenario, runKey, outcome: "completed", evaluationFailedRecorded: failed, retried, cleanupLog: CLEANUP_LOG };
        }
        return yield* stop("evaluation_failed: " + score.reason);
      }
      return {
        workflow: WORKFLOW,
        mode,
        scenario,
        runKey,
        outcome: "completed",
        score,
        retried,
        attempts: attempt,
        stored,
        parallel: parallel.map((x) => x.role),
        cleanupLog: CLEANUP_LOG
      };
    }

    if (mode === "approval-check") {
      const answer = yield* ask("owner-approval", {
        title: "Engawa autonomous research: approve proceeding with a human-gated step?",
        choices: ["proceed", "hold"],
        timeout: "1 second"
      });
      if (Option.isNone(answer) || answer.value.choice !== "proceed") return yield* stop("owner approval not granted (or timed out)");
      return { workflow: WORKFLOW, mode, approved: true };
    }

    if (mode !== "research-cycle" && mode !== "readonly-triage") {
      return yield* stop("unsupported mode: use validate, mock-test, approval-check, readonly-triage, or research-cycle");
    }

    // Actual autonomous research mode: read persistent goals/ledgers, let specialist agents work in
    // isolated worktrees under GPU pool control, then verify and record. Not run during mock validation.
    const state = yield* step("collect-state", { returns: Schema.Any }, Effect.sync(() => {
      const researchDir = join(repoDir, "research/multi-character-dialogue");
      const goals = readJsonSafe(join(researchDir, "GOAL_REGISTRY.json"), { goals: [] });
      const stateJson = readJsonSafe(join(researchDir, "RESEARCH_STATE.json"), {});
      const gpu = readJsonSafe(join(researchDir, "GPU_RESOURCE_LEDGER.json"), {});
      const tokens = readJsonSafe(join(researchDir, "TOKEN_USAGE_LEDGER.json"), {});
      return { researchDir, goals, stateJson, gpu, tokens };
    }));
    const remaining = Number(state.gpu.remaining_cu ?? 0);
    const balance = Number(state.gpu.current_balance_cu ?? 0);
    if (balance < BUDGET_POLICY.reserveMinCu) return yield* stop("budget_reserve_breached: CU balance below 30");
    if (remaining <= 0) return yield* stop("budget_exhausted: no remaining research CU");

    const triage = yield* agent("readonly-triage", {
      project: PROJECT_ID,
      workspace: { type: "worktree", baseRef: "origin/research/multi-character-dialogue", startFromOrigin: true },
      model: { instanceId: MODEL_POLICY.instanceId, model: MODEL_POLICY.model },
      runtimeMode: "full-access",
      interactionMode: "default",
      title: "Engawa A4 research triage (readonly)",
      timeout: "20 minutes",
      returns: triageSchema,
      brief: `Engawa自律研究のreadonlyトリアージ。${JSON.stringify(BUDGET_POLICY)}\n現在のGOAL_REGISTRY/RESEARCH_STATE/EXPERIMENT_LEDGERを読み、未達・品質不足の目標から次に実行可能な小規模実験を選定。人間評価・実機・有料API・mainマージはBLOCKEDとして扱い、自律実行可能なものだけを選ぶ。有料API禁止、GPUはColab経由・既存セッション非干渉・残高30CU維持。コード変更はしない。出力はSchemaに従うJSON。`
    });
    if (triage.value.model !== MODEL_POLICY.model) return yield* stop("model policy violation in triage");

    const cycleCount = Math.max(1, Math.min(3, Math.floor(Number(payload.maxCycles || 1))));
    const results = [];
    for (let cycle = 1; cycle <= cycleCount; cycle++) {
      const impl = yield* within(
        "engawa-research-gpu",
        { limit: 1 },
        agent.try(`research-cycle-${cycle}`, {
          project: PROJECT_ID,
          workspace: { type: "worktree", baseRef: "origin/research/multi-character-dialogue", startFromOrigin: true },
          model: { instanceId: MODEL_POLICY.instanceId, model: MODEL_POLICY.model },
          runtimeMode: "full-access",
          interactionMode: "default",
          title: `Engawa A4 research cycle ${cycle}`,
          timeout: "60 minutes",
          returns: Schema.Any,
          brief: `選択目標: ${triage.value.selectedGoal}\n理由: ${triage.value.rationale}\n実験候補: ${JSON.stringify(triage.value.experiments)}\n証拠: ${JSON.stringify(triage.value.evidence)}\n${JSON.stringify(BUDGET_POLICY)}\n作業ルール: 既存成果物を壊さない。新しい成果物は stage_a4/ など新規配置。GPUはColab L4のみ、既存セッションに干渉せず、新規セッションは必ず停止し、logs/cu_usage_log.jsonlとledgersを更新。有料API禁止。実機・人間評価・mainマージ禁止。小さく比較実験し、独立評価（Judge/検証）と正直な負の結果を報告。commit/pushは研究ブランチのみ。`
        })
      );
      if (impl.outcome === "failed") {
        results.push({ cycle, outcome: "failed", reason: impl.reason });
        const retry = yield* agent.try(`research-cycle-${cycle}-fallback`, {
          project: PROJECT_ID,
          workspace: { type: "worktree", baseRef: "origin/research/multi-character-dialogue", startFromOrigin: true },
          model: { instanceId: MODEL_POLICY.instanceId, model: MODEL_POLICY.model },
          runtimeMode: "full-access",
          interactionMode: "default",
          title: `Engawa A4 research cycle ${cycle} fallback`,
          timeout: "30 minutes",
          returns: Schema.Any,
          brief: `前回失敗(${impl.reason})。より小さな検証スコープで再試行し、失敗理由と再現手順を残す。${JSON.stringify(BUDGET_POLICY)}`
        });
        if (retry.outcome !== "done") {
          results.push({ cycle, outcome: "failed_final", reason: retry.reason });
          return yield* stop("research_agent_failed: " + retry.reason);
        }
        results.push({ cycle, outcome: "done", value: retry.value });
      } else {
        results.push({ cycle, outcome: "done", value: impl.value });
      }
    }
    return { workflow: WORKFLOW, mode, triage: triage.value, results, note: "verify outputs in stage_a4 reports before marking goals ACHIEVED" };
  })
);
