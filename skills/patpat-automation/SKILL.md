---
name: patpat-automation
description: Design or scaffold a fail-closed external automation with settled authority, idempotency, secrets, and kill switch.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"LOCAL_MUTATION","target_entity":"Automation","requires_state":["workspace-root-open"],"produces_state":["automation-pipeline-settled"],"verification_cmd":"python3 <loaded-skill-directory>/scripts/verify_automation.py --root <workspace-root>"}'
---

# Patpat Automation

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

When invoked directly, read the [operating protocol](../patpat-loop/references/operating-protocol.md) and [execution graph](../patpat-loop/references/execution-graph.md) in full. Do not load the router.

Read boundary discipline, idempotent effects, and preserve safety. Apply the [automation design playbook](../patpat-loop/playbooks/automation-design.md). For a named issue-source triage and reproduce loop, also apply the [issue loop playbook](../patpat-loop/playbooks/issue-loop.md). Do not copy a host automation pack or enable a scheduler.

Require a concrete provider, immutable trigger identity, trusted coordinator, exact allowed writes, secret source outside the repository, idempotency key, dedupe behavior, immediate preflight, bounded retries and cost, safe test surface, verifier, and kill switch. Require compensation when reversal is possible; otherwise name the irreversible boundary and fail before it when state or authority is uncertain. Fail closed when any write-critical field is missing: return a configuration checklist and do not produce runnable or enabled automation.

Keep external writes under one coordinator using a **Safe Outputs** split and **CaMeL dual-role isolation**: parse untrusted external text only inside a tool-less quarantined worker into typed JSON (never letting raw untrusted text drive control flow or tool selection), gate inputs by author trust (`min-integrity`), run reasoning/analysis read-only (no write tokens or posting tools), emit a structured staged mutation intent, run a pre-write threat/policy scan against declarative caps (`max` outputs, `title-prefix`, `expires` / `stop-after` TTL, `skip-if-match` deduplication, and secret/injection scan), and execute writes only in an isolated scoped step. Validate automation specs mechanically with [`scripts/verify_automation.py`](scripts/verify_automation.py) (`--template` for the canonical schema, `--root <workspace-root>` to verify). **Lift your existing harness**—reuse the repository's existing skills, validators, and CI gates rather than inventing a parallel stack—and **instrument before scaling**: measure per-workflow cost vs. value and prefer a deterministic script over an LLM whenever the task does not require judgment. Default generated automation to disabled and test it against a sandbox or dry-run surface.

Enabling, scheduling, posting, filing, publishing, or deployment requires explicit authority immediately before the action. A provider-triggered issue loop may open only a draft pull request by default. Ready-PR delivery requires separate fresh interactive delivery intent (not activation alone).

## Proof closure

Close repository mutations through:

- [`patpat-verify`](../patpat-verify/SKILL.md)
- [`patpat-review`](../patpat-review/SKILL.md)
