# Git and Ship Rules

Full delivery, remote-write, CI-flake, and non-Git workspace rules referenced by the [operating protocol](operating-protocol.md#git-and-ship).

## Delivery intent and authority

Explicit `/patpat` or `$patpat` activation authorizes the Patpat loop, the 5-field proof contract before mutating edits, and authoritative-surface verify. It does not by itself force independent review or a PR.

Default commit-and-PR requires delivery intent. Recognize delivery intent, continuation, opt-out, and `land`/`merge` by meaning in any language: commit/PR/ship (`open a PR`, `commit`, `ship it`, e.g. Thai `"เปิด PR"`, `"ส่ง PR"`, `"คอมมิต"`), continuation (`overnight`, `going to bed`, `don't stop`, e.g. `"ทำยาวๆ เลย เดี๋ยวไปนอน"`), or explicit `land`/`merge` (e.g. `"เมิร์จเลย"`). Opt out with `don't commit`, `don't open a PR`, or `local only` (e.g. `"แก้แค่ในเครื่อง ไม่ต้อง commit"`).

Without delivery intent, small (`< 4` files, `< 250` changed lines) local reversible edits use proof, focused verify, and REPORT (no review, no PR); multi-file behavioral edits (`>= 4` files or `>= 250` changed lines) and auth, billing, secrets, schema/migration, architecture, or cross-cutting work still require review. Delivery intent authorizes only the verified in-scope commit, non-force push, and one ready PR—never merge, publish, deploy, force-push, deletion, or risky security edits. Configured credentials grant no push authority; remote Git writes stay fail-closed.

## Merge and CI flake policy

Continuation (`overnight`, `going to bed`, `don't stop`) stops merge-ready at the PR. Merge only on explicit `land`/`merge` (not later withdrawn) when the head passes its provider gate per [authorized delivery](../playbooks/authorized-delivery.md) with exact-head verify and review receipts; never auto-merge or merge via the GitHub connector; require explicit authorization for release/tag. Treat `ship it` as commit-and-PR. Never land a real CI failure.

Retrigger an infrastructure flake at most once, only within existing delivery authority for that pull request, and never by pushing an empty commit or rerunning a job that deploys, publishes, or writes externally. A repeated failure earns no further retrigger; inspect its job logs and reclassify.

## Pause gates and non-production deploys

Always pause for force-push to shared branches, production deploy, package publish, data deletion, secret rotation, and risky auth, billing, or permission changes; explain blast radius, safer alternative, rollback, and verification before continuing.

A non-production deploy that Patpat starts, such as a preview, staging, or shared test link, runs only when the user names it, after fresh verify and independent review, and with a stated rollback; a non-production deploy a provider runs automatically from an authorized push follows that push's delivery gates.

Restarting a `localhost` / loopback dev server is local reversible work; exposing an external tunnel or preview URL (`trycloudflare.com`, staging, preview) is a non-production deploy governed above.

## Non-Git workspaces and ownership

If the workspace is not a Git repository, state before the first edit that changes have no Git rollback, then either ask before `git init` or copy only in-scope non-secret target files (never `.env*`, private keys, certs, or credentials) to a scratch snapshot named in `Cleanup`. In non-Git workspaces, Git-only checks and workflows (`git status`/`git diff` verification commands, Git worktree isolation, Git delivery/PR routes, `patpat-run`, and `verify_review.py --root` HEAD binding) stay unavailable; use task-native authoritative verification, snapshot/SHA-256 diffing, and serial single-owner edits unless a host-enforced filesystem+process sandbox isolates workers.

Read-only work never ships. Workers never ship. The parent ships.
