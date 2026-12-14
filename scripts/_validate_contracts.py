"""Pure-data contract tables and constants for scripts/validate.py."""

from __future__ import annotations

import re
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
- When required: [`patpat-review`](../patpat-review/SKILL.md) for delivery intent, auth/security/billing/secrets, schema/migration, architecture or cross-cutting scope, durable-run LEARN or REPORT, land/merge, or another operating-protocol review gate.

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
        (
            NON_PRODUCTION_DEPLOY_SENTENCE,
            "auth/billing/secrets/schema/migration/architecture/cross-cutting",
        ),
        "non-production deploy and schema-migration review contract",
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
