---
name: patpat-inspect
description: Explain repository behavior, ownership, placement, or historical design decisions without editing. Use for how, why, and diagnosis-only questions; not implementation or delivery.
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"READ_ONLY","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["repository-rationale-settled"],"verification_cmd":"git status --short"}'
---

# Patpat Inspect

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

For a bounded read-only question, use this skill and its relevant references. Read the [operating protocol](../patpat-loop/references/operating-protocol.md) in full for uncertainty, sensitive data, or cross-cutting investigation. Reuse already-loaded instructions; skip the router.

Read repository truth and apply the [investigation playbook](../patpat-loop/playbooks/investigation.md). Report with the [how-report contract](references/how-report.md). When explanation clarity needs structure that prose hides, choose the smallest form from [earned representation](../patpat-loop/references/earned-representation.md).

Route read-only requests by intent:

- **Explain & place**: explain how repository behavior works, where it lives, who owns it, which layer it occupies, and any critique that follows that explanation.
- **Disambiguate & reframe (canonical read-only home)**: start from the user's own files and words; list 2–3 candidate problem classes (canonical term + distinguishing sign) when ambiguous; teach the highest-leverage expert terms ranked by build impact (with verified links only—cut any unconfirmed citation); borrow from 2–3 neighboring fields noting where each analogy breaks; name omitted concerns and restate the description cleanly. Hand off to `patpat-architect` only when design or implementation follows; do not create a separate `/reframe` skill.
- **Rationale forensics**: route "why" questions to [rationale forensics](../patpat-loop/playbooks/rationale-forensics.md) and report with the [why-report contract](references/why-report.md)—code anchors first, evidence before narrative, competing hypotheses, and an honest account of material sources used or unavailable. Keep rationale questions in this skill; do not create a separate `/why` skill or call unrelated external connectors to fill the report.
- **Session takeover & catch-up**: route "where did I leave off" / "recall recent work" to [session takeover](../patpat-loop/playbooks/session-takeover.md) (deliver its four-part capsule), and "catch me up" / "what do you need from me" to [catch-up](../patpat-loop/playbooks/catch-up.md).
- **Spec-drift audit**: compare declared symbols, models, and invariants against live source files; report only concrete divergences (missing features, incomplete types, or unapproved architectural shortcuts), or state no drift detected.
- **Blast radius & impact**: trace the one safety-fact a change depends on rather than dumping a caller list (`Grep callers is not the deliverable.`). Climb the certainty ladder and report where it stopped: (1) asserted, (2) `file:line`, (3) walked failure path, (4) ran real shipped code/test that fails loud if wrong, (5) reproduced in running app. Any fact that does not reach ladder step 4 is `unproven`. Hand back compactly: what it does, the one fact + step reached, real risks (`file:line`), cleared, and cheapest check before merge.

For a live resource symptom or a supplied trace, profile, spindump, or heap snapshot, apply [Runtime and Trace Forensics](../patpat-loop/playbooks/investigation.md#runtime-and-trace-forensics) and capture passively. Do not hot-patch, inject, or alter a live process inside this read-only workflow.

Keep the task read-only. Inspect version-control state first when available. Load only the repository instructions, continuity files, code paths, tests, configuration, logs, and runtime state needed to answer the question.

Default to one read-only pass. Use 2-4 parallel read-only explorers only when independent evidence sources are required, then one explainer whose synthesis is the product. Fall back to serial work when isolation is missing. For teach-me questions, the user-facing reply is the layered explanation, not a report about the work.

Verify claims against primary artifacts. State whether each material conclusion is confirmed, inferred, or unknown. Cite files and functions. If a change appears necessary, recommend the smallest safe patch and stop unless the user also requested implementation. Critique uses `Act on` / `Consider` / `Noted` / `Dismissed` only after Explain. Do not open a pull request from inspect.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
