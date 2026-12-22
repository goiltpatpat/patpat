#!/usr/bin/env python3
"""Persist Patpat Loop across later turns when the host trusts plugin hooks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys

if sys.version_info < (3, 11):
    sys.stderr.write("Patpat hook error: python3 or python 3.11+ is required on PATH.\n")
    raise SystemExit(127)
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

STATE_SCHEMA = 2
DEFAULT_TTL_MS = 30 * 24 * 60 * 60 * 1000
MAX_BACKWARD_CLOCK_SKEW_MS = 60 * 1000
MAX_SESSION_ID_LENGTH = 512
MAX_STATE_BYTES = 16 * 1024
MAX_STDIN_BYTES = 256 * 1024
ACTIVATION_ID = re.compile(r"^[0-9a-f]{64}$")
STATE_FILENAME = re.compile(r"^[0-9a-f]{64}\.json$")
# Two-layer language-agnostic design: this deterministic hook matches universal
# explicit syntax (`/` or `$` tokens + canonical English triggers) across
# languages, while natural-language opt-out in any language is interpreted by
# the LLM per operating-protocol.md (which can clear sticky state via --clear).
_POLITE_PREFIX = (
    r"(?:(?:hey|hi|hello|yo|ok|okay|alright|sure|thanks|thank\s+you)\b[\s,!:;-]*)*"
    r"(?:(?:please|plz|pls)\b[\s,]*|"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)|"
    r"(?:let'?s|go\s+ahead\s+and)\s+)*"
)
_LEADING_MENTIONS = r"(?:@\[[^\]]+\][ \t]*)*"
_PATPAT_TOKEN = r"(?:/|\$)(?:patpat:)?patpat(?:-loop)?"
_DISABLE_SUBCOMMANDS = r"(?:off|stop|disab?le|disble|disbale|diable|deactivate|exit)(?=$|[\s.,!?;:])"
DIRECT_ACTIVATION = re.compile(
    rf"^\s*{_LEADING_MENTIONS}{_POLITE_PREFIX}"
    rf"{_PATPAT_TOKEN}"
    rf"(?!\s+{_DISABLE_SUBCOMMANDS})"
    r"(?:[.!?]*\s*$|\s+(?!(?:do\s+not|don't|dont|never|not|without\s+(?:activating|enabling|using|turning\s+on))\b)\S)",
    re.IGNORECASE,
)
_LINE_START_ACTIVATION = re.compile(
    rf"(?:^|\r?\n)[ \t]*{_PATPAT_TOKEN}"
    rf"(?!\s+{_DISABLE_SUBCOMMANDS})"
    r"(?:[.!?]*[ \t]*(?:\r?\n|$)|[ \t]+(?!(?:do\s+not|don't|dont|never|not|without\s+(?:activating|enabling|using|turning\s+on))\b)\S)",
    re.IGNORECASE,
)
_FENCED_CODE_BLOCK = re.compile(r"(?P<fence>```|~~~).*?(?:(?P=fence)|$)", re.DOTALL)
_LINE_START_DISABLE = re.compile(
    rf"(?:^|\r?\n)[ \t]*{_PATPAT_TOKEN}\s+{_DISABLE_SUBCOMMANDS}",
    re.IGNORECASE,
)
USE_ACTIVATION = re.compile(
    rf"^\s*{_LEADING_MENTIONS}{_POLITE_PREFIX}"
    r"use\s+(?:(?:/|\$)?(?:patpat:)?patpat(?:-loop)?)\s+(?:to|for)\s+"
    r"(?!(?:not|never|avoid|without|docs?|document|documentation|examples?|quote)\b)\S",
    re.IGNORECASE,
)
DISABLE = re.compile(
    rf"^\s*{_LEADING_MENTIONS}{_POLITE_PREFIX}"
    r"(?:"
    rf"{_PATPAT_TOKEN}\s+{_DISABLE_SUBCOMMANDS}"
    r"|"
    r"(?:(?:disab?le|disble|disbale|diable|deactivate|exit)\s+|"
    r"leave\s+(?!(?:the\s+)?(?:/|\$)?(?:patpat:)?patpat(?:-loop)?\s+(?:active|on|enabled|alone|running|in\s+place)\b)|"
    r"stop(?:\s+using)?\s+|"
    r"(?:turn|switch)\s+off\s+|"
    r"opt\s+out(?:\s+of)?\s+)"
    r"(?:the\s+)?(?:/|\$)?(?:patpat:)?patpat(?:-loop)?(?=$|[\s.,!?;:])(?!\s+from\b)"
    r")",
    re.IGNORECASE,
)
STICKY_CONTEXT = (
    "Patpat Loop is active. Use the Patpat Loop skill for this turn; follow the operating protocol. "
    "Re-classify each new task; elevate asks to repo symbols, domain/craft/eval terms, first-principles & criteria. "
    "Major/UI craft: references, rough E2E, live inspect, rebuild if stuck, Draft 1 + fresh critic, note weaknesses. "
    "Design-gate if adding/removing/swapping/major-bumps a direct runtime dependency, SDK, or service provider, or editing auth/secrets/billing/schema/contracts/CI/deploy. "
    "Auth/billing/secrets/schema/migration, architecture, or cross-cutting work needs independent review before reporting. "
    "Activation authorizes the loop, proof, and verification; default commit/PR needs delivery intent. "
    "Higher-priority repository rules or opt-out block delivery. Merge requires explicit \"land\" or \"merge\". "
    "Do not deploy, force-push, or publish packages by implication. "
    "A preview or staging deploy Patpat starts also needs named request, verify, review & rollback. "
    "perf->patpat-perf, slop->patpat-unslop, review->patpat-review, debug->patpat-debug, design->patpat-architect. "
    "Mirror the user's language."
)
STICKY_CONTEXT_COMPACT = (
    "Patpat Loop is active this session (follow operating protocol in any language; mirror the user's language). "
    "Elevate asks to repo symbols & domain/craft/eval terms; Proof before edit; verify real surface (UI: browser), fix worst defect, note weaknesses; "
    "after 2+ debug/churn turns, diff & falsify/rebuild; design-gate deps/auth/schema/contracts/CI; review schema/migration & cross-cutting; "
    'no implicit deploy; commit/PR needs delivery intent; merge needs explicit "land"/"merge".'
)
MAX_CONTEXT_CHARS = 1200
CIRCUIT_BREAKER_THRESHOLD = 2
CIRCUIT_BREAKER_CONTEXT = (
    "CIRCUIT BREAKER (2+ debug/churn turns): STOP patching symptoms. "
    "Diff recent commits, falsify premise, or rebuild cleanly; "
    "verify live and run cold-context review (patpat-review) before commit/deploy."
)
# Two-layer language-agnostic signal design (consistent with PR #176):
# Pure natural-language intent in any language is handled by the LLM via STICKY_CONTEXT_COMPACT;
# these deterministic patterns only match universal technical/code/protocol tokens shared across languages.
TURN_SIGNAL_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "debug",
        re.compile(
            r"\b(?:bugs?|broken|fails?|failing|failed|failures?|errors?|exceptions?|traceback|regressions?|crash(?:es|ed|ing)?|stuck|hang(?:s|ing)?|defects?|http\s*[45]\d\d)\b",
            re.IGNORECASE,
        ),
        "Signal[debug]: read patpat-debug; inspect recent diff/commits first to find the earliest bad state.",
    ),
    (
        "perf",
        re.compile(
            r"\b(?:perf|performance|latency|slow|slower|faster|speed|optimi[sz](?:e|ed|ing|ation)|benchmarks?|bottlenecks?|throughput|timeouts?)\b",
            re.IGNORECASE,
        ),
        "Signal[perf]: read patpat-perf; question arch/delete unnecessary steps; survey real bottlenecks -> ROI + minimal-verify plan; live A/B proof before/after.",
    ),
    (
        "ui",
        re.compile(
            r"\b(?:ui|ux|frontend|layout|css|dom|responsive|mobile|browser|rendered|visual|design\s+guide)\b",
            re.IGNORECASE,
        ),
        "Signal[ui]: verify live UI in browser (MCP -> browser subagent -> headless Playwright PNG+console+DOM; Desktop + Mobile); never stamp verified on build/unit tests alone.",
    ),
    (
        "delivery",
        re.compile(
            r"\b(?:commit|push|deploy|redeploy|restart\s+(?:prod|production|staging|live|service)|production|staging|preview|publish|release|pull\s+request|merge|land)\b",
            re.IGNORECASE,
        ),
        'Signal[delivery]: require fresh real-surface verify + independent review (patpat-review) before commit/deploy; merge needs explicit "land"/"merge".',
    ),
)
MULTI_FILE_REVIEW_THRESHOLD = 4
DIFF_LINES_REVIEW_THRESHOLD = 250
UI_CRAFT_FILES_THRESHOLD = 2
UI_CRAFT_LINES_THRESHOLD = 40
REPEAT_FILE_LEARN_THRESHOLD = 3
MAX_REPEAT_FILE_ENTRIES = 32
MAX_REPEAT_FILE_COUNT = 999
MAX_REPEAT_FILE_KEY_LENGTH = 256
SENSITIVE_REVIEW_PATH = re.compile(
    r"(?:^|/)(?:[^/]*(?:auth(?!ors?\b)|billing|secret|schema|migrat)[^/]*|\.github/workflows)(?:/|$)",
    re.IGNORECASE,
)
UI_FILE_EXTENSIONS = frozenset(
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
WORKSPACE_SIGNAL_TEXTS: dict[str, str] = {
    "review": (
        "Signal[review]: 4+ files, 250+ lines, or sensitive boundary changed; run cold-context review "
        "(patpat-review / patpat-reviewer) after fresh verify before reporting."
    ),
    "craft": (
        "Signal[craft]: UI wave; study references, cut AI cliches, inspect Desktop + Mobile & fix worst defect, "
        "send Draft 1 to a fresh critic."
    ),
    "learn": (
        "Signal[learn]: recurring churn detected (3+ turns); after verify, propose one structural guard "
        "via patpat-learn (test/lint/validator, wait for approval)."
    ),
}
SIGNAL_PRIORITY: tuple[str, ...] = ("delivery", "review", "ui", "debug", "perf", "craft", "learn")
PLUGIN_DATA_ENV_KEYS = ("PLUGIN_DATA", "GROK_PLUGIN_DATA", "CLAUDE_PLUGIN_DATA")


def hash_value(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def resolve_plugin_data(environment: Mapping[str, str] | None = None) -> str | None:
    values = os.environ if environment is None else environment
    for key in PLUGIN_DATA_ENV_KEYS:
        value = values.get(key)
        if value:
            return value
    return None


def session_key(session_id: object) -> str | None:
    if not isinstance(session_id, str) or not session_id or len(session_id) > MAX_SESSION_ID_LENGTH:
        return None
    return hash_value(session_id)


def project_fingerprint(cwd: object) -> str | None:
    if not isinstance(cwd, str) or not cwd or len(cwd) > 4096 or "\0" in cwd:
        return None
    return hash_value(os.path.normcase(str(Path(cwd))))


def classify_prompt(prompt: object) -> str:
    if not isinstance(prompt, str):
        return "inactive"
    if DISABLE.match(prompt.strip()):
        return "disable"
    if DIRECT_ACTIVATION.match(prompt) or USE_ACTIVATION.match(prompt):
        return "activate"
    # Allow standalone `/patpat` or `/patpat off` on its own line (e.g. Antigravity `@[conversation:"..."] ...\n/patpat ...`)
    # outside fenced code blocks (` ``` ` / `~~~`), unless immediately introduced by a colon line like `Example:\n/patpat ...`.
    if "\n" in prompt:
        unfenced = _FENCED_CODE_BLOCK.sub("", prompt)
        for match in _LINE_START_DISABLE.finditer(unfenced):
            prev_line = unfenced[: match.start()].rstrip(" \t\r\n") if match.start() > 0 else ""
            if not prev_line.endswith(":"):
                return "disable"
        for match in _LINE_START_ACTIVATION.finditer(unfenced):
            prev_line = unfenced[: match.start()].rstrip(" \t\r\n") if match.start() > 0 else ""
            if not prev_line.endswith(":"):
                return "activate"
    return "inactive"


_MENTION_TAG = re.compile(r'@\[(?:[^\]"]|"(?:\\.|[^"\\])*")*\]')


def classify_turn_signals(prompt: object) -> tuple[str, ...]:
    if not isinstance(prompt, str) or not prompt.strip():
        return ()
    # Strip fenced code blocks and host mention tags (e.g. `@[conversation:"..."]`, `@[Quote]`)
    # so pasted logs or quoted titles do not trigger false-positive turn signals.
    cleaned = _MENTION_TAG.sub(" ", _FENCED_CODE_BLOCK.sub(" ", prompt))
    if not cleaned.strip():
        return ()
    return tuple(name for name, pattern, _ in TURN_SIGNAL_PATTERNS if pattern.search(cleaned))


def compose_sticky_context(
    base: str,
    signals: tuple[str, ...] = (),
    consecutive_fix_turns: int = 0,
) -> str:
    parts = [base]
    if consecutive_fix_turns >= CIRCUIT_BREAKER_THRESHOLD:
        parts.append(CIRCUIT_BREAKER_CONTEXT)
    if signals:
        signal_map = {name: text for name, _, text in TURN_SIGNAL_PATTERNS}
        signal_map.update(WORKSPACE_SIGNAL_TEXTS)
        rank = {name: i for i, name in enumerate(SIGNAL_PRIORITY)}
        ordered_signals = sorted(dict.fromkeys(signals), key=lambda name: rank.get(name, len(rank)))
        for name in ordered_signals:
            delta = signal_map.get(name)
            if delta:
                parts.append(delta)
    result = parts[0]
    for addition in parts[1:]:
        candidate = f"{result} {addition}"
        if len(candidate) <= MAX_CONTEXT_CHARS:
            result = candidate
    return result


def state_paths(plugin_data: object, session_id: object) -> dict[str, Path] | None:
    key = session_key(session_id)
    if not key or not isinstance(plugin_data, str) or not plugin_data:
        return None
    try:
        root = Path(plugin_data).resolve() / "patpat-loop"
    except (OSError, RuntimeError, ValueError):
        return None
    return {
        "root": root,
        "state": root / "sessions" / f"{key}.json",
        "receipt": root / "receipts" / f"{key}.json",
    }


def _is_link_or_reparse_point(metadata: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return stat.S_ISLNK(metadata.st_mode) or bool(
        getattr(metadata, "st_file_attributes", 0) & reparse_flag
    )


def _real_directory_identity(path: Path) -> tuple[int, int] | None:
    try:
        metadata = path.lstat()
        resolved = path.resolve(strict=True)
    except (FileNotFoundError, OSError, RuntimeError):
        return None
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or _is_link_or_reparse_point(metadata)
        or os.path.normcase(str(path)) != os.path.normcase(str(resolved))
    ):
        return None
    return metadata.st_dev, metadata.st_ino


def _state_directory_binding(directory: Path) -> tuple[tuple[int, int], ...] | None:
    """Reject static redirects and bind path identities.

    This does not provide a race-free directory handle.
    """
    if (
        directory.name not in {"sessions", "receipts"}
        or directory.parent.name != "patpat-loop"
    ):
        return None
    binding: list[tuple[int, int]] = []
    for path in (directory.parent.parent, directory.parent, directory):
        identity = _real_directory_identity(path)
        if identity is None:
            return None
        binding.append(identity)
    return tuple(binding)


def ensure_state_directories(plugin_data: str) -> bool:
    """Create the state layout only beneath the host's canonical data root."""
    try:
        base = Path(plugin_data)
        base.mkdir(parents=True, exist_ok=True)
        if _real_directory_identity(base) is None:
            return False
        root = base / "patpat-loop"
        for directory in (root, root / "sessions", root / "receipts"):
            try:
                directory.mkdir()
            except FileExistsError:
                pass
            if _real_directory_identity(directory) is None:
                return False
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def atomic_write(target: Path, value: dict[str, Any]) -> None:
    binding = _state_directory_binding(target.parent)
    if binding is None or STATE_FILENAME.fullmatch(target.name) is None:
        raise OSError("state path is outside a safe Patpat state directory")
    fd, temporary = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    path = Path(temporary)
    try:
        if _state_directory_binding(target.parent) != binding:
            raise OSError("state directory changed while creating a temporary file")
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        handle = os.fdopen(fd, "w", encoding="utf-8")
        fd = -1
        with handle:
            json.dump(value, handle)
            handle.write("\n")
        if _state_directory_binding(target.parent) != binding:
            raise OSError("state directory changed before publishing state")
        os.replace(path, target)
    except Exception:
        if fd >= 0:
            os.close(fd)
        if _state_directory_binding(target.parent) == binding and path.exists():
            path.unlink()
        raise


