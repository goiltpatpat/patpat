---
name: patpat-interrogate
description: Challenge architecture, designs, and changes from adversarial independent perspectives without editing.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"READ_ONLY","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["adversarial-scrutiny-passed"],"verification_cmd":"git diff --check"}'
---

# Patpat Interrogate

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

Run adversarial multi-perspective review to stress-test designs, code changes, and unstated assumptions before delivery. Maintain a critique-first, anti-sycophancy posture: eliminate flattery and apologetic filler, state technical findings directly, and actively seek counter-arguments and failure modes before affirming any design.

## Process

1. State Intent: Explicitly formulate the objective, target invariant, and non-goals from commit messages, task briefs, and changed contracts.
2. Determine Scope: Bind evidence to the exact candidate revision or reproducible working-tree snapshot; for push-, PR-, or delivery-bound claims, require the committed head or the durable gate in [delivery proof](../patpat-run/references/delivery-proof.md). Never review an ambiguous or undefined scope.
3. Multi-Angle Skepticism:
   - Boundary & Security angle: Look for unsanitized inputs, unmasked credentials, missing permission gates, and denial-of-service paths.
   - Concurrency & State angle: Look for race conditions, cache incoherence, re-entrancy, and non-idempotent side effects.
   - Epistemic & Evidence angle: Look for proxy testing, mock theater, unverified assertions, and missing failure-mode tests.
   - Maintainability & Anti-Slop angle: Look for commentary replacing design clarity, duplicate abstractions, and unnecessary complexity.
4. Coordinator Re-Execution Gate: Independently re-execute every adversary's repro command before reporting, dropping any finding that fails to reproduce or violate the stated intent. Merge findings that share a root cause into one canonical finding, and emit an explicit `Dropped` count and reason per angle.
5. Synthesize Findings: Back every surviving finding with its re-executed command or test receipt when the target is runnable, or a concrete `file:line` failure trace when execution is impossible; drop speculative style or hypothetical-future nitpicks and avoid decision-fatigue walls of questions. Order findings strictly by severity (`blocker`, `high`, `medium`, `low`). State `no findings` only when all skeptical angles are demonstrably cleared. Do not auto-apply edits.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
