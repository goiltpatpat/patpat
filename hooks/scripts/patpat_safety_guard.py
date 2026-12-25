#!/usr/bin/env python3
"""PreToolUse safety guard: 0%-FP irreversible deny + human-in-the-loop ask seatbelt."""

from __future__ import annotations

import argparse
import io
import json
import os
import posixpath
import re
import sys
from pathlib import Path
from typing import Any

if sys.version_info < (3, 11):
    sys.stderr.write("Patpat hook error: python3 or python 3.11+ is required on PATH.\n")
    raise SystemExit(127)

MAX_STDIN_BYTES = 256 * 1024
MAX_OVERSIZED_SCAN_BYTES = 2 * 1024 * 1024

BASH_TOOLS = {"bash", "shell", "terminal", "run_command", "exec"}
FILE_WRITE_TOOLS = {
    "write",
    "edit",
    "multiedit",
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write_to_file",
    "notebookedit",
}

# Enforces .out-of-scope/plugin-cache-self-edit.md on direct write tools & direct shell mutators only.
# Read-only scripting runtimes (python/node/etc.) are intentionally NOT sandboxed via AST heuristics.
PLUGIN_CACHE_PATH = re.compile(
    r"(?:^|/)(?:plugins/cache|\.claude/plugins/cache|\.cursor/plugins|\.gemini/config/plugins)(?:/|$)"
)
PATH_KEYS = ("file_path", "path", "Path", "target_file", "TargetFile", "AbsolutePath", "notebook_path")
OVERSIZED_TOOL_NAME = re.compile(r'"(?:tool_name|toolName)"\s*:\s*"([^"\r\n]{1,128})"')
OVERSIZED_AGY_TOOL_NAME = re.compile(r'"toolCall"\s*:\s*\{[^{}]{0,256}"name"\s*:\s*"([^"\r\n]{1,128})"')
OVERSIZED_PATH_FIELD = re.compile(r'"(?:' + "|".join(PATH_KEYS) + r')"\s*:\s*"([^"\r\n]{1,4096})"')

DIRECT_CACHE_MUTATORS = {
    "tee", "cp", "mv", "rm", "mkdir", "rmdir", "touch", "install", "ln",
    "chmod", "chown", "truncate", "dd", "tar", "unzip", "rsync", "patch",
}
WRAPPER_VALUE_FLAGS: dict[str, set[str]] = {
    "sudo": {"-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt", "-r", "--role", "-t", "--type", "-C", "--close-from", "-D", "--chdir", "-R", "--chroot", "-T", "--command-timeout", "-U", "--other-user"},
    "env": {"-u", "--unset", "-C", "--chdir"},
    "command": set(),
}
GIT_VALUE_FLAGS = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
GIT_PUSH_VALUE_FLAGS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
PROTECTED_BRANCHES = {"main", "master"}
ENV_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")

# Mirrors scripts/check_attribution.py::find_attribution (P1).
AGENT_NAMES = re.compile(
    r"\b(claude|anthropic|openai|chatgpt|codex|copilot|cursor ?agent|gemini|grok|devin|aider|windsurf)\b",
    re.IGNORECASE,
)
AGENT_EMAILS = {"noreply@anthropic.com", "cursoragent@cursor.com"}
CO_AUTHOR = re.compile(
    r"""(?im)(?:^|['"`])[\t ]*co-authored-by:\s*(?P<name>[^<\n'"`]*?)\s*(?:<(?P<email>[^>\n'"`]*)>)?[\t ]*(?:['"`]|$)"""
)
GENERATED = re.compile(
    r"""(?im)(?:^|['"`])[>*_~\t -]*(?:🤖[ \t]*)?generated (?:with|by)\b(?P<rest>[^\n'"`]*)"""
)
STRIP_CHARS = " \t'\"`"
RE_P1_POLICY = re.compile(r"co-authored-by|no\s+ai[- ]agent\s+attribution|check_attribution", re.IGNORECASE)
CATASTROPHIC_RM_TARGETS = {"/", "/*", "~", "~/*", "$home", "${home}", ".", "./", ".git", "./.git"}

MappingLike = dict[str, Any]


def _normalize_path(raw_path: str) -> str:
    cleaned = raw_path.strip().replace("\\", "/")
    if not cleaned:
        return ""
    return posixpath.normpath(cleaned).lower()


