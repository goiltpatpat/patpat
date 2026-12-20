# Verification Standards and Isolation

Companion reference for [`patpat-verify`](../SKILL.md). Load when classifying broader-suite failures, isolating live runtimes, or applying claim-adaptive proof rules.

## Broader-suite failure classification

A broader-suite failure counts as `pre-existing` only when the exact same test fails with the same signature on the pinned base SHA in an equivalent environment inside a temporary worktree outside the repository, removed afterward with `git worktree remove` (or, in a non-Git workspace, against an unmodified pre-edit snapshot in a clean temporary directory removed on cleanup; otherwise classify it as `unclassified`, never assumed `pre-existing`). That worktree or snapshot directory is diagnostic only, never part of the candidate, and requires no proof-contract revision.

- If the base run cannot be made equivalent, classify the failure as `unclassified`; otherwise classify it as `new`.
- Any `new` or `unclassified` failure blocks `verified`.
- A `pre-existing` failure may accompany `verified` only when explicitly listed and when it does not exercise the changed behavior.

## Runtime isolation

When verifying live servers, browsers, or databases:

- Bind isolated ports and use temporary data/profile directories (`mktemp`) so all runtime state stays ephemeral.
- Keep default user ports, shared browser profiles, and persistent databases untouched so parallel workers and verification runs never interfere with live sessions.
- Clean up all temporary processes and directories on exit.

## Claim-adaptive verification and fresh binding

| Claim type | Required proof standard |
| --- | --- |
| Behavioral | Vary asymmetric, non-degenerate inputs (never identical or palindromic fixtures that mask swapped fields or short-circuits), error branches, and state transitions through the authoritative interface, asserting literal observed output or material effect against an independent or spec oracle. When a new test is the primary behavioral proof for changed logic, prefer an installed mutation runner (`mutmut`, `cargo-mutants`, `stryker`) on changed lines; when unavailable, confirm mutation resilience with a one-line scratch fault diff (invert the condition or early-return, verify the test fails, then revert immediately). |
| Visual / Interactive UI | Exercise the live rendered app on an isolated runtime (ephemeral port and browser profile), observe zero unexpected console, page, or network errors, and re-capture fresh evidence after any code or asset edit. Use accessibility/DOM snapshots for interactive flows and state assertions; for responsive, layout, CSS, or contrast edits, also verify programmatic overflow/geometry (`scrollWidth <= innerWidth` across Mobile `~375px` and Desktop `~1280px+` viewports) plus direct rendered screenshot inspection (accessibility/DOM snapshots alone are blind to CSS/visual regressions). Builds, typechecks, and unit tests alone never satisfy visual/UI claims—mark `partially verified` if a real browser check was not run. |
| Static | Run deterministic structure, schema, type, or content checks on the authoritative artifact; skip runtime theater for non-runtime claims. |
| Proxy rejection | Fixtures and mocks isolate contracts but never replace the real system for system-level claims. Reject mock-call counts, copied constants, self-referential expected values, narrative summaries, and clean compilation as sole behavioral proof. If a behavioral claim has no observable oracle, report `INCONCLUSIVE`. |
| Fresh binding | Bind evidence to the exact candidate revision or reproducible working-tree snapshot plus material inputs, environment, and oracle. For push-, PR-, or delivery-bound claims, run at the committed head or validate a durable receipt via [delivery proof](../../patpat-run/references/delivery-proof.md) (proven tree equals head tree on a clean checkout; report as reused). Checks depending on commit identity (Git history, derived versions) must run at the head. Reject stale, cached, or transferred logs. |

Inspect artifacts and results directly rather than trusting an implementing agent's summary. For high-risk boundaries, obtain an independent review without leaking the intended conclusion.
