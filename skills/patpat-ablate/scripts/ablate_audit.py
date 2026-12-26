#!/usr/bin/env python3
"""Audit agent instruction surfaces for always-on context bloat and ablation targets."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Sequence

ALWAYS_ON_ROOT_FILES: tuple[str, ...] = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".cursorrules",
    ".windsurfrules",
)

RULE_DIR_GLOBS: tuple[tuple[str, str], ...] = (
    (".cursor/rules", "*.mdc"),
    (".cursor/rules", "*.md"),
    (".agents/rules", "*.md"),
    (".claude/rules", "*.md"),
    (".gemini/rules", "*.md"),
)

SKILL_DIR_ROOTS: tuple[str, ...] = (
    "skills",
    ".claude/skills",
    ".agents/skills",
    ".codex/skills",
    ".cursor/skills",
    ".gemini/skills",
)

DEFAULT_MAX_ROOT_LINES = 120
DEFAULT_MAX_ROOT_BYTES = 24 * 1024
DEFAULT_MAX_AMBIENT_SKILLS = 5

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)
DISABLE_MODEL_RE = re.compile(r"^\s*disable-model-invocation\s*:\s*true\s*$", re.MULTILINE)
STALE_STICKY_DOC_RE = re.compile(
    r"(?:\bPreInvocation\b[^\n]{0,40}\bsticky\b|\bsticky\b[^\n]{0,40}\bPreInvocation\b|"
    r"expires?\s+after\s+30\s+days|หมดอายุหลัง\s*30\s*วัน)",
    re.IGNORECASE,
)


def _registered_hook_events(resolved_root: Path) -> set[str] | None:
    """Return registered hook event names if hooks.json or hooks/hooks.json exists."""
    events: set[str] = set()
    found_any = False
    for rel in ("hooks.json", "hooks/hooks.json"):
        p = resolved_root / rel
        if not p.is_file() or not _is_within_root(p, resolved_root):
            continue
        found_any = True
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        hooks_obj = data.get("hooks", data)
        if isinstance(hooks_obj, dict):
            for key, val in hooks_obj.items():
                if isinstance(val, dict):
                    for sub_key, sub_val in val.items():
                        if not isinstance(sub_val, list) or sub_val:
                            events.add(sub_key)
                elif isinstance(val, list) and val:
                    events.add(key)
    return events if found_any else None


def _check_hook_doc_drift(resolved_root: Path, findings: list[Finding]) -> None:
    events = _registered_hook_events(resolved_root)
    if events is None or "PreInvocation" in events or "UserPromptSubmit" in events:
        return
    for rel in ("README.md", "README.th.md"):
        doc = resolved_root / rel
        if not doc.is_file() or not _is_within_root(doc, resolved_root):
            continue
        try:
            text = doc.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if STALE_STICKY_DOC_RE.search(text):
            findings.append(
                Finding(
                    code="stale_hook_doc_drift",
                    severity="warn",
                    path=rel,
                    message=f"{rel} describes a PreInvocation/30-day sticky hook not registered in hooks.json",
                )
            )


@dataclass(frozen=True)
class SurfaceRecord:
    path: str
    category: str
    bytes: int
    lines: int
    est_tokens: int
    is_symlink: bool


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    path: str
    message: str


def _estimate_tokens(byte_count: int) -> int:
    return math.ceil(byte_count / 4) if byte_count > 0 else 0


def _is_within_root(path: Path, resolved_root: Path) -> bool:
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        return False
    return resolved.is_relative_to(resolved_root)


def _read_surface_bytes(
    resolved_root: Path,
    file_path: Path,
    category: str,
    findings: list[Finding],
) -> tuple[SurfaceRecord | None, str | None]:
    rel_path = file_path.relative_to(resolved_root).as_posix()
    if not _is_within_root(file_path, resolved_root):
        findings.append(
            Finding(
                code="symlink_escape",
                severity="warn",
                path=rel_path,
                message=f"{rel_path} is a broken or escaping symlink outside workspace root; skipped",
            )
        )
        return None, None
    try:
        raw = file_path.read_bytes()
    except OSError as exc:
        findings.append(
            Finding(
                code="unreadable_surface",
                severity="warn",
                path=rel_path,
                message=f"{rel_path} could not be read ({exc}); skipped",
            )
        )
        return None, None

    normalized = raw.replace(b"\r\n", b"\n")
    text = normalized.decode("utf-8", errors="replace")
    line_count = len(text.splitlines())
    rec = SurfaceRecord(
        path=rel_path,
        category=category,
        bytes=len(normalized),
        lines=line_count,
        est_tokens=_estimate_tokens(len(normalized)),
        is_symlink=file_path.is_symlink(),
    )
    return rec, text


def _text_is_explicit_only(text: str) -> bool:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return False
    return bool(DISABLE_MODEL_RE.search(match.group(1)))


def _validate_thresholds(
    max_root_lines: int, max_root_bytes: int, max_ambient_skills: int
) -> None:
    if max_root_lines < 1:
        raise ValueError(f"max_root_lines must be >= 1, got {max_root_lines}")
    if max_root_bytes < 1:
        raise ValueError(f"max_root_bytes must be >= 1, got {max_root_bytes}")
    if max_ambient_skills < 0:
        raise ValueError(f"max_ambient_skills must be >= 0, got {max_ambient_skills}")


def scan_workspace(
    root: Path,
    *,
    max_root_lines: int = DEFAULT_MAX_ROOT_LINES,
    max_root_bytes: int = DEFAULT_MAX_ROOT_BYTES,
    max_ambient_skills: int = DEFAULT_MAX_AMBIENT_SKILLS,
) -> dict[str, Any]:
    """Scan a workspace root for agent instruction surfaces and emit structured metrics."""
    _validate_thresholds(max_root_lines, max_root_bytes, max_ambient_skills)
    resolved_root = root.resolve()
    if not resolved_root.is_dir():
        raise ValueError(f"workspace root does not exist or is not a directory: {root}")

    surfaces: list[SurfaceRecord] = []
    findings: list[Finding] = []
    seen_paths: set[str] = set()

    for rel in ALWAYS_ON_ROOT_FILES:
        candidate = resolved_root / rel
        if not (candidate.is_symlink() or candidate.is_file()):
            continue
        if candidate.is_dir() and not candidate.is_symlink():
            continue
        rec, _ = _read_surface_bytes(resolved_root, candidate, "always_on_root", findings)
        if rec is not None:
            surfaces.append(rec)
            seen_paths.add(rec.path)

    for rel_dir, pattern in RULE_DIR_GLOBS:
        rule_dir = resolved_root / rel_dir
        if not (rule_dir.is_symlink() or rule_dir.is_dir()):
            continue
        if rule_dir.is_symlink() and not _is_within_root(rule_dir, resolved_root):
            findings.append(
                Finding(
                    code="symlink_escape",
                    severity="warn",
                    path=rel_dir,
                    message=f"{rel_dir} points outside workspace root; skipped",
                )
            )
            continue
        if not rule_dir.is_dir():
            continue
        for candidate in sorted(rule_dir.rglob(pattern)):
            if not (candidate.is_symlink() or candidate.is_file()):
                continue
            rel_posix = candidate.relative_to(resolved_root).as_posix()
            if rel_posix in seen_paths:
                continue
            rec, _ = _read_surface_bytes(resolved_root, candidate, "rule_file", findings)
            if rec is not None:
                surfaces.append(rec)
                seen_paths.add(rec.path)

    ambient_skill_roots: list[str] = []
    seen_skill_targets: set[Path] = set()
    for rel_skill_root in SKILL_DIR_ROOTS:
        skills_dir = resolved_root / rel_skill_root
        if not (skills_dir.is_symlink() or skills_dir.is_dir()):
            continue
        if not _is_within_root(skills_dir, resolved_root):
            findings.append(
                Finding(
                    code="symlink_escape",
                    severity="warn",
                    path=rel_skill_root,
                    message=f"{rel_skill_root} points outside workspace root; skipped",
                )
            )
            continue
        if not skills_dir.is_dir():
            continue
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            if not (skill_md.is_symlink() or skill_md.is_file()):
                continue
            if _is_within_root(skill_md, resolved_root):
                canonical_skill = skill_md.resolve(strict=True)
                if canonical_skill in seen_skill_targets:
                    continue
                seen_skill_targets.add(canonical_skill)
            rec, text = _read_surface_bytes(resolved_root, skill_md, "ambient_skill", findings)
            if rec is None or text is None:
                continue
            if _text_is_explicit_only(text):
                rec = SurfaceRecord(
                    path=rec.path,
                    category="explicit_skill",
                    bytes=rec.bytes,
                    lines=rec.lines,
                    est_tokens=rec.est_tokens,
                    is_symlink=rec.is_symlink,
                )
            elif rel_skill_root not in ambient_skill_roots:
                ambient_skill_roots.append(rel_skill_root)
            surfaces.append(rec)
            seen_paths.add(rec.path)

    always_on_roots = [s for s in surfaces if s.category == "always_on_root"]
    non_symlink_substantive_roots = [
        s for s in always_on_roots if not s.is_symlink and s.lines > 20
    ]

    for rec in always_on_roots:
        if rec.lines > max_root_lines:
            findings.append(
                Finding(
                    code="root_line_bloat",
                    severity="warn",
                    path=rec.path,
                    message=(
                        f"{rec.path} has {rec.lines} lines (threshold {max_root_lines}); "
                        "audit for restatable code facts or enforceable rules"
                    ),
                )
            )
        if rec.bytes > max_root_bytes:
            findings.append(
                Finding(
                    code="root_byte_bloat",
                    severity="warn",
                    path=rec.path,
                    message=(
                        f"{rec.path} is {rec.bytes} bytes (~{rec.est_tokens} tokens, "
                        f"threshold {max_root_bytes} bytes)"
                    ),
                )
            )

    if len(non_symlink_substantive_roots) > 1:
        names = ", ".join(s.path for s in non_symlink_substantive_roots)
        findings.append(
            Finding(
                code="duplicate_root_surfaces",
                severity="warn",
                path=non_symlink_substantive_roots[0].path,
                message=(
                    f"Multiple substantive always-on root files detected ({names}); "
                    "consolidate to one canonical root to avoid instruction drift"
                ),
            )
        )

    ambient_skills = [s for s in surfaces if s.category == "ambient_skill"]
    explicit_skills = [s for s in surfaces if s.category == "explicit_skill"]
    if len(ambient_skills) > max_ambient_skills:
        ambient_path = ambient_skill_roots[0] if ambient_skill_roots else "skills"
        roots_detail = (
            f" across {', '.join(ambient_skill_roots)}" if len(ambient_skill_roots) > 1 else ""
        )
        findings.append(
            Finding(
                code="high_ambient_skills",
                severity="warn",
                path=ambient_path,
                message=(
                    f"{len(ambient_skills)} model-invoked skills{roots_detail} exceed threshold "
                    f"{max_ambient_skills}; add disable-model-invocation: true to explicit workflows"
                ),
            )
        )

    always_on_tokens = sum(
        s.est_tokens for s in surfaces if s.category in {"always_on_root", "rule_file"}
    )
    ambient_skill_tokens = sum(s.est_tokens for s in ambient_skills)
    _check_hook_doc_drift(resolved_root, findings)
    explicit_skill_tokens = sum(s.est_tokens for s in explicit_skills)

    return {
        "schema": "patpat-ablate-audit/v1",
        "root": resolved_root.as_posix(),
        "thresholds": {
            "max_root_lines": max_root_lines,
            "max_root_bytes": max_root_bytes,
            "max_ambient_skills": max_ambient_skills,
        },
        "summary": {
            "surface_count": len(surfaces),
            "always_on_root_count": len(always_on_roots),
            "rule_file_count": sum(1 for s in surfaces if s.category == "rule_file"),
            "ambient_skill_count": len(ambient_skills),
            "explicit_skill_count": len(explicit_skills),
            "always_on_est_tokens": always_on_tokens,
            "ambient_skill_est_tokens": ambient_skill_tokens,
            "explicit_skill_est_tokens": explicit_skill_tokens,
            "finding_count": len(findings),
        },
        "surfaces": [asdict(s) for s in surfaces],
        "findings": [asdict(f) for f in findings],
    }


def render_text_report(report: dict[str, Any]) -> str:
    summary = report.get("summary")
    surfaces = report.get("surfaces")
    findings = report.get("findings")
    if not isinstance(summary, dict) or not isinstance(surfaces, list) or not isinstance(findings, list):
        raise TypeError("malformed audit report payload")

    lines = [
        f"Patpat Ablate Audit ({report['root']})",
        (
            f"Surfaces: {summary['surface_count']} total "
            f"(root={summary['always_on_root_count']}, rules={summary['rule_file_count']}, "
            f"ambient_skills={summary['ambient_skill_count']}, "
            f"explicit_skills={summary['explicit_skill_count']})"
        ),
        (
            f"Estimated tokens: always-on={summary['always_on_est_tokens']}, "
            f"ambient-skills={summary['ambient_skill_est_tokens']}, "
            f"explicit-skills={summary['explicit_skill_est_tokens']}"
        ),
    ]
    for item in surfaces:
        if item["category"] in {"always_on_root", "rule_file", "ambient_skill"}:
            lines.append(
                f"  [{item['category']:14s}] {item['lines']:4d}L  "
                f"~{item['est_tokens']:5d} tok  {item['path']}"
            )
    if findings:
        lines.append(f"Findings ({len(findings)}):")
        for finding in findings:
            lines.append(
                f"  - [{finding['severity'].upper()}] {finding['code']} ({finding['path']}): "
                f"{finding['message']}"
            )
    else:
        lines.append("Findings: 0 (instruction surfaces within thresholds)")
    return "\n".join(lines)


def _run_main_captured(argv: Sequence[str]) -> tuple[int, str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    try:
        sys.stdout, sys.stderr = out_buf, err_buf
        rc = main(argv)
    finally:
        sys.stdout, sys.stderr = old_out, old_err
    return rc, out_buf.getvalue(), err_buf.getvalue()


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="patpat-ablate-test-") as directory:
        base = Path(directory)

        # 1. Clean minimal workspace passes with zero findings.
        clean = base / "clean"
        clean.mkdir()
        (clean / "AGENTS.md").write_text("# Agents\nKeep it short.\n", encoding="utf-8")
        (clean / "skills" / "demo-explicit").mkdir(parents=True)
        (clean / "skills" / "demo-explicit" / "SKILL.md").write_text(
            "---\nname: demo-explicit\ndisable-model-invocation: true\n---\n# Demo\n",
            encoding="utf-8",
        )
        r_clean = scan_workspace(clean)
        if r_clean["summary"]["finding_count"] != 0:
            raise AssertionError(f"clean workspace flagged unexpected findings: {r_clean['findings']}")
        if r_clean["summary"]["explicit_skill_count"] != 1 or r_clean["summary"]["ambient_skill_count"] != 0:
            raise AssertionError(f"skill classification mismatch: {r_clean['summary']}")

        # 2. Bloated root file triggers root_line_bloat and root_byte_bloat.
        bloated = base / "bloated"
        bloated.mkdir()
        (bloated / "AGENTS.md").write_text("line of prose padding " * 200 + "\n" * 130, encoding="utf-8")
        r_bloated = scan_workspace(bloated, max_root_lines=120, max_root_bytes=1024)
        codes = {f["code"] for f in r_bloated["findings"]}
        if "root_line_bloat" not in codes or "root_byte_bloat" not in codes:
            raise AssertionError(f"expected line & byte bloat findings, got {codes}")

        # 3. Duplicate substantive root files trigger duplicate_root_surfaces.
        dup = base / "dup"
        dup.mkdir()
        body = "\n".join(f"rule {i}" for i in range(25)) + "\n"
        (dup / "AGENTS.md").write_text(body, encoding="utf-8")
        (dup / "CLAUDE.md").write_text(body, encoding="utf-8")
        r_dup = scan_workspace(dup)
        dup_codes = {f["code"] for f in r_dup["findings"]}
        if "duplicate_root_surfaces" not in dup_codes:
            raise AssertionError(f"expected duplicate_root_surfaces, got {dup_codes}")

        # 4. Excess ambient skills trigger high_ambient_skills.
        amb = base / "amb"
        amb.mkdir()
        for idx in range(3):
            sdir = amb / "skills" / f"amb-{idx}"
            sdir.mkdir(parents=True)
            (sdir / "SKILL.md").write_text(f"---\nname: amb-{idx}\n---\n# Ambient {idx}\n", encoding="utf-8")
        r_amb = scan_workspace(amb, max_ambient_skills=2)
        amb_codes = {f["code"] for f in r_amb["findings"]}
        if "high_ambient_skills" not in amb_codes:
            raise AssertionError(f"expected high_ambient_skills, got {amb_codes}")

        # 5. Nested rule files normalize to POSIX paths, non-UTF8 bytes decode safely, and --json works.
        rules_repo = base / "rules"
        (rules_repo / ".cursor" / "rules" / "sub").mkdir(parents=True)
        (rules_repo / ".cursor" / "rules" / "sub" / "style.mdc").write_bytes(b"rule \xff\xfe\r\n")
        rc_json, out_json, _ = _run_main_captured(["--root", str(rules_repo), "--json"])
        if rc_json != 0:
            raise AssertionError(f"--json returned {rc_json}")
        parsed_json = json.loads(out_json)
        rule_paths = [s["path"] for s in parsed_json["surfaces"]]
        if ".cursor/rules/sub/style.mdc" not in rule_paths:
            raise AssertionError(f"expected POSIX rule path, got {rule_paths}")

        # 6. --strict returns 1 on findings, 0 on clean; missing/file --root returns non-zero.
        rc_strict_fail, _, _ = _run_main_captured(["--root", str(bloated), "--strict", "--max-root-lines", "50"])
        if rc_strict_fail != 1:
            raise AssertionError("--strict did not return 1 on bloated workspace")
        rc_strict_ok, _, _ = _run_main_captured(["--root", str(clean), "--strict"])
        if rc_strict_ok != 0:
            raise AssertionError("--strict did not return 0 on clean workspace")
        rc_missing, _, err_missing = _run_main_captured(["--root", str(base / "does-not-exist"), "--strict"])
        if rc_missing == 0 or "does not exist" not in err_missing:
            raise AssertionError(f"missing root should fail closed, got rc={rc_missing}, err={err_missing!r}")
        rc_file_root, _, _ = _run_main_captured(["--root", str(clean / "AGENTS.md")])
        if rc_file_root == 0:
            raise AssertionError("file passed as --root should fail closed")

        # 7. Invalid thresholds are rejected.
        for bad_kwargs in (
            {"max_root_lines": 0},
            {"max_root_bytes": -1},
            {"max_ambient_skills": -1},
        ):
            try:
                scan_workspace(clean, **bad_kwargs)
            except ValueError:
                pass
            else:
                raise AssertionError(f"invalid threshold accepted: {bad_kwargs}")

        # 8. Multi-host dot-directory skills (.claude/skills, .agents/skills, .cursor/skills, .gemini/skills).
        dot_repo = base / "dot-skills"
        (dot_repo / ".claude" / "skills" / "a1").mkdir(parents=True)
        (dot_repo / ".claude" / "skills" / "a1" / "SKILL.md").write_text(
            "---\nname: a1\n---\n# Ambient 1\n", encoding="utf-8"
        )
        (dot_repo / ".agents" / "skills" / "a2").mkdir(parents=True)
        (dot_repo / ".agents" / "skills" / "a2" / "SKILL.md").write_text(
            "---\nname: a2\n---\n# Ambient 2\n", encoding="utf-8"
        )
        (dot_repo / ".gemini" / "skills" / "e1").mkdir(parents=True)
        (dot_repo / ".gemini" / "skills" / "e1" / "SKILL.md").write_text(
            "---\nname: e1\ndisable-model-invocation: true\n---\n# Explicit 1\n", encoding="utf-8"
        )
        r_dot = scan_workspace(dot_repo, max_ambient_skills=1)
        dot_paths = {s["path"] for s in r_dot["surfaces"]}
        if r_dot["summary"]["ambient_skill_count"] != 2 or r_dot["summary"]["explicit_skill_count"] != 1:
            raise AssertionError(f"dot-dir skill counts wrong: {r_dot['summary']}")
        if ".claude/skills/a1/SKILL.md" not in dot_paths or ".gemini/skills/e1/SKILL.md" not in dot_paths:
            raise AssertionError(f"missing dot-dir skill paths: {dot_paths}")
        high_amb = [f for f in r_dot["findings"] if f["code"] == "high_ambient_skills"]
        if not high_amb:
            raise AssertionError(f"expected high_ambient_skills for dot-dir skills, got {r_dot['findings']}")
        if high_amb[0]["path"] != ".claude/skills" or ".agents/skills" not in high_amb[0]["message"]:
            raise AssertionError(f"unexpected high_ambient_skills anchor/message: {high_amb[0]}")

        # 9. Symlink containment & in-repo deduplication (root, dot-skill dir, and skill subdir).
        if os.name != "nt":
            outside = base / "outside-secret.txt"
            outside.write_text("top-secret-outside-root\n", encoding="utf-8")
            outside_dir = base / "outside-skills"
            (outside_dir / "leak").mkdir(parents=True)
            (outside_dir / "leak" / "SKILL.md").write_text("---\nname: leak\n---\n", encoding="utf-8")
            sym_repo = base / "sym"
            sym_repo.mkdir()
            (sym_repo / "AGENTS.md").write_text("# Root\n", encoding="utf-8")
            (sym_repo / "CLAUDE.md").symlink_to(sym_repo / "AGENTS.md")
            (sym_repo / "GEMINI.md").symlink_to(outside)
            (sym_repo / "skills" / "shared").mkdir(parents=True)
            (sym_repo / "skills" / "shared" / "SKILL.md").write_text("---\nname: shared\n---\n", encoding="utf-8")
            (sym_repo / ".claude").mkdir()
            (sym_repo / ".claude" / "skills").symlink_to(outside_dir)
            (sym_repo / ".agents" / "skills").mkdir(parents=True)
            (sym_repo / ".agents" / "skills" / "evil").symlink_to(outside_dir / "leak")
            (sym_repo / ".gemini").mkdir()
            (sym_repo / ".gemini" / "skills").symlink_to(sym_repo / "skills")
            r_sym = scan_workspace(sym_repo)
            sym_paths = {s["path"] for s in r_sym["surfaces"]}
            sym_finding_codes = {f["code"] for f in r_sym["findings"]}
            sym_escape_paths = {f["path"] for f in r_sym["findings"] if f["code"] == "symlink_escape"}
            if "CLAUDE.md" not in sym_paths:
                raise AssertionError(f"in-repo symlink should be scanned, got {sym_paths}")
            if "GEMINI.md" in sym_paths or "symlink_escape" not in sym_finding_codes:
                raise AssertionError(
                    f"escaping symlink was not blocked: surfaces={sym_paths}, findings={r_sym['findings']}"
                )
            if ".claude/skills" not in sym_escape_paths or ".claude/skills/leak/SKILL.md" in sym_paths:
                raise AssertionError(
                    f"escaping dot-skill dir symlink was not blocked: surfaces={sym_paths}, findings={r_sym['findings']}"
                )
            if ".agents/skills/evil/SKILL.md" not in sym_escape_paths or ".agents/skills/evil/SKILL.md" in sym_paths:
                raise AssertionError(
                    f"escaping skill subdir symlink was not blocked: surfaces={sym_paths}, findings={r_sym['findings']}"
                )
            if r_sym["summary"]["ambient_skill_count"] != 1:
                raise AssertionError(
                    f"in-repo symlinked skill dir was double-counted: {r_sym['summary']}, surfaces={sym_paths}"
                )

        # 10. Harness stocktake catches stale PreInvocation/30-day sticky hook claims in README.
        drift = base / "hook-drift"
        drift.mkdir()
        (drift / "hooks.json").write_text(json.dumps({"hooks": {"Stop": []}}), encoding="utf-8")
        (drift / "README.md").write_text("Registers PreInvocation sticky mode that expires after 30 days.\n", encoding="utf-8")
        r_drift = scan_workspace(drift)
        drift_codes = {f["code"] for f in r_drift["findings"]}
        if "stale_hook_doc_drift" not in drift_codes:
            raise AssertionError(f"expected stale_hook_doc_drift, got {drift_codes}")
        (drift / "README.md").write_text("Zero always-on sticky hooks; only Stop evidence gate.\n", encoding="utf-8")
        r_drift_clean = scan_workspace(drift)
        if any(f["code"] == "stale_hook_doc_drift" for f in r_drift_clean["findings"]):
            raise AssertionError(f"clean README should not trigger stale_hook_doc_drift: {r_drift_clean['findings']}")

    print("ablate_audit self-test: ok")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--max-root-lines", type=int, default=DEFAULT_MAX_ROOT_LINES)
    parser.add_argument("--max-root-bytes", type=int, default=DEFAULT_MAX_ROOT_BYTES)
    parser.add_argument("--max-ambient-skills", type=int, default=DEFAULT_MAX_AMBIENT_SKILLS)
    parser.add_argument("--json", action="store_true", help="emit JSON report")
    parser.add_argument("--strict", action="store_true", help="exit 1 if any bloat finding exists")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.max_root_lines < 1:
        parser.error("--max-root-lines must be >= 1")
    if args.max_root_bytes < 1:
        parser.error("--max-root-bytes must be >= 1")
    if args.max_ambient_skills < 0:
        parser.error("--max-ambient-skills must be >= 0")

    try:
        report = scan_workspace(
            args.root,
            max_root_lines=args.max_root_lines,
            max_root_bytes=args.max_root_bytes,
            max_ambient_skills=args.max_ambient_skills,
        )
    except ValueError as exc:
        print(f"ablate_audit error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render_text_report(report))

    if args.strict and report["summary"]["finding_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