def read_json(target: Path, maximum: int = MAX_STATE_BYTES) -> dict[str, Any] | None:
    binding = _state_directory_binding(target.parent)
    if binding is None or STATE_FILENAME.fullmatch(target.name) is None:
        return None
    flags = (
        os.O_RDONLY
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        before = target.lstat()
    except (FileNotFoundError, OSError):
        return None
    if _state_directory_binding(target.parent) != binding:
        return None
    if (
        not stat.S_ISREG(before.st_mode)
        or stat.S_ISLNK(before.st_mode)
        or before.st_nlink != 1
        or before.st_size > maximum
    ):
        return None
    try:
        descriptor = os.open(target, flags)
    except (FileNotFoundError, OSError):
        return None
    try:
        metadata = os.fstat(descriptor)
        if (
            _state_directory_binding(target.parent) != binding
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_size > maximum
            or (metadata.st_dev, metadata.st_ino) != (before.st_dev, before.st_ino)
        ):
            return None
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining > 0:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        if len(raw) > maximum:
            return None
        value = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    finally:
        os.close(descriptor)
    return value if isinstance(value, dict) else None


def remove_state_path(target: Path) -> bool:
    """Remove only the state entry itself; never follow a replacement link."""
    binding = _state_directory_binding(target.parent)
    if binding is None or STATE_FILENAME.fullmatch(target.name) is None:
        return False
    try:
        metadata = target.lstat()
    except (FileNotFoundError, OSError):
        return False
    if _state_directory_binding(target.parent) != binding:
        return False
    if stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
        try:
            target.unlink()
            return True
        except OSError:
            return False
    return False


def _project_fingerprints(cwd: object) -> set[str]:
    if not isinstance(cwd, str) or not cwd or len(cwd) > 4096 or "\0" in cwd:
        return set()
    candidates = {cwd}
    try:
        candidates.add(os.path.abspath(cwd))
        candidates.add(str(Path(cwd).resolve()))
    except (OSError, RuntimeError, ValueError):
        pass
    fingerprints: set[str] = set()
    for candidate in candidates:
        fp = project_fingerprint(candidate)
        if fp:
            fingerprints.add(fp)
    return fingerprints


def clear_sticky_state(
    plugin_data: str | None = None,
    *,
    session_id: object = None,
    cwd: object = None,
) -> int:
    """Safely clear active sticky state inside the hook's own state directory."""
    resolved_data = plugin_data if plugin_data is not None else resolve_plugin_data()
    if not isinstance(resolved_data, str) or not resolved_data:
        return 0
    if session_id is not None:
        targets = state_paths(resolved_data, session_id)
        if not targets:
            return 0
        if cwd is not None:
            fingerprints = _project_fingerprints(cwd)
            if not fingerprints:
                return 0
            state = read_json(targets["state"])
            receipt = read_json(targets["receipt"])
            matched = any(
                isinstance(entry, dict) and entry.get("projectFingerprint") in fingerprints
                for entry in (state, receipt)
            )
            if not matched:
                return 0
        removed_state = remove_state_path(targets["state"])
        removed_receipt = remove_state_path(targets["receipt"])
        return 1 if (removed_state or removed_receipt) else 0

    effective_cwd = cwd if cwd is not None else os.getcwd()
    fingerprints = _project_fingerprints(effective_cwd)
    if not fingerprints:
        return 0
    try:
        root = Path(resolved_data).resolve() / "patpat-loop"
    except (OSError, RuntimeError, ValueError):
        return 0
    sessions_dir = root / "sessions"
    receipts_dir = root / "receipts"
    cleared_keys: set[str] = set()
    for folder_dir in (sessions_dir, receipts_dir):
        binding = _state_directory_binding(folder_dir)
        if binding is None:
            continue
        try:
            paths = tuple(folder_dir.iterdir())
        except OSError:
            continue
        if _state_directory_binding(folder_dir) != binding:
            continue
        for path in paths:
            if (
                STATE_FILENAME.fullmatch(path.name) is None
                or _state_directory_binding(folder_dir) != binding
            ):
                continue
            value = read_json(path)
            if not value or value.get("projectFingerprint") not in fingerprints:
                continue
            removed_state = remove_state_path(sessions_dir / path.name)
            removed_receipt = remove_state_path(receipts_dir / path.name)
            if removed_state or removed_receipt:
                cleared_keys.add(path.name)
    return len(cleared_keys)


def normalize_event(payload: dict[str, Any]) -> str:
    raw = payload.get("hook_event_name") or payload.get("hookEventName") or payload.get("event") or ""
    if not isinstance(raw, str):
        return ""
    aliases = {
        "sessionstart": "SessionStart",
        "sessionend": "SessionEnd",
        "userpromptsubmit": "UserPromptSubmit",
        "beforesubmitprompt": "UserPromptSubmit",
        "beforeSubmitPrompt": "UserPromptSubmit",
        "preinvocation": "PreInvocation",
    }
    return aliases.get(raw.replace("_", "").lower(), raw)


def extract_session_id(payload: dict[str, Any]) -> object:
    return (
        payload.get("session_id")
        or payload.get("sessionId")
        or payload.get("conversation_id")
        or payload.get("conversationId")
    )


def extract_cwd(payload: dict[str, Any]) -> object:
    cwd = payload.get("cwd") or payload.get("workspace_root")
    if isinstance(cwd, str) and cwd:
        return cwd
    for key in ("workspace_roots", "workspacePaths"):
        roots = payload.get(key)
        if isinstance(roots, list) and roots and isinstance(roots[0], str) and roots[0]:
            return roots[0]
    return None


def extract_prompt(payload: dict[str, Any]) -> object:
    prompt = (
        payload.get("prompt")
        or payload.get("prompt_text")
        or payload.get("user_prompt")
        or payload.get("lastUserInput")
    )
    if isinstance(prompt, str):
        return prompt
    message = payload.get("prompt")
    if isinstance(message, dict) and isinstance(message.get("text"), str):
        return message["text"]
    return None


def context_output(event: str, text: str) -> dict[str, Any]:
    return {
        "additional_context": text,
        "hookSpecificOutput": {"hookEventName": event, "additionalContext": text},
    }


def now_iso(now_ms: int) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat()


def state_value(
    fingerprint: str,
    session_binding: str,
    activation_id: str,
    now_ms: int,
    created_at: str | None,
    *,
    last_prompt_hash: str | None = None,
    last_initial_num_steps: int | None = None,
    consecutive_fix_turns: int | None = None,
    last_dirty_signature: str | None = None,
    repeat_file_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    timestamp = now_iso(now_ms)
    value: dict[str, Any] = {
        "schema": STATE_SCHEMA,
        "active": True,
        "createdAt": created_at or timestamp,
        "updatedAt": timestamp,
        "projectFingerprint": fingerprint,
        "sessionBinding": session_binding,
        "activationId": activation_id,
    }
    if last_prompt_hash is not None:
        value["lastPromptHash"] = last_prompt_hash
    if last_initial_num_steps is not None:
        value["lastInitialNumSteps"] = last_initial_num_steps
    if consecutive_fix_turns is not None and consecutive_fix_turns > 0:
        value["consecutiveFixTurns"] = consecutive_fix_turns
    if last_dirty_signature is not None:
        value["lastDirtySignature"] = last_dirty_signature
    if repeat_file_counts:
        value["repeatFileCounts"] = repeat_file_counts
    return value


def receipt_value(
    fingerprint: str, session_binding: str, activation_id: str, event: str, now_ms: int
) -> dict[str, Any]:
    return {
        "schema": STATE_SCHEMA,
        "event": event,
        "lastHookAt": now_iso(now_ms),
        "projectFingerprint": fingerprint,
        "sessionBinding": session_binding,
        "activationId": activation_id,
    }


def timestamp_ms(value: object) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        from datetime import datetime, timedelta

        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
            return None
        return parsed.timestamp() * 1000
    except (ValueError, OverflowError):
        return None


def state_pair_is_valid(
    state: dict[str, Any],
    receipt: dict[str, Any],
    fingerprint: str,
    session_binding: str,
    now_ms: int,
    ttl_ms: int,
) -> bool:
    state_keys = {"schema", "active", "createdAt", "updatedAt", "projectFingerprint", "sessionBinding", "activationId"}
    optional_state_keys = {
        "lastPromptHash",
        "lastInitialNumSteps",
        "consecutiveFixTurns",
        "lastDirtySignature",
        "repeatFileCounts",
    }
    receipt_keys = {"schema", "event", "lastHookAt", "projectFingerprint", "sessionBinding", "activationId"}
    state_key_set = set(state)
    if (
        not state_keys.issubset(state_key_set)
        or not state_key_set.issubset(state_keys | optional_state_keys)
        or set(receipt) != receipt_keys
    ):
        return False
    if "lastPromptHash" in state:
        prompt_hash = state.get("lastPromptHash")
        if not isinstance(prompt_hash, str) or not ACTIVATION_ID.fullmatch(prompt_hash):
            return False
    if "lastDirtySignature" in state:
        dirty_sig = state.get("lastDirtySignature")
        if not isinstance(dirty_sig, str) or not ACTIVATION_ID.fullmatch(dirty_sig):
            return False
    if "lastInitialNumSteps" in state:
        init_steps = state.get("lastInitialNumSteps")
        if not isinstance(init_steps, int) or isinstance(init_steps, bool) or init_steps < 0:
            return False
    if "consecutiveFixTurns" in state:
        fix_turns = state.get("consecutiveFixTurns")
        if not isinstance(fix_turns, int) or isinstance(fix_turns, bool) or fix_turns < 0:
            return False
    if "repeatFileCounts" in state:
        repeat_counts = state.get("repeatFileCounts")
        if not isinstance(repeat_counts, dict) or len(repeat_counts) > MAX_REPEAT_FILE_ENTRIES:
            return False
        for path_key, count_val in repeat_counts.items():
            if (
                not isinstance(path_key, str)
                or not path_key
                or len(path_key) > MAX_REPEAT_FILE_KEY_LENGTH
                or "\0" in path_key
                or not isinstance(count_val, int)
                or isinstance(count_val, bool)
                or count_val < 1
                or count_val > MAX_REPEAT_FILE_COUNT
            ):
                return False
    activation_id = state.get("activationId")
    updated_ms = timestamp_ms(state.get("updatedAt"))
    created_ms = timestamp_ms(state.get("createdAt"))
    receipt_ms = timestamp_ms(receipt.get("lastHookAt"))
    return bool(
        state.get("schema") == STATE_SCHEMA
        and receipt.get("schema") == STATE_SCHEMA
        and state.get("active") is True
        and state.get("projectFingerprint") == fingerprint
        and receipt.get("projectFingerprint") == fingerprint
        and state.get("sessionBinding") == session_binding
        and receipt.get("sessionBinding") == session_binding
        and isinstance(activation_id, str)
        and ACTIVATION_ID.fullmatch(activation_id)
        and receipt.get("activationId") == activation_id
        and receipt.get("event") in {"UserPromptSubmit", "SessionStart", "SessionEnd"}
        and updated_ms is not None
        and created_ms is not None
        and receipt_ms is not None
        and created_ms <= updated_ms == receipt_ms <= now_ms + MAX_BACKWARD_CLOCK_SKEW_MS
        and now_ms - updated_ms <= ttl_ms
    )


def collect_expired(plugin_data: str, now_ms: int, ttl_ms: int) -> None:
    root = Path(plugin_data) / "patpat-loop"
    for folder in ("sessions", "receipts"):
        directory = root / folder
        binding = _state_directory_binding(directory)
        if binding is None:
            continue
        try:
            paths = tuple(directory.iterdir())
        except OSError:
            continue
        if _state_directory_binding(directory) != binding:
            continue
        for path in paths:
            if (
                STATE_FILENAME.fullmatch(path.name) is None
                or _state_directory_binding(directory) != binding
            ):
                continue
            value = read_json(path)
            parsed = timestamp_ms(
                (value or {}).get("updatedAt") or (value or {}).get("lastHookAt")
            )
            if (
                not value
                or value.get("schema") != STATE_SCHEMA
                or parsed is None
                or parsed > now_ms + MAX_BACKWARD_CLOCK_SKEW_MS
                or now_ms - parsed > ttl_ms
            ):
                remove_state_path(path)


def read_active_state(
    plugin_data: str,
    session_id: object,
    cwd: object,
    now_ms: int,
    ttl_ms: int,
) -> dict[str, Any] | None:
    targets = state_paths(plugin_data, session_id)
    fingerprint = project_fingerprint(cwd)
    binding = session_key(session_id)
    if not targets or not fingerprint or not binding:
        return None
    state = read_json(targets["state"])
    receipt = read_json(targets["receipt"])
    if not state or not receipt or not state_pair_is_valid(
        state, receipt, fingerprint, binding, now_ms, ttl_ms
    ):
        remove_state_path(targets["state"])
        remove_state_path(targets["receipt"])
        return None
    return state


def _monotonic_now_ms(current: dict[str, Any] | None, now_ms: int) -> int:
    if not current:
        return now_ms
    prev_ms = timestamp_ms(current.get("updatedAt"))
    if prev_ms is not None and prev_ms > now_ms:
        return round(prev_ms)
    return now_ms


def persist(targets: dict[str, Path], state: dict[str, Any], receipt: dict[str, Any]) -> None:
    atomic_write(targets["state"], state)
    atomic_write(targets["receipt"], receipt)


def _refresh_state(
    targets: dict[str, Path],
    fingerprint: str,
    binding: str,
    activation_id: str,
    effective_ms: int,
    event: str,
    created_at: str | None,
    *,
    last_prompt_hash: str | None = None,
    last_initial_num_steps: int | None = None,
    consecutive_fix_turns: int | None = None,
    last_dirty_signature: str | None = None,
    repeat_file_counts: dict[str, int] | None = None,
) -> None:
    persist(
        targets,
        state_value(
            fingerprint,
            binding,
            activation_id,
            effective_ms,
            created_at,
            last_prompt_hash=last_prompt_hash,
            last_initial_num_steps=last_initial_num_steps,
            consecutive_fix_turns=consecutive_fix_turns,
            last_dirty_signature=last_dirty_signature,
            repeat_file_counts=repeat_file_counts,
        ),
        receipt_value(fingerprint, binding, activation_id, event, effective_ms),
    )


def _current_fix_turns(current: dict[str, Any] | None) -> int:
    if not current:
        return 0
    raw = current.get("consecutiveFixTurns")
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0 else 0


def _current_dirty_signature(current: dict[str, Any] | None) -> str | None:
    if not current:
        return None
    raw = current.get("lastDirtySignature")
    return raw if isinstance(raw, str) and ACTIVATION_ID.fullmatch(raw) else None


def _current_repeat_file_counts(current: dict[str, Any] | None) -> dict[str, int]:
    if not current:
        return {}
    raw = current.get("repeatFileCounts")
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, int] = {}
    for k, v in raw.items():
        if isinstance(k, str) and k and len(k) <= MAX_REPEAT_FILE_KEY_LENGTH and "\0" not in k:
            if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= MAX_REPEAT_FILE_COUNT:
                cleaned[k] = v
    return cleaned


def _next_repeat_file_counts(
    current: dict[str, Any] | None,
    changed_files: tuple[str, ...],
    dirty_sig: str | None,
) -> dict[str, int]:
    counts = _current_repeat_file_counts(current)
    if dirty_sig is None or not changed_files:
        return counts
    prev_sig = current.get("lastDirtySignature") if current else None
    if isinstance(prev_sig, str) and prev_sig == dirty_sig:
        return counts
    for path in dict.fromkeys(changed_files):
        key = path[:MAX_REPEAT_FILE_KEY_LENGTH]
        if key and "\0" not in key:
            counts[key] = min(counts.get(key, 0) + 1, MAX_REPEAT_FILE_COUNT)
    if len(counts) > MAX_REPEAT_FILE_ENTRIES:
        top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:MAX_REPEAT_FILE_ENTRIES]
        counts = dict(top)
    return counts


