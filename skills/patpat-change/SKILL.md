---
name: patpat-change
description: Implement one bounded feature, localized refactor, or known-cause fix with a small diff and explicit proof.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"LOCAL_MUTATION","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["bounded-change-staged"],"verification_cmd":"git diff --check"}'
---

# Patpat Change

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

For clear, bounded, reversible local work without delivery intent, use this skill and its relevant references; when routed from `patpat-loop`, its inline gate and principle index satisfy the start gate without loading the full operating protocol or rereading unchanged principle files. Otherwise read the [operating protocol](../patpat-loop/references/operating-protocol.md) and [execution graph](../patpat-loop/references/execution-graph.md) in full before acting. Escalate on uncertainty, security, auth, billing, secrets, schema/migration, architecture, cross-cutting work, or delivery intent. Do not load the router or reread unchanged instructions already loaded in this session.

Read smallest safe change, preserve safety, and [proof over proxy](../patpat-loop/principles/proof-over-proxy.md). Apply the [bounded change playbook](../patpat-loop/playbooks/bounded-change.md).

For a behavior-preserving rename, move, extraction, inline, or deduplication, apply the [behavior-preserving refactor playbook](../patpat-loop/playbooks/behavior-preserving-refactor.md); switch wide mechanical refactors (high call-site blast radius) to **expand → batched green migrate → contract**. When the user requests test-first work or a cheap deterministic regression target exists, apply [regression first](../patpat-loop/playbooks/regression-first.md).

When regression-first applies, observe fail-before (or an explicit why-not) and report fail-before and pass-after on the same check; do not silently skip. For test-driven behavior changes, use **TDD tracer-bullet seams**: pre-agree seams (1-line catches/misses), iterate vertically (1 seam → 1 red test → 1 minimal green implementation; skip horizontal all-tests-first batching), source expected values from independent literals or specs (include ≥1 negative/boundary expectation before coding so implementation bugs are not mirrored into tests), and prefer SDK-style boundary mocks over generic fetchers. Verify any newly added package/import exists in the repo or lockfile and update all callers when changing a shared interface.

For an explicit visual migration or pixel-equivalence claim, apply the [visual equivalence playbook](../patpat-loop/playbooks/visual-equivalence.md) without weakening its baseline or comparison harness.

Inspect version-control state and nearby contracts before editing (in non-Git workspaces, disclose no Git rollback and snapshot in-scope non-secret target files first). Define Claim, Surface, Action, Expect, and Cleanup. Follow the Minimal Solution Ladder in [bounded change](../patpat-loop/playbooks/bounded-change.md) (be minimal in mechanics, never in callers, tests, safety, or elevated craft/behavioral criteria; mark deliberate bounded shortcuts as `shortcut: <limit>, <when to upgrade>`). Make one coherent repository-native patch. Avoid unrelated cleanup, speculative abstractions, new dependencies, and public interface changes unless the objective requires them.

Do not claim completion from generation, compilation, or tests alone when the changed behavior has an observable surface.

## Proof closure

Define the five-field proof contract before any mutation. Close mutating work with:

- Always: [`patpat-verify`](../patpat-verify/SKILL.md), using authoritative evidence.
- When required: [`patpat-review`](../patpat-review/SKILL.md) for delivery intent, auth/security/billing/secrets, schema/migration, architecture or cross-cutting scope, durable-run LEARN or REPORT, land/merge, or another operating-protocol review gate.

For clear, bounded, reversible local work with none of those review requirements, proceed from verification to REPORT without independent review.
