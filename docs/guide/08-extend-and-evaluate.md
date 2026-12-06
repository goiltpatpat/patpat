# Extend and Evaluate Patpat

Keep Patpat's core small. Add repository-specific truth at the narrowest layer that can enforce it.

## Choose the extension point

| Need | Extension |
| --- | --- |
| One durable engineering invariant | Add a short principle reference |
| A repeatable sequence inside the main loop | Add a playbook |
| A focused operation users invoke directly | Add a skill folder with `SKILL.md` |
| Proof against a real project surface | Add or maintain a project verifier |
| Host-specific read-only behavior | Add a thin native adapter only when the host contract is proven |

Use the [extension reference](./extending.md) for structure and validation details.

## Prefer a project verifier

The highest-value extension is often a verifier that can drive the real application, inspect the authoritative state, and clean up safely. Keep environment knowledge with the project instead of expanding the general plugin with one repository's commands. Give each verifier a small feature map that links user claims to source entry points, exact exercises, proof surfaces, prerequisites, and cleanup. Prove one mapped feature before treating a new verifier as usable; maintainers later drive every mapped feature or record why it is unreachable.

```text
/patpat create a project verifier for the import flow. It must seed a fixture, run the real command, inspect persisted rows, and remove test data.
```

## Write operational skill text

Each skill lives in its own folder and uses a `SKILL.md` with `name` and `description` frontmatter. Write imperative instructions. State inputs, stop conditions, proof, and outputs. Reference detailed material instead of repeating the operating protocol.

Every sentence in an entry skill costs context on every activation. Before and after an edit, measure it with `python3 scripts/context_footprint.py --entry skills/<name>/SKILL.md --depth 0`; depth 1 adds every directly linked Markdown file, one hop only. An agent reads only the links its route needs, but can follow them further, so raise `--depth` to see deeper chains. Prefer an edit that keeps the entry footprint flat or smaller.

## Evaluate behavior, not prose

Test whether the skill triggers on representative prompts, reads the required sources, follows its constraints, and produces the expected evidence. Use the user-authorized project and only an already-approved isolation surface when independent state is necessary; do not create a canary or disposable project solely for evaluation. If required isolation is unavailable, mark that criterion `INCONCLUSIVE` and continue only with safe, non-mutating checks. Review actual files and actions; do not score an agent from its self-report alone.

Patpat's deterministic eval scripts are contract tests, not live-agent evidence. Record host, revision, prompt, observed actions, artifacts, and evidence limits for any live trial. Keep repeat-rate claims `INCONCLUSIVE` when safe independent trials cannot be run. Do not publish private transcripts or receipts without explicit authorization.

## Learn only durable lessons

Convert a recurring failure into the smallest structural prevention: a boundary check, validator, playbook step, or principle. Do not add a rule for one unusual session. Do not edit a skill invisibly inside unrelated feature work.

## Audit and ablate instruction surfaces

Before adding always-on prose to `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, or host rules/skills, run [`patpat-ablate`](../../skills/patpat-ablate/SKILL.md) (`python3 skills/patpat-ablate/scripts/ablate_audit.py --root .`) to measure token weight and triage existing rules into **Delete** (restates code), **Enforce-then-Delete** (convert to a mechanical check and prove it catches a violation before removing prose), or **Keep-or-Defer** (irreducible judgment or explicit-only skill). For contested prose, use blinded 3-arm ablation (Full vs Domain-Only vs Minimal Root) with a pre-registered prune rule.

Next: [Recipes and failure modes](./09-recipes-and-failure-modes.md).
