---
name: patpat-ablate
description: Audit and ablate agent instruction files (AGENTS.md, CLAUDE.md, GEMINI.md, rules, skills) by replacing prose rules with deterministic enforcers and proving context value through blinded 3-arm ablation.
disable-model-invocation: true
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"READ_ONLY","target_entity":"Workspace","requires_state":["workspace-root-open"],"produces_state":["instruction-surface-ablated"],"verification_cmd":"python3 <loaded-skill-directory>/scripts/ablate_audit.py --root <workspace-root>"}'
---

# Patpat Ablate

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

When invoked directly, read the [operating protocol](../patpat-loop/references/operating-protocol.md) in full. Do not load the router.

Read [proof over proxy](../patpat-loop/principles/proof-over-proxy.md) and [learning playbook](../patpat-loop/playbooks/learning.md).

**Core rule: information beats instructions, and mechanical enforcers beat prose.** Every line in an always-on instruction file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/**`) taxes every session and competes for attention. Audit before adding; delete what restates code; convert what can be checked; ablate what remains contested.

## Workflow

1. **Mechanical Inventory & Claim-Level Triage**
   - Run `python3 <loaded-skill-directory>/scripts/ablate_audit.py --root <workspace-root>` (or `--json` for structured output) to measure every instruction surface (`bytes`, `lines`, `~tokens`, ambient vs explicit skill counts across `skills/`, `.claude/skills/`, `.agents/skills/`, `.codex/skills/`, `.cursor/skills/`, and `.gemini/skills/`) and flag always-on root bloat (`> 120` lines or `> 24 KB`), duplicate root files, and excessive ambient skills. Audit `memory-bank/` (when present) and instruction files to flag conflicting notes and stale entries for consolidation or pruning before adding new prose.
   - Classify each rule or paragraph in the target instruction files into one of three buckets:
     - **Restates the codebase** (directory trees, architecture summaries, duplicated CLI flags, obvious conventions) -> **Delete** (point to live code, tests, or `00-workspace-mapper`).
     - **Mechanically enforceable** (naming, imports, schemas, boundary invariants, lint/format, attribution, CI rules) -> **Enforce then Delete** (convert to a compiler/type guard, linter, validator, test, or hook via `patpat-learn`).
     - **Irreducible judgment or operational safety** (hard-to-reverse trade-offs, security/delivery guardrails, non-obvious product invariants) -> **Keep concise** in root, or demote to an explicit on-demand skill (`disable-model-invocation: true`).

2. **Enforce First, Prove Catch, Then Delete Prose**
   - Never delete an operational, security, or behavioral rule on the promise of a future check.
   - Hand off enforcer creation to `patpat-change` or `patpat-learn`. Verify the new check **fails** on a deliberate violation and **passes** on clean code before removing the redundant prose.

3. **Blinded 3-Arm Context Ablation (for contested prose)**
   - When prose survives Step 1 but its real-world value is uncertain, design a paired ablation using [`patpat-eval`](../patpat-eval/SKILL.md) discipline:
     - **Arm A (Full)**: current always-on root + domain docs/rules.
     - **Arm B (Domain-Only)**: minimal root + domain reference docs (removes generic behavioral instructions).
     - **Arm C (Minimal Root)**: minimal root only (workspace map + build/test commands).
   - **Pre-register the prune rule** before running (e.g., prune any section that fails to improve pass rate or introduces a regression across 3 isolated replicates per task, including 1 negative-control task).
   - **Bitter Lesson rule-expiry:** Treat every prose rule as a temporary patch for an older model limitation. Periodically test deleting surviving prose rules on the current frontier model; if deletion does not increase defect rate, delete the rule permanently so instruction surfaces stay lean as models improve.
   - **Transcript file-open audit**: inspect whether agents actually read each referenced file during trials; unread files are dead weight.
   - **Blinded cross-vendor grading**: randomize and swap A/B order across passes to cancel position bias, flag verbosity bias (longer output is not better), and report Intention-to-Treat (ITT) outcomes including timeouts and aborted runs.

4. **Report & Handoff**
   - Return: (a) the `ablate_audit.py` baseline receipt, (b) the 3-bucket claim table (`Delete`, `Enforce-then-Delete`, `Keep-or-Defer`) with exact file/line citations and estimated token savings, and (c) the ablation design or verdict (`PRUNE` / `KEEP` / `INCONCLUSIVE`).
   - Hand authorized deletions and enforcer implementations back to `patpat-loop` (`patpat-change` or `patpat-learn`).

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
