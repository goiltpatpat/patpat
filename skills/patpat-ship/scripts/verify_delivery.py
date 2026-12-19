#!/usr/bin/env python3
"""Verify the presence, shape, and readiness of a Patpat delivery receipt."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from check_pr_body import check_pr_body_file

DELIVERY_RECEIPT_RELATIVE = ".patpat/delivery-receipt.json"
MAX_RECEIPT_BYTES = 128 * 1024
SHA_PATTERN = re.compile(r"^[0-9a-f]{40,64}$")


class DeliveryVerificationError(ValueError):
    """The delivery receipt cannot establish delivery-pr-ready."""


def verify_delivery_data(data: Any, path: Path) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise DeliveryVerificationError(f"delivery receipt at {path} must be a JSON object")
    if data.get("kind") not in {"patpat-delivery-receipt", "patpat.delivery.verdict"}:
        raise DeliveryVerificationError(f"delivery receipt at {path} has unsupported kind: {data.get('kind')!r}")
    if "schema_version" not in data or type(data["schema_version"]) is not int:
        raise DeliveryVerificationError(f"delivery receipt at {path} missing valid integer schema_version")
    status = data.get("status")
    if status not in {"ready", "merged"}:
        raise DeliveryVerificationError(f"delivery receipt at {path} has invalid status: {status!r} (expected 'ready' or 'merged')")
    pr_number = data.get("pr_number") or data.get("pull_request")
    if type(pr_number) is not int or pr_number <= 0:
        raise DeliveryVerificationError(f"delivery receipt at {path} missing positive integer pr_number")
    pr_url = data.get("pr_url") or data.get("url")
    if not isinstance(pr_url, str) or not pr_url.strip():
        raise DeliveryVerificationError(f"delivery receipt at {path} missing non-empty pr_url")
    head_sha = data.get("head_sha") or data.get("head")
    if not isinstance(head_sha, str) or SHA_PATTERN.fullmatch(head_sha.strip()) is None:
        raise DeliveryVerificationError(f"delivery receipt at {path} missing valid hexadecimal head_sha")
    return data


def _verify_git_head_binding(root: Path, data: dict[str, Any]) -> None:
    head_sha = data.get("head_sha") or data.get("head")
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
    except (subprocess.SubprocessError, OSError) as error:
        raise DeliveryVerificationError(f"failed to establish git HEAD in {root}: {error}") from error

    if completed.returncode != 0:
        err = completed.stderr.strip() or f"exit code {completed.returncode}"
        raise DeliveryVerificationError(f"failed to establish git HEAD in {root}: {err}")

    actual_head = completed.stdout.strip()
    if not actual_head:
        raise DeliveryVerificationError(f"failed to establish git HEAD in {root}: empty git rev-parse output")

    if actual_head.lower() != str(head_sha).lower():
        raise DeliveryVerificationError(
            f"delivery receipt head_sha {head_sha!r} does not match workspace git HEAD {actual_head!r}"
        )


def verify_delivery(
    receipt_path: Path,
    root: Path | None = None,
    *,
    pr_body_path: Path | None = None,
    changed_files: int = 0,
) -> dict[str, Any]:
    if not receipt_path.is_file():
        raise DeliveryVerificationError(f"missing delivery receipt: {receipt_path}")
    raw = receipt_path.read_bytes()
    if len(raw) > MAX_RECEIPT_BYTES:
        raise DeliveryVerificationError(f"delivery receipt exceeds {MAX_RECEIPT_BYTES} byte limit")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DeliveryVerificationError(f"invalid JSON in delivery receipt: {error}") from error
    verified_data = verify_delivery_data(data, receipt_path)
    if root is not None:
        _verify_git_head_binding(root, verified_data)
    if pr_body_path is not None:
        body_result = check_pr_body_file(pr_body_path, changed_files=changed_files)
        if not body_result["ok"]:
            raise DeliveryVerificationError("PR body craft check failed: " + "; ".join(body_result["errors"]))
    return verified_data


def self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # 1. Missing receipt must fail
        missing = root / "missing.json"
        try:
            verify_delivery(missing)
        except DeliveryVerificationError:
            pass
        else:
            raise AssertionError("missing delivery receipt was accepted")

        # 2. Invalid JSON must fail
        bad_json = root / "bad.json"
        bad_json.write_text("{broken", encoding="utf-8")
        try:
            verify_delivery(bad_json)
        except DeliveryVerificationError:
            pass
        else:
            raise AssertionError("invalid JSON delivery receipt was accepted")

        # 3. Invalid status must fail
        bad_status = root / "bad_status.json"
        bad_status.write_text(
            json.dumps({
                "kind": "patpat-delivery-receipt",
                "schema_version": 1,
                "status": "pending",
                "pr_number": 114,
                "pr_url": "https://github.com/example/repo/pull/114",
                "head_sha": "b" * 40,
            }),
            encoding="utf-8",
        )
        try:
            verify_delivery(bad_status)
        except DeliveryVerificationError:
            pass
        else:
            raise AssertionError("pending delivery status was accepted as ready")

        # 4. Missing pr_number must fail
        missing_pr = root / "no_pr.json"
        missing_pr.write_text(
            json.dumps({
                "kind": "patpat-delivery-receipt",
                "schema_version": 1,
                "status": "ready",
                "pr_url": "https://github.com/example/repo/pull/114",
                "head_sha": "b" * 40,
            }),
            encoding="utf-8",
        )
        try:
            verify_delivery(missing_pr)
        except DeliveryVerificationError:
            pass
        else:
            raise AssertionError("delivery receipt missing pr_number was accepted")

        # 5. Valid ready receipt must succeed
        valid = root / "valid.json"
        valid.write_text(
            json.dumps({
                "kind": "patpat-delivery-receipt",
                "schema_version": 1,
                "status": "ready",
                "pr_number": 114,
                "pr_url": "https://github.com/example/repo/pull/114",
                "head_sha": "b" * 40,
            }),
            encoding="utf-8",
        )
        res = verify_delivery(valid)
        if res["status"] != "ready":
            raise AssertionError("valid delivery receipt failed verification")

        # 6. Non-git directory with root specified must fail closed
        try:
            verify_delivery(valid, root=root)
        except DeliveryVerificationError:
            pass
        else:
            raise AssertionError("delivery verification did not fail closed on non-git root")

        # 7. Optional PR body verification rejects invalid body and accepts valid body
        bad_body = root / "bad_pr.md"
        bad_body.write_text("## Why\nJust a quick fix.\n", encoding="utf-8")
        try:
            verify_delivery(valid, pr_body_path=bad_body)
        except DeliveryVerificationError:
            pass
        else:
            raise AssertionError("invalid PR body was accepted by verify_delivery")

        good_body = root / "good_pr.md"
        good_body.write_text(
            "Door: two-way\nBlast Radius: local script\nCleanup: none\n"
            "Residual Uncertainty: Low\n## Why\nFix.\nVerified: `pytest` passed.\n",
            encoding="utf-8",
        )
        verify_delivery(valid, pr_body_path=good_body)

    print("Delivery verifier self-test passed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."), help="workspace root (default: current directory)")
    parser.add_argument("--receipt", type=Path, help="direct path to delivery receipt JSON")
    parser.add_argument("--pr-body", type=Path, help="optional path to PR body Markdown to lint with check_pr_body.py")
    parser.add_argument("--changed-files", type=int, default=0, help="changed file count for PR reading-order check")
    parser.add_argument("--self-test", action="store_true", help="run self-test")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    root = args.root.resolve()
    receipt_path = args.receipt or (root / DELIVERY_RECEIPT_RELATIVE)
    try:
        data = verify_delivery(
            receipt_path,
            root=root,
            pr_body_path=args.pr_body,
            changed_files=args.changed_files,
        )
        print(f"Delivery PR ready: PR #{data.get('pr_number') or data.get('pull_request')} ({data['status']}) at {data.get('pr_url') or data.get('url')}")
        return 0
    except (DeliveryVerificationError, OSError) as error:
        print(f"delivery verification failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
