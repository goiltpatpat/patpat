#!/usr/bin/env python3
"""Safely update an existing portable Patpat copy installation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from validate import validate_root


INVENTORY_NAME = ".patpat-inventory.json"
BACKUP_MANIFEST_NAME = ".patpat-backup.json"
SCHEMA = 1
IGNORED_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules"}
IGNORED_SKILL_PATHS = {"patpat-statechart/scripts/test"}
NAME_LINE = re.compile(r"^name:\s*['\"]?([^'\"\s]+)['\"]?\s*$")
SKILL_NAME = re.compile(r"^(?:patpat(?:-[a-z0-9]+)*|00-workspace-mapper)$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
GIT_REVISION = re.compile(r"^[0-9a-f]{40}$")
UPDATE_LOCK_NAME = ".patpat-update.lock"
UPDATE_LOCK_TIMEOUT_SECONDS = 5.0


class UpdateError(RuntimeError):
    """Raised when an update cannot preserve the installation contract."""


@contextmanager
def update_guard(target: Path, timeout_seconds: float = UPDATE_LOCK_TIMEOUT_SECONDS) -> Iterator[None]:
    """Serialize one installation update without relying on a deletable lock inode."""
    lock_path = target / UPDATE_LOCK_NAME
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except OSError as error:
        raise UpdateError(f"could not open update lock: {lock_path}: {error}") from error
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise UpdateError(f"update lock must be a unique regular file: {lock_path}")
        if metadata.st_size == 0:
            os.write(descriptor, b"\0")
            os.fsync(descriptor)
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except (BlockingIOError, OSError):
                if time.monotonic() >= deadline:
                    raise UpdateError(
                        f"another Patpat update holds the installation lock: {lock_path}"
                    )
                time.sleep(0.05)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt

                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


def skill_directories(source: Path) -> list[Path]:
    return sorted(
        path
        for path in source.iterdir()
        if path.is_dir() and (path / "SKILL.md").is_file()
    )


def paths_overlap(first: Path, second: Path) -> bool:
    first = first.resolve()
    second = second.resolve()
    return first == second or first in second.parents or second in first.parents


def is_ignored(path: Path, *, skill_name: str | None = None) -> bool:
    if any(part in IGNORED_NAMES for part in path.parts) or path.suffix in {".pyc", ".pyo"}:
        return True
    relative = f"{skill_name}/{path.as_posix()}" if skill_name else path.as_posix()
    folded = relative.casefold()
    return any(
        folded == excluded.casefold() or folded.startswith(f"{excluded.casefold()}/")
        for excluded in IGNORED_SKILL_PATHS
    )


def skill_copy_ignore(skill_root: Path):
    resolved_root = skill_root.resolve()
    skill_name = skill_root.name
    pattern_ignore = shutil.ignore_patterns(*IGNORED_NAMES, "*.pyc", "*.pyo")

    def ignore(directory: str, names: list[str]) -> list[str]:
        ignored = set(pattern_ignore(directory, names))
        current = Path(directory).resolve()
        for name in names:
            try:
                relative = (current / name).relative_to(resolved_root)
            except ValueError:
                continue
            if is_ignored(relative, skill_name=skill_name):
                ignored.add(name)
        return sorted(ignored)

    return ignore


def inventory(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if is_ignored(relative, skill_name=root.name):
            continue
        if path.is_symlink():
            raise UpdateError(f"owned skill contains a symlink: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise UpdateError(f"owned skill contains an unsupported entry: {path}")
        files[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def declared_skill_name(skill: Path) -> str | None:
    try:
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end == -1:
        return None
    for line in text[4:end].splitlines():
        match = NAME_LINE.fullmatch(line.strip())
        if match:
            return match.group(1)
    return None


def validate_owned_skill(path: Path, expected_name: str) -> dict[str, str]:
    if path.is_symlink():
        raise UpdateError(f"copy installation contains an unexpected symlink: {path}")
    if not path.is_dir():
        raise UpdateError(f"installed Patpat skill is missing: {path}")
    actual_name = declared_skill_name(path)
    if actual_name != expected_name:
        raise UpdateError(
            f"refusing to replace unowned skill {path}: "
            f"frontmatter name is {actual_name!r}, expected {expected_name!r}"
        )
    return inventory(path)


def source_provenance(source: Path) -> dict[str, str | bool | None]:
    source = source.resolve()
    repository = source.parent.resolve()
    package_version: str | None = None
    manifest = repository / ".codex-plugin" / "plugin.json"
    try:
        value = json.loads(manifest.read_text(encoding="utf-8"))
        candidate = value.get("version") if isinstance(value, dict) else None
        if isinstance(candidate, str) and candidate:
            package_version = candidate
    except (OSError, json.JSONDecodeError):
        pass

    revision: str | None = None
    dirty: bool | None = None
    try:
        top = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "--show-toplevel"],
            check=False,
            capture_output=True,
            text=True,
        )
        head = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
        )
        if top.returncode == 0 and head.returncode == 0 and Path(top.stdout.strip()).resolve() == repository:
            candidate = head.stdout.strip().lower()
            if GIT_REVISION.fullmatch(candidate):
                revision = candidate
                status = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(repository),
                        "status",
                        "--porcelain=v1",
                        "-z",
                        "--no-renames",
                        "--untracked-files=all",
                        "--ignored=matching",
                        "--",
                        source.name,
                        ".codex-plugin/plugin.json",
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if status.returncode == 0:
                    source_relative = source.relative_to(repository)
                    dirty = any(
                        not (
                            Path(entry[3:].rstrip("/")) != Path(".codex-plugin/plugin.json")
                            and is_ignored(
                                Path(entry[3:].rstrip("/")).relative_to(source_relative)
                            )
                        )
                        for entry in status.stdout.split("\0")
                        if entry
                    )
    except OSError:
        pass
    return {"package_version": package_version, "revision": revision, "dirty": dirty}


CORE_EXCLUDED_SKILLS: frozenset[str] = frozenset({
    "patpat-formal-verify",
    "patpat-game-builder",
    "patpat-repository-diagram",
    "patpat-statechart",
})
VALID_PROFILES: frozenset[str] = frozenset({"full", "core"})


def filter_skills_by_profile(skills: list[Path], profile: str) -> list[Path]:
    if profile not in VALID_PROFILES:
        raise UpdateError(f"unsupported install profile: {profile}")
    if profile == "core":
        return [path for path in skills if path.name not in CORE_EXCLUDED_SKILLS]
    return list(skills)


def build_ownership_document(
    source: Path,
    mode: str,
    skills: dict[str, dict[str, str]],
    *,
    profile: str = "full",
) -> dict[str, Any]:
    return {
        "plugin": "patpat",
        "schema": SCHEMA,
        "mode": mode,
        "profile": profile,
        "source": source_provenance(source),
        "skills": skills,
    }


def load_recorded_inventory(target: Path) -> dict[str, dict[str, str]] | None:
    document = load_ownership_document(target)
    if document is None:
        return None
    mode = document["mode"]
    skills = document["skills"]
    if mode != "copy":
        raise UpdateError(
            f"inventory marker does not describe a copy installation: {target / INVENTORY_NAME}"
        )
    return skills


def load_ownership_document(target: Path) -> dict[str, Any] | None:
    marker = target / INVENTORY_NAME
    if not marker.exists() and not marker.is_symlink():
        return None
    if marker.is_symlink() or not marker.is_file():
        raise UpdateError(f"inventory marker is not a regular file: {marker}")
    try:
        value = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise UpdateError(f"inventory marker is unreadable: {marker}") from error
    if not isinstance(value, dict) or value.get("schema") != SCHEMA or value.get("plugin") != "patpat":
        raise UpdateError(f"inventory marker has an unsupported contract: {marker}")
    provenance = value.get("source")
    if provenance is not None:
        valid_provenance = (
            isinstance(provenance, dict)
            and set(provenance) == {"package_version", "revision", "dirty"}
            and (
                provenance["package_version"] is None
                or isinstance(provenance["package_version"], str)
                and bool(provenance["package_version"])
            )
            and (
                provenance["revision"] is None
                or isinstance(provenance["revision"], str)
                and GIT_REVISION.fullmatch(provenance["revision"]) is not None
            )
            and (provenance["dirty"] is None or isinstance(provenance["dirty"], bool))
        )
        if not valid_provenance:
            raise UpdateError(f"inventory marker has invalid source provenance: {marker}")
    mode = value.get("mode", "copy")
    if mode not in {"copy", "symlink"}:
        raise UpdateError(f"inventory marker has an unsupported install mode: {marker}")
    profile = value.get("profile", "full")
    if profile not in VALID_PROFILES:
        raise UpdateError(f"inventory marker has an unsupported install profile: {marker}")
    skills = value.get("skills")
    if not isinstance(skills, dict) or not skills:
        raise UpdateError(f"inventory marker has no non-empty skill inventory: {marker}")
    normalized: dict[str, dict[str, str]] = {}
    for name, files in skills.items():
        if not isinstance(name, str) or SKILL_NAME.fullmatch(name) is None or not isinstance(files, dict):
            raise UpdateError(f"inventory marker has an invalid skill entry: {marker}")
        valid_copy_files = mode == "copy" and all(
            isinstance(path, str)
            and path
            and not Path(path).is_absolute()
            and ".." not in Path(path).parts
            and isinstance(digest, str)
            and DIGEST.fullmatch(digest) is not None
            for path, digest in files.items()
        )
        valid_symlink = (
            mode == "symlink"
            and set(files) == {"target"}
            and isinstance(files.get("target"), str)
            and Path(files["target"]).is_absolute()
        )
        if not valid_copy_files and not valid_symlink:
            raise UpdateError(f"inventory marker has an invalid file entry: {marker}")
        normalized[name] = dict(files)
    return {"mode": mode, "profile": profile, "skills": normalized, "source": provenance}


def load_ownership_record(target: Path) -> tuple[str, dict[str, dict[str, str]]] | None:
    document = load_ownership_document(target)
    if document is None:
        return None
    return document["mode"], document["skills"]


def inspect_installation(source: Path, target: Path, skills: list[Path]) -> dict[str, Any]:
    source = source.resolve()
    target = target.expanduser().absolute()
    result: dict[str, Any] = {
        "target": str(target),
        "integrity": "unreadable",
        "mode": "unknown",
        "catalog": {"recorded": 0, "present": 0, "missing": [], "changed": []},
        "source_alignment": "unknown",
        "installed_provenance": None,
        "comparison_source": source_provenance(source),
    }
    if not target.is_dir() or target.is_symlink():
        result["error"] = "target must be an existing real directory"
        return result
    try:
        document = load_ownership_document(target)
    except UpdateError as error:
        result["error"] = str(error)
        return result
    if document is None:
        result["integrity"] = "untracked"
        result["error"] = f"missing {INVENTORY_NAME}"
        return result

    mode = document["mode"]
    profile = document["profile"]
    recorded = document["skills"]
    result["mode"] = mode
    result["profile"] = profile
    result["installed_provenance"] = document["source"]
    missing: list[str] = []
    changed: list[str] = []
    present = 0
    for name, entry in recorded.items():
        destination = target / name
        exists = destination.exists() or destination.is_symlink()
        if exists:
            present += 1
        else:
            missing.append(name)
            continue
        try:
            if mode == "copy":
                if validate_owned_skill(destination, name) != entry:
                    changed.append(name)
            else:
                expected_target = Path(entry["target"])
                if (
                    not destination.is_symlink()
                    or path_identity(symlink_target(destination)) != path_identity(expected_target)
                    or not expected_target.is_dir()
                    or declared_skill_name(expected_target) != name
                ):
                    changed.append(name)
        except (OSError, UpdateError):
            changed.append(name)

    result["catalog"] = {
        "recorded": len(recorded),
        "present": present,
        "missing": sorted(missing),
        "changed": sorted(changed),
    }
    if missing or changed:
        result["integrity"] = "tampered"
        return result

    result["integrity"] = "intact"
    expected_skills = filter_skills_by_profile(skills, profile)
    source_by_name = {skill.name: skill for skill in expected_skills}
    if set(source_by_name) != set(recorded):
        result["source_alignment"] = "different"
    elif mode == "copy":
        try:
            current = {name: inventory(path) for name, path in source_by_name.items()}
            result["source_alignment"] = "current" if current == recorded else "different"
        except (OSError, UpdateError):
            result["source_alignment"] = "unknown"
    else:
        result["source_alignment"] = (
            "current"
            if all(
                path_identity(Path(recorded[name]["target"])) == path_identity(source_by_name[name])
                for name in recorded
            )
            else "different"
        )
    return result


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def copy_skill(source: Path, destination: Path) -> None:
    if source.is_symlink():
        raise UpdateError(f"canonical skill cannot be a symlink: {source}")
    shutil.copytree(
        source,
        destination,
        copy_function=shutil.copy2,
        ignore=skill_copy_ignore(source),
    )


def validate_paths(source: Path, target: Path, backup: Path) -> None:
    if not target.is_dir() or target.is_symlink():
        raise UpdateError(f"target must be an existing real directory: {target}")
    if backup.exists() or backup.is_symlink():
        raise UpdateError(f"backup path already exists: {backup}")
    if not backup.parent.is_dir():
        raise UpdateError(f"backup parent must already exist: {backup.parent}")
    for first, second, label in (
        (source, target, "target overlaps the canonical skills directory"),
        (source, backup, "backup overlaps the canonical skills directory"),
        (target, backup, "backup overlaps the target skills directory"),
    ):
        if paths_overlap(first, second):
            raise UpdateError(label)
    if target.parent.stat().st_dev != backup.parent.stat().st_dev:
        raise UpdateError("backup and target must be on the same filesystem for atomic rename")


def classify_installation(source: Path, target: Path, skills: list[Path]) -> str:
    recorded = load_ownership_record(target)
    if recorded is not None:
        return recorded[0]
    existing = [target / skill.name for skill in skills if (target / skill.name).exists() or (target / skill.name).is_symlink()]
    if not existing:
        raise UpdateError("target contains no recognizable Patpat skills")
    symlinks = [path.is_symlink() for path in existing]
    if any(symlinks):
        if not all(symlinks):
            raise UpdateError("mixed copy and symlink Patpat installations are not supported")
        sources = {skill.name: skill for skill in skills}
        for destination in existing:
            if path_identity(destination) != path_identity(sources[destination.name]):
                raise UpdateError(f"refusing an unowned skill symlink: {destination}")
        return "symlink"
    return "copy"


def symlink_target(path: Path) -> Path:
    raw = Path(os.readlink(path))
    return raw if raw.is_absolute() else path.parent / raw


def path_identity(path: Path) -> str:
    """Return a comparison identity that normalizes Windows extended path prefixes."""
    value = os.path.normcase(os.path.normpath(str(path.resolve())))
    if os.name == "nt":
        if value.startswith("\\\\?\\unc\\"):
            return "\\\\" + value[8:]
        if value.startswith("\\\\?\\"):
            return value[4:]
    return value


def validate_symlink_installation(
    source: Path,
    target: Path,
    skills: list[Path],
) -> tuple[dict[str, dict[str, str]], bool]:
    source_names = {skill.name for skill in skills}
    record = load_ownership_record(target)
    if record is None:
        installed: dict[str, dict[str, str]] = {}
        for skill in skills:
            destination = target / skill.name
            if not destination.exists() and not destination.is_symlink():
                continue
            if (
                not destination.is_symlink()
                or path_identity(symlink_target(destination)) != path_identity(skill)
            ):
                raise UpdateError(f"refusing an unowned skill path: {destination}")
            installed[skill.name] = {"target": str(skill.resolve())}
        if not installed:
            raise UpdateError("target contains no recognizable Patpat symlink installation")
        return installed, False

    mode, installed = record
    if mode != "symlink":
        raise UpdateError(
            "inventory marker does not describe a symlink installation: "
            f"{target / INVENTORY_NAME}"
        )
    for name, entry in installed.items():
        destination = target / name
        if not destination.is_symlink():
            raise UpdateError(f"installed Patpat skill symlink is missing: {destination}")
        observed_target = path_identity(symlink_target(destination))
        recorded_target = path_identity(Path(entry["target"]))
        if observed_target != recorded_target:
            raise UpdateError(
                "installed Patpat skill symlink changed since the last update: "
                f"{destination}; observed={observed_target}; recorded={recorded_target}"
            )
    collisions = [
        name for name in sorted(source_names - set(installed))
        if (target / name).exists() or (target / name).is_symlink()
    ]
    if collisions:
        raise UpdateError(
            "new Patpat skill names collide with unowned target paths: " + ", ".join(collisions)
        )
    return installed, True


def validate_copy_installation(
    target: Path,
    skills: list[Path],
) -> dict[str, dict[str, str]]:
    source_names = {skill.name for skill in skills}
    recorded = load_recorded_inventory(target)
    if recorded is not None:
        installed = {
            name: validate_owned_skill(target / name, name)
            for name in recorded
        }
        changed = [name for name in sorted(recorded) if recorded[name] != installed[name]]
        if changed:
            raise UpdateError(
                "installed Patpat skills changed since the last update: " + ", ".join(changed)
            )
        collisions = [
            name for name in sorted(source_names - set(recorded))
            if (target / name).exists() or (target / name).is_symlink()
        ]
        if collisions:
            raise UpdateError(
                "new Patpat skill names collide with unowned target paths: " + ", ".join(collisions)
            )
        return installed

    installed = {
        name: validate_owned_skill(target / name, name)
        for name in sorted(source_names)
        if (target / name).exists() or (target / name).is_symlink()
    }
    if not installed:
        raise UpdateError("target contains no recognizable Patpat copy installation")
    return installed


def rollback(
    target: Path,
    backup_work: Path,
    moved: list[str],
    promoted: list[str],
    marker_moved: bool,
) -> list[str]:
    errors: list[str] = []
    for name in reversed(promoted):
        destination = target / name
        try:
            if destination.is_symlink():
                destination.unlink()
            elif destination.exists():
                shutil.rmtree(destination)
        except Exception as error:
            errors.append(f"remove replacement {destination}: {error}")
    for name in reversed(moved):
        original = backup_work / name
        destination = target / name
        try:
            if (
                (original.exists() or original.is_symlink())
                and not destination.exists()
                and not destination.is_symlink()
            ):
                os.replace(original, destination)
        except Exception as error:
            errors.append(f"restore {destination}: {error}")
    marker = target / INVENTORY_NAME
    old_marker = backup_work / INVENTORY_NAME
    try:
        if marker_moved and old_marker.exists():
            if marker.exists():
                marker.unlink()
            os.replace(old_marker, marker)
        elif not marker_moved and marker.exists():
            marker.unlink()
    except Exception as error:
        errors.append(f"restore inventory marker: {error}")
    return errors


def update_copy_installation(
    source: Path,
    target: Path,
    backup: Path,
    skills: list[Path],
    dry_run: bool,
    *,
    fail_after: int | None = None,
    profile: str = "full",
) -> None:
    old_inventory = validate_copy_installation(target, skills)
    source_inventory = {skill.name: inventory(skill) for skill in skills}
    for skill in skills:
        print(f"update: {target / skill.name} <- {skill}")
    print(f"backup: {backup}")
    if dry_run:
        return

    transaction = Path(tempfile.mkdtemp(prefix=f".{target.name}.patpat-update-", dir=target.parent))
    staged = transaction / "staged"
    backup_work = transaction / "backup"
    staged.mkdir()
    backup_work.mkdir()
    moved: list[str] = []
    promoted: list[str] = []
    marker = target / INVENTORY_NAME
    marker_moved = False
    try:
        for skill in skills:
            destination = staged / skill.name
            copy_skill(skill, destination)
            if inventory(destination) != source_inventory[skill.name]:
                raise UpdateError(f"staged inventory differs for {skill.name}")

        write_json(
            staged / INVENTORY_NAME,
            build_ownership_document(source, "copy", source_inventory, profile=profile),
        )
        for name in old_inventory:
            os.replace(target / name, backup_work / name)
            moved.append(name)
        for skill in skills:
            name = skill.name
            os.replace(staged / name, target / name)
            promoted.append(name)
            if fail_after is not None and len(promoted) >= fail_after:
                raise UpdateError("injected update failure")

        if marker.exists():
            os.replace(marker, backup_work / INVENTORY_NAME)
            marker_moved = True
        os.replace(staged / INVENTORY_NAME, marker)
        write_json(
            backup_work / BACKUP_MANIFEST_NAME,
            {
                "plugin": "patpat",
                "schema": SCHEMA,
                "skills": old_inventory,
                "restoreTarget": str(target),
            },
        )
        os.replace(backup_work, backup)
    except BaseException:
        errors = rollback(target, backup_work, moved, promoted, marker_moved)
        if errors:
            raise UpdateError("rollback was incomplete: " + "; ".join(errors))
        raise
    finally:
        if transaction.exists():
            shutil.rmtree(transaction)


def update_symlink_installation(
    source: Path,
    target: Path,
    backup: Path,
    skills: list[Path],
    dry_run: bool,
    *,
    fail_after: int | None = None,
    profile: str = "full",
) -> None:
    old_inventory, recorded = validate_symlink_installation(source, target, skills)
    source_inventory = {
        skill.name: {"target": str(skill.resolve())}
        for skill in skills
    }
    retired = sorted(set(old_inventory) - set(source_inventory))
    added = sorted(set(source_inventory) - set(old_inventory))
    relinked = sorted(
        name
        for name in set(old_inventory) & set(source_inventory)
        if path_identity(Path(old_inventory[name]["target"]))
        != path_identity(Path(source_inventory[name]["target"]))
    )
    moved_names = retired + relinked
    promoted_names = added + relinked
    changed = moved_names or promoted_names or not recorded
    for name in retired:
        print(f"retire: {target / name}")
    for name in added:
        print(f"link: {target / name} -> {source / name}")
    for name in relinked:
        print(f"relink: {target / name} -> {source / name}")
    if not changed:
        print("Patpat symlink installation already follows the canonical source; no update needed.")
        return
    print(f"backup: {backup}")
    if dry_run:
        return

    transaction = Path(
        tempfile.mkdtemp(prefix=f".{target.name}.patpat-link-update-", dir=target.parent)
    )
    staged = transaction / "staged"
    backup_work = transaction / "backup"
    staged.mkdir()
    backup_work.mkdir()
    marker = target / INVENTORY_NAME
    moved: list[str] = []
    promoted: list[str] = []
    marker_moved = False
    mutations = 0
    try:
        write_json(
            staged / INVENTORY_NAME,
            build_ownership_document(source, "symlink", source_inventory, profile=profile),
        )
        for name in moved_names:
            os.replace(target / name, backup_work / name)
            moved.append(name)
            mutations += 1
            if fail_after is not None and mutations >= fail_after:
                raise UpdateError("injected symlink update failure")
        for name in promoted_names:
            destination = target / name
            destination.symlink_to(source / name, target_is_directory=True)
            promoted.append(name)
            mutations += 1
            if fail_after is not None and mutations >= fail_after:
                raise UpdateError("injected symlink update failure")

        if marker.exists():
            os.replace(marker, backup_work / INVENTORY_NAME)
            marker_moved = True
        os.replace(staged / INVENTORY_NAME, marker)
        write_json(
            backup_work / BACKUP_MANIFEST_NAME,
            {
                "plugin": "patpat",
                "schema": SCHEMA,
                "mode": "symlink",
                "skills": old_inventory,
                "restoreTarget": str(target),
            },
        )
        os.replace(backup_work, backup)
    except BaseException:
        errors = rollback(target, backup_work, moved, promoted, marker_moved)
        if errors:
            raise UpdateError("rollback was incomplete: " + "; ".join(errors))
        raise
    finally:
        if transaction.exists():
            shutil.rmtree(transaction)


def update(
    source: Path,
    target: Path,
    backup: Path,
    dry_run: bool,
    *,
    fail_after: int | None = None,
    profile: str | None = None,
) -> None:
    if target.is_symlink():
        raise UpdateError(f"target must not be a symlink: {target}")
    if backup.is_symlink():
        raise UpdateError(f"backup path must not be a symlink: {backup}")
    source = source.resolve()
    target = target.resolve()
    backup = backup.resolve()
    with update_guard(target):
        validate_paths(source, target, backup)
        existing_doc = load_ownership_document(target)
        active_profile = profile or (existing_doc["profile"] if existing_doc is not None else "full")
        skills = filter_skills_by_profile(skill_directories(source), active_profile)
        if not skills:
            raise UpdateError("canonical skills directory contains no skills")
        installation = classify_installation(source, target, skills)
        if installation == "symlink":
            update_symlink_installation(
                source,
                target,
                backup,
                skills,
                dry_run,
                fail_after=fail_after,
                profile=active_profile,
            )
            return
        update_copy_installation(
            source,
            target,
            backup,
            skills,
            dry_run,
            fail_after=fail_after,
            profile=active_profile,
        )


def create_test_skill(root: Path, name: str, version: str) -> None:
    skill = root / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Test skill.\n---\n\n# {name}\n\n{version}\n",
        encoding="utf-8",
    )
    (skill / "payload.txt").write_text(version + "\n", encoding="utf-8")


def run_self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="patpat-updater-test-") as directory:
        root = Path(directory)
        provenance_repository = root / "provenance-repository"
        provenance_source = provenance_repository / "skills"
        provenance_manifest = provenance_repository / ".codex-plugin" / "plugin.json"
        create_test_skill(provenance_source, "patpat-alpha", "source")
        provenance_manifest.parent.mkdir()
        provenance_manifest.write_text('{"version": "1.0.0"}\n', encoding="utf-8")
        ancillary = provenance_source / "patpat-alpha" / "ancillary.txt"
        ancillary.write_text("tracked\n", encoding="utf-8")
        ignored_cache = provenance_source / "patpat-alpha" / "__pycache__"
        ignored_cache.mkdir()
        tracked_ignored = ignored_cache / "one.pyc"
        tracked_ignored.write_text("tracked ignored\n", encoding="utf-8")
        (provenance_repository / ".gitignore").write_text(
            "skills/*/local.secret\nskills/*/__pycache__/\n",
            encoding="utf-8",
        )
        for command in (
            ["git", "init"],
            ["git", "config", "user.name", "Patpat Self-Test"],
            ["git", "config", "user.email", "patpat-self-test@example.invalid"],
            ["git", "add", "."],
            ["git", "add", "-f", "skills/patpat-alpha/__pycache__/one.pyc"],
            ["git", "commit", "-m", "fixture"],
        ):
            completed = subprocess.run(
                command,
                cwd=provenance_repository,
                check=False,
                capture_output=True,
                text=True,
            )
            if completed.returncode != 0:
                raise UpdateError(f"provenance fixture failed: {' '.join(command)}")
        clean_provenance = source_provenance(provenance_source)
        if clean_provenance["package_version"] != "1.0.0" or clean_provenance["dirty"] is not False:
            raise UpdateError("clean source provenance is incorrect")
        provenance_manifest.write_text('{"version": "1.0.1"}\n', encoding="utf-8")
        dirty_provenance = source_provenance(provenance_source)
        if dirty_provenance["package_version"] != "1.0.1" or dirty_provenance["dirty"] is not True:
            raise UpdateError("manifest-only source change was not marked dirty")
        provenance_manifest.write_text('{"version": "1.0.0"}\n', encoding="utf-8")
        ignored_payload = provenance_source / "patpat-alpha" / "local.secret"
        ignored_payload.write_text("local\n", encoding="utf-8")
        if source_provenance(provenance_source)["dirty"] is not True:
            raise UpdateError("ignored installable source file was not marked dirty")
        ignored_payload.unlink()
        for old, new in (
            (ancillary, ignored_cache / "two.pyc"),
            (tracked_ignored, ignored_cache / "three.pyc"),
        ):
            renamed = subprocess.run(
                ["git", "mv", "-f", str(old), str(new)],
                cwd=provenance_repository,
                check=False,
                capture_output=True,
                text=True,
            )
            if renamed.returncode != 0 or source_provenance(provenance_source)["dirty"] is not True:
                raise UpdateError("renamed source provenance is incorrect")

        source = root / "source"
        target = root / "skills"
        source.mkdir()
        target.mkdir()
        for name in ("patpat-alpha", "patpat-beta"):
            create_test_skill(source, name, "new")
            create_test_skill(target, name, "old")
        create_test_skill(target, "unrelated-skill", "keep")
        unrelated_before = inventory(target / "unrelated-skill")

        with update_guard(target):
            try:
                with update_guard(target, timeout_seconds=0.05):
                    raise UpdateError("nested update unexpectedly acquired the installation lock")
            except UpdateError as error:
                if "another Patpat update" not in str(error):
                    raise

        dry_backup = root / "dry-backup"
        update(source, target, dry_backup, True)
        if dry_backup.exists() or (target / "patpat-alpha" / "payload.txt").read_text() != "old\n":
            raise UpdateError("dry-run changed the installation")

        backup = root / "backup"
        update(source, target, backup, False)
        if inventory(target / "patpat-alpha") != inventory(source / "patpat-alpha"):
            raise UpdateError("updated skill differs from the source")
        if (backup / "patpat-alpha" / "payload.txt").read_text() != "old\n":
            raise UpdateError("backup does not contain the previous skill")
        if inventory(target / "unrelated-skill") != unrelated_before:
            raise UpdateError("update changed an unrelated skill")
        if not (target / INVENTORY_NAME).is_file() or not (backup / BACKUP_MANIFEST_NAME).is_file():
            raise UpdateError("update did not write ownership inventories")

        shutil.rmtree(source / "patpat-beta")
        create_test_skill(source, "patpat-gamma", "new")
        catalog_backup = root / "catalog-backup"
        update(source, target, catalog_backup, False)
        if (target / "patpat-beta").exists() or not (target / "patpat-gamma").is_dir():
            raise UpdateError("update did not reconcile the recorded skill catalog")
        if not (catalog_backup / "patpat-beta").is_dir():
            raise UpdateError("catalog update did not back up a retired skill")

        (target / "patpat-alpha" / "payload.txt").write_text("modified\n", encoding="utf-8")
        try:
            update(source, target, root / "tampered-backup", False)
        except UpdateError:
            pass
        else:
            raise UpdateError("update accepted a modified owned skill")

        rollback_target = root / "rollback-skills"
        rollback_target.mkdir()
        for name in ("patpat-alpha", "patpat-beta"):
            create_test_skill(rollback_target, name, "old")
        create_test_skill(rollback_target, "unrelated-skill", "keep")
        try:
            update(source, rollback_target, root / "rollback-backup", False, fail_after=1)
        except UpdateError as error:
            if str(error) != "injected update failure":
                raise
        else:
            raise UpdateError("failure injection did not fail")
        for name in ("patpat-alpha", "patpat-beta"):
            if (rollback_target / name / "payload.txt").read_text() != "old\n":
                raise UpdateError("automatic rollback did not restore the old installation")
        if (root / "rollback-backup").exists():
            raise UpdateError("failed update promoted a backup")

        wrong_target = root / "wrong-skills"
        wrong_target.mkdir()
        create_test_skill(wrong_target, "patpat-alpha", "old")
        create_test_skill(wrong_target, "patpat-beta", "old")
        (wrong_target / "patpat-alpha" / "SKILL.md").write_text(
            "---\nname: someone-else\ndescription: Not Patpat.\n---\n",
            encoding="utf-8",
        )
        try:
            update(source, wrong_target, root / "wrong-backup", False)
        except UpdateError:
            pass
        else:
            raise UpdateError("update accepted an unowned destination")

        poisoned_target = root / "poisoned-skills"
        poisoned_target.mkdir()
        for skill in skill_directories(source):
            copy_skill(skill, poisoned_target / skill.name)
        write_json(
            poisoned_target / INVENTORY_NAME,
            {"plugin": "patpat", "schema": SCHEMA, "skills": {"../outside": {}}},
        )
        try:
            update(source, poisoned_target, root / "poisoned-backup", False)
        except UpdateError:
            pass
        else:
            raise UpdateError("update accepted a path-traversing inventory marker")

        linked_target = root / "linked-target"
        linked_target.symlink_to(target, target_is_directory=True)
        try:
            update(source, linked_target, root / "linked-target-backup", False)
        except UpdateError:
            pass
        else:
            raise UpdateError("update accepted a symlink target root")

        link_source = root / "link-source"
        link_source.mkdir()
        for name in ("patpat-alpha", "patpat-beta"):
            create_test_skill(link_source, name, "old")

        def create_link_installation(destination: Path, *, marker: bool = True) -> None:
            destination.mkdir()
            for skill in skill_directories(link_source):
                (destination / skill.name).symlink_to(skill, target_is_directory=True)
            create_test_skill(destination, "unrelated-skill", "keep")
            if marker:
                write_json(
                    destination / INVENTORY_NAME,
                    {
                        "plugin": "patpat",
                        "schema": SCHEMA,
                        "mode": "symlink",
                        "skills": {
                            skill.name: {"target": str(skill.resolve())}
                            for skill in skill_directories(link_source)
                        },
                    },
                )

        link_target = root / "link-skills"
        link_rollback_target = root / "link-rollback-skills"
        link_tampered_target = root / "link-tampered-skills"
        for destination in (link_target, link_rollback_target, link_tampered_target):
            create_link_installation(destination)
        unrelated_link_before = inventory(link_target / "unrelated-skill")

        (link_tampered_target / "patpat-alpha").unlink()
        (link_tampered_target / "patpat-alpha").symlink_to(
            link_tampered_target / "unrelated-skill",
            target_is_directory=True,
        )
        try:
            update(link_source, link_tampered_target, root / "link-tampered-backup", False)
        except UpdateError:
            pass
        else:
            raise UpdateError("symlink update accepted a modified owned link")

        shutil.rmtree(link_source / "patpat-beta")
        create_test_skill(link_source, "patpat-gamma", "new")
        link_backup = root / "link-backup"
        update(link_source, link_target, link_backup, False)
        if (link_target / "patpat-beta").is_symlink():
            raise UpdateError("symlink update retained a recorded retired skill")
        if not (link_target / "patpat-gamma").is_symlink():
            raise UpdateError("symlink update did not add a new skill")
        if not (link_backup / "patpat-beta").is_symlink():
            raise UpdateError("symlink update did not back up a retired skill")
        if inventory(link_target / "unrelated-skill") != unrelated_link_before:
            raise UpdateError("symlink update changed an unrelated skill")
        link_record = load_ownership_record(link_target)
        if link_record is None or set(link_record[1]) != {"patpat-alpha", "patpat-gamma"}:
            raise UpdateError("symlink update did not reconcile its ownership catalog")

        try:
            update(
                link_source,
                link_rollback_target,
                root / "link-rollback-backup",
                False,
                fail_after=1,
            )
        except UpdateError as error:
            if str(error) != "injected symlink update failure":
                raise
        else:
            raise UpdateError("symlink failure injection did not fail")
        if not (link_rollback_target / "patpat-beta").is_symlink():
            raise UpdateError("symlink rollback did not restore a retired skill")
        if (link_rollback_target / "patpat-gamma").is_symlink():
            raise UpdateError("symlink rollback retained a new skill")
        if (root / "link-rollback-backup").exists():
            raise UpdateError("failed symlink update promoted a backup")

        legacy_link_target = root / "legacy-link-skills"
        create_link_installation(legacy_link_target, marker=False)
        unrecorded = legacy_link_target / "patpat-retired"
        unrecorded.symlink_to(link_source / "patpat-retired", target_is_directory=True)
        update(link_source, legacy_link_target, root / "legacy-link-backup", False)
        if not unrecorded.is_symlink():
            raise UpdateError("symlink adoption removed an unrecorded path")
        if load_ownership_record(legacy_link_target) is None:
            raise UpdateError("symlink adoption did not write an ownership catalog")

        no_op_backup = root / "link-no-op-backup"
        update(link_source, link_target, no_op_backup, False)
        if no_op_backup.exists():
            raise UpdateError("symlink no-op created a backup")

        relocated_source = root / "relocated-link-source"
        relocated_source.mkdir()
        for name in ("patpat-alpha", "patpat-gamma"):
            create_test_skill(relocated_source, name, "relocated")
        update(relocated_source, link_target, root / "relink-backup", False)
        for skill in skill_directories(relocated_source):
            if path_identity(symlink_target(link_target / skill.name)) != path_identity(skill):
                raise UpdateError("symlink update did not follow a relocated source checkout")

    print("Patpat skill updater self-test passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, help="Explicit existing agent skills directory.")
    parser.add_argument("--backup", type=Path, help="Explicit new backup directory on the target filesystem.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return 0
    if args.target is None or args.backup is None:
        parser.error("--target and --backup are required unless --self-test is used")

    root = Path(__file__).resolve().parents[1]
    errors = validate_root(root)
    if errors:
        print("Refusing to update from an invalid Patpat source:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    try:
        update(root / "skills", args.target.expanduser(), args.backup.expanduser(), args.dry_run)
    except UpdateError as error:
        print(f"Patpat skill update refused: {error}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as error:
        print(f"Patpat skill update failed after rollback: {error}", file=sys.stderr)
        return 3
    if args.dry_run:
        print("Patpat skill update dry-run passed; no files changed.")
    else:
        print("Patpat skill update completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
