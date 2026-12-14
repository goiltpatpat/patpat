# Default Delivery Playbook

Invoke after mutating work passes verify and review only when delivery intent exists (by meaning in any language): commit/PR/ship (`open a PR`, `commit`, `ship it`, e.g. Thai `"เปิด PR"`, `"ส่ง PR"`, `"คอมมิต"`), continuation (`overnight`, `going to bed`, `don't stop`, e.g. `"ทำยาวๆ เลย เดี๋ยวไปนอน"`), or explicit `land`/`merge` (e.g. `"เมิร์จเลย"`). A bare existing pull request is not delivery intent. Explicit `/patpat` activation alone does not invoke this playbook. Authority and pause gates still apply.

Read preserve safety, [proof over proxy](../principles/proof-over-proxy.md), and the [operating protocol](../references/operating-protocol.md).

Skip when higher-priority rules forbid automatic delivery, delivery intent is absent, the path was read-only/throwaway, the user opted out in any language (`don't commit`/`don't open a PR`/`local only`, e.g. `"แก้แค่ในเครื่อง ไม่ต้อง commit"`), or there is no in-scope diff vs base. Default commit-and-PR requires delivery intent.

1. Inspect `git status`, diff, dirty files, secrets, and noise; commit only in-scope changes.
2. Require fresh [`patpat-verify`](../../patpat-verify/SKILL.md) and [`patpat-review`](../../patpat-review/SKILL.md) for that diff (stop if missing/failed); see [delivery proof](../../patpat-run/references/delivery-proof.md).
3. Commit on a task branch (small ordered commit; never commit Memory Bank, secrets, run-state, or unrelated files). In a durable run, stage and pass `run_state.py check-gate --gate commit` first. Before pushing, prove the committed head (stop on failure):
   - Durable run: `run_state.py check-gate --gate ship`.
   - Program slice/head: `program_state.py check-delivery` (`--unit <id>`, `--checkout <worktree>`).
   - Non-durable: rerun the authoritative check on the committed head (review holds only if committed diff matches reviewed diff).
4. Push non-force. If a PR exists, update and re-check (never duplicate); keep drafts in draft unless delivery intent includes ready-PR, `land`/`merge`, or continuation with passing current-head verify + review. Otherwise open one ready PR (never draft). Keep PR body <= 40 lines (lead with merge-risk callout (reversibility and blast radius) and goal under `## Why`; link long logs in a file or comment). Report URL or exact stop reason.
5. Do not start PR Readiness Handoff from here unless asked to drive the PR to merge-ready.
6. Merge only via [authorized delivery](authorized-delivery.md) on explicit `land`/`merge`. Overnight/continuation stops at merge-ready. Classify red CI per [PR readiness handoff](pr-handoff.md) step 5 and follow the [CI flake policy](../references/git-and-ship.md#merge-and-ci-flake-policy). Never land a real failure.
7. Pause for production deploy, package publish, force-push, secret rotation, protected-default merge without land language, and risky auth/billing/permission changes.

Multi-phase checkpoints ([sequence verifiable units](../principles/sequence-verifiable-units.md)) require exact-head verification, may not update an existing PR without independent review at that head, and never satisfy this playbook's final review or ready-PR gate.
