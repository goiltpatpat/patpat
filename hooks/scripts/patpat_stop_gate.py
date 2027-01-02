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
from datetime import datetime, timezone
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
SUBAGENT_INVOKE_TOOLS = {"invoke_subagent", "agent", "task"}
SUBAGENT_MESSAGE_TOOLS = {"send_message", "sendmessage", "message_agent"}
SUBAGENT_ID_RE = re.compile(
    r'"?(?:conversationId|conversation_id|agentId|agent_id)"?\s*[:=]\s*"?([A-Za-z0-9_-]{8,})"?',
    re.IGNORECASE,
)
BROWSER_HOST_FACTS_RE = re.compile(
    r"content=\[BROWSER_HOST_FACTS\s+subagent=([A-Za-z0-9_-]{8,})\]",
)

INTERACTIVE_UI_EXTENSIONS = frozenset({
    ".astro", ".ejs", ".erb", ".hbs", ".htm", ".html",
    ".jsx", ".svelte", ".tsx", ".vue",
})
STYLE_UI_EXTENSIONS = frozenset({".css", ".less", ".sass", ".scss"})
UI_EXTENSIONS = INTERACTIVE_UI_EXTENSIONS | STYLE_UI_EXTENSIONS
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
    r"npm\s+(?:(?:--workspace(?:=|\s+)\S+|-w\s+\S+)\s+)*(?:test|run\s+(?:test|test:e2e|e2e|build|lint|typecheck|check(?::\S+)?))|"
    r"pnpm\s+(?:(?:--filter(?:=|\s+)\S+|-F\s+\S+)\s+)*(?:run\s+)?(?:test|test:e2e|e2e|build|lint|typecheck|check(?::\S+)?)|"
    r"yarn\s+(?:workspace\s+\S+\s+)?(?:run\s+)?(?:test|test:e2e|e2e|build|lint|typecheck|check(?::\S+)?)|"
    r"next\s+build|validate\.py|run_ci_suite\.py|verify_|--self-test)\b",
    re.IGNORECASE,
)
PLAYWRIGHT_CMD = re.compile(
    r"\b(?:playwright\s+test|cypress\s+run|"
    r"(?:npm|pnpm|yarn)\s+(?:(?:--workspace(?:=|\s+)\S+|-w\s+\S+|--filter(?:=|\s+)\S+|-F\s+\S+|workspace\s+\S+)\s+)*(?:run\s+)?(?:test:e2e|e2e))\b",
    re.IGNORECASE,
)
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
REVIEW_PASS_HINT = re.compile(
    r"Verdict[:\s\*`]+(?:pass|approve[d]?)\b",
    re.IGNORECASE,
)
REVIEW_REJECT_HINT = re.compile(
    r"(?:Verdict[:\s\*`]+(?:changes[-_\s]?required|changes[-_\s]?requested|request[-_\s]?changes|fail|block|reject)\b|"
    r"(?:^|\n)[ \t#*\->`]*(?:CHANGES_REQUESTED|REQUEST_CHANGES|REQUEST\s+CHANGES)\b)",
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


def _extract_tool_calls_with_ids(rec: dict[str, Any]) -> list[tuple[str, dict[str, Any], str | None]]:
    calls: list[tuple[str, dict[str, Any], str | None]] = []
    if rec.get("type") == "PLANNER_RESPONSE" and isinstance(rec.get("tool_calls"), list):
        for tc in rec["tool_calls"]:
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name") or "").strip().lower()
            args = _normalize_args(tc.get("args") or tc.get("arguments") or {})
            call_id = tc.get("id") if isinstance(tc.get("id"), str) else None
            calls.append((name, args, call_id))
    elif rec.get("role") == "assistant" and isinstance(rec.get("content"), list):
        for block in rec["content"]:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = str(block.get("name") or "").strip().lower()
                args = _normalize_args(block.get("input") or {})
                call_id = block.get("id") if isinstance(block.get("id"), str) else None
                calls.append((name, args, call_id))
    return calls


def _extract_tool_calls(rec: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    return [(name, args) for name, args, _ in _extract_tool_calls_with_ids(rec)]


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


def _basename(path_str: str) -> str:
    return Path(path_str.replace("\\", "/")).name


def _format_targets(files: list[str], limit: int = 4) -> str:
    return ", ".join(list(dict.fromkeys(_basename(f) for f in files if f))[:limit])


def _extract_subagent_id_from_text(txt: str) -> str | None:
    m = SUBAGENT_ID_RE.search(txt)
    return m.group(1) if m else None


def _extract_subagent_id(rec: dict[str, Any]) -> str | None:
    content = rec.get("content")
    if isinstance(content, str):
        return _extract_subagent_id_from_text(content)
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                sid = _extract_subagent_id_from_text(str(block.get("text") or block.get("content") or ""))
                if sid:
                    return sid
    return None


def _classify_subagent_role(args: dict[str, Any]) -> str | None:
    tname = str(args.get("TypeName") or args.get("subagent_type") or args.get("type_name") or "").strip().lower()
    if "patpat-reviewer" in tname:
        return "patpat-reviewer"
    if tname == "browser":
        return "browser"
    return None


def _extract_subagent_target_id(args: dict[str, Any]) -> str:
    for key in ("Recipient", "recipient", "to", "resume", "agent_id", "agentId", "conversationId", "conversation_id"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _build_subagent_role_map(records: list[dict[str, Any]]) -> dict[str, str]:
    """Map spawned subagent IDs to 'patpat-reviewer' or 'browser' across hosts (Antigravity, Claude Code, etc.)."""
    role_map: dict[str, str] = {}
    n_recs = len(records)
    for idx, rec in enumerate(records):
        content = rec.get("content")
        if rec.get("type") == "SYSTEM_MESSAGE" and isinstance(content, str) and "sender=system " in content:
            m = BROWSER_HOST_FACTS_RE.search(content)
            if m:
                role_map.setdefault(m.group(1), "browser")

        calls = _extract_tool_calls_with_ids(rec)
        if not calls:
            continue
        subagent_calls = [
            (k, _classify_subagent_role(args), call_id)
            for k, (name, args, call_id) in enumerate(calls)
            if name in SUBAGENT_INVOKE_TOOLS
        ]
        if not any(role for _, role, _ in subagent_calls):
            continue

        if rec.get("role") == "assistant":
            # Claude Code: batched tool_result blocks in following role=="user" record(s); match by tool_use_id first.
            by_id: dict[str, str] = {}
            positional: list[str | None] = []
            for probe in range(idx + 1, min(n_recs, idx + 4)):
                prec = records[probe]
                if prec.get("role") == "assistant" or _extract_user_text(prec) is not None:
                    break
                pcontent = prec.get("content")
                if isinstance(pcontent, list):
                    for block in pcontent:
                        if isinstance(block, dict) and block.get("type") == "tool_result":
                            sid = _extract_subagent_id_from_text(str(block.get("text") or block.get("content") or ""))
                            positional.append(sid)
                            tuid = block.get("tool_use_id")
                            if isinstance(tuid, str) and sid:
                                by_id[tuid] = sid
            for k, role, call_id in subagent_calls:
                if not role:
                    continue
                sid = by_id.get(call_id) if call_id else (positional[k] if k < len(positional) else None)
                if sid:
                    role_map[sid] = role
        else:
            # Antigravity: collect contiguous GENERIC/tool response records in exact call order, skipping SYSTEM_MESSAGE.
            responses: list[dict[str, Any]] = []
            for probe in range(idx + 1, min(n_recs, idx + len(calls) + 6)):
                prec = records[probe]
                if prec.get("type") == "PLANNER_RESPONSE" or _extract_user_text(prec) is not None:
                    break
                if prec.get("type") == "GENERIC" or prec.get("role") == "tool":
                    responses.append(prec)
                    if len(responses) >= len(calls):
                        break
            for k, role, _ in subagent_calls:
                if not role or k >= len(responses):
                    continue
                sid = _extract_subagent_id(responses[k])
                if sid:
                    role_map[sid] = role
    return role_map


def _resolve_subagent_call_role(
    name: str,
    args: dict[str, Any],
    subagent_roles: dict[str, str],
) -> str | None:
    if name in SUBAGENT_INVOKE_TOOLS:
        role = _classify_subagent_role(args)
        if role:
            return role
        target_id = _extract_subagent_target_id(args)
        return subagent_roles.get(target_id) if target_id else None
    if name in SUBAGENT_MESSAGE_TOOLS:
        target_id = _extract_subagent_target_id(args)
        return subagent_roles.get(target_id) if target_id else None
    return None


def _window_review_outcome(
    window_recs: list[dict[str, Any]],
    subagent_roles: dict[str, str] | None = None,
) -> str:
    """Classify a patpat-reviewer follow-up window as 'error', 'changes_requested', or 'ok'."""
    if _window_has_review_error(window_recs):
        return "error"
    roles = subagent_roles or {}
    for r in window_recs:
        # Stop scanning if a subsequent patpat-reviewer invocation/reuse starts in this window.
        for name, args in _extract_tool_calls(r):
            if _resolve_subagent_call_role(name, args, roles) == "patpat-reviewer":
                return "ok"
        rtype = r.get("type")
        if rtype in ("PLANNER_RESPONSE", "USER_INPUT") or r.get("role") == "assistant":
            continue
        c = r.get("content")
        if isinstance(c, str):
            if r.get("role") == "user":
                continue
            body = c.split("content=", 1)[1] if "content=" in c else c
            if REVIEW_PASS_HINT.search(body):
                return "ok"
            if REVIEW_REJECT_HINT.search(body):
                return "changes_requested"
        elif isinstance(c, list):
            for block in c:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    txt = str(block.get("text") or block.get("content") or "")
                    if REVIEW_PASS_HINT.search(txt):
                        return "ok"
                    if REVIEW_REJECT_HINT.search(txt):
                        return "changes_requested"
    return "ok"


def _has_open_ui_gate(ui_files: list[str]) -> bool:
    return any(Path(f.replace("\\", "/")).suffix.lower() in INTERACTIVE_UI_EXTENSIONS for f in ui_files) or (
        len(ui_files) >= MULTI_FILE_REVIEW_THRESHOLD
    )


def _is_cosmetic_delta(files: list[str]) -> bool:
    """True when 1..2 non-sensitive pure style files were edited after a passing review."""
    return 1 <= len(files) <= 2 and all(
        Path(f.replace("\\", "/")).suffix.lower() in STYLE_UI_EXTENSIONS
        and not SENSITIVE_PATH.search(f.replace("\\", "/"))
        for f in files
    )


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

    # Track prior unclosed high-risk gates across turns without leaking into unrelated casual turns.
    subagent_roles = _build_subagent_role_map(records)
    turn_patpat_active = False
    unclosed_sensitive_files: list[str] = []
    unclosed_behavioral_files: list[str] = []
    unclosed_ui_files: list[str] = []
    unclosed_review_failed = False
    unclosed_review_rejected = False

    if last_user_idx > 0:
        prior_review_ok = False
        prior_review_passed = False
        prior_review_idx = -1
        prior_edit_last_idx: dict[str, int] = {}
        prior_browser_ok = False

        def _prior_review_cleared() -> bool:
            if prior_review_ok:
                return True
            if prior_review_passed and prior_review_idx >= 0 and not unclosed_review_failed and not unclosed_review_rejected:
                post_edits = [
                    f for f in unclosed_behavioral_files if prior_edit_last_idx.get(f, -1) >= prior_review_idx
                ]
                return _is_cosmetic_delta(post_edits)
            return False

        for idx, rec in enumerate(records[:last_user_idx]):
            utext = _extract_user_text(rec)
            if utext is not None:
                # Flush already-passed gates (including cosmetic-delta clears) and sub-threshold scratch lists.
                if _prior_review_cleared():
                    unclosed_sensitive_files.clear()
                    unclosed_behavioral_files.clear()
                    prior_edit_last_idx.clear()
                    unclosed_review_failed = False
                    unclosed_review_rejected = False
                    prior_review_ok = False
                    prior_review_passed = False
                    prior_review_idx = -1
                if prior_browser_ok:
                    unclosed_ui_files.clear()
                    prior_browser_ok = False
                if (
                    not unclosed_sensitive_files
                    and len(unclosed_behavioral_files) < MULTI_FILE_REVIEW_THRESHOLD
                    and not unclosed_review_failed
                    and not unclosed_review_rejected
                ):
                    unclosed_behavioral_files.clear()
                    prior_edit_last_idx.clear()
                if not _has_open_ui_gate(unclosed_ui_files):
                    unclosed_ui_files.clear()
                turn_patpat_active = bool(PATPAT_TRIGGER.search(utext))
                continue
            content_str = rec.get("content") if isinstance(rec.get("content"), str) else ""
            if (rec.get("type") == "GENERIC" or rec.get("role") == "tool") and AUTH_WALL_HINT.search(content_str):
                prior_browser_ok = False
            for name, args in _extract_tool_calls(rec):
                if name == "read_file":
                    p = _norm_lower(_extract_path(args) or "")
                    if "skills/patpat/skill.md" in p or "skills/patpat-loop/skill.md" in p:
                        turn_patpat_active = True
                prior_gate_open = bool(
                    unclosed_sensitive_files
                    or len(unclosed_behavioral_files) >= MULTI_FILE_REVIEW_THRESHOLD
                    or unclosed_review_failed
                    or unclosed_review_rejected
                    or _has_open_ui_gate(unclosed_ui_files)
                )
                if not turn_patpat_active and not prior_gate_open:
                    continue
                if name in EDIT_TOOLS:
                    p = _extract_path(args)
                    if p:
                        suf = Path(p.replace("\\", "/")).suffix.lower()
                        if SENSITIVE_PATH.search(p.replace("\\", "/")):
                            if p not in unclosed_sensitive_files:
                                unclosed_sensitive_files.append(p)
                            prior_review_ok = False
                            unclosed_review_failed = False
                        if suf not in DOC_EXTENSIONS:
                            if p not in unclosed_behavioral_files:
                                unclosed_behavioral_files.append(p)
                            prior_edit_last_idx[p] = idx
                            prior_review_ok = False
                            unclosed_review_failed = False
                        if suf in UI_EXTENSIONS:
                            if p not in unclosed_ui_files:
                                unclosed_ui_files.append(p)
                            prior_browser_ok = False
                elif name in SHELL_TOOLS:
                    cmd = str(args.get("CommandLine") or args.get("command") or "")
                    if PLAYWRIGHT_CMD.search(cmd):
                        next_rec = records[idx + 1] if idx + 1 < last_user_idx else {}
                        if not _record_has_tool_error(next_rec):
                            prior_browser_ok = True
                elif name in SUBAGENT_INVOKE_TOOLS or name in SUBAGENT_MESSAGE_TOOLS:
                    role = _resolve_subagent_call_role(name, args, subagent_roles)
                    if role == "patpat-reviewer":
                        window = records[idx + 1 : min(last_user_idx, idx + 16)]
                        outcome = _window_review_outcome(window, subagent_roles)
                        if outcome == "error":
                            unclosed_review_failed = True
                            prior_review_ok = False
                            prior_review_passed = False
                            prior_review_idx = -1
                        elif outcome == "changes_requested":
                            unclosed_review_rejected = True
                            prior_review_ok = False
                            prior_review_passed = False
                            prior_review_idx = -1
                        else:
                            # Same-record edit + review can race and is not clean.
                            concurrent_edit = any(pos >= idx for pos in prior_edit_last_idx.values())
                            prior_review_ok = not concurrent_edit
                            prior_review_passed = True
                            prior_review_idx = idx
                            unclosed_review_failed = False
                            unclosed_review_rejected = False
                    elif role == "browser":
                        prior_browser_ok = True
                elif any(bt in name for bt in BROWSER_TOOLS):
                    prior_browser_ok = True
        if _prior_review_cleared():
            unclosed_sensitive_files.clear()
            unclosed_behavioral_files.clear()
            unclosed_review_failed = False
            unclosed_review_rejected = False
        elif len(unclosed_behavioral_files) < MULTI_FILE_REVIEW_THRESHOLD and not unclosed_review_rejected:
            # Only carry multi-file behavioral batches (>=4) or unresolved CHANGES_REQUESTED across turns.
            unclosed_behavioral_files.clear()
        if prior_browser_ok:
            unclosed_ui_files.clear()

    turn_records = records[last_user_idx:] if last_user_idx >= 0 else records
    edited_files: list[str] = []
    edit_last_pos: dict[str, int] = {}
    last_behavioral_edit_pos = -1
    last_ui_edit_pos = -1
    last_verify_pass_pos = -1
    last_review_pos = -1
    review_failed = False
    review_rejected = False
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
            elif name in SUBAGENT_INVOKE_TOOLS or name in SUBAGENT_MESSAGE_TOOLS:
                role = _resolve_subagent_call_role(name, args, subagent_roles)
                if role == "patpat-reviewer":
                    last_review_pos = pos
                    window = turn_records[pos + 1 : min(len(turn_records), pos + 16)]
                    outcome = _window_review_outcome(window, subagent_roles)
                    review_failed = outcome == "error"
                    review_rejected = outcome == "changes_requested"
                elif role == "browser":
                    browser_pos = pos
                    browser_hit_auth_wall = False
            elif any(bt in name for bt in BROWSER_TOOLS):
                browser_pos = pos
                browser_hit_auth_wall = False

    has_unclosed_ui = _has_open_ui_gate(unclosed_ui_files)

    return {
        "patpat_active": patpat_active_this_turn,
        "has_unclosed_prior_gate": bool(
            unclosed_sensitive_files
            or unclosed_behavioral_files
            or unclosed_review_failed
            or unclosed_review_rejected
            or has_unclosed_ui
        ),
        "unclosed_sensitive_files": unclosed_sensitive_files,
        "unclosed_behavioral_files": unclosed_behavioral_files,
        "unclosed_ui_files": unclosed_ui_files if has_unclosed_ui else [],
        "unclosed_review_failed": unclosed_review_failed,
        "unclosed_review_rejected": unclosed_review_rejected,
        "edited_files": edited_files,
        "edit_last_pos": edit_last_pos,
        "had_shell_activity": had_shell_activity,
        "last_behavioral_edit_pos": last_behavioral_edit_pos,
        "last_ui_edit_pos": last_ui_edit_pos,
        "last_verify_pass_pos": last_verify_pass_pos,
        "last_review_pos": last_review_pos,
        "review_failed": review_failed,
        "review_rejected": review_rejected,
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
    if low.startswith("unresolved review"):
        return "unresolved_review"
    if low.startswith("unreviewed"):
        return "unreviewed_edits"
    if low.startswith("unverified ui"):
        return "unverified_ui"
    if low.startswith("theatre browser"):
        return "theatre_browser"
    return "other"


def _record_friction(cwd_str: str | None, violations: list[str], files: list[str] | None = None) -> None:
    """Fail-silent repo-scoped atomic friction recorder in `<git-dir>/patpat/friction-inbox.jsonl`."""
    gdir = _resolve_git_dir(cwd_str)
    if gdir is None or not violations:
        return
    tmp_path: Path | None = None
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    basenames = list(dict.fromkeys(_basename(f) for f in (files or []) if f))[:4]
    try:
        inbox = gdir / "patpat" / "friction-inbox.jsonl"
        inbox.parent.mkdir(parents=True, exist_ok=True)
        existing = inbox.read_text(encoding="utf-8-sig", errors="replace").splitlines() if inbox.is_file() else []
        for msg in violations:
            entry: dict[str, Any] = {
                "ts": ts,
                "category": _categorize_violation(msg),
                "reason": msg[:200],
            }
            if basenames:
                entry["files"] = basenames
            existing.append(json.dumps(entry))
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
        names = _format_targets(stale_edits)
        violations.append(
            f"Stale verify: edited ({names}) after last passing check while claiming verified; run a fresh check or report 'implemented but not verified'."
        )

    # 3. Missing / 429-Failed / Unresolved Cold-Context Review Gate (sensitive, >=4 behavioral, or CHANGES_REQUESTED)
    all_sensitive = list(dict.fromkeys([*sensitive_edits, *facts["unclosed_sensitive_files"]]))
    all_behavioral = list(dict.fromkeys([*behavioral_edits, *facts["unclosed_behavioral_files"]]))
    review_rejected = bool(facts["review_rejected"] or (facts["unclosed_review_rejected"] and facts["last_review_pos"] < 0))
    needs_review = bool(all_sensitive) or len(all_behavioral) >= MULTI_FILE_REVIEW_THRESHOLD or review_rejected
    review_current = (
        facts["last_review_pos"] > facts["last_behavioral_edit_pos"]
        and not facts["review_failed"]
        and not review_rejected
    )
    if needs_review and not review_current and not has_unverified_disclosure:
        post_review_edits = (
            [f for f in behavioral_edits if edit_last_pos.get(f, -1) >= facts["last_review_pos"]]
            if facts["last_review_pos"] >= 0 and not facts["review_failed"]
            else []
        )
        # Smart cosmetic delta tolerance: after a passing review in this turn, <=2 pure CSS/style
        # follow-up tweaks (no concurrent edit, logic, tsx, or sensitive files) do not force full re-review.
        cosmetic_post_review_only = (
            facts["last_review_pos"] >= 0
            and not facts["review_failed"]
            and not review_rejected
            and _is_cosmetic_delta(post_review_edits)
        )
        display_files = post_review_edits or all_sensitive or all_behavioral
        targets = _format_targets(display_files)
        if facts["review_failed"] or (facts["unclosed_review_failed"] and facts["last_review_pos"] < 0):
            violations.append(
                f"Failed review gate: cold-context patpat-reviewer errored (e.g. 429) on high-risk edits ({targets}); retry review or explicitly disclose unreviewed status."
            )
        elif review_rejected:
            if post_review_edits:
                violations.append(
                    f"Unresolved review findings ({targets}): post-feedback edits still require a fresh cold-context patpat-reviewer pass."
                )
            else:
                violations.append(
                    f"Unresolved review findings ({targets}): patpat-reviewer requested changes; fix findings and re-run cold-context patpat-reviewer before finalizing."
                )
        elif not cosmetic_post_review_only and (all_sensitive or len(all_behavioral) >= MULTI_FILE_REVIEW_THRESHOLD) and (
            edited or facts["had_shell_activity"] or claims_verified
        ):
            violations.append(
                f"Unreviewed high-risk/multi-file edits ({targets}): run cold-context patpat-reviewer before finalizing."
            )

    # 4. Diff-Scoped UI & Theatre Browser Verification Gate
    # Pure CSS/style tweaks (<4 files) stay exempt unless explicitly claiming verified;
    # interactive UI components (.tsx/.jsx/.vue/.svelte/.html) or >=4 UI files require live browser/E2E proof
    # or honest 'partially verified' disclosure.
    all_ui_edits = list(dict.fromkeys([*ui_edits, *facts["unclosed_ui_files"]]))
    has_interactive_ui = any(Path(f.replace("\\", "/")).suffix.lower() in INTERACTIVE_UI_EXTENSIONS for f in all_ui_edits)
    ui_gate_triggered = bool(all_ui_edits) and not has_unverified_disclosure and (
        claims_verified
        or ((has_interactive_ui or len(all_ui_edits) >= MULTI_FILE_REVIEW_THRESHOLD) and (bool(edited) or facts["had_shell_activity"]))
    )
    if ui_gate_triggered:
        browser_clears_ui = facts["browser_pos"] >= 0 and facts["browser_pos"] >= facts["last_ui_edit_pos"]
        if not browser_clears_ui:
            post_browser_ui = (
                [f for f in all_ui_edits if edit_last_pos.get(f, -1) > facts["browser_pos"]]
                if facts["browser_pos"] >= 0
                else all_ui_edits
            ) or all_ui_edits
            violations.append(
                f"Unverified UI edits ({_format_targets(post_browser_ui)}): inspect live UI in browser or run E2E before finalizing, or report 'partially verified'."
            )
        elif facts["browser_hit_auth_wall"]:
            violations.append(
                "Theatre browser verify: browser stopped at /login or auth wall; sign in and inspect the rendered UI before claiming verified."
            )

    if not violations:
        return "allow", None
    _record_friction(cwd_str, violations, edited or all_behavioral or all_ui_edits)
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
        if rec.get("category") != "syntax_error" or not rec.get("ts") or "broken.py" not in (rec.get("files") or []):
            raise AssertionError(f"unexpected friction record: {rec}")
        _record_friction(str(f_repo), [f"Unverified UI edits ({i}.tsx)" for i in range(110)], ["a.tsx"])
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

        # 16. Diff-scoped UI gate: pure CSS tweak (<4 files, non-verified wording) stays allow;
        # interactive .tsx edit blocks even without saying "verified" unless 'partially verified' or E2E/browser ran.
        css_file = tmp / "tokens.css"
        css_file.write_text(":root { --accent: #0f52ba; }\n", encoding="utf-8")
        t_css = write_t("css_only.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat tweak token</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(css_file)}}]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_css), "lastUserInput": "/patpat tweak token", "finalModelOutput": "Updated accent token."})
        if dec != "allow":
            raise AssertionError(f"pure CSS tweak without verified claim must stay allow, got {dec!r} {r!r}")

        t_tsx = write_t("tsx_no_claim.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat add lightbox</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(good_ui)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm run build"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_tsx), "lastUserInput": "/patpat add lightbox", "finalModelOutput": "Done."})
        if dec != "continue" or "Unverified UI edits (App.tsx)" not in (r or ""):
            raise AssertionError(f"interactive .tsx edit without browser proof must block even on 'Done', got {dec!r} {r!r}")
        dec_partial, _ = evaluate_stop_gate({"transcriptPath": str(t_tsx), "lastUserInput": "/patpat add lightbox", "finalModelOutput": "Done (partially verified: build passed, browser click not run)."})
        if dec_partial != "allow":
            raise AssertionError("honest partially verified disclosure must allow interactive UI turn")

        # 17. npm/pnpm/yarn run test:e2e clears UI gate
        t_e2e = write_t("e2e_pass.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat add lightbox</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(good_ui)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm --workspace=apps/web run test:e2e"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_e2e), "lastUserInput": "/patpat add lightbox", "finalModelOutput": "Verified"})
        if dec != "allow":
            raise AssertionError(f"passing npm run test:e2e must clear UI gate, got {dec!r} {r!r}")

        # 18. Cross-turn carry for >=4 behavioral edits & unaddressed CHANGES_REQUESTED
        t_carry = write_t("carry_multi.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat refactor</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "args": {"Path": str(tmp / "f1.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "f2.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "f3.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "f4.ts")}},
            ]},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>continue</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm test"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_carry), "lastUserInput": "continue", "finalModelOutput": "Done"})
        if dec != "continue" or "Unreviewed high-risk/multi-file edits" not in (r or ""):
            raise AssertionError(f"expected cross-turn carry for 4-file edit, got {dec!r} {r!r}")

        t_rej = write_t("review_rejected.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat fix</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "f1.ts")}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=rev content=Verdict: CHANGES_REQUESTED\nFix null guard."},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_rej), "lastUserInput": "/patpat fix", "finalModelOutput": "Done"})
        if dec != "continue" or "Unresolved review findings" not in (r or ""):
            raise AssertionError(f"expected unresolved review findings block, got {dec!r} {r!r}")

        # 19. Post-CHANGES_REQUESTED edit without re-review must STILL block (single-turn & cross-turn),
        # and re-running patpat-reviewer with Verdict: pass clears it.
        t_rej_edit = write_t("review_rejected_edit.jsonl", json.loads("[" + ",".join(t_rej.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "f1.ts")}}]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_rej_edit), "lastUserInput": "/patpat fix", "finalModelOutput": "Done"})
        if dec != "continue" or "Unresolved review findings" not in (r or ""):
            raise AssertionError(f"post-CHANGES_REQUESTED edit without re-review must block, got {dec!r} {r!r}")

        t_rej_cross = write_t("review_rejected_cross.jsonl", json.loads("[" + ",".join(t_rej_edit.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>continue</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm test"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_rej_cross), "lastUserInput": "continue", "finalModelOutput": "Verified"})
        if dec != "continue" or "Unresolved review findings" not in (r or ""):
            raise AssertionError(f"cross-turn post-CHANGES_REQUESTED edit must still block, got {dec!r} {r!r}")

        t_rej_cleared = write_t("review_rejected_cleared.jsonl", json.loads("[" + ",".join(t_rej_edit.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=rev content=Verdict: pass\nVerified CHANGES_REQUESTED detection; no reason to request changes."},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_rej_cleared), "lastUserInput": "/patpat fix", "finalModelOutput": "Done"})
        if dec != "allow":
            raise AssertionError(f"Verdict: pass mentioning CHANGES_REQUESTED/request changes must allow, got {dec!r} {r!r}")

        # 20. Casual non-/patpat turns after a clean 1-file /patpat turn must NOT accumulate into a 4-file block (C5).
        t_casual_iso = write_t("casual_iso.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat quick fix</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "a.ts")}}]},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>tweak b</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "b.ts")}}]},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>tweak c</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "c.ts")}}]},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>tweak d</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "d.ts")}}]},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>tweak e</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "e.ts")}}]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_casual_iso), "lastUserInput": "tweak e", "finalModelOutput": "Done"})
        if dec != "allow":
            raise AssertionError(f"casual non-patpat turns must never accumulate across turns, got {dec!r} {r!r}")

        # 21. Windows backslash path basename extraction must not leak full path or username.
        if _basename(r"C:\Users\alice\repo\App.tsx") != "App.tsx":
            raise AssertionError("Windows backslash basename extraction failed")

        # 22. Passed Turn 1 sensitive gate must NOT be resurrected by casual Turn 2/3 edits.
        t_no_resurrect = write_t("no_resurrect.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat fix mig</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(mig)}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=rev content=Verdict: pass"},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>tweak a</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "a.ts")}}]},
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>tweak b</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "b.ts")}}]},
        ])
        dec, r = evaluate_stop_gate({"transcriptPath": str(t_no_resurrect), "lastUserInput": "tweak b", "finalModelOutput": "Done"})
        if dec != "allow":
            raise AssertionError(f"passed Turn 1 sensitive gate must not be resurrected by casual Turn 2/3 edits, got {dec!r} {r!r}")

        # 23. Antigravity send_message reuse of browser & patpat-reviewer clears UI & review gates;
        # messaging an unrelated research subagent must NOT clear either gate.
        t_reuse = write_t("subagent_reuse.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "invoke_subagent", "arguments": {"TypeName": json.dumps("browser")}},
                {"name": "invoke_subagent", "arguments": {"TypeName": json.dumps("patpat-reviewer")}},
                {"name": "invoke_subagent", "arguments": {"TypeName": json.dumps("research")}},
            ]},
            {"type": "GENERIC", "content": 'Created the following subagent:\n{"conversationId": "7af778c0-7578-401a-a83c-c0db77b7c0be"}'},
            {"type": "GENERIC", "content": 'Created the following subagent:\n{"conversationId": "cf2f94eb-ccb4-4cdc-ace1-8d04c7f5b709"}'},
            {"type": "GENERIC", "content": 'Created the following subagent:\n{"conversationId": "11111111-2222-3333-4444-555555555555"}'},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(good_ui))}},
                {"name": "edit_file", "arguments": {"Path": json.dumps(str(mig))}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "run_command", "arguments": {"CommandLine": json.dumps("npm run build")}},
            ]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "send_message", "arguments": {"Recipient": json.dumps("11111111-2222-3333-4444-555555555555"), "Message": json.dumps("check")}},
            ]},
        ])
        dec_res, r_res = evaluate_stop_gate({"transcriptPath": str(t_reuse), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified"})
        if dec_res != "continue" or "Unreviewed high-risk" not in (r_res or "") or "Unverified UI edits" not in (r_res or ""):
            raise AssertionError(f"send_message to research subagent must NOT clear gates, got {dec_res!r} {r_res!r}")

        t_reuse_ok = write_t("subagent_reuse_ok.jsonl", json.loads("[" + ",".join(t_reuse.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "send_message", "arguments": {"Recipient": json.dumps("7af778c0-7578-401a-a83c-c0db77b7c0be"), "Message": json.dumps("re-check UI")}},
                {"name": "send_message", "arguments": {"Recipient": json.dumps("cf2f94eb-ccb4-4cdc-ace1-8d04c7f5b709"), "Message": json.dumps("re-review")}},
            ]},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=cf2f94eb-ccb4-4cdc-ace1-8d04c7f5b709 content=Verdict: pass"},
        ])
        dec_ok, r_ok = evaluate_stop_gate({"transcriptPath": str(t_reuse_ok), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Verified"})
        if dec_ok != "allow":
            raise AssertionError(f"send_message to known browser & patpat-reviewer must clear gates, got {dec_ok!r} {r_ok!r}")

        # 24. Claude Code parallel Agent(Explore + patpat-reviewer) with reversed tool_use_id results,
        # Agent(resume=...) & SendMessage(to=...) reuse, plus deduplicated basenames.
        t_cc_par = write_t("claude_parallel.jsonl", [
            {"role": "user", "content": "/patpat polish UI"},
            {"role": "assistant", "content": [
                {"type": "tool_use", "id": "toolu_rev", "name": "Agent", "input": {"subagent_type": "patpat-reviewer"}},
                {"type": "tool_use", "id": "toolu_exp", "name": "Agent", "input": {"subagent_type": "Explore"}},
                {"type": "tool_use", "id": "toolu_brw", "name": "Agent", "input": {"subagent_type": "browser"}},
            ]},
            {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_exp", "content": "agentId: explore-11111111"},
                {"type": "tool_result", "tool_use_id": "toolu_rev", "content": "agentId: reviewer-22222222"},
                {"type": "tool_result", "tool_use_id": "toolu_brw", "content": "agentId: browser-33333333"},
            ]},
            {"role": "assistant", "content": [
                {"type": "tool_use", "id": "toolu_e1", "name": "Edit", "input": {"file_path": str(mig)}},
                {"type": "tool_use", "id": "toolu_e2", "name": "Edit", "input": {"file_path": str(good_ui)}},
            ]},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_m1", "name": "SendMessage", "input": {"to": "explore-11111111", "message": "check"}}]},
        ])
        dec_exp, r_exp = evaluate_stop_gate({"transcriptPath": str(t_cc_par), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Done"})
        if dec_exp != "continue" or "Unreviewed high-risk" not in (r_exp or "") or "Unverified UI edits" not in (r_exp or ""):
            raise AssertionError(f"Explore agent must NOT be poisoned as reviewer/browser, got {dec_exp!r} {r_exp!r}")

        t_cc_ok = write_t("claude_parallel_ok.jsonl", json.loads("[" + ",".join(t_cc_par.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"role": "assistant", "content": [
                {"type": "tool_use", "id": "toolu_m2", "name": "Agent", "input": {"resume": "reviewer-22222222", "prompt": "re-review"}},
                {"type": "tool_use", "id": "toolu_m3", "name": "SendMessage", "input": {"to": "browser-33333333", "message": "re-verify UI"}},
            ]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_m2", "content": "Verdict: pass"}]},
        ])
        dec_cc, r_cc = evaluate_stop_gate({"transcriptPath": str(t_cc_ok), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Done"})
        if dec_cc != "allow":
            raise AssertionError(f"Claude Code Agent(resume) + SendMessage(to) must clear both gates, got {dec_cc!r} {r_cc!r}")
        if _format_targets(["a/plugin.json", "b/plugin.json", "c/app.ts"]) != "plugin.json, app.ts":
            raise AssertionError("duplicate basenames must be deduplicated in target list")

        # 25. BROWSER_HOST_FACTS host-verified fallback registers browser even without invoke_subagent in tail,
        # while prose mentioning BROWSER_HOST_FACTS from a research subagent must NOT poison role_map.
        t_bhf = write_t("bhf.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat polish UI</USER_REQUEST>"},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=research-99999999 content=Audited BROWSER_HOST_FACTS_RE in patpat_stop_gate.py"},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] timestamp=2026-12-31T05:59:00Z sender=system priority=MESSAGE_PRIORITY_LOW content=[BROWSER_HOST_FACTS subagent=browser-88888888] Host-observed facts."},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "arguments": {"Path": json.dumps(str(good_ui))}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "send_message", "arguments": {"Recipient": json.dumps("research-99999999"), "Message": json.dumps("hi")}}]},
        ])
        dec_bhf_bad, r_bhf_bad = evaluate_stop_gate({"transcriptPath": str(t_bhf), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Done"})
        if dec_bhf_bad != "continue" or "Unverified UI edits" not in (r_bhf_bad or ""):
            raise AssertionError(f"prose mentioning BROWSER_HOST_FACTS must NOT poison research subagent, got {dec_bhf_bad!r} {r_bhf_bad!r}")

        t_bhf_ok = write_t("bhf_ok.jsonl", json.loads("[" + ",".join(t_bhf.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "send_message", "arguments": {"Recipient": json.dumps("browser-88888888"), "Message": json.dumps("re-check")}}]},
        ])
        dec_bhf_ok, r_bhf_ok = evaluate_stop_gate({"transcriptPath": str(t_bhf_ok), "lastUserInput": "/patpat polish UI", "finalModelOutput": "Done"})
        if dec_bhf_ok != "allow":
            raise AssertionError(f"host-verified BROWSER_HOST_FACTS subagent reuse must clear UI gate, got {dec_bhf_ok!r} {r_bhf_ok!r}")

        # 26. Smart cosmetic delta tolerance: <=2 pure CSS tweaks after a passing review do not force re-review,
        # while a post-PASS logic (.ts) edit still requires re-review.
        t_cosmetic = write_t("cosmetic_delta.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat refactor</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "args": {"Path": str(tmp / "f1.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "f2.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "f3.ts")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "f4.ts")}},
            ]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}}]},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=rev content=Verdict: pass"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(css_file)}}]},
        ])
        dec_cos, r_cos = evaluate_stop_gate({"transcriptPath": str(t_cosmetic), "lastUserInput": "/patpat refactor", "finalModelOutput": "Done"})
        if dec_cos != "allow":
            raise AssertionError(f"1 pure CSS tweak after passing review must allow without re-review, got {dec_cos!r} {r_cos!r}")

        t_post_logic = write_t("post_pass_logic.jsonl", json.loads("[" + ",".join(t_cosmetic.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(tmp / "f1.ts")}}]},
        ])
        dec_log, r_log = evaluate_stop_gate({"transcriptPath": str(t_post_logic), "lastUserInput": "/patpat refactor", "finalModelOutput": "Done"})
        if dec_log != "continue" or "Unreviewed high-risk/multi-file edits" not in (r_log or "") or "f1.ts" not in (r_log or ""):
            raise AssertionError(f"post-PASS logic edit must still require re-review, got {dec_log!r} {r_log!r}")

        # 27. Concurrent same-record sensitive edit + patpat-reviewer followed by a .css tweak MUST still block.
        t_concurrent = write_t("concurrent_edit_review.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>/patpat fix mig</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "args": {"Path": str(mig)}},
                {"name": "invoke_subagent", "args": {"TypeName": "patpat-reviewer"}},
            ]},
            {"type": "SYSTEM_MESSAGE", "content": "[Message] sender=rev content=Verdict: pass"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(css_file)}}]},
        ])
        dec_conc, r_conc = evaluate_stop_gate({"transcriptPath": str(t_concurrent), "lastUserInput": "/patpat fix mig", "finalModelOutput": "Done"})
        if dec_conc != "continue" or "v19_schema.sql" not in (r_conc or ""):
            raise AssertionError(f"concurrent edit+review plus trailing CSS must still block on v19_schema.sql, got {dec_conc!r} {r_conc!r}")

        # 28. Cross-turn parity for cosmetic delta: Turn-1 PASS + 1 CSS tweak must NOT resurrect on Turn 2;
        # Turn-1 PASS + 3 CSS tweaks must block on BOTH Turn 1 and Turn 2.
        t_cosmetic_t2 = write_t("cosmetic_delta_t2.jsonl", json.loads("[" + ",".join(t_cosmetic.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>run tests</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm test"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec_ct2, r_ct2 = evaluate_stop_gate({"transcriptPath": str(t_cosmetic_t2), "lastUserInput": "run tests", "finalModelOutput": "Verified"})
        if dec_ct2 != "allow":
            raise AssertionError(f"Turn-1 cosmetic delta must not resurrect on Turn 2, got {dec_ct2!r} {r_ct2!r}")

        t_css3 = write_t("cosmetic_3css.jsonl", json.loads("[" + ",".join(t_cosmetic.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "edit_file", "args": {"Path": str(tmp / "c2.css")}},
                {"name": "edit_file", "args": {"Path": str(tmp / "c3.css")}},
            ]},
        ])
        dec_3t1, r_3t1 = evaluate_stop_gate({"transcriptPath": str(t_css3), "lastUserInput": "/patpat refactor", "finalModelOutput": "Done"})
        if dec_3t1 != "continue" or "Unreviewed high-risk/multi-file edits" not in (r_3t1 or ""):
            raise AssertionError(f"3 post-PASS CSS edits must block on Turn 1, got {dec_3t1!r} {r_3t1!r}")
        t_css3_t2 = write_t("cosmetic_3css_t2.jsonl", json.loads("[" + ",".join(t_css3.read_text(encoding="utf-8").splitlines()) + "]") + [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>run tests</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "npm test"}}]},
            {"type": "GENERIC", "exit_code": 0, "content": "ok"},
        ])
        dec_3t2, r_3t2 = evaluate_stop_gate({"transcriptPath": str(t_css3_t2), "lastUserInput": "run tests", "finalModelOutput": "Done"})
        if dec_3t2 != "continue" or "Unreviewed high-risk/multi-file edits" not in (r_3t2 or ""):
            raise AssertionError(f"3 post-PASS CSS edits must also block on Turn 2, got {dec_3t2!r} {r_3t2!r}")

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
