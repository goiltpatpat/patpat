---
name: patpat-verify
description: Prove an implementation or repository claim against its authoritative artifact or user surface.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"READ_ONLY","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["acceptance-verified"],"verification_cmd":"git diff --check"}'
---

# Patpat Verify

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

For a bounded local proof, use this skill and its references; read the [operating protocol](../patpat-loop/references/operating-protocol.md) in full for uncertainty, security, auth, billing, secrets, schema/migration, architecture, cross-cutting work, or delivery intent without loading the router. Read [proof over proxy](../patpat-loop/principles/proof-over-proxy.md) and preserve safety.

## The Iron Law of Verification

```text
NO COMPLETION CLAIMS WITHOUT FRESH, CANDIDATE-BOUND EVIDENCE
```

Run the authoritative check directly in the current turn via native tools (shell, test runner, browser, or live client), inspect raw stdout/stderr/exit code or rendered output yourself, and confirm it satisfies the criteria before claiming completion. Inside a durable `patpat-run`, reuse prior evidence only when `patpat-run check-gate` passes for that gate (proving freshness for the current candidate, proof contract, evidence epoch, and snapshot/tree) and always report reused evidence as reused. Bind ignored files, external inputs, and process/dependency state separately or rerun.

## Build the proof

1. Reconcile requested outcomes with the proof contract via [proof over proxy](../patpat-loop/principles/proof-over-proxy.md); name gaps before running checks.
2. Identify the authoritative artifact or user surface and capture a baseline/repro when relevant.
3. Run the smallest targeted automated check; isolate live servers, browsers, or databases per [runtime isolation](references/verification-standards.md#runtime-isolation).
4. When a broader suite runs, classify failures as `pre-existing` (same test and signature on pinned base SHA in a clean temporary worktree removed via `git worktree remove`, or—outside Git—against an unmodified pre-edit snapshot in a clean temp directory), `new`, or `unclassified` per [broader-suite failure classification](references/verification-standards.md#broader-suite-failure-classification). Any `new` or `unclassified` failure blocks `verified`.
5. Exercise changed behavior through the authoritative interface with a concrete oracle—never mock counts, copied constants, source-grep tests, or self-referential expectations. Match proof to surface: **logic/defects** -> F2P or invariant checks; **perf** -> `>=5`-trial before->after delta, never Big-O prose alone; **UI/CSS** -> live browser/Playwright (Desktop + Mobile, zoom, state transitions, fix worst defect) plus a **Visual & Taste Critique** on rendered screenshots (verify layout placement, visual hierarchy, icon craft / zero AI-slop clichés, and non-duplication with existing menus/settings, because static code review is blind to visual taste): **`build` + `/health` is a proxy, and `/login` or an auth wall is NEVER `verified`**—sign in and exercise the changed flow, or report `partially verified`. Enforce an **immutable verifier boundary**: treat edits to existing tests/verifiers in the same diff as suspicious until justified and re-verified. Use a scoped **Feature Map** (`references/features/*.md`) for large apps, and test >=1 adversarial counterexample (`falsification_vector`) on non-trivial logic.
6. Observe visible output and material side effects directly, and inspect the final diff and VCS status (or pre/post snapshot diff and SHA-256 manifest in non-Git workspaces) for unrelated changes.
7. Record command/action, observed result, cleanup, and what is still weak or unchecked per material claim; never mark uncovered outcomes `verified`.

## Claim-adaptive verification and outcomes

Apply claim-adaptive depth, mutation-resilience checks, proxy rejection, and committed-head fresh binding per [claim-adaptive verification](references/verification-standards.md#claim-adaptive-verification-and-fresh-binding). Inspect artifacts directly rather than trusting an implementing agent's summary.

Classify the outcome with exactly one label:

- `verified`: Claimed behavior observed on the authoritative surface and required checks passed.
- `partially verified`: Some required evidence passed, with a named unchecked surface or condition.
- `implemented but not verified`: Change exists without meaningful behavioral proof.
- `not implemented`: No implementation change made.

On failure, classify the failure and change hypothesis, implementation, verifier, or environment before retrying.

## Project-local verifier & Feature Map scaffolding

When a repo lacks repeatable verification, design a minimal project-local verifier (`.agents/skills/verify-<app>/SKILL.md` or `.patpat/verify.sh` + scoped **Feature Map** `features/README.md`: what exists, how to reach/drive it, **what usually lies**—where unit tests, mocks, or `build`+`/health` hide live UI/runtime failures—and isolated ports/dirs). Writing persistent verifier files is an authorized local mutation—hand off via `patpat-loop`/`patpat-change` with a proof contract and `patpat-verify` + `patpat-review` closure.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
