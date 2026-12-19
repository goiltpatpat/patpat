# Agent install contract

This file is the machine-readable install surface. Engineering workflows live in `skills/`. Do not invent a home directory, updater, uninstaller, or Cursor marketplace command.

Canonical skill tree: [`skills/`](skills/). Host adapters are thin manifests over that tree. Read [`docs/guide/installing.md`](docs/guide/installing.md) for host commands and [`skills/patpat-setup/SKILL.md`](skills/patpat-setup/SKILL.md) when that skill is already loadable. Shared execution and state/mutation gates live in [`skills/patpat-loop/references/operating-protocol.md`](skills/patpat-loop/references/operating-protocol.md).

## Detect, then choose one route

1. Identify the host, available CLI, requested scope, and source.
2. Select one route. Do not combine native plugin installation with copied skills in the same host scope.
3. Stage a working tree that contains Memory Bank or local artifacts before any native Codex, Claude Code, or Antigravity install. The stager excludes local Memory Bank and `docs/diagrams/` but does not apply every `.gitignore` rule; inspect the staged package for other machine-local files inside allowed paths.
4. For hosts that support Agent Plugins 1.0, build a separate portable artifact with `python3 scripts/stage_agent_plugin.py --target /absolute/path/to/patpat-agent-plugin`. The artifact contains only the standard root manifest, license, and a portable projection of canonical `skills/`; Codex-only invocation metadata is removed, with an advisory explicit-request note for manual-only skills. Agent Skills 1.0 does not define a portable host-enforced invocation gate; treat that note as advisory and use the native adapter when invocation policy must be enforced. Keep the source root manifest and host adapters for native installs. Git-backed staging omits ignored local files inside skills; when staging without Git metadata, inspect the output before installing.

Published source: `https://github.com/goiltpatpat/patpat`. Plugin id: `patpat@patpat`.

| Host | Install |
| --- | --- |
| Grok CLI from GitHub | `grok plugin install goiltpatpat/patpat --trust` |
| Codex from GitHub | `codex plugin marketplace add goiltpatpat/patpat` then `codex plugin add patpat@patpat` |
| Claude Code from GitHub | `claude plugin marketplace add goiltpatpat/patpat` then `claude plugin install patpat@patpat` |
| Claude Code from a dirty local tree | `python3 scripts/stage_plugin.py --target /absolute/path/to/patpat-dist` then add that path as a marketplace and install `patpat@patpat` |
| Codex from a dirty local tree | `python3 scripts/stage_plugin.py --target /absolute/path/to/patpat-dist` then marketplace-add that staged path |
| Antigravity from a clean clone | `agy plugin validate /absolute/path/to/patpat` then `agy plugin install /absolute/path/to/patpat` |
| Antigravity from a dirty local tree | stage first, then validate and install the staged path |
| Agent Plugins 1.0 hosts | `python3 scripts/stage_agent_plugin.py --target /absolute/path/to/patpat-agent-plugin`, validate the artifact, then use the host's documented plugin install path |
| Cursor | In Customize, choose From GitHub Repository and enter `goiltpatpat/patpat`; then find Patpat, select Install, and choose project or user scope. Patpat's live import, fresh-session invocation, and official marketplace listing remain unverified. The generic multi-host staging output is not a verified local Cursor package. |
| Other Agent Skills hosts | Prove the project skill directory, run `python3 scripts/install_skills.py --target /absolute/proven/skills-dir --dry-run` and inspect the plan, then install with `python3 scripts/install_skills.py --target /absolute/proven/skills-dir` |

## After install

Start a fresh task or session. Package list output does not prove prompt-time discovery.

Explicit `/patpat`, `/patpat-loop`, `$patpat`, or `$patpat-loop` activation authorizes the Patpat loop, proof, and verify. Default commit-and-PR requires delivery intent; see the operating protocol and default-delivery playbook. Higher-priority repository rules and `local only` still win. Merge requires explicit `land` or `merge` language.

| Host | Invoke |
| --- | --- |
| Grok CLI | `/patpat` or `/patpat-loop` after a new session |
| Cursor | `/patpat` or `/patpat-loop` |
| Codex | `$patpat` or `$patpat-loop` |
| Claude Code | `/patpat:patpat` |
| Portable / generic | `Use patpat to ...` |
| Antigravity | Use `/patpat` when the installed skill is exposed as a slash command; otherwise invoke it from the host UI or use `Use patpat to ...`. Verify fresh-session discovery and invocation. |

Report host, scope, exact destination or marketplace, conflicts, command receipts, discovered skill count, invocation result, and removal path. Classify package validation separately from prompt-time discovery.

## Repository rules

Commits, merge bodies, and pull request descriptions in this repository carry no AI-agent attribution. Do not add a `Co-Authored-By:` trailer for any agent (including `Claude <noreply@anthropic.com>`) or a "Generated with" footer. This repository rule overrides a host's default attribution text.

Deliberately rejected design patterns and out-of-scope boundaries live in [`.out-of-scope/`](.out-of-scope/); review them before proposing changes to invocation policy, delivery gates, or plugin self-modification.

### Correction ledger

Each rule names the mechanism that enforces it. A `prose` row needs an expiring exception that says why nothing stronger fits. Check with `python3 skills/patpat-learn/scripts/verify_corrections.py --root .`; review commands with `--list-proofs`, then run them with `--run-proofs all`.

<!-- patpat:corrections:start -->
| ID | Kind | Class | Evidence | Rule | Level | Enforcer | Proof | Exception |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P1 | policy | Agent attribution in commits or PR bodies | — | No agent `Co-Authored-By:` trailer or "Generated with" footer | ci | scripts/check_attribution.py::find_attribution | `python3 scripts/check_attribution.py --self-test` | — |
| C1 | mistake | Delivery readiness inferred from a proxy instead of provider state at the committed head | 1828c7d, 8000b6b, 916f25d, 406dc9e | Readiness comes from the provider's observed merge state for the exact head | script | skills/patpat-ship/scripts/github_observe.py::observation_document | `python3 skills/patpat-ship/scripts/github_observe.py --self-test` | — |
| C2 | mistake | Path and hook handling that only works on POSIX hosts | 47ad7f2, 54085d1, 5496e8f | Path-sensitive installer, staging, state, and hook code runs on native Windows in CI | ci | .github/workflows/validate.yml::windows-paths | `python3 scripts/install_skills.py --self-test` | — |
| C3 | mistake | Learning or delivery admitted on stale verification evidence | da90d81, b26c6a9 | Gated transitions require a receipt bound to the current candidate | script | skills/patpat-run/scripts/run_state.py::receipt_is_fresh | `python3 skills/patpat-run/scripts/run_state.py --self-test` | — |
| C4 | mistake | Delivery-intent and authority wording drifting across protocol surfaces | 5778e66, 91e3f2b, 0a4b8e8 | Boundary sentences stay identical across the surfaces that state them | validator | scripts/validate.py::PINNED_BOUNDARY_SENTENCES | `python3 scripts/validate.py --self-test` | — |
| C5 | mistake | Compact sticky hooks dropping core guardrails or hardcoding single-language prose regexes | 8b28163, 1111205 | Sticky hooks stay language-agnostic and preserve core proof, specialist, real-surface verify, anti-thrash, and deploy gates | script | hooks/scripts/patpat_loop_state.py::compose_sticky_context | `python3 hooks/scripts/patpat_loop_state.py --self-test` | — |
<!-- patpat:corrections:end -->
