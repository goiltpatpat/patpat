#!/usr/bin/env python3
"""Tests for hooks/scripts/patpat_loop_state.py sticky session state and security invariants."""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HOOK_PATH = Path(__file__).resolve().parents[1] / "hooks" / "scripts" / "patpat_loop_state.py"


def load_hook_module():
    spec = importlib.util.spec_from_file_location("patpat_loop_state", HOOK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"missing hook script: {HOOK_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_self_test(hook: Any | None = None) -> None:
    m = hook if hook is not None else load_hook_module()

    affirmative = (
        "/patpat",
        "/patpat-loop fix this",
        "$patpat verify this",
        "$patpat-loop land this",
        "/patpat:patpat fix this",
        "/patpat:patpat-loop verify this",
        "Use patpat to inspect this repository",
        "Use /patpat:patpat to inspect this repository",
        "use /patpat-loop for this engineering task",
        "Hey, /patpat fix the auth bug",
        "Hi /patpat fix this",
        "Hello, $patpat verify the build",
        "Please /patpat fix the auth bug",
        "Please use patpat to debug X",
        "Hey, please use patpat to fix the auth bug",
        "Can you use patpat to inspect this repo?",
        "Could you please use /patpat-loop for this refactor?",
        "Ok, /patpat-loop ship this",
        "/patpat without editing, explain how auth works",
        # Universal language-agnostic explicit invocations
        "/patpat จัดตั้งทีมทำงานและแก้บั๊กนี้",
        "/patpat-loop ตรวจสอบโค้ดนี้",
        "/patpat 認証バグを修正して",
        "/patpat 修复超时问题",
        "$patpat 로그인 버그 수정",
        "/patpat أصلح خطأ المصادقة",
        # Canonical English lead-ins and non-English task-verb false-disable guards
        "Let's /patpat fix this",
        "Go ahead and /patpat fix this",
        "/patpat ปิดบั๊ก login นี้ที",
        "/patpat ปิด PR นี้ที",
        "/patpat ปิด issue #42",
        "/patpat ปิดโหมด debug",
        "/patpat fix the bug in patpat_loop_state.py that handles /patpat off.",
    )
    for prompt in affirmative:
        if m.classify_prompt(prompt) != "activate":
            raise AssertionError(f"affirmative activation was rejected: {prompt!r}")

    inactive = (
        "Do not activate /patpat for this task.",
        "Explain what /patpat does without enabling it.",
        "The docs say /patpat starts the loop.",
        "Example: /patpat fix the bug",
        "`/patpat fix the bug`",
        '"/patpat fix the bug" is an example.',
        "- /patpat fix the bug",
        "use patpat as an example",
        "/patpat do not activate this mode",
        "use patpat to not activate this mode",
        "use patpat for documentation without activation",
        "use $patpat-setup on this host",
        "/patpat:patpat-setup on this host",
        "/patpat:patpat-inspect how does routing work",
        "do not use patpat to modify this repository",
        "don't use patpat",
        "don't use patpat to fix this",
        "Please don't use patpat to modify this",
        "Hey, don't use /patpat here",
        "Hey, explain what /patpat does",
        "Explain how to disable /patpat",
        "Don't turn off patpat",
        '"disable /patpat"',
        "Leave patpat active",
        "Leave patpat on for this session",
        "Stop patpat from pushing to main",
        # Quoted/explanatory mentions in non-English text stay inactive
        "อธิบายว่า /patpat ทำงานยังไง",
        "อย่าใช้ /patpat แก้ไฟล์นี้",
        "ช่วยอธิบาย /patpat หน่อย",
        "ไม่ต้องปิด /patpat นะ",
        "อย่าปิด /patpat",
        "Don't run /patpat off",
        "Explain /patpat off",
        "Can you explain /patpat off",
        "Add a regression test for /patpat off.",
        "อธิบาย /patpat off",
        "Check `/patpat off` in docs",
    )
    for prompt in inactive:
        if m.classify_prompt(prompt) != "inactive":
            raise AssertionError(f"non-affirmative prompt activated Patpat: {prompt!r}")

    disable_prompts = (
        # Universal language-agnostic subcommands
        "/patpat off",
        "/patpat stop",
        "/patpat disable",
        "/patpat deactivate",
        "/patpat exit",
        "$patpat off",
        "/patpat-loop off",
        "/patpat:patpat off",
        "/patpat off สำหรับคำถามนี้",
        "/patpat stop ありがとう",
        "/patpat off 谢谢",
        "/patpat off 감사합니다",
        "/patpat disable شكرا",
        "Hey, /patpat off",
        # Canonical English explicit opt-out
        "disable /patpat",
        "disable /patpat:patpat",
        "stop using patpat",
        "stop patpat",
        "turn off patpat",
        "exit patpat",
        "disable /patpat for this question",
        "Please turn off patpat for now.",
        "Hey, stop using /patpat-loop and just explain X",
        "Can you exit patpat?",
        "opt out of patpat for now",
    )
    for prompt in disable_prompts:
        if m.classify_prompt(prompt) != "disable":
            raise AssertionError(f"disable command was not recognized: {prompt!r}")

    with tempfile.TemporaryDirectory(prefix="patpat-hook-") as directory:
        plugin_data = str(Path(directory) / "plugin-data")
        payload = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-1",
            "cwd": str(Path(directory) / "project"),
            "prompt": "/patpat reproduce this flake, then land the PR",
        }
        activated = m.handle_hook(payload, plugin_data=plugin_data, now_ms=1_000)
        if not activated or "sticky receipt" not in json.dumps(activated):
            raise AssertionError("activation did not persist a sticky receipt")
        targets = m.state_paths(plugin_data, payload["session_id"])
        if not targets:
            raise AssertionError("test session did not resolve state paths")
        state = m.read_json(targets["state"])
        receipt = m.read_json(targets["receipt"])
        if not state or not receipt or state.get("schema") != m.STATE_SCHEMA:
            raise AssertionError("activation did not persist schema-v2 state and receipt")
        if os.name != "nt" and stat.S_IMODE(targets["state"].stat().st_mode) != 0o600:
            raise AssertionError("state file mode is not restricted before publication")
        if state.get("activationId") != receipt.get("activationId"):
            raise AssertionError("activation receipt is not bound to state")
        continued = m.handle_hook(
            {**payload, "prompt": "continue with the current step"},
            plugin_data=plugin_data,
            now_ms=2_000,
        )
        if not continued or "Patpat Loop is active" not in json.dumps(continued):
            raise AssertionError("later turn did not keep sticky mode")
        required_sticky_context = (
            "Use the Patpat Loop skill for this turn",
            "follow the operating protocol",
            "Activation authorizes the loop, proof, and verification",
            "default commit/PR needs delivery intent",
            "Higher-priority repository rules or opt-out block delivery",
            'Merge requires explicit "land" or "merge"',
            "Do not deploy, force-push, or publish packages by implication",
            "Re-classify each new task",
            "major-bumps a direct runtime dependency, SDK, or service provider",
            "schema/migration, architecture, or cross-cutting work needs independent review before reporting",
            "A preview or staging deploy Patpat starts also needs",
            "Mirror the user's language",
        )
        required_compact_context = (
            "Patpat Loop is active this session",
            "follow operating protocol",
            "mirror the user's language",
            "Proof before edit",
            "commit/PR needs delivery intent",
            'merge needs explicit "land"/"merge"',
        )
        if len(m.STICKY_CONTEXT) > 1200:
            raise AssertionError("sticky context exceeds the 1200-character hook context limit")
        if "schema/migration" not in m.STICKY_CONTEXT_COMPACT:
            raise AssertionError("compact sticky context dropped schema/migration review gate")
        if len(m.STICKY_CONTEXT_COMPACT) > 500:
            raise AssertionError("compact sticky context exceeds the 500-character hook context limit")
        hook_output = continued.get("hookSpecificOutput")
        if not isinstance(hook_output, dict) or hook_output.get("hookEventName") != "UserPromptSubmit":
            raise AssertionError("sticky mode did not populate host-facing hook output")
        sticky_text = hook_output.get("additionalContext")
        if continued.get("additional_context") != sticky_text:
            raise AssertionError("host-facing and compatibility context diverged")
        if not isinstance(sticky_text, str) or any(
            requirement not in sticky_text for requirement in required_compact_context
        ):
            raise AssertionError("compact sticky mode dropped a core boundary or language-mirroring cue")

        # KV-cache prefix stability: repeated UserPromptSubmit follow-up turns must emit
        # byte-identical STICKY_CONTEXT_COMPACT, while SessionStart (resume|compact) must
        # emit byte-identical full STICKY_CONTEXT with all required safety boundaries.
        continued_again = m.handle_hook(
            {**payload, "prompt": "run the next verification step"},
            plugin_data=plugin_data,
            now_ms=2_500,
        )
        resumed = m.handle_hook(
            {
                "hook_event_name": "SessionStart",
                "source": "resume",
                "session_id": payload["session_id"],
                "cwd": payload["cwd"],
            },
            plugin_data=plugin_data,
            now_ms=2_750,
        )
        compacted = m.handle_hook(
            {
                "hook_event_name": "SessionStart",
                "source": "compact",
                "session_id": payload["session_id"],
                "cwd": payload["cwd"],
            },
            plugin_data=plugin_data,
            now_ms=2_850,
        )
        if not continued_again or not resumed or not compacted:
            raise AssertionError("sticky context failed to render on repeated turn, resume, or compact")
        if json.dumps(continued, sort_keys=True).encode("utf-8") != json.dumps(
            continued_again, sort_keys=True
        ).encode("utf-8"):
            raise AssertionError("sticky hook JSON output drifted across turns (KV-cache regression)")
        ctx_bytes_1 = continued["hookSpecificOutput"]["additionalContext"].encode("utf-8")
        ctx_bytes_2 = continued_again["hookSpecificOutput"]["additionalContext"].encode("utf-8")
        if not (ctx_bytes_1 == ctx_bytes_2 == m.STICKY_CONTEXT_COMPACT.encode("utf-8")):
            raise AssertionError("STICKY_CONTEXT_COMPACT bytes are not identical across UserPromptSubmit turns")
        resume_text = resumed["hookSpecificOutput"]["additionalContext"]
        compact_text_ss = compacted["hookSpecificOutput"]["additionalContext"]
        if not isinstance(resume_text, str) or any(
            requirement not in resume_text for requirement in required_sticky_context
        ):
            raise AssertionError("SessionStart full sticky context dropped a required safety boundary")
        if not (
            resume_text.encode("utf-8")
            == compact_text_ss.encode("utf-8")
            == m.STICKY_CONTEXT.encode("utf-8")
        ):
            raise AssertionError("STICKY_CONTEXT bytes are not identical across SessionStart resume/compact")

        setup = m.handle_hook(
            {**payload, "prompt": "use $patpat-setup on this host"},
            plugin_data=plugin_data,
            now_ms=3_000,
        )
        if setup is None:
            raise AssertionError("unrelated later prompt should still be sticky")
        disabled = m.handle_hook(
            {**payload, "prompt": "/patpat off"},
            plugin_data=plugin_data,
            now_ms=4_000,
        )
        if disabled is not None:
            raise AssertionError("disable must clear sticky context")
        if m.handle_hook({**payload, "prompt": "continue"}, plugin_data=plugin_data, now_ms=5_000) is not None:
            raise AssertionError("sticky mode survived disable")

        def activate(now_ms: int) -> dict[str, Path]:
            result = m.handle_hook(payload, plugin_data=plugin_data, now_ms=now_ms)
            if not result:
                raise AssertionError("test activation failed")
            resolved = m.state_paths(plugin_data, payload["session_id"])
            if not resolved:
                raise AssertionError("test state path resolution failed")
            return resolved

        forged = activate(10_000)
        m.remove_state_path(forged["receipt"])
        if m.handle_hook({**payload, "prompt": "continue"}, plugin_data=plugin_data, now_ms=11_000):
            raise AssertionError("state without an activation receipt was trusted")

        mismatches = (
            (20_000, "projectFingerprint", "0" * 64, "project"),
            (22_000, "sessionBinding", "0" * 64, "session"),
            (24_000, "activationId", "0" * 64, "activation"),
        )
        for activated_at, field, forged_value, label in mismatches:
            mismatched = activate(activated_at)
            mismatched_receipt = m.read_json(mismatched["receipt"])
            if not mismatched_receipt:
                raise AssertionError("test receipt was unreadable")
            mismatched_receipt[field] = forged_value
            m.atomic_write(mismatched["receipt"], mismatched_receipt)
            if m.handle_hook(
                {**payload, "prompt": "continue"},
                plugin_data=plugin_data,
                now_ms=activated_at + 1_000,
            ):
                raise AssertionError(f"{label}-mismatched activation receipt was trusted")

        legacy = activate(30_000)
        legacy_state = m.read_json(legacy["state"])
        legacy_receipt = m.read_json(legacy["receipt"])
        if not legacy_state or not legacy_receipt:
            raise AssertionError("legacy-state fixture was unreadable")
        legacy_state["schema"] = 1
        legacy_receipt["schema"] = 1
        m.atomic_write(legacy["state"], legacy_state)
        m.atomic_write(legacy["receipt"], legacy_receipt)
        if m.handle_hook({**payload, "prompt": "continue"}, plugin_data=plugin_data, now_ms=31_000):
            raise AssertionError("legacy sticky state survived the schema bump")

        oversized = activate(40_000)
        oversized["state"].write_bytes(b"x" * (m.MAX_STATE_BYTES + 1))
        if m.handle_hook({**payload, "prompt": "continue"}, plugin_data=plugin_data, now_ms=41_000):
            raise AssertionError("oversized state was trusted")

        linked = activate(50_000)
        external = Path(directory) / "external.json"
        external.write_text('{"protected": true}\n', encoding="utf-8")
        m.remove_state_path(linked["state"])
        linked["state"].symlink_to(external)
        if m.handle_hook({**payload, "prompt": "continue"}, plugin_data=plugin_data, now_ms=51_000):
            raise AssertionError("symlinked state was trusted")
        if external.read_text(encoding="utf-8") != '{"protected": true}\n':
            raise AssertionError("symlink rejection modified its target")

        unowned = targets["state"].parent / "unowned.json"
        unowned.write_text("{}\n", encoding="utf-8")
        m.handle_hook(
            {**payload, "session_id": "cleanup-owner-check", "prompt": "/patpat"},
            plugin_data=plugin_data,
            now_ms=52_000,
        )
        if unowned.read_text(encoding="utf-8") != "{}\n":
            raise AssertionError("expired-state cleanup removed a file outside its owned filename namespace")

        if os.name != "nt":
            protected_mode = Path(directory) / "chmod-race-target.json"
            protected_mode.write_text("protected\n", encoding="utf-8")
            protected_mode.chmod(0o644)
            original_replace = os.replace
            original_chmod = os.chmod

            def replace_then_redirect(
                source: str | os.PathLike[str], destination: str | os.PathLike[str]
            ) -> None:
                original_replace(source, destination)
                Path(destination).unlink()
                Path(destination).symlink_to(protected_mode)

            def reject_path_chmod(*args: Any, **kwargs: Any) -> None:
                raise AssertionError("atomic state publication must not chmod the destination path")

            os.replace = replace_then_redirect
            os.chmod = reject_path_chmod
            try:
                m.atomic_write(targets["state"], {"race": True})
            finally:
                os.replace = original_replace
                os.chmod = original_chmod
            if stat.S_IMODE(protected_mode.stat().st_mode) != 0o644:
                raise AssertionError("atomic state publication changed a redirected target's permissions")
            m.remove_state_path(targets["state"])

        def create_directory_redirect(link: Path, destination: Path) -> None:
            if os.name == "nt":
                import shutil
                import subprocess

                command = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
                if command is None:
                    raise AssertionError("Windows junction regression requires PowerShell")
                environment = os.environ.copy()
                environment["PATPAT_TEST_JUNCTION_LINK"] = str(link)
                environment["PATPAT_TEST_JUNCTION_TARGET"] = str(destination)
                result = subprocess.run(
                    [
                        command,
                        "-NoLogo",
                        "-NoProfile",
                        "-NonInteractive",
                        "-Command",
                        "$ErrorActionPreference = 'Stop'; New-Item -ItemType Junction -Path $env:PATPAT_TEST_JUNCTION_LINK -Target $env:PATPAT_TEST_JUNCTION_TARGET | Out-Null",
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    env=environment,
                )
                if result.returncode != 0:
                    raise AssertionError(f"Windows junction fixture could not be created: {result.stderr}")
            else:
                link.symlink_to(destination, target_is_directory=True)
            try:
                metadata = link.lstat()
            except OSError as error:
                raise AssertionError(f"directory redirect fixture is missing: {link}") from error
            if not m._is_link_or_reparse_point(metadata):
                raise AssertionError(f"directory redirect fixture was not recognized: {link}")

        for redirected_directory in ("patpat-loop", "sessions", "receipts"):
            with tempfile.TemporaryDirectory(prefix="patpat-hook-redirect-") as redirect_root:
                redirect_base = Path(redirect_root) / "plugin-data"
                redirect_base.mkdir()
                state_root = redirect_base / "patpat-loop"
                outside = Path(redirect_root) / "outside"
                outside.mkdir()
                redirect_session = f"redirect-{redirected_directory}"
                redirect_key = m.session_key(redirect_session)
                if not redirect_key:
                    raise AssertionError("redirect regression session id did not hash")

                if redirected_directory == "patpat-loop":
                    (outside / "sessions").mkdir()
                    (outside / "receipts").mkdir()
                    redirected_path = state_root
                    victim = outside / "sessions" / f"{redirect_key}.json"
                elif redirected_directory == "sessions":
                    state_root.mkdir()
                    (state_root / "receipts").mkdir()
                    redirected_path = state_root / "sessions"
                    victim = outside / f"{redirect_key}.json"
                else:
                    state_root.mkdir()
                    (state_root / "sessions").mkdir()
                    redirected_path = state_root / "receipts"
                    victim = outside / f"{redirect_key}.json"

                victim.write_text("{}\n", encoding="utf-8")
                create_directory_redirect(redirected_path, outside)
                m.collect_expired(str(redirect_base), 100_000, m.DEFAULT_TTL_MS)
                if victim.read_text(encoding="utf-8") != "{}\n":
                    raise AssertionError(f"cleanup followed redirected {redirected_directory} directory")
                redirect_result = m.handle_hook(
                    {
                        "hook_event_name": "UserPromptSubmit",
                        "session_id": redirect_session,
                        "cwd": str(redirect_root),
                        "prompt": "/patpat verify redirect handling",
                    },
                    plugin_data=str(redirect_base),
                    now_ms=100_000,
                )
                if redirect_result is not None:
                    raise AssertionError(f"activation accepted redirected {redirected_directory} directory")
                if victim.read_text(encoding="utf-8") != "{}\n":
                    raise AssertionError(
                        "activation modified a file through redirected "
                        f"{redirected_directory} directory"
                    )

        wrong_project = activate(60_000)
        if not wrong_project["state"].exists():
            raise AssertionError("project-binding fixture was not created")
        if m.handle_hook(
            {**payload, "cwd": str(Path(directory) / "other-project"), "prompt": "continue"},
            plugin_data=plugin_data,
            now_ms=61_000,
        ):
            raise AssertionError("state was accepted for a different project")

        nonregular = activate(70_000)
        m.remove_state_path(nonregular["state"])
        nonregular["state"].mkdir()
        if m.handle_hook({**payload, "prompt": "continue"}, plugin_data=plugin_data, now_ms=71_000):
            raise AssertionError("non-regular state was trusted")

        if m.decode_payload(b"{}") != {}:
            raise AssertionError("bounded payload decoder rejected a valid object")
        if m.decode_payload(b"[]") is not None:
            raise AssertionError("bounded payload decoder accepted a non-object")
        if m.decode_payload(b"x" * (m.MAX_STDIN_BYTES + 1)) is not None:
            raise AssertionError("oversized hook input was accepted")
        if m.handle_hook(payload, plugin_data="", now_ms=6_000) is not None:
            raise AssertionError("missing plugin data must fail closed")
        if m.resolve_plugin_data({"PLUGIN_DATA": "/primary", "GROK_PLUGIN_DATA": "/grok"}) != "/primary":
            raise AssertionError("PLUGIN_DATA must take precedence")
        if m.resolve_plugin_data({"GROK_PLUGIN_DATA": "/grok"}) != "/grok":
            raise AssertionError("GROK_PLUGIN_DATA was not recognized")
        if m.resolve_plugin_data({"CLAUDE_PLUGIN_DATA": "/compat"}) != "/compat":
            raise AssertionError("CLAUDE_PLUGIN_DATA compatibility alias was not recognized")
        if m.resolve_plugin_data({}) is not None:
            raise AssertionError("missing plugin data environment must fail closed")

        expired_payload = {**payload, "session_id": "expired-session"}
        expired = m.handle_hook(expired_payload, plugin_data=plugin_data, now_ms=80_000)
        expired_targets = m.state_paths(plugin_data, "expired-session")
        if not expired or not expired_targets:
            raise AssertionError("expired-state fixture could not be activated")
        if m.handle_hook(
            {**expired_payload, "prompt": "continue"},
            plugin_data=plugin_data,
            now_ms=80_000 + m.DEFAULT_TTL_MS + 1,
        ):
            raise AssertionError("expired sticky state was trusted")
        if expired_targets["state"].exists() or expired_targets["receipt"].exists():
            raise AssertionError("expired sticky state was not cleared")

        skew_payload = {**payload, "session_id": "clock-skew-session"}
        skew_activated = m.handle_hook(skew_payload, plugin_data=plugin_data, now_ms=200_000)
        skew_targets = m.state_paths(plugin_data, "clock-skew-session")
        if not skew_activated or not skew_targets:
            raise AssertionError("clock-skew fixture could not be activated")
        m.collect_expired(plugin_data, 170_000, m.DEFAULT_TTL_MS)
        if not skew_targets["state"].exists() or not skew_targets["receipt"].exists():
            raise AssertionError("collect_expired wiped state on bounded backward NTP skew")
        skew_turn_1 = m.handle_hook(
            {**skew_payload, "prompt": "continue under backward skew"},
            plugin_data=plugin_data,
            now_ms=170_000,
        )
        if not skew_turn_1 or "Patpat Loop is active" not in json.dumps(skew_turn_1):
            raise AssertionError("bounded backward NTP skew (30s) wiped active sticky state")
        skew_turn_2 = m.handle_hook(
            {**skew_payload, "prompt": "continue again under backward skew"},
            plugin_data=plugin_data,
            now_ms=175_000,
        )
        if not skew_turn_2 or "Patpat Loop is active" not in json.dumps(skew_turn_2):
            raise AssertionError("sticky state did not survive a second turn under backward NTP skew")
        if m.handle_hook(
            {**skew_payload, "prompt": "continue beyond skew limit"},
            plugin_data=plugin_data,
            now_ms=200_000 - m.MAX_BACKWARD_CLOCK_SKEW_MS - 1,
        ):
            raise AssertionError("backward clock skew exceeding tolerance was trusted")
        if skew_targets["state"].exists() or skew_targets["receipt"].exists():
            raise AssertionError("excessive backward clock skew state was not cleared")

        # Antigravity PreInvocation sticky lifecycle:
        # 0-indexed invocationNum (0 = turn start, >=1 = mid-turn tool loop skipped),
        # async/swarm wakeup dedupe on unchanged lastUserInput, compact follow-up reminder,
        # and full STICKY_CONTEXT recovery when initialNumSteps drops after compaction.
        agy_base = {
            "hookEventName": "PreInvocation",
            "conversationId": "agy-conv-1",
            "workspacePaths": [str(Path(directory) / "agy-proj")],
        }
        agy_act = m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 0, "lastUserInput": "/patpat fix Oriel perf"},
            plugin_data=plugin_data,
            now_ms=300_000,
        )
        agy_act_fmt = m.format_antigravity_output(agy_act)
        if not agy_act_fmt.get("injectSteps") or "sticky receipt" not in json.dumps(agy_act_fmt):
            raise AssertionError(f"Antigravity PreInvocation activation failed: {agy_act_fmt!r}")
        if m.handle_hook(
            {**agy_base, "invocationNum": 1, "initialNumSteps": 5, "lastUserInput": "/patpat fix Oriel perf"},
            plugin_data=plugin_data,
            now_ms=300_500,
        ) is not None:
            raise AssertionError("Antigravity PreInvocation must skip mid-turn invocationNum > 0")
        if m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 25, "lastUserInput": "/patpat fix Oriel perf"},
            plugin_data=plugin_data,
            now_ms=300_800,
        ) is not None:
            raise AssertionError("Antigravity PreInvocation must deduplicate async/swarm wakeups on unchanged activation prompt")
        # Compaction during the activation turn itself (0 -> 25 -> 8) must restore full STICKY_CONTEXT
        # and preserve activationId instead of re-emitting a short sticky receipt without skill context.
        agy_targets = m.state_paths(plugin_data, agy_base["conversationId"])
        if not agy_targets:
            raise AssertionError("missing Antigravity state paths")
        act_id_before_compact = (m.read_json(agy_targets["state"]) or {}).get("activationId")
        agy_act_compact = m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 8, "lastUserInput": "/patpat fix Oriel perf"},
            plugin_data=plugin_data,
            now_ms=300_900,
        )
        agy_act_compact_fmt = m.format_antigravity_output(agy_act_compact)
        if not agy_act_compact_fmt.get("injectSteps") or agy_act_compact_fmt["injectSteps"][0]["systemMessage"]["systemMessage"] != m.STICKY_CONTEXT:
            raise AssertionError(f"Antigravity activation-turn compaction must restore full STICKY_CONTEXT: {agy_act_compact_fmt!r}")
        if (m.read_json(agy_targets["state"]) or {}).get("activationId") != act_id_before_compact:
            raise AssertionError("Antigravity activation-turn compaction must preserve activationId")
        agy_next = m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 40, "lastUserInput": "continue refactoring"},
            plugin_data=plugin_data,
            now_ms=301_000,
        )
        agy_next_fmt = m.format_antigravity_output(agy_next)
        injected_text = agy_next_fmt["injectSteps"][0]["systemMessage"]["systemMessage"]
        if injected_text != m.STICKY_CONTEXT_COMPACT or "Patpat Loop is active" not in injected_text:
            raise AssertionError(f"Antigravity PreInvocation follow-up mismatch: {injected_text!r}")
        if m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 55, "lastUserInput": "continue refactoring"},
            plugin_data=plugin_data,
            now_ms=301_200,
        ) is not None:
            raise AssertionError("Antigravity PreInvocation must deduplicate async/swarm wakeups on unchanged follow-up prompt")
        # Compaction lowers initialNumSteps below the recorded watermark -> must re-inject full STICKY_CONTEXT.
        agy_compact = m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 10, "lastUserInput": "continue refactoring"},
            plugin_data=plugin_data,
            now_ms=301_500,
        )
        agy_compact_fmt = m.format_antigravity_output(agy_compact)
        compact_text = agy_compact_fmt["injectSteps"][0]["systemMessage"]["systemMessage"]
        if compact_text != m.STICKY_CONTEXT or "patpat-perf" not in compact_text:
            raise AssertionError(f"Antigravity PreInvocation post-compaction recovery mismatch: {compact_text!r}")
        # Post-compaction wakeup with rising initialNumSteps (10 -> 15) must deduplicate again.
        if m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 15, "lastUserInput": "continue refactoring"},
            plugin_data=plugin_data,
            now_ms=301_600,
        ) is not None:
            raise AssertionError("Antigravity PreInvocation must deduplicate after post-compaction recovery")
        # Proto3 zero-default omission of invocationNum must still be treated as turn start (0).
        agy_omitted = m.handle_hook(
            {**agy_base, "initialNumSteps": 18, "lastUserInput": "omitted invocationNum follow-up"},
            plugin_data=plugin_data,
            now_ms=301_700,
        )
        if not agy_omitted or agy_omitted.get("additional_context") != m.STICKY_CONTEXT_COMPACT:
            raise AssertionError(f"Antigravity omitted invocationNum failed: {agy_omitted!r}")
        # Optional-key tampering rejection (lastPromptHash, lastInitialNumSteps, unknown key).
        base_state = m.read_json(agy_targets["state"])
        base_receipt = m.read_json(agy_targets["receipt"])
        if not base_state or not base_receipt:
            raise AssertionError("missing Antigravity state/receipt for tampering check")
        fp = m.project_fingerprint(agy_base["workspacePaths"][0])
        sb = m.session_key(agy_base["conversationId"])
        assert fp and sb
        for tampered in (
            {**base_state, "lastPromptHash": "not-64-hex"},
            {**base_state, "lastInitialNumSteps": -1},
            {**base_state, "lastInitialNumSteps": True},
            {**base_state, "consecutiveFixTurns": -1},
            {**base_state, "consecutiveFixTurns": True},
            {**base_state, "consecutiveFixTurns": "2"},
            {**base_state, "unexpectedKey": "x"},
        ):
            if m.state_pair_is_valid(tampered, base_receipt, fp, sb, 301_800, m.DEFAULT_TTL_MS):
                raise AssertionError(f"tampered optional state key accepted: {tampered!r}")

        # Language-agnostic dynamic turn signals (universal technical tokens embedded in any natural language)
        # and anti-thrash circuit breaker, while pure natural-language turns in any language receive full compact guardrails.
        dyn_base = {
            "hookEventName": "PreInvocation",
            "conversationId": "agy-dyn-1",
            "workspacePaths": [str(Path(directory) / "agy-dyn-proj")],
        }
        m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 0, "lastUserInput": "/patpat update model"},
            plugin_data=plugin_data,
            now_ms=400_000,
        )
        # Turn 2: Code-switched Thai + universal perf/UI tokens -> emits Signal[perf]+Signal[ui] WITHOUT tripping fix/debug counter on perf alone.
        dyn_t2 = m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 10, "lastUserInput": "ช่วย optimize latency และเช็ค UI มือถือครับ"},
            plugin_data=plugin_data,
            now_ms=401_000,
        )
        t2_ctx = (dyn_t2 or {}).get("additional_context", "")
        if "Signal[perf]:" not in t2_ctx or "Signal[ui]:" not in t2_ctx:
            raise AssertionError(f"expected perf + ui dynamic signals: {t2_ctx!r}")
        if "CIRCUIT BREAKER" in t2_ctx:
            raise AssertionError(f"circuit breaker fired prematurely on 1st perf turn: {t2_ctx!r}")
        # Wakeup dedupe on same prompt must NOT mutate consecutiveFixTurns.
        if m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 15, "lastUserInput": "ช่วย optimize latency และเช็ค UI มือถือครับ"},
            plugin_data=plugin_data,
            now_ms=401_500,
        ) is not None:
            raise AssertionError("unchanged prompt wakeup was not deduplicated")
        # Empty background wakeup must NOT inject duplicate STICKY_CONTEXT_COMPACT.
        if m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 18, "lastUserInput": ""},
            plugin_data=plugin_data,
            now_ms=401_700,
        ) is not None:
            raise AssertionError("empty-prompt background wakeup injected redundant context")
        dyn_targets = m.state_paths(plugin_data, dyn_base["conversationId"])
        assert dyn_targets
        if (m.read_json(dyn_targets["state"]) or {}).get("consecutiveFixTurns", 0) != 0:
            raise AssertionError("non-debug perf turn without git churn should not increment consecutiveFixTurns")
        # Two consecutive perf status questions MUST NOT trigger false CIRCUIT BREAKER (140-transcript audit regression).
        dyn_perf2 = m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 20, "lastUserInput": "high performance 1000x แล้วใช่ไหมครับ"},
            plugin_data=plugin_data,
            now_ms=401_800,
        )
        if "CIRCUIT BREAKER" in str((dyn_perf2 or {}).get("additional_context", "")):
            raise AssertionError("perf status question falsely triggered CIRCUIT BREAKER")
        # Bare reference URLs MUST NOT falsely emit Signal[delivery].
        dyn_url = m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 22, "lastUserInput": "ดู https://github.com/example/repo ว่ามีอะไรน่าใช้ไหม"},
            plugin_data=plugin_data,
            now_ms=401_900,
        )
        if "Signal[delivery]:" in str((dyn_url or {}).get("additional_context", "")):
            raise AssertionError("reference URL falsely triggered Signal[delivery]")
        # Turn 3a + 3b: Two consecutive debug/regression turns DO trigger CIRCUIT BREAKER.
        dyn_t3a = m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 23, "lastUserInput": "พบ error และ bug หลังแก้"},
            plugin_data=plugin_data,
            now_ms=401_950,
        )
        if "CIRCUIT BREAKER" in str((dyn_t3a or {}).get("additional_context", "")):
            raise AssertionError("circuit breaker fired on 1st debug turn")
        dyn_t3 = m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 25, "lastUserInput": "まだ regression があります。直して commit & deploy してください"},
            plugin_data=plugin_data,
            now_ms=402_000,
        )
        t3_ctx = (dyn_t3 or {}).get("additional_context", "")
        if "CIRCUIT BREAKER" not in t3_ctx or "Signal[debug]:" not in t3_ctx or "Signal[delivery]:" not in t3_ctx:
            raise AssertionError(f"expected circuit breaker + debug + delivery signals: {t3_ctx!r}")
        if len(t3_ctx) > m.MAX_CONTEXT_CHARS:
            raise AssertionError(f"composed sticky context exceeded {m.MAX_CONTEXT_CHARS} chars: {len(t3_ctx)}")
        # All 4 signals + circuit breaker simultaneously must stay within MAX_CONTEXT_CHARS.
        all_four = m.compose_sticky_context(
            m.STICKY_CONTEXT_COMPACT,
            ("debug", "perf", "ui", "delivery"),
            2,
        )
        if len(all_four) > m.MAX_CONTEXT_CHARS or "CIRCUIT BREAKER" not in all_four:
            raise AssertionError(f"all-signals composed context invalid: len={len(all_four)}")
        # Turn 4: Pure natural-language turn (Thai/Japanese/etc., no technical tokens) resets consecutiveFixTurns
        # and still delivers the full language-agnostic STICKY_CONTEXT_COMPACT (including anti-thrash & real-browser UI rules).
        dyn_t4 = m.handle_hook(
            {**dyn_base, "invocationNum": 0, "initialNumSteps": 35, "lastUserInput": "สรุปให้เร็วๆ หน่อยครับ และ restart the dev server"},
            plugin_data=plugin_data,
            now_ms=403_000,
        )
        t4_ctx = (dyn_t4 or {}).get("additional_context", "")
        if t4_ctx != m.STICKY_CONTEXT_COMPACT or "in any language" not in t4_ctx or "after 2+ debug/churn turns" not in t4_ctx:
            raise AssertionError(f"neutral turn did not return language-agnostic STICKY_CONTEXT_COMPACT: {t4_ctx!r}")
        if (m.read_json(dyn_targets["state"]) or {}).get("consecutiveFixTurns", 0) != 0:
            raise AssertionError("neutral turn did not reset consecutiveFixTurns")

        # UserPromptSubmit path: activation with perf/debug seeds consecutiveFixTurns=1,
        # SessionEnd/SessionStart preserves it, and Turn 2 debug/perf triggers CIRCUIT BREAKER.
        ups_dyn = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "ups-dyn-1",
            "cwd": str(Path(directory) / "ups-dyn-proj"),
        }
        m.handle_hook({**ups_dyn, "prompt": "/patpat fix errors and crashes"}, plugin_data=plugin_data, now_ms=410_000)
        ups_targets = m.state_paths(plugin_data, ups_dyn["session_id"])
        assert ups_targets
        if (m.read_json(ups_targets["state"]) or {}).get("consecutiveFixTurns") != 1:
            raise AssertionError("debug activation did not seed consecutiveFixTurns=1")
        m.handle_hook(
            {"hook_event_name": "SessionEnd", "session_id": ups_dyn["session_id"], "cwd": ups_dyn["cwd"]},
            plugin_data=plugin_data,
            now_ms=411_000,
        )
        m.handle_hook(
            {"hook_event_name": "SessionStart", "source": "resume", "session_id": ups_dyn["session_id"], "cwd": ups_dyn["cwd"]},
            plugin_data=plugin_data,
            now_ms=412_000,
        )
        if (m.read_json(ups_targets["state"]) or {}).get("consecutiveFixTurns") != 1:
            raise AssertionError("SessionEnd/SessionStart did not preserve consecutiveFixTurns")
        ups_t2 = m.handle_hook({**ups_dyn, "prompt": "still optimizing regressions"}, plugin_data=plugin_data, now_ms=413_000)
        ups_t2_ctx = (ups_t2 or {}).get("additional_context", "")
        if "CIRCUIT BREAKER" not in ups_t2_ctx or "Signal[debug]:" not in ups_t2_ctx or "Signal[perf]:" not in ups_t2_ctx:
            raise AssertionError(f"UserPromptSubmit Turn 2 did not trigger circuit breaker after debug activation: {ups_t2_ctx!r}")
        # Real-epoch millisecond backward NTP skew must not truncate updatedAt below createdAt.
        real_epoch_ms = 1_776_000_000_007
        real_skew_payload = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "real-epoch-skew-session",
            "cwd": str(Path(directory) / "real-skew-proj"),
        }
        if not m.handle_hook({**real_skew_payload, "prompt": "/patpat check"}, plugin_data=plugin_data, now_ms=real_epoch_ms):
            raise AssertionError("real-epoch activation failed")
        if not m.handle_hook({**real_skew_payload, "prompt": "turn 2"}, plugin_data=plugin_data, now_ms=real_epoch_ms - 5_000):
            raise AssertionError("real-epoch backward NTP skew failed on turn 2")
        if not m.handle_hook({**real_skew_payload, "prompt": "turn 3"}, plugin_data=plugin_data, now_ms=real_epoch_ms - 4_000):
            raise AssertionError("real-epoch backward NTP skew wiped state after monotonic rounding")
        if m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 20, "lastUserInput": "/patpat off"},
            plugin_data=plugin_data,
            now_ms=302_000,
        ) is not None:
            raise AssertionError("Antigravity PreInvocation disable did not clear sticky state")
        if m.handle_hook(
            {**agy_base, "invocationNum": 0, "initialNumSteps": 25, "lastUserInput": "after disable"},
            plugin_data=plugin_data,
            now_ms=303_000,
        ) is not None:
            raise AssertionError("Antigravity PreInvocation stayed active after /patpat off")
        if m.format_antigravity_output(None) != {}:
            raise AssertionError("format_antigravity_output(None) must return empty dict")

        # Subprocess CLI test for --format=antigravity (valid payload + fail-open invalid stdin)
        script_path = Path(m.__file__).resolve()
        cli_env = {**os.environ, "PLUGIN_DATA": plugin_data}
        cli_ok = subprocess.run(
            [sys.executable, str(script_path), "--format=antigravity"],
            input=json.dumps({**agy_base, "conversationId": "agy-cli-1", "invocationNum": 0, "initialNumSteps": 0, "lastUserInput": "/patpat verify"}),
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_ok.returncode != 0 or "injectSteps" not in cli_ok.stdout:
            raise AssertionError(f"CLI --format=antigravity activation failed: rc={cli_ok.returncode} out={cli_ok.stdout!r} err={cli_ok.stderr!r}")
        cli_bad = subprocess.run(
            [sys.executable, str(script_path), "--format", "antigravity"],
            input="{malformed",
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_bad.returncode != 0 or cli_bad.stdout.strip() != "{}":
            raise AssertionError(f"CLI --format antigravity malformed stdin must fail open: rc={cli_bad.returncode} out={cli_bad.stdout!r}")

        # --clear API and CLI tests: session-scoped, workspace-scoped, idempotency, and boundary safety
        clear_proj_a = str(Path(directory) / "clear-proj-a")
        clear_proj_b = str(Path(directory) / "clear-proj-b")
        if m.clear_sticky_state(plugin_data="", session_id="any") != 0:
            raise AssertionError("--clear with empty plugin_data must be a no-op")
        if m.clear_sticky_state(str(Path(directory) / "nonexistent-data"), cwd=clear_proj_a) != 0:
            raise AssertionError("--clear on missing state directory must be idempotent")
        if (Path(directory) / "nonexistent-data").exists():
            raise AssertionError("--clear must not create state directories")

        # 1. Clear by --session-id + --cwd guard + idempotency
        sess_a = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "clear-session-a",
            "cwd": clear_proj_a,
            "prompt": "/patpat work on A",
        }
        if not m.handle_hook(sess_a, plugin_data=plugin_data, now_ms=400_000):
            raise AssertionError("failed to activate clear-session-a")
        if m.clear_sticky_state(plugin_data, session_id="clear-session-a", cwd=clear_proj_b) != 0:
            raise AssertionError("--clear with mismatched --cwd must not clear another workspace's session")
        if not m.handle_hook({**sess_a, "prompt": "still active"}, plugin_data=plugin_data, now_ms=400_500):
            raise AssertionError("mismatched --cwd clear unexpectedly deactivated session")
        if m.clear_sticky_state(plugin_data, session_id="clear-session-a", cwd=clear_proj_a) != 1:
            raise AssertionError("--clear with matching --session-id and --cwd did not clear active state")
        if m.clear_sticky_state(plugin_data, session_id="clear-session-a", cwd=clear_proj_a) != 0:
            raise AssertionError("repeated --clear must be idempotent")
        if m.handle_hook({**sess_a, "prompt": "after clear"}, plugin_data=plugin_data, now_ms=401_000) is not None:
            raise AssertionError("UserPromptSubmit emitted sticky context after --clear")

        # 2. Clear by --cwd across multiple sessions (UserPromptSubmit + Antigravity PreInvocation) without touching other workspaces
        sess_a2 = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "clear-session-a2",
            "cwd": clear_proj_a,
            "prompt": "/patpat work on A2",
        }
        agy_a = {
            "hookEventName": "PreInvocation",
            "conversationId": "clear-agy-a",
            "workspacePaths": [clear_proj_a],
            "invocationNum": 0,
            "initialNumSteps": 0,
            "lastUserInput": "/patpat agy work on A",
        }
        sess_b = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "clear-session-b",
            "cwd": clear_proj_b,
            "prompt": "/patpat work on B",
        }
        for p in (sess_a2, agy_a, sess_b):
            if not m.handle_hook(p, plugin_data=plugin_data, now_ms=402_000):
                raise AssertionError(f"failed to activate workspace clear fixture: {p!r}")
        if m.clear_sticky_state(plugin_data, cwd=clear_proj_a) != 2:
            raise AssertionError("--clear --cwd did not clear both active sessions in workspace A")
        if m.handle_hook({**sess_a2, "prompt": "after cwd clear"}, plugin_data=plugin_data, now_ms=403_000) is not None:
            raise AssertionError("UserPromptSubmit remained active after workspace --clear")
        if m.handle_hook({**agy_a, "initialNumSteps": 5, "lastUserInput": "after cwd clear"}, plugin_data=plugin_data, now_ms=403_000) is not None:
            raise AssertionError("Antigravity PreInvocation remained active after workspace --clear")
        if not m.handle_hook({**sess_b, "prompt": "still active in B"}, plugin_data=plugin_data, now_ms=403_000):
            raise AssertionError("workspace --clear for A unexpectedly cleared workspace B")

        # 3. Path traversal safety & unowned file preservation
        outside_sentinel = Path(directory) / "sentinel.json"
        outside_sentinel.write_text('{"keep": true}\n', encoding="utf-8")
        if m.clear_sticky_state(plugin_data, session_id="../../sentinel") != 0:
            raise AssertionError("path-traversal session id should not match or delete anything")
        if outside_sentinel.read_text(encoding="utf-8") != '{"keep": true}\n':
            raise AssertionError("--clear touched a file outside its state directory")
        if unowned.read_text(encoding="utf-8") != "{}\n":
            raise AssertionError("--clear removed an unowned file inside sessions/")

        # 4. Redirected state directory safety for --clear
        with tempfile.TemporaryDirectory(prefix="patpat-clear-redirect-") as redirect_root:
            redirect_base = Path(redirect_root) / "plugin-data"
            redirect_base.mkdir()
            outside_dir = Path(redirect_root) / "outside"
            (outside_dir / "sessions").mkdir(parents=True)
            (outside_dir / "receipts").mkdir(parents=True)
            victim_key = m.session_key("redirect-clear")
            assert victim_key
            victim_file = outside_dir / "sessions" / f"{victim_key}.json"
            victim_file.write_text(json.dumps({"projectFingerprint": m.project_fingerprint(clear_proj_a)}) + "\n", encoding="utf-8")
            create_directory_redirect(redirect_base / "patpat-loop", outside_dir)
            if m.clear_sticky_state(str(redirect_base), session_id="redirect-clear") != 0:
                raise AssertionError("--clear followed redirected patpat-loop directory by session-id")
            if m.clear_sticky_state(str(redirect_base), cwd=clear_proj_a) != 0:
                raise AssertionError("--clear followed redirected patpat-loop directory by cwd")
            if not victim_file.exists():
                raise AssertionError("--clear deleted a file through a redirected state directory")

        # 5. Subprocess CLI --clear (session-id + cwd + PreInvocation post-clear check)
        cli_clear_sess = subprocess.run(
            [sys.executable, str(script_path), "--clear", "--session-id", "clear-session-b"],
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_clear_sess.returncode != 0 or json.loads(cli_clear_sess.stdout) != {"cleared": 1}:
            raise AssertionError(f"CLI --clear --session-id failed: rc={cli_clear_sess.returncode} out={cli_clear_sess.stdout!r} err={cli_clear_sess.stderr!r}")
        cli_clear_idem = subprocess.run(
            [sys.executable, str(script_path), "--clear", "--session-id", "clear-session-b"],
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_clear_idem.returncode != 0 or json.loads(cli_clear_idem.stdout) != {"cleared": 0}:
            raise AssertionError(f"CLI --clear idempotent call failed: rc={cli_clear_idem.returncode} out={cli_clear_idem.stdout!r}")
        cli_agy_act = subprocess.run(
            [sys.executable, str(script_path), "--format=antigravity"],
            input=json.dumps({**agy_base, "conversationId": "agy-cli-clear", "invocationNum": 0, "initialNumSteps": 0, "lastUserInput": "/patpat verify"}),
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_agy_act.returncode != 0 or "injectSteps" not in cli_agy_act.stdout:
            raise AssertionError(f"CLI --format=antigravity setup for --clear failed: rc={cli_agy_act.returncode} out={cli_agy_act.stdout!r}")
        cli_clear_agy = subprocess.run(
            [sys.executable, str(script_path), "--clear", "--cwd", agy_base["workspacePaths"][0]],
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_clear_agy.returncode != 0 or json.loads(cli_clear_agy.stdout) != {"cleared": 1}:
            raise AssertionError(f"CLI --clear --cwd for agy-cli-clear failed: rc={cli_clear_agy.returncode} out={cli_clear_agy.stdout!r}")
        cli_agy_after = subprocess.run(
            [sys.executable, str(script_path), "--format=antigravity"],
            input=json.dumps({**agy_base, "conversationId": "agy-cli-clear", "invocationNum": 0, "initialNumSteps": 5, "lastUserInput": "follow up after clear"}),
            text=True,
            capture_output=True,
            env=cli_env,
            check=False,
        )
        if cli_agy_after.returncode != 0 or cli_agy_after.stdout.strip() != "{}":
            raise AssertionError(f"Antigravity PreInvocation emitted context after CLI --clear: rc={cli_agy_after.returncode} out={cli_agy_after.stdout!r}")

        # Typo-tolerant disable (/patpat disble, /patpat disbale) must disable instead of activating
        for typo_prompt in ("/patpat disble", "/patpat disbale", "disble patpat"):
            if m.classify_prompt(typo_prompt) != "disable":
                raise AssertionError(f"typo disable prompt not classified as disable: {typo_prompt!r}")

        # Language-agnostic dirty-tree churn triggers circuit breaker on pure Thai prompts
        churn_repo = Path(plugin_data).parent / "churn-repo"
        churn_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=churn_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=churn_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=churn_repo, check=True, capture_output=True)
        (churn_repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=churn_repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=churn_repo, check=True, capture_output=True)
        (churn_repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "thai-churn", "cwd": str(churn_repo), "prompt": "/patpat แก้ไฟล์นี้"},
            plugin_data=plugin_data,
            now_ms=500_000,
        )
        (churn_repo / "app.py").write_text("x = 3\n", encoding="utf-8")
        churn_t1 = m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "thai-churn", "cwd": str(churn_repo), "prompt": "ยังไม่ได้ ลองแก้ต่อเลย"},
            plugin_data=plugin_data,
            now_ms=501_000,
        )
        (churn_repo / "app.py").write_text("x = 4\n", encoding="utf-8")
        churn_t2 = m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "thai-churn", "cwd": str(churn_repo), "prompt": "ยังพังอยู่เลย ช้ามาก ช่วยดูอีกรอบ"},
            plugin_data=plugin_data,
            now_ms=502_000,
        )
        if not churn_t1 or "CIRCUIT BREAKER" in str(churn_t1.get("additional_context", "")):
            raise AssertionError(f"circuit breaker fired too early on churn turn 1: {churn_t1!r}")
        if not churn_t2 or "CIRCUIT BREAKER" not in str(churn_t2.get("additional_context", "")):
            raise AssertionError(f"language-agnostic dirty-tree churn did not trigger circuit breaker: {churn_t2!r}")

        # Language-agnostic workspace-diff signals: UI files -> Signal[ui], 4+ files -> Signal[review]
        parsed_paths = m._parse_porcelain_paths(' M src/a.py\nR  old.txt -> "src/my view.tsx"\n?? styles\\main.css\n')
        if parsed_paths != ("src/a.py", "src/my view.tsx", "styles/main.css"):
            raise AssertionError(f"unexpected porcelain path parsing: {parsed_paths!r}")
        if m.classify_workspace_signals(("src/a.py", "src/b.py", "src/c.py")) != ():
            raise AssertionError("3 non-UI files should not trigger workspace signals")
        if m.classify_workspace_signals(("src/a.py", "src/b.py", "src/c.py", "src/d.py")) != ("review",):
            raise AssertionError("4 non-UI files should trigger only review signal")
        if m.classify_workspace_signals(("src/Card.tsx",)) != ("ui",):
            raise AssertionError("1 UI file should trigger only ui signal")
        if m.classify_workspace_signals(("views/home.erb",)) != ("ui",):
            raise AssertionError("SSR template should trigger ui signal")
        if m.classify_workspace_signals(("src/auth/login.py",)) != ("review",):
            raise AssertionError("sensitive auth path should trigger review signal")
        if m.classify_workspace_signals(("src/a.py",), changed_lines=250) != ("review",):
            raise AssertionError("250+ changed lines should trigger review signal")
        if m.classify_workspace_signals(("a.py", "b.py", "c.py", "styles.css")) != ("ui", "review"):
            raise AssertionError("4 files including CSS should trigger both ui and review signals")
        # Priority ordering: review & delivery survive under MAX_CONTEXT_CHARS even with circuit breaker + all signals
        prioritized = m.compose_sticky_context(
            m.STICKY_CONTEXT_COMPACT,
            ("debug", "perf", "ui", "review", "delivery"),
            consecutive_fix_turns=2,
        )
        if "Signal[delivery]:" not in prioritized or "Signal[review]:" not in prioritized:
            raise AssertionError(f"priority ordering dropped delivery/review under cap: {prioritized!r}")
        if len(prioritized) > m.MAX_CONTEXT_CHARS:
            raise AssertionError(f"prioritized context exceeded MAX_CONTEXT_CHARS: {len(prioritized)}")

        ws_repo = Path(plugin_data).parent / "ws-signal-repo"
        ws_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=ws_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=ws_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=ws_repo, check=True, capture_output=True)
        for fname in ("a.css", "b.py", "c.py", "x"):
            (ws_repo / fname).write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=ws_repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=ws_repo, check=True, capture_output=True)
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "ws-sig", "cwd": str(ws_repo), "prompt": "/patpat เริ่มงาน"},
            plugin_data=plugin_data,
            now_ms=510_000,
        )
        # 1 unstaged 1-char-stem UI file (` M a.css`) + pure Thai prompt -> Signal[ui], no Signal[review]
        (ws_repo / "a.css").write_text("body { color: red; }\n", encoding="utf-8")
        ws_ui_only = m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "ws-sig", "cwd": str(ws_repo), "prompt": "ทำต่อได้เลยครับ"},
            plugin_data=plugin_data,
            now_ms=511_000,
        )
        ws_ui_ctx = str((ws_ui_only or {}).get("additional_context", ""))
        if "Signal[ui]:" not in ws_ui_ctx or "Desktop + Mobile" not in ws_ui_ctx or "Signal[review]:" in ws_ui_ctx:
            raise AssertionError(f"dirty 1-char-stem UI file did not emit expected ui-only signal: {ws_ui_ctx!r}")
        if len(ws_ui_ctx) > m.MAX_CONTEXT_CHARS:
            raise AssertionError(f"sticky context exceeded MAX_CONTEXT_CHARS: {len(ws_ui_ctx)}")
        # 4 files changed (including 1-char filename `x` and `a.css`) + pure Thai prompt -> both Signal[ui] and Signal[review]
        for fname in ("b.py", "c.py", "x"):
            (ws_repo / fname).write_text("v2\n", encoding="utf-8")
        ws_both = m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "ws-sig", "cwd": str(ws_repo), "prompt": "เก็บงานให้เรียบร้อย"},
            plugin_data=plugin_data,
            now_ms=512_000,
        )
        ws_both_ctx = str((ws_both or {}).get("additional_context", ""))
        if "Signal[ui]:" not in ws_both_ctx or "Signal[review]:" not in ws_both_ctx:
            raise AssertionError(f"4+ dirty files with 1-char filename & CSS did not emit both ui and review signals: {ws_both_ctx!r}")
        if len(ws_both_ctx) > m.MAX_CONTEXT_CHARS:
            raise AssertionError(f"combined sticky context exceeded MAX_CONTEXT_CHARS: {len(ws_both_ctx)}")

        # UI craft wave (2+ UI files or 40+ changed lines) -> Signal[craft]; single small UI edit stays ui-only
        if m.classify_workspace_signals(("src/Card.tsx", "src/Modal.tsx")) != ("ui", "craft"):
            raise AssertionError("2 UI files should trigger ui + craft signals")
        if m.classify_workspace_signals(("src/Card.tsx",), changed_lines=40) != ("ui", "craft"):
            raise AssertionError("1 UI file with 40+ changed lines should trigger ui + craft signals")
        # Recurring churn (3+ turns on same file or 3+ fix turns) -> Signal[learn]
        if m.classify_workspace_signals(("src/a.py",), repeat_file_counts={"src/a.py": 3}) != ("learn",):
            raise AssertionError("3+ dirty turns on same file should trigger learn signal")
        if m.classify_workspace_signals((), consecutive_fix_turns=3) != ("learn",):
            raise AssertionError("3+ consecutive fix turns should trigger learn signal")
        # End-to-end intra-session churn across 3 distinct dirty-tree turns in pure Thai -> Signal[learn]
        churn_learn_repo = Path(plugin_data).parent / "churn-learn-repo"
        churn_learn_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=churn_learn_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=churn_learn_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=churn_learn_repo, check=True, capture_output=True)
        (churn_learn_repo / "app.tsx").write_text("export const A = () => <div />;\n", encoding="utf-8")
        (churn_learn_repo / "theme.css").write_text("body { margin: 0; }\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=churn_learn_repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=churn_learn_repo, check=True, capture_output=True)
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "churn-learn", "cwd": str(churn_learn_repo), "prompt": "/patpat เริ่มงาน"},
            plugin_data=plugin_data,
            now_ms=520_000,
        )
        # Turn 1: 2 UI files dirty -> Signal[ui] + Signal[craft], no Signal[learn] yet
        (churn_learn_repo / "app.tsx").write_text("export const A = () => <main>1</main>;\n", encoding="utf-8")
        (churn_learn_repo / "theme.css").write_text("body { margin: 4px; }\n", encoding="utf-8")
        cl_t1 = m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "churn-learn", "cwd": str(churn_learn_repo), "prompt": "ปรับหน้านี้ต่อ"},
            plugin_data=plugin_data,
            now_ms=521_000,
        )
        cl_t1_ctx = str((cl_t1 or {}).get("additional_context", ""))
        if "Signal[ui]:" not in cl_t1_ctx or "Signal[craft]:" not in cl_t1_ctx or "Signal[learn]:" in cl_t1_ctx:
            raise AssertionError(f"expected ui+craft without learn on turn 1: {cl_t1_ctx!r}")
        if "MCP -> browser subagent -> headless Playwright" not in cl_t1_ctx:
            raise AssertionError(f"Signal[ui] missing browser fallback ladder: {cl_t1_ctx!r}")
        # Turn 2: edit app.tsx again (count=2)
        (churn_learn_repo / "app.tsx").write_text("export const A = () => <main>2</main>;\n", encoding="utf-8")
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "churn-learn", "cwd": str(churn_learn_repo), "prompt": "แก้ต่ออีกนิด"},
            plugin_data=plugin_data,
            now_ms=522_000,
        )
        # Turn 3: edit app.tsx a third distinct time (count=3) -> Signal[learn] fires!
        (churn_learn_repo / "app.tsx").write_text("export const A = () => <main>3</main>;\n", encoding="utf-8")
        cl_t3 = m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "churn-learn", "cwd": str(churn_learn_repo), "prompt": "ยังเพี้ยนอยู่แก้ใหม่"},
            plugin_data=plugin_data,
            now_ms=523_000,
        )
        cl_t3_ctx = str((cl_t3 or {}).get("additional_context", ""))
        if "Signal[learn]:" not in cl_t3_ctx:
            raise AssertionError(f"3rd dirty-tree edit on same file did not emit Signal[learn]: {cl_t3_ctx!r}")
        if len(cl_t3_ctx) > m.MAX_CONTEXT_CHARS:
            raise AssertionError(f"churn-learn context exceeded MAX_CONTEXT_CHARS: {len(cl_t3_ctx)}")
        # Post-compaction STICKY_CONTEXT preserves silent elevation across domain/craft/eval terms
        if "domain/craft/eval terms" not in m.STICKY_CONTEXT or "first-principles" not in m.STICKY_CONTEXT:
            raise AssertionError("STICKY_CONTEXT must preserve silent prompt elevation after compaction")
        # Regression: host mention tags (`@[conversation:"..."]`, `@[Quote]`) and fenced code blocks
        # must NOT falsely trigger TURN_SIGNAL_PATTERNS, and `author.md` must NOT match `auth`.
        if m.classify_turn_signals('@[conversation:"Evaluating PatPat Plugin Performance"] ช่วยดูหน่อยครับ') != ():
            raise AssertionError("host conversation mention tag falsely triggered turn signals")
        if m.classify_turn_signals('@[conversation:"[WIP] Fix error"] ช่วยดูหน่อยครับ') != ():
            raise AssertionError("bracketed host conversation mention tag falsely triggered turn signals")
        if m.classify_turn_signals("ช่วยอธิบายส่วนนี้:\n```\nerror: timeout on mobile deploy\n```") != ():
            raise AssertionError("fenced code block falsely triggered turn signals")
        if "review" in m.classify_workspace_signals(("docs/author.md", "docs/authors.txt")):
            raise AssertionError("author.md/authors.txt falsely matched SENSITIVE_REVIEW_PATH")
        if "review" not in m.classify_workspace_signals(("src/auth.py",)):
            raise AssertionError("src/auth.py failed to match SENSITIVE_REVIEW_PATH")
        # Post-compaction live working-memory anchor: appends branch + dirty summary in a Git repo
        # within MAX_CONTEXT_CHARS, while staying byte-identical to STICKY_CONTEXT in non-Git dirs.
        anchor_ctx = m.handle_hook(
            {
                "hook_event_name": "SessionStart",
                "source": "compact",
                "session_id": "churn-learn",
                "cwd": str(churn_learn_repo),
            },
            plugin_data=plugin_data,
            now_ms=523_500,
        )
        anchor_text = str((anchor_ctx or {}).get("additional_context", ""))
        if not anchor_text.startswith(m.STICKY_CONTEXT) or "Anchor: branch=" not in anchor_text or "app.tsx" not in anchor_text:
            raise AssertionError(f"post-compaction Git anchor missing expected live state: {anchor_text!r}")
        if len(anchor_text) > m.MAX_CONTEXT_CHARS:
            raise AssertionError(f"post-compaction Git anchor exceeded MAX_CONTEXT_CHARS: {len(anchor_text)}")
        # repeatFileCounts schema validation rejects malformed state
        bad_state = m.state_value(
            m.project_fingerprint(str(churn_learn_repo)),
            m.session_key("bad-repeat"),
            "a" * 64,
            524_000,
            None,
            repeat_file_counts={"ok.py": 0},
        )
        bad_receipt = m.receipt_value(
            m.project_fingerprint(str(churn_learn_repo)),
            m.session_key("bad-repeat"),
            "a" * 64,
            "UserPromptSubmit",
            524_000,
        )
        if m.state_pair_is_valid(
            bad_state,
            bad_receipt,
            m.project_fingerprint(str(churn_learn_repo)),
            m.session_key("bad-repeat"),
            524_000,
            m.DEFAULT_TTL_MS,
        ):
            raise AssertionError("state_pair_is_valid accepted non-positive repeatFileCounts entry")

        # SessionEnd + SessionStart resume on untouched dirty tree MUST NOT double-count repeatFileCounts
        m.handle_hook(
            {"hook_event_name": "SessionEnd", "session_id": "churn-learn", "cwd": str(churn_learn_repo)},
            plugin_data=plugin_data,
            now_ms=525_000,
        )
        m.handle_hook(
            {"hook_event_name": "SessionStart", "source": "resume", "session_id": "churn-learn", "cwd": str(churn_learn_repo)},
            plugin_data=plugin_data,
            now_ms=526_000,
        )
        resumed_state_before = m.read_active_state(plugin_data, "churn-learn", str(churn_learn_repo), 526_000, m.DEFAULT_TTL_MS)
        before_count = (resumed_state_before or {}).get("repeatFileCounts", {}).get("app.tsx", 0)
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "churn-learn", "cwd": str(churn_learn_repo), "prompt": "เช็กสถานะ"},
            plugin_data=plugin_data,
            now_ms=527_000,
        )
        resumed_state_after = m.read_active_state(plugin_data, "churn-learn", str(churn_learn_repo), 527_000, m.DEFAULT_TTL_MS)
        after_count = (resumed_state_after or {}).get("repeatFileCounts", {}).get("app.tsx", 0)
        if after_count != before_count:
            raise AssertionError(f"SessionStart resume double-counted untouched dirty tree: {before_count} -> {after_count}")

        # PreInvocation same-prompt step wakeups MUST preserve repeatFileCounts & lastDirtySignature across turns
        (churn_learn_repo / "app.tsx").write_text("export const A = () => <main>pi-0</main>;\n", encoding="utf-8")
        m.handle_hook(
            {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "initialNumSteps": 1,
                "conversationId": "pi-churn",
                "workspacePaths": [str(churn_learn_repo)],
                "lastUserInput": "/patpat start",
            },
            plugin_data=plugin_data,
            now_ms=530_000,
        )
        for idx in (1, 2, 3):
            (churn_learn_repo / "app.tsx").write_text(f"export const A = () => <main>pi-{idx}</main>;\n", encoding="utf-8")
            prompt_i = f"รอบที่ {idx}"
            out_i = m.handle_hook(
                {
                    "hookEventName": "PreInvocation",
                    "invocationNum": 0,
                    "initialNumSteps": idx * 10,
                    "conversationId": "pi-churn",
                    "workspacePaths": [str(churn_learn_repo)],
                    "lastUserInput": prompt_i,
                },
                plugin_data=plugin_data,
                now_ms=530_000 + idx * 2000,
            )
            # Interleaved same-prompt step wakeup (initialNumSteps increases)
            m.handle_hook(
                {
                    "hookEventName": "PreInvocation",
                    "invocationNum": 0,
                    "initialNumSteps": idx * 10 + 5,
                    "conversationId": "pi-churn",
                    "workspacePaths": [str(churn_learn_repo)],
                    "lastUserInput": prompt_i,
                },
                plugin_data=plugin_data,
                now_ms=530_000 + idx * 2000 + 500,
            )
            if idx == 3:
                ctx_i = str((out_i or {}).get("additional_context", ""))
                if "Signal[learn]:" not in ctx_i:
                    raise AssertionError(f"PreInvocation wakeup wiped repeatFileCounts before turn 3: {ctx_i!r}")
        # Real-world Antigravity attachment-prefixed and line-start /patpat activations (8a4fcf18 + review regressions)
        for real_prompt in (
            '@[conversation:"DeepSeek V4.1 Flash Update"] ทำงานต่อจากนี้ครับ\n/patpat ทีมหัวกะทิเข้าทำงานต่อครับ',
            '@[Quote] /patpat fix this layout bug',
            '```\nTypeError: foo\n```\n/patpat fix this',
            'Example:\n/patpat foo\n\n/patpat real task',
            'line 1\r\n/patpat fix CRLF',
        ):
            if m.classify_prompt(real_prompt) != "activate":
                raise AssertionError(f"Antigravity attachment/line-start activation rejected: {real_prompt!r}")
        for disable_attached in (
            '@[Quote] /patpat off',
            '@[conversation:"X"] /patpat stop',
            '@[Quote] /patpat disable',
            '@[conversation:"X"] ดูให้หน่อย\n/patpat off',
        ):
            if m.classify_prompt(disable_attached) != "disable":
                raise AssertionError(f"attachment-prefixed opt-out not classified as disable: {disable_attached!r}")
        for mismatched_fence in (
            '```\n~~~\n```\n/patpat real task',
        ):
            if m.classify_prompt(mismatched_fence) != "activate":
                raise AssertionError(f"mismatched inner fence swallowed /patpat activation: {mismatched_fence!r}")
        for quoted_multiline in (
            'Example:\n/patpat fix the bug',
            'Docs:\n```\n/patpat fix the bug\n```',
            'Docs:\n~~~\n/patpat fix the bug\n~~~',
            'Unclosed:\n```\n/patpat fix the bug',
            'Header\n/patpat off',
        ):
            if m.classify_prompt(quoted_multiline) == "activate":
                raise AssertionError(f"non-activation multiline prompt falsely activated: {quoted_multiline!r}")

        # Post-compaction empty wakeup MUST preserve lastPromptHash and emit full STICKY_CONTEXT
        ec_base = {
            "hookEventName": "PreInvocation",
            "conversationId": "agy-empty-compact",
            "workspacePaths": [str(Path(directory) / "ec-proj")],
        }
        m.handle_hook(
            {**ec_base, "invocationNum": 0, "initialNumSteps": 10, "lastUserInput": "/patpat start"},
            plugin_data=plugin_data,
            now_ms=535_000,
        )
        m.handle_hook(
            {**ec_base, "invocationNum": 0, "initialNumSteps": 20, "lastUserInput": "follow up task"},
            plugin_data=plugin_data,
            now_ms=535_500,
        )
        ec_targets = m.state_paths(plugin_data, ec_base["conversationId"])
        assert ec_targets
        prev_hash_before = (m.read_json(ec_targets["state"]) or {}).get("lastPromptHash")
        assert prev_hash_before
        dyn_empty_compact = m.handle_hook(
            {**ec_base, "invocationNum": 0, "initialNumSteps": 2, "lastUserInput": ""},
            plugin_data=plugin_data,
            now_ms=536_000,
        )
        if not dyn_empty_compact or dyn_empty_compact.get("additional_context") != m.STICKY_CONTEXT:
            raise AssertionError(f"post-compaction empty wakeup did not restore full STICKY_CONTEXT: {dyn_empty_compact!r}")
        if (m.read_json(ec_targets["state"]) or {}).get("lastPromptHash") != prev_hash_before:
            raise AssertionError("post-compaction empty wakeup dropped lastPromptHash")

        # --clear without PLUGIN_DATA in shell env reports explicit reason instead of silent {"cleared": 0}
        env_no_data = {k: v for k, v in os.environ.items() if k not in m.PLUGIN_DATA_ENV_KEYS}
        cli_clear_no_env = subprocess.run(
            [sys.executable, str(script_path), "--clear"],
            text=True,
            capture_output=True,
            env=env_no_data,
            check=False,
        )
        no_env_json = json.loads(cli_clear_no_env.stdout)
        if cli_clear_no_env.returncode != 0 or no_env_json.get("cleared") != 0 or no_env_json.get("reason") != "no_plugin_data_env":
            raise AssertionError(f"CLI --clear without PLUGIN_DATA should report reason: {cli_clear_no_env.stdout!r}")

        # Mid-session /patpat re-activation must preserve repeatFileCounts churn memory
        re_repo = Path(plugin_data).parent / "reactivate-churn-repo"
        re_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=re_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=re_repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=re_repo, check=True, capture_output=True)
        (re_repo / "view.tsx").write_text("export const V = () => <div>0</div>;\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=re_repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=re_repo, check=True, capture_output=True)
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "re-churn", "cwd": str(re_repo), "prompt": "/patpat start"},
            plugin_data=plugin_data,
            now_ms=540_000,
        )
        (re_repo / "view.tsx").write_text("export const V = () => <div>1</div>;\n", encoding="utf-8")
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "re-churn", "cwd": str(re_repo), "prompt": "edit 1"},
            plugin_data=plugin_data,
            now_ms=541_000,
        )
        (re_repo / "view.tsx").write_text("export const V = () => <div>2</div>;\n", encoding="utf-8")
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "re-churn", "cwd": str(re_repo), "prompt": "edit 2"},
            plugin_data=plugin_data,
            now_ms=542_000,
        )
        # Re-invoke /patpat mid-session -> repeatFileCounts must survive!
        m.handle_hook(
            {"hook_event_name": "UserPromptSubmit", "session_id": "re-churn", "cwd": str(re_repo), "prompt": "/patpat continue"},
            plugin_data=plugin_data,
            now_ms=543_000,
        )
        re_state = m.read_active_state(plugin_data, "re-churn", str(re_repo), 543_500, m.DEFAULT_TTL_MS)
        if (re_state or {}).get("repeatFileCounts", {}).get("view.tsx", 0) < 2:
            raise AssertionError(f"mid-session /patpat re-activation wiped repeatFileCounts: {re_state!r}")

    print("Patpat loop sticky-hook self-test passed.")


if __name__ == "__main__":
    run_self_test()
