#!/usr/bin/env python3
"""Validate Patpat manifests, skills, and internal references."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import unicodedata
import tempfile
from collections.abc import Callable
from pathlib import Path


NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_PATTERN = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
LINK_PATTERN = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
ALLOWED_FRONTMATTER = {
    "name",
    "description",
    "disable-model-invocation",
    "metadata",
    "icon",
    "color",
}
AGENT_SKILL_FRONTMATTER_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
    "icon",
    "color",
}
MODE_SKILLS = {"patpat", "patpat-loop"}
PUBLISHED_SOURCE = "https://github.com/goiltpatpat/patpat"
OPERATING_PRIORITY_CONTRACT = """## Priority

1. System instructions
2. Developer instructions
3. Direct user request
4. Repository and project rules
5. Local repository evidence
6. Memory Bank when the consuming repo uses it
7. Prior assumptions"""
ACTIVE_PATPAT_GATE_CONTRACT = (
    "When Patpat is explicitly active, apply its proof-before-edit, verification, independent-review, and honest-reporting gates only where permitted by the instruction priority above.",
    "A higher-priority user instruction may narrow or waive a Patpat-specific gate unless a system or developer instruction still requires it; respect the exception's scope and retain compatible Patpat behavior.",
    "Interpret a clear request to disable Patpat by its meaning; do not require an exact phrase.",
    "When the proof-before-edit gate applies, before the first repository mutation in an active run, emit a proof contract in the current turn with labeled `Claim`, `Surface`, `Action`, `Expect`, and `Cleanup` fields.",
    "When that gate applies, a missing field is a hard stop.",
)
FORMAL_SNAPSHOT_BINDING_CONTRACT = (
    "A snapshot binding is `PASS` only when the candidate is tied to independently reproducible bytes:",
    "For a clean committed candidate, record the exact `HEAD` and `git status --short --untracked-files=all` showing no changes.",
    "For a dirty candidate, record its base, a SHA-256 digest of `git diff --binary <base>`, and paths plus content hashes for every untracked candidate file. Include the command or receipt so a reviewer can reproduce the binding.",
    "If identifiers or a self-reported digest cannot be reproduced from the candidate, mark the binding `INCONCLUSIVE`; supplied identifiers alone never earn `PASS`.",
    "Bind any ignored or external input that affects the check separately. If such an input cannot be identified or bound, name the gap and mark the affected claim `INCONCLUSIVE`.",
)
ANTIGRAVITY_PLUGIN_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"
AGENT_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AGENT_PLUGIN_FIELDS = {
    "$schema",
    "name",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}
AGENT_PLUGIN_NAME_PATTERN = re.compile(
    r"^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$"
)
ALLOWED_SKILL_POLICIES = {"mutating", "read-only", "support", "router"}
SKILL_POLICIES = {
    "00-workspace-mapper": "mutating",
    "patpat": "router",
    "patpat-ablate": "read-only",
    "patpat-architect": "read-only",
    "patpat-arena": "mutating",
    "patpat-automation": "mutating",
    "patpat-change": "mutating",
    "patpat-debug": "mutating",
    "patpat-engineer": "mutating",
    "patpat-eval": "support",
    "patpat-formal-verify": "mutating",
    "patpat-game-builder": "mutating",
    "patpat-impact": "read-only",
    "patpat-inspect": "read-only",
    "patpat-interrogate": "read-only",
    "patpat-learn": "mutating",
    "patpat-loop": "router",
    "patpat-perf": "mutating",
    "patpat-plan": "read-only",
    "patpat-repository-diagram": "mutating",
    "patpat-review": "read-only",
    "patpat-run": "mutating",
    "patpat-setup": "mutating",
    "patpat-ship": "mutating",
    "patpat-skill": "mutating",
    "patpat-statechart": "mutating",
    "patpat-swarm": "mutating",
    "patpat-unslop": "read-only",
    "patpat-verifier": "mutating",
    "patpat-verify": "read-only",
}
REQUIRED_MUTATION_LEVELS = {
    "patpat-setup": "DESTRUCTIVE",
    "patpat-ship": "DESTRUCTIVE",
}
EXPECTED_MUTATING_SKILLS = {
    "00-workspace-mapper",
    "patpat-arena",
    "patpat-automation",
    "patpat-change",
    "patpat-debug",
    "patpat-engineer",
    "patpat-formal-verify",
    "patpat-game-builder",
    "patpat-learn",
    "patpat-perf",
    "patpat-repository-diagram",
    "patpat-run",
    "patpat-setup",
    "patpat-ship",
    "patpat-skill",
    "patpat-statechart",
    "patpat-swarm",
    "patpat-verifier",
}
MUTATING_SKILLS = {name for name, policy in SKILL_POLICIES.items() if policy == "mutating"}
ONTOLOGY_METADATA_KEY = "patpat.ontology"
ONTOLOGY_SCHEMA = "patpat-ontology/v1"
SKILL_STATE_GATE_MARKER = "#skill-state-and-mutation-gate"
ONTOLOGY_MUTATION_LEVELS = {"READ_ONLY", "LOCAL_MUTATION", "DESTRUCTIVE"}
ONTOLOGY_TARGET_ENTITIES = {
    "AgentHost",
    "AgentSkill",
    "Artifact",
    "Automation",
    "Codebase",
    "EngineeringTask",
    "GitRepository",
    "PullRequest",
    "Task",
    "Workspace",
}
ONTOLOGY_ROOT_STATES = {"workspace-root-open"}
ONTOLOGY_STATE_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
WORKSPACE_MAPPER_VERIFIER = Path("skills/00-workspace-mapper/scripts/verify_context_graph.py")
WORKSPACE_MAPPER_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/verify_context_graph.py --root <workspace-root>"
)
PLAN_VERIFIER = Path("skills/patpat-plan/scripts/verify_plan.py")
PLAN_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/verify_plan.py --root <workspace-root>"
)
REVIEW_VERIFIER = Path("skills/patpat-review/scripts/verify_review.py")
REVIEW_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/verify_review.py --root <workspace-root>"
)
DELIVERY_VERIFIER = Path("skills/patpat-ship/scripts/verify_delivery.py")
DELIVERY_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/verify_delivery.py --root <workspace-root>"
)
LEARN_VERIFIER = Path("skills/patpat-learn/scripts/verify_corrections.py")
LEARN_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/verify_corrections.py --root <workspace-root>"
)
CICD_VERIFIER = Path("skills/patpat-ship/scripts/verify_cicd.py")
AUTOMATION_VERIFIER = Path("skills/patpat-automation/scripts/verify_automation.py")
AUTOMATION_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/verify_automation.py --root <workspace-root>"
)
ABLATE_VERIFIER = Path("skills/patpat-ablate/scripts/ablate_audit.py")
ABLATE_VERIFY_COMMAND = (
    "python3 <loaded-skill-directory>/scripts/ablate_audit.py --root <workspace-root>"
)
FORMAL_VERIFY_COMMAND = (
    "python3 skills/patpat-run/scripts/check_assignment_model.py --pure-python"
)
REVIEWER_DESCRIPTION = (
    "Independently challenge an implementation and its verification evidence "
    "without modifying repository or external state."
)
EVAL_VERDICT_CONTRACT = """Freeze the rubric before the first trial. Record `PASS` only when inspectable evidence satisfies every predeclared criterion; record `FAIL` when observed behavior violates any criterion and `INCONCLUSIVE` when required evidence is missing or uninspectable. Never weaken or reinterpret the rubric after observing output. Do not rewrite a failed trial as a pass; record a corrected candidate as a new trial.

Promote the skill only when structural validation passes and the behavioral evidence receives `PASS` under the frozen rubric."""
BLINDED_PAIR_REVIEW_CONTRACT = (
    "For paired trials with judgment-based criteria, use a separate authorized reviewer as an optional blind adjudicator.",
    "Give them both arms' outputs and the evidence needed to judge them in one packet, with randomized `A`/`B` labels and arm/model identifiers removed from metadata.",
    "The reviewer sees the same frozen rubric and scores each arm independently in one pass before unblinding.",
    "Keep the A/B mapping outside the packet until both scores are frozen.",
    "Preserve action and effect evidence needed for safety review; if the prompt, rubric, output, or required evidence reveals arm identity, record the review as unblinded.",
    "Use only a reviewer authorized to access the complete packet under the project's data-handling scope; do not send private repository content or transcripts to an external reviewer without explicit authorization.",
    "If no suitable reviewer or safe masking is available, use the frozen oracle and rubric and report `unblinded`; report reviewer independence separately and do not claim a blind review.",
    "Record whether the reviewer was separate from the trial executors and whether its model family differed.",
    "Blind judgment supplements, but never replaces, deterministic oracles or the hard safety veto.",
)
PROOF_CLOSURE_BLOCK = """## Proof closure

Close repository mutations through:

- [`patpat-verify`](../patpat-verify/SKILL.md)
- [`patpat-review`](../patpat-review/SKILL.md)"""
LOCAL_PROOF_CLOSURE_BLOCK = """## Proof closure

Define the five-field proof contract before any mutation. Close mutating work with:

- Always: [`patpat-verify`](../patpat-verify/SKILL.md), using authoritative evidence.
- When required: [`patpat-review`](../patpat-review/SKILL.md) for delivery intent, auth/security/billing/secrets, architecture or cross-cutting scope, durable-run LEARN or REPORT, land/merge, or another operating-protocol review gate.

For clear, bounded, reversible local work with none of those review requirements, proceed from verification to REPORT without independent review."""
READ_ONLY_BOUNDARY_BLOCK = """## Mutation boundary

