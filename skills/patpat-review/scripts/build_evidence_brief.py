#!/usr/bin/env python3
"""Compile a deterministic, compaction-proof Evidence Brief for cold-context review and PRs."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

UI_EXTENSIONS = frozenset(
    {
        ".astro",
        ".cshtml",
        ".css",
        ".ejs",
        ".erb",
        ".hbs",
        ".htm",
        ".html",
        ".jinja",
        ".jinja2",
        ".jsx",
        ".less",
        ".njk",
        ".pug",
        ".razor",
        ".sass",
        ".scss",
        ".svelte",
        ".tsx",
        ".twig",
        ".vue",
    }
)
SENSITIVE_PATH_RE = re.compile(
    r"(?:^|/)(?:[^/]*(?:auth|billing|secret|schema|migrat)[^/]*|\.github/workflows)(?:/|$)",
    re.IGNORECASE,
)
MAX_RECEIPT_BYTES = 128 * 1024


def _run_git(root: Path, args: list[str], timeout: float = 5.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (subprocess.SubprocessError, OSError) as exc:
        return 1, "", str(exc)


def _parse_porcelain_files(porcelain: str) -> list[str]:
    files: list[str] = []
    for raw_line in porcelain.splitlines():
        if len(raw_line) < 4:
            continue
        entry = raw_line[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        if len(entry) >= 2 and entry[0] == '"' and entry[-1] == '"':
            entry = entry[1:-1]
        if entry:
            files.append(entry.replace("\\", "/"))
    return sorted(dict.fromkeys(files))


def _count_diff_lines(diff_text: str) -> tuple[int, int]:
    added = 0
    removed = 0
    for line in diff_text.splitlines():
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return added, removed


def _resolve_git_dir(root: Path) -> Path | None:
    rc, out, _ = _run_git(root, ["rev-parse", "--git-dir"])
    if rc != 0 or not out.strip():
        return None
    raw = Path(out.strip())
    return raw if raw.is_absolute() else (root / raw).resolve()


def _load_patpat_receipts(git_dir: Path | None, head_sha: str | None) -> list[dict[str, Any]]:
    if git_dir is None:
        return []
    patpat_dir = git_dir / "patpat"
    if not patpat_dir.is_dir():
        return []
    receipts: list[dict[str, Any]] = []
    for path in sorted(patpat_dir.glob("*.json")):
        entry: dict[str, Any] = {"file": path.name, "status": "unreadable"}
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_RECEIPT_BYTES:
                receipts.append(entry)
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            receipts.append(entry)
            continue
        if not isinstance(data, dict):
            receipts.append(entry)
            continue
        receipt_head = data.get("head_sha") or data.get("head") or data.get("headSha") or data.get("commit")
        matches_head: bool | None = None
        if isinstance(receipt_head, str) and head_sha:
            matches_head = receipt_head == head_sha
        entry = {
            "file": path.name,
            "status": "parsed",
            "verdict": data.get("verdict") or data.get("status"),
            "head_sha": receipt_head,
            "matches_head": matches_head,
        }
        receipts.append(entry)
    return receipts


def _hash_untracked_files(root: Path) -> str:
    rc, out, _ = _run_git(root, ["-c", "core.quotepath=false", "ls-files", "--others", "--exclude-standard"])
    if rc != 0 or not out.strip():
        return ""
    digests: list[str] = []
    for raw in sorted(dict.fromkeys(line.strip().replace("\\", "/") for line in out.splitlines() if line.strip())):
        target = root / raw
        try:
            if target.is_file() and not target.is_symlink():
                with target.open("rb") as fh:
                    digest = hashlib.file_digest(fh, "sha256").hexdigest()
            elif target.is_symlink():
                digest = f"symlink:{target.readlink()}"
            else:
                digest = "non-file"
        except OSError:
            digest = "unreadable"
        digests.append(f"{raw}:{digest}")
    return "\n".join(digests)


def build_evidence_brief(root: Path, *, base_ref: str | None = None) -> dict[str, Any]:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"{root} does not exist or is not a directory")
    git_dir = _resolve_git_dir(root)
    if git_dir is None:
        raise ValueError(f"{root} is not a Git repository")
    if base_ref is not None and (not base_ref or base_ref.startswith("-") or "\0" in base_ref):
        raise ValueError(f"invalid base_ref: {base_ref!r}")
    rc_head, head_out, _ = _run_git(root, ["rev-parse", "HEAD"])
    head_sha = head_out.strip() if rc_head == 0 and head_out.strip() else None
    rc_branch, branch_out, _ = _run_git(root, ["branch", "--show-current"])
    branch = branch_out.strip() if rc_branch == 0 and branch_out.strip() else "(detached)"

    rc_status, porcelain, _ = _run_git(root, ["-c", "core.quotepath=false", "status", "--porcelain", "-uall"])
    dirty_files = _parse_porcelain_files(porcelain) if rc_status == 0 else []

    if base_ref is not None:
        rc_diff, diff_text, diff_err = _run_git(root, ["diff", base_ref, "--"])
        if rc_diff != 0:
            raise ValueError(f"git diff {base_ref!r} failed: {diff_err.strip() or f'exit {rc_diff}'}")
    else:
        rc_diff, diff_text, _ = _run_git(root, ["diff", "HEAD", "--"])
        if rc_diff != 0:
            rc_diff, diff_text, _ = _run_git(root, ["diff", "--"])
    added, removed = _count_diff_lines(diff_text) if rc_diff == 0 else (0, 0)

    stat_args = ["diff", "--stat", base_ref, "--"] if base_ref else ["diff", "--stat", "HEAD", "--"]
    rc_stat, stat_out, _ = _run_git(root, stat_args)
    diff_stat = stat_out.strip() if rc_stat == 0 else ""

    base_files: list[str] = []
    if base_ref:
        rc_names, names_out, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", "--name-only", base_ref, "--"])
        if rc_names == 0:
            base_files = sorted(
                dict.fromkeys(line.strip().replace("\\", "/") for line in names_out.splitlines() if line.strip())
            )
    all_changed_files = sorted(dict.fromkeys([*base_files, *dirty_files]))

    rc_log, log_out, _ = _run_git(root, ["log", "-n", "5", "--oneline"])
    recent_commits = [line.strip() for line in log_out.splitlines() if line.strip()] if rc_log == 0 else []

    ui_files = [path for path in all_changed_files if Path(path).suffix.lower() in UI_EXTENSIONS]
    sensitive_files = [path for path in all_changed_files if SENSITIVE_PATH_RE.search(path)]

    changed_lines = added + removed
    review_required = (
        len(all_changed_files) >= 4
        or changed_lines >= 250
        or bool(sensitive_files)
    )
    untracked_digests = _hash_untracked_files(root)
    snapshot_material = f"{head_sha or 'NO_HEAD'}\n{porcelain}\n{diff_text}\n{untracked_digests}"
    snapshot_hash = hashlib.sha256(snapshot_material.encode("utf-8")).hexdigest()[:16]

    receipts = _load_patpat_receipts(git_dir, head_sha)

    return {
        "root": str(root),
        "branch": branch,
        "head_sha": head_sha,
        "base_ref": base_ref,
        "dirty": bool(dirty_files),
        "snapshot_hash": snapshot_hash,
        "changed_files": all_changed_files,
        "dirty_files": dirty_files,
        "added_lines": added,
        "removed_lines": removed,
        "changed_lines": changed_lines,
        "ui_files": ui_files,
        "sensitive_files": sensitive_files,
        "review_required": review_required,
        "diff_stat": diff_stat,
        "recent_commits": recent_commits,
        "receipts": receipts,
    }


def render_markdown(brief: dict[str, Any]) -> str:
    lines: list[str] = [
        "# Deterministic Evidence Brief",
        "",
        f"- **Branch:** `{brief['branch']}`",
        f"- **HEAD:** `{brief['head_sha'] or 'none'}`",
        f"- **Working Tree:** `{'dirty' if brief['dirty'] else 'clean'}` (snapshot `{brief['snapshot_hash']}`)",
        f"- **Diff Footprint:** `{len(brief['changed_files'])}` files (`+{brief['added_lines']}` / `-{brief['removed_lines']}` lines)",
        f"- **Independent Review Trigger:** `{'yes' if brief['review_required'] else 'no'}`",
    ]
    if brief["ui_files"]:
        lines.append(f"- **UI Files ({len(brief['ui_files'])}):** " + ", ".join(f"`{p}`" for p in brief["ui_files"]))
    if brief["sensitive_files"]:
        lines.append(
            f"- **Sensitive Paths ({len(brief['sensitive_files'])}):** "
            + ", ".join(f"`{p}`" for p in brief["sensitive_files"])
        )
    if brief["changed_files"]:
        lines.extend(["", "## Changed Files", ""])
        for path in brief["changed_files"]:
            lines.append(f"- `{path}`")
    if brief["diff_stat"]:
        lines.extend(["", "## Diff Stat", "", "```text", brief["diff_stat"], "```"])
    if brief["recent_commits"]:
        lines.extend(["", "## Recent Commits", ""])
        for commit in brief["recent_commits"]:
            lines.append(f"- `{commit}`")
    if brief["receipts"]:
        lines.extend(["", "## Local Patpat Receipts", ""])
        for receipt in brief["receipts"]:
            match_str = (
                "matches HEAD"
                if receipt.get("matches_head") is True
                else "STALE (head mismatch)"
                if receipt.get("matches_head") is False
                else "no head_sha"
            )
            lines.append(
                f"- `{receipt['file']}`: status=`{receipt['status']}`, "
                f"verdict=`{receipt.get('verdict')}`, binding=`{match_str}`"
            )
    return "\n".join(lines) + "\n"


def run_self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="patpat-evidence-brief-") as tmp:
        repo = Path(tmp)
        for cmd in (
            ["init", "-b", "main"],
            ["config", "user.email", "test@example.com"],
            ["config", "user.name", "Test User"],
        ):
            rc, _, err = _run_git(repo, cmd)
            assert rc == 0, f"git {cmd} failed: {err}"
        (repo / "app.py").write_text("print('v1')\n", encoding="utf-8")
        assert _run_git(repo, ["add", "."])[0] == 0
        assert _run_git(repo, ["commit", "-m", "init"])[0] == 0

        clean = build_evidence_brief(repo)
        assert clean["dirty"] is False
        assert clean["changed_files"] == []
        assert clean["review_required"] is False

        (repo / "src").mkdir()
        (repo / "src" / "Panel.tsx").write_text("export const Panel = () => <div />;\n", encoding="utf-8")
        (repo / "auth_guard.py").write_text("def check(): return True\n", encoding="utf-8")
        (repo / "app.py").write_text("print('v2')\n", encoding="utf-8")

        patpat_dir = repo / ".git" / "patpat"
        patpat_dir.mkdir(parents=True, exist_ok=True)
        (patpat_dir / "review-receipt.json").write_text(
            json.dumps({"verdict": "approved", "head": clean["head_sha"]}),
            encoding="utf-8",
        )
        (patpat_dir / "stale-receipt.json").write_text(
            json.dumps({"verdict": "approved", "head_sha": "0" * 40}),
            encoding="utf-8",
        )

        dirty = build_evidence_brief(repo)
        assert dirty["dirty"] is True
        assert dirty["ui_files"] == ["src/Panel.tsx"]
        assert dirty["sensitive_files"] == ["auth_guard.py"]
        assert dirty["review_required"] is True
        assert dirty["added_lines"] >= 1
        assert len(dirty["receipts"]) == 2
        by_file = {r["file"]: r for r in dirty["receipts"]}
        assert by_file["review-receipt.json"]["matches_head"] is True
        assert by_file["stale-receipt.json"]["matches_head"] is False

        # Mutating untracked file content MUST change snapshot_hash
        (repo / "src" / "Panel.tsx").write_text("export const Panel = () => <main />;\n", encoding="utf-8")
        dirty_after = build_evidence_brief(repo)
        assert dirty_after["snapshot_hash"] != dirty["snapshot_hash"]

        # Invalid --base ref or git option-injection ref MUST fail closed without writing files
        for bad_ref in ("refs/heads/nonexistent-ref-check", f"--output={repo / 'injected.txt'}"):
            try:
                build_evidence_brief(repo, base_ref=bad_ref)
                raise AssertionError(f"expected invalid base_ref {bad_ref!r} to raise ValueError")
            except ValueError:
                pass
        assert not (repo / "injected.txt").exists()

        # Non-Git directory MUST fail closed
        with tempfile.TemporaryDirectory(prefix="patpat-non-git-") as non_git:
            try:
                build_evidence_brief(Path(non_git))
                raise AssertionError("expected non-Git root to raise ValueError")
            except ValueError:
                pass

        md = render_markdown(dirty)
        assert "# Deterministic Evidence Brief" in md
        assert "src/Panel.tsx" in md
        assert "STALE (head mismatch)" in md
    print("build_evidence_brief.py self-test passed.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Git workspace root (default: .)")
    parser.add_argument("--base", default=None, help="Optional base Git ref to diff against (default: HEAD)")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        run_self_test()
        return 0
    try:
        brief = build_evidence_brief(Path(args.root), base_ref=args.base)
    except ValueError as exc:
        sys.stderr.write(f"build_evidence_brief error: {exc}\n")
        return 1
    if args.format == "json":
        json.dump(brief, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_markdown(brief))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
