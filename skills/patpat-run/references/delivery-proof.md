# Delivery Proof

Contract between durable state and delivery deciding which proof covers a commit, when each gate is checked, what a slice or program may deliver, and what a merge must prove. Neither store grants authority; [default delivery](../../patpat-loop/playbooks/default-delivery.md) still reacquires it.

## Decisions

**A proof covers content, and a commit is bound by its tree.** A run receipt covers head `H` when:
1. The proven worktree tree equals `H^{tree}`, and the recorded commit is `H` or an ancestor of `H`.
2. The checkout is clean at `H`.

The receipt records that tree, staying valid across staging and committing. A program verdict names a commit directly (1 holds by identity; `check-delivery` enforces 2).

**Admission and exact-head proof are separate gates on the same receipts.**

| Gate | Asks | Passes when | Survives |
| --- | --- | --- | --- |
| `commit` | May staged content become a commit? | Receipts cover worktree; index holds exact content | Nothing: run after staging |
| `ship` | May head be pushed or exposed in a PR? | Receipts cover worktree; checkout is clean at `HEAD` | Push, PR creation |
| `merge` | May head land? | `ship`; `explicit-merge`; ready `pr_watch` receipt bound to `HEAD`; `HEAD` contains current base | Until any of those change |

All three refuse at `BLOCKED`. Proof-first is default (delivery intent often arrives late); commit-first is required when proof depends on commit identity (e.g., `git log` or Git-derived version). Skip `commit` when content is already committed.

**`REPORT` stays terminal; evaluating a gate is not recording.** Per [execution graph](../../patpat-loop/references/execution-graph.md), delivery follows `REPORT` without reopening the run (all three gates can pass at `REPORT`, or the run can stay open until delivery finishes). A new head or late `land` starts a new scoped run at that head; nothing reopens a run or transfers approval.

**Slice vs whole-program delivery:**
- *Slice:* `check-delivery --unit <id>`. Unit and all transitive dependencies are complete with fresh evidence; checkout is clean at unit head; siblings may be pending. Does not read the program delivery gate.
- *Whole program:* `check-delivery` without `--unit`. Every unit is complete, delivery gate is open, and one unit transitively depends on every other unit and contains their heads (derived, not stored; e.g., stack tip or final integration unit with whole-system proof). Independent units cannot open the whole-program gate.

**Merge containment.** `HEAD` must contain the current base (`--base-head` from fresh fetch) so merge commit, squash, or fast-forward produces the proven tree. After a queue sibling lands, the next slice updates onto the new base, records its new head, and proves again.

**One gate per head.** Program unit / integrated head uses `program_state.py check-delivery`; other durable work uses `run_state.py check-gate`.

## Detailed reference

Load [delivery proof reference](delivery-proof-reference.md) on demand for exact POSIX CLI commands (`run_state.py`, `program_state.py`, `github_observe.py`), Python signatures, failure-mode recovery table, and receipt-file limits.
