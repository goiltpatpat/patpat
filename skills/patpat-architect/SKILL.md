---
name: patpat-architect
description: Design repository-native architecture, migrations, and contracts before coding, or run a read-only opportunity scan.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"READ_ONLY","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["architecture-design-settled"],"verification_cmd":"git diff --name-only"}'
---

# Patpat Architect

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

When invoked directly, read the [operating protocol](../patpat-loop/references/operating-protocol.md) in full. Do not load the router.

Read [prompt elevation](../patpat-loop/references/prompt-elevation.md) and apply the [architecture change playbook](../patpat-loop/playbooks/architecture-change.md).

## High-Agency Design Invariants

Think freely and ambitiously from live repository truth; hold these outcomes and boundaries rather than a rigid checklist:

1. **Question necessity & ground in live code:** Trace real callers, contracts, migration risk, and rollback paths first (*Question -> Delete -> Simplify -> Redesign*). Treat live types, schemas, and existing ADRs as canonical vocabulary—never invent a parallel glossary unless the repo maintains one. When inspecting external/sibling repos, extract patterns only (never copy secrets or private internals).
2. **Settle facts yourself, batch user decisions:** Resolve every inferable fact from code before asking. Surface at most 3–5 unresolved product/authority decisions in one batch with recommended defaults worded so `"yes"` accepts. For ambiguous briefs, name the likeliest problem class with rationale and proceed (or run stateless grill mode in `architecture-change.md`).
3. **Compare >=2 concrete shapes & spike empirical forks:** Contrast genuinely divergent designs (e.g., minimal narrow seam vs composable primitives vs ports-and-adapters) on **Depth** (capability-to-interface ratio; pass the Deletion Test), **Locality** (co-locate what changes together), **Blast Radius**, and **Reversibility**. When latency, ergonomics, or integration risk is empirical, run a disposable spike per [prototype](../patpat-loop/playbooks/prototype.md) instead of guessing.
4. **Engineer safety structurally ("pit of success"):** For auth, security, billing, or tenant boundaries, encode invariants in unbypassable types, constructors, linters, or narrow tool surfaces rather than prose. Use expand-and-contract for rolling schema/wire upgrades; prove concurrent money/quota/inventory mutations with overlapping requests against the real store; separate per-actor write targets before reaching for locks.
5. **Slice vertically:** Prefer thin end-to-end **vertical tracer bullets** (completable and verifiable in one fresh window) over horizontal layer-by-layer plans. Align CI/release designs with [CI/CD Pipeline Design](../patpat-ship/references/cicd-design.md).

## Deliverables & Discovery

- Write material designs to a persistent artifact (`docs/designs/` or harness artifact dir), omitting volatile paths/code except essential schemas, state machines, or type shapes. Include boundary signatures, failure modes, rejected alternatives, a compact before/after via [earned representation](../patpat-loop/references/earned-representation.md) when topology is non-trivial, and the verification sequence (`1. <step> -> verify: <check>`). Keep chat to the artifact link, executive summary, and open decisions.
- **ADR three-part bar:** Record an ADR only when **hard to reverse + surprising without context + real trade-off**. Code owns *what*; the ADR owns *why* (no rotting `Status:` headers; delete superseded ADRs when a newer ADR replaces them).
- **Requested opportunity scan (opt-in only):** Follow `architecture-change.md` to return `<=3` source-backed deep-module candidates (with optional HTML/SVG topology via `patpat-repository-diagram`) and stop for user selection.
- Require independent review and explicit approval before auth, billing, permissions, destructive migrations, production infra, or public contract changes.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
