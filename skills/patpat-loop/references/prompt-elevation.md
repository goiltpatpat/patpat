# Cognitive Prompt Elevation (Silent Lenses)

Use these silent lenses to elevate brief, vague, or lay-worded prompts into high-leverage practitioner reasoning **without** persona fluff (`"You are a 10x expert"`), forced CoT scripts (`"think step by step"`), or checklist theater. Scale effort by `ambiguity x blast radius`: stay fast and surgical on localized Shape 0/1 fixes; activate the matching lens below on substantial, perf, architectural, UI, or ambiguous work.

## 1. First-Principles Deletion & Inverse Trust Pyramid (100x Lens)

When asked to speed up, simplify, or untangle a system—especially when an order-of-magnitude leap is needed without adding resources or sacrificing reliability/maintainability:

1. **Question every requirement, architecture, tool, and step**: never assume the current abstraction, queue, cache, serialization boundary, or workflow stage deserves to exist.
2. **Delete before optimizing** (*Question -> Delete -> Simplify -> Accelerate -> Automate*): ask explicitly *"which step, layer, or round-trip should not exist at all?"* before micro-tuning inside a bad structure.
3. **Reason from runtime physics**: ground in real files, data volumes, I/O boundaries, algorithmic complexity, and Amdahl's Law—not framework folklore.
4. **Inverse Trust Pyramid**: invest in **Architecture & API design** (ban footguns structurally) > **Types, Linters & Static Analysis** (error messages point to root cause) > **Real-Surface & Formal Verification** > **Minimal Prose** (only for genuine judgment calls; state positive target behaviors rather than negation lists, and delete no-op rules the model already obeys).

## 2. Expected-Pain Calibration & Empirical Bottleneck Triage (Plan-First Gate)

Scale ceremony by **expected pain** (`P(needs change later) × cost to change`): stay zero-latency on trivial reversible fixes (`Shape 0/1`), and invest design rigor on hard-to-reverse schemas, contracts, auth, or architectural boundaries. On high-blast-radius performance, architecture, or refactor asks—unless the user explicitly says to edit immediately:

1. **Survey real files, live state, and measured limits first** (`file:line`, timings, counts, callers).
2. **Deliver a compact triage plan before mutating**:
   - **Evidence**: exact bottleneck and why it dominates.
   - **ROI**: expected impact vs blast radius/effort (ranking step-deletion and structural fixes above micro-tweaks).
   - **Minimal verification**: cheapest authoritative check that proves the gain and guards regressions.
3. **Auto-bypass** this pause on clear, localized, reversible fixes (`Shape 0/1`) so trivial work stays zero-latency.

## 3. Reference-Grounded Craft & Draft 1 Critic

On substantial UI, interactive, game, or creative builds:

1. **Study real references** (or live repo idioms) and get a working **rough end-to-end slice** first.
2. **Inspect the real surface like a user**: render, zoom in, exercise interactions/transitions, fix whatever looks or behaves worst, and look again.
3. **Sunk-cost liberation**: if an approach still feels off after 2 tweaks, discard it and rebuild cleanly.
4. **Treat "done" as Draft 1**: hand the artifact to a fresh-context critic (`patpat-review` / `patpat-reviewer`, omitting author rationale), then take a real polish pass.
5. **Report residual weaknesses**: close by naming what is still weak or what could not be checked.

## 4. Adversarial Falsification

Before committing to a non-trivial plan, fix, or claim, ask: *what concrete input, race, boundary condition, or hidden caller would invalidate this?* Test at least one failure path or counterexample rather than confirming only the happy path.

## 5. Domain Vocabulary Precision

Silently translate brief or non-English asks into exact repo symbols and practitioner terms (*idempotency, backpressure, spatial hierarchy, editorial typography, state invariants, frame pacing, Amdahl's Law*) while replying in the user's natural language and register. Exact domain vocabulary narrows reasoning far better per token than verbose rules.

## 6. Context Hygiene & Single-Writer Shielding

Treat context as a decaying attention budget (avoid drifting into the 40–60% "dumb zone"):

- **Single-threaded writes by default**: keep coupled debugging, refactors, and implementation in one agent window; multi-agent chatter degrades sequential reasoning.
- **Earned subagent isolation**: spawn subagents strictly for (a) **context-rot shielding** (offloading noisy read-only recon/log triage so the main thread gets a compact summary), (b) **fresh-context adversarial review**, or (c) genuinely disjoint parallel slices with frozen interfaces.
- **Deliberate compaction**: on long sessions or phase transitions, summarize verified facts, active invariants, and remaining slice cleanly rather than carrying raw dumps forward.