def is_plugin_cache_path(raw_path: str) -> bool:
    normalized = _normalize_path(raw_path)
    return bool(normalized and PLUGIN_CACHE_PATH.search(normalized))


def _normalize_command_text(command: str) -> str:
    return command.replace("\\r\\n", "\n").replace("\\n", "\n")


def find_attribution(text: str) -> list[str]:
    """Return forbidden AI-agent attribution hits; human co-authors pass."""
    normalized = _normalize_command_text(text)
    hits: list[str] = []
    seen: set[str] = set()
    for match in CO_AUTHOR.finditer(normalized):
        name = match.group("name") or ""
        email = (match.group("email") or "").strip().lower()
        if AGENT_NAMES.search(name) or email in AGENT_EMAILS:
            snippet = match.group(0).strip(STRIP_CHARS)
            hit = f"agent Co-Authored-By trailer: {snippet}"
            if hit not in seen:
                seen.add(hit)
                hits.append(hit)
    for match in GENERATED.finditer(normalized):
        rest = match.group("rest") or ""
        raw = match.group(0)
        if AGENT_NAMES.search(rest) or "🤖" in raw:
            snippet = raw.strip(STRIP_CHARS)
            hit = f"'Generated with' footer: {snippet}"
            if hit not in seen:
                seen.add(hit)
                hits.append(hit)
    return hits


def _repo_enforces_p1(cwd: str | None) -> bool:
    """Enforce P1 when cwd is unknown or the target repo declares an attribution policy."""
    if not cwd:
        return True
    root = Path(cwd)
    if not root.is_dir():
        return True
    if (root / "scripts" / "check_attribution.py").is_file():
        return True
    for name in ("AGENTS.md", "CLAUDE.md"):
        candidate = root / name
        if candidate.is_file():
            try:
                if RE_P1_POLICY.search(candidate.read_text(encoding="utf-8", errors="ignore")[:32768]):
                    return True
            except OSError:
                continue
    return False


def _split_shell_commands(command: str) -> list[list[str]]:
    segments: list[list[str]] = []
    current: list[str] = []
    buf: list[str] = []
    in_single = in_double = escaped = False

    def flush_tok() -> None:
        if buf:
            current.append("".join(buf))
            buf.clear()

    def flush_seg() -> None:
        flush_tok()
        if current:
            segments.append(list(current))
            current.clear()

    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if in_single:
            if ch == "'":
                in_single = False
            else:
                buf.append(ch)
            i += 1
            continue
        if in_double:
            if ch == "\\" and i + 1 < n and command[i + 1] in ('"', "\\", "$", "`", "\n"):
                escaped = True
            elif ch == '"':
                in_double = False
            else:
                buf.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n and command[i + 1] in (" ", "\t", "\n", ";", "&", "|", "<", ">", "(", ")", '"', "'", "\\"):
            escaped = True
            i += 1
            continue
        if ch == "'":
            in_single = True
            i += 1
            continue
        if ch == '"':
            in_double = True
            i += 1
            continue
        if ch == "&" and i + 1 < n and command[i + 1] == ">":
            flush_tok()
            if i + 2 < n and command[i + 2] == ">":
                current.append("&>>")
                i += 3
            else:
                current.append("&>")
                i += 2
            continue
        if ch in (";", "\n", "|", "&", "(", ")"):
            flush_seg()
            i += 2 if ch in ("|", "&") and i + 1 < n and command[i + 1] == ch else 1
            continue
        if ch in ("<", ">"):
            flush_tok()
            if i + 1 < n and ((ch == "<" and command[i + 1] == "<") or (ch == ">" and command[i + 1] in (">", "|"))):
                current.append(ch + command[i + 1])
                i += 2
            else:
                current.append(ch)
                i += 1
            continue
        if ch.isspace():
            flush_tok()
            i += 1
            continue
        buf.append(ch)
        i += 1
    flush_seg()
    return segments


def _unwrap_command(tokens: list[str]) -> list[str]:
    idx = 0
    while idx < len(tokens):
        if ENV_ASSIGNMENT.match(tokens[idx]):
            idx += 1
            continue
        base = posixpath.basename(tokens[idx].replace("\\", "/")).lower()
        if base in WRAPPER_VALUE_FLAGS:
            vflags = WRAPPER_VALUE_FLAGS[base]
            idx += 1
            while idx < len(tokens):
                arg = tokens[idx]
                if arg == "--":
                    idx += 1
                    break
                if arg.startswith("-"):
                    idx += 2 if arg in vflags and idx + 1 < len(tokens) else 1
                    continue
                break
            continue
        break
    return tokens[idx:]


