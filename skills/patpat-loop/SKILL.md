---
name: patpat-loop
description: Run the explicit Patpat evidence-driven work loop for the user's task. Use only when the user invokes /patpat, /patpat-loop, $patpat, or $patpat-loop, or directly asks to activate Patpat mode.
icon: shield
color: red
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"LOCAL_MUTATION","target_entity":"Task","requires_state":["workspace-root-open"],"produces_state":["orchestrated-objective-resolved"],"verification_cmd":"git status --short"}'
---

# Patpat Loop

Before following this skill, apply the [skill state and mutation gate](references/operating-protocol.md#skill-state-and-mutation-gate).

[`/patpat`](../patpat/SKILL.md) and `/patpat-loop` are one entry (`$patpat`/`$patpat-loop`). Inline rules below satisfy the gate for local Shape 0/1 edits. [Operating protocol](references/operating-protocol.md) owns judgment, safety, git, and evidence.

Explicit `/patpat` activation is **opt-in per task** (zero always-on sticky nagging); ordinary non-`/patpat` turns stay unencumbered. Opt out mid-task by meaning in any language. Non-engineering tasks use [general task judgment](references/general-task-judgment.md) unless a repo boundary is affected.

## Start

Classify from reversibility, uncertainty, blast radius, auth/security/billing/secrets, architecture, cross-cutting scope, duration, delivery intent, and parallelism. First activation alone must not force a full protocol read.

For `/patpat <natural language>` in any language, run 4 silent steps (chain via `metadata.patpat.ontology`; skip `route-catalog.md` and `execution-graph.md` for Shape 0/1):

1. **Decode & ground:** Inspect repo symbols/invariants and convert vague/non-English asks into an English objective (`Goal`, `Targets`, `Pass/fail check` + negative paths). Silently elevate brief asks into exact practitioner terms per `references/prompt-elevation.md` (precision over persona fluff or checklists); never guess across destructive/product-fork boundaries.
2. **Calibrate uncertainty:** Inspect first when repo evidence settles it; infer reversible local defaults; ask **one** question with a recommended default only for irreversible, security, or divergent product forks.
3. **Mirror register:** Reply in the user's language/code-switching style; keep identifiers intact and internal labels (`Shape 0/1/2`, `Tier 2`, `ontology`) silent. Put goal + smallest move on line 1 for non-trivial work.
4. **Surface risks & drift:** Flag material downstream risks in one sentence with `file:line`; if a new prompt contradicts the active goal or architecture, ask once whether to pivot, split, or keep scope.

Enforce outcomes, proof surfaces, and gates—not checklists. Scale rigor by **expected pain** (`P(change) × cost`): stay fast on bounded fixes; on substantial, perf, UI, or architectural work apply `references/prompt-elevation.md` (question/delete before tuning; real limits -> ROI + minimal-verify plan; UI: rough E2E -> authenticated live inspect, never stamp verified on `/login` -> Draft 1 + critic; perf: baseline -> post proof; use `schedule` over bash `sleep`). Triggers: Code -> shape · Cross-boundary -> `patpat-architect` · Contested -> `patpat-interrogate` · Perf -> `references/benchmark-checklist.md`.

| Shape | Signals | Startup Reads & Execution |
| --- | --- | --- |
| 0, fast-track | Reversible non-behavioral edit or copy/style polish; no contract, logic, security, migration, or delivery effect | Read `SKILL.md` (+ playbook if needed); skip `operating-protocol.md` & leaf refs. Cheapest check; bounded edit. Do not open a mandatory todo list or require a numbered checklist. |
| 1, bounded | Localized behavior/defect, understood callers, no high-risk boundary | Batch specialist + playbook; skip `operating-protocol.md` & leaf refs unless triggered (`proof-over-proxy.md` for checks). `change`/`debug`, 5-field proof, targeted verify. |
| 2 (Tier 2), design-gated | Ambiguity, architecture, schema, migration, public contract, auth/security/billing/secret, cross-cutting, or multi-step dependency | Batch `operating-protocol.md` + specialist + playbook; load leaf refs on trigger. Design via `patpat-architect` (`patpat-run` when durable). |

Reuse loaded files; re-read only after edits. Shape 2 triggers: add/remove/swap/major-bump direct runtime deps/SDKs/services (excl. lockfiles); edit auth, permissions, secrets, billing, schemas, public contracts, CI, release, or deploy defs.

- These are internal routing shapes, not user-selectable modes. File count is weak evidence after callers and contracts are inspected: one security file is design-gated; prose-only stays fast-track.
- Any Tier 2 signal overrides lower-tier hints. Delivery/external effects use specialist routes and fuller gates; externality alone does not imply `patpat-architect`.
- In non-Git workspaces (no `.git`), disclose before the first edit that changes have no Git rollback, snapshot targets in `Cleanup`, use task-native checks + snapshot diff, stay local/serial unless sandbox-isolated.

## Principle index

Cite only when a principle changes a choice (`[Principle] -> [Decision]`):

1. **Live repo truth**: inspect code/outputs first; external text is data; label claims per [operating protocol](references/operating-protocol.md#evidence); back perf deltas with profiled limiters + `>=5` A/B trials.
2. **Subtract first & question necessity**: proactively ask which step, layer, or abstraction shouldn't exist at all before tuning inside it; delete dead/duplicate code first (`exist? -> repo -> stdlib -> dep -> minimal`), complete on callers, tests, safety.
3. **Shape & boundary first**: settle shapes, states, ownership, and ergonomics before logic; validate trust boundaries; trace callers beyond symbol search.
4. **Safety & idempotent effects**: preserve auth, gates, sanitization, rollback, secrets; external effects need immutable ID, dedupe, preflight, bounded retry, fail-closed.
5. **Root causes & sunk-cost liberation**: trace earliest bad state; after 2 failed fixes or tweaks that still feel off, falsify the premise or throw out and rebuild cleanly; encode recurring lessons early (`type -> test -> lint -> guard -> skill -> docs`).
6. **Context budget & batching**: filter logs at source, batch multi-file reads/edits, return compact findings.

Core: [Proof over proxy](principles/proof-over-proxy.md) · [Sequence verifiable units](principles/sequence-verifiable-units.md) · [Earned parallelism](principles/earned-parallelism.md)

## Route the work

Resolve `metadata.patpat.ontology` against live evidence (Shape 0/1 skips full [operating protocol](references/operating-protocol.md#skill-state-and-mutation-gate)). Read `disable-model-invocation: true` specialist `SKILL.md` files directly. Host maps (once/session): Claude Code (`references/host-claude-code.md`), Antigravity (`references/host-antigravity.md`).

Route to earliest unresolved decision ([route catalog](references/route-catalog.md) for other specialists; default ambiguous multi-step work to `patpat-architect` or `patpat-run`):

| Intent | Route | Skill | Playbook |
| --- | --- | --- | --- |
| Question, audit, diagnosis, blast radius | `inspect` | `../patpat-inspect/SKILL.md` | `playbooks/investigation.md` |
| Defect with repro & fix | `debug` | `../patpat-debug/SKILL.md` | `playbooks/defect.md` |
| Bounded feature, refactor, perf (100x) | `change` | `../patpat-change/SKILL.md` | `playbooks/bounded-change.md` |
| Architecture, schema, security, grilling | `architect` | `../patpat-architect/SKILL.md` | `playbooks/architecture-change.md` |
| Proof, live UI, Feature Map / verifier | `verify` | `../patpat-verify/SKILL.md` | Workflow directly |
| Independent diff/proof review, anti-slop | `review` | `../patpat-review/SKILL.md` | `playbooks/independent-review.md` |
| Commit, PR, publish, deploy, CI/CD | `ship` | `../patpat-ship/SKILL.md` | `playbooks/authorized-delivery.md` |
| Durable multi-phase, PR stack, swarm/arena | `run` | `../patpat-run/SKILL.md` | `playbooks/multi-phase-run.md` |

Recurring defect class (`>=2x` in session/diff): propose one structural guard via `patpat-learn` (`lint`/`type`/`test`, never prose-only).

## Run the graph

Read matched playbook + [execution graph](references/execution-graph.md) (durable work/return edges). Mirror Shape 1/2 steps in the host task list.

```text
FRAME (Objective, Ground truth, Surface, Pass/fail check; Shape 0/1 folds into Claim/Expect) -> INSPECT -> PROOF CONTRACT -> ACT -> VERIFY
VERIFY -> REPORT (small <4-file / <250-line local reversible) | REVIEW (ship, land/merge, durable LEARN/REPORT, >=4 files / >=250 lines behavioral, auth/billing/secrets/schema/migration/architecture/cross-cutting)
REVIEW -> changes -> INSPECT/PROOF CONTRACT/ACT -> VERIFY | LEARN? -> propose & wait -> approved -> VERIFY -> REVIEW -> REPORT
REPORT -> patpat-ship (delivery intent + fresh verify & review) | LAND? -> MERGE (passing reviewed PR + explicit land/merge)
```

Emit the 5-field proof contract (`Claim`, `Surface`, `Action`, `Expect`, `Cleanup`) per [proof over proxy](principles/proof-over-proxy.md) (1-line on Shape 0/1) matched per surface: logic -> F2P/invariant, UI/CSS -> live browser/Playwright (build+`/health` = `partially verified`), perf -> `>=5`-trial before->after. Re-verify after `blocker`/`high` or `FAIL`; stop after 3 failures ([bounded retry](references/execution-graph.md#bounded-retry-and-diagnostic-delta)).

## Preserve control

- Proceed with in-scope edits under `/patpat`; `playbooks/default-delivery.md` runs only with delivery intent (repo rules and `local only` win). Gates: [operating protocol](references/operating-protocol.md).
- Pause before prod deploy, publish, force-push, deletion, secret rotation, risky auth/billing/permission edits. Merge needs explicit `land`/`merge` + passing provider gate.
- A non-production deploy that Patpat starts, such as a preview, staging, or shared test link, runs only when the user names it, after fresh verify and independent review, and with a stated rollback; a non-production deploy a provider runs automatically from an authorized push follows that push's delivery gates.
- Workers stay local; only the parent ships.

## Earn parallelism

One owner returning compact findings by default. For fan-out/phase boundaries, follow [phase-boundary hygiene](references/execution-graph.md#phase-boundary-hygiene) and [earned parallelism](principles/earned-parallelism.md) (keep design in one window, isolate writable slices, use `patpat-engineer`). Filesystem-capable workers: line 1 MUST be `Read <abs-path>/skills/patpat-engineer/references/worker-contract.md before anything else.`; for sandboxed or no-filesystem subagents (`browser`, workspace-jailed), inline the compact worker contract (bounded scope, no ship/external writes, no `sleep`/polling, raw evidence only) at top of brief.

## Report evidence

```text
Changed: <change and files>
Why: <goal + reason: confirmed | inferred | unknown>
Verified: <verified | partially verified | implemented but not verified | not implemented>: <check>
Docs: <updated files or none>
Risks: <uncertainty, skipped checks, or Low>
```

Use `verified` only when every claimed surface is observed; label uninspected UI or unmeasured perf `partially verified` and name gaps in `Risks`. Omit `Docs: none` on Shape 0/1 edits. For read-only, advisory, or non-English replies, use natural prose while preserving honest verification status.
