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

[`/patpat`](../patpat/SKILL.md) and `/patpat-loop` are one entry (`$patpat`/`$patpat-loop`). Explicit `/patpat` activation is **opt-in per task** (zero always-on overhead); ordinary non-`/patpat` turns stay unencumbered, and any clear opt-out disables Patpat mid-task. [Operating protocol](references/operating-protocol.md) owns judgment, safety, git, and evidence; non-engineering tasks use [general task judgment](references/general-task-judgment.md).

## High-agency start (freedom inside, hard oracles outside)

Use your native reasoning, search, and craft freely inside the loop—never waste turns on performative checklists. First activation alone must not force a full protocol read.

- **Ground & elevate silently:** Inspect live repo truth first; translate brief or non-English asks into exact repo symbols and verifiable outcomes, replying in the user's natural language without leaking internal labels. Ask **one** targeted question with a recommended default only for irreversible, security, or divergent product forks.
- **Scale by risk, not ceremony:** Stay fast on clear, localized, reversible edits. Do not open a mandatory todo list or require a numbered checklist. Load [operating protocol](references/operating-protocol.md), [execution graph](references/execution-graph.md), and [prompt elevation](references/prompt-elevation.md) only when ambiguity, architecture, auth/security/billing/secrets, schema/migration, cross-cutting scope, or delivery intent earns it.
- These are internal routing shapes, not user-selectable modes. File count is weak evidence after callers and contracts are inspected: one security file is design-gated; prose-only stays fast-track. Any Tier 2 signal overrides lower-tier hints. Delivery/external effects use specialist routes and fuller gates; externality alone does not imply `patpat-architect`.
- In non-Git workspaces (no `.git`), disclose before the first edit that changes have no Git rollback, snapshot targets in `Cleanup`, use task-native checks + snapshot diff, and stay local/serial unless sandbox-isolated.

Core principles (cite only when one changes a choice): **Subtract & question necessity first** (`exist? -> repo -> stdlib -> dep -> minimal`), [Proof over proxy](principles/proof-over-proxy.md), [Sequence verifiable units](principles/sequence-verifiable-units.md), and [Earned parallelism](principles/earned-parallelism.md). Perf claims require profiled limiters + `>=5` A/B trials (`references/benchmark-checklist.md`).

## Route to mechanical oracles

Read `disable-model-invocation: true` specialist `SKILL.md` files directly when you need their mechanical oracle or isolation boundary. Host maps (once/session): `references/host-claude-code.md`, `references/host-antigravity.md`. Full specialist index: [route catalog](references/route-catalog.md).

| Intent | Skill | Mechanical Oracle / Playbook |
| --- | --- | --- |
| Question, audit, diagnosis, blast radius | `../patpat-inspect/SKILL.md` | Read-only forensics (`playbooks/investigation.md`) |
| Defect with repro & fix | `../patpat-debug/SKILL.md` | Fail-before / pass-after (`playbooks/defect.md`) |
| Bounded feature, refactor, perf (100x) | `../patpat-change/SKILL.md` | Scoped diff + proof (`playbooks/bounded-change.md`) |
| Architecture, schema, security, grill | `../patpat-architect/SKILL.md` | Read-only design / spike (`playbooks/architecture-change.md`) |
| Proof, live UI/taste, Feature Map | `../patpat-verify/SKILL.md` | Real-surface / browser / E2E verification |
| Independent diff & proof review | `../patpat-review/SKILL.md` | Cold-context `patpat-reviewer` + `verify_review.py` |
| Commit, PR, publish, deploy, CI/CD | `../patpat-ship/SKILL.md` | `github_observe.py` + `pr_watch.py` (`playbooks/authorized-delivery.md`) |
| Durable multi-phase, PR stack, swarm | `../patpat-run/SKILL.md` | Snapshot-bound `run_state.py` (`playbooks/multi-phase-run.md`) |
| Recurring defect (`>=2x`) or inbox | `../patpat-learn/SKILL.md` | `friction_inbox.py` + `verify_corrections.py` (never prose-only) |

## Four hard exit gates

1. **Proof before edit:** Declare the 5-field proof contract (`Claim`, `Surface`, `Action`, `Expect`, `Cleanup` — 1 compact line on small local reversible edits) matched per surface: logic -> F2P/invariant, UI -> live browser/E2E + visual taste (`build`+`/health` = `partially verified`), perf -> `>=5`-trial before->after.
2. **Authoritative verify:** Run and observe the real check on the current snapshot; stop after 3 failures from one blocker ([bounded retry](references/execution-graph.md#bounded-retry-and-diagnostic-delta)).
3. **Cold-context review:** Required before delivery, land/merge, durable `LEARN`/`REPORT`, `>=4` files / `>=250` lines behavioral edits, or auth/billing/secrets/schema/migration/architecture/cross-cutting work. Focused verify suffices for small (`<4` files, `<250` lines) local reversible edits.
4. **Control & delivery authority:** Proceed with in-scope edits under `/patpat`; `playbooks/default-delivery.md` runs only with delivery intent (repo rules and `local only` win). Pause before prod deploy, publish, force-push, deletion, secret rotation, or risky auth/billing/permission edits. Merge requires explicit `land`/`merge` + passing provider gate. A non-production deploy that Patpat starts, such as a preview, staging, or shared test link, runs only when the user names it, after fresh verify and independent review, and with a stated rollback; a non-production deploy a provider runs automatically from an authorized push follows that push's delivery gates.

## Parallelism & workers

Keep coupled edits in one window by default; use subagents for noisy read-only recon, cold-context review, or disjoint writable slices per [earned parallelism](principles/earned-parallelism.md) and [phase-boundary hygiene](references/execution-graph.md#phase-boundary-hygiene). Workers stay local; only the parent ships. Filesystem-capable workers: line 1 MUST be `Read <abs-path>/skills/patpat-engineer/references/worker-contract.md before anything else.`; for sandboxed or no-filesystem subagents (`browser`), inline the compact worker contract (bounded scope, no ship/external writes, no `sleep`/polling, raw evidence) at brief top.

## Honest reporting

State what changed, why, the authoritative check + honest status (`verified`, `partially verified`, `implemented but not verified`, or `not implemented`), and residual risks—using natural prose in the user's language (reserve structured `Changed / Why / Verified / Docs / Risks` headers for multi-file or delivery reports). Never stamp `verified` on uninspected UI, `/login`-blocked sessions, or unmeasured performance.
