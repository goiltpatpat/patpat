# Independent Review Playbook

Read repository truth, [proof over proxy](../principles/proof-over-proxy.md), and preserve safety.

## Risk-tiered review depth

Match reviewer isolation to blast radius so routine PRs stay fast and noise-free while high-risk changes get independent dual-axis scrutiny:

| Tier | Trigger | Reviewer Topology | Receipt / Gate |
| --- | --- | --- | --- |
| **Tier 0 (Verify only)** | Clear, bounded, reversible local edit (`< 4` files, `< 250` changed lines) with no delivery intent, security/auth/billing/secrets, schema/migration, cross-cutting/architecture scope, or durable-run `LEARN`/`REPORT` | 0 reviewers (`patpat-verify` only) | Local proof closure |
| **Tier 1 (Standard delivery)** | Small-to-medium bounded PR (`Door: two-way`, `< 4` files, `< 250` changed lines, no high-risk surface below) | **1** fresh read-only reviewer running Spec Fidelity then Standards Compliance serially | `verify_review.py --root <workspace-root>` (`isolation: "serial"` or omitted) |
| **Tier 2 (High-risk / Dual-Axis)** | Any `Door: one-way`, auth/security/billing/permissions/secrets/crypto, schema migration, concurrency/state machine, `>= 4` files or `>= 250` changed lines, new executable script/verifier, durable-run `LEARN`/`REPORT` or release, or explicit user request | **2 parallel fresh (non-forked)** read-only reviewers (`Spec fidelity` + `Standards compliance`) | `verify_review.py --root <workspace-root> --require-isolated-axes` (`axes: ["spec-fidelity", "standards-compliance"]`, `isolation: "parallel-fresh"`) |

## Review steps

1. Freeze the objective, proof contract, exact diff/artifact, and raw verification receipts; classify the change into Tier 1 or Tier 2 above (always escalate when uncertain).
2. Use a separate read-only reviewer for high-risk work when available and authorized; enforce double-blind review (pass only objective, proof contract, exact diff or patch path, snapshot binding, and raw verification receipts—strip implementer chain-of-thought, rationalizations, and intended conclusion). When the reviewer has no shell, include raw command outputs and any mutation-resilience proof in the packet; the reviewer reports missing packet artifacts as a verification gap rather than guessing, and the parent records the delivery review receipt after receiving the verdict. Maintain strict anti-sycophancy (no flattery or apologetic filler); lead with critique.
3. Trace changed contracts, callers, side effects, and safety boundaries. On large diffs, chunk review by **semantic slices** (contract/schema -> core logic -> callers/tests) rather than linear line order to prevent lost-in-the-middle attention decay.
4. Execute the solution-integrity audit.
5. Reconcile material requirements with the proof contract and try to falsify both implementation and proof claims (passing declared claims does not cover omitted requirements). Before emitting any `blocker` or `high` finding, run a **falsification filter**: trace data-flow reachability and existing guards (callers, types, tests) to confirm the defect is real and reachable; drop unverified speculation to prevent alert fatigue.
6. Report compact, bullet-dense, evidence-backed findings by severity (`blocker`, `high`, `medium`, `low`) so parent context stays lean across fix rounds. Suppress `low`/style nits on delivery gates when no behavioral defect exists. Require a concrete failing input or contract impact for every `blocker`/`high` finding; treat explicit `shortcut: <limit>, <when to upgrade>` comments as deliberate decisions unless expected load or current inputs already cross the stated limit, and split code by job rather than line count. Prefer compact diff/tree shapes from [earned representation](../references/earned-representation.md) for structural issues.
7. For accepted findings, name the earliest invalid decision via [failure edges](../references/execution-graph.md) and require the smallest fix + named re-verification.
8. Inspect the corrected artifact directly rather than accepting a summary.
9. State residual gaps; review never authorizes delivery.

## Solution-integrity audit

- **Assertion integrity (Floor Guard):** Flag deleted, relaxed, commented, or conditionalized assertions/rules and cheap-road-to-green moves: silenced checkers (`# noqa`, `# type: ignore`, `@ts-ignore`, `eslint-disable`, `nosemgrep`), unfinished stubs (`TODO`, empty `catch {}`/`except: pass`), weakened tests (`.skip`/`.todo`/`xit`, deleted tests/assertions), loosened thresholds, or unapproved exceptions. Require an explicit contract reason and replacement proof; confirm new behavioral tests fail against a one-line inversion or dummy return.
- **Genuine execution:** Behavioral proof must exercise the real target path and material side effects; mocks may support but never replace the authoritative surface.
- **Generalization:** Probe valid inputs, boundaries, and error paths; reject hardcoded fixture answers.
- **Fresh binding:** Bind evidence to the exact revision or reproducible snapshot, inputs, environment, and oracle. Delivery-bound claims require the committed head or [delivery proof](../../patpat-run/references/delivery-proof.md) (proven tree equals head tree).

Proven evidence laundering or correctness-invalidating bypass = `blocker`. Unavailable evidence is a verification gap, not proof of manipulation.

## Independent angles

When extra read-only reviewers are available and authorized, assign distinct angles with the same intent, diff, and rubric (never name model slugs; fall back serially if unavailable). Deduplicate, note disagreements, and weigh evidence independently of vote count (separate severity from confidence). Without safe execution, retain code-supported findings with conditions/impact and label the runtime gap (never call it reproduced); unproven impact stays a concern/gap.

## Lead judgment

Parent is a lead, not a neutral aggregator. Bucket findings into **Act on / Consider / Noted / Dismissed** keeping severity labels. Do not auto-apply. Check whether disputed findings stem from an ambiguous proof contract (`Contract misread` -> return to `PROOF CONTRACT`) before dismissing as noise. Flag **Doubt theater** if ≥2 consecutive cycles with substantive findings yield zero actionable items. Deliverable is a synthesized verdict only (no review comments, patches, or merges).
