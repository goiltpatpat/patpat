# Patpat Capability Map

This map defines the engineering outcomes Patpat owns, the controls that bound them, and the surfaces that remain deliberately gated or outside the core. Repository artifacts and executable behavior are authoritative. Capability is not measured by skill or file count.

## Control model

```text
Protocol -> Playbooks -> Skills -> Evidence -> Host Adapters
```

- The [operating protocol](../../skills/patpat-loop/references/operating-protocol.md) defines judgment, safety, authority, and evidence invariants.
- Playbooks turn those invariants into task-specific decision paths.
- Skills expose focused entry points without replacing the protocol.
- Evidence binds claims to an observable surface and current repository state.
- Host adapters package the canonical `skills/` tree; they do not redefine behavior or grant authority.

Each layer may narrow the one before it. No layer may weaken a safety gate or turn capability into permission.

## Reading the map

Availability and evidence are separate dimensions:

| Availability | Meaning |
| --- | --- |
| `available` | Patpat has an owned control path for the outcome. |
| `gated` | The path exists but remains unavailable until named preconditions pass. |
| `outside core` | The outcome belongs to the host, project, or ordinary agent competence. |

| Evidence level | Required basis |
| --- | --- |
| `specified` | The invariant and authority boundary are explicit. |
| `contract-tested` | A deterministic check passes on the claimed revision. |
| `behavior-evaluated` | A representative agent run produces an inspectable receipt. |
| `host-verified` | A named host, revision, and lifecycle stage are observed directly. |

These labels are claims, not decoration. Missing or stale evidence lowers the evidence level. Evidence from one host does not transfer to another.

## Operational capabilities

The table records availability and the required proof surface. It does not assign permanent evidence levels; record those in the revision-bound run or host receipt when the claim is made.

| Outcome | Availability | Control owner | Proof surface and boundary |
| --- | --- | --- | --- |
| Route and control engineering work | `available` | [`patpat-loop`](../../skills/patpat-loop/SKILL.md), operating protocol, and [route catalog](../../skills/patpat-loop/references/route-catalog.md) | Validate routing and protocol reachability. Explicit activation is required; resemblance to a workflow does not activate Patpat. |
| Guide general tasks and mixed deliverables | `available` | [`patpat-loop`](../../skills/patpat-loop/SKILL.md) and [general task judgment](../../skills/patpat-loop/references/general-task-judgment.md) | Instruction-level path only. Verify task-appropriate outcomes and host behavior separately; applying the path does not itself authorize external effects or prove creative quality. Mixed work retains engineering and repository gates. |
| Discover workspace structure | `available` | [`00-workspace-mapper`](../../skills/00-workspace-mapper/SKILL.md) and `metadata.patpat.ontology` | The optional `.patpat/context-graph.json` records source-backed paths and untrusted command evidence. No current skill requires it; any future consumer must recheck evidence and freshness before relying on it. |
| Understand and design | `available` | [`patpat-inspect`](../../skills/patpat-inspect/SKILL.md), [`patpat-impact`](../../skills/patpat-impact/SKILL.md), [`patpat-plan`](../../skills/patpat-plan/SKILL.md), [`patpat-architect`](../../skills/patpat-architect/SKILL.md) for requested, read-only architecture opportunity scans and change design, [`patpat-repository-diagram`](../../skills/patpat-repository-diagram/SKILL.md) for general repository diagrams, and [`patpat-statechart`](../../skills/patpat-statechart/SKILL.md) for checked state flows, bounded models, and saved receipts | Inspect repository evidence and return findings, boundaries, or plans. General diagram views remain editable and source-backed; formal statecharts preserve TLC bounds, mutant identity, static implementation mapping, and runtime replay as separate evidence. Neither type proves source impact, compatibility, deployment state, or merge safety by itself. |
| Inspect PR status and native stack topology | `available` | [`patpat-inspect`](../../skills/patpat-inspect/SKILL.md), [PR Drive](../../skills/patpat-loop/playbooks/pr-drive.md), [PR Handoff](../../skills/patpat-loop/playbooks/pr-handoff.md), and [`discover_pr_stack.py`](../../skills/patpat-ship/scripts/discover_pr_stack.py) | Discovery is read-only and emits a bounded topology receipt plus an active-suffix manifest. It does not evaluate readiness or grant merge authority. |
| Change, debug, improve performance, and build games | `available` | [`patpat-change`](../../skills/patpat-change/SKILL.md), [`patpat-debug`](../../skills/patpat-debug/SKILL.md), [`patpat-perf`](../../skills/patpat-perf/SKILL.md), and [`patpat-game-builder`](../../skills/patpat-game-builder/SKILL.md) | Check relevant gameplay invariants and the player's actual input path. Game playability and visual quality have separate gates; builds and static checks alone do not prove user-visible behavior. |
| Verify and challenge claims | `available` | [`patpat-verify`](../../skills/patpat-verify/SKILL.md), [`patpat-formal-verify`](../../skills/patpat-formal-verify/SKILL.md), [`patpat-review`](../../skills/patpat-review/SKILL.md), [`patpat-verifier`](../../skills/patpat-verifier/SKILL.md), and [`patpat-interrogate`](../../skills/patpat-interrogate/SKILL.md) | Bind verification to current inputs and artifacts. Core runtime, AST indexing, and counterexample replays operate in pure Python 3 with zero dependencies; live TLA+/TLC state-space search is an optional toolchain requiring Java. Formal models require explicit bounds and model-to-code correspondence; a checked model alone does not prove the implementation. Independent review and adversarial interrogation must use a distinct actor or perspective; declared identity is not host-attested independence. |
| Execute durable work | `available` | [`patpat-run`](../../skills/patpat-run/SKILL.md), the [execution graph](../../skills/patpat-loop/references/execution-graph.md), and checked run/program state | [`run_state.py`](../../skills/patpat-run/scripts/run_state.py), [`validate_plan.py`](../../skills/patpat-run/scripts/validate_plan.py), and [`program_state.py`](../../skills/patpat-run/scripts/program_state.py) enforce transitions and freshness. State coordinates work; it does not spawn agents or grant delivery authority. |
| Deliver verified work and harden CI/CD | `available` | [`patpat-ship`](../../skills/patpat-ship/SKILL.md) (with [CI/CD Pipeline Design](../../skills/patpat-ship/references/cicd-design.md)), [`verify_cicd.py`](../../skills/patpat-ship/scripts/verify_cicd.py), and the provider-neutral [`pr_watch.py`](../../skills/patpat-ship/scripts/pr_watch.py) evaluator | Default commit and ready PR require delivery intent. Merge requires explicit `land` or `merge` language and current passing evidence. CI/CD workflows are added or tuned only on explicit request or accepted gap suggestion and checked statically with [`verify_cicd.py`](../../skills/patpat-ship/scripts/verify_cicd.py). |
| Extend, ablate, and learn | `available` | [`patpat-skill`](../../skills/patpat-skill/SKILL.md), [`patpat-ablate`](../../skills/patpat-ablate/SKILL.md), [`patpat-eval`](../../skills/patpat-eval/SKILL.md), and [`patpat-learn`](../../skills/patpat-learn/SKILL.md) | Audit always-on instruction surfaces with [`ablate_audit.py`](../../skills/patpat-ablate/scripts/ablate_audit.py), enforce recurring failures at the earliest mechanical layer, and keep core prose minimal. A prose change alone does not prove behavioral improvement. |
| Design bounded automation | `available` | [`patpat-automation`](../../skills/patpat-automation/SKILL.md) | Specify idempotency, retries, compensation or an irreversible boundary, observability, and a kill switch. Design and scaffolding do not authorize enabling, scheduling, or external writes. |
| Install and update | `available` | [`patpat-setup`](../../skills/patpat-setup/SKILL.md), host manifests, staging, installer, updater, and smoke scripts | Follow the [installation reference](./installing.md). Package validation, discovery, execution, sticky state, mutation, delivery, and live evaluation remain separate claims. |

