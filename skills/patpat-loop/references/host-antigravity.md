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
| Independent reviewer | `invoke_subagent(TypeName="patpat-reviewer")` (default cold-context reviewer; uses `read_file`/`grep_search`), briefed with an artifact-only packet (objective, 5-field proof contract, exact diff, snapshot binding, raw verification receipts—not your reasoning transcript). Re-verify fixes on the failing surface after any `blocker`/`high` finding. Use a `swarm` read-only worker with `workspace: "inherit"` only inside an authorized `/swarm` session. The parent writes any delivery receipt. |
| Read-only investigator | `swarm` read-only worker (`workspace: "inherit"`) or `run_workflow` parallel read fan-out. Check `git status` afterward (or snapshot hashes in non-Git workspaces). |
| Writable worker with its own worktree | `swarm` with `workspace: "share"` or `"branch"` on disjoint files. Process, port, key, and external-resource isolation are not implied; prove them before the earned-parallelism gate passes. |
| Artifacts and scratch files | `<appDataDir>/brain/<conversation-id>/scratch/` for temporary scripts, diffs, and intermediate outputs. |

## Platform-native autonomy

Proactively pick the strongest Antigravity surface without waiting to be named (within authority, safety, and untrusted-input isolation):
- **UI verify**: `chrome-devtools` MCP -> built-in `browser` subagent (`Model="flash"`, inline worker contract) -> headless Playwright PNG+console+overflow. Switch to `browser` immediately when MCP is absent, unconfigured, or fails (e.g., WSL/ENOENT)—never stall or wait for the user to type `/browser`; never stamp `verified` on build/tests alone.
- **UI craft / assets**: installed design skills (`gemini-frontend-design`, `modern-web-guidance`, `frontend-design`) + `image-generator`.
- **Research / fan-out**: `search_web`, `deep-research`, read-only MCP docs (isolated), `invoke_subagent`/`run_workflow` (`swarm` only under `/swarm`).

A worker's report is a candidate; verify it yourself before reporting.

## Sticky mode and hooks

The `PreInvocation` hook (`hooks/scripts/patpat_loop_state.py --format antigravity`) persists sticky mode across attachment-prefixed and line-start `/patpat` invocations, skips empty background wakeups, injects `STICKY_CONTEXT_COMPACT` on neutral turns, emits targeted prompt signals (`debug`, `perf`, `ui`, `delivery` on explicit delivery verbs—never bare URLs) and workspace signals (`ui`, `craft`, `review`, `learn`), triggers the circuit breaker only on real dirty-tree churn or consecutive `debug` turns (not perf slogans), preserves churn counts across mid-session `/patpat` re-activations, and restores `STICKY_CONTEXT` after compaction (`lastInitialNumSteps` drop). Note `PLUGIN_DATA` (and host equivalents `GROK_PLUGIN_DATA`/`CLAUDE_PLUGIN_DATA`) are injected into hooks only (absent in `run_command`), so `--clear` reports `{"cleared": 0, "reason": "no_plugin_data_env"}` there; natural-language opt-out stops immediately and `/patpat off` clears hook state directly. A trusted receipt exists only when injected; otherwise report `current-turn-only` after restart.

## Delivery

Repository rules about commit or PR attribution (`AGENTS.md` P1) override host defaults.
