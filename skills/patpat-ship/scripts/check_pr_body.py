#!/usr/bin/env python3
"""Mechanically enforce Patpat elite PR body craft, anti-slop, and zero-attribution rules."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_MAX_LINES = 40
MULTI_FILE_READING_ORDER_THRESHOLD = 4
MAX_BODY_BYTES = 128 * 1024

# Aligned with scripts/check_attribution.py (kept self-contained for standalone skill staging).
AGENT_NAMES = re.compile(
    r"\b(claude|anthropic|openai|chatgpt|codex|copilot|cursor ?agent|gemini|grok|devin|aider|windsurf)\b",
    re.IGNORECASE,
)
AGENT_EMAILS = {"noreply@anthropic.com", "cursoragent@cursor.com"}
CO_AUTHOR = re.compile(r"(?im)^\s*co-authored-by:\s*(?P<name>[^<\n]*?)\s*(?:<(?P<email>[^>\n]*)>)?\s*$")
GENERATED = re.compile(r"(?im)^[>*_~\t -]*(?:🤖[ \t]*)?generated (?:with|by)\b(?P<rest>.*)$")

DOOR_PATTERN = re.compile(r"(?i)\bdoor(?:\*{1,2}|`|_)?\s*:\s*(?:\*{1,2}|`|_)?\s*(one-way|two-way)\b")
BLAST_RADIUS_PATTERN = re.compile(
    r"(?i)\bblast\s+radius(?:\*{1,2}|`|_)?\s*:[ \t]*(?:(?:\*{1,2}|`|_)[ \t]*){0,2}[^\s*_`]"
)
CLEANUP_PATTERN = re.compile(
    r"(?i)\bcleanup(?:\*{1,2}|`|_)?\s*:\s*(?:\*{1,2}|`|_)?\s*(none|cleaned\s+up|deferred)\b"
)
RESIDUAL_UNCERTAINTY_PATTERN = re.compile(
    r"(?i)\bresidual\s+uncertainty(?:\*{1,2}|`|_)?\s*:[ \t]*(?:(?:\*{1,2}|`|_)[ \t]*){0,2}[^\s*_`]"
)
WHY_HEADING_PATTERN = re.compile(r"(?im)^#{1,3}\s+why\b")
NEGATED_PROOF_PATTERN = re.compile(
    r"(?i)\b(?:not\s+(?:yet\s+)?(?:verified|tested|run|passed)|unverified|todo\s*:\s*(?:verify|test|proof))\b"
)
PROOF_PATTERN = re.compile(
    r"(?i)\b(?:verified|fail-to-pass|f2p|self-test|pytest|unittest|vitest|jest|rspec|"
    r"(?:npm|pnpm|yarn|bun|go|cargo|make)\s+test|exit\s+0|passed)\b"
)
READING_ORDER_PATTERN = re.compile(r"(?i)\b(?:reading|review)\s+order\b")

SLOP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "conversational-wrapper",
        re.compile(
            r"(?i)\b(?:here(?:'s| is) (?:the|a|my) (?:pr|pull request|summary)|i hope this helps|"
            r"let me know if you(?:'d| would) like|feel free to reach out|happy to adjust)\b"
        ),
    ),
    (
        "hollow-buzzword",
        re.compile(
            r"(?i)\b(?:comprehensive solution|seamlessly integrates?|delve into|rich tapestry|"
            r"game[- ]changer|revolutionary approach)\b"
        ),
    ),
)


def find_attribution(text: str) -> list[str]:
    hits: list[str] = []
    for match in CO_AUTHOR.finditer(text):
        if AGENT_NAMES.search(match["name"]) or (match["email"] or "").strip().lower() in AGENT_EMAILS:
            hits.append(f"agent Co-Authored-By trailer: {match.group(0).strip()}")
    for match in GENERATED.finditer(text):
        if AGENT_NAMES.search(match["rest"]) or "🤖" in match.group(0):
            hits.append(f"'Generated with' footer: {match.group(0).strip()}")
    return hits


def check_pr_body(
    text: str,
    *,
    max_lines: int = DEFAULT_MAX_LINES,
    changed_files: int = 0,
) -> dict[str, Any]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.splitlines()
    line_count = len(lines)
    errors: list[str] = []

    if not normalized.strip():
        errors.append("PR body is empty")
        return {
            "ok": False,
            "line_count": 0,
            "max_lines": max_lines,
            "changed_files": changed_files,
            "errors": errors,
        }

    if line_count > max_lines:
        errors.append(f"PR body has {line_count} lines (limit: <= {max_lines} lines; link long logs instead)")

    if not DOOR_PATTERN.search(normalized):
        errors.append("missing Merge-Danger Callout field: 'Door: one-way | two-way'")
    if not BLAST_RADIUS_PATTERN.search(normalized):
        errors.append("missing Merge-Danger Callout field: 'Blast Radius:'")
    if not CLEANUP_PATTERN.search(normalized):
        errors.append("missing 'Cleanup: none | cleaned up | deferred'")
    if not RESIDUAL_UNCERTAINTY_PATTERN.search(normalized):
        errors.append("missing one-line 'Residual Uncertainty:' note")
    if not WHY_HEADING_PATTERN.search(normalized):
        errors.append("missing '## Why' section")
    affirmative_proof_text = "\n".join(
        line for line in lines if not NEGATED_PROOF_PATTERN.search(line)
    )
    if not PROOF_PATTERN.search(affirmative_proof_text):
        errors.append("missing concrete verification or fail-to-pass proof evidence")

    if changed_files >= MULTI_FILE_READING_ORDER_THRESHOLD and not READING_ORDER_PATTERN.search(normalized):
        errors.append(
            f"PR touches {changed_files} files (>= {MULTI_FILE_READING_ORDER_THRESHOLD}): "
            "include a short 'Reading Order' cue (contract -> core -> callers/tests)"
        )

    for hit in find_attribution(normalized):
        errors.append(f"forbidden AI attribution: {hit}")

    for label, pattern in SLOP_PATTERNS:
        match = pattern.search(normalized)
        if match:
            errors.append(f"anti-slop ({label}): remove {match.group(0)!r}")

    return {
        "ok": not errors,
        "line_count": line_count,
        "max_lines": max_lines,
        "changed_files": changed_files,
        "errors": errors,
    }


def check_pr_body_file(
    path: Path,
    *,
    max_lines: int = DEFAULT_MAX_LINES,
    changed_files: int = 0,
) -> dict[str, Any]:
    if not path.is_file():
        return {
            "ok": False,
            "line_count": 0,
            "max_lines": max_lines,
            "changed_files": changed_files,
            "errors": [f"PR body file not found: {path}"],
        }
    raw = path.read_bytes()
    if len(raw) > MAX_BODY_BYTES:
        return {
            "ok": False,
            "line_count": 0,
            "max_lines": max_lines,
            "changed_files": changed_files,
            "errors": [f"PR body exceeds {MAX_BODY_BYTES} byte limit"],
        }
    return check_pr_body(raw.decode("utf-8", errors="replace"), max_lines=max_lines, changed_files=changed_files)


def self_test() -> int:
    valid_body = "\n".join(
        [
            "**Merge-Danger Callout**",
            "- Door: two-way",
            "- Blast Radius: `skills/patpat-ship/scripts/` only",
            "- Cleanup: none",
            "- Residual Uncertainty: Low; covered by unit tests and CI suite.",
            "",
            "## Why",
            "Enforce PR craft mechanically instead of relying on prose reminders.",
            "",
            "## Proof",
            "- Verified: `python3 skills/patpat-ship/scripts/check_pr_body.py --self-test` (exit 0).",
        ]
    )
    res_ok = check_pr_body(valid_body)
    if not res_ok["ok"]:
        raise AssertionError(f"valid PR body failed: {res_ok['errors']}")

    # Missing required fields must fail.
    res_empty = check_pr_body("## Why\nSmall tweak.")
    if res_empty["ok"] or len(res_empty["errors"]) < 4:
        raise AssertionError(f"incomplete PR body was not rejected properly: {res_empty}")

    # Over line budget must fail.
    long_body = valid_body + ("\nextra line" * 35)
    res_long = check_pr_body(long_body, max_lines=40)
    if res_long["ok"] or not any("limit: <= 40" in e for e in res_long["errors"]):
        raise AssertionError(f"over-limit PR body was not rejected: {res_long}")

    # AI attribution must fail.
    attr_body = valid_body + "\n\nGenerated with Claude Code"
    res_attr = check_pr_body(attr_body)
    if res_attr["ok"] or not any("attribution" in e for e in res_attr["errors"]):
        raise AssertionError(f"AI attribution was not rejected: {res_attr}")

    # Anti-slop conversational / buzzword prose must fail.
    slop_body = valid_body + "\n\nHere's the PR with a comprehensive solution. I hope this helps!"
    res_slop = check_pr_body(slop_body)
    if res_slop["ok"] or len([e for e in res_slop["errors"] if "anti-slop" in e]) < 2:
        raise AssertionError(f"slop PR body was not rejected: {res_slop}")

    # Multi-file PR without Reading Order must fail; with Reading Order passes.
    res_multi_fail = check_pr_body(valid_body, changed_files=5)
    if res_multi_fail["ok"] or not any("Reading Order" in e for e in res_multi_fail["errors"]):
        raise AssertionError(f"multi-file PR missing Reading Order was not rejected: {res_multi_fail}")
    res_multi_ok = check_pr_body(valid_body + "\nReading Order: contract -> core -> tests", changed_files=5)
    if not res_multi_ok["ok"]:
        raise AssertionError(f"multi-file PR with Reading Order failed: {res_multi_ok}")

    # File-based check via temporary directory.
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "pr.md"
        p.write_text(valid_body, encoding="utf-8")
        res_file = check_pr_body_file(p)
        if not res_file["ok"]:
            raise AssertionError(f"file check failed: {res_file}")

    print("check_pr_body self-test ok: 7 cases")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--body-file", type=Path, help="path to Markdown PR body file (or '-' for stdin)")
    parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES, help="max allowed lines (default: 40)")
    parser.add_argument("--changed-files", type=int, default=0, help="number of changed files in the PR")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON result")
    parser.add_argument("--self-test", action="store_true", help="run self-test")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.body_file is None:
        parser.error("--body-file is required unless --self-test is set")

    if str(args.body_file) == "-":
        raw = sys.stdin.buffer.read(MAX_BODY_BYTES + 1)
        if len(raw) > MAX_BODY_BYTES:
            result = {
                "ok": False,
                "line_count": 0,
                "max_lines": args.max_lines,
                "changed_files": args.changed_files,
                "errors": [f"PR body exceeds {MAX_BODY_BYTES} byte limit"],
            }
        else:
            result = check_pr_body(
                raw.decode("utf-8", errors="replace"),
                max_lines=args.max_lines,
                changed_files=args.changed_files,
            )
    else:
        result = check_pr_body_file(args.body_file, max_lines=args.max_lines, changed_files=args.changed_files)

    if args.json:
        print(json.dumps(result, indent=2))
    elif not result["ok"]:
        for err in result["errors"]:
            print(f"PR body check failed: {err}", file=sys.stderr)
    else:
        print(f"PR body ok ({result['line_count']}/{result['max_lines']} lines)")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
