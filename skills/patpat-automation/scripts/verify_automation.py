#!/usr/bin/env python3
"""Static automation spec and Safe Outputs mechanical verifier for Patpat."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SCHEMA_ID = "patpat-automation/v1"
VALID_MIN_INTEGRITY = frozenset({"approved", "unapproved", "none"})
STOP_AFTER_RE = re.compile(r"^\+([1-9]\d*)([hdw])$")
MAX_STOP_AFTER_HOURS = 365 * 24
INLINE_SECRET_RE = re.compile(
    r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|"
    r"-----BEGIN\s+[A-Z ]*PRIVATE KEY-----)"
)
REPO_SECRET_PATH_RE = re.compile(r"(?:^|/)\.env(?:\.|$)|^\./", re.IGNORECASE)
GH_EXPR_RE = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
UNTRUSTED_GH_CONTEXT_RE = re.compile(
    r"\bgithub\.(?:"
    r"head_ref|"
    r"event\.(?:issue|pull_request|discussion)\.(?:title|body)|"
    r"event\.pull_request\.head\.(?:ref|label)|"
    r"event\.(?:comment|review)\.body|"
    r"event\.head_commit\.(?:message|author\.(?:name|email))|"
    r"event\.commits\[[^\]]+\]\.(?:message|author\.(?:name|email))|"
    r"event\.workflow_run\.(?:head_branch|head_commit\.message)"
    r")\b",
    re.IGNORECASE,
)

REQUIRED_NONEMPTY_STRINGS = (
    "provider",
    "trigger_identity",
    "coordinator",
    "secret_source",
    "idempotency_key",
    "kill_switch",
)


@dataclass(frozen=True)
class Finding:
    file: str
    field: str
    rule: str
    severity: str
    message: str


def template_spec() -> dict[str, Any]:
    return {
        "schema": SCHEMA_ID,
        "name": "example-ci-triage",
        "enabled": False,
        "provider": "github-actions",
        "trigger_identity": "workflow_dispatch:ci-triage@v1",
        "coordinator": "single-coordinator-writer",
        "allowed_writes": ["pull_request:draft", "issue:comment"],
        "secret_source": "github-environment:automation-prod",
        "idempotency_key": "${repo}:${run_id}:${head_sha}",
        "kill_switch": "vars.PATPAT_AUTOMATION_DISABLED == 'true'",
        "untrusted_inputs": True,
        "quarantined_parser": True,
        "safe_outputs": {
            "read_only_reasoning": True,
            "max_outputs": 5,
            "title_prefix": "[auto] ",
            "stop_after": "+30d",
            "min_integrity": "approved",
            "pre_write_threat_scan": True,
        },
    }


def _iter_strings(value: Any, prefix: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(value, str):
        found.append((prefix or "$", value))
    elif isinstance(value, dict):
        for k, v in value.items():
            child = f"{prefix}.{k}" if prefix else str(k)
            found.extend(_iter_strings(v, child))
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            found.extend(_iter_strings(item, f"{prefix}[{idx}]"))
    return found


def audit_spec_dict(rel_path: str, data: Any, *, allow_enabled: bool = False) -> list[Finding]:
    findings: list[Finding] = []
    if not isinstance(data, dict):
        return [Finding(rel_path, "$", "invalid-root", "error", "automation spec root must be a JSON object")]

    if data.get("schema") != SCHEMA_ID:
        findings.append(
            Finding(
                rel_path,
                "schema",
                "invalid-schema",
                "error",
                f"schema must be `{SCHEMA_ID}`",
            )
        )

    for key in REQUIRED_NONEMPTY_STRINGS:
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            findings.append(
                Finding(
                    rel_path,
                    key,
                    "missing-required-field",
                    "error",
                    f"write-critical field `{key}` must be a non-empty string (fail closed)",
                )
            )

    allowed_writes = data.get("allowed_writes")
    if (
        not isinstance(allowed_writes, list)
        or not allowed_writes
        or not all(isinstance(w, str) and w.strip() for w in allowed_writes)
    ):
        findings.append(
            Finding(
                rel_path,
                "allowed_writes",
                "missing-allowed-writes",
                "error",
                "`allowed_writes` must be a non-empty list of explicit write scopes",
            )
        )

    secret_source = data.get("secret_source")
    if isinstance(secret_source, str) and REPO_SECRET_PATH_RE.search(
        secret_source.strip().replace("\\", "/")
    ):
        findings.append(
            Finding(
                rel_path,
                "secret_source",
                "repo-local-secret-source",
                "error",
                "`secret_source` must reference an external secret store outside the repository",
            )
        )

    enabled = data.get("enabled")
    if not isinstance(enabled, bool):
        findings.append(
            Finding(
                rel_path,
                "enabled",
                "missing-enabled-flag",
                "error",
                "`enabled` must be explicitly declared as a boolean (default false)",
            )
        )
    elif enabled and not allow_enabled:
        findings.append(
            Finding(
                rel_path,
                "enabled",
                "enabled-by-default",
                "error",
                "scaffolded automation must default to `enabled: false` until explicitly authorized",
            )
        )

    # CaMeL dual-role isolation for untrusted inputs (strict boolean to fail closed)
    untrusted_inputs = data.get("untrusted_inputs")
    if not isinstance(untrusted_inputs, bool):
        findings.append(
            Finding(
                rel_path,
                "untrusted_inputs",
                "invalid-untrusted-inputs",
                "error",
                "`untrusted_inputs` must be explicitly declared as a boolean",
            )
        )
    elif untrusted_inputs and data.get("quarantined_parser") is not True:
        findings.append(
            Finding(
                rel_path,
                "quarantined_parser",
                "missing-quarantined-parser",
                "error",
                "specs with `untrusted_inputs: true` must enable `quarantined_parser: true` (tool-less Q-worker isolation)",
            )
        )

    # Safe Outputs block
    safe_outputs = data.get("safe_outputs")
    if not isinstance(safe_outputs, dict):
        findings.append(
            Finding(
                rel_path,
                "safe_outputs",
                "missing-safe-outputs",
                "error",
                "`safe_outputs` object is required to separate read-only reasoning from scoped writes",
            )
        )
    else:
        if safe_outputs.get("read_only_reasoning") is not True:
            findings.append(
                Finding(
                    rel_path,
                    "safe_outputs.read_only_reasoning",
                    "reasoning-not-read-only",
                    "error",
                    "`safe_outputs.read_only_reasoning` must be `true`",
                )
            )
        max_outputs = safe_outputs.get("max_outputs")
        if isinstance(max_outputs, bool) or not isinstance(max_outputs, int) or max_outputs < 1 or max_outputs > 50:
            findings.append(
                Finding(
                    rel_path,
                    "safe_outputs.max_outputs",
                    "invalid-max-outputs",
                    "error",
                    "`safe_outputs.max_outputs` must be an integer between 1 and 50",
                )
            )
        title_prefix = safe_outputs.get("title_prefix")
        if not isinstance(title_prefix, str) or not title_prefix.strip():
            findings.append(
                Finding(
                    rel_path,
                    "safe_outputs.title_prefix",
                    "missing-title-prefix",
                    "error",
                    "`safe_outputs.title_prefix` must be a non-empty string",
                )
            )
        stop_after = safe_outputs.get("stop_after")
        stop_match = STOP_AFTER_RE.match(stop_after.strip()) if isinstance(stop_after, str) else None
        if not stop_match:
            findings.append(
                Finding(
                    rel_path,
                    "safe_outputs.stop_after",
                    "invalid-stop-after-ttl",
                    "error",
                    "`safe_outputs.stop_after` must be a bounded relative TTL like `+24h`, `+30d`, or `+12w`",
                )
            )
        else:
            amount = int(stop_match.group(1))
            unit = stop_match.group(2)
            unit_hours = {"h": 1, "d": 24, "w": 24 * 7}[unit]
            if amount * unit_hours > MAX_STOP_AFTER_HOURS:
                findings.append(
                    Finding(
                        rel_path,
                        "safe_outputs.stop_after",
                        "invalid-stop-after-ttl",
                        "error",
                        "`safe_outputs.stop_after` exceeds the 365-day maximum TTL bound",
                    )
                )
        min_integrity = safe_outputs.get("min_integrity")
        if not isinstance(min_integrity, str) or min_integrity not in VALID_MIN_INTEGRITY:
            findings.append(
                Finding(
                    rel_path,
                    "safe_outputs.min_integrity",
                    "invalid-min-integrity",
                    "error",
                    f"`safe_outputs.min_integrity` must be one of {sorted(VALID_MIN_INTEGRITY)}",
                )
            )
        if safe_outputs.get("pre_write_threat_scan") is not True:
            findings.append(
                Finding(
                    rel_path,
                    "safe_outputs.pre_write_threat_scan",
                    "missing-threat-scan",
                    "error",
                    "`safe_outputs.pre_write_threat_scan` must be `true`",
                )
            )

    # Secret and raw untrusted-interpolation scan across all strings
    for field_path, text in _iter_strings(data):
        if INLINE_SECRET_RE.search(text):
            findings.append(
                Finding(
                    rel_path,
                    field_path,
                    "inline-secret-detected",
                    "error",
                    f"inline secret/token material detected in `{field_path}`",
                )
            )
        if any(UNTRUSTED_GH_CONTEXT_RE.search(m.group(1)) for m in GH_EXPR_RE.finditer(text)):
            findings.append(
                Finding(
                    rel_path,
                    field_path,
                    "untrusted-interpolation",
                    "error",
                    f"raw untrusted GitHub event interpolation detected in `{field_path}`",
                )
            )

    return findings


def _discover_specs(root: Path) -> list[Path]:
    found: list[Path] = []
    single = root / ".patpat" / "automation.json"
    if single.is_file():
        found.append(single)
    folder = root / ".patpat" / "automation"
    if folder.is_dir():
        found.extend(sorted(p for p in folder.glob("*.json") if p.is_file()))
    return found


def audit_paths(
    root: Path,
    spec_paths: list[Path],
    *,
    allow_enabled: bool = False,
    allow_empty: bool = False,
) -> dict[str, Any]:
    resolved_root = root.resolve()
    if not spec_paths:
        if allow_empty:
            return {
                "root": resolved_root.as_posix(),
                "specs_checked": 0,
                "findings": [],
                "ok": True,
            }
        missing = Finding(
            ".patpat/automation.json",
            "$",
            "missing-automation-spec",
            "error",
            "no automation specs found under `.patpat/automation.json` or `.patpat/automation/*.json`",
        )
        return {
            "root": resolved_root.as_posix(),
            "specs_checked": 0,
            "findings": [asdict(missing)],
            "ok": False,
        }

    all_findings: list[Finding] = []
    for path in spec_paths:
        try:
            rel = path.resolve().relative_to(resolved_root).as_posix()
        except ValueError:
            rel = path.as_posix()
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            all_findings.append(
                Finding(rel, "$", "unreadable-spec", "error", f"unable to parse JSON spec: {exc}")
            )
            continue
        all_findings.extend(audit_spec_dict(rel, raw, allow_enabled=allow_enabled))

    return {
        "root": resolved_root.as_posix(),
        "specs_checked": len(spec_paths),
        "findings": [asdict(f) for f in all_findings],
        "ok": not any(f.severity == "error" for f in all_findings),
    }


def self_test() -> int:
    # 1. Valid canonical template passes
    good = template_spec()
    findings = audit_spec_dict("good.json", good)
    assert not findings, f"expected canonical template to pass, got: {findings}"

    # 2. Enabled-by-default fails unless --allow-enabled
    enabled_spec = template_spec()
    enabled_spec["enabled"] = True
    rules = {f.rule for f in audit_spec_dict("enabled.json", enabled_spec)}
    assert "enabled-by-default" in rules, f"expected enabled-by-default, got: {rules}"
    assert not audit_spec_dict("enabled.json", enabled_spec, allow_enabled=True)

    # 3. Missing write-critical fields + Windows backslash .env secret source fails closed
    bad = {"schema": SCHEMA_ID, "enabled": False, "secret_source": r".\.env.prod"}
    rules = {f.rule for f in audit_spec_dict("bad.json", bad)}
    for expected in (
        "missing-required-field",
        "missing-allowed-writes",
        "repo-local-secret-source",
        "invalid-untrusted-inputs",
        "missing-safe-outputs",
    ):
        assert expected in rules, f"missing {expected} in {rules}"

    # 4. Untrusted inputs without quarantined_parser OR non-boolean untrusted_inputs fails
    camel_bad = template_spec()
    camel_bad["quarantined_parser"] = False
    rules = {f.rule for f in audit_spec_dict("camel.json", camel_bad)}
    assert "missing-quarantined-parser" in rules, f"expected missing-quarantined-parser, got: {rules}"
    camel_str = template_spec()
    camel_str["untrusted_inputs"] = "true"
    camel_str["quarantined_parser"] = False
    rules = {f.rule for f in audit_spec_dict("camel-str.json", camel_str)}
    assert "invalid-untrusted-inputs" in rules, f"expected invalid-untrusted-inputs, got: {rules}"

    # 5. Unbounded TTL, max_outputs, missing title_prefix, ghs_ secret, and wrapped interpolation fail
    toxic = template_spec()
    toxic["safe_outputs"]["stop_after"] = "+999999999w"
    toxic["safe_outputs"]["max_outputs"] = 999
    toxic["safe_outputs"]["title_prefix"] = ""
    toxic["idempotency_key"] = "ghs_1234567890abcdefghij1234567890"
    toxic["trigger_identity"] = "pr:${{ github.event.pull_request.head.ref || 'main' }}"
    rules = {f.rule for f in audit_spec_dict("toxic.json", toxic)}
    for expected in (
        "invalid-stop-after-ttl",
        "invalid-max-outputs",
        "missing-title-prefix",
        "inline-secret-detected",
        "untrusted-interpolation",
    ):
        assert expected in rules, f"missing {expected} in {rules}"

    # 6. Directory discovery fails closed on empty workspace unless allow_empty=True
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        empty_closed = audit_paths(root, _discover_specs(root))
        assert not empty_closed["ok"] and empty_closed["specs_checked"] == 0
        assert empty_closed["findings"][0]["rule"] == "missing-automation-spec"
        empty_allowed = audit_paths(root, _discover_specs(root), allow_empty=True)
        assert empty_allowed["ok"] and empty_allowed["specs_checked"] == 0
        spec_file = root / ".patpat" / "automation" / "triage.json"
        spec_file.parent.mkdir(parents=True, exist_ok=True)
        spec_file.write_text(json.dumps(template_spec(), indent=2), encoding="utf-8")
        pop_res = audit_paths(root, _discover_specs(root))
        assert pop_res["ok"] and pop_res["specs_checked"] == 1

    print("verify_automation.py self-test: PASS (6 scenarios verified)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mechanically verify Patpat automation specs and Safe Outputs policies."
    )
    parser.add_argument("--root", type=Path, default=Path("."), help="Workspace root to scan.")
    parser.add_argument("--spec", type=Path, action="append", help="Explicit automation JSON spec path.")
    parser.add_argument("--allow-enabled", action="store_true", help="Permit `enabled: true` when explicitly authorized.")
    parser.add_argument("--allow-empty", action="store_true", help="Exit 0 when no automation specs are present.")
    parser.add_argument("--template", action="store_true", help="Print canonical patpat-automation/v1 JSON template.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-tests and exit.")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.template:
        print(json.dumps(template_spec(), indent=2))
        return 0
    if not args.root.exists():
        print(f"ERROR: root path does not exist: {args.root}", file=sys.stderr)
        return 2

    specs = args.spec if args.spec else _discover_specs(args.root)
    report = audit_paths(args.root, specs, allow_enabled=args.allow_enabled, allow_empty=args.allow_empty)
    if args.json:
        print(json.dumps(report, indent=2))
    elif report["specs_checked"] == 0 and report["ok"]:
        print(f"OK: no automation specs detected under {report['root']}")
    elif report["ok"]:
        print(f"OK: {report['specs_checked']} automation spec(s) passed Safe Outputs verification")
    else:
        print(f"FAIL: {len(report['findings'])} issue(s) found across {report['specs_checked']} automation spec(s):")
        for item in report["findings"]:
            print(f"  - {item['file']}:{item['field']} [{item['severity']}:{item['rule']}] {item['message']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