def _parse_porcelain_paths(porcelain: str) -> tuple[str, ...]:
    """Extract normalized changed file paths from `git status --porcelain` output."""
    paths: list[str] = []
    for raw_line in porcelain.splitlines():
        if len(raw_line) < 4:
            continue
        entry = raw_line[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        if len(entry) >= 2 and entry[0] == '"' and entry[-1] == '"':
            entry = entry[1:-1]
        if entry:
            paths.append(entry.replace("\\", "/"))
    return tuple(paths)


def classify_workspace_signals(
    changed_files: tuple[str, ...],
    changed_lines: int = 0,
    repeat_file_counts: Mapping[str, int] | None = None,
    consecutive_fix_turns: int = 0,
) -> tuple[str, ...]:
    """Derive language-agnostic workspace signals from dirty git file paths, diff size, and churn."""
    signals: list[str] = []
    ui_files = tuple(path for path in changed_files if Path(path).suffix.lower() in UI_FILE_EXTENSIONS)
    if ui_files:
        signals.append("ui")
        if len(ui_files) >= UI_CRAFT_FILES_THRESHOLD or changed_lines >= UI_CRAFT_LINES_THRESHOLD:
            signals.append("craft")
    if (
        len(changed_files) >= MULTI_FILE_REVIEW_THRESHOLD
        or changed_lines >= DIFF_LINES_REVIEW_THRESHOLD
        or any(SENSITIVE_REVIEW_PATH.search(path) for path in changed_files)
    ):
        signals.append("review")
    has_repeat_churn = bool(
        repeat_file_counts and any(count >= REPEAT_FILE_LEARN_THRESHOLD for count in repeat_file_counts.values())
    )
    if has_repeat_churn or consecutive_fix_turns >= REPEAT_FILE_LEARN_THRESHOLD:
        signals.append("learn")
    return tuple(signals)


def _merge_signals(*groups: tuple[str, ...]) -> tuple[str, ...]:
    merged: list[str] = []
    for group in groups:
        for name in group:
            if name not in merged:
                merged.append(name)
    return tuple(merged)


def _count_numstat_changed_lines(numstat_text: str) -> int:
    total = 0
    for line in numstat_text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) < 2:
            continue
        added, deleted = parts[0].strip(), parts[1].strip()
        if added.isdigit():
            total += int(added)
        if deleted.isdigit():
            total += int(deleted)
    return total