def _exe(token: str) -> str:
    base = posixpath.basename(token.replace("\\", "/")).lower()
    for ext in (".exe", ".cmd", ".bat"):
        if base.endswith(ext):
            base = base[: -len(ext)]
    return base


def _git_subcommand(argv: list[str]) -> tuple[str | None, int]:
    idx = 1
    while idx < len(argv) and argv[idx].startswith("-"):
        idx += 2 if argv[idx] in GIT_VALUE_FLAGS else 1
    return (argv[idx].lower(), idx) if idx < len(argv) else (None, idx)


def _check_git_push(argv: list[str]) -> str | None:
    subcmd, idx = _git_subcommand(argv)
    if subcmd != "push":
        return None
    push_args = argv[idx + 1 :]
    has_fwl = has_delete = after_dd = False
    positional: list[str] = []
    i = 0
    while i < len(push_args):
        arg = push_args[i]
        if not after_dd and arg == "--":
            after_dd = True
            i += 1
            continue
        if not after_dd and arg.startswith("-"):
            if arg in GIT_PUSH_VALUE_FLAGS:
                i += 2
                continue
            if arg in ("--force", "-f"):
                return "Blocked by Patpat safety guard: `git push --force` / `-f` is disabled."
            if arg.startswith("--force-with-lease"):
                has_fwl = True
            elif arg in ("--delete", "-d"):
                has_delete = True
            elif not arg.startswith("--"):
                flags = arg[1:]
                o_pos = flags.find("o")
                prefix = flags[: o_pos + 1] if o_pos != -1 else flags
                if "f" in prefix:
                    return f"Blocked by Patpat safety guard: force-push flag `{arg}` in `git push` is disabled."
                if "d" in prefix:
                    has_delete = True
                if o_pos != -1 and o_pos == len(flags) - 1:
                    i += 2
                    continue
            i += 1
            continue
        positional.append(arg)
        i += 1
    for ref in positional:
        if ref.startswith("+"):
            return f"Blocked by Patpat safety guard: force refspec `{ref}` in `git push` is disabled."
    for ref in positional[1:]:
        if ref.startswith(":") and ref[1:].removeprefix("refs/heads/").lower() in PROTECTED_BRANCHES:
            return f"Blocked by Patpat safety guard: deleting protected branch `{ref[1:]}` is disabled."
        if has_delete and ref.removeprefix("refs/heads/").lower() in PROTECTED_BRANCHES:
            return f"Blocked by Patpat safety guard: deleting protected branch `{ref}` is disabled."
    if has_fwl:
        if len(positional) < 2:
            return "Blocked by Patpat safety guard: `git push --force-with-lease` requires an explicit remote and non-protected branch refspec."
        for ref in positional[1:]:
            target = ref.split(":", 1)[-1].removeprefix("refs/heads/").lower()
            if target in PROTECTED_BRANCHES:
                return f"Blocked by Patpat safety guard: force-pushing to protected branch `{target}` is disabled."
    return None


def _check_git_clean(rest: list[str]) -> str | None:
    has_force = has_dry = False
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            break
        if a in ("-e", "--exclude"):
            i += 2
            continue
        if a.startswith("--exclude=") or (a.startswith("-e") and len(a) > 2):
            i += 1
            continue
        if a in ("--dry-run", "-n"):
            has_dry = True
        elif a in ("--force", "-f"):
            has_force = True
        elif a.startswith("-") and not a.startswith("--"):
            flags = a[1:]
            e_pos = flags.find("e")
            prefix = flags[:e_pos] if e_pos != -1 else flags
            if "n" in prefix:
                has_dry = True
            if "f" in prefix:
                has_force = True
            if e_pos != -1 and e_pos == len(flags) - 1:
                i += 2
                continue
        i += 1
    if has_force and not has_dry:
        return "Blocked by Patpat safety guard: `git clean -f` permanently deletes untracked files."
    return None


GIT_COMMIT_VALUE_FLAGS = {"-m", "-F", "-C", "-c", "-t", "--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author", "--date", "--cleanup", "--fixup", "--squash", "--pathspec-from-file", "--trailer"}
GIT_COMMIT_OPTIONAL_ATTACHED = ("-S", "-u")


