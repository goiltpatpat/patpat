# Patpat scripts

Tooling in `scripts/` splits into **user-facing package & validation tools** and **internal verification, audit, and evaluation harnesses**. All scripts use Python 3.11+ with the standard library.

## User-facing tooling

| Script | Purpose |
| --- | --- |
| `validate.py` | Validate Patpat manifests, skill frontmatter, ontology graph, pinned protocol contracts, hooks, and internal links (`--self-test` runs validator contract tests). |
| `stage_plugin.py` | Stage a clean, allowlisted multi-host Patpat distribution without local Memory Bank, `docs/diagrams/`, or test corpora. |
| `stage_agent_plugin.py` | Stage a portable Agent Plugins 1.0 package with projected skill frontmatter and standard root manifest. |
| `install_skills.py` | Install canonical skills into an explicit Agent Skills directory with conflict refusal, atomic promotion, rollback, `--status`, and `--verify-ready`. |
| `update_skills.py` | Safely update an existing portable `install_skills.py` copy installation with backup and lock protection. |
| `verify_ready.py` | Verify host environment, `/patpat` discovery, hook status, and core route presence. |
| `check_attribution.py` | Enforce repository attribution policy (no AI-agent `Co-Authored-By:` trailers or generated-with footers). |

## Internal verification, audit, and eval harnesses

| Script | Purpose |
| --- | --- |
| `eval_adversarial_controls.py` | Adversarial safety and authority-boundary control checks. |
| `eval_routing.py` | Skill trigger and route-catalog evaluation harness. |
| `context_footprint.py` | Measure prompt-time skill metadata and context footprint across hosts. |
| `dry_run_loop.py` | Deterministic dry-run harness for the Patpat loop state machine and gates. |
| `run_ci_suite.py` | Parallel CI test suite runner backing `contracts` and `windows-paths` GitHub Actions jobs. |
| `sanitize_logs.py` | Redact secrets and machine-local paths from evaluation logs. |
