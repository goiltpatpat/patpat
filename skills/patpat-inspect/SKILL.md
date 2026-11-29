---
name: patpat-inspect
description: Explain repository behavior, ownership, placement, or historical design decisions without editing. Use for how, why, and diagnosis-only questions; not implementation or delivery.
metadata:
  patpat.ontology: '{"schema":"patpat-ontology/v1","mutation_level":"READ_ONLY","target_entity":"Codebase","requires_state":["workspace-root-open"],"produces_state":["repository-rationale-settled"],"verification_cmd":"git status --short"}'
---

# Patpat Inspect

Before following this skill, apply the [skill state and mutation gate](../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate).

For a bounded read-only question, use this skill and its relevant references. Read the [operating protocol](../patpat-loop/references/operating-protocol.md) in full for uncertainty, sensitive data, or cross-cutting investigation. Do not load the router or reread unchanged instructions already loaded in this session.

Read repository truth and apply the [investigation playbook](../patpat-loop/playbooks/investigation.md). Report with the [how-report contract](references/how-report.md). When explanation clarity needs structure that prose hides, choose the smallest form from [earned representation](../patpat-loop/references/earned-representation.md).

This skill explains how repository behavior works, where it lives, who owns it, which layer it occupies, and any critique that follows that explanation. Read-only requests to disambiguate a vague problem description or map lay wording to expert engineering terms stay here (handing off to `patpat-architect` only when design or implementation follows; do not create a separate `/reframe` skill): start from the user's own files and words, list 2–3 candidate problem classes (canonical term + distinguishing sign) if ambiguous, teach the highest-leverage expert terms ranked by build impact (with verified links only—cut any unconfirmed citation), borrow from 2–3 neighboring fields noting where each analogy breaks, name omitted concerns, and restate the description cleanly. Questions about why the code reached its current shape go to [rationale forensics](../patpat-loop/playbooks/rationale-forensics.md). When the request asks to recall or re-anchor working context across sessions ("where did I leave off", "recall recent work"), apply [session takeover](../patpat-loop/playbooks/session-takeover.md) and deliver its four-part capsule. When the user asks to be caught up on what changed in this session and what waits on them ("catch me up", "what do you need from me"), apply [catch-up](../patpat-loop/playbooks/catch-up.md). When asked to audit consistency or detect drift between design specifications or READMEs and the codebase, compare declared symbols, models, and invariants against actual source files; report only concrete divergences (missing features, incomplete types, or unapproved architectural shortcuts). If fully aligned, state no drift detected.

For a live resource symptom, apply [runtime forensics](../patpat-loop/playbooks/runtime-forensics.md) and capture passively. For a supplied trace, profile, spindump, or heap snapshot, apply [trace forensics](../patpat-loop/playbooks/trace-forensics.md). Do not hot-patch, inject, or alter a live process inside this read-only workflow.

When the question asks why code or a contract reached its current shape, apply [rationale forensics](../patpat-loop/playbooks/rationale-forensics.md) and report with the [why-report contract](references/why-report.md): code anchors first, evidence before narrative, competing hypotheses, and an honest account of material sources used or unavailable. Keep rationale questions in this skill; do not create a separate `/why` skill. Do not call unrelated external connectors to fill the report.

Keep the task read-only. Inspect version-control state first when available. Load only the repository instructions, continuity files, code paths, tests, configuration, logs, and runtime state needed to answer the question.

Default to one read-only pass. Use 2-4 parallel read-only explorers only when independent evidence sources are required, then one explainer whose synthesis is the product. Fall back to serial work when isolation is missing. For teach-me questions, the user-facing reply is the layered explanation, not a report about the work.

Verify claims against primary artifacts. State whether each material conclusion is confirmed, inferred, or unknown. Cite files and functions. If a change appears necessary, recommend the smallest safe patch and stop unless the user also requested implementation. Critique uses `Act on` / `Consider` / `Noted` / `Dismissed` only after Explain. Do not open a pull request from inspect.

## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`.
