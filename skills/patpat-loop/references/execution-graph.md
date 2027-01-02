# Execution Graph

Use this graph for durable runs, failure recovery, and phase transitions while preserving native judgment inside each step.

```text
FRAME -> INSPECT -> [READ-ONLY ANSWER -> REPORT | DESIGN GATE -> PROOF CONTRACT | PROOF CONTRACT -> ACT -> VERIFY]
VERIFY -> REPORT (small <4-file / <250-line non-shipping local reversible edits) | REVIEW
REVIEW -> changes required -> INSPECT / PROOF CONTRACT / ACT -> VERIFY | LEARN? -> propose & wait -> approved -> VERIFY -> REVIEW -> REPORT | REPORT
REPORT --delivery intent only--> patpat-ship (external; run remains terminal) -> LAND? -> MERGE (explicit land/merge + passing provider gate)
```

Pause before data deletion, production changes, weakened safety boundaries, billing/permission edits, force-push, publish, or deploy. Overnight, going to bed, and don't-stop language are delivery intent and stop at merge-ready.

## Failure edges

```text
CONTRADICTION (verification, review, provider, or usage)
  -> requirement or design premise invalid -> INSPECT (rewind/redesign instead of patching over polluted state)
  -> claim, surface, action, or expectation invalid -> PROOF CONTRACT
  -> implementation wrong under a valid contract -> ACT
  -> valid claim lacks evidence -> VERIFY
  -> environment blocker -> INSPECT or report the blocker

LEARN?
  -> recurring failure -> propose smallest enforceable constraint -> wait for approval (shared/global requires explicit authority)
       -> approved -> VERIFY -> REVIEW -> REPORT | pending -> remain at LEARN | declined -> REPORT
  -> one-off fact -> REPORT
```

## Bounded retry and Diagnostic Delta

Identify a repeated failure by the same proof step and stable blocker or error signature. Record the relevant candidate snapshot for each failure, but a changed snapshot alone does not break the streak when successive fixes preserve the same failed premise. A retry must add evidence or change the hypothesis, implementation, verifier, or environment; command spelling alone is not a change.

After the second consecutive failure, stop before any third execution and record one compact `Diagnostic Delta`. It must state `Expected`, `Actual`, `Changed`, `Hypothesis`, and `Next`:

```text
Expected: <predeclared observation>
Actual: <observed result and stable error signature>
Changed: <evidence or variable changed since the prior attempt, or none>
Hypothesis: <falsifiable causal explanation>
Next: <one discriminating action>
```

A third attempt is allowed only when `Next` changes at least one of the hypothesis, implementation, verifier, environment, or available evidence. Never rerun the same command against the same relevant state merely to seek a different result. If the discriminating action crosses the approved task boundary or requires new authority, follow [pause safely](../playbooks/pause-safely.md): preserve the current safe state and report the delta, boundary, and exact evidence or authority needed. After three consecutive failures with the same blocker key, failure class, and proof step, report the blocker and the evidence required to continue; durable runs enter `BLOCKED`.

## Durable run state rules

- `patpat-run` persists only the mutating path; read-only answers and diagnosis-only blockers report directly.
- Returning from `VERIFY` or `REVIEW` to `INSPECT` or `PROOF_CONTRACT` clears stale contract/verify/review receipts and advances the evidence epoch; record the revised 5-field contract before `ACT`.
- After an approved `LEARN` edit, `VERIFY` advances the evidence epoch and requires a fresh independent review before `REPORT`. The `LEARN` approval hold is a human authorization boundary—never edit before explicit approval.
- `REPORT` is terminal; new post-delivery evidence, a new head, or a late merge starts a new scoped run.

## Phase-Boundary Hygiene

Keep coupled pre-build design phases (`FRAME -> INSPECT -> DESIGN GATE`) in one unbroken context window so domain decisions stay primary-source. For independent execution slices, noisy read-only recon, or isolated verification, spawn a **fresh (non-forked) subagent** with a **pointer-only brief** (spec, slice, commits, and exact proof bar) rather than dragging stale transcript noise forward.