def _check_git_commit_no_verify(rest: list[str]) -> str | None:
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            break
        if a == "--no-verify":
            return "Blocked by Patpat safety guard: `git commit --no-verify` bypasses repository pre-commit checks."
        if a in GIT_COMMIT_VALUE_FLAGS:
            i += 2
            continue
        if a.startswith("--") or any(a.startswith(p) for p in GIT_COMMIT_OPTIONAL_ATTACHED):
            i += 1
            continue
        if a.startswith("-") and len(a) > 1:
            flags = a[1:]
            # Stop scanning short bundle at first value-taking option (e.g. -m'fix null')
            for idx, ch in enumerate(flags):
                if ch in ("m", "F", "C", "c", "t", "S", "u"):
                    if ch in ("m", "F", "C", "c", "t") and idx == len(flags) - 1:
                        i += 1
                    break
                if ch == "n":
                    return f"Blocked by Patpat safety guard: `git commit {a}` (`--no-verify`) bypasses repository pre-commit checks."
        i += 1
    return None


def _check_segment_deny(tokens: list[str], cwd: str | None, raw_command: str = "") -> str | None:
    if not tokens:
        return None
    # Shell redirections writing directly into plugin cache.
    for idx, tok in enumerate(tokens):
        if tok in (">", ">>", ">|", "&>", "&>>") and idx + 1 < len(tokens):
            if is_plugin_cache_path(tokens[idx + 1]):
                return f"Blocked by Patpat safety guard: refusing to redirect output into installed plugin cache `{tokens[idx + 1]}`."
        elif tok.startswith((">>", ">|", "&>>", "&>", ">")):
            target = tok.lstrip("&>|")
            if target and is_plugin_cache_path(target):
                return f"Blocked by Patpat safety guard: refusing to redirect output into installed plugin cache `{target}`."

    argv = _unwrap_command(tokens)
    if not argv:
        return None
    exe = _exe(argv[0])

    # Direct file-mutating shell tools targeting plugin cache (never blocks python/node read scripts).
    if exe in DIRECT_CACHE_MUTATORS:
        for arg in argv[1:]:
            if not arg.startswith("-") and is_plugin_cache_path(arg):
                return f"Blocked by Patpat safety guard: refusing to modify installed plugin cache path via `{exe}` (.out-of-scope/plugin-cache-self-edit.md)."
    if exe == "sed" and any(a == "-i" or a.startswith("-i") or a.startswith("--in-place") for a in argv[1:]):
        for arg in argv[1:]:
            if not arg.startswith("-") and is_plugin_cache_path(arg):
                return "Blocked by Patpat safety guard: refusing in-place `sed -i` on installed plugin cache."

    if exe == "git":
        push_err = _check_git_push(argv)
        if push_err:
            return push_err
        subcmd, sub_idx = _git_subcommand(argv)
        rest = argv[sub_idx + 1 :]
        if subcmd == "reset" and "--hard" in rest:
            return "Blocked by Patpat safety guard: `git reset --hard` permanently discards uncommitted local work."
        if subcmd == "clean":
            clean_err = _check_git_clean(rest)
            if clean_err:
                return clean_err
        if subcmd == "commit":
            nv_err = _check_git_commit_no_verify(rest)
            if nv_err:
                return nv_err
            if _repo_enforces_p1(cwd):
                hits = find_attribution(raw_command or " ".join(rest))
                if hits:
                    return f"Blocked by Patpat safety guard (P1): forbidden AI attribution in git commit ({hits[0]})."

    if exe == "gh" and len(argv) >= 3 and argv[1].lower() == "pr":
        action = argv[2].lower()
        if action == "merge" and any(a == "--auto" or a.startswith("--auto=") for a in argv[3:]):
            return "Blocked by Patpat safety guard: `gh pr merge --auto` is prohibited (.out-of-scope/auto-merge-without-provider-head.md)."
        if action in ("create", "edit", "merge") and _repo_enforces_p1(cwd):
            hits = find_attribution(raw_command or " ".join(argv[3:]))
            if hits:
                return f"Blocked by Patpat safety guard (P1): forbidden AI attribution in `gh pr {action}` ({hits[0]})."

    return None


