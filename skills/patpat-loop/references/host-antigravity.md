# Antigravity Host Map

Read this once per session when the host is Antigravity (CLI, desktop, or IDE). It maps Patpat's host-neutral terms to Antigravity surfaces. It grants no authority beyond the [operating protocol](operating-protocol.md).

## Skills

- The entry point is `/patpat` (or `/patpat-loop` / `Use patpat to ...` when slash commands are not exposed).
- Specialist skills carry `disable-model-invocation: true`. Compose a specialist by reading its `SKILL.md` with `read_file` on the relative path from this skill's directory (e.g., `../patpat-architect/SKILL.md`).

## Task list, status, and questions

- Mirror Shape 1/2 playbook steps in `update_steps` (3–12 ordered steps); use `update_focus` for live status on multi-step work instead of maintaining a duplicate prose checklist.
- Ask human-only multiple-choice forks with `ask_question`; use plain text for simple yes/no questions.

## Workers and workflows

Call `swarm` only when `/swarm` or an active swarm is authorized.

| Patpat term | Antigravity |
| --- | --- |
| Independent reviewer | `invoke_subagent(TypeName="patpat-reviewer")` (default cold-context reviewer), briefed with an artifact-only packet (objective, 5-field proof contract, exact diff, snapshot binding, raw verification receipts—not your reasoning transcript); use a `swarm` read-only worker with `workspace: "inherit"` only inside an authorized `/swarm` session. The parent writes any delivery receipt. |
| Read-only investigator | `swarm` read-only worker (`workspace: "inherit"`) or `run_workflow` parallel read fan-out. Check `git status` afterward (or snapshot hashes in non-Git workspaces). |
| Writable worker with its own worktree | `swarm` with `workspace: "share"` or `"branch"` on disjoint files. Process, port, key, and external-resource isolation are not implied; prove them before the earned-parallelism gate passes. |
| Artifacts and scratch files | `<appDataDir>/brain/<conversation-id>/scratch/` for temporary scripts, diffs, and intermediate outputs. |

A worker's report is a candidate; verify it yourself before reporting.

## Sticky mode and hooks

The `PreInvocation` hook (`hooks/scripts/patpat_loop_state.py --format antigravity`) injects `STICKY_CONTEXT_COMPACT` on neutral active turns, appends priority-ordered prompt signals (`debug`, `perf`, `ui`, `delivery`), language-agnostic workspace-diff signals (`ui` on dirty frontend/SSR/CSS files, `review` on 4+ dirty files, 250+ changed lines, or sensitive paths), and an anti-thrash circuit breaker after 2+ consecutive fix/perf turns, and restores full `STICKY_CONTEXT` after compaction (when `lastInitialNumSteps` drops). A trusted receipt is present only when that context appears in your session; otherwise report `current-turn-only` after a restart.

## Delivery

Repository rules about commit or PR attribution (`AGENTS.md` P1) override host defaults.