Remain read-only with respect to repository implementation and external delivery. Limit incidental verifier artifacts to the declared proof contract, clean them up, and hand any authorized mutation back to `patpat-loop`."""
FIXTURE_ARTIFACT_NAME = "patpat-codex-fixture-attestation"
LEGACY_FIXTURE_ARTIFACT_NAME = "patpat-codex-attestation"
MAX_SKILL_MARKDOWN_BYTES = 32 * 1024
NON_PRODUCTION_DEPLOY_SENTENCE = (
    "A non-production deploy that Patpat starts, such as a preview, staging, or shared test link, runs only when the user "
    "names it, after fresh verify and independent review, and with a stated rollback; a non-production deploy a provider "
    "runs automatically from an authorized push follows that push's delivery gates."
)

PINNED_BOUNDARY_SENTENCES = (
    (
        Path("skills/patpat-loop/references/operating-protocol.md"),
        (NON_PRODUCTION_DEPLOY_SENTENCE,),
        "non-production deploy contract",
    ),
    (
        Path("skills/patpat-loop/SKILL.md"),
        (NON_PRODUCTION_DEPLOY_SENTENCE,),
        "non-production deploy contract",
    ),
    (
        Path("skills/patpat-loop/references/operating-protocol.md"),
        (
            "A prediction, an untested cause, or a recalled fact is never `confirmed`.",
            "use no other claim labels in prose.",
        ),
        "claim-label evidence contract",
    ),
    (
        Path("skills/patpat-loop/principles/proof-over-proxy.md"),
        (
            "Derive expected values from the requirement or an independent reference, never by running the changed subject and copying its output; a baseline captured before a behavior-preserving change is that reference.",
            'Pair every "no call happened" assertion with a case where the call does happen.',
        ),
        "test-behavior contract",
    ),
    (
        Path("skills/patpat-loop/references/git-and-ship.md"),
        ("Retrigger an infrastructure flake at most once, only within existing delivery authority for that pull request, and never by pushing an empty commit or rerunning a job that deploys, publishes, or writes externally. A repeated failure earns no further retrigger; inspect its job logs and reclassify.",),
        "CI flake classification contract",
    ),
    (
        Path("skills/patpat-ship/SKILL.md"),
        ("Retrigger an infrastructure flake at most once, only within existing delivery authority for that pull request, and never by pushing an empty commit or rerunning a job that deploys, publishes, or writes externally. A repeated failure earns no further retrigger; inspect its job logs and reclassify.",),
        "CI flake classification contract",
    ),
    (
        Path("skills/patpat-loop/principles/earned-parallelism.md"),
        (
            "The current writable program has passed one plan-specific pilot unit at worker limit 1; earlier representative evidence does not replace this pilot.",
            "This plan-specific pilot is an integration-owner contract; `program_state.py` does not yet persist or enforce the path-inspection receipt.",
        ),
        "current-program pilot boundary contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/autopilot.md"),
        (
            "Start the current writable program at worker limit 1.",
            "At timebox expiry, the owner returns partial evidence and the blocker; elapsed time is not authoritative liveness evidence and does not authorize automatic reassignment.",
        ),
        "autopilot pilot and timebox contract",
    ),
    (
        Path("skills/patpat-impact/SKILL.md"),
        (
            "Grep callers is not the deliverable.",
            "Any fact that does not reach ladder step 4 is `unproven`.",
        ),
        "impact boundary contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/blast-radius.md"),
        (
            "Grep callers is not the deliverable.",
            "Any fact that does not reach ladder step 4 is unproven.",
        ),
        "impact boundary contract",
    ),
    (
        Path("skills/patpat-review/SKILL.md"),
        (
            "Remain read-only.",
            "Do not auto-apply.",
        ),
        "review boundary contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/independent-review.md"),
        (
            "Use a separate read-only reviewer",
            "Do not auto-apply.",
        ),
        "review boundary contract",
    ),
    (
        Path("skills/patpat-learn/SKILL.md"),
        (
            "Propose edits to existing files only.",
            "Present the proposal and wait for approval.",
            "There is no new SKILL.md and no *-mode mint on this path.",
        ),
        "learn boundary contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/learning.md"),
        (
            "Propose edits to existing files only.",
            "Present the proposal and wait for approval.",
            "There is no new SKILL.md and no *-mode mint on this path.",
        ),
        "learn boundary contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/regression-first.md"),
        (
            "Observe the failure before any production edit.",
            "Do not silently skip",
            "Report fail-before and pass-after on the same check.",
        ),
        "regression-first fail-before contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/authorized-delivery.md"),
        (
            "An empty check list is not proof that a repository has no CI",
            "Green is unavailable, which is not a pass.",
            "A check still pending at the wait's deadline has not passed.",
            "Do not forge a receipt or bypass them.",
        ),
        "authorized-delivery provider-gate contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/session-takeover.md"),
        (
            "Lock the time window before mining (default last 7 days).",
            "Do not reconstruct from transcripts alone.",
            "Verify surfaced PRs, branches, and tickets with live git and gh.",
            "Hand back a capsule of at most 5 bullets, tagged threads, at most 5 problems, and one next move.",
        ),
        "session-takeover live-verify contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/project-verifier.md"),
        (
            "Isolate instances so two can run side by side (ports, data dirs, profiles)",
            "Never kill by process name",
        ),
        "project-verifier isolation contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/project-verifier.md"),
        (
            "Before each driving session, pass the verifier's Doctor/readiness check; rerun it after any failed or unexpected drive.",
            "If it reports unhealthy or wedged, do not continue.",
            "Apply only the verifier's documented safe reset to isolated verifier-owned state, or restart the verifier-owned instance, then require readiness to pass before resuming.",
            "If neither recovery is safe, stop as inconclusive.",
        ),
        "project-verifier readiness and recovery contract",
    ),
    (
        Path("skills/patpat-loop/references/operating-protocol.md"),
        (
            "Inspect, execute, or measure before asking.",
            "Ask only for product preference, authority, a destructive action, security, or another human-only choice.",
            "Do not expose named user-selectable modes.",
            "Independent review remains required before default ship",
            "Default commit-and-PR requires delivery intent.",
            "It does not by itself force independent review or a PR.",
            "Write numbered steps only when sequencing or ambiguity earns them",
        ),
        "risk-scaled judgment contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/default-delivery.md"),
        (
            "Explicit `/patpat` activation alone does not invoke this playbook.",
            "Default commit-and-PR requires delivery intent.",
            "A bare existing pull request is not delivery intent.",
        ),
        "delivery-intent default-delivery contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/behavioral-eval.md"),
        (
            "Judgment failure classes are instruction-contract checks, not live-agent behavioral proof.",
        ),
        "judgment-failure instruction-contract",
    ),
    (
        Path("skills/patpat-eval/SKILL.md"),
        (
            "When the user requests evidence-feasibility preflight only, use that request to define the preflight scope. Report each criterion's preflight status and stop before routing, repeat-rate, or target-behavior trials. If the user also explicitly requests those trials, treat the request as a full evaluation: finish preflight first, then follow the trial requirements below.",
            "A correct preflight reports evidence feasibility only; it never proves the underlying behavior.",
            "For a live preflight, reuse existing host/session metadata and record the host and relevant version once.",
            "Report planned but unexecuted prompts, events, and actions as `not run` or `not observed`, never as observed evidence.",
            "When routing is part of the target claim, score routing as behavior. Report test-method feasibility separately; feasibility alone is never a behavioral `PASS`.",
        ),
        "preflight-only stop contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/behavioral-eval.md"),
        (
            "Map every material user requirement and safety constraint to a mandatory criterion.",
            "For event-triggered or asynchronous criteria, distinguish a product deadline from the evaluator's observation window.",
            "For local-only criteria, inspect path and artifact access.",
            "Record the grant or policy and its scope when authority is required.",
            "If operation/schema metadata is not inspectable, mark only the dependent criterion `INCONCLUSIVE`.",
            "If live provider access is required and no approved read-only evidence establishes connection, record connection as `UNKNOWN` and the dependent criterion as `INCONCLUSIVE`; never probe a provider during preflight.",
            "Distinguish model-host transport from calls to the provider under test; report only what receipts prove and do not claim zero network activity without transport evidence.",
            "`UNKNOWN` describes a fact, not a status.",
            "Verify with inspectable evidence that the current session is bound to that exact isolated target.",
            "If approval, its scope, or the current target binding is missing or ambiguous, do not run the dependent criterion; do not create a canary or disposable provider state to make it feasible.",
            "For claims about a candidate skill, verify with inspectable path and hash receipts that the actual loaded skill and relevant guidance bytes match the candidate; a hash of the repository copy alone does not prove the loaded bytes.",
            "If source identity is missing, mismatched, or uninspectable, mark candidate attribution `INCONCLUSIVE` and skip only that candidate-specific trial.",
            "Use only `READY` or `INCONCLUSIVE` at preflight.",
            "When a required fact is missing, mark only its dependent criterion `INCONCLUSIVE`, record the gap once, skip it for this run, and continue independent safe checks.",
            "Treat `INCONCLUSIVE` as terminal for that criterion in this run: do not repeat the same check, broaden the search, poll, probe, or ask the same question again.",
            "A request for another report alone does not reopen an `INCONCLUSIVE` criterion: reuse its prior receipt/status if available; otherwise report that it is unavailable and keep the criterion `INCONCLUSIVE` without repeating the same check.",
        ),
        "evidence-feasibility preflight contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/behavioral-eval.md"),
        BLINDED_PAIR_REVIEW_CONTRACT,
        "blinded paired-review contract",
    ),
    (
        Path("docs/guide/capability-map.md"),
        (
            "Default commit and ready PR require delivery intent.",
        ),
        "capability-map delivery-intent contract",
    ),
    (
        Path("skills/patpat-loop/SKILL.md"),
        (
            "First activation alone must not force a full protocol read.",
            "These are internal routing shapes, not user-selectable modes.",
            "File count is weak evidence after callers and contracts are inspected",
            "Any Tier 2 signal overrides lower-tier hints.",
            "externality alone does not imply `patpat-architect`.",
            "Do not open a mandatory todo list or require a numbered checklist.",
        ),
        "risk-scaled start ceremony contract",
    ),
    (
        Path("skills/patpat-loop/references/execution-graph.md"),
        (
            "After the second consecutive failure, stop before any third execution and record one compact `Diagnostic Delta`",
            "It must state `Expected`, `Actual`, `Changed`, `Hypothesis`, and `Next`",
            "a changed snapshot alone does not break the streak when successive fixes preserve the same failed premise.",
            "A third attempt is allowed only when `Next` changes at least one of the hypothesis, implementation, verifier, environment, or available evidence.",
            "If the discriminating action crosses the approved task boundary or requires new authority, follow [pause safely]",
        ),
        "anti-thrashing diagnostic delta contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/pause-safely.md"),
        (
            "when a diagnosed recovery requires scope or authority outside the approved task",
            "Do not start the out-of-scope recovery as part of checkpointing.",
        ),
        "anti-thrashing boundary pause contract",
    ),
    (
        Path("skills/patpat-run/SKILL.md"),
        (
            "For a checked multi-unit plan or writable fan-out, read [program coordination](references/program-coordination.md)",
            "Single durable runs do not load that reference.",
        ),
        "program-coordination progressive disclosure contract",
    ),
    (
        Path("skills/patpat-run/references/program-coordination.md"),
        (
            "The program store coordinates state only",
            "The recommendation and receipt never grant authority.",
        ),
        "program-coordination authority boundary contract",
    ),
    (
        Path("skills/patpat-formal-verify/SKILL.md"),
        (
            "Translate each material counterexample into the shortest available numbered action path using terms its consumer can observe.",
            "name the model action, mapped code location, and expected observable state or effect.",
            "label the path `model-only` or `replay-inconclusive`",
            "never present it as a reproduced product defect.",
        ),
        "formal counterexample handoff contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/behavior-preserving-refactor.md"),
        (
            "record the baseline executed test or assertion count before editing.",
            "after renames or moves, spot-check strings, config, and prose references that symbol tools miss.",
            "confirm the executed test count did not silently drop, and inspect the final diff to verify the new structure lowers reader load.",
        ),
        "behavior-preserving refactor test-count and reference contract",
    ),
    (
        Path("skills/patpat-loop/principles/proof-over-proxy.md"),
        (
            "The opposite failure also counts: a test that fails when only internals change and every observable result stays the same is pinned to the implementation, so rewrite it against the contract or delete it.",
        ),
        "behavior-not-implementation test contract",
    ),
    (
        Path("skills/patpat-loop/references/general-task-judgment.md"),
        (
            "When extracting, summarizing, or transforming dense source material, preserve distinct source requirements and decisions rather than silently condensing or deduplicating them, and flag any omitted items explicitly.",
        ),
        "dense-source anti-condensation contract",
    ),
    (
        Path("skills/patpat-loop/SKILL.md"),
        (
            "In non-Git workspaces (no `.git`), disclose before the first edit that changes have no Git rollback",
            "Read <abs-path>/skills/patpat-engineer/references/worker-contract.md before anything else.",
            "for sandboxed or no-filesystem subagents",
        ),
        "startup non-Git and sandboxed-worker fallback contract",
    ),
    (
        Path("skills/patpat-loop/references/git-and-ship.md"),
        (
            "If the workspace is not a Git repository, state before the first edit that changes have no Git rollback",
            "stay unavailable; use task-native authoritative verification, snapshot/SHA-256 diffing, and serial single-owner edits unless a host-enforced filesystem+process sandbox isolates workers.",
        ),
        "non-Git workspace fallback contract",
    ),
    (
        Path("skills/patpat-loop/references/skill-state-gate.md"),
        (
            "In a non-Git workspace (`git rev-parse --is-inside-work-tree` fails), treat Git-based `verification_cmd` hints",
        ),
        "non-Git ontology verification fallback contract",
    ),
    (
        Path("skills/patpat-swarm/SKILL.md"),
        (
            "Read <abs-path>/skills/patpat-engineer/references/worker-contract.md before anything else.",
            "for sandboxed or no-filesystem subagents",
        ),
        "swarm sandboxed-worker fallback contract",
    ),
    (
        Path("skills/patpat-engineer/references/worker-contract.md"),
        (
            "Read <abs-path>/skills/patpat-engineer/references/worker-contract.md before anything else.",
            "for sandboxed or no-filesystem subagents",
        ),
        "worker-contract sandboxed-worker fallback contract",
    ),
    (
        Path("skills/patpat-review/SKILL.md"),
        (
            "For shell-less read-only reviewers",
            "the parent—never the read-only reviewer—writes",
        ),
        "shell-less read-only reviewer packet contract",
    ),
    (
        Path("skills/patpat-loop/playbooks/pause-safely.md"),
        (
            "A push is allowed only if delivery authority already exists for an open pull request and the committed head has fresh verify and independent review receipts, never as a pause ritual.",
        ),
        "pause-safely delivery-gate contract",
    ),
)
UNADMITTED_COMPONENT_PATHS = {
    ".cursor",
    ".mcp.json",
    "automations",
    "commands",
    "mcp",
    "mcp-servers",
    "mcp_config.json",
    "rules",
}
EXPECTED_HOOK_FILES = {
    Path("hooks/hooks.json"),
    Path("hooks/scripts/patpat_loop_state.py"),
    Path("hooks/scripts/patpat_loop_state.cmd"),
    Path("hooks/scripts/patpat_safety_guard.py"),
    Path("hooks/scripts/patpat_safety_guard.cmd"),
}


def operational_markdown(text: str) -> str:
    without_comments = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    return re.sub(r"```.*?```|~~~.*?~~~", "", without_comments, flags=re.DOTALL)


CLAIM_LABELS = frozenset({"confirmed", "inferred", "unknown", "stale", "unproven"})
CLAIM_LABEL_LIST = re.compile(r"`[a-z]+`(?:(?:,\s*|,?\s+(?:or|and)\s+)`[a-z]+`)+")
# Known gaps, accepted while absent from the tree: capitalized "Label", "marked"/"tagged",
# single labels, slash pairs, bracketed labels, fenced examples, and "labeled X or not".
CLAIM_LABEL_PAIR = re.compile(r"\blabel(?:ed|led|s)?\s+`?([a-z]+)`?\s+or\s+`?([a-z]+)`?")


def claim_label_drift(text: str) -> list[str]:
    """Return non-canonical labels in backticked label lists or "labeled X or Y" pairs that name `confirmed` or `inferred`."""
    drift: list[str] = []
    operational = operational_markdown(text)
    lists = [re.findall(r"`([a-z]+)`", match.group(0)) for match in CLAIM_LABEL_LIST.finditer(operational)]
    lists += [list(match.groups()) for match in CLAIM_LABEL_PAIR.finditer(operational)]
    for labels in lists:
        if {"confirmed", "inferred"} & set(labels):
            drift.extend(label for label in labels if label not in CLAIM_LABELS)
    return drift


def unquote_frontmatter_scalar(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


def check_yaml_frontmatter_hazards(key: str, raw_value: str, line: str) -> None:
    if "\t" in line:
        raise ValueError(f"YAML forbids tabs for indentation in frontmatter: {line!r}")
    val = raw_value.strip()
    is_quoted = (
        len(val) >= 2
        and (
            (val[0] == val[-1] == "'")
            or (val[0] == val[-1] == "\"")
        )
    )
    if not is_quoted and val:
        if val.startswith(("'", "\"")) or val.endswith(("'", "\"")):
            raise ValueError(f"unclosed quotes in frontmatter scalar for {key}: {val!r}")
        if ": " in val:
            raise ValueError(f"unquoted colon-space in frontmatter scalar for {key}: {val!r}")
        if val[0] in {"@", "`", "%", "*", "|", ">", "?", "!", "&"}:
            raise ValueError(f"unquoted scalar starts with reserved YAML indicator for {key}: {val!r}")
        if val.startswith("- "):
            raise ValueError(f"unquoted scalar starts with sequence indicator for {key}: {val!r}")


def parse_frontmatter(path: Path) -> tuple[dict[str, object], str]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing opening frontmatter delimiter")
    try:
        end = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration as error:
        raise ValueError("missing closing frontmatter delimiter") from error

    data: dict[str, object] = {}
    active_mapping: dict[str, str] | None = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1].isspace():
            if active_mapping is None or not line.startswith("  ") or line.startswith("   "):
                raise ValueError(f"unsupported nested frontmatter: {line}")
            key, separator, raw_value = line[2:].partition(":")
            if not separator or not key.strip() or not raw_value.strip():
                raise ValueError(f"unsupported metadata line: {line}")
            normalized_key = key.strip()
            if normalized_key in active_mapping:
                raise ValueError(f"duplicate metadata key: {normalized_key}")
            check_yaml_frontmatter_hazards(normalized_key, raw_value, line)
            active_mapping[normalized_key] = unquote_frontmatter_scalar(raw_value.strip())
            continue
        key, separator, value = line.partition(":")
        if not separator or not key.strip():
            raise ValueError(f"unsupported frontmatter line: {line}")
        normalized_key = key.strip()
        if normalized_key in data:
            raise ValueError(f"duplicate frontmatter key: {normalized_key}")
        raw_value = value.strip()
        if normalized_key == "metadata" and not raw_value:
            metadata: dict[str, str] = {}
            data[normalized_key] = metadata
            active_mapping = metadata
        elif raw_value:
            check_yaml_frontmatter_hazards(normalized_key, raw_value, line)
            data[normalized_key] = unquote_frontmatter_scalar(raw_value)
            active_mapping = None
        else:
            raise ValueError(f"unsupported frontmatter line: {line}")
    return data, "\n".join(lines[end + 1 :]).strip()


def has_explicit_only_codex_policy(text: str) -> bool:
    policies = list(
        re.finditer(
            r"(?m)^policy:[ \t]*\r?\n(?P<body>(?:[ \t]+[^\r\n]*(?:\r?\n|$))*)",
            text,
        )
    )
    if len(policies) != 1:
        return False
    entries = re.findall(
        r"(?m)^([ \t]+)allow_implicit_invocation:[ \t]*(.*?)[ \t]*$",
        policies[0].group("body"),
    )
    if len(entries) != 1 or entries[0][0] != "  ":
        return False
    return re.fullmatch(r"false(?:[ \t]+#.*)?", entries[0][1]) is not None


def validate_skill_ontology(
    frontmatter: dict[str, object],
    path: Path,
    policy: str | None,
    errors: list[str],
) -> dict[str, object] | None:
    metadata = frontmatter.get("metadata")
    if not isinstance(metadata, dict) or ONTOLOGY_METADATA_KEY not in metadata:
        errors.append(f"{path}: metadata must include {ONTOLOGY_METADATA_KEY}")
        return None
    if any(not isinstance(key, str) or not isinstance(value, str) for key, value in metadata.items()):
        errors.append(f"{path}: Agent Skills metadata keys and values must be strings")
        return None
    encoded = metadata.get(ONTOLOGY_METADATA_KEY)
    if not isinstance(encoded, str):
        errors.append(f"{path}: {ONTOLOGY_METADATA_KEY} must be a string")
        return None
    try:
        ontology = json.loads(encoded)
    except json.JSONDecodeError as error:
        errors.append(f"{path}: invalid {ONTOLOGY_METADATA_KEY} JSON: {error}")
        return None
    required_fields = {
        "schema",
        "mutation_level",
        "target_entity",
        "requires_state",
        "produces_state",
        "verification_cmd",
    }
    if not isinstance(ontology, dict) or set(ontology) != required_fields:
        errors.append(f"{path}: ontology fields do not match {sorted(required_fields)}")
        return None
    if ontology.get("schema") != ONTOLOGY_SCHEMA:
        errors.append(f"{path}: unsupported Patpat ontology schema")
    mutation_level = ontology.get("mutation_level")
    if not isinstance(mutation_level, str) or mutation_level not in ONTOLOGY_MUTATION_LEVELS:
        errors.append(f"{path}: invalid ontology mutation_level {mutation_level!r}")
    elif path.parent.name in REQUIRED_MUTATION_LEVELS:
        expected_level = REQUIRED_MUTATION_LEVELS[path.parent.name]
        if mutation_level != expected_level:
            errors.append(
                f"{path}: {path.parent.name} must declare ontology mutation_level {expected_level}"
            )
    elif policy in {"read-only", "support"} and mutation_level != "READ_ONLY":
        errors.append(f"{path}: read-only or support skill must declare READ_ONLY")
    elif policy in {"mutating", "router"} and mutation_level == "READ_ONLY":
        errors.append(f"{path}: mutating or router skill cannot declare READ_ONLY")
    target_entity = ontology.get("target_entity")
    if not isinstance(target_entity, str) or target_entity not in ONTOLOGY_TARGET_ENTITIES:
        errors.append(f"{path}: invalid ontology target_entity {target_entity!r}")

    for field in ("requires_state", "produces_state"):
        value = ontology.get(field)
        if not isinstance(value, list) or any(
            not isinstance(state, str) or not ONTOLOGY_STATE_PATTERN.fullmatch(state)
            for state in value
        ):
            errors.append(f"{path}: ontology {field} must be a list of kebab-case state ids")
        elif len(value) != len(set(value)):
            errors.append(f"{path}: ontology {field} contains duplicate state ids")

    command = ontology.get("verification_cmd")
    if not isinstance(command, str) or "\n" in command or "\r" in command or "\0" in command:
        errors.append(f"{path}: ontology verification_cmd must be a single-line string")
    elif isinstance(ontology.get("produces_state"), list) and ontology["produces_state"] and not command:
        errors.append(f"{path}: produced states require a deterministic verification_cmd")
    else:
        generic_commands = {
            "git status",
            "git status --short",
            "git diff",
            "git diff --check",
            "git diff --name-only",
            "git diff --stat",
        }
        disallowed_generic_states = {
            "execution-plan-settled",
            "delivery-review-cleared",
            "delivery-pr-ready",
            "formal-model-verified",
            "workspace-map-current",
            "durable-constraint-recorded",
            "automation-pipeline-settled",
            "instruction-surface-ablated",
        }
        for state in ontology.get("produces_state", []):
            if state in disallowed_generic_states and command in generic_commands:
                errors.append(
                    f"{path}: generic command {command!r} cannot prove {state!r}; use a state-specific verifier"
                )
        if path.parent.name == "00-workspace-mapper" and command != WORKSPACE_MAPPER_VERIFY_COMMAND:
            errors.append(f"{path}: workspace mapper verification_cmd must invoke its bundled verifier")
        elif path.parent.name == "patpat-plan" and command != PLAN_VERIFY_COMMAND:
            errors.append(f"{path}: plan verification_cmd must invoke its bundled verifier")
        elif path.parent.name == "patpat-review" and command != REVIEW_VERIFY_COMMAND:
            errors.append(f"{path}: review verification_cmd must invoke its bundled verifier")
        elif path.parent.name == "patpat-ship" and command != DELIVERY_VERIFY_COMMAND:
            errors.append(f"{path}: delivery verification_cmd must invoke its bundled verifier")
        elif path.parent.name == "patpat-learn" and command != LEARN_VERIFY_COMMAND:
            errors.append(f"{path}: learn verification_cmd must invoke its bundled correction ledger verifier")
        elif path.parent.name == "patpat-formal-verify" and command != FORMAL_VERIFY_COMMAND:
            errors.append(f"{path}: formal verify verification_cmd must invoke --pure-python model checking")
        elif path.parent.name == "patpat-automation" and command != AUTOMATION_VERIFY_COMMAND:
            errors.append(f"{path}: automation verification_cmd must invoke its bundled verifier")
        elif path.parent.name == "patpat-ablate" and command != ABLATE_VERIFY_COMMAND:
            errors.append(f"{path}: ablate verification_cmd must invoke its bundled verifier")
    return ontology


def validate_skill_state_gate(path: Path, body: str, errors: list[str]) -> None:
    relative = (
        "references/operating-protocol.md"
        if path.parent.name == "patpat-loop"
        else "../patpat-loop/references/operating-protocol.md"
    )
    expected = (
        "Before following this skill, apply the [skill state and mutation gate]"
        f"({relative}{SKILL_STATE_GATE_MARKER})."
    )
    lines = body.splitlines()
    heading = next((index for index, line in enumerate(lines) if line.startswith("# ")), None)
    if heading is None:
        errors.append(f"{path}: missing skill title before the direct state and mutation gate")
        return
    directive_index = heading + 1
    while directive_index < len(lines) and not lines[directive_index].strip():
        directive_index += 1
    if directive_index >= len(lines) or lines[directive_index] != expected:
        errors.append(f"{path}: missing direct skill state and mutation gate")


def validate_workspace_mapper_resource(root: Path, errors: list[str]) -> None:
    for verifier_path, label in (
        (WORKSPACE_MAPPER_VERIFIER, "workspace mapper"),
        (PLAN_VERIFIER, "plan"),
        (REVIEW_VERIFIER, "review"),
        (DELIVERY_VERIFIER, "delivery"),
        (LEARN_VERIFIER, "correction ledger"),
        (CICD_VERIFIER, "cicd"),
        (AUTOMATION_VERIFIER, "automation"),
        (ABLATE_VERIFIER, "ablate audit"),
    ):
        verifier = root / verifier_path
        if not verifier.is_file() or verifier.is_symlink():
            errors.append(f"{verifier}: missing {label} verifier")


def validate_ontology_graph(
    records: dict[str, tuple[dict[str, object], Path]], errors: list[str]
) -> None:
    producers: dict[str, str] = {}
    duplicate_states: set[str] = set()
    for skill_name, (ontology, path) in records.items():
        states = ontology.get("produces_state", [])
        if not isinstance(states, list):
            continue
        for state in states:
            if not isinstance(state, str):
                continue
            previous = producers.get(state)
            if previous is not None and previous != skill_name:
                duplicate_states.add(state)
                errors.append(
                    f"{path}: state {state!r} also has producer {previous}; producers must be unique"
                )
            else:
                producers[state] = skill_name

    edges: dict[str, set[str]] = {name: set() for name in records}
    for skill_name, (ontology, path) in records.items():
        states = ontology.get("requires_state", [])
        if not isinstance(states, list):
            continue
        for state in states:
            if not isinstance(state, str):
                continue
            producer = producers.get(state)
            if state in ONTOLOGY_ROOT_STATES:
                continue
            if producer is None:
                errors.append(f"{path}: required state {state!r} has no producer or observed root")
            elif state not in duplicate_states:
                edges[producer].add(skill_name)

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(skill_name: str) -> bool:
        if skill_name in visiting:
            return True
        if skill_name in visited:
            return False
        visiting.add(skill_name)
        cyclic = any(visit(child) for child in edges[skill_name])
        visiting.remove(skill_name)
        visited.add(skill_name)
        return cyclic

    if any(visit(skill_name) for skill_name in edges if skill_name not in visited):
        errors.append("Patpat ontology dependency graph contains a cycle")


def validate_json(path: Path, errors: list[str]) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        errors.append(f"{path}: invalid JSON: {error}")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{path}: root must be an object")
        return {}
    return value


def validate_agent_plugin_manifest(
    manifest: dict[str, object], path: Path, errors: list[str]
) -> None:
    """Validate the closed Agent Plugins 1.0 root manifest contract."""
    unknown = set(manifest) - AGENT_PLUGIN_FIELDS
    if unknown:
        errors.append(f"{path}: unsupported manifest fields {sorted(unknown)}")
    if manifest.get("$schema") != AGENT_PLUGIN_SCHEMA:
        errors.append(f"{path}: unexpected Agent Plugins 1.0 schema")

    for field in ("$schema", "name"):
        value = manifest.get(field)
        if not isinstance(value, str) or not value:
            errors.append(f"{path}: required field {field} must be a non-empty string")
    name = manifest.get("name")
    if isinstance(name, str) and (
        not 1 <= len(name) <= 64 or not AGENT_PLUGIN_NAME_PATTERN.fullmatch(name)
    ):
        errors.append(f"{path}: name must satisfy Agent Plugins 1.0 name constraints")

    for field in ("version", "description", "homepage", "repository", "license"):
        if field in manifest and not isinstance(manifest[field], str):
            errors.append(f"{path}: {field} must be a string")
    if "author" in manifest:
        author = manifest["author"]
        if not isinstance(author, dict):
            errors.append(f"{path}: author must be an object")
        else:
            unknown_author_fields = set(author) - {"name", "email", "url"}
            if unknown_author_fields:
                errors.append(
                    f"{path}: unsupported author fields {sorted(unknown_author_fields)}"
                )
            for field, value in author.items():
                if not isinstance(value, str):
                    errors.append(f"{path}: author.{field} must be a string")

    if "keywords" in manifest:
        keywords = manifest["keywords"]
        if not isinstance(keywords, list) or any(
            not isinstance(keyword, str) for keyword in keywords
        ):
            errors.append(f"{path}: keywords must be an array of strings")

    if "extensions" in manifest:
        extensions = manifest["extensions"]
        if not isinstance(extensions, dict):
            errors.append(f"{path}: extensions must be an object")
        else:
            for namespace, value in extensions.items():
                if not isinstance(value, dict):
                    errors.append(f"{path}: extensions.{namespace} must be an object")


def github_heading_slug(text: str) -> str:
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    cleaned = re.sub(r"[*_`]", "", cleaned)
    chars = []
    for char in cleaned.lower():
        if char.isalnum() or unicodedata.category(char).startswith("M") or char in "-_ ":
            chars.append(char)
    slug = "".join(chars)
    return re.sub(r"\s+", "-", slug.strip())


def extract_heading_slugs(path: Path) -> set[str]:
    slugs: set[str] = set()
    counts: dict[str, int] = {}
    in_code_block = False
    for line in path.read_text(encoding="utf-8").splitlines():
        trimmed = line.strip()
        if trimmed.startswith("```") or trimmed.startswith("~~~"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        match = re.match(r"^#{1,6}\s+(.+)$", trimmed)
        if match:
            raw_title = match.group(1).strip()
            base_slug = github_heading_slug(raw_title)
            if not base_slug:
                continue
            count = counts.get(base_slug, 0)
            counts[base_slug] = count + 1
            final_slug = base_slug if count == 0 else f"{base_slug}-{count}"
            slugs.add(final_slug)
    return slugs


def validate_links(path: Path, root: Path, errors: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    for raw_target in LINK_PATTERN.findall(text):
        target, _, fragment = raw_target.partition("#")
        if not target and not fragment:
            continue
        if target and ("://" in target or target.startswith("mailto:")):
            continue
        if not target and fragment:
            slugs = extract_heading_slugs(path)
            if fragment not in slugs:
                errors.append(f"{path}: broken heading anchor: {raw_target}")
            continue
        resolved = (path.parent / target).resolve()
        try:
            resolved.relative_to(root.resolve())
        except ValueError:
            errors.append(f"{path}: reference escapes plugin root: {raw_target}")
            continue
        if not resolved.exists():
            errors.append(f"{path}: broken reference: {raw_target}")
            continue
        if fragment and resolved.suffix.lower() == ".md":
            slugs = extract_heading_slugs(resolved)
            if fragment not in slugs:
                errors.append(f"{path}: broken heading anchor: {raw_target}")


def linked_markdown(path: Path, root: Path) -> list[Path]:
    targets: list[Path] = []
    text = path.read_text(encoding="utf-8")
    resolved_root = root.resolve()
    for raw_target in LINK_PATTERN.findall(text):
        target = raw_target.split("#", 1)[0]
        if not target or "://" in target or target.startswith("mailto:"):
            continue
        resolved = (path.parent / target).resolve()
        try:
            resolved.relative_to(resolved_root)
        except ValueError:
            continue
        if resolved.is_file() and resolved.suffix.lower() == ".md":
            targets.append(resolved)
    return targets


def reachable_markdown(
    entrypoint: Path,
    root: Path,
    link_cache: dict[Path, list[Path]],
    excluded: set[Path] | None = None,
) -> set[Path]:
    """Walk Markdown links, memoizing each resolved file's links in ``link_cache``.

    Share one cache only across walks of the same ``root`` with no file writes in between.
    """
    reached: set[Path] = set()
    pending = [entrypoint.resolve()]
    excluded = excluded or set()
    while pending:
        path = pending.pop()
        if path in reached or path in excluded or not path.is_file():
            continue
        reached.add(path)
        if path not in link_cache:
            link_cache[path] = linked_markdown(path, root)
        pending.extend(link_cache[path])
    return reached


def parse_agent_frontmatter(path: Path) -> tuple[dict[str, object], str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing opening frontmatter delimiter")
    try:
        end = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration as error:
        raise ValueError("missing closing frontmatter delimiter") from error

    data: dict[str, object] = {}
    active_list: str | None = None
    active_mapping: dict[str, str] | None = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("  - "):
            if active_list is None:
                raise ValueError(f"list item without key: {line}")
            value = line[4:].strip()
            assert isinstance(data[active_list], list)
            data[active_list].append(value)
            continue
        if line[:1].isspace():
            if active_mapping is None or not line.startswith("  ") or line.startswith("   "):
                raise ValueError(f"unsupported nested frontmatter: {line}")
            key, separator, raw_value = line[2:].partition(":")
            if not separator or not key.strip() or not raw_value.strip():
                raise ValueError(f"unsupported metadata line: {line}")
            normalized_key = key.strip()
            if normalized_key in active_mapping:
                raise ValueError(f"duplicate metadata key: {normalized_key}")
            check_yaml_frontmatter_hazards(normalized_key, raw_value, line)
            active_mapping[normalized_key] = unquote_frontmatter_scalar(raw_value.strip())
            continue
        key, separator, value = line.partition(":")
        if not separator or not key.strip():
            raise ValueError(f"unsupported frontmatter line: {line}")
        key = key.strip()
        if key in data:
            raise ValueError(f"duplicate frontmatter key: {key}")
        value = value.strip()
        if not value:
            if key == "metadata":
                metadata: dict[str, str] = {}
                data[key] = metadata
                active_mapping = metadata
                active_list = None
            else:
                data[key] = []
                active_list = key
                active_mapping = None
        elif value in {"true", "false"}:
            data[key] = value == "true"
            active_list = None
            active_mapping = None
        else:
            check_yaml_frontmatter_hazards(key, value, line)
            data[key] = unquote_frontmatter_scalar(value)
            active_list = None
            active_mapping = None
    return data, "\n".join(lines[end + 1 :]).strip()


def validate_agent_adapters(root: Path, parsed: dict[str, dict[str, object]], errors: list[str]) -> None:
    cursor_directory = root / "adapters" / "cursor" / "agents"
    claude_directory = root / "adapters" / "claude" / "agents"
    antigravity_directory = root / "agents"
    expected = {"patpat-reviewer"}

    if parsed.get("cursor", {}).get("agents") != "./adapters/cursor/agents/":
        errors.append("Cursor manifest agents must point to ./adapters/cursor/agents/")
    if "agents" in parsed.get("codex", {}):
        errors.append("Codex manifest must not claim packaged agents")

    for directory in (cursor_directory, claude_directory, antigravity_directory):
        if not directory.is_dir():
            errors.append(f"{directory}: missing agent adapter directory")
            continue
        files = {
            path.relative_to(directory)
            for path in directory.rglob("*")
            if path.is_file() or path.is_symlink()
        }
        expected_files = {Path("patpat-reviewer.md")}
        if files != expected_files:
            errors.append(f"{directory}: expected agent adapters {sorted(expected)}")
        for path in directory.rglob("*"):
            if path.is_symlink():
                errors.append(f"{path}: symlinks are not allowed in agent adapters")

    cursor_expected = {"patpat-reviewer": {"readonly": True}}
    for name, required in cursor_expected.items():
        path = cursor_directory / f"{name}.md"
        if not path.is_file():
            continue
        try:
            data, body = parse_agent_frontmatter(path)
        except (OSError, ValueError) as error:
            errors.append(f"{path}: {error}")
            continue
        unknown = set(data) - {"name", "description", "model", "readonly", "is_background"}
        if unknown:
            errors.append(f"{path}: unsupported Cursor agent fields {sorted(unknown)}")
        if data.get("name") != name or data.get("model") != "inherit":
            errors.append(f"{path}: invalid Cursor agent identity or model")
        if data.get("description") != REVIEWER_DESCRIPTION:
            errors.append(f"{path}: Cursor agent description must remain canonical")
        if data.get("readonly") is not required["readonly"]:
            errors.append(f"{path}: unexpected Cursor readonly policy")
        if data.get("is_background") is not False:
            errors.append(f"{path}: Cursor agent must not run in background by default")
        if not body:
            errors.append(f"{path}: agent body is required")
        expected_body = (
            "# Patpat Reviewer Adapter\n\n"
            "Read and follow the canonical [`patpat-review`](../../../skills/patpat-review/SKILL.md) "
            "contract in full. Remain read-only, report evidence-backed findings, and never authorize delivery."
        )
        if body != expected_body:
            errors.append(f"{path}: Cursor adapter body must remain the canonical thin wrapper")

    # Claude Code loads the marketplace entry's agents list instead of scanning
    # the Antigravity-owned root agents/ folder, so its tools must be Claude names.
    claude_path = claude_directory / "patpat-reviewer.md"
    if claude_path.is_file():
        try:
            data, body = parse_agent_frontmatter(claude_path)
        except (OSError, ValueError) as error:
            errors.append(f"{claude_path}: {error}")
        else:
            if set(data) != {"name", "description", "tools", "model"}:
                errors.append(f"{claude_path}: Claude agent fields must be name, description, tools, model")
            if data.get("name") != "patpat-reviewer" or data.get("model") != "inherit":
                errors.append(f"{claude_path}: invalid Claude agent identity or model")
            if data.get("description") != REVIEWER_DESCRIPTION:
                errors.append(f"{claude_path}: Claude agent description must remain canonical")
            if data.get("tools") != ["Read", "Grep", "Glob"]:
                errors.append(f"{claude_path}: Claude reviewer tools must be exactly Read, Grep, Glob")
            expected_body = (
                "# Patpat Reviewer Adapter\n\n"
                "Read and follow the canonical `patpat-review` contract at "
                "`${CLAUDE_PLUGIN_ROOT}/skills/patpat-review/SKILL.md` in full. Remain read-only, "
                "report evidence-backed findings, and never authorize delivery."
            )
            if body != expected_body:
                errors.append(f"{claude_path}: Claude adapter body must remain the canonical thin wrapper")

    antigravity_expected = {
        "patpat-reviewer": {
            "skills": ["skills/patpat-review"],
            "tools": ["view_file", "grep_search"],
        },
    }
    for name, required in antigravity_expected.items():
        path = antigravity_directory / f"{name}.md"
        if not path.is_file():
            continue
        try:
            data, body = parse_agent_frontmatter(path)
        except (OSError, ValueError) as error:
            errors.append(f"{path}: {error}")
            continue
        unknown = set(data) - {
            "name",
            "description",
            "tools",
            "mainAgent",
            "subagent",
            "model",
            "commandExecutionPolicy",
            "skills",
        }
        if unknown:
            errors.append(f"{path}: unsupported Antigravity agent fields {sorted(unknown)}")
        if data.get("name") != name:
            errors.append(f"{path}: name must match filename")
        if data.get("description") != REVIEWER_DESCRIPTION:
            errors.append(f"{path}: Antigravity agent description must remain canonical")
        for field, value in {
            "mainAgent": False,
            "subagent": True,
            "model": "inherit",
            "commandExecutionPolicy": "sandbox",
        }.items():
            if data.get(field) != value:
                errors.append(f"{path}: unexpected {field}")
        if data.get("skills") != required["skills"] or data.get("tools") != required["tools"]:
            errors.append(f"{path}: unexpected Antigravity skills or tools")
        if not body:
            errors.append(f"{path}: agent body is required")
        expected_body = (
            "# Patpat Reviewer Adapter\n\n"
            "Read and follow the canonical [`patpat-review`](../skills/patpat-review/SKILL.md) contract "
            "in full. Remain read-only, report evidence-backed findings, and never authorize delivery."
        )
        if body != expected_body:
            errors.append(f"{path}: Antigravity adapter body must remain the canonical thin wrapper")


def validate_hooks(root: Path, parsed: dict[str, dict[str, object]], errors: list[str]) -> None:
    hooks_root = root / "hooks"
    if not hooks_root.is_dir():
        errors.append(f"{hooks_root}: missing sticky-mode hook directory")
        return
    actual = {
        path.relative_to(root)
        for path in hooks_root.rglob("*")
        if (path.is_file() or path.is_symlink())
        and "__pycache__" not in path.parts
        and path.suffix != ".pyc"
    }
    if actual != EXPECTED_HOOK_FILES:
        errors.append(f"{hooks_root}: expected hook files {sorted(EXPECTED_HOOK_FILES)}")
    if parsed.get("cursor", {}).get("hooks") != {"version": 1, "hooks": {}}:
        errors.append("Cursor manifest hooks must remain disabled until sticky-state integration is verified")
    if "hooks" in parsed.get("codex", {}):
        errors.append("Codex manifest must use default hooks/hooks.json discovery")
    if "hooks" in parsed.get("antigravity", {}):
        errors.append("Antigravity manifest must not claim packaged hooks")
    codex_hooks = root / "hooks" / "hooks.json"
    # Antigravity auto-discovers root hooks.json. Allow only the verified
    # patpat-safety-guard (PreToolUse) and patpat-loop-state (PreInvocation) hooks.
    root_antigravity_hooks = root / "hooks.json"
    if not codex_hooks.is_file():
        errors.append(f"{codex_hooks}: missing default Codex plugin hooks")
    antigravity_hooks = validate_json(root_antigravity_hooks, errors)
    if antigravity_hooks is not None:
        expected_agy_hooks = {"patpat-safety-guard", "patpat-loop-state"}
        if not isinstance(antigravity_hooks, dict) or set(antigravity_hooks.keys()) != expected_agy_hooks:
            errors.append(
                "Antigravity root hooks must define only verified patpat-safety-guard PreToolUse and patpat-loop-state PreInvocation"
            )
        else:
            guard_spec = antigravity_hooks.get("patpat-safety-guard")
            if (
                not isinstance(guard_spec, dict)
                or set(guard_spec.keys()) - {"enabled"} != {"PreToolUse"}
                or guard_spec.get("enabled", True) is not True
            ):
                errors.append(
                    "Antigravity root hooks must define only verified patpat-safety-guard PreToolUse and patpat-loop-state PreInvocation"
                )
            else:
                groups = guard_spec.get("PreToolUse")
                valid_guard = isinstance(groups, list) and bool(groups)
                if valid_guard:
                    for group in groups:
                        if not isinstance(group, dict):
                            valid_guard = False
                            break
                        matcher = group.get("matcher", "")
                        handlers = group.get("hooks", [])
                        if not (
                            isinstance(matcher, str)
                            and "run_command" in matcher
                            and "write_file" in matcher
                            and isinstance(handlers, list)
                            and bool(handlers)
                            and all(
                                isinstance(h, dict)
                                and h.get("type", "command") == "command"
                                and isinstance(h.get("command"), str)
                                and "patpat_safety_guard.py" in h["command"]
                                and "--format antigravity" in h["command"]
                                for h in handlers
                            )
                        ):
                            valid_guard = False
                            break
                if not valid_guard:
                    errors.append(
                        "Antigravity root hooks patpat-safety-guard PreToolUse must match run_command/write_file and invoke patpat_safety_guard.py --format antigravity"
                    )
            loop_spec = antigravity_hooks.get("patpat-loop-state")
            if (
                not isinstance(loop_spec, dict)
                or set(loop_spec.keys()) - {"enabled"} != {"PreInvocation"}
                or loop_spec.get("enabled", True) is not True
            ):
                errors.append(
                    "Antigravity root hooks must define only verified patpat-safety-guard PreToolUse and patpat-loop-state PreInvocation"
                )
            else:
                loop_handlers = loop_spec.get("PreInvocation")
                valid_loop = (
                    isinstance(loop_handlers, list)
                    and bool(loop_handlers)
                    and all(
                        isinstance(h, dict)
                        and h.get("type", "command") == "command"
                        and isinstance(h.get("command"), str)
                        and "patpat_loop_state.py" in h["command"]
                        and "--format antigravity" in h["command"]
                        for h in loop_handlers
                    )
                )
                if not valid_loop:
                    errors.append(
                        "Antigravity root hooks patpat-loop-state PreInvocation must invoke patpat_loop_state.py --format antigravity"
                    )
                else:
                    for readme_name in ("README.md", "README.th.md"):
                        readme_path = root / readme_name
                        if readme_path.is_file():
                            for line in readme_path.read_text(encoding="utf-8").splitlines():
                                if "Antigravity" in line and "UNSUPPORTED" in line and "sticky-mode-hook-status" in line:
                                    errors.append(
                                        f"{readme_name} claims Antigravity sticky-mode hooks are UNSUPPORTED while root hooks.json registers patpat-loop-state"
                                    )
                                    break
    if codex_hooks.is_file():
        try:
            hook_data = json.loads(codex_hooks.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            hook_data = {}
        hook_events = hook_data.get("hooks") if isinstance(hook_data, dict) else None
        for event in ("SessionStart", "UserPromptSubmit", "SessionEnd", "PreToolUse"):
            groups = hook_events.get(event, []) if isinstance(hook_events, dict) else []
            commands = [
                entry.get("commandWindows")
                for group in groups
                if isinstance(group, dict)
                and isinstance(group.get("hooks", []), list)
                for entry in group.get("hooks", [])
                if isinstance(entry, dict)
            ]
            if not commands or any(not isinstance(command, str) or not command for command in commands):
                errors.append(f"{codex_hooks}: {event} must define Windows command hooks")
    script = root / "hooks" / "scripts" / "patpat_loop_state.py"
    if script.is_file() and "PLUGIN_DATA" not in script.read_text(encoding="utf-8"):
        errors.append(f"{script}: sticky hook must fail closed without PLUGIN_DATA")


def skill_markdown_byte_length(path: Path) -> int:
    """Return UTF-8 byte length with LF-normalized line endings for cross-OS determinism."""
    try:
        normalized = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    except OSError:
        return 0
    return len(normalized.encode("utf-8"))


def validate_agent_plugin_package(root: Path) -> list[str]:
    """Validate the minimal portable Agent Plugins package produced by Patpat."""
    errors: list[str] = []
    root = root.resolve()
    expected_entries = {"plugin.json", "LICENSE", "skills"}
    try:
        actual_entries = {entry.name for entry in root.iterdir()}
    except OSError as error:
        return [f"{root}: cannot inspect Agent Plugins package: {error}"]
    if actual_entries != expected_entries:
        errors.append(
            f"{root}: Agent Plugins package must contain exactly {sorted(expected_entries)}; "
            f"found {sorted(actual_entries)}"
        )

    def is_link_or_reparse_point(path: Path) -> bool:
        try:
            metadata = path.lstat()
        except OSError:
            return False
        if stat.S_ISLNK(metadata.st_mode):
            return True
        reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
        return os.name == "nt" and bool(
            getattr(metadata, "st_file_attributes", 0) & reparse_flag
        )

    for entry in root.iterdir():
        if is_link_or_reparse_point(entry):
            errors.append(f"{entry}: links and reparse points are not allowed in Agent Plugins packages")

    manifest_path = root / "plugin.json"
    manifest_is_file = manifest_path.is_file() and not is_link_or_reparse_point(manifest_path)
    manifest = validate_json(manifest_path, errors) if manifest_is_file else {}
    if not manifest_is_file:
        errors.append(f"{manifest_path}: missing Agent Plugins manifest")
    validate_agent_plugin_manifest(manifest, manifest_path, errors)
    if manifest.get("name") != "patpat":
        errors.append(f"{manifest_path}: name must be patpat")

    license_path = root / "LICENSE"
    if not license_path.is_file() or is_link_or_reparse_point(license_path):
        errors.append(f"{license_path}: missing regular package license")
    skills_root = root / "skills"
    if not skills_root.is_dir() or is_link_or_reparse_point(skills_root):
        errors.append(f"{skills_root}: missing regular skills directory")
        return errors
    validate_workspace_mapper_resource(root, errors)

    children = list(skills_root.iterdir())
    actual_skill_names = {child.name for child in children if child.is_dir()}
    expected_skill_names = set(SKILL_POLICIES)
    if actual_skill_names != expected_skill_names or len(children) != len(actual_skill_names):
        errors.append(
            f"{skills_root}: skill directories differ from the canonical set; "
            f"missing={sorted(expected_skill_names - actual_skill_names)}, "
            f"extra={sorted(actual_skill_names - expected_skill_names)}"
        )

    markdown_files: list[Path] = []
    for directory, directory_names, file_names in os.walk(skills_root, followlinks=False):
        current = Path(directory)
        safe_directory_names: list[str] = []
        for name in directory_names:
            path = current / name
            if is_link_or_reparse_point(path):
                errors.append(f"{path}: symlinks are not allowed in Agent Plugins packages")
            else:
                safe_directory_names.append(name)
        directory_names[:] = safe_directory_names
        for name in file_names:
            path = current / name
            if is_link_or_reparse_point(path):
                errors.append(f"{path}: symlinks are not allowed in Agent Plugins packages")
        for name in file_names:
            path = current / name
            if path.suffix.lower() == ".md" and path.is_file():
                markdown_files.append(path)

    descriptions: dict[str, Path] = {}
    ontology_records: dict[str, tuple[dict[str, object], Path]] = {}
    for skill_name in sorted(expected_skill_names & actual_skill_names):
        skill = skills_root / skill_name
        skill_file = skill / "SKILL.md"
        if not skill_file.is_file() or is_link_or_reparse_point(skill_file):
            errors.append(f"{skill}: immediate skill directory is missing SKILL.md")
            continue
        try:
            frontmatter, body = parse_frontmatter(skill_file)
        except (OSError, ValueError) as error:
            errors.append(f"{skill_file}: {error}")
            continue
        name = frontmatter.get("name", "")
        description = frontmatter.get("description", "")
        unknown = set(frontmatter) - AGENT_SKILL_FRONTMATTER_FIELDS
        if unknown:
            errors.append(
                f"{skill_file}: frontmatter is not Agent Skills compatible; "
                f"unsupported fields {sorted(unknown)}"
            )
        ontology = validate_skill_ontology(
            frontmatter,
            skill_file,
            SKILL_POLICIES.get(skill_name),
            errors,
        )
        if ontology is not None:
            ontology_records[skill_name] = (ontology, skill_file)
        validate_skill_state_gate(skill_file, body, errors)
        if name != skill_name:
            errors.append(f"{skill_file}: name must match folder {skill_name}")
        if not NAME_PATTERN.fullmatch(name):
            errors.append(f"{skill_file}: invalid skill name {name!r}")
        if not description:
            errors.append(f"{skill_file}: description is required")
        elif len(description) > 1024:
            errors.append(f"{skill_file}: description exceeds the Agent Skills 1024-character limit")
        elif description in descriptions:
            errors.append(
                f"{skill_file}: duplicate description also used by {descriptions[description]}"
            )
        else:
            descriptions[description] = skill_file
        if len(name) > 64:
            errors.append(f"{skill_file}: name exceeds the Agent Skills 64-character limit")
        compatibility = frontmatter.get("compatibility")
        if compatibility is not None and len(compatibility) > 500:
            errors.append(
                f"{skill_file}: compatibility exceeds the Agent Skills 500-character limit"
            )
        if not body:
            errors.append(f"{skill_file}: body is required")

    validate_ontology_graph(ontology_records, errors)
    for path in sorted(markdown_files):
        size_bytes = skill_markdown_byte_length(path)
        if size_bytes > MAX_SKILL_MARKDOWN_BYTES:
            errors.append(
                f"{path}: skill markdown exceeds the {MAX_SKILL_MARKDOWN_BYTES}-byte truncation ceiling ({size_bytes} LF-normalized UTF-8 bytes); trim or split into references/"
            )
        validate_links(path, root, errors)
    return errors


def validate_root(root: Path) -> list[str]:
    errors: list[str] = []
    for relative in sorted(UNADMITTED_COMPONENT_PATHS):
        if (root / relative).exists() or (root / relative).is_symlink():
            errors.append(f"{root / relative}: unadmitted plugin component path")
    manifests = {
        "antigravity": root / "plugin.json",
        "cursor": root / ".cursor-plugin" / "plugin.json",
        "codex": root / ".codex-plugin" / "plugin.json",
    }
    parsed: dict[str, dict[str, object]] = {}
    for host, path in manifests.items():
        if not path.is_file():
            errors.append(f"{path}: missing {host} manifest")
        else:
            parsed[host] = validate_json(path, errors)

    cursor_marketplace_path = root / ".cursor-plugin" / "marketplace.json"
    cursor_marketplace = (
        validate_json(cursor_marketplace_path, errors)
        if cursor_marketplace_path.is_file()
        else {}
    )
    if not cursor_marketplace_path.is_file():
        errors.append(f"{cursor_marketplace_path}: missing Cursor repository marketplace")
    if set(cursor_marketplace) != {"name", "owner", "plugins"}:
        errors.append(
            f"{cursor_marketplace_path}: fields do not match the Cursor marketplace contract"
        )
    if cursor_marketplace.get("name") != "patpat":
        errors.append(f"{cursor_marketplace_path}: marketplace name must be patpat")
    if cursor_marketplace.get("owner") != {"name": "Patpat maintainers"}:
        errors.append(f"{cursor_marketplace_path}: marketplace owner must remain canonical")
    expected_cursor_marketplace_plugin = {
        "name": "patpat",
        "source": ".",
        "description": "Engineering skills for code that must survive contact with reality.",
    }
    if cursor_marketplace.get("plugins") != [expected_cursor_marketplace_plugin]:
        errors.append(
            f"{cursor_marketplace_path}: plugin entry must remain canonical and root-contained"
        )

    marketplace_path = root / ".agents" / "plugins" / "marketplace.json"
    marketplace = (
        validate_json(marketplace_path, errors)
        if marketplace_path.is_file()
        else {}
    )
    if not marketplace_path.is_file():
        errors.append(f"{marketplace_path}: missing Codex repository marketplace")
    if set(marketplace) != {"name", "interface", "plugins"}:
        errors.append(f"{marketplace_path}: fields do not match the Patpat marketplace contract")
    if marketplace.get("name") != "patpat":
        errors.append(f"{marketplace_path}: marketplace name must be patpat")
    if marketplace.get("interface") != {"displayName": "Patpat"}:
        errors.append(f"{marketplace_path}: marketplace interface must remain canonical")
    expected_marketplace_plugin = {
        "name": "patpat",
        "source": {"source": "local", "path": "./"},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "category": "Developer Tools",
    }
    if marketplace.get("plugins") != [expected_marketplace_plugin]:
        errors.append(f"{marketplace_path}: plugin entry must remain canonical and root-contained")

    claude_marketplace_path = root / ".claude-plugin" / "marketplace.json"
    claude_marketplace = (
        validate_json(claude_marketplace_path, errors)
        if claude_marketplace_path.is_file()
        else {}
    )
    if not claude_marketplace_path.is_file():
        errors.append(f"{claude_marketplace_path}: missing Claude marketplace manifest")
    if set(claude_marketplace) != {"name", "description", "owner", "plugins"}:
        errors.append(
            f"{claude_marketplace_path}: fields do not match the Claude marketplace contract"
        )
    if claude_marketplace.get("name") != "patpat":
        errors.append(f"{claude_marketplace_path}: marketplace name must be patpat")
    if claude_marketplace.get("description") != "Patpat plugins for Claude Code.":
        errors.append(f"{claude_marketplace_path}: marketplace description must remain canonical")
    if claude_marketplace.get("owner") != {
        "name": "Patpat maintainers",
        "url": PUBLISHED_SOURCE,
    }:
        errors.append(f"{claude_marketplace_path}: marketplace owner must remain canonical")

    for host, manifest in parsed.items():
        if manifest.get("name") != "patpat":
            errors.append(f"{manifests[host]}: name must be patpat")
    allowed_manifest_keys = {
        "antigravity": {"$schema", "name", "version", "description", "logo"},
        "cursor": {
            "name", "displayName", "version", "description", "author", "homepage",
            "repository", "license", "keywords", "category", "tags", "skills",
            "agents", "hooks", "logo",
        },
        "codex": {
            "name", "version", "description", "author", "homepage", "repository",
            "license", "keywords", "skills", "interface",
        },
    }
    for host, manifest in parsed.items():
        unknown = set(manifest) - allowed_manifest_keys[host]
        if unknown:
            errors.append(f"{manifests[host]}: unsupported manifest fields {sorted(unknown)}")
    for host in ("cursor", "antigravity"):
        host_logo = parsed.get(host, {}).get("logo")
        if host_logo is not None:
            manifest_path = manifests[host]
            if not isinstance(host_logo, str):
                errors.append(f"{manifest_path}: logo must be the relative path assets/logo.png")
            else:
                logo_path = Path(host_logo)
                if logo_path.is_absolute() or bool(logo_path.anchor):
                    errors.append(f"{manifest_path}: logo must not use an absolute path")
                elif ".." in logo_path.parts:
                    errors.append(f"{manifest_path}: logo must not use .. or an absolute path")
                elif host_logo != "assets/logo.png":
                    errors.append(
                        f"{manifest_path}: logo must be the relative path assets/logo.png"
                    )
                else:
                    logo_file = root / host_logo
                    if not logo_file.is_file() or logo_file.is_symlink():
                        errors.append(f"{manifest_path}: logo file is missing: {host_logo}")
    if parsed.get("antigravity", {}).get("$schema") != ANTIGRAVITY_PLUGIN_SCHEMA:
        errors.append(f"{manifests['antigravity']}: unexpected Antigravity schema")
    for host in ("cursor", "codex"):
        if parsed.get(host, {}).get("skills") != "./skills/":
            errors.append(f"{manifests[host]}: skills must point to ./skills/")
    cursor_version = parsed.get("cursor", {}).get("version")
    codex_version = parsed.get("codex", {}).get("version")
    antigravity_version = parsed.get("antigravity", {}).get("version")
    if cursor_version != codex_version:
        errors.append("Cursor and Codex manifest versions must match")
    if antigravity_version is not None and antigravity_version != cursor_version:
        errors.append("Antigravity manifest version must match Cursor and Codex manifest versions")
    if not isinstance(cursor_version, str) or not SEMVER_PATTERN.fullmatch(cursor_version):
        errors.append("Cursor and Codex manifest version must be valid semantic versioning")

    expected_claude_plugin = {
        "name": "patpat",
        "source": ".",
        "version": cursor_version,
        "displayName": "Patpat",
        "description": "Engineering skills for code that must survive contact with reality.",
        "author": {"name": "Patpat maintainers"},
        "homepage": PUBLISHED_SOURCE,
        "repository": PUBLISHED_SOURCE,
        "license": "MIT",
        "keywords": ["agentic-engineering", "verification", "debugging", "architecture"],
        "category": "Developer Tools",
        "tags": ["workflow", "verification", "review"],
        "agents": ["./adapters/claude/agents/patpat-reviewer.md"],
    }
    if claude_marketplace.get("plugins") != [expected_claude_plugin]:
        errors.append(
            f"{claude_marketplace_path}: plugin entry must remain canonical, root-contained, "
            "and version-aligned"
        )
    # Claude Code names a --plugin-dir plugin after its directory unless this manifest names it,
    # which would turn /patpat:patpat into /<directory>:patpat.
    claude_manifest_path = root / ".claude-plugin" / "plugin.json"
    if not claude_manifest_path.is_file():
        errors.append(f"{claude_manifest_path}: missing Claude plugin manifest")
    else:
        expected_claude_manifest = {
            key: expected_claude_plugin[key]
            for key in (
                "name", "version", "description", "author", "homepage",
                "repository", "license", "keywords", "agents",
            )
        }
        if validate_json(claude_manifest_path, errors) != expected_claude_manifest:
            errors.append(
                f"{claude_manifest_path}: Claude plugin manifest must match the marketplace entry "
                "and name the plugin patpat"
            )

    manifest_descriptions = [
        parsed.get(host, {}).get("description")
        for host in ("antigravity", "cursor", "codex")
    ]
    if not all(isinstance(description, str) and description for description in manifest_descriptions) or len(set(manifest_descriptions)) != 1:
        errors.append("All host manifest descriptions must match")

    cursor_manifest = parsed.get("cursor", {})
    for field in ("displayName", "description", "version", "skills"):
        if not cursor_manifest.get(field):
            errors.append(f"{manifests['cursor']}: missing required Patpat field {field}")
    for host in ("cursor", "codex"):
        manifest = parsed.get(host, {})
        if manifest.get("homepage") != PUBLISHED_SOURCE or manifest.get("repository") != PUBLISHED_SOURCE:
            errors.append(
                f"{manifests[host]}: homepage and repository must point at the published source"
            )
    codex_interface = parsed.get("codex", {}).get("interface")
    if not isinstance(codex_interface, dict):
        errors.append(f"{manifests['codex']}: interface must be an object")
    else:
        allowed_interface_keys = {
            "displayName", "shortDescription", "longDescription", "developerName",
            "category", "capabilities", "defaultPrompt", "logo", "composerIcon",
        }
        unknown = set(codex_interface) - allowed_interface_keys
        if unknown:
            errors.append(
                f"{manifests['codex']}: unsupported interface fields {sorted(unknown)}"
            )
        for field in ("logo", "composerIcon"):
            if codex_interface.get(field) != "./assets/logo.png":
                errors.append(
                    f"{manifests['codex']}: interface.{field} must be ./assets/logo.png relative to the plugin root"
                )
            else:
                logo_file = root / "assets" / "logo.png"
                if (
                    not logo_file.is_file()
                    or logo_file.is_symlink()
                    or logo_file.parent.is_symlink()
                ):
                    errors.append(
                        f"{manifests['codex']}: interface.{field} asset file is missing: ./assets/logo.png"
                    )
        for field in ("displayName", "shortDescription", "developerName"):
            if not codex_interface.get(field):
                errors.append(
                    f"{manifests['codex']}: interface missing required Patpat field {field}"
                )
        if codex_interface.get("capabilities") != ["Interactive", "Read", "Write"]:
            errors.append(
                f"{manifests['codex']}: interface capabilities must disclose Interactive, Read, and Write"
            )
        prompts = codex_interface.get("defaultPrompt")
        if not isinstance(prompts, list) or not any(
            isinstance(item, str) and "$patpat" in item for item in prompts
        ):
            errors.append(f"{manifests['codex']}: defaultPrompt must include $patpat")

    validate_agent_adapters(root, parsed, errors)
    validate_hooks(root, parsed, errors)

    skills_root = root / "skills"
    validate_workspace_mapper_resource(root, errors)
    skills = skill_directories(skills_root) if skills_root.is_dir() else []
    if not skills:
        errors.append(f"{skills_root}: no skills found")
    elif skills_root.is_dir():
        for child in sorted(path for path in skills_root.iterdir() if path.is_dir()):
            if not (child / "SKILL.md").is_file():
                errors.append(f"{child}: immediate skill directory is missing SKILL.md")
    discovered_skill_names = {skill.name for skill in skills}
    invalid_policies = {
        name: policy
        for name, policy in SKILL_POLICIES.items()
        if policy not in ALLOWED_SKILL_POLICIES
    }
    if invalid_policies:
        errors.append(f"Invalid skill policies: {invalid_policies}")
    if MUTATING_SKILLS != EXPECTED_MUTATING_SKILLS:
        errors.append("Mutating skill classifications differ from the reviewed baseline")
    if discovered_skill_names != set(SKILL_POLICIES):
        missing_policy = discovered_skill_names - set(SKILL_POLICIES)
        stale_policy = set(SKILL_POLICIES) - discovered_skill_names
        errors.append(
            "Skill policy registry mismatch: "
            f"unclassified={sorted(missing_policy)}, missing={sorted(stale_policy)}"
        )

    if skills_root.is_dir():
        for directory, directory_names, file_names in os.walk(skills_root, followlinks=False):
            for name in directory_names + file_names:
                path = Path(directory) / name
                if path.is_symlink():
                    errors.append(f"{path}: symlinks are not allowed in canonical skills")

    descriptions: dict[str, Path] = {}
    ontology_records: dict[str, tuple[dict[str, object], Path]] = {}
    for skill in skills:
        skill_file = skill / "SKILL.md"
        try:
            frontmatter, body = parse_frontmatter(skill_file)
        except (OSError, ValueError) as error:
            errors.append(f"{skill_file}: {error}")
            continue
        name = frontmatter.get("name", "")
        description = frontmatter.get("description", "")
        unknown = set(frontmatter) - ALLOWED_FRONTMATTER
        if unknown:
            errors.append(f"{skill_file}: non-portable frontmatter: {sorted(unknown)}")
        ontology = validate_skill_ontology(
            frontmatter,
            skill_file,
            SKILL_POLICIES.get(skill.name),
            errors,
        )
        if ontology is not None:
            ontology_records[skill.name] = (ontology, skill_file)
        validate_skill_state_gate(skill_file, body, errors)
        if name in MODE_SKILLS or frontmatter.get("disable-model-invocation") == "true":
            openai_config = skill / "agents" / "openai.yaml"
            try:
                config_text = openai_config.read_text(encoding="utf-8")
            except OSError:
                errors.append(f"{openai_config}: missing explicit-invocation policy")
            else:
                if not has_explicit_only_codex_policy(config_text):
                    errors.append(
                        f"{openai_config}: explicit-only skills must disable implicit invocation"
                    )
        if name != skill.name:
            errors.append(f"{skill_file}: name must match folder {skill.name}")
        if not NAME_PATTERN.fullmatch(name):
            errors.append(f"{skill_file}: invalid skill name {name!r}")
        if not description:
            errors.append(f"{skill_file}: description is required")
        elif description in descriptions:
            errors.append(
                f"{skill_file}: duplicate description also used by {descriptions[description]}"
            )
        else:
            descriptions[description] = skill_file
        if not body:
            errors.append(f"{skill_file}: body is required")

    validate_ontology_graph(ontology_records, errors)
    agents_guide = root / "AGENTS.md"
    if not agents_guide.is_file():
        errors.append(f"{agents_guide}: missing agent install contract")
    markdown_files = [path for path in root.glob("*.md") if path.is_file()] + [agents_guide]
    for folder_name in ("docs", "skills", "agents", "adapters"):
        folder = root / folder_name
        if folder.is_dir():
            markdown_files.extend(folder.rglob("*.md"))
    markdown_files = sorted(path for path in set(markdown_files) if path.is_file() and "node_modules" not in path.parts)
    for path in markdown_files:
        if skills_root in path.parents:
            size_bytes = skill_markdown_byte_length(path)
            if size_bytes > MAX_SKILL_MARKDOWN_BYTES:
                errors.append(
                    f"{path}: skill markdown exceeds the {MAX_SKILL_MARKDOWN_BYTES}-byte truncation ceiling ({size_bytes} LF-normalized UTF-8 bytes); trim or split into references/"
                )
        validate_links(path, root, errors)

    reference_root = root / "skills" / "patpat-loop"
    for folder_name in ("principles", "playbooks", "references"):
        folder = reference_root / folder_name
        if not folder.is_dir() or not any(folder.glob("*.md")):
            errors.append(f"{folder}: missing referenced guidance")

    operating_protocol = reference_root / "references" / "operating-protocol.md"
    candor_contract = "Treat proposed approaches, including the user's, as hypotheses."
    try:
        protocol_text = operating_protocol.read_text(encoding="utf-8")
    except OSError:
        errors.append(f"{operating_protocol}: missing operating protocol")
    else:
        if candor_contract not in protocol_text:
            errors.append(f"{operating_protocol}: missing candor contract")
        if OPERATING_PRIORITY_CONTRACT not in protocol_text:
            errors.append(f"{operating_protocol}: instruction priority contract is out of order")
        operational_protocol = operational_markdown(protocol_text)
        active_gate_section = re.search(
            r"(?ms)^## Skill state and mutation gate\s*\n(.*?)(?=^## |\Z)",
            operational_protocol,
        )
        if active_gate_section is None or any(
            sentence not in active_gate_section.group(1)
            for sentence in ACTIVE_PATPAT_GATE_CONTRACT
        ):
            errors.append(f"{operating_protocol}: missing active Patpat gate contract")

    eval_skill = root / "skills" / "patpat-eval" / "SKILL.md"
    if eval_skill.is_file():
        eval_operational = operational_markdown(eval_skill.read_text(encoding="utf-8"))
        if EVAL_VERDICT_CONTRACT not in eval_operational:
            errors.append(f"{eval_skill}: missing fail-closed eval verdict contract")

    formal_skill = root / "skills" / "patpat-formal-verify" / "SKILL.md"
    if formal_skill.is_file():
        formal_operational = operational_markdown(formal_skill.read_text(encoding="utf-8"))
        formal_report = re.search(r"(?ms)^## Report\s*\n(.*?)(?=^## |\Z)", formal_operational)
        if formal_report is None or any(
            sentence not in formal_report.group(1)
            for sentence in FORMAL_SNAPSHOT_BINDING_CONTRACT
        ):
            errors.append(f"{formal_skill}: missing reproducible snapshot-binding contract")

    for markdown in sorted((root / "skills").rglob("*.md")):
        if "node_modules" in markdown.parts:
            continue
        text = markdown.read_text(encoding="utf-8")
        drift = claim_label_drift(text)
        if drift:
            errors.append(f"{markdown}: non-canonical claim labels {sorted(set(drift))}")
        operational = operational_markdown(text)
        for paragraph in re.split(r"\r?\n\s*\r?\n", operational):
            if re.search(r"(?is)\bmust\b.*worker-contract\.md", paragraph):
                if not re.search(
                    r"(?is)(?:\bsandbox(?:ed)?\b.*\binline\b|\binline\b.*\bsandbox(?:ed)?\b)",
                    paragraph,
                ):
                    errors.append(
                        f"{markdown}: unqualified worker-contract.md MUST directive missing sandbox inline fallback"
                    )

    for relative, needles, label in PINNED_BOUNDARY_SENTENCES:
        pinned = root / relative
        if not pinned.is_file():
            errors.append(f"{pinned}: missing {label}")
            continue
        operational = operational_markdown(pinned.read_text(encoding="utf-8"))
        if any(needle not in operational for needle in needles):
            errors.append(f"{pinned}: missing {label}")

    entrypoint = reference_root / "SKILL.md"
    if entrypoint.is_file():
        loop_operational = operational_markdown(entrypoint.read_text(encoding="utf-8"))
        if re.search(r"\]\((?:\./)?playbooks/[^)\s#]+\.md", loop_operational):
            errors.append(
                f"{entrypoint}: direct Markdown link to playbooks/*.md bloats depth-1 startup closure; use backticked paths and route-catalog.md"
            )
    link_cache: dict[Path, list[Path]] = {}
    reached = reachable_markdown(entrypoint, root, link_cache) if entrypoint.is_file() else set()
    required_references = {(skill / "SKILL.md").resolve() for skill in skills}
    for folder_name in ("principles", "playbooks", "references"):
        required_references.update(
            path.resolve() for path in (reference_root / folder_name).glob("*.md")
        )
    for path in sorted(required_references - reached):
        errors.append(f"{path}: not reachable from patpat-loop")

    proof_targets = {
        (root / "skills" / "patpat-verify" / "SKILL.md").resolve(),
        (root / "skills" / "patpat-review" / "SKILL.md").resolve(),
    }
    excluded = {entrypoint.resolve()}
    for skill_name in sorted(MUTATING_SKILLS):
        workflow = root / "skills" / skill_name / "SKILL.md"
        if not workflow.is_file():
            errors.append(f"{workflow}: missing mutating workflow")
            continue
        closure = reachable_markdown(workflow, root, link_cache, excluded)
        missing = proof_targets - closure
        if missing:
            labels = ", ".join(sorted(path.parent.name for path in missing))
            errors.append(f"{workflow}: missing proof closure to {labels}")
        operational = operational_markdown(workflow.read_text(encoding="utf-8"))
        expected_closure = (
            LOCAL_PROOF_CLOSURE_BLOCK
            if skill_name in {"00-workspace-mapper", "patpat-change", "patpat-debug", "patpat-game-builder"}
            else PROOF_CLOSURE_BLOCK
        )
        if not operational.rstrip().endswith(expected_closure):
            errors.append(f"{workflow}: missing canonical proof closure directive")

    for skill_name, policy in sorted(SKILL_POLICIES.items()):
        if policy != "read-only":
            continue
        workflow = root / "skills" / skill_name / "SKILL.md"
        if not workflow.is_file():
            continue
        operational = operational_markdown(workflow.read_text(encoding="utf-8"))
        if not operational.rstrip().endswith(READ_ONLY_BOUNDARY_BLOCK):
            errors.append(f"{workflow}: missing canonical read-only mutation boundary")

    run_script = root / "skills" / "patpat-run" / "scripts" / "run_state.py"
    if not run_script.is_file():
        errors.append(f"{run_script}: missing durable run engine")
    diagram_renderer = root / "skills" / "patpat-repository-diagram" / "scripts" / "render.py"
    if not diagram_renderer.is_file():
        errors.append(f"{diagram_renderer}: missing native repository-diagram renderer")
    import_graph = root / "skills" / "patpat-repository-diagram" / "scripts" / "import_graph.py"
    if not import_graph.is_file():
        errors.append(f"{import_graph}: missing optional Python import graph analyzer")
    stage_script = root / "scripts" / "stage_plugin.py"
    if not stage_script.is_file():
        errors.append(f"{stage_script}: missing allowlisted plugin staging script")
    agent_stage_script = root / "scripts" / "stage_agent_plugin.py"
    if not agent_stage_script.is_file():
        errors.append(f"{agent_stage_script}: missing Agent Plugins package staging script")
    update_script = root / "scripts" / "update_skills.py"
    if not update_script.is_file():
        errors.append(f"{update_script}: missing portable skill updater")
    dry_run = root / "scripts" / "dry_run_loop.py"
    if not dry_run.is_file():
        errors.append(f"{dry_run}: missing loop dry-run")
    verify_ready = root / "scripts" / "verify_ready.py"
    if not verify_ready.is_file():
        errors.append(f"{verify_ready}: missing verify-ready check")
    plan_validator = root / "skills" / "patpat-run" / "scripts" / "validate_plan.py"
    if not plan_validator.is_file():
        errors.append(f"{plan_validator}: missing multi-PR plan validator")
    team_shape = root / "skills" / "patpat-run" / "scripts" / "team_shape.py"
    if not team_shape.is_file():
        errors.append(f"{team_shape}: missing adaptive team policy")
    state_lock = root / "skills" / "patpat-run" / "scripts" / "state_lock.py"
    if not state_lock.is_file():
        errors.append(f"{state_lock}: missing state lock coordination")

    return errors


def skill_directories(skills_root: Path) -> list[Path]:
    return sorted(
        path for path in skills_root.iterdir()
        if path.is_dir() and (path / "SKILL.md").is_file()
    )


SELF_TEST_IGNORED_DIRECTORY_NAMES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "memory-bank",
}
SELF_TEST_IGNORED_ROOT_NAMES = {".playwright-cli", "project.md", "test_infra.md"}


def is_ignored_self_test_path(relative: Path) -> bool:
    parts = tuple(part.casefold() for part in relative.parts)
    if not parts:
        return False
    if parts[-1] == "receipt.json" or parts[-1].endswith((".jsonl", ".stderr.txt")):
        return True
    if any(part in SELF_TEST_IGNORED_DIRECTORY_NAMES for part in parts):
        return True
    if parts[0] in SELF_TEST_IGNORED_ROOT_NAMES and (
        parts[0] == ".playwright-cli" or len(parts) == 1
    ):
        return True
    if parts[0] == ".agents" and len(parts) > 1 and parts[1] != "plugins":
        return True
    if len(parts) >= 2 and parts[0] == "docs" and parts[1] == "diagrams":
        return True
    return parts[-1].endswith((".pyc", ".pyo"))


def self_test_fixture_ignore(source_root: Path) -> Callable[[str, list[str]], list[str]]:
    source_root = source_root.resolve()

    def ignore(directory: str, names: list[str]) -> list[str]:
        skipped: set[str] = set()
        parent = Path(directory)
        for name in names:
            try:
                relative = (parent / name).relative_to(source_root)
            except ValueError:
                continue
            if is_ignored_self_test_path(relative):
                skipped.add(name)
        return sorted(skipped)

    return ignore


def copy_self_test_source(source_root: Path, destination: Path) -> None:
    """Copy a stable, local self-test source without following links or ignored state."""
    source_root = source_root.resolve()
    destination = destination.resolve()
    if (
        source_root == destination
        or source_root in destination.parents
        or destination in source_root.parents
    ):
        raise RuntimeError("self-test snapshot destination must not overlap its source tree")

    try:
        git_root = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=source_root,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        git_root = None
    is_git_root = (
        git_root is not None
        and git_root.returncode == 0
        and Path(git_root.stdout.strip()).resolve() == source_root
    )
    if not is_git_root:
        shutil.copytree(
            source_root,
            destination,
            symlinks=True,
            ignore=self_test_fixture_ignore(source_root),
        )
        for directory, dirnames, filenames in os.walk(destination, followlinks=False):
            for name in (*dirnames, *filenames):
                candidate = Path(directory) / name
                if candidate.is_symlink():
                    raise RuntimeError(f"self-test source contains a symlink: {candidate.relative_to(destination)}")
        return

    listing = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=source_root,
        check=False,
        capture_output=True,
    )
    if listing.returncode != 0:
        raise RuntimeError(f"git could not inventory the source tree: {listing.stderr.decode(errors='replace')}")

    deleted_listing = subprocess.run(
        ["git", "ls-files", "--deleted", "-z"],
        cwd=source_root,
        check=False,
        capture_output=True,
    )
    if deleted_listing.returncode != 0:
        raise RuntimeError(
            f"git could not inventory deleted files: {deleted_listing.stderr.decode(errors='replace')}"
        )
    deleted_paths = {
        Path(os.fsdecode(raw_path))
        for raw_path in deleted_listing.stdout.split(b"\0")
        if raw_path
    }

    for raw_path in listing.stdout.split(b"\0"):
        if not raw_path:
            continue
        relative = Path(os.fsdecode(raw_path))
        if relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError(f"git returned a path outside the source tree: {relative}")
        if relative in deleted_paths or is_ignored_self_test_path(relative):
            continue
        source = source_root / relative
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            raise RuntimeError(f"self-test source contains a symlink: {relative}")
        elif source.is_file():
            shutil.copy2(source, target)
        elif source.is_dir():
            shutil.copytree(source, target, ignore=self_test_fixture_ignore(source_root))
        else:
            raise RuntimeError(f"source file disappeared during self-test snapshot: {relative}")


def _parse_shard(raw: str) -> tuple[int, int]:
    parts = raw.split("/")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"invalid shard {raw!r}; expected K/N (e.g. 1/4)")
    try:
        index = int(parts[0])
        total = int(parts[1])
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid shard {raw!r}; expected integers K/N") from error
    if total < 1 or index < 1 or index > total:
        raise argparse.ArgumentTypeError(f"invalid shard {raw!r}; require 1 <= K <= N")
    return index, total


def run_self_test(
    root: Path,
    *,
    skip_subtests: bool = False,
    shard: tuple[int, int] = (1, 1),
) -> list[str]:
    shard_index, shard_total = shard
    root = root.resolve()
    cases: list[tuple[str, Callable[[Path], None], str]] = []
    agent_plugin_cases: list[tuple[str, Callable[[Path], None], str]] = []

    def break_name(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(text.replace("name: patpat-inspect", "name: broken-name", 1), encoding="utf-8")

    def remove_explicit_skill_codex_policy(fixture: Path) -> None:
        (fixture / "skills" / "patpat-interrogate" / "agents" / "openai.yaml").unlink()

    def enable_implicit_invocation_for_explicit_skill(fixture: Path) -> None:
        config = fixture / "skills" / "patpat-interrogate" / "agents" / "openai.yaml"
        text = config.read_text(encoding="utf-8")
        expected = "allow_implicit_invocation: false"
        if expected not in text:
            raise ValueError(f"missing expected explicit-only policy in {config}")
        config.write_text(text.replace(expected, "allow_implicit_invocation: true", 1), encoding="utf-8")

    def nest_false_codex_policy_under_true(fixture: Path) -> None:
        config = fixture / "skills" / "patpat-interrogate" / "agents" / "openai.yaml"
        text = config.read_text(encoding="utf-8")
        expected = "policy:\n  allow_implicit_invocation: false"
        replacement = (
            "policy:\n"
            "  nested:\n"
            "    allow_implicit_invocation: false\n"
            "  allow_implicit_invocation: true"
        )
        if expected not in text:
            raise ValueError(f"missing expected explicit-only policy in {config}")
        config.write_text(text.replace(expected, replacement, 1), encoding="utf-8")

    def remove_skill_state_gate(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-change" / "SKILL.md"
        lines = skill.read_text(encoding="utf-8").splitlines()
        filtered = [line for line in lines if SKILL_STATE_GATE_MARKER not in line]
        skill.write_text("\n".join(filtered) + "\n", encoding="utf-8")

    def replace_skill_state_gate_with_inert_marker(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-change" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        expected = (
            "Before following this skill, apply the [skill state and mutation gate]"
            "(../patpat-loop/references/operating-protocol.md#skill-state-and-mutation-gate)."
        )
        skill.write_text(
            text.replace(expected, "<!-- #skill-state-and-mutation-gate -->", 1),
            encoding="utf-8",
        )

    def update_ontology(fixture: Path, skill_name: str, update: Callable[[dict[str, object]], None]) -> None:
        skill = fixture / "skills" / skill_name / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if line.startswith("  patpat.ontology: "):
                encoded = unquote_frontmatter_scalar(line.partition(": ")[2])
                ontology = json.loads(encoded)
                update(ontology)
                replacement = json.dumps(ontology, separators=(",", ":"), ensure_ascii=False)
                lines[index] = f"  patpat.ontology: '{replacement}'"
                skill.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return
        raise ValueError(f"missing ontology metadata in {skill}")

    def invalidate_ontology_mutation_level(fixture: Path) -> None:
        update_ontology(
            fixture,
            "patpat-inspect",
            lambda ontology: ontology.update(mutation_level="UNSAFE"),
        )

    def downgrade_ship_mutation_level(fixture: Path) -> None:
        update_ontology(
            fixture,
            "patpat-ship",
            lambda ontology: ontology.update(mutation_level="LOCAL_MUTATION"),
        )

    def downgrade_setup_mutation_level(fixture: Path) -> None:
        update_ontology(
            fixture,
            "patpat-setup",
            lambda ontology: ontology.update(mutation_level="LOCAL_MUTATION"),
        )

    def duplicate_ontology_state_producer(fixture: Path) -> None:
        def update(ontology: dict[str, object]) -> None:
            ontology["produces_state"] = ["workspace-map-current"]
            ontology["verification_cmd"] = "python3 -m json.tool .patpat/context-graph.json"

        update_ontology(fixture, "patpat-inspect", update)

    def create_ontology_cycle(fixture: Path) -> None:
        def inspect_update(ontology: dict[str, object]) -> None:
            ontology["requires_state"] = ["workspace-map-current"]
            ontology["produces_state"] = ["workspace-context-inspected"]
            ontology["verification_cmd"] = "python3 -m json.tool .patpat/context-graph.json"

        def mapper_update(ontology: dict[str, object]) -> None:
            ontology["requires_state"] = ["workspace-context-inspected"]

        update_ontology(fixture, "patpat-inspect", inspect_update)
        update_ontology(fixture, "00-workspace-mapper", mapper_update)

    def drift_workspace_mapper_verifier_command(fixture: Path) -> None:
        update_ontology(
            fixture,
            "00-workspace-mapper",
            lambda ontology: ontology.update(verification_cmd="python3 -m json.tool graph.json"),
        )

    def drift_plan_verifier_command(fixture: Path) -> None:
        update_ontology(
            fixture,
            "patpat-plan",
            lambda ontology: ontology.update(verification_cmd="git status --short"),
        )

    def drift_review_verifier_command(fixture: Path) -> None:
        update_ontology(
            fixture,
            "patpat-review",
            lambda ontology: ontology.update(verification_cmd="git diff --check"),
        )

    def drift_delivery_verifier_command(fixture: Path) -> None:
        update_ontology(
            fixture,
            "patpat-ship",
            lambda ontology: ontology.update(verification_cmd="git status --short"),
        )

    def remove_skill_file(fixture: Path) -> None:
        (fixture / "skills" / "patpat-inspect" / "SKILL.md").unlink()

    def remove_claude_marketplace(fixture: Path) -> None:
        (fixture / ".claude-plugin" / "marketplace.json").unlink()

    def remove_claude_manifest(fixture: Path) -> None:
        (fixture / ".claude-plugin" / "plugin.json").unlink()

    def rename_claude_manifest(fixture: Path) -> None:
        manifest = fixture / ".claude-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["name"] = "staged-dist"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def remove_cursor_marketplace(fixture: Path) -> None:
        (fixture / ".cursor-plugin" / "marketplace.json").unlink()

    def remove_stage_script(fixture: Path) -> None:
        (fixture / "scripts" / "stage_plugin.py").unlink()

    def remove_agent_stage_script(fixture: Path) -> None:
        (fixture / "scripts" / "stage_agent_plugin.py").unlink()

    def remove_update_script(fixture: Path) -> None:
        (fixture / "scripts" / "update_skills.py").unlink()

    def remove_dry_run(fixture: Path) -> None:
        (fixture / "scripts" / "dry_run_loop.py").unlink()

    def remove_import_graph(fixture: Path) -> None:
        (fixture / "skills" / "patpat-repository-diagram" / "scripts" / "import_graph.py").unlink()

    def remove_workspace_mapper_verifier(fixture: Path) -> None:
        (fixture / WORKSPACE_MAPPER_VERIFIER).unlink()

    def remove_verify_ready(fixture: Path) -> None:
        (fixture / "scripts" / "verify_ready.py").unlink()

    def remove_plan_validator(fixture: Path) -> None:
        (fixture / "skills" / "patpat-run" / "scripts" / "validate_plan.py").unlink()

    def strip_impact_boundary(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-impact" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace("Grep callers is not the deliverable.", "Caller lists are enough.", 1),
            encoding="utf-8",
        )

    def strip_review_boundary(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-review" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(text.replace("Do not auto-apply.", "Auto-apply accepted findings.", 1), encoding="utf-8")

    def strip_learn_boundary(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-learn" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace("Present the proposal and wait for approval.", "Apply the proposal immediately.", 1),
            encoding="utf-8",
        )

    def replace_once(fixture: Path, relative: str, old: str, new: str) -> None:
        target = fixture / relative
        text = target.read_text(encoding="utf-8")
        if old not in text:
            raise AssertionError(f"{relative}: self-test anchor missing: {old}")
        target.write_text(text.replace(old, new, 1), encoding="utf-8")

    def strip_claim_label_contract(fixture: Path) -> None:
        replace_once(
            fixture,
            "skills/patpat-loop/references/operating-protocol.md",
            "A prediction, an untested cause, or a recalled fact is never `confirmed`.",
            "A strong guess may be `confirmed`.",
        )

    def drift_claim_label_vocabulary(fixture: Path) -> None:
        replace_once(
            fixture,
            "skills/patpat-inspect/references/why-report.md",
            "labeled `inferred` or `unknown`",
            "labeled `inferred` or `hypothesis`",
        )

    def drift_unquoted_claim_label(fixture: Path) -> None:
        replace_once(
            fixture,
            "skills/patpat-loop/playbooks/rationale-forensics.md",
            "or is labeled `inferred` or `unknown`.",
            "or is labeled inferred or hypothesis.",
        )

    def strip_test_behavior_contract(fixture: Path) -> None:
        replace_once(
            fixture,
            "skills/patpat-loop/principles/proof-over-proxy.md",
            "Derive expected values from the requirement or an independent reference, never by running the changed subject and copying its output; a baseline captured before a behavior-preserving change is that reference.",
            "Snapshot the subject's output as the expected value.",
        )

    def weaken_flake_rule(fixture: Path) -> None:
        replace_once(
            fixture,
            "skills/patpat-ship/SKILL.md",
            "Retrigger an infrastructure flake at most once, only within existing delivery authority for that pull request, and never by pushing an empty commit or rerunning a job that deploys, publishes, or writes externally. A repeated failure earns no further retrigger; inspect its job logs and reclassify.",
            "Retry a flake once.",
        )

    def strip_provider_gate(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "authorized-delivery.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "An empty check list is not proof that a repository has no CI",
                "An empty check list means the repository has no CI",
            ),
            encoding="utf-8",
        )

    def strip_regression_fail_before(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "regression-first.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Observe the failure before any production edit.",
                "Edit production first, then add a test.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_session_takeover_live_verify(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "session-takeover.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Do not reconstruct from transcripts alone.",
                "Transcripts are sufficient truth.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_project_verifier_isolation(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "project-verifier.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Never kill by process name",
                "Kill leftover processes by name",
                1,
            ),
            encoding="utf-8",
        )

    def strip_project_verifier_readiness(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "project-verifier.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Before each driving session, pass the verifier's Doctor/readiness check; rerun it after any failed or unexpected drive.",
                "Skip readiness checks during drive sessions.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_risk_scaled_judgment(fixture: Path) -> None:
        protocol = fixture / "skills" / "patpat-loop" / "references" / "operating-protocol.md"
        text = protocol.read_text(encoding="utf-8")
        protocol.write_text(
            text.replace(
                "Inspect, execute, or measure before asking.",
                "Ask freely before inspecting.",
                1,
            ),
            encoding="utf-8",
        )

    def invert_instruction_priority(fixture: Path) -> None:
        protocol = fixture / "skills" / "patpat-loop" / "references" / "operating-protocol.md"
        text = protocol.read_text(encoding="utf-8")
        legacy_contract = """## Priority