def _hash_dirty_files(root: Path, changed_files: tuple[str, ...], max_files: int = 32, max_bytes: int = 262_144) -> str:
    hasher = hashlib.sha256()
    for rel in changed_files[:max_files]:
        hasher.update(rel.encode("utf-8", errors="replace"))
        hasher.update(b"\0")
        target = root / rel
        try:
            if target.is_file() and not target.is_symlink():
                with target.open("rb") as fh:
                    hasher.update(fh.read(max_bytes))
            else:
                hasher.update(b"<non-file>")
        except OSError:
            hasher.update(b"<unreadable>")
        hasher.update(b"\0")
    return hasher.hexdigest()


def _inspect_workspace_dirty_state(cwd: object) -> tuple[str | None, tuple[str, ...], int]:
    """Return (dirty_signature, changed_files, changed_lines) from git status/numstat, or (None, (), 0)."""
    if not isinstance(cwd, str) or not cwd:
        return None, (), 0
    root = Path(cwd)
    if not (root / ".git").exists():
        return None, (), 0
    try:
        status_proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "status", "--porcelain"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=0.3,
        )
    except (subprocess.SubprocessError, OSError):
        return None, (), 0
    if status_proc.returncode != 0:
        return None, (), 0
    if not status_proc.stdout.strip():
        return None, (), 0
    porcelain = status_proc.stdout.rstrip("\r\n")
    changed_files = _parse_porcelain_paths(porcelain)
    try:
        diff_proc = subprocess.run(
            ["git", "diff", "--numstat", "HEAD"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=0.3,
        )
        numstat_text = diff_proc.stdout if diff_proc.returncode == 0 else ""
    except (subprocess.SubprocessError, OSError):
        numstat_text = ""
    changed_lines = _count_numstat_changed_lines(numstat_text)
    content_sig = _hash_dirty_files(root, changed_files)
    return hash_value(f"{porcelain}\n--\n{numstat_text}\n--\n{content_sig}"), changed_files, changed_lines


def _workspace_branch(cwd: object) -> str | None:
    if not isinstance(cwd, str) or not cwd:
        return None
    root = Path(cwd)
    if not (root / ".git").exists():
        return None
    for cmd in (["git", "symbolic-ref", "--short", "HEAD"], ["git", "rev-parse", "--short", "HEAD"]):
        try:
            proc = subprocess.run(
                cmd,
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=0.2,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()[:40]
        except (subprocess.SubprocessError, OSError):
            return None
    return None


def _compose_compaction_context(
    cwd: object,
    changed_files: tuple[str, ...] | None = None,
    changed_lines: int | None = None,
) -> str:
    """Return STICKY_CONTEXT plus a compact live Git working-memory anchor when space permits."""
    branch = _workspace_branch(cwd)
    if not branch:
        return STICKY_CONTEXT
    if changed_files is None or changed_lines is None:
        _, changed_files, changed_lines = _inspect_workspace_dirty_state(cwd)
    if changed_files:
        preview = ", ".join(Path(p).name for p in changed_files[:3])
        if len(changed_files) > 3:
            preview = f"{preview}, +{len(changed_files) - 3}"
        lines_part = f", {changed_lines}L" if changed_lines > 0 else ""
        anchor = f"Anchor: branch={branch}, dirty={len(changed_files)} ({preview}{lines_part})."
    else:
        anchor = f"Anchor: branch={branch}, clean."
    budget = MAX_CONTEXT_CHARS - len(STICKY_CONTEXT) - 1
    if budget < 24:
        return STICKY_CONTEXT
    if len(anchor) > budget:
        anchor = f"{anchor[: budget - 3].rstrip()}..."
    return f"{STICKY_CONTEXT} {anchor}"


def _workspace_dirty_signature(cwd: object) -> str | None:
    """Return a content-sensitive hash of uncommitted git dirty-tree state, or None when clean/non-git."""
    dirty_sig, _, _ = _inspect_workspace_dirty_state(cwd)
    return dirty_sig


def _next_fix_turns(
    current: dict[str, Any] | None,
    signals: tuple[str, ...],
    dirty_sig: str | None = None,
) -> int:
    prev_sig = current.get("lastDirtySignature") if current else None
    if dirty_sig is not None and isinstance(prev_sig, str) and dirty_sig != prev_sig:
        return _current_fix_turns(current) + 1
    if "debug" in signals:
        return _current_fix_turns(current) + 1
    return 0


def handle_hook(payload: dict[str, Any], plugin_data: str | None = None, now_ms: int | None = None) -> dict[str, Any] | None:
    plugin_data = plugin_data if plugin_data is not None else resolve_plugin_data()
    now_ms = now_ms if now_ms is not None else int(__import__("time").time() * 1000)
    if not plugin_data:
        return None
    session_id = extract_session_id(payload)
    cwd = extract_cwd(payload)
    targets = state_paths(plugin_data, session_id)
    fingerprint = project_fingerprint(cwd)
    binding = session_key(session_id)
    if not targets or not fingerprint or not binding:
        return None
    plugin_data = str(targets["root"].parent)
    event = normalize_event(payload)
    ttl_ms = DEFAULT_TTL_MS
    if event == "SessionEnd":
        collect_expired(plugin_data, now_ms, ttl_ms)
        current = read_active_state(plugin_data, session_id, cwd, now_ms, ttl_ms)
        if current:
            _refresh_state(
                targets,
                fingerprint,
                binding,
                str(current["activationId"]),
                _monotonic_now_ms(current, now_ms),
                event,
                str(current.get("createdAt")),
                consecutive_fix_turns=_current_fix_turns(current),
                last_dirty_signature=_current_dirty_signature(current),
                repeat_file_counts=_current_repeat_file_counts(current),
            )
        return None
    if event == "SessionStart":
        if payload.get("source") not in {"resume", "compact"}:
            return None
        current = read_active_state(plugin_data, session_id, cwd, now_ms, ttl_ms)
        if not current:
            return None
        _refresh_state(
            targets,
            fingerprint,
            binding,
            str(current["activationId"]),
            _monotonic_now_ms(current, now_ms),
            event,
            str(current.get("createdAt")),
            consecutive_fix_turns=_current_fix_turns(current),
            last_dirty_signature=_current_dirty_signature(current),
            repeat_file_counts=_current_repeat_file_counts(current),
        )
        return context_output(event, _compose_compaction_context(cwd))
    if event == "PreInvocation":
        inv_num = payload.get("invocationNum")
        if isinstance(inv_num, int) and not isinstance(inv_num, bool) and inv_num > 0:
            return None
        persisted_event = "UserPromptSubmit"
    elif event == "UserPromptSubmit":
        persisted_event = event
    else:
        return None
    prompt_text = extract_prompt(payload)
    action = classify_prompt(prompt_text)
    if action == "disable":
        remove_state_path(targets["state"])
        remove_state_path(targets["receipt"])
        return None
    is_pre_invocation = event == "PreInvocation"
    prompt_hash = hash_value(prompt_text) if is_pre_invocation and isinstance(prompt_text, str) and prompt_text else None
    raw_steps = payload.get("initialNumSteps") if is_pre_invocation else None
    init_steps = raw_steps if isinstance(raw_steps, int) and not isinstance(raw_steps, bool) and raw_steps >= 0 else None
    turn_signals = classify_turn_signals(prompt_text)
    if action == "activate":
        if not ensure_state_directories(plugin_data):
            return None
        collect_expired(plugin_data, now_ms, ttl_ms)
        current = read_active_state(plugin_data, session_id, cwd, now_ms, ttl_ms)
        if is_pre_invocation and current:
            prev_steps = current.get("lastInitialNumSteps")
            compacted = isinstance(init_steps, int) and isinstance(prev_steps, int) and init_steps < prev_steps
            if prompt_hash is not None and current.get("lastPromptHash") == prompt_hash:
                if compacted:
                    _refresh_state(
                        targets,
                        fingerprint,
                        binding,
                        str(current["activationId"]),
                        _monotonic_now_ms(current, now_ms),
                        persisted_event,
                        str(current.get("createdAt")),
                        last_prompt_hash=prompt_hash,
                        last_initial_num_steps=init_steps,
                        consecutive_fix_turns=_current_fix_turns(current),
                        last_dirty_signature=_current_dirty_signature(current),
                        repeat_file_counts=_current_repeat_file_counts(current),
                    )
                    return context_output(event, _compose_compaction_context(cwd))
                if isinstance(init_steps, int) and (not isinstance(prev_steps, int) or init_steps > prev_steps):
                    _refresh_state(
                        targets,
                        fingerprint,
                        binding,
                        str(current["activationId"]),
                        _monotonic_now_ms(current, now_ms),
                        persisted_event,
                        str(current.get("createdAt")),
                        last_prompt_hash=prompt_hash,
                        last_initial_num_steps=init_steps,
                        consecutive_fix_turns=_current_fix_turns(current),
                        last_dirty_signature=_current_dirty_signature(current),
                        repeat_file_counts=_current_repeat_file_counts(current),
                    )
                return None
        init_fix_turns = 1 if "debug" in turn_signals else 0
        dirty_sig = _workspace_dirty_signature(cwd)
        preserved_repeat_counts = _current_repeat_file_counts(current) if current else {}
        _refresh_state(
            targets,
            fingerprint,
            binding,
            secrets.token_hex(32),
            _monotonic_now_ms(current, now_ms),
            persisted_event,
            None if not current else str(current.get("createdAt")),
            last_prompt_hash=prompt_hash,
            last_initial_num_steps=init_steps,
            consecutive_fix_turns=init_fix_turns,
            last_dirty_signature=dirty_sig,
            repeat_file_counts=preserved_repeat_counts,
        )
        return context_output(
            event,
            "Patpat sticky receipt: trusted session hook persisted /patpat. "
            "The skill supplies activation-turn behavior. After proof, keep local reversible work light without delivery intent; default commit-and-PR only when delivery intent exists. "
            "A higher-priority repository rule or opt-out still blocks delivery. Merge requires explicit land or merge language.",
        )
    current = read_active_state(plugin_data, session_id, cwd, now_ms, ttl_ms)
    if not current:
        return None
    if is_pre_invocation:
        prev_steps = current.get("lastInitialNumSteps")
        compacted = isinstance(init_steps, int) and isinstance(prev_steps, int) and init_steps < prev_steps
        same_prompt = prompt_hash is not None and current.get("lastPromptHash") == prompt_hash
        empty_prompt = not isinstance(prompt_text, str) or not prompt_text.strip()
        if not compacted and (same_prompt or empty_prompt):
            if isinstance(init_steps, int) and (not isinstance(prev_steps, int) or init_steps > prev_steps):
                _refresh_state(
                    targets,
                    fingerprint,
                    binding,
                    str(current["activationId"]),
                    _monotonic_now_ms(current, now_ms),
                    persisted_event,
                    str(current.get("createdAt")),
                    last_prompt_hash=current.get("lastPromptHash") if empty_prompt else prompt_hash,
                    last_initial_num_steps=init_steps,
                    consecutive_fix_turns=_current_fix_turns(current),
                    last_dirty_signature=_current_dirty_signature(current),
                    repeat_file_counts=_current_repeat_file_counts(current),
                )
            return None
        if empty_prompt:
            # Post-compaction recovery on an empty wakeup: preserve lastPromptHash and skip churn updates.
            _refresh_state(
                targets,
                fingerprint,
                binding,
                str(current["activationId"]),
                _monotonic_now_ms(current, now_ms),
                persisted_event,
                str(current.get("createdAt")),
                last_prompt_hash=current.get("lastPromptHash"),
                last_initial_num_steps=init_steps,
                consecutive_fix_turns=_current_fix_turns(current),
                last_dirty_signature=_current_dirty_signature(current),
                repeat_file_counts=_current_repeat_file_counts(current),
            )
            return context_output(event, _compose_compaction_context(cwd))
        dirty_sig, changed_files, changed_lines = _inspect_workspace_dirty_state(cwd)
        next_fix_turns = (
            _current_fix_turns(current)
            if same_prompt
            else _next_fix_turns(current, turn_signals, dirty_sig)
        )
        next_repeat_counts = (
            _current_repeat_file_counts(current)
            if same_prompt
            else _next_repeat_file_counts(current, changed_files, dirty_sig)
        )
        merged_signals = _merge_signals(
            turn_signals,
            classify_workspace_signals(
                changed_files,
                changed_lines,
                repeat_file_counts=next_repeat_counts,
                consecutive_fix_turns=next_fix_turns,
            ),
        )
        _refresh_state(
            targets,
            fingerprint,
            binding,
            str(current["activationId"]),
            _monotonic_now_ms(current, now_ms),
            persisted_event,
            str(current.get("createdAt")),
            last_prompt_hash=prompt_hash,
            last_initial_num_steps=init_steps,
            consecutive_fix_turns=next_fix_turns,
            last_dirty_signature=dirty_sig,
            repeat_file_counts=next_repeat_counts,
        )
        if compacted:
            return context_output(event, _compose_compaction_context(cwd, changed_files, changed_lines))
        return context_output(event, compose_sticky_context(STICKY_CONTEXT_COMPACT, merged_signals, next_fix_turns))
    dirty_sig, changed_files, changed_lines = _inspect_workspace_dirty_state(cwd)
    next_fix_turns = _next_fix_turns(current, turn_signals, dirty_sig)
    next_repeat_counts = _next_repeat_file_counts(current, changed_files, dirty_sig)
    merged_signals = _merge_signals(
        turn_signals,
        classify_workspace_signals(
            changed_files,
            changed_lines,
            repeat_file_counts=next_repeat_counts,
            consecutive_fix_turns=next_fix_turns,
        ),
    )
    _refresh_state(
        targets,
        fingerprint,
        binding,
        str(current["activationId"]),
        _monotonic_now_ms(current, now_ms),
        persisted_event,
        str(current.get("createdAt")),
        consecutive_fix_turns=next_fix_turns,
        last_dirty_signature=dirty_sig,
        repeat_file_counts=next_repeat_counts,
    )
    return context_output(event, compose_sticky_context(STICKY_CONTEXT_COMPACT, merged_signals, next_fix_turns))


def run_self_test() -> None:
    test_suite = Path(__file__).resolve().parents[2] / "tests" / "test_patpat_loop_state.py"
    if test_suite.is_file():
        import importlib.util

        spec = importlib.util.spec_from_file_location("test_patpat_loop_state", test_suite)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load {test_suite}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.run_self_test(sys.modules.get(__name__))
        return

    # Standalone smoke check when staged without tests/
    assert classify_prompt("/patpat fix bug") == "activate"
    assert classify_prompt("/patpat off") == "disable"
    assert classify_prompt("Explain /patpat") == "inactive"
    assert len(STICKY_CONTEXT) <= 1200
    assert len(STICKY_CONTEXT_COMPACT) <= 500
    with tempfile.TemporaryDirectory(prefix="patpat-hook-smoke-") as directory:
        base = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "s1",
            "cwd": str(Path(directory) / "proj"),
        }
        assert "sticky receipt" in json.dumps(handle_hook({**base, "prompt": "/patpat run"}, plugin_data=directory, now_ms=1000))
        assert "Patpat Loop is active" in json.dumps(handle_hook({**base, "prompt": "next"}, plugin_data=directory, now_ms=2000))
        assert handle_hook({**base, "prompt": "/patpat off"}, plugin_data=directory, now_ms=3000) is None
    print("Patpat loop sticky-hook smoke self-test passed.")


def decode_payload(raw: bytes) -> dict[str, Any] | None:
    if not raw.strip() or len(raw) > MAX_STDIN_BYTES:
        return None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def format_antigravity_output(output: dict[str, Any] | None) -> dict[str, Any]:
    if not output:
        return {}
    text = output.get("additional_context")
    if not isinstance(text, str) or not text:
        return {}
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": text,
                }
            }
        ]
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear active sticky state for --session-id and/or --cwd (defaults to current working directory).",
    )
    parser.add_argument(
        "--session-id",
        default=None,
        help="Session or conversation ID to clear with --clear.",
    )
    parser.add_argument(
        "--cwd",
        default=None,
        help="Workspace directory to match when clearing sticky state with --clear.",
    )
    parser.add_argument(
        "--plugin-data",
        default=None,
        help="Override plugin data directory (defaults to PLUGIN_DATA/GROK_PLUGIN_DATA/CLAUDE_PLUGIN_DATA).",
    )
    parser.add_argument(
        "--format",
        choices=("generic", "antigravity"),
        default="generic",
        help="Output protocol: generic (additional_context/hookSpecificOutput) or antigravity (injectSteps).",
    )
    args = parser.parse_args(argv)
    if args.self_test:
        run_self_test()
        return 0
    if args.clear:
        resolved_data = args.plugin_data if args.plugin_data is not None else resolve_plugin_data()
        cleared = clear_sticky_state(
            plugin_data=args.plugin_data,
            session_id=args.session_id,
            cwd=args.cwd,
        )
        result: dict[str, Any] = {"cleared": cleared}
        if not isinstance(resolved_data, str) or not resolved_data:
            result["reason"] = "no_plugin_data_env"
        json.dump(result, sys.stdout)
        sys.stdout.write("\n")
        return 0
    antigravity_mode = args.format == "antigravity"
    payload = decode_payload(sys.stdin.buffer.read(MAX_STDIN_BYTES + 1))
    if payload is None:
        if antigravity_mode:
            sys.stdout.write("{}\n")
            return 0
        raise ValueError("hook stdin must contain a UTF-8 JSON object within the size limit")
    output = handle_hook(payload)
    if antigravity_mode:
        json.dump(format_antigravity_output(output), sys.stdout)
        sys.stdout.write("\n")
        return 0
    if output:
        json.dump(output, sys.stdout)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Patpat hook error: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
