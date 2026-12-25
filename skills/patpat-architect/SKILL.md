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

Read repository truth, [prompt elevation](../patpat-loop/references/prompt-elevation.md), smallest safe change, preserve safety, subtract before you add, attack the premise, and redesign from first principles. Apply the [architecture change playbook](../patpat-loop/playbooks/architecture-change.md).

## Core Selection Flow

1. **Trace, question necessity & sharpen**: ground the design in live repository evidence—contract, callers, changed behavior, migration/compatibility risk, rollback path, and proof contract. Proactively question whether existing layers, tools, or workflow steps should exist at all (*Question -> Delete -> Simplify -> Redesign*) before adding new abstractions. Run four blind-spot checks: *(1) What would a top domain specialist check here that wasn't asked?* *(2) What is the rawest primary artifact (code, schema, trace, log) rather than a pre-digested summary?* *(3) Which exact method or tool settles this?* *(4) What external oracle—other than agent or user opinion—proves the result right?*
   - **Pre-rewrite ROI triage**: for major redesigns or cross-cutting rewrites (unless immediate execution was authorized), lead with real-file evidence (`file:line`), expected ROI (impact vs blast radius/effort, ranking step deletion above new layers), and the minimal verification check before handing off to implementation.
   - **Code-first vocabulary alignment**: treat live repository types, schemas, contracts, and existing ADRs as the canonical domain vocabulary—never create a parallel glossary file unless the repository already maintains one. When user wording collides with live code or an overloaded term obscures a boundary, surface the collision with its `file:line` or symbol, settle one canonical name before sketching interfaces, and encode it directly into types, schemas, or validators.
   - **Disambiguate & reframe (when vague or lay-worded)**: when a brief could name multiple problems, list 2–3 candidate problem classes (each with its canonical term and concrete distinguishing sign), pick the likeliest with rationale, and proceed. Route purely read-only reframing or vocabulary-mapping requests to `patpat-inspect`.
2. **Resolve facts first, then batch decisions**: separate **Facts** (agent's job—inspect code or dispatch a read-only subagent) from **Decisions** (user's job). Settle every inferable fact first, batch at most 3–5 unresolved decisions in one compact message with recommended defaults worded so `"yes"` accepts (or lock a compact 4-item scope lock: `scope`, `strictness`, `verification`, `delivery`), and proceed once shared understanding is confirmed. When inspecting external or sibling repos, enforce an **External-repo read boundary**: extract patterns only, never copy external secrets or private internals into target artifacts.
3. **Sketch two shapes** (or 2–4 genuinely divergent orthogonal shapes): *minimal interface* (1–3 narrow entry points), *maximum flexibility* (composable primitives), *common-caller ergonomics* (80% happy path), or *ports and adapters* (strict core/I/O seam).
4. **Pick the winner**: choose **one owner per piece of state, one way to do each task, and the least for callers to know**—scored on **Depth** (high capability-to-interface ratio; prefer deep modules over shallow wrappers), **Locality** (co-locate what changes together), and **Seam** quality (testable, swappable boundary).
   - **Stress-test every box**: ask *(a) What happens if it dies?* *(b) What is the simpler alternative?* *(c) How does it actually work under the hood?*
   - **Rolling-upgrade compatibility**: for schema or wire changes, use expand-and-contract so old and new code coexist safely.
   - **Concurrent transaction proof**: for money, inventory, quota, or booking mutations, include at least two overlapping requests against the real store.
   - **Tool-surface pruning**: for agentic or privileged components, expose only the minimum tools needed for each role up front rather than relying on post-hoc denials.
   - **Concurrency ownership**: separate per-actor write targets (files, keys, branches) and merge at read time before reaching for locks; serialize structurally (lock, CAS, or single-writer phase) only when one shared write target is a real invariant.
5. **Slice & route**: prefer **vertical tracer bullets** (thin end-to-end verifiable slices sized to finish in one fresh context window) over horizontal layer-by-layer plans. Route large or contested designs to [`patpat-arena`](../patpat-arena/SKILL.md); keep smaller local changes on the bounded-change path.

**Prototype first:** when an observable experiment can settle a fork (latency, integration, failure mode, ergonomics), run the [prototype playbook](../patpat-loop/playbooks/prototype.md) in an isolated disposable scratch area and recommend from evidence instead of guessing. Escalate to the user only for product preferences, authority boundaries, or irreversible trade-offs.

## Deep Modules & Layering

Prefer deep modules (narrow interface hiding substantial mechanics behind a testable, swappable seam) and keep dependencies pointing inward: **Domain Core** (pure entities, state transitions, invariants — no framework or I/O) ← **Application Services** (use cases, orchestration) ← **Adapters** (CLI, HTTP/API, storage, external providers). Apply two falsifiable seam tests: (1) **The Deletion Test** (*imagine deleting the module; if complexity vanishes, it was a pass-through; if complexity reappears across N callers, it earns its keep*) and (2) **Real-Seam Rule** (*one adapter means a hypothetical seam; two adapters mean a real one*).

## Deliverables & Discovery

- **Persistent artifact**: write designs and trade-offs to a persistent artifact (`docs/designs/` or harness artifact dir); keep chat to the artifact path, executive summary, and open user decisions.
- **Omit volatile file paths and code snippets**: leave out mutable paths and raw code except decision-rich state machines, schemas, or type shapes trimmed to essentials.
- **ADR three-part bar**: gate ADRs strictly on all three criteria—**hard to reverse + surprising without context + real trade-off**. Code is the source of truth for *what* the system does and an ADR records only *why*; omit mutable `Status:` headers that rot. When code moves on from an ADR, write a new ADR naming the dropped approach under *Considered Options* and delete the superseded ADR (Git keeps history); delete any ADR that no longer clears the three-part bar.
- **Enforcement ladder**: for auth, security, billing, or tenant boundaries, prefer **safe primitives ("pit of success") > compile-time witness/lint/test > prose**—encode invariants as unbypassable constructors or guard types so future edits fail to compile rather than relying on tests or prose.
- **Required contents**: include caller usage sketch, core data/type shape, boundary signatures, failure modes, rejected alternatives, proof contract, a compact before/after from [earned representation](../patpat-loop/references/earned-representation.md), and a verification sequence:

```text
1. <step> -> verify: <targeted check or observation>
2. <step> -> verify: <targeted check or observation>
```

If implementation later needs an unplanned parameter, state escape hatch, or compatibility path, stop and revisit the sketch first. Require independent review and explicit approval before auth, billing, permissions, destructive migrations, production infra, or public contract changes. When designing CI, release, or deployment pipelines, align with [CI/CD Pipeline Design](../patpat-ship/references/cicd-design.md).

For open-ended architecture-opportunity scans (only when requested, never as an automatic prelude), run the bounded discovery route in [architecture change](../patpat-loop/playbooks/architecture-change.md), return <=3 source-backed candidates (friction, proposed boundary, test payoff, confidence), and stop for user selection.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