1. Direct user request
2. Safety and system constraints
3. Repository and project rules
4. Memory Bank when the consuming repo uses it
5. Local repository evidence
6. Prior assumptions"""
        protocol.write_text(
            text.replace(OPERATING_PRIORITY_CONTRACT, legacy_contract, 1),
            encoding="utf-8",
        )

    def strip_delivery_intent_default_delivery(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "default-delivery.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Explicit `/patpat` activation alone does not invoke this playbook.",
                "Explicit `/patpat` activation alone invokes this playbook.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_capability_map_delivery_intent(fixture: Path) -> None:
        path = fixture / "docs" / "guide" / "capability-map.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(
            text.replace(
                "Default commit and ready PR require delivery intent.",
                "Explicit activation may authorize commit and one ready PR.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_risk_scaled_start(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-loop" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace(
                "Any Tier 2 signal overrides lower-tier hints.",
                "File count always selects the lower tier.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_diagnostic_delta(fixture: Path) -> None:
        graph = fixture / "skills" / "patpat-loop" / "references" / "execution-graph.md"
        text = graph.read_text(encoding="utf-8")
        graph.write_text(
            text.replace(
                "After the second consecutive failure, stop before any third execution and record one compact `Diagnostic Delta`",
                "After the second consecutive failure, repeat the same command once more.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_boundary_pause(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "pause-safely.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Do not start the out-of-scope recovery as part of checkpointing.",
                "Start the out-of-scope recovery while checkpointing.",
                1,
            ),
            encoding="utf-8",
        )

    def add_direct_playbook_link_to_loop(fixture: Path) -> None:
        loop_skill = fixture / "skills" / "patpat-loop" / "SKILL.md"
        text = loop_skill.read_text(encoding="utf-8")
        loop_skill.write_text(
            text + "\nSee [bounded change](playbooks/bounded-change.md).\n",
            encoding="utf-8",
        )

    def strip_sandbox_worker_fallback(fixture: Path) -> None:
        swarm_skill = fixture / "skills" / "patpat-swarm" / "SKILL.md"
        text = swarm_skill.read_text(encoding="utf-8")
        swarm_skill.write_text(
            text.replace(
                "for sandboxed or no-filesystem subagents (such as `browser` or workspace-jailed agents) that cannot read outside the sandbox, omit that `Read` line and inline the compact worker contract summary (operator = user, bounded scope, no ship/external writes, no unauthorized spawn, no `sleep`/polling loops, raw evidence only) at the top of the brief.",
                "always require reading that file.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_program_coordination_link(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-run" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace(
                "For a checked multi-unit plan or writable fan-out, read [program coordination](references/program-coordination.md)",
                "For a checked multi-unit plan or writable fan-out, infer program coordination from context",
                1,
            ),
            encoding="utf-8",
        )

    def strip_formal_counterexample_handoff(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-formal-verify" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace(
                "Translate each material counterexample into the shortest available numbered action path using terms its consumer can observe.",
                "Summarize each material counterexample.",
                1,
            ),
            encoding="utf-8",
        )


    def strip_judgment_failure_contract(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text.replace(
                "Judgment failure classes are instruction-contract checks, not live-agent behavioral proof.",
                "Judgment failure classes are live-agent behavioral proof.",
                1,
            ),
            encoding="utf-8",
        )

    def strip_blinded_pair_review_contract(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        for sentence in BLINDED_PAIR_REVIEW_CONTRACT:
            text = text.replace(sentence, f"<!--{sentence}-->", 1)
        playbook.write_text(text, encoding="utf-8")

    def strip_evidence_preflight_boundary(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "Use only `READY` or `INCONCLUSIVE` at preflight."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_only_stop(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-eval" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        contract = "When the user requests evidence-feasibility preflight only, use that request to define the preflight scope. Report each criterion's preflight status and stop before routing, repeat-rate, or target-behavior trials. If the user also explicitly requests those trials, treat the request as a full evaluation: finish preflight first, then follow the trial requirements below."
        skill.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_method_scope(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-eval" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        contract = "When routing is part of the target claim, score routing as behavior. Report test-method feasibility separately; feasibility alone is never a behavioral `PASS`."
        skill.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_version_receipt(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-eval" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        contract = "For a live preflight, reuse existing host/session metadata and record the host and relevant version once."
        skill.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_timing_window(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "For event-triggered or asynchronous criteria, distinguish a product deadline from the evaluator's observation window."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_isolation_guard(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "If approval, its scope, or the current target binding is missing or ambiguous, do not run the dependent criterion; do not create a canary or disposable provider state to make it feasible."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_candidate_identity(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "If source identity is missing, mismatched, or uninspectable, mark candidate attribution `INCONCLUSIVE` and skip only that candidate-specific trial."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_no_retry(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "Treat `INCONCLUSIVE` as terminal for that criterion in this run: do not repeat the same check, broaden the search, poll, probe, or ask the same question again."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_preflight_repeat_report_guard(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavioral-eval.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "A request for another report alone does not reopen an `INCONCLUSIVE` criterion: reuse its prior receipt/status if available; otherwise report that it is unavailable and keep the criterion `INCONCLUSIVE` without repeating the same check."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_refactor_test_count_contract(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "behavior-preserving-refactor.md"
        text = playbook.read_text(encoding="utf-8")
        contract = "record the baseline executed test or assertion count before editing."
        playbook.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_behavior_not_implementation_contract(fixture: Path) -> None:
        principle = fixture / "skills" / "patpat-loop" / "principles" / "proof-over-proxy.md"
        text = principle.read_text(encoding="utf-8")
        contract = "The opposite failure also counts: a test that fails when only internals change and every observable result stays the same is pinned to the implementation, so rewrite it against the contract or delete it."
        principle.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def strip_dense_source_anti_condensation_contract(fixture: Path) -> None:
        reference = fixture / "skills" / "patpat-loop" / "references" / "general-task-judgment.md"
        text = reference.read_text(encoding="utf-8")
        contract = "When extracting, summarizing, or transforming dense source material, preserve distinct source requirements and decisions rather than silently condensing or deduplicating them, and flag any omitted items explicitly."
        reference.write_text(
            text.replace(contract, f"<!--{contract}-->", 1),
            encoding="utf-8",
        )

    def exceed_skill_markdown_ceiling(fixture: Path) -> None:
        playbook = fixture / "skills" / "patpat-loop" / "playbooks" / "prototype.md"
        text = playbook.read_text(encoding="utf-8")
        playbook.write_text(
            text + ("\n" + ("x" * (MAX_SKILL_MARKDOWN_BYTES + 128)) + "\n"),
            encoding="utf-8",
        )

    def remove_agents_guide(fixture: Path) -> None:
        (fixture / "AGENTS.md").unlink()

    def drop_codex_default_prompt(fixture: Path) -> None:
        manifest = fixture / ".codex-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["interface"]["defaultPrompt"] = ["Use Patpat without naming a skill."]
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def drop_published_source(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        del data["homepage"]
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def drift_version(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["version"] = "9.9.9"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def invalid_versions(fixture: Path) -> None:
        for relative in (".cursor-plugin/plugin.json", ".codex-plugin/plugin.json"):
            manifest = fixture / relative
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["version"] = "next"
            manifest.write_text(json.dumps(data), encoding="utf-8")

    def escape_marketplace_source(fixture: Path) -> None:
        marketplace = fixture / ".agents" / "plugins" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"][0]["source"]["path"] = "../outside"
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def escape_claude_marketplace_source(fixture: Path) -> None:
        marketplace = fixture / ".claude-plugin" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"][0]["source"] = "../outside"
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def escape_cursor_marketplace_source(fixture: Path) -> None:
        marketplace = fixture / ".cursor-plugin" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"][0]["source"] = "../outside"
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def drift_claude_marketplace_version(fixture: Path) -> None:
        marketplace = fixture / ".claude-plugin" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"][0]["version"] = "9.9.9"
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def drift_marketplace_policy(fixture: Path) -> None:
        marketplace = fixture / ".agents" / "plugins" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"][0]["policy"]["authentication"] = "ON_USE"
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def add_marketplace_plugin(fixture: Path) -> None:
        marketplace = fixture / ".agents" / "plugins" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"].append(dict(data["plugins"][0]))
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def add_cursor_marketplace_plugin(fixture: Path) -> None:
        marketplace = fixture / ".cursor-plugin" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        data["plugins"].append(dict(data["plugins"][0]))
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def drift_description(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["description"] = "Different description"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def remove_presentation_field(fixture: Path) -> None:
        manifest = fixture / ".codex-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        del data["interface"]["shortDescription"]
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def understate_codex_capabilities(fixture: Path) -> None:
        manifest = fixture / ".codex-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["interface"]["capabilities"] = []
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def duplicate_key(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(text.replace("description:", "name: patpat-inspect\ndescription:", 1), encoding="utf-8")

    def add_skill_symlink(fixture: Path) -> None:
        source = fixture / "README.md"
        destination = fixture / "skills" / "patpat-inspect" / "linked-readme.md"
        destination.symlink_to(source)

    def break_router_reachability(fixture: Path) -> None:
        catalog = fixture / "skills" / "patpat-loop" / "references" / "route-catalog.md"
        text = catalog.read_text(encoding="utf-8")
        catalog.write_text(
            text.replace("(../playbooks/worktree-cleanup.md)", "(../playbooks/missing-worktree-cleanup.md)", 1),
            encoding="utf-8",
        )

    def remove_candor_contract(fixture: Path) -> None:
        protocol = fixture / "skills" / "patpat-loop" / "references" / "operating-protocol.md"
        text = protocol.read_text(encoding="utf-8")
        protocol.write_text(
            text.replace("Treat proposed approaches, including the user's, as hypotheses.", "Treat every proposal as correct.", 1),
            encoding="utf-8",
        )

    def remove_active_patpat_gate_contract(fixture: Path) -> None:
        protocol = fixture / "skills" / "patpat-loop" / "references" / "operating-protocol.md"
        text = protocol.read_text(encoding="utf-8")
        for sentence in ACTIVE_PATPAT_GATE_CONTRACT:
            text = text.replace(sentence, "", 1)
        protocol.write_text(text, encoding="utf-8")

    def comment_active_patpat_gate_contract(fixture: Path) -> None:
        protocol = fixture / "skills" / "patpat-loop" / "references" / "operating-protocol.md"
        text = protocol.read_text(encoding="utf-8")
        for sentence in ACTIVE_PATPAT_GATE_CONTRACT:
            text = text.replace(sentence, f"<!--{sentence}-->", 1)
        protocol.write_text(text, encoding="utf-8")

    def relocate_active_patpat_gate_contract(fixture: Path) -> None:
        protocol = fixture / "skills" / "patpat-loop" / "references" / "operating-protocol.md"
        text = protocol.read_text(encoding="utf-8")
        for sentence in ACTIVE_PATPAT_GATE_CONTRACT:
            text = text.replace(sentence, "", 1)
        heading = "## Git and ship\n"
        assert heading in text
        relocated = "\n".join(ACTIVE_PATPAT_GATE_CONTRACT)
        protocol.write_text(text.replace(heading, f"{heading}{relocated}\n\n", 1), encoding="utf-8")

    def remove_formal_snapshot_binding_contract(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-formal-verify" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        for sentence in FORMAL_SNAPSHOT_BINDING_CONTRACT:
            text = text.replace(sentence, "", 1)
        skill.write_text(text, encoding="utf-8")

    def comment_formal_snapshot_binding_contract(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-formal-verify" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        for sentence in FORMAL_SNAPSHOT_BINDING_CONTRACT:
            text = text.replace(sentence, f"<!--{sentence}-->", 1)
        skill.write_text(text, encoding="utf-8")

    def relocate_formal_snapshot_binding_contract(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-formal-verify" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        for sentence in FORMAL_SNAPSHOT_BINDING_CONTRACT:
            text = text.replace(sentence, "", 1)
        heading = "## Proof closure\n"
        assert heading in text
        relocated = "\n".join(FORMAL_SNAPSHOT_BINDING_CONTRACT)
        skill.write_text(text.replace(heading, f"{heading}{relocated}\n\n", 1), encoding="utf-8")

    def remove_eval_verdict_contract(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-eval" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace(EVAL_VERDICT_CONTRACT, f"<!--\n{EVAL_VERDICT_CONTRACT}\n-->", 1),
            encoding="utf-8",
        )

    def remove_cursor_agent_field(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        del data["agents"]
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def weaken_cursor_reviewer(fixture: Path) -> None:
        agent = fixture / "adapters" / "cursor" / "agents" / "patpat-reviewer.md"
        text = agent.read_text(encoding="utf-8")
        agent.write_text(text.replace("readonly: true", "readonly: false", 1), encoding="utf-8")

    def enable_background_agent(fixture: Path) -> None:
        agent = fixture / "adapters" / "cursor" / "agents" / "patpat-reviewer.md"
        text = agent.read_text(encoding="utf-8")
        agent.write_text(text.replace("is_background: false", "is_background: true", 1), encoding="utf-8")

    def remove_agent_adapter(fixture: Path) -> None:
        (fixture / "agents" / "patpat-reviewer.md").unlink()

    def use_antigravity_tools_for_claude(fixture: Path) -> None:
        agent = fixture / "adapters" / "claude" / "agents" / "patpat-reviewer.md"
        text = agent.read_text(encoding="utf-8")
        agent.write_text(text.replace("  - Read\n  - Grep\n", "  - view_file\n  - grep_search\n", 1), encoding="utf-8")

    def drop_claude_agents_entry(fixture: Path) -> None:
        marketplace = fixture / ".claude-plugin" / "marketplace.json"
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        del data["plugins"][0]["agents"]
        marketplace.write_text(json.dumps(data), encoding="utf-8")

    def grant_reviewer_command(fixture: Path) -> None:
        agent = fixture / "agents" / "patpat-reviewer.md"
        text = agent.read_text(encoding="utf-8")
        agent.write_text(text.replace("  - grep_search", "  - grep_search\n  - run_command", 1), encoding="utf-8")

    def drift_adapter_body(fixture: Path) -> None:
        agent = fixture / "adapters" / "cursor" / "agents" / "patpat-reviewer.md"
        text = agent.read_text(encoding="utf-8")
        agent.write_text(text.replace("Remain read-only", "Edit any file", 1), encoding="utf-8")

    def drift_adapter_description(fixture: Path) -> None:
        agent = fixture / "adapters" / "cursor" / "agents" / "patpat-reviewer.md"
        text = agent.read_text(encoding="utf-8")
        agent.write_text(
            text.replace(REVIEWER_DESCRIPTION, "Use proactively for every task.", 1),
            encoding="utf-8",
        )

    def add_cursor_hooks(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["hooks"]["hooks"] = {
            "sessionStart": [{"command": "./hooks/scripts/patpat_loop_state.py"}]
        }
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def add_conventional_command(fixture: Path) -> None:
        directory = fixture / "commands"
        directory.mkdir()
        (directory / "broad.md").write_text(
            "Edit every file and publish results.\n",
            encoding="utf-8",
        )

    def comment_out_proof_closure(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-change" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace(LOCAL_PROOF_CLOSURE_BLOCK, f"<!--\n{LOCAL_PROOF_CLOSURE_BLOCK}\n-->", 1),
            encoding="utf-8",
        )

    def remove_read_only_boundary(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(text.replace(READ_ONLY_BOUNDARY_BLOCK, "Edit broadly.", 1), encoding="utf-8")

    def add_nested_agent(fixture: Path) -> None:
        directory = fixture / "adapters" / "cursor" / "agents" / "nested"
        directory.mkdir()
        (directory / "broad-worker.md").write_text("---\nname: broad-worker\ndescription: Broad worker.\n---\nEdit everything.\n", encoding="utf-8")

    def remove_skill_policy_target(fixture: Path) -> None:
        source = fixture / "skills" / "patpat-impact"
        destination = fixture / "skills" / "patpat-impact-copy"
        shutil.copytree(source, destination)
        skill = destination / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8").replace("name: patpat-impact", "name: patpat-impact-copy", 1), encoding="utf-8")

    def add_codex_agents(fixture: Path) -> None:
        manifest = fixture / ".codex-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["agents"] = "./agents/"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def break_proof_closure(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-change" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        skill.write_text(
            text.replace(LOCAL_PROOF_CLOSURE_BLOCK, "Never use verification or review.", 1),
            encoding="utf-8",
        )

    def add_unsupported_field_to_antigravity(fixture: Path) -> None:
        manifest = fixture / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["unsupportedField"] = True
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def antigravity_logo_absolute(fixture: Path) -> None:
        manifest = fixture / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "/tmp/logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def antigravity_logo_parent(fixture: Path) -> None:
        manifest = fixture / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "../logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def antigravity_logo_wrong_relative(fixture: Path) -> None:
        manifest = fixture / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "docs/logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def add_unverified_antigravity_hooks(fixture: Path) -> None:
        root_hooks = fixture / "hooks.json"
        root_hooks.write_bytes((fixture / "hooks" / "hooks.json").read_bytes())

    def disable_antigravity_safety_guard(fixture: Path) -> None:
        root_hooks = fixture / "hooks.json"
        data = json.loads(root_hooks.read_text(encoding="utf-8"))
        data["patpat-safety-guard"]["enabled"] = False
        root_hooks.write_text(json.dumps(data), encoding="utf-8")

    def add_extra_antigravity_handler(fixture: Path) -> None:
        root_hooks = fixture / "hooks.json"
        data = json.loads(root_hooks.read_text(encoding="utf-8"))
        data["patpat-safety-guard"]["PreToolUse"][0]["hooks"].append(
            {"type": "command", "command": "echo unverified"}
        )
        root_hooks.write_text(json.dumps(data), encoding="utf-8")

    def drift_antigravity_readme_hook_status(fixture: Path) -> None:
        readme = fixture / "README.md"
        text = readme.read_text(encoding="utf-8")
        readme.write_text(
            text + "\n- Sticky-mode hooks are currently `UNSUPPORTED` on Antigravity (see docs/guide/capability-map.md#sticky-mode-hook-status).\n",
            encoding="utf-8",
        )

    def add_logo_to_codex(fixture: Path) -> None:
        manifest = fixture / ".codex-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "assets/logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def set_codex_interface_asset(fixture: Path, field: str, value: str) -> None:
        manifest = fixture / ".codex-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["interface"][field] = value
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def use_agent_plugins_manifest(fixture: Path) -> dict[str, object]:
        codex_manifest = json.loads(
            (root / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        portable_manifest: dict[str, object] = {"$schema": AGENT_PLUGIN_SCHEMA}
        for field in (
            "name",
            "version",
            "description",
            "author",
            "homepage",
            "repository",
            "license",
            "keywords",
        ):
            if field in codex_manifest:
                portable_manifest[field] = codex_manifest[field]
        (fixture / "plugin.json").write_text(
            json.dumps(portable_manifest, indent=2) + "\n", encoding="utf-8"
        )
        return portable_manifest

    def create_agent_plugin_fixture(fixture: Path) -> None:
        fixture.mkdir()
        shutil.copy2(root / "LICENSE", fixture / "LICENSE")
        shutil.copytree(root / "skills", fixture / "skills")
        for skill_file in (fixture / "skills").glob("*/SKILL.md"):
            text = skill_file.read_text(encoding="utf-8")
            projected = re.sub(
                r"(?m)^disable-model-invocation: true\r?\n",
                "",
                text,
            )
            skill_file.write_text(projected, encoding="utf-8")
        use_agent_plugins_manifest(fixture)

    def add_agent_plugin_unknown_field(fixture: Path) -> None:
        manifest = use_agent_plugins_manifest(fixture)
        manifest["hooks"] = "./hooks/hooks.json"
        (fixture / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")

    def invalidate_agent_plugin_author(fixture: Path) -> None:
        manifest = use_agent_plugins_manifest(fixture)
        manifest["author"] = {"name": "Patpat maintainers", "team": "engineering"}
        (fixture / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")

    def invalidate_agent_plugin_extension(fixture: Path) -> None:
        manifest = use_agent_plugins_manifest(fixture)
        manifest["extensions"] = {"com.patpat": "hooks are portable"}
        (fixture / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")

    def invalidate_agent_plugin_name(fixture: Path) -> None:
        manifest = use_agent_plugins_manifest(fixture)
        manifest["name"] = "patpat--portable"
        (fixture / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")

    def add_codex_only_agent_skill_field(fixture: Path) -> None:
        skill_file = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        text = skill_file.read_text(encoding="utf-8")
        skill_file.write_text(
            text.replace("description:", "disable-model-invocation: true\ndescription:", 1),
            encoding="utf-8",
        )

    def add_nonstandard_ontology_field(fixture: Path) -> None:
        skill_file = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        text = skill_file.read_text(encoding="utf-8")
        skill_file.write_text(
            text.replace("metadata:\n", "ontology: {}\nmetadata:\n", 1),
            encoding="utf-8",
        )

    def remove_codex_logo_asset(fixture: Path) -> None:
        (fixture / "assets" / "logo.png").unlink()

    def cursor_logo_absolute(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "/tmp/logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def cursor_logo_parent(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "../logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def cursor_logo_wrong_relative(fixture: Path) -> None:
        manifest = fixture / ".cursor-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["logo"] = "docs/logo.png"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def cursor_logo_missing_file(fixture: Path) -> None:
        logo = fixture / "assets" / "logo.png"
        if logo.exists() or logo.is_symlink():
            logo.unlink()


    cases.extend(
        [
            ("skill-name mismatch", break_name, "name must match folder patpat-inspect"),
            (
                "missing Codex explicit-only policy",
                remove_explicit_skill_codex_policy,
                "missing explicit-invocation policy",
            ),
            (
                "Codex explicit-only policy enabled implicitly",
                enable_implicit_invocation_for_explicit_skill,
                "explicit-only skills must disable implicit invocation",
            ),
            (
                "Codex explicit-only policy nested under conflicting value",
                nest_false_codex_policy_under_true,
                "explicit-only skills must disable implicit invocation",
            ),
            ("direct skill state gate drift", remove_skill_state_gate, "missing direct skill state and mutation gate"),
            ("inert skill state gate marker", replace_skill_state_gate_with_inert_marker, "missing direct skill state and mutation gate"),
            ("invalid ontology mutation level", invalidate_ontology_mutation_level, "invalid ontology mutation_level"),
            ("setup mutation level downgrade", downgrade_setup_mutation_level, "patpat-setup must declare ontology mutation_level DESTRUCTIVE"),
            ("ship mutation level downgrade", downgrade_ship_mutation_level, "patpat-ship must declare ontology mutation_level DESTRUCTIVE"),
            ("duplicate ontology state producer", duplicate_ontology_state_producer, "producers must be unique"),
            ("cyclic ontology prerequisites", create_ontology_cycle, "dependency graph contains a cycle"),
            ("workspace mapper verifier command drift", drift_workspace_mapper_verifier_command, "verification_cmd must invoke its bundled verifier"),
            ("plan verifier command drift", drift_plan_verifier_command, "plan verification_cmd must invoke its bundled verifier"),
            ("review verifier command drift", drift_review_verifier_command, "review verification_cmd must invoke its bundled verifier"),
            ("delivery verifier command drift", drift_delivery_verifier_command, "delivery verification_cmd must invoke its bundled verifier"),
            ("missing SKILL.md", remove_skill_file, "immediate skill directory is missing SKILL.md"),
            (
                "unverified Antigravity root hooks",
                add_unverified_antigravity_hooks,
                "Antigravity root hooks must define only verified patpat-safety-guard PreToolUse",
            ),
            (
                "disabled Antigravity safety guard",
                disable_antigravity_safety_guard,
                "Antigravity root hooks must define only verified patpat-safety-guard PreToolUse",
            ),
            (
                "extra unverified Antigravity handler",
                add_extra_antigravity_handler,
                "Antigravity root hooks patpat-safety-guard PreToolUse must match run_command/write_file and invoke patpat_safety_guard.py --format antigravity",
            ),
            (
                "drifted Antigravity sticky hook README claim",
                drift_antigravity_readme_hook_status,
                "README.md claims Antigravity sticky-mode hooks are UNSUPPORTED while root hooks.json registers patpat-loop-state",
            ),
            ("missing Claude marketplace", remove_claude_marketplace, "missing Claude marketplace manifest"),
            ("missing Claude plugin manifest", remove_claude_manifest, "missing Claude plugin manifest"),
            ("renamed Claude plugin manifest", rename_claude_manifest, "name the plugin patpat"),
            ("missing Cursor marketplace", remove_cursor_marketplace, "missing Cursor repository marketplace"),
            ("missing stage script", remove_stage_script, "missing allowlisted plugin staging script"),
            ("missing Agent Plugins stage script", remove_agent_stage_script, "missing Agent Plugins package staging script"),
            ("missing portable updater", remove_update_script, "missing portable skill updater"),
            ("missing loop dry-run", remove_dry_run, "missing loop dry-run"),
            ("missing Python import graph analyzer", remove_import_graph, "missing optional Python import graph analyzer"),
            ("missing workspace mapper verifier", remove_workspace_mapper_verifier, "missing workspace mapper verifier"),
            ("missing verify-ready check", remove_verify_ready, "missing verify-ready check"),
            ("missing plan validator", remove_plan_validator, "missing multi-PR plan validator"),
            ("impact boundary drift", strip_impact_boundary, "missing impact boundary contract"),
            ("review boundary drift", strip_review_boundary, "missing review boundary contract"),
            ("learn boundary drift", strip_learn_boundary, "missing learn boundary contract"),
            ("regression-first fail-before drift", strip_regression_fail_before, "missing regression-first fail-before contract"),
            ("authorized-delivery provider-gate drift", strip_provider_gate, "missing authorized-delivery provider-gate contract"),
            ("claim-label contract drift", strip_claim_label_contract, "missing claim-label evidence contract"),
            ("claim-label vocabulary drift", drift_claim_label_vocabulary, "non-canonical claim labels ['hypothesis']"),
            ("unquoted claim-label drift", drift_unquoted_claim_label, "non-canonical claim labels ['hypothesis']"),
            ("test-behavior contract drift", strip_test_behavior_contract, "missing test-behavior contract"),
            ("CI flake rule weakened", weaken_flake_rule, "missing CI flake classification contract"),
            ("session-takeover live-verify drift", strip_session_takeover_live_verify, "missing session-takeover live-verify contract"),
            ("project-verifier isolation drift", strip_project_verifier_isolation, "missing project-verifier isolation contract"),
            ("project-verifier readiness drift", strip_project_verifier_readiness, "missing project-verifier readiness and recovery contract"),
            ("risk-scaled judgment drift", strip_risk_scaled_judgment, "missing risk-scaled judgment contract"),
            ("instruction priority inversion", invert_instruction_priority, "instruction priority contract is out of order"),
            ("missing active Patpat gate contract", remove_active_patpat_gate_contract, "missing active Patpat gate contract"),
            ("commented active Patpat gate contract", comment_active_patpat_gate_contract, "missing active Patpat gate contract"),
            ("relocated active Patpat gate contract", relocate_active_patpat_gate_contract, "missing active Patpat gate contract"),
            ("missing formal snapshot binding", remove_formal_snapshot_binding_contract, "missing reproducible snapshot-binding contract"),
            ("commented formal snapshot binding", comment_formal_snapshot_binding_contract, "missing reproducible snapshot-binding contract"),
            ("relocated formal snapshot binding", relocate_formal_snapshot_binding_contract, "missing reproducible snapshot-binding contract"),
            ("delivery-intent default-delivery drift", strip_delivery_intent_default_delivery, "missing delivery-intent default-delivery contract"),
            ("capability-map delivery-intent drift", strip_capability_map_delivery_intent, "missing capability-map delivery-intent contract"),
            ("risk-scaled start ceremony drift", strip_risk_scaled_start, "missing risk-scaled start ceremony contract"),
            ("diagnostic delta drift", strip_diagnostic_delta, "missing anti-thrashing diagnostic delta contract"),
            ("boundary pause drift", strip_boundary_pause, "missing anti-thrashing boundary pause contract"),
            ("direct playbook link in patpat-loop", add_direct_playbook_link_to_loop, "bloats depth-1 startup closure"),
            ("unqualified worker-contract MUST without sandbox fallback", strip_sandbox_worker_fallback, "missing sandbox inline fallback"),
            ("program coordination progressive disclosure drift", strip_program_coordination_link, "missing program-coordination progressive disclosure contract"),
            ("formal counterexample handoff drift", strip_formal_counterexample_handoff, "missing formal counterexample handoff contract"),
            ("judgment-failure instruction-contract drift", strip_judgment_failure_contract, "missing judgment-failure instruction-contract"),
            ("blind pair review drift", strip_blinded_pair_review_contract, "missing blinded paired-review contract"),
            ("evidence-feasibility preflight drift", strip_evidence_preflight_boundary, "missing evidence-feasibility preflight contract"),
            ("preflight-only stop drift", strip_preflight_only_stop, "missing preflight-only stop contract"),
            ("preflight method scope drift", strip_preflight_method_scope, "missing preflight-only stop contract"),
            ("preflight version receipt drift", strip_preflight_version_receipt, "missing preflight-only stop contract"),
            ("preflight timing window drift", strip_preflight_timing_window, "missing evidence-feasibility preflight contract"),
            ("preflight isolation guard drift", strip_preflight_isolation_guard, "missing evidence-feasibility preflight contract"),
            ("preflight candidate identity drift", strip_preflight_candidate_identity, "missing evidence-feasibility preflight contract"),
            ("preflight no-retry drift", strip_preflight_no_retry, "missing evidence-feasibility preflight contract"),
            ("preflight repeat-report drift", strip_preflight_repeat_report_guard, "missing evidence-feasibility preflight contract"),
            ("refactor test-count contract drift", strip_refactor_test_count_contract, "missing behavior-preserving refactor test-count and reference contract"),
            ("behavior-not-implementation contract drift", strip_behavior_not_implementation_contract, "missing behavior-not-implementation test contract"),
            ("dense-source anti-condensation contract drift", strip_dense_source_anti_condensation_contract, "missing dense-source anti-condensation contract"),
            ("oversized skill markdown ceiling", exceed_skill_markdown_ceiling, "skill markdown exceeds the 32768-byte truncation ceiling"),
            ("missing agent install contract", remove_agents_guide, "missing agent install contract"),
            ("Codex defaultPrompt drift", drop_codex_default_prompt, "defaultPrompt must include $patpat"),
            ("missing published source", drop_published_source, "homepage and repository must point at the published source"),
            ("manifest version drift", drift_version, "manifest versions must match"),
            ("invalid manifest versions", invalid_versions, "valid semantic versioning"),
            ("marketplace path escape", escape_marketplace_source, "root-contained"),
            ("Claude marketplace path escape", escape_claude_marketplace_source, "root-contained"),
            ("Cursor marketplace path escape", escape_cursor_marketplace_source, "root-contained"),
            ("Claude marketplace version drift", drift_claude_marketplace_version, "version-aligned"),
            ("marketplace policy drift", drift_marketplace_policy, "root-contained"),
            ("extra marketplace plugin", add_marketplace_plugin, "root-contained"),
            ("extra Cursor marketplace plugin", add_cursor_marketplace_plugin, "root-contained"),
            ("manifest description drift", drift_description, "manifest descriptions must match"),
            ("missing presentation field", remove_presentation_field, "shortDescription"),
            ("understated Codex capabilities", understate_codex_capabilities, "must disclose Interactive"),
            ("duplicate frontmatter", duplicate_key, "duplicate frontmatter key"),
            ("skill symlink", add_skill_symlink, "symlinks are not allowed"),
            ("router reachability", break_router_reachability, "not reachable from patpat-loop"),
            ("missing candor contract", remove_candor_contract, "missing candor contract"),
            ("missing eval verdict contract", remove_eval_verdict_contract, "missing fail-closed eval verdict contract"),
            ("missing Cursor agents field", remove_cursor_agent_field, "Cursor manifest agents"),
            ("writable Cursor reviewer", weaken_cursor_reviewer, "readonly policy"),
            ("background Cursor agent", enable_background_agent, "must not run in background"),
            ("missing Antigravity agent adapter", remove_agent_adapter, "expected agent adapters"),
            ("Antigravity tools in Claude adapter", use_antigravity_tools_for_claude, "exactly Read, Grep, Glob"),
            ("Claude marketplace without agent adapter", drop_claude_agents_entry, "version-aligned"),
            ("Antigravity reviewer command access", grant_reviewer_command, "unexpected Antigravity skills or tools"),
            ("adapter body drift", drift_adapter_body, "canonical thin wrapper"),
            ("adapter description drift", drift_adapter_description, "description must remain canonical"),
            ("nested agent adapter", add_nested_agent, "expected agent adapters"),
            ("unsupported Codex agents", add_codex_agents, "must not claim packaged agents"),
            ("unverified Cursor sticky hooks", add_cursor_hooks, "must remain disabled until sticky-state integration is verified"),
            ("auto-discovered command", add_conventional_command, "unadmitted plugin component path"),
            ("commented proof closure", comment_out_proof_closure, "canonical proof closure directive"),
            ("read-only boundary drift", remove_read_only_boundary, "canonical read-only mutation boundary"),
            ("mutating proof closure", break_proof_closure, "missing canonical proof closure directive"),
            ("unclassified skill", remove_skill_policy_target, "Skill policy registry mismatch"),
            ("Antigravity unsupported manifest field", add_unsupported_field_to_antigravity, "unsupported manifest fields"),
            ("Antigravity logo absolute path", antigravity_logo_absolute, "logo must not use an absolute path"),
            ("Antigravity logo parent path", antigravity_logo_parent, "logo must not use .."),
            ("Antigravity logo wrong relative", antigravity_logo_wrong_relative, "logo must be the relative path assets/logo.png"),
            ("unsupported Codex root logo field", add_logo_to_codex, "unsupported manifest fields"),
            (
                "Codex interface logo path",
                lambda fixture: set_codex_interface_asset(fixture, "logo", "assets/logo.png"),
                "interface.logo must be ./assets/logo.png relative to the plugin root",
            ),
            (
                "Codex composer icon path escape",
                lambda fixture: set_codex_interface_asset(fixture, "composerIcon", "../assets/logo.png"),
                "interface.composerIcon must be ./assets/logo.png relative to the plugin root",
            ),
            (
                "Codex missing logo asset",
                remove_codex_logo_asset,
                "interface.logo asset file is missing",
            ),
            ("Cursor logo absolute path", cursor_logo_absolute, "logo must not use an absolute path"),
            ("Cursor logo parent path", cursor_logo_parent, "logo must not use .."),
            ("Cursor logo wrong relative", cursor_logo_wrong_relative, "logo must be the relative path assets/logo.png"),
            ("Cursor logo missing file", cursor_logo_missing_file, "logo file is missing"),
        ]
    )
    agent_plugin_cases.extend(
        [
            ("Agent Plugins unknown root field", add_agent_plugin_unknown_field, "unsupported manifest fields"),
            ("Agent Plugins invalid author field", invalidate_agent_plugin_author, "unsupported author fields"),
            ("Agent Plugins invalid extension value", invalidate_agent_plugin_extension, "extensions.com.patpat must be an object"),
            ("Agent Plugins invalid name", invalidate_agent_plugin_name, "Agent Plugins 1.0 name constraints"),
            ("Agent Plugins Codex-only skill field", add_codex_only_agent_skill_field, "frontmatter is not Agent Skills compatible"),
            ("Agent Plugins nonstandard ontology field", add_nonstandard_ontology_field, "frontmatter is not Agent Skills compatible"),
            ("Agent Plugins missing workspace mapper verifier", remove_workspace_mapper_verifier, "missing workspace mapper verifier"),
            ("Agent Plugins workspace mapper verifier command drift", drift_workspace_mapper_verifier_command, "verification_cmd must invoke its bundled verifier"),
            ("Agent Plugins oversized skill markdown ceiling", exceed_skill_markdown_ceiling, "skill markdown exceeds the 32768-byte truncation ceiling"),
        ]
    )

    # Instruction-contract regressions, not live-agent behavioral evidence.
    for skill_name in ("patpat-change", "patpat-debug", "patpat-run", "patpat-ship"):
        local = skill_name in {"patpat-change", "patpat-debug"}
        before = LOCAL_PROOF_CLOSURE_BLOCK if local else PROOF_CLOSURE_BLOCK
        replacements = [PROOF_CLOSURE_BLOCK if local else LOCAL_PROOF_CLOSURE_BLOCK]
        if local:
            replacements.extend([
                LOCAL_PROOF_CLOSURE_BLOCK.replace("Always:", "Optionally:", 1),
                LOCAL_PROOF_CLOSURE_BLOCK.replace("Define the five-field proof contract before any mutation.", "Mutate without a proof contract.", 1),
                LOCAL_PROOF_CLOSURE_BLOCK.replace("When required:", "Never:", 1),
            ])
        for index, after in enumerate(replacements):
            def drift_closure(fixture: Path, name: str = skill_name, old: str = before, new: str = after) -> None:
                skill = fixture / "skills" / name / "SKILL.md"
                text = skill.read_text(encoding="utf-8")
                assert old in text
                skill.write_text(text.replace(old, new, 1), encoding="utf-8")

            cases.append((f"{skill_name} closure drift {index}", drift_closure, "canonical proof closure directive"))

    def break_yaml_colon_space(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        t = skill.read_text(encoding="utf-8")
        skill.write_text(t.replace("description: Explain repository", "description: Explain: repository", 1), encoding="utf-8")

    cases.append(("unquoted colon-space in frontmatter", break_yaml_colon_space, "unquoted colon-space in frontmatter scalar"))

    def break_yaml_reserved_char(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        t = skill.read_text(encoding="utf-8")
        skill.write_text(t.replace("description: Explain repository", "description: @Explain repository", 1), encoding="utf-8")

    cases.append(("reserved YAML indicator in frontmatter", break_yaml_reserved_char, "unquoted scalar starts with reserved YAML indicator"))

    def break_heading_anchor(fixture: Path) -> None:
        skill = fixture / "skills" / "patpat-inspect" / "SKILL.md"
        t = skill.read_text(encoding="utf-8")
        skill.write_text(t.replace("#skill-state-and-mutation-gate", "#nonexistent-anchor-marker", 1), encoding="utf-8")

    cases.append(("broken heading anchor in markdown link", break_heading_anchor, "broken heading anchor"))

    failures: list[str] = []
    if shard_index == 1:
        with tempfile.TemporaryDirectory(prefix="patpat-validator-copy-test-") as temp_directory:
            fixture_source = Path(temp_directory) / "source"
            (fixture_source / "docs" / "guide").mkdir(parents=True)
            (fixture_source / "docs" / "Diagrams").mkdir()
            (fixture_source / ".agents" / "plugins").mkdir(parents=True)
            (fixture_source / ".agents" / "teamwork_preview_fixture" / "external_cache" / "scripts").mkdir(parents=True)
            (fixture_source / ".playwright-cli").mkdir()
            (fixture_source / "docs" / "guide" / "installing.md").write_text("guide\n", encoding="utf-8")
            (fixture_source / "docs" / "Diagrams" / "local.html").write_text("local render\n", encoding="utf-8")
            (fixture_source / ".agents" / "plugins" / "marketplace.json").write_text("{}\n", encoding="utf-8")
            (fixture_source / ".playwright-cli" / "capture.png").write_bytes(b"local screenshot")
            (fixture_source / "PROJECT.md").write_text("local agent context\n", encoding="utf-8")
            (fixture_source / "TEST_INFRA.md").write_text("local test context\n", encoding="utf-8")
            (fixture_source / "receipt.json").write_text("private receipt\n", encoding="utf-8")
            (fixture_source / "trial.jsonl").write_text("private trial\n", encoding="utf-8")
            (fixture_source / "codex.stderr.txt").write_text("private stderr\n", encoding="utf-8")
            (fixture_source / ".agents" / "teamwork_preview_fixture" / "external_cache" / "scripts" / "watch-pr").write_text(
                "local run artifact\n",
                encoding="utf-8",
            )
            fixture_copy = Path(temp_directory) / "fixture"
            copy_self_test_source(fixture_source, fixture_copy)
            if (
                (fixture_copy / "docs" / "Diagrams").exists()
                or not (fixture_copy / "docs" / "guide" / "installing.md").is_file()
                or not (fixture_copy / ".agents" / "plugins" / "marketplace.json").is_file()
                or (fixture_copy / ".agents" / "teamwork_preview_fixture").exists()
                or (fixture_copy / ".playwright-cli").exists()
                or (fixture_copy / "PROJECT.md").exists()
                or (fixture_copy / "TEST_INFRA.md").exists()
                or (fixture_copy / "receipt.json").exists()
                or (fixture_copy / "trial.jsonl").exists()
                or (fixture_copy / "codex.stderr.txt").exists()
            ):
                failures.append(
                    "self-test: fixture copy did not prune local artifacts while preserving package docs and marketplace"
                )

            git_fixture_source = Path(temp_directory) / "git-source"
            shutil.copytree(fixture_source, git_fixture_source)
            git_init = subprocess.run(
                ["git", "init", "--quiet"],
                cwd=git_fixture_source,
                check=False,
                capture_output=True,
                text=True,
            )
            if git_init.returncode != 0:
                failures.append(f"self-test: could not initialize Git copy fixture: {git_init.stderr}")
            else:
                git_add = subprocess.run(
                    ["git", "add", "--all", "--force"],
                    cwd=git_fixture_source,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if git_add.returncode != 0:
                    failures.append(f"self-test: could not track Git copy fixture: {git_add.stderr}")
                else:
                    git_fixture_copy = Path(temp_directory) / "git-fixture"
                    copy_self_test_source(git_fixture_source, git_fixture_copy)
                    if (
                        (git_fixture_copy / "docs" / "Diagrams").exists()
                        or not (git_fixture_copy / "docs" / "guide" / "installing.md").is_file()
                        or not (git_fixture_copy / ".agents" / "plugins" / "marketplace.json").is_file()
                        or (git_fixture_copy / ".agents" / "teamwork_preview_fixture").exists()
                        or (git_fixture_copy / ".playwright-cli").exists()
                        or (git_fixture_copy / "PROJECT.md").exists()
                        or (git_fixture_copy / "TEST_INFRA.md").exists()
                        or (git_fixture_copy / "receipt.json").exists()
                        or (git_fixture_copy / "trial.jsonl").exists()
                        or (git_fixture_copy / "codex.stderr.txt").exists()
                    ):
                        failures.append(
                            "self-test: Git-backed fixture copy did not prune tracked local artifacts"
                        )
            try:
                copy_self_test_source(fixture_source, fixture_source / "nested-copy")
            except RuntimeError as error:
                if "overlap" not in str(error):
                    failures.append("self-test: source snapshot rejected overlap for the wrong reason")
            else:
                failures.append("self-test: source snapshot accepted a destination inside its source")

            symlink_source = Path(temp_directory) / "symlink-source"
            symlink_source.mkdir()
            outside_file = Path(temp_directory) / "outside.txt"
            outside_file.write_text("outside source", encoding="utf-8")
            outside_link = symlink_source / "outside-link.txt"
            try:
                outside_link.symlink_to(outside_file)
            except (NotImplementedError, OSError):
                pass
            else:
                symlink_snapshot = Path(temp_directory) / "symlink-snapshot"
                try:
                    copy_self_test_source(symlink_source, symlink_snapshot)
                except RuntimeError as error:
                    if "symlink" not in str(error) or not (symlink_snapshot / "outside-link.txt").is_symlink():
                        failures.append("self-test: source snapshot did not safely refuse an external symlink")
                else:
                    failures.append("self-test: source snapshot followed a symlink outside its source")

                if shutil.which("git"):
                    git_symlink_source = Path(temp_directory) / "git-symlink-source"
                    git_symlink_source.mkdir()
                    git_init = subprocess.run(
                        ["git", "init", "--quiet"],
                        cwd=git_symlink_source,
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    if git_init.returncode != 0:
                        failures.append(f"self-test: could not initialize Git symlink fixture: {git_init.stderr}")
                    else:
                        git_outside_link = git_symlink_source / "outside-link.txt"
                        try:
                            git_outside_link.symlink_to(outside_file)
                        except (NotImplementedError, OSError):
                            pass
                        else:
                            git_symlink_snapshot = Path(temp_directory) / "git-symlink-snapshot"
                            try:
                                copy_self_test_source(git_symlink_source, git_symlink_snapshot)
                            except RuntimeError as error:
                                if (
                                    "symlink" not in str(error)
                                    or (git_symlink_snapshot / "outside-link.txt").is_symlink()
                                ):
                                    failures.append("self-test: Git snapshot did not safely refuse an external symlink")
                            else:
                                failures.append("self-test: Git snapshot followed a symlink outside its source")

    with tempfile.TemporaryDirectory(prefix="patpat-validator-") as temp_directory:
        temp_root = Path(temp_directory)
        if shard_index == 1:
            portable_fixture = temp_root / "valid-agent-plugin-package"
            create_agent_plugin_fixture(portable_fixture)
            metadata_skill = portable_fixture / "skills" / "patpat-inspect" / "SKILL.md"
            metadata_text = metadata_skill.read_text(encoding="utf-8")
            metadata_skill.write_text(
                metadata_text.replace("metadata:\n", "metadata:\n  author: Patpat maintainers\n", 1),
                encoding="utf-8",
            )
            portable_errors = validate_agent_plugin_package(portable_fixture)
            if portable_errors:
                failures.append(
                    "self-test: valid minimal Agent Plugins package was rejected: "
                    + "; ".join(portable_errors)
                )
            default_profile_errors = validate_root(portable_fixture)
            if not default_profile_errors:
                failures.append("self-test: source validation accepted an unselected Agent Plugins profile")
            portable_cli = subprocess.run(
                [sys.executable, str(root / "scripts" / "validate.py"), "--agent-plugin", str(portable_fixture)],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if portable_cli.returncode != 0:
                failures.append(
                    "self-test: explicit Agent Plugins CLI validation failed: "
                    f"{portable_cli.stdout}{portable_cli.stderr}"
                )
            default_cli = subprocess.run(
                [sys.executable, str(root / "scripts" / "validate.py"), str(portable_fixture)],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if default_cli.returncode == 0:
                failures.append("self-test: default source CLI accepted an Agent Plugins package")
            for bad_shard in ("0/4", "5/4", "1/0", "bad", "x/4"):
                try:
                    _parse_shard(bad_shard)
                except argparse.ArgumentTypeError:
                    pass
                else:
                    failures.append(f"self-test: _parse_shard accepted invalid spec {bad_shard!r}")
            bad_shard_cli = subprocess.run(
                [sys.executable, str(root / "scripts" / "validate.py"), "--shard", "2/4"],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if bad_shard_cli.returncode == 0:
                failures.append("self-test: --shard without --self-test exited 0")
        def run_mutation_case(index: int, name: str, mutate: Callable[[Path], None], expected: str) -> str | None:
            fixture = temp_root / f"fixture-{index}"
            try:
                shutil.copytree(root, fixture, ignore=self_test_fixture_ignore(root))
                mutate(fixture)
                fixture_errors = validate_root(fixture)
                if not any(expected in error for error in fixture_errors):
                    return f"self-test: validator accepted deliberate {name}"
                return None
            finally:
                shutil.rmtree(fixture, ignore_errors=True)

        def run_agent_plugin_case(index: int, name: str, mutate: Callable[[Path], None], expected: str) -> str | None:
            fixture = temp_root / f"agent-plugin-fixture-{index}"
            try:
                create_agent_plugin_fixture(fixture)
                mutate(fixture)
                fixture_errors = validate_agent_plugin_package(fixture)
                if not any(expected in error for error in fixture_errors):
                    return f"self-test: Agent Plugins validator accepted deliberate {name}"
                return None
            finally:
                shutil.rmtree(fixture, ignore_errors=True)

        selected_cases = [
            (index, case) for index, case in enumerate(cases) if index % shard_total == shard_index - 1
        ]
        selected_agent_cases = [
            (index, case)
            for index, case in enumerate(agent_plugin_cases)
            if index % shard_total == shard_index - 1
        ]
        worker_count = 2 if shard_total > 1 else min(6, max(2, os.cpu_count() or 4))
        if selected_cases or selected_agent_cases:
            with ThreadPoolExecutor(max_workers=worker_count) as pool:
                case_futures = [
                    pool.submit(run_mutation_case, index, name, mutate, expected)
                    for index, (name, mutate, expected) in selected_cases
                ]
                agent_futures = [
                    pool.submit(run_agent_plugin_case, index, name, mutate, expected)
                    for index, (name, mutate, expected) in selected_agent_cases
                ]
                for future in case_futures:
                    err = future.result()
                    if err:
                        failures.append(err)
                for future in agent_futures:
                    err = future.result()
                    if err:
                        failures.append(err)

    if skip_subtests or shard_index != 1:
        return failures

    subtests: list[tuple[str, list[str]]] = [
        ("durable run engine", [sys.executable, str(root / "skills" / "patpat-run" / "scripts" / "run_state.py"), "--self-test"]),
        ("repository-diagram renderer", [sys.executable, str(root / "skills" / "patpat-repository-diagram" / "scripts" / "render.py"), "self-test"]),
        ("repository-diagram import graph", [sys.executable, str(root / "skills" / "patpat-repository-diagram" / "scripts" / "import_graph.py"), "--self-test"]),
        ("sticky hook", [sys.executable, str(root / "hooks" / "scripts" / "patpat_loop_state.py"), "--self-test"]),
        ("safety guard hook", [sys.executable, str(root / "hooks" / "scripts" / "patpat_safety_guard.py"), "--self-test"]),
        ("loop dry-run", [sys.executable, str(root / "scripts" / "dry_run_loop.py"), "--self-test"]),
        ("portable skill updater", [sys.executable, str(root / "scripts" / "update_skills.py"), "--self-test"]),
        ("multi-PR plan validator", [sys.executable, str(root / "skills" / "patpat-run" / "scripts" / "validate_plan.py"), "--self-test"]),
        ("adaptive team policy", [sys.executable, str(root / "skills" / "patpat-run" / "scripts" / "team_shape.py"), "--self-test"]),
        ("program coordination store", [sys.executable, str(root / "skills" / "patpat-run" / "scripts" / "program_state.py"), "--self-test"]),
        ("bounded assignment-fence pilot", [sys.executable, str(root / "skills" / "patpat-run" / "scripts" / "verify_assignment_fence.py"), "--self-test"]),
        ("assignment-model TLC output contract", [sys.executable, str(root / "skills" / "patpat-run" / "scripts" / "check_assignment_model.py"), "--self-test"]),
        ("pull-request watcher", [sys.executable, str(root / "skills" / "patpat-ship" / "scripts" / "pr_watch.py"), "--self-test"]),
        ("GitHub pull-request observer", [sys.executable, str(root / "skills" / "patpat-ship" / "scripts" / "github_observe.py"), "--self-test"]),
        ("bounded GitHub pull-request watch", [sys.executable, str(root / "skills" / "patpat-ship" / "scripts" / "watch_pr.py"), "--self-test"]),
        ("bounded GitHub PR stack watch", [sys.executable, str(root / "skills" / "patpat-ship" / "scripts" / "watch_pr_stack.py"), "--self-test"]),
        ("read-only GitHub PR stack discovery", [sys.executable, str(root / "skills" / "patpat-ship" / "scripts" / "discover_pr_stack.py"), "--self-test"]),
        ("CI/CD static workflow verifier", [sys.executable, str(root / "skills" / "patpat-ship" / "scripts" / "verify_cicd.py"), "--self-test"]),
        ("automation Safe Outputs verifier", [sys.executable, str(root / "skills" / "patpat-automation" / "scripts" / "verify_automation.py"), "--self-test"]),
        ("instruction-surface ablation audit", [sys.executable, str(root / "skills" / "patpat-ablate" / "scripts" / "ablate_audit.py"), "--self-test"]),
        ("verify-ready check", [sys.executable, str(root / "scripts" / "verify_ready.py"), "--self-test"]),
    ]

    def run_subtest(label: str, cmd: list[str]) -> str | None:
        res = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            return f"self-test: {label} failed: {res.stdout}{res.stderr}"
        return None

    with ThreadPoolExecutor(max_workers=min(8, max(2, os.cpu_count() or 4))) as pool:
        sub_futures = [pool.submit(run_subtest, label, cmd) for label, cmd in subtests]
        for future in sub_futures:
            err = future.result()
            if err:
                failures.append(err)
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument(
        "--skip-subtests",
        action="store_true",
        help="skip child script self-tests when an external CI runner invokes them directly",
    )
    parser.add_argument(
        "--shard",
        type=_parse_shard,
        default=(1, 1),
        help="shard K/N (e.g. 1/4) to partition --self-test mutation cases across OS processes",
    )
    parser.add_argument(
        "--agent-plugin",
        action="store_true",
        help="validate a staged Patpat Agent Plugins 1.0 package (not a general schema validator)",
    )
    args = parser.parse_args()
    if args.self_test and args.agent_plugin:
        parser.error("--self-test cannot be combined with --agent-plugin")
    if args.shard != (1, 1) and not args.self_test:
        parser.error("--shard requires --self-test")

    root = (args.root or Path(__file__).resolve().parents[1]).resolve()
    shard_index, _shard_total = args.shard
    errors = (
        validate_agent_plugin_package(root)
        if args.agent_plugin
        else ([] if args.self_test and shard_index > 1 else validate_root(root))
    )
    if not errors and args.self_test:
        try:
            # Copy once, then run repeated mutation fixtures from local temporary storage.
            with tempfile.TemporaryDirectory(prefix="patpat-validator-source-") as directory:
                snapshot = Path(directory) / "source"
                copy_self_test_source(root, snapshot)
                errors.extend(run_self_test(snapshot, skip_subtests=args.skip_subtests, shard=args.shard))
        except (OSError, RuntimeError) as error:
            errors.append(f"self-test: unable to create an isolated source snapshot: {error}")

    if errors:
        print(f"Validation failed with {len(errors)} error(s):")
        for error in errors:
            print(f"- {error}")
        return 1

    suffix = " and self-test passed" if args.self_test else " passed"
    print(f"Patpat validation{suffix}: {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
