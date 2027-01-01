#!/usr/bin/env python3
"""Preserve an explicitly refreshed industry/stock workspace; preview by default."""
from __future__ import annotations

import argparse
import errno
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
RESERVED = {"shared", "tests", "industry", "company", "research", "presentation", "agents", "references", "scripts", "inbox", "delivery", "raw", "processed", "archive", "india-industry-review", "investment-presentation", "india-company-analysis", "company-investment-presentation"}
LOCK = ".thesis-refresh.lock"
MANIFEST = "_archive_manifest.json"


def inventory(entries: list[Path], target: Path) -> list[dict]:
    records = []
    for entry in entries:
        paths = [entry, *sorted(entry.rglob("*"))] if not entry.is_symlink() and entry.is_dir() else [entry]
        for path in paths:
            relative = path.relative_to(target).as_posix()
            if path.is_symlink():
                parts = Path(relative).parts
                if (path.name == "node_modules" and len(parts) >= 3
                        and parts[-3] == "processed" and parts[-2].startswith(".")
                        and Path(os.readlink(path)).name == "node_modules"):
                    records.append({"path": relative, "kind": "dependency_link", "target": os.readlink(path)})
                    continue
                raise ValueError(f"Symlink needs inspection before archiving: {relative}")
            if path.is_dir():
                records.append({"path": relative, "kind": "directory"})
            elif path.is_file():
                digest = hashlib.sha256()
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(chunk)
                records.append({"path": relative, "kind": "file", "bytes": path.stat().st_size,
                                "sha256": digest.hexdigest()})
            else:
                raise ValueError(f"Unsupported filesystem entry: {relative}")
    return records


def validate_target(target: Path, root: Path, scope: str) -> Path:
    if root.is_symlink() or target.is_symlink() or target.parent.is_symlink():
        raise ValueError("The target must be a real directory, not a symlink")
    target = target.resolve(strict=True)
    root = root.resolve(strict=True)
    if not (root / ".industry-research-root").is_file() or (root / ".industry-research-root").is_symlink():
        raise ValueError("Expected a dedicated research root containing .industry-research-root")
    relative = target.relative_to(root)
    branch = {"industry": "industry", "stock": "company"}.get(scope)
    if len(relative.parts) != 2 or relative.parts[0] != branch:
        raise ValueError("Expected root/industry/<slug> or root/company/<slug> matching the scope")
    if any(p.name not in {"archive", "processed", "raw"} and (p/"processed").is_dir()
           for p in target.iterdir() if p.is_dir()):
        raise ValueError("Separate nested studies before refreshing")
    if any(part in RESERVED or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", part)
           for part in relative.parts[1:]):
        raise ValueError("Target must use industry/stock slugs, not reserved or archive paths")
    if not target.is_dir() or (target / "SKILL.md").exists():
        raise ValueError("Target must be a research directory, not a skill")
    if (target / "archive").is_symlink():
        raise ValueError("Archive directory must not be a symlink")
    if (target / "archive").exists() and not (target / "archive").is_dir():
        raise ValueError("Archive path exists but is not a directory")
    if os.path.lexists(target / MANIFEST):
        raise ValueError(f"Reserved manifest at target root needs inspection: {MANIFEST}")
    return target


def remove_empty(path):
    try:
        path.rmdir()
    except OSError as error:
        if error.errno not in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT):
            raise
        if error.errno != errno.ENOENT:
            print(f"Rollback retained new directory contents at {path}", file=sys.stderr)


def archive(target: Path, root: Path, scope: str, apply: bool = False) -> dict:
    target = validate_target(target, root, scope)
    lock = target / LOCK
    if os.path.lexists(lock):
        raise ValueError(f"Refresh lock exists; inspect prior operation before retrying: {lock}")
    entries = sorted(p for p in target.iterdir() if p.name not in {"archive", LOCK})
    if all(p.name == ".DS_Store" and not p.is_symlink() and p.is_file() for p in entries):
        entries = []
    def snapshot():
        records = inventory(entries, target)
        result = {"target": str(target), "scope": scope, "entries": [p.name for p in entries],
                  "file_count": sum(r["kind"] == "file" for r in records),
                  "status": "preview" if entries else "nothing-to-archive",
                  "dependency_links": [r["path"] for r in records if r["kind"] == "dependency_link"]}
        return records, result

    if not apply or not entries:
        return snapshot()[1]
    archive_root = target / "archive"
    made_root = False
    destination = None
    created = False
    manifest_created = False
    moved = []
    committed = False
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError(f"Refresh lock exists: {lock}")
    try:
        with os.fdopen(descriptor, "w") as out:
            json.dump(dict(pid=os.getpid(), started=dt.datetime.now(IST).isoformat()), out)
        records, result = snapshot()
        current = sorted(p for p in target.iterdir() if p.name not in {"archive", LOCK})
        if current != entries or archive_root.is_symlink():
            raise ValueError("Workspace changed during refresh")
        if not archive_root.exists():
            archive_root.mkdir()
            made_root = True
        timestamp = dt.datetime.now(IST)
        stem = timestamp.strftime("%Y_%m_%d_%H%M%S")
        counter = 0
        while True:
            cycle = stem if not counter else f"{stem}_{counter:02d}"
            destination = archive_root / cycle
            try:
                destination.mkdir()
                created = True
                break
            except FileExistsError:
                counter += 1
        for entry in entries:
            moved.append(entry.name)
            entry.rename(destination / entry.name)
        if inventory([destination / name for name in result["entries"]], destination) != records:
            raise ValueError("Archived content failed integrity verification")
        manifest = {"archived_at_ist": timestamp.isoformat(), "scope": scope,
                    "original_root": str(target), "archived_root": str(destination),
                    "entries": result["entries"], "inventory": records, "status": "complete"}
        with (destination / MANIFEST).open("x", encoding="utf-8") as output:
            manifest_created = True
            json.dump(manifest, output, ensure_ascii=False, indent=2)
            output.write("\n")
        committed = True
        return {**result, "status": "archived", "archive": str(destination),
                "manifest": str(destination / MANIFEST)}
    except BaseException:
        # Rename on the same filesystem; restore all moved entries on ordinary failure.
        for name in reversed(moved):
            if not os.path.lexists(destination / name):
                continue
            if os.path.lexists(target / name):
                raise RuntimeError(f"Rollback blocked by new entry; inspect {destination} and {lock}")
            (destination / name).rename(target / name)
        if created and destination is not None and destination.exists():
            if manifest_created and (destination / MANIFEST).exists():
                (destination / MANIFEST).unlink()
            remove_empty(destination)
        if made_root and not any(archive_root.iterdir()):
            remove_empty(archive_root)
        raise
    finally:
        # A process crash leaves its lock for explicit inspection. A completed rollback removes it.
        if committed or not any(destination and os.path.lexists(destination / name) for name in moved):
            lock.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--scope", choices=("industry", "stock"), required=True)
    parser.add_argument("--root", type=Path, required=True,
                        help="Dedicated research root containing .industry-research-root")
    parser.add_argument("--apply", action="store_true", help="Apply an explicitly requested refresh")
    args = parser.parse_args()
    try:
        result = archive(args.target, args.root, args.scope, args.apply)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