## Guarded capabilities

Every capability in this section is `gated` and remains fail closed until its admission evidence is current.

| Capability | Admission gate | Safe fallback |
| --- | --- | --- |
| Writable arena, swarm, or coordinated fan-out | A content-bound earned-parallelism receipt validated by [`team_shape.py`](../../skills/patpat-run/scripts/team_shape.py), isolated workspaces and resources, a named integration owner, stable verification, and whole-system proof | Run serially. Read-only investigation may fan out across independent evidence sources. |
| Pull-request readiness verdict | Provider evidence must bind repository, pull request, base, and exact head. Provider restrictions are authoritative lower bounds. | Read-only stack discovery supplies topology, not readiness. A watcher `ready` verdict returns a handoff and never grants merge authority. |
| Provider-triggered issue automation | A named provider, exact write contract, sandbox, canary, explicit enable request, and fresh authority | Stay paused or triage read-only. Provider-triggered pull requests remain draft without separate interactive delivery authority. |
| Irreversible or high-risk mutation or delivery | Explicit approval for force-push, package publish, production deploy, secret rotation, destructive operations, or risky auth, billing, and permission changes | Pause and report blast radius, rollback, and required proof. |

## Host adapter boundary

The canonical behavior lives in `skills/`. A host manifest, command wrapper, hook, or reviewer adapter may expose that behavior only within capabilities the host can prove. Installation does not prove prompt-time discovery; discovery does not prove execution; execution does not prove sticky state, mutation, delivery, or live evaluation. Record host claims with the host name, Patpat revision, lifecycle stage, and receipt.

