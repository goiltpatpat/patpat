---
name: patpat-change
description: Implement one bounded feature, localized refactor, or known-cause fix with a small diff and explicit proof.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"LOCAL_MUTATION","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["bounded-change-staged"],"verification_cmd":"git diff --check"}'
---

# Patpat Change

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

When routed from `patpat-loop` for clear, bounded, reversible local work, its inline gates satisfy startup without rereading unchanged protocol files; otherwise read [operating protocol](../patpat-loop/references/operating-protocol.md) and [execution graph](../patpat-loop/references/execution-graph.md) first. Read [proof over proxy](../patpat-loop/principles/proof-over-proxy.md) and apply [bounded change](../patpat-loop/playbooks/bounded-change.md).

## Execution Rules

- **Specialized playbooks (load only when triggered):**
  - Behavior-preserving refactor -> [behavior-preserving refactor](../patpat-loop/playbooks/behavior-preserving-refactor.md); switch high-blast-radius renames/moves to **expand -> batched green migrate -> contract**.
  - Test-first or cheap regression target -> [regression first](../patpat-loop/playbooks/regression-first.md) (one vertical red -> green -> refactor seam at a time; observe fail-before or state why-not; derive expectations from independent specs/boundaries, including >=1 negative case).
  - Pixel-equivalence / visual migration -> [visual equivalence](../patpat-loop/playbooks/visual-equivalence.md) without weakening its baseline.
- **Craft & performance:** On non-trivial UI/craft changes, inspect the rendered live surface like a user (visual hierarchy, icon craft, interaction states) rather than trusting build output alone. On perf/"100x" asks, profile the hot path first, delete unnecessary steps before micro-tuning, prove differential equivalence on hot-path swaps, and report comparable `>=5`-trial baseline vs post numbers.
- **Minimal, complete patch:** Inspect VCS state and nearby callers before editing (in non-Git workspaces, disclose no rollback and snapshot targets first). Verify new imports exist in the repo/lockfile, update all callers of changed shared interfaces, avoid speculative abstractions or unrelated cleanup, and mark any deliberate bounded shortcut as `shortcut: <limit>, <when to upgrade>`.

## Proof closure

Define the five-field proof contract before any mutation. Close mutating work with:

- Always: [`patpat-verify`](../patpat-verify/SKILL.md), using authoritative evidence.
- When required: [`patpat-review`](../patpat-review/SKILL.md) for delivery intent, auth/security/billing/secrets, schema/migration, architecture or cross-cutting scope, durable-run LEARN or REPORT, land/merge, or another operating-protocol review gate.

For clear, bounded, reversible local work with none of those review requirements, proceed from verification to REPORT without independent review.
