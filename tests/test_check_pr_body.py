#!/usr/bin/env python3
"""Unit tests for skills/patpat-ship/scripts/check_pr_body.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "patpat-ship" / "scripts" / "check_pr_body.py"

_spec = importlib.util.spec_from_file_location("check_pr_body", SCRIPT)
assert _spec is not None and _spec.loader is not None
check_pr_body = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_pr_body)


VALID_PR = """\
**Merge-Danger Callout**
- Door: two-way
- Blast Radius: `skills/patpat-ship/scripts/` only
- Cleanup: none
- Residual Uncertainty: Low; covered by self-tests and CI.

## Why
Enforce PR craft rules mechanically instead of relying on prose reminders.

## Proof
- Verified: `python3 skills/patpat-ship/scripts/check_pr_body.py --self-test` (exit 0).
"""


class CheckPrBodyTests(unittest.TestCase):
    def test_valid_pr_passes(self) -> None:
        res = check_pr_body.check_pr_body(VALID_PR)
        self.assertTrue(res["ok"], res["errors"])

    def test_missing_required_sections_fail(self) -> None:
        res = check_pr_body.check_pr_body("Just a change.")
        self.assertFalse(res["ok"])
        joined = "\n".join(res["errors"])
        for token in ("Door:", "Blast Radius", "Cleanup", "Residual Uncertainty", "## Why"):
            self.assertIn(token, joined)

    def test_line_budget_enforced(self) -> None:
        too_long = VALID_PR + ("\nline" * 35)
        res = check_pr_body.check_pr_body(too_long, max_lines=40)
        self.assertFalse(res["ok"])
        self.assertTrue(any("limit: <= 40" in e for e in res["errors"]))

    def test_attribution_rejected_human_coauthor_allowed(self) -> None:
        human_ok = check_pr_body.check_pr_body(VALID_PR + "\nCo-Authored-By: Pat Human <pat@example.com>\n")
        self.assertTrue(human_ok["ok"], human_ok["errors"])
        agent_fail = check_pr_body.check_pr_body(VALID_PR + "\nCo-Authored-By: Claude <noreply@anthropic.com>\n")
        self.assertFalse(agent_fail["ok"])
        self.assertTrue(any("attribution" in e for e in agent_fail["errors"]))

    def test_slop_phrases_rejected(self) -> None:
        slop = VALID_PR + "\nHere's the PR with a comprehensive solution. I hope this helps!\n"
        res = check_pr_body.check_pr_body(slop)
        self.assertFalse(res["ok"])
        self.assertGreaterEqual(len([e for e in res["errors"] if "anti-slop" in e]), 2)

    def test_multi_file_requires_reading_order(self) -> None:
        fail = check_pr_body.check_pr_body(VALID_PR, changed_files=4)
        self.assertFalse(fail["ok"])
        self.assertTrue(any("Reading Order" in e for e in fail["errors"]))
        ok = check_pr_body.check_pr_body(VALID_PR + "\nReading Order: schema -> core -> tests\n", changed_files=4)
        self.assertTrue(ok["ok"], ok["errors"])

    def test_bold_labels_and_nonempty_values(self) -> None:
        bold_pr = """\
- **Door:** one-way
- **Blast Radius:** `skills/patpat-ship/`
- **Cleanup:** cleaned up
- **Residual Uncertainty:** **Low**.

## Why
Harden delivery checks.

Verified: `pytest` passed.
"""
        res = check_pr_body.check_pr_body(bold_pr)
        self.assertTrue(res["ok"], res["errors"])

        blank_stub = """\
- **Door**: two-way
- **Blast Radius:**
- **Cleanup**: none
- **Residual Uncertainty:**
## Why
Stub.
Verified: passed.
"""
        stub_res = check_pr_body.check_pr_body(blank_stub)
        self.assertFalse(stub_res["ok"])
        joined = "\n".join(stub_res["errors"])
        self.assertIn("Blast Radius", joined)
        self.assertIn("Residual Uncertainty", joined)

    def test_negated_proof_does_not_pass(self) -> None:
        negated = """\
- Door: two-way
- Blast Radius: `skills/patpat-ship/`
- Cleanup: none
- Residual Uncertainty: High.

## Why
Work in progress.

## Proof
Not verified yet.
"""
        res = check_pr_body.check_pr_body(negated)
        self.assertFalse(res["ok"])
        self.assertTrue(any("proof" in e.lower() for e in res["errors"]), res["errors"])

    def test_backticks_alone_do_not_satisfy_proof(self) -> None:
        no_proof = """\
- Door: two-way
- Blast Radius: `skills/patpat-ship/scripts/` only
- Cleanup: none
- Residual Uncertainty: Low.

## Why
Refactor helper without running checks.
"""
        res = check_pr_body.check_pr_body(no_proof)
        self.assertFalse(res["ok"])
        self.assertTrue(any("proof" in e.lower() for e in res["errors"]), res["errors"])

    def test_bilingual_body_with_polyglot_runner_passes(self) -> None:
        bilingual = """\
- **Door**: two-way
- **Blast Radius**: โมดูล auth เท่านั้น
- **Cleanup**: none
- **Residual Uncertainty**: ต่ำ

## Why
แก้ race condition ตอน refresh token

รัน `npm test` ผ่านครบทุกเคส
"""
        res = check_pr_body.check_pr_body(bilingual)
        self.assertTrue(res["ok"], res["errors"])

    def test_stdin_utf8_and_size_limit(self) -> None:
        utf8_body = VALID_PR + "\nNote: ตรวจสอบแล้ว\n"
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--body-file", "-", "--json"],
            input=utf8_body.encode("utf-8"),
            check=False,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
        self.assertTrue(json.loads(proc.stdout.decode("utf-8"))["ok"])

        oversized = b"x" * (check_pr_body.MAX_BODY_BYTES + 10)
        proc_big = subprocess.run(
            [sys.executable, str(SCRIPT), "--body-file", "-", "--json"],
            input=oversized,
            check=False,
            capture_output=True,
        )
        self.assertEqual(proc_big.returncode, 1)
        payload = json.loads(proc_big.stdout.decode("utf-8"))
        self.assertFalse(payload["ok"])
        self.assertTrue(any("byte limit" in e for e in payload["errors"]))

    def test_cli_json_mode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            body_path = Path(td) / "pr.md"
            body_path.write_text(VALID_PR, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--body-file", str(body_path), "--json"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])


if __name__ == "__main__":
    unittest.main()