Invocation policy: `patpat-inspect` is ambient on every host, so the model may pick it for a read-only question without an explicit request. On Claude Code and Cursor the Patpat entry (`patpat`, `patpat-loop`) is also model-loadable, because "Use patpat to ..." and the sticky hook context must reach it; Codex keeps that entry explicit-only. Every specialist skill sets `disable-model-invocation: true` and a Codex `allow_implicit_invocation: false` policy. Users reach specialists through `/patpat` (`$patpat` on Codex) or a direct call such as `/patpat:patpat-debug`, and an active Patpat loop or run still composes them by reading their `SKILL.md`. This keeps three short descriptions in each Claude Code session instead of all thirty. `scripts/eval_routing.py --self-test` enforces the ambient set per host and the description byte budget.

Agent roles: `patpat-engineer` owns one bounded slice and returns artifacts to the integration owner; it stays a portable skill until a host can enforce file ownership. The reviewer role is the read-only [`patpat-review`](../../skills/patpat-review/SKILL.md) skill on every host. Cursor (`adapters/cursor/agents/`), Claude Code (`adapters/claude/agents/`), and Antigravity (root `agents/`) also ship a thin `patpat-reviewer` subagent over that skill. The root `agents/patpat-reviewer.md` declares Antigravity tool names (`read_file`, `grep_search`). The Claude marketplace entry lists `adapters/claude/agents/patpat-reviewer.md`, which replaces Claude Code's default `agents/` scan, so Claude Code loads a reviewer limited to `Read`, `Grep`, and `Glob`. Fresh-session invocation of the Claude adapter is not yet verified.

### Sticky-mode hook status

These statuses describe Patpat's hook integration, not each host's general hook capability.

| Host | Patpat status | Evidence and boundary |
| --- | --- | --- |
| Codex | `PARTIALLY VERIFIED` | The hook output matches Codex's context contract and the Windows launcher has native smoke coverage. The Codex dispatcher has not been exercised end to end here. Codex requires the user to review and trust the current bundled hook definition before it runs. |
| Grok CLI | `UNSUPPORTED` | xAI ignores stdout from passive events such as `SessionStart` and discards allowing `UserPromptSubmit` output, so the current adapter cannot restore model context. Direct command tests prove only the command's behavior, not context delivery. See the [xAI hook contract](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/10-hooks.md). |
| Claude Code | `PARTIALLY VERIFIED` | On Claude Code 2.1.296 and 2.1.319 in WSL, `claude -p --plugin-dir --include-hook-events` showed `UserPromptSubmit` dispatching: a plain prompt exited 0 with no output, and `/patpat:patpat` returned the sticky receipt as `hookSpecificOutput.additionalContext`. Whether the model receives that context, `SessionStart` on resume or compact, marketplace installs, and native Windows dispatch have not been observed. |
| Antigravity | PreToolUse guard: `HOST-VERIFIED` · Sticky PreInvocation: `HOST-VERIFIED` | Root `hooks.json` registers `patpat-safety-guard` (`PreToolUse`, live host dispatch and denial observed on Antigravity) and `patpat-loop-state` (`PreInvocation`, `patpat_loop_state.py --format antigravity`, live host dispatch observed on Antigravity; gated on `invocationNum == 0`, deduplicated by `lastUserInput` hash across async/swarm wakeups, compact reminder on uncompacted follow-up turns, and full `STICKY_CONTEXT` recovery when `initialNumSteps` drops after compaction). Both require `python3` on PATH; native Windows `cmd /c` dispatch remains unverified. |
| Cursor and portable Agent Plugins | `UNSUPPORTED` | Patpat leaves these hook surfaces disabled or excludes hooks because a compatible lifecycle and context-output contract is not verified. |

Codex's bundled hook trust requirement is documented by [OpenAI](https://developers.openai.com/plugins/build/plugins). A green launcher smoke is not host-dispatch evidence.

## Deliberate non-goals

These surfaces are `outside core`. Patpat does not own generic teaching or technical writing, personas, model presets, chat-history preference mining, generic memory, simulator maintenance, or host-specific bot interfaces and schedulers. Read-only engineering style linters (`patpat-unslop`) and adversarial review (`patpat-interrogate`) exist solely as bounded software-engineering quality gates to prevent model-generated artifact degradation and sycophancy. Keep other surfaces as ordinary agent capabilities or project/host extensions unless a repeated engineering failure demonstrates a Patpat-specific control need.

## Maintenance contract

1. Start from a reproduced decision or failure mode that existing controls cannot express cleanly.
2. Place the correction at the lowest effective layer: protocol, principle, playbook, skill, deterministic script, or host adapter.
3. Define the invariant, falsifier, proof surface, freshness rule, and authority boundary before adding an artifact.
4. Classify availability separately from evidence. Deterministic fixtures are contract evidence, not behavioral agent evidence.
5. Bind behavioral and host claims to the tested revision. Downgrade stale, missing, or cross-host evidence.
6. Reject expansion when an existing artifact can express the rule or when complexity exceeds demonstrated value.
7. Validate map changes with `python3 scripts/validate.py --self-test` and `git diff --check`.
