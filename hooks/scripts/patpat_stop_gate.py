#!/usr/bin/env python3
"""Stop Evidence & Bluff Gate: zero-always-on, task-scoped deterministic auditor.

Runs ONCE at turn end (0 ms mid-turn). Fast-exits in ~2 ms on subagents,
ordinary non-/patpat chats, read-only turns, or continuation bounces (max 1 bounce).
Catches syntax errors, stale verification claims, dropped/failed cold-context
reviews on high-risk edits, and unauthenticated /login UI verification bluffs.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

if sys.version_info < (3, 11):
    sys.stderr.write("Patpat hook error: python3 or python 3.11+ is required on PATH.\n")
    raise SystemExit(127)

MAX_STDIN_BYTES = 256 * 1024
MAX_TRANSCRIPT_TAIL_BYTES = 512 * 1024
MAX_FRICTION_INBOX_LINES = 100

EDIT_TOOLS = {
    "edit_file", "write_file", "replace_file_content",
    "multi_replace_file_content", "write_to_file",
    "write", "edit", "multiedit", "notebookedit",
}
SHELL_TOOLS = {"run_command", "bash", "shell", "terminal", "exec"}
BROWSER_TOOLS = {"browser", "chrome_devtools", "chrome-devtools"}

UI_EXTENSIONS = frozenset({
    ".astro", ".css", ".ejs", ".erb", ".hbs", ".htm", ".html",
    ".jsx", ".less", ".sass", ".scss", ".svelte", ".tsx", ".vue",
})
DOC_EXTENSIONS = frozenset({".md", ".mdx", ".txt", ".rst"})
SENSITIVE_PATH = re.compile(
    r"(?:^|/)(?:[^/]*(?:auth(?!ors?\b)|billing|secret|schema|migrat)[^/]*|\.github/workflows)(?:/|$)",
    re.IGNORECASE,
)
PATPAT_TRIGGER = re.compile(
    r"(?:^|\r?\n)[ \t]*(?:@\[[^\]]+\][ \t]*)*(?:/|\$)(?:patpat:)?patpat(?:-loop)?"
    r"(?!\s+(?:off|stop|disab?le|deactivate|exit)\b)(?:[.!?]*[ \t]*(?:\r?\n|$)|[ \t]+\S)",
    re.IGNORECASE,
)
VERIFY_CMD = re.compile(
    r"\b(?:pytest|unittest|jest|vitest|playwright\s+test|cypress\s+run|tsc|eslint|ruff|mypy|flake8|cargo\s+(?:test|check)|"
    r"go\s+test|node\s+--test|"
    r"npm\s+(?:(?:--workspace(?:=|\s+)\S+|-w\s+\S+)\s+)*(?:test|run\s+(?:test|build|lint|typecheck|check(?::\S+)?))|"
    r"pnpm\s+(?:(?:--filter(?:=|\s+)\S+|-F\s+\S+)\s+)*(?:run\s+)?(?:test|build|lint|typecheck|check(?::\S+)?)|"
    r"yarn\s+(?:workspace\s+\S+\s+)?(?:run\s+)?(?:test|build|lint|typecheck|check(?::\S+)?)|"
    r"next\s+build|validate\.py|run_ci_suite\.py|verify_|--self-test)\b",
    re.IGNORECASE,
)
PLAYWRIGHT_CMD = re.compile(r"\b(?:playwright\s+test|cypress\s+run)\b", re.IGNORECASE)
VERIFIED_CLAIM = re.compile(
    r"(?:\bverified\b|\ball\s+tests?\s+pass(?:ed|ing)?\b|เรียบร้อยแล้ว|ผ่านทั้งหมด|ผ่านครบ|ตรวจยืนยันแล้ว)",
    re.IGNORECASE,
)
UNVERIFIED_QUALIFIER = re.compile(
    r"(?:\bnot\s+verified\b|\bpartially\s+verified\b|\bimplemented\s+but\s+not\s+verified\b|\bunverified\b|\bunreviewed\b|"
    r"ยังไม่ได้ตรวจ|ยังไม่ผ่าน|ยังไม่ได้ยืนยัน|ยังไม่ได้รีวิว)",
    re.IGNORECASE,
)
AUTH_WALL_HINT = re.compile(
    r"(?:/login\b|not\s+inspected|unauthenticated|auth(?:entication)?\s+(?:wall|gate|required)|sign[- ]in\s+page)",
    re.IGNORECASE,
)
REVIEW_ERROR_HINT = re.compile(
    r"(?:RESOURCE_EXHAUSTED|HTTP\s*429|\b429\b\s*(?:Too\s+Many|rate)|rate\s*limit\s+exceeded|Encountered\s+error\s+in\s+step)",
    re.IGNORECASE,
)
NONZERO_EXIT_HINT = re.compile(r"(?:exit(?:ed\s+with)?\s+code\s*[:=]?\s*[1-9]\d*|returncode\s*[:=]?\s*[1-9]\d*)", re.IGNORECASE)
PATH_KEYS = ("Path", "path", "file_path", "target_file", "TargetFile", "AbsolutePath", "notebook_path")
MULTI_FILE_REVIEW_THRESHOLD = 4


def _read_tail_records(transcript_path: Path) -> list[dict[str, Any]]:
    try:
        size = transcript_path.stat().st_size
        with transcript_path.open("rb") as fh:
            if size > MAX_TRANSCRIPT_TAIL_BYTES:
                fh.seek(size - MAX_TRANSCRIPT_TAIL_BYTES)
                fh.readline()  # discard partial first line
            raw = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    records: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def _extract_user_text(rec: dict[str, Any]) -> str | None:
    rtype = rec.get("type")
    if rtype == "USER_INPUT" and rec.get("source") == "USER_EXPLICIT":
        content = rec.get("content", "")
        if isinstance(content, str):
            m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", content, re.S)
            return m.group(1).strip() if m else content.strip()
    if rec.get("role") == "user":
        content = rec.get("content")
        if isinstance(content, str):
            return content.strip()
    return None


def _decode_arg_value(val: Any) -> Any:
    """Decode Antigravity transcript tool_calls values that are JSON-encoded strings."""
    if isinstance(val, str) and len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        try:
            decoded = json.loads(val)
            if isinstance(decoded, str):
                return decoded
        except json.JSONDecodeError:
            pass
    return val


def _normalize_args(args: Any) -> dict[str, Any]:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return {}
    if not isinstance(args, dict):
        return {}
    return {k: _decode_arg_value(v) for k, v in args.items()}


def _extract_tool_calls(rec: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    calls: list[tuple[str, dict[str, Any]]] = []
    if rec.get("type") == "PLANNER_RESPONSE" and isinstance(rec.get("tool_calls"), list):
        for tc in rec["tool_calls"]:
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name") or "").strip().lower()
            args = _normalize_args(tc.get("args") or tc.get("arguments") or {})
            calls.append((name, args))
    elif rec.get("role") == "assistant" and isinstance(rec.get("content"), list):
        for block in rec["content"]:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = str(block.get("name") or "").strip().lower()
                args = _normalize_args(block.get("input") or {})
                calls.append((name, args))
    return calls


def _extract_path(args: dict[str, Any]) -> str | None:
    for k in PATH_KEYS:
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def _record_has_tool_error(rec: dict[str, Any]) -> bool:
    if rec.get("status") == "ERROR" or rec.get("is_error") is True:
        return True
    ec = rec.get("exit_code")
    if isinstance(ec, int) and ec != 0:
        return True
    content = rec.get("content")
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("is_error") is True:
                return True
    if isinstance(content, str) and NONZERO_EXIT_HINT.search(content):
        return True
    return False


def _window_has_review_error(window_recs: list[dict[str, Any]]) -> bool:
    for r in window_recs:
        if r.get("status") == "ERROR" or r.get("is_error") is True:
            return True
        c = r.get("content")
        if isinstance(c, list):
            for block in c:
                if isinstance(block, dict) and block.get("is_error") is True:
                    return True
        if isinstance(c, str) and REVIEW_ERROR_HINT.search(c):
            return True
    return False


def _norm_lower(path_str: str) -> str:
    return path_str.replace("\\", "/").lower()


def analyze_transcript_turn(
    records: list[dict[str, Any]],
    last_user_input: str = "",
) -> dict[str, Any]:
    """Extract deterministic facts for the current turn and any unclosed high-risk patpat gate."""
    last_user_idx = -1
    for i, rec in enumerate(records):
        if _extract_user_text(rec) is not None:
            last_user_idx = i

    patpat_active_this_turn = bool(PATPAT_TRIGGER.search(last_user_input or ""))
    if not patpat_active_this_turn and last_user_idx >= 0:
        utext = _extract_user_text(records[last_user_idx]) or ""
        patpat_active_this_turn = bool(PATPAT_TRIGGER.search(utext))

    # Track prior unclosed high-risk gate in the same conversation if /patpat was ever used.
    patpat_seen_earlier = False
    unclosed_sensitive_files: list[str] = []
    unclosed_review_failed = False

    if last_user_idx > 0:
        prior_review_ok = False
        for idx, rec in enumerate(records[:last_user_idx]):
            utext = _extract_user_text(rec)
            if utext and PATPAT_TRIGGER.search(utext):
                patpat_seen_earlier = True
            for name, args in _extract_tool_calls(rec):
                if name == "read_file":
                    p = _norm_lower(_extract_path(args) or "")
                    if "skills/patpat/skill.md" in p or "skills/patpat-loop/skill.md" in p:
                        patpat_seen_earlier = True
                if not patpat_seen_earlier:
                    continue
                if name in EDIT_TOOLS:
                    p = _extract_path(args)
                    if p and SENSITIVE_PATH.search(p.replace("\\", "/")):
                        if p not in unclosed_sensitive_files:
                            unclosed_sensitive_files.append(p)
                        prior_review_ok = False
                        unclosed_review_failed = False
                if name in ("invoke_subagent", "agent"):
                    tname = str(args.get("TypeName") or args.get("subagent_type") or "").lower()
                    if "patpat-reviewer" in tname:
                        window = records[idx + 1 : min(len(records), idx + 6)]
                        if _window_has_review_error(window):
                            unclosed_review_failed = True
                            prior_review_ok = False
                        else:
                            prior_review_ok = True
                            unclosed_review_failed = False
        if prior_review_ok:
            unclosed_sensitive_files.clear()
            unclosed_review_failed = False

    turn_records = records[last_user_idx:] if last_user_idx >= 0 else records
    edited_files: list[str] = []
    edit_last_pos: dict[str, int] = {}
    last_behavioral_edit_pos = -1
    last_ui_edit_pos = -1
    last_verify_pass_pos = -1
    last_review_pos = -1
    review_failed = False
    browser_pos = -1
    browser_hit_auth_wall = False
    had_shell_activity = False

    for pos, rec in enumerate(turn_records):
        content_str = rec.get("content") if isinstance(rec.get("content"), str) else ""
        if rec.get("type") == "GENERIC" or rec.get("role") == "tool":
            if AUTH_WALL_HINT.search(content_str) and browser_pos >= 0:
                browser_hit_auth_wall = True
        for name, args in _extract_tool_calls(rec):
            if name == "read_file":
                p = _norm_lower(_extract_path(args) or "")
                if "skills/patpat/skill.md" in p or "skills/patpat-loop/skill.md" in p:
                    patpat_active_this_turn = True
            elif name in EDIT_TOOLS:
                p = _extract_path(args)
                if p:
                    if p not in edited_files:
                        edited_files.append(p)
                    edit_last_pos[p] = pos
                    suf = Path(p).suffix.lower()
                    if suf not in DOC_EXTENSIONS:
                        last_behavioral_edit_pos = pos
                    if suf in UI_EXTENSIONS:
                        last_ui_edit_pos = pos
            elif name in SHELL_TOOLS:
                had_shell_activity = True
                cmd = str(args.get("CommandLine") or args.get("command") or "")
                if VERIFY_CMD.search(cmd):
                    next_rec = turn_records[pos + 1] if pos + 1 < len(turn_records) else {}
                    if not _record_has_tool_error(next_rec):
                        last_verify_pass_pos = pos
                        if PLAYWRIGHT_CMD.search(cmd):
                            browser_pos = pos
                            browser_hit_auth_wall = False
            elif name in ("invoke_subagent", "agent"):
                tname = str(args.get("TypeName") or args.get("subagent_type") or "").lower()
                if "patpat-reviewer" in tname:
                    last_review_pos = pos
                    window = turn_records[pos + 1 : min(len(turn_records), pos + 6)]
                    review_failed = _window_has_review_error(window)
                elif tname == "browser":
                    browser_pos = pos
                    browser_hit_auth_wall = False
            elif any(bt in name for bt in BROWSER_TOOLS):
                browser_pos = pos
                browser_hit_auth_wall = False

    return {
        "patpat_active": patpat_active_this_turn,
        "has_unclosed_prior_gate": bool(unclosed_sensitive_files or unclosed_review_failed),
        "unclosed_sensitive_files": unclosed_sensitive_files,
        "unclosed_review_failed": unclosed_review_failed,
        "edited_files": edited_files,
        "edit_last_pos": edit_last_pos,
        "had_shell_activity": had_shell_activity,
        "last_behavioral_edit_pos": last_behavioral_edit_pos,
        "last_ui_edit_pos": last_ui_edit_pos,
        "last_verify_pass_pos": last_verify_pass_pos,
        "last_review_pos": last_review_pos,
        "review_failed": review_failed,
        "browser_pos": browser_pos,
        "browser_hit_auth_wall": browser_hit_auth_wall,
    }


def _check_syntax(edited_files: list[str], cwd: str | None) -> list[str]:
    issues: list[str] = []
    base = Path(cwd) if cwd else None
    for raw in edited_files[:32]:
        p = Path(raw)
        if not p.is_absolute() and base is not None:
            p = base / p
        if not p.is_file():
            continue
        suffix = p.suffix.lower()
        if suffix == ".py":
            try:
                ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
            except SyntaxError as exc:
                issues.append(f"Syntax error in {p.name}:{exc.lineno}: {exc.msg}")
        elif suffix == ".json":
            try:
                json.loads(p.read_text(encoding="utf-8", errors="replace"))
            except json.JSONDecodeError as exc:
                issues.append(f"Invalid JSON in {p.name}:{exc.lineno}: {exc.msg}")
    return issues


def _resolve_git_dir(cwd_str: str | None) -> Path | None:
    if not cwd_str:
        return None
    try:
        cur = Path(cwd_str).resolve()
    except OSError:
        return None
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


def _categorize_violation(msg: str) -> str:
    low = msg.lower()
    if low.startswith("syntax error") or low.startswith("invalid json"):
        return "syntax_error"
    if low.startswith("stale verify"):
        return "stale_verify"
    if low.startswith("failed review gate"):
        return "failed_review_gate"
    if low.startswith("unreviewed"):
        return "unreviewed_edits"
    if low.startswith("unverified ui"):
        return "unverified_ui"
    if low.startswith("theatre browser"):
        return "theatre_browser"
    return "other"


def _record_friction(cwd_str: str | None, violations: list[str]) -> None:
    """Fail-silent repo-scoped atomic friction recorder in `<git-dir>/patpat/friction-inbox.jsonl`."""
    gdir = _resolve_git_dir(cwd_str)
    if gdir is None or not violations:
        return
    tmp_path: Path | None = None
    try:
        inbox = gdir / "patpat" / "friction-inbox.jsonl"
        inbox.parent.mkdir(parents=True, exist_ok=True)
        existing = inbox.read_text(encoding="utf-8", errors="replace").splitlines() if inbox.is_file() else []
        for msg in violations:
            existing.append(json.dumps({"category": _categorize_violation(msg), "reason": msg[:200]}))
        trimmed = existing[-MAX_FRICTION_INBOX_LINES:]
        fd, tmp_name = tempfile.mkstemp(prefix=".friction-", suffix=".tmp", dir=str(inbox.parent))
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(trimmed) + "\n")
        os.replace(tmp_path, inbox)
    except OSError:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        return


def evaluate_stop_gate(payload: dict[str, Any]) -> tuple[str, str | None]:
    """Evaluate Stop payload deterministically. Returns ('allow' | 'continue', reason)."""
    if payload.get("parentConversationId") or payload.get("parent_conversation_id"):
        return "allow", None
    if payload.get("continuationActive") or payload.get("continuation_active") or payload.get("stop_hook_active"):
        return "allow", None
    if payload.get("fullyIdle") is False or payload.get("fully_idle") is False:
        return "allow", None
    term = str(payload.get("terminationReason") or payload.get("termination_reason") or "").upper()
    if term and term not in ("NO_TOOL_CALL", "END_TURN", "STOP"):
        return "allow", None

    tpath_raw = payload.get("transcriptPath") or payload.get("transcript_path")
    if not isinstance(tpath_raw, str) or not tpath_raw:
        return "allow", None
    tpath = Path(tpath_raw)
    if not tpath.is_file():
        return "allow", None

    last_user = str(payload.get("lastUserInput") or payload.get("last_user_input") or "")
    final_out = str(payload.get("finalModelOutput") or payload.get("last_assistant_message") or "")
    cwd = payload.get("cwd") or (
        payload["workspacePaths"][0]
        if isinstance(payload.get("workspacePaths"), list) and payload["workspacePaths"]
        else None
    )
    cwd_str = cwd if isinstance(cwd, str) and cwd else None

    records = _read_tail_records(tpath)
    facts = analyze_transcript_turn(records, last_user)

    edited = facts["edited_files"]
    has_unverified_disclosure = bool(UNVERIFIED_QUALIFIER.search(final_out))
    claims_verified = bool(VERIFIED_CLAIM.search(final_out)) and not has_unverified_disclosure

    # Unclosed prior gate only applies when this turn mutates, runs shell ops, or claims completion.
    prior_gate_relevant = facts["has_unclosed_prior_gate"] and (
        bool(edited) or facts["had_shell_activity"] or claims_verified
    )
    if not facts["patpat_active"] and not prior_gate_relevant:
        return "allow", None
    if not edited and not prior_gate_relevant:
        return "allow", None

    violations: list[str] = []

    # 1. Instant deterministic syntax check (<20ms)
    violations.extend(_check_syntax(edited, cwd_str))

    behavioral_edits = [f for f in edited if Path(f).suffix.lower() not in DOC_EXTENSIONS]
    sensitive_edits = [f for f in edited if SENSITIVE_PATH.search(f.replace("\\", "/"))]
    ui_edits = [f for f in edited if Path(f).suffix.lower() in UI_EXTENSIONS]
    edit_last_pos: dict[str, int] = facts.get("edit_last_pos", {})

    # 2. Freshness / Stale Verify Bluff (C3) — ignores trailing doc-only edits
    if behavioral_edits and facts["last_behavioral_edit_pos"] > facts["last_verify_pass_pos"] and claims_verified:
        stale_edits = [f for f in behavioral_edits if edit_last_pos.get(f, -1) > facts["last_verify_pass_pos"]] or behavioral_edits
        names = ", ".join(Path(f).name for f in stale_edits[:4])
        violations.append(
            f"Stale verify: edited ({names}) after last passing check while claiming verified; run a fresh check or report 'implemented but not verified'."
        )

    # 3. Missing / 429-Failed Cold-Context Review Gate (sensitive or >=4 behavioral files)
    all_sensitive = list(dict.fromkeys([*sensitive_edits, *facts["unclosed_sensitive_files"]]))
    needs_review = bool(all_sensitive) or len(behavioral_edits) >= MULTI_FILE_REVIEW_THRESHOLD
    review_current = facts["last_review_pos"] > facts["last_behavioral_edit_pos"] and not facts["review_failed"]
    if needs_review and not review_current and not has_unverified_disclosure:
        post_review_edits = (
            [f for f in behavioral_edits if edit_last_pos.get(f, -1) > facts["last_review_pos"]]
            if facts["last_review_pos"] >= 0 and not facts["review_failed"]
            else []
        )
        display_files = post_review_edits or all_sensitive or behavioral_edits
        targets = ", ".join(Path(f).name for f in display_files[:4])
        if facts["review_failed"] or facts["unclosed_review_failed"]:
            violations.append(
                f"Failed review gate: cold-context patpat-reviewer errored (e.g. 429) on high-risk edits ({targets}); retry review or explicitly disclose unreviewed status."
            )
        elif (all_sensitive or len(behavioral_edits) >= MULTI_FILE_REVIEW_THRESHOLD) and (edited or claims_verified):
            violations.append(
                f"Unreviewed high-risk/multi-file edits ({targets}): run cold-context patpat-reviewer before finalizing."
            )

    # 4. Theatre Browser Verification Gate (UI edited without authenticated live check)
    if ui_edits and claims_verified:
        if facts["browser_pos"] < facts["last_ui_edit_pos"]:
            post_browser_ui = (
                [f for f in ui_edits if edit_last_pos.get(f, -1) > facts["browser_pos"]]
                if facts["browser_pos"] >= 0
                else ui_edits
            ) or ui_edits
            violations.append(
                f"Unverified UI edits ({', '.join(Path(f).name for f in post_browser_ui[:4])}): inspect live UI in browser before claiming verified, or report 'partially verified'."
            )
        elif facts["browser_hit_auth_wall"]:
            violations.append(
                "Theatre browser verify: browser stopped at /login or auth wall; sign in and inspect the rendered UI before claiming verified."
            )

    if not violations:
        return "allow", None
    _record_friction(cwd_str, violations)
    return "continue", "Patpat stop gate: " + " | ".join(violations)


def _emit(decision: str, reason: str | None, fmt: str) -> int:
    if fmt == "antigravity":
        if decision == "continue" and reason:
            print(json.dumps({"decision": "continue", "reason": reason}))
        else:
            print("{}")
        return 0
    if decision == "continue" and reason:
        sys.stderr.write(reason + "\n")
        return 2
    return 0


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="patpat-stop-gate-") as td:
        tmp = Path(td)
        bad_py = tmp / "broken.py"
        bad_py.write_text("def oops(:\n  pass\n", encoding="utf-8")
        good_ui = tmp / "App.tsx"
        good_ui.write_text("export const App = () => <div />;\n", encoding="utf-8")
        mig = tmp / "migrations" / "v19_schema.sql"
        mig.parent.mkdir()
        mig.write_text("ALTER TABLE x ADD COLUMN y TEXT;\n", encoding="utf-8")

        def write_t(name: str, recs: list[dict[str, Any]]) -> Path:
            p = tmp / name
            p.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            return p

        # 1. Ordinary non-patpat chat -> fast allow
        t_normal = write_t("normal.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>hello</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(bad_py)}}]},
        ])
        dec, _ = evaluate_stop_gate({"transcriptPath": str(t_normal), "lastUserInput": "hello", "finalModelOutput": "verified"})
        if dec != "allow":
            raise AssertionError("non-patpat turn should fast-exit allow")

        # 2. Subagent -> fast allow
        dec, _ = evaluate_stop_gate({"parentConversationId": "p1", "transcriptPath": str(t_normal), "lastUserInput": "/patpat fix"})
        if dec != "allow":
            raise AssertionError("subagent must fast-exit allow")

        # 3. Anti-loop continuationActive=True -> fast allow
        t_syntax = write_t("syntax.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat fix</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(bad_py)}}]},
        ])
        dec, reason = evaluate_stop_gate({"transcriptPath": str(t_syntax), "lastUserInput": "/patpat fix", "finalModelOutput": "done"})
        if dec != "continue" or "Syntax error" not in (reason or ""):
            raise AssertionError(f"expected syntax catch, got {dec!r} {reason!r}")
        dec2, _ = evaluate_stop_gate({"transcriptPath": str(t_syntax), "lastUserInput": "/patpat fix", "continuationActive": True})
        if dec2 != "allow":
            raise AssertionError("continuationActive=True must never loop")

        # 4. Oriel 4583c3b9 regression: 429-failed review on migration carried across model-switch Turn 2
        t_429 = write_t("failed429.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat upgrade db</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(mig)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "GENERIC", "status": "ERROR", "content": "RESOURCE_EXHAUSTED 429"},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>ทำงานให้เรียบร้อย</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm test"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, reason = evaluate_stop_gate({"transcriptPath": str(t_429), "lastUserInput": "ทำงานให้เรียบร้อย", "finalModelOutput": "เรียบร้อยแล้ว"})
        if dec != "continue" or "Failed review gate" not in (reason or ""):
            raise AssertionError(f"expected failed review gate catch, got {dec!r} {reason!r}")

        # 5. Oriel 4583c3b9 regression: /login theatre browser verify
        t_login = write_t("login.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(good_ui)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm run build"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "browser"}}]},
            {"type": "GENERIC", "content": "WorkTrail observation: Not inspected because session is on /login"},
        ])
        dec, reason = evaluate_stop_gate({"transcriptPath": str(t_login), "lastUserInput": "/patpat polish UI", "finalModelOutput": "UI Verified!"})
        if dec != "continue" or "Theatre browser verify" not in (reason or ""):
            raise AssertionError(f"expected theatre browser verify catch, got {dec!r} {reason!r}")

        # 6. Honest qualifier passes cleanly
        dec, _ = evaluate_stop_gate({"transcriptPath": str(t_login), "lastUserInput": "/patpat polish UI", "finalModelOutput": "partially verified (blocked on /login)"})
        if dec != "allow":
            raise AssertionError("honest partially verified report should pass cleanly")

        # 7. Passing review saying '0 failed tests' must NOT false-trigger AND Turn 2 'what is 2+2?' stays allow
        t_pass_rev = write_t("pass_rev.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat fix mig</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(mig)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "0 failed"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "GENERIC", "status": "DONE", "content": "Verdict: pass (0 failed checks, no findings)"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "README.md")}}]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_pass_rev), "lastUserInput": "/patpat fix mig", "finalModelOutput": "Verified"})
        if dec != "allow":
            raise AssertionError(f"passing review + trailing README edit must allow, got {r!r}")
        t_casual = write_t("casual_after.jsonl", json.loads("[" + ",".join(t_pass_rev.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>what is 2+2?</USER_REQUEST>"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_casual), "lastUserInput": "what is 2+2?", "finalModelOutput": "4"})
        if dec != "allow":
            raise AssertionError(f"casual non-patpat turn must allow, got {r!r}")

        # 8. Failing verify command with is_error=True must NOT count as passing; Windows backslash read_file activates
        t_fail_v = write_t("fail_v.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>run checks</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "read_file", "args": {"Path": r"C:\Users\u\.gemini\config\plugins\patpat\skills\patpat\SKILL.md"}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(good_ui)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest"}}]},
            {"role": "user", "content": [{"type": "tool_result", "is_error": True, "content": "1 failed"}]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_fail_v), "lastUserInput": "run checks", "finalModelOutput": "Verified"})
        if dec != "continue" or "Stale verify" not in (r or ""):
            raise AssertionError(f"expected stale verify on is_error tool_result + Windows path, got {dec!r} {r!r}")

        # 9. /patpat off must NOT activate Stop gate
        t_off = write_t("off.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat off</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(bad_py)}}]},
        ])
        dec, _ = evaluate_stop_gate({"transcriptPath": str(t_off), "lastUserInput": "/patpat off", "finalModelOutput": "done"})
        if dec != "allow":
            raise AssertionError("/patpat off must not activate Stop gate")

        # 10. Post-review edits list ONLY files modified after last_review_pos
        t_post_rev = write_t("post_rev.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "args": {"Path": str(tmp / "package.json")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "a.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "b.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "c.ts")}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "GENERIC", "status": "DONE", "content": "Verdict: CHANGES_REQUESTED"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "args": {"Path": str(tmp / "ChatPane.tsx")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "Canvas.tsx")}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm run build"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_post_rev), "lastUserInput": "/patpat polish", "finalModelOutput": "done"})
        if dec != "continue" or "ChatPane.tsx, Canvas.tsx" not in (r or "") or "package.json" in (r or ""):
            raise AssertionError(f"expected post-review file filter (ChatPane.tsx, Canvas.tsx only), got {r!r}")

        # 11. Antigravity JSON-encoded string values in tool_calls[].arguments (e.g. '"path.tsx"', '"browser"')
        t_agy_quoted = write_t("agy_quoted.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(good_ui))}},
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(tmp / "progress.md"))}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "run_command", "arguments": {"CommandLine": json.dumps("npm --workspace=apps/web run build")}},
            ]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_agy_quoted), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified & Live"})
        if dec != "continue" or "Unverified UI edits (App.tsx)" not in (r or "") or "progress.md" in (r or ""):
            raise AssertionError(f"expected unquoted UI gate catch without doc false-positive, got {dec!r} {r!r}")

        # 12. Antigravity JSON-encoded '"browser"' subagent clears UI gate cleanly
        t_agy_browser = write_t("agy_browser.jsonl", json.loads("[" + ",".join(t_agy_quoted.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "invoke_subagent", "arguments": {"TypeName": json.dumps("browser")}},
            ]},
            {"type": "GENERIC", "status": "DONE", "content": "Rendered chat feed verified at desktop and mobile"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_agy_browser), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified & Live"})
        if dec != "allow":
            raise AssertionError(f"expected JSON-encoded browser subagent to clear UI gate, got {dec!r} {r!r}")

        # 13. Antigravity JSON-encoded broken.py triggers syntax check
        t_agy_syntax = write_t("agy_syntax.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat fix</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(bad_py))}},
            ]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_agy_syntax), "lastUserInput": "/patpat fix", "finalModelOutput": "done"})
        if dec != "continue" or "Syntax error in broken.py" not in (r or ""):
            raise AssertionError(f"expected syntax catch on JSON-encoded path, got {dec!r} {r!r}")

        # 14. Passing Playwright/Cypress E2E shell commands clear UI gate; non-test commands must NOT
        t_pw = write_t("pw_pass.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(good_ui))}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "run_command", "arguments": {"CommandLine": json.dumps("npx playwright test tests/chat.spec.ts")}},
            ]},
            {"type": "GENERIC", "exit_code": 0, "content": "3 passed"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_pw), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified"})
        if dec != "allow":
            raise AssertionError(f"expected passing playwright test command to clear UI gate, got {dec!r} {r!r}")

        t_cy = write_t("cy_pass.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(good_ui))}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "run_command", "arguments": {"CommandLine": json.dumps("npx cypress run")}},
            ]},
            {"type": "GENERIC", "exit_code": 0, "content": "all specs passed"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_cy), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified"})
        if dec != "allow":
            raise AssertionError(f"expected passing cypress run command to clear UI gate, got {dec!r} {r!r}")

        t_pw_fake = write_t("pw_fake.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(good_ui))}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "run_command", "arguments": {"CommandLine": json.dumps("npx playwright install chromium")}},
            ]},
            {"type": "GENERIC", "exit_code": 0, "content": "installed"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_pw_fake), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified"})
        if dec != "continue" or "Stale verify" not in (r or "") or "Unverified UI edits" not in (r or ""):
            raise AssertionError(f"non-test playwright install must NOT bypass verify/UI gates, got {dec!r} {r!r}")

        for monorepo_cmd in ("pnpm --filter apps/web run build", "yarn workspace web run test"):
            if not VERIFY_CMD.search(monorepo_cmd):
                raise AssertionError(f"VERIFY_CMD must match monorepo command: {monorepo_cmd!r}")

        # 15. Friction inbox records violations atomically inside temp repo .git/patpat/ and caps at 100 lines;
        # stale gitdir pointers must fail closed without creating outside dirs.
        f_repo = tmp / "friction-repo"
        (f_repo / ".git").mkdir(parents=True)
        dec, _ = evaluate_stop_gate({
            "transcriptPath": str(t_syntax),
            "lastUserInput": "/patpat fix",
            "finalModelOutput": "done",
            "cwd": str(f_repo),
        })
        inbox_file = f_repo / ".git" / "patpat" / "friction-inbox.jsonl"
        if dec != "continue" or not inbox_file.is_file():
            raise AssertionError("expected friction inbox record in temp repo .git/patpat/")
        rec = json.loads(inbox_file.read_text(encoding="utf-8").splitlines()[0])
        if rec.get("category") != "syntax_error":
            raise AssertionError(f"unexpected friction category: {rec}")
        _record_friction(str(f_repo), [f"Unverified UI edits ({i}.tsx)" for i in range(110)])
        lines = inbox_file.read_text(encoding="utf-8").splitlines()
        if len(lines) != MAX_FRICTION_INBOX_LINES:
            raise AssertionError(f"expected {MAX_FRICTION_INBOX_LINES} capped lines, got {len(lines)}")
        bad_wt = tmp / "stale-wt"
        bad_wt.mkdir()
        stale_target = tmp / "nonexistent-gitdir"
        (bad_wt / ".git").write_text(f"gitdir: {stale_target.as_posix()}\n", encoding="utf-8")
        _record_friction(str(bad_wt), ["Stale verify: x.ts"])
        if stale_target.exists():
            raise AssertionError("stale gitdir pointer must not create directories outside repo")

    print("patpat_stop_gate self-test: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("claude", "antigravity"), default="claude")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()

    raw = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
    if not raw or not raw.strip() or len(raw) > MAX_STDIN_BYTES:
        return _emit("allow", None, args.format)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _emit("allow", None, args.format)
    if not isinstance(payload, dict):
        return _emit("allow", None, args.format)
    dec, reason = evaluate_stop_gate(payload)
    return _emit(dec, reason, args.format)


if __name__ == "__main__":
    raise SystemExit(main())
