"""Pure-data schema constants, validation, and formatting helpers for run_state.py."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Sequence


SCHEMA_VERSION = 2
RUN_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
LOCK_TOKEN_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_LOCK_BYTES = 4096
MAX_STATE_BYTES = 1024 * 1024
MAX_EVIDENCE_BYTES = 64 * 1024 * 1024
NODES = {
    "FRAME",
    "INSPECT",
    "PROOF_CONTRACT",
    "ACT",
    "VERIFY",
    "REVIEW",
    "LEARN",
    "REPORT",
    "BLOCKED",
}
TRANSITIONS = {
    "FRAME": {"INSPECT"},
    "INSPECT": {"PROOF_CONTRACT"},
    "PROOF_CONTRACT": {"ACT", "INSPECT"},
    "ACT": {"VERIFY"},
    "VERIFY": {"REVIEW", "ACT", "PROOF_CONTRACT", "INSPECT"},
    "REVIEW": {"LEARN", "REPORT", "ACT", "VERIFY", "INSPECT", "PROOF_CONTRACT"},
    "LEARN": {"VERIFY", "REPORT"},
    "REPORT": set(),
    "BLOCKED": set(),
}
STATE_KEYS = {
    "schema_version",
    "run_id",
    "objective",
    "owner",
    "repo_root",
    "base_snapshot",
    "node",
    "epoch",
    "authorities",
    "prohibitions",
    "intentional_changes",
    "pre_existing_changes",
    "proof_contract",
    "verification",
    "review",
    "last_failure",
    "blocked_reason",
    "sequence",
    "events",
    "created_at",
    "updated_at",
}
DECISION_TRAIL_COLUMNS = ("ts", "phase", "decision", "why", "evidence", "result")
DECISION_TRAIL_HEADER = "\t".join(DECISION_TRAIL_COLUMNS) + "\n"
TSV_FORMULA_PREFIXES = ("=", "+", "-", "@")
PROOF_CONTRACT_CANONICAL_KEYS = ("claim", "surface", "action", "expect", "cleanup")
FAILURE_CLASSES = frozenset({"implementation", "verifier", "environment"})
GATES = frozenset({"pre-edit", "verify", "commit", "ship", "merge"})


class RunStateError(ValueError):
    """Raised when a run operation violates the graph contract."""


def sanitize_tsv_cell(value: Any) -> str:
    """Strip tabs/CR/LF and neutralise leading spreadsheet formula triggers."""
    text = "" if value is None else str(value)
    cleaned = re.sub(r"[\t\r\n]+", " ", text).strip()
    if cleaned and cleaned[0] in TSV_FORMULA_PREFIXES:
        return "'" + cleaned
    return cleaned


def format_tsv_row(cells: Sequence[Any]) -> str:
    """Format a sequence of cells as a single sanitized TSV line without a trailing newline."""
    return "\t".join(sanitize_tsv_cell(cell) for cell in cells)


def canonical_identity(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise RunStateError(f"{label} must be a non-empty identity without outer whitespace")
    if unicodedata.normalize("NFKC", value) != value:
        raise RunStateError(f"{label} must use canonical Unicode form")
    if any(unicodedata.category(character).startswith("C") for character in value):
        raise RunStateError(f"{label} must not contain control characters")
    return value.casefold()


def schema_errors(state: dict[str, Any], root: Path, run_id: str) -> list[str]:
    errors: list[str] = []
    if set(state) != STATE_KEYS:
        errors.append("state fields do not match schema")
    if state.get("schema_version") != SCHEMA_VERSION:
        errors.append("unsupported schema version")
    if state.get("run_id") != run_id:
        errors.append("stored run id does not match requested run")
    if state.get("repo_root") != str(root.resolve()):
        errors.append("stored repository root does not match requested root")
    if state.get("node") not in NODES:
        errors.append("invalid graph node")
    if not isinstance(state.get("objective"), str) or not state.get("objective"):
        errors.append("objective is required")
    owner_key: str | None = None
    try:
        owner_key = canonical_identity(state.get("owner"), "integration owner")
    except RunStateError as error:
        errors.append(str(error))
    for kind in ("verification", "review"):
        record = state.get(kind)
        if record is not None and not isinstance(record, dict):
            errors.append(f"{kind} record must be an object or null")
    review = state.get("review")
    verification = state.get("verification")
    if isinstance(review, dict):
        try:
            review_key = canonical_identity(review.get("actor"), "review actor")
        except RunStateError as error:
            errors.append(str(error))
        else:
            if not isinstance(verification, dict):
                errors.append("review record requires a verification record")
            else:
                try:
                    verifier_key = canonical_identity(
                        verification.get("actor"), "verification actor"
                    )
                except RunStateError as error:
                    errors.append(str(error))
                else:
                    if review_key == verifier_key or (
                        owner_key is not None and review_key == owner_key
                    ):
                        errors.append(
                            "review actor must differ from the integration owner and verifier"
                        )
    for key in ("authorities", "prohibitions", "intentional_changes", "pre_existing_changes", "events"):
        if not isinstance(state.get(key), list):
            errors.append(f"{key} must be a list")
        elif key != "events" and not all(isinstance(item, str) and item for item in state[key]):
            errors.append(f"{key} entries must be non-empty strings")
    if (
        isinstance(state.get("authorities"), list)
        and isinstance(state.get("prohibitions"), list)
        and all(isinstance(item, str) for item in state["authorities"] + state["prohibitions"])
    ):
        conflict = set(state["authorities"]) & set(state["prohibitions"])
        if conflict:
            errors.append(f"authority conflicts with prohibition: {sorted(conflict)}")
    epoch = state.get("epoch")
    if isinstance(epoch, bool) or not isinstance(epoch, int) or epoch < 0:
        errors.append("epoch must be a non-negative integer")
    sequence = state.get("sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        errors.append("sequence must be a positive integer")
    events = state.get("events")
    if isinstance(events, list):
        if not events:
            errors.append("event history is required")
        elif not all(isinstance(event, dict) for event in events):
            errors.append("every event must be an object")
        else:
            expected = list(range(1, len(events) + 1))
            observed = [event.get("sequence") for event in events]
            if (
                not all(
                    isinstance(value, int) and not isinstance(value, bool)
                    for value in observed
                )
                or observed != expected
                or sequence != expected[-1]
            ):
                errors.append("event sequence is invalid")
            if events[-1].get("node") != state.get("node"):
                errors.append("last event node does not match state")
    return errors


def proof_contract_digest(normalized: dict[str, str]) -> str:
    fields = [normalized.get(key) for key in PROOF_CONTRACT_CANONICAL_KEYS]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8")).hexdigest()


def normalize_proof_contract(fields: dict[str, str]) -> dict[str, str]:
    if not isinstance(fields, dict):
        raise RunStateError("proof contract must be a key-value mapping")
    normalized: dict[str, str] = {}
    for key, val in fields.items():
        if not isinstance(key, str):
            continue
        canon_key = key.lower().strip().replace("-", "_").replace(" ", "_")
        if canon_key in {"expected_observation", "expected"}:
            canon_key = "expect"
        if isinstance(val, str) and val.strip():
            normalized[canon_key] = val.strip()
    missing = [k for k in PROOF_CONTRACT_CANONICAL_KEYS if k not in normalized]
    if missing:
        raise RunStateError("proof contract requires claim, surface, action, expect, and cleanup")
    normalized["expected"] = normalized["expect"]
    normalized["expected_observation"] = normalized["expect"]
    return normalized


def format_diagnostic_delta(
    summary: str,
    blocker_key: str,
    failure_class: str,
    proof_receipt: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Build the 5-field Diagnostic Delta structure for repeated failure analysis."""
    is_v1_receipt = (
        isinstance(proof_receipt, dict)
        and proof_receipt.get("schema") == "patpat-proof-receipt/v1"
    )
    failing_flags: list[str] = []
    if is_v1_receipt and proof_receipt is not None:
        raw_failing = proof_receipt.get("failing_diagnostics")
        if isinstance(raw_failing, list):
            for flag in raw_failing:
                if isinstance(flag, str) and flag.strip() and flag.strip() not in failing_flags:
                    failing_flags.append(flag.strip())
        else:
            raw_diag = proof_receipt.get("diagnostics")
            if isinstance(raw_diag, dict):
                for flag, passed in raw_diag.items():
                    if passed is False and isinstance(flag, str) and flag.strip() and flag.strip() not in failing_flags:
                        failing_flags.append(flag.strip())

    expected = f"Resolve blocker {blocker_key} [{failure_class}] cleanly"
    if is_v1_receipt and proof_receipt is not None:
        claim = str(proof_receipt.get("claim") or "").strip()
        expect_obj = proof_receipt.get("expect")
        if claim and isinstance(expect_obj, dict):
            expected = f"{claim} (expect={json.dumps(expect_obj, sort_keys=True, ensure_ascii=False)})"
        elif claim:
            expected = claim
        elif isinstance(expect_obj, dict):
            expected = f"Proof contract expectations satisfied: {json.dumps(expect_obj, sort_keys=True, ensure_ascii=False)}"

    raw_errors = proof_receipt.get("errors") if is_v1_receipt and proof_receipt is not None else None
    errors_list = (
        [err.strip() for err in raw_errors if isinstance(err, str) and err.strip()]
        if isinstance(raw_errors, list)
        else []
    )
    actual_parts = [f"blocker={blocker_key}"]
    if failing_flags:
        actual_parts.append(f"failing_diagnostics=[{', '.join(failing_flags)}]")
    else:
        actual_parts.append(f"failure_class={failure_class}")
    if errors_list:
        actual_parts.append(f"errors={'; '.join(errors_list[:3])}")
    actual = f"{summary} ({'; '.join(actual_parts)})"

    action_obj = proof_receipt.get("action") if is_v1_receipt and proof_receipt is not None else None
    action_cmd = action_obj.get("command") if isinstance(action_obj, dict) else None
    if isinstance(action_cmd, str) and action_cmd.strip():
        changed = (
            f"Repeated failure on {blocker_key}; verify a changed causal variable before re-running {action_cmd.strip()}"
        )
    else:
        changed = (
            f"Repeated failure on {blocker_key} [{failure_class}]; isolate one changed variable before retrying"
        )

    if failing_flags:
        hypothesis = f"[{failure_class}] {blocker_key}: failure triggered by {', '.join(failing_flags)}"
    else:
        hypothesis = f"[{failure_class}] {blocker_key}: prior premise remains unverified ({summary})"

    raw_hint = proof_receipt.get("remediation_hint") if is_v1_receipt and proof_receipt is not None else None
    if isinstance(raw_hint, str) and raw_hint.strip():
        next_step = raw_hint.strip()
    elif failing_flags:
        next_step = f"Fix failing diagnostics ({', '.join(failing_flags)}) for {blocker_key} before retrying"
    else:
        next_step = f"Change hypothesis, {failure_class}, or evidence surface for {blocker_key} before a third attempt"

    return {
        "expected": expected,
        "actual": actual,
        "changed": changed,
        "hypothesis": hypothesis,
        "next": next_step,
    }