def _check_segment_ask(tokens: list[str]) -> str | None:
    """High-blast-radius commands that require explicit human confirmation rather than blind deny."""
    argv = _unwrap_command(tokens)
    if not argv:
        return None
    exe = _exe(argv[0])
    lower = [a.lower() for a in argv]

    if exe == "rm":
        has_rf = any(
            a in ("-rf", "-fr", "--recursive") or (a.startswith("-") and not a.startswith("--") and "r" in a[1:] and "f" in a[1:])
            for a in argv[1:]
        )
        if has_rf:
            for a in argv[1:]:
                if a.startswith("-"):
                    continue
                norm = a.strip().rstrip("/").lower() or "/"
                if norm in CATASTROPHIC_RM_TARGETS or a.strip().lower() in CATASTROPHIC_RM_TARGETS:
                    return f"Patpat safety guard: confirm catastrophic `rm -rf {a}` before running."

    if exe in ("npm", "pnpm", "yarn", "cargo") and len(lower) >= 2 and lower[1] == "publish":
        return f"Patpat safety guard: confirm package publish `{exe} publish` before running."
    if exe == "twine" and len(lower) >= 2 and lower[1] == "upload":
        return "Patpat safety guard: confirm package publish `twine upload` before running."
    if exe == "vercel" and "--prod" in lower:
        return "Patpat safety guard: confirm production deploy `vercel --prod` before running."
    if exe == "wrangler" and len(lower) >= 2 and lower[1] == "deploy":
        return "Patpat safety guard: confirm production deploy `wrangler deploy` before running."
    if exe == "kubectl" and len(lower) >= 2 and lower[1] == "delete":
        return "Patpat safety guard: confirm `kubectl delete` before running."
    return None


def evaluate_tool_use(payload: MappingLike) -> tuple[str, str | None]:
    """Return ('allow' | 'deny' | 'ask', reason)."""
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    raw_name = (
        payload.get("tool_name")
        or payload.get("toolName")
        or tool_call.get("name")
        or ""
    )
    tool_name = str(raw_name).strip().lower()
    tool_input = payload.get("tool_input") or payload.get("toolInput") or tool_call.get("args") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    cwd = payload.get("cwd") or (payload.get("workspacePaths")[0] if isinstance(payload.get("workspacePaths"), list) and payload.get("workspacePaths") else None)
    cwd_str = cwd if isinstance(cwd, str) and cwd else None

    if tool_name in FILE_WRITE_TOOLS:
        for key in PATH_KEYS:
            val = tool_input.get(key)
            if isinstance(val, str) and is_plugin_cache_path(val):
                return "deny", f"Blocked by Patpat safety guard: refusing to edit installed plugin cache path `{val}` (.out-of-scope/plugin-cache-self-edit.md)."
        return "allow", None

    if tool_name in BASH_TOOLS:
        command = tool_input.get("command") or tool_input.get("CommandLine") or tool_input.get("cmd") or ""
        if not isinstance(command, str) or not command.strip():
            return "allow", None
        segments = _split_shell_commands(command)
        ask_reason: str | None = None
        for seg in segments:
            deny_reason = _check_segment_deny(seg, cwd_str, command)
            if deny_reason:
                return "deny", deny_reason
            if ask_reason is None:
                ask_reason = _check_segment_ask(seg)
        if ask_reason:
            return "ask", ask_reason
    return "allow", None


def _handle_oversized(raw: bytes) -> tuple[str, str | None]:
    text = raw[:MAX_OVERSIZED_SCAN_BYTES].decode("utf-8", errors="ignore")
    m = OVERSIZED_TOOL_NAME.search(text) or OVERSIZED_AGY_TOOL_NAME.search(text)
    tool_name = (m.group(1).strip().lower() if m else "")
    if tool_name in FILE_WRITE_TOOLS:
        for pm in OVERSIZED_PATH_FIELD.finditer(text):
            if is_plugin_cache_path(pm.group(1)):
                return "deny", f"Blocked by Patpat safety guard: refusing to write installed plugin cache path `{pm.group(1)}`."
        return "allow", None
    return "allow", None


def _emit(decision: str, reason: str | None, fmt: str) -> int:
    if fmt == "antigravity":
        if decision == "deny":
            print(json.dumps({"decision": "deny", "reason": reason or "Blocked by Patpat safety guard."}))
        elif decision == "ask":
            print(json.dumps({"decision": "force_ask", "reason": reason or "Confirm high-blast-radius command."}))
        else:
            print("{}")
        return 0
    if decision == "deny":
        sys.stderr.write((reason or "Blocked by Patpat safety guard.") + "\n")
        return 2
    if decision == "ask":
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": reason or "Confirm high-blast-radius command.",
            }
        }))
        return 0
    return 0


