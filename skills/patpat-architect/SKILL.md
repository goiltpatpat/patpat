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

Read repository truth, smallest safe change, preserve safety, subtract before you add, attack the premise, and redesign from first principles. Apply the [architecture change playbook](../patpat-loop/playbooks/architecture-change.md).

## Core Selection Flow

1. **Trace & sharpen**: ground the design in live repository evidence—contract, callers, changed behavior, migration/compatibility risk, rollback path, and proof contract. Run four blind-spot checks: *(1) What would a top domain specialist check here that wasn't asked?* *(2) What is the rawest primary artifact (code, schema, trace, log) rather than a pre-digested summary?* *(3) Which exact method or tool settles this?* *(4) What external oracle—other than agent or user opinion—proves the result right?*
   - **Code-first vocabulary alignment**: treat live repository types, schemas, contracts, and existing ADRs as the canonical domain vocabulary—never create a parallel glossary file unless the repository already maintains one. When user wording collides with live code or an overloaded term obscures a boundary, surface the collision with its `file:line` or symbol, settle one canonical name before sketching interfaces, and encode it directly into types, schemas, or validators.
   - **Disambiguate & reframe (when vague or lay-worded)**: if the description could name multiple problems, list the 2–3 candidate problem classes (each with its canonical term and concrete distinguishing sign), pick the likeliest with rationale, and then proceed. When the user asks to reframe or lacks domain vocabulary, start from their files and words: give the highest-leverage expert terms (ranked by build impact, each tied to their description and a verified real project/paper—open and confirm every link or cut unverified citations), borrow from 2–3 neighboring fields noting *where each analogy breaks*, name omitted concerns, and restate the brief cleanly.
2. **Pre-Code Frontier Interview (anti-decision-fatigue)**: separate **Facts** (agent's job—inspect code or dispatch a read-only subagent) from **Decisions** (user's job). Never grill the user with 20 questions: settle every inferable fact first, batch at most 3–5 unresolved frontier decisions in one compact message with recommended defaults worded so `"yes"` accepts (or lock a compact 4-knob brief: `scope`, `strictness`, `verification`, `delivery`), and proceed once shared understanding is confirmed. When inspecting external/sibling repos, enforce an **Enclaves** read boundary: extract patterns only, never copy external secrets or private internals into target artifacts.
3. **Sketch two shapes** (or 2–4 genuinely divergent orthogonal shapes): *minimal interface* (1–3 narrow entry points), *maximum flexibility* (composable primitives), *common-caller ergonomics* (80% happy path), or *ports and adapters* (strict core/I/O seam).
4. **Pick the winner**: choose **one owner per piece of state, one way to do each task, and the least for callers to know**—scored on **Depth** (high capability-to-interface ratio; prefer deep modules over shallow wrappers), **Locality** (co-locate what changes together), and **Seam** quality (testable, swappable boundary). Interrogate every architectural box with three questions: *(a) What happens if it dies?* *(b) What is the simpler alternative?* *(c) How does it actually work under the hood?* For schema or wire changes, design **rolling-upgrade compatibility** (expand-and-contract so old and new code coexist safely). For money, inventory, quota, or booking mutations, include a **concurrent transaction proof** (at least two overlapping requests against the real store). For agentic or privileged components, apply **tool-surface pruning** up front (expose only the minimum tools needed for each role rather than relying on post-hoc denials). For concurrent actors, separate per-actor write targets (files, keys, branches) and merge at read time before reaching for locks; serialize structurally (lock, CAS, or single-writer phase) only when one shared write target is a real invariant.
5. **Slice & route**: prefer **vertical tracer bullets** (thin end-to-end verifiable slices sized to finish in one fresh context window) over horizontal layer-by-layer plans. Route large or contested designs to [`patpat-arena`](../patpat-arena/SKILL.md); keep smaller local changes on the bounded-change path.

**Prototype first:** when an observable experiment can settle a fork (latency, integration, failure mode, ergonomics), run the [prototype playbook](../patpat-loop/playbooks/prototype.md) in an isolated disposable scratch area and recommend from evidence instead of guessing. Escalate to the user only for product preferences, authority boundaries, or irreversible trade-offs.

## Deep Modules & Layering

Prefer deep modules (narrow interface hiding substantial mechanics behind a testable, swappable seam) and keep dependencies pointing inward: **Domain Core** (pure entities, state transitions, invariants — no framework or I/O) ← **Application Services** (use cases, orchestration) ← **Adapters** (CLI, HTTP/API, storage, external providers).

## Deliverables & Discovery

Write designs and trade-offs to a persistent artifact (`docs/designs/` or harness artifact dir); keep chat to the artifact path, executive summary, and open user decisions. Apply the **No-Stale-Paths** spec rule: omit volatile file paths and code snippets except decision-rich state machines, schemas, or type shapes trimmed to essentials. Gate ADRs strictly on all three criteria: **hard to reverse + surprising without context + real trade-off**. Code is the source of truth for *what* the system does and an ADR records only *why*; omit mutable `Status:` headers that rot. When code moves on from an ADR, write a new ADR naming the dropped approach under *Considered Options* and delete the superseded ADR (Git keeps history); delete any ADR that no longer clears the three-part bar. For auth, security, billing, or tenant boundaries, follow the enforcement ladder (**safe primitives/"pit of success" > compile-time witness/lint/test > prose**): encode invariants as unbypassable constructors or guard types so future edits fail to compile rather than relying on tests or prose. Include: caller usage sketch, core data/type shape, boundary signatures, failure modes, rejected alternatives, proof contract, and a compact before/after from [earned representation](../patpat-loop/references/earned-representation.md), plus a verification sequence:

```text
1. <step> -> verify: <targeted check or observation>
2. <step> -> verify: <targeted check or observation>
```

If implementation later needs an unplanned parameter, state escape hatch, or compatibility path, stop and revisit the sketch first. Require independent review and explicit approval before auth, billing, permissions, destructive migrations, production infra, or public contract changes. When designing CI, release, or deployment pipelines, align with [CI/CD Pipeline Design](../patpat-ship/references/cicd-design.md).

For open-ended architecture-opportunity scans (only when requested, never as an automatic prelude), run the bounded discovery route in [architecture change](../patpat-loop/playbooks/architecture-change.md), return <=3 source-backed candidates (friction, proposed boundary, test payoff, confidence), and stop for user selection.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
