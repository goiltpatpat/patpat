#!/usr/bin/env python3
"""Inspect or clear the repo-scoped Patpat friction inbox for /patpat-learn.

Reads `<git-dir>/patpat/friction-inbox.jsonl` (populated only when patpat-stop-gate
catches a real violation) and aggregates recurring categories with deterministic
confidence scores (0.35 / 0.65 / 0.85) as proposal-only candidates.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import tempfile
from typing import Any, Sequence


def resolve_git_dir(start: Path) -> Path | None:
    """Resolve `.git` directory (supporting worktree gitfile pointers) without spawning git."""
    if not start.is_dir():
        return None
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        dot_git = candidate / ".git"
        if dot_git.is_dir():
            return dot_git
        if dot_git.is_file():
            try:
                first = dot_git.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
            except (OSError, IndexError):
                return None
            if first.lower().startswith("gitdir:"):
                raw = first.split(":", 1)[1].strip()
                target = Path(raw)
                resolved = target if target.is_absolute() else (candidate / target).resolve()
                return resolved if resolved.is_dir() else None
    return None


def inbox_path_for(root: Path) -> Path | None:
    gdir = resolve_git_dir(root)
    return (gdir / "patpat" / "friction-inbox.jsonl") if gdir is not None else None


def confidence_for_count(count: int) -> float:
    if count >= 3:
        return 0.85
    if count == 2:
        return 0.65
    return 0.35


def summarize_inbox(root: Path, *, min_count: int = 1) -> dict[str, Any]:
    path = inbox_path_for(root)
    if path is None or not path.is_file():
        return {
            "schema": "patpat-friction-inbox/v1",
            "inbox_path": path.as_posix() if path else None,
            "total_events": 0,
            "candidates": [],
        }

    counts: Counter[str] = Counter()
    samples: dict[str, list[str]] = defaultdict(list)
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(rec, dict):
            continue
        cat = str(rec.get("category") or "other")
        counts[cat] += 1
        total += 1
        reason = str(rec.get("reason") or "").strip()
        if reason and len(samples[cat]) < 3 and reason not in samples[cat]:
            samples[cat].append(reason[:160])

    candidates = [
        {
            "category": cat,
            "count": cnt,
            "confidence": confidence_for_count(cnt),
            "sample_reasons": samples[cat],
        }
        for cat, cnt in counts.most_common()
        if cnt >= min_count
    ]
    return {
        "schema": "patpat-friction-inbox/v1",
        "inbox_path": path.as_posix(),
        "total_events": total,
        "candidates": candidates,
    }


def render_text(summary: dict[str, Any]) -> str:
    lines = [
        f"Patpat Friction Inbox ({summary['inbox_path'] or 'no git dir'})",
        f"Total recorded stop-gate events: {summary['total_events']}",
    ]
    if not summary["candidates"]:
        lines.append("Candidates: 0 (no recurring friction meets threshold)")
        return "\n".join(lines)
    for item in summary["candidates"]:
        lines.append(
            f"  - {item['category']}: count={item['count']} confidence={item['confidence']:.2f}"
        )
        for sample in item["sample_reasons"]:
            lines.append(f"      e.g. {sample}")
    return "\n".join(lines)


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="patpat-friction-") as td:
        repo = Path(td) / "repo"
        (repo / ".git" / "patpat").mkdir(parents=True)
        inbox = repo / ".git" / "patpat" / "friction-inbox.jsonl"
        events = [
            {"category": "unverified_ui", "reason": "Unverified UI edits (App.tsx)"},
            {"category": "unverified_ui", "reason": "Unverified UI edits (Chat.tsx)"},
            {"category": "unverified_ui", "reason": "Unverified UI edits (Card.tsx)"},
            {"category": "stale_verify", "reason": "Stale verify: edited (a.ts)"},
        ]
        inbox.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")

        s1 = summarize_inbox(repo, min_count=1)
        if s1["total_events"] != 4 or len(s1["candidates"]) != 2:
            raise AssertionError(f"unexpected summary: {s1}")
        top = s1["candidates"][0]
        if top["category"] != "unverified_ui" or top["count"] != 3 or top["confidence"] != 0.85:
            raise AssertionError(f"unexpected top candidate: {top}")

        s2 = summarize_inbox(repo, min_count=2)
        if len(s2["candidates"]) != 1 or s2["candidates"][0]["category"] != "unverified_ui":
            raise AssertionError(f"min_count=2 filter failed: {s2}")

        # Worktree .git file pointer support.
        wt = Path(td) / "wt"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {(repo / '.git').as_posix()}\n", encoding="utf-8")
        s_wt = summarize_inbox(wt, min_count=2)
        if s_wt["total_events"] != 4:
            raise AssertionError(f"worktree gitdir resolution failed: {s_wt}")

        # Nonexistent root and stale gitdir pointer must fail closed.
        if resolve_git_dir(Path(td) / "missing-dir") is not None:
            raise AssertionError("nonexistent root must return None")
        stale_wt = Path(td) / "stale-wt"
        stale_wt.mkdir()
        (stale_wt / ".git").write_text(f"gitdir: {(Path(td) / 'no-such-gitdir').as_posix()}\n", encoding="utf-8")
        if resolve_git_dir(stale_wt) is not None:
            raise AssertionError("stale gitdir pointer must return None")

    print("friction_inbox self-test: ok")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--min-count", type=int, default=2)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--clear", action="store_true", help="remove recorded inbox events")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.clear:
        p = inbox_path_for(args.root)
        if p and p.is_file():
            p.unlink()
            print(f"Cleared {p.as_posix()}")
        else:
            print("Friction inbox already empty.")
        return 0
    summary = summarize_inbox(args.root, min_count=max(1, args.min_count))
    print(json.dumps(summary, indent=2) if args.json else render_text(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
