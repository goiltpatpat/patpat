# Regression-First Playbook

Read fix root causes, [proof over proxy](../principles/proof-over-proxy.md), and smallest safe change.

Apply for test-first work or when a cheap deterministic regression target exists. For new slices, never bulk-generate a horizontal test suite upfront (locks in imagined internals and mock theatre); iterate one vertical red -> minimal green -> refactor cycle per behavior seam.

1. Reproduce on the authoritative surface when safe; else trace the contract or use an isolated surrogate and note the missing runtime proof.
2. Add or pick the narrowest test failing for the exact causal reason.
3. Observe the failure before any production edit. Confirm it is not setup noise or a false positive.
4. Do not silently skip: if fail-before cannot run, state why and run the closest executable check.
5. Implement the root-cause patch without weakening tests to fit broken code.
6. Confirm the focused test passes, then rerun the original repro (or predeclared non-triggering check, keeping status `partially verified`).
7. Report fail-before and pass-after on the same check. Keep broad harness rewrites out of the patch.
