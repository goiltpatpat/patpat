---
name: patpat-setup
description: Inspect the active host and install, validate, update, or remove Patpat via its supported package route.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"DESTRUCTIVE","target_entity":"AgentHost","requires_state":["workspace-root-open"],"produces_state":["host-environment-configured"],"verification_cmd":"git status --short"}'
---

# Patpat Setup

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

When invoked directly, read the [operating protocol](../patpat-loop/references/operating-protocol.md) in full. Do not load the router.

Inspect the host, available CLI, source location, requested scope, and existing installation before changing anything. Keep compatibility questions read-only. Native install, update, and removal require current user authority for the exact host and user scope. Prefer the host-native plugin manager for Claude Code, Cursor, Codex, or Antigravity. Use `scripts/install_skills.py` from a canonical source checkout only when the user selects an explicit compatible skills directory (and `scripts/update_skills.py` for updating an existing portable skills copy).

Read the [agent install contract](https://github.com/goiltpatpat/patpat/blob/main/AGENTS.md) and [host installation guide](https://github.com/goiltpatpat/patpat/blob/main/docs/guide/installing.md). Select one route. Do not combine native and copied installations in the same host scope.

The published source is `https://github.com/goiltpatpat/patpat`. The plugin id is `patpat@patpat`.

Preview copy-based portable installation with `--dry-run`. Refuse guessed home directories and silent user-level installation. Native plugin managers own their installed state. `scripts/install_skills.py` supports new installs only and refuses overwrite; use `scripts/update_skills.py` to update an existing portable copy.

In a canonical source checkout, stage a working tree that contains Memory Bank or other ignored files with `scripts/stage_plugin.py` before native Claude Code, Codex, or Antigravity install. A clean clone of the published repository may be installed directly. Never add or install a dirty checkout.

For hosts that implement Agent Plugins 1.0, create a separate portable package with `scripts/stage_agent_plugin.py` from the canonical source checkout. The generated package contains the portable root manifest, license, and a projection of the canonical skill tree; it does not include host adapters or lifecycle hooks. The projection removes Codex-only invocation metadata and adds an advisory explicit-request note for manual-only skills; Agent Skills 1.0 does not define a portable host-enforced invocation gate; treat the note as advisory and use the native adapter when invocation policy must be enforced. Its root `plugin.json` follows that standard and is not an Antigravity package; keep the source tree for Antigravity installs.

For Claude Code, prefer `claude plugin marketplace add goiltpatpat/patpat` then `claude plugin install patpat@patpat` (or stage a dirty tree with `scripts/stage_plugin.py` first, marketplace-add that path, and install `patpat@patpat`). Start a fresh session before testing `/patpat:patpat`.

For Codex, require the repository [marketplace manifest](https://github.com/goiltpatpat/patpat/blob/main/.agents/plugins/marketplace.json) and [Codex plugin manifest](https://github.com/goiltpatpat/patpat/blob/main/.codex-plugin/plugin.json). Prefer `codex plugin marketplace add goiltpatpat/patpat` then `codex plugin add patpat@patpat`. For a dirty local tree, stage it with `scripts/stage_plugin.py` and add that distribution instead. Inspect `codex plugin list --json`, then start a new task before testing `$patpat-loop` discovery.

For Antigravity, validate the clean clone or staged path before installation, install only that explicit path, inspect the installed plugin list, and test skill invocation in a fresh session.

For Cursor, Patpat has a native adapter, but its marketplace listing and live invocation are unverified. Use the explicit project skills directory after proving the host reads it, then reload Cursor. Do not claim `/add-plugin patpat` or native invocation until Cursor reloads the plugin and invokes `patpat-loop` in a real project.

For another agent, first prove that it supports the Agent Skills folder contract. Ask for or discover its exact project-scoped skill directory. If no supported discovery contract exists, stop with installation instructions instead of copying files into a guessed location.

After install, invoke with the host form from the installation guide. Cursor uses `/patpat`. Codex uses `$patpat`. Portable hosts use `Use patpat to ...`.

Before declaring setup clean, run a read-only trust-boundary audit of active host dotfiles (e.g., `python3 <loaded-skill-directory>/scripts/audit_agent_config.py --root <workspace-or-host-dir>` plus inspecting `~/.claude/settings.json`, `~/.codex/config.toml`, `.cursor/`, or host plugin config) and report any hardcoded secrets, dangerous hook pipelines, unexpected non-Patpat `SessionStart` routing hooks, or unsolicited remote MCP endpoints. On hosts where Patpat hooks are absent or empty (such as Cursor without active hook adapters), emit the one-line degraded-enforcement disclosure `hooks: absent -> current-turn-only, prose P1`.

Report the detected host, selected scope, exact destination or marketplace, pre-existing conflicts, trust-boundary audit findings, command receipts, discovered skill count, invocation result, and removal path. Classify package validation separately from prompt-time discovery.

## Model choice

Patpat does not route models; the host and the user do. By default every worker and reviewer inherits the parent model. When the user names models, use them. When the host lets the parent choose a model for each worker, use this guidance:

- Design-gated work (architecture, contracts, migrations, auth, security, dependency or provider swaps, CI and deploy definitions, statechart and formal models): the strongest reasoning model available.
- A bounded, well-specified slice (a local fix, a test run): a faster model is acceptable when the parent verifies its result.
- Independent review: a different model, ideally from another family, when available; otherwise a fresh context of the same model. Independence comes from the separate context and evidence, not the model name.

Report which model ran each role only when the host shows it. Never claim a model choice the host did not make.

## Universal host rules & configuration paths

Store host-specific operational rules and guidelines in each platform's canonical directory:

| Host Platform | Project-Scoped Rules | User / Global Rules | Supported Formats |
| :--- | :--- | :--- | :--- |
| **Cursor** | `.cursor/rules/` | `~/.cursor/rules/` | `.mdc`, `.md` |
| **Claude Code** | `CLAUDE.md`, `.claude/rules/` | `~/.claude/rules/` | `.md` |
| **OpenAI Codex** | `.codex/` | `~/.codex/` | `.md` |
| **Google Antigravity** | `.gemini/antigravity/skills/` | `~/.gemini/antigravity/builtin/skills/` | `.md`, `SKILL.md` |
| **Agent Plugins 1.0** | `.agents/skills/` | `~/.agents/skills/` | `SKILL.md` |

## Proof closure

Close repository mutations through:

- [`patpat-verify`](../patpat-verify/SKILL.md)
- [`patpat-review`](../patpat-review/SKILL.md)