def self_test() -> int:
    def check(payload: MappingLike, expected: str, substr: str = "") -> None:
        dec, reason = evaluate_tool_use(payload)
        if dec != expected:
            raise AssertionError(f"expected {expected!r}, got {dec!r} ({reason!r}) for {payload!r}")
        if substr and substr.lower() not in (reason or "").lower():
            raise AssertionError(f"expected {substr!r} in {reason!r}")

    # Hard denies
    check({"tool_name": "write_file", "tool_input": {"Path": "/home/u/.gemini/config/plugins/patpat/SKILL.md"}}, "deny", "plugin cache")
    check({"tool_name": "Bash", "tool_input": {"command": "rm -f ~/.claude/plugins/cache/patpat/x"}}, "deny", "plugin cache")
    check({"tool_name": "Bash", "tool_input": {"command": "echo hi > /home/u/.gemini/config/plugins/patpat/a"}}, "deny", "redirect")
    check({"tool_name": "Bash", "tool_input": {"command": "git push --force origin feat"}}, "deny", "force")
    check({"tool_name": "Bash", "tool_input": {"command": "git push --force-with-lease origin feat:main"}}, "deny", "protected")
    check({"tool_name": "Bash", "tool_input": {"command": "git reset --hard HEAD~1"}}, "deny", "reset --hard")
    check({"tool_name": "Bash", "tool_input": {"command": "git clean -fd"}}, "deny", "clean -f")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -n -m 'skip'"}}, "deny", "--no-verify")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -uno -m 'ok'"}}, "allow")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -m '-no-op'"}}, "allow")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -m'fix null bug'"}}, "allow")
    check({"tool_name": "Bash", "tool_input": {"command": "git clean -f -enode_modules"}}, "deny", "clean -f")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -F - <<'EOF'\nfix: y\n\nCo-Authored-By: Cursor Agent <cursoragent@cursor.com>\nEOF"}}, "deny", "P1")
    check({"tool_name": "Bash", "tool_input": {"command": "gh pr merge 12 --auto"}}, "deny", "--auto")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -m 'fix\n\nCo-Authored-By: Claude <noreply@anthropic.com>'"}}, "deny", "P1")

    # 0% FP: read-only python/heredoc inspecting transcripts or plugin paths MUST BE ALLOWED
    check({"tool_name": "run_command", "tool_input": {"CommandLine": "python3 -c \"import glob, urllib.request; print('/home/u/.gemini/config/plugins/patpat')\""}}, "allow")
    check({"tool_name": "run_command", "tool_input": {"CommandLine": "git clean -nd && git push --force-with-lease origin feat:feat"}}, "allow")
    check({"tool_name": "Bash", "tool_input": {"command": "git commit -m 'Co-Authored-By: Jane Doe <jane@example.com>'"}}, "allow")

    # Human-in-the-loop ask tier
    check({"tool_name": "run_command", "tool_input": {"CommandLine": "rm -rf .git"}}, "ask", "catastrophic")
    check({"tool_name": "Bash", "tool_input": {"command": "npm publish"}}, "ask", "publish")
    check({"tool_name": "Bash", "tool_input": {"command": "vercel --prod"}}, "ask", "production deploy")
    check({"tool_name": "Bash", "tool_input": {"command": "rm -rf /tmp/patpat-agy-dist"}}, "allow")

    # Antigravity format smoke
    buf = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = buf
        rc = _emit("ask", "confirm prod", "antigravity")
    finally:
        sys.stdout = old_stdout
    parsed = json.loads(buf.getvalue())
    if rc != 0 or parsed.get("decision") != "force_ask":
        raise AssertionError(f"unexpected antigravity ask output: {parsed!r}")

    print("patpat_safety_guard self-test: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("claude", "antigravity"), default="claude")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()

    raw = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
    if not raw or not raw.strip():
        return _emit("allow", None, args.format)
    if len(raw) > MAX_STDIN_BYTES:
        raw += sys.stdin.buffer.read(MAX_OVERSIZED_SCAN_BYTES - len(raw))
        dec, reason = _handle_oversized(raw)
        return _emit(dec, reason, args.format)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _emit("allow", None, args.format)
    if not isinstance(payload, dict):
        return _emit("allow", None, args.format)
    dec, reason = evaluate_tool_use(payload)
    return _emit(dec, reason, args.format)


if __name__ == "__main__":
    raise SystemExit(main())
