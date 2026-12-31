#!/usr/bin/env python3
"""Inspect or clear the repo-scoped Patpat friction inbox for /patpat-learn.

Reads `<git-dir>/patpat/friction-inbox.jsonl` (populated only when patpat-stop-gate
catches a real violation) and aggregates recurring categories with deterministic
confidence scores (0.35 / 0.65 / 0.85) as proposal-only candidates.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Sequence

MAX_ARCHIVE_LINES = 500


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


def archive_path_for(root: Path) -> Path | None:
    gdir = resolve_git_dir(root)
    return (gdir / "patpat" / "friction-archive.jsonl") if gdir is not None else None


def _atomic_write_lines(target: Path, lines: list[str]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}-", suffix=".tmp", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp_path, target)
    except OSError:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def graduate_category(root: Path, category: str) -> dict[str, Any]:
    """Atomically move entries of `category` from friction-inbox.jsonl to friction-archive.jsonl."""
    inbox = inbox_path_for(root)
    archive = archive_path_for(root)
    if inbox is None or archive is None or not inbox.is_file():
        return {
            "category": category,
            "graduated": 0,
            "remaining": 0,
            "archive_path": archive.as_posix() if archive else None,
        }

    matched: list[str] = []
    remaining: list[str] = []
    grad_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for line in inbox.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            rec = json.loads(stripped)
        except json.JSONDecodeError:
            remaining.append(stripped)
            continue
        if isinstance(rec, dict) and str(rec.get("category") or "other") == category:
            rec["graduated_at"] = grad_ts
            matched.append(json.dumps(rec))
        else:
            remaining.append(stripped)

    if matched:
        existing_archive = (
            archive.read_text(encoding="utf-8-sig", errors="replace").splitlines()
            if archive.is_file()
            else []
        )
        _atomic_write_lines(archive, (existing_archive + matched)[-MAX_ARCHIVE_LINES:])
        if remaining:
            _atomic_write_lines(inbox, remaining)
        else:
            inbox.unlink(missing_ok=True)

    return {
        "category": category,
        "graduated": len(matched),
        "remaining": len(remaining),
        "archive_path": archive.as_posix(),
    }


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
    files_by_cat: dict[str, list[str]] = defaultdict(list)
    latest_ts: dict[str, str] = {}
    total = 0
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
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
        ts = str(rec.get("ts") or "").strip()
        if ts and ts > latest_ts.get(cat, ""):
            latest_ts[cat] = ts
        rec_files = rec.get("files")
        if isinstance(rec_files, list):
            for fname in rec_files:
                fs = str(fname).strip()
                if fs and len(files_by_cat[cat]) < 6 and fs not in files_by_cat[cat]:
                    files_by_cat[cat].append(fs)
        reason = str(rec.get("reason") or "").strip()
        if reason and len(samples[cat]) < 3 and reason not in samples[cat]:
            samples[cat].append(reason[:160])

    candidates = [
        {
            "category": cat,
            "count": cnt,
            "confidence": confidence_for_count(cnt),
            **({"latest_ts": latest_ts[cat]} if cat in latest_ts else {}),
            **({"files": files_by_cat[cat]} if files_by_cat[cat] else {}),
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
        meta = [f"count={item['count']}", f"confidence={item['confidence']:.2f}"]
        if item.get("latest_ts"):
            meta.append(f"latest={item['latest_ts']}")
        if item.get("files"):
            meta.append(f"files={','.join(item['files'])}")
        lines.append(f"  - {item['category']}: {' '.join(meta)}")
        for sample in item["sample_reasons"]:
            lines.append(f"      e.g. {sample}")
    return "\n".join(lines)


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="patpat-friction-") as td:
        repo = Path(td) / "repo"
        (repo / ".git" / "patpat").mkdir(parents=True)
        inbox = repo / ".git" / "patpat" / "friction-inbox.jsonl"
        events = [
            {"ts": "2026-12-30T01:00:00Z", "category": "unverified_ui", "files": ["App.tsx"], "reason": "Unverified UI edits (App.tsx)"},
            {"ts": "2026-12-30T02:00:00Z", "category": "unverified_ui", "files": ["Chat.tsx"], "reason": "Unverified UI edits (Chat.tsx)"},
            {"ts": "2026-12-31T03:00:00Z", "category": "unverified_ui", "files": ["Card.tsx"], "reason": "Unverified UI edits (Card.tsx)"},
            {"ts": "2026-12-31T04:00:00Z", "category": "stale_verify", "files": ["a.ts"], "reason": "Stale verify: edited (a.ts)"},
        ]
        # Write with UTF-8 BOM to verify BOM-safe parsing & graduation.
        inbox.write_bytes(b"\xef\xbb\xbf" + ("\n".join(json.dumps(e) for e in events) + "\n").encode("utf-8"))

        s1 = summarize_inbox(repo, min_count=1)
        if s1["total_events"] != 4 or len(s1["candidates"]) != 2:
            raise AssertionError(f"unexpected summary: {s1}")
        top = s1["candidates"][0]
        if (
            top["category"] != "unverified_ui"
            or top["count"] != 3
            or top["confidence"] != 0.85
            or top.get("latest_ts") != "2026-12-31T03:00:00Z"
            or top.get("files") != ["App.tsx", "Chat.tsx", "Card.tsx"]
        ):
            raise AssertionError(f"unexpected top candidate: {top}")
        rendered = render_text(s1)
        if "latest=2026-12-31T03:00:00Z" not in rendered or "files=App.tsx,Chat.tsx,Card.tsx" not in rendered:
            raise AssertionError(f"render_text missing ts/files metadata: {rendered}")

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

        # Category graduation archives matching events atomically and preserves remaining categories.
        grad = graduate_category(repo, "unverified_ui")
        if grad["graduated"] != 3 or grad["remaining"] != 1:
            raise AssertionError(f"unexpected graduation result: {grad}")
        arch = archive_path_for(repo)
        if arch is None or not arch.is_file() or len(arch.read_text(encoding="utf-8").splitlines()) != 3:
            raise AssertionError("expected 3 archived records")
        if summarize_inbox(repo, min_count=1)["total_events"] != 1:
            raise AssertionError("expected 1 remaining inbox event after graduation")
        # Idempotent re-graduation of already-cleared category
        grad2 = graduate_category(repo, "unverified_ui")
        if grad2["graduated"] != 0 or grad2["remaining"] != 1:
            raise AssertionError(f"re-graduation must be idempotent: {grad2}")
        # Graduating last remaining category removes empty inbox file
        grad3 = graduate_category(repo, "stale_verify")
        if grad3["graduated"] != 1 or grad3["remaining"] != 0 or inbox.exists():
            raise AssertionError(f"graduating final category should remove inbox: {grad3}")

    print("friction_inbox self-test: ok")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--min-count", type=int, default=2)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--graduate", metavar="CATEGORY", help="archive resolved events for one category")
    parser.add_argument("--clear", action="store_true", help="remove all recorded inbox events")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.graduate:
        res = graduate_category(args.root, args.graduate)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Graduated {res['graduated']} '{res['category']}' event(s) -> {res['archive_path'] or 'none'} ({res['remaining']} remaining)")
        return 0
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
