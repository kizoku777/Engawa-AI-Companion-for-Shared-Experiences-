# T3 parallel development — Agent 3 integration / QA evidence

Index for the Agent 3 independent QA and Phase 20 integration-preparation evidence (2026-12-21).

- [AGENT3_INTEGRATION_QA_HANDOFF.md](AGENT3_INTEGRATION_QA_HANDOFF.md) — Phase 0 re-confirmation, PR #29/#30 status, conflict/ownership matrix, severity-ranked audit findings, QA results, budget contract review, Phase 20 plan summary and open items.
- [agent3/README.md](agent3/README.md) — local QA artifact index and reproduction commands.
- [../../T3_PARALLEL_DEVELOPMENT.md](../../T3_PARALLEL_DEVELOPMENT.md) — Phase 20 single-integration-candidate plan.

Existing evidence directories (`quality/phase15_1`, `phase16`, `phase18`, `phase19`) are not modified by this work.
A Gradle unit-test side effect temporarily rewrote four `quality/phase16/` files; they were restored from HEAD and are not part of this branch's commits.

No paid API call, no GPU use, no new model download, no main-branch push/merge, and no changes to other worktrees or emulators were made.
