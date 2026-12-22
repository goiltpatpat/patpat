---
name: patpat-perf
description: Diagnose a resource regression or drive sustained numeric optimization against a comparable baseline.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"LOCAL_MUTATION","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["performance-target-measured"],"verification_cmd":"git status --short"}'
---

# Patpat Performance

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

When invoked directly, read the [operating protocol](../patpat-loop/references/operating-protocol.md) and [execution graph](../patpat-loop/references/execution-graph.md) in full. Do not load the router.

Read [proof over proxy](../patpat-loop/principles/proof-over-proxy.md), explain the number, fix root causes, and smallest safe change. Apply the [performance playbook](../patpat-loop/playbooks/performance.md) and [benchmark checklist](../patpat-loop/references/benchmark-checklist.md).

Measure the reported surface before reading toward a preferred cause. Keep workload, environment, warm-up, sample policy, and units comparable.

## First-Principles Triage (100x Lens)

Before editing on non-trivial performance asks, survey real files, data shapes, and live runtime limits to locate the true dominant bottleneck (Amdahl's Law):

1. **Question necessity first**: explicitly ask whether an entire step, layer, round-trip, serialization pass, or tool choice should be deleted or replaced—without adding resources or weakening correctness, reliability, or maintainability—before micro-tuning inside the current structure.
2. **Evidence + ROI + Minimal-Verify Plan**: for multi-file or structural optimizations (unless the user explicitly authorized immediate edits), deliver a concise plan backed by real `file:line` / measurement evidence, estimated ROI (impact vs blast radius), and the minimal authoritative verification check before mutating.

Locate the dominant cost (delete unnecessary work or optimize/port only the measured hot path rather than churning cold paths), change one causal variable at a time, and preserve correctness and safety invariants. When replacing or porting a hot function, prove differential equivalence against the original implementation by replaying recorded real inputs plus boundary edge cases (empty, `NaN`/infinity, non-ASCII, error paths) before swapping, confirm the speedup clears any FFI/boundary overhead, and keep a clean reversible fallback switch for risky swaps.

When the objective requires sustained improvement toward a numeric target rather than one regression fix, apply the [metric hillclimb playbook](../patpat-loop/playbooks/metric-hillclimb.md) through `patpat-run`.

Report the baseline, post-change result, measurement noise, artifact locations, and remaining tradeoffs. Do not claim improvement from a single incomparable or proxy measurement.

## Proof closure

Close repository mutations through:

- [`patpat-verify`](../patpat-verify/SKILL.md)
- [`patpat-review`](../patpat-review/SKILL.md)
