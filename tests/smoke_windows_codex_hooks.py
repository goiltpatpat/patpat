#!/usr/bin/env python3
"""Exercise the Patpat PreToolUse and Stop hook launchers through native Windows cmd.exe."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


LAUNCHER_TIMEOUT_SECONDS = 10


class SmokeError(RuntimeError):
    pass


def main() -> int:
    if os.name != "nt":
        raise SmokeError("this smoke test must run on native Windows")

    source = Path(__file__).resolve().parents[1]
    source_manifest = source / "hooks" / "hooks.json"
    antigravity_manifest = json.loads((source / "hooks.json").read_text(encoding="utf-8"))
    if (
        not isinstance(antigravity_manifest, dict)
        or set(antigravity_manifest.keys()) != {"patpat-safety-guard", "patpat-stop-gate"}
        or set(antigravity_manifest["patpat-safety-guard"].keys()) - {"enabled"} != {"PreToolUse"}
        or set(antigravity_manifest["patpat-stop-gate"].keys()) - {"enabled"} != {"Stop"}
    ):
        raise SmokeError(
            "Antigravity root hooks must define only verified patpat-safety-guard PreToolUse and patpat-stop-gate Stop"
        )

    manifest = json.loads(source_manifest.read_text(encoding="utf-8"))
    pre_tool_commands: list[str] = []
    for group in manifest.get("hooks", {}).get("PreToolUse", []):
        for entry in group.get("hooks", []):
            cmd = entry.get("commandWindows") if isinstance(entry, dict) else None
            if isinstance(cmd, str) and cmd:
                pre_tool_commands.append(cmd)
    stop_commands: list[str] = []
    for group in manifest.get("hooks", {}).get("Stop", []):
        for entry in group.get("hooks", []):
            cmd = entry.get("commandWindows") if isinstance(entry, dict) else None
            if isinstance(cmd, str) and cmd:
                stop_commands.append(cmd)
    if len(set(pre_tool_commands)) != 1 or len(set(stop_commands)) != 1:
        raise SmokeError("PreToolUse and Stop must each define one Windows launcher")

    comspec = os.environ.get("COMSPEC")
    if not comspec or not Path(comspec).is_file():
        raise SmokeError("COMSPEC is unavailable")

    with tempfile.TemporaryDirectory(prefix="Patpat Test User โปรเจกต์ ") as temporary:
        base = Path(temporary)
        plugin_root = base / "Nested Plugin Cache" / "Patpat 0.9.5"
        hook_scripts = plugin_root / "hooks" / "scripts"
        hook_scripts.mkdir(parents=True)
        shutil.copy2(source / "hooks" / "scripts" / "patpat_safety_guard.py", hook_scripts)
        shutil.copy2(source / "hooks" / "scripts" / "patpat_safety_guard.cmd", hook_scripts)
        shutil.copy2(source / "hooks" / "scripts" / "patpat_stop_gate.py", hook_scripts)
        shutil.copy2(source / "hooks" / "scripts" / "patpat_stop_gate.cmd", hook_scripts)
        project = base / "Test User" / "My Project" / "โปรเจกต์ Patpat"
        project.mkdir(parents=True)

        env = os.environ.copy()
        env["PLUGIN_ROOT"] = str(plugin_root)
        safety_cmd = pre_tool_commands[0].replace("${PLUGIN_ROOT}", str(plugin_root))
        stop_cmd = stop_commands[0].replace("${PLUGIN_ROOT}", str(plugin_root))

        def run_cmd(cmd: str, payload_obj: dict[str, Any]) -> subprocess.CompletedProcess[str]:
            # Codex wraps the selected command string when invoking COMSPEC /C on Windows.
            command_line = f'"{comspec}" /C "{cmd}"'
            return subprocess.run(
                command_line,
                cwd=project,
                env=env,
                input=json.dumps(payload_obj, ensure_ascii=False),
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=LAUNCHER_TIMEOUT_SECONDS,
                check=False,
            )

        # 1. PreToolUse denies force-push
        res_deny = run_cmd(safety_cmd, {"tool_name": "Bash", "tool_input": {"command": "git push --force origin feat"}})
        if res_deny.returncode != 2 or "force" not in res_deny.stderr.lower():
            raise SmokeError(f"PreToolUse force-push was not blocked: rc={res_deny.returncode} stderr={res_deny.stderr!r}")

        # 2. PreToolUse allows read-only python referencing plugin cache
        res_ok = run_cmd(safety_cmd, {"tool_name": "Bash", "tool_input": {"command": "python3 -c \"print('.gemini/config/plugins/patpat')\""}})
        if res_ok.returncode != 0:
            raise SmokeError(f"PreToolUse falsely blocked read-only python: rc={res_ok.returncode} stderr={res_ok.stderr!r}")

        # 3. Stop gate fast-exits cleanly on non-patpat turn
        tfile = project / "transcript.jsonl"
        tfile.write_text(json.dumps({"role": "user", "content": "hello"}) + "\n", encoding="utf-8")
        res_stop = run_cmd(stop_cmd, {"transcript_path": str(tfile), "last_user_input": "hello"})
        if res_stop.returncode != 0:
            raise SmokeError(f"Stop gate failed on normal turn: rc={res_stop.returncode} stderr={res_stop.stderr!r}")

    print("smoke_windows_codex_hooks: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
