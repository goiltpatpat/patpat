# Patpat

<img align="right" height="210" alt="Patpat mascot" src="assets/mascot.png">

[![Validate](https://github.com/goiltpatpat/patpat/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/goiltpatpat/patpat/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f6f5f.svg)](LICENSE)

[English](README.md) · [ภาษาไทย](README.th.md)

**A little more proof. A lot less guesswork.**

Patpat is a set of evidence-driven skills that sharpens the agent you already use. It does not wrap, replace, or run your agent, and it does not take over your process: the host stays the runtime, you stay in control, and each skill is a plain Markdown entry point you can read and adapt, some with small deterministic scripts. On hosts whose session hook the [capability map](docs/guide/capability-map.md#sticky-mode-hook-status) records (host-verified on Antigravity; partially verified on Codex and Claude Code), an optional hook keeps Patpat on for later turns until you type `disable patpat` or the session state expires after 30 days; it adds context and grants no authority. It gives an agent the judgment of a careful senior engineer: understand the real problem, choose the right depth of work, make a focused change, prove the result on the surface that matters, and say plainly what is still unverified. It covers code and repository work, other deliverables such as documents and analyses, and mixed work, and it runs on Codex, Claude Code, Grok CLI, Antigravity, Cursor, and other Agent Skills hosts.

The mascot is friendly. The questions are quite persistent.

- **Understand before changing.** Inspect the real workspace, find the contract that matters, and protect work already in progress.
- **Make evidence part of the work.** Decide what would demonstrate success before acting, exercise the authoritative surface, and separate verified from assumed.
- **Keep people in control.** Scale the workflow to the risk, and never turn a capability into permission.

[Guide](docs/guide/README.md) · [Install and update](docs/guide/installing.md) · [Capability map](docs/guide/capability-map.md) · [Glossary](docs/guide/glossary.md) · [Releases](https://github.com/goiltpatpat/patpat/releases) · [Security](https://github.com/goiltpatpat/patpat/security/policy)

<br clear="all">

## What Patpat is made of

```text
Protocol -> Playbooks -> Skills -> Evidence -> Host Adapters
```

| Layer | What it gives the agent |
| --- | --- |
| [Operating protocol](skills/patpat-loop/references/operating-protocol.md) | One spine of judgment, safety, authority, and evidence rules that every route follows. |
| [Playbooks](skills/patpat-loop/references/route-catalog.md) | Decision paths for specific situations: a defect, a migration, a PR handoff, a performance regression, a session takeover. |
| [Skills](#choose-a-skill) | 30 focused entry points, from read-only inspection to checked statecharts and delivery. |
| Evidence | Deterministic tools the agent can trust over its own summary: a durable-run state machine, plan/program/CI/automation validators (`verify_plan.py`, `verify_cicd.py`, `verify_automation.py`), Floor Guard v2 AST checks (`unslop_ast_check.py`), assignment fencing, TLA+/TLC and Lean 4 formal checks, and exact-head receipt-bound reports. |
| Host adapters | Thin packaging for each host. They never redefine behavior or grant authority. |

Each layer may narrow the one before it. No layer may weaken a safety gate.

## Quick start

Requires Python 3.11 or newer. Install, start a **new** session, and confirm the agent can see Patpat; a package listing alone does not prove discovery.

| Host | Install | Invoke |
| --- | --- | --- |
| Codex | `codex plugin marketplace add goiltpatpat/patpat` then `codex plugin add patpat@patpat` | `$patpat` |
| Claude Code | `claude plugin marketplace add goiltpatpat/patpat` then `claude plugin install patpat@patpat` | `/patpat:patpat` |
| Grok CLI | `grok plugin install goiltpatpat/patpat --trust` | `/patpat` |
| Antigravity | From a [clean clone](docs/guide/installing.md#antigravity): `agy plugin validate <clone>` then `agy plugin install <clone>` | `/patpat` or host UI |
| Cursor | Customize → From GitHub Repository → `goiltpatpat/patpat` | `/patpat` |
| Other Agent Skills hosts | `python3 scripts/install_skills.py --target <proven skills dir> --dry-run`, then without `--dry-run` | `Use patpat to ...` |

Fresh-session invocation on Claude Code and Cursor, and Cursor's live import, are not yet verified by this project. The [installation guide](docs/guide/installing.md) covers local trees, portable packages, updates, removal, and per-host hook behavior. Agents installing Patpat follow [`AGENTS.md`](AGENTS.md).

Then give it a concrete task:

```text
$patpat reproduce this timeout, fix the cause, and verify the result. local only
$patpat explain where this request is validated and what could bypass it
$patpat plan the migration, identify the risks, and tell me what evidence we need
$patpat can our checkout charge a customer twice? show me the path
```

## Getting the best results

Patpat does not make an agent smarter in the abstract: it turns an agent's capability into work you can verify and trust.

```text
Typical agent:  "Fixed it! Tests pass."
With Patpat:    "Confirmed root cause in auth.ts:42. Verified on live checkout at 390px. Risk: staging cache TTL untested."
```

Use it at the depth your task actually needs:

### Match the workflow to your level and task

| Audience / Task | Start with | What you get |
| --- | --- | --- |
| **Everyday & non-code tasks** (docs, research, analysis, planning) | `/patpat` (or `$patpat`) + plain outcome + `plan first` | Structured framing, source-checked claims (`confirmed` / `inferred` / `unknown`), and zero Git ceremony via [general task judgment](skills/patpat-loop/references/general-task-judgment.md). |
| **Daily engineering** (bugs, features, refactors, UI/API work) | `patpat-inspect` for read-only questions; `/patpat` + verification surface + `local only` for edits | Root-cause proof before patching, minimal scoped diffs, and evidence on the real app or test surface. |
| **Staff / Principal & high-risk systems** (migrations, auth, concurrency, multi-layer builds) | `/patpat` + `patpat-architect` / `patpat-statechart` / `patpat-run` / `patpat-review` | Formal invariants (TLA+/TLC & Lean 4), Floor Guard v2 & CI/automation gates, durable Git-backed checkpoints, independent two-axis review, and explicit blast-radius control. |

### Five practical habits

- **Match depth to the task (Proportionality):** For simple questions, audits, or exploration, call [`patpat-inspect`](skills/patpat-inspect/SKILL.md) directly to stay read-only. Reserve the full `/patpat` loop for changes that need root-cause proof and verification, and let Patpat fast-track small, reversible edits automatically without heavy ceremony.
- **Name the authoritative proof surface upfront:** Tell the agent what real surface settles the claim (for example, live browser behavior, integration tests, or an HTTP contract check), not just "make sure it builds."
- **Steer with safety modifiers:** Keep work off remotes with `local only`, gate edits with `plan first`, or turn Patpat off with `disable /patpat`.
- **Direct-call specialists when you know the artifact:** Jump straight to [`patpat-repository-diagram`](skills/patpat-repository-diagram/SKILL.md) for architecture maps, [`patpat-statechart`](skills/patpat-statechart/SKILL.md) to model-check race conditions, [`patpat-review`](skills/patpat-review/SKILL.md) for skeptical review, or [`patpat-unslop`](skills/patpat-unslop/SKILL.md) to strip filler from docs and diffs.
- **Isolate parallel writes:** Concurrent writers require separate Git worktrees or host-enforced sandboxes. Disjoint file paths in one shared workspace are not isolation; when isolation is unavailable, keep read-only investigation parallel if needed and run writes serially.

## Using Patpat on Antigravity

Where your **Google Antigravity** setup exposes slash commands, browser tools, and multi-agent swarms, Patpat pairs with them cleanly. Use `/patpat` when exposed as a slash command, or invoke it from the host UI (see [Antigravity invocation](docs/guide/installing.md#invocation)).

### The `/swarm + /patpat` combo

A swarm without guardrails is five fast chefs sharing one cutting board. Pairing `/swarm` with `/patpat` gives each writer an isolated station, a proof contract, and an independent critic before anything ships:

- **`/swarm`** splits work across parallel specialists (UI, backend, security, verification), which otherwise risks colliding edits and unverified "looks done" summaries.
- **`/patpat`** adds structural discipline: Phase 1 read-only inspection before edits, isolated worktrees or host sandboxes (falling back to serial writes if isolation is missing), a 5-field proof contract per slice, and an independent verification gate before reporting done.

| Task shape | Recommended setup | Why |
| --- | --- | --- |
| **Multi-layer or high-stakes work** (UI + Backend + Security + Data, large refactors, live checks) | **`/swarm` + `/patpat`** (with isolated worktrees or sandboxes) | Parallel specialists divide independent slices while Patpat's proof contract and independent review gate the integrated result. |
| **Small fixes, single-file edits, or quick Q&A** | **Single-agent `/patpat`** (or `patpat-inspect`) | Swarm multiplies quota by worker count; staying single-agent is simpler, cheaper, and keeps context tight. |

### Common Antigravity pairings

Use these host-provided workflows where available in your Antigravity build:

| Pairing | Best used for |
| --- | --- |
| `/swarm` + `/patpat` | Cross-stack changes and multi-perspective audits (design, security, verification) with isolated worktrees or sandboxes. |
| `/plan` + `/patpat` | Settling ambiguous requirements, schemas, or tradeoffs before editing a single file. |
| `/browser` + `/patpat` | Enforcing **Proof over Proxy**: checking live pixels, layout, contrast, and interactive flows in a real browser instead of relying on unit tests alone. |
| `/goal` + `/patpat` | Long-running or overnight multi-phase work (`patpat-run`) that checkpoints progress and stops at merge-ready. |
| `/compact` + `/patpat` | Keeping long sessions lean; `patpat-run` flushes durable state and receipts to disk before compaction so evidence survives `/compact` or restarts. |

### Practical Antigravity tips

- **Brief swarm workers leanly:** Let the coordinator hold the overall protocol and give each worker only its owned slice, invariants, and 5-field proof contract instead of having every worker reload every reference file.
- **Use the bundled `patpat-reviewer` subagent:** Antigravity loads Patpat's read-only reviewer adapter ([`agents/patpat-reviewer.md`](agents/patpat-reviewer.md)) so you can challenge diffs and proof receipts in a fresh context without mutating the workspace.
- **Know the hook boundary:** Root `hooks.json` registers both `PreToolUse` safety guard and `PreInvocation` sticky mode on Antigravity (requires `python3` on `PATH`; see [sticky-mode hook status](docs/guide/capability-map.md#sticky-mode-hook-status)). Re-invoke `/patpat` in a fresh session or if `python3` is unavailable.

### Starter prompts for Antigravity

```text
/patpat inspect how auth tokens are refreshed and list every bypass path. local only
/browser /patpat fix the mobile checkout overflow and verify the rendered layout at 390px and 1280px. local only
/swarm /patpat run Phase 1 read-only audit across UI, API contracts, and security, isolate writable slices in separate worktrees or sandboxes, implement fixes, and prove every change on the live app. local only
```

## How it works

```text
FRAME -> INSPECT -> PROOF CONTRACT -> ACT -> VERIFY
VERIFY -> REPORT when local, reversible, and not shipping
VERIFY -> REVIEW before delivery, high-risk work, or durable-run LEARN | REPORT
REVIEW -> LEARN? -> propose and wait for approval -> approved edit -> VERIFY -> REVIEW -> REPORT
```

- **The right depth, chosen for you.** A typo gets a quick check. Auth, billing, migrations, and cross-cutting work get design and independent review first. Patpat reads the risk signals; there are no modes to pick.
- **Proof before edits.** The agent names the claim, the surface that proves it, the action, the expected observation, and the cleanup before it changes anything. A build supports a claim; it does not prove user-visible behavior. Green is a signal, not an alibi.
- **Failures change the plan.** Failed evidence is classified as an implementation defect, a verifier defect, or an environment blocker, and the run returns to the earliest invalid step. Three identical failures stop the run and name the evidence needed to continue.
- **Honest reports.** Every material claim is labeled `confirmed`, `inferred`, or `unknown`, and every outcome is `verified`, `partially verified`, `implemented but not verified`, or `not implemented`.
- **Beyond code.** For documents, analyses, and other deliverables, Patpat applies the same judgment through [general task guidance](skills/patpat-loop/references/general-task-judgment.md) without Git ceremony.

**Your words control delivery.** Activation authorizes the loop, proof, and verification. Commit-and-PR needs delivery intent; overnight or "don't stop" means verify, review, open a PR, and stop merge-ready. Merge needs the words land or merge. `local only` keeps work local, and `disable /patpat` turns Patpat off.

## Choose a skill

`/patpat` routes the task for you. Call a skill directly when the task is already that operation. Only `patpat-inspect` loads from a plain-language request on every host; on Claude Code and Cursor the Patpat entry (`patpat`, `patpat-loop`) also does. Call the others by name, for example `/patpat:patpat-debug` on Claude Code, `/patpat-debug` on Cursor, or `$patpat-debug` on Codex:

| Task | Skill |
| --- | --- |
| Explain how or why code works, without editing | [`patpat-inspect`](skills/patpat-inspect/SKILL.md) |
| Fix a reproducible bug from its root cause | [`patpat-debug`](skills/patpat-debug/SKILL.md) |
| Make one bounded feature or refactor | [`patpat-change`](skills/patpat-change/SKILL.md) |
| Settle a design, contract, or migration first | [`patpat-architect`](skills/patpat-architect/SKILL.md) |
| Prove a claim on the real app or artifact | [`patpat-verify`](skills/patpat-verify/SKILL.md) |
| Get an independent, skeptical review | [`patpat-review`](skills/patpat-review/SKILL.md) |
| Draw an architecture, workflow, or lifecycle diagram | [`patpat-repository-diagram`](skills/patpat-repository-diagram/SKILL.md) |
| Check whether a flow can get stuck or break a rule (TLA+/TLC) or audit a Lean 4 proof graph | [`patpat-statechart`](skills/patpat-statechart/SKILL.md) |
| Drive or resume long multi-phase work | [`patpat-run`](skills/patpat-run/SKILL.md) |
| Commit and open a PR after verified work | [`patpat-ship`](skills/patpat-ship/SKILL.md) |

The diagram and statechart skills work as a pair: a lifecycle diagram can seed a statechart with the same labels, and a broken rule returns to the diagram as a guided story that marks where the flow goes wrong.

<details>
<summary>All 30 skills (by workflow phase and invocation)</summary>

Skills stay flat under [`skills/`](skills/) for host discovery. Every row below lists both its **workflow phase** and **invocation policy** (`Model-invoked` can load from plain-language prompts on supported hosts; `Explicit-only` sets `disable-model-invocation: true` and must be called by name).

#### Entry

| Skill | Invocation | Purpose |
| --- | --- | --- |
| [`patpat`](skills/patpat/SKILL.md) | Model-invoked (explicit entry) | Slash alias for the Patpat loop. |
| [`patpat-loop`](skills/patpat-loop/SKILL.md) | Model-invoked (explicit entry) | Run the full evidence-driven engineering loop. |

#### Inspect & Plan

| Skill | Invocation | Purpose |
| --- | --- | --- |
| [`patpat-inspect`](skills/patpat-inspect/SKILL.md) | Model-invoked | Explain, audit, or diagnose repository behavior without editing. |
| [`00-workspace-mapper`](skills/00-workspace-mapper/SKILL.md) | Explicit-only | Write or refresh a compact workspace index at `.patpat/context-graph.json`. |
| [`patpat-impact`](skills/patpat-impact/SKILL.md) | Explicit-only | Trace and prove downstream blast radius and contract impact without editing. |
| [`patpat-plan`](skills/patpat-plan/SKILL.md) | Explicit-only | Sequence falsifiable multi-phase work without implementing it. |
| [`patpat-architect`](skills/patpat-architect/SKILL.md) | Explicit-only | Settle architecture, migrations, and contracts before coding, or run an opportunity scan. |
| [`patpat-interrogate`](skills/patpat-interrogate/SKILL.md) | Explicit-only | Challenge architecture, designs, and changes from adversarial perspectives without editing. |

#### Build & Debug

| Skill | Invocation | Purpose |
| --- | --- | --- |
| [`patpat-change`](skills/patpat-change/SKILL.md) | Explicit-only | Implement one bounded feature, localized refactor, or known-cause fix with proof. |
| [`patpat-debug`](skills/patpat-debug/SKILL.md) | Explicit-only | Reproduce a defect, prove its root cause, and fix it with runtime evidence. |
| [`patpat-perf`](skills/patpat-perf/SKILL.md) | Explicit-only | Diagnose a resource regression or drive sustained numeric optimization against a baseline. |
| [`patpat-game-builder`](skills/patpat-game-builder/SKILL.md) | Explicit-only | Build a playable game slice and verify rules and a real playthrough. |
| [`patpat-run`](skills/patpat-run/SKILL.md) | Explicit-only | Drive, checkpoint, resume, or take over multi-phase work via a deterministic state machine. |
| [`patpat-engineer`](skills/patpat-engineer/SKILL.md) | Explicit-only | Execute one delegated implementation slice for a named integration owner. |
| [`patpat-arena`](skills/patpat-arena/SKILL.md) | Explicit-only | Compete isolated attempts at one brief and verify one synthesized result. |
| [`patpat-swarm`](skills/patpat-swarm/SKILL.md) | Explicit-only | Fan out isolated workers across slices or races and return one aggregated report. |

#### Verify & Review

| Skill | Invocation | Purpose |
| --- | --- | --- |
| [`patpat-verify`](skills/patpat-verify/SKILL.md) | Explicit-only | Prove a claim against its authoritative artifact or real user surface. |
| [`patpat-verifier`](skills/patpat-verifier/SKILL.md) | Explicit-only | Create or maintain a project-local verifier for real-system behavior. |
| [`patpat-formal-verify`](skills/patpat-formal-verify/SKILL.md) | Explicit-only | Create or maintain a project-local formal verification suite for costly invariants. |
| [`patpat-review`](skills/patpat-review/SKILL.md) | Explicit-only | Independently challenge an implementation, diff, and its evidence without editing. |
| [`patpat-unslop`](skills/patpat-unslop/SKILL.md) | Explicit-only | Cut filler and superficial patterns from engineering docs, PR text, and diffs. |
| [`patpat-ablate`](skills/patpat-ablate/SKILL.md) | Explicit-only | Audit and ablate agent instruction files into deterministic enforcers with `ablate_audit.py` and blinded 3-arm ablation. |

#### Ship & Learn

| Skill | Invocation | Purpose |
| --- | --- | --- |
| [`patpat-ship`](skills/patpat-ship/SKILL.md) | Explicit-only | Commit and open or update a ready PR with delivery intent; merge only when named; design, harden, and statically verify CI/CD pipelines (`verify_cicd.py`). |
| [`patpat-learn`](skills/patpat-learn/SKILL.md) | Explicit-only | Convert a recurring failure or correction into the smallest durable constraint. |

#### Diagrams, Statecharts & Meta

| Skill | Invocation | Purpose |
| --- | --- | --- |
| [`patpat-repository-diagram`](skills/patpat-repository-diagram/SKILL.md) | Explicit-only | Turn a brief, plan, or codebase into a self-contained interactive HTML/SVG diagram. |
| [`patpat-statechart`](skills/patpat-statechart/SKILL.md) | Explicit-only | Model flows with TLA+/TLC or audit Lean 4 (`v4.34.1`) proofs, showing gaps and broken rules as Mermaid/Pele diagrams. |
| [`patpat-skill`](skills/patpat-skill/SKILL.md) | Explicit-only | Create or revise a reusable agent skill with behavioral proof. |
| [`patpat-eval`](skills/patpat-eval/SKILL.md) | Explicit-only | Evaluate skill triggering, outcomes, and tool trajectories (`EXACT`/`IN_ORDER`/`ANY_ORDER`) using scoped, evidence-based trials. |
| [`patpat-automation`](skills/patpat-automation/SKILL.md) | Explicit-only | Design or scaffold fail-closed external automation with Safe Outputs, CaMeL isolation, and `verify_automation.py` without enabling it. |
| [`patpat-setup`](skills/patpat-setup/SKILL.md) | Explicit-only | Inspect the active host and install, validate, update, or remove Patpat. |

</details>

<details>
<summary>All playbooks</summary>

| Playbook | For |
| --- | --- |
| [Investigation](skills/patpat-loop/playbooks/investigation.md) | Read-only explanation: how it works, where it lives, who owns it, plus live runtime & trace forensics. |
| [Rationale forensics](skills/patpat-loop/playbooks/rationale-forensics.md) | Why code reached its current shape, code anchors first. |
| [Defect](skills/patpat-loop/playbooks/defect.md) | Reproduce a failure, prove the root cause, fix it with runtime evidence. |
| [Regression first](skills/patpat-loop/playbooks/regression-first.md) | A cheap deterministic test exists: write the failing check, then the fix. |
| [Performance](skills/patpat-loop/playbooks/performance.md) | Measured slowness against a comparable baseline. |
| [Metric hillclimb](skills/patpat-loop/playbooks/metric-hillclimb.md) | Sustained improvement of one metric, one accepted win at a time. |
| [Blast radius](skills/patpat-loop/playbooks/blast-radius.md) | What else a change could break, proven rather than asserted. |
| [Architecture change](skills/patpat-loop/playbooks/architecture-change.md) | Contracts, migrations, or a redesign that must settle before code. |
| [Bounded change](skills/patpat-loop/playbooks/bounded-change.md) | New or changed behavior from a named data shape. |
| [Behavior-preserving refactor](skills/patpat-loop/playbooks/behavior-preserving-refactor.md) | Structure changes without behavior changes. |
| [Prototype](skills/patpat-loop/playbooks/prototype.md) | A throwaway sketch that makes a design decision cheap. |
| [Visual equivalence](skills/patpat-loop/playbooks/visual-equivalence.md) | Pixel-level UI parity between two implementations. |
| [Bespoke workflow](skills/patpat-loop/playbooks/bespoke-workflow.md) | No narrow playbook fits: design a falsifiable sequence. |
| [Multi-phase run](skills/patpat-loop/playbooks/multi-phase-run.md) | Work that spans phases, checkpoints, or a durable graph. |
| [Session pickup](skills/patpat-loop/playbooks/session-pickup.md) | Continue your own interrupted work. |
| [Session takeover](skills/patpat-loop/playbooks/session-takeover.md) | Take over in-flight work from live repository state. |
| [Pause safely](skills/patpat-loop/playbooks/pause-safely.md) | Pause in-flight work without opening a PR or merging. |
| [PR drive](skills/patpat-loop/playbooks/pr-drive.md) | Address authorized PR findings; land only when explicitly requested. |
| [PR readiness handoff](skills/patpat-loop/playbooks/pr-handoff.md) | Bring a PR to verified merge-ready, then return control. |
| [Worktree cleanup](skills/patpat-loop/playbooks/worktree-cleanup.md) | Prune merged or abandoned Git worktrees. |
| [Arena](skills/patpat-loop/playbooks/arena.md) | Competing isolated attempts at one brief, then a verified synthesis. |
| [Swarm](skills/patpat-loop/playbooks/swarm.md) | Parallel slices or races, one aggregated report. |
| [Autopilot](skills/patpat-loop/playbooks/autopilot.md) | A verified queue or stack; merge only when named. |
| [Issue loop](skills/patpat-loop/playbooks/issue-loop.md) | Named-provider triage and reproduction; paused until enabled, PRs default to draft. |
| [Default delivery](skills/patpat-loop/playbooks/default-delivery.md) | With delivery intent, commit and open one ready PR after verify and review. |
| [Authorized delivery](skills/patpat-loop/playbooks/authorized-delivery.md) | Merge a verified PR that passes its provider gate only on explicit land or merge. |
| [Independent review](skills/patpat-loop/playbooks/independent-review.md) | Challenge an implementation and its proof without editing. |
| [Skill change](skills/patpat-loop/playbooks/skill-change.md) | Write or revise a SKILL.md. |
| [Behavioral evaluation](skills/patpat-loop/playbooks/behavioral-eval.md) | Test whether a skill triggers and behaves correctly. |
| [Project verifier](skills/patpat-loop/playbooks/project-verifier.md) | Build or repair project-local proof against the real system. |
| [Learning](skills/patpat-loop/playbooks/learning.md) | Encode a recurring failure as the smallest durable constraint. |
| [Automation design](skills/patpat-loop/playbooks/automation-design.md) | Design fail-closed automation for a named integration. |
| [Build a playable slice](skills/patpat-game-builder/playbooks/build-playable-slice.md) | The smallest end-to-end game loop for a concrete brief. |
| [Diagnose gameplay](skills/patpat-game-builder/playbooks/diagnose-gameplay.md) | Find the first gameplay state that diverges from the expected result. |
| [Verify a playthrough](skills/patpat-game-builder/playbooks/verify-playthrough.md) | Prove rules, input, visuals, and target-runtime behavior separately. |
| [Visual iteration](skills/patpat-game-builder/playbooks/visual-iteration.md) | Improve requested game presentation against frozen conditions. |

</details>

## Durable runs and coordination

[`patpat-run`](skills/patpat-run/SKILL.md) is a standard-library state machine, not a prose checklist. It refuses `ACT` without a proof contract, `REVIEW` without a current content-bound evidence file, and completion without independent review. The third identical blocker stops the run, and work survives context loss because state lives in Git metadata rather than the conversation.

Multi-PR programs use a checked JSON plan. The program store validates dependencies, owned files, proof surfaces, exact-head evidence, review gates, and delivery authority; it fences each assignment with a generation token, and a dependency's head change invalidates downstream evidence. The fencing rule is model-checked with TLA+. The store coordinates state; it does not spawn agents or grant authority. See [durable runs](docs/guide/06-durable-runs.md) and [earned parallelism](docs/guide/07-earned-parallelism.md).

Two agent roles keep parallel work honest: `patpat-engineer` owns one bounded slice and returns artifacts to the integration owner, and the reviewer role ([`patpat-review`](skills/patpat-review/SKILL.md)) is read-only and tries to break the result and its evidence. Workers never ship; the parent verifies the integrated result. Host-specific reviewer adapters are listed in the [capability map](docs/guide/capability-map.md#host-adapter-boundary).

## Where Patpat stops

Patpat does not turn capability into authority, and it does not claim more than its evidence shows:

- **It guides; hosts enforce.** Patpat is instructions plus deterministic scripts. Prose cannot stop an edit; only a host-enforced gate can, and no such edit gate ships today.
- **No measured-improvement claim yet.** There is no published benchmark of agents with and without Patpat.
- **It coordinates; it does not run agents.** Spawning, monitoring, waking, scheduling, and cancelling workers belong to the host.
- **Parallel writes need isolation.** Arena, swarm, and autopilot require separate worktrees or host sandboxes and otherwise fall back to serial work.
- **Risky actions always pause.** Production deploy, package publish, force-push, data deletion, secret rotation, and risky auth or billing changes need explicit approval. A real CI failure blocks merge.
- **No model presets.** Workers inherit the parent model unless you or the host choose; see [model choice](skills/patpat-setup/SKILL.md#model-choice).
- **Documented rejections.** Deliberately out-of-scope features and rejected design patterns are recorded under [`.out-of-scope/`](.out-of-scope/).

## Trust model

| Question | Answer |
| --- | --- |
| What writes does it make? | Your working tree, only for the requested task. Durable-run state under Git metadata (`.git/patpat/`, or the worktree's Git directory). Session mode under the host's plugin data folder. `.patpat/context-graph.json` only when you ask for a workspace map. |
| What leaves the machine? | No telemetry. Delivery pushes with `git` and calls GitHub through your `gh` CLI. The first native statechart run downloads Java and TLC through mise. Diagram source links query the public GitHub API only when you opt in. |
| What persists across sessions? | Where the [capability map](docs/guide/capability-map.md#sticky-mode-hook-status) records a host hook, Patpat mode stays on for later turns in that session and after resume until you type `disable patpat` or the session state expires after 30 days; elsewhere, invoke Patpat again. |
| How is a result proven? | On its authoritative surface: the real app, artifact, or test, not a summary. Independent review is required before delivery and for high-risk work. |

## Requirements

| Use | Needs |
| --- | --- |
| Core skills, hooks, durable runs, diagrams, saved model checks and replay | Python 3.11+, standard library only |
| Native statechart, TLA+ model checking, and Lean 4 proof graphs | Node 22.18 to 22.x or 23.6+ (or Bun 1.1.5+, Deno 2+), Java 11+, and TLC (mise installs Java and TLC on first run, or set `TLA2TOOLS`); optional Lean `v4.34.1` toolchain for live `.lean` extraction (offline replay needs Node only) |
| Saved-receipt statechart rendering | Node 22.18 to 22.x or 23.6+, and `npm ci` in `skills/patpat-statechart/scripts` |
| Delivery and PR observation | `git` and an authenticated `gh` |

## Extend and validate

Run the repository contract checks with `python3 scripts/validate.py --self-test`; the [installation guide](docs/guide/installing.md#verification) lists the extended local checks, and the [CI workflow](https://github.com/goiltpatpat/patpat/blob/main/.github/workflows/validate.yml) is the authoritative list. [Extending Patpat](docs/guide/extending.md) and [extend and evaluate](docs/guide/08-extend-and-evaluate.md) explain how to add a skill or playbook and how to test whether it routes and behaves correctly. Principles live under [`skills/patpat-loop/principles/`](skills/patpat-loop/principles/); they are references, not discoverable skills.

## Security, support, and contributions

Report vulnerabilities privately through the [security policy](https://github.com/goiltpatpat/patpat/security/policy); never put secrets, private logs, or exploit details in a public issue. The current `main` branch and the latest tagged release are supported. Pull requests should keep scope narrow and include observable evidence for the claim they change.

## License

MIT.
